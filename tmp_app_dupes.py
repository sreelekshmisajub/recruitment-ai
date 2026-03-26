from collections import Counter
from apps.jobs.models import Application
rows = list(Application.objects.select_related('candidate','job').values_list('candidate__username','job__title','id','applied_at'))
print(rows)
pairs = Counter((candidate, job) for candidate, job, _id, _applied_at in rows)
print('DUPLICATES:', [item for item in pairs.items() if item[1] > 1])
