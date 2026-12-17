"""Assembly guide (montaj kılavuzu, November 2026): how to put one cabinet together, step by step, from the bottom up.

Pure Python: what the guide says, not how it looks (``ui/assembly_pdf.py`` paints it). Every step names the parts it
mounts (drawn in their own colour), the parts already there, the screws and fittings it uses (counted from the
cabinet's own hardware list, so the guide and the accessory list always agree), the tools and how many people it
needs. The drawers are put together on their own (a section of steps for each kind of drawer) and slid in after.

The order: the boards of the carcass (the base, the bottom, the sides, the partitions, the fixed shelves and rails,
the top; a back in grooves before the board that closes them) go in as their joints let them
(``services.assembly_order``, December 2026), from a side with the plinth and the bottom on it; boards that could not
go in between others later are put together aside first and fitted as one. Then the back, the
fillers and decor end panels, the fittings inside, the loose shelves, the drawers, the doors, the handles, a plinth
clipped on the legs; last the cabinet is levelled and, when tall or hung, fixed to the wall.

How it lies meanwhile (version 5 of the rules, ``services.assembly_posture``): every step says whether the cabinet
stands or lies on its front, back or a side, and which boards have to be propped until the next one holds them.

Hardware of the joints (minifix, dowels, confirmat, Cabineo, own connectors) goes to the step that makes the joint:
the later of the two parts it joins (``drilling_plan`` holes with their joint). The hardware list's quantity of an
item is shared out to those steps by their joints, so the steps add up to the list.

People: a board over 1800 mm long or 20 kg, or a carcass over 1500 mm or 25 kg to turn and stand up, takes two
people; over 2600 mm / 45 kg a board (2200 mm / 60 kg a carcass) three. One person lifts about 25 kg alone at most,
and a long board needs a second pair of hands to hold it square while it is fixed.
"""
from dataclasses import dataclass, replace
import math
import re
from typing import Any

from mobilya.domain.cabinet import Cabinet
from mobilya.i18n import tr
from mobilya.services.assembly_order import joint_boards, mounting_order, towards
from mobilya.services.assembly_posture import Work, outward, postures
from mobilya.services.exploded import Drawer, ExplodedPart, _ranges, explode

STAGES = ("base", "bottom", "sides", "partitions", "fixed", "top", "head", "back", "panels", "inside", "shelves",
          "drawers", "doors", "handles", "clip", "finish")
CARCASS_STAGES = ("base", "bottom", "sides", "partitions", "fixed", "top", "head")      # ordered by their joints
LEGS = ("leg", "leveller")                              # the fittings a cabinet stands on
DRAWER_PART = re.compile(r"(drawer_.+?)_(face|side_l|side_r|front|back|bottom)")
SIDE_ROLES = ("left", "right", "side_l", "side_r", "corner_end")
JOINT_KINDS = (("cam_", "minifix"), ("cabineo_", "cabineo"), ("dowel_", "dowel"), ("confirmat_", "confirmat"),
               ("own_connector", "own"), ("pocket", "pocket"), ("angle_pilot", "angle"))
# A hardware item's picture (glyph) and the tool it needs, by the first word of its key that matches.
# November 2026: the connectors drawn as they look (a Cabineo, an angle connector, a Rafix housing, a threaded insert).
GLYPHS = (("minifix_cap", "cap"), ("confirmat_cap", "cap"), ("cap", "cap"), ("minifix", "cam"),
          ("cabineo", "cabineo"), ("angle_connector", "angle"), ("rafix_20_housing", "rafix"), ("insert", "insert"),
          ("dowel", "dowel"), ("confirmat", "confirmat"), ("nail", "nail"), ("staple", "nail"), ("screw", "screw"),
          ("bolt", "screw"), ("hinge", "hinge"), ("shelf_pin", "pin"), ("rafix", "pin"), ("support", "pin"),
          ("pin", "pin"), ("handle", "handle"), ("knob", "handle"), ("slide", "slide"), ("runner", "slide"),
          ("leg", "leg"), ("leveller", "leg"), ("foot", "leg"), ("bumper", "bumper"), ("profile", "profile"),
          ("clip", "clip"))
TOOL_OF = {"cam": "screwdriver", "dowel": "mallet", "confirmat": "hex_key", "screw": "drill", "nail": "hammer",
           "hinge": "drill", "handle": "screwdriver", "slide": "drill", "profile": "mallet", "clip": "mallet"}
TOOLS = ("screwdriver", "drill", "hex_key", "hammer", "mallet", "tape", "level", "glue", "clamp")
TOOL_NAMES = {"screwdriver": "Screwdriver (PZ2)", "drill": "Cordless screwdriver", "hex_key": "Hex key 4 mm",
              "hammer": "Hammer", "mallet": "Rubber mallet", "tape": "Tape measure", "level": "Spirit level",
              "glue": "Wood glue", "clamp": "Clamps"}
