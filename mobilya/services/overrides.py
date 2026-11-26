"""Per-part exceptions as a service (stage O1): what a part offers, setting and resetting, the exception list.

This is the pure-Python API the "click to adjust" interface (O2) and the command layer call; the FreeCAD side
(``cad.cabinets.change_parts``) applies its result in one transaction. Every function takes a ``Cabinet`` and returns
data or a new ``Cabinet``; nothing here touches FreeCAD or Qt.

- ``editable_parts(cabinet)``: the parts and doors that can take exceptions, with their kind.
- ``adjustable(cabinet, role)``: what one part offers (``Adjustable``: kind, unit, range, steps such as the 32 mm pin
  row, current value, rule value, whether it is changed and the state of its exception).
- ``change(cabinet, [(role, key, value), ...])``: set (or with ``None`` reset) several exceptions at once, checked
  together (multi-select); ``set_value`` and ``reset`` for one. An impossible change raises ``ValueError`` with a
  translated reason: the same collision, pin-row, hinge, handle and drilling checks as the rules.
- ``exceptions(cabinet)`` / ``orphans(cabinet)``: the list with states and texts.
"""
from dataclasses import dataclass, replace
from functools import lru_cache
import math
from typing import Any, Iterable

from mobilya.domain.cabinet import (
    DOOR_FITS, DRAWER_BOTTOMS, FRAME_JOINTS, FRAME_ROLE, MIN_FRAME_PANEL, MIN_FRAME_WIDTH, FRONT_ROLE, GAP_DRAWER_FRONTS, HINGE_ANGLES, HINGE_SIDES, MIN_INSET_DEPTH, PART_DOOR_STYLES, PARTITION_ROLE, SHELF_BACK_PLAY,
    SHELF_CLEARANCE, SHELF_ROLE, SHELF_STEP, SHELF_SUPPORT_CHOICES, NO_CONNECTOR, THICK_ROLE, TOP_MOUNTS, Cabinet, CabinetPart,
    override_keys,
    shelf_support_name,
)
from mobilya.domain.cabinet_exceptions import (
    describe, door_fit_text, drawer_bottom_text, exception_states, frame_joint_text, handle_position_text,
    hinge_side_text,
    operation_names, gap_front_text, part_title, rule_cabinet, setting_text, top_mount_text,
)
from mobilya.domain.drilling import (
    FACE_HANDLE_EDGE, HANDLE_CLEARANCE, HANDLE_END, door_handle_rule, drilling_plan, door_handle, face_handle,
    face_handle_rule, faced_roles, handle_issue, handle_place, HANDLE_EDGE, CONNECTORS, connector_name, joint_lines,
    raw_issues,
)
from mobilya.domain.fittings import BAR_OVERHANG
from mobilya.domain.overrides import APPLIED, ORPHAN, Adjustable, replaced
from mobilya.i18n import language, tr

__all__ = ["ExceptionRow", "PartInfo", "adjustable", "change", "editable_parts", "exceptions", "marked_roles", "orphans",
           "part_kind", "reset", "set_value"]
# The Undo steps of a part change (translated when they are opened): set, back to the rule, an orphan removed.
PART_TRANSACTIONS = ("Change part", "Reset part to the rule", "Remove part exception", "Edge bands",
                     "Part materials", "Formniture design", "Take the Formniture design off", "Part shape",
                     "Smart edge banding")
# Drilling notes that only inform (a pin moved 32 mm, a pilot to drill on site): never a reason to refuse.
# November 2026: a Formniture design on a chipboard front is reported (its cut frays), not refused.
INFORMATIONAL = {"pin_moved", "skipped", "confirmat_partition", "design_material"}


@dataclass(frozen=True)
class PartInfo:
    role: str
    name: str
    kind: str                       # shelf | door | front (drawer front, appliance front) | board
    group: str = ""
    bay: int = -1


@dataclass(frozen=True)
class ExceptionRow:
    role: str
    key: str
    value: Any
    state: str                      # applied | orphan | blocked
    part: str                       # the part's name
    setting: str                    # what the exception does, in words
    text: str                       # "Shelf 3 (Bay 1): left out"
    reason: str = ""                # why an orphan or blocked exception is not applied


def part_kind(cabinet: Cabinet, role: str) -> str | None:
    """shelf, door, front or board for a part or door of the cabinet; None when it has none with that role."""
    if role in {leaf.role for leaf in cabinet.door_leaves()}:
        return "door"
    part = next((p for p in cabinet.parts() if p.role == role), None)
    if part is None:
        return None
    if SHELF_ROLE.fullmatch(role) and part.group == "shelf":
        return "shelf"
    if FRONT_ROLE.fullmatch(role):
        return "front"
    return "board"


def editable_parts(cabinet: Cabinet) -> list[PartInfo]:
    """Every part that can take an exception, and every door (a framed door is one door of five parts)."""
    result = []
    leaves = {leaf.role: leaf for leaf in cabinet.door_leaves()}
    for leaf in leaves.values():
        if leaf.framed:
            result.append(PartInfo(leaf.role, leaf.title, "door", "front", leaf.bay))
    for part in cabinet.parts():
        result.append(PartInfo(part.role, part.display_name, part_kind(cabinet, part.role) or "board", part.group,
                               part.bay))
    return result


# ------------------------------------------------------------------------------------------------ values
def _without_own(cabinet: Cabinet, role: str) -> Cabinet:
    """The cabinet without the exceptions of this part: what "the rule" means for it (November 2026: made once per
    cabinet and part)."""
    if not any(o.role == role for o in cabinet.overrides):
        return cabinet
    return _cached_without_own(cabinet, role)


@lru_cache(maxsize=256)
def _cached_without_own(cabinet: Cabinet, role: str) -> Cabinet:
    return replace(cabinet, overrides=tuple(o for o in cabinet.overrides if o.role != role))


def _part(cabinet: Cabinet, role: str) -> CabinetPart | None:
    return next((p for p in cabinet.parts() if p.role == role), None)


def _board_values(part: CabinetPart | None) -> dict[str, Any]:
    if part is None:
        return {}
    long_count, short_count = part.band_counts
    return {"name": part.display_name or part.name, "material": part.material, "band_long": long_count,
            "band_short": short_count,
            "grain": part.grain_direction or "none"}


