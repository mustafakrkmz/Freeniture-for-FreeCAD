"""What "This part" shows and does (stage O2 "click to adjust"); pure Python, no FreeCAD, no Qt.

A carpenter clicks a part in the 3D view or the tree; the panel opens "This part" (Bu parça) with the actions of that
part's type. This module decides what the page offers and what each button changes; ``services.overrides`` checks
every change (the same rules as O1) and ``cad.cabinets.change_parts`` builds it as one Undo step. The command layer
(``part_describe``, ``part_step``, ``part_native_edits``) returns the same data to scripts and a future assistant.

- ``target(cabinet, clicked_role)``: the part a clicked object stands for (a drilled cut is its board, a frame part
  its door, a handle its door or drawer front with the focus on the handle). None for objects without settings.
- ``describe(cabinet, roles, elevation, focus)``: the page (``PartPage``) for one or several parts: their settings
  merged (several parts of one kind change together; mixed kinds share only the common settings), the rule value
  next to the current one, the exceptions of these parts with their state.
- ``step_changes``: the ± buttons (one 32 mm pin row for shelves, 10 mm for handles) as a change list.
- ``reset_changes``: "Back to the rule" for the selected parts (or one setting).
- ``connections(cabinet, role)``: the part's connectors (by kind and the part they join it to) and its other holes
  (shelf pins, hinge cups …), for the page's "Connectors and holes" (October 2026).
- ``hole_at(cabinet, role, point)``: the hole of a part a click in the 3D view landed in, in words (``HoleInfo``).
- ``feature_at(cabinet, role, point)`` (November 2026): what a click on a part landed on: one of its own operations
  (a groove, a rabbet, a hole, a chamfer, a roundover, a cove: opened to change) or a hole the rules drilled
  (``HoleSpot``: changed or left out on that part by ``hole_change``, back to the rule by ``hole_reset``).
- ``capture(cabinet, edits, elevation)``: native FreeCAD edits of Freeniture parts (``NativeEdit``, found by
  ``cad.cabinets.native_edits`` or remembered by the panel when FreeCAD put a part back) and how each can be kept as a
  part exception (``Capture`` with checked ``Proposal``s), or why it cannot.
"""
from dataclasses import dataclass, field
import math
from typing import Any, Iterable

from mobilya import i18n
from mobilya.domain.cabinet import FRAME_ROLE, FRONT_ROLE, INSET_STEP, SHELF_STEP, Cabinet
from mobilya.domain.cabinet_exceptions import part_title
from mobilya.domain.material_names import shown as material_label
from mobilya.domain.overrides import APPLIED, BLOCKED, ORPHAN, Adjustable
from mobilya.i18n import tr
from . import overrides as ov

__all__ = ["Capture", "Connection", "FeatureHit", "HoleInfo", "HoleSpot", "NativeEdit", "PartPage", "Proposal",
           "Setting", "capture", "cabinet_point", "connections", "describe", "feature_at", "hole_at", "hole_change",
           "hole_reset", "reset_changes", "step_changes", "target", "BoardSpot", "CopiedOperation", "board_spot",
           "copy_operations", "paste_text"]

HANDLE_STEP = 10.0                  # one press of a handle's ▲/▼ moves it this far
FRAME_STEP = 5.0                    # and a framed door's stile and rail width
HANDLE_SIZE_STEP = 32.0             # one handle size longer or shorter (the 32 mm system)
STEPS = {"height": SHELF_STEP, "handle_offset": HANDLE_STEP, "inset": INSET_STEP, "frame": FRAME_STEP,
         "handle_spacing": HANDLE_SIZE_STEP, "box": 10.0,     # November 2026: a drawer box 10 mm lower or higher
         "thickness": 1.0}                                    # … and a board 1 mm thicker or thinner
HANDLE_KEYS = ("handle", "handle_align", "handle_offset", "handle_spacing", "handle_edge", "handle_end")
BOARD_KEYS = ("material", "band_long", "band_short", "grain")       # the board's thickness is on "Part", in sight
SAME_FOR_ALL = ("thickness",)       # one value typed for several boards at once (they need not have one now)
FITTING_PARTS = ("handle", "latch", "profile", "glass", "drilled", "holes")
TOLERANCE = 0.05                    # mm: native values closer than this to the rule are the rule


# ------------------------------------------------------------------------------------------------ data
@dataclass(frozen=True)
class Target:
    role: str                       # the editable role (a door for its frame parts, a front for its handle)
    focus: str = ""                 # "handle" when the handle itself was clicked


@dataclass(frozen=True)
class Setting:
    """One setting of the selected part(s), as the page shows it."""
    key: str
    label: str
    kind: str                       # flag | choice | length | int | text (as KeySpec)
    group: str                      # part (shelf/door actions) | handle | board
    unit: str = ""
    choices: tuple = ()             # (value, label) pairs common to every selected part
    value: Any = None               # the current value; None when the selected parts differ (various)
    rule: Any = None                # what the rule makes; None when it differs between the parts
    value_text: str = ""
    rule_text: str = ""
    various: bool = False
    changed: bool = False           # at least one selected part has an exception for it
    step: float | None = None       # the ▲/▼ step (32 mm pin row, 10 mm handle), None: no ▲/▼
    exact: bool = True              # an exact value can be typed (one part, or one value for all)
    minimum: float | None = None
    maximum: float | None = None
    anchor: float | None = None     # the allowed values are anchor + k·step_exact (shelves on pins)
    step_exact: float | None = None
    note: str = ""
    state: str = APPLIED            # the worst state of its exceptions: applied | orphan | blocked
    reason: str = ""
    upright: bool = False           # November 2026: the board's length stands up in the cabinet (its shape picture)


@dataclass(frozen=True)
class PartPage:
    """What "This part" shows for the selected part(s)."""
    roles: tuple[str, ...]
    kind: str                       # shelf | door | front | board | handle | mixed
    title: str
    hint: str
    focus: str = ""
    present: bool = True            # False: the part(s) are left out by an exception (only "back to the rule")
    settings: tuple[Setting, ...] = ()
    exceptions: tuple = ()          # services.overrides.ExceptionRow of these parts
    changed: bool = False
    names: tuple[str, ...] = ()     # the parts' names
    connections: tuple = ()         # October 2026: Connection rows of a single part (its connectors and holes)
    board: tuple = ()               # November 2026: (length, width, thickness) of a single part (the pictures)
    design: tuple = ()              # November 2026: a single front's Formniture design (``DesignInfo``), or ()
    bend: tuple = ()                # November 2026: a single side's bends (``BendInfo``), or ()
    # November 2026: the groups the material can also go on, (key, label, parts) — every door and drawer front, every
    # carcass board, the whole cabinet (``services.material_manager.groups_for``); () without a material setting.
    material_groups: tuple = ()

    def setting(self, key: str) -> Setting | None:
        return next((s for s in self.settings if s.key == key), None)


