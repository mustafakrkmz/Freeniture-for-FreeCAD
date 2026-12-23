"""Bound parts in the Freeniture panel (stage BP1): the "Bound part" choice beside cabinets, solid wood and the room.

``BoundController`` belongs to ``MobilyaApp``. It adds "Bound part" to the furniture-type choice and its own page:
the list of the project's bound parts (with their state: ◌ orphan, ⚠ cannot be built), and a short form — the
faces chosen from lists (object ▸ part ▸ side, e.g. "Dolap 1 ▸ Sol yan ▸ iç yüz"), gaps, thickness and panel model,
the placing (on a face, spread evenly, repeated) with the alignment, count and step, and the two directions across
the board (to a second face or a fixed size). The resulting board is shown as text while typing, solved by the same
pure-Python solver the model uses. Model changes go through the app's ``_dispatch`` → ``run_task`` → the command
layer (``bound_create``/``bound_update``/``bound_delete``/``bound_rebuild``), one Undo step each. Stage BP2 adds the
click flow (``mobilya.ui.bound_click``: a click into a space in 3D finds its faces and fills this form; ⌖ next to a
face picks it in 3D; the faces of the part being edited are shown on the model).
"""
from dataclasses import replace
import logging
from typing import Any

from mobilya.domain.bound import panel_models
from mobilya.domain.bound.scene import Scene, scene_of, side_word
from mobilya.domain.bound.solver import Memory, solve
from mobilya.domain.bound.spec import EDGE_FACES, Anchor, BoundPart, FaceRef, Layout, Span
from mobilya.errors import FurnitureError
from mobilya.domain.material_names import shown as material_label
from mobilya.i18n import tr
from mobilya.services import bound as service
from mobilya.ui.bound_click import BoundClicks
from mobilya.ui.bound_joints import JointSection
from mobilya.ui.bound_shape import ShapeBox
from mobilya.ui.choice_icons import tiles
from mobilya.ui.fields import NoWheelCombo, NumberBox, Section, Segmented, ask, help_area, hint_label
from mobilya.ui.qt import (
    QCheckBox, QFormLayout, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QObject, QPushButton,
    QScrollArea, QSpinBox, Qt, QTimer, QVBoxLayout, QWidget, Signal,
)

LOG = logging.getLogger("mobilya")
KINDS = ("bound_create", "bound_update", "bound_delete", "bound_rebuild")
MODE = "bound"
PLACINGS = (("face", "On a face"), ("spread", "Spread evenly"), ("repeat", "Repeat"))
REPEATS = (("step", "By a step from the face"), ("step_centred", "By a step, centred between two faces"),
           ("distances", "At distances from the face"))
ALIGN_TEXTS = (("above", "Beyond the plane"), ("centre", "Centred"), ("below", "Before the plane"))
SENSE_TEXTS = (("out", "Out of the face"), ("in", "Into the face"),
               ("point", "Up to where the other faces meet"))         # BP4: a triangle
GRAIN_TEXTS = (("", "As the panel model"), ("a", "Along direction a"), ("b", "Along direction b"),
               ("none", "No grain"))
REFERENCE_TEXTS = (("", "As the panel model"), ("t2", "Away from the placing face"),
                   ("t1", "Towards the placing face"))
STATE_MARKS = {"ok": "", "orphan": "◌ ", "error": "⚠ "}
OVERLAP_MARK = "⧉ "
NEW_GAP = 300.0             # a new shelf on a face stands this far above it
HELP = ("A bound part is a board sized and placed by the faces around it. Move the mouse over a space in the 3D "
        "view and click: the board is shown before it is made. To bind one of its faces, click that face, then the "
        "face it goes to. From then on it follows its faces.")


ADVANCED = {False: "Advanced ▸", True: "Advanced ▾"}


def success_texts() -> dict[str, str]:
    return {"bound_create": tr("Bound part created; it follows its faces."),
            "bound_update": tr("Bound part changed."),
            "bound_delete": tr("Bound part deleted."),
            "bound_rebuild": tr("Bound parts updated from the model.")}


