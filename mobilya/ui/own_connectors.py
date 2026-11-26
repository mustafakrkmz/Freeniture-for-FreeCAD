"""Connectors (October 2026): the workshop describes its own carcass connectors as the holes one piece needs, and sees
them drawn on two boards while it writes them.

Left the connectors: Freeniture's own first (minifix + dowel, dowel, confirmat, shown in the same words and not
changed: Copy one to start from it), then the workshop's. Right the selected connector: its name, its holes in a table
(where: the face or the edge of the jointed board or the face of the board it meets; Ø, depth, distance from the joint
or from the middle of the board, shift along the joint, a name), what one piece is made of (for the hardware list and
the price) and Freeniture's rule for it (the largest spacing, the distance from the ends). The drawing shows the joint
in a section and from above with every hole, for boards of the thicknesses chosen under it, and says what would go
wrong (a hole too deep, out of the end, overlapping another). **Save** keeps the list; **Use in the selected cabinet**
/ **in every cabinet** gives the cabinets a copy and makes it their connector (one Undo step).
"""
from dataclasses import replace
from typing import Any

from mobilya import i18n
from mobilya.domain.cabinet import Cabinet
from mobilya.domain.connectors import (
    DEPTH_RANGE, DIAMETER_RANGE, END_RANGE, FROM_END_RANGE, MAX_HOLES, MAX_PARTS, OFF_CENTRE_RANGE, PRICE_RANGE,
    SHIFT_RANGE, SPACING_RANGE, SURFACES, ConnectorHole, ConnectorPart, OwnConnector, builtin, free_key,
    surface_name,
)
from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.services import own_connectors as service
from mobilya.ui.fields import NoWheelCombo, NumberBox
from mobilya.ui.qt import (
    QBrush, QColor, QDialog, QFormLayout, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QPainter, QPen, QPointF, QPushButton, QRectF, QScrollArea, QSizePolicy, QSpinBox, Qt, QVBoxLayout, QWidget,
)

COLOURS = {"face": "#e07b1a", "edge": "#2a73c4", "host": "#2f9a4a"}
BOARD = ("#e8d6b9", "#9a7b55")
BOARD_LENGTH = 150.0            # mm of each board drawn beyond the holes
THICKNESSES = (12.0, 60.0)


def _number(value: float) -> str:
    return i18n.number(round(float(value), 1))


