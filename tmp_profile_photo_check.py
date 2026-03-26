from django.test import Client
from django.contrib.auth import get_user_model
import re

User = get_user_model()
user = User.objects.get(username='deepika')
client = Client()
client.force_login(user)
response = client.get('/candidate/profile/')
content = response.content.decode('utf-8', errors='ignore')
print(response.status_code)
match = re.search(r'id="profile-photo-preview" src="([^"]*)"', content)
print(match.group(1) if match else 'NO_MATCH')
print('candidate_profiles/photos/' in content)
