"""JSON Schemas of the command arguments, generated from the domain dataclasses.

Types and defaults come from the dataclass fields (``Cabinet``, ``SolidFurniture``, ``Wall``,
``Opening``); choices, ranges and units from the domain's own constants, so the schema can never allow
less than the domain. The domain stays the authority: anything it refuses is refused with its own
translated message (see ``registry.Command.validate``). Descriptions are English source strings
translated through ``tr()``; units are given in the text and as ``x-unit``. Pure Python.
"""
from dataclasses import MISSING, fields
from typing import Any

from mobilya.domain import cabinet as cab
from mobilya.domain import handles, legs
from mobilya.domain.sliding import SYSTEMS as SLIDING_SYSTEMS
from mobilya.domain import room as room_model
from mobilya.domain.solid import model as solid
from mobilya.domain.solid.joints import JOINT_KINDS, TENON_STYLES, THROUGH_STYLES
from mobilya.i18n import tr

# field: (label, unit, note). Labels reuse the panel's own texts where it has one.
CABINET_FIELDS = {
    "width": ("Width", "mm", ""),
    "height": ("Height", "mm", ""),
    "depth": ("Depth", "mm", ""),
    "panel_thickness": ("Carcass board", "mm", ""),
    "back_thickness": ("Back board", "mm", ""),
    "shelf_count": ("Number of shelves", "pcs", "In every bay (see bay_shelves)."),
    "material": ("Carcass material", "", ""),
    "back_material": ("Back and drawer bottom", "", ""),
    "plinth_height": ("Plinth height", "mm", "Height of the plinth, legs or feet; 0 = none."),
    "plinth_setback": ("Plinth setback", "mm", ""),
    "base_type": ("Base", "", "plinth: a plinth, the sides reach the floor; legs; plinth_legs: legs behind a plinth "
                  "clipped on them."),
    # November 2026: the base and the legs (domain/legs.py).
    "leg_model": ("Legs", "", "adjustable: hidden kitchen legs; metal_round/metal_square: adjustable metal legs; "
                  "leveller: screw-in levelling feet; glide: plastic glides 4–7 mm; cone, prism (tapered square), "
                  "square: furniture legs; cone_tip, prism_tip: solid wood with a metal tip; bun, turned, hairpin, "
                  "metal_cone: luxury legs."),
    "leg_top": ("Leg size at the top", "mm", "Ø or side; 0 = the model's usual size."),
    "leg_bottom": ("Leg size at the floor", "mm", "A tapered leg; 0 = the model's usual size."),
    "leg_colour": ("Leg colour", "", "\"\" = the model's first colour."),
    "leg_accent": ("Colour of the metal tip", "", "\"\" = the model's first."),
    "leg_inset": ("Legs in from the sides", "mm", "Their centres from the outer sides; 0 = the model's rule."),
    "leg_edge": ("Legs in from the front and the back", "mm", "Their centres; 0 = the model's rule. Behind a "
                 "clip-on plinth the plinth's setback places them (plinth_setback, at most 100 mm)."),
    "leg_rods": ("Rods of a hairpin leg", "pcs", ""),
    "plinth_back": ("Plinth at the back too", "", ""),
    "plinth_back_setback": ("Back plinth in from the back", "mm", ""),
    "plinth_supports": ("Plinth supports", "pcs", "Boards between the front and the back plinth of a wide cabinet "
                        "(a plinth between the sides only)."),
    "plinth_support_positions": ("Plinth support positions", "mm", "Their centres from the left side; [] = "
                                 "equally spaced (one: centred)."),
    "door_count": ("Number of doors", "pcs", "In every bay."),
    "hinge_side": ("Hinge side", "", ""),
    "hinge_angle": ("Hinge opening angle", "°", ""),
    "hinge_end": ("Hinges from the door ends", "mm", "The first and last hinge cup centre from the door ends "
                  "(60–300); hinges at a shelf move off it."),
    "door_overlay": ("Front fit", "", ""),
    "door_style": ("Door style", "", ""),
    "frame_width": ("Frame width (stiles and rails)", "mm", ""),
    "frame_panel_thickness": ("Centre panel thickness", "mm", ""),
    "frame_joint": ("Frame joint", "", "butt: the rails between the stiles, on dowels; mitre: 45° corners, glued."),
    "front_gap": ("Door gap (reveal)", "mm", ""),
    "front_thickness": ("Door/front board", "mm", ""),
    "front_material": ("Door and drawer front material", "", ""),
    "drawer_count": ("Number of drawers", "pcs", "In every bay (see drawer_bays)."),
    "drawer_height": ("Height of each drawer", "mm", "0 = the drawers share the whole front equally."),
    "drawer_heights": ("Height of every drawer", "mm", "Front heights from the bottom up, one per drawer; 0 = the "
                                                       "common share (drawer_height, or an equal share of the rest); "
                                                       "empty = all equal."),
    "drawer_position": ("Drawer position", "", ""),
    "drawer_box_thickness": ("Drawer box board", "mm", ""),
    "drawer_slide_length": ("Slide length", "mm", "0 = the longest standard slide that fits."),
    "drawer_bottom": ("Drawer bottom", "", "nailed: under the walls; groove: in a groove of the walls; rabbet: in a "
                                           "rabbet at their lower edge."),
    "gap_drawer_front": ("Their fronts", "", "Drawers between the shelves: inset (inside the opening) or overlay (over "
                                             "the carcass edges); behind doors always inset."),
    "gap_drawer_depth": ("Their depth (slide length)", "mm", "Drawers between the shelves; 0 = the longest that fits."),
    "drawer_shelves": ("Between the drawers", "", "A shelf with a drawer below and above it: fixed (a board jointed "
                                                  "like the carcass) or none (left out; the drawers keep their places)."),
    "connector": ("Carcass joints", "", ""),
    "dowel_size": ("Dowels", "", "Ø × length of the dowels: 8x30, 8x35, 8x40, 10x35 or 10x40."),
    "minifix_size": ("Minifix", "", "15: Minifix 15 with the 34 mm bolt; 15_24: with the 24 mm bolt; 12: Minifix 12."),
    "angle_type": ("Angle connector", "", "plastic or zamak: the two-part angle connector (connector angle); two "
                   "screws into each board where its drawing puts them."),
    # November 2026: Lamello Cabineo (connector cabineo).
    "cabineo_type": ("Lamello Cabineo", "", "8: Cabineo 8 (8 mm screw, other board from 9 mm); 12: Cabineo 12 (12 mm "
                     "screw, from 13 mm); 8_m6: Cabineo 8 M6 into a threaded insert M6 (boards 14–25 mm); x: Cabineo X "
                     "(open housing, the 8 or 12 mm screw)."),
    "cabineo_colour": ("Lamello Cabineo colour", "", "white or black."),
    "shelf_support": ("Shelf support", "", ""),
    "door_system": ("Doors", "", "hinged: on cup hinges; sliding: 2–4 doors on a double track between the sides."),
    "sliding_system": ("Track system", "", "bottom: rollers under the doors carry them; top: the doors hang from the "
                                           "top track."),
    "sliding_overlap": ("Overlap where the doors meet", "mm", "0 = the track system's (30 mm)."),
    "sliding_pull": ("Pull", "", "flush: a Ø50 round flush pull in every door; none: a profile of their own."),
    "sliding_soft_close": ("Soft close", "", "Soft-close dampers on every sliding door."),
    "sliding_maker": ("Sliding system of a maker", "", "A sliding system's key from the hardware library (its "
                                                       "document's door sizes and fittings); null = Freeniture's "
                                                       "generic values (sliding_system)."),
    "gap_fittings": ("Fittings in the gaps", "", "\"<bay·1000 + gap>:<kind>\" texts, kind rail (hanging rail), basket "
                                                "(pull-out wire basket) or trouser (pull-out trouser rack); e.g. "
                                                "[\"1001:rail\"]."),
    "front_design": ("CNC front design", "", "none; shaker (a 4 mm pocket inside a 70 mm border); grooves (vertical, "
                                             "every 100 mm); finger (a routed grip on the back of the top edge, no "
                                             "handle). For MDF fronts."),
    "corner_fitting": ("Corner fitting", "", "none; carousel (a 3/4 carousel in an L corner); magic (a pull-out corner "
                                             "system behind a blind corner's door). Shelves 0 with a fitting."),
    "shelf_pin_steps": ("Adjustment holes (each way)", "steps", "For pins, Rafix connectors and hidden supports."),
    "shelf_pin_line": ("Pin holes", "", "shelves: the adjustment holes around each shelf (shelf_pin_steps); full: "
                                        "rows every 32 mm the whole height of the sides in every bay (a full 32 mm "
                                        "system), from pin_line_bottom above the bottom to pin_line_top below the top."),
    "pin_line_bottom": ("First hole above the bottom", "mm", "Full rows: the first hole's centre above the bottom's "
                                                             "inner face (10–500)."),
    "pin_line_top": ("Last hole below the top", "mm", "Full rows: the last hole's centre at least this far below the "
                                                      "top (10–500)."),
    "shelf_inset": ("Shelf inset", "mm", "How far every shelf's front edge stands back from the front of the carcass "
                                         "(behind inset fronts); 0 = flush."),
    "top_mount": ("Place of the top", "", "over: on the top edges of the sides; inside: between the sides."),
    "bottom_mount": ("Place of the bottom", "", "inside: between the sides; under: under the sides, which stand on it (legs or no plinth)."),
    "bottom_front_overhang": ("Bottom past the front", "mm", "A bottom under the sides only; the fronts stop over it."),
    "bottom_left_overhang": ("Bottom past the left side", "mm", "A bottom under the sides only."),
    "bottom_right_overhang": ("Bottom past the right side", "mm", "A bottom under the sides only."),
    "handle_type": ("Handle", "", ""),
    "handle_spacing": ("Handle hole spacing", "mm", "Bar handles only: a multiple of 32 from 64 to 1216."),
    "handle_position": ("Handle position", "", "auto: by the rule (a base door's at the top, a wall door's at the "
                        "bottom, a tall door's 1 m from the floor); top, centre or bottom of every front."),
    # November 2026: the handles' models and colours, the drawers' own handle.
    "handle_model": ("Handle model", "", "Bar handles rail, bow, square, flat, slim, cup, wood_bar; knobs round, "
                     "square_knob, mushroom, t_knob, ring, wood_knob (of handle_type's kind); empty = the usual one."),
    "handle_finish": ("Handle colour", "", "One of the model's colours; empty = its usual one."),
    "drawer_handles": ("Drawer handles", "", "same: the doors' handle; own: drawer_handle_* below."),
    "drawer_handle_model": ("Drawer handle model", "", "A bar handle or a knob model (see handle_model)."),
    "drawer_handle_spacing": ("Drawer handle hole spacing", "mm", "0 for a knob; else a multiple of 32, 64–1216."),
    "drawer_handle_position": ("Drawer handle position", "", "auto, top, centre or bottom of each drawer front."),
    "drawer_handle_finish": ("Drawer handle colour", "", "One of the model's colours; empty = its usual one."),
    "model_holes": ("Holes in the 3D model", "", ""),
    "partition_count": ("Partitions (uprights)", "pcs", ""),
    "bay_widths": ("Bay widths", "mm", "Clear widths of the first bays; empty = equal bays."),
    "bay_shelves": ("Shelves per bay", "pcs", "Empty = shelf_count in every bay."),
    "shelf_layouts": ("Shelf layouts", "", "The gaps between the shelves of each bay from the bottom, one text per bay "
                                         "from the left: = an equal share of the rest, 300 a 300 mm gap, 600/3 600 mm "
                                         "split into 3 equal gaps, =/2 an equal share split in two; e.g. [\"300 = = "
                                         "400\"]. It decides the shelves of every bay; empty = shelf_count / "
                                         "bay_shelves at equal spacing."),
    "splits": ("Gaps split further", "", "A gap between the shelves split again, as deep as wanted, one text per "
                                       "split: the space (B1G2 = bay 1, gap 2 from the bottom; B1G2.1 = the first "
                                       "space a split of it makes, from the left or the bottom), x (intermediate "
                                       "uprights side by side) or z (intermediate shelves one above the other), then "
                                       "the clear sizes like a shelf layout; e.g. [\"B1G2 x = 300\", \"B1G2.1 z = =\"]. "
                                       "An upright stands only on and under fixed shelves: put them in fixed_shelves."),
    "fixed_shelves": ("Shelves kept fixed", "", "Shelf roles (shelf_02, shelf_b1_02, ishelf_b1g2_1_1) made fixed for "
                                                "an upright on or under them; they stay fixed, also without it."),
    "space_doors": ("Doors over split spaces", "", "Doors over spaces the splits make, one text each: a space "
                                                   "(B1G2.1, also a split one: the door covers what is inside), "
                                                   "spaces side by side of one split (B1G2.1.2-3: one door over the "
                                                   "spaces 2 to 3 of B1G2.1), 'pair' for two doors meeting in the "
                                                   "middle; e.g. [\"B1G2.2\", \"B1G2.1.2-3 pair\"]. A whole gap "
                                                   "takes a door of the door map (gap_doors)."),
    "space_drawers": ("Drawers in split spaces", "", "A drawer in each of these spaces the splits make (not split "
                                                     "further), e.g. [\"B1G2.1.1\"]; its slides go on the side, "
                                                     "partition or intermediate upright beside it."),
    "bends": ("Bent edges", "", "The cabinet's edges bent round by kerfs, one text each: the edge (front_left, "
                                 "front_right, back_left, back_right, top_left, top_right, top_front, top_back, "
                                 "bottom_left, bottom_right, bottom_front, bottom_back), its outside radius, how far "
                                 "the board runs on past the arc (extend=40, or extend=far: to the far side, replacing "
                                 "the top or bottom), board=top|bottom to bend the top (bottom) into the side instead "
                                 "of the side into it, join=glue for no dowels where the run meets a board, support=2 "
                                 "formers under the arc, cover=3 a flexible lining inside it: [\"front_left "
                                 "radius=150 extend=40\", \"top_right radius=200 support=2\"]. Two bent edges never "
                                 "meet at a corner. The boards, shelves (set back), doors and hinges follow."),
    "kerf_width": ("Kerf width", "mm", "The cutter's diameter (or saw blade) the kerfs of a bend are cut with."),
    "kerf_pitch": ("Kerf spacing", "mm", "From the middle of one kerf to the middle of the next."),
    "kerf_skin": ("Skin left", "mm", "What the kerfs leave of the board on its outer face."),
    "drawer_bays": ("Drawer bays", "", "Bay numbers (1 = left) with drawers; empty = every bay."),
    "gap_drawers": ("Drawers between the shelves", "", "A drawer in each of these gaps between the shelves: bay × 1000 "
                                                       "+ gap (both from 1, gap 1 the lowest); empty = none."),
    "gap_doors": ("Door map", "", "A door over gaps between the shelves: first bay × 1000000 + last bay × 10000 + "
                                  "lowest gap × 100 + highest gap (bays and gaps from 1, the gaps of the first bay); "
                                  "the bays need door_count 0. Each door's fit (overlay/inset) and hinge edge "
                                  "(left/right/top/bottom) are part exceptions (part_change)."),
    "back_type": ("Back", "", ""),
    "back_split": ("Back split", "", "The back in pieces for packing: none, count (back_split_count equal pieces), "
                                     "every (back_split_every mm), bays (at the partitions), sizes (back_split_sizes, a "
                                     "shelf layout like '600 = =')."),
    "back_split_count": ("Back pieces count", "pcs", "Into so many equal pieces (2 to 10)."),
    "back_split_every": ("Back split every", "mm", "A piece every so many mm."),
    "back_split_axis": ("Back split cuts", "", "width: cuts across the width (pieces side by side); height: across "
                                               "the height."),
    "back_split_sizes": ("Back pieces", "", "The pieces' sizes from the left (or the bottom), like a shelf layout."),
    "back_groove_setback": ("Groove from the rear edge", "mm", "Back in a groove: the rear edge to the back face of "
                                                               "the back."),
    "back_groove_depth": ("Groove depth", "mm", "Back in a groove: its depth in the sides, the bottom and the top (at "
                                                "least 6 mm of board stays)."),
    "back_rabbet_depth": ("Rabbet depth", "mm", "Back in a rabbet: its depth in the sides, the bottom and the top, at "
                                                "most 60 % of the board's thickness."),
    "top_front_overhang": ("Top past the front", "mm", "The top reaching past the carcass front (a top over the "
                                                       "sides); the fronts stop under it."),
    "top_left_overhang": ("Top past the left side", "mm", "The top reaching past the left side."),
    "top_right_overhang": ("Top past the right side", "mm", "The top reaching past the right side."),
    "top_back_overhang": ("Top past the back", "mm", "A table's top reaching past the back."),
    "body": ("What it is", "", "carcass: a cabinet (a box); table: a table, desk or bench (a top on two sides, or on "
             "legs under aprons with base_type legs; no bottom, doors, drawers or partitions); bed: no top, the "
             "mattress on the bottom, headboard_height for a headboard."),
    "back_rail_height": ("Back rail height", "mm", "The rail at the top back of an open back (a desk's modesty "
                                                   "panel); 0: none."),
    "front_rail_height": ("Front rail height", "mm", "A table's or bench's apron under the top at the front, a bed's "
                                                     "footboard; 0: none."),
    "headboard_height": ("Headboard", "mm", "A bed's headboard: how far it rises above the bed (0: none)."),
    "corner_type": ("Cabinet shape", "", ""),
    "corner_side": ("Corner side", "", ""),
    "corner_width": ("Length of the second arm", "mm", ""),
    "blind_width": ("Hidden (blind) part", "mm", ""),
    "corner_filler": ("Corner filler", "mm", ""),
    "corner_cleats": ("Corner cleats", "", ""),
    "filler_left": ("Filler width on the left", "mm", "0 = none."),
    "filler_right": ("Filler width on the right", "mm", "0 = none."),
    "filler_top": ("Filler height to the ceiling", "mm", "0 = none."),
    "worktop_thickness": ("Worktop thickness", "mm", "0 = no worktop."),
    "worktop_overhang": ("Overhang in front of the doors", "mm", ""),
    "worktop_material": ("Worktop material", "", ""),
    "cutout": ("Cut-out", "", ""),
    "cutout_width": ("Cut-out width (along the run)", "mm", ""),
    "cutout_depth": ("Cut-out depth (front to back)", "mm", ""),
    "cutout_position": ("Cut-out centre from the left side", "mm", "0 = centred over the cabinet."),
    "cutout_shape": ("Cut-out shape", "", "rect, round (a circle: its depth is its width) or ellipse (width × depth)."),
    "unit_type": ("Unit type", "", ""),
    "appliance": ("Appliance", "", "Catalogue key of the appliance in the slot."),
    "appliance_size": ("Appliance size", "mm", "Width, height and depth; empty = the slot."),
    "niche_heights": ("Niche heights", "mm", "Clear heights from the bottom up; empty = no niche."),
    "niche_bottom": ("Height of the appliance's floor", "mm", ""),
    "niche_front": ("Niche front", "", ""),
    "niche_split": ("Height of the lower door", "mm", "0 = one door."),
    "niche_appliances": ("Appliances in the niches", "", "Catalogue keys separated by ';'."),
    "cutout_appliance": ("Appliance in the cut-out", "", "Catalogue key of the hob or sink."),
    "overrides": ("Part exceptions", "", "Settings of single parts after the rules, by the part's role "
                                         "(see part_adjustable and part_change)."),
    "rule_values": ("Production rule values", "", "What a production rule set gave the parts (doors: hinges; jointed "
                                                  "boards: connectors), under their own settings (see rules_apply)."),
    "rule_set": ("Production rule set applied", "", "key@version of the set applied last; empty = none."),
    "hinge_system": ("Hinge system", "", "A key of the hardware library (see hardware_list), its copy as an object, "
                                         "or null for Freeniture's generic hinge."),
    "runner_system": ("Drawer runner system", "", "A key of the hardware library (see hardware_list), its copy as an "
                                                  "object, or null for Freeniture's generic slide. A metal drawer box "
                                                  "(samet_smartbox): metal sides with the runners; the workshop cuts "
                                                  "the bottom and the back."),
    # November 2026: a metal drawer box.
    "box_height": ("Metal drawer box height", "", "The maker's key (samet_smartbox: none 99 mm, single 155 mm, double "
                                                  "219 mm with gallery rails); \"\" = the lowest. A drawer too low for "
                                                  "it takes the highest that fits."),
    "box_load": ("Metal drawer box load", "kg", "samet_smartbox: 40, or 65 (runners from 450 mm)."),
    "box_colour": ("Metal drawer box colour", "", "The maker's key (samet_smartbox: white, grey); \"\" = its first."),
    "hole_template": ("Hole template", "", "A copy of a hole template (JSON text or object: a name and rules, one "
                                           "object per connector kind or shelf_pin with steps [[up to mm, count], "
                                           "…], longer, start, end, dowels; a kind left out follows Freeniture's "
                                           "rule); empty = Freeniture's rule. The cabinet's connector stays its own."),
    "own_connector": ("Own connector", "", "A copy of the workshop's own connector (JSON text or object: key, name, "
                                           "holes [surface face | edge | host, diameter, depth (0 = through), "
                                           "from_end, off_centre, shift, name], parts, spacing, end), used where the "
                                           "connector is \"own\"; empty = none."),
    "hung": ("Hangs on the wall", "", "Follows the height above the floor: from 300 mm the cabinet hangs and the "
                                      "bottom edges of its sides are edge banded. A given value is replaced."),
    # Quality round (N5): the stage K+ fields, with the panel's own labels.
    "end_panel_left": ("Decor end panel on the left (a visible end)", "", ""),
    "end_panel_right": ("Decor end panel on the right (a visible end)", "", ""),
    "end_panel_back": ("Decor panel over the back (island, peninsula)", "", ""),
    "end_panel_thickness": ("Decor panel thickness", "mm", "0 = as thick as the doors (front_thickness)."),
    "worktop_back_overhang": ("Worktop beyond the back (seating side)", "mm", ""),
    "worktop_end_overhang": ("Worktop beyond the decor end panels", "mm", ""),
    "duct_diameter": ("Duct hole of the hood", "mm", "0 = none."),
}
CABINET_CHOICES = {
    "base_type": cab.BASE_TYPES, "leg_model": tuple(legs.MODELS), "leg_colour": ("", *legs.FINISHES),
    "leg_accent": ("", *legs.METALS), "hinge_side": cab.HINGE_SIDES, "hinge_angle": cab.HINGE_ANGLES,
    "door_overlay": cab.DOOR_OVERLAYS, "door_style": cab.DOOR_STYLES, "drawer_position": cab.DRAWER_POSITIONS,
    "connector": (*cab.CONNECTOR_CHOICES, "own"), "dowel_size": tuple(cab.DOWEL_SIZES), "minifix_size": tuple(cab.MINIFIX_SIZES), "angle_type": tuple(cab.ANGLE_TYPES), "cabineo_type": tuple(cab.CABINEO_TYPES), "cabineo_colour": tuple(cab.CABINEO_COLOURS), "body": cab.BODY_TYPES, "shelf_support": cab.SHELF_SUPPORT_CHOICES, "handle_type": cab.HANDLE_TYPES,
    "top_mount": cab.TOP_MOUNTS, "bottom_mount": cab.BOTTOM_MOUNTS,
    "handle_model": ("", *handles.MODELS), "drawer_handle_model": ("", *handles.MODELS),
    "handle_finish": ("", *legs.FINISHES), "drawer_handle_finish": ("", *legs.FINISHES),
    "drawer_handles": ("same", "own"), "drawer_handle_position": cab.HANDLE_POSITIONS,
    "frame_joint": cab.FRAME_JOINTS, "handle_position": cab.HANDLE_POSITIONS,
    "drawer_bottom": cab.DRAWER_BOTTOMS, "gap_drawer_front": cab.GAP_DRAWER_FRONTS,
    "drawer_shelves": cab.DRAWER_SHELVES,
    "door_system": cab.DOOR_SYSTEMS, "sliding_system": tuple(SLIDING_SYSTEMS), "sliding_pull": cab.SLIDING_PULLS,
    "corner_fitting": cab.CORNER_FITTINGS, "front_design": ("none", "shaker", "grooves", "finger"),
    "back_type": cab.BACK_TYPES, "back_split": cab.BACK_SPLITS, "back_split_axis": cab.BACK_SPLIT_AXES, "corner_type": cab.CORNER_TYPES, "corner_side": cab.CORNER_SIDES,
    "cutout": cab.CUTOUT_TYPES, "cutout_shape": cab.CUTOUT_SHAPES, "unit_type": cab.UNIT_TYPES, "niche_front": cab.NICHE_FRONTS,
}
# (minimum, maximum, exclusive minimum) as the domain checks them; None = no limit.
CABINET_RANGES = {
    "shelf_count": (0, 100), "door_count": (0, cab.MAX_DOORS), "drawer_count": (0, cab.MAX_DRAWERS),
    "partition_count": (0, cab.MAX_PARTITIONS), "shelf_pin_steps": (0, cab.MAX_SHELF_PIN_STEPS),
    "front_gap": (0, 10), "plinth_supports": (0, cab.MAX_PLINTH_SUPPORTS), "leg_rods": (2, 4),
}
CABINET_POSITIVE = ("width", "height", "depth", "panel_thickness", "back_thickness", "front_thickness",
                    "drawer_box_thickness", "frame_width", "frame_panel_thickness", "corner_width", "blind_width")
