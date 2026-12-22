"""Assembly guide PDF (montaj kılavuzu, November 2026): A4 portrait, for anyone who puts the cabinet together.

For every cabinet: a cover (the module's name and picture, what is needed: the tools, every screw and fitting with
its picture and number, how many people), the parts list, then the steps from the bottom up, two to a page. In a
step's picture the parts mounted in it are orange and lifted a little off their place with an arrow to it, the
parts already there in their own colours, the holes of the joints made in it in their family's colour; a joint is
shown close up in a magnifying circle. Beside the picture the screws and fittings of the step (their pictures and
how many) and the tools. A step that needs two or three people says so, and why. The drawers are put together on
their own, just before they are slid in. What the guide says comes from ``services.assembly``.
"""
from dataclasses import dataclass
from datetime import datetime
import math
from pathlib import Path
from typing import Any

from mobilya.domain.material_names import shown as material_label
from mobilya import units
from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.services.assembly import TOOL_NAMES, Guide, Step, _closing
from mobilya.services.exploded import exploded_holes, explode_drawer
from mobilya.services.pictorial import CABINET_COLORS, FITTING_COLORS, Camera, _hex, box, cabinet_direction, \
    cylinder, picture
from mobilya.ui.drawing_pdf import DPI, PX_PER_MM
from mobilya.ui.exploded_pdf import _font, _mapper, hole_solids
from mobilya.ui.pdf_files import publish, temporary_pdf
from mobilya.ui.pictorial_paint import paint_pictorial
from mobilya.ui.qt import (
    QBrush, QColor, QLinearGradient, QMarginsF, QPageLayout, QPageSize, QPainter, QPainterPath, QPdfWriter, QPen,
    QPointF, QPolygonF, QRadialGradient, QRectF, Qt,
)

PAGE_W, PAGE_H, MARGIN = 210.0, 297.0, 10.0
TEXT = QColor("#263445")
MUTED = QColor("#697b8f")
ACCENT = QColor("#205d90")
NEW = ("#f6a43c", "#b8651a")            # the parts mounted in the step
ARROW = QColor("#c25f0e")
GLYPH = QColor("#4a5260")
STEEL = QColor("#b7bec8")
WOOD = QColor("#d9bf8f")
ZOOM = 3.5                               # the close-up's magnification
NOTE_INK, NOTE_PAPER, NOTE_EDGE = QColor("#3d3a1e"), QColor("#fff7d6"), QColor("#e2cf86")   # the user's own notes
LIFTS = {"sides": ("x", 0.32), "panels": ("x", 0.32), "partitions": ("z", 0.3), "top": ("z", 0.28),
         "back": ("y", 0.6), "fixed": ("y", -0.6), "shelves": ("y", -0.6), "drawers": ("y", -0.6),
         "doors": ("y", -0.55), "bottom": ("z", 0.25), "head": ("y", 0.3), "clip": ("y", -0.4)}
# Version 5: a step is drawn as the cabinet lies in it: where the picture's right, back and up are in the cabinet.
LIES = {"front": ((1, 0, 0), (0, 0, -1), (0, 1, 0)), "back": ((1, 0, 0), (0, 0, 1), (0, -1, 0)),
        "left": ((0, 0, -1), (0, 1, 0), (1, 0, 0)), "right": ((0, 0, 1), (0, 1, 0), (-1, 0, 0)),
        "head": ((-1, 0, 0), (0, 1, 0), (0, 0, -1))}
WAY_LIFTS = (0.32, 0.5, 0.28)            # a board pushed in along X, Y, Z: this share of the width, depth, height away


def _mm(value: float) -> float:
    return value * PX_PER_MM


# --- the pictures of a step -----------------------------------------------------------------------------------------

@dataclass(frozen=True)
class _Placed:
    role: str
    offset: tuple[float, float, float]


def _lift(guide: Guide, step: Step, role: str) -> tuple[float, float, float]:
    """How far a part mounted in the step is drawn off its place (towards where it comes from)."""
    way = dict(step.ways).get(role)
    if not step.lifted or (way is None and step.stage not in LIFTS):
        return (0.0, 0.0, 0.0)
    cabinet = guide.cabinet
    axis, share = LIFTS.get(step.stage, ("z", 0.0))
    width, depth, height = (float(cabinet.width), float(cabinet.depth), float(cabinet.height))
    if way is not None:                     # December 2026: drawn where its joints let it come from
        index, sign = way
        offset = [0.0, 0.0, 0.0]
        offset[index] = -sign * WAY_LIFTS[index] * (width, depth, height)[index]
        return tuple(offset)
    if step.stage == "back" and cabinet.back_type == "groove":
        boards = {p.role: p for p in cabinet.parts()}
        axis, share = ("z", 0.45) if "top" in _closing(cabinet, boards) else ("x", 0.6)
    if axis == "x":
        part = next(p for p in cabinet.parts() if p.role == role)
        middle = part.position[0] + part.size[0] / 2
        return (math.copysign(share * width, middle - width / 2), 0.0, 0.0)
    if axis == "y":
        return (0.0, share * depth, 0.0)
    return (0.0, 0.0, share * height)


def placements(guide: Guide, step: Step | None) -> tuple[dict[str, tuple], set[str]]:
    """(role -> offset of every part drawn, the roles mounted now). ``step`` None: the finished cabinet."""
    cabinet = guide.cabinet
    roles = [p.role for p in cabinet.parts()]
    if step is None:
        return {role: (0.0, 0.0, 0.0) for role in roles}, set()
    if step.drawer:
        kind = next(k for k in guide.drawer_kinds if any(s is step or s == step for s in k.steps))
        drawer = kind.drawers[0]
        offsets = {role: (0.0, 0.0, 0.0) for role in step.done}
        if step.stage == "drawer_box":
            for part in explode_drawer(cabinet, drawer, None, "", 0.45):
                if part.role in step.new:
                    offsets[part.role] = part.offset
        else:
            depth = max(p.size[1] for p in cabinet.parts() if p.role in drawer.roles)
            offsets.update({role: (0.0, -0.6 * depth, 0.0) for role in step.new})
        return offsets, set(step.new)
    if step.stage == "aside":               # December 2026: a group put together beside the cabinet, pulled apart
        return _apart(guide, step), set(step.new)
    offsets = {role: (0.0, 0.0, 0.0) for role in step.done}
    moved = step.new or step.group
    offsets.update({role: _lift(guide, step, role) for role in moved})
    if step.stage == "start":               # the board the others are fixed to stays where it is
        offsets[step.new[0]] = (0.0, 0.0, 0.0)
    return offsets, set(moved)


def _apart(guide: Guide, step: Step) -> dict[str, tuple[float, float, float]]:
    """The boards of a group, one after the other along the axis they are pushed together in."""
    boards = {p.role: p for p in guide.cabinet.parts()}
    axis = step.ways[0][1][0]
    places = sorted({round(boards[role].position[axis], 1) for role in step.new})
    gap = _gap(guide, axis)
    return {role: tuple(places.index(round(boards[role].position[axis], 1)) * gap if k == axis else 0.0
                        for k in range(3)) for role in step.new}


def _gap(guide: Guide, axis: int) -> float:
    cabinet = guide.cabinet
    return 0.6 * WAY_LIFTS[axis] * (float(cabinet.width), float(cabinet.depth), float(cabinet.height))[axis]


