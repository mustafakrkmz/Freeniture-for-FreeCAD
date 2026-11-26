"""The canvas seen from the front (Freeniture Tuvali): spaces, lines, panels; select, drag, see it live.

Pure drawing and mouse work over the design (``domain.canvas``): the spaces as their clear rectangles (a shallower one
says its depth), a reference line dashed, a shared panel and the spaces' own panels as boards, the shelves of a space.
Doors and drawers (phase 3) are drawn over their spaces, see-through, a door with the lines that meet at its hinge
side and a drawer with its handle.

The mouse edits the design, never a board:

* a click selects a space, a line or a panel (``selected``); **Shift** (or **Ctrl**) + a click on a space adds it to
  the selection or takes it out (``"spaces"``, ``"S2,S4"``: several spaces, for a common door);
* a line, a board or a side of the furniture dragged is **pushed / pulled** (``pushed``,
  ``design.push``): only the spaces on both sides of it change, every other line stays where it is in the room — the
  left side pulled out grows the furniture to the left, the bottom panel rises over a plinth. It stops where a space
  would get too small (the reason is said) and snaps board to board onto another board in line (``boards_aligned``);
  typed digits give the size of the space it opens (of the furniture for a side);
* **Ctrl** + a line, a board or a side dragged pulls out a **copy**: a new line of its kind where it is dropped, in
  the space there (``copied``; typed digits: the gap between the two boards);
* **Shift** + an edge of the boundary stretches it from its right or top edge (``resized``): the relations decide
  where everything goes — a share stays a share, a fixed width stays fixed;
* **Ctrl+Shift** + a part moves only that part: the bottom panel rises over a plinth (``plinth_moved``), a line keeps
  its kind of relation (a distance stays a distance, a share a share); a line of equal spaces cannot keep it, so the
  release asks (``conflict``). A space's board on a line moves its line. Near another level board it snaps in line with
  it, board to board (``boards_aligned``: the release offers to join them through the upright between them);
* **Ctrl** + a top corner of the boundary (or a point of its top contour) slopes the top (``contoured``);
* a **handle** of the selection (``domain.canvas.junctions``: a side of a space on the outside, the end of a line
  there, the middle of a line) dragged grows an arm, lengthens or shortens one, or branches a panel out of a line
  (``operated``: the outcome, its command and the question its release asks);
* while dragging, digits typed set the size exactly (Enter applies it); **Esc** cancels a drag, **Ctrl+Z** /
  **Ctrl+Y** ask for Undo and Redo (``history``).

Empty places of the bounding box (round the arms) are hatched; what a drag adds is drawn green. The outer width and
height are always dimensioned (below and on the left); ``show_sizes`` adds the length of every board: each upright,
each horizontal panel and the shelves of a space (``board_sizes``).

While dragging only the design is solved again, in Python, for the drawing (no FreeCAD, no parts, no CNC). A shape the
design refuses is drawn red with the reason (``problem``) and never sent; on release the widget says what changed and
the panel turns that into one command (one Undo step).
"""
import math
from typing import Any

from mobilya.domain.canvas import junctions
from mobilya.domain.canvas.design import (
    ALIGN, DISTANCE_RULES, INDEX, PUSH_SIDES, SIDE_SLOT, VOID, Design, align, board, board_list, contour_of, edge_key,
    joints, layout, lone_equal, move, push, push_line, rect, ref_of, resize, set_plinth, set_section_top, set_top,
    side_board, side_dividers, split, top_at,
)
from mobilya.domain.canvas.fronts import cells
from mobilya.i18n import tr
from mobilya.ui.qt import (
    QBrush, QColor, QPainter, QPen, QPointF, QPolygonF, QRectF, QSizePolicy, Qt, QWidget, Signal,
)

OUTLINE = QColor("#5f5850")
SPACE = QColor("#f4efe6")
SHELVES = QColor("#e3eedc")
PANEL = QColor("#d9a066")
LINE = QColor("#3b6ea8")
SELECTED = QColor("#e8743b")
WRONG = QColor("#c0392b")
ASK = QColor("#c77d00")
TEXT = QColor("#3a3a3a")
FRONT = QColor("#7a5c99")
FRONT_FILL = QColor(122, 92, 153, 40)
EMPTY = QColor("#c9c3b8")
GROWN = QColor(88, 160, 90, 90)
HANDLE = QColor("#e8743b")
MARGIN = 10.0
DIMENSION_SPACE = 24.0          # px below and left of the drawing for the outer dimensions
DIMENSION = QColor("#205d90")
GRAB = 6.0                      # px: how near a line, an edge or a corner a press grabs it
STILL = 4.0                     # px: a press that moves less is a click (it selects; nothing is pushed)
STRETCHED = ("right", "top")    # the edges Shift stretches: the canvas keeps its place on the left and on the floor


def rule_words() -> dict[str, str]:
    return {"from_low": tr("from the left / bottom"), "from_high": tr("from the right / top"),
            "width_low": tr("left / bottom space width"), "width_high": tr("right / top space width"),
            "ratio": tr("share"), "equal": tr("equal spaces"), ALIGN: tr("in line with")}


def panel_rects(design: Design, solved: Any) -> list[tuple[str, tuple[float, float, float, float]]]:
    """(key, (x0, x1, z0, z1)) of every panel seen from the front: the outer boundary's (``outer:left``…) and the
    spaces' own (``S3:top``…), keyed as the canvas's parts. The outer sides stand on the floor, under a plinth too."""
    found = []
    floor = solved.regions[design.root].outer[2][0].value
    for space in design.spaces:
        region = solved.regions.get(space.id)
        if region is None:
            continue
        x0, x1, z0, z1 = _bounds(region, "outer")
        for side, thickness in design.edges_of(space.id):
            axis, end = SIDE_SLOT[side]
            if axis == 1:
                continue                        # the back is not seen from the front
            if axis == 0:
                a = x0 if end == 0 else x1 - thickness
                reach = contour_of(design, solved, space.id)             # under a slope: up to it
                top = min(z1, reach.lowest(a, a + thickness)) if reach is not None else z1
                rect = (a, a + thickness, 0.0 if abs(z0 - floor) < 1e-6 else z0, top)
            else:
                a = z0 if end == 0 else z1 - thickness
                rect = (x0, x1, a, a + thickness)
            if side == "top" and contour_of(design, solved, space.id) is not None:
                continue                        # along its contour (drawn as the contour)
            found.append((edge_key(design, space.id, side), rect))
    return found


def divider_rect(design: Design, solved: Any, divider: Any) -> tuple[float, float, float, float]:
    """(x0, x1, z0, z1) of a line's board seen from the front (an upright under a sloped top reaches up to it)."""
    line = solved.lines[divider.id]
    span = line.span
    half = divider.panel() / 2
    if divider.axis == "x":
        top = span[2][1].value
        reach = contour_of(design, solved, divider.space)
        if reach is not None:
            top = min(top, reach.top_at(line.at.value))
        return line.at.value - half, line.at.value + half, span[2][0].value, top
    return span[0][0].value, span[0][1].value, line.at.value - half, line.at.value + half


def board_sizes(design: Design, solved: Any) -> list[tuple[tuple[float, float, float, float], str, float]]:
    """(rect, "v" | "h", length mm) of every board seen from the front: the panels, the shared lines and the lowest
    shelf of each space with shelves (its others are as long)."""
    rects = [rect for _, rect in panel_rects(design, solved)]
    rects += [divider_rect(design, solved, d) for d in design.dividers if d.kind == "shared"]
    for space in design.leaves():
        if space.function == VOID or not space.shelves or space.id not in solved.regions:
            continue
        x0, x1, z0, z1 = _bounds(solved.regions[space.id])
        reach = contour_of(design, solved, space.id)
        if reach is not None:
            z1 = min(z1, reach.lowest(x0, x1))
        low = z0 + (z1 - z0 - space.shelves * design.shelf_thickness) / (space.shelves + 1)
        rects.append((x0, x1, low, low + design.shelf_thickness))
    found = []
    for x0, x1, z0, z1 in rects:
        upright = z1 - z0 > x1 - x0
        found.append(((x0, x1, z0, z1), "v" if upright else "h", round(z1 - z0 if upright else x1 - x0, 1)))
    return found


