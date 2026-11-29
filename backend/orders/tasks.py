import logging

from celery import shared_task
from django.db import transaction

from utils.emails import send_order_placed_email, send_order_status_update_email

logger = logging.getLogger(__name__)


def _load_order(order_id):
    from .models import Order
    return (
        Order.objects.select_related('order_status', 'customer__user')
        .prefetch_related('items')
        .filter(pk=order_id)
        .first()
    )


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def send_order_placed_email_task(self, order_id):
    order = _load_order(order_id)
    if order and not send_order_placed_email(order):
        raise self.retry()


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def send_order_status_email_task(self, order_id):
    order = _load_order(order_id)
    if order and not send_order_status_update_email(order):
        raise self.retry()


@shared_task
def send_review_requests_task():
    """
    Ask customers to review their order REVIEW_REQUEST_DELAY_DAYS after delivery.

    Runs on Celery beat. Each order is asked once (review_requested_at), only when it
    belongs to a registered customer (guests cannot review) and still has unreviewed items.
    """
    from datetime import timedelta

    from django.conf import settings
    from django.utils import timezone

    from notifications.services import notify
    from reviews.services import order_has_unreviewed_items
    from utils.emails import send_feedback_request_email
    from .models import Order, OrderStatus

    cutoff = timezone.now() - timedelta(days=settings.REVIEW_REQUEST_DELAY_DAYS)
    orders = (
        Order.objects.select_related('order_status', 'customer__user')
        .prefetch_related('items__product')
        .filter(
            order_status__status_code=OrderStatus.DELIVERED,
            review_requested_at__isnull=True,
            customer__user__isnull=False,
            updated_at__lte=cutoff,
        )
    )

    sent = 0
    for order in orders.iterator(chunk_size=100):
        if order_has_unreviewed_items(order):
            if not send_feedback_request_email(order):
                logger.warning('Review request email failed', extra={'order_id': order.id})
            notify(
                order.customer.user_id,
                type='review',
                title='How was your order?',
                message=f'Your order #{order.id} was delivered. Tell others what you think of it.',
                link=f'/reviews/{order.id}',
                data={'order_id': order.id},
            )
            sent += 1
        # update() skips auto_now, so updated_at keeps meaning "last status change"
        Order.objects.filter(pk=order.pk).update(review_requested_at=timezone.now())
    return sent


def enqueue_after_commit(task, *args):
    """Queue a Celery task once the current transaction commits.

    If the broker is unreachable (e.g. running without Redis locally), run it inline
    so the email is still sent.
    """
    def _send():
        try:
            task.delay(*args)
        except Exception:
            logger.warning('Celery unavailable, running %s inline', task.name, exc_info=True)
            try:
                task.apply(args=args)
            except Exception:
                logger.exception('Inline task %s failed', task.name)

    transaction.on_commit(_send)
