from pathlib import Path

import logging

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.messages import get_messages
from django.db import OperationalError
from django.db.models import Avg, Count, Q
from django.db.models.functions import TruncDate
from django.utils import timezone
from datetime import datetime, timedelta
from django.http import HttpResponseForbidden
from django.views.generic import DetailView, ListView, TemplateView

import json

from apps.assessments.models import Assessment, Question
from apps.jobs.models import Application, Job
from apps.jobs.services import (
    MIN_APPLICATION_SUITABILITY_SCORE,
    backfill_application_screening,
    build_candidate_profile_snapshot,
    build_job_requirements,
    run_application_screening,
)
from apps.notifications.models import Notification
from apps.users.models import CandidateProfile, RecruiterProfile, Feedback
from ml_engine.parser import normalize_skill_name
from django.contrib.auth import logout as django_logout
from django.contrib.auth import update_session_auth_hash
from django.shortcuts import redirect
from ml_engine.scorer import CandidateScorer

User = get_user_model()

logger = logging.getLogger(__name__)

PASSWORD_FEEDBACK_KEY = 'admin_security_password_feedback'

def LogoutView(request):
    django_logout(request)
    return redirect('home')


class RoleRequiredMixin(LoginRequiredMixin):
    login_url = '/login/'
    redirect_field_name = None
    required_role = None

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()

        if self.required_role and request.user.role != self.required_role and not request.user.is_staff:
            return HttpResponseForbidden('You do not have access to this page.')

        return super().dispatch(request, *args, **kwargs)


class CandidateOnlyMixin(RoleRequiredMixin):
    required_role = 'candidate'


class RecruiterOnlyMixin(RoleRequiredMixin):
    required_role = 'recruiter'


class AdminOnlyMixin(RoleRequiredMixin):
    required_role = 'admin'


class LandingPageView(TemplateView):
    template_name = 'public/landing_page.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['featured_jobs'] = Job.objects.filter(is_active=True).order_by('-created_at')[:3]
        return context


class JobListView(ListView):
    model = Job
    template_name = 'public/jobs_list.html'
    context_object_name = 'jobs'

    @staticmethod
    def _education_matches(required_education, parsed_education):
        required = [str(item).strip().lower() for item in (required_education or []) if str(item).strip()]
        detected_text = ' '.join(str(item).strip() for item in (parsed_education or []) if str(item).strip()).lower()
        if not required:
            return True
        return any(item in detected_text for item in required)

    @staticmethod
    def _job_matches_candidate(job, candidate_profile, suitability_score):
        candidate_skills = {
            normalize_skill_name(skill)
            for skill in (candidate_profile.get('skills') or [])
            if str(skill).strip()
        }
        required_skills = {
            normalize_skill_name(skill)
            for skill in (job.required_skills or [])
            if str(skill).strip()
        }
        has_skill_overlap = bool(candidate_skills.intersection(required_skills))
        has_experience_match = (candidate_profile.get('experience_years') or 0) >= (job.min_experience or 0)
        has_education_match = JobListView._education_matches(
            job.required_education or [],
            candidate_profile.get('education') or [],
        )

        if has_skill_overlap:
            return True

        if suitability_score >= 50 and has_experience_match and has_education_match:
            return True

        return False

    def get_queryset(self):
        queryset = Job.objects.filter(is_active=True).order_by('-created_at')
        query = (self.request.GET.get('q') or '').strip()
        location = (self.request.GET.get('location') or '').strip()
        experience = (self.request.GET.get('experience') or '').strip()
        skill = (self.request.GET.get('skill') or '').strip()

        if query:
            queryset = queryset.filter(Q(title__icontains=query) | Q(description__icontains=query))
        if location:
            queryset = queryset.filter(location__icontains=location)
        if experience == 'entry':
            queryset = queryset.filter(min_experience__lte=1)
        elif experience == 'mid':
            queryset = queryset.filter(min_experience__gte=2, min_experience__lte=5)
        elif experience == 'senior':
            queryset = queryset.filter(min_experience__gte=6)
        if skill:
            queryset = queryset.filter(required_skills__icontains=skill)

        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        jobs = list(context['jobs'])

        context['resume_score_ready'] = False
        context['resume_score_message'] = ''

        user = self.request.user
        if user.is_authenticated and user.role == 'candidate':
            profile = CandidateProfile.objects.filter(user=user).first()
            application_lookup = {}
            for job_id, application_id in (
                Application.objects.filter(candidate=user)
                .order_by('-applied_at', '-id')
                .values_list('job_id', 'id')
            ):
                application_lookup.setdefault(job_id, application_id)
            candidate_profile = build_candidate_profile_snapshot(profile, persist_profile=True)
            parsed_skills = candidate_profile.get('skills', [])
            parsed_education = candidate_profile.get('education', [])
            parsed_experience = candidate_profile.get('experience_years', 0)
            has_resume_data = bool(parsed_skills or parsed_education or parsed_experience)

            if has_resume_data:
                scorer = CandidateScorer()
                for job in jobs:
                    job.application_id = application_lookup.get(job.id)
                    job.has_applied = job.application_id is not None
                    job.suitability_preview = scorer.calculate_score(
                        candidate_profile,
                        build_job_requirements(job),
                    )
                    # Enforce the 50% match requirement for applications
                    job.can_apply_by_score = job.suitability_preview >= 50

                jobs = sorted(
                    jobs,
                    key=lambda item: (item.suitability_preview or 0.0, item.created_at),
                    reverse=True,
                )
                context['resume_score_ready'] = True
                if not jobs:
                    context['resume_score_message'] = 'No jobs are available right now.'
            else:
                for job in jobs:
                    job.application_id = application_lookup.get(job.id)
                    job.has_applied = job.application_id is not None
                    job.suitability_preview = None
                    job.can_apply_by_score = False
                context['resume_score_message'] = 'Upload your resume in Profile to view all jobs ranked by your resume match.'
        else:
            for job in jobs:
                job.suitability_preview = None
                job.has_applied = False
                job.application_id = None
                job.can_apply_by_score = True


        context['selected_query'] = (self.request.GET.get('q') or '').strip()
        context['selected_location'] = (self.request.GET.get('location') or '').strip()
        context['selected_experience'] = (self.request.GET.get('experience') or '').strip()
        context['selected_skill'] = (self.request.GET.get('skill') or '').strip()

        skill_counts = {}
        for source_job in Job.objects.filter(is_active=True).only('required_skills'):
            for raw_skill in (source_job.required_skills or []):
                skill_name = str(raw_skill).strip()
                if skill_name:
                    skill_counts[skill_name] = skill_counts.get(skill_name, 0) + 1

        sorted_skills = sorted(skill_counts.items(), key=lambda item: (-item[1], item[0].lower()))
        context['sidebar_skills'] = [name for name, _count in sorted_skills[:12]]
        context['jobs'] = jobs
        return context


