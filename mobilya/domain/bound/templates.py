"""The workshop's own templates ("kendi şablonum", stage BP5). Pure Python: no FreeCAD, no Qt.

A carpenter designs a free cabinet once — a cabinet of Freeniture with bound parts in it, or bound parts only, standing
in a *box of faces* — and keeps it as a template of their own, to make it again later at other sizes. The bound
parts follow by their faces, exactly as they follow a cabinet made wider.

An ``OwnTemplate`` holds:

- the **hosts**: the cabinets (``C1`` the main cabinet, ``C2`` … others, each with its specification, part exceptions
  and hardware copies included, and its place relative to the main cabinet), or a box of faces (``BOX``: six planes
  looking into a box of the template's width, height and depth; role ``inside``);
- the **bound parts** (``P1`` … in dependency order), each a ``BoundPart`` specification whose faces name the slots
  instead of FreeCAD objects (``C1/left/+x``, ``P1/bound_1_01/-x``, ``BOX/inside/+z``); a part keeps its copies of its
  panel model and of its joint rule set;
- the **parameters** shown to the user: width, height and depth (of the main cabinet or of the box) and optional
  named ones (the number of copies of a spread part, a step, a gap), each with a range and a default;
- a **picture** (the boards seen from the front, ``outline``) and a **preview text**.

Making a template again (``instantiate``) applies the values: the main cabinet gets the new width, height and depth;
another cabinet keeps its own size and its place against the main one (one standing right of it moves with its right
side, one above it with its top); the box gets its size; the named values go into the parts. ``bind`` then names the
real objects. The file format is ``mobilya-own-templates`` (``library_data`` / ``read_library``: strict, versioned);
``import_templates`` never replaces anything silently.
"""
from dataclasses import dataclass, field, replace
import math
import re
from typing import Any, Iterable

from mobilya.i18n import tr
from .spec import BoundPart, FaceRef, Anchor

FORMAT = "mobilya-own-templates"
VERSION = 1
HOSTS = ("cabinet", "box")
BOX = "BOX"                         # the slot of the box of faces
BOX_ROLE = "inside"                 # its one part: the space inside it, six faces looking in
CABINET_SLOT = re.compile(r"C([1-9]\d{0,2})")
PART_SLOT = re.compile(r"P([1-9]\d{0,2})")
COPY_ROLE = re.compile(r"bound_([1-9]\d{0,5})_(\d{2,3})")
KEY = re.compile(r"[a-z0-9][a-z0-9_]{0,47}")
PARAMETER_KEY = re.compile(r"[a-z][a-z0-9_]{0,47}")
SIZE_KEYS = ("width", "height", "depth")
SIZE_LABELS = {"width": "Width", "height": "Height", "depth": "Depth"}
KINDS = ("length", "count")
# What a named parameter may change in a bound part (the field and its kind).
PART_FIELDS = {"count": "count", "step": "length", "start_gap": "length", "end_gap": "length"}
FIELD_LABELS = {"count": "{part}: number of copies", "step": "{part}: step", "start_gap": "{part}: gap from the "
                "placing face", "end_gap": "{part}: gap from the end face"}
# Categories offered (stored by key, shown translated); any other text is the workshop's own word.
CATEGORIES = {"cabinet": "Cabinet", "wardrobe": "Wardrobe", "bookcase": "Bookcase", "kitchen": "Kitchen",
              "niche": "Niche and attic", "other": "Other"}
MAX_NAME = 80
MAX_DESCRIPTION = 400
MAX_CATEGORY = 40
MAX_CABINETS = 8
MAX_PARTS = 60
MAX_PARAMETERS = 24
BOX_RANGE = (50.0, 10000.0)         # mm: a box of faces
CABINET_RANGES = {"width": (100.0, 6000.0), "height": (100.0, 3500.0), "depth": (100.0, 1500.0)}   # the form's
NEXT_TO = 0.5                       # mm: a cabinet this close to the main cabinet's right side/top/back moves with it
OUTLINE_KINDS = ("carcass", "back", "shelf", "front", "bound", "box", "other")


def _text(value: Any, name: str, maximum: int, empty: bool = False) -> str:
    if not isinstance(value, str) or len(value.strip()) > maximum or (not empty and not value.strip()):
        raise ValueError(tr("Own template: {field} must be a text of {low}–{maximum} characters.", field=name,
                            low=0 if empty else 1, maximum=maximum))
    return value.strip()