CABINET_TEXTS = ("material", "back_material", "front_material", "worktop_material")

SOLID_FIELDS = {
    "kind": ("Furniture type", "", ""),
    "length": ("Length", "mm", "Chair: overall width."),
    "width": ("Width", "mm", "Chair: overall depth at the seat."),
    "height": ("Height to the top surface", "mm", "Chair: overall height."),
    "top_thickness": ("Top thickness", "mm", ""),
    "plank_width": ("Widest plank", "mm", ""),
    "end_overhang": ("Overhang at the ends", "mm", ""),
    "overhang": ("Overhang at the front and back", "mm", ""),
    "leg_size": ("Leg size (square)", "mm", ""),
    "leg_shape": ("Leg shape", "", ""),
    "foot_size": ("Foot size at the floor", "mm", ""),
    "apron_height": ("Apron height", "mm", ""),
    "rail_thickness": ("Apron thickness", "mm", ""),
    "apron_setback": ("Apron set back from the leg face", "mm", ""),
    "stretchers": ("Stretchers", "", ""),
    "stretcher_elevation": ("Stretchers above the floor", "mm", ""),
    "stretcher_height": ("Stretcher height", "mm", ""),
    "stretcher_thickness": ("Stretcher thickness", "mm", ""),
    "shelf_height": ("Shelf height (top of the slats)", "mm", "0 = no shelf."),
    "slat_width": ("Shelf slat width", "mm", ""),
    "slat_thickness": ("Shelf slat thickness", "mm", ""),
    "joint": ("Joint type", "", ""),
    "tenon_length": ("Tenon length", "mm", "0 = automatic."),
    "top_fixing": ("Top fixing", "", ""),
    "species": ("Wood species", "", ""),
    "seat_height": ("Seat height", "mm", ""),
    "back_angle": ("Back angle", "°", ""),
    "back_leg_depth": ("Back leg depth", "mm", ""),
    "back_style": ("Chair back", "", ""),
    "back_count": ("Number of slats", "pcs", ""),
    "back_slat_width": ("Slat width", "mm", ""),
    "back_slat_thickness": ("Slat thickness", "mm", ""),
    "back_rail_height": ("Back rail height", "mm", ""),
    "overrides": ("Part exceptions", "", "Settings of single parts after the rules, by the part's role "
                                         "(see part_adjustable and part_change)."),
    "tenon_style": ("Where two tenons meet", "", "mitred: tenons meeting in a leg are mitred and longer."),
    "stretcher_tenon": ("Stretcher tenons", "", "through, wedged; tusk (keyed) on trestle tables."),
    # Quality round (N5): the stage D+ fields, with the panel's own labels.
    "post_width": ("Post width", "mm", ""),
    "foot_height": ("Foot height", "mm", ""),
    "arm_height": ("Arm height (top of the arms)", "mm", "0 = no arms."),
    "arm_width": ("Arm width", "mm", ""),
    "arm_thickness": ("Arm thickness", "mm", ""),
    "arm_overhang": ("Arms past the front legs", "mm", ""),
    "splay_x": ("Legs lean out at the ends", "°", ""),
    "splay_y": ("Legs lean out at the front and back", "°", ""),
}
SOLID_CHOICES = {"kind": solid.KINDS, "leg_shape": solid.LEG_SHAPES, "stretchers": solid.STRETCHER_TYPES,
                 "joint": JOINT_KINDS, "top_fixing": solid.TOP_FIXINGS, "back_style": solid.BACK_STYLES,
                 "tenon_style": TENON_STYLES, "stretcher_tenon": THROUGH_STYLES}
