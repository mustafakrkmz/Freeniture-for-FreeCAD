from mobilya.ui.qt import QRectF, QSize, Qt
from mobilya.ui.qt import QColor, QPainter, QPaintEvent
from mobilya.ui.qt import QSizePolicy, QWidget

from mobilya.domain.cabinet import Cabinet
from mobilya.i18n import tr
from mobilya.services.nesting import SheetLayout
from mobilya.ui.drawings import MUTED, paint_cabinet, paint_sheet, sheet_title


class CabinetDrawing(QWidget):
    """Live front elevation + side section of the spec currently in the form."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.cabinet: Cabinet | None = None
        self.error = ""
        self.show_fronts = True
        self.elevation = 0.0
        self.extra: tuple = ()              # the bound boards placed in the cabinet (November 2026)
        self.setMinimumSize(300, 200)

    def set_cabinet(self, cabinet: Cabinet | None, error: str = "", elevation: float = 0.0,
                    extra: tuple = ()) -> None:
        self.cabinet, self.error, self.elevation, self.extra = cabinet, error, elevation, tuple(extra)
        self.update()

    def set_show_fronts(self, visible: bool) -> None:
        self.show_fronts = visible
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("white"))
        if self.cabinet is None:
            painter.setPen(MUTED)
            painter.drawText(self.rect().adjusted(20, 20, -20, -20),
                             Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                             self.error or tr("Enter the values; the drawing updates live here."))
        else:
            paint_cabinet(painter, QRectF(self.rect()).adjusted(8, 8, -8, -8), self.cabinet, self.show_fronts,
                          self.elevation, self.extra)
        painter.end()


class SheetPlan(QWidget):
    """All nested sheets stacked vertically; height follows the available width."""

    SPACING = 18

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.layouts: list[SheetLayout] = []
        self.outlines: dict = {}
        self.offcuts: dict = {}
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

    def set_layouts(self, layouts: list[SheetLayout], outlines: dict | None = None, offcuts: dict | None = None
                    ) -> None:
        self.layouts = list(layouts)
        self.outlines = dict(outlines or {})       # stage BP4: the shaped boards' outlines
        self.offcuts = dict(offcuts or {})         # October 2026: layout index → the offcuts the cut leaves
        self.updateGeometry()
        self.adjustSize()
        self.update()

    def _sheet_height(self, layout: SheetLayout, width: int) -> int:
        return int(width * layout.sheet_width / layout.sheet_length) + 24

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        usable = max(width - 16, 100)
        return max(120, sum(self._sheet_height(layout, usable) + self.SPACING for layout in self.layouts))

    def sizeHint(self) -> QSize:
        width = max(self.width(), 600)
        return QSize(width, self.heightForWidth(width))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        wanted = self.heightForWidth(self.width())
        if self.minimumHeight() != wanted:
            self.setMinimumHeight(wanted)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("white"))
        if not self.layouts:
            painter.setPen(MUTED)
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter,
                             tr("The sheet plan needs a cabinet in the project."))
        top = 8
        width = max(self.width() - 16, 100)
        for index, layout in enumerate(self.layouts, 1):
            height = self._sheet_height(layout, width)
            paint_sheet(painter, QRectF(8, top, width, height), layout, sheet_title(layout, index, len(self.layouts)),
                        self.outlines, self.offcuts.get(index - 1, ()))
            top += height + self.SPACING
        painter.end()
