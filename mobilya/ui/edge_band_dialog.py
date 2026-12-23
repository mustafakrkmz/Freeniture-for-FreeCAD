"""The edge band screen (October 2026, made quicker in November 2026): the workshop's bands on a shelf, every part's
four edges in a table.

Above, "My bands": a swatch per band (name, thickness × width). December 2026: "Change this band" opens the row under it
(name, colour, thickness, width, price per metre, whether it is the default of its thickness, remove), kept at once;
while it is open a click on a band only shows that band and puts it on no part. Below, the parts of a cabinet, one row each with its size and its edges L1 L2 W1 W2:
a click on an edge bands or bares it with the chosen band; the buttons ("All four edges", "Visible edge only", "Long
edges", "No band") and the drawing do the same for every chosen row, and a click on a band gives it to the chosen
parts. Every change waits, marked, until "Apply": one model change, one Undo step. The page is a tab of the material
management and its own window (from a part's page).
"""
from dataclasses import replace
from typing import Any

from mobilya.domain.material_names import shown as material_label, typed as material_typed
from mobilya import i18n
from mobilya.domain.cabinet import CARCASS_BAND_THICKNESS, FRONT_BAND_THICKNESS, Cabinet, CabinetPart
from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.services import edge_bands
from mobilya.services.edge_bands import EdgeBand
from mobilya.services.numbers import parse_amount
from mobilya.ui.fields import NoWheelCombo, NumberBox, ask
from mobilya.ui.qt import (
    QAbstractItemView, QCheckBox, QColor, QColorDialog, QDialog, QDialogButtonBox, QFont, QGridLayout, QGroupBox,
    QHBoxLayout, QHeaderView, QIcon, QLabel, QLineEdit, QListView, QListWidget, QListWidgetItem, QPainter, QPen,
    QPixmap, QPointF, QPushButton, QRectF, QSize, QSizePolicy, Qt, QTableWidget, QTableWidgetItem, QVBoxLayout,
    QWidget, Signal,
)

BARE = QColor("#c9ced6")
TEXT = QColor("#263445")
EDGE_PX = 9                     # the drawn width of a banded edge
HIT_PX = 16                     # how near an edge a click counts for it


BAND_THICKNESSES = (0.4, 0.5, 0.8, 1.0, 2.0, 3.0)      # mm, the usual PVC/ABS bands
BAND_WIDTHS = (19, 22, 23, 28, 35, 42, 45)               # mm
EDGE_COLUMNS = {2: "L1", 3: "L2", 4: "W1", 5: "W2"}
TICK = QColor("#1d4f7a")
PENDING = QColor("#fff3d6")
EDGE_WORDS = {"L1": "The long edge that shows", "L2": "The other long edge", "W1": "One end", "W2": "The other end"}
QUICK = (("All four edges", (2, 2)), ("Visible edge only", (1, 0)), ("Long edges", (2, 0)), ("No band", (0, 0)))


def columns() -> list[str]:
    """The parts table."""
    return [tr("Part"), tr("Size (mm)"), "L1", "L2", "W1", "W2", tr("Band")]


def swatch(color: str, size: int = 14) -> QIcon:
    pixmap = QPixmap(size, size)
    pixmap.fill(QColor(color))
    painter = QPainter(pixmap)
    painter.setPen(QPen(QColor("#7d8794"), 1))
    painter.drawRect(0, 0, size - 1, size - 1)
    painter.end()
    return QIcon(pixmap)


