"""The 3D preview of the machining being set in "This part" (November 2026): drawn into FreeCAD's 3D view, never into
the document.

``show(document, polygons)`` draws the faces ``services.operation_preview`` makes (what the operation will take out of
the part) as see-through orange faces with their outlines, over the model (an annotation: the board in front never
hides it) and not pickable (a click goes through to the model). ``show(document, [])`` removes them. No Undo step,
nothing saved. FreeCAD GUI only; the panel reaches it through ``MobilyaApp.view_hooks["operation_preview"]``.
"""
import logging
from typing import Any

LOG = logging.getLogger("mobilya")
NODE_NAME = "MobilyaOperationPreview"
COLOUR = (0.83, 0.33, 0.0)
_state: dict[str, Any] = {"node": None, "graph": None, "faces": 0}


def clear() -> None:
    node, graph = _state["node"], _state["graph"]
    if node is not None and graph is not None:
        try:
            graph.removeChild(node)
        except Exception:  # noqa: BLE001 - the view was closed with its document
            pass
    _state.update(node=None, graph=None, faces=0)


def info() -> dict[str, Any]:
    """What is drawn now (tests)."""
    return {"faces": _state["faces"], "drawn": _state["node"] is not None}


def show(document: str, polygons: list) -> None:
    clear()
    if not polygons:
        return
    try:
        from pivy import coin
        from .bound_view import _view
    except ImportError:  # pragma: no cover - outside the FreeCAD GUI
        return
    view = _view(document)
    if view is None:
        return
    root = coin.SoAnnotation()
    root.setName(NODE_NAME)
    pick = coin.SoPickStyle()
    pick.style = coin.SoPickStyle.UNPICKABLE
    root.addChild(pick)
    points = [list(p) for polygon in polygons for p in polygon]
    material = coin.SoMaterial()
    material.diffuseColor.setValue(*COLOUR)
    material.emissiveColor.setValue(*(c * 0.6 for c in COLOUR))
    material.transparency.setValue(0.45)
    root.addChild(material)
    hints = coin.SoShapeHints()
    hints.vertexOrdering = coin.SoShapeHints.UNKNOWN_ORDERING
    hints.shapeType = coin.SoShapeHints.UNKNOWN_SHAPE_TYPE
    root.addChild(hints)
    coordinates = coin.SoCoordinate3()
    coordinates.point.setValues(0, len(points), points)
    root.addChild(coordinates)
    faces = coin.SoFaceSet()
    faces.numVertices.setValues(0, len(polygons), [len(polygon) for polygon in polygons])
    root.addChild(faces)
    outline = coin.SoSeparator()
    line_material = coin.SoMaterial()
    line_material.diffuseColor.setValue(*COLOUR)
    line_material.emissiveColor.setValue(*COLOUR)
    outline.addChild(line_material)
    style = coin.SoDrawStyle()
    style.lineWidth.setValue(2)
    outline.addChild(style)
    loops = [list(p) for polygon in polygons for p in polygon + polygon[:1]]
    line_points = coin.SoCoordinate3()
    line_points.point.setValues(0, len(loops), loops)
    outline.addChild(line_points)
    lines = coin.SoLineSet()
    lines.numVertices.setValues(0, len(polygons), [len(polygon) + 1 for polygon in polygons])
    outline.addChild(lines)
    root.addChild(outline)
    graph = view.getSceneGraph()
    graph.addChild(root)
    _state.update(node=root, graph=graph, faces=len(polygons))


__all__ = ["clear", "info", "show"]
