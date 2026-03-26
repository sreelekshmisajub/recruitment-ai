# IntelliRecruit AI - Database Schema Design

## Database Schema Diagram

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│      USER       │    │       JOB       │    │     RESUME     │
├─────────────────┤    ├─────────────────┤    ├─────────────────┤
│ id (PK)         │    │ id (PK)         │    │ id (PK)         │
│ email           │    │ title           │    │ user_id (FK)    │
│ password        │    │ description     │    │ file_path       │
│ first_name      │    │ company_id (FK) │    │ raw_text        │
│ last_name       │    │ department      │    │ parsed_data     │
│ phone           │    │ location        │    │ upload_date     │
│ role            │    │ job_type        │    │ file_size       │
│ is_active       │    │ experience_min  │    │ file_type       │
│ created_at      │    │ salary_min      │    │ is_parsed       │
│ updated_at      │    │ salary_max      │    └─────────────────┘
│ last_login      │    │ is_active       │            │
└─────────────────┘    │ skills_required │            │
          │            │ education_req   │            │
          │            │ created_at      │            │
          │            │ updated_at      │            │
          │            │ posted_by (FK)  │            │
          │            └─────────────────┘            │
          │                     │                     │
          │                     │                     │
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   COMPANY       │    │  APPLICATION    │    │   ASSESSMENT    │
├─────────────────┤    ├─────────────────┤    ├─────────────────┤
│ id (PK)         │    │ id (PK)         │    │ id (PK)         │
│ name            │    │ job_id (FK)     │    │ user_id (FK)    │
│ description     │    │ candidate_id(FK)│    │ assessment_type │
│ industry        │    │ resume_id (FK)  │    │ score           │
│ size            │    │ status          │    │ max_score       │
│ website         │    │ applied_at      │    │ completed_at    │
│ logo            │    │ updated_at      │    │ data            │
│ created_at      │    │ notes           │    └─────────────────┘
│ updated_at      │    └─────────────────┘            │
└─────────────────┘             │                     │
          │                     │                     │
          │                     │                     │
          │            ┌─────────────────┐    ┌─────────────────┐
          │            │     SCORE       │    │ PERSONALITY    │
          │            ├─────────────────┤    ├─────────────────┤
          │            │ id (PK)         │    │ id (PK)         │
          │            │ application_id(FK)│   │ user_id (FK)    │
          │            │ score_type      │    │ extraversion    │
          │            │ value           │    │ agreeableness   │
          │            │ max_value       │    │ conscientiousness│
          │            │ created_at      │    │ neuroticism     │
          │            │ model_version   │    │ openness        │
          │            └─────────────────┘    │ assessment_date │
          │                     │             │ created_at      │
          │                     │             └─────────────────┘
          │                     │                     │
          │            ┌─────────────────┐    ┌─────────────────┐
          │            │    INTERVIEW   │    │    NOTIFICATION │
          │            ├─────────────────┤    ├─────────────────┤
          │            │ id (PK)         │    │ id (PK)         │
          │            │ application_id(FK)│   │ user_id (FK)    │
          │            │ interview_type  │    │ type            │
          │            │ scheduled_at    │    │ title           │
          │            │ duration        │    │ message         │
          │            │ location        │    │ is_read         │
          │            │ interviewer_id(FK)│   │ created_at      │
          │            │ status          │    │ sent_at         │
          │            │ notes           │    └─────────────────┘
          │            │ created_at      │
          │            │ updated_at      │
          │            └─────────────────┘
```

## Django Models Implementation

### 1. User Management Models

```python
# accounts/models.py
from django.contrib.auth.models import AbstractUser
from django.db import models

class User(AbstractUser):
    ROLE_CHOICES = [
        ('candidate', 'Candidate'),
        ('recruiter', 'Recruiter'),
        ('admin', 'Admin'),
    ]
    
    email = models.EmailField(unique=True)
    phone = models.CharField(max_length=20, blank=True)
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='candidate')
    is_verified = models.BooleanField(default=False)
    profile_picture = models.ImageField(upload_to='profiles/', blank=True)
    
    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['first_name', 'last_name']

