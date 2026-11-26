"""The gap map of the form: the cabinet seen from the front, every gap between its shelves a box to click.

A click puts a drawer into that gap (``Cabinet.gap_drawers``) or takes it out again; the drawer block at the bottom or
the top of a bay is drawn grey (it is set with the number of drawers above), a gap closed by a door of the door map
is drawn as that door (a drawer put there stands behind it). Pure drawing and clicks: the form keeps
the list and builds the cabinet.
"""
from typing import Any

from mobilya.domain.cabinet import Cabinet
from mobilya.i18n import tr
from mobilya.ui.qt import QBrush, QColor, QPainter, QPen, QRectF, QSizePolicy, Qt, QWidget, Signal

CARCASS = QColor("#d9a066")
GAP = QColor("#f4efe6")
HOVER = QColor("#cfe3f5")
DRAWER = QColor("#5b8fc7")
DOOR = QColor("#4f9a8f")
BLOCK = QColor("#b9bdc3")
FITTING = QColor("#8a6fb3")         # October 2026: a hanging rail, a pull-out basket or a trouser rack in the gap
FITTING_WORDS = {"rail": "Hanging rail", "basket": "Pull-out basket", "trouser": "Trouser rack"}
OUTLINE = QColor("#5f5850")
MARGIN = 6.0


class GapMap(QWidget):
    """``toggled(bay, gap)``: the user clicked gap ``gap`` (1-based, from the bottom) of bay ``bay`` (0-based)."""
    toggled = Signal(int, int)

    def __init__(self) -> None:
        super().__init__()
        self.setMouseTracking(True)
        self.setMinimumHeight(170)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.cabinet: Cabinet | None = None
        self.chosen: set[tuple[int, int]] = set()
        self.doors: set[tuple[int, int]] = set()
        self.fittings: dict[tuple[int, int], str] = {}
        self._boxes: list[tuple[QRectF, int, int]] = []
        self._hover: tuple[int, int] | None = None

    def set_cabinet(self, cabinet: Cabinet | None, chosen: Any = (), doors: Any = (), fittings: Any = None) -> None:
        """The cabinet to draw (its shelves as built), the gaps that have a drawer, those a map door closes and the
        fittings in the gaps ((bay, gap) -> kind)."""
        self.cabinet = cabinet
        self.chosen = set(chosen)
        self.doors = set(doors)
        self.fittings = dict(fittings or {})
        self._hover = None
        self.update()

    def gap_count(self) -> int:
        return len(self.cabinet.gaps()) if self.cabinet is not None else 0

    # ------------------------------------------------------------------ drawing
    def _frame(self) -> tuple[float, float, float]:
        """(scale, x offset, y offset) that fit the cabinet's front into the widget."""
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
        if cabinet is None or not cabinet.gaps():
            painter.setPen(QPen(OUTLINE))
            painter.drawText(QRectF(0, 0, self.width(), self.height()), Qt.AlignmentFlag.AlignCenter,
                             tr("This cabinet has no gaps between shelves for drawers."))
            painter.end()
            return
        painter.setPen(QPen(OUTLINE, 1.0))
        painter.setBrush(QBrush(CARCASS))
        painter.drawRect(self._rect(0.0, float(cabinet.width), 0.0, float(cabinet.height)))
        parts = {p.role: p for p in cabinet.parts()}
        for part in parts.values():               # the drawer block of a bay (bottom or top), as it is built
            if part.group == "drawer" and part.role.endswith("_side_l") and cabinet.gap_of(part.role) is None:
                left, right = cabinet.bay_uprights(max(part.bay, 0))
                x0 = parts[left].position[0] + parts[left].size[0]
                x1 = parts[right].position[0]
                painter.setBrush(QBrush(BLOCK))
                painter.drawRect(self._rect(x0, x1, part.position[2], part.position[2] + part.size[2]))
        for bay, gap, x0, x1, z0, z1 in cabinet.gaps():
            rect = self._rect(x0, x1, z0, z1)
            self._boxes.append((rect, bay, gap))
            chosen = (bay, gap) in self.chosen
            door = (bay, gap) in self.doors
            fitting = self.fittings.get((bay, gap))
            fill = DRAWER if chosen else FITTING if fitting else DOOR if door else                 HOVER if self._hover == (bay, gap) else GAP
            painter.setPen(QPen(OUTLINE, 0.8))
            painter.setBrush(QBrush(fill))
            painter.drawRect(rect)
            painter.setPen(QPen(QColor("#ffffff") if chosen or door or fitting else OUTLINE))
            text = tr(FITTING_WORDS[fitting]) if fitting else tr("Drawer behind the door") if chosen and door else                 tr("Drawer") if chosen else tr("part|Door") + "  +" if door else "+"
            painter.drawText(rect.adjusted(3, 0, -3, 0), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                             text if rect.height() > 12 else "")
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
                bay, gap = found
                self.setToolTip(tr("Bay {bay}, gap {gap}: a door of the door map closes it; click to put a drawer "
                                   "behind the door or take it out.", bay=bay + 1, gap=gap) if found in self.doors else
                                tr("Bay {bay}, gap {gap}: click to put a drawer in it or take it out.",
                                   bay=bay + 1, gap=gap))
            self.update()

    def leaveEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        self._hover = None
        self.update()

    def mousePressEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        if event.button() != Qt.MouseButton.LeftButton:
            return
        found = self._at(event.position() if hasattr(event, "position") else event.pos())
        if found is not None:
            self.toggled.emit(*found)

    def click_gap(self, bay: int, gap: int) -> None:
        """Tests and the keyboard: the same as clicking that gap."""
        self.toggled.emit(bay, gap)
