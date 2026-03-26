from apps.jobs.models import Application
print(list(Application.objects.select_related('candidate','job').order_by('candidate__username','job__title','-applied_at').values_list('candidate__username','job__title','id','status','applied_at')))
