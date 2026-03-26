from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.views.generic import DetailView, ListView
from rest_framework.exceptions import PermissionDenied as DRFPermissionDenied
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.users.views import CsrfExemptSessionAuthentication

from .models import Conversation, Message, BlockedUser
from django.contrib.auth import get_user_model

User = get_user_model()

def _allowed_contact_role(user):
    if user.role == 'candidate':
        return 'recruiter'
    if user.role == 'recruiter':
        return 'candidate'
    return None


def _conversation_queryset_for_user(user):
    return (
        user.conversations.all()
        .prefetch_related('participants', 'messages')
        .order_by('-updated_at')
    )


def _serialize_conversations_for_user(user):
    conversations = []
    for conversation in _conversation_queryset_for_user(user):
        other_user = conversation.participants.exclude(id=user.id).first()
        if not other_user:
            continue
        last_message = conversation.messages.order_by('-created_at').first()
        unread_count = conversation.messages.filter(is_read=False).exclude(sender=user).count()
        conversation.other_user = other_user
        conversation.other_user_id = other_user.id
        conversation.last_message = last_message
        conversation.unread_count = unread_count
        conversations.append(conversation)
    return conversations


def _available_contacts_for_user(user):
    target_role = _allowed_contact_role(user)
    if not target_role:
        return []

    contacts_qs = User.objects.filter(role=target_role, is_active=True)

    existing_conversations = _serialize_conversations_for_user(user)
    conversation_map = {conversation.other_user_id: conversation for conversation in existing_conversations}

    contacts = []
    for contact in contacts_qs.order_by('username'):
        contact.existing_conversation = conversation_map.get(contact.id)
        if contact.role == 'recruiter':
            profile = getattr(contact, 'recruiter_profile', None)
            contact.directory_label = getattr(profile, 'company_name', '') or 'Recruiter'
        else:
            profile = getattr(contact, 'candidate_profile', None)
            contact.directory_label = getattr(profile, 'location', '') or 'Candidate'
        contacts.append(contact)
    return contacts


class MessengerAccessMixin(LoginRequiredMixin):
    login_url = '/login/'

    def dispatch(self, request, *args, **kwargs):
        if request.user.role not in {'candidate', 'recruiter'}:
            raise DjangoPermissionDenied('Messenger is available only for candidates and recruiters.')
        return super().dispatch(request, *args, **kwargs)


class MessengerHomeView(MessengerAccessMixin, ListView):
    template_name = 'messaging/messenger.html'
    context_object_name = 'conversations'

    def get_queryset(self):
        return _serialize_conversations_for_user(self.request.user)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['contacts'] = _available_contacts_for_user(self.request.user)
        context['active_conversation_id'] = None
        return context


class ChatDetailView(MessengerAccessMixin, DetailView):
    model = Conversation
    template_name = 'messaging/chat_detail.html'
    context_object_name = 'conversation'

    def get_queryset(self):
        return _conversation_queryset_for_user(self.request.user)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        self.object.messages.filter(~Q(sender=self.request.user), is_read=False).update(is_read=True)
        context['messages'] = self.object.messages.all().order_by('created_at')
        context['conversations'] = _serialize_conversations_for_user(self.request.user)
        context['contacts'] = _available_contacts_for_user(self.request.user)
        context['active_conversation_id'] = self.object.id
        chat_partner = self.object.participants.exclude(id=self.request.user.id).first()
        context['chat_partner'] = chat_partner
        context['is_blocked'] = BlockedUser.objects.filter(blocker=self.request.user, blocked=chat_partner).exists()
        return context

class SendMessageAPI(APIView):
    authentication_classes = (CsrfExemptSessionAuthentication,)
    permission_classes = (IsAuthenticated,)

    def post(self, request, convo_id):
        if request.user.role not in {'candidate', 'recruiter'}:
            raise DRFPermissionDenied('Messenger is available only for candidates and recruiters.')

        conversation = get_object_or_404(_conversation_queryset_for_user(request.user), id=convo_id)
        other_user = conversation.participants.exclude(id=request.user.id).first()

        # Check for blocks
        if BlockedUser.objects.filter(blocker=request.user, blocked=other_user).exists():
            return Response({'error': 'You have blocked this user.'}, status=status.HTTP_403_FORBIDDEN)
        if BlockedUser.objects.filter(blocker=other_user, blocked=request.user).exists():
            return Response({'error': 'This user has blocked you.'}, status=status.HTTP_403_FORBIDDEN)

        text = (request.data.get('text') or '').strip()
        if not text:
            return Response({'error': 'Empty message'}, status=status.HTTP_400_BAD_REQUEST)

        message = Message.objects.create(
            conversation=conversation,
            sender=request.user,
            text=text
        )
        conversation.save()
        return Response({
            'id': message.id,
            'sender': message.sender.username,
            'text': message.text,
            'created_at': message.created_at.strftime("%I:%M %p")
        })

class StartConversationView(APIView):
    authentication_classes = (CsrfExemptSessionAuthentication,)
    permission_classes = (IsAuthenticated,)

    def post(self, request, user_id):
        if request.user.role not in {'candidate', 'recruiter'}:
            raise DRFPermissionDenied('Messenger is available only for candidates and recruiters.')
        other_user = get_object_or_404(User, id=user_id)
        if other_user == request.user:
            return Response({'error': 'Cannot start a conversation with yourself.'}, status=status.HTTP_400_BAD_REQUEST)

        allowed_role = _allowed_contact_role(request.user)
        if other_user.role != allowed_role or not other_user.is_active:
            return Response({'error': 'This user is not available for messaging.'}, status=status.HTTP_400_BAD_REQUEST)

        convo = (
            Conversation.objects.filter(participants=request.user)
            .filter(participants=other_user)
            .order_by('-updated_at')
            .first()
        )
        if not convo:
            convo = Conversation.objects.create()
            convo.participants.add(request.user, other_user)

        return Response({
            'convo_id': convo.id,
            'redirect_url': f'/messenger/chat/{convo.id}/',
        })

class BlockUserAPI(APIView):
    authentication_classes = (CsrfExemptSessionAuthentication,)
    permission_classes = (IsAuthenticated,)

    def post(self, request, user_id):
        if request.user.role != 'recruiter':
            raise DRFPermissionDenied('Only recruiters can block candidates.')
        
        target_user = get_object_or_404(User, id=user_id)
        if target_user.role != 'candidate':
            return Response({'error': 'You can only block candidates.'}, status=status.HTTP_400_BAD_REQUEST)

        BlockedUser.objects.get_or_create(blocker=request.user, blocked=target_user)
        return Response({'status': 'success', 'message': f'User {target_user.username} blocked.'})

class UnblockUserAPI(APIView):
    authentication_classes = (CsrfExemptSessionAuthentication,)
    permission_classes = (IsAuthenticated,)

    def post(self, request, user_id):
        target_user = get_object_or_404(User, id=user_id)
        BlockedUser.objects.filter(blocker=request.user, blocked=target_user).delete()
        return Response({'status': 'success', 'message': f'User {target_user.username} unblocked.'})