SOLID_POSITIVE = ("length", "width", "height", "top_thickness", "plank_width", "leg_size", "foot_size",
                  "apron_height", "rail_thickness", "stretcher_height", "stretcher_thickness", "slat_width",
                  "slat_thickness", "seat_height", "back_leg_depth", "back_slat_width", "back_slat_thickness",
                  "back_rail_height")


WALL_TEXTS = {"length": ("Wall length", "mm"), "thickness": ("Wall thickness", "mm"),
              "height": ("Wall height", "mm"), "angle": ("Corner angle with the previous wall", "°")}
OPENING_TEXTS = {"id": ("Opening number", ""), "kind": ("Opening type", ""), "wall": ("Wall", ""),
                 "position": ("From the start of the wall", "mm"), "width": ("Width", "mm"),
                 "height": ("Height", "mm"), "elevation": ("Height above the floor", "mm"), "depth": ("Depth", "mm"),
                 "hinge": ("Hinge side", ""), "swing": ("Opens", "")}
NAME_TEXTS = {"cabinet": "Internal name of the cabinet (from project_describe), e.g. Cabinet001.",
              "solid": "Internal name of the solid-wood piece (from project_describe), e.g. SolidPiece001."}
WORD_UNITS = ("pcs", "steps")      # translated; mm and ° read the same in every language


