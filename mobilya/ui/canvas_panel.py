"""The furniture canvas in the Freeniture panel (Freeniture Tuvali): "Canvas" beside cabinets, solid wood, the room and
bound parts.

The page: the project's canvases and a new one (**Start**: a name, a template, its width, height, depth and the sides
that get a panel), the canvas seen from the front (``CanvasView``: click to select, drag to change, see the mouse
gestures there) and under it only what the selection can do, in the same numbered groups everywhere — never a long
form:

1. **Start** — the boundary's size, keep the canvas as a template (nothing selected);
2. **Geometry** — split a space (a line or a shared panel, equal spaces), grow an arm out of it or take it out of
   the furniture, a line's kind and merging it, the boundary's panels, its plinth and its top contour, a panel taken
   off (the selection's handles on the drawing do most of it with the mouse);
3. **Inside** — open, shelves, doors (one or two, or a flap; shelves behind them) or drawers, the space's own panels
   (a back is one of them), the canvas's front settings;
4. **Relations** — where a line stands (a distance, a width, a share, equal spaces), a space's own depth and the
   clearance it keeps (folded: the drawing's mouse covers most of it); a level board aligned with a board across an
   upright, and joined with it into one board running through the upright (or separated again);
5. **Part** — a board's material, edge bands, holes and joints: on the bound part page, where every board is edited;
6. **Production** — check the parts, the drawings and lists, the cut list and the CNC files.

"Edit in canvas" (``ui/canvas_import.py``) brings a cabinet or the boards of a model in as a canvas copy, after a
preview. Every change goes through the command layer (``api/commands/canvas.py`` via ``run_task`` → ``api/panel.py``) as one
Undo step; a refusal comes back with the reason in the page's status line.
"""
from typing import Any

from mobilya.domain.canvas import junctions
from mobilya.domain.canvas.design import (
    ALIGN, GROW_SIDES, MIN_SPACE, board, joined_key, outside, partners, under_top,
    DISTANCE_RULES, EDGE_SIDES, HANDLE_SPACINGS, MAX_DOORS, MAX_DRAWERS, MAX_EQUAL, MAX_SHELVES, PLINTH_RANGE, RULES,
    SIZE_RANGE, SIZE_SIDES, THICKNESS_RANGE, VOID, Design, clear_size, layout, side_dividers, size_side, size_sides, size_space,
)
from mobilya.i18n import tr
from .canvas_view import CanvasView, rule_words
from .choice_icons import tiles
from .fields import NoWheelCombo, NumberBox, Section, hint_label
from .qt import (
    QCheckBox, QFormLayout, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QObject, QPushButton,
    QScrollArea, Qt, QSpinBox, QStackedWidget, QVBoxLayout, QWidget,
)

MODE = "canvas"
NEW_SIZE = {"width": 1800.0, "height": 600.0, "depth": 450.0}      # mm: a new empty boundary
SIDE_WORDS = {"left": "side|Left", "right": "side|Right", "bottom": "side|Bottom", "top": "side|Top", "back": "side|Back"}
PANEL_WORDS = {"left": "Left side", "right": "Right side", "bottom": "Bottom", "top": "Top", "back": "Back"}
SIZE_LABELS = {"x": "Clear width", "z": "Clear height"}
SIZE_CHOICES = {"x": ("size|Automatic", "Move its right side", "Move its left side", "Both sides, half each"),
                "z": ("size|Automatic", "Move its top", "Move its bottom", "Both sides, half each")}   # as SIZE_SIDES
FURNITURE_SIDES = {"left": "the left side of the furniture", "right": "the right side of the furniture",
                   "top": "the top of the furniture"}
GROUPS = {"start": (1, "Getting started"), "geometry": (2, "Geometry"), "inside": (3, "Inside fittings"),
          "relations": (4, "Relations"), "part": (5, "Part operations"), "production": (6, "Production")}
GESTURES = ("Click: select · drag a line, a board or a side: push / pull it — only the spaces beside it change, "
            "everything else stays where it is (type the size of the space it opens; it stops where a space would get "
            "too small; onto another board: in line with it) · Ctrl + drag a line, a board or a side: pull out a copy · "
            "Ctrl + drag a top corner: slope the top · drag a selection's ● handle: grow an arm, lengthen it, branch a "
            "panel · Shift + drag the right or top edge: stretch by the relations (a share keeps its share) · "
            "Ctrl+Shift + drag a line or a board: move it by its relation (across an upright two boards in line may be "
            "joined) · Shift + click spaces: select several (a common door) · Esc: cancel · Ctrl+Z / Ctrl+Y: undo / "
            "redo")


def success_texts() -> dict[str, str]:
    return {"canvas_create": tr("Canvas created; select a space to split it."),
            "canvas_delete": tr("Canvas deleted."),
            **{kind: tr("Canvas changed; Edit ▸ Undo brings it back in one step.") for kind in (
                "canvas_split", "canvas_split_equal", "canvas_merge", "canvas_move", "canvas_divider",
                "canvas_outer", "canvas_edge", "canvas_space", "canvas_function", "canvas_resize",
                "canvas_fronts", "canvas_top", "canvas_plinth", "canvas_grow", "canvas_remove",
                "canvas_align", "canvas_separate", "canvas_push", "canvas_space_size",
                "canvas_cover", "canvas_uncover")},
            "canvas_duplicate": tr("Canvas copied beside it, its boards with the same settings."),
            "canvas_import": tr("Canvas copy made; the model is as it was."),
            "canvas_template_create": tr("Canvas made from the template; every part of it can be changed."),
            "canvas_template_save": tr("The canvas is kept as a template."),
            "model_undo": tr("Undone."), "model_redo": tr("Redone.")}


def _box(low: float, high: float, value: float, step: float = 1.0, decimals: int = 0, suffix: str = " mm") -> NumberBox:
    box = NumberBox(low, high, step, decimals, suffix)
    box.setValue(value)
    return box


def _group(key: str, expanded: bool = True, title: str = "", hint: str = "") -> tuple[Section, QVBoxLayout]:
    """A numbered group (``GROUPS``); ``title`` (translated) names it on its page, ``hint`` says what it is for."""
    number, own = GROUPS[key]
    section = Section(number, title or tr(own), expanded)
    body = QVBoxLayout(section.body)
    body.setContentsMargins(6, 6, 6, 6)
    if hint:
        body.addWidget(hint_label(hint))
    return section, body


