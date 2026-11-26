"""Kitchen appliances: the editable catalogue of appliance types and their stand-ins in the model.

Pure Python, shared with FreeCAD 3.11. An appliance is never a separate kind of object: it lives in
a unit of the run, so placement, worktops, IDs, Undo and the outputs need no second pipeline.

- **gap** types (freestanding fridge, washing machine, dishwashers, cooker, chimney hood) stand in
  an appliance slot: a unit with ``unit_type="gap"`` and no carcass. A fully integrated dishwasher's
  slot has a decor front panel and a plinth (cut-list parts); the worktop may pass over a slot.
- **niche** types (built-in ovens, microwaves, fridges, integrated hoods) stand in an appliance
  cabinet whose niche sizes follow the appliance (``Cabinet.niche_heights`` …).
- **cutout** types (hobs, sinks) sit in the worktop cut-out of a base cabinet.

The stand-ins (``appliance_fittings``) are built from the unit's own fields only, never from the
catalogue, so a file opens and recomputes the same everywhere; a catalogue key's first word is
the appliance kind (``oven_60`` is an oven). Sizes are common European values, not a standard:
the appliance's installation sheet always wins.
"""
from dataclasses import asdict, dataclass, replace
import math
import re
from typing import Any, Iterable

from mobilya.i18n import tr
from .cabinet import CUTOUT_BODY, Cabinet, appliance_keys
from .fittings import Fitting, Solid

KINDS = ("oven", "microwave", "dishwasher", "fridge", "washer", "cooker", "hob", "sink", "hood")
KIND_NAMES = {"oven": "Oven", "microwave": "Microwave", "dishwasher": "Dishwasher", "fridge": "Fridge",
              "washer": "Washing machine", "cooker": "Cooker", "hob": "Hob", "sink": "Sink", "hood": "Cooker hood"}
MOUNTS = ("gap", "niche", "cutout")
MOUNT_NAMES = {"gap": "Slot in the run", "niche": "In an appliance cabinet", "cutout": "In the worktop"}
HEAT_KINDS = ("oven", "hob", "cooker")
DROP_DOOR_KINDS = ("oven", "dishwasher", "cooker")    # doors that fold down in front of the unit
KEY_PATTERN = re.compile(r"[a-z]+(_[a-z0-9]+)+")
FRONT_PLATE = 20.0          # the front of an oven or microwave stand-in, in front of the carcass
SIDE_PLAY = 2.0             # stand-in body to the niche sides
HOB_RIM = 15.0              # a hob's glass is this much larger than its cut-out on every side
HOB_BODY = CUTOUT_BODY["hob"]
SINK_RIM = 10.0
SINK_BOWL = CUTOUT_BODY["sink"]
HOOD_CANOPY = 120.0         # chimney hood: canopy height; the chimney goes up to the top of the slot
HOOD_CHIMNEY = (280.0, 250.0)   # chimney width and depth
HOOD_ABOVE_HOB = 650.0      # underside of a hood above an electric/induction hob (gas: 750, see the manual)
HOOD_ABOVE_GAS = 750.0      # K+: above a gas hob, when the hood's datasheet gives nothing else
DUCT_CLEARANCE = 10.0       # K+: the duct hole through a hood cabinet is this much wider than the duct


def kind_of(key: str) -> str:
    """The appliance kind from a catalogue key's first word ("" when it is not a known kind)."""
    kind = (key or "").split("_", 1)[0]
    return kind if kind in KINDS else ""


def kind_name(kind: str) -> str:
    return tr(KIND_NAMES.get(kind, "Appliance")) if kind else tr("Appliance")


def mount_name(mount: str) -> str:
    return tr(MOUNT_NAMES[mount])


