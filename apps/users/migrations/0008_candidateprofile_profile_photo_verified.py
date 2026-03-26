from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('users', '0007_recruiterprofile_recruiter_uid'),
    ]

    operations = [
        migrations.AddField(
            model_name='candidateprofile',
            name='profile_photo_verified',
            field=models.BooleanField(default=False),
        ),
    ]
