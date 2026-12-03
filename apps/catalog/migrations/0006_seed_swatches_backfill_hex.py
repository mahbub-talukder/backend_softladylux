# CAT-33 (v1.12): seed the colour library with the starter swatches.
# CAT-28 (v1.12): back-fill variants saved with a colour name but no hex (the "black looks white" bug).

from django.db import migrations

from apps.catalog.colours import STARTER, hex_for


def forwards(apps, schema_editor):
    Swatch = apps.get_model("catalog", "ColourSwatch")
    Variant = apps.get_model("catalog", "Variant")
    for i, (name, hx) in enumerate(STARTER):
        Swatch.objects.get_or_create(name=name, defaults={"hex": hx, "sort": i})
    # Reuse a hex the shop already uses for that name before falling back to the starter map.
    used = {}
    for n, h in Variant.objects.exclude(color_hex="").values_list("color_name", "color_hex"):
        used.setdefault(n.strip().lower(), h)
    for v in Variant.objects.filter(color_hex="").exclude(color_name=""):
        v.color_hex = hex_for(v.color_name, used)
        v.save(update_fields=["color_hex"])


class Migration(migrations.Migration):
    dependencies = [("catalog", "0005_reviews_colour_swatches")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
