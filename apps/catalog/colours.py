"""CAT-28 (v1.12): a colour must never be saved without a swatch. A variant row typed "Black" in
the product form used to save an empty hex (the browser's colour input *shows* black when it is
empty), and the storefront then painted the swatch transparent, so black looked white."""

# Starter library (CAT-33) and the fallback for well-known names when no hex was given.
STARTER = [
    ("Black", "#1A1A1A"), ("White", "#FFFFFF"), ("Ivory", "#EFE8DB"), ("Nude", "#D9B8A4"),
    ("Skin", "#E8C4A8"), ("Sand", "#CDB99A"), ("Rose", "#C98A9A"), ("Pink", "#EC407A"),
    ("Red", "#E53935"), ("Maroon", "#7B1E2B"), ("Rosewood", "#8C5550"), ("Magenta", "#D500F9"),
    ("Purple", "#7E57C2"), ("Navy", "#1F2A44"), ("Blue", "#1E88E5"), ("Green", "#43A047"),
    ("Olive", "#6B7A3A"), ("Yellow", "#FDD835"), ("Gray", "#9E9E9E"), ("Brown", "#6D4C41"),
]
_KNOWN = {n.lower(): h for n, h in STARTER} | {"grey": "#9E9E9E", "beige": "#D8C3A5",
                                               "cream": "#F3E9D2", "orange": "#FB8C00"}
NEUTRAL = "#B9AD9C"


def hex_for(name: str, library: dict[str, str] | None = None) -> str:
    """Best swatch for a colour name: the owner's library first, then well-known names."""
    key = (name or "").strip().lower()
    if not key:
        return ""
    return ((library or {}).get(key) or _KNOWN.get(key) or NEUTRAL).upper()