@dataclass(frozen=True)
class NativeEdit:
    """A difference between a Freeniture part in FreeCAD and what its cabinet's settings make.

    ``what``: position (``axis`` x/y/z, ``value`` = where it stands, ``rule`` = where the settings put it; for a
    handle ``value`` is how far it was moved), size (``axis``), material, rotation, missing (a handle deleted).
    ``sticky`` False: FreeCAD put the part back itself (expressions); only the attempt is known."""
    role: str
    what: str
    axis: str = ""
    value: Any = None
    rule: Any = None
    sticky: bool = True


@dataclass(frozen=True)
class Proposal:
    label: str
    changes: tuple                  # ((role, key, value), ...) for part_change, checked by services.overrides


@dataclass(frozen=True)
class Capture:
    """One native edit as the panel offers it: keep it as a part exception (a proposal) or explain why not."""
    role: str
    part: str
    text: str
    proposals: tuple[Proposal, ...] = ()
    reason: str = ""                # why it cannot be kept ("" when there is a proposal)
    sticky: bool = True
    edits: tuple[NativeEdit, ...] = field(default=(), compare=False)


# ------------------------------------------------------------------------------------------------ targets
def _kind(cabinet: Cabinet, role: str) -> str | None:
    """shelf | door | front | board, also for a part an exception has left out."""
    kind = ov.part_kind(cabinet, role)
    if kind is None and any(o.role == role for o in cabinet.overrides):
        kind = ov.part_kind(ov._without_own(cabinet, role), role)
    return kind


def target(cabinet: Cabinet, clicked: str) -> Target | None:
    """The part a clicked object stands for: ``shelf_02::drilled`` → shelf_02, ``door_1_stile_l`` → door_1,
    ``door_1_stile_r::handle`` → door_1 with the handle in focus, ``drawer_1_face::handle`` → that front."""
    role, _, part = clicked.partition("::")
    if role == "base" or (part and part not in FITTING_PARTS):
        return None                 # legs and feet follow the rules only
    frame = FRAME_ROLE.fullmatch(role)
    if frame:
        role = frame.group(1)
    if _kind(cabinet, role) is None:
        return None
    return Target(role, "handle" if part == "handle" else "")


# ------------------------------------------------------------------------------------------------ the page
def _number(value: float) -> str:
    return i18n.number(round(float(value), 1))


def value_text(item: Adjustable | Setting, value: Any) -> str:
    """A value in words: "568 mm", "+40 mm", "Hinges on the right", "2"."""
    if value is None:
        return tr("various")
    if item.kind == "choice":
        return next((label for choice, label in item.choices if choice == value), str(value))
    if item.kind == "flag":
        return tr("yes") if value else tr("no")
    if item.kind == "operations":
        count = len([part for part in str(value).split(";") if part.strip()])
        return tr("none") if not count else tr("{count} operations", count=count)
    if item.kind == "length":
        if item.key == "handle_offset":
            if not value:
                return tr("where the rule puts it")
            return f"{'+' if value > 0 else '−'}{_number(abs(value))} mm"
        return f"{_number(value)} mm"
    return str(value)


def _group(key: str) -> str:
    if key in ("connector", "flip_holes"):
        return "joints"             # October 2026: with the part's connectors and holes
    if key == "ops":
        return "machining"
    if key == "shape":
        return "shape"              # November 2026: corners, edges, an own outline
    return "handle" if key in HANDLE_KEYS else "board" if key in BOARD_KEYS else "part"


def _merged(items: list[Adjustable]) -> Setting:
    first = items[0]
    values = [item.current for item in items]
    rules = [item.rule for item in items]
    same = all(value == values[0] for value in values)
    same_rule = all(rule == rules[0] for rule in rules)
    choices = tuple(choice for choice in first.choices if all(choice in item.choices for item in items))
    states = [item.state for item in items]
    state = BLOCKED if BLOCKED in states else ORPHAN if ORPHAN in states else APPLIED
    reason = next((item.reason for item in items if item.reason), "")
    single = len(items) == 1
    value = values[0] if same else None
    rule = rules[0] if same_rule else None
    setting = Setting(first.key, first.label, first.kind, _group(first.key), first.unit, choices, value, rule,
                      various=not same, changed=any(item.changed for item in items),
                      step=STEPS.get(first.key) if all(item.current is not None for item in items) else None,
                      exact=single or first.kind != "length" or first.key in HANDLE_KEYS or first.key in SAME_FOR_ALL,
                      minimum=first.minimum if single or first.kind == "int" or first.key in SAME_FOR_ALL else None,
                      maximum=first.maximum if single or first.kind == "int" or first.key in SAME_FOR_ALL else None,
                      anchor=first.anchor if single else None, step_exact=first.step if single else None,
                      note=first.note if single else "", state=state, reason=reason,
                      upright=bool(first.extra.get("upright")) and all(item.extra.get("upright") for item in items))
    return _texts(setting)


def _texts(setting: Setting) -> Setting:
    from dataclasses import replace
    return replace(setting, value_text=value_text(setting, setting.value), rule_text=value_text(setting, setting.rule))


def _title(cabinet: Cabinet, roles: tuple[str, ...], kinds: list[str], focus: str) -> str:
    if len(roles) == 1:
        name = part_title(cabinet, roles[0])
        return tr("Handle · {part}", part=name) if focus == "handle" else name
    count = len(roles)
    if focus == "handle":
        return tr("{count} handles", count=count)
    kind = kinds[0] if len(set(kinds)) == 1 else "mixed"
    return {"shelf": tr("{count} shelves", count=count), "door": tr("{count} doors", count=count),
            "front": tr("{count} drawer fronts", count=count)}.get(kind, tr("{count} parts", count=count))


def _hint(kind: str, present: bool) -> str:
    if not present:
        return tr("This part is left out by a part exception. 'Back to the rule' brings it back.")
    return {
        "shelf": tr("▲ / ▼ move the shelf one hole of its pin row (32 mm). Type a height for an exact value."),
        "door": tr("Choose the opening side and the door style; each button changes the model at once."),
        "front": tr("Choose the handle and its position; each button changes the model at once."),
        "handle": tr("Align the handle, move it 10 mm at a time, give it a longer or shorter bar or another distance "
                     "from the edges; each button changes the model at once."),
        "board": tr("Choose the material, the edge bands and the grain of this board."),
        "mixed": tr("These parts are of different kinds: only what they have in common is shown."),
    }.get(kind, "")