def _values(cabinet: Cabinet, role: str, elevation: float) -> dict[str, Any]:
    """Every setting of a part as it is in this cabinet (exceptions applied)."""
    values = _board_values(_part(cabinet, role))
    leaf = cabinet.leaf(role)
    if leaf is not None:
        from mobilya.domain.drilling import hinge_count
        if leaf.span or leaf.space:
            values["fit"] = leaf.fit
        angle, system = cabinet.door_hinge(role) if not leaf.bifold else (cabinet.hinge_angle, cabinet.hinge_system)
        values.update(hinge_angle=angle, hinge_system=system.key if system is not None else "generic")
        values.update(hinge_side=leaf.hinge_side, deleted=False,
                      style="glass" if leaf.glass else "framed" if leaf.framed else "slab",
                      hinges=cabinet.hinges_for(role) or hinge_count(leaf.size[2]))
        if leaf.framed:
            values.update(frame=cabinet.frame_of(leaf), joint=cabinet.joint_of(leaf))
        if "material" not in values:            # a framed door: the material of its frame
            stile = _part(cabinet, f"{role}_stile_l")
            if stile is not None:
                values["material"] = stile.material
        if cabinet.handle_type in ("bar", "knob"):
            kind, spacing, centre, _ = door_handle(cabinet, leaf, elevation)
            rule = door_handle_rule(cabinet, leaf, elevation, spacing / 2)
            align, edge, end = handle_place(cabinet, role)
            values.update(handle=kind, handle_offset=round(centre - rule, 1) if kind != "none" else 0,
                          handle_align=align, handle_edge=edge, handle_end=end)
            if kind == "bar":
                values["handle_spacing"] = int(spacing)
    part = _part(cabinet, role)
    if part is not None and THICK_ROLE.fullmatch(role) and cabinet.corner_type != "l_shape" and not cabinet.bends             and cabinet.unit_type == "cabinet":         # November 2026: its own thickness (a plain cabinet)
        values["thickness"] = round(part.size["XYZ".index(part.thickness_axis)], 1)
    if part is not None and role == "top" and cabinet.corner_type != "l_shape":
        values["mount"] = cabinet.top_mode
    if part is not None:
        values["flip_holes"] = bool(cabinet.overrides_by_role().get(role, {}).get("flip_holes", False))
        if role in {line[0] for line in joint_lines(cabinet)}:
            values["connector"] = cabinet.connector_of(role)
    if part is not None and SHELF_ROLE.fullmatch(role) and part.group == "shelf":
        values.update(deleted=False, support=cabinet.shelf_kind(role),
                      height=round(part.position[2], 1), inset=round(part.position[1] - cabinet.front_recess, 1))
    if part is not None and PARTITION_ROLE.fullmatch(role):
        values.update(inset=round(part.position[1], 1),
                      shelves=bool(cabinet.overrides_by_role().get(role, {}).get("shelves", False)))
    if part is not None and role.startswith("drawer_") and role.endswith("_face"):
        bottom = cabinet.drawer_bottom_of(role.removesuffix("_face"))
        if bottom != "runner":
            values["bottom"] = bottom
        found = cabinet.gap_of(role)
        space = cabinet.space_of(role)
        if found is not None:
            values.update(front=cabinet.gap_front(*found), depth=cabinet.gap_drawer_slide(*found))
        elif space is not None:         # November 2026: a drawer in a space of a split
            values.update(front=cabinet.space_front(space), depth=cabinet.space_drawer_slide(space))
        elif part.group == "front":     # November 2026: a drawer of the block has its own depth too
            values["depth"] = cabinet.block_drawer_slide(role)
        side = next((p for p in cabinet.parts() if p.role == role.removesuffix("_face") + "_side_l"), None)
        if side is not None:            # November 2026: the height of its box (the walls)
            values["box"] = round(side.size[2], 1)
    if part is not None and FRONT_ROLE.fullmatch(role) and cabinet.handle_type in ("bar", "knob"):
        kind, spacing, centre, _ = face_handle(cabinet, part)
        align, _, end = handle_place(cabinet, role)
        rule = face_handle_rule(part.size[2], align, end)
        values.update(handle=kind, handle_offset=round(centre - rule, 1) if kind != "none" else 0,
                      handle_align=align, handle_end=end)
        if kind == "bar":
            values["handle_spacing"] = int(spacing)
    if part is not None:
        values["ops"] = cabinet.overrides_by_role().get(role, {}).get("ops", "")
        values["shape"] = cabinet.overrides_by_role().get(role, {}).get("shape", "")     # November 2026
    return values

HANDLE_ALIGN_ORDER = ("top", "centre", "bottom", "auto")


