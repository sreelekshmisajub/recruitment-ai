import os
import django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'intellirecruit.settings')
django.setup()

from apps.jobs.models import Application
import json

try:
    apps = Application.objects.select_related('candidate', 'job').order_by('-applied_at')[:20]
    with open('tmp/all_apps_check.txt', 'w') as f:
        for app in apps:
            f.write(f"--- Application ID {app.id} ---\n")
            f.write(f"User: {app.candidate.username}\n")
            f.write(f"Job: {app.job.title}\n")
            f.write(f"Status: {app.status}\n")
            f.write(f"Score: {app.suitability_score}\n")
            f.write(f"Rejection Reasons: {app.rejection_reasons}\n")
            details = app.screening_details or {}
            f.write(f"Details Summary: {json.dumps({k:v for k,v in details.items() if k != 'resume_text_sample'}, indent=2)}\n\n")
except Exception as e:
    with open('tmp/all_apps_check.txt', 'w') as f:
        f.write(f"Error: {e}")
