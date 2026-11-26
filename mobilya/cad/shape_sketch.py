"""A board's own shape drawn in FreeCAD's Sketcher (November 2026).

"Draw it in the Sketcher" puts a ``Sketcher::SketchObject`` on the board's face: its outline as it is now (the
rectangle, or the shape it has) as lines and arcs joined end to end, and the rectangle the board is cut from as
construction lines to draw within. The sketch's X runs along the board's length from its S1 edge, its Y along the
width from its L1 edge (``board_shape``), so what is drawn is in the board's own millimetres. The sketch stands at
the document's top level (``FurnitureShapeOf`` = cabinet name and role), outside the cabinet, so a rebuild of the
cabinet never touches it.

"Take the drawing" reads the sketch's largest closed outline back: lines stay corners, circle arcs keep their bulge
(an arc over a half circle is split in two), any other curve (a B-spline, an ellipse) becomes short straight steps
within 0.05 mm. The board then gets it as its ``shape`` exception (one Undo step, ``cabinets.change_parts``) and the
sketch goes. FreeCAD only: imported inside the functions that need it.
"""
import math
from typing import Any

from mobilya.i18n import tr

KIND = "shape_sketch"
OFFSET = 0.2                # mm: the sketch stands this far off the board's face (no flicker on the face)
SNAP = 0.05                 # mm: a corner this close outside the rectangle is on its edge
STEP = 0.05                 # mm: a free curve as straight steps this close to it


def _part(spec: Any, role: str) -> Any:
    part = next((p for p in spec.parts() if p.role == role), None)
    if part is None:
        raise ValueError(tr("{part} is not in the cabinet now.", part=role))
    return part


def _frame(root: Any, part: Any, t: float = 0.0) -> Any:
    """The board's own frame in the document: origin at its S1L1 corner on its low face (``t`` off it), X along its
    length, Y along its width."""
    import FreeCAD
    from mobilya.domain.operations import board_axes
    thickness, length, width = board_axes(part.size, part.thickness_axis)
    x, y = [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]
    x[length], y[width] = 1.0, 1.0
    x, y = FreeCAD.Vector(*x), FreeCAD.Vector(*y)
    z = x.cross(y)
    base = list(part.position)
    base[thickness] += t
    local = FreeCAD.Placement(FreeCAD.Vector(*base), FreeCAD.Rotation(x, y, z, "ZXY"))
    return root.getGlobalPlacement().multiply(local)


def find(doc: Any, root: Any, role: str) -> Any:
    return next((obj for obj in doc.Objects if getattr(obj, "FurnitureShapeOf", "") == f"{root.Name}/{role}"), None)


def open_sketch(doc: Any, root: Any, spec: Any, role: str, edit: bool = True) -> str:
    """The sketch of a board's shape (made, or the one already there); returns its label. ``edit``: open it in the
    Sketcher (GUI)."""
    import FreeCAD
    import Part
    import Sketcher
    from mobilya.domain.board_shape import arc, board_size
    part = _part(spec, role)
    sketch = find(doc, root, role)
    if sketch is None:
        length, width = board_size(part.size, part.thickness_axis)
        thickness = part.size["XYZ".index(part.thickness_axis)]
        outer = thickness + OFFSET if _faces_up(part) else -OFFSET
        vertices = part.shape or ((0.0, 0.0, 0.0), (length, 0.0, 0.0), (length, width, 0.0), (0.0, width, 0.0))
        doc.openTransaction(tr("Draw the shape"))
        try:
            sketch = doc.addObject("Sketcher::SketchObject", "Shape")
            sketch.Placement = _frame(root, part, outer)
            for prop in ("FurnitureShapeOf", "FurnitureKind"):
                sketch.addProperty("App::PropertyString", prop, "Furniture")
            sketch.FurnitureShapeOf, sketch.FurnitureKind = f"{root.Name}/{role}", KIND
            sketch.Label = tr("{part} – shape", part=part.display_name)
            corners = [(0.0, 0.0), (length, 0.0), (length, width), (0.0, width)]
            for k, a in enumerate(corners):         # the board's rectangle: draw within it
                b = corners[(k + 1) % 4]
                sketch.addGeometry(Part.LineSegment(FreeCAD.Vector(*a, 0), FreeCAD.Vector(*b, 0)), True)
            first = sketch.GeometryCount
            ends = []
            count = len(vertices)
            for k, a in enumerate(vertices):
                b = vertices[(k + 1) % count]
                if math.dist(a[:2], b[:2]) < 1e-6:
                    continue
                if abs(a[2]) > 1e-9:
                    centre, radius, start, sweep = arc(a, b, a[2])
                    low, high = (start, start + sweep) if sweep > 0 else (start + sweep, start)
                    circle = Part.Circle(FreeCAD.Vector(*centre, 0), FreeCAD.Vector(0, 0, 1), radius)
                    sketch.addGeometry(Part.ArcOfCircle(circle, low, high), False)
                    ends.append((1, 2) if sweep > 0 else (2, 1))     # (where it starts, where it ends) going round
                else:
                    sketch.addGeometry(Part.LineSegment(FreeCAD.Vector(a[0], a[1], 0), FreeCAD.Vector(b[0], b[1], 0)),
                                       False)
                    ends.append((1, 2))
            for k in range(len(ends)):
                after = (k + 1) % len(ends)
                sketch.addConstraint(Sketcher.Constraint("Coincident", first + k, ends[k][1], first + after,
                                                         ends[after][0]))
            doc.recompute()
            doc.commitTransaction()
        except Exception:
            doc.abortTransaction()
            raise
    if edit:
        try:
            import FreeCADGui
            if FreeCADGui.ActiveDocument is not None:
                FreeCADGui.ActiveDocument.setEdit(sketch.Name)
        except Exception:               # no GUI, or the Sketcher cannot open now: the sketch is there to open
            pass
    return sketch.Label


