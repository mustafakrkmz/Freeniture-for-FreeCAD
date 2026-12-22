"""Shared pure Python geometry; compatible with external Python and FreeCAD 3.11.

Axes: X width, Y depth (front face of the carcass at Y=0, fronts at Y<0), Z height.
Every size/position is written once as a FreeCAD expression (see expressions.py);
the numbers below are produced by evaluating exactly that text.
"""
from dataclasses import dataclass, fields, replace
from functools import lru_cache
import math
from operator import attrgetter
import re
import weakref
from typing import Any

from mobilya.i18n import language, tr
from .expressions import evaluate
from .operations import normalise_text as normalise_operations
from .hole_changes import normalise_text as normalise_hole_changes
from .board_shape import normalise_text as normalise_shape
from .formniture_link import normalise as normalise_design
from .overrides import KeySpec, by_role, native_lines, normalise
from .interior import CORNER_FITTINGS
from . import shelf_layout
from . import interior_tree
from . import bends as bend_rules
from .sliding import (
    DOOR_SYSTEMS, MAX_DOORS as MAX_SLIDING_DOORS, MAX_OVERLAP, MIN_DOORS as MIN_SLIDING_DOORS, MIN_OVERLAP,
    SLIDING_PULLS, SlidingSystem, door_width as sliding_door_width, overlap_of, system as sliding_system_of,
    tracks as sliding_tracks,
)
from .suppliers import native_text, system_from
from .connectors import OWN, normalise as own_connector_text, read as read_own_connector

DRAWER_SLIDE_CLEARANCE = 12.5   # side-mounted ball-bearing slide, per side
DRAWER_BOTTOM_CLEARANCE = 10
DRAWER_TOP_CLEARANCE = 30
DRAWER_REAR_CLEARANCE = 10
MIN_DRAWER_BOX_HEIGHT = 60
MIN_DRAWER_FRONT = 80.0       # November 2026: the lowest drawer front of its own height (mm)
STANDARD_SLIDE_LENGTHS = (250, 300, 350, 400, 450, 500, 550, 600)
CARCASS_BAND_THICKNESS = 0.8
FRONT_BAND_THICKNESS = 2.0
HUNG_FROM = 300.0                # a cabinet whose bottom is this high or higher hangs: the sides' bottom edges show
MAX_DOORS = 6
MIN_SLIDING_INSIDE = 250.0       # mm of inside depth that must stay behind a sliding door's double track
MAX_DRAWERS = 10
HINGE_SIDES = ("left", "right", "top")    # top: one door opening upwards (a lift-up flap, October 2026)
DRAWER_POSITIONS = ("bottom", "top")
# Drawers in the gaps between the shelves: gap g of bay b is written b*GAP_CODE + g (both from 1, gap 1 the lowest).
# A gap drawer is numbered after the at most MAX_DRAWERS drawers of its bay (``drawer_13``: gap 3), so the drawers of
# the drawer block and of other gaps never rename it.
GAP_CODE = 1000
# The door map (October 2026): a door over one or more gaps between the shelves, of one bay or of bays side by side.
# Its code: first bay·10⁶ + last bay·10⁴ + lowest gap·100 + highest gap (bays and gaps 1-based, gaps of the first bay);
# its number 10 + its lowest gap, like the drawers between the shelves (door_12, door_b2_11).
GAP_DOOR_BASE = 10
# A door of the map may be a pair (two leaves meeting in its middle, hinged on its outer edges): its code plus
# GAP_DOOR_PAIR; the right leaf is numbered GAP_PAIR_NUMBER after the left one (door_12 and door_52).
GAP_DOOR_PAIR = 100_000_000
GAP_PAIR_NUMBER = 40
MIN_PAIR_LEAF = 120.0          # mm: the narrowest leaf of a pair
DOOR_FITS = ("overlay", "inset")
DOOR_HINGE_SIDES = ("left", "right", "top", "bottom")
GAP_DRAWER_BASE = 10
INNER_DRAWER_SETBACK = 25.0     # a drawer behind doors: its front this far behind the carcass front (door, hinge arms)
GAP_DRAWER_ROLE = re.compile(r"drawer_(?:b(\d)_)?(\d+)(?:_.+)?")
# October 2026: how a drawer's bottom is held (nailed under the walls, in a groove, in a rabbet), a gap drawer's front
# inside the opening or over the carcass edges (as wide as the cabinet or its bay), and its depth (slide length).
DRAWER_BOTTOMS = ("nailed", "groove", "rabbet")
GAP_DRAWER_FRONTS = ("inset", "overlay")
# October 2026: a shelf with a drawer below and above it is no shelf any more: a fixed board jointed like the
# carcass (not on pins), or left out (the drawers keep their places).
DRAWER_SHELVES = ("fixed", "none")
DRAWER_BOTTOM_GROOVE_UP = 10.0  # the groove's lower edge above the bottom edge of the box walls
DRAWER_BOTTOM_GROOVE = 6.0      # groove depth in the walls (at most half the wall)
DRAWER_BOTTOM_RABBET = 8.0      # rabbet depth in the walls (at most half the wall)
SPACE_DRAWER_PARTS = {"face": "Drawer in {space}: front", "side_l": "Drawer in {space}: left side",
                      "side_r": "Drawer in {space}: right side", "front": "Drawer in {space}: inner front",
                      "back": "Drawer in {space}: back", "bottom": "Drawer in {space}: bottom"}
GAP_DRAWER_PARTS = {"face": "Drawer in gap {gap}: front", "side_l": "Drawer in gap {gap}: left side",
                    "side_r": "Drawer in gap {gap}: right side", "front": "Drawer in gap {gap}: inner front",
                    "back": "Drawer in gap {gap}: back", "bottom": "Drawer in gap {gap}: bottom"}
CONNECTORS = ("minifix", "confirmat", "dowel", "pocket", "angle", "cabineo")     # angle: açılı çektirme
# November 2026: "none": no connector at all (the carcass is joined some other way): nothing is drilled for the
# joints and no connector goes into the hardware. Kept apart from CONNECTORS (the connectors that drill holes).
NO_CONNECTOR = "none"
CONNECTOR_CHOICES = (*CONNECTORS, NO_CONNECTOR)
# November 2026: Lamello Cabineo (Lamello drilling system brochure EN, pp. 10–17 and the machining drawing pp. 32–33):
# a one-piece connector pressed into a pocket of three Ø15 holes in the jointed board's face at its end; its screw goes
# through the board's end into a hole in the other board's face. By type: (the screw's length = the depth of its hole,
# the hole's Ø, the thinnest other board at a corner, article numbers white and black (500 pieces)). Cabineo 8 M6 has a
# metric screw: into a hammered-in brass insert M6 in a Ø8 hole (12.3 mm for boards of 14–16 mm, 15.3 mm for 17–25);
# Cabineo X has an open housing and takes the Cabineo 8 or 12 screw (12 where the other board is 13 mm or more).
CABINEO_TYPES = {"8": (8.0, 5.0, 9.0, ("186310", "186340")), "12": (12.0, 5.0, 13.0, ("186320", "186330")),
                 "8_m6": (8.0, 8.0, 14.0, ("186315", "186345")), "x": (8.0, 5.0, 9.0, ("186360", "186365"))}
CABINEO_NAMES = {"8": "Cabineo 8", "12": "Cabineo 12", "8_m6": "Cabineo 8 M6 (threaded insert)", "x": "Cabineo X"}
CABINEO_COLOURS = {"white": "White", "black": "Black"}
# October 2026: the sizes of the connectors. Dowel: (Ø, length, depth in the face of the other board); minifix:
# (housing Ø, housing centre from the mating face, the thinnest board it takes).
DOWEL_SIZES = {"8x30": (8.0, 30.0, 12.0), "8x35": (8.0, 35.0, 12.0), "8x40": (8.0, 40.0, 15.0),
               "10x35": (10.0, 35.0, 12.0), "10x40": (10.0, 40.0, 15.0)}
MINIFIX_SIZES = {"15": (15.0, 34.0, 15.0), "15_24": (15.0, 24.0, 15.0), "12": (12.0, 24.0, 12.0)}
# November 2026: two-part angle connectors (açılı çektirme) by the maker's drawing. Each half is screwed to its board
# with two screws; the bolt in the middle pulls the halves together, nothing is drilled for it. (On the jointed board:
# the screws' spacing along the joint, their centres from the other board's face; on the other board: spacing, centres
# from the jointed board's face; Ø of the fitting's screw holes.)
ANGLE_TYPES = {"plastic": (24.6, 15.29, 22.0, 18.0, 3.7), "zamak": (24.1, 15.1, 24.2, 17.2, 3.8)}
ANGLE_TYPE_NAMES = {"plastic": "Plastic", "zamak": "Zamak (metal)"}
# What carries a shelf: pins (adjustable), Rafix connectors (locked, still movable by the 32 mm rows), hidden supports
# (steel rods in the side and the shelf's end, nothing shows) or jointed like the carcass (fixed). November 2026.
SHELF_SUPPORTS = ("pins", "rafix", "hidden", "fixed")
# November 2026: "none": the shelves get no holes and no supports (the workshop carries them its own way).
NO_SUPPORT = "none"
SHELF_SUPPORT_CHOICES = (*SHELF_SUPPORTS, NO_SUPPORT)
SHELF_SUPPORT_NAMES = {"pins": "Shelf pins", "rafix": "Rafix connectors", "hidden": "Hidden shelf supports",
                       "fixed": "Fixed (jointed)", "none": "No supports (no holes)"}
MAX_SHELF_PIN_STEPS = 6
# November 2026: the pin holes around each shelf, or rows the whole height of the sides (a full 32 mm system), from
# this far above the bottom to this far below the top (the hole centres, from the inner faces).
SHELF_PIN_LINES = ("shelves", "full")
PIN_LINE_RANGE = (10.0, 500.0)
# Fronts: how doors and drawer fronts sit on the carcass, and how a door is built.
DOOR_OVERLAYS = ("full", "half", "inset")
DOOR_STYLES = ("slab", "framed")
FRAME_GROOVE = 10.0             # groove depth in the stiles/rails = rail tongue and panel insert
FRAME_PANEL_CLEARANCE = 1.0     # the centre panel stops short of the groove bottom (each side)
MIN_FRAME_WALL = 3.0            # material left on each side of the panel groove
MIN_FRAME_PANEL = 50.0          # smallest visible centre panel of a framed door
MIN_FRAME_WIDTH = FRAME_GROOVE + 20     # narrowest stile or rail of a framed door
# How the stiles and rails of a framed (or glass) door meet: butt (the rails between the full-height stiles, on
# dowels) or mitre (all four full length, cut at 45° in the corners and glued).
FRAME_JOINTS = ("butt", "mitre")
HINGE_ANGLES = (95, 110, 165)
HINGE_END_RANGE = (60.0, 300.0)
SHELF_ARC_CLEARANCE = 2.0  # mm: a shelf set back behind a bent front edge stays this far off the arc
SHELF_MIN_DEPTH = 100.0  # mm: a shelf set back that far is refused
HINGE_PLATE_REACH = 25.0  # mm: a hinge's mounting plate reaches this far each side of its cup (November 2026)   # mm: the first and last hinge cup centre from the door ends (November 2026)
HANDLE_TYPES = ("bar", "knob", "profile", "push", "gola")      # gola: the handleless channel profile (October 2026)
# October 2026: where the handles of a cabinet go on their fronts: by the rule (a base door's at the top, a wall door's
# at the bottom, 1 m from the floor on a tall one), or all at the top, in the centre or at the bottom.
HANDLE_POSITIONS = ("auto", "top", "centre", "bottom")
EDGE_PROFILE_HEIGHT = 20.0      # aluminium edge-pull profile replacing the top of a front
# What carries the carcass when plinth_height > 0 (November 2026): a plinth (the sides reach the floor), legs (one
# model of ``legs.MODELS``) or legs behind a clip-on plinth. Older cabinets wrote "levellers": legs, the levelling foot.
BASE_TYPES = ("plinth", "legs", "plinth_legs")
BASE_NAMES = {"plinth": "Plinth", "legs": "Legs", "plinth_legs": "Legs behind a plinth"}
MAX_PLINTH_SUPPORTS = 6         # supports between the front and the back plinth of a wide cabinet
# Legs behind a clip-on plinth stand right behind it: the plinth's setback moves the legs too, at most this far.
MAX_CLIP_SETBACK = 100.0
OVERLAY_NAMES = {"full": "Full overlay", "half": "Half overlay", "inset": "Inset"}
HANDLE_NAMES = {"bar": "Bar handle", "knob": "Knob", "profile": "Edge profile", "push": "Push to open",
                "gola": "Gola profile (handleless)"}
FRAME_PART_WORDS = {"stile_l": "left stile", "stile_r": "right stile", "rail_b": "bottom rail", "rail_t": "top rail",
                    "panel": "centre panel"}
FRAME_PART_NAMES = {"stile_l": "Door {number} left stile", "stile_r": "Door {number} right stile",
                    "rail_b": "Door {number} bottom rail", "rail_t": "Door {number} top rail",
                    "panel": "Door {number} centre panel"}
# Stage C: bays, backs, corner units, fillers and worktops.
MAX_PARTITIONS = 4
MAX_BAY_DOORS = 2               # with partitions every bay has 0, 1 or 2 doors
MIN_BAY_WIDTH = 100.0           # clear width of a bay between its uprights
BACK_TYPES = ("surface", "groove", "rabbet", "none")
# November 2026: the back split into pieces for packing: none, every so many mm, at the partitions, or pieces of the
# sizes given (a shelf layout: "600 = ="); the cuts run across the width (pieces side by side) or across the height.
# A cut that does not fall on a partition (or a fixed shelf) is joined by a back joining profile as long as the cut.
BACK_SPLITS = ("none", "count", "every", "bays", "sizes")
MAX_BACK_PIECES = 10
BACK_SPLIT_AXES = ("width", "height")
MIN_BACK_PIECE = 100.0          # mm: the narrowest piece a split leaves
BACK_JOINT_SEAT = 5.0           # mm of a board each piece needs beside a cut to be nailed on it
BACK_PIECE_SHORTER = 1.0        # mm: each piece of a split back is cut this much shorter, at its cut edge(s), so the
                                # pieces go in side by side without forcing (the owner's rule, November 2026)
# November 2026: the back on the rear edges is the workshop's standard, nailed on (an overlay back).
BACK_NAMES = {"surface": "Nailed on (overlay)", "groove": "In a groove", "rabbet": "In a rabbet",
              "none": "Open (no back)"}
BACK_GROOVE_DEPTH = 8.0         # groove depth in the sides, bottom and top (the cabinet's back_groove_depth)
BACK_GROOVE_SETBACK = 18.0      # rear edge of the carcass to the back face of the grooved back (back_groove_setback)
BACK_RABBET_DEPTH = 8.0         # rabbet depth in the sides, bottom and top (back_rabbet_depth)
BACK_RABBET_SHARE = 0.6         # a rabbet takes at most this share of the board's thickness
BACK_GROOVE_RANGE = (3.0, 20.0)     # mm: a groove's depth the workshop may give
BACK_SETBACK_RANGE = (5.0, 150.0)   # mm: the groove from the rear edge
BACK_GROOVE_PLAY = 1.0          # the grooved back stops this short of each groove bottom
BACK_GROOVE_WIDTH_PLAY = 0.5    # the groove is this much wider than the back panel
MAX_GROOVED_BACK = 10.0         # thicker backs are screwed on
TOP_OVERHANG_RANGE = (0.0, 150.0)   # mm: the top reaching past the front or a side (a table-like top)
OVERHANG_SIDES = ("front", "left", "right")
BACK_SIZE_NAMES = {"back_groove_depth": "The groove's depth", "back_groove_setback": "The groove's distance from the rear",
                   "back_rabbet_depth": "The rabbet's depth"}
BACK_RAIL_HEIGHT = 100.0        # open back: a rail at the top back of every bay (stiffness, wall fixing)
# November 2026: what the carcass is. A cabinet is a box; a table, desk or bench is a top on two sides (or on legs
# under aprons) with no bottom; a bed is a box with no top, its mattress on the bottom, a headboard behind it.
BODY_TYPES = ("carcass", "table", "bed")
BODY_NAMES = {"carcass": "Cabinet (a box)", "table": "Table, desk or bench (no bottom)",
              "bed": "Bed (no top, a headboard)"}
RAIL_HEIGHT_RANGE = (20.0, 1200.0)  # mm: a back rail (a desk's modesty panel), a front rail (an apron, a footboard)
MAX_HEADBOARD = 1500.0          # mm above the bed
CLEAT_HEIGHT = 40.0             # L corner: shelf cleat along the second back, under each shelf
CORNER_TYPES = ("none", "l_shape", "blind")
CORNER_NAMES = {"none": "Straight cabinet", "l_shape": "L-shaped corner", "blind": "Blind corner"}
CORNER_SIDES = ("left", "right")
MIN_FRONT = 100.0               # narrowest door a corner unit leaves
FILLER_RANGE = (10.0, 300.0)    # wall/ceiling filler strip width; wider gaps get a cabinet
WORKTOP_RANGE = (10.0, 80.0)
MAX_WORKTOP_OVERHANG = 100.0
# Worktop cut-outs: (width, depth) of common sinks and hobs (check the appliance's template).
CUTOUT_TYPES = ("none", "sink", "hob")
CUTOUT_NAMES = {"none": "No cut-out", "sink": "Sink", "hob": "Hob"}
CUTOUT_SIZES = {"sink": ((560.0, 460.0), (760.0, 460.0), (860.0, 480.0)),
                "hob": ((560.0, 490.0), (750.0, 490.0))}
MIN_CUTOUT_EDGE = 50.0          # cut-out to the front and back edge of the worktop
MIN_CUTOUT = 100.0              # smallest cut-out side
MAX_CUTOUT_WIDTH = 3880.0       # a worktop slab (layout.MAX_WORKTOP_LENGTH) less 100 mm to a joint at each end
# What hangs under the worktop surface in a cut-out (the appliance stand-ins use the same sizes).
CUTOUT_BODY = {"sink": 180.0, "hob": 50.0}
# November 2026: the shape of a cut-out: a rectangle (as before), round (a circle: its depth is its width) or an ellipse
# (width x depth). A curved one lies in the same box as the rectangle would (``cutout_outline``): every check that
# keeps the cut-out off an edge, a joint or a partition measures that box.
CUTOUT_SHAPES = ("rect", "round", "ellipse")
CUTOUT_SHAPE_NAMES = {"rect": "Rectangle", "round": "Round", "ellipse": "Ellipse"}
CUTOUT_SHAPE_SIZES = {("sink", "round"): ((450.0, 450.0), (500.0, 500.0)),
                      ("sink", "ellipse"): ((560.0, 440.0), (620.0, 480.0)),
                      ("hob", "round"): ((480.0, 480.0),)}
MAX_CUTOUT_ASPECT = 4.0         # an ellipse at most four times as wide as deep (or the other way round): a cutter's
                                # radius stays inside its tightest curve
# A cut-out whose sink or hob reaches below the worktop replaces the top by a front and a back rail.
TOP_RAIL = 100.0                # depth of a flat rail, height of an upright one
MIN_TOP_RAIL = 40.0             # narrowest flat rail; with less room the rail stands on edge
TOP_RAIL_CLEARANCE = 5.0        # flat rail to the cut-out edge; a rail below the appliance to its underside
TOP_RAIL_ROLES = ("top_rail_front", "top_rail_back")
# Stage K (kitchen): appliance slots in a run, appliance niches, appliances in the worktop.
UNIT_TYPES = ("cabinet", "gap")
UNIT_NAMES = {"cabinet": "Cabinet", "gap": "Appliance slot"}
NICHE_FRONTS = ("open", "door")
NICHE_FRONT_NAMES = {"open": "Open (the appliance's own front shows)", "door": "Behind a furniture door"}
MAX_NICHES = 2
MIN_NICHE = 100.0               # smallest niche height
MIN_NICHE_ZONE = 40.0           # a zone below or above the niches is at least this high inside (or not there)
NICHE_VENT_GAP = 50.0           # niche boards stop this short of the back: an air duct behind the appliance
NICHE_ROLES = ("niche_floor", "niche_shelf", "niche_top", "niche_blind", "back_upper")
APPLIANCE_FRONT = "appliance_front"
# Stage K+ (kitchen follow-ups): decor end panels on the visible ends of a run and over the back of an island or
# peninsula; worktops reaching beyond the back (the seating side) and beyond a decor end panel.
END_PANEL_ROLES = ("end_panel_left", "end_panel_right", "end_panel_back")
MAX_BACK_OVERHANG = 600.0       # seating side of an island or peninsula (knee room); over 300 mm needs supports
MAX_END_OVERHANG = 300.0        # beyond a decor end panel (a seat at the end of an island)
END_PANEL_THICKNESS_RANGE = (6.0, 60.0)    # November 2026: a decor panel of its own thickness (0 = the door board)
DUCT_CLEARANCE = 10.0           # a hood's duct hole is this much wider than the duct
MIN_DUCT_EDGE = 20.0            # board left round the duct hole

# Stage O1: per-part exceptions (see overrides.py). Every board takes the panel keys; shelves, doors and the fronts
# with a handle take their own on top. A key names one thing a carpenter changes after the rule.
GLASS_THICKNESS = 4.0           # the pane of a glass door, held in the groove of its stiles and rails
SHELF_CLEARANCE = 20.0          # a moved shelf keeps this much room to the boards below and above it
FACE_HANDLE_EDGE = 20.0         # a moved drawer handle stays this far from the top and bottom of its front
SHELF_STEP = 32.0               # shelves on pins move along their 32 mm pin row
# Quality round (October 2026): a shelf on pins goes in between two sides that are never exactly parallel, so it is
# sawn short of the clear width; it stands back from the front (the heads of the door handle screws pass in front of
# it) and stops short of the back. Fixed shelves are jointed and keep the full clear width and depth.
SHELF_PLAY = 1.0                # mm short of each upright
SHELF_FRONT_SETBACK = 5.0       # mm behind the carcass front edge (before October 2026; now the shelf inset, 0)
SHELF_BACK_PLAY = 5.0           # mm short of the back (or of the rear edge of an open carcass)
# October 2026: every shelf of a cabinet can stand back from the front (its inset), one shelf by an exception, and a
# partition back from the sides' front edges; the shelves beside a partition can follow it ("align the shelves").
INSET_STEP = 5.0                # the ▲/▼ step of an inset (any value can be typed)
MIN_INSET_DEPTH = 100.0         # a shelf or partition moved in keeps at least this much depth
PART_HANDLES = ("bar", "knob", "none")
PART_DOOR_STYLES = ("slab", "framed", "glass")
GRAINS = ("length", "width", "none")
SHELF_ROLE = re.compile(r"shelf_(?:\d+|b\d_\d+)")
PARTITION_ROLE = re.compile(r"partition_\d+")
# November 2026 (interior layout, stage 4): a door over spaces of a split (door_s_b1g2_1, door_s_b1g2_1_2to3,
# the right leaf of a pair …_r) and a drawer in a space (drawer_s_b1g2_1_2_face …); see interior_tree.Front.
_SPACE_DOOR = r"s_b\d+g\d+(?:_\d+)+(?:to\d+)?(?:_r)?"
DOOR_ROLE = re.compile(rf"door_(?:\d+|b\d_\d+|{_SPACE_DOOR})")
FRONT_ROLE = re.compile(r"drawer_(?:b\d_)?\d+_face|drawer_s_b\d+g\d+(?:_\d+)+_face|appliance_front")
FRAME_ROLE = re.compile(rf"(door_(?:\d+|b\d_\d+|{_SPACE_DOOR}))_(?:stile_l|stile_r|rail_b|rail_t|panel)")
PANEL_KEYS = {spec.key: spec for spec in (
    KeySpec("material", "text"), KeySpec("band_long", "int", low=0, high=2), KeySpec("band_short", "int", low=0, high=2),
    KeySpec("band", "text"), KeySpec("band_thickness", "length", low=0.1, high=10),     # the edge band (its code)
    # November 2026 (smart banding): where a single banded edge across X or Z sits (the left/right, bottom/top one)
    KeySpec("band_x_end", "choice", ("min", "max")), KeySpec("band_z_end", "choice", ("min", "max")),
    KeySpec("flip_holes", "flag"),        # October 2026: its cam lock housings / pocket holes on the other face
    KeySpec("connector", "choice", (*CONNECTOR_CHOICES, OWN)),     # … and the connector of its own joints
    KeySpec("name", "text"),                                # the part's own name (cut list, labels, drawings, tree)
    KeySpec("grain", "choice", GRAINS), KeySpec("ops", "spec", parser=normalise_operations),
    KeySpec("holes", "spec", parser=normalise_hole_changes),        # November 2026: a rule's holes changed
    KeySpec("shape", "spec", parser=normalise_shape))}              # … and its own shape (``board_shape``)
SHELF_KEYS = {spec.key: spec for spec in (
    KeySpec("deleted", "flag"), KeySpec("support", "choice", SHELF_SUPPORT_CHOICES),
    KeySpec("height", "length", low=0, high=10000), KeySpec("rows", "int", low=-100, high=100),
    KeySpec("inset", "length", low=0, high=3000))}
PARTITION_KEYS = {spec.key: spec for spec in (KeySpec("inset", "length", low=0, high=3000), KeySpec("shelves", "flag"))}
DRAWER_KEYS = {spec.key: spec for spec in (KeySpec("bottom", "choice", DRAWER_BOTTOMS),
                                           KeySpec("depth", "length", low=100, high=2000),  # November 2026: all
                                           KeySpec("box", "length", low=40, high=2000))}    # its box's wall height
GAP_DRAWER_KEYS = {"front": KeySpec("front", "choice", GAP_DRAWER_FRONTS)}
HANDLE_KEYS = {spec.key: spec for spec in (
    KeySpec("handle", "choice", PART_HANDLES), KeySpec("handle_offset", "length", low=-3000, high=3000),
    # October 2026: one handle aligned on its front, its own bar (hole spacing), and how far its holes stay from the
    # opening edge of a door (handle_edge) and from the top or bottom edge (handle_end, the nearest hole).
    KeySpec("handle_align", "choice", HANDLE_POSITIONS), KeySpec("handle_spacing", "int", low=64, high=1216),
    KeySpec("handle_edge", "length", low=10, high=1500), KeySpec("handle_end", "length", low=10, high=1500))}
DOOR_KEYS = {**HANDLE_KEYS, **{spec.key: spec for spec in (
    KeySpec("hinge_side", "choice", DOOR_HINGE_SIDES), KeySpec("style", "choice", PART_DOOR_STYLES),
    KeySpec("fit", "choice", DOOR_FITS),
    KeySpec("deleted", "flag"), KeySpec("hinges", "int", low=2, high=8),
    KeySpec("frame", "length", low=10, high=300), KeySpec("joint", "choice", FRAME_JOINTS),
    KeySpec("hinge_angle", "choice", HINGE_ANGLES), KeySpec("hinge_system", "text"))}}
# November 2026: a Formniture design milled into a door or a drawer front (``formniture_link``).
DESIGN_KEYS = {"design": KeySpec("design", "spec", parser=normalise_design)}
# Production rules (domain.production_rules) write their values into a layer of their own, under the parts' own
# settings: a door's number of hinges, the least number of connectors along a jointed board.
RULE_KEYS = {"hinges": KeySpec("hinges", "int", low=2, high=8), "connectors": KeySpec("connectors", "int", low=2,
                                                                                         high=12)}


def rule_keys(role: str) -> dict[str, KeySpec]:
    return {"hinges": RULE_KEYS["hinges"]} if DOOR_ROLE.fullmatch(role) else {"connectors": RULE_KEYS["connectors"]}
# The top sits between the sides (the rule) or over them, on their top edges (an exception of the top board).
# The top between the sides, over both, or (November 2026) over one side only: the other side reaches the top and the
# top's end butts against it. The bottom the same way: between the sides, under both, or under one side only.
TOP_MOUNTS = ("inside", "over", "over_left", "over_right")
BOTTOM_MOUNTS = ("inside", "under", "under_left", "under_right")
TOP_KEYS = {spec.key: spec for spec in (KeySpec("mount", "choice", TOP_MOUNTS),)}
EXCLUSIVE_KEYS = (("height", "rows"),)      # a shelf moves by pin rows or to a height, not both
# November 2026: a board of the carcass, a shelf, a partition or a board of a split in a thickness of its own (a 25 mm
# top in an 18 mm cabinet). It keeps its outer face (a side its outside, the top its top, the bottom and a shelf their
# underside; a partition and an upright their centre); the boards that meet it get shorter or longer by as much, so the
# cabinet's outer size stays.
THICK_ROLE = re.compile(r"left|right|top|bottom|partition_\d+|shelf_(?:\d+|b\d_\d+)|upright_b\d+g\d+(?:_\d+)*_\d+"
                        r"|ishelf_b\d+g\d+(?:_\d+)*_\d+")
THICKNESS_KEYS = {"thickness": KeySpec("thickness", "length", low=6, high=60)}
THICKNESS_KEEPS = {"left": "min", "right": "max", "top": "max", "bottom": "min"}      # else: shelves min, boards mid
THICKNESS_FOLLOW = 2.0          # mm: a board this close to the old face (a shelf's play) follows it
THICKNESS_GROUPS = ("carcass", "shelf", "back", "plinth")       # the boards that follow; others must stay clear
THICKNESS_MIN_LENGTH = 20.0     # mm a board that follows keeps at least
THICKNESS_RUNNER_GAP = 20.0     # mm: a drawer this close to a side runs on it
LEAF_KEYS = ("hinge_side", "style", "deleted", "frame", "joint", "fit")


def override_keys(role: str) -> dict[str, KeySpec]:
    """The exception keys a part takes, by its role (the pattern of a role never changes with the rules)."""
    keys = dict(PANEL_KEYS)
    if SHELF_ROLE.fullmatch(role):
        keys.update(SHELF_KEYS)
    elif DOOR_ROLE.fullmatch(role):
        keys.update(DOOR_KEYS)
        keys.update(DESIGN_KEYS)
    elif FRONT_ROLE.fullmatch(role):
        keys.update(HANDLE_KEYS)
        if role.startswith("drawer_"):
            keys.update(DRAWER_KEYS)
            keys.update(DESIGN_KEYS)
            gap = GAP_DRAWER_ROLE.fullmatch(role)
            if gap is None or int(gap.group(2)) > GAP_DRAWER_BASE:     # between the shelves, or in a space
                keys.update(GAP_DRAWER_KEYS)
    elif role == "top":
        keys.update(TOP_KEYS)
    elif PARTITION_ROLE.fullmatch(role):
        keys.update(PARTITION_KEYS)
    if THICK_ROLE.fullmatch(role):
        keys.update(THICKNESS_KEYS)
    return keys

# Spec field -> (native FreeCAD property on the parameter object, kind).
PARAMETERS = {
    "width": ("Width", "length"),
    "height": ("Height", "length"),
    "depth": ("Depth", "length"),
    "panel_thickness": ("PanelThickness", "length"),
    "back_thickness": ("BackThickness", "length"),
    "shelf_count": ("ShelfCount", "int"),
    "material": ("PanelMaterial", "str"),
    "back_material": ("BackPanelMaterial", "str"),
    "plinth_height": ("PlinthHeight", "length"),
    "plinth_setback": ("PlinthSetback", "length"),
    "base_type": ("BaseType", "str"),
    "leg_model": ("LegModel", "str"),
    "leg_top": ("LegTop", "length"),
    "leg_bottom": ("LegBottom", "length"),
    "leg_colour": ("LegColour", "str"),
    "leg_accent": ("LegAccent", "str"),
    "leg_inset": ("LegInset", "length"),
    "leg_edge": ("LegEdge", "length"),
    "leg_rods": ("LegRods", "int"),
    "plinth_back": ("PlinthBack", "bool"),
    "plinth_back_setback": ("PlinthBackSetback", "length"),
    "plinth_supports": ("PlinthSupports", "int"),
    "plinth_support_positions": ("PlinthSupportPositions", "list"),
    "door_count": ("DoorCount", "int"),
    "hinge_side": ("HingeSide", "str"),
    "hinge_angle": ("HingeAngle", "int"),
    "hinge_end": ("HingeEnd", "length"),
    "door_overlay": ("DoorOverlay", "str"),
    "door_style": ("DoorStyle", "str"),
    "frame_width": ("FrameWidth", "length"),
    "frame_panel_thickness": ("FramePanelThickness", "length"),
    "frame_joint": ("FrameJoint", "str"),
    "front_gap": ("FrontGap", "length"),
    "front_thickness": ("FrontThickness", "length"),
    "front_material": ("FrontMaterial", "str"),
    "drawer_count": ("DrawerCount", "int"),
    "drawer_height": ("DrawerHeight", "length"),
    "drawer_heights": ("DrawerHeights", "list"),
    "drawer_position": ("DrawerPosition", "str"),
    "drawer_box_thickness": ("DrawerBoxThickness", "length"),
    "drawer_slide_length": ("DrawerSlideSetting", "length"),
    "drawer_bottom": ("DrawerBottom", "str"),
    "gap_drawer_front": ("GapDrawerFront", "str"),
    "drawer_shelves": ("DrawerShelves", "str"),
    "gap_drawer_depth": ("GapDrawerDepth", "length"),
    "connector": ("Connector", "str"),
    "dowel_size": ("DowelSize", "str"),
    "minifix_size": ("MinifixSize", "str"),
    "angle_type": ("AngleType", "str"),
    "cabineo_type": ("CabineoType", "str"),
    "cabineo_colour": ("CabineoColour", "str"),
    "shelf_support": ("ShelfSupport", "str"),
    "shelf_pin_steps": ("ShelfPinSteps", "int"),
    "shelf_pin_line": ("ShelfPinLine", "str"),
    "pin_line_bottom": ("PinLineBottom", "length"),
    "pin_line_top": ("PinLineTop", "length"),
    "shelf_inset": ("ShelfInset", "length"),
    "door_system": ("DoorSystem", "str"),
    "sliding_system": ("SlidingSystem", "str"),
    "sliding_overlap": ("SlidingOverlap", "length"),
    "sliding_pull": ("SlidingPull", "str"),
    "sliding_soft_close": ("SlidingSoftClose", "bool"),
    "sliding_maker": ("SlidingMaker", "system"),
    "gap_fittings": ("GapFittings", "texts"),
    "corner_fitting": ("CornerFitting", "str"),
    "front_design": ("FrontDesign", "str"),
    "top_mount": ("TopMount", "str"),
    "top_front_overhang": ("TopFrontOverhang", "length"),
    "top_back_overhang": ("TopBackOverhang", "length"),
    "body": ("Body", "str"),
    "back_rail_height": ("BackRailHeight", "length"),
    "front_rail_height": ("FrontRailHeight", "length"),
    "headboard_height": ("HeadboardHeight", "length"),
    "top_left_overhang": ("TopLeftOverhang", "length"),
    "top_right_overhang": ("TopRightOverhang", "length"),
    "bottom_mount": ("BottomMount", "str"),
    "bottom_front_overhang": ("BottomFrontOverhang", "length"),
    "bottom_left_overhang": ("BottomLeftOverhang", "length"),
    "bottom_right_overhang": ("BottomRightOverhang", "length"),
    "handle_type": ("HandleType", "str"),
    "handle_spacing": ("HandleSpacing", "length"),
    "handle_position": ("HandlePosition", "str"),
    "handle_model": ("HandleModel", "str"),
    "handle_finish": ("HandleFinish", "str"),
    "drawer_handles": ("DrawerHandles", "str"),
    "drawer_handle_model": ("DrawerHandleModel", "str"),
    "drawer_handle_spacing": ("DrawerHandleSpacing", "length"),
    "drawer_handle_position": ("DrawerHandlePosition", "str"),
    "drawer_handle_finish": ("DrawerHandleFinish", "str"),
    "model_holes": ("ModelHoles", "bool"),
    "partition_count": ("PartitionCount", "int"),
    "bay_widths": ("BayWidths", "list"),
    "bay_shelves": ("BayShelves", "list"),
    "shelf_layouts": ("ShelfLayouts", "texts"),
    "splits": ("Splits", "texts"),
    "fixed_shelves": ("FixedShelves", "texts"),
    "space_doors": ("SpaceDoors", "texts"),
    "space_drawers": ("SpaceDrawers", "texts"),
    "bends": ("Bends", "texts"),
    "kerf_width": ("KerfWidth", "length"),
    "kerf_pitch": ("KerfPitch", "length"),
    "kerf_skin": ("KerfSkin", "length"),
    "drawer_bays": ("DrawerBays", "list"),
    "gap_drawers": ("GapDrawers", "list"),
    "gap_doors": ("GapDoors", "list"),
    "back_type": ("BackType", "str"),
    "back_split": ("BackSplit", "str"),
    "back_split_count": ("BackSplitCount", "int"),
    "back_split_every": ("BackSplitEvery", "length"),
    "back_split_axis": ("BackSplitAxis", "str"),
    "back_split_sizes": ("BackSplitSizes", "str"),
    "back_groove_setback": ("BackGrooveSetback", "length"),
    "back_groove_depth": ("BackGrooveDepth", "length"),
    "back_rabbet_depth": ("BackRabbetDepth", "length"),
    "corner_type": ("CornerType", "str"),
    "corner_side": ("CornerSide", "str"),
    "corner_width": ("CornerWidth", "length"),
    "blind_width": ("BlindWidth", "length"),
    "corner_filler": ("CornerFiller", "length"),
    "corner_cleats": ("CornerCleats", "bool"),
    "filler_left": ("FillerLeft", "length"),
    "filler_right": ("FillerRight", "length"),
    "filler_top": ("FillerTop", "length"),
    "worktop_thickness": ("WorktopThickness", "length"),
    "worktop_overhang": ("WorktopOverhang", "length"),
    "worktop_material": ("WorktopMaterial", "str"),
    "cutout": ("Cutout", "str"),
    "cutout_width": ("CutoutWidth", "length"),
    "cutout_depth": ("CutoutDepth", "length"),
    "cutout_position": ("CutoutPosition", "length"),
    "cutout_shape": ("CutoutShape", "str"),         # November 2026: rect | round | ellipse
    "unit_type": ("UnitType", "str"),
    "appliance": ("Appliance", "str"),
    "appliance_size": ("ApplianceSize", "list"),
    "niche_heights": ("NicheHeights", "list"),
    "niche_bottom": ("NicheBottom", "length"),
    "niche_front": ("NicheFront", "str"),
    "niche_split": ("NicheSplit", "length"),
    "niche_appliances": ("NicheAppliances", "str"),
    "cutout_appliance": ("CutoutAppliance", "str"),
    "end_panel_left": ("EndPanelLeft", "bool"),
    "end_panel_right": ("EndPanelRight", "bool"),
    "end_panel_back": ("EndPanelBack", "bool"),
    "end_panel_thickness": ("EndPanelThickness", "length"),     # November 2026: 0 = the door board
    "worktop_back_overhang": ("WorktopBackOverhang", "length"),
    "worktop_end_overhang": ("WorktopEndOverhang", "length"),
    "duct_diameter": ("DuctDiameter", "length"),
    "overrides": ("Overrides", "overrides"),     # stage O1: one "role/key=value" line per exception
    # Production rules: the values a rule set gave (under the parts' own settings) and which set, which version.
    "rule_values": ("RuleValues", "overrides"),
    "rule_set": ("RuleSet", "str"),
    # Stage F: a copy of the supplier system (JSON text; "" = Freeniture's generic hardware).
    "hinge_system": ("HingeSystem", "system"),
    "runner_system": ("RunnerSystem", "system"),
    # November 2026: a metal drawer box (a runner system with metal sides): its height, load and colour.
    "box_height": ("BoxHeight", "str"),
    "box_load": ("BoxLoad", "int"),
    "box_colour": ("BoxColour", "str"),
    # October 2026: a copy of the hole template of the carcass joints (JSON text; "" = the cabinets' own rule).
    "hole_template": ("HoleTemplate", "str"),
    # October 2026: a copy of the workshop's own connector (JSON text; "" = none), domain/connectors.py.
    "own_connector": ("OwnConnector", "str"),
}
# Resolved values the generator chooses; stored natively so FCStd recomputes alone.
DERIVED_PARAMETERS = ("DrawerSlideLength",)
NUMERIC_KINDS = ("length", "int")
EXPRESSION_NAMES = tuple(prop for prop, kind in PARAMETERS.values() if kind in NUMERIC_KINDS) + DERIVED_PARAMETERS
LIST_SEPARATOR = ";"


def group_names() -> dict[str, str]:
    return {"carcass": tr("Carcass"), "back": tr("Back panel"), "shelf": tr("Shelf"), "plinth": tr("Plinth"),
            "front": tr("Door/drawer front"), "drawer": tr("Drawer box"), "filler": tr("Filler"),
            "end_panel": tr("Decor panel")}


def base_name(key: str) -> str:
    return tr(BASE_NAMES[key])


def overlay_name(key: str) -> str:
    return tr(OVERLAY_NAMES[key])


def handle_name(key: str) -> str:
    return tr(HANDLE_NAMES[key])


def shelf_support_name(key: str) -> str:
    return tr(SHELF_SUPPORT_NAMES[key])


def back_name(key: str) -> str:
    return tr(BACK_NAMES[key])


def corner_name(key: str) -> str:
    return tr(CORNER_NAMES[key])


def cutout_name(key: str) -> str:
    return tr(CUTOUT_NAMES[key])


def cutout_shape_name(key: str) -> str:
    return tr(CUTOUT_SHAPE_NAMES.get(key, CUTOUT_SHAPE_NAMES["rect"]))


def cutout_kind_name(kind: str, shape: str = "rect") -> str:
    """November 2026: "Sink", or with a curved shape "Round sink", "Ellipse sink" (notes, cut list, machining)."""
    if shape == "rect" or shape not in CUTOUT_SHAPES:
        return cutout_name(kind)
    return tr("{shape} {kind}", shape=cutout_shape_name(shape), kind=cutout_name(kind).lower())


def cutout_sizes(kind: str, shape: str = "rect") -> tuple[tuple[float, float], ...]:
    """November 2026: the common (width, depth) of a sink or hob cut-out of this shape (a round one: its diameter
    twice)."""
    if shape == "rect":
        return CUTOUT_SIZES.get(kind, ())
    return CUTOUT_SHAPE_SIZES.get((kind, shape), ())


def ellipse_points(cx: float, cy: float, rx: float, ry: float, inset: float = 0.0,
                   tolerance: float = 0.05) -> list[tuple[float, float]]:
    """November 2026: a round or elliptic cut-out as a closed polygon, anticlockwise from its point on +X (the last
    point is not repeated): the ellipse with the semi-axes ``rx``, ``ry`` about (cx, cy), or with ``inset`` > 0 the
    path a cutter of that radius runs inside it (each point moved along the ellipse's normal). No chord strays more
    than ``tolerance`` mm from the curve; the count is a multiple of four (symmetric)."""
    import math
    big = max(rx, ry, 1e-6)
    step = math.sqrt(8.0 * max(tolerance, 1e-4) / big)          # sagitta ~ max(rx, ry) * dt^2 / 8
    count = max(16, 4 * math.ceil(2 * math.pi / step / 4))
    points = []
    for k in range(count):
        t = 2 * math.pi * k / count
        c, s = math.cos(t), math.sin(t)
        x, y = rx * c, ry * s
        if inset:
            nx, ny = ry * c, rx * s                          # the outward normal (not of unit length)
            length = math.hypot(nx, ny) or 1.0
            x, y = x - inset * nx / length, y - inset * ny / length
        points.append((round(cx + x, 4) + 0.0, round(cy + y, 4) + 0.0))
    return points


def unit_name(key: str) -> str:
    return tr(UNIT_NAMES[key])


def niche_front_name(key: str) -> str:
    return tr(NICHE_FRONT_NAMES[key])


def appliance_keys(text: str) -> tuple[str, ...]:
    """``"oven_60;microwave_38"`` -> ``("oven_60", "microwave_38")``."""
    return tuple(key.strip() for key in (text or "").split(LIST_SEPARATOR))


def _mm(value: float) -> str:
    # Not ``:g``: six significant digits turn 1064.667 into 1064.67, and the part then misses its place by 0.003 mm
    # (a back split at the partitions of a cabinet over a metre wide was refused).
    text = f"{round(value, 6):.6f}".rstrip("0").rstrip(".")
    return f"{'0' if text in ('', '-0') else text} mm"


def _plus(expression: str, *terms: str) -> str:
    """``expression + term …``, leaving out empty terms (no ``+ 0 mm`` noise in the native model)."""
    return " + ".join(t for t in (expression, *terms) if t)


def _minus(expression: str, *terms: str) -> str:
    return " - ".join([expression, *(t for t in terms if t)])


def list_text(values: tuple) -> str:
    """A bay list as the native string property stores it: ``600;400``."""
    # Whole numbers in full: a door-map code (7 digits) must not become 1.0101e+06.
    return LIST_SEPARATOR.join(str(int(v)) if float(v).is_integer() else f"{v:g}" for v in values)


def _fixed_shelves(value: object) -> tuple[str, ...]:
    """November 2026: ``Cabinet.fixed_shelves``: shelf roles (a bay's or an intermediate one), sorted, each once."""
    if value is None or value == "":
        return ()
    items = value.split(LIST_SEPARATOR) if isinstance(value, str) else value
    if not isinstance(items, (list, tuple)):
        raise ValueError(tr("The shelves kept fixed are a list of shelf roles."))
    roles = {str(item).strip() for item in items if str(item).strip()}
    for role in roles:
        if not (SHELF_ROLE.fullmatch(role) or interior_tree.ISHELF_ROLE.fullmatch(role)):
            raise ValueError(tr("{role} is not a shelf; only shelves are kept fixed.", role=role))
    return tuple(sorted(roles))


def parse_list(value: object) -> tuple:
    """``"600;400"``, ``[600, 400]`` or ``()`` -> ``(600, 400)``; whole numbers become int."""
    if value is None:
        return ()
    if isinstance(value, str):
        items = [v.strip().replace(",", ".") for v in value.split(LIST_SEPARATOR) if v.strip()]
        try:
            numbers = [float(v) for v in items]
        except ValueError as exc:
            raise ValueError(tr("A bay list must be numbers separated by ';'.")) from exc
    elif isinstance(value, (list, tuple)):
        numbers = list(value)
    else:
        raise ValueError(tr("A bay list must be numbers separated by ';'."))
    result = []
    for number in numbers:
        if isinstance(number, bool) or not isinstance(number, (int, float)) or not math.isfinite(number):
            raise ValueError(tr("A bay list must be numbers separated by ';'."))
        result.append(int(number) if float(number).is_integer() else float(number))
    return tuple(result)


def gap_door_span(code: int) -> tuple[int, int, int, int]:
    """(first bay, last bay, lowest gap, highest gap) of a door of the map (bays 0-based, gaps 1-based)."""
    code %= GAP_DOOR_PAIR
    return code // 1_000_000 - 1, code // 10_000 % 100 - 1, code // 100 % 100, code % 100


@dataclass(frozen=True)
class DoorLeaf:
    """One door as the user sees it: a slab, or the outline of a framed door's stiles and rails."""
    number: int                             # door number within its bay (the whole front without partitions)
    role: str                               # "door_<n>" / "door_b<bay>_<n>"; the slab part's role, the frame parts' prefix
    position: tuple[float, float, float]
    size: tuple[float, float, float]        # width (along `axis`), thickness, height (Z)
    hinge_side: str
    framed: bool
    bay: int = 0
    axis: str = "X"                         # the door's width runs along X; "Y" for the second door of an L corner
    bifold: bool = False                    # hinged to the neighbouring door, not to the carcass
    niche: bool = False                     # covers an appliance niche (hinged on the carcass sides)
    index: int = 0                          # 0-based place among the doors of its bay (from the left)
    label: str = ""                         # display name: "Door 2", "Door 1 (Bay 3)"
    glass: bool = False                     # framed with a glass pane instead of a board centre panel (O1)
    frame: float = 0.0                      # its own stile and rail width (0: the cabinet's frame width)
    joint: str = ""                         # its own frame joint, butt | mitre ("": the cabinet's)
    span: tuple = ()                        # a door of the door map: (first bay, last bay, lowest gap, highest gap)
    space: str = ""                         # a door over spaces of a split: its front text ("B1G2.1.2-3")
    fit: str = ""                           # a door of the door map: overlay | inset ("": the cabinet's front fit)
    pair: int = 0                           # a door of the map in a pair: 1 the left leaf, 2 the right one (0: alone)
    track: str = ""                         # a sliding door: the channel it runs in, front | rear ("": hinged)

    @property
    def title(self) -> str:
        return self.label or tr("Door {number}", number=self.number)

    def part_roles(self) -> tuple[str, ...]:
        if not self.framed:
            return (self.role,)
        names = ("stile_l", "stile_r", "rail_b", "rail_t") + (() if self.glass else ("panel",))
        return tuple(f"{self.role}_{name}" for name in names)

    def stile(self, side: str) -> str:
        """The part carrying holes on the given vertical edge."""
        if not self.framed:
            return self.role
        return {"left": f"{self.role}_stile_l", "right": f"{self.role}_stile_r", "top": f"{self.role}_rail_t",
                "bottom": f"{self.role}_rail_b"}[side]

    @property
    def flap(self) -> bool:
        """Hinged at its top or bottom edge (a flap up or down)."""
        return self.hinge_side in ("top", "bottom")


@dataclass(frozen=True)
class CabinetPart:
    name: str
    role: str
    size: tuple[float, float, float]
    position: tuple[float, float, float]
    size_expressions: tuple[str, str, str]
    position_expressions: tuple[str, str, str]
    thickness_axis: str
    material: str
    display_name: str = ""
    group: str = "carcass"
    # (axis along which a banded edge runs, number of such edges)
    band_edges: tuple[tuple[str, int], ...] = ()
    band_thickness: float = 0.0
    grain_axis: str = ""
    bay: int = -1                           # bay of a shelf/divider/front/drawer part; -1 = the carcass
    # End of the X axis carrying a single banded edge that runs along Y or Z ("min" unless mirrored).
    band_x_end: str = "min"
    band_code: str = ""                     # the board's own edge band (``services.edge_bands``); "" = the default
    # End of the Z axis carrying a single banded edge that runs along X or Y: the top ("max"), or the bottom ("min") of
    # a hung cabinet's side under a top lying over it.
    band_z_end: str = "max"
    # November 2026: edges the rule would band but a profile of the part's own takes the band off: (axis, "min"|"max")
    band_off: tuple[tuple[str, str], ...] = ()
    # November 2026: a board's own shape (``board_shape``): its outline, ((u, v, bulge), …) along its length and width
    # from its S1L1 corner; () for the rectangle. The rectangle stays its blank (cut list, saw, nesting).
    shape: tuple = ()
    # November 2026: a board bent round an edge of the cabinet (``bends.PartBend``s): its box is the straight part;
    # the arc and the run past it stand at one or both of its ends.
    bends: tuple = ()
    # November 2026: a lining of flexible board inside an arc (``bends.ArcPiece``): its box holds the quarter ring.
    arc: Any = None
    # November 2026: a part bought rather than cut (the metal side of a metal drawer box): drawn, never in the cut
    # list, the saw plan or the CNC programs.
    bought: str = ""

    def face_outline(self, view: Any) -> tuple:
        """The outline of a large face as a face view sees it (a router follows it, arcs within 0.05 mm),
        anticlockwise; () for a rectangle or an edge."""
        if not self.shape or view.face[0] != self.thickness_axis:
            return ()
        from .board_shape import chord_polygon, local
        u_index, v_index = "XYZ".index(view.u_axis), "XYZ".index(view.v_axis)
        points = []
        for u, v in chord_polygon(self.shape):
            point = local(u, v, self.size, self.thickness_axis)
            x = point[u_index]
            points.append((round(view.width - x if view.flip_u else x, 4) + 0.0, round(point[v_index], 4) + 0.0))
        area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1]))
        return tuple(points if area > 0 else points[::-1])

    def banded_ends(self) -> list[tuple[str, str]]:
        """Where the banded edges are (``_rule_ends``), without the profiled ones (``band_off``)."""
        return [end for end in self._rule_ends() if end not in self.band_off]

    def _rule_ends(self) -> list[tuple[str, str]]:
        """Where the banded edges are: (the axis an edge lies at an end of, "min" | "max").

        One banded edge running along an axis is the front edge (lowest Y) or, for boards in a vertical X–Z or Y–Z
        plane without Y, the top edge (``band_z_end``: the bottom one where the part says); two are both edges. A single edge at one end of X sits where the part says
        (``band_x_end``: the low end, the high one in a mirrored L corner).
        """
        if not self.band_thickness:
            return []
        in_plane = [axis for axis in "XYZ" if axis != self.thickness_axis]
        ends = []
        for axis, count in self.band_edges:
            if axis not in in_plane or not count:
                continue
            other = next(a for a in in_plane if a != axis)
            sides = ("min", "max") if count >= 2 else                 ("min",) if other == "Y" else (self.band_z_end,) if other == "Z" else (self.band_x_end,)
            ends += [(other, end) for end in sides]
        return ends

    def plane_axes(self) -> list[tuple[str, float]]:
        """In-plane (axis, size) pairs, longest first; ties keep X→Y→Z order."""
        axis = "XYZ".index(self.thickness_axis)
        pairs = [("XYZ"[i], v) for i, v in enumerate(self.size) if i != axis]
        return sorted(pairs, key=lambda item: item[1], reverse=True)

    @property
    def cut_dimensions(self) -> tuple[float, float, float]:
        (_, length), (_, width) = self.plane_axes()
        return length, width, self.size["XYZ".index(self.thickness_axis)]

    @property
    def band_counts(self) -> tuple[int, int]:
        """Banded edges running along the cut length and along the cut width."""
        (length_axis, _), (width_axis, _) = self.plane_axes()
        edges = dict(self.band_edges)
        banded = self._rule_ends() if self.band_off else []
        off = [axis for axis, end in self.band_off if (axis, end) in banded]
        # An edge running along the length lies at an end of the width axis (and the other way round).
        return max(0, edges.get(length_axis, 0) - off.count(width_axis)), \
            max(0, edges.get(width_axis, 0) - off.count(length_axis))

    @property
    def grain_direction(self) -> str:
        if not self.grain_axis:
            return ""
        (length_axis, _), _ = self.plane_axes()
        return "length" if self.grain_axis == length_axis else "width"


def _length(name: str, value: object, allow_zero: bool = False) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(tr("{name}: a positive, finite value in mm is required.", name=name))
    if value < 0 or (value == 0 and not allow_zero):
        raise ValueError(tr("{name}: a positive, finite value in mm is required.", name=name))


def _integer(value: object, low: int, high: int, message: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise ValueError(message)


@dataclass(frozen=True)
class Cabinet:
    width: float = 800
    height: float = 720
    depth: float = 560
    panel_thickness: float = 18
    back_thickness: float = 8
    shelf_count: int = 2              # shelves in every bay (see bay_shelves)
    material: str = "Suntalam"
    back_material: str = "MDF"
    plinth_height: float = 0
    plinth_setback: float = 20
    base_type: str = "plinth"         # carries the cabinet when plinth_height > 0: plinth | legs | plinth_legs
    door_count: int = 0               # doors in every bay (the whole front without partitions)
    hinge_side: str = "left"
    hinge_angle: int = 110            # hinge opening angle: 95 | 110 | 165 (wide angle)
    hinge_end: float = 100            # the first and last hinge cup centre from the door ends (HINGE_END_RANGE)
    door_overlay: str = "full"        # fronts cover the carcass edges fully, by half, or sit inside (inset)
    door_style: str = "slab"          # slab (one board) | framed (shaker: stiles, rails, centre panel)
    frame_width: float = 60           # framed doors: stile and rail width
    frame_panel_thickness: float = 6  # framed doors: centre panel thickness
    frame_joint: str = "butt"         # framed doors: rails between the stiles on dowels | mitred corners
    front_gap: float = 3
    front_thickness: float = 18
    front_material: str = "Suntalam"
    drawer_count: int = 0             # drawers in every bay
    drawer_height: float = 0          # front pitch per drawer; 0 = divide whole front equally
    # November 2026: the front pitch of every drawer of the block, from the bottom up; 0 = the common share (the
    # drawer height, or with a whole front of drawers an equal share of what the others leave); () = all equal.
    drawer_heights: tuple = ()
    drawer_position: str = "bottom"   # drawer block below or above the shelf/door zone
    drawer_box_thickness: float = 16
    drawer_slide_length: float = 0    # 0 = longest standard slide that fits
    drawer_bottom: str = "nailed"     # the drawer bottoms: nailed under the walls | in a groove | in a rabbet
    gap_drawer_front: str = "inset"   # drawers between the shelves: front inside the opening | over the carcass edges
    drawer_shelves: str = "fixed"     # a shelf between two of them: a fixed board | left out (DRAWER_SHELVES)
    gap_drawer_depth: float = 0       # their slide length; 0 = the longest that fits
    connector: str = "minifix"        # carcass joints: minifix | confirmat | dowel | pocket | angle | … | none
    dowel_size: str = "8x30"          # Ø × length of the dowels (DOWEL_SIZES)
    minifix_size: str = "15"          # the cam lock: Minifix 15 (34 mm bolt), 15 with a 24 mm bolt, 12 (MINIFIX_SIZES)
    angle_type: str = "plastic"       # the angle connector: plastic | zamak (ANGLE_TYPES)
    cabineo_type: str = "8"           # November 2026: Lamello Cabineo 8 | 12 | 8_m6 | x (CABINEO_TYPES)
    cabineo_colour: str = "white"     # its housing: white | black
    shelf_support: str = "pins"       # pins | rafix | hidden | fixed (jointed) | none: SHELF_SUPPORT_CHOICES
    shelf_pin_steps: int = 1          # extra 32 mm pin positions above and below each shelf (October 2026: 1)
    shelf_pin_line: str = "shelves"   # November 2026: shelves (holes around each shelf) | full (the whole height)
    pin_line_bottom: float = 32.0     # full rows: the first hole this far above the bottom (its inner face)
    pin_line_top: float = 32.0        # full rows: the last hole at least this far below the top
    shelf_inset: float = 0            # every shelf's front edge this far behind the carcass front (inside inset fronts)
    top_mount: str = "over"           # the top lies over the sides (on their top edges) or between them ("inside")
    # October 2026: the top reaching past the front and the sides (a top over the sides only); the fronts then stop
    # under it, and the cabinet takes the room in the run (a cabinet against it moves).
    top_front_overhang: float = 0
    top_back_overhang: float = 0      # a table's top past the back (only a table)
    body: str = "carcass"             # carcass (a box) | table (no bottom: a desk, a bench) | bed (no top): BODY_TYPES
    back_rail_height: float = BACK_RAIL_HEIGHT  # an open back's rail (a desk's modesty panel); 0 = none
    front_rail_height: float = 0      # a table's or a bed's rail between the sides at the front (an apron); 0 = none
    headboard_height: float = 0       # a bed's headboard over the back: this far above the bed; 0 = a back rail
    top_left_overhang: float = 0
    top_right_overhang: float = 0
    # November 2026: the bottom between the sides or under them (the sides stand on it); under them it may reach past
    # the front and the sides. The doors always keep to the sides and the partitions; overlay fronts stop over a
    # bottom reaching past the front, as under such a top.
    bottom_mount: str = "inside"
    bottom_front_overhang: float = 0
    bottom_left_overhang: float = 0
    bottom_right_overhang: float = 0
    handle_type: str = "bar"          # bar | knob | profile (edge pull) | push (push to open)
    handle_spacing: float = 128       # bar hole spacing; always 0 for the other types (0 with a bar = knob)
    handle_position: str = "auto"     # auto (the rule) | top | centre | bottom: where the handles go on their fronts
    # November 2026: the handles' model and colour (domain/handles.py); the drawer fronts the doors' handle ("same")
    # or their own model, hole spacing, place and colour ("own"). "" = the kind's usual model, the model's usual colour.
    handle_model: str = ""
    handle_finish: str = ""
    drawer_handles: str = "same"
    drawer_handle_model: str = ""
    drawer_handle_spacing: float = 128
    drawer_handle_position: str = "auto"
    drawer_handle_finish: str = ""
    model_holes: bool = False         # also cut the holes into the 3D FreeCAD model
    partition_count: int = 0          # vertical partitions (uprights) splitting the inside into bays
    bay_widths: tuple = ()            # clear widths of the first bays; () = equal bays, the last bay takes the rest
    bay_shelves: tuple = ()           # shelves per bay; () = shelf_count in every bay
    # November 2026: the gaps between the shelves of each bay from the bottom ("300 = = 600/2", see shelf_layout);
    # () = the shelves at equal spacing (shelf_count / bay_shelves). When given it decides the shelves of every bay.
    shelf_layouts: tuple = ()
    # November 2026: the gaps split further, as deep as wanted ("B1G2 x = 300": intermediate uprights in bay 1, gap 2;
    # "B1G2.1 z = =": an intermediate shelf in its left space; see interior_tree), and the shelves made fixed for an
    # upright on or under them: they stay fixed (never pins again), also once the upright is gone.
    splits: tuple = ()
    fixed_shelves: tuple = ()
    # … and the doors over those spaces ("B1G2.1", "B1G2.1.2-3 pair") and the drawers in them ("B1G2.1.2"; stage 4).
    space_doors: tuple = ()
    space_drawers: tuple = ()
    # November 2026: vertical edges bent round by kerfs in the side ("front_left radius=150 extend=40", see bends),
    # and the kerfs: the cutter's width, centre to centre, the skin they leave on the outer face.
    bends: tuple = ()
    kerf_width: float = bend_rules.KERF_WIDTH
    kerf_pitch: float = bend_rules.KERF_PITCH
    kerf_skin: float = bend_rules.KERF_SKIN
    drawer_bays: tuple = ()           # bays (1 = left) that get the drawers; () = every bay
    gap_drawers: tuple = ()           # a drawer in each of these gaps between the shelves: bay*1000 + gap (see GAP_CODE)
    gap_doors: tuple = ()             # the door map: a door over these gaps (see GAP_DOOR_BASE for the code)
    back_type: str = "surface"        # surface (nailed on, overlay) | groove | rabbet | none (open, a back rail)
    back_split: str = "none"          # November 2026: the back in pieces for packing (BACK_SPLITS)
    back_split_count: int = 2         # … into so many equal pieces
    back_split_every: float = 600.0   # … every so many mm
    back_split_axis: str = "width"    # … cuts across the width (pieces side by side) or across the height
    back_split_sizes: str = ""        # … the pieces' sizes, a shelf layout ("600 = =")
    back_groove_setback: float = BACK_GROOVE_SETBACK  # groove: the rear edge to the back face of the back
    back_groove_depth: float = BACK_GROOVE_DEPTH      # groove: its depth in the sides, bottom and top
    back_rabbet_depth: float = BACK_RABBET_DEPTH      # rabbet: its depth in them (at most 60 % of the board)
    corner_type: str = "none"         # none | l_shape (two arms, bi-fold doors) | blind (blind panel + filler)
    corner_side: str = "right"        # where the corner is: the second arm of an L, the blind part of a blind corner
    corner_width: float = 900         # L corner: length of the second arm (along the other wall)
    blind_width: float = 578          # blind corner: outside of the cabinet to the fronts of the run in front of it
    corner_filler: float = 50         # blind corner: filler strip in front of the blind panel (0 = none)
    corner_cleats: bool = True        # L corner: a cleat under the back corner of every shelf
    filler_left: float = 0            # filler strips to the wall on the left/right and up to the ceiling
    filler_right: float = 0
    filler_top: float = 0
    worktop_thickness: float = 0      # 0 = no worktop; the worktop covers the whole base run
    worktop_overhang: float = 20      # worktop beyond the door fronts
    worktop_material: str = "Laminat Tezgah"
    cutout: str = "none"              # worktop cut-out over this cabinet: none | sink | hob
    cutout_width: float = 760         # along the run
    cutout_depth: float = 460         # front to back; centred in the worktop depth
    cutout_position: float = 0        # centre from the cabinet's left side; 0 = centred over the cabinet
    cutout_shape: str = "rect"        # November 2026: rect | round (a circle, depth = width) | ellipse (width x depth)
    # Stage K (kitchen). A "gap" unit is a slot in the run for an appliance: no carcass; with door_count 1
    # a decor front panel (fully integrated dishwasher) and its plinth; the worktop may pass over it.
    unit_type: str = "cabinet"        # cabinet | gap
    appliance: str = ""               # gap: catalogue key of the appliance standing in the slot
    appliance_size: tuple = ()        # gap: the appliance's width;height;depth (() = the slot)
    niche_heights: tuple = ()         # appliance niches stacked from the bottom up: clear heights; () = none
    niche_bottom: float = 0           # top of the board the lowest appliance stands on, above the cabinet underside
    niche_front: str = "open"         # open (the appliance's own front shows) | door (furniture door over it)
    niche_split: float = 0            # door: height of the lower of two doors (fridge-freezer); 0 = one door
    niche_appliances: str = ""        # catalogue keys of the appliances in the niches, ";" separated
    cutout_appliance: str = ""        # catalogue key of the hob or sink in the worktop cut-out
    # Stage K+. A decor end panel (front material) closes a visible end of a run from the floor to the top of
    # the cabinet, flush with the doors; the back one covers the back of an island or a peninsula.
    end_panel_left: bool = False
    end_panel_right: bool = False
    end_panel_back: bool = False
    end_panel_thickness: float = 0    # November 2026: the decor panels' own board; 0 = the door board (front_thickness)
    worktop_back_overhang: float = 0  # worktop beyond the back (the seating side of an island or a peninsula)
    worktop_end_overhang: float = 0   # worktop beyond a decor end panel (only at ends that have one)
    duct_diameter: float = 0          # a hood's duct: a hole this wide through the boards above the niche (0 = none)
    # Stage O1: exceptions to the rules, keyed by the parts' stable roles (see overrides.py); () = none.
    overrides: tuple = ()
    # Production rules: "role/key=value" lines a rule set wrote (doors: hinges; jointed boards: connectors) and the set
    # applied ("key@version", "" = none).
    rule_values: tuple = ()
    rule_set: str = ""
    # Stage F: the supplier systems the hinges and the drawer runners are drilled for: a copy of the library entry
    # (domain/suppliers.py), so the cabinet drills the same everywhere; None = Freeniture's generic hardware.
    hinge_system: Any = None
    runner_system: Any = None
    # November 2026: drawers in a metal drawer box (``runner_system`` with mount "box", ``suppliers.BoxSystem``): the
    # height wanted (the maker's key, "" = its lowest; a drawer too low for it takes the highest that fits), the load
    # (kg, its packages; the heavy one from its shortest length up) and the colour of the metal sides ("" = its first).
    box_height: str = ""
    box_load: int = 40
    box_colour: str = ""
    # October 2026: how many connectors a carcass joint takes by its length and how far from its ends (a copy of the
    # workshop's hole template, domain/hole_templates.py); "" = the cabinets' own rule.
    hole_template: str = ""
    # October 2026: the workshop's own connector (a copy, domain/connectors.py), used where the connector is "own".
    own_connector: str = ""
    # October 2026: the cabinet hangs on the wall (its bottom HUNG_FROM or more above the floor): the sides' bottom
    # edges show and are edge banded. Never stored: it follows the placement (``placed``).
    hung: bool = False
    # October 2026: sliding doors (domain/sliding.py): two to four doors between the sides on a double track.
    door_system: str = "hinged"       # hinged | sliding
    sliding_system: str = "bottom"    # the track system (sliding.SYSTEMS)
    sliding_overlap: float = 0        # where two sliding doors meet, each covers the other by this; 0 = the system's
    sliding_pull: str = "flush"       # flush (a round cup pull in every door) | none (a profile or a grip of its own)
    sliding_soft_close: bool = False  # soft-close dampers on every door
    # A maker's sliding system from the hardware library (a copy, like hinge_system); None = Freeniture's generic values
    # (``sliding_system``), which no catalogue has confirmed.
    sliding_maker: Any = None
    # October 2026: interior fittings (domain/interior.py): in gaps between the shelves "<bay·1000 + gap>:<kind>"
    # (a hanging rail, a pull-out basket, a trouser rack), and the fitting of a corner unit.
    gap_fittings: tuple = ()
    corner_fitting: str = "none"      # none | carousel (an L corner) | magic (a pull-out system in a blind corner)
    front_design: str = "none"        # CNC design of the slab fronts: none | shaker | grooves | finger (front_designs.py)
    # November 2026: the base and the legs (domain/legs.py). The legs are a model of the catalogue in a size (0: the
    # model's usual top and bottom size) and a colour ("": the model's first); leg_inset puts their centres this far
    # from the outer faces (0: the model's rule). A plinth may have one at the back too (set in from the back) and,
    # under a wide cabinet, supports between the two (centres from the left side; () = equally spaced).
    leg_model: str = "adjustable"
    leg_top: float = 0
    leg_bottom: float = 0
    leg_colour: str = ""
    leg_accent: str = ""              # the metal tip of a solid wood leg ("": the model's first)
    leg_inset: float = 0              # the legs' centres from the sides (0: the model's rule)
    leg_edge: float = 0               # ... from the front and the back (0: the rule; behind a clip-on plinth: its own)
    leg_rods: int = 2                 # a hairpin leg's rods: 2, 3 or 4
    plinth_back: bool = False
    plinth_back_setback: float = 0
    plinth_supports: int = 0
    plinth_support_positions: tuple = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "overrides", normalise(self.overrides, override_keys, EXCLUSIVE_KEYS))
        self._rename_materials()
        object.__setattr__(self, "rule_values", normalise(self.rule_values, rule_keys, ()))
        if not isinstance(self.rule_set, str) or len(self.rule_set) > 160:
            raise ValueError(tr("The production rule set of a cabinet is a short text."))
        object.__setattr__(self, "hinge_system", system_from(self.hinge_system, "hinge"))
        from .hole_templates import normalise as hole_template_text
        object.__setattr__(self, "hole_template", hole_template_text(self.hole_template))
        object.__setattr__(self, "own_connector", own_connector_text(self.own_connector))
        object.__setattr__(self, "runner_system", system_from(self.runner_system, "runner"))
        for name in ("box_height", "box_colour"):
            if not isinstance(getattr(self, name), str) or len(getattr(self, name)) > 30:
                raise ValueError(tr("{name} is a short key of the metal drawer box.", name=name))
        if isinstance(self.box_load, bool) or not isinstance(self.box_load, (int, float)) or self.box_load <= 0:
            raise ValueError(tr("box_load is the load of the drawers in kg."))
        object.__setattr__(self, "box_load", int(self.box_load))
        object.__setattr__(self, "sliding_maker", system_from(self.sliding_maker, "sliding"))
        # Older specifications wrote a knob as a bar handle with 0 mm spacing; only a bar has a spacing.
        if self.handle_type == "bar" and self.handle_spacing == 0:
            object.__setattr__(self, "handle_type", "knob")
        if self.handle_type in HANDLE_TYPES and self.handle_type != "bar":
            object.__setattr__(self, "handle_spacing", 0)
        self._normalise_handles()
        self._normalise_body()
        object.__setattr__(self, "bay_widths", parse_list(self.bay_widths))
        object.__setattr__(self, "bay_shelves", parse_list(self.bay_shelves))
        object.__setattr__(self, "shelf_layouts", shelf_layout.parse(self.shelf_layouts))
        object.__setattr__(self, "splits", interior_tree.parse(self.splits))
        object.__setattr__(self, "fixed_shelves", _fixed_shelves(self.fixed_shelves))
        object.__setattr__(self, "space_doors", interior_tree.parse_fronts(self.space_doors))
        object.__setattr__(self, "space_drawers", interior_tree.parse_fronts(self.space_drawers, drawers=True))
        object.__setattr__(self, "bends", bend_rules.parse(self.bends))
        object.__setattr__(self, "drawer_bays", parse_list(self.drawer_bays))
        object.__setattr__(self, "drawer_heights", parse_list(self.drawer_heights))
        object.__setattr__(self, "gap_drawers", tuple(sorted(set(parse_list(self.gap_drawers)))))
        object.__setattr__(self, "gap_doors", tuple(sorted(set(parse_list(self.gap_doors)))))
        from .interior import parse as parse_fittings
        object.__setattr__(self, "gap_fittings", parse_fittings(self.gap_fittings))
        self._normalise_base()
        self._normalise_kitchen()
        self._normalise_ends()
        self._normalise_cutout()
        if not isinstance(self.corner_cleats, bool):
            raise ValueError(tr("corner_cleats must be true or false."))
        if self.corner_type != "l_shape":   # only an L corner has them: one way to write every other cabinet
            object.__setattr__(self, "corner_cleats", True)
        _integer(self.partition_count, 0, MAX_PARTITIONS,
                 tr("The number of partitions must be a whole number from 0 to {maximum}.", maximum=MAX_PARTITIONS))
        if self.drawer_bays:
            bays = self.partition_count + 1
            if any(isinstance(b, float) or not 1 <= b <= bays for b in self.drawer_bays) or \
                    len(set(self.drawer_bays)) != len(self.drawer_bays):
                raise ValueError(tr("The drawer bays must be different bay numbers from 1 to {count}.", count=bays))
            # Every bay (or no drawers at all) is the same as no choice: one way to write it.
            if not self.drawer_count or set(self.drawer_bays) == set(range(1, bays + 1)):
                object.__setattr__(self, "drawer_bays", ())
            else:
                object.__setattr__(self, "drawer_bays", tuple(sorted(self.drawer_bays)))
        if self.door_system == "sliding" and self.door_overlay == "inset":     # sliding doors sit in their track
            object.__setattr__(self, "door_overlay", "full")
        # A blind corner door always opens away from the blind part (its hinges sit on the far side).
        if self.corner_type == "blind" and self.corner_side in CORNER_SIDES:
            object.__setattr__(self, "hinge_side", "right" if self.corner_side == "left" else "left")
        for name in ("width", "height", "depth", "panel_thickness", "back_thickness",
                     "front_thickness", "drawer_box_thickness", "frame_width", "frame_panel_thickness",
                     "corner_width", "blind_width"):
            _length(name, getattr(self, name))
        for name in ("plinth_height", "plinth_setback", "plinth_back_setback", "leg_top", "leg_bottom", "leg_inset",
                     "leg_edge",
                     "front_gap", "drawer_height", "drawer_slide_length",
                     "corner_filler", "filler_left", "filler_right", "filler_top", "worktop_thickness",
                     "worktop_overhang", "shelf_inset", "gap_drawer_depth"):
            _length(name, getattr(self, name), allow_zero=True)
        if self.drawer_bottom not in DRAWER_BOTTOMS:
            raise ValueError(tr("A drawer bottom is nailed under the walls, in a groove or in a rabbet."))
        if self.gap_drawer_front not in GAP_DRAWER_FRONTS:
            raise ValueError(tr("The front of a drawer between the shelves sits inside the opening or over the "
                                "carcass edges."))
        if self.drawer_shelves not in DRAWER_SHELVES:
            raise ValueError(tr("A shelf between two drawers stays as a fixed board or is left out."))
        if self.top_mount not in TOP_MOUNTS:
            raise ValueError(tr("The top lies between the sides (inside), over them (over) or over one of them "
                                "(over_left, over_right)."))
        self._check_overhangs()
        self._check_bottom()
        _integer(self.shelf_count, 0, 100, tr("The number of shelves must be a whole number from 0 to 100."))
        _integer(self.door_count, 0, MAX_DOORS,
                 tr("The number of doors must be a whole number from 0 to {maximum}.", maximum=MAX_DOORS))
        _integer(self.drawer_count, 0, MAX_DRAWERS,
                 tr("The number of drawers must be a whole number from 0 to {maximum}.", maximum=MAX_DRAWERS))
        if not all(isinstance(v, str) and 0 < len(v.strip()) <= 120
                   for v in (self.material, self.back_material, self.front_material, self.worktop_material)):
            raise ValueError(tr("A material name must have 1–120 characters."))
        if self.hinge_side not in HINGE_SIDES:
            raise ValueError(tr("The hinge side must be left or right."))
        if self.hinge_side == "top" and (self.door_count != 1 or self.partition_count or self.corner_type != "none"
                                         or self.niche_heights or self.door_system == "sliding"):
            raise ValueError(tr("A door opens upwards (a lift-up flap) on a cabinet with one door, without partitions."))
        if self.drawer_position not in DRAWER_POSITIONS:
            raise ValueError(tr("The drawer position must be bottom or top."))
        if self.connector not in CONNECTOR_CHOICES and self.connector != OWN:
            raise ValueError(tr("The connector must be minifix, confirmat, dowel, pocket, angle, cabineo or none."))
        if not self.own_connector and (self.connector == OWN or (self.overrides and any(
                own.get("connector") == OWN for own in self.overrides_by_role().values()))):
            raise ValueError(tr("Own connector: choose which one (Holes and connectors ▸ Connectors…)."))
        if self.dowel_size not in DOWEL_SIZES:
            raise ValueError(tr("A dowel is {sizes}.", sizes=", ".join(DOWEL_SIZES)))
        if self.minifix_size not in MINIFIX_SIZES:
            raise ValueError(tr("A cam lock is Minifix {sizes}.", sizes=", ".join(MINIFIX_SIZES)))
        if self.angle_type not in ANGLE_TYPES:
            raise ValueError(tr("An angle connector is plastic or zamak."))
        if self.cabineo_type not in CABINEO_TYPES:
            raise ValueError(tr("A Lamello Cabineo is {types}.", types=", ".join(CABINEO_TYPES)))
        if self.cabineo_colour not in CABINEO_COLOURS:
            raise ValueError(tr("A Lamello Cabineo is white or black."))
        if self.shelf_support not in SHELF_SUPPORT_CHOICES:
            raise ValueError(tr("The shelves stand on pins, on Rafix connectors, on hidden supports, are fixed or "
                                "have no supports."))
        if self.corner_type == "l_shape" and self.shelf_support in ("rafix", "hidden"):
            object.__setattr__(self, "shelf_support", "pins")      # an L corner's shelves: on pins or fixed
        _integer(self.shelf_pin_steps, 0, MAX_SHELF_PIN_STEPS,
                 tr("The shelf adjustment steps must be a whole number from 0 to {maximum}.",
                    maximum=MAX_SHELF_PIN_STEPS))
        if self.shelf_pin_line not in SHELF_PIN_LINES:
            raise ValueError(tr("The pin holes go around each shelf (shelves) or the whole height (full)."))
        for value in (self.pin_line_bottom, self.pin_line_top):
            if isinstance(value, bool) or not isinstance(value, (int, float)) \
                    or not PIN_LINE_RANGE[0] - 1e-6 <= value <= PIN_LINE_RANGE[1] + 1e-6:
                raise ValueError(tr("The full pin rows start and end {low}–{high} mm from the bottom and the top.",
                                    low=f"{PIN_LINE_RANGE[0]:g}", high=f"{PIN_LINE_RANGE[1]:g}"))
        if self.handle_type not in HANDLE_TYPES:
            raise ValueError(tr("The handle must be a bar handle, a knob, an edge profile or push to open."))
        _length("handle_spacing", self.handle_spacing, allow_zero=True)
        if self.handle_spacing and (self.handle_spacing % 32 or not 64 <= self.handle_spacing <= 1216):
            raise ValueError(tr("The handle hole spacing must be 0 (knob) or a multiple of 32 between 64 and "
                                "1216 mm."))
        if self.handle_position not in HANDLE_POSITIONS or self.drawer_handle_position not in HANDLE_POSITIONS:
            raise ValueError(tr("The handles go where the rule puts them, at the top, in the centre or at the "
                                "bottom."))
        self._check_handles()
        if self.door_overlay not in DOOR_OVERLAYS:
            raise ValueError(tr("The front fit must be full overlay, half overlay or inset."))
        if self.door_style not in DOOR_STYLES:
            raise ValueError(tr("The door style must be slab or framed."))
        if self.frame_joint not in FRAME_JOINTS:
            raise ValueError(tr("The stiles and rails of a framed door meet butt or mitred."))
        if isinstance(self.hinge_angle, bool) or self.hinge_angle not in HINGE_ANGLES and not (
                self.hinge_system is not None and self.hinge_angle in self.hinge_system.angles):
            raise ValueError(tr("The hinge opening angle must be 95°, 110° or 165°."))
        if isinstance(self.hinge_end, bool) or not HINGE_END_RANGE[0] <= self.hinge_end <= HINGE_END_RANGE[1]:
            raise ValueError(tr("The hinges stand {low}–{high} mm from the door ends.", low=f"{HINGE_END_RANGE[0]:g}",
                                high=f"{HINGE_END_RANGE[1]:g}"))
        if self.base_type not in BASE_TYPES:
            raise ValueError(tr("The base must be a plinth, legs or legs behind a plinth."))
        if not isinstance(self.model_holes, bool):
            raise ValueError(tr("model_holes must be true or false."))
        if self.back_type not in BACK_TYPES:
            raise ValueError(tr("The back must be nailed on (overlay), in a groove, in a rabbet or open."))
        self._check_back_split()
        if self.corner_type not in CORNER_TYPES:
            raise ValueError(tr("The cabinet shape must be straight, an L-shaped corner or a blind corner."))
        if self.corner_side not in CORNER_SIDES:
            raise ValueError(tr("The corner side must be left or right."))
        t = self.panel_thickness
        if self.width <= 2 * t or self.depth <= self.back_thickness:
            raise ValueError(tr("The width and depth must be larger than the board and back thicknesses."))
        if self.front_gap > 10:
            raise ValueError(tr("The door/front gap must be between 0 and 10 mm."))
        if self.plinth_height and self.plinth_height + 2 * t >= self.height:
            raise ValueError(tr("The plinth is too high for the height of the cabinet."))
        if self.plinth_board and self.plinth_setback + t > self.depth - self.back_thickness:
            raise ValueError(tr("The plinth setback is larger than the depth of the carcass."))
        self._check_base()
        if self.door_count and self.door_style == "framed":
            if self.frame_panel_thickness > self.front_thickness - 2 * MIN_FRAME_WALL:
                raise ValueError(tr("The centre panel must be at least {walls} mm thinner than the door frame "
                                    "({thickness} mm).", walls=f"{2 * MIN_FRAME_WALL:g}",
                                    thickness=f"{self.front_thickness:g}"))
            if self.frame_width < MIN_FRAME_WIDTH:
                raise ValueError(tr("The frame width must be at least {minimum} mm.",
                                    minimum=f"{MIN_FRAME_WIDTH:g}"))
        room = self.interior_depth - self.front_recess - SHELF_BACK_PLAY - MIN_INSET_DEPTH
        if self.shelf_inset and self.shelf_inset > room + 1e-6:
            raise ValueError(tr("The shelf inset leaves the shelves less than {minimum} mm deep.",
                                minimum=f"{MIN_INSET_DEPTH:g}"))
        if self.inset and self.front_thickness + 50 > self.interior_depth:
            raise ValueError(tr("Inset fronts sit inside the carcass; it must be at least 50 mm deeper than the "
                                "front thickness."))
        if self.auto_drawers and not self.has_upper_zone and not self.has_niche and (
                self.has_shelves or self.door_count):
            raise ValueError(tr("With automatic drawer height (0) the whole front is drawers; set shelves and "
                                "doors to 0 or enter a drawer height."))
        self._check_drawer_heights()
        self._check_stage_c()
        self._check_kitchen()
        self._check_ends()
        self._check_gap_drawers()
        self._check_gap_doors()
        self._check_splits()
        self._check_space_fronts()
        self._check_sliding()
        from .front_designs import FRONT_DESIGNS
        if self.front_design not in FRONT_DESIGNS:
            raise ValueError(tr("A front design is none, shaker, grooves or finger."))
        if self.handle_type == "gola" and (self.corner_type != "none" or self.sliding or self.door_overlay == "inset"
                                           or self.has_niche or self.unit_type != "cabinet"):
            raise ValueError(tr("The Gola profile runs along a straight cabinet with overlay fronts: not on a corner "
                                "unit, sliding or inset doors, or an appliance niche."))
        if self.corner_fitting not in CORNER_FITTINGS:
            raise ValueError(tr("A corner unit's fitting is none, a carousel or a pull-out corner system."))
        if self.gap_fittings or self.corner_fitting != "none":
            from .interior import check as check_fittings
            check_fittings(self)
        if self.metal_box and (self.drawer_count or self.gap_drawers or self.space_drawers):      # November 2026
            self._check_box(self.runner_system)
        if self.drawer_count:
            slides = self.drawer_slide_length_resolved
            inside = self.interior_depth - self.front_recess
            if self.runner_system is not None:
                self._check_runner(inside)
            elif self.drawer_slide_length and self.drawer_slide_length + DRAWER_REAR_CLEARANCE > inside:
                raise ValueError(tr("The chosen drawer slide does not fit the inside depth of the carcass."))
            if not slides:
                raise ValueError(tr("Drawers need an inside depth of at least {depth} mm.",
                                    depth=f"{STANDARD_SLIDE_LENGTHS[0] + DRAWER_REAR_CLEARANCE:g}"))
            widths = self.bay_clear_widths()
            narrowest = min(widths[bay] for bay in self.drawer_bay_indices())
            if narrowest - 2 * self.slide_clearance <= 2 * self.drawer_box_thickness + 50:
                raise ValueError(tr("The carcass is too narrow for a drawer box."))
        if self.has_upper_zone and self.shelf_gap <= 0:
            if self.drawer_count:
                raise ValueError(tr("There is no room for the chosen shelves above/below the drawers."))
            raise ValueError(tr("There is no room for the chosen number of shelves at this height."))
        if self.corner_type == "l_shape" and self.corner_cleats and self.shelf_count and                 self.shelf_gap < CLEAT_HEIGHT - 1e-9:
            # Each cleat hangs CLEAT_HEIGHT under its shelf: it would run into the shelf (or the bottom) below.
            raise ValueError(tr("The shelves are {gap} mm apart: too close for the {height} mm corner cleats. Use "
                                "fewer shelves or no cleats.", gap=f"{self.shelf_gap:.0f}", height=f"{CLEAT_HEIGHT:g}"))
        self._check_bends()
        parts = self.parts()
        if self.bends:
            self._check_bend_hinges(parts)
        for part in parts:
            if part.group == "drawer" and part.role.endswith("_side_l"):
                box_height = part.size[2] + self.back_thickness
                if box_height < MIN_DRAWER_BOX_HEIGHT - 1e-9:
                    raise ValueError(tr("The drawer is too low: the drawer box must be at least {minimum} mm high "
                                        "({part}).", minimum=MIN_DRAWER_BOX_HEIGHT, part=part.display_name))
            opening = min(part.size[0], part.size[2]) - 2 * (FRAME_GROOVE - FRAME_PANEL_CLEARANCE)
            if part.role.endswith("_panel") and part.group == "front" and opening < MIN_FRAME_PANEL:
                leaf = self.leaf(part.role.removesuffix("_panel"))
                raise ValueError(tr("{part}: the door is too small for a {frame} mm frame.", part=part.display_name,
                                    frame=f"{self.frame_of(leaf) if leaf else self.frame_width:g}"))
            if min(part.size) <= 1e-6:
                raise ValueError(tr("The values do not work for this configuration: {part}", part=part.display_name))
        for leaf in self.door_leaves():
            if leaf.size[0] < MIN_FRONT - 1e-6 and self.corner_type != "none":
                raise ValueError(tr("The corner leaves too little room for the door ({width} mm); make the cabinet "
                                    "wider.", width=f"{leaf.size[0]:g}"))
        self._check_hinges()
        _built(self)                                # November 2026: built; hashed once from now on (__hash__)

    @staticmethod
    def of(parameters: dict) -> "Cabinet":
        """November 2026: ``Cabinet(**parameters)`` made once per set of parameters (and language): a project's
        models are read into cabinets many times per refresh (the kitchen, the worktops, the plan, the analysis), and
        a cabinet never changes once made, so one is shared. A refused set raises every time (nothing is kept)."""
        return _cabinet_of(parameters)

    def __hash__(self) -> int:
        """November 2026: the dataclass's hash (of every compared field), worked out once: every cache of the parts,
        the leaves, the drilling plan and the exception states looks the cabinet up, many times per click. While
        ``__post_init__`` still normalises the fields it is worked out each time (never kept). The kept hash lives
        beside the cabinet (``_HASHES``), not in its fields: ``Cabinet(**cabinet.__dict__)`` still works."""
        entry = _HASHES.get(id(self))
        if entry is None or entry[0]() is not self:
            return hash(_HASHED(self))
        if entry[1] is None:
            entry[1] = hash(_HASHED(self))
        return entry[1]

    def _rename_materials(self) -> None:
        """December 2026: a maker's decor name of before ("Kastamonu MDF Lam D143 Antrasit") read as its colour's
        name of today ("MDF Lam Antrasit", ``domain.material_names``): an older project's boards find their sheets,
        their colours and their stock, and a cabinet of old and new names nests them as one board."""
        from .material_names import current
        for name in ("material", "back_material", "front_material", "worktop_material"):
            value = getattr(self, name)
            if isinstance(value, str) and current(value) != value:
                object.__setattr__(self, name, current(value))
        if any(o.key == "material" and isinstance(o.value, str) and current(o.value) != o.value
               for o in self.overrides):
            from .overrides import Override
            object.__setattr__(self, "overrides", tuple(
                Override(o.role, o.key, current(o.value)) if o.key == "material" else o for o in self.overrides))

    def _check_bends(self) -> None:
        """November 2026: kerf-bent edges: the kerfs, a radius they close, a carcass and a front that take them."""
        for value, low, high, name in ((self.kerf_width, 1, 30, tr("Kerf width")),
                                       (self.kerf_pitch, 2, 100, tr("Kerf spacing")),
                                       (self.kerf_skin, 0.5, 10, tr("Skin left"))):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
                raise ValueError(tr("{name}: from {low} to {high} mm.", name=name, low=low, high=high))
        if not self.bends:
            return
        if self.kerf_pitch <= self.kerf_width:
            raise ValueError(tr("The kerfs must be further apart than they are wide."))
        if self.kerf_skin >= self.panel_thickness - 1:
            raise ValueError(tr("The skin left by the kerfs must be thinner than the board."))
        if self.corner_type != "none" or self.is_gap or self.body != "carcass" or self.sliding or self.has_niche \
                or self.unit_type != "cabinet":
            raise ValueError(tr("Bent edges are for a plain cabinet: not a corner unit, a gap, an appliance niche, "
                                "sliding doors, a table or a bed."))
        thickness = self.panel_thickness
        smallest = max(bend_rules.min_radius(thickness, self.kerf_width, self.kerf_pitch, self.kerf_skin),
                       thickness + 1)
        bends = bend_rules.bends_of(self.bends)
        depth = self.depth - (self.back_thickness if self.back_type == "surface" else 0)
        for bend in bends:
            name = bend_rules.edge_name(bend.edge)
            if bend.radius < smallest - 1e-9:
                raise ValueError(tr("{edge}: a radius of {radius} mm is too tight for these kerfs; at least {minimum} "
                                    "mm (or kerfs closer together, or wider).", edge=name, radius=f"{bend.radius:g}",
                                    minimum=f"{math.ceil(smallest):g}"))
            first, second = bend.edge.split("_")
            front = "front" in (first, second)
            back = "back" in (first, second)
            if front and (self.drawer_count or self.gap_drawers or self.gap_doors or self.space_doors or
                          self.space_drawers):
                raise ValueError(tr("{edge}: a bent front edge needs a front of doors or an open front, without "
                                    "drawers.", edge=name))
            if bend.edge in bend_rules.VERTICAL and front:
                bay = 0 if bend.side == "left" else self.partition_count
                if bay in self.door_bays() and self.door_count > 1:
                    raise ValueError(tr("{edge}: the bay beside a bent front edge takes one door (hinged on its "
                                        "other side) or none.", edge=name))
            if back and self.back_type not in ("surface", "none"):
                raise ValueError(tr("{edge}: a bent back edge needs a back screwed on behind the carcass, or none.",
                                    edge=name))
            side = next((w for w in (first, second) if w in ("left", "right")), "")
            if side and (getattr(self, f"filler_{side}") or getattr(self, f"end_panel_{side}")):
                raise ValueError(tr("{edge}: a bent edge takes no filler or end panel on its side.", edge=name))
            if first == "top":
                if not self.has_top or self.top_rails or self.worktop_thickness or any(self.top_overhangs) \
                        or self.top_back_overhang:
                    raise ValueError(tr("{edge}: a bent top edge needs a top board of the carcass, without a worktop "
                                        "and not reaching past the carcass.", edge=name))
                if self.door_count and self.hinge_side == "top":
                    raise ValueError(tr("{edge}: a door opening upwards hangs on the top; hinge it at a side.",
                                        edge=name))
                if second == "front" and self.handle_type == "gola":
                    raise ValueError(tr("{edge}: a Gola profile runs under the top's front edge.", edge=name))
            if first == "bottom" and (not self.has_bottom or any(self.bottom_overhangs)):
                raise ValueError(tr("{edge}: a bent bottom edge needs a bottom board not reaching past the carcass.",
                                    edge=name))
            if bend.far:
                if bend.bent not in ("left", "right"):
                    raise ValueError(tr("{edge}: only a side runs on to the far side (the top or the bottom it "
                                        "replaces).", edge=name))
                if self.partition_count:
                    raise ValueError(tr("{edge}: the partitions stand on the board the bend replaces; leave them out "
                                        "or give the run a length.", edge=name))
                other = f"{first}_{'right' if side == 'left' else 'left'}"
                if any(b.edge == other for b in bends):
                    raise ValueError(tr("{edge}: the run to the far side meets the other bent edge; give the run a "
                                        "length.", edge=name))
        vertical = [b for b in bends if b.edge in bend_rules.VERTICAL]
        for end in ("front", "back"):
            taken = sum(b.radius + b.run for b in vertical if b.end == end)
            if taken > self.width - 2 * thickness - 100:
                raise ValueError(tr("The bent {end} edges take {taken} mm of the {width} mm width.",
                                    end=tr("front") if end == "front" else tr("back"), taken=f"{taken:g}",
                                    width=f"{self.width:g}"))
        for side in ("left", "right"):
            taken = sum(b.radius for b in vertical if b.side == side)
            if taken + bend_rules.MIN_STRAIGHT > depth:
                raise ValueError(tr("The {side} side keeps too little straight between its bends.",
                                    side=tr("left") if side == "left" else tr("right")))
        for k in (1, self.partition_count) if self.partition_count else ():
            x = evaluate(self._partition_x(k), self.expression_values())
            for bend in vertical:
                reach = bend.radius + bend.extend
                if (bend.side == "left" and k == 1 and x < reach + 20) or \
                        (bend.side == "right" and k == self.partition_count and x + thickness > self.width - reach - 20):
                    raise ValueError(tr("{edge}: the bend reaches a partition; make the first bay wider.",
                                        edge=bend_rules.edge_name(bend.edge)))
        front = {b.side for b in vertical if b.end == "front"}
        if front == {"left", "right"} and not self.partition_count and self.door_count:
            raise ValueError(tr("With both front edges bent the door has no side to hang on; add a partition or "
                                "leave the front open."))

    def _check_bend_hinges(self, parts: tuple) -> None:
        """November 2026: a framed door cannot be rounded with an arc; a door hinged on a side whose top or bottom is
        bent gets its hinges far enough from its ends to keep the plates on the straight part (``bent_hinge_end``),
        refused when the door is too short for that."""
        from .drilling import HINGE_CUP_GAP
        rounded = any(b.edge in ("top_left", "top_right", "bottom_left", "bottom_right")
                      for b in bend_rules.bends_of(self.bends))
        by_role = {p.role: p for p in parts}
        for leaf in self.door_leaves():
            if leaf.framed and rounded:
                raise ValueError(tr("{door}: a framed door cannot follow the arc of the bent edge; choose a slab "
                                    "door.", door=leaf.title))
            need = self.bent_hinge_end(leaf, by_role)
            if need and (need > HINGE_END_RANGE[1] or leaf.size[2] - 2 * need < HINGE_CUP_GAP):
                raise ValueError(tr("{door}: its hinges would sit on the arc of the bent edge; hinge it on the other "
                                    "side or make the bend smaller.", door=leaf.title))

    def bent_hinge_end(self, leaf: "DoorLeaf", parts: dict | None = None) -> float:
        """November 2026: how far from its ends a door's hinges must stand so their plates stay on the straight part
        of a side bent at its top or bottom (0: as the cabinet says)."""
        if not self.bends or leaf.flap or leaf.bifold or leaf.hinge_side not in ("left", "right"):
            return 0.0
        parts = parts if parts is not None else {p.role: p for p in self.parts()}
        upright = parts.get(self.hinge_upright(leaf))
        if upright is None or not any(b.a == 2 for b in upright.bends):
            return 0.0
        low = upright.position[2] + HINGE_PLATE_REACH
        high = upright.position[2] + upright.size[2] - HINGE_PLATE_REACH
        need = max(leaf.position[2] + leaf.size[2] - high, low - leaf.position[2])
        return float(math.ceil(need)) if need > self.hinge_end + 1e-6 else 0.0

    def _front_bends(self) -> dict[str, float]:
        """side -> how far the bend at that vertical front edge takes the front (its radius and run)."""
        if not self.bends:
            return {}
        return {b.side: b.radius + b.run for b in bend_rules.bends_of(self.bends)
                if b.edge in ("front_left", "front_right")}

    def _front_bend(self, end: str) -> float:
        """How far a bend at the top or the bottom front edge takes the front from above (below)."""
        if not self.bends:
            return 0.0
        return next((b.radius + b.run for b in bend_rules.bends_of(self.bends) if b.edge == f"{end}_front"), 0.0)

    def _check_gap_drawers(self) -> None:
        """Drawers in the gaps between the shelves: a gap that is there by the rules, room for the slides."""
        if not self.gap_drawers:
            return
        if self.is_gap or self.is_corner:
            raise ValueError(tr("Drawers between the shelves go into a straight cabinet."))
        for code in self.gap_drawers:
            bay, gap = (code // GAP_CODE, code % GAP_CODE) if isinstance(code, int) else (0, 0)
            if not 1 <= bay <= self.bay_count or not self.bay_upper_zone(bay - 1) or \
                    not 1 <= gap <= self.bay_shelf_count(bay - 1) + 1:
                raise ValueError(tr("Bay {bay} has no gap {gap} between its shelves for a drawer.", bay=bay, gap=gap))
            width = self.bay_clear_widths()[bay - 1]
            if width - 2 * self.slide_clearance <= 2 * self.drawer_box_thickness + 50:
                raise ValueError(tr("The carcass is too narrow for a drawer box."))
            if not self.gap_drawer_slide(bay - 1, gap):
                raise ValueError(tr("The drawer in gap {gap} of bay {bay} needs an inside depth of at least {depth} mm "
                                    "behind its front.", bay=bay, gap=gap, depth=f"{self._least_slide_depth():g}"))
            if self.gap_drawer_depth and self.gap_drawer_depth not in self.gap_drawer_depths(bay - 1, gap):
                raise ValueError(tr("The drawers between the shelves can be {depths} mm deep here.",
                                    depths=", ".join(f"{d:g}" for d in self.gap_drawer_depths(bay - 1, gap))))

    def gap_drawer_slots(self) -> list[tuple[int, int]]:
        """(bay, gap) of every drawer between the shelves: the bay 0-based, the gap 1-based from the bottom."""
        return [(code // GAP_CODE - 1, code % GAP_CODE) for code in self.gap_drawers]

    def gap_door_slots(self) -> set[tuple[int, int]]:
        """(bay, gap) of every gap a door of the door map covers (a drawer there stands behind the door)."""
        return {cell for span in self.gap_door_spans() for cell in (self.gap_door_cells(span) or ())}

    def gap_drawer_code(self, bay: int, gap: int) -> int:
        """The ``gap_drawers`` value of gap ``gap`` (1-based) of bay ``bay`` (0-based)."""
        return (bay + 1) * GAP_CODE + gap

    def gap_of(self, role: str) -> tuple[int, int] | None:
        """(bay, gap) of the gap drawer a part belongs to (its front or a box part); None for any other part."""
        match = GAP_DRAWER_ROLE.fullmatch(role)
        if not match or int(match.group(2)) <= GAP_DRAWER_BASE:
            return None
        bay = int(match.group(1)) - 1 if match.group(1) else 0
        return bay, int(match.group(2)) - GAP_DRAWER_BASE

    def inner_drawer(self, role: str) -> bool:
        """The part belongs to a drawer between the shelves behind a door (of the bay or of the door map), or to a
        drawer in a space behind a door."""
        found = self.gap_of(role)
        if found is None:
            space = self.space_of(role) if self.space_drawers else None
            return space is not None and bool(self.space_door_over(space))
        return bool(self.door_over(*found))

    def door_over(self, bay: int, gap: int) -> str:
        """What closes a gap between the shelves at the front: "rule" (the bay's doors), "overlay" or "inset" (a door
        of the door map), "" nothing."""
        if bay in self.door_bays():
            return "rule"
        if not self.gap_doors or not gap:
            return ""
        for leaf in self.door_leaves():
            if leaf.span and (bay, gap) in (self.gap_door_cells(leaf.span) or ()):
                return leaf.fit
        return ""

    def gap_drawer_depths(self, bay: int, gap: int = 0) -> list[float]:
        """The slide lengths a drawer between the shelves of a bay (0-based) can have, shortest first (its depth)."""
        door = self.door_over(bay, gap) if gap else ("rule" if bay in self.door_bays() else "")
        start = 0.0 if gap and self.gap_front(bay, gap) == "overlay" else \
            self.front_recess + (INNER_DRAWER_SETBACK if door else 0.0) + self.front_thickness + \
            (self.front_thickness if door == "inset" else 0.0)
        inside = self.interior_depth - start
        if self.runner_system is not None:
            runner = self.runner_system
            return [float(length) for length in runner.lengths if length + runner.depth_extra <= inside + 1e-9]
        return [float(length) for length in STANDARD_SLIDE_LENGTHS if length + DRAWER_REAR_CLEARANCE <= inside]

    def gap_drawer_slide(self, bay: int, gap: int = 0) -> float:
        """Length of the slides of a drawer between the shelves (bay 0-based, gap 1-based): its own depth, the
        cabinet's, else the longest that fits; 0 when none fits."""
        depths = self.gap_drawer_depths(bay, gap)
        if not depths:
            return 0.0
        role = f"{self.drawer_identity(bay, GAP_DRAWER_BASE + gap - 1)[1]}_face" if gap else ""
        own = self.overrides_by_role().get(role, {}).get("depth") if gap and self.overrides else None
        for wanted in (own, self.gap_drawer_depth):
            if wanted and float(wanted) in depths:
                return float(wanted)
        return depths[-1]

    def gap_front(self, bay: int, gap: int) -> str:
        """inset | overlay: the front of the drawer in a gap; behind doors it always stays inside the opening."""
        if self.door_over(bay, gap):
            return "inset"
        role = f"{self.drawer_identity(bay, GAP_DRAWER_BASE + gap - 1)[1]}_face"
        own = self.overrides_by_role().get(role, {}).get("front") if self.overrides else None
        return own or self.gap_drawer_front

    def drawer_bottom_of(self, prefix: str) -> str:
        """nailed | groove | rabbet | runner (between the walls on a concealed runner) for a drawer (role prefix)."""
        if self.runner_system is not None and self.runner_system.mount in ("under", "box"):
            return "runner"
        own = self.overrides_by_role().get(f"{prefix}_face", {}).get("bottom") if self.overrides else None
        return own or self.drawer_bottom

    def bottom_joint_depth(self, kind: str) -> float:
        """How deep a drawer's groove or rabbet goes into its walls."""
        limit = DRAWER_BOTTOM_GROOVE if kind == "groove" else DRAWER_BOTTOM_RABBET
        return min(limit, self.drawer_box_thickness / 2)

    def _drawer_blocked(self) -> dict[tuple[str, str], str]:
        """Why a drawer's own front, depth or bottom cannot apply."""
        blocked: dict[tuple[str, str], str] = {}
        table = self.overrides_by_role() if self.overrides else {}
        concealed = self.runner_system is not None and self.runner_system.mount == "under"
        metal = self.metal_box
        for role, own in table.items():
            match = GAP_DRAWER_ROLE.fullmatch(role) or interior_tree.SPACE_DRAWER_ROLE.fullmatch(role)
            if not match or not role.endswith("_face"):
                continue
            if "bottom" in own and concealed:
                blocked[(role, "bottom")] = tr("On a concealed runner the drawer bottom lies between the walls, on the "
                                               "runner.")
            if "bottom" in own and metal:
                blocked[(role, "bottom")] = tr("The bottom of a metal drawer box lies on its metal sides.")
            if "box" in own and metal:
                blocked[(role, "box")] = tr("A metal drawer box comes in the maker's heights: choose the height on "
                                            "the Accessories step.")
            elif "box" in own:
                highest = self.drawer_box_rule(role)
                if highest and float(own["box"]) > highest + 1e-6:
                    blocked[(role, "box")] = tr("The drawer box can be at most {height} mm high here (its front "
                                                "and the slides leave no more).", height=f"{highest:g}")
            space = self.space_of(role)
            if space is not None:               # stage 4: a drawer in a space
                if own.get("front") == "overlay" and self.space_door_over(space):
                    blocked[(role, "front")] = tr("Behind the doors a drawer front stays inside the opening.")
                if "depth" in own and float(own["depth"]) not in self.space_drawer_depths(space):
                    blocked[(role, "depth")] = tr("The drawer can be {depths} mm deep here.", depths=", ".join(
                        f"{d:g}" for d in self.space_drawer_depths(space)) or "0")
                continue
            found = self.gap_of(role)
            if found is None:
                if "depth" in own and float(own["depth"]) not in self.drawer_depths():
                    blocked[(role, "depth")] = tr("The drawer can be {depths} mm deep here.", depths=", ".join(
                        f"{d:g}" for d in self.drawer_depths()) or "0")
                continue
            bay, gap = found
            if own.get("front") == "overlay" and self.door_over(bay, gap):
                blocked[(role, "front")] = tr("Behind the doors a drawer front stays inside the opening.")
            if "depth" in own and float(own["depth"]) not in self.gap_drawer_depths(bay, gap):
                blocked[(role, "depth")] = tr("The drawer can be {depths} mm deep here.", depths=", ".join(
                    f"{d:g}" for d in self.gap_drawer_depths(bay, gap)) or "0")
        return blocked

    def _check_drawer_heights(self) -> None:
        """November 2026: one front pitch per drawer of the block (0 = the common share)."""
        heights = self.drawer_heights
        if not heights:
            return
        if not self.drawer_count:
            object.__setattr__(self, "drawer_heights", ())
            return
        if len(heights) != self.drawer_count:
            raise ValueError(tr("Give one height for every drawer ({count}), from the bottom up.",
                                count=self.drawer_count))
        if any(isinstance(h, bool) or not isinstance(h, (int, float)) or not math.isfinite(h) or h < 0
               for h in heights):
            raise ValueError(tr("A drawer height is a length in mm (0 = the common share)."))
        if any(0 < h < MIN_DRAWER_FRONT for h in heights):
            raise ValueError(tr("A drawer front is at least {minimum} mm high.", minimum=f"{MIN_DRAWER_FRONT:g}"))
        if not self.auto_drawers:
            if all(h == self.drawer_height for h in heights):     # the same as all equal: one way to write it
                object.__setattr__(self, "drawer_heights", ())
            return
        zone = self.drawer_zone_height()
        fixed = sum(heights)
        shares = heights.count(0)
        if shares:
            if (zone - fixed) / shares < MIN_DRAWER_FRONT - 1e-6:
                raise ValueError(tr("The drawers given leave {rest} mm for the others: too little. The front is "
                                    "{zone} mm.", rest=f"{max(zone - fixed, 0):.0f}", zone=f"{zone:.0f}"))
            if shares == len(heights):
                object.__setattr__(self, "drawer_heights", ())
        elif abs(fixed - zone) > 0.5:
            raise ValueError(tr("The drawer heights add up to {total} mm, the front is {zone} mm: leave one drawer "
                                "at 0 (it takes the rest) or make them add up.", total=f"{fixed:g}",
                                zone=f"{zone:.0f}"))

    def drawer_zone_height(self) -> float:
        """The height the drawer block divides among its drawers (mm): the whole front, or what the niches leave."""
        values = self.expression_values()
        return float(evaluate(self._zone_total(), values))

    def drawer_pitches(self) -> list[float]:
        """The front pitch of every drawer of the block, from the bottom up (mm)."""
        values = self.expression_values()
        return [round(float(evaluate(self._drawer_pitch(k), values)), 3) for k in range(self.drawer_count)]

    def drawer_box_rule(self, face_role: str) -> float:
        """The wall height of a drawer's box by the rule (as high as its front allows); 0 when there is none."""
        rule = replace(self, overrides=tuple(o for o in self.overrides if o.key != "box"))
        side = next((p for p in rule.parts() if p.role == face_role.removesuffix("_face") + "_side_l"), None)
        return round(side.size[2], 1) if side is not None else 0.0

    def drawer_depths(self) -> list[float]:
        """November 2026: the slide lengths a drawer of the block can have, shortest first (its depth)."""
        inside = self.interior_depth - self.front_recess
        if self.runner_system is not None:
            runner = self.runner_system
            return [float(v) for v in runner.lengths if v + runner.depth_extra <= inside + 1e-9]
        return [float(v) for v in STANDARD_SLIDE_LENGTHS if v + DRAWER_REAR_CLEARANCE <= inside + 1e-9]

    def block_drawer_slide(self, role: str) -> float:
        """The slide length of a drawer of the block (its front's role): its own depth, else the cabinet's."""
        own = self.overrides_by_role().get(role, {}).get("depth") if self.overrides else None
        if own and float(own) in self.drawer_depths():
            return float(own)
        return float(self.drawer_slide_length_resolved)

    def _least_slide_depth(self) -> float:
        if self.runner_system is not None:
            return float(self.runner_system.lengths[0] + self.runner_system.depth_extra)
        return float(STANDARD_SLIDE_LENGTHS[0] + DRAWER_REAR_CLEARANCE)

    def drawer_slides(self) -> dict[float, int]:
        """Slide (runner) length -> number of drawers on it: the drawer block and the drawers between the shelves."""
        parts = {p.role: p for p in self.parts()}
        runner = self.runner_system
        adjust = runner.box_length if runner is not None and runner.box_length else 0.0
        result: dict[float, int] = {}
        for _, prefix in self.drawer_boxes():
            length = round(parts[f"{prefix}_side_l"].size[1] - adjust, 3)
            length = int(length) if float(length).is_integer() else length
            result[length] = result.get(length, 0) + 1
        return result

    def _check_runner(self, inside: float) -> None:
        """Stage F: drawers on a supplier's runners take its lengths, depth and drawer sides."""
        runner = self.runner_system
        lengths = ", ".join(f"{v:g}" for v in runner.lengths)
        if self.drawer_slide_length and not any(abs(self.drawer_slide_length - v) < 1e-6 for v in runner.lengths):
            raise ValueError(tr("{runner} runners come in {lengths} mm.", runner=runner.title, lengths=lengths))
        if self.drawer_slide_length and self.drawer_slide_length + runner.depth_extra > inside + 1e-9:
            raise ValueError(tr("A {length} mm {runner} runner needs an inside depth of at least {depth} mm.",
                                length=f"{self.drawer_slide_length:g}", runner=runner.title,
                                depth=f"{self.drawer_slide_length + runner.depth_extra:g}"))
        if not self.drawer_slide_length_resolved:
            raise ValueError(tr("Drawers on {runner} runners need an inside depth of at least {depth} mm.",
                                runner=runner.title, depth=f"{runner.lengths[0] + runner.depth_extra:g}"))
        if runner.max_side and self.drawer_box_thickness > runner.max_side + 1e-9:
            raise ValueError(tr("{runner} runners take drawer sides of at most {maximum} mm.", runner=runner.title,
                                maximum=f"{runner.max_side:g}"))
        if self.slide_clearance < 0:
            raise ValueError(tr("The drawer sides are too thick for {runner} runners.", runner=runner.title))
        if runner.mount == "under" and runner.bottom_recess and \
                runner.bottom_recess + self.back_thickness >= self.drawer_box_height_min - 1e-9:
            raise ValueError(tr("The drawer is too low for the bottom of a drawer on {runner} runners.",
                                runner=runner.title))

    def _check_box(self, runner) -> None:
        """November 2026: a metal drawer box takes its own heights, loads, colours and board thicknesses; its drawers
        do not go behind doors yet (the maker's in-box drawers have a metal front)."""
        box = runner.box
        if self.box_height and self.box_height not in [h.key for h in box.heights]:
            raise ValueError(tr("{system} comes in these heights: {heights}.", system=runner.title,
                                heights=", ".join(h.key for h in box.heights)))
        if self.box_colour and box.colours and self.box_colour not in [c[0] for c in box.colours]:
            raise ValueError(tr("{system} comes in these colours: {colours}.", system=runner.title,
                                colours=", ".join(c[0] for c in box.colours)))
        loads = box.loads()
        if loads != (0.0,) and not any(abs(self.box_load - load) < 1e-6 for load in loads):
            raise ValueError(tr("{system} carries {loads} kg.", system=runner.title,
                                loads=" / ".join(f"{load:g}" for load in loads)))
        if box.thickness and not any(abs(self.drawer_box_thickness - t) < 1e-6 for t in box.thickness):
            raise ValueError(tr("The bottom and the back of a {system} drawer are {thicknesses} mm thick: set the "
                                "drawer box board to one of them.", system=runner.title,
                                thicknesses=" / ".join(f"{t:g}" for t in box.thickness)))
        for code in self.gap_drawers:
            bay, gap = (code // GAP_CODE, code % GAP_CODE) if isinstance(code, int) else (0, 0)
            if bay >= 1 and gap >= 1 and self.door_over(bay - 1, gap):
                raise ValueError(tr("{system} drawers do not go behind doors yet (gap {gap} of bay {bay}): take the "
                                    "door off the gap or choose another runner.", system=runner.title, bay=bay,
                                    gap=gap))

    def box_height_of(self, prefix: str):
        """November 2026: the height (``suppliers.BoxHeight``) a drawer in a metal drawer box is built with (role
        prefix ``drawer_1``); None for a wooden box."""
        runner = self.runner_system
        if runner is None or runner.box is None:
            return None
        side = next((p for p in self.parts() if p.role == f"{prefix}_side_l"), None)
        if side is None:
            return None
        return next((h for h in runner.box.heights if abs(h.side - side.size[2]) < 1e-6), runner.box.heights[0])

    @property
    def metal_box(self) -> bool:
        """The drawers are metal drawer boxes (their sides bought, the runners in them)."""
        return self.runner_system is not None and self.runner_system.box is not None

    @property
    def drawer_box_height_min(self) -> float:
        """The lowest drawer box of the cabinet (its side height plus the bottom), for the runner checks."""
        heights = [p.size[2] for p in self.parts() if p.group == "drawer" and p.role.endswith("_side_l")]
        return min(heights) if heights else math.inf

    def _check_sliding(self) -> None:
        """Sliding doors: what the track system cannot carry is refused here; what only works badly (a heavy or a
        narrow door, a drawer that cannot pass an opening) is a warning of the drilling plan."""
        if self.door_system not in DOOR_SYSTEMS:
            raise ValueError(tr("The doors are hinged or sliding."))
        if self.sliding_pull not in SLIDING_PULLS:
            raise ValueError(tr("A sliding door has a flush pull or none."))
        if not isinstance(self.sliding_soft_close, bool):
            raise ValueError(tr("sliding_soft_close must be true or false."))
        _length("sliding_overlap", self.sliding_overlap, allow_zero=True)
        spec = self.sliding_spec
        if not self.sliding:
            return
        if self.sliding_maker is not None and self.sliding_maker.buildable:
            raise ValueError(self.sliding_maker.buildable)
        overlap = self.sliding_overlap_mm
        if not MIN_OVERLAP <= overlap <= MAX_OVERLAP:
            raise ValueError(tr("Sliding doors overlap by {low} to {high} mm.", low=f"{MIN_OVERLAP:g}",
                                high=f"{MAX_OVERLAP:g}"))
        if not MIN_SLIDING_DOORS <= self.door_count <= MAX_SLIDING_DOORS:
            raise ValueError(tr("A sliding cabinet has {low} to {high} doors.", low=MIN_SLIDING_DOORS,
                                high=MAX_SLIDING_DOORS))
        if self.unit_type != "cabinet" or self.corner_type != "none" or self.has_niche:
            raise ValueError(tr("Sliding doors run along a straight cabinet: not on a corner unit, an appliance niche "
                                "or a slot."))
        if self.drawer_count:
            raise ValueError(tr("Sliding doors close the whole front: put the drawers inside, between the shelves "
                                "(the gap map), not below the doors."))
        if self.gap_doors:
            raise ValueError(tr("Sliding doors close the whole front: the door map is for hinged doors."))
        low, high = spec.thickness
        if not low - 1e-6 <= self.front_thickness <= high + 1e-6:
            raise ValueError(tr("{system} carries doors {low}–{high} mm thick.", system=tr(spec.name),
                                low=f"{low:g}", high=f"{high:g}"))
        width = sliding_door_width(self.width - 2 * self.panel_thickness - 2 * spec.side_gap, self.door_count, overlap)
        if width < spec.min_width - 1e-6:
            raise ValueError(tr("{count} sliding doors would be {width} mm wide; {system} needs at least {minimum} mm. "
                                "Choose fewer doors or a wider cabinet.", count=self.door_count, width=f"{width:.0f}",
                                system=tr(spec.name), minimum=f"{spec.min_width:g}"))
        if self.interior_depth - spec.track_depth < MIN_SLIDING_INSIDE:
            raise ValueError(tr("The double track takes the front {track} mm of the carcass; at least {inside} mm must "
                                "stay behind it. Make the cabinet deeper.", track=f"{spec.track_depth:g}",
                                inside=f"{MIN_SLIDING_INSIDE:g}"))

    @property
    def sliding(self) -> bool:
        """Sliding doors (``door_system``) and doors to slide."""
        return self.door_system == "sliding" and self.door_count > 0

    @property
    def sliding_spec(self) -> SlidingSystem:
        """The track system's sizes: the maker's (its document's values, Freeniture's generic ones where it gives
        none) or Freeniture's generic system."""
        generic = sliding_system_of(self.sliding_system)
        if self.sliding_maker is None:
            return generic
        from .sliding import spec_from
        return spec_from(self.sliding_maker, generic, float(self.panel_thickness))

    @property
    def sliding_overlap_mm(self) -> float:
        return overlap_of(self.sliding_spec, self.sliding_overlap)

    @property
    def sliding_generic(self) -> bool:
        """The sliding doors are sized by Freeniture's generic values (no maker's document)."""
        return self.sliding and self.sliding_maker is None

    def _sliding_expressions(self, k: int) -> tuple[str, str, str, str, str]:
        """(x, y, z, width, height) of sliding door k (0-based from the left): between the sides, in its channel."""
        spec, n, overlap = self.sliding_spec, self.door_count, _mm(self.sliding_overlap_mm)
        side = _mm(spec.side_gap) if spec.side_gap else ""
        clear = f"Width - 2*PanelThickness - 2*{side}" if side else "Width - 2*PanelThickness"
        width = f"(({clear} + {n - 1}*{overlap})/{n})"
        start = f"PanelThickness + {side}" if side else "PanelThickness"
        x = f"{start} + {k}*({width} - {overlap})" if k else start
        rear = sliding_tracks(n)[k] == "rear"
        y = _mm(spec.setback + (spec.pitch if rear else 0.0))
        z = f"PlinthHeight + PanelThickness + {_mm(spec.bottom)}"
        height = f"(Height - PlinthHeight - 2*PanelThickness - {_mm(spec.top + spec.bottom)})"
        return x, y, z, width, height

    def _sliding_leaves(self) -> list[DoorLeaf]:
        values = self.expression_values()
        leaves = []
        for k, track in enumerate(sliding_tracks(self.door_count)):
            x, y, z, width, height = (evaluate(e, values) for e in self._sliding_expressions(k))
            leaves.append(DoorLeaf(k + 1, f"door_{k + 1}", (x, y, z), (width, self.front_thickness, height),
                                   "sliding", self.door_style == "framed", 0, index=k,
                                   label=tr("Door {number}", number=k + 1), track=track))
        return leaves

    def _check_hinges(self) -> None:
        """Doors whose hinges could not be drilled: no upright behind a middle door, a stile too narrow for the cup."""
        if self.sliding:
            return                      # no hinges: the track carries the doors
        if self.door_count > MAX_BAY_DOORS and not self.is_corner:
            # A third door would hang between two others, with no side or partition behind it for its hinges.
            raise ValueError(tr("Every door hinges on a side or a partition: without partitions a cabinet has 0, 1 "
                                "or 2 doors; add partitions for more."))
        if self.hinge_system is not None and self.door_leaves() and self.hinge_angle not in self.hinge_system.angles:
            raise ValueError(tr("{hinge} hinges open {angles}°; choose one of these opening angles.",
                                hinge=self.hinge_system.title,
                                angles="/".join(str(a) for a in self.hinge_system.angles)))
        if self.door_style == "framed" and self.door_leaves():
            from .drilling import framed_hinge_minimum
            if self.frame_width < framed_hinge_minimum(self.hinge_angle, self) - 1e-9:
                raise ValueError(tr("The Ø35 hinge cup needs a frame of at least {minimum} mm on a framed door.",
                                    minimum=f"{framed_hinge_minimum(self.hinge_angle, self):g}"))

    def _check_stage_c(self) -> None:
        """Bays, backs, corners, fillers and worktops: what cannot be built is refused here."""
        bays = self.bay_count
        if self.bay_widths and len(self.bay_widths) != self.partition_count:
            raise ValueError(tr("Give one width for each bay except the last ({count} values).",
                                count=self.partition_count))
        if self.shelf_layouts:
            if len(self.shelf_layouts) != bays:
                raise ValueError(tr("Give a shelf layout for each of the {count} bays.", count=bays))
            if self.is_corner or self.is_gap:
                raise ValueError(tr("Shelf layouts are for straight cabinets; a corner unit takes a number of "
                                    "shelves."))
            self._check_shelf_layouts()
        if self.bay_shelves:
            if len(self.bay_shelves) != bays:
                raise ValueError(tr("Give a number of shelves for each of the {count} bays.", count=bays))
            for count in self.bay_shelves:
                _integer(count, 0, 100, tr("The number of shelves must be a whole number from 0 to 100."))
        if self.partition_count and self.door_count > MAX_BAY_DOORS and not self.door_system == "sliding":
            raise ValueError(tr("With partitions every bay has 0, 1 or 2 doors."))
        if self.bay_widths and any(w < MIN_BAY_WIDTH for w in self.bay_widths):
            raise ValueError(tr("A bay must be at least {minimum} mm wide.", minimum=f"{MIN_BAY_WIDTH:g}"))
        if self.partition_count and min(self.bay_clear_widths()) < MIN_BAY_WIDTH - 1e-6:
            raise ValueError(tr("The cabinet is too narrow for {count} partitions; every bay needs at least "
                                "{minimum} mm.", count=self.partition_count, minimum=f"{MIN_BAY_WIDTH:g}"))
        if self.back_type == "groove":
            if self.back_thickness > MAX_GROOVED_BACK:
                raise ValueError(tr("A back in a groove can be at most {maximum} mm thick; screw a thicker back on.",
                                    maximum=f"{MAX_GROOVED_BACK:g}"))
            for name, value, (low, high) in (("back_groove_depth", self.back_groove_depth, BACK_GROOVE_RANGE),
                                             ("back_groove_setback", self.back_groove_setback, BACK_SETBACK_RANGE)):
                if not low <= value <= high:
                    raise ValueError(tr("{name} must be {low}–{high} mm.", name=tr(BACK_SIZE_NAMES[name]),
                                        low=f"{low:g}", high=f"{high:g}"))
            if self.groove_depth < 4:
                raise ValueError(tr("The carcass boards are too thin for a back groove."))
            if self.depth <= self.back_groove_setback + self.back_thickness + 50:
                raise ValueError(tr("The cabinet is too shallow for a back in a groove."))
        if self.back_type == "rabbet":
            most = round(BACK_RABBET_SHARE * self.panel_thickness, 1)
            if not 3 <= self.back_rabbet_depth <= most + 1e-6:
                raise ValueError(tr("A rabbet is 3 mm to 60 % of the board's thickness deep: at most {most} mm in "
                                    "{thickness} mm boards ({depth} mm given).", most=f"{most:g}",
                                    thickness=f"{self.panel_thickness:g}", depth=f"{self.back_rabbet_depth:g}"))
            if self.back_thickness > self.panel_thickness:
                raise ValueError(tr("A back in a rabbet is at most as thick as the carcass boards; screw a thicker "
                                    "back on."))
            if self.depth <= self.back_thickness + 50:
                raise ValueError(tr("The cabinet is too shallow for a back in a rabbet."))
        filler_total = (self.filler_left, self.filler_right, self.filler_top)
        if any(f and not FILLER_RANGE[0] <= f <= FILLER_RANGE[1] for f in filler_total):
            raise ValueError(tr("A filler strip must be {low}–{high} mm wide (0 = none).",
                                low=f"{FILLER_RANGE[0]:g}", high=f"{FILLER_RANGE[1]:g}"))
        if self.worktop_thickness and not WORKTOP_RANGE[0] <= self.worktop_thickness <= WORKTOP_RANGE[1]:
            raise ValueError(tr("The worktop must be {low}–{high} mm thick (0 = no worktop).",
                                low=f"{WORKTOP_RANGE[0]:g}", high=f"{WORKTOP_RANGE[1]:g}"))
        if self.worktop_overhang > MAX_WORKTOP_OVERHANG:
            raise ValueError(tr("The worktop overhang must be 0–{maximum} mm.", maximum=f"{MAX_WORKTOP_OVERHANG:g}"))
        if self.worktop_thickness and self.filler_top:
            raise ValueError(tr("A cabinet under a worktop has no filler up to the ceiling."))
        self._check_cutout()
        if self.corner_type == "none":
            return
        if self.partition_count or self.drawer_count:
            raise ValueError(tr("Corner units have no partitions or drawers."))
        if self.door_overlay == "inset":
            raise ValueError(tr("Corner units take full or half overlay fronts."))
        if self.corner_type == "l_shape":
            if self.door_count not in (0, 2):
                raise ValueError(tr("An L-shaped corner is open or has a pair of bi-fold doors."))
            if self.door_style != "slab" or self.handle_type not in ("bar", "knob"):
                raise ValueError(tr("An L-shaped corner takes flat doors with a bar handle or a knob."))
            if self.back_type != "surface":
                raise ValueError(tr("An L-shaped corner has backs screwed on."))
            if self.filler_left or self.filler_right or self.filler_top:
                raise ValueError(tr("An L-shaped corner stands between two walls; it has no fillers."))
            arm = self.depth + self.front_thickness + MIN_FRONT + 2 * self.front_gap
            if self.width < arm or self.corner_width < arm:
                raise ValueError(tr("Both arms of an L-shaped corner must be at least {minimum} mm long.",
                                    minimum=f"{math.ceil(arm):g}"))
            return
        if self.door_count > 1:
            raise ValueError(tr("A blind corner has one door."))
        if self.blind_width < self.panel_thickness + 100 or self.width - self.blind_width < MIN_FRONT + self.panel_thickness:
            raise ValueError(tr("The blind part must leave at least {minimum} mm for the door.",
                                minimum=f"{MIN_FRONT + self.panel_thickness:g}"))
        if self.corner_filler and not FILLER_RANGE[0] <= self.corner_filler <= FILLER_RANGE[1]:
            raise ValueError(tr("A filler strip must be {low}–{high} mm wide (0 = none).",
                                low=f"{FILLER_RANGE[0]:g}", high=f"{FILLER_RANGE[1]:g}"))
        if (self.filler_left if self.corner_side == "left" else self.filler_right):
            raise ValueError(tr("The blind side of a blind corner stands against the other run, not a wall; it has "
                                "no wall filler."))

    def _normalise_cutout(self) -> None:
        """November 2026: one way to write every cut-out: no cut-out is a rectangle; a round one is as deep as wide."""
        if self.cutout_shape not in CUTOUT_SHAPES:
            raise ValueError(tr("A cut-out is a rectangle, round or an ellipse."))
        set_ = object.__setattr__
        if self.cutout == "none":
            set_(self, "cutout_shape", "rect")
        elif self.cutout_shape == "round" and isinstance(self.cutout_width, (int, float)) \
                and not isinstance(self.cutout_width, bool):
            set_(self, "cutout_depth", self.cutout_width)

    def _check_cutout(self) -> None:
        if self.cutout not in CUTOUT_TYPES:
            raise ValueError(tr("The cut-out must be none, a sink or a hob."))
        for name in ("cutout_width", "cutout_depth", "cutout_position"):
            _length(name, getattr(self, name), allow_zero=name == "cutout_position")
        if self.cutout == "none":
            return
        if not self.worktop_thickness:
            raise ValueError(tr("A sink or hob cut-out needs a worktop on the cabinet."))
        if self.is_corner:
            raise ValueError(tr("Corner units take no sink or hob cut-out."))
        if min(self.cutout_width, self.cutout_depth) < MIN_CUTOUT:
            raise ValueError(tr("A cut-out must be at least {minimum} mm each way.", minimum=f"{MIN_CUTOUT:g}"))
        if self.cutout_width > MAX_CUTOUT_WIDTH:
            raise ValueError(tr("A cut-out can be at most {maximum} mm wide: a worktop slab must reach past it.",
                                maximum=f"{MAX_CUTOUT_WIDTH:g}"))
        if self.cutout_shape == "ellipse" and max(self.cutout_width, self.cutout_depth) > \
                MAX_CUTOUT_ASPECT * min(self.cutout_width, self.cutout_depth) + 1e-6:
            raise ValueError(tr("An elliptic cut-out is at most {ratio} times as wide as deep (or as deep as wide).",
                                ratio=f"{MAX_CUTOUT_ASPECT:g}"))
        low, high = self.cutout_span()
        t = self.panel_thickness
        if low < t - 1e-6 or high > self.width - t + 1e-6:
            raise ValueError(tr("The cut-out must stay between the cabinet sides ({width} mm inside).",
                                width=f"{self.width - 2 * t:g}"))
        if self.cutout_depth > self.worktop_depth - 2 * MIN_CUTOUT_EDGE:
            raise ValueError(tr("The cut-out leaves less than {edge} mm of worktop at the front or the back.",
                                edge=f"{MIN_CUTOUT_EDGE:g}"))
        if self.top_rails and self.partition_count:
            raise ValueError(tr("A cabinet under a sink or hob has a front and a back rail instead of a top, so it "
                                "takes no partitions; put the bays in a cabinet beside it."))
        if self.top_rails and self.back_type in ("groove", "rabbet"):
            raise ValueError(tr("A cabinet under a sink or hob has no top to hold a back in a groove; screw the back "
                                "on or leave it open."))
        values = self.expression_values()
        for k in range(1, self.partition_count + 1):
            left = evaluate(self._partition_x(k), values)
            if left < high and left + t > low:
                raise ValueError(tr("A partition cannot stand under the sink or hob cut-out ({low}–{high} mm from "
                                    "the left side); move the cut-out or the partition.", low=f"{low:g}",
                                    high=f"{high:g}"))

    # --- stage K+: decor end panels, worktop overhangs at the back and the ends --------------------
    def _normalise_ends(self) -> None:
        """One way to write every unit: a slot has no end panels; overhangs only where they can apply."""
        for name in END_PANEL_ROLES:
            if not isinstance(getattr(self, name), bool):
                raise ValueError(tr("The decor end panel options must be true or false."))
        for name in ("worktop_back_overhang", "worktop_end_overhang", "end_panel_thickness"):
            _length(name, getattr(self, name), allow_zero=True)
        set_ = object.__setattr__
        _length("duct_diameter", self.duct_diameter, allow_zero=True)
        if self.unit_type == "gap":
            for name in END_PANEL_ROLES:
                set_(self, name, False)
            set_(self, "duct_diameter", 0)
        if not (isinstance(self.worktop_thickness, (int, float)) and self.worktop_thickness):
            set_(self, "worktop_back_overhang", 0)
            set_(self, "worktop_end_overhang", 0)
        if not (self.end_panel_left or self.end_panel_right):
            set_(self, "worktop_end_overhang", 0)
        if not (self.end_panel_left or self.end_panel_right or self.end_panel_back):
            set_(self, "end_panel_thickness", 0)     # November 2026: no decor panel, no thickness of its own

    def _check_ends(self) -> None:
        if self.duct_diameter:
            if not 50 <= self.duct_diameter <= 300:
                raise ValueError(tr("The duct is 0 (none) or 50–300 mm across."))
            if self.is_corner or self.partition_count:
                raise ValueError(tr("A duct goes through a straight cabinet without partitions."))
            if self.duct_diameter + 2 * MIN_DUCT_EDGE > min(self.width - 2 * self.panel_thickness,
                                                             self.interior_depth):
                raise ValueError(tr("The cabinet is too small for a {duct} mm duct.",
                                    duct=f"{self.duct_diameter:g}"))
        if not (self.end_panel_left or self.end_panel_right or self.end_panel_back or self.worktop_back_overhang):
            return
        if self.worktop_back_overhang > MAX_BACK_OVERHANG:
            raise ValueError(tr("The worktop can reach at most {maximum} mm beyond the back.",
                                maximum=f"{MAX_BACK_OVERHANG:g}"))
        if self.worktop_end_overhang > MAX_END_OVERHANG:
            raise ValueError(tr("The worktop can reach at most {maximum} mm beyond a decor end panel.",
                                maximum=f"{MAX_END_OVERHANG:g}"))
        low, high = END_PANEL_THICKNESS_RANGE
        if self.end_panel_thickness and not low - 1e-6 <= self.end_panel_thickness <= high + 1e-6:
            raise ValueError(tr("A decor panel's own thickness is {low}–{high} mm (0 = as thick as the doors).",
                                low=f"{low:g}", high=f"{high:g}"))
        if self.corner_type == "l_shape" and (self.end_panel_left or self.end_panel_right or self.end_panel_back
                                              or self.worktop_back_overhang):
            raise ValueError(tr("An L-shaped corner stands between two walls; it has no decor end panels and no "
                                "worktop beyond its back."))
        for side in ("left", "right"):
            if not getattr(self, f"end_panel_{side}"):
                continue
            if getattr(self, f"filler_{side}"):
                raise ValueError(tr("A side has either a filler strip to the wall or a decor end panel, not both."))
        if self.end_panel_back:
            if self.back_type != "surface":
                raise ValueError(tr("A decor back panel is screwed on through the cabinet's back: choose a back "
                                    "screwed on."))
            if self.has_niche:
                raise ValueError(tr("An appliance cabinet keeps its back open for the air; it takes no decor back "
                                    "panel."))

    @property
    def end_thickness(self) -> float:
        """Thickness of a decor end or back panel: the door board, or (November 2026) its own."""
        return float(self.end_panel_thickness or self.front_thickness)

    @property
    def _end_board(self) -> str:
        """November 2026: the expression of a decor panel's thickness (the door board, as before, when it has none of
        its own)."""
        return "EndPanelThickness" if self.end_panel_thickness else "FrontThickness"

    @property
    def outer_left(self) -> float:
        """From the left side of the carcass to the outer left edge of the unit: filler or decor end panel."""
        return float(self.filler_left) + (self.end_thickness if self.end_panel_left else 0.0) + \
            max(float(self.top_left_overhang), float(self.bottom_left_overhang))

    @property
    def outer_right(self) -> float:
        return float(self.filler_right) + (self.end_thickness if self.end_panel_right else 0.0) + \
            max(float(self.top_right_overhang), float(self.bottom_right_overhang))

    @property
    def outer_back(self) -> float:
        """From the carcass front to the outer back: the depth, plus a decor back panel."""
        return float(self.depth) + (self.end_thickness if self.end_panel_back else 0.0)

    def _add_end_panels(self, add) -> None:
        """Decor end panels on the visible ends (floor to top, flush with the doors) and over the back."""
        if not (self.end_panel_left or self.end_panel_right or self.end_panel_back):
            return
        flush = self.has_fronts and not self.inset
        front_y = "0 mm - FrontThickness" if flush else "0 mm"
        depth = "Depth + FrontThickness" if flush else "Depth"
        fb = FRONT_BAND_THICKNESS
        board = self._end_board         # November 2026: the panels' own thickness; the doors' plane stays
        for side, x, name in (("left", f"0 mm - {board}", tr("Left decor end panel")),
                              ("right", "Width", tr("Right decor end panel"))):
            if getattr(self, f"end_panel_{side}"):
                add(f"End_Panel_{side.capitalize()}", f"end_panel_{side}", (board, depth, "Height"),
                    (x, front_y, "0 mm"), "X", self.front_material, name, "end_panel", (("Y", 2), ("Z", 2)), fb,
                    "Z")
        if self.end_panel_back:
            width = _plus("Width", *((board,) if self.end_panel_left else ()),
                          *((board,) if self.end_panel_right else ()))
            x = f"0 mm - {board}" if self.end_panel_left else "0 mm"
            add("End_Panel_Back", "end_panel_back", (width, board, "Height"), (x, "Depth", "0 mm"), "Y",
                self.front_material, tr("Decor back panel"), "end_panel", (("X", 2), ("Z", 2)), fb, "Z")

    # --- stage K: appliance slots and appliance niches ---------------------------------------
    def _normalise_kitchen(self) -> None:
        """One way to write every unit: options that do not apply to a slot or a niche cabinet take defaults."""
        for name in ("unit_type", "appliance", "niche_front", "niche_appliances", "cutout_appliance"):
            if not isinstance(getattr(self, name), str):
                raise ValueError(tr("The appliance fields must be text."))
        if self.unit_type not in UNIT_TYPES:
            raise ValueError(tr("The unit must be a cabinet or an appliance slot."))
        if self.niche_front not in NICHE_FRONTS:
            raise ValueError(tr("An appliance niche is open or behind a door."))
        set_ = object.__setattr__
        set_(self, "appliance_size", parse_list(self.appliance_size))
        set_(self, "niche_heights", parse_list(self.niche_heights))
        set_(self, "appliance", self.appliance.strip())
        set_(self, "cutout_appliance", self.cutout_appliance.strip() if self.cutout != "none" else "")
        if self.unit_type == "gap":
            for name, value in (("shelf_count", 0), ("drawer_count", 0), ("drawer_height", 0), ("partition_count", 0),
                                ("bay_widths", ()), ("bay_shelves", ()), ("drawer_bays", ()), ("corner_type", "none"),
                                ("back_type", "surface"), ("base_type", "plinth"), ("filler_left", 0),
                                ("filler_right", 0), ("filler_top", 0), ("cutout", "none"), ("cutout_appliance", ""),
                                ("niche_heights", ()), ("door_style", "slab"), ("door_overlay", "full"),
                                ("model_holes", False)):
                set_(self, name, value)
            if not self.door_count:          # a plinth stands only in front of a decor front panel
                set_(self, "plinth_height", 0)
        else:
            set_(self, "appliance", "")
            set_(self, "appliance_size", ())
        if not self.niche_heights:
            for name, value in (("niche_bottom", 0), ("niche_front", "open"), ("niche_split", 0),
                                ("niche_appliances", "")):
                set_(self, name, value)
            return
        keys = list(appliance_keys(self.niche_appliances))[:len(self.niche_heights)]
        keys += [""] * (len(self.niche_heights) - len(keys))
        set_(self, "niche_appliances", LIST_SEPARATOR.join(keys) if any(keys) else "")
        set_(self, "drawer_position", "bottom")
        set_(self, "drawer_height", 0)
        if self.niche_front != "door":
            set_(self, "niche_split", 0)
        numbers = [self.niche_bottom, self.height, self.plinth_height, self.panel_thickness, *self.niche_heights]
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in numbers):
            return                            # reported by the checks below
        if not self.niche_top_board:
            set_(self, "door_count", 0)       # the niche reaches the top: no doors or shelves above it
            set_(self, "shelf_count", 0)
        if not self.niche_floor_board:
            set_(self, "drawer_count", 0)     # the niche starts on the bottom: no drawers below it

    @property
    def is_gap(self) -> bool:
        return self.unit_type == "gap"

    @property
    def has_niche(self) -> bool:
        return bool(self.niche_heights)

    @property
    def niche_door(self) -> bool:
        return self.has_niche and self.niche_front == "door"

    @property
    def niche_open_bottom(self) -> bool:
        """A niche from the very bottom (a hood under a wall cabinet): the cabinet has no bottom panel."""
        return self.has_niche and abs(self.niche_bottom) < 1e-6

    @property
    def niche_top_z(self) -> float:
        """Underside of the board above the niches (the top panel when they reach it)."""
        return self.niche_bottom + sum(self.niche_heights) + (len(self.niche_heights) - 1) * self.panel_thickness

    @property
    def niche_floor_board(self) -> bool:
        """The niches stand on their own board (not on the bottom panel, not open at the bottom)."""
        t = self.panel_thickness
        return self.has_niche and not self.niche_open_bottom and \
            abs(self.niche_bottom - (self.plinth_height + t)) > 1e-6

    @property
    def niche_top_board(self) -> bool:
        """A board closes the niches at the top (they do not reach the top panel)."""
        return self.has_niche and self.height - self.panel_thickness - self.niche_top_z > 1e-6

    @property
    def niche_blind(self) -> bool:
        """A fixed front panel closes the zone below the niche when it has no drawers."""
        return self.niche_floor_board and not self.drawer_count

    @property
    def niche_door_count(self) -> int:
        if not self.niche_door:
            return 0
        return 2 if self.niche_split else 1

    def niche_levels(self) -> list[tuple[float, float]]:
        """(bottom, top) of the clear opening of every niche, from the bottom up."""
        levels, z = [], float(self.niche_bottom)
        for height in self.niche_heights:
            levels.append((z, z + height))
            z += height + self.panel_thickness
        return levels

    def _check_kitchen(self) -> None:
        t = self.panel_thickness
        if self.is_gap:
            if self.door_count > 1:
                raise ValueError(tr("An appliance slot has no doors; it can have one decor front panel (a fully "
                                    "integrated appliance)."))
            if self.appliance_size and (len(self.appliance_size) != 3 or min(self.appliance_size) <= 0):
                raise ValueError(tr("The appliance size is width;height;depth in mm."))
            return
        if not self.has_niche:
            return
        if self.corner_type != "none" or self.partition_count:
            raise ValueError(tr("An appliance cabinet is a straight cabinet without partitions."))
        if len(self.niche_heights) > MAX_NICHES:
            raise ValueError(tr("An appliance cabinet has one or two niches."))
        if any(h < MIN_NICHE for h in self.niche_heights):
            raise ValueError(tr("A niche must be at least {minimum} mm high.", minimum=f"{MIN_NICHE:g}"))
        if self.niche_door and len(self.niche_heights) > 1:
            raise ValueError(tr("A furniture door covers one niche only."))
        if self.back_type in ("groove", "rabbet"):
            raise ValueError(tr("An appliance cabinet has its back screwed on (or none): the back stays open "
                                "behind the appliance."))
        if self.door_overlay == "inset":
            raise ValueError(tr("An appliance cabinet takes overlay fronts."))
        _length("niche_bottom", self.niche_bottom, allow_zero=True)
        _length("niche_split", self.niche_split, allow_zero=True)
        if self.niche_open_bottom:
            if self.plinth_height:
                raise ValueError(tr("A niche from the very bottom (a hood) needs a cabinet without a plinth."))
        elif self.niche_bottom < self.plinth_height + t - 1e-6:
            raise ValueError(tr("The niche starts below the bottom panel; it must start at {minimum} mm or higher.",
                                minimum=f"{self.plinth_height + t:g}"))
        elif self.niche_floor_board and self.niche_bottom - 2 * t - self.plinth_height < MIN_NICHE_ZONE - 1e-6:
            raise ValueError(tr("Below the niche there must be at least {zone} mm of room (or start the niche on the "
                                "bottom panel at {bottom} mm).", zone=f"{MIN_NICHE_ZONE:g}",
                                bottom=f"{self.plinth_height + t:g}"))
        room = self.height - t - self.niche_top_z
        if room < -1e-6:
            raise ValueError(tr("The niches are {over} mm too high for the cabinet; make it higher or the niches "
                                "lower.", over=f"{-room:g}"))
        if 1e-6 < room < t + MIN_NICHE_ZONE - 1e-6:
            raise ValueError(tr("Above the niche there must be at least {zone} mm of room (or let it reach the top "
                                "panel).", zone=f"{MIN_NICHE_ZONE:g}"))
        if self.door_count > MAX_BAY_DOORS:
            raise ValueError(tr("Above an appliance niche there are 0, 1 or 2 doors."))
        if self.niche_split:
            values = self.expression_values()
            low, _, high, _ = self._niche_door_zone()
            span = evaluate(high, values) - evaluate(low, values)
            if not MIN_FRONT <= self.niche_split <= span - MIN_FRONT:
                raise ValueError(tr("The lower door must be {low}–{high} mm high.", low=f"{MIN_FRONT:g}",
                                    high=f"{span - MIN_FRONT:g}"))

    def _niche_top(self) -> str:
        """Underside of the board above the niches, as an expression."""
        count = len(self.niche_heights)
        terms = [f"NicheBottom + {_mm(sum(self.niche_heights))}"]
        if count > 1:
            terms.append(f"{count - 1}*PanelThickness")
        return "(" + " + ".join(terms) + ")"

    def _lower_top(self) -> tuple[str, str]:
        """(top, reveal) of the front zone below the niches: the floor board's top face, or its centre line under a
        furniture door."""
        if self.niche_door:
            return "(NicheBottom - PanelThickness/2)", self._divider_reveal()
        return "NicheBottom", self._outer_reveal()

    def _upper_bottom(self) -> tuple[str, str]:
        """(bottom, reveal) of the front zone above the niches."""
        if self.niche_door:
            return f"({self._niche_top()} + PanelThickness/2)", self._divider_reveal()
        return self._niche_top(), self._outer_reveal()

    def _niche_door_zone(self) -> tuple[str, str, str, str]:
        """(low, low reveal, high, high reveal) of the fronts over a door-covered niche."""
        low = ("(NicheBottom - PanelThickness/2)", self._divider_reveal()) if self.niche_floor_board \
            else ("PlinthHeight", self._outer_reveal())
        high = (f"({self._niche_top()} + PanelThickness/2)", self._divider_reveal()) if self.niche_top_board \
            else ("Height", self._outer_reveal())
        return (*low, *high)

    def _niche_door_expressions(self) -> list[tuple[str, str, str, str, str]]:
        """(x, y, z, width, height) of the door(s) over a door-covered niche, the lower one first."""
        outer = self._outer_reveal()
        x = _plus("FrontGap/2", outer)
        width = "(" + _minus("Width - FrontGap", f"2*{outer}" if outer else "") + ")"
        low, low_reveal, high, high_reveal = self._niche_door_zone()
        bounds = [(low, low_reveal, high, high_reveal)]
        if self.niche_split:
            split = f"({low} + NicheSplit)"
            bounds = [(low, low_reveal, split, ""), (split, "", high, high_reveal)]
        result = []
        for bottom, bottom_reveal, top, top_reveal in bounds:
            z = _plus(f"{bottom} + FrontGap/2", bottom_reveal)
            height = "(" + _minus(f"{top} - {bottom} - FrontGap", bottom_reveal, top_reveal, self._profile_cut()) + ")"
            result.append((x, self._front_y(), z, width, height))
        return result

    def _add_niche(self, add) -> None:
        """The boards round the niches, the blind panel below them and the doors over a door-covered niche."""
        cb = CARCASS_BAND_THICKNESS
        depth = f"{self._interior_depth()} - {_mm(NICHE_VENT_GAP)}"
        boards = []
        if self.niche_floor_board:
            boards.append(("Niche_Floor", "niche_floor", "NicheBottom - PanelThickness", tr("Appliance support board")))
        z = "NicheBottom"
        for index, height in enumerate(self.niche_heights[:-1], 1):
            z = f"{z} + {_mm(height)}" if index == 1 else f"{z} + PanelThickness + {_mm(height)}"
            boards.append(("Niche_Shelf", "niche_shelf", z, tr("Board between the niches")))
        if self.niche_top_board:
            boards.append(("Niche_Top", "niche_top", self._niche_top(), tr("Board above the appliance")))
        for name, role, z, display in boards:
            add(f"Cabinet_{name}", role, ("Width - 2*PanelThickness", depth, "PanelThickness"),
                ("PanelThickness", "0 mm", z), "Z", self.material, display, "carcass", (("X", 1),), cb, "X")
        if self.niche_blind:
            outer = self._outer_reveal()
            top, top_reveal = self._lower_top()
            add("Niche_Blind", "niche_blind",
                ("(" + _minus("Width - FrontGap", f"2*{outer}" if outer else "") + ")", "FrontThickness",
                 "(" + _minus(f"{top} - PlinthHeight - FrontGap", outer, top_reveal) + ")"),
                (_plus("FrontGap/2", outer), self._front_y(), _plus("PlinthHeight + FrontGap/2", outer)),
                "Y", self.front_material, tr("Blind panel below the appliance"), "front", (("X", 2), ("Z", 2)),
                FRONT_BAND_THICKNESS, "X")
        if self.niche_door:
            for k, (x, y, z, width, height) in enumerate(self._niche_door_expressions()):
                self._add_door_at(add, self.niche_door_identity(k), x, y, z, width, height, 0)

    def _add_gap(self, add) -> None:
        """An appliance slot: a decor front panel and its plinth for a fully integrated appliance, else nothing."""
        if not self.door_count:
            return
        add("Appliance_Front", APPLIANCE_FRONT,
            ("Width - FrontGap", "FrontThickness",
             "(" + _minus("Height - PlinthHeight - FrontGap", self._profile_cut()) + ")"),
            ("FrontGap/2", "0 mm - FrontThickness", "PlinthHeight + FrontGap/2"), "Y", self.front_material,
            tr("Appliance front panel"), "front", (("X", 2), ("Z", 2)), FRONT_BAND_THICKNESS, "Z")
        if self.has_plinth:
            add("Cabinet_Plinth", "plinth", ("Width", "PanelThickness", "PlinthHeight"),
                ("0 mm", "PlinthSetback", "0 mm"), "Y", self.material, tr("Plinth"), "plinth", (("X", 1),),
                CARCASS_BAND_THICKNESS, "X")

    def appliance_body(self) -> tuple[float, float, float]:
        """A slot's appliance (width, height, depth): its own size, or the slot less 1 mm a side."""
        if len(self.appliance_size) == 3:
            return tuple(float(v) for v in self.appliance_size)
        return float(self.width) - 2.0, float(self.height), float(self.depth)

    @property
    def worktop_depth(self) -> float:
        """Wall to the worktop's front edge: carcass, door thickness and overhang."""
        return self.depth + self.front_thickness + self.worktop_overhang

    def cutout_span(self) -> tuple[float, float]:
        """(left, right) of the cut-out along the cabinet width."""
        centre = self.cutout_position or self.width / 2
        return centre - self.cutout_width / 2, centre + self.cutout_width / 2

    @property
    def top_rails(self) -> bool:
        """The sink or hob reaches below the worktop into the carcass top: a front and a back rail replace the top."""
        return (self.cutout in CUTOUT_BODY and not self.is_gap and not self.is_corner
                and CUTOUT_BODY[self.cutout] > self.worktop_thickness)

    @property
    def cutout_curved(self) -> bool:
        """November 2026: a round or elliptic cut-out (the ellipse inscribed in ``cutout_outline``)."""
        return self.cutout != "none" and self.cutout_shape != "rect"

    def cutout_outline(self) -> tuple[float, float, float, float] | None:
        """Cabinet-local (x0, x1, y0, y1) of the cut-out, centred in the worktop depth; None without one. November
        2026: a round or elliptic cut-out is the ellipse inscribed in this box (``cutout_curved``)."""
        if self.cutout == "none":
            return None
        x0, x1 = self.cutout_span()
        front = -(self.front_thickness + self.worktop_overhang)
        y0 = front + (self.worktop_depth - self.cutout_depth) / 2
        return x0, x1, y0, y0 + self.cutout_depth

    # --- derived values -------------------------------------------------
    @property
    def auto_drawers(self) -> bool:
        return self.drawer_count > 0 and self.drawer_height == 0

    @property
    def has_upper_zone(self) -> bool:
        """Some bay has a shelf/door zone (above or below the drawers, or no drawers at all)."""
        return any(self.bay_upper_zone(bay) for bay in range(self.bay_count))

    def drawer_bay_indices(self) -> list[int]:
        """0-based bays with drawers (every bay unless `drawer_bays` chooses some)."""
        if not self.drawer_count:
            return []
        return [b - 1 for b in self.drawer_bays] if self.drawer_bays else list(range(self.bay_count))

    def bay_has_drawers(self, bay: int) -> bool:
        return bay in self.drawer_bay_indices()

    def bay_upper_zone(self, bay: int) -> bool:
        """The bay has shelves/doors: it has no drawers, or its drawers keep a fixed height."""
        if self.is_gap:
            return False
        if self.has_niche:            # the zone above the niches
            return self.niche_top_board
        return not (self.auto_drawers and self.bay_has_drawers(bay))

    def door_bays(self) -> list[int]:
        """Bays with doors, from the left."""
        if not self.door_count:
            return []
        return [bay for bay in range(self.bay_count) if self.bay_upper_zone(bay)]

    def _in_bay(self, text: str, bay: int) -> str:
        """A display name with its bay when the cabinet has partitions: "Door 1 (Bay 2)"."""
        if not self.partition_count:
            return text
        return f"{text} ({tr('Bay {number}', number=bay + 1)})"

    def door_identity(self, bay: int, k: int) -> tuple[str, str, int]:
        """(FreeCAD name, role, number) of door `k` (0-based, from the left) of `bay` (0-based).

        Like the shelves, every bay counts its own doors, so a change in one bay never renames the doors of
        another: ``door_2`` without partitions, ``door_b3_1`` (bay 3, first door) with them. The doors over an
        appliance niche come after the at most MAX_BAY_DOORS doors above it (``door_3``, ``door_4``), so the
        doors above can change without renaming them.
        """
        number = k + 1
        if not self.partition_count:
            return f"Door_{number}", f"door_{number}", number
        return f"Door_B{bay + 1}_{number}", f"door_b{bay + 1}_{number}", number

    def niche_door_identity(self, k: int) -> tuple[str, str, int]:
        number = MAX_BAY_DOORS + k + 1
        return f"Door_{number}", f"door_{number}", number

    def drawer_identity(self, bay: int, k: int) -> tuple[str, str, int]:
        """(FreeCAD name prefix, role prefix, number) of drawer `k` (0-based, from the bottom) of `bay`:
        ``drawer_2`` without partitions, ``drawer_b2_1`` with them (every bay counts its own drawers)."""
        number = k + 1
        if not self.partition_count:
            return f"Drawer_{number}", f"drawer_{number}", number
        return f"Drawer_B{bay + 1}_{number}", f"drawer_b{bay + 1}_{number}", number

    def drawer_boxes(self) -> list[tuple[int, str]]:
        """(bay, role prefix) of every drawer, bay by bay from the left, each bay from the bottom; then the drawers
        between the shelves (those whose gap is there)."""
        boxes = [(bay, self.drawer_identity(bay, k)[1]) for bay in self.drawer_bay_indices()
                 for k in range(self.drawer_count)]
        if self.gap_drawers or self.space_drawers:
            built = {p.role for p in self.parts()}
            for bay, gap in self.gap_drawer_slots():
                prefix = self.drawer_identity(bay, GAP_DRAWER_BASE + gap - 1)[1]
                if f"{prefix}_face" in built:
                    boxes.append((bay, prefix))
            for text in self.space_drawers:         # stage 4: the drawers in the spaces of a split
                prefix = interior_tree.parse_front(text).drawer_role()
                if f"{prefix}_face" in built:
                    boxes.append((interior_tree.space_parts(text)[0], prefix))
        return boxes

    @property
    def has_fronts(self) -> bool:
        return bool(self.door_count or self.drawer_count or self.niche_door or self.niche_blind or self.gap_doors or
                    self.space_doors or self.space_drawers)

    @property
    def has_plinth(self) -> bool:
        """A plinth between the sides, which reach the floor."""
        return bool(self.plinth_height) and self.base_type == "plinth"

    @property
    def on_feet(self) -> bool:
        """On legs (behind a clip-on plinth or not): the whole carcass is raised; the sides stop at the bottom panel."""
        return bool(self.plinth_height) and self.base_type != "plinth"

    @property
    def clip_plinth(self) -> bool:
        """November 2026: legs behind a plinth clipped on them, as wide as the cabinet."""
        return bool(self.plinth_height) and self.base_type == "plinth_legs"

    @property
    def plinth_board(self) -> bool:
        """A plinth board in front: between the sides, or clipped on the legs."""
        return self.has_plinth or self.clip_plinth

    @property
    def leg(self):
        """The legs' model (``legs.LegModel``)."""
        from .legs import MODELS
        return MODELS[self.leg_model]

    @property
    def leg_sizes(self) -> tuple[float, float]:
        """(top, bottom) size of the legs (Ø or side), the model's usual ones where none is given."""
        from .legs import sizes
        return sizes(self.leg, self.leg_top, self.leg_bottom)

    @property
    def leg_finish(self) -> str:
        return self.leg_colour or self.leg.colours[0]

    @property
    def leg_tip_finish(self) -> str:
        return self.leg_accent or (self.leg.accents[0] if self.leg.accents else "")

    @property
    def plinth_support_centres(self) -> tuple[float, ...]:
        """Where the plinth supports stand (their centres from the left side): as given, else equally spaced."""
        count = self.plinth_supports if self.has_plinth else 0
        if not count:
            return ()
        if self.plinth_support_positions:
            return tuple(float(v) for v in self.plinth_support_positions)
        return tuple(round(self.width * k / (count + 1), 1) for k in range(1, count + 1))

    # --- November 2026: tables, desks, benches and beds -----------------------------------------
    @property
    def is_table(self) -> bool:
        return self.body == "table"

    @property
    def is_bed(self) -> bool:
        return self.body == "bed"

    @property
    def has_bottom(self) -> bool:
        return not self.is_table and not self.niche_open_bottom

    @property
    def has_top(self) -> bool:
        return not self.is_bed

    @property
    def has_headboard(self) -> bool:
        return self.is_bed and self.headboard_height > 0

    @property
    def has_back_rail(self) -> bool:
        """An open back's rail at the top back (none on a bed with a headboard, or when its height is 0)."""
        return self.back_type == "none" and self.back_rail_height > 0 and not self.has_headboard

    @property
    def leg_length(self) -> float:
        """How long the legs are: to the bottom's underside, or to the top's underside on a table (no bottom: the
        legs stand in the corners inside the aprons and are screwed under the top)."""
        if self.is_table and self.on_feet:
            return float(self.height) - float(self.panel_thickness)
        return float(self.plinth_height)

    def _normalise_body(self) -> None:
        """A table or a bed is a carcass without the parts it cannot have: one way to write it. A table has no doors,
        drawers, partitions or plinth and an open back (its back rail); a bed has no top, shelves or fronts."""
        if self.body not in BODY_TYPES:
            raise ValueError(tr("The body is a cabinet, a table (desk, bench) or a bed."))
        set_ = object.__setattr__
        if self.body == "carcass":
            for name in ("front_rail_height", "headboard_height", "top_back_overhang"):
                set_(self, name, 0)
            return
        for name, value in (("door_count", 0), ("drawer_count", 0), ("drawer_height", 0), ("partition_count", 0),
                            ("bay_widths", ()), ("drawer_bays", ()), ("gap_drawers", ()), ("gap_doors", ()),
                            ("gap_fittings", ()), ("corner_type", "none"), ("unit_type", "cabinet"),
                            ("niche_heights", ()), ("worktop_thickness", 0), ("cutout", "none"),
                            ("door_system", "hinged"), ("back_type", "none"), ("duct_diameter", 0),
                            ("end_panel_back", False), ("bottom_mount", "inside"), ("bottom_front_overhang", 0),
                            ("bottom_left_overhang", 0), ("bottom_right_overhang", 0)):
            set_(self, name, value)
        if self.is_table:
            set_(self, "headboard_height", 0)
            if self.base_type != "legs":            # the sides stand on the floor, or on legs under aprons
                set_(self, "plinth_height", 0)
                set_(self, "base_type", "plinth")
        else:
            for name, value in (("shelf_count", 0), ("bay_shelves", ()), ("filler_top", 0), ("top_back_overhang", 0),
                                ("top_front_overhang", 0), ("top_left_overhang", 0), ("top_right_overhang", 0)):
                set_(self, name, value)

    def _check_body(self) -> None:
        sides = self.height - self.plinth_height - (self.panel_thickness if self.has_top else 0.0)
        low, high = RAIL_HEIGHT_RANGE
        for name, label in (("back_rail_height", tr("The back rail")), ("front_rail_height", tr("The front rail"))):
            value = getattr(self, name)
            if isinstance(value, bool) or not (value == 0 or low - 1e-6 <= value <= high + 1e-6):
                raise ValueError(tr("{rail} is 0 (none) or {low}–{high} mm high.", rail=label, low=f"{low:g}",
                                    high=f"{high:g}"))
            if value > sides + 1e-6:
                raise ValueError(tr("{rail} is {height} mm high; the sides are only {sides} mm.", rail=label,
                                    height=f"{value:g}", sides=f"{sides:g}"))
        if isinstance(self.headboard_height, bool) or not 0 <= self.headboard_height <= MAX_HEADBOARD:
            raise ValueError(tr("A headboard rises 0–{most} mm above the bed.", most=f"{MAX_HEADBOARD:g}"))
        if sides < 2 * self.panel_thickness:
            raise ValueError(tr("The sides are only {sides} mm high: lower the plinth or the legs, or make it "
                                "taller.", sides=f"{sides:g}"))

    def _normalise_base(self) -> None:
        """One way to write the base: the older "levellers" are legs (the levelling foot); a leg size or tip the model
        does not have is left out; a back plinth only with a plinth, supports only under a plinth between the sides."""
        set_ = object.__setattr__
        if self.base_type == "levellers":
            set_(self, "base_type", "legs")
            set_(self, "leg_model", "leveller")
        from .legs import MODELS
        model = MODELS.get(self.leg_model)
        if model is not None:
            if not model.top[2]:
                set_(self, "leg_top", 0)
            if not model.bottom[2]:
                set_(self, "leg_bottom", 0)
            if not model.accents or self.leg_accent == model.accents[0]:
                set_(self, "leg_accent", "")
            if model.colours and self.leg_colour == model.colours[0]:    # the model's own colour is written as ""
                set_(self, "leg_colour", "")                                # (as the panel writes it, December 2026)
            if model.key != "hairpin":
                set_(self, "leg_rods", 2)
        if self.base_type == "plinth_legs":     # the plinths place the front (and back) legs
            set_(self, "leg_edge", 0)
        set_(self, "plinth_support_positions", tuple(sorted(parse_list(self.plinth_support_positions))))
        if not isinstance(self.plinth_back, bool):
            raise ValueError(tr("plinth_back must be true or false."))
        plinth = bool(self.plinth_height) and self.base_type in ("plinth", "plinth_legs")
        if not plinth:
            set_(self, "plinth_back", False)
        if not plinth or self.base_type != "plinth":
            set_(self, "plinth_supports", 0)
        if not self.plinth_back:
            set_(self, "plinth_back_setback", 0)
        if not self.plinth_supports:
            set_(self, "plinth_support_positions", ())

    def _check_base(self) -> None:
        from .legs import MODELS, check, model_name
        if not isinstance(self.leg_colour, str) or not isinstance(self.leg_accent, str):
            raise ValueError(tr("A leg colour is a name."))
        check(self.leg_model, self.leg_length if self.on_feet else 0.0, self.leg_top, self.leg_bottom,
              self.leg_colour, self.leg_accent)
        self._check_body()
        if self.clip_plinth and not self.leg.under_plinth:
            raise ValueError(tr("Behind a plinth the legs are hidden adjustable legs: {models}.", models=", ".join(
                model_name(k) for k, m in MODELS.items() if m.under_plinth)))
        from .legs import HAIRPIN_RODS
        if isinstance(self.leg_rods, bool) or self.leg_rods not in HAIRPIN_RODS:
            raise ValueError(tr("A hairpin leg has 2, 3 or 4 rods."))
        if self.on_feet and (self.leg_inset > self.width / 2 or self.leg_edge > self.depth / 2):
            raise ValueError(tr("The legs are {inset} mm in from the edges: more than half the cabinet.",
                                inset=f"{max(self.leg_inset, self.leg_edge):g}"))
        if self.clip_plinth and max(self.plinth_setback, self.plinth_back_setback) > MAX_CLIP_SETBACK:
            raise ValueError(tr("Legs behind a plinth: the plinth (and the legs with it) is set back at most "
                                "{most} mm.", most=f"{MAX_CLIP_SETBACK:g}"))
        t = self.panel_thickness
        if (self.plinth_back or self.plinth_supports) and (self.corner_type == "l_shape" or self.is_gap):
            raise ValueError(tr("A plinth at the back and plinth supports are for straight cabinets."))
        if self.plinth_back and self.plinth_setback + self.plinth_back_setback + 2 * t > \
                self.depth - self.back_thickness - 50:
            raise ValueError(tr("The front and the back plinth leave less than 50 mm between them."))
        _integer(self.plinth_supports, 0, MAX_PLINTH_SUPPORTS, tr(
            "The number of plinth supports must be a whole number from 0 to {maximum}.", maximum=MAX_PLINTH_SUPPORTS))
        given = self.plinth_support_positions
        if given and len(given) != self.plinth_supports:
            raise ValueError(tr("Give a position for each plinth support ({count}), or none (equally spaced).",
                                count=self.plinth_supports))
        centres = self.plinth_support_centres
        for centre in centres:
            if not 1.5 * t - 1e-6 <= centre <= self.width - 1.5 * t + 1e-6:
                raise ValueError(tr("A plinth support stands between the sides: {low}–{high} mm from the left.",
                                    low=f"{1.5 * t:g}", high=f"{self.width - 1.5 * t:g}"))
        if any(b - a < t + 1e-6 for a, b in zip(centres, centres[1:])):
            raise ValueError(tr("Two plinth supports are closer than a board's thickness."))

    @property
    def inset(self) -> bool:
        return self.door_overlay == "inset" and self.has_fronts

    @property
    def is_corner(self) -> bool:
        return self.corner_type != "none"

    @property
    def top_mode(self) -> str:
        """Where the top lies as built (TOP_MOUNTS): its own exception, else the cabinet's. An L-shaped corner keeps its
        two top boards between its sides; a cabinet under a sink or hob has rails."""
        if self.is_gap or self.corner_type == "l_shape" or self.top_rails or not self.has_top:
            return "inside"
        own = self.overrides_by_role().get("top", {}).get("mount") if self.overrides else None
        return own or self.top_mount

    @property
    def top_over_sides(self) -> tuple[bool, bool]:
        """(over the left side, over the right side): the top lies on that side's top edge."""
        mode = self.top_mode
        return mode in ("over", "over_left"), mode in ("over", "over_right")

    @property
    def top_over(self) -> bool:
        """The top lies over a side at least (on its top edge); the rule puts it between them."""
        return any(self.top_over_sides)

    def side_top_shows(self, side: str = "") -> bool:
        """The top edge of a side shows (edge banded): the top lies beside it and no worktop covers it; ``side`` ""
        both sides (an L corner's)."""
        over = self.top_over_sides[side == "right"] if side else self.top_over
        return not over and not self.worktop_thickness

    @property
    def side_tops_show(self) -> bool:
        return self.side_top_shows()

    def side_end_bands(self, along: str, side: str = "") -> tuple[tuple, str]:
        """(bands, Z end) of a side's top and bottom edges, which run ``along`` this axis: the top edge beside a top
        between the sides, the bottom edge of a hung cabinet (``side`` "": as both sides are)."""
        under = self.bottom_under_sides[side == "right"] if side else self.bottom_under
        top, bottom = self.side_top_shows(side), self.hung and not under
        return (((along, top + bottom),) if top or bottom else ()), "min" if bottom and not top else "max"

    def placed(self, elevation: float) -> "Cabinet":
        """This cabinet where its bottom is ``elevation`` mm above the floor: hung from HUNG_FROM up."""
        hung = float(elevation) >= HUNG_FROM - 1e-6
        return self if hung == self.hung else replace(self, hung=hung)

    @property
    def bay_count(self) -> int:
        return self.partition_count + 1

    @property
    def total_doors(self) -> int:
        if self.overrides or self.gap_doors:    # a door left out by an exception is not there; the door map
            return len(self.door_leaves())
        return self.door_count * len(self.door_bays()) + self.niche_door_count

    @property
    def total_drawers(self) -> int:
        regular = self.drawer_count * len(self.drawer_bay_indices())
        return len(self.drawer_boxes()) if self.gap_drawers or self.space_drawers else regular

    @property
    def front_recess(self) -> float:
        """How far shelves, the divider and drawer boxes stay behind the carcass front (inset fronts; behind the double
        track of sliding doors)."""
        if self.sliding:
            return float(self.sliding_spec.track_depth)
        return float(self.front_thickness) if self.inset else 0.0

    @property
    def groove_depth(self) -> float:
        """Back groove depth: the cabinet's, but always 6 mm of board left beside it."""
        return min(self.back_groove_depth, self.panel_thickness - 6)

    @property
    def top_overhangs(self) -> tuple[float, float, float]:
        """(front, left, right) of the top past the carcass; zeros when it has none."""
        return float(self.top_front_overhang), float(self.top_left_overhang), float(self.top_right_overhang)

    def _check_overhangs(self) -> None:
        """A top reaching past the carcass: only a top over the sides, nothing else in its way (a worktop, a Gola
        profile, a filler or a decor end panel on that side, an appliance niche)."""
        front, left, right = self.top_overhangs
        low, high = TOP_OVERHANG_RANGE
        for value in (front, left, right, self.top_back_overhang):
            if isinstance(value, bool) or not low <= value <= high:
                raise ValueError(tr("The top reaches {low}–{high} mm past the carcass.", low=f"{low:g}",
                                    high=f"{high:g}"))
        if not (front or left or right or self.top_back_overhang):
            return
        if self.is_gap or self.top_rails or self.corner_type == "l_shape" or self.has_niche:
            raise ValueError(tr("This cabinet's top cannot reach past the carcass (an appliance slot or niche, a "
                                "cabinet under a sink or hob, an L-shaped corner)."))
        if self.top_mount == "inside":
            raise ValueError(tr("A top reaching past the carcass lies over the sides: choose Top: Over the sides."))
        over_left, over_right = self.top_mount in ("over", "over_left"), self.top_mount in ("over", "over_right")
        if (left and not over_left) or (right and not over_right):
            raise ValueError(tr("A top reaches past a side only where it lies over that side."))
        if self.worktop_thickness:
            raise ValueError(tr("A worktop covers the top: give the worktop its overhang instead."))
        if front and self.hinge_side == "top" and self.door_count:
            raise ValueError(tr("A door opening upwards would swing into the top reaching past the front: leave the "
                                "overhang off the front or hinge the door at a side."))
        if front and self.handle_type == "gola":
            raise ValueError(tr("A Gola profile runs under the top's front edge: the top cannot reach past the "
                                "front."))
        for side, value in (("left", left), ("right", right)):
            if value and (getattr(self, f"filler_{side}") or getattr(self, f"end_panel_{side}")):
                raise ValueError(tr("On the {side} the top would run into the filler or the decor end panel: leave "
                                    "one of them out.", side=tr(side)))

    @property
    def bottom_under_sides(self) -> tuple[bool, bool]:
        """(under the left side, under the right side): that side stands on the bottom's top face."""
        if not self.has_bottom or self.is_gap or self.corner_type == "l_shape":
            return False, False
        mode = self.bottom_mount
        return mode in ("under", "under_left"), mode in ("under", "under_right")

    @property
    def bottom_under(self) -> bool:
        """November 2026: the bottom lies under a side at least, which stands on its top face; the rule puts it between
        them."""
        return any(self.bottom_under_sides)

    @property
    def bottom_overhangs(self) -> tuple[float, float, float]:
        """(front, left, right) of the bottom past the carcass; zeros when it has none."""
        return float(self.bottom_front_overhang), float(self.bottom_left_overhang), float(self.bottom_right_overhang)

    def _check_bottom(self) -> None:
        """A bottom under the sides: a cabinet whose sides do not reach the floor beside a plinth; one reaching past
        the carcass lies under the sides, nothing else in its way (a filler or a decor end panel on that side)."""
        if self.bottom_mount not in BOTTOM_MOUNTS:
            raise ValueError(tr("The bottom lies between the sides (inside) or under them (under)."))
        front, left, right = self.bottom_overhangs
        low, high = TOP_OVERHANG_RANGE
        for value in (front, left, right):
            if isinstance(value, bool) or not low <= value <= high:
                raise ValueError(tr("The bottom reaches {low}–{high} mm past the carcass.", low=f"{low:g}",
                                    high=f"{high:g}"))
        reaching = bool(front or left or right)
        if self.bottom_mount == "inside":
            if reaching:
                raise ValueError(tr("A bottom reaching past the carcass lies under the sides: choose Bottom: Under "
                                    "the sides."))
            return
        under_left, under_right = self.bottom_mount in ("under", "under_left"), \
            self.bottom_mount in ("under", "under_right")
        if (left and not under_left) or (right and not under_right):
            raise ValueError(tr("A bottom reaches past a side only where it lies under that side."))
        if not self.has_bottom or self.is_gap or self.corner_type == "l_shape" or (reaching and self.has_niche):
            raise ValueError(tr("This cabinet's bottom cannot lie under the sides (an appliance slot or niche, an "
                                "L-shaped corner)."))
        if self.has_plinth:
            raise ValueError(tr("With a plinth the sides reach the floor beside it: a bottom under the sides needs "
                                "legs or no plinth."))
        for side, value in (("left", left), ("right", right)):
            if value and (getattr(self, f"filler_{side}") or getattr(self, f"end_panel_{side}")):
                raise ValueError(tr("On the {side} the bottom would run into the filler or the decor end panel: "
                                    "leave one of them out.", side=tr(side)))

    def _check_back_split(self) -> None:
        if self.back_split not in BACK_SPLITS:
            raise ValueError(tr("A back is split every so many mm, at the partitions, into pieces of given sizes, or "
                                "not at all."))
        if self.back_split_axis not in BACK_SPLIT_AXES:
            raise ValueError(tr("A back is cut across its width or across its height."))
        if self.back_split == "none":
            return
        if self.back_type == "none" or self.has_niche or self.corner_type == "l_shape" or self.is_gap:
            raise ValueError(tr("This cabinet's back is not split (no back, an appliance niche, an L-shaped corner)."))
        if self.back_split == "count":
            _integer(self.back_split_count, 2, MAX_BACK_PIECES,
                     tr("A back is split into {low} to {high} equal pieces.", low=2, high=MAX_BACK_PIECES))
        if self.back_split == "every":
            _length("back_split_every", self.back_split_every)
            if self.back_split_every < 2 * MIN_BACK_PIECE:
                raise ValueError(tr("A back is split every {least} mm at least.", least=f"{2 * MIN_BACK_PIECE:g}"))
        if self.back_split == "bays" and (not self.partition_count or self.back_split_axis != "width"):
            raise ValueError(tr("A back is split at the partitions of a cabinet with partitions, across its width."))
        if self.back_split == "sizes":
            try:
                layout = shelf_layout.normalise(self.back_split_sizes)
            except ValueError as exc:
                raise ValueError(tr("The back's pieces are written like a shelf layout: 600 = = ({reason})",
                                    reason=str(exc))) from None
            object.__setattr__(self, "back_split_sizes", layout)

    def back_cuts(self, rows=None) -> list[tuple[float, float, bool]]:
        """(where along the split axis in cabinet mm, length of the cut, on a board) of every cut of the split back:
        a cut on a partition (on a fixed shelf for a back cut across its height) is nailed on it; any other is joined
        by a back joining profile as long as the cut."""
        rows = list(self.parts()) if rows is None else rows
        back = self._whole_back(rows)
        if back is None or self.back_split == "none":
            return []
        axis = 0 if self.back_split_axis == "width" else 2
        start, length = back.position[axis], back.size[axis]
        other = back.size[2 if axis == 0 else 0]
        if self.back_split == "every":
            step = float(self.back_split_every)
            local = [step * k for k in range(1, int(length // step) + 1) if step * k <= length - MIN_BACK_PIECE]
        elif self.back_split == "count":
            local = [length * k / self.back_split_count for k in range(1, self.back_split_count)]
        elif self.back_split == "bays":
            local = [p.position[0] + p.size[0] / 2 - start for p in rows if PARTITION_ROLE.fullmatch(p.role)]
        else:
            sizes = shelf_layout.gap_sizes(self.back_split_sizes, length, 0.0)
            local, run = [], 0.0
            for size in sizes[:-1]:
                run += size
                local.append(run)
        boards = [p for p in rows if (PARTITION_ROLE.fullmatch(p.role) if axis == 0 else
                                      (p.group == "shelf" and SHELF_ROLE.fullmatch(p.role) and self.shelf_fixed(p.role))
                                      or p.role.startswith("divider"))]
        cuts = []
        for at in sorted(local):
            if not MIN_BACK_PIECE - 1e-6 <= at <= length - MIN_BACK_PIECE + 1e-6:
                continue
            where = start + at
            seated = any(abs(where - (b.position[axis] + b.size[axis] / 2)) <= b.size[axis] / 2 - BACK_JOINT_SEAT
                         for b in boards)
            cuts.append((round(where, 3), round(other, 3), seated))
        return cuts

    @staticmethod
    def _whole_back(rows) -> "CabinetPart | None":
        """The back as one board: itself, or its pieces put together again (a split back as built)."""
        pieces = [p for p in rows if p.role == "back" or re.fullmatch(r"back_\d+", p.role)]
        if not pieces:
            return None
        low = [min(p.position[i] for p in pieces) for i in range(3)]
        high = [max(p.position[i] + p.size[i] for p in pieces) for i in range(3)]
        return replace(pieces[0], position=tuple(low), size=tuple(h - l for h, l in zip(high, low)))

    def _split_back(self, rows: list[CabinetPart]) -> list[CabinetPart]:
        """The back in pieces at its cuts (``back_cuts``): back, back_2, back_3 … from the left (or the bottom). Each
        piece is BACK_PIECE_SHORTER shorter than its share, taken at its cut edges (half at each of a middle piece's);
        its outer edges stay where the whole back's were (in the grooves)."""
        back = next((p for p in rows if p.role == "back"), None)
        cuts = self.back_cuts(rows) if back is not None else []
        if not cuts:
            return rows
        axis = 0 if self.back_split_axis == "width" else 2
        edges = [back.position[axis]] + [at for at, _, _ in cuts] + [back.position[axis] + back.size[axis]]
        count = len(edges) - 1
        pieces = []
        for k in range(count):
            size, position = list(back.size), list(back.position)
            size_e, position_e = list(back.size_expressions), list(back.position_expressions)
            low = BACK_PIECE_SHORTER / (1 if k == count - 1 else 2) if k else 0.0       # at a cut below / left
            high = BACK_PIECE_SHORTER / (1 if not k else 2) if k < count - 1 else 0.0   # at a cut above / right
            size[axis], position[axis] = edges[k + 1] - edges[k] - low - high, edges[k] + low
            size_e[axis], position_e[axis] = _mm(round(size[axis], 4)), _mm(round(position[axis], 4))
            pieces.append(replace(back, name=back.name if not k else f"{back.name}{k + 1}",
                                  role="back" if not k else f"back_{k + 1}", size=tuple(size),
                                  position=tuple(position), size_expressions=tuple(size_e),
                                  position_expressions=tuple(position_e),
                                  display_name=tr("{part} {number}/{count}", part=back.display_name, number=k + 1,
                                                  count=count)))
        index = rows.index(back)
        return rows[:index] + pieces + rows[index + 1:]

    @staticmethod
    def _across(sides: tuple[bool, bool], left: float, right: float) -> tuple[str, str]:
        """(width, x) of the top or the bottom over (under) these sides, between the others; ``left``/``right``: how
        far it reaches past a side it lies over."""
        over_left, over_right = sides
        left, right = (left if over_left else 0.0), (right if over_right else 0.0)
        width = "Width" + ("" if over_left else " - PanelThickness") + ("" if over_right else " - PanelThickness")
        if left or right:
            width = f"{width} + {_mm(left + right)}"
        x = (f"0 mm - {_mm(left)}" if left else "0 mm") if over_left else "PanelThickness"
        return width, x

    def _front_ceiling(self) -> str:
        """Where the fronts end at the top: the carcass top, or the underside of a top reaching past the front (overlay
        fronts stop under it; the drawers of an equal split share what is left)."""
        if self.top_front_overhang and self.door_overlay != "inset":
            return "(Height - PanelThickness)"
        bent = self._front_bend("top")         # November 2026: below a top bent down at its front
        return f"(Height - {_mm(bent)})" if bent else "Height"

    def _front_floor(self) -> str:
        """Where the fronts start at the bottom: the carcass bottom, or the top face of a bottom reaching past the
        front."""
        if self.bottom_under and self.bottom_front_overhang and self.door_overlay != "inset":
            return "(PlinthHeight + PanelThickness)"
        bent = self._front_bend("bottom")      # November 2026: above a bottom bent up at its front
        return f"(PlinthHeight + {_mm(bent)})" if bent else "PlinthHeight"

    def _top_reveal(self) -> str:
        """The reveal of a front at the top of the carcass; none under a top reaching past the front, where the fronts'
        zone already ends at its underside (``_front_ceiling``)."""
        return "" if self._front_ceiling() != "Height" else self._outer_reveal()

    def _bottom_reveal(self) -> str:
        return "" if self._front_floor() != "PlinthHeight" else self._outer_reveal()

    @property
    def back_seat_depth(self) -> float:
        """How deep the back sits in the sides, bottom and top: its groove's or its rabbet's (0 otherwise)."""
        return {"groove": self.groove_depth, "rabbet": self.back_rabbet_depth}.get(self.back_type, 0.0)

    @property
    def interior_depth(self) -> float:
        """From the carcass front to what closes the back: the back panel, or the back rail of an open cabinet."""
        return {"surface": self.depth - self.back_thickness,
                "groove": self.depth - self.back_groove_setback - self.back_thickness,
                "rabbet": self.depth - self.back_thickness,
                "none": self.depth - self.panel_thickness}[self.back_type]

    @property
    def overlay(self) -> float:
        """How far a front covers the side edge of the carcass; negative = the gap around an inset front."""
        t, gap = self.panel_thickness, self.front_gap
        return {"full": t - gap / 2, "half": t / 2 - gap / 2, "inset": -gap}[self.door_overlay]

    @property
    def slide_clearance(self) -> float:
        """Room between the carcass (or a partition) and each side of a drawer box: the runner's own."""
        if self.runner_system is None:
            return DRAWER_SLIDE_CLEARANCE
        return self.runner_system.side_clearance(self.drawer_box_thickness)

    @property
    def drawer_slide_length_resolved(self) -> float:
        if not self.drawer_count:
            return 0.0
        if self.drawer_slide_length:
            return float(self.drawer_slide_length)
        if self.runner_system is not None:
            return float(self.runner_system.fitting_length(self.interior_depth - self.front_recess))
        usable = self.interior_depth - DRAWER_REAR_CLEARANCE - self.front_recess
        fitting = [length for length in STANDARD_SLIDE_LENGTHS if length <= usable]
        return float(fitting[-1]) if fitting else 0.0

    @property
    def outer_size(self) -> tuple[float, float, float]:
        """Width, depth (fronts included) and height; K+: decor end and back panels included; a bed's headboard."""
        if self.has_headboard:
            return self.width, self.depth, self.height + self.headboard_height
        front = self.front_thickness if self.has_fronts and not self.inset else 0
        t = self.end_thickness
        if self.end_panel_left or self.end_panel_right or self.end_panel_back:
            return (self.width + t * (int(self.end_panel_left) + int(self.end_panel_right)),
                    self.depth + front + (t if self.end_panel_back else 0), self.height)
        return self.width, self.depth + front, self.height

    def expression_values(self) -> dict[str, float]:
        """The native numbers the expressions use (November 2026: worked out once per cabinet; a new dict every
        call)."""
        return dict(_cached_values(self))

    def _make_expression_values(self) -> dict[str, float]:
        values = {prop: float(getattr(self, field)) for field, (prop, kind) in PARAMETERS.items()
                  if kind in NUMERIC_KINDS}
        values["DrawerSlideLength"] = self.drawer_slide_length_resolved
        return values

    def native_values(self) -> dict[str, object]:
        """Every native property value, including derived ones."""
        values = {prop: list_text(getattr(self, field)) if kind == "list" else
                  LIST_SEPARATOR.join(getattr(self, field)) if kind == "texts" else
                  native_lines(getattr(self, field)) if kind == "overrides" else
                  native_text(getattr(self, field)) if kind == "system" else getattr(self, field)
                  for field, (prop, kind) in PARAMETERS.items()}
        values["DrawerSlideLength"] = self.drawer_slide_length_resolved
        return values

    def extent(self) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
        """Bounding box of every part (fillers and corner arms included), in cabinet millimetres."""
        parts = self.parts()
        if self.is_gap:                 # the slot itself, its appliance and its front panel
            x0, x1, y0, y1 = self.plan_outline()[0]
            boxes = [((x0, y0, 0.0), (x1, y1, float(self.height)))]
            boxes += [(p.position, tuple(p.position[i] + p.size[i] for i in range(3))) for p in parts]
            return (tuple(min(b[0][i] for b in boxes) for i in range(3)),
                    tuple(max(b[1][i] for b in boxes) for i in range(3)))
        return (tuple(min(p.position[i] for p in parts) for i in range(3)),
                tuple(max(p.position[i] + p.size[i] for p in parts) for i in range(3)))

    def plan_outline(self) -> list[tuple[float, float, float, float]]:
        """The floor plan as (x0, x1, y0, y1) rectangles: carcass, fronts, fillers; the back at y = depth."""
        front = self.front_thickness if self.has_fronts and not self.inset else 0.0
        if self.is_gap:                 # the appliance may stand out in front of the slot
            body_depth = self.appliance_body()[2]
            return [(0.0, float(self.width), min(-front, float(self.depth) - body_depth), float(self.depth))]
        if self.corner_type == "l_shape":
            w, d, wb, ft = self.width, self.depth, self.corner_width, self.front_thickness
            rects = [(0.0, w, -ft, d), (w - d - ft, w, d - wb, -ft)]
            if self.corner_side == "left":
                rects = [(w - x1, w - x0, y0, y1) for x0, x1, y0, y1 in rects]
            return rects
        rects = [(-float(self.filler_left), self.width + float(self.filler_right), -front, float(self.depth))]
        over_front, over_left, over_right = self.top_overhangs
        over_back = float(self.top_back_overhang)
        if over_front > front or over_left or over_right or over_back:       # the top reaching past the carcass
            rects.append((-over_left, self.width + over_right, -max(front, over_front), self.depth + over_back))
        under_front, under_left, under_right = self.bottom_overhangs
        if under_front > front or under_left or under_right:                 # the bottom reaching past it
            rects.append((-under_left, self.width + under_right, -max(front, under_front), float(self.depth)))
        t = self.end_thickness
        if self.end_panel_left or self.end_panel_right or self.end_panel_back:
            if self.end_panel_left:
                rects.append((-t, 0.0, -front, float(self.depth)))
            if self.end_panel_right:
                rects.append((float(self.width), self.width + t, -front, float(self.depth)))
            if self.end_panel_back:
                rects.append((-self.outer_left, self.width + self.outer_right, float(self.depth), self.outer_back))
        if self.corner_type == "blind" and self.corner_filler:
            x = self.blind_width if self.corner_side == "left" else self.width - self.blind_width
            x0 = x - self.front_thickness if self.corner_side == "left" else x
            rects.append((x0, x0 + self.front_thickness, -front - self.corner_filler, -front))
        return rects

    # --- expression snippets --------------------------------------------
    @property
    def drawers_on_top(self) -> bool:
        return self.drawer_count > 0 and not self.auto_drawers and self.drawer_position == "top"

    def _pitch(self) -> str:
        if self.has_niche:            # the drawers share the zone below the niches
            return f"(({self._lower_top()[0]} - {self._front_floor()})/DrawerCount)"
        return f"({self._zone_total()}/DrawerCount)" if self.auto_drawers else "DrawerHeight"

    def _zone_total(self) -> str:
        """The height a whole front of drawers divides (an expression): between the fronts' floor and ceiling, so a
        top or a bottom reaching past the front leaves every drawer of an equal split the same height."""
        if self.has_niche:
            return f"({self._lower_top()[0]} - {self._front_floor()})"
        return f"({self._front_ceiling()} - {self._front_floor()})"

    def _drawer_pitch(self, k: int) -> str:
        """The front pitch of drawer ``k`` (0 = the lowest): its own height or the common share."""
        if not self.drawer_heights:
            return self._pitch()
        own = self.drawer_heights[k]
        if own:
            return _mm(own)
        if not self.auto_drawers:
            return "DrawerHeight"
        fixed = sum(self.drawer_heights)
        return f"(({self._zone_total()} - {_mm(fixed)})/{self.drawer_heights.count(0)})"

    def _drawer_total(self) -> str:
        if not self.drawer_heights:
            return f"{self.drawer_count}*DrawerHeight"
        return "(" + " + ".join(self._drawer_pitch(k) for k in range(self.drawer_count)) + ")"

    def _drawer_zone_low(self) -> str:
        return f"({self._front_ceiling()} - {self._drawer_total()})" if self.drawers_on_top else self._front_floor()

    def _drawer_boundary(self, k: int) -> str:
        if not self.drawer_heights:
            return f"({self._drawer_zone_low()} + {k}*{self._pitch()})"
        if not k:
            return f"({self._drawer_zone_low()})"
        return f"({self._drawer_zone_low()} + " + " + ".join(self._drawer_pitch(i) for i in range(k)) + ")"

    def _divider_z(self) -> str:
        if self.drawers_on_top:
            return f"{self._drawer_zone_low()} - PanelThickness/2"
        return f"{self._drawer_boundary(self.drawer_count)} - PanelThickness/2"

    def _shelf_bounds(self, bay: int = 0) -> tuple[str, str]:
        if self.is_table:               # no bottom; the shelves stay under the rails below the top
            rails = [h for h in (self.front_rail_height, self.back_rail_height if self.has_back_rail else 0) if h]
            return "(PlinthHeight)", f"(Height - PanelThickness{f' - {_mm(max(rails))}' if rails else ''})"
        if self.has_niche:
            return f"({self._niche_top()} + PanelThickness)", "(Height - PanelThickness)"
        if not self.drawer_count or not self.bay_has_drawers(bay):
            return "(PlinthHeight + PanelThickness)", "(Height - PanelThickness)"
        if self.drawers_on_top:
            return "(PlinthHeight + PanelThickness)", f"({self._drawer_zone_low()} - PanelThickness/2)"
        return f"({self._drawer_boundary(self.drawer_count)} + PanelThickness/2)", "(Height - PanelThickness)"

    def bay_shelf_count(self, bay: int) -> int:
        if self.shelf_layouts and bay < len(self.shelf_layouts):
            return shelf_layout.shelf_count(self.shelf_layouts[bay])
        return int(self.bay_shelves[bay]) if self.bay_shelves else self.shelf_count

    @property
    def has_shelves(self) -> bool:
        """Any shelf by the rules (a count, a count per bay or a layout with a shelf)."""
        if self.shelf_layouts:
            return any(shelf_layout.shelf_count(text) for text in self.shelf_layouts)
        return bool(self.shelf_count or any(self.bay_shelves))

    def bay_layout(self, bay: int) -> str:
        """The shelf layout of a bay (0-based); the equal one of its count when the cabinet has none."""
        if self.shelf_layouts and bay < len(self.shelf_layouts):
            return self.shelf_layouts[bay]
        return shelf_layout.equal(self.bay_shelf_count(bay))

    def _shelf_gap_expression(self, bay: int = 0) -> str:
        low, high = self._shelf_bounds(bay)
        count = f"{self.bay_shelf_count(bay)}" if self.bay_shelves or self.shelf_layouts else "ShelfCount"
        return f"(({high} - {low} - {count}*PanelThickness)/({count} + 1))"

    def _shelf_z_expressions(self, bay: int) -> list[str]:
        """The underside of each shelf of a bay by the rules, from the bottom."""
        low, high = self._shelf_bounds(bay)
        if not self.shelf_layouts:
            gap = self._shelf_gap_expression(bay)
            return [f"{low} + {i}*{gap} + {i - 1}*PanelThickness" for i in range(1, self.bay_shelf_count(bay) + 1)]
        gaps = shelf_layout.gap_expressions(self.shelf_layouts[bay], low, high)
        return [" + ".join([low, *gaps[:i]]) + (f" + {i - 1}*PanelThickness" if i > 1 else "")
                for i in range(1, len(gaps))]

    def bay_gap_sizes(self, bay: int) -> list[float]:
        """The clear gaps of a bay by the rules, from the bottom (mm)."""
        values = self.expression_values()
        low, high = (evaluate(e, values) for e in self._shelf_bounds(bay))
        return shelf_layout.gap_sizes(self.bay_layout(bay), high - low, self.panel_thickness)

    def _check_shelf_layouts(self) -> None:
        """Every gap of a layout must be there: the sizes given leave room for the equal shares."""
        for bay in range(self.bay_count):
            if not self.bay_upper_zone(bay):
                continue
            smallest = min(self.bay_gap_sizes(bay))
            if smallest < SHELF_CLEARANCE - 1e-6:
                where = tr("Bay {number}", number=bay + 1) if self.bay_count > 1 else tr("The cabinet")
                raise ValueError(tr("{where}: the gaps of the shelf layout do not fit ({layout}); the smallest "
                                    "would be {gap} mm. Make the sizes smaller or leave out a shelf.", where=where,
                                    layout=self.shelf_layouts[bay], gap=f"{smallest:.0f}"))

    def _front_zone(self, bay: int = 0) -> tuple[str, str]:
        floor, ceiling = self._front_floor(), self._front_ceiling()
        if self.has_niche:
            return self._upper_bottom()[0], ceiling
        if not self.drawer_count or not self.bay_has_drawers(bay):
            return floor, ceiling
        if self.drawers_on_top:
            return floor, self._drawer_zone_low()
        return self._drawer_boundary(self.drawer_count), ceiling

    @property
    def shelf_gap(self) -> float:
        """Clear spacing between the shelves; the tightest bay when bays differ."""
        bays = [bay for bay in range(self.bay_count) if self.bay_upper_zone(bay)]
        if not bays:
            return 0.0
        return min(self.bay_shelf_gap(bay) for bay in bays)

    def bay_shelf_gap(self, bay: int) -> float:
        """Clear spacing between the shelves of one bay (the smallest gap of a layout)."""
        if self.shelf_layouts:
            return min(self.bay_gap_sizes(bay))
        return evaluate(self._shelf_gap_expression(bay), self.expression_values())

    # --- bays: partitions split the inside into bays of equal or given widths -----------------
    def _equal_bay(self) -> str:
        return "((Width - 2*PanelThickness - PartitionCount*PanelThickness)/(PartitionCount + 1))"

    def _partition_x(self, k: int) -> str:
        """Left face of partition k (1-based)."""
        if self.bay_widths:
            return f"{_mm(sum(self.bay_widths[:k]))} + {k}*PanelThickness"
        return f"{k}*{self._equal_bay()} + {k}*PanelThickness"

    def _partition_centre(self, k: int) -> str:
        return f"{self._partition_x(k)} + PanelThickness/2"

    def _bay_left(self, bay: int) -> str:
        return "PanelThickness" if bay == 0 else f"{self._partition_x(bay)} + PanelThickness"

    def _bay_right(self, bay: int) -> str:
        return "Width - PanelThickness" if bay == self.partition_count else self._partition_x(bay + 1)

    def _bay_width(self, bay: int) -> str:
        n = self.partition_count
        if not n:
            return "Width - 2*PanelThickness"
        if not self.bay_widths:
            return self._equal_bay()
        if bay < n:
            return _mm(self.bay_widths[bay])
        return f"(Width - {n + 2}*PanelThickness - {_mm(sum(self.bay_widths))})"

    def bay_clear_widths(self) -> list[float]:
        values = self.expression_values()
        return [evaluate(self._bay_width(bay), values) for bay in range(self.bay_count)]

    def uprights(self) -> list[str]:
        """Roles of the vertical boards from left to right: sides and partitions."""
        return ["left", *(f"partition_{k}" for k in range(1, self.partition_count + 1)), "right"]

    def bay_uprights(self, bay: int) -> tuple[str, str]:
        uprights = self.uprights()
        return uprights[bay], uprights[bay + 1]

    def divider_role(self, bay: int) -> str:
        return "divider" if bay == 0 else f"divider_{bay + 1}"

    def shelf_identity(self, bay: int, number: int) -> tuple[str, str, str]:
        """(FreeCAD name, role, display name) of shelf `number` (1-based, from the bottom) of `bay` (0-based).

        Every bay counts its own shelves, so changing the shelves of one bay never renames those of
        another: ``shelf_03`` without partitions, ``shelf_b2_03`` (bay 2, third shelf) with them.
        """
        if not self.partition_count:
            return f"Shelf_{number:02}", f"shelf_{number:02}", tr("Shelf {number}", number=number)
        display = f"{tr('Shelf {number}', number=number)} ({tr('Bay {number}', number=bay + 1)})"
        return f"Shelf_B{bay + 1}_{number:02}", f"shelf_b{bay + 1}_{number:02}", display

    # --- fronts: overlay reveals, door leaves --------------------------
    def _recess(self) -> str:
        if self.sliding:
            return _mm(self.sliding_spec.track_depth)
        return "FrontThickness" if self.inset else ""

    def _outer_reveal(self) -> str:
        """Extra inward offset (beyond FrontGap/2) of a front edge at an outer edge of the carcass."""
        return {"full": "", "half": "PanelThickness/2",
                "inset": "(PanelThickness + FrontGap/2)"}[self.door_overlay]

    def _divider_reveal(self) -> str:
        """Same at the fixed middle panel: overlay fronts share it, inset fronts stop at its faces."""
        return "(PanelThickness/2 + FrontGap/2)" if self.door_overlay == "inset" else ""

    def _profile_cut(self) -> str:
        """What comes off the top of every front: the edge profile on it, or the finger room under a Gola profile."""
        if self.handle_type == "gola":
            from .front_designs import GOLA_DROP
            return _mm(GOLA_DROP)
        return _mm(EDGE_PROFILE_HEIGHT) if self.handle_type == "profile" else ""

    def _gola_setback(self) -> str:
        """How far the top (or the front top rail) stands back for the Gola L profile at the top; "" without one."""
        if self.handle_type != "gola":
            return ""
        from .front_designs import GOLA_L
        return _mm(GOLA_L[1])

    def _front_y(self) -> str:
        return "0 mm" if self.inset else "0 mm - FrontThickness"

    def _door_reveals(self, bay: int = 0) -> tuple[str, str]:
        """(bottom, top) reveals of the door zone."""
        if self.has_niche:
            return self._upper_bottom()[1], self._outer_reveal()
        if not self.drawer_count or not self.bay_has_drawers(bay):
            return self._bottom_reveal(), self._top_reveal()
        if self.drawers_on_top:
            return self._bottom_reveal(), self._divider_reveal()
        return self._divider_reveal(), self._top_reveal()

    def _drawer_reveals(self, k: int) -> tuple[str, str]:
        """(bottom, top) reveals of drawer front k (0-based); drawer fronts meeting each other only keep the gap."""
        n = self.drawer_count
        low = (self._divider_reveal() if self.drawers_on_top else self._bottom_reveal()) if k == 0 else ""
        if k < n - 1:
            high = ""
        elif self.has_niche:
            high = self._lower_top()[1]
        elif self.auto_drawers or self.drawers_on_top:
            high = self._top_reveal()
        else:
            high = self._divider_reveal()
        return low, high

    def _bay_front(self, bay: int) -> tuple[str, str, str, str]:
        """(left boundary, left reveal, right boundary, right reveal) of a bay's fronts; "" = the left edge.

        Fronts share a partition like the fixed middle panel: overlay fronts meet on its centre line,
        inset fronts stop at its faces. A blind corner's door zone starts where the blind panel ends.
        """
        outer, middle = self._outer_reveal(), self._divider_reveal()
        if self.corner_type == "blind":
            if self.corner_side == "left":
                return "BlindWidth", "", "Width", outer
            return "", outer, "Width - BlindWidth", ""
        left = ("", outer) if bay == 0 else (self._partition_centre(bay), middle)
        right = ("Width", outer) if bay == self.partition_count else (self._partition_centre(bay + 1), middle)
        bent = self._front_bends()      # November 2026: the fronts start beside a bent edge
        if bay == 0 and "left" in bent:
            left = (_mm(bent["left"]), "")
        if bay == self.partition_count and "right" in bent:
            right = (f"Width - {_mm(bent['right'])}", "")
        return (*left, *right)

    @staticmethod
    def _span_terms(left: str, left_reveal: str, right_reveal: str) -> list[str]:
        terms = [f"({left})" if left else ""]
        if left_reveal == right_reveal:
            terms.append(f"2*{left_reveal}" if left_reveal else "")
        else:
            terms += [left_reveal, right_reveal]
        return terms

    def _door_vertical(self, bay: int = 0) -> tuple[str, str]:
        """(z, height) of the doors as FreeCAD expressions."""
        front_low, front_high = self._front_zone(bay)
        low, high = self._door_reveals(bay)
        z = _plus(f"{front_low} + FrontGap/2", low)
        height = "(" + _minus(f"{front_high} - {front_low} - FrontGap", low, high, self._profile_cut()) + ")"
        return z, height

    def _door_expressions(self, k: int, bay: int = 0) -> tuple[str, str, str, str, str]:
        """(x, y, z, width, height) of door leaf k (0-based within its bay) as FreeCAD expressions."""
        left, left_reveal, right, right_reveal = self._bay_front(bay)
        span = _minus(right, *self._span_terms(left, left_reveal, right_reveal), "DoorCount*FrontGap")
        width = f"(({span})/DoorCount)"
        start = f"{left} + FrontGap/2" if left else "FrontGap/2"
        x = _plus(start, left_reveal, f"{k}*({width} + FrontGap)")
        z, height = self._door_vertical(bay)
        return x, self._front_y(), z, width, height

    def door_leaves(self) -> list[DoorLeaf]:
        """The doors as built: the rule's doors with their exceptions (hinge side, style; left-out doors gone)."""
        leaves = self.rule_leaves()
        if not self.overrides or self.corner_type == "l_shape":
            return leaves
        choices = self._exceptions()[0]
        return [choices[leaf.role] for leaf in leaves if choices.get(leaf.role) is not None]

    def rule_leaves(self) -> list[DoorLeaf]:
        """The doors as the rules make them, before any exception (November 2026: worked out once per cabinet and
        language; a new list every call)."""
        return list(_cached_rule_leaves(self, language()))

    def _make_rule_leaves(self) -> list[DoorLeaf]:
        if self.niche_door:
            return self._upper_leaves() + self._niche_leaves()
        return self._upper_leaves() + self._gap_door_leaves() + self._space_door_leaves()

    # --- stage O1: exceptions ---------------------------------------------------------------
    def overrides_by_role(self) -> dict[str, dict[str, object]]:
        return _cached_table(self)

    def _exceptions(self) -> tuple[dict[str, "DoorLeaf | None"], dict[tuple[str, str], str]]:
        """(each rule door with its exceptions, None when left out; why an exception is blocked)."""
        return _cached_exceptions(self, language())

    def _choose_leaves(self) -> tuple[dict[str, "DoorLeaf | None"], dict[tuple[str, str], str]]:
        table = self.overrides_by_role()
        choices: dict[str, DoorLeaf | None] = {}
        blocked: dict[tuple[str, str], str] = {}
        for leaf in self.rule_leaves():
            own = table.get(leaf.role, {})
            if leaf.track:                  # sliding doors run together: no hinge side, fit or a door left out
                for key in ("hinge_side", "fit", "deleted"):
                    if key in own:
                        blocked[(leaf.role, key)] = tr("Sliding doors run together on one track; the cabinet sets "
                                                       "their number and places.")
                own = {k: v for k, v in own.items() if k not in ("hinge_side", "fit", "deleted")}
            choice = leaf
            if self.corner_type == "l_shape":
                # The two doors of an L corner are one bi-fold pair: flat, hinged on each other.
                for key in LEAF_KEYS:
                    if key in own:
                        blocked[(leaf.role, key)] = tr("The doors of an L-shaped corner are one bi-fold pair; they "
                                                       "stay as the cabinet makes them.")
                choices[leaf.role] = leaf
                continue
            if own.get("deleted"):
                if leaf.niche:
                    blocked[(leaf.role, "deleted")] = tr("The door over an appliance niche stays; choose an open niche "
                                                         "front for the appliance's own door instead.")
                else:
                    choices[leaf.role] = None
                    continue
            fit = own.get("fit")
            if fit is not None and fit != leaf.fit:
                problem = "" if leaf.span or leaf.space else tr(
                    "A door set by the number of doors follows the cabinet's front fit; put the door on the door map "
                    "to set it on its own.")
                if not problem and fit == "inset":
                    problem = self._space_inset_problem(leaf.space) if leaf.space else self._inset_problem(leaf.span)
                if problem:
                    blocked[(leaf.role, "fit")] = problem
                elif leaf.space:
                    leaf = choice = self._space_leaf(leaf.space, fit, pair=leaf.pair)
                else:
                    leaf = choice = self._gap_leaf(leaf.span, fit, pair=leaf.pair)
            style = own.get("style")
            if style is not None and style != ("framed" if leaf.framed else "slab"):
                sized = replace(leaf, frame=float(own["frame"])) if own.get("frame") is not None else leaf
                problem = self._frame_problem(sized, style == "glass") if style != "slab" else ""
                if problem:
                    blocked[(leaf.role, "style")] = problem
                else:
                    choice = replace(choice, framed=style != "slab", glass=style == "glass")
            side = own.get("hinge_side")
            if side is not None and side != leaf.hinge_side:
                turned = replace(choice, hinge_side=side)
                if self.corner_type == "blind":
                    blocked[(leaf.role, "hinge_side")] = tr("A blind corner door always opens away from the corner.")
                elif turned.flap and not self.hinge_upright(turned):
                    blocked[(leaf.role, "hinge_side")] = tr(
                        "{part}: there is no fixed board along that edge for the hinges (the top, the bottom, a middle "
                        "panel or a fixed shelf across the whole door).", part=leaf.title)
                elif not self.hinge_upright(turned):
                    blocked[(leaf.role, "hinge_side")] = tr("{part}: there is no side or partition behind that edge for "
                                                            "the hinges.", part=leaf.title)
                else:
                    choice = turned
            for key in ("frame", "joint"):
                value = own.get(key)
                if value is None:
                    continue
                if not choice.framed:
                    blocked[(leaf.role, key)] = tr("Only a framed or a glass door has stiles and rails.")
                elif key == "joint":
                    choice = replace(choice, joint=str(value))
                else:
                    sized = replace(choice, frame=float(value))
                    problem = self._frame_problem(sized, sized.glass)
                    if problem:
                        blocked[(leaf.role, key)] = problem
                    else:
                        choice = sized
            choices[leaf.role] = choice
        return choices, blocked

    def frame_of(self, leaf: "DoorLeaf") -> float:
        """The stile and rail width of a framed door: its own, else the cabinet's."""
        return leaf.frame or self.frame_width

    def joint_of(self, leaf: "DoorLeaf") -> str:
        """How the stiles and rails of a framed door meet: its own joint, else the cabinet's (butt | mitre)."""
        return leaf.joint or self.frame_joint

    def _frame_problem(self, leaf: "DoorLeaf", glass: bool) -> str:
        """Why this door cannot be framed (or glazed); "" when it can."""
        from .drilling import framed_hinge_minimum
        frame = self.frame_of(leaf)
        if frame < MIN_FRAME_WIDTH:
            return tr("The frame width must be at least {minimum} mm.", minimum=f"{MIN_FRAME_WIDTH:g}")
        panel = GLASS_THICKNESS if glass else self.frame_panel_thickness
        if panel > self.front_thickness - 2 * MIN_FRAME_WALL:
            return tr("The centre panel must be at least {walls} mm thinner than the door frame ({thickness} mm).",
                      walls=f"{2 * MIN_FRAME_WALL:g}", thickness=f"{self.front_thickness:g}")
        if min(leaf.size[0], leaf.size[2]) - 2 * frame < MIN_FRAME_PANEL - 1e-9:
            return tr("{part}: the door is too small for a {frame} mm frame.", part=leaf.title,
                      frame=f"{frame:g}")
        if frame < framed_hinge_minimum(self.hinge_angle, self) - 1e-9:
            return tr("The Ø35 hinge cup needs a frame of at least {minimum} mm on a framed door.",
                      minimum=f"{framed_hinge_minimum(self.hinge_angle, self):g}")
        return ""

    def mitre_offcuts(self) -> dict[str, tuple]:
        """What the 45° mitres cut off the stiles and rails of mitred framed doors: {role: triangles}, every triangle
        three (x, z) corners in the part's own coordinates (the part's box from its lower corner, through its
        thickness). The boxes of a mitred frame overlap in its corners; these offcuts leave each corner to both."""
        parts = {part.role: part for part in self.parts()}
        result: dict[str, tuple] = {}
        for leaf in self.door_leaves():
            if not leaf.framed or self.joint_of(leaf) != "mitre" or f"{leaf.role}_rail_b" not in parts:
                continue
            f = parts[f"{leaf.role}_rail_b"].size[2]
            width, height = parts[f"{leaf.role}_rail_b"].size[0], parts[f"{leaf.role}_stile_l"].size[2]
            result[f"{leaf.role}_stile_l"] = (((0, 0), (f, 0), (f, f)), ((0, height), (f, height), (f, height - f)))
            result[f"{leaf.role}_stile_r"] = (((0, 0), (f, 0), (0, f)), ((0, height - f), (0, height), (f, height)))
            result[f"{leaf.role}_rail_b"] = (((0, 0), (0, f), (f, f)), ((width, 0), (width, f), (width - f, f)))
            result[f"{leaf.role}_rail_t"] = (((0, 0), (0, f), (f, 0)), ((width - f, 0), (width, 0), (width, f)))
        return result

    def leaf(self, role: str) -> "DoorLeaf | None":
        """The door with this role as built (None when there is none)."""
        return next((leaf for leaf in self.door_leaves() if leaf.role == role), None)

    def hinges_for(self, role: str) -> int | None:
        """A door's number of hinges: its own setting ("This part"), else a production rule's, else None (by the door
        height, ``drilling.hinge_count``)."""
        own = self.overrides_by_role().get(role, {}).get("hinges") if self.overrides else None
        if own:
            return int(own)
        ruled = _cached_rule_table(self).get(role, {}).get("hinges") if self.rule_values else None
        return int(ruled) if ruled else None

    def connectors_for(self, role: str) -> int:
        """The least number of connectors a production rule asks for along a jointed board (0: by the joint engine)."""
        if not self.rule_values:
            return 0
        return int(_cached_rule_table(self).get(role, {}).get("connectors", 0))

    def partition_inset(self, role: str) -> float:
        """How far a partition stands back from the front edges of the sides (its exception; 0 for a side or when the
        exception cannot apply)."""
        own = self._insets()[0].get(role, 0.0)
        if self.sliding and role.startswith("partition_"):      # behind the double track
            return max(own, self.front_recess)
        return own

    def shelf_inset_of(self, role: str, bay: int) -> tuple[str, float]:
        """(expression, mm) of how far a shelf's front edge stands behind the carcass front (inside inset fronts): its
        own exception, else the partition beside it that the shelves follow ("align the shelves"), else the
        cabinet's shelf inset. A fixed shelf is jointed into the partitions beside it: never in front of them."""
        table = self.overrides_by_role()
        own = table.get(role, {}).get("inset")
        beside = {k: self.partition_inset(f"partition_{k}") for k in (bay, bay + 1) if 1 <= k <= self.partition_count}
        aligned = [inset for k, inset in beside.items() if inset and table.get(f"partition_{k}", {}).get("shelves")]
        if own is not None and (role, "inset") not in self._insets()[1]:
            expression, value = _mm(float(own)), float(own)
        elif aligned:
            value = max(0.0, max(aligned) - self.front_recess)
            expression = _mm(value)
        else:
            expression, value = "ShelfInset", float(self.shelf_inset)
        need = max([0.0, *beside.values()]) - self.front_recess
        if self.shelf_fixed(role) and need > value + 1e-6:
            return _mm(need), need
        return expression, value

    def _insets(self) -> tuple[dict[str, float], dict[tuple[str, str], str]]:
        return _cached_insets(self, language())

    def _choose_insets(self) -> tuple[dict[str, float], dict[tuple[str, str], str]]:
        """(partition role -> inset that applies, (role, "inset") -> why an inset exception cannot apply)."""
        table = self.overrides_by_role() if self.overrides else {}
        found: dict[str, float] = {}
        blocked: dict[tuple[str, str], str] = {}
        shelf_room = self.interior_depth - self.front_recess - SHELF_BACK_PLAY - MIN_INSET_DEPTH
        for role, own in table.items():
            if "inset" in own and SHELF_ROLE.fullmatch(role) and own["inset"] > shelf_room + 1e-6:
                blocked[(role, "inset")] = tr("{part} would be less than {minimum} mm deep.",
                                              part=self._title_of(role), minimum=f"{MIN_INSET_DEPTH:g}")
        partitions = [role for role, own in table.items() if PARTITION_ROLE.fullmatch(role) and own.get("inset")]
        if not partitions:
            return found, blocked
        hinged = {self.hinge_upright(leaf) for leaf in self.door_leaves()}
        drawers = set(self.drawer_bay_indices()) | {code // GAP_CODE - 1 for code in self.gap_drawers}
        depth = self.depth if self.back_type == "none" else self.interior_depth
        for role in partitions:
            k, inset = int(role.split("_")[1]), float(table[role]["inset"])
            if k > self.partition_count:
                continue
            title = tr("Partition {number}", number=k)
            if role in hinged:
                blocked[(role, "inset")] = tr("Doors hang on {part}: it stays at the front of the cabinet.", part=title)
            elif k - 1 in drawers or k in drawers:
                blocked[(role, "inset")] = tr("Drawer runners are screwed to {part}: it stays at the front of the "
                                              "cabinet.", part=title)
            elif inset > depth - MIN_INSET_DEPTH + 1e-6:
                blocked[(role, "inset")] = tr("{part} would be less than {minimum} mm deep.", part=title,
                                              minimum=f"{MIN_INSET_DEPTH:g}")
            else:
                found[role] = inset
        return found, blocked

    def _title_of(self, role: str) -> str:
        match = re.fullmatch(r"shelf_(?:b(\d)_)?(\d+)", role)
        if match is None:
            return role
        number = tr("Shelf {number}", number=int(match.group(2)))
        return f"{number} ({tr('Bay {number}', number=int(match.group(1)))})" if match.group(1) else number

    @property
    def own(self) -> Any:
        """The workshop's own connector of this cabinet (domain/connectors.OwnConnector), or None."""
        return read_own_connector(self.own_connector)

    def connector_of(self, role: str) -> str:
        """The connector of a board's own joints: its exception, else the cabinet's (October 2026)."""
        own = self.overrides_by_role().get(role, {}).get("connector") if self.overrides else None
        return own or self.connector

    def door_hinge(self, role: str) -> tuple[int, Any]:
        """(opening angle, hinge system or None for Freeniture's generic hinge) of one door: its own, else the
        cabinet's. A door's own system is a key of the shipped hardware library or "generic"."""
        own = self.overrides_by_role().get(role, {}) if self.overrides else {}
        angle = int(own.get("hinge_angle", self.hinge_angle))
        if "hinge_system" not in own:
            return angle, self.hinge_system
        key = str(own["hinge_system"]).strip()
        if key in ("", "generic"):
            return angle, None
        if self.hinge_system is not None and key == self.hinge_system.key:
            return angle, self.hinge_system
        return angle, system_from(key, "hinge")

    def shelf_fixed(self, role: str) -> bool:
        """The shelf is jointed like the carcass (fixed) rather than lying on pins: the rule or its own exception; a
        shelf between two drawers is fixed (October 2026)."""
        return self.shelf_kind(role) == "fixed"

    def shelf_kind(self, role: str) -> str:
        """What carries the shelf (SHELF_SUPPORTS): its own exception, else the cabinet's; a shelf between two drawers
        is fixed (October 2026)."""
        if role in self.fixed_shelves:          # made fixed for an upright on or under it: fixed for good
            return "fixed"
        own = self.overrides_by_role().get(role, {}).get("support") if self.corner_type != "l_shape" else None
        if not own and role in self.drawer_shelf_roles():
            return "fixed"
        return own or self.shelf_support

    def drawer_shelf_roles(self) -> frozenset[str]:
        """The shelves with a drawer between the shelves below and above them in their bay (the shelves as the rules
        place them, less the ones left out by an exception): a fixed board, or left out by ``drawer_shelves``."""
        if len(self.gap_drawers) < 2:
            return frozenset()
        slots = set(self.gap_drawer_slots())
        table = self.overrides_by_role() if self.overrides else {}
        found = set()
        for bay in range(self.bay_count):
            if not self.bay_upper_zone(bay):
                continue
            roles = [self.shelf_identity(bay, i)[1] for i in range(1, self.bay_shelf_count(bay) + 1)]
            roles = [role for role in roles if not table.get(role, {}).get("deleted")]
            found |= {role for gap, role in enumerate(roles, 1) if (bay, gap) in slots and (bay, gap + 1) in slots}
        return frozenset(found)

    def _normalise_handles(self) -> None:
        """One way to write the handles: a model only with handles and of their kind (else the kind's usual one), a
        colour only the model has; the drawers' own settings only when they have their own (a knob has no spacing)."""
        from .handles import DEFAULTS, MODELS, own_model
        handles = self.handle_type in ("bar", "knob")
        model = MODELS.get(self.handle_model)
        if not handles or (model is not None and model.kind != self.handle_type) or \
                self.handle_model == DEFAULTS.get(self.handle_type):
            object.__setattr__(self, "handle_model", "")
        if handles:     # a colour the model does not come in, or its usual one: ""
            usual = own_model(self.handle_type, self.handle_model)
            if self.handle_finish not in usual.finishes[1:]:
                object.__setattr__(self, "handle_finish", "")
        else:
            object.__setattr__(self, "handle_finish", "")
        if not handles or self.drawer_handles == "same":
            for name in ("drawer_handle_model", "drawer_handle_finish"):
                object.__setattr__(self, name, "")
            object.__setattr__(self, "drawer_handle_spacing", 128)
            object.__setattr__(self, "drawer_handle_position", "auto")
            if self.drawer_handles not in ("same", "own"):
                return
            object.__setattr__(self, "drawer_handles", "same")
            return
        own = MODELS.get(self.drawer_handle_model)
        if own is not None:                 # the model says bar or knob; a bar without a spacing gets its usual one
            if own.kind == "knob":
                object.__setattr__(self, "drawer_handle_spacing", 0)
            elif not self.drawer_handle_spacing:
                object.__setattr__(self, "drawer_handle_spacing", 128 if 128 in own.spacings else own.spacings[0])
        kind = "bar" if self.drawer_handle_spacing else "knob"
        if self.drawer_handle_model == DEFAULTS[kind]:
            object.__setattr__(self, "drawer_handle_model", "")
        usual = own_model(kind, self.drawer_handle_model if own is not None and own.kind == kind else "")
        if self.drawer_handle_finish not in usual.finishes[1:]:
            object.__setattr__(self, "drawer_handle_finish", "")

    def _check_handles(self) -> None:
        from .handles import check
        if self.drawer_handles not in ("same", "own"):
            raise ValueError(tr("The drawer fronts have the doors' handle (same) or their own (own)."))
        check(self.handle_model, self.handle_type, self.handle_spacing, self.handle_finish, tr("the doors"))
        _length("drawer_handle_spacing", self.drawer_handle_spacing, allow_zero=True)
        spacing = self.drawer_handle_spacing
        if spacing and (spacing % 32 or not 64 <= spacing <= 1216):
            raise ValueError(tr("The handle hole spacing must be 0 (knob) or a multiple of 32 between 64 and "
                                "1216 mm."))
        kind = "bar" if spacing else "knob"
        check(self.drawer_handle_model, kind, spacing, self.drawer_handle_finish, tr("the drawers"))
        from .legs import FINISHES
        for finish in (self.handle_finish, self.drawer_handle_finish):
            if finish and finish not in FINISHES:
                raise ValueError(tr("Unknown handle colour {key}.", key=finish))

    def drawer_own_handle(self, role: str) -> bool:
        """A drawer front with the drawers' own handle (not the doors')."""
        return self.drawer_handles == "own" and role.startswith("drawer_")

    def handle_of(self, role: str) -> tuple[str, str]:
        """(model key, colour or "" for the model's usual one) of the handle on a door or drawer front."""
        from .handles import MODELS, own_model
        kind = self.handle_choice(role)[0]
        if kind == "none":
            return "", ""
        drawer = self.drawer_own_handle(role)
        key = self.drawer_handle_model if drawer else self.handle_model
        finish = self.drawer_handle_finish if drawer else self.handle_finish
        model = own_model(kind, key if key in MODELS and MODELS[key].kind == kind else "")
        return model.key, (finish if finish in model.finishes else "")

    def handle_align(self, role: str) -> str:
        """Where the handles of this front's kind go by the cabinet's setting (the drawers' own, else the doors')."""
        return self.drawer_handle_position if self.drawer_own_handle(role) else self.handle_position

    def handle_choice(self, role: str) -> tuple[str, float, float]:
        """(kind, hole spacing, offset) of the handle on a door or drawer front with a bar handle or a knob by the
        rule: "bar" | "knob" | "none" (left off by an exception); a bar's spacing is its own (a longer or shorter bar
        on this front, also on a cabinet with knobs) or the cabinet's (the drawers' own for a drawer front when they
        have one); the offset (mm, + up) of its own exception."""
        spacing = float(self.drawer_handle_spacing if self.drawer_own_handle(role) else self.handle_spacing)
        kind = "bar" if spacing else "knob"
        if self.sliding and DOOR_ROLE.fullmatch(role):
            return "none", 0.0, 0.0         # sliding doors: the system's flush pulls (sliding.py), no handle
        if self.front_design == "finger" and (DOOR_ROLE.fullmatch(role) or FRONT_ROLE.fullmatch(role)):
            return "none", 0.0, 0.0         # a routed finger grip instead of a handle
        own = self.overrides_by_role().get(role, {})
        if self.inner_drawer(role):         # behind the doors a handle would hit them: a grip on the front's edge
            kind = "none"
        wanted = own.get("handle", kind)
        if wanted == "none":
            return "none", 0.0, 0.0
        if wanted == "knob":
            kind, spacing = "knob", 0.0
        elif wanted == "bar" and own.get("handle_spacing"):
            kind, spacing = "bar", float(own["handle_spacing"])
        return kind, spacing, float(own.get("handle_offset", 0.0))

    def _shelf_problem(self, part: "CabinetPart", z: float, low: float, high: float,
                       others: list[tuple[tuple, tuple, "CabinetPart"]]) -> str:
        """Why a shelf cannot stand at height z (its underside); "" when it can."""
        t, gap = part.size[2], SHELF_CLEARANCE
        if z < low + gap - 1e-6 or z + t > high - gap + 1e-6:
            return tr("{part} at {height} mm does not fit: it must stay between {low} and {high} mm (with {gap} mm of "
                      "room below and above).", part=part.display_name, height=f"{z:g}", low=f"{low + gap:g}",
                      high=f"{high - gap - t:g}", gap=f"{gap:g}")
        x0, x1 = part.position[0], part.position[0] + part.size[0]
        y0, y1 = part.position[1], part.position[1] + part.size[1]
        for low_corner, high_corner, other in others:
            if min(x1, high_corner[0]) - max(x0, low_corner[0]) <= 1e-6 or \
                    min(y1, high_corner[1]) - max(y0, low_corner[1]) <= 1e-6:
                continue
            if z + t + gap <= low_corner[2] + 1e-6 or z >= high_corner[2] + gap - 1e-6:
                continue
            return tr("{part} at {height} mm comes too close to {other}; a shelf needs {gap} mm of room below and "
                      "above.", part=part.display_name, height=f"{z:g}", other=other.display_name, gap=f"{gap:g}")
        return ""

    def _apply_shelf_exceptions(self, rows: list["CabinetPart"], values: dict[str, float],
                                blocked: dict[tuple[str, str], str]) -> list["CabinetPart"]:
        """Shelves left out, moved along their pin row (rows) or to a height; a move that does not fit is blocked."""
        table = self.overrides_by_role()
        movable = self.corner_type != "l_shape"         # an L shelf is two boards doweled together, with a cleat
        kept = []
        for part in rows:
            own = table.get(part.role, {}) if part.group == "shelf" and SHELF_ROLE.fullmatch(part.role) else {}
            for key in ("deleted", "height", "rows", "support", "inset"):
                if key in own and not movable:
                    blocked[(part.role, key)] = tr("An L-shaped corner shelf is two boards doweled together; change "
                                                   "the number of shelves of the cabinet instead.")
            if own.get("deleted") and movable:
                continue
            kept.append(part)
        if not movable:
            return kept
        moves: dict[int, tuple[str, float, str]] = {}
        for index, part in enumerate(kept):
            own = table.get(part.role, {}) if part.group == "shelf" else {}
            if "rows" in own:
                step = own["rows"] * SHELF_STEP
                expression = part.position_expressions[2]
                if step:
                    expression = f"{expression} {'+' if step > 0 else '-'} {_mm(abs(step))}"
                moves[index] = ("rows", round(part.position[2] + step, 6), expression)
            elif "height" in own:
                moves[index] = ("height", float(own["height"]), _mm(own["height"]))
        bounds = {}
        while moves:
            def place(i: int, part: "CabinetPart") -> tuple:
                z = moves[i][1] if i in moves else part.position[2]
                low = (part.position[0], part.position[1], z)
                return low, (low[0] + part.size[0], low[1] + part.size[1], z + part.size[2]), part
            failed = []
            for index, (key, z, _) in moves.items():
                part = kept[index]
                if part.bay not in bounds:
                    bounds[part.bay] = tuple(evaluate(e, values) for e in self._shelf_bounds(max(part.bay, 0)))
                others = [place(i, p) for i, p in enumerate(kept) if i != index]
                problem = self._shelf_problem(part, z, *bounds[part.bay], others)
                if problem:
                    blocked[(part.role, key)] = problem
                    failed.append(index)
            if not failed:
                break
            for index in failed:
                del moves[index]
        for index, (_, z, expression) in moves.items():
            part = kept[index]
            x, y, _ = part.position_expressions
            kept[index] = replace(part, position=(part.position[0], part.position[1], z),
                                  position_expressions=(x, y, expression))
        return kept

    def _apply_panel_exceptions(self, rows: list["CabinetPart"]) -> list["CabinetPart"]:
        """Material, edge bands and grain of single boards (a framed door's material reaches all its parts)."""
        table = self.overrides_by_role()
        result = []
        for part in rows:
            own = table.get(part.role, {})
            frame = FRAME_ROLE.fullmatch(part.role)
            leaf_material = table.get(frame.group(1), {}).get("material") if frame else None
            if not own and leaf_material is None:
                result.append(part)
                continue
            changes: dict[str, object] = {"material": own.get("material", leaf_material or part.material)}
            if "name" in own:
                changes["display_name"] = own["name"]
            (length_axis, _), (width_axis, _) = part.plane_axes()
            if "band_long" in own or "band_short" in own:
                long_count, short_count = part.band_counts
                long_count = own.get("band_long", long_count)
                short_count = own.get("band_short", short_count)
                bands = tuple((axis, count) for axis, count in ((length_axis, long_count), (width_axis, short_count))
                              if count)
                changes["band_edges"] = bands
                if bands and not part.band_thickness:
                    changes["band_thickness"] = FRONT_BAND_THICKNESS if part.group in ("front", "filler") \
                        else CARCASS_BAND_THICKNESS
                elif not bands:
                    changes["band_thickness"] = 0.0
            for key in ("band_x_end", "band_z_end"):
                if key in own:
                    changes[key] = own[key]
            if "band" in own and changes.get("band_edges", part.band_edges):
                changes["band_code"] = own["band"]
                if "band_thickness" in own:
                    changes["band_thickness"] = own["band_thickness"]
            if "grain" in own:
                changes["grain_axis"] = {"length": length_axis, "width": width_axis, "none": ""}[own["grain"]]
            result.append(replace(part, **changes))
        return result

    def _niche_leaves(self) -> list[DoorLeaf]:
        values = self.expression_values()
        leaves = []
        for k, expressions in enumerate(self._niche_door_expressions()):
            x, y, z, width, height = (evaluate(e, values) for e in expressions)
            _, role, number = self.niche_door_identity(k)
            leaves.append(DoorLeaf(number, role, (x, y, z), (width, self.front_thickness, height),
                                   self.hinge_side, self.door_style == "framed", 0, niche=True, index=k,
                                   label=tr("Door {number}", number=number)))
        return leaves

    def _upper_leaves(self) -> list[DoorLeaf]:
        if not self.door_bays():
            return []
        if self.sliding:
            return self._sliding_leaves()
        values = self.expression_values()
        if self.corner_type == "l_shape":
            return self._l_door_leaves(values)
        leaves = []
        for bay in self.door_bays():
            for k in range(self.door_count):
                _, role, number = self.door_identity(bay, k)
                x, y, z, width, height = (evaluate(e, values) for e in self._door_expressions(k, bay))
                leaves.append(DoorLeaf(number, role, (x, y, z), (width, self.front_thickness, height),
                                       self._rule_hinge_side(bay, k), self.door_style == "framed", bay, index=k,
                                       label=self._in_bay(tr("Door {number}", number=number), bay)))
        return leaves

    @property
    def door_size(self) -> tuple[float, float]:
        """(width, height) of the widest door."""
        leaves = self.door_leaves()
        if not leaves:
            return 0.0, 0.0
        widest = max(leaves, key=lambda leaf: leaf.size[0])
        return widest.size[0], widest.size[2]

    def door_hinge_sides(self) -> list[str]:
        """Hinge side of every door from left to right by the rule (see _rule_hinge_side)."""
        if self.corner_type == "l_shape":
            return ["right" if self.corner_side == "left" else "left", "bifold"][:self.door_count]
        return [self._rule_hinge_side(bay, k) for bay in self.door_bays() for k in range(self.door_count)]

    def _rule_hinge_side(self, bay: int, k: int) -> str:
        """Hinge side of door `k` of `bay` by the rule.

        Without partitions the doors of the front pair up (left half hinged left, right half right, a
        middle door on `hinge_side`). With partitions a pair in a bay opens like a double door, and
        single doors pair up across the cabinet by the place of their bay (bays in the left half hinged
        left, in the right half right, a middle bay on `hinge_side`), so a bay without doors (drawers
        down to the floor) never turns the doors of the other bays round.
        """
        if self.partition_count and self.door_count == 2:
            return "left" if k == 0 else "right"
        n, place = (self.bay_count, bay) if self.partition_count else (self.door_count, k)
        if n == 1 or (n % 2 and place == n // 2):
            side = self.hinge_side
        else:
            side = "left" if place < n / 2 else "right"
        bent = self._hinge_avoid()      # November 2026: never on a bent edge (no side behind it, or an arc)
        if side == "left" and "left" in bent and bay == 0 and k == 0 and                 ("right" not in bent or self.partition_count or "left" in self._front_bends()):
            return "right"
        if side == "right" and "right" in bent and bay == self.partition_count and k == self.door_count - 1 and                 ("left" not in bent or self.partition_count or "right" in self._front_bends()):
            return "left"
        return side

    def _hinge_avoid(self) -> set[str]:
        """The sides a door is better not hinged on: bent at the front edge, or at the top or bottom."""
        if not self.bends:
            return set()
        avoid = set(self._front_bends())
        for bend in bend_rules.bends_of(self.bends):
            if bend.edge in ("top_left", "top_right", "bottom_left", "bottom_right"):
                avoid.add(bend.edge.split("_")[1])
        return avoid

    def hinge_upright(self, leaf: DoorLeaf) -> str:
        """Role of the side or partition carrying the hinge plates of a door; "" when there is none."""
        if leaf.bifold:
            return ""
        if self.corner_type == "l_shape":
            return leaf.hinge_side
        if leaf.flap:
            return self.hinge_board(leaf, leaf.hinge_side)
        if leaf.span:                   # a door of the map: the upright at the edge of its first or last bay
            return self.bay_uprights(leaf.span[0])[0] if leaf.hinge_side == "left" else \
                self.bay_uprights(leaf.span[1])[1]
        if leaf.space:                  # a door over spaces: the side, partition or intermediate upright at its edge
            spaces = interior_tree.parse_front(leaf.space).spaces()
            return self.space_sides(spaces[0])[0] if leaf.hinge_side == "left" else self.space_sides(spaces[-1])[1]
        if leaf.niche:
            return "left" if leaf.hinge_side == "left" else "right"
        first = leaf.index == 0
        last = leaf.index == self.door_count - 1
        left, right = self.bay_uprights(leaf.bay)
        bent = self._front_bends()      # November 2026: a bent edge has no upright behind the door
        if "left" in bent and leaf.bay == 0:
            left = ""
        if "right" in bent and leaf.bay == self.partition_count:
            right = ""
        if self.corner_type == "blind":
            # The door's edge at the blind panel has no upright behind it.
            blind = self.corner_side
            return right if leaf.hinge_side == "right" and blind == "left" else \
                left if leaf.hinge_side == "left" and blind == "right" else ""
        if leaf.hinge_side == "left" and first:
            return left
        if leaf.hinge_side == "right" and last:
            return right
        return ""

    # --- the door map (October 2026) ------------------------------------------------------
    def gap_door_spans(self) -> list[tuple[int, int, int, int]]:
        """(first bay, last bay, lowest gap, highest gap) of every door of the door map: bays 0-based, gaps 1-based
        (the gaps of its first bay; the other bays' gaps meet its top and bottom)."""
        return [gap_door_span(code) for code in self.gap_doors]

    def gap_door_pairs(self) -> list[bool]:
        """Whether every door of the door map is a pair (two leaves), in the order of ``gap_door_spans``."""
        return [code >= GAP_DOOR_PAIR for code in self.gap_doors]

    @staticmethod
    def gap_door_code(first_bay: int, last_bay: int, low_gap: int, high_gap: int, pair: bool = False) -> int:
        """The ``gap_doors`` value of a door over these gaps (bays 0-based, gaps 1-based); ``pair``: two leaves."""
        return (first_bay + 1) * 1_000_000 + (last_bay + 1) * 10_000 + low_gap * 100 + high_gap + \
            (GAP_DOOR_PAIR if pair else 0)

    def _doorless(self) -> "Cabinet":
        """This cabinet without the door map and the doors' own settings: its shelves and boards as built, which the
        doors of the map are measured from."""
        return _cached_doorless(self)

    def gap_door_cells(self, span: tuple) -> list[tuple[int, int]] | None:
        """(bay, gap) of every gap a door of the map covers; None when the door does not fit the gaps (its bays' shelves
        do not meet its top and bottom, a bay without a shelf zone)."""
        b0, b1, g0, g1 = span
        if not 0 <= b0 <= b1 < self.bay_count or g0 < 1 or g1 < g0:
            return None
        base = self._doorless()
        values = base.expression_values()
        try:
            first = base.gap_bounds(b0)
            if g1 > len(first) or not base.bay_upper_zone(b0):
                return None
            low, high = evaluate(first[g0 - 1][0], values), evaluate(first[g1 - 1][1], values)
            cells = []
            for bay in range(b0, b1 + 1):
                if not base.bay_upper_zone(bay):
                    return None
                bounds = [(evaluate(a, values), evaluate(b, values)) for a, b in base.gap_bounds(bay)]
                inside = [g for g, (a, b) in enumerate(bounds, 1) if a >= low - 0.5 and b <= high + 0.5]
                if not inside or abs(bounds[inside[0] - 1][0] - low) > 0.5 or abs(bounds[inside[-1] - 1][1] - high) > 0.5:
                    return None
                cells += [(bay, gap) for gap in inside]
        except (IndexError, KeyError, ValueError, ZeroDivisionError):
            return None
        return cells

    def _check_gap_doors(self) -> None:
        if not self.gap_doors:
            return
        if self.is_gap or self.is_corner:
            raise ValueError(tr("Doors from the door map go on a straight cabinet."))
        taken: set[tuple[int, int]] = set()
        default = "inset" if self.door_overlay == "inset" else "overlay"
        for span in self.gap_door_spans():
            b0, b1, g0, g1 = span
            if not 0 <= b0 <= b1 < self.bay_count:
                raise ValueError(tr("The door map has a door over a bay this cabinet does not have."))
            ruled = next((bay for bay in range(b0, b1 + 1) if bay in self.door_bays()), None)
            if ruled is not None:
                raise ValueError(tr("Bay {bay} has its doors by the number of doors; set the number of doors to 0 to "
                                    "use the door map there.", bay=ruled + 1))
            cells = self.gap_door_cells(span)
            if cells is None:
                if b0 == b1:
                    raise ValueError(tr("Bay {bay} has no gaps {low}–{high} between its shelves for a door.",
                                        bay=b0 + 1, low=g0, high=g1))
                raise ValueError(tr("The door over bays {first}–{last} does not meet the shelves of every bay at its "
                                    "top and bottom.", first=b0 + 1, last=b1 + 1))
            if self.gap_doors[self.gap_door_spans().index(span)] >= GAP_DOOR_PAIR:
                values = self.expression_values()
                width = evaluate(self._gap_door_expressions(span, default, 1)[3], values)
                if width < MIN_PAIR_LEAF:
                    raise ValueError(tr("The door over {gaps} is too narrow for two doors: each would be {width} mm "
                                        "(at least {least} mm).", gaps=self._gap_label(span), width=f"{width:.0f}",
                                        least=f"{MIN_PAIR_LEAF:g}"))
            twice = taken & set(cells)
            if twice:
                bay, gap = min(twice)
                raise ValueError(tr("Two doors of the door map cover gap {gap} of bay {bay}.", bay=bay + 1, gap=gap))
            taken |= set(cells)
            if default == "inset" and len(cells) > 1:
                problem = self._inset_problem(span)
                if problem:
                    raise ValueError(problem)

    def _inset_problem(self, span: tuple) -> str:
        """Why a door of the map cannot sit inside the opening: a shelf or a partition it closes over stands at the
        front (it needs to stand back by the door's thickness); "" when it can."""
        b0, b1, _, _ = span
        cells = self.gap_door_cells(span) or []
        if len(cells) < 2 and b0 == b1:
            return ""
        base = self._doorless()
        parts = base.parts()
        values = base.expression_values()
        low = min(evaluate(base.gap_bounds(bay)[gap - 1][0], values) for bay, gap in cells)
        high = max(evaluate(base.gap_bounds(bay)[gap - 1][1], values) for bay, gap in cells)
        between = [p for p in parts if p.group == "shelf" and SHELF_ROLE.fullmatch(p.role) and b0 <= p.bay <= b1
                   and low < p.position[2] < high]
        between += [p for p in parts if p.role in {f"partition_{k}" for k in range(b0 + 1, b1 + 1)}]
        need = self.front_recess + self.front_thickness
        for part in between:
            if part.position[1] < need - 1e-6:
                return tr("{part} stands at the front behind the door: an inset door over it needs it set back at "
                          "least {depth} mm, or the door over the carcass edges.", part=part.display_name,
                          depth=f"{self.front_thickness:g}")
        return ""

    def _gap_door_expressions(self, span: tuple, fit: str, pair: int = 0) -> tuple[str, str, str, str, str]:
        """(x, y, z, width, height) of a door of the map: inside the opening (between the uprights and the boards
        above and below), or over the carcass edges like a full overlay front (the sides, the bottom and the top
        fully; half of a partition or a shelf it shares). ``pair``: its left (1) or right (2) leaf, half of it less
        half the gap between them."""
        x, y, z, width, height = self._gap_door_whole(span, fit)
        if not pair:
            return x, y, z, width, height
        half = f"(({width}) - FrontGap)/2"
        return (x if pair == 1 else f"{x} + {half} + FrontGap"), y, z, half, height

    def _gap_door_whole(self, span: tuple, fit: str) -> tuple[str, str, str, str, str]:
        b0, b1, g0, g1 = span
        base = self._doorless()
        low, high = base.gap_bounds(b0)[g0 - 1][0], base.gap_bounds(b0)[g1 - 1][1]
        if fit == "inset":
            return (f"{self._bay_left(b0)} + FrontGap/2", _plus(self._recess(), "0 mm") or "0 mm",
                    f"{low} + FrontGap/2", f"{self._bay_right(b1)} - ({self._bay_left(b0)}) - FrontGap",
                    f"{high} - {low} - FrontGap")
        left = "" if b0 == 0 else self._partition_centre(b0)
        right = "Width" if b1 == self.partition_count else self._partition_centre(b1 + 1)
        x = f"{left} + FrontGap/2" if left else "FrontGap/2"
        width = f"{right} - ({left}) - FrontGap" if left else f"{right} - FrontGap"
        bottom = f"{self._front_floor()} + FrontGap/2" if low == "(PlinthHeight + PanelThickness)" else \
            f"{low} - PanelThickness/2 + FrontGap/2"
        top = f"{self._front_ceiling()} - FrontGap/2" if high == "(Height - PanelThickness)" else \
            f"{high} + PanelThickness/2 - FrontGap/2"
        return x, "0 mm - FrontThickness", bottom, width, f"{top} - ({bottom})"

    def _gap_hinge_side(self, b0: int, b1: int) -> str:
        """Hinge side of a door of the map by the rule: like single doors in their bays (bays in the left half hinged
        left, in the right half right, a door in the middle on ``hinge_side``)."""
        middle, centre = (self.bay_count - 1) / 2, (b0 + b1) / 2
        if self.bay_count == 1 or abs(centre - middle) < 1e-9:
            return self.hinge_side
        return "left" if centre < middle else "right"

    def _gap_label(self, span: tuple) -> str:
        b0, b1, g0, g1 = span
        text = tr("Door (gap {gap})", gap=g0) if g0 == g1 else tr("Door (gaps {low}–{high})", low=g0, high=g1)
        if b1 > b0:
            return f"{text} ({tr('Bays {first}–{last}', first=b0 + 1, last=b1 + 1)})"
        return self._in_bay(text, b0)

    def _gap_leaf(self, span: tuple, fit: str, values: dict | None = None, pair: int = 0) -> "DoorLeaf":
        values = values if values is not None else self.expression_values()
        b0, b1, g0, g1 = span
        _, role, number = self.door_identity(b0, GAP_DOOR_BASE + g0 - 1 + (GAP_PAIR_NUMBER if pair == 2 else 0))
        x, y, z, width, height = (evaluate(e, values) for e in self._gap_door_expressions(span, fit, pair))
        hinge = {1: "left", 2: "right"}.get(pair) or self._gap_hinge_side(b0, b1)
        label = self._gap_label(span)
        if pair:
            label += " · " + (tr("left leaf") if pair == 1 else tr("right leaf"))
        return DoorLeaf(number, role, (x, y, z), (width, self.front_thickness, height), hinge,
                        self.door_style == "framed", b0, label=label, span=span, fit=fit, pair=pair)

    def _gap_door_leaves(self) -> list["DoorLeaf"]:
        if not self.gap_doors:
            return []
        values = self.expression_values()
        default = "inset" if self.door_overlay == "inset" else "overlay"
        leaves = []
        for span, pair in zip(self.gap_door_spans(), self.gap_door_pairs()):
            if self.gap_door_cells(span) is None:
                continue
            leaves += [self._gap_leaf(span, default, values, part) for part in ((1, 2) if pair else (0,))]
        return leaves

    def _add_gap_doors(self, rows: list[CabinetPart], values: dict[str, float]) -> None:
        """The doors of the door map, each over its gaps as built, inside the opening or over the carcass edges."""
        add = self._adder(rows, values)
        choices = self._exceptions()[0] if self.overrides else {}
        for leaf in self._gap_door_leaves():
            if self.overrides and leaf.role in choices:
                if choices[leaf.role] is None:          # left out by its own exception
                    continue
                leaf = choices[leaf.role]
            x, y, z, width, height = self._gap_door_expressions(leaf.span, leaf.fit, leaf.pair)
            self._add_door_at(add, (f"Door_{leaf.role[5:].upper()}", leaf.role, leaf.number), x, y, z, width,
                              height, leaf.bay, leaf.title)

    def edge_board(self, leaf: "DoorLeaf", side: str) -> CabinetPart | None:
        """The horizontal board along a door's top or bottom edge (behind it, or under its inset edge) that runs
        across the whole door; None when there is none."""
        reach = self.panel_thickness + self.front_gap + 1.0
        x0, x1 = leaf.position[0] + reach, leaf.position[0] + leaf.size[0] - reach
        z = leaf.position[2] if side == "bottom" else leaf.position[2] + leaf.size[2]
        for part in self._doorless().parts():
            if part.thickness_axis != "Z" or part.group not in ("carcass", "shelf"):
                continue
            if part.position[0] > x0 + 1e-6 or part.position[0] + part.size[0] < x1 - 1e-6:
                continue
            low, high = part.position[2], part.position[2] + part.size[2]
            if side == "bottom" and low - 1.0 <= z <= high + self.front_gap + 1.0:
                return part
            if side == "top" and low - self.front_gap - 1.0 <= z <= high + 1.0:
                return part
        return None

    def hinge_board(self, leaf: "DoorLeaf", side: str) -> str:
        """The fixed board along a door's top or bottom edge that carries the plates of a flap's hinges (the top, the
        bottom, a middle panel or a fixed shelf across the whole door); "" when there is none (a shelf on pins)."""
        board = self.edge_board(leaf, side)
        if board is None:
            return ""
        role = board.role
        fixed = role in ("top", "bottom") or role.startswith("divider") or (
            bool(SHELF_ROLE.fullmatch(role) or interior_tree.ISHELF_ROLE.fullmatch(role)) and self.shelf_fixed(role))
        return role if fixed else ""

    def hinge_arm(self, leaf: "DoorLeaf") -> str:
        """full | half | inset — the hinge a door needs on its hinge edge: inside the opening an inset crank (tam
        deve boynu); over a board it shares with the front beside it (a partition, a shelf, a middle panel) a half
        crank (yarım deve boynu); over the carcass edge the cabinet's overlay (full: a straight arm, düz)."""
        fit = leaf.fit or ("inset" if self.door_overlay == "inset" else "")
        if fit == "inset":
            return "inset"
        board = self.hinge_upright(leaf)
        if not board or leaf.bifold:
            return self.door_overlay
        if board in ("left", "right", "top", "bottom"):
            return "full" if leaf.span or leaf.space else self.door_overlay
        return "half"

    # --- generator ------------------------------------------------------
    def parts(self) -> tuple[CabinetPart, ...]:
        """Every part; computed once per cabinet and language (both are immutable inputs)."""
        return _cached_parts(self, language())[0]

    def blocked_exceptions(self) -> dict[tuple[str, str], str]:
        """(role, key) -> why that exception cannot be applied with the current rules (cabinet geometry only; the
        handle position also depends on where the cabinet hangs, see cabinet_exceptions.exception_states)."""
        blocked = dict(self._exceptions()[1])
        blocked.update(_cached_parts(self, language())[1])
        return blocked

    def _build(self) -> tuple[tuple[CabinetPart, ...], dict[tuple[str, str], str], tuple[CabinetPart, ...]]:
        """The parts by the rules, then the exceptions on top: shelves left out or moved, single boards in another
        material, banding or grain. Doors are built with their own style already (see _choose_leaves)."""
        rows = list(self._generate_parts())
        blocked: dict[tuple[str, str], str] = {}
        if self.corner_type == "l_shape" and "mount" in self.overrides_by_role().get("top", {}):
            blocked[("top", "mount")] = tr("The top of an L-shaped corner is two boards between its sides; it stays "
                                           "as the cabinet makes it.")
        blocked.update(self._insets()[1])
        blocked.update(self._drawer_blocked())
        if self.overrides:
            rows = self._apply_shelf_exceptions(rows, self.expression_values(), blocked)
        if self.splits:                     # November 2026: in the gaps as built, like the drawers below
            self._add_splits(rows, self.expression_values())
        if self.gap_drawers:                # they follow the shelves as built (moved or left out by an exception)
            self._add_gap_drawers(rows, self.expression_values())
        if self.space_drawers:              # stage 4: in the spaces of the splits as built
            self._add_space_drawers(rows, self.expression_values())
        if self.gap_doors:                  # the door map: over the gaps as built
            self._add_gap_doors(rows, self.expression_values())
        if self.space_doors:
            self._add_space_doors(rows, self.expression_values())
        if self.overrides:
            rows = self._apply_panel_exceptions(rows)
            rows = self._apply_thickness(rows, blocked)
            blocked.update(self._operations_blocked(rows))
            rows = self._unband_profiles(rows, blocked)
            rows = self._shape_parts(rows, blocked)
        if self.bends:                      # November 2026: the bent sides, and the boards beside them
            rows = self._bend_parts(rows, blocked)
        if self.back_split != "none" and not self.bends:    # the back in pieces, for packing (``_bend_parts``
            rows = self._split_back(rows)                       # splits it itself before its arcs)
        left_out: tuple[CabinetPart, ...] = ()
        if self.drawer_shelves == "none" and self.gap_drawers:     # the gaps stay as they were (``gap_bounds``)
            between = self.drawer_shelf_roles()
            left_out = tuple(p for p in rows if p.role in between)
            rows = [p for p in rows if p.role not in between]
        return tuple(rows), blocked, left_out

    def _apply_thickness(self, rows: list[CabinetPart], blocked: dict) -> list[CabinetPart]:
        """November 2026: boards in a thickness of their own (``THICK_ROLE``). The board keeps its outer face (or its
        centre); a board of the carcass, a shelf, the back or the plinth that meets the face that moves (or reaches
        into the board, a back in its groove) follows it. Refused, with the reason, where something else (a drawer, an
        inset door) would stand in the thicker board, or a board that follows would get too short."""
        wanted = {role: own["thickness"] for role, own in self.overrides_by_role().items() if "thickness" in own}
        if not wanted:
            return rows
        if self.corner_type == "l_shape" or self.bends or self.unit_type != "cabinet":
            reason = tr("A board of its own thickness is for a plain cabinet: not an L-shaped corner, bent edges or "
                        "an appliance unit.")
            for role in wanted:
                blocked[(role, "thickness")] = reason
            return rows
        parts = list(rows)
        for role, thickness in wanted.items():
            index = next((i for i, p in enumerate(parts) if p.role == role), None)
            if index is None:
                continue
            moved, reason = self._thicker(parts, index, float(thickness))
            if reason:
                blocked[(role, "thickness")] = reason
            else:
                parts = moved
        return parts

    def _thicker(self, parts: list[CabinetPart], index: int, thickness: float) -> tuple[list[CabinetPart], str]:
        """The parts with ``parts[index]`` made ``thickness`` thick (see ``_apply_thickness``), or why not."""
        board = parts[index]
        a = "XYZ".index(board.thickness_axis)
        old = board.size[a]
        delta = thickness - old
        if abs(delta) < 1e-6:
            return parts, ""
        keep = THICKNESS_KEEPS.get(board.role) or ("min" if board.group == "shelf" else "mid")
        p0, p1 = board.position[a], board.position[a] + old
        q0 = p0 if keep == "min" else p0 - delta if keep == "max" else p0 - delta / 2
        q1 = q0 + thickness
        others = [i for i in range(3) if i != a]
        name = board.display_name.lower()

        def moved(part: CabinetPart, low: float, high: float) -> CabinetPart:
            """``part`` with its low end moved by ``low`` and its high end by ``high`` along the board's axis."""
            position, size = list(part.position), list(part.size)
            places, sizes = list(part.position_expressions), list(part.size_expressions)
            if abs(low) > 1e-9:
                position[a] += low
                size[a] -= low
                places[a] = _plus(places[a], _mm(low)) if low > 0 else _minus(places[a], _mm(-low))
                sizes[a] = _minus(sizes[a], _mm(low)) if low > 0 else _plus(sizes[a], _mm(-low))
            if abs(high) > 1e-9:
                size[a] += high
                sizes[a] = _plus(sizes[a], _mm(high)) if high > 0 else _minus(sizes[a], _mm(-high))
            return replace(part, position=tuple(round(v, 6) for v in position),
                           size=tuple(round(v, 6) for v in size), position_expressions=tuple(places),
                           size_expressions=tuple(sizes))

        result = list(parts)
        thick = moved(board, q0 - p0, q1 - p1)
        sizes = list(thick.size_expressions)
        sizes[a] = _mm(thickness)
        result[index] = replace(thick, size=tuple(thickness if k == a else v for k, v in enumerate(thick.size)),
                                size_expressions=tuple(sizes))
        for i, other in enumerate(parts):
            if i == index:
                continue
            if any(min(board.position[k] + board.size[k], other.position[k] + other.size[k]) -
                   max(board.position[k], other.position[k]) < 0.5 for k in others):
                continue                                    # beside it, not against its face
            n0, n1 = other.position[a], other.position[a] + other.size[a]
            low = high = 0.0
            if n0 < p0 - 1e-6 and p0 - THICKNESS_FOLLOW <= n1 < p1 - 1e-6:
                high = q0 - p0                              # below it (or left, in front): its end follows the face
            elif n1 > p1 + 1e-6 and p0 + 1e-6 < n0 <= p1 + THICKNESS_FOLLOW:
                low = q1 - p1
            # A board that runs into it follows; one lying parallel to it (a shelf under the top) never gets thinner.
            follows = other.group in THICKNESS_GROUPS and other.thickness_axis != board.thickness_axis \
                and bool(low or high)
            runs = other.group == "drawer" and a == 0 and (
                (abs(q1 - p1) > 1e-6 and 0 <= n0 - p1 <= THICKNESS_RUNNER_GAP) or
                (abs(q0 - p0) > 1e-6 and 0 <= p0 - n1 <= THICKNESS_RUNNER_GAP))
            if runs:                                        # its runners need the gap they have
                return parts, tr("A drawer runs on the {board}: its runners need the gap the drawer box leaves, so "
                                 "this board keeps the cabinet's thickness.", board=name)
            if not follows:
                if min(q1, n1) - max(q0, n0) > 0.05 and not (n0 < p0 - 1e-6 and n1 > p1 + 1e-6):
                    return parts, tr("{part} stands where the thicker {board} would be; move it or keep the "
                                     "thickness.", part=other.display_name, board=name)
                continue
            follower = moved(other, low, high)
            if follower.size[a] < THICKNESS_MIN_LENGTH:
                return parts, tr("{part} would be too short beside the thicker {board}.", part=other.display_name,
                                 board=name)
            result[i] = follower
        return result, ""

    def _operations_blocked(self, rows: list[CabinetPart]) -> dict[tuple[str, str], str]:
        """A part's own operations that do not fit its board (as built) are kept and not machined; so is a Formniture
        design that does not fit its front (November 2026)."""
        from .formniture_link import designs
        from .operations import fit, parse_operations
        result = dict(designs(self, rows)[1])
        parts = {p.role: p for p in rows}
        for role, own in self.overrides_by_role().items():
            if "ops" not in own or role not in parts:
                continue
            part = parts[role]
            try:
                fit(parse_operations(own["ops"]), part.size, part.thickness_axis)
            except ValueError as exc:
                result[(role, "ops")] = str(exc)
        return result

    def _shape_parts(self, rows: list[CabinetPart], blocked: dict) -> list[CabinetPart]:
        """November 2026: a board with a shape of its own gets its outline (``CabinetPart.shape``); a shape that does
        not fit the board as built (made smaller) is kept and not applied."""
        table = self.overrides_by_role()
        if not any("shape" in own for own in table.values()):
            return rows
        from .board_shape import fit
        result = []
        for part in rows:
            text = table.get(part.role, {}).get("shape")
            if not text:
                result.append(part)
                continue
            try:
                result.append(replace(part, shape=fit(text, part.size, part.thickness_axis)))
            except ValueError as exc:
                blocked[(part.role, "shape")] = str(exc)
                result.append(part)
        return result

    def _bend_parts(self, rows: list[CabinetPart], blocked: dict) -> list[CabinetPart]:
        """November 2026: a bent board keeps its straight part (its box) and carries its bends; a board across the
        arc's plane loses the corner the arc takes (its outline), a board along the run stops beside it, a board the
        run replaces ("far") is left out; formers and a lining go inside the arc; a part standing in the arc's way is
        refused."""
        from .bends import PartBend, geometry, kerfs
        parts = {p.role: p for p in rows}
        bends = bend_rules.bends_of(self.bends)
        corners: list[dict] = []
        bent: dict[str, CabinetPart] = {}
        replaced: set[str] = set()
        for role in dict.fromkeys(b.bent for b in bends):
            part = parts.get(role)
            if part is None:
                raise ValueError(tr("{edge}: this cabinet has no board to bend there.",
                                    edge=bend_rules.edge_name(next(b.edge for b in bends if b.bent == role))))
            position, size = list(part.position), list(part.size)
            places, sizes = list(part.position_expressions), list(part.size_expressions)
            carried = []
            for bend in (b for b in bends if b.bent == role):
                name = bend_rules.edge_name(bend.edge)
                t, a, s1, s2 = geometry(bend.edge, role)
                thickness = part.size[t]
                smallest = max(bend_rules.min_radius(thickness, self.kerf_width, self.kerf_pitch, self.kerf_skin),
                               thickness + 1)
                if bend.radius < smallest - 1e-9:
                    raise ValueError(tr("{edge}: a radius of {radius} mm is too tight for these kerfs; at least "
                                        "{minimum} mm (or kerfs closer together, or wider).", edge=name,
                                        radius=f"{bend.radius:g}", minimum=f"{math.ceil(smallest):g}"))
                corner_a, other = self._bend_corner(bend, part, parts, a, s2)
                run = bend.run
                meets = ""
                if bend.far:
                    far = other.position[t] + other.size[t] if s1 > 0 else other.position[t]
                    outer = part.position[t] if s1 > 0 else part.position[t] + part.size[t]
                    run = round(s1 * (far - outer) - bend.radius, 3)
                    if run < -1e-6:
                        raise ValueError(tr("{edge}: the arc is wider than the board it replaces.", edge=name))
                    replaced.add(other.role)
                    meets = "right" if role == "left" else "left"
                elif other is not None:
                    meets = other.role
                if s2 > 0:
                    shift = round(corner_a + bend.radius - position[a], 3)
                    position[a] += shift
                    places[a] = _plus(places[a], _mm(shift)) if shift > 0 else _minus(places[a], _mm(-shift))
                    size[a] -= shift
                    sizes[a] = _minus(sizes[a], _mm(shift)) if shift > 0 else _plus(sizes[a], _mm(-shift))
                else:
                    cut = round(position[a] + size[a] - (corner_a - bend.radius), 3)
                    size[a] -= cut
                    sizes[a] = _minus(sizes[a], _mm(cut)) if cut > 0 else _plus(sizes[a], _mm(-cut))
                carried.append(PartBend(bend.edge, t, a, s1, s2, bend.radius, run, thickness,
                                        kerfs(bend.radius, thickness, self.kerf_width, self.kerf_pitch, self.kerf_skin),
                                        bend.join, meets, bend.far, bend.cover))
            if size[carried[0].a] < bend_rules.MIN_STRAIGHT - 1e-6:
                raise ValueError(tr("{part} keeps too little straight between its bends.", part=part.display_name))
            shaped = replace(part, position=tuple(position), size=tuple(size), position_expressions=tuple(places),
                             size_expressions=tuple(sizes), bends=tuple(carried))
            bent[role] = shaped
            for item in carried:
                ct, ca = item.corner(shaped)
                low, high = item.span(shaped)
                source = next(b for b in bends if b.edge == item.edge)
                corners.append({"edge": item.edge, "t": item.t, "a": item.a, "h": item.h, "ct": ct, "ca": ca,
                                "s1": item.s1, "s2": item.s2, "radius": item.radius, "extend": item.extend,
                                "thickness": item.thickness, "low": low, "high": high, "cover": item.cover,
                                "support": source.support, "role": role,
                                "far_meets": item.meets if item.far else "",
                                "fronts": item.edge in ("top_left", "top_right", "bottom_left", "bottom_right")})
        own_shapes = self.overrides_by_role()
        result = []
        for part in rows:
            if part.role in replaced:
                continue
            if part.role in bent:
                result.append(bent[part.role])
                continue
            hits = [c for c in corners if c["fronts"]] if part.group in ("front", "drawer") else corners
            if part.role == "back" and self.back_split != "none":
                result += self._split_back_at_bends(part, rows, hits, blocked, own_shapes)
                continue
            result.append(self._clip_at_bends(part, hits, blocked, own_shapes) if hits else part)
        for corner in corners:
            result += self._arc_insides(corner, result)
        return result

    def _bend_corner(self, bend, part: CabinetPart, parts: dict, a: int, s2: int):
        """(the corner's coordinate along a, the board along the run or None) of a bend: where the bent board and the
        board it turns into meet at their outer faces; refused when they do not (a plinth between the sides under
        the bottom, sides running past the top)."""
        name = bend_rules.edge_name(bend.edge)
        end = part.position[a] if s2 > 0 else part.position[a] + part.size[a]
        if bend.edge in bend_rules.VERTICAL or bend.edge.split("_")[1] in ("front", "back"):
            return end, None
        first, second = bend.edge.split("_")
        other = parts.get(first if bend.bent == second else second)
        if other is None:
            raise ValueError(tr("{edge}: this cabinet has no board to bend there.", edge=name))
        far = other.position[a] if s2 > 0 else other.position[a] + other.size[a]
        side, board = (part, other) if bend.bent == second else (other, part)
        if first == "top":
            meet = board.position[2] + board.size[2] - (side.position[2] + side.size[2])
        else:
            meet = side.position[2] - board.position[2]
        if second == "left":
            beside = board.position[0] - side.position[0]
        else:
            beside = side.position[0] + side.size[0] - (board.position[0] + board.size[0])
        if not -1e-6 <= meet <= board.size[2] + 1e-6 or not -1e-6 <= beside <= side.size[0] + 1e-6:
            if first == "bottom":
                raise ValueError(tr("{edge}: the sides run on below the bottom (a plinth between them); a bent bottom "
                                    "edge needs the bottom at the foot of the sides.", edge=name))
            raise ValueError(tr("{edge}: the side and the board it turns into do not meet at their outer faces.",
                                edge=name))
        return far, other

    def _arc_insides(self, corner: dict, rows: list[CabinetPart]) -> list[CabinetPart]:
        """The lining inside an arc (flexible board, ``bends.ArcPiece``) and the formers under it (quarter discs,
        spread along the arc between the boards already there)."""
        from .bends import ArcPiece, AXES, outline_words, world
        from .board_shape import fit
        added: list[CabinetPart] = []
        t, a, h, s1, s2 = corner["t"], corner["a"], corner["h"], corner["s1"], corner["s2"]
        radius, thickness, cover = corner["radius"], corner["thickness"], corner["cover"]
        centre = (corner["ct"] + s1 * radius, corner["ca"] + s2 * radius)
        low, high = corner["low"], corner["high"]
        name = bend_rules.edge_name(corner["edge"])
        inner = radius - thickness

        def box(r_out: float, h0: float, h1: float) -> tuple[tuple, tuple]:
            ends_t = sorted((centre[0], centre[0] - s1 * r_out))
            ends_a = sorted((centre[1], centre[1] - s2 * r_out))
            position, size = [0.0] * 3, [0.0] * 3
            position[t], size[t] = ends_t[0], ends_t[1] - ends_t[0]
            position[a], size[a] = ends_a[0], ends_a[1] - ends_a[0]
            position[h], size[h] = h0, h1 - h0
            return tuple(round(v, 3) for v in position), tuple(round(v, 3) for v in size)
        if cover:
            position, size = box(inner, low, high)
            piece = ArcPiece(t, a, s1, s2, centre, inner - cover, inner)
            added.append(CabinetPart(f"Cabinet_BendCover_{corner['edge']}", f"bend_cover_{corner['edge']}", size,
                                     position, tuple(_mm(v) for v in size), tuple(_mm(v) for v in position),
                                     AXES[t], "MDF", tr("{edge}: lining of the arc", edge=name), "carcass",
                                     arc=piece))
        count = corner["support"]
        rho = inner - cover
        if not count or rho < 10:
            return added
        board = self.panel_thickness
        def in_corner(p: CabinetPart) -> bool:
            xs = sorted(s1 * (v - corner["ct"]) for v in (p.position[t], p.position[t] + p.size[t]))
            ys = sorted(s2 * (v - corner["ca"]) for v in (p.position[a], p.position[a] + p.size[a]))
            return xs[0] < radius and xs[1] > 0 and ys[0] < radius and ys[1] > 0
        taken = sorted((p.position[h], p.position[h] + p.size[h]) for p in rows
                       if p.thickness_axis == AXES[h] and not p.bends and p.arc is None
                       and p.position[h] < high and p.position[h] + p.size[h] > low and in_corner(p))
        free, start = [], low
        for t0, t1 in taken:
            if t0 - start >= board + 2:
                free.append((start, t0))
            start = max(start, t1)
        if high - start >= board + 2:
            free.append((start, high))
        if not free:
            return added
        total = sum(f1 - f0 for f0, f1 in free)
        places = []
        for k in range(count):
            target = total * (k + 1) / (count + 1)
            for f0, f1 in free:
                if target <= f1 - f0 + 1e-9:
                    middle = min(max(f0 + target, f0 + board / 2), f1 - board / 2)
                    places.append(middle)
                    break
                target -= f1 - f0
        accepted: list[float] = []
        for middle in places:
            h0 = round(middle - board / 2, 3)
            if any(h0 < q + board and h0 + board > q for q in accepted):
                continue
            accepted.append(h0)
            number = len(accepted)
            position, size = box(rho, h0, h0 + board)
            part = CabinetPart(f"Cabinet_BendSupport_{corner['edge']}_{number}",
                               f"bend_support_{corner['edge']}_{number}", size, position,
                               tuple(_mm(v) for v in size), tuple(_mm(v) for v in position), AXES[h], self.material,
                               tr("{edge}: support arc {number}", edge=name, number=number), "carcass")
            disc = [(centre[0], centre[1]), (centre[0] - s1 * rho, centre[1]), (centre[0], centre[1] - s2 * rho)]
            vertices = [(world(t, a, disc[0], 0.0), None), (world(t, a, disc[1], 0.0), world(t, a, centre, 0.0)),
                        (world(t, a, disc[2], 0.0), None)]
            added.append(replace(part, shape=fit(outline_words(part, vertices), part.size, part.thickness_axis)))
        return added

    def _split_back_at_bends(self, back: CabinetPart, rows: list[CabinetPart], corners: list[dict], blocked: dict,
                             own_shapes: dict) -> list[CabinetPart]:
        """December 2026: a split back beside bent edges. The whole back stops beside the bends and loses the corners
        the arcs take as one board (its cuts stay where they were); each piece keeps only the part of that outline
        it covers, so a piece far from the bent edge stays a plain rectangle."""
        from .bends import outline_words
        from .board_shape import clip_strip, fit
        from .operations import board_axes
        whole = self._clip_at_bends(back, corners, blocked, own_shapes) if corners else back
        split = self._split_back([replace(whole, shape=()) if p is back else p for p in rows])
        pieces = [p for p in split if p.role == "back" or re.fullmatch(r"back_\d+", p.role)]
        if not whole.shape:
            return pieces
        axis = 0 if self.back_split_axis == "width" else 2
        _, length, width = board_axes(whole.size, whole.thickness_axis)
        along = 0 if length == axis else 1

        def world(u: float, v: float) -> tuple:
            point = list(whole.position)
            point[length] += u
            point[width] += v
            return tuple(point)
        result = []
        for piece in pieces:
            low = piece.position[axis] - whole.position[axis]
            kept = clip_strip(whole.shape, along, low, low + piece.size[axis])
            if len(kept) <= 4 and all(centre is None for _, _, centre in kept):
                result.append(piece)
                continue
            vertices = [(world(u, v), world(*centre) if centre else None) for u, v, centre in kept]
            try:
                shape = fit(outline_words(piece, vertices), piece.size, piece.thickness_axis)
            except ValueError as exc:
                raise ValueError(tr("{part} cannot follow the bent edge: {reason}", part=piece.display_name,
                                    reason=str(exc))) from None
            result.append(replace(piece, shape=shape))
        return result

    @staticmethod
    def _clip_at_bends(part: CabinetPart, corners: list[dict], blocked: dict, own_shapes: dict) -> CabinetPart:
        """A board beside bent edges: shortened along a run it lies along, cut round an arc whose plane it lies in,
        refused when it stands across the arc or against its outside."""
        from .bends import AXES, corner_path, outline_words
        from .board_shape import fit
        axis = AXES.index(part.thickness_axis)

        def box(p: CabinetPart, i: int) -> tuple[float, float]:
            return p.position[i], p.position[i] + p.size[i]

        def local(c: dict, p: CabinetPart) -> tuple[tuple[float, float], tuple[float, float]]:
            """The board's extent in the bend's frame: (x low, x high), (y low, y high)."""
            xs = sorted(c["s1"] * (v - c["ct"]) for v in box(p, c["t"]))
            ys = sorted(c["s2"] * (v - c["ca"]) for v in box(p, c["a"]))
            return (xs[0], xs[1]), (ys[0], ys[1])

        def across(c: dict, p: CabinetPart) -> bool:
            h0, h1 = box(p, c["h"])
            return h0 < c["high"] - 1e-6 and h1 > c["low"] + 1e-6
        shortened, rounded, set_back = [], [], []
        for c in corners:
            if part.role == c["far_meets"]:     # the side the run to the far side ends on (``_bend_seams``)
                continue
            (x0, x1), (y0, y1) = local(c, part)
            reach = c["radius"] + c["extend"]
            if x1 <= 1e-6 and x1 > -1 and y0 < c["radius"] - 1e-6 and y1 > 1e-6 and across(c, part) \
                    and axis != c["h"]:
                raise ValueError(tr("{part} stands against the outside of the bent edge.", part=part.display_name))
            behind = axis == c["a"] and y1 <= 1e-6 and y1 > -part.size[axis] - 1 and across(c, part) and x0 < reach
            if not behind and (x1 <= 1e-6 or x0 >= reach - 1e-6 or y1 <= 1e-6 or y0 >= c["radius"] - 1e-6):
                continue
            if axis == c["h"]:
                rounded.append(c)
            elif axis == c["a"]:
                if across(c, part):
                    shortened.append((c, behind))
            elif part.group == "shelf" and across(c, part):
                set_back.append(c)
            elif across(c, part) or part.group != "shelf":
                raise ValueError(tr("{part} stands in the way of the bent edge.", part=part.display_name))
        if not shortened and not rounded and not set_back:
            return part
        position, size = list(part.position), list(part.size)
        places, sizes = list(part.position_expressions), list(part.size_expressions)
        for c in set_back:          # a shelf under a top bent at its front: back behind the arc and the run
            a, radius = c["a"], c["radius"]
            (x0, x1), _ = local(c, part)
            rho = radius - c["thickness"] - c["cover"]
            need = 0.0
            if x1 > radius - 1e-6 and x0 < radius + c["extend"] - 1e-6:
                need = c["thickness"]
            x = max(x0, 0.0)
            if x < radius:
                need = max(need, radius - math.sqrt(max(0.0, rho * rho - (radius - x) ** 2))
                           if radius - x <= rho else radius)
            need += SHELF_ARC_CLEARANCE
            if c["s2"] > 0 and position[a] < c["ca"] + need:
                shift = round(c["ca"] + need - position[a], 3)
                position[a] += shift
                size[a] -= shift
                places[a] = _plus(places[a], _mm(shift))
                sizes[a] = _minus(sizes[a], _mm(shift))
            elif c["s2"] < 0 and position[a] + size[a] > c["ca"] - need:
                cut = round(position[a] + size[a] - (c["ca"] - need), 3)
                size[a] -= cut
                sizes[a] = _minus(sizes[a], _mm(cut))
            if size[a] < SHELF_MIN_DEPTH:
                raise ValueError(tr("{part} stands in the arc of the bent edge; move it away from the edge.",
                                    part=part.display_name))
        for c, behind in shortened:
            t = c["t"]
            radius, thickness = c["radius"], c["thickness"]
            (_, _), (near, _) = local(c, replace(part, position=tuple(position), size=tuple(size)))
            rho = radius - thickness - c["cover"]
            if behind:
                need = radius
            elif near < thickness - 1e-6:
                need = radius + c["extend"]
            elif part.group == "shelf":
                raise ValueError(tr("{part} stands in the arc of the bent edge; move it away from the edge.",
                                    part=part.display_name))
            elif radius - near <= rho:
                need = radius - math.sqrt(max(0.0, rho * rho - (radius - near) ** 2))
            else:
                need = radius
            if c["s1"] > 0 and position[t] < c["ct"] + need:
                shift = round(c["ct"] + need - position[t], 3)      # the native expression takes it to the µm
                position[t] += shift
                size[t] -= shift
                places[t] = _plus(places[t], _mm(shift))
                sizes[t] = _minus(sizes[t], _mm(shift))
            elif c["s1"] < 0 and position[t] + size[t] > c["ct"] - need:
                cut = round(position[t] + size[t] - (c["ct"] - need), 3)
                size[t] -= cut
                sizes[t] = _minus(sizes[t], _mm(cut))
            if size[t] < 1:
                raise ValueError(tr("{part} stands in the way of the bent edge.", part=part.display_name))
        part = replace(part, position=tuple(position), size=tuple(size), position_expressions=tuple(places),
                       size_expressions=tuple(sizes))
        if not rounded:
            return part
        p_axis, q_axis = [i for i in range(3) if i != axis]
        lo = [part.position[i] for i in range(3)]
        hi = [part.position[i] + part.size[i] for i in range(3)]
        rectangle = []
        for p_value, q_value in ((lo[p_axis], lo[q_axis]), (hi[p_axis], lo[q_axis]), (hi[p_axis], hi[q_axis]),
                                 (lo[p_axis], hi[q_axis])):
            point = [0.0, 0.0, 0.0]
            point[p_axis], point[q_axis], point[axis] = p_value, q_value, lo[axis]
            rectangle.append(tuple(point))
        vertices: list[tuple[tuple, tuple | None]] = []
        for index, vertex in enumerate(rectangle):
            hit = next((c for c in rounded
                        if abs(vertex[c["t"]] - (lo[c["t"]] if c["s1"] > 0 else hi[c["t"]])) < 1e-9
                        and abs(vertex[c["a"]] - (lo[c["a"]] if c["s2"] > 0 else hi[c["a"]])) < 1e-9), None)
            if hit is None:
                vertices.append((vertex, None))
                continue
            c = hit
            t, a = c["t"], c["a"]
            u, v = c["s1"] * (vertex[t] - c["ct"]), c["s2"] * (vertex[a] - c["ca"])
            if across(c, part):
                rho, run = c["radius"] - c["thickness"] - c["cover"], c["thickness"]
            elif min(u, v) > 0:                 # a door in front of the arc: round with its reveal
                rho, run = c["radius"] - min(u, v), None
            else:                               # a top over the sides, a bottom under them: round their outside
                rho, run = c["radius"] + max(0.0, min(-u, -v)), None
            path, arcs = corner_path(u, v, c["radius"], rho, c["extend"], run)
            points = []
            for pu, pv in path:
                point = list(vertex)
                point[t], point[a] = c["ct"] + c["s1"] * pu, c["ca"] + c["s2"] * pv
                points.append(tuple(point))
            before = rectangle[index - 1]
            if abs(before[t] - vertex[t]) > 1e-9:       # arrived along the edge across: the corner the other way round
                points.reverse()
                arcs = {len(path) - 2 - j for j in arcs}
            centre = list(vertex)
            centre[t], centre[a] = c["ct"] + c["s1"] * c["radius"], c["ca"] + c["s2"] * c["radius"]
            for j, point in enumerate(points):
                vertices.append((point, tuple(centre) if j in arcs else None))
        kept: list[tuple[tuple, tuple | None]] = []
        for point, centre in vertices:
            if kept and math.dist(kept[-1][0], point) < 1e-6:
                kept[-1] = (point, centre)
                continue
            kept.append((point, centre))
        if math.dist(kept[0][0], kept[-1][0]) < 1e-6:
            kept.pop()
        if len(kept) <= 4 and all(c is None for _, c in kept):
            return part
        try:
            shape = fit(outline_words(part, kept), part.size, part.thickness_axis)
        except ValueError as exc:
            raise ValueError(tr("{part} cannot follow the bent edge: {reason}", part=part.display_name,
                                reason=str(exc))) from None
        if "shape" in own_shapes.get(part.role, {}):
            blocked[(part.role, "shape")] = tr("The bent edge shapes this board; its own shape waits.")
        return replace(part, shape=shape)

    def board_shapes(self) -> dict[str, tuple]:
        """{role: outline} of the boards cut to a shape of their own (November 2026, ``board_shape``)."""
        return {part.role: part.shape for part in self.parts() if part.shape}

    def _unband_profiles(self, rows: list[CabinetPart], blocked: dict) -> list[CabinetPart]:
        """November 2026: an edge with a chamfer, a roundover or a cove of its own is not edge banded (it is
        lacquered or oiled); the board's other bands stay."""
        from .operations import PROFILE_KINDS, face_code, parse_operations
        from .formniture_link import designs, edge_operations
        table = self.overrides_by_role()
        machined = designs(self, rows)[0] if any("design" in own for own in table.values()) else {}
        result = []
        for part in rows:
            text = table.get(part.role, {}).get("ops")
            own = list(parse_operations(text)) if text and (part.role, "ops") not in blocked else []
            if part.role in machined:                               # a Formniture design's edge profile
                from .formniture_link import front_face
                own += edge_operations(machined[part.role], front_face(self, part).endswith("-"))
            if not own or not part.band_thickness:
                result.append(part)
                continue
            ends = tuple(sorted({(code[0], "min" if code[1] == "-" else "max") for code in
                                 (face_code(part.size, part.thickness_axis, op.edge)
                                  for op in own if op.kind in PROFILE_KINDS)}))
            result.append(replace(part, band_off=ends) if ends else part)
        return result

    def own_operations(self) -> dict[str, list]:
        """{role: cuts (``operations.Cut``)} of the grooves, rabbets and holes on single parts: the user's own, and those
        the rules make (October 2026: Gola profile notches, CNC front designs; ``front_designs.rule_cuts``)."""
        from .front_designs import rule_cuts
        result = rule_cuts(self)
        if not self.overrides:
            return result
        from .formniture_link import edge_operations, front_face
        from .operations import fit, parse_operations
        blocked = self.blocked_exceptions()
        parts = {p.role: p for p in self.parts()}
        machined = self.front_machining()
        for role, own in self.overrides_by_role().items():
            if role not in parts:
                continue
            part = parts[role]
            if "ops" in own and (role, "ops") not in blocked:
                result[role] = result.get(role, []) + fit(parse_operations(own["ops"]), part.size,
                                                          part.thickness_axis)
            # A Formniture design's edge profile (November 2026), on the front's face to the room.
            edges = edge_operations(machined[role], front_face(self, part).endswith("-")) if role in machined else ()
            if edges:
                result[role] = result.get(role, []) + fit(edges, part.size, part.thickness_axis)
        return result

    def front_machining(self) -> dict:
        """{role: ``formniture.domain.build.Machining``} of the fronts with a Formniture design that fits them
        (November 2026, ``formniture_link``); its cuts are modelled by ``cad.holes``."""
        if not any(o.key == "design" for o in self.overrides):
            return {}
        from .formniture_link import designs
        return designs(self, self.parts())[0]

    def _add_plinths(self, add, carcass_depth: str) -> None:
        """The plinth in front (between the sides, or clipped on the legs as wide as the cabinet), the one at the back
        and the supports between them (November 2026)."""
        cb = CARCASS_BAND_THICKNESS
        width, x = ("Width", "0 mm") if self.clip_plinth else ("Width - 2*PanelThickness", "PanelThickness")
        add("Cabinet_Plinth", "plinth", (width, "PanelThickness", "PlinthHeight"), (x, "PlinthSetback", "0 mm"), "Y",
            self.material, tr("Plinth"), "plinth", (("X", 1),), cb, "X")
        rear = carcass_depth
        if self.plinth_back:
            back = self.plinth_back_setback
            rear = _minus(carcass_depth, "PanelThickness", _mm(back) if back else "")
            add("Cabinet_PlinthBack", "plinth_back", (width, "PanelThickness", "PlinthHeight"), (x, rear, "0 mm"), "Y",
                self.material, tr("Back plinth"), "plinth", (("X", 1),), cb, "X")
        for k, centre in enumerate(self.plinth_support_centres, 1):
            add(f"Cabinet_PlinthSupport_{k}", f"plinth_support_{k}",
                ("PanelThickness", f"{rear} - PlinthSetback - PanelThickness", "PlinthHeight"),
                (f"{_mm(centre)} - PanelThickness/2", "PlinthSetback + PanelThickness", "0 mm"), "X", self.material,
                tr("Plinth support {number}", number=k), "plinth")

    @staticmethod
    def _adder(rows: list[CabinetPart], values: dict[str, float]):
        def add(name, role, size, position, axis, material, display, group,
                bands=(), band_thickness=0.0, grain="", bay=-1, z_end="max", bought=""):
            rows.append(CabinetPart(
                name, role, tuple(evaluate(e, values) for e in size),
                tuple(evaluate(e, values) for e in position), tuple(size), tuple(position),
                axis, material, display, group, tuple(bands), band_thickness, grain, bay, band_z_end=z_end,
                bought=bought,
            ))
        return add

    def _generate_parts(self) -> tuple[CabinetPart, ...]:
        values = self.expression_values()
        rows: list[CabinetPart] = []
        add = self._adder(rows, values)

        if self.is_gap:
            self._add_gap(add)
            return tuple(rows)
        if self.corner_type == "l_shape":
            self._add_l_corner(add)
            if self.corner_side == "left":
                return tuple(self._mirrored(rows, values))
            return tuple(rows)
        open_back = self.back_type == "none"
        carcass_depth = "Depth - BackThickness" if self.back_type == "surface" else "Depth"
        if self.has_headboard:          # a bed's sides and bottom end on the headboard
            carcass_depth = "Depth - PanelThickness"
        # Inset fronts sit inside the carcass: everything behind them starts FrontThickness further back.
        inner_y = self._recess() or "0 mm"
        inner_depth = _minus(self._interior_depth(), self._recess())
        cb = CARCASS_BAND_THICKNESS
        # An open cabinet shows the back edges too.
        edges = 2 if open_back else 1
        # On legs/levellers the sides stand on the feet with the bottom; with a plinth they reach the floor.
        side_z, side_height = ("PlinthHeight", "Height - PlinthHeight") if self.on_feet else ("0 mm", "Height")
        over_sides, under_sides = self.top_over_sides, self.bottom_under_sides
        top_over, bottom_under = any(over_sides), any(under_sides)
        for index, (role, name, display, x) in enumerate((("left", "Cabinet_Left", tr("Left side"), "0 mm"),
                                                          ("right", "Cabinet_Right", tr("Right side"),
                                                           "Width - PanelThickness"))):
            z, height = side_z, side_height
            if over_sides[index]:       # the side stops under the top, which lies over its top edge
                height = f"{height} - PanelThickness"
            if under_sides[index]:      # November 2026: the side stands on the bottom, which lies under it
                z, height = f"{z} + PanelThickness", f"{height} - PanelThickness"
            # The front edge (and the back one of an open cabinet); the top and bottom edges where they show.
            ends, z_end = self.side_end_bands("Y", role)
            add(name, role, ("PanelThickness", carcass_depth, height), (x, "0 mm", z), "X", self.material, display,
                "carcass", (("Z", edges),) + ends, cb, "Z", z_end=z_end)
        if bottom_under:                # under the sides: its front and the ends under them show (banded)
            front, left, right = self.bottom_overhangs
            width, x = self._across(under_sides, left, right)
            depth, y = (f"{carcass_depth} + {_mm(front)}", f"0 mm - {_mm(front)}") if front else (carcass_depth, "0 mm")
            add("Cabinet_Bottom", "bottom", (width, depth, "PanelThickness"), (x, y, "PlinthHeight"), "Z",
                self.material, tr("Bottom"), "carcass", (("X", edges), ("Y", sum(under_sides))), cb, "X")
        elif self.has_bottom:
            add("Cabinet_Bottom", "bottom", ("Width - 2*PanelThickness", carcass_depth, "PanelThickness"),
                ("PanelThickness", "0 mm", "PlinthHeight"), "Z", self.material, tr("Bottom"), "carcass",
                (("X", edges),), cb, "X")
        gola = self._gola_setback()     # October 2026: the top stands back behind the Gola L profile
        top_depth, top_y = (_minus(carcass_depth, gola), gola) if gola else (carcass_depth, "0 mm")
        if top_over:                    # over the sides: its front and the ends over them show (banded)
            front, left, right = self.top_overhangs
            width, x = self._across(over_sides, left, right)
            if front:
                top_depth, top_y = f"{top_depth} + {_mm(front)}", f"{top_y} - {_mm(front)}"
            if self.top_back_overhang:
                top_depth = f"{top_depth} + TopBackOverhang"
            add("Cabinet_Top", "top", (width, top_depth, "PanelThickness"), (x, top_y, "Height - PanelThickness"), "Z",
                self.material, tr("Top"), "carcass", (("X", edges), ("Y", sum(over_sides))), cb, "X")
        elif not self.top_rails and self.has_top:
            add("Cabinet_Top", "top", ("Width - 2*PanelThickness", top_depth, "PanelThickness"),
                ("PanelThickness", top_y, "Height - PanelThickness"), "Z", self.material, tr("Top"), "carcass",
                (("X", edges),), cb, "X")
        if self.back_type == "surface" and self.has_niche:
            # The back stays open behind the appliance (air duct): one back below, one above the niches.
            if self.niche_floor_board:
                add("Cabinet_Back", "back", ("Width", "BackThickness", "NicheBottom - PlinthHeight"),
                    ("0 mm", "Depth - BackThickness", "PlinthHeight"), "Y", self.back_material, tr("Back"), "back")
            if self.niche_top_board:
                add("Cabinet_BackUpper", "back_upper", ("Width", "BackThickness", f"Height - {self._niche_top()}"),
                    ("0 mm", "Depth - BackThickness", self._niche_top()), "Y", self.back_material,
                    tr("Back above the appliance"), "back")
        elif self.back_type == "surface":
            add("Cabinet_Back", "back", ("Width", "BackThickness", "Height - PlinthHeight"),
                ("0 mm", "Depth - BackThickness", "PlinthHeight"), "Y", self.back_material, tr("Back"), "back")
        elif self.back_type in ("groove", "rabbet"):
            # In the grooves (or the rabbets, flush with the rear) of the sides, bottom and top, BACK_GROOVE_PLAY short
            # of each groove bottom.
            insert = _mm(self.back_seat_depth - BACK_GROOVE_PLAY)
            behind = f"{_mm(self.back_groove_setback)} - " if self.back_type == "groove" else ""
            add("Cabinet_Back", "back",
                (f"Width - 2*PanelThickness + 2*{insert}", "BackThickness",
                 f"Height - PlinthHeight - 2*PanelThickness + 2*{insert}"),
                (f"PanelThickness - {insert}", f"Depth - {behind}BackThickness",
                 f"PlinthHeight + PanelThickness - {insert}"), "Y", self.back_material, tr("Back"), "back")
        if self.plinth_board:
            self._add_plinths(add, carcass_depth)
        bays = range(self.bay_count)
        many = self.partition_count > 0
        # Under the top (or at the top edge of a bed's sides): the back rail, and a table's or a bed's front rail.
        under = "Height - PanelThickness" if self.has_top else "Height"
        if self.has_back_rail and not self.top_rails:   # under a sink or hob it is placed with the top rails
            for bay in bays:
                suffix = f"_{bay + 1}" if bay else ""
                add(f"Cabinet_BackRail{suffix}", f"back_rail{suffix}",
                    (self._bay_width(bay), "PanelThickness", "BackRailHeight"),
                    (self._bay_left(bay), "Depth - PanelThickness", f"{under} - BackRailHeight"),
                    "Y", self.material, tr("Back rail {number}", number=bay + 1) if many else tr("Back rail"),
                    "carcass", (("X", 1),), cb, "X", bay)
        if self.front_rail_height:
            add("Cabinet_FrontRail", "front_rail", ("Width - 2*PanelThickness", "PanelThickness", "FrontRailHeight"),
                ("PanelThickness", "0 mm", f"{under} - FrontRailHeight"), "Y", self.material,
                tr("Footboard") if self.is_bed else tr("Front rail"), "carcass", (("X", 1),), cb, "X")
        if self.has_headboard:          # from the floor to above the bed, across the whole width
            add("Cabinet_Headboard", "headboard", ("Width", "PanelThickness", "Height + HeadboardHeight"),
                ("0 mm", "Depth - PanelThickness", "0 mm"), "Y", self.material, tr("Headboard"), "carcass",
                (("X", 1), ("Z", 2)), cb, "Z")
        partition_depth = "Depth" if open_back else self._interior_depth()
        for k in range(1, self.partition_count + 1):
            inset = self.partition_inset(f"partition_{k}")      # an exception: back from the sides' front edges
            add(f"Cabinet_Partition_{k}", f"partition_{k}",
                ("PanelThickness", _minus(partition_depth, _mm(inset)) if inset else partition_depth,
                 "Height - PlinthHeight - 2*PanelThickness"),
                (self._partition_x(k), _mm(inset) if inset else "0 mm", "PlinthHeight + PanelThickness"), "X",
                self.material, tr("Partition {number}", number=k), "carcass", (("Z", edges),), cb, "Z")
        if self.drawer_count and not self.auto_drawers:
            # The fixed middle panel shows between the fronts: inset fronts stop at its faces, so it comes forward to
            # the carcass front like the top and the bottom (never recessed behind the fronts).
            for bay in self.drawer_bay_indices():
                role = self.divider_role(bay)
                add("Cabinet_Divider" + (f"_{bay + 1}" if bay else ""), role,
                    (self._bay_width(bay), self._interior_depth(), "PanelThickness"),
                    (self._bay_left(bay), "0 mm", self._divider_z()), "Z", self.material,
                    tr("Fixed middle panel {number}", number=bay + 1) if many else tr("Fixed middle panel"),
                    "carcass", (("X", 1),), cb, "X", bay)
        if self.has_niche:
            self._add_niche(add)
        if self.has_upper_zone:
            for bay in (b for b in bays if self.bay_upper_zone(b)):
                for i, z in enumerate(self._shelf_z_expressions(bay), 1):
                    name, role, display = self.shelf_identity(bay, i)
                    inset = self.shelf_inset_of(role, bay)[0]          # its front edge back from the carcass front
                    if self.shelf_fixed(role):          # jointed like the carcass: the full clear width, to the back
                        add(name, role, (self._bay_width(bay), _minus(inner_depth, inset), "PanelThickness"),
                            (self._bay_left(bay), _plus(inner_y, inset), z), "Z", self.material, display, "shelf",
                            (("X", edges),), cb, "X", bay)
                        continue
                    # On pins: SHELF_PLAY short of each upright, in from the front by its inset and short of the back.
                    play = _mm(SHELF_PLAY)
                    add(name, role, (f"{self._bay_width(bay)} - 2*{play}",
                                     _minus(inner_depth, inset, _mm(SHELF_BACK_PLAY)), "PanelThickness"),
                        (f"{self._bay_left(bay)} + {play}", _plus(inner_y, inset), z),
                        "Z", self.material, display, "shelf", (("X", edges),), cb, "X", bay)
            if self.sliding:            # across the whole front, between the sides
                for k in range(self.door_count):
                    x, y, z, width, height = self._sliding_expressions(k)
                    self._add_door_at(add, (f"Door_{k + 1}", f"door_{k + 1}", k + 1), x, y, z, width, height, 0,
                                      tr("Door {number}", number=k + 1) if self.partition_count else "")
            else:
                for bay in self.door_bays():
                    for k in range(self.door_count):
                        self._add_door(add, k, bay)
        if self.corner_type == "blind":
            self._add_blind(add)
        self._add_drawers(add, inner_y)
        self._add_fillers(add)
        self._add_end_panels(add)
        if self.top_rails:
            self._add_top_rails(add, rows, values)
        return tuple(rows)

    def _add_top_rails(self, add, rows: list[CabinetPart], values: dict[str, float]) -> None:
        """Under a sink or hob: a front and a back rail jointed between the sides instead of the top.

        Each rail takes the first way that keeps clear of the cut-out and of every other part: flat in the plane
        of the top (TOP_RAIL deep, or narrower down to MIN_TOP_RAIL), on edge at the carcass edge, or flat below
        the sink or hob. An open back's back rail rises to the worktop (or stays below the appliance). A rail
        that finds no room is left out and the drilling plan says so.
        """
        t = float(self.panel_thickness)
        clear, rail = _mm(TOP_RAIL_CLEARANCE), _mm(TOP_RAIL)
        body = _mm(CUTOUT_BODY[self.cutout])
        width = "Width - 2*PanelThickness"
        front_edge = "(Depth - FrontThickness - WorktopOverhang - CutoutDepth)/2"
        back_edge = "(Depth - FrontThickness - WorktopOverhang + CutoutDepth)/2"
        carcass = "Depth - BackThickness" if self.back_type == "surface" else "Depth"
        recess = _plus(self._recess(), self._gola_setback()) or "0 mm"
        ahead = self._gola_setback() or "0 mm"          # the front rail behind a Gola L profile
        top_z, upright_z = "Height - PanelThickness", f"Height - {rail}"
        low_flat = f"Height + WorktopThickness - {body} - {clear} - PanelThickness"
        low_upright = f"Height + WorktopThickness - {body} - {clear} - {rail}"
        front_room = evaluate(front_edge, values)
        back_room = evaluate(carcass, values) - evaluate(back_edge, values)
        flat, upright = (width, rail, "PanelThickness"), (width, "PanelThickness", rail)
        # The parts so far and the appliance niches (their appliance fills them) are in the way.
        boxes = [(p.position, tuple(p.position[i] + p.size[i] for i in range(3))) for p in rows]
        boxes += [((t, 0.0, low), (float(self.width) - t, float(self.interior_depth), high))
                  for low, high in self.niche_levels()]
        front = [(front_room - TOP_RAIL_CLEARANCE >= TOP_RAIL, flat, ahead, top_z),
                 (front_room - TOP_RAIL_CLEARANCE >= MIN_TOP_RAIL,
                  (width, _minus(f"{front_edge} - {clear}", self._gola_setback()), "PanelThickness"), ahead, top_z),
                 (front_room >= self.front_recess + t, upright, recess, upright_z),
                 (True, flat, recess, low_flat)]
        if self.back_type == "none":
            role, name, display = "back_rail", "Cabinet_BackRail", tr("Back rail")
            back = [(back_room >= t, upright, "Depth - PanelThickness", upright_z),
                    (True, upright, "Depth - PanelThickness", low_upright)]
        else:
            role, name, display = "top_rail_back", "Cabinet_TopRailBack", tr("Back top rail")
            back = [(back_room - TOP_RAIL_CLEARANCE >= TOP_RAIL, flat, f"{carcass} - {rail}", top_z),
                    (back_room - TOP_RAIL_CLEARANCE >= MIN_TOP_RAIL,
                     (width, f"{carcass} - {back_edge} - {clear}", "PanelThickness"), f"{back_edge} + {clear}", top_z),
                    (back_room >= t, upright, f"{carcass} - PanelThickness", upright_z),
                    (True, flat, f"{carcass} - {rail}", low_flat)]
        for role_, name_, display_, options in (("top_rail_front", "Cabinet_TopRailFront", tr("Front top rail"),
                                                 front), (role, name, display, back)):
            for allowed, size, y, z in options:
                if not allowed:
                    continue
                position = ("PanelThickness", y, z)
                low = [evaluate(e, values) for e in position]
                high = [low[i] + evaluate(size[i], values) for i in range(3)]
                if min(h - lo for lo, h in zip(low, high)) <= 1e-6 or any(
                        all(min(high[i], b_high[i]) - max(low[i], b_low[i]) > 1e-6 for i in range(3))
                        for b_low, b_high in boxes):
                    continue
                axis = "Z" if size[2] == "PanelThickness" else "Y"
                add(name_, role_, size, position, axis, self.material, display_, "carcass", (("X", 1),),
                    CARCASS_BAND_THICKNESS, "X")
                break

    def _interior_depth(self) -> str:
        return {"surface": "Depth - BackThickness",
                "groove": f"Depth - {_mm(self.back_groove_setback)} - BackThickness",
                "rabbet": "Depth - BackThickness",
                "none": "Depth - PanelThickness"}[self.back_type]

    def _add_door(self, add, k: int, bay: int = 0) -> None:
        x, y, z, width, height = self._door_expressions(k, bay)
        self._add_door_at(add, self.door_identity(bay, k), x, y, z, width, height, bay)

    def _door_style_of(self, role: str) -> str | None:
        """slab | framed | glass for the door with this role, None when an exception leaves it out."""
        if not self.overrides:
            return self.door_style
        choices = self._exceptions()[0]
        if role not in choices:
            return self.door_style
        leaf = choices[role]
        if leaf is None:
            return None
        return "glass" if leaf.glass else "framed" if leaf.framed else "slab"

    def _add_door_at(self, add, identity: tuple[str, str, int], x: str, y: str, z: str, width: str, height: str,
                     bay: int, label: str = "") -> None:
        name, role, i = identity
        style = self._door_style_of(role)
        if style is None:
            return
        if style == "slab":
            add(name, role, (width, "FrontThickness", height), (x, y, z),
                "Y", self.front_material, label or self._in_bay(tr("Door {number}", number=i), bay), "front",
                (("X", 2), ("Z", 2)), FRONT_BAND_THICKNESS, "Z", bay)
            return
        # Framed (shaker) door: full-height stiles and rails between them on dowels (butt), or all four full length
        # and mitred at 45° in the corners (the offcuts are cut from the 3D boards, see mitre_offcuts); a thinner
        # centre panel floating in the grooves. Frames are painted or solid wood: no edge band.
        own = self._exceptions()[0].get(role) if self.overrides else None
        frame = _mm(own.frame) if own is not None and own.frame else "FrameWidth"
        mitred = (own.joint if own is not None and own.joint else self.frame_joint) == "mitre"
        insert = _mm(FRAME_GROOVE - FRAME_PANEL_CLEARANCE)
        panel_y = f"{y} + (FrontThickness - FramePanelThickness)/2"
        names = {key: self._in_bay(tr(text, number=i), bay) for key, text in FRAME_PART_NAMES.items()}
        if label:                       # a door of the map: "Door (gap 2) left stile"
            names = {key: tr("{door} · {part}", door=label, part=tr(FRAME_PART_WORDS[key])) for key in names}
        if mitred:
            names.update({key: tr("{part} (45° mitred ends)", part=text) for key, text in names.items()
                          if key != "panel"})
        for suffix, label, px in (("stile_l", "StileL", x), ("stile_r", "StileR", f"{x} + {width} - {frame}")):
            add(f"{name}_{label}", f"{role}_{suffix}", (frame, "FrontThickness", height), (px, y, z),
                "Y", self.front_material, names[suffix], "front", (), 0.0, "Z", bay)
        rail_length, rail_x = (width, x) if mitred else (f"{width} - 2*{frame}", f"{x} + {frame}")
        for suffix, label, pz in (("rail_b", "RailB", z), ("rail_t", "RailT", f"{z} + {height} - {frame}")):
            add(f"{name}_{label}", f"{role}_{suffix}", (rail_length, "FrontThickness", frame),
                (rail_x, y, pz), "Y", self.front_material, names[suffix], "front", (), 0.0, "X", bay)
        if style == "glass":            # the pane sits in the grooves instead of the centre panel (a fitting, not a board)
            return
        add(f"{name}_Panel", f"{role}_panel",
            (f"{width} - 2*{frame} + 2*{insert}", "FramePanelThickness", f"{height} - 2*{frame} + 2*{insert}"),
            (f"{x} + {frame} - {insert}", panel_y, f"{z} + {frame} - {insert}"),
            "Y", self.front_material, names["panel"], "front", (), 0.0, "Z", bay)

    def _add_drawers(self, add, inner_y: str) -> None:
        n = self.drawer_count
        values = self.expression_values() if self.overrides else {}
        pitch = self._pitch()
        clearance = _mm(self.slide_clearance)
        runner = self.runner_system
        # Stage F: the box length the runner asks for (the nominal length plus or minus its catalogue's value).
        box_length = "DrawerSlideLength"
        if runner is not None and runner.box_length:
            box_length = (f"(DrawerSlideLength + {_mm(runner.box_length)})" if runner.box_length > 0
                          else f"(DrawerSlideLength - {_mm(-runner.box_length)})")
        cb = CARCASS_BAND_THICKNESS
        for bay in self.drawer_bay_indices():
            left, left_reveal, right, right_reveal = self._bay_front(bay)
            face_width = _minus(right, *self._span_terms(left, left_reveal, right_reveal), "FrontGap")
            face_x = _plus(f"{left} + FrontGap/2" if left else "FrontGap/2", left_reveal)
            box_y = inner_y
            box_x = f"({self._bay_left(bay)} + {clearance})"
            box_width = f"({self._bay_width(bay)} - {_mm(2 * self.slide_clearance)})"
            right_box_x = f"{self._bay_right(bay)} - {clearance} - DrawerBoxThickness"
            for k in range(n):
                name, role, i = self.drawer_identity(bay, k)
                if k > 0:
                    low = self._drawer_boundary(k)
                elif self.drawers_on_top:
                    low = f"({self._drawer_zone_low()} + PanelThickness/2)"
                else:
                    low = "(PlinthHeight + PanelThickness)"
                if k < n - 1:
                    high = self._drawer_boundary(k + 1)
                elif self.has_niche:
                    high = "(NicheBottom - PanelThickness)"
                elif self.auto_drawers or self.drawers_on_top:
                    high = "(Height - PanelThickness)"
                else:
                    high = f"({self._drawer_boundary(n)} - PanelThickness/2)"
                if self.handle_type == "gola":     # the box stays clear of the profiles above and below it
                    from .front_designs import gola_box_room
                    under, over = gola_box_room(self, k, n, high == "(Height - PanelThickness)")
                    low = f"({low} + {_mm(under)})" if under else low
                    high = f"({high} - {_mm(over)})" if over else high
                length = box_length         # November 2026: a drawer of its own depth has its own box length
                own = self.overrides_by_role().get(f"{role}_face", {}).get("depth") if self.overrides else None
                if own and float(own) in self.drawer_depths():
                    length = _mm(float(own) + (runner.box_length if runner is not None else 0.0))
                if self.metal_box:
                    wall_z = wall_height = bottom_size = bottom_at = None
                else:
                    wall_z, wall_height, bottom_size, bottom_at = self._box_bottom(
                        self.drawer_bottom_of(role), low, high, box_x, box_y, box_width, length)
                    wall_height = self._own_wall(f"{role}_face", wall_height, values)
                reveal_low, reveal_high = self._drawer_reveals(k)
                face_z = _plus(f"{self._drawer_boundary(k)} + FrontGap/2", reveal_low)
                face_height = _minus(f"{self._drawer_pitch(k)} - FrontGap", reveal_low, reveal_high,
                                     self._profile_cut())
                add(f"{name}_Face", f"{role}_face", (face_width, "FrontThickness", face_height),
                    (face_x, self._front_y(), face_z),
                    "Y", self.front_material, self._in_bay(tr("Drawer {number} front", number=i), bay), "front",
                    (("X", 2), ("Z", 2)), FRONT_BAND_THICKNESS, "X", bay)
                if self.metal_box:
                    self._add_metal_box(add, name, role, bay, low, high, box_y, length, {
                        "face": self._in_bay(tr("Drawer {number} front", number=i), bay),
                        "side_l": self._in_bay(tr("Drawer {number} left side", number=i), bay),
                        "side_r": self._in_bay(tr("Drawer {number} right side", number=i), bay),
                        "back": self._in_bay(tr("Drawer {number} back", number=i), bay),
                        "bottom": self._in_bay(tr("Drawer {number} bottom", number=i), bay)})
                    continue
                add(f"{name}_SideL", f"{role}_side_l",
                    ("DrawerBoxThickness", length, wall_height), (box_x, box_y, wall_z), "X",
                    self.material, self._in_bay(tr("Drawer {number} left side", number=i), bay), "drawer", (("Y", 1),), cb, "Y", bay)
                add(f"{name}_SideR", f"{role}_side_r",
                    ("DrawerBoxThickness", length, wall_height), (right_box_x, box_y, wall_z),
                    "X", self.material, self._in_bay(tr("Drawer {number} right side", number=i), bay), "drawer", (("Y", 1),), cb, "Y",
                    bay)
                inner = f"{box_width} - 2*DrawerBoxThickness"
                add(f"{name}_Front", f"{role}_front", (inner, "DrawerBoxThickness", wall_height),
                    (f"{box_x} + DrawerBoxThickness", box_y, wall_z), "Y", self.material,
                    self._in_bay(tr("Drawer {number} inner front", number=i), bay), "drawer", (("X", 1),), cb, "X", bay)
                add(f"{name}_Back", f"{role}_back", (inner, "DrawerBoxThickness", wall_height),
                    (f"{box_x} + DrawerBoxThickness",
                     _plus(self._recess(), f"{length} - DrawerBoxThickness"), wall_z),
                    "Y", self.material, self._in_bay(tr("Drawer {number} back", number=i), bay), "drawer", (("X", 1),), cb, "X", bay)
                add(f"{name}_Bottom", f"{role}_bottom", bottom_size, bottom_at, "Z", self.back_material,
                    self._in_bay(tr("Drawer {number} bottom", number=i), bay), "drawer", bay=bay)

    def gap_bounds(self, bay: int, rows=None) -> list[tuple[str, str]]:
        """(bottom, top) expressions of the gaps of a bay's shelf zone, from the bottom: between the board below the
        zone, the shelves as built (moved or left out by an exception) and the board above it."""
        # A shelf left out between two drawers still parts their gaps.
        rows = self.parts() + _cached_parts(self, language())[2] if rows is None else rows
        low, high = self._shelf_bounds(bay)
        shelves = sorted((p for p in rows if p.group == "shelf" and p.bay == bay and SHELF_ROLE.fullmatch(p.role)),
                         key=lambda p: p.position[2])
        bottoms = [low] + [f"({p.position_expressions[2]} + PanelThickness)" for p in shelves]
        tops = [f"({p.position_expressions[2]})" for p in shelves] + [high]
        return list(zip(bottoms, tops))

    def gaps(self) -> list[tuple[int, int, float, float, float, float]]:
        """(bay, gap, x0, x1, z0, z1) of every gap between the shelves as built, bay by bay from the left, each from
        the bottom (the gap map of the panel; a drawer can go into any of them)."""
        if self.is_gap or self.is_corner:
            return []
        values = self.expression_values()
        result = []
        for bay in range(self.bay_count):
            if not self.bay_upper_zone(bay):
                continue
            x0, x1 = evaluate(self._bay_left(bay), values), evaluate(self._bay_right(bay), values)
            for gap, (low, high) in enumerate(self.gap_bounds(bay), 1):
                result.append((bay, gap, x0, x1, evaluate(low, values), evaluate(high, values)))
        return result

    def gap_at(self, x: float, z: float) -> tuple[int, int] | None:
        """(bay, gap) of the gap between the shelves at a point of the front (cabinet mm); None outside every gap."""
        return next(((bay, gap) for bay, gap, x0, x1, z0, z1 in self.gaps()
                     if x0 - 1e-6 <= x <= x1 + 1e-6 and z0 - 1e-6 <= z <= z1 + 1e-6), None)

    # --- November 2026: the gaps split further (interior_tree) ---------------------------------------------
    def split_gaps(self) -> set[str]:
        """The grid gaps a split may start from, by the rules ("B1G1" …): the gaps of every bay's shelf zone."""
        if self.is_gap or self.is_corner:
            return set()
        return {interior_tree.space_name(bay, gap) for bay in range(self.bay_count) if self.bay_upper_zone(bay)
                for gap in range(1, self.bay_shelf_count(bay) + 2)}

    def space_boards(self, space: str) -> tuple[str, str]:
        """(the board under a space, the board over it) by the rules: a shelf of its bay or an intermediate shelf (its
        role); "" for the shelf zone's own board (the bottom, the top, a fixed middle panel …)."""
        table = interior_tree.splits(self.splits)
        bay, gap, path = interior_tree.space_parts(space)
        low = self.shelf_identity(bay, gap - 1)[1] if gap > 1 else ""
        high = self.shelf_identity(bay, gap)[1] if gap <= self.bay_shelf_count(bay) else ""
        current = interior_tree.space_name(bay, gap)
        for n in path:
            split = table[current]
            if split.axis == "z":
                low = split.role(n - 1) if n > 1 else low
                high = split.role(n) if n < split.count else high
            current = f"{current}.{n}"
        return low, high

    def space_room(self, space: str) -> tuple[float, float]:
        """(clear width, clear height) of a space by the rules, mm."""
        table = interior_tree.splits(self.splits)
        bay, gap, path = interior_tree.space_parts(space)
        width, height = self.bay_clear_widths()[bay], self.bay_gap_sizes(bay)[gap - 1]
        current = interior_tree.space_name(bay, gap)
        for n in path:
            split = table[current]
            if split.axis == "x":
                width = interior_tree.child_sizes(split, width, self.panel_thickness)[n - 1]
            else:
                height = interior_tree.child_sizes(split, height, self.panel_thickness)[n - 1]
            current = f"{current}.{n}"
        return width, height

    def shelf_name(self, role: str) -> str:
        """A shelf's name for a message: "Shelf 2 (Bay 1)" or "Intermediate shelf 1 (bay 1, gap 2)"."""
        board = interior_tree.board_of(role)
        if board is not None:
            return self._split_board_name(board[0], board[1], board[2])
        match = re.fullmatch(r"shelf_(?:b(\d)_)?(\d+)", role)
        if match:
            return self.shelf_identity(int(match.group(1) or 1) - 1, int(match.group(2)))[2]
        return role

    def space_label(self, space: str) -> str:
        """"bay 1, gap 2 · 1" for a message; without the bay when the cabinet has no partitions."""
        if self.partition_count:
            return interior_tree.label(space)
        _, gap, path = interior_tree.space_parts(space)
        return tr("gap {gap}", gap=gap) + (" · " + ".".join(str(n) for n in path) if path else "")

    def _split_board_name(self, axis: str, space: str, number: int) -> str:
        kind = tr("Intermediate upright {number}", number=number) if axis == "x" else \
            tr("Intermediate shelf {number}", number=number)
        return f"{kind} ({self.space_label(space)})"

    def _check_splits(self) -> None:
        """The gaps split further: a straight cabinet with a shelf zone, every split's space there, the spaces not
        too small, and an upright only on and under fixed boards; a shelf kept fixed never gets another support."""
        table = self.overrides_by_role()
        for role in self.fixed_shelves:
            own = table.get(role, {}).get("support")
            if own and own != "fixed":
                raise ValueError(tr("{shelf} was made fixed for an upright standing on or under it; it stays fixed.",
                                    shelf=self.shelf_name(role)))
        if not self.splits:
            return
        if self.is_gap or self.is_corner or self.is_table or self.is_bed:
            raise ValueError(tr("Gaps between the shelves are split further in a straight cabinet with a shelf zone."))
        interior_tree.check(self.splits, self.split_gaps())
        split_gaps = {interior_tree.space_parts(line.split()[0])[:2] for line in self.splits}
        fitted = set()
        for entry in self.gap_fittings:
            code = str(entry).split(":")[0].strip()
            if code.isdigit():
                fitted.add((int(code) // GAP_CODE - 1, int(code) % GAP_CODE))
        for bay, gap in sorted(split_gaps & (set(self.gap_drawer_slots()) | fitted)):
            raise ValueError(tr("Gap {gap} of bay {bay} is split; a drawer or a fitting goes into a gap that is not "
                                "split (for now).", bay=bay + 1, gap=gap))
        for split in interior_tree.splits(self.splits).values():
            width, height = self.space_room(split.space)
            room, least = (width, MIN_BAY_WIDTH) if split.axis == "x" else (height, SHELF_CLEARANCE)
            smallest = min(interior_tree.child_sizes(split, room, self.panel_thickness))
            if smallest < least - 1e-6:
                raise ValueError(tr("{space}: the split does not fit ({layout}); the smallest space would be {size} mm, "
                                    "at least {least} mm.", space=self.space_label(split.space),
                                    layout=split.layout, size=f"{smallest:.0f}", least=f"{least:g}"))
            if split.axis != "x":
                continue
            for role in self.space_boards(split.space):
                if role and not self.shelf_fixed(role):
                    raise ValueError(tr("An upright in {space} stands on or under {shelf}: that shelf must be fixed "
                                        "(it then stays fixed).", space=self.space_label(split.space),
                                        shelf=self.shelf_name(role)))

    # --- November 2026, stage 4: doors over the spaces of the splits and drawers in them -------------------------
    def space_sides(self, space: str) -> tuple[str, str]:
        """(the board left of a space, the board right of it) by the rules: a side, a partition or an intermediate
        upright (its role)."""
        table = interior_tree.splits(self.splits)
        bay, gap, path = interior_tree.space_parts(space)
        left, right = self.bay_uprights(bay)
        current = interior_tree.space_name(bay, gap)
        for n in path:
            split = table[current]
            if split.axis == "x":
                left = split.role(n - 1) if n > 1 else left
                right = split.role(n) if n < split.count else right
            current = f"{current}.{n}"
        return left, right

    def split_inset(self, base: str) -> float:
        """How far the boards of a split grid gap stand behind the front (mm): as far as the shelves under and over
        it (the most of them)."""
        bay = interior_tree.space_parts(base)[0]
        roles = [r for r in self.space_boards(base) if r]
        return max([self.shelf_inset_of(r, bay)[1] for r in roles if SHELF_ROLE.fullmatch(r)] or
                   [self.shelf_inset_of(self.shelf_identity(bay, 1)[1], bay)[1]])

    def _space_known(self, space: str) -> bool:
        """A space a split makes (not a grid gap): its parent is split and has that many spaces."""
        table = interior_tree.splits(self.splits)
        above = interior_tree.parent(space)
        return above is not None and above in table and interior_tree.space_parts(space)[2][-1] <= table[above].count

    def _check_space_fronts(self) -> None:
        """The doors over spaces and the drawers in them: spaces the splits make, a door's spaces of one split side
        by side, no space under two doors, no door where the bay's doors or a door of the map already close it; a
        drawer in a space that is not split, with room for its box and slides."""
        if not self.space_doors and not self.space_drawers:
            return
        table = interior_tree.splits(self.splits)
        ruled = set(self.door_bays())
        mapped = self.gap_door_slots() if self.gap_doors else set()
        taken: set[str] = set()
        for text in self.space_doors:
            front = interior_tree.parse_front(text)
            spaces = front.spaces()
            for space in spaces:
                if not self._space_known(space):
                    raise ValueError(tr("{space}: there is no such space; split its gap first.",
                                        space=self.space_label(space)))
            bay, gap, _ = interior_tree.space_parts(front.space)
            if bay in ruled:
                raise ValueError(tr("Bay {bay} has its doors by the number of doors; set the number of doors to 0 to "
                                    "put doors on its spaces.", bay=bay + 1))
            if (bay, gap) in mapped:
                raise ValueError(tr("{space}: a door of the door map closes the whole gap already.",
                                    space=self.space_label(front.space)))
            leaves = set(interior_tree.leaves(spaces, self.splits))
            twice = leaves & taken
            if twice:
                raise ValueError(tr("Two doors cover {space}.", space=self.space_label(min(twice))))
            taken |= leaves
            if front.pair:
                width = self._space_leaf(text, self._space_fit(), pair=1).size[0]
                if width < MIN_PAIR_LEAF:
                    raise ValueError(tr("The door over {gaps} is too narrow for two doors: each would be {width} mm "
                                        "(at least {least} mm).", gaps=self.space_label(front.space),
                                        width=f"{width:.0f}", least=f"{MIN_PAIR_LEAF:g}"))
            if self._space_fit() == "inset":
                problem = self._space_inset_problem(text)
                if problem:
                    raise ValueError(problem)
        for space in self.space_drawers:
            if not self._space_known(space):
                raise ValueError(tr("{space}: there is no such space; split its gap first.",
                                    space=self.space_label(space)))
            if space in table:
                raise ValueError(tr("{space} is split; a drawer goes into a space that is not split.",
                                    space=self.space_label(space)))
            inset = self.split_inset(interior_tree.base(space))
            if inset > 1e-6 and any(interior_tree.is_board(side) for side in self.space_sides(space)):
                raise ValueError(tr("{space}: the intermediate upright beside the drawer stands {inset} mm back (as "
                                    "the shelves under and over it do); the drawer's slides need it at the front.",
                                    space=self.space_label(space), inset=f"{inset:g}"))
            width = self.space_room(space)[0]
            if width - 2 * self.slide_clearance <= 2 * self.drawer_box_thickness + 50:
                raise ValueError(tr("{space} is too narrow for a drawer box.", space=self.space_label(space)))
            if not self.space_drawer_slide(space):
                raise ValueError(tr("The drawer in {space} needs an inside depth of at least {depth} mm behind its "
                                    "front.", space=self.space_label(space), depth=f"{self._least_slide_depth():g}"))
            if self.gap_drawer_depth and self.gap_drawer_depth not in self.space_drawer_depths(space):
                raise ValueError(tr("The drawers between the shelves can be {depths} mm deep here.",
                                    depths=", ".join(f"{d:g}" for d in self.space_drawer_depths(space))))
            if self.metal_box and self.space_door_over(space):
                raise ValueError(tr("{system} drawers do not go behind doors yet ({space}): take the door off or "
                                    "choose another runner.", system=self.runner_system.title,
                                    space=self.space_label(space)))

    def _space_fit(self) -> str:
        return "inset" if self.door_overlay == "inset" else "overlay"

    def _space_front_box(self, spaces: list[str], fit: str, boxes: dict | None = None, rows=None
                         ) -> tuple[float, float, float, float, float]:
        """(x, y, z, width, height) in mm of a front over ``spaces`` (side by side, of one split): inside the opening,
        or over the boards around it like a full overlay front (the sides, the bottom and the top fully; half of a
        partition, a shelf or an intermediate board it shares). ``boxes`` and ``rows``: the spaces and the boards
        while the cabinet is being built (a drawer's front)."""
        base = self._doorless() if boxes is None else self
        boxes = base.space_boxes() if boxes is None else boxes
        values = base.expression_values()
        x0, x1 = min(boxes[s][0] for s in spaces), max(boxes[s][1] for s in spaces)
        z0, z1 = min(boxes[s][2] for s in spaces), max(boxes[s][3] for s in spaces)
        g, t = self.front_gap, self.panel_thickness
        if fit == "inset":
            y = evaluate(_plus(self._recess(), "0 mm") or "0 mm", values)
            return x0 + g / 2, y, z0 + g / 2, x1 - x0 - g, z1 - z0 - g
        bay, gap, _ = interior_tree.space_parts(spaces[0])
        left = g / 2 if bay == 0 and abs(x0 - evaluate(self._bay_left(0), values)) < 0.5 else x0 - t / 2 + g / 2
        right = evaluate("Width", values) - g / 2 if bay == self.partition_count and \
            abs(x1 - evaluate(self._bay_right(bay), values)) < 0.5 else x1 + t / 2 - g / 2
        low, high = base.gap_bounds(bay, rows)[gap - 1]
        bottom = evaluate(self._front_floor(), values) + g / 2 if low == "(PlinthHeight + PanelThickness)" and \
            abs(z0 - evaluate(low, values)) < 0.5 else z0 - t / 2 + g / 2
        top = evaluate(self._front_ceiling(), values) - g / 2 if high == "(Height - PanelThickness)" and \
            abs(z1 - evaluate(high, values)) < 0.5 else z1 + t / 2 - g / 2
        return left, -self.front_thickness, bottom, right - left, top - bottom

    def _space_inset_problem(self, text: str) -> str:
        """Why a door over several spaces cannot sit inside the opening: a board between them stands at the front;
        "" when it can."""
        spaces = interior_tree.parse_front(text).spaces()
        if len(spaces) < 2:
            return ""
        above = interior_tree.parent(spaces[0])
        split = interior_tree.splits(self.splits)[above]
        numbers = [interior_tree.space_parts(s)[2][-1] for s in spaces]
        between = {split.role(n) for n in numbers[:-1]}
        need = self.front_recess + self.front_thickness
        for part in self._doorless().parts():
            if part.role in between and part.position[1] < need - 1e-6:
                return tr("{part} stands at the front behind the door: an inset door over it needs it set back at "
                          "least {depth} mm, or the door over the carcass edges.", part=part.display_name,
                          depth=f"{self.front_thickness:g}")
        return ""

    def _space_hinge_side(self, x: float, width: float) -> str:
        """By the rule: a door left of the cabinet's middle hinged left, right of it right, in the middle on
        ``hinge_side`` (like the doors of the map)."""
        middle = x + width / 2 - float(self.width) / 2
        if abs(middle) < 1.0:
            return self.hinge_side
        return "left" if middle < 0 else "right"

    def _space_leaf(self, text: str, fit: str, pair: int = 0) -> "DoorLeaf":
        front = interior_tree.parse_front(text)
        x, y, z, width, height = self._space_front_box(front.spaces(), fit)
        if pair:
            half = (width - self.front_gap) / 2
            x, width = (x if pair == 1 else x + half + self.front_gap), half
        hinge = {1: "left", 2: "right"}.get(pair) or self._space_hinge_side(x, width)
        label = tr("Door ({space})", space=self.space_label(front.space) + (f"–{front.last}" if front.last else ""))
        if pair:
            label += " · " + (tr("left leaf") if pair == 1 else tr("right leaf"))
        bay = interior_tree.space_parts(front.space)[0]
        plain = interior_tree.Front(front.space, front.last).text()
        return DoorLeaf(0, front.door_role(pair == 2), (x, y, z), (width, self.front_thickness, height), hinge,
                        self.door_style == "framed", bay, label=label, space=plain, fit=fit, pair=pair)

    def _space_door_leaves(self) -> list["DoorLeaf"]:
        if not self.space_doors:
            return []
        return list(_cached_space_leaves(self, language()))   # asked for hundreds of times by the drilling

    def _make_space_door_leaves(self) -> list["DoorLeaf"]:
        leaves = []
        for text in self.space_doors:
            front = interior_tree.parse_front(text)
            plain = interior_tree.Front(front.space, front.last).text()
            leaves += [self._space_leaf(plain, self._space_fit(), part) for part in ((1, 2) if front.pair else (0,))]
        return leaves

    def _add_space_doors(self, rows: list[CabinetPart], values: dict[str, float]) -> None:
        """The doors over the spaces of the splits (their places in mm, like the boards of the splits)."""
        add = self._adder(rows, values)
        choices = self._exceptions()[0] if self.overrides else {}
        for leaf in self._space_door_leaves():
            if self.overrides and leaf.role in choices:
                if choices[leaf.role] is None:          # left out by its own exception
                    continue
                leaf = choices[leaf.role]
            x, y, z = (_mm(round(v, 4)) for v in leaf.position)
            width, height = _mm(round(leaf.size[0], 4)), _mm(round(leaf.size[2], 4))
            name = "Door_" + leaf.role[5:].upper()
            self._add_door_at(add, (name, leaf.role, leaf.number), x, y, z, width, height, leaf.bay, leaf.title)

    def space_door_over(self, space: str) -> str:
        """What closes a space at the front: "rule" (the bay's doors), "overlay" or "inset" (a door of the door map
        over its gap, or a door over it or over a space around it), "" nothing. November 2026: once per cabinet and
        space (a drawer's depths and slides ask it many times)."""
        return _cached_door_over(self, space, language())

    def _space_door_over(self, space: str) -> str:
        bay, gap, _ = interior_tree.space_parts(space)
        found = self.door_over(bay, gap)
        if found or not self.space_doors:
            return found
        for leaf in self.door_leaves():
            if leaf.space and space in interior_tree.leaves(interior_tree.parse_front(leaf.space).spaces(),
                                                           self.splits):
                return leaf.fit
        return ""

    def space_front(self, space: str) -> str:
        """inset | overlay: the front of the drawer in a space; behind doors it always stays inside the opening."""
        if self.space_door_over(space):
            return "inset"
        role = f"{interior_tree.Front(space).drawer_role()}_face"
        own = self.overrides_by_role().get(role, {}).get("front") if self.overrides else None
        return own or self.gap_drawer_front

    def space_drawer_depths(self, space: str) -> list[float]:
        """The slide lengths a drawer in a space can have, shortest first."""
        door = self.space_door_over(space)
        start = 0.0 if self.space_front(space) == "overlay" else \
            self.front_recess + (INNER_DRAWER_SETBACK if door else 0.0) + self.front_thickness + \
            (self.front_thickness if door == "inset" else 0.0)
        inside = self.interior_depth - start
        if self.runner_system is not None:
            runner = self.runner_system
            return [float(length) for length in runner.lengths if length + runner.depth_extra <= inside + 1e-9]
        return [float(length) for length in STANDARD_SLIDE_LENGTHS if length + DRAWER_REAR_CLEARANCE <= inside]

    def space_drawer_slide(self, space: str) -> float:
        """Length of the slides of a drawer in a space: its own depth, the cabinet's, else the longest that fits."""
        depths = self.space_drawer_depths(space)
        if not depths:
            return 0.0
        role = f"{interior_tree.Front(space).drawer_role()}_face"
        own = self.overrides_by_role().get(role, {}).get("depth") if self.overrides else None
        for wanted in (own, self.gap_drawer_depth):
            if wanted and float(wanted) in depths:
                return float(wanted)
        return depths[-1]

    def space_of(self, role: str) -> str | None:
        """The space of the drawer a part belongs to (its front or a box part); None for any other part."""
        found = interior_tree.front_of_role(role)
        return found[1] if found is not None and found[0] == "drawer" else None

    def drawer_uprights(self, drawer: str, bay: int) -> tuple[str, str]:
        """The boards a drawer's slides are screwed to: its bay's uprights, or for a drawer in a space the side,
        partition or intermediate upright on each side of it."""
        space = self.space_of(drawer)
        return self.space_sides(space) if space else self.bay_uprights(bay)

    def _add_space_drawers(self, rows: list[CabinetPart], values: dict[str, float]) -> None:
        """A drawer filling each chosen space: its front inside the opening (behind a door: back by the hinge arms)
        or over the boards around it, its box on slides between the boards beside the space."""
        add = self._adder(rows, values)
        cb = CARCASS_BAND_THICKNESS
        runner = self.runner_system
        boxes = self._split_spaces(rows, values)
        for space in self.space_drawers:
            if space not in boxes:
                continue
            x0, x1, z0, z1 = boxes[space]
            bay = interior_tree.space_parts(space)[0]
            role = interior_tree.Front(space).drawer_role()
            name = "Drawer_" + role[7:].upper()
            overlay = self.space_front(space) == "overlay"
            if overlay:
                front_y, box_y = "0 mm - FrontThickness", "0 mm"
            else:
                door = self.space_door_over(space)
                front_y = _plus(self._recess(), _mm(INNER_DRAWER_SETBACK) if door else "",
                                "FrontThickness" if door == "inset" else "") or "0 mm"
                box_y = f"{front_y} + FrontThickness"
            slide = self.space_drawer_slide(space)
            box_length = _mm(slide + (runner.box_length if runner is not None and runner.box_length else 0.0))
            low, high = _mm(round(z0, 4)), _mm(round(z1, 4))
            box_x = _mm(round(x0 + self.slide_clearance, 4))
            box_width = _mm(round(x1 - x0 - 2 * self.slide_clearance, 4))
            right_box_x = f"{_mm(round(x1 - self.slide_clearance, 4))} - DrawerBoxThickness"
            if not runner or runner.box is None:
                wall_z, wall_height, bottom_size, bottom_at = self._box_bottom(
                    self.drawer_bottom_of(role), low, high, box_x, box_y, box_width, box_length)
                wall_height = self._own_wall(f"{role}_face", wall_height, values)
            where = self.space_label(space)
            names = {key: tr(text, space=where) for key, text in SPACE_DRAWER_PARTS.items()}
            if overlay:
                fx, _, fz, fw, fh = self._space_front_box([space], "overlay", boxes, rows)
            else:
                g = self.front_gap
                fx, fz, fw, fh = x0 + g / 2, z0 + g / 2, x1 - x0 - g, z1 - z0 - g
            add(f"{name}_Face", f"{role}_face", (_mm(round(fw, 4)), "FrontThickness", _mm(round(fh, 4))),
                (_mm(round(fx, 4)), front_y, _mm(round(fz, 4))), "Y", self.front_material, names["face"], "front",
                (("X", 2), ("Z", 2)), FRONT_BAND_THICKNESS, "X", bay)
            if runner is not None and runner.box is not None:
                self._add_metal_box(add, name, role, bay, low, high, box_y, _mm(slide), names)
                continue
            add(f"{name}_SideL", f"{role}_side_l", ("DrawerBoxThickness", box_length, wall_height),
                (box_x, box_y, wall_z), "X", self.material, names["side_l"], "drawer", (("Y", 1),), cb, "Y", bay)
            add(f"{name}_SideR", f"{role}_side_r", ("DrawerBoxThickness", box_length, wall_height),
                (right_box_x, box_y, wall_z), "X", self.material, names["side_r"], "drawer", (("Y", 1),), cb, "Y", bay)
            inner = f"{box_width} - 2*DrawerBoxThickness"
            add(f"{name}_Front", f"{role}_front", (inner, "DrawerBoxThickness", wall_height),
                (f"{box_x} + DrawerBoxThickness", box_y, wall_z), "Y", self.material, names["front"], "drawer",
                (("X", 1),), cb, "X", bay)
            add(f"{name}_Back", f"{role}_back", (inner, "DrawerBoxThickness", wall_height),
                (f"{box_x} + DrawerBoxThickness", f"{box_y} + {box_length} - DrawerBoxThickness", wall_z), "Y",
                self.material, names["back"], "drawer", (("X", 1),), cb, "X", bay)
            add(f"{name}_Bottom", f"{role}_bottom", bottom_size, bottom_at, "Z", self.back_material, names["bottom"],
                "drawer", bay=bay)

    def space_boxes(self) -> dict[str, tuple[float, float, float, float]]:
        """(x0, x1, z0, z1) in mm of every space of the split tree as built: the split ones and the ones inside them
        (the gaps as built: a shelf moved by an exception moves them)."""
        if not self.splits:
            return {}
        rows = list(self.parts()) + list(_cached_parts(self, language())[2])
        return self._split_spaces(rows, self.expression_values())

    def _split_spaces(self, rows: list[CabinetPart], values: dict[str, float]
                      ) -> dict[str, tuple[float, float, float, float]]:
        """``space_boxes`` from the boards in ``rows``. The gap of the bay comes from its shelves as built; the spaces
        inside it are worked out in mm, level by level, so a deep tree never makes an expression too long."""
        table = interior_tree.splits(self.splits)
        t = self.panel_thickness
        result: dict[str, tuple[float, float, float, float]] = {}

        def walk(space: str, box: tuple[float, float, float, float]) -> None:
            result[space] = box
            split = table.get(space)
            if split is None:
                return
            x0, x1, z0, z1 = box
            low, high = (x0, x1) if split.axis == "x" else (z0, z1)
            start = low
            for number, size in enumerate(interior_tree.child_sizes(split, high - low, t), 1):
                end = start + size
                walk(f"{space}.{number}", (start, end, z0, z1) if split.axis == "x" else (x0, x1, start, end))
                start = end + t

        for bay in range(self.bay_count):
            if not self.bay_upper_zone(bay):
                continue
            x0, x1 = evaluate(self._bay_left(bay), values), evaluate(self._bay_right(bay), values)
            for gap, (z0, z1) in enumerate(self.gap_bounds(bay, rows), 1):
                space = interior_tree.space_name(bay, gap)
                if space in table:
                    walk(space, (x0, x1, evaluate(z0, values), evaluate(z1, values)))
        return result

    def _add_splits(self, rows: list[CabinetPart], values: dict[str, float]) -> None:
        """The intermediate uprights and shelves of the split gaps, in the gaps as built (a shelf moved by an exception
        takes them along); as deep as a fixed shelf (a shelf on pins: its play at the ends and the back). Their places
        are in mm (``_split_spaces``); their depth follows the cabinet's expressions."""
        add = self._adder(rows, values)
        table = interior_tree.splits(self.splits)
        boxes = self._split_spaces(rows, values)
        inner_y = self._recess() or "0 mm"
        inner_depth = _minus(self._interior_depth(), self._recess())
        edges = 2 if self.back_type == "none" else 1
        cb = CARCASS_BAND_THICKNESS
        depths: dict[str, tuple[str, str]] = {}
        for split in table.values():                # parents first: a gap of the bay before the spaces inside it
            space = split.space
            bay, gap, _ = interior_tree.space_parts(space)
            if space not in boxes:
                continue
            base = interior_tree.space_name(bay, gap)
            if base not in depths:
                inset = self.split_inset(base)
                depths[base] = (_plus(inner_y, _mm(inset)) if inset else inner_y,
                                _minus(inner_depth, _mm(inset)) if inset else inner_depth)
            y, depth = depths[base]
            x0, x1, z0, z1 = boxes[space]
            slug = interior_tree.slug(space)
            for number in range(1, split.count):
                child = boxes[f"{space}.{number}"]
                end = child[1] if split.axis == "x" else child[3]
                role = split.role(number)
                display = self._split_board_name(split.axis, space, number)
                if split.axis == "x":
                    add(f"Cabinet_Upright_{slug}_{number}", role, ("PanelThickness", depth, _mm(round(z1 - z0, 4))),
                        (_mm(round(end, 4)), y, _mm(round(z0, 4))), "X", self.material, display, "carcass",
                        (("Z", edges),), cb, "Z", bay)
                elif self.shelf_fixed(role):
                    add(f"Shelf_I_{slug}_{number}", role, (_mm(round(x1 - x0, 4)), depth, "PanelThickness"),
                        (_mm(round(x0, 4)), y, _mm(round(end, 4))), "Z", self.material, display, "shelf",
                        (("X", edges),), cb, "X", bay)
                else:
                    add(f"Shelf_I_{slug}_{number}", role,
                        (_mm(round(x1 - x0 - 2 * SHELF_PLAY, 4)), _minus(depth, _mm(SHELF_BACK_PLAY)),
                         "PanelThickness"),
                        (_mm(round(x0 + SHELF_PLAY, 4)), y, _mm(round(end, 4))), "Z", self.material, display, "shelf",
                        (("X", edges),), cb, "X", bay)

    def _add_gap_drawers(self, rows: list[CabinetPart], values: dict[str, float]) -> None:
        """A drawer filling each chosen gap between the shelves: its front inside the opening (behind the doors in a
        bay with doors), its box on slides between the uprights of the bay."""
        add = self._adder(rows, values)
        cb = CARCASS_BAND_THICKNESS
        clearance = _mm(self.slide_clearance)
        runner = self.runner_system
        # Shelves left out between two drawers: the fronts meet over where they were, a front gap apart.
        open_shelves = self.drawer_shelf_roles() if self.drawer_shelves == "none" else frozenset()
        for bay, gap in self.gap_drawer_slots():
            gaps = self.gap_bounds(bay, rows)
            if gap > len(gaps):         # a shelf left out by an exception joined this gap to the one above
                continue
            low, high = gaps[gap - 1]
            name, role, _ = self.drawer_identity(bay, GAP_DRAWER_BASE + gap - 1)
            overlay = self.gap_front(bay, gap) == "overlay"
            if overlay:                 # in front of the carcass, over its edges: the box starts at its front
                front_y, box_y = "0 mm - FrontThickness", "0 mm"
            else:
                door = self.door_over(bay, gap)       # behind a door: back by the hinge arms (and an inset door)
                front_y = _plus(self._recess(), _mm(INNER_DRAWER_SETBACK) if door else "",
                                "FrontThickness" if door == "inset" else "") or "0 mm"
                box_y = f"{front_y} + FrontThickness"
            slide = self.gap_drawer_slide(bay, gap)
            box_length = _mm(slide + (runner.box_length if runner is not None and runner.box_length else 0.0))
            box_x = f"({self._bay_left(bay)} + {clearance})"
            box_width = f"({self._bay_width(bay)} - {_mm(2 * self.slide_clearance)})"
            right_box_x = f"{self._bay_right(bay)} - {clearance} - DrawerBoxThickness"
            if not runner or runner.box is None:
                wall_z, wall_height, bottom_size, bottom_at = self._box_bottom(
                    self.drawer_bottom_of(role), low, high, box_x, box_y, box_width, box_length)
                wall_height = self._own_wall(f"{role}_face", wall_height, values)
            names = {key: self._in_bay(tr(text, gap=gap), bay) for key, text in GAP_DRAWER_PARTS.items()}
            shelves = [p.role for p in sorted((p for p in rows if p.group == "shelf" and p.bay == bay and
                                               SHELF_ROLE.fullmatch(p.role)), key=lambda p: p.position[2])]
            open_low = gap > 1 and shelves[gap - 2] in open_shelves
            open_high = gap <= len(shelves) and shelves[gap - 1] in open_shelves
            face_x, face_z, face_width, face_height = self._gap_face(bay, low, high, overlay, open_low, open_high)
            add(f"{name}_Face", f"{role}_face", (face_width, "FrontThickness", face_height), (face_x, front_y, face_z),
                "Y", self.front_material, names["face"], "front", (("X", 2), ("Z", 2)), FRONT_BAND_THICKNESS, "X", bay)
            if runner is not None and runner.box is not None:
                self._add_metal_box(add, name, role, bay, low, high, box_y, _mm(slide), names)
                continue
            add(f"{name}_SideL", f"{role}_side_l", ("DrawerBoxThickness", box_length, wall_height),
                (box_x, box_y, wall_z), "X", self.material, names["side_l"], "drawer", (("Y", 1),), cb, "Y", bay)
            add(f"{name}_SideR", f"{role}_side_r", ("DrawerBoxThickness", box_length, wall_height),
                (right_box_x, box_y, wall_z), "X", self.material, names["side_r"], "drawer", (("Y", 1),), cb, "Y", bay)
            inner = f"{box_width} - 2*DrawerBoxThickness"
            add(f"{name}_Front", f"{role}_front", (inner, "DrawerBoxThickness", wall_height),
                (f"{box_x} + DrawerBoxThickness", box_y, wall_z), "Y", self.material, names["front"], "drawer",
                (("X", 1),), cb, "X", bay)
            add(f"{name}_Back", f"{role}_back", (inner, "DrawerBoxThickness", wall_height),
                (f"{box_x} + DrawerBoxThickness", f"{box_y} + {box_length} - DrawerBoxThickness", wall_z), "Y",
                self.material, names["back"], "drawer", (("X", 1),), cb, "X", bay)
            add(f"{name}_Bottom", f"{role}_bottom", bottom_size, bottom_at, "Z", self.back_material, names["bottom"],
                "drawer", bay=bay)

    def _gap_face(self, bay: int, low: str, high: str, overlay: bool, open_low: bool = False,
                  open_high: bool = False) -> tuple[str, str, str, str]:
        """(x, z, width, height) of a gap drawer's front: inside the opening, or over the carcass edges like a full
        overlay front (the sides, the bottom and the top fully; half a partition or a shelf it shares). An inside
        front reaches over half of a shelf left out below (``open_low``) or above it (``open_high``)."""
        if not overlay and (open_low or open_high):
            bottom = f"{low} - PanelThickness/2 + FrontGap/2" if open_low else f"{low} + FrontGap/2"
            top = f"{high} + PanelThickness/2 - FrontGap/2" if open_high else f"{high} - FrontGap/2"
            return (f"{self._bay_left(bay)} + FrontGap/2", bottom, f"{self._bay_width(bay)} - FrontGap",
                    f"{top} - ({bottom})")
        if not overlay:
            return (f"{self._bay_left(bay)} + FrontGap/2", f"{low} + FrontGap/2", f"{self._bay_width(bay)} - FrontGap",
                    f"{high} - {low} - FrontGap")
        left = "" if bay == 0 else self._partition_centre(bay)
        right = "Width" if bay == self.partition_count else self._partition_centre(bay + 1)
        x = f"{left} + FrontGap/2" if left else "FrontGap/2"
        width = f"{right} - ({left}) - FrontGap" if left else f"{right} - FrontGap"
        bottom = f"{self._front_floor()} + FrontGap/2" if low == "(PlinthHeight + PanelThickness)" else \
            f"{low} - PanelThickness/2 + FrontGap/2"
        top = f"{self._front_ceiling()} - FrontGap/2" if high == "(Height - PanelThickness)" else \
            f"{high} + PanelThickness/2 - FrontGap/2"
        return x, bottom, width, f"{top} - ({bottom})"

    def _add_metal_box(self, add, name: str, role: str, bay: int, low: str, high: str, box_y: str, length: str,
                       names: dict) -> None:
        """November 2026: a drawer in a metal drawer box (``suppliers.BoxSystem``) between ``low`` (the runners'
        underside: the board under it, or the drawer's line in a drawer block) and ``high``: the maker's metal sides
        with the runners (bought), the wooden bottom on them and the wooden back standing on the bottom at its rear
        end. Its height is the one chosen, or the highest that fits under ``high``."""
        runner = self.runner_system
        box = runner.box
        values = self.expression_values()
        room = float(evaluate(f"{high} - {low}", values))
        wanted = box.height(self.box_height)
        fitting = [h for h in sorted(box.heights, key=lambda h: h.side, reverse=True)
                   if h.side <= wanted.side + 1e-6 and h.side + box.min_room <= room + 1e-6]
        if not fitting:
            lowest = min(h.side for h in box.heights)
            raise ValueError(tr("{part}: a {system} drawer needs {height} mm of height from its runners' line, here "
                                "there are {room} mm.", part=names["face"], system=runner.title,
                                height=f"{lowest + box.min_room:g}", room=f"{room:.0f}"))
        height = fitting[0]
        side, t = _mm(box.side_width), "DrawerBoxThickness"
        left, width = self._bay_left(bay), self._bay_width(bay)
        colour = box.colour(self.box_colour)[1]
        metal = tr("{system}, {colour}", system=runner.title, colour=tr(colour)) if colour else runner.title
        for key, label, x in (("side_l", "SideL", f"{left}"), ("side_r", "SideR", f"{self._bay_right(bay)} - {side}")):
            add(f"{name}_{label}", f"{role}_{key}", (side, length, _mm(height.side)), (x, box_y, low), "X", metal,
                tr("{part} (metal)", part=names[key]), "drawer", bay=bay, bought="metal_side")
        bottom_z = f"{low} + {_mm(box.bottom_z)}"
        bottom_length = f"{length} - {_mm(box.bottom_length)}"
        add(f"{name}_Bottom", f"{role}_bottom", (f"{width} - {_mm(box.bottom_width)}", bottom_length, t),
            (f"{left} + {_mm(box.bottom_width / 2)}", box_y, bottom_z), "Z", self.material, names["bottom"], "drawer",
            (("Y", 1),), CARCASS_BAND_THICKNESS, "Y", bay)
        add(f"{name}_Back", f"{role}_back", (f"{width} - {_mm(box.back_width)}", t, _mm(height.back)),
            (f"{left} + {_mm(box.back_width / 2)}", f"{box_y} + {bottom_length} - {t}", f"{bottom_z} + {t}"), "Y",
            self.material, names["back"], "drawer", (("X", 1),), CARCASS_BAND_THICKNESS, "X", bay)

    def _own_wall(self, face_role: str, wall_height: str, values: dict) -> str:
        """November 2026: a drawer box lower than its front allows (``box``: its walls' height); the rule's walls
        when none is set or it does not fit (``_drawer_blocked`` says why)."""
        own = self.overrides_by_role().get(face_role, {}).get("box") if self.overrides else None
        if not own:
            return wall_height
        try:
            highest = float(evaluate(wall_height, values))
        except (ValueError, KeyError, ZeroDivisionError):
            return wall_height
        return _mm(float(own)) if float(own) <= highest + 1e-6 else wall_height

    def _box_bottom(self, kind: str, low: str, high: str, box_x: str, box_y: str, box_width: str,
                    box_length: str) -> tuple[str, str, tuple, tuple]:
        """(wall z, wall height, bottom size, bottom position) of a drawer box between ``low`` and ``high`` by how its
        bottom is held: nailed under the walls, in a groove or a rabbet of the walls, or between them on a concealed
        runner."""
        base = f"{low} + {_mm(DRAWER_BOTTOM_CLEARANCE)}"
        full = f"{high} - {low} - {_mm(DRAWER_BOTTOM_CLEARANCE + DRAWER_TOP_CLEARANCE)}"
        inner = f"{box_width} - 2*DrawerBoxThickness"
        if kind == "runner":            # the walls stand on the runners; the bottom sits between them
            return base, full, (inner, f"{box_length} - 2*DrawerBoxThickness", "BackThickness"), \
                (f"{box_x} + DrawerBoxThickness", _plus(box_y, "DrawerBoxThickness"),
                 f"{base} + {_mm(self.runner_system.bottom_recess)}")
        if kind in ("groove", "rabbet"):  # the walls stand on the slides' height; the bottom lies in them
            depth = _mm(self.bottom_joint_depth(kind))
            z = f"{base} + {_mm(DRAWER_BOTTOM_GROOVE_UP)}" if kind == "groove" else base
            return base, full, (f"{inner} + 2*{depth}", f"{box_length} - 2*DrawerBoxThickness + 2*{depth}",
                                "BackThickness"), \
                (f"{box_x} + DrawerBoxThickness - {depth}", f"{box_y} + DrawerBoxThickness - {depth}", z)
        return f"{base} + BackThickness", f"{full} - BackThickness", (box_width, box_length, "BackThickness"), \
            (box_x, box_y, base)

    # --- corner units and fillers -----------------------------------------
    def _add_blind(self, add) -> None:
        """Blind corner: a fixed blind panel beside the door and a filler standing in the other run's front plane."""
        outer = self._outer_reveal()
        low, floor = self._bottom_reveal(), self._front_floor()
        z = _plus(f"{floor} + FrontGap/2", low)
        top = self._top_reveal()
        height = "(" + _minus(f"{self._front_ceiling()} - {floor} - FrontGap",
                              *([f"2*{low}" if low else ""] if top == low else [low, top])) + ")"
        width = _minus("BlindWidth - FrontGap", outer)
        x = _plus("FrontGap/2", outer) if self.corner_side == "left" else "Width - BlindWidth + FrontGap/2"
        add("Blind_Panel", "blind_panel", (width, "FrontThickness", height), (x, "0 mm - FrontThickness", z),
            "Y", self.front_material, tr("Blind panel"), "front", (("X", 2), ("Z", 2)), FRONT_BAND_THICKNESS, "Z")
        if self.corner_filler:
            fx = "BlindWidth - FrontThickness" if self.corner_side == "left" else "Width - BlindWidth"
            add("Corner_Filler", "corner_filler", ("FrontThickness", "CornerFiller", height),
                (fx, "0 mm - FrontThickness - CornerFiller", z), "X", self.front_material, tr("Corner filler"),
                "filler", (("Z", 1),), FRONT_BAND_THICKNESS, "Z")

    def _add_fillers(self, add) -> None:
        """Filler strips closing the gap to a wall or the ceiling, each glued to a cleat screwed to the carcass."""
        front_y = "0 mm - FrontThickness" if self.has_fronts and not self.inset else "0 mm"
        cleat_y = "0 mm" if self.has_fronts and not self.inset else "FrontThickness"
        height = "Height - PlinthHeight"
        fb = FRONT_BAND_THICKNESS
        for side, prop, x in (("left", "FillerLeft", "0 mm - FillerLeft"), ("right", "FillerRight", "Width")):
            if not getattr(self, f"filler_{side}"):
                continue
            name = tr("Left filler") if side == "left" else tr("Right filler")
            cleat = tr("Left filler cleat") if side == "left" else tr("Right filler cleat")
            add(f"Filler_{side.capitalize()}", f"filler_{side}", (prop, "FrontThickness", height),
                (x, front_y, "PlinthHeight"), "Y", self.front_material, name, "filler", (("Z", 1),), fb, "Z")
            add(f"Filler_{side.capitalize()}_Cleat", f"filler_{side}_cleat", (prop, "PanelThickness", height),
                (x, cleat_y, "PlinthHeight"), "Y", self.material, cleat, "filler", (), 0.0, "Z")
        if self.filler_top:
            add("Filler_Top", "filler_top", ("Width + FillerLeft + FillerRight", "FrontThickness", "FillerTop"),
                ("0 mm - FillerLeft", front_y, "Height"), "Y", self.front_material, tr("Top filler"), "filler",
                (("X", 1),), fb, "X")
            add("Filler_Top_Cleat", "filler_top_cleat", ("Width", "PanelThickness", "FillerTop"),
                ("0 mm", cleat_y, "Height"), "Y", self.material, tr("Top filler cleat"), "filler", (), 0.0, "X")

    def _add_l_corner(self, add) -> None:
        """L-shaped corner, built for a corner on the right (mirrored for the left).

        Arm A runs along this wall (Width), arm B along the other wall (CornerWidth), both Depth deep.
        Bottom, top, shelves and plinth are two rectangular boards each (A and B, doweled together);
        the backs are screwed onto both arms. Door A hangs on the side of arm A; door B is joined to
        door A by bi-fold hinges and closes the front of arm B.
        """
        cb = CARCASS_BAND_THICKNESS
        side_z, side_height = ("PlinthHeight", "Height - PlinthHeight") if self.on_feet else ("0 mm", "Height")
        arm_b_y = "Depth - CornerWidth"
        # The tops lie between the sides: their top edges show without a worktop, the bottom ones of a hung corner.
        (ends, z_end), (end_ends, _) = self.side_end_bands("Y"), self.side_end_bands("X")
        add("Cabinet_Left", "left", ("PanelThickness", "Depth - BackThickness", side_height), ("0 mm", "0 mm", side_z),
            "X", self.material, tr("Left side"), "carcass", (("Z", 1),) + ends, cb, "Z", z_end=z_end)
        add("Cabinet_CornerEnd", "corner_end", ("Depth - BackThickness", "PanelThickness", side_height),
            ("Width - Depth", arm_b_y, side_z), "Y", self.material, tr("Corner end panel"), "carcass",
            (("Z", 1),) + end_ends, cb, "Z", z_end=z_end)
        for role, name, z, display, display_b in (
                ("bottom", "Bottom", "PlinthHeight", tr("Bottom"), tr("Bottom (part B)")),
                ("top", "Top", "Height - PanelThickness", tr("Top"), tr("Top (part B)"))):
            add(f"Cabinet_{name}", role, ("Width - PanelThickness - BackThickness", "Depth - BackThickness",
                                         "PanelThickness"),
                ("PanelThickness", "0 mm", z), "Z", self.material, display, "carcass", (("X", 1),), cb, "X")
            add(f"Cabinet_{name}B", f"{role}_b", ("Depth - BackThickness", "CornerWidth - Depth - PanelThickness",
                                                  "PanelThickness"),
                ("Width - Depth", f"{arm_b_y} + PanelThickness", z), "Z", self.material, display_b, "carcass",
                (("Y", 1),), cb, "Y")
        add("Cabinet_Back", "back", ("Width", "BackThickness", "Height - PlinthHeight"),
            ("0 mm", "Depth - BackThickness", "PlinthHeight"), "Y", self.back_material, tr("Back"), "back")
        add("Cabinet_BackB", "back_b", ("BackThickness", "CornerWidth - BackThickness", "Height - PlinthHeight"),
            ("Width - BackThickness", arm_b_y, "PlinthHeight"), "X", self.back_material, tr("Back (part B)"), "back")
        if self.plinth_board:
            # Clipped on the legs, the plinth runs on under the raised side and the corner end panel.
            clip = " + PanelThickness" if self.clip_plinth else ""
            add("Cabinet_Plinth", "plinth", (f"Width - Depth + PlinthSetback - PanelThickness{clip}",
                                             "PanelThickness", "PlinthHeight"),
                ("0 mm" if clip else "PanelThickness", "PlinthSetback", "0 mm"), "Y", self.material, tr("Plinth"),
                "plinth", (("X", 1),), cb, "X")
            add("Cabinet_PlinthB", "plinth_b", ("PanelThickness", f"CornerWidth - Depth + PlinthSetback{clip}",
                                                "PlinthHeight"),
                ("Width - Depth + PlinthSetback", arm_b_y if clip else f"{arm_b_y} + PanelThickness", "0 mm"), "X",
                self.material, tr("Plinth (part B)"), "plinth", (("Y", 1),), cb, "Y")
        low, _ = self._shelf_bounds()
        gap = self._shelf_gap_expression()
        for i in range(1, self.shelf_count + 1):
            z = f"{low} + {i}*{gap} + {i - 1}*PanelThickness"
            add(f"Shelf_{i:02}", f"shelf_{i:02}", ("Width - PanelThickness - BackThickness", "Depth - BackThickness",
                                                   "PanelThickness"),
                ("PanelThickness", "0 mm", z), "Z", self.material, tr("Shelf {number}", number=i), "shelf",
                (("X", 1),), cb, "X", 0)
            add(f"Shelf_{i:02}_B", f"shelf_{i:02}_b", ("Depth - BackThickness", "CornerWidth - Depth - PanelThickness",
                                                       "PanelThickness"),
                ("Width - Depth", f"{arm_b_y} + PanelThickness", z), "Z", self.material,
                tr("Shelf {number} (part B)", number=i), "shelf", (("Y", 1),), cb, "Y", 0)
            if self.corner_cleats:
                # Carries the back corner of the L shelf (and the end of shelf A) along the second back.
                add(f"Shelf_{i:02}_Cleat", f"shelf_{i:02}_cleat",
                    ("PanelThickness", "CornerWidth - BackThickness - PanelThickness", _mm(CLEAT_HEIGHT)),
                    ("Width - BackThickness - PanelThickness", f"{arm_b_y} + PanelThickness",
                     f"{z} - {_mm(CLEAT_HEIGHT)}"), "X", self.material, tr("Shelf {number} cleat", number=i),
                    "carcass", (), 0.0, "Y", 0)
        if self.door_count:
            outer = self._outer_reveal()
            z, height = self._door_vertical()
            add("Door_1", "door_1", (_minus("Width - Depth - FrontGap/2", outer), "FrontThickness", height),
                (_plus("FrontGap/2", outer), "0 mm - FrontThickness", z), "Y", self.front_material,
                tr("Door {number}", number=1), "front", (("X", 2), ("Z", 2)), FRONT_BAND_THICKNESS, "Z", 0)
            add("Door_2", "door_2", ("FrontThickness",
                                     _minus("CornerWidth - Depth - FrontThickness - 3*FrontGap/2", outer), height),
                ("Width - Depth - FrontThickness", _plus(f"{arm_b_y} + FrontGap/2", outer), z), "X",
                self.front_material, tr("Door {number}", number=2), "front", (("Y", 2), ("Z", 2)),
                FRONT_BAND_THICKNESS, "Z", 0)

    def _l_door_leaves(self, values: dict[str, float]) -> list[DoorLeaf]:
        parts = {p.role: p for p in self.parts()}
        sides = self.door_hinge_sides()
        a, b = parts["door_1"], parts["door_2"]
        return [DoorLeaf(1, "door_1", a.position, a.size, sides[0], False, 0, index=0,
                         label=tr("Door {number}", number=1)),
                DoorLeaf(2, "door_2", b.position, (b.size[1], b.size[0], b.size[2]),
                         "right" if self.corner_side == "right" else "left", False, 0, "Y", True, index=1,
                         label=tr("Door {number}", number=2))]

    def _mirrored(self, rows: list[CabinetPart], values: dict[str, float]) -> list[CabinetPart]:
        """Mirror an L corner built for the right into one for the left (X -> Width - X)."""
        mirrored = []
        for part in rows:
            x, y, z = part.position_expressions
            x = f"Width - ({x}) - ({part.size_expressions[0]})"
            role, name, display = part.role, part.name, part.display_name
            if role == "left":
                role, name, display = "right", "Cabinet_Right", tr("Right side")
            mirrored.append(CabinetPart(name, role, part.size, (evaluate(x, values), *part.position[1:]),
                                        part.size_expressions, (x, y, z), part.thickness_axis, part.material,
                                        display, part.group, part.band_edges, part.band_thickness, part.grain_axis,
                                        part.bay, "max" if part.band_x_end == "min" else "min",
                                        band_code=part.band_code, band_z_end=part.band_z_end))
        return mirrored


# A missing property means the file was saved before the option existed: keep what it built then.
# Fields an older model does not have keep what that model was made with: L cleats came later; before October 2026
# shelves on pins stood 5 mm back and the top sat between the sides.
LEGACY_DEFAULTS = {"corner_cleats": False, "shelf_inset": SHELF_FRONT_SETBACK, "top_mount": "inside"}


def from_native(values: dict[str, object]) -> Cabinet:
    """Build a spec from native property values; absent (older model) fields use defaults."""
    defaults = Cabinet()
    kwargs = {}
    for field, (prop, kind) in PARAMETERS.items():
        value = values.get(prop, LEGACY_DEFAULTS.get(field, getattr(defaults, field)))
        if kind == "int":
            value = int(value)
        elif kind == "bool":
            value = bool(value)
        elif kind == "length":
            value = float(value)
            value = int(value) if value.is_integer() else value
        elif kind == "list":
            value = parse_list(value)
        elif kind == "overrides":
            value = tuple(value) if isinstance(value, (list, tuple)) else value
        elif kind == "texts":
            value = str(value) if not isinstance(value, (list, tuple)) else tuple(value)
        kwargs[field] = value
    return Cabinet(**kwargs)


# November 2026: Cabinet.__hash__ hashes these fields, as the dataclass's own hash did (a field compared and not
# left out of the hash).
_HASHED = attrgetter(*(f.name for f in fields(Cabinet) if (f.hash is None and f.compare) or f.hash))
# id -> [weak reference, hash or None]: the cabinets __post_init__ finished (a copy or an unpickled cabinet is not in
# it and hashes its fields each time); an entry goes with its cabinet.
_HASHES: dict[int, list] = {}


_CABINETS: dict = {}       # (repr of the parameters, language) -> the cabinet made of them (``Cabinet.of``)


def _cabinet_of(parameters: dict) -> "Cabinet":
    """The cabinet of a model's parameters, made once: the parameters' repr is the key (it keeps the types apart:
    True is not 1, a list is not a tuple), so equal parameters share one cabinet; the oldest are dropped first."""
    key = (repr(parameters), language())
    found = _CABINETS.get(key)
    if found is None:
        found = Cabinet(**parameters)
        if len(_CABINETS) >= 1024:
            del _CABINETS[next(iter(_CABINETS))]
        _CABINETS[key] = found
    return found


def _built(cabinet: "Cabinet") -> None:
    key = id(cabinet)

    def gone(reference: Any, key: int = key) -> None:
        entry = _HASHES.get(key)
        if entry is not None and entry[0] is reference:
            del _HASHES[key]
    _HASHES[key] = [weakref.ref(cabinet, gone), None]


@lru_cache(maxsize=1024)
def _cached_rule_leaves(cabinet: Cabinet, _language: str) -> tuple:
    # The language is part of the key: the doors' labels are translated when they are made.
    return tuple(cabinet._make_rule_leaves())


@lru_cache(maxsize=1024)
def _cached_door_over(cabinet: Cabinet, space: str, _language: str) -> str:
    return cabinet._space_door_over(space)


@lru_cache(maxsize=1024)
def _cached_values(cabinet: Cabinet) -> dict[str, float]:
    return cabinet._make_expression_values()


@lru_cache(maxsize=1024)
def _cached_parts(cabinet: Cabinet, _language: str) -> tuple[tuple[CabinetPart, ...], dict, tuple]:
    # The language is part of the key: part names are translated when they are generated.
    return cabinet._build()


@lru_cache(maxsize=256)
def _cached_doorless(cabinet: Cabinet) -> Cabinet:
    kept = tuple(o for o in cabinet.overrides if not DOOR_ROLE.fullmatch(o.role))
    if not cabinet.gap_doors and not cabinet.space_doors and len(kept) == len(cabinet.overrides):
        return cabinet
    return replace(cabinet, gap_doors=(), space_doors=(), overrides=kept)


@lru_cache(maxsize=256)
def _cached_space_leaves(cabinet: Cabinet, _language: str) -> tuple:
    return tuple(cabinet._make_space_door_leaves())


@lru_cache(maxsize=1024)
def _cached_exceptions(cabinet: Cabinet, _language: str) -> tuple[dict, dict]:
    return cabinet._choose_leaves()


@lru_cache(maxsize=1024)
def _cached_insets(cabinet: Cabinet, _language: str) -> tuple[dict, dict]:
    return cabinet._choose_insets()


@lru_cache(maxsize=1024)
def _cached_table(cabinet: Cabinet) -> dict[str, dict[str, object]]:
    return by_role(cabinet.overrides)


@lru_cache(maxsize=1024)
def _cached_rule_table(cabinet: Cabinet) -> dict[str, dict[str, object]]:
    return by_role(cabinet.rule_values)
