"""The live exploded view in FreeCAD's 3D view: drawn as Coin nodes, never into the document.

``show(document, cabinets)`` draws every given cabinet pulled apart (each from its own centre, turned with the cabinet
into the project's axes): its parts as shaded boxes with their outlines, its handles and legs with the part they are
fixed to, and the part numbers of the exploded view next to them. While it is shown, the cabinets themselves are hidden
in the 3D view (their visibility comes back as it was with ``show(document, None)``). Nothing is a document object:
no Undo step, nothing saved, the parts and their geometry stay exactly as they are.

FreeCAD GUI only (``FreeCADGui``, ``pivy``), like ``bound_view`` whose drawing helpers it uses.
"""
import logging
from typing import Any

from mobilya.services.exploded import HOLE_COLORS, ExplodedPart, circle, world_offset, world_point
from mobilya.services.pictorial import CABINET_COLORS, FITTING_COLORS, _hex
from .bound_view import BOX_EDGES, BOX_FACES, _material, _view

LOG = logging.getLogger("mobilya")
NODE_NAME = "MobilyaExplodedView"
LABEL = (0.13, 0.27, 0.45)
OUTLINE = (0.25, 0.25, 0.27)

_state: dict[str, Any] = {"node": None, "graph": None, "hidden": {}, "document": "", "info": {}}


def clear() -> None:
    """Take the exploded view away and show the cabinets again as they were."""
    node, graph = _state["node"], _state["graph"]
    if node is not None and graph is not None:
        try:
            graph.removeChild(node)
        except Exception:  # noqa: BLE001 - the view was closed with its document
            pass
    if _state["hidden"]:
        try:
            import FreeCAD
            doc = FreeCAD.getDocument(_state["document"])
            for name, visible in _state["hidden"].items():
                obj = doc.getObject(name)
                if obj is not None and obj.ViewObject is not None:
                    obj.ViewObject.Visibility = visible
        except Exception:  # noqa: BLE001 - the document was closed
            LOG.info("The cabinets hidden by the exploded view could not be shown again", exc_info=True)
    _state.update(node=None, graph=None, hidden={}, document="", info={})


def shown() -> bool:
    return _state["node"] is not None


def info() -> dict[str, Any]:
    """What is drawn now (tests): cabinets, parts and fittings per cabinet."""
    return dict(_state["info"])


def _corners(low, high, placement) -> list[tuple[float, float, float]]:
    (x0, y0, z0), (x1, y1, z1) = low, high
    local = [(x0, y0, z0), (x1, y0, z0), (x0, y1, z0), (x1, y1, z0),
             (x0, y0, z1), (x1, y0, z1), (x0, y1, z1), (x1, y1, z1)]
    return [world_point(p, placement) for p in local]


def _box(coin: Any, corners: list, colour: tuple) -> Any:
    group = coin.SoSeparator()
    coordinates = coin.SoCoordinate3()
    coordinates.point.setValues(0, 8, [list(p) for p in corners])
    group.addChild(coordinates)
    group.addChild(_material(coin, colour, 0.0))
    faces = coin.SoIndexedFaceSet()
    faces.coordIndex.setValues(0, 30, [i for face in BOX_FACES for i in (*face, -1)])
    group.addChild(faces)
    group.addChild(_material(coin, OUTLINE, 0.0))
    edges = coin.SoIndexedLineSet()
    edges.coordIndex.setValues(0, 36, [i for edge in BOX_EDGES for i in (*edge, -1)])
    group.addChild(edges)
    return group


def _prism(coin: Any, board: Any, offset: tuple, placement: dict, colour: tuple) -> Any:
    """November 2026: a shaped or bent board as its prism (``pictorial.part_solids``), faces and outline."""
    from mobilya.services.pictorial import part_solids
    group = coin.SoSeparator()
    hints = coin.SoShapeHints()
    hints.faceType = coin.SoShapeHints.UNKNOWN_FACE_TYPE        # the caps of a shape are not convex
    group.addChild(hints)
    points, faces, lines = [], [], []
    for solid in part_solids(board, colour, colour, board.role, offset):
        for face in solid.faces:
            start = len(points)
            points += [world_point(p, placement) for p in face.points]
            ring = list(range(start, len(points)))
            faces += ring + [-1]
            if not face.round:
                lines += ring + [start, -1]
    coordinates = coin.SoCoordinate3()
    coordinates.point.setValues(0, len(points), [list(p) for p in points])
    group.addChild(coordinates)
    group.addChild(_material(coin, colour, 0.0))
    face_set = coin.SoIndexedFaceSet()
    face_set.coordIndex.setValues(0, len(faces), faces)
    group.addChild(face_set)
    group.addChild(_material(coin, OUTLINE, 0.0))
    line_set = coin.SoIndexedLineSet()
    line_set.coordIndex.setValues(0, len(lines), lines)
    group.addChild(line_set)
    return group