def step_solids(guide: Guide, step: Step | None) -> tuple[list, dict[str, tuple], Camera]:
    """The solids of a step's picture (its holes not yet), the offsets, the camera."""
    from mobilya.domain.fittings import fittings
    cabinet = guide.cabinet
    offsets, new = placements(guide, step)
    solids = []
    for board in cabinet.parts():
        if board.role not in offsets:
            continue
        offset = offsets[board.role]
        group = "metal" if board.bought else board.group
        colours = NEW if board.role in new else CABINET_COLORS.get(group, ("#e0ddd6", "#c8c4bb"))
        face, edge = (_hex(c) for c in colours)
        if board.shape or board.bends or board.arc is not None:
            from mobilya.services.pictorial import part_solids
            solids += part_solids(board, face, edge, board.role, offset)
            continue
        low = tuple(p + d for p, d in zip(board.position, offset))
        high = tuple(p + s + d for p, s, d in zip(board.position, board.size, offset))
        solids.append(box(low, high, face, edge, "XYZ".index(board.thickness_axis), board.role))
    for fitting in fittings(cabinet, guide.elevation):
        if fitting.host not in offsets:
            continue
        put_now = step is not None and fitting.kind in step.fittings
        later = step is not None and not put_now and fitting.kind in ("bar", "knob") and step.stage != "finish" \
            and not step.drawer
        if later:
            continue                    # the handles go on in their own step
        offset = offsets[fitting.host]
        color = _hex(NEW[0]) if put_now else (tuple(fitting.tone) if fitting.tone else
                                              _hex(FITTING_COLORS.get(fitting.kind, "#4a4f57")))
        for index, solid in enumerate(s for whole in fitting.solids for s in whole.simple()):
            key = f"{fitting.key}:{index}"
            origin = tuple(o + d for o, d in zip(solid.origin, offset))
            if solid.kind == "box":
                solids.append(box(origin, tuple(o + s for o, s in zip(origin, solid.size)), color, key=key))
            else:
                solids.append(cylinder(origin, solid.direction, solid.size[0], solid.size[1], color, key))
    return solids, offsets, Camera(cabinet_direction(cabinet), LIES.get(step.posture) if step is not None else None)


def paint_step_picture(painter: QPainter, rect: QRectF, guide: Guide, step: Step | None,
                       zoom: bool = True) -> dict:
    """The picture of a step (or of the finished cabinet) in ``rect``, the arrows and the close-up."""
    solids, offsets, camera = step_solids(guide, step)
    holes = []
    if step is not None and step.joints:
        placed = [_Placed(role, offset) for role, offset in offsets.items()]
        wanted = set(step.joints)
        holes = [h for h in exploded_holes(guide.cabinet, placed, guide.elevation) if h.joint in wanted]
    span = max(float(guide.cabinet.width), float(guide.cabinet.height), float(guide.cabinet.depth)) * 1.5
    least = 1.4 * span / max(min(rect.width(), rect.height()) / PX_PER_MM, 1.0)
    image = picture(solids + hole_solids(holes, camera, least), camera=camera)
    drawn = paint_pictorial(painter, rect, image)
    point = _mapper(camera, image.bounds, drawn)
    arrows = 0
    if step is not None and (step.lifted or step.stage == "aside"):
        boards = {p.role: p for p in guide.cabinet.parts()}
        for role in step.new[:8] or step.group[len(step.group) // 2:][:1]:
            offset = offsets.get(role, (0.0, 0.0, 0.0))
            if not any(abs(v) > 1 for v in offset):
                continue
            part = boards[role]
            middle = tuple(p + s / 2 for p, s in zip(part.position, part.size))
            start = point(tuple(m + d for m, d in zip(middle, offset)))
            if step.stage == "aside":       # towards the board before it in the group
                axis = step.ways[0][1][0]
                end = point(tuple(m + d - (0.7 * _gap(guide, axis) if k == axis else 0.0)
                                  for k, (m, d) in enumerate(zip(middle, offset))))
            else:
                end = point(tuple(m + d * 0.15 for m, d in zip(middle, offset)))
            _arrow(painter, start, end)
            arrows += 1
    zoomed = None
    if zoom and step is not None and step.zoom:
        centre = _shown_joint(step, holes, image, camera, least)
        if centre is not None:
            zoomed = _close_up(painter, rect, drawn, image, point(centre))
    return {"picture": drawn, "arrows": arrows, "holes": len(holes), "zoom": zoomed}


def _shown_joint(step: Step, holes: list, image: Any, camera: Camera, least: float) -> tuple | None:
    """Where the close-up looks: the holes of the step's joint that can be seen in the picture, on the boards already
    there when possible; when a board stands in front of them, another joint of the step, one like it first. None: no
    hole of the step can be seen, so there is nothing to show close up."""
    joints: dict[str, list] = {}
    for hole in holes:
        joints.setdefault(hole.joint, []).append(hole)

    def like(joint: str) -> frozenset:
        return frozenset(h.purpose for h in joints.get(joint, ()))
    there = step.new[:1] if step.stage == "start" else step.done
    for joint in sorted(joints, key=lambda j: (j != step.zoom, like(j) != like(step.zoom))):
        seen = [h for h in joints[joint] if _seen(h, image, camera, least)]
        mouths = [h.centre for h in seen if h.role in there and h.role not in step.group] or \
            [h.centre for h in seen if h.role == seen[0].role]
        if mouths:
            return tuple(sum(c[i] for c in mouths) / len(mouths) for i in range(3))
    return None


def _seen(hole: Any, image: Any, camera: Camera, least: float) -> bool:
    """Whether the hole's mouth is what the picture shows at its place: the last thing painted there is as small as the
    mouth (``hole_solids``), not a board."""
    if sum(-d * v for d, v in zip(hole.direction, camera.view)) <= 1e-3:
        return False                    # its face looks away
    x, y = camera.project(hole.centre)
    size = 1.5 * max(hole.diameter, least)
    for polygon in reversed(image.polygons):
        xs, ys = [p[0] for p in polygon.points], [p[1] for p in polygon.points]
        if min(xs) <= x <= max(xs) and min(ys) <= y <= max(ys) and _inside(x, y, polygon.points):
            return max(xs) - min(xs) <= size and max(ys) - min(ys) <= size
    return False


def _inside(x: float, y: float, points: Any) -> bool:
    found = False
    for (ax, ay), (bx, by) in zip(points, (*points[1:], points[0])):
        if (ay > y) != (by > y) and x < (bx - ax) * (y - ay) / (by - ay) + ax:
            found = not found
    return found


def _arrow(painter: QPainter, start: QPointF, end: QPointF) -> None:
    dx, dy = end.x() - start.x(), end.y() - start.y()
    length = math.hypot(dx, dy)
    if length < _mm(3):
        return
    painter.save()
    pen = QPen(ARROW, _mm(0.45))
    pen.setStyle(Qt.PenStyle.DashLine)
    painter.setPen(pen)
    painter.drawLine(start, end)
    ux, uy = dx / length, dy / length
    size = _mm(2.4)
    head = QPolygonF([end, QPointF(end.x() - ux * size - uy * size * 0.55, end.y() - uy * size + ux * size * 0.55),
                      QPointF(end.x() - ux * size + uy * size * 0.55, end.y() - uy * size - ux * size * 0.55)])
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(ARROW))
    painter.drawPolygon(head)
    painter.restore()