class JobDetailView(DetailView):
    model = Job
    template_name = 'public/job_detail.html'
    context_object_name = 'job'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['profile_resume_available'] = False
        context['profile_resume_name'] = ''
        context['has_applied'] = False
        context['existing_application'] = None

        if self.request.user.is_authenticated and self.request.user.role == 'candidate':
            profile, _ = CandidateProfile.objects.get_or_create(user=self.request.user)
            if profile.resume:
                context['profile_resume_available'] = True
                context['profile_resume_name'] = Path(profile.resume.name or '').name
            existing_application = (
                Application.objects.filter(candidate=self.request.user, job=self.object)
                .order_by('-applied_at')
                .first()
            )
            if existing_application:
                backfill_application_screening([existing_application])
                existing_application.refresh_from_db()
            context['existing_application'] = existing_application
            context['has_applied'] = existing_application is not None
            candidate_profile = build_candidate_profile_snapshot(profile, persist_profile=True)
            has_resume_data = bool(
                candidate_profile.get('skills')
                or candidate_profile.get('education')
                or candidate_profile.get('experience_years')
            )
            if context['has_applied'] and existing_application.suitability_score is not None:
                context['candidate_suitability_score'] = existing_application.suitability_score
                context['candidate_can_apply_by_score'] = True
                context['candidate_apply_block_message'] = ''
            elif has_resume_data:
                suitability_preview = CandidateScorer().calculate_score(candidate_profile, build_job_requirements(self.object))
                context['candidate_suitability_score'] = suitability_preview
                context['candidate_can_apply_by_score'] = suitability_preview >= MIN_APPLICATION_SUITABILITY_SCORE
                if suitability_preview < MIN_APPLICATION_SUITABILITY_SCORE:
                    context['candidate_apply_block_message'] = (
                        f'Job Suitability Score is {suitability_preview:.1f}%. Minimum 50% is required to apply.'
                    )
                else:
                    context['candidate_apply_block_message'] = ''
            else:
                context['candidate_suitability_score'] = None
                context['candidate_can_apply_by_score'] = False
                context['candidate_apply_block_message'] = 'Upload your resume in Profile to calculate your Job Suitability Score before applying.'

        return context


class LoginView(TemplateView):
    template_name = 'public/login.html'


class RegisterView(TemplateView):
    template_name = 'public/register.html'


def calculate_candidate_profile_completion(user, profile):
    completed_fields = [
        bool((user.username or '').strip()),
        bool((user.email or '').strip()),
        bool((user.phone or '').strip()),
        bool((profile.location or '').strip()),
        bool((profile.bio or '').strip()),
        bool((profile.education_summary or '').strip()),
        bool(profile.skills),
        bool((profile.linkedin_url or '').strip()),
        bool(profile.resume),
        bool(profile.profile_photo and profile.profile_photo_verified),
    ]
    return int(round((sum(completed_fields) / len(completed_fields)) * 100)) if completed_fields else 0


