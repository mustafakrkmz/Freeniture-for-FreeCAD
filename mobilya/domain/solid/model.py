"""The solid-wood piece: specification, parts with stable roles, joints.

A piece stands in its own frame: X along its length (left → right seen from the front), Y from
the front (Y=0) to the back, Z up from the floor (Z=0). Tables, coffee tables and benches share
one frame: four legs, an apron (kuşak) on every side under a top glued up from planks, optional
stretchers (alt kayıt) and, for coffee tables and benches, an optional slatted lower shelf.
Chairs have their own builder (``chair.py``).

Every part is a separate solid with a stable role (``leg_fl``, ``apron_front``, ``top_3``…), so a
later per-part override layer can key on it. Blocking errors are raised in ``__post_init__``;
non-blocking workshop warnings live in ``checks.py``.
"""
from dataclasses import dataclass, fields, replace
from functools import lru_cache
import math

from mobilya import i18n
from mobilya.i18n import tr
from .geometry import OVERSHOOT, Box, Cylinder, Loft, Revolve, bounds_of
from .joints import (
    JOINT_KINDS, MIN_WALL, STUB_LENGTH, TENON_STYLES, THROUGH_STYLES, Joint, RailEnd, make_joint, mitre_length,
    mitre_partners, preferred_length, reach_limit, wedged_height,
)


def min_wedged_height() -> float:
    """The lowest stretcher that takes a wedged tenon."""
    return float(next(h for h in range(10, 400) if wedged_height(h)))
from .species import DEFAULT_SPECIES_NAME
from mobilya.domain.overrides import native_lines, normalise
from . import exceptions as solid_exceptions

KINDS = ("table", "coffee_table", "bench", "chair", "trestle")
AVAILABLE_KINDS = KINDS   # offered in the form
KIND_NAMES = {"table": "Dining or work table", "coffee_table": "Coffee table", "bench": "Bench", "chair": "Chair",
              "trestle": "Trestle table"}
LEG_SHAPES = ("square", "tapered", "turned")
LEG_SHAPE_NAMES = {"square": "Square", "tapered": "Tapered on the inside faces", "turned": "Turned"}
STRETCHER_TYPES = ("none", "sides", "h", "box")
STRETCHER_NAMES = {"none": "No stretchers", "sides": "At both ends", "h": "H-shaped", "box": "All round"}
TOP_FIXINGS = ("figure8", "buttons")
FIXING_NAMES = {"figure8": "Figure-8 fasteners", "buttons": "Wooden buttons in a groove"}
BACK_STYLES = ("slats", "rails")
BACK_STYLE_NAMES = {"slats": "Upright slats", "rails": "Horizontal rails"}
SHELF_KINDS = ("coffee_table", "bench")
GROUP_NAMES = {"leg": "Legs", "apron": "Aprons", "stretcher": "Stretchers", "top": "solid|Top", "shelf": "Shelf",
               "seat": "Seat", "back": "Back", "rail": "Seat rails"}

TAPER_GAP = 20.0           # the taper starts this far below the lowest rail
POMMEL_MARGIN = 25.0       # square part of a turned leg below the apron and around stretchers
MIN_TURNED = 80.0          # shorter turned sections stay square
TURNED_INSET = 1.5         # the largest turned diameter stays this far inside the square
FASTENER_SPACING = 300.0   # top fasteners at most this far apart along an apron
FIGURE8_DIAMETER = 19.0
FIGURE8_DEPTH = 3.0
FIGURE8_PLAY = 6.0         # movement a figure-8 takes up by turning (each way)
FIGURE8_WALL = 3.0         # wood left between the recess and the outer face of the apron
FIGURE8_SCREW_EDGE = 5.0   # the fastener's screw stays at least this far inside the inner face
MIN_FIGURE8_RAIL = 18.0    # thinnest apron for figure-8 fasteners (wall + recess radius + screw edge, rounded up)
BUTTON_GROOVE = (8.0, 8.0)     # width (height on the apron) × depth into the apron
BUTTON_GROOVE_DROP = 12.0      # from the apron top to the top edge of the groove
BUTTON_GROOVE_STOP = 30.0      # the groove stops this far from each shoulder
BUTTON_GAP = 6.0               # gap left at the tongue of a button on the long aprons
BUTTON_BLANK = (40.0, 30.0, 20.0)
MIN_BUTTON_RAIL = 16.0
SHELF_GAP = 10.0           # target gap between shelf slats
MIN_LEG_SPAN = 100.0       # shortest apron between two legs

# Spec field -> (native FreeCAD property on the parameter object, kind).
PARAMETERS = {
    "kind": ("FurnitureType", "str"),
    "length": ("Length", "length"),
    "width": ("Width", "length"),
    "height": ("Height", "length"),
    "top_thickness": ("TopThickness", "length"),
    "plank_width": ("PlankWidth", "length"),
    "end_overhang": ("EndOverhang", "length"),
    "overhang": ("SideOverhang", "length"),
    "leg_size": ("LegSize", "length"),
    "leg_shape": ("LegShape", "str"),
    "foot_size": ("FootSize", "length"),
    "apron_height": ("ApronHeight", "length"),
    "rail_thickness": ("RailThickness", "length"),
    "apron_setback": ("ApronSetback", "length"),
    "stretchers": ("Stretchers", "str"),
    "stretcher_elevation": ("StretcherElevation", "length"),
    "stretcher_height": ("StretcherHeight", "length"),
    "stretcher_thickness": ("StretcherThickness", "length"),
    "shelf_height": ("ShelfHeight", "length"),
    "slat_width": ("ShelfSlatWidth", "length"),
    "slat_thickness": ("ShelfSlatThickness", "length"),
    "joint": ("Joint", "str"),
    "tenon_length": ("TenonLength", "length"),
    "top_fixing": ("TopFixing", "str"),
    "species": ("WoodSpecies", "str"),
    "seat_height": ("SeatHeight", "length"),
    "back_angle": ("BackAngle", "angle"),
    "back_leg_depth": ("BackLegDepth", "length"),
    "back_style": ("BackStyle", "str"),
    "back_count": ("BackCount", "int"),
    "back_slat_width": ("BackSlatWidth", "length"),
    "back_slat_thickness": ("BackSlatThickness", "length"),
    "back_rail_height": ("BackRailHeight", "length"),
    # Stage D+: per-part exceptions, one "role/key=value" line each (see exceptions.py), joint styles.
    "overrides": ("Overrides", "overrides"),
    "tenon_style": ("TenonStyle", "str"),
    "stretcher_tenon": ("StretcherTenon", "str"),
    "post_width": ("PostWidth", "length"),
    "foot_height": ("FootHeight", "length"),
    "arm_height": ("ArmHeight", "length"),
    "arm_width": ("ArmWidth", "length"),
    "arm_thickness": ("ArmThickness", "length"),
    "arm_overhang": ("ArmOverhang", "length"),
    "splay_x": ("SplayEnds", "angle"),
    "splay_y": ("SplaySides", "angle"),
}
# Stage D+ fields with the value an older piece has: left out of the signature and the project JSON while they hold
# it, so older files and exports stay as they were.
LATER_DEFAULTS = {"overrides": (), "tenon_style": "blind", "stretcher_tenon": "blind", "post_width": 120,
                  "foot_height": 70, "arm_height": 0, "arm_width": 60, "arm_thickness": 28, "arm_overhang": 40,
                  "splay_x": 0, "splay_y": 0}
