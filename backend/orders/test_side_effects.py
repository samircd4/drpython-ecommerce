"""Tests for order side effects: payment-failed notifications, order emails, invoice footer."""
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase, override_settings

from utils.emails import send_order_email
from utils.pdf import _display_website
from web.models import Notification

from .models import Order, OrderStatus, PaymentInfo
from .tasks import send_order_placed_email_task

IN_MEMORY_CHANNELS = {'default': {'BACKEND': 'channels.layers.InMemoryChannelLayer'}}
FAIL_URL = '/payment/sslcommerz/fail/'


@override_settings(CHANNEL_LAYERS=IN_MEMORY_CHANNELS)
class PaymentFailedNotificationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='payer', password='pw', email='payer@example.com')
        self.tran_id = 'ORD1-ABCDEF12'

    def _order(self, method='sslcommerz', tran_id=None, is_paid=False):
        payment = PaymentInfo.objects.create(
            payment_method=method, transaction_id=tran_id or self.tran_id, is_paid=is_paid)
        return Order.objects.create(
            customer=self.user.customer, payment_info=payment,
            order_status=OrderStatus.get_by_code(OrderStatus.PENDING), total_amount=Decimal('100.00'))

    def _failed_notifications(self):
        return Notification.objects.filter(user=self.user, type='payment', title__startswith='Payment failed')

    def test_matching_transaction_notifies_once(self):
        self._order()
        self.client.post(FAIL_URL, {'tran_id': self.tran_id})
        self.client.get(FAIL_URL, {'tran_id': self.tran_id})  # browser fallback hits it again
        self.assertEqual(self._failed_notifications().count(), 1)

    def test_order_id_alone_does_not_notify(self):
        order = self._order()
        for _ in range(3):
            response = self.client.get(FAIL_URL, {'value_a': order.id})
            self.assertEqual(response.status_code, 302)  # still redirects to the failed page
        self.assertEqual(self._failed_notifications().count(), 0)

    def test_wrong_transaction_id_does_not_notify(self):
        order = self._order()
        self.client.get(FAIL_URL, {'tran_id': 'ORD1-GUESSED0', 'value_a': order.id})
        self.assertEqual(self._failed_notifications().count(), 0)

    def test_cod_order_does_not_notify(self):
        self._order(method='cod')
        self.client.post(FAIL_URL, {'tran_id': self.tran_id})
        self.assertEqual(self._failed_notifications().count(), 0)

    def test_paid_order_does_not_notify(self):
        self._order(is_paid=True)
        self.client.post(FAIL_URL, {'tran_id': self.tran_id})
        self.assertEqual(self._failed_notifications().count(), 0)

    def test_new_attempt_notifies_again(self):
        order = self._order()
        self.client.post(FAIL_URL, {'tran_id': self.tran_id})
        PaymentInfo.objects.filter(pk=order.payment_info_id).update(transaction_id='ORD1-RETRY999')
        self.client.post(FAIL_URL, {'tran_id': 'ORD1-RETRY999'})
        self.assertEqual(self._failed_notifications().count(), 2)


@override_settings(CHANNEL_LAYERS=IN_MEMORY_CHANNELS)
class OrderEmailRetryTests(TestCase):
    def test_no_recipient_is_skipped_not_failed(self):
        order = Order.objects.create(phone='01700000000', total_amount=Decimal('10.00'))
        self.assertIsNone(send_order_email(order, 'order_placed_email.html', 'Subject'))

    @patch('orders.tasks.send_order_placed_email', return_value=None)
    def test_skipped_email_is_not_retried(self, mock_send):
        order = Order.objects.create(phone='01700000000', total_amount=Decimal('10.00'))
        result = send_order_placed_email_task.apply(args=(order.id,))
        self.assertTrue(result.successful())
        mock_send.assert_called_once()

    @patch('orders.tasks.send_order_placed_email', return_value=False)
    def test_inline_fallback_runs_once(self, mock_send):
        from django.db import transaction
        from .tasks import enqueue_after_commit

        order = Order.objects.create(email='a@example.com', total_amount=Decimal('10.00'))
        with patch.object(send_order_placed_email_task, 'delay', side_effect=ConnectionError('no broker')):
            with self.captureOnCommitCallbacks(execute=True):
                with transaction.atomic():
                    enqueue_after_commit(send_order_placed_email_task, order.id)
        mock_send.assert_called_once()


class InvoiceWebsiteTests(TestCase):
    def test_display_website(self):
        cases = {
            'https://gurudebenterprise.com': 'www.gurudebenterprise.com',
            'https://www.gurudebenterprise.com': 'www.gurudebenterprise.com',
            'https://shop.example.com/': 'www.shop.example.com',
            'http://localhost:5173': 'localhost:5173',
            'http://127.0.0.1:8000': '127.0.0.1:8000',
            'http://10.0.0.5': '10.0.0.5',
            '': '',
        }
        for url, expected in cases.items():
            self.assertEqual(_display_website(url), expected, url)
