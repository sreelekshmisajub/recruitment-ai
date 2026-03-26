from django.conf import settings
from django.db import models


class Job(models.Model):
    EMPLOYMENT_TYPE_CHOICES = (
        ('Full-time', 'Full-time'),
        ('Part-time', 'Part-time'),
        ('Contract', 'Contract'),
        ('Internship', 'Internship'),
        ('Temporary', 'Temporary'),
    )

    recruiter = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='jobs')
    title = models.CharField(max_length=200)
    company_name = models.CharField(max_length=200, blank=True, default='')
    about_company = models.TextField(blank=True, default='')
    company_image = models.ImageField(upload_to='job_company_images/', blank=True, null=True)
    description = models.TextField()
    key_responsibilities = models.TextField(blank=True, default='')
    required_skills = models.JSONField(default=list)
    preferred_skills = models.JSONField(default=list, blank=True)
    min_experience = models.IntegerField(default=0)
    required_education = models.JSONField(default=list)
    location = models.CharField(max_length=100, default='Remote')
    employment_type = models.CharField(max_length=20, choices=EMPLOYMENT_TYPE_CHOICES, default='Full-time')
    salary_range = models.CharField(max_length=120, blank=True, default='')
    application_deadline = models.DateField(blank=True, null=True)
    benefits = models.TextField(blank=True, default='')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title


class JobCompanyImage(models.Model):
    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name='company_gallery')
    image = models.ImageField(upload_to='job_company_images/gallery/')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at', 'id']

    def __str__(self):
        return f"Company image for {self.job.title}"


class Application(models.Model):
    STATUS_CHOICES = (
        ('In-Process', 'In-Process'),
        ('Accepted', 'Accepted'),
        ('Rejected', 'Rejected'),
    )
    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name='applications')
    candidate = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='applications')
    resume = models.FileField(upload_to='resumes/')
    suitability_score = models.FloatField(default=0.0)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='In-Process')
    rejection_reasons = models.JSONField(default=list, blank=True)
    screening_details = models.JSONField(default=dict, blank=True)
    applied_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['job', 'candidate'], name='unique_candidate_job_application'),
        ]

    def __str__(self):
        return f"{self.candidate.username} -> {self.job.title}"


class ResumeAnalysis(models.Model):
    application = models.OneToOneField(Application, on_delete=models.CASCADE, related_name='analysis')
    parsed_skills = models.JSONField(default=list)
    parsed_education = models.JSONField(default=list)
    experience_detected = models.IntegerField(default=0)
    extracted_text = models.TextField(blank=True, null=True)
    last_analyzed = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Analysis for Application #{self.application.id}"
