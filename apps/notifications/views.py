from django.contrib.auth import get_user_model
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from apps.users.views import CsrfExemptSessionAuthentication

from .models import Notification
from .serializers import NotificationSerializer

User = get_user_model()


class NotificationViewSet(viewsets.ModelViewSet):
    serializer_class = NotificationSerializer
    authentication_classes = (CsrfExemptSessionAuthentication,)
    permission_classes = (permissions.IsAuthenticated,)
    http_method_names = ['get', 'patch', 'post', 'head', 'options']

    def get_queryset(self):
        queryset = Notification.objects.filter(user=self.request.user).order_by('-created_at')
        is_read = self.request.query_params.get('is_read')
        if is_read is not None:
            normalized = str(is_read).strip().lower()
            if normalized in {'true', '1'}:
                queryset = queryset.filter(is_read=True)
            elif normalized in {'false', '0'}:
                queryset = queryset.filter(is_read=False)
        return queryset

    def create(self, request, *args, **kwargs):
        raise PermissionDenied('Use the broadcast action for system announcements.')

    def _ensure_admin(self, request):
        if request.user.role != 'admin' and not request.user.is_staff:
            raise PermissionDenied('Admin access required.')

    @action(detail=False, methods=['post'])
    def broadcast(self, request):
        self._ensure_admin(request)

        title = (request.data.get('title') or '').strip()
        message = (request.data.get('message') or '').strip()
        target = (request.data.get('target') or 'all').strip().lower()

        if not title or not message:
            return Response({'error': 'title and message are required.'}, status=status.HTTP_400_BAD_REQUEST)

        recipients = User.objects.filter(is_active=True)
        if target in {'candidate', 'recruiter', 'admin'}:
            recipients = recipients.filter(role=target)
        elif target != 'all':
            return Response({'error': 'target must be all, candidate, recruiter, or admin.'}, status=status.HTTP_400_BAD_REQUEST)

        notifications = [
            Notification(user=user, title=title, message=message)
            for user in recipients
        ]
        Notification.objects.bulk_create(notifications)

        return Response(
            {
                'title': title,
                'target': target,
                'sent_count': len(notifications),
            },
            status=status.HTTP_201_CREATED,
        )
