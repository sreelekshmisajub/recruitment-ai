import shutil
import tempfile
from io import BytesIO

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image
from rest_framework.test import APIClient

from apps.jobs.models import Application, Job, JobCompanyImage
from apps.jobs.services import SCORING_VERSION, backfill_application_screening, run_application_screening
from apps.users.models import CandidateProfile, RecruiterProfile


TEST_MEDIA_ROOT = tempfile.mkdtemp(prefix='jobs_test_media_')


def tearDownModule():
    shutil.rmtree(TEST_MEDIA_ROOT, ignore_errors=True)


User = get_user_model()


@override_settings(MEDIA_ROOT=TEST_MEDIA_ROOT)
class JobApplicationIntegrationTests(TestCase):
    def setUp(self):
        self.api_client = APIClient()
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
        RecruiterProfile.objects.get_or_create(
            user=self.recruiter,
            defaults={
                'company_name': 'Tech Corp',
                'designation': 'Recruiter',
                'is_verified': True,
            },
        )
        self.job = Job.objects.create(
            recruiter=self.recruiter,
            title='Python Developer',
            company_name='Tech Corp',
            description='Build Python services',
            required_skills=['Python'],
            preferred_skills=[],
            min_experience=0,
            required_education=[],
            location='Remote',
            employment_type='Full-time',
        )

    def _build_resume(self):
        return SimpleUploadedFile(
            'resume.txt',
            b'Name: Deepika\nSkills: Python\nExperience: 1 years of experience\nEducation: Bachelor of Computer Science',
            content_type='text/plain',
        )

    def test_candidate_can_apply_for_job_through_api(self):
        self.api_client.force_authenticate(user=self.candidate)

        response = self.api_client.post(
            '/api/jobs/applications/',
            {
                'job': self.job.id,
                'resume': self._build_resume(),
            },
            format='multipart',
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(Application.objects.count(), 1)
        application = Application.objects.get()
        self.assertEqual(application.candidate, self.candidate)
        self.assertEqual(application.job, self.job)

    def test_recruiter_can_create_job_with_about_company_and_multiple_company_images(self):
        self.api_client.force_authenticate(user=self.recruiter)

        image_buffer_one = BytesIO()
        Image.new('RGB', (120, 80), color='navy').save(image_buffer_one, format='PNG')
        image_buffer_one.seek(0)
        company_image_one = SimpleUploadedFile(
            'company_one.png',
            image_buffer_one.getvalue(),
            content_type='image/png',
        )
        image_buffer_two = BytesIO()
        Image.new('RGB', (120, 80), color='teal').save(image_buffer_two, format='PNG')
        image_buffer_two.seek(0)
        company_image_two = SimpleUploadedFile(
            'company_two.png',
            image_buffer_two.getvalue(),
            content_type='image/png',
        )
        image_buffer_three = BytesIO()
        Image.new('RGB', (120, 80), color='purple').save(image_buffer_three, format='PNG')
        image_buffer_three.seek(0)
        company_image_three = SimpleUploadedFile(
            'company_three.png',
            image_buffer_three.getvalue(),
            content_type='image/png',
        )

        response = self.api_client.post(
            '/api/jobs/posts/',
            {
                'title': 'Platform Engineer',
                'company_name': 'Northstar Talent',
                'about_company': 'Northstar Talent builds hiring software for enterprise recruiting teams.',
                'company_images': [company_image_one, company_image_two, company_image_three],
                'description': 'Build internal platform services.',
                'key_responsibilities': 'Maintain platform APIs and infrastructure.',
                'required_skills': ['Python', 'Django'],
                'preferred_skills': ['AWS'],
                'min_experience': '2',
                'required_education': ['Bachelor'],
                'location': 'Remote',
                'employment_type': 'Full-time',
                'salary_range': '10 LPA - 15 LPA',
                'benefits': 'Health insurance and remote work support.',
            },
            format='multipart',
        )

        self.assertEqual(response.status_code, 201)
        job = Job.objects.get(title='Platform Engineer')
        self.assertEqual(job.about_company, 'Northstar Talent builds hiring software for enterprise recruiting teams.')
        self.assertFalse(bool(job.company_image))
        self.assertEqual(JobCompanyImage.objects.filter(job=job).count(), 3)

    def test_recruiter_cannot_create_job_with_less_than_three_company_images(self):
        self.api_client.force_authenticate(user=self.recruiter)

        image_buffer_one = BytesIO()
        Image.new('RGB', (120, 80), color='navy').save(image_buffer_one, format='PNG')
        image_buffer_one.seek(0)
        company_image_one = SimpleUploadedFile(
            'company_one.png',
            image_buffer_one.getvalue(),
            content_type='image/png',
        )
        image_buffer_two = BytesIO()
        Image.new('RGB', (120, 80), color='teal').save(image_buffer_two, format='PNG')
        image_buffer_two.seek(0)
        company_image_two = SimpleUploadedFile(
            'company_two.png',
            image_buffer_two.getvalue(),
            content_type='image/png',
        )

        response = self.api_client.post(
            '/api/jobs/posts/',
            {
                'title': 'Support Engineer',
                'company_name': 'Northstar Talent',
                'about_company': 'Northstar Talent builds hiring software for enterprise recruiting teams.',
                'company_images': [company_image_one, company_image_two],
                'description': 'Respond to platform support issues.',
                'key_responsibilities': 'Handle incidents and support tickets.',
                'required_skills': ['Support'],
                'preferred_skills': ['Communication'],
                'min_experience': '1',
                'required_education': ['Bachelor'],
                'location': 'Remote',
                'employment_type': 'Full-time',
                'salary_range': '5 LPA - 7 LPA',
                'benefits': 'Hybrid support team.',
            },
            format='multipart',
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn('company_images', response.json())

    def test_candidate_can_apply_using_saved_profile_resume(self):
        profile, _ = CandidateProfile.objects.get_or_create(user=self.candidate)
        profile.resume.save('profile_resume.txt', self._build_resume())

        self.api_client.force_authenticate(user=self.candidate)
        response = self.api_client.post(
            '/api/jobs/applications/',
            {
                'job': self.job.id,
            },
            format='multipart',
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(Application.objects.count(), 1)
        application = Application.objects.get()
        self.assertTrue(bool(application.resume))

    def test_candidate_application_requires_uploaded_or_profile_resume(self):
        self.api_client.force_authenticate(user=self.candidate)

        response = self.api_client.post(
            '/api/jobs/applications/',
            {
                'job': self.job.id,
            },
            format='multipart',
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn('resume', response.json())

    def test_candidate_cannot_apply_twice_for_same_job(self):
        Application.objects.create(
            job=self.job,
            candidate=self.candidate,
            resume=self._build_resume(),
        )
        self.api_client.force_authenticate(user=self.candidate)

        response = self.api_client.post(
            '/api/jobs/applications/',
            {
                'job': self.job.id,
                'resume': self._build_resume(),
            },
            format='multipart',
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn('job', response.json())

    def test_candidate_cannot_apply_when_job_suitability_score_is_below_fifty(self):
        low_match_job = Job.objects.create(
            recruiter=self.recruiter,
            title='Machine Learning Engineer',
            company_name='Tech Corp',
            description='Need TensorFlow, PyTorch, NLP, and MLOps experience.',
            required_skills=['TensorFlow', 'PyTorch', 'NLP'],
            preferred_skills=['Docker'],
            min_experience=3,
            required_education=['Master'],
            location='Remote',
            employment_type='Full-time',
        )
        self.api_client.force_authenticate(user=self.candidate)

        response = self.api_client.post(
            '/api/jobs/applications/',
            {
                'job': low_match_job.id,
                'resume': self._build_resume(),
            },
            format='multipart',
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn('job', response.json())
        self.assertIn('Minimum 50% is required', response.json()['job'])

    def test_candidate_cannot_delete_application_via_api(self):
        application = Application.objects.create(
            job=self.job,
            candidate=self.candidate,
            resume=self._build_resume(),
        )
        self.api_client.force_authenticate(user=self.candidate)

        response = self.api_client.delete(f'/api/jobs/applications/{application.id}/')

        self.assertEqual(response.status_code, 405)
        self.assertTrue(Application.objects.filter(id=application.id).exists())

    def test_recruiter_can_update_application_status(self):
        application = Application.objects.create(
            job=self.job,
            candidate=self.candidate,
            resume=self._build_resume(),
        )
        self.api_client.force_authenticate(user=self.recruiter)

        response = self.api_client.patch(
            f'/api/jobs/applications/{application.id}/',
            {
                'status': 'Rejected',
                'reason': 'Missing production Django experience.',
            },
            format='json',
        )

        self.assertEqual(response.status_code, 200)
        application.refresh_from_db()
        self.assertEqual(application.status, 'Rejected')
        self.assertIn('Missing production Django experience.', application.rejection_reasons)

    def test_run_application_screening_uses_resume_and_full_job_details_for_score(self):
        job = Job.objects.create(
            recruiter=self.recruiter,
            title='Backend Python Engineer',
            company_name='Tech Corp',
            description='Build Python APIs, work with Docker and AWS, and collaborate on backend services.',
            key_responsibilities='Design REST API integrations and maintain cloud deployments.',
            required_skills=['Python', 'API'],
            preferred_skills=['Docker', 'AWS'],
            min_experience=2,
            required_education=['Bachelor'],
            location='Remote',
            employment_type='Full-time',
        )
        application = Application.objects.create(
            job=job,
            candidate=self.candidate,
            resume=SimpleUploadedFile(
                'backend_resume.txt',
                (
                    b'Deepika\n'
                    b'Skills: Python, API, Docker, AWS\n'
                    b'Experience: 2 years of experience\n'
                    b'Education: Bachelor of Computer Science\n'
                ),
                content_type='text/plain',
            ),
        )

        payload = run_application_screening(application)

        application.refresh_from_db()
        self.assertGreaterEqual(application.suitability_score, 80)
        self.assertEqual(application.screening_details['scoring_version'], SCORING_VERSION)
        self.assertIn('score_breakdown', application.screening_details)
        self.assertIn('required_skills', application.screening_details['score_breakdown'])
        self.assertIn('preferred_skills', application.screening_details['score_breakdown'])
        self.assertEqual(
            application.screening_details['score_breakdown']['required_skills']['matched'],
            ['api', 'python'],
        )
        self.assertEqual(payload['score_payload']['total_score'], application.suitability_score)

    def test_backfill_application_screening_refreshes_outdated_scores(self):
        application = Application.objects.create(
            job=self.job,
            candidate=self.candidate,
            resume=self._build_resume(),
            suitability_score=12.0,
            status='Accepted',
            screening_details={'skills': {'passed': True}},
        )

        refreshed = backfill_application_screening([application])

        refreshed_application = refreshed[0]
        refreshed_application.refresh_from_db()
        self.assertEqual(refreshed_application.screening_details['scoring_version'], SCORING_VERSION)
        self.assertGreater(refreshed_application.suitability_score, 12.0)
