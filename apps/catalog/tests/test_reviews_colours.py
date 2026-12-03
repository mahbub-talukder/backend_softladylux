# Covers SRS v1.12: REV-01..REV-03 (public reviews), ADM-15 (moderation), CAT-28 (no blank
# swatch: the "black looks white" bug), CAT-33 (colour library).
import pytest

from apps.catalog.colours import NEUTRAL, hex_for
from apps.catalog.models import ColourSwatch, Review, ReviewStatus, Variant
from apps.core.models import AuditLog

from .factories import category, product

pytestmark = pytest.mark.django_db
A = "/api/v1/admin"
P = "/api/v1"


@pytest.fixture
def admin(as_user, owner):
    return as_user(owner)


def _review(p, rating=5, status=ReviewStatus.APPROVED, name="Nadia"):
    return Review.objects.create(product=p, name=name, rating=rating, status=status,
                                 comment="Soft fabric and a perfect fit.")


# ----------------------------------------------------------------- REV-01 / REV-02 public


def test_rev01_anyone_can_post_review_saved_as_pending(api_client):
    p = product()
    r = api_client.post(f"{P}/products/{p.slug}/reviews/",
                        {"name": "Rina", "rating": 4, "comment": "Comfortable all day long."},
                        format="json")
    assert r.status_code == 201
    assert "appear once approved" in r.data["detail"]
    rev = Review.objects.get()
    assert rev.status == ReviewStatus.PENDING and rev.rating == 4
    # REV-02: pending reviews are not public
    assert api_client.get(f"{P}/products/{p.slug}/reviews/").data["count"] == 0


def test_rev01_validation_and_honeypot(api_client):
    p = product()
    bad = api_client.post(f"{P}/products/{p.slug}/reviews/",
                          {"name": "R", "rating": 6, "comment": "short"}, format="json")
    assert bad.status_code == 400
    assert set(bad.data["fields"]) == {"name", "rating", "comment"}
    bot = api_client.post(f"{P}/products/{p.slug}/reviews/",
                          {"name": "Bot", "rating": 5, "comment": "Buy cheap stuff here now",
                           "website": "spam.example"}, format="json")
    assert bot.status_code == 201 and not Review.objects.exists()


def test_rev02_only_approved_reviews_with_summary(api_client):
    p = product()
    _review(p, 5)
    _review(p, 3)
    _review(p, 1, ReviewStatus.PENDING)
    _review(p, 1, ReviewStatus.REJECTED)
    d = api_client.get(f"{P}/products/{p.slug}/reviews/").data
    assert d["count"] == 2 and d["rating"] == 4.0
    assert d["breakdown"] == {"5": 1, "4": 0, "3": 1, "2": 0, "1": 0}
    assert {"ip", "status", "customer"}.isdisjoint(d["results"][0])


def test_rev03_card_and_detail_show_rating_and_count(api_client):
    p = product(sizes=("34B", "36B"), colours=("Rose", "Black"))  # joins must not skew the average
    _review(p, 5)
    _review(p, 4)
    _review(p, 2, ReviewStatus.PENDING)
    card = next(c for c in api_client.get(f"{P}/products/?size=34B").data["results"]
                if c["id"] == p.id)
    assert card["rating"] == 4.5 and card["review_count"] == 2
    detail = api_client.get(f"{P}/products/{p.slug}/").data
    assert detail["rating"] == 4.5 and detail["review_count"] == 2


# ----------------------------------------------------------------- ADM-15 moderation


def test_adm15_list_filter_approve_reject_bulk_delete(admin):
    p = product()
    a = _review(p, 5, ReviewStatus.PENDING)
    b = _review(p, 2, ReviewStatus.PENDING)
    c = _review(p, 4, ReviewStatus.PENDING)
    lst = admin.get(f"{A}/reviews/?status=pending").data
    assert lst["count"] == 3 and lst["counts"]["pending"] == 3
    assert lst["results"][0]["product"]["slug"] == p.slug

    assert admin.post(f"{A}/reviews/{a.id}/approve/").status_code == 200
    assert admin.post(f"{A}/reviews/{b.id}/reject/").status_code == 200
    a.refresh_from_db(); b.refresh_from_db()
    assert a.status == ReviewStatus.APPROVED and a.moderated_at
    assert b.status == ReviewStatus.REJECTED

    r = admin.post(f"{A}/reviews/bulk/", {"action": "approve", "ids": [c.id]}, format="json")
    assert r.data["updated"] == 1
    assert admin.post(f"{A}/reviews/bulk/", {"action": "nope", "ids": [c.id]},
                      format="json").status_code == 400
    assert admin.delete(f"{A}/reviews/{b.id}/").status_code == 204
    assert not Review.objects.filter(pk=b.id).exists()
    assert AuditLog.objects.filter(model="Review", action="review_approved").exists()


