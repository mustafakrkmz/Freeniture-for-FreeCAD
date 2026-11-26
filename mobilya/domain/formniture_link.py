"""Formniture designs on Freeniture's fronts (November 2026): the ``design`` exception of a door or a drawer front.

The value is a Formniture design in its text form (``formniture.domain.design``): the frame, the shape of its line
and the passes of the tools. The front keeps its box, its identity, its hinges and its handle; the design's cuts are
milled into it like a part's own operations: cut into the 3D model, drawn, listed and checked with the cabinet's
holes (a hinge cup or a handle hole must keep ``MIN_WALL`` to the cuts of the front). A design that no longer fits
its front (the cabinet was made smaller) is kept and reported, not machined. A design replaces the cabinet's own
CNC front design (``front_design``) on that front. Pure Python.
"""
from dataclasses import dataclass
from functools import lru_cache

from mobilya.i18n import tr

KEY = "design"
FACES = {"A": "Y-", "B": "Y+"}         # the design's front and back on a Freeniture front (thickness along Y)


def front_face(cabinet, part) -> str:
    """The face of a front that faces the room: Y- for the doors and drawer fronts of the cabinet's front; X- or X+
    for the second door of an L corner, which stands across (November 2026)."""
    if part.thickness_axis != "X":
        return "Y-"
    from .drilling import _faces_interior
    return "X+" if _faces_interior(cabinet, part, "X-") else "X-"


def faces_of(cabinet, part) -> dict:
    """{"A": the face to the room, "B": the face behind it} of a front."""
    front = front_face(cabinet, part)
    return {"A": front, "B": front[0] + ("+" if front[1] == "-" else "-")}


@dataclass(frozen=True)
class DesignCut:
    """One cut of a Formniture design on a face of a front, in the face's view coordinates (seen from outside, (0, 0)
    the lower-left corner, mm): what the machine programs, the DXF and the drawings take from a design.

    ``kind``: "line" (the tool along the path), "groove", "pocket" (the tool round a pocket's inside), "cutout" (the
    tool round an opening, through the board), "floor" (the inside of a pocket, lowered to ``depth``; the path is
    what the tool's centre covers). ``vertices``: ((u, v, bulge), …), the bulge of the piece to the next vertex
    (tan of a quarter of its angle, > 0 anticlockwise); a closed path runs anticlockwise."""
    kind: str
    vertices: tuple
    closed: bool
    tool: str                   # the Formniture cutter: E12 end mill, B12 ball nose, V90 / V90x25 V cutter
    depth: float                # the tip's depth below the face; a cut-out: the board's thickness
    sharp: bool = False         # a V line's corners made square (the cutter lifted out of them)
    index: int = 0              # the design's pass
    off_edge: bool = False      # a groove running out over the edges of the front (the tool leaves the board)

    @property
    def through(self) -> bool:
        return self.kind == "cutout"


def normalise(text) -> str:
    """The exception key's parser (the canonical text)."""
    from formniture.domain.design import normalise as canonical
    return canonical(text)


def _forget() -> None:
    machining_of.cache_clear()


@lru_cache(maxsize=256)
def machining_of(text: str, width: float, height: float, thickness: float):
    """The design's machining on a front of this size (a ValueError with the reason when it does not fit)."""
    from formniture.domain.build import build
    from formniture.domain.design import parse
    return build(parse(text), round(width, 3), round(height, 3), round(thickness, 3))


from formniture.domain.tools import CHANGED as _CHANGED  # noqa: E402 - after machining_of
_CHANGED.append(_forget)


def front_size(part) -> tuple[float, float, float]:
    """(width, height, thickness) of a front as the room sees it (an L corner's second door stands across: its
    thickness along X, its width along Y)."""
    if part.thickness_axis == "X":
        thickness, width, height = part.size
    else:
        width, thickness, height = part.size
    return float(width), float(height), float(thickness)


def fit(part, text: str):
    """The machining of a design on one front; a translated ValueError when it cannot go there."""
    if part.group != "front" or part.thickness_axis not in ("X", "Y"):
        raise ValueError(tr("A Formniture design goes on a flat door or a drawer front facing the room."))
    return machining_of(text, *front_size(part))


def designs(cabinet, rows) -> tuple[dict, dict]:
    """({role: machining} of the fronts with a design that fits, {(role, "design"): reason} of those that do not)."""
    parts = {p.role: p for p in rows}
    found, blocked = {}, {}
    for role, own in cabinet.overrides_by_role().items():
        text = own.get(KEY)
        if not text:
            continue
        part = parts.get(role)
        if part is None:
            continue                    # a framed door (its stiles and rails) or a part left out: kept, not machined
        try:
            found[role] = fit(part, text)
        except ValueError as exc:
            blocked[(role, KEY)] = str(exc)
    return found, blocked