class AnchorPicker(QWidget):
    """A face (object ▸ part ▸ side) and the gap from it."""

    changed = Signal()
    pick_requested = Signal()           # stage BP2: ⌖, the next click on a face in 3D sets it

    def __init__(self, title: str, gap: bool = True) -> None:
        super().__init__()
        self.scene: Scene | None = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(3)
        self.title = QLabel(title)
        layout.addWidget(self.title)
        row = QHBoxLayout()
        row.setSpacing(4)
        self.object = NoWheelCombo()
        self.object.setToolTip(tr("The cabinet, the room, the piece or the bound part"))
        self.part = NoWheelCombo()
        self.part.setToolTip(tr("The part (by its stable role: it stays the same part when the cabinet changes)"))
        row.addWidget(self.object, 1)
        row.addWidget(self.part, 1)
        self.pick_button = QPushButton("⌖")
        self.pick_button.setCheckable(True)
        self.pick_button.setFixedSize(34, 34)
        self.pick_button.setStyleSheet("padding: 0px;")
        self.pick_button.setToolTip(tr("Pick this face by clicking it in the 3D view (Esc cancels)"))
        self.pick_button.setAccessibleName(tr("{face}: pick in 3D", face=title))
        self.pick_button.clicked.connect(lambda *_: self.pick_requested.emit())
        row.addWidget(self.pick_button)
        layout.addLayout(row)
        second = QHBoxLayout()
        second.setSpacing(4)
        self.side = NoWheelCombo()
        self.side.setToolTip(tr("Which face of the part"))
        second.addWidget(self.side, 1)
        self.gap_label = QLabel(tr("Gap"))
        self.gap = NumberBox(-5000, 5000, 1, 1, " mm")
        self.gap.use_length_unit()
        self.gap.setToolTip(tr("Distance from the face; negative reaches into the part (a back in a groove)."))
        second.addWidget(self.gap_label)
        second.addWidget(self.gap, 1)
        layout.addLayout(second)
        self.set_gap_visible(gap)
        self.object.currentIndexChanged.connect(lambda *_: self._object_changed())
        self.part.currentIndexChanged.connect(lambda *_: self._part_changed())
        self.side.currentIndexChanged.connect(lambda *_: self.changed.emit())
        self.gap.valueChanged.connect(lambda *_: self.changed.emit())

    def set_gap_visible(self, visible: bool) -> None:
        self.gap_label.setVisible(visible)
        self.gap.setVisible(visible)

    def set_scene(self, scene: Scene) -> None:
        current = self.face()
        self.scene = scene
        self.object.blockSignals(True)
        self.object.clear()
        for name, owner in scene.owners.items():
            if not name or not scene.parts(name):
                continue
            self.object.addItem(owner.label, name)
        self.object.blockSignals(False)
        self._object_changed(emit=False)
        if current is not None:
            self.set_face(current, emit=False)

    def _object_changed(self, emit: bool = True) -> None:
        self.part.blockSignals(True)
        self.part.clear()
        name = self.object.currentData()
        if self.scene is not None and name is not None:
            for box in self.scene.parts(name):
                self.part.addItem(box.label, box.role)
        self.part.blockSignals(False)
        self._part_changed(emit)

    def _part_changed(self, emit: bool = True) -> None:
        self.side.blockSignals(True)
        previous = self.side.currentData()
        self.side.clear()
        box = self.scene.boxes.get((self.object.currentData(), self.part.currentData())) if self.scene else None
        if box is not None:
            for side in box.sides:
                self.side.addItem(side_word(self.scene, box, side), side)
            index = self.side.findData(previous)
            if index >= 0:
                self.side.setCurrentIndex(index)
        self.side.blockSignals(False)
        if emit:
            self.changed.emit()

    def face(self) -> FaceRef | None:
        name, role, side = self.object.currentData(), self.part.currentData(), self.side.currentData()
        kept = getattr(self, "_kept", None)
        if kept is not None and (name, role, side) == self._kept_lists:
            return kept             # November 2026: a turned face (or a free plane) the lists cannot show
        if not name or not role or not side:
            return None
        try:
            return FaceRef(name, role, side)
        except ValueError:
            return None

    def anchor(self) -> Anchor | None:
        face = self.face()
        return Anchor(face, self.gap.value()) if face is not None else None

    def set_face(self, face: FaceRef | None, emit: bool = True) -> None:
        self._kept = None
        if face is None:
            return
        if face.is_plane:
            self._kept = face       # kept while the lists stay as they are
            self._kept_lists = (self.object.currentData(), self.part.currentData(), self.side.currentData())
            if emit:
                self.changed.emit()
            return
        for combo in (self.object, self.part, self.side):
            combo.blockSignals(True)
        index = self.object.findData(face.object)
        if index < 0:               # an orphan's object is gone: show its text in the list
            self.object.addItem(face.object, face.object)
            index = self.object.count() - 1
        self.object.setCurrentIndex(index)
        self._object_changed(emit=False)
        index = self.part.findData(face.role)
        if index < 0:
            self.part.addItem(f"{face.role} ◌", face.role)
            index = self.part.count() - 1
        self.part.setCurrentIndex(index)
        self._part_changed(emit=False)
        index = self.side.findData(face.side)
        if index < 0:
            self.side.addItem(face.side, face.side)
            index = self.side.count() - 1
        self.side.setCurrentIndex(index)
        for combo in (self.object, self.part, self.side):
            combo.blockSignals(False)
        if face.turn is not None:   # November 2026: the lists show the face; its turn is kept with it
            self._kept = face
            self._kept_lists = (face.object, face.role, face.side)
        if emit:
            self.changed.emit()

    def set_anchor(self, anchor: Anchor | None) -> None:
        if anchor is None:
            return
        self.set_face(anchor.face, emit=False)
        self.gap.blockSignals(True)
        self.gap.setValue(anchor.gap)
        self.gap.blockSignals(False)


class SpanBox(QWidget):
    """One direction across the board: a first face, then a second face or a fixed size."""

    changed = Signal()

    def __init__(self, name: str) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        self.first = AnchorPicker(tr("First face"))
        layout.addWidget(self.first)
        self.kind = tiles("bound_end", (("face", tr("To a second face")), ("size", tr("Fixed size"))), 2,
                          compact=True)         # November 2026: by pictures (ui/choice_icons.py)
        self.kind.setToolTip(tr("The board ends at a second face (its size follows the faces) or has a size of its "
                                "own, measured from the first face."))
        layout.addWidget(self.kind)
        self.second = AnchorPicker(tr("Second face"))
        layout.addWidget(self.second)
        size_row = QHBoxLayout()
        self.size_label = QLabel(tr("Size"))
        self.size = NumberBox(1, 10000, 10, 1, " mm")
        self.size.use_length_unit()
        self.size.setValue(400)
        self.sense = NoWheelCombo()
        for key, text in SENSE_TEXTS:
            self.sense.addItem(tr(text), key)
        self.sense.setToolTip(tr("Out of the face: the board runs to the side the first face looks to; into the face: "
                                 "the other way (e.g. from the front edge of a cabinet into it)."))
        size_row.addWidget(self.size_label)
        size_row.addWidget(self.size, 1)
        size_row.addWidget(self.sense, 1)
        layout.addLayout(size_row)
        self.name = name
        for widget in (self.first, self.second):
            widget.changed.connect(self.changed.emit)
        self.kind.currentIndexChanged.connect(lambda *_: (self._kind_changed(), self.changed.emit()))
        self.size.valueChanged.connect(lambda *_: self.changed.emit())
        self.sense.currentIndexChanged.connect(lambda *_: (self._kind_changed(), self.changed.emit()))
        self._kind_changed()

    def _kind_changed(self) -> None:
        fixed = self.kind.currentData() == "size"
        self.second.setVisible(not fixed)
        for widget in (self.size_label, self.size, self.sense):
            widget.setVisible(fixed)
        self.size.setEnabled(self.sense.currentData() != "point")     # BP4: up to the point has no size

    def set_scene(self, scene: Scene) -> None:
        self.first.set_scene(scene)
        self.second.set_scene(scene)

    def set_expert(self, expert: bool) -> None:
        self.first.set_gap_visible(expert)
        self.second.set_gap_visible(expert)

    def span(self) -> Span:
        first = self.first.anchor()
        if first is None:
            raise ValueError(tr("Choose the first face of direction {name}.", name=self.name))
        if self.kind.currentData() == "size":
            return Span(first, None, self.size.value(), self.sense.currentData())
        second = self.second.anchor()
        if second is None:
            raise ValueError(tr("Choose the second face of direction {name}.", name=self.name))
        return Span(first, second)

    def set_span(self, span: Span) -> None:
        self.first.set_anchor(span.first)
        self.kind.blockSignals(True)
        self.kind.setCurrentIndex(self.kind.findData("size" if span.fixed else "face"))
        self.kind.blockSignals(False)
        if span.second is not None:
            self.second.set_anchor(span.second)
        else:
            self.size.blockSignals(True)
            self.size.setValue(span.size)
            self.size.blockSignals(False)
            self.sense.setCurrentIndex(max(self.sense.findData(span.sense), 0))
        self._kind_changed()