# One person lifts and holds alone up to these; past them two people, past the second three.
BOARD_LIMITS = ((1800.0, 20.0), (2600.0, 45.0))      # mm, kg
CARCASS_LIMITS = ((1500.0, 25.0), (2200.0, 60.0))
BOTTOM_UP = ("panels", "inside", "shelves", "drawers", "doors", "handles", "clip", "finish")       # standing upright
HANDLED = ("sides", "partitions", "top", "head", "back", "finish")      # steps where the carcass is turned or stood up

STEP_TEXTS = {
    "base": "Build the base and lay it on a flat floor",
    "legs": "Fix the legs to the bottom panel",
    "legs_top": "Put the top on and fix the legs under it",
    "legs_top_first": "Lay the top face down on a soft, clean surface and fix the legs to it",
    "clip": "Clip the plinth onto the legs",
    "bottom": "Start with the bottom panel on a soft, clean surface, its front edge towards you",
    "bottom_on_base": "Fix the bottom panel to the base, its front edge towards you",
    "sides": "Fix the left and the right side to the bottom panel",
    "start": "Start with this board: {first}. Fix to it: {parts}",
    "aside": "Put these together first, beside the cabinet: {parts}",
    "group": "Fix the boards put together in the last step to the cabinet, as one",
    "first": "Start with this board: {parts}",
    "join": "Fix to the boards already there: {parts}",
    "uprights": "Put the uprights in their places and fix them",
    "boards": "Fix the rails and boards, from the bottom up",
    "head": "Fix the headboard to the sides",
    "inside": "Fix the rails, profiles and fittings inside the carcass",
    "partitions": "Fix the partitions to the bottom panel",
    "fixed": "Fix the fixed shelves, from the bottom up",
    "top": "Fix the top to the ends of the sides",
    "top_between": "Put the top between the sides and fix it",
    "back_groove_side": "Slide the back into its grooves before the last side closes them",
    "back": "Check that the cabinet is square (both diagonals the same) and fix the back: {parts}",
    "back_groove": "Slide the back into its grooves before the top closes them",
    "panels": "Fix the fillers and the decor end panels",
    "shelves": "Push the shelf pins in and lay the shelves on them, from the bottom up",
    "drawers": "Slide the drawers in, from the bottom up",
    "doors": "Fix the hinges to the doors, hang the doors and adjust the gaps",
    "handles": "Fix the handles",
    "finish": "Stand the cabinet in its place and level it; fix a tall or a wall cabinet to the wall",
    "finish_worktop": "Stand the cabinet in its place and level it, then lay the worktop and screw it on from below",
    "glue": "Dowels alone hold these joints: put wood glue in the holes and on the edges, clamp until it sets",
    "drawer_box": "Put the drawer box together: sides, front, back and bottom",
    "drawer_slides": "Fix the slides to the box and to the carcass",
    "drawer_front": "Fix the front to the drawer box",
}


# Version 5: how the cabinet lies in a step; the first text when it is put so (or turned) in this step, the second when
# it stays as it was.
POSTURES = {
    "upright": ("Stand the cabinet upright", "The cabinet stands upright"),
    "front": ("Lay the cabinet on its front, its back edges up", "The cabinet lies on its front, its back edges up"),
    "back": ("Lay the cabinet on its back, its front edges up", "The cabinet lies on its back, its front edges up"),
    "left": ("Lay the cabinet on its left side", "The cabinet lies on its left side"),
    "right": ("Lay the cabinet on its right side", "The cabinet lies on its right side"),
    "head": ("Turn the cabinet upside down", "The cabinet is upside down"),
}
POSTURES_AT_FIRST = {               # nothing is put together yet: how the first boards are held
    "upright": "Put the first boards together standing upright, as they will stand",
    "front": "Put the first boards together lying on their front edges, the back edges up",
    "back": "Put the first boards together lying on their back edges, the front edges up",
    "left": "Put the first boards together with the left side of the cabinet down",
    "right": "Put the first boards together with the right side of the cabinet down",
    "head": "Put the first boards together upside down",
}


@dataclass(frozen=True)
class Item:
    """A screw, connector or fitting of a step: as many as ``quantity`` of the hardware list's ``key``."""
    key: str
    name: str
    quantity: int
    unit: str
    glyph: str


