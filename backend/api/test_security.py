"""Access control for bulk export/import and for superuser management."""
from django.contrib.auth.models import Permission, User
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase

IN_MEMORY_CHANNELS = {'default': {'BACKEND': 'channels.layers.InMemoryChannelLayer'}}


def _staff(username, *codenames):
    user = User.objects.create_user(username=username, password='pw', email=f'{username}@example.com', is_staff=True)
    user.user_permissions.add(*Permission.objects.filter(codename__in=codenames))
    return User.objects.get(pk=user.pk)  # drop the cached permissions


@override_settings(CHANNEL_LAYERS=IN_MEMORY_CHANNELS)
class ExportAccessTests(APITestCase):
    def setUp(self):
        self.customer = User.objects.create_user(username='shopper', password='pw', email='shopper@example.com')
        self.staff = _staff('clerk', 'view_customer', 'view_order')
        self.boss = User.objects.create_superuser(username='boss', password='pw', email='boss@example.com')

    def test_anonymous_cannot_export(self):
        for model in ('customers', 'orders', 'payment_infos', 'products'):
            response = self.client.get(f'/export/{model}', {'format': 'json'})
            self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED, model)

    def test_customer_and_staff_cannot_export(self):
        for user in (self.customer, self.staff):
            self.client.force_authenticate(user)
            response = self.client.get('/export/customers', {'format': 'json'})
            self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN, user.username)

    def test_superuser_can_export(self):
        self.client.force_authenticate(self.boss)
        response = self.client.get('/export/customers', {'format': 'json'})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('shopper@example.com', response.content.decode())

    def test_unknown_model_is_400(self):
        self.client.force_authenticate(self.boss)
        self.assertEqual(self.client.get('/export/nope').status_code, status.HTTP_400_BAD_REQUEST)

    def test_staff_cannot_import(self):
        self.client.force_authenticate(self.staff)
        self.assertEqual(self.client.post('/import/products').status_code, status.HTTP_403_FORBIDDEN)


@override_settings(CHANNEL_LAYERS=IN_MEMORY_CHANNELS)
class SuperuserEscalationTests(APITestCase):
    def setUp(self):
        self.manager = _staff('manager', 'view_user', 'add_user', 'change_user', 'delete_user')
        self.boss = User.objects.create_superuser(username='boss', password='pw', email='boss@example.com')
        self.other = _staff('other')

    def test_staff_cannot_promote_self(self):
        self.client.force_authenticate(self.manager)
        response = self.client.patch(f'/users/{self.manager.id}/', {'is_superuser': True})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.manager.refresh_from_db()
        self.assertFalse(self.manager.is_superuser)

    def test_staff_cannot_create_superuser(self):
        self.client.force_authenticate(self.manager)
        response = self.client.post('/users/', {
            'username': 'sneaky', 'email': 'sneaky@example.com', 'password': 'Secret#123',
            'is_staff': True, 'is_superuser': True})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(User.objects.filter(username='sneaky').exists())

    def test_staff_cannot_edit_or_delete_superuser(self):
        self.client.force_authenticate(self.manager)
        response = self.client.patch(f'/users/{self.boss.id}/', {'password': 'Hijacked#1'})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.boss.refresh_from_db()
        self.assertTrue(self.boss.check_password('pw'))

        response = self.client.delete(f'/users/{self.boss.id}/')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(User.objects.filter(pk=self.boss.pk).exists())

    def test_staff_can_still_manage_regular_staff(self):
        self.client.force_authenticate(self.manager)
        response = self.client.patch(f'/users/{self.other.id}/', {'first_name': 'Renamed', 'is_superuser': False})
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

    def test_superuser_can_promote(self):
        self.client.force_authenticate(self.boss)
        response = self.client.patch(f'/users/{self.other.id}/', {'is_superuser': True})
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.other.refresh_from_db()
        self.assertTrue(self.other.is_superuser)

    def test_created_user_password_is_hashed_and_works(self):
        self.client.force_authenticate(self.manager)
        response = self.client.post('/users/', {
            'username': 'newstaff', 'email': 'newstaff@example.com', 'password': 'Secret#123', 'is_staff': True})
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        created = User.objects.get(username='newstaff')
        self.assertNotEqual(created.password, 'Secret#123')
        self.assertTrue(created.check_password('Secret#123'))
        self.assertNotIn('password', response.data)
