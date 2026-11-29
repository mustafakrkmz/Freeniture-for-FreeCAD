"""The bound part lesson (stage BP2; November 2026 in a real niche): "Bound part: a shelf in a niche".

The bound part revision (stage 4): inside a cabinet the cabinet's own parts do the work, so the lesson is where a
bound part is at home, a niche between two walls. A U-shaped room 600 / 1000 / 600 mm, the "Bound part" page, a click
on the wall at the back of the niche (the card says "Niche between Wall 1 and Wall 3"), "How many?" 3, "＋ Shelf here",
and the niche made wider: the shelves follow its walls. Registered with ``mobilya.services.lessons.register``
(``lesson_book`` imports this module, so the list always has it). Model checks read the lesson's own project
(``project_describe``: ``room`` and ``bound_parts`` with their specification and copies); the clicked space comes from
the panel (``bound.place``, ``bound.pieces``). Pure Python.
"""
from typing import Any

from .lessons import Check, Context, Lesson, Step, all_of, panel_is, register

WALLS = (600.0, 1000.0, 600.0)  # the lesson's niche: wall 1, the back wall 2, wall 3 (mm)
WIDER = 1200.0                   # the back wall after the change: the niche's width (mm)
SHELVES = 3


def bound_parts(context: Context) -> list[dict[str, Any]]:
    return [p for p in (context.project() or {}).get("bound_parts", []) if p.get("state") != "error"]


def spread(count: int = 1) -> Check:
    """A bound part spread evenly in its space with at least ``count`` copies, all of them built."""
    def check(context: Context) -> bool:
        for part in bound_parts(context):
            layout = (part.get("spec") or {}).get("layout") or {}
            if layout.get("mode") == "spread" and int(layout.get("count", 1)) >= count \
                    and len(part.get("copies", ())) >= count:
                return True
        return False
    return check


def niche_room(context: Context) -> bool:
    """A U-shaped room: three walls, the middle one the back of the niche."""
    room = (context.project() or {}).get("room") or {}
    spec = room.get("spec") or {}
    return spec.get("shape") == "u" and len(spec.get("walls") or ()) == 3


def follows(width: float = WIDER) -> Check:
    """The niche is ``width`` wide (its back wall) and a bound part's boards span it."""
    def check(context: Context) -> bool:
        walls = (((context.project() or {}).get("room") or {}).get("spec") or {}).get("walls") or ()
        if len(walls) != 3 or abs(float(walls[1].get("length", 0.0)) - width) > 0.5:
            return False
        return any(any(abs(float(size) - width) <= 0.5 for size in copy.get("size", ()))
                   for part in bound_parts(context) for copy in part.get("copies", ()))
    return check


NICHE_SHELF = Lesson(
    "bound_niche", "Bound part: a shelf in a niche",
    "Click into a niche between two walls, put shelves there; they follow the walls.", (
        Step("room_mode", "At the top of the panel choose 'Kitchen': the room's walls make the niche.",
             "A bound part is for what a cabinet cannot do itself: a niche, the space between two cabinets, a sloped "
             "ceiling.",
             "room", "types.type_choice=room", panel_is("mode", "room")),
        Step("room", "Step 'Room and walls': choose 'U-shaped', make the walls 600, 1000 and 600 mm and press 'Create "
                     "the room'.",
             "Wall 2 is the back of the niche, walls 1 and 3 its sides.",
             "room", "kitchen.room_button", niche_room, lasting=True),
        Step("mode", "At the top of the panel choose 'Bound part'.",
             "A bound part is a board sized by the faces around it; it follows them when they move.",
             "bound_space", "types.type_choice=bound", panel_is("mode", "bound")),
        Step("click", "In the 3D view click wall 2, at the back of the niche: the card says where the space is.",
             "The mouse shows the board a click would make before you click. Another click shows another space.",
             "bound_space", "bound.clicks.box", panel_is("bound.place", "niche")),
        Step("pieces", "'Shelf' is chosen. Under 'How many?' choose 3.",
             "The shelves share the niche with equal gaps between them, from the floor to the ceiling.",
             "bound_shelf", "bound.clicks.box.pieces=3", panel_is("bound.pieces", SHELVES)),
        Step("shelf", "Press '＋ Shelf here'.",
             "One Undo step makes all three. Their joints follow the workshop standard; 'Change' beside them shows "
             "the rules.",
             "bound_shelf", "bound.clicks.box.create_button", spread(SHELVES), lasting=True),
        Step("follow", "Choose 'Kitchen' at the top, make wall 2 1200 mm and press '✓ Apply room changes': the shelves "
                       "follow the walls.",
             "They are bound to the walls' inner faces: they change with the niche, in FreeCAD too.",
             "bound_follow", "kitchen.room_button", all_of(follows(), spread(SHELVES)), lasting=True),
    ), mode="cabinet", order=65)

register(NICHE_SHELF, replace_existing=True)

__all__ = ["NICHE_SHELF", "bound_parts", "follows", "niche_room", "spread"]
