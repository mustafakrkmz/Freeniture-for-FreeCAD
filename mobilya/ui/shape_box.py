"""The shape of a board in "This part" (November 2026): its picture, its corners and edges, and the Sketcher.

The picture shows the board as it stands in the cabinet (a side or a door upright, a shelf lying): the rectangle it is
cut from dashed, its outline filled, and the names of its edges. Under it every feature of the shape is a line with ✕
(take it off). A feature is put on with the kind (rounded, chamfered or notched corner, arched or hollow edge), the
corner or the edge (in the cabinet's words) and its sizes; the picture shows it before it is put on.

"Draw in the Sketcher" puts the board's outline on its face in FreeCAD's Sketcher (any line, arc or curve FreeCAD
draws); "Take the drawing" makes what was drawn the board's shape. The box never changes the model itself: it hands
the new shape text to the page (``changed``; "" = the rectangle again, "!reason" when it does not fit) or asks for
the Sketcher (``sketch_requested``, ``take_requested``).
"""
from typing import Any

from mobilya.domain import board_shape as B
from mobilya.i18n import tr
from .fields import NoWheelCombo, NumberBox
from .qt import (
    QBrush, QColor, QFrame, QGridLayout, QHBoxLayout, QLabel, QPainter, QPen, QPointF, QPolygonF, QPushButton, Qt,
    QToolButton, QVBoxLayout, QWidget, Signal,
)

KINDS = ("round", "chamfer", "notch", "arch", "hollow")
DEFAULTS = {"round": (50.0, 0.0), "chamfer": (30.0, 30.0), "notch": (100.0, 70.0), "arch": (50.0, 0.0),
            "hollow": (30.0, 0.0)}
WOOD = QColor("#efdcb4")
INK = QColor("#3c4650")


def KIND_LABELS() -> dict[str, str]:  # noqa: N802 - a table translated when shown
    return {"round": tr("Rounded corner"), "chamfer": tr("Chamfered corner"), "notch": tr("Notched corner"),
            "arch": tr("Arched edge"), "hollow": tr("Hollow edge")}


def SIZE_LABELS() -> dict[str, tuple[str, str]]:  # noqa: N802 - a table translated when shown
    return {"round": (tr("Radius"), ""), "chamfer": (tr("Along the length"), tr("Along the width")),
            "notch": (tr("Along the length"), tr("Along the width")), "arch": (tr("Rise"), ""),
            "hollow": (tr("Depth in"), "")}


class ShapePicture(QWidget):
    """The board's rectangle (dashed) and its outline (filled), as it stands in the cabinet."""

    def __init__(self, board: tuple, upright: bool, names: dict[str, str]) -> None:
        super().__init__()
        self.along, self.across = (board[0], board[1]) if len(board) >= 2 else (0.0, 0.0)
        self.upright = upright
        self.names = names
        self.vertices: tuple = ()
        self.setMinimumHeight(150)
        self.setMaximumHeight(190)

    def show_shape(self, vertices: tuple) -> None:
        self.vertices = vertices
        self.update()

    def _map(self):
        """(u, v) on the board → widget point, the board fitted with room for the edge names."""
        if self.upright:
            across, up = self.across, self.along
        else:
            across, up = self.along, self.across
        margin = 18.0
        k = min((self.width() - 2 * margin) / max(across, 1.0), (self.height() - 2 * margin) / max(up, 1.0))
        x0 = (self.width() - across * k) / 2
        y0 = (self.height() + up * k) / 2

        def point(u: float, v: float) -> QPointF:
            a, b = (v, u) if self.upright else (u, v)
            return QPointF(x0 + a * k, y0 - b * k)
        return point

    def paintEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        if self.along <= 0 or self.across <= 0:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        point = self._map()
        corners = [(0, 0), (self.along, 0), (self.along, self.across), (0, self.across)]
        painter.setPen(QPen(QColor("#9aa4ae"), 1, Qt.PenStyle.DashLine))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPolygon(QPolygonF([point(u, v) for u, v in corners]))
        outline = B.polygon(self.vertices) if self.vertices else corners
        painter.setPen(QPen(INK, 1.4))
        painter.setBrush(QBrush(WOOD))
        painter.drawPolygon(QPolygonF([point(u, v) for u, v in outline]))
        painter.setPen(QPen(QColor("#5b6670")))
        font = painter.font()
        font.setPointSizeF(max(7.0, font.pointSizeF() - 1.5))
        painter.setFont(font)
        middles = {"S1": (0, self.across / 2), "S2": (self.along, self.across / 2), "L1": (self.along / 2, 0),
                   "L2": (self.along / 2, self.across)}
        for code, (u, v) in middles.items():
            p = point(u, v)
            text = code
            metrics = painter.fontMetrics()
            w, h = metrics.horizontalAdvance(text), metrics.height()
            centre = point(self.along / 2, self.across / 2)
            dx, dy = p.x() - centre.x(), p.y() - centre.y()
            x = p.x() + (8 if dx > 1 else -8 - w if dx < -1 else -w / 2)
            y = p.y() + (h if dy > 1 else -4 if dy < -1 else h / 3)
            painter.drawText(QPointF(x, y), text)
        painter.end()