def _number(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(tr("Own template: {field} must be a number.", field=name))
    return float(value)


def slug(text: str) -> str:
    folded = str(text).translate(str.maketrans("çğıöşüâîûÇĞİÖŞÜÂÎÛ", "cgiosuaiuCGIOSUAIU")).lower()
    return (re.sub(r"[^a-z0-9]+", "_", folded).strip("_") or "template")[:40].strip("_") or "template"


def unique_key(base: str, taken: Iterable[str]) -> str:
    """``base``, or ``base_2``, ``base_3`` … when it is taken."""
    taken = set(taken)
    base = slug(base)
    if base not in taken:
        return base
    number = 2
    while f"{base}_{number}" in taken:
        number += 1
    return f"{base}_{number}"


def unique_name(base: str, taken: Iterable[str]) -> str:
    """``base`` or ``base (2)`` … (names are compared without case)."""
    taken = {name.casefold() for name in taken}
    if base.casefold() not in taken:
        return base
    number = 2
    while f"{base} ({number})".casefold() in taken:
        number += 1
    return f"{base} ({number})"


def category_name(category: str) -> str:
    """A category in the interface language (the workshop's own words as they are)."""
    return tr(CATEGORIES[category]) if category in CATEGORIES else category


# ---------------------------------------------------------------------------------------------- the parts
@dataclass(frozen=True)
class Target:
    """What a parameter changes: ``C1.width``, ``BOX.depth``, ``P2.count`` …"""
    slot: str
    field: str

    def __post_init__(self) -> None:
        if self.slot == BOX or CABINET_SLOT.fullmatch(str(self.slot)):
            if self.field not in SIZE_KEYS:
                raise ValueError(tr("Own template: a cabinet or a box of faces takes its width, height or depth."))
        elif PART_SLOT.fullmatch(str(self.slot)):
            if self.field not in PART_FIELDS:
                raise ValueError(tr("Own template: a bound part takes its number of copies, step or gaps."))
        else:
            raise ValueError(tr("Own template: unknown slot {slot}.", slot=self.slot))

    @property
    def kind(self) -> str:
        return PART_FIELDS.get(self.field, "length")

    def text(self) -> str:
        return f"{self.slot}.{self.field}"

    def to_json(self) -> dict[str, str]:
        return {"slot": self.slot, "field": self.field}

    @classmethod
    def from_json(cls, data: Any) -> "Target":
        if isinstance(data, Target):
            return data
        if isinstance(data, str) and "." in data:
            slot, _, name = data.partition(".")
            return cls(slot, name)
        if not isinstance(data, dict) or set(data) != {"slot", "field"}:
            raise ValueError(tr("Own template: a parameter target is a slot and a field."))
        return cls(str(data["slot"]), str(data["field"]))


@dataclass(frozen=True)
class Parameter:
    """A value the user gives when making the template again: its range and default."""
    key: str
    kind: str
    default: float
    low: float
    high: float
    targets: tuple[Target, ...]
    label: str = ""                 # "": the default label (translated when shown)

    def __post_init__(self) -> None:
        if not isinstance(self.key, str) or not PARAMETER_KEY.fullmatch(self.key):
            raise ValueError(tr("Own template: a parameter key is lower-case letters, digits and _."))
        if self.kind not in KINDS:
            raise ValueError(tr("Own template: a parameter is a length or a count."))
        object.__setattr__(self, "label", _text(self.label if self.label is not None else "", tr("a parameter's name"),
                                                MAX_NAME, empty=True))
        low, high, default = (_number(v, tr("a parameter's range")) for v in (self.low, self.high, self.default))
        if self.kind == "count" and not all(float(v).is_integer() for v in (low, high, default)):
            raise ValueError(tr("Own template: a count is a whole number."))
        if not low <= default <= high:
            raise ValueError(tr("Own template: {name} must lie in its range {low}–{high}.", name=self.key,
                                low=f"{low:g}", high=f"{high:g}"))
        object.__setattr__(self, "low", low)
        object.__setattr__(self, "high", high)
        object.__setattr__(self, "default", default)
        targets = tuple(Target.from_json(t) for t in (self.targets or ()))
        if not targets:
            raise ValueError(tr("Own template: a parameter must change something."))
        if any(t.kind != self.kind for t in targets):
            raise ValueError(tr("Own template: a parameter changes values of one kind (lengths or counts)."))
        if len({t.text() for t in targets}) != len(targets):
            raise ValueError(tr("Own template: a parameter names a target twice."))
        object.__setattr__(self, "targets", targets)

    @property
    def is_size(self) -> bool:
        return self.key in SIZE_KEYS

    def title(self, parts: dict[str, str] | None = None) -> str:
        """The name shown: the workshop's own, or the default one in the interface language."""
        if self.label:
            return self.label
        if self.key in SIZE_LABELS:
            return tr(SIZE_LABELS[self.key])
        target = self.targets[0]
        if target.field in FIELD_LABELS:
            return tr(FIELD_LABELS[target.field], part=(parts or {}).get(target.slot, target.slot))
        return self.key

    def check(self, value: Any, parts: dict[str, str] | None = None) -> float:
        """The value given, refused with the parameter's name when it is not a number in its range."""
        name = self.title(parts)
        value = _number(value, name)
        if self.kind == "count" and not float(value).is_integer():
            raise ValueError(tr("{name} must be a whole number.", name=name))
        if not self.low - 1e-9 <= value <= self.high + 1e-9:
            unit = "" if self.kind == "count" else " mm"
            raise ValueError(tr("{name} must be {low}–{high}{unit}.", name=name, low=f"{self.low:g}",
                                high=f"{self.high:g}", unit=unit))
        return float(int(value)) if self.kind == "count" else value

    def to_json(self) -> dict[str, Any]:
        data = {"key": self.key, "kind": self.kind, "default": _clean(self.default), "min": _clean(self.low),
                "max": _clean(self.high), "targets": [t.to_json() for t in self.targets]}
        if self.label:
            data["label"] = self.label
        return data

    @classmethod
    def from_json(cls, data: Any) -> "Parameter":
        if isinstance(data, Parameter):
            return data
        known = {"key", "kind", "default", "min", "max", "targets", "label"}
        if not isinstance(data, dict) or set(data) - known or not {"key", "kind", "default", "min", "max",
                                                                     "targets"} <= set(data):
            raise ValueError(tr("Own template: a parameter needs a key, a kind, a default, a range and targets."))
        if not isinstance(data["targets"], list):
            raise ValueError(tr("Own template: a parameter target is a slot and a field."))
        return cls(data["key"], data["kind"], data["default"], data["min"], data["max"],
                   tuple(Target.from_json(t) for t in data["targets"]), data.get("label", ""))


def _clean(value: float) -> float | int:
    value = round(float(value), 6)
    return int(value) if value.is_integer() and abs(value) < 1e15 else value


@dataclass(frozen=True)
class TemplateCabinet:
    """A cabinet of the template: its specification (part exceptions and hardware copies included) and its place
    (the main cabinet: only its height above the floor; another one: relative to the main cabinet)."""
    slot: str
    label: str
    parameters: dict
    placement: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not CABINET_SLOT.fullmatch(str(self.slot)):
            raise ValueError(tr("Own template: unknown slot {slot}.", slot=self.slot))
        object.__setattr__(self, "label", _text(self.label, tr("a cabinet's name"), MAX_NAME))
        if not isinstance(self.parameters, dict):
            raise ValueError(tr("Own template: a cabinet needs its parameters."))
        object.__setattr__(self, "parameters", _plain(self.parameters))
        self.cabinet()                                  # the domain refuses what it cannot build
        placement = self.placement or {}
        if not isinstance(placement, dict) or set(placement) - {"x", "y", "z", "rotation"}:
            raise ValueError(tr("The position must be finite mm/degree values."))
        values = {key: _number(placement.get(key, 0.0), tr("the position")) for key in ("x", "y", "z", "rotation")}
        if any(abs(values[k]) > 100000 for k in ("x", "y", "z")):
            raise ValueError(tr("The position must be within ±100 m."))
        object.__setattr__(self, "placement", values)

    def cabinet(self, **changes: Any):
        from mobilya.domain.cabinet import Cabinet
        from dataclasses import fields
        known = {f.name for f in fields(Cabinet)}
        unknown = set(self.parameters) - known
        if unknown:
            raise ValueError(tr("{what}: unknown parameters {names}.", what=self.label, names=", ".join(sorted(unknown))))
        defaults = Cabinet()
        values = {k: tuple(v) if isinstance(getattr(defaults, k), tuple) and isinstance(v, list) else v
                  for k, v in {**self.parameters, **changes}.items()}
        try:
            return Cabinet(**values)
        except TypeError as exc:
            raise ValueError(tr("{what}: {problem}", what=self.label, problem=str(exc))) from exc

    def to_json(self) -> dict[str, Any]:
        return {"slot": self.slot, "label": self.label, "parameters": _plain(self.parameters),
                "placement": {k: _clean(v) for k, v in self.placement.items()}}

    @classmethod
    def from_json(cls, data: Any) -> "TemplateCabinet":
        if isinstance(data, TemplateCabinet):
            return data
        if not isinstance(data, dict) or set(data) - {"slot", "label", "parameters", "placement"} \
                or not {"slot", "label", "parameters"} <= set(data):
            raise ValueError(tr("Own template: a cabinet needs its slot, name and parameters."))
        return cls(data["slot"], data["label"], data["parameters"], data.get("placement") or {})


def _plain(value: Any) -> Any:
    """Tuples as lists (the JSON form; the cabinet's own ``from_json`` reading turns them back)."""
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    return value


@dataclass(frozen=True)
class TemplateBox:
    """The box of faces: its width (x), height (z) and depth (y); faces ``-x +x -y +y -z +z`` of the part ``inside``
    look into it (``-y`` is the front, ``+y`` the back)."""
    width: float
    height: float
    depth: float
    label: str = ""
    mode: str = "outer"             # the reference volume: outer (the furniture fills it) or inner (kept free)

    def __post_init__(self) -> None:
        if self.mode not in ("outer", "inner"):
            raise ValueError(tr("A reference volume is the outer boundary of the furniture or an inner space kept "
                                "free."))
        for name in SIZE_KEYS:
            value = _number(getattr(self, name), tr(SIZE_LABELS[name]))
            if not BOX_RANGE[0] <= value <= BOX_RANGE[1]:
                raise ValueError(tr("A box of faces is {low}–{high} mm in each direction.", low=f"{BOX_RANGE[0]:g}",
                                    high=f"{BOX_RANGE[1]:g}"))
            object.__setattr__(self, name, value)
        object.__setattr__(self, "label", _text(self.label or "", tr("the box's name"), MAX_NAME, empty=True))

    @property
    def size(self) -> tuple[float, float, float]:
        return (self.width, self.height, self.depth)

    def to_json(self) -> dict[str, Any]:
        data = {"width": _clean(self.width), "height": _clean(self.height), "depth": _clean(self.depth)}
        if self.label:
            data["label"] = self.label
        if self.mode != "outer":            # older templates: no key, an outer box
            data["mode"] = self.mode
        return data

    @classmethod
    def from_json(cls, data: Any) -> "TemplateBox":
        if isinstance(data, TemplateBox):
            return data
        if not isinstance(data, dict) or set(data) - {"width", "height", "depth", "label", "mode"} \
                or not set(SIZE_KEYS) <= set(data):
            raise ValueError(tr("Own template: the box of faces needs its width, height and depth."))
        return cls(data["width"], data["height"], data["depth"], data.get("label", ""), data.get("mode", "outer"))


@dataclass(frozen=True)
class TemplatePart:
    """A bound part of the template; its faces name slots (``C1``, ``P2``, ``BOX``) and its role is ``bound_<k>`` for
    the slot ``P<k>``."""
    slot: str
    spec: BoundPart

    def __post_init__(self) -> None:
        match = PART_SLOT.fullmatch(str(self.slot))
        if not match:
            raise ValueError(tr("Own template: unknown slot {slot}.", slot=self.slot))
        spec = BoundPart.from_json(self.spec)
        if spec.role != f"bound_{match.group(1)}":
            spec = replace(spec, role=f"bound_{match.group(1)}")
        object.__setattr__(self, "spec", spec)

    @property
    def number(self) -> int:
        return int(PART_SLOT.fullmatch(self.slot).group(1))

    @property
    def label(self) -> str:
        return self.spec.label or tr("Bound part")

    def to_json(self) -> dict[str, Any]:
        return {"slot": self.slot, "spec": self.spec.to_json()}

    @classmethod
    def from_json(cls, data: Any) -> "TemplatePart":
        if isinstance(data, TemplatePart):
            return data
        if not isinstance(data, dict) or set(data) != {"slot", "spec"}:
            raise ValueError(tr("Own template: a bound part needs its slot and its specification."))
        return cls(data["slot"], BoundPart.from_json(data["spec"]))


# ---------------------------------------------------------------------------------------------- the template
@dataclass(frozen=True)
class OwnTemplate:
    key: str
    name: str
    host: str
    parts: tuple[TemplatePart, ...]
    parameters: tuple[Parameter, ...]
    cabinets: tuple[TemplateCabinet, ...] = ()
    box: TemplateBox | None = None
    description: str = ""
    category: str = "other"
    outline: dict = field(default_factory=dict, compare=True)
    preview: str = ""
    created: str = ""
    made_from: str = ""             # the project it was saved from (its name)

    def __post_init__(self) -> None:
        if not isinstance(self.key, str) or not KEY.fullmatch(self.key):
            raise ValueError(tr("Own template: the key must be lower-case letters, digits and _ (at most 48)."))
        object.__setattr__(self, "name", _text(self.name, tr("the name"), MAX_NAME))
        object.__setattr__(self, "description", _text(self.description or "", tr("the description"), MAX_DESCRIPTION,
                                                      empty=True))
        object.__setattr__(self, "category", _text(self.category or "other", tr("the category"), MAX_CATEGORY))
        object.__setattr__(self, "preview", _text(self.preview or "", tr("the preview"), 400, empty=True))
        object.__setattr__(self, "created", _text(self.created or "", tr("the date"), 40, empty=True))
        object.__setattr__(self, "made_from", _text(self.made_from or "", tr("the project"), 120, empty=True))
        if self.host not in HOSTS:
            raise ValueError(tr("Own template: it stands in a cabinet or in a box of faces."))
        cabinets = tuple(TemplateCabinet.from_json(c) for c in self.cabinets or ())
        box = TemplateBox.from_json(self.box) if self.box is not None else None
        parts = tuple(TemplatePart.from_json(p) for p in self.parts or ())
        parameters = tuple(Parameter.from_json(p) for p in self.parameters or ())
        object.__setattr__(self, "cabinets", cabinets)
        object.__setattr__(self, "box", box)
        object.__setattr__(self, "parts", parts)
        object.__setattr__(self, "parameters", parameters)
        if self.host == "cabinet":
            if not cabinets or cabinets[0].slot != "C1" or box is not None:
                raise ValueError(tr("Own template: a cabinet template starts with its main cabinet C1 and has no box "
                                    "of faces."))
        elif cabinets or box is None:
            raise ValueError(tr("Own template: a box-of-faces template has its box and no cabinet."))
        if len(cabinets) > MAX_CABINETS or len(parts) > MAX_PARTS or len(parameters) > MAX_PARAMETERS:
            raise ValueError(tr("Own template: at most {cabinets} cabinets, {parts} bound parts and {parameters} "
                                "parameters.", cabinets=MAX_CABINETS, parts=MAX_PARTS, parameters=MAX_PARAMETERS))
        if not parts and self.host == "box":
            raise ValueError(tr("Own template: a box of faces needs at least one bound part."))
        slots = [c.slot for c in cabinets] + [p.slot for p in parts]
        if len(set(slots)) != len(slots):
            raise ValueError(tr("Own template: a slot is used twice."))
        if [p.slot for p in parts] != [f"P{i}" for i in range(1, len(parts) + 1)]:
            raise ValueError(tr("Own template: the bound parts are P1, P2 … in order."))
        known = set(slots) | ({BOX} if box is not None else set())
        for index, part in enumerate(parts):
            for slot, ref in part.spec.references():
                if ref.is_plane:
                    continue
                if ref.object not in known:
                    raise ValueError(tr("Own template: {part} is bound to {object}, which is not in the template.",
                                        part=part.label, object=ref.object))
                if ref.object == BOX and ref.role != BOX_ROLE:
                    raise ValueError(tr("Own template: the box of faces has only the part 'inside'."))
                found = PART_SLOT.fullmatch(ref.object)
                if found:
                    copy = COPY_ROLE.fullmatch(ref.role)
                    if copy is None or copy.group(1) != found.group(1):
                        raise ValueError(tr("Own template: {part} names a board of {object} that it does not have.",
                                            part=part.label, object=ref.object))
                    if int(found.group(1)) >= index + 1:
                        raise ValueError(tr("Own template: a bound part stands only on the parts before it."))
        keys = [p.key for p in parameters]
        if len(set(keys)) != len(keys):
            raise ValueError(tr("Own template: a parameter key is used twice."))
        main = "C1" if self.host == "cabinet" else BOX
        for key in SIZE_KEYS:
            found = next((p for p in parameters if p.key == key), None)
            if found is None or found.targets != (Target(main, key),):
                raise ValueError(tr("Own template: width, height and depth are those of the main cabinet or of the "
                                    "box."))
        for parameter in parameters:
            for target in parameter.targets:
                if target.slot not in known:
                    raise ValueError(tr("Own template: unknown slot {slot}.", slot=target.slot))
                if parameter.key not in SIZE_KEYS and target.slot in (main,) and target.field in SIZE_KEYS:
                    raise ValueError(tr("Own template: width, height and depth are those of the main cabinet or of "
                                        "the box."))
                if PART_SLOT.fullmatch(target.slot):
                    _check_field(self.part(target.slot).spec, target.field)
        if not isinstance(self.outline, dict):
            object.__setattr__(self, "outline", {})
        object.__setattr__(self, "outline", read_outline(self.outline))

    # ------------------------------------------------------------------ reading
    def part(self, slot: str) -> TemplatePart:
        found = next((p for p in self.parts if p.slot == slot), None)
        if found is None:
            raise KeyError(slot)
        return found

    def cabinet(self, slot: str) -> TemplateCabinet:
        found = next((c for c in self.cabinets if c.slot == slot), None)
        if found is None:
            raise KeyError(slot)
        return found

    def parameter(self, key: str) -> Parameter | None:
        return next((p for p in self.parameters if p.key == key), None)

    def part_labels(self) -> dict[str, str]:
        return {p.slot: p.label for p in self.parts}

    def defaults(self) -> dict[str, float]:
        return {p.key: p.default for p in self.parameters}

    @property
    def size(self) -> tuple[float, float, float]:
        """Width, height and depth as saved."""
        values = self.defaults()
        return tuple(values[key] for key in SIZE_KEYS)

    @property
    def category_name(self) -> str:
        return category_name(self.category)

    # ------------------------------------------------------------------ storage
    def to_json(self) -> dict[str, Any]:
        data: dict[str, Any] = {"key": self.key, "name": self.name, "description": self.description,
                                "category": self.category, "host": self.host}
        if self.cabinets:
            data["cabinets"] = [c.to_json() for c in self.cabinets]
        if self.box is not None:
            data["box"] = self.box.to_json()
        data["parts"] = [p.to_json() for p in self.parts]
        data["parameters"] = [p.to_json() for p in self.parameters]
        if self.outline:
            data["outline"] = self.outline
        for key in ("preview", "created", "made_from"):
            if getattr(self, key):
                data[key] = getattr(self, key)
        return data

    @classmethod
    def from_json(cls, data: Any) -> "OwnTemplate":
        if isinstance(data, OwnTemplate):
            return data
        known = {"key", "name", "description", "category", "host", "cabinets", "box", "parts", "parameters",
                 "outline", "preview", "created", "made_from"}
        if not isinstance(data, dict) or not {"key", "name", "host", "parts", "parameters"} <= set(data):
            raise ValueError(tr("Own template: it needs a key, a name, a host, bound parts and parameters."))
        unknown = set(data) - known
        if unknown:
            raise ValueError(tr("Own template: unknown fields {names}.", names=", ".join(sorted(unknown))))
        if not isinstance(data["parts"], list) or not isinstance(data["parameters"], list) \
                or not isinstance(data.get("cabinets", []), list):
            raise ValueError(tr("The own template could not be read."))
        try:
            return cls(data["key"], data["name"], data["host"], tuple(data["parts"]), tuple(data["parameters"]),
                       tuple(data.get("cabinets", ())), data.get("box"), data.get("description", ""),
                       data.get("category", "other"), data.get("outline") or {}, data.get("preview", ""),
                       data.get("created", ""), data.get("made_from", ""))
        except TypeError as exc:
            raise ValueError(tr("The own template could not be read.")) from exc


def _check_field(spec: BoundPart, name: str) -> None:
    mode = spec.layout.mode
    if name == "count" and mode not in ("spread", "step", "step_centred"):
        raise ValueError(tr("Own template: only copies spread or repeated have a number of copies."))
    if name == "step" and mode not in ("step", "step_centred"):
        raise ValueError(tr("Own template: only repeated copies have a step."))
    if name == "end_gap" and spec.layout.end is None:
        raise ValueError(tr("Own template: this bound part has no end face."))


def read_outline(data: Any) -> dict[str, Any]:
    """The picture's data: ``size`` [w, h] and ``boards`` [[x, z, w, h, kind] …] seen from the front (mm)."""
    if not data:
        return {}
    if not isinstance(data, dict) or set(data) - {"size", "boards"} or not isinstance(data.get("boards"), list):
        raise ValueError(tr("Own template: the picture could not be read."))
    size = data.get("size") or [0, 0]
    if not isinstance(size, list) or len(size) != 2:
        raise ValueError(tr("Own template: the picture could not be read."))
    boards = []
    for item in data["boards"][:400]:
        if not isinstance(item, list) or len(item) != 5 or item[4] not in OUTLINE_KINDS:
            raise ValueError(tr("Own template: the picture could not be read."))
        boards.append([_clean(_number(v, "outline")) for v in item[:4]] + [item[4]])
    return {"size": [_clean(_number(v, "outline")) for v in size], "boards": boards}


# ---------------------------------------------------------------------------------------------- making it again
@dataclass(frozen=True)
class Instance:
    """A template with its values: the cabinets (slot, label, specification, place relative to the main cabinet),
    the box of faces (width, height, depth) and the bound parts (slot, specification with slot faces)."""
    template: OwnTemplate
    values: dict
    cabinets: tuple = ()
    box: tuple[float, float, float] | None = None
    parts: tuple[tuple[str, BoundPart], ...] = ()


def values_of(template: OwnTemplate, given: dict[str, Any] | None) -> dict[str, float]:
    """Every parameter's value: the one given (checked against its range) or its default."""
    given = dict(given or {})
    unknown = set(given) - {p.key for p in template.parameters}
    if unknown:
        raise ValueError(tr("{template}: unknown parameters {names}.", template=template.name,
                            names=", ".join(sorted(unknown))))
    labels = template.part_labels()
    return {p.key: p.check(given[p.key], labels) if p.key in given and given[p.key] is not None else p.default
            for p in template.parameters}


def instantiate(template: OwnTemplate, given: dict[str, Any] | None = None) -> Instance:
    """The template with the values given (refused with the reason when a value is out of its range or a cabinet or
    a bound part cannot take it)."""
    values = values_of(template, given)
    changes: dict[str, dict[str, float]] = {}
    for parameter in template.parameters:
        for target in parameter.targets:
            changes.setdefault(target.slot, {})[target.field] = values[parameter.key]
    cabinets = []
    if template.cabinets:
        main = template.cabinets[0]
        old = main.cabinet()
        new = main.cabinet(**changes.get("C1", {}))
        shift = {"x": new.width - old.width, "z": new.height - old.height, "y": new.depth - old.depth}
        limits = {"x": old.width, "z": old.height, "y": old.depth}
        for cabinet in template.cabinets:
            spec = cabinet.cabinet(**changes.get(cabinet.slot, {}))
            placement = dict(cabinet.placement)
            if cabinet.slot != "C1":
                for axis in ("x", "y", "z"):
                    if placement[axis] >= limits[axis] - NEXT_TO:
                        placement[axis] += shift[axis]
            cabinets.append((cabinet.slot, cabinet.label, spec, placement))
    box = None
    if template.box is not None:
        sizes = changes.get(BOX, {})
        box = TemplateBox(*(sizes.get(key, getattr(template.box, key)) for key in SIZE_KEYS)).size
    parts = []
    for part in template.parts:
        spec = part.spec
        wanted = changes.get(part.slot, {})
        if wanted:
            layout = spec.layout
            if "count" in wanted:
                layout = replace(layout, count=int(wanted["count"]))
            if "step" in wanted:
                layout = replace(layout, step=wanted["step"])
            if "start_gap" in wanted:
                layout = replace(layout, start=replace(layout.start, gap=wanted["start_gap"]))
            if "end_gap" in wanted and layout.end is not None:
                layout = replace(layout, end=replace(layout.end, gap=wanted["end_gap"]))
            spec = replace(spec, layout=type(layout).from_json(layout.to_json()))
        parts.append((part.slot, spec))
    return Instance(template, values, tuple(cabinets), box, tuple(parts))


def rename(spec: BoundPart, objects: dict[str, str], numbers: dict[str, int] | None = None,
           faces: dict[str, FaceRef] | None = None) -> BoundPart:
    """The specification with its objects renamed (``objects``: old name → new name), the boards of renamed bound
    parts renumbered (``numbers``: old object name → the new part's number, ``bound_3_01`` → ``bound_7_01``) and
    single faces replaced (``faces``: face text → new face, e.g. a wall's face becoming a face of the box)."""
    numbers = numbers or {}
    faces = faces or {}

    def face(ref: FaceRef) -> FaceRef:
        if ref.text() in faces:
            return faces[ref.text()]
        if ref.is_plane:
            return ref
        role = ref.role
        if ref.object in numbers:
            match = COPY_ROLE.fullmatch(role)
            if match:
                role = f"bound_{numbers[ref.object]}_{match.group(2)}"
        return FaceRef(objects.get(ref.object, ref.object), role, ref.side)

    def anchor(value: Anchor | None) -> Anchor | None:
        return None if value is None else replace(value, face=face(value.face))
    layout = replace(spec.layout, start=anchor(spec.layout.start), end=anchor(spec.layout.end))
    return replace(spec, layout=layout, a=replace(spec.a, first=anchor(spec.a.first), second=anchor(spec.a.second)),
                   b=replace(spec.b, first=anchor(spec.b.first), second=anchor(spec.b.second)))


def bind(instance: Instance, slot: str, objects: dict[str, str], numbers: dict[str, int]) -> BoundPart:
    """A part of an instance with the real objects: ``objects`` slot → FreeCAD name, ``numbers`` part slot → its
    production number (its role ``bound_<n>``)."""
    spec = dict(instance.parts)[slot]
    spec = rename(spec, objects, {s: n for s, n in numbers.items() if PART_SLOT.fullmatch(s)})
    return replace(spec, role=f"bound_{numbers[slot]}")


# ---------------------------------------------------------------------------------------------- the library
def library_data(templates: Iterable[OwnTemplate], name: str = "") -> dict[str, Any]:
    data: dict[str, Any] = {"format": FORMAT, "version": VERSION}
    if name:
        data["name"] = name
    data["templates"] = [t.to_json() for t in templates]
    return data


def read_library(data: Any) -> list[OwnTemplate]:
    """An own template file: strict (unknown fields and doubled keys refused, a later version refused)."""
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise ValueError(tr("This is not a Freeniture own template file."))
    version = data.get("version")
    if isinstance(version, bool) or not isinstance(version, int) or version < 1:
        raise ValueError(tr("The own template file could not be read."))
    if version > VERSION:
        raise ValueError(tr("This own template file was written by a newer Freeniture (version {version}).",
                            version=version))
    if set(data) - {"format", "version", "name", "templates"} or not isinstance(data.get("templates"), list):
        raise ValueError(tr("The own template file could not be read."))
    templates = []
    for item in data["templates"]:
        try:
            templates.append(OwnTemplate.from_json(item))
        except ValueError as exc:
            name = item.get("name", "?") if isinstance(item, dict) else "?"
            raise ValueError(tr("Own template '{name}': {problem}", name=name, problem=str(exc))) from exc
    keys = [t.key for t in templates]
    if len(set(keys)) != len(keys):
        raise ValueError(tr("The own template file names a key twice."))
    return templates


def find(templates: Iterable[OwnTemplate], key: str) -> OwnTemplate | None:
    return next((t for t in templates if t.key == key), None)


@dataclass(frozen=True)
class ImportResult:
    added: tuple[str, ...]
    replaced: tuple[str, ...]
    conflicts: tuple[str, ...]          # same key, other content: left as it was
    unchanged: tuple[str, ...]
    copied: tuple[tuple[str, str], ...]  # (key in the file, key given) of conflicts added as copies
    templates: tuple[OwnTemplate, ...]  # the workshop's templates afterwards


def import_templates(own: Iterable[OwnTemplate], incoming: Iterable[OwnTemplate], replace_existing: bool = False,
                     copies: bool = False) -> ImportResult:
    """A file's templates added to the workshop's: a template with a known key and other content is never replaced
    silently — only with ``replace_existing``, or kept beside it as a copy with ``copies`` (a new key and name)."""
    current = {t.key: t for t in own}
    order = list(current)
    added, replaced, conflicts, unchanged, copied = [], [], [], [], []
    for template in incoming:
        old = current.get(template.key)
        if old is None:
            current[template.key] = template
            order.append(template.key)
            added.append(template.key)
        elif old == template:
            unchanged.append(template.key)
        elif replace_existing:
            current[template.key] = template
            replaced.append(template.key)
        elif copies:
            key = unique_key(template.key, current)
            name = unique_name(template.name, [t.name for t in current.values()])
            current[key] = replace(template, key=key, name=name)
            order.append(key)
            copied.append((template.key, key))
        else:
            conflicts.append(template.key)
    return ImportResult(tuple(added), tuple(replaced), tuple(conflicts), tuple(unchanged), tuple(copied),
                        tuple(current[key] for key in order))


__all__ = ["BOX", "BOX_ROLE", "CATEGORIES", "FORMAT", "Instance", "OwnTemplate", "Parameter", "Target",
           "TemplateBox", "TemplateCabinet", "TemplatePart", "bind", "category_name", "find", "import_templates",
           "instantiate", "library_data", "read_library", "rename", "slug", "unique_key", "unique_name", "values_of"]
