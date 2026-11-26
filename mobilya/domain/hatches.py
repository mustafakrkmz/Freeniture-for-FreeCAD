"""Section hatches (November 2026): which hatch a cut board or fitting gets, from its material's words.

A board's hatch comes from its material: the type the material library gives it (Suntalam, MDF Lam…) or else its
name, read for known words, so "Suntalam Antrasit", "MDF Lake Beyaz" or a typed "Masif Meşe" find their hatch
without any setting. A material of the library may name its own hatch (``BoardMaterial.hatch``), which wins.

* ``chipboard`` (suntalam, yonga levha): irregular specks;
* ``mdf``: fine even dots; ``hdf``: denser fine dots;
* ``plywood`` (kontrplak): its layers, parallel to the faces;
* ``solid`` (masif ahşap): growth rings where the cut goes across the grain, long lines along it;
* ``metal``: 45° lines (ISO 128); ``plastic``: crossed lines; ``glass``: short slanted strokes;
* ``generic``: wide 45° lines, for a material the words do not tell.

Melamine-faced boards (suntalam, MDF lam) also get a thin laminate line on both faces, lacquered ones (MDF lake) a
paint line (``coating``). Fittings: legs of a wooden finish are wood, levellers and latches plastic, glass glass, the
rest metal. Pure Python.
"""

KINDS = ("chipboard", "mdf", "hdf", "plywood", "solid", "metal", "plastic", "glass", "generic")
NAMES = {"chipboard": "Chipboard", "mdf": "MDF", "hdf": "HDF", "plywood": "Plywood", "solid": "Solid wood",
         "metal": "Metal", "plastic": "Plastic", "glass": "Glass", "generic": "Other"}
COATINGS = ("", "laminate", "lacquer")

# The first matching word wins (longer, more telling words first).
_WORDS = (
    ("hdf", "hdf"), ("mdf", "mdf"), ("kontrplak", "plywood"), ("plywood", "plywood"), ("multiplex", "plywood"),
    ("suntalam", "chipboard"), ("sunta", "chipboard"), ("yonga", "chipboard"), ("particle", "chipboard"),
    ("chipboard", "chipboard"), ("tezgah", "chipboard"), ("worktop", "chipboard"), ("osb", "chipboard"),
    ("masif", "solid"), ("solid", "solid"), ("ahsap", "solid"), ("mese", "solid"), ("ceviz", "solid"),
    ("kayin", "solid"), ("cam ", "glass"), ("glass", "glass"), ("ayna", "glass"), ("metal", "metal"),
    ("celik", "metal"), ("steel", "metal"), ("aluminyum", "metal"), ("aluminium", "metal"), ("krom", "metal"),
    ("plastik", "plastic"), ("plastic", "plastic"), ("akrilik", "plastic"), ("pvc", "plastic"),
    ("compact", "plastic"), ("hpl", "plastic"),
)
_LAMINATE = ("lam", "suntalam", "melamin", "laminat", "tezgah", "worktop")
_LACQUER = ("lake", "lacquer", "boyali", "parlak", "high gloss")
_TURKISH = str.maketrans({"ı": "i", "İ": "i", "ş": "s", "ğ": "g", "ü": "u", "ö": "o", "ç": "c", "â": "a"})
_WOODEN = ("oak", "walnut", "beech")            # leg finishes (``legs.FINISHES``) that are wood


def _plain(text: str) -> str:
    return " " + " ".join(str(text).translate(_TURKISH).casefold().split()) + " "


def material_hatch(name: str, kind: str = "", own: str = "") -> tuple[str, str]:
    """(hatch, coating) of a material: its own hatch, else the words of its type, else of its name."""
    words = _plain(f"{kind} {name}")
    if own and own.startswith("pat:"):            # one of the workshop's own .pat patterns (``hatch_patterns``)
        return own, ""
    hatch = own if own in KINDS else next((found for word, found in _WORDS if word in words or
                                           word.strip() == words.strip()), "generic")
    coating = ""
    if hatch in ("chipboard", "mdf", "hdf", "plywood"):
        if any(word in words for word in _LACQUER):
            coating = "lacquer"
        elif any(f" {word}" in words or f"{word} " in words for word in _LAMINATE):
            coating = "laminate"
    return hatch, coating


def fitting_hatch(kind: str, finish: str = "") -> str:
    """The hatch of a cut fitting (``fittings.Fitting``): wood, plastic, glass or metal; "" when it is not cut
    (an appliance stands in the cabinet, it is not part of it)."""
    if kind == "appliance":
        return ""
    if kind == "glass":
        return "glass"
    if kind in ("leveller", "latch"):
        return "plastic"
    if kind == "leg" and finish in _WOODEN:
        return "solid"
    return "metal"


def hatch_name(kind: str) -> str:
    from mobilya.i18n import tr
    return tr(NAMES.get(kind, "Other"))


__all__ = ["COATINGS", "KINDS", "NAMES", "fitting_hatch", "hatch_name", "material_hatch"]