class EdgeDiagram(QWidget):
    """The board seen from above (length across): its four edges, coloured where banded; a click toggles an edge."""
    edge_clicked = Signal(str)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setMinimumSize(300, 190)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.size_mm = (0.0, 0.0)
        self.on: set[str] = set()
        self.color = "#f4f4f2"
        self.message = tr("Choose a part on the left.")

    def show_part(self, length: float, width: float, on: set[str], color: str) -> None:
        self.size_mm, self.on, self.color, self.message = (length, width), set(on), color, ""
        self.update()

    def clear(self, message: str) -> None:
        self.size_mm, self.on, self.message = (0.0, 0.0), set(), message
        self.update()

    def board_rect(self) -> QRectF:
        length, width = self.size_mm
        area = QRectF(self.rect()).adjusted(46, 30, -46, -30)
        if length <= 0 or width <= 0:
            return area
        # Very long, narrow boards stay clickable: the drawing keeps at least a quarter of the height.
        scale = min(area.width() / length, area.height() / width)
        w, h = length * scale, max(width * scale, area.height() * 0.25)
        return QRectF(area.center().x() - w / 2, area.center().y() - h / 2, w, h)

    def edge_lines(self) -> dict[str, tuple[QPointF, QPointF]]:
        r = self.board_rect()
        return {"L1": (r.bottomLeft(), r.bottomRight()), "L2": (r.topLeft(), r.topRight()),
                "W1": (r.topLeft(), r.bottomLeft()), "W2": (r.topRight(), r.bottomRight())}

    def edge_at(self, point: QPointF) -> str:
        best, distance = "", HIT_PX
        for edge, (a, b) in self.edge_lines().items():
            dx, dy = b.x() - a.x(), b.y() - a.y()
            t = max(0.0, min(1.0, ((point.x() - a.x()) * dx + (point.y() - a.y()) * dy) / max(dx * dx + dy * dy, 1e-9)))
            d = ((point.x() - a.x() - t * dx) ** 2 + (point.y() - a.y() - t * dy) ** 2) ** 0.5
            if d < distance:
                best, distance = edge, d
        return best

    def mousePressEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        if not self.message:
            position = event.position() if hasattr(event, "position") else QPointF(event.pos())
            edge = self.edge_at(position)
            if edge:
                self.edge_clicked.emit(edge)

    def paintEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor("#ffffff"))
        if self.message:
            painter.setPen(QColor("#697b8f"))
            painter.drawText(QRectF(self.rect()), int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap),
                             self.message)
            return
        r = self.board_rect()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#ecdcc3"))
        painter.drawRect(r)
        font = QFont(painter.font())
        font.setBold(True)
        painter.setFont(font)
        for edge, (a, b) in self.edge_lines().items():
            banded = edge in self.on
            pen = QPen(QColor(self.color) if banded else BARE, EDGE_PX if banded else 2)
            pen.setCapStyle(Qt.PenCapStyle.FlatCap)
            if not banded:
                pen.setStyle(Qt.PenStyle.DashLine)
            painter.setPen(pen)
            painter.drawLine(a, b)
            if banded:                          # a thin dark rim keeps a white band visible on the white page
                painter.setPen(QPen(QColor("#7d8794"), 0.8))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                half = EDGE_PX / 2
                painter.drawRect(QRectF(min(a.x(), b.x()) - half, min(a.y(), b.y()) - half,
                                        abs(b.x() - a.x()) + 2 * half, abs(b.y() - a.y()) + 2 * half))
            middle = (a + b) / 2
            offset = {"L1": QPointF(0, 18), "L2": QPointF(0, -16), "W1": QPointF(-24, 0), "W2": QPointF(24, 0)}[edge]
            painter.setPen(TEXT if banded else QColor("#8a96a5"))
            painter.drawText(QRectF(middle.x() + offset.x() - 20, middle.y() + offset.y() - 9, 40, 18),
                             int(Qt.AlignmentFlag.AlignCenter), edge)
        length, width = self.size_mm
        painter.setPen(TEXT)
        painter.setFont(QFont(painter.font().family()))
        painter.drawText(r, int(Qt.AlignmentFlag.AlignCenter),
                         f"{i18n.number(round(length, 1))} × {i18n.number(round(width, 1))} mm")


