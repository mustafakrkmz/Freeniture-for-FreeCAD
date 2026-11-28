"""Drilling model, fitting sizes, the plan's data (holes, grooves, edge profiles, issues, face views) and the helpers
every topic shares (faces, the hole builder, hinge and joint spacing)."""
from collections import Counter
from dataclasses import dataclass, field, replace
from functools import cached_property
import math
from typing import Any
import re

from mobilya.i18n import tr
from ..cabinet import Cabinet, CabinetPart, SHELF_PLAY
from ..connectors import OWN
from ..cabinet import NO_CONNECTOR


# --- fitting dimensions (mm) ------------------------------------------------------
SYSTEM_LINE = 37.0              # 32 mm system hole line, from the front edge
SYSTEM_PITCH = 32.0
JOINT_END_OFFSET = 50.0         # first/last connector from the ends of a joint
MINIFIX_A = 34.0                # housing centre from the mating face (bolt length)
MINIFIX_HOUSING = 15.0
MINIFIX_EDGE_HOLE = 8.0
MINIFIX_BOLT = (5.0, 11.0)      # screw-in bolt hole in the mating face (Ø, depth)
MINIFIX_MIN_THICKNESS = 15.0
DOWEL = 8.0
DOWEL_LENGTH = 30.0
DOWEL_FACE_DEPTH = 12.0
CONFIRMAT_THROUGH = 7.0
CONFIRMAT_HEAD = (10.0, 1.5)
CONFIRMAT_PILOT = 5.0
CONFIRMAT_LENGTH = 50.0
POCKET = 9.5
POCKET_ANGLE = 15.0
# An angle connector (cabinet.ANGLE_TYPES): two screws into each board, Ø3.5 chipboard screws through Ø3.7/3.8 holes.
# They bite into chipboard without a hole; the pilots mark the fitting's place on a CNC (optional holes).
ANGLE_PILOT = (2.5, 10.0)       # its screws' pilot holes (Ø, depth)
ANGLE_SCREWS = 4                # chipboard screws per connector: two into each board
HINGE_CUP = 35.0
HINGE_CUP_DEPTH = 13.0
HINGE_EDGE = 22.5               # cup centre from the hinge edge of the door (110°: K = 5 mm)
# Cup distance K (cup rim to door edge) by opening angle: typical catalogue values, to be checked
# against the hinge maker's table. The cup centre is HINGE_CUP/2 + K from the door edge.
HINGE_CUP_DISTANCE = {95: 3.0, 110: 5.0, 165: 4.0}
# Hinge arm by front fit: the crank moves the door over (or into) the carcass side.
HINGE_ARMS = {"full": "straight arm", "half": "half crank", "inset": "inset crank"}
HINGE_END = 100.0               # first/last cup centre from the door ends
HINGE_PLATE_HOLE = (5.0, 12.0)
# November 2026: the cup's two screws of a screw-on hinge (Freeniture's generic hinge has the common 45/9.5 pattern):
# Ø2.5 pilots, optional like every pilot hole; a press-in hinge's dowel holes stay what its catalogue gives.
HINGE_FIXING = (45.0, 9.5)
HINGE_SCREW_PILOT = (2.5, 10.0)
HINGE_PLATE_SPREAD = 32.0
# Two doors hinged on the two faces of one partition: the second door's hinges move this much
# towards its middle so the plate screws of the two doors do not meet inside the partition.
HINGE_STAGGER = 2 * SYSTEM_PITCH
# A hinge (cup, arm and mounting plate) stays this far from the faces of the boards on its upright: fixed
# boards and the shelves in their default places. A hinge that would meet one moves just past it.
HINGE_BOARD_CLEARANCE = 35.0
HINGE_MIN_END = 60.0            # a moved hinge stays this far from the door ends
HINGE_MIN_SPACING = 70.0        # and this far from the next hinge
# The two cups of a short door at least this far apart (centre to centre): the cups and the plate holes
# (±16 mm around each cup) stay clear of each other.
HINGE_CUP_GAP = max(HINGE_CUP + 2.0, HINGE_PLATE_SPREAD + HINGE_PLATE_HOLE[0] + 2.0)
LEG_PARTITION_CLEARANCE = 15.0  # a foot under a partition moves this far off its joint holes
BIFOLD_EDGE = 22.5              # bi-fold hinge cup centre from the corner edge of the second L door
BIFOLD_PLATE_LINE = 37.0        # bi-fold hinge plate on the back of door 1, from its corner edge
BIFOLD_PILOT = (2.5, 10.0)      # plate screw pilots (Ø, depth), ±16 mm around the hinge height
SHELF_PIN = 5.0
SHELF_PIN_DEPTH = 12.0
SHELF_PIN_DROP = 4.0            # pin hole centre below the shelf underside
# November 2026: shelves locked on Rafix 20 type connectors (Häfele Rafix 20 / Rafix TAB): a Ø20 housing bored into
# the shelf's underside, its centre RAFIX_CENTRE from the side panel (the bore stays open to the shelf's end, the bolt
# comes in through it), on a bolt screwed into a Ø5 system hole of the side at half the shelf's thickness (the maker's
# "dimension A"). The housing's bore: 12.7 mm deep in a 16 mm shelf, a little deeper in thicker ones.
RAFIX_HOUSING = 20.0
RAFIX_CENTRE = 9.5
RAFIX_BOLT = (5.0, 12.0)        # Ø, depth of the bolt's system hole in the side
RAFIX_MIN_SHELF = 16.0
# Hidden shelf supports: a Ø8 steel rod in the side and in the shelf's end, at half its thickness; nothing shows.
HIDDEN_SUPPORT = (8.0, 10.0, 30.0)  # Ø, depth in the side, depth in the shelf's end
HIDDEN_MIN_SHELF = 16.0
SLIDE_PILOT = (3.0, 10.0)
SLIDE_AXIS = 35.0               # slide centre line above the drawer box bottom
HANDLE_HOLE = 5.0
HANDLE_CLEARANCE = 5.0          # M4 handle screw through the drawer box front behind a drawer front
HANDLE_EDGE = 40.0              # door handle centre line from the free (opening) edge
HANDLE_END = 60.0               # handle end hole from the nearest door end
HANDLE_HEAD = 8.0               # Ø of the M4 screw head on the inside of a door or drawer front
HANDLE_HEAD_PROUD = 3.0         # how far that head stands out of the inside face
HANDLE_HEAD_ROOM = 1.0          # the head keeps this much off the front edge of a board behind the door
LATCH_EDGE = 60.0               # push latch centre from the opening edge of the door
LATCH_PLATE_HOLE = (5.0, 12.0)  # adapter plate on 32 mm system screws, two holes along the depth
LATCH_LENGTH = 76.0             # latch body behind the door (for the 3D model)
LEG_INSET = 60.0                # leg/leveller centre from the outer side face of the carcass (legs.MODELS edges)
LEG_EDGE = 80.0                 # leg/leveller centre from the front edge and from the back panel
LEG_PLINTH_ROOM = 5.0           # a leg's widest part keeps this far behind a clip-on plinth
GLIDE_EDGE = 10.0               # a glide's end from the front edge and from the back of a side
LEG_SPACING = 900.0             # more legs along the width when the span is larger than this
LEVELLER_INSERT = (10.0, 13.0)  # M8 threaded insert for a levelling foot (Ø, depth)
BOX_SCREW = (4.0, (8.0, 3.0))   # clearance hole, countersink
BOX_PILOT = (2.5, 30.0)
FACE_PILOT = (2.5, 10.0)
EDGE_DOWEL_DEPTH = 15.0         # L corner: the A and B boards are doweled edge to edge (half a dowel each)
FILLER_SCREW = (4.0, (8.0, 3.0))   # through the carcass into the filler cleat, countersunk inside
FILLER_PILOT = (2.5, 25.0)       # Ø, deepest pilot; a narrow cleat gets a shorter one (MIN_WALL left)
FILLER_SCREW_LENGTHS = (16.0, 20.0, 25.0, 30.0, 35.0, 40.0)
FILLER_SCREW_END = 100.0        # first/last filler screw from the ends of the cleat
MIN_WALL = 3.0                  # material left behind a blind hole
CROSS_WALL = 1.0                # wood left between an edge hole and a hole of another joint inside a board
# Stage K+: decor end panels are screwed from inside through the carcass side, a decor back panel through the
# cabinet's back; pilots in the decor panel stop MIN_WALL short of its visible face.
END_PANEL_EDGE = 60.0           # screw columns from the front and the back edge of the side
END_PANEL_SPACING = 500.0       # screws up the side at most this far apart
BACK_PANEL_EDGE = 60.0          # decor back screws from the boards round the back
BACK_PANEL_SPACING = 450.0

