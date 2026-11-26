"""Drilling model: every hole of a cabinet, generated from the specification.

One source of truth for the drilling plan, hardware counts, technical drawings, CNC files
and the holes shown in the 3D FreeCAD model. Pure Python; shared with FreeCAD 3.11.

Coordinates are part-local millimetres (origin at the panel's minimum corner, cabinet axes:
X width, Y depth, Z height). A hole starts at ``origin`` on its entry ``face`` and goes
``depth`` along ``direction`` into the material. Grooves (a back panel in a groove) are
milled boxes in the same part-local coordinates.

Fitting dimensions follow the common 32 mm system and widely used European fittings
(Minifix 15, Ø8×30 dowels, 7×50 confirmat, Ø35 hinge cups). They are defaults, not a
standard: the drilling plan states them so the workshop can check them against its fittings.
"""
from collections import Counter
from dataclasses import dataclass, field, fields, replace
from functools import cached_property, lru_cache
import math
from typing import Any
import re

from mobilya.i18n import language, tr
from .cabinet import (  # noqa: F401 (re-exported option lists)
    APPLIANCE_FRONT, BACK_GROOVE_SETBACK, BACK_GROOVE_WIDTH_PLAY, CONNECTORS, FACE_HANDLE_EDGE, FRAME_GROOVE,
    SHELF_FRONT_SETBACK, SHELF_PLAY, SHELF_SUPPORTS, TOP_RAIL_ROLES, Cabinet, CabinetPart, DoorLeaf, cutout_name,
    handle_name, shelf_support_name,
)
from .cabinet import HANDLE_KEYS as _HANDLE_KEYS
from . import interior_tree
from .cabinet import ANGLE_TYPES, CABINEO_NAMES, CABINEO_TYPES, DOWEL_SIZES, HINGE_END_RANGE, MINIFIX_SIZES
from .connectors import OWN
from .cabinet import NO_CONNECTOR, NO_SUPPORT
from .suppliers import HingeSetting, hinge_setting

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


def hinge_edge(angle: int) -> float:
    """Cup centre distance from the hinge edge of the door for this opening angle (Freeniture's generic hinge)."""
    return HINGE_CUP / 2 + HINGE_CUP_DISTANCE.get(angle, HINGE_CUP_DISTANCE[110])


@dataclass(frozen=True)
class HingeGeometry:
    """Where a cabinet's hinges are drilled: Freeniture's generic hinge, or the supplier system it was drawn with."""
    edge: float                         # cup centre from the hinge edge of the door
    cup: float
    cup_depth: float
    fixing: tuple = ()                  # (spacing, offset away from the edge) of the cup's dowels or screws
    fixing_hole: tuple = ()             # (Ø, depth); () = nothing drilled for them
    plate: tuple = ()                   # ((from the carcass front edge, up from the hinge height), …)
    plate_hole: tuple = HINGE_PLATE_HOLE
    setting: HingeSetting | None = None


def hinge_geometry(cabinet: Cabinet) -> HingeGeometry:
    """Stage F: the cup, its fixing and the plate holes of the cabinet's hinges (cached per cabinet and language)."""
    return _hinge_geometry(cabinet, language())


@lru_cache(maxsize=1024)
def _hinge_geometry(cabinet: Cabinet, _language: str) -> HingeGeometry:
    system = cabinet.hinge_system
    if system is None:
        line = system_line(cabinet)
        return HingeGeometry(hinge_edge(cabinet.hinge_angle), HINGE_CUP, HINGE_CUP_DEPTH, HINGE_FIXING,
                             plate=((line, -HINGE_PLATE_SPREAD / 2), (line, HINGE_PLATE_SPREAD / 2)))
    fallback = HINGE_CUP_DISTANCE.get(cabinet.hinge_angle, HINGE_CUP_DISTANCE[110])
    setting = hinge_setting(system, cabinet.door_overlay, cabinet.overlay, cabinet.hinge_angle, fallback)
    back = cabinet.front_recess + (system.inset_back if cabinet.inset else 0.0)
    plate = tuple((y + back, dz) for y, dz in system.plate_holes)
    return HingeGeometry(system.cup_diameter / 2 + setting.boring, system.cup_diameter, system.cup_depth,
                         system.fixing, system.fixing_hole, plate, system.plate_hole, setting)


def framed_hinge_minimum(angle: int, cabinet: Cabinet | None = None) -> float:
    """Narrowest stile of a framed door that holds the hinge cup with MIN_WALL of wood beyond it (below it a framed
    door is refused; files from before the quality round keep opening)."""
    if cabinet is not None and cabinet.hinge_system is not None:
        geometry = hinge_geometry(cabinet)
        return geometry.edge + geometry.cup / 2 + MIN_WALL
    return hinge_edge(angle) + HINGE_CUP / 2 + MIN_WALL


def framed_cup_minimum(angle: int, cabinet: Cabinet | None = None) -> float:
    """Narrowest stile whose hinge cup (and the cup's dowels or screws) keeps MIN_WALL of wood to the panel groove.

    The groove runs FRAME_GROOVE deep into the stile's inner edge in the middle of its thickness, and the 13 mm deep
    cup reaches that depth: the cup must stop MIN_WALL short of the groove bottom (110°: 22.5 + 17.5 + 3 + 10 = 53 mm).
    A narrower stile is drilled but reported (``cup_stile``): the boring head would open the groove and cut the panel."""
    if cabinet is not None and cabinet.hinge_system is not None:
        geometry = hinge_geometry(cabinet)
        reach = geometry.cup / 2
        if geometry.fixing and geometry.fixing_hole:
            reach = max(reach, geometry.fixing[1] + geometry.fixing_hole[0] / 2)
        return geometry.edge + reach + MIN_WALL + FRAME_GROOVE
    return hinge_edge(angle) + HINGE_CUP / 2 + MIN_WALL + FRAME_GROOVE


def system_line(cabinet: Cabinet) -> float:
    """Hinge and latch plate line from the carcass front edge; inset doors push it back by their thickness."""
    return SYSTEM_LINE + cabinet.front_recess


def _spread(low: float, high: float, spacing: float) -> list[float]:
    """Evenly spaced positions from low to high, no more than `spacing` apart (at least the two ends)."""
    count = max(2, math.ceil((high - low) / spacing) + 1)
    return [round(low + i * (high - low) / (count - 1), 1) for i in range(count)]


def _leg_frame(cabinet: Cabinet) -> tuple[float, float, float]:
    """(x from the outer sides, y of the front legs, y of the rear legs): the model's rule or the cabinet's own insets
    (November 2026); behind a clip-on plinth the legs stand right behind it (and in front of one at the back), so
    the plinth's setback moves them too."""
    from .legs import edges, footprint
    leg = cabinet.leg
    side, edge = edges(leg, cabinet.leg_top, cabinet.leg_bottom, cabinet.leg_inset, cabinet.leg_edge)
    front, rear = edge, cabinet.interior_depth - edge
    if cabinet.is_table:
        # November 2026: a table's legs stand inside the aprons (the sides and the rails), screwed under the top.
        t, half = cabinet.panel_thickness, footprint(leg, cabinet.leg_top, cabinet.leg_bottom) / 2 + 1.0
        side = max(side, t + half)
        front = max(front, (t if cabinet.front_rail_height else 0.0) + half)
        rear = min(rear, cabinet.depth - (t if cabinet.has_back_rail else 0.0) - half)
    if cabinet.clip_plinth:
        room = footprint(leg, cabinet.leg_top, cabinet.leg_bottom) / 2 + LEG_PLINTH_ROOM
        t = cabinet.panel_thickness
        front = cabinet.plinth_setback + t + room
        if cabinet.plinth_back:
            carcass = cabinet.depth - cabinet.back_thickness if cabinet.back_type == "surface" else cabinet.depth
            rear = carcass - cabinet.plinth_back_setback - t - room
    return side, front, rear


def _glide_positions(cabinet: Cabinet) -> list[tuple[float, float]]:
    """Plastic glides under the sides' bottom edges, at the front and at the back, and more under the bottom of a
    wide cabinet; each lies along the depth."""
    from .legs import GLIDE
    t, half = cabinet.panel_thickness, GLIDE[1] / 2
    edge = max(t, GLIDE[0]) / 2        # a glide wider than the side stays under the carcass
    xs = _spread(edge, cabinet.width - edge, LEG_SPACING)
    ys = (GLIDE_EDGE + half, cabinet.interior_depth - GLIDE_EDGE - half)
    return [(round(x, 1), y) for y in ys for x in xs]


def leg_positions(cabinet: Cabinet) -> list[tuple[float, float]]:
    """(x, y) centres of the legs (levelling feet, glides) under the carcass, in cabinet coordinates."""
    if not cabinet.on_feet:
        return []
    if cabinet.corner_type == "l_shape":
        return _l_leg_positions(cabinet)
    if cabinet.leg_model == "glide":
        return _clear_of_bends(cabinet, _glide_positions(cabinet))
    return _clear_of_bends(cabinet, _leg_rule_positions(cabinet))


def _leg_half(cabinet: Cabinet) -> float:
    """Half the widest part of a leg (a glide: half its length) under the carcass."""
    from .legs import GLIDE, footprint
    if cabinet.leg_model == "glide":
        return max(GLIDE) / 2
    return footprint(cabinet.leg, cabinet.leg_top, cabinet.leg_bottom) / 2


