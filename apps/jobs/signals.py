from django.db.models.signals import post_save
from django.dispatch import receiver
from .models import Application
from apps.assessments.models import Assessment, CandidateAssessmentAccess

@receiver(post_save, sender=Application)
def application_shortlisted_handler(sender, instance, created, **kwargs):
    # When status becomes 'Accepted'
    if instance.status == 'Accepted':
        # Get all live assessments for the job
        assessments = Assessment.objects.filter(job=instance.job, status='live')
        for assessment in assessments:
            access, _ = CandidateAssessmentAccess.objects.get_or_create(
                candidate=instance.candidate,
                assessment=assessment
            )
            access.is_unlocked = True
            access.save()

@receiver(post_save, sender=Assessment)
def assessment_live_handler(sender, instance, created, **kwargs):
    # When a new assessment is created or updated to 'live'
    if instance.status == 'live':
        # Get all applications for this job that are already 'Accepted'
        shortlisted_applications = Application.objects.filter(job=instance.job, status='Accepted')
        for app in shortlisted_applications:
            access, _ = CandidateAssessmentAccess.objects.get_or_create(
                candidate=app.candidate,
                assessment=instance
            )
            access.is_unlocked = True
            access.save()
