from apps.jobs.models import Application
from django.contrib.auth import get_user_model
import json

User = get_user_model()
try:
    user = User.objects.get(username='sree')
    apps = Application.objects.filter(candidate=user).order_by('-applied_at')
    for app in apps:
        print(f"--- Application ID {app.id} ---")
        print(f"Job: {app.job.title}")
        print(f"Status: {app.status}")
        print(f"Score: {app.suitability_score}")
        print(f"Rejection Reasons: {app.rejection_reasons}")
        details = app.screening_details or {}
        print(f"Details: {json.dumps(details, indent=2)}")
except Exception as e:
    print(f"Error: {e}")
