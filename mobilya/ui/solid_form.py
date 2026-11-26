"""Guided form for solid-wood furniture: numbered steps, plain-language help, no error traps.

The same widgets as the cabinet form (big −/+ fields, segmented choices, one open step at a
time). Options appear only when they apply to the chosen type, and choices that cannot be built
together are taken away instead of reported: tapered legs have no stretchers, a lower shelf rests
on rails all round, buttons need aprons thick enough for their groove, and so on.
"""
from dataclasses import fields as dataclass_fields, replace
from typing import Any

from mobilya import i18n
from mobilya.domain.solid.chair import MAX_RAILS
from mobilya.domain.solid.joints import (
    JOINT_KINDS, MIN_WALL, TENON_STYLE_NAMES, TENON_STYLES, THROUGH_STYLE_NAMES, THROUGH_STYLES, joint_name,
    tenon_thickness,
)
from mobilya.domain.solid.model import (
    AVAILABLE_KINDS, BACK_STYLE_NAMES, KINDS, LEG_SHAPES, MIN_BUTTON_RAIL, MIN_FIGURE8_RAIL, MIN_LEG_SPAN, SHELF_KINDS, STRETCHER_TYPES, TOP_FIXINGS,
    SolidFurniture, fixing_name, leg_shape_name, stretcher_name,
)
from mobilya.domain.solid.presets import default_for, presets_for
from mobilya.i18n import tr
from mobilya.ui.choice_icons import tiles
from mobilya.ui.fields import (
    NoWheelCombo, NumberBox, NumberField, Section, Segmented, hint_label, row_label, set_row_visible,
)
from mobilya.ui.qt import QCheckBox, QEvent, QFormLayout, QLabel, QLineEdit, QObject, QPushButton, Qt, QVBoxLayout, \
    QWidget, Signal

SPEC_FIELDS = {f.name for f in dataclass_fields(SolidFurniture)}
DEFAULT_SHELF_HEIGHT = 150
DEFAULT_ARM_RISE = 220          # arms this far above the seat when they are switched on
FRAME_KINDS = ("table", "coffee_table", "bench")

# key: (label, minimum, maximum, step, decimals, unit)
NUMBERS = {
    "length": ("Length", 300, 4000, 10, 1, "mm"),
    "width": ("Width", 200, 1500, 10, 1, "mm"),
    "height": ("Height to the top surface", 150, 1200, 10, 1, "mm"),
    "seat_height": ("Seat height", 300, 700, 10, 1, "mm"),
    "back_angle": ("Back angle", 0, 20, 1, 0, "°"),
    "top_thickness": ("Top thickness", 10, 80, 1, 1, "mm"),
    "plank_width": ("Widest plank", 40, 400, 10, 1, "mm"),
    "end_overhang": ("Overhang at the ends", 0, 400, 5, 1, "mm"),
    "overhang": ("Overhang at the front and back", 0, 300, 5, 1, "mm"),
    "leg_size": ("Leg size (square)", 20, 200, 1, 1, "mm"),
    "foot_size": ("Foot size at the floor", 15, 200, 1, 1, "mm"),
    "back_leg_depth": ("Back leg depth", 25, 120, 1, 1, "mm"),
    "apron_height": ("Apron height", 30, 300, 5, 1, "mm"),
    "rail_thickness": ("Apron thickness", 10, 60, 1, 1, "mm"),
    "apron_setback": ("Apron set back from the leg face", 0, 50, 1, 1, "mm"),
    "stretcher_elevation": ("Stretchers above the floor", 20, 600, 10, 1, "mm"),
    "stretcher_height": ("Stretcher height", 20, 150, 5, 1, "mm"),
    "stretcher_thickness": ("Stretcher thickness", 10, 60, 1, 1, "mm"),
    "shelf_height": ("Shelf height (top of the slats)", 60, 600, 10, 1, "mm"),
    "slat_width": ("Shelf slat width", 30, 200, 5, 1, "mm"),
    "slat_thickness": ("Shelf slat thickness", 10, 40, 1, 1, "mm"),
    "tenon_length": ("Tenon length", 10, 60, 1, 0, "mm"),
    "back_count": ("Number of slats", 1, 9, 1, 0, "pcs"),
    "back_slat_width": ("Slat width", 20, 150, 5, 1, "mm"),
    "back_slat_thickness": ("Slat thickness", 6, 30, 1, 1, "mm"),
    "back_rail_height": ("Back rail height", 30, 150, 5, 1, "mm"),
    "post_width": ("Post width", 60, 400, 5, 1, "mm"),
    "arm_height": ("Arm height (top of the arms)", 450, 1050, 10, 1, "mm"),
    "splay_x": ("Legs lean out at the ends", 0, 10, 1, 1, "°"),
    "splay_y": ("Legs lean out at the front and back", 0, 10, 1, 1, "°"),
    "arm_width": ("Arm width", 40, 150, 5, 1, "mm"),
    "arm_thickness": ("Arm thickness", 20, 50, 1, 1, "mm"),
    "arm_overhang": ("Arms past the front legs", 0, 150, 5, 1, "mm"),
    "foot_height": ("Foot height", 40, 200, 5, 1, "mm"),
}
# Labels that change with the type of piece.
KIND_LABELS = {
    "chair": {"length": "Overall width", "width": "Overall depth at the seat", "height": "Overall height",
              "top_thickness": "Seat thickness", "end_overhang": "Seat overhang at the sides",
              "overhang": "Seat overhang at the front", "leg_size": "Leg size (front legs, square)",
              "apron_height": "Seat rail height", "rail_thickness": "Rail thickness",
              "apron_setback": "Rails set back from the leg face"},
    "bench": {"height": "Seat height", "top_thickness": "Seat thickness"},
    "trestle": {"leg_size": "Post thickness", "apron_height": "Bearer height (under the top)",
                "end_overhang": "Top beyond the posts at the ends",
                "overhang": "Top beyond the feet at the front and back", "stretcher_elevation": "Stretcher above the floor"},
}
# Step titles that change for chairs (index of the step: title).
SECTION_TITLES = {"frame": {2: "Legs", 3: "Aprons and stretchers", 4: "solid|Top"},
                  "chair": {2: "Legs", 3: "Seat rails and stretchers", 4: "Seat and back"},
                  "trestle": {2: "Trestles: posts, feet, bearers", 3: "Middle stretcher", 4: "solid|Top"}}
