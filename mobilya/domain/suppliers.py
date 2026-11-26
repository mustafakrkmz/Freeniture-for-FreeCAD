"""Supplier hardware libraries (stage F): concealed hinge systems and drawer runner systems.

Pure Python, shared with FreeCAD 3.11. A system is one maker's product line as its catalogue gives it:
the drilling it needs (cup depth and boring distance, the cup's screw or dowel pattern, the mounting
plate's holes; the runner's hole pattern on the carcass side and the drawer, the depth and width it needs),
its article numbers and the catalogue the values were read from (``Source``: document, edition, URL).

A cabinet keeps a **copy** of the system it was drawn with (``Cabinet.hinge_system`` /
``Cabinet.runner_system``), so a saved design drills the same everywhere, also without the library and
after a library update; ``newer`` tells when the library has other values for it. ``None`` (no system)
is Freeniture's own generic hardware, which stays the default so every output is unchanged.

The shipped libraries are ``mobilya/data/hardware/*.json`` (one file per maker, only values found in public
catalogues, never invented article numbers); a workshop adds its own suppliers in a library file of the
same format (``LIBRARY_FORMAT``), imported into its local catalogue (``materials.local.json``), which an
update never overwrites. Values a catalogue does not give are left out: Freeniture then uses its generic value
and the drilling notes say what to check.
"""
from dataclasses import asdict, dataclass, fields
from functools import lru_cache
import json
import math
from pathlib import Path
import re
from typing import Any, Iterable

from mobilya.i18n import tr

LIBRARY_FORMAT = "mobilya-hardware-library"
LIBRARY_VERSION = 1
LIBRARY_DIR = Path(__file__).resolve().parents[1] / "data" / "hardware"
KEY_PATTERN = re.compile(r"[a-z0-9]+(_[a-z0-9]+)+")
FITS = ("full", "half", "inset")
MOUNTS = ("side", "under", "box")
MOUNT_NAMES = {"side": "Side-mounted (ball-bearing)", "under": "Concealed under the drawer",
               "box": "Metal drawer box (metal sides)"}
KINDS = ("hinge", "runner")             # the kinds the catalogue window edits; "sliding" (October 2026) apart
CARRIERS = ("bottom", "top")
SLIDING_MOUNTINGS = ("inside", "front")     # the tracks between the sides | in front of the carcass (doors cover it)
SLIDING_DOORS = ("board", "frame")          # a board door with fittings screwed on | an aluminium-framed door
DOOR_HOLE_FACES = ("back", "bottom", "top")  # a fitting hole in the door's back face, its bottom or its top edge
MAX_TEXT = 200


def _text(value: Any, what: str, required: bool = True, limit: int = MAX_TEXT) -> str:
    if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
        raise ValueError(tr("Hardware library: {what} must be a text of up to {limit} characters.", what=what,
                            limit=limit))
    return value.strip()


def _size(value: Any, what: str, allow_zero: bool = False, signed: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) \
            or (value < 0 and not signed) or (value == 0 and not allow_zero):
        raise ValueError(tr("Hardware library: {what} must be a size in mm.", what=what))
    return float(value)


def _pair(value: Any, what: str, ordered: bool = False, open_low: bool = False) -> tuple[float, ...]:
    """Two sizes; ``open_low``: the first may be 0 (a document that gives only the largest)."""
    value = tuple(value or ())
    if not value:
        return ()
    if len(value) != 2:
        raise ValueError(tr("Hardware library: {what} must be two sizes in mm.", what=what))
    result = (_size(value[0], what, allow_zero=open_low), _size(value[1], what))
    if ordered and result[0] > result[1]:
        raise ValueError(tr("Hardware library: {what}: the smaller size comes first.", what=what))
    return result


def _tuple(value: Any) -> tuple:
    """JSON lists (also nested) as tuples, so a system can be part of a frozen, hashable cabinet."""
    if isinstance(value, (list, tuple)):
        return tuple(_tuple(v) for v in value)
    return value


@dataclass(frozen=True)
class Source:
    """Where the values come from: the catalogue or data sheet, its edition (date, number) and its address."""
    document: str
    edition: str = ""
    url: str = ""
    pages: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "document", _text(self.document, "source"))
        for name in ("edition", "url", "pages"):
            object.__setattr__(self, name, _text(getattr(self, name), name, required=False, limit=400))

    @property
    def text(self) -> str:
        parts = [self.document] + [p for p in (self.edition, self.pages) if p]
        return ", ".join(parts)


@dataclass(frozen=True)
class Article:
    """One article number of a system: a hinge for a fit and angle, a plate, a runner of a length."""
    code: str
    text: str = ""          # what it is, as the catalogue names it
    fit: str = ""           # hinge and plate: full | half | inset ("" = every fit)
    angle: int = 0          # hinge: opening angle (0 = every angle of the system)
    push: bool = False      # hinge without spring, for push to open
    length: float = 0.0     # runner: nominal length (0 = every length)
    spacing: float = 0.0    # mounting plate: its distance D (plate height above the 0 mm plate), mm

    def __post_init__(self) -> None:
        object.__setattr__(self, "code", _text(self.code, "article number", limit=60))
        object.__setattr__(self, "text", _text(self.text, "article text", required=False))
        if self.fit not in ("", *FITS):
            raise ValueError(tr("Hardware library: the fit of article {code} must be full, half or inset.",
                                code=self.code))
        if isinstance(self.angle, bool) or not isinstance(self.angle, int) or not 0 <= self.angle <= 180:
            raise ValueError(tr("Hardware library: the angle of article {code} must be 0–180°.", code=self.code))
        if not isinstance(self.push, bool):
            raise ValueError(tr("Hardware library: push is true or false."))
        object.__setattr__(self, "length", _size(self.length, "length", allow_zero=True))
        object.__setattr__(self, "spacing", _size(self.spacing, "spacing", allow_zero=True, signed=True))


