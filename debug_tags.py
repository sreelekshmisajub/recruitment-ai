import django, os
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'intellirecruit.settings')
django.setup()

from django import template
try:
    lib = template.engines['django'].engine.libraries.get('feedback_tags')
    if lib:
        print("Success: feedback_tags library is found!")
    else:
        print("Fail: feedback_tags library is NOT found in django libraries.")
except Exception as e:
    print(f"Error while checking library: {e}")

# List all available libraries
print("\nAvailable libraries:")
for name in sorted(template.engines['django'].engine.libraries.keys()):
    print(f" - {name}")

from django.apps import apps
print("\nInstalled apps:")
for app in apps.get_app_configs():
    print(f" - {app.name} (Label: {app.label})")