def describe(cabinet: Cabinet, roles: Iterable[str], elevation: float = 0.0, focus: str = "") -> PartPage:
    """The page for these parts (several of one kind change together); a translated ValueError for a part that is
    not in the cabinet, also not by its rules."""
    roles = tuple(dict.fromkeys(roles))
    if not roles:
        raise ValueError(tr("Click a part of the cabinet first."))
    bought = [p for p in cabinet.parts() if p.role in roles and p.bought]
    if bought:                          # November 2026: a metal drawer side: bought with its runner, nothing to change
        runner = cabinet.runner_system
        hint = tr("A metal side of the {system} drawer box, bought with its runner: not cut, no holes. Its height, load "
                  "and colour are chosen on the Accessories step.", system=runner.title if runner else "")
        return PartPage(roles, "board", _title(cabinet, roles, ["board"] * len(roles), ""), hint, "", True, (), (),
                        False, tuple(part_title(cabinet, role) for role in roles), (), (), (), ())
    kinds = []
    offered: dict[str, dict[str, Adjustable]] = {}
    for role in roles:
        kind = _kind(cabinet, role)
        if kind is None:
            raise ValueError(tr("{part} is not in the cabinet now.", part=part_title(cabinet, role)))
        kinds.append(kind)
        offered[role] = {item.key: item for item in ov.adjustable(cabinet, role, elevation)}
    present = all(offered[role] for role in roles)
    if focus == "handle" and not all("handle" in offered[role] for role in roles):
        focus = ""
    keys = [key for key in offered[roles[0]] if all(key in offered[role] for role in roles)]
    if focus == "handle":
        keys = [key for key in keys if key in HANDLE_KEYS]
    settings = tuple(_merged([offered[role][key] for role in roles]) for key in keys)
    if len(roles) == 1 and present and focus != "handle":
        height = front_height_setting(cabinet, roles[0])
        if height is not None:          # November 2026: a drawer of the block: its own front height
            settings = (height,) + settings
    rows = tuple(row for row in ov.exceptions(cabinet, elevation) if row.role in roles)
    kind = "handle" if focus == "handle" else kinds[0] if len(set(kinds)) == 1 else "mixed"
    hint = _hint(kind, present)
    if kind == "door" and present and cabinet.sliding:             # October 2026: a sliding door
        leaf = next((leaf for leaf in cabinet.door_leaves() if leaf.role == roles[0]), None)
        if leaf is not None:
            hint = tr("A sliding door in the {channel} channel: the track sets its size and place (step 4 of the form: "
                      "the track system, the overlap, the pull). Choose its style here.",
                      channel=tr("front") if leaf.track == "front" else tr("rear"))
    joined = connections(cabinet, roles[0]) if len(roles) == 1 and present and focus != "handle" else ()
    board = next((p.cut_dimensions for p in cabinet.parts() if p.role == roles[0]), ()) if len(roles) == 1 else ()
    design = design_info(cabinet, roles[0]) if len(roles) == 1 and present and focus != "handle" else None
    bend = bend_info(cabinet, roles[0]) if len(roles) == 1 and present and focus != "handle" else None
    groups = ()
    if any(setting.key == "material" for setting in settings):
        from mobilya.services.material_manager import groups_for
        groups = groups_for(cabinet, roles)
    return PartPage(roles, kind, _title(cabinet, roles, kinds, focus), hint, focus, present,
                    settings, rows, bool(rows), tuple(part_title(cabinet, role) for role in roles), tuple(joined),
                    tuple(board), design or (), bend or (), groups)


@dataclass(frozen=True)
class BendInfo:
    """A board's bent edges as "This part" shows them (November 2026): ``words`` what is bent, ``edge`` the edge the
    cube window opens at; ``reason`` why this cabinet cannot be bent (then only that is said)."""
    role: str
    edge: str
    words: str = ""
    reason: str = ""


def bend_info(cabinet: Cabinet, role: str) -> "BendInfo | None":
    """What "This part" says about the bends of a side, the top or the bottom (None for another part)."""
    from mobilya.domain import bends as B
    if role not in ("left", "right", "top", "bottom"):
        return None
    reason = ""
    if cabinet.corner_type != "none" or cabinet.is_gap or cabinet.body != "carcass" or cabinet.sliding or \
            cabinet.has_niche or cabinet.unit_type != "cabinet":
        reason = tr("Bent edges are for a plain cabinet: not a corner unit, a gap, an appliance niche, sliding doors, "
                    "a table or a bed.")
    own = [b for b in B.bends_of(cabinet.bends) if b.bent == role]
    words = "; ".join(tr("{edge}: R{radius}", edge=B.edge_name(b.edge), radius=f"{b.radius:g}") for b in own)
    edges = [e for e in B.EDGES if role in B.boards_of(e)]
    return BendInfo(role, own[0].edge if own else edges[0], words, reason)


@dataclass(frozen=True)
class DesignInfo:
    """A front's Formniture design as "This part" shows it: ``text`` "" when it has none; ``reason`` why it is not
    milled now (it does not fit), or why the front cannot take one (``usable`` False: a framed door)."""
    role: str
    text: str = ""
    name: str = ""
    reason: str = ""
    usable: bool = True


def design_info(cabinet: Cabinet, role: str) -> "DesignInfo | None":
    """November 2026: what "This part" says about the Formniture design of a door or a drawer front (None: the part
    takes none)."""
    from mobilya.domain.cabinet import override_keys
    from mobilya.domain.formniture_link import KEY, design_name, fit
    if KEY not in override_keys(role):
        return None
    text = cabinet.overrides_by_role().get(role, {}).get(KEY, "")
    part = next((p for p in cabinet.parts() if p.role == role), None)
    if part is None:
        return DesignInfo(role, text, design_name(text) if text else "",
                          tr("A Formniture design goes on a flat door: make this door flat first."), False)
    try:
        fit(part, text or "design frame=0")
    except ValueError as exc:
        if not text:
            return DesignInfo(role, "", "", str(exc), False)
    reason = cabinet.blocked_exceptions().get((role, KEY), "")
    return DesignInfo(role, text, design_name(text) if text else "", reason, True)


# ------------------------------------------------------------------------------------------------ connectors and holes
# The holes that make a connector (the rest are the part's own: shelf pins, hinge cups, slides, handles …).
CONNECTOR_HOLES = {"cam_housing": "minifix", "cam_channel": "minifix", "cam_bolt": "minifix", "dowel_edge": "dowel",
                   "dowel_face": "dowel", "confirmat_through": "confirmat", "confirmat_pilot": "confirmat",
                   "pocket": "pocket", "angle_pilot": "angle", "own_connector": "own"}


