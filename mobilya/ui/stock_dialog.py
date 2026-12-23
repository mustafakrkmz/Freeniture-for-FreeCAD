"""The board stock and material window (October 2026): what is on the rack, the materials, and what each part is cut
from.

"Stock" (simpler since December 2026): one search field for a material, a code or a barcode scanner; a tab per board
that has pieces (Suntalam, MDF Lam… — a matt or high-gloss decor lies with the MDF Lam it is, a board nobody knows
under "Other") and "All"; pieces alike are one row with their count, or every piece on its own row ("Each piece",
where material, thickness, size, place and note can be corrected). "Add boards" opens the box that enters whole sheets
(one code each) or an offcut. A chosen piece shows its board type (to change), its history, and its buttons: labels
with their barcode (PDF), scrapped or back on the rack, deleted. "This project": the plan of the open project cut from
the stock first (offcuts, then whole sheets), what is still to buy and the offcuts it will leave; "The job is cut"
takes the pieces out of the stock and brings the offcuts in with new codes. Every stock change is saved at once
(``services.stock``).

"Materials": the workshop's material library (``services.board_materials``): type, colour, the colour it is drawn in
(click the swatch), the maker's decor code, grain, and what the rack holds of it. A new type or colour is a new row.

"Materials of the parts": which part is cut from which material, for the selected cabinet or the whole project. Choose
parts (or "Select the same kind" / "Select the same material"), a material — each with what the stock holds of it in
the parts' thickness — and apply: one Undo step per cabinet; the thickness stays. A framed door takes its material as
one door. The sum below says how much of each material the parts take.
"""
from dataclasses import replace
from pathlib import Path
from typing import Any

from mobilya import i18n, units
from mobilya.domain.material_names import shown as material_label, typed as material_typed
from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.services import board_materials as bm
from mobilya.services import stock as st
from mobilya.services.board_materials import BoardMaterial
from mobilya.services.numbers import parse_amount
from mobilya.ui.edge_band_dialog import swatch
from mobilya.ui.fields import NoWheelCombo, NumberBox
from mobilya.ui.qt import (
    QAbstractItemView, QCheckBox, QColor, QColorDialog, QDialog, QDialogButtonBox, QFileDialog, QGridLayout, QGroupBox,
    QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton, QSpinBox, Qt,
    QTabBar, QTableWidget,
    QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget,
)

SHOWN = ("in", "used", "all")
PLAIN = "#e9e3d7"                       # the swatch of a material without a colour of its own
EDITABLE = {2: "material", 3: "thickness", 4: "length", 5: "width", 9: "place", 11: "note"}
ROLE = Qt.ItemDataRole.UserRole
OTHER = "?"                             # the tab of boards whose type nobody knows


def columns() -> list[str]:
    """Each piece on its own row."""
    return [tr("Code"), tr("Kind"), tr("Material"), tr("Thickness (mm)"), tr("Length (mm)"), tr("Width (mm)"),
            tr("m²"), tr("State"), tr("From"), tr("Place"), tr("Job"), tr("Note")]


def group_columns() -> list[str]:
    """Pieces alike on one row."""
    return [tr("Material"), tr("Thickness (mm)"), units.header(tr("Size (mm)")), tr("Kind"), tr("Count"), tr("Place")]


SIZE_ROLE = Qt.ItemDataRole.UserRole + 7      # the decor photo's size (mm) in its cell


def library_columns() -> list[str]:
    return [tr("Colour"), tr("Type"), tr("Colour name"), tr("Name"), tr("Decor code"), tr("Grain"), tr("In stock"),
            tr("Decor photo"), tr("Hatch")]


def kind_text(kind: str) -> str:
    return tr("Offcut") if kind == "offcut" else tr("Sheet")


def state_text(status: str) -> str:
    return {"in": tr("on the rack"), "used": tr("used"), "scrapped": tr("scrapped")}.get(status, status)


def action_text(action: str) -> str:
    return {"in": tr("into the stock"), "cut": tr("cut"), "offcut": tr("left over as an offcut"),
            "scrap": tr("scrapped"), "back": tr("back on the rack"), "edit": tr("corrected"),
            "delete": tr("deleted")}.get(action, action)


def codes_text(codes: tuple[str, ...]) -> str:
    return ", ".join(codes) if len(codes) <= 3 else f"{codes[0]} … {codes[-1]} ({len(codes)})"


def stock_note(stock: st.Stock, name: str, thicknesses: list[float]) -> tuple[str, bool]:
    """"in stock: 2 sheets, 1 offcut (12.60 m²)" or "not in stock", for these thicknesses."""
    held = [st.on_rack(stock, name, thickness) for thickness in thicknesses]
    sheets, offcuts, area = sum(h.sheets for h in held), sum(h.offcuts for h in held), sum(h.area for h in held)
    if sheets or offcuts:
        return tr("in stock: {sheets} sheets, {offcuts} offcuts ({area} m²)", sheets=sheets, offcuts=offcuts,
                  area=f"{area:.2f}"), True
    return tr("not in stock"), False


_CHOICES: dict = {}        # November 2026: the last few lists of ``material_choices`` by what they are made of


def material_choices(catalog: Any, stock: st.Stock, thicknesses: list[float], extra: tuple = ()
                     ) -> list[tuple[str, str, str, bool]]:
    """(name, colour, stock note, in stock) of every material — the library's, the catalogue's sheets', the stock's
    and ``extra`` — those in stock in these thicknesses first, then by type and name.

    November 2026: one list is asked for several times per refresh (the form, "This part", the material rows), each
    walking a thousand names: it is kept by the names, the workshop's materials, the stock and the language."""
    from mobilya.i18n import language
    key = (tuple(catalog.material_names()), tuple(map(id, catalog.board_materials)), tuple(stock.items),
           tuple(thicknesses), tuple(extra), language())
    found = _CHOICES.get(key)
    if found is None:
        found = _material_choices(catalog, stock, thicknesses, extra)
        if len(_CHOICES) >= 16:
            del _CHOICES[next(iter(_CHOICES))]
        _CHOICES[key] = found
    return list(found)


def _material_choices(catalog: Any, stock: st.Stock, thicknesses: list[float], extra: tuple
                      ) -> list[tuple[str, str, str, bool]]:
    names = {" ".join(n.split()).casefold(): n for n in [*catalog.material_names(), *extra,
                                                          *(item.material for item in stock.on_rack())] if n}
    rows = []
    for name in names.values():
        entry = catalog.board_material(name)
        note, held = stock_note(stock, name, thicknesses) if thicknesses else ("", False)
        rows.append((entry.type.casefold(), name, entry.hex or PLAIN, note, held))
    rows.sort(key=lambda r: (not r[4], r[0], r[1].casefold()))
    return [(name, colour, note, held) for _, name, colour, note, held in rows]


