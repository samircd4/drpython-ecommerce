from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth.models import Permission, User
from django.test import override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from orders.models import Order, OrderItem, OrderStatus
from orders.tasks import send_review_requests_task
from products.models import Brand, Category, Product
from web.models import Notification

from .models import Review

IN_MEMORY_CHANNELS = {'default': {'BACKEND': 'channels.layers.InMemoryChannelLayer'}}


@override_settings(CHANNEL_LAYERS=IN_MEMORY_CHANNELS)
class ReviewFlowTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='buyer', password='pw', email='buyer@example.com')
        self.customer = self.user.customer
        self.customer.name = 'Buyer'
        self.customer.save()

        self.other = User.objects.create_user(username='other', password='pw', email='other@example.com')

        self.staff = User.objects.create_user(username='staff', password='pw', is_staff=True)
        self.staff.user_permissions.add(
            Permission.objects.get(codename='view_review'),
            Permission.objects.get(codename='change_review'),
        )

        category = Category.objects.create(name='Electronics', slug='electronics')
        brand = Brand.objects.create(name='Sony', slug='sony')
        self.product = Product.objects.create(
            name='Headphones', slug='headphones', price=Decimal('100.00'), category=category, brand=brand)

    def _order(self, code=OrderStatus.DELIVERED, customer=None, product=None):
        order = Order.objects.create(
            customer=customer or self.customer,
            order_status=OrderStatus.get_by_code(code),
            total_amount=Decimal('100.00'),
        )
        OrderItem.objects.create(order=order, product=product or self.product,
                                 quantity=1, price=Decimal('100.00'))
        return order

    def _post_review(self, user=None, rating=5):
        self.client.force_authenticate(user or self.user)
        return self.client.post('/reviews/', {'product': self.product.id, 'rating': rating, 'comment': 'Great'})

    def _results(self, response):
        return response.data['results'] if 'results' in response.data else response.data

    # Eligibility

    def test_anonymous_cannot_post(self):
        response = self.client.post('/reviews/', {'product': self.product.id, 'rating': 5})
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_cannot_review_without_purchase(self):
        response = self._post_review()
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cannot_review_undelivered_order(self):
        self._order(code=OrderStatus.SHIPPED)
        response = self._post_review()
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_delivered_buyer_review_is_pending_and_verified(self):
        self._order()
        response = self._post_review()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(response.data['status'], Review.PENDING)
        self.assertTrue(response.data['is_verified'])

    def test_duplicate_review_rejected(self):
        self._order()
        self._post_review()
        response = self._post_review()
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    # Visibility and moderation

    def test_pending_review_visibility(self):
        self._order()
        self._post_review()

        self.client.force_authenticate(None)
        self.assertEqual(len(self._results(self.client.get(f'/reviews/?product={self.product.id}'))), 0)

        self.client.force_authenticate(self.other)
        self.assertEqual(len(self._results(self.client.get('/reviews/'))), 0)

        self.client.force_authenticate(self.user)
        self.assertEqual(len(self._results(self.client.get('/reviews/?mine=true'))), 1)

        self.client.force_authenticate(self.staff)
        self.assertEqual(len(self._results(self.client.get('/reviews/?status=pending'))), 1)

    def test_moderate_publishes_and_updates_rating(self):
        self._order()
        review_id = self._post_review(rating=4).data['id']
        self.product.refresh_from_db()
        self.assertEqual(self.product.reviews_count, 0)

        self.client.force_authenticate(self.staff)
        response = self.client.post(f'/reviews/{review_id}/moderate/', {'status': 'published'})
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

        self.product.refresh_from_db()
        self.assertEqual(self.product.reviews_count, 1)
        self.assertEqual(self.product.rating, 4)
        self.assertTrue(Notification.objects.filter(user=self.user, title='Your review is live').exists())

        self.client.force_authenticate(None)
        self.assertEqual(len(self._results(self.client.get(f'/reviews/?product={self.product.id}'))), 1)

    def test_customer_cannot_moderate(self):
        self._order()
        review_id = self._post_review().data['id']
        response = self.client.post(f'/reviews/{review_id}/moderate/', {'status': 'published'})
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_customer_edit_returns_to_pending(self):
        self._order()
        review = Review.objects.get(pk=self._post_review().data['id'])
        review.status = Review.PUBLISHED
        review.save()

        response = self.client.patch(f'/reviews/{review.id}/', {'comment': 'Changed my mind'})
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data['status'], Review.PENDING)

    def test_reviewable_items(self):
        order = self._order()
        self.client.force_authenticate(self.user)
        data = self.client.get(f'/reviews/reviewable/{order.id}/').data
        self.assertEqual(len(data), 1)
        self.assertFalse(data[0]['already_reviewed'])

        self._post_review()
        data = self.client.get(f'/reviews/reviewable/{order.id}/').data
        self.assertTrue(data[0]['already_reviewed'])
        self.assertEqual(data[0]['review_status'], Review.PENDING)

        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(f'/reviews/reviewable/{order.id}/').status_code,
                         status.HTTP_404_NOT_FOUND)

    def test_customer_edit_notifies_staff(self):
        self._order()
        review = Review.objects.get(pk=self._post_review().data['id'])
        review.status = Review.PUBLISHED
        review.save()

        self.client.patch(f'/reviews/{review.id}/', {'comment': 'Updated'})
        self.assertTrue(Notification.objects.filter(
            user=self.staff, title='Edited review awaiting approval').exists())

    def test_reviewable_without_customer_profile_is_404(self):
        guest_order = Order.objects.create(order_status=OrderStatus.get_by_code(OrderStatus.DELIVERED))
        self.staff.customer.delete()
        self.client.force_authenticate(User.objects.get(pk=self.staff.pk))
        response = self.client.get(f'/reviews/reviewable/{guest_order.id}/')
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    # Review request after delivery

    @override_settings(REVIEW_REQUEST_DELAY_DAYS=3)
    @patch('utils.emails.send_feedback_request_email', return_value=True)
    def test_review_request_skips_old_history(self, mock_email):
        old = self._order()
        Order.objects.filter(pk=old.pk).update(updated_at=timezone.now() - timedelta(days=90))
        self.assertEqual(send_review_requests_task(), 0)
        mock_email.assert_not_called()

    @override_settings(REVIEW_REQUEST_DELAY_DAYS=3)
    @patch('utils.emails.send_feedback_request_email', return_value=True)
    def test_review_request_task(self, mock_email):
        due = self._order()
        recent = self._order()
        guest = Order.objects.create(order_status=OrderStatus.get_by_code(OrderStatus.DELIVERED),
                                     email='guest@example.com')
        OrderItem.objects.create(order=guest, product=self.product, quantity=1, price=Decimal('100.00'))

        old = timezone.now() - timedelta(days=4)
        Order.objects.filter(pk__in=[due.pk, guest.pk]).update(updated_at=old)

        self.assertEqual(send_review_requests_task(), 1)
        mock_email.assert_called_once()
        self.assertEqual(mock_email.call_args[0][0].pk, due.pk)

        due.refresh_from_db()
        recent.refresh_from_db()
        self.assertIsNotNone(due.review_requested_at)
        self.assertIsNone(recent.review_requested_at)
        self.assertTrue(Notification.objects.filter(user=self.user, link=f'/reviews/{due.id}').exists())

        # Never asks twice
        self.assertEqual(send_review_requests_task(), 0)
