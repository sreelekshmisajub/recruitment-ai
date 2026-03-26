# IntelliRecruit AI - System Architecture

## Overview
IntelliRecruit AI is a Machine Learning-based recruitment automation system that processes real resume data to provide intelligent candidate screening, evaluation, and job suitability scoring.

## System Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                           INTELLIRECRUIT AI SYSTEM                             │
├─────────────────────────────────────────────────────────────────────────────────┤
│                                                                                 │
│  ┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐             │
│  │   FRONTEND      │    │   FRONTEND      │    │   FRONTEND      │             │
│  │   (Candidate)   │    │  (Recruiter)    │    │    (Admin)      │             │
│  │                 │    │                 │    │                 │             │
│  │ - Resume Upload │    │ - Job Posting   │    │ - System Mgmt   │             │
│  │ - Application   │    │ - Candidate     │    │ - Analytics     │             │
│  │   Tracking      │    │   Evaluation    │    │ - User Mgmt     │             │
│  └─────────────────┘    └─────────────────┘    └─────────────────┘             │
│           │                       │                       │                     │
│           └───────────────────────┼───────────────────────┘                     │
│                                   │                                             │
├───────────────────────────────────┼─────────────────────────────────────────────┤
│                                   │                                             │
│                    ┌─────────────────────────────────┐                         │
│                    │      DJANGO REST API           │                         │
│                    │                                 │                         │
│                    │ ┌─────────────┐ ┌─────────────┐ │                         │
│                    │ │ Candidate   │ │ Recruiter   │ │                         │
│                    │ │ Module      │ │ Module      │ │                         │
│                    │ └─────────────┘ └─────────────┘ │                         │
│                    │                                 │                         │
│                    │ ┌─────────────┐ ┌─────────────┐ │                         │
│                    │ │ Admin       │ │ ML Pipeline │ │                         │
│                    │ │ Module      │ │ Integration │ │                         │
│                    │ └─────────────┘ └─────────────┘ │                         │
│                    └─────────────────────────────────┘                         │
│                                   │                                             │
├───────────────────────────────────┼─────────────────────────────────────────────┤
│                                   │                                             │
│                    ┌─────────────────────────────────┐                         │
│                    │      MACHINE LEARNING          │                         │
│                    │         PIPELINE               │                         │
│                    │                                 │                         │
│                    │ ┌─────────────────────────────┐ │                         │
│                    │ │    Resume Parser (spaCy)    │ │                         │
│                    │ └─────────────────────────────┘ │                         │
│                    │                                 │                         │
│                    │ ┌─────────────────────────────┐ │                         │
│                    │ │   Feature Extraction        │ │                         │
│                    │ │ - Skills Matching           │ │                         │
│                    │ │ - Experience Analysis       │ │                         │
│                    │ │ - Education Scoring         │ │                         │
│                    │ └─────────────────────────────┘ │                         │
│                    │                                 │                         │
│                    │ ┌─────────────────────────────┐ │                         │
│                    │ │  Personality Assessment     │ │                         │
│                    │ │  (Big Five Traits)          │ │                         │
│                    │ └─────────────────────────────┘ │                         │
│                    │                                 │                         │
│                    │ ┌─────────────────────────────┐ │                         │
│                    │ │  Suitability Scoring        │ │                         │
│                    │ │  (scikit-learn Models)      │ │                         │
│                    │ └─────────────────────────────┘ │                         │
│                    └─────────────────────────────────┘                         │
│                                   │                                             │
├───────────────────────────────────┼─────────────────────────────────────────────┤
│                                   │                                             │
│                    ┌─────────────────────────────────┐                         │
│                    │      DATABASE LAYER             │                         │
│                    │                                 │                         │
│                    │ ┌─────────────────────────────┐ │                         │
│                    │ │    PostgreSQL/SQLite        │ │                         │
│                    │ │                             │ │                         │
│                    │ │ - Users & Roles             │ │                         │
│                    │ │ - Jobs & Requirements       │ │                         │
│                    │ │ - Resumes & Applications    │ │                         │
│                    │ │ - Assessment Results        │ │                         │
│                    │ │ - ML Model Outputs          │ │                         │
│                    │ └─────────────────────────────┘ │                         │
│                    └─────────────────────────────────┘                         │
│                                   │                                             │
├───────────────────────────────────┼─────────────────────────────────────────────┤
│                                   │                                             │
│                    ┌─────────────────────────────────┐                         │
│                    │      DATA SOURCES              │                         │
│                    │                                 │                         │
│                    │ ┌─────────────────────────────┐ │                         │
│                    │ │      DATASETS               │ │                         │
│                    │ │                             │ │                         │
│                    │ │ • resume_matching_data.csv  │ │                         │
│                    │ │ • processed_recruitment_    │ │                         │
│                    │ │   data.csv                  │ │                         │
│                    │ │ • personality_data.csv      │ │                         │
│                    │ │ • processed_features.csv    │ │                         │
│                    │ └─────────────────────────────┘ │                         │
│                    └─────────────────────────────────┘                         │
│                                                                                 │
└─────────────────────────────────────────────────────────────────────────────────┘
```

## Data Flow Architecture

```
Resume Upload → Text Extraction → Feature Engineering → ML Scoring → Database Storage → API Response