def _faces_up(part: Any) -> bool:
    """Whether the sketch's Z (length × width) points along the board's thickness axis (to its high face)."""
    from mobilya.domain.operations import board_axes
    thickness, length, width = board_axes(part.size, part.thickness_axis)
    return (width - length) % 3 == 1 and thickness == 3 - length - width


def read_sketch(doc: Any, root: Any, spec: Any, role: str) -> str:
    """The shape text of what the board's sketch draws (its largest closed outline); a translated ValueError when
    there is no sketch or no closed outline, or the outline does not fit the board."""
    import Part
    from mobilya.domain.board_shape import ON_EDGE, board_size, normalise_text, outline
    part = _part(spec, role)
    sketch = find(doc, root, role)
    if sketch is None:
        raise ValueError(tr("There is no drawing of this board's shape; draw it in the Sketcher first."))
    if "Touched" in sketch.State or "Invalid" in sketch.State:
        doc.recompute()
    shape = sketch.Shape
    wires = [wire for wire in shape.Wires if wire.isClosed()]
    if not wires:
        raise ValueError(tr("The drawing has no closed outline: join its lines end to end."))
    inverse = _frame(root, part).inverse()
    length, width = board_size(part.size, part.thickness_axis)

    def board(point: Any) -> tuple[float, float]:
        p = inverse.multVec(point)
        u = 0.0 if -SNAP < p.x < 0 else length if length < p.x < length + SNAP else p.x
        v = 0.0 if -SNAP < p.y < 0 else width if width < p.y < width + SNAP else p.y
        return u, v

    def area(wire: Any) -> float:
        try:
            return abs(Part.Face(wire).Area)
        except Exception:
            return 0.0
    wire = max(wires, key=area)
    edges = wire.OrderedEdges
    current = board(wire.OrderedVertexes[0].Point)
    vertices: list[tuple[float, float, float]] = []
    for edge in edges:
        a, b = board(edge.valueAt(edge.FirstParameter)), board(edge.valueAt(edge.LastParameter))
        forward = math.dist(a, current) <= math.dist(b, current)
        start, end = (a, b) if forward else (b, a)
        curve = edge.Curve
        if isinstance(curve, Part.Line):
            vertices.append((*start, 0.0))
        elif isinstance(curve, Part.Circle):
            sweep = abs(edge.LastParameter - edge.FirstParameter)
            middle = board(edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2))
            cross = (end[0] - start[0]) * (middle[1] - start[1]) - (end[1] - start[1]) * (middle[0] - start[0])
            sign = 1.0 if cross < 0 else -1.0       # bowed to the right of the way round: a positive bulge
            if sweep > math.pi + 1e-6:              # over a half circle: two arcs, through its middle
                vertices += [(*start, sign * math.tan(sweep / 8)), (*middle, sign * math.tan(sweep / 8))]
            else:
                vertices.append((*start, sign * math.tan(sweep / 4)))
        else:                                       # a free curve: short straight steps
            points = [board(p) for p in edge.discretize(Deflection=STEP)]
            if not forward:
                points.reverse()
            vertices += [(*p, 0.0) for p in points[:-1]]
        current = end
    kept: list[tuple[float, float, float]] = []
    for vertex in vertices:
        if kept and math.dist(kept[-1][:2], vertex[:2]) < ON_EDGE:
            continue
        kept.append(vertex)
    if len(kept) > 1 and math.dist(kept[0][:2], kept[-1][:2]) < ON_EDGE:
        kept.pop()
    text = "outline " + " ".join(f"{u:.2f},{v:.2f}" + (f",{b:.5f}" if abs(b) > 1e-9 else "") for u, v, b in kept)
    text = normalise_text(text)
    outline(text, round(length, 4), round(width, 4))        # fits the board, or the reason why not
    return text


def remove_sketch(doc: Any, root: Any, role: str) -> bool:
    sketch = find(doc, root, role)
    if sketch is None:
        return False
    try:
        import FreeCADGui
        if FreeCADGui.ActiveDocument is not None and FreeCADGui.ActiveDocument.getInEdit() is not None:
            FreeCADGui.ActiveDocument.resetEdit()
    except Exception:
        pass
    doc.removeObject(sketch.Name)
    return True


__all__ = ["KIND", "find", "open_sketch", "read_sketch", "remove_sketch"]