def _positive(name: str, value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
        raise ValueError(tr("Appliance catalogue: {name} must be a positive size in mm.", name=name))
    return float(value)


def _pair(name: str, values: object, count: int = 2, ordered: bool = True) -> tuple[float, ...]:
    values = tuple(values or ())
    if not values:
        return ()
    if len(values) != count:
        raise ValueError(tr("Appliance catalogue: {name} must be {count} sizes in mm.", name=name, count=count))
    result = tuple(_positive(name, v) for v in values)
    if ordered and result[0] > result[1]:
        raise ValueError(tr("Appliance catalogue: {name}: the smallest size comes first.", name=name))
    return result


@dataclass(frozen=True)
class ApplianceType:
    """One entry of the appliance catalogue (shipped defaults, or the user's own in materials.local.json)."""
    key: str
    name: str                       # English source text for shipped entries; the user's own text otherwise
    mount: str                      # gap | niche | cutout
    width: float                    # the appliance itself
    height: float
    depth: float
    slot: float = 0.0               # gap: width of the slot in the run (0 = the appliance width)
    niche_width: tuple = ()         # niche: (min, max) clear width between the cabinet sides
    niche_height: tuple = ()        # niche: (min, max) clear height of the niche
    niche_default: float = 0.0      # niche: the height Freeniture builds
    niche_depth: float = 0.0        # niche: least depth from the front of the carcass
    adjust: tuple = ()              # gap: (min, max) height of adjustable feet (dishwashers)
    cutout: tuple = ()              # cutout: (width, depth) of the worktop cut-out
    under_counter: bool = False     # gap: the worktop passes over it
    integrated: bool = False        # gap: a decor front panel and the plinth in front of it
    hinge: str = ""                 # side-hinged door: "left" | "right" seen from the front ("" = none or two)
    known: bool = True              # False: the key is not in the catalogue (an older or foreign file)
    # Stage K+: from the appliance's datasheet.
    duct: float = 0.0               # hood: the duct (exhaust pipe) diameter; its cabinet gets a hole for it
    above_hob: tuple = ()           # hood: (electric/induction, gas) least height of its underside above the hob
    chimney: tuple = ()             # chimney hood: (lowest, highest) height with its chimney, underside to the top
    gas: bool = False               # hob or cooker: burns gas (needs a gas point; a hood hangs higher over it)

    def __post_init__(self) -> None:
        if not isinstance(self.key, str) or not KEY_PATTERN.fullmatch(self.key) or not kind_of(self.key):
            raise ValueError(tr("Appliance catalogue: the key {key} must start with an appliance kind, e.g. "
                                "oven_60.", key=self.key))
        if not isinstance(self.name, str) or not 0 < len(self.name.strip()) <= 120:
            raise ValueError(tr("Appliance catalogue: every appliance needs a name of 1–120 characters."))
        if self.mount not in MOUNTS:
            raise ValueError(tr("Appliance catalogue: {key} must be a slot, a niche or a cut-out appliance.",
                                key=self.key))
        for name in ("width", "height", "depth"):
            object.__setattr__(self, name, _positive(name, getattr(self, name)))
        if self.slot:
            object.__setattr__(self, "slot", _positive("slot", self.slot))
        object.__setattr__(self, "niche_width", _pair("niche_width", self.niche_width))
        object.__setattr__(self, "niche_height", _pair("niche_height", self.niche_height))
        object.__setattr__(self, "adjust", _pair("adjust", self.adjust))
        object.__setattr__(self, "cutout", _pair("cutout", self.cutout, 2, ordered=False))
        if self.mount == "niche":
            if not self.niche_width or not self.niche_height:
                raise ValueError(tr("Appliance catalogue: {key} needs its niche width and height.", key=self.key))
            default = self.niche_default or self.niche_height[1]
            object.__setattr__(self, "niche_default", min(max(float(default), self.niche_height[0]),
                                                          self.niche_height[1]))
            object.__setattr__(self, "niche_depth", float(self.niche_depth or self.depth))
        if self.mount == "cutout" and not self.cutout:
            raise ValueError(tr("Appliance catalogue: {key} needs its cut-out size.", key=self.key))
        if self.hinge not in ("", "left", "right"):
            raise ValueError(tr("Appliance catalogue: the door hinge is left, right or none."))
        if isinstance(self.duct, bool) or not isinstance(self.duct, (int, float)) or not math.isfinite(self.duct) \
                or not (self.duct == 0 or 50 <= self.duct <= 300):
            raise ValueError(tr("Appliance catalogue: the duct is 0 (none) or 50–300 mm across."))
        object.__setattr__(self, "duct", float(self.duct))
        object.__setattr__(self, "above_hob", _pair("above_hob", self.above_hob))
        object.__setattr__(self, "chimney", _pair("chimney", self.chimney))
        if not isinstance(self.gas, bool):
            raise ValueError(tr("Appliance catalogue: gas is true or false."))

    @property
    def kind(self) -> str:
        return kind_of(self.key)

    @property
    def title(self) -> str:
        """The name in the interface language (shipped names are translated, the user's own are not)."""
        return tr(self.name)

    @property
    def slot_width(self) -> float:
        return self.slot or self.width

    @property
    def heat(self) -> bool:
        return self.kind in HEAT_KINDS

    def hood_height(self, gas: bool = False) -> float:
        """K+: the least height of a hood's underside above the hob (its datasheet, else the usual values)."""
        if self.above_hob:
            return self.above_hob[1 if gas else 0]
        return HOOD_ABOVE_GAS if gas else HOOD_ABOVE_HOB

    @property
    def drop_door(self) -> bool:
        return self.kind in DROP_DOOR_KINDS

    def to_json(self) -> dict[str, Any]:
        data = asdict(self)
        data.pop("known", None)
        return {k: list(v) if isinstance(v, tuple) else v for k, v in data.items()}

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> "ApplianceType":
        fields = cls.__dataclass_fields__
        return cls(**{k: tuple(v) if isinstance(v, list) else v for k, v in data.items()
                      if k in fields and k != "known"})


def _t(key, name, mount, size, **values) -> ApplianceType:
    return ApplianceType(key, name, mount, *size, **values)


DEFAULT_APPLIANCES = (
    _t("oven_60", "Built-in oven 60 cm", "niche", (595, 595, 548), niche_width=(560, 568), niche_height=(595, 600),
       niche_default=600, niche_depth=550),
    _t("oven_compact_45", "Compact oven 45 cm", "niche", (595, 455, 548), niche_width=(560, 568),
       niche_height=(450, 455), niche_default=455, niche_depth=550),
    _t("microwave_38", "Built-in microwave, 38 cm niche", "niche", (594, 382, 320), niche_width=(560, 568),
       niche_height=(362, 382), niche_default=380, niche_depth=300),
    _t("microwave_45", "Built-in microwave, 45 cm niche", "niche", (595, 455, 400), niche_width=(560, 568),
       niche_height=(450, 455), niche_default=455, niche_depth=550),
    _t("dishwasher_60_integrated", "Fully integrated dishwasher 60 cm", "gap", (598, 815, 550), slot=600,
       adjust=(815, 875), under_counter=True, integrated=True),
    _t("dishwasher_45_integrated", "Fully integrated dishwasher 45 cm", "gap", (448, 815, 550), slot=450,
       adjust=(815, 875), under_counter=True, integrated=True),
    _t("dishwasher_60_free", "Freestanding dishwasher 60 cm", "gap", (600, 845, 600), slot=600,
       under_counter=True),
    _t("dishwasher_45_free", "Freestanding dishwasher 45 cm", "gap", (450, 845, 600), slot=450,
       under_counter=True),
    _t("fridge_builtin_178", "Built-in fridge, 178 cm niche", "niche", (540, 1772, 545), niche_width=(560, 570),
       niche_height=(1772, 1788), niche_default=1780, niche_depth=550, hinge="right"),
    _t("fridge_builtin_122", "Built-in fridge, 122 cm niche", "niche", (540, 1218, 545), niche_width=(560, 570),
       niche_height=(1218, 1224), niche_default=1220, niche_depth=550, hinge="right"),
    _t("fridge_builtin_88", "Built-in fridge, 88 cm niche", "niche", (540, 873, 545), niche_width=(560, 570),
       niche_height=(874, 880), niche_default=880, niche_depth=550, hinge="right"),
    _t("fridge_free_60", "Freestanding fridge 60 cm", "gap", (600, 1860, 660), slot=620, hinge="right"),
    _t("fridge_free_70", "Freestanding fridge 70 cm", "gap", (700, 2030, 680), slot=720, hinge="right"),
    _t("fridge_side_by_side", "Side-by-side fridge 91 cm", "gap", (910, 1790, 720), slot=940),
    _t("washer_60", "Washing machine 60 cm", "gap", (597, 850, 600), slot=600, under_counter=True),
    _t("cooker_60", "Freestanding cooker 60 cm", "gap", (600, 850, 600), slot=600),
    _t("hob_60", "Hob 60 cm", "cutout", (590, 520, 55), cutout=(560, 490)),
    _t("hob_75", "Hob 75 cm", "cutout", (770, 520, 55), cutout=(750, 490)),
    _t("hob_90", "Hob 90 cm", "cutout", (900, 520, 55), cutout=(860, 490)),
    _t("hob_60_gas", "Gas hob 60 cm", "cutout", (590, 510, 45), cutout=(560, 480), gas=True),
    _t("sink_single", "Sink, one bowl", "cutout", (580, 480, 180), cutout=(560, 460)),
    _t("sink_drainer", "Sink with drainer", "cutout", (780, 480, 180), cutout=(760, 460)),
    _t("sink_double", "Double bowl sink", "cutout", (880, 500, 180), cutout=(860, 480)),
    _t("hood_chimney_60", "Chimney hood 60 cm", "gap", (598, 620, 500), slot=600, duct=150, above_hob=(650, 750),
       chimney=(640, 1100)),
    _t("hood_chimney_90", "Chimney hood 90 cm", "gap", (898, 620, 500), slot=900, duct=150, above_hob=(650, 750),
       chimney=(640, 1100)),
    _t("hood_integrated_60", "Integrated hood 60 cm (in a wall cabinet)", "niche", (560, 200, 290),
       niche_width=(560, 568), niche_height=(180, 300), niche_default=200, niche_depth=290, duct=150,
       above_hob=(650, 750)),
)
DEFAULTS_BY_KEY = {a.key: a for a in DEFAULT_APPLIANCES}


def find_type(types: Iterable[ApplianceType], key: str) -> ApplianceType | None:
    return next((a for a in types if a.key == key), None)


def merge_types(base: Iterable[ApplianceType], local: Iterable[ApplianceType]) -> list[ApplianceType]:
    """Shipped types with the user's own: a local entry replaces the shipped one with the same key."""
    merged = {a.key: a for a in base}
    for item in local:
        merged[item.key] = replace(item, known=True)
    return list(merged.values())


def copy_key(types: Iterable[ApplianceType], kind: str) -> str:
    """A new, unused key for the user's own appliance of a kind: ``oven_own_1``, ``oven_own_2``…"""
    keys = {a.key for a in types}
    number = 1
    while f"{kind}_own_{number}" in keys:
        number += 1
    return f"{kind}_own_{number}"


# --- stand-ins in the model --------------------------------------------------------------
# Every kind has its own colour and the details that tell it apart at a glance (a fridge's door handles and the
# line between its doors, a washing machine's round door, the burners of a hob, the bowl and the tap of a sink…).
# The details are fused to the body: each stand-in stays one solid.
TONES = {"oven": (0.20, 0.21, 0.23), "microwave": (0.50, 0.52, 0.55), "dishwasher": (0.84, 0.85, 0.87),
         "fridge": (0.96, 0.97, 0.98), "washer": (0.93, 0.94, 0.96), "cooker": (0.42, 0.44, 0.47),
         "hob": (0.07, 0.07, 0.09), "sink": (0.76, 0.79, 0.82), "hood": (0.66, 0.68, 0.71)}
DEFAULT_TONE = (0.66, 0.68, 0.70)
HANDLE = 22.0               # handle bars: thickness, and how far they stand out of the front
DETAIL = 1.0                # details reach this far into the body (so they fuse with it)
SINK_WALL = 2.0
SINK_LEDGE = 25.0           # the rim's flat edge round each bowl
TAP = (35.0, 220.0)         # sink tap: diameter, height
SPOUT = (22.0, 160.0)
UP = (0.0, 0.0, 1.0)
OUT = (0.0, -1.0, 0.0)


def tone(kind: str) -> tuple[float, float, float]:
    return TONES.get(kind, DEFAULT_TONE)


def _box(origin, size) -> Solid:
    return Solid("box", tuple(round(float(v), 6) + 0.0 for v in origin), tuple(round(float(v), 6) + 0.0 for v in size))


def _cylinder(origin, diameter: float, length: float, direction=UP) -> Solid:
    return Solid("cylinder", tuple(round(float(v), 6) + 0.0 for v in origin), (float(diameter), float(length), 0.0),
                 direction)


def _label(kind: str) -> str:
    return tr("{appliance} (stand-in)", appliance=kind_name(kind))


def _front_details(kind: str, key: str, x0: float, front: float, z0: float, width: float,
                   height: float) -> list[Solid]:
    """The details on the front face (at y = ``front``) of a body x0..x0+width, z0..z0+height."""
    out = front - HANDLE                    # handle bars stand out of the front, reaching DETAIL into it
    reach = HANDLE + DETAIL
    if kind == "fridge":
        if "side_by_side" in key:            # two doors side by side: a line between them, two handles in the middle
            middle = x0 + width / 2
            return [_box((middle - 3, front - 2, z0 + 20), (6, 2 + DETAIL, height - 40)),
                    _box((middle - 40, out, z0 + height * 0.35), (HANDLE, reach, height * 0.4)),
                    _box((middle + 40 - HANDLE, out, z0 + height * 0.35), (HANDLE, reach, height * 0.4))]
        edge = x0 + 35                       # the doors open on the left (hinged right)
        if height <= 1200:                   # one door
            return [_box((edge, out, z0 + height * 0.45), (HANDLE, reach, height * 0.35))]
        split = z0 + height * 0.38           # a freezer door below the fridge door
        return [_box((x0 + 2, front - 3, split - 3), (width - 4, 3 + DETAIL, 6)),
                _box((edge, out, split + 60), (HANDLE, reach, height * 0.3)),
                _box((edge, out, split - 60 - height * 0.12), (HANDLE, reach, height * 0.12))]
    if kind == "dishwasher":                 # a control strip along the top, a handle bar under it
        return [_box((x0, front - 6, z0 + height - 90), (width, 6 + DETAIL, 80)),
                _box((x0 + width * 0.3, out, z0 + height - 140), (width * 0.4, reach, 18))]
    if kind == "washer":                     # the round door and the control strip
        diameter = min(width * 0.55, height * 0.5)
        centre = (x0 + width / 2, front + DETAIL, z0 + height * 0.42)
        return [_cylinder(centre, diameter, 14 + DETAIL, OUT), _cylinder(centre, diameter * 0.7, 24 + DETAIL, OUT),
                _box((x0, front - 5, z0 + height - 100), (width, 5 + DETAIL, 90))]
    if kind == "cooker":                     # the oven door handle, knobs on the control strip
        solids = [_box((x0 + 40, out, z0 + height * 0.62), (width - 80, reach, 16)),
                  _box((x0, front - 8, z0 + height - 100), (width, 8 + DETAIL, 80))]
        for k in range(4):
            solids.append(_cylinder((x0 + width * (0.2 + 0.2 * k), front - 8 + DETAIL, z0 + height - 60), 30,
                                    18 + DETAIL, OUT))
        return solids
    if kind == "oven":                       # a long handle bar over the door, two knobs above it
        top = z0 + height
        solids = [_box((x0 + 40, out, top - 95), (width - 80, reach, 16))]
        if height > 300:
            solids += [_cylinder((x0 + width * f, front + DETAIL, top - 40), 30, 15 + DETAIL, OUT) for f in (0.15, 0.85)]
        return solids
    if kind == "microwave":                  # the control column on the right, the door handle beside it
        right = x0 + width
        return [_box((right - 130, front - 4, z0 + 20), (110, 4 + DETAIL, height - 40)),
                _box((right - 160, out, z0 + height * 0.2), (HANDLE, reach, height * 0.6))]
    return []


def _top_details(kind: str, x0: float, y0: float, top: float, width: float, depth: float) -> list[Solid]:
    """Burners on the top of a cooker (x0..x0+width, y0..y0+depth at height ``top``)."""
    if kind != "cooker":
        return []
    return [_cylinder((x0 + width * fx, y0 + depth * fy, top - DETAIL), d, 12 + DETAIL)
            for fx, fy, d in ((0.28, 0.3, 90), (0.72, 0.3, 70), (0.28, 0.72, 70), (0.72, 0.72, 90))]


def _slot(cabinet: Cabinet) -> list[Fitting]:
    kind = kind_of(cabinet.appliance)
    if not cabinet.appliance:
        return []
    width, height, depth = cabinet.appliance_body()
    x0 = (cabinet.width - width) / 2
    y0 = cabinet.depth - depth           # against the wall; a deeper appliance stands out in front
    if kind == "hood":
        canopy = min(HOOD_CANOPY, height)
        solids = [_box((x0, y0, 0.0), (width, depth, canopy))]
        if height - canopy > 1:
            chimney_w, chimney_d = min(HOOD_CHIMNEY[0], width / 2), min(HOOD_CHIMNEY[1], depth / 2)
            solids.append(_box(((cabinet.width - chimney_w) / 2, cabinet.depth - chimney_d, canopy),
                               (chimney_w, chimney_d, height - canopy)))
    else:
        solids = [_box((x0, y0, 0.0), (width, depth, height))]
        if not cabinet.door_count:           # behind a decor front panel nothing of it shows
            solids += _front_details(kind, cabinet.appliance, x0, y0, 0.0, width, height)
        solids += _top_details(kind, x0, y0, height, width, depth)
    return [Fitting("slot::appliance", "appliance", "", "appliance", _label(kind), tuple(solids), tone(kind))]


def _niches(cabinet: Cabinet) -> list[Fitting]:
    result = []
    t = cabinet.panel_thickness
    keys = appliance_keys(cabinet.niche_appliances) if cabinet.niche_appliances else ()
    inner = cabinet.width - 2 * t - 2 * SIDE_PLAY
    body_depth = max(cabinet.interior_depth - 10.0, 50.0)
    for index, ((low, high), key) in enumerate(zip(cabinet.niche_levels(), keys), 1):
        if not key:
            continue
        kind = kind_of(key)
        solids = []
        if cabinet.niche_door:
            solids.append(_box((t + SIDE_PLAY, 5.0, low), (inner, body_depth - 5.0, high - low - 2.0)))
        else:
            gap = cabinet.front_gap
            solids.append(_box((t + SIDE_PLAY, 0.0, low + 1.0), (inner, body_depth, high - low - 2.0)))
            solids.append(_box((gap / 2, -FRONT_PLATE, low + gap / 2),
                               (cabinet.width - gap, FRONT_PLATE, high - low - gap)))
            solids += _front_details(kind, key, gap / 2, -FRONT_PLATE, low + gap / 2, cabinet.width - gap,
                                     high - low - gap)
        result.append(Fitting(f"niche_{index}::appliance", "appliance", "", "appliance", _label(kind),
                              tuple(solids), tone(kind)))
    return result


def _hob(x0: float, x1: float, y0: float, y1: float, top: float, gas: bool) -> tuple[Solid, ...]:
    """The glass (or the steel top of a gas hob), the body under it and four burners."""
    solids = [_box((x0 - HOB_RIM, y0 - HOB_RIM, top), (x1 - x0 + 2 * HOB_RIM, y1 - y0 + 2 * HOB_RIM, 6.0)),
              _box((x0 + 1, y0 + 1, top - HOB_BODY), (x1 - x0 - 2, y1 - y0 - 2, HOB_BODY))]
    width, depth = x1 - x0, y1 - y0
    for fx, fy, share in ((0.27, 0.3, 0.30), (0.73, 0.3, 0.22), (0.27, 0.72, 0.22), (0.73, 0.72, 0.30)):
        diameter = min(width, depth) * share
        x, y = x0 + width * fx, y0 + depth * fy
        if gas:                              # a burner ring with its cap: they stand up
            solids += [_cylinder((x, y, top + 5.0), diameter, 14.0), _cylinder((x, y, top + 18.0), diameter * 0.55, 10.0)]
        else:                                # the cooking zones on the glass: thin discs
            solids.append(_cylinder((x, y, top + 5.0), diameter, 2.0))
    return tuple(solids)


def _sink(key: str, x0: float, x1: float, y0: float, y1: float, top: float) -> tuple[Solid, ...]:
    """The rim round the bowls (and the drainer), bowls open at the top, and the tap behind them."""
    width = x1 - x0
    if "double" in key:
        middle = (x0 + x1) / 2
        bowls = [(x0 + SINK_LEDGE, middle - SINK_LEDGE / 2), (middle + SINK_LEDGE / 2, x1 - SINK_LEDGE)]
    elif "drainer" in key:                   # the bowl on the right, the drainer on the left
        bowls = [(x1 - SINK_LEDGE - width * 0.5, x1 - SINK_LEDGE)]
    else:
        bowls = [(x0 + SINK_LEDGE, x1 - SINK_LEDGE)]
    by0, by1 = y0 + SINK_LEDGE, y1 - SINK_LEDGE
    rim_x0, rim_x1, rim_y0, rim_y1 = x0 - SINK_RIM, x1 + SINK_RIM, y0 - SINK_RIM, y1 + SINK_RIM
    plate = 2.0
    # The rim plate as strips round the bowl openings: in front of and behind them, and between them.
    solids = [_box((rim_x0, rim_y0, top), (rim_x1 - rim_x0, by0 - rim_y0 + DETAIL, plate)),
              _box((rim_x0, by1 - DETAIL, top), (rim_x1 - rim_x0, rim_y1 - by1 + DETAIL, plate))]
    edges = [rim_x0, *[x for bowl in bowls for x in bowl], rim_x1]
    for left, right in zip(edges[::2], edges[1::2]):
        solids.append(_box((left - DETAIL, by0, top), (right - left + 2 * DETAIL, by1 - by0, plate)))
    depth = SINK_BOWL
    for left, right in bowls:                # four walls and a bottom: a bowl one can look into
        solids += [_box((left, by0, top - depth), (SINK_WALL, by1 - by0, depth + DETAIL)),
                   _box((right - SINK_WALL, by0, top - depth), (SINK_WALL, by1 - by0, depth + DETAIL)),
                   _box((left, by0, top - depth), (right - left, SINK_WALL, depth + DETAIL)),
                   _box((left, by1 - SINK_WALL, top - depth), (right - left, SINK_WALL, depth + DETAIL)),
                   _box((left, by0, top - depth), (right - left, by1 - by0, SINK_WALL))]
    if "drainer" in key:                     # ribs on the drainer
        left, right = x0 + SINK_LEDGE, bowls[0][0] - SINK_LEDGE
        for k in range(1, 5):
            y = by0 + (by1 - by0) * k / 5
            solids.append(_box((left, y - 3, top + plate - DETAIL), (right - left, 6, 2 + DETAIL)))
    tap_x = (bowls[0][0] + bowls[-1][1]) / 2
    tap_y = (by1 + rim_y1) / 2
    solids += [_cylinder((tap_x, tap_y, top + plate - DETAIL), TAP[0], TAP[1] + DETAIL),
               _cylinder((tap_x, tap_y, top + TAP[1] - SPOUT[0]), SPOUT[0], SPOUT[1], OUT)]
    return tuple(solids)


def _round_sink(shape: str, x0: float, x1: float, y0: float, y1: float, top: float) -> tuple[Solid, ...]:
    """November 2026: a round (or elliptic) sink's stand-in: the bowl's bottom deep in the hole, its drain and the tap
    behind it (no rectangular rim or walls that would stand in the worktop round the curved cut-out)."""
    width, depth = x1 - x0, y1 - y0
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    if shape == "round" or abs(width - depth) < 1e-6:
        bottom = [_cylinder((cx, cy, top - SINK_BOWL), width - 2 * SINK_LEDGE, SINK_WALL)]
    else:                       # the largest rectangle inside the ellipse
        half_x, half_y = width / 2 / math.sqrt(2) - SINK_LEDGE / 2, depth / 2 / math.sqrt(2) - SINK_LEDGE / 2
        bottom = [_box((cx - half_x, cy - half_y, top - SINK_BOWL), (2 * half_x, 2 * half_y, SINK_WALL))]
    tap_y = y1 + SINK_RIM + TAP[0] / 2
    return tuple(bottom + [_cylinder((cx, cy, top - SINK_BOWL + SINK_WALL - DETAIL), 50.0, 2.0),
                           _cylinder((cx, tap_y, top - DETAIL), TAP[0], TAP[1] + DETAIL),
                           _cylinder((cx, tap_y, top + TAP[1] - SPOUT[0]), SPOUT[0], SPOUT[1], OUT)])


def _cutout(cabinet: Cabinet) -> list[Fitting]:
    outline = cabinet.cutout_outline()
    if outline is None or not cabinet.cutout_appliance:
        return []
    x0, x1, y0, y1 = outline
    top = cabinet.height + cabinet.worktop_thickness
    key = cabinet.cutout_appliance
    if cabinet.cutout == "hob":
        solids = _hob(x0, x1, y0, y1, top, "gas" in key)
    elif cabinet.cutout_curved:
        solids = _round_sink(cabinet.cutout_shape, x0, x1, y0, y1, top)
    else:
        solids = _sink(key, x0, x1, y0, y1, top)
    kind = kind_of(key) or cabinet.cutout
    return [Fitting("cutout::appliance", "appliance", "", "appliance", _label(kind), solids, tone(kind))]


def appliance_fittings(cabinet: Cabinet) -> list[Fitting]:
    """The stand-ins of the appliances in a unit (cabinet coordinates); [] for an ordinary cabinet."""
    if cabinet.is_gap:
        return _slot(cabinet)
    return _niches(cabinet) + _cutout(cabinet)


@dataclass(frozen=True)
class PlacedAppliance:
    """An appliance of the project, found in its unit: what the appliance list and the kitchen checks use."""
    unit: str                       # the unit's FreeCAD name
    label: str                      # the unit's name
    key: str
    kind: str
    mount: str
    where: str                      # "slot" | "niche_<n>" | "cutout"
    local: tuple[float, float, float, float, float, float]    # x0, x1, y0, y1, z0, z1 in unit coordinates
    size: tuple[float, float, float]

    def name(self, types: Iterable[ApplianceType] = DEFAULT_APPLIANCES) -> str:
        found = find_type(types, self.key)
        return found.title if found else (self.key or kind_name(self.kind))


def unit_appliances(cabinet: Cabinet, name: str = "", label: str = "") -> list[PlacedAppliance]:
    """Every appliance standing in a unit, with its box in the unit's own coordinates."""
    result = []
    if cabinet.is_gap and cabinet.appliance:
        width, height, depth = cabinet.appliance_body()
        x0, y1 = (cabinet.width - width) / 2, cabinet.depth
        result.append(PlacedAppliance(name, label, cabinet.appliance, kind_of(cabinet.appliance), "gap", "slot",
                                      (x0, x0 + width, y1 - depth, y1, 0.0, height), (width, height, depth)))
    if cabinet.has_niche:
        t = cabinet.panel_thickness
        keys = appliance_keys(cabinet.niche_appliances) if cabinet.niche_appliances else ()
        for index, ((low, high), key) in enumerate(zip(cabinet.niche_levels(), keys), 1):
            if key:
                front = 0.0 if cabinet.niche_door else -FRONT_PLATE
                result.append(PlacedAppliance(name, label, key, kind_of(key), "niche", f"niche_{index}",
                                              (t, cabinet.width - t, front, cabinet.interior_depth, low, high),
                                              (cabinet.width - 2 * t, high - low, cabinet.interior_depth)))
    outline = cabinet.cutout_outline()
    if outline is not None and cabinet.cutout_appliance:
        x0, x1, y0, y1 = outline
        top = cabinet.height + cabinet.worktop_thickness
        depth = HOB_BODY if cabinet.cutout == "hob" else SINK_BOWL
        result.append(PlacedAppliance(name, label, cabinet.cutout_appliance,
                                      kind_of(cabinet.cutout_appliance) or cabinet.cutout, "cutout", "cutout",
                                      (x0, x1, y0, y1, top - depth, top), (x1 - x0, y1 - y0, depth)))
    return result