@dataclass(frozen=True)
class Step:
    mark: str                       # "1", "2" … ; a drawer's "D1", "D2" …
    stage: str
    title: str
    new: tuple[str, ...]            # the parts mounted in this step (their own colour)
    done: tuple[str, ...]           # the parts already there
    numbers: tuple[int, ...] = ()   # the new parts' numbers (the parts list's)
    items: tuple[Item, ...] = ()
    tools: tuple[str, ...] = ()
    people: int = 1
    reason: str = ""                # why more than one person
    joints: tuple[str, ...] = ()    # the joints made (their holes are drawn)
    zoom: str = ""                  # a joint shown close up
    fittings: tuple[str, ...] = ()  # fitting kinds put on in this step ("leg", "bar", "knob")
    drawer: str = ""                # a drawer step: the drawer's key (its parts drawn alone)
    lifted: bool = True             # the new parts drawn a little away from their place, an arrow to it
    care: str = ""                  # December 2026: boards that do not go in with one straight move: what to do
    ways: tuple[tuple[str, tuple[int, int]], ...] = ()      # (role, (axis, sign)): the way its joints push it in
    group: tuple[str, ...] = ()     # stage "group": the boards put together in the step before, fitted as one
    glue: str = ""                  # joints held by dowels only: glue and clamps
    posture: str = ""               # version 5: how the cabinet lies in the step (``POSTURES``); "": a drawer's step
    turned: bool = False            # it is put so in this step
    propped: tuple[str, ...] = ()   # the boards nothing carries yet
    prop: str = ""                  # what to do with them
    poor: tuple[str, ...] = ()      # what no posture cures ("hangs", "screws", …; ``assembly_posture``)

    @property
    def lies(self) -> str:
        """How the cabinet lies in the step, in words."""
        if not self.posture:
            return ""
        first = self.stage == "aside" or len(self.done) < 2 and not self.group
        return tr(POSTURES_AT_FIRST[self.posture] if first and self.stage != "finish" else
                  POSTURES[self.posture][0 if self.turned else 1])

    @property
    def text(self) -> str:
        return tr("Parts {numbers}", numbers=_ranges(list(self.numbers))) if self.numbers else ""


@dataclass(frozen=True)
class DrawerKind:
    """Drawers alike (the same box): put together the same way, ``count`` times."""
    drawers: tuple[Drawer, ...]
    steps: tuple[Step, ...]

    @property
    def title(self) -> str:
        names = ", ".join(d.name for d in self.drawers)
        return tr("{names} ({count} alike)", names=names, count=len(self.drawers)) if len(self.drawers) > 1 \
            else names


@dataclass(frozen=True)
class Guide:
    label: str
    code: str
    cabinet: Cabinet
    elevation: float
    parts: tuple[ExplodedPart, ...]
    steps: tuple[Step, ...]                 # the carcass from the bottom up; the drawer kinds before "drawers"
    drawer_kinds: tuple[DrawerKind, ...] = ()
    items: tuple[Item, ...] = ()            # everything, as the hardware list counts it
    tools: tuple[str, ...] = ()
    people: int = 1
    reason: str = ""
    weight: float = 0.0                     # kg of the boards
    # November 2026: the user's own notes, page by page: ((page, note), …), page "cover", "parts" or a step's mark
    notes: tuple[tuple[str, str], ...] = ()
    # November 2026: where each board is in the packages, as the packing tab packs the project ((role, PackPlace), …;
    # ``services.assembly_packing``); empty: not packed (the guide shows no packages)
    packing: tuple[tuple[str, Any], ...] = ()

    def pack_of(self, role: str) -> Any:
        """The board's place in the packages (``assembly_packing.PackPlace``), or None."""
        return next((place for key, place in self.packing if key == role), None)

    @property
    def packages(self) -> tuple[int, ...]:
        """The numbers of the packages this cabinet's boards are in, in order."""
        return tuple(sorted({place.package for _, place in self.packing}))

    def note(self, page: str) -> str:
        """The user's note on the cover ("cover"), the parts list ("parts") or a step (its mark); "" = none."""
        return next((text for key, text in self.notes if key == page), "")

    def sequence(self) -> list[Step]:
        """Every step in the order of the work: the drawers put together just before they are slid in."""
        result = []
        for step in self.steps:
            if step.stage == "drawers":
                result += [s for kind in self.drawer_kinds for s in kind.steps]
            result.append(step)
        return result

    def kind_of(self, step: Step) -> DrawerKind | None:
        return next((kind for kind in self.drawer_kinds if step in kind.steps), None)


# --- the parts ------------------------------------------------------------------------------------------------------

def drawer_groups(cabinet: Cabinet) -> list[Drawer]:
    """Every drawer of the cabinet (a box and its front): the bays' drawers in the panel's order, then the drawers of
    split spaces, marked D1, D2 …"""
    from mobilya.services.exploded import drawers
    known = list(drawers(cabinet))
    taken = {role for drawer in known for role in drawer.roles}
    extra: dict[str, list[str]] = {}
    for part in cabinet.parts():
        match = DRAWER_PART.fullmatch(part.role)
        if match and part.role not in taken:
            extra.setdefault(match.group(1), []).append(part.role)
    for key, roles in extra.items():
        known.append(Drawer(key, tr("D{number}", number=len(known) + 1), tr("Drawer {number}", number=len(known) + 1),
                            tuple(sorted(roles))))
    return known


def _kinds(cabinet: Cabinet, found: list[Drawer]) -> list[list[Drawer]]:
    by_role = {p.role: p for p in cabinet.parts()}
    groups: dict[tuple, list[Drawer]] = {}
    for drawer in found:
        shape = tuple(sorted((role[len(drawer.key):], tuple(round(v, 1) for v in by_role[role].cut_dimensions),
                              by_role[role].material) for role in drawer.roles))
        groups.setdefault(shape, []).append(drawer)
    return list(groups.values())


