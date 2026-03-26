from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.notifications.models import Notification


User = get_user_model()


class NotificationIntegrationTests(TestCase):
    def setUp(self):
        self.api_client = APIClient()
        self.password = 'StrongPass1!'
        self.admin_user = User.objects.create_user(
            username='admin_notifications',
            email='admin_notifications@example.com',
            password=self.password,
            role='admin',
            is_staff=True,
        )
        self.candidate = User.objects.create_user(
            username='candidate_notifications',
            email='candidate_notifications@example.com',
            password=self.password,
            role='candidate',
        )
        self.recruiter = User.objects.create_user(
            username='recruiter_notifications',
            email='recruiter_notifications@example.com',
            password=self.password,
            role='recruiter',
        )

    def test_candidate_can_list_only_own_notifications(self):
        own_notification = Notification.objects.create(
            user=self.candidate,
            title='Candidate Update',
            message='Your application was received.',
        )
        Notification.objects.create(
            user=self.recruiter,
            title='Recruiter Update',
            message='A new application was submitted.',
        )

        self.api_client.force_authenticate(user=self.candidate)
        response = self.api_client.get('/api/notifications/')

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(len(payload), 1)
        self.assertEqual(payload[0]['id'], own_notification.id)
        self.assertEqual(payload[0]['title'], 'Candidate Update')

    def test_candidate_can_mark_own_notification_as_read(self):
        notification = Notification.objects.create(
            user=self.candidate,
            title='Assessment Assigned',
            message='You have a new assessment.',
            is_read=False,
        )

        self.api_client.force_authenticate(user=self.candidate)
        response = self.api_client.patch(
            f'/api/notifications/{notification.id}/',
            {'is_read': True},
            format='json',
        )

        self.assertEqual(response.status_code, 200)
        notification.refresh_from_db()
        self.assertTrue(notification.is_read)

    def test_candidate_cannot_broadcast_notifications(self):
        self.api_client.force_authenticate(user=self.candidate)
        response = self.api_client.post(
            '/api/notifications/broadcast/',
            {
                'title': 'System Notice',
                'message': 'This should not be allowed.',
                'target': 'all',
            },
            format='json',
        )

        self.assertEqual(response.status_code, 403)

    def test_admin_can_broadcast_notifications_to_candidates(self):
        self.api_client.force_authenticate(user=self.admin_user)
        response = self.api_client.post(
            '/api/notifications/broadcast/',
            {
                'title': 'Maintenance Notice',
                'message': 'Candidate-facing maintenance update.',
                'target': 'candidate',
            },
            format='json',
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()['sent_count'], 1)
        self.assertTrue(
            Notification.objects.filter(
                user=self.candidate,
                title='Maintenance Notice',
            ).exists()
        )
        self.assertFalse(
            Notification.objects.filter(
                user=self.recruiter,
                title='Maintenance Notice',
            ).exists()
        )