def _articles(values: Any) -> tuple[Article, ...]:
    return tuple(a if isinstance(a, Article) else Article(**a) for a in (values or ()))


def _sources(values: Any) -> tuple[Source, ...]:
    result = tuple(s if isinstance(s, Source) else Source(**s) for s in (values or ()))
    return result


def _key(key: Any) -> str:
    if not isinstance(key, str) or not KEY_PATTERN.fullmatch(key) or len(key) > 60:
        raise ValueError(tr("Hardware library: the key {key} must be small letters, digits and underscores, e.g. "
                            "samet_master_48.", key=key))
    return key


@dataclass(frozen=True)
class HingeSystem:
    """A concealed (Ø35 cup) hinge line with its mounting plates.

    Drilling: the cup ``cup_diameter`` × ``cup_depth`` at ``cup_diameter/2 + B`` from the door edge. The boring
    distance B (cup rim to door edge) comes from the catalogue's overlay rule when it has one — overlay
    A = ``arms[fit]`` + B − D, D the mounting plate's distance (``plates[].spacing``), B within ``boring_range`` —
    so the hinge covers exactly the cabinet's overlay; else from ``boring`` per angle, else Freeniture's table. The
    cup's two screws or dowels ``fixing`` = (spacing along the edge, offset from the cup centre away from the
    edge, towards the middle of the door) with ``fixing_hole`` (Ø, depth) are drilled only when both are given
    (a screw-on hinge needs no holes). The plate's holes ``plate_holes`` = ((from the carcass front edge, up from
    the hinge height), …), ``plate_hole`` (Ø, depth); an inset door moves them back by the door thickness plus
    ``inset_back``.
    """
    key: str
    brand: str
    series: str
    angles: tuple = (110,)                  # opening angles the line has
    cup_diameter: float = 35.0
    cup_depth: float = 13.0
    boring: tuple = ()                      # ((angle, B), …) from the catalogue; () = the overlay rule or Freeniture's
    arms: tuple = ()                        # ((fit, base), …): overlay = base + B − D (the catalogue's rule)
    boring_range: tuple = ()                # (min, max) boring distance B the hinge takes
    fixing: tuple = ()                      # (spacing, offset) of the cup's screws/dowels, e.g. (45, 9.5)
    fixing_hole: tuple = ()                 # (Ø, depth) of those holes; () = screwed on without holes
    plate_holes: tuple = ((37.0, -16.0), (37.0, 16.0))   # ((from the front edge, up from the hinge), …)
    plate_hole: tuple = (5.0, 12.0)         # (Ø, depth) of the plate's holes in the carcass side
    inset_back: float = 0.0                 # inset doors: the plate further back than the door thickness
    door_thickness: tuple = ()              # (min, max) door thickness the hinge takes
    articles: tuple = ()                    # Article per fit (and angle, push)
    plates: tuple = ()                      # Article of the mounting plate (per fit or for every fit)
    sources: tuple = ()
    note: str = ""                          # what the workshop should check (the user's own text, or English)
    name: str = ""                          # shown name; brand + series when empty

    def __post_init__(self) -> None:
        _key(self.key)
        for name in ("brand", "series"):
            object.__setattr__(self, name, _text(getattr(self, name), name))
        object.__setattr__(self, "note", _text(self.note, "note", required=False, limit=600))
        object.__setattr__(self, "name", _text(self.name, "name", required=False))
        angles = _tuple(self.angles)
        if not angles or any(isinstance(a, bool) or not isinstance(a, int) or not 60 <= a <= 180 for a in angles):
            raise ValueError(tr("Hardware library: {key} needs its opening angles (60–180°).", key=self.key))
        object.__setattr__(self, "angles", tuple(sorted(set(angles))))
        object.__setattr__(self, "cup_diameter", _size(self.cup_diameter, "cup_diameter"))
        object.__setattr__(self, "cup_depth", _size(self.cup_depth, "cup_depth"))
        boring = _tuple(self.boring)
        if any(len(b) != 2 or b[0] not in self.angles for b in boring):
            raise ValueError(tr("Hardware library: {key}: give the boring distance as (angle, mm) for its angles.",
                                key=self.key))
        object.__setattr__(self, "boring", tuple((int(a), _size(k, "boring", allow_zero=True)) for a, k in boring))
        arms = _tuple(self.arms)
        if any(len(a) != 2 or a[0] not in FITS for a in arms):
            raise ValueError(tr("Hardware library: {key}: give the overlay rule as (fit, mm) for full, half and "
                                "inset.", key=self.key))
        object.__setattr__(self, "arms", tuple((fit, _size(base, "arms", signed=True)) for fit, base in arms))
        object.__setattr__(self, "boring_range", _pair(self.boring_range, "boring_range", ordered=True))
        if self.arms and not self.boring_range:
            raise ValueError(tr("Hardware library: {key}: the overlay rule needs the boring distance range.",
                                key=self.key))
        object.__setattr__(self, "fixing", _pair(self.fixing, "fixing"))
        object.__setattr__(self, "fixing_hole", _pair(self.fixing_hole, "fixing_hole"))
        holes = _tuple(self.plate_holes)
        if not holes or any(len(h) != 2 for h in holes):
            raise ValueError(tr("Hardware library: {key}: give the plate holes as (from the front edge, up).",
                                key=self.key))
        object.__setattr__(self, "plate_holes", tuple((_size(y, "plate_holes"), _size(z, "plate_holes", True, True))
                                                      for y, z in holes))
        object.__setattr__(self, "plate_hole", _pair(self.plate_hole, "plate_hole") or (5.0, 12.0))
        object.__setattr__(self, "inset_back", _size(self.inset_back, "inset_back", allow_zero=True))
        object.__setattr__(self, "door_thickness", _pair(self.door_thickness, "door_thickness", ordered=True))
        object.__setattr__(self, "articles", _articles(self.articles))
        object.__setattr__(self, "plates", _articles(self.plates))
        object.__setattr__(self, "sources", _sources(self.sources))

    kind = "hinge"

    @property
    def title(self) -> str:
        return self.name or f"{self.brand} {self.series}"

    def cup_distance(self, angle: int) -> float | None:
        """Boring distance K for an opening angle as the catalogue gives it (None: not given)."""
        return next((k for a, k in self.boring if a == angle), None)

    def article(self, fit: str, angle: int, push: bool = False) -> Article | None:
        """The hinge to order for a front fit and angle (a push-to-open hinge when there is one)."""
        candidates = [a for a in self.articles if a.fit in ("", fit) and a.angle in (0, angle)]
        exact = [a for a in candidates if a.push == push]
        return (exact or ([a for a in candidates if not a.push] if push else []) or [None])[0]

    def plate(self, fit: str, spacing: float | None = None) -> Article | None:
        """The mounting plate for a fit (and plate distance D when the overlay rule chose one); None when the
        catalogue offers several and none was chosen."""
        found = [a for a in self.plates if a.fit in ("", fit)]
        if spacing is not None:
            found = [a for a in found if abs(a.spacing - spacing) < 1e-6]
            return found[0] if found else None
        return found[0] if len(found) == 1 else None

    def plate_codes(self, fit: str) -> list[Article]:
        return [a for a in self.plates if a.fit in ("", fit)]

    def spacings(self, fit: str) -> tuple[float, ...]:
        """The plate distances D on offer for a fit, smallest first (0 mm without plate articles)."""
        values = sorted({a.spacing for a in self.plates if a.fit in ("", fit)})
        return tuple(values) or (0.0,)

    def base(self, fit: str) -> float | None:
        return next((b for f, b in self.arms if f == fit), None)

    def to_json(self) -> dict[str, Any]:
        return _plain(asdict(self))

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> "HingeSystem":
        return _build(cls, data)


