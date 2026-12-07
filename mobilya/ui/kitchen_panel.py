"""The kitchen in the Freeniture panel and outputs (stage K; "Kitchen" since November 2026).

``KitchenController`` belongs to ``MobilyaApp``. It adds "Kitchen" to the panel's
furniture-type choice, so it stays out of the way of projects that are not kitchens, with its own
page of numbered steps:

1. ready kitchens (a whole kitchen from a template in one step);
2. the room: a shape (one wall, L, U, galley) and the wall lengths, the rest is optional;
3. windows, doors, columns and service points, a few fields each;
4. (November 2026) the smart kitchen: a wall filled by the kitchen's rules (another suggestion at a click), or
   module by module (``services.kitchen_planner``), with the work triangle;
5. appliances: pick what from a gallery of pictures and standard sizes (a fridge, a dishwasher…); the program
   builds the slot or the appliance cabinet at the next free place (a hood over the hob), or puts it into a
   cabinet chosen (an oven into a tall cabinet, a sink into a base cabinet's worktop); a place where it does not go
   is refused with the reason and a button for each fix (``services.kitchen.plan_appliance``, November 2026);
6. (K+) an island facing a run, or a peninsula off the end of a run: a length, the walkway and whether it
   has a seating side; the boxes stop at what fits the room;
7. (November 2026) handles, hinges and drawer runners for the selected cabinet or the whole kitchen, and the
   accessories the selected cabinet can take (a corner carousel or pull-out, pull-out baskets, a lift-up flap);
8. (November 2026) the worktop of every base cabinet at once: material, thickness, front overhang;
9. checks: what is wrong in plain words, with a button when the program can fix it (fit to wall, moving an
   island to its walkway, hanging a hood higher).

Every step starts with one short line (the long help is its tooltip) and says what to do first while it has
nothing to show.

It also adds a "Room" tab to the outputs (plan, wall elevations, room drawing PDF, appliance list
and the editable appliance catalogue) and places new cabinets against the walls of the room.
Model changes go through the app's ``_dispatch`` like every other change (one Undo step each).
"""
from dataclasses import asdict, replace
import logging
from pathlib import Path
from typing import Any

from mobilya import i18n
from mobilya.domain.appliances import KINDS, ApplianceType, copy_key, kind_name
from mobilya.domain.cabinet import Cabinet
from mobilya.domain.kitchen import (
    WALKWAY, WORK_AISLE, Finding, apply_changes, attachment, free_runs, island_in_front, island_room, peninsula_room,
    row_of, run_end,
)
from mobilya.domain.room import (
    CORNER_ANGLE, GALLEY_WIDTH, KNEE_HEIGHT, MARKER_KINDS, MAX_WALLS, OPENING_KINDS, SHAPE_HINTS, SHAPE_WALLS, SHAPES,
    SLOPE_ANGLE, WALL_HEIGHT, WALL_LENGTH, WALL_THICKNESS, Opening, Room, Slope, Wall, new_opening, opening_name, preset,
    shape_name,
)
from mobilya.domain.material_names import shown as material_label, typed as material_typed
from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.services.cutlist import unit_ids
from mobilya.domain.cabinet import HANDLE_TYPES, handle_name
from mobilya.domain.handles import DEFAULTS as HANDLE_DEFAULTS, MODELS as HANDLE_MODELS
from mobilya.domain.suppliers import MOUNTS, find as find_system, mount_name
from mobilya.services.kitchen import (
    ISLAND_LENGTH, SEATING, TEMPLATES, AppliancePlan, Refusal, RunStyle, appliance_hosts, appliance_rows,
    export_appliance_csv, findings, free_run_units, hardware_changes, island_limits, island_units, kitchen_template,
    peninsula_corner, peninsula_units, placement_for, plan_appliance, room_moves, template_description, template_name,
    variant_name, variants,
)
from mobilya.services.kitchen_planner import MODULES, WANTS, module_name, module_units, plan_wall, planned_models, \
    triangle
from mobilya.services.materials import save_catalog
from mobilya.ui.fields import (
    NoWheelCombo, NumberBox, NumberField, Section, Segmented, hint_label, row_label, scroll_to_top, set_row_visible,
)
from mobilya.ui.qt import (
    QAbstractItemView, QCheckBox, QColor, QFormLayout, QGridLayout, QHBoxLayout, QHeaderView, QLabel,
    QListWidget, QListWidgetItem, QMessageBox, QObject, QPainter, QPushButton, QRectF, QScrollArea, QSplitter, Qt,
    QTableWidget, QTableWidgetItem, QTabWidget, QTimer, QVBoxLayout, QWidget,
)
from mobilya.ui.qt import QSize, Signal
from mobilya.ui.room_drawings import paint_room_plan, paint_run_elevation, paint_wall_elevation
from mobilya.ui.choice_icons import tiles
from mobilya.ui.handle_gallery import HandleGallery, picture_spacing
from mobilya.ui.kitchen_icons import icon as kitchen_icon, kitchen_tiles
from mobilya.ui import fields

LOG = logging.getLogger("mobilya")
KITCHEN_KINDS = ("room_create", "room_update", "room_delete", "kitchen_create", "units_change")
FREE_KINDS = {"island": "Island", "peninsula": "Peninsula"}
# November 2026: what the smart kitchen puts on a wall (services.kitchen_planner.WANTS).
PLAN_WANTS = {"fridge": "Fridge (a tall unit at an end)", "cooking": "Oven and hob, with a hood",
              "sink": "Sink and dishwasher", "wall_units": "Wall cabinets"}
KIND_ORDER = ("fridge", "dishwasher", "oven", "microwave", "hob", "sink", "hood", "washer", "cooker")
ELEVATION_LABELS = {"window": "Sill height", "niche": "Bottom height", "boxout": "Bottom height",
                    "socket": "Height", "water": "Height", "waste": "Height", "gas": "Height"}
HELP = {
    "shape": "Pick the shape of the kitchen; then give only the wall lengths. Wall 1 is the wall on the left as "
             "you stand in the room, the others follow clockwise.",
    "expert": "Wall thickness, height and the angle at each corner. 90° fits most rooms; the defaults are 200 mm "
              "walls, 2600 mm high.",
    "opening": "Windows, doors and columns are measured from the start of their wall: the end on your left when "
               "you face the wall.",
    "slope": "An attic: the ceiling slopes up from a knee wall into the room until it meets the flat ceiling. The "
             "walls are cut by it; bound parts can be bound to it (a partition under the slope).",
    "appliance": "Pick an appliance: the program makes its slot or its cabinet in the right size, finds the wall "
                 "and the next free place, and keeps the run's heights.",
    "planner": "The program fills the free part of a wall the way a kitchen is planned: the fridge at an end, the "
               "sink under the window with the dishwasher beside it, worktop between the sink and the hob, drawers "
               "beside the hob, wall cabinets where there is no window and a hood over the hob. 'Another suggestion' "
               "tries another good arrangement. Or add the modules one by one: each goes to the next free place.",
    "island": "An island stands free in front of a run, a peninsula turns off the end of a run into the room. "
              "Give its length and the walkway; it gets decor panels on its visible sides and, if you like, a "
              "seating side where the worktop reaches 300 mm beyond its back.",
}
# November 2026: one short line at the top of each step (the long help above is its tooltip).
SHORT_HELP = {
    "templates": "A whole kitchen in one click: the room, the cabinets and the appliances. Change anything afterwards.",
    "room": "Pick the shape, type the wall lengths and press 'Create the room'.",
    "opening": "Add the windows, doors and columns: the cabinets keep clear of them.",
    "planner": "Let the program fill a wall, or add the cabinets one at a time.",
    "appliance": "Pick an appliance and press Add: it gets its own cabinet at the next free place, or goes into a "
                 "cabinet you choose.",
    "island": "An island in front of a run, or a peninsula off its end.",
    "hardware": "The same handles, hinges and drawer runners on one cabinet or on the whole kitchen, and the "
                "accessories the selected cabinet can take.",
    "worktop": "One worktop over every base cabinet: its material, its thickness and how far it reaches past the "
               "fronts.",
    "checks": "What the program found in the kitchen; a button fixes what it can fix itself.",
}
HELP_KEYS = {"room": "shape", "opening": "opening", "planner": "planner", "appliance": "appliance",
             "island": "island"}
NEEDS_ROOM = "Create the room first (step 2)."
# What each choice of the hardware step changes (shown under the choice).
HANDLE_EFFECTS = {
    "bar": "Two holes in every front; the handles and their screws go into the hardware list and the price.",
    "knob": "One hole in every front; the knobs and their screws go into the hardware list and the price.",
    "profile": "An aluminium profile on the edge of each front instead of a handle; no holes.",
    "push": "Push-to-open latches instead of handles; no holes in the fronts.",
    "gola": "A channel profile along the top of the fronts, no handles; not on corner units, sliding or inset doors "
            "or appliance niches.",
}
HINGE_EFFECT = "The cup and plate holes of every door follow the hinge system; its articles go into the hardware list."
RUNNER_EFFECT = "The runners and their holes follow the system; a metal drawer box has metal sides instead of boards."
CORNER_TEXTS = {"none": "Shelves", "carousel": "A 3/4 carousel turning in the L corner",
                "magic": "A pull-out corner system behind the door"}
CORNER_EFFECTS = {"none": "Shelves in the corner unit.",
                  "carousel": "A 3/4 carousel on a pole in the L corner; it brings its own trays, so the shelves go.",
                  "magic": "Trays that pull out of the blind corner behind the door; the shelves go."}
BASKET_TEXTS = {"none": "No baskets", "bottom": "A pull-out basket in the lowest space",
                "every": "A pull-out basket in every space"}
BASKET_EFFECTS = {"none": "Shelves only.",
                  "bottom": "A wire basket on its own runners at the bottom of the lowest space behind the door.",
                  "every": "A wire basket on its own runners in every space between the shelves."}
FLAP_TEXTS = {"left": "Hinged on the left", "right": "Hinged on the right", "top": "A lift-up flap with gas struts"}
FLAP_EFFECTS = {"left": "A side-hinged door.", "right": "A side-hinged door.",
                "top": "The door opens upwards on gas struts sized for its weight (in the hardware list)."}
NOT_YET = "Not drawn by Freeniture yet: cutlery trays, waste-bin pull-outs, plate racks and bottle pull-outs."


def success_texts() -> dict[str, str]:
    return {"room_create": tr("Room created."), "room_update": tr("Room changed; the cabinets on its walls moved "
                                                                  "with it."),
            "room_delete": tr("Room deleted; the cabinets stay where they are."),
            "kitchen_create": tr("Kitchen created: room, cabinets and appliances."),
            "units_change": tr("Cabinets changed.")}


def table_keys() -> set[str]:
    """Strings of this module's tables (for the catalog completeness test)."""
    return set(ELEVATION_LABELS.values()) | set(HELP.values()) | set(CATALOGUE_COLUMNS) | set(FREE_KINDS.values()) | \
        set(PLAN_WANTS.values()) | set(MODULES.values()) | set(SHORT_HELP.values()) | set(HANDLE_EFFECTS.values()) | \
        set(CORNER_TEXTS.values()) | set(CORNER_EFFECTS.values()) | set(BASKET_TEXTS.values()) | \
        set(BASKET_EFFECTS.values()) | set(FLAP_TEXTS.values()) | set(FLAP_EFFECTS.values()) | \
        {HINGE_EFFECT, RUNNER_EFFECT, NOT_YET, NEEDS_ROOM}


class ModelGallery(QListWidget):
    """November 2026: the models of an appliance kind as a short list of cards: its picture, its name and its
    standard sizes; a combo-box like API (currentData, findData, setCurrentIndex, itemData) like the other choices."""

    currentIndexChanged = Signal(int)
    ROWS = 4                                     # shown at once; more scroll

    def __init__(self) -> None:
        super().__init__()
        self.setIconSize(QSize(40, 29))
        self.setWordWrap(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.currentRowChanged.connect(self.currentIndexChanged.emit)

    def add_model(self, icon: Any, text: str, data: Any, tip: str = "") -> None:
        item = QListWidgetItem(text)
        if icon is not None:
            item.setIcon(icon)
        item.setData(Qt.ItemDataRole.UserRole, data)
        item.setToolTip(tip or text)
        self.addItem(item)

    def fit(self) -> None:
        """As high as its first rows (up to ``ROWS``), so the step does not jump while a kind is chosen."""
        rows = [self.sizeHintForRow(r) for r in range(min(self.count(), self.ROWS))]
        self.setFixedHeight(sum(rows) + 2 * self.frameWidth() + 2 if rows else 40)

    def currentData(self) -> Any:  # noqa: N802 - Qt naming
        item = self.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item is not None else None

    def itemData(self, index: int) -> Any:  # noqa: N802
        item = self.item(index)
        return item.data(Qt.ItemDataRole.UserRole) if item is not None else None

    def findData(self, data: Any) -> int:  # noqa: N802
        return next((i for i in range(self.count()) if self.itemData(i) == data), -1)

    def currentIndex(self) -> int:  # noqa: N802
        return self.currentRow()

    def setCurrentIndex(self, index: int) -> None:  # noqa: N802
        self.setCurrentRow(index)


CATALOGUE_COLUMNS = ("Name", "Width", "Height", "Depth", "Slot", "Niche height", "Cut-out",
                     "Duct Ø", "Above the hob (electric/gas)", "Height with chimney")      # K+: hood datasheet


class RoomView(QWidget):
    """The plan or one wall elevation of the room, painted live."""

    def __init__(self) -> None:
        super().__init__()
        self.room: Room | None = None
        self.models: list[dict[str, Any]] = []
        self.view: str | int = "plan"
        self.setMinimumSize(280, 180)

    def set_data(self, room: Room | None, models: list[dict[str, Any]], view: str | int = "plan") -> None:
        self.room, self.models, self.view = room, models, view
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("white"))
        area = QRectF(self.rect()).adjusted(8, 8, -8, -8)
        if self.room is None and not self.models:
            painter.setPen(QColor("#697b8f"))
            painter.drawText(area, Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                             tr("No room yet: choose 'Kitchen' in the panel and draw the walls, or start from a "
                                "ready kitchen."))
        elif self.view == "plan" or self.room is None:
            paint_room_plan(painter, area, self.room, self.models, tr("Plan (seen from above)"))
        elif isinstance(self.view, str) and self.view.startswith("run:"):     # K+: an island or a peninsula
            runs = free_runs(self.room, self.models)
            index = int(self.view.split(":")[1])
            if index < len(runs):
                run = runs[index]
                paint_run_elevation(painter, area, run, tr("Island seen from the front") if run.kind == "island"
                                    else tr("Peninsula seen from the front"))
        else:
            paint_wall_elevation(painter, area, self.room, self.models, int(self.view),
                                 tr("Wall {number} seen from the room", number=self.view))
        painter.end()