class StockDialog(QDialog):
    def __init__(self, controller: Any, parent: QWidget | None = None):
        super().__init__(parent)
        self.controller = controller
        self.setWindowTitle(tr("Board stock and materials"))
        self.resize(1220, 760)
        self.cut: st.StockPlan | None = None
        self.new_codes: list[str] = []
        self._targets: dict[tuple[str, str], dict] = {}
        self._library_dirty = False
        try:
            self.stock = st.load(controller.settings.data_dir)
            self.readable = True
        except FurnitureError as exc:
            self.stock, self.readable = st.Stock(), False
            self._failed = str(exc)
        outer = QVBoxLayout(self)
        self.tabs = QTabWidget()
        outer.addWidget(self.tabs, 1)
        self.tabs.addTab(self._stock_page(), tr("Stock"))
        self.tabs.addTab(self._library_page(), tr("Materials"))
        self.tabs.addTab(self._materials_page(), tr("Materials of the parts"))
        self.status = QLabel("")
        self.status.setWordWrap(True)
        outer.addWidget(self.status)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.button(QDialogButtonBox.StandardButton.Close).setText(tr("Close"))
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)
        self.fill_library()
        self.fill_types()
        self.fill()
        self.refresh_project()
        self.refresh_parts()
        if not self.readable:
            self.say(self._failed, False)
            for widget in (self.add_button, self.cut_button, self.scrap_button, self.back_button, self.delete_button,
                           self.board_type):
                widget.setEnabled(False)

    @property
    def catalog(self) -> Any:
        return self.controller.catalog

    def say(self, text: str, ok: bool = True) -> None:
        self.status.setText(("" if ok else "⚠ ") + text)

    # ================================================================== the stock
    def _stock_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addLayout(self._find_row())
        self.type_bar = QTabBar()
        self.type_bar.setExpanding(False)
        self.type_bar.setDrawBase(False)
        self.type_bar.currentChanged.connect(lambda _: self.fill())
        types = QHBoxLayout()
        types.addWidget(self.type_bar)
        types.addStretch()
        layout.addLayout(types)
        row = QHBoxLayout()
        layout.addLayout(row, 1)
        left = QVBoxLayout()
        self.add_box = self._add_box()
        self.add_box.setVisible(False)
        left.addWidget(self.add_box)
        left.addWidget(self._table(), 1)
        left.addLayout(self._piece_buttons())
        row.addLayout(left, 7)
        right = QVBoxLayout()
        right.addWidget(self._project_box())
        right.addWidget(self._details_box(), 1)
        right.addStretch()
        row.addLayout(right, 4)
        return page

    def _find_row(self) -> QHBoxLayout:
        row = QHBoxLayout()
        self.open_add_button = QPushButton(tr("＋ Add boards"))
        self.open_add_button.setObjectName("primary")
        self.open_add_button.setCheckable(True)
        self.open_add_button.setToolTip(tr("Whole sheets you bought or an offcut you have, into the stock"))
        self.open_add_button.toggled.connect(lambda on: self.add_box.setVisible(on))
        row.addWidget(self.open_add_button)
        self.find_input = QLineEdit()
        self.find_input.setObjectName("search")
        self.find_input.setClearButtonEnabled(True)
        self.find_input.setPlaceholderText(tr("Search a material, or scan a label / type a code (ST000012, or 12) and "
                                              "press Enter"))
        self.find_input.returnPressed.connect(self.find)
        self.find_input.textChanged.connect(lambda _: self.fill())
        row.addWidget(self.find_input, 1)
        self.shown = NoWheelCombo()
        for value, text in zip(SHOWN, (tr("On the rack"), tr("Used and scrapped"), tr("All"))):
            self.shown.addItem(text, value)
        self.shown.currentIndexChanged.connect(lambda _: self._shown_changed())
        row.addWidget(self.shown)
        self.each = QCheckBox(tr("Each piece"))
        self.each.setToolTip(tr("Every piece on its own row with its code (to correct it); otherwise pieces alike are "
                                "one row with their count"))
        self.each.toggled.connect(lambda _: self.fill())
        row.addWidget(self.each)
        return row

    def _shown_changed(self) -> None:
        self.fill_types()
        self.fill()

    def _table(self) -> QTableWidget:
        self.table = QTableWidget(0, 0)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.itemSelectionChanged.connect(self.show_details)
        self.table.itemChanged.connect(self._edited)
        return self.table

    def _piece_buttons(self) -> QHBoxLayout:
        row = QHBoxLayout()
        self.labels_button = QPushButton(tr("Labels (PDF)…"))
        self.labels_button.setToolTip(tr("A label with the barcode for every chosen piece"))
        self.labels_button.clicked.connect(lambda: self.export_labels())
        self.scrap_button = QPushButton(tr("Scrapped"))
        self.scrap_button.setToolTip(tr("Damaged or thrown away: out of the stock, kept in the history"))
        self.scrap_button.clicked.connect(self.scrap)
        self.back_button = QPushButton(tr("Back on the rack"))
        self.back_button.setToolTip(tr("A piece taken out by mistake (used or scrapped) is in the stock again"))
        self.back_button.clicked.connect(self.put_back)
        self.delete_button = QPushButton(tr("Delete"))
        self.delete_button.setToolTip(tr("An entry made by mistake: gone from the list (the history says so)"))
        self.delete_button.clicked.connect(self.delete)
        for button in (self.labels_button, self.scrap_button, self.back_button, self.delete_button):
            button.setEnabled(False)            # until a piece is chosen
            row.addWidget(button)
        self.back_button.setVisible(False)
        row.addStretch()
        return row

    def _add_box(self) -> QGroupBox:
        box = QGroupBox(tr("Add to the stock"))
        grid = QGridLayout(box)
        self.add_kind = NoWheelCombo()
        self.add_kind.addItem(tr("Whole sheets"), "sheet")
        self.add_kind.addItem(tr("An offcut"), "offcut")
        self.add_kind.currentIndexChanged.connect(lambda _: self._kind_changed())
        self.add_type = NoWheelCombo()          # December 2026: chosen, not typed (a slip made a board type)
        self.add_type.currentTextChanged.connect(lambda _: self._type_changed())
        self.forget_button = QPushButton("✕")
        self.forget_button.setFixedWidth(28)
        self.forget_button.setToolTip(tr("Take this board type of your own out of the lists"))
        self.forget_button.clicked.connect(self.forget_type)
        self.forget_button.setVisible(False)
        self.add_colour = NoWheelCombo()
        self.add_colour.setEditable(True)
        self.add_colour.currentTextChanged.connect(lambda _: self._sheet_size())
        self.add_thickness = NumberBox(1, 100, 1, 1, " mm")
        self.add_thickness.setValue(18)
        self.add_thickness.valueChanged.connect(lambda _: self._sheet_size())
        self.add_size = NoWheelCombo()
        self.add_size.setToolTip(tr("The standard sheet sizes and those of your boards: one click fills length and "
                                    "width"))
        self.add_size.activated.connect(lambda _: self._size_chosen())
        self.add_length = NumberBox(1, 10000, 10, 1, " mm")
        self.add_width = NumberBox(1, 10000, 10, 1, " mm")
        for box_ in (self.add_length, self.add_width):
            box_.valueChanged.connect(lambda _: self._show_size())
        for box_, width in ((self.add_thickness, 80), (self.add_length, 100), (self.add_width, 100)):
            box_.setMinimumWidth(width)
        self.add_count = QSpinBox()
        self.add_count.setRange(1, 500)
        self.add_place = QLineEdit()
        self.add_place.setPlaceholderText(tr("e.g. Rack A"))
        self.add_button = QPushButton(tr("＋ Add"))
        self.add_button.setObjectName("primary")
        self.add_button.clicked.connect(self.add)
        self.add_place.setMinimumWidth(90)
        kind = QWidget()
        kind_row = QHBoxLayout(kind)
        kind_row.setContentsMargins(0, 0, 0, 0)
        kind_row.addWidget(self.add_type, 1)
        kind_row.addWidget(self.forget_button)
        self.own_size = QWidget()               # length × width: only for a size of one's own
        size_row = QHBoxLayout(self.own_size)
        size_row.setContentsMargins(0, 0, 0, 0)
        for widget in (self.add_length, QLabel("×"), self.add_width):
            size_row.addWidget(widget)
        first = ((tr("What"), self.add_kind), (tr("Board type"), kind), (tr("Colour"), self.add_colour),
                 (tr("Thickness"), self.add_thickness))
        second = ((tr("Size (length along the grain × width)"), self.add_size), (tr("How many"), self.add_count),
                  (tr("Place (optional)"), self.add_place))
        for column, (text, widget) in enumerate(first):
            grid.addWidget(QLabel(text), 0, column)
            grid.addWidget(widget, 1, column)
        for column, (text, widget) in zip((0, 2, 3), second):
            grid.addWidget(QLabel(text), 2, column)
            grid.addWidget(widget, 3, column)
        grid.addWidget(self.own_size, 3, 1)
        grid.addWidget(self.add_button, 4, 3)
        return box

    def _details_box(self) -> QGroupBox:
        box = QGroupBox(tr("The chosen piece"))
        layout = QVBoxLayout(box)
        self.details = QLabel(tr("Choose a piece, or scan its label."))
        self.details.setWordWrap(True)
        self.details.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.details)
        kind = QHBoxLayout()
        self.board_label = QLabel(tr("Board type"))
        self.board_type = NoWheelCombo()
        self.board_type.setToolTip(tr("Which board this material is: it lies under this tab of the stock"))
        self.board_type.activated.connect(lambda _: self.set_board_type(self.board_type.currentData()))
        kind.addWidget(self.board_label)
        kind.addWidget(self.board_type, 1)
        layout.addLayout(kind)
        self.history = QListWidget()
        layout.addWidget(self.history, 1)
        self.details_box = box
        return box

    def _project_box(self) -> QGroupBox:
        box = QGroupBox(tr("This project"))
        layout = QVBoxLayout(box)
        self.min_length = NumberBox(10, 5000, 10, 0, " mm")
        self.min_length.setValue(self.stock.min_length)
        self.min_width = NumberBox(10, 5000, 10, 0, " mm")
        self.min_width.setValue(self.stock.min_width)
        for box_ in (self.min_length, self.min_width):
            box_.valueChanged.connect(lambda _: self._min_changed())
        self.project_text = QLabel("")
        self.project_text.setWordWrap(True)
        self.project_text.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.project_text)
        self.cut_button = QPushButton(tr("The job is cut: update the stock"))
        self.cut_button.setObjectName("primary")
        self.cut_button.setToolTip(tr("The stock pieces of the plan leave the stock; its offcuts come in with new "
                                      "codes"))
        self.cut_button.clicked.connect(self.record_cut)
        layout.addWidget(self.cut_button)
        self.new_labels_button = QPushButton(tr("Labels of the new offcuts…"))
        self.new_labels_button.clicked.connect(lambda: self.export_labels(self.new_codes))
        self.new_labels_button.setVisible(False)
        layout.addWidget(self.new_labels_button)
        self.limit_button = QPushButton()
        self.limit_button.setObjectName("link")
        self.limit_button.setCheckable(True)
        self.limit_button.setToolTip(tr("A rest smaller than this is waste and does not come into the stock"))
        self.limit_box = QWidget()
        sizes = QHBoxLayout(self.limit_box)
        sizes.setContentsMargins(0, 0, 0, 0)
        for widget in (self.min_length, QLabel("×"), self.min_width):
            sizes.addWidget(widget)
        sizes.addStretch()
        self.limit_box.setVisible(False)
        self.limit_button.toggled.connect(self.limit_box.setVisible)
        layout.addWidget(self.limit_button, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(self.limit_box)
        self._show_limit()
        return box

    def _show_limit(self) -> None:
        self.limit_button.setText(tr("Offcuts are kept from {size}…", size=units.sizes(
            (self.min_length.value(), self.min_width.value()), " × ")))

    # ------------------------------------------------------------------ types and the add box
    def _materials(self) -> list[BoardMaterial]:
        """The library as the Materials tab shows it (saved or not)."""
        try:
            return self.library()
        except FurnitureError:
            return list(self.catalog.board_materials)

    def board(self, name: str, materials: list[BoardMaterial] | None = None) -> str:
        """The board a material name is (its tab): its type, a decor's own type as the board it is, else OTHER."""
        materials = self._materials() if materials is None else materials
        name = " ".join(str(name).split())
        kind = bm.type_of(materials, name)
        if kind == name and bm.find(materials, name) is None:
            kind = self.catalog.board_material(name).type           # a decor colour of the shipped list
        kind = bm.board_of(kind)
        known = {k.casefold(): k for k in (*bm.BOARD_TYPES, *(m.type for m in materials))}
        return known.get(kind.casefold(), OTHER)

    def _own_types(self) -> list[str]:
        """The board types of the workshop's own list that are none of the usual boards."""
        usual = {kind.casefold() for kind in bm.BOARD_TYPES}
        found = dict.fromkeys(bm.board_of(m.type) for m in self._materials())
        return [kind for kind in found if kind.casefold() not in usual]

    def fill_types(self) -> None:
        """A tab per board that has pieces in the list, and "All"; the add box's boards."""
        materials = self._materials()
        shown = self.shown.currentData()
        counts: dict[str, int] = {}
        for item in self.stock.items:
            if shown == "all" or (shown == "in") == (item.status == "in"):
                kind = self.board(item.material, materials)
                counts[kind] = counts.get(kind, 0) + 1
        kinds = [*bm.BOARD_TYPES, *self._own_types()]
        current = self.type_bar.tabData(self.type_bar.currentIndex()) if self.type_bar.count() else ""
        self.type_bar.blockSignals(True)
        while self.type_bar.count():
            self.type_bar.removeTab(0)
        self.type_bar.addTab(tr("All"))
        self.type_bar.setTabData(0, "")
        for kind in [k for k in (*kinds, OTHER) if k in counts]:
            text = tr("Other") if kind == OTHER else material_label(kind)
            index = self.type_bar.addTab(f"{text} ({counts[kind]})")
            self.type_bar.setTabData(index, kind)
        found = next((i for i in range(self.type_bar.count()) if self.type_bar.tabData(i) == current), 0)
        self.type_bar.setCurrentIndex(found)
        self.type_bar.blockSignals(False)
        chosen = self.add_type.currentData()
        self.add_type.blockSignals(True)
        self.add_type.clear()
        for kind in kinds:
            self.add_type.addItem(material_label(kind), kind)
        self.add_type.setCurrentIndex(max(0, self.add_type.findData(chosen)))
        self.add_type.blockSignals(False)
        self._type_changed()

    def forget_type(self) -> None:
        """A board type of one's own (a slip of the keyboard) out of the material list, with its materials."""
        from mobilya.ui.fields import ask
        kind = self.add_type.currentData()
        if kind not in self._own_types():
            return
        gone = [m for m in self._materials() if bm.board_of(m.type).casefold() == kind.casefold()]
        if ask(self, tr("Board type"), tr("Take {type} out of the lists, with its {count} materials? Pieces of it in "
                                          "the stock stay, under Other.", type=kind, count=len(gone)), True):
            self.remove_type(kind)

    def remove_type(self, kind: str) -> bool:
        kept = [m for m in self._materials() if bm.board_of(m.type).casefold() != kind.casefold()]
        if not self.save_library(kept, quiet=True):
            return False
        self.say(tr("{type} is out of the lists.", type=kind))
        return True

    def set_board_type(self, kind: str) -> bool:
        """The material of the chosen pieces is this board from now on (kept in the material list)."""
        items = [self.stock.item(code) for code in self.selected()]
        names = list(dict.fromkeys(item.material for item in items if item is not None))
        if not names or not kind or kind == OTHER:
            return False
        codes, materials = self.selected(), self._materials()
        for name in names:
            entry = bm.find(materials, name)
            if entry is None:
                known = self.catalog.board_material(name)
                colour = known.colour or (name if known.type == name else "")
                materials = [*materials, replace(known, name=name, type=kind, colour=colour)]
            else:
                materials = [replace(m, type=kind) if m is entry else m for m in materials]
        if not self.save_library(materials, quiet=True):
            return False
        self.type_bar.setCurrentIndex(next((i for i in range(self.type_bar.count())
                                            if self.type_bar.tabData(i) == kind), 0))
        self.fill(codes)
        self.say(tr("{material} lies under {type} now.", material=", ".join(map(material_label, names)),
                    type=material_label(kind)))
        return True

    def _type_changed(self) -> None:
        """The colours of the chosen board: the library's, then the decors of it in the stock and in the project."""
        kind = self.add_type.currentData() or ""
        self.forget_button.setVisible(kind in self._own_types())
        materials = self._materials()
        chosen = self.add_colour.currentText()
        self.add_colour.blockSignals(True)
        self.add_colour.clear()
        listed = set()
        for material in materials:
            if bm.board_of(material.type).casefold() == kind.casefold():
                plain = material.type.casefold() == kind.casefold()
                self.add_colour.addItem(swatch(material.hex or PLAIN), material_label(
                    material.colour if plain else material.name), material.name)
                listed.add(material.name.casefold())
        for name in dict.fromkeys([i.material for i in self.stock.items] + [row.material for row in self._rows()]):
            if name.casefold() not in listed and name.casefold() != kind.casefold() \
                    and self.board(name, materials) == kind:
                self.add_colour.addItem(swatch(self.catalog.board_material(name).hex or PLAIN), material_label(name), name)
        index = self.add_colour.findText(chosen)
        self.add_colour.setCurrentIndex(index if index >= 0 else 0)
        self.add_colour.blockSignals(False)
        self._sheet_size()

    def add_material_name(self) -> str:
        """The material the add box makes: the one chosen in the list, else "Type Colour"."""
        kind = self.add_type.currentData() or ""
        text = self.add_colour.currentText().strip()
        index = self.add_colour.findText(text)
        if text and index >= 0 and self.add_colour.itemData(index):
            return self.add_colour.itemData(index)
        colour = material_typed(text)
        entry = next((m for m in self._materials() if m.type.casefold() == kind.casefold()
                      and m.colour.casefold() == colour.casefold()), None)
        return entry.name if entry is not None else bm.default_name(kind, colour)

    def _kind_changed(self) -> None:
        sheets = self.add_kind.currentData() == "sheet"
        self.add_count.setEnabled(sheets)
        if not sheets:
            self.add_count.setValue(1)
        self._sheet_size()
        self._show_size()

    def _sheet_size(self) -> None:
        """Whole sheets start from the catalogue's sheet size of that board."""
        if not hasattr(self, "add_kind") or self.add_kind.currentData() != "sheet":
            return
        sheet = self.catalog.sheet_for(self.add_material_name(), self.add_thickness.value())
        self.add_length.setValue(sheet.length)
        self.add_width.setValue(sheet.width)
        self._show_size()
        self.own_size.setVisible(self.add_size.currentData() is None)

    def _fill_sizes(self) -> None:
        from mobilya import units
        from mobilya.services import sheet_sizes as ss
        self.add_size.blockSignals(True)
        self.add_size.clear()
        self.add_size.addItem(tr("Another size…"), None)
        for size in ss.size_choices(self.catalog):
            self.add_size.addItem(units.sizes((size.length, size.width), " × "), size.key)
            self.add_size.setItemData(self.add_size.count() - 1, tr(size.note), Qt.ItemDataRole.ToolTipRole)
        self.add_size.blockSignals(False)

    def _size_chosen(self) -> None:
        key = self.add_size.currentData()
        if key:
            self.add_length.setValue(key[0])
            self.add_width.setValue(key[1])
        self.own_size.setVisible(not key)
        if not key:
            self.add_length.setFocus()

    def _show_size(self) -> None:
        """The size list on the typed size (either way round), else on "Typed"."""
        from mobilya.services import sheet_sizes as ss
        if not self.add_size.count():
            self._fill_sizes()
        typed = (self.add_length.value(), self.add_width.value())
        found = next((i for i in range(1, self.add_size.count()) if ss.same(self.add_size.itemData(i), typed)), 0)
        self.add_size.setCurrentIndex(found)
        if not found or self.add_kind.currentData() == "offcut":
            self.own_size.setVisible(True)

    # ------------------------------------------------------------------ the list
    def _items(self) -> list[st.StockItem]:
        shown = self.shown.currentData()
        kind = self.type_bar.tabData(self.type_bar.currentIndex()) if self.type_bar.count() else ""
        text = self.find_input.text().strip().casefold()
        materials = self._materials()
        items = [item for item in self.stock.items if shown == "all" or (shown == "in") == (item.status == "in")]
        if kind:
            items = [item for item in items if self.board(item.material, materials) == kind]
        coded = st.find(self.stock, text) if text else None
        return [item for item in items
                if not text or item is coded or text in item.material.casefold() or text in item.code.casefold()
                or text in material_label(item.material).casefold() or text in item.place.casefold()]

    def _cell(self, text: str, data: Any, editable: bool = False, number: bool = False) -> QTableWidgetItem:
        cell = QTableWidgetItem(text)
        cell.setData(ROLE, data)
        if not editable:
            cell.setFlags(cell.flags() & ~Qt.ItemFlag.ItemIsEditable)
        if number:
            cell.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        return cell

    def _material_cell(self, name: str, data: Any, editable: bool = False) -> QTableWidgetItem:
        cell = self._cell(material_label(name), data, editable)    # December 2026: in the interface's language
        cell.setIcon(swatch(self.catalog.board_material(name).hex or PLAIN, 14))
        return cell

    def fill(self, select: list[str] | None = None) -> None:
        if not hasattr(self, "type_bar"):
            return
        chosen = set(select if select is not None else self.selected())
        items = self._items()
        self.table.blockSignals(True)
        self.table.clearContents()
        if self.each.isChecked():
            self.table.setColumnCount(len(columns()))
            self.table.setHorizontalHeaderLabels(columns())
            self.table.setRowCount(len(items))
            rows = []
            for row, item in enumerate(items):
                codes = [item.code]
                values = (item.code, kind_text(item.kind), item.material, i18n.number(item.thickness),
                          i18n.number(item.length), i18n.number(item.width), f"{item.area:.2f}",
                          state_text(item.status), item.source, item.place, item.job, item.note)
                for column, value in enumerate(values):
                    cell = self._material_cell(value, codes, True) if column == 2 else \
                        self._cell(value, codes, column in EDITABLE, column in (3, 4, 5, 6))
                    self.table.setItem(row, column, cell)
                rows.append(codes)
            stretch = 11
        else:
            found = st.groups(items)
            self.table.setColumnCount(len(group_columns()))
            self.table.setHorizontalHeaderLabels(group_columns())
            self.table.setRowCount(len(found))
            rows = []
            for row, group in enumerate(found):
                codes = list(group.codes)
                kind = kind_text(group.kind) + ("" if group.status == "in" else f" · {state_text(group.status)}")
                values = (group.material, i18n.number(group.thickness), units.sizes((group.length, group.width), " × "),
                          kind, str(group.count), ", ".join(group.places))
                for column, value in enumerate(values):
                    cell = self._material_cell(value, codes) if column == 0 else \
                        self._cell(value, codes, number=column in (1, 4))
                    self.table.setItem(row, column, cell)
                rows.append(codes)
            stretch = 0
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(stretch, QHeaderView.ResizeMode.Stretch)
        self.table.blockSignals(False)
        self.table.clearSelection()
        mode = self.table.selectionMode()
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.MultiSelection)
        for row, codes in enumerate(rows):
            if chosen & set(codes):
                self.table.selectRow(row)
        self.table.setSelectionMode(mode)
        on_rack = self.stock.on_rack()
        self.table.setToolTip(tr("{count} pieces on the rack, {area} m²", count=len(on_rack),
                                 area=f"{sum(i.area for i in on_rack):.2f}"))
        self.show_details()

    def selected(self) -> list[str]:
        """The codes of the chosen rows (every piece of a row of pieces alike)."""
        if not hasattr(self, "table") or self.table.selectionModel() is None:
            return []
        rows = sorted({index.row() for index in self.table.selectionModel().selectedRows()})
        return [code for row in rows if self.table.item(row, 0) for code in self.table.item(row, 0).data(ROLE)]

    def _show_board(self, codes: list[str]) -> None:
        """The chosen pieces' board type, and what can be done with them."""
        self.details_box.setVisible(bool(codes))
        for button in (self.labels_button, self.scrap_button, self.back_button, self.delete_button):
            button.setEnabled(bool(codes) and (self.readable or button is self.labels_button))
        states = {self.stock.item(code).status == "in" for code in codes}
        self.back_button.setVisible(False in states)
        self.scrap_button.setVisible(False not in states)
        kinds = {self.board(self.stock.item(code).material) for code in codes}
        self.board_type.clear()
        for kind in [*bm.BOARD_TYPES, *self._own_types()]:
            self.board_type.addItem(material_label(kind), kind)
        if len(kinds) != 1 or OTHER in kinds:
            self.board_type.insertItem(0, tr("Choose…"), OTHER)
            self.board_type.setCurrentIndex(0)
        else:
            self.board_type.setCurrentIndex(self.board_type.findData(next(iter(kinds))))

    def show_details(self) -> None:
        codes = self.selected()
        self._show_board(codes)
        self.history.clear()
        if len(codes) != 1:
            items = [self.stock.item(code) for code in codes]
            self.details.setText(tr("{count} pieces chosen.", count=len(codes)) + "\n" + "\n".join(
                f"{i.code} · {i.place}" if i.place else i.code for i in items[:30]) if codes
                else tr("Choose a piece, or scan its label."))
            return
        item = self.stock.item(codes[0])
        lines = [f"{item.code} · {kind_text(item.kind)} · {state_text(item.status)}",
                 f"{material_label(item.material)} {i18n.number(item.thickness)} mm · {i18n.number(item.length)} × "
                 f"{i18n.number(item.width)} mm ({item.area:.2f} m²)"]
        if item.place:
            lines.append(tr("Place: {place}", place=item.place))
        if item.source:
            parent = self.stock.item(item.source)
            lines.append(tr("Cut from {code}", code=item.source) + (f" ({parent.job})" if parent and parent.job else ""))
        if item.job:
            lines.append(tr("Job: {job}", job=item.job))
        children = self.stock.children(item.code)
        if children:
            lines.append(tr("Its offcuts: {codes}", codes=", ".join(
                f"{child.code} {i18n.number(child.length)}×{i18n.number(child.width)} ({state_text(child.status)})"
                for child in children)))
        self.details.setText("\n".join(lines))
        for line in self.stock.history(item.code):
            text = f"{line.day}  {action_text(line.action)}"
            if line.job:
                text += f" · {line.job}"
            if line.note:
                text += f" · {line.note}"
            self.history.addItem(text)

    def find(self) -> None:
        """A scanned or typed code: the piece selected on its own row (also when it is no longer on the rack)."""
        text = self.find_input.text()
        item = st.find(self.stock, text)
        self.find_input.selectAll()
        if item is None and self.table.rowCount():
            return                              # a word: the list shows what it finds
        if item is None:
            self.say(tr("No piece with the code {code}.", code=text.strip()), False)
            return
        self.each.blockSignals(True)
        self.each.setChecked(True)
        self.each.blockSignals(False)
        if item.status != "in" and self.shown.currentData() == "in":
            self.shown.blockSignals(True)
            self.shown.setCurrentIndex(self.shown.findData("all"))
            self.shown.blockSignals(False)
        self.type_bar.blockSignals(True)
        self.fill_types()
        self.type_bar.blockSignals(True)
        self.type_bar.setCurrentIndex(0)
        self.type_bar.blockSignals(False)
        self.fill([item.code])
        self.say(tr("{code}: {kind} {material}, {state}.", code=item.code, kind=kind_text(item.kind),
                    material=item.material, state=state_text(item.status)))

    # ------------------------------------------------------------------ changes
    def _keep(self, stock: st.Stock, text: str, select: list[str] | None = None) -> bool:
        """A changed stock, saved at once; False (and nothing changed) when it cannot be written."""
        try:
            st.save(self.controller.settings.data_dir, stock)
        except OSError as exc:
            self.say(tr("The stock could not be saved: {problem}", problem=str(exc)), False)
            return False
        self.stock = stock
        self.fill_types()
        self.fill(select)
        self.refresh_project()
        self.say(text)
        refresh = getattr(self.controller, "stock_changed", None)
        if callable(refresh):
            refresh()
        self._show_materials()
        self.fill_library_counts()
        return True

    def _edited(self, cell: QTableWidgetItem) -> None:
        key = EDITABLE.get(cell.column()) if self.each.isChecked() else None
        if key is None:
            return
        (code,) = cell.data(ROLE)
        try:
            value: Any = cell.text()
            if key in ("thickness", "length", "width"):
                value = parse_amount(value)
            elif key == "material":
                value = material_typed(value.strip())
            stock = st.edit(self.stock, code, **{key: value})
        except ValueError as exc:
            self.say(str(exc), False)
            self.fill([code])
            return
        self._keep(stock, tr("{code} corrected.", code=code), [code])

    def add(self) -> None:
        kind = self.add_type.currentData()
        colour = material_typed(self.add_colour.currentText().strip())
        material = self.add_material_name()
        values = (material, self.add_thickness.value(), self.add_length.value(), self.add_width.value())
        try:
            if self.add_kind.currentData() == "sheet":
                stock, codes = st.add_sheets(self.stock, *values, self.add_count.value(), self.add_place.text())
            else:
                stock, code = st.add_offcut(self.stock, *values, place=self.add_place.text())
                codes = [code]
        except ValueError as exc:
            self.say(str(exc), False)
            return
        defined = ""
        if bm.find(self._materials(), material) is None:      # a new type or colour: into the library too
            entry = self.catalog.board_material(material)       # a shipped decor colour keeps its look
            if entry.type.casefold() != kind.casefold() or not entry.hex:
                entry = BoardMaterial(material, kind, colour)
            if material not in {self.add_colour.itemData(i) for i in range(self.add_colour.count())} \
                    and self.save_library(self._materials() + [entry], quiet=True) and not entry.hex:
                defined = " " + tr("{material} is a new material: give it its colour on the Materials tab.",
                                   material=material)
        self.find_input.clear()
        self.shown.setCurrentIndex(self.shown.findData("in"))
        if self._keep(stock, tr("{count} pieces added: {codes}. Print their labels with the barcode.",
                                count=len(codes), codes=", ".join(codes)) + defined, codes):
            self.new_codes = codes

    def _change(self, function: Any, text: Any) -> None:
        codes = self.selected()
        if not codes:
            self.say(tr("Choose one or more pieces first."), False)
            return
        try:
            stock = function(self.stock, codes)
        except ValueError as exc:
            self.say(str(exc), False)
            return
        self._keep(stock, text(codes_text(tuple(codes))), codes)

    def scrap(self) -> None:
        self._change(st.scrap, lambda codes: tr("Scrapped: {codes}.", codes=codes))

    def put_back(self) -> None:
        self._change(st.back, lambda codes: tr("Back on the rack: {codes}.", codes=codes))

    def delete(self) -> None:
        from mobilya.ui.fields import ask
        codes = self.selected()
        if len(codes) > 1 and not ask(self, tr("Delete"), tr("Delete these {count} pieces from the stock?",
                                                             count=len(codes)), True):
            return
        self._change(st.delete, lambda codes: tr("Deleted: {codes}.", codes=codes))

    def _min_changed(self) -> None:
        self._show_limit()
        stock = replace(self.stock, min_length=self.min_length.value(), min_width=self.min_width.value())
        if stock != self.stock:
            self._keep(stock, tr("Rests from {length} × {width} mm are kept as offcuts.",
                                 length=i18n.number(stock.min_length), width=i18n.number(stock.min_width)))

    # ------------------------------------------------------------------ labels
    def export_labels(self, codes: list[str] | None = None) -> None:
        codes = codes if codes else self.selected()
        items = [self.stock.item(code) for code in codes if self.stock.item(code) is not None]
        if not items:
            self.say(tr("Choose one or more pieces first."), False)
            return
        path = self.controller._save_name(tr("Labels PDF"), tr("stock_labels"), ".pdf", "PDF (*.pdf)")
        if path:
            self.write_labels(items, path)

    def write_labels(self, items: list, path: Any) -> str:
        from mobilya.ui.labels_pdf import write_labels_pdf
        production = getattr(self.controller, "production", None)
        try:
            from mobilya.services.labels import LabelOptions
            options = production.label_options() if production is not None else LabelOptions()
            result = write_labels_pdf(st.labels(items), path.with_suffix(".pdf").resolve(), options, tr("Board stock"))
        except (FurnitureError, ValueError, OSError) as exc:
            self.say(str(exc), False)
            return ""
        self.say(tr("Labels saved: {result}", result=result))
        return result

    # ------------------------------------------------------------------ this project
    def _rows(self) -> list:
        analysis = getattr(self.controller, "analysis", None)
        return list(analysis.rows) if analysis is not None else []

    def _job(self) -> str:
        return (getattr(self.controller, "project", None) or {}).get("label") or tr("Furniture project")

    def refresh_project(self) -> None:
        rows = self._rows()
        if not rows:
            self.cut = None
            self.project_text.setText(tr("The project has no parts to cut yet."))
            self.cut_button.setEnabled(False)
            return
        planned = getattr(self.controller, "stock_plan", None)          # as the Sheet plan tab cuts it
        self.cut = planned(rows, self.stock) if callable(planned) else st.plan(rows, self.catalog, self.stock)
        self.project_text.setText(plan_text(self.cut))
        self.cut_button.setEnabled(self.readable)

    def record_cut(self) -> None:
        if self.cut is None:
            return
        try:
            stock, codes = st.record(self.stock, self.cut, self._job())
        except ValueError as exc:
            self.say(str(exc), False)
            self.refresh_project()
            return
        used = list(self.cut.used)
        self.find_input.clear()
        if self._keep(stock, tr("The stock is updated: {used} pieces used, {count} offcuts in ({codes}).",
                                used=len(used), count=len(codes), codes=", ".join(codes) or "—"), codes):
            self.new_codes = codes
            self.new_labels_button.setVisible(bool(codes))

    # ================================================================== the material library
    def _library_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        hint = QLabel(tr("Your materials by type and colour. Click a swatch to choose the colour the 3D model shows it "
                         "in; a material without a colour keeps the model's part colours. Parts and stock pieces name "
                         "their material by its name: renaming one does not rename it on the parts."))
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.library_table = QTableWidget(0, len(library_columns()))
        self.library_table.setHorizontalHeaderLabels(library_columns())
        self.library_table.verticalHeader().setVisible(False)
        self.library_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.library_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.library_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.library_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.library_table.cellClicked.connect(self._library_clicked)
        self.library_table.itemChanged.connect(self._library_edited)
        layout.addWidget(self.library_table, 1)
        row = QHBoxLayout()
        self.new_material_button = QPushButton(tr("＋ New material"))
        self.new_material_button.clicked.connect(self.new_material)
        self.remove_material_button = QPushButton(tr("Remove"))
        self.remove_material_button.clicked.connect(self.remove_material)
        self.save_library_button = QPushButton(tr("Save the materials"))
        self.save_library_button.setObjectName("primary")
        self.save_library_button.setToolTip(tr("Keep the materials; the stock, the parts and the 3D colours use them "
                                               "at once"))
        self.save_library_button.clicked.connect(lambda: self.save_library())
        self.photo_button = QPushButton(tr("Decor photo…"))
        self.photo_button.setToolTip(tr("The maker's photo of the decor (a swatch from their website): the render lays "
                                        "it on the boards at its real size — the most lifelike look"))
        self.photo_button.clicked.connect(self.choose_photo)
        self.no_photo_button = QPushButton(tr("Remove the photo"))
        self.no_photo_button.clicked.connect(self.remove_photo)
        row.addWidget(self.new_material_button)
        row.addWidget(self.remove_material_button)
        row.addWidget(self.photo_button)
        row.addWidget(self.no_photo_button)
        self.hatch_button = QPushButton(tr("Hatch file (.pat)…"))
        self.hatch_button.setToolTip(tr("Bring in an AutoCAD hatch file (.pat): its "
                                        "patterns can then be chosen in the Hatch column"))
        self.hatch_button.clicked.connect(self.import_hatches)
        row.addWidget(self.hatch_button)
        row.addStretch()
        row.addWidget(self.save_library_button)
        layout.addLayout(row)
        return page

    def fill_library(self, materials: list[BoardMaterial] | None = None) -> None:
        materials = list(self.catalog.board_materials if materials is None else materials)
        table = self.library_table
        table.blockSignals(True)
        table.setRowCount(len(materials))
        for row, material in enumerate(materials):
            colour = QTableWidgetItem(swatch(material.hex or PLAIN, 18), "")
            colour.setData(ROLE, material.hex)
            colour.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            colour.setToolTip(tr("Click to choose the colour"))
            table.setItem(row, 0, colour)
            for column, value in ((1, material.type), (2, material.colour), (3, material.name), (4, material.code)):
                cell = QTableWidgetItem(value)
                if column == 3:
                    cell.setData(ROLE, material.name == bm.default_name(material.type, material.colour))
                table.setItem(row, column, cell)
            grain = QTableWidgetItem("")
            grain.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsSelectable)
            grain.setCheckState(Qt.CheckState.Checked if material.grain else Qt.CheckState.Unchecked)
            table.setItem(row, 5, grain)
            table.setItem(row, 6, self._cell("", None, number=True))
            table.setItem(row, 7, self._photo_cell(material.photo, material.size))
            table.setCellWidget(row, 8, self._hatch_combo(material))
        table.blockSignals(False)
        self._library_dirty = False
        self.fill_library_counts()

    def _hatch_combo(self, material: BoardMaterial) -> NoWheelCombo:
        """November 2026: the material's section hatch: automatic (from its type and name, shown) or its own."""
        from mobilya.domain.hatches import KINDS, hatch_name, material_hatch
        combo = NoWheelCombo()
        from mobilya.domain.hatch_patterns import OWN, own_patterns
        found, _ = material_hatch(material.name, material.type)
        combo.addItem(tr("Automatic: {hatch}", hatch=hatch_name(found)), "")
        for kind in KINDS:
            combo.addItem(hatch_name(kind), kind)
        for name in own_patterns(self.controller.settings.data_dir):     # the workshop's own .pat patterns
            combo.addItem(tr("Own: {name}", name=name), OWN + name)
        if material.hatch and combo.findData(material.hatch) < 0:
            combo.addItem(material.hatch, material.hatch)
        combo.setCurrentIndex(max(0, combo.findData(material.hatch)))
        combo.setToolTip(tr("How the material is hatched where a section cuts it"))
        combo.currentIndexChanged.connect(lambda *_: self._library_edited())
        return combo

    def fill_library_counts(self) -> None:
        table = self.library_table
        table.blockSignals(True)
        for row in range(table.rowCount()):
            name = table.item(row, 3).text()
            pieces = [i for i in self.stock.on_rack() if " ".join(i.material.split()).casefold()
                      == " ".join(name.split()).casefold()]
            table.item(row, 6).setText(tr("{count} pieces", count=len(pieces)) if pieces else "")
        table.blockSignals(False)

    def library(self) -> list[BoardMaterial]:
        """The materials as the table shows them, checked (a translated FurnitureError names what is wrong)."""
        table = self.library_table
        result = []
        for row in range(table.rowCount()):
            texts = [table.item(row, column).text() for column in (1, 2, 3, 4)]
            photo = table.item(row, 7)
            hatch = table.cellWidget(row, 8)
            result.append(BoardMaterial(texts[2], texts[0], texts[1], table.item(row, 0).data(ROLE) or "", texts[3],
                                        table.item(row, 5).checkState() == Qt.CheckState.Checked, "",
                                        (photo.data(ROLE) or "") if photo else "",
                                        float((photo.data(SIZE_ROLE) or 0.0) if photo else 0.0),
                                        (hatch.currentData() or "") if hatch is not None else ""))
        return bm.checked(result)

    def _library_clicked(self, row: int, column: int) -> None:
        if column != 0:
            return
        current = self.library_table.item(row, 0).data(ROLE) or PLAIN
        color = QColorDialog.getColor(QColor(current), self, tr("Material colour"))
        if color.isValid():
            self.set_material_colour(row, color.name())

    def set_material_colour(self, row: int, color: str) -> None:
        item = self.library_table.item(row, 0)
        item.setData(ROLE, color)
        item.setIcon(swatch(color or PLAIN, 18))
        self._library_edited()

    def _library_edited(self, cell: QTableWidgetItem | None = None) -> None:
        if cell is not None and cell.column() in (1, 2):       # an automatic name follows its type and colour
            row = cell.row()
            name = self.library_table.item(row, 3)
            if name is not None and name.data(ROLE):
                self.library_table.blockSignals(True)
                name.setText(bm.default_name(self.library_table.item(row, 1).text(),
                                             self.library_table.item(row, 2).text()))
                self.library_table.blockSignals(False)
        elif cell is not None and cell.column() == 3:
            cell.setData(ROLE, False)
        self._library_dirty = True
        self.say(tr("The materials have changed: Save the materials to keep them."))

    def new_material(self) -> None:
        materials = self._materials()
        kind = self.type_bar.tabData(self.type_bar.currentIndex()) or (materials[0].type if materials else "Suntalam")
        colour = tr("New colour")
        name, number = bm.default_name(kind, colour), 2
        while bm.find(materials, name) is not None:
            name, number = bm.default_name(kind, f"{colour} {number}"), number + 1
        self.fill_library(materials + [BoardMaterial(name, kind, name[len(kind):].strip())])
        self._library_dirty = True
        row = self.library_table.rowCount() - 1
        self.library_table.selectRow(row)
        self.library_table.editItem(self.library_table.item(row, 2))

    def import_hatches(self) -> None:
        """November 2026: a .pat file into the data folder's hatches; its patterns join every Hatch list."""
        from mobilya.domain.hatch_patterns import import_file
        path, _ = QFileDialog.getOpenFileName(self, tr("Hatch file"), str(Path.home()), tr("Hatch files") + " (*.pat)")
        if not path:
            return
        try:
            names = import_file(self.controller.settings.data_dir, Path(path))
        except (OSError, ValueError) as exc:
            self.say(str(exc), False)
            return
        materials = self._materials()
        dirty = self._library_dirty
        self.fill_library(materials)
        self._library_dirty = dirty
        self.say(tr("Hatches brought in: {names}. Choose them in the Hatch column.", names=", ".join(names)))

    def _photo_cell(self, photo: str, size: float) -> QTableWidgetItem:
        cell = QTableWidgetItem(tr("{file}, {size} mm", file=photo, size=f"{size or 1000:g}") if photo else "")
        cell.setData(ROLE, photo)
        cell.setData(SIZE_ROLE, float(size or 0.0))
        cell.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
        return cell

    def choose_photo(self) -> None:
        """A decor photo for the chosen material: copied into the data folder's decors (it stays when the file
        is moved), with how much of the board one photo covers."""
        row = self.library_table.currentRow()
        if row < 0:
            self.say(tr("Choose a material in the list first."), False)
            return
        path, _ = QFileDialog.getOpenFileName(self, tr("The decor's photo"), str(Path.home()),
                                              tr("Pictures") + " (*.jpg *.jpeg *.png)")
        if not path:
            return
        size, ok = QInputDialog.getDouble(self, tr("Decor photo"), tr("How many mm of the board does the photo show "
                                                                      "(its width)?"), 1000.0, 50.0, 10000.0, 0)
        if not ok:
            return
        try:
            from mobilya.services.render import store_photo
            name = store_photo(self.controller.settings.data_dir, Path(path), self.library_table.item(row, 3).text())
        except OSError as exc:
            self.say(tr("The photo could not be copied: {reason}", reason=str(exc)), False)
            return
        self.library_table.setItem(row, 7, self._photo_cell(name, size))
        self._library_edited()

    def remove_photo(self) -> None:
        row = self.library_table.currentRow()
        if row >= 0:
            self.library_table.setItem(row, 7, self._photo_cell("", 0.0))
            self._library_edited()

    def remove_material(self) -> None:
        """December 2026: out of the list and kept so at once (it needed "Save the materials" too, easily missed)."""
        row = self.library_table.currentRow()
        if row < 0:
            self.say(tr("Choose a material in the list first."), False)
            return
        name = self.library_table.item(row, 3).text()
        self.library_table.removeRow(row)
        if self.save_library(quiet=True):
            self.say(tr("{material} is out of the list.", material=material_label(name)))

    def save_library(self, materials: list[BoardMaterial] | None = None, quiet: bool = False) -> bool:
        try:
            materials = bm.checked(self.library() if materials is None else materials)
        except FurnitureError as exc:
            self.say(str(exc), False)
            return False
        setter = getattr(self.controller, "set_catalog", None)
        catalog = replace(self.catalog, board_materials=materials)
        if callable(setter):
            setter(catalog)
        else:
            self.controller.catalog = catalog
        for name in ("_refresh_analysis", "paint_edge_bands", "material_names_changed"):
            refresh = getattr(self.controller, name, None)
            if callable(refresh):
                refresh()
        self.fill_library(materials)
        self.fill_types()
        self.fill()
        self._show_materials()
        self.refresh_project()
        if not quiet:
            self.say(tr("{count} materials saved.", count=len(materials)))
        return True

    # ================================================================== materials of the parts
    def _materials_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        hint = QLabel(tr("Which part is cut from which material. Choose parts, choose a material and apply: one Undo "
                         "step per cabinet. The thickness stays; the cut list, the sheet plan, the cost, the labels and "
                         "the 3D colours take the new material. Next to each material: what the stock holds of it in "
                         "the parts' thickness."))
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        scope = QHBoxLayout()
        scope.addWidget(QLabel(tr("Parts of")))
        self.scope = NoWheelCombo()
        self.scope.addItem(tr("the cabinet selected in the panel"), "cabinet")
        self.scope.addItem(tr("the whole project"), "project")
        self.scope.currentIndexChanged.connect(lambda _: self.refresh_parts())
        scope.addWidget(self.scope)
        scope.addStretch()
        layout.addLayout(scope)
        row = QHBoxLayout()
        layout.addLayout(row, 1)
        left = QVBoxLayout()
        self.cabinet_label = QLabel("")
        self.cabinet_label.setWordWrap(True)
        left.addWidget(self.cabinet_label)
        self.parts = QListWidget()
        self.parts.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.parts.itemSelectionChanged.connect(self._show_materials)
        left.addWidget(self.parts, 1)
        same = QHBoxLayout()
        self.same_kind_button = QPushButton(tr("Select the same kind"))
        self.same_kind_button.setToolTip(tr("Every part of the kind of the chosen one: all shelves, all doors…"))
        self.same_kind_button.clicked.connect(lambda: self.select_same("group"))
        self.same_material_button = QPushButton(tr("Select the same material"))
        self.same_material_button.setToolTip(tr("Every part in the material and thickness of the chosen one"))
        self.same_material_button.clicked.connect(lambda: self.select_same("material"))
        same.addWidget(self.same_kind_button)
        same.addWidget(self.same_material_button)
        left.addLayout(same)
        self.usage_text = QLabel("")
        self.usage_text.setWordWrap(True)
        self.usage_text.setTextFormat(Qt.TextFormat.PlainText)
        left.addWidget(self.usage_text)
        row.addLayout(left, 5)
        right = QVBoxLayout()
        right.addWidget(QLabel(tr("Material")))
        self.materials = QListWidget()
        self.materials.itemSelectionChanged.connect(self._material_chosen)
        right.addWidget(self.materials, 1)
        self.material_input = QLineEdit()
        self.material_input.setPlaceholderText(tr("or type another material"))
        self.material_input.textChanged.connect(lambda _: self._show_need())
        right.addWidget(self.material_input)
        self.need_text = QLabel("")
        self.need_text.setWordWrap(True)
        right.addWidget(self.need_text)
        buttons = QHBoxLayout()
        self.rule_material_button = QPushButton(tr("The cabinet's material"))
        self.rule_material_button.setToolTip(tr("The chosen parts back to the material the cabinet's settings give them"))
        self.rule_material_button.clicked.connect(lambda: self.apply_material(None))
        self.material_button = QPushButton(tr("Apply to the chosen parts"))
        self.material_button.setObjectName("primary")
        self.material_button.clicked.connect(lambda: self.apply_material(self.material_input.text()))
        buttons.addWidget(self.rule_material_button)
        buttons.addStretch()
        buttons.addWidget(self.material_button)
        right.addLayout(buttons)
        row.addLayout(right, 5)
        return page

    def _models(self) -> list[dict]:
        """The cabinets whose parts are listed: the panel's one, or every cabinet of the project."""
        if self.scope.currentData() == "project":
            return list((getattr(self.controller, "project", None) or {}).get("cabinets", []))
        selected = getattr(self.controller, "_selected_model", None)
        model = selected() if callable(selected) else None
        return [model] if model is not None else []

    def refresh_parts(self, chosen: set | None = None) -> None:
        """The listed cabinets' parts, one row per part that takes a material (a framed door as one door)."""
        from mobilya.domain.cabinet import Cabinet
        from mobilya.domain.cabinet_exceptions import part_title
        from mobilya.services import part_editor
        if chosen is None:
            chosen = set(self.chosen_keys())
        project = self.scope.currentData() == "project"
        self.parts.blockSignals(True)
        self.parts.clear()
        self._targets = {}
        models = self._models()
        for model in models:
            try:
                cabinet = Cabinet.of(model["parameters"])
            except (TypeError, ValueError, KeyError):
                continue
            for part in cabinet.parts():
                target = part_editor.target(cabinet, part.role)
                if target is None:
                    continue
                key = (model["name"], target.role)
                length, width, thickness = part.cut_dimensions
                if key in self._targets:            # a framed door: all its boards
                    self._targets[key]["area"] += length * width / 1e6
                    continue
                self._targets[key] = {"material": part.material, "thickness": thickness, "group": part.group,
                                      "area": length * width / 1e6}
                title = part_title(cabinet, target.role)
                if project:
                    title = f"{model.get('label', model['name'])} · {title}"
                entry = self.catalog.board_material(part.material)
                item = QListWidgetItem(swatch(entry.hex or PLAIN), f"{title}  ·  {material_label(part.material)} "
                                                                    f"{i18n.number(thickness)} mm")
                item.setData(ROLE, key)
                self.parts.addItem(item)
                item.setSelected(key in chosen)
        self.parts.blockSignals(False)
        if project:
            self.cabinet_label.setText(tr("Parts of the whole project ({count} cabinets)", count=len(models)))
        else:
            self.cabinet_label.setText(tr("Parts of {cabinet}", cabinet=models[0].get("label", "")) if models
                                       else tr("Select a cabinet in the panel to give its parts a material."))
        self._show_usage()
        self._show_materials()

    def chosen_keys(self) -> list[tuple[str, str]]:
        return [tuple(item.data(ROLE)) for item in self.parts.selectedItems()] if hasattr(self, "parts") else []

    def chosen_parts(self) -> list[str]:
        """The roles of the chosen parts (of every listed cabinet)."""
        return [role for _, role in self.chosen_keys()]

    def select_same(self, what: str) -> None:
        keys = self.chosen_keys()
        if not keys:
            return
        first = self._targets[keys[0]]
        for index in range(self.parts.count()):
            other = self._targets[tuple(self.parts.item(index).data(ROLE))]
            same = other["group"] == first["group"] if what == "group" else (
                other["material"].casefold() == first["material"].casefold()
                and abs(other["thickness"] - first["thickness"]) < 1e-6)
            self.parts.item(index).setSelected(same)

    def _thicknesses(self) -> list[float]:
        return sorted({self._targets[key]["thickness"] for key in self.chosen_keys()})

    def _show_usage(self) -> None:
        """Which material the listed parts take, and how much of it."""
        used: dict[tuple, list] = {}
        for target in self._targets.values():
            key = (target["material"], target["thickness"])
            used.setdefault(key, [0, 0.0])
            used[key][0] += 1
            used[key][1] += target["area"]
        self.usage_text.setText("\n".join(
            tr("{material} {thickness} mm: {count} parts, {area} m²", material=material_label(material),
               thickness=i18n.number(thickness), count=count, area=f"{area:.2f}")
            for (material, thickness), (count, area) in sorted(used.items(), key=lambda kv: kv[0][0].casefold())))

    def _show_materials(self) -> None:
        """The materials with what the rack holds in the chosen thicknesses, those in stock first."""
        if not hasattr(self, "materials"):
            return
        keys = self.chosen_keys()
        current = {self._targets[key]["material"] for key in keys}
        self.materials.blockSignals(True)
        self.materials.clear()
        for name, colour, note, _ in material_choices(self.catalog, self.stock, self._thicknesses(),
                                                      tuple(t["material"] for t in self._targets.values())):
            item = QListWidgetItem(swatch(colour), f"{material_label(name)}  ·  {note}" if note
                                   else material_label(name))
            item.setData(ROLE, name)
            self.materials.addItem(item)
            item.setSelected(len(current) == 1 and name in current)
        self.materials.blockSignals(False)
        if len(current) == 1:
            self.material_input.blockSignals(True)
            self.material_input.setText(material_label(next(iter(current))))
            self.material_input.blockSignals(False)
        for button in (self.material_button, self.rule_material_button, self.same_kind_button,
                       self.same_material_button):
            button.setEnabled(bool(keys))
        self._show_need()

    def _material_chosen(self) -> None:
        items = self.materials.selectedItems()
        if items:
            self.material_input.setText(material_label(items[0].data(ROLE)))

    def _show_need(self) -> None:
        keys = self.chosen_keys()
        if not keys:
            self.need_text.setText(tr("Choose parts on the left."))
            return
        area = sum(self._targets[key]["area"] for key in keys)
        name = material_typed(self.material_input.text().strip())
        held = sum(st.on_rack(self.stock, name, thickness).area for thickness in self._thicknesses()) if name else 0
        self.need_text.setText(tr("{count} parts, {area} m² of board; the stock holds {held} m² of {material}.",
                                  count=len(keys), area=f"{area:.2f}", held=f"{held:.2f}",
                                  material=material_label(name) or "—"))

    def apply_material(self, name: str | None) -> bool:
        """The chosen parts in this material (``None``: back to the cabinet's own): one Undo step per cabinet."""
        keys = self.chosen_keys()
        if not keys:
            return False
        if name is not None:
            name = material_typed(name.strip())
            if not name:
                self.say(tr("Choose or type a material first."), False)
                return False
        by_cabinet: dict[str, list] = {}
        for cabinet, role in keys:
            by_cabinet.setdefault(cabinet, []).append((role, "material", name))
        selected = getattr(self.controller, "selected", None)
        change_of = getattr(self.controller, "change_parts_of", None)
        done = 0
        for cabinet, changes in by_cabinet.items():
            if callable(change_of):
                ok = change_of(cabinet, changes, "Part materials")
            else:
                ok = self.controller.change_parts(changes, "Part materials")
            done += bool(ok)
            if not ok:
                break
        if selected and getattr(self.controller, "selected", None) != selected:
            select = getattr(self.controller, "select_cabinet", None)
            if callable(select):
                select(selected)
        if done == len(by_cabinet):
            self.say(tr("{material} put on {count} parts.", material=material_label(name), count=len(keys)) if name else
                     tr("{count} parts back to the cabinet's material.", count=len(keys)))
        else:
            self.say(tr("The material could not be changed; the panel says why."), False)
        self.refresh_parts(set(keys))
        self.refresh_project()
        return done == len(by_cabinet)


