"""A shaped bound board as the workshop reads it (stage BP4): the rectangle it is cut from and its true outline.

``Board`` (stage BP1) gives the rectangle — length, width, thickness, the edges ``L1 L2 W1 W2`` and their faces. A
board between faces at an angle also has its ``Shape`` (``outline.Shape``: its solid relative to the corner of that
rectangle). ``ShapedBoard`` puts the two together for every output:

- ``outline()``: the outline seen on a large face, X along the length and Y along the width (finished sizes), the
  projection a saw or a router square to the board cuts (a bevelled edge is cut afterwards, with the blade tilted);
- ``kind``: rectangle, trapezoid, triangle, quadrilateral or polygon; ``text()``: "trapezoid 1600/1000 × 600 × 18 mm"
  (a dimension whose two square edges differ shows both);
- ``edge_length(face)``: the true length of an edge (an angled edge is longer than the rectangle's side), what an edge
  band covers; ``band_mm()``: the banded length of one piece;
- ``bevels()``: the edges cut off square across the thickness, in degrees; ``notes()``: how the board is cut.

Pure Python: no FreeCAD, no Qt.
"""
from dataclasses import dataclass
import math
from typing import Any

from mobilya.i18n import tr
from .board import EDGE_NAMES, Board
from .outline import Shape, kind as outline_kind, kind_name, simplified

EDGE_FACES = ("a1", "a2", "b1", "b2")
SAME = 0.5               # mm: two edges this close in length are the same size


@dataclass(frozen=True)
class ShapedBoard:
    board: Board
    shape: Shape

    @property
    def length_axis(self) -> int:
        return self.board.axes[self.board.length_direction]

    @property
    def width_axis(self) -> int:
        return self.board.axes[self.board.width_direction]

    @property
    def t_axis(self) -> int:
        return self.board.axes["t"]

    # ------------------------------------------------------------------ the outline
    def outline(self, mirrored: bool = False) -> list[tuple[float, float]]:
        """The outline in (along the length, along the width), finished sizes, anticlockwise (``mirrored``: seen
        from the other face, X running the other way)."""
        flip = self.board.length if mirrored else None
        points = self.shape.projected(self.length_axis, self.width_axis, flip)
        return points

    @property
    def kind(self) -> str:
        return outline_kind(self.outline())

    @property
    def kind_name(self) -> str:
        return kind_name(self.kind)

    def is_square_face(self, face: str) -> bool:
        """A face of the board square to its rectangle (an end or an edge of the rectangle itself)."""
        if face not in self.board.faces or face not in self.shape.tags():
            return False
        axis, sign = self.board.faces[face]
        return abs(self.shape.normal(face)[axis] - sign) < 1e-6

    def edge_length(self, face: str) -> float:
        """The true length of an edge face (0 when the board ends in a point there)."""
        return self.shape.edge_length(face, self.t_axis) if face in self.shape.tags() else 0.0

    def edge_lengths(self) -> dict[str, float]:
        tags = [tag for tag in self.shape.tags() if tag not in ("t1", "t2")]
        return {tag: round(self.edge_length(tag), 3) for tag in tags}

    def bevels(self) -> dict[str, float]:
        """Edges cut off square across the thickness: face -> degrees."""
        found = {}
        for tag in self.shape.tags():
            angle = self.shape.bevel(tag, self.t_axis)
            if angle > 0.05:
                found[tag] = round(angle, 2)
        return found

    def angles(self) -> dict[str, float]:
        """Edges at an angle in the board's plane: face -> degrees off square to the rectangle's side they replace."""
        found = {}
        for tag in self.shape.tags():
            if tag in ("t1", "t2") or self.is_square_face(tag):
                continue
            normal = self.shape.normal(tag)
            u, v = normal[self.length_axis], normal[self.width_axis]
            size = math.hypot(u, v)
            if size < 1e-9:
                continue
            off = math.degrees(math.atan2(min(abs(u), abs(v)), max(abs(u), abs(v))))
            if off > 0.05:
                found[tag] = round(off, 2)
        return found

    def band_mm(self) -> float:
        """The banded length of one piece along the true edges."""
        return sum(self.edge_length(face) for face in self.board.bands())

    def band_flags(self, mirrored: bool = False) -> list[bool]:
        """For every edge of ``outline(mirrored)`` (from corner k to k+1): banded or not."""
        bands = set(self.board.bands())
        return [face in bands for face in self.edge_faces(mirrored)]

    def edge_faces(self, mirrored: bool = False) -> list[str]:
        """For every edge of ``outline(mirrored)``: the face of the board it is (a1 … b2, or a cut)."""
        points = self.outline(mirrored)
        faces = []
        for index, a in enumerate(points):
            b = points[(index + 1) % len(points)]
            faces.append(self._face_at(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), mirrored))
        return faces

    def _face_at(self, point: tuple[float, float], mirrored: bool = False) -> str:
        """The edge face whose polygon lies under a point of the outline's edge."""
        best, found = math.inf, ""
        flip = self.board.length if mirrored else None
        for tag in self.shape.tags():
            if tag in ("t1", "t2"):
                continue
            polygon = [((p[self.length_axis] if flip is None else flip - p[self.length_axis]), p[self.width_axis])
                       for p in self.shape.polygon(tag)]
            for index, a in enumerate(polygon):
                b = polygon[(index + 1) % len(polygon)]
                distance = _segment_distance(point, a, b)
                if distance < best - 1e-9:
                    best, found = distance, tag
        return found

    # ------------------------------------------------------------------ words
    def _dimension(self, faces: tuple[str, str], size: float) -> str:
        from mobilya import units
        lengths = sorted({round(self.edge_length(face), 1) for face in faces if self.is_square_face(face)
                          and self.edge_length(face) > SAME}, reverse=True)
        if len(lengths) == 2 and lengths[0] - lengths[1] > SAME:
            return f"{units.size(lengths[0])}/{units.size(lengths[1])}"
        return units.size(size)

    def text(self) -> str:
        """"trapezoid 1600/1000 × 600 × 18 mm"."""
        edges = self.board.edges() if self.board.faces else {}
        length = self._dimension((edges.get("L1", ""), edges.get("L2", "")), self.board.length)
        width = self._dimension((edges.get("W1", ""), edges.get("W2", "")), self.board.width)
        text = tr("{shape} {length} × {width} × {thickness} mm", shape=self.kind_name, length=length, width=width,
                  thickness=f"{self.board.thickness:g}")
        bevels = sorted(set(self.bevels().values()))
        if bevels:
            text += " · " + tr("bevel {angle}°", angle="/".join(f"{round(a, 1):g}" for a in bevels))
        return text

    def cut_word(self) -> str:
        """The cut list's note: "cut: trapezoid", "cut: bevel 45°"."""
        if self.kind == "rectangle" and self.bevels():
            return tr("cut: bevel {angle}°", angle="/".join(f"{round(a, 1):g}" for a in sorted(set(
                self.bevels().values()))))
        return tr("cut: {shape}", shape=self.kind_name)

    def notes(self, words: dict[str, str] | None = None) -> list[str]:
        """How the board is cut: from its rectangle, every angled edge with its length and angle, every bevel."""
        from mobilya import units
        words = words or {}
        notes = []
        if self.kind != "rectangle":
            notes.append(tr("cut to a {shape} from the {length} × {width} mm rectangle (the DXF has the outline)",
                            shape=self.kind_name, length=units.size(self.board.length),
                            width=units.size(self.board.width)))
        for face, angle in sorted(self.angles().items()):
            notes.append(tr("{edge}: {length} mm long, {angle}° off square", edge=words.get(face, face),
                            length=f"{round(self.edge_length(face), 1):g}", angle=f"{round(angle, 1):g}"))
        for face, angle in sorted(self.bevels().items()):
            notes.append(tr("{edge}: bevel {angle}° across the thickness (saw blade tilted)",
                            edge=words.get(face, face), angle=f"{round(angle, 1):g}"))
        return notes