class JointDrawing(QWidget):
    """The joint in two views, to scale: across it (the jointed board meeting the other board's face) and from above
    (on the jointed board's face, along the joint); every hole in its colour and with its number."""

    def __init__(self) -> None:
        super().__init__()
        self.holes: list[ConnectorHole] = []
        self.board, self.host = 18.0, 18.0
        self.setMinimumHeight(300)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_joint(self, holes: list[ConnectorHole], board: float, host: float) -> None:
        self.holes, self.board, self.host = list(holes), board, host
        self.update()

    # --- sizes in mm ------------------------------------------------------------------------------------------
    def _reach(self) -> tuple[float, float]:
        """(how far the holes reach into the jointed board, how far along the joint), in mm, for the scale."""
        into, along = 40.0, 20.0
        for hole in self.holes:
            r = hole.diameter / 2
            into = max(into, hole.from_end + r, hole.depth if hole.surface == "edge" else 0.0)
            along = max(along, abs(hole.shift) + r)
        return into + 25.0, along + 12.0

    def _ink(self) -> QColor:
        return self.palette().color(self.foregroundRole())

    def paintEvent(self, _event: Any) -> None:  # noqa: N802 - Qt API
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        area = QRectF(self.rect()).adjusted(10, 22, -10, -26)
        gap = 24.0
        half = (area.width() - gap) / 2
        left = QRectF(area.left(), area.top(), half, area.height())
        right = QRectF(area.left() + half + gap, area.top(), half, area.height())
        into, along = self._reach()
        across = self.host + into                         # mm across each view
        # Each view to its own scale: the section is as tall as the board, the plan as long as the holes go.
        section = min(half / across, area.height() / (self.board + 40.0))
        plan = min(half / across, area.height() / (2 * along))
        painter.setPen(self._ink())
        painter.drawText(QRectF(left.left(), 2, left.width(), 18), int(Qt.AlignmentFlag.AlignLeft),
                         tr("Section across the joint"))
        painter.drawText(QRectF(right.left(), 2, right.width(), 18), int(Qt.AlignmentFlag.AlignLeft),
                         tr("From above, on the face of the jointed board"))
        self._section(painter, left, section)
        self._plan(painter, right, plan)
        self._legend(painter, QRectF(area.left(), area.bottom() + 4, area.width(), 20))

    def _pen(self, surface: str, hidden: bool = False) -> QPen:
        pen = QPen(QColor(COLOURS[surface]), 1.6)
        if hidden:
            pen.setStyle(Qt.PenStyle.DashLine)
        return pen

    def _boards(self, painter: QPainter, host: QRectF, board: QRectF) -> None:
        painter.setPen(QPen(QColor(BOARD[1]), 1))
        painter.setBrush(QBrush(QColor(BOARD[0])))
        painter.drawRect(host)
        painter.drawRect(board)
        painter.setBrush(Qt.BrushStyle.NoBrush)

    def _number_at(self, painter: QPainter, point: QPointF, index: int, surface: str) -> None:
        painter.setPen(QColor(COLOURS[surface]))
        small = painter.font()
        small.setPointSizeF(max(6.5, small.pointSizeF() - 1))
        painter.setFont(small)
        painter.drawText(QRectF(point.x() + 3, point.y() - 14, 24, 14), int(Qt.AlignmentFlag.AlignLeft), str(index))
        painter.setFont(self.font())

    def _section(self, painter: QPainter, view: QRectF, s: float) -> None:
        """Looking along the joint: the other board standing on the left, the jointed board lying to the right of
        it, its face (where a cam housing goes) on top."""
        face_x = view.left() + self.host * s
        middle = view.center().y()
        top = middle - self.board / 2 * s
        host = QRectF(view.left(), middle - min(view.height() / 2, (self.board / 2 + 30) * s), self.host * s,
                      min(view.height(), (self.board + 60) * s))
        board = QRectF(face_x, top, view.right() - face_x, self.board * s)
        self._boards(painter, host, board)
        for index, hole in enumerate(self.holes, start=1):
            r = hole.diameter / 2 * s
            hidden = abs(hole.shift) > hole.diameter / 2     # in another plane along the joint: dashed
            painter.setPen(self._pen(hole.surface, hidden))
            if hole.surface == "face":
                depth = self.board if hole.through else hole.blind(self.board)
                x = face_x + hole.from_end * s
                low = max(x - r, face_x)            # a pocket's first hole opens into the end (Cabineo)
                rect = QRectF(low, top, x + r - low, depth * s)
                label = QPointF(x + r, top)
            elif hole.surface == "edge":
                y = middle - hole.off_centre * s
                rect = QRectF(face_x, y - r, hole.depth * s, 2 * r)
                label = QPointF(face_x + hole.depth * s, y - r)
            else:
                depth = self.host if hole.through else hole.blind(self.host)
                y = middle - hole.off_centre * s
                rect = QRectF(face_x - depth * s, y - r, depth * s, 2 * r)
                label = QPointF(face_x - depth * s - 14, y - r)
            painter.drawRect(rect)
            self._number_at(painter, label, index, hole.surface)

    def _plan(self, painter: QPainter, view: QRectF, s: float) -> None:
        """From above: the other board's edge on the left, the jointed board's face to its right; down the view is
        along the joint, towards its middle."""
        face_x = view.left() + self.host * s
        middle = view.center().y()
        host = QRectF(view.left(), view.top(), self.host * s, view.height())
        board = QRectF(face_x, view.top(), view.right() - face_x, view.height())
        self._boards(painter, host, board)
        painter.setPen(QPen(QColor("#697b8f"), 1, Qt.PenStyle.DashDotLine))
        painter.drawLine(QPointF(view.left(), middle), QPointF(view.right(), middle))
        painter.setPen(QColor("#4a5a6c"))
        painter.drawText(QRectF(view.right() - 120, view.bottom() - 16, 118, 16), int(Qt.AlignmentFlag.AlignRight),
                         tr("↓ towards the middle"))
        for index, hole in enumerate(self.holes, start=1):
            r = hole.diameter / 2 * s
            y = middle + hole.shift * s
            if hole.surface == "face":
                centre = QPointF(face_x + hole.from_end * s, y)
                painter.setPen(self._pen("face"))
                painter.setBrush(QBrush(QColor(COLOURS["face"]).lighter(170)))
                painter.save()
                painter.setClipRect(board)          # a pocket's first hole opens into the end (Cabineo)
                painter.drawEllipse(centre, r, r)
                painter.restore()
                painter.setBrush(Qt.BrushStyle.NoBrush)
                self._number_at(painter, QPointF(centre.x() + r, centre.y()), index, "face")
            elif hole.surface == "edge":
                painter.setPen(self._pen("edge", hidden=True))
                painter.drawRect(QRectF(face_x, y - r, hole.depth * s, 2 * r))
                self._number_at(painter, QPointF(face_x + hole.depth * s, y - r), index, "edge")
            else:
                depth = self.host if hole.through else hole.blind(self.host)
                painter.setPen(self._pen("host", hidden=True))
                painter.drawRect(QRectF(face_x - depth * s, y - r, depth * s, 2 * r))
                self._number_at(painter, QPointF(face_x - depth * s - 14, y - r), index, "host")

    def _legend(self, painter: QPainter, row: QRectF) -> None:
        x = row.left()
        for surface in SURFACES:
            painter.setPen(self._pen(surface))
            painter.drawLine(QPointF(x, row.center().y()), QPointF(x + 18, row.center().y()))
            painter.setPen(self._ink())
            text = surface_name(surface)
            painter.drawText(QRectF(x + 22, row.top(), 230, row.height()), int(Qt.AlignmentFlag.AlignVCenter), text)
            x += 26 + painter.fontMetrics().horizontalAdvance(text) + 18


