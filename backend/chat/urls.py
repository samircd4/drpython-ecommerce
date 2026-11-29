from django.urls import path
from .views import (
    ConversationListAPIView, 
    MessageListAPIView, 
    CustomerChatView, 
    MarkAsReadAPIView,
    ChatMessageUploadView,
    ChatUnreadCountAPIView,
)

urlpatterns = [
    path('unread-count/', ChatUnreadCountAPIView.as_view(), name='chat-unread-count'),
    path('read/<int:pk>/', MarkAsReadAPIView.as_view(), name='mark-as-read'),
    path('init/', CustomerChatView.as_view(), name='customer-chat-init'),
    path('upload/', ChatMessageUploadView.as_view(), name='chat-upload'),
    path('<int:conversation_id>/messages/', MessageListAPIView.as_view(), name='message-list'),
    path('', ConversationListAPIView.as_view(), name='conversation-list'),
]
