"""Joint rules of the bound parts ("bağlantı kuralı", stage BP3): what joins a face of a bound part to the part it
is bound to. Pure Python: no FreeCAD, no Qt.

A **rule** is one of the joints the workshop already makes in its cabinets — a cam lock (Minifix housing and bolt,
with a dowel beside it), dowels, confirmat screws, shelf pins in the neighbour's 32 mm row, a groove (a back in a
groove), glue only — or, against a wall, the floor or the ceiling, a wall cleat or angle brackets (walls get no holes),
or none. For boards cut on a CNC router there are two interlocking joints: cross-halving slots (two boards that cross
each other, each slotted half way from opposite edges) and tabs through slots (the edge of a board reaching through
another one, tabs left on it and through slots cut for them), their inner corners relieved with dog-bones for the
cutter. Its numbers are the cabinets' (``domain.drilling``: the first connector 50 mm from the ends of the joint, the
largest spacing per connector, the 37 mm line, two adjustment holes above and below a shelf, the 0.5 mm groove play);
a workshop rule may change them.

A **rule set** says which rule a bound part takes by what it is: a lying board (a shelf), a standing board across the
front (a partition), a standing board facing the front (a back); and what a face against a wall takes. The defaults
ship with Freeniture; the workshop keeps its own sets next to its panel models (``joint_sets.json``, nothing replaced
silently). A bound part keeps a **copy** of its set (like its panel model), a "same for all faces" rule and its
per-face exceptions (``Joints``), and the sizes of its connectors: the dowels and the cam locks the cabinets offer
(``cabinet.DOWEL_SIZES``, ``cabinet.MINIFIX_SIZES``; 8×30 and Minifix 15 with the 34 mm bolt unless chosen). Native
form (FreeCAD property editor): ``JointSet`` (the copy as JSON) and ``JointRules`` (lines ``all=minifix``,
``b2=none``, ``a1=dowel end=40 spacing=128``, ``dowel=8x35``, ``minifix=15_24``; a size only when it is not the
default, so older parts read the same).
"""
from dataclasses import dataclass, field, replace
import json
import math
import re
from typing import Any, Iterable

from mobilya.i18n import tr
from mobilya.domain.cabinet import DOWEL_SIZES, MINIFIX_SIZES
from mobilya.domain.drilling import BACK_GROOVE_WIDTH_PLAY, JOINT_END_OFFSET, SYSTEM_LINE

FORMAT = "mobilya-joint-sets"
VERSION = 1
KINDS = ("none", "minifix", "dowel", "confirmat", "shelf_pins", "groove", "glue", "wall_cleat", "wall_bracket",
         "halving", "tab")
KIND_NAMES = {"none": "No joint", "minifix": "Cam lock (Minifix + dowel)", "dowel": "Dowels",
              "confirmat": "Confirmat screws", "shelf_pins": "Shelf pins", "groove": "In a groove",
              "glue": "Glue only", "wall_cleat": "Wall cleat", "wall_bracket": "Angle brackets",
              "halving": "Cross-halving slots", "tab": "Tabs through slots"}
DRILLED = ("minifix", "dowel", "confirmat", "shelf_pins")
SLOTTED = ("halving", "tab")            # cut through the boards on a CNC router (slots, notches, dog-bones)
WALL_KINDS = ("wall_cleat", "wall_bracket")
PLACINGS = ("shelf", "partition", "back")
PLACING_NAMES = {"shelf": "a lying board (shelf)", "partition": "a standing board across the front (partition)",
                 "back": "a standing board facing the front (back)",
                 "carcass": "a lying board closing the carcass (bottom, top)"}
FACES = ("a1", "a2", "b1", "b2", "t1", "t2")
# The largest spacing of the connectors along a joint (the cabinets'), and of wall plugs along a cleat or brackets.
SPACINGS = {"minifix": 600.0, "confirmat": 250.0, "dowel": 150.0, "wall_cleat": 400.0, "wall_bracket": 400.0,
            "tab": 300.0}