def edge_operations(machining, low: bool = True) -> tuple:
    """The design's edge profile as Freeniture operations on the four edges of the front's face to the room (the
    operations' face A is the low face of the board: ``low`` False when the room sees its high face)."""
    if machining is None or machining.edge is None:
        return ()
    from .operations import Operation
    kind, size = machining.edge
    return tuple(Operation(kind, face="A" if low else "B", edge=edge, width=size) for edge in ("L1", "L2", "S1", "S2"))


def design_faces(machining, faces: dict | None = None) -> tuple[str, ...]:
    """The faces ("Y-", "Y+"; an L corner's second door "X-", "X+") the design cuts."""
    faces = faces or FACES
    return tuple(faces[face] for face in ("A", "B") if any(s.face == face for s in machining.sweeps))


def face_cuts(machining, face: str, faces: dict | None = None) -> tuple:
    """The ``DesignCut``s of a design on one face of its front (``faces["A"]`` the front, ``faces["B"]`` the back,
    seen from behind)."""
    from formniture.domain import paths as P
    letter = {value: key for key, value in (faces or FACES).items()}.get(face)
    if letter is None:
        return ()
    width = machining.width
    tools = {index: p.tool for index, p in enumerate(machining.design.passes)}

    def placed(path) -> tuple[tuple, bool]:
        if letter == "B":         # seen from behind: mirrored left-right, still anticlockwise
            path = P.Path(tuple((width - x, y, -b) for x, y, b in path.vertices), path.closed)
            if path.closed:
                path = P.counter_clockwise(path)
        return tuple((round(x, 4), round(y, 4), round(b, 9)) for x, y, b in path.vertices), path.closed

    cuts = []
    for sweep in machining.sweeps:
        if sweep.face != letter:
            continue
        vertices, closed = placed(sweep.path)
        depth = machining.thickness if sweep.kind == "cutout" else sweep.depth
        off = sweep.kind == "groove" and any(not (-1e-6 <= x <= width + 1e-6 and -1e-6 <= y <= machining.height
                                                   + 1e-6) for x, y, _ in vertices)
        cuts.append(DesignCut(sweep.kind, vertices, closed, sweep.tool.code, round(depth, 4), sweep.sharp,
                              sweep.index, off))
    for floor in machining.floors:
        if floor.face != letter or floor.depth >= machining.thickness:
            continue                # an opening's inside falls out
        vertices, closed = placed(floor.region)
        cuts.append(DesignCut("floor", vertices, closed, tools.get(floor.index, ""), round(floor.depth, 4),
                              index=floor.index))
    return tuple(cuts)


def design_name(text: str) -> str:
    """The name a design is shown by (a shipped design's name translated)."""
    from formniture.domain.catalog import shown_name
    from formniture.domain.design import name_of
    name = name_of(text)
    return shown_name(name) if name else tr("Own design")


def hole_issues(cabinet, parts: dict, holes) -> list[tuple[str, str, str]]:
    """(code, message, role) of every hole on a front that meets the design's cuts from the other face (or goes into
    them on the same face deeper than the board allows)."""
    from formniture.domain.build import MIN_WALL
    machinings, _ = designs(cabinet, parts.values())
    if not machinings:
        return []
    issues = []
    for hole in holes:
        machining = machinings.get(hole.role)
        if machining is None or hole.through:
            continue
        part = parts[hole.role]
        faces = faces_of(cabinet, part)
        if hole.face not in faces.values():
            continue
        # Part-local, as the room sees the front: across it from its left edge, and up it.
        if part.thickness_axis == "X":
            u = machining.width - hole.origin[1] if faces["A"] == "X-" else hole.origin[1]
        else:
            u = hole.origin[0]
        v = hole.origin[2]
        radius = hole.diameter / 2
        spots = [(u, v), (u + radius, v), (u - radius, v), (u, v + radius), (u, v - radius)]
        other = "A" if hole.face == faces["B"] else "B"
        same = "B" if other == "A" else "A"
        reach = max(machining.depth_at(other, x, y) for x, y in spots)
        under = max(machining.depth_at(same, x, y) for x, y in spots)
        if reach >= machining.thickness - 1e-6:
            message = tr("{part}: a hole (Ø{diameter}) falls into the opening of its Formniture design.",
                         part=part.display_name, diameter=f"{hole.diameter:g}")
        elif hole.depth + reach > machining.thickness - MIN_WALL + 1e-6:
            message = tr("{part}: a hole (Ø{diameter}, {depth} mm) meets the cuts of its Formniture design; at least "
                         "{wall} mm must stay between them.", part=part.display_name,
                         diameter=f"{hole.diameter:g}", depth=f"{hole.depth:g}", wall=f"{MIN_WALL:g}")
        elif under > 1e-6:
            message = tr("{part}: a hole (Ø{diameter}) is drilled into a cut of its Formniture design.",
                         part=part.display_name, diameter=f"{hole.diameter:g}")
        else:
            continue
        issues.append(("design_hole", message, hole.role))
    return issues


__all__ = ["DesignCut", "FACES", "KEY", "designs", "design_faces", "design_name", "edge_operations", "face_cuts",
           "faces_of", "fit", "front_face", "front_size", "hole_issues", "machining_of", "normalise"]
