"""Native FreeCAD TechDraw pages (stage E5): a cabinet, a solid-wood piece or the whole project.

Each page has an A3 landscape template with its title block filled from the project, a projection
group (front, top, side; first-angle projection as in ISO) at a standard scale and a few key
dimensions (overall width and height on the front view, depth on the side view) on the left, and
(E+) an isometric view of the same source on the right above the title block, at its own scale and
captioned "Perspektif görünüm" (``page_layout`` keeps the two apart and off the title block).
Everything is a normal TechDraw object: the user edits it and exports it with FreeCAD's own
SVG/PDF/DXF commands.

A cabinet or piece page follows the model (its source is the cabinet's ``App::Part``). The project
page shows every cabinet, worktop and piece where it stands, from a hidden snapshot compound
(``Mobilya_DrawingSource``) made when the page is created; after model changes, make a new page.

TechDraw computes views in the background; dimensions are added once the front view has its
geometry (the GUI's event loop runs meanwhile, at most a few seconds). Without TechDraw, or
without the GUI, the caller gets a clear message instead of a half-made page.
"""
from datetime import date
import logging
import os
import time
from typing import Any

from mobilya.i18n import tr
from .document_ops import document

LOG = logging.getLogger("mobilya")
TEMPLATE = "A3_Landscape_TD.svg"
TRANSACTIONS = ("Create drawing page",)
# Page millimetres, origin at the lower left (TechDraw). The template's working space is 10…410 × 10…287
# and its title block 220…410 × 10…70 (lower right).
PAGE_AREA = (250.0, 262.0)       # mm on the A3 sheet for the three views and their dimensions (left part)
AREA_CENTRE = (140.0, 148.0)     # centre of that area
ISO_AREA = (128.0, 196.0)        # E+: the isometric view, right of the views and above the title block
ISO_CENTRE = (340.0, 176.0)
TITLE_BLOCK = (220.0, 10.0, 410.0, 70.0)
GAP = 25.0                       # between projected views, mm on paper
LABEL_OFFSET = 8.0               # dimension text outside the view, mm on paper
STANDARD_SCALES = (1, 2, 5, 10, 15, 20, 25, 50, 100)
GEOMETRY_TIMEOUT = 15.0          # seconds to wait for TechDraw's background computation


class TechDrawMissing(RuntimeError):
    pass


def available() -> bool:
    try:
        import TechDraw  # noqa: F401
    except ImportError:
        return False
    return True


def choose_scale(width: float, height: float, depth: float) -> int:
    """Largest standard scale at which front, top and side views fit on the sheet."""
    for denominator in STANDARD_SCALES:
        across = (width + depth) / denominator + GAP + 2 * LABEL_OFFSET
        down = (height + depth) / denominator + GAP + 2 * LABEL_OFFSET
        if across <= PAGE_AREA[0] and down <= PAGE_AREA[1]:
            return denominator
    return STANDARD_SCALES[-1]


ISOMETRIC = (1.0, -1.0, 1.0)     # FreeCAD's isometric: the front, the right side and the top


def iso_extent(width: float, height: float, depth: float) -> tuple[float, float]:
    """Width and height (model mm) of a box of this size in the isometric view."""
    return (width + depth) / 2 ** 0.5, (width + depth) / 6 ** 0.5 + height * 2 / 6 ** 0.5


def iso_scale(width: float, height: float, depth: float) -> int:
    """Largest standard scale at which the isometric view fits its area (with room for its caption)."""
    across, down = iso_extent(width, height, depth)
    for denominator in STANDARD_SCALES:
        if across / denominator <= ISO_AREA[0] and down / denominator + 2 * LABEL_OFFSET <= ISO_AREA[1]:
            return denominator
    return STANDARD_SCALES[-1]


def group_anchor(width: float, height: float, depth: float, denominator: int) -> tuple[float, float]:
    """Page position of the front view's centre: the three views centred in their area."""
    w, h, d = width / denominator, height / denominator, depth / denominator
    return AREA_CENTRE[0] - (w + GAP + d) / 2 + w / 2, AREA_CENTRE[1] + (h + GAP + d) / 2 - h / 2


