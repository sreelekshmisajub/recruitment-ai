from pathlib import Path

from rest_framework import serializers

from .models import Application, Job


def validate_job_image_file(value):
    if not value:
        return value

    allowed_extensions = {'.jpg', '.jpeg', '.png', '.webp'}
    extension = Path(value.name).suffix.lower()
    if extension not in allowed_extensions:
        raise serializers.ValidationError('Company image must be a JPG, PNG, or WEBP image.')
    if getattr(value, 'size', 0) > 5 * 1024 * 1024:
        raise serializers.ValidationError('Company image must be smaller than 5MB.')

    return value


class JobSerializer(serializers.ModelSerializer):
    recruiter_name = serializers.ReadOnlyField(source='recruiter.username')
    about_company = serializers.CharField(required=False, allow_blank=True, max_length=2000)
    company_image_url = serializers.SerializerMethodField(read_only=True)
    company_gallery_urls = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = Job
        fields = (
            'id',
            'recruiter',
            'recruiter_name',
            'title',
            'company_name',
            'about_company',
            'company_image',
            'company_image_url',
            'company_gallery_urls',
            'description',
            'key_responsibilities',
            'required_skills',
            'preferred_skills',
            'min_experience',
            'required_education',
            'location',
            'employment_type',
            'salary_range',
            'application_deadline',
            'benefits',
            'is_active',
            'created_at',
        )
        read_only_fields = ('recruiter',)

    def get_company_image_url(self, obj):
        if obj.company_image:
            try:
                return obj.company_image.url
            except Exception:
                return ''
        return ''

    def get_company_gallery_urls(self, obj):
        urls = []
        for image in obj.company_gallery.all():
            try:
                urls.append(image.image.url)
            except Exception:
                continue

        if not urls and obj.company_image:
            try:
                urls.append(obj.company_image.url)
            except Exception:
                pass

        return urls

    def validate_about_company(self, value):
        about_company = (value or '').strip()
        if about_company and len(about_company) < 20:
            raise serializers.ValidationError('About the company must be at least 20 characters long.')
        return about_company

    def validate_company_image(self, value):
        return validate_job_image_file(value)


class ApplicationSerializer(serializers.ModelSerializer):
    candidate_name = serializers.ReadOnlyField(source='candidate.username')
    job_title = serializers.ReadOnlyField(source='job.title')
    parsed_data = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = Application
        fields = '__all__'
        extra_kwargs = {
            'resume': {'required': False},
        }
        read_only_fields = (
            'candidate',
            'suitability_score',
            'parsed_data',
            'rejection_reasons',
            'screening_details',
        )

    def get_parsed_data(self, obj):
        if not hasattr(obj, 'analysis'):
            return None
        return {
            'skills': obj.analysis.parsed_skills,
            'education': obj.analysis.parsed_education,
            'experience_years': obj.analysis.experience_detected,
        }
