import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'intellirecruit.settings')
django.setup()

from apps.jobs.models import Job, Application
from django.contrib.auth import get_user_model

User = get_user_model()

output = []
output.append("--- Users ---")
for user in User.objects.all():
    output.append(f"User: {user.username}, Role: {user.role}, ID: {user.id}")

output.append("\n--- Jobs ---")
for job in Job.objects.all():
    output.append(f"Job: {job.title}, Recruiter: {job.recruiter.username}, ID: {job.id}")

output.append("\n--- Applications ---")
if Application.objects.count() == 0:
    output.append("No applications found in the database.")
else:
    for app in Application.objects.all():
        output.append(f"App ID: {app.id}, Candidate: {app.candidate.username}, Job: {app.job.title}, Recruiter: {app.job.recruiter.username}")

with open('debug_output.txt', 'w', encoding='utf-8') as f:
    f.write('\n'.join(output))

print("Done writing to debug_output.txt")