def page_layout(width: float, height: float, depth: float) -> dict[str, tuple]:
    """(x0, y0, x1, y1) page rectangles of the front, top and side views (with room for their dimensions),
    the isometric view (with its caption) and the title block; and the two scales."""
    denominator = choose_scale(width, height, depth)
    w, h, d = width / denominator, height / denominator, depth / denominator
    x, y = group_anchor(width, height, depth, denominator)
    m = LABEL_OFFSET

    def around(cx: float, cy: float, sx: float, sy: float) -> tuple[float, float, float, float]:
        return cx - sx / 2 - m, cy - sy / 2 - m, cx + sx / 2 + m, cy + sy / 2 + m
    iso = iso_scale(width, height, depth)
    across, down = (v / iso for v in iso_extent(width, height, depth))
    return {"front": around(x, y, w, h), "top": around(x, y - h / 2 - GAP - d / 2, w, d),
            "side": around(x + w / 2 + GAP + d / 2, y, d, h),
            "isometric": (ISO_CENTRE[0] - across / 2, ISO_CENTRE[1] - down / 2, ISO_CENTRE[0] + across / 2,
                          ISO_CENTRE[1] + down / 2 + m),
            "title_block": TITLE_BLOCK, "scale": (denominator, iso)}


TEMPLATE_FOLDERS = ("", "ISO")     # FreeCAD 1.0 keeps the templates in Templates, 1.1 in Templates/ISO


def _template_path() -> str:
    import FreeCAD
    base = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates")
    for folder in TEMPLATE_FOLDERS:
        path = os.path.join(base, folder, TEMPLATE)
        if os.path.isfile(path):
            return path
    raise TechDrawMissing(tr("The TechDraw page template {name} was not found.", name=TEMPLATE))


TITLE_ALIASES = {"DrawingNumber": ("DrawingNumber", "drawing_number")}   # FreeCAD 1.0 / 1.1 template field names


def _fill_title(template: Any, values: dict[str, str]) -> None:
    texts = dict(template.EditableTexts)
    for key, value in values.items():
        for name in TITLE_ALIASES.get(key, (key,)):
            if name in texts:
                texts[name] = value
    template.EditableTexts = texts


def _vertices(view: Any) -> list:
    points = []
    index = 0
    while True:
        try:
            points.append(view.getVertexByIndex(index).Point)
        except (ValueError, RuntimeError, AttributeError):
            return points
        index += 1


def _wait_for_geometry(doc: Any, view: Any) -> list:
    """Let TechDraw finish the hidden-line removal; returns the view's vertices ([] on timeout)."""
    try:
        from mobilya.ui.qt import QApplication
    except ImportError:   # pragma: no cover - no Qt at all
        return _vertices(view)
    started = time.monotonic()
    while time.monotonic() - started < GEOMETRY_TIMEOUT:
        QApplication.processEvents()
        points = _vertices(view)
        if points:
            return points
        time.sleep(0.03)
    return []


def _dimension(doc: Any, page: Any, view: Any, points: list, kind: str, label: tuple[float, float] = (0.0, 0.0)
               ) -> Any | None:
    """An overall DistanceX/DistanceY dimension between the extreme vertices of a view."""
    if len(points) < 2:
        return None
    coordinate = (lambda p: p.x) if kind == "DistanceX" else (lambda p: p.y)
    values = [coordinate(p) for p in points]
    low, high = values.index(min(values)), values.index(max(values))
    if abs(values[high] - values[low]) < 1e-6:
        return None
    dimension = doc.addObject("TechDraw::DrawViewDimension", "Dimension")
    dimension.Type = kind
    dimension.MeasureType = "Projected"
    dimension.References2D = [(view, f"Vertex{low}"), (view, f"Vertex{high}")]
    page.addView(dimension)
    dimension.X, dimension.Y = label      # the text beside the view, not across its middle
    return dimension


def _size(shapes: list) -> tuple[float, float, float]:
    boxes = [s.BoundBox for s in shapes if not s.isNull()]
    if not boxes:
        return 1.0, 1.0, 1.0
    return (max(b.XMax for b in boxes) - min(b.XMin for b in boxes),
            max(b.YMax for b in boxes) - min(b.YMin for b in boxes),
            max(b.ZMax for b in boxes) - min(b.ZMin for b in boxes))


