from django.core.wsgi import get_wsgi_application
import os
from apps.users.models import User
from django.utils import timezone

os.environ.setdefault('DJANGO_SETTINGS_MODULE','intellirecruit.settings')
application = get_wsgi_application()
c = User.objects.filter(role='candidate').first()
print('raw', c.date_joined)
print('local', timezone.localtime(c.date_joined))