def _fit_choices(choice: Segmented, width: int) -> None:
    """The furniture types in one row when they fit; else in the fewest rows of their own that fit their names (each
    row as wide as its buttons: two rows of three in Turkish); else in two columns (English)."""
    buttons = choice.buttons()
    for button in buttons:
        button.setToolTip(button.text())
    hints = [button.sizeHint().width() for button in buttons]
    if sum(hints) <= width:
        return
    count = len(buttons)
    per_row = next((n for n in (-(-count // rows) for rows in range(2, count)) if n > 2
                    and all(sum(hints[i:i + n]) <= width for i in range(0, count, n))), 0)
    old = choice.layout()
    for button in buttons:
        old.removeWidget(button)
        for index in range(old.count()):        # rows of an earlier fit
            row = old.itemAt(index).layout()
            if row is not None:
                row.removeWidget(button)
    QWidget().setLayout(old)                # the old layout goes with a throw-away widget
    if per_row:
        column = QVBoxLayout(choice)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        for start in range(0, count, per_row):
            row = QHBoxLayout()
            row.setSpacing(0)
            for button in buttons[start:start + per_row]:
                row.addWidget(button, 1)
            column.addLayout(row)
        choice._layout = column
        return
    grid = QGridLayout(choice)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setSpacing(0)
    for index, button in enumerate(buttons):
        grid.addWidget(button, index // 2, index % 2)
    choice._layout = grid


class BoundController(QObject):
    def __init__(self, app: Any) -> None:
        super().__init__()
        self.app = app
        self.mode = "cabinet"
        self.selected: str | None = None
        self._loading = False
        self._loaded: BoundPart | None = None
        self.models: list[panel_models.PanelModel] = []
        choice = app.types.type_choice
        choice.addItem(tr("Bound part"), MODE)
        choice.setToolTip(choice.toolTip() + " " + tr("Bound part: a board between faces you choose (a shelf in a "
                                                      "cabinet or a niche, a partition between two walls)."))
        choice.currentIndexChanged.connect(lambda *_: self.set_mode(choice.currentData()))
        _fit_choices(choice, app.panel.minimumWidth() - 16)
        layout = app.panel.layout()
        self.page = self._build_page()
        layout.insertWidget(layout.indexOf(app.kitchen.page) + 1, self.page, 1)
        self.page.hide()
        self._fill_models()
        self._enter_create_mode()
        self.clicks = BoundClicks(self)     # stage BP2: clicking in the 3D view

    # ------------------------------------------------------------------ layout
    def _build_page(self) -> QWidget:
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(0, 0, 0, 0)
        self.part_list = QListWidget()
        self.part_list.hide()
        self.part_list.currentItemChanged.connect(self._part_clicked)
        outer.addWidget(self.part_list)
        row = QHBoxLayout()
        self.new_button = QPushButton(tr("＋ New bound part"))
        self.new_button.setToolTip(tr("Prepare the form for a new bound part"))
        self.new_button.clicked.connect(self._enter_create_mode)
        self.delete_button = QPushButton(tr("Delete"))
        self.delete_button.setObjectName("danger")
        self.delete_button.clicked.connect(lambda: self.delete_selected())
        self.rebuild_button = QPushButton(tr("↻ Update"))
        self.rebuild_button.setToolTip(tr("Solve the bound parts again from the model (after a change in FreeCAD that "
                                          "their expressions could not follow)"))
        self.rebuild_button.clicked.connect(self.rebuild)
        for button in (self.new_button, self.delete_button, self.rebuild_button):
            row.addWidget(button)
        outer.addLayout(row)
        self.state_label = QLabel("")
        self.state_label.setWordWrap(True)
        self.state_label.setObjectName("hint")
        self.state_label.hide()
        outer.addWidget(self.state_label)
        self.canvas_button = QPushButton(tr("← Back to its canvas"))
        self.canvas_button.clicked.connect(self._back_to_canvas)
        self.canvas_button.hide()
        outer.addWidget(self.canvas_button)

        form = QWidget()
        form.setObjectName("formHost")
        body = QVBoxLayout(form)
        body.setContentsMargins(0, 0, 4, 0)
        self.form_body = body               # the click box goes at its top (ui/bound_click.py)
        # November 2026: the bound part's own form, hidden while a space of a cabinet gets the cabinet's own parts.
        self.form_rest = QWidget()
        rest = QVBoxLayout(self.form_rest)
        rest.setContentsMargins(0, 0, 0, 0)
        top = QFormLayout()
        self.label_input = QLineEdit()
        self.label_input.setPlaceholderText(tr("e.g. Shelf, Partition"))
        self.label_input.setMaxLength(80)
        top.addRow(tr("Name"), self.label_input)
        self.model_choice = NoWheelCombo()
        self.model_choice.setToolTip(tr("The panel model: material, thickness, edge bands, grain. Add your own with the "
                                        "command panel_model_save or a model file."))
        top.addRow(tr("Panel model"), self.model_choice)
        self.thickness = NumberBox(panel_models.THICKNESS[0], panel_models.THICKNESS[1], 1, 1, " mm")
        top.addRow(tr("Thickness"), self.thickness)
        self.expert = QCheckBox(tr("Show all settings"))
        self.expert.setToolTip(tr("Gaps of the directions, fixed-size sense, edge bands, grain and the reference face"))
        top.addRow("", self.expert)
        rest.addLayout(top)

        self.place_section = Section(1, tr("Placing"))
        place = QVBoxLayout(self.place_section.body)
        place.setContentsMargins(6, 6, 6, 6)
        self.placing = tiles("placing", tuple((key, tr(text)) for key, text in PLACINGS), 3, compact=True)
        place.addWidget(self.placing)
        self.repeat_kind = NoWheelCombo()
        for key, text in REPEATS:
            self.repeat_kind.addItem(tr(text), key)
        place.addWidget(self.repeat_kind)
        self.start = AnchorPicker(tr("Placing face"))
        place.addWidget(self.start)
        self.align = tiles("plane_align", tuple((key, tr(text)) for key, text in ALIGN_TEXTS), 3, compact=True)
        self.align.setToolTip(tr("The placing plane is the face moved by the gap. Beyond the plane: the board lies on "
                                 "the far side of it (a shelf on a cleat); centred on it; or between the face and "
                                 "the plane."))
        place.addWidget(self.align)
        self.limit = QCheckBox(tr("Up to an end face (the copies must fit before it)"))
        place.addWidget(self.limit)
        self.end = AnchorPicker(tr("End face"))
        place.addWidget(self.end)
        counts = QFormLayout()
        self.count = QSpinBox()
        self.count.setRange(1, 50)
        self.count.setMinimumHeight(34)
        self.count_label = QLabel(tr("Copies"))
        counts.addRow(self.count_label, self.count)
        self.step = NumberBox(1, 5000, 1, 1, " mm")
        self.step.use_length_unit()
        self.step.setValue(320)
        self.step_label = QLabel(tr("Step"))
        counts.addRow(self.step_label, self.step)
        self.distances = QLineEdit()
        self.distances.setPlaceholderText("0; 320; 640")
        self.distances.setToolTip(tr("Distances from the placing plane in mm, separated by ;"))
        self.distances_label = QLabel(tr("Distances"))
        counts.addRow(self.distances_label, self.distances)
        place.addLayout(counts)
        rest.addWidget(self.place_section)

        self.a_section = Section(2, tr("Direction a"))
        a_layout = QVBoxLayout(self.a_section.body)
        a_layout.setContentsMargins(0, 0, 0, 0)
        self.span_a = SpanBox("a")
        a_layout.addWidget(self.span_a)
        rest.addWidget(self.a_section)
        self.b_section = Section(3, tr("Direction b"))
        b_layout = QVBoxLayout(self.b_section.body)
        b_layout.setContentsMargins(0, 0, 0, 0)
        self.span_b = SpanBox("b")
        b_layout.addWidget(self.span_b)
        rest.addWidget(self.b_section)
        self.shape_section = Section(4, tr("Shape of the board"))
        shape_layout = QVBoxLayout(self.shape_section.body)
        shape_layout.setContentsMargins(0, 0, 0, 0)
        self.shape = ShapeBox(self)                  # stage BP4: the outline and the corners (ui/bound_shape.py)
        self.shape.title.hide()                      # the step's header says it
        shape_layout.addWidget(self.shape)
        rest.addWidget(self.shape_section)
        self.shape.changed.connect(self._changed)
        self.joints = JointSection(self, 5)          # stage BP3: a joint rule per face (ui/bound_joints.py)
        rest.addWidget(self.joints.section)
        self.joints.changed.connect(self._changed)

        self.board_section = Section(6, tr("Edges and grain"), expanded=False)
        board = QFormLayout(self.board_section.body)
        bands = QHBoxLayout()
        self.band_rule = QCheckBox(tr("As the panel model"))
        bands.addWidget(self.band_rule)
        self.band_checks: dict[str, QCheckBox] = {}
        for face in EDGE_FACES:
            check = QCheckBox(face)
            check.setToolTip(tr("Edge band on the edge {face}", face=face))
            self.band_checks[face] = check
            bands.addWidget(check)
        board.addRow(tr("Edge bands"), bands)
        self.grain = NoWheelCombo()
        for key, text in GRAIN_TEXTS:
            self.grain.addItem(tr(text), key)
        board.addRow(tr("Grain"), self.grain)
        self.reference = NoWheelCombo()
        for key, text in REFERENCE_TEXTS:
            self.reference.addItem(tr(text), key)
        board.addRow(tr("Good face"), self.reference)
        rest.addWidget(self.board_section)
        # November 2026 (the bound part revision, stage 3): the joints in one line, and everything about faces,
        # placing modes, shapes, joint rules, edge bands and grain folded under "Advanced" (closed at first).
        body.addWidget(self.joints.line)
        self.joints.line_button.clicked.connect(self.open_joints)
        self.advanced = QPushButton(tr(ADVANCED[False]))
        self.advanced.setCheckable(True)
        self.advanced.setObjectName("link")
        self.advanced.setToolTip(tr("The board's faces and how it is placed, its shape, the joint rules, edge bands "
                                    "and grain"))
        self.advanced.toggled.connect(self._advanced_toggled)
        body.addWidget(self.advanced, 0, Qt.AlignmentFlag.AlignLeft)
        body.addWidget(self.form_rest)
        body.addStretch(1)

        scroll = QScrollArea()
        self.scroll = scroll
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(form)
        outer.addWidget(scroll, 1)
        self.preview = QLabel("")
        self.preview.setWordWrap(True)
        self.preview.setObjectName("modeBanner")
        outer.addWidget(self.preview)
        self.help_label = hint_label(tr(HELP))
        self.help_label.setObjectName("helpBox")
        self.help_box = help_area(self.help_label)
        outer.addWidget(self.help_box)
        actions = QHBoxLayout()
        self.create_button = QPushButton(tr("＋ Add bound part"))
        self.create_button.setObjectName("primary")
        self.create_button.clicked.connect(self.create_part)
        self.update_button = QPushButton(tr("✓ Apply changes"))
        self.update_button.clicked.connect(self.update_part)
        for button in (self.create_button, self.update_button):
            button.setMinimumHeight(42)
            actions.addWidget(button)
        outer.addLayout(actions)

        for widget in (self.start, self.end, self.span_a, self.span_b):
            widget.changed.connect(self._changed)
        self.placing.currentIndexChanged.connect(lambda *_: self._changed())
        self.align.currentIndexChanged.connect(lambda *_: self._changed())
        self.repeat_kind.currentIndexChanged.connect(lambda *_: self._changed())
        self.limit.toggled.connect(lambda *_: self._changed())
        self.count.valueChanged.connect(lambda *_: self._changed())
        self.step.valueChanged.connect(lambda *_: self._changed())
        self.distances.textChanged.connect(lambda *_: self._changed())
        self.thickness.valueChanged.connect(lambda *_: self._changed())
        self.label_input.textChanged.connect(lambda *_: self._changed())
        self.model_choice.currentIndexChanged.connect(lambda *_: self._model_changed())
        self.expert.toggled.connect(lambda *_: self._changed())
        self.band_rule.toggled.connect(lambda *_: self._changed())
        for check in self.band_checks.values():
            check.toggled.connect(lambda *_: self._changed())
        self.grain.currentIndexChanged.connect(lambda *_: self._changed())
        self.reference.currentIndexChanged.connect(lambda *_: self._changed())
        self.band_rule.setChecked(True)
        return page

    # ------------------------------------------------------------------ advanced
    def _advanced_toggled(self, on: bool) -> None:
        self.advanced.setText(tr(ADVANCED[bool(on)]))
        clicks = getattr(self, "clicks", None)
        if clicks is not None:
            clicks.form_changed()
        else:
            self.fold("idle")

    def open_joints(self) -> None:
        """"Change" on the joints' line: the advanced settings open at the joints."""
        self.advanced.setChecked(True)
        self.joints.section.set_expanded(True)
        self.scroll.ensureWidgetVisible(self.joints.section.header)

    def fold(self, mode: str) -> None:
        """What the page shows by the click flow's mode ("idle", "proposal", "part"): with "Advanced" closed only the
        click box, the joints' line (a proposal or a part) and the part's "Apply changes" (a part); open, everything."""
        advanced = self.advanced.isChecked()
        self.advanced.setVisible(True)
        self.form_rest.setVisible(advanced)
        self.joints.line.setVisible(mode != "idle" and not advanced)
        self.help_box.setVisible(advanced)
        self.preview.setVisible(advanced or mode == "part")
        self.create_button.setVisible(advanced)
        self.update_button.setVisible(advanced or mode == "part")

    # ------------------------------------------------------------------ mode
    def set_mode(self, mode: str) -> None:
        if mode not in ("cabinet", "room", MODE):
            return
        left = self.mode == MODE and mode != MODE
        self.mode = mode
        mine = mode == MODE
        if left:
            self.app._form_changed()        # stage BP3: the Holes tab shows the cabinet form again
        self.page.setVisible(mine)
        if mine:
            self.app.cabinet_page.setVisible(False)
            self.app.kitchen.page.setVisible(False)
            # The outputs stay where the user is (a drawer put into a gap shows in the drawing); only the room tab,
            # which never shows bound parts, gives way to the cut list.
            if self.app.tabs.currentWidget() is self.app.kitchen.tab:
                self.app.tabs.setCurrentWidget(self.app.cutlist_tab)
            self.refresh()
        self.app._controls()

    # ------------------------------------------------------------------ data
    def parts(self) -> list[dict[str, Any]]:
        return list((self.app.project or {}).get("bound", []) or []) if self.app.document else []

    def _selected_model(self) -> dict[str, Any] | None:
        return next((m for m in self.parts() if m.get("name") == self.selected), None)

    def scene(self) -> Scene:
        return scene_of(self.app.project if self.app.document else None,
                        without=[self.selected] if self.selected else [])

    def _fill_models(self) -> None:
        try:
            self.models = service.library(self.app.catalog, self.app.settings.data_dir)
        except FurnitureError:
            self.models = [panel_models.DEFAULT_MODEL]
        current = self.model_choice.currentData()
        self.model_choice.blockSignals(True)
        self.model_choice.clear()
        for model in self.models:
            self.model_choice.addItem(material_label(model.name), model.key)
        key = current or self.app.prefs.get("bound_panel_model", panel_models.DEFAULT_MODEL.key)
        index = self.model_choice.findData(key)
        self.model_choice.setCurrentIndex(index if index >= 0 else 0)
        self.model_choice.blockSignals(False)
        if not current:
            model = self._model()
            if model is not None:
                self.thickness.blockSignals(True)
                self.thickness.setValue(model.thickness)
                self.thickness.blockSignals(False)

    def _model(self) -> panel_models.PanelModel | None:
        return panel_models.find(self.models, self.model_choice.currentData() or "")

    def _model_changed(self) -> None:
        model = self._model()
        if model is not None and not self._loading:
            self.thickness.setValue(model.thickness)
        self._changed()

    # ------------------------------------------------------------------ form
    def _layout_mode(self) -> str:
        placing = self.placing.currentData()
        if placing == "repeat":
            return self.repeat_kind.currentData()
        return placing

    def spec(self) -> BoundPart:
        """The bound part the form describes (raises ValueError with the reason)."""
        mode = self._layout_mode()
        start = self.start.anchor()
        if start is None:
            raise ValueError(tr("Choose the placing face."))
        end = None
        if mode in ("spread", "step_centred") or (mode == "step" and self.limit.isChecked()):
            end = self.end.anchor()
            if end is None:
                raise ValueError(tr("Choose the end face."))
        distances = ()
        if mode == "distances":
            try:
                distances = tuple(float(bit.replace(",", ".")) for bit in self.distances.text().split(";")
                                  if bit.strip())
            except ValueError as exc:
                raise ValueError(tr("Give the distances in mm, separated by ;")) from exc
        layout = Layout(mode, start, end, self.align.currentData(), self.count.value(), self.step.value(), distances)
        model = self._model() or panel_models.DEFAULT_MODEL
        old = self._loaded
        if old is not None and old.panel.key == model.key:
            model = old.panel               # the part keeps its copy of the model
        bands = None if self.band_rule.isChecked() else tuple(f for f, c in self.band_checks.items() if c.isChecked())
        role = old.role if old is not None else "bound_1"
        return BoundPart(layout, self.span_a.span(), self.span_b.span(), role, self.label_input.text().strip(),
                         self.thickness.value(), model, bands, self.grain.currentData() or "",
                         self.reference.currentData() or "", self.joints.value(), self.shape.value())

    def _visibility(self) -> None:
        mode = self._layout_mode()
        expert = self.expert.isChecked()
        self.repeat_kind.setVisible(self.placing.currentData() == "repeat")
        self.start.title.setText(tr("Start face") if mode in ("spread", "step_centred") else tr("Placing face"))
        self.align.setVisible(mode in ("face", "step", "distances"))
        self.limit.setVisible(mode == "step")
        self.end.setVisible(mode in ("spread", "step_centred") or (mode == "step" and self.limit.isChecked()))
        for widget in (self.count_label, self.count):
            widget.setVisible(mode in ("spread", "step", "step_centred"))
        for widget in (self.step_label, self.step):
            widget.setVisible(mode in ("step", "step_centred"))
        for widget in (self.distances_label, self.distances):
            widget.setVisible(mode == "distances")
        self.end.set_gap_visible(True)
        self.span_a.set_expert(expert)
        self.span_b.set_expert(expert)
        self.board_section.setVisible(expert)
        for check in self.band_checks.values():
            check.setEnabled(not self.band_rule.isChecked())

    def _changed(self) -> None:
        if self._loading:
            return
        self._fresh = False             # the user has typed or chosen something: refreshes keep it
        mode = self._layout_mode()
        previous = getattr(self, "_last_mode", "face")
        self._last_mode = mode
        if mode != previous and self.selected is None and (previous == "face") != (mode == "face"):
            # A new shelf stands 300 mm above its face; copies start right at their start face.
            gap = self.start.gap.value()
            if mode != "face" and gap == NEW_GAP:
                self._set_gap(0.0)
            elif mode == "face" and gap == 0:
                self._set_gap(NEW_GAP)
        self._visibility()
        self._preview()
        self.controls()
        clicks = getattr(self, "clicks", None)
        if clicks is not None:
            clicks.form_changed()           # stage BP2: the click box and the 3D marks follow the form

    def _solution(self):
        spec = self.spec()
        model = self._selected_model()
        memory = Memory.from_json(model.get("memory")) if model else Memory()
        previous = service.spec_of(model) if model else None
        new = True if previous is None else {f.text() for _, f in spec.references()} - {
            f.text() for _, f in previous.references()}
        return solve(self.scene(), spec, self.selected or "", memory, "", new)

    def _set_gap(self, value: float) -> None:
        self.start.gap.blockSignals(True)
        self.start.gap.setValue(value)
        self.start.gap.blockSignals(False)

    def _preview(self) -> None:
        try:
            solution = self._solution()
        except ValueError as exc:
            self.preview.setText(str(exc))
            self._error = str(exc)
            self.joints.show(None)
            self.shape.show(None)
            return
        self.joints.show(solution)                   # stage BP3: what every face would get
        self.shape.show(solution, self.scene())      # stage BP4: the outline, the corners at an angle
        self._error = "" if solution.ok else (solution.problems[0] if solution.problems else "")
        text = service.summary(solution)
        if solution.ok and solution.warnings:
            text += "\n⚠ " + solution.warnings[0]
        self.preview.setText(text if solution.ok else "⚠ " + text)
        self.place_section.set_summary(solution.labels.get("start", ""))
        self.a_section.set_summary(f"{solution.size('a'):g} mm" if solution.ok and solution.copies else "")
        self.b_section.set_summary(f"{solution.size('b'):g} mm" if solution.ok and solution.copies else "")

    def _scene_changed(self) -> None:
        scene = self.scene()
        for widget in (self.start, self.end):
            widget.set_scene(scene)
        self.span_a.set_scene(scene)
        self.span_b.set_scene(scene)

    def _defaults(self) -> None:
        """A new part starts as a shelf of the first cabinet: on its bottom, between its sides, to its back."""
        scene = self.start.scene
        if scene is None:
            return
        cabinet = next((o.name for o in scene.owners.values() if o.kind == "cabinet"), None)
        if cabinet is None:
            return
        for end in (self.span_a.first, self.span_a.second, self.span_b.first, self.span_b.second):
            end.gap.setValue(0.0)           # December 2026: not the gaps of the part shown before
        roles = {box.role for box in scene.parts(cabinet)}
        if {"bottom", "left", "right"} <= roles:
            self.start.set_face(FaceRef(cabinet, "bottom", "+z"), emit=False)
            self.end.set_face(FaceRef(cabinet, "top" if "top" in roles else "bottom", "-z"), emit=False)
            self.span_a.first.set_face(FaceRef(cabinet, "left", "+x"), emit=False)
            self.span_a.second.set_face(FaceRef(cabinet, "right", "-x"), emit=False)
            self.span_b.first.set_face(FaceRef(cabinet, "left", "-y"), emit=False)
            if "back" in roles:
                self.span_b.second.set_face(FaceRef(cabinet, "back", "-y"), emit=False)

    def form_is_dirty(self) -> bool:
        if self._loaded is None:
            return False
        try:
            spec = self.spec()
        except ValueError:
            return True
        return spec != self._loaded

    def board_panel(self) -> tuple[panel_models.PanelModel, float]:
        """November 2026: the panel model and thickness a new board starts with: the last board made (not a back), else
        the workshop's default — never the model of the part shown before (a back's MDF 8 mm)."""
        key, thickness = getattr(self, "last_board", None) or (
            self.app.prefs.get("bound_panel_model", panel_models.DEFAULT_MODEL.key), None)
        model = panel_models.find(self.models, key) or panel_models.find(self.models, panel_models.DEFAULT_MODEL.key) \
            or self._model() or panel_models.DEFAULT_MODEL
        return model, thickness if thickness is not None else model.thickness

    def use_board_panel(self) -> None:
        """The form's panel model and thickness back to ``board_panel`` (a new board after a part was shown)."""
        model, thickness = self.board_panel()
        index = self.model_choice.findData(model.key)
        if index < 0:
            return
        for widget in (self.model_choice, self.thickness):
            widget.blockSignals(True)
        self.model_choice.setCurrentIndex(index)
        self.thickness.setValue(thickness)
        for widget in (self.model_choice, self.thickness):
            widget.blockSignals(False)
        self.part_panel = False

    def _enter_create_mode(self) -> None:
        if self.selected is not None or getattr(self, "part_panel", False):
            self.use_board_panel()
        self.selected = None
        self._loaded = None
        self._loading = True
        try:
            self._scene_changed()
            self.label_input.clear()
            self.joints.reset()
            self.shape.reset()
            self._defaults()
            self.start.gap.setValue(NEW_GAP if self._layout_mode() == "face" else 0.0)
        finally:
            self._loading = False
        self._refresh_list()
        self._changed()
        self._fresh = True

    def show_proposal(self, spec: BoundPart, keep: bool = False) -> None:
        """Stage BP2: the form filled with a board found by clicking; ``keep``: for the part being edited (Apply
        changes it), otherwise a new part (Add makes it)."""
        if not keep:
            self.selected, self._loaded = None, None
            self._refresh_list()
        self._load_selected(spec)

    def _load_selected(self, proposal: BoundPart | None = None) -> None:
        model = self._selected_model() if proposal is None else {"label": proposal.label}
        if model is None or "error" in model:
            self._loaded = None
            return
        spec = service.spec_of(model) if proposal is None else proposal
        self._loading = True
        try:
            self._scene_changed()
            self.label_input.setText(model.get("label", spec.label))
            index = self.model_choice.findData(spec.panel.key)
            if index < 0:
                self.model_choice.addItem(material_label(spec.panel.name), spec.panel.key)
                self.models.append(spec.panel)
                index = self.model_choice.count() - 1
            self.model_choice.setCurrentIndex(index)
            self.thickness.setValue(spec.thickness)
            layout = spec.layout
            placing = "repeat" if layout.mode in ("step", "step_centred", "distances") else layout.mode
            self.placing.setCurrentIndex(self.placing.findData(placing))
            if placing == "repeat":
                self.repeat_kind.setCurrentIndex(self.repeat_kind.findData(layout.mode))
            self.start.set_anchor(layout.start)
            self.limit.setChecked(layout.mode == "step" and layout.end is not None)
            if layout.end is not None:
                self.end.set_anchor(layout.end)
            self.align.setCurrentIndex(self.align.findData(layout.align))
            self.count.setValue(layout.count)
            if layout.step:
                self.step.setValue(layout.step)
            self.distances.setText("; ".join(f"{v:g}" for v in layout.distances))
            self.span_a.set_span(spec.a)
            self.span_b.set_span(spec.b)
            self.band_rule.setChecked(spec.bands is None)
            for face, check in self.band_checks.items():
                check.setChecked(bool(spec.bands) and face in spec.bands)
            self.grain.setCurrentIndex(max(self.grain.findData(spec.grain), 0))
            self.reference.setCurrentIndex(max(self.reference.findData(spec.reference), 0))
            self.joints.set_value(spec.joints)
            self.shape.set_value(spec.corners)
        finally:
            self._loading = False
        if proposal is not None:
            self._last_mode = self._layout_mode()   # a loaded placing keeps its gap
            self._changed()
            return
        self.part_panel = True              # the form shows this part's panel model (not a new board's)
        try:
            self._loaded = self.spec()
        except ValueError:
            self._loaded = spec
        self._changed()

    def _refresh_list(self) -> None:
        self.part_list.blockSignals(True)
        self.part_list.clear()
        for model in self.parts():
            mark = STATE_MARKS.get(model.get("state", "ok"), "⚠ ")
            if not mark and model.get("overlaps"):
                mark = OVERLAP_MARK          # November 2026: it stands inside another board
            if "error" in model:
                text = f"⚠ {model.get('label', model['name'])}"
            else:
                text = f"{mark}{model.get('label', model['name'])}  ·  {service.model_summary(model)}"
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, model["name"])
            item.setToolTip(service.state_text(model) if "error" not in model else model["error"])
            self.part_list.addItem(item)
            if model["name"] == self.selected:
                self.part_list.setCurrentItem(item)
        self.part_list.setVisible(self.part_list.count() > 0)
        if self.part_list.count():
            # As tall as its rows (at most six): one bound part does not take the room of six.
            rows = min(self.part_list.count(), 6)
            self.part_list.setFixedHeight(rows * self.part_list.sizeHintForRow(0) + 2 * self.part_list.frameWidth()
                                          + 2)
        self.part_list.blockSignals(False)
        model = self._selected_model()
        lines = []
        if model is not None and model.get("canvas"):
            lines.append(tr("Part of a canvas: change its place and size on the canvas (Canvas page); its material, "
                            "edge bands, grain, holes and joints here."))
        self.canvas_button.setVisible(model is not None and bool(model.get("canvas")))
        if model is not None:
            lines += [f"◌ {line}" for line in model.get("orphans", [])]
            lines += [f"⚠ {line}" for line in model.get("problems", [])]
            lines += [f"⚠ {line}" for line in model.get("warnings", [])[:3]]
            if model.get("stale"):
                lines.append(tr("The model differs from the faces (changed in FreeCAD): press ↻ Update."))
        self.state_label.setText("\n".join(lines))
        self.state_label.setVisible(bool(lines))

    def _part_clicked(self, current: QListWidgetItem | None, _previous: Any = None) -> None:
        if current is None:
            return
        name = current.data(Qt.ItemDataRole.UserRole)
        if name == self.selected:
            return
        if self.form_is_dirty():
            self.app._message(tr("Apply or undo the form changes first, then pick another bound part."), False)
            self._refresh_list()
            return
        self.selected = name
        self._refresh_list()
        self._load_selected()

    def _back_to_canvas(self) -> None:
        """The canvas a board belongs to, on its own page (the same selection rules there)."""
        model = self._selected_model() or {}
        canvas = getattr(self.app, "canvas", None)
        if canvas is None or not model.get("canvas"):
            return
        canvas.selected = model["canvas"]
        choice = self.app.types.type_choice
        choice.setCurrentIndex(choice.findData("canvas"))

    def select_part(self, name: str) -> bool:
        """A board clicked in 3D (or the tree) selects its bound part."""
        if self.app._busy or not any(m.get("name") == name for m in self.parts()):
            return False
        if self.mode != MODE:
            self.app.types.type_choice.setCurrentIndex(self.app.types.type_choice.findData(MODE))
        if name != self.selected and not self.form_is_dirty():
            self.selected = name
            self._refresh_list()
            self._load_selected()
        return True

    # ------------------------------------------------------------------ commands
    def _payload(self, **values: Any) -> dict[str, Any]:
        return {**self.app._context(), "bound": self.selected, **values}

    def _refused_overlap(self) -> bool:
        """November 2026: a board standing inside another one is never made (the click box offers ⇲ Fit)."""
        clicks = getattr(self, "clicks", None)
        try:
            text = clicks._overlap(self.spec()) if clicks is not None else ""
        except ValueError:
            return False
        if text:
            self.app._message(text, False)
            clicks._say(text, False)
        return bool(text)

    def unique_label(self, label: str | None) -> str | None:
        """A new part's name, numbered when another part has it already ("Raf", "Raf 2", "Raf 3")."""
        if not label:
            return label
        taken = {m.get("label", "") for m in self.parts() if m.get("name") != self.selected}
        if label not in taken:
            return label
        number = 2
        while f"{label} {number}" in taken:
            number += 1
        return f"{label} {number}"

    def create_part(self) -> None:
        try:
            spec = self.spec()
        except ValueError as exc:
            self.app._message(str(exc), False)
            return
        if self._refused_overlap():
            return
        from mobilya.domain.bound import backs
        if not backs.back_type(spec):
            self.last_board = (spec.panel.key, spec.thickness)      # the next new board starts on it
        label = self.unique_label(self.label_input.text().strip() or None)
        if label and label != spec.label:
            spec = replace(spec, label=label)
        self.app._dispatch("bound_create", self._payload(spec=spec.to_json(), label=label))

    def update_part(self) -> bool:
        if not self.selected:
            return False
        try:
            spec = self.spec()
        except ValueError as exc:
            self.app._message(str(exc), False)
            return False
        if self._refused_overlap():
            return False
        label = self.label_input.text().strip() or None
        return bool(self.app._dispatch("bound_update", self._payload(spec=spec.to_json(), label=label)))

    def delete_selected(self, confirm: bool = True) -> None:
        model = self._selected_model()
        if model is None:
            return
        if confirm and not ask(self.app._dialog_parent(), tr("Delete bound part"),
                               tr("Delete '{name}'? Bound parts standing on it keep their size. Edit ▸ Undo brings it "
                                  "back.", name=model.get("label", model["name"])), danger=True):
            return
        self.app._dispatch("bound_delete", self._payload())

    def rebuild(self) -> None:
        self.app._dispatch("bound_rebuild", self._payload())

    def on_result(self, result: dict[str, Any]) -> None:
        kind = result.get("kind")
        made = result.get("bound") or ""
        if kind == "bound_create" and self.mode == MODE and self.app.hosts(made):
            # Made in a cabinet: a part of it now; the panel goes back to the cabinet (once this change is over),
            # showing the new board.
            self.selected = None
            QTimer.singleShot(0, lambda: self.app.show_hosted_board(made) and self.app._message(
                tr("Added to the cabinet: it is one of its parts now (its lists, drawing and CNC files). To add "
                   "another board, choose Bound part again."), True))
            return
        if kind in ("bound_create", "bound_update"):
            self.selected = result.get("bound") or self.selected
        elif kind == "bound_delete":
            self.selected = None
        if self.selected and self._selected_model() is None:
            self.selected = None
        self._refresh_list()
        if kind in KINDS or kind in ("open", "select", "new_project"):
            if self.selected:
                self._load_selected()
            else:
                self._enter_create_mode()

    def refresh(self) -> None:
        if self.page.isVisible() or self.mode == MODE:
            if self.selected and not self.form_is_dirty():
                self._refresh_list()
                self._load_selected()
            else:
                fresh = getattr(self, "_fresh", False)
                self._loading = True
                try:
                    self._scene_changed()
                    if self.selected is None and (fresh or self.start.face() is None):
                        self._defaults()
                finally:
                    self._loading = False
                self._refresh_list()
                self._changed()
                self._fresh = fresh

    def face_jobs(self, canvas: str | None = None) -> list:
        """The CNC outline jobs of the project's bound parts (the Holes tab's CNC export); with ``canvas`` only that
        canvas's boards."""
        models = [m for m in self.parts() if "error" not in m]
        return service.face_jobs(models, self.app.project_code(), canvas) if models else []

    def controls(self) -> None:
        app = self.app
        ready = app.cad is not None and not app._busy and app.document is not None
        error = getattr(self, "_error", "")
        self.create_button.setEnabled(ready and not error)
        self.update_button.setEnabled(ready and not error and self.selected is not None)
        self.delete_button.setEnabled(ready and self.selected is not None)
        self.rebuild_button.setEnabled(ready and bool(self.parts()))
        self.rebuild_button.setVisible(any(m.get("stale") or m.get("state") == "error" for m in self.parts()))
        self.new_button.setEnabled(not app._busy)
        if self.mode == MODE:
            for button in (app.create_button, app.update_button, app.duplicate_button, app.delete_button):
                button.setEnabled(False)


__all__ = ["AnchorPicker", "BoundController", "SpanBox", "success_texts"]