@dataclass(frozen=True)
class Connection:
    """One line of "Connectors and holes": a kind of connector to one part, or holes of one purpose."""
    kind: str                       # connector | hole
    name: str                       # "Minifix + dowel", "Shelf pin" …
    count: int                      # connectors, or holes
    partner: str = ""               # the part it is joined to (connectors)
    detail: str = ""                # "Ø5 × 12 mm" (holes of one size)

    def text(self) -> str:
        if self.kind == "connector":
            return tr("{connector} × {count}, with the {part}", connector=self.name, count=self.count,
                      part=self.partner.lower() if self.partner else "?")
        return f"{self.name} × {self.count}" + (f" · {self.detail}" if self.detail else "")


def _joint_parts(joint: str) -> tuple[str, str]:
    """(jointed board, the board it meets) of a carcass joint id "<board>-<other>-<n>[d]"."""
    bits = joint.split("-")
    return (bits[0], bits[1]) if len(bits) >= 3 else ("", "")


def _size(hole: Any) -> str:
    depth = tr("through") if hole.through else tr("{depth} mm deep", depth=_number(hole.depth))
    return tr("Ø{diameter}, {depth}", diameter=_number(hole.diameter), depth=depth)


def connections(cabinet: Cabinet, role: str) -> list[Connection]:
    """The connectors a part takes part in (as the jointed board or the board met), counted by kind and partner, and
    its other holes counted by purpose and size."""
    from mobilya.domain.drilling import connector_name, drilling_plan
    plan = drilling_plan(cabinet)
    joints: dict[str, set[str]] = {}            # the joint (its dowel beside it too) → the kinds of its holes
    holes: dict[tuple[str, str], int] = {}
    for hole in plan.holes:
        family = CONNECTOR_HOLES.get(hole.purpose)
        if family is not None and hole.joint:
            joint = hole.joint.rstrip("d") if hole.joint.endswith("d") and hole.joint[-2:-1].isdigit() else hole.joint
            board, other = _joint_parts(joint)
            if role in (board, other):
                joints.setdefault(joint, set()).add(family)
            continue
        if hole.role == role:
            key = (hole.name, _size(hole))
            holes[key] = holes.get(key, 0) + 1
    counted: dict[tuple[str, str], int] = {}
    for joint, families in joints.items():
        family = "minifix" if "minifix" in families else sorted(families)[0]
        board, other = _joint_parts(joint)
        partner = other if board == role else board
        counted[(family, partner)] = counted.get((family, partner), 0) + 1
    rows = [Connection("connector", connector_name(family, cabinet), count, part_title(cabinet, partner))
            for (family, partner), count in sorted(counted.items(), key=lambda item: (item[0][0], item[0][1]))]
    rows += [Connection("hole", name, count, detail=size) for (name, size), count in sorted(holes.items())]
    return rows


@dataclass(frozen=True)
class HoleInfo:
    """The hole a click landed in, in words."""
    name: str                       # what it is: "Minifix housing", "Shelf pin" …
    size: str                       # "Ø15, 13.5 mm deep"
    face: str                       # the face it is drilled into
    joint: str = ""                 # "Bottom – Left side" for a connector's hole
    where: str = ""                 # its centre from the part's corner

    def lines(self) -> list[str]:
        found = [f"{self.name}: {self.size}", tr("Into the {face}", face=self.face.lower())]
        if self.joint:
            found.append(tr("Joint: {joint}", joint=self.joint))
        if self.where:
            found.append(self.where)
        return found


def cabinet_point(world: tuple[float, float, float], placement: dict[str, Any]) -> tuple[float, float, float]:
    """A point of the 3D view (mm) in the cabinet's own coordinates (its placement: x, y, z, rotation about Z)."""
    x, y, z = (float(world[i]) - float(placement.get(key, 0.0)) for i, key in enumerate("xyz"))
    angle = math.radians(-float(placement.get("rotation", 0.0)))
    return (x * math.cos(angle) - y * math.sin(angle), x * math.sin(angle) + y * math.cos(angle), z)


def hole_at(cabinet: Cabinet, role: str, point: tuple[float, float, float], reach: float = 1.5,
          elevation: float = 0.0) -> HoleInfo | None:
    """The hole of a part a point (in the cabinet's coordinates) lies in or on: the nearest one whose axis passes
    within its radius (+ ``reach``) and whose depth the point is in; None when the point is on no hole."""
    from mobilya.domain.drilling import connector_name, drilling_plan, face_name
    part = next((p for p in cabinet.parts() if p.role == role), None)
    if part is None:
        return None
    local = [point[i] - part.position[i] for i in range(3)]
    best, found = None, None
    for hole in drilling_plan(cabinet, elevation).holes:
        if hole.role != role or hole.angled:
            continue
        offset = [local[i] - hole.origin[i] for i in range(3)]
        along = sum(offset[i] * hole.direction[i] for i in range(3))
        if not -reach <= along <= hole.depth + reach:
            continue
        across = math.sqrt(max(0.0, sum(v * v for v in offset) - along * along))
        if across <= hole.diameter / 2 + reach and (best is None or across < best):
            best, found = across, hole
    if found is None:
        return None
    joint = ""
    if found.purpose in CONNECTOR_HOLES and found.joint:
        board, other = _joint_parts(found.joint.rstrip("d"))
        if board and other:
            kind = connector_name(cabinet.connector_of(board), cabinet)
            joint = f"{kind}: {part_title(cabinet, board)} – {part_title(cabinet, other)}"
    where = tr("Centre {x} / {y} / {z} mm from the part's corner (X / Y / Z)", x=_number(found.origin[0]),
               y=_number(found.origin[1]), z=_number(found.origin[2]))
    return HoleInfo(found.name, _size(found), face_name(cabinet, part, found.face), joint, where)


# ------------------------------------------------------------------------------------------------ click on a feature
@dataclass(frozen=True)
class HoleSpot:
    """A hole the rules drilled into a part, as a click found it: where it is on its face (u from the face's left
    edge, v from its bottom edge, as the drilling plan draws it) and whether the part changes it."""
    role: str
    purpose: str
    face: str
    origin: tuple                   # the rule's centre (part-local): what a change names
    diameter: float                 # as drilled now
    depth: float
    through: bool
    u: float
    v: float
    left: str                       # the names of the face's left and bottom edges ("Front edge")
    bottom: str
    rule_diameter: float
    rule_depth: float
    changed: bool = False           # the part changes this hole (its exception)
    info: Any = None                # HoleInfo


@dataclass(frozen=True)
class FeatureHit:
    """What a click on a part landed on: ``operation`` (``index`` in the part's own operations) or ``hole`` (a hole
    the rules drilled, ``spot``)."""
    kind: str
    index: int = -1
    spot: HoleSpot | None = None