def label_place(design: Design, sizes: list, index: int, across: float) -> tuple[float, int]:
    """Where the size of board ``index`` of ``sizes`` (``board_sizes``) is written: (the middle of the longest stretch
    of the board no other board crosses beside it, mm along the board; the side, +1 right / above, -1 left / below:
    towards the inside of the furniture). ``across``: how far from the board the size sits (mm)."""
    (x0, x1, z0, z1), direction, _ = sizes[index]
    if direction == "v":
        side = -1 if x1 >= design.width - 1e-6 else 1
        at, low, high = (x1 + across if side > 0 else x0 - across), z0, z1
        crossing = [(r[2], r[3]) for i, (r, d, _) in enumerate(sizes) if i != index and d == "h"
                    and r[0] - 1e-6 <= at <= r[1] + 1e-6]
    else:
        side = -1 if z1 >= design.height - 1e-6 else 1
        at, low, high = (z1 + across if side > 0 else z0 - across), x0, x1
        crossing = [(r[0], r[1]) for i, (r, d, _) in enumerate(sizes) if i != index and d == "v"
                    and r[2] - 1e-6 <= at <= r[3] + 1e-6]
    stretches, start = [], low
    for a, b in sorted(crossing):
        if a > start:
            stretches.append((start, min(a, high)))
        start = max(start, b)
    if start < high:
        stretches.append((start, high))
    a, b = max(stretches, key=lambda s: s[1] - s[0]) if stretches else (low, high)
    return (a + b) / 2, side


def _bounds(region: Any, which: str = "clear") -> tuple[float, float, float, float]:
    pairs = getattr(region, which)
    return pairs[0][0].value, pairs[0][1].value, pairs[2][0].value, pairs[2][1].value


def contour(design: Design) -> list[tuple[float, float]]:
    """The points of the top as the corners Ctrl drags: the top contour's, or the two top corners of a flat top."""
    return [tuple(p) for p in design.top] or [(0.0, design.height), (design.width, design.height)]