MAX_SPLAY = 10.0           # degrees a leg may lean out (see _validate_splay)
EXTRA_NAMES = {"wedge": "Wedge {number}: {rail} in {host}", "key": "Key: {rail} in {host}"}
GROUP_NAMES.update({"wedge": "Wedges", "key": "Keys"})


def plain_parameters(values: dict) -> dict:
    """The parameters without the stage D+ fields that hold their defaults (signature, JSON export)."""
    return {k: v for k, v in values.items()
            if k not in LATER_DEFAULTS or (tuple(v) if isinstance(v, list) else v) != LATER_DEFAULTS[k]}


def kind_name(kind: str) -> str:
    return tr(KIND_NAMES[kind])


def leg_shape_name(shape: str) -> str:
    return tr(LEG_SHAPE_NAMES[shape])


def stretcher_name(kind: str) -> str:
    return tr(STRETCHER_NAMES[kind])


def fixing_name(kind: str) -> str:
    return tr(FIXING_NAMES[kind])


def _choice_error(name: str) -> str:
    """The message for an unknown choice (literal ``tr`` calls, so the catalogue test sees them)."""
    messages = {
        "kind": lambda: tr("The furniture type must be a table, coffee table, bench, chair or trestle table."),
        "leg_shape": lambda: tr("The leg shape must be square, tapered or turned."),
        "stretchers": lambda: tr("The stretchers must be none, at both ends, H-shaped or all round."),
        "joint": lambda: tr("The joint must be mortise and tenon, dowels or a bridle."),
        "top_fixing": lambda: tr("The top fixing must be figure-8 fasteners or wooden buttons."),
        "back_style": lambda: tr("The chair back must have upright slats or horizontal rails."),
        "tenon_style": lambda: tr("The tenons must be blind or mitred."),
        "stretcher_tenon": lambda: tr("The stretcher tenons must be blind, through, wedged or keyed."),
    }
    return messages[name]()


def _finite(value: object) -> bool:
    return not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value)


@dataclass(frozen=True)
class SolidPart:
    role: str
    name: str
    group: str
    blank: tuple[float, float, float]           # net length (along the grain) × width × thickness
    body: tuple = ()
    cuts: tuple = ()
    overlap: float = 0.0                        # volume the fused body primitives share
    shape: str = ""                             # "turned", "tapered", "sawn" (from a wider board)
    tenons: tuple = ()
    species: str = ""                           # D+: a species of its own (exception); "" = the piece's
    correction: float = 0.0                     # D+: cuts opening on a sloped face or meeting (exact volume)

    def volume(self) -> float:
        """Finished volume in mm³ (body minus joints)."""
        return (sum(p.volume() for p in self.body) - self.overlap - sum(c.volume() for c in self.cuts)
                + self.correction)

    def bounds(self) -> tuple[tuple[float, ...], tuple[float, ...]]:
        return bounds_of(self.body)


@dataclass(frozen=True)
class ExtraStock:
    """Small pieces cut from the same timber that are not modelled (buttons)."""
    key: str
    name: str
    quantity: int
    blank: tuple[float, float, float]


@dataclass(frozen=True)
class Fastener:
    """A top fastener on an apron: position along it (piece coordinates) for drawings and hardware."""
    apron: str
    point: tuple[float, float, float]


@dataclass(frozen=True)
class Assembly:
    parts: tuple[SolidPart, ...]
    joints: tuple[Joint, ...]
    extras: tuple[ExtraStock, ...] = ()
    fasteners: tuple[Fastener, ...] = ()
    notes: tuple[str, ...] = ()
    blocked: tuple = ()                         # D+: ((role, key), reason) of the exceptions not applied

    def part(self, role: str) -> SolidPart:
        return next(p for p in self.parts if p.role == role)