def _in_box(local: list, low: tuple, high: tuple, reach: float) -> bool:
    return all(low[i] - reach <= local[i] <= high[i] + reach for i in range(3))


def _on_hole(local: list, origin: tuple, direction: tuple, diameter: float, depth: float,
             reach: float) -> float | None:
    """How far off its axis a point on a hole's wall or bottom is; None when it is not on the hole."""
    offset = [local[i] - origin[i] for i in range(3)]
    along = sum(offset[i] * direction[i] for i in range(3))
    if not -reach <= along <= depth + reach:
        return None
    across = math.sqrt(max(0.0, sum(v * v for v in offset) - along * along))
    return across if across <= diameter / 2 + reach else None


def _hole_changes(cabinet: Cabinet, role: str) -> list:
    from mobilya.domain.hole_changes import parse_changes
    text = cabinet.overrides_by_role().get(role, {}).get("holes")
    return list(parse_changes(text)) if text else []


def without_hole_changes(cabinet: Cabinet, role: str) -> Cabinet:
    """The cabinet without the hole changes of one part (the holes as the rules alone drill them)."""
    from dataclasses import replace as _replace
    kept = tuple(o for o in cabinet.overrides if not (o.role == role and o.key == "holes"))
    return _replace(cabinet, overrides=kept) if len(kept) != len(cabinet.overrides) else cabinet


def _rule_hole(cabinet: Cabinet, role: str, purpose: str, face: str, origin: tuple, elevation: float = 0.0):
    from mobilya.domain.drilling import drilling_plan
    plan = drilling_plan(without_hole_changes(cabinet, role), elevation)
    return next((h for h in plan.holes if h.role == role and h.purpose == purpose and h.face == face and
                 math.dist(h.origin, origin) <= 0.06), None)


def feature_at(cabinet: Cabinet, role: str, point: tuple[float, float, float], elevation: float = 0.0,
               reach: float = 0.6) -> FeatureHit | None:
    """The operation of the part's own or the rule's hole a point (cabinet coordinates, on the part's surface) lies
    on; None when it is on the plain board. Holes first (they are exact), then grooves, rabbets and profiles."""
    from mobilya.domain.drilling import drilling_plan, face_view
    from mobilya.domain.operations import geometry, parse_operations
    part = next((p for p in cabinet.parts() if p.role == role), None)
    if part is None:
        return None
    local = [point[i] - part.position[i] for i in range(3)]
    own = cabinet.overrides_by_role().get(role, {}).get("ops")
    operations = []
    if own and (role, "ops") not in cabinet.blocked_exceptions():
        operations = list(parse_operations(own))
    cuts = [(index, cut) for index, op in enumerate(operations)
            for cut in geometry(op, part.size, part.thickness_axis)]
    for index, cut in cuts:
        if cut.kind == "hole" and \
                _on_hole(local, cut.origin, cut.direction, cut.diameter, cut.depth, reach) is not None:
            return FeatureHit("operation", index)
    best, found = None, None
    for hole in drilling_plan(cabinet, elevation).holes:
        if hole.role != role or hole.angled or hole.purpose == "own_hole":
            continue
        across = _on_hole(local, hole.origin, hole.direction, hole.diameter, hole.depth, reach)
        if across is not None and (best is None or across < best):
            best, found = across, hole
    if found is not None:
        change = next((c for c in _hole_changes(cabinet, role) if not c.off and c.purpose == found.purpose and
                       c.face == found.face and math.dist(c.to or c.origin, found.origin) <= 0.06), None)
        rule_origin = change.origin if change is not None else found.origin
        rule = _rule_hole(cabinet, role, found.purpose, found.face, rule_origin, elevation) or found
        view = face_view(cabinet, part, found.face, [found])
        u, v, _ = view.points[0]
        return FeatureHit("hole", spot=HoleSpot(
            role, found.purpose, found.face, tuple(rule_origin), found.diameter, found.depth, found.through,
            round(u, 1), round(v, 1), view.edges["left"], view.edges["bottom"], rule.diameter, rule.depth,
            change is not None, hole_at(cabinet, role, point, reach, elevation)))
    for index, cut in cuts:
        if cut.kind != "hole" and _in_box(local, cut.low, cut.high, reach):
            return FeatureHit("operation", index)
    return None


def hole_change(cabinet: Cabinet, spot: HoleSpot, off: bool = False, diameter: float | None = None,
                depth: float | None = None, u: float | None = None, v: float | None = None,
                elevation: float = 0.0) -> list[tuple[str, str, Any]]:
    """The change list that changes (or leaves out, ``off``) one rule hole of a part: its diameter, depth and place
    on its face (u, v as in ``HoleSpot``). The part's changes of holes the rules no longer make are dropped."""
    from mobilya.domain.drilling import AXIS_INDEX, drilling_plan, face_view
    from mobilya.domain.hole_changes import HoleChange, apply, changes_text, without
    part = next((p for p in cabinet.parts() if p.role == spot.role), None)
    if part is None:
        raise ValueError(tr("{part} is not in the cabinet now.", part=part_title(cabinet, spot.role)))
    rule = _rule_hole(cabinet, spot.role, spot.purpose, spot.face, spot.origin, elevation)
    if rule is None:
        raise ValueError(tr("This hole is no longer made by the rules; click it again."))
    current = _hole_changes(cabinet, spot.role)
    plan = drilling_plan(without_hole_changes(cabinet, spot.role), elevation)
    _, unmatched = apply(plan.holes, {spot.role: current}, {p.role: p for p in cabinet.parts()})
    kept = [c for c in without(current, rule) if c not in unmatched.get(spot.role, [])]
    if off:
        change = HoleChange(spot.purpose, spot.face, tuple(rule.origin), off=True)
    else:
        to: tuple = ()
        if u is not None or v is not None:
            view = face_view(cabinet, part, spot.face, [rule])
            u_index, v_index = AXIS_INDEX[view.u_axis], AXIS_INDEX[view.v_axis]
            origin = list(rule.origin)
            if u is not None:
                origin[u_index] = round(view.width - u if view.flip_u else u, 2)
            if v is not None:
                origin[v_index] = round(v, 2)
            to = tuple(origin) if math.dist(origin, rule.origin) > 0.06 else ()
        new_diameter = diameter if diameter is not None and abs(diameter - rule.diameter) > 0.01 else 0.0
        new_depth = depth if depth is not None and abs(depth - rule.depth) > 0.01 else 0.0
        if not (to or new_diameter or new_depth):
            return [(spot.role, "holes", changes_text(kept) or None)]
        change = HoleChange(spot.purpose, spot.face, tuple(rule.origin), diameter=new_diameter, depth=new_depth,
                            to=to)
    return [(spot.role, "holes", changes_text(kept + [change]))]