# ------------------------------------------------------------------------------------------------ editor
def adjustable(cabinet: Cabinet, role: str, elevation: float = 0.0) -> list[Adjustable]:
    """What one part (or door) offers, with its current and rule values and the state of its exceptions."""
    kind = part_kind(cabinet, role)
    if kind is None:
        return []
    current, rule = _values(cabinet, role, elevation), _values(_without_own(cabinet, role), role, elevation)
    states = {(s.override.role, s.override.key): s for s in exception_states(cabinet, elevation)}
    own = cabinet.overrides_by_role().get(role, {})
    keys = override_keys(role)
    leaf = cabinet.leaf(role)
    items: list[Adjustable] = []

    def offer(key: str, label: str, kind_: str, **extra: Any) -> None:
        state = states.get((role, key)) or (states.get((role, "rows")) if key == "height" else None)
        items.append(Adjustable(key, label, kind_, current=current.get(key), rule=rule.get(key),
                                changed=key in own or (key == "height" and "rows" in own),
                                state=state.state if state else APPLIED, reason=state.reason if state else "",
                                **extra))

    if kind == "shelf" and cabinet.corner_type != "l_shape":
        offer("deleted", tr("Leave this shelf out"), "flag")
        offer("support", tr("Shelf support"), "choice",
              choices=tuple((value, shelf_support_name(value)) for value in SHELF_SUPPORT_CHOICES))
        offer("height", tr("Height of the underside"), "length", unit="mm", **_height_range(cabinet, role))
        offer("inset", tr("In from the front"), "length", unit="mm", minimum=0.0, step=1.0,
              maximum=_inset_maximum(cabinet, role),
              note=tr("How far the shelf's front edge stands back from the front of the cabinet; ▲ / ▼ move it 5 mm. "
                      "Its pins move back with it."))
    if kind == "board" and PARTITION_ROLE.fullmatch(role):
        depth = cabinet.depth if cabinet.back_type == "none" else cabinet.interior_depth
        offer("inset", tr("In from the front of the sides"), "length", unit="mm", minimum=0.0, step=1.0,
              maximum=_inside(0, depth - MIN_INSET_DEPTH)["maximum"],
              note=tr("How far the partition stands back from the front edges of the sides; ▲ / ▼ move it 5 mm. Not "
                      "for a partition carrying hinges or drawer runners."))
        offer("shelves", tr("Align the shelves"), "flag",
              note=tr("The shelves on both sides of this partition stand back as far as it does."))
    if kind == "door" and cabinet.corner_type != "l_shape" and not leaf.track:
        if not leaf.niche:
            offer("deleted", tr("Leave this door out (open bay)"), "flag")
        if cabinet.corner_type != "blind":
            offer("hinge_side", tr("Opening side"), "choice", choices=tuple(
                (side, hinge_side_text(side)) for side in _hinge_sides(cabinet, leaf)),
                note=tr("Hinges at the top or the bottom (a flap) only where a fixed board runs along that edge: the "
                        "top, the bottom, a middle panel or a fixed shelf."))
        if leaf.span or leaf.space:
            offer("fit", tr("Door fit"), "choice", choices=tuple((value, door_fit_text(value)) for value in DOOR_FITS),
                  note=tr("Over the carcass edges, or inside the opening (a shelf or partition it closes over must "
                          "stand back by the door's thickness). The hinge follows: straight arm, half crank over a "
                          "shared board, inset crank inside."))
        if not leaf.bifold:
            from mobilya.domain.suppliers import shipped
            offer("hinge_angle", tr("Hinge opening"), "choice", choices=tuple(
                (value, f"{value}°") for value in HINGE_ANGLES),
                note=tr("This door's hinge; 165° for a corner or a door that must open wide."))
            systems = [("generic", tr("Freeniture standard (no maker)"))] + [
                (system.key, system.title) for system in sorted(shipped("hinge").values(), key=lambda s: s.title)]
            offer("hinge_system", tr("Hinge of this door"), "choice", choices=tuple(systems),
                  note=tr("A maker's hinge line from the hardware library; its cup, boring distance and plate holes "
                          "are drilled for this door. The cabinet's hinge is chosen in step 7 of the form."))
            from mobilya.domain.drilling import max_hinges
            most = max_hinges(_hinge_length(leaf))
            offer("hinges", tr("Number of hinges"), "int", minimum=2, maximum=most, step=1,
                  note=tr("By the door height or a production rule; a number given here wins over both. A door "
                          "{length} mm along its hinges takes at most {most}.",
                          length=f"{_hinge_length(leaf):g}", most=most))
        offer("style", tr("Door style"), "choice", choices=tuple(
            (style, {"slab": tr("Flat (slab)"), "framed": tr("Framed (shaker)"),
                     "glass": tr("Glass door (framed, with a glass pane)")}[style]) for style in PART_DOOR_STYLES))
        if leaf.framed:
            offer("frame", tr("Stile and rail width (profile)"), "length", unit="mm", step=5.0,
                  minimum=_frame_minimum(cabinet), maximum=_frame_maximum(leaf),
                  note=tr("The width of this door's stiles and rails; the centre panel or glass takes the rest. At "
                          "least {low} mm on the hinge side (the hinge cup stays clear of the panel groove); at most "
                          "{high} mm, so that a {panel} mm centre panel is left (the door's narrow side − {panel} mm, "
                          "halved).", low=f"{_frame_minimum(cabinet):g}", high=f"{_frame_maximum(leaf):g}",
                          panel=f"{MIN_FRAME_PANEL:g}"))
            offer("joint", tr("Frame joint"), "choice",
                  choices=tuple((value, frame_joint_text(value)) for value in FRAME_JOINTS),
                  note=tr("Butt: the rails between the full-height stiles, on two dowels at each end. Mitred: all four "
                          "full length, cut at 45° in the corners and glued."))
    elif kind == "door" and leaf.track:             # a sliding door: its style only (the track sets the rest)
        offer("style", tr("Door style"), "choice", choices=tuple(
            (style, {"slab": tr("Flat (slab)"), "framed": tr("Framed (shaker)"),
                     "glass": tr("Glass door (framed, with a glass pane)")}[style]) for style in PART_DOOR_STYLES))
    if "handle" in keys and cabinet.handle_type in ("bar", "knob") and (kind == "front" or (
            kind == "door" and (cabinet.corner_type != "l_shape" or leaf.bifold))):
        choices = [("knob", tr("Knob")), ("none", tr("no handle"))]
        if cabinet.handle_spacing or own.get("handle_spacing"):
            choices.insert(0, ("bar", tr("Bar handle")))
        offer("handle", tr("Handle"), "choice", choices=tuple(choices))
        flap = leaf is not None and leaf.flap
        if not flap:
            offer("handle_align", tr("Align the handle"), "choice",
                  choices=tuple((value, handle_position_text(value) if value != "auto" else tr("By the rule"))
                                for value in HANDLE_ALIGN_ORDER),
                  note=tr("At the top, in the centre or at the bottom of this front; by the rule a base door's handle "
                          "is at the top, a wall door's at the bottom and a tall door's 1 m from the floor. Its own "
                          "up/down move goes back to 0."))
            offer("handle_offset", tr("Handle position (+ up, − down)"), "length", unit="mm", step=1.0,
                  **_offset_range(cabinet, role, elevation))
        if current.get("handle") == "bar":
            offer("handle_spacing", tr("Hole spacing (bar length)"), "length", unit="mm", step=32.0,
                  **_handle_range(cabinet, role, elevation, "spacing", current["handle_spacing"], 64, 1216, 32),
                  note=tr("The distance between the two screw holes, a multiple of 32 mm; the bar is "
                          "{overhang} mm longer at each end. ▲ / ▼: one handle size (32 mm) longer or shorter.",
                          overhang=f"{BAR_OVERHANG:g}"))
        if leaf is not None:
            width = leaf.size[2] if flap else leaf.size[0]
            offer("handle_edge", tr("From the opening edge") if not flap else tr("From the free edge"), "length",
                  unit="mm", step=1.0, **_handle_range(cabinet, role, elevation, "edge", current["handle_edge"], 10,
                                                       math.floor(width / 2), 1),
                  note=tr("How far the handle's holes stand in from the edge the door opens at (by the rule "
                          "{edge} mm).", edge=f"{HANDLE_EDGE:g}"))
        if not flap:
            height = leaf.size[2] if leaf is not None else _part(cabinet, role).size[2]
            offer("handle_end", tr("From the top or bottom edge"), "length", unit="mm", step=1.0,
                  **_handle_range(cabinet, role, elevation, "end", current["handle_end"], 10, math.floor(height / 2), 1),
                  note=tr("At the top or the bottom of its front (also where the rule puts it), the nearest hole "
                          "stays this far from that edge (by the rule {end} mm).", end=f"{HANDLE_END:g}"))
    if "front" in current and _drawer_open(cabinet, role):
        offer("front", tr("Drawer front"), "choice", choices=tuple((value, gap_front_text(value))
                                                                    for value in GAP_DRAWER_FRONTS),
              note=tr("Over the carcass edges: the front covers the sides (as wide as the cabinet or its bay) and half "
                      "of a shelf or partition it shares, like the other overlay fronts."))
    if "depth" in current:
        space = cabinet.space_of(role)
        depths = cabinet.gap_drawer_depths(*cabinet.gap_of(role)) if cabinet.gap_of(role) else \
            cabinet.space_drawer_depths(space) if space else cabinet.drawer_depths()
        offer("depth", tr("Drawer depth (slide length)"), "choice", unit="mm",
              choices=tuple((value, f"{value:g} mm") for value in depths),
              note=tr("This drawer only: its box and slides; the other drawers keep theirs."))
    if "box" in current:
        highest = cabinet.drawer_box_rule(role)
        lowest = _lowest_box(cabinet, role, max(40.0, 60.0 - cabinet.back_thickness), highest, elevation)
        offer("box", tr("Drawer inside height"), "length", unit="mm", minimum=lowest,
              maximum=highest or None, step=10.0,
              note=tr("The height of the drawer box's walls (inside the box, above its bottom): lower for a shallow "
                      "drawer; at most {height} mm here, as high as its front allows.", height=f"{highest:g}"))
    if "bottom" in current:
        offer("bottom", tr("Drawer bottom"), "choice", choices=tuple((value, drawer_bottom_text(value))
                                                                      for value in DRAWER_BOTTOMS))
    if "mount" in current:
        offer("mount", tr("Place of the top"), "choice", choices=tuple((value, top_mount_text(value)) for value in TOP_MOUNTS),
              note=tr("Over the sides: the top covers their top edges and its ends show (edge banded); the sides are "
                      "shorter by its thickness and are jointed to its underside."))
    if "connector" in current:
        offer("connector", tr("Joints of this board"), "choice",
              choices=tuple((value, connector_name(value, cabinet))
                            for value in (*CONNECTORS, *(("own",) if cabinet.own is not None else ()),
                                          NO_CONNECTOR)),
              note=tr("The connector of this board's joints with the boards it meets; the other boards keep the "
                      "cabinet's (the form's Joints and holes step)."))
    if role in faced_roles(cabinet) or "flip_holes" in own:
        offer("flip_holes", tr("Drill the holes on the other face"), "flag",
              note=tr("The cam lock housings (minifix) or pocket holes of this board go into its other large face, "
                      "e.g. where the board is seen from below or the machine drills from that side. The bolts and "
                      "screws in the other board stay where they are."))
    if "ops" in current:
        offer("ops", tr("Grooves, rabbets and holes"), "operations", choices=operation_names(cabinet, role),
              note=tr("Faces A and B are the two large faces; L1 and L2 the long edges, S1 and S2 the short ones. An "
                      "operation that meets a connector hole is refused."))
    if "shape" in current:
        from mobilya.domain.operations import board_axes
        board = next((p for p in cabinet.parts() if p.role == role), None)
        upright = board is not None and board_axes(board.size, board.thickness_axis)[1] == 2
        offer("shape", tr("Shape of the board"), "shape", choices=operation_names(cabinet, role),
              extra={"upright": upright},
              note=tr("The board is cut from its rectangle (the cut list and the saw keep it); the router follows its "
                      "outline. S1 and S2 are the short edges, L1 and L2 the long ones. A shape that would cut away a "
                      "hole is refused."))
    if "name" in current:
        offer("name", tr("Part name"), "text",
              note=tr("The cut list, the labels, the drawings and the model tree show this name."))
    span = thickness_range(cabinet, role, elevation) if "thickness" in current else None
    if span is not None:                        # not where it cannot change at all (drawer runners on it)
        low, high = span
        offer("thickness", tr("Board thickness"), "length", unit="mm", minimum=low, maximum=high, step=0.5,
              note=tr("This board only. It keeps its outer face (a side its outside, the top its top, the bottom and a "
                      "shelf their underside, a partition its centre); the boards that meet it get shorter or longer, "
                      "so the cabinet's outer size stays. Not for a side that carries drawer runners."))
    if "material" in current:
        offer("material", tr("Material"), "text",
              note=tr("The board thickness stays; the cut list, cost and labels take the new material."))
    if kind != "door" or (leaf is not None and not leaf.framed):
        offer("band_long", tr("Edge bands on the long edges"), "int", minimum=0, maximum=2, step=1)
        offer("band_short", tr("Edge bands on the short edges"), "int", minimum=0, maximum=2, step=1)
        offer("grain", tr("Grain"), "choice", choices=(("length", tr("grain along the length")),
                                                       ("width", tr("grain along the width")),
                                                       ("none", tr("no grain direction"))))
    return items