CONNECTOR_NAMES = {"minifix": "Minifix + dowel", "confirmat": "Confirmat screw",
                   "dowel": "Dowel + glue", "pocket": "Pocket screw",
                   "angle": "Angle connector", "cabineo": "Lamello Cabineo", NO_CONNECTOR: "None (no connectors)"}
# November 2026: Lamello Cabineo, "on the surface" (the brochure's machining drawing, p. 32): the pocket is three Ø15
# holes 11 mm deep in a row along the board, 11.2 mm apart, the first one's edge 3.6 mm from the board's end; the screw
# runs 5 mm under that face, through the 3.6 mm left, into the other board. The pocket takes boards from 12 mm.
CABINEO_POCKET = 15.0
CABINEO_FIRST = 3.6              # the first hole's centre from the board's end: it opens into the end (half round)
CABINEO_PITCH = 11.2
CABINEO_DEPTH = 11.0
CABINEO_AXIS = 5.0              # the screw under the pocket's face
CABINEO_MIN_BOARD = 12.0
CABINEO_INSERTS = ((14.0, 16.0, 12.3, 13.5), (17.0, 25.0, 15.3, 16.5))     # board from, to, insert, its hole's depth
HANDLE_SPACINGS = (96, 128, 160, 192, 224, 256, 288, 320)

