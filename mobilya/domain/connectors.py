"""Own connectors (October 2026): a carcass connector the workshop describes itself, as the holes one piece needs.

Most carcass connectors are a few holes in three places, the same at every joint:

- **face**: in the large face of the jointed board (where a cam housing goes), ``from_end`` mm from the joint (the
  face of the board it meets);
- **edge**: in the end edge of the jointed board (a bolt channel, a dowel), ``off_centre`` mm from the middle of its
  thickness (+ towards the face side);
- **host**: in the face of the board it meets, ``off_centre`` the same way.

Every hole has a diameter, a depth (0: through; face and host only) and a ``shift`` along the joint from the
connector's point, + towards the middle of the joint (a dowel beside a cam lock: +32). The pattern is written once and
mirrored at both ends of a board. How many connectors go into a joint and where is the hole template's (a rule for
``own:<key>``) or, without one, Freeniture's rule with this connector's largest ``spacing`` and ``end`` distance.

A connector also lists what one piece is made of (``parts``: name, count, article, price), which goes into the
hardware list and the price. A cabinet keeps a **copy** of its connector (``Cabinet.own_connector``, a short JSON text),
like its hinge system, so a project opens the same everywhere. Freeniture's own connectors are shown in the same words
(``builtin``) as a start: a copy of one is the workshop's to change. Pure Python: no FreeCAD, no Qt.
"""
from dataclasses import dataclass, field, replace
from functools import lru_cache
import json
import math
import re
from typing import Any

from mobilya.i18n import tr

FORMAT = "mobilya-connectors"
VERSION = 1
OWN = "own"                      # Cabinet.connector of a cabinet with its own connector
SURFACES = ("face", "edge", "host")
MAX_HOLES = 16
MAX_PARTS = 8
MAX_NAME = 60
MAX_TEXT = 6000
DIAMETER_RANGE = (1.0, 40.0)
DEPTH_RANGE = (0.0, 80.0)        # 0: through (face and host)
FROM_END_RANGE = (0.0, 300.0)
OFF_CENTRE_RANGE = (-30.0, 30.0)
SHIFT_RANGE = (-300.0, 300.0)
SPACING_RANGE = (64.0, 2000.0)
END_RANGE = (10.0, 300.0)
PRICE_RANGE = (0.0, 1e6)
MIN_WALL = 3.0                   # material left behind a blind hole (drilling.MIN_WALL)
WALL_RANGE = (0.5, 20.0)         # a hole's own: Lamello leaves 1 mm behind Cabineo's pocket and screw hole
EDGE_WALL = 3.0                  # material beside an edge hole, each side
KEY = re.compile(r"^[a-z0-9][a-z0-9_-]{0,47}$")


def _number(value: Any, low: float, high: float, what: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) \
            or not low <= value <= high:
        raise ValueError(tr("Connector: {what} must be from {low} to {high}.", what=what, low=f"{low:g}",
                            high=f"{high:g}"))
    return round(float(value), 2)


def _name(value: Any, what: str, empty: bool = False) -> str:
    if not isinstance(value, str) or len(value.strip()) > MAX_NAME or (not empty and not value.strip()):
        raise ValueError(tr("Connector: {what} is a text of 1–{count} characters.", what=what, count=MAX_NAME))
    return value.strip()


def surface_name(surface: str) -> str:
    return {"face": tr("Face of the jointed board"), "edge": tr("Edge of the jointed board"),
            "host": tr("Face of the board it meets")}[surface]


