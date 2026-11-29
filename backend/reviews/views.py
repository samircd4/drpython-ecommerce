from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404
from rest_framework import viewsets, filters
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAdminUser, IsAuthenticated
from rest_framework.response import Response
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import extend_schema, extend_schema_view
from orders.models import Order
from .models import Review, Question
from .serializers import (
    ReviewSerializer, QuestionSerializer, ReviewModerateSerializer, ReviewableItemSerializer,
)
from .services import reviewable_items
from api.permissions import IsReviewOwnerOrReadOnly


# (Permission class moved to api/permissions.py for centralization)


@extend_schema_view(
    list=extend_schema(tags=['Product Q&A']),
    create=extend_schema(tags=['Product Q&A']),
    retrieve=extend_schema(tags=['Product Q&A']),
    update=extend_schema(tags=['Product Q&A']),
    partial_update=extend_schema(tags=['Product Q&A']),
    destroy=extend_schema(tags=['Product Q&A']),
)
class QuestionViewSet(viewsets.ModelViewSet):
    queryset = Question.objects.all().order_by('-created_at')
    serializer_class = QuestionSerializer
    permission_classes = [IsReviewOwnerOrReadOnly]  # Reuse same logic for now

    filter_backends = [DjangoFilterBackend,
                       filters.OrderingFilter, filters.SearchFilter]
    filterset_fields = ['product']
    search_fields = ['question', 'answer']
    ordering_fields = ['created_at']

    def perform_create(self, serializer):
        serializer.save(customer=self.request.user.customer)

@extend_schema(tags=['Reviews'])
class ReviewViewSet(viewsets.ModelViewSet):
    queryset = Review.objects.all().order_by('-created_at')
    serializer_class = ReviewSerializer
    permission_classes = [IsReviewOwnerOrReadOnly]

    filter_backends = [DjangoFilterBackend,
                       filters.OrderingFilter, filters.SearchFilter]
    filterset_fields = ['product', 'rating', 'status']
    search_fields = ['comment', 'product__name', 'customer__name']
    ordering_fields = ['created_at', 'rating', 'status']

    def get_queryset(self):
        """
        Staff with view permission see every review. Everyone else sees published
        reviews, plus their own in any status. `?mine=true` limits to the user's own.
        """
        qs = (
            Review.objects.select_related('customer', 'product')
            .prefetch_related('images')
            .order_by('-created_at')
        )
        user = self.request.user
        customer = getattr(user, 'customer', None) if user.is_authenticated else None

        if self.request.query_params.get('mine') in ('true', '1'):
            return qs.filter(customer=customer) if customer else qs.none()

        if user.is_staff and user.has_perm('reviews.view_review'):
            return qs

        visible = Q(status=Review.PUBLISHED)
        if customer:
            visible |= Q(customer=customer)
        return qs.filter(visible)

    def perform_create(self, serializer):
        serializer.save(customer=self.request.user.customer)

    @extend_schema(
        request=ReviewModerateSerializer,
        responses=ReviewSerializer,
        description='Publish or hide a review. Staff only, requires reviews.change_review.',
    )
    @action(detail=True, methods=['post'], permission_classes=[IsAdminUser])
    def moderate(self, request, pk=None):
        if not request.user.has_perm('reviews.change_review'):
            raise PermissionDenied('You do not have permission to moderate reviews.')
        review = self.get_object()
        serializer = ReviewModerateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        review.status = serializer.validated_data['status']
        review.save(update_fields=['status', 'updated_at'])
        return Response(ReviewSerializer(review, context={'request': request}).data)

    @extend_schema(
        responses=ReviewableItemSerializer(many=True),
        description="Products of the customer's own delivered order and whether each is reviewed. "
                    "Empty if the order is not delivered.",
    )
    @action(detail=False, methods=['get'], url_path=r'reviewable/(?P<order_id>\d+)',
            permission_classes=[IsAuthenticated])
    def reviewable(self, request, order_id=None):
        customer = getattr(request.user, 'customer', None)
        if customer is None:
            # Without this, customer=None would match guest orders (customer IS NULL)
            raise Http404
        order = get_object_or_404(
            Order.objects.select_related('order_status'), pk=order_id, customer=customer)
        rows = [{'item': item, 'review': review} for item, review in reviewable_items(customer, order)]
        return Response(ReviewableItemSerializer(rows, many=True, context={'request': request}).data)