class CanvasView(QWidget):
    """``selected(kind, id)``: a space ("space", "S3"), a line ("divider", "D1") or a panel ("panel", "outer:bottom")
    was clicked ("", "": nothing); ``pushed(item, by, ask)``: a line or a side pushed / pulled by mm (``ask``
    "equal": a line of equal spaces, the release asks its relation); ``copied(args)``: a copy pulled out of a line
    (``canvas_split``'s arguments); ``moved(divider, value, rule)``: a line moved by its relation; ``resized(width,
    height)``, ``plinth_moved(mm)``, ``contoured(points, top_panel_off)`` and ``conflict(divider, at)`` as above;
    ``problem(text)``: why a gesture is refused or what it changes ("" clears)."""
    selected = Signal(str, str)
    pushed = Signal(str, float, str)
    copied = Signal(object)
    moved = Signal(str, float, str)
    resized = Signal(float, float)
    plinth_moved = Signal(float)
    contoured = Signal(object, str)
    conflict = Signal(str, float)
    aligned = Signal(str, str)
    boards_aligned = Signal(str, str)
    operated = Signal(object)
    problem = Signal(str)
    history = Signal(str)

    def __init__(self, editable: bool = True) -> None:
        super().__init__()
        self.editable = editable
        self.setMouseTracking(editable)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus if editable else Qt.FocusPolicy.NoFocus)
        self.setMinimumHeight(300)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.design: Design | None = None
        self.preview: Design | None = None       # the design while something is dragged
        self.selection: tuple[str, str] = ("", "")
        self.show_relations = False
        self.show_sizes = True                   # the length of every board (the outer sizes are always shown)
        self._press: tuple[Any, str] | None = None      # (where, what): pressed on something to push, not moved yet
        self._gesture: dict[str, Any] | None = None     # push, copy, stretch, plinth, line, corner: what and how
        self._fixed: tuple[float, float, float, float] | None = None     # the frame while dragging (no feedback)
        self._offset = 0.0                       # px: the drawing moved left with the left side pulled out
        self._wrong = False
        self._asks = ""                          # the release will ask (a relation that cannot hold, a panel off)
        self._solved = None
        self._typed = ""                         # digits typed while dragging: the exact size

    # ------------------------------------------------------------------ data
    def set_design(self, design: Design | None) -> None:
        self.design, self.preview, self._press, self._gesture, self._fixed = design, None, None, None, None
        self._offset = 0.0
        if design is not None and self.selection[1] and not self._exists(design, *self.selection):
            self.selection = ("", "")
        self._solve()
        self.update()

    @staticmethod
    def _exists(design: Design, kind: str, item: str) -> bool:
        if kind == "space":
            return any(s.id == item for s in design.spaces)
        if kind == "divider":
            return any(d.id == item for d in design.dividers)
        if kind == "spaces":
            ids = {s.id for s in design.leaves() if s.function != VOID}
            return all(s in ids for s in item.split(","))
        if kind == "panel":
            try:
                return any(key == item for key, _ in panel_rects(design, layout(design)))
            except ValueError:
                return False
        return False

    def show_preview(self, design: Design | None) -> None:
        """A design shown before it is applied (a size typed in the panel); None: the design itself."""
        if self._gesture is not None or self.preview is design:
            return
        self.preview = design
        self._solve()
        self.update()

    def select(self, kind: str, item: str) -> None:
        self.selection = (kind, item)
        self.update()
        self.selected.emit(kind, item)

    def _shown(self) -> Design | None:
        return self.preview or self.design

    def _solve(self) -> None:
        shown = self._shown()
        try:
            self._solved = layout(shown) if shown is not None else None
        except ValueError:
            self._solved = None

    # ------------------------------------------------------------------ geometry
    def _frame(self) -> tuple[float, float, float]:
        if self._fixed is not None:             # while dragging the drawing keeps its scale: the edge follows the mouse
            return self._fixed[:3]
        design = self._shown()
        scale = min((self.width() - 2 * MARGIN - DIMENSION_SPACE) / design.width,
                    (self.height() - 2 * MARGIN - DIMENSION_SPACE) / design.height)
        return (scale, DIMENSION_SPACE + (self.width() - DIMENSION_SPACE - design.width * scale) / 2,
                (self.height() - DIMENSION_SPACE - design.height * scale) / 2)

    def _top_edge(self) -> float:
        return self._fixed[3] if self._fixed is not None else self._shown().height

    def _rect(self, x0: float, x1: float, z0: float, z1: float) -> QRectF:
        scale, dx, dy = self._frame()
        return QRectF(dx + self._offset + x0 * scale, dy + (self._top_edge() - z1) * scale, (x1 - x0) * scale,
                      (z1 - z0) * scale)

    def to_mm(self, point: Any) -> tuple[float, float]:
        scale, dx, dy = self._frame()
        return (point.x() - dx) / scale, self._top_edge() - (point.y() - dy) / scale

    def _outline(self, x0: float, x1: float, z0: float, z1: float, contour: Any) -> Any:
        """A rectangle cut by a top contour, as a polygon on the screen."""
        xs = [x1] + sorted((x for x, _ in contour.points if x0 < x < x1), reverse=True) + [x0]
        points = [(x0, z0), (x1, z0)] + [(x, min(z1, contour.top_at(x))) for x in xs]
        rects = [self._rect(x, x, z, z) for x, z in points]
        return QPolygonF([r.topLeft() for r in rects])

    def _bounds(self, region: Any, which: str = "clear") -> tuple[float, float, float, float]:
        return _bounds(region, which)

    # ------------------------------------------------------------------ drawing
    def paintEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        design, solved = self._shown(), self._solved
        if design is None or solved is None:
            painter.setPen(QPen(OUTLINE))
            painter.drawText(QRectF(0, 0, self.width(), self.height()), Qt.AlignmentFlag.AlignCenter,
                             tr("Draw a boundary to start: its width, height and depth."))
            painter.end()
            return
        edge = WRONG if self._wrong else ASK if self._asks else OUTLINE
        painter.setPen(QPen(edge, 2.0 if self._gesture else 1.0, Qt.PenStyle.DashLine))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if design.top:                          # phase 4: the boundary under its top contour
            painter.drawPolygon(self._outline(0.0, design.width, 0.0, design.height, solved.tops[design.root]))
        else:
            painter.drawRect(self._rect(0, design.width, 0, design.height))
        grown = (self._gesture or {}).get("outcome")
        grown = grown.new if grown is not None else set()
        for space in design.leaves():
            if space.function == VOID:            # an empty place of the bounding box
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QBrush(EMPTY, Qt.BrushStyle.BDiagPattern))
                painter.drawRect(self._rect(*self._bounds(solved.regions[space.id], "outer")))
                continue
            x0, x1, z0, z1 = self._bounds(solved.regions[space.id])
            rect = self._rect(x0, x1, z0, z1)
            reach = contour_of(design, solved, space.id)
            painter.setPen(QPen(OUTLINE, 0.6))
            painter.setBrush(QBrush(SHELVES if space.shelves else SPACE))
            if reach is not None:
                painter.drawPolygon(self._outline(x0, x1, z0, z1, reach))
                z1 = min(z1, reach.lowest(x0, x1))
            else:
                painter.drawRect(rect)
            if space.id in grown:               # what the drag adds
                painter.setBrush(QBrush(GROWN))
                painter.drawRect(rect)
            if space.shelves:                   # the shelves spread in the clear height (behind doors too)
                pitch = (z1 - z0 - space.shelves * design.shelf_thickness) / (space.shelves + 1)
                painter.setBrush(QBrush(PANEL))
                for k in range(1, space.shelves + 1):
                    low = z0 + k * pitch + (k - 1) * design.shelf_thickness
                    painter.drawRect(self._rect(x0, x1, low, low + design.shelf_thickness))
            text = space.id
            depth = solved.regions[space.id].clear[1]
            if space.depth:
                text += "\n" + tr("{depth} mm deep", depth=f"{round(depth[1].value - depth[0].value):g}")
            painter.setPen(QPen(TEXT))
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text if rect.width() > 24 else "")
        for key, (x0, x1, z0, z1) in panel_rects(design, solved):     # the panels on the spaces' own sides
            chosen = self.selection == ("panel", key)
            painter.setBrush(QBrush(PANEL))
            painter.setPen(QPen(SELECTED, 2.0) if chosen else QPen(OUTLINE, 0.6))
            painter.drawRect(self._rect(x0, x1, z0, z1))
        for contour in solved.tops.values():    # the top contours: a board along them where the outline has one
            board = side_board(design, contour.owner, "top") is not None
            painter.setPen(QPen(PANEL.darker(130) if board else OUTLINE, 4.0 if board else 1.2,
                                Qt.PenStyle.SolidLine if board else Qt.PenStyle.DashLine))
            corners = [self._rect(x, x, z, z).topLeft() for x, z in contour.points]
            for a, b in zip(corners, corners[1:]):
                painter.drawLine(a, b)
        if design.plinth:                       # the plinth under the bottom panel
            painter.setPen(QPen(TEXT))
            gap = self._rect(0, design.width, 0, design.plinth)
            if gap.height() > 10:
                painter.drawText(gap, Qt.AlignmentFlag.AlignCenter,
                                 tr("plinth {size} mm", size=f"{design.plinth:g}"))
        for divider in design.dividers:
            chosen = self.selection == ("divider", divider.id)
            dragged = (self._gesture or {}).get("item") == divider.id
            colour = WRONG if (self._wrong and dragged) else SELECTED if chosen else LINE
            rect = self._rect(*divider_rect(design, solved, divider))
            if divider.kind == "shared":
                painter.setPen(QPen(colour, 1.2))
                painter.setBrush(QBrush(PANEL))
                painter.drawRect(rect)
            else:
                painter.setPen(QPen(colour, 1.6, Qt.PenStyle.DashLine))
                painter.drawLine(rect.topLeft(), rect.bottomRight() if rect.width() < 1 or rect.height() < 1
                                 else rect.bottomLeft())
            if chosen or self.show_relations:
                painter.setPen(QPen(colour))
                words = f"{divider.id} · {rule_words()[divider.rule]}"
                if divider.rule in DISTANCE_RULES:
                    words += f" {divider.value:g} mm"
                elif divider.rule == "ratio":
                    words += f" {divider.value:.2f}"
                painter.drawText(QPointF(rect.center().x() + 4, rect.center().y()), words)
        self._paint_joints(painter, design, solved)
        self._paint_fronts(painter, design, solved)
        self._paint_sizes(painter, design, solved)
        for chosen in self.chosen():            # the selected space, or the several selected
            if chosen in solved.regions:
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(QPen(SELECTED, 2.5))
                painter.drawRect(self._rect(*self._bounds(solved.regions[chosen])).adjusted(1, 1, -1, -1))
        if self.editable and self.preview is None:       # the corners Ctrl drags
            painter.setPen(QPen(OUTLINE, 1.0))
            painter.setBrush(QBrush(QColor("#ffffff")))
            for x, z in self.corners():
                centre = self._rect(x, x, z, z).topLeft()
                painter.drawRect(QRectF(centre.x() - 3, centre.y() - 3, 6, 6))
        dragged = (self._gesture or {}).get("handle")
        for handle in ([dragged] if dragged else self.handles()):      # the selection's handles
            centre = self._rect(handle.point[0], handle.point[0], handle.point[1], handle.point[1]).topLeft()
            painter.setPen(QPen(QColor("#ffffff"), 1.5))
            painter.setBrush(QBrush(HANDLE))
            painter.drawEllipse(centre, 6.5, 6.5)
            painter.drawText(QRectF(centre.x() - 6, centre.y() - 7, 12, 14), Qt.AlignmentFlag.AlignCenter,
                             "+" if handle.kind == "branch" else "›")
        if self._gesture and self._gesture.get("words"):
            painter.setPen(QPen(WRONG if self._wrong else ASK if self._asks else TEXT))
            painter.drawText(QRectF(4, 2, self.width() - 8, 18), Qt.AlignmentFlag.AlignLeft, self._gesture["words"])
        painter.end()

    def _paint_sizes(self, painter: QPainter, design: Design, solved: Any) -> int:
        """The outer width (below) and height (on the left), always; with ``show_sizes`` the length of every board.
        Returns how many sizes were written (the outer two included)."""
        painter.save()
        font = painter.font()
        font.setPointSizeF(7.5)
        painter.setFont(font)
        metrics = painter.fontMetrics()
        box = self._rect(0, design.width, 0, design.height)
        painter.setPen(QPen(DIMENSION, 0.9))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        below, left = box.bottom() + 12, box.left() - 12
        for a, b in ((QPointF(box.left(), box.bottom() + 3), QPointF(box.left(), below + 4)),
                     (QPointF(box.right(), box.bottom() + 3), QPointF(box.right(), below + 4)),
                     (QPointF(box.left() - 3, box.top()), QPointF(left - 4, box.top())),
                     (QPointF(box.left() - 3, box.bottom()), QPointF(left - 4, box.bottom())),
                     (QPointF(box.left(), below), QPointF(box.right(), below)),
                     (QPointF(left, box.top()), QPointF(left, box.bottom()))):
            painter.drawLine(a, b)
        for x, y, dx, dy in ((box.left(), below, 1, 0), (box.right(), below, -1, 0), (left, box.top(), 0, 1),
                             (left, box.bottom(), 0, -1)):          # arrow heads, pointing at the extension lines
            painter.drawLine(QPointF(x, y), QPointF(x + 5 * dx + 2.5 * dy, y + 5 * dy + 2.5 * dx))
            painter.drawLine(QPointF(x, y), QPointF(x + 5 * dx - 2.5 * dy, y + 5 * dy - 2.5 * dx))
        width_text, height_text = f"{round(design.width, 1):g}", f"{round(design.height, 1):g}"
        self._label(painter, QPointF(box.center().x(), below), width_text, False, metrics)
        self._label(painter, QPointF(left, box.center().y()), height_text, True, metrics)
        written = 2
        if self.show_sizes:
            painter.setPen(QPen(DIMENSION))
            scale = self._frame()[0]
            across = (metrics.height() / 2 + 1) / scale
            sizes = board_sizes(design, solved)
            for index, (rect, direction, length) in enumerate(sizes):
                screen = self._rect(*rect)
                text = f"{length:g}"
                room = screen.height() if direction == "v" else screen.width()
                if room < metrics.horizontalAdvance(text) + 6:
                    continue                        # too short on the screen to carry its size
                along, side = label_place(design, sizes, index, across)
                if direction == "v":
                    x = rect[1] + across if side > 0 else rect[0] - across
                    where = self._rect(x, x, along, along).topLeft()
                else:
                    z = rect[3] + across if side > 0 else rect[2] - across
                    where = self._rect(along, along, z, z).topLeft()
                self._label(painter, where, text, direction == "v", metrics)
                written += 1
        painter.restore()
        return written

    @staticmethod
    def _label(painter: QPainter, centre: QPointF, text: str, upright: bool, metrics: Any) -> None:
        """A size on a light ground, centred on ``centre``; an upright one reads from below."""
        painter.save()
        painter.translate(centre)
        if upright:
            painter.rotate(-90)
        width, height = metrics.horizontalAdvance(text) + 4, metrics.height()
        area = QRectF(-width / 2, -height / 2, width, height)
        painter.fillRect(area, QColor(255, 255, 255, 215))
        painter.drawText(area, Qt.AlignmentFlag.AlignCenter, text)
        painter.restore()

    def _paint_joints(self, painter: QPainter, design: Design, solved: Any) -> None:
        """A joined board runs through the panel between its parts: drawn over it, that panel cut there."""
        try:
            found = joints(design, solved)
        except (KeyError, ValueError):
            return
        for joint in found:
            at = solved.lines[joint.crossing].at.value
            half = design.divider(joint.crossing).thickness / 2
            low = joint.low.centre - joint.low.thickness / 2
            level = joint.low.axis == "z"
            box = (at - half, at + half, low, low + joint.low.thickness) if level else \
                (low, low + joint.low.thickness, at - half, at + half)
            rect = self._rect(*box).adjusted(*((-1.5, 0.0, 1.5, 0.0) if level else (0.0, -1.5, 0.0, 1.5)))
            painter.setPen(Qt.PenStyle.NoPen)                   # over the crossed panel's edges too
            painter.setBrush(QBrush(PANEL))
            painter.drawRect(rect)
            painter.setPen(QPen(OUTLINE, 0.6))
            if level:
                painter.drawLine(rect.topLeft(), rect.topRight())
                painter.drawLine(rect.bottomLeft(), rect.bottomRight())
            else:
                painter.drawLine(rect.topLeft(), rect.bottomLeft())
                painter.drawLine(rect.topRight(), rect.bottomRight())

    def _paint_fronts(self, painter: QPainter, design: Design, solved: Any) -> None:
        """The doors and drawer fronts, see-through: a door's opening lines meet at its hinge side."""
        try:
            found = [c for c in cells(design, solved) if c.kind != "box"]
        except ValueError:
            return
        for cell in found:
            (x0, x1), _, (z0, z1) = [(lo.value, hi.value) for lo, hi in cell.box]
            rect = self._rect(x0, x1, z0, z1)
            painter.setPen(QPen(FRONT, 1.4))
            painter.setBrush(QBrush(FRONT_FILL))
            if cell.edge:                       # under a slope: cut along it
                ex0, ez0, ex1, ez1 = cell.edge
                corners = [self._rect(x, x, z, z).topLeft() for x, z in ((x0, z0), (x1, z0), (ex1, ez1), (ex0, ez0))]
                painter.drawPolygon(QPolygonF(corners))
                rect = self._rect(x0, x1, z0, min(ez0, ez1))
            else:
                painter.drawRect(rect)
            painter.setPen(QPen(FRONT, 0.8, Qt.PenStyle.DashLine))
            if cell.kind == "door":
                corners = {"left": (rect.topRight(), rect.bottomRight(), QPointF(rect.left(), rect.center().y())),
                           "right": (rect.topLeft(), rect.bottomLeft(), QPointF(rect.right(), rect.center().y())),
                           "top": (rect.bottomLeft(), rect.bottomRight(), QPointF(rect.center().x(), rect.top())),
                           "bottom": (rect.topLeft(), rect.topRight(), QPointF(rect.center().x(), rect.bottom()))}
                a, b, apex = corners[cell.hinge]
                painter.drawLine(a, apex)
                painter.drawLine(b, apex)
            else:
                painter.setPen(QPen(FRONT, 2.0))
                middle = rect.center()
                half = min(rect.width() / 4, 30.0)
                painter.drawLine(QPointF(middle.x() - half, middle.y()), QPointF(middle.x() + half, middle.y()))

    # ------------------------------------------------------------------ what is under the mouse
    def handles(self) -> list:
        """The handles the selection offers (``domain.canvas.junctions``)."""
        if not self.editable or self.design is None or self._solved is None or self.preview is not None \
                or self.selection[0] == "spaces":
            return []
        try:
            return junctions.handles(self.design, self._solved, self.selection)
        except (KeyError, ValueError):
            return []

    def handle_at(self, point: Any) -> Any:
        scale, dx, dy = self._frame()
        for handle in self.handles():
            centre = self._rect(handle.point[0], handle.point[0], handle.point[1], handle.point[1]).topLeft()
            if abs(centre.x() - point.x()) <= GRAB + 2 and abs(centre.y() - point.y()) <= GRAB + 2:
                return handle
        return None

    def item_at(self, point: Any) -> tuple[str, str]:
        """The line near a point (it wins), else a panel under it, else the smallest space under it."""
        design, solved = self._shown(), self._solved
        if design is None or solved is None:
            return "", ""
        scale = self._frame()[0]
        x, z = self.to_mm(point)
        for divider in design.dividers:
            line = solved.lines[divider.id]
            along, across = (x, z) if divider.axis == "x" else (z, x)
            low, high = line.span[2 if divider.axis == "x" else 0]
            if abs(along - line.at.value) * scale <= GRAB + divider.panel() * scale / 2 \
                    and low.value <= across <= high.value:
                return "divider", divider.id
        reach = 2.0 / scale                     # a thin panel is still easy to hit
        for key, (x0, x1, z0, z1) in panel_rects(design, solved):
            if x0 - reach <= x <= x1 + reach and z0 - reach <= z <= z1 + reach:
                return "panel", key
        for space in sorted(design.spaces, key=lambda s: -int(s.id[1:])):     # the deepest split first
            if space.divider or space.function == VOID:
                continue
            x0, x1, z0, z1 = self._bounds(solved.regions[space.id], "outer")
            if x0 <= x <= x1 and z0 <= z <= z1:
                return "space", space.id
        return "", ""

    def edge_at(self, point: Any) -> str:
        """The edge of the boundary near a point: "right", "top", "left", "bottom" or ""."""
        design = self.design
        tolerance = GRAB / self._frame()[0]
        x, z = self.to_mm(point)
        if -tolerance <= z <= design.height + tolerance:
            if abs(x - design.width) <= tolerance:
                return "right"
            if abs(x) <= tolerance:
                return "left"
        if -tolerance <= x <= design.width + tolerance:
            if abs(z - top_at(design, min(max(x, 0.0), design.width))) <= tolerance:
                return "top"
            if abs(z) <= tolerance:
                return "bottom"
        return ""

    def corner_owner(self) -> str:
        """Whose top Ctrl drags: the selected space's when its top is on the outside of the furniture, else the
        boundary's."""
        design, kind, item = self.design, *self.selection
        if kind == "space" and item and self._solved is not None:
            from mobilya.domain.canvas.design import outside
            try:
                if outside(design, layout(design), item, "top"):
                    return item
            except (KeyError, ValueError):
                pass
        return design.root

    def corners(self, owner: str | None = None) -> list[tuple[float, float]]:
        """The points of a top that Ctrl drags: its contour's, or its two top corners when it is flat."""
        design = self.design
        owner = owner or self.corner_owner()
        if owner == design.root and not design.space(owner).top:
            return contour(design)
        solved = layout(design)
        found = solved.tops.get(owner)
        if found is not None:
            return list(found.points)
        x0, x1, _, z1 = rect(solved, owner)
        return [(x0, z1), (x1, z1)]

    def corner_at(self, point: Any) -> int | None:
        """The index of the top corner (a point of the top contour) near a point; -1 for a bottom corner."""
        design = self.design
        scale = self._frame()[0]
        x, z = self.to_mm(point)
        reach = GRAB * 1.6
        for index, (px, pz) in enumerate(self.corners()):
            if math.hypot(px - x, pz - z) * scale <= reach:
                return index
        if any(math.hypot(px - x, z) * scale <= reach for px in (0.0, design.width)):
            return -1
        return None

    # ------------------------------------------------------------------ the mouse
    def mousePressEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        if event.button() != Qt.MouseButton.LeftButton or self.design is None or not self.editable:
            return
        self.setFocus()
        point = event.position() if hasattr(event, "position") else event.pos()
        modifiers = event.modifiers()
        ctrl = bool(modifiers & Qt.KeyboardModifier.ControlModifier)
        shift = bool(modifiers & Qt.KeyboardModifier.ShiftModifier)
        self._wrong, self._asks = False, ""
        handle = None if ctrl or shift else self.handle_at(point)
        if handle is not None:
            self._typed = ""
            self._begin({"kind": "handle", "handle": handle})
        elif ctrl and shift:
            self._start_local(point)
        elif ctrl and self.corner_at(point) is not None:
            self._start_corner(point)
        elif (ctrl or shift) and self._adds(point):
            self._toggle(self.item_at(point)[1])
        elif ctrl:
            self._start_copy(point)
        elif shift:
            self._start_stretch(point)
        else:
            kind, item = self.item_at(point)
            self.select(kind, item)
            target = self.push_target(point, kind, item)
            self._press = (point, target) if target else None

    def _adds(self, point: Any) -> bool:
        """Whether a Shift / Ctrl click there adds a space to the selection: inside a space, off its lines and edges."""
        kind, _ = self.item_at(point)
        return kind == "space" and not self.push_target(point, kind, "") and not self.edge_at(point)

    def chosen(self) -> list[str]:
        """The spaces selected (one, several, or none)."""
        kind, item = self.selection
        return [item] if kind == "space" else [s for s in item.split(",") if s] if kind == "spaces" else []

    def _toggle(self, space: str) -> None:
        chosen = self.chosen()
        chosen = [s for s in chosen if s != space] if space in chosen else chosen + [space]
        chosen.sort(key=lambda s: int(s[1:]))
        if not chosen:
            self.select("", "")
        elif len(chosen) == 1:
            self.select("space", chosen[0])
        else:
            self.select("spaces", ",".join(chosen))

    def push_target(self, point: Any, kind: str, item: str) -> str:
        """What a drag from a point pushes / pulls: a line ("D3": a line, or a board on it), a side of the furniture
        ("left", "right", "top"), "plinth" (the bottom panel rises), or "" (nothing: a click selects)."""
        if kind == "divider":
            return item
        if kind == "panel":
            line = self._panel_line(item)
            if line:
                return line
            side = item.split(":", 1)[1]
            if item == "outer:bottom":
                return "plinth"
            return side if side in PUSH_SIDES else ""
        edge = self.edge_at(point)
        return edge if edge in PUSH_SIDES else ""

    def _axis(self, target: str) -> str:
        return "x" if target in ("left", "right") or (target not in PUSH_SIDES + ("plinth",)
                                                     and self.design.divider(target).axis == "x") else "z"

    def _begin(self, gesture: dict[str, Any]) -> None:
        self._typed = ""
        self._gesture = gesture
        self._offset = 0.0
        scale, dx, dy = self._frame()
        self._fixed = (scale, dx, dy, self.design.height)
        self.problem.emit("")

    def _start_push(self, point: Any, target: str) -> None:
        """A drag begun on something to push / pull (past ``STILL``): the bottom panel rises over a plinth, the rest
        is pushed (``design.push``)."""
        if target == "plinth":
            self._begin({"kind": "plinth", "item": "outer:bottom", "from": self.to_mm(point)[1],
                         "plinth": self.design.plinth})
            return
        self._begin({"kind": "push", "item": target, "axis": self._axis(target), "from": self.to_mm(point),
                     "solved": layout(self.design)})

    def _start_copy(self, point: Any) -> None:
        """Ctrl + a line, a board or a side: a copy of it pulled out, a new line of its kind (a shared panel as thick
        as the board, or a line)."""
        kind, item = self.item_at(point)
        target = self.push_target(point, kind, item)
        if not target:
            self._refuse(tr("Ctrl + drag: grab a line, a board or a side to pull out a copy of it, or a top corner of "
                            "the boundary to slope the top."))
            return
        self.select(kind, item)
        design, solved = self.design, layout(self.design)
        axis = "z" if target == "plinth" else self._axis(target)
        thickness, line_kind = 18.0, "reference"
        if kind == "panel":
            rects = dict(panel_rects(design, solved))
            x0, x1, z0, z1 = rects[item]
            at, thickness = ((x0 + x1) / 2, x1 - x0) if axis == "x" else ((z0 + z1) / 2, z1 - z0)
            line_kind = "shared"
        elif target in PUSH_SIDES:
            at = 0.0 if target == "left" else design.width if target == "right" else design.height
        else:
            divider = design.divider(target)
            at, thickness, line_kind = solved.lines[target].at.value, divider.thickness, divider.kind
        self._begin({"kind": "copy", "item": target, "axis": axis, "source": at, "thickness": thickness,
                     "line_kind": line_kind, "from": self.to_mm(point), "solved": solved})

    def _refuse(self, text: str) -> None:
        self._gesture = None
        self.problem.emit(text)

    def _start_stretch(self, point: Any) -> None:
        edge = self.edge_at(point)
        if edge in STRETCHED:
            self._begin({"kind": "stretch", "edge": edge})
        elif edge:
            self._refuse(tr("Stretch the boundary from its right or top edge: the canvas keeps its place on the left "
                            "and on the floor."))
        else:
            self._refuse(tr("Shift + drag: grab the right or the top edge of the boundary to stretch it."))

    def _start_local(self, point: Any) -> None:
        kind, item = self.item_at(point)
        if kind == "panel" and item == "outer:bottom":
            self.select(kind, item)
            self._begin({"kind": "plinth", "item": item, "from": self.to_mm(point)[1],
                         "plinth": self.design.plinth})
        elif kind == "divider":
            self.select(kind, item)
            self._begin({"kind": "line", "item": item})
        elif kind == "panel" and self._panel_line(item):
            self.select(kind, item)                             # a space's board moves with the line it stands on
            try:                                                # its middle follows the mouse
                grip = board(self.design, layout(self.design), item).offset
            except (KeyError, ValueError):
                grip = 0.0
            self._begin({"kind": "line", "item": self._panel_line(item), "grip": grip})
        elif kind == "panel":
            self.select(kind, item)
            self._refuse(tr("This panel stands on the boundary or on its space: it cannot be moved by itself. Move the "
                            "bottom panel (a plinth) or a line, or stretch the boundary with Shift."))
        else:
            self._refuse(tr("Ctrl+Shift + drag: grab the bottom panel (to raise it over a plinth) or a line."))

    def _panel_line(self, key: str) -> str:
        """The line a space's board stands on ("" on the boundary)."""
        try:
            ref = ref_of(self.design, key)
        except (KeyError, ValueError):
            return ""
        if ":" not in ref:
            return ref
        space, side = ref.split(":", 1)
        return side_dividers(self.design, space).get(side, "")

    def _start_corner(self, point: Any) -> None:
        index = self.corner_at(point)
        if index is None:
            self._refuse(tr("Ctrl + drag: grab a top corner of the boundary (or a point of its top contour) to slope "
                            "the top."))
        elif index < 0:
            self._refuse(tr("A bottom corner stays on the floor: drag a top corner to slope the top."))
        else:
            owner = self.corner_owner()
            self._begin({"kind": "corner", "index": index, "owner": owner, "points": self.corners(owner)})

    def mouseMoveEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        if not self.editable or self.design is None:
            return
        point = event.position() if hasattr(event, "position") else event.pos()
        if self._press is not None and self._gesture is None:
            start, target = self._press
            if abs(point.x() - start.x()) + abs(point.y() - start.y()) < STILL:
                return
            self._press = None
            self._start_push(start, target)
        if self._gesture is not None:
            self.gesture_to(*self.to_mm(point))
            return
        self.setCursor(self._cursor(point, event.modifiers()))

    def _cursor(self, point: Any, modifiers: Any) -> Any:
        ctrl = bool(modifiers & Qt.KeyboardModifier.ControlModifier)
        shift = bool(modifiers & Qt.KeyboardModifier.ShiftModifier)
        if not ctrl and not shift and self.handle_at(point) is not None:
            return Qt.CursorShape.SizeAllCursor
        if shift and not ctrl:
            edge = self.edge_at(point)
            if edge in STRETCHED:
                return Qt.CursorShape.SizeHorCursor if edge == "right" else Qt.CursorShape.SizeVerCursor
        elif ctrl and not shift:
            index = self.corner_at(point)
            if index is not None and index >= 0:
                return Qt.CursorShape.SizeAllCursor
        kind, item = self.item_at(point)
        if not shift:
            target = self.push_target(point, kind, item)
            if target and ctrl:
                return Qt.CursorShape.DragCopyCursor
            if target in ("left", "right"):
                return Qt.CursorShape.SizeHorCursor
            if target in ("top", "plinth"):
                return Qt.CursorShape.SizeVerCursor
            if target:
                return Qt.CursorShape.SplitHCursor if self._axis(target) == "x" else Qt.CursorShape.SplitVCursor
        if kind == "divider":
            vertical = self.design.divider(item).axis == "x"
            return Qt.CursorShape.SplitHCursor if vertical else Qt.CursorShape.SplitVCursor
        if kind == "panel" and item == "outer:bottom" and ctrl and shift:
            return Qt.CursorShape.SizeVerCursor
        return Qt.CursorShape.PointingHandCursor if kind else Qt.CursorShape.ArrowCursor

    def drag_to(self, divider_id: str, x: float, z: float) -> None:
        """The live preview of a line pushed to a point (mm), grabbed on the line itself: the design solved again for
        the drawing only."""
        gesture = self._gesture
        if gesture is None or gesture.get("kind") != "push" or gesture.get("item") != divider_id:
            self._press = None
            solved = layout(self.design)
            at = solved.lines[divider_id].at.value
            axis = self.design.divider(divider_id).axis
            self._begin({"kind": "push", "item": divider_id, "axis": axis,
                         "from": (at, z) if axis == "x" else (x, at), "solved": solved})
        self.gesture_to(x, z)

    def _leaf_at(self, design: Design, solved: Any, x: float, z: float, axis: str) -> tuple[str, float] | None:
        """(space, its clear size along ``axis``) of the space of the furniture at a point, or None."""
        k = INDEX[axis]
        for space in sorted(design.leaves(), key=lambda s: -int(s.id[1:])):
            if space.function == VOID or space.id not in solved.regions:
                continue
            x0, x1, z0, z1 = self._bounds(solved.regions[space.id], "outer")
            if x0 <= x <= x1 and z0 <= z <= z1:
                low, high = solved.regions[space.id].clear[k]
                return space.id, high.value - low.value
        return None

    def _push_to(self, gesture: dict[str, Any], x: float, z: float) -> None:
        """A line or a side pushed / pulled to a point: every other line stays where it is (``design.push``). It stops
        where a space would get too small (the reason is said); a line by itself snaps onto a board or a line in line
        with it; typed digits give the clear size of the space it opens (of the furniture for a side)."""
        design, item, axis, solved = self.design, gesture["item"], gesture["axis"], gesture["solved"]
        k = 0 if axis == "x" else 1
        across = gesture["from"][1 - k]
        by = (x, z)[k] - gesture["from"][k]
        typed = float(self._typed) if self._typed else None
        gesture["at"] = (x, z)
        for key in ("boards", "align", "ask"):
            gesture.pop(key, None)
        words, line = "", ""
        if item in PUSH_SIDES:
            size = design.width if axis == "x" else design.height
            if typed is not None:
                by = size - typed if item == "left" else typed - size
        else:
            line = push_line(design, item)
            divider = design.divider(line)
            old = solved.lines[line].at.value
            half = divider.panel() / 2
            if typed is not None:                   # the space it opens: before it moved forward, after it backward
                forward = by >= 0
                point = old - half - 0.5 if forward else old + half + 0.5
                leaf = self._leaf_at(design, solved, *((point, across) if axis == "x" else (across, point)), axis)
                if leaf is not None:
                    by = (typed - leaf[1]) * (1 if forward else -1)
            elif line == item:
                snapped = self._snap(gesture, divider, old + by)
                if snapped is not None:
                    gesture["at"] = (x, z)
                    self._show(snapped, gesture["words"])
                    return
            if line != item:
                words = tr("{divider} moves with {ref} (in line with it)", divider=item, ref=line) + " · "
            if divider.rule == "equal" and not lone_equal(design, line):      # two equal spaces: no question
                gesture["ask"] = "equal"
                self._asks = tr("{divider} shares its space out equally: moved by itself, the spaces are no longer "
                                "equal. On release you choose.", divider=line)
        by = float(round(by))
        preview, reason = self._clamped(gesture, item, by)
        by = gesture["by"]
        gesture["result"] = by
        if item == "left":
            self._offset = by * self._frame()[0]
        new = layout(preview)
        if item in PUSH_SIDES:
            size = preview.width if axis == "x" else preview.height
            words += (tr("Width {size} mm", size=f"{size:g}") if axis == "x" else
                      tr("Height {size} mm", size=f"{size:g}")) + f" ({by:+g})"
            edge = 0.5 if item == "left" else size - 0.5
            leaf = self._leaf_at(preview, new, *((edge, across) if axis == "x" else (across, edge)), axis)
            if leaf is not None:
                words += f" · {leaf[0]} {leaf[1]:g} mm"
        else:
            at, half = new.lines[line].at.value, design.divider(line).panel() / 2
            sizes = []
            for point in (at - half - 0.5, at + half + 0.5):
                leaf = self._leaf_at(preview, new, *((point, across) if axis == "x" else (across, point)), axis)
                if leaf is not None:
                    sizes.append(f"{leaf[0]} {round(leaf[1], 1):g} mm")
            words += f"{line} {by:+g} mm" + (" · " + " | ".join(sizes) if sizes else "")
        if reason:
            words += " · " + tr("it stops here: {reason}", reason=reason)
        self._show(preview, words + (f"  [{self._typed}]" if self._typed else ""), reason or self._asks)

    def _clamped(self, gesture: dict[str, Any], item: str, by: float) -> tuple[Design, str]:
        """(the design pushed by ``by``, "") — or, where that does not fit, pushed as far as it goes (whole mm, found
        between the last place that fitted and the mouse) and the reason."""
        design = self.design
        try:
            pushed = push(design, item, by)
            gesture["by"] = by
            return pushed, ""
        except ValueError as exc:
            reason = str(exc)
        last = gesture.get("by", 0.0)
        low = last if last * by > 0 and abs(last) < abs(by) else 0.0
        high = by
        while abs(high - low) > 1:
            middle = float(round((low + high) / 2))
            if middle in (low, high):
                break
            try:
                push(design, item, middle)
                low = middle
            except ValueError as exc:
                high, reason = middle, str(exc)     # said as it is just past where it stops
        gesture["by"] = low
        return (push(design, item, low) if low else design), reason

    def _show(self, preview: Design, words: str, problem: str = "") -> None:
        self._wrong = False
        self._gesture["words"] = words
        self.preview = preview
        self.problem.emit(problem)
        self._solve()
        self.update()

    def _copy_to(self, gesture: dict[str, Any], x: float, z: float) -> Design:
        """A copy of a line pulled out to a point: a new line of its kind splits the space there (typed digits: the
        gap between the two boards)."""
        design, axis, solved = self.design, gesture["axis"], gesture["solved"]
        k = 0 if axis == "x" else 1
        across = gesture["from"][1 - k]
        at = (x, z)[k]
        half = gesture["thickness"] / 2 if gesture["line_kind"] == "shared" else 0.0
        source_half = gesture["thickness"] / 2 if gesture["line_kind"] == "shared" else 0.0
        if self._typed:
            ahead = 1 if at >= gesture["source"] else -1
            at = gesture["source"] + ahead * (float(self._typed) + source_half + half)
        at = float(round(at))
        gesture["at"] = (x, z)
        leaf = self._leaf_at(design, solved, *((at, across) if axis == "x" else (across, at)), axis)
        if leaf is None:
            raise ValueError(tr("Pull the copy into a space of the furniture."))
        low = solved.regions[leaf[0]].outer[INDEX[axis]][0].value
        gap = abs(at - gesture["source"]) - half - source_half
        gesture["result"] = {"space": leaf[0], "axis": axis, "rule": "from_low", "value": round(at - low, 1),
                             "kind": gesture["line_kind"], "thickness": gesture["thickness"]}
        gesture["words"] = tr("A copy {gap} mm away, in {space}", gap=f"{round(gap, 1):g}", space=leaf[0]) + (
            f"  [{self._typed}]" if self._typed else "")
        args = gesture["result"]
        return split(design, args["space"], axis, "from_low", args["value"], args["kind"], args["thickness"])

    def gesture_to(self, x: float, z: float) -> None:
        """The live preview of a drag to a point (mm): the design changed by the meaning of the gesture and solved
        again for the drawing only; a refused one is drawn red with its reason."""
        gesture, design = self._gesture, self.design
        self._asks = ""
        if gesture["kind"] == "push":
            self._push_to(gesture, x, z)
            return
        typed = float(self._typed) if self._typed else None
        if gesture["kind"] == "handle":
            outcome = junctions.drag(design, gesture["handle"], x, z, typed=typed, reach=GRAB / self._frame()[0])
            gesture["outcome"], gesture["at"], gesture["result"] = outcome, (x, z), outcome.command
            gesture["words"] = (outcome.words or outcome.problem) + (f"  [{self._typed}]" if self._typed else "")
            self._wrong = outcome.design is None and bool(outcome.problem)
            self.preview = outcome.design
            self._asks = tr("On release you choose what it does.") if outcome.choices else ""
            self.problem.emit(outcome.problem or self._asks)
            self._solve()
            self.update()
            return
        if typed is not None:                   # a typed size wins over the mouse
            if gesture["kind"] == "stretch":
                x, z = (typed, z) if gesture["edge"] == "right" else (x, typed)
            elif gesture["kind"] == "plinth":
                z = gesture["from"] + typed - gesture["plinth"]
            elif gesture["kind"] == "corner":
                z = typed
        try:
            kind = gesture["kind"]
            if kind == "stretch":
                if gesture["edge"] == "right":
                    width = float(max(1, round(x)))
                    gesture["words"] = tr("Width {size} mm", size=f"{width:g}")
                    gesture["result"] = (width, design.height)
                else:
                    height = float(max(1, round(z)))
                    gesture["words"] = tr("Height {size} mm", size=f"{height:g}")
                    gesture["result"] = (design.width, height)
                preview = resize(design, *gesture["result"])
            elif kind == "plinth":
                plinth = float(max(0, round(gesture["plinth"] + z - gesture["from"])))
                gesture["words"] = tr("Plinth {size} mm", size=f"{plinth:g}")
                gesture["result"] = plinth
                preview = set_plinth(design, plinth)
            elif kind == "line":
                preview = self._line_to(gesture, x, z)
            elif kind == "copy":
                preview = self._copy_to(gesture, x, z)
            else:
                preview = self._corner_to(gesture, x, z)
        except ValueError as exc:
            self._wrong = True              # shown red at the last place that fits; never sent
            self.problem.emit(str(exc))
            self.update()
            return
        self._wrong = False
        self.preview = preview
        self.problem.emit(self._asks)
        self._solve()
        self.update()

    def _line_to(self, gesture: dict[str, Any], x: float, z: float) -> Design:
        """A line moved by itself: a distance stays a distance, a share a share (from its own side of the space); equal
        spaces cannot stay equal, so the line goes where it is dropped and the release asks."""
        divider = self.design.divider(gesture["item"])
        at = (x if divider.axis == "x" else z) - gesture.get("grip", 0.0)
        gesture.pop("align", None)
        gesture.pop("boards", None)
        snapped = self._snap(gesture, divider, at)
        if snapped is not None:
            return snapped
        rule = divider.rule if divider.rule in DISTANCE_RULES or divider.rule == "ratio" else "width_low"
        value, rule = self.value_at(divider.id, at, rule)
        gesture["at"], gesture["result"] = float(round(at)), (value, rule)
        if divider.rule == "equal" and not lone_equal(self.design, divider.id):
            self._asks = tr("{divider} shares its space out equally: moved by itself, the spaces are no longer equal. "
                            "On release you choose.", divider=divider.id)
        elif divider.rule == ALIGN:
            self._asks = tr("{divider} stands in line with {ref}: moved by itself it leaves it. On release you choose.",
                            divider=divider.id, ref=divider.ref)
        gesture["words"] = f"{divider.id} · {rule_words()[rule]} " + (f"{value:.2f}" if rule == "ratio"
                                                                       else f"{value:g} mm")
        return move(self.design, divider.id, value, rule)

    def _snap(self, gesture: dict[str, Any], divider: Any, at: float) -> Design | None:
        """A line dropped near another board of its kind comes in line with it, board to board (``boards``: the
        release offers to join them); near another line it is joined to it (``align``). None: no snap."""
        reach = GRAB / self._frame()[0]
        solved = layout(self.design)
        snaps = []                              # (how far, a board it carries and the board it meets | a line)
        boards = [b for b in board_list(self.design, solved) if b.axis == divider.axis]
        carried = {b.line for b in boards}      # lines with a board on them: board to board, never line to line
        if boards:                              # board to board: their middles in one plane
            for own in (b for b in boards if b.line == divider.id):
                for other in boards:
                    gap = abs(at + own.offset - other.centre)
                    if other.line != divider.id and gap <= reach:
                        snaps.append((gap, own.key, other.key))
        for other in self.design.dividers:      # dropped on another line of its kind: joined to it
            gap = abs(solved.lines[other.id].at.value - at)
            if other.id != divider.id and other.axis == divider.axis and gap <= reach and \
                    not (divider.id in carried and other.id in carried):
                snaps.append((gap, "", other.id))
        for _, own, other in sorted(snaps):
            try:
                joined = align(self.design, own, other) if own else move(self.design, divider.id, 0.0, ALIGN, other)
            except ValueError:
                continue
            if own:
                gesture["boards"] = (own, other)
                gesture["words"] = tr("{board} in line with {other}", board=own, other=other)
            else:
                gesture["align"] = other
                gesture["words"] = tr("{divider} in line with {ref}", divider=divider.id, ref=other)
            gesture["at"], gesture["result"] = float(round(at)), (0.0, ALIGN)
            return joined
        return None

    def _corner_to(self, gesture: dict[str, Any], x: float, z: float) -> Design:
        """A top corner (a point of a top contour) moved. A point between the ends moves freely between its
        neighbours; an end moves up and down (a slope) — or, pulled in, cuts the corner off: the end stays on the side
        lower down (45°, or where the mouse is) and the corner moves in (a side at an angle). The outer top panel
        follows the new top (one board along each piece)."""
        design, owner = self.design, gesture["owner"]
        points = [list(p) for p in gesture["points"]]
        index = gesture["index"]
        last = len(points) - 1
        inward = (x - points[index][0]) * (1 if index == 0 else -1)
        if 0 < index < last:
            points[index][0] = float(round(min(max(x, points[index - 1][0] + 1), points[index + 1][0] - 1)))
            points[index][1] = float(round(z))
        elif inward > 10 and inward > abs(z - points[index][1]) / 2:     # pulled in: the corner cut off
            end_x, end_z = points[index]
            low = min(end_z - inward, z) if z < end_z - 1 else end_z - inward
            corner = [float(round(end_x + inward * (1 if index == 0 else -1))), end_z]
            side = [end_x, float(round(low))]
            points = ([side, corner] + points[1:]) if index == 0 else (points[:-1] + [corner, side])
        else:
            points[index][1] = float(round(z))
        gesture["result"] = [tuple(p) for p in points]
        gesture["words"] = tr("Corner at {height} mm", height=f"{points[index][1]:g}") if len(points) == \
            len(gesture["points"]) else tr("Corner cut off: {size} mm", size=f"{inward:g}")
        if owner == design.root and not design.space(owner).top:
            return set_top(design, gesture["result"])
        return set_section_top(design, owner, gesture["result"])

    def value_at(self, divider_id: str, at: float, rule: str | None = None) -> tuple[float, str]:
        """(value, rule) that put a line at ``at`` mm: in ``rule``'s terms, else its own rule's; a dragged share or
        equal spaces turn into the clear width of the space on its low side (the line keeps the width it was given)."""
        design = self.design
        divider = design.divider(divider_id)
        region = layout(design).regions[divider.space]
        axis = INDEX[divider.axis]
        low, high = (v.value for v in region.outer[axis])
        clear_low, clear_high = (v.value for v in region.clear[axis])
        half = divider.panel() / 2
        spaces = {s.id: s for s in design.spaces}
        rule = rule or (divider.rule if divider.rule in DISTANCE_RULES else "width_low")
        if rule == "ratio":
            return round(min(0.99, max(0.01, (at - low) / (high - low))), 3), rule
        at = round(at)
        if rule == "from_low":
            value = at - low
        elif rule == "from_high":
            value = high - at
        elif rule == "width_low":
            own = dict(spaces[divider.low].edges).get("right" if divider.axis == "x" else "top", 0.0)
            value = at - clear_low - half - own
        else:
            own = dict(spaces[divider.high].edges).get("left" if divider.axis == "x" else "bottom", 0.0)
            value = clear_high - at - half - own
        return max(1.0, round(value)), rule

    def mouseReleaseEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        self._press = None                      # a click: it selected, nothing pushed
        if self._gesture is not None:
            self._finish_gesture()

    def _finish_gesture(self) -> None:
        gesture, self._gesture, self._fixed, self._offset = self._gesture, None, None, 0.0
        preview, self.preview = self.preview, None
        wrong, asks = self._wrong, self._asks
        self._wrong, self._asks = False, ""
        self._solve()
        self.update()
        if preview is None or wrong or "result" not in gesture:
            return
        kind = gesture["kind"]
        if kind == "stretch":
            if gesture["result"] != (self.design.width, self.design.height):
                self.resized.emit(*gesture["result"])
        elif kind == "plinth":
            if gesture["result"] != self.design.plinth:
                self.plinth_moved.emit(gesture["result"])
        elif kind == "push":
            if gesture.get("boards"):
                self.boards_aligned.emit(*gesture["boards"])
            elif gesture.get("align"):
                self.aligned.emit(gesture["item"], gesture["align"])
            elif gesture.get("by"):
                self.pushed.emit(gesture["item"], gesture["by"], gesture.get("ask", ""))
        elif kind == "copy":
            self.copied.emit(dict(gesture["result"]))
        elif kind == "handle":
            outcome = gesture["outcome"]
            if outcome.command is not None:
                self.operated.emit({"handle": gesture["handle"], "at": gesture["at"], "outcome": outcome,
                                    "typed": float(self._typed) if self._typed else None,
                                    "reach": GRAB / self._frame()[0]})
        elif kind == "line":
            if gesture.get("boards"):
                self.boards_aligned.emit(*gesture["boards"])
            elif gesture.get("align"):
                self.aligned.emit(gesture["item"], gesture["align"])
            elif asks:
                self.conflict.emit(gesture["item"], gesture["at"])
            else:
                value, rule = gesture["result"]
                if preview.divider(gesture["item"]) != self.design.divider(gesture["item"]):
                    self.moved.emit(gesture["item"], value, rule)
        elif preview != self.design:
            owner = gesture["owner"]
            self.contoured.emit(gesture["result"], "" if owner == self.design.root and not
                                self.design.space(owner).top else owner)
        self.problem.emit("")

    def cancel(self) -> None:
        """Esc: the drag is dropped, nothing is sent."""
        self._press = None
        if self._gesture is None:
            return
        self._gesture, self._fixed, self.preview, self._offset = None, None, None, 0.0
        self._wrong, self._asks = False, ""
        self._solve()
        self.update()
        self.problem.emit(tr("Cancelled; nothing changed."))

    def _type(self, key: Any) -> None:
        """Digits typed while dragging: the exact size (Enter applies it, Backspace takes a digit back)."""
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if self._typed:
                self._finish_gesture()
            return
        self._typed = self._typed[:-1] if key == Qt.Key.Key_Backspace else (self._typed + chr(int(key)))[:5]
        at = self._gesture.get("at") if self._gesture else None
        if isinstance(at, tuple):
            self.gesture_to(*at)
        elif self._gesture is not None:
            self.gesture_to(self.design.width, self.design.height)

    # ------------------------------------------------------------------ the keyboard (the canvas has the focus)
    def event(self, event: Any) -> bool:  # noqa: D102 - Qt API
        from mobilya.ui.qt import QEvent
        if self.editable and event.type() == QEvent.Type.ShortcutOverride and self._keys(event):
            event.accept()                      # Esc, Ctrl+Z, Ctrl+Y are the canvas's while it has the focus
            return True
        return super().event(event)

    def _keys(self, event: Any) -> str:
        key, modifiers = event.key(), event.modifiers()
        ctrl = bool(modifiers & Qt.KeyboardModifier.ControlModifier)
        if key == Qt.Key.Key_Escape and self._gesture is not None:
            return "cancel"
        if self._gesture is not None and (int(Qt.Key.Key_0) <= int(key) <= int(Qt.Key.Key_9) or key in (
                Qt.Key.Key_Backspace, Qt.Key.Key_Return, Qt.Key.Key_Enter)):
            return "type"
        if ctrl and key == Qt.Key.Key_Z and not modifiers & Qt.KeyboardModifier.ShiftModifier:
            return "undo"
        if ctrl and (key == Qt.Key.Key_Y or key == Qt.Key.Key_Z):
            return "redo"
        return ""

    def keyPressEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        action = self._keys(event) if self.editable else ""
        if action == "cancel":
            self.cancel()
        elif action == "type":
            self._type(event.key())
        elif action and self._gesture is None:
            self.history.emit(action)
        else:
            super().keyPressEvent(event)


__all__ = ["CanvasView", "contour", "panel_rects", "rule_words"]
