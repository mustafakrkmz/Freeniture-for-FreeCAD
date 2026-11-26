"""Handleless Gola fronts and CNC-machined front designs (October 2026): cuts the cabinet's rules make in its boards.

**Gola** (``handle_type = "gola"``): an aluminium channel profile replaces the handles. The top of every front stands
``GOLA_DROP`` lower, so a finger reaches behind it; the profile sits in notches cut into the front edges of the sides
and partitions: an L profile at the top (the top board stands back by the notch depth, the profile closes the front),
a C profile in every channel between two fronts (stacked drawers, a drawer under a door). The notch sizes are the
common ones of the profiles sold (L about 58 × 27 mm, C about 76 × 27 mm); a maker's own catalogue wins.

**CNC front designs** (``front_design``), milled into slab doors and drawer fronts, best in painted MDF:
- ``shaker``: a 4 mm deep pocket inside a 70 mm border, the frame-and-panel look on one board;
- ``grooves``: vertical decorative grooves 6 mm wide, 3 mm deep, every 100 mm across the front;
- ``finger``: a routed finger grip along the top edge on the back face (25 mm high), so the front needs no handle.

The cuts are ``operations.Cut`` boxes like a part's own operations: they are cut into the 3D model, drawn, listed and
sent to the machines the same way.
"""
from .operations import Cut

GOLA_DROP = 30.0                    # the top of a front this much lower than without the profile
GOLA_L = (58.0, 27.0)               # top L profile notch: height, depth
GOLA_C = (76.0, 27.0)               # middle C profile notch
GOLA_CLEAR = 5.0                    # a drawer box keeps this much from a profile notch
FRONT_DESIGNS = ("none", "shaker", "grooves", "finger")
SHAKER = (70.0, 4.0)                # border, depth
GROOVES = (100.0, 6.0, 3.0)         # pitch, width, depth
FINGER = (25.0, 8.0)                # grip height, board left at the front
MIN_SHAKER = 2 * SHAKER[0] + 60.0   # a front narrower or lower than this has no room for the pocket


def front_parts(cabinet, parts: dict) -> list:
    """The slab fronts: doors (not the stiles and rails of a framed door) and drawer fronts."""
    from .cabinet import DOOR_ROLE, FRONT_ROLE
    return [p for p in parts.values() if p.group == "front" and (DOOR_ROLE.fullmatch(p.role) or
                                                                  FRONT_ROLE.fullmatch(p.role))
            and p.role != "appliance_front"]


def channels(cabinet, parts: dict) -> list[tuple[str, float, float]]:
    """("L" | "C", low, high) of the Gola profile notches, cabinet z, from the bottom."""
    top = float(cabinet.height)
    found: dict[float, tuple[str, float, float]] = {}
    for part in front_parts(cabinet, parts):
        edge = round(part.position[2] + part.size[2], 1)
        if edge >= top - float(cabinet.panel_thickness) - GOLA_DROP - float(cabinet.front_gap) - 1.0:
            found[top] = ("L", top - GOLA_L[0], top)
        else:
            middle = edge + (GOLA_DROP + float(cabinet.front_gap)) / 2
            found.setdefault(round(middle, 1), ("C", middle - GOLA_C[0] / 2, middle + GOLA_C[0] / 2))
    return sorted(found.values(), key=lambda c: c[1])


def gola_cuts(cabinet, parts: dict) -> dict[str, list[Cut]]:
    """The profile notches in the front edges of the sides and partitions: milled through the board from its inner
    face (a cut-out at the edge, as the CNC makes it), the profile's own square corners hidden behind it."""
    if cabinet.handle_type != "gola":
        return {}
    result: dict[str, list[Cut]] = {}
    found = channels(cabinet, parts)
    for role in cabinet.uprights():
        part = parts.get(role)
        if part is None or part.position[1] > 1e-6:
            continue                    # a partition standing back does not reach the profile
        cuts = []
        for kind, low, high in found:
            depth = GOLA_L[1] if kind == "L" else GOLA_C[1]
            z0, z1 = max(low, part.position[2]), min(high, part.position[2] + part.size[2])
            if z1 - z0 > 1e-6:
                face = "X-" if role == "right" else "X+"
                cuts.append(Cut(face, (0.0, 0.0, round(z0 - part.position[2], 3)),
                                (part.size[0], depth, round(z1 - part.position[2], 3)), kind="gola"))
        if cuts:
            result[role] = cuts
    return result


