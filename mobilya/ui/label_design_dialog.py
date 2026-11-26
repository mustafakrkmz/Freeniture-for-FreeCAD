"""The label field editor (E+): which lines a label shows, in which order and how large.

A ready design can be picked at the top (standard, large ID, plain). Below, one row per text line:
a tick to show it, ▲/▼ to move it, and its text size (small / normal / large); then ticks for the
barcode, the QR code, the banding drawing and the company. The preview shows the first label as
it will be printed. Save keeps the design for this user (preferences.json); "Standard" brings back
the label of the earlier versions.

E++ free placement ("Place the fields freely"): the label is drawn large and every shown field is
a box on it. Beginners drag a box to move it and its lower-right corner to size it; positions snap
to a grid (1 mm by default; 0.5 or 2 mm, or off). Experts type the exact X, Y, width and height in
millimetres (typed values are never snapped) or move the chosen box with the arrow keys (one grid
step, ten with Shift). Turning free placement on keeps every field where it was; warnings name a
barcode or QR code too small to scan and fields that overlap.
"""
from dataclasses import replace
from typing import Any

from mobilya import i18n
from mobilya.i18n import tr
from mobilya.services.labels import (
    ELEMENTS, GRAPHICS, GRIDS, TEXT_SIZES, Label, LabelDesign, LabelOptions, design_presets, design_warnings,
    field_names, size_names, snap,
)
from mobilya.ui.fields import NoWheelCombo, NumberBox
from mobilya.ui.labels_pdf import label_image
from mobilya.ui.qt import (
    QCheckBox, QColor, QDialog, QDialogButtonBox, QGridLayout, QHBoxLayout, QLabel, QPainter, QPen, QPixmap,
    QPointF, QPushButton, QRectF, Qt, QVBoxLayout, QWidget,
)

SAMPLE = Label("M1-D3-101", "Raf 1", "Alt dolap 3", "Mutfak", (764.0, 533.2, 18.0), "Suntalam",
               (True, False, False, False), 0.8, "length", 12)
HANDLE_MM = 2.0                   # the lower-right corner of a box within this distance sizes it
SELECTED = QColor("#205d90")


def _position(event) -> QPointF:
    """The mouse position of an event in PySide6 (position) and PySide2 (localPos)."""
    return event.position() if hasattr(event, "position") else event.localPos()