def _code(pattern: Any, what: str) -> str:
    """An article number pattern: digits, ``{t}`` (the board's thickness digit), ``{n}`` (the length's) and ``{c}``
    (the colour's), as the catalogue builds its numbers."""
    text = _text(pattern, what, required=False, limit=60)
    if text and not re.fullmatch(r"[0-9A-Za-z.\-]*(\{[tnc]\}[0-9A-Za-z.\-]*)*", text):
        raise ValueError(tr("Hardware library: {what}: an article number with {{t}}, {{n}} or {{c}} where the catalogue "
                            "puts the thickness, the length or the colour.", what=what))
    return text


@dataclass(frozen=True)
class BoxHeight:
    """One height of a metal drawer box (November 2026), as its maker offers it: its sides' height over the runner's
    underside, the wooden back's height (standing on the bottom), the heights of the gallery rail holes in the front
    over the runner's underside, the sets of gallery rails a drawer takes and the article numbers of its back holders
    by board thickness ((16, code), …)."""
    key: str
    name: str
    side: float
    back: float
    gallery: tuple = ()
    holders: tuple = ()
    gallery_sets: int = 0

    def __post_init__(self) -> None:
        if not isinstance(self.key, str) or not re.fullmatch(r"[a-z0-9_]{1,30}", self.key):
            raise ValueError(tr("Hardware library: a box height's key is small letters, digits and underscores."))
        object.__setattr__(self, "name", _text(self.name, "box height name"))
        object.__setattr__(self, "side", _size(self.side, "side"))
        object.__setattr__(self, "back", _size(self.back, "back"))
        object.__setattr__(self, "gallery", tuple(_size(v, "gallery") for v in _tuple(self.gallery)))
        holders = []
        for row in _tuple(self.holders):
            if len(row) != 2:
                raise ValueError(tr("Hardware library: a back holder is (board thickness, article number)."))
            holders.append((_size(row[0], "holders"), _code(row[1], "holders")))
        object.__setattr__(self, "holders", tuple(holders))
        if isinstance(self.gallery_sets, bool) or not isinstance(self.gallery_sets, int) or self.gallery_sets < 0:
            raise ValueError(tr("Hardware library: gallery_sets is a whole number."))

    def holder(self, thickness: float) -> str:
        return next((code for t, code in self.holders if abs(t - thickness) < 1e-6), "")