def build_candidate_page_context(user):
    profile, _ = CandidateProfile.objects.get_or_create(user=user)
    parsed_skills = profile.parsed_skills or profile.skills or []
    parsed_experience = profile.parsed_experience_years or profile.total_experience_years or 0
    resume_name = Path(profile.resume.name).name if profile.resume else ''

    return {
        'candidate_sidebar_profile': profile,
        'profile_completion': calculate_candidate_profile_completion(user, profile),
        'unread_notifications_count': Notification.objects.filter(user=user, is_read=False).count(),
        'profile_resume_uploaded': bool(profile.resume),
        'profile_resume_name': resume_name,
        'profile_skills_count': len(parsed_skills),
        'profile_experience_years': parsed_experience,
        'profile_photo_ready': bool(profile.profile_photo and profile.profile_photo_verified),
    }


def _clean_text_list(values):
    return [str(value).strip() for value in (values or []) if str(value).strip()]


def build_application_status_context(application):
    screening_details = application.screening_details or {}
    score_breakdown = screening_details.get('score_breakdown') or {}
    assessment_assigned = Assessment.objects.filter(job=application.job).exists()

    status_map = {
        'Accepted': {
            'theme': 'success',
            'headline': 'Your application cleared the screening stage.',
            'summary': 'You are eligible for the next round and can continue with recruiter instructions or assessments.',
        },
        'Rejected': {
            'theme': 'danger',
            'headline': 'This application is closed for the current opening.',
            'summary': 'The screening checks found one or more gaps for this role. Review the details below before applying again.',
        },
        'In-Process': {
            'theme': 'primary',
            'headline': 'Your application is still being processed.',
            'summary': 'The platform is reviewing your resume against the role requirements. Check back soon for the next update.',
        },
    }
    status_content = status_map.get(application.status, status_map['In-Process'])
    screening_error = (screening_details.get('error') or '').strip()

    skills_check = screening_details.get('skills') or {}
    experience_check = screening_details.get('experience') or {}
    education_check = screening_details.get('education') or {}

    checks = [
        {
            'title': 'Skills Match',
            'badge_class': (
                'check-pass'
                if skills_check.get('passed') is True
                else 'check-fail'
                if skills_check.get('passed') is False
                else 'check-pending'
            ),
            'badge_label': (
                'Passed'
                if skills_check.get('passed') is True
                else 'Needs Attention'
                if skills_check.get('passed') is False
                else 'In Review'
            ),
            'summary': (
                'All required skills were found in your resume.'
                if skills_check.get('passed') is True
                else 'Missing required skills: ' + ', '.join(_clean_text_list(skills_check.get('missing')))
                if _clean_text_list(skills_check.get('missing'))
                else 'Skill screening is still being evaluated.'
            ),
        },
        {
            'title': 'Experience Match',
            'badge_class': (
                'check-pass'
                if experience_check.get('passed') is True
                else 'check-fail'
                if experience_check.get('passed') is False
                else 'check-pending'
            ),
            'badge_label': (
                'Passed'
                if experience_check.get('passed') is True
                else 'Needs Attention'
                if experience_check.get('passed') is False
                else 'In Review'
            ),
            'summary': (
                f"{experience_check.get('detected_years', 0)} year(s) detected against "
                f"{experience_check.get('required_years', 0)} year(s) required."
            ),
        },
        {
            'title': 'Education Match',
            'badge_class': (
                'check-pass'
                if education_check.get('passed') is True
                else 'check-fail'
                if education_check.get('passed') is False
                else 'check-pending'
            ),
            'badge_label': (
                'Passed'
                if education_check.get('passed') is True
                else 'Needs Attention'
                if education_check.get('passed') is False
                else 'In Review'
            ),
            'summary': (
                'Education requirement satisfied.'
                if education_check.get('passed') is True
                else 'Missing education requirement: ' + ', '.join(_clean_text_list(education_check.get('missing')))
                if _clean_text_list(education_check.get('missing'))
                else 'Education screening is still being evaluated.'
            ),
        },
    ]

    if screening_error:
        checks = [
            {
                'title': 'Automatic Screening',
                'badge_class': 'check-fail',
                'badge_label': 'Needs Attention',
                'summary': screening_error,
            }
        ]

    score_cards = []
    for title, details in (
        ('Required Skills', score_breakdown.get('required_skills')),
        ('Preferred Skills', score_breakdown.get('preferred_skills')),
        ('Experience', score_breakdown.get('experience')),
        ('Education', score_breakdown.get('education')),
        ('Role Context', score_breakdown.get('jd_context')),
    ):
        if not details:
            continue

        matched_items = _clean_text_list(details.get('matched'))
        missing_items = _clean_text_list(details.get('missing'))
        required_items = _clean_text_list(details.get('required'))
        footnote = ''

        if 'required_years' in details:
            footnote = (
                f"{details.get('detected_years', 0)} year(s) detected, "
                f"{details.get('required_years', 0)} year(s) required."
            )
        elif title == 'Role Context':
            role_keywords = _clean_text_list(details.get('job_keywords'))
            footnote = f"{len(matched_items)} of {len(role_keywords)} role keyword(s) matched."
        elif required_items:
            footnote = f"{len(matched_items)} of {len(required_items)} requirement(s) matched."

        score_cards.append(
            {
                'title': title,
                'weighted_score': details.get('weighted_score'),
                'matched_items': matched_items,
                'missing_items': missing_items,
                'footnote': footnote,
            }
        )

    if application.status == 'Accepted':
        final_step_title = 'Next Round Unlocked'
        final_step_detail = (
            'An assessment has already been assigned for this application.'
            if assessment_assigned
            else 'Recruiter follow-up or assessment instructions will appear soon.'
        )
        final_step_state = 'completed'
    elif application.status == 'Rejected':
        final_step_title = 'Application Closed'
        final_step_detail = 'This application ended after the screening review.'
        final_step_state = 'completed'
    else:
        final_step_title = 'Decision Pending'
        final_step_detail = 'The final decision will appear here once review is complete.'
        final_step_state = 'active'

    screening_step_state = 'completed'
    screening_step_detail = 'Resume screening finished and the match details are available.'
    if screening_error or application.status == 'In-Process':
        screening_step_state = 'active'
        screening_step_detail = (
            'Screening hit an issue and may need manual review.'
            if screening_error
            else 'Your resume is currently being screened against the job requirements.'
        )

    status_steps = [
        {
            'title': 'Application Submitted',
            'detail': f"Submitted on {application.applied_at.strftime('%b %d, %Y')}.",
            'state': 'completed',
        },
        {
            'title': 'Screening Review',
            'detail': screening_step_detail,
            'state': screening_step_state,
        },
        {
            'title': final_step_title,
            'detail': final_step_detail,
            'state': final_step_state,
        },
    ]

    return {
        'status_theme': status_content['theme'],
        'status_headline': status_content['headline'],
        'status_summary': status_content['summary'],
        'screening_error': screening_error,
        'status_steps': status_steps,
        'mandatory_checks': checks,
        'score_cards': score_cards,
        'candidate_skill_tags': _clean_text_list(screening_details.get('candidate_skills')),
        'assessment_assigned': assessment_assigned,
    }