class CanvasController(QObject):
    def __init__(self, app: Any) -> None:
        super().__init__()
        self.app = app
        self.mode = "cabinet"
        self.selected: str | None = None          # the canvas (FreeCAD name)
        self._loading = False
        choice = app.solid.type_choice
        choice.addItem(tr("Canvas"), MODE)
        choice.setToolTip(choice.toolTip() + " " + tr("Canvas: start from a boundary, split it into spaces, give them "
                                                      "panels, shelves and their place — no template needed."))
        choice.currentIndexChanged.connect(lambda *_: self.set_mode(choice.currentData()))
        from .bound_panel import _fit_choices
        _fit_choices(choice, app.panel.minimumWidth() - 16)
        layout_ = app.panel.layout()
        self.page = self._build_page()
        layout_.insertWidget(layout_.indexOf(app.bound.page) + 1, self.page, 1)
        self.page.hide()

    # ------------------------------------------------------------------ the page
    def _build_page(self) -> QWidget:
        """The page scrolls (the drawing and the groups of the selection are taller than the panel); the status line
        stays under it, always in sight."""
        page = QWidget()
        column = QVBoxLayout(page)
        column.setContentsMargins(0, 0, 0, 0)
        body = QWidget()
        outer = QVBoxLayout(body)
        outer.setContentsMargins(0, 0, 4, 0)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setWidget(body)
        column.addWidget(self.scroll, 1)
        row = QHBoxLayout()
        self.canvas_choice = NoWheelCombo()
        self.canvas_choice.currentIndexChanged.connect(self._canvas_chosen)
        self.new_button = QPushButton(tr("＋ New canvas"))
        self.new_button.clicked.connect(lambda: self.new_box.setVisible(not self.new_box.isVisible()))
        self.duplicate_button = QPushButton(tr("Duplicate"))
        self.duplicate_button.setToolTip(tr("A copy of this canvas beside it, its boards with the same settings"))
        self.duplicate_button.clicked.connect(lambda: self._run("canvas_duplicate", {}))
        self.delete_button = QPushButton(tr("Delete"))
        self.delete_button.setObjectName("danger")
        self.delete_button.clicked.connect(lambda: self._run("canvas_delete", {}))
        row.addWidget(self.canvas_choice, 1)
        row.addWidget(self.new_button)
        row.addWidget(self.duplicate_button)
        row.addWidget(self.delete_button)
        outer.addLayout(row)
        outer.addWidget(self._new_box())
        self.view = CanvasView()
        self.view.selected.connect(self._selection_changed)
        self.view.pushed.connect(self._pushed)
        self.view.copied.connect(lambda args: self._run("canvas_split", dict(args)))
        self.view.moved.connect(lambda divider, value, rule: self._run(
            "canvas_move", {"divider": divider, "value": value, "rule": rule}))
        self.view.resized.connect(lambda width, height: self._run(
            "canvas_resize", {"size": {"width": width, "height": height}}))
        self.view.plinth_moved.connect(lambda plinth: self._run("canvas_plinth", {"plinth": plinth}))
        self.view.contoured.connect(self._contoured)
        self.view.conflict.connect(self._conflict)
        self.view.problem.connect(lambda text: self.show_status(text, text in ("", tr("Cancelled; nothing changed."))))
        self.view.history.connect(lambda action: self._run(f"model_{action}", {}))
        self.view.operated.connect(self._operated)
        self.view.aligned.connect(lambda divider, ref: self._run(
            "canvas_move", {"divider": divider, "value": 0.0, "rule": ALIGN, "ref": ref}))
        self.view.boards_aligned.connect(self._boards_aligned)
        outer.addWidget(self.view)
        self.gestures = hint_label(tr(GESTURES))
        outer.addWidget(self.gestures)
        self.relations = QCheckBox(tr("Show the relations (where every line stands and why)"))
        self.relations.toggled.connect(self._relations_toggled)
        outer.addWidget(self.relations)
        self.sizes = QCheckBox(tr("Show the size of every board (the outer sizes are always shown)"))
        self.sizes.setChecked(bool(self.app.prefs.get("canvas_sizes", True)))
        self.view.show_sizes = self.sizes.isChecked()
        self.sizes.toggled.connect(self._sizes_toggled)
        outer.addWidget(self.sizes)
        self.context = QStackedWidget()
        self.context.addWidget(self._furniture_page())
        self.context.addWidget(self._space_page())
        self.context.addWidget(self._divider_page())
        self.context.addWidget(self._panel_page())
        self.context.addWidget(self._spaces_page())
        self.context.currentChanged.connect(self._fit_context)
        self._fit_context()
        outer.addWidget(self.context)
        outer.addStretch(1)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        self.status.hide()
        column.addWidget(self.status)
        return page

    def _fit_context(self, *_: Any) -> None:
        """The groups take the room of the selection's page only (not of the tallest page)."""
        from .qt import QSizePolicy
        for index in range(self.context.count()):
            shown = index == self.context.currentIndex()
            self.context.widget(index).setSizePolicy(QSizePolicy.Policy.Preferred if shown else
                                                     QSizePolicy.Policy.Ignored,
                                                     QSizePolicy.Policy.Preferred if shown else
                                                     QSizePolicy.Policy.Ignored)
        self.context.adjustSize()

    def _new_box(self) -> QFrame:
        """1. Start: a new canvas — a name, a template or an empty boundary, its size and the panels on its sides."""
        self.new_box = QFrame()
        self.new_box.setObjectName("partGroup")
        form = QFormLayout(self.new_box)
        title = QLabel(tr("New canvas"))                 # not a step of the selection: the start of a new one
        title.setStyleSheet("font-weight: 650;")
        form.addRow(title)
        self.new_label = QLineEdit()
        self.new_label.setPlaceholderText(tr("e.g. TV unit, Wardrobe"))
        form.addRow(tr("Name"), self.new_label)
        self.new_template = NoWheelCombo()
        self.new_template.currentIndexChanged.connect(self._template_chosen)
        form.addRow(tr("Start from"), self.new_template)
        self.new_size = {key: _box(SIZE_RANGE[0], SIZE_RANGE[1], value) for key, value in NEW_SIZE.items()}
        for key, text in (("width", tr("Width")), ("height", tr("Height")), ("depth", tr("Depth"))):
            form.addRow(text, self.new_size[key])
        sides = QWidget()
        grid = QGridLayout(sides)
        grid.setContentsMargins(0, 0, 0, 0)
        self.new_sides = {}
        for index, side in enumerate(EDGE_SIDES):
            check = QCheckBox(tr(SIDE_WORDS[side]))
            check.setChecked(side != "back")
            self.new_sides[side] = check
            grid.addWidget(check, index // 3, index % 3)
        form.addRow(tr("Panels on its sides"), sides)
        self.new_thickness = _box(*THICKNESS_RANGE, 18)
        form.addRow(tr("Panel thickness"), self.new_thickness)
        create = QPushButton(tr("Draw the boundary"))
        create.setMinimumHeight(36)
        create.clicked.connect(self.create_canvas)
        self.create_button = create
        form.addRow(create)
        self.import_button = QPushButton(tr("⇲ Edit the selected model in a canvas…"))
        self.import_button.setToolTip(tr("A canvas copy of the cabinet (or the boards) selected in the model or the "
                                         "list, after a preview; the model itself is not changed."))
        self.import_button.clicked.connect(self.edit_selection)
        form.addRow(self.import_button)
        self.new_box.hide()
        return self.new_box

    def _furniture_page(self) -> QWidget:
        """Nothing selected: the furniture as a whole — its size and template, its boundary, its fronts, production."""
        page = QWidget()
        column = QVBoxLayout(page)
        column.setContentsMargins(0, 0, 0, 0)
        hint = hint_label(tr("Click a space to split it or give it a function, a line to move it, a panel to change "
                             "it. Here: the furniture as a whole."))
        column.addWidget(hint)
        self.start_box, body = _group("start", expanded=False)
        form = QFormLayout()
        self.size_boxes = {key: _box(SIZE_RANGE[0], SIZE_RANGE[1], value)
                           for key, value in (("width", 1800), ("height", 600), ("depth", 450))}
        for key, text in (("width", tr("Width")), ("height", tr("Height")), ("depth", tr("Depth"))):
            form.addRow(text, self.size_boxes[key])
        self.resize_button = QPushButton(tr("Apply the size"))
        self.resize_button.clicked.connect(self._resize)
        form.addRow(self.resize_button)
        row = QHBoxLayout()
        self.template_name = QLineEdit()
        self.template_name.setPlaceholderText(tr("Template name"))
        self.template_button = QPushButton(tr("Keep as a template"))
        self.template_button.clicked.connect(self._save_template)
        row.addWidget(self.template_name, 1)
        row.addWidget(self.template_button)
        form.addRow(row)
        body.addLayout(form)
        column.addWidget(self.start_box)

        self.boundary_box, body = _group("geometry", expanded=False)
        outer = QGridLayout()
        outer.addWidget(QLabel(tr("Panels on its sides")), 0, 0, 1, 3)
        self.outer_checks = {}
        for index, side in enumerate(EDGE_SIDES):
            check = QCheckBox(tr(SIDE_WORDS[side]))
            check.toggled.connect(lambda on, s=side: self._outer(s, on))
            self.outer_checks[side] = check
            outer.addWidget(check, 1 + index // 3, index % 3)
        body.addLayout(outer)
        form = QFormLayout()
        self.plinth = _box(*PLINTH_RANGE, 0)
        self.plinth.setToolTip(tr("The gap under the bottom panel; the sides still reach the floor. Ctrl+Shift + drag "
                                  "the bottom panel does the same."))
        self.plinth_button = QPushButton(tr("Apply"))
        self.plinth_button.clicked.connect(lambda: self._run("canvas_plinth", {"plinth": self.plinth.value()}))
        row = QHBoxLayout()
        row.addWidget(self.plinth, 1)
        row.addWidget(self.plinth_button)
        form.addRow(tr("Plinth"), row)
        self.top_text = QLineEdit()
        self.top_text.setPlaceholderText(tr("x:height; … e.g. 0:1000; 1600:2200; 2400:2200 (empty: flat)"))
        self.top_text.setToolTip(tr("The top contour from the left side to the right one: points x:height, straight "
                                    "between them. The sides and the dividers are cut to the slope. Ctrl + drag a top "
                                    "corner does the same."))
        form.addRow(tr("Top contour"), self.top_text)
        self.top_button = QPushButton(tr("Apply the top contour"))
        self.top_button.clicked.connect(self._top)
        form.addRow(self.top_button)
        body.addLayout(form)
        column.addWidget(self.boundary_box)

        self.fronts_box, body = _group("inside", expanded=False)
        form = QFormLayout()
        form.addRow(QLabel(tr("Front settings (every door and drawer of the canvas)")))
        self.fit = tiles("fit", (("overlay", tr("Over the boards (overlay)")), ("inset", tr("Inside the space (inset)"))),
                         2, compact=True)       # November 2026: by pictures (ui/choice_icons.py)
        form.addRow(tr("Fronts lie"), self.fit)
        self.front_gap = _box(0, 10, 3, 0.5, 1)
        form.addRow(tr("Gap round a front"), self.front_gap)
        self.front_thickness = _box(8, 40, 18)
        form.addRow(tr("Front thickness"), self.front_thickness)
        self.handle = NoWheelCombo()
        for handle, text in (("bar", tr("Bar handle")), ("knob", tr("Knob")), ("push", tr("Push to open")),
                             ("none", tr("handle|None"))):
            self.handle.addItem(text, handle)
        form.addRow(tr("Handle"), self.handle)
        self.handle_spacing = NoWheelCombo()
        for spacing in HANDLE_SPACINGS:
            self.handle_spacing.addItem(f"{spacing} mm", spacing)
        form.addRow(tr("Handle hole spacing"), self.handle_spacing)
        apply_fronts = QPushButton(tr("Apply to every front"))
        apply_fronts.clicked.connect(self._fronts)
        self.fronts_button = apply_fronts
        form.addRow(apply_fronts)
        body.addLayout(form)
        column.addWidget(self.fronts_box)

        self.production_box, body = _group("production")
        grid = QGridLayout()
        self.check_button = QPushButton(tr("Check the parts"))
        self.check_button.setToolTip(tr("Whether every board of the canvas can be made, with its holes"))
        self.check_button.clicked.connect(self.check_parts)
        self.outputs_button = QPushButton(tr("Drawings and lists"))
        self.outputs_button.clicked.connect(lambda: self._show_outputs(self.app.cutlist_tab))
        self.cutlist_button = QPushButton(tr("Cut list CSV"))
        self.cutlist_button.clicked.connect(self.app.export_cutlist)
        self.cnc_button = QPushButton(tr("CNC files"))
        self.cnc_button.clicked.connect(self._cnc)
        for index, button in enumerate((self.check_button, self.outputs_button, self.cutlist_button,
                                        self.cnc_button)):
            grid.addWidget(button, index // 2, index % 2)
        body.addLayout(grid)
        column.addWidget(self.production_box)
        return page

    def _space_page(self) -> QWidget:
        page = QWidget()
        column = QVBoxLayout(page)
        column.setContentsMargins(0, 0, 0, 0)
        self.space_title = QLabel("")
        self.space_title.setStyleSheet("font-weight: 650;")
        self.space_title.setWordWrap(True)
        column.addWidget(self.space_title)
        section, body = _group("geometry")
        body.addLayout(self._size_rows())
        self.equal_count = QSpinBox()           # one split for all: 2 is a line in the middle, more are equal spaces
        self.equal_count.setRange(2, MAX_EQUAL)
        self.equal_count.setValue(2)
        self.equal_buttons = {}
        equal = QHBoxLayout()
        equal.addWidget(QLabel(tr("Split into")))
        equal.addWidget(self.equal_count)
        equal.addWidget(QLabel(tr("equal spaces")))
        for axis, text in (("x", tr("side by side")), ("z", tr("one above the other"))):
            button = QPushButton(text)
            button.setMinimumHeight(34)
            button.clicked.connect(lambda _=False, a=axis: self._split_equal(a))
            self.equal_buttons[axis] = button
            equal.addWidget(button, 1)
        split = QHBoxLayout()
        self.split_shared = QCheckBox(tr("The line is a shared panel"))
        self.split_shared.setChecked(True)
        self.split_thickness = _box(*THICKNESS_RANGE, 18)
        split.addWidget(self.split_shared, 1)
        split.addWidget(self.split_thickness)
        body.addLayout(equal)
        body.addLayout(split)
        grow = QHBoxLayout()
        grow.addWidget(QLabel(tr("Grow an arm")))
        self.grow_buttons = {}
        for side, text in (("left", "←"), ("top", "↑"), ("bottom", "↓"), ("right", "→")):
            button = QPushButton(text)
            button.setToolTip(tr("A new section out of this side, as high (wide) as the space; or drag its ● handle"))
            button.clicked.connect(lambda _=False, s=side: self._grow(s))
            self.grow_buttons[side] = button
            grow.addWidget(button)
        self.grow_size = _box(MIN_SPACE, SIZE_RANGE[1], 600)
        grow.addWidget(self.grow_size, 1)
        body.addLayout(grow)
        self.remove_button = QPushButton(tr("Take this space out of the furniture"))
        self.remove_button.setObjectName("danger")
        self.remove_button.clicked.connect(lambda: self._run("canvas_remove", {"space": self.view.selection[1]}))
        body.addWidget(self.remove_button)
        column.addWidget(section)

        section, body = _group("inside")
        self.function = tiles("canvas_function", (("doors", tr("Shelves and doors")), ("drawers", tr("Drawers"))), 2,
                              compact=True)     # 0 shelves and 0 doors: an open space
        self.function.currentIndexChanged.connect(lambda *_: self._function_shown())
        body.addWidget(self.function)
        function = QHBoxLayout()
        self.shelf_label = QLabel(tr("Shelves"))
        self.shelf_count = QSpinBox()
        self.shelf_count.setRange(0, MAX_SHELVES)
        self.front_label = QLabel(tr("Doors"))
        self.door_count = QSpinBox()
        self.door_count.setRange(0, MAX_DOORS)
        self.door_count.valueChanged.connect(lambda *_: self._function_shown())
        self.drawer_label = QLabel(tr("Drawers"))
        self.drawer_count = QSpinBox()
        self.drawer_count.setRange(1, MAX_DRAWERS)
        self.drawer_count.setValue(3)
        self.hinge = self._hinge_box()
        apply_function = QPushButton(tr("Apply"))
        apply_function.clicked.connect(self._function)
        self.function_button = apply_function
        for widget in (self.shelf_label, self.shelf_count, self.front_label, self.door_count, self.drawer_label,
                       self.drawer_count):
            function.addWidget(widget)
        function.addWidget(self.hinge, 1)
        function.addWidget(apply_function)
        body.addLayout(function)
        self.cover_note = hint_label("")
        self.uncover_button = QPushButton(tr("Take the common door off"))
        self.uncover_button.clicked.connect(lambda: self._run("canvas_uncover", {"space": self.view.selection[1]}))
        body.addWidget(self.cover_note)
        body.addWidget(self.uncover_button)
        edges = QGridLayout()
        edges.addWidget(QLabel(tr("Its own panels (a back is one of them)")), 0, 0, 1, 3)
        self.edge_checks = {}
        for index, side in enumerate(EDGE_SIDES):
            check = QCheckBox(tr(SIDE_WORDS[side]))
            check.toggled.connect(lambda on, s=side: self._edge(s, on))
            self.edge_checks[side] = check
            edges.addWidget(check, 1 + index // 3, index % 3)
        body.addLayout(edges)
        column.addWidget(section)

        section, body = _group("relations", expanded=False, title=tr("Depth and the least size"), hint=tr(
            "Its own depth: a space can end before the back of the furniture (0: as deep as the space it was split "
            "from). The least clear width and height: nothing makes it smaller — a pushed line or a typed size stops "
            "there."))
        form = QFormLayout()
        self.space_depth = _box(0, SIZE_RANGE[1], 0)
        self.space_depth.setToolTip(tr("0: as deep as the space it was split from"))
        self.min_width = _box(0, SIZE_RANGE[1], 0)
        self.min_height = _box(0, SIZE_RANGE[1], 0)
        form.addRow(tr("Its own depth"), self.space_depth)
        form.addRow(tr("Keeps a clear width of at least"), self.min_width)
        form.addRow(tr("Keeps a clear height of at least"), self.min_height)
        apply_space = QPushButton(tr("Apply"))
        apply_space.clicked.connect(self._space)
        self.space_button = apply_space
        form.addRow(apply_space)
        body.addLayout(form)
        column.addWidget(section)
        self.space_relations = section
        self._function_shown()
        return page

    def _size_rows(self) -> QGridLayout:
        """The space's clear width and height, typed exactly, and which side of it moves (``size_space``): the
        drawing shows the outcome as it is typed, and the note says what moves and which spaces change."""
        grid = QGridLayout()
        self.space_size, self.space_side = {}, {}
        for row, (axis, label) in enumerate(SIZE_LABELS.items()):
            box = _box(1, SIZE_RANGE[1], 0, decimals=1)
            box.valueChanged.connect(lambda *_: self._size_preview())
            box.lineEdit().returnPressed.connect(self._space_size)
            side = NoWheelCombo()
            for key, words in zip(SIZE_SIDES, SIZE_CHOICES[axis]):
                side.addItem(tr(words), key)
            side.currentIndexChanged.connect(lambda *_: self._size_preview())
            grid.addWidget(QLabel(tr(label)), row, 0)
            grid.addWidget(box, row, 1)
            grid.addWidget(side, row, 2)
            self.space_size[axis], self.space_side[axis] = box, side
        self.size_button = QPushButton(tr("Apply the size"))
        self.size_button.clicked.connect(self._space_size)
        grid.addWidget(self.size_button, 2, 2)
        self.size_note = hint_label("")
        grid.addWidget(self.size_note, 3, 0, 1, 3)
        grid.setColumnStretch(1, 1)
        return grid

    def _size_args(self, design: Design) -> dict[str, Any]:
        """The sizes typed that differ from the space's (and the sides chosen for them)."""
        space = self.view.selection[1]
        solved = layout(design)
        args: dict[str, Any] = {"space": space}
        for axis, key in (("x", "width"), ("z", "height")):
            value = self.space_size[axis].value()
            if abs(value - clear_size(design, space, axis, solved)) >= 0.05:
                args[key] = round(value, 1)
                args[f"{key}_side"] = self.space_side[axis].currentData()
        return args

    def _moving(self, design: Design, space: str, axis: str, side: str) -> str:
        """What moves for a side choice, in words: "D2", "the right side of the furniture"…"""
        low, high = size_sides(design, space, axis)
        side = size_side(design, space, axis, side)
        items = {"high": [high], "low": [low], "both": [low, high]}[side]
        if not all(items):
            return ""
        return tr(" and ").join(tr(FURNITURE_SIDES[i]) if i in FURNITURE_SIDES else i for i in items)

    def _size_preview(self) -> None:
        """The typed size shown in the drawing before it is applied, with what it changes — or why it cannot be."""
        design = self.design()
        if self._loading or design is None or self.view.selection[0] != "space":
            return
        space = self.view.selection[1]
        args = self._size_args(design)
        if len(args) == 1:
            self.view.show_preview(None)
            self.size_button.setEnabled(False)
            words = [tr("{size}: {what} moves", size=tr(SIZE_LABELS[axis]), what=self._moving(
                design, space, axis, self.space_side[axis].currentData()) or tr("nothing (it stands on the floor)"))
                for axis in ("x", "z")]
            self.size_note.setText(tr("Type a size; the drawing shows it before it is applied.") + "\n" +
                                   " · ".join(words))
            return
        try:
            new, _ = size_space(design, space, args.get("width"), args.get("height"), args.get("width_side", "auto"),
                                args.get("height_side", "auto"))
        except ValueError as exc:
            self.view.show_preview(None)
            self.size_button.setEnabled(False)
            self.size_note.setText("⚠ " + str(exc))
            return
        self.view.show_preview(new)
        self.size_button.setEnabled(True)
        old_solved, new_solved = layout(design), layout(new)
        changes = []
        for axis in ("x", "z"):
            if ("width" if axis == "x" else "height") not in args:
                continue
            moving = self._moving(design, space, axis, args["width_side" if axis == "x" else "height_side"])
            changes.append(tr("{what} moves", what=moving))
        for leaf in design.leaves():
            if leaf.function == VOID:
                continue
            for axis in ("x", "z"):
                before, after = clear_size(design, leaf.id, axis, old_solved), clear_size(new, leaf.id, axis, new_solved)
                if abs(after - before) >= 0.05:
                    changes.append(f"{leaf.id} {round(before, 1):g} → {round(after, 1):g} mm")
        for name, before, after in ((tr("Width"), design.width, new.width), (tr("Height"), design.height, new.height)):
            if abs(after - before) >= 0.05:
                changes.append(f"{name} {before:g} → {after:g} mm")
        self.size_note.setText(" · ".join(changes))

    def _space_size(self) -> None:
        design = self.design()
        if design is None or self.view.selection[0] != "space":
            return
        args = self._size_args(design)
        if len(args) > 1:
            self.view.show_preview(None)
            self._run("canvas_space_size", args)

    def _divider_page(self) -> QWidget:
        page = QWidget()
        column = QVBoxLayout(page)
        column.setContentsMargins(0, 0, 0, 0)
        self.divider_title = QLabel("")
        self.divider_title.setStyleSheet("font-weight: 650;")
        self.divider_title.setWordWrap(True)
        column.addWidget(self.divider_title)
        section, body = _group("geometry")
        form = QFormLayout()
        self.kind = tiles("line_kind", (("reference", tr("Reference line")), ("shared", tr("Shared panel"))), 2,
                          compact=True)
        self.kind.currentIndexChanged.connect(lambda *_: self._kind())
        form.addRow(tr("The line is"), self.kind)
        self.divider_thickness = _box(*THICKNESS_RANGE, 18)
        self.divider_thickness.editingFinished.connect(self._kind)
        form.addRow(tr("Panel thickness"), self.divider_thickness)
        self.merge_button = QPushButton(tr("Merge the two spaces (take the line away)"))
        self.merge_button.setObjectName("danger")
        self.merge_button.clicked.connect(lambda: self._run("canvas_merge", {"divider": self.view.selection[1]}))
        form.addRow(self.merge_button)
        body.addLayout(form)
        column.addWidget(section)
        section, body = _group("relations", title=tr("Where it stands and what it is in line with"), hint=tr(
            "A line keeps its place by a rule: a distance from a side, the clear size of the space beside it, a share "
            "of its space or equal spaces. When the furniture is stretched (Shift) every line moves by its rule. Below "
            "it, the boards across an upright that it can be aligned or joined with."))
        form = QFormLayout()
        self.rule = NoWheelCombo()
        for rule in (*RULES, ALIGN):
            self.rule.addItem(rule_words()[rule], rule)
        self.rule.currentIndexChanged.connect(self._rule_changed)
        form.addRow(tr("It stands"), self.rule)
        self.value = _box(0.01, SIZE_RANGE[1], 600, 1, 2)
        apply_place = QPushButton(tr("Apply"))
        apply_place.clicked.connect(self._place)
        self.place_button = apply_place
        row = QHBoxLayout()
        row.addWidget(self.value, 1)
        row.addWidget(apply_place)
        form.addRow(tr("Value"), row)
        self.detach_button = QPushButton(tr("Make it independent (a fixed distance where it is)"))
        self.detach_button.clicked.connect(self._detach)
        form.addRow(self.detach_button)
        body.addLayout(form)
        self.divider_joins = self._join_widgets()
        body.addWidget(self.divider_joins["box"])
        column.addWidget(section)
        self.divider_part, body = _group("part")
        self.divider_part_button = QPushButton(tr("Material, edge bands, holes and joints of this panel…"))
        self.divider_part_button.clicked.connect(lambda: self.edit_part(self.view.selection[1]))
        body.addWidget(self.divider_part_button)
        column.addWidget(self.divider_part)
        return page

    def _spaces_page(self) -> QWidget:
        """Several spaces selected (Shift + click): one common door over them."""
        page = QWidget()
        column = QVBoxLayout(page)
        column.setContentsMargins(0, 0, 0, 0)
        self.spaces_title = QLabel("")
        self.spaces_title.setStyleSheet("font-weight: 650;")
        self.spaces_title.setWordWrap(True)
        column.addWidget(self.spaces_title)
        section, body = _group("inside", hint=tr(
            "One door (or two side by side) over the selected spaces: they must make one rectangle together. They keep "
            "their shelves; the boards between them stay behind the door."))
        row = QHBoxLayout()
        row.addWidget(QLabel(tr("Doors")))
        self.cover_count = QSpinBox()
        self.cover_count.setRange(1, 2)
        self.cover_count.valueChanged.connect(lambda *_: self.cover_hinge.setVisible(self.cover_count.value() == 1))
        row.addWidget(self.cover_count)
        self.cover_hinge = self._hinge_box()
        row.addWidget(self.cover_hinge, 1)
        self.cover_button = QPushButton(tr("Give them a common door"))
        self.cover_button.clicked.connect(self._cover)
        row.addWidget(self.cover_button)
        body.addLayout(row)
        self.cover_problem = hint_label("")
        body.addWidget(self.cover_problem)
        column.addWidget(section)
        return page

    def _cover(self) -> None:
        spaces = [s for s in self.view.selection[1].split(",") if s]
        args: dict[str, Any] = {"spaces": spaces, "fronts": self.cover_count.value()}
        if self.cover_count.value() == 1:
            args["hinge"] = self.cover_hinge.currentData()
        self._run("canvas_cover", args)

    def _panel_page(self) -> QWidget:
        """A panel of the boundary or of a space: take it off, raise the bottom over a plinth, edit the board."""
        page = QWidget()
        column = QVBoxLayout(page)
        column.setContentsMargins(0, 0, 0, 0)
        self.panel_title = QLabel("")
        self.panel_title.setStyleSheet("font-weight: 650;")
        self.panel_title.setWordWrap(True)
        column.addWidget(self.panel_title)
        section, body = _group("geometry")
        self.panel_plinth_row = QWidget()
        row = QHBoxLayout(self.panel_plinth_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(QLabel(tr("Plinth")))
        self.panel_plinth = _box(*PLINTH_RANGE, 0)
        row.addWidget(self.panel_plinth, 1)
        self.panel_plinth_button = QPushButton(tr("Apply"))
        self.panel_plinth_button.clicked.connect(
            lambda: self._run("canvas_plinth", {"plinth": self.panel_plinth.value()}))
        row.addWidget(self.panel_plinth_button)
        body.addWidget(self.panel_plinth_row)
        self.panel_off_button = QPushButton(tr("Take this panel off"))
        self.panel_off_button.setObjectName("danger")
        self.panel_off_button.clicked.connect(self._panel_off)
        body.addWidget(self.panel_off_button)
        column.addWidget(section)
        self.panel_relations, body = _group("relations", title=tr("Aligned and joined boards"), hint=tr(
            "Boards in line on both sides of an upright: align one with the other, or join them into one board running "
            "through the upright."))
        self.panel_joins = self._join_widgets()
        body.addWidget(self.panel_joins["box"])
        column.addWidget(self.panel_relations)
        section, body = _group("part")
        self.panel_part_button = QPushButton(tr("Material, edge bands, holes and joints of this panel…"))
        self.panel_part_button.clicked.connect(lambda: self.edit_part(self.view.selection[1]))
        body.addWidget(self.panel_part_button)
        column.addWidget(section)
        return page

    def _join_widgets(self) -> dict[str, Any]:
        """A level board's neighbours across an upright: align one with it, or join them into one board running
        through the upright (the upright is cut there); a joined board is separated again."""
        box = QWidget()
        form = QFormLayout(box)
        form.setContentsMargins(0, 0, 0, 0)
        found = {"box": box, "partner": NoWheelCombo(), "align": QPushButton(tr("Align")),
                 "join": QPushButton(tr("Align and join")), "state": QLabel(""),
                 "separate": QPushButton(tr("Separate the joined boards"))}
        found["partner"].setToolTip(tr("The boards across the panel at either end of this one, the nearest first."))
        found["align"].setToolTip(tr("The chosen board comes in line with this one and follows it."))
        found["join"].setToolTip(tr("The chosen board comes in line with this one and both become one board running "
                                    "through the panel between them; that panel is cut there."))
        found["align"].clicked.connect(lambda: self._join_run(found, False))
        found["join"].clicked.connect(lambda: self._join_run(found, True))
        found["separate"].clicked.connect(lambda: self._run("canvas_separate", {"board": self.view.selection[1]}))
        found["state"].setWordWrap(True)
        form.addRow(tr("Next to it"), found["partner"])
        row = QHBoxLayout()
        row.addWidget(found["align"])
        row.addWidget(found["join"])
        form.addRow(row)
        form.addRow(found["state"])
        form.addRow(found["separate"])
        return found

    def _join_run(self, widgets: dict[str, Any], join: bool) -> None:
        other = widgets["partner"].currentData()
        if other:
            self._run("canvas_align", {"board": other, "to": self.view.selection[1], "join": join})

    def _joins_shown(self, widgets: dict[str, Any], design: Design, key: str) -> bool:
        """The join controls filled for a board; False when it is no level board (nothing to show)."""
        try:
            own = board(design, layout(design), key)
        except (KeyError, ValueError):
            widgets["box"].setVisible(False)
            return False
        widgets["box"].setVisible(True)
        combo = widgets["partner"]
        combo.clear()
        words = {"left": tr("across|on the left"), "right": tr("across|on the right"), "below": tr("across|below"),
                 "above": tr("across|above")}
        for other, side, change in partners(design, key):
            combo.addItem(tr("{board} ({side}, {change} mm)", board=other, side=words[side], change=f"{change:+g}"),
                          other)
        if not combo.count():
            combo.addItem(tr("No board to join across a panel"), "")
        for name in ("partner", "align", "join"):
            widgets[name].setEnabled(bool(combo.currentData()))
        others = [ref for pair in design.joins if own.ref in pair for ref in pair if ref != own.ref]
        widgets["state"].setText(tr("Joined with {boards}: one board through the panel between them.",
                                    boards=", ".join(others)) if others else "")
        widgets["state"].setVisible(bool(others))
        widgets["separate"].setVisible(bool(others))
        return True

    def _boards_aligned(self, key: str, to: str) -> None:
        """A board dropped in line with another (Ctrl+Shift): across an upright the user may join them too."""
        design = self.design()
        if design is None:
            return
        join = False
        if any(other == key for other, _, _ in partners(design, to)):
            choice = self.choose(tr("Align {board} with {other}", board=key, other=to), tr(
                "{board} and {other} meet at a panel across them. Join them into one board running through it (that "
                "panel is cut there), or only align them?", board=key, other=to),
                [("join", tr("Align and join")), ("align", tr("Only align"))])
            if not choice:
                self.show_status(tr("Cancelled; nothing changed."), True)
                return
            join = choice == "join"
        self._run("canvas_align", {"board": key, "to": to, "join": join})

    # ------------------------------------------------------------------ mode
    def set_mode(self, mode: str) -> None:
        if mode not in ("cabinet", "solid", "room", "bound", MODE):
            return
        self.mode = mode
        mine = mode == MODE
        self.page.setVisible(mine)
        if mine:
            for page in (self.app.cabinet_page, self.app.solid.page, self.app.kitchen.page, self.app.bound.page):
                page.setVisible(False)
            self.refresh()
        self.app._controls()
        self.app.focus_changed()

    # ------------------------------------------------------------------ data
    def canvases(self) -> list[dict[str, Any]]:
        return [m for m in (self.app.project or {}).get("canvases", []) or [] if not m.get("problem")] \
            if self.app.document else []

    def model(self) -> dict[str, Any] | None:
        return next((m for m in self.canvases() if m["name"] == self.selected), None)

    def design(self) -> Design | None:
        model = self.model()
        return Design.from_json(model["design"]) if model else None

    def refresh(self) -> None:
        names = [m["name"] for m in self.canvases()]
        if self.selected not in names:
            self.selected = names[-1] if names else None
        self._loading = True
        try:
            self.canvas_choice.clear()
            for model in self.canvases():
                self.canvas_choice.addItem(model.get("label") or model["name"], model["name"])
            if self.selected:
                self.canvas_choice.setCurrentIndex(self.canvas_choice.findData(self.selected))
        finally:
            self._loading = False
        if not names:
            self.new_box.show()
        self._templates()
        self.view.set_design(self.design())
        self._fronts_shown(self.design())
        self._selection_changed(*self.view.selection)
        self.controls()

    def on_result(self, result: dict[str, Any]) -> None:
        kind = result.get("kind", "")
        if kind in ("canvas_create", "canvas_template_create", "canvas_import", "canvas_duplicate"):
            known = getattr(self, "_known", set())
            fresh = [m["name"] for m in self.canvases() if m["name"] not in known]
            self.selected = fresh[-1] if fresh else self.selected
            self.new_box.hide()
        if kind.startswith("canvas_") or kind in ("open", "select", "new_project", "refresh", "model_undo",
                                                  "model_redo"):
            self.refresh()
            self.app.focus_changed()

    def _canvas_chosen(self, *_: Any) -> None:
        if self._loading:
            return
        self.selected = self.canvas_choice.currentData()
        self.view.selection = ("", "")
        self.refresh()
        self.app.focus_changed()

    def _sizes_toggled(self, on: bool) -> None:
        self.view.show_sizes = on
        self.app.prefs.set("canvas_sizes", on)
        self.view.update()

    def _relations_toggled(self, on: bool) -> None:
        self.view.show_relations = on
        self.view.update()

    def part_name(self, key: str) -> str | None:
        """The bound part a key of the canvas stands for (``D1``, ``outer:bottom``, ``S3:left``)."""
        from mobilya.services.canvas import own_parts
        design = self.design()
        key = joined_key(design, key) if design is not None else key       # a joined board: its run's part
        model = own_parts(self.app.project or {}, self.selected or "").get(key)
        return model["name"] if model else None

    # ------------------------------------------------------------------ selection
    def _selection_changed(self, kind: str, item: str) -> None:
        design = self.design()
        self.view.show_preview(None)            # a typed size not applied is dropped
        if design is None or not kind:
            self.context.setCurrentIndex(0)
            return
        self._loading = True
        try:
            solved = layout(design)
            if kind == "spaces":
                self.context.setCurrentIndex(4)
                spaces = item.split(",")
                self.spaces_title.setText(tr("{count} spaces selected: {spaces}", count=len(spaces),
                                             spaces=", ".join(spaces)))
                try:                            # what a common door over them would be (or why not)
                    from mobilya.domain.canvas.design import cover, cover_box
                    covered = cover(design, spaces, 1)
                    x0, x1, z0, z1 = cover_box(covered, layout(covered), covered.covers[-1])
                    self.cover_count.setValue(2 if x1 - x0 > 650 else 1)
                    self.cover_problem.setText(tr("A door of {width} × {height} mm.", width=f"{x1 - x0:.0f}",
                                                  height=f"{z1 - z0:.0f}"))
                    self.cover_button.setEnabled(True)
                except ValueError as exc:
                    self.cover_problem.setText("⚠ " + str(exc))
                    self.cover_button.setEnabled(False)
                self.cover_hinge.setVisible(self.cover_count.value() == 1)
            elif kind == "space":
                self.context.setCurrentIndex(1)
                space = design.space(item)
                region = solved.regions[item]
                size = " × ".join(f"{round(hi.value - lo.value):g}" for lo, hi in
                                  (region.clear[0], region.clear[2], region.clear[1]))
                self.space_title.setText(tr("Space {space}: clear {size} mm", space=item, size=size)
                                         + (" · " + tr("split") if space.divider else ""))
                leaf = not space.divider
                for widget in (*self.equal_buttons.values(), self.function_button,
                               self.function, self.shelf_count, self.door_count, self.drawer_count, self.hinge):
                    widget.setEnabled(leaf)
                self.function.setCurrentIndex(1 if space.function == "drawers" else 0)
                self.shelf_count.setValue(space.shelves)
                self.door_count.setValue(space.fronts if space.function == "doors" else 0)
                self.drawer_count.setValue(space.fronts if space.function == "drawers" else 3)
                self.hinge.setCurrentIndex(self.hinge.findData(space.hinge))
                self._function_shown()
                covered = design.cover_of(item)
                self.door_count.setEnabled(leaf and covered is None)
                self.cover_note.setText(tr("Behind the common door {door}: its shelves are set here.",
                                           door=covered.name) if covered else
                                        tr("A common door over several spaces: Shift + click them in the drawing."))
                self.uncover_button.setVisible(covered is not None)
                for axis, box in self.space_size.items():
                    box.setValue(round(clear_size(design, item, axis, solved), 1))
                    self.space_side[axis].setCurrentIndex(0)
                self.space_depth.setValue(space.depth)
                self.min_width.setValue(space.min_width)
                self.min_height.setValue(space.min_height)
                self.space_relations.set_summary(tr("its own depth {depth} mm", depth=f"{space.depth:g}")
                                                 if space.depth else "")
                for side, button in self.grow_buttons.items():
                    button.setEnabled(leaf and outside(design, solved, item, side)
                                      and not (side == "top" and under_top(design, item)))
                self.remove_button.setEnabled(leaf and item != "S1")
                shared = {side for side, d in side_dividers(design, item).items()
                          if design.divider(d).kind == "shared"}
                edges = dict(design.edges_of(item))
                for side, check in self.edge_checks.items():
                    check.setChecked(side in edges)
                    check.setEnabled(side not in shared)
            elif kind == "divider":
                self.context.setCurrentIndex(2)
                divider = design.divider(item)
                at = solved.lines[item].at.value
                self.divider_title.setText(tr("Line {divider}: {low} / {high}, at {at} mm", divider=item,
                                              low=divider.low, high=divider.high, at=f"{round(at, 1):g}"))
                self.kind.setCurrentIndex(self.kind.findData(divider.kind))
                self.divider_thickness.setValue(divider.thickness)
                self.rule.setCurrentIndex(self.rule.findData(divider.rule))
                self._value_range(divider.rule)
                self.value.setValue(divider.value)
                leaves = not design.space(divider.low).divider and not design.space(divider.high).divider
                self.merge_button.setEnabled(leaves)
                self.divider_part.setVisible(divider.kind == "shared")
                self.detach_button.setVisible(divider.rule == ALIGN)
                self._joins_shown(self.divider_joins, design, item)
                if divider.rule == ALIGN:
                    self.divider_title.setText(self.divider_title.text() + " · " + tr(
                        "in line with {ref}", ref=divider.ref))
            else:
                self.context.setCurrentIndex(3)
                owner, side = item.split(":")
                name = tr(PANEL_WORDS[side]) if owner == "outer" else tr("{side} of {space}",
                                                                        side=tr(PANEL_WORDS[side]), space=owner)
                thickness = dict(design.edges_of("S1" if owner == "outer" else owner)).get(side, 0.0)
                self.panel_title.setText(tr("Panel: {name}, {thickness} mm", name=name,
                                            thickness=f"{thickness:g}"))
                self.panel_plinth_row.setVisible(item == "outer:bottom")
                self.panel_plinth.setValue(design.plinth)
                self.panel_part_button.setEnabled(self.part_name(item) is not None)
                self.panel_relations.setVisible(self._joins_shown(self.panel_joins, design, item))
        finally:
            self._loading = False
        if kind == "space":
            self._size_preview()                # what typing a size would move

    def _value_range(self, rule: str) -> None:
        if rule == "ratio":
            self.value.setRange(0.01, 0.99)
            self.value.setDecimals(2)
            self.value.setSuffix("")
        elif rule == "equal":
            self.value.setRange(2, MAX_EQUAL)
            self.value.setDecimals(0)
            self.value.setSuffix("")
        else:
            self.value.setRange(1, SIZE_RANGE[1])
            self.value.setDecimals(0)
            self.value.setSuffix(" mm")

    def _rule_changed(self, *_: Any) -> None:
        if self._loading:
            return
        rule = self.rule.currentData()
        self._value_range(rule)
        design, item = self.design(), self.view.selection[1]
        if design is None or self.view.selection[0] != "divider":
            return
        divider = design.divider(item)
        if rule == divider.rule:
            self.value.setValue(divider.value)
        elif rule == "equal":
            self.value.setValue(2)
        else:                                # the line stays where it is: its place in the new rule's terms
            self.value.setValue(self.view.value_at(item, layout(design).lines[item].at.value, rule)[0])

    # ------------------------------------------------------------------ actions
    def _run(self, command: str, args: dict[str, Any]) -> bool:
        if command not in ("canvas_create", "canvas_template_create") and not self.selected:
            return False
        self._known = {m["name"] for m in self.canvases()}
        named = command.startswith("canvas_") and command not in ("canvas_create", "canvas_template_create")
        payload = {**self.app._context(), "data_dir": str(self.app.settings.data_dir),
                   "args": {**({"name": self.selected} if named else {}), **args}}
        return self.app._dispatch(command, payload)      # the outcome comes back through the app's message

    def show_status(self, text: str, success: bool) -> None:
        self.status.setText(("⚠ " if not success and text else "") + text)
        self.status.setObjectName("" if success else "error")
        self.status.setVisible(bool(text))

    def create_canvas(self) -> None:
        template = self.new_template.currentData()
        if template:
            self._run("canvas_template_create", {"template": template,
                                                 "size": {key: box.value() for key, box in self.new_size.items()},
                                                 **({"label": self.new_label.text().strip()}
                                                    if self.new_label.text().strip() else {})})
            return
        sides = [side for side, check in self.new_sides.items() if check.isChecked()]
        self._run("canvas_create", {"size": {key: box.value() for key, box in self.new_size.items()},
                                    "panels": sides, "panel_thickness": self.new_thickness.value(),
                                    **({"label": self.new_label.text().strip()} if self.new_label.text().strip()
                                       else {})})

    def _split_equal(self, axis: str) -> None:
        self._run("canvas_split_equal", {"space": self.view.selection[1], "axis": axis,
                                         "count": self.equal_count.value(),
                                         "kind": "shared" if self.split_shared.isChecked() else "reference",
                                         "thickness": self.split_thickness.value()})

    def _hinge_box(self) -> NoWheelCombo:
        box = NoWheelCombo()
        for hinge, text in (("auto", tr("hinge|Automatic")), ("left", tr("Hinged on the left")),
                            ("right", tr("Hinged on the right")), ("top", tr("Flap, hinged at the top")),
                            ("bottom", tr("Flap, hinged at the bottom"))):
            box.addItem(text, hinge)
        return box

    def _function_shown(self) -> None:
        """Only the numbers the choice takes: shelves and doors (0 and 0: open; the hinge for one door), or drawers."""
        doors = self.function.currentData() == "doors"
        for widget in (self.shelf_label, self.shelf_count, self.front_label, self.door_count):
            widget.setVisible(doors)
        self.drawer_label.setVisible(not doors)
        self.drawer_count.setVisible(not doors)
        self.hinge.setVisible(doors and self.door_count.value() == 1)

    def _function(self) -> None:
        """Shelves and doors: doors (the shelves behind them), else shelves, else open; or drawers."""
        args: dict[str, Any] = {"space": self.view.selection[1]}
        if self.function.currentData() == "drawers":
            args.update(function="drawers", fronts=self.drawer_count.value())
        elif self.door_count.value():
            args.update(function="doors", fronts=self.door_count.value(), shelves=self.shelf_count.value())
            if self.door_count.value() == 1:
                args["hinge"] = self.hinge.currentData()
        else:
            shelves = self.shelf_count.value()
            args.update(function="shelves" if shelves else "open", shelves=shelves)
        self._run("canvas_function", args)

    def _fronts(self) -> None:
        self._run("canvas_fronts", {"fit": self.fit.currentData(), "gap": self.front_gap.value(),
                                    "thickness": self.front_thickness.value(), "handle": self.handle.currentData(),
                                    "handle_spacing": self.handle_spacing.currentData()})

    def _resize(self) -> None:
        self._run("canvas_resize", {"size": {key: box.value() for key, box in self.size_boxes.items()}})

    def _top(self) -> None:
        text = self.top_text.text().strip()
        try:
            points = [[float(v) for v in item.split(":")] for item in text.replace(",", ".").split(";") if item.strip()]
        except ValueError:
            self.show_status(tr("The top contour is a list of points (x, height) from the left to the right."), False)
            return
        self._run("canvas_top", {"top": points})

    def _contoured(self, points: Any, owner: str) -> None:
        """A top corner dragged: the boundary's top contour, or a section's own (``owner``); one step."""
        self._run("canvas_top", {"top": [list(p) for p in points], **({"space": owner} if owner else {})})

    def _pushed(self, item: str, by: float, ask: str) -> None:
        """A line or a side pushed / pulled: one step; a line of equal spaces asks the relation it keeps first."""
        args = {"item": item, "by": by}
        if ask == "equal":
            choice = self.choose(tr("Move {divider} by itself", divider=item), tr(
                "{divider} shares its space out equally with the lines beside it. Moved by itself the spaces are no "
                "longer equal: which relation should it keep?", divider=item),
                [("width_low", tr("Keep the width of the space before it")), ("ratio", tr("Keep its share of the space"))])
            if not choice:
                self.show_status(tr("Cancelled; nothing changed."), True)
                return
            args["rule"] = choice
        self._run("canvas_push", args)

    def _conflict(self, divider_id: str, at: float) -> None:
        """A line moved by itself whose relation cannot hold (equal spaces, in line with another line): the user picks
        the relation it gets — never broken silently."""
        design = self.design()
        if design is not None and design.divider(divider_id).rule == ALIGN:
            ref = design.divider(divider_id).ref
            choice = self.choose(tr("Move {divider} by itself", divider=divider_id), tr(
                "{divider} stands in line with {ref} and follows it. Moved by itself it leaves it: keep it in line, or "
                "make it independent here?", divider=divider_id, ref=ref),
                [("from_low", tr("Make it independent here"))])
            if not choice:
                self.show_status(tr("Cancelled; nothing changed."), True)
                return
            value, rule = self.view.value_at(divider_id, at, "from_low")
            self._run("canvas_move", {"divider": divider_id, "value": value, "rule": rule})
            return
        choice = self.choose(tr("Move {divider} by itself", divider=divider_id), tr(
            "{divider} shares its space out equally with the lines beside it. Moved by itself the spaces are no longer "
            "equal: which relation should it keep?", divider=divider_id),
            [("width_low", tr("Keep the width of the space before it")), ("ratio", tr("Keep its share of the space"))])
        if not choice:
            self.show_status(tr("Cancelled; nothing changed."), True)
            return
        value, rule = self.view.value_at(divider_id, at, choice)
        self._run("canvas_move", {"divider": divider_id, "value": value, "rule": rule})

    def _operated(self, info: dict[str, Any]) -> None:
        """A handle dragged and let go: where the drag can mean two things (which space an end grows, lengthen an arm
        or grow a new section beyond it) the user picks one; then one command."""
        outcome, design = info["outcome"], self.design()
        choice = ""
        for _ in range(3):
            if not outcome.choices:
                break
            choice = self.choose(tr("Grow the furniture"), tr("What should this drag do?"), outcome.choices)
            if not choice:
                self.show_status(tr("Cancelled; nothing changed."), True)
                return
            outcome = junctions.drag(design, info["handle"], *info["at"], choice=choice, typed=info.get("typed"),
                                     reach=info.get("reach", 0.0))
        if outcome.command is None:
            self.show_status(outcome.problem or tr("Cancelled; nothing changed."), not outcome.problem)
            return
        name, args = outcome.command
        self._run(name, dict(args))

    def _grow(self, side: str) -> None:
        self._run("canvas_grow", {"space": self.view.selection[1], "side": side, "size": self.grow_size.value()})

    def _detach(self) -> None:
        """A line in line with another made independent: a fixed distance where it stands now."""
        design, item = self.design(), self.view.selection[1]
        if design is None or self.view.selection[0] != "divider":
            return
        value, rule = self.view.value_at(item, layout(design).lines[item].at.value, "from_low")
        self._run("canvas_move", {"divider": item, "value": value, "rule": rule})

    # ------------------------------------------------------------------ edit in canvas
    def import_sources(self) -> list[str]:
        """What "Edit in canvas" takes: the cabinet a selected board belongs to, else the selected objects, else the
        cabinet selected in the panel's list."""
        app = self.app
        cabinets = {m["name"] for m in (app.project or {}).get("cabinets", [])}
        try:
            from mobilya.ui import workbench
            owners = [owner for owner, _ in workbench.selected_objects(app.document) if owner in cabinets]
            if owners:
                return owners[:1]
            names = workbench.selected_names(app.document)
            if names:
                return names
        except Exception:                        # outside FreeCAD: the list's cabinet
            pass
        return [app.selected] if app.selected else []

    def edit_selection(self, sources: list[str] | None = None) -> None:
        sources = sources if sources is not None else self.import_sources()
        if not self.app.document or not sources:
            self.show_status(tr("Select a cabinet (or the boards of a model) first, in the 3D view or the list."),
                             False)
            return
        from .canvas_import import ImportDialog
        self.import_dialog = ImportDialog(self.app, sources)
        self.import_dialog.open()

    def import_model(self, args: dict[str, Any]) -> bool:
        self._known = {m["name"] for m in self.canvases()}
        payload = {**self.app._context(), "data_dir": str(self.app.settings.data_dir), "args": dict(args)}
        if self.mode != MODE:
            self.app.solid.type_choice.setCurrentIndex(self.app.solid.type_choice.findData(MODE))
        return self.app._dispatch("canvas_import", payload)

    def choose(self, title: str, text: str, options: list[tuple[str, str]]) -> str:
        """One of ``options`` (key, button text) or "" for Cancel."""
        box = QMessageBox(self.app._dialog_parent())
        box.setWindowTitle(title)
        box.setText(text)
        buttons = {box.addButton(label, QMessageBox.ButtonRole.AcceptRole): key for key, label in options}
        box.addButton(tr("Cancel"), QMessageBox.ButtonRole.RejectRole)
        box.exec()
        return buttons.get(box.clickedButton(), "")

    def _save_template(self) -> None:
        name = self.template_name.text().strip()
        if name:
            self._run("canvas_template_save", {"template": name, "replace": True})

    def _templates(self) -> None:
        """The templates offered for a new canvas (those of Freeniture and the workshop's own)."""
        from mobilya.services import canvas_templates
        current = self.new_template.currentData()
        self._loading = True
        try:
            self.new_template.clear()
            self.new_template.addItem(tr("An empty boundary"), "")
            try:
                found = canvas_templates.templates(self.app.settings.data_dir)
            except Exception:                    # an unreadable file: the shipped ones are still offered
                found = [t for t in canvas_templates.templates(self.app.settings.data_dir / "__none__")]
            self._template_items = {t.key: t for t in found}
            for item in found:
                self.new_template.addItem(item.name, item.key)
            index = self.new_template.findData(current)
            self.new_template.setCurrentIndex(max(index, 0))
        finally:
            self._loading = False

    def _template_chosen(self, *_: Any) -> None:
        if self._loading:
            return
        item = getattr(self, "_template_items", {}).get(self.new_template.currentData())
        for side, check in self.new_sides.items():
            check.setEnabled(item is None)
        size = NEW_SIZE if item is None else {"width": item.design.width, "height": item.design.height,
                                              "depth": item.design.depth}
        for key, value in size.items():
            self.new_size[key].setValue(value)

    def _fronts_shown(self, design: Design | None) -> None:
        if design is None:
            return
        self._loading = True
        try:
            self.size_boxes["width"].setValue(design.width)
            self.size_boxes["height"].setValue(design.height)
            self.size_boxes["depth"].setValue(design.depth)
            self.start_box.set_summary(f"{design.width:g} × {design.height:g} × {design.depth:g} mm")
            self.top_text.setText("; ".join(f"{x:g}:{z:g}" for x, z in design.top))
            self.plinth.setValue(design.plinth)
            for side, check in self.outer_checks.items():
                check.setChecked(side in dict(design.outer))
            bits = [tr("plinth {size} mm", size=f"{design.plinth:g}")] if design.plinth else []
            if design.top:
                bits.append(tr("sloped top"))
            self.boundary_box.set_summary(", ".join(bits))
            settings = design.fronts
            self.fit.setCurrentIndex(self.fit.findData(settings.fit))
            self.front_gap.setValue(settings.gap)
            self.front_thickness.setValue(settings.thickness)
            self.handle.setCurrentIndex(self.handle.findData(settings.handle))
            self.handle_spacing.setCurrentIndex(self.handle_spacing.findData(settings.handle_spacing))
        finally:
            self._loading = False

    def _space(self) -> None:
        self._run("canvas_space", {"space": self.view.selection[1], "depth": self.space_depth.value(),
                                   "min_width": self.min_width.value(), "min_height": self.min_height.value()})

    def _edge(self, side: str, on: bool) -> None:
        if self._loading:
            return
        self._run("canvas_edge", {"space": self.view.selection[1], "side": side, "panel": on, "thickness": 18})

    def _outer(self, side: str, on: bool) -> None:
        if self._loading:
            return
        self._run("canvas_outer", {"side": side, "panel": on, "thickness": 18})

    def _panel_off(self) -> None:
        owner, side = self.view.selection[1].split(":")
        if owner == "outer":
            self._run("canvas_outer", {"side": side, "panel": False})
        else:
            self._run("canvas_edge", {"space": owner, "side": side, "panel": False})

    def _kind(self) -> None:
        if self._loading or self.view.selection[0] != "divider":
            return
        self._run("canvas_divider", {"divider": self.view.selection[1], "kind": self.kind.currentData(),
                                     "thickness": self.divider_thickness.value()})

    def _place(self) -> None:
        rule = self.rule.currentData()
        divider = self.design().divider(self.view.selection[1]) if self.design() else None
        if rule == ALIGN:
            if divider is None or divider.rule != ALIGN:
                self.show_status(tr("Join a line to another by dragging it onto it with Ctrl+Shift."), False)
                return
            self._run("canvas_move", {"divider": divider.id, "rule": ALIGN, "value": self.value.value(),
                                      "ref": divider.ref})
            return
        value = int(self.value.value()) if rule == "equal" else self.value.value()
        self._run("canvas_move", {"divider": self.view.selection[1], "rule": rule, "value": value})

    # ------------------------------------------------------------------ the part and production
    def edit_part(self, key: str) -> None:
        """5. Part: the board on the bound part page — material, edge bands, grain, holes and joints are set there, the
        canvas keeps its place and size."""
        name = self.part_name(key)
        if name is None:
            self.show_status(tr("This line is no board: make it a shared panel first."), False)
            return
        self.app.bound.select_part(name)

    def check_parts(self) -> list[str]:
        """6. Check: every board of the canvas buildable, with its holes; the problems by name (also returned)."""
        from mobilya.services.canvas import own_parts
        own = own_parts(self.app.project or {}, self.selected or "")
        problems = []
        for key, model in sorted(own.items()):
            label = model.get("label", key)
            if model.get("state", "ok") != "ok":
                problems.append(f"{label}: {model.get('state')}")
            problems += [f"{label}: {text}" for text in model.get("problems", []) + (model.get("joints") or {}).get(
                "problems", [])]
        if problems:
            self.show_status("\n".join(problems[:8]), False)
        else:
            boards = sum(len(m.get("copies", ())) for m in own.values())
            self.show_status(tr("✓ All {count} boards of the canvas can be made; their holes are checked.",
                                count=boards), True)
        return problems

    def _show_outputs(self, tab: QWidget) -> None:
        self.app.tabs.setCurrentWidget(tab)
        try:
            from mobilya.ui import workbench
            workbench.show_outputs()
        except Exception:                        # outside FreeCAD: the outputs window itself
            self.app.outputs.show()

    def _cnc(self) -> None:
        self.app.drill_scope.setCurrentIndex(self.app.drill_scope.findData("form"))     # the chosen canvas
        self.app.export_cnc_files()

    def controls(self) -> None:
        app = self.app
        ready = app.cad is not None and not app._busy and app.document is not None
        self.create_button.setEnabled(ready)
        self.delete_button.setEnabled(ready and self.selected is not None)
        self.duplicate_button.setEnabled(ready and self.selected is not None)
        self.context.setEnabled(ready and self.selected is not None)
        self.view.setEnabled(ready)
        if self.mode == MODE:
            for button in (app.create_button, app.update_button, app.duplicate_button, app.delete_button):
                button.setEnabled(False)


__all__ = ["CanvasController", "MODE", "success_texts"]
