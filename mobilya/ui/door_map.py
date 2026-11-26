"""The door map of the form (October 2026): the cabinet from the front, every gap between its shelves a box to click.

Like the gap map of the drawers, every gap of every bay is a cell (rows from the bottom, a column per bay). A click
selects a cell (or the door on it), Ctrl+click adds cells to the selection or takes them out, Shift+click selects the
rectangle from the last clicked cell (a whole row or column in one go); the form's buttons then put one door over the
selected cells (merged), a door on each, merge doors, split a merged door (into its gaps, rows or bays) or take doors
off. The doors of the map are drawn over their cells with a line on their hinge edge; the bays whose doors come from
the number of doors are drawn grey, a gap with a drawer is drawn as that drawer (a door put over it closes it in
front). Pure drawing and clicks: the form keeps the doors (``Cabinet.gap_doors``) and builds the cabinet.
"""
from typing import Any

from mobilya.domain.cabinet import Cabinet
from mobilya.i18n import tr
from mobilya.ui.qt import QBrush, QColor, QPainter, QPen, QRectF, QSizePolicy, Qt, QWidget, Signal

CARCASS = QColor("#d9a066")
GAP = QColor("#f4efe6")
HOVER = QColor("#cfe3f5")
DOOR = QColor("#4f9a8f")
SELECTED = QColor("#e8743b")
RULED = QColor("#b9bdc3")
DRAWER = QColor("#5b8fc7")
OUTLINE = QColor("#5f5850")
MARGIN = 6.0