class LabelCanvas(QWidget):
    """E++: the label drawn large with a box per shown field; drag to move, drag the corner to size."""
    MARGIN = 14

    def __init__(self, dialog: "LabelDesignDialog"):
        super().__init__()
        self.dialog = dialog
        self.selected = ""
        self._drag: tuple | None = None
        self.setMinimumSize(460, 290)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setToolTip(tr("Drag a field to move it, its lower-right corner to size it. Arrow keys move the chosen "
                           "field by one grid step (Shift: ten)."))

    # -------------------------------------------------------------- geometry (mm ⇄ pixels)
    def label_size(self) -> tuple[float, float]:
        return tuple(self.dialog.options.layout.label)

    def pixels_per_mm(self) -> float:
        width, height = self.label_size()
        return max(min((self.width() - 2 * self.MARGIN) / width, (self.height() - 2 * self.MARGIN) / height), 1.0)

    def origin(self) -> tuple[float, float]:
        width, height = self.label_size()
        k = self.pixels_per_mm()
        return (self.width() - width * k) / 2, (self.height() - height * k) / 2

    def to_mm(self, point: QPointF) -> tuple[float, float]:
        (x0, y0), k = self.origin(), self.pixels_per_mm()
        return (point.x() - x0) / k, (point.y() - y0) / k

    def rect_of(self, box) -> QRectF:
        (x0, y0), k = self.origin(), self.pixels_per_mm()
        return QRectF(x0 + box[0] * k, y0 + box[1] * k, box[2] * k, box[3] * k)

    def boxes(self) -> dict[str, tuple[float, float, float, float]]:
        design, shown = self.dialog.design, self.dialog.company_shown()
        return {key: design.box(key, self.label_size(), shown) for key in ELEMENTS if design.shown(key, shown)}

    def element_at(self, point: tuple[float, float]) -> str:
        """The smallest shown box under the point (text lines lie inside larger areas)."""
        x, y = point
        under = [(box[2] * box[3], key) for key, box in self.boxes().items()
                 if box[0] - 0.5 <= x <= box[0] + box[2] + 0.5 and box[1] - 0.5 <= y <= box[1] + box[3] + 0.5]
        return min(under)[1] if under else ""

    # -------------------------------------------------------------- painting
    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#e9edf2"))
        k = self.pixels_per_mm()
        x0, y0 = self.origin()
        image = label_image(self.dialog.sample, replace(self.dialog.options, design=self.dialog.design), k)
        painter.drawImage(QPointF(x0 - 1, y0 - 1), image)
        grid = self.dialog.design.grid
        width, height = self.label_size()
        if grid and grid * k >= 6:                     # a faint grid for beginners
            painter.setPen(QPen(QColor(32, 93, 144, 28), 1))
            steps = int(width / grid)
            for i in range(1, steps + 1):
                painter.drawLine(QPointF(x0 + i * grid * k, y0), QPointF(x0 + i * grid * k, y0 + height * k))
            for i in range(1, int(height / grid) + 1):
                painter.drawLine(QPointF(x0, y0 + i * grid * k), QPointF(x0 + width * k, y0 + i * grid * k))
        names = field_names()
        for key, box in self.boxes().items():
            rect = self.rect_of(box)
            if key == self.selected:
                painter.fillRect(rect, QColor(32, 93, 144, 30))
                painter.setPen(QPen(SELECTED, 2))
                painter.drawRect(rect)
                handle = QRectF(rect.right() - 5, rect.bottom() - 5, 10, 10)
                painter.fillRect(handle, SELECTED)
                painter.drawText(QRectF(rect.left(), rect.top() - 18, max(rect.width(), 160), 16),
                                 int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom), names[key])
            else:
                pen = QPen(QColor("#7d8a99"), 1, Qt.PenStyle.DashLine)
                painter.setPen(pen)
                painter.drawRect(rect)
        painter.end()

    # -------------------------------------------------------------- mouse and keys
    def _handle(self, point: tuple[float, float], box) -> bool:
        k = self.pixels_per_mm()
        reach = max(HANDLE_MM, 8 / k)
        return abs(point[0] - box[0] - box[2]) <= reach and abs(point[1] - box[1] - box[3]) <= reach

    def mousePressEvent(self, event) -> None:
        point = self.to_mm(_position(event))
        key = self.element_at(point)
        boxes = self.boxes()
        for other, box in boxes.items():          # the corner of the chosen box wins over a box below it
            if other == self.selected and self._handle(point, box):
                key = other
        self.dialog.select(key)
        if key:
            box = boxes[key]
            self._drag = (key, point, box, "size" if self._handle(point, box) else "move")
        self.setFocus()

    def mouseMoveEvent(self, event) -> None:
        point = self.to_mm(_position(event))
        if self._drag is None:
            box = self.boxes().get(self.selected)
            if box is not None and self._handle(point, box):
                self.setCursor(Qt.CursorShape.SizeFDiagCursor)
            elif self.element_at(point):
                self.setCursor(Qt.CursorShape.SizeAllCursor)
            else:
                self.unsetCursor()
            return
        key, start, (x, y, w, h), mode = self._drag
        grid = self.dialog.design.grid
        dx, dy = point[0] - start[0], point[1] - start[1]
        if mode == "move":
            self.dialog.set_box(key, snap(x + dx, grid), snap(y + dy, grid), w, h)
        else:
            self.dialog.set_box(key, x, y, snap(x + w + dx, grid) - x, snap(y + h + dy, grid) - y)

    def mouseReleaseEvent(self, event) -> None:
        self._drag = None

    def keyPressEvent(self, event) -> None:
        moves = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0), Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}
        box = self.boxes().get(self.selected)
        if box is None or event.key() not in moves:
            super().keyPressEvent(event)
            return
        step = (self.dialog.design.grid or 0.1) * (10 if event.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1)
        dx, dy = moves[event.key()]
        self.dialog.set_box(self.selected, box[0] + dx * step, box[1] + dy * step, box[2], box[3])


