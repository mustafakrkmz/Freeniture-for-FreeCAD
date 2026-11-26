"""A relation (October 2026): one face of a bound board laid in the plane of a reference face. Pure Python.

**Bind a face → the board's face → the reference face.** ``board_face`` names the clicked face of the board
(``a1`` … ``t2``, from the solution's faces and the world direction it looks to); ``relate`` gives the bound part with
that face in the reference plane (with a gap, 0 by default) and every other face where it was:

- an **edge** (``a1``, ``a2``, ``b1``, ``b2``) becomes the first or the second face of its direction: the board
  stretches or shrinks to it; a size measured from the first face stays on the side the board is on now;
- a **large face** (``t1``, ``t2``) becomes the placing face of a single board, which stays on the side it is on now
  (beyond or before the plane); copies along the thickness are refused (their faces are the copies' business).

A large face's reference must be parallel to it: **against** it (looking at it, as a shelf on a bottom) or **flush**
with it (looking the same way, as a front edge with the cabinet's front); to tilt a board, turn its placing face
(``FaceRef.turn``). November 2026: an edge may also be bound to a face **at an angle** (up to ``MAX_EDGE_ANGLE``): the
end is cut along it (stage BP4). A board is never bound to itself; a circle of bound parts is refused by the solver
when the part is applied.

**The face card** (November 2026): ``bindings`` lists the six faces of a board in the workshop's words, each with what
holds it (a face and a gap, a fixed size from the other end, the thickness); ``release`` frees an end (it keeps its
size, measured from the other end), ``set_value`` changes the gap of a bound face, the size of a free end or the
thickness, ``turn`` turns the face a board face is bound to about one of its edges.
"""
from dataclasses import dataclass, replace
import math

from mobilya.i18n import tr
from .geometry import side_axis
from .scene import Scene, plane_box
from .spec import Anchor, BoundPart, FaceRef, Layout, Span

PARALLEL = 1e-6           # 1 - |cos| under which two faces are parallel
MAX_EDGE_ANGLE = 75.0     # degrees: an end of a board is cut along a face at most this far from square to it
EDGES = ("a1", "a2", "b1", "b2")
LARGE = ("t1", "t2")
SLOT_OF = {"t1": "start", "a1": "a1", "a2": "a2", "b1": "b1", "b2": "b2"}     # board face -> the slot binding it


def _dot(u, v) -> float:
    return sum(a * b for a, b in zip(u, v))


def face_normal(box, side: str) -> tuple[float, float, float]:
    """The world direction a face of a scene box looks to (into the opening for a cavity)."""
    sign = box.normal_sign(side)
    return tuple(sign * v for v in box.frame.axis(side_axis(side)))


def reference_normal(scene: Scene, ref: FaceRef) -> tuple[float, float, float]:
    """The world direction a reference face looks to (ValueError with the reason when it is not there)."""
    if ref.is_plane:
        box, side = plane_box(ref)
        return face_normal(box, side)
    found = scene.resolve(ref)
    if isinstance(found, str):
        raise ValueError(found)
    return face_normal(found.box, found.side)


def board_face(solution, normal: tuple[float, float, float]) -> str:
    """The face of the solved board (``a1`` … ``t2``) that looks to ``normal`` (world); "" when none does."""
    if solution is None or not solution.faces or solution.host is None:
        return ""
    frame = solution.host.frame
    for name, (axis, sign) in solution.faces.items():
        if _dot(tuple(sign * v for v in frame.axis(axis)), normal) > 1.0 - PARALLEL:
            return name
    return ""


def _swap_large(spec: BoundPart) -> BoundPart:
    """t1 and t2 change places: the good face and the joint rules of the two large faces follow the board."""
    other = {"t1": "t2", "t2": "t1"}
    reference = other.get(spec.reference, spec.reference)
    joints = spec.joints
    if joints is not None and joints.faces:
        joints = replace(joints, faces=tuple((other.get(face, face), rule) for face, rule in joints.faces))
    return replace(spec, reference=reference, joints=joints)