@dataclass(frozen=True)
class ConnectorHole:
    surface: str                    # face | edge | host
    diameter: float
    depth: float                    # mm; 0 = through (face, host)
    from_end: float = 0.0           # face: the centre from the joint
    off_centre: float = 0.0         # edge, host: from the middle of the jointed board's thickness, + to the face side
    shift: float = 0.0              # along the joint, + towards the middle of the joint
    name: str = ""                  # what it is for: housing, bolt, dowel …
    wall: float = MIN_WALL          # November 2026: the material a blind hole leaves (Lamello Cabineo: 1 mm)

    def __post_init__(self) -> None:
        if self.surface not in SURFACES:
            raise ValueError(tr("Connector: a hole is in the face or the edge of the jointed board, or in the face of "
                                "the board it meets."))
        object.__setattr__(self, "diameter", _number(self.diameter, *DIAMETER_RANGE, tr("a hole's diameter")))
        object.__setattr__(self, "depth", _number(self.depth, *DEPTH_RANGE, tr("a hole's depth")))
        if self.surface == "edge" and self.depth == 0:
            raise ValueError(tr("Connector: a hole in the edge needs a depth (it cannot go through)."))
        object.__setattr__(self, "from_end", _number(self.from_end, *FROM_END_RANGE, tr("a hole's distance from the "
                                                                                          "joint")))
        object.__setattr__(self, "off_centre", _number(self.off_centre, *OFF_CENTRE_RANGE,
                                                       tr("a hole's distance from the middle")))
        object.__setattr__(self, "shift", _number(self.shift, *SHIFT_RANGE, tr("a hole's shift along the joint")))
        object.__setattr__(self, "name", _name(self.name, tr("a hole's name"), empty=True))
        object.__setattr__(self, "wall", _number(self.wall, *WALL_RANGE, tr("the material left behind a hole")))
        if self.surface == "face":
            object.__setattr__(self, "off_centre", 0.0)
        else:
            object.__setattr__(self, "from_end", 0.0)

    @property
    def through(self) -> bool:
        return self.depth == 0

    def words(self) -> str:
        """"Ø15 × 13.5 in the face of the jointed board, 34 mm from the joint"."""
        size = tr("Ø{diameter} through", diameter=f"{self.diameter:g}") if self.through else \
            tr("Ø{diameter} × {depth}", diameter=f"{self.diameter:g}", depth=f"{self.depth:g}")
        where = surface_name(self.surface).lower()
        bits = [f"{size} · {where}"]
        if self.surface == "face":
            bits.append(tr("{distance} mm from the joint", distance=f"{self.from_end:g}"))
        elif self.off_centre:
            bits.append(tr("{distance} mm off the middle", distance=f"{self.off_centre:g}"))
        if self.shift:
            bits.append(tr("{distance} mm along the joint", distance=f"{self.shift:+g}"))
        return (f"{self.name}: " if self.name else "") + ", ".join(bits)

    def to_json(self) -> dict[str, Any]:
        data: dict[str, Any] = {"surface": self.surface, "diameter": _plain(self.diameter),
                                "depth": _plain(self.depth)}
        if self.surface == "face":
            data["from_end"] = _plain(self.from_end)
        elif self.off_centre:
            data["off_centre"] = _plain(self.off_centre)
        if self.shift:
            data["shift"] = _plain(self.shift)
        if self.name:
            data["name"] = self.name
        if self.wall != MIN_WALL:
            data["wall"] = _plain(self.wall)
        return data

    def blind(self, thickness: float) -> float:
        """How deep it is drilled in a board this thick (a blind hole leaves ``wall``)."""
        return max(0.0, min(self.depth, thickness - self.wall))


@dataclass(frozen=True)
class ConnectorPart:
    name: str
    count: int = 1                  # pieces of it in one connector
    article: str = ""
    price: float = 0.0              # a unit price (the material catalogue's own price wins)

    def __post_init__(self) -> None:
        object.__setattr__(self, "name", _name(self.name, tr("a part's name")))
        if isinstance(self.count, bool) or not isinstance(self.count, int) or not 1 <= self.count <= 20:
            raise ValueError(tr("Connector: a part's count must be a whole number from 1 to 20."))
        object.__setattr__(self, "article", _name(self.article, tr("an article number"), empty=True))
        object.__setattr__(self, "price", _number(self.price, *PRICE_RANGE, tr("a price")))

    def to_json(self) -> dict[str, Any]:
        data: dict[str, Any] = {"name": self.name, "count": self.count}
        if self.article:
            data["article"] = self.article
        if self.price:
            data["price"] = _plain(self.price)
        return data


def _items(value: Any, kind: type, most: int, what: str) -> tuple:
    if not isinstance(value, (list, tuple)) or len(value) > most:
        raise ValueError(tr("Connector: at most {count} {what}.", count=most, what=what))
    found = []
    for item in value:
        if isinstance(item, kind):
            found.append(item)
        elif isinstance(item, dict):
            try:
                found.append(kind(**item))
            except TypeError as exc:
                raise ValueError(tr("Connector: unknown field in {what}: {error}", what=what, error=str(exc))) from exc
        else:
            raise ValueError(tr("Connector: {what} are objects.", what=what))
    return tuple(found)