# Candidate Views
class CandidateDashboardView(CandidateOnlyMixin, TemplateView):
    template_name = 'candidate/dashboard.html'

    @staticmethod
    def _latest_application_per_job(applications):
        unique_applications = []
        seen_jobs = set()

        for application in applications:
            if application.job_id in seen_jobs:
                continue
            seen_jobs.add(application.job_id)
            unique_applications.append(application)

        return unique_applications

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        context.update(build_candidate_page_context(user))
        applications_qs = Application.objects.filter(candidate=user)
        unread_qs = Notification.objects.filter(user=user, is_read=False)
        recent_applications = backfill_application_screening(list(
            applications_qs.select_related('job', 'analysis').order_by('-applied_at')[:10]
        ))
        context['applications'] = self._latest_application_per_job(recent_applications)[:5]
        context['applied_count'] = applications_qs.count()
        context['accepted_count'] = applications_qs.filter(status='Accepted').count()
        context['in_process_count'] = applications_qs.filter(status='In-Process').count()
        context['recent_notifications'] = unread_qs.order_by('-created_at')[:5]

        if context['profile_resume_uploaded']:
            if context['profile_skills_count'] or context['profile_experience_years']:
                context['resume_summary_title'] = 'Resume analysis available'
                context['resume_summary_detail'] = (
                    f"Detected {context['profile_skills_count']} skill(s) and "
                    f"{context['profile_experience_years']} year(s) of experience."
                )
            else:
                context['resume_summary_title'] = 'Resume uploaded'
                context['resume_summary_detail'] = 'Your resume is saved in your profile and ready for applications.'
        else:
            context['resume_summary_title'] = 'No resume uploaded'
            context['resume_summary_detail'] = 'Upload your resume in Profile to enable job ranking and applications.'

        return context


class CandidateProfileView(CandidateOnlyMixin, TemplateView):
    template_name = 'candidate/profile.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(build_candidate_page_context(self.request.user))
        profile = context['candidate_sidebar_profile']
        context['profile'] = profile
        context['profile_photo_url'] = ''
        context['profile_photo_notice'] = ''
        context['profile_resume_name'] = Path(profile.resume.name).name if profile.resume else ''

        if profile.profile_photo and profile.profile_photo_verified:
            try:
                context['profile_photo_url'] = profile.profile_photo.url
            except Exception:
                context['profile_photo_notice'] = (
                    'Your saved profile photo could not be loaded. Upload it again to refresh the photo.'
                )
        elif profile.profile_photo and not profile.profile_photo_verified:
            context['profile_photo_notice'] = (
                'Previous photo hidden until a newly uploaded image passes profile-photo validation.'
            )

        return context