def stage_of(cabinet: Cabinet, part: Any, drawer_roles: set[str], lowest: float, highest: float) -> str:
    """The step a part is mounted in."""
    role, group = part.role, part.group
    if role in drawer_roles:
        return "drawers"
    if group == "plinth":
        return "clip" if cabinet.clip_plinth else "base"
    if group == "front":
        return "doors"
    if group == "back" or role == "back" or re.fullmatch(r"back_\d+", role):
        return "back"
    if group == "shelf":
        try:
            return "fixed" if cabinet.shelf_fixed(role) else "shelves"
        except (AttributeError, ValueError, KeyError):
            return "shelves"
    if group in ("filler", "end_panel"):
        return "panels"
    if group == "carcass":
        if role in SIDE_ROLES:
            return "sides"
        if role == "bottom":
            return "bottom"
        if role == "top":
            return "top"
        if role == "headboard":
            return "head"
        if role.startswith(("back_rail", "front_rail")):
            return "fixed"
        if role.endswith("_cleat"):             # under the back corner of an L corner's shelves, screwed through it
            return "back"
        if part.thickness_axis == "X":
            return "partitions"
        z = part.position[2]
        if part.thickness_axis == "Z" and z <= lowest + 1e-6:
            return "bottom"
        if z + part.size[2] >= highest - 1e-6:
            return "top"
        return "fixed"
    if group == "drawer":
        return "drawers"
    return "finish"


def _people(longest: float, weight: float, limits) -> int:
    (one_long, one_kg), (two_long, two_kg) = limits
    if longest > two_long or weight > two_kg:
        return 3
    if longest > one_long or weight > one_kg:
        return 2
    return 1


def glyph_of(key: str) -> str:
    if key.startswith("lamello:"):          # Lamello's article numbers: the cap, an insert or screw, the Cabineo
        from mobilya.domain.hardware import CABINEO_CAPS, CABINEO_EXTRAS
        code = key.split(":", 1)[1]
        if code in CABINEO_CAPS.values():
            return "cap"
        extra = next((name for name, (number, _) in CABINEO_EXTRAS.items() if number == code), "")
        return "insert" if extra.startswith("insert") else "screw" if extra else "cabineo"
    return next((glyph for word, glyph in GLYPHS if word in key), "part")


def _item_stage(key: str) -> str:
    """Where a hardware list item is used: the joints (shared out), a step, or a drawer."""
    if key.startswith(("minifix", "dowel", "confirmat", "cabineo", "own_", "pocket", "angle_", "chipboard_screw",
                       "lamello:")):
        return "joints"
    if key.startswith(("filler", "end_panel", "back_panel_screw")):
        return "panels"
    if key.startswith(("back", "cleat")):
        return "back"
    if key.startswith(("shelf", "rafix", "hidden_support")):
        return "shelves"
    if key.startswith(("hinge", "door_bumper", "bifold", "euro_screw", "sliding", "track", "flush_pull", "push_latch",
                       "edge_profile", "glass_pane", "corner_bracket")):
        return "doors"
    if key.startswith(("handle", "knob")):
        return "handles"
    if key.startswith("slide"):
        return "runner"
    if key.startswith(("box_", "front_screw", "bottom_nail", "push_drawer")):
        return "drawer"
    if key.startswith("gola"):
        return "inside"
    if key.startswith(("leg", "plinth", "leveller", "insert", "glide")):
        return "base"
    return "finish"


def _joint_kind(key: str) -> str:
    for prefix, kind in (("minifix", "minifix"), ("cabineo", "cabineo"), ("dowel", "dowel"), ("confirmat", "confirmat"),
                         ("own_", "own"), ("pocket", "pocket"), ("angle_", "angle"), ("chipboard_screw", "angle"),
                         ("lamello:", "cabineo")):
        if key.startswith(prefix):
            return kind
    return ""


def _span(boards: dict[str, Any], roles: list[str]) -> float:
    """The longest side of the box round the boards (mm)."""
    return max(max(boards[r].position[i] + boards[r].size[i] for r in roles) - min(boards[r].position[i] for r in roles)
               for i in range(3))


def _fitting_screws(holes: list, place: dict[str, int]) -> dict[int, int]:
    """The interior fittings' screws by step: a lift-up strut's with its door, the rest inside the carcass."""
    found: dict[int, int] = {}
    for hole in holes:
        step = "doors" if hole.purpose == "lift_strut" else \
            "inside" if hole.purpose.startswith(("rail_", "pullout_")) else ""
        if step:
            found[place[step]] = found.get(place[step], 0) + 1
    return found


def _share(total: int, weights: dict[int, int]) -> dict[int, int]:
    """``total`` shared out by ``weights`` (largest remainders), adding up to it exactly."""
    whole = sum(weights.values())
    if whole <= 0:
        return {}
    raw = {key: total * value / whole for key, value in weights.items()}
    result = {key: int(math.floor(value)) for key, value in raw.items()}
    left = total - sum(result.values())
    for key in sorted(raw, key=lambda k: (-(raw[k] - result[k]), k))[:left]:
        result[key] += 1
    return {key: value for key, value in result.items() if value}


# --- the order ------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class _Segment:
    """Boards of one stage mounted one after the other: a step."""
    stage: str
    roles: tuple[str, ...] = ()
    tight: tuple[str, ...] = ()
    ways: tuple[tuple[str, tuple[int, int]], ...] = ()
    group: tuple[str, ...] = ()
    also: tuple[str, ...] = ()      # the stages joined in the first step