def make_page(doc: Any, sources: list, title: str, subtitle: str, number: str, author: str = "",
              snapshot: bool = False, direction: tuple[float, float, float] = ISOMETRIC) -> dict[str, Any]:
    """Page, template, projection group, dimensions and the isometric view in one transaction (one Undo step).

    With ``snapshot`` the sources are first copied, in place, into one hidden static compound.
    """
    import Part
    if not available():
        raise TechDrawMissing(tr("TechDraw is not available in this FreeCAD; use the drawing PDF instead."))
    shapes = [Part.getShape(obj) for obj in sources]
    width, depth, height = _size(shapes)
    denominator = choose_scale(width, height, depth)
    doc.openTransaction(tr("Create drawing page"))
    try:
        if snapshot:
            sources = [_snapshot(doc, sources)]
        page = doc.addObject("TechDraw::DrawPage", "MobilyaPage")
        page.Label = f"{number} {title}".strip()[:100]
        template = doc.addObject("TechDraw::DrawSVGTemplate", "MobilyaTemplate")
        template.Template = _template_path()
        page.Template = template
        _fill_title(template, {"FC-Title": title, "Subtitle": subtitle, "DrawingNumber": number,
                               "CreationDate": f"{date.today():%d.%m.%Y}", "scale": f"1:{denominator}",
                               "AuthorName": author or "FreeCAD Freeniture", "SheetNumber": "1/1",
                               "SupervisorName": "", "CheckDate": "", "Weight": ""})
        group = doc.addObject("TechDraw::DrawProjGroup", "MobilyaViews")
        page.addView(group)
        group.Source = sources
        choices = group.getEnumerationsOfProperty("ProjectionType") or []
        group.ProjectionType = next((c for c in choices if c.casefold().startswith("first")), group.ProjectionType)
        group.ScaleType = "Custom"
        group.Scale = 1.0 / denominator
        # First angle: the top view below the front view, the view from the left on its right.
        w, h = width / denominator, height / denominator
        group.X, group.Y = group_anchor(width, height, depth, denominator)
        group.spacingX = GAP
        group.spacingY = GAP
        group.AutoDistribute = True
        front = group.addProjection("Front")
        group.addProjection("Top")
        side = group.addProjection("Left")       # first angle: the view from the left stands on the right
        iso = _isometric(doc, page, sources, width, height, depth, direction)
        doc.recompute()
        dimensions = []
        points = _wait_for_geometry(doc, front)
        if points:
            dimensions += [d for d in (
                _dimension(doc, page, front, points, "DistanceX", (0.0, h / 2 + LABEL_OFFSET)),
                _dimension(doc, page, front, points, "DistanceY", (-(w / 2 + LABEL_OFFSET), 0.0))) if d]
            side_points = _wait_for_geometry(doc, side)
            depth_dimension = _dimension(doc, page, side, side_points, "DistanceX", (0.0, h / 2 + LABEL_OFFSET))
            if depth_dimension:
                dimensions.append(depth_dimension)
        doc.recompute()
        doc.commitTransaction()
    except Exception:
        doc.abortTransaction()
        raise
    return {"page": page.Name, "label": page.Label, "scale": denominator, "dimensions": len(dimensions),
            "values": [round(d.getRawValue(), 1) for d in dimensions if hasattr(d, "getRawValue")],
            "size": [round(width, 1), round(depth, 1), round(height, 1)], "isometric": iso.Name,
            "iso_scale": round(1 / iso.Scale)}