@dataclass(frozen=True)
class SolidFurniture:
    kind: str = "table"
    length: float = 1400        # X: top length; chair: overall width
    width: float = 800          # Y: top width; chair: overall depth at the seat
    height: float = 750         # Z: top surface; chair: overall height
    top_thickness: float = 28   # top, bench seat or chair seat
    plank_width: float = 160    # widest plank of the glued-up top
    end_overhang: float = 80    # top beyond the legs at the ends (X); chair: seat at the sides
    overhang: float = 60        # top beyond the legs at the front and back (Y); chair: seat at the front
    leg_size: float = 50
    leg_shape: str = "square"
    foot_size: float = 32       # tapered: foot size; turned: foot diameter
    apron_height: float = 100   # chair: seat rails
    rail_thickness: float = 22
    apron_setback: float = 5    # outer face of the aprons behind the leg faces
    stretchers: str = "none"
    stretcher_elevation: float = 120   # floor to the underside of the stretchers
    stretcher_height: float = 45
    stretcher_thickness: float = 22
    shelf_height: float = 0     # coffee tables and benches: top of the shelf slats; 0 = no shelf
    slat_width: float = 70
    slat_thickness: float = 18
    joint: str = "mortise_tenon"
    tenon_length: float = 0     # 0 = automatic
    top_fixing: str = "figure8"
    species: str = DEFAULT_SPECIES_NAME
    seat_height: float = 450
    back_angle: float = 10
    back_leg_depth: float = 45
    back_style: str = "slats"
    back_count: int = 3
    back_slat_width: float = 50
    back_slat_thickness: float = 12
    back_rail_height: float = 60
    # Stage D+: exceptions to the rules, keyed by the parts' stable roles (see exceptions.py); () = none.
    overrides: tuple = ()
    tenon_style: str = "blind"       # D+: "mitred": tenons meeting in a leg are mitred and longer
    stretcher_tenon: str = "blind"   # D+: stretchers into the legs: "through", "wedged" (or "tusk" on trestles)
    post_width: float = 120          # D+ trestle tables: the posts' width (Y); their thickness is leg_size
    foot_height: float = 70          # D+ trestle tables: the feet's height; the bearers are apron_height high
    arm_height: float = 0            # D+ arm chairs: floor to the top of the arms; 0 = no arms
    arm_width: float = 60
    arm_thickness: float = 28
    arm_overhang: float = 40         # the arm reaches this far past the front leg
    splay_x: float = 0               # D+: degrees the legs lean out at the ends (seen from the front)
    splay_y: float = 0               # D+: degrees the legs lean out at the front and back (seen from the side)

    # ------------------------------------------------------------------ validation
    def __post_init__(self) -> None:
        object.__setattr__(self, "overrides", normalise(self.overrides, solid_exceptions.solid_override_keys))
        choices = (("kind", KINDS), ("leg_shape", LEG_SHAPES), ("stretchers", STRETCHER_TYPES), ("joint", JOINT_KINDS),
                   ("top_fixing", TOP_FIXINGS), ("back_style", BACK_STYLES), ("tenon_style", TENON_STYLES),
                   ("stretcher_tenon", THROUGH_STYLES))
        for name, allowed in choices:
            if getattr(self, name) not in allowed:
                raise ValueError(_choice_error(name))
        if not isinstance(self.species, str) or not self.species.strip() or len(self.species) > 120:
            raise ValueError(tr("A wood species needs a name of 1–120 characters."))
        if isinstance(self.back_count, bool) or not isinstance(self.back_count, int):
            raise ValueError(tr("The number of back slats or rails must be a whole number."))
        for item in fields(self):
            value = getattr(self, item.name)
            if item.type in ("float", float) and not _finite(value):
                raise ValueError(tr("{name}: a finite number in mm is required.", name=item.name))
        positive = ("length", "width", "height", "top_thickness", "plank_width", "leg_size", "foot_size",
                    "apron_height", "rail_thickness", "stretcher_height", "stretcher_thickness", "slat_width",
                    "slat_thickness", "seat_height", "back_leg_depth", "back_slat_width", "back_slat_thickness",
                    "back_rail_height", "post_width", "foot_height", "arm_width", "arm_thickness")
        for name in positive:
            if getattr(self, name) <= 0:
                raise ValueError(tr("{name}: a positive, finite value in mm is required.", name=name))
        for name in ("end_overhang", "overhang", "apron_setback", "stretcher_elevation", "shelf_height",
                     "tenon_length", "back_angle", "arm_height", "arm_overhang", "splay_x", "splay_y"):
            if getattr(self, name) < 0:
                raise ValueError(tr("{name}: the value cannot be negative.", name=name))
        if self.kind == "chair":
            from .chair import validate_chair
            validate_chair(self)
        elif self.kind == "trestle":
            from .trestle import validate_trestle
            validate_trestle(self)
        else:
            self._validate_frame()
        self._validate_styles()
        # Every joint must be makeable before the piece is accepted (thin legs, narrow dowelled rails): a spec that
        # passes here always builds.
        joint_lengths(self, _all_ends(self))
        if self.tenon_length:
            if self.kind == "trestle":
                raise ValueError(tr("A trestle table takes the lengths of its tenons from the posts, feet and "
                                    "bearers; set the tenon length to automatic."))
            limit = self.max_tenon_length()
            if not limit:
                raise ValueError(tr("This piece has no tenons into its legs; set the tenon length to automatic."))
            if not 10 <= self.tenon_length <= limit + 1e-9:
                raise ValueError(tr("The tenons must be 10–{length} mm long in these legs.", length=f"{limit:g}"))

    def _validate_styles(self) -> None:
        """D+: mitred, through, wedged and keyed tenons where they can be made; arms only on chairs."""
        if self.arm_height and not self.is_chair:
            raise ValueError(tr("Only chairs have arms."))
        if self.splayed:
            self._validate_splay()
        if self.tenon_style == "mitred":
            if self.joint != "mortise_tenon":
                raise ValueError(tr("Mitred tenons are a mortise and tenon joint; choose mortise and tenon."))
            if self.tenon_length:
                raise ValueError(tr("Mitred tenons take their length from the leg; set the tenon length to "
                                    "automatic."))
        if self.stretcher_tenon == "wedged" and self.kind == "trestle" and not wedged_height(self.stretcher_height):
            raise ValueError(tr("A wedged tenon needs stretchers at least {height} mm high (two kerfs and three "
                                "fingers of wood).", height=f"{min_wedged_height():g}"))
        if self.stretcher_tenon == "blind" or self.kind == "trestle":
            return              # a trestle's one stretcher passes through its posts in every style
        layout = self.stretchers if self.is_chair else self.stretcher_layout
        if layout == "none":
            raise ValueError(tr("Through, wedged and keyed tenons are for stretchers; choose stretchers."))
        if self.joint == "dowel":
            raise ValueError(tr("Dowelled stretchers have no tenons; choose mortise and tenon."))
        if layout == "box":
            raise ValueError(tr("Through tenons would cross in the legs where two stretchers meet; choose stretchers "
                                "at both ends or an H."))
        if self.stretcher_tenon == "wedged" and not wedged_height(self.stretcher_height):
            raise ValueError(tr("A wedged tenon needs stretchers at least {height} mm high (two kerfs and three "
                                "fingers of wood).", height=f"{min_wedged_height():g}"))
        if self.stretcher_tenon == "tusk" and self.kind != "trestle":
            raise ValueError(tr("Keyed (tusk) tenons stand out past the legs; they are made on trestle tables."))

    def _validate_splay(self) -> None:
        """D+: legs leaning out keep vertical aprons whose shoulders are cut at the splay angle. Up to MAX_SPLAY each
        way: beyond it the shoulders get long and the leg, square in plan, goes visibly out of square."""
        if self.kind not in ("table", "coffee_table", "bench"):
            raise ValueError(tr("Splayed legs are made on tables, coffee tables and benches."))
        if self.splay_x > MAX_SPLAY or self.splay_y > MAX_SPLAY:
            raise ValueError(tr("The legs may lean out at most {angle}° each way.", angle=f"{MAX_SPLAY:g}"))
        if self.leg_shape == "turned":
            raise ValueError(tr("Turned legs stand upright; choose square or tapered legs to splay them."))
        if self.joint != "mortise_tenon" or self.tenon_style != "blind" or self.stretcher_tenon != "blind":
            raise ValueError(tr("Splayed legs are joined with blind mortise and tenon (the mortises cut at the "
                                "angle)."))
        if self.has_shelf:
            raise ValueError(tr("Splayed legs have no lower shelf."))

    @property
    def splayed(self) -> bool:
        return bool(self.splay_x or self.splay_y)

    def saw_angles(self) -> tuple[float, float]:
        """D+: degrees off square of the level cuts at the top and foot of a splayed leg, on the faces seen from the
        front and on those seen from the side (a mitre and a bevel on the saw)."""
        tx, ty = (math.tan(math.radians(v)) for v in (self.splay_x, self.splay_y))
        norm = math.sqrt(1 + tx * tx + ty * ty)
        return math.degrees(math.asin(tx / norm)), math.degrees(math.asin(ty / norm))

    def lean(self, z: float) -> tuple[float, float]:
        """How far (x, y) a leg's section at height z stands out from its place at the top of the legs."""
        drop = self.leg_top - z
        return drop * math.tan(math.radians(self.splay_x)), drop * math.tan(math.radians(self.splay_y))

    def _validate_frame(self) -> None:
        if not 10 <= self.top_thickness <= 80:
            raise ValueError(tr("The top must be 10–80 mm thick."))
        if not 40 <= self.plank_width <= 400:
            raise ValueError(tr("The planks of the top must be 40–400 mm wide."))
        if not 20 <= self.leg_size <= 200:
            raise ValueError(tr("The legs must be 20–200 mm thick."))
        if not 10 <= self.rail_thickness <= 60:
            raise ValueError(tr("The aprons must be 10–60 mm thick."))
        if self.apron_setback + self.rail_thickness > self.leg_size:
            raise ValueError(tr("The aprons must sit within the leg: setback + apron thickness at most the leg "
                                "size."))
        for span in self.leg_span:
            if span < 2 * self.leg_size + MIN_LEG_SPAN:
                raise ValueError(tr("The top is too small for the legs and the overhang: at least {span} mm between "
                                    "the legs is needed.", span=f"{MIN_LEG_SPAN:g}"))
        if self.leg_top < 150:
            raise ValueError(tr("The piece is too low for its top: at least 150 mm of leg is needed."))
        if not 30 <= self.apron_height <= min(300.0, self.leg_top - 60):
            raise ValueError(tr("The aprons must be 30 mm high or more and leave at least 60 mm of leg below them."))
        if self.leg_shape == "tapered":
            if not 15 <= self.foot_size <= self.leg_size:
                raise ValueError(tr("A tapered leg ends in a foot of 15 mm up to the leg size."))
            if self.has_stretchers:
                raise ValueError(tr("Tapered legs have no stretchers or shelf: the rails would meet the slanted "
                                    "faces."))
        if self.leg_shape == "turned" and not 15 <= self.foot_size <= self.leg_size - 7:
            raise ValueError(tr("A turned leg ends in a foot of 15 mm up to the leg size minus 7 mm."))
        if self.shelf_height and self.kind not in SHELF_KINDS:
            raise ValueError(tr("Only coffee tables and benches have a lower shelf."))
        if self.shelf_height and self.stretchers != "box":
            raise ValueError(tr("A lower shelf rests on rails all round: choose stretchers all round."))
        if self.has_stretchers:
            if not 10 <= self.stretcher_thickness <= self.leg_size - self.apron_setback:
                raise ValueError(tr("The stretchers must be 10 mm thick or more and fit within the leg."))
            if not 20 <= self.stretcher_height <= 150:
                raise ValueError(tr("The stretchers must be 20–150 mm high."))
            low = self.stretcher_bottom
            if low < 20 or low + self.stretcher_height > self.apron_bottom - 40:
                raise ValueError(tr("The stretchers must be at least 20 mm above the floor and 40 mm below the "
                                    "aprons."))
        if self.shelf_height and not (10 <= self.slat_thickness <= 40 and 30 <= self.slat_width <= 200):
            raise ValueError(tr("The shelf slats must be 10–40 mm thick and 30–200 mm wide."))
        between = self.leg_span[0] - 2 * self.leg_size
        if self.has_shelf and self.slat_width > between + 1e-9:
            raise ValueError(tr("A {width} mm shelf slat does not fit between the legs ({span} mm); use narrower "
                                "slats.", width=f"{self.slat_width:g}", span=f"{between:g}"))
        if self.top_fixing == "figure8" and self.rail_thickness < MIN_FIGURE8_RAIL:
            raise ValueError(tr("Figure-8 fasteners need aprons at least {thickness} mm thick, or their recess breaks "
                                "through the outer face; use thicker aprons.", thickness=f"{MIN_FIGURE8_RAIL:g}"))
        if self.top_fixing == "buttons" and self.rail_thickness < MIN_BUTTON_RAIL:
            raise ValueError(tr("Wooden buttons need aprons at least {thickness} mm thick for their groove.",
                                thickness=f"{MIN_BUTTON_RAIL:g}"))
        if self.joint == "bridle" and self.apron_height > 2 * self.leg_size + 60:
            raise ValueError(tr("A bridle this tall would split the leg; use mortise and tenon."))

    # ------------------------------------------------------------------ derived sizes (frames)
    @property
    def is_chair(self) -> bool:
        return self.kind == "chair"

    @property
    def leg_top(self) -> float:
        return self.height - self.top_thickness

    @property
    def apron_bottom(self) -> float:
        return self.leg_top - self.apron_height

    @property
    def leg_box(self) -> tuple[float, float, float, float]:
        """Outside of the legs in plan: x0, y0, x1, y1."""
        return self.end_overhang, self.overhang, self.length - self.end_overhang, self.width - self.overhang

    @property
    def leg_span(self) -> tuple[float, float]:
        x0, y0, x1, y1 = self.leg_box
        return x1 - x0, y1 - y0

    @property
    def has_shelf(self) -> bool:
        return self.shelf_height > 0 and self.kind in SHELF_KINDS

    @property
    def has_stretchers(self) -> bool:
        return self.stretchers != "none" or self.has_shelf

    @property
    def stretcher_layout(self) -> str:
        return "box" if self.has_shelf else self.stretchers

    @property
    def stretcher_bottom(self) -> float:
        """Underside of the stretchers; with a shelf the rails carry the slats."""
        if self.has_shelf:
            return self.shelf_height - self.slat_thickness - self.stretcher_height
        return self.stretcher_elevation

    @property
    def plank_count(self) -> int:
        across = self.width if not self.is_chair else self.seat_extent
        return max(1, math.ceil(across / self.plank_width - 1e-9))

    @property
    def seat_depth(self) -> float:
        """Chair seat from its front edge to the back legs."""
        return self.width - self.back_leg_depth

    @property
    def seat_extent(self) -> float:
        """Chair seat from its front edge to its back edge between the back legs (flush with the back face of the
        back seat rail): the planks span this, notched round the back legs."""
        return self.width - self.apron_setback

    # ------------------------------------------------------------------ model
    def assembly(self) -> Assembly:
        return _assembly(self, i18n.language())

    def parts(self) -> tuple[SolidPart, ...]:
        return self.assembly().parts

    def joints(self) -> tuple[Joint, ...]:
        return self.assembly().joints

    def outer_bounds(self) -> tuple[tuple[float, ...], tuple[float, ...]]:
        """The envelope of every part (raked chair backs, overhangs and turnings included)."""
        return bounds_of([primitive for part in self.parts() for primitive in part.body])

    @property
    def outer_size(self) -> tuple[float, float, float]:
        """Overall length (X) × width/depth (Y) × height (Z) of the finished piece, from its parts."""
        low, high = self.outer_bounds()
        return tuple(round(high[i] - low[i], 1) for i in range(3))

    def max_tenon_length(self) -> float:
        """Longest tenon all leg joints allow (the form's upper limit for the tenon length)."""
        return _max_tenon(self)

    def native_values(self) -> dict[str, object]:
        return {prop: native_lines(getattr(self, name)) if kind == "overrides" else getattr(self, name)
                for name, (prop, kind) in PARAMETERS.items()}


