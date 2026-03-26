import re

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone


def _clean_identifier_segment(value, fallback, max_length=8):
    cleaned = re.sub(r'[^A-Za-z0-9]', '', str(value or '')).upper()
    return cleaned[:max_length] or fallback[:max_length]


def generate_candidate_uid(user=None):
    joined_on = timezone.localdate(getattr(user, 'date_joined', None) or timezone.now())
    serial = f"{getattr(user, 'id', 0) or 0:06d}"
    return f"CAND-{joined_on:%Y%m%d}-{serial}"


def generate_recruiter_uid(user=None, company_name=''):
    company_token = _clean_identifier_segment(company_name or getattr(user, 'username', ''), 'RECR', max_length=8)
    serial = f"{getattr(user, 'id', 0) or 0:06d}"
    return f"RECR-{company_token}-{serial}"


class User(AbstractUser):
    ROLE_CHOICES = (
        ('candidate', 'Candidate'),
        ('recruiter', 'Recruiter'),
        ('admin', 'Admin'),
    )
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='candidate')
    phone = models.CharField(max_length=15, blank=True, null=True)

    def __str__(self):
        return f"{self.username} ({self.role})"


class CandidateProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='candidate_profile')
    candidate_uid = models.CharField(max_length=20, unique=True, blank=True, null=True, db_index=True, editable=False)
    bio = models.TextField(blank=True, null=True)
    location = models.CharField(max_length=100, blank=True, null=True)
    linkedin_url = models.URLField(blank=True, null=True)
    education_summary = models.TextField(blank=True, null=True)
    skills = models.JSONField(default=list, blank=True)
    total_experience_years = models.IntegerField(default=0)
    profile_photo = models.FileField(upload_to='candidate_profiles/photos/', blank=True, null=True)
    profile_photo_verified = models.BooleanField(default=False)
    resume = models.FileField(upload_to='candidate_profiles/resumes/', blank=True, null=True)
    parsed_skills = models.JSONField(default=list, blank=True)
    parsed_education = models.JSONField(default=list, blank=True)
    parsed_experience_years = models.IntegerField(default=0)

    def _generate_unique_candidate_uid(self):
        return generate_candidate_uid(self.user)

    def save(self, *args, **kwargs):
        if not self.candidate_uid:
            self.candidate_uid = self._generate_unique_candidate_uid()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Profile: {self.user.username}"


class RecruiterProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='recruiter_profile')
    recruiter_uid = models.CharField(max_length=20, unique=True, blank=True, null=True, db_index=True, editable=False)
    company_name = models.CharField(max_length=200)
    company_website = models.URLField(blank=True, null=True)
    designation = models.CharField(max_length=100)
    profile_photo = models.FileField(upload_to='recruiter_profiles/photos/', blank=True, null=True)
    is_verified = models.BooleanField(default=False)

    def _generate_unique_recruiter_uid(self):
        return generate_recruiter_uid(self.user, self.company_name)

    def save(self, *args, **kwargs):
        if not self.recruiter_uid:
            self.recruiter_uid = self._generate_unique_recruiter_uid()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.user.username} @ {self.company_name}"


class Feedback(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='feedbacks')
    subject = models.CharField(max_length=200)
    message = models.TextField()
    rating = models.PositiveSmallIntegerField(
        blank=True,
        null=True,
        validators=[MinValueValidator(1), MaxValueValidator(5)],
    )
    admin_response = models.TextField(blank=True, null=True)
    is_resolved = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Feedback from {self.user.username} - {self.subject}"
