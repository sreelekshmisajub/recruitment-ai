from django.db import migrations, models


def backfill_job_company_gallery(apps, schema_editor):
    Job = apps.get_model('jobs', 'Job')
    JobCompanyImage = apps.get_model('jobs', 'JobCompanyImage')

    for job in Job.objects.exclude(company_image='').exclude(company_image__isnull=True):
        if JobCompanyImage.objects.filter(job=job).exists():
            continue
        JobCompanyImage.objects.create(job=job, image=job.company_image)


class Migration(migrations.Migration):

    dependencies = [
        ('jobs', '0007_job_about_company_job_company_image'),
    ]

    operations = [
        migrations.CreateModel(
            name='JobCompanyImage',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('image', models.ImageField(upload_to='job_company_images/gallery/')),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('job', models.ForeignKey(on_delete=models.deletion.CASCADE, related_name='company_gallery', to='jobs.job')),
            ],
            options={
                'ordering': ['created_at', 'id'],
            },
        ),
        migrations.RunPython(backfill_job_company_gallery, migrations.RunPython.noop),
    ]
