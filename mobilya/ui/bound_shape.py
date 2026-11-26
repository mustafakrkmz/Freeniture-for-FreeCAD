"""The shape of a bound part between faces at an angle (stage BP4): a small drawing of its outline and the corner
choice of every end against a face at an angle (or against another bound part, for a mitre).

``ShapeBox`` lives in its own module and is hooked into ``ui.bound_panel.BoundController`` with a few lines: the box is
added to the form after direction b, ``value()`` goes into the specification (``corners``), ``set_value`` loads a
part, ``show(solution, scene)`` draws the board solved while the user types, ``reset()`` starts a new part. The box is
hidden for a plain rectangle with no end against another bound part.
"""
from typing import Any

from mobilya.domain.bound.joints import face_word
from mobilya.domain.bound.solver import Solution
from mobilya.domain.bound.spec import CORNER_SLOTS
from mobilya.i18n import tr
from mobilya.ui.fields import NoWheelCombo, hint_label
from mobilya.ui.qt import (
    QColor, QFont, QGridLayout, QLabel, QPainter, QPen, QPointF, QPolygonF, QRectF, QSizePolicy, Qt, QVBoxLayout,
    QWidget, Signal,
)

CORNER_TEXTS = (("cut", "Cut along the face"), ("square", "Square at the nearest point"),
                ("bisector", "Bisector (mitre, both boards)"))
HELP = ("A face at an angle cuts the end of the board along it (true contact). Square: the end is cut square where the "
        "face is nearest, simpler on the saw. Bisector: two boards meeting at an angle are both cut to the line halfway "
        "between them, a mitre.")
BAND = QColor("#c0392b")
LINE = QColor("#263445")
FILL = QColor("#e8dcc4")
MUTED = QColor("#9aa3ad")


class OutlineDrawing(QWidget):
    """The board seen on a large face: its outline in the rectangle it is cut from, banded edges thick."""

    def __init__(self) -> None:
        super().__init__()
        self.setMinimumHeight(120)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.points: list[tuple[float, float]] = []
        self.bands: list[bool] = []
        self.size = (0.0, 0.0)
        self.text = ""

    def set_data(self, points: list[tuple[float, float]], bands: list[bool], size: tuple[float, float],
                 text: str) -> None:
        self.points, self.bands, self.size, self.text = list(points), list(bands), size, text
        self.update()

    def paintEvent(self, _event: Any) -> None:  # noqa: N802 - Qt
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        try:
            self._paint(painter)
        finally:
            painter.end()

    def _paint(self, painter: QPainter) -> None:
        length, width = self.size
        if not self.points or length <= 0 or width <= 0:
            return
        font = QFont(self.font())
        font.setPointSizeF(max(7.0, font.pointSizeF() - 1))
        painter.setFont(font)
        text_height = painter.fontMetrics().height() + 4
        area = QRectF(8, 6, self.width() - 16, self.height() - 12 - text_height)
        scale = min(area.width() / length, area.height() / width)
        left = area.left() + (area.width() - length * scale) / 2
        bottom = area.top() + (area.height() + width * scale) / 2

        def at(u: float, v: float) -> QPointF:
            return QPointF(left + u * scale, bottom - v * scale)
        painter.setPen(QPen(MUTED, 1, Qt.PenStyle.DashLine))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(QRectF(at(0, width), at(length, 0)))
        corners = [at(u, v) for u, v in self.points]
        painter.setPen(QPen(LINE, 1.2))
        painter.setBrush(FILL)
        painter.drawPolygon(QPolygonF(corners))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for index, banded in enumerate(self.bands):
            if banded:
                painter.setPen(QPen(BAND, 3))
                painter.drawLine(corners[index], corners[(index + 1) % len(corners)])
        painter.setPen(LINE)
        painter.drawText(QRectF(0, self.height() - text_height, self.width(), text_height),
                         Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter, self.text)