1. Resume Upload (Frontend)
   ↓
2. File Processing & Text Extraction (spaCy NLP)
   ↓
3. Feature Engineering
   - Skills Matching (against job requirements)
   - Experience Analysis (years calculation)
   - Education Scoring (qualification matching)
   - Keyword Density Analysis
   ↓
4. Personality Assessment Integration
   - Big Five Traits Analysis
   - Personality-Job Interaction Scoring
   ↓
5. ML Model Prediction
   - Job Suitability Probability (0-100%)
   - Technical Composite Score
   - Overall Performance Score
   ↓
6. Database Storage
   - Application Status (Accepted/Rejected/In-Process)
   - All Scores and Metrics
   - Audit Trail
   ↓
7. Real-time Notifications
   - Candidate Updates
   - Recruiter Alerts
   - Admin Dashboard Updates
```

## Technology Stack

### Backend
- **Framework**: Django 4.2 + Django REST Framework
- **Language**: Python 3.11
- **Database**: PostgreSQL (Production) / SQLite (Development)

### AI/ML Components
- **NLP**: spaCy for resume parsing and text processing
- **ML**: scikit-learn for predictive modeling
- **Feature Engineering**: pandas, numpy
- **Text Processing**: NLTK, regex

### Frontend
- **Core**: HTML5, CSS3, JavaScript (ES6+)
- **UI Framework**: Bootstrap 5
- **Charts**: Chart.js for analytics
- **File Upload**: Dropzone.js

### Infrastructure
- **Web Server**: Gunicorn + Nginx
- **Caching**: Redis
- **Task Queue**: Celery for ML processing
- **File Storage**: Local filesystem (development) / AWS S3 (production)

## Core Modules

### 1. Candidate Module
- Profile management
- Resume upload and parsing
- Job search and application
- Application tracking
- Assessment completion

### 2. Recruiter Module  
- Job posting and management
- Candidate screening and evaluation
- Application status management
- Interview scheduling
- Analytics dashboard

### 3. Admin Module
- User management
- System configuration
- ML model monitoring
- Data analytics and reporting
- Audit logs

## ML Pipeline Components

### Resume Parser
- Text extraction from PDF/DOCX
- Structured data extraction (skills, experience, education)
- Keyword and phrase identification
- Semantic analysis with spaCy

### Feature Engineering
- **Skills Matching**: Jaccard similarity between resume and job requirements
- **Experience Analysis**: Years of experience calculation and validation
- **Education Scoring**: Qualification level matching and scoring
- **Personality Integration**: Big Five traits analysis for job fit

### Scoring Models
- **Technical Score**: Skills and experience weighted scoring
- **Personality Score**: Job-personality fit analysis
- **Overall Suitability**: Ensemble model combining all features
- **Selection Probability**: Logistic regression for hiring likelihood

## Database Schema Design

### Core Tables
- **Users**: Authentication and role management
- **Jobs**: Job postings with requirements
- **Resumes**: Parsed resume data and features
- **Applications**: Job applications with status tracking
- **Assessments**: Personality and aptitude test results
- **Scores**: ML model outputs and suitability scores

### Relationships
- Users → Applications (1:many)
- Jobs → Applications (1:many)
- Resumes → Applications (1:1)
- Applications → Scores (1:many)

## Security & Performance

### Security
- JWT-based authentication
- Role-based access control (RBAC)
- Input validation and sanitization
- File upload security scanning
- GDPR compliance for personal data

### Performance
- Database query optimization
- Caching for frequently accessed data
- Asynchronous ML processing
- CDN for static assets
- Database indexing strategy

## Scalability Considerations

### Horizontal Scaling
- Load balancer configuration
- Database read replicas
- Microservices architecture readiness
- Container deployment (Docker)

### ML Model Scaling
- Model versioning and A/B testing
- Real-time vs batch processing
- Feature store implementation
- Model monitoring and retraining pipeline