def thickness_range(cabinet: Cabinet, role: str, elevation: float = 0.0) -> tuple[float, float] | None:
    """November 2026: the thicknesses a board can take, each end the last one ``set_value`` accepts (in half
    millimetres: the joints' least board, another part in the way, a board that follows getting too short); None where
    it cannot change at all (a side carrying drawer runners, an L-shaped corner, bent edges, an appliance unit).
    November 2026: once per cabinet, part, elevation and language (the page asks again on every click)."""
    return _cached_thickness_range(cabinet, role, float(elevation), language())


@lru_cache(maxsize=256)
def _cached_thickness_range(cabinet: Cabinet, role: str, elevation: float, _language: str
                            ) -> tuple[float, float] | None:
    from mobilya.domain.cabinet import THICKNESS_KEYS
    if not THICK_ROLE.fullmatch(role) or cabinet.corner_type == "l_shape" or cabinet.bends or             cabinet.unit_type != "cabinet":
        return None
    part = _part(cabinet, role)
    if part is None:
        return None
    spec = THICKNESS_KEYS["thickness"]
    now = round(part.size["XYZ".index(part.thickness_axis)] * 2) / 2

    def board_fits(value: float) -> bool:
        """The board itself takes the thickness (``Cabinet._thicker``: no drawer running on it, no part in the way,
        no board that follows getting too short): what ``set_value`` refuses first, at a fraction of its cost."""
        try:
            overrides = _stored(cabinet, tuple(cabinet.overrides), role, "thickness", value, elevation)
            return overrides == cabinet.overrides or \
                (role, "thickness") not in _with_overrides(cabinet, overrides).blocked_exceptions()
        except ValueError:
            return False

    def fits(value: float) -> bool:
        # November 2026: a thickness the board itself refuses is refused by ``set_value`` too (its exception is
        # blocked): only the others are checked in full (exception states, drilling, collisions).
        if not board_fits(value):
            return False
        try:
            set_value(cabinet, role, "thickness", value, elevation)
            return True
        except ValueError:
            return False

    def search(test, good: int, bad: int) -> int:
        """In half millimetres: the last value from ``good`` (taken) towards ``bad`` (refused) that ``test`` takes."""
        while abs(bad - good) > 1:
            middle = (good + bad) // 2
            good, bad = (middle, bad) if test(middle / 2) else (good, middle)
        return good

    def last(end: float) -> float:
        """The thickness nearest ``end`` (from ``now`` on) that fits. November 2026: the board's own limit is found
        first (cheap), then the full check runs at that limit and, only when it refuses, searches below it: the same
        answer with a few full checks instead of a dozen (every value the full check takes, the board takes)."""
        if fits(end):
            return end
        good, bad = round(now * 2), round(end * 2)
        if not board_fits(end):
            limit = search(board_fits, good, bad)
            if limit == good or fits(limit / 2):
                return limit / 2
            bad = limit
        return search(fits, good, bad) / 2
    thinner = now > spec.low and fits(max(spec.low, now - 0.5))
    thicker = now < spec.high and fits(min(spec.high, now + 0.5))
    if not thinner and not thicker:
        return None
    return (last(float(spec.low)) if thinner else now), (last(float(spec.high)) if thicker else now)