class CandidateApplicationsView(CandidateOnlyMixin, TemplateView):
    template_name = 'candidate/applications.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        context.update(build_candidate_page_context(user))
        applications = list(
            Application.objects.filter(candidate=user)
            .select_related('job', 'analysis')
            .order_by('-applied_at')
        )
        screened_applications = backfill_application_screening(applications)
        context['applications'] = CandidateDashboardView._latest_application_per_job(screened_applications)
        return context


class CandidateApplicationStatusView(CandidateOnlyMixin, DetailView):
    model = Application
    template_name = 'candidate/application_status.html'
    context_object_name = 'application'

    def get_queryset(self):
        return (
            Application.objects.filter(candidate=self.request.user)
            .select_related('job', 'job__recruiter', 'analysis')
            .order_by('-applied_at')
        )

    def get_object(self, queryset=None):
        application = super().get_object(queryset)
        application = backfill_application_screening([application])[0]
        application.refresh_from_db()
        return application

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(build_candidate_page_context(self.request.user))
        context.update(build_application_status_context(context['application']))
        return context


class CandidateAssessmentDashboardView(CandidateOnlyMixin, TemplateView):
    template_name = 'candidate/assessments.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(build_candidate_page_context(self.request.user))
        context['assessments'] = Assessment.objects.filter(job__applications__candidate=self.request.user).select_related(
            
            
            'job__recruiter',
        ).order_by('-created_at')
        return context


class CandidateNotificationsView(CandidateOnlyMixin, TemplateView):
    template_name = 'candidate/notifications.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        context.update(build_candidate_page_context(user))
        notifications = Notification.objects.filter(user=user).order_by('-created_at')
        context['notifications'] = notifications

        unread_queryset = Notification.objects.filter(user=user, is_read=False)
        context['unread_notifications_count'] = 0
        unread_queryset.update(is_read=True)
        return context


class CandidateSettingsView(CandidateOnlyMixin, TemplateView):
    template_name = 'candidate/settings.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        context.update(build_candidate_page_context(user))
        context['total_applications'] = Application.objects.filter(candidate=user).count()
        context['candidate_joined_on'] = user.date_joined
        return context


class CandidateFeedbackView(CandidateOnlyMixin, TemplateView):
    template_name = 'candidate/feedback.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(build_candidate_page_context(self.request.user))
        context['feedbacks'] = Feedback.objects.filter(user=self.request.user)
        return context

    def post(self, request, *args, **kwargs):
        subject = (request.POST.get('subject') or '').strip()
        message = (request.POST.get('message') or '').strip()
        rating_raw = (request.POST.get('rating') or '').strip()

        try:
            rating = int(rating_raw)
        except (TypeError, ValueError):
            rating = None

        if subject and message and rating in {1, 2, 3, 4, 5}:
            Feedback.objects.create(
                user=request.user,
                subject=subject,
                message=message,
                rating=rating,
            )
            return redirect('candidate-feedback')
        return self.get(request, *args, **kwargs)


# Recruiter Views
class RecruiterFeedbackView(RecruiterOnlyMixin, TemplateView):
    template_name = 'recruiter/feedback.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        RecruiterProfile.objects.get_or_create(
            user=self.request.user,
            defaults={
                'company_name': self.request.user.username,
                'designation': 'Recruiter',
                'is_verified': True,
            },
        )
        context['feedbacks'] = Feedback.objects.filter(user=self.request.user)
        return context

    def post(self, request, *args, **kwargs):
        subject = (request.POST.get('subject') or '').strip()
        message = (request.POST.get('message') or '').strip()
        if subject and message:
            Feedback.objects.create(
                user=request.user,
                subject=subject,
                message=message,
            )
            return redirect('recruiter-feedback')
        return self.get(request, *args, **kwargs)


class RecruiterDashboardView(RecruiterOnlyMixin, TemplateView):
    template_name = 'recruiter/dashboard.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        profile, _ = RecruiterProfile.objects.get_or_create(
            user=self.request.user,
            defaults={
                'company_name': self.request.user.username,
                'designation': 'Recruiter',
                'is_verified': True,
            },
        )
        jobs = Job.objects.filter(recruiter=self.request.user)
        applications = backfill_application_screening(list(
            Application.objects.filter(job__recruiter=self.request.user)
            .select_related('job', 'candidate', 'analysis')
            .order_by('-applied_at')
        ))
        scored_applications = [
            application
            for application in applications
            if application.status != 'Rejected' and (application.suitability_score or 0) > 0
        ]
        avg_score = None
        if scored_applications:
            avg_score = round(
                sum(application.suitability_score for application in scored_applications) / len(scored_applications),
                1,
            )
        recommended_apps = sorted(
            scored_applications,
            key=lambda application: (application.suitability_score, application.applied_at),
            reverse=True,
        )[:10]
        context['profile'] = profile
        context['active_jobs_count'] = jobs.count()
        context['total_apps_count'] = len(applications)
        context['high_matches'] = sum(
            1 for application in applications
            if application.status != 'Rejected' and (application.suitability_score or 0) >= 75
        )
        context['avg_score'] = avg_score
        context['recent_apps'] = recommended_apps[:10]
        return context


