from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('jobs', '0006_cleanup_duplicate_applications_and_enforce_unique'),
    ]

    operations = [
        migrations.AddField(
            model_name='job',
            name='about_company',
            field=models.TextField(blank=True, default=''),
        ),
        migrations.AddField(
            model_name='job',
            name='company_image',
            field=models.ImageField(blank=True, null=True, upload_to='job_company_images/'),
        ),
    ]
