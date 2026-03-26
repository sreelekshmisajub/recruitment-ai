from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from rest_framework.test import APIClient

from apps.messaging.models import Conversation, Message
from apps.users.models import CandidateProfile, RecruiterProfile


User = get_user_model()


class MessagingIntegrationTests(TestCase):
    def setUp(self):
        self.client = Client()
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
        self.other_candidate = User.objects.create_user(
            username='othercandidate',
            email='othercandidate@example.com',
            password=self.password,
            role='candidate',
        )

        CandidateProfile.objects.get_or_create(
            user=self.candidate,
            defaults={'location': 'Malappuram'},
        )
        CandidateProfile.objects.get_or_create(
            user=self.other_candidate,
            defaults={'location': 'Kochi'},
        )
        RecruiterProfile.objects.get_or_create(
            user=self.recruiter,
            defaults={
                'company_name': 'Tech Corp',
                'designation': 'Recruiter',
                'is_verified': True,
            },
        )

    def test_candidate_messenger_home_shows_active_recruiters(self):
        self.client.force_login(self.candidate)

        response = self.client.get('/messenger/')

        self.assertEqual(response.status_code, 200)
        contacts = response.context['contacts']
        self.assertEqual(len(contacts), 1)
        self.assertEqual(contacts[0].id, self.recruiter.id)
        self.assertContains(response, 'recruiter1')

    def test_recruiter_messenger_home_shows_active_candidates(self):
        self.client.force_login(self.recruiter)

        response = self.client.get('/messenger/')

        self.assertEqual(response.status_code, 200)
        contacts = response.context['contacts']
        self.assertEqual({contact.id for contact in contacts}, {self.candidate.id, self.other_candidate.id})
        self.assertContains(response, 'deepika')
        self.assertContains(response, 'othercandidate')

    def test_candidate_can_start_conversation_with_recruiter(self):
        self.api_client.force_authenticate(user=self.candidate)

        response = self.api_client.post(f'/messenger/api/start/{self.recruiter.id}/', {}, format='json')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(Conversation.objects.count(), 1)
        conversation = Conversation.objects.get()
        self.assertEqual(set(conversation.participants.values_list('id', flat=True)), {self.candidate.id, self.recruiter.id})
        self.assertEqual(response.json()['redirect_url'], f'/messenger/chat/{conversation.id}/')

    def test_candidate_cannot_start_conversation_with_another_candidate(self):
        self.api_client.force_authenticate(user=self.candidate)

        response = self.api_client.post(f'/messenger/api/start/{self.other_candidate.id}/', {}, format='json')

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Conversation.objects.count(), 0)

    def test_participant_can_send_message(self):
        conversation = Conversation.objects.create()
        conversation.participants.add(self.candidate, self.recruiter)
        self.api_client.force_authenticate(user=self.candidate)

        response = self.api_client.post(
            f'/messenger/api/send/{conversation.id}/',
            {'text': 'Hello recruiter'},
            format='json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(Message.objects.count(), 1)
        message = Message.objects.get()
        self.assertEqual(message.sender, self.candidate)
        self.assertEqual(message.text, 'Hello recruiter')
