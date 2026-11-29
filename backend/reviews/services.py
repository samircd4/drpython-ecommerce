"""Who may review what: only customers whose order containing the product was delivered."""
from orders.models import OrderItem, OrderStatus

from .models import Review


def _delivered_items(customer):
    return OrderItem.objects.filter(
        order__customer=customer,
        order__order_status__status_code=OrderStatus.DELIVERED,
    )


def eligible_order_item(customer, product):
    """Latest delivered OrderItem of `product` bought by `customer`, or None."""
    if customer is None or product is None:
        return None
    return (
        _delivered_items(customer)
        .filter(product=product)
        .order_by('-order__created_at')
        .first()
    )


def reviewable_items(customer, order):
    """Items of a delivered `order`, each paired with the customer's existing review (or None)."""
    if customer is None or order.customer_id != customer.id or not order.order_status or \
            order.order_status.status_code != OrderStatus.DELIVERED:
        return []

    items = list(order.items.select_related('product', 'variant'))
    reviews = {
        r.product_id: r
        for r in Review.objects.filter(customer=customer, product_id__in=[i.product_id for i in items])
    }
    seen = set()
    result = []
    for item in items:
        # The same product may appear twice (different variants): one review per product
        if item.product_id in seen:
            continue
        seen.add(item.product_id)
        result.append((item, reviews.get(item.product_id)))
    return result


def order_has_unreviewed_items(order):
    if not order.customer_id:
        return False
    reviewed = Review.objects.filter(customer_id=order.customer_id).values_list('product_id', flat=True)
    return order.items.exclude(product_id__in=reviewed).exists()