@dataclass(frozen=True)
class OwnConnector:
    key: str
    name: str
    holes: tuple = ()
    parts: tuple = ()
    spacing: float = 300.0          # Freeniture's rule: the largest distance between two connectors
    end: float = 50.0               # Freeniture's rule: the first and the last from the ends of the joint
    note: str = ""
    builtin: bool = field(default=False, compare=False)      # Freeniture's own (shown, not changed)

    def __post_init__(self) -> None:
        if not isinstance(self.key, str) or not KEY.match(self.key):
            raise ValueError(tr("Connector: its key is lower-case letters, digits, - and _ (at most 48)."))
        object.__setattr__(self, "name", _name(self.name, tr("its name")))
        holes = _items(self.holes, ConnectorHole, MAX_HOLES, tr("holes"))
        if not holes:
            raise ValueError(tr("Connector: it needs at least one hole."))
        object.__setattr__(self, "holes", holes)
        object.__setattr__(self, "parts", _items(self.parts, ConnectorPart, MAX_PARTS, tr("parts")))
        object.__setattr__(self, "spacing", _number(self.spacing, *SPACING_RANGE, tr("the largest spacing")))
        object.__setattr__(self, "end", _number(self.end, *END_RANGE, tr("the distance from the ends")))
        if not isinstance(self.note, str) or len(self.note) > 400:
            raise ValueError(tr("Connector: its note is at most 400 characters."))

    @property
    def kind(self) -> str:
        """Its key in a hole template's rules."""
        return f"{OWN}:{self.key}"

    # --- checks ------------------------------------------------------------------------------------------------
    def pocket(self, index: int) -> bool:
        """November 2026: the face hole ``index`` (from 0) is one of a pocket: a row of face holes of one size and depth
        on one line from the joint, each overlapping the next (Lamello Cabineo's three Ø15 holes). Its holes meet on
        purpose, and its first may open into the end of the board."""
        hole = self.holes[index]
        return hole.surface == "face" and any(
            other is not hole and other.surface == "face" and other.diameter == hole.diameter
            and other.depth == hole.depth and other.shift == hole.shift
            and abs(other.from_end - hole.from_end) < hole.diameter - 1e-6 for other in self.holes)

    def problems(self, board: float, host: float) -> list[str]:
        """What would go wrong with boards this thick (the jointed board, the one it meets), in words."""
        found = []
        for index, hole in enumerate(self.holes, start=1):
            label = hole.name or tr("Hole {number}", number=index)
            r = hole.diameter / 2
            if hole.surface in ("face", "host") and not hole.through:
                thick = board if hole.surface == "face" else host
                if hole.depth > thick - hole.wall + 1e-6:
                    found.append(tr("{hole}: {depth} mm deep in a {thickness} mm board leaves less than {wall} mm; it "
                                    "is drilled {most} mm deep.", hole=label, depth=f"{hole.depth:g}",
                                    thickness=f"{thick:g}", wall=f"{hole.wall:g}", most=f"{hole.blind(thick):g}"))
            if hole.surface == "face" and hole.from_end < r - 1e-6 and not self.pocket(index - 1):
                found.append(tr("{hole}: its centre is {distance} mm from the joint, less than its radius: it breaks "
                                "out of the end of the board.", hole=label, distance=f"{hole.from_end:g}"))
            if hole.surface in ("edge", "host") and abs(hole.off_centre) + r > board / 2 - (
                    EDGE_WALL if hole.surface == "edge" else 0) + 1e-6:
                found.append(tr("{hole}: Ø{diameter} {distance} mm off the middle does not fit in a {thickness} mm "
                                "edge.", hole=label, diameter=f"{hole.diameter:g}",
                                distance=f"{hole.off_centre:g}", thickness=f"{board:g}"))
        for (i, a), (j, b) in ((p, q) for p in enumerate(self.holes, 1) for q in enumerate(self.holes, 1)
                               if p[0] < q[0]):
            if a.surface != b.surface or (self.pocket(i - 1) and self.pocket(j - 1) and a.diameter == b.diameter
                                          and a.depth == b.depth and a.shift == b.shift):
                continue
            across = (a.from_end - b.from_end) if a.surface == "face" else (a.off_centre - b.off_centre)
            if math.hypot(across, a.shift - b.shift) < (a.diameter + b.diameter) / 2 - 1e-6:
                found.append(tr("{first} and {second} overlap.", first=a.name or tr("Hole {number}", number=i),
                                second=b.name or tr("Hole {number}", number=j)))
        if not any(h.surface == "host" for h in self.holes):
            found.append(tr("No hole in the board it meets: nothing holds the joint on that side."))
        return found

    # --- words ------------------------------------------------------------------------------------------------
    def describe(self) -> str:
        return "; ".join(hole.words() for hole in self.holes)

    # --- stored forms ------------------------------------------------------------------------------------------
    def to_json(self) -> dict[str, Any]:
        data: dict[str, Any] = {"key": self.key, "name": self.name, "holes": [h.to_json() for h in self.holes],
                                "spacing": _plain(self.spacing), "end": _plain(self.end)}
        if self.parts:
            data["parts"] = [p.to_json() for p in self.parts]
        if self.note:
            data["note"] = self.note
        return data

    @classmethod
    def from_json(cls, data: Any) -> "OwnConnector":
        if not isinstance(data, dict):
            raise ValueError(tr("A connector is an object with a key, a name and its holes."))
        known = {"key", "name", "holes", "parts", "spacing", "end", "note"}
        unknown = sorted(set(data) - known)
        if unknown:
            raise ValueError(tr("Connector: unknown field {field}.", field=unknown[0]))
        return cls(**data)

    def text(self) -> str:
        """The copy a cabinet keeps (one short JSON line)."""
        return json.dumps(self.to_json(), ensure_ascii=False, separators=(",", ":"))


