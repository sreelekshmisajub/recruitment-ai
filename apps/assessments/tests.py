import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.assessments.models import Assessment
from apps.jobs.models import Application, Job
from apps.users.models import RecruiterProfile


TEST_MEDIA_ROOT = tempfile.mkdtemp(prefix='assessments_test_media_')


def tearDownModule():
    shutil.rmtree(TEST_MEDIA_ROOT, ignore_errors=True)


User = get_user_model()


@override_settings(MEDIA_ROOT=TEST_MEDIA_ROOT)
class AssessmentIntegrationTests(TestCase):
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
        self.application = Application.objects.create(
            job=self.job,
            candidate=self.candidate,
            resume=SimpleUploadedFile(
                'resume.txt',
                b'Name: Deepika\nSkills: Python',
                content_type='text/plain',
            ),
        )
        self.assessment = Assessment.objects.create(
            application=self.application,
            assigned_by=self.recruiter,
            test_type='aptitude',
            instructions='Answer the aptitude questions.',
            max_score=100.0,
        )

    def test_candidate_cannot_self_score_assessment(self):
        self.api_client.force_authenticate(user=self.candidate)

        response = self.api_client.patch(
            f'/api/assessments/{self.assessment.id}/',
            {'score': 90},
            format='json',
        )

        self.assertEqual(response.status_code, 400)
        self.assessment.refresh_from_db()
        self.assertIsNone(self.assessment.score)
        self.assertEqual(self.assessment.status, 'Assigned')

    def test_candidate_submission_then_recruiter_evaluation_flow(self):
        self.api_client.force_authenticate(user=self.candidate)
        candidate_response = self.api_client.patch(
            f'/api/assessments/{self.assessment.id}/',
            {'submission_text': 'Completed all aptitude questions carefully.'},
            format='json',
        )
        self.assertEqual(candidate_response.status_code, 200)

        self.assessment.refresh_from_db()
        self.assertEqual(self.assessment.status, 'Completed')
        self.assertEqual(self.assessment.submission_text, 'Completed all aptitude questions carefully.')
        self.assertIsNone(self.assessment.score)

        self.api_client.force_authenticate(user=self.recruiter)
        recruiter_response = self.api_client.patch(
            f'/api/assessments/{self.assessment.id}/',
            {
                'score': 88.5,
                'feedback': 'Good analytical reasoning.',
            },
            format='json',
        )

        self.assertEqual(recruiter_response.status_code, 200)
        self.assessment.refresh_from_db()
        self.assertEqual(self.assessment.score, 88.5)
        self.assertEqual(self.assessment.feedback, 'Good analytical reasoning.')
