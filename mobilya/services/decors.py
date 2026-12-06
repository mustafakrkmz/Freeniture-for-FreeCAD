"""The decor colours (November 2026; by colour only since December 2026): the list comes with Freeniture, the photos
come from the makers' sites on use.

``mobilya/data/decors.json`` (built by ``tools/import_decor_catalog.py``) lists the colours of the board makers'
decors by their name only: no maker's name, no decor code. A colour several makers have is one entry with one colour
(#rrggbb and its RGB, the makers' shade nearest the middle of theirs) and whether it is a wood; it comes in one or more
board types (MDF Lam, Suntalam, Parlak Panel, Mat Panel, Akrilik Panel), each a board material named by type and
colour ("MDF Lam Antrasit", type "MDF Lam", colour "Antrasit"), so a colour in two types stays two boards. The 3D model
draws it in its colour at once; its photo (one maker's swatch of that colour and type) is fetched the first time it is
used (a cabinet made of it, a render) and kept in the data folder's ``decors``, where the render finds it. No photo
ships with the program. Without the internet, or with downloads turned off, the colour stays.

The makers' names of before ("Kastamonu MDF Lam D143 Antrasit") are kept as the names a board was known by: ``find``
finds the board by them, ``domain.material_names.current`` gives its name of today.
"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import lru_cache
import json
import logging
from pathlib import Path
import re
import threading
from typing import Any, Iterable
import urllib.request

from mobilya.domain.material_names import current, fold
from mobilya.services.board_materials import BoardMaterial, default_name

__all__ = ["Colour", "Decor", "allowed", "colours", "current", "decors", "fetch", "fetch_all", "find", "materials",
           "photo_path", "prefetch", "types", "used"]

LOG = logging.getLogger(__name__)
DATA = Path(__file__).resolve().parents[1] / "data" / "decors.json"
FOLDER = "decors"                       # the data folder's decor photos (``services.render.DECORS``)
PREFERENCE = "decor_downloads"          # photos fetched from the makers' sites (December 2026: asked the first time)
TIMEOUT = 15.0                          # seconds for one photo (a maker's site may be slow to answer first)
MAX_BYTES = 8 * 1024 * 1024
AGENT = "Freeniture decor photos"
_running: set[str] = set()
_lock = threading.Lock()


@dataclass(frozen=True)
class Decor:
    """One colour in one board type: a board material ("MDF Lam Antrasit")."""
    key: str                            # the photo's name in the data folder (kept as it was)
    type: str                           # MDF Lam, Suntalam, Parlak Panel, Mat Panel, Akrilik Panel
    name: str                           # the colour: Antrasit
    finish: str                         # mat | parlak | ahsap | akrilik
    hex: str                            # the colour's #rrggbb (one per colour, every type alike)
    grain: bool
    url: str                            # the photo on a maker's site
    was: tuple[str, ...] = ()           # the names it was known by before December 2026

    @property
    def material(self) -> str:
        return default_name(self.type, self.name)

    @property
    def rgb(self) -> tuple[int, int, int]:
        return tuple(int(self.hex[i:i + 2], 16) for i in (1, 3, 5))

    @property
    def photo(self) -> str:
        """The photo's file name in the data folder's decors."""
        return re.sub(r"[^\w\-]+", "_", self.key).strip("_") + ".jpg"

    def board_material(self) -> BoardMaterial:
        return BoardMaterial(self.material, self.type, self.name, self.hex, "", self.grain, "", self.photo)


@dataclass(frozen=True)
class Colour:
    """A colour of the list: its name, its #rrggbb and RGB, whether it is a wood and the boards it comes in."""
    name: str
    hex: str
    rgb: tuple[int, int, int]
    grain: bool
    boards: tuple[Decor, ...]

    @property
    def types(self) -> tuple[str, ...]:
        return tuple(board.type for board in self.boards)


def _read(data: dict) -> tuple[Colour, ...]:
    found = []
    for item in data["colours"]:
        name, shade = " ".join(str(item["name"]).split()), str(item["hex"]).lower()
        boards = tuple(Decor(str(b.get("key", "")), str(b["type"]), name, str(b.get("finish", "")), shade,
                             bool(b.get("grain", item.get("grain", False))), str(b.get("url", "")),
                             tuple(str(w) for w in b.get("was", ()))) for b in item["boards"])
        rgb = tuple(int(v) for v in item.get("rgb") or (int(shade[i:i + 2], 16) for i in (1, 3, 5)))
        found.append(Colour(name, shade, rgb, bool(item.get("grain", False)), boards))
    return tuple(found)