def _type_name(item: Any) -> str:
    kind = item.type if isinstance(item.type, str) else getattr(item.type, "__name__", str(item.type))
    return kind.split("[")[0].split("|")[0].strip()


def describe(label: str, unit: str = "", note: str = "") -> str:
    """``Width (mm). 0 = none.`` in the active language."""
    text = tr(label)
    if unit:
        text += f" ({tr(unit) if unit in WORD_UNITS else unit})"
    if note:
        text += ". " + tr(note)
    return text


def _field_schema(name: str, kind: str, default: Any, table: dict, choices: dict, ranges: dict,
                  positive: tuple, texts: tuple) -> dict[str, Any]:
    label, unit, note = table.get(name, (name, "", ""))
    schema: dict[str, Any] = {"description": describe(label, unit, note)}
    if unit:
        schema["x-unit"] = unit
    if kind == "bool":
        schema["type"] = "boolean"
    elif kind == "int":
        schema["type"] = "integer"
    elif kind == "float":
        schema["type"] = "number"
    elif kind == "tuple":
        # The domain also reads the native "600;400" text form.
        schema["type"] = ["array", "string"]
        schema["items"] = {"type": "number"}
        default = list(default)
    else:
        schema["type"] = "string"
    if name in choices:
        schema["enum"] = list(choices[name])
    if name in ranges:
        low, high = ranges[name]
        schema["minimum"], schema["maximum"] = low, high
    elif kind in ("float", "int") and name not in choices:
        schema["exclusiveMinimum" if name in positive else "minimum"] = 0
    if name in texts:
        schema["minLength"], schema["maxLength"] = 1, 120
    schema["default"] = default
    return schema