class HoleRow:
    """One hole of the table: where, Ø, depth, from the joint, off the middle, along the joint, name, ✕."""

    def __init__(self, hole: ConnectorHole, changed: Any, remove: Any) -> None:
        self.wall = hole.wall           # not in the table: a hole keeps what it leaves behind (Cabineo: 1 mm)
        self.surface = NoWheelCombo()
        for surface in SURFACES:
            self.surface.addItem(surface_name(surface), surface)
        self.surface.setCurrentIndex(SURFACES.index(hole.surface))
        self.surface.setMinimumWidth(215)
        self.diameter = NumberBox(*DIAMETER_RANGE, 0.5, 1, " mm")
        self.depth = NumberBox(*DEPTH_RANGE, 0.5, 1, " mm")
        self.depth.setSpecialValueText(tr("through"))
        self.from_end = NumberBox(*FROM_END_RANGE, 0.5, 1, " mm")
        self.off_centre = NumberBox(*OFF_CENTRE_RANGE, 0.5, 1, " mm")
        self.shift = NumberBox(*SHIFT_RANGE, 1, 1, " mm")
        self.name = QLineEdit(hole.name)
        self.name.setPlaceholderText(tr("e.g. bolt"))
        for box, value in ((self.diameter, hole.diameter), (self.depth, hole.depth), (self.from_end, hole.from_end),
                           (self.off_centre, hole.off_centre), (self.shift, hole.shift)):
            box.setValue(value)
            box.valueChanged.connect(lambda *_: changed())
        self.surface.currentIndexChanged.connect(lambda *_: (self.fit(), changed()))
        self.name.textEdited.connect(lambda *_: changed())
        self.remove = QPushButton("✕")
        self.remove.setToolTip(tr("Take this hole out"))
        self.remove.setFixedWidth(34)
        self.remove.clicked.connect(lambda: remove(self))
        self.fit()

    def fit(self) -> None:
        """Only the distances that mean something where the hole is: from the joint in the face, from the middle in
        an edge and the other board; through only in a face."""
        surface = self.surface.currentData()
        self.from_end.setEnabled(surface == "face")
        self.off_centre.setEnabled(surface != "face")
        self.depth.setMinimum(0.5 if surface == "edge" else 0.0)

    def widgets(self) -> list[QWidget]:
        return [self.surface, self.diameter, self.depth, self.from_end, self.off_centre, self.shift, self.name,
                self.remove]

    def value(self) -> ConnectorHole:
        return ConnectorHole(self.surface.currentData(), self.diameter.value(), self.depth.value(),
                             self.from_end.value(), self.off_centre.value(), self.shift.value(), self.name.text(),
                             self.wall)