def _hinge_length(leaf: Any) -> float:
    """How long a door is along its hinge edge: its height, a flap's width."""
    return round(float(leaf.size[0] if leaf.hinge_side in ("top", "bottom") else leaf.size[2]), 1)


def _hinge_sides(cabinet: Cabinet, leaf: Any) -> list[str]:
    """The edges a door can be hinged on: its sides, and its top or bottom where a fixed board runs along it; a leaf of
    a pair only on its outer edge (they meet in the middle)."""
    if getattr(leaf, "pair", 0):
        return ["left"] if leaf.pair == 1 else ["right"]
    sides = ["left", "right"]
    for side in ("top", "bottom"):
        if leaf.hinge_side == side or cabinet.hinge_board(replace(leaf, hinge_side=side), side):
            sides.append(side)
    return sides


def _frame_minimum(cabinet: Cabinet) -> float:
    """The narrowest stile that holds the Ø35 hinge cup clear of the panel groove."""
    from mobilya.domain.drilling import framed_cup_minimum
    return max(MIN_FRAME_WIDTH, math.ceil(framed_cup_minimum(cabinet.hinge_angle, cabinet)))


def _frame_maximum(leaf: Any) -> float:
    """The widest frame that leaves the smallest centre panel (MIN_FRAME_PANEL) in the door."""
    from mobilya.domain.cabinet import MIN_FRAME_PANEL
    return max(MIN_FRAME_WIDTH, math.floor((min(leaf.size[0], leaf.size[2]) - MIN_FRAME_PANEL) / 2))


def _drawer_open(cabinet: Cabinet, role: str) -> bool:
    """A drawer between the shelves or in a space that no door closes: its front may lie over the carcass edges."""
    found = cabinet.gap_of(role)
    if found is not None:
        return found[0] not in cabinet.door_bays()
    space = cabinet.space_of(role)
    return space is not None and not cabinet.space_door_over(space)


def _near_split(cabinet: Cabinet, role: str) -> bool:
    """November 2026: the shelf is in a bay with a split gap or a gap with a drawer: moving it can make what is inside
    too small, so its range is tried out (``_tried``)."""
    if not (cabinet.splits or cabinet.gap_drawers):
        return False
    from mobilya.domain import interior_tree
    part = _part(cabinet, role)
    bays = {interior_tree.space_parts(line.split()[0])[0] for line in cabinet.splits}
    bays |= {bay for bay, _ in cabinet.gap_drawer_slots()}
    return part is not None and max(part.bay, 0) in bays       # a shelf on pins may pass the others


def _accepts(cabinet: Cabinet, role: str, key: str, value: float) -> bool:
    try:
        set_value(cabinet, role, key, value)
    except ValueError:
        return False
    return True


def _tried(cabinet: Cabinet, role: str, key: str, start: float, end: float, step: float) -> float:
    """The value nearest ``end`` (going from ``start``, which is accepted, in ``step``s) the cabinet accepts; November
    2026: once per cabinet and question (the page asks again on every click)."""
    return _cached_tried(cabinet, role, key, start, end, step, language())


@lru_cache(maxsize=256)
def _cached_tried(cabinet: Cabinet, role: str, key: str, start: float, end: float, step: float, _language: str
                  ) -> float:
    if _accepts(cabinet, role, key, end):
        return end
    count = int(round(abs(end - start) / step))
    sign = 1 if end > start else -1
    good, bad = 0, count            # start + good·step is accepted, start + bad·step is not
    while bad - good > 1:
        middle = (good + bad) // 2
        if _accepts(cabinet, role, key, start + sign * middle * step):
            good = middle
        else:
            bad = middle
    return round(start + sign * good * step, 1)