def _close_up(painter: QPainter, rect: QRectF, drawn: QRectF, image: Any, anchor: QPointF) -> QRectF:
    """A magnifying circle in the lower corner farther from the joint: the picture round ``anchor`` ``ZOOM`` times."""
    radius = min(_mm(17), rect.height() * 0.24, rect.width() * 0.2)
    left = anchor.x() > rect.center().x()
    centre = QPointF(rect.left() + radius + _mm(2) if left else rect.right() - radius - _mm(2),
                     rect.bottom() - radius - _mm(2))
    painter.save()
    painter.setPen(QPen(ACCENT, _mm(0.35)))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    small = radius / ZOOM
    painter.drawEllipse(anchor, small, small)
    painter.drawLine(QPointF(anchor.x() + (centre.x() - anchor.x()) * small / max(math.hypot(
        centre.x() - anchor.x(), centre.y() - anchor.y()), 1e-6), anchor.y() + (centre.y() - anchor.y()) * small /
        max(math.hypot(centre.x() - anchor.x(), centre.y() - anchor.y()), 1e-6)), centre)
    painter.setBrush(QBrush(QColor("#ffffff")))
    painter.drawEllipse(centre, radius, radius)
    path = QPainterPath()
    path.addEllipse(centre, radius - 1, radius - 1)
    painter.setClipPath(path)
    painter.translate(centre)
    painter.scale(ZOOM, ZOOM)
    painter.translate(-anchor.x(), -anchor.y())
    paint_pictorial(painter, rect, image)
    painter.restore()
    painter.save()
    painter.setPen(QPen(ACCENT, _mm(0.6)))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawEllipse(centre, radius, radius)
    painter.restore()
    return QRectF(centre.x() - radius, centre.y() - radius, 2 * radius, 2 * radius)


# --- small pictures: screws and fittings, tools, people ---------------------------------------------------------------

def paint_glyph(painter: QPainter, rect: QRectF, glyph: str) -> None:
    """A plain picture of a screw, connector or fitting, fitted into ``rect``."""
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    side = min(rect.width(), rect.height())
    c = rect.center()
    u = side / 20                                       # the picture is drawn on a 20 × 20 grid
    pen = QPen(GLYPH, max(u * 0.6, 0.6))
    painter.setPen(pen)

    def r(x, y, w, h):
        return QRectF(c.x() + x * u, c.y() + y * u, w * u, h * u)

    def p(x, y):
        return QPointF(c.x() + x * u, c.y() + y * u)

    if glyph in _CONNECTOR_GLYPHS:              # November 2026: drawn as they look
        _CONNECTOR_GLYPHS[glyph](painter, r, p, u)
    elif glyph == "nail":
        painter.setBrush(QBrush(STEEL))
        painter.drawRect(r(-0.6, -6, 1.2, 14))
        painter.drawRect(r(-2.6, -7.5, 5.2, 1.5))
    elif glyph == "hinge":
        painter.setBrush(QBrush(STEEL))
        painter.drawEllipse(p(-5, 0), 4 * u, 4 * u)
        painter.drawRect(r(-1.5, -1.6, 8.5, 3.2))
        painter.drawRect(r(5.5, -4.5, 3.5, 9))
    elif glyph == "handle":
        painter.setBrush(QBrush(STEEL))
        painter.drawRoundedRect(r(-8, -2.2, 16, 2.6), u, u)
        painter.drawRect(r(-6.5, 0.4, 1.8, 3.5))
        painter.drawRect(r(4.7, 0.4, 1.8, 3.5))
    elif glyph == "slide":
        painter.setBrush(QBrush(STEEL))
        painter.drawRect(r(-9, -2.5, 18, 2.4))
        painter.drawRect(r(-6, 0.3, 15, 2.2))
        for x in (-6, -1, 4):
            painter.drawEllipse(p(x, -1.3), 0.6 * u, 0.6 * u)
    elif glyph == "leg":
        painter.setBrush(QBrush(WOOD))
        painter.drawPolygon(QPolygonF([p(-4, -8), p(4, -8), p(2.2, 8), p(-2.2, 8)]))
        painter.setBrush(QBrush(STEEL))
        painter.drawRect(r(-5, -9.5, 10, 1.6))
    elif glyph == "bumper":
        painter.setBrush(QBrush(QColor("#e8e8e8")))
        painter.drawChord(r(-5, -3, 10, 10), 0, 180 * 16)
    elif glyph == "profile":
        painter.setBrush(QBrush(STEEL))
        painter.drawPolygon(QPolygonF([p(-7, -5), p(-5, -5), p(-5, -1), p(5, -1), p(5, -5), p(7, -5), p(7, 5),
                                       p(5, 5), p(5, 1), p(-5, 1), p(-5, 5), p(-7, 5)]))
    elif glyph == "clip":
        painter.setBrush(QBrush(QColor("#5d6670")))
        painter.drawRect(r(-5, -2, 10, 4))
        painter.drawRect(r(-2, 2, 4, 5))
    else:
        painter.setBrush(QBrush(STEEL))
        painter.drawRoundedRect(r(-6, -4, 12, 8), u, u)
    painter.restore()


# --- November 2026: the connectors as they look (side views, lit from the top left) ------------------------------------
ZINC = ("#eef1f4", "#a9b2bd", "#6f7883")         # light, middle, dark of a die-cast or plated part
BRASS = ("#f6e3a1", "#cfa54a", "#8a6a22")
BEECH = ("#f3dfb6", "#d9b981", "#a9824a")        # a beech dowel
PLASTIC = ("#ffffff", "#e6e8eb", "#b9bec5")
OUTLINE = QColor("#3b4350")


def _shade(painter: QPainter, a: QPointF, b: QPointF, colours: tuple, pen: float) -> None:
    """A metal or wood shading from ``a`` (lit) to ``b`` (in shadow), the outline pen ``pen`` wide."""
    gradient = QLinearGradient(a, b)
    gradient.setColorAt(0.0, QColor(colours[0]))
    gradient.setColorAt(0.45, QColor(colours[1]))
    gradient.setColorAt(1.0, QColor(colours[2]))
    painter.setBrush(QBrush(gradient))
    painter.setPen(QPen(OUTLINE, pen))


def _thread(painter: QPainter, p, x0: float, x1: float, top: float, bottom: float, pitch: float, pen: float) -> None:
    """Thread crests across a shank from ``top`` to ``bottom`` (slanted, as a screw is drawn)."""
    painter.setPen(QPen(OUTLINE, pen * 0.8))
    y = top
    while y < bottom - 1e-6:
        painter.drawLine(p(x0, y), p(x1, y + pitch * 0.45))
        y += pitch


def _pozi(painter: QPainter, p, x: float, y: float, size: float, pen: float) -> None:
    """A cross recess (Pozidriv) seen from above."""
    painter.setPen(QPen(OUTLINE, pen * 1.3))
    painter.drawLine(p(x - size, y), p(x + size, y))
    painter.drawLine(p(x, y - size), p(x, y + size))


def _glyph_screw(painter, r, p, u, confirmat: bool = False) -> None:
    """A countersunk chipboard screw (or a confirmat: a thick neck and a coarse, deep thread, a blunt tip)."""
    pen = max(u * 0.35, 0.5)
    half = 1.75 if confirmat else 1.1           # the core's half width
    crest = 3.0 if confirmat else 2.0           # the thread's half width
    top, neck = -6.0, (-6.0 + 3.5 if confirmat else -6.0)
    _shade(painter, p(-crest, 0), p(crest, 0), ZINC, pen)
    head = QPolygonF([p(-4.6, -9), p(4.6, -9), p(half, top), p(-half, top)])
    painter.drawPolygon(head)                                       # the countersunk head
    if confirmat:
        painter.drawRect(r(-half, top, 2 * half, neck - top))       # the plain neck
    tip = 9.0
    body = QPolygonF([p(-crest, neck), p(crest, neck), p(crest, tip - (2.2 if confirmat else 3.2)),
                      p(1.0 if confirmat else 0.0, tip), p(-1.0 if confirmat else 0.0, tip),
                      p(-crest, tip - (2.2 if confirmat else 3.2))])
    painter.drawPolygon(body)
    _thread(painter, p, -crest, crest, neck + 0.4, tip - 1.2, 2.3 if confirmat else 1.5, pen)
    painter.setPen(QPen(OUTLINE, pen))
    if confirmat:                               # a hex socket shown on the head's top edge
        painter.setBrush(QBrush(QColor(ZINC[2])))
        painter.drawRect(r(-1.4, -9.25, 2.8, 0.9))
    else:
        painter.drawLine(p(-1.4, -9.0), p(1.4, -9.0))


