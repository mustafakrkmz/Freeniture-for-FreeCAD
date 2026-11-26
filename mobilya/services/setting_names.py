"""Names of the cabinet settings a person sets once or says aloud (November 2026): each setting's name and what it
does, and the choices of the settings that have choices, in the interface language. The settings centre shows them;
the assistant's ``cabinet_options`` command gives them to an assistant, so "adjustable legs" or "confirmat" maps to
the right value. Pure Python.
"""
from typing import Any

from mobilya.domain.cabinet import CABINEO_COLOURS, CABINEO_NAMES, CABINEO_TYPES
from mobilya.domain.cabinet import (
    ANGLE_TYPE_NAMES, ANGLE_TYPES, BACK_TYPES, BASE_TYPES, CORNER_TYPES, DOOR_OVERLAYS, DOOR_STYLES, DOWEL_SIZES, DRAWER_BOTTOMS,
    DRAWER_POSITIONS, GAP_DRAWER_FRONTS, HANDLE_POSITIONS, HANDLE_TYPES, HINGE_ANGLES, HINGE_SIDES, MINIFIX_SIZES,
    back_name, base_name, corner_name, handle_name, overlay_name, shelf_support_name,
)
from mobilya.domain.cabinet import CONNECTOR_CHOICES, SHELF_SUPPORT_CHOICES
from mobilya.domain.drilling import connector_name
from mobilya.domain.handles import MODELS as HANDLE_MODELS, model_name as handle_model_name
from mobilya.domain.legs import FINISHES, MODELS, finish_name, model_name
from mobilya.i18n import tr

def labels() -> dict[str, tuple[str, str]]:
    """Setting -> (name, what it does)."""
    return {
        "width": (tr("Width"), tr("Outside width of a new cabinet.")),
        "height": (tr("Height"), tr("Outside height of a new cabinet.")),
        "depth": (tr("Depth"), tr("Outside depth of a new cabinet.")),
        "material": (tr("Carcass material"), tr("Sides, top, bottom, shelves, partitions and the drawer boxes.")),
        "panel_thickness": (tr("Carcass thickness"), tr("The carcass boards and the shelves.")),
        "top_mount": (tr("Top"), tr("Over the sides or between them; it changes the sides' height and the bands.")),
        "bottom_mount": (tr("Bottom"), tr("Between the sides or under them (legs or no plinth); it changes the "
                                          "sides' height and the bands.")),
        "shelf_count": (tr("Shelves"), tr("Shelves in every bay of a new cabinet.")),
        "shelf_support": (tr("Shelf type"), tr("On pins, on Rafix connectors, on hidden supports or fixed like the "
                                               "carcass.")),
        "back_type": (tr("Back"), tr("How the back is fitted.")),
        "back_material": (tr("Back material"), tr("The back and the drawer bottoms.")),
        "back_thickness": (tr("Back thickness"), tr("The back and the drawer bottoms.")),
        "base_type": (tr("Base"), tr("What carries the cabinet when it has a base height.")),
        "plinth_height": (tr("Base height"), tr("0 = no base: the cabinet stands on its bottom.")),
        "plinth_setback": (tr("Plinth setback"), tr("The plinth behind the front.")),
        "leg_model": (tr("Legs"), tr("The legs' model when the cabinet stands on legs.")),
        "leg_colour": (tr("Leg colour"), tr("Empty: the model's first colour.")),
        "worktop_material": (tr("Worktop material"), tr("When a cabinet has a worktop.")),
        "front_material": (tr("Door material"), tr("Doors and drawer fronts, the fillers and end panels.")),
        "front_thickness": (tr("Door thickness"), tr("Doors and drawer fronts.")),
        "door_overlay": (tr("Door fitting"), tr("Over the carcass edges, by half, or inside (inset).")),
        "front_gap": (tr("Door gap"), tr("The gap around and between the fronts.")),
        "hinge_side": (tr("Hinge side"), tr("Of a single door.")),
        "hinge_angle": (tr("Hinge angle"), tr("The hinge's opening angle; a supplier system offers its own.")),
        "hinge_end": (tr("Hinges from the door ends"), tr("The first and last hinge cup centre from the door ends; "
                                                          "a hinge at a shelf moves off it.")),
        "handle_type": (tr("Handle"), tr("The handle of new doors and drawers.")),
        "handle_spacing": (tr("Handle hole spacing"), tr("Bar handles: the distance of the two holes.")),
        "handle_position": (tr("Handle position"), tr("Where the handles go on their fronts.")),
        "handle_model": (tr("Handle model"), tr("The doors' handle by its picture; empty: the usual one.")),
        "drawer_handles": (tr("Drawer handles"), tr("The doors' handle, or one of their own.")),
        "drawer_box_thickness": (tr("Drawer box thickness"), tr("The drawer sides, front and back, in the carcass "
                                                               "material.")),
        "drawer_bottom": (tr("Drawer bottom"), tr("Under the walls, in a groove or in a rabbet.")),
        "gap_drawer_front": (tr("Drawer front between shelves"), tr("Inside the opening or over the carcass "
                                                                   "edges.")),
        "drawer_slide_length": (tr("Runner length"), tr("0 = the longest standard runner that fits.")),
        "drawer_position": (tr("Drawers"), tr("The drawer block below or above the shelves and doors.")),
        "connector": (tr("Carcass joint"), tr("New cabinets are joined with it; cabinets already made keep "
                                              "theirs.")),
        "dowel_size": (tr("Dowel size"), tr("Diameter × length.")),
        "minifix_size": (tr("Minifix size"), tr("The cam lock and its bolt.")),
        "angle_type": (tr("Angle connector"), tr("Plastic or zamak: their screws sit in different places.")),
        "cabineo_type": (tr("Lamello Cabineo"), tr("Cabineo 8, 12, 8 M6 (with a threaded insert) or X.")),
        "cabineo_colour": (tr("Cabineo colour"), tr("White or black housing.")),
        "shelf_pin_steps": (tr("Extra pin holes"), tr("32 mm pin positions above and below each shelf.")),
        "shelf_pin_line": (tr("Pin holes"), tr("Around each shelf, or rows the whole height of the sides (a full "
                                               "32 mm system).")),
        "pin_line_bottom": (tr("First hole above the bottom"), tr("Full rows: the first hole's centre above the "
                                                                  "bottom's inner face.")),
        "pin_line_top": (tr("Last hole below the top"), tr("Full rows: the last hole's centre at least this far "
                                                           "below the top.")),
    }


