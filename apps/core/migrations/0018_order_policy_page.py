# CAT-32 (v1.12): the product page's "Order policy" tab reads this static page, so the owner edits
# it in Admin → Website content → Static pages like the other pages.

from django.db import migrations

BODY = (
    "<h3>Placing an order</h3><p>Choose your colour and size, then tap <b>Checkout Now</b>. "
    "We call or message you to confirm every order before it ships.</p>"
    "<h3>Delivery</h3><p>Cash on delivery is available all over Bangladesh. Delivery charge and "
    "time are shown on each product page. Please check the parcel in front of the delivery person.</p>"
    "<h3>Exchange &amp; returns</h3><p>Lingerie is a hygiene product: exchange is accepted only for a "
    "wrong size, wrong item or a manufacturing fault, unworn and with tags, within 3 days of delivery. "
    "Contact us on WhatsApp with your order number and a photo.</p>"
    "<h3>Cancellation</h3><p>You can cancel free of charge before the order is shipped.</p>"
)


def forwards(apps, schema_editor):
    apps.get_model("core", "Page").objects.get_or_create(
        slug="order-policy", defaults={"title": "Order Policy", "body": BODY, "is_active": True})


class Migration(migrations.Migration):
    dependencies = [("core", "0017_banner_login")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