def _dataclass_properties(cls: type, table: dict, choices: dict, ranges: dict, positive: tuple,
                          texts: tuple) -> dict[str, Any]:
    defaults = cls()
    return {item.name: _field_schema(item.name, _type_name(item), getattr(defaults, item.name), table, choices,
                                     ranges, positive, texts) for item in fields(cls)}


def cabinet_properties() -> dict[str, Any]:
    properties = _dataclass_properties(cab.Cabinet, CABINET_FIELDS, CABINET_CHOICES, CABINET_RANGES,
                                       CABINET_POSITIVE, CABINET_TEXTS)
    # Stage O1: a list of exceptions, as objects or as the native "role/key=value" lines.
    properties["overrides"] = {"type": ["array", "string"], "items": part_exception_schema(), "default": [],
                               "description": properties["overrides"]["description"]}
    # Production rules: the values a rule set gave, in the same form (written by rules_apply).
    properties["rule_values"] = {"type": ["array", "string"], "items": part_exception_schema(), "default": [],
                                 "description": properties["rule_values"]["description"]}
    # October 2026: the fittings in the gaps are "code:kind" texts (or one ";" separated text).
    properties["gap_fittings"] = {"type": ["array", "string"], "items": {"type": "string"}, "default": [],
                                  "description": properties["gap_fittings"]["description"]}
    properties["shelf_layouts"] = {"type": ["array", "string"], "items": {"type": "string"}, "default": [],
                                   "description": properties["shelf_layouts"]["description"]}
    properties["bends"] = {"type": ["array", "string"], "items": {"type": "string"}, "default": [],
                           "description": properties["bends"]["description"]}
    for name in ("splits", "fixed_shelves", "space_doors", "space_drawers"):     # November 2026: lists of texts
        properties[name] = {"type": ["array", "string"], "items": {"type": "string"}, "default": [],
                            "description": properties[name]["description"]}
    # Stage F: a supplier system is chosen by its library key (hardware_choose resolves the user's own ones).
    for name in ("hinge_system", "runner_system", "sliding_maker"):
        properties[name] = {"type": ["string", "object", "null"], "default": None,
                            "description": properties[name]["description"]}
    return properties