@dataclass(frozen=True)
class BoxSystem:
    """A metal drawer box (November 2026): the drawer's sides are the maker's metal sides with the runners in them;
    the workshop cuts the bottom and the back and fits its own front.

    Every height is over the runner's underside (the carcass bottom's top for the lowest drawer). Widths are from
    the clear inside width W of the bay, lengths from the runner's nominal length NL: the bottom (W − ``bottom_width``)
    × (NL − ``bottom_length``), its underside ``bottom_z`` up; the back W − ``back_width`` wide, standing on the bottom
    at its rear end; each metal side (with its runner) takes ``side_width``. Holes: the carcass screws
    ``carcass_row`` up at the runner's ``carcass_holes`` (and ``heavy_holes`` for the heavy load); in the front's
    back face the connection holes ``front_holes`` up, W − ``front_spacing`` apart (``front_hole``: Ø, depth), the
    gallery rail holes W − ``gallery_spacing`` apart (``gallery_hole``); in the back's rear face the holder screws
    ``back_holes`` over the bottom's top, ``back_hole_in`` from its ends (``back_hole``). A drawer ``stabiliser_from``
    wide or wider takes the maker's front stabiliser (an article; its holes are marked with it). Article numbers: the
    basic package by load (``packages``: ((kg, from length, pattern), …)) and the gallery rails (``gallery_code``),
    with the digits of ``thickness_codes``, ``colours`` and the length's place in the runner's lengths."""
    side_width: float
    bottom_width: float
    bottom_length: float
    bottom_z: float
    back_width: float
    heights: tuple
    thickness: tuple = (16.0, 18.0)
    carcass_row: float = 32.0
    heavy_holes: tuple = ()
    front_holes: tuple = ()
    front_spacing: float = 0.0
    front_hole: tuple = (2.0, 10.0)
    gallery_spacing: float = 0.0
    gallery_hole: tuple = (10.0, 12.0)
    back_holes: tuple = ()
    back_hole_in: float = 0.0
    back_hole: tuple = (2.0, 10.0)
    min_room: float = 3.0                   # free height over the sides, up to the next drawer or board
    stabiliser_from: float = 0.0
    stabiliser: str = ""
    packages: tuple = ()
    gallery_code: str = ""
    thickness_codes: tuple = ()
    colours: tuple = ()                     # ((key, name, digit, "#rrggbb"), …)

    def __post_init__(self) -> None:
        for name in ("side_width", "bottom_width", "back_width"):
            object.__setattr__(self, name, _size(getattr(self, name), name))
        for name in ("bottom_length", "bottom_z", "carcass_row", "front_spacing", "gallery_spacing", "back_hole_in",
                     "min_room", "stabiliser_from"):
            object.__setattr__(self, name, _size(getattr(self, name), name, allow_zero=True))
        heights = tuple(h if isinstance(h, BoxHeight) else BoxHeight(**h) for h in (self.heights or ()))
        if not heights:
            raise ValueError(tr("Hardware library: a metal drawer box needs its heights."))
        object.__setattr__(self, "heights", heights)
        object.__setattr__(self, "thickness", tuple(sorted({_size(v, "thickness") for v in _tuple(self.thickness)})))
        for name in ("front_holes", "back_holes"):
            object.__setattr__(self, name, tuple(_size(v, name) for v in _tuple(getattr(self, name))))
        for name in ("front_hole", "gallery_hole", "back_hole"):
            object.__setattr__(self, name, _pair(getattr(self, name), name))
        table = _tuple(self.heavy_holes)
        if any(len(row) != 2 or not row[1] for row in table):
            raise ValueError(tr("Hardware library: give the holes as (length, (positions…))."))
        object.__setattr__(self, "heavy_holes", tuple((_size(length, "heavy_holes"),
                                                       tuple(_size(y, "heavy_holes") for y in ys))
                                                      for length, ys in table))
        object.__setattr__(self, "stabiliser", _text(self.stabiliser, "stabiliser", required=False))
        packages = []
        for row in _tuple(self.packages):
            if len(row) != 3:
                raise ValueError(tr("Hardware library: a package is (load in kg, from length, article number)."))
            packages.append((_size(row[0], "packages"), _size(row[1], "packages", allow_zero=True),
                             _code(row[2], "packages")))
        object.__setattr__(self, "packages", tuple(packages))
        object.__setattr__(self, "gallery_code", _code(self.gallery_code, "gallery_code"))
        codes = []
        for row in _tuple(self.thickness_codes):
            if len(row) != 2:
                raise ValueError(tr("Hardware library: a thickness code is (thickness, digit)."))
            codes.append((_size(row[0], "thickness_codes"), _text(str(row[1]), "thickness_codes", limit=4)))
        object.__setattr__(self, "thickness_codes", tuple(codes))
        colours = []
        for row in _tuple(self.colours):
            if len(row) != 4 or not re.fullmatch(r"#[0-9a-fA-F]{6}", str(row[3])):
                raise ValueError(tr("Hardware library: a colour is (key, name, digit, #rrggbb)."))
            colours.append((_text(row[0], "colours", limit=30), _text(row[1], "colours"),
                            _text(str(row[2]), "colours", limit=4), str(row[3])))
        object.__setattr__(self, "colours", tuple(colours))

    def holes_for_heavy(self, length: float) -> tuple[float, ...]:
        """The heavy load's extra carcass screws for a length (from the front)."""
        return next((ys for value, ys in self.heavy_holes if abs(value - length) < 1e-6), ())

    def height(self, key: str) -> BoxHeight:
        """A height by its key; the lowest for "" or a key the system does not have."""
        return next((h for h in self.heights if h.key == key), self.heights[0])

    def loads(self) -> tuple[float, ...]:
        """The loads the packages are made for, lightest first."""
        return tuple(sorted({load for load, _, _ in self.packages})) or (0.0,)

    def package(self, load: float, length: float) -> tuple | None:
        """(load, from length, pattern) of the package for a load (the heaviest one up to it) and a length."""
        rows = sorted((row for row in self.packages if row[0] <= load + 1e-6 and length >= row[1] - 1e-6),
                      key=lambda row: row[0])
        return rows[-1] if rows else None

    def colour(self, key: str) -> tuple:
        """(key, name, digit, "#rrggbb") of a colour; the first for "" or an unknown key."""
        return next((c for c in self.colours if c[0] == key), self.colours[0] if self.colours else ("", "", "", ""))

    def thickness_digit(self, thickness: float) -> str:
        return next((d for t, d in self.thickness_codes if abs(t - thickness) < 1e-6), "")

    def fill(self, pattern: str, thickness: float, length_digit: str, colour: str) -> str:
        """An article number from its pattern; "" when a digit it needs is not known."""
        values = {"t": self.thickness_digit(thickness), "n": length_digit, "c": self.colour(colour)[2]}
        if not pattern or any(f"{{{k}}}" in pattern and not v for k, v in values.items()):
            return ""
        return pattern.format(**values)

    def to_json(self) -> dict[str, Any]:
        return _plain(asdict(self))

    @classmethod
    def from_json(cls, data: Any) -> "BoxSystem":
        if isinstance(data, BoxSystem):
            return data
        if not isinstance(data, dict):
            raise ValueError(tr("Hardware library: the metal drawer box is a JSON object."))
        known = {f.name for f in fields(cls)}
        unknown = sorted(set(data) - known)
        if unknown:
            raise ValueError(tr("Hardware library: unknown fields {names}.", names=", ".join(unknown)))
        values = {k: (_tuple(v) if k != "heights" else v) for k, v in data.items()}
        values["heights"] = tuple(BoxHeight(**{k: _tuple(v) for k, v in h.items()}) if isinstance(h, dict) else h
                                  for h in (data.get("heights") or ()))
        try:
            return cls(**values)
        except TypeError as exc:
            raise ValueError(tr("Hardware library: the metal drawer box is incomplete.")) from exc


