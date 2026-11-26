"""Solid-wood furniture in the Freeniture panel and outputs (stage D).

``SolidController`` belongs to ``MobilyaApp``: it adds the furniture-type choice ("Cabinet
furniture / Solid-wood furniture") at the top of the panel, its own page (list of pieces, guided
form, add/apply) next to the cabinet page, and a "Solid wood" tab to the outputs (live drawing,
stock list, joints and checks, hardware, wood prices). Model changes go through the app's
``_dispatch`` so busy state, messages, Undo and the document observer work exactly as for
cabinets. A project can hold cabinets and solid-wood pieces together.
"""
from dataclasses import asdict, replace
import logging
from pathlib import Path
from typing import Any

from mobilya import i18n
from mobilya.domain.production import compact_ids
from mobilya.domain.solid.checks import check_solid, figures
from mobilya.domain.solid.model import SolidFurniture, kind_name
from mobilya.domain.solid.presets import PRESETS_BY_KEY
from mobilya.domain.solid.boards import Settings as BoardSettings
from mobilya.domain.solid.stock import DEFAULT_WASTE, group_stock, joint_summary, solid_hardware, stock_rows, totals
from mobilya.errors import FurnitureError
from mobilya.i18n import language, tr
from mobilya.services.solid_stock import export_stock_csv
from mobilya.ui.fields import NoWheelCombo, NumberBox, NumberField, Segmented, help_area, scroll_to_top
from mobilya.ui.qt import (
    QAbstractItemView, QColor, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QListWidget, QListWidgetItem, QMessageBox,
    QObject, QPainter, QPlainTextEdit, QPushButton, QRectF, QScrollArea, QSplitter, Qt, QTableWidget, QTableWidgetItem,
    QTabWidget, QTimer, QVBoxLayout, QWidget,
)
from mobilya.ui.exceptions_box import ExceptionsBox
from mobilya.ui.part_editor import PartEditor
from mobilya.ui.solid_drawings import MUTED, paint_piece
from mobilya.ui.solid_form import SolidForm
from mobilya.ui.solid_pdf import SolidSheet, outer_text, stock_headers, write_solid_drawing_pdf
from mobilya.ui import fields

LOG = logging.getLogger("mobilya")
SOLID_KINDS = ("solid_create", "solid_update", "solid_delete")
# October 2026: the furniture types by what they are for (``group_types``) and the ways board furniture is designed.
FAMILIES = (("board", "Board furniture"), ("solid", "Solid-wood furniture"), ("room", "Kitchen"))
BOARD_MODES = ("cabinet", "canvas", "bound")
PART_KIND = "solid_part_change"     # D+: exceptions of the selected piece's parts
PIECE_GAP = 400.0          # between automatically placed pieces
ROOM_SETBACK = 800.0       # their back edge stands this far in front of the cabinet fronts


def _outer(model: dict[str, Any]) -> tuple[float, float, float]:
    return SolidFurniture(**model["parameters"]).outer_size


def success_texts() -> dict[str, str]:
    return {"solid_create": tr("Solid-wood piece created."),
            "solid_update": tr("Solid-wood piece updated; part identities were kept."),
            "solid_delete": tr("Solid-wood piece deleted."),
            PART_KIND: tr("Part changed; Edit ▸ Undo brings it back in one step.")}


class SolidDrawing(QWidget):
    """Live front, side and top views and the joint detail of the piece in the form."""

    def __init__(self) -> None:
        super().__init__()
        self.spec: SolidFurniture | None = None
        self.error = ""
        self.setMinimumSize(360, 300)

    def set_spec(self, spec: SolidFurniture | None, error: str = "") -> None:
        self.spec, self.error = spec, error
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("white"))
        if self.spec is None:
            painter.setPen(MUTED)
            painter.drawText(self.rect().adjusted(20, 20, -20, -20),
                             Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                             self.error or tr("Enter the values; the drawing updates live here."))
        else:
            paint_piece(painter, QRectF(self.rect()).adjusted(6, 6, -6, -6), self.spec)
        painter.end()


