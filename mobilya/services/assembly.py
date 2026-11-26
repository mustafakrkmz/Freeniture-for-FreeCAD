"""Assembly guide (montaj kılavuzu, November 2026): how to put one cabinet together, step by step, from the bottom up.

Pure Python: what the guide says, not how it looks (``ui/assembly_pdf.py`` paints it). Every step names the parts it
mounts (drawn in their own colour), the parts already there, the screws and fittings it uses (counted from the
cabinet's own hardware list, so the guide and the accessory list always agree), the tools and how many people it
needs. The drawers are put together on their own (a section of steps for each kind of drawer) and slid in after.

The order, from the bottom up: the base (plinth or legs), the bottom, the sides, the partitions, the fixed shelves,
the top (a back in grooves slides in before the top), the back, the fillers and decor end panels, the loose shelves,
the drawers, the doors, the handles; last the cabinet is levelled and, when tall or hung, fixed to the wall.

Hardware of the joints (minifix, dowels, confirmat, Cabineo, own connectors) goes to the step that makes the joint:
the later of the two parts it joins (``drilling_plan`` holes with their joint). The hardware list's quantity of an
item is shared out to those steps by their joints, so the steps add up to the list.

People: a board over 1800 mm long or 20 kg, or a carcass over 1500 mm or 25 kg to turn and stand up, takes two
people; over 2600 mm / 45 kg a board (2200 mm / 60 kg a carcass) three. One person lifts about 25 kg alone at most,
and a long board needs a second pair of hands to hold it square while it is fixed.
"""
from dataclasses import dataclass, field
import math
import re
from typing import Any

from mobilya.domain.cabinet import Cabinet
from mobilya.i18n import tr
from mobilya.services.exploded import Drawer, ExplodedPart, _ranges, explode

STAGES = ("base", "bottom", "sides", "partitions", "fixed", "top", "back", "panels", "shelves", "drawers", "doors",
          "handles", "finish")
DRAWER_PART = re.compile(r"(drawer_.+?)_(face|side_l|side_r|front|back|bottom)")
SIDE_ROLES = ("left", "right", "side_l", "side_r")
JOINT_KINDS = (("cam_", "minifix"), ("cabineo_", "cabineo"), ("dowel_", "dowel"), ("confirmat_", "confirmat"),
               ("own_connector", "own"), ("pocket", "pocket"), ("angle_pilot", "pocket"))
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
TOOLS = ("screwdriver", "drill", "hex_key", "hammer", "mallet", "tape", "level")
TOOL_NAMES = {"screwdriver": "Screwdriver (PZ2)", "drill": "Cordless screwdriver", "hex_key": "Hex key 4 mm",
              "hammer": "Hammer", "mallet": "Rubber mallet", "tape": "Tape measure", "level": "Spirit level"}
# One person lifts and holds alone up to these; past them two people, past the second three.
BOARD_LIMITS = ((1800.0, 20.0), (2600.0, 45.0))      # mm, kg
CARCASS_LIMITS = ((1500.0, 25.0), (2200.0, 60.0))
HANDLED = ("sides", "partitions", "top", "back", "finish")      # steps where the carcass is turned or stood up

