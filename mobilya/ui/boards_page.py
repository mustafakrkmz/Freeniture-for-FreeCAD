"""My boards (November 2026): the workshop's boards by their sheet size, a page of the material management.

Left, every board of the catalogue: material, thickness, sheet size, m², price per sheet and per m², whether its decor
has a direction, what the rack holds. Right, one card to enter or change a board: the material, the thicknesses (one
click each, several at once), the sheet size (the standard sizes one click away: 2800 × 2100, 3660 × 1830, 2800 × 2070,
2440 × 1220…, and the sizes entered before), the price per sheet with what a square metre costs, the grain, and the
sheets on the rack to put in the stock with their codes. "Save" keeps it in the catalogue at once: the saw plan and
the cost table use it (``services.sheet_sizes``).
"""
from typing import Any

from mobilya import i18n, units
from mobilya.domain.material_names import shown as material_label, typed as material_typed
from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.services import sheet_sizes as ss
from mobilya.services import stock as st
from mobilya.services.materials import _key
from mobilya.services.numbers import parse_amount
from mobilya.ui.fields import NoWheelCombo, NumberBox
from mobilya.ui.qt import (
    QAbstractItemView, QButtonGroup, QCheckBox, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QPushButton, QSpinBox, Qt, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

ROLE = Qt.ItemDataRole.UserRole
SIZE = Qt.ItemDataRole.UserRole + 1     # the row's sheet size (a board bought in several has a row for each)
SIZE_COLUMNS = 2                # size buttons per row
THICKNESS_COLUMNS = 5


def columns() -> list[str]:
    return [tr("Material"), tr("Thickness"), units.header(tr("Size (mm)")), tr("Price / sheet"),
            tr("Price / m²"), tr("Grain"), tr("On the rack")]


def size_text(length: float, width: float) -> str:
    return units.sizes((length, width), " × ")


def _matches(sheet: Any, word: str) -> bool:
    try:
        return abs(parse_amount(word) - sheet.thickness) < 1e-6
    except ValueError:
        return word in sheet.material.casefold()


class BoardsPage(QWidget):
    def __init__(self, controller: Any, parent: QWidget | None = None):
        super().__init__(parent)
        self.controller = controller
        self._loading = False
        self._size: tuple[float, float] | None = None       # the size the card was opened with
        try:
            self.stock = st.load(controller.settings.data_dir)
        except FurnitureError:
            self.stock = None                    # unreadable: the boards still work, the stock box does not
        layout = QVBoxLayout(self)
        hint = QLabel(tr("The boards you buy, with their sheet size and price. Choose a board in the list or start a new "
                         "one, click its size and thicknesses, and save. A board can have several sizes."))
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        row = QHBoxLayout()
        layout.addLayout(row, 1)
        left = QVBoxLayout()
        self.filter = QLineEdit()
        self.filter.setObjectName("search")
        self.filter.setPlaceholderText(tr("Find a board (material, thickness)…"))
        self.filter.textChanged.connect(lambda _: self.fill())
        left.addWidget(self.filter)
        self.table = QTableWidget(0, len(columns()))
        self.table.setHorizontalHeaderLabels(columns())
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setStretchLastSection(True)      # the names whole; the rack takes the rest
        self.table.itemSelectionChanged.connect(self._chosen)
        left.addWidget(self.table, 1)
        row.addLayout(left, 1)
        card = self._card()
        card.setFixedWidth(400)
        row.addWidget(card)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.fill()
        self.new_board()

    # ------------------------------------------------------------------ the card
    def _card(self) -> QWidget:
        card = QWidget()
        card.setObjectName("overviewCard")
        card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        layout = QVBoxLayout(card)
        layout.setSpacing(6)
        self.card_title = QLabel("")
        self.card_title.setObjectName("overviewTitle")
        layout.addWidget(self.card_title)
        layout.addWidget(self._subhead(tr("Material")))
        self.material = NoWheelCombo()
        self.material.setEditable(True)
        self.material.lineEdit().setPlaceholderText(tr("e.g. Melamine MDF White"))
        self.material.currentTextChanged.connect(lambda _: self._material_changed())
        layout.addWidget(self.material)
        layout.addWidget(self._subhead(tr("Thickness (tick every one you buy)")))
        grid = QGridLayout()
        grid.setSpacing(4)
        self.thickness_buttons: dict[float, QPushButton] = {}
        for index, value in enumerate(ss.BOARD_THICKNESSES):
            button = self._pick(f"{i18n.number(value)} mm")
            button.toggled.connect(lambda _on: self._show_price())
            self.thickness_buttons[float(value)] = button
            grid.addWidget(button, index // THICKNESS_COLUMNS, index % THICKNESS_COLUMNS)
        layout.addLayout(grid)
        other = QHBoxLayout()
        other.addWidget(QLabel(tr("Another")))
        self.other_thickness = NumberBox(0, 100, 1, 1, " mm")
        self.other_thickness.setSpecialValueText(tr("none"))
        self.other_thickness.setToolTip(tr("A thickness not on the buttons (0: none)"))
        other.addWidget(self.other_thickness)
        other.addStretch()
        layout.addLayout(other)
        layout.addWidget(self._subhead(tr("Sheet size: length (grain) × width")))
        self.size_grid = QGridLayout()
        self.size_grid.setSpacing(4)
        layout.addLayout(self.size_grid)
        self.size_group = QButtonGroup(self)
        self.size_group.setExclusive(True)
        self.size_buttons: list[tuple[ss.SheetSize, QPushButton]] = []
        typed = QHBoxLayout()
        self.length = NumberBox(1, 10000, 10, 1, " mm")
        self.width = NumberBox(1, 10000, 10, 1, " mm")
        for box in (self.length, self.width):
            box.use_length_unit()
            box.valueChanged.connect(lambda _: self._size_typed())
        typed.addWidget(self.length)
        typed.addWidget(QLabel("×"))
        typed.addWidget(self.width)
        self.turn_button = QPushButton("⇄")
        self.turn_button.setToolTip(tr("Swap length and width (the length runs along the grain)"))
        self.turn_button.setFixedWidth(34)
        self.turn_button.clicked.connect(self.turn)
        typed.addWidget(self.turn_button)
        layout.addLayout(typed)
        self.size_note = QLabel("")
        self.size_note.setObjectName("hint")
        self.size_note.setWordWrap(True)
        layout.addWidget(self.size_note)
        self.also = QCheckBox("")               # December 2026: a board bought in more than one size
        self.also.setToolTip(tr("The sheet plan then takes, sheet by sheet, the size that costs least for the parts"))
        layout.addWidget(self.also)
        layout.addWidget(self._subhead(tr("Price and grain")))
        price = QHBoxLayout()
        self.price = NumberBox(0, 10_000_000, 10, 2, f" {self.controller.catalog.currency}")
        self.price.setToolTip(tr("The price of one whole sheet (0: no price yet)"))
        self.price.valueChanged.connect(lambda _: self._show_price())
        price.addWidget(QLabel(tr("Per sheet")))
        price.addWidget(self.price, 1)
        layout.addLayout(price)
        self.per_m2 = QLabel("")
        self.per_m2.setObjectName("hint")
        layout.addWidget(self.per_m2)
        self.grain = QCheckBox(tr("The decor has a direction (along the length)"))
        self.grain.setToolTip(tr("The saw plan does not turn its parts across the grain"))
        layout.addWidget(self.grain)
        layout.addWidget(self._subhead(tr("On your rack")))
        rack = QHBoxLayout()
        self.rack_count = QSpinBox()
        self.rack_count.setRange(0, 500)
        self.rack_count.setSpecialValueText(tr("none"))
        self.rack_count.setSuffix(" " + tr("sheets"))
        self.rack_count.setToolTip(tr("Whole sheets of each ticked thickness to put in the stock, each with its own "
                                      "code"))
        self.rack_place = QLineEdit()
        self.rack_place.setPlaceholderText(tr("Place, e.g. Rack A"))
        rack.addWidget(self.rack_count)
        rack.addWidget(self.rack_place, 1)
        layout.addLayout(rack)
        if self.stock is None:
            for widget in (self.rack_count, self.rack_place):
                widget.setEnabled(False)
        layout.addStretch()
        buttons = QHBoxLayout()
        self.new_button = QPushButton(tr("＋ New board"))
        self.new_button.clicked.connect(self.new_board)
        self.remove_button = QPushButton(tr("Remove"))
        self.remove_button.setObjectName("danger")
        self.remove_button.setToolTip(tr("Takes the chosen boards out of your list (one that came with the program "
                                         "comes back with its own size)"))
        self.remove_button.clicked.connect(self.remove)
        self.save_button = QPushButton(tr("✓ Save"))
        self.save_button.setObjectName("primary")
        self.save_button.clicked.connect(self.save)
        buttons.addWidget(self.new_button)
        buttons.addWidget(self.remove_button)
        buttons.addStretch()
        buttons.addWidget(self.save_button)
        layout.addLayout(buttons)
        self._fill_sizes()
        return card

    @staticmethod
    def _subhead(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("subhead")
        return label

    @staticmethod
    def _pick(text: str) -> QPushButton:
        button = QPushButton(text)
        button.setObjectName("pick")
        button.setCheckable(True)
        return button

    def _fill_sizes(self, keep: tuple[float, float] | None = None) -> None:
        """The size buttons: the standard sizes, then the catalogue's own."""
        for _, button in self.size_buttons:
            self.size_group.removeButton(button)
            button.deleteLater()
        self.size_buttons = []
        for index, size in enumerate(ss.size_choices(self.controller.catalog)):
            button = self._pick(size_text(size.length, size.width))
            button.setToolTip(tr(size.note))
            button.clicked.connect(lambda _=False, s=size: self.set_size(s.length, s.width))
            self.size_group.addButton(button)
            self.size_buttons.append((size, button))
            self.size_grid.addWidget(button, index // SIZE_COLUMNS, index % SIZE_COLUMNS)
        if keep:
            self._size_typed()

    # ------------------------------------------------------------------ the list
    def _held(self, material: str, thickness: float) -> str:
        if self.stock is None:
            return ""
        held = st.on_rack(self.stock, material, thickness)
        bits = ([tr("{count} sheets", count=held.sheets)] if held.sheets else []) + \
            ([tr("{count} offcuts", count=held.offcuts)] if held.offcuts else [])
        return ", ".join(bits) or "—"

    def boards(self) -> list:
        """The catalogue's boards the search finds: every word in the material's name, a number its thickness."""
        found = sorted(self.controller.catalog.sheets, key=lambda s: (s.material.casefold(), s.thickness))
        return [s for s in found if all(_matches(s, word) for word in self.filter.text().casefold().split())]

    def fill(self, select: list[tuple[str, float]] | None = None) -> None:
        from mobilya.ui.edge_band_dialog import swatch
        from mobilya.ui.stock_dialog import PLAIN
        chosen = {_key(*k) for k in (select if select is not None else self.chosen())}
        catalog = self.controller.catalog
        currency = catalog.currency
        self.table.blockSignals(True)
        self.table.clearSelection()
        boards = [sheet.in_size(*size) for sheet in self.boards() for size in sheet.sizes]
        self.table.setRowCount(len(boards))
        for index, sheet in enumerate(boards):
            colour = catalog.board_material(sheet.material).hex or PLAIN
            cells = [material_label(sheet.material), i18n.number(sheet.thickness), size_text(sheet.length, sheet.width),
                     f"{i18n.number(round(sheet.price, 2))} {currency}" if sheet.price else "—",
                     f"{i18n.number(round(ss.price_per_m2(sheet), 2))} {currency}" if sheet.price else "—",
                     tr("Yes") if sheet.grain else "", self._held(sheet.material, sheet.thickness)]
            for column, text in enumerate(cells):
                cell = QTableWidgetItem(swatch(colour), text) if column == 0 else QTableWidgetItem(text)
                cell.setData(ROLE, (sheet.material, sheet.thickness))
                cell.setData(SIZE, (sheet.length, sheet.width))
                if column in (1, 3, 4):
                    cell.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if column == 2:
                    size = ss.standard(sheet.length, sheet.width)
                    cell.setToolTip((tr(size.note) + " · " if size else "")
                                    + tr("{area} m² a sheet", area=f"{sheet.length * sheet.width / 1e6:.2f}"))
                self.table.setItem(index, column, cell)
        saved = {_key(s.material, s.thickness) for s in boards if self._size and ss.same((s.length, s.width), self._size)}
        for index, sheet in enumerate(boards):
            key = _key(sheet.material, sheet.thickness)     # of a board in several sizes the one just saved
            if key in chosen and (key not in saved or ss.same((sheet.length, sheet.width), self._size)):
                self._add_row(index)
        self.table.blockSignals(False)
        self.remove_button.setEnabled(bool(self.chosen()))

    def _add_row(self, index: int) -> None:
        for column in range(self.table.columnCount()):
            self.table.item(index, column).setSelected(True)

    def chosen(self) -> list[tuple[str, float]]:
        rows = sorted({item.row() for item in self.table.selectedItems()})
        return [self.table.item(row, 0).data(ROLE) for row in rows]

    def _chosen(self) -> None:
        chosen = self.chosen()
        self.remove_button.setEnabled(bool(chosen))
        if len(chosen) == 1:
            self.load(*chosen[0], self._chosen_sizes()[0])

    def _chosen_sizes(self) -> list[tuple[float, float]]:
        rows = sorted({item.row() for item in self.table.selectedItems()})
        return [tuple(self.table.item(row, 0).data(SIZE)) for row in rows]

    def _show_also(self) -> None:
        """"I buy this size too": offered when the size typed is not one the board has already."""
        name, thicknesses = material_typed(self.material.currentText().strip()), self.thicknesses()
        sheets = [s for s in self.controller.catalog.sheets if name and _key(s.material, s.thickness) in
                  {_key(name, t) for t in thicknesses}]
        had = next((s.sizes for s in sheets if not any(ss.same(size[:2], self.size()) for size in s.sizes)), ())
        self.also.setVisible(bool(had))
        if had:
            self.also.setText(tr("I buy this size too (keep {sizes})",
                                 sizes=", ".join(size_text(*size[:2]) for size in had)))
        else:
            self.also.setChecked(False)

    # ------------------------------------------------------------------ the card's values
    def _fill_materials(self, current: str) -> None:
        from mobilya.ui.material_manager import fill_materials
        from mobilya.ui.stock_dialog import material_choices
        stock = self.stock or st.Stock()
        fill_materials(self.material, material_choices(self.controller.catalog, stock, [], ()), current)

    def new_board(self) -> None:
        """An empty card: a new board, 18 mm, 2800 × 2100 (the size most bought)."""
        self._loading = True
        self.table.clearSelection()
        self._fill_materials("")
        self.material.setCurrentIndex(-1)
        self.material.setEditText("")
        for value, button in self.thickness_buttons.items():
            button.setChecked(value == 18)
        self.other_thickness.setValue(0)
        self.set_size(*ss.STANDARD_SIZES[0].key)
        self.price.setValue(0)
        self.grain.setChecked(False)
        self.rack_count.setValue(0)
        self._size = None
        self._loading = False
        self.card_title.setText(tr("New board"))
        self._show_price()
        self.material.setFocus()

    def load(self, material: str, thickness: float, size: tuple[float, float] | None = None) -> None:
        sheet = self.controller.catalog.sheet_for(material, thickness)
        sheet = sheet.in_size(*next((s for s in sheet.sizes if size and ss.same(s[:2], size)), sheet.sizes[0]))
        self._loading = True
        self._fill_materials(sheet.material)
        self.set_thicknesses([thickness])
        self.set_size(sheet.length, sheet.width)
        self.price.setValue(sheet.price)
        self.grain.setChecked(sheet.grain)
        self.rack_count.setValue(0)
        self._size = (sheet.length, sheet.width)
        self._loading = False
        self.card_title.setText(tr("{material} {thickness} mm", material=material_label(sheet.material),
                                   thickness=i18n.number(sheet.thickness)))
        self._show_price()

    def set_thicknesses(self, values: list[float]) -> None:
        values = [round(float(v), 3) for v in values]
        for value, button in self.thickness_buttons.items():
            button.setChecked(value in values)
        others = [v for v in values if v not in self.thickness_buttons]
        self.other_thickness.setValue(others[0] if others else 0)

    def thicknesses(self) -> list[float]:
        found = [value for value, button in self.thickness_buttons.items() if button.isChecked()]
        if self.other_thickness.value() > 0:
            found.append(round(self.other_thickness.value(), 3))
        return sorted(set(found))

    def set_size(self, length: float, width: float) -> None:
        for box, value in ((self.length, length), (self.width, width)):
            box.blockSignals(True)
            box.setValue(value)
            box.blockSignals(False)
        self._size_typed()

    def turn(self) -> None:
        self.set_size(self.width.value(), self.length.value())

    def size(self) -> tuple[float, float]:
        return self.length.value(), self.width.value()

    def _size_typed(self) -> None:
        """The size button of the typed size lit (either way round: the length is the grain's)."""
        length, width = self.size()
        found = next((s for s, _ in self.size_buttons if ss.same(s.key, (length, width))), None)
        self.size_group.setExclusive(False)
        for size, button in self.size_buttons:
            button.setChecked(size is found)
        self.size_group.setExclusive(True)
        note = tr(found.note) if found is not None else tr("A size of your own")
        turned = found is not None and (round(length, 1), round(width, 1)) != found.key
        self.size_note.setText(note + (" · " + tr("turned: the grain runs along the {length} mm side",
                                                   length=i18n.number(length)) if turned else ""))
        self._show_price()

    def _show_price(self) -> None:
        length, width = self.size()
        area = length * width / 1e6
        currency = self.controller.catalog.currency
        text = tr("{area} m² a sheet", area=f"{area:.2f}")
        if self.price.value() > 0 and area > 0:
            text += " · " + tr("{price} {currency} per m²", price=i18n.number(round(self.price.value() / area, 2)),
                               currency=currency)
        self.per_m2.setText(text)
        self._show_also()

    def _material_changed(self) -> None:
        """A material with boards already: their size and grain to start from."""
        if self._loading:
            return
        self._size = None
        name = material_typed(self.material.currentText().strip())
        boards = [s for s in self.controller.catalog.sheets if _key(s.material, 0)[0] == _key(name, 0)[0]]
        if boards:
            self.set_size(boards[0].length, boards[0].width)
            self.grain.setChecked(boards[0].grain)
        elif name:
            self.grain.setChecked(self.controller.catalog.board_material(name).grain)
        self._show_also()

    # ------------------------------------------------------------------ actions
    def say(self, text: str, ok: bool = True) -> None:
        self.status.setText(("" if ok else "⚠ ") + text)

    def save(self) -> bool:
        material = material_typed(" ".join(self.material.currentText().split()))
        thicknesses = self.thicknesses()
        length, width = self.size()
        if not material:
            self.say(tr("Write or choose the board's material first."), False)
            return False
        if not thicknesses:
            self.say(tr("Tick at least one thickness."), False)
            return False
        price = self.price.value()
        try:
            catalog = ss.put(self.controller.catalog, material, thicknesses, length, width, price,
                             self.grain.isChecked(), self.also.isChecked(), self._size)
        except FurnitureError as exc:
            self.say(str(exc), False)
            return False
        self.controller.set_catalog(catalog)
        self._size = (length, width)
        added = self.put_in_stock(material, thicknesses, length, width)
        if added is None:
            return False
        self._fill_sizes()
        self.fill([(material, t) for t in thicknesses])
        self._size_typed()
        text = tr("{material}: {thicknesses} mm saved at {size}.", material=material_label(material),
                  thicknesses=", ".join(i18n.number(t) for t in thicknesses), size=size_text(length, width))
        if added:
            text += " " + tr("{count} sheets went into the stock with their codes.", count=added)
        self.say(text)
        self.rack_count.setValue(0)
        return True

    def put_in_stock(self, material: str, thicknesses: list[float], length: float, width: float) -> int | None:
        """The rack's sheets of every thickness into the stock (saved at once); None if that failed."""
        count = self.rack_count.value()
        if not count or self.stock is None:
            return 0
        stock = self.stock
        try:
            for thickness in thicknesses:
                stock, _ = st.add_sheets(stock, material, thickness, length, width, count, self.rack_place.text())
            st.save(self.controller.settings.data_dir, stock)
        except (ValueError, FurnitureError, OSError) as exc:
            self.say(str(exc) or tr("The stock could not be saved."), False)
            return None
        self.stock = stock
        return count * len(thicknesses)

    def remove(self) -> bool:
        chosen = self.chosen()
        if not chosen:
            return False
        catalog = self.controller.catalog
        for (material, thickness), size in zip(chosen, self._chosen_sizes()):
            catalog = ss.remove(catalog, material, thickness, size)
        self.controller.set_catalog(catalog)
        self.fill([])
        self.new_board()
        self.say(tr("{count} boards taken out of your list.", count=len(chosen)))
        return True

    def reload_stock(self) -> None:
        try:
            self.stock = st.load(self.controller.settings.data_dir)
        except FurnitureError:
            return
        self.fill()