def plan_text(cut: st.StockPlan) -> str:
    """The plan in words: per board the stock pieces it cuts, the new sheets and the offcuts it leaves, the waste."""
    lines = []
    groups: dict[tuple, list[int]] = {}
    for index, layout in enumerate(cut.nesting.layouts):
        groups.setdefault((layout.material, layout.thickness), []).append(index)
    for (material, thickness), indexes in groups.items():
        layouts = [cut.nesting.layouts[i] for i in indexes]
        codes = [layout.stock_code for layout in layouts if layout.stock_code]
        buy = sum(1 for layout in layouts if not layout.stock_code)
        rests = [rest for i in indexes for rest in cut.offcuts_of(i)]
        waste = sum(cut.waste[i].waste for i in indexes)
        text = f"{material_label(material)} {i18n.number(thickness)} mm: "
        bits = []
        if codes:
            bits.append(tr("from the stock {codes}", codes=", ".join(codes)))
        if buy:
            sizes: dict[str, int] = {}
            for layout in layouts:
                if not layout.stock_code:
                    size = units.sizes((layout.sheet_length, layout.sheet_width), " × ")
                    sizes[size] = sizes.get(size, 0) + 1
            bits.append(tr("{count} new sheets to buy", count=buy) + " (" + ", ".join(
                size if len(sizes) == 1 else f"{count} × [{size}]" for size, count in sizes.items()) + ")")
        bits.append(tr("{count} offcuts left", count=len(rests)) + (" (" + ", ".join(
            f"{i18n.number(r.length)}×{i18n.number(r.width)}" for r in rests) + ")" if rests else ""))
        bits.append(tr("waste {area} m²", area=f"{waste:.2f}"))
        lines.append(text + " · ".join(bits))
    if cut.nesting.oversized:
        lines.append("⚠ " + tr("Does not fit on a sheet: {parts}", parts="; ".join(cut.nesting.oversized)))
    return "\n".join(lines)
