"""Material management (October 2026): every material of the project on one page, changed for all cabinets at once.

Three tabs: "Project materials" (below), "My boards" (the workshop's boards by their sheet size, the standard sizes
one click away, ``ui.boards_page``) and "Edge bands" (the band shelf and every part's edges,
``ui.edge_band_dialog.EdgeBandPage``).

November 2026, made plain for a newcomer: one line per board of the project (a material in a thickness) with its
colour, what it is used for (carcass, doors, back, drawer boxes, worktop, parts with a material of their own), its
parts, its area and what the stock says (enough on the rack, sheets to buy, a sheet size not entered yet). A search
finds a board by its name, its use or its thickness. The actions say what they do: "Replace with…" puts another
material or thickness in its place in every cabinet at once (one Undo step, ``services.material_manager.replaced``),
"Edit board…" opens its sheet size and price, "Back to the cabinet's material" takes the parts' own material off and
"Add a material…" enters a new board. The material is chosen in the picker with the colours
(``ui.material_picker``).

``apply_specs`` and ``apply_group`` are the panel's side of it: cabinets changed in one model change, and a material
put on a group of the selected cabinet from "This part".
"""
from typing import Any

from mobilya import i18n, units
from mobilya.domain.material_names import shown as material_label, typed as material_typed
from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.services import material_manager as mm
from mobilya.services import stock as st
from mobilya.ui.fields import NoWheelCombo
from mobilya.ui.qt import (
    QAbstractItemView, QColor, QDialog, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPushButton,
    QScrollArea, QStackedWidget, Qt, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget,
)

TABS = ("product", "boards", "bands")

STANDARD_THICKNESSES = (3, 4, 5, 8, 10, 12, 16, 18, 22, 25, 30, 38)
LINE = Qt.ItemDataRole.UserRole         # a row's ``services.material_manager.Line``
GOOD, ALERT = "#2e7d4f", "#8a5300"


def fill_materials(combo: Any, rows: list, current: str) -> dict[str, str]:
    """A material combo: the stock's materials first with their colour, a line, then the others; the stock note as
    each item's tooltip. Returns the notes by name (casefolded)."""
    from mobilya.ui.edge_band_dialog import swatch
    current = material_label(current)
    combo.blockSignals(True)
    combo.clear()
    notes = {}
    held = [r for r in rows if r[3]]
    for index, (name, colour, note, _) in enumerate(held + [r for r in rows if not r[3]]):
        if index == len(held) and held:
            combo.insertSeparator(combo.count())
        combo.addItem(swatch(colour), material_label(name))       # December 2026: in the interface's language
        combo.setItemData(combo.count() - 1, note, Qt.ItemDataRole.ToolTipRole)
        notes[material_label(name).casefold()] = note
    if current and combo.findText(current) < 0:
        combo.addItem(current)
    combo.setCurrentText(current)
    completer = combo.completer() if combo.isEditable() else None
    if completer is not None:            # November 2026: hundreds of decors: typing finds a word anywhere in a name
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setCompletionMode(completer.CompletionMode.PopupCompletion)
    combo.setMaxVisibleItems(20)
    combo.blockSignals(False)
    return notes


def thickness_text(value: float) -> str:
    return f"{i18n.number(value)} mm"


def columns() -> list[str]:
    return [tr("Material"), tr("Thickness"), tr("Used for"), tr("Parts"), tr("Area"), tr("Stock")]


# ------------------------------------------------------------------------------------------------ the panel's side
def apply_specs(controller: Any, found: list) -> int:
    """Cabinets with new materials ([(model, new cabinet)]) in one model change, one Undo step ("Change
    materials"). Returns how many changed (0 when refused: the panel says why)."""
    if not found or not getattr(controller, "project", None) or not getattr(controller, "document", None):
        return 0
    dirty = getattr(controller, "form_is_dirty", None)
    if callable(dirty) and dirty():
        controller._message(tr("Apply or undo the form changes first, then change the part."), False)
        return 0
    from dataclasses import asdict
    units_ = [{"name": model["name"], "spec": asdict(cabinet)} for model, cabinet in found]
    ok = controller._dispatch("units_change", {**controller._context(), "units": units_, "title": "Change materials"})
    opened = getattr(controller, "part_page_open", None)
    if ok and callable(opened) and opened():
        controller._refresh_part_page()
    return len(units_) if ok else 0


