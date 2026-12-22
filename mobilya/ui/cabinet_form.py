"""Guided cabinet form: numbered collapsible steps, plain-language help, no error traps.

The same form serves beginners (one open step at a time, big −/+ buttons, explanations) and
professionals (every value is typeable; expert steps are one click away).
"""
from dataclasses import fields as dataclass_fields
from typing import Any

from mobilya import i18n
from mobilya.domain.cabinet import (
    ANGLE_TYPE_NAMES, ANGLE_TYPES, BODY_NAMES, BODY_TYPES, CABINEO_COLOURS, CABINEO_NAMES, CABINEO_TYPES, DOWEL_SIZES,
    MINIFIX_SIZES,
    BACK_RAIL_HEIGHT, BACK_TYPES, CORNER_TYPES, CUTOUT_BODY, CUTOUT_SHAPE_NAMES, CUTOUT_SHAPES, CUTOUT_TYPES,
    DOOR_OVERLAYS, END_PANEL_THICKNESS_RANGE, cutout_kind_name, cutout_sizes,
    DRAWER_BOTTOMS, FRAME_JOINTS, GAP_DRAWER_FRONTS, STANDARD_SLIDE_LENGTHS,
    FILLER_RANGE, GAP_CODE, HANDLE_TYPES, HINGE_ANGLES, MAX_BAY_DOORS, MAX_DOORS, MAX_PARTITIONS, MIN_BAY_WIDTH, MIN_CUTOUT,
    MIN_CUTOUT_EDGE, MIN_FRONT, MIN_NICHE, MAX_CLIP_SETBACK, MAX_PLINTH_SUPPORTS, NICHE_FRONTS, Cabinet, back_name, base_name,
    corner_name, handle_name, overlay_name, shelf_support_name,
)
from mobilya.domain.handles import DEFAULTS as HANDLE_DEFAULTS, MODELS as HANDLE_MODELS, finish_of as handle_finish_of
from mobilya.domain.handles import model_name as handle_model_name
from mobilya.domain.legs import MODELS as LEG_MODELS, finish_name, model_name, sizes as leg_sizes
from mobilya import units
from mobilya.domain.sliding import MAX_DOORS as MAX_SLIDING_DOORS, MIN_DOORS as MIN_SLIDING_DOORS, SYSTEMS as SLIDING_SYSTEMS
from mobilya.domain import suppliers
from mobilya.domain.material_names import shown as material_label
from mobilya.domain.suppliers import MOUNTS, mount_name
from mobilya.domain.cabinet_exceptions import drawer_bottom_text, frame_joint_text, gap_front_text
from mobilya.domain.drilling import (
    CONNECTOR_NAMES, HANDLE_SPACINGS, connector_name, hinge_clash_fixes, hinge_clash_text, hinge_shelf_clashes,
)
from mobilya.domain.connectors import OWN
from mobilya.domain.cabinet import NO_CONNECTOR, SHELF_SUPPORT_CHOICES
from mobilya.domain.presets import GROUPS, PRESETS, PRESETS_BY_KEY, SEPARATOR
from mobilya.i18n import tr
from mobilya.ui.fields import (
    CascadeMenu, CheckRow, InfoNote, NoWheelCombo, Note, NumberBox, NumberField, NumberRow, Section, Segmented, SwatchTiles,
    hint_label, row_label, set_row_visible,
)
from mobilya.ui.door_map import DoorMap
from mobilya.ui.drawer_heights import DrawerHeightsEditor
from mobilya.ui.gap_map import GapMap
from mobilya.ui.shelf_layout_editor import ShelfLayoutEditor
from mobilya.ui.handle_gallery import HandleGallery
from mobilya.ui.choice_icons import finish_icon
from mobilya.ui.leg_gallery import LegGallery, leg_pixmap
from mobilya.ui.qt import (
    QCheckBox, QEvent, QFormLayout, QMessageBox, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QObject, QPushButton, QSize, Qt, QToolButton, QVBoxLayout, QWidget, Signal,
)

CABINET_FIELDS = {f.name for f in dataclass_fields(Cabinet)}
DEFAULT_DRAWER_HEIGHT = 180
DRAWER_SHELF_TEXTS = (("fixed", "Keep as a fixed board"), ("none", "Leave out"))
GROUP = "group:"                     # a heading of the template list (not chosen)
# November 2026: the steps by a name that stays when the user puts them in another order (the menu layout).
# "base": the base and the legs, the sixth step; "accessories": the handles of the doors and of the drawers, the
# hinges and the runners, the seventh (November 2026).
SECTION_KEYS = ("type", "size", "inside", "doors", "drawers", "base", "accessories", "joints", "materials", "back",
                "fillers", "position", "tops")
NEW_STEPS = {"base", "accessories", "tops"}     # steps an order saved by an older version does not name
# November 2026: the drawers are on the doors' step ("Doors and drawers"); the old step stays built (hidden) so that
# saved orders and the code that names it still find it.
MERGED_STEPS = {"drawers": "doors"}
# November 2026: the door map and the gap map moved into the shelves-and-doors window (ui/interior_window.py); their
# widgets still keep the form's door and gap state, but they are no longer rows of the form.
RETIRED_ROWS = {"gap_doors", "gap_doors_buttons", "gap_door_fit", "gap_door_leaves", "gap_door_hinge",
                "gap_doors_note", "gap_kind", "gap_drawers", "gap_drawers_note"}
# November 2026: a step built after the others (the older steps keep their numbers in the code) shown after this one.
STEP_AFTER = {"tops": "size"}
SHELF_SUPPORT_TEXTS = {"pins": "Shelf pins (adjustable)", "rafix": "Rafix connectors (locked, adjustable)",
                       "hidden": "Hidden shelf supports (nothing shows)", "fixed": "Fixed (jointed like the carcass)",
                       "none": "No supports (no holes)"}
SHELF_SUPPORT_NOTES = {
    "pins": "Ø5 pins in rows of holes 32 mm apart: the shelf lies on them and can be moved.",
    "rafix": "A Ø20 housing under each shelf end locks onto a bolt in a Ø5 system hole: the shelf is held fast and "
             "stiffens the carcass, and still moves by the 32 mm rows. Shelves from 16 mm.",
    "hidden": "Ø8 steel rods in the sides and in the shelf ends: nothing shows under the shelf. Shelves from 16 mm.",
    "fixed": "Joined to the sides with the carcass connector: the stiffest, not movable.",
    "none": "Nothing is drilled for the shelves and no supports are counted: carry them your own way.",
}
DRAWER_HANDLE_TEXTS = (("same", "Same as the doors"), ("own", "Their own handle"))
HANDLE_SHORT = {"bar": "handle|Bar", "knob": "handle|Knob", "profile": "handle|Profile", "push": "handle|Push",
                "gola": "handle|Gola"}
DEFAULT_PLINTH_HEIGHT = 100
MIN_PLINTH = 30                     # a plinth chosen after thin glides starts from its usual height below this
# What the cabinet stands on: nothing, or a base type (Cabinet.base_type) with a height.
BASE_KIND_TEXTS = {"none": "On the floor (no base)", "plinth": "Plinth (the sides reach the floor)", "legs": "Legs",
                   "plinth_legs": "Legs behind a plinth (clipped on)"}
BASE_HEIGHT_LABELS = {"plinth": "Plinth height", "legs": "Leg height", "plinth_legs": "Leg (and plinth) height",
                      "glide": "Glide thickness"}
DEFAULT_SLIDE = 450
DEFAULT_FILLER = 50
DEFAULT_WORKTOP = 38
DEFAULT_SHELF_INSET = 5            # what the inset box offers when the shelves are first set back
# A worktop is offered for cabinets standing on the floor (wall cabinets hang higher).
WORKTOP_MAX_ELEVATION = 300
FILLERS = ("filler_left", "filler_right", "filler_top")
END_PANELS = ("end_panel_left", "end_panel_right", "end_panel_back")     # stage K+

# key: (label, minimum, maximum, step, decimals, unit)
NUMBERS = {
    "width": ("Width", 100, 6000, 10, 1, "mm"),
    "height": ("Height", 100, 3500, 10, 1, "mm"),
    "depth": ("Depth", 100, 1500, 10, 1, "mm"),
    "corner_width": ("Length of the second arm", 300, 3000, 10, 1, "mm"),
    "blind_width": ("Hidden (blind) part", 100, 2000, 10, 1, "mm"),
    "corner_filler": ("Corner filler", 0, 300, 5, 1, "mm"),
    "shelf_count": ("Number of shelves", 0, 30, 1, 0, "pcs"),
    "hinge_end": ("Hinges from the door ends", 60, 300, 5, 0, "mm"),
    "partition_count": ("Partitions (uprights)", 0, MAX_PARTITIONS, 1, 0, "pcs"),
    "plinth_height": ("Plinth height", 1, 800, 10, 1, "mm"),
    "plinth_setback": ("Plinth setback", 0, 400, 5, 1, "mm"),
    "plinth_back_setback": ("Back plinth in from the back", 0, 300, 5, 1, "mm"),
    "plinth_supports": ("Plinth supports", 0, MAX_PLINTH_SUPPORTS, 1, 0, "pcs"),
    "leg_top": ("Size at the top", 10, 140, 1, 0, "mm"),
    "leg_bottom": ("Size at the floor", 10, 140, 1, 0, "mm"),
    "leg_inset": ("From the sides", 10, 500, 5, 0, "mm"),
    "leg_edge": ("From the front and the back", 10, 500, 5, 0, "mm"),
    "shelf_inset": ("Shelf inset from the front", 0, 1000, 5, 1, "mm"),
    "door_count": ("Number of doors", 0, MAX_DOORS, 1, 0, "pcs"),
    "drawer_count": ("Number of drawers", 0, 10, 1, 0, "pcs"),
    "drawer_height": ("Height of each drawer", 40, 2000, 10, 1, "mm"),
    "drawer_slide_length": ("Slide length", 250, 1000, 50, 0, "mm"),
    "panel_thickness": ("Carcass board", 3, 60, 1, 1, "mm"),
    "back_thickness": ("Back board", 2, 40, 1, 1, "mm"),
    "back_groove_setback": ("Groove from the rear edge", 5, 150, 1, 1, "mm"),
    "back_groove_depth": ("Groove depth", 3, 20, 0.5, 1, "mm"),
    "back_rabbet_depth": ("Rabbet depth", 1, 40, 0.5, 1, "mm"),
    "back_split_count": ("Number of pieces", 2, 10, 1, 0, "pcs"),
    "back_split_every": ("A piece every", 200, 3000, 50, 0, "mm"),
    "top_front_overhang": ("Past the front", 0, 150, 5, 1, "mm"),
    "top_left_overhang": ("Past the left side", 0, 150, 5, 1, "mm"),
    "top_right_overhang": ("Past the right side", 0, 150, 5, 1, "mm"),
    "front_thickness": ("Door/front board", 3, 60, 1, 1, "mm"),
    "front_gap": ("Door gap (reveal)", 0, 10, 0.5, 1, "mm"),
    "sliding_overlap": ("Overlap where the doors meet", 10, 80, 1, 0, "mm"),
    "drawer_box_thickness": ("Drawer box board", 3, 40, 1, 1, "mm"),
    "frame_width": ("Frame width (stiles and rails)", 43, 200, 5, 1, "mm"),   # 43: room for the Ø35 hinge cup
    "frame_panel_thickness": ("Centre panel thickness", 3, 30, 1, 1, "mm"),
    "shelf_pin_steps": ("Adjustment holes (each way)", 0, 6, 1, 0, "steps"),
    "pin_line_bottom": ("First hole above the bottom", 10, 500, 1, 1, "mm"),
    "pin_line_top": ("Last hole below the top", 10, 500, 1, 1, "mm"),
    "filler_left": ("Filler width on the left", FILLER_RANGE[0], FILLER_RANGE[1], 5, 1, "mm"),
    "filler_right": ("Filler width on the right", FILLER_RANGE[0], FILLER_RANGE[1], 5, 1, "mm"),
    "filler_top": ("Filler height to the ceiling", FILLER_RANGE[0], FILLER_RANGE[1], 5, 1, "mm"),
    "worktop_thickness": ("Worktop thickness", 10, 80, 1, 1, "mm"),
    "worktop_overhang": ("Overhang in front of the doors", 0, 100, 5, 1, "mm"),
    "worktop_back_overhang": ("Worktop beyond the back (seating side)", 0, 600, 10, 1, "mm"),
    "worktop_end_overhang": ("Worktop beyond the decor end panels", 0, 300, 5, 1, "mm"),
    # November 2026: the decor panels in a board of their own (shown when "own thickness" is ticked).
    "end_panel_thickness": ("Decor panel thickness", END_PANEL_THICKNESS_RANGE[0], END_PANEL_THICKNESS_RANGE[1], 1, 1,
                            "mm"),
    "cutout_width": ("Cut-out width (along the run)", MIN_CUTOUT, 2000, 10, 1, "mm"),
    "cutout_depth": ("Cut-out depth (front to back)", MIN_CUTOUT, 1000, 10, 1, "mm"),
    "cutout_position": ("Cut-out centre from the left side", 0, 6000, 10, 1, "mm"),
    "niche_bottom": ("Height of the appliance's floor", 0, 3000, 10, 1, "mm"),
    "niche_split": ("Height of the lower door", 100, 2500, 10, 1, "mm"),
    # November 2026: tables, desks, benches and beds.
    "back_rail_height": ("Back rail height", 0, 1200, 10, 1, "mm"),
    "front_rail_height": ("Front rail height", 0, 1200, 10, 1, "mm"),
    "headboard_height": ("Headboard above the bed", 0, 1500, 10, 1, "mm"),
    "top_back_overhang": ("Past the back", 0, 150, 5, 1, "mm"),
    # November 2026: the bottom under the sides reaching past the carcass.
    "bottom_front_overhang": ("Past the front", 0, 150, 5, 1, "mm"),
    "bottom_left_overhang": ("Past the left side", 0, 150, 5, 1, "mm"),
    "bottom_right_overhang": ("Past the right side", 0, 150, 5, 1, "mm"),
}
# Stage F: the sizes shown and typed in the unit chosen (mm or inches); board thicknesses, gaps and slide lengths
# keep their millimetres (boards and fittings are sold by them).
LENGTH_KEYS = ("width", "height", "depth", "corner_width", "blind_width", "corner_filler", "plinth_height",
               "plinth_setback", "plinth_back_setback", "leg_inset", "leg_edge", "shelf_inset", "drawer_height", "frame_width", "filler_left", "filler_right", "filler_top",
               "worktop_overhang", "worktop_back_overhang", "worktop_end_overhang", "cutout_width", "cutout_depth",
               "cutout_position", "niche_bottom", "niche_split", "top_front_overhang", "top_left_overhang",
               "top_right_overhang", "top_back_overhang", "back_rail_height", "front_rail_height", "headboard_height",
               "bottom_front_overhang", "bottom_left_overhang", "bottom_right_overhang", "hinge_end")
# Stage F: the opening angles offered: Freeniture's own and those of the shipped hinge systems (105° Blum).
ANGLES = tuple(sorted(set(HINGE_ANGLES) | {a for s in suppliers.shipped("hinge").values() for a in s.angles}))
# Stage K: kitchen fields the form keeps as they are (set by the room and appliance step).
KITCHEN_KEPT = ("unit_type", "appliance", "appliance_size", "niche_appliances", "cutout_appliance",
                "duct_diameter",       # K+: the hood's duct comes from the appliance catalogue
                "bends", "kerf_width", "kerf_pitch", "kerf_skin",      # November 2026: set on "This part" of a side
                "splits", "fixed_shelves", "space_doors", "space_drawers")      # November 2026: set in the shelves-and-uprights window
NICHE_FRONT_TEXTS = {"open": "Open: the appliance's own front shows", "door": "Behind a door (built-in fridge)"}
CUTOUT_TEXTS = {"none": "No cut-out", "sink": "Sink", "hob": "Hob"}
RUN_WALLS = {"this": "Along this wall", "other": "Along the other wall of the corner"}
OVERLAY_TEXTS = {"full": "Full overlay (covers the sides)", "half": "Half overlay (covers half the side)",
                 "inset": "Inset (inside the carcass)"}
HANDLE_POSITION_TEXTS = {"top": "▲ Top", "centre": "● Centre", "bottom": "▼ Bottom", "auto": "By the rule"}
HANDLE_TEXTS = {"bar": "Bar handle (two holes)", "knob": "Knob (one hole)",
                "profile": "Edge profile (aluminium, no holes)", "push": "Push to open (no handle)",
                "gola": "Gola channel profile (handleless)"}
CORNER_TEXTS = {"none": "Straight cabinet", "l_shape": "L-shaped corner (two arms, bi-fold doors)",
                "blind": "Blind corner (part hidden behind the other run)"}
# November 2026: the top and the bottom by pictures, in this order (their words are the tooltips).
TOP_MOUNT_TEXTS = {"inside": "Top between the sides", "over_left": "Top over the left side only",
                   "over_right": "Top over the right side only", "over": "Top over the sides"}
BOTTOM_MOUNT_TEXTS = {"inside": "Bottom between the sides", "under_left": "Bottom under the left side only",
                      "under_right": "Bottom under the right side only", "under": "Bottom under the sides"}
TOP_OVER_LEFT, TOP_OVER_RIGHT = ("over", "over_left"), ("over", "over_right")
BOTTOM_UNDER_LEFT, BOTTOM_UNDER_RIGHT = ("under", "under_left"), ("under", "under_right")
# November 2026: the back in pieces for packing.
BACK_SPLIT_TEXTS = {"none": "Not split", "count": "Into equal pieces", "every": "Every so many mm", "bays": "At the partitions",
                    "sizes": "Pieces I give"}
BACK_SPLIT_AXIS_TEXTS = {"width": "Pieces side by side", "height": "Pieces one above the other"}
BACK_TEXTS = {"surface": "Nailed on (overlay)", "groove": "In a groove (set in from the back)",
              "rabbet": "In a rabbet (flush with the back)", "none": "Open (no back, a rail at the top)",
              "bare": "No back (no rail either)"}
# November 2026: "bare" is a choice of the form only: the cabinet gets back_type "none" and no back rail.
BACK_CHOICES = (*BACK_TYPES, "bare")
# November 2026: X and Y are the carcass's back left corner (cabinets with the same Y have their backs in line).
POSITIONS = {"x": "Back left corner, X", "y": "Back left corner, Y", "z": "Height above the floor (Z)"}
MATERIALS = {"material": "Carcass material", "back_material": "Back and drawer bottom",
             "front_material": "Door and drawer front material"}
# October 2026: each material with the thickness it is cut in (the stock is looked up for both).
MATERIAL_THICKNESS = {"material": "panel_thickness", "back_material": "back_thickness",
                      "front_material": "front_thickness", "worktop_material": "worktop_thickness"}
TOGGLES = {"filler_left": "Filler strip to the wall on the left", "filler_right": "Filler strip to the wall on the right",
           "filler_top": "Filler strip up to the ceiling", "worktop": "Worktop on top (covers the whole base run)",
           "end_panel_left": "Decor end panel on the left (a visible end)",
           "end_panel_right": "Decor end panel on the right (a visible end)",
           "end_panel_back": "Decor panel over the back (island, peninsula)",
           "end_panel_own": "Decor panels in a thickness of their own"}     # November 2026

