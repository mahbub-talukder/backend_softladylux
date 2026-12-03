"""Catalogue models. SRS §6 catalog_*; CAT-01..CAT-22."""

from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.db.models.functions import Lower

from apps.core.models import MediaAsset, TimeStampedModel

SKU_VALIDATOR = RegexValidator(r"^[A-Z0-9-]+$", "SKU: capital letters, digits and dashes only.")

# CAT-24/CAT-25 (v1.7), §10: whole grams 1–30,000. 100 g is the default for new products and the
# value every product had when weight was introduced, so a weight is never blank.
WEIGHT_MSG = "Weight must be between 1 and 30,000 grams."
WEIGHT_VALIDATORS = [MinValueValidator(1, WEIGHT_MSG), MaxValueValidator(30000, WEIGHT_MSG)]
DEFAULT_WEIGHT_GRAMS = 100


class Category(TimeStampedModel):
    """CAT-01: seeded with the eight categories; Offers is a virtual view, not a row."""

    name = models.CharField(max_length=60, unique=True)
    slug = models.SlugField(unique=True)
    description = models.TextField(blank=True)
    tile_media = models.ForeignKey(MediaAsset, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    sort = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    seo_title = models.CharField(max_length=120, blank=True)
    seo_description = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["sort", "id"]
        verbose_name_plural = "categories"

    def __str__(self):
        return self.name


class SubCategory(TimeStampedModel):
    """CAT-17: belongs to exactly one category; name unique per category (case-insensitive)."""

    category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name="subcategories")
    name = models.CharField(max_length=40)
    slug = models.SlugField()
    sort = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["sort", "id"]
        verbose_name_plural = "sub-categories"
        constraints = [
            models.UniqueConstraint(fields=["category", "slug"], name="uniq_sub_slug_in_cat"),
            models.UniqueConstraint("category", Lower("name"), name="uniq_sub_name_in_cat"),
        ]

    def __str__(self):
        return f"{self.category.name} / {self.name}"


class Uom(models.TextChoices):
    PIECE = "pc", "Piece"
    SET = "set", "Set"
    PAIR = "pair", "Pair"
    PACK = "pack", "Pack"


class Product(TimeStampedModel):
    """CAT-02. `is_active` False = draft. Sub-category rules (CAT-19) live in services."""

    name = models.CharField(max_length=160)
    slug = models.SlugField(max_length=180, unique=True)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="products")
    subcategory = models.ForeignKey(SubCategory, null=True, blank=True, on_delete=models.PROTECT,
                                    related_name="products")
    short_desc = models.CharField(max_length=300, blank=True)
    description = models.TextField(blank=True)
    care_notes = models.TextField(blank=True)
    collection = models.CharField(max_length=80, blank=True)
    uom = models.CharField(max_length=4, choices=Uom.choices, default=Uom.PIECE)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    compare_at_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    sku_prefix = models.CharField(max_length=20, blank=True, validators=[SKU_VALIDATOR])
    is_active = models.BooleanField(default=False)
    is_new = models.BooleanField(default=False)
    is_signature = models.BooleanField(default=False)
    is_offer = models.BooleanField(default=False)
    is_bestseller = models.BooleanField(default=False)  # CAT-23 (v1.6): home "Best seller" tab
    tags = models.JSONField(default=list, blank=True)
    seo_title = models.CharField(max_length=120, blank=True)
    seo_description = models.CharField(max_length=300, blank=True)
    # CAT-24 (v1.7): parcel weight for the delivery slip and Steadfast booking (CRR-03).
    weight_grams = models.PositiveIntegerField(default=DEFAULT_WEIGHT_GRAMS,
                                               validators=WEIGHT_VALIDATORS)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return self.name

    @property
    def discount_pct(self) -> int:
        """CAT-05: round((compare − price) / compare × 100) when compare-at > price, else 0."""
        c = self.compare_at_price
        if c and c > self.price:
            return int(((c - self.price) / c * Decimal(100)).quantize(Decimal(1), "ROUND_HALF_UP"))
        return 0

    @property
    def on_offer(self) -> bool:
        """CAT-06."""
        return self.discount_pct > 0 or self.is_offer

    def has_orders(self) -> bool:
        """CAT-14: a product that appears on any order is only ever deactivated, never deleted."""
        from apps.shop.models import OrderItem

        return OrderItem.objects.filter(variant__product=self).exists()


class ProductImage(TimeStampedModel):
    """CAT-04: many per product, one primary, ordered, optionally tied to a colour."""

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="images")
    media = models.ForeignKey(MediaAsset, on_delete=models.PROTECT, related_name="+")
    color = models.CharField(max_length=40, blank=True)
    is_primary = models.BooleanField(default=False)
    sort = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["-is_primary", "sort", "id"]


class Variant(TimeStampedModel):
    """CAT-03: every product has at least one variant (default variant when no options)."""

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="variants")
    size_label = models.CharField(max_length=20, blank=True)
    color_name = models.CharField(max_length=40, blank=True)
    color_hex = models.CharField(max_length=7, blank=True)
    sku = models.CharField(max_length=40, unique=True, validators=[SKU_VALIDATOR])
    price_override = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    cost_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    on_hand = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    # CAT-25 (v1.7): optional per-variant weight; blank means "same as the product".
    weight_grams = models.PositiveIntegerField(null=True, blank=True, validators=WEIGHT_VALIDATORS)

    class Meta:
        ordering = ["id"]

    @property
    def price(self):
        return self.price_override if self.price_override is not None else self.product.price

    @property
    def weight(self) -> int:
        """CAT-25: effective weight in grams = variant override, else the product weight."""
        return self.weight_grams if self.weight_grams is not None else self.product.weight_grams

    def __str__(self):
        return self.sku


class SizeChart(TimeStampedModel):
    """CAT-08: admin-managed tables; the calculator reads its thresholds from `rows`."""

    TYPES = [("bra", "Bra"), ("apparel", "Apparel"), ("panty", "Panty")]
    name = models.CharField(max_length=60)
    type = models.CharField(max_length=10, choices=TYPES, unique=True)
    rows = models.JSONField(default=dict)


class ColourSwatch(TimeStampedModel):
    """CAT-33 (v1.12): the owner's colour library. The product form offers these as one-click
    colour chips, so the same name + swatch is not re-entered for every product."""

    name = models.CharField(max_length=40)
    hex = models.CharField(max_length=7)
    sort = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["sort", "id"]
        constraints = [models.UniqueConstraint(Lower("name"), name="uniq_swatch_name")]

    def __str__(self):
        return self.name


class ReviewStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"


class Review(TimeStampedModel):
    """REV-01..REV-03 (v1.12): anyone may review a product; a review is public only after the
    owner approves it (ADM-15). `ip` is kept for abuse handling only and never shown publicly."""

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="reviews")
    name = models.CharField(max_length=60)
    rating = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    comment = models.TextField(max_length=1000)
    status = models.CharField(max_length=10, choices=ReviewStatus.choices,
                              default=ReviewStatus.PENDING, db_index=True)
    customer = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL,
                                 related_name="+")
    ip = models.GenericIPAddressField(null=True, blank=True)
    moderated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["product", "status"])]

    def __str__(self):
        return f"{self.product_id} · {self.rating}★ · {self.name}"