def design_cuts(cabinet, parts: dict) -> dict[str, list[Cut]]:
    """The CNC design milled into every slab front (the front face is Y-, the back Y+)."""
    design = cabinet.front_design
    if design == "none":
        return {}
    result: dict[str, list[Cut]] = {}
    own = {role for role, values in cabinet.overrides_by_role().items() if "design" in values}
    for part in front_parts(cabinet, parts):
        if part.role in own:            # a Formniture design of its own replaces the cabinet's (November 2026)
            continue
        width, thickness, height = part.size
        if design == "shaker":
            if width < MIN_SHAKER or height < MIN_SHAKER:
                continue
            border, depth = SHAKER
            cuts = [Cut("Y-", (border, 0.0, border), (width - border, depth, height - border), kind="pocket")]
        elif design == "grooves":
            pitch, groove, depth = GROOVES
            count = int((width - groove) // pitch)
            start = (width - count * pitch) / 2
            cuts = [Cut("Y-", (round(start + k * pitch - groove / 2, 3), 0.0, 0.0),
                        (round(start + k * pitch + groove / 2, 3), depth, height), kind="groove")
                    for k in range(1, count)] if count > 1 else []
        else:
            grip, left = FINGER
            cuts = [Cut("Y+", (0.0, left, height - grip), (width, thickness, height), kind="rabbet")]
        if cuts:
            result[part.role] = cuts
    return result


def rule_cuts(cabinet) -> dict[str, list[Cut]]:
    """Every cut the rules make (Gola notches, CNC designs), by part role."""
    if cabinet.handle_type != "gola" and cabinet.front_design == "none":
        return {}
    parts = {p.role: p for p in cabinet.parts()}
    result = gola_cuts(cabinet, parts)
    for role, cuts in design_cuts(cabinet, parts).items():
        result.setdefault(role, []).extend(cuts)
    return result


def gola_box_room(cabinet, k: int, count: int, under_top: bool) -> tuple[float, float]:
    """(raise of the bottom, lowering of the top) of drawer box k of ``count`` in a Gola cabinet, from its usual
    drawer zone (10 mm clearance under it, 30 above it): its top under the notch of the profile above it (the L at the
    top of the cabinet, else a C), its bottom over the C notch below it (not the lowest drawer on the bottom board)."""
    from .cabinet import DRAWER_BOTTOM_CLEARANCE, DRAWER_TOP_CLEARANCE
    if under_top:          # its zone ends under the top board; the L notch reaches GOLA_L[0] down from the top
        over = GOLA_L[0] + GOLA_CLEAR - DRAWER_TOP_CLEARANCE - float(cabinet.panel_thickness)
    else:                  # its zone ends at the boundary: the C notch reaches half the drop and half the notch down
        over = GOLA_DROP / 2 + GOLA_C[0] / 2 + GOLA_CLEAR - DRAWER_TOP_CLEARANCE
    under = 0.0
    if k > 0 or cabinet.drawers_on_top:
        under = GOLA_C[0] / 2 - GOLA_DROP / 2 + GOLA_CLEAR - DRAWER_BOTTOM_CLEARANCE
    return max(0.0, under), max(0.0, over)


def gola_profiles(cabinet) -> list[tuple[str, float, float, float]]:
    """(kind, length, low, high) of the profiles: across the whole cabinet in each channel (through the notches)."""
    if cabinet.handle_type != "gola":
        return []
    parts = {p.role: p for p in cabinet.parts()}
    return [(kind, float(cabinet.width), low, high) for kind, low, high in channels(cabinet, parts)]


__all__ = ["FRONT_DESIGNS", "GOLA_C", "GOLA_DROP", "GOLA_L", "channels", "design_cuts", "front_parts", "gola_cuts",
           "gola_profiles", "rule_cuts"]