POSITIONS = {"x": "From the left (X)", "y": "Out from the wall (Y)", "z": "Height above the floor (Z)"}
KIND_TEXTS = {"table": "Dining or work table", "coffee_table": "Coffee table", "bench": "Bench", "chair": "Chair",
              "trestle": "Trestle table"}

HELP = {
    "kind": "What you are making. Each type starts from a sensible template; every size can be changed.",
    "preset": "Ready-made pieces of this type. Pick one: the values fill the form at once. The FreeCAD model only "
              "changes when you add the piece or apply the changes.",
    "label": "The name of the piece. It appears with this name in the stock list and the reports.",
    "length": "Size of the top from left to right, overhang included.",
    "width": "Size of the top from front to back, overhang included.",
    "height": "From the floor to the top surface (dining tables usually 740–760 mm, coffee tables 400–450 mm, "
              "benches 450 mm).",
    "seat_height": "From the floor to the top of the seat (dining chairs usually 450 mm).",
    "back_angle": "How far the back leans back from upright. 8–12° is comfortable for a dining chair.",
    "top_thickness": "Thickness of the finished top after planing (usually 25–35 mm).",
    "plank_width": "The top is glued up from planks no wider than this; narrow planks cup less. The planks are "
                   "made equal.",
    "end_overhang": "How far the top reaches past the legs at the left and right ends.",
    "overhang": "How far the top reaches past the legs at the front and the back.",
    "leg_size": "The legs are square; this is their side. Thicker legs take longer tenons.",
    "leg_shape": "Square: straight legs. Tapered: the two inside faces slope in below the apron, so the legs look "
                 "lighter from every side. Turned: round on the lathe, square blocks stay where the rails join.",
    "foot_size": "Tapered: the leg's size at the floor. Turned: the diameter of the foot.",
    "back_leg_depth": "Front-to-back size of the back legs of a chair. They are sawn from a wider board because they "
                      "lean back above the seat.",
    "apron_height": "The aprons (kuşak) are the rails under the top that join the legs. Higher aprons make a "
                    "stiffer table but leave less room for the knees.",
    "rail_thickness": "Thickness of the aprons. The tenons are a third of it.",
    "apron_setback": "How far the outer face of the aprons sits behind the leg faces. A small step (3–6 mm) looks "
                     "crisp and hides small differences.",
    "stretchers": "Rails low between the legs (alt kayıt). At both ends: one at each end. H-shaped: one at each end "
                  "and one joining them in the middle. All round: on all four sides. They make the legs stiffer.",
    "stretcher_elevation": "From the floor to the underside of the stretchers.",
    "stretcher_height": "Height of the stretchers themselves.",
    "stretcher_thickness": "Thickness of the stretchers.",
    "shelf": "A slatted shelf low between the legs, resting on rails all round.",
    "shelf_height": "From the floor to the top of the shelf slats.",
    "slat_width": "Width of each shelf slat; the gaps between them are made equal.",
    "slat_thickness": "Thickness of the shelf slats.",
    "joint": "How the rails join the legs. Mortise and tenon (zıvana): strongest, the tenon is a third of the rail "
             "thickness, with a haunch at the top. Dowels (kavela): quick with a jig, two or more per joint. Bridle "
             "(açık zıvana): the leg top is slotted and the whole rail height goes in; easy to cut on a table saw.",
    "tenon_auto": "When on, every tenon is as long as the leg allows without meeting the tenon coming from the other "
                  "side (they stay 2 mm apart).",
    "tenon_length": "Length of the tenons into the legs. The largest value keeps the two mortises in a leg apart.",
    "tenon_style": "Where two rails meet at a leg, their tenons would run into each other. Blind: each stops 2 mm "
                   "short of the other's mortise. Mitred: both run across and their tips are cut at 45° with a 1 mm "
                   "gap, so each tenon is longer and holds better (the mortises meet in the leg).",
    "stretcher_tenon": "How the stretchers are joined to the legs. Blind: hidden in the leg. Through: the tenon goes "
                       "through the leg and shows on its outer face. Wedged: through, with two wedges driven into saw "
                       "kerfs; they spread the tenon in a mortise flared outwards, so it can never pull out. Keyed "
                       "(trestle tables): the tenon stands out past the leg and a tapered key holds it; no glue, the "
                       "table comes apart.",
    "top_fixing": "A solid top grows and shrinks across its width with the seasons, so it is never glued to the "
                  "aprons. Figure-8 fasteners turn as the top moves. Wooden buttons sit in a groove in the aprons "
                  "and slide.",
    "species": "Wood species: density (weight), price per m³ and how much it moves come from the catalogue. If it "
               "is not in the list, type its name; typical values are used.",
    "back_style": "Upright slats between two back rails, or horizontal back rails only.",
    "back_count": "How many slats (or rails) the back has.",
    "back_slat_width": "Width of each back slat.",
    "back_slat_thickness": "Thickness of the back slats; they sit in mortises in the back rails.",
    "back_rail_height": "Height of the back rails.",
    "auto_position": "When on, a new piece is placed beside the other solid-wood pieces, in front of the cabinets.",
    "post_width": "Trestle tables: the width of each post from front to back. The stretcher passes through its middle.",
    "arms": "An arm chair: the front legs rise through the seat as arm supports and are tenoned into the arms; each arm "
            "is tenoned into the back leg, its end cut to the lean of the back. The lowest back rail moves above the "
            "arm joints.",
    "arm_height": "From the floor to the top of the arms; usually 200–250 mm above the seat.",
    "splay_x": "Splayed legs lean out, so the feet stand wider than the top: a lighter look and a steadier table. "
               "Seen from the front, 0–10° (5–8° is usual). The aprons stay upright; their shoulders and the "
               "mortises are cut at the angle, the legs' ends are sawn level.",
    "splay_y": "The same seen from the side. Both together give a compound angle; the drawing notes give the saw "
               "settings.",
    "arm_width": "Width of the arms; at least the front leg's size, so its tenon sits in the arm.",
    "arm_thickness": "Thickness of the arms; the front legs' tenons go 2/3 of it deep.",
    "arm_overhang": "How far the arms reach past the front legs.",
    "foot_height": "Trestle tables: the height of the feet on the floor. They stand on two pads at their ends.",
    "x": "Distance of the piece's left end from the start of the project.",
    "y": "Distance from the wall (negative: in front of the cabinets).",
    "rotation": "Rotation of the piece seen from above.",
}
DEFAULT_HELP = "ⓘ Click or point at a field; what it does is explained here."