def _glyph_confirmat(painter, r, p, u) -> None:
    _glyph_screw(painter, r, p, u, True)


def _glyph_cam(painter, r, p, u) -> None:
    """A Minifix: the zinc cam housing from above (its cross recess and the arrow that shows where the bolt goes in) and
    beside it the connecting bolt, its ball head towards the cam, its thread for the other board."""
    pen = max(u * 0.35, 0.5)
    centre = p(-4.0, 0)
    gradient = QRadialGradient(p(-5.6, -1.8), 7.0 * u)
    for at, colour in zip((0.0, 0.55, 1.0), ZINC):
        gradient.setColorAt(at, QColor(colour))
    painter.setBrush(QBrush(gradient))
    painter.setPen(QPen(OUTLINE, pen))
    painter.drawEllipse(centre, 5.6 * u, 5.6 * u)
    painter.setBrush(QBrush(QColor(ZINC[2])))
    painter.drawChord(QRectF(centre.x() - 5.6 * u, centre.y() - 5.6 * u, 11.2 * u, 11.2 * u), -30 * 16, 60 * 16)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawEllipse(centre, 3.6 * u, 3.6 * u)
    _pozi(painter, p, -4.0, 0, 1.8, pen)
    painter.setBrush(QBrush(QColor(OUTLINE)))                        # the arrow on the cam's face
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawPolygon(QPolygonF([p(-4.0, -5.1), p(-4.9, -3.9), p(-3.1, -3.9)]))
    _shade(painter, p(0, -1.5), p(0, 1.5), ZINC, pen)
    painter.drawEllipse(p(2.6, 0), 1.25 * u, 1.25 * u)               # the ball head in the cam's mouth
    painter.drawRect(r(3.6, -0.75, 1.6, 1.5))                        # the neck
    painter.drawRect(r(5.2, -1.7, 1.4, 3.4))                         # the collar
    painter.drawRect(r(6.6, -1.35, 3.6, 2.7))                        # the thread for the other board
    painter.setPen(QPen(OUTLINE, pen * 0.8))
    for k in range(4):
        x = 7.0 + k * 0.85
        painter.drawLine(p(x, -1.35), p(x + 0.45, 1.35))


def _glyph_cabineo(painter, r, p, u) -> None:
    """A Lamello Cabineo: its long body (three round lobes in a row, the pocket's three Ø15 holes) with the screw lying
    under it, its head in the body's end."""
    pen = max(u * 0.35, 0.5)
    _shade(painter, p(0, -4), p(0, 4), PLASTIC, pen)
    path = QPainterPath()
    for x in (-5.0, -1.0, 3.0):
        path.addEllipse(p(x, 0), 3.4 * u, 3.4 * u)
    painter.drawPath(path.simplified())
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawEllipse(p(-5.0, 0), 1.4 * u, 1.4 * u)                 # the opening for the hex bit
    _shade(painter, p(0, -1), p(0, 1), ZINC, pen)
    painter.drawRect(r(6.4, -0.8, 3.4, 1.6))                         # the screw out of the body's end
    painter.setPen(QPen(OUTLINE, pen * 0.8))
    for k in range(3):
        x = 6.8 + k * 0.95
        painter.drawLine(p(x, -0.8), p(x + 0.45, 0.8))


def _glyph_dowel(painter, r, p, u) -> None:
    """A fluted beech dowel: straight grooves along it, chamfered ends."""
    pen = max(u * 0.35, 0.5)
    _shade(painter, p(-2.4, 0), p(2.4, 0), BEECH, pen)
    shape = QPolygonF([p(-1.6, -9), p(1.6, -9), p(2.4, -8.1), p(2.4, 8.1), p(1.6, 9), p(-1.6, 9), p(-2.4, 8.1),
                       p(-2.4, -8.1)])
    painter.drawPolygon(shape)
    painter.setPen(QPen(QColor(BEECH[2]), pen * 0.9))
    for x in (-1.2, 0.0, 1.2):
        painter.drawLine(p(x, -7.8), p(x, 7.8))
    painter.setPen(QPen(OUTLINE, pen * 0.7))
    painter.drawLine(p(-2.4, -8.1), p(2.4, -8.1))
    painter.drawLine(p(-2.4, 8.1), p(2.4, 8.1))


def _glyph_cap(painter, r, p, u) -> None:
    """A cover cap from above: a flat round cap with its rim."""
    pen = max(u * 0.35, 0.5)
    gradient = QRadialGradient(p(-1.6, -1.6), 7.5 * u)
    for at, colour in zip((0.0, 0.6, 1.0), PLASTIC):
        gradient.setColorAt(at, QColor(colour))
    painter.setBrush(QBrush(gradient))
    painter.setPen(QPen(OUTLINE, pen))
    painter.drawEllipse(p(0, 0), 6.0 * u, 6.0 * u)
    painter.setPen(QPen(QColor(PLASTIC[2]), pen))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawEllipse(p(0, 0), 4.6 * u, 4.6 * u)


def _glyph_angle(painter, r, p, u) -> None:
    """A two-part angle connector: two L halves meeting in the corner, two screw holes in each leg, the bolt that
    pulls them together."""
    pen = max(u * 0.35, 0.5)
    _shade(painter, p(-6, -6), p(6, 6), PLASTIC, pen)
    painter.drawPolygon(QPolygonF([p(-8, -8), p(-3, -8), p(-3, 3), p(8, 3), p(8, 8), p(-8, 8)]))
    painter.setBrush(QBrush(QColor(PLASTIC[2])))
    painter.drawPolygon(QPolygonF([p(-3, -8), p(-1, -8), p(-1, 1), p(8, 1), p(8, 3), p(-3, 3)]))
    painter.setBrush(QBrush(QColor("#ffffff")))
    for x, y in ((-5.5, -5), (-5.5, 0), (1.5, 5.5), (5.5, 5.5)):
        painter.drawEllipse(p(x, y), 0.9 * u, 0.9 * u)
    _shade(painter, p(-2, -2), p(2, 2), ZINC, pen)
    painter.drawEllipse(p(-5.5, 5.5), 1.4 * u, 1.4 * u)                # the joining bolt in the corner
    _pozi(painter, p, -5.5, 5.5, 0.7, pen)


def _glyph_rafix(painter, r, p, u) -> None:
    """A Rafix housing from above: a round body with its turning cam and the slot for the bolt."""
    pen = max(u * 0.35, 0.5)
    gradient = QRadialGradient(p(-1.5, -1.5), 8 * u)
    for at, colour in zip((0.0, 0.6, 1.0), PLASTIC):
        gradient.setColorAt(at, QColor(colour))
    painter.setBrush(QBrush(gradient))
    painter.setPen(QPen(OUTLINE, pen))
    painter.drawEllipse(p(0, 0), 7.0 * u, 7.0 * u)
    painter.setBrush(QBrush(QColor(PLASTIC[2])))
    painter.drawRect(r(4.0, -1.0, 3.6, 2.0))                          # the bolt's slot
    _shade(painter, p(-2, -2), p(2, 2), ZINC, pen)
    painter.drawEllipse(p(-0.8, 0), 3.0 * u, 3.0 * u)
    _pozi(painter, p, -0.8, 0, 1.6, pen)


