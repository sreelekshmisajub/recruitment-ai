from django.urls import path
from .views import (
    RecruiterAssessmentDashboardView, 
    AssessmentCreateAJAXView, 
    CandidateAssessmentDashboardView, 
    AssessmentExamView, 
    AssessmentSubmitAJAXView,
    AIQuestionGenerateView
)

urlpatterns = [
    # Recruiter
    path('recruiter/', RecruiterAssessmentDashboardView.as_view(), name='recruiter-assessments-dashboard'),
    path('recruiter/create-ajax/', AssessmentCreateAJAXView.as_view(), name='assessment-create-ajax'),
    path('recruiter/ai-generate/', AIQuestionGenerateView.as_view(), name='assessment-ai-generate'),
    
    # Candidate
    path('candidate/', CandidateAssessmentDashboardView.as_view(), name='candidate-assessments-dashboard'),
    path('candidate/<int:pk>/start/', AssessmentExamView.as_view(), name='assessment-start'),
    path('candidate/<int:pk>/submit/', AssessmentSubmitAJAXView.as_view(), name='assessment-submit-ajax'),
]
