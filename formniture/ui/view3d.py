"""The door being designed, shown in FreeCAD's 3D view in its place while Formniture edits it: drawn into the view,
never into the document (no Undo step, nothing saved). The front itself is hidden meanwhile and shown again when the
preview goes. FreeCAD GUI only.
"""
import logging
from typing import Any

LOG = logging.getLogger("mobilya")
NODE_NAME = "FormniturePreview"
COLOUR = (0.92, 0.86, 0.76)
LINE = (0.25, 0.22, 0.18)
_state: dict[str, Any] = {"node": None, "graph": None, "hidden": None, "triangles": 0}


def clear() -> None:
    node, graph = _state["node"], _state["graph"]
    if node is not None and graph is not None:
        try:
            graph.removeChild(node)
        except Exception:  # noqa: BLE001 - the view was closed with its document
            pass
    hidden = _state["hidden"]
    if hidden is not None:
        document, name = hidden
        try:
            import FreeCAD
            obj = FreeCAD.getDocument(document).getObject(name)
            if obj is not None and obj.ViewObject is not None:
                obj.ViewObject.Visibility = True
        except Exception:  # noqa: BLE001 - the document was closed
            pass
    _state.update(node=None, graph=None, hidden=None, triangles=0)


def info() -> dict[str, Any]:
    """What is drawn now (tests)."""
    return {"drawn": _state["node"] is not None, "triangles": _state["triangles"], "hidden": _state["hidden"]}


def front_objects(document: str, cabinet: str, role: str) -> tuple[Any, Any]:
    """(the front's box, the object shown for it) of a Freeniture cabinet, or (None, None)."""
    import FreeCAD
    from mobilya.cad import holes
    try:
        root = FreeCAD.getDocument(document).getObject(cabinet)
    except Exception:  # noqa: BLE001 - no such document
        return None, None
    if root is None:
        return None, None
    box = holes.panels(root).get(role)
    return box, holes.drilled(root).get(role, box)


def door_shape(machining: Any, front: str = "Y-") -> Any:
    """The door's solid with the design cut into it (door frame: width X, thickness Y with the front at 0, height
    Z); the edge profile as Freeniture cuts it. ``front`` "X-" / "X+": turned as an L corner's second door stands
    in its box (November 2026)."""
    import Part
    from formniture.cad.solids import door_matrix, fused, on_board
    board = Part.makeBox(machining.width, machining.thickness, machining.height)
    tools = on_board(machining)
    if machining.edge is not None:
        tools += _edge_tools(machining)
    tool = fused(tools)
    shape = board.cut(tool) if tool is not None else board
    if front != "Y-":
        shape = shape.copy()
        shape.transformShape(door_matrix(front, machining.width, machining.thickness))
    return shape


def _edge_tools(machining: Any) -> list:
    from mobilya.cad.holes import _profiles
    from mobilya.domain.drilling import EdgeProfile
    from mobilya.domain.formniture_link import edge_operations
    from mobilya.domain.operations import fit
    size = (machining.width, machining.thickness, machining.height)
    cuts = fit(edge_operations(machining), size, "Y")
    return _profiles((0.0, 0.0, 0.0), [EdgeProfile("door", c.face, c.edge, c.kind, c.size, c.low, c.high)
                                       for c in cuts])


def show(document: str, hide: str, placement: Any, machining: Any, front: str = "Y-") -> None:
    """Draw the door with its design at ``placement`` (the front's global placement), hiding object ``hide``;
    ``front``: the face of the front to the room (``formniture_link.front_face``)."""
    clear()
    if machining is None or not document:
        return
    try:
        from pivy import coin
        from mobilya.ui.bound_view import _view
    except ImportError:  # pragma: no cover - outside the FreeCAD GUI
        return
    view = _view(document)
    if view is None:
        return
    try:
        shape = door_shape(machining, front)
        shape.Placement = placement
        points, triangles = shape.tessellate(0.15)
    except Exception:  # noqa: BLE001 - a preview only: the panel shows the design anyway
        LOG.exception("Formniture preview")
        return
    root = coin.SoSeparator()
    root.setName(NODE_NAME)
    pick = coin.SoPickStyle()
    pick.style = coin.SoPickStyle.UNPICKABLE
    root.addChild(pick)
    hints = coin.SoShapeHints()
    hints.vertexOrdering = coin.SoShapeHints.COUNTERCLOCKWISE
    hints.shapeType = coin.SoShapeHints.SOLID
    hints.creaseAngle = 0.6
    root.addChild(hints)
    material = coin.SoMaterial()
    material.diffuseColor.setValue(*COLOUR)
    root.addChild(material)
    coordinates = coin.SoCoordinate3()
    coordinates.point.setValues(0, len(points), [[p.x, p.y, p.z] for p in points])
    root.addChild(coordinates)
    faces = coin.SoIndexedFaceSet()
    faces.coordIndex.setValues(0, len(triangles) * 4, [i for t in triangles for i in (t[0], t[1], t[2], -1)])
    root.addChild(faces)
    lines = coin.SoSeparator()
    line_material = coin.SoMaterial()
    line_material.diffuseColor.setValue(*LINE)
    lines.addChild(line_material)
    for edge in shape.Edges:
        try:
            dots = edge.discretize(Deflection=0.3)
        except Exception:  # noqa: BLE001
            continue
        coords = coin.SoCoordinate3()
        coords.point.setValues(0, len(dots), [[d.x, d.y, d.z] for d in dots])
        strip = coin.SoLineSet()
        strip.numVertices.setValue(len(dots))
        piece = coin.SoSeparator()
        piece.addChild(coords)
        piece.addChild(strip)
        lines.addChild(piece)
    root.addChild(lines)
    graph = view.getSceneGraph()
    graph.addChild(root)
    hidden = None
    if hide:
        import FreeCAD
        obj = FreeCAD.getDocument(document).getObject(hide)
        if obj is not None and obj.ViewObject is not None and obj.ViewObject.Visibility:
            obj.ViewObject.Visibility = False
            hidden = (document, hide)
    _state.update(node=root, graph=graph, hidden=hidden, triangles=len(triangles))


__all__ = ["clear", "door_shape", "front_objects", "info", "show"]