PURPOSES = {
    "cam_housing": "Minifix housing", "cam_channel": "Minifix bolt channel", "cam_bolt": "Minifix bolt",
    "dowel_edge": "Dowel (edge)", "dowel_face": "Dowel (face)",
    "confirmat_through": "Confirmat clearance", "confirmat_pilot": "Confirmat pilot", "pocket": "Pocket screw",
    "angle_pilot": "Angle connector screw pilot", "hinge_screw_pilot": "Hinge cup screw pilot",
    "hinge_cup": "Hinge cup", "hinge_plate": "Hinge plate", "shelf_pin": "Shelf pin",
    "shelf_pin_adjust": "Shelf pin (adjustment)", "slide_carcass": "Slide (carcass)", "slide_drawer": "Slide (drawer)",
    # November 2026: Rafix connectors and hidden supports under the shelves.
    "rafix_bolt": "Rafix bolt", "rafix_bolt_adjust": "Rafix bolt (adjustment)", "rafix_housing": "Rafix housing",
    "hidden_support": "Hidden shelf support", "hidden_support_adjust": "Hidden shelf support (adjustment)",
    "hidden_support_shelf": "Hidden shelf support (in the shelf)",
    "handle": "Handle", "handle_clearance": "Handle screw clearance", "box_screw": "Box screw", "box_pilot": "Box screw pilot",
    "face_screw": "Front screw", "face_pilot": "Front screw pilot",
    "latch_plate": "Push latch plate", "leveller_insert": "Leveller insert",
    "bifold_cup": "Bi-fold hinge cup", "bifold_plate": "Bi-fold hinge plate", "filler_screw": "Filler screw", "filler_pilot": "Filler screw pilot",
    "end_panel_screw": "Decor end panel screw", "end_panel_pilot": "Decor end panel screw pilot",
    "back_panel_screw": "Decor back panel screw", "back_panel_pilot": "Decor back panel screw pilot",
    "duct": "Hood duct hole",
    # Stage F: supplier hinges and runners.
    "hinge_fixing": "Hinge cup dowel/screw", "slide_rear": "Runner rear hole (drawer)",
    "own_hole": "Hole (own operation)", "own_connector": "Connector hole (own connector)",
    # Interlocking panel joints: a through hole at a slot's inner corner, so a square board edge seats in it.
    "dog_bone": "Dog-bone (slot corner)",
    # October 2026: sliding doors.
    "track_screw": "Sliding track screw pilot", "flush_pull": "Flush pull", "sliding_fitting": "Sliding fitting",
    # October 2026: interior fittings (domain/interior.py).
    "rail_support": "Hanging rail support pilot", "pullout_runner": "Pull-out runner pilot",
    "lift_strut": "Lift-up strut pilot",
    # November 2026: a metal drawer box (its front's connection, its gallery rails, its back's holders).
    "box_front": "Drawer front connection (metal box)", "box_gallery": "Gallery rail hole (metal box)",
    "box_back": "Back holder screw pilot (metal box)",
    # November 2026: Lamello Cabineo.
    "cabineo_pocket": "Cabineo pocket", "cabineo_screw": "Cabineo screw hole",
}
ADJUST_PURPOSES = {"shelf_pin_adjust", "rafix_bolt_adjust", "hidden_support_adjust"}  # extra positions: yield to all
SIDE_SUPPORTS = {"shelf_pin", "rafix_bolt", "hidden_support"} | ADJUST_PURPOSES        # in the uprights, 32 mm rows
# A bore that opens into the board's end on purpose; an own connector's face hole may too (a pocket of a row of holes,
# like Cabineo's: OwnConnector.problems says when one does so by mistake).
OPEN_PURPOSES = {"rafix_housing", "cabineo_pocket", "own_connector"}
OPTIONAL_PURPOSES = {"slide_carcass", "slide_drawer", "box_pilot", "face_pilot", "filler_pilot",
                     "end_panel_pilot", "back_panel_pilot", "track_screw", "angle_pilot",
                     "hinge_screw_pilot", "box_front", "box_back"} | ADJUST_PURPOSES
