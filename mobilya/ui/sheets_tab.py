"""The "Drawing sheets" tab (November 2026): technical drawing pages laid out by hand, like a drafting program.

A sheet is a paper (A4–A0, landscape or portrait) with its border and title block. Put a cabinet's front, side or
top view on it, take a section from a view (Section: drag across the view, up or down for a vertical line, sideways
for a horizontal one) and a detail from a view or a section (Detail: press at the centre and drag out the circle).
Every view can be dragged where it should stand; a section line is dragged along its view to move the section, a
detail's circle to move the detail. A view's scale, a section's side, the title block's texts and the paper are set
above and beside the sheet. The wheel zooms, the middle button (or Space with the left one) pans. Each change is
kept in the project file at once (``drawing_sheets``); Undo here takes back the last one, Redo puts it back: Ctrl+Z
and Ctrl+Y (Ctrl+Shift+Z) are the sheets' own while the tab is in front and has the keyboard, never FreeCAD's undo of
the model (November 2026). "Save PDF" writes every
sheet, one page each at its paper size and true scale (``export_sheets_pdf`` does the same).
"""
from dataclasses import replace
from pathlib import Path
import math
from typing import Any

from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.services import sheets as SH
from mobilya.ui import fields
from mobilya.ui.fields import NoWheelCombo, hint_label
from mobilya.ui.qt import (
    QColor, QEvent, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QObject, QPainter, QPen, QPointF, QPushButton,
    QRectF, QSplitter, Qt, QVBoxLayout, QWidget, Signal,
)
from mobilya.ui.sheet_paint import paint_sheet, pictures_of

BASE_TEXTS = (("front", "Front view"), ("side", "Side view"), ("top", "Top view"), ("left", "Left side view"))


def undo_key(event: Any) -> str:
    """"undo" for Ctrl+Z, "redo" for Ctrl+Y or Ctrl+Shift+Z, else ""."""
    modifiers = event.modifiers()
    if not modifiers & Qt.KeyboardModifier.ControlModifier or modifiers & Qt.KeyboardModifier.AltModifier:
        return ""
    if event.key() == Qt.Key.Key_Z:
        return "redo" if modifiers & Qt.KeyboardModifier.ShiftModifier else "undo"
    return "redo" if event.key() == Qt.Key.Key_Y else ""


class UndoKeys(QObject):
    """November 2026: Ctrl+Z and Ctrl+Y on the "Drawing sheets" tab take back (and put back) the sheets' changes.
    FreeCAD's Undo and Redo are shortcuts of its main window, and a shortcut goes before a key press: without this a
    Ctrl+Z on a sheet took back the last change of the cabinets instead. Watches the outputs' tabs: a key that reaches
    them (the sheet, a button, the tab's header) while the sheets are in front is claimed (ShortcutOverride) and then
    done. A text box keeps its own Ctrl+Z for its text."""

    def __init__(self, tabs: Any, page: Any, act: Any) -> None:
        super().__init__(tabs)
        self.tabs, self.page, self.act = tabs, page, act
        tabs.installEventFilter(self)

    def eventFilter(self, watched: Any, event: Any) -> bool:  # noqa: N802 - Qt API
        kind = event.type()
        if kind not in (QEvent.Type.ShortcutOverride, QEvent.Type.KeyPress) or self.tabs.currentWidget() is not                 self.page:
            return False
        what = undo_key(event)
        if not what:
            return False
        event.accept()
        if kind == QEvent.Type.KeyPress:
            self.act(what)
        return True
PICK = 7.0                      # px: how near a line or a circle's edge a press picks it
SNAP = 10.0                     # px: how near a corner a measure's end snaps to it
NUDGE = (1.0, 10.0)             # paper mm an arrow key moves the chosen view (with Shift: the second)
MAX_UNDO = 30


ARROWS = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0), Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}