class LabelDesignDialog(QDialog):
    def __init__(self, design: LabelDesign, options: LabelOptions, label: Label | None = None,
                 parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle(tr("Label fields"))
        self.setMinimumWidth(760)
        self.design = design
        self.options = options
        self.sample = label or SAMPLE
        layout = QVBoxLayout(self)
        hint = QLabel(tr("Choose what the label shows. Tick a line to print it, move it with ▲ ▼ and choose its "
                         "size. The picture shows the label as it will be printed."))
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        top = QHBoxLayout()
        top.addWidget(QLabel(tr("Ready design")))
        self.preset = NoWheelCombo()
        self.preset.addItem(tr("— choose —"), "")
        for key, (name, _) in design_presets().items():
            self.preset.addItem(name, key)
        self.preset.currentIndexChanged.connect(self._preset_chosen)
        top.addWidget(self.preset, 1)
        layout.addLayout(top)
        self.free_box = QCheckBox(tr("Place the fields freely (drag them on the label)"))
        self.free_box.setToolTip(tr("Every field gets its own box on the label: drag it, or type its position and "
                                    "size in millimetres."))
        self.free_box.toggled.connect(self._free_toggled)
        layout.addWidget(self.free_box)
        body = QHBoxLayout()
        self.rows = QWidget()
        self.grid = QGridLayout(self.rows)
        self.grid.setContentsMargins(0, 0, 0, 0)
        body.addWidget(self.rows, 1)
        self.preview = QLabel()
        self.preview.setMinimumWidth(280)
        body.addWidget(self.preview)
        self.canvas = LabelCanvas(self)
        body.addWidget(self.canvas, 2)
        layout.addLayout(body)
        layout.addLayout(self._place_row())
        self.warnings = QLabel("")
        self.warnings.setObjectName("warning")
        self.warnings.setWordWrap(True)
        layout.addWidget(self.warnings)
        drawings = QHBoxLayout()
        names = field_names()
        self.graphics: dict[str, QCheckBox] = {}
        for key in GRAPHICS:
            box = QCheckBox(names[key])
            box.toggled.connect(lambda on, k=key: self._set_graphic(k, on))
            self.graphics[key] = box
            drawings.addWidget(box)
        drawings.addStretch()
        layout.addLayout(drawings)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr("Save"))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("Cancel"))
        reset = buttons.addButton(tr("Standard"), QDialogButtonBox.ButtonRole.ResetRole)
        reset.setToolTip(tr("The label of the earlier versions: every field, normal size"))
        reset.clicked.connect(lambda: self.show_design(LabelDesign()))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.show_design(design)

    def _place_row(self) -> QHBoxLayout:
        """E++: the chosen field's exact box in mm and the grid."""
        row = QHBoxLayout()
        self.place_widgets: list[QWidget] = []
        self.element = NoWheelCombo()
        self.element.currentIndexChanged.connect(lambda _: self.select(self.element.currentData() or ""))
        label = QLabel(tr("Field"))
        row.addWidget(label)
        row.addWidget(self.element, 2)
        self.place_widgets += [label, self.element]
        self.box_inputs: dict[str, NumberBox] = {}
        for key, text in (("x", "X"), ("y", "Y"), ("width", tr("Width")), ("height", tr("Height"))):
            caption = QLabel(text)
            box = NumberBox(0, 500, 0.1, 2, " mm")
            box.setMinimumWidth(70)
            box.editingFinished.connect(self._typed)
            row.addWidget(caption)
            row.addWidget(box, 1)
            self.box_inputs[key] = box
            self.place_widgets += [caption, box]
        caption = QLabel(tr("Grid"))
        self.grid_choice = NoWheelCombo()
        self.grid_choice.setMinimumContentsLength(6)
        for step in GRIDS:
            self.grid_choice.addItem(tr("off") if not step else f"{i18n.number(step)} mm", step)
        self.grid_choice.setToolTip(tr("Dragged fields snap to this grid; typed values are kept exactly."))
        self.grid_choice.currentIndexChanged.connect(self._grid_chosen)
        row.addWidget(caption)
        row.addWidget(self.grid_choice)
        self.place_widgets += [caption, self.grid_choice]
        return row

    # -------------------------------------------------------------- showing
    def company_shown(self) -> bool:
        return bool(self.options.company or self.options.logo)

    def label_size(self) -> tuple[float, float]:
        return tuple(self.options.layout.label)

    def show_design(self, design: LabelDesign) -> None:
        self.design = design
        while self.grid.count():
            item = self.grid.takeAt(0)
            if item.widget() is not None:
                item.widget().hide()            # gone at once, not only when Qt deletes it later
                item.widget().deleteLater()
        names, sizes = field_names(), size_names()
        self.field_boxes: dict[str, QCheckBox] = {}
        self.size_boxes: dict[str, Any] = {}
        for row, item in enumerate(design.fields):
            box = QCheckBox(names[item.key])
            box.setChecked(item.shown)
            box.toggled.connect(lambda on, k=item.key: self._change(self.design.with_field(k, shown=on)))
            up = QPushButton("▲")
            down = QPushButton("▼")
            for button, step, text in ((up, -1, tr("Move up")), (down, 1, tr("Move down"))):
                button.setToolTip(text)
                button.setMaximumWidth(36)
                button.clicked.connect(lambda _=False, k=item.key, s=step: self.show_design(self.design.moved(k, s)))
            up.setEnabled(row > 0 and not design.free)
            down.setEnabled(row < len(design.fields) - 1 and not design.free)
            size = NoWheelCombo()
            for key in TEXT_SIZES:
                size.addItem(sizes[key], key)
            size.setCurrentIndex(size.findData(item.size))
            size.currentIndexChanged.connect(lambda _, k=item.key, combo=size:
                                             self._change(self.design.with_field(k, size=combo.currentData())))
            self.field_boxes[item.key] = box
            self.size_boxes[item.key] = size
            for column, widget in enumerate((box, up, down, size)):
                self.grid.addWidget(widget, row, column)
        for key, box in self.graphics.items():
            box.blockSignals(True)
            box.setChecked(getattr(design, key))
            box.blockSignals(False)
        self.free_box.blockSignals(True)
        self.free_box.setChecked(design.free)
        self.free_box.blockSignals(False)
        self.grid_choice.blockSignals(True)
        self.grid_choice.setCurrentIndex(max(self.grid_choice.findData(design.grid), 0))
        self.grid_choice.blockSignals(False)
        self._preview()

    def _change(self, design: LabelDesign) -> None:
        self.design = design
        self._preview()

    def _set_graphic(self, key: str, on: bool) -> None:
        self._change(replace(self.design, **{key: on}))

    def _preset_chosen(self) -> None:
        key = self.preset.currentData()
        if key:
            self.show_design(design_presets()[key][1])

    def _free_toggled(self, on: bool) -> None:
        if on:
            design = self.design.placed(self.label_size(), self.company_shown())
            design = replace(design, grid=self.grid_choice.currentData() or 0.0)
        else:
            design = replace(self.design, free=False)
        self.show_design(design)

    def _grid_chosen(self) -> None:
        self._change(replace(self.design, grid=self.grid_choice.currentData() or 0.0))

    def _preview(self) -> None:
        free = self.design.free
        self.preview.setVisible(not free)
        self.canvas.setVisible(free)
        for widget in self.place_widgets:
            widget.setVisible(free)
        if free:
            shown = [key for key in ELEMENTS if self.design.shown(key, self.company_shown())]
            names = field_names()
            self.element.blockSignals(True)
            self.element.clear()
            for key in shown:
                self.element.addItem(names[key], key)
            if self.canvas.selected not in shown:
                self.canvas.selected = shown[0] if shown else ""
            self.element.setCurrentIndex(max(self.element.findData(self.canvas.selected), 0))
            self.element.blockSignals(False)
            self._show_box()
            self.canvas.update()
            warnings = design_warnings(self.design, self.sample, self.label_size(), self.company_shown())
            self.warnings.setText("\n".join("⚠ " + text for text in warnings))
        else:
            options = replace(self.options, design=self.design)
            image = label_image(self.sample, options, 4.5)
            self.preview.setPixmap(QPixmap.fromImage(image))
            self.warnings.setText("")

    # -------------------------------------------------------------- free placement
    def select(self, key: str) -> None:
        self.canvas.selected = key
        if key and self.element.currentData() != key:
            self.element.blockSignals(True)
            self.element.setCurrentIndex(max(self.element.findData(key), 0))
            self.element.blockSignals(False)
        self._show_box()
        self.canvas.update()

    def _show_box(self) -> None:
        key = self.canvas.selected
        if not key:
            return
        box = self.design.box(key, self.label_size(), self.company_shown())
        width, height = self.label_size()
        for name, value, limit in zip(("x", "y", "width", "height"), box, (width, height, width, height)):
            field = self.box_inputs[name]
            field.blockSignals(True)
            field.setMaximum(limit)
            field.setValue(round(value, 2))
            field.blockSignals(False)

    def set_box(self, key: str, x: float, y: float, width: float, height: float) -> None:
        """A field's box in mm (kept inside the label); the picture and the numbers follow."""
        self.design = self.design.with_box(key, x, y, width, height, self.label_size(), self.company_shown())
        self.canvas.selected = key
        self._preview()

    def _typed(self) -> None:
        key = self.canvas.selected
        if key and self.design.free:     # a box losing focus as free placement is switched off changes nothing
            values = [self.box_inputs[name].value() for name in ("x", "y", "width", "height")]
            self.set_box(key, *values)
