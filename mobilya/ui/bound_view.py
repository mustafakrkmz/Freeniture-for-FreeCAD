"""The 3D marks of the bound part click flow (stage BP2): drawn into FreeCAD's 3D view, never into the document.

``show(document, marks)`` draws ``mobilya.domain.bound.pick.Marks`` as Coin nodes under the 3D view's scene graph:
the faces a bound part is (or will be) bound to as coloured see-through rectangles with their readable names, the
board-to-be as a see-through box (or the outline of the part being edited), a dot at the clicked point (drawn over
everything, with its name: a marker, nothing to drag; another click moves it). The nodes
are not pickable (the next click goes through them to the model), are not document objects (no Undo step, nothing
saved, the FCStd stays the same) and are replaced by every call; ``show(document, None)`` removes them.

November 2026: ``show_hover(document, marks)`` draws a second, short-lived layer for the face under the mouse (what a
click there would do, the board it would make or change, see-through) next to the marks, so moving the mouse never
redraws the marks; ``track(document, target)`` follows the mouse in the 3D view (``bound_hover``).

FreeCAD GUI only (``FreeCADGui``, ``pivy``); the panel reaches it through ``MobilyaApp.view_hooks``.
"""
import logging
from typing import Any

LOG = logging.getLogger("mobilya")
NODE_NAME = "MobilyaBoundMarks"
HOVER_NAME = "MobilyaBoundHover"
TONES = {"place": (0.93, 0.47, 0.05), "a": (0.13, 0.45, 0.80), "b": (0.18, 0.62, 0.32),
         "hover": (0.0, 0.66, 0.78), "refused": (0.85, 0.16, 0.16), "active": (0.98, 0.78, 0.05)}
BOARD = (0.80, 0.62, 0.36)
OUTLINE = (0.93, 0.47, 0.05)
BOX_FACES = ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3))
BOX_EDGES = ((0, 1), (2, 3), (4, 5), (6, 7), (0, 2), (1, 3), (4, 6), (5, 7), (0, 4), (1, 5), (2, 6), (3, 7))

DOT_RADIUS = 9.0          # mm
DOT_LABEL = "Clicked point"

_state: dict[str, Any] = {"node": None, "graph": None, "info": {}}
_hover: dict[str, Any] = {"node": None, "graph": None, "info": {}}


def _view(document: str):
    import FreeCADGui
    gui = FreeCADGui.getDocument(document)
    if gui is None:
        return None
    view = gui.activeView()
    if view is None or not hasattr(view, "getSceneGraph"):
        views = gui.mdiViewsOfType("Gui::View3DInventor") if hasattr(gui, "mdiViewsOfType") else []
        view = views[0] if views else None
    return view if view is not None and hasattr(view, "getSceneGraph") else None


def clear() -> None:
    node, graph = _state["node"], _state["graph"]
    if node is not None and graph is not None:
        try:
            graph.removeChild(node)
        except Exception:  # noqa: BLE001 - the view was closed with its document
            pass
    _state.update(node=None, graph=None, info={})


def info() -> dict[str, Any]:
    """What is drawn now (tests): faces with their labels, boards, see-through or outline."""
    return dict(_state["info"])


def _text(label: str) -> str:
    # Coin's 2D text has no reliable glyphs for every sign: the separator is drawn as ">".
    return label.replace("▸", ">").replace("·", "-")


def _material(coin: Any, colour: tuple, transparency: float) -> Any:
    material = coin.SoMaterial()
    material.diffuseColor.setValue(*colour)
    material.emissiveColor.setValue(*(c * 0.45 for c in colour))
    material.transparency.setValue(transparency)
    return material


def _quad(coin: Any, corners: tuple, colour: tuple, label: str) -> Any:
    group = coin.SoSeparator()
    group.addChild(_material(coin, colour, 0.45))
    coordinates = coin.SoCoordinate3()
    coordinates.point.setValues(0, len(corners), [list(p) for p in corners])
    group.addChild(coordinates)
    faces = coin.SoFaceSet()
    faces.numVertices.setValue(4)
    group.addChild(faces)
    style = coin.SoDrawStyle()
    style.lineWidth.setValue(3)
    group.addChild(style)
    lines = coin.SoCoordinate3()
    lines.point.setValues(0, 5, [list(p) for p in corners + corners[:1]])
    group.addChild(lines)
    line_set = coin.SoLineSet()
    line_set.numVertices.setValue(5)
    group.addChild(_material(coin, colour, 0.0))
    group.addChild(line_set)
    if label:
        text_group = coin.SoSeparator()
        centre = [sum(p[i] for p in corners) / 4 for i in range(3)]
        move = coin.SoTranslation()
        move.translation.setValue(*centre)
        text_group.addChild(move)
        colour_node = coin.SoBaseColor()
        colour_node.rgb.setValue(*(c * 0.6 for c in colour))
        text_group.addChild(colour_node)
        font = coin.SoFont()
        font.size.setValue(13)
        text_group.addChild(font)
        text = coin.SoText2()
        text.string.setValue(_text(label))
        text.justification = coin.SoText2.CENTER
        text_group.addChild(text)
        group.addChild(text_group)
    return group