@dataclass(frozen=True)
class RunnerSystem:
    """A drawer runner line: side-mounted (ball-bearing, on the drawer sides) or concealed under the drawer.

    Width: ``play`` is what the catalogue subtracts from the clear inside width — for a side-mounted runner
    the drawer box's outside width (inside − play), for a concealed runner its inside width (inside − play;
    the box sides are added). Depth: the inside depth must be at least ``length + depth_extra``; the drawer box
    is ``length + box_length`` long. Holes: ``carcass_holes`` per length are the screw positions from the
    carcass front edge (the runner's setback included), ``hole_height`` above the drawer box underside;
    without them Freeniture's 32 mm pattern is used. A concealed runner's drawer gets the rear holes
    ``rear_hole`` = (Ø, in from the side's outer face, up from its lower edge, depth) in the end of each side —
    or, ``rear_hole_in`` "back", in the rear face of the drawer back (Ø, in from the side's inner face, up from the
    drawer bottom's underside, depth) — and its bottom sits ``bottom_recess`` above the sides' lower edges.
    """
    key: str
    brand: str
    series: str
    mount: str = "side"
    lengths: tuple = ()
    depth_extra: float = 10.0
    play: float = 25.0
    box_length: float = 0.0
    setback: float = 0.0
    carcass_holes: tuple = ()               # ((length, (y1, y2, …)), …) from the carcass front edge
    drawer_holes: tuple = ()                # side-mounted: ((length, (y…)), …) on the drawer side from its front
    hole_height: float = 0.0                # 0 = Freeniture's (35 mm above the box underside, at most half the box)
    pilot: tuple = (3.0, 10.0)
    rear_hole: tuple = ()                   # concealed: (Ø, from the outer face, height, depth)
    rear_hole_in: str = "side"              # the rear hook's hole in the end of each side, or in the drawer back
    bottom_recess: float = 0.0              # concealed: the drawer bottom this far above the sides' lower edges
    max_side: float = 0.0                   # thickest drawer side the runner takes (0 = any)
    load: float = 0.0                       # kg
    articles: tuple = ()                    # Article per length
    sources: tuple = ()
    note: str = ""
    name: str = ""
    box: Any = None                         # November 2026: a metal drawer box (``BoxSystem``), mount "box"

    def __post_init__(self) -> None:
        _key(self.key)
        for name in ("brand", "series"):
            object.__setattr__(self, name, _text(getattr(self, name), name))
        object.__setattr__(self, "note", _text(self.note, "note", required=False, limit=1000))
        object.__setattr__(self, "name", _text(self.name, "name", required=False))
        if self.mount not in MOUNTS:
            raise ValueError(tr("Hardware library: {key} is side-mounted or concealed under the drawer.",
                                key=self.key))
        lengths = tuple(sorted({_size(v, "lengths") for v in _tuple(self.lengths)}))
        if not lengths:
            raise ValueError(tr("Hardware library: {key} needs its nominal lengths.", key=self.key))
        object.__setattr__(self, "lengths", lengths)
        object.__setattr__(self, "depth_extra", _size(self.depth_extra, "depth_extra", allow_zero=True))
        object.__setattr__(self, "play", _size(self.play, "play", allow_zero=True))
        object.__setattr__(self, "box_length", _size(self.box_length, "box_length", allow_zero=True, signed=True))
        for name in ("setback", "hole_height", "bottom_recess", "max_side", "load"):
            object.__setattr__(self, name, _size(getattr(self, name), name, allow_zero=True))
        for name in ("carcass_holes", "drawer_holes"):
            table = _tuple(getattr(self, name))
            if any(len(row) != 2 or not row[1] for row in table):
                raise ValueError(tr("Hardware library: {key}: give the holes as (length, (positions…)).",
                                    key=self.key))
            object.__setattr__(self, name, tuple((_size(length, name), tuple(_size(y, name) for y in ys))
                                                 for length, ys in table))
        object.__setattr__(self, "pilot", _pair(self.pilot, "pilot") or (3.0, 10.0))
        rear = _tuple(self.rear_hole)
        if rear and len(rear) != 4:
            raise ValueError(tr("Hardware library: {key}: the rear hole is (Ø, from the outer face, height, depth).",
                                key=self.key))
        object.__setattr__(self, "rear_hole", tuple(_size(v, "rear_hole") for v in rear))
        if self.rear_hole_in not in ("side", "back"):
            raise ValueError(tr("Hardware library: {key}: the rear hole is in the drawer sides or in the drawer back.",
                                key=self.key))
        object.__setattr__(self, "articles", _articles(self.articles))
        object.__setattr__(self, "sources", _sources(self.sources))
        if self.mount == "box":
            if self.box is None:
                raise ValueError(tr("Hardware library: {key} is a metal drawer box: give its box.", key=self.key))
            object.__setattr__(self, "box", BoxSystem.from_json(self.box))
        elif self.box is not None:
            raise ValueError(tr("Hardware library: {key}: only a metal drawer box (mount box) has a box.",
                                key=self.key))

    kind = "runner"

    @property
    def title(self) -> str:
        return self.name or f"{self.brand} {self.series}"

    def fitting_length(self, inside_depth: float) -> float:
        """The longest nominal length for this inside depth (0 when none fits)."""
        fitting = [length for length in self.lengths if length + self.depth_extra <= inside_depth + 1e-9]
        return fitting[-1] if fitting else 0.0

    def side_clearance(self, box_side: float) -> float:
        """Room between the carcass and the drawer box side, on each side."""
        if self.mount == "box":         # the metal sides take the runners: they stand against the carcass
            return 0.0
        if self.mount == "side":
            return self.play / 2
        return (self.play - 2 * box_side) / 2

    def holes_for(self, length: float, table: str = "carcass_holes") -> tuple[float, ...]:
        return next((ys for value, ys in getattr(self, table) if abs(value - length) < 1e-6), ())

    def article(self, length: float) -> Article | None:
        return next((a for a in self.articles if abs(a.length - length) < 1e-6),
                    next((a for a in self.articles if not a.length), None))

    def length_digit(self, length: float) -> str:
        """The length's place in the runner's lengths (1 = the shortest), as a catalogue numbers them."""
        index = next((i for i, v in enumerate(self.lengths) if abs(v - length) < 1e-6), None)
        return str(index + 1) if index is not None and index < 9 else ""

    def to_json(self) -> dict[str, Any]:
        return _plain(asdict(self))

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> "RunnerSystem":
        return _build(cls, data)