def part_exception_schema() -> dict[str, Any]:
    """One part exception: {role, key, value} or the native line ``role/key=value``."""
    return {"type": ["object", "string"], "additionalProperties": False, "required": ["role", "key", "value"],
            "properties": {"role": {"type": "string", "pattern": "^[a-z][a-z0-9_]{0,63}$",
                                    "description": describe("Stable role of the part (from part_adjustable)")},
                           "key": {"type": "string", "pattern": "^[a-z][a-z_]{0,31}$",
                                   "description": describe("Setting (from part_adjustable)")},
                           "value": {"type": ["number", "string", "boolean"],
                                     "description": describe("New value; mm for lengths")}},
            "description": tr("One part exception: the part's role, the setting and its value.")}


def cabinet_spec_schema(description: str = "") -> dict[str, Any]:
    """A partial cabinet specification: given fields override the preset (or the current cabinet)."""
    return {"type": "object", "properties": cabinet_properties(), "additionalProperties": False,
            "description": tr(description or "Cabinet parameters; the fields given override the template or the "
                                             "current values.")}


def solid_properties() -> dict[str, Any]:
    properties = _dataclass_properties(solid.SolidFurniture, SOLID_FIELDS, SOLID_CHOICES, {}, SOLID_POSITIVE,
                                       ("species",))
    # Stage D+: a list of exceptions of single parts, as objects or as the native "role/key=value" lines.
    properties["overrides"] = {"type": ["array", "string"], "items": part_exception_schema(), "default": [],
                               "description": properties["overrides"]["description"]}
    return properties


