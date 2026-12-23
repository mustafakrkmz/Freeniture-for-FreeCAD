"""Show edge bands (December 2026): which edges are banded, seen on the model itself.

On, the furniture becomes see-through and every banded edge is drawn in a strong colour, a colour per band (its real
colour, white on white, would tell nothing); a small key in the corner of the 3D view and the panel's message say which
colour is which band and how many edges have it. Off, everything has its own look back.

View only: each strip hangs on its board's own view, so it opens with the door and goes with a hidden part; nothing of
the document changes and no file keeps it. The strips are made again a moment after a change of the model. The
see-through look is a layer of ``ui.xray``'s record, so X-Ray can be on as well.
"""
import logging
from typing import Any

from mobilya.i18n import tr
from mobilya.services import edge_bands

LOG = logging.getLogger("mobilya")
COMMAND = "Mobilya_ShowBands"
LAYER = "bands"                 # of ``xray.Layers``
SEE_THROUGH = 82                # % transparency of the boards
LIFT = 0.4                      # mm: the strip stands this far off its edge, so the edge does not show through it
LINE = 3.0                      # px: the outline, so a thin edge is seen from afar too
SETTLE = 150                    # ms after the last change before the strips are made again
# (name, colour) of the bands, thinnest band first; more bands than colours start over
COLOURS = (("Orange", "#f26a00"), ("Blue", "#0a63d8"), ("Green", "#0c9a3c"), ("Purple", "#9b27b0"),
           ("Red", "#d81b2a"), ("Turquoise", "#00a0a8"))

_state: dict[str, Any] = {"document": "", "nodes": [], "observers": None, "timer": None, "key": None}


# ------------------------------------------------------------------------------------------------ what is banded
def band_key(part: Any, bands: list) -> tuple[float, str]:
    """(thickness, code) of the band a board gets, as the cost and the lists find it."""
    band = edge_bands.for_part(bands, part.band_code, part.band_thickness)
    return part.band_thickness, band.code if band is not None else ""


def band_name(key: tuple[float, str], bands: list) -> str:
    from mobilya.i18n import number
    band = edge_bands.find(bands, key[1]) if key[1] else None
    if band is None:
        return f"PVC {number(key[0])} mm"
    from mobilya.domain.material_names import shown
    return f"{shown(band.name)} {number(band.thickness)} mm"


def colour_of(keys: Any) -> dict[tuple[float, str], tuple[str, str]]:
    """{band: (the colour's name, #rrggbb)}, thinnest band first."""
    return {key: COLOURS[i % len(COLOURS)] for i, key in enumerate(sorted(keys))}


def legend(counts: dict[tuple[float, str], int], bands: list) -> list[tuple[str, str, str]]:
    """[(#rrggbb, colour name, "Beyaz 0,8 mm · 14 edges")] of the bands on the model."""
    colours = colour_of(counts)
    return [(colours[key][1], tr(colours[key][0]), tr("{band}: {count} edges", band=band_name(key, bands), count=count))
            for key, count in sorted(counts.items())]