def from_native(values: dict[str, object]) -> SolidFurniture:
    """A spec from native property values; properties missing in older files take the defaults."""
    defaults = SolidFurniture()
    kwargs = {}
    for name, (prop, kind) in PARAMETERS.items():
        value = values.get(prop, getattr(defaults, name))
        if kind == "int":
            value = int(value)
        elif kind in ("length", "angle"):
            value = float(value)
            value = int(value) if value.is_integer() else value
        elif kind == "overrides":
            value = tuple(value) if isinstance(value, (list, tuple)) else value
        else:
            value = str(value)
        kwargs[name] = value
    return SolidFurniture(**kwargs)


# ---------------------------------------------------------------------- frame builder
@dataclass(frozen=True)
class _Rail:
    role: str
    name: str
    group: str
    axis: int
    lo: float                       # shoulder at the low end
    hi: float                       # shoulder at the high end
    across: int
    across_range: tuple[float, float]
    height_range: tuple[float, float]
    hosts: tuple[str, str]
    far: tuple[float, float]        # far faces of the hosts along ``axis``
    flush: bool
    kind: str
    slope: float = 0.0              # D+ splayed legs: the shoulders move out this much per mm below ``ref``
    ref: float = 0.0                # the height at which ``lo``/``hi``/``far`` are given

    def at(self, z: float) -> tuple[float, float, float, float]:
        """(lo, hi, far low, far high) at height z: splayed legs stand further apart lower down."""
        d = (self.ref - z) * self.slope
        return self.lo - d, self.hi + d, self.far[0] - d, self.far[1] + d

    def body(self):
        if self.slope:              # D+: shoulders cut at the splay angle (a trapezoid seen from the side)
            from .hull import prism
            z0, z1 = self.height_range
            low, high = self.at(z0), self.at(z1)
            return prism([(low[0], z0), (low[1], z0), (high[1], z1), (high[0], z1)], self.across,
                         *self.across_range)
        ranges = {self.axis: (self.lo, self.hi), self.across: self.across_range, 2: self.height_range}
        low = tuple(ranges[i][0] for i in range(3))
        return Box(low, tuple(ranges[i][1] - ranges[i][0] for i in range(3)))

    def ends(self) -> tuple[RailEnd, RailEnd]:
        common = dict(rail=self.role, axis=self.axis, across=self.across, across_range=self.across_range, height=2,
                      height_range=self.height_range, flush_top=self.flush, kind=self.kind)
        lo, hi = (self.at(self.height_range[1])[:2]) if self.slope else (self.lo, self.hi)
        return (RailEnd(host=self.hosts[0], sign=-1, shoulder=lo, **common),
                RailEnd(host=self.hosts[1], sign=1, shoulder=hi, **common))

    def fars(self) -> tuple[float, float]:
        return self.at(self.height_range[1])[2:] if self.slope else self.far