class Company(models.Model):
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    industry = models.CharField(max_length=100)
    size = models.CharField(max_length=50)  # Small, Medium, Large, Enterprise
    website = models.URLField(blank=True)
    logo = models.ImageField(upload_to='companies/', blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    def __str__(self):
        return self.name
```

### 2. Job Management Models

```python
# jobs/models.py
from django.db import models
from django.contrib.auth import get_user_model
from companies.models import Company

User = get_user_model()

class Job(models.Model):
    JOB_TYPES = [
        ('full_time', 'Full Time'),
        ('part_time', 'Part Time'),
        ('contract', 'Contract'),
        ('internship', 'Internship'),
    ]
    
    title = models.CharField(max_length=200)
    description = models.TextField()
    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name='jobs')
    department = models.CharField(max_length=100)
    location = models.CharField(max_length=200)
    job_type = models.CharField(max_length=20, choices=JOB_TYPES)
    experience_min = models.IntegerField(help_text="Minimum years of experience")
    experience_max = models.IntegerField(null=True, blank=True)
    salary_min = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    salary_max = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    skills_required = models.JSONField(default=list, help_text="List of required skills")
    education_req = models.CharField(max_length=100, help_text="Minimum education required")
    responsibilities = models.TextField(blank=True)
    requirements = models.TextField(blank=True)
    benefits = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    posted_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='posted_jobs')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    def __str__(self):
        return f"{self.title} at {self.company.name}"
```

### 3. Resume Management Models

```python
# resumes/models.py
from django.db import models
from django.contrib.auth import get_user_model

User = get_user_model()

class Resume(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='resumes')
    file_path = models.CharField(max_length=500)
    raw_text = models.TextField()
    parsed_data = models.JSONField(default=dict)
    upload_date = models.DateTimeField(auto_now_add=True)
    file_size = models.IntegerField()
    file_type = models.CharField(max_length=10)  # pdf, docx, txt
    is_parsed = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    
    # Parsed resume fields
    skills = models.JSONField(default=list, blank=True)
    experience_years = models.FloatField(default=0)
    education_level = models.CharField(max_length=100, blank=True)
    certifications = models.JSONField(default=list, blank=True)
    
    def __str__(self):
        return f"Resume for {self.user.get_full_name()}"
```

### 4. Application Management Models

```python
# applications/models.py
from django.db import models
from django.contrib.auth import get_user_model
from jobs.models import Job
from resumes.models import Resume

User = get_user_model()

class Application(models.Model):
    STATUS_CHOICES = [
        ('submitted', 'Submitted'),
        ('under_review', 'Under Review'),
        ('screening', 'Screening'),
        ('assessment', 'Assessment'),
        ('interview', 'Interview'),
        ('accepted', 'Accepted'),
        ('rejected', 'Rejected'),
        ('withdrawn', 'Withdrawn'),
    ]
    
    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name='applications')
    candidate = models.ForeignKey(User, on_delete=models.CASCADE, related_name='applications')
    resume = models.ForeignKey(Resume, on_delete=models.CASCADE, related_name='applications')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='submitted')
    applied_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    notes = models.TextField(blank=True)
    
    # Recruiter who is handling this application
    assigned_to = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, 
                                   related_name='assigned_applications')
    
    class Meta:
        unique_together = ['job', 'candidate']
    
    def __str__(self):
        return f"{self.candidate.get_full_name()} - {self.job.title}"

class Interview(models.Model):
    INTERVIEW_TYPES = [
        ('phone', 'Phone Screen'),
        ('video', 'Video Interview'),
        ('technical', 'Technical Interview'),
        ('behavioral', 'Behavioral Interview'),
        ('final', 'Final Interview'),
    ]
    
    application = models.ForeignKey(Application, on_delete=models.CASCADE, related_name='interviews')
    interview_type = models.CharField(max_length=20, choices=INTERVIEW_TYPES)
    scheduled_at = models.DateTimeField()
    duration = models.IntegerField(help_text="Duration in minutes")
    location = models.CharField(max_length=200, blank=True)
    meeting_link = models.URLField(blank=True)
    interviewer = models.ForeignKey(User, on_delete=models.CASCADE, related_name='interviews')
    status = models.CharField(max_length=20, default='scheduled')
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
```

### 5. Assessment and Scoring Models

```python
# assessments/models.py
from django.db import models
from django.contrib.auth import get_user_model
from applications.models import Application

User = get_user_model()

class PersonalityAssessment(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='personality')
    extraversion = models.FloatField()
    agreeableness = models.FloatField()
    conscientiousness = models.FloatField()
    neuroticism = models.FloatField()
    openness = models.FloatField()
    assessment_date = models.DateTimeField(auto_now_add=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return f"Personality Assessment for {self.user.get_full_name()}"

class Assessment(models.Model):
    ASSESSMENT_TYPES = [
        ('aptitude', 'Aptitude Test'),
        ('technical', 'Technical Skills'),
        ('personality', 'Personality Test'),
        ('situational', 'Situational Judgment'),
    ]
    
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='assessments')
    assessment_type = models.CharField(max_length=20, choices=ASSESSMENT_TYPES)
    score = models.FloatField()
    max_score = models.FloatField()
    completed_at = models.DateTimeField(auto_now_add=True)
    data = models.JSONField(default=dict)  # Store detailed assessment results
    created_at = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return f"{self.get_assessment_type_display()} - {self.user.get_full_name()}"