AXIS_INDEX = {"X": 0, "Y": 1, "Z": 2}
NICHE_BOARDS = ("niche_floor", "niche_shelf", "niche_top")
SIDE_WORD = {"X-": "left", "X+": "right", "Y-": "front", "Y+": "back", "Z-": "bottom", "Z+": "top"}
OPPOSITE = {"-": "+", "+": "-"}


def connector_name(key: str, cabinet: Any = None) -> str:
    """The connector's name; the workshop's own by its name when the cabinet is given."""
    if key == OWN:
        own = getattr(cabinet, "own", None)
        return own.name if own is not None else tr("Own connector")
    return tr(CONNECTOR_NAMES[key])


def system_line(cabinet: Cabinet) -> float:
    """Hinge and latch plate line from the carcass front edge; inset doors push it back by their thickness."""
    return SYSTEM_LINE + cabinet.front_recess


def _spread(low: float, high: float, spacing: float) -> list[float]:
    """Evenly spaced positions from low to high, no more than `spacing` apart (at least the two ends)."""
    count = max(2, math.ceil((high - low) / spacing) + 1)
    return [round(low + i * (high - low) / (count - 1), 1) for i in range(count)]


def side_word(face: str) -> str:
    return tr(SIDE_WORD[face])


def _capital(text: str) -> str:
    return text[:1].upper() + text[1:]


@dataclass(frozen=True)
class Hole:
    role: str
    purpose: str
    face: str                               # entry face, e.g. "X+"
    origin: tuple[float, float, float]      # part-local entry point
    direction: tuple[float, float, float]   # unit vector into the material
    diameter: float
    depth: float
    through: bool = False
    counter_diameter: float = 0.0
    counter_depth: float = 0.0
    joint: str = ""                         # mating holes share a joint id

    @property
    def optional(self) -> bool:
        return self.purpose in OPTIONAL_PURPOSES

    @cached_property
    def angled(self) -> bool:
        """Not along an axis (a pocket screw); November 2026: worked out once per hole (the checks ask it per pair)."""
        return sum(1 for c in self.direction if abs(c) > 1e-9) > 1

    @property
    def name(self) -> str:
        return tr(PURPOSES.get(self.purpose, self.purpose))