LEG_NAMES = {"leg_fl": "Front left leg", "leg_fr": "Front right leg", "leg_bl": "Back left leg",
             "leg_br": "Back right leg"}
APRON_NAMES = {"front": "Front apron", "back": "Back apron", "left": "Left apron", "right": "Right apron"}
STRETCHER_PART_NAMES = {"front": "Front stretcher", "back": "Back stretcher", "left": "Left stretcher",
                        "right": "Right stretcher", "middle": "Middle stretcher"}
SHELF_RAIL_NAMES = {"front": "Front shelf rail", "back": "Back shelf rail", "left": "Left shelf rail",
                    "right": "Right shelf rail"}
PLANK_NAMES = {"table": "Top plank {number}", "coffee_table": "Top plank {number}", "bench": "Seat plank {number}",
               "chair": "Seat plank {number}"}


def _legs(s: SolidFurniture) -> dict[str, tuple[float, float]]:
    """Leg role -> (x, y) of its corner nearest the origin."""
    x0, y0, x1, y1 = s.leg_box
    a = s.leg_size
    return {"leg_fl": (x0, y0), "leg_fr": (x1 - a, y0), "leg_bl": (x0, y1 - a), "leg_br": (x1 - a, y1 - a)}


def _frame_rails(s: SolidFurniture) -> list[_Rail]:
    return list(_adjusted_frame_rails(s, i18n.language())[0])


def rail_ends(rails) -> list[tuple[RailEnd, float]]:
    """Every rail end with the far face of its host along the rail."""
    result = []
    for rail in rails:
        low, high = rail.ends()
        far = rail.fars() if hasattr(rail, "fars") else rail.far
        result += [(low, far[0]), (high, far[1])]
    return result


def joints_problem(s: SolidFurniture):
    """A test for a set of rails: why their joints cannot be made, or None."""
    def check(rails) -> str | None:
        try:
            ends = rail_ends(rails)
            if s.is_chair and s.arm_height:
                from .chair import arm_ends
                ends += arm_ends(s)
            joint_lengths(s, ends)
        except ValueError as exc:
            return str(exc)
        return None
    return check


def _rail_rules(s: SolidFurniture) -> dict:
    """The limits a rail exception keeps on a table, coffee table or bench (the rules' own)."""
    layout = s.stretcher_layout
    a = s.leg_size
    return {"layout": layout, "shelf": s.has_shelf,
            "centred": lambda rail: rail.group == "stretcher" and layout in ("sides", "h"),
            "stretcher_height": (20.0, 150.0), "apron_height": (30.0, min(300.0, s.leg_top - 60)),
            "bridle_limit": 2 * a + 60 if s.joint == "bridle" else None,
            "fixing_thickness": MIN_FIGURE8_RAIL if s.top_fixing == "figure8" else MIN_BUTTON_RAIL,
            "wedged": s.stretcher_tenon == "wedged",
            "max_thickness": lambda rail: a - s.apron_setback,
            "leg_name": lambda role: tr(LEG_NAMES[role])}


@lru_cache(maxsize=256)
def _adjusted_frame_rails(s: SolidFurniture, language: str) -> tuple[tuple, tuple]:  # noqa: ARG001 - the names
    rails = _upright_frame_rails(s)
    if not s.overrides:
        return tuple(_splayed_rails(s, rails)), ()
    # The exceptions change the rails as the rules make them upright; a splayed piece then moves every rail to where
    # the leaning legs stand at its own (changed) height, so a stretcher set higher or lower stays in its legs.
    log = solid_exceptions.Log()
    check = joints_problem(s)
    rails = solid_exceptions.adjusted_rails(s, rails, _rail_rules(s), log,
                                            lambda trial: check(_splayed_rails(s, trial)))
    return tuple(_splayed_rails(s, rails)), log.items()


def _rule_frame_rails(s: SolidFurniture) -> list[_Rail]:
    return _splayed_rails(s, _upright_frame_rails(s))


def _splayed_rails(s: SolidFurniture, rails: list[_Rail]) -> list[_Rail]:
    """D+: the rails of a splayed piece: each meets the legs where they stand at its own top; its shoulders follow
    the splay below that (upright pieces: the rails as they are)."""
    rails = list(rails)
    if not s.splayed:
        return rails
    from dataclasses import replace as _replace
    tx, ty = (math.tan(math.radians(v)) for v in (s.splay_x, s.splay_y))
    result = []
    for rail in rails:
        top = rail.height_range[1]
        dx, dy = s.lean(top)
        if rail.role == "stretcher_middle":                 # between the side stretchers (upright faces)
            result.append(rail)
            continue
        along, other = (dx, dy) if rail.axis == 0 else (dy, dx)
        sign = -1 if rail.role.endswith(("_front", "_left")) else 1
        shift = sign * other
        result.append(_replace(rail, lo=rail.lo - along, hi=rail.hi + along, far=(rail.far[0] - along,
                                                                                 rail.far[1] + along),
                               across_range=(rail.across_range[0] + shift, rail.across_range[1] + shift),
                               slope=tx if rail.axis == 0 else ty, ref=top))
    roles = {r.role for r in result}
    if s.stretcher_layout == "h" and {"stretcher_left", "stretcher_right"} <= roles:
        # the middle one spans between the moved side stretchers
        left = next(r for r in result if r.role == "stretcher_left")
        right = next(r for r in result if r.role == "stretcher_right")
        result = [_replace(r, lo=left.across_range[1], hi=right.across_range[0],
                           far=(left.across_range[0], right.across_range[1])) if r.role == "stretcher_middle" else r
                  for r in result]
    return result