HELP = {
    "preset": "Ready-made cabinet types. Pick one: the values fill the form at once and you can change anything. The "
              "FreeCAD model only changes when you press '＋ Add cabinet' or '✓ Apply changes'.",
    "label": "The name of the cabinet. It appears with this name in the cut list and the reports.",
    "corner_type": "Straight: an ordinary cabinet. L-shaped corner: fills the corner with two arms, one along each "
                   "wall, closed by two doors hinged together (bi-fold). Blind corner: a straight cabinet whose one "
                   "end hides behind the cabinets of the other wall; a blind panel closes that part.",
    "corner_side": "Which end of this cabinet is in the corner. With the corner on the right, new cabinets are "
                   "placed along the other wall after this one.",
    "corner_width": "L-shaped corner: length of the arm along the other wall, measured from the wall behind this "
                    "cabinet. The width above is the arm along this wall.",
    "blind_width": "Blind corner: from the outside of this cabinet to the door fronts of the cabinets standing in "
                   "front of it (their depth + door thickness, e.g. 560 + 18 = 578 mm). A blind panel covers it.",
    "corner_filler": "Blind corner: a strip standing in the front line of the other run so that its doors and this "
                     "door do not hit each other's handles. 50 mm is usual; 0 = none.",
    "width": "Outside size from left to right. The doors are inside this width.",
    "height": "Total height from the floor to the top of the cabinet (plinth included).",
    "depth": "Carcass size from front to back, back panel included. The door thickness is added in front of it.",
    "shelf_count": "Number of shelves inside the cabinet. They are placed with equal spacing. With partitions, "
                   "this many shelves go in every bay.",
    "partition_count": "Vertical boards that split the inside into bays, e.g. a wardrobe with a hanging side and a "
                       "shelf side. Every bay gets the same doors and drawers; shelves can differ per bay.",
    "bay_mode": "Equal: all bays are the same width. Set the widths: type the clear width of each bay from the "
                "left; the last bay takes what is left.",
    "bay_widths": "Clear inside width of each bay from the left, between the boards. The last bay is not typed: it "
                  "takes the rest of the width.",
    "shelf_mode": "Same in every bay: the number of shelves above goes into each bay. Different per bay: type the "
                  "number of shelves of each bay from the left.",
    "bay_shelves": "Number of shelves in each bay, from the left.",
    "shelf_spacing": "Equal spacing: the shelves share the height evenly. Gaps of my own: give the gaps between the "
                     "shelves from the bottom; a gap left at 0 is an equal share of the rest, and any gap can be split "
                     "into equal gaps (÷).",
    "shelf_layouts": "The gaps of the bay from the bottom (the top one first in the list, as they stand). 0 = an equal "
                     "share of what the others leave; ÷ splits a gap into equal gaps. Click a gap in the picture to "
                     "edit it, or type the layout: 300 = = 600/2.",
    "back_type": "Nailed on (overlay): the back is nailed onto the back edges (simple, the standard of every "
                 "workshop). In a groove: the "
                 "back sits in a milled groove set in from the rear edge; neat and square, the groove is in the "
                 "drilling plan. In a rabbet: the back sits in a rabbet along the rear inner edges, flush with the "
                 "rear. Open: no back, for open shelving; a rail at the top keeps it square and fixes it to the wall. No "
                 "back: neither a back nor a rail (a cabinet fixed in a niche or to another one).",
    "back_groove_setback": "From the rear edge of the sides, the bottom and the top to the back face of the back "
                           "(the room behind it, for a wall that is not straight).",
    "back_groove_depth": "How deep the groove goes into the sides, the bottom and the top; at least 6 mm of board "
                         "stays beside it.",
    "back_rabbet_depth": "How deep the rabbet goes into the sides, the bottom and the top: at most 60 % of the "
                         "board's thickness.",
    "top_overhang": "Let the top reach past the front and the sides, each by its own distance (a table-like top). "
                    "The fronts stop under it; a cabinet standing against it moves to make room.",
    "top_front_overhang": "How far the top reaches past the carcass front; the doors and drawer fronts then stop "
                          "under it.",
    "top_left_overhang": "How far the top reaches past the left side; a cabinet against it moves to make room.",
    "top_right_overhang": "How far the top reaches past the right side; a cabinet against it moves to make room.",
    "bottom_mount": "Between the sides: the sides reach down past the bottom. Under the sides: the sides stand on the "
                    "bottom, whose front and ends show (edge banded); it needs legs or no plinth.",
    "bottom_overhang": "Let the bottom reach past the front and the sides, each by its own distance (a plinth-like "
                       "base board). The fronts start over it; the doors keep to the sides and the partitions.",
    "bottom_front_overhang": "How far the bottom reaches past the carcass front; the doors and drawer fronts then "
                             "start over it, and drawers split equally stay equal.",
    "bottom_left_overhang": "How far the bottom reaches past the left side; a cabinet against it moves to make room.",
    "bottom_right_overhang": "How far the bottom reaches past the right side; a cabinet against it moves to make room.",
    "plinth": "Raise the cabinet off the floor: on a plinth (kick board), on adjustable legs or on small levelling "
              "feet. Kitchen base cabinets usually stand 100 mm high.",
    "base_type": "Plinth: a board set back under the front, the sides reach the floor. Legs: adjustable plastic "
                 "legs screwed under the bottom (60–250 mm); a clip-on kick board can hide them. Levelling feet: "
                 "small screw-in feet (8–40 mm) for furniture standing on the floor.",
    "plinth_height": "Height from the floor to the underside of the cabinet bottom.",
    "base_kind": "What the cabinet stands on. Plinth: a board set back under the front, the sides reach the floor. "
                 "Legs: the whole cabinet stands on legs (hidden kitchen legs, furniture legs, glides). Legs behind a "
                 "plinth: hidden adjustable legs with a plinth clipped on them, as wide as the cabinet.",
    "plinth_back": "A second plinth at the back (an island, a cabinet seen from behind, or for strength).",
    "plinth_back_setback": "How far the back plinth stands in from the back of the carcass.",
    "plinth_supports": "Boards standing between the front and the back plinth under a wide cabinet, so the bottom "
                       "does not sag. One stands in the middle.",
    "support_mode": "Equally spaced (one in the middle), or each at the distance you give.",
    "plinth_support_positions": "The centre of each support from the left outer side of the cabinet.",
    "leg_model": "The legs: hidden adjustable kitchen legs, adjustable metal legs, levelling feet, plastic glides "
                 "(4–7 mm, under the sides) or furniture legs that show. Point at a picture for its description.",
    "leg_top": "The leg's diameter (or side) at the top, under the cabinet.",
    "leg_bottom": "The leg's diameter (or side) at the floor; smaller than at the top for a tapered leg.",
    "leg_colour": "The colour of the legs: wood, paint or metal, as the model comes.",
    "leg_accent": "The colour of the metal tip of a solid wood leg.",
    "leg_inset_toggle": "The legs stand where the model's rule puts them (hidden legs a little in, furniture legs at "
                        "the corners). Tick to give your own distance.",
    "leg_inset": "From the outer sides of the cabinet to the centres of the legs.",
    "leg_edge": "From the front and from the back of the cabinet to the centres of the legs. Behind a plinth the "
                "legs stand right behind it: its setback moves them.",
    "leg_rods": "A hairpin leg of two bent rods, or of three or four rods meeting in a round foot.",
    "plinth_setback": "How far the plinth board sits behind the front of the cabinet (toe space).",
    "gap_doors": "The cabinet from the front: every gap between the shelves is a box. Click one (Ctrl+click more) "
                 "and add a door over them, a door on each, or merge, split and remove doors. A door can sit inside "
                 "the opening or over the edges, and hang on any edge with a board behind it: a side or partition, or "
                 "a fixed shelf, the top or the bottom (a flap). The hinge is chosen for you: straight arm over the "
                 "carcass edge, half crank over a shared board, inset crank inside.",
    "drawer_shelves": "A shelf with a drawer below and above it is no shelf any more. Keep it as a fixed board: it is "
                      "jointed like the carcass (no shelf pins) and stiffens the cabinet. Or leave it out: the drawers "
                      "keep their places and sizes.",
    "gap_drawer_front": "Inside the opening: the front sits between the sides and the shelves. Over the carcass "
                        "edges: it covers the sides, as wide as the cabinet (or its bay), like an overlay drawer. "
                        "Behind doors a front always stays inside. One drawer differently: click its front.",
    "gap_drawer_depth": "The slide length of the drawers between the shelves (their depth); the longest that fits, or "
                        "a shorter one.",
    "drawer_bottom": "How the drawer bottoms are held: nailed (stapled) under the walls, in a groove of the walls "
                     "(10 mm up) or in a rabbet at their lower edge. The grooves are milled with the CNC programs.",
    "shelf_inset_toggle": "Set every shelf back from the front of the cabinet. Without it the shelves are flush with "
                          "the front edges of the sides. One shelf or one partition can be set back on its own: click "
                          "it and open 'This part'.",
    "shelf_inset": "How far the front edge of every shelf stands back from the front of the cabinet (5 mm steps; any "
                   "value can be typed). The shelf pins move back with the shelves.",
    "top_mount": "Over the sides: the top lies on the top edges of the sides; its front and its ends show (edge "
                 "banded). Between the sides: the sides reach up past it and their top edges show (edge "
                 "banded, unless a worktop covers them).",
    "door_count": "Number of doors covering the front. Use 2 doors on cabinets wider than 600 mm. With "
                  "partitions this is the number of doors in every bay (0, 1 or 2).",
    "corner_doors": "Open: no doors. Bi-fold: one door on each arm, hinged together; you pull the second door and "
                    "both fold open.",
    "hinge_side": "The side with the hinges on a single door. The door swings open on this side.",
    "door_overlay": "How the doors and drawer fronts sit on the carcass. Full overlay: they cover the side edges "
                    "(most kitchens). Half overlay: they cover half of the edge, for two cabinets sharing a side. "
                    "Inset: they sit inside the carcass, flush with its front; shelves and drawers move back.",
    "door_style": "Slab: one flat board. Framed (shaker): two stiles and two rails around a thinner centre panel, "
                  "butt jointed on dowels or mitred (Frame joint).",
    "frame_width": "Width of the stiles (sides) and rails (top and bottom) of a framed door. 50–70 mm is usual; "
                   "the hinge cups are drilled into the stile.",
    "frame_joint": "How the stiles and rails meet. Butt: the rails between the full-height stiles, on two dowels at "
                   "each end. Mitred: all four full length, cut at 45° in the corners and glued. One door differently: "
                   "click it and use This part.",
    "frame_panel_thickness": "Thickness of the centre panel in the frame grooves; it must be thinner than the "
                             "frame (usually 6 mm MDF or plywood).",
    "hinge_end": "Where the first and last hinge sit: the cup centre from the door's top and bottom ends (100 mm is "
                 "usual). A hinge at the height of a shelf moves off it; when it cannot, the form warns and Quick "
                 "fix offers distances and shelf counts that clear every hinge.",
    "hinge_angle": "How far the doors open. 110° is standard. 95° hinges suit thick or framed doors; 165° (wide "
                   "angle) lets the door open fully, e.g. for pull-outs inside. The angle sets how far the cup is "
                   "drilled from the door edge.",
    "handle_position": "Where every handle of this cabinet goes on its front: at the top, in the centre or at the "
                       "bottom; by the rule a base door's handle is at the top, a wall door's at the bottom and a tall "
                       "door's 1 m from the floor. Click one handle in 3D to align it alone, change its hole spacing "
                       "or its distance from the edges.",
    "handle_type": "Bar handle: two screw holes. Knob: one hole. Edge profile: an aluminium pull on the top edge "
                   "of every front, no holes, the fronts become a little lower. Push to open: no handles; a latch "
                   "opens the door when you press it. Gola: an aluminium channel profile in notches of the sides; "
                   "every front stands 30 mm lower for the fingers (straight base and tall units with overlay "
                   "fronts).",
    "drawer_count": "Number of drawers. 0 means no drawers. With partitions, this many drawers go in every bay.",
    "drawer_mode": "Split the front equally: the whole front becomes drawers (like a nightstand). Fixed height: the "
                   "drawers sit in one zone, the rest can have shelves and doors. Each drawer its own: every drawer's "
                   "front height (a shallow one for cutlery, deep ones below).",
    "drawer_height": "Front height of each drawer, including the gap.",
    "drawer_position": "Whether the drawer zone is at the bottom or the top of the cabinet. On kitchen base cabinets "
                       "the drawer is usually on top.",
    "slide_auto": "When on, the longest standard slide (250–600 mm) that fits the depth is chosen.",
    "drawer_slide_length": "Drawer slide length; at least 10 mm shorter than the inside depth of the carcass.",
    "panel_thickness": "Board thickness of the sides, bottom, top and shelves (usually 18 mm).",
    "back_thickness": "Thickness of the back panel (usually 8 mm MDF).",
    "front_thickness": "Thickness of the doors and drawer fronts (usually 18 mm).",
    "front_gap": "Gap between doors and at the edges. 2–3 mm is recommended.",
    "front_design": "Milled into every flat door and drawer front by the CNC (painted or foiled MDF): a shaker look "
                    "(a 4 mm pocket inside a 70 mm border), vertical grooves every 100 mm, or a finger grip routed "
                    "along the top edge on the back instead of a handle.",
    "door_system": "Hinged doors open outwards on cup hinges. Sliding doors run on a double track between the sides: "
                   "2 to 4 doors over the whole front, in the front and the rear channel by turns; they need no room "
                   "to swing open (a narrow room, a wardrobe), but the track takes about 80 mm of the depth.",
    "sliding_system": "Choose your system: a maker's series sizes the doors by its own document (its height and "
                      "width formula, overlap, side gaps) and drills its fittings' holes and grooves; the list says "
                      "what a document does not give. Freeniture's generic bottom-running and top-hung systems are not "
                      "a maker's: check their door sizes against your catalogue before cutting. A greyed series is "
                      "known but not built yet (doors in front of the carcass, coplanar, aluminium frames).",
    "sliding_overlap": "Where two doors meet, each covers the other by this much (the system's catalogue gives it; "
                       "usually 20–40 mm). Every door is wider by its share of the overlaps.",
    "sliding_pull": "Sliding doors take flush pulls: a round cup pressed into a Ø50 hole, at about 1 m from the floor "
                    "beside the edge you pull the door by. A bar handle on a rear door would hit the front door. "
                    "Choose none for doors with an aluminium edge profile or a routed grip of their own.",
    "sliding_soft_close": "Dampers that slow the door down and draw it closed at both ends of its run.",
    "drawer_box_thickness": "Board thickness of the drawer box sides, front and back (usually 16 mm).",
    "material": "Material of the carcass and shelves. If it is not in the list, type its name.",
    "back_material": "Material of the back panel and the drawer bottoms.",
    "front_material": "Material of the doors and drawer fronts.",
    "filler_left": "A strip in the line of the doors that closes the gap between the cabinet and a wall (or lets a "
                   "door open past a wall). It is cut wider and scribed to the wall on site.",
    "filler_right": "Same as on the left, for a wall on the right.",
    "filler_top": "A strip above the cabinet up to the ceiling, across the cabinet and its side fillers.",
    "worktop": "One worktop covers every touching base cabinet that has this option, also around a corner. It "
               "appears in the 3D model, the cut list and the cost; it is only offered for cabinets on the floor.",
    "worktop_thickness": "Worktop thickness, usually 38 mm (laminate) or 20–30 mm (stone, solid wood).",
    "worktop_overhang": "How far the worktop sticks out in front of the doors (usually 20 mm).",
    "end_panel_left": "Where a run ends and its side shows, a decor panel in the door material closes it from the "
                      "floor to the top, flush with the doors (it hides the plinth too). It is a cut-list part, "
                      "screwed on from inside.",
    "end_panel_right": "The same on the right-hand side.",
    "end_panel_back": "The back of an island or a peninsula shows: a decor panel in the door material covers it.",
    "end_panel_own": "Without it the decor panels are as thick as the doors. Tick it for thicker (or thinner) "
                     "panels: the cabinet stays where it is, the panel grows outwards and the worktop follows it.",
    "end_panel_thickness": "Thickness of the decor end and back panels (the doors keep theirs); their screws from "
                           "inside stay short of the visible face.",
    "worktop_back_overhang": "On the seating side of an island or a peninsula the worktop reaches beyond the back: "
                             "about 300 mm for bar stools; over 300 mm it needs support brackets.",
    "worktop_end_overhang": "How far the worktop reaches beyond a decor end panel (0 = flush; about 300 mm for a "
                            "seat at the end).",
    "worktop_material": "Material of the worktop; the sheet plan uses its slab size from the material list.",
    "cutout": "Cut a hole in the worktop over this cabinet for a sink or a hob. A long worktop is never joined "
              "next to a cut-out.",
    "cutout_size": "Common cut-out sizes (width × depth); only the ones that fit this cabinet are listed. Check them "
                   "against the template that comes with the sink or hob, or choose 'Other size'.",
    "cutout_shape": "The shape of the hole: a rectangle, round (a circle as deep as it is wide, for a round sink) or "
                    "an ellipse (width × depth). The distances to the worktop edges and joints are measured to the "
                    "box round it.",
    "cutout_width": "Width of the cut-out along the run; it stays between the cabinet sides.",
    "cutout_depth": "Depth of the cut-out from front to back; it is centred in the worktop depth and keeps at "
                    "least 50 mm of worktop in front and behind.",
    "cutout_centred": "When on, the cut-out sits in the middle of the cabinet.",
    "cutout_position": "Distance from the cabinet's left side to the middle of the cut-out.",
    "drawer_bays": "Tick the bays that get the drawers; the other bays keep their shelves and doors.",
    "corner_cleats": "A strip of board under the back corner of every L shelf, along the second back, so the "
                     "corner of the shelf does not sag.",
    "run_wall": "Along this wall: the new cabinet goes to the right of the run. Along the other wall: it goes on "
                "the wall of the corner cabinet with its corner on the left, from the corner towards the room.",
    "auto_position": "When on, a new cabinet is placed right next to the cabinets at the same height, its back on "
                     "the line of their backs; after a corner cabinet it continues along the other wall.",
    "x": "Where the cabinet's back left corner is along the project (X): its left edge.",
    "y": "Where the cabinet's back left corner is across the project (Y): its back. Cabinets with the same Y have their "
         "backs in line, so a wall cabinet's back stands on the base cabinets' whatever their depths.",
    "z": "Height of the cabinet's bottom above the floor. For wall cabinets for example 1450 mm.",
    "rotation": "Rotation of the cabinet seen from above (for corners and opposite walls).",
    "unit_info": "This unit holds an appliance. Its niche or slot follows the appliance; the program keeps the "
                 "sizes the appliance needs.",
    "appliance_front": "A fully integrated appliance (e.g. a dishwasher) gets a decor front panel like the doors "
                       "and the plinth in front of it; both are in the cut list. No hinges: the panel is screwed to "
                       "the appliance's door.",
    "niche_heights": "Clear height of each appliance niche from the bottom up (e.g. 600 for an oven, 380 for a "
                     "microwave above it).",
    "niche_bottom": "Height from the underside of the cabinet to the board the appliance stands on.",
    "niche_front": "Open: an oven or a microwave shows its own front. Behind a door: a built-in fridge is covered by "
                   "a cabinet door fixed to the fridge's door.",
    "niche_two_doors": "A fridge-freezer has two doors: a lower and an upper one.",
    "niche_split": "Height of the lower door of a fridge-freezer, from the bottom of the niche door zone.",
    "wall": "The wall of the room the cabinet stands against. Automatic: the wall where the run continues.",
    "wall_offset": "Distance from the start of the wall (on your left when you face it) to the cabinet's left edge.",
    "dowel_size": "The dowels' diameter and length: 8×30 or 8×35 for 16–18 mm boards, 8×40 or 10× for thicker or "
                  "heavier carcasses. The holes take the size (the face hole about a third of the dowel, the edge "
                  "hole the rest).",
    "minifix_size": "The cam lock: Minifix 15 with the long bolt (housing 34 mm from the edge), with the short bolt "
                    "(24 mm) for narrow boards, or Minifix 12 for boards from 12 mm.",
    "body": "What you are making. A cabinet is a box. A table, a desk or a bench is a top on two sides (or on legs "
            "under aprons) with no bottom, no doors and no drawers; its back and front rails stiffen it. A bed has no "
            "top: the mattress lies on the bottom between the sides, a headboard stands behind it.",
    "back_rail_height": "The rail at the top back of an open back (a desk's modesty panel). 0: none (a coffee table "
                        "open at the back).",
    "front_rail_height": "A table's or a bench's rail under the top at the front (an apron), a bed's footboard. 0: none.",
    "headboard_height": "How far the headboard rises above the bed; it stands on the floor across the whole width. "
                        "0: a back rail instead.",
    "top_back_overhang": "How far a table's top reaches past the back.",
    "angle_type": "The two-part angle connector: each part is screwed to its board with two screws and the bolt in "
                  "the middle pulls them together. Plastic or zamak (metal): their screws sit in slightly different "
                  "places, the holes follow the one chosen.",
    "connector": "How the sides, bottom and top are joined. Minifix + dowel can be taken apart and is the most "
                 "common; confirmat is quick and strong but the screw head shows on the side; dowel + glue is "
                 "permanent; pocket screws join from a hidden face with angled holes; Lamello Cabineo is pressed "
                 "into a pocket in the board's face and screwed into the other board (no edge holes).",
    "cabineo_type": "Cabineo 8: an 8 mm screw, the other board from 9 mm. Cabineo 12: a 12 mm screw, from 13 mm, the "
                    "strongest. Cabineo 8 M6: a metric screw into a brass insert, for taking apart often (boards 14–25 "
                    "mm). Cabineo X: an open housing with the 8 or 12 mm screw.",
    "cabineo_colour": "The colour of the Cabineo housing and of its cover caps.",
    "shelf_support": "What carries the shelves. Pins: they rest on Ø5 pins and can be moved. Rafix connectors: a "
                     "housing under the shelf locks onto a bolt in the side; held fast, still movable by 32 mm. "
                     "Hidden supports: steel rods in the side and the shelf end, nothing shows. Fixed: joined to the "
                     "sides like the carcass, the stiffest. The holes go into the drilling plan and the CNC files.",
    "handle_model": "The handle of the doors (and of the drawers when they have the same): pick it by its picture. "
                    "A bar handle has two holes, a knob one; the holes are drilled as before, the model and its "
                    "colour go into the 3D view, the render and the hardware list.",
    "handle_finish": "The handle's colour or finish; each model comes in its own.",
    "drawer_handles": "The drawer fronts take the doors' handle, or a handle of their own: another model, hole "
                      "spacing, place and colour.",
    "drawer_handle_model": "The drawer fronts' own handle: pick it by its picture.",
    "drawer_handle_spacing": "Distance between the two screw holes of the drawers' bar handle.",
    "drawer_handle_position": "Where the handle goes on each drawer front: at the top, in the centre or at the "
                              "bottom; by the rule in the middle of a low front and near the top of a high one.",
    "drawer_handle_finish": "The colour of the drawers' handle.",
    "shelf_pin_steps": "How many extra pin holes, 32 mm apart, are drilled below and above each shelf, to adjust "
                       "the shelf later.",
    "shelf_pin_line": "Around each shelf: a few holes above and below every shelf. The whole height: rows every 32 mm "
                      "from the bottom to the top of every bay (a full 32 mm system), so a shelf can go anywhere; "
                      "each shelf keeps its own holes.",
    "pin_line_bottom": "Full rows: the first hole's centre above the inner face of the bottom (or of the board the "
                       "shelves stand over).",
    "pin_line_top": "Full rows: the last hole's centre at least this far below the top; the rows stop at the last "
                    "32 mm step that fits.",
    "handle_spacing": "Distance between the two screw holes of the bar handle (printed on the pack). Doors and "
                      "drawer fronts are drilled accordingly.",
    "model_holes": "When on, every hole is also cut into the 3D FreeCAD model and goes into the STEP file. When off, "
                   "the holes are only in the drilling plan, the reports and the CNC files.",
    "hinge_system": "Whose hinges you use. Freeniture standard: a common Ø35 hinge, drilled the usual way. A maker's "
                    "system (Blum, Hettich, Grass, Samet or your own): the cups, dowels and plate holes are drilled "
                    "as its catalogue says and the hardware list shows its article numbers. Add your supplier with "
                    "'Catalogues and units'.",
    "runner_system": "Whose drawer runners you use. Freeniture standard: a ball-bearing slide on the sides. A maker's "
                     "system: the drawer boxes get the sizes its catalogue asks for (concealed runners: narrower box, "
                     "shorter, the bottom raised), the holes and the article numbers follow. A metal drawer box "
                     "(Samet Smartbox): metal sides with the runners in them; only the bottom and the back are cut.",
    "box_height": "How high the metal sides are: without gallery rails, or with one or two gallery rails above them "
                  "(the back is higher too). A drawer too low for it gets the highest that fits.",
    "box_load": "What each drawer carries: the heavier runners have more screws and come from 450 mm long.",
    "box_colour": "The colour of the metal sides (in the article numbers and the 3D model).",
}
BOX_HEIGHT_TEXTS = {"none": "Without gallery rails", "single": "Single gallery rail", "double": "Double gallery rails"}
BOX_COLOUR_TEXTS = {"white": "White", "grey": "Grey"}
BOX_LOADS = (40, 65)
DEFAULT_HELP = "ⓘ Click or point at a field; what it does is explained here."


def _mm(value: float) -> str:
    return i18n.number(value)


def DOOR_MAP_HINT() -> str:  # noqa: N802 - a text, translated when it is shown
    return tr("Click a gap to select it, Ctrl+click to add or take out one more, Shift+click to select the rectangle up "
              "to it (a whole row or column); then add one door over them, a door on each, or merge, split or remove "
              "doors. With the number of doors at 0 every bay is on the map.")


def GAP_MAP_HINT() -> str:  # noqa: N802 - a text, translated when it is shown
    return tr("Choose what a click puts in, then click a gap between the shelves; click it again to take it out. Behind "
              "doors a drawer stands back from them and has no handle; a hanging rail hangs 45 mm under the board "
              "above; pull-outs come in the catalogue size that fits the bay.")