class PartRow:
    """One part of a connector: name, count, article, price, ✕."""

    def __init__(self, part: ConnectorPart, changed: Any, remove: Any) -> None:
        self.name = QLineEdit(part.name)
        self.count = QSpinBox()
        self.count.setRange(1, 20)
        self.count.setValue(part.count)
        self.article = QLineEdit(part.article)
        self.article.setPlaceholderText(tr("article number"))
        self.price = NumberBox(*PRICE_RANGE, 0.5, 2, "")
        self.price.setValue(part.price)
        self.name.textEdited.connect(lambda *_: changed())
        self.article.textEdited.connect(lambda *_: changed())
        self.count.valueChanged.connect(lambda *_: changed())
        self.price.valueChanged.connect(lambda *_: changed())
        self.remove = QPushButton("✕")
        self.remove.setToolTip(tr("Take this part out"))
        self.remove.setFixedWidth(34)
        self.remove.clicked.connect(lambda: remove(self))

    def widgets(self) -> list[QWidget]:
        return [self.name, self.count, self.article, self.price, self.remove]

    def value(self) -> ConnectorPart:
        return ConnectorPart(self.name.text(), self.count.value(), self.article.text(), self.price.value())


def _grid(headings: list[str]) -> tuple[QWidget, QGridLayout]:
    host = QWidget()
    grid = QGridLayout(host)
    grid.setContentsMargins(0, 0, 0, 0)
    for column, words in enumerate(headings):
        heading = QLabel(words)
        heading.setObjectName("hint")
        grid.addWidget(heading, 0, column)
    return host, grid


