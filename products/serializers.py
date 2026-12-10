from django.utils.translation import gettext_lazy as _
from rest_framework import serializers
from rest_framework.validators import UniqueValidator

from .models import Category, Product, sku_validator


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["id", "name", "parent", "created_at", "updated_at"]
        # DRF's generated UniqueTogetherValidator skips rows whose parent is NULL,
        # so root categories would slip through it. validate() checks instead.
        validators = []

    def validate(self, attrs):
        name = attrs.get("name", getattr(self.instance, "name", None))
        parent = attrs.get("parent", getattr(self.instance, "parent", None))

        if self.instance is not None and self.instance.creates_cycle(
            parent.pk if parent else None
        ):
            raise serializers.ValidationError(
                {"parent": _("Category cannot be its own ancestor.")}
            )

        siblings = Category.objects.filter(parent=parent, name=name)
        if self.instance is not None:
            siblings = siblings.exclude(pk=self.instance.pk)
        if siblings.exists():
            raise serializers.ValidationError(
                {
                    "name": _(
                        "A category with this name already exists under this parent."
                    )
                }
            )
        return attrs


class SKUField(serializers.CharField):
    """Strips and uppercases the SKU before the model's validators run."""

    def to_internal_value(self, data):
        return super().to_internal_value(data).strip().upper()


class ProductSerializer(serializers.ModelSerializer):
    sku = SKUField(
        max_length=64,
        validators=[
            sku_validator,
            UniqueValidator(
                queryset=Product.objects.all(),
                message=_("A product with this SKU already exists."),
            ),
        ],
    )
    category_name = serializers.CharField(source="category.name", read_only=True)

    class Meta:
        model = Product
        fields = [
            "id",
            "title",
            "description",
            "image",
            "sku",
            "price",
            "category",
            "category_name",
            "created_at",
            "updated_at",
        ]