class Score(models.Model):
    SCORE_TYPES = [
        ('skill_match', 'Skill Matching Score'),
        ('experience_match', 'Experience Matching Score'),
        ('education_match', 'Education Matching Score'),
        ('personality_fit', 'Personality Fit Score'),
        ('technical_score', 'Technical Score'),
        ('aptitude_score', 'Aptitude Score'),
        ('overall_score', 'Overall Suitability Score'),
        ('job_relevance', 'Job Relevance Score'),
    ]
    
    application = models.ForeignKey(Application, on_delete=models.CASCADE, related_name='scores')
    score_type = models.CharField(max_length=20, choices=SCORE_TYPES)
    value = models.FloatField()
    max_value = models.FloatField(default=100)
    created_at = models.DateTimeField(auto_now_add=True)
    model_version = models.CharField(max_length=20, default='v1.0')
    
    class Meta:
        unique_together = ['application', 'score_type']
    
    def __str__(self):
        return f"{self.get_score_type_display()}: {self.value}/{self.max_value}"
```

### 6. Notification Models

```python
# notifications/models.py
from django.db import models
from django.contrib.auth import get_user_model

User = get_user_model()

class Notification(models.Model):
    NOTIFICATION_TYPES = [
        ('application_submitted', 'Application Submitted'),
        ('application_reviewed', 'Application Reviewed'),
        ('interview_scheduled', 'Interview Scheduled'),
        ('application_accepted', 'Application Accepted'),
        ('application_rejected', 'Application Rejected'),
        ('assessment_required', 'Assessment Required'),
        ('system_update', 'System Update'),
    ]
    
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notifications')
    type = models.CharField(max_length=30, choices=NOTIFICATION_TYPES)
    title = models.CharField(max_length=200)
    message = models.TextField()
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    
    # Optional related objects
    application_id = models.IntegerField(null=True, blank=True)
    job_id = models.IntegerField(null=True, blank=True)
    
    def __str__(self):
        return f"{self.title} - {self.user.get_full_name()}"
```

## Database Relationships Summary

### Primary Relationships
1. **User** ↔ **Company** (Many-to-One: recruiters belong to companies)
2. **User** ↔ **Resume** (One-to-Many: users can have multiple resumes)
3. **Job** ↔ **Application** (One-to-Many: jobs have many applications)
4. **User** ↔ **Application** (One-to-Many: candidates apply to many jobs)
5. **Application** ↔ **Score** (One-to-Many: applications have multiple score types)
6. **Application** ↔ **Interview** (One-to-Many: applications can have multiple interviews)

### Indexing Strategy
```sql
-- Performance indexes
CREATE INDEX idx_applications_status ON applications_application(status);
CREATE INDEX idx_applications_candidate ON applications_application(candidate_id);
CREATE INDEX idx_applications_job ON applications_application(job_id);
CREATE INDEX idx_jobs_company ON jobs_job(company_id);
CREATE INDEX idx_jobs_active ON jobs_job(is_active);
CREATE INDEX idx_scores_application ON assessments_score(application_id);
CREATE INDEX idx_scores_type ON assessments_score(score_type);
CREATE INDEX idx_notifications_user ON notifications_notification(user_id);
CREATE INDEX idx_notifications_unread ON notifications_notification(is_read, created_at);
```

## Data Migration Strategy

### Initial Data Loading
1. Load companies and job categories
2. Create admin users and test recruiters
3. Import sample jobs from dataset
4. Load personality assessment baselines
5. Create ML model version records

### Data Consistency
- Foreign key constraints ensure referential integrity
- Unique constraints prevent duplicate applications
- Check constraints validate score ranges
- Trigger-based audit logging for critical operations

## Performance Considerations

### Query Optimization
- Select_related for foreign key relationships
- Prefetch_related for many-to-many relationships
- Database-level filtering where possible
- Pagination for large result sets

### Caching Strategy
- Redis for session data
- Model instance caching for frequently accessed data
- Query result caching for analytics
- Static file caching with CDN

### Scaling Strategy
- Read replicas for analytics queries
- Database sharding by company for multi-tenant scaling
- Archive old applications to separate storage
- Partition large tables by date ranges