def _inset_maximum(cabinet: Cabinet, role: str) -> float:
    highest = _inside(0, cabinet.interior_depth - cabinet.front_recess - SHELF_BACK_PLAY - MIN_INSET_DEPTH)["maximum"]
    if _near_split(cabinet, role) and highest:
        return _tried(cabinet, role, "inset", 0.0, highest, 1.0)
    return highest


def _height_range(cabinet: Cabinet, role: str) -> dict[str, Any]:
    found = _shelf_height_range(cabinet, role)
    if found and _near_split(cabinet, role):
        anchor = _part(_without_own(cabinet, role), role).position[2]
        step = found["step"]
        found = {**found, "minimum": _tried(cabinet, role, "height", anchor, found["minimum"], step),
                 "maximum": _tried(cabinet, role, "height", anchor, found["maximum"], step)}
    return found


def _shelf_height_range(cabinet: Cabinet, role: str) -> dict[str, Any]:
    """Range of a shelf's underside in its bay; on pins it moves along the 32 mm pin row through the rule height."""
    from mobilya.domain.expressions import evaluate
    rule_spec = _without_own(cabinet, role)
    part = _part(rule_spec, role)
    if part is None:
        return {}
    low, high = (evaluate(e, rule_spec.expression_values()) for e in rule_spec._shelf_bounds(max(part.bay, 0)))
    minimum, maximum = low + SHELF_CLEARANCE, high - SHELF_CLEARANCE - part.size[2]
    if cabinet.shelf_fixed(role):
        return {**_inside(minimum, maximum), "step": 1.0,
                "note": tr("A fixed shelf can stand at any height; its joints are drilled where it is.")}
    anchor = part.position[2]
    first = anchor - math.floor((anchor - minimum) / SHELF_STEP + 1e-9) * SHELF_STEP
    last = anchor + math.floor((maximum - anchor) / SHELF_STEP + 1e-9) * SHELF_STEP
    return {"minimum": round(first, 1), "maximum": round(last, 1), "step": SHELF_STEP, "anchor": round(anchor, 1),
            "note": tr("On pins the shelf moves along its 32 mm pin row (one hole = 32 mm).")}


def _handle_range(cabinet: Cabinet, role: str, elevation: float, key: str, current: float, low: float, high: float,
                  step: float) -> dict[str, float]:
    """The values of one handle setting (spacing, edge, end) round the current one that the handle takes cleanly (on
    the front, its holes in the stile, no screw head against a board behind it, clear of the drawer box): walked
    outward from the current value one step at a time."""
    def fits(value: float) -> bool:
        return not handle_issue(cabinet, role, elevation, **{key: float(value)})

    if not fits(current):
        return {"minimum": float(current), "maximum": float(current)}
    lowest = highest = float(current)
    while lowest - step >= low - 1e-9 and fits(lowest - step):
        lowest -= step
    while highest + step <= high + 1e-9 and fits(highest + step):
        highest += step
    return {"minimum": lowest, "maximum": highest}


def _inside(low: float, high: float) -> dict[str, float]:
    """A range in tenths of a mm that never reaches past the true limits."""
    return {"minimum": math.ceil(low * 10 - 1e-6) / 10, "maximum": math.floor(high * 10 + 1e-6) / 10}


def _offset_range(cabinet: Cabinet, role: str, elevation: float) -> dict[str, Any]:
    leaf = cabinet.leaf(role)
    align, _, end = handle_place(cabinet, role)
    if leaf is not None:
        _, spacing, _ = cabinet.handle_choice(role)
        half = spacing / 2
        rule = door_handle_rule(cabinet, leaf, elevation, half)
        return _inside(end + half - rule, leaf.size[2] - end - half - rule)
    part = _part(cabinet, role)
    if part is None:
        return {}
    height = part.size[2]
    rule = face_handle_rule(height, align, end)
    low = FACE_HANDLE_EDGE
    box = _part(cabinet, role.removesuffix("_face") + "_front") if role.endswith("_face") else None
    if box is not None:                 # the handle screws go through the drawer box front (or above it)
        low = max(low, box.position[2] + HANDLE_CLEARANCE / 2 - part.position[2])
        return {**_inside(low - rule, height - FACE_HANDLE_EDGE - rule),
                "note": tr("The handle screws go through the drawer box front or above it, never into its edge.")}
    return _inside(low - rule, height - FACE_HANDLE_EDGE - rule)


# ------------------------------------------------------------------------------------------------ changes
def _stored(cabinet: Cabinet, overrides: tuple, role: str, key: str, value: Any, elevation: float) -> tuple:
    """The exceptions with one setting changed; a value equal to the rule takes the exception out."""
    if key == "height":                     # one setting, stored as pin rows (pins) or as a height (fixed)
        overrides = replaced(replaced(overrides, role, "rows"), role, "height")
        if value is None:
            return overrides
        spec = cabinet if overrides == cabinet.overrides else replace(cabinet, overrides=overrides)
        rule_part = _part(_without_own(spec, role), role)
        if rule_part is None:
            raise ValueError(tr("{part} is not in the cabinet now.", part=part_title(cabinet, role)))
        rule_z = rule_part.position[2]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError(tr("{role}: {value} is not a valid value for {key}.", role=role, key=key, value=value))
        if abs(value - rule_z) < 0.05:
            return overrides
        if not spec.shelf_fixed(role):
            steps = (value - rule_z) / SHELF_STEP
            if abs(steps - round(steps)) * SHELF_STEP > 0.1:      # heights are shown in tenths of a mm
                below = rule_z + math.floor(steps) * SHELF_STEP
                raise ValueError(tr("A shelf on pins moves along its 32 mm pin row: choose {low} or {high} mm, or fix "
                                    "the shelf (jointed) to put it anywhere.", low=f"{round(below, 1):g}",
                                    high=f"{round(below + SHELF_STEP, 1):g}"))
            return replaced(overrides, role, "rows", int(round(steps)))
        return replaced(overrides, role, "height", round(float(value), 1))
    if value is None:
        return replaced(overrides, role, key)
    spec = cabinet if overrides == cabinet.overrides else replace(cabinet, overrides=overrides)
    rule = _values(_without_own(spec, role), role, elevation).get(key)
    if key in ("deleted", "shelves") and value is False:
        return replaced(overrides, role, key)
    if rule is not None and value == rule:
        return replaced(overrides, role, key)
    return replaced(overrides, role, key, value)