class SheetCanvas(QWidget):
    """The sheet on screen: zoom, pan, and the presses the controller turns into changes."""
    pressed = Signal(QPointF, object)
    moved = Signal(QPointF, object)
    released = Signal(QPointF, object)
    deleteRequested = Signal()
    undoRequested = Signal()
    nudgeRequested = Signal(float, float)       # November 2026: the arrow keys move the chosen view (paper mm)
    escapeRequested = Signal()                  # … Escape puts a tool (section, detail, measure) down
    doubleClicked = Signal(QPointF)

    def __init__(self) -> None:
        super().__init__()
        self.setMinimumSize(420, 320)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.sheet: SH.Sheet | None = None
        self.pictures: dict = {}
        self.selected = ""
        self.info: dict = {}
        self.own: dict = {}
        self.zoom = 0.0                 # px per paper mm; 0 = fit the widget
        self.pan = QPointF(0, 0)
        self.drawn = None
        self.rubber: tuple | None = None    # ("line", a, b) or ("circle", centre, radius) while drawing
        self._panning: QPointF | None = None
        self._space = False
        self.message = ""

    # --- the mapping -----------------------------------------------------------------------------------------------
    def k(self) -> float:
        if self.sheet is None:
            return 1.0
        if self.zoom:
            return self.zoom
        width, height = self.sheet.size
        return max(min((self.width() - 24) / width, (self.height() - 24) / height), 0.2)

    def origin(self) -> QPointF:
        if self.sheet is None:
            return QPointF(0, 0)
        width, height = self.sheet.size
        k = self.k()
        return QPointF((self.width() - width * k) / 2, (self.height() - height * k) / 2) + self.pan

    def to_paper(self, point: QPointF) -> tuple[float, float]:
        k, origin = self.k(), self.origin()
        return (point.x() - origin.x()) / k, (point.y() - origin.y()) / k

    def fit(self) -> None:
        self.zoom, self.pan = 0.0, QPointF(0, 0)
        self.update()

    # --- painting --------------------------------------------------------------------------------------------------
    def paintEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        painter = QPainter(self)
        try:
            painter.fillRect(self.rect(), QColor("#8f979f"))
            if self.sheet is None:
                painter.setPen(QColor("white"))
                painter.drawText(QRectF(self.rect()).adjusted(20, 20, -20, -20),
                                 int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap), self.message)
                self.drawn = None
                return
            self.drawn = paint_sheet(painter, self.sheet, self.pictures, self.origin(), self.k(), self.selected,
                                     self.info, self.own)
            if self.rubber is not None:
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                painter.setPen(QPen(QColor("#1f6fd1"), 1.4, Qt.PenStyle.DashLine))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                if self.rubber[0] == "line":
                    painter.drawLine(self.rubber[1], self.rubber[2])
                else:
                    painter.drawEllipse(self.rubber[1], self.rubber[2], self.rubber[2])
        finally:
            painter.end()

    # --- the mouse and the keys ------------------------------------------------------------------------------------
    @staticmethod
    def _point(event: Any) -> QPointF:
        return event.position() if hasattr(event, "position") else QPointF(event.pos())

    def mousePressEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        point = self._point(event)
        if event.button() == Qt.MouseButton.MiddleButton or (self._space and
                                                              event.button() == Qt.MouseButton.LeftButton):
            self._panning = point
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self.setFocus()
            self.pressed.emit(point, event)

    def mouseMoveEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        point = self._point(event)
        if self._panning is not None:
            if not self.zoom:
                self.zoom = self.k()
            self.pan += point - self._panning
            self._panning = point
            self.update()
            return
        self.moved.emit(point, event)

    def mouseReleaseEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        if self._panning is not None:
            self._panning = None
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self.released.emit(self._point(event), event)

    def mouseDoubleClickEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        if event.button() == Qt.MouseButton.LeftButton:
            self.doubleClicked.emit(self._point(event))

    def wheelEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        if self.sheet is None:
            return
        point = self._point(event)
        before = self.to_paper(point)
        factor = 1.15 if event.angleDelta().y() > 0 else 1 / 1.15
        self.zoom = min(max(self.k() * factor, 0.3), 40.0)
        after = self.origin() + QPointF(before[0] * self.zoom, before[1] * self.zoom)
        self.pan += point - after
        self.update()

    def keyPressEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        if event.key() == Qt.Key.Key_Space:
            self._space = True
        elif event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.deleteRequested.emit()
        elif event.key() == Qt.Key.Key_Escape:
            self.escapeRequested.emit()
        elif event.key() in ARROWS:
            step = NUDGE[1] if event.modifiers() & Qt.KeyboardModifier.ShiftModifier else NUDGE[0]
            dx, dy = ARROWS[event.key()]
            event.accept()
            self.nudgeRequested.emit(dx * step, dy * step)
        elif undo_key(event) == "undo":
            event.accept()                  # done here: not again by the tab's keys (``UndoKeys``)
            self.undoRequested.emit()
        else:
            super().keyPressEvent(event)

    def keyReleaseEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        if event.key() == Qt.Key.Key_Space:
            self._space = False
        super().keyReleaseEvent(event)