class CabinetForm(QWidget):
    changed = Signal()
    section_opened = Signal(object)
    hole_templates_requested = Signal()     # October 2026: "Templates…" beside the hole template
    connectors_requested = Signal()         # October 2026: "Connectors…" beside the own connector

    def __init__(self, material_names: list[str]):
        super().__init__()
        self.inputs: dict[str, NumberBox] = {}
        self.fields: dict[str, NumberField] = {}
        self.choices: dict[str, Segmented] = {}
        self.material_inputs: dict[str, NoWheelCombo] = {}
        self.position_inputs: dict[str, NumberBox] = {}
        self.toggles: dict[str, QCheckBox] = {}
        self._help_of: dict[QObject, str] = {}
        self._rows: dict[str, tuple[QFormLayout, QWidget]] = {}
        self._row_state: dict[str, bool] = {}
        self._last_drawer_count = 0
        self._loading = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 4, 0)
        layout.setSpacing(3)
        self.sections: list[Section] = []

        form = self._section(layout, tr("Cabinet type and name"), True)
        self.preset_selector = NoWheelCombo()
        self._fill_presets()
        # November 2026: the list is chosen through a menu, a submenu per group; the combo stays the list (hidden).
        self.preset_button = CascadeMenu(self.preset_selector, tr("Choose a template…"))
        self.preset_selector.setVisible(False)
        self.apply_preset_button = QPushButton(tr("Use this template"))
        self.apply_preset_button.setMinimumHeight(34)
        row = QWidget()
        row_layout = QVBoxLayout(row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.setSpacing(4)
        row_layout.addWidget(self.preset_selector)
        row_layout.addWidget(self.preset_button)
        row_layout.addWidget(self.apply_preset_button)
        self._add_row(form, tr("Template"), row, "preset", [self.preset_button, self.apply_preset_button])
        self.label_input = QLineEdit()
        self.label_input.setMaxLength(80)
        self.label_input.setMinimumHeight(34)
        self.label_input.setPlaceholderText(tr("e.g. Kitchen base cabinet 1"))
        self._add_row(form, tr("Cabinet name"), self.label_input, "label")
        self.unit_note = hint_label("")
        self._add_row(form, "", self.unit_note, "unit_info")
        self.appliance_front = QCheckBox(tr("Decor front panel (fully integrated appliance)"))
        self._add_row(form, "", self.appliance_front, "appliance_front")
        self._kitchen: dict[str, Any] = {}
        self._niche_count = 0
        self._overrides: tuple = ()     # stage O1: the part exceptions travel with the cabinet, unseen by the steps
        self._gap_doors: tuple = ()     # the door map: doors over gaps between the shelves (Cabinet.gap_doors)
        self.ask_sliding = None         # a test's answer to "Switch to sliding doors?" (None: the dialog asks)
        self._systems: dict[str, list] = {}
        self._loaded_systems: dict[str, Any] = {}
        self._gap_drawers: tuple = ()   # drawers in the gaps between the shelves, chosen on the gap map
        self._gap_fittings: tuple = ()  # October 2026: rails, baskets, trouser racks in the gaps ("code:kind")

        form = self._section(layout, tr("Outside dimensions"), False)
        body = self._tiles("body", tuple((key, tr(BODY_NAMES[key])) for key in BODY_TYPES), 3)   # a cabinet, a table, a bed
        self.choices["body"] = body
        self._add_row(form, tr("What it is"), body, "body", body.buttons())
        shape = self._tiles("corner_type", tuple((key, tr(CORNER_TEXTS[key])) for key in CORNER_TYPES), 3)
        self.choices["corner_type"] = shape
        self._add_row(form, tr("Shape"), shape, "corner_type", shape.buttons())
        corner_side = self._tiles("corner_side", (("left", tr("Corner on the left")),
                                                  ("right", tr("Corner on the right"))), 2, compact=True)
        self.choices["corner_side"] = corner_side
        self._add_row(form, tr("Corner"), corner_side, "corner_side", corner_side.buttons())
        corner_fitting = self._tiles("corner_fitting", (       # October 2026: a carousel or a pull-out corner system
            ("none", tr("No corner fitting (shelves)")), ("carousel", tr("Corner carousel (3/4)")),
            ("magic", tr("Pull-out corner system"))), 3)
        self.choices["corner_fitting"] = corner_fitting
        self._add_row(form, tr("Corner fitting"), corner_fitting, "corner_fitting", corner_fitting.buttons())
        # November 2026: height first, then width and depth, each with a small picture of what it measures.
        for key in ("height", "width", "depth", "corner_width", "blind_width", "corner_filler"):
            self._number(form, key)
        from .form_icons import size_icon
        for key in ("height", "width", "depth"):
            self.fields[key].set_icon(size_icon(key), tr(NUMBERS[key][0]))
        form.addRow(hint_label(tr("Width × Height × Depth; all values in inches (type 600 mm for millimetres).")
                               if units.imperial() else tr("Width × Height × Depth; all values in millimetres (mm).")))

        form = self._section(layout, tr("Shelves and uprights"), False)
        # November 2026: the shelves and uprights drawn small first; a click (or the button) opens the window.
        self.interior_button = QPushButton(tr("▦ Shelves and uprights…"))
        self.interior_button.setObjectName("primary")
        self.interior_button.clicked.connect(lambda: self.open_interior())
        self.interior_preview = self._preview(False)
        self._add_row(form, "", self.interior_preview, "interior_preview")
        self._add_row(form, "", self.interior_button, "interior_editor")
        self._number(form, "shelf_count")
        self._add_row(form, "", self._hinge_clash_row(), "hinge_clash_inside")    # November 2026
        # November 2026: what carries the shelves, with the shelves (Rafix and hidden supports beside the pins).
        support = self._tiles("shelf_support", tuple((key, tr(SHELF_SUPPORT_TEXTS[key])) for key in SHELF_SUPPORT_CHOICES), 4)
        self.choices["shelf_support"] = support
        self._add_row(form, tr("Shelves stand on"), support, "shelf_support", support.buttons())
        # November 2026: pin holes around each shelf, or rows the whole height of the sides (a full 32 mm system).
        pin_line = self._tiles("shelf_pin_line", (("shelves", tr("Around each shelf")),
                                                  ("full", tr("The whole height (32 mm system)"))), 2, compact=True)
        self.choices["shelf_pin_line"] = pin_line
        self._add_row(form, tr("Pin holes"), pin_line, "shelf_pin_line", pin_line.buttons())
        self._number(form, "shelf_pin_steps")
        self._number(form, "pin_line_bottom")
        self._number(form, "pin_line_top")
        self.shelf_support_note = hint_label("")
        self._add_row(form, "", self.shelf_support_note, "shelf_support_note")
        self._number(form, "partition_count")
        self.bay_mode = Segmented()
        self.bay_mode.addItem(tr("Equal bays"), "equal")
        self.bay_mode.addItem(tr("Set the widths"), "given")
        self._add_row(form, tr("Bay widths"), self.bay_mode, "bay_mode", self.bay_mode.buttons())
        self.bay_widths = NumberRow(MIN_BAY_WIDTH, 3000, 10, 1, length=True)
        self._add_row(form, units.header(tr("Clear width of each bay (mm)")), self.bay_widths, "bay_widths",
                      self.bay_widths.boxes)
        self.bay_note = Note()
        form.addRow(self.bay_note)
        self.shelf_mode = Segmented(vertical=True)
        self.shelf_mode.addItem(tr("Same in every bay"), "same")
        self.shelf_mode.addItem(tr("Different per bay"), "different")
        self._add_row(form, tr("Shelves per bay"), self.shelf_mode, "shelf_mode", self.shelf_mode.buttons())
        self.bay_shelves = NumberRow(0, 30, 1, 0)
        self._add_row(form, tr("Shelves in each bay"), self.bay_shelves, "bay_shelves", self.bay_shelves.boxes)
        # November 2026: the shelves at equal spacing or at the gaps the user gives (a gap split equally too).
        self.shelf_spacing = Segmented(vertical=True)
        self.shelf_spacing.addItem(tr("Equal spacing"), "equal")
        self.shelf_spacing.addItem(tr("Gaps of my own"), "layout")
        self._add_row(form, tr("Shelf spacing"), self.shelf_spacing, "shelf_spacing", self.shelf_spacing.buttons())
        self.shelf_layouts = ShelfLayoutEditor()
        self._add_row(form, tr("Gaps (from the bottom)"), self.shelf_layouts, "shelf_layouts", self.shelf_layouts.boxes)
        self.corner_cleats = QCheckBox(tr("Cleat under the back corner of each shelf"))
        self._add_row(form, "", self.corner_cleats, "corner_cleats")
        self.shelf_inset_toggle = QCheckBox(tr("Shelves set back from the front"))
        self._add_row(form, "", self.shelf_inset_toggle, "shelf_inset_toggle")
        self._number(form, "shelf_inset")
        self.niche_heights = NumberRow(MIN_NICHE, 2500, 10, 1, slots=2, length=True)
        self._add_row(form, units.header(tr("Niche heights (mm)")), self.niche_heights, "niche_heights",
                      self.niche_heights.boxes)
        self._number(form, "niche_bottom")
        niche_front = self._tiles("niche_front", tuple((key, tr(NICHE_FRONT_TEXTS[key])) for key in NICHE_FRONTS), 2,
                                  compact=True)
        self.choices["niche_front"] = niche_front
        self._add_row(form, tr("Appliance front"), niche_front, "niche_front", niche_front.buttons())
        self.niche_two_doors = QCheckBox(tr("Two doors (fridge-freezer)"))
        self._add_row(form, "", self.niche_two_doors, "niche_two_doors")
        self._number(form, "niche_split")
        self.layout_note = Note()
        form.addRow(self.layout_note)

        form = self._section(layout, tr("Doors and drawers"), False)
        fronts_form = form
        # November 2026: the doors and drawers drawn over the spaces; the window puts them on and takes them off.
        self.fronts_button = QPushButton(tr("▦ Doors and drawers…"))
        self.fronts_button.setObjectName("primary")
        self.fronts_button.clicked.connect(lambda: self.open_interior(1))
        self.fronts_preview = self._preview(True)
        self._add_row(form, "", self.fronts_preview, "fronts_preview")
        self._add_row(form, "", self.fronts_button, "fronts_editor")
        self.fronts_note = Note()              # what the doors, drawers and fittings had to leave out
        self._add_row(form, "", self.fronts_note, "fronts_note")
        self._add_row(form, "", self._subhead(tr("Doors")), "doors_head")
        self._number(form, "door_count")
        # October 2026: hinged or sliding doors (a sliding wardrobe: domain/sliding.py).
        door_system = self._tiles("door_system", (("hinged", tr("Hinged")), ("sliding", tr("Sliding"))), 2)
        self.choices["door_system"] = door_system
        door_system.currentIndexChanged.connect(self._door_system_changed)
        self._add_row(form, tr("Doors"), door_system, "door_system", door_system.buttons())
        # November 2026: first how the doors are carried (the two kinds every maker builds), then whose system.
        self.sliding_carrier = self._tiles("sliding_carrier", (
            ("top", tr("Top-hung: the doors hang from rollers in the top track, a guide below")),
            ("bottom", tr("Bottom-running: the doors run on rollers on the bottom track, a guide above"))), 2)
        self.sliding_carrier.currentIndexChanged.connect(lambda _: self._sliding_carrier_chosen())
        self._add_row(form, tr("Track type"), self.sliding_carrier, "sliding_carrier", self.sliding_carrier.buttons())
        # A maker's system from the hardware library (its document's sizes and fittings), or Freeniture's generic one.
        self.sliding_choice = NoWheelCombo()
        self._add_row(form, tr("Track system"), self.sliding_choice, "sliding_system")
        self.sliding_facts = hint_label("")      # what the chosen system gives the doors, in one line
        self._add_row(form, "", self.sliding_facts, "sliding_facts")
        self._systems["sliding"] = []
        self._loaded_systems["sliding"] = None
        self._fill_sliding("")
        self._number(form, "sliding_overlap")
        pull = self._tiles("sliding_pull", (("flush", tr("Flush pull")), ("none", tr("None (own profile)"))), 2,
                           compact=True)
        self.choices["sliding_pull"] = pull
        self._add_row(form, tr("Pull"), pull, "sliding_pull", pull.buttons())
        self.sliding_soft_close = QCheckBox(tr("Soft close"))
        self._add_row(form, "", self.sliding_soft_close, "sliding_soft_close")
        self.sliding_note = Note()       # what the sliding cabinet is now, and what to look out for
        self._add_row(form, "", self.sliding_note, "sliding_note")
        self.door_map = DoorMap()
        self._add_row(form, tr("Door map"), self.door_map, "gap_doors")
        self.door_buttons: dict[str, QPushButton] = {}
        actions = QWidget()
        grid = QGridLayout(actions)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(4)
        for index, (key, text, tip) in enumerate((
                ("add", "＋ " + tr("part|Door"), tr("One door over the selected gaps (Ctrl+click several to merge them)")),
                ("each", tr("A door on each"), tr("A door on every selected gap")),
                ("merge", tr("Merge"), tr("One door instead of the selected doors of a row or a column")),
                ("remove", "✕ " + tr("Remove"), tr("Take the selected doors off")),
                ("split", tr("Split"), tr("A door on each gap of the selected door")),
                ("rows", tr("Split into rows"), tr("A door on each row of the selected door, across its bays")),
                ("columns", tr("Split into bays"), tr("A door in each bay of the selected door, over its gaps")))):
            button = QPushButton(text)
            button.setToolTip(tip)
            button.setMinimumHeight(32)
            button.clicked.connect(lambda _=False, k=key: self._door_map_action(k))
            self.door_buttons[key] = button
            grid.addWidget(button, index // 4, index % 4)
        self._add_row(form, "", actions, "gap_doors_buttons")
        self.door_fit = self._tiles("door_fit", (("overlay", tr("Over the carcass edges")),
                                                 ("inset", tr("Inside the opening (inset)"))), 2, compact=True)
        self.door_fit.currentIndexChanged.connect(lambda _i: self._door_setting("fit", self.door_fit.currentData()))
        self._add_row(form, tr("This door"), self.door_fit, "gap_door_fit", self.door_fit.buttons())
        self.door_leaves = self._tiles("door_leaves", ((1, tr("One door")), (2, tr(
            "Two doors meeting in the middle, hinged on the outer edges"))), 2, compact=True)
        self.door_leaves.currentIndexChanged.connect(lambda _i: self._door_pair(self.door_leaves.currentData() == 2))
        self._add_row(form, tr("Leaves"), self.door_leaves, "gap_door_leaves", self.door_leaves.buttons())
        self.door_hinge = self._tiles("door_hinge", (("left", tr("hinge|Left")), ("right", tr("hinge|Right")),
                                                     ("top", tr("hinge|Top")), ("bottom", tr("hinge|Bottom"))), 4,
                                      compact=True)
        self.door_hinge.currentIndexChanged.connect(
            lambda _i: self._door_setting("hinge_side", self.door_hinge.currentData()))
        self._add_row(form, tr("Its hinges"), self.door_hinge, "gap_door_hinge", self.door_hinge.buttons())
        self.door_map_note = InfoNote(DOOR_MAP_HINT(), tr("How the door map works (point here)"))
        self._add_row(form, "", self.door_map_note, "gap_doors_note")
        self.corner_doors = self._tiles("corner_doors", ((0, tr("Open (no doors)")), (2, tr("Bi-fold doors"))), 2)
        self._add_row(form, tr("Corner doors"), self.corner_doors, "corner_doors", self.corner_doors.buttons())
        self._add_row(form, "", self._subhead(tr("Opening and look")), "door_look_head")
        hinge = self._tiles("hinge_side", (("left", tr("Hinges on the left")), ("right", tr("Hinges on the right")),
                                           ("top", tr("Opens upwards"))), 3)     # top: a lift-up flap on gas struts
        self.choices["hinge_side"] = hinge
        self._add_row(form, tr("Opening side"), hinge, "hinge_side", hinge.buttons())
        overlay = self._tiles("door_overlay", tuple((key, tr(OVERLAY_TEXTS[key])) for key in DOOR_OVERLAYS), 3)
        self.choices["door_overlay"] = overlay
        self._add_row(form, tr("Front fit"), overlay, "door_overlay", overlay.buttons())
        self._number(form, "front_gap")         # quality round (U15): with the doors, where a carpenter looks for it
        style = self._tiles("door_style", (("slab", tr("Flat (slab)")), ("framed", tr("Framed (shaker)"))), 2)
        self.choices["door_style"] = style
        self._add_row(form, tr("Door style"), style, "door_style", style.buttons())
        design = self._tiles("front_design", (                 # October 2026: milled into the slab fronts
            ("none", tr("Plain")), ("shaker", tr("Shaker look (routed pocket)")), ("grooves", tr("Vertical grooves")),
            ("finger", tr("Routed finger grip (no handle)"))), 4)
        self.choices["front_design"] = design
        self._add_row(form, tr("CNC front design"), design, "front_design", design.buttons())
        self._number(form, "frame_width")
        self._number(form, "frame_panel_thickness")
        joint = self._tiles("frame_joint", tuple((key, frame_joint_text(key)) for key in FRAME_JOINTS), 2,
                            compact=True)
        self.choices["frame_joint"] = joint
        self._add_row(form, tr("Frame joint"), joint, "frame_joint", joint.buttons())
        # Stage F: whose hinges and runners (a supplier system, or Freeniture's generic hardware); November 2026: on
        # the Accessories step with the handles.
        self._systems.update({"hinge": [], "runner": []})
        self._loaded_systems.update({"hinge": None, "runner": None})
        self.system_inputs: dict[str, NoWheelCombo] = {"hinge": NoWheelCombo(), "runner": NoWheelCombo()}
        self.system_notes = {"hinge": hint_label(""), "runner": hint_label("")}
        # November 2026: the hinges on the doors' step, the runners on the drawers' (they were on Accessories, where
        # nobody looked for them).
        self._add_row(form, "", self._subhead(tr("Hinges")), "hinges_head")
        angle = self._tiles("hinge_angle", tuple((value, f"{tr('Hinge opening')} {value}°") for value in ANGLES), 4,
                            compact=True)
        self.choices["hinge_angle"] = angle
        self._add_row(form, tr("Hinge opening"), angle, "hinge_angle", angle.buttons())
        self._number(form, "hinge_end")
        self._add_row(form, tr("Hinge system"), self.system_inputs["hinge"], "hinge_system")
        self._add_row(form, "", self.system_notes["hinge"], "hinge_system_note")
        self._add_row(form, "", self._hinge_clash_row(), "hinge_clash")
        self.door_note = Note()
        form.addRow(self.door_note)

        self._section(layout, tr("Drawers"), False)       # hidden: its rows are on the doors' step
        form = fronts_form
        self._add_row(form, "", self._subhead(tr("Drawers")), "drawers_head")
        self._number(form, "drawer_count")
        self.drawer_mode = self._tiles("drawer_mode", (("auto", tr("Split the front equally")),
                                                       ("fixed", tr("Fixed height")),
                                                       ("each", tr("Each drawer its own"))), 3)
        self._add_row(form, tr("Layout"), self.drawer_mode, "drawer_mode", self.drawer_mode.buttons())
        self._number(form, "drawer_height")
        # November 2026: every drawer's own front height ("Each drawer its own"), the block drawn beside the boxes.
        self.drawer_heights = DrawerHeightsEditor()
        self._add_row(form, tr("Front heights"), self.drawer_heights, "drawer_heights",
                      self.drawer_heights.boxes)
        position = self._tiles("drawer_position", (("bottom", tr("At the bottom")), ("top", tr("On top"))), 2)
        self.choices["drawer_position"] = position
        self._add_row(form, tr("Where the drawers are"), position, "drawer_position", position.buttons())
        self.drawer_bays = CheckRow()
        self._add_row(form, tr("Bays with drawers"), self.drawer_bays, "drawer_bays", self.drawer_bays.boxes)
        self._add_row(form, "", self._subhead(tr("Drawer runners")), "runners_head")
        # November 2026: the runner's kind first (on the sides, concealed under the drawer, a metal box) as tiles; the
        # list keeps every system (a tile chooses the first of its kind).
        self.runner_mount = self._tiles("runner_mount", tuple((key, mount_name(key)) for key in MOUNTS), 3,
                                        compact=True)
        self.runner_mount.currentIndexChanged.connect(lambda _: self._runner_mount_chosen())
        self._add_row(form, tr("Runner type"), self.runner_mount, "runner_mount", self.runner_mount.buttons())
        self._add_row(form, tr("Drawer runner system"), self.system_inputs["runner"], "runner_system")
        # November 2026: a metal drawer box: its height, load and colour (the choices its maker offers).
        for key, label, items in (("box_height", tr("Metal sides"), [(tr(t), k) for k, t in BOX_HEIGHT_TEXTS.items()]),
                                  ("box_load", tr("Load"), [(f"{v} kg", v) for v in BOX_LOADS]),
                                  ("box_colour", tr("Colour"), [(tr(t), k) for k, t in BOX_COLOUR_TEXTS.items()])):
            if key == "box_load":
                choice = Segmented()
                for text, data in items:
                    choice.addItem(text, data)
            else:                                   # the gallery rails and the colour by their pictures
                choice = self._tiles(key, tuple((data, text) for text, data in items), 3, compact=True)
            self.choices[key] = choice
            self._add_row(form, label, choice, key, choice.buttons())
        self._add_row(form, "", self.system_notes["runner"], "runner_system_note")
        self.slide_auto = QCheckBox(tr("Choose the slide length automatically"))
        self.slide_auto.setChecked(True)
        self._add_row(form, "", self.slide_auto, "slide_auto")
        self._number(form, "drawer_slide_length")
        self.drawer_note = Note()
        form.addRow(self.drawer_note)
        # October 2026: what a click on the gap map puts into the gap (domain/interior.py for the fittings).
        self._add_row(form, "", self._subhead(tr("Between the shelves")), "gap_head")
        self.gap_kind = self._tiles("gap_kind", (("drawer", tr("Drawer")), ("rail", tr("Hanging rail")),
                                                 ("basket", tr("Pull-out basket")), ("trouser", tr("Trouser rack"))), 4)
        self._add_row(form, tr("A click puts in"), self.gap_kind, "gap_kind", self.gap_kind.buttons())
        self.gap_map = GapMap()
        self._add_row(form, tr("Drawers between the shelves"), self.gap_map, "gap_drawers")
        self.gap_note = InfoNote(GAP_MAP_HINT(), tr("How the gap map works (point here)"))
        self._add_row(form, "", self.gap_note, "gap_drawers_note")
        gap_front = self._tiles("gap_drawer_front", tuple((key, gap_front_text(key)) for key in GAP_DRAWER_FRONTS), 2,
                                compact=True)
        self.choices["gap_drawer_front"] = gap_front
        self._add_row(form, tr("Their fronts"), gap_front, "gap_drawer_front", gap_front.buttons())
        # October 2026: a shelf between two drawers carries nothing any more: a fixed board, or left out.
        between = self._tiles("drawer_shelves", tuple((key, tr(text)) for key, text in DRAWER_SHELF_TEXTS), 2,
                              compact=True)
        self.choices["drawer_shelves"] = between
        self._add_row(form, tr("Between the drawers"), between, "drawer_shelves", between.buttons())
        self.gap_depth = NoWheelCombo()
        self.gap_depth.addItem(tr("The longest that fits"), 0)
        for length in STANDARD_SLIDE_LENGTHS:
            self.gap_depth.addItem(f"{length} mm", length)
        self._add_row(form, tr("Their depth (slide length)"), self.gap_depth, "gap_drawer_depth")
        self._add_row(form, "", self._subhead(tr("The drawer box")), "drawer_box_head")
        bottom = self._tiles("drawer_bottom", tuple((key, drawer_bottom_text(key)) for key in DRAWER_BOTTOMS), 3)
        self.choices["drawer_bottom"] = bottom
        self._add_row(form, tr("Drawer bottom"), bottom, "drawer_bottom", bottom.buttons())

        # November 2026: the base and the legs in one step: a plinth, legs or legs behind a clip-on plinth; the
        # legs chosen from their pictures (domain/legs.py), in their size and colour.
        form = self._section(layout, tr("Base and legs"), False)
        self.base_kind = self._tiles("base_kind", tuple((key, tr(text)) for key, text in BASE_KIND_TEXTS.items()), 4)
        self._add_row(form, tr("The cabinet stands on"), self.base_kind, "base_kind", self.base_kind.buttons())
        self._number(form, "plinth_height")
        self._number(form, "plinth_setback")
        self.plinth_back = QCheckBox(tr("A plinth at the back too"))
        self._add_row(form, "", self.plinth_back, "plinth_back")
        self._number(form, "plinth_back_setback")
        self._number(form, "plinth_supports")
        self.support_mode = Segmented()
        self.support_mode.addItem(tr("Equally spaced"), "equal")
        self.support_mode.addItem(tr("At my sizes"), "given")
        self._add_row(form, tr("Where they stand"), self.support_mode, "support_mode", self.support_mode.buttons())
        self.support_positions = NumberRow(10, 6000, 10, 1, slots=MAX_PLINTH_SUPPORTS, length=True)
        for index, box in enumerate(self.support_positions.boxes):
            box.setToolTip(tr("Support {number}", number=index + 1))
        self._add_row(form, units.header(tr("Support centres from the left (mm)")), self.support_positions,
                      "plinth_support_positions", self.support_positions.boxes)
        self.leg_gallery = LegGallery(tr("Leg model"))
        self._add_row(form, "", self.leg_gallery, "leg_model", self.leg_gallery.buttons())
        self.leg_picture = QLabel()
        self.leg_text = hint_label("")
        preview = QWidget()
        preview_layout = QHBoxLayout(preview)
        preview_layout.setContentsMargins(0, 0, 0, 0)
        preview_layout.addWidget(self.leg_picture)
        preview_layout.addWidget(self.leg_text, 1)
        self._add_row(form, "", preview, "leg_preview")
        self._number(form, "leg_top")
        self._number(form, "leg_bottom")
        self.leg_colour = SwatchTiles()            # November 2026: the colours by their samples
        self._add_row(form, tr("Leg colour"), self.leg_colour, "leg_colour")
        rods = Segmented()
        for count in (2, 3, 4):
            rods.addItem(tr("{count} rods", count=count), count)
        self.choices["leg_rods"] = rods
        self._add_row(form, tr("Rods"), rods, "leg_rods", rods.buttons())
        self.leg_accent = SwatchTiles()
        self._add_row(form, tr("Colour of the metal tip"), self.leg_accent, "leg_accent")
        self.leg_inset_toggle = QCheckBox(tr("I set how far in the legs stand"))
        self._add_row(form, "", self.leg_inset_toggle, "leg_inset_toggle")
        self._number(form, "leg_inset")
        self._number(form, "leg_edge")
        self.base_note = Note()
        form.addRow(self.base_note)

        self._build_accessories(layout)

        form = self._section(layout, tr("Joints and holes"), False)
        connector = self._tiles("connector", (*((key, connector_name(key)) for key in CONNECTOR_NAMES
                                                if key != NO_CONNECTOR),
                                              (OWN, tr("Own connector")), (NO_CONNECTOR, tr("None"))), 4)
        self.choices["connector"] = connector
        self._add_row(form, tr("Carcass joints"), connector, "connector", connector.buttons())
        # October 2026: which of the workshop's own connectors (a copy goes into the cabinet).
        self._own_connectors: list = []
        own_row = QWidget()
        own_layout = QHBoxLayout(own_row)
        own_layout.setContentsMargins(0, 0, 0, 0)
        self.own_connector = NoWheelCombo()
        self.own_connector.currentIndexChanged.connect(lambda *_: (self._show_hole_template(), self._on_change()))
        own_layout.addWidget(self.own_connector, 1)
        self.connectors_button = QPushButton(tr("Connectors…"))
        self.connectors_button.setToolTip(tr("Describe your own connectors by their holes and see them drawn"))
        self.connectors_button.clicked.connect(self.connectors_requested.emit)
        own_layout.addWidget(self.connectors_button)
        self._add_row(form, tr("Own connector"), own_row, "own_connector")
        self.set_own_connectors([])
        # October 2026: the sizes of the dowels and the cam locks (shown with the connector that uses them).
        dowel_size = Segmented()
        for key in DOWEL_SIZES:
            dowel_size.addItem(key.replace("x", "×"), key)
        self.choices["dowel_size"] = dowel_size
        self._add_row(form, tr("Dowels (Ø×length)"), dowel_size, "dowel_size", dowel_size.buttons())
        minifix_size = Segmented()
        for key, (cam, bolt, _) in MINIFIX_SIZES.items():
            minifix_size.addItem(tr("Ø{housing} · {bolt} mm", housing=f"{cam:g}", bolt=f"{bolt:g}"), key)
        self.choices["minifix_size"] = minifix_size
        self._add_row(form, tr("Minifix"), minifix_size, "minifix_size", minifix_size.buttons())
        angle_type = self._tiles("angle_type", tuple((key, tr(ANGLE_TYPE_NAMES[key])) for key in ANGLE_TYPES), 2,
                                 compact=True)      # November 2026: the two-part angle connector, plastic or zamak
        self.choices["angle_type"] = angle_type
        self._add_row(form, tr("Angle connector"), angle_type, "angle_type", angle_type.buttons())
        # November 2026: Lamello Cabineo, its type and colour.
        cabineo_type = Segmented(vertical=True)
        for key in CABINEO_TYPES:
            cabineo_type.addItem(tr(CABINEO_NAMES[key]), key)
        self.choices["cabineo_type"] = cabineo_type
        self._add_row(form, tr("Lamello Cabineo"), cabineo_type, "cabineo_type", cabineo_type.buttons())
        cabineo_colour = self._tiles("cabineo_colour", tuple((key, tr(text)) for key, text in CABINEO_COLOURS.items()),
                                     2, compact=True)               # November 2026: a colour as its sample
        self.choices["cabineo_colour"] = cabineo_colour
        self._add_row(form, tr("Cabineo colour"), cabineo_colour, "cabineo_colour", cabineo_colour.buttons())
        # October 2026: the hole template of the carcass joints (how many connectors by the joint's length, how far
        # from its ends); choosing one sets the connector too.
        self._hole_templates: list = []
        template_row = QWidget()
        template_layout = QHBoxLayout(template_row)
        template_layout.setContentsMargins(0, 0, 0, 0)
        self.hole_template = NoWheelCombo()
        self.hole_template.currentIndexChanged.connect(self._hole_template_chosen)
        template_layout.addWidget(self.hole_template, 1)
        self.hole_template_button = QPushButton(tr("Templates…"))
        self.hole_template_button.setToolTip(tr("Make your own hole templates and give one to a cabinet or to every "
                                                "cabinet"))
        self.hole_template_button.clicked.connect(self.hole_templates_requested.emit)
        template_layout.addWidget(self.hole_template_button)
        self._add_row(form, tr("Hole template"), template_row, "hole_template")
        self.hole_template_note = hint_label("")
        self._add_row(form, "", self.hole_template_note, "hole_template_note")
        self.set_hole_templates([])
        connector.currentIndexChanged.connect(lambda *_: self._show_hole_template())
        self.choices["shelf_support"].currentIndexChanged.connect(lambda *_: self._show_hole_template())
        # October 2026: the holes go into the 3D model from the menu (Holes and connectors ▸ Drill the holes); the box
        # keeps the cabinet's setting, not shown.
        self.model_holes = QCheckBox(tr("Also cut the holes into the 3D FreeCAD model"))
        self._add_row(form, "", self.model_holes, "model_holes")
        self._set_row_visible("model_holes", False)
        form.addRow(hint_label(tr("Every hole is shown panel by panel in the 'Holes' tab; the drilling plan (PDF) "
                                  "and the CNC files (DXF) are exported there.")))

        form = self._section(layout, tr("Materials and thicknesses"), False)
        form.addRow(hint_label(tr("Each material with its thickness; under it, what the board stock holds of it. "
                                  "Material management changes every cabinet at once.")))
        self._material_source: Any = None           # (thicknesses) -> material rows with the stock (the panel's)
        self.stock_notes: dict[str, QLabel] = {}
        for key, label in MATERIALS.items():
            if key != "back_material":
                self._material_row(form, key, label, material_names)
        self._number(form, "drawer_box_thickness")

        # October 2026: the back on its own step: how it is fitted, its sizes, its board.
        form = self._section(layout, tr("Back panel"), False)
        back = self._tiles("back_type", tuple((key, tr(BACK_TEXTS[key])) for key in BACK_CHOICES), 5, compact=True)
        back.currentIndexChanged.connect(lambda _: self._back_chosen())
        self.choices["back_type"] = back
        self._add_row(form, tr("Back"), back, "back_type", back.buttons())
        # November 2026: the rails at the back and the front (a desk's modesty panel, an apron, a footboard) and a
        # bed's headboard, here with the back rather than with the outside dimensions.
        for key in ("back_rail_height", "front_rail_height", "headboard_height"):
            self._number(form, key)
        for key in ("back_groove_setback", "back_groove_depth", "back_rabbet_depth"):
            self._number(form, key)
        self.rabbet_note = hint_label("")
        self._add_row(form, "", self.rabbet_note, "rabbet_note")
        # November 2026: the back split into pieces, for packing; a cut off the partitions gets a joining profile.
        split = self._tiles("back_split", tuple((key, tr(text)) for key, text in BACK_SPLIT_TEXTS.items()), 5,
                            compact=True)
        self.choices["back_split"] = split
        self._add_row(form, tr("Split the back"), split, "back_split", split.buttons())
        axis = self._tiles("back_split_axis", tuple((key, tr(text)) for key, text in BACK_SPLIT_AXIS_TEXTS.items()), 2,
                           compact=True)
        self.choices["back_split_axis"] = axis
        self._add_row(form, tr("Pieces"), axis, "back_split_axis", axis.buttons())
        self._number(form, "back_split_count")
        self._number(form, "back_split_every")
        self.back_split_sizes = QLineEdit()
        self.back_split_sizes.setPlaceholderText(tr("e.g. 600 = = (= an equal share)"))
        self.back_split_sizes.editingFinished.connect(self._on_change)
        self._add_row(form, tr("Piece sizes"), self.back_split_sizes, "back_split_sizes")
        self.back_split_note = hint_label("")
        self._add_row(form, "", self.back_split_note, "back_split_note")
        self._material_row(form, "back_material", MATERIALS["back_material"], material_names)

        form = self._section(layout, tr("Fillers and worktop"), False)
        for key in FILLERS:
            toggle = QCheckBox(tr(TOGGLES[key]))
            self.toggles[key] = toggle
            self._add_row(form, "", toggle, f"{key}_toggle")
            self._help_of[toggle] = key
            toggle.setToolTip(tr(HELP[key]))
            self._number(form, key)
        self.filler_note = Note()
        form.addRow(self.filler_note)
        for key in END_PANELS:
            toggle = QCheckBox(tr(TOGGLES[key]))
            self.toggles[key] = toggle
            self._add_row(form, "", toggle, key)
        toggle = QCheckBox(tr(TOGGLES["end_panel_own"]))      # November 2026: the decor panels' own thickness
        self.toggles["end_panel_own"] = toggle
        self._add_row(form, "", toggle, "end_panel_own")
        self._number(form, "end_panel_thickness")
        toggle = QCheckBox(tr(TOGGLES["worktop"]))
        self.toggles["worktop"] = toggle
        self._add_row(form, "", toggle, "worktop")
        self._number(form, "worktop_thickness")
        self._number(form, "worktop_overhang")
        self._number(form, "worktop_back_overhang")
        self._number(form, "worktop_end_overhang")
        combo = NoWheelCombo()
        combo.setEditable(True)
        combo.addItems([material_label(name) for name in material_names])
        self.material_inputs["worktop_material"] = combo
        self._add_row(form, tr("Worktop material"), self._with_chooser("worktop_material", tr("Worktop material")),
                      "worktop_material", [combo])
        self._stock_note(form, "worktop_material")
        cutout = self._tiles("cutout", tuple((key, tr(CUTOUT_TEXTS[key])) for key in CUTOUT_TYPES), 3)
        self.choices["cutout"] = cutout
        self._add_row(form, tr("Cut-out"), cutout, "cutout", cutout.buttons())
        # November 2026: a rectangle, round or an ellipse.
        shape = self._tiles("cutout_shape", tuple((key, tr(CUTOUT_SHAPE_NAMES[key])) for key in CUTOUT_SHAPES), 3)
        self.choices["cutout_shape"] = shape
        self._add_row(form, tr("Cut-out shape"), shape, "cutout_shape", shape.buttons())
        self.cutout_size = NoWheelCombo()
        self._add_row(form, tr("Cut-out size"), self.cutout_size, "cutout_size")
        self._number(form, "cutout_width")
        self._number(form, "cutout_depth")
        self.cutout_centred = QCheckBox(tr("Centred over the cabinet"))
        self.cutout_centred.setChecked(True)
        self._add_row(form, "", self.cutout_centred, "cutout_centred")
        self._number(form, "cutout_position")
        self.worktop_note = Note()
        form.addRow(self.worktop_note)

        form = self._section(layout, tr("Position (for several cabinets)"), False)
        self.auto_position = QCheckBox(tr("Place side by side automatically"))
        self.auto_position.setChecked(True)
        self._add_row(form, "", self.auto_position, "auto_position")
        self.run_wall = self._tiles("run_wall", tuple((key, tr(text)) for key, text in RUN_WALLS.items()), 2)
        self._add_row(form, tr("Next cabinet"), self.run_wall, "run_wall", self.run_wall.buttons())
        self._other_wall_offered = False
        self.wall_choice = Segmented()
        self.wall_choice.addItem(tr("wall|Automatic"), "auto")
        for number in range(1, 5):
            self.wall_choice.addItem(str(number), number)
        self.wall_choice.addItem(tr("Free"), "free")
        self._add_row(form, tr("Wall"), self.wall_choice, "wall", self.wall_choice.buttons())
        self.wall_offset = NumberBox(0, 20000, 10, 1, " mm")
        self.wall_offset.use_length_unit()
        self._add_row(form, tr("From the start of the wall"), NumberField(self.wall_offset), "wall_offset",
                      [self.wall_offset])
        self._walls = 0
        for key, label in POSITIONS.items():
            box = NumberBox(-100000, 100000, 10, 1, " mm")
            box.use_length_unit()
            self.position_inputs[key] = box
            field = NumberField(box)
            self._add_row(form, tr(label), field, key, [box])
        rotation = self._tiles("rotation", tuple((angle, f"{tr('Rotation')} {angle}°") for angle in (0, 90, 180, 270)),
                               4, compact=True)
        self.rotation_input = rotation
        self._add_row(form, tr("Rotation"), rotation, "rotation", rotation.buttons())
        self._build_tops(layout)

        self._add_next_buttons()
        layout.addStretch()
        self.help_label = QLabel(tr(DEFAULT_HELP))
        self.help_label.setObjectName("helpBox")
        self.help_label.setWordWrap(True)
        self.set_spec(Cabinet())
        self._connect()
        for note in self.findChildren(Note):         # an empty note takes no room from the start
            note.setText(note.text())

    @staticmethod
    def _handle_text(spacing: float) -> str:
        return tr("{spacing} mm hole spacing", spacing=f"{spacing:g}")

    def _back_split_note(self) -> None:
        """How the back is cut, and where a joining profile goes (the cabinet as the form has it)."""
        if self.choices["back_split"].currentData() == "none":
            self.back_split_note.setText("")
            return
        try:
            spec = self.spec()
        except ValueError as exc:
            self.back_split_note.setText(str(exc))
            return
        cuts = spec.back_cuts() if spec.back_split != "none" else []
        if not cuts:
            self.back_split_note.setText(tr("The back stays one piece.") if spec.back_split != "none" else "")
            return
        loose = [length for _, length, seated in cuts if not seated]
        text = tr("{count} pieces.", count=len(cuts) + 1)
        if loose:
            text += " " + tr("{count} cuts off the partitions: a back joining profile each, {length} mm long (in "
                             "the accessory list and the prices).", count=len(loose),
                             length=" / ".join(f"{v:g}" for v in sorted(set(loose))))
        else:
            text += " " + tr("Every cut is on a partition: no joining profile.")
        self.back_split_note.setText(text)

    def _tops_summary(self) -> str:
        """The top and the bottom step in a few words: where each lies, and an overhang."""
        bits = []
        if self.row_visible("top_mount"):
            bits.append(tr(TOP_MOUNT_TEXTS[self.choices["top_mount"].currentData()]).lower())
        if self.top_overhang.isChecked() and self.row_visible("top_overhang"):
            bits.append(tr("top overhang"))
        if self.row_visible("bottom_mount"):
            bits.append(tr(BOTTOM_MOUNT_TEXTS[self.choices["bottom_mount"].currentData()]).lower())
        if self.bottom_overhang.isChecked() and self.row_visible("bottom_overhang") \
                and self.choices["bottom_mount"].currentData() != "inside":
            bits.append(tr("bottom overhang"))
        return " · ".join(bits)

    def _build_tops(self, layout: QVBoxLayout) -> None:
        """November 2026: the top and the bottom on a step of their own, shown right after the outside dimensions:
        where each lies (over or under the sides, or between them) and how far it reaches past the carcass."""
        form = self._section(layout, tr("Top and bottom"), False)
        section = self.sections[-1]
        layout.removeWidget(section)
        layout.insertWidget(layout.indexOf(self.step("size")) + 1, section)
        self._add_row(form, "", self._subhead(tr("Top")), "top_head")
        from .form_icons import mount_icon, overhang_icon
        top = Segmented()               # November 2026: by pictures; the words are their tooltips
        for key, text in TOP_MOUNT_TEXTS.items():
            top.addIconItem(mount_icon("top", key), tr(text), key)
        self.choices["top_mount"] = top
        self._add_row(form, tr("Top"), top, "top_mount", top.buttons())
        # October 2026: the top reaching past the front and the sides, only when asked for.
        self.top_overhang = QCheckBox(tr("The top reaches past the carcass (overhang)"))
        self._add_row(form, "", self.top_overhang, "top_overhang")
        for key in ("top_front_overhang", "top_left_overhang", "top_right_overhang", "top_back_overhang"):
            self._number(form, key)
            self.fields[key].set_icon(overhang_icon(key.split("_")[1], "top"), tr(NUMBERS[key][0]))
        self._add_row(form, "", self._subhead(tr("Bottom")), "bottom_head")
        bottom = Segmented()
        for key, text in BOTTOM_MOUNT_TEXTS.items():
            bottom.addIconItem(mount_icon("bottom", key), tr(text), key)
        self.choices["bottom_mount"] = bottom
        self._add_row(form, tr("Bottom"), bottom, "bottom_mount", bottom.buttons())
        self.bottom_note = hint_label(tr("With a plinth the sides reach the floor beside it: for a bottom under the "
                                         "sides choose legs or no plinth (Base and legs)."))
        self._add_row(form, "", self.bottom_note, "bottom_note")
        self.bottom_overhang = QCheckBox(tr("The bottom reaches past the carcass (overhang)"))
        self._add_row(form, "", self.bottom_overhang, "bottom_overhang")
        for key in ("bottom_front_overhang", "bottom_left_overhang", "bottom_right_overhang"):
            self._number(form, key)
            self.fields[key].set_icon(overhang_icon(key.split("_")[1], "bottom"), tr(NUMBERS[key][0]))
        self._add_row(form, "", hint_label(tr("The doors always keep to the sides and the partitions; drawers split "
                                              "equally stay equal under a top or over a bottom reaching past the "
                                              "front.")), "tops_note")

    def _build_accessories(self, layout: QVBoxLayout) -> None:
        """November 2026: the handles of the doors and of the drawers (each by its picture, in its size and colour),
        the hinges and the runners on one step."""
        form = self._section(layout, tr("Accessories"), False)
        self._add_row(form, "", self._subhead(tr("Door handles")), "door_handles_head")
        handle_type = self._tiles("handle_type", tuple((key, tr(HANDLE_TEXTS[key])) for key in HANDLE_TYPES), 5)
        self.choices["handle_type"] = handle_type
        self._add_row(form, tr("Handle"), handle_type, "handle_type", handle_type.buttons())
        self.handle_gallery = HandleGallery()
        self._add_row(form, "", self.handle_gallery, "handle_model", self.handle_gallery.buttons())
        self.handle_input = NoWheelCombo()
        for spacing in HANDLE_SPACINGS:
            self.handle_input.addItem(self._handle_text(spacing), spacing)
        self._add_row(form, tr("Hole spacing"), self.handle_input, "handle_spacing")
        self.handle_finish = SwatchTiles()
        self._add_row(form, tr("Colour"), self.handle_finish, "handle_finish")
        # October 2026: where every handle of the cabinet goes on its front (one handle: click it).
        handle_position = self._tiles("handle_align", tuple((key, tr(HANDLE_POSITION_TEXTS[key]))
                                                            for key in ("top", "centre", "bottom", "auto")), 4)
        self.choices["handle_position"] = handle_position
        self._add_row(form, tr("Handle position"), handle_position, "handle_position", handle_position.buttons())
        self._add_row(form, "", self._subhead(tr("Drawer handles")), "drawer_handles_head")
        drawer_handles = Segmented()
        for key, text in DRAWER_HANDLE_TEXTS:
            drawer_handles.addItem(tr(text), key)
        self.choices["drawer_handles"] = drawer_handles
        self._add_row(form, tr("Drawer fronts"), drawer_handles, "drawer_handles", drawer_handles.buttons())
        self.drawer_handle_gallery = HandleGallery()
        self._add_row(form, "", self.drawer_handle_gallery, "drawer_handle_model", self.drawer_handle_gallery.buttons())
        self.drawer_handle_input = NoWheelCombo()
        self._add_row(form, tr("Hole spacing"), self.drawer_handle_input, "drawer_handle_spacing")
        self.drawer_handle_finish = SwatchTiles()
        self._add_row(form, tr("Colour"), self.drawer_handle_finish, "drawer_handle_finish")
        drawer_position = self._tiles("handle_align", tuple((key, tr(HANDLE_POSITION_TEXTS[key]))
                                                            for key in ("top", "centre", "bottom", "auto")), 4)
        self.choices["drawer_handle_position"] = drawer_position
        self._add_row(form, tr("Handle position"), drawer_position, "drawer_handle_position",
                      drawer_position.buttons())
        self.accessories_note = Note()
        form.addRow(self.accessories_note)
        self.handle_gallery.currentIndexChanged.connect(lambda *_: self._handle_model_chosen(False))
        self.drawer_handle_gallery.currentIndexChanged.connect(lambda *_: self._handle_model_chosen(True))
        handle_type.currentIndexChanged.connect(lambda *_: self._handle_type_changed())
        self._fill_handle(False, HANDLE_DEFAULTS["bar"], 128, "")
        self._fill_handle(True, HANDLE_DEFAULTS["bar"], 128, "")

    @staticmethod
    def _subhead(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("subhead")
        return label

    def _handle_widgets(self, drawer: bool) -> tuple[HandleGallery, NoWheelCombo, NoWheelCombo]:
        if drawer:
            return self.drawer_handle_gallery, self.drawer_handle_input, self.drawer_handle_finish
        return self.handle_gallery, self.handle_input, self.handle_finish

    def _fill_handle(self, drawer: bool, key: str, spacing: float, finish: str) -> None:
        """Show a handle model with the spacings and colours it comes in (an unusual spacing stays selectable)."""
        gallery, spacings, finishes = self._handle_widgets(drawer)
        model = HANDLE_MODELS[key]
        gallery.select(key)
        for combo in (spacings, finishes):
            combo.blockSignals(True)
            combo.clear()
        for value in model.spacings:
            spacings.addItem(self._handle_text(value), value)
        if spacing and spacings.findData(spacing) < 0 and model.kind == "bar":
            spacings.addItem(self._handle_text(spacing), spacing)
        index = spacings.findData(spacing)
        if index < 0 and model.spacings:
            index = spacings.findData(min(model.spacings, key=lambda v: abs(v - (spacing or 128))))
        spacings.setCurrentIndex(max(index, 0))
        for value in model.finishes:
            finishes.addItem(finish_icon(value), finish_name(value), value)
        finishes.setCurrentIndex(max(finishes.findData(handle_finish_of(model, finish)), 0))
        for combo in (spacings, finishes):
            combo.blockSignals(False)

    def _handle_model_chosen(self, drawer: bool) -> None:
        """A picture clicked: its spacings and colours; a door handle's kind (bar or knob) follows the model."""
        if self._loading:
            return
        gallery, spacings, finishes = self._handle_widgets(drawer)
        key = gallery.currentData()
        self._fill_handle(drawer, key, spacings.currentData() or 128, finishes.currentData() or "")
        if not drawer:
            kind = HANDLE_MODELS[key].kind
            if self.choices["handle_type"].currentData() != kind:
                self.choices["handle_type"].setCurrentIndex(self.choices["handle_type"].findData(kind))
        self._on_change()

    def _handle_type_changed(self) -> None:
        """Bar or knob chosen by words: the pictures follow with the kind's usual model."""
        if self._loading:
            return
        kind = self.choices["handle_type"].currentData()
        if kind in ("bar", "knob") and HANDLE_MODELS[self.handle_gallery.currentData()].kind != kind:
            self._fill_handle(False, HANDLE_DEFAULTS[kind], self.handle_input.currentData() or 128,
                              self.handle_finish.currentData() or "")

    def _handle_values(self, values: dict[str, Any]) -> None:
        """The handles' model, spacing and colour as the cabinet's fields (the usual ones as "")."""
        kind = values.get("handle_type")
        values["handle_spacing"] = self.handle_input.currentData()
        key = self.handle_gallery.currentData()
        values["handle_model"] = key if kind in ("bar", "knob") else ""
        values["handle_finish"] = self.handle_finish.currentData() or "" if kind in ("bar", "knob") else ""
        if values.get("drawer_handles") == "own":
            key = self.drawer_handle_gallery.currentData()
            values["drawer_handle_model"] = key
            values["drawer_handle_spacing"] = (self.drawer_handle_input.currentData() or 128) \
                if HANDLE_MODELS[key].kind == "bar" else 0
            values["drawer_handle_finish"] = self.drawer_handle_finish.currentData() or ""

    def _load_handles(self, spec: Cabinet) -> None:
        kind = spec.handle_type if spec.handle_type in ("bar", "knob") else "bar"
        self._fill_handle(False, spec.handle_model or HANDLE_DEFAULTS[kind],
                          spec.handle_spacing or self.handle_input.currentData() or 128, spec.handle_finish)
        own = "bar" if spec.drawer_handle_spacing else "knob"
        self._fill_handle(True, spec.drawer_handle_model or HANDLE_DEFAULTS[own], spec.drawer_handle_spacing or 128,
                          spec.drawer_handle_finish)

    def _accessories_summary(self, fronts: bool) -> str:
        handle_type = self.choices["handle_type"].currentData()
        if not fronts:
            return tr("no doors or drawers")
        if handle_type not in ("bar", "knob"):
            text = handle_name(handle_type)
        else:
            text = handle_model_name(self.handle_gallery.currentData())
            if handle_type == "bar":
                text += f" {self.handle_input.currentData():g}"
        if self.row_visible("drawer_handles") and self.choices["drawer_handles"].currentData() == "own":
            text += " · " + tr("drawers: {handle}", handle=handle_model_name(self.drawer_handle_gallery.currentData()))
        system = self.system_inputs["hinge"].currentText() if self.row_visible("hinge_system") else ""
        runner = self.system_value("runner") if self.row_visible("runner_system") else None
        box = ""
        if runner is not None and runner.box is not None:        # November 2026: a metal drawer box
            box = " ".join(filter(None, (runner.title, self.choices["box_colour"].buttons()[
                self.choices["box_colour"].currentIndex()].text().lower())))
        return " · ".join(filter(None, (text, system if self.system_key("hinge") else "", box)))

    # ------------------------------------------------------------- building
    def _section(self, layout: QVBoxLayout, title: str, expanded: bool) -> QFormLayout:
        section = Section(len(self.sections) + 1, title, expanded)
        section.key = SECTION_KEYS[len(self.sections)]
        section.toggled.connect(lambda opened, s=section: self._section_toggled(s, opened))
        self.sections.append(section)
        layout.addWidget(section)
        form = QFormLayout(section.body)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        form.setContentsMargins(10, 6, 10, 6)
        form.setVerticalSpacing(6)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        return form

    def _add_next_buttons(self) -> None:
        self._next_buttons: list[QPushButton] = []
        self._order: list[Section] = list(self.sections)      # November 2026: the user's order and hidden steps
        for key, anchor in STEP_AFTER.items():                 # a step built last, shown after its anchor
            self._order.remove(self.step(key))
            self._order.insert(self._order.index(self.step(anchor)) + 1, self.step(key))
        self._user_hidden: set[str] = set()
        self._revealed: set[str] = set()
        for index, section in enumerate(self.sections):
            following = self.sections[index + 1] if index + 1 < len(self.sections) else section
            button = QPushButton(tr("Next step: {title}", title=following.title) + "  ▸")
            button.setObjectName("next")
            button.clicked.connect(lambda _=False, i=index: self._open_after(i))
            section.body.layout().addRow(button)
            self._next_buttons.append(button)
        self._next_buttons[self.sections.index(self._order[-1])].hide()
        self._done_hint = hint_label(tr("Done: add or update the cabinet with the button below."))
        self._done_in = self._order[-1]
        self._done_in.body.layout().addRow(self._done_hint)

    def _place_done_hint(self) -> None:
        """December 2026: the closing hint stands in the last step shown, whatever the steps' order now is."""
        last = next((s for s in reversed(self._order) if not s.isHidden()), None)
        if last is None or last is self._done_in:
            return
        self._done_in.body.layout().takeRow(self._done_hint)
        last.body.layout().addRow(self._done_hint)
        self._done_in = last

    def _open_after(self, index: int) -> None:
        """Open the next step that is shown (an appliance slot skips the carcass steps)."""
        following = self._following(self.sections[index])
        if following is not None:
            following.set_expanded(True)

    def _section_toggled(self, section: Section, opened: bool) -> None:
        """Accordion: one open step at a time keeps the form on any screen size."""
        if not opened:
            return
        for other in self.sections:
            if other is not section and other.is_expanded():
                other.set_expanded(False)
        self.section_opened.emit(section)

    def open_section(self, index: int) -> None:
        self.sections[index].set_expanded(True)

    def step(self, key: str) -> Section:
        """A step by its key (SECTION_KEYS), wherever the user put it; the drawers' is the doors' (November 2026)."""
        return self.sections[SECTION_KEYS.index(MERGED_STEPS.get(key, key))]

    def _add_row(self, form: QFormLayout, label: str, widget: QWidget, key: str,
                 help_widgets: list[QWidget] | None = None) -> None:
        if key in RETIRED_ROWS:                 # November 2026: kept for its state, never shown (the window does it)
            if not hasattr(self, "_retired"):
                self._retired = QWidget(self)
                self._retired.hide()
            widget.setParent(self._retired)
            self._rows[key] = (None, widget)
            self._row_state[key] = False
            return
        if label and isinstance(widget, Segmented) and widget._columns:
            # November 2026: tiles take the panel's whole width, their name above them.
            holder = QWidget()
            column = QVBoxLayout(holder)
            column.setContentsMargins(0, 2, 0, 2)
            column.setSpacing(3)
            title = QLabel(label)
            title.setObjectName("tileTitle")
            column.addWidget(title)
            column.addWidget(widget)
            form.addRow(holder)
            widget = holder
        elif label:
            form.addRow(label, widget)
        else:
            form.addRow(widget)
        self._rows[key] = (form, widget)
        self._row_state[key] = True
        widget.setToolTip(tr(HELP.get(key, "")) if key in HELP else "")
        for target in [widget, *(help_widgets or [])]:
            self._help_of[target] = key
            target.installEventFilter(self)

    @staticmethod
    def _tiles(key: str, items: tuple, columns: int, compact: bool = False) -> Segmented:
        """November 2026: a choice as tiles, a picture with a word under it (``choice_icons``); the long words are each
        tile's tooltip. ``compact``: smaller pictures, for the minor choices."""
        from mobilya.ui import choice_icons
        return choice_icons.tiles(key, items, columns, compact)

    def _hinge_clash_row(self) -> QWidget:
        """November 2026: the warning of hinges meeting the shelves, with its Quick fix; shown with the shelves and
        with the hinges (two rows, one text)."""
        row = QWidget()
        line = QHBoxLayout(row)
        line.setContentsMargins(0, 0, 0, 0)
        label = QLabel()
        label.setObjectName("warning")
        label.setWordWrap(True)
        button = QPushButton(tr("Quick fix…"))
        button.setToolTip(tr("Distances of the hinges and numbers of shelves that clear every hinge, checked on this "
                             "cabinet; choose one to put it in the form"))
        button.clicked.connect(lambda: self.open_hinge_fix())
        line.addWidget(label, 1)
        line.addWidget(button)
        row.label, row.button = label, button
        self.hinge_clash_rows = [*getattr(self, "hinge_clash_rows", []), row]
        return row

    def _update_hinge_clash(self, hinged: bool) -> None:
        """The warning while a hinge stays at the height of a shelf or a fixed board (the board would need a notch)."""
        text = ""
        if hinged:
            try:
                cabinet = self.spec()
                clashes = hinge_shelf_clashes(cabinet)
                text = "⚠ " + hinge_clash_text(cabinet, clashes) if clashes else ""
            except ValueError:
                text = ""
        for row in self.hinge_clash_rows:
            row.label.setText(text)
        self._set_row_visible("hinge_clash", bool(text))
        self._set_row_visible("hinge_clash_inside", bool(text))

    def hinge_clash(self) -> str:
        return self.hinge_clash_rows[0].label.text() if self.row_visible("hinge_clash") else ""

    def hinge_fixes(self) -> list:
        try:
            return hinge_clash_fixes(self.spec())
        except ValueError:
            return []

    def apply_hinge_fix(self, fix) -> None:
        """Put a Quick fix into the form (the shelves or the hinges' distance); Apply changes the model as usual."""
        self.inputs[fix.key].setValue(fix.value)

    def open_hinge_fix(self, run: bool = True):
        """The Quick fix: the changes that clear every hinge, the nearest first; one chosen goes into the form."""
        from mobilya.ui.qt import QDialog, QDialogButtonBox, QListWidget, QListWidgetItem
        fixes = self.hinge_fixes()
        dialog = QDialog(self)
        dialog.setWindowTitle(tr("Hinges and shelves"))
        column = QVBoxLayout(dialog)
        intro = QLabel(self.hinge_clash() or tr("No hinge meets a shelf."))
        intro.setWordWrap(True)
        column.addWidget(intro)
        choices = QListWidget()
        for fix in fixes:
            item = QListWidgetItem(fix.title)
            item.setData(Qt.ItemDataRole.UserRole, fix)
            choices.addItem(item)
        if fixes:
            choices.setCurrentRow(0)
        else:
            column.addWidget(QLabel(tr("No distance of the hinges or number of shelves clears every hinge here: move "
                                       "a shelf in \"This part\" or change the door's number of hinges.")))
        column.addWidget(choices)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr("Use this"))
        buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(bool(fixes))
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        choices.itemDoubleClicked.connect(lambda _item: dialog.accept())
        column.addWidget(buttons)
        dialog.choices = choices
        if not run:
            return dialog
        if (getattr(dialog, "exec", None) or dialog.exec_)() and choices.currentItem() is not None:
            self.apply_hinge_fix(choices.currentItem().data(Qt.ItemDataRole.UserRole))
        return dialog

    def _number(self, form: QFormLayout, key: str) -> None:
        label, low, high, step, decimals, unit = NUMBERS[key]
        box = NumberBox(low, high, step, decimals, " " + tr(unit))
        if key in LENGTH_KEYS:
            box.use_length_unit()
        self.inputs[key] = box
        field = NumberField(box)
        self.fields[key] = field
        self._add_row(form, tr(label), field, key, [box, field.minus, field.plus])

    def _connect(self) -> None:
        self.inputs["drawer_count"].valueChanged.connect(self._drawer_count_changed)
        self.base_kind.currentIndexChanged.connect(self._base_kind_changed)
        self.leg_gallery.currentIndexChanged.connect(self._leg_model_changed)
        for widget in (self.base_kind, self.leg_gallery, self.leg_colour, self.leg_accent, self.support_mode):
            widget.currentIndexChanged.connect(self._on_change)
        self.support_positions.valueChanged.connect(self._on_change)
        self.drawer_heights.valueChanged.connect(self._on_change)
        self.choices["corner_type"].currentIndexChanged.connect(self._corner_type_changed)
        self.bay_mode.currentIndexChanged.connect(self._bay_mode_changed)
        self.shelf_mode.currentIndexChanged.connect(self._shelf_mode_changed)
        self.shelf_spacing.currentIndexChanged.connect(self._shelf_spacing_changed)
        self.shelf_spacing.currentIndexChanged.connect(self._on_change)
        self.shelf_layouts.valueChanged.connect(self._on_change)
        self.inputs["partition_count"].valueChanged.connect(self._partitions_changed)
        self.slide_auto.toggled.connect(self._slide_auto_toggled)
        for box in [*self.inputs.values(), *self.position_inputs.values()]:
            box.valueChanged.connect(self._on_change)
        for segmented in [*self.choices.values(), self.drawer_mode, self.rotation_input, self.bay_mode,
                          self.shelf_mode, self.corner_doors]:
            segmented.currentIndexChanged.connect(self._on_change)
        for row in (self.bay_widths, self.bay_shelves, self.drawer_bays, self.niche_heights):
            row.valueChanged.connect(self._on_change)
        self.wall_choice.currentIndexChanged.connect(self._on_change)
        self.wall_offset.valueChanged.connect(self._on_change)
        self.choices["cutout"].currentIndexChanged.connect(self._cutout_type_changed)
        self.choices["cutout_shape"].currentIndexChanged.connect(self._cutout_type_changed)
        self.cutout_size.currentIndexChanged.connect(self._cutout_size_changed)
        self.run_wall.currentIndexChanged.connect(self._on_change)
        for combo in self.material_inputs.values():
            combo.currentTextChanged.connect(self._on_change)
        for combo in (self.handle_input, self.handle_finish, self.drawer_handle_input, self.drawer_handle_finish):
            combo.currentIndexChanged.connect(self._on_change)
        self.sliding_choice.currentIndexChanged.connect(self._on_change)
        self.sliding_choice.currentIndexChanged.connect(lambda _: self._show_sliding_facts())
        self.gap_depth.currentIndexChanged.connect(self._on_change)
        for combo in self.system_inputs.values():
            combo.currentIndexChanged.connect(self._on_change)
        self.system_inputs["runner"].currentIndexChanged.connect(lambda _: self._show_runner_mount())
        for check in (self.plinth_back, self.leg_inset_toggle, self.slide_auto, self.auto_position, self.model_holes, self.sliding_soft_close,
                      self.corner_cleats, self.shelf_inset_toggle, self.cutout_centred, self.appliance_front, self.niche_two_doors,
                      self.top_overhang, self.bottom_overhang, *self.toggles.values()):
            check.toggled.connect(self._on_change)
        self.label_input.textChanged.connect(self._on_change)
        self.gap_map.toggled.connect(self._gap_toggled)
        self.door_map.selection_changed.connect(self._door_selection_changed)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        if event.type() in (QEvent.Type.FocusIn, QEvent.Type.Enter) and watched in self._help_of:
            self.show_help(self._help_of[watched])
        return False

    def show_help(self, key: str) -> None:
        if key in HELP:
            self.help_label.setText("ⓘ " + tr(HELP[key]))

    # ------------------------------------------------------------- values
    def _all_widgets(self) -> list[QWidget]:
        return [*self.inputs.values(), *self.position_inputs.values(), *self.choices.values(),
                *self.material_inputs.values(), *self.toggles.values(), self.drawer_mode, self.rotation_input,
                self.sliding_choice,
                self.base_kind, self.leg_gallery, self.leg_colour, self.leg_accent, self.plinth_back, self.support_mode,
                self.support_positions, self.leg_inset_toggle, self.drawer_heights,
                self.slide_auto, self.auto_position, self.label_input, self.handle_input,
                self.handle_gallery, self.handle_finish, self.drawer_handle_gallery, self.drawer_handle_input,
                self.drawer_handle_finish,
                self.model_holes, self.sliding_soft_close, self.bay_mode, self.shelf_mode, self.corner_doors, self.bay_widths,
                self.bay_shelves, self.shelf_spacing, self.shelf_layouts, self.drawer_bays, self.corner_cleats,
                self.shelf_inset_toggle, self.gap_depth,
                self.top_overhang, self.bottom_overhang,
                self.cutout_size,
                self.cutout_centred,
                self.run_wall, self.appliance_front, self.niche_heights, self.niche_two_doors, self.wall_choice,
                self.wall_offset, *self.system_inputs.values()]

    @property
    def corner_type(self) -> str:
        return self.choices["corner_type"].currentData()

    def worktop_offered(self) -> bool:
        """A worktop belongs on cabinets standing on the floor."""
        return self.position_inputs["z"].value() < WORKTOP_MAX_ELEVATION

    def cutout_offered(self) -> bool:
        return self.worktop_offered() and self.toggles["worktop"].isChecked() and self.corner_type == "none"

    def set_other_wall_offered(self, offered: bool) -> None:
        """The project has a corner cabinet with its corner on the left: a run can start on its other wall."""
        self._other_wall_offered = offered
        self._set_row_visible("run_wall", offered and self.auto_position.isChecked())

    def other_wall(self) -> bool:
        """The new cabinet goes on the other wall of the left-hand corner."""
        return self.row_visible("run_wall") and self.run_wall.currentData() == "other"

    def spec(self) -> Cabinet:
        return Cabinet(**self._values())

    def back_type(self) -> str:
        """The cabinet's back type the form gives ("bare", no back and no rail, is "none")."""
        chosen = self.choices["back_type"].currentData()
        return "none" if chosen == "bare" else chosen

    def _back_chosen(self) -> None:
        """Open with a rail chosen after "No back": the rail comes back at its usual height."""
        rail = self.inputs.get("back_rail_height")
        if rail is not None and self.choices["back_type"].currentData() == "none" and not rail.value():
            rail.setValue(BACK_RAIL_HEIGHT)

    def _values(self) -> dict[str, Any]:
        """The form's values as the cabinet's fields (not checked yet)."""
        values: dict[str, Any] = {key: box.value() for key, box in self.inputs.items() if key in CABINET_FIELDS}
        self._base_values(values)
        if not self.top_overhang.isChecked():
            for key in ("top_front_overhang", "top_left_overhang", "top_right_overhang", "top_back_overhang"):
                values[key] = 0
        mode = self.drawer_mode.currentData()
        count = int(values.get("drawer_count", 0) or 0)
        each = mode == "each" and count > 1
        # Each drawer its own: a whole front of drawers, unless shelves or doors share the cabinet with them (then
        # the drawer height is the common share of the drawers left at 0).
        if mode == "auto" or (each and not self._drawers_share()):
            values["drawer_height"] = 0
        values["drawer_heights"] = self.drawer_heights.values()[:count] if each else ()
        if self.slide_auto.isChecked():
            values["drawer_slide_length"] = 0
        values.update({key: segmented.currentData() for key, segmented in self.choices.items()})
        if values.get("back_type") == "bare":           # no back and no rail
            values["back_type"], values["back_rail_height"] = "none", 0
        if not self.bottom_overhang.isChecked() or values.get("bottom_mount") == "inside":
            for key in ("bottom_front_overhang", "bottom_left_overhang", "bottom_right_overhang"):
                values[key] = 0
        for key, sides in (("top_left_overhang", TOP_OVER_LEFT), ("top_right_overhang", TOP_OVER_RIGHT)):
            if values.get("top_mount") not in sides:
                values[key] = 0
        for key, sides in (("bottom_left_overhang", BOTTOM_UNDER_LEFT), ("bottom_right_overhang", BOTTOM_UNDER_RIGHT)):
            if values.get("bottom_mount") not in sides:
                values[key] = 0
        values.update({key: combo.currentText().strip() for key, combo in self.material_inputs.items()})
        values["back_split_sizes"] = self.back_split_sizes.text().strip()
        # The domain keeps the spacing only for a bar handle.
        self._handle_values(values)
        values["model_holes"] = self.model_holes.isChecked()
        values["sliding_soft_close"] = self.sliding_soft_close.isChecked()
        choice = self.sliding_choice.currentData() or "generic:bottom"
        if choice.startswith("generic:"):
            values["sliding_system"], values["sliding_maker"] = choice.split(":", 1)[1], None
        else:
            maker = self._sliding_maker(choice)
            values["sliding_system"], values["sliding_maker"] = (maker.carrier, maker) if maker else ("bottom", None)
        from mobilya.domain.sliding import spec_from
        system = SLIDING_SYSTEMS[values["sliding_system"]]
        overlap = (spec_from(values["sliding_maker"], system) if values["sliding_maker"] else system).overlap
        if values.get("sliding_overlap") == overlap:
            values["sliding_overlap"] = 0               # the system's own: one way to write it
        partitions = int(values["partition_count"])
        values["bay_widths"] = self.bay_widths.values() if partitions and self.bay_mode.currentData() == "given" else ()
        values["bay_shelves"] = self.bay_shelves.values() if partitions and \
            self.shelf_mode.currentData() == "different" else ()
        values["shelf_layouts"] = ()
        if self._shelf_layout_mode():
            values["shelf_layouts"] = self.shelf_layouts.layouts()[:partitions + 1]
            values["bay_shelves"] = ()
        if self.corner_type == "l_shape":
            values["door_count"] = self.corner_doors.currentData()
        for key in FILLERS:
            if not self.toggles[key].isChecked() or not self.row_visible(f"{key}_toggle"):
                values[key] = 0
        for key in END_PANELS:
            values[key] = self.toggles[key].isChecked() and self.row_visible(key)
        for key in ("worktop_back_overhang", "worktop_end_overhang", "end_panel_thickness"):
            if not self.row_visible(key):
                values[key] = 0          # a hidden overhang does not apply (an L corner, no worktop, no end panel)
        if not self.toggles["worktop"].isChecked() or not self.worktop_offered():
            values["worktop_thickness"] = 0
        if not self.cutout_offered():
            values["cutout"] = "none"
        if self.cutout_centred.isChecked():
            values["cutout_position"] = 0
        if values.get("cutout") == "none":
            values["cutout_shape"] = "rect"
        elif values.get("cutout_shape") == "round":
            values["cutout_depth"] = values["cutout_width"]     # November 2026: a circle is as deep as it is wide
        values["drawer_bays"] = self.drawer_bays.values() if partitions and values["drawer_count"] else ()
        values["corner_cleats"] = self.corner_cleats.isChecked()
        if not self.shelf_inset_toggle.isChecked():
            values["shelf_inset"] = 0
        values["overrides"] = self._overrides
        values["gap_doors"] = self._valid_gap_doors(values)
        values["gap_drawers"] = self._valid_gap_drawers(values)
        values["gap_fittings"] = self._valid_gap_fittings(values, values["gap_drawers"])
        values["gap_drawer_depth"] = self.gap_depth.currentData() if values["gap_drawers"] else 0
        values["hinge_system"] = self.system_value("hinge")
        values["hole_template"] = self.hole_template.currentData() or ""
        uses_own = values.get("connector") == OWN or any(
            str(line).endswith("connector=own") for line in (values.get("overrides") or ()))
        values["own_connector"] = (self.own_connector.currentData() or "") if uses_own else ""
        values["runner_system"] = self.system_value("runner")
        self._box_values(values)
        self._kitchen_values(values)
        for key, value in list(values.items()):
            if isinstance(value, float) and value.is_integer():
                values[key] = int(value)
        return values

    def _box_values(self, values: dict[str, Any]) -> None:
        """November 2026: a metal drawer box's height, load and colour; its lowest height and first colour are written
        as "" (the cabinet's default), and nothing at all without a metal drawer box."""
        runner = values.get("runner_system")
        box = runner.box if runner is not None else None
        if box is None:
            values.update(box_height="", box_load=40, box_colour="")
            return
        if values.get("box_height") == box.heights[0].key:
            values["box_height"] = ""
        if box.colours and values.get("box_colour") == box.colours[0][0]:
            values["box_colour"] = ""

    def _kitchen_values(self, values: dict[str, Any]) -> None:
        """Stage K: the appliance a unit holds stays; its niche and front follow the form."""
        kept = dict(self._kitchen)
        values.update(kept)
        if self.is_slot():
            values["door_count"] = 1 if self.appliance_front.isChecked() else 0
        if self.has_niche():
            values["niche_heights"] = self.niche_heights.values()
            two_doors = self.niche_two_doors.isChecked() and values["niche_front"] == "door"
            values["niche_split"] = self.inputs["niche_split"].value() if two_doors else 0
        else:
            values["niche_heights"] = ()
        appliance = kept.get("cutout_appliance", "")
        if appliance and (values.get("cutout") == "none" or not appliance.startswith(values.get("cutout", "-"))):
            values["cutout_appliance"] = ""     # the hob or sink goes with its own kind of cut-out

    @property
    def overrides(self) -> tuple:
        """The part exceptions of the cabinet in the form (kept through every form change and template)."""
        return self._overrides

    def _valid_gap_drawers(self, values: dict[str, Any]) -> tuple:
        """The chosen gap drawers whose gap the form's cabinet still has (fewer bays or shelves drop the others)."""
        if values.get("corner_type", "none") != "none" or self.is_slot():
            return ()
        bays = int(values["partition_count"]) + 1
        shelves = self._form_bay_shelves(values, bays)
        kept = []
        for code in self._gap_drawers:
            bay, gap = code // GAP_CODE, code % GAP_CODE
            if 1 <= bay <= bays and 1 <= gap <= int(shelves[bay - 1]) + 1:
                kept.append(code)
        return tuple(kept)

    def _valid_gap_fittings(self, values: dict[str, Any], drawers: tuple) -> tuple:
        """The fittings in gaps the form's cabinet still has and no drawer took."""
        if values.get("corner_type", "none") != "none" or self.is_slot():
            return ()
        bays = int(values["partition_count"]) + 1
        shelves = self._form_bay_shelves(values, bays)
        kept = []
        for text in self._gap_fittings:
            code = int(text.partition(":")[0])
            bay, gap = code // GAP_CODE, code % GAP_CODE
            if 1 <= bay <= bays and 1 <= gap <= int(shelves[bay - 1]) + 1 and code not in drawers:
                kept.append(text)
        return tuple(kept)

    def _valid_gap_doors(self, values: dict[str, Any]) -> tuple:
        """The doors of the map whose bays the form's cabinet still has (fewer bays drop the others)."""
        if values.get("corner_type", "none") != "none" or self.is_slot():
            return ()
        bays = int(values["partition_count"]) + 1
        from mobilya.domain.cabinet import gap_door_span
        return tuple(code for code in self._gap_doors if gap_door_span(code)[1] < bays)

    def _door_map_cabinet(self) -> Cabinet | None:
        """The form's cabinet for the door and gap maps. When some of its map doors, gap drawers or fittings no longer
        fit (fewer shelves or bays, a drawer too deep behind a door), only those are left out, one by one, and the
        map's note says which and why; None when the cabinet fails without them too."""
        try:
            return self.spec()
        except (ValueError, KeyError, TypeError):
            pass
        from mobilya.services import door_map
        kept = self._gap_doors, self._gap_drawers, self._gap_fittings
        try:
            self._gap_doors = self._gap_drawers = self._gap_fittings = ()
            base = self.spec()
        except (ValueError, KeyError, TypeError):
            return None
        finally:
            self._gap_doors, self._gap_drawers, self._gap_fittings = kept
        cabinet, dropped = door_map.fit(base, *kept)
        gone = door_map.roles(base, kept[0]) - door_map.roles(base, cabinet.gap_doors)
        self._overrides = tuple(o for o in self._overrides if o.role not in gone)    # their own settings go with them
        self._gap_doors, self._gap_drawers, self._gap_fittings = \
            cabinet.gap_doors, cabinet.gap_drawers, cabinet.gap_fittings
        doors = [text for field, text in dropped if field == "gap_doors"]
        others = [text for field, text in dropped if field != "gap_doors"]
        if doors:
            self.door_map_note.setText("⚠ " + "\n⚠ ".join(doors))
        if others:
            self.gap_note.setText("⚠ " + "\n⚠ ".join(others))
        self.fronts_note.setText("⚠ " + "\n⚠ ".join(doors + others) if doors or others else "")
        try:
            return self.spec()
        except (ValueError, KeyError, TypeError):
            return cabinet

    def _refresh_door_map(self) -> None:
        self.door_map.set_cabinet(self._door_map_cabinet())
        self._door_selection_changed()

    def _door_map_action(self, action: str) -> None:
        """A button under the door map: a door over the selection, a door on each, merge, split (into gaps, rows or
        bays) or remove. What cannot be done says why; drawers a new door closes in front are named."""
        from dataclasses import replace
        from mobilya.services import door_map
        cabinet = self._door_map_cabinet()
        if cabinet is None:
            self.door_map_note.setText("⚠ " + tr("The cabinet has an error; correct it first, then edit the door "
                                                 "map."))
            return
        function = {"add": door_map.add_merged, "each": door_map.add_each, "merge": door_map.merge,
                    "split": door_map.split, "remove": door_map.remove,
                    "rows": lambda c, s: door_map.split(c, s, "rows"),
                    "columns": lambda c, s: door_map.split(c, s, "columns")}[action]
        try:
            codes = function(cabinet, self.door_map.selected)
            overrides = door_map.kept_overrides(cabinet, codes)
            replace(cabinet, gap_doors=codes, overrides=overrides)      # the cabinet's own checks
        except ValueError as exc:
            self.door_map_note.setText("⚠ " + str(exc))
            return
        behind = door_map.behind_text(door_map.behind(cabinet, codes))
        self._gap_doors, self._overrides = codes, overrides
        self.door_map_note.setText("⚠ " + behind if behind else
                                   tr("Door map changed. Click a door to set it inside the opening or over the edges "
                                      "and to choose its hinge edge."))
        self._on_change()

    def _door_selection_changed(self) -> None:
        """One door selected: its fit, one door or two, and its hinge edge (only the edges it can hang on; a pair
        hangs on its outer edges) are offered."""
        doors = self.door_map.selected_doors()
        spans = {leaf.span for leaf in doors}
        single = len(spans) == 1 and set(self.door_map.selected) == set(
            self.door_map.cabinet.gap_door_cells(doors[0].span) or ()) if self.door_map.cabinet is not None else False
        paired = bool(single) and any(leaf.pair for leaf in doors)
        for key in ("gap_door_fit", "gap_door_leaves"):
            self._set_row_visible(key, bool(single) and self.row_visible("gap_doors"))
        self._set_row_visible("gap_door_hinge", bool(single) and not paired and self.row_visible("gap_doors"))
        selection = bool(self.door_map.selected)
        for key, button in self.door_buttons.items():
            button.setEnabled(selection)
        self._set_row_visible("gap_doors_buttons", selection and self.row_visible("gap_doors"))
        if not single:
            return
        from mobilya.services.overrides import _hinge_sides
        leaf = doors[0]
        cabinet = self.door_map.cabinet
        self._quiet(self.door_fit, lambda: self.door_fit.setCurrentIndex(self.door_fit.findData(leaf.fit)))
        self._quiet(self.door_leaves, lambda: self.door_leaves.setCurrentIndex(
            self.door_leaves.findData(2 if paired else 1)))
        self._quiet(self.door_hinge, lambda: self.door_hinge.set_available(set(_hinge_sides(cabinet, leaf))))
        self._quiet(self.door_hinge, lambda: self.door_hinge.setCurrentIndex(self.door_hinge.findData(leaf.hinge_side)))

    def _door_setting(self, key: str, value: Any) -> None:
        """The fit or the hinge edge of the selected door: one of its own settings (an exception, like This part)."""
        if self._loading:
            return
        doors = self.door_map.selected_doors()
        cabinet = self.door_map.cabinet
        if not doors or len({leaf.span for leaf in doors}) != 1 or cabinet is None \
                or all(getattr(leaf, key) == value for leaf in doors):
            return
        from mobilya.services import overrides as ov
        try:                                # a pair: both leaves alike
            changed = ov.change(cabinet, [(leaf.role, key, value) for leaf in doors])
        except ValueError as exc:
            self.door_map_note.setText("⚠ " + str(exc))
            self._door_selection_changed()
            return
        self._overrides = changed.overrides
        self._on_change()

    def _door_pair(self, two: bool) -> None:
        """The selected door of the map made two doors meeting in its middle, or one door again."""
        if self._loading:
            return
        from dataclasses import replace
        from mobilya.services import door_map
        cabinet = self._door_map_cabinet()
        if cabinet is None or not self.door_map.selected:
            return
        try:
            codes = door_map.pair(cabinet, self.door_map.selected, two)
            overrides = door_map.kept_overrides(cabinet, codes)
            replace(cabinet, gap_doors=codes, overrides=overrides)      # the cabinet's own checks
        except ValueError as exc:
            self.door_map_note.setText("⚠ " + str(exc))
            self._door_selection_changed()
            return
        self._gap_doors, self._overrides = codes, overrides
        self.door_map_note.setText(tr("Two doors meeting in the middle, hinged on the outer edges.") if two else
                                   tr("One door again."))
        self._on_change()

    def _gap_toggled(self, bay: int, gap: int) -> None:
        """A click on the gap map: what the chosen kind puts into that gap (a drawer or a fitting), or out of it; a
        gap holds one thing, so the new one takes the place of what was there."""
        code = (bay + 1) * GAP_CODE + gap
        kind = self.gap_kind.currentData()
        fittings = {int(t.partition(":")[0]): t.partition(":")[2] for t in self._gap_fittings}
        drawers = set(self._gap_drawers)
        if kind == "drawer":
            drawers ^= {code}
            fittings.pop(code, None)
        elif fittings.get(code) == kind:
            del fittings[code]
        else:
            fittings[code] = kind
            drawers.discard(code)
        self._gap_drawers = tuple(sorted(drawers))
        self._gap_fittings = tuple(f"{c}:{k}" for c, k in sorted(fittings.items()))
        # A drawer put behind a door is an inner drawer, not a drawer with its own front under the door: say so.
        from mobilya.services.door_map import behind_text
        shown = self.gap_map.cabinet
        inner = code in drawers and shown is not None and bool(shown.door_over(bay, gap))
        self.gap_note.setText("⚠ " + behind_text([(bay, gap)]) if inner else GAP_MAP_HINT())
        self._on_change()

    def _refresh_gap_map(self) -> None:
        """The gap map shows the form's cabinet (its shelves as built) and its gap drawers; what no longer fits is
        left out with a note (``_door_map_cabinet``)."""
        cabinet = self._door_map_cabinet()
        if cabinet is not None:
            self._gap_drawers = cabinet.gap_drawers      # a gap the cabinet no longer has loses its drawer
            self._gap_fittings = cabinet.gap_fittings
        from mobilya.domain.interior import slots as fitting_slots
        self.gap_map.set_cabinet(cabinet, cabinet.gap_drawer_slots() if cabinet is not None else (),
                                 cabinet.gap_door_slots() if cabinet is not None else (),
                                 fitting_slots(cabinet) if cabinet is not None else {})

    def clear_overrides(self) -> None:
        """A new cabinet starts from the rules alone."""
        self._overrides = ()

    def is_slot(self) -> bool:
        return self._kitchen.get("unit_type") == "gap"

    def has_niche(self) -> bool:
        return bool(self._niche_count)

    # --- October 2026: hole templates ----------------------------------------------------------------------
    def _fill_presets(self) -> None:
        """The built-in templates by what they are for (October 2026): a heading for each group (not chosen) and its
        cabinets; a group without templates yet shows no heading."""
        selector = self.preset_selector
        for group, keys in GROUPS:
            if not keys:
                continue
            selector.addItem(f"— {tr(group)} —", GROUP + group)
            item = selector.model().item(selector.count() - 1)
            if item is not None:
                item.setEnabled(False)
            for key in keys:
                if key == SEPARATOR:
                    selector.insertSeparator(selector.count())
                    continue
                preset = PRESETS_BY_KEY[key]
                selector.addItem(preset.title, key)
                selector.setItemData(selector.count() - 1, preset.summary, Qt.ItemDataRole.ToolTipRole)
        self.builtin_count = selector.count()          # the workshop's own templates follow (ui.own_templates)
        selector.setCurrentIndex(selector.findData(PRESETS[0].key))

    def set_own_connectors(self, connectors: list) -> None:
        """The workshop's own connectors in the list (the cabinet's own copy stays chosen)."""
        self._own_connectors = list(connectors)
        self._fill_own_connectors(self.own_connector.currentData() or "")

    def _fill_own_connectors(self, current: str) -> None:
        from mobilya.domain.connectors import read
        combo = self.own_connector
        combo.blockSignals(True)
        combo.clear()
        for connector in self._own_connectors:
            combo.addItem(connector.name, connector.text())
        if current and combo.findData(current) < 0:
            combo.addItem(tr("{name} (this cabinet's copy)", name=read(current).name), current)
        if not combo.count():
            combo.addItem(tr("None yet: press Connectors… to describe one"), "")
        combo.setCurrentIndex(max(0, combo.findData(current)) if current else 0)
        combo.blockSignals(False)

    def set_hole_templates(self, templates: list) -> None:
        """The workshop's hole templates in the list (the cabinet's own copy stays chosen)."""
        self._hole_templates = list(templates)
        self._fill_hole_templates(self.hole_template.currentData() or "")

    def _fill_hole_templates(self, current: str) -> None:
        from mobilya.domain.hole_templates import read
        combo = self.hole_template
        combo.blockSignals(True)
        combo.clear()
        combo.addItem(tr("Freeniture template"), "")
        for template in self._hole_templates:
            combo.addItem(template.name, template.text())
        if current and combo.findData(current) < 0:
            own = read(current)
            combo.addItem(tr("{name} (this cabinet's copy)", name=own.name), current)
        combo.setCurrentIndex(max(0, combo.findData(current)))
        combo.blockSignals(False)
        self._show_hole_template()

    def _show_hole_template(self) -> None:
        """The chosen template's rule for the cabinet's connector (and for its shelf pins), in words."""
        from mobilya.domain.hole_templates import freeniture_template, read
        template = read(self.hole_template.currentData() or "") or freeniture_template()
        kind = self.choices["connector"].currentData() if "connector" in self.choices else "minifix"
        own = None
        if kind == OWN:
            from mobilya.domain.connectors import read as read_connector
            own = read_connector(self.own_connector.currentData() or "") if hasattr(self, "own_connector") else None
            if own is None:
                self.hole_template_note.setText("")
                return
            kind = own.kind
        lines = [tr("No connectors: nothing is drilled for the carcass joints.") if kind == NO_CONNECTOR else
                 template.describe(kind, own)]
        if "shelf_support" in self.choices and self.choices["shelf_support"].currentData() == "pins":
            lines.append(template.describe("shelf_pin"))
        self.hole_template_note.setText("\n".join(lines))

    def _hole_template_chosen(self, _index: int = 0) -> None:
        self._show_hole_template()
        self._on_change()

    def set_material_names(self, names: list[str]) -> None:
        """Stage F: the material lists after a material library was added or left out; typed names stay."""
        for combo in self.material_inputs.values():
            text = combo.currentText()
            combo.blockSignals(True)
            combo.clear()
            combo.addItems([material_label(name) for name in names])
            combo.setCurrentText(text)
            combo.blockSignals(False)
        self.refresh_material_stock()

    # --- October 2026: the materials beside the board stock ------------------------------------
    def _material_row(self, form: Any, key: str, label: str, names: list[str]) -> None:
        """A material with its thickness and what the stock holds of it."""
        combo = NoWheelCombo()
        combo.setEditable(True)
        combo.addItems([material_label(name) for name in names])
        self.material_inputs[key] = combo
        self._add_row(form, tr(label), self._with_chooser(key, tr(label)), key, [combo])
        self._number(form, MATERIAL_THICKNESS[key])
        self._stock_note(form, key)

    def _with_chooser(self, key: str, title: str) -> QWidget:
        """November 2026: a material's list with a "Choose…" button beside it: the material picker (colours,
        the recent and the project's materials first, a search)."""
        holder = QWidget()
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        row.addWidget(self.material_inputs[key], 1)
        button = QToolButton()
        button.setText("…")
        button.setObjectName("chooser")
        button.setToolTip(tr("Choose from the material list (colours, search, the recent ones first)"))
        button.setAccessibleName(tr("Choose a material"))
        button.setMinimumSize(30, 28)
        button.clicked.connect(lambda _=False, k=key, t=title: self.choose_material(k, t))
        button.hide()                   # until the panel gives the list (``set_material_picker``)
        row.addWidget(button)
        self.material_choosers = getattr(self, "material_choosers", {})
        self.material_choosers[key] = button
        return holder

    def set_material_picker(self, source: Any) -> None:
        """The pickers' list (``material_picker.MaterialSource``): the "Choose…" buttons beside the materials."""
        self._picker_source = source
        for button in getattr(self, "material_choosers", {}).values():
            button.setVisible(source is not None)

    def choose_material(self, key: str, title: str = "") -> str:
        """The material picker for one material of the form; the one chosen goes into its field."""
        source = getattr(self, "_picker_source", None)
        if source is None:
            return ""
        from mobilya.ui.material_picker import choose
        combo = self.material_inputs[key]
        thickness = self.inputs.get(MATERIAL_THICKNESS.get(key, ""))
        value = thickness.value() if thickness is not None and thickness.value() else None
        name = choose(self.window(), source, title or tr("Choose a material"), combo.currentText().strip(),
                      [value] if value else [],
                      tr("For this cabinet. Material management changes every cabinet at once."))
        if name:
            combo.setCurrentText(material_label(name))
        return name

    def _stock_note(self, form: Any, key: str) -> None:
        note = hint_label("")
        self.stock_notes[key] = note
        form.addRow("", note)
        self.material_inputs[key].currentTextChanged.connect(lambda _t, k=key: self._show_stock_note(k))
        thickness = self.inputs.get(MATERIAL_THICKNESS[key])
        if thickness is not None:
            thickness.valueChanged.connect(lambda _v, k=key: self.refresh_material_stock(k))

    def set_material_source(self, source: Any) -> None:
        """``source(thicknesses)`` -> (name, colour, stock note, in stock) of every material (the panel's catalogue
        and stock): the material lists show the stock's first, with their colour, and what it holds under each."""
        self._material_source = source
        self.refresh_material_stock()

    def refresh_material_stock(self, key: str | None = None) -> None:
        if not callable(self._material_source):
            return
        from mobilya.ui.material_manager import fill_materials
        for name in ([key] if key else list(self.material_inputs)):
            combo, thickness = self.material_inputs[name], self.inputs.get(MATERIAL_THICKNESS.get(name, ""))
            rows = self._material_source([thickness.value()] if thickness is not None and thickness.value() else [])
            self._notes = getattr(self, "_notes", {})
            self._notes[name] = fill_materials(combo, rows, combo.currentText())
            self._show_stock_note(name)

    def _show_stock_note(self, key: str) -> None:
        note = self.stock_notes.get(key)
        if note is None or not callable(self._material_source):
            return
        text = self.material_inputs[key].currentText().strip()
        note.setText(getattr(self, "_notes", {}).get(key, {}).get(text.casefold(), tr("not in the material list"))
                     if text else "")

    # --- stage F: supplier systems ----------------------------------------------------------
    def set_systems(self, hinges: list, runners: list, sliding: list = ()) -> None:
        """The hinge, runner and sliding door systems of the user's catalogue (shipped libraries and the workshop's
        own)."""
        self._systems = {"hinge": list(hinges), "runner": list(runners), "sliding": list(sliding)}
        for kind in self.system_inputs:
            self._fill_systems(kind, self.system_key(kind))
        self._fill_sliding(self.sliding_choice.currentData() or "")
        self._apply_rules()
        self._refresh()

    def _fill_systems(self, kind: str, key: str) -> None:
        combo = self.system_inputs[kind]
        combo.blockSignals(True)
        combo.clear()
        combo.addItem(tr("Freeniture standard (no maker)"), "")
        order = (lambda s: (MOUNTS.index(s.mount) if s.mount in MOUNTS else 9, s.brand.casefold(),
                            s.title.casefold())) if kind == "runner" else \
            (lambda s: (s.brand.casefold(), s.title.casefold()))
        for system in sorted(self._systems[kind], key=order):
            combo.addItem(system.title, system.key)
            combo.setItemData(combo.count() - 1, "; ".join(src.text for src in system.sources),
                              Qt.ItemDataRole.ToolTipRole)
        loaded = self._loaded_systems[kind]
        if loaded is not None and combo.findData(loaded.key) < 0:
            # A cabinet drawn with a system this catalogue does not have (another workshop's file): kept as it is.
            combo.addItem(tr("{system} (kept from the file)", system=loaded.title), loaded.key)
        combo.setCurrentIndex(max(0, combo.findData(key)))
        combo.blockSignals(False)
        if kind == "runner":
            self._show_runner_mount()

    def _runner_of(self, key: str) -> Any:
        loaded = self._loaded_systems.get("runner")
        if loaded is not None and loaded.key == key:
            return loaded
        return suppliers.find(self._systems.get("runner", ()), key) if key else None

    def _show_runner_mount(self) -> None:
        """The runner tiles show the chosen system's kind (Freeniture's standard runs on the sides)."""
        if not hasattr(self, "runner_mount"):
            return
        runner = self._runner_of(self.system_key("runner"))
        mount = runner.mount if runner is not None else "side"
        if self.runner_mount.currentData() != mount:
            self._quiet(self.runner_mount, lambda: self.runner_mount.setCurrentIndex(
                max(0, self.runner_mount.findData(mount))))

    def _runner_mount_chosen(self) -> None:
        """Another kind of runner: the first system of that kind in the list (Freeniture's standard for the sides)."""
        mount = self.runner_mount.currentData()
        combo = self.system_inputs["runner"]
        current = self._runner_of(self.system_key("runner"))
        if (current.mount if current is not None else "side") == mount:
            return
        for index in range(combo.count()):
            runner = self._runner_of(combo.itemData(index) or "")
            if (runner.mount if runner is not None else "side") == mount:
                combo.setCurrentIndex(index)
                return
        self._show_runner_mount()                   # no system of that kind in the catalogue: the tile goes back

    def _fill_sliding(self, current: str) -> None:
        """Freeniture's generic system of the track type chosen (said to be unconfirmed), then the makers' systems of
        that type Freeniture builds; one it does not build yet is listed greyed out with the reason. November 2026:
        the list follows the track type (top-hung or bottom-running); a system of the other type chooses that type."""
        combo = self.sliding_choice
        maker = self._sliding_maker(current) if current and not current.startswith("generic:") else None
        carrier = current.split(":", 1)[1] if current.startswith("generic:") else \
            maker.carrier if maker is not None else (self.sliding_carrier.currentData() or "bottom")
        if self.sliding_carrier.currentData() != carrier:
            self._quiet(self.sliding_carrier, lambda: self.sliding_carrier.setCurrentIndex(
                max(0, self.sliding_carrier.findData(carrier))))
        combo.blockSignals(True)
        combo.clear()
        for key, system in SLIDING_SYSTEMS.items():
            if system.carrier == carrier:
                combo.addItem(tr("Freeniture generic · {system} (check with your catalogue)", system=tr(system.name)),
                              f"generic:{key}")
        makers = sorted(self._systems.get("sliding", ()), key=lambda s: (s.brand.casefold(), s.title.casefold()))
        loaded = self._loaded_systems.get("sliding")
        if loaded is not None and all(s.key != loaded.key for s in makers):
            makers.append(loaded)               # a file's own system, kept as it is
        makers = [m for m in makers if m.carrier == carrier]
        for system in makers:
            combo.addItem(system.title, system.key)
            index = combo.count() - 1
            why = system.buildable
            tip = "; ".join(src.text for src in system.sources)
            combo.setItemData(index, (why + "\n" + tip) if why else tip, Qt.ItemDataRole.ToolTipRole)
            if why:
                combo.model().item(index).setEnabled(False)
        combo.setCurrentIndex(max(0, combo.findData(current)))
        combo.blockSignals(False)
        self._show_sliding_facts()

    def _sliding_carrier_chosen(self) -> None:
        """Another track type: its generic system to start from (a maker of that type is one click away)."""
        self._fill_sliding(f"generic:{self.sliding_carrier.currentData()}")
        self._on_change()

    def _show_sliding_facts(self) -> None:
        """The chosen system in one line: how much lower than the opening the doors are, their overlap, the widths and
        weight it carries, how deep the tracks are."""
        from mobilya.domain.sliding import spec_from
        choice = self.sliding_choice.currentData() or "generic:bottom"
        if choice.startswith("generic:"):
            found = SLIDING_SYSTEMS[choice.split(":", 1)[1]]
        else:
            maker = self._sliding_maker(choice)
            found = spec_from(maker, SLIDING_SYSTEMS[maker.carrier]) if maker is not None else None
        if found is None:
            self.sliding_facts.setText("")
            return
        bits = [tr("door {low}–{high} mm wide", low=f"{found.min_width:g}", high=f"{found.max_width:g}"),
                tr("up to {weight} kg", weight=f"{found.max_weight:g}"),
                tr("overlap {overlap} mm", overlap=f"{found.overlap:g}"),
                tr("tracks {depth} mm deep", depth=f"{found.track_depth:g}"),
                tr("gaps {top} mm above, {bottom} mm below", top=f"{found.top:g}", bottom=f"{found.bottom:g}")]
        self.sliding_facts.setText(" · ".join(bits))

    def _sliding_maker(self, key: str) -> Any:
        loaded = self._loaded_systems.get("sliding")
        if loaded is not None and loaded.key == key:
            return loaded
        return suppliers.find(self._systems.get("sliding", ()), key)

    def system_key(self, kind: str) -> str:
        return self.system_inputs[kind].currentData() or ""

    def system_value(self, kind: str) -> Any:
        """The chosen system: the cabinet's own copy while its key is chosen (a library update never changes a
        cabinet behind the user's back), else the catalogue's; None = Freeniture's generic hardware."""
        key = self.system_key(kind)
        if not key:
            return None
        loaded = self._loaded_systems[kind]
        if loaded is not None and loaded.key == key:
            return loaded
        return suppliers.find(self._systems[kind], key)

    def set_system_keys(self, hinge: str | None = None, runner: str | None = None) -> None:
        """Choose systems by key (the user's default for new cabinets); an unknown key is left as it is."""
        for kind, key in (("hinge", hinge), ("runner", runner)):
            combo = self.system_inputs[kind]
            index = combo.findData(key) if key is not None else -1
            if index >= 0:
                self._quiet(combo, lambda c=combo, i=index: c.setCurrentIndex(i))
        self._apply_rules()
        self._refresh()

    def _update_system_notes(self) -> None:
        """What the chosen systems do for this cabinet: article, boring distance and plate; runner length."""
        from mobilya.domain.drilling import hinge_geometry
        texts = {"hinge": "", "runner": ""}
        if self.system_key("hinge") or self.system_key("runner"):
            try:
                spec = self.spec()
            except ValueError:
                spec = None
            if spec is not None and spec.hinge_system is not None and spec.door_leaves():
                system = spec.hinge_system
                setting = hinge_geometry(spec).setting
                article = system.article(spec.door_overlay, spec.hinge_angle, spec.handle_type == "push")
                plate = setting.plate.code if setting.plate else tr("the workshop's choice")
                texts["hinge"] = tr("{article}; boring distance {boring} mm; mounting plate {plate}.",
                                    article=article.code if article else tr("article number: ask the supplier"),
                                    boring=f"{setting.boring:g}", plate=plate)
                if setting.problem:
                    texts["hinge"] += " ⚠ " + setting.problem
            if spec is not None and spec.metal_box and spec.total_drawers:
                texts["runner"] = self._box_note(spec)
            elif spec is not None and spec.runner_system is not None and spec.drawer_count:
                runner = spec.runner_system
                length = spec.drawer_slide_length_resolved
                article = runner.article(length)
                box = next(p for p in spec.parts() if p.role.endswith("_side_l") and p.group == "drawer")
                texts["runner"] = tr("{article}; nominal length {length} mm; drawer boxes {box} mm long.",
                                     article=article.code if article else tr("article number: ask the supplier"),
                                     length=f"{length:g}", box=units.size(box.size[1]))
        arms = self._hinge_arms()
        if arms:
            texts["hinge"] = arms + (chr(10) + texts["hinge"] if texts["hinge"] else "")
        for kind, label in self.system_notes.items():
            label.setText(texts[kind])

    def _hinge_arms(self) -> str:
        """November 2026: the hinges this cabinet's doors take, chosen by how each door sits ("2 straight arm, 1 half
        crank"), in the workshop's words."""
        from mobilya.domain.drilling import HINGE_ARMS
        try:
            spec = self.spec()
        except ValueError:
            return ""
        if spec.door_system == "sliding" or not spec.door_leaves():
            return ""
        counts: dict[str, int] = {}
        for leaf in spec.door_leaves():
            arm = spec.hinge_arm(leaf)
            counts[arm] = counts.get(arm, 0) + 1
        found = ", ".join(f"{counts[arm]} × {tr(HINGE_ARMS[arm])}" for arm in ("full", "half", "inset") if arm in counts)
        return tr("Hinges by door: {arms} (chosen by how each door sits)", arms=found)

    @staticmethod
    def _box_note(spec: Cabinet) -> str:
        """November 2026: a metal drawer box in a few words: the package's article number, the bottom and the back."""
        runner = spec.runner_system
        box = runner.box
        length = spec.drawer_slide_length_resolved
        package = box.package(spec.box_load, length)
        code = box.fill(package[2], spec.drawer_box_thickness, runner.length_digit(length), spec.box_colour) \
            if package else ""
        bottom = next((p for p in spec.parts() if p.role.endswith("_bottom") and p.group == "drawer"), None)
        back = next((p for p in spec.parts() if p.role.endswith("_back") and p.group == "drawer"), None)
        text = tr("{article}; nominal length {length} mm.", article=code or tr("article number: ask the supplier"),
                  length=f"{length:g}")
        if bottom is not None and back is not None:
            text += " " + tr("Bottom {width} × {depth} mm, back {back} × {height} mm, {thickness} mm.",
                             width=units.size(bottom.size[0]), depth=units.size(bottom.size[1]),
                             back=units.size(back.size[0]), height=units.size(back.size[2]),
                             thickness=f"{spec.drawer_box_thickness:g}")
        return text

    def set_spec(self, spec: Cabinet) -> None:
        """Load a spec without emitting changes; keeps sensible values behind 'off' toggles."""
        self._loaded_systems = {"hinge": spec.hinge_system, "runner": spec.runner_system,
                                "sliding": spec.sliding_maker}
        self._fill_sliding(spec.sliding_maker.key if spec.sliding_maker is not None
                           else f"generic:{spec.sliding_system}")
        self._fill_hole_templates(spec.hole_template)
        self._fill_own_connectors(spec.own_connector)
        for kind, system in ((k, self._loaded_systems[k]) for k in self.system_inputs):
            self._fill_systems(kind, system.key if system is not None else "")
        self._kitchen = {key: getattr(spec, key) for key in KITCHEN_KEPT}
        self._overrides = spec.overrides
        self._gap_doors = spec.gap_doors
        self._gap_drawers = spec.gap_drawers
        self._gap_fittings = spec.gap_fittings
        self._niche_count = len(spec.niche_heights)
        self._loading = True
        widgets = self._all_widgets()
        for widget in widgets:
            widget.blockSignals(True)
        try:
            self._apply_ranges(spec.partition_count, spec.corner_type, spec.door_system == "sliding")
            # Stage G: the cut-out limits of the cabinet shown before never clip the values of this one (a hood
            # made by the kitchen step keeps its unused 760 mm cut-out width; the form was "changed" otherwise).
            for key in ("cutout_width", "cutout_depth", "cutout_position"):
                self.inputs[key].setRange(NUMBERS[key][1], NUMBERS[key][2])
            for key, box in self.inputs.items():
                value = getattr(spec, key)
                if key == "plinth_height" and not value:
                    value = box.value() if box.value() > 1 else DEFAULT_PLINTH_HEIGHT
                elif key in ("leg_top", "leg_bottom"):
                    continue                    # the leg's own sizes and ranges (_load_leg)
                elif key in ("leg_inset", "leg_edge") and not value:
                    continue                    # the model's rule (_refresh_base)
                elif key == "drawer_height" and not value:
                    value = box.value() if box.value() > 40 else DEFAULT_DRAWER_HEIGHT
                elif key == "drawer_slide_length" and not value:
                    value = box.value() if box.value() >= 250 else DEFAULT_SLIDE
                elif key in FILLERS and not value:
                    value = box.value() if box.value() > FILLER_RANGE[0] else DEFAULT_FILLER
                elif key == "worktop_thickness" and not value:
                    value = box.value() if box.value() > NUMBERS["worktop_thickness"][1] else DEFAULT_WORKTOP
                elif key == "shelf_inset" and not value:
                    value = box.value() if box.value() > 0 else DEFAULT_SHELF_INSET
                elif key == "end_panel_thickness" and not value:
                    value = spec.front_thickness        # November 2026: an own thickness starts from the doors'
                elif key == "sliding_overlap" and not value:
                    value = spec.sliding_spec.overlap
                box.setValue(value)
            self.shelf_inset_toggle.setChecked(spec.shelf_inset > 0)
            self.back_split_sizes.setText(spec.back_split_sizes)
            self.top_overhang.setChecked(any(spec.top_overhangs) or bool(spec.top_back_overhang))
            self.bottom_overhang.setChecked(any(spec.bottom_overhangs))
            depth = self.gap_depth.findData(spec.gap_drawer_depth)
            if depth < 0:       # a runner system's own length stays selectable
                self.gap_depth.addItem(f"{spec.gap_drawer_depth:g} mm", spec.gap_drawer_depth)
                depth = self.gap_depth.count() - 1
            self.gap_depth.setCurrentIndex(depth)
            self.base_kind.setCurrentIndex(self.base_kind.findData(spec.base_type if spec.plinth_height else "none"))
            self.leg_gallery.setCurrentIndex(self.leg_gallery.findData(spec.leg_model))
            self._load_leg(spec.leg_model, spec.leg_top, spec.leg_bottom, spec.leg_colour, spec.leg_accent)
            self.leg_inset_toggle.setChecked(bool(spec.leg_inset or spec.leg_edge))
            self.plinth_back.setChecked(spec.plinth_back)
            self.support_mode.setCurrentIndex(self.support_mode.findData(
                "given" if spec.plinth_support_positions else "equal"))
            self.support_positions.set_count(max(spec.plinth_supports, 1))
            self.support_positions.set_values(spec.plinth_support_centres or self._equal_supports(1))
            self.drawer_mode.setCurrentIndex(self.drawer_mode.findData(
                "each" if spec.drawer_heights else "auto" if spec.drawer_height == 0 else "fixed"))
            self.drawer_heights.set_count(spec.drawer_count)
            self.drawer_heights.set_values(spec.drawer_heights)
            self.slide_auto.setChecked(spec.drawer_slide_length == 0)
            for key, segmented in self.choices.items():
                segmented.setCurrentIndex(max(0, segmented.findData(getattr(spec, key))))
            if spec.back_type == "none" and not spec.back_rail_height and spec.body == "carcass":
                back = self.choices["back_type"]
                back.setCurrentIndex(back.findData("bare"))
            for key, combo in self.material_inputs.items():
                combo.setCurrentText(material_label(getattr(spec, key)))     # December 2026: in the interface's language
            self._load_handles(spec)    # knobs, profiles and push latches keep the last bar spacing
            self.model_holes.setChecked(spec.model_holes)
            self.sliding_soft_close.setChecked(spec.sliding_soft_close)
            for key in FILLERS:
                self.toggles[key].setChecked(bool(getattr(spec, key)))
            self.toggles["worktop"].setChecked(bool(spec.worktop_thickness))
            for key in END_PANELS:
                self.toggles[key].setChecked(bool(getattr(spec, key)))
            self.toggles["end_panel_own"].setChecked(bool(spec.end_panel_thickness))
            self.corner_doors.setCurrentIndex(1 if spec.corner_type == "l_shape" and spec.door_count else 0)
            self.corner_cleats.setChecked(spec.corner_cleats)
            self.drawer_bays.set_count(spec.partition_count + 1)
            self.drawer_bays.set_values(spec.drawer_bays)
            self.cutout_centred.setChecked(spec.cutout_position == 0)
            self.choices["cutout_shape"].setCurrentIndex(max(0, self.choices["cutout_shape"].findData(
                spec.cutout_shape)))
            self._fill_cutout_sizes(spec.cutout, (spec.cutout_width, spec.cutout_depth))
            bays = spec.partition_count + 1
            self.bay_mode.setCurrentIndex(self.bay_mode.findData("given" if spec.bay_widths else "equal"))
            self.shelf_mode.setCurrentIndex(self.shelf_mode.findData("different" if spec.bay_shelves else "same"))
            self.shelf_spacing.setCurrentIndex(self.shelf_spacing.findData("layout" if spec.shelf_layouts else "equal"))
            if not spec.is_corner and not spec.is_gap:
                self.shelf_layouts.set_layouts(tuple(spec.bay_layout(b) for b in range(spec.bay_count)))
            self.bay_widths.set_count(max(spec.partition_count, 1))
            self.bay_widths.set_values(spec.bay_widths or tuple(round(w) for w in spec.bay_clear_widths()))
            self.bay_shelves.set_count(bays)
            self.bay_shelves.set_values(spec.bay_shelves or (spec.shelf_count,) * bays)
            self.appliance_front.setChecked(bool(spec.is_gap and spec.door_count))
            self.niche_heights.set_count(max(len(spec.niche_heights), 1))
            if spec.niche_heights:
                self.niche_heights.set_values(spec.niche_heights)
            self.niche_two_doors.setChecked(bool(spec.niche_split))
            if not spec.niche_split:
                self.inputs["niche_split"].setValue(max(self.inputs["niche_split"].value(), 700))
            self._last_drawer_count = spec.drawer_count
            self._apply_rules()
        finally:
            for widget in widgets:
                widget.blockSignals(False)
            self._loading = False
        self._refresh()
        self.refresh_material_stock()

    # --- stage K: the walls of the room ------------------------------------------------------
    def set_walls(self, count: int) -> None:
        """The project has a room with `count` walls (0 = no room): cabinets go against its walls."""
        self._walls = int(count)
        self.wall_choice.blockSignals(True)
        self.wall_choice.set_available({"auto", "free", *range(1, count + 1)} if count else {"auto"})
        self.wall_choice.blockSignals(False)
        self._refresh()

    def wall(self) -> str | int:
        """"auto", a wall number or "free" (X/Y/rotation typed by hand); "free" without a room."""
        return self.wall_choice.currentData() if self._walls else "free"

    def set_wall(self, wall: str | int, offset: float = 0.0) -> None:
        for widget in (self.wall_choice, self.wall_offset):
            widget.blockSignals(True)
        self.wall_choice.setCurrentIndex(max(0, self.wall_choice.findData(wall)))
        self.wall_offset.setValue(offset)
        self._loaded_offset = (self.wall_offset.value(), float(offset))
        for widget in (self.wall_choice, self.wall_offset):
            widget.blockSignals(False)
        self._refresh()

    def offset(self) -> float:
        """The distance along the wall; exactly the cabinet's own while the box still shows it (rounded to 0.1)."""
        shown, exact = getattr(self, "_loaded_offset", (None, 0.0))
        value = self.wall_offset.value()
        return exact if shown is not None and abs(value - shown) < 1e-9 else value

    def set_identity(self, label: str, placement: dict[str, float], auto: bool) -> None:
        widgets = [self.label_input, self.auto_position, self.rotation_input, *self.position_inputs.values()]
        for widget in widgets:
            widget.blockSignals(True)
        self.label_input.setText(label)
        self.auto_position.setChecked(auto)
        for key, box in self.position_inputs.items():
            box.setValue(placement.get(key, 0.0))
        rotation = int(round(placement.get("rotation", 0.0))) % 360
        self.rotation_input.setCurrentIndex(max(0, self.rotation_input.findData(rotation)))
        for widget in widgets:
            widget.blockSignals(False)
        self._refresh()

    # ------------------------------------------------------------- rules
    def _quiet(self, widget: QWidget, action) -> None:
        widget.blockSignals(True)
        try:
            action()
        finally:
            widget.blockSignals(False)

    def _drawers_share(self) -> bool:
        """Shelves or doors share the cabinet with the drawers (the drawers are one zone of it)."""
        return self.inputs["shelf_count"].value() > 0 or self.inputs["door_count"].value() > 0

    def _drawer_count_changed(self, value: float) -> None:
        """First drawer: keep existing shelves/doors by choosing a fixed drawer height."""
        if self._loading:
            return
        if self._last_drawer_count == 0 and value > 0:
            keeps_others = self.inputs["shelf_count"].value() > 0 or self.inputs["door_count"].value() > 0
            self.drawer_mode.blockSignals(True)
            self.drawer_mode.setCurrentIndex(self.drawer_mode.findData("fixed" if keeps_others else "auto"))
            self.drawer_mode.blockSignals(False)
        self._last_drawer_count = int(value)

    # ------------------------------------------------------------------ the base and the legs (November 2026)
    def _raised(self) -> bool:
        return self.base_kind.currentData() != "none"

    def _base_values(self, values: dict[str, Any]) -> None:
        """The step's values as the cabinet's fields: a size or colour the model has as its usual one is left out (one
        way to write it)."""
        kind = self.base_kind.currentData()
        values["base_type"] = "plinth" if kind == "none" else kind
        if kind == "none":
            values["plinth_height"] = 0
        leg = LEG_MODELS[self.leg_gallery.currentData()]
        values["leg_model"] = leg.key
        for key, usual in (("leg_top", leg.top[2]), ("leg_bottom", leg.bottom[2])):
            values[key] = 0 if not usual or abs(values[key] - usual) < 1e-6 else values[key]
        colour, accent = self.leg_colour.currentData() or "", self.leg_accent.currentData() or ""
        values["leg_colour"] = "" if colour == leg.colours[0] else colour
        values["leg_accent"] = "" if not leg.accents or accent == leg.accents[0] else accent
        if not self.leg_inset_toggle.isChecked():
            values["leg_inset"] = values["leg_edge"] = 0
        if kind == "plinth_legs":           # the plinth's setback places the front legs
            values["leg_edge"] = 0
        values["plinth_back"] = self.plinth_back.isChecked()
        values["plinth_supports"] = int(values["plinth_supports"])
        given = values["plinth_supports"] and self.support_mode.currentData() == "given"
        values["plinth_support_positions"] = self.support_positions.values() if given else ()

    def _base_kind_changed(self, *_: Any) -> None:
        """A base starts from a height that suits it (no error trap); behind a plinth the legs are hidden ones."""
        if self._loading:
            return
        if self.base_kind.currentData() == "plinth_legs" and not LEG_MODELS[self.leg_gallery.currentData()].under_plinth:
            self._quiet(self.leg_gallery, lambda: self.leg_gallery.setCurrentIndex(
                self.leg_gallery.findData("adjustable")))
            self._load_leg("adjustable")
        self._fit_base_height()

    def _leg_model_changed(self, *_: Any) -> None:
        """Another leg starts from its usual sizes and its first colour, at a height it is made in."""
        if self._loading:
            return
        self._load_leg(self.leg_gallery.currentData())
        self._fit_base_height()

    def _fit_base_height(self) -> None:
        kind = self.base_kind.currentData()
        box = self.inputs["plinth_height"]
        if kind in ("legs", "plinth_legs"):
            low, high, usual = LEG_MODELS[self.leg_gallery.currentData()].heights
        elif kind == "plinth":
            low, high, usual = MIN_PLINTH, NUMBERS["plinth_height"][2], DEFAULT_PLINTH_HEIGHT
        else:
            return
        if not low - 1e-6 <= box.value() <= high + 1e-6:
            self._quiet(box, lambda: box.setValue(usual))

    def _load_leg(self, key: str, top: float = 0.0, bottom: float = 0.0, colour: str = "", accent: str = "") -> None:
        """The leg's size boxes (its ranges) and its colours."""
        leg = LEG_MODELS[key]
        upper, lower = leg_sizes(leg, top, bottom)
        for name, (low, high, usual), value in (("leg_top", leg.top, upper), ("leg_bottom", leg.bottom, lower)):
            box = self.inputs[name]
            if usual:
                self._quiet(box, lambda b=box, a=low, z=high, v=value: (b.setRange(a, z), b.setValue(v)))
        for combo, keys, chosen in ((self.leg_colour, leg.colours, colour), (self.leg_accent, leg.accents, accent)):
            combo.blockSignals(True)
            combo.clear()
            for finish in keys:
                combo.addItem(finish_icon(finish), finish_name(finish), finish)
            combo.setCurrentIndex(max(0, combo.findData(chosen)))
            combo.blockSignals(False)

    def _equal_supports(self, count: int) -> tuple:
        width = self.inputs["width"].value()
        return tuple(round(width * k / (count + 1)) for k in range(1, count + 1))

    def _refresh_base(self) -> None:
        kind = self.base_kind.currentData()
        legs, plinth = kind in ("legs", "plinth_legs"), kind in ("plinth", "plinth_legs")
        straight = self.corner_type == "none"
        key = self.leg_gallery.currentData()
        leg = LEG_MODELS[key]
        self._set_row_visible("plinth_height", kind != "none")
        self._set_label("plinth_height", tr(BASE_HEIGHT_LABELS["glide" if legs and key == "glide" else
                                                                kind if kind != "none" else "plinth"]))
        self._set_row_visible("plinth_setback", plinth)
        # Behind a clip-on plinth the legs follow the plinth: one setback for both, up to a limit.
        clip = kind == "plinth_legs"
        self._set_label("plinth_setback", tr("Plinth and legs set back") if clip else tr(NUMBERS["plinth_setback"][0]))
        box = self.inputs["plinth_setback"]
        most = MAX_CLIP_SETBACK if clip else NUMBERS["plinth_setback"][2]
        if box.maximum() != most:
            self._quiet(box, lambda: box.setMaximum(most))
        self._set_row_visible("plinth_back", plinth and straight)
        self._set_row_visible("plinth_back_setback", plinth and straight and self.plinth_back.isChecked())
        supports = kind == "plinth" and straight
        count = int(self.inputs["plinth_supports"].value())
        self._set_row_visible("plinth_supports", supports)
        self._set_row_visible("support_mode", supports and count > 0)
        given = supports and count > 0 and self.support_mode.currentData() == "given"
        if self.support_positions.count() != max(count, 1) and not given:
            self.support_positions.set_values(self._equal_supports(max(count, 1)))
        self.support_positions.set_count(max(count, 1))
        self._set_row_visible("plinth_support_positions", given)
        self.leg_gallery.offer({k for k, m in LEG_MODELS.items() if m.under_plinth} if kind == "plinth_legs"
                               else set(LEG_MODELS))
        for row in ("leg_model", "leg_preview", "leg_colour", "leg_inset_toggle"):
            self._set_row_visible(row, legs)
        mark = "Ø" if leg.round else "□"
        self._set_row_visible("leg_top", legs and bool(leg.top[2]))
        self._set_label("leg_top", f"{tr('Size at the top') if leg.bottom[2] else tr('Size')} ({mark})")
        self._set_row_visible("leg_bottom", legs and bool(leg.bottom[2]))
        self._set_label("leg_bottom", f"{tr('Size at the floor')} ({mark})")
        self._set_row_visible("leg_accent", legs and bool(leg.accents))
        self._set_row_visible("leg_inset", legs and self.leg_inset_toggle.isChecked())
        self._set_row_visible("leg_edge", legs and not clip and self.leg_inset_toggle.isChecked())
        self._set_row_visible("leg_rods", legs and key == "hairpin")
        if not legs:
            self.base_note.setText("")
            return
        top, bottom = (self.inputs[k].value() for k in ("leg_top", "leg_bottom"))
        colour, accent = self.leg_colour.currentData() or "", self.leg_accent.currentData() or ""
        height = self.inputs["plinth_height"].value()
        self.leg_picture.setPixmap(leg_pixmap(key, height, top, bottom, colour, accent, QSize(64, 88),
                                              rods=self.choices["leg_rods"].currentData()))
        low, high, _ = leg.heights
        self.leg_text.setText(f"<b>{model_name(key)}</b><br>{tr(leg.note)}<br>"
                              + tr("Made {low}–{high} mm high.", low=f"{low:g}", high=f"{high:g}"))
        self.base_note.setText(self._legs_text())

    def _legs_text(self) -> str:
        """Where the legs of the cabinet in the form stand (or why they cannot)."""
        from mobilya.domain.drilling import leg_positions
        try:
            spec = self.spec()
        except ValueError:              # the form's notice says why
            return ""
        points = leg_positions(spec)
        if not points:
            return ""
        if not self.leg_inset_toggle.isChecked():       # the boxes start from where the rule puts the legs
            inset = min(min(x, spec.width - x) for x, _ in points)
            edge = min(y for _, y in points)
            self._quiet(self.inputs["leg_inset"], lambda: self.inputs["leg_inset"].setValue(inset))
            self._quiet(self.inputs["leg_edge"], lambda: self.inputs["leg_edge"].setValue(edge))
        return tr("{count} legs; centres {inset} mm from the sides, {edge} mm from the front.", count=len(points),
                  inset=_mm(min(min(x, spec.width - x) for x, _ in points)), edge=_mm(min(y for _, y in points)))

    def _base_summary(self, height: float) -> str:
        kind = self.base_kind.currentData()
        if kind == "none":
            return tr("on the floor")
        if kind == "plinth":
            bits = [f"{base_name('plinth')} {_mm(height)} mm"]
            if self.plinth_back.isChecked() and self.row_visible("plinth_back"):
                bits.append(tr("back plinth"))
            supports = int(self.inputs["plinth_supports"].value())
            if supports and self.row_visible("plinth_supports"):
                bits.append(tr("{count} supports", count=supports))
            return " · ".join(bits)
        key = self.leg_gallery.currentData()
        bits = [f"{model_name(key)} {_mm(height)} mm", finish_name(self.leg_colour.currentData() or
                                                                   LEG_MODELS[key].colours[0])]
        if kind == "plinth_legs":
            bits.append(tr("behind a plinth"))
        return " · ".join(bits)

    def _corner_type_changed(self, *_: Any) -> None:
        """A corner unit starts from sizes that work: both arms long enough, a door left beside the blind part."""
        if self._loading:
            return
        kind = self.corner_type
        width, depth = self.inputs["width"], self.inputs["depth"]
        thickness, gap = self.inputs["front_thickness"].value(), self.inputs["front_gap"].value()
        if kind == "l_shape":
            arm = depth.value() + thickness + MIN_FRONT + 2 * gap
            for box in (width, self.inputs["corner_width"]):
                if box.value() < arm:
                    self._quiet(box, lambda b=box: b.setValue(max(900, arm)))
            self._quiet(self.corner_doors, lambda: self.corner_doors.setCurrentIndex(
                1 if self.inputs["door_count"].value() else 0))
        elif kind == "blind":
            blind = self.inputs["blind_width"]
            if blind.value() > width.value() - MIN_FRONT - 18:
                self._quiet(blind, lambda: blind.setValue(578))
            if width.value() - blind.value() < MIN_FRONT + self.inputs["panel_thickness"].value():
                self._quiet(width, lambda: width.setValue(blind.value() + 500))

    def _partitions_changed(self, value: float) -> None:
        """New bays start equal; per-bay shelf counts keep what was typed."""
        if self._loading:
            return
        count = int(value)
        try:
            equal = Cabinet(width=self.inputs["width"].value(), panel_thickness=self.inputs["panel_thickness"].value(),
                            partition_count=count).bay_clear_widths()
        except ValueError:
            equal = [MIN_BAY_WIDTH] * (count + 1)
        self.bay_widths.set_count(max(count, 1))
        self.bay_widths.set_values(tuple(round(w) for w in equal))
        shelves = list(self.bay_shelves.values()) + [int(self.inputs["shelf_count"].value())] * (count + 1)
        self.bay_shelves.set_count(count + 1)
        self.bay_shelves.set_values(tuple(shelves[:count + 1]))

    def _bay_mode_changed(self, *_: Any) -> None:
        if self._loading or self.bay_mode.currentData() != "given":
            return
        self._partitions_changed(self.inputs["partition_count"].value())

    def _shelf_layout_mode(self) -> bool:
        """The shelves stand at the gaps of the shelf layouts (the row is shown and chosen)."""
        return self.shelf_spacing.currentData() == "layout" and self.row_visible("shelf_spacing")

    def _form_bay_shelves(self, values: dict[str, Any], bays: int) -> list[int]:
        """The number of shelves of each bay of the form's cabinet."""
        if values.get("shelf_layouts"):
            from mobilya.domain import shelf_layout
            layouts = list(values["shelf_layouts"])
            return [shelf_layout.shelf_count(text) for text in layouts] + [0] * (bays - len(layouts))
        return list(values.get("bay_shelves", ())) or [int(values.get("shelf_count", 0))] * bays

    def _shelf_spacing_changed(self, *_: Any) -> None:
        """Gaps of my own starts from the shelves the cabinet has, at equal spacing."""
        if self._loading or self.shelf_spacing.currentData() != "layout":
            return
        from mobilya.domain import shelf_layout
        bays = int(self.inputs["partition_count"].value()) + 1
        counts = self.bay_shelves.values() if bays > 1 and self.shelf_mode.currentData() == "different" else ()
        counts = list(counts) or [int(self.inputs["shelf_count"].value())] * bays
        self.shelf_layouts.set_layouts(tuple(shelf_layout.equal(n) for n in counts))

    def _shelf_mode_changed(self, *_: Any) -> None:
        if self._loading or self.shelf_mode.currentData() != "different":
            return
        count = int(self.inputs["partition_count"].value())
        self.bay_shelves.set_count(count + 1)
        self.bay_shelves.set_values((int(self.inputs["shelf_count"].value()),) * (count + 1))

    # --- worktop cut-out -------------------------------------------------
    def _cutout_limits(self) -> tuple[float, float]:
        """(widest, deepest) cut-out this cabinet and worktop take."""
        v = {key: box.value() for key, box in self.inputs.items()}
        inside = v["width"] - 2 * v["panel_thickness"]
        depth = v["depth"] + v["front_thickness"] + v["worktop_overhang"] - 2 * MIN_CUTOUT_EDGE
        if self.choices["cutout_shape"].currentData() == "round":      # November 2026: a circle fits both ways
            inside = depth = min(inside, depth)
        return inside, depth

    def _fill_cutout_sizes(self, kind: str, wanted: tuple[float, float] | None = None) -> None:
        """Standard sizes of the chosen cut-out that fit, then 'Other size'; keeps the size when it can."""
        current = wanted or self.cutout_size.currentData() or (self.inputs["cutout_width"].value(),
                                                               self.inputs["cutout_depth"].value())
        width, depth = self._cutout_limits()
        shape = self.choices["cutout_shape"].currentData()
        self.cutout_size.blockSignals(True)
        self.cutout_size.clear()
        for w, d in cutout_sizes(kind, shape):
            if w <= width + 1e-6 and d <= depth + 1e-6:
                text = f"Ø{_mm(w)} mm" if shape == "round" else f"{_mm(w)} × {_mm(d)} mm"
                self.cutout_size.addItem(text, (w, d))
        self.cutout_size.addItem(tr("Other size"), None)
        index = self.cutout_size.findData(tuple(float(v) for v in current))
        if index < 0:
            index = self.cutout_size.count() - 1 if wanted else max(0, self.cutout_size.count() - 2)
        self.cutout_size.setCurrentIndex(index)
        self.cutout_size.blockSignals(False)
        self._cutout_size_changed()

    def _cutout_type_changed(self, *_: Any) -> None:
        if not self._loading:
            self._fill_cutout_sizes(self.choices["cutout"].currentData())

    def _cutout_size_changed(self, *_: Any) -> None:
        size = self.cutout_size.currentData()
        if size is not None:
            for key, value in zip(("cutout_width", "cutout_depth"), size):
                box = self.inputs[key]
                self._quiet(box, lambda b=box, v=value: b.setValue(v))
        if not self._loading:
            self._on_change()

    def _apply_cutout_ranges(self) -> None:
        """A cut-out stays between the cabinet sides and keeps worktop in front and behind: never an error."""
        if not self.cutout_offered() or self.choices["cutout"].currentData() == "none":
            for key in ("cutout_width", "cutout_depth", "cutout_position"):   # nothing to fit: keep the values
                box, (_, low, high, *_) = self.inputs[key], NUMBERS[key]
                self._quiet(box, lambda b=box, lo=low, hi=high: b.setRange(lo, hi))
            return
        width, depth = self._cutout_limits()
        for key, high in (("cutout_width", width), ("cutout_depth", depth)):
            box = self.inputs[key]
            self._quiet(box, lambda b=box, h=high: b.setMaximum(max(MIN_CUTOUT, h)))
        t = self.inputs["panel_thickness"].value()
        half = self.inputs["cutout_width"].value() / 2
        box = self.inputs["cutout_position"]
        low, high = t + half, self.inputs["width"].value() - t - half
        self._quiet(box, lambda: box.setRange(max(1.0, low), max(1.0, low, high)))

    def _slide_auto_toggled(self, automatic: bool) -> None:
        """Switching to a manual slide starts from the slide that fits this cabinet."""
        if automatic or self._loading:
            return
        self.slide_auto.blockSignals(True)
        self.slide_auto.setChecked(True)
        try:
            fitting = self.spec().drawer_slide_length_resolved
        except ValueError:
            fitting = 0
        finally:
            self.slide_auto.setChecked(False)
            self.slide_auto.blockSignals(False)
        if fitting:
            box = self.inputs["drawer_slide_length"]
            box.blockSignals(True)
            box.setValue(fitting)
            box.blockSignals(False)

    def _apply_ranges(self, partitions: int, corner: str, sliding: bool | None = None) -> None:
        """Counts that cannot be built are not offered: doors per bay, one door on a blind corner, 2–4 sliding."""
        doors = self.inputs["door_count"]
        if sliding is None:
            sliding = "door_system" in self.choices and self.choices["door_system"].currentData() == "sliding"
        high = 1 if corner == "blind" else MAX_SLIDING_DOORS if sliding and corner == "none" else MAX_BAY_DOORS
        self._quiet(doors, lambda: doors.setMaximum(high))

    def _apply_rules(self) -> None:
        """Impossible combinations are prevented by moving to the nearest valid choice, never by an error."""
        corner = self.corner_type
        partitions = int(self.inputs["partition_count"].value())
        self._apply_ranges(partitions, corner)
        if corner != "none":
            for key in ("partition_count", "drawer_count"):
                box = self.inputs[key]
                if box.value():
                    self._quiet(box, lambda b=box: b.setValue(0))
        # A sink or hob cut-out takes no partitions (none may stand under it, and with rails instead of a top there
        # is nothing to hold one); with rails there is no back in a groove either.
        cutout = self.choices["cutout"].currentData() if self.cutout_offered() else "none"
        rails = cutout in CUTOUT_BODY and CUTOUT_BODY[cutout] > self.inputs["worktop_thickness"].value()
        if cutout != "none":
            box = self.inputs["partition_count"]
            if box.value():
                self._quiet(box, lambda b=box: b.setValue(0))
            partitions = 0
            self._apply_ranges(partitions, corner)
        if self.has_niche() or self.is_slot():     # appliance units are straight, without partitions
            for key in ("partition_count",):
                box = self.inputs[key]
                if box.value():
                    self._quiet(box, lambda b=box: b.setValue(0))
            segmented = self.choices["corner_type"]
            if segmented.currentData() != "none":
                self._quiet(segmented, lambda: segmented.setCurrentIndex(0))
            corner = "none"
        if self.has_niche():
            self._apply_niche_ranges()
        self._apply_sliding_rules(corner)
        self._apply_fitting_rules(corner, partitions)
        overlays = set(DOOR_OVERLAYS) - ({"inset"} if corner != "none" or self.has_niche() else set())
        handles = {"bar", "knob"} if corner == "l_shape" else set(HANDLE_TYPES)
        if corner != "none" or self.has_niche() or self.is_slot() or \
                self.choices["door_overlay"].currentData() == "inset":
            handles.discard("gola")     # the Gola profile: straight cabinets with overlay fronts
        backs = {"surface"} if corner == "l_shape" else \
            set(BACK_TYPES) - ({"groove", "rabbet"} if self.has_niche() or rails else set())
        if "none" in backs and self.choices["body"].currentData() == "carcass":
            backs.add("bare")               # a table's or a bed's open back keeps its rail (its apron, its headboard)
        top = self.choices["top_mount"]
        if self.top_overhang.isChecked():           # a top reaching past the carcass lies over a side at least
            self._quiet(top, lambda: top.set_available({"over", "over_left", "over_right"}))
        else:
            self._quiet(top, lambda: top.set_available(set(TOP_MOUNT_TEXTS)))
        # November 2026: a bottom under the sides needs legs or no plinth; one reaching past the carcass lies under them.
        plinth = self.base_kind.currentData() == "plinth" and self.inputs["plinth_height"].value() > 0
        bottom = self.choices["bottom_mount"]
        bottoms = {"inside"} if plinth else set(BOTTOM_MOUNT_TEXTS) - {"inside"} if self.bottom_overhang.isChecked() \
            else set(BOTTOM_MOUNT_TEXTS)
        self._quiet(bottom, lambda: bottom.set_available(bottoms))
        styles = {"slab"} if corner == "l_shape" else {"slab", "framed"}
        hinge = self.system_value("hinge")       # stage F: the angles the chosen hinge comes in
        angles = set(hinge.angles) if hinge is not None else set(HINGE_ANGLES)
        for key, available in (("door_overlay", overlays), ("handle_type", handles), ("back_type", backs),
                               ("door_style", styles), ("hinge_angle", angles)):
            segmented = self.choices[key]
            self._quiet(segmented, lambda s=segmented, a=available: s.set_available(a))
        blind_side = f"filler_{self.choices['corner_side'].currentData()}" if corner == "blind" else ""
        worktop = self.toggles["worktop"].isChecked() and self.worktop_offered()
        for key in FILLERS:
            # Fillers stand beside or above the cabinet: not on an L corner, not on the blind side, not under a
            # worktop (the top filler would sit where the worktop is).
            blocked = corner == "l_shape" or key == blind_side or (key == "filler_top" and worktop)
            if blocked and self.toggles[key].isChecked():
                self._quiet(self.toggles[key], lambda k=key: self.toggles[k].setChecked(False))
        # K+: a side has a filler to the wall or a decor end panel; an L corner neither; a decor back panel is
        # screwed through a back that is screwed on (not on an appliance cabinet, whose back stays open).
        back = self.back_type()
        for key in END_PANELS:
            side = key.rsplit("_", 1)[1]
            blocked = corner == "l_shape" or (key == "end_panel_back" and (back != "surface" or self.has_niche())) \
                or self.is_slot()
            if blocked and self.toggles[key].isChecked():
                self._quiet(self.toggles[key], lambda k=key: self.toggles[k].setChecked(False))
        for side in ("left", "right"):
            if self.toggles[f"end_panel_{side}"].isChecked() and self.toggles[f"filler_{side}"].isChecked():
                self._quiet(self.toggles[f"filler_{side}"],
                            lambda s=side: self.toggles[f"filler_{s}"].setChecked(False))
        # Equal drawers fill the front of their bays; other bays keep shelves and doors.
        every_bay = not partitions or len(self.drawer_bays.values()) == partitions + 1
        full_drawers = self.inputs["drawer_count"].value() > 0 and self.drawer_mode.currentData() == "auto" \
            and every_bay and not self.has_niche()
        self._apply_cutout_ranges()
        for key in ("shelf_count", "door_count"):
            box = self.inputs[key]
            if full_drawers and box.value():
                box.blockSignals(True)
                box.setValue(0)
                box.blockSignals(False)
            self.fields[key].setEnabled(not full_drawers)
        if full_drawers and self.shelf_mode.currentData() == "different":
            self._quiet(self.shelf_mode, lambda: self.shelf_mode.setCurrentIndex(0))
        text = tr("The drawers fill the whole front; to add shelves or doors choose 'Fixed height' in step 5.") \
            if full_drawers else ""
        self.layout_note.setText(text)
        self.door_note.setText(text)
        self.layout_note.setVisible(bool(text))
        self.door_note.setVisible(bool(text))
        note = tr("Corner units have no partitions or drawers.") if corner != "none" else ""
        self.drawer_note.setText(note)
        self.drawer_note.setVisible(bool(note))

    def _apply_fitting_rules(self, corner: str, partitions: int) -> None:
        """A corner fitting only on its corner (the carousel in an L, the pull-out system in a blind corner), and it
        brings its own trays: the shelves go to 0. A door opens upwards only alone on a cabinet without partitions."""
        fitting = self.choices["corner_fitting"]
        wanted = {"l_shape": "carousel", "blind": "magic"}.get(corner)
        available = {"none"} | ({wanted} if wanted else set())
        self._quiet(fitting, lambda: fitting.set_available(available))
        if fitting.currentData() != "none":
            shelves = self.inputs["shelf_count"]
            if shelves.value():
                self._quiet(shelves, lambda: shelves.setValue(0))
        hinge = self.choices["hinge_side"]
        single = corner == "none" and not partitions and self.inputs["door_count"].value() == 1 and \
            not self.has_niche() and self.choices["door_system"].currentData() != "sliding"
        self._quiet(hinge, lambda: hinge.set_available({"left", "right"} | ({"top"} if single else set())))

    def _update_sliding_note(self, sliding: bool) -> None:
        """The sliding cabinet in a few lines (doors, channels, opening, depth behind the track) and its warnings."""
        text = ""
        if sliding:
            from mobilya.domain.drilling import drilling_plan
            from mobilya.domain.sliding import describe
            try:
                cabinet = self.spec()
                lines = describe(cabinet)
                lines += ["⚠ " + issue.message for issue in drilling_plan(cabinet).issues
                          if issue.code.startswith("sliding_") or issue.code == "rail_depth"]
                text = "\n".join(lines)
            except ValueError as exc:
                text = "⚠ " + str(exc)
        self.sliding_note.setText(text)
        self._set_row_visible("sliding_note", bool(text))

    def _apply_sliding_rules(self, corner: str) -> None:
        """Sliding doors only on a straight cabinet, 2 to 4 of them over the whole front: no drawers below them and
        no door map (the drawers go inside, between the shelves)."""
        system = self.choices["door_system"]
        if system.currentData() != "sliding":
            return
        if corner != "none" or self.has_niche() or self.is_slot():
            self._quiet(system, lambda: system.setCurrentIndex(system.findData("hinged")))
            self._apply_ranges(int(self.inputs["partition_count"].value()), corner, False)
            return
        drawers, doors = self.inputs["drawer_count"], self.inputs["door_count"]
        if drawers.value():
            self._quiet(drawers, lambda: drawers.setValue(0))
        if 0 < doors.value() < MIN_SLIDING_DOORS:
            self._quiet(doors, lambda: doors.setValue(MIN_SLIDING_DOORS))
        self._gap_doors = ()

    def _door_system_changed(self, *_: Any) -> None:
        """Sliding chosen by the user: a deliberate step. What changes in this cabinet is shown first (the doors, the
        depth the track takes, drawers and door-map doors taken away, hinge settings no longer used) and the switch
        happens only on "Yes"; what a track cannot carry is said and nothing changes."""
        system = self.choices["door_system"]
        if self._loading or system.currentData() != "sliding":
            return
        from mobilya.domain.sliding import switch_effects
        from mobilya.ui import fields
        values = self._values()
        try:
            before = Cabinet(**{**values, "door_system": "hinged"})
            after = Cabinet(**{**values, "door_system": "sliding", "drawer_count": 0, "gap_doors": (),
                               "door_count": min(max(int(values["door_count"]), MIN_SLIDING_DOORS),
                                                 MAX_SLIDING_DOORS)})
        except ValueError as exc:
            self._quiet(system, lambda: system.setCurrentIndex(system.findData("hinged")))
            fields.tell(self, tr("Sliding doors"), tr("This cabinet cannot take sliding doors: {reason}",
                                                      reason=str(exc)))
            return
        text = tr("Sliding doors change this cabinet:") + "\n\n" + \
            "\n".join("• " + line for line in switch_effects(before, after)) + "\n\n" + \
            tr("Switch to sliding doors?")
        asking = self.ask_sliding or (lambda message: fields.ask(self, tr("Sliding doors"), message))
        if not asking(text):
            self._quiet(system, lambda: system.setCurrentIndex(system.findData("hinged")))
            return
        doors = self.inputs["door_count"]
        self._apply_ranges(int(self.inputs["partition_count"].value()), self.corner_type, True)
        if doors.value() < MIN_SLIDING_DOORS:
            self._quiet(doors, lambda: doors.setValue(MIN_SLIDING_DOORS))

    def _on_change(self, *_: Any) -> None:
        if self._loading:
            return
        self._apply_rules()
        self._refresh()
        self.changed.emit()

    def row_visible(self, key: str) -> bool:
        return self._row_state[key]

    def _set_row_visible(self, key: str, visible: bool) -> None:
        form, widget = self._rows[key]
        if form is None:                        # a retired row stays out of sight
            return
        self._row_state[key] = visible
        set_row_visible(form, widget, visible)

    def _set_label(self, key: str, text: str) -> None:
        form, field = self._rows[key]
        if form is None:
            return
        label = row_label(form, field)
        if label is not None:
            label.setText(text)

    def _refresh(self) -> None:
        corner = self.corner_type
        partitions = int(self.inputs["partition_count"].value())
        drawers = self.inputs["drawer_count"].value() > 0
        fixed = self.drawer_mode.currentData() == "fixed"
        doors = (self.corner_doors.currentData() if corner == "l_shape" else self.inputs["door_count"].value()) > 0
        fronts = doors or drawers or bool(self._gap_doors or self._gap_drawers)   # the door and gap maps count
        # A door made framed or glass in "This part" brings the frame settings too.
        framed = self.choices["door_style"].currentData() == "framed" or any(
            o.key == "style" and o.value != "slab" for o in self._overrides)
        straight = corner == "none"
        self._set_row_visible("corner_side", not straight)
        self._set_row_visible("corner_width", corner == "l_shape")
        self._set_row_visible("blind_width", corner == "blind")
        self._set_row_visible("corner_filler", corner == "blind")
        self._set_label("width", tr("Width along this wall") if corner == "l_shape" else tr("Width"))
        cutout = self.choices["cutout"].currentData() if self.cutout_offered() else "none"
        self._set_row_visible("partition_count", straight and cutout == "none")
        self._set_row_visible("bay_mode", straight and partitions > 0)
        self._set_row_visible("bay_widths", straight and partitions > 0 and self.bay_mode.currentData() == "given")
        self.bay_widths.set_count(max(partitions, 1))
        self._set_row_visible("shelf_mode", straight and partitions > 0 and not (drawers and not fixed))
        self._set_row_visible("bay_shelves", straight and partitions > 0 and self.shelf_mode.currentData() == "different"
                              and not (drawers and not fixed))
        self.bay_shelves.set_count(partitions + 1)
        self._refresh_shelf_layouts(partitions, straight and not (drawers and not fixed))
        self._update_bay_note(partitions)
        self._set_row_visible("back_type", corner != "l_shape")
        shelves = self.inputs["shelf_count"].value() > 0 or (partitions > 0 and any(self.bay_shelves.values()))
        self._set_row_visible("shelf_inset_toggle", corner != "l_shape" and shelves)
        self._set_row_visible("shelf_inset", corner != "l_shape" and shelves and self.shelf_inset_toggle.isChecked())
        self._set_row_visible("top_mount", corner != "l_shape")
        overhang = corner != "l_shape" and not self.has_niche() and not self.is_slot()
        self._set_row_visible("top_overhang", overhang)
        top_mode = self.choices["top_mount"].currentData()
        for key, shown in (("top_front_overhang", True), ("top_left_overhang", top_mode in TOP_OVER_LEFT),
                           ("top_right_overhang", top_mode in TOP_OVER_RIGHT)):
            self._set_row_visible(key, overhang and self.top_overhang.isChecked() and shown)
        self._set_row_visible("top_head", corner != "l_shape")
        plinth = self.base_kind.currentData() == "plinth" and self.inputs["plinth_height"].value() > 0
        for key in ("bottom_head", "bottom_mount"):
            self._set_row_visible(key, overhang)
        self._set_row_visible("bottom_note", overhang and plinth)
        self._set_row_visible("bottom_overhang", overhang and not plinth)
        bottom_mode = self.choices["bottom_mount"].currentData()
        for key, shown in (("bottom_front_overhang", True), ("bottom_left_overhang", bottom_mode in BOTTOM_UNDER_LEFT),
                           ("bottom_right_overhang", bottom_mode in BOTTOM_UNDER_RIGHT)):
            self._set_row_visible(key, overhang and not plinth and self.bottom_overhang.isChecked() and shown)
        self._set_row_visible("top_back_overhang", overhang and self.top_overhang.isChecked()
                              and self.choices["body"].currentData() == "table")
        back = self.back_type()
        self._set_row_visible("back_groove_setback", back == "groove")
        self._set_row_visible("back_groove_depth", back == "groove")
        self._set_row_visible("back_rabbet_depth", back == "rabbet")
        split = self.choices["back_split"].currentData()
        splits = back != "none" and self.row_visible("back_type") and not self.has_niche()
        self._set_row_visible("back_split", splits)
        self._set_row_visible("back_split_axis", splits and split in ("count", "every", "sizes"))
        self._set_row_visible("back_split_count", splits and split == "count")
        self._set_row_visible("back_split_every", splits and split == "every")
        self._set_row_visible("back_split_sizes", splits and split == "sizes")
        self._set_row_visible("back_split_note", splits and split != "none")
        self._back_split_note()
        self._set_row_visible("rabbet_note", back == "rabbet")
        most = round(0.6 * self.inputs["panel_thickness"].value(), 1)
        self.rabbet_note.setText(tr("At most {most} mm: 60 % of the {thickness} mm carcass board.",
                                    most=f"{most:g}", thickness=f"{self.inputs['panel_thickness'].value():g}"))
        self._set_label("shelf_count", tr("Shelves in every bay") if partitions else tr(NUMBERS["shelf_count"][0]))
        self._set_label("door_count", tr("Doors in every bay") if partitions else tr(NUMBERS["door_count"][0]))
        self._set_label("drawer_count", tr("Drawers in every bay") if partitions else tr(NUMBERS["drawer_count"][0]))
        self._set_row_visible("door_count", corner != "l_shape")
        self._set_row_visible("corner_doors", corner == "l_shape")
        sliding = doors and straight and self.choices["door_system"].currentData() == "sliding"
        self._set_row_visible("door_system", doors and straight and not self.has_niche() and not self.is_slot())
        doors = doors or bool(self._gap_doors)      # doors on the door map: overlay, style, hinges and handles
        for key in ("sliding_carrier", "sliding_system", "sliding_facts", "sliding_overlap", "sliding_pull",
                    "sliding_soft_close"):
            self._set_row_visible(key, sliding)
        self._update_sliding_note(sliding)
        self._update_hinge_clash(doors and not sliding)
        if sliding:
            self._set_label("door_count", tr("Sliding doors"))
        self._set_row_visible("hinge_side", straight and self.inputs["door_count"].value() == 1 and
                              (partitions == 0 or partitions % 2 == 0) and not sliding)
        self._refresh_base()
        self._set_row_visible("door_overlay", fronts and not sliding)
        self._set_row_visible("door_look_head", fronts)
        self._set_row_visible("door_style", doors and corner != "l_shape")
        self._set_row_visible("front_design", fronts and corner != "l_shape")
        self._set_row_visible("frame_width", doors and framed)
        self._set_row_visible("frame_joint", doors and framed)
        self._set_row_visible("frame_panel_thickness", doors and framed)
        self._set_row_visible("hinges_head", doors and not sliding)
        self._set_row_visible("hinge_angle", doors and not sliding)
        self._set_row_visible("hinge_end", doors and not sliding)
        self._set_row_visible("hinge_system", doors and not sliding)
        self._set_row_visible("hinge_system_note", doors and not sliding)     # November 2026: the arms by door too
        slides = drawers or bool(self._gap_drawers)
        self._set_row_visible("runners_head", slides)
        self._set_row_visible("runner_system", slides)
        self._set_row_visible("runner_mount", slides)
        self._set_row_visible("runner_system_note", slides and bool(self.system_key("runner")))
        runner = self.system_value("runner")
        box = runner.box if runner is not None else None
        for key, available in (("box_height", {h.key for h in box.heights} if box else set()),
                               ("box_load", {int(v) for v in box.loads()} if box else set()),
                               ("box_colour", {c[0] for c in box.colours} if box else set())):
            self._set_row_visible(key, slides and bool(available) and len(available) > 1)
            if available:
                segmented = self.choices[key]
                self._quiet(segmented, lambda s=segmented, a=available: s.set_available(a))
        self._update_system_notes()
        handles = fronts and not sliding            # sliding: the pulls above; the drawers inside take grips
        handle_type = self.choices["handle_type"].currentData()
        models = handles and handle_type in ("bar", "knob")
        self._set_row_visible("door_handles_head", handles)
        self._set_row_visible("handle_type", handles)
        self._set_row_visible("handle_model", models)
        self._set_row_visible("handle_finish", models)
        self._set_row_visible("handle_spacing", handles and handle_type == "bar")
        self._set_row_visible("handle_position", models)
        own = models and slides and self.choices["drawer_handles"].currentData() == "own"
        self._set_row_visible("drawer_handles_head", models and slides)
        self._set_row_visible("drawer_handles", models and slides)
        for key in ("drawer_handle_model", "drawer_handle_finish", "drawer_handle_position"):
            self._set_row_visible(key, own)
        self._set_row_visible("drawer_handle_spacing", own and HANDLE_MODELS[
            self.drawer_handle_gallery.currentData()].kind == "bar")
        self.accessories_note.setText("" if handles or doors or slides else
                                      tr("This cabinet has no doors or drawers: no handles, hinges or runners."))
        self._set_row_visible("drawer_count", straight and not sliding)
        self._set_row_visible("drawer_mode", drawers)
        self._set_row_visible("drawer_height", drawers and fixed)
        count = int(self.inputs["drawer_count"].value())
        self.drawer_mode.buttons()[2].setVisible(count > 1)
        each = drawers and count > 1 and self.drawer_mode.currentData() == "each"
        if each and self._drawers_share():      # beside shelves or doors: the common height and the place show
            self._set_row_visible("drawer_height", True)
            self._set_row_visible("drawer_position", True)
        self._set_label("drawer_height", tr("Common height (the drawers at 0)") if each
                        else tr(NUMBERS["drawer_height"][0]))
        self._set_row_visible("drawer_heights", each)
        if each:
            self.drawer_heights.set_count(count)
            try:
                self.drawer_heights.show_pitches(self.spec().drawer_pitches())
            except ValueError as exc:
                self.drawer_heights.show_pitches(None, str(exc))
        self._set_row_visible("drawer_position", drawers and fixed)
        self._set_row_visible("slide_auto", drawers)
        self.drawer_bays.set_count(partitions + 1)
        self._set_row_visible("drawer_bays", drawers and partitions > 0 and straight)
        self._set_row_visible("corner_cleats", corner == "l_shape" and self.inputs["shelf_count"].value() > 0)
        self._set_row_visible("drawer_slide_length", drawers and not self.slide_auto.isChecked())
        gaps_offered = straight and not self.is_slot()
        self._set_row_visible("gap_drawers", gaps_offered)
        self._set_row_visible("gap_kind", gaps_offered)
        self._set_row_visible("gap_head", gaps_offered)
        self._set_row_visible("corner_fitting", corner in ("l_shape", "blind"))
        self._set_row_visible("gap_drawers_note", gaps_offered)
        self._set_row_visible("gap_drawer_front", gaps_offered and bool(self._gap_drawers))
        stacked = any(code + 1 in self._gap_drawers for code in self._gap_drawers)       # one above the other
        self._set_row_visible("drawer_shelves", gaps_offered and stacked)
        self._set_row_visible("gap_drawer_depth", gaps_offered and bool(self._gap_drawers))
        self._set_row_visible("drawer_bottom", slides)
        self._set_row_visible("drawer_box_head", slides)
        if gaps_offered:
            self._refresh_gap_map()
        self._set_row_visible("gap_doors", gaps_offered and not sliding)
        self._set_row_visible("fronts_editor", gaps_offered)
        self._set_row_visible("fronts_preview", gaps_offered)
        self._set_row_visible("fronts_note", gaps_offered)          # an empty note takes no room
        # November 2026: the map's buttons only once a gap is chosen (seven greyed buttons said nothing)
        self._set_row_visible("gap_doors_buttons", gaps_offered and not sliding and bool(self.door_map.selected))
        self._set_row_visible("gap_doors_note", gaps_offered and not sliding)
        if gaps_offered and not sliding:
            self._refresh_door_map()
        else:
            self._set_row_visible("gap_door_fit", False)
            self._set_row_visible("gap_door_hinge", False)
            self._set_row_visible("gap_door_leaves", False)
        has_shelves = self.inputs["shelf_count"].value() > 0 or (
            partitions and self.shelf_mode.currentData() == "different" and any(self.bay_shelves.values())) or (
            self._shelf_layout_mode() and any(self._form_bay_shelves({"shelf_layouts": self.shelf_layouts.layouts()},
                                                                     partitions + 1)))
        self._set_row_visible("shelf_support", bool(has_shelves))
        joint = self.choices["connector"].currentData()
        self._set_row_visible("dowel_size", joint in ("minifix", "dowel"))      # a minifix has a dowel beside it
        self._set_row_visible("minifix_size", joint == "minifix")
        self._set_row_visible("angle_type", joint == "angle")
        self._set_row_visible("cabineo_type", joint == "cabineo")
        self._set_row_visible("cabineo_colour", joint == "cabineo")
        self._set_row_visible("own_connector", joint == OWN)
        support = self.choices["shelf_support"].currentData()
        pins = bool(has_shelves) and support in ("pins", "rafix", "hidden")
        full = self.choices["shelf_pin_line"].currentData() == "full"
        self._set_row_visible("shelf_pin_line", pins)
        self._set_row_visible("shelf_pin_steps", pins and not full)
        self._set_row_visible("pin_line_bottom", pins and full)
        self._set_row_visible("pin_line_top", pins and full)
        self.shelf_support_note.setText(tr(SHELF_SUPPORT_NOTES[support]) if has_shelves else "")
        self._set_row_visible("shelf_support_note", bool(has_shelves))
        blind_side = self.choices["corner_side"].currentData() if corner == "blind" else ""
        under_worktop = self.toggles["worktop"].isChecked() and self.worktop_offered()
        for key in FILLERS:
            offered = corner != "l_shape" and key != f"filler_{blind_side}" and not (
                key == "filler_top" and under_worktop)
            if key != "filler_top" and self.toggles[key.replace("filler", "end_panel")].isChecked():
                offered = False                          # K+: that side has a decor end panel
            self._set_row_visible(f"{key}_toggle", offered)
            self._set_row_visible(key, offered and self.toggles[key].isChecked())
        back = self.back_type()
        for key in END_PANELS:
            offered = corner != "l_shape" and not self.is_slot() and not (
                key == "end_panel_back" and (back != "surface" or self.has_niche()))
            self._set_row_visible(key, offered)
        self.filler_note.setText(tr("An L-shaped corner stands between two walls; it has no fillers.")
                                 if corner == "l_shape" else "")
        self.filler_note.setVisible(corner == "l_shape")
        offered = self.worktop_offered()
        worktop = offered and self.toggles["worktop"].isChecked()
        self._set_row_visible("worktop", offered)
        for key in ("worktop_thickness", "worktop_overhang", "worktop_material"):
            self._set_row_visible(key, worktop)
        self._set_row_visible("worktop_back_overhang", worktop and corner != "l_shape")
        self._set_row_visible("worktop_end_overhang", worktop and any(
            self.toggles[k].isChecked() for k in ("end_panel_left", "end_panel_right")))
        ends = any(self.toggles[k].isChecked() and self.row_visible(k) for k in END_PANELS)
        self._set_row_visible("end_panel_own", ends)            # November 2026: only with a decor panel
        self._set_row_visible("end_panel_thickness", ends and self.toggles["end_panel_own"].isChecked())
        cut = self.cutout_offered() and self.choices["cutout"].currentData() != "none"
        self._set_row_visible("cutout", self.cutout_offered())
        self._set_row_visible("cutout_shape", cut)
        self._set_row_visible("cutout_size", cut)
        self._set_row_visible("cutout_width", cut and self.cutout_size.currentData() is None)
        self._set_row_visible("cutout_depth", cut and self.cutout_size.currentData() is None
                              and self.choices["cutout_shape"].currentData() != "round")
        self._set_row_visible("cutout_centred", cut)
        self._set_row_visible("cutout_position", cut and not self.cutout_centred.isChecked())
        self._set_row_visible("run_wall", self._other_wall_offered and self.auto_position.isChecked())
        self.worktop_note.setText("" if offered else tr("A worktop is offered for cabinets standing on the floor "
                                                        "(height above the floor in step 11 below 300 mm)."))
        self.worktop_note.setVisible(not offered)
        self.fields_enabled("x", not self.auto_position.isChecked())
        self.fields_enabled("y", not self.auto_position.isChecked())     # beside the others, back on their line
        self._refresh_kitchen()
        self._update_summaries()

    def _apply_niche_ranges(self) -> None:
        """The niche stays inside the carcass: its floor between the bottom panel and the top, never an error."""
        v = {key: box.value() for key, box in self.inputs.items()}
        t = v["panel_thickness"]
        plinth = v["plinth_height"] if self._raised() else 0
        heights = self.niche_heights.values()
        stack = sum(heights) + (len(heights) - 1) * t
        low = plinth + t if plinth or self.inputs["niche_bottom"].value() > 0 else 0.0
        high = max(low, v["height"] - t - stack)
        box = self.inputs["niche_bottom"]
        self._quiet(box, lambda: box.setRange(low, high))
        for niche in self.niche_heights.boxes:
            self._quiet(niche, lambda n=niche: n.setMaximum(max(MIN_NICHE, v["height"] - 2 * t - plinth)))

    def _niche_zones(self) -> tuple[bool, bool]:
        """(room below the niches, room above them) for the values in the form."""
        v = {key: box.value() for key, box in self.inputs.items()}
        t = v["panel_thickness"]
        heights = self.niche_heights.values()
        top = v["niche_bottom"] + sum(heights) + (len(heights) - 1) * t
        plinth = v["plinth_height"] if self._raised() else 0
        below = v["niche_bottom"] > 0 and abs(v["niche_bottom"] - (plinth + t)) > 1e-6
        return below, v["height"] - t - top > 1e-6

    def _unit_text(self) -> str:
        from mobilya.domain.appliances import kind_name, kind_of
        if self.is_slot():
            kind = kind_name(kind_of(self._kitchen.get("appliance", "")))
            return tr("Appliance slot for: {appliance}. Only its size, front panel, worktop and place are set here.",
                      appliance=kind)
        names = [kind_name(kind_of(key)) for key in str(self._kitchen.get("niche_appliances", "")).split(";") if key]
        if self.has_niche():
            return tr("Appliance cabinet for: {appliances}. The niche follows the appliance.",
                      appliances=", ".join(names) or tr("Appliance"))
        if self._kitchen.get("cutout_appliance"):
            return tr("The worktop carries: {appliance}.",
                      appliance=kind_name(kind_of(self._kitchen["cutout_appliance"])))
        return ""

    def _refresh_body(self, body: str, slot: bool) -> None:
        """November 2026: a table or a bed shows only what it has: no corner, partitions, doors or drawers; a table
        stands on its sides or on legs, a bed has no shelves."""
        self._set_row_visible("body", not slot and not self.has_niche())
        plain = body == "carcass"
        if not plain:
            for key in ("corner_type", "corner_side", "corner_fitting", "corner_width", "blind_width", "corner_filler",
                        "partition_count", "bay_mode", "bay_widths", "shelf_mode", "bay_shelves", "shelf_spacing",
                        "shelf_layouts", "top_mount"):
                self._set_row_visible(key, False)
        bed = body == "bed"
        for key in ("shelf_count", "shelf_spacing", "shelf_layouts", "shelf_support", "shelf_pin_steps",
                    "shelf_pin_line", "pin_line_bottom", "pin_line_top", "shelf_support_note", "top_overhang",
                    "top_front_overhang", "top_left_overhang", "top_right_overhang", "top_back_overhang", "top_head"):
            if bed:
                self._set_row_visible(key, False)
        if not plain:           # a table has no bottom; a bed's lies between its sides
            for key in ("bottom_head", "bottom_mount", "bottom_note", "bottom_overhang", "bottom_front_overhang",
                        "bottom_left_overhang", "bottom_right_overhang"):
                self._set_row_visible(key, False)
        self._set_row_visible("front_rail_height", not plain)
        if not plain:           # a table or a bed: the back step has only the rails (and a bed's headboard)
            for key in ("back_type", "back_groove_setback", "back_groove_depth", "back_rabbet_depth", "rabbet_note",
                        "back_split", "back_split_axis", "back_split_count", "back_split_every", "back_split_sizes",
                        "back_split_note", "back_material"):
                self._set_row_visible(key, False)
        self._set_row_visible("headboard_height", bed)
        open_back = self.choices["back_type"].currentData() == "none"
        self._set_row_visible("back_rail_height", (plain and open_back) or body == "table"
                              or (bed and not self.inputs["headboard_height"].value()))
        for button, key in zip(self.base_kind.buttons(), BASE_KIND_TEXTS):
            button.setVisible(body != "table" or key in ("none", "legs"))
        self.base_kind.relayout()
        if body == "table" and self.base_kind.currentData() not in ("none", "legs"):
            self._quiet(self.base_kind, lambda: self.base_kind.setCurrentIndex(self.base_kind.findData("none")))
        if body == "table" and self.base_kind.currentData() == "legs":
            self._set_label("plinth_height", tr("Under the aprons (the legs reach the top)"))

    def _refresh_kitchen(self) -> None:
        """Stage K: an appliance slot shows only what it has; an appliance cabinet its niche; a room its walls."""
        if not hasattr(self, "_next_buttons"):
            return
        slot, niche = self.is_slot(), self.has_niche()
        text = self._unit_text()
        self.unit_note.setText(text)
        self._set_row_visible("unit_info", bool(text))
        self._set_row_visible("appliance_front", slot)
        body = self.choices["body"].currentData()
        for section in self.sections:       # a slot has no carcass (its plinth comes with the kitchen's style)
            section.setHidden((slot and section.key in ("inside", "doors", "drawers", "base", "accessories", "joints",
                                                       "back", "tops"))
                              or (body != "carcass" and section.key in ("doors", "drawers", "accessories"))
                              or (body == "bed" and section.key == "tops")
                              or section.key in MERGED_STEPS
                              or self._hidden_by_user(section))
        if slot or niche:
            for key in ("corner_type", "partition_count", "bay_mode", "bay_widths", "shelf_mode", "bay_shelves",
                        "shelf_spacing", "shelf_layouts"):
                self._set_row_visible(key, False)
        if slot:
            for key in FILLERS:
                self._set_row_visible(f"{key}_toggle", False)
                self._set_row_visible(key, False)
        for key in ("niche_heights", "niche_bottom", "niche_front"):
            self._set_row_visible(key, niche)
        door = niche and self.choices["niche_front"].currentData() == "door"
        self._set_row_visible("niche_two_doors", door)
        self._set_row_visible("niche_split", door and self.niche_two_doors.isChecked())
        if niche:
            below, above = self._niche_zones()
            for key in ("drawer_mode", "drawer_height", "drawer_position"):
                self._set_row_visible(key, False)
            self._set_row_visible("drawer_count", below)
            self._set_label("drawer_count", tr("Drawers below the appliance"))
            self._set_row_visible("door_count", above)
            self._set_label("door_count", tr("Doors above the appliance"))
            self._set_row_visible("shelf_count", above)
            self._set_label("shelf_count", tr("Shelves above the appliance"))
            self._set_row_visible("hinge_side", door or (above and self.inputs["door_count"].value() == 1))
        else:
            self._set_row_visible("shelf_count", not self.row_visible("shelf_layouts"))
        walls = self._walls > 0
        wall = self.wall_choice.currentData()
        self._set_row_visible("wall", walls)
        self._set_row_visible("wall_offset", walls and isinstance(wall, int) and not self.auto_position.isChecked())
        free = not walls or wall == "free"
        for key in ("x", "y", "rotation"):
            self._set_row_visible(key, free)
        if walls:
            self._set_row_visible("run_wall", False)
        self._refresh_body(body, slot)
        number = 0
        for section in self._order:
            if not section.isHidden():
                number += 1
                if section.number != number:
                    section.number = number
                    section.set_summary(section.summary)
        for section, button in zip(self.sections, self._next_buttons):
            following = self._following(section)
            button.setVisible(following is not None)
            if following is not None:
                button.setText(tr("Next step: {title}", title=following.title) + "  ▸")
        self._place_done_hint()

    # ------------------------------------------------------------------ the steps' order (November 2026)
    def _hidden_by_user(self, section: Section) -> bool:
        return section.key in self._user_hidden and section.key not in self._revealed

    def _following(self, section: Section) -> Section | None:
        """The next step shown after this one, in the order the user put the steps in."""
        after = self._order[self._order.index(section) + 1:]
        return next((s for s in after if not s.isHidden()), None)

    def apply_layout(self, order: list | tuple = (), hidden: list | tuple = ()) -> None:
        """The steps in the user's order, the hidden ones left out (the first step, the cabinet's type and name, is
        always shown). Unknown keys are ignored and a step missing from the order keeps its place after the others:
        an older or broken layout never loses a step. The steps' values are kept while hidden."""
        by_key = {s.key: s for s in self.sections}
        order_now = [by_key[k] for k in dict.fromkeys(order) if k in by_key]
        missing = [s for s in self.sections if s not in order_now]
        if order_now and {s.key for s in missing} <= NEW_STEPS:
            # A whole order saved before a step was added: the new step after the one it follows in the program.
            for section in missing:
                index = self.sections.index(section)
                before = [s for s in self.sections[:index] if s in order_now]
                anchor = by_key.get(STEP_AFTER.get(section.key, ""))
                if anchor in order_now:
                    before = [anchor]
                order_now.insert(order_now.index(before[-1]) + 1 if before else 0, section)
        else:
            order_now += missing
        layout = self.layout()
        slots = sorted(layout.indexOf(s) for s in self.sections)
        for section in self.sections:
            layout.removeWidget(section)
        for slot, section in zip(slots, order_now):
            layout.insertWidget(slot, section)
        self._order = order_now
        self._user_hidden = {k for k in hidden if k in by_key and k != SECTION_KEYS[0]}
        self._revealed &= self._user_hidden
        self._refresh_kitchen()

    def layout_state(self) -> tuple[list[str], list[str]]:
        return [s.key for s in self._order], [s.key for s in self.sections if s.key in self._user_hidden]

    def reveal(self, key: str) -> None:
        """Show a hidden step for now and open it (found through the settings' search); hidden again next session."""
        section = next((s for s in self.sections if s.key == key), None)
        if section is None:
            return
        self._revealed.add(key)
        self._refresh_kitchen()
        if not section.isHidden():
            section.set_expanded(True)

    def _refresh_shelf_layouts(self, partitions: int, offered: bool) -> None:
        """Equal spacing or gaps of my own; the gaps hide the number boxes of the shelves and show the bay drawn."""
        self._set_row_visible("shelf_spacing", offered)
        self._set_row_visible("interior_editor", offered)
        self._set_row_visible("interior_preview", offered)
        layout = offered and self.shelf_spacing.currentData() == "layout"
        self._set_row_visible("shelf_layouts", layout)
        if not layout:
            return
        for key in ("shelf_count", "shelf_mode", "bay_shelves"):
            self._set_row_visible(key, False)
        self.shelf_layouts.set_count(partitions + 1, int(self.inputs["shelf_count"].value()))
        # The hidden number of shelves follows the layouts (the most of a bay): what asks "any shelves?" still knows,
        # and equal spacing takes it back.
        most = max(self._form_bay_shelves({"shelf_layouts": self.shelf_layouts.layouts()}, partitions + 1))
        box = self.inputs["shelf_count"]
        if box.value() != most:
            box.blockSignals(True)
            box.setValue(most)
            box.blockSignals(False)
        try:
            cabinet = self.spec()
            sizes = [cabinet.bay_gap_sizes(b) if cabinet.bay_upper_zone(b) else [] for b in range(cabinet.bay_count)]
            self.shelf_layouts.show_gaps(sizes, cabinet.panel_thickness)
        except ValueError as exc:
            self.shelf_layouts.show_gaps(None, problem=str(exc))

    def _update_bay_note(self, partitions: int) -> None:
        text = ""
        if partitions and self.bay_mode.currentData() == "given":
            width, t = self.inputs["width"].value(), self.inputs["panel_thickness"].value()
            rest = width - (partitions + 2) * t - sum(self.bay_widths.values())
            text = tr("The last bay takes the rest: {width} mm.", width=_mm(round(rest, 1)))
        self.bay_note.setText(text)
        self.bay_note.setVisible(bool(text))

    def fields_enabled(self, key: str, enabled: bool) -> None:
        _, widget = self._rows[key]
        widget.setEnabled(enabled)

    def _preview(self, fronts: bool) -> Any:
        from mobilya.ui.interior_window import InteriorPreview
        preview = InteriorPreview(fronts)
        preview.setToolTip(tr("Click a space to open it in the window") if not fronts else
                           tr("Click a space to put doors, drawers or fittings on it in the window"))
        preview.clicked.connect(lambda names, tab=int(fronts): self.open_interior(tab, names))
        return preview

    def _schedule_previews(self) -> None:
        """November 2026: the previews drawn again once the form's changes settle (one build for a burst)."""
        from mobilya.ui.qt import QTimer
        if not hasattr(self, "_preview_timer"):
            self._preview_timer = QTimer(self)
            self._preview_timer.setSingleShot(True)
            self._preview_timer.setInterval(150)
            self._preview_timer.timeout.connect(self._refresh_previews)
        self._preview_timer.start()

    def _refresh_previews(self) -> None:
        shown = [p for key, p in (("interior_preview", self.interior_preview), ("fronts_preview", self.fronts_preview))
                 if self.row_visible(key)]
        if not shown:
            return
        try:
            cabinet, error = self.spec(), ""
        except (ValueError, KeyError, TypeError) as exc:
            cabinet, error = None, str(exc)
        for preview in shown:
            preview.show_cabinet(cabinet, error)

    def open_interior(self, tab: int = 0, names: list | tuple = ()) -> None:
        """November 2026: the shelves-and-uprights window on the cabinet as the form has it; OK takes its cabinet.
        ``tab`` 1: its doors and drawers; ``names``: the spaces chosen in it at first."""
        from mobilya.ui.interior_window import InteriorWindow
        try:
            cabinet = self.spec()
        except ValueError as exc:
            QMessageBox.warning(self, tr("Shelves and uprights"), tr("The cabinet has an error; correct it first: "
                                                                     "{error}", error=str(exc)))
            return
        window = InteriorWindow(cabinet, self, tab=tab, selected=list(names))
        if window.exec():
            self.set_spec(window.result())
            self._on_change()

    def _interior_summary(self) -> list[str]:
        """"2 intermediate uprights", "1 intermediate shelf" for the shelves step's summary."""
        from mobilya.domain import interior_tree
        lines = self._kitchen.get("splits", ()) if hasattr(self, "_kitchen") else ()
        uprights = sum(interior_tree.parse_line(l).boards for l in lines if interior_tree.parse_line(l).axis == "x")
        shelves = sum(interior_tree.parse_line(l).boards for l in lines if interior_tree.parse_line(l).axis == "z")
        found = []
        if uprights:
            found.append(tr("{count} intermediate uprights", count=uprights))
        if shelves:
            found.append(tr("{count} intermediate shelves", count=shelves))
        doors = self._kitchen.get("space_doors", ()) if hasattr(self, "_kitchen") else ()
        drawers = self._kitchen.get("space_drawers", ()) if hasattr(self, "_kitchen") else ()
        if doors:
            found.append(tr("{count} doors over spaces", count=len(doors)))
        if drawers:
            found.append(tr("{count} drawers in spaces", count=len(drawers)))
        return found

    def _update_summaries(self) -> None:
        v = {key: box.value() for key, box in self.inputs.items()}
        corner = self.corner_type
        self.sections[0].set_summary(self.label_input.text().strip() or tr("no name"))
        size = f"{_mm(v['width'])} × {_mm(v['height'])} × {_mm(v['depth'])} mm"
        if corner == "l_shape":
            size = f"{corner_name(corner)} · {_mm(v['width'])} + {_mm(v['corner_width'])} × {_mm(v['height'])} mm"
        elif corner == "blind":
            size = f"{corner_name(corner)} · {size}"
        self.sections[1].set_summary(size)
        inside = [tr("{count} shelves", count=_mm(v["shelf_count"]))]
        if v["partition_count"]:
            inside.append(tr("{count} bays", count=_mm(v["partition_count"] + 1)))
        if v["shelf_count"] or self.row_visible("shelf_support"):
            inside.append(shelf_support_name(self.choices["shelf_support"].currentData()).lower())
        inside += self._interior_summary()
        self.sections[2].set_summary(" · ".join(inside))
        self.step("tops").set_summary(self._tops_summary())
        self.step("base").set_summary(self._base_summary(v["plinth_height"]))
        doors = int(self.corner_doors.currentData() if corner == "l_shape" else v["door_count"])
        doors = doors or len(self._gap_doors)       # the doors set on the door map
        kept = getattr(self, "_kitchen", {})            # November 2026: and those over the spaces of the splits
        doors += sum(2 if str(t).endswith(" pair") else 1 for t in kept.get("space_doors", ()))
        space_drawers = len(kept.get("space_drawers", ()))
        bits = [tr("no doors") if not doors else tr("{count} doors", count=doors)]
        if doors and self.choices["door_style"].currentData() == "framed":
            bits.append(tr("framed"))
        if doors or v["drawer_count"]:
            bits.append(overlay_name(self.choices["door_overlay"].currentData()))
        self.step("accessories").set_summary(self._accessories_summary(bool(doors or v["drawer_count"]
                                                                            or self._gap_drawers or space_drawers)))
        if v["door_count"] and corner == "none" and self.choices["door_system"].currentData() == "sliding":
            maker = self._sliding_maker(self.sliding_choice.currentData() or "")
            name = maker.title if maker is not None else tr("generic values")
            bits = [tr("{count} sliding doors", count=doors), name]
        self.sections[3].set_summary(" · ".join(bits))
        drawers = int(v["drawer_count"])
        if not drawers and (self._gap_drawers or space_drawers):
            drawer_text = tr("{count} between the shelves", count=len(self._gap_drawers) + space_drawers)
        elif not drawers:
            drawer_text = tr("no drawers")
        elif self.drawer_mode.currentData() == "auto":
            drawer_text = tr("{count} equal drawers", count=drawers)
        else:
            where = tr("on top") if self.choices["drawer_position"].currentData() == "top" else tr("at the bottom")
            drawer_text = tr("{count} × {height} mm, {where}", count=drawers, height=_mm(v["drawer_height"]),
                             where=where)
        self.sections[4].set_summary(drawer_text)
        if drawers or self._gap_drawers or space_drawers:       # November 2026: one step, both
            self.sections[3].set_summary(" · ".join(bits + [drawer_text]))
        self._schedule_previews()
        holes = " · " + tr("3D holes") if self.model_holes.isChecked() else ""
        joint = self.choices['connector'].currentData()
        kind = tr(ANGLE_TYPE_NAMES[self.choices["angle_type"].currentData()]).lower() if joint == "angle" else ""
        if joint == "cabineo":          # November 2026: "Lamello Cabineo (Cabineo 12, white)"
            kind = f"{self.choices['cabineo_type'].currentData() and tr(CABINEO_NAMES[self.choices['cabineo_type'].currentData()])}, "                    f"{self.choices['cabineo_colour'].buttons()[self.choices['cabineo_colour'].currentIndex()].text().lower()}"
        joint = self.own_connector.currentText() if joint == OWN else connector_name(joint)
        self.step("joints").set_summary(f"{joint}{' (' + kind + ')' if kind else ''}{holes}")
        material = self.material_inputs["material"].currentText().strip()
        self.step("materials").set_summary(tr("{material} {thickness} mm · back {back} mm", material=material,
                                              thickness=_mm(v["panel_thickness"]), back=_mm(v["back_thickness"])))
        fillers = [_mm(v[key]) for key in FILLERS
                   if self.toggles[key].isChecked() and self.row_visible(f"{key}_toggle")]
        extras = [tr("fillers {sizes} mm", sizes=" / ".join(fillers))] if fillers else []
        ends = sum(1 for key in END_PANELS if self.toggles[key].isChecked() and self.row_visible(key))
        if ends:
            extras.append(tr("{count} decor panels", count=ends))
        if self.toggles["worktop"].isChecked() and self.worktop_offered():
            extras.append(tr("worktop {thickness} mm", thickness=_mm(v["worktop_thickness"])))
            if self.cutout_offered() and self.choices["cutout"].currentData() != "none":
                shape = self.choices["cutout_shape"].currentData()
                size = f"Ø{_mm(v['cutout_width'])}" if shape == "round" else \
                    f"{_mm(v['cutout_width'])}×{_mm(v['cutout_depth'])}"
                extras.append(f"{cutout_kind_name(self.choices['cutout'].currentData(), shape)} {size}")
        back = self.back_type()
        sizes = {"groove": f" · {_mm(v['back_groove_depth'])} mm", "rabbet": f" · {_mm(v['back_rabbet_depth'])} mm"}
        pieces = self.choices["back_split"].currentData()
        split = "" if pieces == "none" or back == "none" else " · " + tr("split")
        name = tr(BACK_TEXTS["bare"]) if self.choices["back_type"].currentData() == "bare" else back_name(back)
        rails = []          # November 2026: the rails, in the back step
        if self.row_visible("back_rail_height") and v["back_rail_height"]:
            rails.append(tr("back rail {height} mm", height=_mm(v["back_rail_height"])))
        if self.row_visible("front_rail_height") and v["front_rail_height"]:
            rails.append(tr("front rail {height} mm", height=_mm(v["front_rail_height"])))
        if self.row_visible("headboard_height") and v["headboard_height"]:
            rails.append(tr("headboard {height} mm", height=_mm(v["headboard_height"])))
        if self.choices["body"].currentData() != "carcass":
            self.step("back").set_summary(" · ".join(rails) or tr("no rails"))
        else:
            self.step("back").set_summary(" · ".join([f"{name}{split}{sizes.get(back, '')} · "
                                                      f"{_mm(v['back_thickness'])} mm"] + rails))
        self.step("fillers").set_summary(" · ".join(extras) or tr("none"))
        z = _mm(self.position_inputs["z"].value())
        wall = self.wall()
        if isinstance(wall, int):
            where = tr("automatic") if self.auto_position.isChecked() else f"{_mm(self.wall_offset.value())} mm"
            position = tr("wall {number} · {where} · Z {z} mm", number=wall, where=where, z=z)
        elif self.auto_position.isChecked():
            position = tr("automatic · Z {z} mm", z=z)
        else:
            position = f"X {_mm(self.position_inputs['x'].value())} · Z {z} mm"
        self.step("position").set_summary(position)