def _isometric(doc: Any, page: Any, sources: list, width: float, height: float, depth: float,
               direction: tuple[float, float, float]) -> Any:
    """E+: the source seen from the front, a side and above, right of the views (hidden lines left out)."""
    import FreeCAD
    view = doc.addObject("TechDraw::DrawViewPart", "MobilyaIsometric")
    page.addView(view)
    view.Source = sources
    view.Direction = FreeCAD.Vector(*direction)
    right = FreeCAD.Vector(0, 0, 1).cross(FreeCAD.Vector(*direction))     # keeps Z up on the paper
    if "XDirection" in view.PropertiesList:
        view.XDirection = right
    view.ScaleType = "Custom"
    view.Scale = 1.0 / iso_scale(width, height, depth)
    view.X, view.Y = ISO_CENTRE
    view.Label = tr("Perspective view")
    if "Caption" in view.PropertiesList:
        view.Caption = tr("Perspective view (isometric, 1:{scale})", scale=round(1 / view.Scale))
    return view


def _snapshot(doc: Any, objects: list) -> Any:
    """A hidden static compound of the whole project in place (the project page's source)."""
    import Part
    shapes = [Part.getShape(obj) for obj in objects]
    shapes = [shape for shape in shapes if not shape.isNull()]
    source = doc.addObject("Part::Feature", "Mobilya_DrawingSource")
    source.Shape = Part.makeCompound(shapes)
    source.addProperty("App::PropertyString", "FurnitureKind", "Furniture")
    source.FurnitureKind = "drawing_source"
    source.Label = tr("Drawing source (snapshot)")
    if getattr(source, "ViewObject", None) is not None:
        source.ViewObject.Visibility = False
    return source


def create_page(document_name: str, kind: str, name: str | None, project: str, code: str, author: str = ""
                ) -> dict[str, Any]:
    """``kind``: "cabinet" or "solid" (``name`` is the root object), "project" or (K+) "room"."""
    from .cabinets import cabinet_roots
    from .solid.pieces import roots as solid_roots
    from . import worktops
    if kind == "room":          # K+: the kitchen's plan and wall elevations
        return create_room_page(document_name, project, code, author)
    doc = document(document_name)
    if kind in ("cabinet", "solid"):
        root = doc.getObject(name or "")
        if root is None:
            raise RuntimeError(tr("Select a cabinet or piece first."))
        part = f"{code}" if code else ""
        direction = ISOMETRIC
        if kind == "cabinet":       # an L corner unit is seen from its open (door) side, as on the PDF
            from mobilya.services.pictorial import cabinet_direction
            from .cabinets import _spec
            direction = cabinet_direction(_spec(root))
        return make_page(doc, [root], root.Label, project, part, author, direction=direction)
    from .bound import roots as bound_roots
    objects = cabinet_roots(doc) + solid_roots(doc) + bound_roots(doc)      # BP1: bound parts too
    worktop_root = next((obj for obj in doc.Objects if getattr(obj, "FurnitureKind", "") == "worktops"), None)
    if worktop_root is not None and worktops.shown(doc):
        objects.append(worktop_root)
    if not objects:
        raise RuntimeError(tr("There is no cabinet to export."))
    return make_page(doc, objects, project or tr("Furniture project"), tr("Whole project"), code, author, snapshot=True)


# --- K+: the room page (plan and wall elevations) ---------------------------------------------------
ROOM_AREA = (15.0, 76.0, 405.0, 282.0)     # page mm for the views: the whole width above the title block
ROOM_GAP = 12.0                            # between the views of the room page
CAPTION = 8.0                              # room under each view for its caption


def room_page_layout(sizes: list[tuple[float, float]]) -> tuple[int, list[tuple[float, float]]]:
    """(scale denominator, page centre of every view): the views (model width × height in mm) packed in rows,
    left to right and top down, at the largest standard scale where all of them fit above the title block."""
    x0, y0, x1, y1 = ROOM_AREA
    width, height = x1 - x0, y1 - y0
    centres: list[tuple[float, float]] = []
    for denominator in STANDARD_SCALES:
        boxes = [(w / denominator + 2 * LABEL_OFFSET, h / denominator + 2 * LABEL_OFFSET + CAPTION) for w, h in sizes]
        rows: list[list[int]] = [[]]
        used = 0.0
        for index, (bw, _) in enumerate(boxes):
            if rows[-1] and used + ROOM_GAP + bw > width:
                rows.append([])
                used = 0.0
            used += bw + (ROOM_GAP if rows[-1] else 0.0)
            rows[-1].append(index)
        heights = [max(boxes[i][1] for i in row) for row in rows]
        fits = all(sum(boxes[i][0] for i in row) + ROOM_GAP * (len(row) - 1) <= width + 1e-6 for row in rows) \
            and sum(heights) + ROOM_GAP * (len(rows) - 1) <= height + 1e-6
        centres = [(0.0, 0.0)] * len(sizes)
        top = y1
        for row, row_height in zip(rows, heights):
            left = x0
            for index in row:
                bw, bh = boxes[index]
                centres[index] = (left + bw / 2, top - (bh - CAPTION) / 2)
                left += bw + ROOM_GAP
            top -= row_height + ROOM_GAP
        if fits:
            return denominator, centres
    return STANDARD_SCALES[-1], centres