def _plain(value: float) -> float | int:
    return int(value) if float(value).is_integer() else value


@lru_cache(maxsize=128)
def read(text: str) -> OwnConnector | None:
    """A cabinet's copy of its connector; None for ""."""
    if not text:
        return None
    if not isinstance(text, str) or len(text) > MAX_TEXT:
        raise ValueError(tr("The connector of a cabinet is a short text."))
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(tr("The connector of a cabinet could not be read: {error}", error=str(exc))) from exc
    return OwnConnector.from_json(data)


def normalise(value: Any) -> str:
    """A cabinet's ``own_connector`` in its one stored form: "" or the connector's text (a dict is accepted too)."""
    if value in ("", None):
        return ""
    if isinstance(value, OwnConnector):
        return value.text()
    if isinstance(value, dict):
        return OwnConnector.from_json(value).text()
    connector = read(value)
    return connector.text() if connector is not None else ""


def free_key(name: str, taken: set[str]) -> str:
    """A key from a name ("Rafix 20" → "rafix-20"), not one of ``taken``."""
    base = re.sub(r"[^a-z0-9]+", "-", name.casefold().translate(str.maketrans("çğıöşü", "cgiosu"))).strip("-")[:40]
    base = base or "connector"
    key, number = base, 2
    while key in taken:
        key, number = f"{base}-{number}", number + 1
    return key


# --- Freeniture's own connectors, in the same words (a start for the workshop's) ------------------------------
def builtin(thickness: float = 18.0) -> list[OwnConnector]:
    """Minifix + dowel, dowel and confirmat as Freeniture drills them in boards this thick: shown in the connector
    window, and copied to make one of the workshop's."""
    from mobilya.domain.drilling import (
        CONFIRMAT_LENGTH, CONFIRMAT_PILOT, CONFIRMAT_THROUGH, DOWEL, DOWEL_FACE_DEPTH, DOWEL_LENGTH, JOINT_END_OFFSET,
        JOINT_SPACINGS, MINIFIX_A, MINIFIX_BOLT, MINIFIX_EDGE_HOLE, MINIFIX_HOUSING, SYSTEM_PITCH,
    )
    dowel_face = min(DOWEL_FACE_DEPTH, thickness - MIN_WALL)
    dowel = [ConnectorHole("edge", DOWEL, DOWEL_LENGTH - dowel_face + 1, name=tr("Dowel")),
             ConnectorHole("host", DOWEL, dowel_face, name=tr("Dowel"))]
    minifix = [ConnectorHole("face", MINIFIX_HOUSING, min(thickness / 2 + 4.5, thickness - MIN_WALL),
                             from_end=MINIFIX_A, name=tr("Cam housing")),
               ConnectorHole("edge", MINIFIX_EDGE_HOLE, MINIFIX_A, name=tr("Bolt channel")),
               ConnectorHole("host", MINIFIX_BOLT[0], MINIFIX_BOLT[1], name=tr("Bolt")),
               *(replace(h, shift=SYSTEM_PITCH) for h in dowel)]
    confirmat = [ConnectorHole("host", CONFIRMAT_THROUGH, 0, name=tr("Screw clearance")),
                 ConnectorHole("edge", CONFIRMAT_PILOT, CONFIRMAT_LENGTH - thickness + 2, name=tr("Screw pilot"))]
    return [
        OwnConnector("freeniture-minifix", tr("Minifix + dowel"), tuple(minifix),
                     (ConnectorPart(tr("Minifix cam housing + bolt")), ConnectorPart(tr("Minifix cover cap")),
                      ConnectorPart(tr("Dowel Ø{diameter}×{length}", diameter=f"{DOWEL:g}",
                                       length=f"{DOWEL_LENGTH:g}"))),
                     JOINT_SPACINGS["minifix"], JOINT_END_OFFSET, builtin=True),
        OwnConnector("freeniture-dowel", tr("Dowel + glue"), tuple(dowel),
                     (ConnectorPart(tr("Dowel Ø{diameter}×{length}", diameter=f"{DOWEL:g}",
                                       length=f"{DOWEL_LENGTH:g}")),),
                     JOINT_SPACINGS["dowel"], JOINT_END_OFFSET, builtin=True),
        OwnConnector("freeniture-confirmat", tr("Confirmat screw"), tuple(confirmat),
                     (ConnectorPart(tr("Confirmat screw 7×{length}", length=f"{CONFIRMAT_LENGTH:g}")),
                      ConnectorPart(tr("Confirmat cover cap"))),
                     JOINT_SPACINGS["confirmat"], JOINT_END_OFFSET, builtin=True),
        *_cabineos(thickness),
    ]


