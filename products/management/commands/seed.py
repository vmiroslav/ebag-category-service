from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from products.models import Category, Product

# (category path, title, SKU, price)
PRODUCTS = [
    (("Electronics",), "USB-C Cable 1m", "EL-CBL-USBC-1M", "9.99"),
    (("Electronics", "Phones"), "Basic Phone", "EL-PH-BASIC", "39.90"),
    (
        ("Electronics", "Phones", "Smartphones"),
        "Smartphone X 128GB",
        "EL-SP-X-128",
        "799.00",
    ),
    (
        ("Electronics", "Phones", "Smartphones"),
        "Smartphone X 256GB",
        "EL-SP-X-256",
        "899.00",
    ),
    (("Electronics", "Laptops"), "Ultrabook 14", "EL-LT-UB14", "1299.00"),
    (("Food",), "Olive Oil 1L", "FD-OIL-OLV-1L", "14.50"),
    (("Food", "Dairy"), "Greek Yogurt 400g", "FD-DR-YOG-400", "3.20"),
    (("Food", "Dairy"), "Cheddar 200g", "FD-DR-CHD-200", "5.90"),
]


class Command(BaseCommand):
    help = "Create demo categories and products. Safe to run more than once."

    @transaction.atomic
    def handle(self, *args, **options):
        created = 0
        for path, title, sku, price in PRODUCTS:
            category = None
            for name in path:
                category, _ = Category.objects.get_or_create(name=name, parent=category)
            _, was_created = Product.objects.get_or_create(
                sku=sku,
                defaults={
                    "title": title,
                    "description": f"Demo product: {title}.",
                    "price": Decimal(price),
                    "category": category,
                },
            )
            created += was_created
        self.stdout.write(self.style.SUCCESS(f"Created {created} products."))