def room_views(room: Any, models: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """What the room page shows (no FreeCAD): the plan, every wall that has units or openings, and every
    island or peninsula seen from its front, each with its direction, size and units."""
    import math
    from mobilya.domain.kitchen import attachment, footprint, free_runs, spec_of
    points = [p for n in range(1, len(room.walls) + 1) for p in room.outline(n)]
    points += [p for m in models for polygon in footprint(m) for p in polygon]
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    views = [{"kind": "plan", "title": tr("Plan (seen from above)"), "size": (max(xs) - min(xs), max(ys) - min(ys)),
              "direction": (0.0, 0.0, 1.0), "x_direction": (1.0, 0.0, 0.0), "units": [m["name"] for m in models]}]
    for frame in room.frames():
        units = [m["name"] for m in models if (a := attachment(room, m)) is not None and a.wall == frame.number]
        if not units and not room.on_wall(frame.number):
            continue
        (dx, dy), (nx, ny) = frame.direction, frame.outward
        views.append({"kind": "wall", "wall": frame.number,
                      "title": tr("Wall {number} seen from the room", number=frame.number),
                      "size": (frame.length, frame.height), "direction": (-nx, -ny, 0.0),
                      "x_direction": (dx, dy, 0.0), "units": units})
    for run in free_runs(room, models):
        a = math.radians(run.rotation)
        length = 0.0
        high = 0.0
        for unit in run.units:
            spec = spec_of(unit.model)
            length += spec.width + spec.outer_left + spec.outer_right
            high = max(high, spec.height + spec.worktop_thickness)
        title = tr("Island seen from the front") if run.kind == "island" else tr("Peninsula seen from the front")
        views.append({"kind": run.kind, "title": title, "size": (length, high),
                      "direction": (math.sin(a), -math.cos(a), 0.0), "x_direction": (math.cos(a), math.sin(a), 0.0),
                      "units": [u.name for u in run.units]})
    return views


def _wall_plate(room: Any, number: int) -> Any:
    """The inner face of a wall as a 1 mm plate with its windows, doors and niches cut out (what an elevation
    shows of the wall: its true inner length)."""
    import FreeCAD
    import Part
    from mobilya.domain.room import CUT_KINDS
    from .room import _wall_box
    frame = room.frame(number)
    plate = Part.makeBox(frame.length, 1.0, frame.height)
    x, y = frame.point(0.0)
    plate.Placement = FreeCAD.Placement(FreeCAD.Vector(x, y, 0.0), FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1),
                                                                                       frame.angle))
    cuts = []
    for opening in room.on_wall(number, CUT_KINDS):
        low, high = opening.z_range(frame.height)
        cuts.append(_wall_box(room, opening, -1.0, 2.0, low - (1.0 if low <= 1e-6 else 0.0),
                              high + (1.0 if high >= frame.height - 1e-6 else 0.0)))
    if cuts:
        plate = plate.cut(cuts[0].multiFuse(cuts[1:]) if len(cuts) > 1 else cuts[0])
    return plate


