from rest_framework import serializers
from .models import Review, Question, ReviewImage
from .services import eligible_order_item


class QuestionSerializer(serializers.ModelSerializer):
    customer_name = serializers.CharField(
        source='customer.name', read_only=True)

    class Meta:
        model = Question
        fields = ['id', 'product', 'customer_name',
                  'question', 'answer', 'created_at']
        read_only_fields = ['customer']

    def create(self, validated_data):
        request = self.context.get('request')
        if request and request.user.is_authenticated:
            validated_data['customer'] = request.user.customer
        return super().create(validated_data)

class ReviewImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReviewImage
        fields = ['id', 'image', 'created_at']


class ReviewSerializer(serializers.ModelSerializer):
    customer_name = serializers.CharField(
        source='customer.name', read_only=True)
    customer_avatar = serializers.SerializerMethodField()
    product_name = serializers.CharField(
        source='product.name', read_only=True)
    product_slug = serializers.CharField(
        source='product.slug', read_only=True)
    images = ReviewImageSerializer(many=True, read_only=True)
    is_verified = serializers.BooleanField(read_only=True)

    class Meta:
        model = Review
        fields = ['id', 'product', 'product_name', 'product_slug', 'rating',
                  'comment', 'image', 'images', 'customer_name', 'customer_avatar',
                  'status', 'is_verified', 'created_at', 'updated_at']
        # Status changes only through the staff `moderate` action
        read_only_fields = ['customer', 'status']

    def get_customer_avatar(self, obj):
        request = self.context.get('request')
        url = None
        if hasattr(obj, 'customer') and obj.customer:
            if obj.customer.avatar:
                url = obj.customer.avatar.url
            elif getattr(obj.customer, 'social_avatar_url', None):
                url = obj.customer.social_avatar_url

        if url:
            if request and not url.startswith('http'):
                return request.build_absolute_uri(url)
            return url
        return None

    def validate(self, data):
        request = self.context.get('request')
        # Only check eligibility and duplicates when creating (not updating)
        if self.instance is None and request and request.user.is_authenticated:
            customer = getattr(request.user, 'customer', None)
            product = data.get('product')
            if customer and Review.objects.filter(product=product, customer=customer).exists():
                raise serializers.ValidationError(
                    "You have already reviewed this product.")
            order_item = eligible_order_item(customer, product)
            if order_item is None:
                raise serializers.ValidationError(
                    "You can review only products from your delivered orders.")
            data['order_item'] = order_item
        if self.instance is not None and 'product' in data and data['product'] != self.instance.product:
            raise serializers.ValidationError("The product of a review cannot be changed.")
        return data

    def create(self, validated_data):
        request = self.context.get('request')
        user = request.user
        validated_data['customer'] = user.customer
        validated_data['status'] = Review.PENDING

        # Pop standard image if provided (for backward compatibility or main image)
        image = validated_data.pop('image', None)

        review = Review.objects.create(image=image, **validated_data)
        
        # Handle multiple images
        images_data = request.FILES.getlist('uploaded_images')
        for image_data in images_data:
            ReviewImage.objects.create(review=review, image=image_data)

        return review

    def update(self, instance, validated_data):
        request = self.context.get('request')
        # A customer's edit goes back to moderation
        if request and not request.user.is_staff:
            validated_data['status'] = Review.PENDING
        return super().update(instance, validated_data)


class ReviewModerateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=[Review.PUBLISHED, Review.HIDDEN])


class ReviewableItemSerializer(serializers.Serializer):
    """One product of a delivered order, with the customer's review state."""
    product = serializers.IntegerField(source='item.product_id')
    name = serializers.CharField(source='item.product.name')
    slug = serializers.CharField(source='item.product.slug')
    image = serializers.SerializerMethodField()
    already_reviewed = serializers.SerializerMethodField()
    review_status = serializers.SerializerMethodField()

    def get_image(self, obj):
        image = obj['item'].product.image
        if not image:
            return None
        request = self.context.get('request')
        return request.build_absolute_uri(image.url) if request else image.url

    def get_already_reviewed(self, obj):
        return obj['review'] is not None

    def get_review_status(self, obj):
        return obj['review'].status if obj['review'] else None