def hole_reset(cabinet: Cabinet, spot: HoleSpot) -> list[tuple[str, str, Any]]:
    """The change list that puts one rule hole of a part back as the rules drill it."""
    from mobilya.domain.drilling import Hole
    from mobilya.domain.hole_changes import changes_text, without
    rule = Hole(spot.role, spot.purpose, spot.face, spot.origin, (0.0, 0.0, 0.0), spot.rule_diameter,
                spot.rule_depth)
    return [(spot.role, "holes", changes_text(without(_hole_changes(cabinet, spot.role), rule)) or None)]


# ------------------------------------------------------------------------------------------------ the clicked place
@dataclass(frozen=True)
class BoardSpot:
    """Where a click landed on a plain part, in the board's own terms (``domain.operations``): the large face and the
    edge nearest to it (a click on an edge face: that edge, and the large face nearer the point), the distance from
    that edge (``at``), the place along it (``along``) and, on an edge face, the height from face A (``across``)."""
    role: str
    face: str                       # A | B
    edge: str                       # L1 | L2 | S1 | S2
    at: float
    along: float
    on_edge: bool = False
    across: float = 0.0


def board_spot(cabinet: Cabinet, role: str, point: tuple[float, float, float]) -> BoardSpot | None:
    """November 2026: the face and the edge a click (cabinet coordinates, on the part's surface) chose."""
    from mobilya.domain.operations import board_axes
    part = next((p for p in cabinet.parts() if p.role == role), None)
    if part is None:
        return None
    local = [point[i] - part.position[i] for i in range(3)]
    t, length, width = board_axes(part.size, part.thickness_axis)
    edges = {"L1": local[width], "L2": part.size[width] - local[width],
             "S1": local[length], "S2": part.size[length] - local[length]}
    faces = {"A": local[t], "B": part.size[t] - local[t]}
    along = {"L1": local[length], "L2": local[length], "S1": local[width], "S2": local[width]}
    nearest_face = min(faces, key=faces.get)
    nearest_edge = min(edges, key=edges.get)
    on_edge = edges[nearest_edge] < faces[nearest_face] - 1e-6
    face = ("A" if local[t] <= part.size[t] / 2 else "B") if on_edge else nearest_face
    return BoardSpot(role, face, nearest_edge, round(max(0.0, edges[nearest_edge]), 1),
                     round(min(max(along[nearest_edge], 0.0), part.size[length if nearest_edge[0] == "L" else width]), 1),
                     on_edge, round(min(max(local[t], 0.0), part.size[t]), 1))


# ------------------------------------------------------------------------------------------------ copy and paste
@dataclass(frozen=True)
class CopiedOperation:
    """An operation copied from a part with what its face and edge mean, so it lands on another part the same way:
    the front edge stays the front edge, the outer face the outer face (also on a mirrored part, the right side)."""
    text: str                       # in the source board's terms
    face: str                       # the cabinet face of its face ("X-"); a hole into an edge: of that edge
    interior: bool | None           # its large face looks into the cabinet (True), out of it (False), neither (None)
    edge: str                       # the cabinet face of its reference edge ("Y-")
    source: str = ""                # the part it came from, in words
    words: str = ""                 # the operation in the source's words


def copy_operations(cabinet: Cabinet, role: str, text: str) -> tuple[CopiedOperation, ...]:
    """The operations of a part (their text) ready to be put on other parts (``paste_text``)."""
    from mobilya.domain.cabinet_exceptions import operation_names
    from mobilya.domain.drilling import _faces_interior
    from mobilya.domain.operations import FACES, describe, face_code, parse_operations
    part = next((p for p in cabinet.parts() if p.role == role), None)
    if part is None:
        raise ValueError(tr("{part} is not in the cabinet now.", part=part_title(cabinet, role)))
    names = dict(operation_names(cabinet, role))
    result = []
    for op in parse_operations(text):
        face = face_code(part.size, part.thickness_axis, op.face)
        interior = _faces_interior(cabinet, part, face) if op.face in FACES else None
        result.append(CopiedOperation(op.text(), face, interior,
                                      face_code(part.size, part.thickness_axis, op.edge),
                                      part_title(cabinet, role), describe(op, names)))
    return tuple(result)


def paste_text(cabinet: Cabinet, role: str, copied: Iterable[CopiedOperation]) -> str:
    """The part's operations with the copied ones added (the same operation is not added twice): each face and edge
    mapped by its meaning (inner/outer, then the cabinet's direction), else kept as the board's own code."""
    from dataclasses import replace as _replace
    from mobilya.domain.drilling import _faces_interior
    from mobilya.domain.operations import EDGES, FACES, face_code, operations_text, parse_operations
    from mobilya.services.operation_templates import combined
    part = next((p for p in cabinet.parts() if p.role == role), None)
    if part is None:
        raise ValueError(tr("{part} is not in the cabinet now.", part=part_title(cabinet, role)))
    codes = {code: face_code(part.size, part.thickness_axis, code) for code in FACES + EDGES}
    by_face = {value: code for code, value in codes.items()}
    mapped = []
    for item in copied:
        op = parse_operations(item.text)[0]
        values = {}
        if op.face in FACES:
            sides = {code: _faces_interior(cabinet, part, codes[code]) for code in FACES}
            if item.interior is not None and None not in sides.values():
                values["face"] = next(code for code in FACES if sides[code] == item.interior)
            elif by_face.get(item.face) in FACES:
                values["face"] = by_face[item.face]
        elif by_face.get(item.face) in EDGES:           # a hole into an edge
            values["face"] = by_face[item.face]
        if by_face.get(item.edge) in EDGES:
            values["edge"] = by_face[item.edge]
        mapped.append(_replace(op, **values))
    current = cabinet.overrides_by_role().get(role, {}).get("ops", "")
    return combined(current, operations_text(mapped))

# ------------------------------------------------------------------------------------------------ drawer heights
FRONT_HEIGHT_STEP = 10.0


def block_drawer_index(cabinet: Cabinet, role: str) -> int | None:
    """The place (0 = the lowest) of a drawer of the block by its front's role; None for any other part."""
    if not (role.startswith("drawer_") and role.endswith("_face")) or cabinet.gap_of(role) is not None:
        return None
    for bay in cabinet.drawer_bay_indices():
        for k in range(cabinet.drawer_count):
            if f"{cabinet.drawer_identity(bay, k)[1]}_face" == role:
                return k
    return None