# ------------------------------------------------------------------------------------------------ the strips
def _strip(obj: Any, faces: list[tuple[Any, str]], colour: str) -> Any:
    """The banded faces of one board (and their outlines) in one colour, in the frame of the board's view."""
    import FreeCAD
    from pivy import coin
    rgb = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    back = obj.Placement.inverse()
    root = coin.SoSeparator()
    pick = coin.SoPickStyle()
    pick.style = coin.SoPickStyle.UNPICKABLE            # a click goes to the board, as always
    root.addChild(pick)
    light = coin.SoLightModel()
    light.model = coin.SoLightModel.BASE_COLOR
    root.addChild(light)
    material = coin.SoMaterial()
    material.diffuseColor.setValue(*rgb)
    material.transparency.setValue(0.0)
    root.addChild(material)
    binding = coin.SoMaterialBinding()
    binding.value = coin.SoMaterialBinding.OVERALL
    root.addChild(binding)
    style = coin.SoDrawStyle()
    style.lineWidth.setValue(LINE)
    root.addChild(style)
    for face, side in faces:
        out = FreeCAD.Vector(*(LIFT * (1 if side[1] == "+" else -1) if axis == side[0] else 0.0 for axis in "XYZ"))

        def local(point: Any, out: Any = out) -> list[float]:
            return list(back.multVec(point + out))
        points, triangles = face.tessellate(0.5)
        part = coin.SoSeparator()
        coordinates = coin.SoCoordinate3()
        coordinates.point.setValues(0, len(points), [local(p) for p in points])
        part.addChild(coordinates)
        flat = coin.SoIndexedFaceSet()
        index = [i for triangle in triangles for i in (*triangle, -1)]
        flat.coordIndex.setValues(0, len(index), index)
        part.addChild(flat)
        outline = [local(v.Point) for v in face.OuterWire.OrderedVertexes]
        if len(outline) > 1:
            outline.append(outline[0])
            line = coin.SoSeparator()
            corners = coin.SoCoordinate3()
            corners.point.setValues(0, len(outline), outline)
            line.addChild(corners)
            lines = coin.SoLineSet()
            lines.numVertices.setValue(len(outline))
            line.addChild(lines)
            part.addChild(line)
        root.addChild(part)
    return root


def _boards(doc: Any, bands: list) -> list[tuple[Any, tuple, list]]:
    """[(the shown object, its band, [(banded face, its side)])] of every board of the document that is seen."""
    from mobilya.cad import edge_colors, holes
    from mobilya.cad.cabinets import _spec, cabinet_roots
    from mobilya.ui.xray import _shown
    found = []
    for root in cabinet_roots(doc):
        try:
            parts = _spec(root).placed(root.Placement.Base.z).parts()
        except ValueError:
            continue
        shown = holes.panels(root)
        shown.update(holes.drilled(root))
        for part in parts:
            obj = shown.get(part.role)
            banded = edge_bands.banded_faces(part)
            if obj is None or not banded or not _shown(obj) or obj.Shape.isNull():
                continue
            whole = obj.Shape.BoundBox
            faces = [(face, side) for face in obj.Shape.Faces if (side := edge_colors.side_of(face, whole)) in banded]
            if faces:
                found.append((obj, band_key(part, bands), faces))
    return found


def _take_away() -> None:
    """Every strip and the key off the views."""
    for view, node in _state["nodes"]:
        try:
            index = view.RootNode.findChild(node)
            if index >= 0:
                view.RootNode.removeChild(index)
        except Exception:  # noqa: BLE001 - the board went with a rebuild or its document
            pass
    _state["nodes"] = []
    if _state["key"] is not None:
        try:
            _state["key"].hide()
            _state["key"].deleteLater()
        except RuntimeError:            # it went with its view
            pass
        _state["key"] = None


def _show_key(rows: list[tuple[str, str, str]]) -> None:
    """The key in the top left corner of the 3D view."""
    from html import escape
    from mobilya.ui.qt import QLabel, Qt
    from mobilya.ui.xray import _active_view
    view = _active_view()
    if view is None or not rows or not hasattr(view, "graphicsView"):
        return
    label = QLabel(view.graphicsView())
    label.setObjectName("mobilyaBandKey")
    label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    label.setTextFormat(Qt.TextFormat.RichText)
    label.setStyleSheet("background: white; color: #263445; border: 1px solid #ccd5e0; border-radius: 6px; "
                        "padding: 7px 10px; font-size: 10pt;")
    label.setText("<br>".join([f"<b>{escape(tr('Edge bands'))}</b>"] + [
        f"<span style='color:{colour}'>&#9632;</span> {escape(text)}" for colour, _, text in rows]))
    label.adjustSize()
    label.move(12, 12)
    label.show()
    _state["key"] = label