def _segments(cabinet: Cabinet, boards: dict[str, Any], stage: dict[str, str], holes: list) -> list[_Segment]:
    """Every stage as steps in the order of the work: the carcass by its joints (a stage may come back: one side, the
    shelf between, the other side), the rest stage by stage; a stage with nothing to mount keeps its empty place (its
    hardware may need it)."""
    structural = {role: s for role, s in stage.items() if s in CARCASS_STAGES}
    order, before = list(CARCASS_STAGES), []
    if cabinet.back_type == "groove":           # it slides in before the board that closes its grooves
        closing = _closing(cabinet, boards)
        backs = [role for role, s in stage.items() if s == "back"]
        structural |= {role: "back" for role in backs}
        order.insert(order.index("top"), "back")
        before = [(role, back) for back in backs for role in structural if role not in closing and role not in backs]
        before += [(back, role) for back in backs for role in closing]
    found: list[_Segment] = []
    run: list = []
    for placing in [*mounting_order(boards, structural, order, holes, before), None]:
        if run and run[0].group and (placing is None or placing.group != run[0].group):
            group = run[0].group                # put together aside, then fitted as one
            axis = _axis(boards, group)
            found.append(_Segment("aside", group, (), tuple((role, (axis, -1)) for role in group)))
            found.append(_Segment("group", (), group if run[0].tight else (),
                                  tuple((p.role, p.way) for p in run if p.way is not None), group))
            run = []
        elif run and not run[0].group and (placing is None or placing.group or placing.stage != run[0].stage):
            found.append(_Segment(run[0].stage, tuple(p.role for p in run), tuple(p.role for p in run if p.tight),
                                  tuple((p.role, p.way) for p in run if p.way is not None)))
            run = []
        run.append(placing)
    found = _first_step(found, boards)
    there = {stage for segment in found for stage in (segment.stage, *segment.also)}
    found = [_Segment(s) for s in CARCASS_STAGES if s not in there] + found
    for name in STAGES:
        if name in CARCASS_STAGES or (name == "back" and "back" in there):
            continue
        roles = tuple(sorted((role for role, s in stage.items() if s == name), key=lambda r: (
            boards[r].position[2], boards[r].position[0], r)))
        found += [_Segment(name, face) for face in _faces(boards, roles)] if name == "back" else [_Segment(name, roles)]
    return found


def _faces(boards: dict[str, Any], roles: tuple[str, ...]) -> list[tuple[str, ...]]:
    """The backs by the way they look (an L corner has two), each nailed with its own face up; a cleat with the back it
    is screwed through. The largest first."""
    backs = [role for role in roles if not role.endswith("_cleat")]
    faces: dict[tuple[int, int], list[str]] = {}
    for role in backs:
        faces.setdefault(outward(boards, role), []).append(role)
    if len(faces) < 2:
        return [roles]
    for role in roles:
        if role not in backs:
            host = next((back for back in backs if outward(boards, back)[0] ==
                         min(range(3), key=lambda k: boards[role].size[k])), backs[0])
            faces[outward(boards, host)].append(role)
    return [tuple(face) for face in sorted(faces.values(), key=lambda face: -sum(
        math.prod(sorted(boards[r].size)[1:]) for r in face if r in backs))]


def _first_step(found: list[_Segment], boards: dict[str, Any]) -> list[_Segment]:
    """The first board and the plinth and bottom fixed to it (all pushed the same way) as one step, not a board alone."""
    if not found or len(found[0].roles) != 1:
        return found
    first = boards[found[0].roles[0]]
    joined: list[_Segment] = []
    ways: dict[str, Any] = {}
    for segment in found[1:]:
        more = {role: dict(segment.ways).get(role) or towards(boards[role], first) for role in segment.roles}
        if segment.stage not in ("base", "bottom") or segment.tight or None in more.values() \
                or len({*ways.values(), *more.values()}) != 1:
            break
        ways |= more
        joined.append(segment)
    if not joined:
        return found
    taken = (found[0], *joined)
    return [_Segment("start", tuple(r for s in taken for r in s.roles), (), tuple(ways.items()),
                     also=tuple(s.stage for s in taken)), *found[1 + len(joined):]]


def _axis(boards: dict[str, Any], group: tuple[str, ...]) -> int:
    """The axis a group is put together along: the one its first two boards touch in."""
    way = next((towards(boards[group[0]], boards[other]) for other in group[1:]
                if towards(boards[group[0]], boards[other])), None)
    return way[0] if way else 0


def _closing(cabinet: Cabinet, boards: dict[str, Any]) -> tuple[str, ...]:
    """The boards that close the grooves of the back: the top lying on the sides, else the right side."""
    if "top" in boards and all(cabinet.top_over_sides):
        return ("top",)
    return tuple(role for role in ("right",) if role in boards) or tuple(role for role in ("top",) if role in boards)