END_RANGE = (20.0, 300.0)
SPACING_RANGE = (50.0, 3000.0)
LINE_RANGE = (10.0, 200.0)
MAX_STEPS = 10
PLAY_RANGE = (0.0, 3.0)
CUTTER = 8.0            # mm: the router cutter that mills the slots; the dog-bones at their inner corners are this size
CUTTER_RANGE = (3.0, 20.0)
TAB = 60.0              # mm: a tab's length along the joint
TAB_RANGE = (20.0, 300.0)
KEY = re.compile(r"[a-z0-9][a-z0-9_]{0,59}")
MAX_TEXT = 80
PARAMETERS = ("end", "spacing", "line", "steps", "play", "cutter", "tab")
USES = {"minifix": ("end", "spacing"), "dowel": ("end", "spacing"), "confirmat": ("end", "spacing"),
        "shelf_pins": ("line", "steps"), "groove": ("play",), "wall_cleat": ("end", "spacing"),
        "wall_bracket": ("end", "spacing"), "halving": ("play", "cutter"),
        "tab": ("end", "spacing", "tab", "play", "cutter")}
DOWEL_SIZE, MINIFIX_SIZE = "8x30", "15"        # October 2026: the connector sizes unless chosen (the cabinets')
SIZE_LINES = {"dowel": "dowel_size", "minifix": "minifix_size"}       # native line -> field of Joints


def _number(value: Any, name: str, low: float, high: float, zero: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) \
            or not (low - 1e-9 <= value <= high + 1e-9 or (zero and value == 0)):
        raise ValueError(tr("Joint rule: {name} must be {low}–{high} mm.", name=name, low=f"{low:g}", high=f"{high:g}"))
    return float(value)


@dataclass(frozen=True)
class JointRule:
    kind: str = "none"
    end: float = JOINT_END_OFFSET           # the first and last connector (wall plug) from the ends of the joint
    spacing: float = 0.0                    # the largest spacing between them; 0: the kind's (SPACINGS)
    line: float = SYSTEM_LINE               # shelf pins: the rows this far in from the neighbour's front and back
    steps: int = 2                          # shelf pins: adjustment holes above and below, 32 mm apart
    play: float = BACK_GROOVE_WIDTH_PLAY    # groove, slots: this much wider than the board
    cutter: float = CUTTER                  # slots: the router cutter (its dog-bones)
    tab: float = TAB                        # tabs: their length along the joint

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError(tr("Unknown joint rule: {kind}.", kind=str(self.kind)))
        object.__setattr__(self, "end", _number(self.end, "end", *END_RANGE))
        object.__setattr__(self, "spacing", _number(self.spacing, "spacing", *SPACING_RANGE, zero=True))
        object.__setattr__(self, "line", _number(self.line, "line", *LINE_RANGE))
        if isinstance(self.steps, bool) or not isinstance(self.steps, int) or not 0 <= self.steps <= MAX_STEPS:
            raise ValueError(tr("Joint rule: steps must be 0–{maximum}.", maximum=MAX_STEPS))
        object.__setattr__(self, "play", _number(self.play, "play", *PLAY_RANGE))
        object.__setattr__(self, "cutter", _number(self.cutter, "cutter", *CUTTER_RANGE))
        object.__setattr__(self, "tab", _number(self.tab, "tab", *TAB_RANGE))

    @property
    def drilled(self) -> bool:
        return self.kind in DRILLED

    @property
    def slotted(self) -> bool:
        return self.kind in SLOTTED

    @property
    def wall(self) -> bool:
        return self.kind in WALL_KINDS

    @property
    def active(self) -> bool:
        return self.kind != "none"

    def spacing_or_default(self) -> float:
        return self.spacing or SPACINGS.get(self.kind, 0.0)

    def changed(self) -> dict[str, Any]:
        """The parameters this kind uses that differ from the defaults."""
        default = JointRule(self.kind)
        return {name: getattr(self, name) for name in USES.get(self.kind, ())
                if getattr(self, name) != getattr(default, name)}

    def text(self) -> str:
        """``minifix`` or ``dowel end=40 spacing=128``."""
        bits = [self.kind] + [f"{name}={value:g}" for name, value in self.changed().items()]
        return " ".join(bits)

    @classmethod
    def parse(cls, text: str) -> "JointRule":
        bits = str(text).split()
        if not bits:
            raise ValueError(tr("Unknown joint rule: {kind}.", kind=""))
        values: dict[str, Any] = {}
        for bit in bits[1:]:
            name, _, value = bit.partition("=")
            if name not in PARAMETERS or not value:
                raise ValueError(tr("Joint rule: unknown setting {name}.", name=name))
            try:
                values[name] = int(value) if name == "steps" else float(value)
            except ValueError as exc:
                raise ValueError(tr("Joint rule: unknown setting {name}.", name=name)) from exc
        return cls(bits[0], **values)

    def to_json(self) -> Any:
        """The kind alone, or the kind with the settings that differ from the defaults."""
        changed = self.changed()
        return {"kind": self.kind, **changed} if changed else self.kind

    @classmethod
    def from_json(cls, data: Any) -> "JointRule":
        if isinstance(data, JointRule):
            return data
        if isinstance(data, str):
            return cls.parse(data)
        if not isinstance(data, dict) or "kind" not in data or set(data) - {"kind", *PARAMETERS}:
            raise ValueError(tr("A joint rule is a kind ({kinds}) with its settings.", kinds=", ".join(KINDS)))
        values = dict(data)
        if "steps" in values and isinstance(values["steps"], float) and values["steps"].is_integer():
            values["steps"] = int(values["steps"])
        return cls(**values)


