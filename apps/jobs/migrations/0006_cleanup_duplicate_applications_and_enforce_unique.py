from django.db import migrations, models


def deduplicate_applications(apps, schema_editor):
    Application = apps.get_model('jobs', 'Application')

    seen_pairs = set()
    duplicate_ids = []

    applications = Application.objects.order_by('candidate_id', 'job_id', '-applied_at', '-id').values_list(
        'id',
        'candidate_id',
        'job_id',
    )

    for application_id, candidate_id, job_id in applications:
        key = (candidate_id, job_id)
        if key in seen_pairs:
            duplicate_ids.append(application_id)
            continue
        seen_pairs.add(key)

    if duplicate_ids:
        Application.objects.filter(id__in=duplicate_ids).delete()


class Migration(migrations.Migration):
    dependencies = [
        ('jobs', '0005_job_application_deadline_job_benefits_and_more'),
    ]

    operations = [
        migrations.RunPython(deduplicate_applications, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name='application',
            constraint=models.UniqueConstraint(fields=('job', 'candidate'), name='unique_candidate_job_application'),
        ),
    ]