def choices() -> dict[str, list[tuple[Any, str]]]:
    sides = {"left": tr("Left"), "right": tr("Right"), "top": tr("Top (lift-up flap)")}
    positions = {"auto": tr("Automatic"), "top": tr("Top"), "centre": tr("Centre"), "bottom": tr("Bottom")}
    bottoms = {"nailed": tr("Under the walls"), "groove": tr("In a groove"), "rabbet": tr("In a rabbet")}
    return {
        "top_mount": [("over", tr("Over the sides")), ("inside", tr("Between the sides")),
                      ("over_left", tr("Over the left side only")), ("over_right", tr("Over the right side only"))],
        "bottom_mount": [("inside", tr("Between the sides")), ("under", tr("Under the sides")),
                         ("under_left", tr("Under the left side only")),
                         ("under_right", tr("Under the right side only"))],
        "shelf_support": [(key, shelf_support_name(key)) for key in SHELF_SUPPORT_CHOICES],
        "shelf_pin_line": [("shelves", tr("Around each shelf")), ("full", tr("The whole height (32 mm system)"))],
        "back_type": [(k, back_name(k)) for k in BACK_TYPES],
        "base_type": [(k, base_name(k)) for k in BASE_TYPES],
        "leg_model": [(k, model_name(k)) for k in MODELS],
        "leg_colour": [("", tr("The model's own"))] + [(k, finish_name(k)) for k in FINISHES],
        "door_overlay": [(k, overlay_name(k)) for k in DOOR_OVERLAYS],
        "hinge_side": [(k, sides[k]) for k in HINGE_SIDES],
        "hinge_angle": [(k, f"{k}°") for k in HINGE_ANGLES],
        "handle_type": [(k, handle_name(k)) for k in HANDLE_TYPES],
        "handle_position": [(k, positions[k]) for k in HANDLE_POSITIONS],
        "handle_model": [("", tr("The usual one"))] + [(k, handle_model_name(k)) for k in HANDLE_MODELS],
        "drawer_handles": [("same", tr("Same as the doors")), ("own", tr("Their own handle"))],
        "drawer_bottom": [(k, bottoms[k]) for k in DRAWER_BOTTOMS],
        "gap_drawer_front": [(k, {"inset": tr("Inside the opening"), "overlay": tr("Over the edges")}[k])
                             for k in GAP_DRAWER_FRONTS],
        "drawer_position": [(k, {"bottom": tr("Below"), "top": tr("Above")}[k]) for k in DRAWER_POSITIONS],
        "connector": [(k, connector_name(k)) for k in CONNECTOR_CHOICES],
        "dowel_size": [(k, k.replace("x", " × ") + " mm") for k in DOWEL_SIZES],
        "minifix_size": [(k, {"15": "Minifix 15", "15_24": tr("Minifix 15, 24 mm bolt"), "12": "Minifix 12"}[k])
                         for k in MINIFIX_SIZES],
        "angle_type": [(k, tr(ANGLE_TYPE_NAMES[k])) for k in ANGLE_TYPES],
        "cabineo_type": [(k, tr(CABINEO_NAMES[k])) for k in CABINEO_TYPES],
        "cabineo_colour": [(k, tr(CABINEO_COLOURS[k])) for k in CABINEO_COLOURS],
        "door_style": [(k, {"slab": tr("One board (slab)"), "framed": tr("Framed (shaker)")}[k]) for k in DOOR_STYLES],
        "corner_type": [(k, corner_name(k)) for k in CORNER_TYPES],
    }