def _mm(value: float) -> str:
    return i18n.number(value)


class SolidForm(QWidget):
    changed = Signal()
    section_opened = Signal(object)

    def __init__(self, species_names: list[str]):
        super().__init__()
        self.inputs: dict[str, NumberBox] = {}
        self.fields: dict[str, NumberField] = {}
        self.choices: dict[str, Segmented] = {}
        self.position_inputs: dict[str, NumberBox] = {}
        self._help_of: dict[QObject, str] = {}
        self._rows: dict[str, tuple[QFormLayout, QWidget]] = {}
        self._row_state: dict[str, bool] = {}
        self._loading = False
        self._preset_kind = ""
        self._overrides: tuple = ()     # D+: the part exceptions travel with the piece, unseen by the steps
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 4, 0)
        layout.setSpacing(3)
        self.sections: list[Section] = []

        form = self._section(layout, tr("Type and name"), True)
        # November 2026: the choices by their pictures (ui/choice_icons.py); the long words are the tooltips.
        kind = tiles("solid_kind", tuple((key, tr(KIND_TEXTS[key])) for key in KINDS), 3)
        kind.set_available(set(AVAILABLE_KINDS))
        self.choices["kind"] = kind
        self._add_row(form, tr("What are you making?"), kind, "kind", kind.buttons())
        self.preset_selector = NoWheelCombo()
        self.apply_preset_button = QPushButton(tr("Use this template"))
        self.apply_preset_button.setMinimumHeight(34)
        row = QWidget()
        row_layout = QVBoxLayout(row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.setSpacing(4)
        row_layout.addWidget(self.preset_selector)
        row_layout.addWidget(self.apply_preset_button)
        self._add_row(form, tr("Template"), row, "preset", [self.preset_selector, self.apply_preset_button])
        self.label_input = QLineEdit()
        self.label_input.setMaxLength(80)
        self.label_input.setMinimumHeight(34)
        self.label_input.setPlaceholderText(tr("e.g. Dining table"))
        self._add_row(form, tr("Name"), self.label_input, "label")

        form = self._section(layout, tr("Size"), False)
        for key in ("length", "width", "height", "seat_height", "back_angle"):
            self._number(form, key)
        form.addRow(hint_label(tr("Length × Width × Height of the finished piece, in millimetres (mm).")))

        form = self._section(layout, tr("Legs"), False)
        self._number(form, "leg_size")
        shape = tiles("leg_shape", tuple((key, leg_shape_name(key)) for key in LEG_SHAPES), 3, compact=True)
        self.choices["leg_shape"] = shape
        self._add_row(form, tr("Leg shape"), shape, "leg_shape", shape.buttons())
        self._number(form, "foot_size")
        self._number(form, "back_leg_depth")
        self._number(form, "post_width")
        self._number(form, "foot_height")
        self._number(form, "splay_x")
        self._number(form, "splay_y")
        self.leg_note = hint_label("")
        form.addRow(self.leg_note)

        form = self._section(layout, tr("Aprons and stretchers"), False)
        for key in ("apron_height", "rail_thickness", "apron_setback"):
            self._number(form, key)
        stretchers = tiles("stretchers", tuple((key, stretcher_name(key)) for key in STRETCHER_TYPES), 4, compact=True)
        self.choices["stretchers"] = stretchers
        self._add_row(form, tr("Stretchers"), stretchers, "stretchers", stretchers.buttons())
        for key in ("stretcher_elevation", "stretcher_height", "stretcher_thickness"):
            self._number(form, key)
        self.shelf_toggle = QCheckBox(tr("A slatted shelf below"))
        self._add_row(form, "", self.shelf_toggle, "shelf")
        for key in ("shelf_height", "slat_width", "slat_thickness"):
            self._number(form, key)
        self.rail_note = hint_label("")
        form.addRow(self.rail_note)

        form = self._section(layout, tr("solid|Top"), False)
        for key in ("top_thickness", "plank_width", "end_overhang", "overhang"):
            self._number(form, key)
        fixing = tiles("top_fixing", tuple((key, fixing_name(key)) for key in TOP_FIXINGS), 2, compact=True)
        self.choices["top_fixing"] = fixing
        self._add_row(form, tr("Top fixing"), fixing, "top_fixing", fixing.buttons())
        back = tiles("back_style", tuple((key, tr(text)) for key, text in BACK_STYLE_NAMES.items()), 2, compact=True)
        self.choices["back_style"] = back
        self._add_row(form, tr("Chair back"), back, "back_style", back.buttons())
        for key in ("back_count", "back_slat_width", "back_slat_thickness", "back_rail_height"):
            self._number(form, key)
        self.arms_toggle = QCheckBox(tr("Arms (an arm chair)"))     # D+
        self._add_row(form, "", self.arms_toggle, "arms")
        for key in ("arm_height", "arm_width", "arm_thickness", "arm_overhang"):
            self._number(form, key)
        self.top_note = hint_label("")
        form.addRow(self.top_note)

        form = self._section(layout, tr("Joints"), False)
        joint = tiles("solid_joint", tuple((key, joint_name(key)) for key in JOINT_KINDS), 3, compact=True)
        self.choices["joint"] = joint
        self._add_row(form, tr("Rails to legs"), joint, "joint", joint.buttons())
        self.tenon_auto = QCheckBox(tr("Longest tenons that fit (automatic)"))
        self.tenon_auto.setChecked(True)
        self._add_row(form, "", self.tenon_auto, "tenon_auto")
        self._number(form, "tenon_length")
        style = tiles("tenon_style", tuple((key, tr(TENON_STYLE_NAMES[key])) for key in TENON_STYLES), 2,
                      compact=True)                 # D+: mitred tenons
        self.choices["tenon_style"] = style
        self._add_row(form, tr("Where two tenons meet"), style, "tenon_style", style.buttons())
        through = tiles("stretcher_tenon", tuple((key, tr(THROUGH_STYLE_NAMES[key])) for key in THROUGH_STYLES), 4,
                        compact=True)               # D+: through, wedged and keyed stretcher tenons
        self.choices["stretcher_tenon"] = through
        self._add_row(form, tr("Stretcher tenons"), through, "stretcher_tenon", through.buttons())
        self.joint_note = hint_label("")
        form.addRow(self.joint_note)

        form = self._section(layout, tr("Wood"), False)
        self.species_input = NoWheelCombo()
        self.species_input.setEditable(True)
        self.species_input.addItems(species_names)
        self._add_row(form, tr("Wood species"), self.species_input, "species")
        form.addRow(hint_label(tr("Grain always runs along the length of every part. The stock list adds planing, "
                                  "width and length allowances.")))

        form = self._section(layout, tr("Position"), False)
        self.auto_position = QCheckBox(tr("Place automatically"))
        self.auto_position.setChecked(True)
        self._add_row(form, "", self.auto_position, "auto_position")
        for key in ("x", "y"):
            box = NumberBox(-100000, 100000, 10, 1, " mm")
            box.use_length_unit()               # stage F: mm or inches
            self.position_inputs[key] = box
            self._add_row(form, tr(POSITIONS[key]), NumberField(box), key, [box])
        rotation = tiles("rotation", tuple((angle, f"{tr('Rotation')} {angle}°") for angle in (0, 90, 180, 270)), 4,
                         compact=True)
        self.rotation_input = rotation
        self._add_row(form, tr("Rotation"), rotation, "rotation", rotation.buttons())

        self._add_next_buttons()
        layout.addStretch()
        self.help_label = QLabel(tr(DEFAULT_HELP))
        self.help_label.setObjectName("helpBox")
        self.help_label.setWordWrap(True)
        self._fill_presets("table")
        self.set_spec(default_for("table"))
        self._connect()

    # ------------------------------------------------------------- building
    def _section(self, layout: QVBoxLayout, title: str, expanded: bool) -> QFormLayout:
        section = Section(len(self.sections) + 1, title, expanded)
        section.toggled.connect(lambda opened, s=section: self._section_toggled(s, opened))
        self.sections.append(section)
        layout.addWidget(section)
        form = QFormLayout(section.body)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        form.setContentsMargins(10, 6, 10, 6)
        form.setVerticalSpacing(6)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        return form

    def _add_next_buttons(self) -> None:
        for index, section in enumerate(self.sections[:-1]):
            following = self.sections[index + 1]
            button = QPushButton(tr("Next step: {title}", title=following.title) + "  ▸")
            button.setObjectName("next")
            button.clicked.connect(lambda _=False, s=following: s.set_expanded(True))
            section.body.layout().addRow(button)
        self.sections[-1].body.layout().addRow(hint_label(tr("Done: add or update the piece with the button below.")))

    def _section_toggled(self, section: Section, opened: bool) -> None:
        if not opened:
            return
        for other in self.sections:
            if other is not section and other.is_expanded():
                other.set_expanded(False)
        self.section_opened.emit(section)

    def _add_row(self, form: QFormLayout, label: str, widget: QWidget, key: str,
                 help_widgets: list[QWidget] | None = None) -> None:
        if label:
            form.addRow(label, widget)
        else:
            form.addRow(widget)
        self._rows[key] = (form, widget)
        self._row_state[key] = True
        widget.setToolTip(tr(HELP[key]) if key in HELP else "")
        for target in [widget, *(help_widgets or [])]:
            self._help_of[target] = key
            target.installEventFilter(self)

    def _number(self, form: QFormLayout, key: str) -> None:
        label, low, high, step, decimals, unit = NUMBERS[key]
        box = NumberBox(low, high, step, decimals, " " + tr(unit))
        if unit == "mm":
            box.use_length_unit()               # stage F: sizes in mm or inches
        self.inputs[key] = box
        field = NumberField(box)
        self.fields[key] = field
        self._add_row(form, tr(label), field, key, [box, field.minus, field.plus])

    def _connect(self) -> None:
        self.choices["kind"].currentIndexChanged.connect(self._kind_changed)
        self.choices["leg_shape"].currentIndexChanged.connect(self._leg_shape_changed)
        self.shelf_toggle.toggled.connect(self._shelf_toggled)
        for box in [*self.inputs.values(), *self.position_inputs.values()]:
            box.valueChanged.connect(self._on_change)
        for key, segmented in self.choices.items():
            if key != "kind":
                segmented.currentIndexChanged.connect(self._on_change)
        self.rotation_input.currentIndexChanged.connect(self._on_change)
        for check in (self.shelf_toggle, self.tenon_auto, self.auto_position, self.arms_toggle):
            check.toggled.connect(self._on_change)
        self.species_input.currentTextChanged.connect(self._on_change)
        self.label_input.textChanged.connect(self._on_change)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        if event.type() in (QEvent.Type.FocusIn, QEvent.Type.Enter) and watched in self._help_of:
            self.show_help(self._help_of[watched])
        return False

    def show_help(self, key: str) -> None:
        if key in HELP:
            self.help_label.setText("ⓘ " + tr(HELP[key]))

    def _fill_presets(self, kind: str) -> None:
        self._preset_kind = kind
        self.preset_selector.blockSignals(True)
        self.preset_selector.clear()
        for preset in presets_for(kind):
            self.preset_selector.addItem(preset.title, preset.key)
            self.preset_selector.setItemData(self.preset_selector.count() - 1, preset.summary,
                                             Qt.ItemDataRole.ToolTipRole)
        self.preset_selector.blockSignals(False)
        self.apply_preset_button.setEnabled(self.preset_selector.count() > 0)

    # ------------------------------------------------------------- values
    def _all_widgets(self) -> list[QWidget]:
        return [*self.inputs.values(), *self.position_inputs.values(), *self.choices.values(), self.rotation_input,
                self.shelf_toggle, self.tenon_auto, self.auto_position, self.label_input, self.species_input,
                self.arms_toggle]

    @property
    def kind(self) -> str:
        return self.choices["kind"].currentData()

    def spec(self) -> SolidFurniture:
        values: dict[str, Any] = {key: box.value() for key, box in self.inputs.items() if key in SPEC_FIELDS}
        values.update({key: segmented.currentData() for key, segmented in self.choices.items()})
        values["species"] = self.species_input.currentText().strip()
        kind = values["kind"]
        if not self.shelf_toggle.isChecked() or kind not in SHELF_KINDS:
            values["shelf_height"] = 0
        elif values["stretchers"] != "box":
            values["stretchers"] = "box"
        if self.tenon_auto.isChecked() or values["joint"] == "dowel" or values.get("tenon_style") == "mitred"                 or kind == "trestle":           # a trestle table's tenon lengths come from its members
            values["tenon_length"] = 0
        values["back_count"] = int(values["back_count"])
        if kind != "chair" or not self.arms_toggle.isChecked():
            values["arm_height"] = 0
        for key, value in list(values.items()):
            if isinstance(value, float) and value.is_integer():
                values[key] = int(value)
        values["overrides"] = self._overrides
        return SolidFurniture(**values)

    @property
    def overrides(self) -> tuple:
        """The part exceptions of the piece in the form (kept through every edit and template)."""
        return self._overrides

    def clear_overrides(self) -> None:
        """A new piece starts from the rules."""
        self._overrides = ()

    def set_spec(self, spec: SolidFurniture) -> None:
        """Load a spec without emitting changes; values behind 'off' toggles keep something sensible."""
        self._loading = True
        self._overrides = spec.overrides
        widgets = self._all_widgets()
        for widget in widgets:
            widget.blockSignals(True)
        try:
            if self._preset_kind != spec.kind:
                self._fill_presets(spec.kind)
            self._open_ranges()
            for key, box in self.inputs.items():
                value = getattr(spec, key)
                if key == "shelf_height" and not value:
                    value = box.value() if box.value() >= NUMBERS["shelf_height"][1] else DEFAULT_SHELF_HEIGHT
                elif key == "arm_height" and not value:
                    value = spec.seat_height + DEFAULT_ARM_RISE
                elif key == "tenon_length" and not value:
                    value = spec.max_tenon_length() or box.value()
                box.setValue(value)
            for key, segmented in self.choices.items():
                segmented.setCurrentIndex(max(0, segmented.findData(getattr(spec, key))))
            self.shelf_toggle.setChecked(spec.shelf_height > 0)
            self.arms_toggle.setChecked(spec.arm_height > 0)
            self.tenon_auto.setChecked(not spec.tenon_length)
            self.species_input.setCurrentText(spec.species)
            self._apply_rules()
        finally:
            for widget in widgets:
                widget.blockSignals(False)
            self._loading = False
        self._refresh()

    def set_identity(self, label: str, placement: dict[str, float], auto: bool) -> None:
        widgets = [self.label_input, self.auto_position, self.rotation_input, *self.position_inputs.values()]
        for widget in widgets:
            widget.blockSignals(True)
        self.label_input.setText(label)
        self.auto_position.setChecked(auto)
        for key, box in self.position_inputs.items():
            box.setValue(placement.get(key, 0.0))
        rotation = int(round(placement.get("rotation", 0.0))) % 360
        self.rotation_input.setCurrentIndex(max(0, self.rotation_input.findData(rotation)))
        for widget in widgets:
            widget.blockSignals(False)
        self._refresh()

    def placement(self) -> dict[str, float]:
        return {"x": self.position_inputs["x"].value(), "y": self.position_inputs["y"].value(), "z": 0.0,
                "rotation": float(self.rotation_input.currentData())}

    # ------------------------------------------------------------- rules
    def _quiet(self, widget: QWidget, action) -> None:
        widget.blockSignals(True)
        try:
            action()
        finally:
            widget.blockSignals(False)

    def _kind_changed(self, *_: Any) -> None:
        """A new type starts from its own template; the wood, the joint and the name stay."""
        if self._loading:
            return
        kind = self.kind
        current_joint = self.choices["joint"].currentData()
        start = default_for(kind)
        joint = current_joint if current_joint != "bridle" or kind != "chair" else "mortise_tenon"
        species = self.species_input.currentText().strip() or start.species
        try:
            start = replace(start, species=species, joint=joint)
        except ValueError:
            pass
        self.set_spec(start)
        self.changed.emit()

    def _leg_shape_changed(self, *_: Any) -> None:
        """Tapered legs take no stretchers or shelf; feet start from a size that suits the leg."""
        if self._loading:
            return
        shape = self.choices["leg_shape"].currentData()
        leg = self.inputs["leg_size"].value()
        foot = self.inputs["foot_size"]
        if shape == "tapered":
            self._quiet(self.choices["stretchers"], lambda: self.choices["stretchers"].setCurrentIndex(0))
            self._quiet(self.shelf_toggle, lambda: self.shelf_toggle.setChecked(False))
            if foot.value() > leg:
                self._quiet(foot, lambda: foot.setValue(round(leg * 0.6)))
        elif shape == "turned" and foot.value() > leg - 7:
            self._quiet(foot, lambda: foot.setValue(round(leg * 0.65)))

    def _shelf_toggled(self, on: bool) -> None:
        if self._loading or not on:
            return
        stretchers = self.choices["stretchers"]
        self._quiet(stretchers, lambda: stretchers.setCurrentIndex(stretchers.findData("box")))
        shape = self.choices["leg_shape"]
        if shape.currentData() == "tapered":
            self._quiet(shape, lambda: shape.setCurrentIndex(shape.findData("square")))

    def _open_ranges(self) -> None:
        """Wide ranges while loading a spec, so no value is clipped before the rules run."""
        for key, (_, low, high, *_rest) in NUMBERS.items():
            box = self.inputs[key]
            self._quiet(box, lambda b=box, lo=low, hi=high: b.setRange(lo, hi))

    def _set_range(self, key: str, low: float, high: float) -> None:
        box = self.inputs[key]
        base_low, base_high = NUMBERS[key][1], NUMBERS[key][2]
        low, high = max(base_low, low), min(base_high, high)
        if high < low:
            high = low
        self._quiet(box, lambda: box.setRange(low, high))

    def _apply_rules(self) -> None:
        """Choices and ranges that cannot be built are not offered."""
        kind = self.kind
        chair = kind == "chair"
        v = {key: box.value() for key, box in self.inputs.items()}
        shape = self.choices["leg_shape"].currentData()
        shelf = self.shelf_toggle.isChecked() and kind in SHELF_KINDS
        if shelf and self.choices["stretchers"].currentData() != "box":
            self._quiet(self.choices["stretchers"], lambda: self.choices["stretchers"].setCurrentIndex(
                self.choices["stretchers"].findData("box")))
        tapered_ok = not shelf and (chair or self.choices["stretchers"].currentData() == "none")
        self._quiet(self.choices["leg_shape"], lambda: self.choices["leg_shape"].set_available(
            set(LEG_SHAPES) if tapered_ok or chair else {"square", "turned"}))
        shape = self.choices["leg_shape"].currentData()
        stretchers = {"none"} if shape == "tapered" and not chair else set(STRETCHER_TYPES)
        self._quiet(self.choices["stretchers"], lambda: self.choices["stretchers"].set_available(stretchers))
        joints = set(JOINT_KINDS) - ({"bridle"} if chair else set())
        trestle = kind == "trestle"
        if trestle:                      # posts tenoned into the feet and bearers, square-edged
            joints = {"mortise_tenon"}
            self._quiet(self.choices["leg_shape"], lambda: self.choices["leg_shape"].set_available({"square"}))
        splayed = kind in FRAME_KINDS and (v["splay_x"] > 0 or v["splay_y"] > 0)
        if splayed:                      # D+: blind mortise and tenon at the angle, square or tapered legs, no shelf
            joints = {"mortise_tenon"}
            self._quiet(self.shelf_toggle, lambda: self.shelf_toggle.setChecked(False))
            self._quiet(self.choices["leg_shape"], lambda: self.choices["leg_shape"].set_available(
                {"square", "tapered"} if self.choices["stretchers"].currentData() == "none" else {"square"}))
        self._quiet(self.choices["joint"], lambda: self.choices["joint"].set_available(joints))
        joint = self.choices["joint"].currentData()
        self._quiet(self.choices["tenon_style"], lambda: self.choices["tenon_style"].set_available(
            set(TENON_STYLES) if joint == "mortise_tenon" and not splayed else {"blind"}))
        layout = "box" if shelf else self.choices["stretchers"].currentData()
        through = {"blind"}
        if splayed:
            through = {"blind"}
        elif trestle:
            through = set(THROUGH_STYLES)
        elif joint != "dowel" and layout in ("sides", "h"):
            through |= {"through", "wedged"}
        self._quiet(self.choices["stretcher_tenon"], lambda: self.choices["stretcher_tenon"].set_available(through))
        # Figure-8 recesses need MIN_FIGURE8_RAIL, button grooves MIN_BUTTON_RAIL (the apron range starts there).
        fixings = {key for key, low in (("figure8", MIN_FIGURE8_RAIL), ("buttons", MIN_BUTTON_RAIL))
                   if v["rail_thickness"] >= low} or {"buttons"}
        self._quiet(self.choices["top_fixing"], lambda: self.choices["top_fixing"].set_available(fixings))
        leg = v["leg_size"]
        self._set_range("foot_size", 15, leg if shape == "tapered" else leg - 7)
        self._set_range("apron_setback", 0, max(0.0, leg - v["rail_thickness"]))
        self._set_range("rail_thickness", 10 if chair else min(MIN_BUTTON_RAIL, MIN_FIGURE8_RAIL), leg)
        self._set_range("stretcher_thickness", 10, max(10.0, leg - v["apron_setback"]))
        if trestle:
            leg_top = v["height"] - v["top_thickness"]
            self._set_range("stretcher_thickness", 20, v["post_width"] - 32)
            self._set_range("stretcher_elevation", v["foot_height"] + 40,
                            leg_top - v["apron_height"] - 60 - v["stretcher_height"])
            self._set_range("post_width", 60, v["width"] - 2 * v["overhang"] - 200)
            self._set_range("height", v["top_thickness"] + v["apron_height"] + v["foot_height"] + 200,
                            NUMBERS["height"][2])
        elif chair:
            self._set_range("apron_setback", 0, max(0.0, min(leg, v["back_leg_depth"]) - v["rail_thickness"]))
            self._set_range("height", v["seat_height"] + 250, 1400)
            self._set_range("back_slat_thickness", 6, v["rail_thickness"] - 2 * MIN_WALL)
            slats = self.choices["back_style"].currentData() == "slats"
            self._set_range("back_count", 1, 9 if slats else MAX_RAILS)
            rail_bottom = v["seat_height"] - v["top_thickness"] - v["apron_height"]
            self._set_range("stretcher_elevation", 20, rail_bottom - 40 - v["stretcher_height"])
            self._set_range("arm_height", v["seat_height"] + 150, min(v["seat_height"] + 350, v["height"] - 100))
            self._set_range("arm_width", leg, 150)
        else:
            self._set_range("length", 2 * v["end_overhang"] + 2 * leg + MIN_LEG_SPAN, NUMBERS["length"][2])
            self._set_range("width", 2 * v["overhang"] + 2 * leg + MIN_LEG_SPAN, NUMBERS["width"][2])
            # A shelf slat fits between the legs.
            self._set_range("slat_width", 30, v["length"] - 2 * v["end_overhang"] - 2 * leg)
            self._set_range("height", v["top_thickness"] + v["apron_height"] + 60, NUMBERS["height"][2])
            leg_top = v["height"] - v["top_thickness"]
            apron_bottom = leg_top - v["apron_height"]
            self._set_range("apron_height", 30, min(300.0, leg_top - 60))
            self._set_range("stretcher_elevation", 20, apron_bottom - 40 - v["stretcher_height"])
            self._set_range("shelf_height", v["slat_thickness"] + v["stretcher_height"] + 20,
                            apron_bottom - 40 + v["slat_thickness"])
        self._update_tenon_range()

    def _update_tenon_range(self) -> None:
        try:
            probe = replace(self.spec(), tenon_length=0)
            limit = probe.max_tenon_length()
        except ValueError:
            return
        if limit >= 10:
            self._set_range("tenon_length", 10, limit)

    def _on_change(self, *_: Any) -> None:
        if self._loading:
            return
        self._apply_rules()
        self._refresh()
        self.changed.emit()

    def row_visible(self, key: str) -> bool:
        return self._row_state[key]

    def _set_row_visible(self, key: str, visible: bool) -> None:
        form, widget = self._rows[key]
        self._row_state[key] = visible
        set_row_visible(form, widget, visible)

    def _set_label(self, key: str, text: str) -> None:
        form, field = self._rows[key]
        label = row_label(form, field)
        if label is not None:
            label.setText(text)

    def fields_enabled(self, key: str, enabled: bool) -> None:
        _, widget = self._rows[key]
        widget.setEnabled(enabled)

    def _refresh(self) -> None:
        kind = self.kind
        chair = kind == "chair"
        shape = self.choices["leg_shape"].currentData()
        joint = self.choices["joint"].currentData()
        shelf_kind = kind in SHELF_KINDS
        shelf = shelf_kind and self.shelf_toggle.isChecked()
        stretchers = self.choices["stretchers"].currentData()
        labels = KIND_LABELS.get(kind, {})
        for key in NUMBERS:
            self._set_label(key, tr(labels.get(key, NUMBERS[key][0])))
        trestle = kind == "trestle"
        titles = SECTION_TITLES["chair" if chair else "trestle" if trestle else "frame"]
        for index, title in titles.items():
            section = self.sections[index]
            if section.title != tr(title):
                section.title = tr(title)
                section.set_summary(section.summary)
        self._set_label("foot_size", tr("Foot diameter") if shape == "turned" else tr("Foot size at the floor"))
        slats = self.choices["back_style"].currentData() == "slats"
        self._set_label("back_count", tr("Number of slats") if slats else tr("Number of back rails"))
        self._set_row_visible("seat_height", chair)
        self._set_row_visible("back_angle", chair)
        self._set_row_visible("back_leg_depth", chair)
        self._set_row_visible("foot_size", shape != "square")
        self._set_row_visible("stretchers", not shelf and not trestle)
        has_stretchers = shelf or stretchers != "none" or trestle
        for key in ("post_width", "foot_height"):
            self._set_row_visible(key, trestle)
        for key in ("leg_shape", "rail_thickness", "apron_setback"):
            self._set_row_visible(key, not trestle)
        for key in ("splay_x", "splay_y"):
            self._set_row_visible(key, kind in FRAME_KINDS)
        self._set_row_visible("stretcher_elevation", has_stretchers and not shelf)
        self._set_row_visible("stretcher_height", has_stretchers)
        self._set_row_visible("stretcher_thickness", has_stretchers)
        self._set_row_visible("shelf", shelf_kind and shape != "tapered" and not (
            self.inputs["splay_x"].value() or self.inputs["splay_y"].value()))
        for key in ("shelf_height", "slat_width", "slat_thickness"):
            self._set_row_visible(key, shelf)
        self._set_row_visible("plank_width", True)
        self._set_row_visible("top_fixing", not chair and not trestle)
        for key in ("back_style", "back_count", "back_rail_height"):
            self._set_row_visible(key, chair)
        for key in ("back_slat_width", "back_slat_thickness"):
            self._set_row_visible(key, chair and slats)
        self._set_row_visible("arms", chair)
        for key in ("arm_height", "arm_width", "arm_thickness", "arm_overhang"):
            self._set_row_visible(key, chair and self.arms_toggle.isChecked())
        tenons = joint != "dowel"
        mitred = self.choices["tenon_style"].currentData() == "mitred"
        self._set_row_visible("tenon_auto", tenons and not mitred and not trestle)
        self._set_row_visible("tenon_length", tenons and not mitred and not trestle and not self.tenon_auto.isChecked())
        self._set_row_visible("tenon_style", joint == "mortise_tenon" and not trestle)
        self._set_row_visible("stretcher_tenon", tenons and (shelf or stretchers != "none" or trestle))
        self._update_notes(kind, shape, joint, shelf)
        self.fields_enabled("x", not self.auto_position.isChecked())
        self.fields_enabled("y", not self.auto_position.isChecked())
        self._update_summaries()

    def _update_notes(self, kind: str, shape: str, joint: str, shelf: bool) -> None:
        notes = {self.leg_note: "", self.rail_note: "", self.top_note: "", self.joint_note: ""}
        if shape == "tapered" and kind != "chair":
            notes[self.leg_note] = tr("Tapered legs have no stretchers or shelf: the rails would meet the slanted "
                                      "faces.")
        elif shape == "turned":
            notes[self.leg_note] = tr("The legs stay square where the rails join; the lathe turns the rest.")
        if shelf:
            notes[self.rail_note] = tr("The shelf rests on rails all round, so the stretchers go all round.")
        if kind == "chair":
            notes[self.leg_note] = (notes[self.leg_note] + " " if notes[self.leg_note] else "") + tr(
                "The back legs are always square; the leg shape applies to the front legs.")
        thickness = self.inputs["rail_thickness"].value()
        if joint != "dowel":
            notes[self.joint_note] = tr("Tenons {thickness} mm thick (a third of the {rail} mm rail).",
                                        thickness=f"{tenon_thickness(thickness):g}", rail=f"{thickness:g}")
        if joint == "bridle":
            notes[self.joint_note] += " " + tr("Stretchers always get mortise and tenon: a bridle needs the rail at "
                                               "the top of the leg.")
        if thickness < MIN_BUTTON_RAIL and kind != "chair":
            notes[self.top_note] = tr("Wooden buttons need aprons at least {thickness} mm thick for their groove.",
                                      thickness=f"{MIN_BUTTON_RAIL:g}")
        elif thickness < MIN_FIGURE8_RAIL and kind != "chair":
            notes[self.top_note] = tr("Figure-8 fasteners need aprons at least {thickness} mm thick.",
                                      thickness=f"{MIN_FIGURE8_RAIL:g}")
        for label, text in notes.items():
            label.setText(text)
            label.setVisible(bool(text))

    def _update_summaries(self) -> None:
        v = {key: box.value() for key, box in self.inputs.items()}
        kind = self.kind
        self.sections[0].set_summary(f"{tr(KIND_TEXTS[kind])} · {self.label_input.text().strip() or tr('no name')}")
        self.sections[1].set_summary(f"{_mm(v['length'])} × {_mm(v['width'])} × {_mm(v['height'])} mm")
        self.sections[2].set_summary(f"{leg_shape_name(self.choices['leg_shape'].currentData())} "
                                     f"{_mm(v['leg_size'])} mm")
        rails = [tr("apron {height} × {thickness} mm", height=_mm(v["apron_height"]),
                    thickness=_mm(v["rail_thickness"]))]
        if self.shelf_toggle.isChecked() and kind in SHELF_KINDS:
            rails.append(tr("shelf at {height} mm", height=_mm(v["shelf_height"])))
        elif self.choices["stretchers"].currentData() != "none":
            rails.append(stretcher_name(self.choices["stretchers"].currentData()))
        self.sections[3].set_summary(" · ".join(rails))
        top = tr("{thickness} mm, planks up to {width} mm", thickness=_mm(v["top_thickness"]),
                 width=_mm(v["plank_width"]))
        if kind != "chair":
            top += " · " + fixing_name(self.choices["top_fixing"].currentData())
        self.sections[4].set_summary(top)
        self.sections[5].set_summary(joint_name(self.choices["joint"].currentData()))
        self.sections[6].set_summary(self.species_input.currentText().strip())
        self.sections[7].set_summary(tr("automatic") if self.auto_position.isChecked() else
                                     f"X {_mm(self.position_inputs['x'].value())} · "
                                     f"Y {_mm(self.position_inputs['y'].value())} mm")


def solid_form_keys() -> set[str]:
    """Strings kept in this module's tables (for the catalog completeness test)."""
    keys = {label for label, *_ in NUMBERS.values()} | {unit for *_, unit in NUMBERS.values()}
    keys |= {text for labels in KIND_LABELS.values() for text in labels.values()}
    keys |= {text for titles in SECTION_TITLES.values() for text in titles.values()}
    keys |= set(POSITIONS.values()) | set(KIND_TEXTS.values()) | set(HELP.values()) | {DEFAULT_HELP}
    return keys
