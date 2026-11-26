"""OpenCASCADE solids from the domain primitives (``mobilya.domain.solid.geometry``)."""
from typing import Any

from mobilya.domain.solid.geometry import Box, Cylinder, Loft, Prism, Revolve
from mobilya.domain.solid.hull import Poly
from mobilya.domain.solid.model import SolidPart


def _vector(*values: float) -> Any:
    import FreeCAD
    return FreeCAD.Vector(*values)


def _solid(shape: Any) -> Any:
    import Part
    if shape.ShapeType == "Solid":
        return shape
    if shape.Solids:
        return shape.Solids[0] if len(shape.Solids) == 1 else shape
    solid = Part.Solid(Part.Shell(shape.Faces))
    if solid.Volume < 0:
        solid.reverse()
    return solid


def _box(box: Box) -> Any:
    import Part
    shape = Part.makeBox(*box.size, _vector(*box.low))
    if box.tilt:
        # The domain leans "up" towards +Y: a negative rotation about +X.
        shape.rotate(_vector(0.0, *box.pivot), _vector(1, 0, 0), -box.tilt)
    return shape


def _cylinder(cylinder: Cylinder) -> Any:
    import Part
    return Part.makeCylinder(cylinder.radius, cylinder.length, _vector(*cylinder.base), _vector(*cylinder.direction))


def _prism(prism: Prism) -> Any:
    import Part
    points = [_vector(prism.x0, y, z) for y, z in prism.outline]
    face = Part.Face(Part.makePolygon(points + points[:1]))
    return _solid(face.extrude(_vector(prism.x1 - prism.x0, 0, 0)))


def _loft(loft: Loft) -> Any:
    """A closed polyhedron through the rectangles (every side face is a planar trapezoid)."""
    import Part
    rings = [[_vector(x, y, z) for x, y in ((r[0], r[1]), (r[2], r[1]), (r[2], r[3]), (r[0], r[3]))]
             for z, r in loft.sections]
    faces = [Part.Face(Part.makePolygon(list(reversed(rings[0])) + [rings[0][-1]])),
             Part.Face(Part.makePolygon(rings[-1] + rings[-1][:1]))]
    for low, high in zip(rings, rings[1:]):
        for k in range(4):
            quad = [low[k], low[(k + 1) % 4], high[(k + 1) % 4], high[k]]
            faces.append(Part.Face(Part.makePolygon(quad + quad[:1])))
    solid = Part.Solid(Part.Shell(faces))
    if solid.Volume < 0:
        solid.reverse()
    return solid.removeSplitter()


def _revolve(turned: Revolve) -> Any:
    import Part
    points = [_vector(turned.cx + r, turned.cy, z) for r, z in turned.closed()]
    face = Part.Face(Part.makePolygon(points + points[:1]))
    return _solid(face.revolve(_vector(turned.cx, turned.cy, 0), _vector(0, 0, 1), 360))


def _poly(poly: Poly) -> Any:
    """A convex polyhedron (D+: mitre tips, flared mortises, wedges, keys, splayed legs) from its planar faces."""
    import Part
    faces = []
    for points in poly.face_points():
        ring = [_vector(*p) for p in points]
        faces.append(Part.Face(Part.makePolygon(ring + ring[:1])))
    solid = Part.Solid(Part.Shell(faces))
    if solid.Volume < 0:
        solid.reverse()
    return solid


BUILDERS = {Box: _box, Cylinder: _cylinder, Prism: _prism, Loft: _loft, Revolve: _revolve, Poly: _poly}


def primitive(item: Any) -> Any:
    return BUILDERS[type(item)](item)


def part_shape(part: SolidPart) -> Any:
    """The finished part: its primitives fused, its joints cut; one solid."""
    body = [primitive(p) for p in part.body]
    shape = body[0].multiFuse(body[1:]) if len(body) > 1 else body[0]
    if part.cuts:
        tools = [primitive(c) for c in part.cuts]
        tool = tools[0].multiFuse(tools[1:]) if len(tools) > 1 else tools[0]
        shape = shape.cut(tool)
    shape = shape.removeSplitter()
    return _solid(shape)
