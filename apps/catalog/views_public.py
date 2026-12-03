"""Public catalogue endpoints. SRS §7: categories/, products/, products/{slug}/, search/suggest/,
size-charts/."""

from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.generics import ListAPIView
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from . import public
from .models import Category, Review, ReviewStatus, SizeChart


class PublicMixin:
    authentication_classes: list = []
    permission_classes = [AllowAny]


class CategoryListView(PublicMixin, APIView):
    """CAT-01/CAT-17/CAT-20: active categories with nested active sub-categories and counts."""

    def get(self, request):
        live = Q(products__is_active=True)
        cats = (Category.objects.filter(is_active=True).select_related("tile_media")
                .prefetch_related("subcategories")
                .annotate(n=Count("products", filter=live, distinct=True)))
        out = []
        for c in cats:
            subs = []
            for s in c.subcategories.all():
                if s.is_active:
                    subs.append({"name": s.name, "slug": s.slug,
                                 "count": s.products.filter(is_active=True).count()})
            out.append({
                "name": c.name, "slug": c.slug, "description": c.description,
                "count": c.n, "subcategories": subs, "seo_title": c.seo_title,
                "seo_description": c.seo_description,
                "tile": ({"url": c.tile_media.file.url, "alt_text": c.tile_media.alt_text}
                         if c.tile_media else None),
            })
        return Response(out)


class ProductListView(PublicMixin, ListAPIView):
    """CAT-09: filters, sort, pagination, plus facets for the left filter."""

    def get_queryset(self):
        order = public.SORTS.get(self.request.query_params.get("sort", "featured"),
                                 public.SORTS["featured"])
        return public.filtered(self.request).order_by(*order)

    def list(self, request, *args, **kwargs):
        page = self.paginate_queryset(self.get_queryset())
        resp = self.get_paginated_response([public.card(p) for p in page])
        resp.data["facets"] = public.facets(request)
        return resp


class ProductDetailView(PublicMixin, APIView):
    """CAT-11/CAT-22: detail with variants, images, breadcrumb and related products."""

    def get(self, request, slug):
        p = get_object_or_404(public.products_qs(), slug=slug)
        data = public.detail(p)
        data["related"] = [public.card(r) for r in _related(p)]
        return Response(data)


def _related(p, n=4):
    """CAT-11 "You may also love" (v1.12 fix): same sub-category first, then the same category, then the rest of
    the shop, so the section never disappears for a product that is alone in its category."""
    base = public.products_qs().exclude(pk=p.pk).order_by("-is_signature", "-is_bestseller", "-created_at")
    out, seen = [], {p.pk}
    tiers = [base.filter(category=p.category)]
    if p.subcategory_id:
        tiers.insert(0, base.filter(subcategory=p.subcategory))
    tiers.append(base)
    for qs in tiers:
        for r in qs.exclude(pk__in=seen)[: n - len(out)]:
            out.append(r)
            seen.add(r.pk)
        if len(out) >= n:
            break
    return out


class SuggestView(PublicMixin, APIView):
    """CAT-10: top 6 matches with image and price while typing (min 2 characters)."""

    def get(self, request):
        term = request.query_params.get("q", "").strip()
        if len(term) < 2:
            return Response([])
        qs = public.products_qs().filter(public.search_q(term)).distinct()[:6]
        return Response([{"name": c["name"], "slug": c["slug"], "price": c["price"],
                          "image": c["image"], "category": c["category"]}
                         for c in map(public.card, qs)])


class SizeChartListView(PublicMixin, APIView):
    """CAT-08."""

    def get(self, request):
        return Response([{"name": c.name, "type": c.type, "rows": c.rows}
                         for c in SizeChart.objects.all()])



class ReviewInSerializer(serializers.Serializer):
    """REV-01 (v1.12): what a customer submits. `website` is a honeypot: humans never see it."""

    name = serializers.CharField(max_length=60, trim_whitespace=True)
    rating = serializers.IntegerField(min_value=1, max_value=5,
                                      error_messages={"min_value": "Choose 1 to 5 stars.",
                                                      "max_value": "Choose 1 to 5 stars."})
    comment = serializers.CharField(min_length=10, max_length=1000, trim_whitespace=True,
                                    error_messages={"min_length": "Write at least 10 characters."})
    website = serializers.CharField(required=False, allow_blank=True)

    def validate_name(self, v):
        if len(v) < 2:
            raise serializers.ValidationError("Enter your name.")
        return v


class ProductReviewsView(PublicMixin, APIView):
    """REV-01/REV-02 (v1.12): GET approved reviews + summary; POST a new review, saved as
    pending until the owner approves it in Admin → Reviews (ADM-15). Anyone may post; the
    POST is rate-limited per IP (§9 scoped throttles)."""

    def get_throttles(self):
        from apps.core.throttles import ReviewThrottle

        return [ReviewThrottle()] if self.request.method == "POST" else []

    def get(self, request, slug):
        p = get_object_or_404(public.products_qs(), slug=slug)
        qs = p.reviews.filter(status=ReviewStatus.APPROVED).order_by("-created_at", "-id")
        try:
            limit = max(1, min(50, int(request.query_params.get("limit", 10))))
            offset = max(0, int(request.query_params.get("offset", 0)))
        except ValueError:
            limit, offset = 10, 0
        return Response({**public.review_summary(p),
                         "results": [public.review(r) for r in qs[offset:offset + limit]]})

    def post(self, request, slug):
        p = get_object_or_404(public.products_qs(), slug=slug)
        ser = ReviewInSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        if not d.get("website"):  # bots fill the honeypot; answer the same, save nothing
            from apps.core.audit import client_ip

            Review.objects.create(product=p, name=d["name"], rating=d["rating"],
                                  comment=d["comment"], ip=client_ip(request))
        return Response({"detail": "Thank you for your review. It has been submitted and will "
                                   "appear once approved."}, status=status.HTTP_201_CREATED)
