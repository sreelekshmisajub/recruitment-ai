import django, os
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'intellirecruit.settings')
django.setup()

from apps.users.models import User
from django.contrib.auth import authenticate

u = User.objects.get(username='admin')
print('=== Admin User Details ===')
print(f'Username    : {u.username}')
print(f'Email       : {u.email}')
print(f'Role        : {u.role}')
print(f'is_active   : {u.is_active}')
print(f'is_staff    : {u.is_staff}')
print(f'is_superuser: {u.is_superuser}')
print()

# Test authentication
result = authenticate(username='admin', password='Admin@1234')
print(f'Auth test (Admin@1234): {"PASS" if result else "FAIL"}')

# Also fix email if blank
if not u.email or u.email == 'admin':
    u.email = 'admin@intellirecruit.com'
    u.is_staff = True
    u.save()
    print('Fixed: email and is_staff updated.')
print('Done.')