def create_room_page(document_name: str, project: str, code: str, author: str = "") -> dict[str, Any]:
    """K+: a native TechDraw page of the kitchen: the plan and the wall (and island) elevations at one standard
    scale, each with its overall dimensions, the title block filled; one transaction (one Undo step)."""
    import FreeCAD
    import Part
    from . import room as room_model, worktops
    from .cabinets import cabinet_roots
    if not available():
        raise TechDrawMissing(tr("TechDraw is not available in this FreeCAD; use the drawing PDF instead."))
    doc = document(document_name)
    root = room_model.container(doc)
    if root is None:
        raise RuntimeError(tr("There is no room to draw: create the room first."))
    room = room_model.read(root)
    models = worktops.models(doc)
    roots = {r.Name: r for r in cabinet_roots(doc)}
    pieces = {p.role: p for p in worktops.pieces_of(doc)}      # the document's numbers
    boards = worktops.objects(doc)
    cut = worktops.cuts(doc)
    shown = {role: cut.get(role, box) for role, box in boards.items()}
    views = room_views(room, models)
    denominator, centres = room_page_layout([v["size"] for v in views])
    doc.openTransaction(tr("Create drawing page"))
    try:
        page = doc.addObject("TechDraw::DrawPage", "MobilyaRoomPage")
        page.Label = f"{code} {tr('Room drawing')}".strip()[:100]
        template = doc.addObject("TechDraw::DrawSVGTemplate", "MobilyaTemplate")
        template.Template = _template_path()
        page.Template = template
        _fill_title(template, {"FC-Title": project or tr("Furniture project"),
                               "Subtitle": tr("Room plan and wall elevations"), "DrawingNumber": code,
                               "CreationDate": f"{date.today():%d.%m.%Y}", "scale": f"1:{denominator}",
                               "AuthorName": author or "FreeCAD Freeniture", "SheetNumber": "1/1",
                               "SupervisorName": "", "CheckDate": "", "Weight": ""})
        made = []
        for view, centre in zip(views, centres):
            shapes = []
            if view["kind"] == "plan":
                shapes += [Part.getShape(o) for o in room_model.wall_objects(doc)]
            elif view["kind"] == "wall":
                shapes.append(_wall_plate(room, view["wall"]))
            units = set(view["units"])
            shapes += [Part.getShape(roots[name]) for name in view["units"] if name in roots]
            shapes += [shown[role].Shape for role, piece in pieces.items()
                       if role in shown and units & set(piece.units)]
            shapes = [s for s in shapes if not s.isNull()]
            source = doc.addObject("Part::Feature", "Mobilya_RoomSource")
            source.Shape = Part.makeCompound(shapes)
            source.addProperty("App::PropertyString", "FurnitureKind", "Furniture")
            source.FurnitureKind = "drawing_source"
            source.Label = tr("Drawing source (snapshot)")
            if getattr(source, "ViewObject", None) is not None:
                source.ViewObject.Visibility = False
            part = doc.addObject("TechDraw::DrawViewPart", "MobilyaRoomView")
            page.addView(part)
            part.Source = [source]
            part.Direction = FreeCAD.Vector(*view["direction"])
            if "XDirection" in part.PropertiesList:
                part.XDirection = FreeCAD.Vector(*view["x_direction"])
            part.ScaleType = "Custom"
            part.Scale = 1.0 / denominator
            part.X, part.Y = centre
            part.Label = view["title"]
            if "Caption" in part.PropertiesList:
                part.Caption = view["title"]
            made.append((part, view))
        doc.recompute()
        dimensions = []
        for part, view in made:
            points = _wait_for_geometry(doc, part)
            w, h = (v / denominator for v in view["size"])
            dimension = _dimension(doc, page, part, points, "DistanceX", (0.0, h / 2 + LABEL_OFFSET))
            if dimension:
                dimensions.append(dimension)
            if view["kind"] in ("plan", "wall"):
                dimension = _dimension(doc, page, part, points, "DistanceY", (-(w / 2 + LABEL_OFFSET), 0.0))
                if dimension:
                    dimensions.append(dimension)
        doc.recompute()
        doc.commitTransaction()
    except Exception:
        doc.abortTransaction()
        raise
    return {"page": page.Name, "label": page.Label, "scale": denominator, "views": len(made),
            "dimensions": len(dimensions),
            "values": [round(d.getRawValue(), 1) for d in dimensions if hasattr(d, "getRawValue")]}
