"""The furniture type at the top of the Freeniture panel (November 2026, out of the solid-wood panel it lived in).

``FurnitureTypes`` belongs to ``MobilyaApp`` (``app.types``). ``type_choice`` is the one choice every page follows
(the cabinet steps, the kitchen's room, bound parts): each page connects to it and shows itself for its own type.
Users do not see it: ``group_types`` shows the types in two rows by what they are for — board furniture or the
kitchen — and, under board furniture, the way it is designed (a cabinet by its numbers or a bound part between faces).
"""
from typing import Any

from mobilya.i18n import tr
from mobilya.ui.fields import Segmented
from mobilya.ui.qt import QLabel, QObject, QVBoxLayout, QWidget

FAMILIES = (("board", "Board furniture"), ("room", "Kitchen"))
BOARD_MODES = ("cabinet", "bound")


class FurnitureTypes(QObject):
    def __init__(self, app: Any) -> None:
        super().__init__()
        self.app = app
        self.mode = "cabinet"
        layout = app.panel.layout()
        # November 2026: the steps sit in the splitter with the product tree; the switch goes above it.
        self.anchor = app.cabinet_page if layout.indexOf(app.cabinet_page) >= 0 else app.tree_splitter
        layout.insertWidget(layout.indexOf(self.anchor), self._build_switch())
        self.type_choice.currentIndexChanged.connect(lambda *_: self.set_mode(self.type_choice.currentData()))

    # ------------------------------------------------------------------ layout
    def _build_switch(self) -> QWidget:
        box = QWidget()
        row = QVBoxLayout(box)      # the choices get the panel's whole width
        row.setContentsMargins(0, 2, 0, 2)
        row.setSpacing(2)
        row.addWidget(QLabel(tr("Furniture type")))
        self.type_choice = Segmented()
        self.type_choice.addItem(tr("Cabinet furniture"), "cabinet")
        self.type_choice.setToolTip(tr("Board furniture: cabinets, wardrobes, tables and beds built from sheet "
                                       "materials."))
        row.addWidget(self.type_choice, 1)
        self._switch_row = row
        return box

    def group_types(self) -> None:
        """The furniture types in two rows by what they are for (called when every page has put its type in):
        board furniture or the room; under board furniture the way it is designed. ``type_choice`` keeps being the
        one choice every page follows; it is only not shown."""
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
        self.method_choice.setToolTip(tr("How the board furniture is designed: a cabinet by its numbers or a bound "
                                         "part between faces you choose."))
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
        family = "room" if mode == "room" else "board"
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
        family = "room" if mode == "room" else "board"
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
        """November 2026: bound parts are experimental and hidden unless shown (⚙ › Hidden menus). The type in use
        keeps its button (a bound part picked in 3D still opens its page)."""
        from mobilya import experimental
        if not hasattr(self, "family_choice"):
            return
        on = experimental.enabled()
        mode = self.type_choice.currentData()
        modes = {"cabinet"} | (set(BOARD_MODES) if on else {mode} & set(BOARD_MODES))
        for data, button in zip(self.method_choice._data, self.method_choice.buttons()):
            button.setVisible(data in modes)
        family = "room" if mode == "room" else "board"
        self.method_choice.setVisible(family == "board" and len(modes) > 1)

    # ------------------------------------------------------------------ mode
    def set_mode(self, mode: str) -> None:
        """Cabinet furniture: its steps, the fronts box and the drawing; the other types show their own pages."""
        self.mode = mode
        if mode != "cabinet":
            return
        kitchen = getattr(self.app, "kitchen", None)        # stage K: the room page goes away
        if kitchen is not None and kitchen.mode != mode:
            kitchen.set_mode(mode)
        self.app.cabinet_page.setVisible(True)
        self.app.fronts_checkbox.setVisible(True)
        self.app.tabs.setCurrentWidget(self.app.drawing_tab)
        self.app._update_summary()
        self.app._controls()

    def controls(self) -> None:
        self.type_choice.setEnabled(not self.app._busy)
