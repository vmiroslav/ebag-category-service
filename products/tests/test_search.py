from decimal import Decimal

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from products.filters import ProductFilter
from products.models import Product

from .factories import CategoryFactory, ProductFactory

pytestmark = pytest.mark.django_db

SEARCH_URL = reverse("product-search")


@pytest.fixture
def client():
    return APIClient()


def search(client, **params):
    response = client.get(SEARCH_URL, params)
    assert response.status_code == 200, response.data
    return response.data


def skus(data):
    return {item["sku"] for item in data["results"]}


def filtered(**params):
    filterset = ProductFilter(params, queryset=Product.objects.all())
    assert filterset.is_valid(), filterset.errors
    return set(filterset.qs.values_list("sku", flat=True))


@pytest.fixture
def catalog():
    """Electronics > Phones > Smartphones, plus an unrelated Books tree."""
    electronics = CategoryFactory(name="Electronics")
    phones = CategoryFactory(name="Phones", parent=electronics)
    smartphones = CategoryFactory(name="Smartphones", parent=phones)
    books = CategoryFactory(name="Books")

    ProductFactory(
        title="USB Cable", sku="CBL-USB-1", price=Decimal("5.00"), category=electronics
    )
    ProductFactory(
        title="Desk Phone", sku="PH-DESK-1", price=Decimal("49.99"), category=phones
    )
    ProductFactory(
        title="Galaxy Phone",
        sku="SM-GAL-1",
        price=Decimal("899.00"),
        category=smartphones,
    )
    ProductFactory(
        title="Phone Book", sku="BK-PHONE-1", price=Decimal("15.00"), category=books
    )

    return {
        "electronics": electronics,
        "phones": phones,
        "smartphones": smartphones,
        "books": books,
    }


class TestTextSearch:
    def test_no_parameters_returns_all_products(self, catalog):
        assert filtered() == {"CBL-USB-1", "PH-DESK-1", "SM-GAL-1", "BK-PHONE-1"}

    def test_q_matches_title_case_insensitively(self, catalog):
        assert filtered(q="phone") == {"PH-DESK-1", "SM-GAL-1", "BK-PHONE-1"}

    def test_q_matches_part_of_sku(self, catalog):
        assert filtered(q="gal-") == {"SM-GAL-1"}

    def test_q_ignores_surrounding_whitespace(self, catalog):
        assert filtered(q="  cable ") == {"CBL-USB-1"}

    def test_blank_q_does_not_filter(self, catalog):
        assert len(filtered(q="   ")) == 4

    def test_q_without_match_returns_nothing(self, catalog):
        assert filtered(q="laptop") == set()

    def test_sku_is_exact_and_case_insensitive(self, catalog):
        assert filtered(sku="sm-gal-1") == {"SM-GAL-1"}

    def test_sku_does_not_match_partially(self, catalog):
        assert filtered(sku="SM-GAL") == set()


class TestPriceRange:
    def test_bounds_are_inclusive(self, catalog):
        assert filtered(min_price="15.00", max_price="49.99") == {
            "BK-PHONE-1",
            "PH-DESK-1",
        }

    def test_min_price_only(self, catalog):
        assert filtered(min_price="50") == {"SM-GAL-1"}

    def test_max_price_only(self, catalog):
        assert filtered(max_price="10") == {"CBL-USB-1"}

    def test_min_greater_than_max_is_rejected(self, client, catalog):
        response = client.get(SEARCH_URL, {"min_price": "100", "max_price": "10"})
        assert response.status_code == 400
        assert "max_price" in response.data

    @pytest.mark.parametrize("params", [{"min_price": "-1"}, {"max_price": "abc"}])
    def test_invalid_price_is_rejected(self, client, catalog, params):
        assert client.get(SEARCH_URL, params).status_code == 400


class TestCategory:
    def test_includes_products_from_all_subcategories(self, catalog):
        assert filtered(category=catalog["electronics"].pk) == {
            "CBL-USB-1",
            "PH-DESK-1",
            "SM-GAL-1",
        }

    def test_middle_of_the_tree_includes_only_its_subtree(self, catalog):
        assert filtered(category=catalog["phones"].pk) == {"PH-DESK-1", "SM-GAL-1"}

    def test_include_subcategories_false_matches_only_that_category(self, catalog):
        result = filtered(
            category=catalog["electronics"].pk, include_subcategories="false"
        )
        assert result == {"CBL-USB-1"}

    def test_unknown_category_is_rejected(self, client, catalog):
        assert client.get(SEARCH_URL, {"category": 999_999}).status_code == 400


class TestCombinedFiltersAndOrdering:
    def test_filters_combine_with_and(self, catalog):
        result = filtered(
            q="phone", category=catalog["electronics"].pk, max_price="100"
        )
        assert result == {"PH-DESK-1"}

    @pytest.mark.parametrize(
        ("ordering", "expected"),
        [
            ("price", ["CBL-USB-1", "BK-PHONE-1", "PH-DESK-1", "SM-GAL-1"]),
            ("-price", ["SM-GAL-1", "PH-DESK-1", "BK-PHONE-1", "CBL-USB-1"]),
            ("title", ["PH-DESK-1", "SM-GAL-1", "BK-PHONE-1", "CBL-USB-1"]),
        ],
    )
    def test_ordering(self, client, catalog, ordering, expected):
        data = search(client, ordering=ordering)
        assert [item["sku"] for item in data["results"]] == expected

    def test_unknown_ordering_field_is_rejected(self, client, catalog):
        assert client.get(SEARCH_URL, {"ordering": "description"}).status_code == 400


class TestSearchEndpoint:
    def test_response_is_paginated(self, client, catalog):
        data = search(client, page_size=2)
        assert data["count"] == 4
        assert len(data["results"]) == 2
        assert data["next"] is not None

    def test_page_size_is_capped(self, client):
        ProductFactory.create_batch(105)
        assert len(search(client, page_size=1000)["results"]) == 100

    def test_result_contains_product_fields(self, client, catalog):
        data = search(client, sku="SM-GAL-1")
        (item,) = data["results"]
        assert item["title"] == "Galaxy Phone"
        assert item["price"] == "899.00"
        assert item["category"] == catalog["smartphones"].pk
        assert item["category_name"] == "Smartphones"

    def test_endpoint_applies_filters(self, client, catalog):
        assert skus(search(client, q="phone", max_price="20")) == {"BK-PHONE-1"}

    def test_query_count_does_not_grow_with_results(
        self, client, catalog, django_assert_max_num_queries
    ):
        ProductFactory.create_batch(10)
        # count + page, with the category joined in rather than fetched per product.
        with django_assert_max_num_queries(2):
            client.get(SEARCH_URL)
