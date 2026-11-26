"""Hatch patterns (November 2026): the drafting hatches of cut boards, in AutoCAD's .pat form, and the user's own.

A pattern is a set of line families (``Family``), as an AutoCAD .pat file writes them, one per line::

    *NAME, description
    angle, x-origin, y-origin, delta-x, delta-y [, dash, gap, ...]

every family a set of parallel lines at ``angle`` degrees through the origin, the next line ``delta-y`` mm across
and shifted ``delta-x`` mm along; a positive dash is drawn, a negative one is a gap, 0 a dot. Sizes are paper
millimetres (a hatch looks the same at any scale, as on a drawing board). A pattern for boards is drawn turned with
the board: its 0° runs along the board's length.

The shipped patterns follow DIN 919-1 (technical drawings for woodworking): chipboard (Spanplatte, yonga levha) short
strokes and dots in every direction, MDF (mitteldichte Faserplatte) fine dashes along the board, HDF the same denser,
plus metal (ISO 128 45° lines), plastic (crossed lines) and other (wide 45° lines). Plywood, solid wood and glass are
drawn by the painter itself (``ui.hatch_paint``: their plies, rings or fibres follow the board's size and grain).
The workshop's own .pat files (the AutoCAD format) are kept in the data folder's ``hatches`` folder and chosen
per material (``BoardMaterial.hatch`` ``"pat:NAME"``). Pure Python.
"""
from dataclasses import dataclass
from pathlib import Path
import math
import re

from mobilya.i18n import tr

FOLDER = "hatches"
OWN = "pat:"
MAX_FAMILIES = 40
MAX_FILE = 200_000


@dataclass(frozen=True)
class Family:
    angle: float
    origin: tuple
    delta: tuple               # (along, across)
    dashes: tuple = ()


@dataclass(frozen=True)
class Pattern:
    name: str
    description: str
    families: tuple


def _number(text: str) -> float:
    value = float(text.strip())
    if not math.isfinite(value):
        raise ValueError(text)
    return value


def parse(text: str) -> list[Pattern]:
    """Every pattern of a .pat text; a translated ValueError says what is wrong."""
    patterns, name, description, families = [], "", "", []
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.split(";", 1)[0].strip()
        if not line:
            continue
        if line.startswith("*"):
            if name:
                patterns.append(Pattern(name, description, tuple(families)))
            head = line[1:].split(",", 1)
            name, description, families = head[0].strip().upper(), (head[1].strip() if len(head) > 1 else ""), []
            if not re.fullmatch(r"[A-Z0-9_\-]{1,40}", name):
                raise ValueError(tr("Line {line} of the hatch file: the name {name} is not usable.", line=number,
                                    name=name))
            continue
        if not name:
            raise ValueError(tr("Line {line} of the hatch file comes before any *NAME.", line=number))
        try:
            values = [_number(v) for v in line.split(",")]
        except ValueError as exc:
            raise ValueError(tr("Line {line} of the hatch file is not a line of numbers.", line=number)) from exc
        if len(values) < 5 or abs(values[4]) < 0.05 or len(families) >= MAX_FAMILIES:
            raise ValueError(tr("Line {line} of the hatch file is not a pattern line (angle, x, y, dx, dy, dashes…).",
                                line=number))
        dashes = tuple(values[5:])
        if dashes and sum(abs(d) for d in dashes) < 0.05:
            raise ValueError(tr("Line {line} of the hatch file has dashes too short to draw.", line=number))
        families.append(Family(values[0], (values[1], values[2]), (values[3], values[4]), dashes))
    if name:
        patterns.append(Pattern(name, description, tuple(families)))
    patterns = [p for p in patterns if p.families]
    if not patterns:
        raise ValueError(tr("The hatch file holds no pattern."))
    return patterns


# DIN 919-1 style patterns (paper mm). Chipboard: short strokes at four angles and dots, offsets chosen so they do
# not line up; MDF and HDF: fine dashes along the board, the rows shifted.
SHIPPED = """
*CHIPBOARD, Yonga levha (DIN 919)
37, 0,0, 1.4,2.3, 0.7,-4.2
128, 0.9,1.4, 1.7,2.7, 0.6,-4.7
82, 2.2,0.4, 0.8,3.1, 0.5,-5.3
164, 1.6,2.6, 2.1,2.5, 0.8,-4.4
0, 0.3,1.1, 1.3,1.4, 0,-2.2
0, 1.4,0.2, 1.9,1.7, 0,-2.8
*MDF, MDF (DIN 919)
0, 0,0, 0.9,0.9, 0.9,-0.7
*HDF, HDF (DIN 919)
0, 0,0, 0.6,0.55, 0.7,-0.45
*METAL, Metal (ISO 128)
45, 0,0, 0,1.6
*PLASTIC, Plastik
45, 0,0, 0,2.2
135, 0,0, 0,2.2
*GENERIC, Diğer
45, 0,0, 0,3.5
"""
BUILT_IN = {"chipboard": "CHIPBOARD", "mdf": "MDF", "hdf": "HDF", "metal": "METAL", "plastic": "PLASTIC",
            "generic": "GENERIC"}
_SHIPPED = {p.name: p for p in parse(SHIPPED)}


def shipped(kind: str) -> Pattern | None:
    """The shipped pattern of a hatch kind (None: plywood, solid wood and glass are drawn by the painter)."""
    name = BUILT_IN.get(kind)
    return _SHIPPED.get(name) if name else None


def folder(data_dir: Path) -> Path:
    return Path(data_dir) / FOLDER


def own_patterns(data_dir: Path | None) -> dict[str, Pattern]:
    """The workshop's own patterns by name (every readable .pat file of the data folder's hatches)."""
    found: dict[str, Pattern] = {}
    if data_dir is None or not folder(data_dir).is_dir():
        return found
    for path in sorted(folder(data_dir).glob("*.pat")):
        try:
            for pattern in parse(path.read_text(encoding="utf-8", errors="replace")[:MAX_FILE]):
                found.setdefault(pattern.name, pattern)
        except (OSError, ValueError):
            continue
    return found


def import_file(data_dir: Path, source: Path) -> list[str]:
    """Copy a .pat file into the data folder (checked first); the names of its patterns."""
    source = Path(source)
    if source.suffix.lower() != ".pat":
        raise ValueError(tr("Choose an AutoCAD hatch file (.pat)."))
    if source.stat().st_size > MAX_FILE:
        raise ValueError(tr("The hatch file is too large."))
    text = source.read_text(encoding="utf-8", errors="replace")
    patterns = parse(text)
    target = folder(data_dir)
    target.mkdir(parents=True, exist_ok=True)
    (target / source.name).write_text(text, encoding="utf-8")
    return [p.name for p in patterns]


__all__ = ["BUILT_IN", "FOLDER", "Family", "OWN", "Pattern", "folder", "import_file", "own_patterns", "parse",
           "shipped"]