def _glyph_insert(painter, r, p, u) -> None:
    """A threaded insert (brass): a collar and a ribbed body, the thread inside."""
    pen = max(u * 0.35, 0.5)
    _shade(painter, p(-3, 0), p(3, 0), BRASS, pen)
    painter.drawRect(r(-4.0, -8.0, 8.0, 2.0))                         # the collar
    painter.drawRect(r(-3.0, -6.0, 6.0, 13.5))                        # the body
    painter.setPen(QPen(QColor(BRASS[2]), pen))
    for k in range(5):
        y = -4.6 + k * 2.6
        painter.drawLine(p(-3.0, y), p(3.0, y + 0.9))
    painter.setPen(QPen(OUTLINE, pen))
    painter.setBrush(QBrush(QColor(BRASS[2])))
    painter.drawRect(r(-1.4, -8.0, 2.8, 1.0))


def _glyph_pin(painter, r, p, u) -> None:
    """A shelf pin: the shank that goes into the Ø5 hole, the shoulder, the rest the shelf lies on."""
    pen = max(u * 0.35, 0.5)
    _shade(painter, p(0, -3), p(0, 3), ZINC, pen)
    painter.drawRoundedRect(r(-8.0, -1.25, 7.0, 2.5), 0.6 * u, 0.6 * u)
    painter.drawRect(r(-1.0, -3.6, 1.6, 7.2))
    painter.drawPolygon(QPolygonF([p(0.6, -2.4), p(7.5, -2.4), p(8.2, -1.6), p(8.2, 0.4), p(0.6, 0.4)]))


_CONNECTOR_GLYPHS = {"screw": _glyph_screw, "confirmat": _glyph_confirmat, "cam": _glyph_cam,
                     "cabineo": _glyph_cabineo, "dowel": _glyph_dowel, "cap": _glyph_cap, "angle": _glyph_angle,
                     "rafix": _glyph_rafix, "insert": _glyph_insert, "pin": _glyph_pin}


# --- November 2026: the package a board comes in ----------------------------------------------------------------------
CARDBOARD = ("#efe2c8", "#9a7a4a")


def pack_words(place: Any) -> str:
    """"Package 2 of 3 · layer 1 of 4"."""
    return tr("Package {package} of {packages} · layer {layer} of {layers}", package=place.package,
              packages=place.packages, layer=place.layer, layers=place.layers)


def paint_package(painter: QPainter, rect: QRectF, place: Any) -> None:
    """The package from above (its inner footprint, the other boards of the layer in grey, the board in the step's
    orange) and beside it the layers from the side, the board's layer marked."""
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    strip = min(rect.width() * 0.16, _mm(3.5))
    gap = _mm(1)
    top_view = QRectF(rect.left(), rect.top(), rect.width() - strip - gap, rect.height())
    fx, fy = place.footprint
    if fx <= 0 or fy <= 0:
        painter.restore()
        return
    scale = min(top_view.width() / fx, top_view.height() / fy)
    box = QRectF(top_view.left(), top_view.top() + (top_view.height() - fy * scale) / 2, fx * scale, fy * scale)
    painter.setPen(QPen(QColor(CARDBOARD[1]), _mm(0.3)))
    painter.setBrush(QBrush(QColor(CARDBOARD[0])))
    painter.drawRect(box)

    def mapped(x: float, y: float, w: float, d: float) -> QRectF:     # the package's Y away from the reader: up
        return QRectF(box.left() + x * scale, box.bottom() - (y + d) * scale, w * scale, d * scale)
    painter.setPen(QPen(QColor("#9aa6b4"), _mm(0.15)))
    painter.setBrush(QBrush(QColor("#dfe4ea")))
    for other in place.others:
        painter.drawRect(mapped(*other))
    painter.setPen(QPen(QColor(NEW[1]), _mm(0.3)))
    painter.setBrush(QBrush(QColor(NEW[0])))
    painter.drawRect(mapped(*place.rect))
    # the layers from the side, the bottom one lowest
    side = QRectF(top_view.right() + gap, box.top(), strip, box.height())
    count = max(place.layers, 1)
    step = side.height() / count
    for index in range(count):
        cell = QRectF(side.left(), side.bottom() - (index + 1) * step, side.width(), step)
        painter.setPen(QPen(QColor(CARDBOARD[1]), _mm(0.15)))
        painter.setBrush(QBrush(QColor(NEW[0]) if index + 1 == place.layer else QColor("#dfe4ea")))
        painter.drawRect(cell.adjusted(0, step * 0.08, 0, -step * 0.08))
    painter.restore()


def _packing(painter: QPainter, rect: QRectF, guide: Guide, step: Step) -> float:
    """November 2026: where the boards of the step are packed: a small drawing of each one's package and layer, its
    package and layer in words. Returns the height used (0: nothing packed, or no room)."""
    found = [(role, guide.pack_of(role)) for role in step.new]
    found = [(role, place) for role, place in found if place is not None]
    row = _mm(12)
    if not found or rect.height() < _mm(6) + row:
        return 0.0
    top = rect.top()
    _text(painter, QRectF(rect.left(), top, rect.width(), _mm(5)), tr("From the packages"), 10, True, ACCENT)
    top += _mm(5.5)
    names = {part.role: part for part in guide.parts}
    drawing = min(_mm(20), rect.width() * 0.38)
    shown = 0
    for role, place in found:
        if top + row > rect.bottom() - (_mm(4) if shown < len(found) - 1 else 0):
            break
        paint_package(painter, QRectF(rect.left(), top + _mm(0.5), drawing, row - _mm(1.5)), place)
        part = names.get(role)
        title = f"{part.number}. {part.name}" if part is not None else role
        words = QRectF(rect.left() + drawing + _mm(1.5), top, rect.width() - drawing - _mm(1.5), row)
        used = _text(painter, words, title, 8, True)
        _text(painter, QRectF(words.left(), top + used, words.width(), row - used), pack_words(place), 7.5,
              colour=MUTED)
        top += row
        shown += 1
    if shown < len(found):
        top += _text(painter, QRectF(rect.left(), top, rect.width(), _mm(4)),
                     tr("and {count} more (the parts list shows every package)", count=len(found) - shown), 7.5,
                     colour=MUTED)
    return top - rect.top()