NONE = JointRule("none")


def _text(value: Any, name: str, maximum: int = MAX_TEXT) -> str:
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > maximum:
        raise ValueError(tr("Joint rule set: {field} must be a text of 1–{maximum} characters.", field=name,
                            maximum=maximum))
    return value.strip()


@dataclass(frozen=True)
class JointSet:
    """Which rule a bound part takes by what it is, and what its faces against a wall take."""
    key: str = "standard"
    name: str = "Workshop standard"
    shelf: JointRule = JointRule("shelf_pins")
    partition: JointRule = JointRule("minifix")
    back: JointRule = JointRule("groove")
    shelf_wall: JointRule = JointRule("wall_cleat")      # a lying board against a wall
    wall: JointRule = JointRule("wall_bracket")          # a standing board against a wall, the floor, the ceiling
    source: str = ""                                     # "catalogue" for a set that ships with Freeniture

    def __post_init__(self) -> None:
        if not isinstance(self.key, str) or not KEY.fullmatch(self.key):
            raise ValueError(tr("Joint rule set: the key must be lower-case letters, digits and _ (at most 60)."))
        object.__setattr__(self, "name", _text(self.name, tr("name")))
        for name in ("shelf", "partition", "back", "shelf_wall", "wall"):
            object.__setattr__(self, name, JointRule.from_json(getattr(self, name)))
        for name in ("shelf_wall", "wall"):
            rule = getattr(self, name)
            if rule.kind not in ("none", "glue", *WALL_KINDS):
                raise ValueError(tr("Joint rule set: a face against a wall takes a wall cleat, angle brackets, glue or "
                                    "nothing."))
        if not isinstance(self.source, str):
            object.__setattr__(self, "source", "")

    @property
    def title(self) -> str:
        """The name as shown: the shipped sets in the interface language."""
        return tr(self.name) if self.source == "catalogue" else self.name

    def rule_for(self, placing: str, room: bool) -> JointRule:
        if room:
            return self.shelf_wall if placing == "shelf" else self.wall
        return getattr(self, placing if placing in PLACINGS else "partition")

    def to_json(self) -> dict[str, Any]:
        data: dict[str, Any] = {"key": self.key, "name": self.name}
        for name in ("shelf", "partition", "back", "shelf_wall", "wall"):
            data[name] = getattr(self, name).to_json()
        if self.source:
            data["source"] = self.source
        return data

    @classmethod
    def from_json(cls, data: Any) -> "JointSet":
        if isinstance(data, JointSet):
            return data
        if not isinstance(data, dict):
            raise ValueError(tr("The joint rule set could not be read."))
        unknown = set(data) - set(cls.__dataclass_fields__)
        if unknown:
            raise ValueError(tr("Joint rule set: unknown fields {names}.", names=", ".join(sorted(unknown))))
        try:
            return cls(**data)
        except TypeError as exc:
            raise ValueError(tr("The joint rule set could not be read.")) from exc


def _set(key: str, name: str, shelf: str, partition: str, back: str = "groove") -> JointSet:
    return JointSet(key, name, JointRule(shelf), JointRule(partition), JointRule(back), source="catalogue")


# The sets that ship with Freeniture (names are English source strings, shown translated).
DEFAULT_SETS = (
    _set("standard", "Workshop standard", "shelf_pins", "minifix"),
    _set("minifix", "Cam locks everywhere", "minifix", "minifix"),
    _set("dowel", "Dowels and glue", "dowel", "dowel"),
    _set("confirmat", "Confirmat screws", "confirmat", "confirmat"),
    JointSet("none", "No joints", NONE, NONE, NONE, NONE, NONE, "catalogue"),
)
DEFAULT_SET = DEFAULT_SETS[0]