class RecruiterPostJobView(RecruiterOnlyMixin, TemplateView):
    template_name = 'recruiter/post_job.html'


class RecruiterManageJobsView(RecruiterOnlyMixin, TemplateView):
    template_name = 'recruiter/manage_jobs.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['jobs'] = Job.objects.filter(recruiter=self.request.user)
        return context


class RecruiterApplicationsView(RecruiterOnlyMixin, TemplateView):
    template_name = 'recruiter/applications.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        applications = list(
            Application.objects.filter(job__recruiter=self.request.user)
            .select_related('job', 'candidate', 'analysis')
            .order_by('-applied_at')
        )
        context['applications'] = backfill_application_screening(applications)
        return context


class RecruiterAssessmentView(RecruiterOnlyMixin, TemplateView):
    template_name = 'recruiter/assessments.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['applications'] = Application.objects.filter(job__recruiter=self.request.user).select_related('candidate', 'job').order_by('-applied_at')
        selected_app_id = (self.request.GET.get('application') or '').strip()
        
        assessments_qs = Assessment.objects.filter(job__recruiter=self.request.user)
        if selected_app_id and selected_app_id.isdigit():
            assessments_qs = assessments_qs.filter(job__applications__id=selected_app_id)
            
        context['assessments'] = assessments_qs.select_related(
            
            'job__applications__candidate',
            
            
        ).order_by('-created_at')
        context['selected_application_id'] = selected_app_id
        question_error = False
        question_cards = []
        try:
            questions = Question.objects.filter(created_by=self.request.user).order_by('-created_at')
            for question in questions:
                options = []
                if question.options:
                    try:
                        options = json.loads(question.options)
                    except Exception:
                        options = [opt.strip() for opt in question.options.split(',') if opt.strip()]
                labeled_options = []
                for idx, option in enumerate(options[:4]):
                    labeled_options.append({
                        'label': chr(65 + idx),
                        'text': option,
                        'is_correct': option == (question.correct_answer or ''),
                    })
                question_cards.append({
                    'question': question,
                    'options': labeled_options,
                    'correct': question.correct_answer,
                })
        except OperationalError:
            question_error = True
        context['question_cards'] = question_cards[:6]
        context['question_count'] = len(question_cards)
        context['question_error'] = question_error
        return context


class RecruiterApplicationDetailView(RecruiterOnlyMixin, DetailView):
    model = Application
    template_name = 'recruiter/profile_view.html'
    context_object_name = 'application'

    def get_queryset(self):
        return (
            Application.objects.filter(job__recruiter=self.request.user)
            .select_related('job', 'candidate', 'analysis')
            .order_by('-applied_at')
        )

    def get_object(self, queryset=None):
        application = super().get_object(queryset)
        try:
            run_application_screening(application)
        except Exception:
            application = backfill_application_screening([application])[0]
        return application



class RecruiterAnalyticsView(RecruiterOnlyMixin, TemplateView):
    template_name = 'recruiter/analytics.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        jobs = Job.objects.filter(recruiter=self.request.user)
        applications = list(
            Application.objects.filter(job__recruiter=self.request.user)
            .select_related('job', 'candidate', 'analysis')
            .order_by('-applied_at')
        )
        applications = backfill_application_screening(applications)

        total_apps = len(applications)
        accepted_count = sum(1 for app in applications if app.status == 'Accepted')
        rejected_count = sum(1 for app in applications if app.status == 'Rejected')
        in_process_count = sum(1 for app in applications if app.status == 'In-Process')
        avg_score = (
            sum(app.suitability_score for app in applications) / total_apps
            if total_apps else 0.0
        )

        if total_apps > 0:
            accepted_pct = round((accepted_count / total_apps) * 100, 1)
            rejected_pct = round((rejected_count / total_apps) * 100, 1)
            in_process_pct = round((in_process_count / total_apps) * 100, 1)
        else:
            accepted_pct = rejected_pct = in_process_pct = 0

        top_jobs = (
            jobs.annotate(
                applications_count=Count('applications'),
                avg_job_score=Avg('applications__suitability_score'),
            )
            .order_by('-applications_count', '-created_at')[:10]
        )

        context.update(
            {
                'total_jobs': jobs.count(),
                'total_apps': total_apps,
                'accepted_count': accepted_count,
                'rejected_count': rejected_count,
                'in_process_count': in_process_count,
                'avg_score': round(avg_score, 1),
                'accepted_pct': accepted_pct,
                'rejected_pct': rejected_pct,
                'in_process_pct': in_process_pct,
                'top_jobs': top_jobs,
            }
        )
        return context