def _label(coin: Any, point: tuple, text: str) -> Any:
    group = coin.SoSeparator()
    move = coin.SoTranslation()
    move.translation.setValue(*point)
    group.addChild(move)
    colour = coin.SoBaseColor()
    colour.rgb.setValue(*LABEL)
    group.addChild(colour)
    font = coin.SoFont()
    font.size.setValue(15)
    group.addChild(font)
    label = coin.SoText2()
    label.string.setValue(text)
    label.justification = coin.SoText2.CENTER
    group.addChild(label)
    return group


def _disc(coin: Any, points: list, colour: tuple) -> Any:
    group = coin.SoSeparator()
    group.addChild(_material(coin, colour, 0.0))
    coordinates = coin.SoCoordinate3()
    coordinates.point.setValues(0, len(points), [list(p) for p in points])
    group.addChild(coordinates)
    faces = coin.SoFaceSet()
    faces.numVertices.setValue(len(points))
    group.addChild(faces)
    return group


def show(document: str, cabinets: list[dict[str, Any]] | None) -> bool:
    """``cabinets``: [{"name", "placement", "parts": [ExplodedPart], "fittings": [(Fitting, offset)],
    "holes": [ExplodedHole]}]; None or [] removes the view. Returns whether it was drawn (False: no 3D view)."""
    clear()
    if not cabinets:
        return True
    view = _view(document)
    if view is None:
        return False
    from pivy import coin
    import FreeCAD
    root = coin.SoSeparator()
    root.setName(NODE_NAME)
    unpickable = coin.SoPickStyle()
    unpickable.style = coin.SoPickStyle.UNPICKABLE
    root.addChild(unpickable)
    hidden, drawn = {}, {}
    doc = FreeCAD.getDocument(document)
    for cabinet in cabinets:
        placement = cabinet.get("placement") or {}
        parts: list[ExplodedPart] = cabinet["parts"]
        boards = {p.role: p for p in cabinet["spec"].parts()} if cabinet.get("spec") is not None else {}
        for part in parts:
            board = boards.get(part.role)
            group = "metal" if board is not None and board.bought else part.group     # November 2026
            colour = _hex(CABINET_COLORS.get(group, ("#e0ddd6",))[0])
            if board is not None and (board.shape or board.bends or board.arc is not None):   # November 2026
                root.addChild(_prism(coin, board, part.offset, placement, colour))
            else:
                root.addChild(_box(coin, _corners(part.low, part.high, placement), colour))
            root.addChild(_label(coin, world_point(part.centre, placement), str(part.number)))
        for fitting, offset in cabinet.get("fittings", ()):
            colour = _hex(FITTING_COLORS.get(fitting.kind, "#4a4f57"))
            if fitting.tone:
                colour = tuple(fitting.tone)
            for solid in fitting.solids:
                low, high = solid.bounds()
                low = tuple(a + d for a, d in zip(low, offset))
                high = tuple(a + d for a, d in zip(high, offset))
                root.addChild(_box(coin, _corners(low, high, placement), colour))
        for hole in cabinet.get("holes", ()):
            # The mouth of the hole, a little off its face (both sides: the disc shows from wherever it is seen).
            mouth = tuple(-c for c in hole.direction)
            lift = 0.4
            for sign in (1, -1):
                centre = tuple(c + m * lift * sign for c, m in zip(hole.centre, mouth))
                points = [world_point(p, placement) for p in circle(centre, hole.direction, hole.diameter)]
                root.addChild(_disc(coin, points if sign > 0 else points[::-1],
                                    _hex(HOLE_COLORS.get(hole.family, HOLE_COLORS["other"]))))
        obj = doc.getObject(cabinet["name"]) if doc is not None else None
        if obj is not None and obj.ViewObject is not None:
            hidden[obj.Name] = bool(obj.ViewObject.Visibility)
            obj.ViewObject.Visibility = False
        drawn[cabinet["name"]] = {"parts": len(parts), "fittings": len(cabinet.get("fittings", ())),
                                  "holes": len(cabinet.get("holes", ())),
                                  "world_offsets": {p.role: world_offset(p.offset, placement) for p in parts}}
    graph = view.getSceneGraph()
    graph.addChild(root)
    _state.update(node=root, graph=graph, hidden=hidden, document=document, info={"cabinets": drawn})
    return True
