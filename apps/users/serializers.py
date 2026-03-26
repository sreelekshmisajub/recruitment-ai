import re
from pathlib import Path
from urllib.parse import urlparse

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from .image_validation import validate_human_profile_photo
from .models import CandidateProfile, RecruiterProfile, User


def build_username(raw_username: str) -> str:
    cleaned = (raw_username or '').strip()
    if not cleaned:
        return ''

    # Allow users to type full names; normalize to Django-friendly usernames.
    normalized = re.sub(r'\s+', '_', cleaned)
    normalized = re.sub(r'[^\w.@+-]', '', normalized)
    normalized = normalized.strip('._')

    return normalized


class UserSerializer(serializers.ModelSerializer):
    username = serializers.CharField(required=True, allow_blank=False, trim_whitespace=True, min_length=3, max_length=150)
    email = serializers.EmailField(required=True, allow_blank=False)
    password = serializers.CharField(write_only=True, trim_whitespace=False, min_length=8)
    role = serializers.ChoiceField(choices=User.ROLE_CHOICES, default='candidate')
    candidate_id = serializers.CharField(source='candidate_profile.candidate_uid', read_only=True)
    recruiter_id = serializers.CharField(source='recruiter_profile.recruiter_uid', read_only=True)
    company_name = serializers.CharField(write_only=True, required=False, allow_blank=True, max_length=200)
    company_website = serializers.URLField(write_only=True, required=False, allow_blank=True)
    designation = serializers.CharField(write_only=True, required=False, allow_blank=True)

    class Meta:
        model = User
        fields = (
            'id',
            'username',
            'email',
            'password',
            'role',
            'phone',
            'candidate_id',
            'recruiter_id',
            'company_name',
            'company_website',
            'designation',
        )

    def validate_role(self, value):
        if value == 'admin':
            raise serializers.ValidationError('Admin accounts cannot be created through public registration.')
        return value

    def validate_username(self, value):
        normalized = build_username(value)
        if not normalized:
            raise serializers.ValidationError('Enter a valid username or full name.')
        if len(normalized) < 3:
            raise serializers.ValidationError('Username must be at least 3 characters long.')

        if User.objects.filter(username__iexact=normalized).exists():
            raise serializers.ValidationError('This username is already taken. Try another one.')

        return normalized

    def validate_email(self, value):
        normalized = (value or '').strip().lower()
        if User.objects.filter(email__iexact=normalized).exists():
            raise serializers.ValidationError('An account with this email already exists.')
        return normalized

    def validate_password(self, value):
        errors = []
        if not re.search(r'[A-Z]', value):
            errors.append('Password must include at least one uppercase letter.')
        if not re.search(r'[a-z]', value):
            errors.append('Password must include at least one lowercase letter.')
        if not re.search(r'\d', value):
            errors.append('Password must include at least one number.')
        if not re.search(r'[^A-Za-z0-9]', value):
            errors.append('Password must include at least one special character.')

        if errors:
            raise serializers.ValidationError(errors)

        return value

    def validate(self, attrs):
        role = attrs.get('role', 'candidate')
        company_name = (attrs.get('company_name') or '').strip()
        designation = (attrs.get('designation') or '').strip()
        candidate_user = User(username=attrs.get('username', ''), email=attrs.get('email', ''))

        if role == 'recruiter' and not company_name:
            raise serializers.ValidationError({'company_name': 'Company name is required for recruiter registration.'})
        if role == 'recruiter' and len(company_name) < 2:
            raise serializers.ValidationError({'company_name': 'Company name must be at least 2 characters long.'})
        if designation and len(designation) < 2:
            raise serializers.ValidationError({'designation': 'Designation must be at least 2 characters long.'})

        try:
            validate_password(attrs['password'], user=candidate_user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({'password': list(exc.messages)})

        return attrs

    def create(self, validated_data):
        company_name = (validated_data.pop('company_name', '') or '').strip()
        company_website = (validated_data.pop('company_website', '') or '').strip()
        designation = (validated_data.pop('designation', '') or '').strip()

        user = User.objects.create_user(
            username=validated_data['username'],
            email=validated_data.get('email', ''),
            password=validated_data['password'],
            role=validated_data.get('role', 'candidate'),
            phone=validated_data.get('phone', ''),
        )

        if user.role == 'candidate':
            CandidateProfile.objects.get_or_create(user=user)
        elif user.role == 'recruiter':
            RecruiterProfile.objects.update_or_create(
                user=user,
                defaults={
                    'company_name': company_name,
                    'company_website': company_website or None,
                    'designation': designation or 'Recruiter',
                    'is_verified': True,
                },
            )

        return user


class CandidateProfileSerializer(serializers.ModelSerializer):
    username = serializers.CharField(
        source='user.username',
        required=False,
        allow_blank=False,
        trim_whitespace=True,
        min_length=3,
        max_length=150,
    )
    candidate_id = serializers.CharField(source='candidate_uid', read_only=True)
    email = serializers.EmailField(source='user.email', read_only=True)
    phone = serializers.CharField(source='user.phone', required=False, allow_blank=True, max_length=15)
    bio = serializers.CharField(required=False, allow_blank=True, max_length=1000)
    location = serializers.CharField(required=False, allow_blank=True, max_length=100)
    linkedin_url = serializers.URLField(required=False, allow_blank=True)
    education_summary = serializers.CharField(required=False, allow_blank=True, max_length=250)
    skills = serializers.ListField(child=serializers.CharField(max_length=50), required=False)
    total_experience_years = serializers.IntegerField(required=False, min_value=0, max_value=50)
    profile_photo_url = serializers.SerializerMethodField()
    resume_url = serializers.SerializerMethodField()
    resume_name = serializers.SerializerMethodField()

    class Meta:
        model = CandidateProfile
        fields = (
            'candidate_id',
            'username',
            'email',
            'phone',
            'bio',
            'location',
            'linkedin_url',
            'education_summary',
            'skills',
            'total_experience_years',
            'profile_photo',
            'profile_photo_url',
            'profile_photo_verified',
            'resume',
            'resume_url',
            'resume_name',
            'parsed_skills',
            'parsed_education',
            'parsed_experience_years',
        )
        read_only_fields = (
            'candidate_id',
            'profile_photo_url',
            'resume_url',
            'resume_name',
            'profile_photo_verified',
            'parsed_skills',
            'parsed_education',
            'parsed_experience_years',
        )

    def get_profile_photo_url(self, obj):
        if obj.profile_photo:
            try:
                return obj.profile_photo.url
            except Exception:
                return ''
        return ''

    def get_resume_url(self, obj):
        if obj.resume:
            try:
                return obj.resume.url
            except Exception:
                return ''
        return ''

    def get_resume_name(self, obj):
        if obj.resume:
            try:
                return Path(obj.resume.name).name
            except Exception:
                return ''
        return ''

    def validate_username(self, value):
        raw_value = (value or '').strip()
        if len(raw_value) < 3:
            raise serializers.ValidationError('Full name must be at least 3 characters long.')
        if not re.fullmatch(r"[A-Za-z][A-Za-z .'-]{2,149}", raw_value):
            raise serializers.ValidationError('Enter a valid full name using letters, spaces, apostrophes, periods, or hyphens only.')
        if len(re.findall(r'[A-Za-z]', raw_value)) < 3:
            raise serializers.ValidationError('Full name must include at least 3 letters.')

        normalized = build_username(raw_value)
        if not normalized:
            raise serializers.ValidationError('Enter a valid full name or username.')

        existing = User.objects.filter(username__iexact=normalized)
        if self.instance:
            existing = existing.exclude(pk=self.instance.user_id)
        if existing.exists():
            raise serializers.ValidationError('This username is already taken. Try another one.')

        return normalized

    def validate_phone(self, value):
        phone = (value or '').strip()
        if not phone:
            raise serializers.ValidationError('Phone number is required.')
        if not re.fullmatch(r'^\d{10}$', phone):
            raise serializers.ValidationError('Phone number must contain exactly 10 digits.')

        return phone

    def validate_location(self, value):
        location = (value or '').strip()
        if not location:
            raise serializers.ValidationError('Location is required.')
        if len(location) < 2:
            raise serializers.ValidationError('Location must be at least 2 characters long.')
        if len(location) > 100:
            raise serializers.ValidationError('Location must be 100 characters or fewer.')
        if not re.fullmatch(r"[A-Za-z0-9 .,&()'/-]+", location):
            raise serializers.ValidationError('Enter a valid location.')
        return location

    def validate_bio(self, value):
        bio = (value or '').strip()
        if not bio:
            raise serializers.ValidationError('Professional summary is required.')
        if len(bio) < 20:
            raise serializers.ValidationError('Professional summary must be at least 20 characters long.')
        if len(bio) > 1000:
            raise serializers.ValidationError('Professional summary must be 1000 characters or fewer.')
        return bio

    def validate_education_summary(self, value):
        education = (value or '').strip()
        if not education:
            raise serializers.ValidationError('Education summary is required.')
        if len(education) < 2:
            raise serializers.ValidationError('Education summary must be at least 2 characters long.')
        if len(education) > 250:
            raise serializers.ValidationError('Education summary must be 250 characters or fewer.')
        if not re.fullmatch(r"[A-Za-z0-9 .,&()'/+-]+", education):
            raise serializers.ValidationError('Enter a valid education summary.')
        return education

    def validate_linkedin_url(self, value):
        linkedin_url = (value or '').strip()
        if not linkedin_url:
            return ''

        parsed = urlparse(linkedin_url)
        host = (parsed.netloc or '').lower()
        if parsed.scheme not in {'http', 'https'} or 'linkedin.com' not in host:
            raise serializers.ValidationError('Enter a valid LinkedIn profile URL.')
        if parsed.path.strip('/') in {'', 'in', 'pub', 'company'}:
            raise serializers.ValidationError('Enter your full LinkedIn profile URL.')

        return linkedin_url

    def validate_skills(self, value):
        cleaned_skills = []
        seen = set()

        for raw_skill in value or []:
            skill = str(raw_skill).strip()
            if not skill:
                continue
            if len(skill) < 2:
                raise serializers.ValidationError('Each skill must be at least 2 characters long.')
            if len(skill) > 30:
                raise serializers.ValidationError('Each skill must be 30 characters or fewer.')
            if not re.fullmatch(r"[A-Za-z0-9 .+#/&()-]+", skill):
                raise serializers.ValidationError('Skills may contain letters, numbers, spaces, and common tech symbols only.')
            normalized_skill = skill.lower()
            if normalized_skill in seen:
                continue
            seen.add(normalized_skill)
            cleaned_skills.append(skill)

        if not cleaned_skills:
            raise serializers.ValidationError('Add at least one skill.')
        if len(cleaned_skills) > 20:
            raise serializers.ValidationError('Add up to 20 skills only.')

        return cleaned_skills

    def validate_profile_photo(self, value):
        if not value:
            return value

        allowed_extensions = {'.jpg', '.jpeg', '.png'}
        extension = Path(value.name).suffix.lower()
        if extension not in allowed_extensions:
            raise serializers.ValidationError('Profile photo must be a JPG or PNG image.')
        if getattr(value, 'size', 0) > 29 * 1024 * 1024:
            raise serializers.ValidationError('Profile photo must be smaller than 29MB.')

        is_valid_human_photo, validation_message = validate_human_profile_photo(value)
        if not is_valid_human_photo:
            raise serializers.ValidationError(validation_message)

        return value

    def validate_resume(self, value):
        if not value:
            return value

        allowed_extensions = {'.pdf', '.doc', '.docx', '.txt'}
        extension = Path(value.name).suffix.lower()
        if extension not in allowed_extensions:
            raise serializers.ValidationError('Resume must be a PDF, DOC, DOCX, or TXT file.')
        if getattr(value, 'size', 0) > 8 * 1024 * 1024:
            raise serializers.ValidationError('Resume must be smaller than 8MB.')

        return value

    def update(self, instance, validated_data):
        user_data = validated_data.pop('user', {})
        profile_photo_uploaded = 'profile_photo' in validated_data

        update_user_fields = []
        if 'username' in user_data:
            instance.user.username = user_data['username']
            update_user_fields.append('username')
        if 'phone' in user_data:
            instance.user.phone = user_data['phone']
            update_user_fields.append('phone')
        if update_user_fields:
            instance.user.save(update_fields=update_user_fields)

        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        if profile_photo_uploaded:
            instance.profile_photo_verified = True
        instance.save()
        return instance


class RecruiterProfileSerializer(serializers.ModelSerializer):
    recruiter_id = serializers.CharField(source='recruiter_uid', read_only=True)
    username = serializers.CharField(
        source='user.username',
        required=False,
        allow_blank=False,
        trim_whitespace=True,
        min_length=3,
        max_length=150,
    )
    email = serializers.EmailField(source='user.email', read_only=True)
    phone = serializers.CharField(
        source='user.phone',
        required=False,
        allow_blank=False,
        trim_whitespace=True,
        max_length=10,
    )
    company_name = serializers.CharField(required=False, allow_blank=False, trim_whitespace=True, min_length=2, max_length=200)
    company_website = serializers.URLField(required=False, allow_blank=False)
    designation = serializers.CharField(required=False, allow_blank=False, trim_whitespace=True, min_length=2, max_length=100)

    class Meta:
        model = RecruiterProfile
        fields = (
            'recruiter_id',
            'username',
            'email',
            'phone',
            'company_name',
            'company_website',
            'designation',
            'profile_photo',
            'is_verified',
        )
        read_only_fields = ('recruiter_id', 'email', 'is_verified')

    def _validate_recruiter_name(self, value):
        raw_value = (value or '').strip()
        if not raw_value:
            raise serializers.ValidationError('Name is required.')
        if len(raw_value) < 3:
            raise serializers.ValidationError('Name must be at least 3 characters long.')
        if not re.fullmatch(r"[A-Za-z][A-Za-z .'-]{2,149}", raw_value):
            raise serializers.ValidationError('Enter a valid full name using letters, spaces, apostrophes, periods, or hyphens only.')
        if len(re.findall(r'[A-Za-z]', raw_value)) < 3:
            raise serializers.ValidationError('Name must include at least 3 letters.')

        normalized = build_username(raw_value)
        if not normalized:
            raise serializers.ValidationError('Enter a valid full name.')

        existing = User.objects.filter(username__iexact=normalized)
        if self.instance:
            existing = existing.exclude(pk=self.instance.user_id)
        if existing.exists():
            raise serializers.ValidationError('This name is already in use. Try a different one.')

        return normalized

    def _validate_phone_number(self, value):
        phone = (value or '').strip()
        if not phone:
            raise serializers.ValidationError('Phone number is required.')
        if not re.fullmatch(r'\d{10}', phone):
            raise serializers.ValidationError('Phone number must contain exactly 10 digits.')
        return phone

    def _validate_company_name(self, value):
        company_name = (value or '').strip()
        if not company_name:
            raise serializers.ValidationError('Company name is required.')
        if len(company_name) < 2:
            raise serializers.ValidationError('Company name must be at least 2 characters long.')
        if len(company_name) > 200:
            raise serializers.ValidationError('Company name must be 200 characters or fewer.')
        if not re.fullmatch(r"[A-Za-z0-9 .,&()'/-]+", company_name):
            raise serializers.ValidationError('Enter a valid company name.')
        return company_name

    def _validate_designation(self, value):
        designation = (value or '').strip()
        if not designation:
            raise serializers.ValidationError('Designation is required.')
        if len(designation) < 2:
            raise serializers.ValidationError('Designation must be at least 2 characters long.')
        if len(designation) > 100:
            raise serializers.ValidationError('Designation must be 100 characters or fewer.')
        if not re.fullmatch(r"[A-Za-z0-9 .,&()'/-]+", designation):
            raise serializers.ValidationError('Enter a valid designation.')
        return designation

    def _validate_company_website(self, value):
        website = (value or '').strip()
        if not website:
            raise serializers.ValidationError('Company website is required.')

        parsed = urlparse(website)
        host = (parsed.netloc or '').strip().lower()
        if parsed.scheme not in {'http', 'https'} or not host:
            raise serializers.ValidationError('Enter a valid company website URL starting with http:// or https://.')
        if '.' not in host:
            raise serializers.ValidationError('Enter a valid company website domain.')

        return website

    def validate_username(self, value):
        return self._validate_recruiter_name(value)

    def validate_phone(self, value):
        return self._validate_phone_number(value)

    def validate_company_name(self, value):
        return self._validate_company_name(value)

    def validate_designation(self, value):
        return self._validate_designation(value)

    def validate_company_website(self, value):
        return self._validate_company_website(value)

    def validate_profile_photo(self, value):
        if not value:
            return value

        allowed_extensions = {'.jpg', '.jpeg', '.png'}
        extension = Path(value.name).suffix.lower()
        if extension not in allowed_extensions:
            raise serializers.ValidationError('Profile photo must be a JPG or PNG image.')
        if getattr(value, 'size', 0) > 5 * 1024 * 1024:
            raise serializers.ValidationError('Profile photo must be smaller than 5MB.')

        return value

    def validate(self, attrs):
        user_data = attrs.get('user', {})
        errors = {}

        effective_username = user_data.get('username')
        if effective_username is None and self.instance:
            effective_username = self.instance.user.username

        effective_phone = user_data.get('phone')
        if effective_phone is None and self.instance:
            effective_phone = self.instance.user.phone

        effective_company_name = attrs.get('company_name')
        if effective_company_name is None and self.instance:
            effective_company_name = self.instance.company_name

        effective_designation = attrs.get('designation')
        if effective_designation is None and self.instance:
            effective_designation = self.instance.designation

        effective_company_website = attrs.get('company_website')
        if effective_company_website is None and self.instance:
            effective_company_website = self.instance.company_website

        validators = {}
        if 'username' not in user_data:
            validators['username'] = lambda: self._validate_recruiter_name(effective_username or '')
        if 'phone' not in user_data:
            validators['phone'] = lambda: self._validate_phone_number(effective_phone or '')
        if 'company_name' not in attrs:
            validators['company_name'] = lambda: self._validate_company_name(effective_company_name or '')
        if 'designation' not in attrs:
            validators['designation'] = lambda: self._validate_designation(effective_designation or '')
        if 'company_website' not in attrs:
            validators['company_website'] = lambda: self._validate_company_website(effective_company_website or '')

        for field_name, validator in validators.items():
            try:
                validator()
            except serializers.ValidationError as exc:
                errors[field_name] = exc.detail[0] if isinstance(exc.detail, list) else exc.detail

        if errors:
            raise serializers.ValidationError(errors)

        return attrs

    def update(self, instance, validated_data):
        user_data = validated_data.pop('user', {})

        update_user_fields = []
        if 'username' in user_data:
            instance.user.username = user_data['username']
            update_user_fields.append('username')
        if 'phone' in user_data:
            instance.user.phone = user_data['phone']
            update_user_fields.append('phone')
        if update_user_fields:
            instance.user.save(update_fields=update_user_fields)

        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        return instance