def _cabineos(thickness: float) -> list[OwnConnector]:
    """November 2026: Lamello Cabineo 8, 12, 8 M6 and X as Freeniture drills them (Cabinet.connector "cabineo"): the
    pocket of three overlapping Ø15 holes in the jointed board's face, the first opening into its end, and the screw's
    hole in the other board CABINEO_AXIS under the pocket's face; the white articles (the black ones in the note)."""
    from mobilya.domain.cabinet import CABINEO_NAMES, CABINEO_TYPES
    from mobilya.domain.drilling import (
        CABINEO_AXIS, CABINEO_DEPTH, CABINEO_FIRST, CABINEO_PITCH, CABINEO_POCKET, JOINT_END_OFFSET, JOINT_SPACINGS,
        cabineo_hole_of,
    )
    from mobilya.domain.hardware import CABINEO_CAPS, CABINEO_EXTRAS
    wall = 1.0                      # Lamello: the pocket and the screw's hole leave 1 mm (drilling: thickness - 1)
    pocket = tuple(ConnectorHole("face", CABINEO_POCKET, CABINEO_DEPTH, from_end=CABINEO_FIRST + k * CABINEO_PITCH,
                                 name=tr("Cabineo pocket"), wall=wall) for k in range(3))
    found = []
    for kind, (_, _, _, (white, black)) in CABINEO_TYPES.items():
        diameter, hole, extra = cabineo_hole_of(kind, thickness)
        screw = ConnectorHole("host", diameter, hole, off_centre=max(0.0, thickness / 2 - CABINEO_AXIS),
                              name=tr("Cabineo screw hole"), wall=wall)
        name = tr(CABINEO_NAMES[kind])
        parts = [ConnectorPart(tr("Lamello {name}", name=name), 1, white)]
        if extra:
            article, words = CABINEO_EXTRAS[extra]
            parts.append(ConnectorPart(tr(words), 1, article))
        parts.append(ConnectorPart(tr("Lamello Cabineo cover cap"), 1, CABINEO_CAPS["white"]))
        note = tr("Lamello's white articles; black: {code}, cover cap {cap}.", code=black, cap=CABINEO_CAPS["black"])
        found.append(OwnConnector(f"freeniture-cabineo-{kind.replace('_', '-')}", f"Lamello {name}"[:MAX_NAME],
                                  (*pocket, screw), tuple(parts), JOINT_SPACINGS["cabineo"], JOINT_END_OFFSET,
                                  note, builtin=True))
    return found


def library_to_json(connectors: list[OwnConnector]) -> dict[str, Any]:
    return {"format": FORMAT, "version": VERSION, "connectors": [c.to_json() for c in connectors]}


def library_from_json(data: Any) -> list[OwnConnector]:
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise ValueError(tr("This is not a Freeniture connector file."))
    if data.get("version") != VERSION:
        raise ValueError(tr("Connector file version {version} cannot be read.", version=data.get("version")))
    connectors = [OwnConnector.from_json(item) for item in data.get("connectors", [])]
    keys = [c.key for c in connectors]
    names = [c.name.casefold() for c in connectors]
    if len(set(keys)) != len(keys) or len(set(names)) != len(names):
        raise ValueError(tr("Two connectors have the same key or name."))
    return connectors


__all__ = ["OWN", "SURFACES", "ConnectorHole", "ConnectorPart", "OwnConnector", "builtin", "free_key",
           "library_from_json", "library_to_json", "normalise", "read", "surface_name"]
