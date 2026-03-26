from pathlib import Path

from django.core.files.base import ContentFile
from rest_framework import permissions, status, viewsets
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from apps.notifications.models import Notification
from apps.users.models import CandidateProfile
from apps.users.resume_identity import validate_resume_owner
from apps.users.resume_text import extract_resume_text_from_path, extract_resume_text_from_uploaded
from apps.users.views import CsrfExemptSessionAuthentication

from .models import Application, Job, JobCompanyImage
from .services import (
    MIN_APPLICATION_SUITABILITY_SCORE,
    build_candidate_profile_snapshot,
    build_score_payload,
    calculate_suitability_score,
    evaluate_mandatory_criteria,
    run_application_screening,
)
from .serializers import ApplicationSerializer, JobSerializer, validate_job_image_file


class JobViewSet(viewsets.ModelViewSet):
    queryset = Job.objects.all()
    serializer_class = JobSerializer
    authentication_classes = (CsrfExemptSessionAuthentication,)

    def get_permissions(self):
        if self.action in ['create', 'update', 'partial_update', 'destroy']:
            return [permissions.IsAuthenticated()]
        return [permissions.AllowAny()]

    def _ensure_recruiter_verified(self, user):
        if user.role != 'recruiter':
            raise PermissionDenied('Only recruiters can post jobs.')

    def _normalize_job_payload(self, request):
        if not hasattr(request.data, 'lists'):
            return request.data

        list_fields = {'required_skills', 'preferred_skills', 'required_education'}
        ignored_fields = {'company_images'}
        payload = {}

        for key, values in request.data.lists():
            if key in ignored_fields:
                continue
            if key in list_fields:
                cleaned_values = []
                for entry in values:
                    for part in str(entry or '').split(','):
                        item = part.strip()
                        if item:
                            cleaned_values.append(item)
                payload[key] = cleaned_values
            else:
                payload[key] = values[-1] if values else ''

        for key, uploaded_file in request.FILES.items():
            payload[key] = uploaded_file

        return payload

    def _get_company_gallery_files(self, request):
        if not hasattr(request.FILES, 'getlist'):
            return []
        return [uploaded_file for uploaded_file in request.FILES.getlist('company_images') if uploaded_file]

    def _clone_uploaded_file(self, uploaded_file):
        uploaded_file.seek(0)
        content = uploaded_file.read()
        uploaded_file.seek(0)
        filename = Path(uploaded_file.name or 'company-image').name
        return ContentFile(content, name=filename)

    def _validate_company_gallery_files(self, uploaded_files, *, existing_count=0, is_create=False):
        if len(uploaded_files) > 6:
            raise ValidationError({'company_images': 'Upload up to 6 company images only.'})

        if uploaded_files and len(uploaded_files) < 3:
            raise ValidationError({'company_images': 'Upload at least 3 company images.'})

        if is_create and not uploaded_files:
            raise ValidationError({'company_images': 'Upload at least 3 company images.'})

        if not uploaded_files and is_create and existing_count < 3:
            raise ValidationError({'company_images': 'Upload at least 3 company images.'})

        for uploaded_file in uploaded_files:
            try:
                validate_job_image_file(uploaded_file)
            except ValidationError as exc:
                raise ValidationError({'company_images': exc.detail})

    def _replace_company_gallery(self, job, uploaded_files):
        job.company_gallery.all().delete()

        if not uploaded_files:
            return

        gallery_items = []
        for uploaded_file in uploaded_files:
            image_instance = JobCompanyImage(job=job)
            image_instance.image.save(
                Path(uploaded_file.name or 'company-image').name,
                self._clone_uploaded_file(uploaded_file),
                save=False,
            )
            gallery_items.append(image_instance)

        JobCompanyImage.objects.bulk_create(gallery_items)

    def create(self, request, *args, **kwargs):
        payload = self._normalize_job_payload(request)
        company_gallery_files = self._get_company_gallery_files(request)
        self._validate_company_gallery_files(company_gallery_files, is_create=True)

        serializer = self.get_serializer(data=payload)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        if company_gallery_files:
            self._replace_company_gallery(serializer.instance, company_gallery_files)
        headers = self.get_success_headers(serializer.data)
        return Response(self.get_serializer(serializer.instance).data, status=status.HTTP_201_CREATED, headers=headers)

    def partial_update(self, request, *args, **kwargs):
        instance = self.get_object()
        payload = self._normalize_job_payload(request)
        company_gallery_files = self._get_company_gallery_files(request)
        self._validate_company_gallery_files(
            company_gallery_files,
            existing_count=instance.company_gallery.count(),
            is_create=False,
        )

        serializer = self.get_serializer(instance, data=payload, partial=True)
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)
        if company_gallery_files:
            self._replace_company_gallery(serializer.instance, company_gallery_files)
        return Response(self.get_serializer(serializer.instance).data)

    def update(self, request, *args, **kwargs):
        return self.partial_update(request, *args, **kwargs)

    def perform_create(self, serializer):
        self._ensure_recruiter_verified(self.request.user)
        serializer.save(recruiter=self.request.user)

    def perform_update(self, serializer):
        instance = self.get_object()
        user = self.request.user

        if user.role == 'admin' or user.is_staff:
            serializer.save()
            return

        if user.role != 'recruiter' or instance.recruiter_id != user.id:
            raise PermissionDenied('Only the job owner recruiter or admin can update this job.')

        self._ensure_recruiter_verified(user)
        serializer.save()

    def perform_destroy(self, instance):
        user = self.request.user

        if user.role == 'admin' or user.is_staff:
            instance.delete()
            return

        if user.role != 'recruiter' or instance.recruiter_id != user.id:
            raise PermissionDenied('Only the job owner recruiter or admin can delete this job.')

        instance.delete()

