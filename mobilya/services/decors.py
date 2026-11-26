"""The makers' decors (November 2026): the list comes with Freeniture, the photos come from the makers' sites on use.

``mobilya/data/decors.json`` (built by ``tools/import_decor_catalog.py``) lists every decor of the makers (AGT,
Kastamonu Entegre, Starwood, Yıldız Entegre): its product line, code, name, finish, colour, whether it is a wood and
the address of its photo on the maker's site. Each decor is a board material ("Kastamonu Evogloss P012 Soft Mat
Mavi", type "Kastamonu Evogloss"): the 3D model draws it in its colour at once; its photo is fetched the first time
the decor is used (a cabinet made of it, a render) and kept in the data folder's ``decors``, where the render finds
it. No photo ships with the program. Without the internet, or with downloads turned off, the colour stays.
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

from mobilya.services.board_materials import BoardMaterial

LOG = logging.getLogger(__name__)
DATA = Path(__file__).resolve().parents[1] / "data" / "decors.json"
FOLDER = "decors"                       # the data folder's decor photos (``services.render.DECORS``)
PREFERENCE = "decor_downloads"          # photos fetched from the makers' sites (on unless turned off)
TIMEOUT = 15.0                          # seconds for one photo (a maker's site may be slow to answer first)
MAX_BYTES = 8 * 1024 * 1024
AGENT = "Freeniture decor photos"
SHORT = {"Kastamonu Entegre": "Kastamonu", "Yıldız Entegre": "Yıldız"}
_running: set[str] = set()
_lock = threading.Lock()


@dataclass(frozen=True)
class Decor:
    key: str
    brand: str
    series: str
    code: str
    name: str
    finish: str
    hex: str
    grain: bool
    url: str

    @property
    def type(self) -> str:
        """The board product: the maker's short name and its line ("Kastamonu Evogloss")."""
        return f"{SHORT.get(self.brand, self.brand)} {self.series}".strip()

    @property
    def material(self) -> str:
        return " ".join(bit for bit in (self.type, self.code, self.name) if bit)

    @property
    def photo(self) -> str:
        """The photo's file name in the data folder's decors."""
        return re.sub(r"[^\w\-]+", "_", self.key).strip("_") + ".jpg"

    def board_material(self) -> BoardMaterial:
        return BoardMaterial(self.material, self.type, " ".join(b for b in (self.code, self.name) if b), self.hex,
                             self.code, self.grain, f"{self.brand} · {self.finish}" if self.finish else self.brand,
                             self.photo)


@lru_cache(maxsize=1)
def catalogue() -> tuple[tuple[dict, ...], tuple[Decor, ...]]:
    """(the makers, the decors) of the shipped list; an unreadable list is no decors."""
    try:
        data = json.loads(DATA.read_text(encoding="utf-8"))
        decors = tuple(Decor(**{k: item.get(k, "") for k in Decor.__dataclass_fields__}) for item in data["decors"])
        return tuple(data.get("brands", ())), decors
    except (OSError, ValueError, KeyError, TypeError):
        LOG.warning("The decor list could not be read", exc_info=True)
        return (), ()


def decors() -> tuple[Decor, ...]:
    return catalogue()[1]


def brands() -> tuple[dict, ...]:
    return catalogue()[0]


@lru_cache(maxsize=1)
def materials() -> tuple[BoardMaterial, ...]:
    """Every decor as a board material, by maker, line and name."""
    return tuple(sorted((decor.board_material() for decor in decors()), key=lambda m: m.name.casefold()))


@lru_cache(maxsize=1)
def _by_name() -> dict[str, Decor]:
    return {" ".join(decor.material.split()).casefold(): decor for decor in decors()}


def find(name: str) -> Decor | None:
    return _by_name().get(" ".join(str(name).split()).casefold())


# ------------------------------------------------------------------------------------------- the photos
def photo_path(data_dir: Path | str, decor: Decor) -> Path:
    return Path(data_dir) / FOLDER / decor.photo


def allowed(prefs: Any) -> bool:
    """Photos are fetched unless the user turned it off (⚙ › Material library)."""
    try:
        return bool(prefs.get(PREFERENCE, True)) if prefs is not None else True
    except Exception:  # noqa: BLE001 - an unreadable preference keeps the default
        return True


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