class ConnectorsDialog(QDialog):
    def __init__(self, controller: Any, parent: QWidget | None = None):
        super().__init__(parent)
        self.controller = controller
        self.setWindowTitle(tr("Connectors"))
        self.resize(1180, 820)
        self._loading = False
        self.dirty = False
        try:
            library = service.library(controller.settings.data_dir)
        except FurnitureError as exc:
            library = []
            self._error = str(exc)
        else:
            self._error = ""
        _, cabinet = self._selected_cabinet()
        thickness = float(cabinet.panel_thickness) if cabinet is not None else 18.0
        self.fixed = len(builtin())                 # Freeniture's own come first: shown, not changed
        self.connectors: list[OwnConnector] = [*builtin(thickness), *library]
        layout = QVBoxLayout(self)
        hint = QLabel(tr("Describe a connector by the holes one piece needs: in the face or the edge of the jointed "
                         "board, and in the face of the board it meets. The drawing shows it on two boards as you "
                         "write. How many go into a joint and where is the hole template's (the connector is in its "
                         "Connector list); without one, Freeniture's rule with this connector's spacing."))
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        body = QHBoxLayout()
        left = QVBoxLayout()
        self.list = QListWidget()
        self.list.currentRowChanged.connect(self._show)
        left.addWidget(self.list, 1)
        buttons = QHBoxLayout()
        self.new_button = QPushButton(tr("＋ New"))
        self.new_button.clicked.connect(self.new)
        self.copy_button = QPushButton(tr("Copy"))
        self.copy_button.clicked.connect(self.copy)
        self.delete_button = QPushButton(tr("Delete"))
        self.delete_button.clicked.connect(self.delete)
        for button in (self.new_button, self.copy_button, self.delete_button):
            buttons.addWidget(button)
        left.addLayout(buttons)
        body.addLayout(left, 2)

        right = QVBoxLayout()
        editor = QWidget()
        form = QFormLayout(editor)
        self.name = QLineEdit()
        self.name.textEdited.connect(lambda *_: self._changed())
        form.addRow(tr("Name"), self.name)
        self.fixed_note = QLabel(tr("Freeniture's own connector, as it drills it: it cannot be changed; Copy it and "
                                    "the copy is yours to change."))
        self.fixed_note.setObjectName("hint")
        self.fixed_note.setWordWrap(True)
        form.addRow(self.fixed_note)
        self.holes_host, self.holes_grid = _grid([tr("Where it is"), tr("Ø"), tr("Depth"), tr("From the joint"),
                                                  tr("Off the middle"), tr("Along the joint"), tr("Name")])
        self.hole_rows: list[HoleRow] = []
        form.addRow(tr("Holes"), self.holes_host)
        self.add_hole_button = QPushButton(tr("＋ Add a hole"))
        self.add_hole_button.clicked.connect(self.add_hole)
        form.addRow("", self.add_hole_button)
        self.parts_host, self.parts_grid = _grid([tr("Part"), tr("How many"), tr("Article"), tr("Price")])
        self.part_rows: list[PartRow] = []
        form.addRow(tr("One piece is"), self.parts_host)
        self.add_part_button = QPushButton(tr("＋ Add a part"))
        self.add_part_button.clicked.connect(self.add_part)
        form.addRow("", self.add_part_button)
        rule = QHBoxLayout()
        self.spacing = NumberBox(*SPACING_RANGE, 10, 0, " mm")
        self.spacing.valueChanged.connect(lambda *_: self._changed())
        self.end = NumberBox(*END_RANGE, 1, 0, " mm")
        self.end.valueChanged.connect(lambda *_: self._changed())
        rule.addWidget(QLabel(tr("at most every")))
        rule.addWidget(self.spacing)
        rule.addWidget(QLabel(tr("the first and last from the ends")))
        rule.addWidget(self.end)
        form.addRow(tr("Without a template"), rule)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(editor)
        right.addWidget(scroll, 3)
        drawing_box = QGroupBox(tr("The joint, drawn"))
        drawing_layout = QVBoxLayout(drawing_box)
        boards = QHBoxLayout()
        self.board = NumberBox(*THICKNESSES, 1, 0, " mm")
        self.board.setValue(thickness)
        self.host = NumberBox(*THICKNESSES, 1, 0, " mm")
        self.host.setValue(thickness)
        for box in (self.board, self.host):
            box.valueChanged.connect(lambda *_: self._redraw())
        boards.addWidget(QLabel(tr("Jointed board")))
        boards.addWidget(self.board)
        boards.addWidget(QLabel(tr("Board it meets")))
        boards.addWidget(self.host)
        boards.addStretch()
        drawing_layout.addLayout(boards)
        self.drawing = JointDrawing()
        drawing_layout.addWidget(self.drawing, 1)
        self.problems = QLabel("")
        self.problems.setWordWrap(True)
        drawing_layout.addWidget(self.problems)
        right.addWidget(drawing_box, 3)
        body.addLayout(right, 6)
        layout.addLayout(body, 1)

        self.status = QLabel(self._error)
        self.status.setWordWrap(True)
        self.status.setObjectName("error" if self._error else "")
        layout.addWidget(self.status)
        bottom = QHBoxLayout()
        self.save_button = QPushButton(tr("Save the connectors"))
        self.save_button.clicked.connect(self.save)
        bottom.addWidget(self.save_button)
        bottom.addStretch()
        self.cabinet_button = QPushButton(tr("Use in the selected cabinet"))
        self.cabinet_button.clicked.connect(lambda: self.give(False))
        self.all_button = QPushButton(tr("Use in every cabinet"))
        self.all_button.setObjectName("primary")
        self.all_button.clicked.connect(lambda: self.give(True))
        self.close_button = QPushButton(tr("Close"))
        self.close_button.clicked.connect(self.reject)
        for button in (self.cabinet_button, self.all_button, self.close_button):
            bottom.addWidget(button)
        layout.addLayout(bottom)
        self._fill_list(self._start_row())

    # ------------------------------------------------------------------ data
    def _selected_cabinet(self) -> tuple[dict | None, Cabinet | None]:
        selected = getattr(self.controller, "_selected_model", None)
        model = selected() if callable(selected) else None
        return model, (Cabinet.of(model["parameters"]) if model is not None else None)

    def _start_row(self) -> int:
        """The selected cabinet's own connector (its copy added when the library does not have it), else the
        workshop's first, else Freeniture's first."""
        _, cabinet = self._selected_cabinet()
        own = cabinet.own if cabinet is not None else None
        if own is not None:
            for index, connector in enumerate(self.connectors):
                if index >= self.fixed and connector == own:
                    return index
            taken = {c.key for c in self.connectors}
            if own.key in taken or any(c.name.casefold() == own.name.casefold() for c in self.connectors):
                own = replace(own, key=free_key(own.key, taken), name=self._free_name(own.name))
            self.connectors.append(own)
            return len(self.connectors) - 1
        return self.fixed if len(self.connectors) > self.fixed else 0

    def _fill_list(self, row: int) -> None:
        self.list.blockSignals(True)
        self.list.clear()
        for index, connector in enumerate(self.connectors):
            self.list.addItem(f"🔒 {connector.name}" if index < self.fixed else connector.name)
            if index < self.fixed:
                self.list.item(index).setToolTip(self.fixed_note.text())
        self.list.blockSignals(False)
        self.list.setCurrentRow(max(0, min(row, len(self.connectors) - 1)))

    def editable(self) -> bool:
        return self.fixed <= self.list.currentRow() < len(self.connectors)

    def current(self) -> OwnConnector | None:
        """The selected connector (Freeniture's own too)."""
        row = self.list.currentRow()
        return self.connectors[row] if 0 <= row < len(self.connectors) else None

    def _show(self, row: int) -> None:
        connector = self.connectors[row] if 0 <= row < len(self.connectors) else None
        self._loading = True
        try:
            for item in list(self.hole_rows):
                self._drop(item, self.hole_rows, self.holes_grid)
            for item in list(self.part_rows):
                self._drop(item, self.part_rows, self.parts_grid)
            if connector is not None:
                self.name.setText(connector.name)
                for hole in connector.holes:
                    self.hole_rows.append(HoleRow(hole, self._changed, self.remove_hole))
                for part in connector.parts:
                    self.part_rows.append(PartRow(part, self._changed, self.remove_part))
                self.spacing.setValue(connector.spacing)
                self.end.setValue(connector.end)
        finally:
            self._loading = False
        self._layout()
        self._redraw()
        self._enable()

    def _layout(self) -> None:
        for rows, grid in ((self.hole_rows, self.holes_grid), (self.part_rows, self.parts_grid)):
            for index, item in enumerate(rows, start=1):
                grid.setRowMinimumHeight(index, 36)          # the editor scrolls rather than squeezing the rows
                for column, widget in enumerate(item.widgets()):
                    grid.removeWidget(widget)
                    grid.addWidget(widget, index, column)

    def _drop(self, item: Any, rows: list, grid: QGridLayout) -> None:
        rows.remove(item)
        for widget in item.widgets():
            grid.removeWidget(widget)
            widget.setParent(None)
            widget.deleteLater()

    def _holes(self) -> list[ConnectorHole]:
        """The holes of the table that can be read (a half-written one is left out of the drawing)."""
        found = []
        for item in self.hole_rows:
            try:
                found.append(item.value())
            except ValueError:
                pass
        return found

    def _redraw(self) -> None:
        holes = self._holes()
        self.drawing.set_joint(holes, self.board.value(), self.host.value())
        connector = self.current()
        problems: list[str] = []
        if holes and connector is not None:
            try:
                problems = replace(connector, holes=tuple(holes)).problems(self.board.value(), self.host.value())
            except ValueError as exc:
                problems = [str(exc)]
        self.problems.setText("\n".join(f"⚠ {p}" for p in problems) if problems else
                              (tr("✓ The holes fit boards of these thicknesses.") if holes else ""))
        self.problems.setObjectName("error" if problems else "hint")
        self.problems.style().unpolish(self.problems)
        self.problems.style().polish(self.problems)

    def _built(self) -> OwnConnector:
        connector = self.current()
        return replace(connector, name=self.name.text(), holes=tuple(item.value() for item in self.hole_rows),
                       parts=tuple(item.value() for item in self.part_rows), spacing=self.spacing.value(),
                       end=self.end.value(), builtin=False)

    def _changed(self) -> None:
        if self._loading:
            return
        self._redraw()
        if not self.editable():
            return
        row = self.list.currentRow()
        try:
            connector = self._built()
        except ValueError as exc:
            self.say(str(exc), False)
            self._enable(valid=False)
            return
        clash = next((c for i, c in enumerate(self.connectors) if i != row and c.name.casefold() ==
                      connector.name.casefold()), None)
        if clash is not None:
            self.say(tr("Another connector is called {name}; give this one another name.", name=connector.name),
                     False)
            self._enable(valid=False)
            return
        self.connectors[row] = connector
        self.list.item(row).setText(connector.name)
        self.dirty = True
        self.say("")
        self._enable()

    def _enable(self, valid: bool = True) -> None:
        editable = self.editable()
        model, _ = self._selected_cabinet()
        cabinets = bool((getattr(self.controller, "project", None) or {}).get("cabinets"))
        own = editable and valid
        self.delete_button.setEnabled(editable)
        self.copy_button.setEnabled(self.current() is not None)
        self.fixed_note.setVisible(not editable)
        self.save_button.setEnabled(valid and not self._error)
        self.cabinet_button.setEnabled(own and model is not None)
        self.all_button.setEnabled(own and cabinets)
        for widget in (self.name, self.holes_host, self.add_hole_button, self.parts_host, self.add_part_button,
                       self.spacing, self.end):
            widget.setEnabled(editable)

    def say(self, text: str, ok: bool = True) -> None:
        self.status.setText(text)
        self.status.setObjectName("" if ok else "error")
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)

    # ------------------------------------------------------------------ actions
    def add_hole(self) -> None:
        """One more hole: in the board it meets, beside the last one."""
        if len(self.hole_rows) >= MAX_HOLES:
            return
        last = self.hole_rows[-1].value() if self.hole_rows else None
        hole = replace(last, shift=last.shift + 32, name="") if last is not None else ConnectorHole("host", 8, 12)
        self.hole_rows.append(HoleRow(hole, self._changed, self.remove_hole))
        self._layout()
        self._changed()

    def remove_hole(self, item: HoleRow) -> None:
        self._drop(item, self.hole_rows, self.holes_grid)
        self._layout()
        self._changed()

    def add_part(self) -> None:
        if len(self.part_rows) >= MAX_PARTS:
            return
        self.part_rows.append(PartRow(ConnectorPart(tr("Part")), self._changed, self.remove_part))
        self._layout()
        self._changed()

    def remove_part(self, item: PartRow) -> None:
        self._drop(item, self.part_rows, self.parts_grid)
        self._layout()
        self._changed()

    def _free_name(self, base: str) -> str:
        names = {c.name.casefold() for c in self.connectors}
        name, number = base, 2
        while name.casefold() in names:
            name, number = f"{base} {number}", number + 1
        return name

    def _append(self, connector: OwnConnector) -> None:
        name = self._free_name(connector.name)
        key = free_key(name, {c.key for c in self.connectors})
        self.connectors.append(replace(connector, key=key, name=name, builtin=False))
        self.dirty = True
        self._fill_list(len(self.connectors) - 1)

    def new(self) -> None:
        """A new connector: a bolt in the board it meets and a channel to it in the edge, to change."""
        self._append(OwnConnector("new", tr("New connector"),
                                  (ConnectorHole("edge", 8, 30, name=tr("Channel")),
                                   ConnectorHole("host", 5, 12, name=tr("Bolt"))),
                                  (ConnectorPart(tr("Connector")),)))

    def copy(self) -> None:
        connector = self.current()
        if connector is not None:
            self._append(connector)

    def delete(self) -> None:
        row = self.list.currentRow()
        if not self.editable():
            return
        del self.connectors[row]
        self.dirty = True
        self._fill_list(row)
        self.say(tr("Deleted from the list; Save the connectors to keep the change. Cabinets keep their copy."))

    def save(self) -> bool:
        try:
            service.save(self.controller.settings.data_dir, self.connectors[self.fixed:])
        except (OSError, ValueError) as exc:
            self.say(tr("The connectors could not be saved: {error}", error=str(exc)), False)
            return False
        self.dirty = False
        self.say(tr("{count} connectors saved.", count=len(self.connectors) - self.fixed))
        refresh = getattr(self.controller, "own_connectors_changed", None)
        if callable(refresh):
            refresh()
        return True

    def give(self, every: bool) -> None:
        """The selected connector as the connector of the selected cabinet, or of every cabinet (their copy)."""
        if not self.editable():
            return
        model, _ = self._selected_cabinet()
        names = None if every else ([model["name"]] if model is not None else [])
        try:
            count = self.controller.apply_own_connector(self.current(), names)
        except ValueError as exc:
            self.say(str(exc), False)
            return
        if count:
            self.say(tr("{count} cabinets are joined with {connector} now, in one step (Edit ▸ Undo takes it back).",
                        count=count, connector=self.current().name))
        elif count == 0:
            self.say(tr("Nothing to change: the cabinets have this connector already."), True)
        self._enable()

    def reject(self) -> None:  # noqa: D102 - asks before unsaved connectors are lost
        if self.dirty and not self._error:
            from mobilya.ui.qt import QMessageBox
            answer = QMessageBox.question(self, tr("Connectors"), tr("Save the changed connectors?"),
                                          QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard |
                                          QMessageBox.StandardButton.Cancel)
            if answer == QMessageBox.StandardButton.Cancel:
                return
            if answer == QMessageBox.StandardButton.Save and not self.save():
                return
        super().reject()


__all__ = ["ConnectorsDialog", "JointDrawing"]