@dataclass(frozen=True)
class SlidingSystem:
    """A sliding door system (October 2026) as its maker's planning document gives it.

    Door sizes: height = the clear inside height (the bottom's top face to the top's underside) − ``height_deduction``,
    the door ``bottom_gap`` above the bottom; width = (clear width + (n − 1) · ``overlap``) / n. The double track takes
    ``track_depth`` of the carcass depth behind its front, the front door's face ``setback`` behind the front, the
    rear door ``pitch`` behind the front one. ``door_holes``: the fittings' screw or dowel holes in every door, each
    (what, at "bottom" | "top", face "back" | "bottom" | "top", in from the door's side edge, in from the bottom/top
    edge — or, in an edge, in from the back face —, Ø, depth), at both side edges. A value the document does not
    give is 0 or empty: the cabinet then uses Freeniture's generic value and says so. ``mounting`` "front" and
    ``coplanar`` systems are kept in the library but not built yet (the cabinet says so).
    """
    key: str
    brand: str
    series: str
    carrier: str = "bottom"
    mounting: str = "inside"
    coplanar: bool = False
    door: str = "board"
    thickness: tuple = ()                   # (min, max) door thickness, mm
    tracks: int = 2
    track_depth: float = 0.0
    setback: float = 0.0
    pitch: float = 0.0
    height_deduction: float = 0.0
    height_reference: str = "clear"         # clear: the clear inside height | outside: over the top and the bottom
    bottom_gap: float = 0.0
    overlap: float = 0.0
    side_gap: float = 0.0                   # between the outer doors and the sides, each side
    width: tuple = ()                       # (min, max) door width, mm
    max_height: float = 0.0
    max_weight: float = 0.0                 # kg per door
    track_height: tuple = ()                # (top track, bottom track) heights for the model, mm
    door_holes: tuple = ()
    door_grooves: tuple = ()                # (edge "bottom" | "top", width, depth) along the whole door, centred
    track_screw_pitch: float = 0.0
    soft_close: bool = False                # the system has soft-close dampers
    articles: tuple = ()
    sources: tuple = ()
    note: str = ""
    name: str = ""

    def __post_init__(self) -> None:
        _key(self.key)
        for name in ("brand", "series"):
            object.__setattr__(self, name, _text(getattr(self, name), name))
        object.__setattr__(self, "note", _text(self.note, "note", required=False, limit=1000))
        object.__setattr__(self, "name", _text(self.name, "name", required=False))
        if self.carrier not in CARRIERS or self.mounting not in SLIDING_MOUNTINGS or self.door not in SLIDING_DOORS:
            raise ValueError(tr("Hardware library: {key}: carrier bottom | top, mounting inside | front, door board | "
                                "frame.", key=self.key))
        if not isinstance(self.coplanar, bool) or not isinstance(self.soft_close, bool):
            raise ValueError(tr("Hardware library: {key}: coplanar and soft_close are true or false.", key=self.key))
        if isinstance(self.tracks, bool) or self.tracks not in (1, 2, 3):
            raise ValueError(tr("Hardware library: {key}: 1, 2 or 3 tracks.", key=self.key))
        if self.height_reference not in ("clear", "outside"):
            raise ValueError(tr("Hardware library: {key}: the door height is from the clear inside height or the "
                                "outside of the top and the bottom.", key=self.key))
        grooves = []
        for row in _tuple(self.door_grooves):
            if len(row) != 3 or row[0] not in ("bottom", "top"):
                raise ValueError(tr("Hardware library: {key}: a door groove is (bottom | top, width, depth).",
                                    key=self.key))
            grooves.append((row[0], _size(row[1], "door groove"), _size(row[2], "door groove")))
        object.__setattr__(self, "door_grooves", tuple(grooves))
        for name in ("track_depth", "setback", "pitch", "height_deduction", "bottom_gap", "overlap", "side_gap",
                     "max_height", "max_weight", "track_screw_pitch"):
            object.__setattr__(self, name, _size(getattr(self, name), name, allow_zero=True))
        object.__setattr__(self, "thickness", _pair(self.thickness, "thickness", ordered=True))
        object.__setattr__(self, "width", _pair(self.width, "width", ordered=True, open_low=True))
        object.__setattr__(self, "track_height", _pair(self.track_height, "track_height"))
        holes = []
        for row in _tuple(self.door_holes):
            if len(row) != 7 or row[1] not in ("bottom", "top") or row[2] not in DOOR_HOLE_FACES:
                raise ValueError(tr("Hardware library: {key}: a door hole is (what, bottom | top, back | bottom | top, "
                                    "from the side edge, from the bottom/top edge or the back face, Ø, depth).",
                                    key=self.key))
            holes.append((_text(row[0], "door hole"), row[1], row[2], _size(row[3], "door hole", True),
                          _size(row[4], "door hole", True), _size(row[5], "door hole"), _size(row[6], "door hole")))
        object.__setattr__(self, "door_holes", tuple(holes))
        object.__setattr__(self, "articles", _articles(self.articles))
        object.__setattr__(self, "sources", _sources(self.sources))

    kind = "sliding"

    @property
    def title(self) -> str:
        return self.name or f"{self.brand} {self.series}"

    @property
    def buildable(self) -> str:
        """"" when Freeniture builds this system; else why not yet."""
        if self.mounting != "inside":
            return tr("{system} runs in front of the carcass; Freeniture builds sliding doors between the sides only "
                      "for now.", system=self.title)
        if self.coplanar:
            return tr("{system} closes its doors in one plane; Freeniture does not build coplanar systems yet.",
                      system=self.title)
        if self.door != "board":
            return tr("{system} is for aluminium-framed doors; Freeniture builds board doors only for now.",
                      system=self.title)
        return ""

    def missing(self) -> list[str]:
        """What its document does not give (Freeniture's generic value is used for it), in words."""
        found = []
        for name, words in (("height_deduction", tr("the door height")), ("overlap", tr("the overlap")),
                            ("track_depth", tr("the track depth")),
                            ("pitch", tr("the distance between the door planes")),
                            ("setback", tr("where the front door stands")), ("max_weight", tr("the maximum weight")),
                            ("width", tr("the door width range"))):
            if not getattr(self, name):
                found.append(words)
        if not self.door_holes and not self.door_grooves:
            found.append(tr("the fittings' holes in the doors"))
        return found

    def to_json(self) -> dict[str, Any]:
        return _plain(asdict(self))

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> "SlidingSystem":
        return _build(cls, data)


