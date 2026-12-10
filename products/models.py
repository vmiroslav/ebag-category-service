import uuid
from decimal import Decimal
from pathlib import Path

from django.contrib.postgres.indexes import GinIndex, OpClass
from django.core.exceptions import ValidationError
from django.core.validators import (
    FileExtensionValidator,
    MinValueValidator,
    RegexValidator,
)
from django.db import connection, models
from django.db.models import F, Q
from django.db.models.functions import Upper
from django.utils.translation import gettext_lazy as _

sku_validator = RegexValidator(
    regex=r"^[A-Z0-9_-]+$",
    message=_(
        "SKU may contain only uppercase Latin letters, numbers, hyphens, and underscores."
    ),
)


def product_image_path(instance: Product, filename: str) -> str:
    ext = Path(filename).suffix.lower()
    return f"products/{uuid.uuid4().hex}{ext}"


class Category(models.Model):
    name = models.CharField(_("name"), max_length=100)
    parent = models.ForeignKey(
        "self",
        verbose_name=_("parent"),
        related_name="children",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        verbose_name = _("category")
        verbose_name_plural = _("categories")
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["parent", "name"],
                name="uniq_category_name_per_parent",
                nulls_distinct=False,
            ),
            models.CheckConstraint(
                condition=~Q(parent=F("id")),
                name="category_not_own_parent",
            ),
        ]

    def __str__(self) -> str:
        return self.name

    def clean(self) -> None:
        if self.creates_cycle(self.parent_id):
            raise ValidationError({"parent": _("Category cannot be its own ancestor.")})

    def creates_cycle(self, parent_id: int | None) -> bool:
        """True if moving this category under ``parent_id`` would create a cycle.

        A new category has no descendants, so it can never create one. The
        descendant ids include the category itself, so parent == self counts too.
        """
        if self.pk is None or parent_id is None:
            return False
        return parent_id in self.descendant_ids(self.pk)

    @classmethod
    def descendant_ids(cls, category_id: int) -> list[int]:
        """Return the ids of the category and all of its descendants."""
        table = cls._meta.db_table
        sql = f"""
            WITH RECURSIVE tree AS (
                SELECT id FROM {table} WHERE id = %s
                UNION
                SELECT c.id FROM {table} c JOIN tree t ON c.parent_id = t.id
            )
            SELECT id FROM tree
        """
        with connection.cursor() as cursor:
            cursor.execute(sql, [category_id])
            return [row[0] for row in cursor.fetchall()]


class Product(models.Model):
    category = models.ForeignKey(
        Category,
        verbose_name=_("category"),
        related_name="products",
        on_delete=models.PROTECT,
    )
    title = models.CharField(_("title"), max_length=255)
    description = models.TextField(_("description"))
    image = models.ImageField(
        _("image"),
        upload_to=product_image_path,
        blank=True,
        validators=[FileExtensionValidator(["jpg", "jpeg", "png", "webp"])],
    )
    sku = models.CharField(
        _("SKU"),
        max_length=64,
        unique=True,
        validators=[sku_validator],
    )
    price = models.DecimalField(
        _("price"),
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal(0))],
    )
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        verbose_name = _("product")
        verbose_name_plural = _("products")
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(price__gte=0),
                name="product_price_non_negative",
            ),
        ]
        indexes = [
            # Trigram indexes serve the case-insensitive substring search on
            # title and SKU (icontains compiles to UPPER(col) LIKE UPPER(%s)).
            GinIndex(
                OpClass(Upper("title"), name="gin_trgm_ops"),
                name="product_title_trgm_idx",
            ),
            GinIndex(
                OpClass(Upper("sku"), name="gin_trgm_ops"),
                name="product_sku_trgm_idx",
            ),
        ]

    def __str__(self) -> str:
        return self.title

    def save(self, *args, **kwargs) -> None:
        if self.sku:
            self.sku = self.sku.strip().upper()
        super().save(*args, **kwargs)