def test_adm15_needs_reviews_manage(as_user, make_staff):
    no = as_user(make_staff("products.manage"))
    assert no.get(f"{A}/reviews/").status_code == 403
    yes = as_user(make_staff("reviews.manage"))
    assert yes.get(f"{A}/reviews/").status_code == 200


# ----------------------------------------------------------------- CAT-28 / CAT-33 colours


def test_cat28_blank_hex_is_filled_from_name(admin):
    """The "black looks white" bug: a row named Black saved with an empty hex."""
    cat = category()
    r = admin.post(f"{A}/products/", {
        "name": "Night Bra", "category": cat.id, "price": "900",
        "variants": [{"size_label": "34B", "color_name": "Black", "color_hex": ""},
                     {"size_label": "34B", "color_name": "Mint Fizz", "color_hex": ""}]},
        format="json")
    assert r.status_code == 201, r.data
    hexes = dict(Variant.objects.filter(product_id=r.data["id"])
                 .values_list("color_name", "color_hex"))
    assert hexes["Black"] == ColourSwatch.objects.get(name="Black").hex
    assert hexes["Mint Fizz"] == NEUTRAL  # unknown name: neutral, never blank


def test_cat28_hex_for_prefers_library():
    assert hex_for("black", {"black": "#111111"}) == "#111111"
    assert hex_for("Grey") == "#9E9E9E"
    assert hex_for("") == ""


def test_cat33_colour_library_crud_and_reorder(admin):
    seeded = admin.get(f"{A}/colours/").data
    assert any(c["name"] == "Black" for c in seeded)  # starter library from the migration
    r = admin.post(f"{A}/colours/", {"name": "Mocha", "hex": "#6f4e37"}, format="json")
    assert r.status_code == 201 and r.data["hex"] == "#6F4E37"
    dup = admin.post(f"{A}/colours/", {"name": "mocha", "hex": "#000000"}, format="json")
    assert dup.status_code == 400
    bad = admin.post(f"{A}/colours/", {"name": "Bad", "hex": "brown"}, format="json")
    assert bad.status_code == 400
    sid = r.data["id"]
    assert admin.get(f"{A}/colours/{sid}/").data["name"] == "Mocha"
    assert admin.patch(f"{A}/colours/{sid}/", {"hex": "#5A3E2B"}, format="json").data["hex"] == "#5A3E2B"
    assert admin.put(f"{A}/colours/{sid}/", {"name": "Cocoa", "hex": "#5A3E2B", "sort": 0,
                                             "is_active": True}, format="json").status_code == 200
    ids = [c["id"] for c in admin.get(f"{A}/colours/").data]
    out = admin.post(f"{A}/colours/reorder/", {"ids": [sid] + [i for i in ids if i != sid]},
                     format="json").data
    assert out[0]["id"] == sid
    assert admin.delete(f"{A}/colours/{sid}/").status_code == 204


def test_cat33_staff_view_can_read_not_write(as_user, make_staff):
    c = as_user(make_staff("products.view"))
    assert c.get(f"{A}/colours/").status_code == 200
    assert c.post(f"{A}/colours/", {"name": "X", "hex": "#000000"}, format="json").status_code == 403


# ----------------------------------------------------------------- CAT-11 related (v1.12 fix)


def test_related_tops_up_from_other_categories(api_client):
    """A product alone in its category still gets "You may also love" items, same category first."""
    solo = product(name="Solo Brief", cat="panties")
    bras = [product(name=f"Bra {i}") for i in range(5)]
    rel = api_client.get(f"{P}/products/{solo.slug}/").data["related"]
    assert len(rel) == 4 and {r["id"] for r in rel} <= {b.id for b in bras}
    mate = product(name="Mate Brief", cat="panties")
    rel = api_client.get(f"{P}/products/{solo.slug}/").data["related"]
    assert rel[0]["id"] == mate.id and len(rel) == 4