class RecruiterProfileView(RecruiterOnlyMixin, TemplateView):
    template_name = 'recruiter/profile.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        profile, _ = RecruiterProfile.objects.get_or_create(
            user=self.request.user,
            defaults={
                'company_name': self.request.user.username,
                'designation': 'Recruiter',
                'is_verified': True,
            },
        )
        context['profile'] = profile
        return context


class RecruiterSettingsView(RecruiterOnlyMixin, TemplateView):
    template_name = 'recruiter/settings.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        profile, _ = RecruiterProfile.objects.get_or_create(
            user=self.request.user,
            defaults={
                'company_name': self.request.user.username,
                'designation': 'Recruiter',
                'is_verified': True,
            },
        )
        context['profile'] = profile
        context['total_jobs'] = Job.objects.filter(recruiter=self.request.user).count()
        context['total_applications'] = Application.objects.filter(job__recruiter=self.request.user).count()
        context['unread_notifications_count'] = Notification.objects.filter(
            user=self.request.user,
            is_read=False,
        ).count()
        return context


class RecruiterNotificationsView(RecruiterOnlyMixin, TemplateView):
    template_name = 'recruiter/notifications.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        notifications = Notification.objects.filter(user=self.request.user).order_by('-created_at')
        context['notifications'] = notifications
        Notification.objects.filter(user=self.request.user, is_read=False).update(is_read=True)
        return context


# Admin Views
class AdminDashboardView(AdminOnlyMixin, TemplateView):
    template_name = 'admin/dashboard.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        total_candidates = User.objects.filter(role='candidate').count()
        total_recruiters = User.objects.filter(role='recruiter').count()
        active_jobs_count = Job.objects.filter(is_active=True).count()
        total_apps = Application.objects.count()

        context['total_users'] = User.objects.count()
        context['total_recruiters'] = total_recruiters
        context['total_candidates'] = total_candidates
        context['total_jobs'] = active_jobs_count
        context['total_apps'] = total_apps
        context['shortlisted_count'] = Application.objects.filter(status='Accepted').count()
        context['recent_jobs'] = Job.objects.select_related('recruiter').order_by('-created_at')[:5]
        context['recent_applications'] = Application.objects.select_related('job', 'candidate').order_by('-applied_at')[:5]
        context['recent_notifications'] = Notification.objects.select_related('user').order_by('-created_at')[:5]
        return context


class AdminManageCandidatesView(AdminOnlyMixin, TemplateView):
    template_name = 'admin/manage_candidates.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        search_query = (self.request.GET.get('q') or '').strip()
        candidates = User.objects.filter(role='candidate')

        if search_query:
            candidates = candidates.filter(
                Q(username__icontains=search_query) | Q(email__icontains=search_query)
            )

        context['candidates'] = candidates.annotate(applications_count=Count('applications')).order_by('-date_joined')
        context['search_query'] = search_query
        return context


class AdminManageRecruitersView(AdminOnlyMixin, TemplateView):
    template_name = 'admin/manage_recruiters.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        recruiters = User.objects.filter(role='recruiter').order_by('-date_joined')
        for recruiter in recruiters:
            RecruiterProfile.objects.get_or_create(
                user=recruiter,
                defaults={
                    'company_name': recruiter.username,
                    'designation': 'Recruiter',
                },
            )

        context['recruiters'] = User.objects.filter(role='recruiter').select_related('recruiter_profile').annotate(jobs_count=Count('jobs')).order_by('-date_joined')
        return context


class AdminManageJobsView(AdminOnlyMixin, TemplateView):
    template_name = 'admin/manage_jobs.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['jobs'] = Job.objects.select_related('recruiter').annotate(applications_count=Count('applications')).order_by('-created_at')
        return context