GROOVE_NAMES = {"": "Back panel groove", "back_rabbet": "Back panel rabbet", "drawer_bottom": "Drawer bottom groove", "groove": "Groove",
                "rabbet": "Rabbet", "halving": "Cross-halving slot", "mortise": "Tab slot", "notch": "Tab notch",
                "gola": "Gola profile notch", "pocket": "Pocket (CNC front)", "chamfer": "Chamfer",
                "roundover": "Roundover", "cove": "Cove"}
# Interlocking panel joints: slots cut through the board (cross-halving slots from an edge, through slots for tabs,
# the notches between tabs), their inner corners relieved with dog-bone holes for the cutter.
SLOT_KINDS = ("halving", "mortise", "notch", "gola")       # gola: a Gola profile notch (October 2026)


@dataclass(frozen=True)
class Groove:
    """A milled groove: the removed box in part-local coordinates, entered from `face`. ``kind``: "" a back panel
    groove, drawer_bottom, groove or rabbet (a part's own operations, ``domain.operations``)."""
    role: str
    face: str
    low: tuple[float, float, float]
    high: tuple[float, float, float]
    kind: str = ""
    cutter: float = 0.0     # a slot (SLOT_KINDS): the largest cutter that may mill it (its dog-bones are this size)

    @property
    def through(self) -> bool:
        return self.kind in SLOT_KINDS

    @property
    def depth(self) -> float:
        index = AXIS_INDEX[self.face[0]]
        return round(self.high[index] - self.low[index], 3)

    @property
    def width(self) -> float:
        """The narrow in-plane size (what the cutter makes)."""
        sizes = [self.high[i] - self.low[i] for i in range(3) if i != AXIS_INDEX[self.face[0]]]
        return round(min(sizes), 3)

    @property
    def length(self) -> float:
        sizes = [self.high[i] - self.low[i] for i in range(3) if i != AXIS_INDEX[self.face[0]]]
        return round(max(sizes), 3)

    @property
    def name(self) -> str:
        return tr(GROOVE_NAMES.get(self.kind, GROOVE_NAMES[""]))


@dataclass(frozen=True)
class EdgeProfile:
    """November 2026: a chamfer, roundover or cove along a whole edge of a board, cut by a profile cutter from a large
    face (``face``) along the edge ``edge``; ``low``/``high`` is the corner box it lies in (part-local)."""
    role: str
    face: str
    edge: str
    kind: str                   # chamfer | roundover | cove
    size: float
    low: tuple[float, float, float]
    high: tuple[float, float, float]

    @property
    def name(self) -> str:
        return tr(GROOVE_NAMES[self.kind])

    @property
    def length(self) -> float:
        return round(max(self.high[i] - self.low[i] for i in range(3)), 3)

    @property
    def tool(self) -> str:
        """The cutter in words: "45° chamfer cutter, 3 mm", "Roundover cutter R6", "Cove cutter R8"."""
        size = f"{self.size:g}"
        return {"chamfer": tr("45° chamfer cutter, {size} mm", size=size),
                "roundover": tr("Roundover cutter R{size}", size=size),
                "cove": tr("Cove cutter R{size}", size=size)}[self.kind]

    def box(self) -> "Groove":
        """The corner box as a groove (the checks of holes against milled boxes)."""
        return Groove(self.role, self.face, self.low, self.high, self.kind)


@dataclass(frozen=True)
class DrillIssue:
    code: str
    message: str
    role: str = ""


@dataclass(frozen=True)
class FaceView:
    """A drilled face seen from outside: u to the right, v up, never mirrored."""
    role: str
    face: str
    name: str
    u_axis: str
    v_axis: str
    flip_u: bool
    width: float
    height: float
    edges: dict          # "left"/"right"/"bottom"/"top" -> edge name
    points: tuple        # (u, v, hole) in view coordinates
    grooves: tuple = ()  # (u0, v0, u1, v1, groove) in view coordinates
    profiles: tuple = ()  # (u0, v0, u1, v1, profile): the strip of the face an edge profile takes (November 2026)
    designs: tuple = ()   # ``formniture_link.DesignCut``s of a front's Formniture design on this face, view coordinates


