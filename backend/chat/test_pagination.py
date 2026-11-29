from django.contrib.auth.models import User
from django.test import override_settings
from rest_framework.test import APITestCase

from .models import Conversation, Message

IN_MEMORY_CHANNELS = {'default': {'BACKEND': 'channels.layers.InMemoryChannelLayer'}}


@override_settings(CHANNEL_LAYERS=IN_MEMORY_CHANNELS)
class ChatPagingTests(APITestCase):
    def setUp(self):
        self.staff = User.objects.create_user(username='agent', password='pw', is_staff=True)
        self.customer = User.objects.create_user(username='buyer', password='pw', email='b@example.com')
        self.conversation = Conversation.objects.create(customer=self.customer)
        self.messages = [
            Message.objects.create(conversation=self.conversation, sender=self.customer, text=f'msg {i}')
            for i in range(60)
        ]
        self.url = f'/chats/{self.conversation.id}/messages/'
        self.client.force_authenticate(self.staff)

    def _texts(self, data):
        return [m['text'] for m in data]

    def test_default_is_still_paginated_oldest_first(self):
        data = self.client.get(self.url).data
        self.assertEqual(data['count'], 60)
        self.assertEqual(data['results'][0]['text'], 'msg 0')

    def test_limit_returns_newest_oldest_first(self):
        data = self.client.get(self.url, {'limit': 50}).data
        self.assertEqual(len(data), 50)
        self.assertEqual(self._texts(data)[0], 'msg 10')
        self.assertEqual(self._texts(data)[-1], 'msg 59')

    def test_before_loads_older_page(self):
        newest = self.client.get(self.url, {'limit': 50}).data
        older = self.client.get(self.url, {'limit': 50, 'before': newest[0]['id']}).data
        self.assertEqual(self._texts(older), [f'msg {i}' for i in range(10)])

    def test_limit_is_capped_and_validated(self):
        self.assertEqual(len(self.client.get(self.url, {'limit': 5000}).data), 60)
        self.assertEqual(self.client.get(self.url, {'limit': 'abc'}).status_code, 400)

    def test_unread_count_covers_all_conversations(self):
        # 25 conversations: more than one page of /chats/
        for i in range(25):
            user = User.objects.create_user(username=f'c{i}', password='pw', email=f'c{i}@example.com')
            conv = Conversation.objects.create(customer=user)
            Message.objects.create(conversation=conv, sender=user, text='hi')
        response = self.client.get('/chats/unread-count/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['unread_count'], 60 + 25)

    def test_unread_count_is_staff_only(self):
        self.client.force_authenticate(self.customer)
        self.assertEqual(self.client.get('/chats/unread-count/').status_code, 403)