def front_height_setting(cabinet: Cabinet, role: str) -> Setting | None:
    """November 2026: "Front height" of a drawer of the block (the drawer above, or below for the top one, takes the
    difference: the block keeps its height). A setting of the cabinet (``drawer_heights``), not a part exception."""
    from dataclasses import replace as _replace
    from mobilya.domain.cabinet import MIN_DRAWER_FRONT
    k = block_drawer_index(cabinet, role)
    if k is None or cabinet.drawer_count < 2:
        return None
    pitches = cabinet.drawer_pitches()
    rule = _replace(cabinet, drawer_heights=()).drawer_pitches()[k]
    neighbour = k + 1 if k + 1 < len(pitches) else k - 1
    top = pitches[k] + pitches[neighbour] - MIN_DRAWER_FRONT
    note = tr("The drawer above takes the difference; the drawers keep their total height.") if neighbour > k else         tr("The drawer below takes the difference; the drawers keep their total height.")
    return Setting("front_height", tr("Front height"), "length", "part", unit="mm", value=round(pitches[k], 1),
                   rule=round(rule, 1), value_text=f"{_number(pitches[k])} mm", rule_text=f"{_number(rule)} mm",
                   changed=False, step=FRONT_HEIGHT_STEP, exact=True, minimum=MIN_DRAWER_FRONT,
                   maximum=round(top, 1), note=note + " " + tr("In the form (step 5) every drawer's height is set "
                                                               "at once; 'Split equally' makes them equal again."))


def front_height_spec(cabinet: Cabinet, role: str, value: float) -> Cabinet:
    """The cabinet with one drawer of the block ``value`` mm high (its front pitch): the drawer above (below for the
    top one) takes the difference. A translated ValueError when a drawer would get too low."""
    from dataclasses import replace as _replace
    from mobilya.domain.cabinet import MIN_DRAWER_FRONT
    k = block_drawer_index(cabinet, role)
    if k is None:
        raise ValueError(tr("{part} is not a drawer of the drawer block.", part=part_title(cabinet, role)))
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(tr("A drawer height is a length in mm (0 = the common share)."))
    pitches = cabinet.drawer_pitches()
    if len(pitches) < 2:
        raise ValueError(tr("A single drawer is as high as its block; change the drawer height in the form."))
    neighbour = k + 1 if k + 1 < len(pitches) else k - 1
    value = round(float(value), 1)
    rest = round(pitches[k] + pitches[neighbour] - value, 1)
    if value < MIN_DRAWER_FRONT - 1e-6 or rest < MIN_DRAWER_FRONT - 1e-6:
        raise ValueError(tr("{value} mm cannot be set: this drawer and the one next to it are {total} mm together and "
                            "each needs at least {minimum} mm.", value=_number(value),
                            total=_number(pitches[k] + pitches[neighbour]), minimum=_number(MIN_DRAWER_FRONT)))
    heights = [round(h, 1) for h in pitches]
    heights[k], heights[neighbour] = value, rest
    if cabinet.auto_drawers:            # a whole front of drawers: the neighbour takes what the others leave
        heights[neighbour] = 0
    heights = [int(h) if float(h).is_integer() else h for h in heights]
    return _replace(cabinet, drawer_heights=tuple(heights))


# ------------------------------------------------------------------------------------------------ actions
def step_changes(cabinet: Cabinet, roles: Iterable[str], key: str, direction: int, elevation: float = 0.0,
                 count: int = 1) -> list[tuple[str, str, Any]]:
    """The ▲/▼ buttons: every selected shelf one pin row (32 mm) or every handle 10 mm up (+) or down (−)."""
    if key not in STEPS:
        raise ValueError(tr("{key} has no up and down steps.", key=key))
    if direction not in (-1, 1) or isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= 50:
        raise ValueError(tr("A step goes up (+1) or down (−1), 1 to 50 times."))
    changes = []
    for role in dict.fromkeys(roles):
        item = next((a for a in ov.adjustable(cabinet, role, elevation) if a.key == key), None)
        if item is None:
            raise ValueError(tr("{part}: {key} cannot be changed for this part.", part=part_title(cabinet, role),
                                key=ov.key_text(key)))
        if key in HANDLE_KEYS and next((a.current for a in ov.adjustable(cabinet, role, elevation)
                                        if a.key == "handle"), None) == "none":
            raise ValueError(tr("{part} has no handle; choose a bar handle or a knob first.",
                                part=part_title(cabinet, role)))
        new = round(float(item.current) + direction * count * STEPS[key], 1)
        changes.append((role, key, int(new) if new.is_integer() else new))
    return changes


def handle_roles(cabinet: Cabinet, elevation: float = 0.0) -> list[str]:
    """The doors and drawer fronts of a cabinet that have a handle which moves up and down (for 'every handle')."""
    roles = [leaf.role for leaf in cabinet.door_leaves()] + [p.role for p in cabinet.parts() if FRONT_ROLE.fullmatch(p.role)]
    found = []
    for role in roles:
        items = {a.key: a for a in ov.adjustable(cabinet, role, elevation)}
        if "handle_offset" in items and items["handle"].current != "none":
            found.append(role)
    return found


def set_changes(roles: Iterable[str], key: str, value: Any) -> list[tuple[str, str, Any]]:
    """One value for every selected part (the segmented buttons, the material, an exact value)."""
    return [(role, key, value) for role in dict.fromkeys(roles)]


def reset_changes(cabinet: Cabinet, roles: Iterable[str], key: str | None = None,
                  elevation: float = 0.0) -> tuple[list[tuple[str, str, None]], str]:
    """"Back to the rule" for these parts (every exception, or one setting) and the name of its Undo step."""
    roles = set(roles)
    rows = [row for row in ov.exceptions(cabinet, elevation) if row.role in roles and
            (key is None or row.key == key or (key == "height" and row.key == "rows"))]
    title = "Remove part exception" if rows and all(row.state == ORPHAN for row in rows) else "Reset part to the rule"
    return [(row.role, row.key, None) for row in rows], title


# ------------------------------------------------------------------------------------------------ native edits
def _checked(cabinet: Cabinet, label: str, changes: list, elevation: float) -> tuple[Proposal | None, str]:
    try:
        changed = ov.change(cabinet, changes, elevation)
    except ValueError as exc:
        return None, str(exc)
    if changed == cabinet:
        return None, ""
    return Proposal(label, tuple(changes)), ""


def _host(role: str) -> str:
    frame = FRAME_ROLE.fullmatch(role)
    return frame.group(1) if frame else role


