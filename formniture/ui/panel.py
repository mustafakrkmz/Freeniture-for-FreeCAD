"""Formniture's panel: the door being designed, the catalogue, the frame and its shape, the passes of the tools.

It looks and works like Freeniture's panel (its style, its number fields with − and +, its numbered steps) and never
changes the model itself: ``apply_requested(text, everywhere)``, ``remove_requested()``, ``back_requested()`` and
``loose_requested(text, size)`` are answered by the workbench (``workbench.py``) through Freeniture's command layer, so
every change is one Undo step. ``preview_changed(machining)`` asks for the 3D preview (debounced). Under the passes
the cutters the design needs are matched with Freeniture's machine profile (the tool table its CNC programs use); the
missing ones can be added to it with one click.

November 2026: "Groove spacing" stands over the passes whenever the design has grooves (every grooves pass at once);
a line pass can be repeated inwards and/or outwards (frames one inside the other); "+ Own pattern" adds a motif pass:
a drawing of the workshop's own, taken from a DXF or from a sketch drawn in FreeCAD's Sketcher (selected in the 3D view
or the tree), placed by parameters (fitted, stretched or at its own size, a margin, copies). Qt only.
"""
from dataclasses import replace
from pathlib import Path
from typing import Any

from mobilya.i18n import tr
from mobilya.ui.app import STYLE
from mobilya.ui.choice_icons import tiles
from mobilya.ui.fields import NoWheelCombo, NumberBox, NumberField, Section, Segmented, ask, hint_label, tell
from mobilya.ui.qt import (
    QCheckBox, QFormLayout, QGridLayout, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListView, QListWidget, QListWidgetItem,
    QPushButton, QScrollArea, QSize, QTimer, Qt, QVBoxLayout, QWidget, Signal,
)
from formniture.domain import catalog, words
from formniture.domain.build import build
from formniture.domain.design import CORNER_STYLES, SHAPES, Design, Pass, check
from formniture.domain.tools import describe as tool_words, parse as tool_of
from formniture.services import library
from formniture.services.session import LOOSE_SIZE, Target
from .drawing import DesignView, thumbnail

TOOL_CODES = ("V90", "V60", "V120", "V90x25", "E6", "E8", "E10", "E12", "E16", "E20", "B6", "B12", "B24")
PREVIEW_DELAY = 450                 # ms after the last change before the 3D preview is made again
THUMB = 76


def _number_box(low: float, high: float, step: float, suffix: str = " mm", decimals: int = 1) -> NumberBox:
    box = NumberBox(low, high, step, decimals, suffix)
    box.use_length_unit()
    return box