def _title(cabinet: Cabinet, segment: _Segment, done: list[str], boards: dict[str, Any], legs: bool) -> str:
    """What to do in a step, by the boards it really mounts and those already there."""
    name, roles = segment.stage, segment.roles
    key = name
    if name == "start":
        first, *rest = (boards[role].display_name or role for role in roles)
        text = tr(STEP_TEXTS[key], first=first, parts=", ".join(rest))
        return tr(STEP_TEXTS["legs"]) + "; " + text[:1].lower() + text[1:] if legs else text
    sides = [role for role in SIDE_ROLES if role in boards]
    if name == "bottom":
        key = "bottom" if not done else "bottom_on_base" if all(boards[r].group == "plinth" for r in done) else "join"
        if legs and key == "bottom":
            return tr(STEP_TEXTS["legs"]) + "; " + tr(STEP_TEXTS[key]).lower()
    elif name == "base" and done:
        key = "join"
    elif name == "sides" and not (set(roles) == {"left", "right"} and "bottom" in done):
        key = "join" if done else "first"
    elif name == "partitions" and not (done and all(role.startswith("partition_") for role in roles)):
        key = "uprights" if done else "first"
    elif name == "partitions" and "bottom" not in done:
        key = "uprights"
    elif name == "fixed" and not done:
        key = "first"
    elif name == "top" and not legs and any(role not in done for role in sides):
        key = "join"
    elif name == "fixed" and any(boards[role].group != "shelf" for role in roles):
        key = "boards"
    elif name == "top":
        key = ("legs_top" if done else "legs_top_first") if legs else \
            "top" if any(cabinet.top_over_sides) or "top" not in roles else "top_between"
    elif name == "back" and cabinet.back_type == "groove":
        key = "back_groove" if "top" in _closing(cabinet, boards) else "back_groove_side"
    elif name == "finish" and cabinet.worktop_thickness:
        key = "finish_worktop"
    return tr(STEP_TEXTS[key], parts=", ".join(boards[role].display_name or role for role in roles))


def _postures(cabinet: Cabinet, boards: dict[str, Any], segments: list[_Segment], numbers: list[int],
              joint_step: dict[str, int], joint_roles: dict[str, set[str]], holes: list, weight: dict[str, float],
              standing: list, legs: set[str]) -> list:
    """How the cabinet lies in every step (``services.assembly_posture``)."""
    works, done = [], False
    for index, segment in zip(numbers, segments):
        name, roles = segment.stage, segment.roles
        groove = name == "back" and cabinet.back_type == "groove"
        ways = segment.ways
        if groove and roles:            # it is slid towards the board opposite the one that closes its grooves
            ways = tuple((role, (2, -1) if "top" in _closing(cabinet, boards) else (0, -1)) for role in roles)
        works.append(Work(
            roles, segment.group, ways, frozenset(j for j, s in joint_step.items() if s == index),
            tuple({outward(boards, r) for r in roles if not r.endswith("_cleat")}) if name == "back" and not groove
            else (), roles[0] if groove and roles else "",
            tuple(r for r in roles if r in legs) if name == "top" and done else (), name in BOTTOM_UP, name == "aside"))
        done = done or bool(roles or segment.group) and name != "aside"
    return postures(boards, works, holes, {frozenset(r) for r in joint_roles.values() if len(r) == 2}, weight, standing,
                    [role for segment in segments if segment.stage == "back" for role in segment.roles])


# --- the guide ------------------------------------------------------------------------------------------------------