SYSTEM_TYPES = {"hinge": HingeSystem, "runner": RunnerSystem, "sliding": SlidingSystem}


@dataclass(frozen=True)
class HingeSetting:
    """How a hinge system is set for a cabinet: boring distance B, plate distance D and the plate, or a problem."""
    boring: float
    spacing: float | None = None        # None: the catalogue gives no overlay rule (the workshop picks the plate)
    plate: Article | None = None
    rule: bool = False                  # B and D come from the catalogue's overlay rule
    problem: str = ""                   # the overlay cannot be reached within the boring range


def hinge_setting(system: HingeSystem, fit: str, overlay: float, angle: int, fallback: float) -> HingeSetting:
    """B and D for the cabinet's overlay (``Cabinet.overlay``); ``fallback`` is Freeniture's B for the angle.

    The smallest plate distance whose boring distance lies in the catalogue's range wins (most workshops keep
    0 mm plates); B is rounded to 0.1 mm, what a drilling machine's stop is set to."""
    base = system.base(fit)
    if base is not None:
        low, high = system.boring_range
        best = None
        for spacing in system.spacings(fit):
            boring = round(overlay - base + spacing, 1)
            if low - 1e-9 <= boring <= high + 1e-9:
                return HingeSetting(boring, spacing, system.plate(fit, spacing), True)
            miss = low - boring if boring < low else boring - high
            if best is None or miss < best[0]:
                best = (miss, spacing, min(max(boring, low), high))
        _, spacing, boring = best
        return HingeSetting(boring, spacing, system.plate(fit, spacing), True, tr(
            "{hinge}: no plate of the catalogue gives the {overlay} mm overlay with a boring distance of {low}–{high} "
            "mm; check the front gap or choose another hinge.", hinge=system.title, overlay=f"{overlay:g}",
            low=f"{low:g}", high=f"{high:g}"))
    given = system.cup_distance(angle)
    return HingeSetting(given if given is not None else fallback, None, system.plate(fit))