class ShapeBox(QFrame):
    changed = Signal(str)
    sketch_requested = Signal()
    take_requested = Signal()

    def __init__(self, text: str, names: dict[str, str], board: tuple, upright: bool = False,
                 various: bool = False) -> None:
        super().__init__()
        self.setObjectName("card")
        self.text = text or ""
        self.names = names
        self.board = tuple(board)
        self.various = various
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(5)
        self.picture = ShapePicture(self.board, upright, names)
        if len(self.board) >= 2 and not various:
            layout.addWidget(self.picture)
        else:
            self.picture.hide()
        self.lines = QVBoxLayout()
        self.lines.setSpacing(2)
        layout.addLayout(self.lines)
        self.features = self._features(self.text)
        self._fill_lines()
        grid = QGridLayout()
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(4)
        self.kind = NoWheelCombo()
        for kind in KINDS:
            self.kind.addItem(KIND_LABELS()[kind], kind)
        self.place = NoWheelCombo()
        self.first = NumberBox(B.MIN_SIZE, 5000, 1, 1, " mm")
        self.second = NumberBox(B.MIN_SIZE, 5000, 1, 1, " mm")
        self.first_label, self.second_label = QLabel(""), QLabel("")
        grid.addWidget(QLabel(tr("Shape")), 0, 0)
        grid.addWidget(self.kind, 0, 1)
        grid.addWidget(QLabel(tr("Where")), 1, 0)
        grid.addWidget(self.place, 1, 1)
        grid.addWidget(self.first_label, 2, 0)
        grid.addWidget(self.first, 2, 1)
        grid.addWidget(self.second_label, 3, 0)
        grid.addWidget(self.second, 3, 1)
        layout.addLayout(grid)
        self.put = QPushButton(tr("Put it on"))
        self.put.setObjectName("primary")
        self.put.clicked.connect(self._put)
        layout.addWidget(self.put)
        self.note = QLabel("")
        self.note.setWordWrap(True)
        self.note.setObjectName("warning")
        self.note.hide()
        layout.addWidget(self.note)
        sketch = QHBoxLayout()
        self.draw = QPushButton(tr("✏ Draw in the Sketcher"))
        self.draw.setToolTip(tr("Puts the board's outline on its face in FreeCAD's Sketcher: draw any line, arc or "
                                "curve inside the dashed rectangle, close the Sketcher, then 'Take the drawing'."))
        self.draw.clicked.connect(self.sketch_requested.emit)
        self.take = QPushButton(tr("Take the drawing"))
        self.take.setToolTip(tr("Makes the closed outline drawn in the Sketcher the board's shape (one Undo step)."))
        self.take.clicked.connect(self.take_requested.emit)
        for button in (self.draw, self.take):
            button.setEnabled(not various)
            sketch.addWidget(button)
        layout.addLayout(sketch)
        self.kind.currentIndexChanged.connect(self._kind_changed)
        self.place.currentIndexChanged.connect(self._show_candidate)
        self.first.valueChanged.connect(self._show_candidate)
        self.second.valueChanged.connect(self._show_candidate)
        self._kind_changed()

    # ------------------------------------------------------------------ the shape now
    @staticmethod
    def _features(text: str) -> list:
        try:
            return list(B.parse_shape(text)) if text else []
        except ValueError:
            return []

    def _place_name(self, code: str) -> str:
        if code in B.CORNERS:
            return f"{self.names.get(code[:2], code[:2])} · {self.names.get(code[2:], code[2:])}"
        return self.names.get(code, code)

    def _fill_lines(self) -> None:
        while self.lines.count():
            item = self.lines.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        if self.various:
            self.lines.addWidget(QLabel(tr("The selected parts have different shapes; what is put on here goes on "
                                           "every one of them.")))
        elif not self.features:
            hint = QLabel(tr("A plain rectangle."))
            hint.setObjectName("hint")
            self.lines.addWidget(hint)
        for index, feature in enumerate(self.features):
            row = QHBoxLayout()
            words = QLabel(B.describe(feature, self.names))
            words.setWordWrap(True)
            row.addWidget(words, 1)
            remove = QToolButton()
            remove.setText("✕")
            remove.setToolTip(tr("Take it off"))
            remove.clicked.connect(lambda _=False, i=index: self._remove(i))
            row.addWidget(remove)
            host = QWidget()
            host.setLayout(row)
            row.setContentsMargins(0, 0, 0, 0)
            self.lines.addWidget(host)
        self.picture.show_shape(self._outline(self.features) or ())

    def _outline(self, features: list) -> tuple | None:
        if not features or len(self.board) < 2:
            return None
        try:
            return B.outline(B.shape_text(features), round(self.board[0], 4), round(self.board[1], 4))
        except ValueError:
            return None

    # ------------------------------------------------------------------ a feature put on
    def _kind_changed(self) -> None:
        kind = self.kind.currentData()
        self.place.blockSignals(True)
        self.place.clear()
        codes = B.CORNERS if kind in B.CORNER_KINDS else B.EDGES
        for code in codes:
            self.place.addItem(self._place_name(code), code)
        self.place.blockSignals(False)
        first, second = SIZE_LABELS()[kind]
        self.first_label.setText(first)
        self.second_label.setText(second)
        for box in (self.first, self.second):
            box.blockSignals(True)
        self.first.setValue(DEFAULTS[kind][0])
        self.second.setValue(DEFAULTS[kind][1] or B.MIN_SIZE)
        for box in (self.first, self.second):
            box.blockSignals(False)
        self.second.setVisible(bool(second))
        self.second_label.setVisible(bool(second))
        self._show_candidate()

    def candidate(self) -> B.Feature:
        kind, at = self.kind.currentData(), self.place.currentData()
        a, b = round(self.first.value(), 2), round(self.second.value(), 2)
        if kind == "round":
            return B.Feature("round", at, radius=a)
        if kind in B.EDGE_KINDS:
            return B.Feature(kind, at, rise=a)
        return B.Feature(kind, at, length=a, width=b)

    def _with(self, feature: B.Feature) -> list:
        """The features with this one put on: one in its corner or on its edge replaces what was there (an edge's
        corners and the edges beside a corner too, when they would meet)."""
        places = {feature.at} | (set(B._edge_places(feature.at)) if feature.kind in B.EDGE_KINDS else set())
        kept = []
        for other in self.features:
            if other.kind == "outline":
                continue
            taken = {other.at} | (set(B._edge_places(other.at)) if other.kind in B.EDGE_KINDS else set())
            if not taken & places:
                kept.append(other)
        return kept + [feature]

    def _show_candidate(self) -> None:
        features = self._with(self.candidate())
        try:
            text = B.normalise_text(B.shape_text(features))
            if len(self.board) >= 2:
                B.outline(text, round(self.board[0], 4), round(self.board[1], 4))
        except ValueError as exc:
            self._note(str(exc))
            self.picture.show_shape(self._outline(self.features) or ())
            return
        self._note("")
        self.picture.show_shape(self._outline(features) or ())

    def _note(self, text: str) -> None:
        self.note.setText("⚠ " + text if text else "")
        self.note.setVisible(bool(text))
        self.put.setEnabled(not text)

    def _put(self) -> None:
        try:
            text = B.normalise_text(B.shape_text(self._with(self.candidate())))
        except ValueError as exc:
            self.changed.emit("!" + str(exc))
            return
        self.changed.emit(text)

    def _remove(self, index: int) -> None:
        features = [f for i, f in enumerate(self.features) if i != index]
        self.changed.emit(B.shape_text(features) if features else "")


__all__ = ["ShapeBox", "ShapePicture"]