def _clear_of_bends(cabinet: Cabinet, points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """November 2026: a leg under a bent edge stood in the air (the corner the arc takes is not under the carcass any
    more): at a bent vertical edge it moves in along the corner's diagonal until all of it is under the boards inside
    the arc; at a bent bottom edge (left, right, front, back) it moves in past the arc, onto the flat underside."""
    if not cabinet.bends:
        return points
    from .bends import bends_of
    half, t = _leg_half(cabinet), cabinet.panel_thickness
    w, d = float(cabinet.width), float(cabinet.depth)
    parts = {p.role: p for p in cabinet.parts()}
    moved = []
    for x, y in points:
        for bend in bends_of(cabinet.bends):
            r = float(bend.radius)
            if bend.edge in ("front_left", "front_right", "back_left", "back_right"):
                sx = 1.0 if bend.side == "left" else -1.0
                sy = 1.0 if bend.end == "front" else -1.0
                side = parts.get(bend.side)
                if side is None:
                    continue
                # The side's straight part starts where its arc ends: the arc's centre is r in from both faces.
                cx = side.position[0] + r if sx > 0 else side.position[0] + side.size[0] - r
                cy = side.position[1] if sy > 0 else side.position[1] + side.size[1]
                t = side.size[0]
                inside_x, inside_y = (x < cx) if sx > 0 else (x > cx), (y < cy) if sy > 0 else (y > cy)
                if not (inside_x and inside_y):
                    continue                    # not in the corner the arc rounds
                reach = max(0.0, r - t - float(bend.cover) - half)
                dx, dy = x - cx, y - cy
                far = math.hypot(dx, dy)
                if far > reach + 1e-6:
                    x, y = (cx + dx * reach / far, cy + dy * reach / far) if far > 1e-9 else (cx, cy)
            elif bend.edge == "bottom_left":
                x = max(x, r + half)
            elif bend.edge == "bottom_right":
                x = min(x, w - r - half)
            elif bend.edge == "bottom_front":
                y = max(y, r + half)
            elif bend.edge == "bottom_back":
                y = min(y, d - r - half)
        moved.append((round(x, 1), round(y, 1)))
    return moved


def _leg_rule_positions(cabinet: Cabinet) -> list[tuple[float, float]]:
    """The legs where the rule puts them (no bends taken into account)."""
    side, front, rear = _leg_frame(cabinet)
    xs = _spread(side, cabinet.width - side, LEG_SPACING)
    ys = _spread(front, rear, LEG_SPACING)          # a deep piece (a bed) gets rows of legs between too
    if cabinet.is_table:                            # a table stands on its four corners (room for the knees)
        xs, ys = [xs[0], xs[-1]], [ys[0], ys[-1]]
    # A middle foot under a partition would meet the partition's joint holes in the bottom: move it aside.
    centres = [p.position[0] + p.size[0] / 2 for p in cabinet.parts() if p.role.startswith("partition_")]
    for index, x in enumerate(xs):
        for centre in centres:
            if abs(x - centre) < LEG_PARTITION_CLEARANCE:
                xs[index] = round(centre + (LEG_PARTITION_CLEARANCE if x >= centre else -LEG_PARTITION_CLEARANCE), 1)
    return [(x, y) for y in ys for x in xs]


def _l_leg_positions(cabinet: Cabinet) -> list[tuple[float, float]]:
    """Legs under both arms of an L corner: arm A like a straight cabinet, arm B along its own front."""
    w, d, wb, b = cabinet.width, cabinet.depth, cabinet.corner_width, cabinet.back_thickness
    inset, front, rear = _leg_frame(cabinet)
    edge = d - b - rear             # from the back panel
    xs = _spread(inset, w - inset, LEG_SPACING)
    points = [(x, y) for y in (front, d - b - edge) for x in xs]
    ys = _spread(d - wb + inset, -inset, LEG_SPACING)
    points += [(x, y) for x in (w - d + front, w - b - edge) for y in ys]
    if cabinet.corner_side == "left":
        points = [(round(w - x, 1), y) for x, y in points]
    return points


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
            from .formniture_link import design_faces, faces_of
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


def hinge_count(door_height: float) -> int:
    """Common manufacturer guidance for 18 mm fronts of normal weight."""
    if door_height <= 900:
        return 2
    if door_height <= 1600:
        return 3
    if door_height <= 2000:
        return 4
    return 5


HINGE_MIN_PITCH = 250.0         # mm: hinges closer together than this along a door do nothing but cost
HINGE_EXTRA = 2                 # a door may take this many hinges more than its height asks for (a heavy front)


def max_hinges(length: float) -> int:
    """The most hinges a door of this length along its hinge edge sensibly takes: two more than its height asks for
    (``hinge_count``), at most one every ``HINGE_MIN_PITCH`` between the end cups — never fewer than two."""
    by_pitch = int(max(length - 2 * HINGE_END, 0.0) // HINGE_MIN_PITCH) + 1
    return max(2, min(hinge_count(length) + HINGE_EXTRA, by_pitch))


def hinge_positions(door_height: float, staggered: bool = False, count: int | None = None,
                    end: float = HINGE_END) -> list[float]:
    """Cup centre heights measured from the door bottom edge; staggered ones move towards the middle.

    The two cups of a short door keep HINGE_CUP_GAP between them (they move towards the door ends, never
    closer than HINGE_MIN_END), and a staggered pair moves only as far as that gap allows (outwards when it
    cannot move in). ``count``: the number of hinges a production rule or the door's own setting asks for (None: by
    the door height). ``end``: the first and last cup from the door ends (the cabinet's ``hinge_end``, November
    2026); on a door too short for it the cups keep HINGE_CUP_GAP between them."""
    count = count or hinge_count(door_height)
    end = float(end)
    if count == 2 and door_height - 2 * end < HINGE_CUP_GAP:
        end = max(HINGE_MIN_END, (door_height - HINGE_CUP_GAP) / 2)
    elif count > 2 and end > HINGE_END:       # a longer distance asked for: the cups keep HINGE_CUP_GAP between them
        end = max(HINGE_END, min(end, (door_height - HINGE_CUP_GAP * (count - 1)) / 2))
    span = door_height - 2 * end
    positions = [round(end + i * span / (count - 1), 1) for i in range(count)]
    if staggered:
        shift = HINGE_STAGGER
        if count == 2:
            # Plate holes of the two doors (±16 mm around each cup) must stay `reach` apart: the shift avoids
            # 0 and the plate spread.
            reach = HINGE_PLATE_HOLE[0] + 2
            shift = min(shift, (span - HINGE_CUP_GAP) / 2)
            if shift < HINGE_PLATE_SPREAD + reach:
                shift = min(shift, HINGE_PLATE_SPREAD - reach)
            if shift < reach:
                shift = -min(reach, end - HINGE_MIN_END)
        positions = [round(z + shift if z <= door_height / 2 else z - shift, 1) for z in positions]
    return positions


JOINT_SPACINGS = {"minifix": 600, "confirmat": 250, "dowel": 150, "pocket": 200, "angle": 400, "cabineo": 300}


def joint_positions(kind: str, length: float, end: float = JOINT_END_OFFSET, spacing: float = 0.0,
                    minimum: int = 0) -> list[float]:
    """Connector positions along a joint of the given length (stage BP3: a workshop rule may give its own distance
    from the ends and largest spacing; the defaults are the cabinets'). ``minimum``: at least this many connectors
    (a production rule: a centre one on a long joint), spread the same way; a joint too short for two keeps one."""
    if kind == NO_CONNECTOR:          # November 2026: no connectors, nothing along the joint
        return []
    e = end
    if length < 2 * e + SYSTEM_PITCH:
        if kind == "dowel" and length >= 64:
            return [_round(length / 2 - 16), _round(length / 2 + 16)]
        return [_round(length / 2)]
    spacing = spacing or JOINT_SPACINGS[kind]
    count = max(2, math.ceil((length - 2 * e) / spacing) + 1, int(minimum or 0))
    return [_round(e + i * (length - 2 * e) / (count - 1)) for i in range(count)]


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
        from .formniture_link import face_cuts, faces_of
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


# --- carcass joints -----------------------------------------------------------------
@dataclass(frozen=True)
class _End:
    """One end of a rail and the board it is jointed to."""
    axis: str            # the axis along which the rail ends
    sign: str            # "-": the end at the low coordinate, "+": the high one
    host: str            # role of the board the end meets
    face: str            # face of the host the end meets
    shift: float = 0.0   # joints moved along the joint line (rails meeting a partition from its right)


def _between(cabinet: Cabinet, rail: CabinetPart) -> list[_End]:
    """A horizontal rail between the two uprights of its bay (the carcass sides for full-width rails)."""
    left, right = cabinet.bay_uprights(rail.bay) if rail.bay >= 0 else ("left", "right")
    # Rails on both faces of a partition sit at the same heights; the right-hand ones move half a
    # pitch back so their bolt and dowel holes never meet inside the partition.
    shift = SYSTEM_PITCH / 2 if left.startswith("partition_") else 0.0
    return [_End("X", "-", left, "X+", shift), _End("X", "+", right, "X-")]


def _rails(cabinet: Cabinet, parts: dict[str, CabinetPart]) -> list[tuple[CabinetPart, str, list[_End]]]:
    """(rail part, housing face sign, jointed ends) for every butt joint of the carcass."""
    if cabinet.corner_type == "l_shape":
        return _l_rails(cabinet, parts)
    if cabinet.is_gap:              # an appliance slot has no carcass to joint
        return []
    over, under = cabinet.top_over_sides, cabinet.bottom_under_sides
    rails = [(parts[role], sign) for role, sign in (("bottom", "+"), ("top", "-")) if role in parts
             and not (role == "top" and all(over)) and not (role == "bottom" and all(under))]
    # Under a sink or hob: the rails replacing the top, housings on the underside or on the inner face.
    for role in TOP_RAIL_ROLES:
        if role in parts:
            flat = parts[role].thickness_axis == "Z"
            rails.append((parts[role], "-" if flat or role == "top_rail_back" else "+"))
    rails += [(p, "+") for p in parts.values() if p.role.startswith("divider")]
    rails += [(p, "-") for p in parts.values() if p.group == "shelf" and cabinet.shelf_fixed(p.role)
              and not interior_tree.is_board(p.role)]       # an intermediate shelf: between its own boards (below)
    if "plinth" in parts and cabinet.has_plinth:        # a clip-on plinth (on legs) has no joints
        rails.append((parts["plinth"], "+"))
    if "plinth_back" in parts and cabinet.has_plinth:   # its hidden face is towards the front
        rails.append((parts["plinth_back"], "-"))
    # Back rails of an open cabinet: housings on the face against the wall; a table's or a bed's front rail: on its
    # inner face.
    rails += [(p, "+") for p in parts.values() if p.role.startswith("back_rail") or p.role == "front_rail"]
    # Stage K: the fixed boards round an appliance niche, housings on their undersides.
    rails += [(p, "-") for p in parts.values() if p.role in NICHE_BOARDS]
    result = [(rail, sign, _between(cabinet, rail)) for rail, sign in rails]
    # November 2026: a top over one side only (a bottom under one side) is jointed only into the other side.
    for k, (rail, sign, ends) in enumerate(result):
        lying = over if rail.role == "top" else under if rail.role == "bottom" else None
        if lying is not None and any(lying):
            result[k] = (rail, sign, [e for e in ends if not lying[e.host == "right"]])
    for k in range(1, cabinet.partition_count + 1):
        result.append((parts[f"partition_{k}"], "+",
                       [_End("Z", "-", "bottom", "Z+"), _End("Z", "+", "top", "Z-")]))
    result += _split_rails(cabinet, parts)
    # A top over the sides: the sides end on its underside; a bottom under them (November 2026): they stand on its top
    # face. The housings on their inner faces.
    for index, (side, sign) in enumerate((("left", "+"), ("right", "-"))):
        side_ends = ([_End("Z", "-", "bottom", "Z+")] if under[index] else []) + \
            ([_End("Z", "+", "top", "Z-")] if over[index] else [])
        if side_ends:
            result.append((parts[side], sign, side_ends))
    if "headboard" in parts:
        # November 2026: a bed's sides and bottom end on the headboard's front face.
        head = [_End("Y", "+", "headboard", "Y-")]
        result += [(parts["left"], "+", head), (parts["right"], "-", head)]
        if "bottom" in parts:
            result.append((parts["bottom"], "+", head))
    return result


def _facing(parts: dict[str, CabinetPart], axis: str, at: float, high: bool, point: list[float]) -> CabinetPart | None:
    """The board lying across ``axis`` (its thickness along it) whose high (or low) face is at ``at`` and that covers
    ``point`` in its other two directions: what an intermediate board meets, as built (the bottom, a fixed middle
    panel, a moved shelf, a side, a partition, another intermediate board …)."""
    i = AXIS_INDEX[axis]
    for part in parts.values():
        if part.thickness_axis != axis or part.bought:
            continue
        if abs(part.position[i] + (part.size[i] if high else 0.0) - at) > 0.5:
            continue
        if all(part.position[j] - 0.5 <= point[j] <= part.position[j] + part.size[j] + 0.5 for j in range(3) if j != i):
            return part
    return None


def _split_rails(cabinet: Cabinet, parts: dict[str, CabinetPart]) -> list[tuple[CabinetPart, str, list[_End]]]:
    """November 2026: the intermediate boards of the split gaps (interior_tree): an upright jointed to the boards under
    and over it (housings on its X+ face, like a partition), a fixed intermediate shelf to the boards beside it. Like
    the rails on a partition's right face, the joints coming to a board from its other face move half a pitch: an
    upright under a shelf another one stands on, a shelf meeting a board that is not the left side."""
    if not cabinet.splits:
        return []
    boxes = cabinet.space_boxes()
    uprights = [p for p in parts.values() if (interior_tree.board_of(p.role) or ("",))[0] == "x"]
    result = []
    for part in parts.values():
        board = interior_tree.board_of(part.role)
        if board is None:
            continue
        axis, space, _ = board
        if axis == "x":
            centre = [part.position[0] + part.size[0] / 2, part.position[1] + part.size[1] / 2, 0.0]
            top = part.position[2] + part.size[2]
            below = _facing(parts, "Z", part.position[2], True, centre)
            above = _facing(parts, "Z", top, False, centre)
            ends = [_End("Z", "-", below.role, "Z+")] if below is not None else []
            if above is not None:
                stacked = any(other is not part and abs(other.position[0] - part.position[0]) < 1.0
                              and abs(other.position[2] - (above.position[2] + above.size[2])) < 0.5
                              for other in uprights)
                ends.append(_End("Z", "+", above.role, "Z-", SYSTEM_PITCH / 2 if stacked else 0.0))
            result.append((part, "+", ends))
        elif cabinet.shelf_fixed(part.role) and space in boxes:
            x0, x1 = boxes[space][:2]
            centre = [0.0, part.position[1] + part.size[1] / 2, part.position[2] + part.size[2] / 2]
            left, right = _facing(parts, "X", x0, True, centre), _facing(parts, "X", x1, False, centre)
            ends = [_End("X", "-", left.role, "X+", SYSTEM_PITCH / 2 if left.role != "left" else 0.0)] \
                if left is not None else []
            if right is not None:
                ends.append(_End("X", "+", right.role, "X-"))
            result.append((part, "-", ends))
    return result


# The joints a production rule names: what a board is jointed as (domain.production_rules targets them by these).
JOINT_CLASSES = ("carcass", "fixed_shelf", "divider", "partition", "rail", "plinth")


def joint_class(cabinet: Cabinet, rail: CabinetPart) -> str:
    role = rail.role
    if role.startswith("divider"):
        return "divider"
    if role.startswith(("partition_", "upright_")):    # an intermediate upright is jointed like a partition
        return "partition"
    if role.startswith("plinth"):
        return "plinth"
    if role.startswith("back_rail"):
        return "rail"
    if rail.group == "shelf":
        return "fixed_shelf"
    return "carcass"            # bottom, top (and the rails replacing it), the boards round a niche, sides under a top


def joint_lines(cabinet: Cabinet) -> list[tuple[str, str, float]]:
    """(board role, joint class, joint length) of every butt joint of the carcass, as the joint engine drills them
    (one line per jointed board: both its ends have the same length)."""
    parts = {p.role: p for p in cabinet.parts()}
    result = []
    for rail, _, ends in _rails(cabinet, parts):
        if not ends:
            continue
        joint_axis = next(a for a in "XYZ" if a not in (rail.thickness_axis, ends[0].axis))
        result.append((rail.role, joint_class(cabinet, rail), rail.size[AXIS_INDEX[joint_axis]]))
    return result


def _l_rails(cabinet: Cabinet, parts: dict[str, CabinetPart]) -> list[tuple[CabinetPart, str, list[_End]]]:
    """L corner: arm A boards end on the side of arm A, arm B boards on the corner end panel."""
    side = "left" if cabinet.corner_side == "right" else "right"
    a_end = _End("X", "-", side, "X+") if side == "left" else _End("X", "+", side, "X-")
    b_end = _End("Y", "-", "corner_end", "Y+")
    rails = [(parts["bottom"], "+", [a_end]), (parts["bottom_b"], "+", [b_end]),
             (parts["top"], "-", [a_end]), (parts["top_b"], "-", [b_end])]
    for part in parts.values():
        if part.group == "shelf" and cabinet.shelf_fixed(part.role):
            rails.append((part, "-", [b_end] if part.role.endswith("_b") else [a_end]))
    if "plinth" in parts and cabinet.has_plinth:
        # Plinth A meets plinth B, whose hidden face is towards the wall.
        inner = "X-" if side == "left" else "X+"
        plinth_end = _End("X", "+", "plinth_b", inner) if side == "left" else _End("X", "-", "plinth_b", inner)
        rails.append((parts["plinth"], "+", [a_end, plinth_end]))
        rails.append((parts["plinth_b"], "+" if side == "left" else "-", [b_end]))
    return rails


def carcass_joint_positions(cabinet: Cabinet, kind: str, length: float, role: str,
                            minimum: int | None = None) -> list[float]:
    """Connector positions along one carcass joint: by the rule its connector has in the cabinet's hole template
    (October 2026) when there is one, by the cabinets' own rule otherwise; a production rule's least number of
    connectors on top."""
    if kind == NO_CONNECTOR:
        return []
    from .hole_templates import read
    template = read(cabinet.hole_template)
    own = cabinet.own if kind == OWN else None
    rule_kind = own.kind if own is not None else kind
    rule = template.rule(rule_kind) if template is not None else None
    minimum = cabinet.connectors_for(role) if minimum is None else minimum
    spacing = own.spacing if own is not None else JOINT_SPACINGS[kind]
    if rule is not None:
        found = rule.positions(length, spacing, minimum)
        if found is not None:
            return found
    if own is not None:         # the workshop's connector by Freeniture's rule: its own spacing and distance
        return joint_positions("own", length, own.end, own.spacing, minimum)
    return joint_positions(kind, length, minimum=minimum)


def _carcass_joints(b: _Builder) -> None:
    cabinet, parts = b.cabinet, b.parts
    from .hole_templates import read
    template = read(cabinet.hole_template)
    cam_rule = template.rule("minifix") if template is not None else None
    flipped = flipped_roles(cabinet)
    dowels = DOWEL_SIZES[cabinet.dowel_size]                    # (Ø, length, face depth)
    cam, cam_a, cam_least = MINIFIX_SIZES[cabinet.minifix_size]
    for rail, housing_sign, ends in _rails(cabinet, parts):
        if rail.role in flipped:        # the cam housings and pocket holes on the other face (October 2026)
            housing_sign = OPPOSITE[housing_sign]
        thickness_axis = rail.thickness_axis
        t_index = AXIS_INDEX[thickness_axis]
        rail_t = rail.size[t_index]
        own_kind = cabinet.connector_of(rail.role)
        if own_kind == NO_CONNECTOR:        # November 2026: "none": no holes, no connectors in its joints
            continue
        for end in ends:
            if cabinet.bends and end.host not in parts:     # November 2026: a board a bend replaced
                continue
            host = parts[end.host]
            kind = own_kind
            if kind == "confirmat" and end.host.startswith(("partition_", "upright_")) and end.axis == "X":
                # The screw head would sit under the board on the other face of the partition.
                kind = "dowel"
                b.issue("confirmat_partition", tr("Confirmat screws cannot be driven through a partition with boards "
                                                  "on both faces; those joints are doweled."), end.host)
            joint_axis = next(a for a in "XYZ" if a not in (thickness_axis, end.axis))
            e_index, j_index = AXIS_INDEX[end.axis], AXIS_INDEX[joint_axis]
            length = rail.size[j_index]
            host_t = _thickness(host)
            outer = f"{end.face[0]}{OPPOSITE[end.face[1]]}"
            end_coord = rail.position[e_index] if end.sign == "-" else rail.position[e_index] + rail.size[e_index]
            inward = 1 if end.sign == "-" else -1
            start = rail.position[j_index]
            if cabinet.bends:               # November 2026: joined along a bent board's straight part only
                if not host.position[e_index] - 0.5 <= end_coord <= host.position[e_index] + host.size[e_index] + 0.5:
                    continue                # the rail stops beside the bend: it does not meet the side
                low = max(start, host.position[j_index])
                length = min(start + length, host.position[j_index] + host.size[j_index]) - low
                start = low
                if length <= 2 * JOINT_END_OFFSET:
                    continue
            for index, p in enumerate(carcass_joint_positions(cabinet, kind, length, rail.role)):
                p = min(p + end.shift, length - MINIFIX_HOUSING) if end.shift else p
                joint = f"{rail.role}-{end.host}-{index + 1}"
                point = list(rail.position)
                point[e_index] = end_coord
                point[j_index] = start + p
                point[t_index] = rail.position[t_index] + rail_t / 2
                edge_face = f"{end.axis}{end.sign}"
                if kind == "minifix":
                    housing_face = f"{thickness_axis}{housing_sign}"
                    housing = list(point)
                    housing[e_index] = end_coord + inward * cam_a
                    b.face_hole(rail, housing_face, housing, "cam_housing", cam,
                                _blind(rail_t / 2 + 4.5, rail_t), joint)
                    b.face_hole(rail, edge_face, point, "cam_channel", MINIFIX_EDGE_HOLE, cam_a, joint)
                    b.face_hole(host, end.face, point, "cam_bolt", MINIFIX_BOLT[0], _blind(MINIFIX_BOLT[1], host_t),
                                joint)
                    b.plan.counts["minifix"] += 1
                    if length >= 2 * JOINT_END_OFFSET + SYSTEM_PITCH and (cam_rule is None or cam_rule.dowels):
                        dowel = list(point)
                        dowel[j_index] += SYSTEM_PITCH if p < length / 2 else -SYSTEM_PITCH
                        _dowel(b, rail, host, edge_face, end.face, dowel, f"{joint}d", host_t, dowels)
                elif kind == "dowel":
                    _dowel(b, rail, host, edge_face, end.face, point, joint, host_t, dowels)
                elif kind == OWN:
                    _own_connector(b, cabinet.own, rail, host, end, point, joint, housing_sign,
                                   1.0 if p < length / 2 else -1.0)
                elif kind == "angle":
                    # A two-part angle connector in the inside corner (on the face a cam housing would take): two
                    # screws into each board, where the maker's drawing puts them (cabinet.ANGLE_TYPES); the bolt
                    # joining the halves needs no hole.
                    rail_spacing, rail_from, host_spacing, host_from, _ = ANGLE_TYPES[cabinet.angle_type]
                    corner = housing_sign
                    if rail.role not in flipped and not _angle_fits(rail, host, t_index, corner, host_from):
                        corner = OPPOSITE[corner]           # the other inside corner (the host ends there)
                    surface = rail.position[t_index] + (rail_t if corner == "+" else 0.0)
                    for along in (-rail_spacing / 2, rail_spacing / 2):
                        on_rail = list(point)
                        on_rail[e_index] = end_coord + inward * rail_from
                        on_rail[j_index] += along
                        b.face_hole(rail, f"{thickness_axis}{corner}", on_rail, "angle_pilot", ANGLE_PILOT[0],
                                    _blind(ANGLE_PILOT[1], rail_t), joint)
                    for along in (-host_spacing / 2, host_spacing / 2):
                        on_host = list(point)
                        on_host[t_index] = surface + (host_from if corner == "+" else -host_from)
                        on_host[j_index] += along
                        b.face_hole(host, end.face, on_host, "angle_pilot", ANGLE_PILOT[0],
                                    _blind(ANGLE_PILOT[1], host_t), joint)
                    b.plan.counts["angle"] += 1
                    b.plan.counts[f"angle:{cabinet.angle_type}"] += 1
                elif kind == "cabineo":
                    _cabineo(b, rail, host, end, point, joint, f"{thickness_axis}{housing_sign}", end_coord, inward)
                elif kind == "confirmat":
                    b.face_hole(host, outer, point, "confirmat_through", CONFIRMAT_THROUGH, host_t, joint,
                                through=True, counter=CONFIRMAT_HEAD)
                    b.face_hole(rail, edge_face, point, "confirmat_pilot", CONFIRMAT_PILOT,
                                CONFIRMAT_LENGTH - host_t + 2, joint)
                    b.plan.counts["confirmat"] += 1
                else:
                    _pocket(b, rail, thickness_axis, _pocket_face_sign(rail, housing_sign), end.sign, end_coord,
                            point, joint, end.axis)
            if kind == "minifix" and min(rail_t, host_t) < cam_least:
                b.issue("minifix_thin", tr("Minifix {size} needs boards of at least {minimum} mm ({part} {thickness} "
                                           "mm). Choose dowels or confirmat.", size=f"{cam:g}",
                                           minimum=f"{cam_least:g}", part=rail.display_name,
                                           thickness=f"{rail_t:g}"), rail.role)
            if kind == "cabineo":
                _cabineo_checks(b, rail, host)
            if own_kind == OWN:
                for problem in cabinet.own.problems(rail_t, min(_thickness(parts[e.host]) for e in ends)):
                    b.issue("own_connector", tr("{part}: {problem}", part=rail.display_name, problem=problem),
                            rail.role)
            edge_diameter = {"minifix": MINIFIX_EDGE_HOLE, "dowel": dowels[0],
                             "confirmat": CONFIRMAT_PILOT}.get(kind, 0)
            if edge_diameter and rail_t - edge_diameter < 6:
                b.issue("edge_burst", tr("{part} edge is {thickness} mm; too thin for a Ø{diameter} edge hole, the "
                                         "edge may burst.", part=rail.display_name, thickness=f"{rail_t:g}",
                                         diameter=f"{edge_diameter:g}"), rail.role)


def _own_connector(b: _Builder, own: Any, rail: CabinetPart, host: CabinetPart, end: _End, point: list[float],
                   joint: str, housing_sign: str, inward_along: float) -> None:
    """The workshop's connector (domain/connectors.py) at one point of a joint: its holes in the jointed board's face
    (where a cam housing goes) and edge and in the face of the board it meets; a shift along the joint goes towards
    the middle of the joint, an offset from the middle of the board towards its face side."""
    t_index = AXIS_INDEX[rail.thickness_axis]
    e_index = AXIS_INDEX[end.axis]
    j_index = next(AXIS_INDEX[a] for a in "XYZ" if a not in (rail.thickness_axis, end.axis))
    rail_t, host_t = _thickness(rail), _thickness(host)
    inward = 1 if end.sign == "-" else -1
    towards_face = 1 if housing_sign == "+" else -1
    for hole in own.holes:             # one joint: its holes may meet on purpose (a housing and its channel)
        at = list(point)
        at[j_index] += inward_along * hole.shift
        if hole.surface == "face":
            at[e_index] += inward * hole.from_end
            b.face_hole(rail, f"{rail.thickness_axis}{housing_sign}", at, "own_connector", hole.diameter,
                        hole.blind(rail_t), joint, through=hole.through)
        elif hole.surface == "edge":
            at[t_index] += towards_face * hole.off_centre
            b.face_hole(rail, f"{end.axis}{end.sign}", at, "own_connector", hole.diameter, hole.depth, joint)
        else:                           # a through hole from the outside, where its screw goes in
            at[t_index] += towards_face * hole.off_centre
            face = f"{end.face[0]}{OPPOSITE[end.face[1]]}" if hole.through else end.face
            b.face_hole(host, face, at, "own_connector", hole.diameter, hole.blind(host_t), joint,
                        through=hole.through)
    b.plan.counts["own_connector"] += 1


def cabineo_hole(cabinet: Cabinet, host_t: float) -> tuple[float, float, str]:
    """(Ø, depth, the insert or the screw it takes: "insert_12.3" …, "screw_12" …) of a Cabineo's hole in the other
    board's face, for that board's thickness."""
    return cabineo_hole_of(cabinet.cabineo_type, host_t)


def cabineo_hole_of(kind: str, host_t: float) -> tuple[float, float, str]:
    """``cabineo_hole`` for a Cabineo type ("8", "12", "8_m6", "x")."""
    length, diameter, _, _ = CABINEO_TYPES[kind]
    if kind == "8_m6":
        for low, high, insert, depth in CABINEO_INSERTS:
            if host_t <= high + 1e-6 and (host_t >= low - 1e-6 or insert == CABINEO_INSERTS[0][2]):
                return diameter, depth, f"insert_{insert:g}"
        return diameter, CABINEO_INSERTS[-1][3], f"insert_{CABINEO_INSERTS[-1][2]:g}"
    if kind == "x":
        length = 12.0 if host_t >= CABINEO_TYPES["12"][2] - 1e-6 else 8.0
        return diameter, length, f"screw_{length:g}"
    return diameter, length, ""


def _cabineo(b: _Builder, rail: CabinetPart, host: CabinetPart, end: _End, point: list[float], joint: str,
             face: str, end_coord: float, inward: int) -> None:
    """November 2026: one Lamello Cabineo: its pocket in the jointed board's face (where a cam housing goes) at its
    end, its screw's hole in the other board CABINEO_AXIS under that face."""
    t_index, e_index = AXIS_INDEX[rail.thickness_axis], AXIS_INDEX[end.axis]
    rail_t, host_t = _thickness(rail), _thickness(host)
    depth = min(CABINEO_DEPTH, rail_t - 1.0)
    for k in range(3):
        at = list(point)
        at[e_index] = end_coord + inward * (CABINEO_FIRST + k * CABINEO_PITCH)
        b.face_hole(rail, face, at, "cabineo_pocket", CABINEO_POCKET, depth, joint)
    surface = rail.position[t_index] + (rail_t if face[1] == "+" else 0.0)
    at = list(point)
    at[t_index] = surface - CABINEO_AXIS if face[1] == "+" else surface + CABINEO_AXIS
    diameter, hole, part = cabineo_hole(b.cabinet, host_t)
    # The brochure drills the hole as deep as the screw or the insert needs, also in a board only 1 mm thicker.
    b.face_hole(host, end.face, at, "cabineo_screw", diameter, max(0.0, min(hole, host_t - 1.0)), joint)
    b.plan.counts["cabineo"] += 1
    if part:
        b.plan.counts[f"cabineo:{part}"] += 1


def _cabineo_checks(b: _Builder, rail: CabinetPart, host: CabinetPart) -> None:
    """What the brochure asks of the boards: the pocket's board from 12 mm, the other board from the type's least."""
    cabinet = b.cabinet
    name = tr(CABINEO_NAMES[cabinet.cabineo_type])
    if _thickness(rail) < CABINEO_MIN_BOARD - 1e-6:
        b.issue("cabineo_thin", tr("{connector} needs boards of at least {minimum} mm for its pocket ({part} "
                                   "{thickness} mm).", connector=name, minimum=f"{CABINEO_MIN_BOARD:g}",
                                   part=rail.display_name, thickness=f"{_thickness(rail):g}"), rail.role)
    least = CABINEO_TYPES[cabinet.cabineo_type][2]
    if _thickness(host) < least - 1e-6:
        b.issue("cabineo_thin", tr("{connector} needs a board of at least {minimum} mm for its screw ({part} "
                                   "{thickness} mm).", connector=name, minimum=f"{least:g}", part=host.display_name,
                                   thickness=f"{_thickness(host):g}"), host.role)


def _angle_fits(rail: CabinetPart, host: CabinetPart, t_index: int, sign: str, reach: float) -> bool:
    """An angle connector on this face of the board has the other board beside it to take its screws (`reach` from
    the board's face)."""
    surface = rail.position[t_index] + (rail.size[t_index] if sign == "+" else 0.0)
    at = surface + (reach if sign == "+" else -reach)
    margin = ANGLE_PILOT[0]
    return host.position[t_index] + margin <= at <= host.position[t_index] + host.size[t_index] - margin


FACED_PURPOSES = ("cam_housing", "pocket", "angle_pilot", "cabineo_pocket")     # holes a board takes in a large face


def flipped_roles(cabinet: Cabinet) -> set[str]:
    """The boards whose cam lock housings and pocket holes go into their other large face (a part exception)."""
    if not cabinet.overrides:
        return set()
    return {role for role, own in cabinet.overrides_by_role().items() if own.get("flip_holes")}


def faced_roles(cabinet: Cabinet) -> set[str]:
    """The boards that take cam lock housings or pocket holes in a large face: those can be drilled from the other
    face. Dowels and confirmat go into edges and through the side from its outside; hinge cups, shelf pins and handle
    holes have one right face."""
    return {h.role for h in drilling_plan(cabinet).holes if h.purpose in FACED_PURPOSES}


def flip_problems(cabinet: Cabinet) -> dict[tuple[str, str], str]:
    """A board told to take its holes on the other face that has no cam lock housing or pocket hole now."""
    flipped = flipped_roles(cabinet)
    if not flipped:
        return {}
    faced = faced_roles(cabinet)
    return {(role, "flip_holes"): tr("Only cam lock housings (minifix) and pocket holes are drilled into a face; this "
                                     "part has none now (carcass joints: {joint}).",
                                     joint=connector_name(cabinet.connector, cabinet))
            for role in flipped - faced}


def _dowel(b: _Builder, rail: CabinetPart, side: CabinetPart, edge_face: str, inner: str, point: list[float],
           joint: str, side_t: float, size: tuple = (DOWEL, DOWEL_LENGTH, DOWEL_FACE_DEPTH)) -> None:
    diameter, length, face = size
    face_depth = _blind(face, side_t)
    b.face_hole(rail, edge_face, point, "dowel_edge", diameter, length - face_depth + 1, joint)
    b.face_hole(side, inner, point, "dowel_face", diameter, face_depth, joint)
    b.plan.counts["dowel"] += 1
    if face_depth < 9:
        b.issue("dowel_shallow", tr("{part} {thickness} mm; the dowel face hole can only be {depth} mm deep (at "
                                    "least 9 mm recommended).", part=side.display_name, thickness=f"{side_t:g}",
                                    depth=f"{face_depth:g}"), side.role)


def _pocket_face_sign(rail: CabinetPart, housing_sign: str) -> str:
    """The face the pocket holes go in: the hidden one. Plinths and back rails show their front, shelves and
    the boards round a niche their top, so their pockets go where a cam housing would (back face, underside);
    the other boards take them on the face opposite the housing (the bottom's underside, the top's top face,
    a fixed middle panel's underside)."""
    hidden_housing = rail.group in ("plinth", "shelf") or rail.role.startswith("back_rail") or \
        rail.role in NICHE_BOARDS or rail.role in ("left", "right")      # sides under a top over them: inner face
    return housing_sign if hidden_housing else OPPOSITE[housing_sign]


def _pocket(b: _Builder, rail: CabinetPart, thickness_axis: str, face_sign: str, end: str, end_coord: float,
            point: list[float], joint: str, end_axis: str = "X") -> None:
    t_index, e_index = AXIS_INDEX[thickness_axis], AXIS_INDEX[end_axis]
    half = rail.size[t_index] / 2
    angle = math.radians(POCKET_ANGLE)
    run = half / math.tan(angle)
    inward = 1 if end == "-" else -1
    entry = list(point)
    entry[e_index] = end_coord + inward * run
    entry[t_index] = rail.position[t_index] + (0.0 if face_sign == "-" else rail.size[t_index])
    local = [entry[i] - rail.position[i] for i in range(3)]
    direction = [0.0, 0.0, 0.0]
    direction[e_index] = -inward * math.cos(angle)
    direction[t_index] = (1 if face_sign == "-" else -1) * math.sin(angle)
    depth = half / math.sin(angle) - 8
    b.plan.holes.append(Hole(rail.role, "pocket", f"{thickness_axis}{face_sign}",
                             tuple(_round_mm(v) for v in local), tuple(round(v, 6) for v in direction),
                             POCKET, round(depth, 2), False, 0.0, 0.0, joint))
    b.plan.counts["pocket"] += 1


def _edge_dowels(b: _Builder) -> None:
    """L corner: the A and B boards of the bottom, top and shelves are glued edge to edge on dowels."""
    cabinet, parts = b.cabinet, b.parts
    if cabinet.corner_type != "l_shape" or cabinet.connector == NO_CONNECTOR:
        return
    pairs = [(role[:-2], role) for role in parts if role.endswith("_b") and role[:-2] in parts
             and parts[role].thickness_axis == "Z"]
    for a_role, b_role in pairs:
        a, bb = parts[a_role], parts[b_role]
        length = bb.size[0]
        for index, p in enumerate(joint_positions("dowel", length)):
            joint = f"{a_role}-{b_role}-{index + 1}"
            point = [bb.position[0] + p, 0.0, bb.position[2] + bb.size[2] / 2]
            b.face_hole(a, "Y-", point, "dowel_edge", DOWEL, EDGE_DOWEL_DEPTH, joint)
            b.face_hole(bb, "Y+", point, "dowel_edge", DOWEL, EDGE_DOWEL_DEPTH, joint)
            b.plan.counts["dowel"] += 1


def _bend_seams(b: _Builder) -> None:
    """November 2026: where the run of a bent board meets another board: the board shortened beside a bent top or
    bottom edge edge to edge on dowels; a run to the far side on the side beyond it (into its face, or the side's top
    edge into the run's inner face). Holes on the run stand where the flat blank has them (past the box)."""
    cabinet, parts = b.cabinet, b.parts
    if not cabinet.bends:
        return
    diameter, length, face_depth = DOWEL_SIZES[cabinet.dowel_size]
    for part in list(parts.values()):
        for bend in part.bends:
            if not bend.meets or bend.join != "dowel" or bend.meets not in parts:
                continue
            other = parts[bend.meets]
            t, a, h = bend.t, bend.a, bend.h
            low = max(part.position[h], other.position[h])
            high = min(part.position[h] + part.size[h], other.position[h] + other.size[h])
            if high - low <= 2 * JOINT_END_OFFSET:
                continue
            corner_t, corner_a = bend.corner(part)
            end_t = corner_t + bend.s1 * (bend.radius + bend.extend)          # the run's end
            box_end = part.position[a] if bend.s2 > 0 else part.position[a] + part.size[a]
            other_face = "XYZ"[t] + ("-" if bend.s1 > 0 else "+")
            facing = other.position[t] if bend.s1 > 0 else other.position[t] + other.size[t]
            edge_to_edge = "XYZ".index(other.thickness_axis) == a
            for index, p in enumerate(joint_positions("dowel", high - low)):
                joint = f"{part.role}-{other.role}-bend-{index + 1}"
                on_run, on_other = [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]
                on_run[h] = on_other[h] = low + p
                if edge_to_edge or abs(facing - end_t) < 0.5:
                    # the run's end edge: on the flat blank the box's end face (``PartBend.end_face``)
                    on_run[a], on_run[t] = box_end, part.position[t] + part.size[t] / 2
                    on_other[t] = end_t
                    on_other[a] = corner_a + bend.s2 * bend.thickness / 2
                    depth = EDGE_DOWEL_DEPTH if edge_to_edge else _blind(face_depth, _thickness(other))
                    b.face_hole(part, bend.end_face, on_run, "dowel_edge", diameter,
                                EDGE_DOWEL_DEPTH if edge_to_edge else length - depth + 1, joint)
                    b.face_hole(other, other_face, on_other, "dowel_edge" if edge_to_edge else "dowel_face",
                                diameter, depth, joint)
                else:
                    # the side beyond lies under the run: its end edge into the run's inner face
                    middle = other.position[t] + other.size[t] / 2
                    along = bend.kerfs.arc + bend.s1 * (middle - corner_t) - bend.radius
                    on_run[a] = box_end - bend.s2 * along
                    on_run[t] = part.position[t] + part.size[t] if bend.s1 > 0 else part.position[t]
                    on_other[t], on_other[a] = middle, corner_a + bend.s2 * bend.thickness
                    end_face = "XYZ"[a] + ("+" if bend.s2 < 0 else "-")
                    depth = _blind(face_depth, bend.thickness)
                    b.face_hole(part, bend.inner_face, on_run, "dowel_face", diameter, depth, joint)
                    b.face_hole(other, end_face, on_other, "dowel_edge", diameter, length - depth + 1, joint)
                b.plan.counts["dowel"] += 1


def frame_dowel_heights(frame: float) -> list[float]:
    """Dowels in a butt joint of a framed door, from the rail's outer edge: clear of that edge and of the panel
    groove along its inner edge (MIN_WALL of wood to both); two when they fit a dowel apart, else one."""
    low = MIN_WALL + DOWEL / 2
    high = frame - FRAME_GROOVE - MIN_WALL - DOWEL / 2
    if high < low - 1e-9:
        return []
    if high - low < 2 * DOWEL - 1e-9:
        return [round((low + high) / 2, 3)]
    return [round(low + (high - low) / 4, 3), round(high - (high - low) / 4, 3)]


def _frame_dowels(b: _Builder) -> None:
    """Butt-jointed framed doors: every rail end on dowels into the inner edge of its stile (half a dowel each)."""
    cabinet, parts = b.cabinet, b.parts
    for leaf in cabinet.door_leaves():
        if not leaf.framed or cabinet.joint_of(leaf) != "butt" or f"{leaf.role}_rail_b" not in parts:
            continue
        frame = cabinet.frame_of(leaf)
        heights = frame_dowel_heights(frame)
        if not heights:
            b.issue("frame_dowel", tr("{part}: a {frame} mm frame leaves no room for the dowels beside the panel "
                                      "groove.", part=leaf.title, frame=f"{frame:g}"), f"{leaf.role}_rail_b")
            continue
        for rail_name in ("rail_b", "rail_t"):
            rail = parts[f"{leaf.role}_{rail_name}"]
            for end, stile_name, rail_face, stile_face in (("l", "stile_l", "X-", "X+"), ("r", "stile_r", "X+", "X-")):
                stile = parts[f"{leaf.role}_{stile_name}"]
                x = rail.position[0] if end == "l" else rail.position[0] + rail.size[0]
                for index, height in enumerate(heights):
                    z = rail.position[2] + (height if rail_name == "rail_b" else rail.size[2] - height)
                    point = [x, rail.position[1] + rail.size[1] / 2, z]
                    joint = f"{rail.role}-{end}-{index + 1}"
                    b.face_hole(rail, rail_face, point, "dowel_edge", DOWEL, EDGE_DOWEL_DEPTH, joint)
                    b.face_hole(stile, stile_face, point, "dowel_edge", DOWEL, EDGE_DOWEL_DEPTH, joint)
                    b.plan.counts["dowel"] += 1


# --- doors ---------------------------------------------------------------------------
def drawer_box_of(role: str) -> str:
    """``drawer_b2_1_side_l`` -> ``drawer_b2_1``: the drawer a box part belongs to."""
    match = re.match(r"(drawer_(?:b\d+_)?\d+|drawer_s_b\d+g\d+(?:_\d+)+)_", role)
    return match.group(1) if match else ""


def _rule_plated(cabinet: Cabinet) -> set[tuple[str, str]]:
    """(partition, face) pairs that carry hinge plates by the rule when every bay has its doors.

    A door hinged on the right-hand face of a partition staggers its hinges when the bay on the left would hinge
    a door on the other face, also when that bay has no doors (drawers down to the floor): the doors of one bay
    never move their hinges because another bay changed."""
    if not cabinet.door_count or not cabinet.partition_count or cabinet.is_corner or cabinet.sliding:
        return set()
    plated = set()
    for bay in range(cabinet.bay_count - 1):
        k = cabinet.door_count - 1               # the rightmost door of the bay meets the partition
        if cabinet._rule_hinge_side(bay, k) == "right":
            plated.add((f"partition_{bay + 1}", "X-"))
    return plated


def _hinges(b: _Builder) -> None:
    cabinet, parts = b.cabinet, b.parts
    leaves = [leaf for leaf in cabinet.door_leaves() if not leaf.bifold and not leaf.track]
    geometry = hinge_geometry(cabinet)
    edge, cup_depth = geometry.edge, geometry.cup_depth
    line = system_line(cabinet)
    hosts = {leaf.role: cabinet.hinge_upright(leaf) for leaf in leaves}
    plated: set[tuple[str, str]] = set()
    rule_plated = _rule_plated(cabinet)
    # Stage 4: doors over spaces on the two faces of one upright may be of other heights: a door on its right-hand face
    # staggers its hinges only where its plates would meet those of a door on the other face.
    faced: dict[tuple[str, str], list[float]] = {}
    for leaf in leaves:
        if leaf.space and not leaf.flap and hosts[leaf.role].startswith(("partition_", "upright_")):
            faced.setdefault((hosts[leaf.role], "X+" if leaf.hinge_side == "left" else "X-"), []).extend(
                leaf.position[2] + z for z in hinge_positions(leaf.size[2], False, cabinet.hinges_for(leaf.role),
                                                              cabinet.hinge_end))
    if leaves:
        _hinge_system_issues(b, geometry)
    for leaf in leaves:
        own = hinge_cabinet(cabinet, leaf.role)          # October 2026: a door's own hinge
        geometry = hinge_geometry(own)
        edge, cup_depth = geometry.edge, geometry.cup_depth
        if leaf.flap:
            _flap_hinges(b, leaf, geometry, line)
            continue
        width, ft, height = leaf.size
        name = leaf.title
        side_name = leaf.hinge_side
        host = parts[leaf.stile(side_name)]
        if ft < cup_depth + MIN_WALL:
            b.issue("door_thin", tr("{part} {thickness} mm; a Ø35 hinge cup needs a door of at least {minimum} mm.",
                                    part=name, thickness=f"{ft:g}",
                                    minimum=f"{cup_depth + MIN_WALL:g}"), host.role)
        if height < 2 * HINGE_MIN_END + HINGE_CUP_GAP:
            b.issue("door_short", tr("{part} {height} mm; too short for two hinges.", part=name,
                                     height=f"{height:g}"), host.role)
        if leaf.framed and framed_cup_minimum(own.hinge_angle, own) > cabinet.frame_of(leaf) + 1e-9:
            b.issue("cup_stile", tr("{part}: the Ø35 hinge cup does not fit a {frame} mm stile; use a frame of at "
                                    "least {minimum} mm.", part=name, frame=f"{cabinet.frame_of(leaf):g}",
                                    minimum=f"{framed_cup_minimum(own.hinge_angle, own):g}"), host.role)
        x = leaf.position[0] + (edge if side_name == "left" else width - edge)
        upright = hosts[leaf.role]
        inner = "X+" if side_name == "left" else "X-"
        # The second door hinged on a partition (from its other face) staggers its hinges.
        other_face = (upright, f"X{OPPOSITE[inner[1]]}")
        staggered = bool(upright) and inner == "X+" and (other_face in plated or other_face in rule_plated)
        wanted = cabinet.hinges_for(leaf.role)              # the door's own setting or a production rule
        if wanted and wanted > max_hinges(height):
            b.issue("door_hinges", tr("{part} {height} mm takes at most {most} hinges; it gets {most}, not {count}.",
                                      part=name, height=f"{height:g}", most=max_hinges(height), count=wanted),
                    host.role)
            wanted = max_hinges(height)
        if wanted and (height - 2 * HINGE_MIN_END) / (wanted - 1) < HINGE_CUP_GAP - 1e-9:
            b.issue("door_hinges", tr("{part} {height} mm is too short for {count} hinges.", part=name,
                                      height=f"{height:g}", count=wanted), host.role)
            wanted = None
        # November 2026: on a side bent at its top or bottom the plates stay on its straight part
        end = max(own.hinge_end, cabinet.bent_hinge_end(leaf, parts) if cabinet.bends else 0.0)
        if leaf.space and upright and inner == "X+":
            mine = [leaf.position[2] + z for z in hinge_positions(height, False, wanted, end)]
            reach = HINGE_PLATE_SPREAD + HINGE_PLATE_HOLE[0] + 2
            staggered = any(abs(a - b) < reach for a in mine for b in faced.get(other_face, ()))
        positions = hinge_positions(height, staggered, wanted, end)
        if upright:
            plated.add((upright, inner))
            positions = _clear_of_boards(b, leaf, parts[upright], inner, line, positions)
        for number, z in enumerate(positions, 1):
            joint = f"{leaf.role}-hinge-{number}"
            cup = [x, host.position[1] + host.size[1], leaf.position[2] + z]
            b.face_hole(host, "Y+", cup, "hinge_cup", geometry.cup, _blind(cup_depth, host.size[1]), joint)
            if geometry.fixing:
                # Stage F: the cup's dowels, or the pilots of its screws (November 2026), away from the hinge edge.
                spacing, offset = geometry.fixing
                purpose, (diameter, depth) = _cup_fixing(geometry)
                fx = x + (offset if side_name == "left" else -offset)
                for dz in (-spacing / 2, spacing / 2):
                    b.face_hole(host, "Y+", [fx, cup[1], cup[2] + dz], purpose, diameter,
                                _blind(depth, host.size[1]), joint)
            _count_hinge(b, leaf)
            if not upright:
                continue
            side = parts[upright]
            for y, offset in geometry.plate:
                plate = [0.0, y, leaf.position[2] + z + offset]
                b.face_hole(side, inner, plate, "hinge_plate", geometry.plate_hole[0],
                            _blind(geometry.plate_hole[1], side.size[0]), joint)
        if not upright:
            b.issue("hinge_mount", tr("{part}: there is no carcass side on the hinge side; a middle upright is "
                                      "needed (plates were not drilled).", part=name), host.role)
    _bifold(b)


def _cup_fixing(geometry: HingeGeometry) -> tuple[str, tuple]:
    """(purpose, (Ø, depth)) of the holes for a hinge cup's two dowels, or for its two screws (pilots)."""
    if geometry.fixing_hole:
        return "hinge_fixing", geometry.fixing_hole
    return "hinge_screw_pilot", HINGE_SCREW_PILOT


def _flap_hinges(b: _Builder, leaf: DoorLeaf, geometry: HingeGeometry, line: float) -> None:
    """A door hinged at its top or bottom edge (a flap): the cups along that edge, the plates on the fixed board
    behind it (its underside above the door, its top face below it), the hinges spread along the door's width."""
    cabinet, parts = b.cabinet, b.parts
    width, ft, height = leaf.size
    side = leaf.hinge_side
    host = parts[leaf.stile(side)]
    name = leaf.title
    if ft < geometry.cup_depth + MIN_WALL:
        b.issue("door_thin", tr("{part} {thickness} mm; a Ø35 hinge cup needs a door of at least {minimum} mm.",
                                part=name, thickness=f"{ft:g}", minimum=f"{geometry.cup_depth + MIN_WALL:g}"),
                host.role)
    if width < 2 * HINGE_MIN_END + HINGE_CUP_GAP:
        b.issue("door_short", tr("{part} {height} mm; too short for two hinges.", part=name, height=f"{width:g}"),
                host.role)
    if leaf.framed and framed_cup_minimum(cabinet.hinge_angle, cabinet) > cabinet.frame_of(leaf) + 1e-9:
        b.issue("cup_stile", tr("{part}: the Ø35 hinge cup does not fit a {frame} mm stile; use a frame of at "
                                "least {minimum} mm.", part=name, frame=f"{cabinet.frame_of(leaf):g}",
                                minimum=f"{framed_cup_minimum(cabinet.hinge_angle, cabinet):g}"), host.role)
    wanted = cabinet.hinges_for(leaf.role)
    if wanted and wanted > max_hinges(width):
        b.issue("door_hinges", tr("{part} {height} mm takes at most {most} hinges; it gets {most}, not {count}.",
                                  part=name, height=f"{width:g}", most=max_hinges(width), count=wanted), host.role)
        wanted = max_hinges(width)
    if wanted and (width - 2 * HINGE_MIN_END) / (wanted - 1) < HINGE_CUP_GAP - 1e-9:
        b.issue("door_hinges", tr("{part} {height} mm is too short for {count} hinges.", part=name,
                                  height=f"{width:g}", count=wanted), host.role)
        wanted = None
    board_role = cabinet.hinge_upright(leaf)
    z = leaf.position[2] + (height - geometry.edge if side == "top" else geometry.edge)
    face = "Z-" if side == "top" else "Z+"
    for number, along in enumerate(hinge_positions(width, False, wanted, cabinet.hinge_end), 1):
        joint = f"{leaf.role}-hinge-{number}"
        x = leaf.position[0] + along
        cup = [x, host.position[1] + host.size[1], z]
        b.face_hole(host, "Y+", cup, "hinge_cup", geometry.cup, _blind(geometry.cup_depth, host.size[1]), joint)
        if geometry.fixing:
            spacing, offset = geometry.fixing
            purpose, (diameter, depth) = _cup_fixing(geometry)
            fz = z + (-offset if side == "top" else offset)
            for dx in (-spacing / 2, spacing / 2):
                b.face_hole(host, "Y+", [x + dx, cup[1], fz], purpose, diameter, _blind(depth, host.size[1]), joint)
        _count_hinge(b, leaf)
        if not board_role:
            continue
        board = parts[board_role]
        for y, offset in geometry.plate:
            b.face_hole(board, face, [x + offset, y, 0.0], "hinge_plate", geometry.plate_hole[0],
                        _blind(geometry.plate_hole[1], board.size[2]), joint)
    if not board_role:
        b.issue("hinge_mount", tr("{part}: there is no fixed board along the hinge edge (plates were not drilled).",
                                  part=name), host.role)


OWN_HINGE = "hinge_own|"          # a plan count of the hinges of doors with their own hinge: |arm|angle|system key


def hinge_cabinet(cabinet: Cabinet, role: str) -> Cabinet:
    """The cabinet as one door's hinge sees it: its own opening angle and hinge system (October 2026); the cabinet
    itself when the door has none or they do not go together (``door_hinge_problems`` says why)."""
    return _hinge_cabinet(cabinet, role)


@lru_cache(maxsize=1024)
def _hinge_cabinet(cabinet: Cabinet, role: str) -> Cabinet:
    own = cabinet.overrides_by_role().get(role, {}) if cabinet.overrides else {}
    if "hinge_angle" not in own and "hinge_system" not in own:
        return cabinet
    try:
        angle, system = cabinet.door_hinge(role)
        return replace(cabinet, hinge_angle=angle, hinge_system=system)
    except ValueError:
        return cabinet


def door_hinge_problems(cabinet: Cabinet) -> dict[tuple[str, str], str]:
    """A door's own hinge that cannot be: an unknown system, or an angle the system does not have."""
    found = {}
    for role, own in (cabinet.overrides_by_role().items() if cabinet.overrides else ()):
        keys = [key for key in ("hinge_angle", "hinge_system") if key in own]
        if not keys:
            continue
        try:
            angle, system = cabinet.door_hinge(role)
            replace(cabinet, hinge_angle=angle, hinge_system=system)
        except ValueError as exc:
            for key in keys:
                found[(role, key)] = str(exc)
    return found


def _count_hinge(b: _Builder, leaf: DoorLeaf) -> None:
    """One hinge drilled: by its arm, or by arm, angle and system for a door with its own hinge."""
    cabinet = b.cabinet
    own = hinge_cabinet(cabinet, leaf.role)
    arm = cabinet.hinge_arm(leaf)
    b.plan.counts["hinge"] += 1
    if own is cabinet:
        b.plan.counts[f"hinge_{arm}"] += 1
    else:
        key = own.hinge_system.key if own.hinge_system is not None else "generic"
        b.plan.counts[f"{OWN_HINGE}{arm}|{own.hinge_angle}|{key}"] += 1


def _hinge_system_issues(b: _Builder, geometry: HingeGeometry) -> None:
    """Stage F: what the chosen hinge system cannot do for these doors (reported, the doors are still drilled)."""
    cabinet = b.cabinet
    system = cabinet.hinge_system
    if system is None:
        return
    if geometry.setting is not None and geometry.setting.problem:
        b.issue("hinge_overlay", geometry.setting.problem)
    if system.door_thickness:
        low, high = system.door_thickness
        if not low - 1e-9 <= cabinet.front_thickness <= high + 1e-9:
            b.issue("hinge_door", tr("{hinge} hinges take doors of {low}–{high} mm; the doors are {thickness} mm.",
                                     hinge=system.title, low=f"{low:g}", high=f"{high:g}",
                                     thickness=f"{cabinet.front_thickness:g}"))
    if system.article(cabinet.door_overlay, cabinet.hinge_angle, cabinet.handle_type == "push") is None:
        b.issue("hinge_article", tr("{hinge}: the library has no article number for this front fit and angle; ask "
                                    "the supplier.", hinge=system.title))


def _hinge_boards(b: _Builder, upright: CabinetPart, inner: str, line: float) -> list[CabinetPart]:
    """Boards (fixed or shelves in their default places) standing against the hinge face of an upright anywhere
    between the carcass front and the plate line: the hinge arm runs from the door to the plate, so a rail standing
    on edge at the front (under a sink) is in its way as much as a board reaching the plate line."""
    plane = upright.position[0] + (upright.size[0] if inner == "X+" else 0.0)
    return _boards_on(b, upright, 0, plane, inner, 0.0, line)


def _clear_of_boards(b: _Builder, leaf: DoorLeaf, upright: CabinetPart, inner: str, line: float,
                     positions: list[float]) -> list[float]:
    """Hinge heights (from the door bottom) moved off the boards on the upright, only where one is in the way."""
    gap = HINGE_BOARD_CLEARANCE
    bottom, height = leaf.position[2], leaf.size[2]
    # Rounded outwards to the 0.1 mm the hinge heights are given in.
    blocked = [(math.floor((p.position[2] - gap) * 10) / 10, math.ceil((p.position[2] + p.size[2] + gap) * 10) / 10)
               for p in _hinge_boards(b, upright, inner, line)]
    if not blocked or height < 2 * HINGE_END + 20:      # a door too short for two hinges is reported as such
        return positions

    # Plate holes of a door hinged on the other face of a partition: ours must not meet them inside it.
    opposite = f"X{OPPOSITE[inner[1]]}"
    plates = [upright.position[2] + h.origin[2] for h in b.plan.holes
              if h.role == upright.role and h.face == opposite and h.purpose == "hinge_plate"]
    reach = HINGE_PLATE_HOLE[0] + 2

    def blocked_at(z: float) -> bool:
        return any(lo + 1e-6 < bottom + z < hi - 1e-6 for lo, hi in blocked)

    def free(z: float, others: list[float]) -> bool:
        return (HINGE_MIN_END - 1e-6 <= z <= height - HINGE_MIN_END + 1e-6 and not blocked_at(z)
                and all(abs(z - other) >= HINGE_MIN_SPACING - 1e-6 for other in others)
                and all(abs(bottom + z + offset - plate) >= reach
                        for offset in (-HINGE_PLATE_SPREAD / 2, HINGE_PLATE_SPREAD / 2) for plate in plates))

    result = list(positions)
    for index, z in enumerate(positions):
        if not blocked_at(z):
            continue
        # The hinges that stay (or have moved already) keep their spacing; the next blocked one moves itself.
        others = [other for k, other in enumerate(result) if k != index and not blocked_at(other)]
        edges = [round(edge - bottom, 1) for lo, hi in blocked for edge in (lo, hi)]
        steps = [round(edge + sign * SYSTEM_PITCH / 4 * k, 1) for edge in edges for k in range(1, 9)
                 for sign in ((-1,) if edge + bottom in (lo for lo, _ in blocked) else (1,))]
        options = sorted((v for v in edges + steps if free(v, others)), key=lambda v: (abs(v - z), v))
        if options:
            result[index] = options[0]
    return sorted(result)


def _hinge_board_issues(b: _Builder) -> None:
    """A hinge left at the height of a board on its upright: the board would have to be notched."""
    cabinet, parts = b.cabinet, b.parts
    line = system_line(cabinet)
    for leaf in cabinet.door_leaves():
        if leaf.track:
            continue
        upright = cabinet.hinge_upright(leaf)
        if leaf.bifold or leaf.flap or not upright or leaf.size[2] < 2 * HINGE_END + 20:
            continue
        inner = "X+" if leaf.hinge_side == "left" else "X-"
        door = parts[leaf.stile(leaf.hinge_side)]
        boards = _hinge_boards(b, parts[upright], inner, line)
        for hole in b.plan.holes:
            if hole.purpose != "hinge_cup" or not hole.joint.startswith(f"{leaf.role}-hinge-"):
                continue
            z = door.position[2] + hole.origin[2]
            for board in boards:
                low = board.position[2] - HINGE_BOARD_CLEARANCE
                high = board.position[2] + board.size[2] + HINGE_BOARD_CLEARANCE
                if low + 1e-6 < z < high - 1e-6:
                    b.issue("hinge_board", tr("{part}: a hinge is at the height of {board}; move the board or "
                                              "notch it for the hinge.", part=leaf.title,
                                              board=board.display_name), board.role)


@dataclass(frozen=True)
class HingeFix:
    """A change that takes every hinge off the shelves (November 2026): ``key`` is the cabinet setting, ``value`` its
    new value; ``title`` says it in words."""
    key: str                # "shelf_count" | "hinge_end"
    value: float
    title: str


def hinge_shelf_clashes(cabinet: Cabinet, elevation: float = 0.0) -> list[DrillIssue]:
    """The hinges left at the height of a shelf or a fixed board on their upright (the engine moves a hinge off a
    board where it can; these are the ones it could not move): the board would have to be notched."""
    try:
        return [issue for issue in drilling_plan(cabinet, elevation).issues if issue.code == "hinge_board"]
    except ValueError:
        return []


def hinge_clash_text(cabinet: Cabinet, clashes: list[DrillIssue]) -> str:
    """The warning of the form: which boards meet a hinge, and what to check."""
    names = {p.role: p.display_name for p in cabinet.parts()}
    boards = ", ".join(dict.fromkeys(names.get(issue.role, issue.role) for issue in clashes))
    return tr("The current settings make the hinges meet the shelves ({boards}). Check the number of shelves or the "
              "hinges' distance from the door ends.", boards=boards)


def hinge_clash_fixes(cabinet: Cabinet, elevation: float = 0.0, most: int = 3) -> list[HingeFix]:
    """Changes that take every hinge off the shelves, the nearest first: the hinges' distance from the door ends, then
    the number of shelves (fewer first). Each one is checked by drilling the cabinet with it."""
    if not hinge_shelf_clashes(cabinet, elevation):
        return []

    def clear(**changes: Any) -> bool:
        try:
            changed = replace(cabinet, **changes)
        except ValueError:
            return False
        issues = drilling_plan(changed, elevation).issues
        return not any(issue.code in ("hinge_board", "door_hinges", "door_short") for issue in issues)

    low, high = HINGE_END_RANGE
    current = cabinet.hinge_end
    ends = sorted({float(v) for v in range(int(low), int(high) + 1, 10)} - {float(current)},
                  key=lambda v: (abs(v - current), v))
    fixes = [HingeFix("hinge_end", value, tr("Hinges {value} mm from the door ends", value=f"{value:g}"))
             for value in ends if clear(hinge_end=value)][:most]
    counts = list(range(cabinet.shelf_count - 1, -1, -1)) + list(range(cabinet.shelf_count + 1,
                                                                        cabinet.shelf_count + 4))
    shelves = []
    for count in counts:
        if len(shelves) >= most:
            break
        if clear(shelf_count=count):
            shelves.append(HingeFix("shelf_count", count, tr("{count} shelves", count=count)))
    return fixes + shelves


def bifold_face(cabinet: Cabinet) -> tuple[str, str]:
    """(inner, outer) face of the second door of an L corner, which stands across the X axis."""
    return ("X+", "X-") if cabinet.corner_side == "right" else ("X-", "X+")


def _bifold(b: _Builder) -> None:
    """L corner: the second door hangs on the first one with bi-fold hinges (cups at its corner edge)."""
    cabinet = b.cabinet
    leaf = next((l for l in cabinet.door_leaves() if l.bifold), None)
    if leaf is None:
        return
    door = b.parts[leaf.role]
    first = b.parts["door_1"]
    inner, _ = bifold_face(cabinet)
    y = door.position[1] + door.size[1] - BIFOLD_EDGE
    x = door.position[0] + (door.size[0] if inner == "X+" else 0.0)
    # The plate goes on the back of door 1, near its corner edge (the edge at door 2).
    plate_x = first.position[0] + first.size[0] - BIFOLD_PLATE_LINE if cabinet.corner_side == "right" else \
        first.position[0] + BIFOLD_PLATE_LINE
    for number, z in enumerate(hinge_positions(door.size[2]), 1):
        joint = f"{leaf.role}-bifold-{number}"
        b.face_hole(door, inner, [x, y, door.position[2] + z], "bifold_cup", HINGE_CUP,
                    _blind(HINGE_CUP_DEPTH, door.size[0]), joint)
        for dz in (-HINGE_FIXING[0] / 2, HINGE_FIXING[0] / 2):     # the cup's screws, away from the corner edge
            b.face_hole(door, inner, [x, y - HINGE_FIXING[1], door.position[2] + z + dz], "hinge_screw_pilot",
                        HINGE_SCREW_PILOT[0], _blind(HINGE_SCREW_PILOT[1], door.size[0]), joint)
        for offset in (-HINGE_PLATE_SPREAD / 2, HINGE_PLATE_SPREAD / 2):
            b.face_hole(first, "Y+", [plate_x, 0.0, door.position[2] + z + offset], "bifold_plate",
                        BIFOLD_PILOT[0], _blind(BIFOLD_PILOT[1], first.size[1]), joint)
        b.plan.counts["bifold_hinge"] += 1


# --- shelves -------------------------------------------------------------------------
@dataclass(frozen=True)
class _Upright:
    role: str
    face: str            # the face towards the shelves
    row_axis: str        # pin rows run across this axis (the board's depth)
    front: float         # cabinet coordinate of the front edge along row_axis
    depth: float         # usable depth from the front edge


def _pin_groups(cabinet: Cabinet, parts: dict[str, CabinetPart]
                ) -> list[tuple[list[CabinetPart], list[_Upright], tuple[float, float] | None]]:
    """(shelves on pins, the uprights carrying their pins, their zone (low, high) or None for the bay's shelf zone)
    per bay, and per space of a split gap with intermediate shelves on pins (November 2026)."""
    # November 2026: a shelf without supports ("none") gets no holes, and its uprights none for it.
    shelves = [p for p in cabinet.parts() if p.group == "shelf" and cabinet.shelf_kind(p.role) not in
               ("fixed", NO_SUPPORT)]
    inner = [s for s in shelves if interior_tree.is_board(s.role)]
    shelves = [s for s in shelves if not interior_tree.is_board(s.role)]
    # November 2026: full 32 mm rows drill every bay of a cabinet with shelves on pins, a bay without shelves too.
    full = cabinet.shelf_pin_line == "full" and bool(shelves or inner)
    if cabinet.corner_type == "l_shape":
        side = "left" if cabinet.corner_side == "right" else "right"
        end = parts["corner_end"]
        front = end.position[0] if cabinet.corner_side == "right" else end.position[0] + end.size[0]
        span = end.size[0]
        uprights = [_Upright(side, "X+" if side == "left" else "X-", "Y", 0.0, parts[side].size[1]),
                    _Upright("corner_end", "Y+", "X", front, span if cabinet.corner_side == "right" else -span)]
        own = [s for s in shelves if not s.role.endswith("_b")]
        return [(own, uprights, None)] if own else []     # an L corner without shelves has no pin group
    usable = cabinet.interior_depth
    groups = []
    for bay in range(cabinet.bay_count):
        left, right = cabinet.bay_uprights(bay)
        own = [s for s in shelves if s.bay == bay]
        if own or (full and cabinet.corner_type == "none" and not cabinet.is_gap):
            zone = None
            if not own:                 # a bay without shelves: its shelf zone, as the bay's shelves would have
                from .expressions import evaluate
                values = cabinet.expression_values()
                zone = tuple(evaluate(text, values) for text in cabinet._shelf_bounds(bay))
                if zone[1] - zone[0] < 2 * SYSTEM_PITCH:
                    continue
            groups.append((own, [_bent_upright(parts, left, "X+", usable), _bent_upright(parts, right, "X-", usable)],
                           zone))
    boxes = cabinet.space_boxes() if inner else {}
    for space in sorted({interior_tree.board_of(s.role)[1] for s in inner}):
        if space not in boxes:
            continue
        x0, x1, z0, z1 = boxes[space]
        own = [s for s in inner if interior_tree.board_of(s.role)[1] == space]
        centre = [0.0, own[0].position[1] + own[0].size[1] / 2, (z0 + z1) / 2]
        left, right = _facing(parts, "X", x0, True, centre), _facing(parts, "X", x1, False, centre)
        if left is not None and right is not None:
            groups.append((own, [_bent_upright(parts, left.role, "X+", usable),
                                 _bent_upright(parts, right.role, "X-", usable)], (z0, z1)))
    return groups


def _bent_upright(parts: dict, role: str, face: str, usable: float) -> "_Upright":
    """An upright's pin rows, on a bent side only along its straight part (November 2026)."""
    start, depth = 0.0, usable
    for bend in getattr(parts.get(role), "bends", ()):
        if bend.a != 1:                 # bent at its top or bottom: its depth stays
            continue
        if bend.end == "front":
            start += bend.radius
        depth -= bend.radius
    return _Upright(role, face, "Y", start, depth)


def _pin_setback(cabinet: Cabinet, shelf: CabinetPart) -> float:
    """How far a shelf's front pin row moves back from the 37 mm line: as far as the shelf stands back beyond the 5 mm
    shelves on pins always had (so the pins stay 32 mm behind its front edge)."""
    if cabinet.corner_type == "l_shape":
        return 0.0
    return max(0.0, round(shelf.position[1] - cabinet.front_recess - SHELF_FRONT_SETBACK, 6))


def _support(cabinet: Cabinet, shelf: CabinetPart, t: float | None = None) -> tuple[str, str, float, float, float]:
    """(purpose, adjustment purpose, Ø, depth in the upright, hole height above the shelf underside) of what carries
    a shelf that is not fixed: shelf pins under it, or a Rafix bolt or a hidden support at half its thickness. ``t``:
    the upright's thickness (the cabinet's boards by default)."""
    kind = cabinet.shelf_kind(shelf.role)
    t, half = cabinet.panel_thickness if t is None else t, shelf.size[2] / 2
    if kind == "rafix":
        return "rafix_bolt", "rafix_bolt_adjust", RAFIX_BOLT[0], _blind(RAFIX_BOLT[1], t), half
    if kind == "hidden":
        return "hidden_support", "hidden_support_adjust", HIDDEN_SUPPORT[0], _blind(HIDDEN_SUPPORT[1], t), half
    return "shelf_pin", "shelf_pin_adjust", SHELF_PIN, _blind(SHELF_PIN_DEPTH, t), -SHELF_PIN_DROP


def rafix_depth(thickness: float) -> float:
    """The Rafix housing's bore in a shelf of this thickness: 12.7 mm in 16 mm, half a millimetre more per mm."""
    return round(min(12.7 + (thickness - 16.0) * 0.5, thickness - MIN_WALL), 1)


def _shelf_holes(b: _Builder, shelf: CabinetPart, upright: "_Upright", y: float, z: float) -> None:
    """The shelf's own part of a Rafix connector or a hidden support, at the end against `upright`, in row `y`."""
    kind = b.cabinet.shelf_kind(shelf.role)
    left = upright.face == "X+"             # the upright on the shelf's left: the shelf's left (X-) end
    x_end = shelf.position[0] if left else shelf.position[0] + shelf.size[0]
    if kind == "rafix":
        side = shelf.position[0] - SHELF_PLAY if left else shelf.position[0] + shelf.size[0] + SHELF_PLAY
        x = side + (RAFIX_CENTRE if left else -RAFIX_CENTRE)
        b.face_hole(shelf, "Z-", [x, y, shelf.position[2]], "rafix_housing", RAFIX_HOUSING,
                    rafix_depth(shelf.size[2]), joint=f"rafix:{shelf.role}:{'l' if left else 'r'}:{y:g}")
    elif kind == "hidden":
        b.face_hole(shelf, "X-" if left else "X+", [x_end, y, z], "hidden_support_shelf", HIDDEN_SUPPORT[0],
                    min(HIDDEN_SUPPORT[2], shelf.size[0] / 2 - 10))


def _shelf_pins(b: _Builder) -> None:
    cabinet, parts = b.cabinet, b.parts
    groups = _pin_groups(cabinet, parts)
    if not groups:
        return
    from .expressions import evaluate
    values = cabinet.expression_values()
    # November 2026: the thinnest board carrying shelves (a board may have a thickness of its own)
    t = min([parts[u.role].size[AXIS_INDEX[u.face[0]]] for _, uprights, _ in groups for u in uprights]
            or [cabinet.panel_thickness])
    from .hole_templates import NO_SPACING, read
    template = read(cabinet.hole_template)
    pin_rule = template.rule("shelf_pin") if template is not None else None
    if _blind(SHELF_PIN_DEPTH, t) < 8:
        b.issue("pin_shallow", tr("In a {thickness} mm side panel the shelf pin hole can only be {depth} mm deep.",
                                  thickness=f"{t:g}", depth=f"{_blind(SHELF_PIN_DEPTH, t):g}"))
    for shelves, uprights, zone in groups:
        # Each bay has its own shelf zone (bays without drawers use the whole height); a space of a split gap its own.
        if zone is None:
            low_text, high_text = cabinet._shelf_bounds(max(shelves[0].bay, 0))
            zone_low, zone_high = evaluate(low_text, values), evaluate(high_text, values)
        else:
            zone_low, zone_high = zone
        # z -> (purpose, how far the front row moves back, Ø, depth, the shelf whose own holes go with it)
        heights: dict[float, tuple[str, float, float, float, CabinetPart | None]] = {}
        pin_rows = 2
        full = cabinet.shelf_pin_line == "full"
        for shelf in shelves:
            purpose, adjust, diameter, depth, rise = _support(cabinet, shelf, float("inf"))     # by the upright
            kind = cabinet.shelf_kind(shelf.role)
            if kind in ("rafix", "hidden") and shelf.size[2] < (RAFIX_MIN_SHELF if kind == "rafix"
                                                                else HIDDEN_MIN_SHELF) - 1e-6:
                b.issue("support_thin", tr("{part}: a {thickness} mm shelf is too thin for {support}; it needs "
                                           "{minimum} mm.", part=shelf.display_name, thickness=f"{shelf.size[2]:g}",
                                           support=shelf_support_name(kind).lower(),
                                           minimum=f"{RAFIX_MIN_SHELF if kind == 'rafix' else HIDDEN_MIN_SHELF:g}"),
                        shelf.role)
            back = _pin_setback(cabinet, shelf)
            base = shelf.position[2] + rise
            heights[_round(base)] = (purpose, back, diameter, depth, shelf)
            # An adjustment hole behind the end of another shelf of the bay would be hidden and useless.
            behind = [(s.position[2] - diameter / 2, s.position[2] + s.size[2] + diameter / 2) for s in shelves]
            for k in range(1, 0 if full else cabinet.shelf_pin_steps + 1):
                for z in (base - k * SYSTEM_PITCH, base + k * SYSTEM_PITCH):
                    fits = z - diameter / 2 >= zone_low + 10 and z - rise + shelf.size[2] <= zone_high - 10
                    hidden = any(low + 1e-6 < z < high - 1e-6 for low, high in behind)
                    if fits and not hidden and _round(z) not in heights:
                        heights[_round(z)] = (adjust, back, diameter, depth, None)
        if full:
            _full_rows(cabinet, shelves, heights, zone_low, zone_high)
        for upright in uprights:
            usable = abs(upright.depth)
            rule = pin_rule
            direction = 1 if upright.depth >= 0 else -1
            stand = max(0.0, cabinet.partition_inset(upright.role) - SHELF_FRONT_SETBACK)
            board = parts[upright.role]
            index = AXIS_INDEX[upright.row_axis]
            thickness = board.size[AXIS_INDEX[upright.face[0]]]
            for z, (purpose, back, diameter, depth, shelf) in sorted(heights.items()):
                depth = _blind(depth, thickness)
                # The front row stays 32 mm behind the front edges of the shelf and of the upright (37 mm line); a
                # hole template's shelf pin rule says how many rows by the shelf's depth and how far from its ends.
                front = max(back, stand)
                rows = [SYSTEM_LINE + front, usable - SYSTEM_LINE]
                found = rule.positions(usable - front, NO_SPACING) if rule is not None else None
                if found:
                    rows = [front + row for row in found]
                    pin_rows = len(rows)
                if len(rows) == 2 and rows[1] - rows[0] < SYSTEM_PITCH:
                    rows = [(rows[0] + rows[1]) / 2]
                    b.issue("pin_rows", tr("The carcass is very shallow; shelf pins were drilled in one row, the shelf "
                                           "may tip."))
                for row in rows:
                    point = [0.0, 0.0, z]
                    point[index] = upright.front + direction * row
                    b.face_hole(board, upright.face, point, purpose, diameter, depth)
                    if shelf is not None and upright.row_axis == "Y":
                        _shelf_holes(b, shelf, upright, point[1], z)
        for shelf in shelves:            # a pin, a Rafix connector or a hidden support in each row of both uprights
            key = {"rafix": "rafix", "hidden": "hidden_support"}.get(cabinet.shelf_kind(shelf.role), "shelf_pin")
            b.plan.counts[key] += 2 * pin_rows


def _full_rows(cabinet: Cabinet, shelves: list[CabinetPart], heights: dict, low: float, high: float) -> None:
    """November 2026: a full 32 mm system: adjustment holes every 32 mm the whole height of the shelf zone, from the
    first hole above the bottom to the last below the top. The shelves keep their own holes; a row hole nearer to one
    than a pitch (32 mm), or hidden behind a shelf's end, is left out."""
    if shelves:
        purpose, adjust, diameter, depth, _ = _support(cabinet, shelves[0], float("inf"))
    else:
        purpose, adjust, diameter, depth = "shelf_pin", "shelf_pin_adjust", SHELF_PIN, SHELF_PIN_DEPTH
    back = min((_pin_setback(cabinet, s) for s in shelves), default=0.0)
    own = list(heights)
    behind = [(s.position[2] - diameter / 2, s.position[2] + s.size[2] + diameter / 2) for s in shelves]
    z, last = low + cabinet.pin_line_bottom, high - cabinet.pin_line_top
    while z <= last + 1e-6:
        near = any(abs(z - other) < SYSTEM_PITCH - 1e-6 for other in own)
        hidden = any(lo + 1e-6 < z < hi - 1e-6 for lo, hi in behind)
        if not near and not hidden and _round(z) not in heights:
            heights[_round(z)] = (adjust, back, diameter, depth, None)
        z += SYSTEM_PITCH


# --- drawers ---------------------------------------------------------------------------
def _slide_pattern(length: float) -> list[float]:
    rear = SYSTEM_LINE + SYSTEM_PITCH * math.floor((length - SYSTEM_LINE - 21) / SYSTEM_PITCH)
    middle = SYSTEM_LINE + SYSTEM_PITCH * round((rear - SYSTEM_LINE) / 2 / SYSTEM_PITCH)
    return sorted({SYSTEM_LINE, middle, rear})


def _shifted_slide_pattern(pattern: list[float]) -> list[float]:
    """Carcass screws of a slide on the right face of a partition: one pitch away from the left face's screws."""
    if len(pattern) == 1:
        return [pattern[0] + SYSTEM_PITCH]
    return [y - SYSTEM_PITCH if i == len(pattern) - 1 else y + SYSTEM_PITCH for i, y in enumerate(pattern)]


def _runner_patterns(cabinet: Cabinet, slide: float) -> tuple[list[float], list[float], list[float], bool]:
    """(carcass, partition right-face, drawer side) screw positions from the front, and whether they are drilled.

    Freeniture's generic slide, or a side-mounted runner with the catalogue's positions (else Freeniture's pattern behind
    its setback); a concealed runner's carcass screws only when the catalogue gives their height too."""
    runner = cabinet.runner_system
    if runner is None:
        pattern = _slide_pattern(slide)
        return pattern, _shifted_slide_pattern(pattern), pattern, True
    given = list(runner.holes_for(slide))
    if runner.mount == "under":
        drilled = bool(given and runner.hole_height)
        return given, given, [], drilled
    pattern = given or [y + runner.setback for y in _slide_pattern(slide)]
    drawer = list(runner.holes_for(slide, "drawer_holes")) or [y - runner.setback for y in pattern]
    return pattern, (pattern if given else _shifted_slide_pattern(pattern)), drawer, True


def _drawers(b: _Builder) -> None:
    cabinet, parts = b.cabinet, b.parts
    runner = cabinet.runner_system
    slide_pilot = runner.pilot if runner is not None else SLIDE_PILOT
    adjust = runner.box_length if runner is not None and runner.box_length else 0.0
    for _, drawer in cabinet.drawer_boxes():
        if cabinet.metal_box:           # November 2026: the maker's metal sides with the runners in them
            _metal_box(b, drawer)
            continue
        side_l, side_r = parts[f"{drawer}_side_l"], parts[f"{drawer}_side_r"]
        # Each drawer on its own slides: the drawer block's, or a shorter one behind the doors (a drawer between the
        # shelves); the slides start at the front of its box.
        slide = round(side_l.size[1] - adjust, 3)
        pattern, shifted, drawer_pattern, drilled = _runner_patterns(cabinet, int(slide) if slide.is_integer() else slide)
        box_front = side_l.position[1]
        bottom = parts[f"{drawer}_bottom"]
        front, back, face = parts[f"{drawer}_front"], parts[f"{drawer}_back"], parts[f"{drawer}_face"]
        left, right = cabinet.drawer_uprights(drawer, max(side_l.bay, 0))
        joined = cabinet.drawer_bottom_of(drawer)
        if joined in ("groove", "rabbet"):      # the bottom lies in the walls: the box is as high as they are
            box_height, underside = side_l.size[2], side_l.position[2]
            axis_z = underside + min(SLIDE_AXIS, box_height / 2)
            _bottom_grooves(b, joined, bottom, (side_l, side_r, front, back))
        else:
            box_height = side_l.size[2] + bottom.size[2]
            underside = min(bottom.position[2], side_l.position[2])
            axis_z = bottom.position[2] + min(SLIDE_AXIS, box_height / 2)
        if runner is not None and runner.hole_height:
            axis_z = underside + runner.hole_height
        for n, y in enumerate(pattern):
            # Slides start at the drawer box front (behind inset fronts).
            y += box_front
            for carcass, inner, box_side, outer in ((parts[left], "X+", side_l, "X-"),
                                                    (parts[right], "X-", side_r, "X+")):
                b.plan.counts["slide_screw"] += 2 if runner is None or runner.mount == "side" else 1
                if not drilled:
                    continue
                carcass_y = y
                if carcass.role.startswith(("partition_", "upright_")) and inner == "X+":
                    carcass_y = shifted[n] + box_front
                b.face_hole(carcass, inner, [0.0, carcass_y, axis_z], "slide_carcass", slide_pilot[0],
                            _blind(slide_pilot[1], carcass.size[0]))
                if n < len(drawer_pattern):
                    b.face_hole(box_side, outer, [0.0, drawer_pattern[n] + box_front, axis_z],
                                "slide_drawer", slide_pilot[0], _blind(slide_pilot[1], box_side.size[0]))
        if runner is not None and runner.rear_hole and runner.rear_hole_in == "back":
            # A concealed runner hooking into the drawer back (Hettich, Grass): beside each side's inner face, up
            # from the drawer bottom's underside.
            diameter, inward, up, depth = runner.rear_hole
            end = back.position[1] + back.size[1]
            for k, x in enumerate((side_l.position[0] + side_l.size[0] + inward, side_r.position[0] - inward)):
                b.face_hole(back, "Y+", [x, end, bottom.position[2] + up], "slide_rear", diameter,
                            _blind(depth, back.size[1]), f"{drawer}-rear-{k}")
        elif runner is not None and runner.rear_hole:
            # Stage F: a concealed runner hooks into a hole in the rear end of each drawer side.
            diameter, inward, up, depth = runner.rear_hole
            for box_side, outer_x in ((side_l, side_l.position[0]), (side_r, side_r.position[0] + side_r.size[0])):
                x = outer_x + inward if box_side is side_l else outer_x - inward
                end = box_side.position[1] + box_side.size[1]
                b.face_hole(box_side, "Y+", [x, end, box_side.position[2] + up], "slide_rear", diameter,
                            _blind(depth, box_side.size[1]), f"{drawer}-rear")
        wall = side_l.size[2]
        heights = [wall / 2] if wall < 80 else [wall * 0.25, wall * 0.75]
        for box_side, outer, end in ((side_l, "X-", "-"), (side_r, "X+", "+")):
            for panel in (front, back):
                for k, dz in enumerate(heights):
                    joint = f"{drawer}-{panel.role}-{end}-{k}"
                    point = [box_side.position[0], panel.position[1] + panel.size[1] / 2, box_side.position[2] + dz]
                    b.face_hole(box_side, outer, point, "box_screw", BOX_SCREW[0], box_side.size[0], joint,
                                through=True, counter=BOX_SCREW[1])
                    edge = list(point)
                    edge[0] = panel.position[0] if end == "-" else panel.position[0] + panel.size[0]
                    b.face_hole(panel, f"X{end}", edge, "box_pilot", BOX_PILOT[0],
                                min(BOX_PILOT[1], panel.size[0] / 2), joint)
                    b.plan.counts["box_screw"] += 1
        inner_width = front.size[0]
        handle_points = front_handle_layout(cabinet, face)[0]
        for k, (fx, fz) in enumerate((fx, fz) for fx in (0.2, 0.8) for fz in (0.3, 0.7)):
            joint = f"{drawer}-face-{k}"
            x, z = _clear_of_handle(front, front.position[0] + inner_width * fx, front.position[2] + wall * fz,
                                    handle_points)
            point = [x, front.position[1] + front.size[1], z]
            b.face_hole(front, "Y+", point, "face_screw", BOX_SCREW[0], front.size[1], joint,
                        through=True, counter=BOX_SCREW[1])
            pilot = list(point)
            pilot[1] = face.position[1] + face.size[1]
            b.face_hole(face, "Y+", pilot, "face_pilot", FACE_PILOT[0], _blind(FACE_PILOT[1], face.size[1]), joint)
            b.plan.counts["face_screw"] += 1


def metal_box_holes(cabinet: Cabinet, slide: float) -> list[float]:
    """November 2026: the carcass screws of a metal drawer box's runner from the front, by its load (the heavy
    package's extra screws from the length it starts at)."""
    runner = cabinet.runner_system
    positions = list(runner.holes_for(slide))
    package = runner.box.package(cabinet.box_load, slide)
    if package is not None and package[0] > min(runner.box.loads()):
        positions += [y for y in runner.box.holes_for_heavy(slide) if y not in positions]
    return sorted(positions)


def _metal_box(b: _Builder, drawer: str) -> None:
    """November 2026: a drawer in a metal drawer box (``suppliers.BoxSystem``): the runner screws in the carcass
    ``carcass_row`` over the runners' underside, the front's connection holes and the gallery rail holes in its back
    face, the back holders' screws in the back's rear face. The metal sides are bought: no holes."""
    cabinet, parts = b.cabinet, b.parts
    runner = cabinet.runner_system
    box = runner.box
    side_l, side_r = parts[f"{drawer}_side_l"], parts[f"{drawer}_side_r"]
    face, back, bottom = parts[f"{drawer}_face"], parts[f"{drawer}_back"], parts[f"{drawer}_bottom"]
    height = cabinet.box_height_of(drawer)
    slide = round(side_l.size[1], 3)
    slide = int(slide) if float(slide).is_integer() else slide
    rail, box_front = side_l.position[2], side_l.position[1]
    left, right = cabinet.drawer_uprights(drawer, max(side_l.bay, 0))
    positions = metal_box_holes(cabinet, slide)
    if not runner.holes_for(slide):
        b.issue("box_holes", tr("{system}: the catalogue gives no screw positions for {length} mm runners; set them "
                                "with the maker's template.", system=runner.title, length=f"{slide:g}"))
    for y in positions:
        for carcass, inner in ((parts[left], "X+"), (parts[right], "X-")):
            b.plan.counts["slide_screw"] += 1
            b.face_hole(carcass, inner, [0.0, box_front + y, rail + box.carcass_row], "slide_carcass",
                        runner.pilot[0], _blind(runner.pilot[1], carcass.size[0]))
    # The front: the connection pieces and the gallery rails, symmetric about the bay's middle.
    inside = side_r.position[0] + side_r.size[0] - side_l.position[0]
    middle = side_l.position[0] + inside / 2
    back_face = face.position[1] + face.size[1]
    low, high = face.position[2], face.position[2] + face.size[2]
    rows = [("box_front", box.front_spacing, box.front_hole, z) for z in box.front_holes]
    rows += [("box_gallery", box.gallery_spacing, box.gallery_hole, z) for z in (height.gallery if height else ())]
    for purpose, spacing, (diameter, depth), up in rows:
        z = rail + up
        if not low + diameter / 2 - 1e-6 <= z <= high - diameter / 2 + 1e-6:
            b.issue("box_front", tr("{part}: the front is too low for the {system} connection {height} mm over the "
                                    "runners: make it higher or set its holes by hand.", part=face.display_name,
                                    system=runner.title, height=f"{up:g}"), face.role)
            continue
        for k, x in enumerate((middle - (inside - spacing) / 2, middle + (inside - spacing) / 2)):
            b.face_hole(face, "Y+", [x, back_face, z], purpose, diameter, _blind(depth, face.size[1]),
                        f"{drawer}-{purpose}-{up:g}-{k}")
    # The back holders: screwed into the back's rear face near its ends.
    rear = back.position[1] + back.size[1]
    top = bottom.position[2] + bottom.size[2]
    for up in box.back_holes:
        if up > back.size[2] - box.back_hole[0]:
            continue
        for k, x in enumerate((back.position[0] + box.back_hole_in, back.position[0] + back.size[0] - box.back_hole_in)):
            b.face_hole(back, "Y+", [x, rear, top + up], "box_back", box.back_hole[0],
                        _blind(box.back_hole[1], back.size[1]), f"{drawer}-box_back-{up:g}-{k}")
            b.plan.counts["box_back_screw"] += 1


def _bottom_grooves(b: _Builder, joined: str, bottom: CabinetPart, walls: tuple) -> None:
    """The groove (or the rabbet at the lower edge) in the inner face of each drawer wall that holds the bottom."""
    depth = b.cabinet.bottom_joint_depth(joined)
    z0 = bottom.position[2]
    z1 = z0 + bottom.size[2] + (BACK_GROOVE_WIDTH_PLAY if joined == "groove" else 0.0)
    side_l, side_r, front, back = walls
    for part, face in ((side_l, "X+"), (side_r, "X-"), (front, "Y+"), (back, "Y-")):
        index = AXIS_INDEX[face[0]]
        low = [0.0, 0.0, z0 - part.position[2]]
        high = [part.size[0], part.size[1], z1 - part.position[2]]
        if face[1] == "+":
            low[index] = part.size[index] - depth
        else:
            high[index] = depth
        b.plan.grooves.append(Groove(part.role, face, tuple(_round_mm(v) for v in low),
                                     tuple(_round_mm(v) for v in high), "drawer_bottom"))
        b.plan.counts["groove"] += 1


def _clear_of_handle(front: CabinetPart, x: float, z: float,
                     handle_points: list[tuple[float, float]]) -> tuple[float, float]:
    """A front screw position that keeps its countersink clear of the handle screw holes (moved only when needed)."""
    limit = (BOX_SCREW[1][0] + HANDLE_CLEARANCE) / 2 + 2.5

    def clear(px: float, pz: float) -> bool:
        return all(math.dist((px, pz), point) >= limit for point in handle_points)

    if clear(x, z):
        return x, z
    edge = BOX_SCREW[1][0] / 2 + 2
    x0, x1 = front.position[0] + edge, front.position[0] + front.size[0] - edge
    z0, z1 = front.position[2] + edge, front.position[2] + front.size[2] - edge
    hx, hz = min(handle_points, key=lambda point: math.dist((x, z), point))
    below, left = (z <= hz), (x <= hx)
    candidates = [(x, hz - limit if below else hz + limit), (x, hz + limit if below else hz - limit),
                  (hx - limit if left else hx + limit, z), (hx + limit if left else hx - limit, z)]
    for px, pz in candidates:
        if x0 <= px <= x1 and z0 <= pz <= z1 and clear(px, pz):
            return round(px, 1), round(pz, 1)
    return x, z         # no room: the collision check reports it


# --- handles, latches, legs ------------------------------------------------------------
def handle_place(cabinet: Cabinet, role: str) -> tuple[str, float, float]:
    """(alignment, edge, end) of a front's handle, its own or the cabinet's: auto (the rule) | top | centre | bottom;
    how far its holes stay from the opening edge of a door (HANDLE_EDGE) and the nearest hole from the top or bottom
    edge (HANDLE_END)."""
    own = cabinet.overrides_by_role().get(role, {})
    return (own.get("handle_align", cabinet.handle_align(role)), float(own.get("handle_edge", HANDLE_EDGE)),
            float(own.get("handle_end", HANDLE_END)))


def _handle_centre(elevation: float, bottom: float, height: float, half: float, end: float = HANDLE_END,
                   align: str = "auto") -> float:
    """Height of a door handle's centre above the door's bottom edge: by the rule (auto), or at the top, in the centre
    or at the bottom of the door, its nearest hole ``end`` from that edge."""
    if align == "centre":
        return height / 2
    bottom_z = elevation + bottom
    if align == "top":
        centre = height - end - half
    elif align == "bottom":
        centre = end + half
    elif height >= 1200:
        centre = 1000 - bottom_z
    elif bottom_z >= 1000:
        centre = end + half
    else:
        centre = height - end - half
    return min(max(centre, end + half), height - end - half)


def face_handle_rule(height: float, align: str = "auto", end: float = HANDLE_END) -> float:
    """Height of a drawer front's handle line above its bottom edge: by the rule (the middle of a low front, ``end``
    under the top of a high one), or at the top, in the centre or at the bottom (never past the middle)."""
    if align == "top" or (align == "auto" and height >= 250):
        return max(height - end, height / 2)
    if align == "bottom":
        return min(end, height / 2)
    return height / 2


def door_handle_x(leaf: DoorLeaf, edge: float = HANDLE_EDGE) -> float:
    """Cabinet x of a door's handle screws: ``edge`` in from the opening edge."""
    width = leaf.size[0]
    return leaf.position[0] + (width - edge if leaf.hinge_side == "left" else edge)


@dataclass(frozen=True)
class HandleSetup:
    """What places one handle: its kind and bar (hole spacing), its own move, its alignment and its distances from
    the opening edge and from the top or bottom edge (see ``handle_place``)."""
    kind: str
    spacing: float
    offset: float
    align: str
    edge: float
    end: float


def handle_setup(cabinet: Cabinet, role: str, **changes: Any) -> HandleSetup:
    """The handle of a door or drawer front as it is, or with some of its settings changed (the editor's ranges)."""
    kind, spacing, offset = cabinet.handle_choice(role)
    align, edge, end = handle_place(cabinet, role)
    return replace(HandleSetup(kind, spacing, offset, align, edge, end), **changes)


def _door_boards(cabinet: Cabinet, leaf: DoorLeaf) -> list[CabinetPart]:
    """The boards behind a door whose front edge is at the carcass front, over the door's height (any x)."""
    if cabinet.corner_type == "l_shape" or leaf.bifold:
        return []
    front = cabinet.front_recess
    bottom, top = leaf.position[2], leaf.position[2] + leaf.size[2]
    return [part for part in cabinet.parts()
            if part.group in ("carcass", "shelf") and part.position[1] < front + HANDLE_HEAD_PROUD - 1e-6
            and part.position[2] < top - 1e-6 and part.position[2] + part.size[2] > bottom + 1e-6]


def _boards_at(boards: list[CabinetPart], x: float) -> list[CabinetPart]:
    radius = HANDLE_HEAD / 2
    return [part for part in boards if part.position[0] - radius < x < part.position[0] + part.size[0] + radius]


def handle_boards(cabinet: Cabinet, leaf: DoorLeaf) -> list[CabinetPart]:
    """The boards right behind a door at its handle: their front edge is at the carcass front (an upright rail under a
    sink, a fixed shelf or middle panel, the top), where the heads of the handle screws would sit. Loose shelves stand
    SHELF_FRONT_SETBACK back and let the heads pass."""
    return _boards_at(_door_boards(cabinet, leaf), door_handle_x(leaf, handle_place(cabinet, leaf.role)[1]))


def _handle_blocked(boards: list[CabinetPart], zs: list[float]) -> CabinetPart | None:
    """The first board a handle screw head at one of the heights (cabinet z) would sit against."""
    margin = HANDLE_HEAD / 2 + HANDLE_HEAD_ROOM
    return next((board for board in boards for z in zs
                 if board.position[2] - margin + 1e-6 < z < board.position[2] + board.size[2] + margin - 1e-6), None)


def _door_centre(leaf: DoorLeaf, elevation: float, setup: HandleSetup, boards: list[CabinetPart]) -> float:
    """The handle centre above the door's bottom edge by its alignment, moved (only when needed, as little as
    possible) so that no screw head sits against one of the boards behind it."""
    half = setup.spacing / 2
    bottom, height = leaf.position[2], leaf.size[2]
    rule = _handle_centre(elevation, bottom, height, half, setup.end, setup.align)
    offsets = (-half, half) if half else (0.0,)
    if not boards or _handle_blocked(boards, [bottom + rule + s for s in offsets]) is None:
        return rule
    low, high = setup.end + half, height - setup.end - half
    margin = HANDLE_HEAD / 2 + HANDLE_HEAD_ROOM
    options = [round(edge - bottom - s, 1) for board in boards
               for edge in (board.position[2] - margin, board.position[2] + board.size[2] + margin) for s in offsets]
    options = sorted((c for c in options if low - 1e-6 <= c <= high + 1e-6
                      and _handle_blocked(boards, [bottom + c + s for s in offsets]) is None),
                     key=lambda c: (abs(c - rule), c))
    return options[0] if options else rule


def door_handle_rule(cabinet: Cabinet, leaf: DoorLeaf, elevation: float = 0.0, half: float | None = None) -> float:
    """The rule's handle centre above the door's bottom edge, moved (only when needed, as little as possible) so that
    no screw head sits against a board behind the door: under a sink the rail stands on edge right behind the top of
    the door, so the handle of a base door goes below it."""
    setup = handle_setup(cabinet, leaf.role)
    if half is not None:
        setup = replace(setup, spacing=2 * half)
    return _door_centre(leaf, elevation, setup, _boards_at(_door_boards(cabinet, leaf),
                                                           door_handle_x(leaf, setup.edge)))


def _door_place(leaf: DoorLeaf, elevation: float, setup: HandleSetup, boards: list[CabinetPart]) -> tuple[float, str]:
    """(centre, problem): the aligned centre moved by the handle's own offset; an offset that would take the handle
    off the door is not applied (problem)."""
    half = setup.spacing / 2
    rule = _door_centre(leaf, elevation, setup, boards)
    if not setup.offset or setup.kind == "none":
        return rule, ""
    low, high = setup.end + half, leaf.size[2] - setup.end - half
    if low - 1e-6 <= rule + setup.offset <= high + 1e-6:
        return rule + setup.offset, ""
    return rule, tr("{part}: the handle would come off the door; from where the rule puts it, it can move from {low} "
                    "to {high} mm.", part=leaf.title, low=f"{low - rule:+g}", high=f"{high - rule:+g}")


def door_handle(cabinet: Cabinet, leaf: DoorLeaf, elevation: float = 0.0) -> tuple[str, float, float, str]:
    """(kind, hole spacing, centre above the door's bottom edge, problem) of a door's handle.

    The centre is the rule's (top of a base door, bottom of a wall door, 1 m from the floor on a tall one, clear of the
    boards behind the door: ``door_handle_rule``) moved by the door's own exception; an offset that would take the
    handle off the door is not applied ("problem")."""
    setup = handle_setup(cabinet, leaf.role)
    boards = _boards_at(_door_boards(cabinet, leaf), door_handle_x(leaf, setup.edge))
    centre, problem = _door_place(leaf, elevation, setup, boards)
    return setup.kind, setup.spacing, centre, problem


def handle_misfits(cabinet: Cabinet, before: Cabinet | None = None) -> list[str]:
    """November 2026: why a bar handle of the cabinet is longer than its door or drawer front allows (it would be left
    out), leaving out what ``before`` (the cabinet as it was) had already: a change brings no new one."""
    def found(item: Cabinet) -> list[str]:
        return [issue.message for issue in drilling_plan(item).issues if issue.code == "handle_fit"]
    known = set(found(before)) if before is not None else set()
    return [message for message in found(cabinet) if message not in known]


def handle_choice_misfits(cabinet: Cabinet, before: Cabinet | None = None) -> list[str]:
    """November 2026: the new misfits (``handle_misfits``) that the handle choice made: those the cabinet would not
    have with the handles it had before (a new one: the usual handles). A handle spacing longer than a door is refused;
    a door made narrower or split into a pair (the door map) keeps doing as before: its handle is left out, the
    drilling plan says why, and the change goes through."""
    new = handle_misfits(cabinet, before)
    if not new:
        return []
    reference = before if before is not None else Cabinet()
    names = [f.name for f in fields(Cabinet) if "handle" in f.name]
    try:
        own = tuple(o for o in cabinet.overrides if "handle" not in o.key)
        kept = tuple(o for o in reference.overrides if "handle" in o.key)
        with_old = replace(cabinet, **{name: getattr(reference, name) for name in names}, overrides=own + kept)
    except ValueError:
        return new                          # the old handles do not even go on it: the choice is the change
    geometry = set(issue.message for issue in drilling_plan(with_old).issues if issue.code == "handle_fit")
    old = {_handle_role(message) for message in geometry}
    return [message for message in new if _handle_role(message) not in old]


def _handle_role(message: str) -> str:
    """The part a handle_fit message is about (its text before the first ':'): the same door with another spacing."""
    return message.split(":", 1)[0]


def door_handle_layout(cabinet: Cabinet, leaf: DoorLeaf, elevation: float = 0.0, setup: HandleSetup | None = None,
                       boards: list[CabinetPart] | None = None) -> tuple[str, list[tuple[float, float]], str, str]:
    """(host role, hole points (x, z), issue code, message) of a door's handle (not an L corner's): a flap's across
    its free edge, a door's along its opening edge. Code "" when it is drilled cleanly; handle_fit and handle_stile
    leave it undrilled, handle_board drills it with the warning, handle_offset is a move that is not applied."""
    setup = setup or handle_setup(cabinet, leaf.role)
    if setup.kind == "none":
        return leaf.role, [], "", ""
    if boards is None:
        boards = _door_boards(cabinet, leaf)
    half = setup.spacing / 2
    width, _, height = leaf.size
    if leaf.flap:
        free = "bottom" if leaf.hinge_side == "top" else "top"
        host, length = leaf.stile(free), width
    else:
        host, length = leaf.stile("right" if leaf.hinge_side == "left" else "left"), height
    if setup.spacing and length < setup.spacing + 2 * setup.end:
        return host, [], "handle_fit", tr("{part}: a {spacing} mm handle does not fit the door; choose a knob.",
                                          part=leaf.title, spacing=f"{setup.spacing:g}")
    if leaf.framed and setup.edge + HANDLE_HOLE / 2 + MIN_WALL > cabinet.frame_of(leaf):
        return host, [], "handle_stile", tr("{part}: the handle holes do not fit a {frame} mm stile.",
                                            part=leaf.title, frame=f"{cabinet.frame_of(leaf):g}")
    if leaf.flap:
        x = leaf.position[0] + width / 2
        z = leaf.position[2] + (setup.edge if free == "bottom" else height - setup.edge)
        return host, ([(x - half, z), (x + half, z)] if setup.spacing else [(x, z)]), "", ""
    x = door_handle_x(leaf, setup.edge)
    boards = _boards_at(boards, x)
    centre, problem = _door_place(leaf, elevation, setup, boards)
    centre += leaf.position[2]
    points = [(x, centre - half), (x, centre + half)] if setup.spacing else [(x, centre)]
    board = _handle_blocked(boards, [z for _, z in points])
    if board is not None:
        return host, points, "handle_board", tr("{part}: the handle screw heads would sit against {board} behind the "
                                                "door; move the handle.", part=leaf.title, board=board.display_name)
    return host, points, ("handle_offset" if problem else ""), problem


def face_handle(cabinet: Cabinet, face: CabinetPart, setup: HandleSetup | None = None) -> tuple[str, float, float, str]:
    """(kind, hole spacing, centre above the bottom edge, problem) of the handle across a drawer front."""
    setup = setup or handle_setup(cabinet, face.role)
    kind, spacing, offset = setup.kind, setup.spacing, setup.offset
    height = face.size[2]
    rule = face_handle_rule(height, setup.align, setup.end)
    if not offset or kind == "none":
        return kind, spacing, rule, ""
    low, high = FACE_HANDLE_EDGE, height - FACE_HANDLE_EDGE
    if low - 1e-6 <= rule + offset <= high + 1e-6:
        return kind, spacing, rule + offset, ""
    return kind, spacing, rule, tr("{part}: the handle would come off the front; from where the rule puts it, it can "
                                   "move from {low} to {high} mm.", part=face.display_name, low=f"{low - rule:+g}",
                                   high=f"{high - rule:+g}")


def handle_issue(cabinet: Cabinet, role: str, elevation: float = 0.0, **changes: Any) -> str:
    """Why the handle of this door or drawer front could not be fitted cleanly with these settings changed
    (spacing, edge, end, …); "" when it can. The editor offers only ranges in which every value is ""."""
    if cabinet.handle_type not in ("bar", "knob"):
        return ""
    setup = handle_setup(cabinet, role, **changes)
    leaf = cabinet.leaf(role)
    if leaf is not None:
        if cabinet.corner_type == "l_shape":            # the bi-fold door's handle (_bifold_handle)
            if setup.kind == "none" or not leaf.bifold:
                return ""
            if setup.spacing and leaf.size[2] < setup.spacing + 2 * HANDLE_END:
                return tr("{part}: a {spacing} mm handle does not fit the door; choose a knob.", part=leaf.title,
                          spacing=f"{setup.spacing:g}")
            return _door_place(leaf, elevation, setup, [])[1]
        return door_handle_layout(cabinet, leaf, elevation, setup)[3]
    face = next((p for p in cabinet.parts() if p.role == role), None)
    if face is None:
        return ""
    points, code, message = front_handle_layout(cabinet, face, setup)
    return message


def handle_problems(cabinet: Cabinet, elevation: float = 0.0) -> dict[tuple[str, str], str]:
    """(role, key) -> why a handle exception cannot be applied: no handle holes in this cabinet, a bar on a cabinet
    with knobs, a handle moved off its front, the door of an L corner without the handle."""
    table = cabinet.overrides_by_role()
    wanted = [(role, key) for role, keys in table.items() for key in _HANDLE_KEYS if key in keys]
    if not wanted:
        return {}
    problems: dict[tuple[str, str], str] = {}
    if cabinet.handle_type not in ("bar", "knob"):
        reason = tr("The fronts of this cabinet have no handle holes ({handle}); a handle exception needs bar handles "
                    "or knobs.", handle=handle_name(cabinet.handle_type))
        return {slot: reason for slot in wanted}
    leaves = {leaf.role: leaf for leaf in cabinet.door_leaves()}
    faces = {p.role: p for p in cabinet.parts() if p.role.endswith("_face") or p.role == APPLIANCE_FRONT}
    for role, key in wanted:
        own = table[role]
        leaf = leaves.get(role)
        if key == "handle" and own[key] == "bar" and not cabinet.handle_spacing and not own.get("handle_spacing"):
            problems[(role, key)] = tr("A bar handle needs the hole spacing of the cabinet's bar handles; this cabinet "
                                       "has knobs.")
        elif key == "handle_spacing" and own[key] % 32:
            problems[(role, key)] = tr("The handle hole spacing is a multiple of 32 mm (96, 128, 160 …).")
        elif key == "handle_spacing" and cabinet.handle_choice(role)[0] != "bar":
            problems[(role, key)] = tr("Only a bar handle has a hole spacing; this front has a knob or no handle.")
        elif key == "handle_edge" and leaf is None:
            problems[(role, key)] = tr("A drawer handle stays in the middle of its front.")
        elif key == "handle_edge" and own[key] > leaf.size[0 if not leaf.flap else 2] / 2 + 1e-6:
            problems[(role, key)] = tr("{part}: the handle can stand at most {most} mm from the opening edge (the "
                                       "middle of the door).", part=leaf.title,
                                       most=f"{leaf.size[0 if not leaf.flap else 2] / 2:g}")
        elif key in ("handle_align", "handle_offset") and leaf is not None and leaf.flap:
            problems[(role, key)] = tr("A flap's handle runs along its free edge, in the middle; it is not moved up "
                                       "or down.")
        elif cabinet.corner_type == "l_shape" and role in leaves and not leaves[role].bifold:
            problems[(role, key)] = tr("The handle of an L-shaped corner is on door 2.")
        elif key == "handle_offset" and own.get("handle") == "none":
            problems[(role, key)] = tr("There is no handle on this front to move.")
        elif key in ("handle_offset", "handle_end") and role in leaves:
            problem = door_handle(cabinet, leaves[role], elevation)[3]
            if problem:
                problems[(role, key)] = problem
        elif key in ("handle_offset", "handle_end") and role in faces:
            problem = face_handle(cabinet, faces[role])[3]
            if problem:
                problems[(role, key)] = problem
    return problems


def _handles(b: _Builder) -> None:
    """Bar handles and knobs are screwed through the front; profiles and push latches need no front holes."""
    cabinet, parts = b.cabinet, b.parts
    if cabinet.handle_type not in ("bar", "knob"):
        return
    for leaf in cabinet.door_leaves():
        if cabinet.corner_type == "l_shape":
            if leaf.bifold:
                _bifold_handle(b, leaf)
            continue
        host, points, code, message = door_handle_layout(cabinet, leaf, b.elevation)
        if code in ("handle_fit", "handle_stile", "handle_board"):
            b.issue(code, message, host)
        if points:
            _handle_holes(b, parts[host], points)
    # Drawer fronts, and the decor panel of a fully integrated appliance, take the handle across their top.
    for face in (p for p in cabinet.parts() if p.role.endswith("_face") or p.role == APPLIANCE_FRONT):
        points, code, message = front_handle_layout(cabinet, face)
        if code == "handle_fit":
            b.issue(code, message, face.role)
            continue
        if not points:
            continue                    # its handle is left off by an exception
        _handle_holes(b, face, points)
        box_front = _box_front(parts, face)
        if box_front is not None:
            _handle_clearance(b, face, box_front, points)


def _box_front(parts: dict, face: CabinetPart) -> CabinetPart | None:
    return parts.get(face.role.removesuffix("_face") + "_front") if face.role.endswith("_face") else None


def front_handle_layout(cabinet: Cabinet, face: CabinetPart, setup: HandleSetup | None = None
                        ) -> tuple[list[tuple[float, float]], str, str]:
    """(hole points (x, z), issue code, message) of the handle across a drawer front: no points without a handle,
    handle_fit when the bar is longer than the front, handle_box when a screw meets the drawer box, handle_offset
    for a move that is not applied."""
    if cabinet.handle_type not in ("bar", "knob"):
        return [], "", ""
    setup = setup or handle_setup(cabinet, face.role)
    kind, spacing, centre_z, problem = face_handle(cabinet, face, setup)
    if kind == "none":
        return [], "", ""
    half = spacing / 2
    width, _, height = face.size
    if spacing and width < spacing + 2 * HANDLE_END:
        return [], "handle_fit", tr("{part}: a {spacing} mm handle does not fit the drawer front.",
                                    part=face.display_name, spacing=f"{spacing:g}")
    x, z = face.position[0] + width / 2, face.position[2] + centre_z
    points = [(x - half, z), (x + half, z)] if spacing else [(x, z)]
    box_front = next((p for p in cabinet.parts() if p.role == face.role.removesuffix("_face") + "_front"), None) \
        if face.role.endswith("_face") else None
    if box_front is not None and any(_meets_box(box_front, point) for point in points):
        return points, "handle_box", tr("{part}: the handle screw meets the drawer box; choose another handle or "
                                        "handle spacing.", part=face.display_name)
    return points, ("handle_offset" if problem else ""), problem


def _through_box(box_front: CabinetPart, point: tuple[float, float]) -> bool:
    radius = HANDLE_CLEARANCE / 2
    x0, z0 = box_front.position[0], box_front.position[2]
    x1, z1 = x0 + box_front.size[0], z0 + box_front.size[2]
    x, z = point
    return x0 + radius <= x <= x1 - radius and z0 + radius <= z <= z1 - radius


def _meets_box(box_front: CabinetPart, point: tuple[float, float]) -> bool:
    """A handle screw that neither passes through the drawer box front nor stands above it meets the box."""
    radius = HANDLE_CLEARANCE / 2
    x0, x1 = box_front.position[0], box_front.position[0] + box_front.size[0]
    x, z = point
    above = x0 + radius <= x <= x1 - radius and z - radius >= box_front.position[2] + box_front.size[2]
    return not _through_box(box_front, point) and not above


def _handle_clearance(b: _Builder, face: CabinetPart, box_front: CabinetPart,
                      points: list[tuple[float, float]]) -> None:
    """The handle screws of a drawer go through the drawer box front too: clearance holes at the same X/Z.

    Above the box walls the screw head is reachable from inside without one; anywhere else the screw
    would meet the box (or the carcass) and the handle cannot be fitted."""
    joint = f"{box_front.role}-handle"
    drilled = 0
    for x, z in points:
        if _through_box(box_front, (x, z)):
            b.face_hole(box_front, "Y+", [x, 0.0, z], "handle_clearance", HANDLE_CLEARANCE, box_front.size[1], joint,
                        through=True)
            drilled += 1
        elif _meets_box(box_front, (x, z)):
            b.issue("handle_box", tr("{part}: the handle screw meets the drawer box; choose another handle or "
                                     "handle spacing.", part=face.display_name), face.role)
    b.plan.counts["handle_screw_long"] += drilled


def _bifold_handle(b: _Builder, leaf: DoorLeaf) -> None:
    """L corner: the handle sits on the second door near its free edge, at the end of arm B."""
    door = b.parts[leaf.role]
    kind, spacing, centre, _ = door_handle(b.cabinet, leaf, b.elevation)
    if kind == "none":
        return
    width, height = leaf.size[0], leaf.size[2]
    half = spacing / 2
    if spacing and height < spacing + 2 * HANDLE_END:
        b.issue("handle_fit", tr("{part}: a {spacing} mm handle does not fit the door; choose a knob.",
                                 part=leaf.title, spacing=f"{spacing:g}"), door.role)
        return
    inner, _ = bifold_face(b.cabinet)
    y = door.position[1] + handle_place(b.cabinet, leaf.role)[1]
    centre = door.position[2] + centre
    joint = f"{door.role}-handle"
    for z in ((centre - half, centre + half) if spacing else (centre,)):
        b.face_hole(door, inner, [0.0, y, z], "handle", HANDLE_HOLE, door.size[0], joint, through=True)
    b.plan.counts["handle_bar" if spacing else "handle_knob"] += 1
    if spacing:
        b.plan.counts[f"handle_bar_{spacing:g}"] += 1
    _count_model(b, leaf.role, spacing)


def _handle_holes(b: _Builder, front: CabinetPart, points: list[tuple[float, float]]) -> None:
    """Through holes at (x, z) in cabinet coordinates, drilled from the inside of the front."""
    joint = f"{front.role}-handle"
    for x, z in points:
        b.face_hole(front, "Y+", [x, 0.0, z], "handle", HANDLE_HOLE, front.size[1], joint, through=True)
    b.plan.counts["handle_bar" if len(points) == 2 else "handle_knob"] += 1
    if len(points) == 2:            # October 2026: a front may have a bar of its own length
        b.plan.counts[f"handle_bar_{round(math.dist(*points), 1):g}"] += 1
    _count_model(b, front.role, round(math.dist(*points), 1) if len(points) == 2 else 0.0)


def _count_model(b: _Builder, role: str, spacing: float) -> None:
    """November 2026: the handles by model, hole spacing and colour, for the hardware list ("handle:model:Ø:colour")."""
    model, finish = b.cabinet.handle_of(role)
    if model:
        b.plan.counts[f"handle:{model}:{spacing:g}:{finish}"] += 1


def latch_positions(cabinet: Cabinet) -> list[tuple[DoorLeaf, CabinetPart, float]]:
    """Push to open: (door, panel above it, latch x) — one latch under the panel above each door."""
    if cabinet.handle_type != "push":
        return []
    parts = {p.role: p for p in cabinet.parts()}
    result = []
    niche_leaves = [leaf for leaf in cabinet.door_leaves() if leaf.niche]
    top = parts.get("top") or _latch_rail(cabinet, parts.get("top_rail_front"))
    for leaf in cabinet.door_leaves():
        if leaf.flap or leaf.track:
            continue                # a flap is pushed open at its free edge: its latch is fitted on site
        on_top = cabinet.drawers_on_top and cabinet.bay_has_drawers(leaf.bay)
        if leaf.span or leaf.space:     # a door of the map or over spaces: under the board above it
            above = cabinet.edge_board(leaf, "top")
            above = parts.get(above.role) if above is not None else None
            if above is None:
                continue
            width = leaf.size[0]
            x = leaf.position[0] + (width - LATCH_EDGE if leaf.hinge_side == "left" else LATCH_EDGE)
            low, high = above.position[0] + 15, above.position[0] + above.size[0] - 15
            result.append((leaf, above, min(max(x, low), high)))
            continue
        if leaf.niche:
            # door_leaves() builds new objects on every call: compare by number, not identity.
            if len(niche_leaves) > 1 and leaf.number == niche_leaves[0].number:
                continue            # the lower of two fridge doors has no panel above it
            above = parts.get("niche_top", top)
        else:
            above = parts[cabinet.divider_role(leaf.bay)] if on_top else top
        if above is None:
            continue                # under a sink or hob without a flat front rail: see _top_rail_issues
        width = leaf.size[0]
        x = leaf.position[0] + (width - LATCH_EDGE if leaf.hinge_side == "left" else LATCH_EDGE)
        low, high = above.position[0] + 15, above.position[0] + above.size[0] - 15
        result.append((leaf, above, min(max(x, low), high)))
    return result


def _latch_rail(cabinet: Cabinet, rail: CabinetPart | None) -> CabinetPart | None:
    """A flat front rail under a sink or hob carries the push latches when both plate holes fit under it."""
    if rail is None or rail.thickness_axis != "Z":
        return None
    line = system_line(cabinet)
    low, high = rail.position[1], rail.position[1] + rail.size[1]
    margin = LATCH_PLATE_HOLE[0] / 2 + MIN_WALL
    return rail if low + margin <= line and line + SYSTEM_PITCH <= high - margin else None


def _top_rail_issues(b: _Builder) -> None:
    """Under a sink or hob: a rail that found no room, and push latches without a board to hang under."""
    cabinet, parts = b.cabinet, b.parts
    if not cabinet.top_rails:
        return
    kind = cutout_name(cabinet.cutout).lower()
    if "top_rail_front" not in parts:
        b.issue("top_rail", tr("There is no room for a front rail under the {kind}: the worktop alone holds the sides "
                               "together at the front; screw it to both sides.", kind=kind))
    back = "back_rail" if cabinet.back_type == "none" else "top_rail_back"
    if back not in parts:
        b.issue("top_rail", tr("There is no room for a back rail under the {kind}: the worktop alone holds the sides "
                               "together at the back; screw it to both sides.", kind=kind))
    if cabinet.handle_type == "push" and any(not leaf.niche for leaf in cabinet.door_leaves()) and \
            _latch_rail(cabinet, parts.get("top_rail_front")) is None and not cabinet.drawers_on_top:
        b.issue("latch_mount", tr("Under the {kind} there is no flat front rail for the push latches; fit them to "
                                  "the sides with an angled adapter plate.", kind=kind))


def _latches(b: _Builder) -> None:
    line = system_line(b.cabinet)
    for leaf, above, x in latch_positions(b.cabinet):
        joint = f"{leaf.role}-latch"
        for y in (line, line + SYSTEM_PITCH):
            b.face_hole(above, "Z-", [x, y, above.position[2]], "latch_plate", LATCH_PLATE_HOLE[0],
                        _blind(LATCH_PLATE_HOLE[1], above.size[2]), joint)
        b.plan.counts["latch"] += 1


def _levellers(b: _Builder) -> None:
    cabinet = b.cabinet
    if not cabinet.on_feet:
        return
    bottoms = [b.parts[r] for r in ("bottom", "bottom_b") if r in b.parts] or [b.parts["top"]]   # a table's top
    for index, (x, y) in enumerate(leg_positions(cabinet), 1):
        if cabinet.leg.mount == "insert":
            bottom = next((p for p in bottoms if p.position[1] - 1e-6 <= y <= p.position[1] + p.size[1] + 1e-6
                           and p.position[0] - 1e-6 <= x <= p.position[0] + p.size[0] + 1e-6), bottoms[0])
            b.face_hole(bottom, "Z-", [x, y, bottom.position[2]], "leveller_insert", LEVELLER_INSERT[0],
                        _blind(LEVELLER_INSERT[1], bottom.size[2]), f"leg-{index}")
        b.plan.counts["leg"] += 1


# --- fillers, grooves ----------------------------------------------------------------
def _filler_screws(b: _Builder) -> None:
    """Each filler cleat is screwed from inside the cabinet: through the side (or the top) into its end."""
    cabinet, parts = b.cabinet, b.parts
    for side, inner, cleat_face in (("left", "X+", "X+"), ("right", "X-", "X-")):
        cleat = parts.get(f"filler_{side}_cleat")
        if cleat is None:
            continue
        board = parts[side]
        y = cleat.position[1] + cleat.size[1] / 2
        low, high = cleat.position[2] + FILLER_SCREW_END, cleat.position[2] + cleat.size[2] - FILLER_SCREW_END
        wanted = _spread(low, high, 600.0) if high > low else [cleat.position[2] + cleat.size[2] / 2]
        face_x = board.position[0] + (board.size[0] if inner == "X+" else 0.0)
        covered = [(p.position[2], p.position[2] + p.size[2]) for p in _boards_on(b, board, 0, face_x, inner, y)]
        bounds = (cleat.position[2] + FILLER_SCREW_END / 2, cleat.position[2] + cleat.size[2] - FILLER_SCREW_END / 2)
        clear = _clear_on(b, board, inner, lambda z: (face_x, y, z))
        for index, z in enumerate(_uncovered(b, wanted, covered, bounds, cleat, clear)):
            joint = f"{cleat.role}-{index + 1}"
            b.face_hole(board, inner, [0.0, y, z], "filler_screw", FILLER_SCREW[0], board.size[0], joint,
                        through=True, counter=FILLER_SCREW[1])
            edge = [cleat.position[0] + (cleat.size[0] if cleat_face == "X+" else 0.0), y, z]
            pilot = filler_pilot_depth(cleat.size[0])
            b.face_hole(cleat, cleat_face, edge, "filler_pilot", FILLER_PILOT[0], pilot, joint)
            _count_filler_screw(b, board.size[0], pilot)
    cleat = parts.get("filler_top_cleat")
    if cleat is not None:
        top = parts["top"]
        y = cleat.position[1] + cleat.size[1] / 2
        bounds = (top.position[0] + 50, top.position[0] + top.size[0] - 50)
        covered = [(p.position[0], p.position[0] + p.size[0]) for p in _boards_on(b, top, 2, top.position[2], "Z-", y)]
        clear = _clear_on(b, top, "Z-", lambda x: (x, y, top.position[2]))
        for index, x in enumerate(_uncovered(b, _spread(*bounds, 400.0), covered, bounds, cleat, clear)):
            joint = f"{cleat.role}-{index + 1}"
            b.face_hole(top, "Z-", [x, y, top.position[2]], "filler_screw", FILLER_SCREW[0], top.size[2], joint,
                        through=True, counter=FILLER_SCREW[1])
            pilot = filler_pilot_depth(cleat.size[2])
            b.face_hole(cleat, "Z-", [x, y, cleat.position[2]], "filler_pilot", FILLER_PILOT[0], pilot, joint)
            _count_filler_screw(b, top.size[2], pilot)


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


def _clear_on(b: _Builder, board: CabinetPart, face: str, point_at):
    """Whether a filler screw head at a position (point_at gives its cabinet point) stays clear of the
    required holes already drilled in that face of the board."""
    holes = [h for h in b.plan.holes if h.role == board.role and h.face == face and not h.optional]
    axes = [i for i in range(3) if i != AXIS_INDEX[face[0]]]
    radius = max(FILLER_SCREW[0], FILLER_SCREW[1][0]) / 2

    def clear(value: float) -> bool:
        point = point_at(value)
        local = [point[i] - board.position[i] for i in range(3)]
        return all(math.dist([local[i] for i in axes], [h.origin[i] for i in axes])
                   >= radius + max(h.diameter, h.counter_diameter) / 2 + 2 for h in holes)
    return clear


def _uncovered(b: _Builder, wanted: list[float], covered: list[tuple[float, float]], bounds: tuple[float, float],
               cleat: CabinetPart, clear) -> list[float]:
    """Filler screw positions moved off the boards inside the cabinet (the head would sit under them) and
    clear of the other holes in that face."""
    margin = FILLER_SCREW[1][0] / 2 + 2
    blocked = [(low - margin, high + margin) for low, high in covered]

    def free(value: float) -> bool:
        return (bounds[0] - 1e-6 <= value <= bounds[1] + 1e-6 and not any(lo < value < hi for lo, hi in blocked)
                and clear(value))

    result: list[float] = []
    for value in wanted:
        if not free(value):
            # Just past the board(s) in the way, or a few steps along the cleat; the nearest free one.
            options = [edge for lo, hi in blocked if lo - 64 < value < hi + 64 for edge in (lo, hi)]
            options += [value + sign * 8 * k for k in range(1, 9) for sign in (-1, 1)]
            options = sorted((v for v in options if free(v)), key=lambda v: abs(v - value))
            if not options:
                continue
            value = round(options[0], 1)
        if all(abs(value - other) >= FILLER_SCREW_END / 2 for other in result):
            result.append(value)
    if len(result) < min(2, len(wanted)):
        b.issue("filler_screw", tr("{part}: the boards inside the cabinet leave too little room for the filler "
                                   "screws; fix the filler on site.", part=cleat.display_name), cleat.role)
    return result


def filler_pilot_depth(cleat_width: float) -> float:
    """Pilot into the end of a filler cleat: FILLER_PILOT deep, but MIN_WALL short of a narrow cleat's far face."""
    return round(max(0.0, min(FILLER_PILOT[1], cleat_width - MIN_WALL)), 2)


def filler_screw_length(board: float, pilot: float) -> float:
    """The longest stock screw that stays inside the pilot after passing the carcass board."""
    fitting = [length for length in FILLER_SCREW_LENGTHS if length <= board + pilot + 1e-6]
    return fitting[-1] if fitting else FILLER_SCREW_LENGTHS[0]


def _count_filler_screw(b: _Builder, board: float, pilot: float) -> None:
    b.plan.counts["filler_screw"] += 1
    b.plan.counts[f"filler_screw_{filler_screw_length(board, pilot):g}"] += 1


def _end_panel_screws(b: _Builder) -> None:
    """Stage K+: each decor end panel is screwed from inside through the carcass side, in two columns (front and
    back) off the boards inside; a decor back panel through the back, between the boards behind it."""
    parts = b.parts
    for side, inner, panel_face in (("left", "X+", "X+"), ("right", "X-", "X-")):
        panel = parts.get(f"end_panel_{side}")
        if panel is None:
            continue
        board = parts[side]
        face_x = board.position[0] + (board.size[0] if inner == "X+" else 0.0)
        low, high = board.position[2] + FILLER_SCREW_END, board.position[2] + board.size[2] - FILLER_SCREW_END
        wanted = _spread(low, high, END_PANEL_SPACING) if high > low else [board.position[2] + board.size[2] / 2]
        bounds = (board.position[2] + FILLER_SCREW_END / 2, board.position[2] + board.size[2] - FILLER_SCREW_END / 2)
        pilot = filler_pilot_depth(panel.size[0])
        found = 0
        for column, y in enumerate((board.position[1] + END_PANEL_EDGE,
                                    board.position[1] + board.size[1] - END_PANEL_EDGE), 1):
            covered = [(p.position[2], p.position[2] + p.size[2]) for p in _boards_on(b, board, 0, face_x, inner, y)]
            clear = _clear_on(b, board, inner, lambda z, y=y: (face_x, y, z))
            for index, z in enumerate(_free_positions(wanted, covered, bounds, clear), 1):
                joint = f"{panel.role}-{column}-{index}"
                b.face_hole(board, inner, [0.0, y, z], "end_panel_screw", FILLER_SCREW[0], board.size[0], joint,
                            through=True, counter=FILLER_SCREW[1])
                b.face_hole(panel, panel_face, [0.0, y, z], "end_panel_pilot", FILLER_PILOT[0], pilot, joint)
                b.plan.counts["end_panel_screw"] += 1
                b.plan.counts[f"end_panel_screw_{filler_screw_length(board.size[0], pilot):g}"] += 1
                found += 1
        if found < 4:
            b.issue("end_panel_screw", tr("{part}: the boards inside the cabinet leave too little room for its "
                                          "screws; glue it and fix it on site.", part=panel.display_name), panel.role)
    panel, back = parts.get("end_panel_back"), parts.get("back")
    if panel is None or back is None:
        return
    face_y = back.position[1]
    behind = [p for p in parts.values() if p.group in ("carcass", "shelf") and p.role != "back"
              and abs(p.position[1] + p.size[1] - face_y) < 1e-6]
    uprights = [(p.position[0], p.position[0] + p.size[0]) for p in behind if p.thickness_axis == "X"]
    levels = [(p.position[2], p.position[2] + p.size[2]) for p in behind if p.thickness_axis == "Z"]
    columns = _free_positions(_spread(back.position[0] + BACK_PANEL_EDGE,
                                      back.position[0] + back.size[0] - BACK_PANEL_EDGE, BACK_PANEL_SPACING),
                              uprights, (back.position[0] + 30, back.position[0] + back.size[0] - 30), lambda _: True)
    z_low, z_high = back.position[2] + BACK_PANEL_EDGE, back.position[2] + back.size[2] - BACK_PANEL_EDGE
    pilot = filler_pilot_depth(panel.size[1])
    found = 0
    for column, x in enumerate(columns, 1):
        clear = _clear_on(b, back, "Y-", lambda z, x=x: (x, face_y, z))
        rows = _free_positions(_spread(z_low, z_high, BACK_PANEL_SPACING), levels,
                               (back.position[2] + 30, back.position[2] + back.size[2] - 30), clear)
        for index, z in enumerate(rows, 1):
            joint = f"{panel.role}-{column}-{index}"
            b.face_hole(back, "Y-", [x, 0.0, z], "back_panel_screw", FILLER_SCREW[0], back.size[1], joint,
                        through=True, counter=FILLER_SCREW[1])
            b.face_hole(panel, "Y-", [x, 0.0, z], "back_panel_pilot", FILLER_PILOT[0], pilot, joint)
            b.plan.counts["back_panel_screw"] += 1
            b.plan.counts[f"back_panel_screw_{filler_screw_length(back.size[1], pilot):g}"] += 1
            found += 1
    if found < 4:
        b.issue("back_panel_screw", tr("{part}: the boards behind the back leave too little room for its screws; "
                                       "glue it and fix it on site.", part=panel.display_name), panel.role)


def duct_boards(cabinet: Cabinet) -> list[CabinetPart]:
    """Stage K+: the boards a hood's duct goes through: every horizontal board above the niche (without a niche:
    every horizontal board but the bottom), up to and with the top."""
    if not cabinet.duct_diameter:
        return []
    low = cabinet.niche_top_z if cabinet.has_niche else 0.0
    return [p for p in cabinet.parts() if p.thickness_axis == "Z" and p.group in ("carcass", "shelf")
            and p.position[2] >= low - 1e-6 and p.role not in ("bottom", "bottom_b")]


def duct_centre(cabinet: Cabinet) -> tuple[float, float]:
    """(x, y) of the duct hole: centred across the cabinet and in the depth inside it."""
    return cabinet.width / 2, cabinet.interior_depth / 2


def _duct_holes(b: _Builder) -> None:
    from .cabinet import DUCT_CLEARANCE
    cabinet = b.cabinet
    x, y = duct_centre(cabinet)
    for board in duct_boards(cabinet):
        b.face_hole(board, "Z+", [x, y, 0.0], "duct", cabinet.duct_diameter + DUCT_CLEARANCE, board.size[2],
                    "duct", through=True)
        b.plan.counts["duct"] += 1


def _free_positions(wanted: list[float], covered: list[tuple[float, float]], bounds: tuple[float, float],
                    clear) -> list[float]:
    """Screw positions moved off the boards in the way (a screw head would sit under them), within the bounds,
    clear of the other holes (``clear``) and at least FILLER_SCREW_END / 2 apart."""
    margin = FILLER_SCREW[1][0] / 2 + 2
    blocked = [(low - margin, high + margin) for low, high in covered]

    def free(value: float) -> bool:
        return (bounds[0] - 1e-6 <= value <= bounds[1] + 1e-6 and not any(lo < value < hi for lo, hi in blocked)
                and clear(value))

    result: list[float] = []
    for value in wanted:
        if not free(value):
            options = [edge for lo, hi in blocked if lo - 64 < value < hi + 64 for edge in (lo, hi)]
            options += [value + sign * 8 * k for k in range(1, 9) for sign in (-1, 1)]
            options = sorted((v for v in options if free(v)), key=lambda v: abs(v - value))
            if not options:
                continue
            value = round(options[0], 1)
        if all(abs(value - other) >= FILLER_SCREW_END / 2 for other in result):
            result.append(value)
    return result


def _back_grooves(b: _Builder) -> None:
    """A back in a groove: one groove in each side, the bottom and the top, the cabinet's distance from the rear; in
    a rabbet: a rabbet along their rear inner edge instead, the back flush with the rear."""
    cabinet, parts = b.cabinet, b.parts
    if cabinet.back_type not in ("groove", "rabbet"):
        return
    back = parts["back"]
    depth = cabinet.back_seat_depth
    play = BACK_GROOVE_WIDTH_PLAY / 2
    y0, y1 = back.position[1] - play, back.position[1] + back.size[1] + play
    kind = ""
    if cabinet.back_type == "rabbet":
        y1, kind = float(cabinet.depth), "back_rabbet"      # open to the rear edge
    # November 2026: from the faces of the boards as built (a board may have a thickness of its own)
    t = cabinet.panel_thickness
    bottom, top, left, right = (parts.get(role) for role in ("bottom", "top", "left", "right"))
    z0 = (bottom.position[2] + bottom.size[2] if bottom else cabinet.plinth_height + t) - depth
    z1 = (top.position[2] if top else cabinet.height - t) + depth
    inner_left = left.position[0] + left.size[0] if left else t
    inner_right = right.position[0] if right else cabinet.width - t
    for role, face in (("left", "X+"), ("right", "X-"), ("bottom", "Z+"), ("top", "Z-")):
        part = parts[role]
        low = [0.0, y0 - part.position[1], 0.0]
        high = [part.size[0], y1 - part.position[1], part.size[2]]
        if (role == "top" and cabinet.top_over) or (role == "bottom" and cabinet.bottom_under):
            # A top over the sides (a bottom under them): the groove stops in the sides' grooves, never through its
            # visible ends.
            low[0] = max(inner_left - depth - part.position[0], 0.0)
            high[0] = min(inner_right + depth - part.position[0], part.size[0])
        index = AXIS_INDEX[face[0]]
        if face[1] == "+":
            low[index] = part.size[index] - depth
        else:
            high[index] = depth
        if role in ("left", "right"):
            low[2], high[2] = max(z0 - part.position[2], 0.0), min(z1 - part.position[2], part.size[2])
        b.plan.grooves.append(Groove(role, face, tuple(_round_mm(v) for v in low), tuple(_round_mm(v) for v in high),
                                     kind))
    b.plan.counts["groove"] += 4


# --- checks ---------------------------------------------------------------------------
def _priority(hole: Hole) -> int:
    """Fitting holes first, then shelf pins, then optional pilots; extra pin positions yield to all of them."""
    if hole.purpose in ADJUST_PURPOSES:
        return 3
    return 2 if hole.optional else 1 if hole.purpose in SIDE_SUPPORTS else 0


def _check_collisions_and_bounds(b: _Builder) -> None:
    order = {id(h): n for n, h in enumerate(b.plan.holes)}
    by_face: dict[tuple[str, str], list[Hole]] = {}
    for hole in b.plan.holes:
        by_face.setdefault((hole.role, hole.face), []).append(hole)
    parts = b.parts
    by_role: dict[str, list[Hole]] = {}
    # Phase 1: every face on its own (bounds, grooves, holes too close together).
    for (role, face), holes in by_face.items():
        part = parts[role]
        grooves = b.plan.grooves_for(role) + [profile.box() for profile in b.plan.profiles_for(role)]
        others = [AXIS_INDEX[a] for a in "XYZ" if a != face[0]]
        accepted: list[Hole] = []
        lows, highs = [0.0, 0.0, 0.0], list(part.size)
        for bend in getattr(part, "bends", ()):     # November 2026: a bent board's flat blank runs on past its box
            if bend.s2 > 0:
                lows[bend.a] -= bend.developed
            else:
                highs[bend.a] += bend.developed
        # Required holes first, so an adjustment hole yields to a fitting hole.
        for hole in sorted(holes, key=lambda h: h.optional):
            radius = max(hole.diameter, hole.counter_diameter) / 2
            inside = all(lows[i] + radius - 1e-6 <= hole.origin[i] <= highs[i] - radius + 1e-6 for i in others) \
                or hole.angled or (hole.purpose in OPEN_PURPOSES and all(lows[i] <= hole.origin[i] <= highs[i]
                                                                         for i in others))
            if not inside:
                b.issue("outside", tr("{part}: the {hole} hole runs off the panel.", part=part.display_name,
                                      hole=hole.name), role)
                continue
            met = next((groove for groove in grooves if _in_groove(hole, groove, part)
                        and not (hole.purpose == "dog_bone" and groove.through)), None)
            if met is not None:
                if not hole.optional and not met.kind:
                    b.issue("groove_clash", tr("{part}: the {hole} hole meets the back panel groove.",
                                               part=part.display_name, hole=hole.name), role)
                elif not hole.optional:
                    b.issue("groove_clash", tr("{part}: the {hole} hole meets the {groove}.", part=part.display_name,
                                               hole=hole.name, groove=met.name.lower()), role)
                continue
            clash = next((other for other in accepted if _too_close(hole, other, others)
                          and not (hole.joint and hole.joint == other.joint and hole.purpose == other.purpose
                                   and hole.purpose in ("dog_bone", "cabineo_pocket", "own_connector"))), None)
            if clash is not None and hole.purpose == "shelf_pin":
                moved = _relocated_pin(hole, part, accepted)
                if moved is not None:
                    b.issue("pin_moved", tr("{part}: a shelf pin hole was moved {pitch} mm because of a {hole} "
                                            "hole; the shelf height did not change.", part=part.display_name,
                                            pitch=f"{SYSTEM_PITCH:g}", hole=clash.name), role)
                    order[id(moved)] = order[id(hole)]
                    accepted.append(moved)
                    continue
            if clash is not None:
                if hole.purpose in ADJUST_PURPOSES:
                    continue
                if hole.optional:
                    b.issue("skipped", tr("{part}: the {hole} pilot hole was skipped because it meets a {other} "
                                          "hole; drill it on site.", part=part.display_name, hole=hole.name,
                                          other=clash.name), role)
                    continue
                b.issue("collision", tr("{part}: the {hole} and {other} holes collide.", part=part.display_name,
                                        hole=hole.name, other=clash.name), role)
            accepted.append(hole)
        by_role.setdefault(role, []).extend(accepted)
    # Phase 2: boards drilled from both faces (partitions, sides with through screws), and edge holes (cam channels,
    # edge dowels, pilots) next to the holes of other joints in a face: holes must not meet inside the board.
    keep: list[Hole] = []
    for role, holes in by_role.items():
        part = parts[role]
        faces = {h.face for h in holes if h.face[0] == part.thickness_axis}
        edges = any(h.face[0] != part.thickness_axis and not h.angled for h in holes)
        if len(faces) < 2 and not (edges and len({h.face for h in holes}) > 1):
            keep.extend(holes)
            continue
        accepted = []
        for hole in sorted(holes, key=_priority):
            clash = next((other for other in accepted if _meets(hole, other, part) or _crosses(hole, other, part)),
                         None)
            if clash is None:
                accepted.append(hole)
                continue
            if _through_pair(hole, clash, part):
                # Pin holes at one spot on both faces of a partition: one hole drilled through serves both bays.
                purpose = min((hole.purpose, clash.purpose), key=lambda p: p in ADJUST_PURPOSES)
                merged = replace(clash, purpose=purpose, depth=_thickness(part), through=True)
                order[id(merged)] = order[id(clash)]
                accepted[accepted.index(clash)] = merged
                continue
            if hole.purpose == "shelf_pin":
                moved = _relocated_pin(hole, part, accepted)
                if moved is not None:
                    b.issue("pin_moved", tr("{part}: a shelf pin hole was moved {pitch} mm because of a {hole} "
                                            "hole; the shelf height did not change.", part=part.display_name,
                                            pitch=f"{SYSTEM_PITCH:g}", hole=clash.name), role)
                    order[id(moved)] = order[id(hole)]
                    accepted.append(moved)
                    continue
            if hole.purpose in ADJUST_PURPOSES:
                continue
            if hole.optional:
                b.issue("skipped", tr("{part}: the {hole} pilot hole was skipped because it meets a {other} "
                                      "hole; drill it on site.", part=part.display_name, hole=hole.name,
                                      other=clash.name), role)
                continue
            if _meets(hole, clash, part):
                b.issue("meet", tr("{part}: the {hole} hole meets the {other} hole drilled from the other face.",
                                   part=part.display_name, hole=hole.name, other=clash.name), role)
            else:
                b.issue("meet", tr("{part}: the {hole} and {other} holes collide.", part=part.display_name,
                                   hole=hole.name, other=clash.name), role)
            accepted.append(hole)
        keep.extend(accepted)
    b.plan.holes = sorted(keep, key=lambda h: order[id(h)])


def _clashes(a: Hole, b: Hole, part: CabinetPart) -> bool:
    """Same face: too close together. Opposite faces of the board: the two holes meet inside it."""
    if a.face == b.face:
        return _too_close(a, b, [AXIS_INDEX[x] for x in "XYZ" if x != a.face[0]])
    return _meets(a, b, part)


def _meets(a: Hole, b: Hole, part: CabinetPart) -> bool:
    """Holes on the two faces of a board that overlap and together go deeper than the board allows."""
    axis = part.thickness_axis
    if a.face == b.face:
        return False
    if a.face[0] != axis or b.face[0] != axis or a.angled or b.angled:
        return False
    plane = [AXIS_INDEX[x] for x in "XYZ" if x != axis]
    gap = math.dist([a.origin[i] for i in plane], [b.origin[i] for i in plane])
    if gap >= (max(a.diameter, a.counter_diameter) + max(b.diameter, b.counter_diameter)) / 2:
        return False
    return a.through or b.through or a.depth + b.depth > _thickness(part) - MIN_WALL


def _span(hole: Hole) -> tuple[int, float, float]:
    """(axis, low, high) of an axis-parallel hole along its own axis, part-local."""
    axis = AXIS_INDEX[hole.face[0]]
    start = hole.origin[axis]
    end = start + hole.direction[axis] * hole.depth
    return axis, min(start, end), max(start, end)


def _crosses(a: Hole, b: Hole, part: CabinetPart) -> bool:
    """An edge hole and a hole of another joint (in a face or another edge) meeting inside the board, with less than
    CROSS_WALL of wood between them. Holes on one face are phase 1's check, holes from the two large faces ``_meets``;
    the holes of one joint (a cam housing and its channel) meet on purpose; pocket screws are angled (open by nature)."""
    axis = part.thickness_axis
    if a.face == b.face or (a.face[0] == axis and b.face[0] == axis) or a.angled or b.angled:
        return False
    if a.joint and a.joint == b.joint:
        return False
    ia, a0, a1 = _span(a)
    ib, b0, b1 = _span(b)
    ra = max(a.diameter, a.counter_diameter) / 2 + CROSS_WALL / 2
    rb = max(b.diameter, b.counter_diameter) / 2 + CROSS_WALL / 2
    if ia == ib:                    # parallel (two edge holes from both ends of a board): the discs and the depths
        plane = [i for i in range(3) if i != ia]
        return (math.dist([a.origin[i] for i in plane], [b.origin[i] for i in plane]) < ra + rb - 1e-9
                and min(a1, b1) - max(a0, b0) > -CROSS_WALL + 1e-9)
    k = 3 - ia - ib
    di = max(0.0, a0 - b.origin[ia], b.origin[ia] - a1)     # B's axis to the nearest point of A's length
    dj = max(0.0, b0 - a.origin[ib], a.origin[ib] - b1)     # A's axis to the nearest point of B's length
    if di >= rb - 1e-9 or dj >= ra - 1e-9:
        return False
    return abs(a.origin[k] - b.origin[k]) < math.sqrt(ra * ra - dj * dj) + math.sqrt(rb * rb - di * di) - 1e-9


def _through_pair(a: Hole, b: Hole, part: CabinetPart) -> bool:
    plane = [AXIS_INDEX[x] for x in "XYZ" if x != part.thickness_axis]
    return (a.purpose in SIDE_SUPPORTS and b.purpose in SIDE_SUPPORTS and a.face != b.face and a.diameter == b.diameter
            and all(abs(a.origin[i] - b.origin[i]) < 1e-6 for i in plane))


def _in_groove(hole: Hole, groove: Groove, part: CabinetPart | None = None) -> bool:
    """A hole that meets a milled groove: on the groove's face over it; from the opposite face over it and deeper than
    the board left under the groove allows (MIN_WALL); from any other face (an edge hole, a hole in the other large
    face of a board grooved in its edge) when its cylinder runs into the groove's box (CROSS_WALL of wood kept)."""
    if hole.angled:
        return False
    radius = max(hole.diameter, hole.counter_diameter) / 2
    if hole.face == groove.face:
        plane = [AXIS_INDEX[x] for x in "XYZ" if x != hole.face[0]]
        return all(groove.low[i] - radius < hole.origin[i] < groove.high[i] + radius for i in plane)
    if part is None:
        return False
    axis = AXIS_INDEX[hole.face[0]]
    if hole.face[0] == groove.face[0]:          # from the opposite face
        plane = [i for i in range(3) if i != axis]
        if not all(groove.low[i] - radius < hole.origin[i] < groove.high[i] + radius for i in plane):
            return False
        return hole.through or hole.depth + groove.depth > part.size[axis] - MIN_WALL + 1e-9
    _, h0, h1 = _span(hole)
    if min(h1, groove.high[axis]) - max(h0, groove.low[axis]) <= -CROSS_WALL + 1e-9:
        return False
    across = [i for i in range(3) if i != axis]
    gaps = [max(0.0, groove.low[i] - hole.origin[i], hole.origin[i] - groove.high[i]) for i in across]
    return math.hypot(*gaps) < radius + CROSS_WALL - 1e-9


def _relocated_pin(hole: Hole, part: CabinetPart, accepted: list[Hole]) -> Hole | None:
    index = 0 if part.thickness_axis == "Y" else 1     # pins move along the board's depth
    value = hole.origin[index]
    step = SYSTEM_PITCH if value < part.size[index] / 2 else -SYSTEM_PITCH
    for k in (1, 2):
        origin = list(hole.origin)
        origin[index] = value + k * step
        candidate = replace(hole, origin=tuple(origin))
        if SHELF_PIN <= origin[index] <= part.size[index] - SHELF_PIN and \
                not any(_clashes(candidate, other, part) for other in accepted if other is not hole):
            return candidate
    return None


def _too_close(a: Hole, b: Hole, axes: list[int]) -> bool:
    gap = math.dist([a.origin[i] for i in axes], [b.origin[i] for i in axes])
    return gap < (max(a.diameter, a.counter_diameter) + max(b.diameter, b.counter_diameter)) / 2 + 2


def drilling_plan(cabinet: Cabinet, elevation: float = 0.0, extra: tuple = ()) -> DrillingPlan:
    """Every hole of the cabinet; `elevation` (cabinet bottom above the floor) places handles.

    Stage BP3: ``extra`` are the holes and grooves the joints of bound parts make in the cabinet's boards (part-local,
    like its own). They are checked with the cabinet's own holes by the same rules (and checked first: an adjustment
    pin hole yields to them, a shelf pin moves a pitch); without them the plan is exactly the cabinet's own.

    Computed once per cabinet, elevation, extras and language; every caller gets its own lists."""
    plan = _cached_plan(cabinet, float(elevation), language(), tuple(extra))
    return DrillingPlan(plan.cabinet, list(plan.holes), list(plan.issues), Counter(plan.counts), list(plan.grooves),
                        plan.elevation, list(plan.profiles))


@lru_cache(maxsize=1024)
def _cached_plan(cabinet: Cabinet, elevation: float, _language: str, extra: tuple = ()) -> DrillingPlan:
    return _build_plan(cabinet, elevation, extra)


def raw_issues(cabinet: Cabinet, elevation: float = 0.0) -> tuple:
    """November 2026: the issues of the cabinet's own holes before the collision checks; the drilling plan's issues
    start with exactly these (``_build_plan``), so a change they already refuse needs no full plan."""
    return tuple(_raw_plan(cabinet, float(elevation), language()).issues)


@lru_cache(maxsize=512)
def _raw_plan(cabinet: Cabinet, elevation: float, _language: str) -> DrillingPlan:
    """The cabinet's own holes before the checks (shared by its plans with and without extras)."""
    builder = _Builder(cabinet, elevation)
    _carcass_joints(builder)
    _edge_dowels(builder)
    _bend_seams(builder)
    _frame_dowels(builder)
    _hinges(builder)
    _hinge_board_issues(builder)
    _top_rail_issues(builder)
    _shelf_pins(builder)
    _drawers(builder)
    _handles(builder)
    _sliding(builder)
    _interior(builder)
    _front_design_issues(builder)
    _latches(builder)
    _levellers(builder)
    _filler_screws(builder)
    _end_panel_screws(builder)
    _duct_holes(builder)
    _back_grooves(builder)
    _own_operations(builder)
    _formniture_designs(builder)
    _shape_issues(builder)
    return builder.plan


def sliding_pull_points(cabinet: Cabinet, elevation: float = 0.0) -> dict[str, tuple[str, float, float]]:
    """Door role -> (host part role, x, z) of its flush pull: at PULL_HEIGHT above the floor (the door's middle when
    it is lower), PULL_EDGE in from the edge it is pulled by, beyond the overlap where a front door covers that edge."""
    from .sliding import PULL_EDGE, PULL_HEIGHT, pull_edge
    leaves = cabinet.door_leaves()
    overlap = cabinet.sliding_overlap_mm
    found = {}
    for k, leaf in enumerate(leaves):
        x0, _, z0 = leaf.position
        width, _, height = leaf.size
        edge = pull_edge(k, len(leaves))
        neighbour = leaves[k - 1] if edge == "left" and k > 0 else leaves[k + 1] if edge == "right" and \
            k + 1 < len(leaves) else None
        inward = PULL_EDGE + (overlap if neighbour is not None and neighbour.track == "front" else 0.0)
        x = x0 + inward if edge == "left" else x0 + width - inward
        low, high = z0 + 150.0, z0 + height - 150.0
        z = min(max(PULL_HEIGHT - elevation, low), high) if high > low else z0 + height / 2
        host = leaf.stile(edge) if leaf.framed else leaf.role
        found[leaf.role] = (host, x, z)
    return found


def _sliding(b: _Builder) -> None:
    """Sliding doors: the track screws into the bottom and the top along the double track's middle, the flush pulls,
    and the warnings of what a track system carries badly (a heavy, a too wide or a narrow tall door; a drawer inside
    wider than the opening a door leaves)."""
    from .sliding import (
        DRAWER_PLAY, NARROW_RATIO, PULL, TRACK_PILOT, TRACK_SCREW_END, TRACK_SCREW_PITCH, door_weight, opening,
    )
    cabinet, parts = b.cabinet, b.parts
    if not cabinet.sliding:
        return
    spec, overlap = cabinet.sliding_spec, cabinet.sliding_overlap_mm
    t = float(cabinet.panel_thickness)
    left, right = parts.get("left"), parts.get("right")
    start = (left.position[0] + left.size[0] if left else t) + TRACK_SCREW_END
    end = (right.position[0] if right else float(cabinet.width) - t) - TRACK_SCREW_END
    pitch = cabinet.sliding_maker.track_screw_pitch if cabinet.sliding_maker is not None and         cabinet.sliding_maker.track_screw_pitch else TRACK_SCREW_PITCH
    count = max(2, math.ceil((end - start) / pitch) + 1)
    xs = [start + (end - start) * i / (count - 1) for i in range(count)]
    y = spec.track_depth / 2
    for role, face in (("bottom", "Z+"), ("top", "Z-")):
        board = parts.get(role)
        if board is None:
            continue
        for i, x in enumerate(xs):
            b.face_hole(board, face, [x, y, 0.0], "track_screw", TRACK_PILOT[0],
                        _blind(TRACK_PILOT[1], board.size[2]), f"{role}-track-{i + 1}")
            b.plan.counts["track_screw"] += 1
    leaves = cabinet.door_leaves()
    maker = cabinet.sliding_maker
    for leaf in leaves if maker is not None else ():          # the maker's fittings on every door, both side edges
        part = parts.get(leaf.role)
        if part is None:
            continue
        x0, y0, z0 = part.position
        width, thickness, height = part.size
        for what, end, face, along, across, diameter, depth in maker.door_holes:
            for side, x in (("l", x0 + along), ("r", x0 + width - along)):
                if face == "back":
                    z = z0 + across if end == "bottom" else z0 + height - across
                    b.face_hole(part, "Y+", [x, 0.0, z], "sliding_fitting", diameter, _blind(depth, thickness),
                                f"{leaf.role}-{end}-{side}-{what}")
                else:
                    y = y0 + thickness - across
                    b.face_hole(part, "Z-" if face == "bottom" else "Z+", [x, y, 0.0], "sliding_fitting", diameter,
                                _blind(depth, height), f"{leaf.role}-{end}-{side}-{what}")
                b.plan.counts["sliding_fitting_screw"] += 1
        for edge, groove, depth in maker.door_grooves:       # a guide's groove along the bottom (or top) edge
            low_y = (thickness - groove) / 2
            z0, z1 = (0.0, depth) if edge == "bottom" else (height - depth, height)
            b.plan.grooves.append(Groove(leaf.role, "Z-" if edge == "bottom" else "Z+", (0.0, low_y, z0),
                                         (width, low_y + groove, z1), "groove"))
    if cabinet.sliding_pull == "flush":
        for leaf in leaves:
            host, x, z = sliding_pull_points(cabinet, b.elevation)[leaf.role]
            part = parts.get(host)
            if part is None:
                continue
            if leaf.framed and part.size[0] < PULL[0] + 2 * MIN_WALL:
                b.issue("sliding_pull", tr("{part}: the {diameter} mm flush pull does not fit its stile; choose no pull "
                                           "or a wider frame.", part=leaf.title, diameter=f"{PULL[0]:g}"), host)
                continue
            b.face_hole(part, "Y-", [x, 0.0, z], "flush_pull", PULL[0], _blind(PULL[1], part.size[1]),
                        f"{leaf.role}-pull")
            b.plan.counts["flush_pull"] += 1
    for leaf in leaves:
        width, thickness, height = leaf.size
        weight = door_weight(width, height, thickness)
        if weight > spec.max_weight:
            b.issue("sliding_weight", tr("{part} weighs about {weight} kg; {system} carries {most} kg a door. Choose "
                                         "more doors or a stronger system.", part=leaf.title, weight=f"{weight:.0f}",
                                         system=tr(spec.name), most=f"{spec.max_weight:g}"), leaf.role)
        if width > spec.max_width + 1e-6:
            b.issue("sliding_width", tr("{part} is {width} mm wide; {system} takes doors up to {most} mm. Choose more "
                                        "doors.", part=leaf.title, width=f"{width:.0f}", system=tr(spec.name),
                                        most=f"{spec.max_width:g}"), leaf.role)
        if spec.max_height and height > spec.max_height + 1e-6:
            b.issue("sliding_height", tr("{part} is {height} mm tall; {system} takes doors up to {most} mm.",
                                         part=leaf.title, height=f"{height:.0f}", system=tr(spec.name),
                                         most=f"{spec.max_height:g}"), leaf.role)
        if height > NARROW_RATIO * width:
            b.issue("sliding_narrow", tr("{part} is {height} mm tall but only {width} mm wide: a narrow sliding door "
                                         "racks and jams. Choose fewer, wider doors.", part=leaf.title,
                                         height=f"{height:.0f}", width=f"{width:.0f}"), leaf.role)
    if leaves:
        clear = opening(min(leaf.size[0] for leaf in leaves), overlap)
        for face in (p for p in cabinet.parts() if p.role.endswith("_face") and cabinet.gap_of(p.role)):
            if face.size[0] > clear - DRAWER_PLAY:
                b.issue("sliding_drawer", tr("{part} is {width} mm wide, but an open sliding door leaves {opening} mm: "
                                             "the drawer cannot come out. Add a partition so that its bay is narrower, "
                                             "or choose fewer, wider doors.", part=face.display_name,
                                             width=f"{face.size[0]:.0f}", opening=f"{clear:.0f}"), face.role)


def _front_design_issues(b: _Builder) -> None:
    """A CNC design milled into chipboard frays at the edges of the cut: it is made in MDF (painted or foiled)."""
    cabinet = b.cabinet
    if cabinet.front_design != "none" and "mdf" not in cabinet.front_material.casefold():
        b.issue("cnc_material", tr("The CNC front design is milled into the fronts: it needs MDF (painted or foiled); "
                                   "in {material} the edges of the cut fray.", material=cabinet.front_material))


def _interior(b: _Builder) -> None:
    """The screw pilots and the warnings of the interior fittings (hanging rails, pull-outs, lift-up struts)."""
    cabinet = b.cabinet
    if not cabinet.gap_fittings and not any(leaf.hinge_side == "top" for leaf in cabinet.door_leaves()):
        return
    from .interior import plan as interior_plan
    holes, issues = interior_plan(cabinet, b.parts)
    for role, face, point, purpose, diameter, depth, joint in holes:
        part = b.parts.get(role)
        if part is None:
            continue
        axis = AXIS_INDEX[face[0]]
        point = list(point)
        point[axis] = part.position[axis]           # the face's own coordinate is set by face_hole
        b.face_hole(part, face, point, purpose, diameter, _blind(depth, part.size[axis]), joint)
        b.plan.counts["fitting_screw"] += 1
    for code, message, role in issues:
        b.issue(code, message, role)


def _own_operations(b: _Builder) -> None:
    """The grooves, rabbets and holes the user put on single parts (``Cabinet.own_operations``); checked with the
    cabinet's own holes, so one that meets a connector is reported (and refused when it is set)."""
    for role, cuts in b.cabinet.own_operations().items():
        for number, cut in enumerate(cuts, 1):
            if cut.kind == "hole":
                b.plan.holes.append(Hole(role, "own_hole", cut.face, cut.origin, cut.direction, cut.diameter,
                                         cut.depth, cut.through, joint=f"{role}-op-{number}"))
            elif cut.edge:                  # a chamfer, roundover or cove (November 2026)
                b.plan.profiles.append(EdgeProfile(role, cut.face, cut.edge, cut.kind, cut.size, cut.low, cut.high))
            else:
                b.plan.grooves.append(Groove(role, cut.face, cut.low, cut.high, cut.kind))
            b.plan.counts["own_operation"] += 1


SHAPE_PLAY = 0.1                # mm: a hole may touch a board's own outline this much


def _shape_issues(b: _Builder) -> None:
    """November 2026: a hole a board's own shape (``board_shape``) would cut away, or one into an edge the shape has
    moved, is reported (and so the shape is refused when it is set): a hole in a face keeps its whole circle inside the
    outline, one into an edge starts on it and ends inside."""
    shaped = {part.role: part for part in b.parts.values() if part.shape}
    if not shaped:
        return
    from .board_shape import edge_distance, inside, polygon, to_board
    outlines = {role: polygon(part.shape) for role, part in shaped.items()}
    for hole in b.plan.holes:
        part = shaped.get(hole.role)
        if part is None:
            continue
        points = outlines[hole.role]
        axis = "XYZ".index(part.thickness_axis)
        start = to_board(hole.origin, part.size, part.thickness_axis)
        if abs(hole.direction[axis]) > 0.999:           # into a large face: its circle stays on the board
            fits = inside(points, start) and edge_distance(points, start) >= hole.diameter / 2 - SHAPE_PLAY
        else:                                           # into an edge: from the outline into the board
            end = to_board(tuple(o + d * hole.depth for o, d in zip(hole.origin, hole.direction)), part.size,
                           part.thickness_axis)
            fits = edge_distance(points, start) <= 0.5 and inside(points, end)
        if not fits:
            b.issue("shape_hole", tr("{part}: its shape cuts away a hole ({hole}).", part=part.display_name,
                                     hole=hole.name), part.role)


def _formniture_designs(b: _Builder) -> None:
    """November 2026: a hole on a front with a Formniture design keeps MIN_WALL to the design's cuts (a hinge cup
    behind a deep pocket, a handle hole in a groove); a design in chipboard is reported like a CNC front design."""
    if not any(o.key == "design" for o in b.cabinet.overrides):
        return
    from .formniture_link import hole_issues
    for code, message, role in hole_issues(b.cabinet, b.parts, b.plan.holes):
        b.issue(code, message, role)
    if b.cabinet.front_machining() and b.cabinet.front_design == "none" and \
            "mdf" not in b.cabinet.front_material.casefold():
        b.issue("design_material", tr("The CNC front design is milled into the fronts: it needs MDF (painted or "
                                      "foiled); in {material} the edges of the cut fray.",
                                      material=b.cabinet.front_material))


def _build_plan(cabinet: Cabinet, elevation: float, extra: tuple = ()) -> DrillingPlan:
    raw = _raw_plan(cabinet, elevation, language())
    builder = _Builder(cabinet, elevation)
    own, _ = _hole_changes(cabinet, raw.holes, builder.parts)
    builder.plan.holes = [item for item in extra if isinstance(item, Hole)] + own
    builder.plan.grooves = list(raw.grooves) + [item for item in extra if isinstance(item, Groove)]
    builder.plan.profiles = list(raw.profiles)
    builder.plan.issues = list(raw.issues)
    builder.plan.counts = Counter(raw.counts)
    _check_collisions_and_bounds(builder)
    return builder.plan


def _hole_changes(cabinet: Cabinet, holes: list, parts: dict) -> tuple[list, dict]:
    """November 2026: the rule's holes changed or left out on single parts (``domain.hole_changes``); and role -> the
    changes that no hole of the rules matches now."""
    if not cabinet.overrides:
        return list(holes), {}
    from .hole_changes import apply, parse_changes
    table = {role: parse_changes(own["holes"]) for role, own in cabinet.overrides_by_role().items() if "holes" in own}
    return apply(holes, table, parts)


def unmatched_hole_changes(cabinet: Cabinet, elevation: float = 0.0) -> dict:
    """Role -> the hole changes that name a hole the rules no longer make (the cabinet changed since)."""
    if not cabinet.overrides or not any(o.key == "holes" for o in cabinet.overrides):
        return {}
    raw = _raw_plan(cabinet, float(elevation), language())
    return _hole_changes(cabinet, raw.holes, {p.role: p for p in cabinet.parts()})[1]


BLOCKING = ("collision", "meet", "outside", "groove_clash")     # issues that leave a hole that cannot be drilled


def checked_plan(owner: object, holes: list, grooves: list = ()) -> DrillingPlan:
    """Stage BP3: the holes and grooves of boards that are not a cabinet's (a bound part's copies), checked by the
    cabinets' rules. ``owner`` has ``parts()`` (CabinetPart-like boards with their roles, sizes and thickness axes)."""
    builder = _Builder(owner, 0.0)
    builder.plan.holes = list(holes)
    builder.plan.grooves = list(grooves)
    _check_collisions_and_bounds(builder)
    return builder.plan


# --- stage BP3: holes and grooves as plain data (stored in FreeCAD, read back by the outputs) -------------------
def hole_data(hole: Hole) -> dict:
    data = {"role": hole.role, "purpose": hole.purpose, "face": hole.face, "origin": list(hole.origin),
            "direction": list(hole.direction), "diameter": hole.diameter, "depth": hole.depth}
    if hole.through:
        data["through"] = True
    if hole.counter_diameter:
        data["counter"] = [hole.counter_diameter, hole.counter_depth]
    if hole.joint:
        data["joint"] = hole.joint
    return data


def hole_from_data(data: dict) -> Hole:
    counter = data.get("counter") or (0.0, 0.0)
    return Hole(str(data["role"]), str(data["purpose"]), str(data["face"]),
                tuple(float(v) for v in data["origin"]), tuple(float(v) for v in data["direction"]),
                float(data["diameter"]), float(data["depth"]), bool(data.get("through", False)),
                float(counter[0]), float(counter[1]), str(data.get("joint", "")))


def groove_data(groove: Groove) -> dict:
    data = {"role": groove.role, "face": groove.face, "low": list(groove.low), "high": list(groove.high)}
    if groove.kind:
        data["kind"] = groove.kind
    if groove.cutter:
        data["cutter"] = groove.cutter
    return data


def groove_from_data(data: dict) -> Groove:
    return Groove(str(data["role"]), str(data["face"]), tuple(float(v) for v in data["low"]),
                  tuple(float(v) for v in data["high"]), str(data.get("kind", "")), float(data.get("cutter", 0.0)))


def model_extra(model: dict) -> tuple:
    """The holes and grooves bound parts make in an inspected cabinet (``joint_holes``/``joint_grooves``; none in
    projects without bound-part joints)."""
    holes = tuple(hole_from_data(item) for item in model.get("joint_holes", ()) or ())
    grooves = tuple(groove_from_data(item) for item in model.get("joint_grooves", ()) or ())
    return holes + grooves


def model_plan(model: dict, spec: Cabinet | None = None) -> DrillingPlan:
    """The drilling plan of an inspected cabinet: its own holes and those of the bound parts' joints (stage BP3)."""
    spec = spec if spec is not None else Cabinet.of(model["parameters"])
    return drilling_plan(spec, (model.get("placement") or {}).get("z", 0.0), model_extra(model))


def hole_signature(plan: DrillingPlan) -> str:
    """Stable text summary used to detect stale 3D holes (and grooves)."""
    import hashlib
    text = "|".join(f"{h.role}:{h.face}:{h.origin}:{h.direction}:{h.diameter}:{h.depth}:{h.counter_diameter}"
                    for h in plan.holes)
    if plan.grooves:
        text += "|" + "|".join(f"{g.role}:{g.face}:{g.low}:{g.high}" for g in plan.grooves)
    if plan.profiles:
        text += "|" + "|".join(f"{p.role}:{p.kind}:{p.face}:{p.edge}:{p.size}" for p in plan.profiles)
    return hashlib.sha256(text.encode()).hexdigest()[:16]
