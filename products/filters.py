from django import forms
from django.db.models import Q
from django.utils.translation import gettext_lazy as _
from django_filters import rest_framework as filters

from .models import Category, Product


class ProductSearchForm(forms.Form):
    """Checks rules that involve more than one query parameter."""

    def clean(self):
        cleaned = super().clean()
        min_price = cleaned.get("min_price")
        max_price = cleaned.get("max_price")
        if min_price is not None and max_price is not None and min_price > max_price:
            raise forms.ValidationError(
                {
                    "max_price": _(
                        "max_price must be greater than or equal to min_price."
                    )
                }
            )
        return cleaned


class ProductFilter(filters.FilterSet):
    q = filters.CharFilter(
        method="filter_q",
        max_length=255,
        help_text=_("Case-insensitive text matched anywhere in the title or SKU."),
    )
    sku = filters.CharFilter(
        method="filter_sku",
        max_length=64,
        help_text=_("Exact SKU, case-insensitive."),
    )
    min_price = filters.NumberFilter(
        field_name="price",
        lookup_expr="gte",
        min_value=0,
        help_text=_("Lowest price, inclusive."),
    )
    max_price = filters.NumberFilter(
        field_name="price",
        lookup_expr="lte",
        min_value=0,
        help_text=_("Highest price, inclusive."),
    )
    category = filters.ModelChoiceFilter(
        queryset=Category.objects.all(),
        method="filter_category",
        help_text=_("Category id. Products in its subcategories are included too."),
    )
    include_subcategories = filters.BooleanFilter(
        method="filter_noop",
        help_text=_(
            "Set to false to match only products directly in `category`. Default: true."
        ),
    )
    ordering = filters.OrderingFilter(
        fields=(
            ("price", "price"),
            ("title", "title"),
            ("created_at", "created_at"),
        ),
        help_text=_(
            "Sort by price, title or created_at; prefix with - for descending."
        ),
    )

    class Meta:
        model = Product
        fields = []
        form = ProductSearchForm

    def filter_q(self, queryset, name, value):
        value = value.strip()
        if not value:
            return queryset
        return queryset.filter(Q(title__icontains=value) | Q(sku__icontains=value))

    def filter_sku(self, queryset, name, value):
        # SKUs are stored uppercase, so an exact match stays index-friendly.
        return queryset.filter(sku=value.strip().upper())

    def filter_category(self, queryset, name, value):
        if self.form.cleaned_data.get("include_subcategories") is False:
            return queryset.filter(category=value)
        return queryset.filter(category_id__in=Category.descendant_ids(value.pk))

    def filter_noop(self, queryset, name, value):
        # include_subcategories only changes how `category` is applied.
        return queryset