class FormniturePanel(QWidget):
    apply_requested = Signal(str, bool)        # the design's text ("" none), on every front of the cabinet
    remove_requested = Signal()
    back_requested = Signal()
    loose_requested = Signal(str, object)      # text, (width, height, thickness)
    preview_changed = Signal(object)           # the machining to show in 3D (None: nothing)

    def __init__(self, data_dir: Path | None = None) -> None:
        super().__init__()
        self.setObjectName("mobilyaRoot")
        self.setStyleSheet(STYLE)
        self.data_dir = data_dir
        if data_dir is not None:            # November 2026: the workshop's own patterns
            try:
                library.install_motifs(data_dir)
            except Exception:  # noqa: BLE001 - a broken file: the patterns stay unknown, named as such
                pass
        self.prefs_source: Any = None        # the workbench gives Freeniture's own preferences (one machine profile)
        self.profile_saver: Any = None       # ... and how a changed machine profile is kept (Freeniture's own)
        self.target = Target()
        self.design: Design = catalog.blank()
        self.machining: Any = None
        self.reason = ""
        self._origin = ""
        self._loading = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(lambda: self.preview_changed.emit(self.machining))
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(scroll)
        host = QWidget()
        host.setObjectName("formHost")
        scroll.setWidget(host)
        layout = QVBoxLayout(host)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(7)
        self.back_button = QPushButton(tr("← Back to Freeniture"))
        self.back_button.setMinimumHeight(30)
        self.back_button.setToolTip(tr("Leave the design as it was and go back to the cabinet in Freeniture"))
        self.back_button.clicked.connect(self.back_requested.emit)
        layout.addWidget(self.back_button)
        title = QLabel("Formniture")
        title.setObjectName("title")
        layout.addWidget(title)
        self.heading = hint_label("")
        layout.addWidget(self.heading)
        self.view = DesignView()
        layout.addWidget(self.view)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.sections: dict[str, Section] = {}
        layout.addWidget(self._catalogue_section())
        layout.addWidget(self._shape_section())
        layout.addWidget(self._passes_section())
        layout.addWidget(self._door_section())
        layout.addWidget(self._actions())
        layout.addStretch(1)
        self.set_target(Target())

    # ------------------------------------------------------------------ building
    def _section(self, key: str, number: int, title: str, expanded: bool = True) -> tuple[Section, QVBoxLayout]:
        section = Section(number, title, expanded)
        body = QVBoxLayout(section.body)
        body.setContentsMargins(8, 8, 8, 8)
        body.setSpacing(6)
        self.sections[key] = section
        return section, body

    def _catalogue_section(self) -> Section:
        section, body = self._section("catalogue", 1, tr("Catalogue"))
        self.catalogue = QListWidget()
        self.catalogue.setViewMode(QListView.ViewMode.IconMode)
        self.catalogue.setIconSize(QSize(THUMB, THUMB))
        self.catalogue.setGridSize(QSize(THUMB + 26, THUMB + 34))
        self.catalogue.setResizeMode(QListView.ResizeMode.Adjust)
        self.catalogue.setMovement(QListView.Movement.Static)
        self.catalogue.setWordWrap(True)
        self.catalogue.setMinimumHeight(2 * (THUMB + 36))
        self.catalogue.itemClicked.connect(self._picked)
        body.addWidget(self.catalogue)
        body.addWidget(hint_label(tr("Click a design to start from it; every value below can then be changed.")))
        row = QHBoxLayout()
        self.save_button = QPushButton(tr("Keep as my design…"))
        self.save_button.clicked.connect(self.save_design)
        self.delete_button = QPushButton(tr("Delete my design"))
        self.delete_button.setObjectName("danger")
        self.delete_button.clicked.connect(self.delete_design)
        row.addWidget(self.save_button)
        row.addWidget(self.delete_button)
        body.addLayout(row)
        return section

    def _shape_section(self) -> Section:
        section, body = self._section("shape", 2, tr("Frame and shape"))
        form = QFormLayout()
        form.setSpacing(6)
        body.addLayout(form)
        self.fields: dict[str, Any] = {}

        def number(key: str, label: str, low: float, high: float, step: float, tip: str) -> None:
            box = _number_box(low, high, step)
            box.setToolTip(tip)
            box.valueChanged.connect(lambda *_: self._changed())
            self.fields[key] = box
            form.addRow(label, NumberField(box))

        number("frame", tr("Frame (sides)"), 0, 1000, 5, tr("From the door's side edges to the design line"))
        number("frame_top", tr("Frame (top)"), 0, 1000, 5, tr("From the top edge to the design line (at the top of "
                                                              "an arch)"))
        number("frame_bottom", tr("Frame (bottom)"), 0, 1000, 5, tr("From the bottom edge to the design line"))
        for prefix, label in (("", tr("shape|Top")), ("bottom_", tr("shape|Bottom"))):
            # November 2026: by pictures (mobilya/ui/choice_icons.py), as Freeniture's choices
            shape = tiles("door_shape_bottom" if prefix else "door_shape",
                          tuple((key, words.shape_name(key)) for key in SHAPES), 4, compact=True)
            shape.currentIndexChanged.connect(lambda *_: self._changed())
            self.fields[prefix + "shape"] = shape
            form.addRow(label, shape)
            number(prefix + "rise", tr("Rise"), 0, 1000, 5, tr("How high the arch climbs in the middle (an inverse "
                                                              "arch: how far it dips into the panel)"))
            number(prefix + "shoulder", tr("Shoulder"), 0, 500, 5, tr("The radius of a cathedral's shoulders"))
        # December 2026: the flat corners rounded, coved, chamfered or stepped, ``corner`` their size
        corners = tiles("corner_style", tuple((key, words.corner_name(key)) for key in CORNER_STYLES), 4,
                        compact=True)
        corners.currentIndexChanged.connect(lambda *_: self._changed())
        self.fields["corner_style"] = corners
        form.addRow(tr("Corners"), corners)
        number("corner", tr("Corner size"), 0, 300, 5, tr("The radius of the flat corners of the design line, or how "
                                                          "far in along each side they are chamfered or stepped"))
        self.edge_kind = tiles("edge_profile", (("", tr("No edge profile")), *((kind, words.edge_name(kind)) for kind in (
            "chamfer", "roundover", "cove"))), 4, compact=True)
        self.edge_kind.currentIndexChanged.connect(lambda *_: self._changed())
        self.edge_size = _number_box(1, 20, 1)
        self.edge_size.setValue(3)
        self.edge_size.valueChanged.connect(lambda *_: self._changed())
        # November 2026: the profiles as tiles over the whole width (a narrow dock), their size under them
        form.addRow(QLabel(tr("Front edges")))
        form.addRow(self.edge_kind)
        form.addRow(tr("Profile size"), NumberField(self.edge_size))
        self.shape_form = form
        return section

    def _passes_section(self) -> Section:
        section, body = self._section("passes", 3, tr("Passes of the tools"))
        self.pass_list = QListWidget()
        self.pass_list.setMinimumHeight(70)
        self.pass_list.setMaximumHeight(118)
        self.pass_list.currentRowChanged.connect(self._pass_selected)
        body.addWidget(self.pass_list)
        quick = QHBoxLayout()               # November 2026: the spacing of every grooves pass, always in sight
        quick.setSpacing(6)
        self.spacing_label = QLabel(tr("Groove spacing"))
        self.spacing_label.setStyleSheet("font-weight: 600;")
        quick.addWidget(self.spacing_label)
        self.spacing = _number_box(5, 1000, 5)
        self.spacing.setToolTip(tr("The distance between two grooves, for every grooves pass of the design"))
        self.spacing.valueChanged.connect(lambda *_: self._spacing_changed())
        self.spacing_field = NumberField(self.spacing)
        quick.addWidget(self.spacing_field, 1)
        self.quick = QWidget()
        self.quick.setLayout(quick)
        body.addWidget(self.quick)
        self.cutters = hint_label("")
        self.cutters.setTextFormat(Qt.TextFormat.PlainText)
        self.cutters.setToolTip(tr("The cutters of the design in the tool table of Freeniture's machine profile "
                                   "(Machine profile…). The CNC programs leave out a pass whose cutter is missing."))
        body.addWidget(self.cutters)
        self.add_cutters_button = QPushButton(tr("Add the missing cutters to the machine"))
        self.add_cutters_button.setToolTip(tr("Adds them to the machine profile's tool table with starting values: "
                                              "check their numbers, speeds and feeds there"))
        self.add_cutters_button.clicked.connect(self.add_missing_cutters)
        self.add_cutters_button.hide()
        body.addWidget(self.add_cutters_button)
        self.manager_button = QPushButton(tr("Cutter Manager…"))
        self.manager_button.setToolTip(tr("Every cutter of the machine with its picture; profile cutters from a DXF"))
        self.manager_button.clicked.connect(self.open_cutter_manager)
        body.addWidget(self.manager_button)
        adds = QGridLayout()
        adds.setSpacing(4)
        for index, (kind, label, tip) in enumerate((
                ("line", tr("+ Line"), tr("A tool along a line: a V groove, a bead, a slot")),
                ("pocket", tr("+ Pocket"), tr("The inside of a line lowered (the panel)")),
                ("grooves", tr("+ Grooves"), tr("Straight grooves side by side (lambri)")),
                ("cutout", tr("+ Opening"), tr("The inside of a line cut out (glass)")),
                ("motif", tr("+ Own pattern"), tr("A drawing of your own (from a DXF or a FreeCAD sketch) the tool "
                                                  "follows, placed inside the line")))):
            button = QPushButton(label)
            button.setObjectName("tool")
            button.setToolTip(tip)
            button.clicked.connect(lambda _=False, k=kind: self.add_pass(k))
            adds.addWidget(button, index // 2, index % 2)
        body.addLayout(adds)
        moves = QHBoxLayout()
        moves.setSpacing(4)
        self.up_button = QPushButton("▲")
        self.up_button.setToolTip(tr("Earlier"))
        self.up_button.clicked.connect(lambda: self.move_pass(-1))
        self.down_button = QPushButton("▼")
        self.down_button.setToolTip(tr("Later"))
        self.down_button.clicked.connect(lambda: self.move_pass(1))
        self.remove_pass_button = QPushButton(tr("Remove"))
        self.remove_pass_button.setToolTip(tr("Remove the pass"))
        self.remove_pass_button.setObjectName("danger")
        self.remove_pass_button.clicked.connect(self.remove_pass)
        moves.addWidget(self.up_button)
        moves.addWidget(self.down_button)
        moves.addStretch(1)
        moves.addWidget(self.remove_pass_button)
        body.addLayout(moves)
        self.pass_editor = QWidget()
        form = QFormLayout(self.pass_editor)
        form.setContentsMargins(0, 4, 0, 0)
        form.setSpacing(6)
        self.tool = NoWheelCombo()
        self.tool.setEditable(True)
        self.fill_tools()
        self.tool.setToolTip(tr("E6: end mill 6 mm · B12: ball nose 12 mm · V90: V cutter 90° (V90x25: 25 mm across) · "
                                "a profile cutter by its name; the machine's cutters first"))
        self.tool.lineEdit().editingFinished.connect(self._pass_changed)
        self.tool.activated.connect(lambda *_: self._pass_changed())
        form.addRow(tr("Tool"), self.tool)
        self.tool_words = hint_label("")
        form.addRow("", self.tool_words)
        from mobilya.ui.cutter_preview import CutterPreview
        self.tool_preview = CutterPreview(compact=True)
        self.tool_preview.setToolTip(tr("The cutter and the cut it makes at the pass's depth"))
        form.addRow("", self.tool_preview)
        self.pass_fields: dict[str, Any] = {}

        def number(key: str, label: str, low: float, high: float, step: float, tip: str) -> None:
            box = _number_box(low, high, step)
            box.setToolTip(tip)
            box.valueChanged.connect(lambda *_: self._pass_changed())
            self.pass_fields[key] = box
            form.addRow(label, NumberField(box))

        number("depth", tr("Depth"), 0.5, 60, 0.5, tr("How deep the tool's tip goes into the face"))
        number("offset", tr("From the design line"), -500, 500, 1, tr("+ inwards, − outwards"))
        self.face = Segmented()
        self.face.addItem(tr("face|Front"), "A")
        self.face.addItem(tr("face|Back"), "B")
        self.face.currentIndexChanged.connect(lambda *_: self._pass_changed())
        form.addRow(tr("Face"), self.face)
        self.sharp = QCheckBox(tr("Square corners"))
        self.sharp.setToolTip(tr("The V cutter is lifted out of every corner, so the corners come out square"))
        self.sharp.toggled.connect(lambda *_: self._pass_changed())
        form.addRow("", self.sharp)
        self.direction = tiles("groove_dir", (("v", tr("Vertical")), ("h", tr("Across"))), 2, compact=True)
        self.direction.currentIndexChanged.connect(lambda *_: self._pass_changed())
        form.addRow(tr("Grooves"), self.direction)
        number("pitch", tr("Pitch"), 5, 1000, 5, tr("The distance between two grooves"))
        count = NumberBox(0, 100, 1, 0, "")
        count.setToolTip(tr("0: as many as the pitch gives"))
        count.valueChanged.connect(lambda *_: self._pass_changed())
        self.pass_fields["count"] = count
        form.addRow(tr("How many"), NumberField(count))
        self.through = QCheckBox(tr("Off the door's edges"))
        self.through.setToolTip(tr("The grooves run through the frame and off the door's edges (lambri)"))
        self.through.toggled.connect(lambda *_: self._pass_changed())
        form.addRow("", self.through)
        # November 2026: a line repeated inwards and/or outwards (frames one inside the other).
        repeat = NumberBox(1, 30, 1, 0, "")
        repeat.setToolTip(tr("How many lines: 1 = this line alone"))
        repeat.valueChanged.connect(lambda *_: self._pass_changed())
        self.pass_fields["repeat"] = repeat
        form.addRow(tr("Repeat"), NumberField(repeat))
        number("step", tr("Step"), -500, 500, 1, tr("The distance between the lines: + inwards, − outwards"))
        self.both = QCheckBox(tr("Inwards and outwards"))
        self.both.setToolTip(tr("The copies on both sides of the line"))
        self.both.toggled.connect(lambda *_: self._pass_changed())
        form.addRow("", self.both)
        # November 2026: the workshop's own pattern.
        self.pattern = NoWheelCombo()
        self.pattern.setToolTip(tr("Your own patterns: take one from a DXF or from a sketch"))
        self.pattern.activated.connect(lambda *_: self._pass_changed())
        form.addRow(tr("Pattern"), self.pattern)
        takes = QHBoxLayout()
        takes.setSpacing(4)
        self.from_dxf_button = QPushButton(tr("From DXF…"))
        self.from_dxf_button.setToolTip(tr("A drawing in millimetres (lines, arcs, circles, polylines) saved as DXF"))
        self.from_dxf_button.clicked.connect(lambda: self.take_pattern_from_dxf())
        self.from_sketch_button = QPushButton(tr("From the sketch"))
        self.from_sketch_button.setToolTip(tr("Draw the pattern in FreeCAD's Sketcher, select the sketch (3D view or "
                                              "tree), then press this"))
        self.from_sketch_button.clicked.connect(lambda: self.take_pattern_from_selection())
        self.delete_pattern_button = QPushButton("✕")
        self.delete_pattern_button.setFixedWidth(30)
        self.delete_pattern_button.setToolTip(tr("Remove this pattern from your patterns (designs naming it stop)"))
        self.delete_pattern_button.clicked.connect(lambda: self.delete_pattern())
        takes.addWidget(self.from_dxf_button, 1)
        takes.addWidget(self.from_sketch_button, 1)
        takes.addWidget(self.delete_pattern_button)
        self.pattern_takes = QWidget()
        self.pattern_takes.setLayout(takes)
        form.addRow("", self.pattern_takes)
        self.fit = tiles("motif_fit", (("contain", tr("Fit: as large as the panel allows, its shape kept")),
                                       ("stretch", tr("Stretch: filling the panel")), ("fixed", tr("Own size: as drawn"))),
                         3, compact=True)
        self.fit.setToolTip(tr("Fit: as large as the panel allows, its shape kept · Stretch: filling the panel · Own "
                               "size: as drawn"))
        self.fit.currentIndexChanged.connect(lambda *_: self._pass_changed())
        form.addRow(tr("Size"), self.fit)
        number("margin", tr("Margin"), 0, 500, 1, tr("The pattern stays this far inside its line"))
        copies = NumberBox(1, 20, 1, 0, "")
        copies.setToolTip(tr("How many times the pattern is placed"))
        copies.valueChanged.connect(lambda *_: self._pass_changed())
        self.pass_fields["copies"] = copies
        form.addRow(tr("Copies"), NumberField(copies))
        number("gap", tr("Gap"), 0, 1000, 5, tr("The distance between the copies"))
        self.motif_dir = tiles("motif_dir", (("v", tr("Above each other")), ("h", tr("Side by side"))), 2, compact=True)
        self.motif_dir.currentIndexChanged.connect(lambda *_: self._pass_changed())
        form.addRow(tr("Copies stand"), self.motif_dir)
        self.pass_form = form
        self.fill_patterns()
        body.addWidget(self.pass_editor)
        return section

    def _door_section(self) -> Section:
        section, body = self._section("door", 4, tr("Loose door"), expanded=True)
        body.addWidget(hint_label(tr("A door of its own, not on a Freeniture cabinet: its size here, then add it to the "
                                     "document.")))
        form = QFormLayout()
        self.size_fields = []
        for label, value, low, high in ((tr("Width"), LOOSE_SIZE[0], 50, 3000), (tr("Height"), LOOSE_SIZE[1], 50, 3000),
                                        (tr("Thickness"), LOOSE_SIZE[2], 6, 60)):
            box = _number_box(low, high, 10 if high > 100 else 1)
            box.setValue(value)
            box.valueChanged.connect(lambda *_: self._size_changed())
            self.size_fields.append(box)
            form.addRow(label, NumberField(box))
        body.addLayout(form)
        self.loose_button = QPushButton(tr("Add the door to the document"))
        self.loose_button.setObjectName("primary")
        self.loose_button.clicked.connect(lambda: self.loose_requested.emit(self.text(), self.size()))
        body.addWidget(self.loose_button)
        return section

    def _actions(self) -> QWidget:
        box = QWidget()
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(6)
        self.apply_button = QPushButton(tr("Apply to this front"))
        self.apply_button.setObjectName("apply")
        self.apply_button.setMinimumHeight(36)
        self.apply_button.clicked.connect(lambda: self.apply_requested.emit(self.text(), False))
        layout.addWidget(self.apply_button)
        self.all_button = QPushButton(tr("Apply to every front of the cabinet"))
        self.all_button.setToolTip(tr("Every door and drawer front of this cabinet the design fits; one Undo step"))
        self.all_button.clicked.connect(lambda: self.apply_requested.emit(self.text(), True))
        layout.addWidget(self.all_button)
        self.remove_button = QPushButton(tr("Take the design off this front"))
        self.remove_button.setObjectName("danger")
        self.remove_button.clicked.connect(self.remove_requested.emit)
        layout.addWidget(self.remove_button)
        return box

    # ------------------------------------------------------------------ state
    def size(self) -> tuple[float, float, float]:
        if self.target.linked:
            return tuple(self.target.size)
        return tuple(box.value() for box in self.size_fields)

    def text(self) -> str:
        """The design as it goes on the front ("" while it does not fit); a named design changed here loses its name
        (it is no longer the catalogue's or the workshop's design of that name)."""
        if self.machining is None:
            return ""
        design = self.design
        if design.name and replace(design, name="").text() != self._origin:
            design = replace(design, name="")
        return design.text()

    def set_target(self, target: Target) -> None:
        """Edit this front (or a loose door): its own design, or a new one."""
        self.fill_tools()                    # the machine's cutters (the workbench gives its profile)
        self.target = target
        self.heading.setText(target.heading())
        linked = target.linked
        self.back_button.setVisible(linked)
        self.apply_button.setVisible(linked)
        self.all_button.setVisible(linked and bool(target.others))
        self.remove_button.setVisible(linked and bool(target.text))
        self.sections["door"].setVisible(not linked)
        if not linked:
            for box, value in zip(self.size_fields, target.size):
                box.blockSignals(True)
                box.setValue(value)
                box.blockSignals(False)
            self.loose_button.setText(tr("Update the door") if target.loose else tr("Add the door to the document"))
        design = None
        if target.text:
            try:
                from formniture.domain.design import parse
                design = parse(target.text)
            except ValueError as exc:
                self.status.setText(str(exc))
        self.load(design or catalog.shipped()["V Shaker"])
        self.fill_catalogue()

    def load(self, design: Design) -> None:
        """Show a design in every field."""
        self.design = design
        self._origin = replace(design, name="").text()
        self._loading = True
        try:
            f = self.fields
            for key in ("frame", "corner"):
                f[key].setValue(getattr(design, key))
            f["frame_top"].setValue(design.top_frame)
            f["frame_bottom"].setValue(design.bottom_frame)
            f["shape"].setCurrentIndex(f["shape"].findData(design.top))
            f["rise"].setValue(design.rise)
            f["shoulder"].setValue(design.shoulder)
            f["bottom_shape"].setCurrentIndex(f["bottom_shape"].findData(design.bottom))
            f["bottom_rise"].setValue(design.bottom_rise)
            f["bottom_shoulder"].setValue(design.bottom_shoulder)
            f["corner_style"].setCurrentIndex(f["corner_style"].findData(design.corner_style))
            profile = design.edge_profile()
            self.edge_kind.setCurrentIndex(self.edge_kind.findData(profile[0] if profile else ""))
            if profile:
                self.edge_size.setValue(profile[1])
            self._fill_passes(0 if design.passes else -1)
        finally:
            self._loading = False
        self._shape_rows()
        self.refresh()

    def _shape_rows(self) -> None:
        from mobilya.ui.fields import set_row_visible
        f = self.fields
        for prefix in ("", "bottom_"):
            shape = f[prefix + "shape"].currentData()
            set_row_visible(self.shape_form, f[prefix + "rise"].parentWidget(), shape != "flat")
            set_row_visible(self.shape_form, f[prefix + "shoulder"].parentWidget(), shape == "cathedral")
        self.edge_size.setEnabled(bool(self.edge_kind.currentData()))

    def _read(self) -> Design:
        f = self.fields
        frame = round(f["frame"].value(), 2)
        top, bottom = round(f["frame_top"].value(), 2), round(f["frame_bottom"].value(), 2)
        old = self.design

        def own(value: float, kept: float | None) -> float | None:
            """The top or the bottom frame follows the sides until it is given a value of its own."""
            if abs(value - frame) < 1e-9 or (kept is None and abs(value - old.frame) < 1e-9):
                return None
            return value
        kind = self.edge_kind.currentData()
        return replace(self.design, frame=frame, frame_top=own(top, old.frame_top),
                       frame_bottom=own(bottom, old.frame_bottom),
                       top=f["shape"].currentData(), rise=round(f["rise"].value(), 2),
                       shoulder=round(f["shoulder"].value(), 2), bottom=f["bottom_shape"].currentData(),
                       bottom_rise=round(f["bottom_rise"].value(), 2),
                       bottom_shoulder=round(f["bottom_shoulder"].value(), 2), corner=round(f["corner"].value(), 2),
                       corner_style=f["corner_style"].currentData() or "round",
                       edge=f"{kind}:{self.edge_size.value():g}" if kind else "")

    def _changed(self) -> None:
        if self._loading:
            return
        self._shape_rows()
        candidate = self._read()
        if candidate.top != "flat" and candidate.rise <= 0:
            candidate = replace(candidate, rise=80.0)
        if candidate.top == "cathedral" and not 0 < candidate.shoulder < candidate.rise:
            candidate = replace(candidate, shoulder=round(candidate.rise / 3, 1))
        if candidate.bottom != "flat" and candidate.bottom_rise <= 0:
            candidate = replace(candidate, bottom_rise=60.0)
        if candidate.corner_style != "round" and not candidate.corner:
            candidate = replace(candidate, corner=20.0)
        if candidate.bottom == "cathedral" and not 0 < candidate.bottom_shoulder < candidate.bottom_rise:
            candidate = replace(candidate, bottom_shoulder=round(candidate.bottom_rise / 3, 1))
        self._take(candidate)

    def _take(self, candidate: Design) -> None:
        try:
            check(candidate)
        except ValueError as exc:
            self._show_reason(str(exc))
            return
        if candidate != self.design:
            self.design = candidate
            if self._needs_reload(candidate):
                origin = self._origin           # the fields shown again: still the same design being changed
                self.load(candidate)
                self._origin = origin
                self.refresh()
            else:
                self.refresh()

    def _needs_reload(self, candidate: Design) -> bool:
        f = self.fields
        return (candidate.top_frame != round(f["frame_top"].value(), 2)
                or candidate.bottom_frame != round(f["frame_bottom"].value(), 2)
                or candidate.rise != round(f["rise"].value(), 2) or candidate.shoulder != round(f["shoulder"].value(), 2)
                or candidate.bottom_rise != round(f["bottom_rise"].value(), 2)
                or candidate.bottom_shoulder != round(f["bottom_shoulder"].value(), 2)
                or candidate.corner != round(f["corner"].value(), 2))

    def _show_reason(self, reason: str) -> None:
        self.reason = reason
        self.status.setObjectName("error")
        self.status.setText(reason)
        self.status.setStyleSheet("")
        self.apply_button.setEnabled(False)
        self.all_button.setEnabled(False)
        self.loose_button.setEnabled(False)

    def refresh(self) -> None:
        """Build the design on the door: the picture, the status line, the buttons, the 3D preview."""
        try:
            self.machining = build(self.design, *self.size())
            self.reason = ""
        except ValueError as exc:
            self.machining = None
            self.reason = str(exc)
        self.view.show_machining(self.machining, self.reason)
        ok = self.machining is not None
        self.status.setObjectName("hint" if ok else "error")
        self.status.setText(words.summary(self.design) if ok else self.reason)
        self.status.setStyleSheet("")           # the object name's colour again
        self.apply_button.setEnabled(ok)
        self.all_button.setEnabled(ok)
        self.loose_button.setEnabled(ok)
        selected = self.catalogue.currentItem()
        self.delete_button.setEnabled(selected is not None and bool(selected.data(Qt.ItemDataRole.UserRole + 1)))
        self.show_cutters()
        self.show_spacing()
        if ok and self.machining.notes:
            self.status.setText(self.status.text() + " · " + " ".join(self.machining.notes))
        self._timer.start(PREVIEW_DELAY)

    # ------------------------------------------------------------------ the cutters on the machine
    def _prefs(self):
        if self.prefs_source is not None:
            return self.prefs_source()
        if self.data_dir is None:
            return None
        from mobilya.services.preferences import Preferences
        return Preferences(self.data_dir)

    def machine_profile(self):
        from mobilya.services.machining import DEFAULT_PROFILE
        from mobilya.ui.machine_dialog import load_profile
        prefs = self._prefs()
        return load_profile(prefs) if prefs is not None else DEFAULT_PROFILE

    def _cuts(self) -> list:
        from mobilya.domain.formniture_link import face_cuts
        if self.machining is None:
            return []
        return list(face_cuts(self.machining, "Y-")) + list(face_cuts(self.machining, "Y+"))

    def show_cutters(self) -> None:
        """One line per cutter of the design: the machine's tool that runs it, or that the machine has none."""
        from mobilya.services.design_cnc import cutter, needed
        cuts = self._cuts()
        if not cuts:
            self.cutters.setText("")
            self.cutters.hide()
            self.add_cutters_button.hide()
            return
        profile = self.machine_profile()
        lines, missing = [], 0
        for code, depth in needed(cuts):
            kinds = {c.kind for c in cuts if c.tool == code}
            tool = cutter(profile, code, depth, kinds <= {"pocket", "cutout", "floor"})
            if tool is None:
                missing += 1
                lines.append("⚠ " + tr("{cutter}: not in the machine's tool table", cutter=tool_words(tool_of(code))))
            elif tool.shape != code and tool.kind == "endmill":
                lines.append("✓ " + tr("{cutter}: {tool} runs its wall", cutter=code, tool=tool.label))
            else:
                lines.append("✓ " + tr("{cutter}: {tool}", cutter=code, tool=tool.label))
        self.cutters.setText(tr("Cutters on the machine:") + "\n" + "\n".join(lines))
        self.cutters.show()
        self.add_cutters_button.setVisible(missing > 0)

    def add_missing_cutters(self) -> bool:
        """The design's missing cutters into the machine profile's tool table (starting values, the next numbers)."""
        from mobilya.services.design_cnc import missing
        from mobilya.services.machining import Tool
        from mobilya.errors import FurnitureError
        prefs = self._prefs()
        codes = missing(self._cuts(), self.machine_profile())
        if prefs is None or not codes:
            return False
        profile = self.machine_profile()
        number = max([t.number for t in profile.tools] + [d.number for d in profile.horizontal], default=0)
        added = []
        for code in codes:
            shape = tool_of(code)
            number += 1
            if shape.kind == "V":
                tool = Tool(number, "vbit", shape.diameter, 18000, 4000.0, 1000.0, 6.0, shape.angle)
            elif shape.kind == "B":
                tool = Tool(number, "ballnose", shape.diameter, 18000, 3000.0, 800.0, min(4.0, shape.radius))
            else:
                tool = Tool(number, "endmill", shape.diameter, 18000, 3000.0, 600.0, min(6.0, shape.diameter))
            added.append(tool)
        try:
            changed = replace(profile, tools=profile.tools + tuple(added)).check()
        except FurnitureError as exc:
            tell(self, "Formniture", str(exc))
            return False
        self.save_profile(changed)
        self.cutters.setText(self.cutters.text() + "\n" + tr(
            "Added to the machine profile: {tools}. Check their speeds and feeds in Freeniture's machine profile "
            "before the first cut.", tools=", ".join(t.label for t in added)))
        return True

    def _size_changed(self) -> None:
        if not self.target.linked:
            self.target = replace(self.target, size=self.size())
            self.heading.setText(self.target.heading())
            self.refresh()
            self.fill_catalogue()

    # ------------------------------------------------------------------ catalogue
    def fill_catalogue(self) -> None:
        self.catalogue.clear()
        size = self.size()
        for key, shown, design, own in library.every(self.data_dir):
            try:
                machining = build(design, *size)
                note = words.summary(design)
            except ValueError as exc:
                try:
                    machining = build(design, *LOOSE_SIZE)
                except ValueError:
                    machining = None
                note = tr("Does not fit this door: {reason}", reason=str(exc))
            item = QListWidgetItem(shown)
            if machining is not None:
                item.setIcon(thumbnail(machining, THUMB))
            item.setToolTip(note)
            item.setData(Qt.ItemDataRole.UserRole, design.text())
            item.setData(Qt.ItemDataRole.UserRole + 1, own)
            item.setData(Qt.ItemDataRole.UserRole + 2, key)
            self.catalogue.addItem(item)

    def _picked(self, item: QListWidgetItem) -> None:
        from formniture.domain.design import parse
        self.load(parse(item.data(Qt.ItemDataRole.UserRole)))

    def save_design(self) -> bool:
        if self.data_dir is None:
            return False
        name, ok = QInputDialog.getText(self, tr("Keep as my design"), tr("Name of the design:"),
                                        QLineEdit.EchoMode.Normal, self.design.name if self.design.name not in
                                        catalog.SHIPPED else "")
        if not ok:
            return False
        try:
            saved = library.save(self.data_dir, name, self.design)
        except ValueError as exc:
            if "already" not in str(exc) and tr("There is already an own design named {name}.",
                                                 name=" ".join(name.split())) != str(exc):
                tell(self, tr("Keep as my design"), str(exc))
                return False
            if not ask(self, tr("Keep as my design"), tr("Replace your design {name}?", name=" ".join(name.split()))):
                return False
            saved = library.save(self.data_dir, name, self.design, replace_existing=True)
        self.design = replace(self.design, name=saved)
        self._origin = replace(self.design, name="").text()
        self.fill_catalogue()
        self.refresh()
        return True

    def delete_design(self) -> bool:
        item = self.catalogue.currentItem()
        if item is None or not item.data(Qt.ItemDataRole.UserRole + 1) or self.data_dir is None:
            return False
        name = item.data(Qt.ItemDataRole.UserRole + 2)
        if not ask(self, tr("Delete my design"), tr("Delete your design {name}? Fronts that use it keep it.",
                                                     name=name), danger=True):
            return False
        library.delete(self.data_dir, name)
        self.fill_catalogue()
        return True

    # ------------------------------------------------------------------ passes
    def _fill_passes(self, select: int) -> None:
        self.pass_list.blockSignals(True)
        self.pass_list.clear()
        for number, p in enumerate(self.design.passes, 1):
            self.pass_list.addItem(f"{number}. {words.describe_pass(p)}")
        self.pass_list.blockSignals(False)
        if 0 <= select < self.pass_list.count():
            self.pass_list.setCurrentRow(select)
        self._pass_selected(self.pass_list.currentRow())

    def _pass_selected(self, row: int) -> None:
        has = 0 <= row < len(self.design.passes)
        self.pass_editor.setVisible(has)
        self.remove_pass_button.setEnabled(has)
        self.up_button.setEnabled(has and row > 0)
        self.down_button.setEnabled(has and row < len(self.design.passes) - 1)
        if not has:
            return
        p = self.design.passes[row]
        loading, self._loading = self._loading, True
        try:
            self.tool.setEditText(p.tool)
            self.tool_words.setText(tool_words(tool_of(p.tool)))
            self.show_tool(p)
            self.pass_fields["depth"].setValue(p.depth)
            self.pass_fields["offset"].setValue(p.offset)
            self.face.setCurrentIndex(self.face.findData(p.face))
            self.sharp.setChecked(p.sharp)
            self.direction.setCurrentIndex(self.direction.findData(p.dir))
            self.pass_fields["pitch"].setValue(p.pitch)
            self.pass_fields["count"].setValue(p.count)
            self.through.setChecked(p.through)
            self.pass_fields["repeat"].setValue(p.repeat)
            self.pass_fields["step"].setValue(p.step or 10.0)
            self.both.setChecked(p.both)
            if p.kind == "motif":
                self.fill_patterns(p.pattern)
            self.fit.setCurrentIndex(max(0, self.fit.findData(p.fit)))
            self.pass_fields["margin"].setValue(p.margin)
            self.pass_fields["copies"].setValue(p.copies)
            self.pass_fields["gap"].setValue(p.gap)
            self.motif_dir.setCurrentIndex(max(0, self.motif_dir.findData(p.dir)))
        finally:
            self._loading = loading
        self._pass_rows(p)

    def _pass_rows(self, p: Pass) -> None:
        from mobilya.ui.fields import set_row_visible
        grooves = p.kind == "grooves"
        set_row_visible(self.pass_form, self.pass_fields["depth"].parentWidget(), p.kind != "cutout")
        set_row_visible(self.pass_form, self.sharp, p.kind == "line" and tool_of(p.tool).kind == "V")
        for widget in (self.direction, self.pass_fields["pitch"].parentWidget(),
                       self.pass_fields["count"].parentWidget(), self.through):
            set_row_visible(self.pass_form, widget, grooves)
        self.pass_fields["pitch"].setEnabled(not p.count)
        line = p.kind == "line"
        set_row_visible(self.pass_form, self.pass_fields["repeat"].parentWidget(), line)
        for widget in (self.pass_fields["step"].parentWidget(), self.both):
            set_row_visible(self.pass_form, widget, line and p.repeat > 1)
        motif = p.kind == "motif"
        for widget in (self.pattern, self.pattern_takes, self.fit, self.pass_fields["margin"].parentWidget(),
                       self.pass_fields["copies"].parentWidget()):
            set_row_visible(self.pass_form, widget, motif)
        for widget in (self.pass_fields["gap"].parentWidget(), self.motif_dir):
            set_row_visible(self.pass_form, widget, motif and p.copies > 1)

    def _pass_changed(self) -> None:
        row = self.pass_list.currentRow()
        if self._loading or not 0 <= row < len(self.design.passes):
            return
        old = self.design.passes[row]
        try:
            code = tool_of(self.tool_code()).code
        except ValueError as exc:
            self._show_reason(str(exc))
            return
        sharp = self.sharp.isChecked() and old.kind == "line" and tool_of(code).kind == "V"
        grooves = old.kind == "grooves"
        line, motif = old.kind == "line", old.kind == "motif"
        repeat = int(self.pass_fields["repeat"].value()) if line else 1
        copies = int(self.pass_fields["copies"].value()) if motif else 1
        direction = self.direction.currentData() if grooves else self.motif_dir.currentData() \
            if motif and copies > 1 else "v"
        changed = replace(old, tool=code, depth=round(self.pass_fields["depth"].value(), 2),
                          offset=round(self.pass_fields["offset"].value(), 2), face=self.face.currentData(),
                          sharp=sharp, dir=direction,
                          pitch=round(self.pass_fields["pitch"].value(), 2) if grooves else 100.0,
                          count=int(self.pass_fields["count"].value()) if grooves else 0,
                          through=self.through.isChecked() if grooves else False,
                          repeat=repeat, step=round(self.pass_fields["step"].value(), 2) if repeat > 1 else 0.0,
                          both=self.both.isChecked() if repeat > 1 else False,
                          pattern=(self.pattern.currentData() or old.pattern) if motif else "",
                          fit=self.fit.currentData() if motif else "contain",
                          margin=round(self.pass_fields["margin"].value(), 2) if motif else 0.0,
                          copies=copies, gap=round(self.pass_fields["gap"].value(), 2) if motif and copies > 1
                          else 0.0)
        if changed.kind == "cutout" and tool_of(code).kind != "E":
            self._show_reason(tr("A cut-out is cut with an end mill."))
            return
        passes = list(self.design.passes)
        passes[row] = changed
        try:
            candidate = replace(self.design, passes=tuple(passes))
            check(candidate)
        except ValueError as exc:
            self._show_reason(str(exc))
            return
        self.design = candidate
        self.pass_list.item(row).setText(f"{row + 1}. {words.describe_pass(changed)}")
        self.tool_words.setText(tool_words(tool_of(code)))
        self._pass_rows(changed)
        self.show_tool(changed)
        self.refresh()

    # ------------------------------------------------------------------ the cutters of the passes
    def fill_tools(self) -> None:
        """The tool list: the machine's cutters Formniture can use first (code — the machine's tool), then the
        library's profile cutters, then the usual codes the machine does not have."""
        from formniture.domain.tools import named
        profile = self.machine_profile()
        current = self.tool.currentText()
        self.tool.blockSignals(True)
        try:
            self.tool.clear()
            seen = set()
            for tool in profile.tools:
                code = tool.shape
                if not code or code.casefold() in seen:
                    continue
                seen.add(code.casefold())
                self.tool.addItem(f"{code}  —  {tool.label}", code)
                self.tool.setItemData(self.tool.count() - 1, tool_words(tool_of(code)), Qt.ItemDataRole.ToolTipRole)
            for cutter in named():
                if cutter.name.casefold() not in seen:
                    seen.add(cutter.name.casefold())
                    self.tool.addItem(f"{cutter.name}  —  {tr('not in the machine')}", cutter.name)
            for code in TOOL_CODES:
                if code.casefold() not in seen:
                    self.tool.addItem(f"{code}  —  {tr('not in the machine')}", code)
                    self.tool.setItemData(self.tool.count() - 1, tool_words(tool_of(code)),
                                          Qt.ItemDataRole.ToolTipRole)
            self.tool.setEditText(current)
        finally:
            self.tool.blockSignals(False)

    def tool_code(self) -> str:
        """The code of the chosen or typed tool."""
        text = self.tool.currentText().strip()
        index = self.tool.findText(text)
        if index >= 0 and self.tool.itemData(index):
            return str(self.tool.itemData(index))
        return text.split("  —  ")[0].strip()

    def show_tool(self, p: Pass | None) -> None:
        """The pass's cutter in the preview: the machine's own when it has one."""
        from mobilya.services.cutters import library_tool
        from mobilya.services.design_cnc import cutter
        if p is None:
            self.tool_preview.set_tool(None)
            return
        try:
            shape = tool_of(p.tool)
        except ValueError:
            self.tool_preview.set_tool(None)
            return
        depth = p.depth if p.kind != "cutout" else self.size()[2]
        machine = cutter(self.machine_profile(), p.tool, depth, p.kind in ("pocket", "cutout"))
        self.tool_preview.set_tool(machine if machine is not None and machine.kind != "endmill" or
                                   (machine is not None and abs(machine.diameter - shape.diameter) < 0.05)
                                   else library_tool(shape), depth)

    def save_profile(self, profile) -> None:
        """Keep a changed machine profile (Freeniture's own when the workbench gave it) and use its cutters."""
        from mobilya.services.cutters import register
        if self.profile_saver is not None:
            self.profile_saver(profile)
        else:
            prefs = self._prefs()
            if prefs is not None:
                prefs.set("machine_profile", profile.to_json())
            register(profile)
        self.fill_tools()
        self.show_cutters()

    def open_cutter_manager(self) -> bool:
        from mobilya.ui.tool_manager import edit_cutters
        changed = edit_cutters(self.machine_profile(), self)
        if changed is None:
            return False
        self.save_profile(changed)
        self.refresh()
        return True

    def add_pass(self, kind: str) -> None:
        if kind == "motif" and not self.pattern.count():
            if not self.take_pattern_from_dxf():
                return
        start = {"line": Pass("line", "V90", 4.0, sharp=True), "pocket": Pass("pocket", "E12", 4.0),
                 "grooves": Pass("grooves", "V90", 3.0, pitch=80.0), "cutout": Pass("cutout", "E10"),
                 "motif": Pass("motif", "V60", 3.0, pattern=self.pattern.currentData() or "", margin=20.0)}[kind]
        if len(self.design.passes) >= 12:
            self._show_reason(tr("A design has at most {count} passes.", count=12))
            return
        self.design = replace(self.design, passes=self.design.passes + (start,))
        self._fill_passes(len(self.design.passes) - 1)
        self.refresh()

    # ------------------------------------------------------------------ groove spacing (November 2026)
    def show_spacing(self) -> None:
        """"Groove spacing" over the passes while the design has grooves; their pitch."""
        grooves = [p for p in self.design.passes if p.kind == "grooves"]
        self.quick.setVisible(bool(grooves))
        if grooves:
            self.spacing.blockSignals(True)
            self.spacing.setValue(grooves[0].pitch)
            self.spacing.blockSignals(False)

    def _spacing_changed(self) -> None:
        if self._loading:
            return
        pitch = round(self.spacing.value(), 2)
        passes = tuple(replace(p, pitch=pitch, count=0) if p.kind == "grooves" else p for p in self.design.passes)
        if passes == self.design.passes:
            return
        row = self.pass_list.currentRow()
        self.design = replace(self.design, passes=passes)
        self._fill_passes(row)
        self.refresh()

    # ------------------------------------------------------------------ own patterns (November 2026)
    def fill_patterns(self, chosen: str = "") -> None:
        from formniture.domain import motifs
        current = chosen or self.pattern.currentData() or ""
        self.pattern.blockSignals(True)
        self.pattern.clear()
        for motif in motifs.known():
            self.pattern.addItem(f"{motif.name}  ({motif.width:g} × {motif.height:g} mm)", motif.name)
        if current and self.pattern.findData(current) < 0:
            self.pattern.addItem(tr("{name} (not in your patterns)", name=current), current)
        self.pattern.setCurrentIndex(max(0, self.pattern.findData(current)))
        self.pattern.blockSignals(False)

    def _keep_pattern(self, motif, warnings: list) -> bool:
        if self.data_dir is None:
            self._show_reason(tr("Your patterns are kept in Freeniture's data folder, which is not known here."))
            return False
        from formniture.domain import motifs
        replace_it = False
        if motif.name.casefold() in {m.name.casefold() for m in motifs.known()}:
            if not getattr(self, "_quiet_names", False) and not ask(
                    self, tr("Own pattern"), tr("A pattern {name} exists. Replace it?", name=motif.name)):
                return False
            replace_it = True
        try:
            library.save_motif(self.data_dir, motif, replace_it)
        except ValueError as exc:
            self._show_reason(str(exc))
            return False
        self.fill_patterns(motif.name)
        note = tr("Pattern {name} kept: {width} × {height} mm, {count} lines.", name=motif.name,
                  width=f"{motif.width:g}", height=f"{motif.height:g}", count=len(motif.paths))
        if warnings:
            note += " " + " ".join(warnings)
        self.status.setObjectName("hint")
        self.status.setText(note)
        self._pass_changed()
        return True

    def take_pattern_from_dxf(self, path: str = "") -> bool:
        """A pattern from a DXF file (asked when not given), kept under its file's name (asked)."""
        from formniture.services.motif_dxf import read_motif
        if not path:
            from mobilya.ui.qt import QFileDialog
            path, _ = QFileDialog.getOpenFileName(self, tr("Own pattern from a DXF"), "", "DXF (*.dxf)")
            if not path:
                return False
        name, ok = QInputDialog.getText(self, tr("Own pattern"), tr("Name of the pattern"), text=Path(path).stem) \
            if not getattr(self, "_quiet_names", False) else (Path(path).stem, True)
        if not ok:
            return False
        try:
            motif, warnings = read_motif(Path(path), name)
        except ValueError as exc:
            self._show_reason(str(exc))
            return False
        return self._keep_pattern(motif, warnings)

    def take_pattern_from_selection(self) -> bool:
        """A pattern from the sketch selected in FreeCAD (drawn in the Sketcher), kept under its label."""
        try:
            import FreeCADGui
        except ImportError:
            self._show_reason(tr("Select a sketch in FreeCAD first."))
            return False
        chosen = FreeCADGui.Selection.getSelection()
        if not chosen:
            self._show_reason(tr("Select a sketch in FreeCAD first (draw the pattern in the Sketcher)."))
            return False
        obj = chosen[0]
        from formniture.cad.motif_store import from_shape
        name, ok = QInputDialog.getText(self, tr("Own pattern"), tr("Name of the pattern"), text=obj.Label) \
            if not getattr(self, "_quiet_names", False) else (obj.Label, True)
        if not ok:
            return False
        try:
            motif = from_shape(obj, name)
        except ValueError as exc:
            self._show_reason(str(exc))
            return False
        return self._keep_pattern(motif, [])

    def delete_pattern(self) -> bool:
        name = self.pattern.currentData()
        if not name or self.data_dir is None:
            return False
        if not getattr(self, "_quiet_names", False) and not ask(
                self, tr("Own pattern"), tr("Remove the pattern {name}? Designs naming it stop.", name=name)):
            return False
        try:
            library.delete_motif(self.data_dir, name)
        except ValueError as exc:
            self._show_reason(str(exc))
            return False
        self.fill_patterns()
        self.refresh()
        return True

    def remove_pass(self) -> None:
        row = self.pass_list.currentRow()
        if not 0 <= row < len(self.design.passes):
            return
        passes = list(self.design.passes)
        del passes[row]
        self.design = replace(self.design, passes=tuple(passes))
        self._fill_passes(min(row, len(passes) - 1))
        self.refresh()

    def move_pass(self, step: int) -> None:
        row = self.pass_list.currentRow()
        other = row + step
        if not (0 <= row < len(self.design.passes) and 0 <= other < len(self.design.passes)):
            return
        passes = list(self.design.passes)
        passes[row], passes[other] = passes[other], passes[row]
        self.design = replace(self.design, passes=tuple(passes))
        self._fill_passes(other)
        self.refresh()


__all__ = ["FormniturePanel", "TOOL_CODES"]