class ShapeBox(QWidget):
    """The outline of the board and the corner choices of its ends at an angle."""

    changed = Signal()

    def __init__(self, controller: Any) -> None:
        super().__init__()
        self.controller = controller
        self._loading = False
        self._value: dict[str, str] = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 4, 6, 4)
        self.title = QLabel(tr("Shape of the board"))
        self.title.setObjectName("sectionTitle")
        layout.addWidget(self.title)
        self.drawing = OutlineDrawing()
        layout.addWidget(self.drawing)
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        self.labels: dict[str, QLabel] = {}
        self.choices: dict[str, NoWheelCombo] = {}
        for row, slot in enumerate(CORNER_SLOTS):
            label = QLabel(slot)
            label.setWordWrap(True)
            choice = NoWheelCombo()
            for key, text in CORNER_TEXTS:
                choice.addItem(tr(text), key)
            choice.setToolTip(tr(HELP))
            choice.currentIndexChanged.connect(lambda *_, s=slot: self._chosen(s))
            grid.addWidget(label, 2 * row, 0)
            grid.addWidget(choice, 2 * row + 1, 0)
            self.labels[slot], self.choices[slot] = label, choice
        layout.addLayout(grid)
        self.hint = hint_label(tr(HELP))
        layout.addWidget(self.hint)
        self.setVisible(False)

    # ------------------------------------------------------------------ value
    def value(self) -> dict[str, str]:
        return {slot: kind for slot, kind in self._value.items() if kind != "cut"}

    def set_value(self, corners: Any) -> None:
        self._value = dict(corners or ())
        self._loading = True
        try:
            for slot, choice in self.choices.items():
                choice.setCurrentIndex(max(0, choice.findData(self._value.get(slot, "cut"))))
        finally:
            self._loading = False

    def reset(self) -> None:
        self.set_value(())

    def _chosen(self, slot: str) -> None:
        if self._loading:
            return
        self._value[slot] = self.choices[slot].currentData() or "cut"
        self.changed.emit()

    # ------------------------------------------------------------------ the solved board
    def show(self, solution: Solution | None, scene: Any = None) -> None:
        """The board's outline and the corner rows of its ends at an angle (or against another bound part)."""
        from mobilya.services.bound import solution_shaped
        if solution is not None and solution.ok and solution.copies:
            rows = self._rows(solution, scene)
        else:                               # a corner that cannot be made stays on the page, to change it back
            labels = solution.labels if solution is not None else {}
            rows = {slot: f"({slot}) — {labels.get(slot, '')}" for slot, kind in self._value.items() if kind != "cut"}
        shaped = solution_shaped(solution) if solution is not None and solution.ok else None
        for slot in CORNER_SLOTS:
            visible = slot in rows
            self.labels[slot].setVisible(visible)
            self.choices[slot].setVisible(visible)
            if visible:
                self.labels[slot].setText(rows[slot])
        if shaped is not None:
            self.drawing.set_data(shaped.outline(), shaped.band_flags(), (shaped.board.length, shaped.board.width),
                                  shaped.text())
        self.drawing.setVisible(shaped is not None)
        self.setVisible(bool(rows) or shaped is not None)

    def _rows(self, solution: Solution, scene: Any) -> dict[str, str]:
        """{slot: words} for every end at an angle, every end against another bound part and every corner chosen."""
        copy = solution.copies[0]
        refs = dict(solution.spec.references())
        found = {}
        for slot in CORNER_SLOTS:
            if slot not in refs:
                continue
            angled = False
            if copy.shaped and slot in solution.faces:
                axis, sign = solution.faces[slot]
                face = copy.outline.face(slot)
                angled = face is None or abs(face.normal[axis] - sign) > 1e-6
            ref = refs[slot]
            owner = scene.owners.get(ref.object) if scene is not None and not ref.is_plane else None
            board = owner is not None and owner.kind == "bound"
            if angled or board or self._value.get(slot, "cut") != "cut":
                found[slot] = f"{face_word(solution, slot)} ({slot}) — {solution.labels.get(slot, '')}"
        return found


__all__ = ["CORNER_TEXTS", "OutlineDrawing", "ShapeBox"]