class ApplicationViewSet(viewsets.ModelViewSet):
    queryset = Application.objects.all()
    serializer_class = ApplicationSerializer
    authentication_classes = (CsrfExemptSessionAuthentication,)
    http_method_names = ['get', 'post', 'patch', 'head', 'options']

    def get_queryset(self):
        user = self.request.user
        if not user.is_authenticated:
            return Application.objects.none()
        if user.role == 'recruiter':
            return Application.objects.filter(job__recruiter=user).select_related('job', 'candidate').order_by('-applied_at')
        if user.role == 'candidate':
            return Application.objects.filter(candidate=user).select_related('job').order_by('-applied_at')
        return Application.objects.all().select_related('job', 'candidate').order_by('-applied_at')

    def _calculate_suitability_score(self, job, parsed_profile):
        return calculate_suitability_score(job, parsed_profile)

    def _evaluate_mandatory_criteria(self, job, parsed_profile):
        return evaluate_mandatory_criteria(job, parsed_profile)

    def _clone_profile_resume(self, candidate_profile):
        if not candidate_profile or not candidate_profile.resume:
            return None

        try:
            candidate_profile.resume.open('rb')
            content = candidate_profile.resume.read()
        finally:
            try:
                candidate_profile.resume.close()
            except Exception:
                pass

        if not content:
            return None

        filename = Path(candidate_profile.resume.name or '').name or 'resume'
        return ContentFile(content, name=filename)

    def create(self, request, *args, **kwargs):
        if request.user.role != 'candidate':
            raise PermissionDenied('Only candidates can apply for jobs.')

        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        headers = self.get_success_headers(serializer.data)
        return Response(self.get_serializer(serializer.instance).data, status=status.HTTP_201_CREATED, headers=headers)

    def perform_create(self, serializer):
        if self.request.user.role != 'candidate':
            raise PermissionDenied('Only candidates can apply for jobs.')

        job = serializer.validated_data['job']
        existing_application = (
            Application.objects.filter(job=job, candidate=self.request.user)
            .order_by('-applied_at')
            .first()
        )
        if existing_application:
            raise ValidationError(
                {
                    'job': (
                        f'You already applied for this job on '
                        f'{existing_application.applied_at.strftime("%b %d, %Y")} '
                        f'and the current status is {existing_application.status}.'
                    )
                }
            )

        candidate_profile, _ = CandidateProfile.objects.get_or_create(user=self.request.user)
        uploaded_resume = self.request.FILES.get('resume')
        resume_text = None
        resume_to_save = uploaded_resume

        if not uploaded_resume:
            resume_to_save = self._clone_profile_resume(candidate_profile)
            if not resume_to_save:
                raise ValidationError({'resume': 'Upload your resume in Profile or attach one here before applying.'})

        if uploaded_resume:
            resume_text = extract_resume_text_from_uploaded(uploaded_resume)
            ownership_result = validate_resume_owner(resume_text, self.request.user)

            if not ownership_result['is_match']:
                Notification.objects.create(
                    user=self.request.user,
                    title='Application Rejected',
                    message=ownership_result['reason'],
                )
                raise ValidationError({'resume': ownership_result['reason']})
        else:
            resume_text = extract_resume_text_from_path(candidate_profile.resume.path)

        parsed_profile = build_candidate_profile_snapshot(candidate_profile, resume_text=resume_text)
        score_payload = build_score_payload(job, parsed_profile)
        if score_payload['total_score'] < MIN_APPLICATION_SUITABILITY_SCORE:
            raise ValidationError(
                {
                    'job': (
                        f'Job Suitability Score is {score_payload["total_score"]:.1f}%. '
                        'Minimum 50% is required to apply for this job.'
                    )
                }
            )

        instance = serializer.save(candidate=self.request.user, resume=resume_to_save)

        try:
            screening_payload = run_application_screening(instance, resume_text=resume_text)
            screening_result = screening_payload['screening_result']

            if instance.status == 'Rejected' and instance.rejection_reasons:
                reason_preview = '; '.join(instance.rejection_reasons[:2])
                candidate_message = (
                    f'Your application for {instance.job.title} was rejected by AI screening. '
                    f'Reason: {reason_preview}.'
                )
            else:
                candidate_message = (
                    f'Your application for {instance.job.title} is accepted after AI screening '
                    f'with score {instance.suitability_score:.0f}%.'
                )

            Notification.objects.create(
                user=instance.candidate,
                title=f'Application {instance.status}',
                message=candidate_message,
            )
            Notification.objects.create(
                user=instance.job.recruiter,
                title='New Candidate Application',
                message=f'{instance.candidate.username} applied for {instance.job.title} with AI score {instance.suitability_score:.0f}% ({instance.status}).',
            )

        except Exception as exc:
            print(f'ML Pipeline Error: {exc}')
            instance.status = 'In-Process'
            instance.rejection_reasons = []
            instance.screening_details = {
                'error': 'Automatic screening failed',
                'detail': str(exc)[:200],
            }
            instance.save(update_fields=['status', 'rejection_reasons', 'screening_details'])
            Notification.objects.create(
                user=instance.candidate,
                title='Application Received',
                message=f'Your application for {instance.job.title} was received and is under manual review.',
            )

    def partial_update(self, request, *args, **kwargs):
        instance = self.get_object()

        if request.user.role != 'recruiter' or instance.job.recruiter_id != request.user.id:
            raise PermissionDenied('Only the job recruiter can update application status.')

        allowed_statuses = {choice[0] for choice in Application.STATUS_CHOICES}
        new_status = request.data.get('status')
        manual_reason = (request.data.get('reason') or '').strip()

        if new_status not in allowed_statuses:
            return Response({'error': 'Invalid status value.'}, status=status.HTTP_400_BAD_REQUEST)

        previous_status = instance.status
        instance.status = new_status
        update_fields = ['status']

        if new_status == 'Accepted':
            instance.rejection_reasons = []
            update_fields.append('rejection_reasons')
        elif new_status == 'Rejected':
            if manual_reason:
                instance.rejection_reasons = [manual_reason]
            elif not instance.rejection_reasons:
                instance.rejection_reasons = ['Rejected by recruiter after manual review.']
            update_fields.append('rejection_reasons')

        instance.save(update_fields=update_fields)

        if previous_status != new_status:
            if new_status == 'Rejected' and instance.rejection_reasons:
                reason_preview = '; '.join(instance.rejection_reasons[:2])
                message = (
                    f'Your application for {instance.job.title} changed from {previous_status} to {new_status}. '
                    f'Reason: {reason_preview}.'
                )
            else:
                message = f'Your application for {instance.job.title} changed from {previous_status} to {new_status}.'

            Notification.objects.create(
                user=instance.candidate,
                title='Application Status Updated',
                message=message,
            )

        return Response(self.get_serializer(instance).data)

    def update(self, request, *args, **kwargs):
        return self.partial_update(request, *args, **kwargs)






