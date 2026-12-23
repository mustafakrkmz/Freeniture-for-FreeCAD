"""Material names that changed (December 2026): the makers' decors became colours without the makers' names.

Up to November 2026 a decor was a material named after its maker, line and code ("Kastamonu MDF Lam D143
Antrasit"); since then a colour is a material by board type and colour only ("MDF Lam Antrasit"), the same colour of
several makers one entry (``data/decors.json``, ``services.decors``). The old names are kept there as the names each
material was known by. ``current`` gives a name's name of today: a project, a stock piece or a sheet price of an older
version finds its board by it (the cabinet reads its materials through it, the catalogue and the stock compare names
through it). Any other name is given back as it is. ``supplier`` gives the makers' decors a colour's board is ("Kastamonu
MDF Lam D143 Antrasit"): the names a supplier knows, written beside the material where sheets are ordered (the cut
list, the saw plan, the material page). Pure Python.
"""
from functools import lru_cache
import json
import logging
from pathlib import Path

LOG = logging.getLogger(__name__)
DATA = Path(__file__).resolve().parents[1] / "data" / "decors.json"


def fold(name: str) -> str:
    """A name as names are compared: single spaces, any case."""
    return " ".join(str(name).split()).casefold()


@lru_cache(maxsize=1)
def _tables() -> tuple[dict[str, str], dict[str, tuple[str, ...]]]:
    """({an old name, folded: the material's name of today}, {a material, folded: its makers' decors}); an unreadable
    list renames nothing and knows no maker."""
    try:
        data = json.loads(DATA.read_text(encoding="utf-8"))
        table, makers = {}, {}
        for colour in data.get("colours", ()):
            for board in colour.get("boards", ()):
                name = " ".join(f"{board['type']} {colour['name']}".split())
                for old in board.get("was", ()):
                    table[fold(old)] = name
                if board.get("makers"):
                    makers[fold(name)] = tuple(str(m) for m in board["makers"])
        return table, makers
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        LOG.warning("The renamed materials could not be read", exc_info=True)
        return {}, {}


def renamed() -> dict[str, str]:
    """{an old name, folded: the material's name of today}."""
    return _tables()[0]


def current(name: str) -> str:
    """The material's name of today: an old maker's decor name gives its colour's ("Kastamonu MDF Lam D143 Antrasit"
    → "MDF Lam Antrasit"); a name as an English interface shows it gives the material's own ("Melamine chipboard
    White" → "Suntalam Beyaz", see ``shown``); every other name (or a value that is not a text) comes back unchanged."""
    if not isinstance(name, str):
        return name
    name = typed(name)
    return renamed().get(fold(name), name)


# --- names in the interface's language (December 2026) -------------------------------------------------------------
# The shipped board types and plain colours are Turkish words: an English interface shows them in English. Only what
# is shown changes: a project, a price, a stock piece and every file keep the material's own name, so a project
# opens the same in either language. Product and decor names ("Abanoz", "Capri") are names and stay as they are.
TYPES_EN = {"Suntalam": "Melamine chipboard", "MDF Lam": "Melamine MDF", "MDF Lake": "Lacquered MDF", "MDF": "MDF",
            "HDF": "HDF", "Kontrplak": "Plywood", "Laminat Tezgah": "Laminate worktop",
            "Parlak Panel": "High-gloss panel", "Mat Panel": "Matt panel", "Akrilik Panel": "Acrylic panel"}
COLOURS_EN = {"Beyaz": "White", "Siyah": "Black", "Antrasit": "Anthracite", "Gri": "Grey", "Açık Gri": "Light grey",
              "Koyu Gri": "Dark grey", "Krem": "Cream", "Kaşmir": "Cashmere", "Kahverengi": "Brown", "Ceviz": "Walnut",
              "Meşe": "Oak", "Bej": "Beige", "Kırmızı": "Red", "Mavi": "Blue", "Yeşil": "Green", "Sarı": "Yellow",
              "Turuncu": "Orange", "Pembe": "Pink", "Lacivert": "Navy blue", "Bordo": "Burgundy", "Vizon": "Mink",
              "Fildişi": "Ivory", "Gümüş": "Silver", "Bronz": "Bronze", "Granit": "Granite", "Abanoz": "Ebony",
              "Akçaağaç": "Maple", "Armut": "Pear", "Bambu": "Bamboo", "Huş": "Birch"}      # never one a decor is named already ("Teak")


def _english() -> bool:
    from mobilya.i18n import language
    return language() == "en"


def _swap(name: str, types: dict[str, str], colours: dict[str, str]) -> str:
    """The name with its leading type and a colour that is all the rest put through the tables (whole words only)."""
    text = " ".join(name.split())
    folded = text.casefold()
    kind = max((k for k in types if folded == k.casefold() or folded.startswith(k.casefold() + " ")), key=len,
               default="")
    rest = text[len(kind):].strip()
    colour = next((v for k, v in colours.items() if k.casefold() == rest.casefold()), None) if rest else None
    if not kind and colour is None:
        return name
    return " ".join(part for part in (types.get(kind, "") if kind else "", colour if colour is not None else rest)
                    if part)


def shown(name: str) -> str:
    """A material's name as the interface shows it: in English the Turkish board type and plain colour words in
    English ("Suntalam Beyaz" → "Melamine chipboard White", "Meşe" → "Oak", "MDF Lam Abanoz" → "Melamine MDF Ebony");
    in Turkish, and for any other name, the name itself."""
    if not isinstance(name, str) or not name or not _english():
        return name
    return _swap(name, TYPES_EN, COLOURS_EN)


def typed(name: str) -> str:
    """The material's own name from one an English interface shows (``shown`` the other way round); any other name
    as it is."""
    if not isinstance(name, str) or not name or not _english():
        return name
    if fold(name) in _shipped():        # a name that is one already ("Plywood 4×8 ft (23/32 in)") stays itself
        return name
    back = _swap(name, {v: k for k, v in TYPES_EN.items()}, {v: k for k, v in COLOURS_EN.items()})
    return back if shown(back) == " ".join(name.split()) else name


@lru_cache(maxsize=1)
def _shipped() -> frozenset[str]:
    """The names, folded, Freeniture's own lists give materials (the catalogue, the decor colours, the material
    libraries): a name typed as one of them is that material, never read as a shown one."""
    data = DATA.parent
    names: set[str] = set()
    try:
        catalogue = json.loads((data / "materials.json").read_text(encoding="utf-8"))
        names.update(fold(item["material"]) for item in catalogue.get("sheets", ()))
        names.update(fold(item["name"]) for item in catalogue.get("board_materials", ()))
        for path in sorted((data / "material_libraries").glob("*.json")):
            library = json.loads(path.read_text(encoding="utf-8"))
            names.update(fold(item["material"]) for item in library.get("sheets", ()))
        for colour in json.loads(DATA.read_text(encoding="utf-8")).get("colours", ()):
            names.update(fold(f"{board['type']} {colour['name']}") for board in colour.get("boards", ()))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        LOG.warning("The shipped material names could not be read", exc_info=True)
    return frozenset(names)


def supplier(name: str, limit: int = 3) -> str:
    """The makers' decors a material is, as a supplier names them ("Kastamonu MDF Lam D143 Antrasit / AGT MDF Lam L004
    Antrasit"; more than ``limit`` end in "+n"); "" for a material that is no decor colour (one's own, a plain MDF)."""
    if not isinstance(name, str):
        return ""
    found = _tables()[1].get(fold(current(name)), ())
    text = " / ".join(found[:limit])
    return text + (f" +{len(found) - limit}" if len(found) > limit else "")