def _plain(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    return value


def _build(cls: type, data: dict[str, Any]):
    if not isinstance(data, dict):
        raise ValueError(tr("Hardware library: every system is a JSON object."))
    known = {f.name for f in fields(cls)}
    unknown = sorted(set(data) - known)
    if unknown:
        raise ValueError(tr("Hardware library: unknown fields {names}.", names=", ".join(unknown)))
    values = dict(data)
    for name in ("articles", "plates"):
        if name in values:
            values[name] = tuple(Article(**a) if isinstance(a, dict) else a for a in values[name] or ())
    if "sources" in values:
        values["sources"] = tuple(Source(**s) if isinstance(s, dict) else s for s in values["sources"] or ())
    if values.get("box") is not None:           # November 2026: a metal drawer box
        values["box"] = BoxSystem.from_json(values["box"])
    try:
        return cls(**{k: _tuple(v) if k not in ("articles", "plates", "sources", "box") else v
                      for k, v in values.items()})
    except TypeError as exc:
        raise ValueError(tr("Hardware library: {key} is incomplete.", key=data.get("key", "?"))) from exc


def system_from(value: Any, kind: str):
    """A cabinet field's value as a system: None/"" (generic), a system, its JSON object or a shipped key."""
    cls = SYSTEM_TYPES[kind]
    if value is None or value == "" or value == {}:
        return None
    if isinstance(value, cls):
        return value
    if isinstance(value, dict):
        return cls.from_json(value)
    if isinstance(value, str):
        text = value.strip()
        if text.startswith("{"):
            try:
                return cls.from_json(json.loads(text))
            except json.JSONDecodeError as exc:
                raise ValueError(tr("The stored hardware system cannot be read.")) from exc
        found = shipped(kind).get(text)
        if found is None:
            raise ValueError(tr("Unknown hardware system: {key}. Choose one from the hardware library.", key=text))
        return found
    raise ValueError(tr("A hardware system is a library key or its JSON object."))


def native_text(system: Any) -> str:
    """The copy kept in the FreeCAD file: compact JSON ("" = Freeniture's generic hardware)."""
    if system is None:
        return ""
    return json.dumps(system.to_json(), ensure_ascii=False, sort_keys=True, separators=(",", ":"))


# --- library files ------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Library:
    """The contents of one library file: its maker's name, sources and systems."""
    name: str
    hinges: tuple = ()
    runners: tuple = ()
    sources: tuple = ()
    note: str = ""
    sliding: tuple = ()                     # October 2026: sliding door systems

    def systems(self, kind: str) -> tuple:
        return {"hinge": self.hinges, "runner": self.runners, "sliding": self.sliding}[kind]

    def to_json(self) -> dict[str, Any]:
        data = {"format": LIBRARY_FORMAT, "version": LIBRARY_VERSION, "name": self.name, "note": self.note,
                "sources": [_plain(asdict(s)) for s in self.sources],
                "hinges": [h.to_json() for h in self.hinges], "runners": [r.to_json() for r in self.runners]}
        if self.sliding:
            data["sliding"] = [s.to_json() for s in self.sliding]
        return data


def read_library(data: Any) -> Library:
    """A library from its JSON; anything wrong is refused with the reason (nothing is half read)."""
    if not isinstance(data, dict) or data.get("format") != LIBRARY_FORMAT:
        raise ValueError(tr("This is not a Freeniture hardware library file (format {format}).", format=LIBRARY_FORMAT))
    if not isinstance(data.get("version"), int) or data["version"] > LIBRARY_VERSION:
        raise ValueError(tr("The hardware library was made by a newer Freeniture; update Freeniture to read it."))
    hinges = tuple(HingeSystem.from_json(item) for item in data.get("hinges") or ())
    runners = tuple(RunnerSystem.from_json(item) for item in data.get("runners") or ())
    sliding = tuple(SlidingSystem.from_json(item) for item in data.get("sliding") or ())
    keys = [s.key for s in hinges] + [s.key for s in runners] + [s.key for s in sliding]
    doubled = sorted({k for k in keys if keys.count(k) > 1})
    if doubled:
        raise ValueError(tr("Hardware library: the key {key} is used twice.", key=doubled[0]))
    return Library(_text(data.get("name", ""), "name"), hinges, runners, _sources(data.get("sources")),
                   _text(data.get("note", ""), "note", required=False, limit=2000), sliding)


def load_library(path: Path) -> Library:
    try:
        return read_library(json.loads(path.read_text(encoding="utf-8")))
    except json.JSONDecodeError as exc:
        raise ValueError(tr("The hardware library is not valid JSON.")) from exc


@lru_cache(maxsize=1)
def shipped_libraries() -> tuple[Library, ...]:
    """The libraries that come with Freeniture (read once)."""
    return tuple(load_library(path) for path in sorted(LIBRARY_DIR.glob("*.json")))


def shipped(kind: str) -> dict[str, Any]:
    return {s.key: s for library in shipped_libraries() for s in library.systems(kind)}


def merge(base: Iterable[Any], local: Iterable[Any]) -> list[Any]:
    """Shipped systems with the user's own: a local system replaces the shipped one with the same key."""
    merged = {s.key: s for s in base}
    for system in local:
        merged[system.key] = system
    return list(merged.values())


def find(systems: Iterable[Any], key: str):
    return next((s for s in systems if s.key == key), None)


def newer(system: Any, systems: Iterable[Any]) -> Any:
    """The library's version of a cabinet's copy when its values differ (None: the same, or not in the library)."""
    if system is None:
        return None
    current = find(systems, system.key)
    return current if current is not None and current != system else None


def own_key(systems: Iterable[Any], brand: str, kind: str) -> str:
    """A new, unused key for the user's own system: ``<brand>_own_hinge_1``…"""
    stem = re.sub(r"[^a-z0-9]+", "_", brand.casefold()).strip("_") or "own"
    keys = {s.key for s in systems}
    number = 1
    while f"{stem}_own_{kind}_{number}" in keys:
        number += 1
    return f"{stem}_own_{kind}_{number}"


def article_key(brand: str, code: str) -> str:
    """Price key of an article (hardware prices are kept by it): ``samet:10100412Y``."""
    return f"{re.sub(r'[^a-z0-9]+', '_', brand.casefold()).strip('_')}:{code}"


def mount_name(mount: str) -> str:
    return tr(MOUNT_NAMES[mount])


def sources_text(system: Any) -> str:
    return "; ".join(s.text for s in system.sources)


__all__ = ["Article", "BoxHeight", "BoxSystem", "HingeSetting", "HingeSystem", "Library", "RunnerSystem", "SlidingSystem", "Source", "article_key", "find",
           "hinge_setting", "load_library", "merge", "native_text", "newer", "own_key", "read_library", "shipped",
           "shipped_libraries", "system_from"]
