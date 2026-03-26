import shutil
import tempfile
from io import BytesIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from PIL import Image
from rest_framework.test import APIClient

from apps.jobs.models import Application, Job
from apps.jobs.services import SCORING_VERSION
from apps.notifications.models import Notification

from .models import CandidateProfile, Feedback, RecruiterProfile


TEST_MEDIA_ROOT = tempfile.mkdtemp(prefix='users_test_media_')


def tearDownModule():
    shutil.rmtree(TEST_MEDIA_ROOT, ignore_errors=True)


User = get_user_model()


@override_settings(MEDIA_ROOT=TEST_MEDIA_ROOT)
class UserIntegrationTests(TestCase):
    def setUp(self):
        self.api_client = APIClient()
        self.web_client = Client()
        self.password = 'StrongPass1!'
        self.candidate = User.objects.create_user(
            username='deepika',
            email='deepika@example.com',
            password=self.password,
            role='candidate',
        )
        self.recruiter = User.objects.create_user(
            username='recruiter1',
            email='recruiter@example.com',
            password=self.password,
            role='recruiter',
        )
        self.admin_user = User.objects.create_user(
            username='admin1',
            email='admin@example.com',
            password=self.password,
            role='admin',
            is_staff=True,
        )

    def ensure_recruiter_profile(self):
        profile, _ = RecruiterProfile.objects.update_or_create(
            user=self.recruiter,
            defaults={
                'company_name': 'Tech Corp Solutions',
                'company_website': 'https://techcorp.example.com',
                'designation': 'Senior Recruiter',
                'is_verified': True,
            },
        )
        self.recruiter.username = 'Maya_Recruiter'
        self.recruiter.phone = '9876543210'
        self.recruiter.save(update_fields=['username', 'phone'])
        return profile

    def test_public_registration_rejects_admin_role(self):
        response = self.api_client.post(
            '/api/users/',
            {
                'username': 'platform_admin',
                'email': 'platform_admin@example.com',
                'password': self.password,
                'role': 'admin',
            },
            format='json',
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn('role', response.json())
        self.assertFalse(User.objects.filter(username='platform_admin').exists())

    def test_candidate_cannot_list_users_api(self):
        self.api_client.force_authenticate(user=self.candidate)

        response = self.api_client.get('/api/users/')

        self.assertEqual(response.status_code, 403)

    def test_recruiter_cannot_open_candidate_notifications_page(self):
        self.web_client.force_login(self.recruiter)

        response = self.web_client.get('/candidate/notifications/')

        self.assertEqual(response.status_code, 403)

    def test_admin_can_open_admin_dashboard(self):
        self.web_client.force_login(self.admin_user)

        response = self.web_client.get('/admin-panel/')

        self.assertEqual(response.status_code, 200)

    def test_candidate_registration_generates_registration_based_candidate_id(self):
        response = self.api_client.post(
            '/api/users/',
            {
                'username': 'Anu Candidate',
                'email': 'anu@example.com',
                'password': self.password,
                'role': 'candidate',
            },
            format='json',
        )

        self.assertEqual(response.status_code, 201)
        payload = response.json()
        self.assertRegex(payload['candidate_id'], r'^CAND-\d{8}-\d{6}$')
        self.assertEqual(payload['role'], 'candidate')

    def test_recruiter_registration_generates_company_based_recruiter_id(self):
        response = self.api_client.post(
            '/api/users/',
            {
                'username': 'Maya Recruiter',
                'email': 'maya@example.com',
                'password': self.password,
                'role': 'recruiter',
                'company_name': 'Tech Corp Solutions',
            },
            format='json',
        )

        self.assertEqual(response.status_code, 201)
        payload = response.json()
        self.assertRegex(payload['recruiter_id'], r'^RECR-TECHCORP-\d{6}$')
        self.assertEqual(payload['role'], 'recruiter')

    def test_recruiters_from_same_company_receive_unique_recruiter_ids(self):
        first = self.api_client.post(
            '/api/users/',
            {
                'username': 'Priya Recruiter',
                'email': 'priya@example.com',
                'password': self.password,
                'role': 'recruiter',
                'company_name': 'Global Works',
            },
            format='json',
        )
        second = self.api_client.post(
            '/api/users/',
            {
                'username': 'Nila Recruiter',
                'email': 'nila@example.com',
                'password': self.password,
                'role': 'recruiter',
                'company_name': 'Global Works',
            },
            format='json',
        )

        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 201)
        self.assertNotEqual(first.json()['recruiter_id'], second.json()['recruiter_id'])
        self.assertTrue(first.json()['recruiter_id'].startswith('RECR-GLOBALWO-'))
        self.assertTrue(second.json()['recruiter_id'].startswith('RECR-GLOBALWO-'))

    def test_candidate_profile_update_cannot_override_generated_candidate_id(self):
        profile, _ = CandidateProfile.objects.get_or_create(user=self.candidate)
        original_candidate_id = profile.candidate_uid

        self.api_client.force_authenticate(user=self.candidate)
        response = self.api_client.patch(
            '/api/users/profile/',
            {
                'candidate_id': 'CAND-20260322-999999',
                'phone': '9207002130',
                'location': 'Malappuram',
                'bio': 'Motivated software candidate with strong problem-solving and communication skills.',
                'education_summary': 'Bachelor of Computer Science',
                'skills': ['Python'],
            },
            format='multipart',
        )

        self.assertEqual(response.status_code, 200)
        profile.refresh_from_db()
        self.assertEqual(profile.candidate_uid, original_candidate_id)

    def test_candidate_profile_patch_persists_fields_and_renders_on_profile_page(self):
        self.api_client.force_authenticate(user=self.candidate)

        response = self.api_client.patch(
            '/api/users/profile/',
            {
                'username': 'Deepika K P',
                'phone': '9207002130',
                'location': 'Malappuram, Kerala',
                'bio': 'Motivated MCA student focused on building reliable software products.',
                'education_summary': 'Master of Computer Applications',
                'linkedin_url': 'https://www.linkedin.com/in/deepika-kp',
                'total_experience_years': '2',
                'skills': ['Python', 'HTML', 'CSS'],
            },
            format='multipart',
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload['skills'], ['Python', 'HTML', 'CSS'])
        self.assertEqual(payload['location'], 'Malappuram, Kerala')
        self.assertEqual(payload['total_experience_years'], 2)

        self.candidate.refresh_from_db()
        profile = self.candidate.candidate_profile
        self.assertEqual(self.candidate.username, 'Deepika_K_P')
        self.assertEqual(self.candidate.phone, '9207002130')
        self.assertEqual(profile.location, 'Malappuram, Kerala')
        self.assertEqual(profile.bio, 'Motivated MCA student focused on building reliable software products.')
        self.assertEqual(profile.education_summary, 'Master of Computer Applications')
        self.assertEqual(profile.linkedin_url, 'https://www.linkedin.com/in/deepika-kp')
        self.assertEqual(profile.skills, ['Python', 'HTML', 'CSS'])
        self.assertEqual(profile.total_experience_years, 2)

        self.web_client.force_login(self.candidate)
        page = self.web_client.get('/candidate/profile/')

        self.assertEqual(page.status_code, 200)
        self.assertContains(page, 'Malappuram, Kerala')
        self.assertContains(page, 'Motivated MCA student focused on building reliable software products.')
        self.assertContains(page, 'Python, HTML, CSS')

    def test_candidate_profile_patch_rejects_blank_skills(self):
        profile, _ = CandidateProfile.objects.get_or_create(user=self.candidate)
        profile.skills = ['Python', 'HTML']
        profile.save(update_fields=['skills'])

        self.api_client.force_authenticate(user=self.candidate)
        response = self.api_client.patch(
            '/api/users/profile/',
            {
                'skills': [''],
            },
            format='multipart',
        )

        self.assertEqual(response.status_code, 400)
        profile.refresh_from_db()
        self.assertEqual(profile.skills, ['Python', 'HTML'])

    def test_candidate_profile_patch_rejects_non_ten_digit_phone(self):
        self.api_client.force_authenticate(user=self.candidate)

        response = self.api_client.patch(
            '/api/users/profile/',
            {
                'phone': '98765',
            },
            format='multipart',
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn('phone', response.json())

    def test_candidate_resume_upload_persists_and_renders_on_profile_page(self):
        self.api_client.force_authenticate(user=self.candidate)
        resume = SimpleUploadedFile(
            'deepika_resume.txt',
            b'Deepika K P\nPython\nHTML\nCSS\n',
            content_type='text/plain',
        )

        response = self.api_client.patch(
            '/api/users/profile/',
            {
                'resume': resume,
            },
            format='multipart',
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload['resume'])
        self.assertTrue(payload['resume_url'])
        self.assertEqual(payload['resume_name'], 'deepika_resume.txt')

        profile = CandidateProfile.objects.get(user=self.candidate)
        self.assertTrue(bool(profile.resume))

        self.web_client.force_login(self.candidate)
        page = self.web_client.get('/candidate/profile/')

        self.assertEqual(page.status_code, 200)
        self.assertContains(page, 'Your resume is uploaded and available in your profile.')
        self.assertContains(page, 'View Resume')

    @patch('apps.users.serializers.validate_human_profile_photo', return_value=(True, ''))
    def test_candidate_profile_photo_upload_persists_and_renders_on_profile_page(self, _mock_validate_photo):
        self.api_client.force_authenticate(user=self.candidate)

        image_buffer = BytesIO()
        image = Image.new('RGB', (120, 120), color='white')
        image.save(image_buffer, format='PNG')
        image_buffer.seek(0)
        profile_photo = SimpleUploadedFile(
            'deepika_profile.png',
            image_buffer.getvalue(),
            content_type='image/png',
        )

        response = self.api_client.patch(
            '/api/users/profile/',
            {
                'profile_photo': profile_photo,
            },
            format='multipart',
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload['profile_photo'])
        self.assertTrue(payload['profile_photo_url'])

        profile = CandidateProfile.objects.get(user=self.candidate)
        self.assertTrue(bool(profile.profile_photo))
        self.assertTrue(profile.profile_photo_verified)

        self.web_client.force_login(self.candidate)
        page = self.web_client.get('/candidate/profile/')

        self.assertEqual(page.status_code, 200)
        self.assertContains(page, 'candidate_profiles/photos/')
        self.assertContains(page, 'profile-photo-preview')

    def test_recruiter_profile_patch_persists_fields_and_renders_on_profile_page(self):
        self.ensure_recruiter_profile()
        self.api_client.force_authenticate(user=self.recruiter)

        response = self.api_client.patch(
            '/api/users/profile/',
            {
                'username': 'Maya Joseph',
                'phone': '9123456789',
                'company_name': 'Northstar Talent',
                'designation': 'Lead Recruiter',
                'company_website': 'https://northstar.example.com',
            },
            format='multipart',
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload['username'], 'Maya_Joseph')
        self.assertEqual(payload['phone'], '9123456789')
        self.assertEqual(payload['company_name'], 'Northstar Talent')
        self.assertEqual(payload['designation'], 'Lead Recruiter')
        self.assertEqual(payload['company_website'], 'https://northstar.example.com')

        self.recruiter.refresh_from_db()
        profile = self.recruiter.recruiter_profile
        self.assertEqual(self.recruiter.username, 'Maya_Joseph')
        self.assertEqual(self.recruiter.phone, '9123456789')
        self.assertEqual(profile.company_name, 'Northstar Talent')
        self.assertEqual(profile.designation, 'Lead Recruiter')
        self.assertEqual(profile.company_website, 'https://northstar.example.com')

        self.web_client.force_login(self.recruiter)
        page = self.web_client.get('/recruiter/profile/')

        self.assertEqual(page.status_code, 200)
        self.assertContains(page, 'Northstar Talent')
        self.assertContains(page, 'Lead Recruiter')
        self.assertContains(page, 'https://northstar.example.com')

    def test_recruiter_profile_patch_rejects_non_ten_digit_phone(self):
        self.ensure_recruiter_profile()
        self.api_client.force_authenticate(user=self.recruiter)

        response = self.api_client.patch(
            '/api/users/profile/',
            {
                'phone': '98765',
            },
            format='multipart',
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn('phone', response.json())

    def test_recruiter_profile_patch_rejects_invalid_company_website(self):
        self.ensure_recruiter_profile()
        self.api_client.force_authenticate(user=self.recruiter)

        response = self.api_client.patch(
            '/api/users/profile/',
            {
                'company_website': 'company.local',
            },
            format='multipart',
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn('company_website', response.json())

    def test_candidate_applications_page_lists_saved_applications(self):
        job = Job.objects.create(
            recruiter=self.recruiter,
            title='Python Developer',
            company_name='Tech Corp',
            description='Build backend services',
            required_skills=['Python'],
            preferred_skills=[],
            min_experience=0,
            required_education=[],
            location='Remote',
            employment_type='Full-time',
        )
        other_job = Job.objects.create(
            recruiter=self.recruiter,
            title='Frontend Developer',
            company_name='Tech Corp',
            description='Build UI features',
            required_skills=['JavaScript'],
            preferred_skills=[],
            min_experience=0,
            required_education=[],
            location='Remote',
            employment_type='Full-time',
        )

        Application.objects.create(
            job=job,
            candidate=self.candidate,
            resume=SimpleUploadedFile('resume_python.txt', b'Name: Deepika\nPython', content_type='text/plain'),
        )
        Application.objects.create(
            job=other_job,
            candidate=self.candidate,
            resume=SimpleUploadedFile('resume_other.txt', b'Name: Deepika\nJavaScript', content_type='text/plain'),
        )

        self.web_client.force_login(self.candidate)
        response = self.web_client.get('/candidate/applications/')

        self.assertEqual(response.status_code, 200)
        applications = response.context['applications']
        self.assertEqual(len(applications), 2)
        self.assertEqual(len({application.job_id for application in applications}), 2)
        self.assertContains(response, 'Python Developer')
        self.assertContains(response, 'Frontend Developer')

    def test_candidate_application_status_page_shows_specific_application(self):
        job = Job.objects.create(
            recruiter=self.recruiter,
            title='Backend Engineer',
            company_name='Tech Corp',
            description='Build backend services',
            required_skills=['Python'],
            preferred_skills=[],
            min_experience=0,
            required_education=[],
            location='Remote',
            employment_type='Full-time',
        )
        application = Application.objects.create(
            job=job,
            candidate=self.candidate,
            resume=SimpleUploadedFile('resume_backend.txt', b'Deepika\nPython', content_type='text/plain'),
        )

        self.web_client.force_login(self.candidate)
        response = self.web_client.get(f'/candidate/application-status/{application.id}/')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['application'].id, application.id)
        self.assertContains(response, 'Application Status')
        self.assertContains(response, 'Backend Engineer')

    def test_candidate_dashboard_backfills_outdated_match_scores(self):
        job = Job.objects.create(
            recruiter=self.recruiter,
            title='Python Developer',
            company_name='Tech Corp',
            description='Need Python and API development skills.',
            key_responsibilities='Build backend APIs.',
            required_skills=['Python', 'API'],
            preferred_skills=['Docker'],
            min_experience=1,
            required_education=['Bachelor'],
            location='Remote',
            employment_type='Full-time',
        )
        application = Application.objects.create(
            job=job,
            candidate=self.candidate,
            resume=SimpleUploadedFile(
                'resume_python.txt',
                (
                    b'Deepika\n'
                    b'Skills: Python, API, Docker\n'
                    b'Experience: 1 years of experience\n'
                    b'Education: Bachelor of Computer Science\n'
                ),
                content_type='text/plain',
            ),
            suitability_score=0.0,
            status='In-Process',
            screening_details={},
        )

        self.web_client.force_login(self.candidate)
        response = self.web_client.get('/candidate/dashboard/')

        self.assertEqual(response.status_code, 200)
        application.refresh_from_db()
        self.assertEqual(application.screening_details['scoring_version'], SCORING_VERSION)
        self.assertGreater(application.suitability_score, 0.0)
        self.assertContains(response, 'Python Developer')

    def test_recruiter_dashboard_shows_blank_avg_score_when_no_applications_exist(self):
        Job.objects.create(
            recruiter=self.recruiter,
            title='Backend Developer',
            company_name='Tech Corp',
            description='Build backend services',
            required_skills=['Python'],
            preferred_skills=[],
            min_experience=0,
            required_education=[],
            location='Remote',
            employment_type='Full-time',
        )

        self.web_client.force_login(self.recruiter)
        response = self.web_client.get('/recruiter/dashboard/')

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.context['avg_score'])
        self.assertContains(response, 'No scored applications yet')

    def test_recruiter_dashboard_backfills_outdated_scores_before_calculating_average(self):
        job = Job.objects.create(
            recruiter=self.recruiter,
            title='Python Developer',
            company_name='Tech Corp',
            description='Need Python and API development skills.',
            key_responsibilities='Build backend APIs.',
            required_skills=['Python', 'API'],
            preferred_skills=['Docker'],
            min_experience=1,
            required_education=['Bachelor'],
            location='Remote',
            employment_type='Full-time',
        )
        application = Application.objects.create(
            job=job,
            candidate=self.candidate,
            resume=SimpleUploadedFile(
                'resume_python.txt',
                (
                    b'Deepika\n'
                    b'Skills: Python, API, Docker\n'
                    b'Experience: 1 years of experience\n'
                    b'Education: Bachelor of Computer Science\n'
                ),
                content_type='text/plain',
            ),
            suitability_score=0.0,
            status='In-Process',
            screening_details={},
        )

        self.web_client.force_login(self.recruiter)
        response = self.web_client.get('/recruiter/dashboard/')

        self.assertEqual(response.status_code, 200)
        application.refresh_from_db()
        self.assertEqual(application.screening_details['scoring_version'], SCORING_VERSION)
        self.assertGreater(application.suitability_score, 0.0)
        self.assertEqual(response.context['total_apps_count'], 1)
        self.assertGreater(response.context['avg_score'], 0.0)
        self.assertContains(response, 'Python Developer')

    def test_jobs_page_shows_already_applied_jobs_with_badge(self):
        applied_job = Job.objects.create(
            recruiter=self.recruiter,
            title='Applied Python Developer',
            company_name='Tech Corp',
            description='Python API role',
            required_skills=['Python'],
            preferred_skills=[],
            min_experience=0,
            required_education=[],
            location='Remote',
            employment_type='Full-time',
        )
        available_job = Job.objects.create(
            recruiter=self.recruiter,
            title='Available Backend Developer',
            company_name='Tech Corp',
            description='Python backend role',
            required_skills=['Python'],
            preferred_skills=[],
            min_experience=0,
            required_education=[],
            location='Remote',
            employment_type='Full-time',
        )
        CandidateProfile.objects.update_or_create(
            user=self.candidate,
            defaults={
                'skills': ['Python'],
                'parsed_skills': ['Python'],
                'education_summary': 'Bachelor of Computer Science',
                'parsed_education': ['Bachelor of Computer Science'],
                'total_experience_years': 1,
                'parsed_experience_years': 1,
            },
        )
        Application.objects.create(
            job=applied_job,
            candidate=self.candidate,
            resume=SimpleUploadedFile('resume_applied.txt', b'Deepika\nPython', content_type='text/plain'),
        )

        self.web_client.force_login(self.candidate)
        response = self.web_client.get('/jobs/')

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Available Backend Developer')
        self.assertContains(response, 'Applied Python Developer')
        self.assertContains(response, 'Already Applied')

    def test_jobs_page_track_progress_links_to_application_status_page(self):
        applied_job = Job.objects.create(
            recruiter=self.recruiter,
            title='Applied QA Engineer',
            company_name='Tech Corp',
            description='Quality assurance role',
            required_skills=['Testing'],
            preferred_skills=[],
            min_experience=0,
            required_education=[],
            location='Remote',
            employment_type='Full-time',
        )
        CandidateProfile.objects.update_or_create(
            user=self.candidate,
            defaults={
                'skills': ['Testing'],
                'parsed_skills': ['Testing'],
                'education_summary': 'Bachelor of Computer Science',
                'parsed_education': ['Bachelor of Computer Science'],
                'total_experience_years': 1,
                'parsed_experience_years': 1,
            },
        )
        application = Application.objects.create(
            job=applied_job,
            candidate=self.candidate,
            resume=SimpleUploadedFile('resume_testing.txt', b'Deepika\nTesting', content_type='text/plain'),
        )

        self.web_client.force_login(self.candidate)
        response = self.web_client.get('/jobs/')

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'/candidate/application-status/{application.id}/')

    def test_jobs_page_shows_low_match_jobs_sorted_by_resume_score(self):
        high_match_job = Job.objects.create(
            recruiter=self.recruiter,
            title='Python Backend Developer',
            company_name='Tech Corp',
            description='Python API backend role',
            required_skills=['Python', 'API'],
            preferred_skills=[],
            min_experience=1,
            required_education=['Bachelor'],
            location='Remote',
            employment_type='Full-time',
        )
        low_match_job = Job.objects.create(
            recruiter=self.recruiter,
            title='Machine Learning Engineer',
            company_name='Tech Corp',
            description='TensorFlow and PyTorch role',
            required_skills=['TensorFlow', 'PyTorch'],
            preferred_skills=[],
            min_experience=3,
            required_education=['Master'],
            location='Remote',
            employment_type='Full-time',
        )
        CandidateProfile.objects.update_or_create(
            user=self.candidate,
            defaults={
                'skills': ['Python', 'API'],
                'parsed_skills': ['Python', 'API'],
                'education_summary': 'Bachelor of Computer Science',
                'parsed_education': ['Bachelor of Computer Science'],
                'total_experience_years': 1,
                'parsed_experience_years': 1,
            },
        )

        self.web_client.force_login(self.candidate)
        response = self.web_client.get('/jobs/')

        self.assertEqual(response.status_code, 200)
        jobs = list(response.context['jobs'])
        self.assertEqual(jobs[0].id, high_match_job.id)
        self.assertEqual(jobs[1].id, low_match_job.id)
        self.assertContains(response, 'Python Backend Developer')
        self.assertContains(response, 'Machine Learning Engineer')

    def test_jobs_page_without_resume_still_shows_jobs(self):
        job = Job.objects.create(
            recruiter=self.recruiter,
            title='Support Engineer',
            company_name='Tech Corp',
            description='Support role',
            required_skills=['Communication'],
            preferred_skills=[],
            min_experience=0,
            required_education=[],
            location='Remote',
            employment_type='Full-time',
        )

        self.web_client.force_login(self.candidate)
        response = self.web_client.get('/jobs/')

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, job.title)
        self.assertContains(response, 'Upload your resume in Profile to view all jobs ranked by your resume match.')

    def test_candidate_notifications_page_shows_all_notifications_and_marks_them_read(self):
        older = Notification.objects.create(
            user=self.candidate,
            title='Application Received',
            message='Your application was received.',
            is_read=False,
        )
        newer = Notification.objects.create(
            user=self.candidate,
            title='Assessment Assigned',
            message='You have a new assessment.',
            is_read=False,
        )

        self.web_client.force_login(self.candidate)
        response = self.web_client.get('/candidate/notifications/')

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, older.title)
        self.assertContains(response, newer.title)
        self.assertEqual(len(response.context['notifications']), 2)
        older.refresh_from_db()
        newer.refresh_from_db()
        self.assertTrue(older.is_read)
        self.assertTrue(newer.is_read)

    def test_recruiter_notifications_page_shows_all_notifications_and_marks_them_read(self):
        older = Notification.objects.create(
            user=self.recruiter,
            title='New Candidate Application',
            message='A candidate applied for Python Developer.',
            is_read=False,
        )
        newer = Notification.objects.create(
            user=self.recruiter,
            title='Application Status Updated',
            message='A recruiter action was recorded.',
            is_read=False,
        )

        self.web_client.force_login(self.recruiter)
        response = self.web_client.get('/recruiter/notifications/')

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, older.title)
        self.assertContains(response, newer.title)
        self.assertEqual(len(response.context['notifications']), 2)
        older.refresh_from_db()
        newer.refresh_from_db()
        self.assertTrue(older.is_read)
        self.assertTrue(newer.is_read)

    def test_removed_recriter_analytics_route_returns_404(self):
        self.web_client.force_login(self.recruiter)

        response = self.web_client.get('/recriter/analytics/')

        self.assertEqual(response.status_code, 404)

    def test_candidate_can_submit_feedback(self):
        self.web_client.force_login(self.candidate)

        response = self.web_client.post(
            '/candidate/feedback/',
            {
                'subject': 'Dashboard issue',
                'rating': '4',
                'message': 'The application list was not clear on mobile.',
            },
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        feedback = Feedback.objects.get(user=self.candidate, subject='Dashboard issue')
        self.assertEqual(feedback.message, 'The application list was not clear on mobile.')
        self.assertEqual(feedback.rating, 4)
        self.assertContains(response, 'Dashboard issue')
        self.assertContains(response, '&#9733;', html=False)

    def test_recruiter_can_submit_feedback(self):
        self.ensure_recruiter_profile()
        self.web_client.force_login(self.recruiter)

        response = self.web_client.post(
            '/recruiter/feedback/',
            {
                'subject': 'Application list issue',
                'message': 'The recruiter application list should support bulk actions.',
            },
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        feedback = Feedback.objects.get(user=self.recruiter, subject='Application list issue')
        self.assertEqual(feedback.message, 'The recruiter application list should support bulk actions.')
        self.assertContains(response, 'Application list issue')

    def test_admin_feedback_list_includes_recruiter_feedback(self):
        Feedback.objects.create(
            user=self.recruiter,
            subject='Recruiter workflow gap',
            message='Need a faster way to shortlist candidates.',
        )

        self.web_client.force_login(self.admin_user)
        response = self.web_client.get('/admin-panel/feedback/')

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Recruiter workflow gap')
        self.assertContains(response, self.recruiter.username)
        self.assertContains(response, 'Recruiter')

    def test_admin_feedback_detail_shows_candidate_rating(self):
        feedback = Feedback.objects.create(
            user=self.candidate,
            subject='Candidate feedback',
            message='The feedback form is clear.',
            rating=5,
        )

        self.web_client.force_login(self.admin_user)
        response = self.web_client.get(f'/admin-panel/feedback/{feedback.id}/')

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '5/5')

    def test_admin_can_respond_to_feedback_and_candidate_gets_notification(self):
        feedback = Feedback.objects.create(
            user=self.candidate,
            subject='Profile upload issue',
            message='The upload progress was unclear.',
        )

        self.web_client.force_login(self.admin_user)
        response = self.web_client.post(
            f'/admin-panel/feedback/{feedback.id}/',
            {'admin_response': 'The issue has been fixed.'},
        )

        self.assertEqual(response.status_code, 302)
        feedback.refresh_from_db()
        self.assertEqual(feedback.admin_response, 'The issue has been fixed.')
        self.assertTrue(feedback.is_resolved)
        self.assertTrue(
            Notification.objects.filter(
                user=self.candidate,
                title='Feedback Response',
                message__icontains='Profile upload issue',
            ).exists()
        )

    def test_admin_users_api_filters_by_role(self):
        self.api_client.force_authenticate(user=self.admin_user)

        response = self.api_client.get('/api/users/admin_users/?role=recruiter')

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload)
        self.assertTrue(all(user['role'] == 'recruiter' for user in payload))
        self.assertEqual(payload[0]['username'], self.recruiter.username)

    def test_admin_can_update_user_status_and_create_notification(self):
        self.api_client.force_authenticate(user=self.admin_user)

        response = self.api_client.patch(
            f'/api/users/{self.candidate.id}/status/',
            {'is_active': False},
            format='json',
        )

        self.assertEqual(response.status_code, 200)
        self.candidate.refresh_from_db()
        self.assertFalse(self.candidate.is_active)
        self.assertTrue(
            Notification.objects.filter(
                user=self.candidate,
                title='Account Status Updated',
                message__icontains='deactivated',
            ).exists()
        )

    def test_admin_can_verify_recruiter_via_api(self):
        profile, _ = RecruiterProfile.objects.get_or_create(
            user=self.recruiter,
            defaults={
                'company_name': 'Recruiter One',
                'designation': 'Recruiter',
                'is_verified': False,
            },
        )
        profile.is_verified = False
        profile.save(update_fields=['is_verified'])

        self.api_client.force_authenticate(user=self.admin_user)
        response = self.api_client.patch(
            f'/api/users/{self.recruiter.id}/verify-recruiter/',
            {'is_verified': True},
            format='json',
        )

        self.assertEqual(response.status_code, 200)
        profile.refresh_from_db()
        self.assertTrue(profile.is_verified)
        self.assertTrue(
            Notification.objects.filter(
                user=self.recruiter,
                title='Recruiter Verification Updated',
                message__icontains='verified',
            ).exists()
        )