def relate(spec: BoundPart, face: str, ref: FaceRef, face_n: tuple, ref_n: tuple, owner: str = "",
           gap: float = 0.0) -> BoundPart:
    """The bound part with its ``face`` (looking to ``face_n``) in the plane of ``ref`` (looking to ``ref_n``), ``gap``
    mm from it."""
    if face not in EDGES + LARGE:
        raise ValueError(tr("Pick a face of the board first."))
    if not ref.is_plane and owner and ref.object == owner:
        raise ValueError(tr("A board cannot be bound to its own faces: pick a face of another part."))
    cos = _dot(face_n, ref_n)
    if 1.0 - abs(cos) > PARALLEL:
        if face in LARGE:
            raise ValueError(tr("The reference face is not parallel to the board's face: pick a face in the same "
                                "plane (against the board or flush with it)."))
        if abs(cos) < math.cos(math.radians(MAX_EDGE_ANGLE)) - 1e-9:
            raise ValueError(tr("The reference face stands at more than {angle}° to this end of the board: pick a "
                                "face across it.", angle=f"{MAX_EDGE_ANGLE:g}"))
    against = cos < 0            # the board lies on the side the reference face looks to
    anchor = Anchor(ref, gap)
    if face in EDGES:
        name = face[0]
        span = spec.a if name == "a" else spec.b
        if face.endswith("1"):
            if span.second is not None:
                if span.second.face == ref:
                    raise ValueError(tr("This face already holds the other end of the board."))
                new = Span(anchor, span.second)
            elif span.sense == "point":
                new = replace(span, first=anchor)
            else:
                new = Span(anchor, None, span.size, "out" if against else "in")
        else:
            if span.sense == "point":
                raise ValueError(tr("This side of the board runs to a point: bind its first face instead."))
            if span.first.face == ref:
                raise ValueError(tr("This face already holds the other end of the board."))
            new = Span(span.first, anchor)
        return replace(spec, a=new) if name == "a" else replace(spec, b=new)
    layout = spec.layout
    if layout.count > 1:
        raise ValueError(tr("This part is {count} copies along its thickness: bind one of its edges, or place it in "
                            "the form.", count=layout.count))
    align = "above" if against else "below"        # above: t1 in the plane; below: t2 in it
    new = replace(spec, layout=Layout("face", anchor, None, align, 1))
    on_plane = "t1" if align == "above" else "t2"
    return new if on_plane == face else _swap_large(new)


# ---------------------------------------------------------------------------------------------- the face card
STATES = ("bound", "free", "point", "thickness", "copies")


@dataclass(frozen=True)
class FaceBinding:
    """One face of the board on the face card: what holds it and the number that can be typed for it."""
    face: str                       # a1 … t2
    word: str                       # the face in the workshop's words ("left end", "bottom face")
    state: str                      # STATES
    ref: FaceRef | None = None      # the face it is bound to (bound, copies)
    label: str = ""                 # what holds it, readable ("Dolap 1 ▸ Sol Yan ▸ iç yüz")
    value: float = 0.0              # its gap (bound), its size (free) or the thickness
    kind: str = ""                  # "gap" | "size" | "thickness" | "" (nothing to type)
    against: bool | None = None     # bound: lying against the face (True) or flush with it (False)
    full: str = ""                  # the whole text when ``label`` is shortened (its object left out)

    @property
    def bound(self) -> bool:
        return self.state in ("bound", "copies")


def world_normal(solution, face: str) -> tuple[float, float, float] | None:
    """The world direction a face of the solved board looks to (None when the board is not solved)."""
    if solution is None or face not in solution.faces or solution.host is None:
        return None
    axis, sign = solution.faces[face]
    return tuple(sign * v for v in solution.host.frame.axis(axis))


def _against(scene: Scene | None, solution, face: str, ref: FaceRef) -> bool | None:
    normal = world_normal(solution, face)
    if scene is None or normal is None:
        return None
    try:
        return _dot(normal, reference_normal(scene, ref)) < 0
    except ValueError:
        return None


def _words(solution) -> dict[str, str]:
    from .joints import face_words          # the joint planner names the faces the way the workshop says them
    if solution is None or not solution.faces:
        return {face: face for face in EDGES + LARGE}
    return face_words(solution)


def short(label: str) -> str:
    """A face's name without its object ("Dolap 1 ▸ Sol Yan ▸ iç yüz" → "Sol Yan ▸ iç yüz")."""
    bits = label.split(" ▸ ")
    return " ▸ ".join(bits[1:]) if len(bits) > 2 else label