def _shelf_move(cabinet: Cabinet, role: str, z: float, elevation: float) -> tuple[list[Proposal], str]:
    item = next((a for a in ov.adjustable(cabinet, role, elevation) if a.key == "height"), None)
    if item is None:
        return [], tr("This shelf cannot be moved by a part exception.")
    proposals, reasons = [], []
    if cabinet.shelf_fixed(role):
        found, reason = _checked(cabinet, tr("Keep it at {height} mm", height=_number(z)),
                                 [(role, "height", round(z, 1))], elevation)
        return ([found] if found else []), reason
    anchor = item.anchor if item.anchor is not None else item.current
    rows = (z - anchor) / SHELF_STEP
    if abs(rows - round(rows)) * SHELF_STEP <= 0.1:
        candidates = [(tr("Keep it there, on its pin row ({height} mm)", height=_number(anchor + round(rows) * 32)),
                       [(role, "height", round(anchor + round(rows) * SHELF_STEP, 1))])]
    else:
        nearest = anchor + round(rows) * SHELF_STEP
        candidates = [(tr("Put it on the nearest pin hole ({height} mm)", height=_number(nearest)),
                       [(role, "height", round(nearest, 1))]),
                      (tr("Fix it at {height} mm (jointed, without pins)", height=_number(z)),
                       [(role, "support", "fixed"), (role, "height", round(z, 1))])]
    for label, changes in candidates:
        found, reason = _checked(cabinet, label, changes, elevation)
        if found:
            proposals.append(found)
        elif reason:
            reasons.append(reason)
    return proposals, "" if proposals else (reasons[0] if reasons else "")


def _handle_move(cabinet: Cabinet, host: str, distance: float, elevation: float) -> tuple[list[Proposal], str]:
    item = next((a for a in ov.adjustable(cabinet, host, elevation) if a.key == "handle_offset"), None)
    if item is None or item.current is None:
        return [], tr("This handle cannot be moved by a part exception.")
    offset = round(float(item.current) + distance, 1)
    label = tr("Keep the handle {distance} mm higher", distance=_number(distance)) if distance > 0 else \
        tr("Keep the handle {distance} mm lower", distance=_number(-distance))
    found, reason = _checked(cabinet, label, [(host, "handle_offset", offset)], elevation)
    return ([found] if found else []), reason


def capture(cabinet: Cabinet, edits: Iterable[NativeEdit | dict], elevation: float = 0.0) -> list[Capture]:
    """How native FreeCAD edits of the cabinet's parts can be kept as part exceptions (checked proposals), or why
    not; one entry per changed part. Without edits: an empty list."""
    grouped: dict[str, list[NativeEdit]] = {}
    for edit in edits:
        edit = edit if isinstance(edit, NativeEdit) else NativeEdit(**edit)
        grouped.setdefault(edit.role, []).append(edit)
    parts = {p.role: p for p in cabinet.parts()}
    result = []
    for role, items in grouped.items():
        base, _, fitting = role.partition("::")
        name = part_title(cabinet, _host(base)) if fitting else (parts[role].display_name if role in parts
                                                                 else part_title(cabinet, role))
        sticky = any(edit.sticky for edit in items)
        moved = {edit.axis: edit for edit in items if edit.what == "position"}
        other = [edit for edit in items if edit.what not in ("position", "material", "missing")]
        proposals: list[Proposal] = []
        reason = ""
        if fitting == "handle":
            host = _host(base)
            if any(edit.what == "missing" for edit in items):
                text = tr("The handle of {part} was deleted in FreeCAD.", part=name)
                found, reason = _checked(cabinet, tr("No handle on this front"), [(host, "handle", "none")], elevation)
                proposals = [found] if found else []
            elif moved and set(moved) == {"z"} and not other:
                distance = float(moved["z"].value)
                text = tr("The handle of {part} was moved {distance} mm {direction} in FreeCAD.", part=name,
                          distance=_number(abs(distance)), direction=tr("up") if distance > 0 else tr("down"))
                proposals, reason = _handle_move(cabinet, host, distance, elevation)
            else:
                text = tr("The handle of {part} was moved or turned in FreeCAD.", part=name)
                reason = tr("A handle can only be moved up or down on its front as a part setting.")
        elif role not in parts:
            continue                    # a fitting other than a handle: the next rebuild makes it again
        else:
            texts = []
            material = next((edit for edit in items if edit.what == "material"), None)
            if "z" in moved:
                texts.append(tr("{part} stands at {value} mm in the 3D model; by its settings it belongs at {rule} mm.",
                                part=name, value=_number(moved["z"].value), rule=_number(moved["z"].rule)))
            for axis in sorted(set(moved) - {"z"}):
                texts.append(tr("{part} was moved {direction} in FreeCAD ({value} mm instead of {rule} mm).", part=name,
                                direction=tr("sideways") if axis == "x" else tr("in depth"),
                                value=_number(moved[axis].value), rule=_number(moved[axis].rule)))
            if material is not None:
                texts.append(tr("{part} has the material {material} in FreeCAD; by its settings it is {rule}.",
                                part=name, material=material.value, rule=material.rule))
            for edit in other:
                texts.append(tr("{part} was resized in FreeCAD ({axis}: {value} mm instead of {rule} mm).", part=name,
                                axis=edit.axis.upper(), value=_number(edit.value), rule=_number(edit.rule))
                             if edit.what == "size" else tr("{part} was turned in FreeCAD.", part=name))
            text = " ".join(texts)
            kind = ov.part_kind(cabinet, role)
            keepable_move = not moved or (set(moved) == {"z"} and kind == "shelf")
            if other or not keepable_move:
                reason = tr("Freeniture cannot keep this as a part setting (only a shelf's height, a handle's height and "
                            "a board's material can be kept).")
            else:
                changes, labels = [], []
                if material is not None:
                    changes.append((role, "material", str(material.value).strip()))
                    labels.append(tr("Keep {material} as its material",
                                     material=material_label(str(material.value).strip())))
                if moved:
                    shelf, reason = _shelf_move(cabinet, role, float(moved["z"].value), elevation)
                    if not shelf:
                        changes = []
                    for item in shelf:
                        found, why = _checked(cabinet, " · ".join(labels + [item.label]),
                                              changes + list(item.changes), elevation)
                        if found:
                            proposals.append(found)
                        else:
                            reason = reason or why
                elif changes:
                    found, reason = _checked(cabinet, labels[0], changes, elevation)
                    proposals = [found] if found else []
        if proposals:
            reason = ""
        elif not reason:
            reason = tr("Nothing to keep: it is as the settings make it.")
        result.append(Capture(_host(base) if fitting else role, name, text, tuple(proposals), reason, sticky,
                              tuple(items)))
    return result


def rounded(value: float) -> float:
    """Native coordinates in tenths of a mm (what the page shows and the exceptions store)."""
    value = round(float(value), 1)
    return 0.0 if math.isclose(value, 0.0, abs_tol=1e-9) else value
