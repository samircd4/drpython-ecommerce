from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from notifications.services import notify, notify_staff
from .models import Review, Question


@receiver(pre_save, sender=Review, dispatch_uid='review_remember_previous_status')
def remember_previous_review_status(sender, instance, **kwargs):
    instance._previous_status = (
        Review.objects.filter(pk=instance.pk).values_list('status', flat=True).first()
        if instance.pk else None
    )


@receiver(post_save, sender=Review, dispatch_uid='review_created_notify_staff')
def review_created(sender, instance, created, **kwargs):
    if created:
        if instance.status != Review.PENDING:
            return
        notify_staff(
            'reviews.view_review',
            type='review',
            title=f'New {instance.rating}★ review awaiting approval',
            message=f'{instance.customer.name or "A customer"} reviewed {instance.product.name}.',
            link='/reviews?status=pending',
            data={'review_id': instance.id, 'product_id': instance.product_id, 'rating': instance.rating},
        )
        return

    previous = getattr(instance, '_previous_status', None)

    # Customer edited a published or hidden review: it is back in the queue, tell staff
    if instance.status == Review.PENDING and previous in (Review.PUBLISHED, Review.HIDDEN):
        notify_staff(
            'reviews.view_review',
            type='review',
            title='Edited review awaiting approval',
            message=f'{instance.customer.name or "A customer"} edited their review of {instance.product.name}.',
            link='/reviews?status=pending',
            data={'review_id': instance.id, 'product_id': instance.product_id, 'rating': instance.rating},
        )
        return

    # Just published: tell the customer their review is live
    if (instance.status == Review.PUBLISHED
            and getattr(instance, '_previous_status', None) != Review.PUBLISHED
            and instance.customer.user_id):
        notify(
            instance.customer.user_id,
            type='review',
            title='Your review is live',
            message=f'Thanks! Your review of {instance.product.name} is now published.',
            link=f'/product/{instance.product.slug}',
            data={'review_id': instance.id, 'product_id': instance.product_id},
        )


@receiver(pre_save, sender=Question, dispatch_uid='question_remember_previous_answer')
def remember_previous_answer(sender, instance, **kwargs):
    instance._previous_answer = (
        Question.objects.filter(pk=instance.pk).values_list('answer', flat=True).first()
        if instance.pk else None
    )


@receiver(post_save, sender=Question, dispatch_uid='question_saved_notify')
def question_saved(sender, instance, created, **kwargs):
    if created:
        # Same permission that gates the admin Product Q&A page
        notify_staff(
            'accounts.view_customer',
            type='review',
            title='New product question',
            message=f'{instance.customer.name or "A customer"} asked about {instance.product.name}.',
            link='/product-qna',
            data={'question_id': instance.id, 'product_id': instance.product_id},
        )
        return

    # First answer: tell the customer who asked
    if instance.answer and not getattr(instance, '_previous_answer', None) and instance.customer.user_id:
        notify(
            instance.customer.user_id,
            type='review',
            title='Your question was answered',
            message=f'We answered your question about {instance.product.name}.',
            link=f'/product/{instance.product.slug}',
            data={'question_id': instance.id, 'product_id': instance.product_id},
        )
