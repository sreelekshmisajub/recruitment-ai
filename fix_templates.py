import os

file_path = r'c:\Users\ADMIN\Desktop\Recruitment AI_\templates\public\jobs_list.html'
with open(file_path, 'r', encoding='utf-8') as f:
    content = f.read()

# Specifically targeting the split title
old_text = '<h5 class="fw-bold mb-1"><a href="/jobs/{{ job.id }}/" class="text-decoration-none text-dark">{{\n                                job.title }}</a></h5>'
new_text = '<h5 class="fw-bold mb-1"><a href="/jobs/{{ job.id }}/" class="text-decoration-none text-dark">{{ job.title }}</a></h5>'

# Attempting a very direct replace
content = content.replace(old_text, new_text)

# Also fixing recruiter username which seemed split in the cat output
# Let's just normalize the whole file by removing excessive newlines inside tags or similar.
# But I'll be safer for now and just target the title.

with open(file_path, 'w', encoding='utf-8') as f:
    f.write(content)

print("Done")