@dataclass
class DrillingPlan:
    cabinet: Cabinet
    holes: list[Hole] = field(default_factory=list)
    issues: list[DrillIssue] = field(default_factory=list)
    counts: Counter = field(default_factory=Counter)
    grooves: list[Groove] = field(default_factory=list)
    elevation: float = 0.0          # the cabinet's bottom above the floor (door handles, O1 handle exceptions)
    profiles: list[EdgeProfile] = field(default_factory=list)      # chamfers, roundovers, coves (November 2026)

    def for_role(self, role: str) -> list[Hole]:
        return [h for h in self.holes if h.role == role]

    def grooves_for(self, role: str) -> list[Groove]:
        return [g for g in self.grooves if g.role == role]

    def profiles_for(self, role: str) -> list[EdgeProfile]:
        return [p for p in self.profiles if p.role == role]

    def roles(self) -> list[str]:
        order = [p.role for p in self.cabinet.parts()]
        present = {h.role for h in self.holes} | {g.role for g in self.grooves} | {p.role for p in self.profiles}
        present |= set(self.designs())
        present |= {p.role for p in self.cabinet.parts() if p.shape or p.bends}    # November 2026: own outline, bent
        return [r for r in order if r in present]

    def designs(self) -> dict:
        """{role: Formniture machining} of the fronts whose design is milled (November 2026; ``formniture_link``)."""
        return getattr(self.cabinet, "front_machining", dict)()

    def face_views(self, role: str) -> list[FaceView]:
        part = {p.role: p for p in self.cabinet.parts()}[role]
        views = []
        holes = self.for_role(role)
        grooves = self.grooves_for(role)
        profiles = self.profiles_for(role)
        faces = {h.face for h in holes} | {g.face for g in grooves} | {p.face for p in profiles}
        machining = self.designs().get(role)
        if machining is not None:
            from ..formniture_link import design_faces, faces_of
            faces |= set(design_faces(machining, faces_of(self.cabinet, part)))
        if part.shape and not any(face[0] == part.thickness_axis for face in faces):
            faces.add(part.thickness_axis + "-")        # November 2026: a board's own shape is cut from a large face
        if part.bends:                                  # … and a bent side's kerfs from its inner face
            faces.add(part.bends[0].inner_face)
        for face in sorted(faces, key=_face_order(part)):
            views.append(face_view(self.cabinet, part, face, [h for h in holes if h.face == face],
                                   [g for g in grooves if g.face == face], [p for p in profiles if p.face == face],
                                   machining))
        return views


    def shown_views(self, role: str) -> list[FaceView]:
        """The faces as the drilling plan shows them: a bent board's large faces as its flat blank, with the kerfs
        on its inner face (``flat_view``); the machines take ``face_views``."""
        part = {p.role: p for p in self.cabinet.parts()}[role]
        views = self.face_views(role)
        return [flat_view(view, part) for view in views] if part.bends else views


@dataclass(frozen=True)
class KerfStrip:
    """A kerf of a bent board drawn on its flat blank (``flat_view``), as the grooves are."""
    depth: float

    @property
    def name(self) -> str:
        return tr("Kerf")


def flat_view(view: FaceView, part: CabinetPart) -> FaceView:
    """November 2026: a bent board's large face as its flat blank: the straight part with the arcs and runs before
    and after it, the holes moved along (those on the runs where they are), the kerfs across the inner face. An edge
    stays as it is."""
    bend = part.bends[0]
    axis = "XYZ"[bend.a]
    if view.face[0] != "XYZ"[bend.t] or axis not in (view.u_axis, view.v_axis):
        return view
    low = sum(b.developed for b in part.bends if b.s2 > 0)
    high = sum(b.developed for b in part.bends if b.s2 < 0)
    along_u = view.u_axis == axis
    flip = view.flip_u if along_u else False
    straight = part.size[bend.a]
    total = straight + low + high
    shift = high if flip else low
    if along_u:
        points = tuple((u + shift, v, hole) for u, v, hole in view.points)
        grooves = [(u0 + shift, v0, u1 + shift, v1, g) for u0, v0, u1, v1, g in view.grooves]
        width, height = total, view.height
    else:
        points = tuple((u, v + shift, hole) for u, v, hole in view.points)
        grooves = [(u0, v0 + shift, u1, v1 + shift, g) for u0, v0, u1, v1, g in view.grooves]
        width, height = view.width, total
    if view.face == bend.inner_face:
        for item in part.bends:
            kerfs = item.kerfs
            for centre in kerfs.centres():
                at = low - centre if item.s2 > 0 else low + straight + centre
                at = total - at if flip else at
                start, end = round(at - kerfs.width / 2, 3), round(at + kerfs.width / 2, 3)
                grooves.append((start, 0.0, end, height, KerfStrip(kerfs.depth)) if along_u
                               else (0.0, start, width, end, KerfStrip(kerfs.depth)))
    return replace(view, width=width, height=height, points=points, grooves=tuple(grooves))