def _draw(doc: Any, bands: list) -> dict[tuple[float, str], int]:
    """The strips of the document made anew; returns how many edges each band is on."""
    from mobilya.ui import xray
    _take_away()
    boards = _boards(doc, bands)
    counts: dict[tuple[float, str], int] = {}
    for _, key, faces in boards:
        counts[key] = counts.get(key, 0) + len({side for _, side in faces})
    colours = colour_of(counts)
    for obj, key, faces in boards:
        node = _strip(obj, faces, colours[key][1])
        obj.ViewObject.RootNode.addChild(node)
        _state["nodes"].append((obj.ViewObject, node))
    xray.layers().set(LAYER, {key: SEE_THROUGH for key in xray.xray_targets(doc)} if boards else {})
    _show_key(legend(counts, bands))
    return counts


# ------------------------------------------------------------------------------------------------ on and off
def bands_on() -> bool:
    return bool(_state["document"])


def set_bands_shown(app: Any, on: bool) -> bool:
    """The command: the banded edges of the active document shown, or everything as it was; returns the state."""
    import FreeCAD
    from mobilya.ui import xray
    doc = FreeCAD.ActiveDocument
    if on and doc is not None:
        xray._install()                 # its record puts the boards' own look back before a save
        _install()
        counts = _draw(doc, list(app.catalog.edge_bands))
        if counts:
            _state["document"] = doc.Name
            app._message(tr("Banded edges: {bands}.", bands="; ".join(
                f"{name}: {text}" for _, name, text in legend(counts, list(app.catalog.edge_bands)))), True)
        else:
            _end()
            app._message(tr("No edge of this project is banded."), False)
    else:
        _end()
    xray._sync(COMMAND, bands_on())
    return bands_on()


def _end() -> None:
    from mobilya.ui import xray
    _state["document"] = ""
    _take_away()
    xray.layers().set(LAYER, {})


def _again() -> None:
    """A moment after a change of the model: the strips where the edges are now."""
    if not bands_on():
        return
    if _state["timer"] is None:
        from mobilya.ui.qt import QTimer
        timer = _state["timer"] = QTimer()
        timer.setSingleShot(True)
        timer.setInterval(SETTLE)
        timer.timeout.connect(_redraw)
    _state["timer"].start()


def _redraw() -> None:
    import FreeCAD
    from mobilya.ui import workbench, xray
    doc = FreeCAD.ActiveDocument
    if not bands_on() or doc is None:
        return
    if xray.layers().saving:
        _again()
        return
    try:
        _state["document"] = doc.Name
        _draw(doc, list(workbench.app().catalog.edge_bands))
    except Exception:  # noqa: BLE001 - a view helper never stands in the way of the work
        LOG.exception("The edge bands could not be shown")
        _end()
        xray._sync(COMMAND, False)


class _DocumentObserver:
    def slotRecomputedDocument(self, doc):  # noqa: N802 - FreeCAD API
        _again()

    def slotUndoDocument(self, doc):  # noqa: N802
        _again()

    def slotRedoDocument(self, doc):  # noqa: N802
        _again()

    def slotActivateDocument(self, doc):  # noqa: N802
        _again()

    def slotDeletedDocument(self, doc):  # noqa: N802
        if _state["document"] == doc.Name:
            from mobilya.ui import xray
            _end()
            xray._sync(COMMAND, False)


class _ViewObserver:
    def slotChangedObject(self, view, prop):  # noqa: N802 - a part hidden or shown (the doors' box in the panel)
        if prop == "Visibility":
            _again()


def _install() -> None:
    if _state["observers"] is not None:
        return
    import FreeCAD
    import FreeCADGui
    observers = (_DocumentObserver(), _ViewObserver())
    FreeCAD.addDocumentObserver(observers[0])
    FreeCADGui.addDocumentObserver(observers[1])
    _state["observers"] = observers


__all__ = ["COLOURS", "bands_on", "legend", "set_bands_shown"]
