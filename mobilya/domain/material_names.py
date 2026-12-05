"""Material names that changed (December 2026): the makers' decors became colours without the makers' names.

Up to November 2026 a decor was a material named after its maker, line and code ("Kastamonu MDF Lam D143
Antrasit"); since then a colour is a material by board type and colour only ("MDF Lam Antrasit"), the same colour of
several makers one entry (``data/decors.json``, ``services.decors``). The old names are kept there as the names each
material was known by. ``current`` gives a name's name of today: a project, a stock piece or a sheet price of an older
version finds its board by it (the cabinet reads its materials through it, the catalogue and the stock compare names
through it). Any other name is given back as it is. Pure Python.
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
def renamed() -> dict[str, str]:
    """{an old name, folded: the material's name of today}; an unreadable list renames nothing."""
    try:
        data = json.loads(DATA.read_text(encoding="utf-8"))
        table = {}
        for colour in data.get("colours", ()):
            for board in colour.get("boards", ()):
                name = " ".join(f"{board['type']} {colour['name']}".split())
                for old in board.get("was", ()):
                    table[fold(old)] = name
        return table
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        LOG.warning("The renamed materials could not be read", exc_info=True)
        return {}


def current(name: str) -> str:
    """The material's name of today: an old maker's decor name gives its colour's ("Kastamonu MDF Lam D143 Antrasit"
    → "MDF Lam Antrasit"); every other name (or a value that is not a text) comes back unchanged."""
    if not isinstance(name, str):
        return name
    return renamed().get(fold(name), name)
