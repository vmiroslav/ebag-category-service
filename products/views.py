from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import extend_schema
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser

from .filters import ProductFilter
from .models import Category, Product
from .serializers import CategorySerializer, ProductSerializer


class CategoryViewSet(viewsets.ModelViewSet):
    """CRUD for categories. A category that still has subcategories or
    products cannot be deleted (409 Conflict)."""

    queryset = Category.objects.all()
    serializer_class = CategorySerializer


class ProductViewSet(viewsets.ModelViewSet):
    """CRUD for products. Images are uploaded as multipart/form-data."""

    queryset = Product.objects.select_related("category")
    serializer_class = ProductSerializer
    parser_classes = [JSONParser, MultiPartParser, FormParser]
    # Used only by `search`: the view has no filter backends outside that action.
    filterset_class = ProductFilter

    # many=True marks the response as a list, so the schema shows the filter
    # parameters and the pagination envelope.
    @extend_schema(responses=ProductSerializer(many=True))
    @action(
        detail=False,
        methods=["get"],
        filter_backends=[DjangoFilterBackend],
    )
    def search(self, request):
        """Search and filter products. All parameters are optional and combine
        with AND; invalid values return 400 instead of being ignored."""
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        serializer = self.get_serializer(page, many=True)
        return self.get_paginated_response(serializer.data)