def paint_tool(painter: QPainter, rect: QRectF, tool: str) -> None:
    """A plain picture of a tool, fitted into ``rect``."""
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    side = min(rect.width(), rect.height())
    c = rect.center()
    u = side / 20
    painter.setPen(QPen(GLYPH, max(u * 0.6, 0.6)))

    def r(x, y, w, h):
        return QRectF(c.x() + x * u, c.y() + y * u, w * u, h * u)

    def p(x, y):
        return QPointF(c.x() + x * u, c.y() + y * u)

    handle = QColor("#e0662f")
    if tool == "screwdriver":
        painter.setBrush(QBrush(handle))
        painter.drawRoundedRect(r(-9, -2.5, 8, 5), 2 * u, 2 * u)
        painter.setBrush(QBrush(STEEL))
        painter.drawRect(r(-1, -0.8, 8, 1.6))
        painter.drawPolygon(QPolygonF([p(7, -0.8), p(9, 0), p(7, 0.8)]))
    elif tool == "drill":
        painter.setBrush(QBrush(handle))
        painter.drawRoundedRect(r(-7, -6, 11, 5.5), 1.5 * u, 1.5 * u)
        painter.drawRect(r(-5.5, -0.5, 4, 7))
        painter.setBrush(QBrush(QColor("#3b4047")))
        painter.drawRect(r(-6.5, 6.5, 6, 2.5))
        painter.setBrush(QBrush(STEEL))
        painter.drawRect(r(4, -4.2, 5, 1.8))
    elif tool == "hex_key":
        painter.setBrush(Qt.BrushStyle.NoBrush)
        pen = QPen(QColor("#3b4047"), 1.8 * u)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.drawLine(p(-6, -7), p(-6, 6))
        painter.drawLine(p(-6, 6), p(6, 6))
    elif tool == "hammer":
        painter.setBrush(QBrush(QColor("#a8763e")))
        painter.drawRect(r(-1, -3, 2, 12))
        painter.setBrush(QBrush(QColor("#5d6670")))
        painter.drawRect(r(-7, -7, 14, 4))
    elif tool == "mallet":
        painter.setBrush(QBrush(QColor("#a8763e")))
        painter.drawRect(r(-1, -2, 2, 11))
        painter.setBrush(QBrush(QColor("#2f3338")))
        painter.drawRoundedRect(r(-7, -8, 14, 6), 2 * u, 2 * u)
    elif tool == "tape":
        painter.setBrush(QBrush(QColor("#f2c230")))
        painter.drawRoundedRect(r(-8, -6, 11, 11), 2 * u, 2 * u)
        painter.drawEllipse(p(-2.5, -0.5), 2 * u, 2 * u)
        painter.setBrush(QBrush(STEEL))
        painter.drawRect(r(3, 3, 6, 1.6))
    elif tool == "level":
        painter.setBrush(QBrush(QColor("#2f8f5b")))
        painter.drawRect(r(-9, -2.5, 18, 5))
        painter.setBrush(QBrush(QColor("#d8f1a8")))
        painter.drawRoundedRect(r(-2.5, -1.5, 5, 3), u, u)
    elif tool == "glue":
        painter.setBrush(QBrush(QColor("#f4f1e6")))
        painter.drawRoundedRect(r(-4, -2, 8, 11), 1.5 * u, 1.5 * u)
        painter.setBrush(QBrush(handle))
        painter.drawPolygon(QPolygonF([p(-2, -2), p(2, -2), p(0.7, -8), p(-0.7, -8)]))
        painter.drawRect(r(-4, 2, 8, 3))
    elif tool == "clamp":
        painter.setBrush(QBrush(STEEL))
        painter.drawRect(r(-9, -7, 17, 1.8))
        painter.setBrush(QBrush(QColor("#3b4047")))
        painter.drawRect(r(-9, -7, 2, 11))
        painter.drawRect(r(2, -8, 2, 12))
        painter.setBrush(QBrush(handle))
        painter.drawRect(r(4, 1.5, 5, 2.5))
    painter.restore()


def paint_person(painter: QPainter, rect: QRectF, colour: QColor = ACCENT) -> None:
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(colour))
    w, h = rect.width(), rect.height()
    painter.drawEllipse(QPointF(rect.center().x(), rect.top() + h * 0.2), w * 0.2, w * 0.2)
    painter.drawRoundedRect(QRectF(rect.left() + w * 0.18, rect.top() + h * 0.42, w * 0.64, h * 0.58), w * 0.25,
                            w * 0.25)
    painter.restore()


def _people(painter: QPainter, rect: QRectF, count: int) -> None:
    """``count`` people, side by side, then "2 people"."""
    size = rect.height()
    for index in range(count):
        paint_person(painter, QRectF(rect.left() + index * size * 0.75, rect.top(), size * 0.7, size))
    _font(painter, 11, True)
    painter.setPen(ACCENT)
    painter.drawText(QRectF(rect.left() + count * size * 0.75 + _mm(1), rect.top(), rect.width(), size),
                     int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
                     tr("1 person") if count == 1 else tr("{count} people", count=count))


def _text(painter: QPainter, rect: QRectF, text: str, points: float, bold: bool = False, colour: QColor = TEXT,
          align=Qt.AlignmentFlag.AlignLeft) -> float:
    """Wrapped text in ``rect`` (made smaller until it fits); returns the height it takes."""
    for size in (points, points * 0.9, points * 0.8, points * 0.7):
        _font(painter, size, bold)
        bounds = painter.boundingRect(QRectF(rect.left(), rect.top(), rect.width(), 100000.0),
                                      int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop |
                                          Qt.TextFlag.TextWordWrap), text)
        if bounds.height() <= rect.height() + 0.5 and bounds.width() <= rect.width() + 0.5:
            break
    painter.setPen(colour)
    painter.drawText(rect, int(align | Qt.TextFlag.TextWordWrap), text)
    return min(bounds.height(), rect.height())


def _note_height(painter: QPainter, width: float, note: str, points: float) -> float:
    _font(painter, points)
    bounds = painter.boundingRect(QRectF(0, 0, width - _mm(4), 100000.0),
                                  int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap),
                                  tr("Note: {note}", note=note))
    return bounds.height() + _mm(3)


def paint_note(painter: QPainter, rect: QRectF, note: str, points: float = 9.5) -> float:
    """November 2026: the user's own note on a light yellow card at the top of ``rect`` (as high as it needs, at most
    ``rect``); returns the height it takes, 0 without a note."""
    if not note:
        return 0.0
    height = min(_note_height(painter, rect.width(), note, points), rect.height())
    card = QRectF(rect.left(), rect.top(), rect.width(), height)
    painter.save()
    painter.setPen(QPen(NOTE_EDGE, _mm(0.3)))
    painter.setBrush(QBrush(NOTE_PAPER))
    painter.drawRoundedRect(card, _mm(1.5), _mm(1.5))
    painter.restore()
    _text(painter, card.adjusted(_mm(2), _mm(1.5), -_mm(2), -_mm(1.5)), tr("Note: {note}", note=note), points,
          colour=NOTE_INK)
    return height


def note_area(painter: QPainter, page: QRectF, note: str) -> QRectF:
    """A page (the cover, the parts) with the user's note at its foot: the note painted, the room left above it."""
    if not note:
        return page
    height = min(_note_height(painter, page.width(), note, 10.5), page.height() * 0.3)
    paint_note(painter, QRectF(page.left(), page.bottom() - height, page.width(), height), note, 10.5)
    return QRectF(page.left(), page.top(), page.width(), page.height() - height - _mm(3))


def _label(painter: QPainter, rect: QRectF, text: str, points: float) -> None:
    """A tool's name under its picture: one size for all, wrapped, centred."""
    _font(painter, points)
    painter.setPen(MUTED)
    painter.drawText(rect, int(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap),
                     text)


def _items(painter: QPainter, rect: QRectF, items, tools, each: bool = False) -> float:
    """The screws and fittings (picture × number, name) and the tools of a step, top down; returns the height used."""
    top = rect.top()
    if items:
        _text(painter, QRectF(rect.left(), top, rect.width(), _mm(5)),
              tr("For each drawer") if each else tr("In this step"), 10, True, ACCENT)
        top += _mm(5.5)
        row = min(_mm(11), max(_mm(7), (rect.height() * 0.68) / max(len(items), 1)))
        for item in items:
            if top + row > rect.bottom() - _mm(14):
                break
            paint_glyph(painter, QRectF(rect.left(), top, row, row), item.glyph)
            _font(painter, 12, True)
            painter.setPen(TEXT)
            painter.drawText(QRectF(rect.left() + row + _mm(1), top, _mm(15), row),
                             int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft), f"× {item.quantity}")
            _text(painter, QRectF(rect.left() + row + _mm(17), top, rect.width() - row - _mm(17), row),
                  item.name, 8.5, colour=MUTED, align=Qt.AlignmentFlag.AlignVCenter)
            top += row + _mm(1)
    if tools:
        top += _mm(1.5)
        _text(painter, QRectF(rect.left(), top, rect.width(), _mm(5)), tr("Hand tools"), 10, True, ACCENT)
        top += _mm(5.5)
        size = _mm(10)
        left = rect.left()
        for tool in tools:
            if left + size > rect.right():
                left, top = rect.left(), top + size + _mm(8)
            paint_tool(painter, QRectF(left, top, size, size), tool)
            _label(painter, QRectF(left - _mm(3.5), top + size, size + _mm(7), _mm(8)), tr(TOOL_NAMES[tool]), 7)
            left += size + _mm(8)
        top += size + _mm(8)
    return top - rect.top()