@dataclass(frozen=True)
class Joints:
    """A bound part's joints: a copy of its rule set, a rule for all faces, per-face exceptions, and the sizes of its
    dowels and cam locks."""
    rules: JointSet | None = None
    all: JointRule | None = None
    faces: tuple[tuple[str, JointRule], ...] = field(default=())
    dowel_size: str = DOWEL_SIZE        # Ø × length of the dowels (cabinet.DOWEL_SIZES)
    minifix_size: str = MINIFIX_SIZE    # the cam lock (cabinet.MINIFIX_SIZES)

    def __post_init__(self) -> None:
        if self.rules is not None:
            object.__setattr__(self, "rules", JointSet.from_json(self.rules))
        if self.all is not None:
            object.__setattr__(self, "all", JointRule.from_json(self.all))
        items = self.faces.items() if isinstance(self.faces, dict) else self.faces
        found: dict[str, JointRule] = {}
        for item in items or ():
            if not isinstance(item, (tuple, list)) or len(item) != 2 or item[0] not in FACES:
                raise ValueError(tr("A per-face joint rule names a face a1, a2, b1, b2, t1 or t2."))
            if item[0] in found:
                raise ValueError(tr("A face can have only one joint rule."))
            found[item[0]] = JointRule.from_json(item[1])
        object.__setattr__(self, "faces", tuple((face, found[face]) for face in FACES if face in found))
        if self.dowel_size not in DOWEL_SIZES:
            raise ValueError(tr("A dowel is {sizes}.", sizes=", ".join(DOWEL_SIZES)))
        if self.minifix_size not in MINIFIX_SIZES:
            raise ValueError(tr("A cam lock is Minifix {sizes}.", sizes=", ".join(MINIFIX_SIZES)))

    @property
    def empty(self) -> bool:
        return self.rules is None and self.all is None and not self.faces

    def exception(self, face: str) -> JointRule | None:
        return dict(self.faces).get(face)

    def rule(self, face: str, placing: str, room: bool) -> tuple[JointRule | None, str]:
        """(rule, where it comes from: "face" | "all" | "set" | "") for a face of the board."""
        own = self.exception(face)
        if own is not None:
            return own, "face"
        if self.all is not None:
            return self.all, "all"
        if self.rules is not None:
            return self.rules.rule_for(placing, room), "set"
        return None, ""

    def with_face(self, face: str, rule: JointRule | None) -> "Joints":
        faces = {k: v for k, v in self.faces if k != face}
        if rule is not None:
            faces[face] = rule
        return replace(self, faces=tuple(faces.items()))

    def kinds(self) -> set[str]:
        """Every kind the faces may take: the exceptions, and the rule for all faces or else every rule of the set."""
        found = {rule.kind for _, rule in self.faces}
        if self.all is not None:
            found.add(self.all.kind)
        elif self.rules is not None:
            found |= {getattr(self.rules, name).kind for name in ("shelf", "partition", "back", "shelf_wall", "wall")}
        return found

    def sizes(self) -> dict[str, str]:
        """The connector sizes that are not the defaults (``{"dowel_size": "8x35"}``)."""
        return {name: getattr(self, name) for name, default in (("dowel_size", DOWEL_SIZE),
                                                                ("minifix_size", MINIFIX_SIZE))
                if getattr(self, name) != default}

    def lines(self) -> list[str]:
        """The native lines: ``all=minifix``, ``b2=none``, ``dowel=8x35`` (a size only when it is not the default)."""
        lines = [f"all={self.all.text()}"] if self.all is not None else []
        lines += [f"{face}={rule.text()}" for face, rule in self.faces]
        sizes = self.sizes()
        return lines + [f"{line}={sizes[name]}" for line, name in SIZE_LINES.items() if name in sizes]

    def to_json(self) -> dict[str, Any]:
        data: dict[str, Any] = {}
        if self.rules is not None:
            data["set"] = self.rules.to_json()
        if self.all is not None:
            data["all"] = self.all.to_json()
        if self.faces:
            data["faces"] = {face: rule.to_json() for face, rule in self.faces}
        return {**data, **self.sizes()}

    @classmethod
    def from_json(cls, data: Any) -> "Joints":
        if isinstance(data, Joints):
            return data
        if not isinstance(data, dict) or set(data) - {"set", "all", "faces", *SIZE_LINES.values()}:
            raise ValueError(tr("The joints of a bound part are a rule set, a rule for all faces and per-face rules."))
        faces = data.get("faces") or {}
        if not isinstance(faces, dict):
            raise ValueError(tr("A per-face joint rule names a face a1, a2, b1, b2, t1 or t2."))
        return cls(JointSet.from_json(data["set"]) if data.get("set") is not None else None,
                   JointRule.from_json(data["all"]) if data.get("all") is not None else None,
                   tuple(faces.items()), str(data.get("dowel_size") or DOWEL_SIZE),
                   str(data.get("minifix_size") or MINIFIX_SIZE))

    @classmethod
    def from_native(cls, set_text: str, lines: Iterable[str]) -> "Joints | None":
        rules = JointSet.from_json(json.loads(set_text)) if str(set_text or "").strip() else None
        everything, faces, sizes = None, [], {}
        for line in lines or ():
            name, _, text = str(line).partition("=")
            name = name.strip()
            if name == "all":
                everything = JointRule.parse(text)
            elif name in FACES:
                faces.append((name, JointRule.parse(text)))
            elif name in SIZE_LINES:
                sizes[SIZE_LINES[name]] = text.strip()
            elif name:
                raise ValueError(tr("A joint line starts with all, a1, a2, b1, b2, t1, t2, dowel or minifix."))
        joints = cls(rules, everything, tuple(faces), **sizes)
        return None if joints.empty else joints


