"""How the doors and drawers of a cabinet open (October 2026), for the 3D view only: a door turns about its hinge
edge, out of the front; a sliding door slides over or behind its neighbour; a drawer slides out by most of its box.
Pure geometry in the cabinet's own frame (mm, the front at y = 0, fronts in front of it); ``ui.open_close`` shows it
without changing the model, so the drawings, lists and machine files never see an open door.
"""
from dataclasses import dataclass

from mobilya.domain.cabinet import Cabinet

DOOR_ANGLE = 90.0       # degrees a door opens
DRAWER_PULL = 0.7       # a drawer comes out by this share of its box length


@dataclass(frozen=True)
class Motion:
    key: str                                # the door's role or the drawer's role prefix
    roles: frozenset[str]                   # the parts that move with it (fittings hosted on them move too)
    axis: tuple[float, float, float] = (0.0, 0.0, 1.0)
    angle: float = 0.0                      # degrees about ``axis`` through ``center`` (0: a slide)
    center: tuple[float, float, float] = (0.0, 0.0, 0.0)
    shift: tuple[float, float, float] = (0.0, 0.0, 0.0)


def motions(cabinet: Cabinet, angle: float = DOOR_ANGLE) -> list[Motion]:
    """Every door hinged on the carcass (not the second leaf of a bifold or the side door of an L corner) and every
    drawer."""
    found = []
    leaves = cabinet.door_leaves()
    for leaf in leaves:
        if leaf.track:                          # a sliding door slides over (or behind) its neighbour
            step = leaf.size[0] - cabinet.sliding_overlap_mm
            last = leaf.index == len(leaves) - 1
            way = (-1.0 if leaf.index > 0 else 1.0) if leaf.track == "front" else (1.0 if not last else -1.0)
            found.append(Motion(leaf.role, frozenset(leaf.part_roles()) | {leaf.role}, shift=(way * step, 0.0, 0.0)))
            continue
        if leaf.bifold or leaf.axis != "X":
            continue
        (x, y, z), (width, _, height) = leaf.position, leaf.size
        side = leaf.hinge_side                 # turning about the front face's edge: the door swings out in front
        if side == "left":
            axis, turn, center = (0.0, 0.0, 1.0), -angle, (x, y, z)
        elif side == "right":
            axis, turn, center = (0.0, 0.0, 1.0), angle, (x + width, y, z)
        elif side == "top":
            axis, turn, center = (1.0, 0.0, 0.0), -angle, (x, y, z + height)
        else:
            axis, turn, center = (1.0, 0.0, 0.0), angle, (x, y, z)
        found.append(Motion(leaf.role, frozenset(leaf.part_roles()) | {leaf.role}, axis, turn, center))
    parts = cabinet.parts()
    for _, prefix in cabinet.drawer_boxes():
        roles = frozenset(p.role for p in parts if p.role.startswith(prefix + "_"))
        side = next((p for p in parts if p.role == f"{prefix}_side_l"), None)
        if not roles or side is None:
            continue
        found.append(Motion(prefix, roles, shift=(0.0, -round(side.size[1] * DRAWER_PULL, 1), 0.0)))
    return found


def motion_of(found: list[Motion], role: str) -> Motion | None:
    """The door or drawer a part (or a fitting's host) belongs to."""
    return next((motion for motion in found if role in motion.roles), None)


__all__ = ["DOOR_ANGLE", "DRAWER_PULL", "Motion", "motion_of", "motions"]