def _upright_frame_rails(s: SolidFurniture) -> list[_Rail]:
    x0, y0, x1, y1 = s.leg_box
    a, t, back = s.leg_size, s.rail_thickness, s.apron_setback
    rails: list[_Rail] = []
    z_apron = (s.apron_bottom, s.leg_top)
    apron_kind = s.joint
    for side, y in (("front", y0 + back), ("back", y1 - back - t)):
        hosts = ("leg_fl", "leg_fr") if side == "front" else ("leg_bl", "leg_br")
        rails.append(_Rail(f"apron_{side}", tr(APRON_NAMES[side]), "apron", 0, x0 + a, x1 - a, 1, (y, y + t),
                           z_apron, hosts, (x0, x1), True, apron_kind))
    for side, x in (("left", x0 + back), ("right", x1 - back - t)):
        hosts = ("leg_fl", "leg_bl") if side == "left" else ("leg_fr", "leg_br")
        rails.append(_Rail(f"apron_{side}", tr(APRON_NAMES[side]), "apron", 1, y0 + a, y1 - a, 0, (x, x + t),
                           z_apron, hosts, (y0, y1), True, apron_kind))
    layout = s.stretcher_layout
    if layout == "none":
        return rails
    st = s.stretcher_thickness
    z = (s.stretcher_bottom, s.stretcher_bottom + s.stretcher_height)
    kind = "dowel" if s.joint == "dowel" else "mortise_tenon"
    names = SHELF_RAIL_NAMES if s.has_shelf else STRETCHER_PART_NAMES
    # Ends-only and H stretchers sit on the middle of the leg; all round they line up with the aprons.
    centred = layout in ("sides", "h")
    for side in ("left", "right"):
        if centred:
            x = (x0 + (a - st) / 2) if side == "left" else (x1 - a + (a - st) / 2)
        else:
            x = (x0 + back) if side == "left" else (x1 - back - st)
        hosts = ("leg_fl", "leg_bl") if side == "left" else ("leg_fr", "leg_br")
        rails.append(_Rail(f"stretcher_{side}", tr(names[side]), "stretcher", 1, y0 + a, y1 - a, 0, (x, x + st), z,
                           hosts, (y0, y1), False, kind))
    if layout == "box":
        for side, y in (("front", y0 + back), ("back", y1 - back - st)):
            hosts = ("leg_fl", "leg_fr") if side == "front" else ("leg_bl", "leg_br")
            rails.append(_Rail(f"stretcher_{side}", tr(names[side]), "stretcher", 0, x0 + a, x1 - a, 1, (y, y + st),
                               z, hosts, (x0, x1), False, kind))
    if layout == "h":
        left, right = rails[-2], rails[-1]
        middle = (y0 + y1) / 2
        rails.append(_Rail("stretcher_middle", tr(STRETCHER_PART_NAMES["middle"]), "stretcher", 0,
                           left.across_range[1], right.across_range[0], 1, (middle - st / 2, middle + st / 2), z,
                           ("stretcher_left", "stretcher_right"), (left.across_range[0], right.across_range[1]),
                           False, kind))
    return rails


def _ends(s: SolidFurniture) -> list[tuple[RailEnd, float]]:
    """Every rail end with the far face of its host along the rail."""
    return rail_ends(_frame_rails(s))


TENON_LENGTH_HOSTS = ("leg", "back_leg")   # the tenon length setting is for the joints into these (front and back legs)


def _leg_ends(ends: list[tuple[RailEnd, float]]) -> list[tuple[RailEnd, float]]:
    return [(end, far) for end, far in ends if end.host.startswith(TENON_LENGTH_HOSTS) and end.kind != "dowel"]


@lru_cache(maxsize=256)
def _all_ends(s: SolidFurniture) -> tuple:
    """Every rail end of the piece with the far face of its host (frames, chairs, trestle tables)."""
    if s.is_chair:
        from .chair import chair_ends
        return tuple(chair_ends(s))
    if s.kind == "trestle":
        from .trestle import trestle_ends
        return tuple(trestle_ends(s))
    return tuple(_ends(s))


@lru_cache(maxsize=256)
def _max_tenon(s: SolidFurniture) -> float:
    ends = list(_all_ends(s))
    all_ends = [end for end, _ in ends]
    limits = [reach_limit(end, far, all_ends) for end, far in _leg_ends(ends)]
    return float(math.floor(min(limits))) if limits else 0.0


def joint_lengths(s: SolidFurniture, ends: list[tuple[RailEnd, float]]) -> list[float]:
    """Tenon length (or dowel depth in the host) of every rail end."""
    all_ends = [end for end, _ in ends]
    lengths = []
    for end, far in ends:
        reach = reach_limit(end, far, all_ends)
        if reach < 6:
            raise ValueError(tr("The rails do not fit in the legs: make the legs thicker or the rails thinner."))
        depth = abs(far - end.shoulder)
        if end.kind == "dowel":
            length = min(30.0, reach)
        elif end.kind == "stub":
            length = min(STUB_LENGTH, reach)
        elif s.tenon_length and end.host.startswith(TENON_LENGTH_HOSTS):
            length = s.tenon_length
        else:
            length = min(preferred_length(depth), reach)
        lengths.append(float(math.floor(length)))
    return lengths


def _turned_profile(z0: float, z1: float, size: float, foot: float, floor: bool, ceiling: bool):
    """Classic turning between two square blocks (or the floor): bead, cove, swelling taper."""
    big = size / 2 - TURNED_INSET
    body_top = big - 3
    profile = []
    if floor:
        r_foot = foot / 2
        profile += [(r_foot, z0), (r_foot, z0 + 12), (r_foot + 2, z0 + 16)]
    else:
        profile += [(big, z0 - 1), (big, z0 + 8), (big - 4, z0 + 12), (big - 2, z0 + 18)]
    low_r = (foot / 2 + 2) if floor else (body_top - 1)
    profile += [(low_r, z0 + 24), (body_top, z1 - 26)]
    profile += [(big - 2, z1 - 20), (big - 4, z1 - 12), (big, z1 - 8), (big, z1 + (1 if ceiling else 0))]
    return tuple(profile)


def leg_body(s: SolidFurniture, x: float, y: float, inner: tuple[int, int], rails_z: list[tuple[float, float]],
             top: float, bottom: float = 0.0):
    """(body primitives, overlap volume, shape) of a leg standing at (x, y); ``inner``: +1/-1 per axis.

    ``bottom`` is the foot: 0 by the rule, below 0 for a leg made longer, above 0 for a shorter one (D+)."""
    a = s.leg_size
    if s.leg_shape == "square":
        return (Box((x, y, bottom), (a, a, top - bottom)),), 0.0, ""
    if s.leg_shape == "tapered":
        start = min(z for z, _ in rails_z) - TAPER_GAP
        f = s.foot_size
        fx = (x, x + f) if inner[0] > 0 else (x + a - f, x + a)
        fy = (y, y + f) if inner[1] > 0 else (y + a - f, y + a)
        square = (x, y, x + a, y + a)
        return (Loft(((bottom, (fx[0], fy[0], fx[1], fy[1])), (start, square), (top, square))),), 0.0, "tapered"
    # Turned: square blocks where rails join, turned sections between them and down to the floor.
    zones = sorted((max(bottom, z0 - POMMEL_MARGIN), min(top, z1 + (POMMEL_MARGIN if z1 < top else 0)))
                   for z0, z1 in rails_z)
    merged: list[list[float]] = []
    for low, high in zones:
        if merged and low <= merged[-1][1] + MIN_TURNED:
            merged[-1][1] = max(merged[-1][1], high)
        else:
            merged.append([low, high])
    if merged[0][0] < bottom + MIN_TURNED:
        merged[0][0] = bottom
    body, overlap = [], 0.0
    cx, cy = x + a / 2, y + a / 2
    previous = bottom
    big = a / 2 - TURNED_INSET
    for low, high in merged:
        if low > previous:
            floor = previous == bottom
            body.append(Revolve(cx, cy, _turned_profile(previous, low, a, s.foot_size, floor, True)))
            overlap += math.pi * big * big * (1 if floor else 2)
        body.append(Box((x, y, low), (a, a, high - low)))
        previous = high
    return tuple(body), overlap, "turned"