# --- helpers ----------------------------------------------------------------------
def _face_order(part: CabinetPart):
    def key(face: str) -> tuple:
        return (face[0] != part.thickness_axis, face)
    return key


def _round(value: float) -> float:
    return round(value * 2) / 2


def face_name(cabinet: Cabinet, part: CabinetPart, face: str) -> str:
    axis = face[0]
    if axis != part.thickness_axis:
        return _capital(tr("{side} edge", side=side_word(face)))
    name = _capital(tr("{side} face", side=side_word(face)))
    interior = _faces_interior(cabinet, part, face)
    if interior is None:
        return name
    where = tr("inner") if interior else tr("outer, visible") if part.group == "front" else tr("outer")
    return f"{name} ({where})"


def _faces_interior(cabinet: Cabinet, part: CabinetPart, face: str) -> bool | None:
    if part.group in ("shelf", "back", "filler", "end_panel", "bound") \
            or part.role.startswith(("divider", "partition_")) \
            or part.role in NICHE_BOARDS:
        return None
    index = AXIS_INDEX[face[0]]
    centre = [cabinet.width / 2, cabinet.depth / 2, cabinet.height / 2][index]
    if cabinet.corner_type == "l_shape" and index == 1:
        centre = (cabinet.depth - cabinet.corner_width + cabinet.depth) / 2
    part_centre = part.position[index] + part.size[index] / 2
    if part.group == "drawer":
        # A drawer box part faces the centre of its own box, not of the cabinet.
        own = drawer_box_of(part.role)
        box = [p for p in cabinet.parts() if p.group == "drawer" and drawer_box_of(p.role) == own]
        centre = (min(p.position[index] for p in box) + max(p.position[index] + p.size[index] for p in box)) / 2
    toward = 1 if centre > part_centre else -1
    return (1 if face[1] == "+" else -1) == toward


def face_view(cabinet: Cabinet, part: CabinetPart, face: str, holes: list[Hole],
              grooves: list[Groove] | None = None, profiles: list[EdgeProfile] | None = None,
              machining: Any = None) -> FaceView:
    normal_axis = face[0]
    others = [a for a in "XYZ" if a != normal_axis]
    if "Z" in others:
        v_axis = "Z"
    elif normal_axis == part.thickness_axis:
        v_axis = part.plane_axes()[1][0]
    else:
        v_axis = part.thickness_axis
    u_axis = next(a for a in others if a != v_axis)
    u_vec = [0, 0, 0]
    v_vec = [0, 0, 0]
    u_vec[AXIS_INDEX[u_axis]] = 1
    v_vec[AXIS_INDEX[v_axis]] = 1
    cross = (u_vec[1] * v_vec[2] - u_vec[2] * v_vec[1], u_vec[2] * v_vec[0] - u_vec[0] * v_vec[2],
             u_vec[0] * v_vec[1] - u_vec[1] * v_vec[0])
    outward = cross[AXIS_INDEX[normal_axis]] * (1 if face[1] == "+" else -1)
    flip_u = outward < 0
    u_index, v_index = AXIS_INDEX[u_axis], AXIS_INDEX[v_axis]
    width, height = part.size[u_index], part.size[v_index]
    points = []
    for hole in holes:
        u = hole.origin[u_index]
        points.append((width - u if flip_u else u, hole.origin[v_index], hole))
    def strip(item: Any) -> tuple:
        u0, u1 = item.low[u_index], item.high[u_index]
        if flip_u:
            u0, u1 = width - u1, width - u0
        return (round(u0, 3), round(item.low[v_index], 3), round(u1, 3), round(item.high[v_index], 3), item)
    rectangles = [strip(groove) for groove in grooves or ()]
    u_low, u_high = side_word(f"{u_axis}-"), side_word(f"{u_axis}+")
    if flip_u:
        u_low, u_high = u_high, u_low
    edges = {"left": u_low, "right": u_high, "bottom": side_word(f"{v_axis}-"), "top": side_word(f"{v_axis}+")}
    designs = ()
    if machining is not None:
        from ..formniture_link import face_cuts, faces_of
        designs = face_cuts(machining, face, faces_of(cabinet, part))
    return FaceView(part.role, face, face_name(cabinet, part, face), u_axis, v_axis, flip_u, width, height,
                    edges, tuple(sorted(points, key=lambda p: (p[0], p[1]))), tuple(rectangles),
                    tuple(strip(profile) for profile in profiles or ()), designs)