def bindings(spec: BoundPart, solution=None, scene: Scene | None = None) -> list[FaceBinding]:
    """The six faces of the board (t1, t2, a1, a2, b1, b2) with what holds each one (``label`` short, ``full`` the
    whole name)."""
    words = _words(solution)
    labels = dict(solution.labels) if solution is not None else {}

    def label(slot: str, ref: FaceRef) -> str:
        return labels.get(slot) or (scene.label(ref) if scene is not None else ref.text())

    def bound(face: str, slot: str, anchor: Anchor) -> FaceBinding:
        whole = label(slot, anchor.face)
        return FaceBinding(face, words[face], "bound", anchor.face, short(whole), anchor.gap, "gap",
                           _against(scene, solution, face, anchor.face), whole)
    layout = spec.layout
    start = layout.start
    if layout.mode == "face":
        rows = [bound("t1", "start", start)]
    else:
        first = label("start", start.face)
        if layout.end is not None:
            last = label("end", layout.end.face)
            text, whole = (tr("{count} copies: {start} ↔ {end}", count=layout.count, start=s, end=e)
                           for s, e in ((short(first), short(last)), (first, last)))
        else:
            text, whole = (tr("{count} copies from {start}", count=layout.count, start=s)
                           for s in (short(first), first))
        rows = [FaceBinding("t1", words["t1"], "copies", start.face, text, start.gap, "gap", None, whole)]
    rows.append(FaceBinding("t2", words["t2"], "thickness", None, tr("the board's thickness"), spec.thickness,
                            "thickness"))
    for name, span in (("a", spec.a), ("b", spec.b)):
        first, second = f"{name}1", f"{name}2"
        rows.append(bound(first, first, span.first))
        if span.second is not None:
            rows.append(bound(second, second, span.second))
        elif span.sense == "point":
            rows.append(FaceBinding(second, words[second], "point", None,
                                    tr("up to the point where the other faces meet")))
        else:
            rows.append(FaceBinding(second, words[second], "free", None,
                                    tr("free: {size} mm from the other end", size=f"{span.size:g}"), span.size,
                                    "size"))
    return rows


def _swapped(spec: BoundPart, name: str) -> BoundPart:
    """The two ends of direction ``name`` change names (x1 ↔ x2): their bands, joint rules and corners follow."""
    swap = {f"{name}1": f"{name}2", f"{name}2": f"{name}1"}
    bands = tuple(swap.get(face, face) for face in spec.bands) if spec.bands is not None else None
    joints = spec.joints
    if joints is not None and joints.faces:
        joints = replace(joints, faces=tuple((swap.get(face, face), rule) for face, rule in joints.faces))
    corners = tuple((swap.get(slot, slot), kind) for slot, kind in spec.corners)
    return replace(spec, bands=bands, joints=joints, corners=corners)


def release(spec: BoundPart, face: str, solution, scene: Scene) -> BoundPart:
    """The bound part with the end ``face`` free: it keeps the board's present size, measured from the other end."""
    if face in LARGE:
        raise ValueError(tr("The large faces hold the board's place: bind them to another face instead of freeing "
                            "them."))
    if face not in EDGES:
        raise ValueError(tr("Pick a face of the board first."))
    name = face[0]
    span = spec.a if name == "a" else spec.b
    if span.second is None:
        if face.endswith("2"):
            raise ValueError(tr("This end is already free: type its size."))
        raise ValueError(tr("The board needs a face in each direction: bind its other end first, then free this "
                            "one."))
    if solution is None or not solution.ok or not solution.copies:
        raise ValueError(tr("The bound part cannot be built now, so its size cannot be kept."))
    size = round(solution.size(name), 3)
    keep_face = f"{name}2" if face.endswith("1") else f"{name}1"
    kept = span.second if face.endswith("1") else span.first
    against = _against(scene, solution, keep_face, kept.face)
    new = Span(kept, None, size, "in" if against is False else "out")
    spec = replace(spec, corners=tuple((slot, kind) for slot, kind in spec.corners if slot != face))
    spec = replace(spec, a=new) if name == "a" else replace(spec, b=new)
    return _swapped(spec, name) if face.endswith("1") else spec


def set_value(spec: BoundPart, face: str, value: float) -> BoundPart:
    """The bound part with the gap of a bound face, the size of a free end or the thickness (t2) changed."""
    layout = spec.layout
    if face == "t1":
        return replace(spec, layout=replace(layout, start=Anchor(layout.start.face, value)))
    if face == "t2":
        return replace(spec, thickness=value)
    if face not in EDGES:
        raise ValueError(tr("Pick a face of the board first."))
    name = face[0]
    span = spec.a if name == "a" else spec.b
    if face.endswith("1"):
        new = replace(span, first=Anchor(span.first.face, value))
    elif span.second is not None:
        new = replace(span, second=Anchor(span.second.face, value))
    elif span.sense == "point":
        raise ValueError(tr("This end runs to a point: it has no size of its own."))
    else:
        new = replace(span, size=value)
    return replace(spec, a=new) if name == "a" else replace(spec, b=new)


def anchor_of(spec: BoundPart, face: str) -> Anchor | None:
    """The face and gap holding a board face (None: the thickness, a free end, a point)."""
    if face == "t1":
        return spec.layout.start
    if face not in EDGES:
        return None
    span = spec.a if face[0] == "a" else spec.b
    return span.first if face.endswith("1") else span.second


