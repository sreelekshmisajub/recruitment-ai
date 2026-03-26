import os
import django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'intellirecruit.settings')
django.setup()

from apps.jobs.models import Application
from django.contrib.auth import get_user_model
import json

User = get_user_model()
try:
    user = User.objects.get(username='sree')
    apps = Application.objects.filter(candidate=user).order_by('-applied_at')
    with open('tmp/app_check_output.txt', 'w') as f:
        for app in apps:
            f.write(f"--- Application ID {app.id} ---\n")
            f.write(f"Job: {app.job.title}\n")
            f.write(f"Status: {app.status}\n")
            f.write(f"Score: {app.suitability_score}\n")
            f.write(f"Rejection Reasons: {app.rejection_reasons}\n")
            details = app.screening_details or {}
            f.write(f"Details: {json.dumps(details, indent=2)}\n")
except Exception as e:
    with open('tmp/app_check_output.txt', 'w') as f:
        f.write(f"Error: {e}")