class DoorMap(QWidget):
    """``selection_changed()``: the selected cells changed (``selected``: a set of (bay 0-based, gap 1-based))."""
    selection_changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setMouseTracking(True)
        self.setMinimumHeight(190)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.cabinet: Cabinet | None = None
        self.selected: set[tuple[int, int]] = set()
        self._cells: dict[tuple[int, int], tuple[float, float, float, float]] = {}
        self._boxes: list[tuple[QRectF, int, int]] = []
        self._hover: tuple[int, int] | None = None
        self._anchor: tuple[int, int] | None = None     # the cell a Shift+click selects the rectangle from

    # ------------------------------------------------------------------ data
    def set_cabinet(self, cabinet: Cabinet | None) -> None:
        self.cabinet = cabinet
        self._cells = {(bay, gap): (x0, x1, z0, z1) for bay, gap, x0, x1, z0, z1 in cabinet.gaps()} \
            if cabinet is not None else {}
        self.selected = {cell for cell in self.selected if cell in self._cells and self.free_or_door(cell)}
        if self._anchor not in self._cells:
            self._anchor = None
        self._hover = None
        self.update()

    def cells(self) -> dict[tuple[int, int], tuple[float, float, float, float]]:
        """(bay, gap) -> (x0, x1, z0, z1) of every gap between the shelves."""
        return dict(self._cells)

    def ruled(self, cell: tuple[int, int]) -> bool:
        """The cell's bay has its doors by the number of doors (not on the map)."""
        return self.cabinet is not None and cell[0] in self.cabinet.door_bays()

    def drawer(self, cell: tuple[int, int]) -> bool:
        """The cell has a drawer between the shelves (the drawers' gap map)."""
        return self.cabinet is not None and cell in self.cabinet.gap_drawer_slots()

    def free_or_door(self, cell: tuple[int, int]) -> bool:
        return not self.ruled(cell)

    def doors(self) -> list[tuple[Any, list[tuple[int, int]]]]:
        """(door leaf, its cells) of every door of the map as built (left-out doors are not there)."""
        if self.cabinet is None or not self.cabinet.gap_doors:
            return []
        result = []
        for leaf in self.cabinet.door_leaves():
            if leaf.span:
                result.append((leaf, self.cabinet.gap_door_cells(leaf.span) or []))
        return result

    def door_at(self, cell: tuple[int, int]) -> Any:
        return next((leaf for leaf, cells in self.doors() if cell in cells), None)

    def selected_doors(self) -> list[Any]:
        found = []
        for leaf, cells in self.doors():
            if self.selected & set(cells) and leaf not in found:
                found.append(leaf)
        return found

    # ------------------------------------------------------------------ drawing
    def _frame(self) -> tuple[float, float, float]:
        cabinet = self.cabinet
        width, height = float(cabinet.width), float(cabinet.height)
        scale = min((self.width() - 2 * MARGIN) / width, (self.height() - 2 * MARGIN) / height)
        return scale, (self.width() - width * scale) / 2, (self.height() - height * scale) / 2

    def _rect(self, x0: float, x1: float, z0: float, z1: float) -> QRectF:
        scale, dx, dy = self._frame()
        top = dy + (self.cabinet.height - z1) * scale
        return QRectF(dx + x0 * scale, top, (x1 - x0) * scale, (z1 - z0) * scale)

    def paintEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._boxes = []
        cabinet = self.cabinet
        if cabinet is None or not self._cells:
            painter.setPen(QPen(OUTLINE))
            painter.drawText(QRectF(0, 0, self.width(), self.height()), Qt.AlignmentFlag.AlignCenter,
                             tr("This cabinet has no gaps between shelves for doors."))
            painter.end()
            return
        painter.setPen(QPen(OUTLINE, 1.0))
        painter.setBrush(QBrush(CARCASS))
        painter.drawRect(self._rect(0.0, float(cabinet.width), 0.0, float(cabinet.height)))
        for (bay, gap), (x0, x1, z0, z1) in sorted(self._cells.items()):
            rect = self._rect(x0, x1, z0, z1)
            self._boxes.append((rect, bay, gap))
            ruled, drawer = self.ruled((bay, gap)), self.drawer((bay, gap))
            fill = RULED if ruled else DRAWER if drawer else HOVER if self._hover == (bay, gap) else GAP
            painter.setPen(QPen(OUTLINE, 0.8))
            painter.setBrush(QBrush(fill))
            painter.drawRect(rect)
            if ruled and rect.height() > 12:
                painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, tr("doors by count"))
            elif drawer and rect.height() > 12:
                painter.setPen(QPen(QColor("#ffffff")))
                painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, tr("Drawer"))
        for leaf, cells in self.doors():
            if not cells:
                continue
            boxes = [self._cells[cell] for cell in cells]
            rect = self._rect(min(b[0] for b in boxes), max(b[1] for b in boxes), min(b[2] for b in boxes),
                              max(b[3] for b in boxes)).adjusted(2, 2, -2, -2)
            if leaf.pair:                       # a leaf of a pair: its half of the door
                half = rect.width() / 2
                rect = rect.adjusted(0, 0, -half - 1, 0) if leaf.pair == 1 else rect.adjusted(half + 1, 0, 0, 0)
            painter.setPen(QPen(OUTLINE, 1.0))
            fill = QColor(DOOR)
            if leaf.fit == "inset":
                fill = fill.lighter(125)
            painter.setBrush(QBrush(fill))
            painter.drawRect(rect)
            hinge = QPen(QColor("#ffffff"), 3.0)
            painter.setPen(hinge)
            side = leaf.hinge_side
            if side == "left":
                painter.drawLine(rect.topLeft(), rect.bottomLeft())
            elif side == "right":
                painter.drawLine(rect.topRight(), rect.bottomRight())
            elif side == "top":
                painter.drawLine(rect.topLeft(), rect.topRight())
            else:
                painter.drawLine(rect.bottomLeft(), rect.bottomRight())
            painter.setPen(QPen(QColor("#ffffff")))
            text = tr("part|Door") + (" · " + tr("inset") if leaf.fit == "inset" else "")
            if any(self.drawer(cell) for cell in cells):
                text += "\n" + tr("drawer behind")
            painter.drawText(rect.adjusted(3, 0, -3, 0), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                             text if rect.height() > 12 else "")
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(SELECTED, 2.5))
        for cell in self.selected:
            if cell in self._cells:
                painter.drawRect(self._rect(*self._cells[cell]).adjusted(1, 1, -1, -1))
        painter.end()

    # ------------------------------------------------------------------ clicks
    def _at(self, point: Any) -> tuple[int, int] | None:
        return next(((bay, gap) for rect, bay, gap in self._boxes if rect.contains(point)), None)

    def mouseMoveEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        found = self._at(event.position() if hasattr(event, "position") else event.pos())
        if found != self._hover:
            self._hover = found
            self.setCursor(Qt.CursorShape.PointingHandCursor if found else Qt.CursorShape.ArrowCursor)
            if found is not None:
                self.setToolTip(tr("Bay {bay}, gap {gap}: a drawer is in it; a door over it closes it in front (the "
                                   "drawer stands behind the door).", bay=found[0] + 1, gap=found[1]) if self.drawer(found) else
                                tr("Bay {bay}, gap {gap}: click to select it, Ctrl+click to add it to the selection, "
                                   "Shift+click to select the rectangle up to it.", bay=found[0] + 1, gap=found[1]))
            self.update()

    def leaveEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        self._hover = None
        self.update()

    def mousePressEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        if event.button() != Qt.MouseButton.LeftButton:
            return
        found = self._at(event.position() if hasattr(event, "position") else event.pos())
        if found is not None:
            modifiers = event.modifiers()
            self.click_cell(*found, add=bool(modifiers & Qt.KeyboardModifier.ControlModifier),
                            extend=bool(modifiers & Qt.KeyboardModifier.ShiftModifier))

    def _with_doors(self, cells: set[tuple[int, int]]) -> set[tuple[int, int]]:
        """The cells and every cell of the doors on them (a door is selected whole)."""
        result = set(cells)
        for _leaf, door_cells in self.doors():
            if result & set(door_cells):
                result |= set(door_cells)
        return result

    def rectangle(self, first: tuple[int, int], last: tuple[int, int]) -> set[tuple[int, int]]:
        """The cells inside the rectangle two cells span on the front (bays side by side, gaps one above the other),
        without the bays whose doors come by the number of doors, with the doors on them whole."""
        boxes = [self._cells[first], self._cells[last]]
        x0, x1 = min(b[0] for b in boxes), max(b[1] for b in boxes)
        z0, z1 = min(b[2] for b in boxes), max(b[3] for b in boxes)
        inside = {cell for cell, (a, b, c, d) in self._cells.items()
                  if a >= x0 - 0.5 and b <= x1 + 0.5 and c >= z0 - 0.5 and d <= z1 + 0.5 and self.free_or_door(cell)}
        return self._with_doors(inside)

    def click_cell(self, bay: int, gap: int, add: bool = False, extend: bool = False) -> None:
        """A click on a cell (tests and the keyboard too): select it, or with ``add`` (Ctrl) add it to the selection or
        take it out, or with ``extend`` (Shift) select the rectangle from the last clicked cell to it (added to the
        selection with Ctrl too). A click on a door selects all of its cells."""
        cell = (bay, gap)
        if cell not in self._cells or not self.free_or_door(cell):
            return
        anchor = self._anchor if self._anchor in self._cells else None
        if extend and anchor is not None:
            group = self.rectangle(anchor, cell)
            self.selected = self.selected | group if add else group
        else:
            group = self._with_doors({cell})
            if add:
                self.selected = self.selected - group if group <= self.selected else self.selected | group
            else:
                self.selected = group
            self._anchor = cell
        self.update()
        self.selection_changed.emit()

    def clear_selection(self) -> None:
        self.selected = set()
        self._anchor = None
        self.update()
        self.selection_changed.emit()