class KitchenController(QObject):
    def __init__(self, app: Any) -> None:
        super().__init__()
        self.app = app
        self.mode = "cabinet"
        self.selected_opening: int | None = None
        self.kind = "fridge"
        self.findings: list[Finding] = []
        self._room_dirty = False
        self._loading = False
        self._done: list[str] = []
        self._unit_error = ""
        choice = app.types.type_choice
        choice.addItem(tr("Kitchen"), "room")
        choice.setToolTip(choice.toolTip() + " " + tr("Kitchen: the room's walls, windows and doors, a smart kitchen "
                                                      "planner, the appliances, an island and the checks."))
        choice.currentIndexChanged.connect(lambda *_: self.set_mode(choice.currentData()))
        layout = app.panel.layout()
        self.page = self._build_page()
        layout.insertWidget(layout.indexOf(app.types.anchor) + 1, self.page, 1)
        self.page.hide()
        self.tab = self._build_tab()
        app.tabs.addTab(self.tab, tr("Room"))
        self._shape_changed()
        self._kind_changed()
        self._room_dirty = False        # nothing typed yet: the form follows the model

    # ------------------------------------------------------------------ data
    def room(self) -> Room | None:
        data = (self.app.project or {}).get("room") if self.app.document else None
        if not data or not data.get("spec"):
            return None
        try:
            return Room.from_json(data["spec"])
        except ValueError:
            return None

    def room_exists(self) -> bool:
        """The project has a room object, even one whose data could not be read."""
        return bool((self.app.project or {}).get("room")) and self.app.document is not None

    def models(self) -> list[dict[str, Any]]:
        return list((self.app.project or {}).get("cabinets", []))

    def types(self) -> list[ApplianceType]:
        return list(self.app.catalog.appliances)

    def style(self) -> RunStyle:
        return RunStyle.from_models(self.models())

    # ------------------------------------------------------------------ layout
    def _section(self, layout: QVBoxLayout, title: str) -> QFormLayout:
        section = Section(len(self.sections) + 1, title, not self.sections)
        section.toggled.connect(lambda opened, s=section: self._section_toggled(s, opened))
        self.sections.append(section)
        layout.addWidget(section)
        form = QFormLayout(section.body)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        form.setContentsMargins(10, 6, 10, 6)
        form.setVerticalSpacing(6)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        return form

    def _section_toggled(self, section: Section, opened: bool) -> None:
        if not opened:
            return
        for other in self.sections:
            if other is not section and other.is_expanded():
                other.set_expanded(False)
        scroll = getattr(self, "scroll", None)          # the opened step at the top, as in the cabinet form
        if scroll is not None:
            QTimer.singleShot(0, lambda: scroll_to_top(scroll, section))

    def _number(self, low: float, high: float, step: float = 10, value: float = 0.0) -> NumberBox:
        box = NumberBox(low, high, step, 1, " mm")
        box.use_length_unit()                   # stage F: room sizes in mm or inches
        box.setValue(value)
        return box

    def _build_page(self) -> QWidget:
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(0, 0, 0, 0)
        host = QWidget()
        host.setObjectName("formHost")
        layout = QVBoxLayout(host)
        layout.setContentsMargins(0, 0, 4, 0)
        layout.setSpacing(3)
        self.sections: list[Section] = []
        self._build_templates(self._section(layout, tr("Ready kitchens")))
        self._build_room(self._section(layout, tr("Room and walls")))
        self._build_openings(self._section(layout, tr("Windows, doors, columns")))
        self._build_planner(self._section(layout, tr("Smart kitchen")))
        # November 2026: the steps in the order a kitchen is made: room, walls, cabinets, appliances, island,
        # hardware, worktop, checks.
        self.appliance_section = len(self.sections)
        self._build_appliances(self._section(layout, tr("Appliances")))
        self.island_section = len(self.sections)
        self._build_free_runs(self._section(layout, tr("Island or peninsula")))
        self.hardware_section = len(self.sections)
        self._build_hardware(self._section(layout, tr("Handles, hinges and accessories")))
        self.worktop_section = len(self.sections)
        self._build_worktop(self._section(layout, tr("Worktop")))
        self.checks_section = len(self.sections)
        self._build_checks(self._section(layout, tr("Checks and fitting")))
        layout.addStretch()
        self.scroll = scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(host)
        outer.addWidget(scroll, 1)
        self.notice = QLabel("")
        self.notice.setWordWrap(True)
        outer.addWidget(self.notice)
        return page

    @staticmethod
    def _help(key: str) -> QLabel:
        """The step's short line; its long help (if any) is the tooltip."""
        label = hint_label(tr(SHORT_HELP[key]))
        if key in HELP_KEYS:
            label.setToolTip(tr(HELP[HELP_KEYS[key]]))
        return label

    @staticmethod
    def _subhead(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("subhead")
        return label

    def _needs_room(self, form: QFormLayout) -> fields.Note:
        """The step's empty state while there is no room: what to do first (its row hidden once there is one)."""
        note = fields.Note("")
        form.addRow(note)
        self.room_notes.append(note)
        return note

    def _build_templates(self, form: QFormLayout) -> None:
        self.room_notes: list[fields.Note] = []
        form.addRow(self._help("templates"))
        self.template_buttons: dict[str, QPushButton] = {}
        for key in TEMPLATES:
            button = QPushButton(template_name(key))
            button.setMinimumHeight(42)
            button.setToolTip(template_description(key))
            button.clicked.connect(lambda _=False, k=key: self.use_template(k))
            self.template_buttons[key] = button
            form.addRow(button)
            form.addRow(hint_label(template_description(key)))

    def _build_room(self, form: QFormLayout) -> None:
        # November 2026: the shapes, the room's door and the planner's choices by their pictures (ui/choice_icons.py).
        form.addRow(self._help("room"))
        self.shape = tiles("room_shape", tuple((key, tr(SHAPE_HINTS[key])) for key in SHAPES), 5)
        self.shape.setToolTip(tr(HELP["shape"]))
        form.addRow(tr("Shape"), self.shape)
        self.shape.currentIndexChanged.connect(lambda *_: self._shape_changed())
        self.wall_rows: list[tuple[NumberField, NumberBox, NumberBox, NumberBox]] = []
        self.room_form = form
        for number in range(1, MAX_WALLS + 1):
            length = self._number(*WALL_LENGTH, value=3600)
            field = NumberField(length)
            form.addRow(tr("Wall {number} length", number=number), field)
            thickness = self._number(*WALL_THICKNESS, value=200)
            height = self._number(*WALL_HEIGHT, value=2600)
            angle = NumberBox(CORNER_ANGLE[0], CORNER_ANGLE[1], 5, 1, " °")
            angle.setValue(90)
            self.wall_rows.append((field, thickness, height, angle))
            for box in (length, thickness, height, angle):
                box.valueChanged.connect(self._room_edited)
        self.galley_width = self._number(*GALLEY_WIDTH, value=2400)
        self.galley_field = NumberField(self.galley_width)
        form.addRow(tr("Room width between the walls"), self.galley_field)
        self.galley_width.valueChanged.connect(self._room_edited)
        self.expert = QCheckBox(tr("Wall thickness, height and corner angles"))
        self.expert.setToolTip(tr(HELP["expert"]))
        self.expert.toggled.connect(lambda *_: self._shape_changed())
        form.addRow(self.expert)
        for number, (_, thickness, height, angle) in enumerate(self.wall_rows, 1):
            row = QWidget()
            line = QHBoxLayout(row)
            line.setContentsMargins(0, 0, 0, 0)
            for box, tip in ((thickness, tr("Wall thickness")), (height, tr("Wall height")),
                             (angle, tr("Corner angle with the previous wall"))):
                box.setToolTip(tip)
                line.addWidget(box, 1)
            form.addRow(tr("Wall {number}: thickness, height, angle", number=number), row)
        self._build_slope(form)                  # stage BP4: a sloped ceiling (an attic)
        self.room_note = hint_label("")
        form.addRow(self.room_note)
        buttons = QHBoxLayout()
        self.room_button = QPushButton(tr("Create the room"))
        self.room_button.setObjectName("primary")
        self.room_button.setMinimumHeight(40)
        self.room_button.clicked.connect(self.apply_room)
        self.delete_room_button = QPushButton(tr("Delete the room"))
        self.delete_room_button.setObjectName("danger")
        self.delete_room_button.clicked.connect(lambda: self.delete_room())
        buttons.addWidget(self.room_button, 2)
        buttons.addWidget(self.delete_room_button, 1)
        form.addRow(buttons)

    def _build_slope(self, form: QFormLayout) -> None:
        """Stage BP4: one sloped ceiling over a wall: its knee-wall height and its angle (more come by commands)."""
        self.slope_check = QCheckBox(tr("Sloped ceiling (attic)"))
        self.slope_check.setToolTip(tr(HELP["slope"]))
        self.slope_check.toggled.connect(lambda *_: (self._slope_rows(), self._room_edited()))
        form.addRow(self.slope_check)
        row = QWidget()
        line = QHBoxLayout(row)
        line.setContentsMargins(0, 0, 0, 0)
        self.slope_wall = NoWheelCombo()
        for number in range(1, MAX_WALLS + 1):
            self.slope_wall.addItem(tr("Wall {number}", number=number), number)
        self.slope_wall.setToolTip(tr("The wall the slope starts on (its knee wall)"))
        self.slope_knee = self._number(*KNEE_HEIGHT, value=1000)
        self.slope_knee.setToolTip(tr("Knee-wall height"))
        self.slope_angle = NumberBox(SLOPE_ANGLE[0], SLOPE_ANGLE[1], 1, 1, " °")
        self.slope_angle.setValue(45)
        self.slope_angle.setToolTip(tr("Slope angle"))
        for widget in (self.slope_wall, self.slope_knee, self.slope_angle):
            line.addWidget(widget, 1)
        self.slope_wall.currentIndexChanged.connect(lambda *_: self._room_edited())
        self.slope_knee.valueChanged.connect(self._room_edited)
        self.slope_angle.valueChanged.connect(self._room_edited)
        self.slope_row = row
        form.addRow(tr("Over, knee wall, angle"), row)
        self._slope_rows()

    def _slope_rows(self) -> None:
        self._row(self.room_form, self.slope_row, self.slope_check.isChecked())

    def _slopes(self, count: int) -> tuple:
        """The room's slopes as the form says: the one edited here, the others (given by commands) kept."""
        current = self.room()
        kept = tuple(s for s in (current.slopes if current else ())[1:] if s.wall <= count)
        if not self.slope_check.isChecked():
            return ()
        wall = min(self.slope_wall.currentData() or 1, count)
        first = Slope(wall, self.slope_knee.value(), self.slope_angle.value())
        return (first,) + tuple(s for s in kept if s.wall != wall)

    def _build_openings(self, form: QFormLayout) -> None:
        form.addRow(self._help("opening"))
        self._needs_room(form)
        grid = QGridLayout()
        self.add_buttons: dict[str, QPushButton] = {}
        for index, kind in enumerate(("window", "door", "column")):
            button = QPushButton("＋ " + opening_name(kind))
            button.setMinimumHeight(38)
            button.clicked.connect(lambda _=False, k=kind: self.add_opening(k))
            self.add_buttons[kind] = button
            grid.addWidget(button, 0, index)
        self.other_kind = NoWheelCombo()
        for kind in OPENING_KINDS:
            if kind not in ("window", "door", "column"):
                self.other_kind.addItem(opening_name(kind), kind)
        grid.addWidget(self.other_kind, 1, 0, 1, 2)
        self.add_other = QPushButton("＋ " + tr("Add"))
        self.add_other.clicked.connect(lambda: self.add_opening(self.other_kind.currentData()))
        grid.addWidget(self.add_other, 1, 2)
        form.addRow(grid)
        self.opening_list = QListWidget()
        self.opening_list.setMaximumHeight(110)
        self.opening_list.currentItemChanged.connect(self._opening_clicked)
        form.addRow(self.opening_list)
        self.opening_wall = Segmented()
        for number in range(1, MAX_WALLS + 1):
            self.opening_wall.addItem(tr("Wall {number}", number=number), number)
        form.addRow(tr("On wall"), self.opening_wall)
        self.opening_boxes: dict[str, NumberBox] = {}
        self.opening_form = form
        for key, label in (("position", "From the start of the wall"), ("width", "Width"), ("height", "Height"),
                           ("elevation", "Sill height"), ("depth", "Depth")):
            box = self._number(0, 20000)
            self.opening_boxes[key] = box
            form.addRow(tr(label), NumberField(box))
            box.valueChanged.connect(self._opening_edited)
        self.opening_hinge = tiles("room_door_hinge", (("left", tr("Hinges on the left")),
                                                       ("right", tr("Hinges on the right"))), 2, compact=True)
        form.addRow(tr("Door hinges"), self.opening_hinge)
        self.opening_swing = tiles("room_door_swing", (("in", tr("Opens into the room")),
                                                       ("out", tr("Opens outwards"))), 2, compact=True)
        form.addRow(tr("Door opens"), self.opening_swing)
        for widget in (self.opening_wall, self.opening_hinge, self.opening_swing):
            widget.currentIndexChanged.connect(self._opening_edited)
        buttons = QHBoxLayout()
        self.opening_apply = QPushButton(tr("✓ Apply"))
        self.opening_apply.clicked.connect(self.apply_opening)
        self.opening_delete = QPushButton(tr("Delete"))
        self.opening_delete.setObjectName("danger")
        self.opening_delete.clicked.connect(self.delete_opening)
        buttons.addWidget(self.opening_apply, 2)
        buttons.addWidget(self.opening_delete, 1)
        form.addRow(buttons)

    def _build_appliances(self, form: QFormLayout) -> None:
        # November 2026: a gallery of pictures and standard sizes; where it goes is worked out before anything
        # changes (services.kitchen.plan_appliance) and said in one line, a refusal with a button for each fix.
        form.addRow(self._help("appliance"))
        self.kind_choice = kitchen_tiles("appliance_kind", tuple((kind, kind_name(kind)) for kind in KIND_ORDER), 5,
                                         compact=True)
        self.kind_choice.setCurrentIndex(self.kind_choice.findData(self.kind))
        self.kind_buttons = dict(zip(KIND_ORDER, self.kind_choice.buttons()))
        self.kind_choice.currentIndexChanged.connect(lambda *_: self._kind_changed(self.kind_choice.currentData()))
        form.addRow(self.kind_choice)
        self.type_choice = ModelGallery()
        self.type_choice.currentIndexChanged.connect(lambda *_: self._model_changed())
        form.addRow(self.type_choice)
        self.variant_choice = tiles("appliance_place", tuple((key, variant_name(key)) for key in (
            "base", "tall", "wall", "slot", "worktop")), 5, compact=True)
        self.variant_choice.currentIndexChanged.connect(lambda *_: self._type_changed())
        form.addRow(tr("Where"), self.variant_choice)
        self.host_choice = NoWheelCombo()
        self.host_choice.setToolTip(tr("A new cabinet at the next free place, or a cabinet of the kitchen it fits "
                                       "into (the selected one first)."))
        self.host_choice.currentIndexChanged.connect(lambda *_: self._type_changed())
        form.addRow(tr("Put it"), self.host_choice)
        self.appliance_wall = Segmented()
        self.appliance_wall.addItem(tr("wall|Automatic"), "auto")
        for number in range(1, MAX_WALLS + 1):
            self.appliance_wall.addItem(str(number), number)
        form.addRow(tr("Wall"), self.appliance_wall)
        self.appliance_auto = QCheckBox(tr("Next free place on the wall"))
        self.appliance_auto.setChecked(True)
        self.appliance_offset = self._number(0, 20000)
        self.appliance_offset_field = NumberField(self.appliance_offset)
        form.addRow(self.appliance_auto)
        form.addRow(tr("From the start of the wall"), self.appliance_offset_field)
        self.appliance_auto.toggled.connect(lambda *_: self._type_changed())
        self.appliance_wall.currentIndexChanged.connect(lambda *_: self._type_changed())
        self.appliance_note = hint_label("")
        form.addRow(self.appliance_note)
        self.fix_row = QWidget()
        fixes = QHBoxLayout(self.fix_row)
        fixes.setContentsMargins(0, 0, 0, 0)
        self.fix_buttons: list[QPushButton] = []
        for _ in range(3):
            button = QPushButton()
            button.setToolTip(tr("Chooses this instead; then press Add."))
            button.clicked.connect(lambda _=False, b=button: self._use_fix(b.property("fix") or {}))
            self.fix_buttons.append(button)
            fixes.addWidget(button, 1)
        form.addRow(self.fix_row)
        self.add_appliance_button = QPushButton(tr("＋ Add appliance"))
        self.add_appliance_button.setObjectName("primary")
        self.add_appliance_button.setMinimumHeight(42)
        self.add_appliance_button.clicked.connect(self.add_appliance)
        form.addRow(self.add_appliance_button)
        form.addRow(QLabel(tr("Appliances in the project")))
        self.appliance_list = QListWidget()
        self.appliance_list.setMaximumHeight(120)
        form.addRow(self.appliance_list)
        self.appliance_form = form
        self.appliance_plan: AppliancePlan | None = None
        self.appliance_refusal: Refusal | None = None

    # ------------------------------------------------------------------ the smart kitchen (November 2026)
    def _build_planner(self, form: QFormLayout) -> None:
        form.addRow(self._help("planner"))
        self._needs_room(form)
        self.plan_wall = Segmented()
        for number in range(1, MAX_WALLS + 1):
            self.plan_wall.addItem(tr("Wall {number}", number=number), number)
        form.addRow(tr("Wall"), self.plan_wall)
        self.plan_mode = tiles("plan_mode", (("smart", tr("Fill it smartly")), ("modules", tr("Module by module"))), 2,
                               compact=True)
        form.addRow(tr("How"), self.plan_mode)
        self.plan_wants: dict[str, QCheckBox] = {}
        for key, text in PLAN_WANTS.items():
            box = QCheckBox(tr(text))
            box.setChecked(True)
            box.toggled.connect(lambda *_: self._plan_changed(reset=True))
            self.plan_wants[key] = box
            form.addRow(box)
        self.plan_preview = hint_label("")
        form.addRow(self.plan_preview)
        buttons = QWidget()
        row = QHBoxLayout(buttons)
        row.setContentsMargins(0, 0, 0, 0)
        self.plan_other = QPushButton(tr("↻ Another suggestion"))
        self.plan_other.clicked.connect(self.next_plan)
        self.plan_button = QPushButton(tr("＋ Fill the wall"))
        self.plan_button.setObjectName("primary")
        self.plan_button.setMinimumHeight(42)
        self.plan_button.clicked.connect(self.apply_plan)
        row.addWidget(self.plan_other)
        row.addWidget(self.plan_button, 1)
        form.addRow(buttons)
        self.module_grid = QWidget()
        grid = QGridLayout(self.module_grid)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(4)
        self.module_buttons: dict[str, QPushButton] = {}
        for index, key in enumerate(MODULES):
            button = QPushButton("＋ " + module_name(key))
            button.setMinimumHeight(34)
            button.clicked.connect(lambda _=False, k=key: self.add_module(k))
            self.module_buttons[key] = button
            grid.addWidget(button, index // 2, index % 2)
        form.addRow(self.module_grid)
        self.module_width = NoWheelCombo()
        self.module_width.addItem(tr("Usual width"), 0.0)
        for width in (300, 400, 450, 500, 600, 800, 900):
            self.module_width.addItem(f"{width} mm", float(width))
        form.addRow(tr("Width"), self.module_width)
        self.module_above = QCheckBox(tr("A wall cabinet above it (a hood above the hob)"))
        self.module_above.setChecked(True)
        form.addRow(self.module_above)
        self.plan_triangle = hint_label("")
        form.addRow(self.plan_triangle)
        for widget in (self.plan_wall, self.plan_mode):
            widget.currentIndexChanged.connect(lambda *_: self._plan_changed(reset=True))
        self.plan_form = form
        self.plan_seed = 0
        self.plan = None

    def _plan_changed(self, reset: bool = False) -> None:
        """The suggestion for the wall chosen (worked out again whenever the kitchen changes), and the work triangle."""
        if reset:
            self.plan_seed = 0
        room = self.room()
        smart = self.plan_mode.currentData() == "smart"
        for box in self.plan_wants.values():
            self._row(self.plan_form, box, smart)
        for widget in (self.plan_preview, self.plan_other.parentWidget()):
            self._row(self.plan_form, widget, smart)
        for widget in (self.module_grid, self.module_width, self.module_above):
            self._row(self.plan_form, widget, not smart)
        self.plan = None
        found = triangle(self.models())
        self.plan_triangle.setText(found.text() if found else "")
        if room is None:
            self.plan_preview.setText("")          # the step's first line says what to do
            self.controls()
            return
        self.plan_wall.set_available(set(range(1, len(room.walls) + 1)))
        if self.plan_wall.currentData() > len(room.walls):
            self.plan_wall.setCurrentIndex(0)
        if smart:
            try:
                self.plan = plan_wall(room, self.models(), self.plan_wall.currentData(), self.style(), self.types(),
                                      self.wants(), self.plan_seed)
            except ValueError as exc:
                self.plan_preview.setText(str(exc))
                self.controls()
                return
            lines = [self.plan.summary() or tr("Nothing to add on this wall.")] + self.plan.notes
            found = triangle(planned_models(room, self.plan, self.models()))
            if found is not None:
                lines.append(found.text())
            self.plan_preview.setText("\n".join(lines))
        self.controls()

    def wants(self) -> tuple[str, ...]:
        return tuple(key for key in WANTS if self.plan_wants[key].isChecked())

    def next_plan(self) -> None:
        """Another good arrangement: the next seed that gives a different one (a few tries)."""
        current = self.plan.summary() if self.plan else ""
        for _ in range(12):
            self.plan_seed += 1
            self._plan_changed()
            if self.plan is None or self.plan.summary() != current:
                break

    def apply_plan(self) -> None:
        room = self.room()
        if room is None or self.plan is None or not self.plan.units:
            return
        units = self.plan.items(room, (m.get("label", "") for m in self.models()))
        self.app._dispatch("kitchen_create", {"document": self.app.document, "room": None, "units": units,
                                              "title": "Fill a wall"})

    def add_module(self, key: str) -> None:
        room = self.room()
        if room is None:
            self.app._message(tr("Create the room first (step 2)."), False)
            return
        try:
            units = module_units(room, self.models(), self.plan_wall.currentData(), key, self.style(), self.types(),
                                 self.module_width.currentData(), self.module_above.isChecked())
        except ValueError as exc:
            self.app._message(str(exc), False)
            return
        self.app._dispatch("kitchen_create", {"document": self.app.document, "room": None, "units": units,
                                              "title": "Add a kitchen module"})

    def _build_free_runs(self, form: QFormLayout) -> None:
        """K+: an island facing a run, or a peninsula off the end of a run; a few boxes that stop at what fits."""
        form.addRow(self._help("island"))
        self.free_kind = tiles("free_kind", tuple((key, tr(name)) for key, name in FREE_KINDS.items()), 2)
        form.addRow(tr("What"), self.free_kind)
        self.free_wall = Segmented()
        for number in range(1, MAX_WALLS + 1):
            self.free_wall.addItem(tr("Wall {number}", number=number), number)
        form.addRow(tr("Facing the run on"), self.free_wall)
        self.free_length = self._number(*ISLAND_LENGTH, step=100, value=1800)
        self.free_length_field = NumberField(self.free_length)
        form.addRow(tr("Length (the cabinets)"), self.free_length_field)
        self.free_aisle = self._number(WALKWAY, 3000, step=50, value=WORK_AISLE)
        self.free_aisle.setToolTip(tr("From the front edge of the run's worktop to the island's: at least 1000 mm "
                                      "where you work (1200 mm for two cooks), 900 mm to walk past."))
        self.free_aisle_field = NumberField(self.free_aisle)
        form.addRow(tr("Walkway to the run"), self.free_aisle_field)
        self.free_seating = tiles("free_seating", ((SEATING, tr("Seating side ({overhang} mm)",
                                                               overhang=f"{SEATING:g}")), (0.0, tr("No seating"))), 2,
                                  compact=True, look=bool)
        form.addRow(tr("Back side"), self.free_seating)
        for widget in (self.free_kind, self.free_wall, self.free_seating):
            widget.currentIndexChanged.connect(lambda *_: self._free_changed())
        for box in (self.free_length, self.free_aisle):
            box.valueChanged.connect(lambda *_: self.controls())
        self.free_note = hint_label("")
        form.addRow(self.free_note)
        self.free_button = QPushButton(tr("＋ Add island"))
        self.free_button.setObjectName("primary")
        self.free_button.setMinimumHeight(42)
        self.free_button.clicked.connect(self.add_free_run)
        form.addRow(self.free_button)
        self.free_form = form
        self._free_fits = False

    def _free_changed(self) -> None:
        """The boxes stop at what fits the room: length, walkway; nothing is offered where nothing fits."""
        room = self.room()
        kind = self.free_kind.currentData()
        island = kind == "island"
        self.free_button.setText(tr("＋ Add island") if island else tr("＋ Add peninsula"))
        label = row_label(self.free_form, self.free_wall)
        if label is not None:
            label.setText(tr("Facing the run on") if island else tr("At the end of the run on"))
        self._row(self.free_form, self.free_aisle_field, island)
        self._free_fits = False
        if room is None:
            self.free_note.setText(tr("Create the room first (step 2)."))
            self.controls()
            return
        self.free_wall.set_available(set(range(1, len(room.walls) + 1)))
        if self.free_wall.currentData() > len(room.walls):
            self.free_wall.setCurrentIndex(0)
        wall = self.free_wall.currentData()
        models = self.models()
        seating = float(self.free_seating.currentData())
        style = self.style()
        try:
            first = free_run_units(style, 900.0, seating, kind)[0]
        except ValueError as exc:
            self.free_note.setText("⚠ " + str(exc))
            self.controls()
            return
        depth = first.outer_back + first.front_thickness + first.worktop_overhang + seating
        if island:
            if island_in_front(room, models, wall):
                self.free_note.setText("⚠ " + tr("Wall {wall} already has an island in front of it.", wall=wall))
                self.controls()
                return
            longest, widest = island_limits(room, models, style, wall, seating)
            if not longest:
                self.free_note.setText("⚠ " + tr("There is no room for an island in front of wall {wall}: it needs "
                                                  "{aisle} mm of walkway on every side.", wall=wall,
                                                  aisle=f"{WALKWAY:g}"))
                self.controls()
                return
            self._limit(self.free_length, ISLAND_LENGTH[0], min(ISLAND_LENGTH[1], longest))
            self._limit(self.free_aisle, WALKWAY, widest)
            self.free_note.setText(tr("Up to {length} mm long; the walkway to the run {low}–{high} mm (1000 mm or "
                                      "more where you work).", length=f"{self.free_length.maximum():g}",
                                      low=f"{WALKWAY:g}", high=f"{widest:g}"))
        else:
            last, _ = run_end(room, models, wall)
            if last is None:
                self.free_note.setText("⚠ " + tr("Wall {wall} has no run of base cabinets for a peninsula to start "
                                                  "from.", wall=wall))
                self.controls()
                return
            corner = peninsula_corner(style, first)
            longest = peninsula_room(room, models, wall, corner.width + corner.outer_right)
            if not longest:
                self.free_note.setText("⚠ " + tr("There is no room for a peninsula at the end of the run on wall "
                                                  "{wall}.", wall=wall))
                self.controls()
                return
            self._limit(self.free_length, ISLAND_LENGTH[0], min(ISLAND_LENGTH[1], longest))
            self.free_note.setText(tr("A {corner} mm blind corner cabinet ends the run; the peninsula turns off it, up "
                                      "to {length} mm long.", corner=f"{corner.width:g}",
                                      length=f"{self.free_length.maximum():g}"))
        self._free_fits = True
        self.controls()

    @staticmethod
    def _limit(box: NumberBox, low: float, high: float) -> None:
        box.blockSignals(True)
        box.setRange(low, max(low, high))
        box.blockSignals(False)

    def free_units(self) -> list[dict[str, Any]]:
        """The units of the island or peninsula the section describes (spec, label, placement)."""
        room = self.room()
        style = self.style()
        wall = self.free_wall.currentData()
        seating = float(self.free_seating.currentData())
        if self.free_kind.currentData() == "island":
            units = island_units(room, self.models(), style, wall, self.free_length.value(), self.free_aisle.value(),
                                 seating)
        else:
            units = peninsula_units(room, self.models(), style, wall, self.free_length.value(), seating)
        taken = {m.get("label", "") for m in self.models()}
        for unit in units:         # numbered after the cabinets already there, one after the other
            base = unit["label"].rsplit(" ", 1)[0] if unit["label"][-1].isdigit() else unit["label"]
            unit["label"] = self._label(base, taken)
            taken.add(unit["label"])
        return units

    def add_free_run(self) -> None:
        if self.room() is None:
            self.app._message(tr("Create the room first (step 2)."), False)
            return
        try:
            units = self.free_units()
        except ValueError as exc:
            self.app._message(str(exc), False)
            return
        island = self.free_kind.currentData() == "island"
        self.app._dispatch("kitchen_create", {"document": self.app.document, "room": None, "units": units,
                                              "title": "Add island" if island else "Add peninsula"})

    # ------------------------------------------------------------------ handles, hinges, accessories (November 2026)
    def _build_hardware(self, form: QFormLayout) -> None:
        """The hardware of the selected cabinet or of every cabinet, each choice by its picture with what it changes;
        the accessories the selected cabinet can take. Only what changed is applied (one Undo step)."""
        form.addRow(self._help("hardware"))
        self.hw_scope = Segmented()
        self.hw_scope.addItem(tr("The selected cabinet"), "one")
        self.hw_scope.addItem(tr("Every cabinet"), "all")
        self.hw_scope.currentIndexChanged.connect(lambda *_: self._load_hardware())
        form.addRow(self.hw_scope)
        self.hw_target = hint_label("")
        form.addRow(self.hw_target)
        self.hw_form = form
        self.hw_rows: dict[str, list[QWidget]] = {}

        def row(group: str, widget: QWidget, label: str = "") -> QWidget:
            form.addRow(label, widget) if label else form.addRow(widget)
            self.hw_rows.setdefault(group, []).append(widget)
            return widget

        row("handle", self._subhead(tr("Handles")))
        self.hw_handle = row("handle", tiles("handle_type", tuple((key, handle_name(key)) for key in HANDLE_TYPES), 5,
                                             compact=True))
        self.hw_handle_gallery = row("handle", HandleGallery())
        self.hw_handle_note = row("handle", hint_label(""))
        row("hinge", self._subhead(tr("Hinges")))
        self.hw_hinge = row("hinge", NoWheelCombo(), tr("Hinge system"))
        self.hw_hinge_note = row("hinge", hint_label(tr(HINGE_EFFECT)))
        row("runner", self._subhead(tr("Drawer runners")))
        self.hw_runner_mount = row("runner", tiles("runner_mount", tuple((key, mount_name(key)) for key in MOUNTS), 3,
                                                   compact=True))
        self.hw_runner = row("runner", NoWheelCombo(), tr("Drawer runner system"))
        self.hw_runner_note = row("runner", hint_label(tr(RUNNER_EFFECT)))
        row("accessory", self._subhead(tr("Accessories")))
        self.hw_corner = row("corner", tiles("corner_fitting", tuple((k, tr(v)) for k, v in CORNER_TEXTS.items()), 3,
                                             compact=True), tr("Corner fitting"))
        self.hw_basket = row("basket", kitchen_tiles("basket_place", tuple((k, tr(v)) for k, v in BASKET_TEXTS.items()),
                                                     3, compact=True), tr("Pull-out baskets"))
        self.hw_flap = row("flap", tiles("hinge_side", tuple((k, tr(v)) for k, v in FLAP_TEXTS.items()), 3,
                                         compact=True), tr("The door opens"))
        self.hw_accessory_note = row("accessory", hint_label(""))
        self.hw_not_yet = row("accessory", hint_label(tr(NOT_YET)))
        self.hw_apply = QPushButton()
        self.hw_apply.setObjectName("primary")
        self.hw_apply.setMinimumHeight(40)
        self.hw_apply.clicked.connect(self.apply_hardware)
        form.addRow(self.hw_apply)
        self._hw_dirty: set[str] = set()
        self._hw_loaded: tuple = ()
        for group, widget in (("handle", self.hw_handle), ("handle", self.hw_handle_gallery),
                              ("hinge", self.hw_hinge), ("runner", self.hw_runner), ("corner", self.hw_corner),
                              ("basket", self.hw_basket), ("flap", self.hw_flap)):
            widget.currentIndexChanged.connect(lambda *_, g=group, w=widget: self._hardware_edited(g, w))
        self.hw_runner_mount.currentIndexChanged.connect(lambda *_: self._runner_mount_chosen())

    def _hw_target_model(self) -> dict[str, Any] | None:
        """The selected cabinet when the step is for it (an appliance slot has no hardware)."""
        if self.hw_scope.currentData() != "one":
            return None
        name = self.app.selected
        model = next((m for m in self.models() if m.get("name") == name), None)
        if model is None or Cabinet.of(model["parameters"]).is_gap:
            return None
        return model

    def _hw_models(self) -> list[dict[str, Any]]:
        """The cabinets the step changes: the selected one, or every cabinet of the kitchen."""
        if self.hw_scope.currentData() == "one":
            model = self._hw_target_model()
            return [model] if model is not None else []
        return [m for m in self.models() if not Cabinet.of(m["parameters"]).is_gap]

    @staticmethod
    def _most(values: list, default: Any) -> Any:
        from collections import Counter
        return Counter(values).most_common(1)[0][0] if values else default

    def _fill_systems(self, combo: NoWheelCombo, kind: str, key: str, mount: str | None = None) -> None:
        """The catalogue's systems of a kind (runners: of one mount; Freeniture's standard runs on the sides)."""
        combo.blockSignals(True)
        combo.clear()
        if mount in (None, "side"):
            combo.addItem(tr("Freeniture standard (no maker)"), "")
        systems = self.app.catalog.systems(kind)
        for system in sorted(systems, key=lambda s: (s.brand.casefold(), s.title.casefold())):
            if mount is None or system.mount == mount:
                combo.addItem(system.title, system.key)
        if key and combo.findData(key) < 0:
            found = find_system(systems, key)
            combo.addItem(found.title if found is not None else key, key)
        combo.setCurrentIndex(max(0, combo.findData(key)))
        combo.blockSignals(False)

    def _load_hardware(self) -> None:
        """Show the selected cabinet's hardware (or the kitchen's most usual) and the rows that apply to it."""
        models = self._hw_models()
        target = self._hw_target_model()
        self._hw_loaded = (self.hw_scope.currentData(), self.app.selected, id(self.app.project))
        self._hw_dirty = set()
        specs = [Cabinet.of(m["parameters"]) for m in models]
        fronts = [s for s in specs if s.has_fronts]
        doors = [s for s in specs if s.door_count and not s.sliding]
        drawers = [s for s in specs if s.drawer_count or s.gap_drawers or s.space_drawers]
        handle = self._most([s.handle_type for s in fronts], "bar")
        model = self._most([s.handle_model for s in fronts if s.handle_type == handle and s.handle_model], "")
        hinge = self._most([s.hinge_system.key if s.hinge_system is not None else "" for s in doors], "")
        runner = self._most([s.runner_system.key if s.runner_system is not None else "" for s in drawers], "")
        runner_found = find_system(self.app.catalog.systems("runner"), runner) if runner else None
        mount = runner_found.mount if runner_found is not None else "side"
        widgets = (self.hw_handle, self.hw_handle_gallery, self.hw_runner_mount, self.hw_corner, self.hw_basket,
                   self.hw_flap)
        for widget in widgets:
            widget.blockSignals(True)
        try:
            self.hw_handle.setCurrentIndex(max(0, self.hw_handle.findData(handle)))
            if handle in HANDLE_DEFAULTS:
                self.hw_handle_gallery.select(model if model in HANDLE_MODELS and HANDLE_MODELS[model].kind == handle
                                              else HANDLE_DEFAULTS[handle])
            self.hw_runner_mount.setCurrentIndex(max(0, self.hw_runner_mount.findData(mount)))
            spec = Cabinet.of(target["parameters"]) if target is not None else None
            if spec is not None:
                self.hw_corner.set_available({"none", "carousel"} if spec.corner_type == "l_shape" else
                                             {"none", "magic"} if spec.corner_type == "blind" else {"none"})
                self.hw_corner.setCurrentIndex(max(0, self.hw_corner.findData(spec.corner_fitting)))
                self.hw_basket.setCurrentIndex(self.hw_basket.findData(self._basket_state(spec)))
                self.hw_flap.setCurrentIndex(max(0, self.hw_flap.findData(spec.hinge_side)))
        finally:
            for widget in widgets:
                widget.blockSignals(False)
        self._fill_systems(self.hw_hinge, "hinge", hinge)
        self._fill_systems(self.hw_runner, "runner", runner, mount)
        self._hardware_rows(models, target)
        self._hardware_notes()
        self.controls()

    @staticmethod
    def _basket_state(spec: Cabinet) -> str:
        baskets = [t for t in spec.gap_fittings if t.endswith(":basket")]
        if not baskets:
            return "none"
        return "every" if len(baskets) == len(spec.gaps()) > 1 else "bottom"

    @staticmethod
    def _basket_offered(spec: Cabinet) -> bool:
        """A cabinet with shelves behind a door, whose spaces have room for a basket."""
        if spec.is_corner or spec.has_niche or not spec.door_count or spec.sliding or not spec.gaps():
            return False
        try:
            replace(spec, gap_fittings=(f"{1000 + 1}:basket",))
        except ValueError:
            return False
        return True

    def _hardware_rows(self, models: list[dict[str, Any]], target: dict[str, Any] | None) -> None:
        one = self.hw_scope.currentData() == "one"
        specs = [Cabinet.of(m["parameters"]) for m in models]
        shown = {"handle": any(s.has_fronts for s in specs),
                 "hinge": any(s.door_count and not s.sliding for s in specs),
                 "runner": any(s.drawer_count or s.gap_drawers or s.space_drawers for s in specs)}
        spec = Cabinet.of(target["parameters"]) if target is not None else None
        shown["corner"] = spec is not None and spec.corner_type in ("l_shape", "blind")
        shown["basket"] = spec is not None and self._basket_offered(spec)
        shown["flap"] = spec is not None and target is not None and row_of(target) == "wall" and \
            spec.door_count == 1 and spec.bay_count == 1 and not spec.is_corner and not spec.sliding
        shown["accessory"] = spec is not None
        if spec is None and one:
            self.hw_target.setText(tr("Click a cabinet in the 3D view or in the list of cabinets, or choose 'Every "
                                      "cabinet' for the same hardware on the whole kitchen."))
        elif spec is None:
            self.hw_target.setText(tr("{count} cabinets. The accessories are chosen cabinet by cabinet.",
                                      count=len(models)) if models else tr("No cabinets yet."))
        else:
            self.hw_target.setText(tr("{cabinet} · {width} × {height} × {depth} mm", cabinet=target.get("label", ""),
                                      width=f"{spec.width:g}", height=f"{spec.height:g}", depth=f"{spec.depth:g}"))
        for group, widgets in self.hw_rows.items():
            for widget in widgets:
                self._row(self.hw_form, widget, bool(shown.get(group)))
        handle = self.hw_handle.currentData()
        self._row(self.hw_form, self.hw_handle_gallery, shown["handle"] and handle in HANDLE_DEFAULTS)
        self.sections[self.hardware_section].set_summary(
            target.get("label", "") if target is not None else tr("every cabinet") if not one and models else "")

    def _hardware_notes(self) -> None:
        self.hw_handle_note.setText(tr(HANDLE_EFFECTS[self.hw_handle.currentData()]))
        target = self._hw_target_model()
        spec = Cabinet.of(target["parameters"]) if target is not None else None
        notes = []
        if spec is not None and spec.corner_type in ("l_shape", "blind"):
            notes.append(tr(CORNER_EFFECTS[self.hw_corner.currentData()]))
        if spec is not None and self._basket_offered(spec):
            notes.append(tr(BASKET_EFFECTS[self.hw_basket.currentData()]))
        if spec is not None and not self.hw_flap.isHidden():
            notes.append(tr(FLAP_EFFECTS[self.hw_flap.currentData()]))
        self.hw_accessory_note.setText(" ".join(notes))

    def _hardware_edited(self, group: str, widget: Any) -> None:
        if widget is self.hw_handle_gallery:            # a picture clicked: its kind is the handle's kind
            kind = HANDLE_MODELS[self.hw_handle_gallery.currentData()].kind
            if self.hw_handle.currentData() != kind:
                self.hw_handle.blockSignals(True)
                self.hw_handle.setCurrentIndex(self.hw_handle.findData(kind))
                self.hw_handle.blockSignals(False)
        elif widget is self.hw_handle and self.hw_handle.currentData() in HANDLE_DEFAULTS:
            kind = self.hw_handle.currentData()
            if HANDLE_MODELS[self.hw_handle_gallery.currentData()].kind != kind:
                self.hw_handle_gallery.select(HANDLE_DEFAULTS[kind])
        self._hw_dirty.add(group)
        self._row(self.hw_form, self.hw_handle_gallery,
                  not self.hw_handle.isHidden() and self.hw_handle.currentData() in HANDLE_DEFAULTS)
        self._hardware_notes()
        self.controls()

    def _runner_mount_chosen(self) -> None:
        """Another kind of runner: the systems of that kind, the first chosen (Freeniture's standard runs on the
        sides)."""
        self._fill_systems(self.hw_runner, "runner", "", self.hw_runner_mount.currentData())
        self._hw_dirty.add("runner")
        self._hardware_notes()
        self.controls()

    def hardware_values(self) -> dict[str, Any]:
        """The fields the changed choices set (only the groups the user touched)."""
        values: dict[str, Any] = {}
        dirty = self._hw_dirty
        if "handle" in dirty:
            kind = self.hw_handle.currentData()
            values["handle_type"] = kind
            if kind in HANDLE_DEFAULTS:
                key = self.hw_handle_gallery.currentData()
                values["handle_model"] = key
                values["handle_finish"] = ""
                if kind == "bar":
                    values["handle_spacing"] = picture_spacing(key)
            else:
                values["handle_model"] = values["handle_finish"] = ""
        if "hinge" in dirty:
            key = self.hw_hinge.currentData() or ""
            values["hinge_system"] = self.app.catalog.system("hinge", key) if key else None
        if "runner" in dirty:
            key = self.hw_runner.currentData() or ""
            values["runner_system"] = self.app.catalog.system("runner", key) if key else None
        return values

    def _accessory_values(self, spec: Cabinet) -> dict[str, Any]:
        values: dict[str, Any] = {}
        if "corner" in self._hw_dirty and spec.corner_type in ("l_shape", "blind"):
            fitting = self.hw_corner.currentData()
            values["corner_fitting"] = fitting
            if fitting != "none":
                values["shelf_count"] = 0                 # the fitting brings its own trays
        if "basket" in self._hw_dirty and self._basket_offered(spec):
            where = self.hw_basket.currentData()
            kept = tuple(t for t in spec.gap_fittings if not t.endswith(":basket"))
            gaps = sorted(spec.gaps(), key=lambda g: (g[1], g[0]))
            chosen = [] if where == "none" else [g for g in gaps if g[1] == 1] if where == "bottom" else gaps
            values["gap_fittings"] = kept + tuple(f"{(bay + 1) * 1000 + gap}:basket" for bay, gap, *_ in chosen)
        if "flap" in self._hw_dirty:
            values["hinge_side"] = self.hw_flap.currentData()
        return values

    def apply_hardware(self) -> None:
        """The changed choices on the cabinets of the step: one Undo step; a cabinet that cannot take them is named
        with the reason and left as it is."""
        models = self._hw_models()
        if not models or not self._hw_dirty:
            return
        changed, refused = hardware_changes(models, self.hardware_values())
        target = self._hw_target_model()
        if target is not None:
            base = changed[0][1] if changed else Cabinet.of(target["parameters"])
            extra = self._accessory_values(base)
            if extra:
                try:
                    new = replace(base, **extra)
                except ValueError as exc:
                    refused.append((target.get("label", ""), str(exc)))
                else:
                    changed = [(target, new)]
        for label, reason in refused[:3]:
            self.app._message(tr("{cabinet} is left as it is: {reason}", cabinet=label, reason=reason), False)
        if not changed:
            if not refused:
                self.app._message(tr("Nothing to change: the cabinets already have this hardware."), True)
            return
        units = [{"name": model["name"], "spec": asdict(new)} for model, new in changed]
        if self.app._dispatch("units_change", {"document": self.app.document, "name": self.app.selected,
                                               "title": "Change hardware", "units": units}):
            self.app._message(tr("Hardware changed on {count} cabinets.", count=len(units)), True)

    # ------------------------------------------------------------------ the worktop (November 2026)
    def _build_worktop(self, form: QFormLayout) -> None:
        from mobilya.domain.cabinet import MAX_WORKTOP_OVERHANG, WORKTOP_RANGE
        form.addRow(self._help("worktop"))
        self.worktop_empty = fields.Note("")
        form.addRow(self.worktop_empty)
        self.worktop_material = NoWheelCombo()
        self.worktop_material.setEditable(True)
        form.addRow(tr("Worktop material"), self.worktop_material)
        self.worktop_thickness = self._number(*WORKTOP_RANGE, step=1, value=38)
        form.addRow(tr("Thickness"), NumberField(self.worktop_thickness))
        self.worktop_overhang = self._number(0, MAX_WORKTOP_OVERHANG, step=5, value=20)
        self.worktop_overhang.setToolTip(tr("How far the worktop reaches past the door fronts."))
        form.addRow(tr("Past the fronts"), NumberField(self.worktop_overhang))
        self.worktop_note = fields.Note("")
        form.addRow(self.worktop_note)
        self.worktop_button = QPushButton()
        self.worktop_button.setObjectName("primary")
        self.worktop_button.setMinimumHeight(40)
        self.worktop_button.clicked.connect(self.apply_worktop)
        form.addRow(self.worktop_button)
        self.worktop_form = form
        self.worktop_material.currentTextChanged.connect(lambda *_: self.controls())
        for box in (self.worktop_thickness, self.worktop_overhang):
            box.valueChanged.connect(lambda *_: self.controls())

    def worktop_models(self) -> list[dict[str, Any]]:
        """The cabinets the worktop lies on (the base cabinets with a worktop)."""
        return [m for m in self.models() if Cabinet.of(m["parameters"]).worktop_thickness]

    def _fill_worktop(self) -> None:
        models = self.worktop_models()
        specs = [Cabinet.of(m["parameters"]) for m in models]
        for widget in (self.worktop_material, self.worktop_thickness, self.worktop_overhang):
            widget.blockSignals(True)
        try:
            self.worktop_material.clear()
            self.worktop_material.addItems([material_label(n) for n in self.app.catalog.material_names()])
            material = material_label(self._most([s.worktop_material for s in specs], self.style().worktop_material))
            if self.worktop_material.findText(material) < 0:
                self.worktop_material.addItem(material)
            self.worktop_material.setCurrentText(material)
            self.worktop_thickness.setValue(self._most([float(s.worktop_thickness) for s in specs], 38.0))
            self.worktop_overhang.setValue(self._most([float(s.worktop_overhang) for s in specs], 20.0))
        finally:
            for widget in (self.worktop_material, self.worktop_thickness, self.worktop_overhang):
                widget.blockSignals(False)
        self.worktop_empty.setText("" if models else tr("No base cabinet has a worktop yet: fill a wall (step 4) or add "
                                                        "a sink, a hob or a base cabinet first."))
        for widget in (self.worktop_material, self.worktop_thickness.parentWidget(),
                       self.worktop_overhang.parentWidget(), self.worktop_button):
            self._row(self.worktop_form, widget, bool(models))
        labels = {m["name"]: m.get("label", m["name"]) for m in models}
        cuts = [tr("{what} in {cabinet}", what=tr("Sink") if s.cutout == "sink" else tr("Hob"),
                   cabinet=labels[m["name"]]) for m, s in zip(models, specs) if s.cutout != "none"]
        thicknesses = {float(s.worktop_thickness) for s in specs}
        lines = [tr("On {count} base cabinets.", count=len(models))] if models else []
        if len(thicknesses) > 1 or len({s.worktop_material for s in specs}) > 1:
            lines.append(tr("They differ now; applying makes them all the same."))
        if cuts:
            lines.append(tr("Cut-outs: {list}.", list=", ".join(cuts)))
        self.worktop_note.setText(" ".join(lines))
        self.sections[self.worktop_section].set_summary(
            f"{i18n.number(self.worktop_thickness.value())} mm · {self.worktop_material.currentText()}" if models
            else tr("no worktop yet"))

    def worktop_changes(self) -> list[tuple[dict[str, Any], Cabinet]]:
        values = {"worktop_material": material_typed(self.worktop_material.currentText().strip()),
                  "worktop_thickness": self.worktop_thickness.value(),
                  "worktop_overhang": self.worktop_overhang.value()}
        result = []
        for model in self.worktop_models():
            spec = Cabinet.of(model["parameters"])
            new = replace(spec, **values)
            if new != spec:
                result.append((model, new))
        return result

    def apply_worktop(self) -> None:
        if not self.worktop_material.currentText().strip():
            return
        try:
            changed = self.worktop_changes()
        except ValueError as exc:
            self.app._message(str(exc), False)
            return
        if changed:
            self.app._dispatch("units_change", {"document": self.app.document, "name": self.app.selected,
                                                "title": "Change kitchen units",
                                                "units": [{"name": m["name"], "spec": asdict(new)}
                                                          for m, new in changed]})

    def _build_checks(self, form: QFormLayout) -> None:
        form.addRow(self._help("checks"))
        self.check_list = QListWidget()
        self.check_list.setWordWrap(True)
        self.check_list.setMinimumHeight(90)
        self.check_list.currentItemChanged.connect(lambda *_: self._check_selected())
        form.addRow(self.check_list)
        buttons = QHBoxLayout()
        self.fix_button = QPushButton(tr("Fix this"))
        self.fix_button.clicked.connect(self.fix_selected)
        self.fix_all_button = QPushButton(tr("Fit every run to its wall"))
        self.fix_all_button.setObjectName("primary")
        self.fix_all_button.clicked.connect(self.fix_all)
        buttons.addWidget(self.fix_button, 1)
        buttons.addWidget(self.fix_all_button, 2)
        form.addRow(buttons)

    def _build_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        top = QHBoxLayout()
        self.view_choice = NoWheelCombo()
        self.view_choice.currentIndexChanged.connect(lambda *_: self._draw())
        top.addWidget(QLabel(tr("View")))
        top.addWidget(self.view_choice)
        top.addStretch()
        self.pdf_button = QPushButton(tr("Room drawing PDF"))
        self.pdf_button.setObjectName("primary")
        self.pdf_button.setToolTip(tr("The plan and every wall seen from the room, A4 landscape at a true scale."))
        self.pdf_button.clicked.connect(self.export_pdf)
        self.install_button = QPushButton(tr("Installation drawing PDF"))
        self.install_button.setToolTip(tr("For the fitter on site: the units numbered in installation order, running "
                                          "dimensions from the corner, heights from the floor, the hanging rail, the "
                                          "service points and the installation sheet."))
        self.install_button.clicked.connect(self.export_install_pdf)
        self.csv_button = QPushButton(tr("Appliance list CSV"))
        self.csv_button.clicked.connect(self.export_csv)
        self.techdraw_button = QPushButton(tr("TechDraw page"))
        self.techdraw_button.setToolTip(tr("A native FreeCAD drawing page of the room: the plan and every wall (and "
                                           "island) seen from the room, at one standard scale, with a title block."))
        self.techdraw_button.clicked.connect(self.create_techdraw)
        top.addWidget(self.pdf_button)
        top.addWidget(self.install_button)
        top.addWidget(self.techdraw_button)
        top.addWidget(self.csv_button)
        layout.addLayout(top)
        splitter = QSplitter(Qt.Orientation.Vertical)
        self.view = RoomView()
        splitter.addWidget(self.view)
        lower = QTabWidget()
        appliances = QWidget()
        lower_layout = QVBoxLayout(appliances)
        lower_layout.addWidget(hint_label(tr("The appliances are bought, not made: they are not in the cut list, the "
                                             "sheet plan or the cost. Their grey stand-ins are in 3D, the drawings "
                                             "and STEP.")))
        headers = [tr("Cabinet"), tr("Part ID"), tr("Appliance"), tr("Size (mm)"), tr("Fits in"), tr("Note")]
        self.appliance_table = QTableWidget(0, len(headers))
        self.appliance_table.setHorizontalHeaderLabels(headers)
        self.appliance_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.appliance_table.verticalHeader().setVisible(False)
        self.appliance_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.appliance_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        lower_layout.addWidget(self.appliance_table, 1)
        self.warning_label = QLabel("")
        self.warning_label.setObjectName("warning")
        self.warning_label.setWordWrap(True)
        lower_layout.addWidget(self.warning_label)
        lower.addTab(appliances, tr("Appliance list"))
        catalogue = QWidget()
        lower_layout = QVBoxLayout(catalogue)
        catalogue_row = QHBoxLayout()
        catalogue_row.addWidget(QLabel(tr("Appliance catalogue (double-click a size to change it)")))
        catalogue_row.addStretch()
        self.copy_type_button = QPushButton(tr("Add my own model"))
        self.copy_type_button.setToolTip(tr("Copies the selected model; change its name and sizes."))
        self.copy_type_button.clicked.connect(self.copy_type)
        self.save_types_button = QPushButton(tr("Save catalogue"))
        self.save_types_button.setToolTip(tr("Your sizes are kept on this computer; updates never overwrite them."))
        self.save_types_button.clicked.connect(self.save_types)
        catalogue_row.addWidget(self.copy_type_button)
        catalogue_row.addWidget(self.save_types_button)
        lower_layout.addLayout(catalogue_row)
        self.catalogue = QTableWidget(0, len(CATALOGUE_COLUMNS))
        self.catalogue.setHorizontalHeaderLabels([tr(c) for c in CATALOGUE_COLUMNS])
        self.catalogue.verticalHeader().setVisible(False)
        self.catalogue.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.catalogue.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.catalogue.itemChanged.connect(self._catalogue_edited)
        lower_layout.addWidget(self.catalogue, 1)
        lower.addTab(catalogue, tr("Appliance catalogue"))
        splitter.addWidget(lower)
        splitter.setSizes([440, 300])
        layout.addWidget(splitter, 1)
        self._fill_catalogue()
        return tab

    # ------------------------------------------------------------------ mode
    def set_mode(self, mode: str) -> None:
        # November 2026: the cabinet steps' splitter stays empty while the kitchen is shown and took half the panel's
        # height; it goes away with them, so the kitchen's steps get the whole height. The same on the bound part page
        # (November 2026: it left an empty band under the furniture type).
        splitter = getattr(self.app, "tree_splitter", None)
        if splitter is not None:
            splitter.setVisible(mode == "cabinet")
        if mode not in ("cabinet", "room"):
            return
        self.mode = mode
        room = mode == "room"
        self.page.setVisible(room)
        if room:
            self.app.cabinet_page.setVisible(False)
            self.app.tabs.setCurrentWidget(self.tab)
            self.refresh()
        self.app._controls()

    # ------------------------------------------------------------------ room
    def _shape_changed(self) -> None:
        shape = self.shape.currentData()
        count = len(SHAPE_WALLS[shape])
        room = self.room()
        if not self._loading and (room is None or room.shape != shape):
            for (field, *_), length in zip(self.wall_rows, SHAPE_WALLS[shape]):
                if room is None:
                    field.box.blockSignals(True)
                    field.box.setValue(length)
                    field.box.blockSignals(False)
        for number, (field, thickness, height, angle) in enumerate(self.wall_rows, 1):
            visible = number <= count
            self._row(self.room_form, field, visible)
            self._row(self.room_form, thickness.parentWidget(), visible and self.expert.isChecked())
            angle.setEnabled(number > 1 and shape != "galley")
        self._row(self.room_form, self.galley_field, shape == "galley")
        self._room_edited()

    @staticmethod
    def _row(form: QFormLayout, widget: QWidget, visible: bool) -> None:
        set_row_visible(form, widget, visible)

    def draft_room(self) -> Room:
        """The room as the form describes it; the openings of walls that stay are kept."""
        shape = self.shape.currentData()
        count = len(SHAPE_WALLS[shape])
        walls = tuple(Wall(field.box.value(), thickness.value(), height.value(),
                           angle.value() if number > 1 and shape != "galley" else 90.0)
                      for number, (field, thickness, height, angle) in enumerate(self.wall_rows[:count], 1))
        current = self.room()
        openings = tuple(o for o in (current.openings if current else ()) if o.wall <= count)
        origin = current.origin if current else self._origin()
        return Room(walls, "galley" if shape == "galley" else "chain", self.galley_width.value(), origin, openings,
                    shape, self._slopes(count))

    def _origin(self) -> tuple[float, float]:
        """A new room in a project with cabinets: wall 1 behind the cabinets standing along X."""
        backs, lefts = [], []
        for model in self.models():
            spec = Cabinet.of(model["parameters"])
            placement = model.get("placement", {})
            if abs(float(placement.get("rotation", 0.0)) % 360) < 1e-6 and row_of(model) == "floor":
                backs.append(float(placement.get("y", 0.0)) + spec.depth)
                lefts.append(float(placement.get("x", 0.0)) - spec.filler_left)
        return (min(lefts), max(backs)) if backs else (0.0, 0.0)

    def _room_edited(self, *_: Any) -> None:
        if self._loading:
            return
        self._room_dirty = True
        self._update_room_note()
        self.controls()

    def _update_room_note(self) -> None:
        try:
            room = self.draft_room()
        except ValueError as exc:
            self.room_note.setObjectName("error")
            self.room_note.setText("⚠ " + str(exc))
        else:
            current = self.room()
            dropped = len(current.openings) - len(room.openings) if current else 0
            text = tr("{count} openings on walls that go away will be deleted.", count=dropped) if dropped > 0 else ""
            self.room_note.setObjectName("warning" if text else "hint")
            self.room_note.setText(text)
        self.room_note.style().unpolish(self.room_note)
        self.room_note.style().polish(self.room_note)

    def _load_room(self, room: Room | None) -> None:
        self._loading = True
        try:
            if room is not None:
                self.shape.setCurrentIndex(max(0, self.shape.findData(room.shape)))
                for (field, thickness, height, angle), wall in zip(self.wall_rows, room.walls):
                    for box, value in ((field.box, wall.length), (thickness, wall.thickness),
                                       (height, wall.height), (angle, wall.angle)):
                        box.blockSignals(True)
                        box.setValue(value)
                        box.blockSignals(False)
                self.galley_width.blockSignals(True)
                self.galley_width.setValue(room.galley_width)
                self.galley_width.blockSignals(False)
                slope = room.slopes[0] if room.slopes else None          # stage BP4
                for widget in (self.slope_check, self.slope_wall, self.slope_knee, self.slope_angle):
                    widget.blockSignals(True)
                self.slope_check.setChecked(slope is not None)
                if slope is not None:
                    self.slope_wall.setCurrentIndex(max(0, self.slope_wall.findData(slope.wall)))
                    self.slope_knee.setValue(slope.knee)
                    self.slope_angle.setValue(slope.angle)
                for widget in (self.slope_check, self.slope_wall, self.slope_knee, self.slope_angle):
                    widget.blockSignals(False)
                self._slope_rows()
                for number, (field, *_) in enumerate(self.wall_rows, 1):
                    ends = [o.span()[1] for o in room.openings if o.wall == number]
                    field.box.setMinimum(max([WALL_LENGTH[0], *ends]))
        finally:
            self._loading = False
        self._shape_changed()
        self._room_dirty = False
        self._update_room_note()

    def apply_room(self) -> None:
        try:
            room = self.draft_room()
        except ValueError as exc:
            self.app._message(str(exc), False)
            return
        current = self.room()
        if current is None and not self.room_exists():
            self.app._dispatch("room_create", {"document": self.app.document, "room": room.to_json(),
                                               "label": tr("Kitchen")})
            return
        moves = room_moves(current, room, self.models()) if current is not None else []
        self.app._dispatch("room_update", {"document": self.app.document, "name": self.app.selected,
                                           "room": room.to_json(), "moves": moves})

    def delete_room(self, confirm: bool = True) -> None:
        if not self.room_exists():
            return
        if confirm:
            answer = fields.ask(self.app._dialog_parent(), tr("Delete the room"),
                                          tr("Delete the walls, windows and doors? The cabinets stay where they are; "
                                             "FreeCAD's Undo can bring the room back."), danger=True)
            if not answer:
                return
        self.app._dispatch("room_delete", {"document": self.app.document, "name": self.app.selected})

    # ------------------------------------------------------------------ openings
    def add_opening(self, kind: str) -> None:
        room = self.room()
        if room is None:
            self.app._message(tr("Create the room first (step 2)."), False)
            return
        wall = self.opening_wall.currentData() if self.opening_wall.currentData() <= len(room.walls) else 1
        try:
            opening = new_opening(room, kind, wall)
            updated = room.with_opening(opening)
        except ValueError as exc:
            self.app._message(str(exc), False)
            return
        self.selected_opening = opening.id
        self._update_room(updated)

    def _update_room(self, room: Room) -> None:
        self.app._dispatch("room_update", {"document": self.app.document, "name": self.app.selected,
                                           "room": room.to_json(), "moves": []})

    def _opening_clicked(self, current: QListWidgetItem | None, _previous: Any = None) -> None:
        if current is None:
            return
        self.selected_opening = current.data(Qt.ItemDataRole.UserRole)
        self._load_opening()

    def _load_opening(self) -> None:
        room = self.room()
        opening = next((o for o in room.openings if o.id == self.selected_opening), None) if room else None
        widgets = [*self.opening_boxes.values(), self.opening_wall, self.opening_hinge, self.opening_swing]
        for widget in widgets:
            widget.blockSignals(True)
        try:
            if opening is not None:
                self.opening_wall.set_available(set(range(1, len(room.walls) + 1)))
                self.opening_wall.setCurrentIndex(self.opening_wall.findData(opening.wall))
                for key, box in self.opening_boxes.items():
                    box.setRange(0, 20000)
                    box.setValue(getattr(opening, key))
                self.opening_hinge.setCurrentIndex(self.opening_hinge.findData(opening.hinge))
                self.opening_swing.setCurrentIndex(self.opening_swing.findData(opening.swing))
        finally:
            for widget in widgets:
                widget.blockSignals(False)
        self._opening_rows(opening)
        self._opening_ranges()

    @staticmethod
    def opening_fields(kind: str) -> dict[str, bool]:
        """Which sizes an opening of this kind asks for."""
        marker = kind in MARKER_KINDS
        return {"width": bool(kind) and not marker, "height": kind in ("window", "door", "niche", "boxout"),
                "elevation": kind in ("window", "niche", "boxout") or marker,
                "depth": kind in ("column", "niche", "boxout"), "position": bool(kind)}

    def _opening_rows(self, opening: Opening | None) -> None:
        kind = opening.kind if opening else ""
        marker = kind in MARKER_KINDS
        rows = self.opening_fields(kind)
        for key, visible in rows.items():
            self._row(self.opening_form, self.opening_boxes[key].parentWidget(), visible)
        label = row_label(self.opening_form, self.opening_boxes["elevation"].parentWidget())
        if label is not None and kind:
            label.setText(tr(ELEVATION_LABELS.get(kind, "Height")))
        label = row_label(self.opening_form, self.opening_boxes["position"].parentWidget())
        if label is not None:
            label.setText(tr("Centre from the start of the wall") if marker else tr("From the start of the wall"))
        for widget in (self.opening_hinge, self.opening_swing):
            self._row(self.opening_form, widget, kind == "door")
        self._row(self.opening_form, self.opening_wall, bool(opening))

    def _opening_ranges(self) -> None:
        """Sizes that do not fit the wall are not offered: the boxes stop at what fits."""
        room = self.room()
        if room is None:
            return
        wall = room.walls[min(self.opening_wall.currentData(), len(room.walls)) - 1]
        boxes = self.opening_boxes
        for box in boxes.values():
            box.blockSignals(True)
        try:
            boxes["width"].setRange(50, wall.length)
            boxes["position"].setRange(0, max(0.0, wall.length - boxes["width"].value()))
            kind = next((o.kind for o in room.openings if o.id == self.selected_opening), "")
            boxes["height"].setRange(0 if kind == "boxout" else 50, wall.height)      # a box-out: 0 = to the ceiling
            boxes["elevation"].setRange(0, max(0.0, wall.height - boxes["height"].value()))
            boxes["depth"].setRange(10, 2000)
        finally:
            for box in boxes.values():
                box.blockSignals(False)

    def _opening_edited(self, *_: Any) -> None:
        if not self._loading:
            self._opening_ranges()
            self.controls()

    def draft_opening(self) -> Opening | None:
        room = self.room()
        if room is None or self.selected_opening is None:
            return None
        current = next((o for o in room.openings if o.id == self.selected_opening), None)
        if current is None:
            return None
        shown = self.opening_fields(current.kind)
        values = {key: box.value() for key, box in self.opening_boxes.items() if shown[key]}
        door = current.kind == "door"
        return replace(current, wall=self.opening_wall.currentData(),
                       hinge=self.opening_hinge.currentData() if door else current.hinge,
                       swing=self.opening_swing.currentData() if door else current.swing, **values)

    def apply_opening(self) -> None:
        room = self.room()
        try:
            opening = self.draft_opening()
            if room is None or opening is None:
                return
            updated = room.with_opening(opening)
        except ValueError as exc:
            self.app._message(str(exc), False)
            return
        self._update_room(updated)

    def delete_opening(self) -> None:
        room = self.room()
        if room is None or self.selected_opening is None:
            return
        updated = room.without_opening(self.selected_opening)
        self.selected_opening = None
        self._update_room(updated)

    # ------------------------------------------------------------------ appliances
    def _kind_changed(self, kind: str | None = None) -> None:
        """Another kind of appliance: its models with their pictures and standard sizes, the first one chosen."""
        self.kind = kind or self.kind
        if self.kind_choice.currentData() != self.kind:
            self.kind_choice.blockSignals(True)
            self.kind_choice.setCurrentIndex(self.kind_choice.findData(self.kind))
            self.kind_choice.blockSignals(False)
        picture = kitchen_icon("appliance_kind", self.kind)
        self.type_choice.blockSignals(True)
        self.type_choice.clear()
        for appliance in self.types():
            if appliance.kind == self.kind:
                self.type_choice.add_model(picture, f"{appliance.title}\n{self._sizes(appliance)}", appliance.key,
                                           appliance.title)
        self.type_choice.setCurrentIndex(0 if self.type_choice.count() else -1)
        self.type_choice.blockSignals(False)
        self.type_choice.fit()
        self._model_changed()

    @staticmethod
    def _sizes(appliance: ApplianceType) -> str:
        """The standard sizes of a model in one line: the appliance, and the slot, niche or cut-out it needs."""
        size = " × ".join(i18n.number(v) for v in (appliance.width, appliance.height, appliance.depth)) + " mm"
        if appliance.mount == "cutout":
            fit = tr("cut-out {width} × {depth}", width=i18n.number(appliance.cutout[0]),
                     depth=i18n.number(appliance.cutout[1]))
        elif appliance.mount == "niche":
            fit = tr("niche {low}–{high}", low=i18n.number(appliance.niche_height[0]),
                     high=i18n.number(appliance.niche_height[1]))
        else:
            fit = tr("slot {width}", width=i18n.number(appliance.slot_width))
        return f"{size} · {fit}"

    def _model_changed(self) -> None:
        """Another appliance: start from where a beginner puts it (the first variant)."""
        appliance = self.current_type()
        if appliance is not None:
            self.variant_choice.blockSignals(True)
            self.variant_choice.set_available(set(variants(appliance)))
            self.variant_choice.setCurrentIndex(self.variant_choice.findData(variants(appliance)[0]))
            self.variant_choice.blockSignals(False)
        self._type_changed()

    def current_type(self) -> ApplianceType | None:
        key = self.type_choice.currentData()
        return next((a for a in self.types() if a.key == key), None)

    def _type_changed(self) -> None:
        """Where the chosen appliance goes, worked out now: the rows that apply, the sentence of what Add does, or
        why it cannot go there with a button for each fix."""
        appliance = self.current_type()
        room = self.room()
        self.appliance_plan, self.appliance_refusal = None, None
        if appliance is None:
            self.appliance_note.setText("")
            self._show_fixes(())
            self.controls()
            return
        allowed = set(variants(appliance))
        self.variant_choice.blockSignals(True)
        self.variant_choice.set_available(allowed)
        self.variant_choice.blockSignals(False)
        self._fill_hosts(appliance)
        new = not self.host_choice.currentData()
        # Only when there is a cabinet to put it into: a single "a new cabinet" is no choice.
        self._row(self.appliance_form, self.host_choice, self.host_choice.count() > 1)
        self._row(self.appliance_form, self.variant_choice, new and len(allowed) > 1)
        on_walls = room is not None and new
        self._row(self.appliance_form, self.appliance_wall, on_walls)
        self.appliance_wall.set_available({"auto", *range(1, len(room.walls) + 1)} if room else {"auto"})
        self._row(self.appliance_form, self.appliance_auto, on_walls)
        self._row(self.appliance_form, self.appliance_offset_field,
                  on_walls and not self.appliance_auto.isChecked() and self.appliance_wall.currentData() != "auto")
        wall = self.appliance_wall.currentData() if room is not None else "auto"
        offset = None if self.appliance_auto.isChecked() or wall == "auto" else self.appliance_offset.value()
        try:
            self.appliance_plan = plan_appliance(room, self.models(), self.types(), appliance,
                                                 self.variant_choice.currentData() if new else None, wall, offset,
                                                 self.host_choice.currentData() or None, self.style())
        except Refusal as exc:
            self.appliance_refusal = exc
        self._unit_error = str(self.appliance_refusal) if self.appliance_refusal else ""
        if self.appliance_refusal is not None:
            note = "⚠ " + str(self.appliance_refusal)
            self._show_fixes(self.appliance_refusal.fixes)
        else:
            plan = self.appliance_plan
            note = "→ " + plan.text()
            if plan.host is None:
                note += "\n" + self._appliance_note(appliance, plan.spec)
            self._show_fixes(())
        self.appliance_note.setText(note)
        self.add_appliance_button.setText(tr("✓ Put it into {cabinet}", cabinet=self.appliance_plan.label)
                                          if self.appliance_plan is not None and self.appliance_plan.host is not None
                                          else tr("＋ Add appliance"))
        self.controls()

    def _show_fixes(self, fixes: tuple) -> None:
        for button, fix in zip(self.fix_buttons, (*fixes, None, None, None)):
            button.setVisible(fix is not None)
            if fix is not None:
                button.setText(fix.text)
                button.setProperty("fix", fix.args())
        self._row(self.appliance_form, self.fix_row, bool(fixes))

    def _use_fix(self, values: dict[str, Any]) -> None:
        """A fix chosen: the step shows it (another wall, another model, a new cabinet); Add then adds it."""
        if "appliance" in values:
            self.type_choice.setCurrentIndex(self.type_choice.findData(values["appliance"]))
        if "host" in values:
            self.host_choice.setCurrentIndex(max(0, self.host_choice.findData(values["host"] or "")))
        if "wall" in values:
            self.appliance_wall.setCurrentIndex(max(0, self.appliance_wall.findData(values["wall"])))
        if "offset" in values:
            self.appliance_auto.setChecked(True)
        self._type_changed()

    def _appliance_note(self, appliance: ApplianceType, spec: Cabinet) -> str:
        if appliance.mount == "cutout":
            return tr("Cut-out {width} × {depth} mm in the worktop; only cabinets where it fits are offered.",
                      width=f"{appliance.cutout[0]:g}", depth=f"{appliance.cutout[1]:g}")
        if appliance.mount == "niche":
            return tr("An appliance cabinet {width} mm wide is made with a {height} mm niche (needs "
                      "{low}–{high} mm), an air gap at the back and the fronts round it.",
                      width=f"{spec.width:g}", height=f"{appliance.niche_default:g}",
                      low=f"{appliance.niche_height[0]:g}", high=f"{appliance.niche_height[1]:g}")
        if appliance.integrated:
            return tr("A {slot} mm slot with a decor front panel and the plinth in front; the worktop runs over it.",
                      slot=f"{appliance.slot_width:g}")
        if appliance.under_counter:
            return tr("A {slot} mm slot under the worktop.", slot=f"{appliance.slot_width:g}")
        return tr("A {slot} mm slot in the run.", slot=f"{appliance.slot_width:g}")

    def _fill_hosts(self, appliance: ApplianceType) -> None:
        """A new cabinet, or the cabinets the appliance fits into (the selected one first): a worktop for a hob or a
        sink, a cabinet for a built-in oven, microwave or fridge."""
        models = {m["name"]: m for m in self.models()}
        current = self.host_choice.currentData()
        self.host_choice.blockSignals(True)
        self.host_choice.clear()
        # A hob goes over the oven when there is one; otherwise a new cabinet is made for it (a sink always gets
        # its own); any other cabinet where it fits is one click away.
        self.host_choice.addItem(tr("A new cabinet for it"), "")
        hosts = appliance_hosts(models.values(), appliance, self.style())
        selected = self.app.selected
        for name in sorted(hosts, key=lambda n: n != selected):
            label = models[name].get("label", name)
            self.host_choice.addItem(tr("{cabinet} (selected)", cabinet=label) if name == selected else label, name)
        ovens = [name for name in hosts if appliance.kind == "hob" and
                 "oven" in Cabinet(**models[name]["parameters"]).niche_appliances]
        index = self.host_choice.findData(current) if current else -1
        if index < 0:
            index = self.host_choice.findData(ovens[0]) if ovens else 0
        self.host_choice.setCurrentIndex(index)
        self.host_choice.blockSignals(False)

    def _label(self, label: str, taken: set | None = None) -> str:
        taken = {m.get("label", "") for m in self.models()} if taken is None else taken
        number = 1
        while f"{label} {number}" in taken:
            number += 1
        return f"{label} {number}"

    def add_appliance(self) -> None:
        """What the step said: a new unit at its place, or the cabinet chosen changed (one Undo step)."""
        self._type_changed()
        plan = self.appliance_plan
        if plan is None:
            if self.appliance_refusal is not None:
                self.app._message(str(self.appliance_refusal), False)
            return
        if plan.host is not None:
            model = plan.host
            self.app._dispatch("update", {"document": self.app.document, "name": model["name"],
                                          "spec": asdict(plan.spec), "label": model.get("label"),
                                          "placement": model.get("placement")})
            return
        self.app._dispatch("create", {"document": self.app.document, "spec": asdict(plan.spec), "label": plan.label,
                                      "placement": plan.placement})

    # ------------------------------------------------------------------ checks
    def _check_selected(self) -> None:
        self.controls()

    def selected_finding(self) -> Finding | None:
        item = self.check_list.currentItem()
        if item is None:
            return None
        index = item.data(Qt.ItemDataRole.UserRole)
        return self.findings[index] if index is not None and index < len(self.findings) else None

    def _apply_fix(self, chosen: list[Finding]) -> None:
        changes = [change for finding in chosen for change in finding.changes]
        if not changes:
            return
        try:
            moved = apply_changes(self.models(), changes, self.room())
        except ValueError as exc:
            self.app._message(str(exc), False)
            return
        self._done = [f.done for f in chosen if f.done]
        fitting = all(f.code.startswith("fit_") for f in chosen)
        self.app._dispatch("units_change", {
            "document": self.app.document, "name": self.app.selected,
            "title": "Fit run to wall" if fitting else "Change kitchen units",
            "units": [{"name": model["name"], "spec": parameters, "placement": placement}
                      for model, parameters, placement in moved]})

    def fix_selected(self) -> None:
        finding = self.selected_finding()
        if finding is not None and finding.fixable:
            self._apply_fix([finding])

    def fix_all(self) -> None:
        chosen, units = [], set()
        for finding in self.findings:
            # One fix per unit at a time: two gaps beside one cabinet are fitted one after the other.
            if finding.fixable and finding.code.startswith("fit_") and finding.subject not in units:
                chosen.append(finding)
                units.add(finding.subject)
        self._apply_fix(chosen)

    # ------------------------------------------------------------------ app hooks
    def on_result(self, result: dict[str, Any]) -> None:
        kind = result["kind"]
        if kind == "units_change":
            for text in self._done:
                self.app._message(text, True)
        self._done = []
        if kind in ("room_create", "room_update", "room_delete", "kitchen_create", "new_project", "open", "select"):
            self._room_dirty = False        # the form follows the room in the model again
        if self.room_stale():
            self.app._message(tr("The walls are out of date (the room was changed in FreeCAD): press 'Apply room "
                                 "changes' in 'Kitchen' to rebuild them."), False)
        self.refresh()

    def room_stale(self) -> bool:
        return bool(((self.app.project or {}).get("room") or {}).get("stale")) and self.app.document is not None

    def refresh(self) -> None:
        room = self.room()
        if not self._room_dirty:
            self._load_room(room)
        self._fill_openings(room)
        self._fill_appliances()
        self._fill_checks(room)
        self._fill_views(room)
        self._draw()
        count = len(room.walls) if room else 0
        self.app.form.set_walls(count)
        self._type_changed()
        self._free_changed()
        self._plan_changed()
        self._fill_worktop()
        self._load_hardware()
        for note in self.room_notes:
            note.setText("" if room is not None else "→ " + tr(NEEDS_ROOM))
        self.controls()

    def _fill_openings(self, room: Room | None) -> None:
        self.opening_list.blockSignals(True)
        self.opening_list.clear()
        for opening in (room.openings if room else ()):
            start, end = opening.span()
            text = tr("{name} · wall {wall} · {position} mm", name=opening.name, wall=opening.wall,
                      position=f"{opening.position:g}")
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, opening.id)
            self.opening_list.addItem(item)
            if opening.id == self.selected_opening:
                self.opening_list.setCurrentItem(item)
        if room is None or self.selected_opening not in {o.id for o in room.openings}:
            self.selected_opening = None
        self.opening_list.blockSignals(False)
        self._load_opening()

    def _fill_appliances(self) -> None:
        models = self.models()
        code = self.app.project_code()
        rows = appliance_rows(models, self.types(), code)
        labels = {m["name"]: m.get("label", m["name"]) for m in models}
        self.appliance_list.clear()
        for row in rows:
            item = QListWidgetItem(f"{row.appliance}  ·  {labels.get(row.unit, row.unit)}")
            item.setIcon(kitchen_icon("appliance_kind", row.kind) or QListWidgetItem().icon())
            self.appliance_list.addItem(item)
        if not rows:
            empty = QListWidgetItem(tr("No appliances yet."))
            empty.setFlags(Qt.ItemFlag.NoItemFlags)
            self.appliance_list.addItem(empty)
        self.sections[self.appliance_section].set_summary(
            tr("{count} appliances", count=len(rows)) if rows else tr("none yet"))
        self.appliance_table.setRowCount(len(rows))
        for index, row in enumerate(rows):
            cells = [labels.get(row.unit, row.unit), row.unit_id, row.appliance, row.size, row.fit, row.note]
            for column, text in enumerate(cells):
                self.appliance_table.setItem(index, column, QTableWidgetItem(text))

    def _fill_checks(self, room: Room | None) -> None:
        try:
            self.findings = findings(room, self.models(), self.types())
        except (ValueError, KeyError):
            LOG.exception("Kitchen checks failed")
            self.findings = []
        self.check_list.clear()
        for index, finding in enumerate(self.findings):
            mark = "🔧 " if finding.fixable else ("ⓘ " if finding.code in ("fit_play", "fit_space") else "⚠ ")
            item = QListWidgetItem(mark + finding.message)
            item.setData(Qt.ItemDataRole.UserRole, index)
            self.check_list.addItem(item)
        if not self.findings:
            item = QListWidgetItem("✓ " + (tr("No problems found in the kitchen.") if self.models() or room
                                           else tr("Nothing to check yet.")))
            self.check_list.addItem(item)
        warnings = [f.message for f in self.findings if not f.code.startswith("fit_")]
        self.warning_label.setText("\n".join("⚠ " + w for w in warnings[:6]))
        self.sections[self.checks_section].set_summary(
            tr("{count} to look at", count=len(self.findings)) if self.findings
            else tr("all good") if self.models() or room else tr("Nothing to check yet."))

    def _fill_views(self, room: Room | None) -> None:
        current = self.view_choice.currentData()
        self.view_choice.blockSignals(True)
        self.view_choice.clear()
        self.view_choice.addItem(tr("Plan"), "plan")
        for number in range(1, (len(room.walls) if room else 0) + 1):
            self.view_choice.addItem(tr("Wall {number}", number=number), number)
        for index, run in enumerate(free_runs(room, self.models()) if room else []):
            self.view_choice.addItem(tr("Island {number}", number=index + 1) if run.kind == "island"
                                     else tr("Peninsula {number}", number=index + 1), f"run:{index}")
        index = self.view_choice.findData(current)
        self.view_choice.setCurrentIndex(index if index >= 0 else 0)
        self.view_choice.blockSignals(False)

    def _draw(self) -> None:
        self.view.set_data(self.room(), self.models(), self.view_choice.currentData() or "plan")

    def controls(self) -> None:
        app = self.app
        ready = app.cad is not None and not app._busy
        room = self.room()
        try:
            self.draft_room()
            valid = True
        except ValueError:
            valid = False
        exists = self.room_exists()
        self.room_button.setText(tr("Create the room") if not exists else tr("✓ Apply room changes"))
        self.room_button.setEnabled(ready and valid and (not exists or self._room_dirty or self.room_stale()))
        self.delete_room_button.setEnabled(ready and exists)
        for button in [*self.add_buttons.values(), self.add_other]:
            button.setEnabled(ready and room is not None)
        has_opening = room is not None and self.selected_opening is not None
        try:
            draft = self.draft_opening()
            changed = draft is not None and draft != room.opening(self.selected_opening)
            if draft is not None:
                room.with_opening(draft)
        except (ValueError, StopIteration):
            changed = False
        self.opening_apply.setEnabled(ready and has_opening and changed)
        self.opening_delete.setEnabled(ready and has_opening)
        self.add_appliance_button.setEnabled(ready and self.current_type() is not None and not self._unit_error)
        if getattr(self, "_hw_loaded", None) is not None and self._hw_loaded and \
                self._hw_loaded[:2] != (self.hw_scope.currentData(), app.selected):
            self._load_hardware()                     # another cabinet clicked: its hardware (this calls back here)
            return
        one = self.hw_scope.currentData() == "one"
        self.hw_apply.setText(tr("✓ Apply to {cabinet}", cabinet=(self._hw_target_model() or {}).get("label", ""))
                              if one else tr("✓ Apply to every cabinet ({count})", count=len(self._hw_models())))
        self.hw_apply.setEnabled(ready and bool(self._hw_dirty) and bool(self._hw_models()))
        self.hw_apply.setVisible(bool(self._hw_models()))
        try:
            worktop = bool(self.worktop_changes())
        except ValueError:
            worktop = False
        count = len(self.worktop_models())
        self.worktop_button.setText(tr("✓ Apply to every worktop ({count} cabinets)", count=count))
        self.worktop_button.setEnabled(ready and worktop and bool(self.worktop_material.currentText().strip()))
        if hasattr(self, "free_button"):
            self.free_button.setEnabled(ready and room is not None and self._free_fits)
        if self.mode == "room":
            # The cabinet form is hidden: its toolbar commands (Add cabinet, Apply…) wait for cabinet mode.
            for button in (app.create_button, app.update_button, app.duplicate_button, app.delete_button):
                button.setEnabled(False)
        finding = self.selected_finding()
        self.fix_button.setEnabled(ready and finding is not None and finding.fixable)
        self.fix_all_button.setEnabled(ready and any(f.fixable and f.code.startswith("fit_") for f in self.findings))
        for button in self.template_buttons.values():
            button.setEnabled(ready)
        has_room = ready and self.room() is not None
        self.plan_button.setEnabled(has_room and bool(getattr(self, "plan", None) and self.plan.units))
        self.plan_other.setEnabled(has_room)
        for button in self.module_buttons.values():
            button.setEnabled(has_room)
        offline = bool(room is not None or self.models())
        self.pdf_button.setEnabled(offline)
        self.install_button.setEnabled(offline)         # without a room it says, in one sentence, that it needs one
        self.techdraw_button.setEnabled(ready and room is not None and _techdraw_available())
        self.csv_button.setEnabled(bool(appliance_rows(self.models(), self.types())))
        self.sections[1].set_summary(self._room_summary(room))
        self.sections[2].set_summary(tr("{count} openings", count=len(room.openings)) if room else tr("no room yet"))

    @staticmethod
    def _room_summary(room: Room | None) -> str:
        if room is None:
            return tr("no room yet")
        lengths = " + ".join(i18n.number(w.length) for w in room.walls)
        return f"{shape_name(room.shape)} · {lengths} mm"

    def placement(self, spec: Cabinet, elevation: float, others: list[dict[str, Any]], wall: str | int,
                  offset: float | None) -> dict[str, float] | None:
        """Where the cabinet in the form goes in a room (None without a room or for a free placement)."""
        room = self.room()
        if room is None or wall == "free":
            return None
        return placement_for(room, others, spec, elevation, None if wall == "auto" else int(wall), offset)

    def load_wall(self, model: dict[str, Any] | None) -> None:
        """Show the wall and the offset of the selected cabinet in the form's position step."""
        room = self.room()
        if room is None or model is None:
            self.app.form.set_wall("auto")
            return
        found = attachment(room, model)
        if found is None:
            self.app.form.set_wall("free")
        else:
            self.app.form.set_wall(found.wall, found.offset)

    # ------------------------------------------------------------------ templates
    def use_template(self, key: str) -> None:
        try:
            room, units = kitchen_template(key, self.types(), self.style() if self.models() else None)
        except ValueError:          # the project's own sizes do not suit the template: the usual sizes do
            room, units = kitchen_template(key, self.types())
        document = self.app.document
        if document and (self.models() or self.room() is not None):
            answer = fields.ask(self.app._dialog_parent(), template_name(key),
                                          tr("This project already has cabinets or a room. Build the kitchen in a new "
                                             "project?"))
            if not answer:
                return
            document = None
        self.app._dispatch("kitchen_create", {"document": document, "room": room.to_json(), "units": units,
                                              "label": template_name(key)})

    # ------------------------------------------------------------------ outputs
    def export_pdf(self) -> None:
        path = self.app._save_name(tr("Room drawing PDF"), tr("room_drawing"), ".pdf", "PDF (*.pdf)")
        if path:
            self.export_pdf_path(path)

    def export_pdf_path(self, path: Path) -> None:
        from mobilya.ui.room_pdf import write_room_pdf
        if path.suffix.lower() != ".pdf":
            path = path.with_suffix(".pdf")
        units = unit_ids(self.models(), self.app.project_code())
        project = (self.app.project or {}).get("label", "")
        self.app._offline_export(lambda: write_room_pdf(self.room(), self.models(), path.resolve(), project, units,
                                                        self.types()),
                                 tr("Room drawing saved: {result}"), "")

    def export_install_pdf(self) -> None:
        if self.room() is None:
            from mobilya.services.installation import needs_room
            self.app._message(needs_room(), False)
            return
        path = self.app._save_name(tr("Installation drawing PDF"), tr("installation_drawing"), ".pdf", "PDF (*.pdf)")
        if path:
            self.export_install_pdf_path(path)

    def export_install_pdf_path(self, path: Path) -> None:
        """The installation drawing (montaj resmi): the fitter's sheet, the numbered plan and every wall."""
        from mobilya.ui.installation_pdf import write_installation_pdf
        if path.suffix.lower() != ".pdf":
            path = path.with_suffix(".pdf")
        units = unit_ids(self.models(), self.app.project_code())
        project = (self.app.project or {}).get("label", "")
        self.app._offline_export(lambda: write_installation_pdf(self.room(), self.models(), path.resolve(), project,
                                                                units, self.types()),
                                 tr("Installation drawing saved: {result}"), "")

    def create_techdraw(self) -> bool:
        """K+: the room as a native TechDraw page (one Undo step); FreeCAD exports it to PDF, SVG or DXF."""
        app = self.app
        return app._dispatch("techdraw", {**app._context(), "drawing": "room", "target": None,
                                          "project": (app.project or {}).get("label", ""),
                                          "code": app.project_code(), "author": app.prefs.get("label_company", "")})

    def export_csv(self) -> None:
        path = self.app._save_name(tr("Appliance list CSV"), tr("appliances"), ".csv", "CSV (*.csv)")
        if path:
            self.export_csv_path(path)

    def export_csv_path(self, path: Path) -> None:
        if path.suffix.lower() != ".csv":
            path = path.with_suffix(".csv")
        rows = appliance_rows(self.models(), self.types(), self.app.project_code())
        self.app._offline_export(lambda: export_appliance_csv(rows, path.resolve()),
                                 tr("Appliance list saved: {result}"), "")

    # ------------------------------------------------------------------ catalogue
    def _fill_catalogue(self) -> None:
        self.catalogue.blockSignals(True)
        types = sorted(self.types(), key=lambda a: (KINDS.index(a.kind), a.key))
        self.catalogue.setRowCount(len(types))
        for row, appliance in enumerate(types):
            niche = i18n.number(appliance.niche_default) if appliance.mount == "niche" else ""
            cutout = " × ".join(i18n.number(v) for v in appliance.cutout[:2]) if appliance.cutout else ""
            hood = appliance.kind == "hood"
            cells = [appliance.title, *(i18n.number(v) for v in (appliance.width, appliance.height, appliance.depth)),
                     i18n.number(appliance.slot_width) if appliance.mount == "gap" else "", niche, cutout,
                     i18n.number(appliance.duct) if hood else "",
                     "/".join(i18n.number(v) for v in appliance.above_hob) if hood else "",
                     "–".join(i18n.number(v) for v in appliance.chimney) if hood and appliance.mount == "gap" else ""]
            for column, text in enumerate(cells):
                item = QTableWidgetItem(text)
                item.setData(Qt.ItemDataRole.UserRole, appliance.key)
                editable = column in (1, 2, 3) or (column == 4 and appliance.mount == "gap") or \
                    (column == 5 and appliance.mount == "niche") or (column == 0 and "_own_" in appliance.key) or \
                    (column in (7, 8) and hood) or (column == 9 and hood and appliance.mount == "gap")
                if not editable:
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.catalogue.setItem(row, column, item)
        self.catalogue.blockSignals(False)

    def _catalogue_edited(self, item: QTableWidgetItem) -> None:
        key = item.data(Qt.ItemDataRole.UserRole)
        appliance = next((a for a in self.types() if a.key == key), None)
        if appliance is None:
            return
        text = item.text().strip().replace(",", ".")
        field = {0: "name", 1: "width", 2: "height", 3: "depth", 4: "slot", 5: "niche_default", 7: "duct",
                 8: "above_hob", 9: "chimney"}.get(item.column())
        try:
            if field in ("above_hob", "chimney"):        # K+: two sizes, "650/750" or "640–1100"
                value = tuple(float(v) for v in text.replace("–", "/").replace("-", "/").split("/") if v.strip())
            else:
                value = text if field == "name" else float(text)
        except ValueError:
            self.app._message(tr("Enter a size in mm (e.g. 600)."), False)
            QTimer.singleShot(0, self._fill_catalogue)
            return
        try:
            if field == "niche_default" and not appliance.niche_height[0] <= value <= appliance.niche_height[1]:
                low, high = appliance.niche_height
                changed = replace(appliance, niche_height=(min(low, value), max(high, value)), niche_default=value)
            else:
                changed = replace(appliance, **{field: value})
        except ValueError as exc:
            self.app._message(str(exc), False)
            QTimer.singleShot(0, self._fill_catalogue)
            return
        self.app.catalog = self.app.catalog.with_appliance(changed)
        self.app._catalog_dirty = True
        QTimer.singleShot(0, self._catalogue_changed)

    def _catalogue_changed(self) -> None:
        self._fill_catalogue()
        self._kind_changed()
        self.refresh()

    def copy_type(self) -> None:
        row = self.catalogue.currentRow()
        item = self.catalogue.item(row, 0) if row >= 0 else None
        appliance = next((a for a in self.types() if item and a.key == item.data(Qt.ItemDataRole.UserRole)), None)
        if appliance is None:
            self.app._message(tr("Select a model in the catalogue first."), False)
            return
        own = replace(appliance, key=copy_key(self.types(), appliance.kind),
                      name=tr("{name} (mine)", name=appliance.title))
        self.app.catalog = self.app.catalog.with_appliance(own)
        self.app._catalog_dirty = True
        self._catalogue_changed()

    def save_types(self) -> None:
        try:
            save_catalog(self.app.catalog, self.app.settings.catalog_overrides)
        except FurnitureError as exc:
            self.app._message(str(exc), False, alert=True)
            return
        except OSError:
            LOG.exception("Saving the appliance catalogue failed")
            self.app._message(tr("The prices could not be saved; is the user data folder writable?"), False)
            return
        self.app._catalog_dirty = False
        self.app._message(tr("Appliance catalogue saved: {path}", path=self.app.settings.catalog_overrides), True)


def _techdraw_available() -> bool:
    try:
        from mobilya.cad.techdraw import available
    except ImportError:          # pragma: no cover - the CAD layer is always there
        return False
    return available()