def _board(coin: Any, corners: tuple, see_through: bool) -> Any:
    group = coin.SoSeparator()
    coordinates = coin.SoCoordinate3()
    coordinates.point.setValues(0, 8, [list(p) for p in corners])
    group.addChild(coordinates)
    if see_through:
        group.addChild(_material(coin, BOARD, 0.6))
        faces = coin.SoIndexedFaceSet()
        faces.coordIndex.setValues(0, 30, [i for face in BOX_FACES for i in (*face, -1)])
        group.addChild(faces)
    group.addChild(_material(coin, OUTLINE if not see_through else BOARD, 0.0))
    style = coin.SoDrawStyle()
    style.lineWidth.setValue(3 if not see_through else 2)
    group.addChild(style)
    edges = coin.SoIndexedLineSet()
    edges.coordIndex.setValues(0, 36, [i for edge in BOX_EDGES for i in (*edge, -1)])
    group.addChild(edges)
    return group


def _dot(coin: Any, point: tuple) -> Any:
    """The clicked point: an orange ball with a white ring and its name, drawn after everything else with the depth
    test off, so the see-through faces and boards never hide it."""
    from mobilya.i18n import tr
    dot = coin.SoAnnotation()
    move = coin.SoTranslation()
    move.translation.setValue(*point)
    dot.addChild(move)
    ring = coin.SoSeparator()
    ring.addChild(_material(coin, (1.0, 1.0, 1.0), 0.0))
    outer = coin.SoSphere()
    outer.radius.setValue(DOT_RADIUS * 1.35)
    ring.addChild(outer)
    dot.addChild(ring)
    ball = coin.SoSeparator()
    ball.addChild(_material(coin, TONES["place"], 0.0))
    inner = coin.SoSphere()
    inner.radius.setValue(DOT_RADIUS)
    ball.addChild(inner)
    dot.addChild(ball)
    colour = coin.SoBaseColor()
    colour.rgb.setValue(*(c * 0.7 for c in TONES["place"]))
    dot.addChild(colour)
    font = coin.SoFont()
    font.size.setValue(14)
    dot.addChild(font)
    text = coin.SoText2()
    text.string.setValue("    " + _text(tr(DOT_LABEL)))
    text.justification = coin.SoText2.LEFT
    dot.addChild(text)
    return dot


def show(document: str, marks: Any) -> None:
    """Draw the marks into the document's 3D view (None or empty marks: remove them)."""
    clear()
    if marks is None or getattr(marks, "empty", True):
        return
    view = _view(document)
    if view is None:
        return
    from pivy import coin
    root = coin.SoSeparator()
    root.setName(NODE_NAME)
    unpickable = coin.SoPickStyle()
    unpickable.style = coin.SoPickStyle.UNPICKABLE
    root.addChild(unpickable)
    for face in marks.faces:
        root.addChild(_quad(coin, tuple(face.corners), TONES.get(face.tone, TONES["place"]), face.label))
    for board in marks.boards:
        root.addChild(_board(coin, tuple(board.corners), marks.proposal))
    if marks.point is not None:
        root.addChild(_dot(coin, marks.point))
    graph = view.getSceneGraph()
    graph.addChild(root)
    _state.update(node=root, graph=graph, info={
        "document": document, "faces": [(face.slot, face.label) for face in marks.faces],
        "boards": len(marks.boards), "see_through": bool(marks.proposal), "point": marks.point})


def clear_hover() -> None:
    node, graph = _hover["node"], _hover["graph"]
    if node is not None and graph is not None:
        try:
            graph.removeChild(node)
        except Exception:  # noqa: BLE001 - the view was closed with its document
            pass
    _hover.update(node=None, graph=None, info={})


def hover_info() -> dict[str, Any]:
    """What the hover layer shows now (tests)."""
    return dict(_hover["info"])


def show_hover(document: str, marks: Any) -> None:
    """November 2026: the face under the mouse and the board a click would make or change (None: nothing)."""
    clear_hover()
    if marks is None or getattr(marks, "empty", True):
        return
    view = _view(document)
    if view is None:
        return
    from pivy import coin
    root = coin.SoSeparator()
    root.setName(HOVER_NAME)
    unpickable = coin.SoPickStyle()
    unpickable.style = coin.SoPickStyle.UNPICKABLE
    root.addChild(unpickable)
    for face in marks.faces:
        root.addChild(_quad(coin, tuple(face.corners), TONES.get(face.tone, TONES["hover"]), face.label))
    for board in marks.boards:
        root.addChild(_board(coin, tuple(board.corners), True))
    graph = view.getSceneGraph()
    graph.addChild(root)
    _hover.update(node=root, graph=graph, info={
        "document": document, "faces": [(face.slot, face.tone, face.label) for face in marks.faces],
        "boards": len(marks.boards)})


def drawn(document: str) -> bool:
    """Whether the marks are in the document's 3D view (tests look into the scene graph itself)."""
    view = _view(document)
    if view is None or _state["node"] is None:
        return False
    return view.getSceneGraph().findChild(_state["node"]) >= 0


__all__ = ["HOVER_NAME", "NODE_NAME", "clear", "clear_hover", "drawn", "hover_info", "info", "show", "show_hover"]