def guide(cabinet: Cabinet, label: str = "", code: str = "", elevation: float = 0.0) -> Guide:
    """The assembly guide of one cabinet."""
    from mobilya.domain.drilling import drilling_plan
    from mobilya.domain.fittings import fittings
    from mobilya.domain.hardware import hardware
    from mobilya.domain.packing import board_weight

    parts = explode(cabinet, None, code)
    numbers = {p.role: p.number for p in parts}
    boards = {p.role: p for p in cabinet.parts()}
    found = drawer_groups(cabinet)
    drawer_roles = {role for drawer in found for role in drawer.roles}
    carcass = [p for p in boards.values() if p.group == "carcass" and p.thickness_axis == "Z"]
    lowest = min((p.position[2] for p in carcass), default=0.0)
    highest = max((p.position[2] + p.size[2] for p in carcass), default=0.0)
    stage = {role: stage_of(cabinet, part, drawer_roles, lowest, highest) for role, part in boards.items()}
    weight = {role: board_weight(*part.cut_dimensions, part.material or "") for role, part in boards.items()
              if not part.bought}
    standing_on = [(f.host, f.bounds()) for f in fittings(cabinet, elevation) if f.kind in LEGS]
    legs = {host for host, _ in standing_on}
    plan = drilling_plan(cabinet, elevation)
    segments = _segments(cabinet, boards, stage, plan.holes)

    # The joints: the step that makes each (the later of the parts it joins), by kind.
    at = {role: index for index, segment in enumerate(segments) for role in segment.roles}
    fitted = at | {role: index for index, segment in enumerate(segments) for role in segment.group}
    joint_roles = joint_boards(plan.holes, boards)
    joint_kind: dict[str, str] = {}
    for hole in plan.holes:
        kind = next((k for prefix, k in JOINT_KINDS if hole.purpose.startswith(prefix)), "") if hole.joint else ""
        if kind:
            joint_kind.setdefault(hole.joint, kind)
    place = {segment.stage: index for index, segment in reversed(list(enumerate(segments)))}     # a stage's first step
    for index, segment in enumerate(segments):
        place |= {name: index for name in segment.also}
    joint_step = {}
    for joint, roles in joint_roles.items():
        steps_of = {at.get(role, place["finish"]) for role in roles}        # in one step: a group's own joint, or
        joint_step[joint] = place["handles"] if "handle" in joint else steps_of.pop() if len(steps_of) == 1 else \
            max(fitted.get(role, place["finish"]) for role in roles)        # the step the later board is fitted in
    # Boards held together by dowels only: they need glue.
    between: dict[frozenset, set[str]] = {}
    for joint, kind in joint_kind.items():
        if len(joint_roles[joint]) == 2:
            between.setdefault(frozenset(joint_roles[joint]), set()).add(kind)
    glued = {joint_step[joint] for joint in joint_kind if between.get(frozenset(joint_roles[joint])) == {"dowel"}}
    by_kind: dict[str, dict[int, int]] = {}
    for joint, kind in joint_kind.items():
        shares = by_kind.setdefault(kind, {})
        shares[joint_step[joint]] = shares.get(joint_step[joint], 0) + 1

    # The hardware list shared out to the steps (and the drawers).
    backs = [index for index, segment in enumerate(segments) if segment.stage == "back" and segment.roles]
    items = list(hardware(cabinet, plan))
    doors = any(s == "doors" for s in stage.values())
    per_step: dict[int, list[Item]] = {}
    drawer_items: list[tuple[str, Item]] = []
    for item in items:
        quantity = int(round(item.quantity))
        entry = Item(item.key, item.name, quantity, item.unit, glyph_of(item.key))
        where = item.use or _item_stage(item.key)
        if where == "joints":
            shares = _share(quantity, by_kind.get(_joint_kind(item.key), {})) or {place["sides"]: quantity}
            for index, share in shares.items():
                per_step.setdefault(index, []).append(replace(entry, quantity=share))
        elif item.key.startswith("fitting_screw"):      # the struts' with the doors, the rails' inside
            shares = _share(quantity, _fitting_screws(plan.holes, place)) or {place["inside"]: quantity}
            for index, share in shares.items():
                per_step.setdefault(index, []).append(replace(entry, quantity=share))
        elif where in ("drawer", "runner"):
            drawer_items.append((where, entry))
        else:
            if where == "doors" and not doors:      # no doors: the bumpers, the profiles … are the drawer fronts'
                where = "drawers" if drawer_roles else "finish"
            index = place[where]
            if where == "back" and len(backs) > 1:      # an L corner: each back its own nails, the cleats theirs
                cleats = item.key.startswith("cleat")
                for share_at, share in _share(quantity, {i: sum(
                        1 if cleats else round(sum(sorted(boards[r].size)[1:])) for r in segments[i].roles
                        if r.endswith("_cleat") == cleats) for i in backs}).items():
                    per_step.setdefault(share_at, []).append(replace(entry, quantity=share))
                continue
            if where == "base" and legs:            # the legs and what fixes them: with the board they stand under
                index = next((at[host] for host in sorted(legs) if host in at), index)
                if entry.glyph == "clip":
                    index = place["clip"]
            per_step.setdefault(index, []).append(entry)

    shown = [index for index, segment in enumerate(segments)
             if segment.roles or segment.group or per_step.get(index) or segment.stage == "finish"]
    lies = dict(zip(shown, _postures(cabinet, boards, [segments[i] for i in shown], shown, joint_step, joint_roles,
                                     plan.holes, weight, standing_on, legs)))
    steps: list[Step] = []
    done: list[str] = []
    for index, segment in enumerate(segments):
        name, new = segment.stage, list(segment.roles)
        stage_items = tuple(per_step.get(index, ()))
        standing = bool(legs & set(new))
        fitting_kinds = LEGS if standing else ("bar", "knob") if name == "handles" else ()
        group = list(segment.group)
        if not new and not stage_items and not group and name != "finish":
            continue
        title = _title(cabinet, segment, done, boards, standing)
        tools = sorted({TOOL_OF[i.glyph] for i in stage_items if i.glyph in TOOL_OF}, key=TOOLS.index)
        if index in glued:
            tools = sorted(set(tools) | {"glue", "clamp"}, key=TOOLS.index)
        if name == "doors":
            tools = sorted(set(tools) | {"screwdriver"}, key=TOOLS.index)
        if name == "finish":
            tools = sorted(set(tools) | {"level", "tape", "drill"}, key=TOOLS.index)
        if name == "back":
            tools = sorted(set(tools) | {"tape"}, key=TOOLS.index)
        people, reason = 1, ""
        for role in new:
            if role in weight:
                length = max(boards[role].cut_dimensions[:2])
                count = _people(length, weight[role], BOARD_LIMITS)
                if count > people:
                    people = count
                    reason = tr("{part} is {length} mm long and weighs about {weight} kg: hold it square while it "
                                "is fixed", part=boards[role].display_name or role, length=f"{length:.0f}",
                                weight=f"{weight[role]:.0f}")
        if group:                                       # lifted in as one board
            mass = sum(weight.get(r, 0.0) for r in group)
            span = _span(boards, group)
            people = _people(span, mass, BOARD_LIMITS)
            if people > 1:
                reason = tr("Together they are {length} mm and about {weight} kg: lift them in together",
                            length=f"{span:.0f}", weight=f"{mass:.0f}")
        lie = lies[index]
        if name in HANDLED or (lie.turned and done and name != "aside"):       # version 5: every turn
            whole = name == "finish"                # December 2026: the doors and the drawers are in it by then
            placed = [r for r in done + new if r in weight and
                      (whole or stage.get(r) not in ("doors", "drawers", "shelves"))]
            if len(placed) > 1:                     # one board alone: its own limits above
                mass = sum(weight[r] for r in placed)
                span = _span(boards, placed)
                count = _people(span, mass, CARCASS_LIMITS)
                if count > people:
                    people = count
                    values = {"length": f"{span:.0f}", "weight": f"{mass:.0f}"}
                    reason = tr("The cabinet is {length} mm and about {weight} kg: carry it and stand it up together",
                                **values) if whole else \
                        tr("The carcass is {length} mm and about {weight} kg: turn it and stand it up together", **values)
        joints = tuple(sorted(j for j, s in joint_step.items() if s == index))
        zoom = next((j for j in joints if joint_kind.get(j)), "") or \
            next((j for j in joints if "hinge" in j or (name == "handles" and "handle" in j)), "")
        low = tr("Some screws are turned from below: raise the cabinet on blocks so that a screwdriver fits under it") \
            if "screws" in lie.wrong else ""
        care = tr("Leave the connectors of {parts} loose until every joint has gone in, then tighten them",
                  parts=", ".join(boards[r].display_name or r for r in segment.tight)) if segment.tight else ""
        steps.append(Step(str(len(steps) + 1), name, title, tuple(new), tuple(done),
                          tuple(numbers[r] for r in new or group if r in numbers), stage_items, tuple(tools), people,
                          reason, joints, zoom, fitting_kinds, "",
                          name not in ("base", "finish") and (bool(done) or name == "start"), care, segment.ways,
                          segment.group, tr(STEP_TEXTS["glue"]) if index in glued else "", lie.name, lie.turned, lie.propped,
                          tr("It does not stand safely like this on its own: somebody holds it") if "steady" in lie.wrong else
                          tr("Hold {parts} or put something under them until the next board carries them", parts=", ".join(
                              boards[r].display_name or r for r in lie.propped)) if lie.propped else low, lie.wrong))
        done += new

    # The drawers: each kind put together on its own (D1, D2 …), the hardware of one drawer.
    kinds = []
    total = max(len(found), 1)
    mark = 0
    for alike in _kinds(cabinet, found):
        first = alike[0]
        roles = [r for r in first.roles if r in boards]
        box = tuple(sorted((r for r in roles if boards[r].group != "front"), key=lambda r: numbers.get(r, 0)))
        front = tuple(r for r in roles if boards[r].group == "front")
        one = [(where, replace(i, quantity=max(1, int(round(i.quantity / total))))) for where, i in drawer_items]
        slide_items = tuple(i for where, i in one if where == "runner")
        front_items = tuple(i for where, i in one if i.key.startswith("front_screw"))
        box_items = tuple(i for where, i in one if i not in slide_items + front_items)
        found_steps = []
        for key, new, before, its in (("drawer_box", box, (), box_items), ("drawer_slides", (), box, slide_items),
                                      ("drawer_front", front, box, front_items)):
            if not new and not its:
                continue
            mark += 1
            tools = sorted({TOOL_OF[i.glyph] for i in its if i.glyph in TOOL_OF}, key=TOOLS.index)
            found_steps.append(Step(tr("D{number}", number=mark), key, tr(STEP_TEXTS[key]), tuple(new), tuple(before),
                                    tuple(numbers[r] for r in new if r in numbers), its, tuple(tools), 1, "",
                                    (), "", (), first.key, key != "drawer_slides"))
        if found_steps:
            kinds.append(DrawerKind(tuple(alike), tuple(found_steps)))

    totals = tuple(Item(i.key, i.name, int(round(i.quantity)), i.unit, glyph_of(i.key)) for i in items)
    tools = sorted({t for s in steps + [s for k in kinds for s in k.steps] for t in s.tools}, key=TOOLS.index)
    most = max(steps, key=lambda s: s.people, default=None)
    return Guide(label or tr("Cabinet"), code, cabinet, elevation, tuple(parts), tuple(steps), tuple(kinds), totals,
                 tuple(tools), most.people if most else 1, most.reason if most else "",
                 round(sum(weight.values()), 1))


__all__ = ["DrawerKind", "Guide", "Item", "STAGES", "Step", "TOOLS", "TOOL_NAMES", "drawer_groups", "glyph_of", "guide",
           "stage_of"]