def apply_group(controller: Any, group: str, material: str) -> bool:
    """"This part": a material on a whole group of the selected cabinet (every door and drawer front, every carcass
    board, the whole cabinet); the group's own materials go. One Undo step."""
    from mobilya.domain.cabinet import Cabinet
    model = controller._selected_model()
    if model is None or not getattr(controller, "document", None):
        return False
    spec = Cabinet.of(model["parameters"])
    try:
        new = mm.group_changed(spec, group, material)
    except ValueError as exc:
        controller._message(str(exc), False)
        return False
    if new == spec:
        controller._message(tr("{group}: {material} already.", group=mm.group_label(group),
                               material=material_label(material)), True)
        return False
    ok = bool(apply_specs(controller, [(model, new)]))
    if ok:
        controller._message(tr("{group}: {material}. Edit ▸ Undo takes it back.", group=mm.group_label(group),
                               material=material), True)
    return ok


# ------------------------------------------------------------------------------------------------ the window
class MaterialManager(QDialog):
    def __init__(self, controller: Any, parent: QWidget | None = None):
        super().__init__(parent)
        self.controller = controller
        self.setWindowTitle(tr("Material management"))
        self.resize(960, 640)
        self.lines: list[mm.Line] = []
        try:
            self.stock = st.load(controller.settings.data_dir)
        except FurnitureError:
            self.stock = st.Stock()
        outer = QVBoxLayout(self)
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        outer.addWidget(self.tabs, 1)
        product = QWidget()
        layout = QVBoxLayout(product)
        layout.setContentsMargins(10, 10, 10, 8)
        layout.setSpacing(8)
        self.tabs.addTab(product, tr("Project materials"))
        from mobilya.ui.boards_page import BoardsPage
        from mobilya.ui.edge_band_dialog import EdgeBandPage
        self.boards = BoardsPage(controller)
        self.tabs.addTab(self._scrolled(self.boards), tr("My boards"))
        self.bands = EdgeBandPage(controller)
        self.tabs.addTab(self._scrolled(self.bands), tr("Edge bands"))
        self.tabs.currentChanged.connect(self._tab_changed)
        hint = QLabel(tr("Every board this project is cut from. Select one and press Replace with… to put another "
                         "material or thickness in its place in every cabinet at once."))
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        top = QHBoxLayout()
        top.setSpacing(8)
        self.search = QLineEdit()
        self.search.setObjectName("search")
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText(tr("Search a material, a use or a thickness…"))
        self.search.textChanged.connect(lambda _: self.fill())
        top.addWidget(self.search, 1)
        top.addWidget(QLabel(tr("Show")))
        self.scope = NoWheelCombo()
        self.scope.addItem(tr("every cabinet"), "project")
        self.scope.addItem(tr("the selected cabinet"), "cabinet")
        self.scope.setToolTip(tr("Which cabinets are listed, and changed by Replace with…"))
        self.scope.currentIndexChanged.connect(lambda _: self.refresh())
        self.scope.setMinimumWidth(190)
        top.addWidget(self.scope)
        layout.addLayout(top)
        self.stack = QStackedWidget()
        self.table = QTableWidget(0, len(columns()))
        self.table.setHorizontalHeaderLabels(columns())
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(34)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.setStyleSheet("QTableWidget { alternate-background-color: #f7f9fb; }")
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setWordWrap(False)
        self.table.setToolTip(tr("Double-click a board to replace it"))
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)        # the names whole, the uses the rest
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.table.itemSelectionChanged.connect(self._chosen)
        self.table.cellDoubleClicked.connect(lambda *_: self.ask_replace())
        self.stack.addWidget(self.table)
        self.empty = QLabel("")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setWordWrap(True)
        self.empty.setStyleSheet("QLabel { background: white; border: 1px dashed #c9d4e1; border-radius: 8px; "
                                 "color: #4a5d72; font-size: 10.5pt; padding: 24px; }")
        self.stack.addWidget(self.empty)
        layout.addWidget(self.stack, 1)
        actions = QHBoxLayout()
        actions.setSpacing(6)
        self.replace_button = QPushButton(tr("Replace with…"))
        self.replace_button.setObjectName("primary")
        self.replace_button.setToolTip(tr("Put another material or thickness in place of this board, in every cabinet "
                                          "shown, at once (one Undo step)"))
        self.replace_button.clicked.connect(lambda: self.ask_replace())
        self.edit_button = QPushButton(tr("Edit board…"))
        self.edit_button.setToolTip(tr("Its sheet size and price (My boards): the saw plan and the cost use them"))
        self.edit_button.clicked.connect(lambda: self.edit_board(self.table.currentRow()))
        self.own_reset_button = QPushButton(tr("Back to the cabinet's material"))
        self.own_reset_button.setToolTip(tr("The parts that have this board as a material of their own take their "
                                            "cabinet's material again"))
        self.own_reset_button.clicked.connect(lambda: self.reset_own())
        self.add_button = QPushButton(tr("+ Add a material…"))
        self.add_button.setToolTip(tr("A new board for your list: its name, thicknesses, sheet size and price "
                                      "(My boards)"))
        self.add_button.clicked.connect(self.add_material)
        for button in (self.replace_button, self.edit_button, self.own_reset_button):
            actions.addWidget(button)
        actions.addStretch(1)
        actions.addWidget(self.add_button)
        layout.addLayout(actions)
        self.help = QLabel("")
        self.help.setObjectName("hint")
        self.help.setWordWrap(True)
        layout.addWidget(self.help)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        buttons = QHBoxLayout()
        self.stock_button = QPushButton(tr("Board stock and colours…"))
        self.stock_button.setToolTip(tr("The sheets and offcuts on your rack with their codes, and the colours and "
                                        "decor photos of the materials"))
        self.stock_button.clicked.connect(lambda: self.open_stock(0))
        self.close_button = QPushButton(tr("Close"))
        self.close_button.clicked.connect(self.reject)
        buttons.addWidget(self.stock_button)
        buttons.addStretch()
        buttons.addWidget(self.close_button)
        outer.addLayout(buttons)
        self.refresh()

    @staticmethod
    def _scrolled(page: QWidget) -> QScrollArea:
        """A wide page in a scroll area: the window fits a small screen (about 900 × 600) and scrolls instead."""
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setWidget(page)
        return area

    # ------------------------------------------------------------------ data
    def models(self) -> list[dict]:
        if self.scope.currentData() == "cabinet":
            selected = getattr(self.controller, "_selected_model", None)
            model = selected() if callable(selected) else None
            return [model] if model is not None else []
        return list((getattr(self.controller, "project", None) or {}).get("cabinets", []))

    def say(self, text: str, ok: bool = True) -> None:
        self.status.setText(("✓ " if ok else "⚠ ") + text if text else "")
        self.status.setObjectName("" if ok else "error")
        self.status.setStyleSheet(f"color: {GOOD};" if ok and text else "")

    def source(self) -> Any:
        from mobilya.ui.material_picker import MaterialSource
        return getattr(self.controller, "material_source", None) or MaterialSource(self.controller)

    def _needs(self) -> dict[tuple, mm.Need]:
        analysis = getattr(self.controller, "analysis", None)
        rows = list(analysis.rows) if analysis is not None else []
        try:
            return {(" ".join(n.material.split()).casefold(), round(float(n.thickness), 3)): n
                    for n in mm.needs(rows, self.controller.catalog, self.stock)}
        except (ValueError, FurnitureError):
            return {}

    def _thicknesses(self, material: str, current: float) -> list[float]:
        """The thicknesses offered: the board's own, the catalogue's sheets and the stock's of that material, the
        usual ones."""
        from mobilya.services.materials import _key
        name = _key(material, 0)[0]
        found = {float(current)} | {float(s.thickness) for s in self.controller.catalog.sheets
                                    if _key(s.material, 0)[0] == name} | {
            float(i.thickness) for i in self.stock.on_rack() if _key(i.material, 0)[0] == name}
        return sorted(found | {float(t) for t in STANDARD_THICKNESSES})

    # ------------------------------------------------------------------ the page
    def refresh(self) -> None:
        models = self.models()
        self.lines = mm.lines(models)
        self._need = self._needs()
        if self.scope.currentData() == "project":        # boards of the cut list no cabinet line has (bound parts…)
            known = {line.key for line in self.lines}
            self.lines += [mm.Line(n.material, n.thickness, ("other",), (), n.parts, n.area)
                           for key, n in self._need.items() if key not in known]
        self.fill()

    def words(self, line: mm.Line) -> str:
        if line.uses == ("other",):
            return tr("Other parts (bound parts, solid wood…)")
        return mm.use_words(line)

    def _stock_cell(self, line: mm.Line) -> tuple[str, str, str]:
        """(text, colour, tooltip) of what the stock says of a board."""
        need = self._need.get(line.key)
        sheet = self.controller.catalog.sheet_for(line.material, line.thickness)
        if need is not None and (need.from_stock or need.to_buy):
            if need.to_buy and need.from_stock:
                text, colour = tr("{stock} from the stock, buy {buy}", stock=need.from_stock, buy=need.to_buy), ALERT
            elif need.to_buy:
                text, colour = tr("sheets to buy: {count}", count=need.to_buy), ALERT
            else:
                text, colour = tr("✓ {count} from the stock", count=need.from_stock), GOOD
            tip = tr("The saw plan of the whole project: {stock} pieces from your rack, {buy} new sheets.",
                     stock=need.from_stock, buy=need.to_buy)
        else:
            from mobilya.ui.stock_dialog import stock_note
            text, held = stock_note(self.stock, line.material, [line.thickness])
            colour, tip = (GOOD if held else "#697b8f"), ""
        from mobilya.domain.material_names import supplier
        names = supplier(line.material)      # December 2026: what to ask the supplier for (a decor colour's makers)
        if names:
            tip = (tip + "\n" if tip else "") + tr("Supplier's name: {names}", names=names)
        if not sheet.known:
            size = units.sizes((sheet.length, sheet.width), " × ")
            text += " · " + tr("size not entered")
            colour = ALERT
            tip = (tip + "\n" if tip else "") + tr("Not among your boards: {size} mm is taken. Press Edit board… to "
                                                   "enter its sheet size and price.", size=size)
        return text, colour, tip

    def fill(self) -> None:
        from mobilya.ui.material_picker import fold, swatch_icon
        words = fold(self.search.text()).split()
        keep = self.current_line()
        shown = [line for line in self.lines if all(w in fold(" ".join((
            line.material, i18n.number(line.thickness), self.words(line)))) for w in words)]
        self.table.setRowCount(len(shown))
        for row, line in enumerate(shown):
            entry = self.controller.catalog.board_material(line.material)
            stock, colour, tip = self._stock_cell(line)
            cabinets = len(line.cabinets)
            used = self.words(line) + (f" · {tr('{count} cabinets', count=cabinets)}" if cabinets > 1 else "")
            cells = [material_label(line.material), thickness_text(line.thickness), used, str(line.parts) if line.parts else "—",
                     f"{line.area:.2f} m²" if line.area else "—", stock]
            for column, text in enumerate(cells):
                cell = QTableWidgetItem(text)
                if column == 0:
                    cell.setIcon(swatch_icon(entry.hex or "#e9e3d7", self._photo(entry), 20))
                    cell.setToolTip("\n".join(b for b in (material_label(line.material), material_label(entry.type)
                                                          if entry.type != line.material else "", entry.note) if b))
                if column == 2:
                    cell.setToolTip(used)
                if column in (1, 3, 4):
                    cell.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if column == 5:
                    cell.setForeground(QColor(colour))
                    cell.setToolTip(tip or text)
                cell.setData(LINE, line)
                self.table.setItem(row, column, cell)
        self.table.resizeColumnToContents(5)
        if not self.lines:
            if self.scope.currentData() == "cabinet" and not self.models():
                text = tr("No cabinet is selected.\nClick a cabinet in the 3D view, or show every cabinet.")
            else:
                text = tr("This project has no cabinet yet.\nMake one in the panel: its boards are listed here, "
                          "with what the stock holds.")
        else:
            text = tr("No board matches “{words}”.\nClear the search to see them all.", words=self.search.text().strip())
        self.empty.setText(text)
        self.stack.setCurrentWidget(self.table if shown else self.empty)
        row = next((r for r, line in enumerate(shown) if keep is not None and line.key == keep.key), 0 if shown else -1)
        if row >= 0:
            self.table.selectRow(row)
        self._chosen()

    def _photo(self, entry: Any) -> str:
        if not entry.photo:
            return ""
        from pathlib import Path
        path = Path(self.controller.settings.data_dir) / "decors" / entry.photo
        return str(path) if path.is_file() else ""

    def current_line(self) -> mm.Line | None:
        item = self.table.item(self.table.currentRow(), 0) if self.table.currentRow() >= 0 else None
        return item.data(LINE) if item is not None else None

    def _chosen(self) -> None:
        line = self.current_line() if self.stack.currentWidget() is self.table else None
        other = line is not None and line.uses == ("other",)
        self.replace_button.setEnabled(line is not None and not other)
        self.edit_button.setEnabled(line is not None)
        self.own_reset_button.setEnabled(line is not None and bool(line.own))
        self.own_reset_button.setVisible(line is not None and bool(line.own))
        if line is None:
            self.help.setText(tr("Select a board to replace it or to edit its sheet size and price."))
        elif other:
            self.help.setText(tr("{board}: parts that are not cabinet boards. Change them where they are made.",
                                 board=f"{material_label(line.material)} {thickness_text(line.thickness)}"))
        else:
            self.help.setText(tr("{board} — {uses}. Replace with… changes it in {count} cabinets at once; Edit ▸ "
                                 "Undo takes it back.", board=f"{material_label(line.material)} {thickness_text(line.thickness)}",
                                 uses=self.words(line), count=len(line.cabinets)))

    # ------------------------------------------------------------------ actions
    def select(self, material: str, thickness: float) -> bool:
        """Select a board's line (tests, the other tabs)."""
        key = (" ".join(material.split()).casefold(), round(float(thickness), 3))
        for row in range(self.table.rowCount()):
            if self.table.item(row, 0).data(LINE).key == key:
                self.table.selectRow(row)
                return True
        return False

    def ask_replace(self) -> bool:
        """The picker for the board selected: another material (and thickness) in its place."""
        line = self.current_line()
        if line is None or line.uses == ("other",):
            return False
        from mobilya.ui.app import _root
        from mobilya.ui.material_picker import PickerDialog
        board = f"{material_label(line.material)} {thickness_text(line.thickness)}"
        lock = tr("Drawer boxes are cut from the carcass material: only their thickness changes here. Replace the "
                  "carcass board to change their material.") if line.only_drawers else ""
        source = self.source()
        dialog = _root(PickerDialog(
            self, tr("Replace {board}", board=board), source.entries([line.thickness]), line.material,
            tr("Used for: {uses}. Choose the material to put in its place; the thickness can change too.",
               uses=self.words(line)), self._thicknesses(line.material, line.thickness), line.thickness, lock,
            tr("Replace")))
        if not (getattr(dialog, "exec", None) or dialog.exec_)():
            return False
        material = line.material if line.only_drawers else dialog.material()
        if not line.only_drawers:
            source.remember(material)
        return self.replace(line, material, dialog.thickness_value())

    def replace(self, line: mm.Line, material: str, thickness: float | None = None) -> bool:
        """Another material (or thickness) in place of a board in every cabinet shown: one Undo step."""
        new_material = material if material and " ".join(material.split()).casefold() != line.key[0] else None
        new_thickness = thickness if thickness and abs(float(thickness) - line.thickness) > 1e-6 else None
        if not new_material and not new_thickness:
            self.say(tr("Nothing to change: choose another material or thickness."), False)
            return False
        names = [m["name"] for m in self.models()]
        try:
            found, notes = mm.replaced(self.models(), line.material, line.thickness, new_material, new_thickness,
                                       names)
        except ValueError as exc:
            self.say(str(exc), False)
            return False
        if not found:
            self.say(" ".join(notes) or tr("Nothing to change: choose another material or thickness."), False)
            return False
        count = apply_specs(self.controller, found)
        if not count:
            self.say(tr("The materials could not be changed; the panel says why."), False)
            return False
        self.refresh()
        if new_material:
            self.select(new_material, new_thickness or line.thickness)
        board = f"{material_label(new_material or line.material)} {thickness_text(new_thickness or line.thickness)}"
        self.say(" ".join([tr("{board} now, in {count} cabinets (Edit ▸ Undo takes it back).", board=board,
                              count=count)] + notes))
        return True

    def reset_own(self, line: mm.Line | None = None) -> bool:
        """The parts that have this board as their own material take their cabinet's again (one Undo step)."""
        from mobilya.domain.cabinet import Cabinet
        from mobilya.services import overrides as ov
        line = line or self.current_line()
        if line is None or not line.own:
            return False
        found = []
        try:
            for model in self.models():
                roles = [role for name, role, _ in line.own if name == model["name"]]
                if roles:
                    found.append((model, ov.change(Cabinet.of(model["parameters"]),
                                                   [(role, "material", None) for role in roles])))
        except ValueError as exc:
            self.say(str(exc), False)
            return False
        done = bool(apply_specs(self.controller, found))
        self.refresh()
        self.say(tr("The parts take their cabinet's material again.") if done else
                 tr("The material could not be changed; the panel says why."), done)
        return done

    def add_material(self) -> None:
        """A new board on My boards: its name, thicknesses, sheet size and price."""
        self.show_tab("boards")
        self.boards.new_board()
        self.boards.material.setFocus()

    def edit_board(self, row: int, _column: int = 0) -> None:
        """A board of the list on the My boards tab: its card filled (a new board in that thickness if unknown)."""
        item = self.table.item(row, 0) if row >= 0 else None
        if item is None:
            return
        line = item.data(LINE)
        material, thickness = line.material, line.thickness
        self.show_tab("boards")
        if self.controller.catalog.sheet_for(material, thickness).known:
            self.boards.fill([(material, thickness)])
            self.boards.load(material, thickness)
        else:
            self.boards.new_board()
            self.boards.material.setEditText(material)
            self.boards.set_thicknesses([thickness])
            self.boards.card_title.setText(tr("New board"))

    def open_bands(self) -> None:
        self.show_tab("bands")

    def show_tab(self, name: str) -> None:
        self.tabs.setCurrentIndex(TABS.index(name))

    def _tab_changed(self, index: int) -> None:
        """Back on the project's materials: what the other tabs changed (boards, bands, stock) shown."""
        if TABS[index] == "product":
            try:
                self.stock = st.load(self.controller.settings.data_dir)
            except FurnitureError:
                pass
            self.refresh()
        elif TABS[index] == "bands":
            self.bands.refresh_parts()

    def reject(self) -> None:
        if self.bands.pending:
            from mobilya.ui.fields import ask
            if not ask(self, tr("Edge bands"), tr("{count} parts have changes not applied. Close and drop them?",
                                                   count=len(self.bands.pending))):
                return
        super().reject()

    def open_stock(self, tab: int) -> None:
        from mobilya.ui.stock_dialog import StockDialog
        dialog = StockDialog(self.controller, self)
        dialog.tabs.setCurrentIndex(tab)
        (getattr(dialog, "exec", None) or dialog.exec_)()
        try:
            self.stock = st.load(self.controller.settings.data_dir)
        except FurnitureError:
            pass
        self.boards.reload_stock()
        self.refresh()