class SheetsController:
    @property
    def selected(self) -> str:
        """The chosen view or measure (its id); choosing one alone lets the others go (``also``)."""
        return self._selected

    @selected.setter
    def selected(self, value: str) -> None:
        self._selected = value
        self.also = set()

    def _chosen(self) -> set[str]:
        return ({self._selected} | self.also) - {""}

    def __init__(self, app: Any) -> None:
        self.app = app
        self.sheet_id = ""
        self.also: set[str] = set()     # November 2026: the views and measures chosen with Ctrl besides ``selected``
        self.selected = ""
        self.mode = "select"            # select | section | detail | measure
        self._drag: dict | None = None
        self._undo: list[str] = []
        self._redo: list[str] = []      # November 2026: what Undo took back, for Redo
        self._nudged = ""               # the view the last change moved by the arrow keys (one Undo takes them all)
        self.working: SH.Sheet | None = None
        self.tab = self._build()
        app.tabs.addTab(self.tab, tr("Drawing sheets"))
        self.keys = UndoKeys(app.tabs, self.tab, self.key_pressed)

    # ------------------------------------------------------------------ building
    def _build(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        row = QHBoxLayout()
        row.addWidget(QLabel(tr("Sheet")))
        self.sheet_box = NoWheelCombo()
        self.sheet_box.currentIndexChanged.connect(lambda *_: self._sheet_chosen())
        row.addWidget(fields.fit_contents(self.sheet_box))
        self.new_button = QPushButton(tr("＋ Sheet"))
        self.new_button.clicked.connect(self.new_sheet)
        row.addWidget(self.new_button)
        self.drop_button = QPushButton(tr("Delete sheet"))
        self.drop_button.clicked.connect(self.delete_sheet)
        row.addWidget(self.drop_button)
        self.paper = NoWheelCombo()
        for name in SH.PAPERS:
            self.paper.addItem(name, name)
        self.paper.currentIndexChanged.connect(lambda *_: self._paper_changed())
        row.addWidget(self.paper)
        self.orientation = NoWheelCombo()
        self.orientation.addItem(tr("Landscape"), "landscape")
        self.orientation.addItem(tr("Portrait"), "portrait")
        self.orientation.currentIndexChanged.connect(lambda *_: self._paper_changed())
        row.addWidget(self.orientation)
        row.addStretch(1)
        self.undo_button = QPushButton(tr("Undo"))
        self.undo_button.setToolTip(tr("Take back the last change of the sheets (Ctrl+Z)"))
        self.undo_button.clicked.connect(self.undo)
        row.addWidget(self.undo_button)
        self.redo_button = QPushButton(tr("Redo"))
        self.redo_button.setToolTip(tr("Put back the change of the sheets taken back last (Ctrl+Y)"))
        self.redo_button.clicked.connect(self.redo)
        row.addWidget(self.redo_button)
        self.fit_button = QPushButton(tr("Fit"))
        self.fit_button.setToolTip(tr("The whole sheet in the window (the wheel zooms, the middle button pans)"))
        row.addWidget(self.fit_button)
        self.pdf_button = QPushButton(tr("Save PDF"))
        self.pdf_button.setObjectName("primary")
        self.pdf_button.setToolTip(tr("Every sheet of the project, a page each at its paper size and true scale"))
        self.pdf_button.clicked.connect(self.export_pdf)
        row.addWidget(self.pdf_button)
        layout.addLayout(row)

        tools = QHBoxLayout()
        tools.addWidget(QLabel(tr("Cabinet")))
        self.cabinet = NoWheelCombo()
        tools.addWidget(fields.fit_contents(self.cabinet))
        self.view_buttons = []
        # November 2026: the three views at once, laid out as the first-angle projection lays them out
        self.three_button = QPushButton(tr("3 views"))
        self.three_button.setToolTip(tr("Front, top and left side view at once, as the European method (first-angle "
                                        "projection) lays them out: the top view under the front view, the left side "
                                        "view to its right, in line and at one scale"))
        self.three_button.clicked.connect(lambda *_: self.add_three_views())
        tools.addWidget(self.three_button)
        self.view_buttons.append(self.three_button)
        # one view at a time from a menu (November 2026: four views and the measures' tools take the row's room)
        from mobilya.ui.qt import QMenu
        self.view_menu_button = QPushButton(tr("sheet|View"))
        self.view_menu_button.setToolTip(tr("Put this view of the cabinet on the sheet (then drag it where it should "
                                            "stand)"))
        menu = QMenu(self.view_menu_button)
        self.view_actions = {}
        for key, text in BASE_TEXTS:
            action = menu.addAction(tr(text))
            action.triggered.connect(lambda *_, k=key: self.add_view(k))
            self.view_actions[key] = action
        self.view_menu_button.setMenu(menu)
        tools.addWidget(self.view_menu_button)
        self.view_buttons.append(self.view_menu_button)
        self.section_button = QPushButton(tr("Section"))
        self.section_button.setCheckable(True)
        self.section_button.setToolTip(tr("Drag across a front, side or top view: up or down for a vertical section "
                                          "line, sideways for a horizontal one"))
        self.section_button.toggled.connect(lambda on: self._set_mode("section" if on else "select"))
        tools.addWidget(self.section_button)
        self.detail_button = QPushButton(tr("Detail"))
        self.detail_button.setCheckable(True)
        self.detail_button.setToolTip(tr("Press at the centre of what to show on a view or section and drag out the "
                                         "circle"))
        self.detail_button.toggled.connect(lambda on: self._set_mode("detail" if on else "select"))
        tools.addWidget(self.detail_button)
        # November 2026: measures: drawn from corner to corner, or a view's overall ones in one click
        self.measure_button = QPushButton(tr("Measure"))
        self.measure_button.setCheckable(True)
        self.measure_button.setToolTip(tr("Drag from one point of a view to another: a measure with its arrows (the "
                                          "ends snap to the corners; sideways a width, up or down a height, with "
                                          "Shift along the two points). Drag its line to move it; Escape puts the "
                                          "tool down"))
        self.measure_button.toggled.connect(lambda on: self._set_mode("measure" if on else "select"))
        tools.addWidget(self.measure_button)
        self.overall_button = QPushButton(tr("Overall measures"))
        self.overall_button.setToolTip(tr("The width and the height of the chosen views (of every front, side, top "
                                          "and left side view when none is chosen) in one click"))
        self.overall_button.clicked.connect(lambda *_: self.add_overall())
        tools.addWidget(self.overall_button)
        tools.addStretch(1)
        tools.addWidget(QLabel(tr("Scale")))
        self.scale = NoWheelCombo()
        for value in SH.SCALES:
            self.scale.addItem(SH.scale_text(value), value)
        self.scale.setToolTip(tr("The scale of the chosen view"))
        self.scale.currentIndexChanged.connect(lambda *_: self.set_scale())
        tools.addWidget(self.scale)
        self.turn_button = QPushButton(tr("Turn round"))
        self.turn_button.setToolTip(tr("Look at the chosen section from the other side"))
        self.turn_button.clicked.connect(self.turn)
        tools.addWidget(self.turn_button)
        self.remove_button = QPushButton(tr("Remove"))
        self.remove_button.setToolTip(tr("Take the chosen view off the sheet, with the sections and details taken "
                                         "from it (Delete)"))
        self.remove_button.clicked.connect(self.remove)
        tools.addWidget(self.remove_button)
        layout.addLayout(tools)

        self.canvas = SheetCanvas()
        self.canvas.pressed.connect(self._press)
        self.canvas.moved.connect(self._move)
        self.canvas.released.connect(self._release)
        self.canvas.deleteRequested.connect(self.remove)
        self.canvas.nudgeRequested.connect(self.nudge)
        self.canvas.escapeRequested.connect(lambda: self._set_mode("select"))
        self.canvas.undoRequested.connect(self.undo)
        self.canvas.doubleClicked.connect(self._double_clicked)
        self.fit_button.clicked.connect(self.canvas.fit)
        side = QWidget()
        side.setMinimumWidth(280)
        form = QFormLayout(side)
        self.texts: dict[str, QLineEdit] = {}
        for key, label in (("name", "Sheet name"), ("product", "Product name"), ("code", "Product code"),
                           ("drawn", "Drawn by"), ("checked", "Checked by"), ("note", "Note")):
            edit = QLineEdit()
            edit.setMaxLength(200)
            edit.editingFinished.connect(lambda k=key: self._text_changed(k))
            form.addRow(tr(label), edit)
            self.texts[key] = edit
        form.addRow(hint_label(tr("The product name and code are the project's when left empty; the logo and the "
                                  "company come from ⚙ › Company.")))
        split = QSplitter(Qt.Orientation.Horizontal)
        split.addWidget(self.canvas)
        split.addWidget(side)
        split.setStretchFactor(0, 5)
        split.setStretchFactor(1, 1)
        layout.addWidget(split, 1)
        self.note = QLabel("")
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        return tab

    # ------------------------------------------------------------------ the project's sheets
    def _models(self) -> list[dict[str, Any]]:
        return [m for m in (self.app.project or {}).get("cabinets", []) if "error" not in m]

    def _units(self) -> list[tuple[str, str]]:
        """(name, label) of what a view can draw: every cabinet (with the bound boards placed in it) and every group
        of bound parts placed in no cabinet (November 2026)."""
        from mobilya.services.drawn_units import units
        found, _, _ = units(self.app.project)
        return [(name, unit.label) for name, unit in found.items()]

    def sheets(self) -> SH.Sheets:
        return SH.Sheets.read((self.app.project or {}).get("sheets", ""))

    def _cabinets(self) -> tuple[dict, dict]:
        """{name: what a view draws} (``drawn_units``: a cabinet with its bound boards, bound boards alone) and the
        inspected cabinets by name."""
        from mobilya.services.drawn_units import units
        found, models, _ = units(self.app.project)
        return found, models

    def _materials(self) -> list:
        return list(getattr(self.app.catalog, "board_materials", []) or [])

    def _own(self) -> dict:
        from mobilya.domain.hatch_patterns import own_patterns
        return own_patterns(self.app.settings.data_dir)

    def info(self) -> dict:
        from mobilya.services.company import company_of
        company = company_of(self.app.prefs)
        project = self.app.project or {}
        return {"project": project.get("label", ""), "code": project.get("code", ""), "company": company.name,
                "logo": company.logo}

    def sheet(self) -> SH.Sheet | None:
        return self.working if self.working is not None else self.sheets().sheet(self.sheet_id)

    def refresh(self) -> None:
        sheets = self.sheets()
        if sheets.sheet(self.sheet_id) is None:
            self.sheet_id = sheets.sheets[0].id if sheets.sheets else ""
        self.working = None
        self.sheet_box.blockSignals(True)
        self.sheet_box.clear()
        for sheet in sheets.sheets:
            self.sheet_box.addItem(sheet.name, sheet.id)
        self.sheet_box.setCurrentIndex(max(0, self.sheet_box.findData(self.sheet_id)))
        self.sheet_box.blockSignals(False)
        current = self.cabinet.currentData()
        self.cabinet.blockSignals(True)
        self.cabinet.clear()
        for name, label in self._units():
            self.cabinet.addItem(label, name)
        chosen = self.app.selected if self.cabinet.findData(self.app.selected) >= 0 else current
        self.cabinet.setCurrentIndex(max(0, self.cabinet.findData(chosen)))
        self.cabinet.blockSignals(False)
        self._show()

    def _show(self) -> None:
        """The sheet, the paper, the texts and the buttons as they are now."""
        sheet = self.sheet()
        document = bool(self.app.document)
        has_cabinet = self.cabinet.count() > 0
        for widget in (self.new_button,):
            widget.setEnabled(document)
        for widget in (self.drop_button, self.paper, self.orientation, self.section_button, self.detail_button,
                       self.measure_button, self.overall_button, *self.texts.values()):
            widget.setEnabled(sheet is not None)
        for button in self.view_buttons:
            button.setEnabled(sheet is not None and has_cabinet)
        self.pdf_button.setEnabled(any(s.views for s in self.sheets().sheets))
        self.undo_button.setEnabled(bool(self._undo))
        self.redo_button.setEnabled(bool(self._redo))
        view = sheet.view(self.selected) if sheet else None
        others = {i for i in self.also if sheet is not None and (sheet.view(i) or sheet.dim(i))}
        if view is None and not (sheet is not None and sheet.dim(self.selected)):
            self.selected = ""
        self.also = others - {self._selected}
        self.scale.setEnabled(view is not None)
        self.turn_button.setEnabled(view is not None and view.kind == "section")
        self.remove_button.setEnabled(bool(self._chosen()))
        if view is not None:
            self.scale.blockSignals(True)
            index = self.scale.findData(view.scale)
            if index < 0:
                self.scale.addItem(SH.scale_text(view.scale), view.scale)
                index = self.scale.count() - 1
            self.scale.setCurrentIndex(index)
            self.scale.blockSignals(False)
        if sheet is not None:
            for combo, value in ((self.paper, sheet.paper), (self.orientation, sheet.orientation)):
                combo.blockSignals(True)
                combo.setCurrentIndex(max(0, combo.findData(value)))
                combo.blockSignals(False)
            for key, edit in self.texts.items():
                if not edit.hasFocus():
                    edit.setText(sheet.name if key == "name" else sheet.field(key))
        cabinets, models = self._cabinets()
        self.canvas.sheet = sheet
        self.canvas.pictures = pictures_of(sheet, cabinets, self._materials(), models) if sheet else {}
        self.canvas.selected = self._chosen()
        self.canvas.info = self.info()
        self.canvas.own = self._own()
        self.canvas.message = tr("Make a sheet with ＋ Sheet, then put the cabinet's views on it.") if document else \
            tr("Open or create a project first.")
        self.canvas.update()

    def _sheet_chosen(self) -> None:
        self.sheet_id = self.sheet_box.currentData() or ""
        self.selected = ""
        self.working = None
        self.canvas.fit()
        self._show()

    # ------------------------------------------------------------------ storing (the project file)
    def _store(self, sheets: SH.Sheets, done: str = "", undo: bool = True) -> bool:
        self._nudged = ""
        before = (self.app.project or {}).get("sheets", "")
        if undo:
            self._undo = (self._undo + [before])[-MAX_UNDO:]
        stored = self.app._dispatch("sheets", {"document": self.app.document, "sheets": sheets.to_json()})
        if not stored and undo:
            self._undo.pop()
        elif stored and undo:
            self._redo = []             # a new change: what was taken back cannot be put back any more
        self.working = None
        self.note.setText(done if stored and done else self.note.text() if not stored else "")
        if stored:
            self.refresh()
        return stored

    def _store_sheet(self, sheet: SH.Sheet, done: str = "") -> bool:
        return self._store(self.sheets().with_sheet(sheet), done)

    def undo(self) -> bool:
        if not self._undo:
            self.note.setText(tr("There is no change of the sheets to take back."))
            return False
        before = (self.app.project or {}).get("sheets", "")
        text = self._undo.pop()
        stored = self._store(SH.Sheets.read(text), tr("The last change of the sheets was taken back."), undo=False)
        if stored:
            self._redo = (self._redo + [before])[-MAX_UNDO:]
        else:
            self._undo.append(text)
        self.refresh()
        return stored

    def redo(self) -> bool:
        """November 2026: put back what Undo took back last."""
        if not self._redo:
            self.note.setText(tr("There is no change of the sheets to put back."))
            return False
        before = (self.app.project or {}).get("sheets", "")
        text = self._redo.pop()
        stored = self._store(SH.Sheets.read(text), tr("The change of the sheets was put back."), undo=False)
        if stored:
            self._undo = (self._undo + [before])[-MAX_UNDO:]
        else:
            self._redo.append(text)
        self.refresh()
        return stored

    def key_pressed(self, what: str) -> None:
        """Ctrl+Z or Ctrl+Y on the tab (``UndoKeys``)."""
        if self.working is None and self._drag is None:     # never in the middle of a drag
            self.undo() if what == "undo" else self.redo()

    # ------------------------------------------------------------------ sheets
    def new_sheet(self) -> bool:
        sheets = self.sheets()
        try:
            sheet = sheets.new_sheet()
            sheets = sheets.with_sheet(sheet)
        except ValueError as exc:
            self.note.setText("⚠ " + str(exc))
            return False
        self.sheet_id, self.selected = sheet.id, ""
        self.canvas.fit()
        return self._store(sheets, tr("{sheet} made.", sheet=sheet.name))

    def delete_sheet(self) -> bool:
        sheet = self.sheet()
        if sheet is None:
            return False
        self.sheet_id = ""
        return self._store(self.sheets().without(sheet.id), tr("{sheet} deleted (Undo brings it back).",
                                                                sheet=sheet.name))

    def _paper_changed(self) -> None:
        sheet = self.sheet()
        if sheet is None:
            return
        paper, orientation = self.paper.currentData(), self.orientation.currentData()
        if (paper, orientation) != (sheet.paper, sheet.orientation):
            self.canvas.fit()
            self._store_sheet(replace(sheet, paper=paper, orientation=orientation))

    def _text_changed(self, key: str) -> None:
        sheet = self.sheet()
        if sheet is None:
            return
        text = self.texts[key].text().strip()
        if key == "name":
            if text and text != sheet.name:
                self._store_sheet(replace(sheet, name=text))
            return
        values = dict(sheet.fields)
        if values.get(key, "") == text:
            return
        values[key] = text
        self._store_sheet(replace(sheet, fields=tuple((k, values[k]) for k in SH.FIELDS if values.get(k))))

    # ------------------------------------------------------------------ views
    def _taken(self, sheet: SH.Sheet, pictures: dict, but: str = "") -> list:
        return [SH.paper_box(v, pictures[v.id]) for v in sheet.views
                if v.id != but and isinstance(pictures.get(v.id), SH.Picture)]

    def add_view(self, kind: str) -> bool:
        sheet, name = self.sheet(), self.cabinet.currentData()
        if sheet is None or not name:
            return False
        cabinets, _ = self._cabinets()
        if name not in cabinets:
            return False
        from mobilya.services.sections import view_extent
        extent = view_extent(cabinets[name], kind)
        left, top, right, bottom = SH.drawing_area(sheet)
        same = [v.scale for v in sheet.views if v.kind in SH.BASE_KINDS]
        scale = same[0] if same else SH.fitting_scale(extent, ((right - left) * 0.3, (bottom - top) * 0.8))
        size = ((extent[2] - extent[0]) * scale, (extent[3] - extent[1]) * scale)
        pictures = pictures_of(sheet, cabinets, self._materials())
        x, y = SH.free_place(sheet, size, None, self._taken(sheet, pictures))
        view = SH.View(sheet.next_id(), kind, name, round(x, 1), round(y, 1), scale)
        try:
            sheet = sheet.with_view(view)
        except ValueError as exc:
            self.note.setText("⚠ " + str(exc))
            return False
        self.selected = view.id
        return self._store_sheet(sheet, tr("{view} put on the sheet; drag it where it should stand.",
                                           view=tr(dict(BASE_TEXTS)[kind])))

    def add_three_views(self) -> bool:
        """November 2026: the front, top and left side views of the cabinet in one change, in line (``three_views``)."""
        sheet, name = self.sheet(), self.cabinet.currentData()
        if sheet is None or not name:
            return False
        cabinets, models = self._cabinets()
        if name not in cabinets:
            return False
        if len(sheet.views) + 3 > SH.MAX_VIEWS:
            self.note.setText("⚠ " + tr("A sheet holds at most {count} views.", count=SH.MAX_VIEWS))
            return False
        from mobilya.services.sections import view_extent
        extents = {kind: view_extent(cabinets[name], kind) for kind in ("front", "top", "left")}
        pictures = pictures_of(sheet, cabinets, self._materials(), models)
        views = SH.three_views(sheet, name, extents, self._taken(sheet, pictures))
        for view in views:
            sheet = sheet.with_view(view)
        self.selected = views[0].id
        return self._store_sheet(sheet, tr("Front, top and left side view put on the sheet, in line as the European "
                                           "method lays them out."))

    def _view(self) -> SH.View | None:
        sheet = self.sheet()
        return sheet.view(self.selected) if sheet else None

    def set_scale(self) -> bool:
        sheet, view = self.sheet(), self._view()
        value = self.scale.currentData()
        if view is None or value is None or abs(value - view.scale) < 1e-12:
            return False
        return self._store_sheet(sheet.with_view(replace(view, scale=float(value))))

    def nudge(self, dx: float, dy: float) -> bool:
        """November 2026: the chosen view moved by the arrow keys (1 mm, with Shift 10 mm on the paper); the presses
        on one view in a row are one change for Undo."""
        sheet = self.sheet()
        views = [sheet.view(i) for i in sorted(self._chosen()) if sheet is not None and sheet.view(i)]
        if not views or self._drag is not None or self.mode != "select":
            return False
        for view in views:                      # November 2026: every chosen view (Ctrl) together
            sheet = sheet.with_view(replace(view, x=round(view.x + dx, 1), y=round(view.y + dy, 1)))
        key = ",".join(v.id for v in views)
        merge = self._nudged == key and bool(self._undo)
        chosen = (self._selected, set(self.also))
        stored = self._store_moved(sheet, merge)
        if stored:
            self._nudged = key
            self._selected, self.also = chosen
            self._show()
        return stored

    def _store_moved(self, sheet: SH.Sheet, merge: bool) -> bool:
        return self._store(self.sheets().with_sheet(sheet), tr("Moved with the arrow keys (Shift: 10 mm)."),
                           undo=not merge)

    def turn(self) -> bool:
        sheet, view = self.sheet(), self._view()
        if view is None or view.kind != "section":
            return False
        return self._store_sheet(sheet.with_view(replace(view, look=-view.look)))

    def remove(self) -> bool:
        """The chosen views (with what was taken from them) and measures off the sheet."""
        sheet, chosen = self.sheet(), self._chosen()
        if sheet is None or not chosen:
            return False
        for item in chosen:
            if sheet.view(item) is not None:
                sheet = sheet.without(item)
        sheet = sheet.without_dims(chosen)
        self.selected = ""
        return self._store_sheet(sheet, tr("Taken off the sheet (Undo brings it back)."))

    # ------------------------------------------------------------------ measures (November 2026)
    def add_overall(self) -> bool:
        """The overall measures of the chosen front, side, top and left side views, or of all of them."""
        sheet = self.sheet()
        if sheet is None:
            return False
        chosen = [sheet.view(i) for i in self._chosen() if sheet.view(i) is not None]
        views = [v for v in (chosen or sheet.views) if v.kind in SH.BASE_KINDS]
        cabinets, models = self._cabinets()
        pictures = pictures_of(sheet, cabinets, self._materials(), models)
        count = len(sheet.dims)
        try:
            for view in views:
                found = pictures.get(view.id)
                if isinstance(found, SH.Picture):
                    for dim in SH.overall_dims(sheet, view, found):
                        sheet = sheet.with_dim(dim)
        except ValueError as exc:
            self.note.setText("⚠ " + str(exc))
            return False
        if len(sheet.dims) == count:
            self.note.setText(tr("Choose a front, side, top or left side view; its overall measures are there "
                                 "already.") if views else tr("Put a front, side, top or left side view on the sheet "
                                                               "first."))
            return False
        return self._store_sheet(sheet, tr("The overall measures were put on (drag a measure's line to move it)."))

    def _screen(self, view: SH.View, u: float, v: float) -> QPointF:
        x, y = SH.to_paper(view, self.canvas.pictures[view.id], u, v)
        k, origin = self.canvas.k(), self.canvas.origin()
        return QPointF(origin.x() + x * k, origin.y() + y * k)

    def _snap(self, view: SH.View, point: QPointF) -> tuple[float, float]:
        """The view's point under the mouse: its nearest corner when one is within ``SNAP`` px."""
        found = self.canvas.pictures[view.id]
        best = None
        for u, v in SH.snap_points(found):
            at = self._screen(view, u, v)
            distance = math.hypot(at.x() - point.x(), at.y() - point.y())
            if distance <= SNAP and (best is None or distance < best[0]):
                best = (distance, (u, v))
        if best is not None:
            return best[1]
        u, v = self._source_mm(view, point)
        return round(u, 1), round(v, 1)

    def _make_measure(self, sheet: SH.Sheet, drag: dict, point: QPointF, along: bool) -> bool:
        view = sheet.view(drag["view"])
        found = self.canvas.pictures.get(view.id) if view else None
        if view is None or not isinstance(found, SH.Picture):
            return False
        a, b = drag["a"], self._snap(view, point)
        start, end = self._screen(view, *a), self._screen(view, *b)
        kind = "a" if along else "h" if abs(end.x() - start.x()) >= abs(end.y() - start.y()) else "v"
        dim = SH.Dim(sheet.next_dim_id(), view.id, a, b, kind, 0.0)
        if dim.value() < 0.5:
            self.note.setText("⚠ " + tr("Drag from one point to another to measure between them."))
            self.canvas.update()
            return False
        dim = replace(dim, at=round(SH.dim_line_at(found, a, b, kind, view.scale), 1))
        try:
            sheet = sheet.with_dim(dim)
        except ValueError as exc:
            self.note.setText("⚠ " + str(exc))
            return False
        stored = self._store_sheet(sheet, tr("Measure {value} mm put on; drag its line to move it.",
                                             value=SH.dim_text(dim.value())))
        if stored:
            self.selected = dim.id
            self._show()
        return stored

    def _dim_moved(self, dim: SH.Dim, point: QPointF) -> SH.Dim:
        view = self.working.view(dim.view)
        u, v = self._source_mm(view, point)
        if dim.kind == "h":
            at = v
        elif dim.kind == "v":
            at = u
        else:
            (au, av), (bu, bv) = dim.a, dim.b
            length = math.hypot(bu - au, bv - av) or 1.0
            at = ((u - au) * -(bv - av) + (v - av) * (bu - au)) / length
        return replace(dim, at=round(at, 1))

    def _set_mode(self, mode: str) -> None:
        self.mode = mode
        for button, key in ((self.section_button, "section"), (self.detail_button, "detail"),
                            (self.measure_button, "measure")):
            button.blockSignals(True)
            button.setChecked(mode == key)
            button.blockSignals(False)
        self.canvas.setCursor(Qt.CursorShape.CrossCursor if mode != "select" else Qt.CursorShape.ArrowCursor)
        self.note.setText({"section": tr("Drag across a front, side or top view for the section line."),
                           "detail": tr("Press at the centre of the detail on a view or section and drag out its "
                                        "circle."),
                           "measure": tr("Drag from one point of a view to another (the ends snap to the corners; "
                                         "Shift: along the two points). Escape puts the tool down."),
                           "select": ""}[mode])

    # ------------------------------------------------------------------ the mouse
    def _hit(self, point: QPointF) -> tuple[str, str]:
        """What is under a point: ("line", id), ("circle", id), ("view", id) or ("", "")."""
        drawn = self.canvas.drawn
        if drawn is None:
            return "", ""
        for dim_id, (a, b) in getattr(drawn, "dims", {}).items():
            if _segment_distance(point, a, b) <= PICK:
                return "dim", dim_id
        for view_id, (a, b) in drawn.lines.items():
            if _segment_distance(point, a, b) <= PICK:
                return "line", view_id
        for view_id, (centre, radius) in drawn.circles.items():
            if abs(math.hypot(point.x() - centre.x(), point.y() - centre.y()) - radius) <= PICK or \
                    math.hypot(point.x() - centre.x(), point.y() - centre.y()) <= min(radius, 12):
                return "circle", view_id
        for view_id, box in reversed(list(drawn.boxes.items())):
            if box.adjusted(-4, -4, 4, 4).contains(point):
                return "view", view_id
        return "", ""

    def _view_at(self, point: QPointF, kinds: tuple) -> SH.View | None:
        sheet, drawn = self.sheet(), self.canvas.drawn
        if sheet is None or drawn is None:
            return None
        for view_id, box in reversed(list(drawn.boxes.items())):
            view = sheet.view(view_id)
            if view is not None and view.kind in kinds and box.adjusted(-4, -4, 4, 4).contains(point):
                return view
        return None

    def _source_mm(self, view: SH.View, point: QPointF) -> tuple[float, float]:
        found = self.canvas.pictures[view.id]
        x, y = self.canvas.to_paper(point)
        return SH.from_paper(view, found, x, y)

    def _press(self, point: QPointF, event: Any) -> None:
        sheet = self.sheet()
        if sheet is None:
            return
        if self.mode == "measure":
            view = self._view_at(point, SH.KINDS)
            if view is None or not isinstance(self.canvas.pictures.get(view.id), SH.Picture):
                self.note.setText("⚠ " + tr("Start the measure on a view, a section or a detail."))
                return
            self._drag = {"what": "measure", "view": view.id, "start": point, "a": self._snap(view, point)}
            return
        if self.mode in ("section", "detail"):
            kinds = SH.BASE_KINDS if self.mode == "section" else SH.KINDS
            view = self._view_at(point, kinds)
            if view is None or not isinstance(self.canvas.pictures.get(view.id), SH.Picture):
                self.note.setText("⚠ " + (tr("Start the section line on a front, side, top or left side view.")
                                          if self.mode == "section" else
                                          tr("Start the detail on a view or a section.")))
                return
            self._drag = {"what": self.mode, "view": view.id, "start": point}
            return
        what, view_id = self._hit(point)
        ctrl = event is not None and bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
        chosen = self._chosen()
        if ctrl and view_id:                    # November 2026: Ctrl adds to the chosen ones (or takes one off)
            if view_id in chosen:
                chosen.discard(view_id)
                primary = self._selected if self._selected != view_id else next(iter(sorted(chosen)), "")
                self.selected, self.also = primary, chosen - {primary}
                self._drag = None
                self._show()
                return
            self.selected, self.also = view_id, chosen
        elif not (view_id and view_id in chosen and len(chosen) > 1):
            self.selected = view_id             # a press on one of several chosen ones keeps them to drag together
        if not view_id:
            self._drag = None
            self._show()
            return
        self.working = sheet
        group = {i: sheet.view(i) for i in self._chosen() if sheet.view(i) is not None} if what == "view" else {}
        self._drag = {"what": what, "view": view_id, "start": point,
                      "original": sheet.dim(view_id) if what == "dim" else sheet.view(view_id), "group": group}
        self._show()

    def _move(self, point: QPointF, event: Any) -> None:
        drag = self._drag
        if drag is None:
            return
        if drag["what"] == "section":
            start = drag["start"]
            vertical = abs(point.y() - start.y()) >= abs(point.x() - start.x())
            box = self.canvas.drawn.boxes.get(drag["view"]) if self.canvas.drawn else None
            if box is not None:
                top, bottom = QPointF(start.x(), box.top() - 10), QPointF(start.x(), box.bottom() + 10)
                left, right = QPointF(box.left() - 10, start.y()), QPointF(box.right() + 10, start.y())
                self.canvas.rubber = ("line", top, bottom) if vertical else ("line", left, right)
            self.canvas.update()
            return
        if drag["what"] == "detail":
            start = drag["start"]
            self.canvas.rubber = ("circle", start, math.hypot(point.x() - start.x(), point.y() - start.y()))
            self.canvas.update()
            return
        if drag["what"] == "measure":
            view = self.sheet().view(drag["view"])
            if view is not None:
                self.canvas.rubber = ("line", self._screen(view, *drag["a"]),
                                      self._screen(view, *self._snap(view, point)))
                self.canvas.update()
            return
        sheet = self.working
        original: SH.View = drag["original"]
        k = self.canvas.k()
        dx, dy = (point.x() - drag["start"].x()) / k, (point.y() - drag["start"].y()) / k
        if drag["what"] == "view":              # every chosen view with it (Ctrl), November 2026
            for other in drag["group"].values():
                if other.id != original.id:
                    sheet = sheet.with_view(replace(other, x=round(other.x + dx, 1), y=round(other.y + dy, 1)))
            moved = replace(original, x=round(original.x + dx, 1), y=round(original.y + dy, 1))
        elif drag["what"] == "dim":
            self.working = sheet.with_dim(self._dim_moved(original, point))
            self._show_working(original.id)
            return
        elif drag["what"] == "line":
            source = sheet.view(original.source)
            vertical, _ = SH.line_of(original, source)
            step = (dx * SH.u_sign(source) if vertical else -dy) / source.scale
            moved = replace(original, at=round(original.at + step, 1))
        else:                                       # a detail's circle moves on its source
            source = sheet.view(original.source)
            moved = replace(original, centre=(round(original.centre[0] + dx / source.scale, 1),
                                              round(original.centre[1] - dy / source.scale, 1)))
        self.working = sheet.with_view(moved)
        self._show_working(moved.id if drag["what"] == "view" else "")

    def _show_working(self, only_moved: str = "") -> None:
        """Repaint during a drag: a moved view keeps its picture; a moved line or circle draws its views again."""
        if not only_moved:
            cabinets, models = self._cabinets()
            self.canvas.pictures = pictures_of(self.working, cabinets, self._materials(), models)
        self.canvas.sheet = self.working
        self.canvas.update()

    def _release(self, point: QPointF, event: Any) -> None:
        drag, self._drag = self._drag, None
        self.canvas.rubber = None
        if drag is None:
            return
        sheet = self.sheet()
        if drag["what"] == "section":
            self._make_section(sheet, drag, point)
        elif drag["what"] == "detail":
            self._make_detail(sheet, drag, point)
        elif drag["what"] == "measure":
            shift = event is not None and bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
            self._make_measure(sheet, drag, point, shift)
            self.canvas.update()
        elif self.working is not None:
            if self.working != self.sheets().sheet(self.sheet_id):     # changed from what is stored
                chosen = (self._selected, set(self.also))
                self._store_sheet(self.working)
                self._selected, self.also = chosen
                self._show()
            else:
                self.working = None
                self._show()

    def _make_section(self, sheet: SH.Sheet, drag: dict, point: QPointF) -> None:
        start = drag["start"]
        if abs(point.x() - start.x()) + abs(point.y() - start.y()) < 8:
            self.note.setText("⚠ " + tr("Drag across the view to draw the section line."))
            self.canvas.update()
            return
        source = sheet.view(drag["view"])
        vertical = abs(point.y() - start.y()) >= abs(point.x() - start.x())
        u, v = self._source_mm(source, start)
        axis = SH.section_line(source, vertical)
        look = {"X": -1, "Y": 1, "Z": -1}[axis]
        view = SH.View(sheet.next_id(), "section", source.cabinet, 0.0, 0.0, source.scale, source.id, axis,
                       round(SH.line_at(source, vertical, u if vertical else v), 1), look, label=sheet.next_label())
        self._place(sheet, view, source, vertical,
                    tr("Section {name}–{name} made; drag its line to move it.", name=view.label))

    def _make_detail(self, sheet: SH.Sheet, drag: dict, point: QPointF) -> None:
        start = drag["start"]
        source = sheet.view(drag["view"])
        found = self.canvas.pictures.get(source.id)
        radius_px = math.hypot(point.x() - start.x(), point.y() - start.y())
        if radius_px < 6 or not isinstance(found, SH.Picture):
            self.note.setText("⚠ " + tr("Drag out the detail's circle from its centre."))
            self.canvas.update()
            return
        centre = self._source_mm(source, start)
        radius = radius_px / (self.canvas.k() * source.scale)
        if not SH.shows_something(found, centre, radius):
            self.note.setText("⚠ " + tr("The circle takes in nothing of the drawing: draw it round what the detail "
                                        "should show."))
            self.canvas.update()
            return
        scale = SH.nearest_scale(70.0 / (2 * radius))          # about 70 mm across on the paper
        view = SH.View(sheet.next_id(), "detail", source.cabinet, 0.0, 0.0, max(scale, source.scale), source.id,
                       centre=(round(centre[0], 1), round(centre[1], 1)), radius=round(radius, 1),
                       label=sheet.next_label())
        self._place(sheet, view, source, True, tr("Detail {name} made; drag it where it should stand.",
                                                  name=view.label))

    def _place(self, sheet: SH.Sheet, view: SH.View, source: SH.View, beside: bool, done: str) -> None:
        cabinets, models = self._cabinets()
        try:
            probe = sheet.with_view(view)
            found = SH.picture(probe, view, cabinets, self._materials(), models)
        except ValueError as exc:
            self.note.setText("⚠ " + str(exc))
            self.canvas.update()
            return
        size = ((found.extent[2] - found.extent[0]) * view.scale, (found.extent[3] - found.extent[1]) * view.scale)
        pictures = pictures_of(sheet, cabinets, self._materials(), models)
        box = SH.paper_box(source, pictures[source.id]) if isinstance(pictures.get(source.id), SH.Picture) else None
        near = None
        if box is not None:
            near = ((box[2] + size[0] / 2 + 15, (box[1] + box[3]) / 2) if beside else
                    ((box[0] + box[2]) / 2, box[3] + size[1] / 2 + 15))
        x, y = SH.free_place(sheet, size, near, self._taken(sheet, pictures))
        view = replace(view, x=round(x, 1), y=round(y, 1))
        self.selected = view.id
        self._set_mode("select")
        self._store_sheet(sheet.with_view(view), done)

    # ------------------------------------------------------------------ a view's own settings (double click)
    def _double_clicked(self, point: QPointF) -> None:
        if self.mode != "select":
            return
        _, view_id = self._hit(point)
        if view_id:
            self.edit_view(view_id)

    def edit_view(self, view_id: str) -> bool:
        """The settings of a view, section or detail in a window; OK keeps them."""
        from mobilya.ui.qt import QDialog
        from mobilya.ui.sheet_view_dialog import ViewDialog
        sheet = self.sheet()
        view = sheet.view(view_id) if sheet else None
        if view is None:
            return False
        self.selected = view_id
        self._show()
        label = dict(self._units()).get(view.cabinet, view.cabinet)
        dialog = ViewDialog(view, label, self.tab)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return False
        return self.apply_view(dialog.view())

    def apply_view(self, view: SH.View) -> bool:
        """Keep a view as its settings say: a letter another view has, a circle round nothing or a section that cannot
        be drawn is refused with its reason."""
        sheet = self.sheet()
        if sheet is None or sheet.view(view.id) is None:
            return False
        if view.label and not SH.label_free(sheet, view, view.label):
            self.note.setText("⚠ " + tr("Another view of the sheet already has the letter {name}.", name=view.label))
            return False
        changed = sheet.with_view(view)
        cabinets, models = self._cabinets()
        try:
            if view.kind == "detail":
                source = SH.picture(changed, changed.view(view.source), cabinets, self._materials(), models)
                if not SH.shows_something(source, view.centre, view.radius):
                    raise ValueError(tr("The circle takes in nothing of the drawing: draw it round what the detail "
                                        "should show."))
            SH.picture(changed, view, cabinets, self._materials(), models)
        except ValueError as exc:
            self.note.setText("⚠ " + str(exc))
            return False
        return self._store_sheet(changed, tr("The view's settings were kept."))

    # ------------------------------------------------------------------ the PDF
    def export_pdf(self) -> None:
        path = self.app._save_name(tr("Save the drawing sheets as PDF"), tr("drawing_sheets"), ".pdf", "PDF (*.pdf)")
        if path:
            self.export_pdf_path(path)

    def export_pdf_path(self, path: Path) -> None:
        from mobilya.ui.sheet_paint import write_sheets_pdf
        if path.suffix.lower() != ".pdf":
            path = path.with_suffix(".pdf")

        def write() -> str:
            cabinets, models = self._cabinets()
            return write_sheets_pdf(list(self.sheets().sheets), path.resolve(), cabinets, self._materials(), models,
                                    self.info(), self._own())
        self.app._offline_export(write, tr("Drawing sheets saved: {result}"), tr("Fix the values for the drawing: "))


def _segment_distance(p: QPointF, a: QPointF, b: QPointF) -> float:
    dx, dy = b.x() - a.x(), b.y() - a.y()
    length = dx * dx + dy * dy
    t = 0.0 if length == 0 else max(0.0, min(1.0, ((p.x() - a.x()) * dx + (p.y() - a.y()) * dy) / length))
    return math.hypot(p.x() - (a.x() + t * dx), p.y() - (a.y() + t * dy))


__all__ = ["SheetCanvas", "SheetsController"]