# --- the pages ------------------------------------------------------------------------------------------------------

def paint_step(painter: QPainter, rect: QRectF, guide: Guide, step: Step) -> dict:
    """One step in ``rect``: its mark and words, the people it needs, the picture, the screws and the tools."""
    painter.save()
    painter.setPen(QPen(QColor("#d7dee8"), _mm(0.3)))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawRoundedRect(rect, _mm(2), _mm(2))
    painter.restore()
    inner = rect.adjusted(_mm(3), _mm(3), -_mm(3), -_mm(3))
    radius = _mm(5.5)
    centre = QPointF(inner.left() + radius, inner.top() + radius)
    painter.save()
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(QColor(NEW[1]) if step.drawer else ACCENT))
    painter.drawEllipse(centre, radius, radius)
    painter.restore()
    _text(painter, QRectF(centre.x() - radius, centre.y() - radius, 2 * radius, 2 * radius), step.mark,
          15 if len(step.mark) < 3 else 11, True, QColor("#ffffff"), Qt.AlignmentFlag.AlignCenter)
    people_w = _mm(34) if step.people > 1 else 0.0
    head = QRectF(inner.left() + 2 * radius + _mm(3), inner.top(), inner.width() - 2 * radius - _mm(3) - people_w,
                  _mm(13))
    kind = guide.kind_of(step)
    subtitle = ""
    if kind is not None:
        subtitle = tr("Drawer: {title}", title=kind.title)
    used = _text(painter, head, step.title, 13, True)
    line = inner.top() + max(used, _mm(5)) + _mm(0.5)
    notes = " · ".join(text for text in (subtitle, step.text) if text)
    if notes:
        line += _text(painter, QRectF(head.left(), line, head.width(), _mm(6)), notes, 9.5, colour=MUTED)
    if step.lies:                       # version 5: how the cabinet lies in this step; bold when it is turned now
        line += _text(painter, QRectF(head.left(), line, head.width(), _mm(8)), step.lies, 9.5, step.turned,
                      colour=ACCENT)
    if step.people > 1:
        _people(painter, QRectF(inner.right() - people_w, inner.top() + _mm(0.5), people_w, _mm(7)), step.people)
        line = max(line, inner.top() + _mm(8.5))
        if step.reason:
            line += _text(painter, QRectF(head.left(), line + _mm(0.5), inner.right() - head.left(), _mm(8)),
                          "⚠ " + step.reason, 9, colour=QColor("#8a5300")) + _mm(0.5)
    if step.glue:
        line += _text(painter, QRectF(head.left(), line + _mm(0.5), head.width(), _mm(8)), step.glue, 9,
                      colour=QColor("#8a5300")) + _mm(0.5)
    if step.prop:
        line += _text(painter, QRectF(head.left(), line + _mm(0.5), head.width(), _mm(8)),
                      "⚠ " + step.prop, 9, colour=QColor("#8a5300")) + _mm(0.5)
    if step.care:                       # December 2026: boards that do not go in with one straight move
        line += _text(painter, QRectF(head.left(), line + _mm(0.5), head.width(), _mm(8)),
                      "⚠ " + step.care, 9, colour=QColor("#8a5300")) + _mm(0.5)
    note = guide.note(step.mark)
    if note:                            # November 2026: the user's own note on this step
        line = max(line, centre.y() + radius) + _mm(1.5)
        line += paint_note(painter, QRectF(inner.left(), line, inner.width(), min(_mm(22), inner.height() * 0.3)),
                           note)
    body_top = max(line + _mm(2), centre.y() + radius + _mm(2))
    side_w = min(_mm(62), inner.width() * 0.34)
    view = QRectF(inner.left(), body_top, inner.width() - side_w - _mm(3), inner.bottom() - body_top)
    side = QRectF(view.right() + _mm(3), body_top, side_w, view.height())
    drawn = paint_step_picture(painter, view, guide, step)
    shown = next((i for i in step.items if i.glyph in ("cam", "dowel", "confirmat", "hinge", "screw", "handle")),
                 None)
    if drawn["zoom"] is not None and shown is not None:       # what the close-up shows, beside it
        circle = drawn["zoom"]
        badge = QRectF(circle.left() - _mm(2), circle.top() - _mm(2), _mm(11), _mm(11))
        painter.save()
        painter.setPen(QPen(ACCENT, _mm(0.35)))
        painter.setBrush(QBrush(QColor("#ffffff")))
        painter.drawEllipse(badge)
        painter.restore()
        paint_glyph(painter, badge.adjusted(_mm(1.5), _mm(1.5), -_mm(1.5), -_mm(1.5)), shown.glyph)
    used = _items(painter, side, step.items, step.tools, each=bool(step.drawer))
    packed = _packing(painter, QRectF(side.left(), side.top() + used + _mm(2), side.width(),
                                      side.height() - used - _mm(2)), guide, step)
    return {"view": view, "side": side, "packed": packed, **drawn}


def _frame(painter: QPainter, page: QRectF, guide: Guide, project: str, number: int, pages: int) -> None:
    _font(painter, 8)
    painter.setPen(MUTED)
    footer = QRectF(page.left(), page.bottom() + _mm(2), page.width(), _mm(5))
    name = f"{guide.label}  ·  {guide.code}" if guide.code else guide.label
    painter.drawText(footer, int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                     f"{tr('Assembly guide')}  ·  {name}" + (f"  ·  {project}" if project else ""))
    painter.drawText(footer, int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter), f"{number}/{pages}")


