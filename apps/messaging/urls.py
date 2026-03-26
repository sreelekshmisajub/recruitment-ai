from django.urls import path
from .views import MessengerHomeView, ChatDetailView, SendMessageAPI, StartConversationView, BlockUserAPI, UnblockUserAPI

app_name = 'messaging'

urlpatterns = [
    path('', MessengerHomeView.as_view(), name='home'),
    path('chat/<int:pk>/', ChatDetailView.as_view(), name='chat_detail'),
    path('api/send/<int:convo_id>/', SendMessageAPI.as_view(), name='api_send'),
    path('api/start/<int:user_id>/', StartConversationView.as_view(), name='api_start'),
    path('api/block/<int:user_id>/', BlockUserAPI.as_view(), name='api_block'),
    path('api/unblock/<int:user_id>/', UnblockUserAPI.as_view(), name='api_unblock'),
]