def hinges(scene: Scene, ref: FaceRef) -> list[tuple[str, str]]:
    """The edges a reference face can be turned about: (side of its part, the edge in words), e.g. ("-y", "front
    edge"); [] for a free plane or a face that is not there."""
    from .scene import side_word
    if ref.is_plane:
        return []
    found = scene.resolve(ref.base)
    if isinstance(found, str):
        return []
    axis = side_axis(found.side)
    return [(side, side_word(scene, found.box, side)) for side in ("-y", "+y", "-x", "+x", "-z", "+z")
            if side_axis(side) != axis]


def turn(spec: BoundPart, face: str, edge: str, angle: float) -> BoundPart:
    """The bound part with the face holding ``face`` turned ``angle`` degrees about its ``edge`` (0: not turned)."""
    anchor = anchor_of(spec, face)
    if anchor is None:
        raise ValueError(tr("This face of the board is not bound to a face: there is nothing to turn."))
    if anchor.face.is_plane:
        raise ValueError(tr("A free plane is not turned: give it another direction instead."))
    turned = Anchor(anchor.face.base.turned(edge, angle) if edge else anchor.face.base, anchor.gap)
    if face == "t1":
        return replace(spec, layout=replace(spec.layout, start=turned))
    name = face[0]
    span = spec.a if name == "a" else spec.b
    new = replace(span, first=turned) if face.endswith("1") else replace(span, second=turned)
    return replace(spec, a=new) if name == "a" else replace(spec, b=new)


# ---------------------------------------------------------------------------------------------- overlaps
FIT_ROUNDS = 6           # at most this many ends are bound again by one fit


def _toward(box, world: tuple) -> str:
    from .geometry import side_of
    local = box.frame.local_direction(world)
    axis = max(range(3), key=lambda i: abs(local[i]))
    return side_of(axis, 1 if local[axis] > 0 else -1)


def _fit_once(spec: BoundPart, solution, scene: Scene) -> BoundPart | None:
    """The end of the board that cuts least into the first part it stands inside, bound to that part's face looking
    at it (None when no end can do it: the board would have to move across its thickness)."""
    from .solver import box_in_host
    owner, role = solution.overlaps[0]
    box = scene.boxes.get((owner, role))
    extent = box_in_host(solution.host, box) if box is not None else None
    if extent is None or not solution.copies:
        return None
    blo, bhi = extent
    copy = solution.copies[0]
    best = None
    for face in EDGES:
        if face not in solution.faces:
            continue
        axis, sign = solution.faces[face]
        lo, hi = copy.low[axis].value, copy.high[axis].value
        if sign > 0 and lo + 1.0 < blo[axis] < hi:
            cost = hi - blo[axis]                  # the far end runs into it: stop at its near face
        elif sign < 0 and lo < bhi[axis] < hi - 1.0:
            cost = bhi[axis] - lo
        else:
            continue
        if best is None or cost < best[0]:
            best = (cost, face, axis, sign)
    if best is None:
        return None
    _, face, axis, sign = best
    looking = tuple(-sign * v for v in solution.host.frame.axis(axis))      # its face looks back at the board
    side = _toward(box, looking)
    ref = FaceRef(owner, role, side)
    try:
        return relate(spec, face, ref, world_normal(solution, face), face_normal(box, side), solution.name)
    except ValueError:
        return None


def fit(spec: BoundPart, solve, scene: Scene) -> BoundPart | None:
    """November 2026: the board kept out of the parts it stands inside — each end that runs into another board is
    bound to that board's face (the bottom stops at the side, the shelf at the partition). ``solve(spec)`` gives the
    solution. None when it cannot be done this way (the board lies inside another one across its thickness)."""
    solution = solve(spec)
    for _ in range(FIT_ROUNDS):
        if not solution.ok:
            return None
        if not solution.overlaps:
            return spec
        fitted = _fit_once(spec, solution, scene)
        if fitted is None:
            return None
        spec, solution = fitted, solve(fitted)
    return spec if solution.ok and not solution.overlaps else None


def overlap_text(solution, scene: Scene) -> str:
    """"Raf stands inside Dolap 1 ▸ Sol yan" for the first part a solution reaches into ("" for none)."""
    if solution is None or not solution.overlaps:
        return ""
    owner, role = solution.overlaps[0]
    box = scene.boxes.get((owner, role))
    found = scene.owners.get(owner)
    other = f"{found.label if found else owner} ▸ {box.label if box is not None else role}"
    return tr("{part} would stand inside {other}: press ⇲ Fit (its end stops at that board), or bind its face to that "
              "board's face (⌖).", part=solution.spec.label or tr("Bound part"), other=other)


__all__ = ["EDGES", "FaceBinding", "LARGE", "MAX_EDGE_ANGLE", "SLOT_OF", "anchor_of", "bindings", "board_face",
           "face_normal", "fit", "hinges", "overlap_text", "reference_normal", "relate", "release", "set_value", "turn",
           "world_normal"]
