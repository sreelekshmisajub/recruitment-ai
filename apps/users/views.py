from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from rest_framework import permissions, status, viewsets
from rest_framework.authentication import SessionAuthentication
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from apps.notifications.models import Notification
from ml_engine.parser import ResumeParser

from .models import CandidateProfile, RecruiterProfile, User
from .resume_identity import validate_resume_owner
from .resume_text import extract_resume_text_from_path, extract_resume_text_from_uploaded
from .serializers import CandidateProfileSerializer, RecruiterProfileSerializer, UserSerializer


class CsrfExemptSessionAuthentication(SessionAuthentication):
    def enforce_csrf(self, request):
        return


class UserViewSet(viewsets.ModelViewSet):
    queryset = User.objects.all()
    serializer_class = UserSerializer
    authentication_classes = (CsrfExemptSessionAuthentication,)
    parser_classes = (JSONParser, FormParser, MultiPartParser)
    http_method_names = ['get', 'post', 'patch', 'head', 'options']

    def get_permissions(self):
        if self.action in ['create', 'login']:
            return [permissions.AllowAny()]
        return [permissions.IsAuthenticated()]

    def _ensure_admin(self, request):
        if not request.user.is_authenticated or (request.user.role != 'admin' and not request.user.is_staff):
            raise PermissionDenied('Admin access required.')

    def _parse_bool(self, value):
        if isinstance(value, bool):
            return value
        if value is None:
            return None
        normalized = str(value).strip().lower()
        if normalized in {'true', '1', 'yes'}:
            return True
        if normalized in {'false', '0', 'no'}:
            return False
        return None

    def _normalize_candidate_profile_data(self, request):
        if not hasattr(request.data, 'lists'):
            return request.data

        payload = {}
        for key, values in request.data.lists():
            if key == 'skills':
                continue
            payload[key] = values[-1] if values else ''

        for key, uploaded_file in request.FILES.items():
            payload[key] = uploaded_file

        if hasattr(request.data, 'getlist'):
            raw_skills = request.data.getlist('skills')
            if raw_skills:
                normalized_skills = []
                for entry in raw_skills:
                    for part in str(entry or '').split(','):
                        skill = part.strip()
                        if skill:
                            normalized_skills.append(skill)
                payload['skills'] = normalized_skills

        return payload

    def list(self, request, *args, **kwargs):
        self._ensure_admin(request)
        queryset = self.filter_queryset(self.get_queryset().order_by('-date_joined'))
        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)

    def retrieve(self, request, *args, **kwargs):
        self._ensure_admin(request)
        return Response(self.get_serializer(self.get_object()).data)

    def partial_update(self, request, *args, **kwargs):
        raise PermissionDenied('Direct user updates are not available. Use profile or admin actions.')

    def update(self, request, *args, **kwargs):
        return self.partial_update(request, *args, **kwargs)

    @action(detail=False, methods=['post'], permission_classes=[permissions.AllowAny()])
    def login(self, request):
        identifier = (request.data.get('username') or request.data.get('email') or '').strip()
        password = request.data.get('password') or ''
        role = (request.data.get('role') or '').strip().lower()
        allowed_roles = {choice[0] for choice in User.ROLE_CHOICES}

        if not identifier:
            return Response({'username': 'Enter your username or email address.'}, status=status.HTTP_400_BAD_REQUEST)
        if len(identifier) > 254:
            return Response({'username': 'Username or email must be 254 characters or fewer.'}, status=status.HTTP_400_BAD_REQUEST)
        if '@' in identifier:
            try:
                validate_email(identifier)
            except DjangoValidationError:
                return Response({'username': 'Enter a valid email address.'}, status=status.HTTP_400_BAD_REQUEST)

        if not password:
            return Response({'password': 'Enter your password.'}, status=status.HTTP_400_BAD_REQUEST)
        if len(password) < 8:
            return Response({'password': 'Password must be at least 8 characters long.'}, status=status.HTTP_400_BAD_REQUEST)

        if role and role not in allowed_roles:
            return Response({'role': 'Select a valid account type.'}, status=status.HTTP_400_BAD_REQUEST)

        user = authenticate(username=identifier, password=password)

        # Allow login using email as well.
        if not user and '@' in identifier:
            account = User.objects.filter(email__iexact=identifier).first()
            if account:
                user = authenticate(username=account.username, password=password)

        if user:
            if not user.is_active:
                return Response(
                    {'error': 'Your account is inactive. Contact support or an administrator.'},
                    status=status.HTTP_403_FORBIDDEN,
                )

            if role == 'admin' and not (user.is_staff or user.role == 'admin'):
                return Response({'role': 'This account does not have admin access.'}, status=status.HTTP_403_FORBIDDEN)

            if role in {'candidate', 'recruiter'} and user.role != role:
                return Response(
                    {'role': f'This account is registered as a {user.role}. Select the correct role to sign in.'},
                    status=status.HTTP_403_FORBIDDEN,
                )

            login(request, user)
            if user.role == 'candidate':
                CandidateProfile.objects.get_or_create(user=user)
            elif user.role == 'recruiter':
                RecruiterProfile.objects.get_or_create(
                    user=user,
                    defaults={
                        'company_name': user.username,
                        'designation': 'Recruiter',
                        'is_verified': True,
                    },
                )
            return Response(UserSerializer(user).data)

        return Response(
            {'error': 'Invalid credentials. Use your username or registered email.'},
            status=status.HTTP_401_UNAUTHORIZED,
        )

    @action(detail=False, methods=['post'])
    def logout(self, request):
        logout(request)
        return Response({'message': 'Logged out successfully'})

    @action(detail=False, methods=['post'], url_path='change-password')
    def change_password(self, request):
        user = request.user
        old_password = request.data.get('old_password')
        new_password = request.data.get('new_password')

        if not old_password or not new_password:
            return Response({'error': 'Old and new passwords are required.'}, status=status.HTTP_400_BAD_REQUEST)

        if not user.check_password(old_password):
            return Response({'old_password': 'Old password do not match.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            validate_password(new_password, user=user)
        except DjangoValidationError as e:
            return Response({'new_password': list(e.messages)}, status=status.HTTP_400_BAD_REQUEST)

        user.set_password(new_password)
        user.save()
        login(request, user)  # Keep the user logged in
        return Response({'message': 'Password changed successfully.'})

    @action(detail=False, methods=['post'], url_path='deactivate')
    def deactivate(self, request):
        user = request.user
        user.is_active = False
        user.save()
        logout(request)
        return Response({'message': 'Account deactivated successfully.'})

    @action(detail=False, methods=['get'])
    def admin_users(self, request):
        self._ensure_admin(request)

        role = (request.query_params.get('role') or '').strip().lower()
        queryset = User.objects.all().order_by('-date_joined')
        if role in {'candidate', 'recruiter', 'admin'}:
            queryset = queryset.filter(role=role)

        users = []
        for user in queryset:
            profile_data = {}
            if user.role == 'recruiter':
                profile = RecruiterProfile.objects.filter(user=user).first()
                profile_data = {
                    'recruiter_id': profile.recruiter_uid if profile else '',
                    'company_name': profile.company_name if profile else '',
                    'is_verified': bool(profile.is_verified) if profile else False,
                }

            users.append(
                {
                    'id': user.id,
                    'username': user.username,
                    'email': user.email,
                    'role': user.role,
                    'is_active': user.is_active,
                    'date_joined': user.date_joined,
                    **profile_data,
                }
            )

        return Response(users)

    @action(detail=True, methods=['patch'], url_path='status')
    def set_status(self, request, pk=None):
        self._ensure_admin(request)
        target_user = self.get_object()

        parsed_status = self._parse_bool(request.data.get('is_active'))
        if parsed_status is None:
            return Response({'error': 'is_active must be true or false.'}, status=status.HTTP_400_BAD_REQUEST)

        if target_user.id == request.user.id and not parsed_status:
            return Response({'error': 'Admin cannot deactivate own account.'}, status=status.HTTP_400_BAD_REQUEST)

        target_user.is_active = parsed_status
        target_user.save(update_fields=['is_active'])

        Notification.objects.create(
            user=target_user,
            title='Account Status Updated',
            message='Your account is now active.' if parsed_status else 'Your account has been deactivated by admin.',
        )

        return Response(
            {
                'id': target_user.id,
                'username': target_user.username,
                'is_active': target_user.is_active,
            }
        )

    @action(detail=True, methods=['patch'], url_path='verify-recruiter')
    def verify_recruiter(self, request, pk=None):
        self._ensure_admin(request)
        target_user = self.get_object()

        if target_user.role != 'recruiter':
            return Response({'error': 'Verification is available only for recruiter accounts.'}, status=status.HTTP_400_BAD_REQUEST)

        is_verified = self._parse_bool(request.data.get('is_verified'))
        if is_verified is None:
            is_verified = True

        profile, _ = RecruiterProfile.objects.get_or_create(
            user=target_user,
            defaults={
                'company_name': (request.data.get('company_name') or target_user.username).strip() or target_user.username,
                'designation': 'Recruiter',
            },
        )
        profile.is_verified = is_verified
        profile.save(update_fields=['is_verified'])

        Notification.objects.create(
            user=target_user,
            title='Recruiter Verification Updated',
            message='Your recruiter account is verified.' if is_verified else 'Your recruiter account verification was removed by admin.',
        )

        return Response(
            {
                'id': target_user.id,
                'username': target_user.username,
                'is_verified': profile.is_verified,
            }
        )

    @action(detail=False, methods=['get', 'patch'])
    def profile(self, request):
        if request.user.role == 'candidate':
            profile, _ = CandidateProfile.objects.get_or_create(user=request.user)

            if request.method == 'GET':
                return Response(CandidateProfileSerializer(profile).data)

            uploaded_resume = request.FILES.get('resume')
            raw_text = None

            if uploaded_resume:
                raw_text = extract_resume_text_from_uploaded(uploaded_resume)

                ownership_result = validate_resume_owner(raw_text, request.user)
                if not ownership_result['is_match']:
                    Notification.objects.create(
                        user=request.user,
                        title='Resume Upload Rejected',
                        message=ownership_result['reason'],
                    )
                    return Response(
                        {
                            'error': 'Resume rejected due to name mismatch.',
                            'reason': ownership_result['reason'],
                            'detected_name': ownership_result['detected_name'],
                            'candidate_name': request.user.username,
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )

            serializer_payload = self._normalize_candidate_profile_data(request)
            serializer = CandidateProfileSerializer(profile, data=serializer_payload, partial=True)
            serializer.is_valid(raise_exception=True)
            profile = serializer.save()

            if uploaded_resume:
                try:
                    if raw_text is None and profile.resume:
                        raw_text = extract_resume_text_from_path(profile.resume.path)

                    parsed_profile = ResumeParser().parse(raw_text or '')
                    profile.parsed_skills = parsed_profile.get('skills', [])
                    profile.parsed_education = parsed_profile.get('education', [])
                    profile.parsed_experience_years = parsed_profile.get('experience_years', 0)

                    # Keep profile fields in sync if user left them blank.
                    if not profile.skills:
                        profile.skills = parsed_profile.get('skills', [])
                    if not profile.education_summary and profile.parsed_education:
                        profile.education_summary = ' | '.join(profile.parsed_education[:3])
                    if not profile.total_experience_years:
                        profile.total_experience_years = profile.parsed_experience_years

                    profile.save()

                    Notification.objects.create(
                        user=request.user,
                        title='Resume Processed',
                        message='Your uploaded resume was parsed and your profile insights were updated.',
                    )
                except Exception:
                    Notification.objects.create(
                        user=request.user,
                        title='Resume Processing Issue',
                        message='Your profile was saved, but resume parsing is pending. Please try uploading again.',
                    )

            return Response(CandidateProfileSerializer(profile).data)

        if request.user.role == 'recruiter':
            profile, _ = RecruiterProfile.objects.get_or_create(
                user=request.user,
                defaults={
                    'company_name': request.user.username,
                    'designation': 'Recruiter',
                    'is_verified': True,
                },
            )

            if request.method == 'GET':
                return Response(RecruiterProfileSerializer(profile).data)

            serializer = RecruiterProfileSerializer(profile, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            profile = serializer.save()
            return Response(RecruiterProfileSerializer(profile).data)

        return Response(UserSerializer(request.user).data)