def solid_spec_schema(description: str = "") -> dict[str, Any]:
    return {"type": "object", "properties": solid_properties(), "additionalProperties": False,
            "description": tr(description or "Solid-wood piece parameters; the fields given override the template "
                                             "or the current values.")}


def placement_schema(description: str = "") -> dict[str, Any]:
    number = {"type": "number"}
    return {"type": "object", "additionalProperties": False,
            "description": tr(description or "Position of the cabinet's origin, the front left bottom corner of its "
                                             "carcass (the doors stand in front of it), in the room in mm, and the "
                                             "rotation about the vertical axis in degrees. Without a placement a new "
                                             "cabinet goes beside the others with its back on the line of their backs."),
            "properties": {"x": {**number, "description": describe("From the left (X)", "mm"), "x-unit": "mm"},
                           "y": {**number, "description": describe("Out from the wall (Y)", "mm"), "x-unit": "mm"},
                           "z": {**number, "description": describe("Height above the floor (Z)", "mm"),
                                 "x-unit": "mm"},
                           "rotation": {**number, "description": describe("Rotation", "°"), "x-unit": "°"}}}


def name_schema(what: str = "cabinet") -> dict[str, Any]:
    return {"type": "string", "minLength": 1, "description": tr(NAME_TEXTS[what])}