def _segment_distance(p, a, b) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = dx * dx + dy * dy
    t = 0.0 if length < 1e-12 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / length))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def inset(points: list[tuple[float, float]], distances: list[float]) -> list[tuple[float, float]]:
    """A convex anticlockwise outline with edge k moved inwards by ``distances[k]`` (edge bands taken off: the saw
    size)."""
    if not any(distances):
        return list(points)
    lines = []
    count = len(points)
    for index, a in enumerate(points):
        b = points[(index + 1) % count]
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy)
        nx, ny = -dy / length, dx / length              # inwards for an anticlockwise outline
        d = distances[index]
        lines.append(((a[0] + nx * d, a[1] + ny * d), (dx, dy)))
    result = []
    for index in range(count):
        (p, r), (q, s) = lines[index - 1], lines[index]
        cross = r[0] * s[1] - r[1] * s[0]
        if abs(cross) < 1e-12:
            result.append(q)
            continue
        t = ((q[0] - p[0]) * s[1] - (q[1] - p[1]) * s[0]) / cross
        result.append((p[0] + t * r[0], p[1] + t * r[1]))
    return simplified([(round(x, 6) + 0.0, round(y, 6) + 0.0) for x, y in result])


def of(board: Board, data: Any) -> "ShapedBoard | None":
    """The shaped board of a copy whose model carries an outline (``None``: a rectangle)."""
    shape = Shape.from_json(data)
    return ShapedBoard(board, shape) if shape is not None else None


__all__ = ["EDGE_NAMES", "ShapedBoard", "inset", "of"]