class SolidController(QObject):
    def __init__(self, app: Any) -> None:
        super().__init__()
        self.app = app
        self.mode = "cabinet"
        self.selected: str | None = None
        self._spec_error = ""
        self.waste = DEFAULT_WASTE
        layout = app.panel.layout()
        # November 2026: the steps sit in the splitter with the product tree; the switch goes above it.
        anchor = app.cabinet_page if layout.indexOf(app.cabinet_page) >= 0 else app.tree_splitter
        index = layout.indexOf(anchor)
        layout.insertWidget(index, self._build_switch())
        self.page = self._build_page()
        layout.insertWidget(index + 2, self.page, 1)
        self.page.hide()
        self.tab = self._build_tab()
        app.tabs.addTab(self.tab, tr("Solid wood"))
        self.type_choice.currentIndexChanged.connect(lambda *_: self.set_mode(self.type_choice.currentData()))
        self.form.changed.connect(self._form_changed)
        self._enter_create_mode()

    # ------------------------------------------------------------------ layout
    def _build_switch(self) -> QWidget:
        box = QWidget()
        row = QVBoxLayout(box)      # the choices get the panel's whole width (stage K adds a third one)
        row.setContentsMargins(0, 2, 0, 2)
        row.setSpacing(2)
        row.addWidget(QLabel(tr("Furniture type")))
        self.type_choice = Segmented()
        self.type_choice.addItem(tr("Cabinet furniture"), "cabinet")
        self.type_choice.addItem(tr("Solid-wood furniture"), "solid")
        self.type_choice.setToolTip(tr("Cabinets are built from boards (sheet materials); solid-wood furniture "
                                       "(tables, benches, chairs) from timber with mortise and tenon joints. A "
                                       "project can hold both."))
        row.addWidget(self.type_choice, 1)
        self._switch_row = row
        return box

    def group_types(self) -> None:
        """October 2026: the furniture types in two rows by what they are for (called when every page has put its
        type in). First board furniture, solid wood or the room; under board furniture the way it is designed: a
        cabinet by its numbers, a canvas split into spaces or a bound part between faces. ``type_choice`` keeps being the one choice every page follows; it is only not shown."""
        texts = {data: button.text() for data, button in zip(self.type_choice._data, self.type_choice.buttons())}
        tip = self.type_choice.toolTip()
        self.type_choice.hide()
        self.family_choice = Segmented()
        for family, text in FAMILIES:
            self.family_choice.addItem(tr(text), family)
        self.family_choice.setToolTip(tip)
        self.method_choice = Segmented()
        for mode in BOARD_MODES:
            if mode in texts:
                self.method_choice.addItem(texts[mode], mode)
        self.method_choice.setToolTip(tr("How the board furniture is designed: a cabinet by its numbers, a canvas "
                                         "split into spaces, a bound part between faces you choose."))
        for button in self.method_choice.buttons():
            button.setMinimumHeight(28)
        self._board_mode = "cabinet"
        self._switch_row.addWidget(self.family_choice)
        self._switch_row.addWidget(self.method_choice)
        self.family_choice.currentIndexChanged.connect(lambda *_: self._family_chosen())
        self.method_choice.currentIndexChanged.connect(
            lambda *_: self._choose_type(self.method_choice.currentData()))
        self.type_choice.currentIndexChanged.connect(lambda *_: self._show_type())
        self.type_choice.shown_as = self.rows_for          # what a click on a type goes through (tests, lessons)
        self._show_type()

    def rows_for(self, mode: str) -> list[tuple[Segmented, str]]:
        """The rows a user clicks to choose a type, with the choice in each: the family, then the board furniture's way."""
        family = mode if mode in ("solid", "room") else "board"
        return [(self.family_choice, family)] + ([(self.method_choice, mode)] if family == "board" else [])

    def _family_chosen(self) -> None:
        family = self.family_choice.currentData()
        self._choose_type(self._board_mode if family == "board" else family)

    def _choose_type(self, mode: str) -> None:
        index = self.type_choice.findData(mode)
        if index >= 0:
            self.type_choice.setCurrentIndex(index)
        self._show_type()

    def _show_type(self) -> None:
        """The two rows follow the type chosen (by a click, a lesson, a selection in the 3D view …)."""
        mode = self.type_choice.currentData()
        family = mode if mode in ("solid", "room") else "board"
        if family == "board":
            self._board_mode = mode
        for choice, data in ((self.family_choice, family), (self.method_choice, mode)):
            index = choice.findData(data)
            if index >= 0 and index != choice.currentIndex():
                choice.blockSignals(True)
                choice.setCurrentIndex(index)
                choice.blockSignals(False)
        self.method_choice.setVisible(family == "board")
        self.apply_experimental()

    def apply_experimental(self) -> None:
        """November 2026: solid-wood furniture, the canvas and bound parts are experimental and hidden unless shown
        (⚙ › Hidden menus). The type in use keeps its button (a bound part picked in 3D still opens its page); the
        solid-wood tab shows while the project has pieces."""
        from mobilya import experimental
        if not hasattr(self, "family_choice"):
            return
        on = experimental.enabled()
        mode = self.type_choice.currentData()
        families = {"board", "room"} | ({"solid"} if on or mode == "solid" or self.pieces() else set())
        modes = {"cabinet"} | (set(BOARD_MODES) if on else {mode} & set(BOARD_MODES))
        for choice, shown in ((self.family_choice, families), (self.method_choice, modes)):
            for data, button in zip(choice._data, choice.buttons()):
                button.setVisible(data in shown)
        family = mode if mode in ("solid", "room") else "board"
        self.method_choice.setVisible(family == "board" and len(modes) > 1)
        index = self.app.tabs.indexOf(self.tab)
        if index >= 0 and hasattr(self.app.tabs, "setTabVisible"):
            self.app.tabs.setTabVisible(index, on or bool(self.pieces()))

    def _build_page(self) -> QWidget:
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(0, 0, 0, 0)
        self.piece_list = QListWidget()
        self.piece_list.setMaximumHeight(96)
        self.piece_list.hide()
        self.piece_list.currentItemChanged.connect(self._piece_clicked)
        outer.addWidget(self.piece_list)
        row = QHBoxLayout()
        self.new_button = QPushButton(tr("＋ New piece"))
        self.new_button.setToolTip(tr("Prepare the form for a new solid-wood piece"))
        self.new_button.clicked.connect(self._enter_create_mode)
        self.duplicate_button = QPushButton(tr("Duplicate"))
        self.duplicate_button.clicked.connect(self.duplicate_selected)
        self.delete_button = QPushButton(tr("Delete"))
        self.delete_button.setObjectName("danger")
        self.delete_button.clicked.connect(lambda: self.delete_selected())
        for button in (self.new_button, self.duplicate_button, self.delete_button):
            row.addWidget(button)
        outer.addLayout(row)
        # D+: the selected piece's part exceptions and the editor for one part.
        self.exceptions_box = ExceptionsBox()
        self.exceptions_box.hint.setText(tr("Settings made for single parts after the rules. Each button changes the "
                                            "model at once; Edit ▸ Undo brings it back."))
        self.exceptions_box.reset_requested.connect(self.reset_part)
        outer.addWidget(self.exceptions_box)
        self.part_button = QPushButton(tr("Change one part…"))
        self.part_button.setCheckable(True)
        self.part_button.setToolTip(tr("Make one leg longer, one rail higher, a stretcher left out or a part in "
                                       "another wood, after the rules"))
        self.part_button.toggled.connect(lambda _on: self._refresh_parts())
        self.part_button.hide()
        outer.addWidget(self.part_button)
        self.part_editor = PartEditor()
        self.part_editor.species_names = self.app.catalog.species_names()
        self.part_editor.part_chosen.connect(lambda _role: self._fill_part())
        self.part_editor.apply_requested.connect(self.change_part)
        outer.addWidget(self.part_editor)
        self.form = SolidForm(self.app.catalog.species_names())
        self.form.setObjectName("formHost")
        self.form.apply_preset_button.clicked.connect(self.apply_preset)
        self.form.preset_selector.activated.connect(lambda _index: self.apply_preset())
        self.form.apply_preset_button.hide()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(self.form)
        self.form.section_opened.connect(lambda section: QTimer.singleShot(
            0, lambda: scroll_to_top(scroll, section)))
        outer.addWidget(scroll, 1)
        outer.addWidget(help_area(self.form.help_label))
        notice_row = QHBoxLayout()
        self.notice = QLabel("")
        self.notice.setWordWrap(True)
        notice_row.addWidget(self.notice, 1)
        self.revert_button = QPushButton(tr("Undo form changes"))
        self.revert_button.setObjectName("link")
        self.revert_button.setToolTip(tr("Return the form to the selected piece as it is in the model"))
        self.revert_button.clicked.connect(self._load_selected)
        self.revert_button.hide()
        notice_row.addWidget(self.revert_button)
        outer.addLayout(notice_row)
        actions = QHBoxLayout()
        self.create_button = QPushButton(tr("＋ Add piece"))
        self.create_button.setObjectName("primary")
        self.create_button.setToolTip(tr("Add a new solid-wood piece to the project with the values in the form"))
        self.create_button.clicked.connect(self.create_piece)
        self.update_button = QPushButton(tr("✓ Apply changes"))
        self.update_button.setToolTip(tr("Update the selected piece with the values in the form"))
        self.update_button.clicked.connect(self.update_piece)
        for button in (self.create_button, self.update_button):
            button.setMinimumHeight(42)
            actions.addWidget(button)
        outer.addLayout(actions)
        return page

    def _build_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        top = QHBoxLayout()
        self.summary = QLabel("")
        self.summary.setWordWrap(True)
        top.addWidget(self.summary, 1)
        self.scope = NoWheelCombo()
        self.scope.addItem(tr("Piece in the form"), "form")
        self.scope.addItem(tr("All solid-wood pieces"), "project")
        self.scope.setToolTip(tr("Which pieces the stock list and the exports include"))
        self.scope.currentIndexChanged.connect(lambda *_: self._fill_tab())
        top.addWidget(fields.fit_contents(self.scope))     # quality round (U9)
        self.drawing_button = QPushButton(tr("Drawing PDF"))
        self.drawing_button.setObjectName("primary")
        self.drawing_button.setToolTip(tr("A4 landscape at a true scale: front, side and top views, a joint detail "
                                          "and a title block for every piece."))
        self.drawing_button.clicked.connect(self.export_drawing)
        self.stock_button = QPushButton(tr("Stock list CSV"))
        self.stock_button.clicked.connect(self.export_stock)
        self.boards_button = QPushButton(tr("Cutting plan PDF"))      # D+
        self.boards_button.setToolTip(tr("Which part comes out of which rough board: crosscut, rip, cut to length; "
                                         "the boards to buy and the yield."))
        self.boards_button.clicked.connect(self.export_boards)
        top.addWidget(self.drawing_button)
        top.addWidget(self.stock_button)
        top.addWidget(self.boards_button)
        layout.addLayout(top)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.drawing = SolidDrawing()
        splitter.addWidget(self.drawing)
        self.details = QTabWidget()
        splitter.addWidget(self.details)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        layout.addWidget(splitter, 1)

        stock = QWidget()
        stock_layout = QVBoxLayout(stock)
        headers = stock_headers()
        self.stock_table = QTableWidget(0, len(headers))
        self.stock_table.setHorizontalHeaderLabels(headers)
        self.stock_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.stock_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.stock_table.verticalHeader().setVisible(False)
        self.stock_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.stock_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        stock_layout.addWidget(self.stock_table, 1)
        waste_row = QHBoxLayout()
        waste_row.addWidget(QLabel(tr("Waste factor")))
        self.waste_input = NumberBox(0, 100, 5, 0, " %")
        self.waste_input.setValue(self.waste * 100)
        self.waste_input.setToolTip(tr("Added to the rough volume for knots, splits and offcuts when buying timber."))
        self.waste_input.valueChanged.connect(self._waste_changed)
        waste_row.addWidget(NumberField(self.waste_input))
        waste_row.addStretch()
        stock_layout.addLayout(waste_row)
        # D+: the rough boards for the cutting plan (a board to buy: the longest length, the usual width).
        # Quality round (U9): two rows, each box wide enough for "8000 mm" (one row cut the "mm" off at 1280 px).
        board_row = QGridLayout()
        board_row.setHorizontalSpacing(6)
        self.board_inputs: dict[str, NumberBox] = {}
        for key, label, low, high, step, tip in (
                ("board_length", tr("Boards up to"), 1000, 8000, 100, tr("The longest board to buy; shorter ones in "
                                                                          "500 mm steps when they do.")),
                ("board_width", tr("wide"), 50, 1000, 10, tr("The usual width of the boards to buy.")),
                ("end_margin", tr("checked ends"), 0, 300, 5, tr("Cut off each end of a rough board (end checks).")),
                ("edge_margin", tr("waney edges"), 0, 100, 1, tr("Ripped off each edge (wane, sapwood).")),
                ("kerf", tr("kerf"), 0, 10, 0.5, tr("The saw's cut."))):
            index = len(self.board_inputs)
            row, column = (0, index * 2) if index < 2 else (1, (index - 2) * 2)
            board_row.addWidget(QLabel(label), row, column)
            box = NumberBox(low, high, step, 1, " mm")
            box.setToolTip(tip)
            box.setValue(getattr(BoardSettings(), key))
            box.setMinimumWidth(box.fontMetrics().horizontalAdvance("8000,5 mm") + 24)
            self.board_inputs[key] = box
            board_row.addWidget(box, row, column + 1)
        board_row.setColumnStretch(6, 1)
        stock_layout.addLayout(board_row)
        self.totals_label = QLabel("")
        self.totals_label.setObjectName("hint")
        self.totals_label.setWordWrap(True)
        stock_layout.addWidget(self.totals_label)
        self.details.addTab(stock, tr("Stock list"))

        self.checks_text = QPlainTextEdit()
        self.checks_text.setReadOnly(True)
        self.details.addTab(self.checks_text, tr("Joints and checks"))

        self.hardware_table = QTableWidget(0, 3)
        self.hardware_table.setHorizontalHeaderLabels([tr("Hardware"), tr("Quantity"), tr("Unit")])
        self.hardware_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.hardware_table.verticalHeader().setVisible(False)
        self.hardware_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.details.addTab(self.hardware_table, tr("Hardware"))

        prices = QWidget()
        prices_layout = QVBoxLayout(prices)
        hint = QLabel(tr("Double-click a price to enter what you pay per m³ of rough timber. Prices are stored only on "
                         "this computer, outside the add-on, so updates never overwrite them."))
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        prices_layout.addWidget(hint)
        self.price_table = QTableWidget(0, 4)
        self.price_table.setHorizontalHeaderLabels([tr("Species"), tr("Density kg/m³"), tr("Movement % per 1 % "
                                                    "moisture"), tr("Price / m³")])
        self.price_table.verticalHeader().setVisible(False)
        self.price_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.price_table.itemChanged.connect(self._price_edited)
        prices_layout.addWidget(self.price_table, 1)
        save = QPushButton(tr("Save prices"))
        save.clicked.connect(self.app.save_prices)
        prices_layout.addWidget(save)
        self.details.addTab(prices, tr("Wood prices"))
        self._fill_prices()
        return tab

    # ------------------------------------------------------------------ mode
    def set_mode(self, mode: str) -> None:
        """Show the cabinet or the solid-wood part of the panel."""
        if mode not in ("cabinet", "solid", "canvas"):
            return
        self.mode = mode
        if self.type_choice.currentData() != mode:
            self.type_choice.blockSignals(True)
            self.type_choice.setCurrentIndex(self.type_choice.findData(mode))
            self.type_choice.blockSignals(False)
        solid = mode == "solid"
        kitchen = getattr(self.app, "kitchen", None)        # stage K: the room page goes away too
        if kitchen is not None and kitchen.mode != mode:
            kitchen.set_mode(mode)
        self.app.cabinet_page.setVisible(not solid)
        self.page.setVisible(solid)
        self.app.fronts_checkbox.setVisible(not solid)
        self.app.tabs.setCurrentWidget(self.tab if solid else self.app.drawing_tab)
        self.app._update_summary()
        self.app._controls()

    # ------------------------------------------------------------------ form
    def _spec(self) -> SolidFurniture:
        return self.form.spec()

    def pieces(self) -> list[dict[str, Any]]:
        return [m for m in (self.app.project or {}).get("solids", []) if "error" not in m]

    def _selected_model(self) -> dict[str, Any] | None:
        if not self.selected:
            return None
        return next((m for m in self.pieces() if m["name"] == self.selected), None)

    def _label(self) -> str:
        text = self.form.label_input.text().strip()
        if text:
            return text
        kind = self.form.kind
        count = sum(1 for m in self.pieces() if m["parameters"].get("kind") == kind)
        return f"{kind_name(kind)} {count + 1}"

    def form_is_dirty(self) -> bool:
        model = self._selected_model()
        if model is None or self._spec_error:
            return bool(self._spec_error)
        try:
            spec = self._spec()
        except ValueError:
            return True
        if model["parameters"] != asdict(spec) or model.get("label") != self.form.label_input.text().strip():
            return True
        if self.form.auto_position.isChecked():
            return False
        current, wanted = model.get("placement", {}), self.form.placement()
        return any(abs(current.get(k, 0.0) - wanted[k]) > 1e-6 for k in ("x", "y", "rotation"))

    def _form_changed(self, *_: Any) -> None:
        changed = False
        try:
            spec = self._spec()
        except ValueError as exc:
            self._spec_error = str(exc)
            self.drawing.set_spec(None, str(exc))
            self.notice.setObjectName("error")
            self.notice.setText(tr("⚠ This piece cannot be built with these values: {reason}", reason=str(exc)))
        else:
            self._spec_error = ""
            self.drawing.set_spec(spec)
            model = self._selected_model()
            changed = model is not None and self.form_is_dirty()
            self.notice.setObjectName("warning" if changed else "hint")
            if changed:
                self.notice.setText(tr("The form changed. Press 'Apply changes' to update the model."))
            elif model is None:
                self.notice.setText(tr("New piece: fill in the steps and press 'Add piece'."))
            else:
                self.notice.setText(tr("The form matches the selected piece."))
        self.notice.style().unpolish(self.notice)
        self.notice.style().polish(self.notice)
        self.revert_button.setVisible(self._selected_model() is not None and (changed or bool(self._spec_error)))
        self._fill_tab()
        self.controls()

    def apply_preset(self) -> None:
        key = self.form.preset_selector.currentData()
        if key not in PRESETS_BY_KEY:
            return
        preset = PRESETS_BY_KEY[key]
        species = self.form.species_input.currentText().strip()
        try:
            spec = preset.furniture(species=species) if species else preset.furniture()
        except ValueError:
            spec = preset.furniture()
        self.form.set_spec(spec)
        if self.selected is None:
            self.form.label_input.setText(self._numbered(preset.title))
        self._form_changed()
        self.app._message(tr("Template applied: {name}. Use Add/Apply to change the model.", name=preset.title), True)

    def _numbered(self, title: str) -> str:
        labels = {m.get("label", "") for m in self.pieces()}
        number = 1
        while f"{title} {number}" in labels:
            number += 1
        return f"{title} {number}"

    def _enter_create_mode(self) -> None:
        self.selected = None
        self.form.clear_overrides()
        self.piece_list.blockSignals(True)
        self.piece_list.clearSelection()
        self.piece_list.setCurrentRow(-1)
        self.piece_list.blockSignals(False)
        self.form.set_identity("", {"x": 0.0, "y": 0.0, "rotation": 0.0}, True)
        self._form_changed()

    def _piece_clicked(self, current: QListWidgetItem | None, _previous: Any = None) -> None:
        if current is None:
            return
        name = current.data(Qt.ItemDataRole.UserRole)
        if name == self.selected:
            return
        if self.selected is not None and self.form_is_dirty():
            model = self._selected_model() or {}
            choice = self.app.ask_unapplied(model.get("label", model.get("name", "")))
            if choice == "apply":
                self.update_piece()
                if self.form_is_dirty():
                    choice = "cancel"
            if choice == "cancel":
                self._refresh_list()
                return
        self.selected = name
        self._load_selected()
        self._refresh_parts()

    def _load_selected(self) -> None:
        model = self._selected_model()
        if model is None:
            return
        self.form.set_spec(SolidFurniture(**model["parameters"]))
        self.form.set_identity(model.get("label", ""), model.get("placement", {}), False)
        self._form_changed()

    def select_piece(self, name: str) -> bool:
        """A part clicked in the 3D view selects its piece; unsent form edits are never discarded."""
        if self.app._busy or not any(m["name"] == name for m in self.pieces()):
            return False
        if self.mode != "solid":
            self.set_mode("solid")
        if name == self.selected:
            return False
        if self.form_is_dirty():
            self.app._message(tr("Apply or undo the form changes first, then pick another piece."), False)
            return False
        self.selected = name
        self._refresh_list()
        self._load_selected()
        return True

    # ------------------------------------------------------------------ commands
    def _placement(self, spec: SolidFurniture, creating: bool) -> dict[str, float]:
        if not self.form.auto_position.isChecked():
            return self.form.placement()
        others = [m for m in self.pieces() if creating or m["name"] != self.selected]
        right = max((m.get("placement", {}).get("x", 0.0) + _outer(m)[0] for m in others), default=None)
        x = 0.0 if right is None else right + PIECE_GAP
        if not creating and self._selected_model() is not None:
            current = self._selected_model().get("placement", {})
            return {"x": current.get("x", x), "y": current.get("y", 0.0), "z": 0.0,
                    "rotation": current.get("rotation", 0.0)}
        return {"x": x, "y": -ROOM_SETBACK - spec.width, "z": 0.0, "rotation": 0.0}

    def _payload(self, spec: SolidFurniture, creating: bool) -> dict[str, Any]:
        return {"document": self.app.document, "name": self.app.selected, "solid": None if creating else self.selected,
                "spec": asdict(spec), "label": self._label(), "placement": self._placement(spec, creating)}

    def create_piece(self) -> None:
        self.app.commit_typing()
        try:
            spec = self._spec()
        except ValueError as exc:
            self.app._message(str(exc), False)
            return
        self.app._dispatch("solid_create", self._payload(spec, True))

    def update_piece(self) -> None:
        self.app.commit_typing()
        if self._selected_model() is None:
            return
        try:
            spec = self._spec()
        except ValueError as exc:
            self.app._message(str(exc), False)
            return
        self.app._dispatch("solid_update", self._payload(spec, False))

    def duplicate_selected(self) -> None:
        model = self._selected_model()
        if model is None:
            return
        spec = SolidFurniture(**model["parameters"])
        right = max(m.get("placement", {}).get("x", 0.0) + _outer(m)[0] for m in self.pieces())
        placement = {**model.get("placement", {}), "x": right + PIECE_GAP}
        self.app._dispatch("solid_create", {"document": self.app.document, "name": self.app.selected,
                                            "spec": asdict(spec), "placement": placement,
                                            "label": tr("{name} copy", name=model.get("label", ""))})

    def delete_selected(self, confirm: bool = True) -> None:
        model = self._selected_model()
        if model is None:
            return
        if confirm:
            answer = fields.ask(
                self.app._dialog_parent(), tr("Delete piece"),
                tr("Delete '{name}' and its {count} parts from the project?\nFreeCAD's Undo can bring it back.",
                   name=model.get("label", model["name"]), count=model["part_count"]), danger=True)
            if not answer:
                return
        self.app._dispatch("solid_delete", {"document": self.app.document, "name": self.app.selected,
                                            "solid": self.selected})

    # ------------------------------------------------------------------ part exceptions (D+)
    def _model_spec(self) -> SolidFurniture | None:
        model = self._selected_model()
        if model is None:
            return None
        try:
            return SolidFurniture(**model["parameters"])
        except (TypeError, ValueError):
            return None

    def _refresh_parts(self) -> None:
        """The exception list and the part editor follow the selected piece as it is in the model."""
        from mobilya.services import solid_overrides
        spec = self._model_spec()
        ready = self.app.cad is not None and not self.app._busy
        self.exceptions_box.set_rows(solid_overrides.exceptions(spec) if spec else [], enabled=ready)
        self.part_button.setVisible(spec is not None)
        if spec is None or not self.part_button.isChecked():
            self.part_editor.set_parts([])
            return
        self.part_editor.set_parts([(p.role, p.name) for p in spec.parts()], keep=self.part_editor.role)
        self._fill_part()

    def _fill_part(self) -> None:
        from mobilya.services import solid_overrides
        spec, role = self._model_spec(), self.part_editor.role
        if spec is None or role is None:
            return
        ready = self.app.cad is not None and not self.app._busy
        self.part_editor.set_settings(solid_overrides.adjustable(spec, role), enabled=ready)

    def change_part(self, role: str, changes: list) -> bool:
        """Settings of one part after the rules: one model change, one Undo step (refused with the reason)."""
        if self._selected_model() is None or not changes:
            return False
        if self.form_is_dirty():
            self.app._message(tr("Apply or undo the form changes first, then change the part."), False)
            return False
        return self.app._dispatch(PART_KIND, {"document": self.app.document, "name": self.app.selected,
                                              "solid": self.selected, "title": "Change part",
                                              "changes": [(role, key, value) for key, value in changes]})

    def reset_part(self, role: str, key: str, orphan: bool = False) -> bool:
        """A part back to the rule (or an exception without a part removed): one model change, one Undo step."""
        if self._selected_model() is None:
            return False
        if self.form_is_dirty():
            self.app._message(tr("Apply or undo the form changes first, then change the part."), False)
            return False
        title = "Remove part exception" if orphan else "Reset part to the rule"
        return self.app._dispatch(PART_KIND, {"document": self.app.document, "name": self.app.selected,
                                              "solid": self.selected, "title": title, "changes": [(role, key, None)]})

    # ------------------------------------------------------------------ results
    def on_result(self, result: dict[str, Any]) -> None:
        """Called by the app after every model operation (its own and the cabinets')."""
        kind = result["kind"]
        clean = self.selected is not None and not self.form_is_dirty()
        if kind in SOLID_KINDS:
            self.selected = result.get("solid")
        if self.selected is not None and self._selected_model() is None:
            self.selected = None
        self._refresh_list()
        if kind in ("solid_create", "solid_update", PART_KIND) or (clean and self.selected):
            self._load_selected()
        elif self.selected is None and (kind in SOLID_KINDS or kind in ("new_project", "open", "select")):
            self._enter_create_mode()
        project = self.app.project or {}
        if kind in ("open", "select") and project.get("solids") and not project.get("cabinets"):
            self.set_mode("solid")
        stale = [m.get("label", m["name"]) for m in project.get("solids", []) if m.get("stale")]
        if stale:
            self.app._message(tr("The solid-wood parts are out of date: {names}. Select the piece and press 'Apply "
                                 "changes'.", names=", ".join(stale)), False)
        for problem in project.get("solids", []):
            if "error" in problem:
                self.app._message(f"{problem['label']}: {problem['error']}", False)
        model = self._selected_model()
        if kind in ("solid_create", "solid_update") and model:
            self.app._message(tr("{count} separate solid parts verified.", count=model["part_count"]), True)
        self._refresh_parts()
        self._fill_tab()
        self.controls()

    def refresh(self) -> None:
        """The project was read again (or closed): lists and analyses follow."""
        if self.selected is not None and self._selected_model() is None:
            self.selected = None
        self._refresh_list()
        self._fill_prices()
        self._refresh_parts()
        self._fill_tab()
        self.controls()
        self.apply_experimental()          # a project with solid-wood pieces shows their type and tab

    def _refresh_list(self) -> None:
        self.piece_list.blockSignals(True)
        self.piece_list.clear()
        for model in self.pieces():
            p = model["parameters"]
            item = QListWidgetItem(f"{model.get('label', model['name'])}  ·  {kind_name(p['kind'])}  ·  "
                                   f"{outer_text(SolidFurniture(**p))} mm")
            item.setData(Qt.ItemDataRole.UserRole, model["name"])
            self.piece_list.addItem(item)
            if model["name"] == self.selected:
                self.piece_list.setCurrentItem(item)
        self.piece_list.setVisible(self.piece_list.count() > 0)
        self.piece_list.blockSignals(False)

    def controls(self) -> None:
        app = self.app
        idle = not app._busy
        ready = app.cad is not None and idle
        valid = not self._spec_error
        self.create_button.setEnabled(ready and valid)
        self.update_button.setEnabled(ready and valid and self.selected is not None)
        self.duplicate_button.setEnabled(ready and self.selected is not None)
        self.delete_button.setEnabled(ready and self.selected is not None)
        self.new_button.setEnabled(idle)
        self.exceptions_box.set_enabled(ready)
        self.part_editor.set_enabled(ready)
        self.part_button.setEnabled(idle)
        self.piece_list.setEnabled(idle)
        self.type_choice.setEnabled(idle)
        offline = valid or bool(self.pieces())
        self.drawing_button.setEnabled(offline)
        self.stock_button.setEnabled(offline)
        self.boards_button.setEnabled(offline)
        if self.mode == "solid":
            # The cabinet form is hidden: its toolbar commands (Add cabinet, Apply…) wait for cabinet mode.
            for button in (app.create_button, app.update_button, app.duplicate_button, app.delete_button):
                button.setEnabled(False)
        has_pieces = ready and app.document is not None and bool(self.pieces())
        if has_pieces:
            # Saving, the report and STEP also serve a project of solid-wood pieces only.
            for button in (app.save_button, app.report_button, app.step_button):
                button.setEnabled(True)
        self.create_button.setObjectName("primary" if self.selected is None else "")
        self.update_button.setObjectName("primary" if self.selected is not None else "")
        for button in (self.create_button, self.update_button):
            button.style().unpolish(button)
            button.style().polish(button)

    # ------------------------------------------------------------------ analysis
    def _species(self, name: str):
        return self.app.catalog.species_for(name)

    def sheets(self, scope: str | None = None) -> list[SolidSheet]:
        scope = scope or self.scope.currentData()
        if scope == "project":
            result = []
            for model in self.pieces():
                spec = SolidFurniture(**model["parameters"])
                result.append(SolidSheet(model.get("label", model["name"]), spec, self._species(spec.species),
                                         self.unit_id(model["name"]), self.app.catalog.woods(spec)))
            return result
        spec = self._spec()
        return [SolidSheet(self._label(), spec, self._species(spec.species), self.unit_id(self.selected),
                           self.app.catalog.woods(spec))]

    def unit_id(self, name: str | None) -> str:
        """``M1-S2`` for a piece of the project (stage E1); a piece still in the form gets the next number."""
        from mobilya.domain.production import SOLID_UNIT, fixed_numbers, piece_codes, production_id
        codes = piece_codes([model.get("name", "") for model in self.pieces()], fixed_numbers(self.pieces()))
        if name not in codes:
            numbers = [int(code[len(SOLID_UNIT):]) for code in codes.values()]
            following = (self.app.project or {}).get("next_numbers", {}).get(SOLID_UNIT)   # E+: the counter
            return production_id(self.app.project_code(),
                                 f"{SOLID_UNIT}{following or max(numbers, default=0) + 1}", "")
        return production_id(self.app.project_code(), codes[name], "")

    def report_part(self) -> tuple[list[SolidSheet], str, float] | None:
        """What the production report prints about solid wood: every piece of the project."""
        sheets = self.sheets("project")
        return (sheets, self.app.catalog.currency, self.waste) if sheets else None

    def _fill_tab(self) -> None:
        try:
            sheets = self.sheets()
        except ValueError:
            sheets = []
        rows = []
        for sheet in sheets:
            rows += stock_rows(sheet.spec, sheet.label, sheet.code)
        grouped = group_stock(rows)
        self.stock_table.setRowCount(len(grouped))
        for index, row in enumerate(grouped):
            cells = [row.part_name, row.piece, str(row.quantity), " × ".join(i18n.number(v) for v in row.net),
                     " × ".join(i18n.number(v) for v in row.rough), row.species, row.note, compact_ids(row.part_id)]
            for column, text in enumerate(cells):
                item = QTableWidgetItem(text)
                if column == 2:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.stock_table.setItem(index, column, item)
        species = {name: wood for sheet in sheets for name, wood in sheet.woods.items()}
        lines = []
        for total in totals(rows, species, self.waste):
            price = total.species.price
            cost = tr("{cost} {currency}", cost=i18n.money(total.cost), currency=self.app.catalog.currency) if price \
                else tr("no price")
            values = dict(species=total.species.name, net=f"{total.net_m3:.4f}", rough=f"{total.rough_m3:.4f}",
                          buy=f"{total.purchase_m3:.4f}", feet=f"{total.board_feet:.1f}",
                          share=f"{total.yield_share:.0%}", weight=f"{total.weight:.1f}", cost=cost)
            if language() == "en":   # board feet are an American unit
                lines.append(tr("{species}: net {net} m³ · rough {rough} m³ · buy {buy} m³ ({feet} board feet) · "
                                "yield {share} · {weight} kg · {cost}", **values))
            else:
                lines.append(tr("{species}: net {net} m³ · rough {rough} m³ · buy {buy} m³ · yield {share} · "
                                "{weight} kg · {cost}", **values))
        self.totals_label.setText("\n".join(lines))
        hardware: dict[str, list] = {}
        for sheet in sheets:
            for item in solid_hardware(sheet.spec):
                known = hardware.setdefault(item.key, [item.name, 0, item.unit])
                known[1] += item.quantity
        self.hardware_table.setRowCount(len(hardware))
        for index, (name, quantity, unit) in enumerate(hardware.values()):
            for column, text in enumerate((name, str(quantity), unit)):
                self.hardware_table.setItem(index, column, QTableWidgetItem(text))
        texts = []
        for sheet in sheets:
            texts.append(f"{sheet.label} — {kind_name(sheet.spec.kind)}")
            texts += [f"  {count} × {text}" for text, count, _ in joint_summary(sheet.spec.joints())]
            texts += [("  ✓ " if f.ok else "  ⚠ ") + f"{f.label}: {f.value}" for f in figures(sheet.spec, sheet.species,
                                                                                         sheet.others)]
            texts += ["  ⚠ " + w.message for w in check_solid(sheet.spec, sheet.species, sheet.others)]
            if not sheet.species.known:
                texts.append("  ℹ " + tr("{species} is not in the catalogue; typical values were used.",
                                         species=sheet.species.name))
            texts.append("")
        self.checks_text.setPlainText("\n".join(texts).strip())
        if sheets and self.scope.currentData() == "form":
            sheet = sheets[0]
            weight = next(f.value for f in figures(sheet.spec, sheet.species, sheet.others) if f.key == "weight")
            warnings = len(check_solid(sheet.spec, sheet.species, sheet.others))
            self.summary.setText(tr("{name}: {parts} parts · {weight} · {warnings} warnings", name=sheet.label,
                                    parts=len(sheet.spec.parts()), weight=weight, warnings=warnings)
                                 + f" · {outer_text(sheet.spec)} mm")
        elif sheets:
            self.summary.setText(tr("{count} solid-wood pieces in the project", count=len(sheets)))
        else:
            self.summary.setText(self._spec_error or tr("No solid-wood piece yet."))

    def _waste_changed(self, value: float) -> None:
        self.waste = value / 100
        self._fill_tab()

    def _fill_prices(self) -> None:
        self.price_table.blockSignals(True)
        species = self.app.catalog.species
        self.price_table.setRowCount(len(species))
        for row, item in enumerate(species):
            cells = [item.name, i18n.number(item.density), i18n.number(item.movement * 100, ".3f"),
                     i18n.number(item.price) if item.price else ""]
            for column, text in enumerate(cells):
                cell = QTableWidgetItem(text)
                if column == 3:
                    cell.setData(Qt.ItemDataRole.UserRole, item.name)
                    cell.setToolTip(tr("Enter a price per m³"))
                else:
                    cell.setFlags(cell.flags() & ~Qt.ItemFlag.ItemIsEditable)
                if column:
                    cell.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.price_table.setItem(row, column, cell)
        self.price_table.blockSignals(False)

    def _price_edited(self, item: QTableWidgetItem) -> None:
        if item.column() != 3:
            return
        name = item.data(Qt.ItemDataRole.UserRole)
        text = item.text().strip().replace(" ", "")
        if "," in text:
            text = text.replace(".", "").replace(",", ".")
        try:
            price = float(text) if text else 0.0
            if price < 0 or price != price or price == float("inf"):
                raise ValueError
        except ValueError:
            self.app._message(tr("A price must be zero or a positive number (e.g. 1250,50)."), False)
            QTimer.singleShot(0, self._fill_prices)
            return
        self.app.catalog = self.app.catalog.with_species(replace(self._species(name), price=price))
        self.app._catalog_dirty = True
        QTimer.singleShot(0, self._fill_tab)

    # ------------------------------------------------------------------ exports
    def export_drawing(self) -> None:
        path = self.app._save_name(tr("Drawing PDF"), tr("drawing"), ".pdf", "PDF (*.pdf)")
        if path:
            self.export_drawing_path(path)

    def export_drawing_path(self, path: Path) -> None:
        if path.suffix.lower() != ".pdf":
            path = path.with_suffix(".pdf")

        def write() -> str:
            sheets = self.sheets()
            if not sheets:
                raise FurnitureError(tr("There is no solid-wood piece to draw."))
            return write_solid_drawing_pdf(sheets, path.resolve(), (self.app.project or {}).get("label", ""))
        self.app._offline_export(write, tr("Drawing saved: {result}"), tr("Fix the values for the drawing: "))

    def board_settings(self) -> BoardSettings:
        return BoardSettings(**{key: box.value() for key, box in self.board_inputs.items()})

    def export_boards(self) -> None:
        path = self.app._save_name(tr("Cutting plan PDF"), tr("cutting_plan"), ".pdf", "PDF (*.pdf)")
        if path:
            self.export_boards_path(path)

    def export_boards_path(self, path: Path) -> None:
        from mobilya.domain.solid.boards import plan_boards
        from mobilya.ui.board_pdf import write_board_plan_pdf
        if path.suffix.lower() != ".pdf":
            path = path.with_suffix(".pdf")

        def write() -> str:
            rows = [row for sheet in self.sheets() for row in stock_rows(sheet.spec, sheet.label, sheet.code)]
            plan = plan_boards(rows, (), self.board_settings())
            return write_board_plan_pdf(plan, path.resolve(), (self.app.project or {}).get("label", ""))
        self.app._offline_export(write, tr("Cutting plan saved: {result}"),
                                 tr("Fix the values for the cutting plan: "))

    def export_stock(self) -> None:
        path = self.app._save_name(tr("Stock list CSV"), tr("stock_list"), ".csv", "CSV (*.csv)")
        if path:
            self.export_stock_path(path)

    def export_stock_path(self, path: Path) -> None:
        if path.suffix.lower() != ".csv":
            path = path.with_suffix(".csv")

        def write() -> str:
            rows = [row for sheet in self.sheets() for row in stock_rows(sheet.spec, sheet.label, sheet.code)]
            return export_stock_csv(rows, path.resolve())
        self.app._offline_export(write, tr("Stock list saved: {result}"), tr("Fix the values for the stock list: "))