def _overlaps(cabinet: Cabinet) -> frozenset[tuple[str, str]]:
    """Pairs of parts whose boxes overlap (a framed door's panel in its grooves overlaps by design). November 2026:
    once per cabinet and language (every change compares the cabinet before it with the one after)."""
    return _cached_overlaps(cabinet, language())


@lru_cache(maxsize=256)
def _cached_overlaps(cabinet: Cabinet, _language: str) -> frozenset[tuple[str, str]]:
    boxes = [(p.role, p.position, tuple(p.position[i] + p.size[i] for i in range(3))) for p in cabinet.parts()]
    found = set()
    for index, (a, low_a, high_a) in enumerate(boxes):
        for b, low_b, high_b in boxes[index + 1:]:
            if all(min(high_a[i], high_b[i]) - max(low_a[i], low_b[i]) > 1e-6 for i in range(3)):
                found.add((a, b))
    return frozenset(found)


def _check_hinges(cabinet: Cabinet, role: str, count: int) -> None:
    """Refuse more hinges than the door's length along its hinge edge takes (``drilling.max_hinges``)."""
    from mobilya.domain.drilling import max_hinges
    leaf = cabinet.leaf(role)
    if leaf is None:
        return
    length = _hinge_length(leaf)
    if count > max_hinges(length):
        raise ValueError(tr("{part} is {length} mm along its hinges: it takes at most {most} hinges.",
                            part=part_title(cabinet, role), length=f"{length:g}", most=max_hinges(length)))


def change(cabinet: Cabinet, changes: Iterable[tuple[str, str, Any]], elevation: float = 0.0) -> Cabinet:
    """The cabinet with these exceptions set (value) or reset (None), checked together.

    Refused with a translated reason when a part is not there, a key does not fit it, an exception cannot be applied
    (collision, pin row, hinge side, frame, handle off its front), another exception would stop applying, or the
    drilling plan gets a new problem (holes meeting, a hinge on a board, a handle meeting the drawer box)."""
    changes = list(changes)
    overrides = tuple(cabinet.overrides)
    for role, key, value in changes:
        if value is not None:
            if part_kind(cabinet, role) is None and not _restoring(cabinet, role, key):
                raise ValueError(tr("{part} is not in the cabinet now.", part=part_title(cabinet, role)))
            if key not in override_keys(role):
                raise ValueError(tr("{role}: {key} cannot be changed for this part.", role=part_title(cabinet, role),
                                    key=key_text(key)))
        if key == "hinges" and value is not None:
            _check_hinges(cabinet, role, int(value))
        overrides = _stored(cabinet, overrides, role, key, value, elevation)
    for role in {role for role, key, _ in changes if key == "style"}:
        leaf = replace(cabinet, overrides=overrides).leaf(role)
        if leaf is not None and not leaf.framed:    # a flat door again: its frame's own settings go with the frame
            overrides = replaced(replaced(overrides, role, "frame"), role, "joint")
    # A handle aligned anew starts from its new place: its own up/down move goes (unless it is set with it).
    moved = {role for role, key, _ in changes if key == "handle_offset"}
    for role in {role for role, key, _ in changes if key == "handle_align"} - moved:
        overrides = replaced(overrides, role, "handle_offset")
    if overrides == cabinet.overrides:
        return cabinet
    candidate = _with_overrides(cabinet, overrides)           # the cabinet's own checks (values, keys)
    before = {(s.override.role, s.override.key): s for s in exception_states(cabinet, elevation)}
    touched = {(role, "rows" if key == "height" else key) for role, key, _ in changes} | \
        {(role, "height") for role, key, _ in changes if key == "height"}
    states = exception_states(candidate, elevation)
    left_out = {s.override.role for s in states if s.override.key == "deleted" and s.state == APPLIED}
    for state in states:
        slot = (state.override.role, state.override.key)
        if state.state == APPLIED or (state.state == ORPHAN and state.override.role in left_out):
            continue                    # the settings of a part left out wait for it (kept, listed)
        if slot in touched:
            raise ValueError(state.reason)
        if before.get(slot) is not None and before[slot].state == APPLIED:
            raise ValueError(tr("This would stop another exception: {item} — {reason}",
                                item=describe(candidate, state.override), reason=state.reason))
    known = {(i.code, i.message) for i in drilling_plan(cabinet, elevation).issues}
    # November 2026: the plan's issues start with those of its holes before the collision checks: a new one there
    # refuses the change (the first new issue either way) without the checks.
    for issue in raw_issues(candidate, elevation):
        if issue.code not in INFORMATIONAL and (issue.code, issue.message) not in known:
            raise ValueError(issue.message)
    new_plan = drilling_plan(candidate, elevation)
    for issue in new_plan.issues:
        if issue.code not in INFORMATIONAL and (issue.code, issue.message) not in known:
            raise ValueError(issue.message)
    names = {p.role: p.display_name for p in candidate.parts()}
    for a, b in sorted(_overlaps(candidate) - _overlaps(cabinet)):
        if not _same_door(a, b):
            raise ValueError(tr("{part} would run into {other}.", part=names[a], other=names[b]))
    return candidate


def _with_overrides(cabinet: Cabinet, overrides: tuple) -> Cabinet:
    """The cabinet with these exceptions (its own checks raise ``ValueError``); November 2026: made once when a range
    tries a value first and then checks it in full."""
    try:
        return _cached_with_overrides(cabinet, overrides)
    except TypeError:                   # a value that cannot be a key: made each time
        return replace(cabinet, overrides=overrides)


@lru_cache(maxsize=64)
def _cached_with_overrides(cabinet: Cabinet, overrides: tuple) -> Cabinet:
    return replace(cabinet, overrides=overrides)