STEP_TEXTS = {
    "base": "Build the base and lay it on a flat floor",
    "legs": "Fix the legs to the bottom panel",
    "bottom": "Lay the bottom panel on a soft, clean surface, its front edge towards you",
    "bottom_on_base": "Lay the bottom panel on the base, its front edge towards you",
    "sides": "Fix the left and the right side to the bottom panel",
    "partitions": "Stand the partitions on the bottom panel and fix them",
    "fixed": "Fix the fixed shelves, from the bottom up",
    "top": "Put the top on the sides and fix it",
    "back": "Lay the cabinet on its front, check it is square (both diagonals the same) and fix the back",
    "back_groove": "Slide the back into its grooves from above, before the top",
    "panels": "Fix the fillers and the decor end panels",
    "shelves": "Push the shelf pins in and lay the shelves on them, from the bottom up",
    "drawers": "Slide the drawers in, from the bottom up",
    "doors": "Fix the hinges to the doors, hang the doors and adjust the gaps",
    "handles": "Fix the handles",
    "finish": "Stand the cabinet in its place and level it; fix a tall or a wall cabinet to the wall",
    "drawer_box": "Put the drawer box together: sides, front, back and bottom",
    "drawer_slides": "Fix the slides to the box and to the carcass",
    "drawer_front": "Fix the front to the drawer box",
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
        return "base"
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
    if key.startswith(("minifix", "dowel", "confirmat", "cabineo", "own_connector", "pocket", "angle_bracket")):
        return "joints"
    if key.startswith("back") or "back_" in key:
        return "back"
    if key.startswith(("shelf", "rafix", "hidden_support")):
        return "shelves"
    if key.startswith(("hinge", "door_bumper", "bifold")) or "track" in key or "roller" in key:
        return "doors"
    if key.startswith(("handle", "knob")):
        return "handles"
    if key.startswith(("slide", "box_", "front_screw", "bottom_nail", "drawer", "runner")):
        return "drawer"
    if key.startswith(("leg", "plinth", "leveller", "foot")):
        return "base"
    return "finish"


def _joint_kind(key: str) -> str:
    for prefix, kind in (("minifix", "minifix"), ("cabineo", "cabineo"), ("dowel", "dowel"), ("confirmat", "confirmat"),
                         ("own_connector", "own"), ("pocket", "pocket"), ("angle_bracket", "pocket")):
        if key.startswith(prefix):
            return kind
    return ""


def _share(total: int, weights: dict[str, int]) -> dict[str, int]:
    """``total`` shared out by ``weights`` (largest remainders), adding up to it exactly."""
    whole = sum(weights.values())
    if whole <= 0:
        return {}
    raw = {key: total * value / whole for key, value in weights.items()}
    result = {key: int(math.floor(value)) for key, value in raw.items()}
    left = total - sum(result.values())
    for key in sorted(raw, key=lambda k: (-(raw[k] - result[k]), STAGES.index(k) if k in STAGES else 99))[:left]:
        result[key] += 1
    return {key: value for key, value in result.items() if value}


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
    order = list(STAGES)
    if cabinet.back_type == "groove":           # a back in grooves slides in before the top closes them
        order.remove("back")
        order.insert(order.index("top"), "back")

    # The joints: the step that makes each (the later of the parts it joins), by kind.
    plan = drilling_plan(cabinet, elevation)
    joint_roles: dict[str, set[str]] = {}
    joint_kind: dict[str, str] = {}
    for hole in plan.holes:
        if not hole.joint:
            continue
        joint_roles.setdefault(hole.joint, set()).add(hole.role)
        kind = next((k for prefix, k in JOINT_KINDS if hole.purpose.startswith(prefix)), "")
        if kind:
            joint_kind.setdefault(hole.joint, kind)
    joint_stage = {joint: "handles" if "handle" in joint else max((stage.get(role, "finish") for role in roles),
                                                                  key=order.index)
                   for joint, roles in joint_roles.items()}
    by_kind: dict[str, dict[str, int]] = {}
    for joint, kind in joint_kind.items():
        by_kind.setdefault(kind, {}).setdefault(joint_stage[joint], 0)
        by_kind[kind][joint_stage[joint]] += 1

    # The hardware list shared out to the steps (and the drawers).
    items = list(hardware(cabinet))
    per_stage: dict[str, list[Item]] = {}
    drawer_items: list[Item] = []
    for item in items:
        quantity = int(round(item.quantity))
        entry = Item(item.key, item.name, quantity, item.unit, glyph_of(item.key))
        where = _item_stage(item.key)
        if where == "joints":
            shares = _share(quantity, by_kind.get(_joint_kind(item.key), {})) or {"sides": quantity}
            for name, count in shares.items():
                per_stage.setdefault(name, []).append(Item(item.key, item.name, count, item.unit, entry.glyph))
        elif where == "drawer":
            drawer_items.append(entry)
        else:
            per_stage.setdefault(where, []).append(entry)

    if not any(s == "doors" for s in stage.values()) and per_stage.get("doors"):
        # No doors: the bumpers are the drawer fronts'.
        per_stage.setdefault("drawers" if drawer_roles else "finish", []).extend(per_stage.pop("doors"))
    kinds_of_fitting = {f.kind for f in fittings(cabinet, elevation)}
    legs = any(kind in ("leg", "leveller") for kind in kinds_of_fitting)
    has_base = any(s == "base" for s in stage.values())
    steps: list[Step] = []
    done: list[str] = []
    for name in order:
        new = sorted((role for role, s in stage.items() if s == name),
                     key=lambda r: (boards[r].position[2], boards[r].position[0], numbers.get(r, 0)))
        stage_items = tuple(per_stage.get(name, ()))
        fitting_kinds: tuple[str, ...] = ()
        if name == "bottom" and legs and not has_base:
            fitting_kinds = ("leg", "leveller")
            stage_items += tuple(per_stage.get("base", ()))
        if name == "handles":
            fitting_kinds = ("bar", "knob")
        if name == "base" and legs:
            fitting_kinds = ("leg", "leveller")
        if not new and not stage_items and not fitting_kinds and name not in ("finish",):
            continue
        if name == "handles" and not (kinds_of_fitting & {"bar", "knob"}) and not stage_items:
            continue
        if name == "base" and not new:
            continue
        key = name
        if name == "bottom":
            key = "bottom_on_base" if has_base else "bottom"
        if name == "back" and cabinet.back_type == "groove":
            key = "back_groove"
        title = tr(STEP_TEXTS[key])
        if name == "bottom" and fitting_kinds:
            title = tr(STEP_TEXTS["legs"]) + "; " + tr(STEP_TEXTS["bottom"]).lower()
        tools = sorted({TOOL_OF[i.glyph] for i in stage_items if i.glyph in TOOL_OF}, key=TOOLS.index)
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
        if name in HANDLED:
            placed = [r for r in done + new if r in weight and stage.get(r) not in ("doors", "drawers", "shelves")]
            if placed:
                mass = sum(weight[r] for r in placed)
                span = max(max(boards[r].position[i] + boards[r].size[i] for r in placed) -
                           min(boards[r].position[i] for r in placed) for i in range(3))
                count = _people(span, mass, CARCASS_LIMITS)
                if count > people:
                    people = count
                    reason = tr("The carcass is {length} mm and about {weight} kg: turn it and stand it up together",
                                length=f"{span:.0f}", weight=f"{mass:.0f}")
        joints = tuple(sorted(j for j, s in joint_stage.items() if s == name))
        zoom = next((j for j in joints if joint_kind.get(j)), "") or             next((j for j in joints if "hinge" in j or (name == "handles" and "handle" in j)), "")
        steps.append(Step(str(len(steps) + 1), name, title, tuple(new), tuple(done),
                          tuple(numbers[r] for r in new if r in numbers), stage_items, tuple(tools), people, reason,
                          joints, zoom, fitting_kinds, "",
                          name not in ("base", "finish") and (name != "bottom" or has_base)))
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
        one = [Item(i.key, i.name, max(1, int(round(i.quantity / total))), i.unit, i.glyph) for i in drawer_items]
        box_items = tuple(i for i in one if i.key.startswith(("box_", "bottom_nail", "drawer")))
        slide_items = tuple(i for i in one if i.key.startswith(("slide", "runner")))
        front_items = tuple(i for i in one if i.key.startswith("front_screw"))
        rest = tuple(i for i in one if i not in box_items + slide_items + front_items)
        found_steps = []
        for key, new, before, its in (("drawer_box", box, (), box_items + rest), ("drawer_slides", (), box, slide_items),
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