class EdgeBandPage(QWidget):
    def __init__(self, controller: Any, parent: QWidget | None = None, roles: tuple = ()):
        super().__init__(parent)
        self.controller = controller
        self._loading = False
        self._parts: list[CabinetPart] = []
        self.pending: dict[str, tuple[int, int, str | None]] = {}     # role -> (long, short, band code or None)
        layout = QVBoxLayout(self)
        hint = QLabel(tr("Smart banding does the whole cabinet at once. By hand: click a band, then the edges of the "
                         "parts, and press Apply."))
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        layout.addWidget(self._bands_box())
        layout.addWidget(self._parts_box(), 1)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.fill_bands()
        self.refresh_parts(set(roles))

    def say(self, text: str, ok: bool = True) -> None:
        self.status.setText(("" if ok else "⚠ ") + text)

    # ================================================================== my bands
    def _bands_box(self) -> QGroupBox:
        box = QGroupBox(tr("My bands"))
        layout = QVBoxLayout(box)
        self.shelf = QListWidget()
        self.shelf.setObjectName("bandShelf")
        self.shelf.setViewMode(QListView.ViewMode.IconMode)
        self.shelf.setFlow(QListView.Flow.LeftToRight)
        self.shelf.setWrapping(True)
        self.shelf.setResizeMode(QListView.ResizeMode.Adjust)
        self.shelf.setMovement(QListView.Movement.Static)
        self.shelf.setIconSize(QSize(34, 22))
        self.shelf.setWordWrap(True)
        lines = self.shelf.fontMetrics().lineSpacing()
        self._cell = QSize(max(124, 12 * self.shelf.fontMetrics().averageCharWidth()), 40 + 2 * lines)
        self.shelf.setGridSize(self._cell + QSize(6, 6))
        self.shelf.setFixedHeight(self._cell.height() + 22)
        self.shelf.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.shelf.currentItemChanged.connect(lambda *_: self._band_chosen())
        layout.addWidget(self.shelf)
        actions = QHBoxLayout()
        self.add_button = QPushButton(tr("＋ New band"))
        self.add_button.clicked.connect(self.add_band)
        self.edit_button = QPushButton(tr("Change this band"))
        self.edit_button.setCheckable(True)
        self.edit_button.setToolTip(tr("Its name, colour, size and price; while this is open, a click on a band puts "
                                       "it on no part"))
        self.edit_button.toggled.connect(lambda on: self.editor.setVisible(on))
        actions.addWidget(self.add_button)
        actions.addWidget(self.edit_button)
        self.missing_text = QLabel("")
        self.missing_text.setObjectName("warning")
        self.missing_text.setWordWrap(True)
        actions.addWidget(self.missing_text, 1)
        layout.addLayout(actions)
        self.editor = QWidget()
        editor = QHBoxLayout(self.editor)
        editor.setContentsMargins(0, 0, 0, 0)
        self.band_name = QLineEdit()
        self.band_name.setPlaceholderText(tr("Name, e.g. Anthracite"))
        self.band_name.setMaxLength(edge_bands.MAX_NAME)
        self.band_name.setMinimumWidth(150)
        self.band_name.editingFinished.connect(self._band_edited)
        self.colour_button = QPushButton(tr("Colour…"))
        self.colour_button.setToolTip(tr("The colour the band is drawn in (3D view, drawings, labels)"))
        self.colour_button.clicked.connect(self.choose_colour)
        self.band_thickness = self._number_combo(BAND_THICKNESSES, tr("Thickness"))
        self.band_width = self._number_combo(BAND_WIDTHS, tr("Width"))
        self.band_price = NumberBox(0, 100_000, 0.5, 2, f" {self.controller.catalog.currency}/m")
        self.band_price.setToolTip(tr("Price per metre: the cost table uses it"))
        self.band_price.setFixedWidth(110)
        self.band_price.valueChanged.connect(lambda _: self._band_edited())
        self.band_default = QCheckBox(tr("Default of its thickness"))
        self.band_default.setToolTip(tr("Boards without a band of their own take this band"))
        self.band_default.toggled.connect(lambda _: self._band_edited())
        for text, widget, stretch in ((tr("Name"), self.band_name, 2), ("", self.colour_button, 0),
                                      (tr("Thickness"), self.band_thickness, 0), (tr("Width"), self.band_width, 0),
                                      (tr("Price / m"), self.band_price, 0), ("", self.band_default, 0)):
            if text:
                editor.addWidget(QLabel(text))
            editor.addWidget(widget, stretch)
        editor.addSpacing(12)
        self.remove_button = QPushButton(tr("Remove"))
        self.remove_button.setObjectName("danger")
        self.remove_button.clicked.connect(lambda: self.remove_band())
        editor.addWidget(self.remove_button)
        self.editor.hide()
        layout.addWidget(self.editor)
        return box

    def _number_combo(self, values: tuple, what: str) -> NoWheelCombo:
        combo = NoWheelCombo()
        combo.setEditable(True)
        for value in values:
            combo.addItem(i18n.number(value), float(value))
        combo.setFixedWidth(80)
        combo.setToolTip(tr("{what} in mm: choose or type", what=what))
        combo.activated.connect(lambda _: self._band_edited())
        combo.lineEdit().editingFinished.connect(self._band_edited)
        return combo

    def bands(self) -> list[EdgeBand]:
        return list(self.controller.catalog.edge_bands)

    def fill_bands(self, keep: str | None = None) -> None:
        current = keep if keep is not None else self.band_code()
        currency = self.controller.catalog.currency
        self._loading = True
        self.shelf.clear()
        for band in self.bands():
            text = f"{material_label(band.name)}\n{i18n.number(band.thickness)} × {i18n.number(band.width)} mm"
            item = QListWidgetItem(swatch_bar(band.color), text + (" ★" if band.default else ""))
            item.setData(Qt.ItemDataRole.UserRole, band.code)
            item.setSizeHint(self._cell)                # room for both lines (name, thickness × width)
            item.setTextAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
            item.setToolTip(band.text + (" · " + tr("default of its thickness") if band.default else "")
                            + (f" · {i18n.number(band.price)} {currency}/m" if band.price else ""))
            self.shelf.addItem(item)
        found = next((i for i in range(self.shelf.count())
                      if self.shelf.item(i).data(Qt.ItemDataRole.UserRole) == current), 0)
        if self.shelf.count():
            self.shelf.setCurrentRow(found)
        self._loading = False
        missing = edge_bands.without_band(self.bands(), (CARCASS_BAND_THICKNESS, FRONT_BAND_THICKNESS))
        self.missing_text.setText(tr("No band of {thickness} mm in the list: boards banded by the rule have no colour "
                                     "and no price for it.", thickness=" / ".join(map(i18n.number, missing)))
                                  if missing else "")
        self._show_band()

    def band_code(self) -> str:
        item = self.shelf.currentItem() if hasattr(self, "shelf") else None
        return item.data(Qt.ItemDataRole.UserRole) if item is not None else ""

    def chosen_band(self) -> EdgeBand | None:
        return edge_bands.find(self.bands(), self.band_code())

    def choose_band(self, code: str) -> None:
        """The shelf on this band, as if clicked (the chosen parts get it)."""
        for index in range(self.shelf.count()):
            if self.shelf.item(index).data(Qt.ItemDataRole.UserRole) == code:
                self.shelf.setCurrentRow(index)

    def _band_chosen(self) -> None:
        if self._loading:
            return
        self._show_band()
        band = self.chosen_band()
        roles = [] if self.edit_button.isChecked() else [r for r in self.chosen_roles() if sum(self.state(r)[:2])]
        if band is not None and roles:                  # the chosen parts' bands become this one
            for role in roles:
                long_count, short_count, _ = self.state(role)
                self._set(role, long_count, short_count, band.code)
            self._fill_rows()
            self._shown()

    def _show_band(self) -> None:
        band = self.chosen_band()
        loading, self._loading = self._loading, True
        for widget in (self.band_name, self.colour_button, self.band_thickness, self.band_width, self.band_price,
                       self.band_default, self.remove_button, self.edit_button):
            widget.setEnabled(band is not None)
        if band is not None:
            self.band_name.setText(material_label(band.name))
            self.colour_button.setIcon(swatch(band.color, 16))
            self.band_thickness.setCurrentText(i18n.number(band.thickness))
            self.band_width.setCurrentText(i18n.number(band.width))
            self.band_price.setValue(band.price)
            self.band_default.setChecked(band.default)
        self._loading = loading

    def _edited_band(self, band: EdgeBand) -> EdgeBand:
        """The chosen band as the row under the shelf shows it (FurnitureError: a value is wrong)."""
        try:
            thickness = parse_amount(self.band_thickness.currentText())
            width = parse_amount(self.band_width.currentText())
        except ValueError as exc:
            raise FurnitureError(tr("Edge band {name}: thickness 0–10 mm, width 0–100 mm and a price of zero or "
                                    "more.", name=band.name)) from exc
        return replace(band, name=material_typed(self.band_name.text().strip()) or band.name, thickness=thickness, width=width,
                       price=self.band_price.value(), default=self.band_default.isChecked()).check()

    def _band_edited(self) -> None:
        band = self.chosen_band()
        if self._loading or band is None:
            return
        try:
            edited = self._edited_band(band)
        except FurnitureError as exc:
            self.say(str(exc), False)
            return
        if edited != band:
            bands = [edited if b.code == band.code else b for b in self.bands()]
            if edited.default:                       # one default per thickness: this one wins
                bands = [replace(b, default=False) if b.code != band.code and b.thickness == edited.thickness
                         else b for b in bands]
            if self.save_bands(bands, tr("{band} kept.", band=edited.text)) and edited.thickness != band.thickness:
                self._follow_thickness(edited)

    def _follow_thickness(self, band: EdgeBand) -> None:
        """The parts that have this band get its new thickness: their saw size follows it."""
        count, failed = self._change_users(band.code, [("band_thickness", band.thickness)])
        if failed:
            self.say(tr("{band} kept, but the parts in {cabinets} still have the old thickness: put the band on them "
                        "again.", band=band.text, cabinets=", ".join(failed)), False)
        elif count:
            self.say(tr("{band} kept; the cut sizes of {count} parts follow it.", band=band.text, count=count))

    def _change_users(self, code: str, values: list[tuple]) -> tuple[int, list[str]]:
        """Settings given to every part of the project that has this band: (parts changed, cabinets refused)."""
        models = self._models() or [m for m in (self._cabinet()[0],) if m is not None]
        labels = {m.get("name"): m.get("label") or m.get("name", "") for m in models}
        selected = (self._cabinet()[0] or {}).get("name")
        count, failed = 0, []
        for name, roles in edge_bands.users(models, code).items():
            found = [(role, key, value) for role in roles for key, value in values]
            ok = self.controller.change_parts(found, "Edge bands") if name == selected else \
                self.controller.change_parts_of(name, found, "Edge bands")
            if ok:
                count += len(roles)
            else:
                failed.append(labels.get(name, name))
        if count:
            self.refresh_parts()
        return count, failed

    def choose_colour(self) -> None:
        band = self.chosen_band()
        if band is None:
            return
        color = QColorDialog.getColor(QColor(band.color), self, tr("Band colour"))
        if color.isValid():
            self.set_color(color.name())

    def set_color(self, color: str) -> bool:
        band = self.chosen_band()
        if band is None:
            return False
        return self.save_bands([replace(b, color=color) if b.code == band.code else b for b in self.bands()],
                               tr("{band} kept.", band=band.text))

    def add_band(self) -> bool:
        """A new band of the chosen one's kind (thickness and width), named to be renamed."""
        bands = self.bands()
        like = self.chosen_band()
        band = EdgeBand(edge_bands.next_code(bands), tr("New band"), "#d9d4ca", like.thickness if like else 0.8,
                        like.width if like else 22.0)
        if not self.save_bands(bands + [band], tr("A new band: give it its name, colour and price."), keep=band.code):
            return False
        self.edit_button.setChecked(True)
        self.band_name.setFocus()
        self.band_name.selectAll()
        return True

    def remove_band(self, confirm: Any = None) -> bool:
        """The chosen band out of the list; parts of the project that have it go back to the rule's band, after a
        yes."""
        band = self.chosen_band()
        if band is None:
            return False
        if len(self.bands()) == 1:
            self.say(tr("The last band stays: change it instead."), False)
            return False
        models = self._models() or [m for m in (self._cabinet()[0],) if m is not None]
        used = edge_bands.users(models, band.code)
        if used:
            if confirm is None:
                confirm = lambda text: ask(self, tr("Edge bands"), text, danger=True)  # noqa: E731
            if not confirm(tr("{band} is on {count} parts of this project ({cabinets} cabinets). Take it out of the "
                              "list? Those parts get the default band again.", band=band.text,
                              count=sum(map(len, used.values())), cabinets=len(used))):
                return False
            _, failed = self._change_users(band.code, [("band", None), ("band_thickness", None)])
            if failed:
                self.say(tr("Not removed: the parts in {cabinets} could not be changed; the panel says why.",
                            cabinets=", ".join(failed)), False)
                return False
        self.pending = {role: value for role, value in self.pending.items() if value[2] != band.code}
        return self.save_bands([b for b in self.bands() if b.code != band.code],
                               tr("{band} removed.", band=band.text), keep="")

    def save_bands(self, bands: list[EdgeBand], message: str = "", keep: str | None = None) -> bool:
        """The bands checked and kept in the catalogue at once (the cost table and the 3D view use them)."""
        try:
            bands = edge_bands.checked(bands)
        except FurnitureError as exc:
            self.say(str(exc), False)
            return False
        self.controller.set_catalog(replace(self.controller.catalog, edge_bands=bands))
        self.fill_bands(keep)
        self._fill_rows()
        self._shown()
        if message:
            self.say(message)
        return True

    # ================================================================== the parts
    def _parts_box(self) -> QGroupBox:
        box = QGroupBox(tr("Put on parts"))
        outer = QVBoxLayout(box)
        layout = QHBoxLayout()
        left = QVBoxLayout()
        top = QHBoxLayout()
        self.cabinet_label = QLabel("")
        self.cabinet_label.setWordWrap(True)
        self.cabinet_choice = NoWheelCombo()
        self.cabinet_choice.setMinimumWidth(200)
        self.cabinet_choice.activated.connect(lambda _: self._cabinet_chosen())
        top.addWidget(self.cabinet_label)
        top.addWidget(self.cabinet_choice)
        top.addWidget(self._smart_box(), 1)
        outer.addLayout(top)
        outer.addLayout(layout, 1)
        picks = QHBoxLayout()
        self.same_button = QPushButton(tr("Select the same kind"))
        self.same_button.setToolTip(tr("Every part of the kind of the chosen one: all shelves, all doors…"))
        self.same_button.clicked.connect(self.select_same_kind)
        self.all_button = QPushButton(tr("Select all"))
        self.all_button.clicked.connect(lambda: self.parts.selectAll())
        picks.addWidget(self.same_button)
        picks.addWidget(self.all_button)
        picks.addStretch()
        self.parts = QTableWidget(0, len(columns()))
        self.parts.setHorizontalHeaderLabels(columns())
        self.parts.verticalHeader().setVisible(False)
        self.parts.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.parts.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.parts.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        header = self.parts.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column in EDGE_COLUMNS:
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.Fixed)
            self.parts.setColumnWidth(column, 50)
            self.parts.horizontalHeaderItem(column).setToolTip(
                tr(EDGE_WORDS[EDGE_COLUMNS[column]]) + ". " + tr("Click an edge to band or bare it"))
        self.parts.itemSelectionChanged.connect(self._parts_chosen)
        self.parts.cellClicked.connect(self._cell_clicked)
        left.addWidget(self.parts, 1)
        left.addLayout(picks)
        layout.addLayout(left, 3)
        right = QVBoxLayout()
        self.diagram = EdgeDiagram()
        self.diagram.edge_clicked.connect(self.click_edge)
        right.addWidget(self.diagram, 1)
        quick = QGridLayout()
        quick.setSpacing(4)
        self.quick_buttons = {}
        for index, (text, counts) in enumerate(QUICK):
            button = QPushButton(tr(text))
            button.clicked.connect(lambda _=False, c=counts: self.set_counts(*c))
            self.quick_buttons[counts] = button
            quick.addWidget(button, index // 2, index % 2)
        right.addLayout(quick)
        self.edges_text = QLabel("")
        self.edges_text.setWordWrap(True)
        right.addWidget(self.edges_text)
        self.pending_text = QLabel("")
        self.pending_text.setObjectName("warning")
        self.pending_text.setWordWrap(True)
        right.addWidget(self.pending_text)
        actions = QHBoxLayout()
        self.cancel_button = QPushButton(tr("Undo the changes"))
        self.cancel_button.setToolTip(tr("The waiting changes are dropped; the parts stay as they are"))
        self.cancel_button.clicked.connect(self.drop_pending)
        self.apply_button = QPushButton(tr("✓ Apply"))
        self.apply_button.setObjectName("primary")
        self.apply_button.clicked.connect(self.apply)
        actions.addWidget(self.cancel_button)
        actions.addStretch()
        actions.addWidget(self.apply_button)
        right.addLayout(actions)
        layout.addLayout(right, 2)
        return box

    # ================================================================== smart banding
    def _smart_box(self) -> QWidget:
        box = QWidget()
        box.setObjectName("overviewCard")
        box.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        layout = QHBoxLayout(box)
        layout.setContentsMargins(8, 6, 8, 6)
        self.smart_button = QPushButton(tr("✨ Smart banding: this cabinet"))
        self.smart_button.setObjectName("apply")
        self.smart_button.setToolTip(tr("Bands every edge that shows and bares the hidden ones: an edge against "
                                        "another board, the wall or the floor is left bare; doors and drawer fronts "
                                        "get all four edges, drawer boxes their top edges. One Undo step."))
        self.smart_button.clicked.connect(lambda: self.smart("cabinet"))
        self.smart_all_button = QPushButton(tr("Every cabinet of the project"))
        self.smart_all_button.setToolTip(tr("Smart banding on every cabinet; cabinets standing side by side hide "
                                            "the edges that touch (one Undo step per cabinet)"))
        self.smart_all_button.clicked.connect(lambda: self.smart("project"))
        self.wall_choice = NoWheelCombo()
        self.wall_choice.addItem(tr("Back edges: against the wall, unless it has no back"), None)
        self.wall_choice.addItem(tr("Back edges: always against the wall"), True)
        self.wall_choice.addItem(tr("Back edges: seen (free-standing)"), False)
        self.wall_choice.setToolTip(tr("Whether the edges at the back are seen: a cabinet against the wall hides "
                                       "them, a free-standing piece (an island, a room divider) shows them"))
        layout.addWidget(self.smart_button)
        layout.addWidget(self.smart_all_button)
        layout.addWidget(self.wall_choice, 1)
        return box

    def _models(self) -> list[dict]:
        return list((getattr(self.controller, "project", None) or {}).get("cabinets", []))

    def smart_plan(self, model: dict, models: list[dict]) -> tuple[Cabinet, list]:
        """The cabinet as placed (a hung one shows its undersides) and what smart banding finds on it."""
        from mobilya.services import smart_bands
        cabinet = Cabinet.of(model["parameters"]).placed(float((model.get("placement") or {}).get("z", 0.0)))
        neighbours = smart_bands.neighbour_boxes(model, models) if models else []
        return cabinet, smart_bands.plan(cabinet, self.wall_choice.currentData(), neighbours)

    def smart(self, scope: str = "cabinet") -> bool:
        """Smart banding on the cabinet (or every cabinet): one Undo step per cabinet."""
        from mobilya.services import smart_bands
        if self.pending:
            self.say(tr("Apply or undo the changes first, then use smart banding."), False)
            return False
        selected, _ = self._cabinet()
        models = self._models()
        targets = models if scope == "project" else ([selected] if selected is not None else [])
        if not targets:
            self.say(tr("Select a cabinet in the panel to put bands on its parts."), False)
            return False
        changed = boards = banded = bare = cabinets = 0
        failed, left_out = [], 0
        chosen = selected.get("name") if selected else None
        for model in targets:
            try:
                cabinet, plans = self.smart_plan(model, models)
            except (KeyError, TypeError, ValueError, FurnitureError):
                failed.append(model.get("label") or model.get("name", "?"))
                continue
            found = smart_bands.changes(cabinet, plans)
            count, edges, hidden = smart_bands.summary(plans)
            boards, banded, bare = boards + count, banded + edges, bare + hidden
            left_out += sum(len(p.left_out) for p in plans)
            if not found:
                continue
            if model.get("name") == chosen or scope == "cabinet":
                ok = self.controller.change_parts(found, "Smart edge banding")
            else:
                ok = self.controller.change_parts_of(model["name"], found, "Smart edge banding")
            if ok:
                cabinets += 1
                changed += len({role for role, *_ in found})
            else:
                failed.append(model.get("label") or model.get("name", "?"))
        self.refresh_parts()
        text = tr("Smart banding: {banded} edges banded on {boards} boards, {bare} hidden edges left bare.",
                  banded=banded, boards=boards, bare=bare)
        text += " " + (tr("{parts} parts changed on {cabinets} cabinets (Edit ▸ Undo takes it back).", parts=changed,
                          cabinets=cabinets) if changed else tr("Every edge was already right."))
        if left_out:
            text += " " + tr("{count} back edges show without their front edge: band them by hand.", count=left_out)
        if failed:
            text += " " + tr("Not changed: {cabinets}.", cabinets=", ".join(failed))
        self.say(text, not failed)
        return not failed

    def _cabinet(self) -> tuple[dict | None, Cabinet | None]:
        model = self.controller._selected_model()
        if model is None:
            return None, None
        try:                      # December 2026: as it stands: a hung cabinet's sides are banded underneath too
            return model, Cabinet.of(model["parameters"]).placed(float((model.get("placement") or {}).get("z", 0.0)))
        except (KeyError, TypeError, ValueError, FurnitureError):
            return model, None

    def _fill_cabinets(self, model: dict | None) -> None:
        cabinets = list((getattr(self.controller, "project", None) or {}).get("cabinets", []))
        self.cabinet_choice.blockSignals(True)
        self.cabinet_choice.clear()
        for found in cabinets:
            self.cabinet_choice.addItem(found.get("label") or found["name"], found["name"])
        if model is not None:
            self.cabinet_choice.setCurrentIndex(max(0, self.cabinet_choice.findData(model.get("name"))))
        self.cabinet_choice.blockSignals(False)
        many = len(cabinets) > 1 and callable(getattr(self.controller, "select_cabinet", None))
        self.cabinet_choice.setVisible(many)
        if model is None:
            self.cabinet_label.setText(tr("Select a cabinet in the panel to put bands on its parts."))
        else:
            self.cabinet_label.setText(tr("Cabinet") if many else
                                       tr("Parts of {cabinet}", cabinet=model.get("label", "")))

    def _cabinet_chosen(self) -> None:
        name = self.cabinet_choice.currentData()
        model, _ = self._cabinet()
        if model is not None and name == model.get("name"):
            return
        if self.pending:
            self.say(tr("Apply or undo the changes of this cabinet first."), False)
            self._fill_cabinets(model)
            return
        if self.controller.select_cabinet(name):
            self.refresh_parts(set())
        else:
            self._fill_cabinets(model)

    def refresh_parts(self, chosen: set | None = None) -> None:
        model, cabinet = self._cabinet()
        if chosen is None:
            chosen = set(self.chosen_roles())
        self._parts = cabinet.parts() if cabinet is not None else []
        self.pending = {r: v for r, v in self.pending.items() if self._part(r) is not None}
        self._fill_cabinets(model if cabinet is not None else None)
        self._fill_rows()
        self.select_roles(list(chosen))

    def _fill_rows(self) -> None:
        """One row per part: its name, its size, its four edges in their band's colour, its band."""
        selected = set(self.chosen_roles())
        bands = self.bands()
        self.parts.blockSignals(True)
        self.parts.setRowCount(len(self._parts))
        for row, part in enumerate(self._parts):
            long_count, short_count, code = self.state(part.role)
            band = edge_bands.find(bands, code) if code else None
            on = edge_bands.edges_on(long_count, short_count)
            waiting = part.role in self.pending
            length, width, _ = part.cut_dimensions
            name = QTableWidgetItem(("● " if waiting else "") + (part.display_name or part.name))
            if waiting:
                name.setBackground(PENDING)
                name.setToolTip(tr("Changed: waits for Apply"))
                font = name.font()
                font.setItalic(True)
                name.setFont(font)
            size = QTableWidgetItem(f"{i18n.number(round(length, 1))} × {i18n.number(round(width, 1))}")
            size.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            cells = [name, size]
            for edge in EDGE_COLUMNS.values():
                banded = edge in on
                cell = QTableWidgetItem("✓" if banded else "·")
                cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if banded:                          # a tick and the band's strip: a white band is no empty box
                    cell.setIcon(edge_mark(band.color if band else BARE.name()))
                    cell.setForeground(TICK)
                    cell.setToolTip(f"{edge}: {band.text if band else tr('no band in the library')}")
                else:
                    cell.setForeground(QColor("#9aa6b5"))
                    cell.setToolTip(tr("{edge}: no band (click to band it)", edge=edge))
                cells.append(cell)
            cells.append(QTableWidgetItem(swatch(band.color), band.text) if band is not None and on
                         else QTableWidgetItem(tr("no band")))
            for column, cell in enumerate(cells):
                cell.setData(Qt.ItemDataRole.UserRole, part.role)
                self.parts.setItem(row, column, cell)
                cell.setSelected(part.role in selected)
        self.parts.blockSignals(False)
        self._show_pending_count()

    def chosen_roles(self) -> list[str]:
        if not hasattr(self, "parts"):
            return []
        rows = sorted({item.row() for item in self.parts.selectedItems()})
        return [self.parts.item(row, 0).data(Qt.ItemDataRole.UserRole) for row in rows if self.parts.item(row, 0)]

    def select_roles(self, roles: list[str]) -> None:
        self.parts.blockSignals(True)
        self.parts.clearSelection()
        for row, part in enumerate(self._parts):
            if part.role in roles:
                for column in range(self.parts.columnCount()):
                    self.parts.item(row, column).setSelected(True)
        self.parts.blockSignals(False)
        self._parts_chosen()

    def _part(self, role: str) -> CabinetPart | None:
        return next((p for p in self._parts if p.role == role), None)

    def state(self, role: str) -> tuple[int, int, str | None]:
        """A part's edges and band: as it waits, else as it is."""
        if role in self.pending:
            return self.pending[role]
        return self._as_is(role)

    def _as_is(self, role: str) -> tuple[int, int, str | None]:
        part = self._part(role)
        if part is None:
            return 0, 0, None
        long_count, short_count = part.band_counts
        band = edge_bands.for_part(self.bands(), part.band_code, part.band_thickness) if part.band_edges else None
        if not (long_count or short_count):
            return 0, 0, None
        return long_count, short_count, band.code if band is not None else None

    def _set(self, role: str, long_count: int, short_count: int, code: str | None) -> None:
        wanted = (long_count, short_count, code) if (long_count or short_count) else (0, 0, None)
        if wanted == self._as_is(role):
            self.pending.pop(role, None)
        else:
            self.pending[role] = wanted

    def _parts_chosen(self) -> None:
        roles = self.chosen_roles()
        part = self._part(roles[0]) if roles else None
        for widget in [*self.quick_buttons.values(), self.same_button]:
            widget.setEnabled(part is not None)
        if part is None:
            self.diagram.clear(tr("Choose a part on the left.") if self._parts else self.cabinet_label.text())
            self.edges_text.setText("")
            self._show_pending_count()
            return
        self._shown()

    def select_same_kind(self) -> None:
        roles = self.chosen_roles()
        part = self._part(roles[0]) if roles else None
        if part is not None:
            self.select_roles([p.role for p in self._parts if p.group == part.group])

    def _cell_clicked(self, row: int, column: int) -> None:
        edge = EDGE_COLUMNS.get(column)
        item = self.parts.item(row, 0)
        if edge and item is not None:
            self.toggle_edge(item.data(Qt.ItemDataRole.UserRole), edge)

    def toggle_edge(self, role: str, edge: str) -> bool:
        """One part's edge banded with the chosen band, or bared (its other edges keep their band)."""
        long_count, short_count, _ = self.state(role)
        return self._change([role], *edge_bands.toggle(long_count, short_count, edge), keep=True)

    def click_edge(self, edge: str) -> None:
        """The drawing: the first chosen part's edge switched, every chosen part given the same edges."""
        roles = self.chosen_roles()
        if roles:
            long_count, short_count, _ = self.state(roles[0])
            self._change(roles, *edge_bands.toggle(long_count, short_count, edge), keep=True)

    def set_counts(self, long_count: int, short_count: int) -> bool:
        """The chosen band on these edges of every chosen part."""
        return self._change(self.chosen_roles(), long_count, short_count)

    def _change(self, roles: list[str], long_count: int, short_count: int, keep: bool = False) -> bool:
        """The chosen band is the brush: an edge added takes it (and so the part's other edges, a board having one
        band). With ``keep``, a part that only loses edges keeps its own band."""
        band = self.chosen_band()
        if band is None and (long_count or short_count):
            self.say(tr("Add a band to the library first."), False)
            return False
        for role in roles:
            old_long, old_short, code = self.state(role)
            fewer = long_count <= old_long and short_count <= old_short
            self._set(role, long_count, short_count, code if keep and fewer and code else
                      (band.code if band else None))
        self._fill_rows()
        self._shown()
        return bool(roles)

    def _shown(self) -> None:
        """The drawing and the line under it for the first chosen part."""
        roles = self.chosen_roles()
        part = self._part(roles[0]) if roles else None
        self._show_pending_count()
        if part is None:
            return
        long_count, short_count, code = self.state(part.role)
        band = edge_bands.find(self.bands(), code) if code else None
        on = edge_bands.edges_on(long_count, short_count)
        length, width, _ = part.cut_dimensions
        self.diagram.show_part(length, width, on, band.color if band else "#f4f4f2")
        edges = ", ".join(sorted(on)) or tr("none")
        self.edges_text.setText(tr("{count} parts · banded edges: {edges}", count=len(roles), edges=edges)
                                + (f" · {band.text}" if band and on else ""))

    def _show_pending_count(self) -> None:
        count = len(self.pending)
        self.pending_text.setText(tr("{count} parts changed: apply to keep them.", count=count) if count else "")
        self.apply_button.setEnabled(bool(count))
        self.cancel_button.setEnabled(bool(count))
        self.apply_button.setText(tr("✓ Apply ({count} parts)", count=count) if count else tr("✓ Apply"))

    def drop_pending(self) -> None:
        self.pending.clear()
        self._fill_rows()
        self._shown()
        self.say(tr("The changes were dropped."))

    def changes(self) -> list[tuple]:
        """The part exceptions of every waiting change. December 2026: a direction whose edges stay as they are is not
        written (an edge without its band because of a profile stays the rule's)."""
        bands = self.bands()
        result = []
        for role, (long_count, short_count, code) in sorted(self.pending.items()):
            before = self._as_is(role)
            same = {key for key, now, then in (("band_long", long_count, before[0]),
                                               ("band_short", short_count, before[1])) if now == then}
            result += [change for change in edge_bands.changes(
                [role], edge_bands.find(bands, code) if code else None, long_count, short_count)
                if change[1] not in same]
        return result

    def apply(self) -> bool:
        if not self.pending:
            return False
        count = len(self.pending)
        ok = self.controller.change_parts(self.changes(), "Edge bands")
        if ok:
            self.pending.clear()
            self.refresh_parts()
            self.say(tr("Edge bands put on {count} parts.", count=count))
        else:
            self.say(tr("The edge bands could not be put on; the panel says why."), False)
        return bool(ok)


def _strip(color: str, width: int, height: int, top: float, thick: float) -> QIcon:
    pixmap = QPixmap(width, height)
    pixmap.fill(QColor(0, 0, 0, 0))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor("#5f6b7a"), 1))
    painter.setBrush(QColor(color))
    painter.drawRoundedRect(QRectF(1, top, width - 2, thick), 2, 2)
    painter.end()
    icon = QIcon(pixmap)
    icon.addPixmap(pixmap, QIcon.Mode.Selected)          # the band keeps its colour when chosen
    return icon


def swatch_bar(color: str) -> QIcon:
    """A band seen from its face: a wide strip of its colour."""
    return _strip(color, 34, 22, 4, 14)


def edge_mark(color: str) -> QIcon:
    """A banded edge in the parts table: a thin strip of the band's colour."""
    return _strip(color, 14, 16, 2, 12)


class EdgeBandDialog(QDialog):
    """The edge band page in its own window (from a part's page: its parts chosen)."""

    def __init__(self, controller: Any, parent: QWidget | None = None, roles: tuple = ()):
        super().__init__(parent)
        self.setWindowTitle(tr("Edge bands"))
        self.resize(1100, 700)
        layout = QVBoxLayout(self)
        self.page = EdgeBandPage(controller, self, roles)
        layout.addWidget(self.page, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.button(QDialogButtonBox.StandardButton.Close).setText(tr("Close"))
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def reject(self) -> None:
        if self.page.pending and not ask(self, tr("Edge bands"), tr(
                "{count} parts have changes not applied. Close and drop them?", count=len(self.page.pending))):
            return
        super().reject()