def _vector(axis: str, value: float) -> list[float]:
    vector = [0.0, 0.0, 0.0]
    vector[AXIS_INDEX[axis]] = value
    return vector


def _thickness(part: CabinetPart) -> float:
    return part.size[AXIS_INDEX[part.thickness_axis]]


class _Builder:
    def __init__(self, cabinet: Cabinet, elevation: float):
        self.cabinet = cabinet
        self.elevation = elevation
        self.parts = {p.role: p for p in cabinet.parts()}
        self.plan = DrillingPlan(cabinet, elevation=elevation)

    # Holes on a planar face of `part`; `point` is in cabinet coordinates.
    def face_hole(self, part: CabinetPart, face: str, point: list[float], purpose: str, diameter: float,
                  depth: float, joint: str = "", through: bool = False, counter: tuple = (0.0, 0.0)) -> None:
        local = [point[i] - part.position[i] for i in range(3)]
        axis = AXIS_INDEX[face[0]]
        local[axis] = 0.0 if face[1] == "-" else part.size[axis]
        direction = _vector(face[0], 1.0 if face[1] == "-" else -1.0)
        thickness = part.size[axis]
        if through:
            depth = thickness
        self.plan.holes.append(Hole(part.role, purpose, face, tuple(_round_mm(v) for v in local), tuple(direction),
                                    diameter, round(depth, 2), through, counter[0], counter[1], joint))

    def issue(self, code: str, message: str, role: str = "") -> None:
        if not any(i.code == code and i.message == message for i in self.plan.issues):
            self.plan.issues.append(DrillIssue(code, message, role))


def _round_mm(value: float) -> float:
    return round(value, 3) + 0.0


def _blind(depth: float, thickness: float) -> float:
    return max(0.0, min(depth, thickness - MIN_WALL))


# --- doors ---------------------------------------------------------------------------
def drawer_box_of(role: str) -> str:
    """``drawer_b2_1_side_l`` -> ``drawer_b2_1``: the drawer a box part belongs to."""
    match = re.match(r"(drawer_(?:b\d+_)?\d+|drawer_s_b\d+g\d+(?:_\d+)+)_", role)
    return match.group(1) if match else ""


BOARDS_INSIDE = ("carcass", "shelf", "plinth")     # boards whose ends stand against a side, a top or a partition


def _boards_on(b: _Builder, board: CabinetPart, axis: int, plane: float, face: str, y: float,
               y_to: float | None = None) -> list[CabinetPart]:
    """Carcass boards, shelves and the plinth standing against `face` of `board` (at `plane` along `axis`) at depth
    y (or anywhere from y to ``y_to``); a shelf on pins counts across its SHELF_PLAY."""
    low, high = (y, y) if y_to is None else (min(y, y_to), max(y, y_to))
    result = []
    for part in b.parts.values():
        if part.role == board.role or part.group not in BOARDS_INSIDE:
            continue
        end = part.position[axis] if face[1] == "+" else part.position[axis] + part.size[axis]
        gap = (end - plane) if face[1] == "+" else (plane - end)
        reach = SHELF_PLAY if part.group == "shelf" else 0.0
        if -1e-6 < gap < reach + 1e-6 and part.position[1] - 1e-6 <= high \
                and low <= part.position[1] + part.size[1] + 1e-6:
            result.append(part)
    return result
