from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path
from django.urls import reverse_lazy

from apps.users.views_ui import (
    AdminAnalyticsView,
    AdminDashboardView,
    AdminManageCandidatesView,
    AdminManageJobsView,
    AdminManageRecruitersView,
    AdminNotificationsView,
    AdminSettingsView,
    CandidateApplicationsView,
    CandidateApplicationStatusView,
    CandidateDashboardView,
    CandidateNotificationsView,
    CandidateProfileView,
    CandidateSettingsView,
    JobDetailView,
    JobListView,
    LandingPageView,
    LoginView,
    LogoutView,
    RecruiterApplicationDetailView,
    RecruiterApplicationsView,
    RecruiterAnalyticsView,
    RecruiterDashboardView,
    RecruiterManageJobsView,
    RecruiterNotificationsView,
    RecruiterPostJobView,
    RecruiterProfileView,
    RecruiterSettingsView,
    CandidateFeedbackView,
    AdminFeedbackListView,
    AdminFeedbackDetailView,
    RegisterView,
    RecruiterFeedbackView,
)
from apps.assessments.views import (
    RecruiterAssessmentDashboardView,
    CandidateAssessmentDashboardView,
    AssessmentExamView
)

urlpatterns = [
    path('', LandingPageView.as_view(), name='home'),
    path('jobs/', JobListView.as_view(), name='jobs-list'),
    path('jobs/<int:pk>/', JobDetailView.as_view(), name='job-detail'),
    path('login/', LoginView.as_view(), name='login'),
    path('logout/', LogoutView, name='logout'),
    path('register/', RegisterView.as_view(), name='register'),
    path(
        'password-reset/',
        auth_views.PasswordResetView.as_view(
            template_name='public/password_reset_form.html',
            email_template_name='public/password_reset_email.txt',
            subject_template_name='public/password_reset_subject.txt',
            success_url=reverse_lazy('password_reset_done'),
        ),
        name='password_reset',
    ),
    path(
        'password-reset/done/',
        auth_views.PasswordResetDoneView.as_view(
            template_name='public/password_reset_done.html',
        ),
        name='password_reset_done',
    ),
    path(
        'reset/<uidb64>/<token>/',
        auth_views.PasswordResetConfirmView.as_view(
            template_name='public/password_reset_confirm.html',
            success_url=reverse_lazy('password_reset_complete'),
        ),
        name='password_reset_confirm',
    ),
    path(
        'reset/done/',
        auth_views.PasswordResetCompleteView.as_view(
            template_name='public/password_reset_complete.html',
        ),
        name='password_reset_complete',
    ),

    # Candidate Module
    path('candidate/dashboard/', CandidateDashboardView.as_view(), name='candidate-dashboard'),
    path('candidate/profile/', CandidateProfileView.as_view(), name='candidate-profile'),
    path('candidate/applications/', CandidateApplicationsView.as_view(), name='candidate-applications'),
    path('candidate/application-status/<int:pk>/', CandidateApplicationStatusView.as_view(), name='candidate-application-status'),
    path('candidate/assessments/', CandidateAssessmentDashboardView.as_view(), name='candidate-assessments'),
    path('candidate/assessment/<int:pk>/start/', AssessmentExamView.as_view(), name='assessment-start'),
    path('candidate/notifications/', CandidateNotificationsView.as_view(), name='candidate-notifications'),
    path('candidate/settings/', CandidateSettingsView.as_view(), name='candidate-settings'),
    path('candidate/feedback/', CandidateFeedbackView.as_view(), name='candidate-feedback'),

    # Recruiter Module
    path('recruiter/dashboard/', RecruiterDashboardView.as_view(), name='recruiter-dashboard'),
    path('recruiter/profile/', RecruiterProfileView.as_view(), name='recruiter-profile'),
    path('recruiter/post-job/', RecruiterPostJobView.as_view(), name='recruiter-post-job'),
    path('recruiter/manage-jobs/', RecruiterManageJobsView.as_view(), name='recruiter-manage-jobs'),
    path('recruiter/applications/', RecruiterApplicationsView.as_view(), name='recruiter-applications'),
    path('recruiter/applications/<int:pk>/', RecruiterApplicationDetailView.as_view(), name='recruiter-application-detail'),
    path('recruiter/assessments/', RecruiterAssessmentDashboardView.as_view(), name='recruiter-assessments'),
    path('recruiter/analytics/', RecruiterAnalyticsView.as_view(), name='recruiter-analytics'),
    path('recruiter/notifications/', RecruiterNotificationsView.as_view(), name='recruiter-notifications'),
    path('recruiter/feedback/', RecruiterFeedbackView.as_view(), name='recruiter-feedback'),
    path('recruiter/settings/', RecruiterSettingsView.as_view(), name='recruiter-settings'),

    # Admin Module
    path('admin-panel/', AdminDashboardView.as_view(), name='admin-dashboard'),
    path('admin-panel/manage-candidates/', AdminManageCandidatesView.as_view(), name='admin-manage-candidates'),
    path('admin-panel/manage-recruiters/', AdminManageRecruitersView.as_view(), name='admin-manage-recruiters'),
    path('admin-panel/manage-jobs/', AdminManageJobsView.as_view(), name='admin-manage-jobs'),
    path('admin-panel/analytics/', AdminAnalyticsView.as_view(), name='admin-analytics'),
    path('admin-panel/notifications/', AdminNotificationsView.as_view(), name='admin-notifications'),
    path('admin-panel/settings/', AdminSettingsView.as_view(), name='admin-settings'),
    path('admin-panel/feedback/', AdminFeedbackListView.as_view(), name='admin-feedback-list'),
    path('admin-panel/feedback/<int:pk>/', AdminFeedbackDetailView.as_view(), name='admin-feedback-detail'),

    path('admin/', admin.site.urls),
    path('api/users/', include('apps.users.urls')),
    path('api/jobs/', include('apps.jobs.urls')),
    path('api/assessments/', include('apps.assessments.urls')),
    path('api/notifications/', include('apps.notifications.urls')),
    path('messenger/', include('apps.messaging.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