class AdminAnalyticsView(AdminOnlyMixin, TemplateView):
    template_name = 'admin/analytics.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        total_apps = Application.objects.count()
        accepted_count = Application.objects.filter(status='Accepted').count()
        rejected_count = Application.objects.filter(status='Rejected').count()
        in_process_count = Application.objects.filter(status='In-Process').count()

        if total_apps:
            accepted_pct = round((accepted_count / total_apps) * 100, 1)
            rejected_pct = round((rejected_count / total_apps) * 100, 1)
            in_process_pct = round((in_process_count / total_apps) * 100, 1)
        else:
            accepted_pct = rejected_pct = in_process_pct = 0

        skill_counts = {}
        for job in Job.objects.filter(is_active=True).only('required_skills'):
            for raw_skill in (job.required_skills or []):
                skill_name = str(raw_skill).strip()
                if skill_name:
                    skill_counts[skill_name] = skill_counts.get(skill_name, 0) + 1
        popular_skills = sorted(skill_counts.items(), key=lambda item: (-item[1], item[0].lower()))[:8]

        ai_issue_count = 0
        for app in Application.objects.only('screening_details'):
            details = app.screening_details or {}
            if isinstance(details, dict) and details.get('error'):
                ai_issue_count += 1

        # Usage Chart Data (Last 7 Days)
        seven_days_ago = timezone.now().date() - timedelta(days=6)
        
        # Candidate Usage (Applications per day)
        candidate_usage_qs = (
            Application.objects.filter(applied_at__date__gte=seven_days_ago)
            .annotate(date=TruncDate('applied_at'))
            .values('date')
            .annotate(count=Count('id'))
            .order_by('date')
        )
        
        # Recruiter Usage (Jobs per day)
        recruiter_usage_qs = (
            Job.objects.filter(created_at__date__gte=seven_days_ago)
            .annotate(date=TruncDate('created_at'))
            .values('date')
            .annotate(count=Count('id'))
            .order_by('date')
        )

        # Build chart labels and data lists
        chart_labels = [(seven_days_ago + timedelta(days=i)).strftime('%b %d') for i in range(7)]
        candidate_data = [0] * 7
        recruiter_data = [0] * 7
        
        date_to_idx = { (seven_days_ago + timedelta(days=i)): i for i in range(7) }
        
        for item in candidate_usage_qs:
            idx = date_to_idx.get(item['date'])
            if idx is not None:
                candidate_data[idx] = item['count']
                
        for item in recruiter_usage_qs:
            idx = date_to_idx.get(item['date'])
            if idx is not None:
                recruiter_data[idx] = item['count']

        context.update(
            {
                'total_apps': total_apps,
                'accepted_count': accepted_count,
                'rejected_count': rejected_count,
                'in_process_count': in_process_count,
                'accepted_pct': accepted_pct,
                'rejected_pct': rejected_pct,
                'in_process_pct': in_process_pct,
                'popular_skills': popular_skills,
                'total_candidates': User.objects.filter(role='candidate').count(),
                'total_recruiters': User.objects.filter(role='recruiter').count(),
                'active_jobs_count': Job.objects.filter(is_active=True).count(),
                'ai_issue_count': ai_issue_count,
                'chart_labels': chart_labels,
                'candidate_usage_data': candidate_data,
                'recruiter_usage_data': recruiter_data,
            }
        )
        return context


class AdminNotificationsView(AdminOnlyMixin, TemplateView):
    template_name = 'admin/notifications.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        Notification.objects.filter(user=self.request.user, is_read=False).update(is_read=True)
        context['notifications'] = Notification.objects.select_related('user').order_by('-created_at')[:50]
        return context


class AdminSettingsView(AdminOnlyMixin, TemplateView):
    template_name = 'admin/settings.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        try:
            context['messages'] = get_messages(self.request)
        except Exception:
            context.setdefault('messages', ())
        context['admin_alias'] = self.request.user.username
        context['password_feedback'] = self.request.session.pop(PASSWORD_FEEDBACK_KEY, None)
        return context

    def post(self, request, *args, **kwargs):
        return self._handle_password_change(request)

    def _handle_password_change(self, request):
        current_password = request.POST.get('current_password', '').strip()
        new_password = request.POST.get('new_password', '').strip()
        confirm_password = request.POST.get('confirm_password', '').strip()

        if not current_password or not new_password or not confirm_password:
            return self._store_feedback(request, "Please fill in all password fields.", "danger")

        if not request.user.check_password(current_password):
            return self._store_feedback(request, "Current password is incorrect.", "danger")

        if new_password != confirm_password:
            return self._store_feedback(request, "New password and confirmation do not match.", "danger")

        if len(new_password) < 8:
            return self._store_feedback(request, "New password should be at least 8 characters long.", "danger")

        request.user.set_password(new_password)
        request.user.save()
        update_session_auth_hash(request, request.user)
        return self._store_feedback(request, "Security password updated successfully.", "success")

    def _store_feedback(self, request, message, level):
        request.session[PASSWORD_FEEDBACK_KEY] = {"level": level, "message": message}
        if level == "success":
            messages.success(request, message)
        else:
            messages.error(request, message)
        return redirect('admin-settings')


class AdminFeedbackListView(AdminOnlyMixin, ListView):
    model = Feedback
    template_name = 'admin/feedback_list.html'
    context_object_name = 'feedbacks'


class AdminFeedbackDetailView(AdminOnlyMixin, TemplateView):
    template_name = 'admin/feedback_detail.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['feedback'] = Feedback.objects.get(pk=self.kwargs['pk'])
        return context

    def post(self, request, *args, **kwargs):
        feedback = Feedback.objects.get(pk=self.kwargs['pk'])
        response = request.POST.get('admin_response')
        if response:
            feedback.admin_response = response
            feedback.is_resolved = True
            feedback.save()

            Notification.objects.create(
                user=feedback.user,
                title="Feedback Response",
                message=f"Admin has responded to your feedback: {feedback.subject}"
            )
        return redirect('admin-feedback-list')