def splayed_leg(s: SolidFurniture, x: float, y: float, inner: tuple[int, int], rails_z: list, bottom: float):
    """D+: a leg leaning out by the splay angles: square in plan at every height (a sheared prism), its top and foot
    cut level; tapered legs keep their taper on the inside faces. Returns (convex pieces, shape)."""
    from .hull import from_corners
    a = s.leg_size
    out = (-inner[0], -inner[1])            # the directions the leg leans: away from the middle

    def ring(z: float, rect: tuple[float, float, float, float]):
        dx, dy = s.lean(z)
        ox, oy = out[0] * dx, out[1] * dy
        return [(rect[0] + ox, rect[1] + oy, z), (rect[2] + ox, rect[1] + oy, z), (rect[2] + ox, rect[3] + oy, z),
                (rect[0] + ox, rect[3] + oy, z)]
    square = (x, y, x + a, y + a)
    if s.leg_shape != "tapered":
        return (from_corners(ring(bottom, square) + ring(s.leg_top, square)),), "splayed"
    start = min(z for z, _ in rails_z) - TAPER_GAP
    f = s.foot_size
    fx = (x, x + f) if inner[0] > 0 else (x + a - f, x + a)
    fy = (y, y + f) if inner[1] > 0 else (y + a - f, y + a)
    foot = (fx[0], fy[0], fx[1], fy[1])
    return (from_corners(ring(bottom, foot) + ring(start, square)),
            from_corners(ring(start, square) + ring(s.leg_top, square))), "splayed"


def splayed_length(s: SolidFurniture, body) -> float:
    """Net length of a splayed leg's stick: its corners measured along the leg (the level ends cut off it)."""
    points = [p for piece in body for p in piece.points]
    # The leg's axis leans out: project every corner on it (its direction from the foot's centre to the top's).
    low = [p for p in points if abs(p[2] - min(q[2] for q in points)) < 1e-6]
    high = [p for p in points if abs(p[2] - max(q[2] for q in points)) < 1e-6]
    foot = tuple(sum(p[i] for p in low) / len(low) for i in range(3))
    top = tuple(sum(p[i] for p in high) / len(high) for i in range(3))
    axis = tuple(top[i] - foot[i] for i in range(3))
    size = math.sqrt(sum(v * v for v in axis))
    axis = tuple(v / size for v in axis)
    along = [sum(p[i] * axis[i] for i in range(3)) for p in points]
    return round(max(along) - min(along), 1)


def _fastener_points(s: SolidFurniture, rail: _Rail) -> list[tuple[float, float, float]]:
    length = rail.hi - rail.lo
    count = max(2, math.ceil(length / FASTENER_SPACING - 1e-9))
    inner = rail.across_range[1] if rail.role in ("apron_front", "apron_left") else rail.across_range[0]
    points = []
    for index in range(count):
        along = rail.lo + length * (index + 0.5) / count
        point = [0.0, 0.0, s.leg_top]
        point[rail.axis], point[rail.across] = along, inner
        points.append(tuple(point))
    return points


def _fixing_cuts(s: SolidFurniture, rail: _Rail) -> list:
    """Figure-8 recesses in the apron top or the button groove along its inner face."""
    sign = 1 if rail.role in ("apron_front", "apron_left") else -1     # from the inner face towards the inside
    inner = rail.across_range[1] if sign > 0 else rail.across_range[0]
    if s.top_fixing == "figure8":
        r = FIGURE8_DIAMETER / 2
        # 2 mm over the inner face; a thinner apron (down to MIN_FIGURE8_RAIL) moves the recess further over it so
        # FIGURE8_WALL of wood stays at the outer face.
        thickness = rail.across_range[1] - rail.across_range[0]
        offset = min(r - 2.0, thickness - FIGURE8_WALL - r)
        cuts = []
        for point in _fastener_points(s, rail):
            base = list(point)
            base[rail.across] = inner - sign * offset
            base[2] = s.leg_top + OVERSHOOT
            cuts.append(Cylinder(tuple(base), (0.0, 0.0, -1.0), r, FIGURE8_DEPTH + OVERSHOOT))
        return cuts
    width, depth = BUTTON_GROOVE
    top = s.leg_top - BUTTON_GROOVE_DROP
    ranges = {rail.axis: (rail.lo + BUTTON_GROOVE_STOP, rail.hi - BUTTON_GROOVE_STOP),
              rail.across: tuple(sorted((inner - sign * depth, inner + sign * OVERSHOOT))), 2: (top - width, top)}
    return [Box(tuple(ranges[i][0] for i in range(3)), tuple(ranges[i][1] - ranges[i][0] for i in range(3)))]


LEG_HOSTS = ("leg", "back_leg", "post")


@dataclass
class JointCuts:
    """What cutting the joints adds to and takes from every part (shared by the builders)."""
    joints: list
    tenons: dict
    visible: dict
    rail_cuts: dict
    host_cuts: dict
    mitred: set


def cut_joints(s: SolidFurniture, ends: list[tuple[RailEnd, float]], lengths: list[float],
               groups: dict[str, str]) -> JointCuts:
    """Every joint of the piece in its style: blind, mitred where two tenons meet in a leg (``tenon_style``), through,
    wedged or keyed on the stretchers into the legs (``stretcher_tenon``)."""
    partners = mitre_partners([end for end, _ in ends]) if s.tenon_style == "mitred" else {}
    result = JointCuts([], {}, {}, {}, {}, set())
    for index, ((end, far), length) in enumerate(zip(ends, lengths)):
        style = ""
        if s.stretcher_tenon != "blind" and groups.get(end.rail) == "stretcher" and end.kind == "mortise_tenon" \
                and end.host.startswith(LEG_HOSTS):
            style = s.stretcher_tenon
        mitre = None
        if not style and index in partners:
            other, other_far = ends[partners[index]]
            own, theirs = mitre_length(end, other, far), mitre_length(other, end, other_far)
            # Only where the blind tenons are stopped short by each other (thick legs need no mitre).
            limited = length < preferred_length(abs(far - end.shoulder)) or \
                lengths[partners[index]] < preferred_length(abs(other_far - other.shoulder))
            if own is not None and theirs is not None and limited:
                length, mitre = own, other
                result.mitred.add(end.host)
        joint, added, own_cuts, cuts = make_joint(end, length, style, far, mitre)
        result.joints.append(joint)
        result.tenons.setdefault(end.rail, []).extend(added)
        result.visible.setdefault(end.rail, []).extend(joint.visible)
        result.rail_cuts.setdefault(end.rail, []).extend(own_cuts)
        result.host_cuts.setdefault(end.host, []).extend(cuts)
    return result


def exact(part: SolidPart, force: bool = False) -> SolidPart:
    """The part with the exact volume of what its cuts remove (D+: cuts opening on a sloped face, mortises that meet,
    convex polyhedra); parts made only of the older kinds keep their volume formula."""
    from .hull import Poly, removed_volume
    if not force and not any(isinstance(p, Poly) for p in (*part.body, *part.cuts)):
        return part
    removed = removed_volume(list(part.body), list(part.cuts))
    return replace(part, correction=sum(c.volume() for c in part.cuts) - removed)


def joint_extras(joints: list, names: dict[str, str]) -> list[SolidPart]:
    """The wedges and keys made with the joints, as parts (stock list, 3D, STEP), grain along their length."""
    parts = []
    for joint in joints:
        for extra in joint.extras:
            role = f"{extra.kind}_{joint.rail}_{joint.host}" + (f"_{extra.index}" if extra.kind == "wedge" else "")
            name = tr(EXTRA_NAMES[extra.kind], number=extra.index, rail=names.get(joint.rail, joint.rail),
                      host=names.get(joint.host, joint.host))
            parts.append(SolidPart(role, name, extra.kind, tuple(round(v, 1) for v in extra.blank), (extra.body,),
                                   shape="offcut"))
    return parts