def paint_cover(painter: QPainter, page: QRectF, guide: Guide, project: str = "") -> dict:
    """The module's name and picture, its size and weight, what is needed and how many people."""
    top = page.top()
    _text(painter, QRectF(page.left(), top, page.width(), _mm(7)), tr("Assembly guide"), 14, True, ACCENT)
    top += _mm(7)
    _text(painter, QRectF(page.left(), top, page.width(), _mm(13)), guide.label, 28, True)
    top += _mm(13)
    width, depth, height = guide.cabinet.outer_size
    facts = [f"{guide.code}" if guide.code else "", project,
             tr("{width} × {height} × {depth} mm (width × height × depth)", width=f"{width:.0f}",
                height=f"{height:.0f}", depth=f"{depth:.0f}"),
             tr("{count} boards, about {weight} kg", count=len(guide.parts), weight=f"{guide.weight:.0f}"),
             tr("in packages {numbers}", numbers=", ".join(str(n) for n in guide.packages)) if guide.packages else ""]
    top += _text(painter, QRectF(page.left(), top, page.width(), _mm(11)), "   ·   ".join(f for f in facts if f), 11,
                 colour=MUTED) + _mm(2)
    view = QRectF(page.left(), top, page.width(), page.height() * 0.4)
    paint_step_picture(painter, view, guide, None, zoom=False)
    top = view.bottom() + _mm(4)
    # What is needed: people, tools, the screws and fittings with their pictures.
    box_rect = QRectF(page.left(), top, page.width(), page.bottom() - top)
    painter.save()
    painter.setPen(QPen(QColor("#d7dee8"), _mm(0.3)))
    painter.setBrush(QBrush(QColor("#f6f8fb")))
    painter.drawRoundedRect(box_rect, _mm(2), _mm(2))
    painter.restore()
    inner = box_rect.adjusted(_mm(4), _mm(3), -_mm(4), -_mm(3))
    _text(painter, QRectF(inner.left(), inner.top(), inner.width(), _mm(7)), tr("What you need"), 15, True)
    row = inner.top() + _mm(8)
    _people(painter, QRectF(inner.left(), row, _mm(40), _mm(8)), guide.people)
    reason = guide.reason or tr("One person can put this cabinet together.")
    row += _mm(9) + _text(painter, QRectF(inner.left(), row + _mm(9), inner.width(), _mm(9)), reason, 10,
                          colour=MUTED)
    row += _mm(2)
    size, left = _mm(11), inner.left() + _mm(5)
    for tool in guide.tools:
        paint_tool(painter, QRectF(left, row, size, size), tool)
        _label(painter, QRectF(left - _mm(6), row + size, size + _mm(12), _mm(9)), tr(TOOL_NAMES[tool]), 8.5)
        left += size + _mm(14)
    row += size + _mm(11)
    columns = 2
    column_w = inner.width() / columns
    line_h = min(_mm(9), max(_mm(6), (inner.bottom() - row) / max(math.ceil(len(guide.items) / columns), 1)))
    for index, item in enumerate(guide.items):
        x = inner.left() + (index % columns) * column_w
        y = row + (index // columns) * line_h
        if y + line_h > inner.bottom():
            break
        paint_glyph(painter, QRectF(x, y, line_h, line_h), item.glyph)
        _font(painter, 12, True)
        painter.setPen(TEXT)
        painter.drawText(QRectF(x + line_h + _mm(1), y, _mm(16), line_h),
                         int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft), f"× {item.quantity}")
        _text(painter, QRectF(x + line_h + _mm(18), y, column_w - line_h - _mm(20), line_h), item.name, 9,
              colour=MUTED, align=Qt.AlignmentFlag.AlignVCenter)
    return {"view": view, "needs": box_rect}


def paint_parts(painter: QPainter, page: QRectF, guide: Guide) -> None:
    """The parts list: number, name, size, material; and the advice before the first step."""
    _text(painter, QRectF(page.left(), page.top(), page.width(), _mm(8)), tr("Parts"), 18, True)
    tips = [tr("Lay the parts out and check them against this list before you start."),
            tr("Work on a soft, clean surface (the box's cardboard will do): it keeps the faces from scratches."),
            tr("Tighten the screws by hand at the end: a cordless screwdriver on a low setting, never overtighten "
               "into chipboard."),
            tr("A tall or a wall cabinet must be fixed to the wall: it can tip over.")]
    top = page.top() + _mm(10)
    for tip in tips:
        top += _text(painter, QRectF(page.left() + _mm(3), top, page.width() - _mm(3), _mm(10)), "• " + tip, 10.5) + \
            _mm(1)
    top += _mm(3)
    headers = (tr("No"), tr("Part"), tr("Size (L × W × T)"), tr("Material"))
    shares = (0.08, 0.42, 0.26, 0.24)
    rows = [(str(p.number), p.name, " × ".join(units.size(v) for v in p.size[:2]) + f" × {p.size[2]:g}",
             material_label(p.material))
            for p in guide.parts]
    if guide.packing:                   # November 2026: the package and the layer each board is in
        headers += (tr("Package · layer"),)
        shares = (0.06, 0.33, 0.25, 0.2, 0.16)
        rows = [(*cells, (lambda place: f"{place.package} · {place.layer}/{place.layers}" if place else "")(
            guide.pack_of(part.role))) for cells, part in zip(rows, guide.parts)]
    row_h = min(_mm(6), (page.bottom() - top) / (len(rows) + 1))
    points = max(6.0, min(10.0, row_h / PX_PER_MM * 1.6))
    for index, cells in enumerate([headers, *rows]):
        y = top + index * row_h
        if index % 2 == 0 and index:
            painter.fillRect(QRectF(page.left(), y, page.width(), row_h), QColor("#f3f6fa"))
        left = page.left()
        _font(painter, points, index == 0)
        painter.setPen(MUTED if index == 0 else TEXT)
        for share, text in zip(shares, cells):
            cell = QRectF(left + _mm(1), y, page.width() * share - _mm(2), row_h)
            painter.drawText(cell, int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
                             painter.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, int(cell.width())))
            left += page.width() * share


def page_plan(guide: Guide) -> list[tuple[str, tuple]]:
    """The pages of one cabinet: ("cover",), ("parts",), ("steps", (step, step)) …"""
    pages = [("cover", ()), ("parts", ())]
    steps = guide.sequence()
    for index in range(0, len(steps), 2):
        pages.append(("steps", tuple(steps[index:index + 2])))
    return pages


def page_rect() -> QRectF:
    return QRectF(_mm(MARGIN), _mm(MARGIN), _mm(PAGE_W - 2 * MARGIN), _mm(PAGE_H - 2 * MARGIN - 6))


def paint_page(painter: QPainter, page: tuple[str, tuple], guide: Guide, project: str, number: int,
               pages: int) -> dict:
    rect = page_rect()
    kind, steps = page
    result = {}
    if kind == "cover":
        result = paint_cover(painter, note_area(painter, rect, guide.note("cover")), guide, project)
    elif kind == "parts":
        paint_parts(painter, note_area(painter, rect, guide.note("parts")), guide)
    else:
        gap = _mm(4)
        height = (rect.height() - gap) / 2
        result["steps"] = [paint_step(painter, QRectF(rect.left(), rect.top() + index * (height + gap), rect.width(),
                                                      height), guide, step) for index, step in enumerate(steps)]
    _frame(painter, rect, guide, project, number, pages)
    return result


def write_assembly_pdf(guides: list[Guide], target: Path, project: str = "") -> str:
    """Every cabinet's guide in one A4 portrait PDF."""
    if not target.is_absolute() or target.suffix.lower() != ".pdf":
        raise FurnitureError(tr("An absolute .pdf output path is required."))
    if target.exists():
        raise FurnitureError(tr("The PDF file already exists; choose another name."))
    if not guides:
        raise FurnitureError(tr("There is no cabinet to draw."))
    plan = [(guide, page) for guide in guides for page in page_plan(guide)]
    target.parent.mkdir(parents=True, exist_ok=True)
    with temporary_pdf(target) as temporary:
        writer = QPdfWriter(str(temporary))
        writer.setResolution(DPI)
        writer.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Portrait,
                                         QMarginsF(0, 0, 0, 0), QPageLayout.Unit.Millimeter))
        writer.setTitle(tr("Assembly guide — {project}", project=project) if project else tr("Assembly guide"))
        writer.setCreator("FreeCAD Freeniture")
        painter = QPainter(writer)
        try:
            for index, (guide, page) in enumerate(plan, 1):
                if index > 1:
                    writer.newPage()
                paint_page(painter, page, guide, project, index, len(plan))
        finally:
            painter.end()
            del painter, writer
        publish(temporary, target)
    return str(target)


__all__ = ["note_area", "page_plan", "paint_cover", "paint_glyph", "paint_note", "paint_page", "paint_person", "paint_step",
           "paint_step_picture", "paint_tool", "placements", "step_solids", "write_assembly_pdf"]