@lru_cache(maxsize=1)
def colours() -> tuple[Colour, ...]:
    """The colours of the shipped list, by name; an unreadable list is no colours."""
    try:
        return _read(json.loads(DATA.read_text(encoding="utf-8")))
    except (OSError, ValueError, KeyError, TypeError):
        LOG.warning("The decor list could not be read", exc_info=True)
        return ()


@lru_cache(maxsize=1)
def decors() -> tuple[Decor, ...]:
    """Every colour in every board type it comes in."""
    return tuple(board for colour in colours() for board in colour.boards)


def types() -> list[str]:
    """The board types of the colours, in the order they first come."""
    return list(dict.fromkeys(decor.type for decor in decors()))


@lru_cache(maxsize=1)
def materials() -> tuple[BoardMaterial, ...]:
    """Every colour in each of its board types as a board material, by name."""
    return tuple(sorted((decor.board_material() for decor in decors()), key=lambda m: m.name.casefold()))


@lru_cache(maxsize=1)
def _by_name() -> dict[str, Decor]:
    found = {fold(decor.material): decor for decor in decors()}
    for decor in decors():
        for old in decor.was:
            found.setdefault(fold(old), decor)
    return found


def find(name: str) -> Decor | None:
    """The board of a name of today ("MDF Lam Antrasit") or of before ("Kastamonu MDF Lam D143 Antrasit")."""
    return _by_name().get(fold(name))


# ------------------------------------------------------------------------------------------- the photos
def photo_path(data_dir: Path | str, decor: Decor) -> Path:
    return Path(data_dir) / FOLDER / decor.photo


def _choice(prefs: Any) -> bool | None:
    try:
        value = prefs.get(PREFERENCE, None) if prefs is not None else None
    except Exception:  # noqa: BLE001 - an unreadable preference: not chosen
        return None
    return None if value is None else bool(value)


def allowed(prefs: Any) -> bool:
    """Photos are fetched only once the user said yes (December 2026: asked the first time a render needs one, or
    ⚙ › Materials and edge bands); until then nothing is downloaded."""
    return _choice(prefs) is True


def undecided(prefs: Any) -> bool:
    """The user has not been asked yet (the render asks before it fetches anything)."""
    return _choice(prefs) is None


def fetch(decor: Decor, data_dir: Path | str, timeout: float = TIMEOUT) -> Path | None:
    """The decor's photo in the data folder, fetched from the maker's site the first time; None when it cannot be
    had (no address, no internet, not a picture). Written whole or not at all."""
    target = photo_path(data_dir, decor)
    if target.is_file() and target.stat().st_size > 0:
        return target
    if not decor.url.startswith(("https://", "http://")):
        return None
    try:
        request = urllib.request.Request(decor.url, headers={"User-Agent": AGENT})
        with urllib.request.urlopen(request, timeout=timeout) as answer:  # noqa: S310 - the maker's http(s) address
            if not str(answer.headers.get("Content-Type", "image/")).startswith("image/"):
                return None
            body = answer.read(MAX_BYTES + 1)
        if not body or len(body) > MAX_BYTES:
            return None
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(".part")
        temporary.write_bytes(body)
        temporary.replace(target)
        return target
    except Exception:  # noqa: BLE001 - a photo is a nicety: the colour stays
        LOG.info("The photo of %s could not be fetched", decor.material, exc_info=True)
        return None


def used(names: Iterable[str]) -> list[Decor]:
    """The decors among these material names (each once)."""
    found = {}
    for name in names:
        decor = find(name)
        if decor is not None:
            found[decor.key] = decor
    return list(found.values())


def fetch_all(chosen: Iterable[Decor], data_dir: Path | str, progress: Any = None) -> int:
    """Fetch these photos (four at a time); returns how many are there now. ``progress(done, count)`` after each."""
    chosen = list(chosen)
    done = [0]

    def one(decor: Decor) -> bool:
        ok = fetch(decor, data_dir) is not None
        with _lock:
            done[0] += 1
        if progress is not None:
            progress(done[0], len(chosen))
        return ok

    with ThreadPoolExecutor(max_workers=4) as pool:
        return sum(pool.map(one, chosen))


def prefetch(names: Iterable[str], data_dir: Path | str, prefs: Any = None) -> threading.Thread | None:
    """In the background: the photos of the decors among these materials not fetched yet (the render and the
    material lists find them later). None when there is nothing to fetch or downloads are off."""
    if not allowed(prefs):
        return None
    with _lock:
        wanted = [d for d in used(names) if d.key not in _running and not photo_path(data_dir, d).is_file()]
        _running.update(d.key for d in wanted)
    if not wanted:
        return None

    def run() -> None:
        try:
            fetch_all(wanted, data_dir)
        finally:
            with _lock:
                _running.difference_update(d.key for d in wanted)

    thread = threading.Thread(target=run, name="freeniture-decor-photos", daemon=True)
    thread.start()
    return thread
