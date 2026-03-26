import os
import django
import sys

# Set up Django
sys.path.append(r'c:\Users\ADMIN\Desktop\Recruitment AI_')
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'intellirecruit.settings')
django.setup()

from django.contrib.auth import get_user_model
from ml_engine.trainer import SuitabilityModel

User = get_user_model()


def initialize():
    print("--- 1. Training AI Models ---")
    trainer = SuitabilityModel()
    if trainer.train():
        print("AI Suitability Model trained successfully.")
    else:
        print("AI training failed. Check dataset path.")

    print("\n--- 2. Account and Job Setup ---")
    admin_count = User.objects.filter(role='admin').count()
    recruiter_count = User.objects.filter(role='recruiter').count()
    print("No default/demo users are created by this script.")
    print(f"Existing admins: {admin_count}")
    print(f"Existing recruiters: {recruiter_count}")
    print("Create real users through the Register flow or Django admin.")

    print("\n--- SYSTEM READY ---")
    print("Run: python manage.py runserver")


if __name__ == "__main__":
    initialize()
