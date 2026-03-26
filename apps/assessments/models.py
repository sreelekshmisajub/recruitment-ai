from django.db import models
from django.conf import settings
from apps.jobs.models import Job

class Assessment(models.Model):
    CATEGORY_CHOICES = (
        ('aptitude', 'Aptitude'),
        ('communication', 'Communication'),
        ('technical', 'Technical'),
        ('hr', 'HR Round'),
    )
    STATUS_CHOICES = (
        ('draft', 'Draft'),
        ('live', 'Live'),
        ('closed', 'Closed'),
    )
    title = models.CharField(max_length=255)
    category = models.CharField(max_length=50, choices=CATEGORY_CHOICES)
    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name='assessments')
    duration_minutes = models.IntegerField(default=30)
    pass_cutoff_percent = models.IntegerField(default=50)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='draft')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='created_assessments')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.title} ({self.category})"

class Question(models.Model):
    assessment = models.ForeignKey(Assessment, on_delete=models.CASCADE, related_name='questions')
    text = models.TextField()
    option_a = models.CharField(max_length=255)
    option_b = models.CharField(max_length=255)
    option_c = models.CharField(max_length=255)
    option_d = models.CharField(max_length=255)
    correct_option = models.CharField(max_length=1, choices=(('A', 'A'), ('B', 'B'), ('C', 'C'), ('D', 'D')))

    def __str__(self):
        return f"Q: {self.text[:50]}"

class CandidateAssessmentAccess(models.Model):
    candidate = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='assessment_access')
    assessment = models.ForeignKey(Assessment, on_delete=models.CASCADE, related_name='candidate_access')
    is_unlocked = models.BooleanField(default=False)

    class Meta:
        unique_together = ('candidate', 'assessment')
        verbose_name_plural = "Candidate Assessment Accesses"

class AssessmentAttempt(models.Model):
    candidate = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='assessment_attempts')
    assessment = models.ForeignKey(Assessment, on_delete=models.CASCADE, related_name='attempts')
    started_at = models.DateTimeField(auto_now_add=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    score_percent = models.FloatField(default=0.0)
    is_completed = models.BooleanField(default=False)
    is_anomaly = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.candidate.username} - {self.assessment.title} ({self.score_percent}%)"

    @property
    def is_passed(self):
        return self.score_percent >= self.assessment.pass_cutoff_percent

class CandidateResponse(models.Model):
    attempt = models.ForeignKey(AssessmentAttempt, on_delete=models.CASCADE, related_name='responses')
    candidate = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='assessment_responses')
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name='responses')
    selected_option = models.CharField(max_length=1, choices=(('A', 'A'), ('B', 'B'), ('C', 'C'), ('D', 'D')), null=True, blank=True)
    is_correct = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.candidate.username} - Q:{self.question.id} - {self.selected_option}"
