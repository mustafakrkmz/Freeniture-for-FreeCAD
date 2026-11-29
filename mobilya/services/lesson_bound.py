"""The bound part lesson (stage BP2): "Bound part: a shelf in a niche".

An empty carcass, the "Bound part" page, a click into the space above its top shelf, "Bound part" chosen over the
cabinet's own parts (November 2026: inside a cabinet the page offers those first), "＋ Shelf here", two copies,
and the cabinet made narrower: the shelves follow its sides. Registered with ``mobilya.services.lessons.register``
(``lesson_book`` imports this module, so the list always has it). Model checks read the lesson's own project
(``project_describe``: ``bound_parts`` with their specification and copies); the clicked space comes from the panel
(``bound.space``). Pure Python.
"""
from typing import Any

from .lessons import Check, Context, Lesson, Step, all_of, has_cabinet, panel_is, panel_test, register

NARROWER = 700.0                 # the lesson's cabinet width after the change (mm)
SIDE = 18.0                      # the carcass sides of the lesson's cabinet (mm)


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


def follows(width: float = NARROWER) -> Check:
    """The cabinet is ``width`` wide and a bound part's boards span its inside (width − 2 sides)."""
    inside = width - 2 * SIDE

    def check(context: Context) -> bool:
        if not has_cabinet(width=width)(context):
            return False
        return any(any(abs(float(size) - inside) <= 0.5 for size in copy.get("size", ()))
                   for part in bound_parts(context) for copy in part.get("copies", ()))
    return check


NICHE_SHELF = Lesson(
    "bound_niche", "Bound part: a shelf in a niche",
    "Click into a space between boards, add a shelf there; it follows the cabinet.", (
        Step("cabinet", "The form holds an empty carcass with two shelves and no doors. Press '＋ Add cabinet'.",
             "A bound part fits any space between boards: in a cabinet, in a wall niche, between two bound parts.",
             "add", "create_button", has_cabinet(door_count=0), lasting=True),
        Step("mode", "At the top of the panel choose 'Bound part'.",
             "A bound part is a board sized by the faces around it; it follows them when they move.",
             "bound_space", "types.type_choice=bound", panel_is("mode", "bound")),
        Step("click", "In the 3D view click the back panel above the top shelf: the faces around that space light up "
                      "with their names.",
             "Below, above, left, right, in front, behind: the nearest face each way. Doors and drawer fronts are "
             "looked through; Esc cancels picking a face.",
             "bound_space", "bound.clicks.box", panel_test("bound.space", bool)),
        Step("bound", "This space is inside the cabinet, so the panel first offers the cabinet's own parts. For this "
                      "lesson choose 'Bound part' above them.",
             "Shelves, uprights, drawers and doors inside a cabinet are best made as its own parts; a bound part is "
             "for what the cabinet cannot do itself: a niche, the space between two cabinets, a sloped ceiling.",
             "bound_space", "bound.clicks.inside.card.into", panel_is("bound.into", "bound")),
        Step("shelf", "'Shelf' is chosen, spread in the space: press '＋ Shelf here'.",
             "One copy sits in the middle of the space, with equal gaps above and below it. One Undo step.",
             "bound_shelf", "bound.clicks.box.create_button", spread(1), lasting=True),
        Step("edit", "The shelf is a part of the cabinet now: the panel is back on the cabinet, with the shelf's own "
                     "page. Press 'Edit its place and joints…'.",
             "A click on the shelf later opens this page too: its cut list, drawing and labels are the cabinet's. "
             "Its place, copies and joints are on the bound part page.",
             "bound_copies", "hosted_page.edit_button", panel_is("mode", "bound")),
        Step("copies", "Make 'Copies' 2: the two shelves share the space evenly. The change is made at once.",
             "Every change of a bound part is one Undo step (Edit ▸ Undo).",
             "bound_copies", "bound.clicks.box.count", spread(2), lasting=True),
        Step("follow", "Choose 'Cabinet' at the top, make the width 700 mm and press '✓ Apply changes': the shelves "
                       "follow the sides.",
             "They are bound to the inner faces of the sides: FreeCAD follows them too when you change the cabinet's "
             "Width in its property view.",
             "bound_follow", "update_button", all_of(follows(), spread(2)), lasting=True),
    ), mode="cabinet", order=65)

register(NICHE_SHELF, replace_existing=True)

__all__ = ["NICHE_SHELF", "bound_parts", "follows", "spread"]
