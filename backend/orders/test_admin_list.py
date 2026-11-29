"""Admin order list: server-side search, payment filters, ordering and page_size."""
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import override_settings
from rest_framework.test import APITestCase

from .models import Order, OrderStatus, PaymentInfo

IN_MEMORY_CHANNELS = {'default': {'BACKEND': 'channels.layers.InMemoryChannelLayer'}}


@override_settings(CHANNEL_LAYERS=IN_MEMORY_CHANNELS)
class AdminOrderListTests(APITestCase):
    def setUp(self):
        self.staff = User.objects.create_superuser(username='boss', password='pw', email='boss@example.com')
        self.client.force_authenticate(self.staff)
        pending = OrderStatus.get_by_code(OrderStatus.PENDING)
        self.orders = []
        for i in range(30):
            method = ['cod', 'Cash on delivery', 'sslcommerz'][i % 3]
            payment = PaymentInfo.objects.create(payment_method=method, is_paid=(method == 'sslcommerz'))
            self.orders.append(Order.objects.create(
                full_name=f'Customer {i}', phone=f'0170000{i:04d}', email=f'c{i}@example.com',
                order_status=pending, payment_info=payment, total_amount=Decimal(100 + i)))

    def _ids(self, response):
        return {o['id'] for o in response.data['results']}

    def test_search_by_id_finds_order_on_any_page(self):
        oldest = self.orders[0]  # would be on page 2 of the default list
        response = self.client.get('/orders/', {'search': str(oldest.id)})
        self.assertIn(oldest.id, self._ids(response))
        self.assertNotIn(self.orders[1].id, self._ids(response))  # exact id, not "contains"

    def test_search_by_name_and_phone(self):
        self.assertEqual(self.client.get('/orders/', {'search': 'Customer 7'}).data['count'], 1)
        self.assertEqual(self.client.get('/orders/', {'search': '01700000012'}).data['count'], 1)

    def test_payment_method_filter_groups_cod_spellings(self):
        response = self.client.get('/orders/', {'payment_method': 'cod,cash on delivery'})
        self.assertEqual(response.data['count'], 20)
        self.assertEqual(self.client.get('/orders/', {'payment_method': 'sslcommerz'}).data['count'], 10)

    def test_paid_filter(self):
        self.assertEqual(self.client.get('/orders/', {'payment_info__is_paid': True}).data['count'], 10)

    def test_ordering_by_amount(self):
        data = self.client.get('/orders/', {'ordering': 'total_amount'}).data['results']
        self.assertEqual(Decimal(str(data[0]['total_amount'])), Decimal('100'))

    def test_page_size(self):
        self.assertEqual(len(self.client.get('/orders/').data['results']), 20)
        self.assertEqual(len(self.client.get('/orders/', {'page_size': 12}).data['results']), 12)
        self.assertEqual(len(self.client.get('/orders/', {'page_size': 1000}).data['results']), 30)  # capped at 100