def _rail_blank(rail: _Rail, joints: list[Joint]) -> tuple[float, float, float]:
    """Net blank: shoulder to shoulder plus the tenons (dowelled rails end at the shoulders); length × width ×
    thickness, the thickness being the smaller of the two cross dimensions (the board it is sawn from: an arm laid
    flat is as thick as it is high, not as wide)."""
    lo, hi = rail.at(rail.height_range[0])[:2] if getattr(rail, "slope", 0) else (rail.lo, rail.hi)
    length = hi - lo + sum(j.length + j.detail("projection") for j in joints   # splayed: the longer lower edge
                           if j.rail == rail.role and j.kind != "dowel")
    height = rail.height_range[1] - rail.height_range[0]
    thickness = rail.across_range[1] - rail.across_range[0]
    return length, max(height, thickness), min(height, thickness)


def _frame(s: SolidFurniture) -> Assembly:
    rails = _frame_rails(s)
    ends = _ends(s)
    lengths = joint_lengths(s, ends)
    cutting = cut_joints(s, ends, lengths, {r.role: r.group for r in rails})
    tenons, rail_cuts, host_cuts = cutting.tenons, cutting.rail_cuts, cutting.host_cuts
    joints = [_with_walls(s, joint) for joint in cutting.joints]
    parts: list[SolidPart] = []
    legs = _legs(s)
    a = s.leg_size
    log = solid_exceptions.Log()
    for role, (x, y) in legs.items():
        inner = (1 if role in ("leg_fl", "leg_bl") else -1, 1 if role in ("leg_fl", "leg_fr") else -1)
        rails_z = [r.height_range for r in rails if role in r.hosts]
        offset = solid_exceptions.leg_offset(s, role, min(z for z, _ in rails_z), log) if s.overrides else 0
        foot = -offset if offset else 0.0
        if s.splayed:
            body, shape = splayed_leg(s, x, y, inner, rails_z, foot)
            blank = (splayed_length(s, body), a, a)
            parts.append(exact(SolidPart(role, tr(LEG_NAMES[role]), "leg", blank, body,
                                         tuple(host_cuts.get(role, ())), 0.0, shape), True))
            continue
        body, overlap, shape = leg_body(s, x, y, inner, rails_z, s.leg_top, foot)
        parts.append(exact(SolidPart(role, tr(LEG_NAMES[role]), "leg", (s.leg_top + offset, a, a), body,
                                     tuple(host_cuts.get(role, ())), overlap, shape), role in cutting.mitred))
    fasteners: list[Fastener] = []
    for rail in rails:
        parts.append(rail_part(rail, joints, cutting, _fixing_cuts(s, rail) if rail.group == "apron" else []))
        if rail.group == "apron":
            fasteners += [Fastener(rail.role, point) for point in _fastener_points(s, rail)]
    count = s.plank_count
    plank = s.width / count
    for index in range(count):
        parts.append(SolidPart(f"top_{index + 1}", tr(PLANK_NAMES[s.kind], number=index + 1), "top",
                               (s.length, plank, s.top_thickness),
                               (Box((0.0, index * plank, s.leg_top), (s.length, plank, s.top_thickness)),)))
    if s.has_shelf:
        slats = _shelf_slats(s)
        if s.overrides:
            gone = solid_exceptions.deleted_slats(s, [p.role for p in slats], log)
            slats = [p for p in slats if p.role not in gone]
        parts += slats
    names = {p.role: p.name for p in parts}
    parts += joint_extras(joints, names)
    extras = []
    if s.top_fixing == "buttons":
        extras.append(ExtraStock("button", tr("Wooden button"), len(fasteners), BUTTON_BLANK))
    if not s.overrides:
        return Assembly(tuple(parts), tuple(joints), tuple(extras), tuple(fasteners))
    blocked = tuple(sorted(dict(_adjusted_frame_rails(s, i18n.language())[1] + log.items()).items()))
    return Assembly(tuple(solid_exceptions.with_species(s, parts)), tuple(joints), tuple(extras), tuple(fasteners),
                    blocked=blocked)


def rail_part(rail, joints: list, cutting: JointCuts, extra_cuts: list = ()) -> SolidPart:
    """A rail with its tenons (and a keyed tenon's end past the leg) added and its own cuts made."""
    added = cutting.tenons.get(rail.role, [])
    cuts = list(cutting.rail_cuts.get(rail.role, [])) + list(cutting.host_cuts.get(rail.role, [])) + list(extra_cuts)
    body = rail.body()
    blank = _rail_blank(rail, joints)
    if isinstance(body, Box) and all(isinstance(item, Box) for item in added):
        overlap = sum(box.volume() / box.size[rail.axis] for box in added)
    else:
        from .hull import intersection_volume
        overlap = sum(intersection_volume(item, body) for item in added)
        blank = tuple(round(v, 1) for v in blank)       # an arm cut to the rake: lengths in tenths of a mm
    shown = cutting.visible.get(rail.role, [])
    part = SolidPart(rail.role, rail.name, rail.group, blank, (body, *added, *shown),
                     tuple(cuts), overlap, tenons=tuple(added))
    return exact(part, any(j.style == "mitred" for j in joints if j.rail == rail.role))


def _shelf_slats(s: SolidFurniture) -> list[SolidPart]:
    x0, y0, x1, y1 = s.leg_box
    a, back = s.leg_size, s.apron_setback
    span = (x1 - a) - (x0 + a)
    width = s.slat_width
    count = max(1, int((span - SHELF_GAP) // (width + SHELF_GAP)))
    gap = (span - count * width) / (count + 1)
    top = s.shelf_height
    slats = []
    for index in range(count):
        x = x0 + a + gap + index * (width + gap)
        y = y0 + back
        length = (y1 - back) - y
        slats.append(SolidPart(f"shelf_{index + 1}", tr("Shelf slat {number}", number=index + 1), "shelf",
                               (length, width, s.slat_thickness),
                               (Box((x, y, top - s.slat_thickness), (width, length, s.slat_thickness)),)))
    return slats


def _with_walls(s: SolidFurniture, joint: Joint) -> Joint:
    """Wood left on both sides of the mortise or dowel row, across the host."""
    end = joint.end
    if end is None:
        return joint
    host = host_extent(s, end)
    if host is None:
        return joint
    low, high = host
    return replace(joint, walls=(round(joint.across[0] - low, 3), round(high - joint.across[1], 3)))


def host_extent(s: SolidFurniture, end: RailEnd) -> tuple[float, float] | None:
    """The host's faces across the rail end (along ``end.across``)."""
    if s.is_chair:
        from .chair import chair_host_extent
        return chair_host_extent(s, end)
    if s.kind == "trestle":
        from .trestle import trestle_host_extent
        return trestle_host_extent(s, end)
    if end.host.startswith("leg"):
        x, y = _legs(s)[end.host]
        if s.splayed:               # D+: where the leg stands at the joint
            dx, dy = s.lean(end.height_range[1])
            x += -dx if end.host in ("leg_fl", "leg_bl") else dx
            y += -dy if end.host in ("leg_fl", "leg_fr") else dy
        start = (x, y)[end.across]
        return start, start + s.leg_size
    for rail in _frame_rails(s):
        if rail.role == end.host:
            if end.across == 2:
                return rail.height_range
            return (rail.lo, rail.hi) if rail.axis == end.across else rail.across_range
    return None


@lru_cache(maxsize=256)
def _assembly(s: SolidFurniture, language: str) -> Assembly:  # noqa: ARG001 - the names depend on it
    if s.is_chair:
        from .chair import build_chair
        return build_chair(s)
    if s.kind == "trestle":
        from .trestle import build_trestle
        return build_trestle(s)
    return _frame(s)


__all__ = ["Assembly", "ExtraStock", "Fastener", "KINDS", "MIN_WALL", "SolidFurniture", "SolidPart", "from_native"]