def _same_door(a: str, b: str) -> bool:
    """The rails' tongues and the centre panel of a framed door lie in the grooves of its own stiles and rails; a
    drawer bottom in a groove or a rabbet lies in its own box walls."""
    first, second = FRAME_ROLE.fullmatch(a), FRAME_ROLE.fullmatch(b)
    if first and second and first.group(1) == second.group(1):
        return True
    bottom, wall = (a, b) if a.endswith("_bottom") else (b, a)
    box = bottom.removesuffix("_bottom")
    return bottom.startswith("drawer_") and wall.removeprefix(box + "_") in ("side_l", "side_r", "front", "back") \
        and wall.startswith(box + "_")


def _restoring(cabinet: Cabinet, role: str, key: str) -> bool:
    """A left-out part can still take exceptions (it is there by the rule)."""
    rule = rule_cabinet(cabinet)
    return any(p.role == role for p in rule.parts()) or any(leaf.role == role for leaf in rule.rule_leaves())


def _lowest_box(cabinet: Cabinet, role: str, lowest: float, highest: float | None, elevation: float) -> float:
    """November 2026: the lowest drawer box the editor offers: above the first height its handle screws let through
    (a box whose top edge meets a screw is refused: the screw would cut the box's edge)."""
    top = highest if highest else lowest + 200.0
    value = lowest
    while value < top:
        try:
            set_value(cabinet, role, "box", value, elevation)
            return value
        except ValueError as exc:
            if "handle" not in str(exc).casefold() and "kulp" not in str(exc).casefold():
                return lowest                       # another reason: the range stays as it was
        value += 1.0
    return lowest


def set_value(cabinet: Cabinet, role: str, key: str, value: Any, elevation: float = 0.0) -> Cabinet:
    """One exception: e.g. ``set_value(cabinet, "shelf_02", "height", 512)`` (on the pin row) or ``"door_2",
    "hinge_side", "right"``; a value equal to the rule resets it."""
    return change(cabinet, [(role, key, value)], elevation)


def reset(cabinet: Cabinet, role: str, key: str | None = None, elevation: float = 0.0) -> Cabinet:
    """Back to the rule: one setting of a part, or (key None) every exception of the part. Also removes orphans."""
    keys = [key] if key is not None else sorted({o.key for o in cabinet.overrides if o.role == role})
    if key == "height":
        keys = ["height"]
    overrides = tuple(cabinet.overrides)
    for name in keys:
        overrides = replaced(overrides, role, name)
        if name in ("height", "rows"):
            overrides = replaced(replaced(overrides, role, "height"), role, "rows")
    return replace(cabinet, overrides=overrides) if overrides != cabinet.overrides else cabinet


# ------------------------------------------------------------------------------------------------ the list
def exceptions(cabinet: Cabinet, elevation: float = 0.0) -> list[ExceptionRow]:
    """Every exception of the cabinet with its state, the part's name and what it does, in words."""
    rows = []
    for state in exception_states(cabinet, elevation):
        override = state.override
        rows.append(ExceptionRow(override.role, override.key, override.value, state.state,
                                 part_title(cabinet, override.role), setting_text(cabinet, override),
                                 describe(cabinet, override), state.reason))
    return rows


def orphans(cabinet: Cabinet, elevation: float = 0.0) -> list[ExceptionRow]:
    """The exceptions whose part the rules have taken away (kept until the user removes them)."""
    return [row for row in exceptions(cabinet, elevation) if row.state == ORPHAN]


def key_text(key: str) -> str:
    """Quality round (P3): "Height of the underside (height)": a setting named in a refusal the way the panel names
    it, with the API key in brackets."""
    labels = {"deleted": tr("Leave this part out"), "support": tr("Shelf support"),
              "height": tr("Height of the underside"), "rows": tr("Height of the underside"),
              "hinge_side": tr("Opening side"), "style": tr("Door style"), "handle": tr("Handle"),
              "handle_offset": tr("Handle position (+ up, − down)"), "material": tr("Material"),
              "handle_align": tr("Align the handle"), "handle_spacing": tr("Hole spacing (bar length)"),
              "handle_edge": tr("From the opening edge"), "handle_end": tr("From the top or bottom edge"),
              "band_long": tr("Edge bands on the long edges"), "band_short": tr("Edge bands on the short edges"),
              "band": tr("Edge band"), "band_x_end": tr("Single edge band: left or right end"),
              "band_z_end": tr("Single edge band: bottom or top edge"), "name": tr("Part name"), "band_thickness": tr("Edge band thickness"), "grain": tr("Grain"), "mount": tr("Place of the top"), "hinges": tr("Number of hinges"),
              "inset": tr("In from the front"), "shelves": tr("Align the shelves"), "front": tr("Drawer front"),
              "depth": tr("Drawer depth (slide length)"), "bottom": tr("Drawer bottom"),
              "frame": tr("Stile and rail width (profile)"), "joint": tr("Frame joint"),
              "ops": tr("Grooves, rabbets and holes"), "fit": tr("Door fit"),
              "flip_holes": tr("Drill the holes on the other face"), "connector": tr("Joints of this board"),
              "hinge_angle": tr("Hinge opening"), "hinge_system": tr("Hinge of this door"),
              "design": tr("Formniture design"), "shape": tr("Shape of the board")}
    return f"{labels[key]} ({key})" if key in labels else str(key)


def marked_roles(cabinet: Cabinet, elevation: float = 0.0) -> set[str]:
    """Roles of the built parts made differently from the rule (an applied exception), for the marks in 3D, the tree,
    the cut list and the drawings (stage O2): a door's exception marks all its parts; a part left out has none."""
    if not cabinet.overrides:
        return set()
    present = {p.role for p in cabinet.parts()}
    leaves = {leaf.role: leaf for leaf in cabinet.door_leaves()}
    roles: set[str] = set()
    for state in exception_states(cabinet, elevation):
        if state.state != APPLIED:
            continue
        role = state.override.role
        if role in leaves:
            roles.update(r for r in leaves[role].part_roles() if r in present)
        elif role in present:
            roles.add(role)
    return roles


def summary(cabinet: Cabinet, elevation: float = 0.0) -> str:
    """"3 exceptions (1 without a part)" for lists and banners; "" without exceptions."""
    rows = exceptions(cabinet, elevation)
    if not rows:
        return ""
    waiting = sum(1 for row in rows if row.state != APPLIED)
    if waiting:
        return tr("{count} part exceptions ({waiting} not applied)", count=len(rows), waiting=waiting)
    return tr("{count} part exceptions", count=len(rows))