# ---------------------------------------------------------------------------------------------- the library
def merged(defaults: Iterable[JointSet], own: Iterable[JointSet]) -> list[JointSet]:
    """The library: the shipped sets with the workshop's own (an own set with a shipped key wins)."""
    result = {item.key: item for item in defaults}
    for item in own:
        result[item.key] = replace(item, source="")
    return list(result.values())


def find(sets: Iterable[JointSet], key: str) -> JointSet | None:
    return next((item for item in sets if item.key == key), None)


def library_data(sets: Iterable[JointSet], name: str = "") -> dict[str, Any]:
    return {"format": FORMAT, "version": VERSION, "name": name,
            "sets": [replace(item, source="").to_json() for item in sets]}


def read_library(data: Any) -> list[JointSet]:
    """A joint rule set file: strict (unknown fields and doubled keys refused)."""
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise ValueError(tr("This is not a Freeniture joint rule file."))
    if not isinstance(data.get("sets"), list):
        raise ValueError(tr("The joint rule set could not be read."))
    sets = [replace(JointSet.from_json(item), source="") for item in data["sets"]]
    keys = [item.key for item in sets]
    if len(set(keys)) != len(keys):
        raise ValueError(tr("The joint rule file names a key twice."))
    return sets


@dataclass(frozen=True)
class ImportResult:
    added: tuple[str, ...]
    replaced: tuple[str, ...]
    conflicts: tuple[str, ...]          # same key, other values: left as they were (no replace)
    unchanged: tuple[str, ...]
    sets: tuple[JointSet, ...]          # the workshop's own sets afterwards


def import_sets(own: Iterable[JointSet], incoming: Iterable[JointSet], replace_existing: bool = False) -> ImportResult:
    """Add a file's sets to the workshop's own; a set with a known key and other values is never replaced silently."""
    current = {item.key: item for item in own}
    added, replaced, conflicts, unchanged = [], [], [], []
    for item in incoming:
        old = current.get(item.key)
        if old is None:
            current[item.key] = item
            added.append(item.key)
        elif old == item:
            unchanged.append(item.key)
        elif replace_existing:
            current[item.key] = item
            replaced.append(item.key)
        else:
            conflicts.append(item.key)
    return ImportResult(tuple(added), tuple(replaced), tuple(conflicts), tuple(unchanged),
                        tuple(sorted(current.values(), key=lambda s: s.key)))


__all__ = ["DEFAULT_SET", "DEFAULT_SETS", "DRILLED", "FACES", "SLOTTED", "ImportResult", "JointRule", "JointSet",
           "Joints", "KINDS", "KIND_NAMES", "NONE", "PLACINGS", "WALL_KINDS", "find", "import_sets", "library_data",
           "merged", "read_library"]
