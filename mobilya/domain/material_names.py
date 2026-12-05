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
    → "MDF Lam Antrasit"); every other name (or a value that is not a text) comes back unchanged."""
    if not isinstance(name, str):
        return name
    return renamed().get(fold(name), name)


def supplier(name: str, limit: int = 3) -> str:
    """The makers' decors a material is, as a supplier names them ("Kastamonu MDF Lam D143 Antrasit / AGT MDF Lam L004
    Antrasit"; more than ``limit`` end in "+n"); "" for a material that is no decor colour (one's own, a plain MDF)."""
    if not isinstance(name, str):
        return ""
    found = _tables()[1].get(fold(current(name)), ())
    text = " / ".join(found[:limit])
    return text + (f" +{len(found) - limit}" if len(found) > limit else "")