def label_schema() -> dict[str, Any]:
    return {"type": ["string", "null"], "description": tr("The name shown in the lists and on the drawings.")}


def wall_properties() -> dict[str, Any]:
    ranges = {"length": room_model.WALL_LENGTH, "thickness": room_model.WALL_THICKNESS,
              "height": room_model.WALL_HEIGHT, "angle": room_model.CORNER_ANGLE}
    result = {}
    for item in fields(room_model.Wall):
        low, high = ranges[item.name]
        label, unit = WALL_TEXTS[item.name]
        result[item.name] = {"type": "number", "minimum": low, "maximum": high, "default": item.default,
                             "description": describe(label, unit), "x-unit": unit}
    return result


def opening_properties() -> dict[str, Any]:
    result: dict[str, Any] = {}
    for item in fields(room_model.Opening):
        label, unit = OPENING_TEXTS[item.name]
        kind = _type_name(item)
        schema: dict[str, Any] = {"type": {"int": "integer", "float": "number"}.get(kind, "string"),
                                  "description": describe(label, unit)}
        if unit:
            schema["x-unit"] = unit
        if item.default is not MISSING:
            schema["default"] = item.default
        if item.name == "kind":
            schema["enum"] = list(room_model.OPENING_KINDS)
        elif item.name == "hinge":
            schema["enum"] = list(room_model.HINGE_SIDES)
        elif item.name == "swing":
            schema["enum"] = list(room_model.SWINGS)
        elif item.name == "id":
            schema["minimum"] = 1
        elif item.name == "wall":
            schema["minimum"], schema["maximum"] = 1, room_model.MAX_WALLS
        elif kind == "float":
            schema["minimum"] = 0
        result[item.name] = schema
    return result


def room_schema() -> dict[str, Any]:
    """A whole room as stored in the project (``Room.to_json``)."""
    return {"type": "object", "additionalProperties": False,
            "description": tr("The room as stored in the project: walls clockwise seen from above, the room on the "
                              "right of each wall; openings on the walls."),
            "properties": {
                "walls": {"type": "array", "minItems": 1, "description": tr("Walls"),
                          "items": {"type": "object", "properties": wall_properties(), "additionalProperties": False}},
                "layout": {"type": "string", "enum": list(room_model.LAYOUTS), "default": "chain",
                           "description": describe("Room layout")},
                "galley_width": {"type": "number", "minimum": room_model.GALLEY_WIDTH[0],
                                 "maximum": room_model.GALLEY_WIDTH[1], "default": 2400.0,
                                 "description": describe("Galley width", "mm"), "x-unit": "mm"},
                "origin": {"type": "array", "items": {"type": "number"}, "description": describe("Origin", "mm"),
                           "x-unit": "mm"},
                "openings": {"type": "array", "description": tr("Openings"),
                             "items": {"type": "object", "properties": opening_properties(),
                                       "required": ["id", "kind"], "additionalProperties": False}},
                "shape": {"type": "string", "enum": list(room_model.SHAPES), "default": "single",
                          "description": describe("Shape")},
                "slopes": slopes_schema()}}


def slopes_schema() -> dict[str, Any]:
    """Stage BP4: the sloped ceilings of a room (an attic)."""
    item = {"type": "object", "required": ["wall"], "additionalProperties": False, "properties": {
        "wall": {"type": "integer", "minimum": 1, "maximum": room_model.MAX_WALLS,
                 "description": tr("The wall the slope starts on (its knee wall)")},
        "knee": {"type": "number", "minimum": room_model.KNEE_HEIGHT[0], "maximum": room_model.KNEE_HEIGHT[1],
                 "default": 1000.0, "x-unit": "mm", "description": describe("Knee-wall height", "mm")},
        "angle": {"type": "number", "minimum": room_model.SLOPE_ANGLE[0], "maximum": room_model.SLOPE_ANGLE[1],
                  "default": 45.0, "x-unit": "°", "description": describe("Slope angle", "°")},
        "height": {"type": "number", "minimum": 0, "default": 0.0, "x-unit": "mm", "description": tr(
            "Instead of the angle: the height the slope reaches at the distance run (mm)")},
        "run": {"type": "number", "minimum": 0, "default": 0.0, "x-unit": "mm", "description": tr(
            "Instead of the angle: the distance from the wall where the slope reaches the height (mm); 0 = use the "
            "angle")}}}
    return {"type": "array", "items": item, "description": tr(
        "Sloped ceilings (an attic): each rises from a wall's inner face at the knee-wall height into the room until it "
        "meets the flat ceiling. The walls are cut by it. Given, they replace the room's slopes ([] removes them).")}


def path_schema(suffix: str) -> dict[str, Any]:
    return {"type": "string", "minLength": 1, "description": tr(
        "Target file ({suffix}); a relative path is taken from the Freeniture output folder.", suffix=suffix)}


def overwrite_schema() -> dict[str, Any]:
    return {"type": "boolean", "default": False, "description": tr(
        "Replace an existing file; the old one is kept beside it as .bak. Without it an existing file is never "
        "touched.")}
