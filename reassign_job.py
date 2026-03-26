import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'intellirecruit.settings')
django.setup()

from apps.jobs.models import Job
from django.contrib.auth import get_user_model

User = get_user_model()
anu = User.objects.get(username='anu')
job = Job.objects.get(id=1)

print(f"Assigning Job '{job.title}' from {job.recruiter.username} to {anu.username}")
job.recruiter = anu
job.save()

print("Done")
