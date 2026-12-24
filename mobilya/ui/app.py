"""The Freeniture panel (guided form, cabinet list) and the outputs view (drawings, lists, costs).

The controller owns two widgets: ``panel`` sits in a FreeCAD dock, ``outputs`` in a tab of
FreeCAD's main view area. Without FreeCAD (``cad=None``) everything except model changes still
works, which keeps the UI testable and the drawings/exports usable offline.
"""
from dataclasses import asdict, replace
from datetime import datetime
import json
from pathlib import Path
import logging
import re
from typing import Any

from mobilya.domain.material_names import shown as material_label
from mobilya import i18n
from mobilya.domain.cabinet import Cabinet
from mobilya.domain.checks import check
from mobilya.domain.drilling import DrillingPlan, connector_name, drilling_plan
from mobilya.domain.presets import PRESETS, PRESETS_BY_KEY
from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.domain.production import (
    DEFAULT_PROJECT_CODE, clean_project_code, fixed_numbers, next_cabinet_code, production_id,
)
from mobilya.services.cutlist import (
    EXCEPTION_MARK, GRAIN_TEXT, PROFILES, CutlistRow, exception_marks, from_model, group_rows, is_marked, profile_help,
    profile_name, unit_ids,
)
from mobilya.services.preferences import Preferences
from mobilya.services import region
from mobilya import units
from mobilya.services.drilling_export import DrilledCabinet, ascii_name, export_cnc, export_hole_csv
from mobilya.services.materials import Catalog, SheetMaterial, load_catalog, locked_message, save_catalog
from mobilya.services.materials import stand_in_catalog, unreadable_reason
from mobilya.services.project import (
    ProjectAnalysis, analyze, back_corner, from_back_corner, left_corner_in_band, next_position, overlapping,
    room_in_run, turns_corner,
)
from mobilya.settings import Settings
from mobilya.ui.cabinet_form import CabinetForm
from mobilya.ui.drawing_pdf import DrawingSheet, write_drawing_pdf
from mobilya.ui.drill_view import DrillFaces
from mobilya.ui.exceptions_box import ExceptionsBox
from mobilya.ui.overview import PREFERENCE as MODERN_PANEL, Overview, step_of_role
from mobilya.ui.part_page import NativeEditsBox, PartPageView
from mobilya.services import part_editor
from mobilya.ui.drilling_pdf import write_drilling_pdf
from mobilya.ui.fields import NoWheelCombo, NumberBox, NumberField, help_area, scroll_to_top
from mobilya.ui.qt import (
    QAbstractItemView, QAbstractSpinBox, QApplication, QCheckBox, QColor, QComboBox, QFileDialog, QHBoxLayout,
    QHeaderView, QLabel, QListWidget, QListWidgetItem, QMenu, QMessageBox, QObject, QPlainTextEdit, QPushButton,
    QScrollArea, QSplitter, QStackedWidget, Qt, QTableWidget, QTableWidgetItem, QTabWidget, QTimer, QVBoxLayout, QWidget,
    Signal,
)
from mobilya.services.numbers import parse_amount
from mobilya.ui.kitchen_panel import KitchenController, success_texts as kitchen_success_texts
from mobilya.ui.production_panel import ProductionController, success_texts as production_success_texts
from mobilya.ui.quote_panel import QuoteController
from mobilya.ui.report import money, write_pdf
from mobilya.ui.furniture_types import FurnitureTypes
from mobilya.ui.bound_panel import BoundController, success_texts as bound_success_texts
from mobilya.ui.own_templates import OwnTemplatesController, success_texts as own_template_success_texts
from mobilya.ui.tasks import run_task
from mobilya.ui.widgets import CabinetDrawing, SheetPlan
from mobilya.ui import fields

# October 2026: what a dispatch adds that is shown in the 3D view at once (bound parts and boxes of faces are added by
# clicking in the view, which keeps its own camera).
NEW_THINGS = {"create", "kitchen_create", "own_template_create"}
LOG = logging.getLogger("mobilya")

# Set on Freeniture's own root widgets, so plain selectors apply only inside them and win over FreeCAD's
# stylesheet; a more specific rule here (e.g. an id) would override #primary, #error and #warning colours.
STYLE = """
QWidget { color: #263445; font-size: 10pt; }
QWidget#mobilyaRoot { background: #f2f4f7; }
QPushButton { background: white; border: 1px solid #d3dbe6; border-radius: 6px; padding: 5px 9px; }
QPushButton:hover { background: #eef3f9; border-color: #b9c8da; }
QPushButton:disabled { color: #9aa6b5; background: #eef1f5; border-color: #e0e5ec; }
QPushButton#primary { background: #205d90; border: none; color: white; font-weight: 600; }
QPushButton#primary:hover { background: #2a6ca3; }
QPushButton#primary:disabled { background: #9aafc0; }
QPushButton#apply { background: #2e7d4f; border: none; color: white; font-weight: 650; }
QPushButton#apply:hover { background: #379260; }
QPushButton#applyIdle { background: white; color: #5d7a6a; border: 1px dashed #a9c7b5; font-weight: 600; }
QPushButton#applyIdle:hover { background: #f0f7f2; }
QPushButton#applyIdle:disabled, QPushButton#apply:disabled { color: #9aa6b5; background: #eef1f5;
                                                              border: 1px solid #e0e5ec; }
QPushButton#tool { padding: 4px 8px; border-color: #dde3ec; }
QLabel#projectName { font-weight: 650; color: #1d4f7a; }
QLabel#subhead { color: #205d90; font-weight: 650; font-size: 9pt; padding-top: 4px;
                 border-bottom: 1px solid #e3e8ef; }
QPushButton#danger { color: #a33a2b; }
QDoubleSpinBox, QSpinBox, QComboBox, QLineEdit { background: white; padding: 4px; border: 1px solid #ccd6e3;
                                                 border-radius: 4px; }
QPlainTextEdit, QTableWidget, QListWidget { background: white; border: 1px solid #d7dee8; }
QListWidget::item { padding: 5px; }
QListWidget::item:selected { background: #dce9f6; color: #12324f; }
QTabWidget::pane { border: 1px solid #d7dee8; background: white; }
QTabBar::tab { background: #e8edf4; padding: 7px 12px; border: 1px solid #d7dee8; }
QTabBar::tab:selected { background: white; }
QScrollArea { border: none; }
QWidget#formHost { background: #f2f4f7; }
QHeaderView::section { background: #e8edf4; color: #263445; padding: 4px 6px; border: none;
                       border-right: 1px solid #d7dee8; border-bottom: 1px solid #d7dee8; font-weight: 600; }
QTableWidget { gridline-color: #e3e8ef; selection-background-color: #dce9f6; selection-color: #12324f; }
QLabel#title { font-size: 15pt; font-weight: 650; }
QLabel#hint { color: #697b8f; font-size: 9pt; }
QLabel#error { color: #a33a2b; }
QLabel#modeBanner { background: #e8f1fa; border: 1px solid #c9dcef; border-radius: 6px; padding: 6px 8px;
                    color: #1d4f7a; font-weight: 600; }
QLabel#warning { color: #8a5300; }
QPushButton#sectionHeader { text-align: left; font-size: 10pt; font-weight: 600; padding: 6px 9px;
                            background: white; border: 1px solid #dfe5ed; border-left: 3px solid #c5d3e3;
                            border-radius: 5px; color: #2f4256; min-width: 0px; }
QPushButton#sectionHeader:hover { background: #f3f7fb; border-left-color: #205d90; }
QPushButton#sectionHeader:checked { background: #205d90; color: white; border: 1px solid #205d90;
                                    border-left: 3px solid #f0a73a;
                                    border-bottom-left-radius: 0; border-bottom-right-radius: 0; }
QWidget#sectionBody { background: white; border: 1px solid #dfe5ed; border-top: none;
                      border-bottom-left-radius: 5px; border-bottom-right-radius: 5px; }
QPushButton#stepTab { text-align: left; padding: 5px 9px; background: #eef2f7; border: 1px solid #d7dee8;
                      border-bottom: none; border-radius: 0; border-top-left-radius: 6px;
                      border-top-right-radius: 6px; color: #4a5d72; font-size: 9pt; }
QPushButton#stepTab:hover { background: #f6f9fc; color: #1d4f7a; }
QPushButton#stepTab:checked { background: white; color: #1d4f7a; font-weight: 600; border-top: 3px solid #f0a73a; }
QWidget#stepBody { background: white; }
QScrollArea#stepScroll { border: 1px solid #d7dee8; border-top: 1px solid #d7dee8; background: white; }
QToolButton#stepper { background: #eef3f9; border: 1px solid #ccd6e3; border-radius: 6px;
                      font-size: 15pt; font-weight: 600; color: #205d90; }
QToolButton#stepper:hover { background: #dce9f6; }
QToolButton#stepper:pressed { background: #c4daf0; }
QToolButton#stepper:disabled { color: #b5c0cc; background: #f3f5f8; }
QPushButton#segment { border-radius: 0; padding: 4px 7px; }
QPushButton#segment:checked { background: #205d90; color: white; border-color: #205d90; font-weight: 600; }
QPushButton#view { padding: 4px 7px; }
QPushButton#segmentIcon { border-radius: 0; padding: 3px; background: white; }
QPushButton#segmentIcon:hover { background: #f3f7fb; }
QPushButton#segmentIcon:checked { background: #dce9f6; border: 2px solid #205d90; }
QPushButton#segmentIcon:disabled { background: #f3f5f8; }
QLabel#helpBox { background: #fff9ec; border: 1px solid #f2e0b4; border-radius: 6px; padding: 5px 7px;
                 color: #5b4510; font-size: 9pt; }
QPushButton#next { background: transparent; color: #205d90; font-weight: 600; border: none; padding: 3px; }
QPushButton#next:hover { text-decoration: underline; }
QPushButton#link { border: none; background: transparent; color: #205d90; text-decoration: underline; padding: 2px; }
QLineEdit#search { padding: 7px 10px; border: 1px solid #ccd6e3; border-radius: 8px; font-size: 10pt; }
QLineEdit#search:focus { border: 1px solid #205d90; }
QWidget#overviewCard { background: white; border: 1px solid #dfe5ed; border-radius: 8px; }
QLabel#overviewTitle { font-weight: 650; font-size: 11pt; color: #1d4f7a; }
QPushButton#chip { background: #eef3f9; border: 1px solid #d3dbe6; border-radius: 13px; padding: 4px 10px;
                   color: #1d4f7a; font-weight: 600; }
QPushButton#chip:hover { background: #dce9f6; border-color: #205d90; }
QToolButton#tile { background: white; border: 1px solid #dfe5ed; border-radius: 8px; padding: 7px 9px;
                   text-align: left; color: #2f4256; font-weight: 600; }
QToolButton#tile:hover { background: #f3f7fb; border-color: #205d90; }
QPushButton#cascade { text-align: left; padding: 6px 9px; }
QLabel#tileTitle { color: #2f4256; }
QToolButton#choiceTile { background: white; border: 1px solid #d3dbe6; border-radius: 7px; padding: 3px 2px;
                         color: #2f4256; font-size: 9pt; }
QToolButton#choiceTile:hover { background: #f3f7fb; border-color: #9fb6cf; }
QToolButton#choiceTile:checked { background: #dce9f6; border: 2px solid #205d90; color: #12324f; font-weight: 600; }
QToolButton#choiceTile:disabled { background: #f3f5f8; color: #9aa6b5; }
QPushButton#pick { background: white; border: 1px solid #ccd6e3; border-radius: 6px; padding: 5px 6px; }
QPushButton#pick:hover { background: #f3f7fb; border-color: #205d90; }
QPushButton#pick:checked { background: #205d90; color: white; border-color: #205d90; font-weight: 600; }
QListWidget#bandShelf { background: #f7f9fb; }
QListWidget#bandShelf::item { padding: 2px; border: 1px solid transparent; border-radius: 6px; }
QListWidget#bandShelf::item:selected { background: #dce9f6; border: 1px solid #205d90; color: #12324f; }
QPushButton#back { background: transparent; border: none; color: #205d90; font-weight: 650; padding: 4px 2px;
                   text-align: left; }
QPushButton#back:hover { text-decoration: underline; }
"""

VIEWS = ("isometric", "front", "top", "right")


def _number(value: float) -> str:
    return i18n.number(value)


def _cut_headers() -> list[str]:
    return [tr("Part"), tr("Cabinet"), tr("Qty"), tr("cut|Length"), tr("cut|Width"), tr("Thickness"), tr("Material"),
            tr("Edge band L/W"), tr("Grain"), tr("Cut length"), tr("Cut width"), tr("Holes"), tr("Part ID"),
            EXCEPTION_MARK]


def _drill_headers() -> list[str]:
    return [tr("Face"), tr("No"), tr("Hole"), "Ø", tr("Depth"), "X", "Y", tr("Note")]


def _success_texts() -> dict[str, str]:
    return {
        "new_project": tr("New project created."), "create": tr("Cabinet created."),
        "update": tr("Model updated; part identities were kept."), "delete": tr("Cabinet deleted."),
        "select": tr("Project loaded."), "refresh": tr("Model refreshed."), "fronts": tr("Front visibility changed."),
        "save": tr("Saved: {path}"), "save_in_place": tr("Saved: {path}"), "open": tr("Project opened."),
        "export_csv": tr("Cut list saved: {path}"), "export_step": tr("STEP saved: {path}"),
        "part_change": tr("Part changed; Edit ▸ Undo brings it back in one step."),
        "rebuild": tr("The cabinet was built again by its settings; Edit ▸ Undo brings the FreeCAD edits back."),
        "marks": tr("The marks of the changed parts were switched in the 3D view."),
        "explode": tr("The exploded view settings were stored on the cabinet."),
        "sheets": tr("The drawing sheets were kept in the project."),          # November 2026
        "assembly_note": tr("The note was kept in the project; the assembly guide PDF prints it on its page."),
        "shape_sketch": tr("The board's outline is open in the Sketcher: draw, close the Sketcher, then press "
                           "'Take the drawing'."),
        "shape_take": tr("The drawing is the board's shape now; Edit ▸ Undo brings the old one back."),
        **production_success_texts(), **kitchen_success_texts(), **bound_success_texts(),
        **own_template_success_texts(),         # stage BP5
    }


# November 2026: the narrowest the panel can be made (was 400): the choice tiles' pictures lost their empty sides and
# the tiles and the rows of words flow onto more rows when the panel is narrow (``fields.Segmented``).
PANEL_MIN_WIDTH = 370


def _root(widget: QWidget) -> QWidget:
    widget.setObjectName("mobilyaRoot")
    widget.setStyleSheet(STYLE)
    return widget


class MobilyaApp(QObject):
    operation_done = Signal(str, bool)
    exported = Signal(str, str)          # stage G: an export finished (its success message and result)

    def __init__(self, settings: Settings | None = None, cad: Any = None, host: QWidget | None = None):
        super().__init__()
        self.settings = settings or Settings.default()
        self.cad = cad
        self.host = host
        self.document: str | None = None
        self.project: dict[str, Any] | None = None
        self.selected: str | None = None
        self.analysis: ProjectAnalysis | None = None
        self._busy = False
        self._spec_error = ""
        self._catalog_dirty = False
        self._drill_plan: DrillingPlan | None = None
        self.prefs = Preferences(self.settings.data_dir)          # stage E: remembered output choices
        units.set_unit(self.prefs.get("unit", "mm"))               # stage F: mm or inches for what people read
        self._offline_code = DEFAULT_PROJECT_CODE                  # project code without a FreeCAD document
        # Stage O2 "This part": the parts on the page, edits FreeCAD put back itself (cabinet -> role -> x, y, z),
        # native edits the user chose not to keep now, the 3D outline of changed parts, hooks set by the workbench.
        self._part_roles: tuple[str, ...] = ()
        self._part_focus = ""
        self._part_cabinet: str | None = None
        self._attempts: dict[str, dict[str, tuple[float, float, float]]] = {}
        self._dismissed: set[tuple[str, str]] = set()
        self.marks_on = bool(self.prefs.get("mark_exceptions", True))
        self.view_hooks: dict[str, Any] = {}
        try:                            # November 2026: Formniture's own patterns, for the designs on the fronts
            from formniture.services.library import install_motifs
            install_motifs(self.settings.data_dir)
        except Exception:  # noqa: BLE001 - no library: a design naming a pattern says it is missing
            LOG.info("Formniture's patterns could not be loaded", exc_info=True)
        self._replacing: list[tuple[Path, Path]] = []      # quality round (N4): files make_room moved to .bak
        self._parked: dict[str, tuple[str, Cabinet, str]] = {}  # quality round (N2): unapplied edits per project
        catalog_error = ""
        try:
            self.catalog = load_catalog(self.settings.catalog_defaults, self.settings.catalog_overrides,
                                        self.prefs.get("material_libraries", region.libraries()))
        except FurnitureError as exc:
            # Quality round (M1): the stand-in catalogue is never saved over the user's file, and the panel says so.
            self.catalog = stand_in_catalog(self.settings.catalog_defaults, self.settings.catalog_overrides,
                                            self.prefs.get("material_libraries", region.libraries()), str(exc))
            catalog_error = locked_message(self.settings.catalog_overrides, str(exc))                 if unreadable_reason(self.settings.catalog_overrides) else str(exc)
        self.panel = _root(self._build_panel())
        # November 2026: the cabinets and, under them, the product tree, in one window of their own (it was two);
        # ``tree_panel`` is that same window, for the callers of the time of two.
        self.cabinets_panel = _root(self.browser)
        self.tree_panel = self.cabinets_panel
        self.outputs = _root(self._build_outputs())
        self.paint_edge_bands()                 # the colours of the user's bands, before a cabinet is built
        self._scope_touched = False
        for box in (self.cut_scope, self.drawing_scope, self.drill_scope):
            box.activated.connect(lambda _index: setattr(self, "_scope_touched", True))
        self.types = FurnitureTypes(self)     # the furniture type at the top of the panel
        self.production = ProductionController(self)   # stage E: IDs, banding list, labels, CNC, quote, data
        self.quote_panel = QuoteController(self)       # stage E4: labour and quote in the Cost tab
        self.kitchen = KitchenController(self)         # stage K: room, walls, openings and appliances
        self.bound = BoundController(self)             # stage BP1: bound parts (boards bound to faces)
        self.types.group_types()                       # the types in two rows: what for, then how (October 2026)
        self.own_templates = OwnTemplatesController(self)     # stage BP5: the workshop's own templates
        from mobilya.ui.reference_volume import ReferenceVolumes
        self.reference_volumes = ReferenceVolumes(self)        # reference volumes (dummy blocks) of bound parts
        from mobilya.ui.exploded_tab import ExplodedController
        self.exploded = ExplodedController(self)       # the exploded view (parts pulled apart, numbered)
        from mobilya.ui.assembly_tab import AssemblyController
        self.assembly = AssemblyController(self)       # November 2026: the assembly guide, step by step
        from mobilya.ui.sheets_tab import SheetsController
        self.sheets = SheetsController(self)           # November 2026: drawing sheets laid out by hand
        from mobilya.ui.render_panel import RenderController
        self.render = RenderController(self)           # a photo-like image of the design, by Blender
        from mobilya.ui.packing_tab import PackingController
        self.packing = PackingController(self)         # November 2026: the boards in as few packages as possible
        self._order_tabs()
        self.tree_button.setChecked(bool(self.prefs.get("product_tree", True)))    # as it was left
        self._build_empty_covers()
        self._teaching()                               # stage G: lessons, illustrated tips, keyboard
        self._search_keys()                            # November 2026: "Find a command"
        self._enter_create_mode()
        self._apply_form_layout()
        self._start_with_defaults()
        self._form_changed()
        self._start_spec = self._spec()          # quality round (N1): what a new project starts from
        self._apply_panel_mode()
        self._controls()
        if catalog_error:
            self._message(catalog_error, False, alert=True)
        from mobilya.ui import agent_bridge
        if agent_bridge.start(self) is not None:       # November 2026: an assistant's commands, when turned on
            self._message(tr("The assistant connection is on.") + " " + agent_bridge.warning(), False)

    # ------------------------------------------------------------------ layout
    def _teaching(self) -> None:
        """Stage G: the lessons (box and list), the illustrated tips and the keyboard and text-size helps."""
        from mobilya.ui import access, tips
        from mobilya.ui.lesson_box import LessonController
        self.lessons = LessonController(self)
        tips.install(self)
        access.install(self)

    def _search_keys(self) -> None:
        """Ctrl+Shift+P opens "Find a command" from the panel and the outputs; inside FreeCAD the command has the key
        itself (two owners of one key would leave it to neither)."""
        if self.host is not None:
            return
        from mobilya.ui.qt import QKeySequence, QShortcut
        self._search_shortcuts = []
        for widget in (self.panel, self.outputs):
            shortcut = QShortcut(QKeySequence("Ctrl+Shift+P"), widget)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(self.find_command)
            self._search_shortcuts.append(shortcut)

    def find_command(self, run: bool = True):
        from mobilya.ui.command_search import open_search
        return open_search(self, None, run)

    def _dialog_parent(self) -> QWidget:
        return self.host or self.panel

    def _build_panel(self) -> QWidget:
        panel = QWidget()
        panel.setMinimumWidth(PANEL_MIN_WIDTH)
        outer = QVBoxLayout(panel)
        outer.setContentsMargins(6, 6, 6, 6)
        outer.setSpacing(4)
        project_row = QHBoxLayout()
        project_row.setSpacing(4)
        self.new_button = QPushButton(tr("New project"))
        self.new_button.clicked.connect(self.new_project)
        self.open_button = QPushButton(tr("Open"))
        self.open_button.clicked.connect(self.open_project)
        self.save_button = QPushButton(tr("Save"))
        self.save_button.clicked.connect(self.save_project)
        for button in (self.new_button, self.open_button, self.save_button):
            button.setObjectName("tool")       # November 2026: one compact bar
            project_row.addWidget(button)
        # November 2026: the settings and management centre, one small button that can never be hidden.
        self.settings_button = QPushButton("⚙")
        self.settings_button.setObjectName("view")
        self.settings_button.setFixedWidth(36)
        self.settings_button.setToolTip(tr("Settings and management: company, defaults of new cabinets, materials, "
                                           "stock, prices, CNC, the menu layout and backups"))
        self.settings_button.setAccessibleName(tr("Settings"))
        self.settings_button.clicked.connect(lambda: self.open_settings())
        project_row.addWidget(self.settings_button)
        # November 2026: the row is not shown; New, Open, Save and ⚙ are first on the Freeniture toolbar (and in the
        # menu). The buttons stay as the state the toolbar reads (``can``).
        self.project_bar = QWidget()
        self.project_bar.setLayout(project_row)
        self.project_bar.hide()
        outer.addWidget(self.project_bar)
        # The project's name, and the product's materials beside it (October 2026): the material management; the
        # board stock and the edge bands are reached from it and from the toolbar.
        name_row = QHBoxLayout()
        self.project_label = QLabel(tr("Project: none yet"))
        self.project_label.setObjectName("projectName")
        self.project_label.setWordWrap(True)
        name_row.addWidget(self.project_label, 1)
        self.materials_button = QPushButton(tr("Material management"))
        self.materials_button.setObjectName("view")
        self.materials_button.setToolTip(tr("Every material and thickness of the product: change them for all "
                                            "cabinets at once, with what the stock holds"))
        self.materials_button.clicked.connect(self.open_materials)
        name_row.addWidget(self.materials_button)
        outer.addLayout(name_row)
        view_row = QHBoxLayout()
        view_row.setSpacing(3)
        self.view_buttons: dict[str, QPushButton] = {}
        labels = {"isometric": tr("view|3D"), "front": tr("view|Front"), "top": tr("view|Top"), "right": tr("view|Side")}
        for name in VIEWS:
            button = QPushButton(labels[name])
            button.setObjectName("view")
            button.setToolTip(tr("Turn the 3D view"))
            button.setStyleSheet("min-width: 36px;")    # FreeCAD 1.1's own style asks for 80: "Doors" was cut
            button.clicked.connect(lambda _=False, n=name: self.set_view(n))
            self.view_buttons[name] = button
            view_row.addWidget(button)
        self.fronts_checkbox = QCheckBox(tr("Doors"))
        self.fronts_checkbox.setToolTip(tr("Show or hide doors and drawer fronts in 3D to see inside"))
        self.fronts_checkbox.setChecked(True)
        self.fronts_checkbox.toggled.connect(self.toggle_fronts)
        view_row.addWidget(self.fronts_checkbox)
        # November 2026: the product tree, every cabinet and its parts, above the steps (on or off, remembered).
        self.tree_button = QPushButton(tr("Product tree"))
        self.tree_button.setObjectName("view")
        self.tree_button.setCheckable(True)
        self.tree_button.setToolTip(tr("Show every cabinet of the project and its parts by kind; click a part to "
                                       "open \"This part\""))
        outer.addLayout(view_row)
        # Everything below belongs to cabinets; the kitchen and bound parts put their own pages beside it.
        self.cabinet_page = QWidget()
        from mobilya.ui.product_tree_view import ProductTreeView
        self.product_tree = ProductTreeView()
        self.product_tree.part_picked.connect(self.select_from_tree)
        self.product_tree.cabinet_picked.connect(self.cabinet_from_tree)
        self.product_tree.hide()
        # November 2026: the project's cabinets and, under them, the product tree in one window of their own
        # (``cabinets_panel``, docked beside the 3D view by the workbench); the steps keep the whole height of this
        # panel. The list and its buttons come first (put in below), then the tree's button and the tree.
        self.browser = QWidget()
        self._browser_layout = QVBoxLayout(self.browser)
        self._browser_layout.setContentsMargins(6, 6, 6, 6)
        self._browser_layout.addWidget(self.tree_button)
        self.tree_host = QWidget()                     # the product tree, the rest of the window's height
        tree_layout = QVBoxLayout(self.tree_host)
        tree_layout.setContentsMargins(0, 0, 0, 0)
        tree_layout.addWidget(self.product_tree, 1)
        self.tree_host.hide()
        self._browser_layout.addWidget(self.tree_host, 1000)
        self._browser_layout.addStretch(1)             # the list at the top when the tree is hidden
        self.tree_splitter = QSplitter(Qt.Orientation.Vertical)
        self.tree_splitter.setChildrenCollapsible(False)
        self.tree_splitter.addWidget(self.cabinet_page)
        outer.addWidget(self.tree_splitter, 1)
        self.tree_button.toggled.connect(self.show_product_tree)
        pages = QVBoxLayout(self.cabinet_page)
        pages.setContentsMargins(0, 0, 0, 0)
        # Stage O2: the cabinet's steps, or "This part" when a part is clicked (one stack: the panel keeps its size).
        self.cabinet_stack = QStackedWidget()
        pages.addWidget(self.cabinet_stack, 1)
        self.form_page = QWidget()
        self.cabinet_stack.addWidget(self.form_page)
        self.part_page = PartPageView(self.catalog.material_names())
        self.part_page.material_info = self.part_material_choices
        self.part_page.change_requested.connect(self.change_parts)
        self.part_page.step_requested.connect(self.step_parts)
        self.part_page.handles_requested.connect(self.all_handles)
        self.part_page.runner_requested.connect(self.set_runner_system)     # November 2026
        self.part_page.runner_source = self.runner_choices
        self.part_page.hinge_source = self.hinge_info
        self.part_page.sliding_source = self.sliding_choices
        self.part_page.sliding_requested.connect(self.set_sliding_system)
        self.part_page.back_requested.connect(self.close_part_page)
        self.part_page.formniture_requested.connect(self.edit_in_formniture)
        self.part_page.shape_sketch_requested.connect(self.draw_shape)          # November 2026
        self.part_page.shape_take_requested.connect(self.take_shape)
        self.part_page.bend_requested.connect(self.open_bends)
        self.part_page.bands_requested.connect(lambda roles: self.open_edge_bands(roles))
        self.part_page.template_save_requested.connect(self.save_operation_template)
        self.part_page.template_delete_requested.connect(self.delete_operation_template)
        self.part_page.preview_requested.connect(self.preview_machining)        # November 2026
        self.part_page.hole_requested.connect(self.change_hole)
        self.part_page.copy_requested.connect(self.copy_operations)
        self.part_page.paste_requested.connect(self.paste_operations)
        self.part_page.templates = self._operation_templates()
        self.part_page.part_names = [str(n) for n in self.prefs.get("part_names", []) if str(n).strip()]
        self.part_page.part_names_changed.connect(lambda names: self.prefs.set("part_names", list(names)))
        self.part_scroll = QScrollArea()
        self.part_scroll.setWidgetResizable(True)
        self.part_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.part_scroll.setWidget(self.part_page)
        self.cabinet_stack.addWidget(self.part_scroll)
        from mobilya.ui.hosted_board import HostedBoardPage
        self.hosted_page = HostedBoardPage(self)        # a bound part placed in the cabinet: one of its parts
        self.cabinet_stack.addWidget(self.hosted_page)
        outer = QVBoxLayout(self.form_page)
        outer.setContentsMargins(0, 0, 0, 0)
        form_host = QWidget()
        form_host.setObjectName("formHost")
        host = QVBoxLayout(form_host)
        host.setContentsMargins(0, 0, 4, 0)
        self.cabinet_list = QListWidget()
        self.cabinet_list.setMaximumHeight(168)
        self.cabinet_list.hide()
        self.cabinet_list.currentItemChanged.connect(self._cabinet_clicked)
        self._browser_layout.insertWidget(0, self.cabinet_list)
        list_row = QHBoxLayout()
        self.new_cabinet_button = QPushButton(tr("＋ New cabinet"))
        self.new_cabinet_button.setToolTip(tr("Prepare the form for a new cabinet"))
        self.new_cabinet_button.clicked.connect(self._enter_create_mode)
        self.duplicate_button = QPushButton(tr("Duplicate"))
        self.duplicate_button.clicked.connect(self.duplicate_selected)
        self.delete_button = QPushButton(tr("Delete"))
        self.delete_button.setObjectName("danger")
        self.delete_button.clicked.connect(lambda: self.delete_selected())
        for button in (self.new_cabinet_button, self.duplicate_button, self.delete_button):
            list_row.addWidget(button)
        self._browser_layout.insertLayout(1, list_row)
        self.mode_label = QLabel("")
        self.mode_label.setObjectName("modeBanner")
        self.mode_label.setWordWrap(True)
        host.addWidget(self.mode_label)
        # Stage O2: how to change one part (click it, or choose it here without the mouse in the 3D view).
        self.part_hint = QWidget()
        hint_row = QHBoxLayout(self.part_hint)
        hint_row.setContentsMargins(2, 0, 0, 0)
        self.part_hint_label = QLabel(tr("To change a part, click on it."))
        self.part_hint_label.setObjectName("hint")
        self.part_hint_label.setWordWrap(True)
        self.part_hint_label.setToolTip(tr("Click a shelf, a door, a handle or a board in the 3D view or in the tree: "
                                           "'This part' opens with what it can change. Ctrl+click selects several."))
        hint_row.addWidget(self.part_hint_label)
        self.choose_part_button = QPushButton(tr("Choose a part ▾"))
        self.choose_part_button.setToolTip(tr("Open 'This part' for a shelf, door, drawer front or board of the selected "
                                              "cabinet"))
        self.choose_part_button.clicked.connect(self._open_part_menu)     # the menu is made when it is opened
        hint_row.addWidget(self.choose_part_button)
        hint_row.addStretch(1)                  # the button right after the words, never under a scroll bar
        self.part_hint.hide()
        host.addWidget(self.part_hint)
        # Stage O2: parts of the selected cabinet edited in FreeCAD itself, offered as part exceptions.
        self.native_box = NativeEditsBox()
        self.native_box.keep_requested.connect(self.keep_native)
        self.native_box.rebuild_requested.connect(self.rebuild_selected)
        self.native_box.dismiss_requested.connect(self.dismiss_native)
        host.addWidget(self.native_box)
        # Stage O1: the selected cabinet's part exceptions, each with a button back to the rule (October 2026: folded,
        # under the form).
        self.exceptions_box = ExceptionsBox(self.marks_on)
        self.exceptions_box.reset_requested.connect(self.reset_exception)
        self.exceptions_box.open_requested.connect(lambda role: self.show_part_page([role]))
        self.exceptions_box.marks_toggled.connect(self.set_marks)

        self.form = CabinetForm(self.catalog.material_names())
        self.form.setObjectName("formHost")
        # Stage F: the supplier systems of the catalogue, new cabinets start with the user's own choice.
        self.form.set_systems(self.catalog.hinges, self.catalog.runners, self.catalog.sliding)
        self.form.set_system_keys(self.prefs.get("hinge_system", ""), self.prefs.get("runner_system", ""))
        self.form.set_material_source(self.material_choices)         # October 2026: the stock beside the materials
        from mobilya.ui.material_picker import attach
        attach(self)                         # November 2026: the material pickers (This part, the form)
        # The form owns the widgets; these names are the controller's public surface.
        self.inputs = self.form.inputs
        self.shelves = self.inputs["shelf_count"]
        self.choices = self.form.choices
        self.material_inputs = self.form.material_inputs
        self.label_input = self.form.label_input
        self.auto_position = self.form.auto_position
        self.position_inputs = self.form.position_inputs
        self.rotation_input = self.form.rotation_input
        self.preset_selector = self.form.preset_selector
        self.apply_preset_button = self.form.apply_preset_button
        self.apply_preset_button.clicked.connect(self.apply_preset)
        # Picking a template fills the form at once: "Add cabinet" never adds the old values by mistake.
        self.preset_selector.activated.connect(lambda _index: self.apply_preset())
        self.apply_preset_button.hide()
        self.form.changed.connect(self._form_changed)
        self.form.hole_templates_requested.connect(self.open_hole_templates)
        self.form.set_hole_templates(self.hole_template_library())
        self.form.connectors_requested.connect(self.open_connectors)
        self.form.set_own_connectors(self.own_connector_library())
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        host.addWidget(self.form)
        host.addWidget(self.exceptions_box)
        scroll.setWidget(form_host)
        self.form.section_opened.connect(lambda section: QTimer.singleShot(
            0, lambda: scroll_to_top(scroll, section)))
        # November 2026 (in trial): the new panel's overview, and the way back to it above the steps.
        self.overview = Overview()
        self.overview.step_requested.connect(self.show_steps)
        self.overview.field_requested.connect(self.go_to_field)
        self.overview.part_requested.connect(self._overview_part)
        self.overview.cabinet_requested.connect(self._overview_cabinet)
        self.overview_scroll = QScrollArea()          # a short panel scrolls the overview, never squeezes it
        self.overview_scroll.setWidgetResizable(True)
        self.overview_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.overview_scroll.setWidget(self.overview)
        self.overview_scroll.hide()
        outer.addWidget(self.overview_scroll, 1)
        self.back_bar = QWidget()
        back_row = QHBoxLayout(self.back_bar)
        back_row.setContentsMargins(0, 0, 0, 0)
        self.back_button = QPushButton(tr("‹ Overview"))
        self.back_button.setObjectName("back")
        self.back_button.setToolTip(tr("Back to the cabinet at a glance"))
        self.back_button.clicked.connect(self.show_overview)
        back_row.addWidget(self.back_button)
        back_row.addStretch(1)
        self.back_bar.hide()
        outer.addWidget(self.back_bar)
        self.form_scroll = scroll
        self.form.section_opened.connect(lambda _section: self._steps_shown())
        outer.addWidget(scroll, 1)
        self.help_box = help_area(self.form.help_label)
        outer.addWidget(self.help_box)
        self._overview_timer = QTimer()
        self._overview_timer.setSingleShot(True)
        self._overview_timer.setInterval(120)
        self._overview_timer.timeout.connect(self.refresh_overview)
        notice_row = QHBoxLayout()
        self.form_notice = QLabel("")
        self.form_notice.setWordWrap(True)
        notice_row.addWidget(self.form_notice, 1)
        self.revert_button = QPushButton(tr("Undo form changes"))
        self.revert_button.setObjectName("link")
        self.revert_button.setToolTip(tr("Return the form to the selected cabinet as it is in the model"))
        self.revert_button.clicked.connect(self._load_selected)
        self.revert_button.hide()
        notice_row.addWidget(self.revert_button)
        outer.addLayout(notice_row)
        self.message_label = QLabel("")
        self.message_label.setWordWrap(True)
        # November 2026: a failure whose details are in the log carries a "Report a problem…" link (ui.support).
        self.message_label.linkActivated.connect(lambda _link: self.report_problem())
        self.message_label.hide()
        outer.addWidget(self.message_label)
        self.action_row = action_row = QHBoxLayout()
        self.create_button = QPushButton(tr("＋ Add cabinet"))
        self.create_button.setObjectName("primary")
        self.create_button.setToolTip(tr("Add a new cabinet to the project with the values in the form"))
        self.create_button.clicked.connect(self.create_cabinet)
        self.update_button = QPushButton(tr("✓ Apply changes"))
        self.update_button.setToolTip(tr("Update the selected cabinet with the values in the form"))
        self.update_button.clicked.connect(self.update_cabinet)
        for button in (self.create_button, self.update_button):
            button.setMinimumHeight(36)
            action_row.addWidget(button)
        outer.addLayout(action_row)
        self._editing_actions: bool | None = None
        return panel

    def _build_outputs(self) -> QWidget:
        outputs = QWidget()
        layout = QVBoxLayout(outputs)
        layout.setContentsMargins(8, 8, 8, 8)
        self.summary = QLabel(tr("Create a cabinet or pick one from the list."))
        self.summary.setStyleSheet("font-weight: 600;")
        # November 2026: the CNC programs and "Send to production" above every tab, where they are looked for.
        header = QHBoxLayout()
        header.addWidget(self.summary, 1)
        self.header_cnc_button = QPushButton(tr("CNC programs…"))
        self.header_cnc_button.setToolTip(tr("The router's programs in a new folder: what will be made, for which "
                                             "cabinets, for which machine and where, on one screen"))
        self.header_cnc_button.clicked.connect(lambda: self.export_cnc_files())
        header.addWidget(self.header_cnc_button)
        self.header_send_button = QPushButton(tr("Send to production…"))
        self.header_send_button.setObjectName("primary")
        self.header_send_button.setToolTip(tr("Every output in one new folder, for the selected cabinet or the whole "
                                              "project; you tick what goes in"))
        self.header_send_button.clicked.connect(lambda: self.send_to_production_dialog())
        header.addWidget(self.header_send_button)
        layout.addLayout(header)
        self.tabs = QTabWidget()

        drawing_tab = QWidget()
        drawing_layout = QVBoxLayout(drawing_tab)
        self.drawing = CabinetDrawing()
        drawing_layout.addWidget(self.drawing, 1)
        drawing_row = QHBoxLayout()
        self.draw_fronts = QCheckBox(tr("Draw doors and drawer fronts"))
        self.draw_fronts.setChecked(True)
        self.draw_fronts.toggled.connect(self.drawing.set_show_fronts)
        drawing_row.addWidget(self.draw_fronts)
        self.drawing_inside = QCheckBox(tr("PDF: also a 3D view without fronts"))
        self.drawing_inside.setToolTip(tr("The drawing PDF shows the cabinet in 3D; tick this for a second, small 3D "
                                          "view without doors and drawer fronts"))
        self.drawing_inside.setChecked(bool(self.prefs.get("drawing_inside_view", True)))
        self.drawing_inside.toggled.connect(lambda on: self.prefs.set("drawing_inside_view", bool(on)))
        drawing_row.addWidget(self.drawing_inside)
        self.drawing_parts = QCheckBox(tr("PDF: a sheet for every part"))
        self.drawing_parts.setToolTip(tr("After each cabinet, one sheet per part: front, side and top views, a 3D "
                                         "view, and the barcode and QR code of its ID"))
        self.drawing_parts.setChecked(bool(self.prefs.get("drawing_part_sheets", True)))
        self.drawing_parts.toggled.connect(lambda on: self.prefs.set("drawing_part_sheets", bool(on)))
        drawing_row.addWidget(self.drawing_parts)
        drawing_row.addStretch()
        self.drawing_scope = NoWheelCombo()
        self.drawing_scope.addItem(tr("Cabinet in the form"), "form")
        self.drawing_scope.addItem(tr("All cabinets of the project"), "project")
        drawing_row.addWidget(fields.fit_contents(self.drawing_scope))
        self.drawing_pdf_button = QPushButton(tr("Save drawing as PDF"))
        self.drawing_pdf_button.setObjectName("primary")
        self.drawing_pdf_button.setToolTip(tr("A4 landscape at a true scale (1:10, 1:20…): front view, inside view, "
                                              "side section, a 3D view and title block."))
        self.drawing_pdf_button.clicked.connect(self.export_drawing)
        drawing_row.addWidget(self.drawing_pdf_button)
        drawing_layout.addLayout(drawing_row)
        self.warnings_label = QLabel("")
        self.warnings_label.setObjectName("warning")
        self.warnings_label.setWordWrap(True)
        drawing_layout.addWidget(self.warnings_label)
        self.drawing_tab = drawing_tab
        self.tabs.addTab(drawing_tab, tr("Drawing"))
        self.drill_tab = self._build_drill_tab()
        self.tabs.addTab(self.drill_tab, tr("Holes"))

        cut_tab = QWidget()
        cut_layout = QVBoxLayout(cut_tab)
        cut_row = QHBoxLayout()
        self.cut_scope = NoWheelCombo()
        self.cut_scope.addItem(tr("Selected cabinet"), "cabinet")
        self.cut_scope.addItem(tr("Whole project"), "project")
        self.cut_scope.currentIndexChanged.connect(self._fill_cutlist)
        self.group_parts = QCheckBox(tr("Group identical parts"))
        self.group_parts.toggled.connect(self._fill_cutlist)
        cut_row.addWidget(QLabel(tr("Scope")))
        cut_row.addWidget(fields.fit_contents(self.cut_scope))
        cut_row.addWidget(self.group_parts)
        cut_row.addStretch()
        # Stage E1: the CSV format, remembered between sessions.
        cut_row.addWidget(QLabel(tr("CSV format")))
        self.csv_profile = NoWheelCombo()
        for profile in PROFILES:
            self.csv_profile.addItem(profile_name(profile), profile)
        remembered = self.prefs.get("cutlist_profile", "generic")
        self.csv_profile.setCurrentIndex(max(0, self.csv_profile.findData(remembered)))
        self.csv_profile.currentIndexChanged.connect(self._profile_changed)
        cut_row.addWidget(fields.fit_contents(self.csv_profile))
        # November 2026: the user's own columns, in their order, kept for every project (preferences).
        self.columns_button = QPushButton(tr("Columns…"))
        self.columns_button.setToolTip(tr("Choose which columns the cut list file has and in which order"))
        self.columns_button.clicked.connect(self.choose_cut_columns)
        cut_row.addWidget(self.columns_button)
        self.export_button = QPushButton(tr("Cut list CSV"))           # the list's own file, beside its format
        self.export_button.setObjectName("primary")
        self.export_button.clicked.connect(self.export_cutlist)
        cut_row.addWidget(self.export_button)
        cut_layout.addLayout(cut_row)
        self.profile_hint = QLabel("")
        self.profile_hint.setObjectName("hint")
        self.profile_hint.setWordWrap(True)
        cut_layout.addWidget(self.profile_hint)
        headers = _cut_headers()
        self.parts_table = QTableWidget(0, len(headers))
        self.parts_table.setHorizontalHeaderLabels(headers)
        self.parts_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.parts_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.parts_table.setAlternatingRowColors(True)
        self.parts_table.verticalHeader().setVisible(False)
        header = self.parts_table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        cut_layout.addWidget(self.parts_table, 1)
        self.cut_summary = QLabel("")
        self.cut_summary.setObjectName("hint")
        self.cut_summary.setWordWrap(True)
        cut_layout.addWidget(self.cut_summary)
        self.cutlist_tab = cut_tab
        self.tabs.addTab(cut_tab, tr("Cut list"))
        self._profile_changed()

        sheet_tab = QWidget()
        sheet_layout = QVBoxLayout(sheet_tab)
        sheet_row = QHBoxLayout()
        self.kerf_input = NumberBox(0, 10, 0.5, 1, " mm")
        self.kerf_input.setValue(self.catalog.kerf)
        self.trim_input = NumberBox(0, 50, 1, 1, " mm")
        self.trim_input.setValue(self.catalog.trim)
        self.kerf_input.valueChanged.connect(self._saw_settings_changed)
        self.trim_input.valueChanged.connect(self._saw_settings_changed)
        sheet_row.addWidget(QLabel(tr("Saw kerf")))
        sheet_row.addWidget(NumberField(self.kerf_input))
        sheet_row.addWidget(QLabel(tr("Edge trim")))
        sheet_row.addWidget(NumberField(self.trim_input))
        sheet_row.addStretch()
        sheet_layout.addLayout(sheet_row)
        # November 2026: what the saw plan makes the most of (it tries several plans and keeps the best for this).
        sheet_row = QHBoxLayout()
        sheet_row.addWidget(QLabel(tr("Plan for")))
        self.nest_goal = QComboBox()
        self.nest_goal.addItem(tr("Least waste"), "waste")
        self.nest_goal.addItem(tr("Big offcuts"), "offcut")
        self.nest_goal.setToolTip(tr("Least waste: the least that is neither a part nor an offcut worth keeping. Big "
                                     "offcuts: the biggest offcut in the fewest pieces, to use later. Both use the "
                                     "fewest sheets first."))
        self.nest_goal.setCurrentIndex(max(0, self.nest_goal.findData(self.catalog.nest_goal)))
        self.nest_goal.currentIndexChanged.connect(self._saw_settings_changed)
        sheet_row.addWidget(self.nest_goal)
        sheet_row.addStretch()
        sheet_layout.addLayout(sheet_row)
        # October 2026: the saw plan cut from the workshop's stock (offcuts first), and the stock window.
        sheet_row = QHBoxLayout()
        self.stock_check = QCheckBox(tr("Cut from the stock"))
        self.stock_check.setToolTip(tr("Use the offcuts and sheets of the board stock first; the plan shows their "
                                       "codes, what is still to buy and the offcuts the cut will leave"))
        self.stock_check.setChecked(bool(self.prefs.get("sheet_plan_stock", False)))
        self.stock_check.toggled.connect(self._stock_toggled)
        sheet_row.addWidget(self.stock_check)
        self.router_check = QCheckBox(tr("on the CNC"))
        self.router_check.setToolTip(tr("The parts lie the cutter's width apart, exactly as in the DXF and the programs "
                                        "of the sheets; without it, a saw blade apart"))
        self.router_check.setChecked(bool(self.prefs.get("sheet_plan_router", False)))
        self.router_check.setEnabled(self.stock_check.isChecked())
        self.router_check.toggled.connect(self._router_toggled)
        sheet_row.addWidget(self.router_check)
        self.stock_button = QPushButton(tr("Board stock…"))
        self.stock_button.clicked.connect(self.open_stock)
        sheet_row.addWidget(self.stock_button)
        sheet_row.addStretch()
        # November 2026: the plan as a PDF for the saw, and the router's programs of these sheets (they were only a
        # tick on the Holes tab, and could not be found).
        self.sheet_pdf_button = QPushButton(tr("Sheet plan PDF"))
        self.sheet_pdf_button.setToolTip(tr("How the parts lie on the sheets for the saw, a page per sheet"))
        self.sheet_pdf_button.clicked.connect(self.export_sheet_plan)
        sheet_row.addWidget(self.sheet_pdf_button)
        self.sheet_dxf_button = QPushButton(tr("DXF per sheet…"))
        self.sheet_dxf_button.setToolTip(tr("One DXF drawing per sheet with every part in its place (outlines, holes, "
                                            "grooves), for your own CAM program, in a new folder"))
        self.sheet_dxf_button.clicked.connect(self.export_sheet_drawings)
        sheet_row.addWidget(self.sheet_dxf_button)
        self.sheet_programs_button = QPushButton(tr("Sheet programs and sheet pages…"))
        self.sheet_programs_button.setObjectName("primary")
        self.sheet_programs_button.setToolTip(tr("For a CNC router that cuts the parts out of the sheets: one program "
                                                 "per sheet (.nc) and a page per sheet for the operator (sheets.pdf), "
                                                 "in a new folder"))
        self.sheet_programs_button.clicked.connect(self.export_sheet_programs)
        sheet_row.addWidget(self.sheet_programs_button)
        sheet_layout.addLayout(sheet_row)
        self.sheet_summary = QLabel("")
        self.sheet_summary.setWordWrap(True)
        sheet_layout.addWidget(self.sheet_summary)
        self.sheet_plan = SheetPlan()
        sheet_scroll = QScrollArea()
        sheet_scroll.setWidgetResizable(True)
        sheet_scroll.setWidget(self.sheet_plan)
        sheet_layout.addWidget(sheet_scroll, 1)
        self.sheet_tab = sheet_tab
        self.tabs.addTab(sheet_tab, tr("Sheet plan"))

        hardware_tab = QWidget()
        hardware_layout = QVBoxLayout(hardware_tab)
        self.hardware_table = QTableWidget(0, 3)
        self.hardware_table.setHorizontalHeaderLabels([tr("Hardware (whole project)"), tr("Quantity"), tr("Unit")])
        self.hardware_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.hardware_table.verticalHeader().setVisible(False)
        self.hardware_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hardware_layout.addWidget(self.hardware_table, 2)
        notes_row = QHBoxLayout()
        notes_row.addWidget(QLabel(tr("Drilling and assembly notes")))
        notes_row.addStretch()
        # Stage F: the supplier libraries (hinges, runners), the material libraries and the unit.
        self.catalogue_button = QPushButton(tr("Hardware and catalogues…"))
        self.catalogue_button.setToolTip(tr("Units (mm or inch), material libraries per country and the supplier "
                                            "hardware library (Blum, Hettich, Grass, Samet and your own)"))
        self.catalogue_button.clicked.connect(self.open_catalogues)
        notes_row.addWidget(self.catalogue_button)
        hardware_layout.addLayout(notes_row)
        self.drilling_notes = QPlainTextEdit()
        self.drilling_notes.setReadOnly(True)
        hardware_layout.addWidget(self.drilling_notes, 1)
        self.hardware_tab = hardware_tab
        self.tabs.addTab(hardware_tab, tr("Hardware"))

        cost_tab = QWidget()
        cost_layout = QVBoxLayout(cost_tab)
        cost_hint = QLabel(tr("Double-click a unit price to enter your own price. Prices are stored only on this "
                              "computer, outside the add-on, so updates never overwrite them.") + " " +
                           tr("Untick a line to leave it out of the total (e.g. hardware the customer buys)."))
        cost_hint.setObjectName("hint")
        cost_hint.setWordWrap(True)
        cost_layout.addWidget(cost_hint)
        self.cost_table = QTableWidget(0, 6)
        self.cost_table.setHorizontalHeaderLabels([tr("Include"), tr("Item"), tr("Description"), tr("Quantity"),
                                                   tr("Unit price"), tr("Amount")])
        self.cost_table.verticalHeader().setVisible(False)
        self.cost_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.cost_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.cost_table.itemChanged.connect(self._price_edited)
        cost_layout.addWidget(self.cost_table, 1)
        cost_row = QHBoxLayout()
        self.cost_total = QLabel("")
        self.cost_total.setStyleSheet("font-weight: 650; font-size: 11pt;")
        cost_row.addWidget(self.cost_total, 1)
        self.save_prices_button = QPushButton(tr("Save prices"))
        self.save_prices_button.clicked.connect(self.save_prices)
        cost_row.addWidget(self.save_prices_button)
        cost_layout.addLayout(cost_row)
        self.cost_tab = cost_tab
        self.tabs.addTab(cost_tab, tr("Cost"))
        # Tabs and export buttons above, the message log below a splitter: on a small screen the log
        # can be pushed down to nothing (the panel shows the last message anyway).
        upper = QWidget()
        upper_layout = QVBoxLayout(upper)
        upper_layout.setContentsMargins(0, 0, 0, 0)
        upper_layout.addWidget(self.tabs, 1)
        # The whole project's files (the production report, STEP) sit in the Production tab, under "Project files".
        self.report_button = QPushButton(tr("Production report PDF"))
        self.report_button.clicked.connect(self.export_report)
        self.step_button = QPushButton(tr("STEP export"))
        self.step_button.clicked.connect(self.export_step)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(500)
        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.addWidget(upper)
        splitter.addWidget(self.log)
        splitter.setStretchFactor(0, 1)
        splitter.setCollapsible(0, False)
        splitter.setSizes([10000, 72])
        layout.addWidget(splitter, 1)
        return outputs

    def _build_drill_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        top = QHBoxLayout()
        self.drill_summary = QLabel("")
        self.drill_summary.setWordWrap(True)
        top.addWidget(self.drill_summary, 1)
        self.drill_scope = NoWheelCombo()
        self.drill_scope.addItem(tr("Cabinet in the form"), "form")
        self.drill_scope.addItem(tr("All cabinets of the project"), "project")
        self.drill_scope.setToolTip(tr("Which cabinets the exports include"))
        top.addWidget(fields.fit_contents(self.drill_scope))
        self.drill_pdf_button = QPushButton(tr("Drilling plan PDF"))
        self.drill_pdf_button.setObjectName("primary")
        self.drill_pdf_button.setToolTip(tr("A numbered hole drawing and table for every panel face"))
        self.drill_pdf_button.clicked.connect(self.export_drilling_pdf)
        self.cnc_button = QPushButton(tr("CNC programs…"))     # its name and tooltip follow the formats ticked
        self.cnc_button.clicked.connect(lambda: self.export_cnc_files())
        self.hole_csv_button = QPushButton(tr("Hole list CSV"))
        self.hole_csv_button.clicked.connect(self.export_hole_list)
        for button in (self.drill_pdf_button, self.cnc_button, self.hole_csv_button):
            top.addWidget(button)
        layout.addLayout(top)
        layout.addLayout(self._build_cnc_options())
        self._cnc_formats_changed()             # once its buttons are in the tab (shown alone they flash as windows)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.drill_parts = QListWidget()
        self.drill_parts.setMinimumWidth(190)
        self.drill_parts.currentItemChanged.connect(self._drill_part_selected)
        splitter.addWidget(self.drill_parts)
        right = QSplitter(Qt.Orientation.Vertical)
        self.drill_faces = DrillFaces()
        faces_scroll = QScrollArea()
        faces_scroll.setWidgetResizable(True)
        faces_scroll.setWidget(self.drill_faces)
        right.addWidget(faces_scroll)
        headers = _drill_headers()
        self.drill_table = QTableWidget(0, len(headers))
        self.drill_table.setHorizontalHeaderLabels(headers)
        self.drill_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.drill_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.drill_table.verticalHeader().setVisible(False)
        self.drill_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.drill_table.horizontalHeader().setSectionResizeMode(7, QHeaderView.ResizeMode.Stretch)
        self.drill_table.currentCellChanged.connect(self._drill_row_selected)
        right.addWidget(self.drill_table)
        right.setSizes([520, 180])
        splitter.addWidget(right)
        splitter.setStretchFactor(1, 1)
        layout.addWidget(splitter, 1)
        self.drill_issues = QLabel("")
        self.drill_issues.setObjectName("warning")
        self.drill_issues.setWordWrap(True)
        layout.addWidget(self.drill_issues)
        self.drill_tab = tab
        return tab

    # ------------------------------------------------------------------ form
    def _spec(self) -> Cabinet:
        return self.form.spec()

    def _set_form(self, spec: Cabinet) -> None:
        self.form.set_spec(spec)
        self._form_changed()

    def _set_identity(self, label: str, placement: dict[str, float], auto: bool) -> None:
        self.form.set_identity(label, placement, auto)

    def _selected_model(self) -> dict[str, Any] | None:
        if not self.project or not self.selected:
            return None
        return next((c for c in self.project["cabinets"] if c["name"] == self.selected), None)

    def _others(self) -> list[dict[str, Any]]:
        return [c for c in (self.project or {}).get("cabinets", []) if c["name"] != self.selected]

    def _placement(self, spec: Cabinet, creating: bool, auto: bool | None = None) -> dict[str, float]:
        """Where the cabinet goes. November 2026: the form's X and Y are the carcass's back left corner (cabinets with
        the same Y have their backs in line); the placement keeps the cabinet's own origin, its front left corner."""
        z = self.position_inputs["z"].value()
        auto = self.auto_position.isChecked() if auto is None else auto
        kitchen = getattr(self, "kitchen", None)
        if kitchen is not None and self.form.wall() != "free":
            # Stage K: in a room every cabinet stands against a wall, at the next free place or the given offset.
            others = (self.project or {}).get("cabinets", []) if creating else self._others()
            offset = None if auto or self.form.wall() == "auto" else self.form.offset()
            placement = kitchen.placement(spec, z, others, self.form.wall(), offset)
            if placement is not None:
                return placement
        rotation = float(self.rotation_input.currentData())
        if auto:
            others = (self.project or {}).get("cabinets", []) if creating else self._others()
            other_wall = self.form.other_wall()
            placement = next_position(others, spec, z, other_wall)
            # After a corner unit the run turns: position and rotation along the other wall come with it. Straight,
            # the back stands on the line of the backs already there (next_position); turned by hand, where the form
            # says.
            if not turns_corner(others, spec, z, other_wall) and rotation:
                x, y = from_back_corner(placement["x"], self.position_inputs["y"].value(), rotation, spec)
                placement.update(y=y, rotation=rotation)
            return placement
        x, y = from_back_corner(self.position_inputs["x"].value(), self.position_inputs["y"].value(), rotation, spec)
        return {"x": x, "y": y, "z": z, "rotation": rotation}

    def shown_placement(self, placement: dict[str, float], spec: Cabinet) -> dict[str, float]:
        """A placement as the form shows it: X and Y of the back left corner."""
        x, y = back_corner(placement, spec)
        return {**placement, "x": x, "y": y}

    def _label(self) -> str:
        text = self.label_input.text().strip()
        if text:
            return text
        return tr("Cabinet {number}", number=len((self.project or {}).get("cabinets", [])) + 1)

    def form_is_dirty(self) -> bool:
        model = self._selected_model()
        if model is None or self._spec_error:
            return bool(self._spec_error)
        try:
            spec = self._spec()
        except ValueError:
            return True
        return (model["parameters"] != asdict(spec) or model.get("label") != self.label_input.text().strip()
                or self._placement_changed(model, spec))

    def _form_changed(self, *_: Any) -> None:
        changed = False
        try:
            spec = self._spec()
        except ValueError as exc:
            self._spec_error = str(exc)
            self.drawing.set_cabinet(None, str(exc))
            self._refresh_drilling(None, str(exc))
            self.warnings_label.setText("")
            self.form_notice.setObjectName("error")
            self.form_notice.setText(tr("⚠ A cabinet cannot be built with these values: {reason}", reason=str(exc)))
        else:
            self._spec_error = ""
            elevation = self.position_inputs["z"].value()
            others = (self.project or {}).get("cabinets", []) if self.selected is None else self._others()
            self.form.set_other_wall_offered(bool(others) and left_corner_in_band(others, spec, elevation))
            model = self._selected_model()
            built = model is not None and Cabinet.of(model["parameters"]) == spec    # its bound boards drawn too
            self.drawing.set_cabinet(spec, elevation=elevation,
                                     extra=self.hosted_parts(model["name"]) if built else ())
            self._refresh_drilling(spec, elevation=elevation)
            self.warnings_label.setText("\n".join("⚠ " + w.message for w in check(spec, elevation)))
            model = self._selected_model()
            changed = model is not None and self.form_is_dirty()
            self.form_notice.setObjectName("warning" if changed else "hint")
            if changed:
                self.form_notice.setText(tr("The form changed. Press 'Apply changes' to update the model."))
            elif model is None:
                self.form_notice.setText(tr("New cabinet: fill in the steps and press 'Add cabinet'."))
            else:
                self.form_notice.setText(tr("The form matches the selected cabinet."))
        self._dirty = changed
        self.form_notice.style().unpolish(self.form_notice)
        self.form_notice.style().polish(self.form_notice)
        self.revert_button.setVisible(self._selected_model() is not None and (changed or bool(self._spec_error)))
        self._controls()
        if hasattr(self, "_overview_timer"):
            self._overview_timer.start()

    def _placement_changed(self, model: dict[str, Any], spec: Cabinet) -> bool:
        if self.auto_position.isChecked():
            return False
        current = model.get("placement", {})
        wanted = self._placement(spec, creating=False)
        return any(abs(current.get(k, 0.0) - wanted[k]) > 1e-6 for k in ("x", "y", "z", "rotation"))

    def apply_preset(self) -> None:
        key = self.preset_selector.currentData()
        if self.own_templates.chosen(key):     # stage BP5: an own template
            return
        if key not in PRESETS_BY_KEY:          # October 2026: a group's heading
            self.own_templates.restore()
            return
        preset = PRESETS_BY_KEY[key]
        try:
            # Geometry from the preset; the user's material choices are kept.
            spec = preset.cabinet(**{key: combo.currentText().strip() for key, combo in self.material_inputs.items()})
        except ValueError:
            spec = preset.cabinet()
        # November 2026: what the template does not set itself comes from the workshop's and the project's defaults.
        from mobilya.services import defaults
        spec = defaults.new_cabinet(self.prefs, self.project, template=spec)
        if self.selected is not None:
            # The cabinet's part exceptions stay: the ones whose part the template keeps apply again, the others
            # are listed as having no part (never dropped).
            spec = replace(spec, overrides=self.form.overrides)
        # Stage F: the hinges and runners chosen stay with the template (when they fit it).
        for name, kind in (("hinge_system", "hinge"), ("runner_system", "runner")):
            try:
                spec = replace(spec, **{name: self.form.system_value(kind)})
            except ValueError:
                pass
        self._set_form(spec)
        self._shown_spec = None                  # a template chosen: the user's own start
        self.position_inputs["z"].setValue(preset.elevation)
        if self.selected is None:
            numbers = [int(match.group(1)) for c in (self.project or {}).get("cabinets", [])
                       if (match := re.fullmatch(re.escape(preset.title) + r" (\d+)", c.get("label", "")))]
            self.label_input.setText(f"{preset.title} {max(numbers, default=0) + 1}")
        self._message(tr("Template applied: {name}. Use Add/Apply to change the model.", name=preset.title), True)

    # ------------------------------------------------------------------ settings centre (November 2026)
    def open_settings(self, category: int | str = 0, run: bool = True):
        """The settings centre on a category, by its place or key ("render", "interface"…); ``run`` False returns it
        unopened, for tests."""
        from mobilya.ui.settings_center import SettingsCenter
        dialog = _root(SettingsCenter(self, self._dialog_parent(), category))
        dialog.restyle()                        # its own look, at the user's text size
        if run:
            (getattr(dialog, "exec", None) or dialog.exec_)()
        return dialog

    def set_agent_bridge(self, enabled: bool, model: bool, export: bool) -> bool:
        """The assistant connection on or off, with what it may do; kept for the next session. True when running."""
        from mobilya.ui import agent_bridge
        self.prefs.set(agent_bridge.PREFERENCE, {"enabled": bool(enabled), "model": bool(model),
                                                 "export": bool(export)})
        return agent_bridge.start(self) is not None

    def mcp_config(self) -> dict:
        """What an MCP client (Claude Desktop's claude_desktop_config.json) needs to start Freeniture's MCP server."""
        import sys
        from mobilya.settings import PACKAGE_DIR
        python = Path(sys.executable)
        if python.stem.lower().startswith("freecad"):            # inside FreeCAD: its own Python beside it
            python = next((p for p in (python.with_name("python.exe"), python.with_name("python3"),
                                       python.with_name("python")) if p.exists()), python)
        return {"mcpServers": {"freeniture": {
            "command": str(python),
            "args": ["-m", "mobilya.api.mcp", "--data-dir", str(self.settings.data_dir)],
            "env": {"PYTHONPATH": str(PACKAGE_DIR.parent), "PYTHONIOENCODING": "utf-8"}}}}

    def _apply_form_layout(self) -> None:
        layout = self.prefs.get("form_layout", {})
        self.form.apply_layout(layout.get("order") or (), layout.get("hidden") or ())

    def set_form_layout(self, order: list, hidden: list) -> None:
        """The steps of the cabinet form in the user's order, the hidden ones left out; kept for the next session."""
        self.form.apply_layout(order, hidden)
        order, hidden = self.form.layout_state()
        self.prefs.set("form_layout", {"order": order, "hidden": hidden})

    def default_layers(self) -> list:
        """The defaults above the program's own: the workshop's, then the open project's."""
        from mobilya.services import defaults
        return [("workshop", defaults.workshop(self.prefs)), ("project", defaults.project(self.project))]

    def _start_with_defaults(self) -> None:
        """The form a session starts with takes the workshop's and the project's defaults (only the settings they set;
        what else the form has stays)."""
        given = {k: v for _, layer in self.default_layers() for k, v in layer.items()}
        if not given:
            return
        try:
            self._set_form(replace(self._spec(), **given))
        except ValueError as exc:
            LOG.warning("The defaults could not be put in the form: %s", exc)

    def fill_with_defaults(self) -> None:
        """"New cabinet from the defaults": the form for a new cabinet with the defaults (the model is unchanged until
        '＋ Add cabinet')."""
        if self.selected is not None:
            if self.form_is_dirty() and self.ask_unapplied() == "cancel":
                return
            self._enter_create_mode()
        before = self._spec()
        self._start_with_defaults()
        self._form_changed()
        self._message(tr("The form has the defaults now: press '＋ Add cabinet' to add it.") if self._spec() != before
                      else tr("The form already has the defaults."), True)

    def set_project_defaults(self, values: dict) -> bool:
        """The open project's own defaults (only for cabinets made from now on)."""
        from mobilya.services import defaults
        if not self.document or self.cad is None or not hasattr(self.cad, "set_project_defaults"):
            return False
        data = defaults.stored(values)
        text = json.dumps(data, ensure_ascii=False, sort_keys=True) if data["values"] else ""
        self.cad.set_project_defaults(self.document, text)
        if self.project is not None:
            self.project["defaults"] = text
        return True

    def apply_defaults_to_cabinets(self, values: dict, keys: list, names: list | None = None) -> int:
        """Chosen defaults on cabinets already made (after the user saw the preview): one model change, one Undo
        step. Their part exceptions stay. Returns how many cabinets changed."""
        from mobilya.services import defaults
        if not self.project or not self.document:
            return 0
        if self.form_is_dirty():
            self._message(tr("Apply or undo the form changes first, then change the part."), False)
            return 0
        models = [m for m in self.project.get("cabinets", []) if names is None or m["name"] in names]
        found = defaults.changes(models, values, keys)
        if not found:
            return 0
        units = [{"name": model["name"], "spec": asdict(cabinet)} for model, cabinet, _ in found]
        ok = self._dispatch("units_change", {**self._context(), "units": units, "title": "Apply defaults"})
        return len(units) if ok else 0

    def _enter_create_mode(self) -> None:
        self.selected = None
        self.close_part_page()
        self.form.clear_overrides()
        self.cabinet_list.blockSignals(True)
        self.cabinet_list.clearSelection()
        self.cabinet_list.setCurrentRow(-1)
        self.cabinet_list.blockSignals(False)
        self._set_identity("", {"x": 0, "y": 0, "z": self.position_inputs["z"].value(), "rotation": 0}, True)
        self.form.set_wall("auto")
        self.mode_label.setText(tr("＋ New cabinet: fill in the steps and press '＋ Add cabinet'."))
        self._update_summary()
        self._form_changed()
        self._fill_cutlist()
        self._refresh_exceptions()
        self.show_overview()

    def _fresh_form(self) -> None:
        """Quality round (N1): a new project (or no project at all) never starts from a cabinet the form only showed
        (another document's wall cabinet, with its height above the floor): while the form still holds that
        cabinet unchanged it goes back to the form the panel opened with, on the floor. What the user typed or a
        template chosen for the new project stays."""
        shown = getattr(self, "_shown_spec", None)
        if shown is None or self._spec() != shown:
            return
        self.selected = None
        self.form.clear_overrides()
        self._set_form(self._start_spec)
        self.position_inputs["z"].setValue(0.0)
        self._shown_spec = None

    def _cabinet_clicked(self, current: QListWidgetItem | None, _previous: Any = None) -> None:
        if current is None:
            return
        name = current.data(Qt.ItemDataRole.UserRole)
        if name == self.selected:
            return
        if self.selected is not None and self.form_is_dirty():
            choice = self.ask_unapplied()
            if choice == "apply":
                self.update_cabinet()
                if self.form_is_dirty():          # the change was refused: stay on this cabinet
                    choice = "cancel"
            if choice == "cancel":
                self._refresh_cabinet_list()      # put the list back on the cabinet being edited
                return
        self.selected = name
        self._load_selected()

    def _default_scopes(self) -> None:
        """With more than one unit the exports cover the whole project, until the user picks a scope. Bound parts
        placed in no cabinet are a unit of their own (November 2026): without it a project of a cabinet and a niche
        shelf, or of bound parts alone, showed an empty list for "Selected cabinet"."""
        units = len((self.project or {}).get("cabinets", [])) + (1 if self.loose_bound() else 0)
        if getattr(self, "_scope_touched", True) or units < 2 and (units == 0 or not self.loose_bound()):
            return
        for box in (self.cut_scope, self.drawing_scope, self.drill_scope):
            index = box.findData("project")
            if index >= 0 and box.currentIndex() != index:
                box.setCurrentIndex(index)

    def ask_unapplied(self, name: str | None = None) -> str:
        """'apply', 'discard' or 'cancel' when the form has changes the model does not have yet."""
        model = {"label": name} if name is not None else self._selected_model() or {}
        box = QMessageBox(self._dialog_parent())
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(tr("Unapplied changes"))
        box.setText(tr("The form has changes that are not applied to '{name}' yet.",
                       name=model.get("label", model.get("name", ""))))
        apply = box.addButton(tr("Apply changes"), QMessageBox.ButtonRole.AcceptRole)
        discard = box.addButton(tr("Discard changes"), QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(tr("Cancel"), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(apply)
        (box.exec if hasattr(box, "exec") else box.exec_)()
        clicked = box.clickedButton()
        return "apply" if clicked is apply else "discard" if clicked is discard else "cancel"

    def commit_typing(self) -> None:
        """A number typed but not yet confirmed with Enter counts: toolbar buttons do not take the focus."""
        for widget in (self.panel, self.outputs):
            for box in widget.findChildren(QAbstractSpinBox):
                box.interpretText()

    def _load_selected(self) -> None:
        model = self._selected_model()
        if model is None:
            return
        try:
            shown = self.shown_placement(model.get("placement", {}), Cabinet.of(model["parameters"]))
        except (TypeError, ValueError):
            shown = model.get("placement", {})
        self._set_identity(model.get("label", ""), shown, False)
        if getattr(self, "kitchen", None) is not None:
            self.kitchen.load_wall(model)
        self._set_form(Cabinet.of(model["parameters"]))
        self._shown_spec = self._spec()          # quality round (N1): the form holds this cabinet as it is
        self.mode_label.setText(tr("✎ Editing: {name}. For another cabinet press '＋ New cabinet'.",
                                   name=model.get("label", model.get("name", ""))))
        if self._part_roles and getattr(self, "_part_cabinet", None) != self.selected:
            self.close_part_page()
        self._update_summary()
        self._fill_cutlist()
        self._refresh_exceptions()
        self.show_overview()

    # ------------------------------------------------------------------ the new panel (November 2026, in trial)
    def modern_panel(self) -> bool:
        """The new panel: the cabinet at a glance first, the steps one click away (Settings › General)."""
        return bool(self.prefs.get(MODERN_PANEL, False))

    def set_modern_panel(self, on: bool) -> None:
        self.prefs.set(MODERN_PANEL, bool(on))
        self._apply_panel_mode()

    def _apply_panel_mode(self) -> None:
        if not hasattr(self, "overview"):
            return
        if self.modern_panel():
            self.show_overview()
            return
        self.overview_scroll.hide()
        self.back_bar.hide()
        self.form_scroll.show()
        self.help_box.show()

    def overview_shown(self) -> bool:
        return hasattr(self, "overview") and self.modern_panel() and not self.overview_scroll.isHidden()

    def show_overview(self) -> None:
        """The cabinet at a glance (the new panel only)."""
        if not hasattr(self, "overview") or not self.modern_panel():
            return
        self.back_bar.hide()
        self.form_scroll.hide()
        self.help_box.hide()
        self.overview_scroll.show()
        self.refresh_overview()

    def show_steps(self, key: str = "") -> None:
        """The steps as they are (with the way back above them); ``key``: the step opened."""
        if hasattr(self, "overview") and self.modern_panel():
            self.overview_scroll.hide()
            self.back_bar.show()
            self.form_scroll.show()
            self.help_box.show()
        if key:
            section = self.form.step(key)
            if section.is_expanded():
                QTimer.singleShot(0, lambda: scroll_to_top(self.form_scroll, section))
            else:
                section.set_expanded(True)

    def _steps_shown(self) -> None:
        """A step opened while the overview is shown (a lesson, a search, a hint): the steps come forward."""
        if self.overview_shown():
            self.show_steps()

    def go_to_field(self, key: str) -> None:
        """Open the step that holds a setting and put the cursor in it."""
        found = self._field_step(key)
        if found is None:
            return
        self.show_steps(found.key)
        widget = self.form._rows[key][1]
        QTimer.singleShot(0, lambda: (self.form_scroll.ensureWidgetVisible(widget, 0, 60), widget.setFocus(),
                                      self.form.show_help(key)))

    def _field_step(self, key: str):
        row = getattr(self.form, "_rows", {}).get(key)
        if row is None or row[0] is None:
            return None
        body = row[0].parentWidget()
        return next((s for s in self.form.sections if s.body is body), None)

    def _overview_part(self, role: str) -> None:
        """A part clicked in the overview's drawing: "This part" for a cabinet in the model, else its step."""
        if self._selected_model() is not None:
            self.show_part_page([role])
            return
        self.show_steps(step_of_role(role))

    def refresh_overview(self) -> None:
        if not self.overview_shown():
            return
        try:
            spec, error = self._spec(), ""
        except ValueError as exc:
            spec, error = None, str(exc)
        order = list(getattr(self.form, "_order", self.form.sections))
        sections = [s for s in order if not s.isHidden()]
        fields = self.form_fields()
        model = self._selected_model()
        name = model.get("label", "") if model else self.label_input.text().strip()
        cabinets = [(c["name"], c.get("label", "")) for c in (self.project or {}).get("cabinets", [])]
        self.overview.refresh(spec, error, name, model is not None, sections, fields, cabinets, self.selected or "")

    def form_fields(self) -> list[tuple[str, str, str]]:
        """(label, key, step title) of every setting of the form that is shown: the overview's search and, November
        2026, "Find a command" find them."""
        fields = []
        for key, (form, widget) in getattr(self.form, "_rows", {}).items():
            if form is None:                    # a retired row (November 2026): not a setting of the form any more
                continue
            label = form.labelForField(widget)
            text = label.text().strip() if label is not None and hasattr(label, "text") else ""
            section = self._field_step(key)
            if text and section is not None and not section.isHidden() and self.form.row_visible(key):
                fields.append((text, key, section.title))
        return fields

    def open_field(self, key: str) -> None:
        """A setting of the form found by "Find a command": the panel in front, the step open, the cursor in it."""
        if self.part_page_open():
            self.close_part_page()
        try:
            from mobilya.ui import workbench
            workbench.show_panel()
        except Exception:  # noqa: BLE001 - outside FreeCAD: the panel itself
            self.panel.show()
        self.go_to_field(key)

    def open_setting(self, category: int, title: str):
        """A setting of the centre found by "Find a command": the centre opened on it."""
        center = self.open_settings(category, run=False)
        go_to = getattr(center, "go_to", None)
        if go_to is not None:
            go_to(category, title)
        if self.host is not None:
            (getattr(center, "exec", None) or center.exec_)()
        return center

    def _overview_cabinet(self, name: str) -> None:
        """Another cabinet chosen above the overview ("" a new one); unapplied form edits are never lost."""
        if not name:
            if self.selected is not None and self.form_is_dirty():
                self._message(tr("Apply or undo the form changes first, then pick another cabinet."), False)
            elif self.selected is not None:
                self._enter_create_mode()
        elif name != self.selected:
            self.select_cabinet(name)
        self.refresh_overview()

    # ------------------------------------------------------------------ the product tree (November 2026)
    def show_product_tree(self, on: bool) -> None:
        """The product tree under the cabinets in their window, or not; remembered for the next session."""
        if self.tree_button.isChecked() != bool(on):
            self.tree_button.setChecked(bool(on))          # comes back here through ``toggled``
            return
        self.product_tree.setVisible(bool(on))
        self.tree_host.setVisible(bool(on))
        self.prefs.set("product_tree", bool(on))
        self._refresh_tree()

    def _refresh_tree(self) -> None:
        """Draw the tree again from the project (only while it is shown) and show the selected cabinet or part."""
        tree = getattr(self, "product_tree", None)
        if tree is None or tree.isHidden():
            return
        from mobilya.services.product_tree import project_tree
        tree.set_tree(project_tree(self.project))
        if self.selected:
            tree.mark(self.selected, self._part_roles if self.part_page_open() else ())

    def select_from_tree(self, owner: str, roles: list[str]) -> bool:
        """A part clicked in the product tree: its cabinet selected, "This part" opened and the part selected in 3D."""
        if not self.select_parts(owner, roles):
            self._refresh_tree()             # refused (unsent form edits): the tree shows what is selected again
            return False
        self._select_in_view()
        return True

    def cabinet_from_tree(self, owner: str) -> bool:
        """A cabinet clicked in the product tree: selected, with its steps (not "This part")."""
        if owner == self.selected:
            if self.part_page_open():
                self.close_part_page()
            return True
        done = self.select_cabinet(owner)
        if not done:
            self._refresh_tree()
        return done

    def select_cabinet(self, name: str) -> bool:
        """Select a cabinet picked in the 3D view; unsent form edits are never discarded."""
        if name == self.selected or self._busy or not self.project:
            return False
        if not any(c["name"] == name for c in self.project["cabinets"]):
            return False
        if self.form_is_dirty():
            self._message(tr("Apply or undo the form changes first, then pick another cabinet."), False)
            return False
        self.selected = name
        self._refresh_cabinet_list()
        self._load_selected()
        return True

    # ------------------------------------------------------------------ state
    def _controls(self) -> None:
        idle = not self._busy
        ready = self.cad is not None and idle
        has_project = ready and self.document is not None
        has_cabinets = has_project and bool(self.project and self.project["cabinets"])
        valid = not self._spec_error
        for button in (self.new_button, self.open_button):
            button.setEnabled(ready)
        self.create_button.setEnabled(ready and valid)
        self.update_button.setEnabled(ready and valid and self.selected is not None)
        self.duplicate_button.setEnabled(ready and self.selected is not None)
        self.delete_button.setEnabled(ready and self.selected is not None)
        self.new_cabinet_button.setEnabled(idle)
        # A project with only a room or only bound parts is worth saving too.
        has_content = has_project and bool(self.project and (self.project.get("cabinets") or self.project.get("room")
                                                              or self.project.get("bound")))
        self.save_button.setEnabled(has_content)
        has_bound = has_project and bool(self.project and self.project.get("bound"))     # stage BP1
        for button in (self.export_button, self.report_button, self.step_button):
            button.setEnabled(has_cabinets or has_bound)
        self.fronts_checkbox.setEnabled(has_cabinets)
        for button in self.view_buttons.values():
            button.setEnabled(has_project)
        self.cabinet_list.setEnabled(idle)
        self.exceptions_box.set_enabled(ready)
        self.native_box.set_enabled(ready)
        self.part_page.set_enabled(ready)
        if getattr(self, "hosted_page", None) is not None:      # November 2026: its place buttons (drawn while busy)
            self.hosted_page.set_enabled(ready)
        self.part_hint.setVisible(self.selected is not None)
        self.choose_part_button.setEnabled(idle and self.selected is not None)
        offline_ready = valid or bool(self.project and self.project["cabinets"])
        self.drawing_pdf_button.setEnabled(offline_ready)
        for button in (self.drill_pdf_button, self.cnc_button, self.hole_csv_button):
            button.setEnabled(offline_ready)
        self.create_button.setObjectName("primary" if self.selected is None else "")
        # November 2026: the apply button waits (green) while the form differs from the cabinet, else it is idle.
        waiting = self.selected is not None and getattr(self, "_dirty", False)
        self.update_button.setObjectName("apply" if waiting else "applyIdle")
        self.update_button.setToolTip(tr("The form differs from the selected cabinet: update it with these values")
                                      if waiting else tr("The form matches the selected cabinet; nothing to apply"))
        for button in (self.create_button, self.update_button):
            button.style().unpolish(button)
            button.style().polish(button)
        self._arrange_actions(self.selected is not None)
        self.materials_button.setEnabled(idle and has_cabinets)
        if getattr(self, "types", None) is not None:
            self.types.controls()
        if getattr(self, "production", None) is not None:
            self.production.controls()
        if getattr(self, "kitchen", None) is not None:
            self.kitchen.controls()
        if getattr(self, "bound", None) is not None:
            self.bound.controls()
        if getattr(self, "own_templates", None) is not None:
            self.own_templates.controls()
        if getattr(self, "reference_volumes", None) is not None:
            self.reference_volumes.controls()

    def _arrange_actions(self, editing: bool) -> None:
        """The form's buttons: a new cabinet has only '＋ Add cabinet'; a cabinet being edited has '✓ Apply changes'
        first and wider, '＋ Add cabinet' (a new one with these values) beside it."""
        if editing == self._editing_actions:
            return
        self._editing_actions = editing
        row = self.action_row
        for button in (self.create_button, self.update_button):
            row.removeWidget(button)
        order = (self.update_button, self.create_button) if editing else (self.create_button, self.update_button)
        for button in order:
            row.addWidget(button, 3 if button is order[0] else 2)
        self.update_button.setVisible(editing)
        self.create_button.setToolTip(tr("Add another cabinet to the project with the values in the form; the "
                                         "selected cabinet stays as it is") if editing else
                                      tr("Add a new cabinet to the project with the values in the form"))

    def _order_tabs(self) -> None:
        """The outputs in the order of the work: the drawings, the lists from the saw to the hardware, the cost, the
        production files; then the room's own outputs; the render last (November 2026)."""
        order = [self.drawing_tab, self.sheets.tab, self.exploded.tab, self.assembly.tab, self.cutlist_tab,
                 self.sheet_tab, self.drill_tab, self.hardware_tab, self.packing.tab, self.cost_tab, self.production.tab,
                 self.kitchen.tab, self.render.tab]
        for place, tab in enumerate(order):
            index = self.tabs.indexOf(tab)
            if index >= 0 and index != place:
                self.tabs.tabBar().moveTab(index, place)

    def open_assembly(self) -> None:
        """November 2026: the Assembly guide tab of the drawings and lists."""
        self.tabs.setCurrentWidget(self.assembly.tab)
        self.assembly.rebuild()

    def show_output_tab(self, tab: QWidget) -> None:
        """November 2026: the drawings and lists in front on this tab ("Find a command")."""
        self.tabs.setCurrentWidget(tab)
        try:
            from mobilya.ui import workbench
            workbench.show_outputs()
        except Exception:                        # outside FreeCAD: the outputs window itself
            self.outputs.show()

    def open_packing(self) -> None:
        """November 2026: the Packing tab of the drawings and lists, packed at once."""
        self.tabs.setCurrentWidget(self.packing.tab)
        try:
            from mobilya.ui import workbench
            workbench.show_outputs()
        except Exception:                        # outside FreeCAD: the outputs window itself
            self.outputs.show()
        self.packing.run()

    def can(self, action: str) -> bool:
        """Command availability for the FreeCAD toolbar/menu."""
        return {
            "add": self.create_button.isEnabled(), "update": self.update_button.isEnabled(),
            "duplicate": self.duplicate_button.isEnabled(), "delete": self.delete_button.isEnabled(),
            "save": self.save_button.isEnabled(), "outputs": self.export_button.isEnabled(),
            "drawing": self.drawing_pdf_button.isEnabled(), "drilling": self.drill_pdf_button.isEnabled(),
            "production": bool((self.project or {}).get("cabinets")) and not self._busy,
            "bends": self._selected_model() is not None and not self._busy and self.cad is not None,
        }.get(action, self.cad is not None and not self._busy)

    def _dispatch(self, kind: str, payload: dict[str, Any] | None = None) -> bool:
        if self._busy:
            return False
        if self.cad is None:
            self._message(tr("FreeCAD is not available here; model changes need the Freeniture workbench."), False)
            return False
        self._busy = True
        self._controls()
        ok = False
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            result = run_task(kind, payload or {}, self.cad)
        except FurnitureError as exc:
            self._message(str(exc), False)
        except ValueError as exc:
            self._message(str(exc), False)
        except Exception:
            LOG.exception("Panel operation %s failed", kind)
            self._message(tr("The operation failed. Details are in the Freeniture log file."), False)
        else:
            ok = True
            self._success(result)
        finally:
            QApplication.restoreOverrideCursor()
            self._busy = False
            self._controls()
        if ok and kind in NEW_THINGS:
            self.show_new_in_3d()
        self.operation_done.emit(kind, ok)
        return ok

    def show_new_in_3d(self) -> None:
        """After a new cabinet (or a kitchen, a piece, a template): the project's 3D view in front, turned to the
        isometric view and fitted, whatever was showing (a drawing page, the outputs tab)."""
        try:
            import FreeCADGui  # noqa: F401 - only inside FreeCAD
            from mobilya.ui import workbench
            if workbench._state.get("app") is self:
                workbench.show_3d_view()
        except (ImportError, AttributeError, RuntimeError):
            return
        self.set_view("isometric")

    def _context(self) -> dict[str, Any]:
        return {"document": self.document, "name": self.selected}

    # ------------------------------------------------------------------ commands
    def new_project(self) -> None:
        self._dispatch("new_project")

    def refresh(self) -> None:
        if self.document:
            self._dispatch("refresh", self._context())

    def follow_document(self, document: str | None) -> None:
        """Show the project FreeCAD has active (called when the user switches documents).

        Quality round (N2): changes typed in the form and not applied yet are never dropped silently. They are kept
        with their project (no question: FreeCAD, a lesson or a script may switch documents at any time) and come back
        into the form when FreeCAD shows that project again."""
        if self._busy or document == self.document:
            return
        if self.document and self.selected is not None and self.form_is_dirty():
            try:
                self._parked[self.document] = (self.selected, self._spec(), self.label_input.text())
            except ValueError:
                pass
            else:
                model = self._selected_model() or {}
                self._message(tr("The changes to '{name}' are kept; they come back when you return to its project.",
                                 name=model.get("label", self.selected)), True)
        if document is None:
            self.document, self.project, self.selected = None, None, None
            self._refresh_project_label()
            self._refresh_cabinet_list()
            self._refresh_analysis()
            self._fresh_form()
            self._enter_create_mode()
            return
        if self._dispatch("select", {"document": document}):
            self._unpark(document)

    def _unpark(self, document: str) -> None:
        """The edits kept for a project go back into the form (its cabinet selected again)."""
        parked = self._parked.pop(document, None)
        if parked is None:
            return
        name, spec, label = parked
        if not any(c["name"] == name for c in (self.project or {}).get("cabinets", [])):
            return
        if self.selected != name:
            self.selected = name
            self._refresh_cabinet_list()
            self._load_selected()
        self._set_form(spec)
        self.label_input.setText(label)
        self._message(tr("Your unapplied changes to '{name}' are back in the form.", name=label or name), True)

    def create_cabinet(self) -> None:
        self.commit_typing()
        try:
            spec = self._spec()
        except ValueError as exc:
            self._message(str(exc), False)
            return
        # November 2026: adding while a cabinet is selected (its place and name are in the form) made the new one
        # stand inside it, under its name: a new cabinet goes beside the others, with a name of its own.
        selected = self._selected_model()
        label = self._label()
        if selected is not None and label == selected.get("label"):
            key = self.preset_selector.currentData()
            chosen = PRESETS_BY_KEY[key].title if key in PRESETS_BY_KEY and self._shown_spec is None else label
            label = self._new_label(chosen, chosen != label)
        cabinets = (self.project or {}).get("cabinets", [])
        placement = self._placement(spec, creating=True, auto=True if selected is not None else None)
        inside = overlapping(cabinets, spec, placement)
        if inside:                               # a place typed by hand that another cabinet takes: beside the run
            placement = self._placement(spec, creating=True, auto=True)
            self._message(tr("That place is taken by '{names}': the cabinet goes beside the others.",
                             names="', '".join(inside)), False)
        self._dispatch("create", {"document": self.document, "spec": asdict(spec), "label": label,
                                  "placement": placement})

    def _new_label(self, label: str, title: bool = False) -> str:
        """The next free name of a series ("Kapaklı alt dolap 3" after 1 and 2); ``title``: a template's title, whose
        series starts at 1."""
        base = label.strip() if title else (re.sub(r"\s+\d+$", "", label).strip() or tr("Cabinet"))
        taken = [c.get("label", "") for c in (self.project or {}).get("cabinets", [])]
        numbers = [int(m.group(1)) for t in taken if (m := re.fullmatch(re.escape(base) + r" (\d+)", t))]
        return f"{base} {max(numbers, default=0 if title else 1) + 1}"

    def update_cabinet(self) -> None:
        self.commit_typing()
        if not self._selected_model():
            return
        try:
            spec = self._spec()
        except ValueError as exc:
            self._message(str(exc), False)
            return
        placement = self._placement(spec, creating=False)
        moved_to, delta, followers = room_in_run((self.project or {}).get("cabinets", []), self._selected_model(),
                                                 spec, placement)
        placement = moved_to                # a top reaching past its left side moves it right, out of the way
        if not followers:
            self._dispatch("update", {**self._context(), "spec": asdict(spec), "label": self._label(),
                                      "placement": placement})
            return
        # Wider or narrower: the cabinets standing against it on the right move with it, in one Undo step.
        units = [{"name": self.selected, "spec": asdict(spec), "label": self._label(), "placement": placement}]
        units += [{"name": other["name"], "placement": moved} for other, moved in followers]
        if self._dispatch("units_change", {**self._context(), "title": "Resize cabinet", "units": units}):
            self._message(tr("{count} cabinets next to it moved {distance} mm to keep the run closed.",
                             count=len(followers), distance=f"{delta:+g}"), True)

    def duplicate_selected(self) -> None:
        model = self._selected_model()
        if model is None:
            return
        spec = Cabinet.of(model["parameters"])
        z = model.get("placement", {}).get("z", 0.0)
        target = self.kitchen.placement(spec, z, self.project["cabinets"], "auto", None) or \
            next_position(self.project["cabinets"], spec, z)
        self._dispatch("create", {"document": self.document, "spec": asdict(spec),
                                  "label": tr("{name} copy", name=model.get("label", tr("Cabinet"))),
                                  "placement": target})

    # ------------------------------------------------------------------ part exceptions (stage O1)
    def _refresh_exceptions(self) -> None:
        model = self._selected_model()
        if model is None:
            self.exceptions_box.set_rows([])
            return
        from mobilya.services.overrides import exceptions
        try:
            rows = exceptions(Cabinet.of(model["parameters"]), model.get("placement", {}).get("z", 0.0))
        except (TypeError, ValueError):
            rows = []
        self.exceptions_box.set_rows(rows, enabled=self.cad is not None and not self._busy)
        self._refresh_native()

    def reset_exception(self, role: str, key: str, orphan: bool = False) -> bool:
        """A part back to the rule (or an exception without a part removed): one model change, one Undo step."""
        if self._selected_model() is None:
            return False
        if self.form_is_dirty():
            self._message(tr("Apply or undo the form changes first, then change the part."), False)
            return False
        title = "Remove part exception" if orphan else "Reset part to the rule"
        return self._dispatch("part_change", {**self._context(), "changes": [(role, key, None)], "title": title})

    # ------------------------------------------------------------------ "This part" (stage O2)
    @staticmethod
    def _elevation(model: dict[str, Any]) -> float:
        return model.get("placement", {}).get("z", 0.0)

    def part_page_open(self) -> bool:
        return self.cabinet_stack.currentWidget() is self.part_scroll

    def select_parts(self, owner: str, clicked: list[str]) -> bool:
        """Parts clicked in the 3D view or the tree (roles of the clicked objects; several of one cabinet change
        together): select their cabinet and open "This part". Unsent form edits are never discarded."""
        if self._busy or not self.project:
            return False
        model = next((c for c in self.project["cabinets"] if c["name"] == owner), None)
        if model is None:
            return False
        if owner != self.selected:
            if not self.select_cabinet(owner):
                return False
        elif self.form_is_dirty():
            self._message(tr("Apply or undo the form changes first, then change the part."), False)
            return False
        spec = Cabinet(**self._selected_model()["parameters"])
        targets = [found for found in (part_editor.target(spec, role) for role in clicked) if found is not None]
        if not targets:
            if self.part_page_open():
                self.close_part_page()
            if clicked:
                self._message(tr("This part follows the rules only (legs and feet have no part settings)."), False)
            return False
        roles = list(dict.fromkeys(found.role for found in targets))
        focus = "handle" if all(found.focus == "handle" for found in targets) else ""
        return self.show_part_page(roles, focus, from_view=True)

    def show_clicked_hole(self, roles: list[str], picked: Any) -> None:
        """A click on a part in the 3D model: on a hole the rules drilled, its card at the top of "This part" (change
        it or leave it out on this part); on a groove, rabbet, hole or edge profile of the part's own, that operation
        opened to change (November 2026); elsewhere nothing."""
        model = self._selected_model()
        if model is None or len(roles) != 1 or picked is None or not self.part_page_open():
            self.part_page.show_hole(None)
            return
        spec = Cabinet.of(model["parameters"])
        target = part_editor.target(spec, roles[0])
        role = target.role if target else roles[0]
        point = part_editor.cabinet_point(picked, model.get("placement", {}))
        try:
            hit = part_editor.feature_at(spec, role, point, self._elevation(model))
        except ValueError:
            hit = None
        if hit is not None and self.part_page.show_feature(hit):
            return
        if hit is None:                 # the plain board: the machining form takes the face and edge clicked
            self.part_page.aim(part_editor.board_spot(spec, role, point))
        self.part_page.show_hole(part_editor.hole_at(spec, role, point, 0.6, self._elevation(model)))

    def preview_machining(self, what: Any) -> None:
        """November 2026: the operation being set (its text) or a hole card's values (a dict) shown on the part in the
        3D view; None takes the preview away. Drawn by the view hook, never into the document."""
        hook = self.view_hooks.get("operation_preview")
        if hook is None or not self.document:
            return
        polygons: list = []
        model = self._selected_model()
        if what and model is not None and len(self._part_roles) == 1:
            from mobilya.services.operation_preview import hole_polygons, operation_polygons
            spec = Cabinet.of(model["parameters"])
            placement = model.get("placement", {}) or {}
            try:
                if isinstance(what, str):
                    polygons = operation_polygons(spec, self._part_roles[0], what, placement)
                else:
                    polygons = hole_polygons(spec, what["spot"], what["diameter"], what["depth"], what["u"],
                                             what["v"], placement)
            except (ValueError, KeyError):
                polygons = []
        try:
            hook(self.document, polygons)
        except Exception:  # noqa: BLE001 - the preview is a convenience
            LOG.info("The machining preview could not be drawn", exc_info=True)

    def copy_operations(self, text: str) -> bool:
        """November 2026: operations of the part shown copied, to paste on other parts (their faces and edges keep
        their meaning: the front edge, the outer face)."""
        model = self._selected_model()
        if model is None or len(self._part_roles) != 1 or not text:
            return False
        try:
            items = part_editor.copy_operations(Cabinet.of(model["parameters"]), self._part_roles[0], text)
        except ValueError as exc:
            self.part_page.show_status(str(exc), False)
            return False
        self.part_page.set_clipboard(items)
        self._refresh_part_page()
        self.part_page.show_status(tr("Copied. Click another part (Ctrl+click for several) and press Paste."), True)
        return True

    def paste_operations(self) -> bool:
        """November 2026: the copied operations put on every part shown, one Undo step; refused with the reason when
        one does not fit or meets a hole."""
        model = self._selected_model()
        items = self.part_page.clipboard
        if model is None or not items or not self._part_roles:
            return False
        spec = Cabinet.of(model["parameters"])
        changes = []
        try:
            for role in self._part_roles:
                text = part_editor.paste_text(spec, role, items)
                if text != spec.overrides_by_role().get(role, {}).get("ops", ""):
                    changes.append((role, "ops", text))
        except ValueError as exc:
            self.part_page.show_status(str(exc), False)
            return False
        if not changes:
            self.part_page.show_status(tr("The part has these operations already."), False)
            return False
        return self.change_parts(changes, "Change part")

    def change_hole(self, request: dict) -> bool:
        """November 2026: a hole card's change of a rule's hole on its part (change, leave out, back to the rule) as
        one part exception; refused with the drilling plan's reason."""
        model = self._selected_model()
        if model is None or not request:
            return False
        spec = Cabinet.of(model["parameters"])
        spot = request["spot"]
        try:
            if request.get("action") == "reset":
                changes = part_editor.hole_reset(spec, spot)
            else:
                changes = part_editor.hole_change(spec, spot, off=request.get("action") == "off",
                                                  diameter=request.get("diameter"), depth=request.get("depth"),
                                                  u=request.get("u"), v=request.get("v"),
                                                  elevation=self._elevation(model))
        except ValueError as exc:
            self.part_page.show_status(str(exc), False)
            return False
        return self.change_parts(changes, "Change part")

    # ------------------------------------------------------------------ machining templates (October 2026)
    def _operation_templates(self) -> dict[str, str]:
        from mobilya.services import operation_templates
        try:
            return operation_templates.templates(self.settings.data_dir)
        except FurnitureError as exc:
            self._message(str(exc), False)
            return {}

    def save_operation_template(self, name: str, text: str) -> None:
        """Keep a part's operations as a machining template (in the user data folder; asks before replacing)."""
        from mobilya.services import operation_templates
        try:
            name = operation_templates.check_name(name)
            replace_it = False
            if name in self._operation_templates() and self._operation_templates()[name] != text:
                answer = QMessageBox.question(self._dialog_parent(), tr("Machining template"),
                                              tr("A template '{name}' exists. Replace it?", name=name))
                if answer != QMessageBox.StandardButton.Yes:
                    return
                replace_it = True
            operation_templates.save(self.settings.data_dir, name, text, replace_it)
        except (ValueError, FurnitureError) as exc:
            self.part_page.show_status(str(exc), False)
            return
        self.part_page.templates = self._operation_templates()
        self._refresh_part_page()
        self.part_page.show_status(tr("Template kept: {name}", name=name), True)

    def delete_operation_template(self, name: str) -> None:
        from mobilya.services import operation_templates
        try:
            operation_templates.delete(self.settings.data_dir, name)
        except FurnitureError as exc:
            self.part_page.show_status(str(exc), False)
            return
        self.part_page.templates = self._operation_templates()
        self._refresh_part_page()
        self.part_page.show_status(tr("Template removed: {name}", name=name), True)

    def show_part_page(self, roles: list[str] | tuple[str, ...], focus: str = "", from_view: bool = False) -> bool:
        """Open "This part" for these parts of the selected cabinet; opened from the menu or the exceptions list,
        the parts are selected in the 3D view too (so the user sees which one it is)."""
        model = self._selected_model()
        if model is None:
            return False
        if self.form_is_dirty():
            self._message(tr("Apply or undo the form changes first, then change the part."), False)
            return False
        try:
            page = part_editor.describe(Cabinet.of(model["parameters"]), roles, self._elevation(model), focus)
        except ValueError as exc:
            self._message(str(exc), False)
            return False
        self._part_roles, self._part_focus, self._part_cabinet = tuple(page.roles), page.focus, self.selected
        self.part_page.set_page(page, model.get("label", ""), self.cad is not None and not self._busy)
        self.part_page.show_status("", True)
        self.cabinet_stack.setCurrentWidget(self.part_scroll)
        self.part_scroll.verticalScrollBar().setValue(0)
        self._controls()
        if not from_view:
            self._select_in_view()
        if not self.product_tree.isHidden():
            self.product_tree.mark(self.selected, self._part_roles)
        return True

    def close_part_page(self) -> None:
        self._part_roles, self._part_focus = (), ""
        self.preview_machining(None)
        if hasattr(self, "cabinet_stack"):
            self.cabinet_stack.setCurrentWidget(self.form_page)

    def _refresh_part_page(self) -> None:
        if not self._part_roles:
            return
        model = self._selected_model()
        if model is None or self.selected != getattr(self, "_part_cabinet", None):
            self.close_part_page()
            return
        try:
            page = part_editor.describe(Cabinet.of(model["parameters"]), self._part_roles, self._elevation(model),
                                        self._part_focus)
        except ValueError:
            self.close_part_page()          # the part is gone (e.g. Undo of the shelf count)
            return
        self.part_page.set_page(page, model.get("label", ""), self.cad is not None and not self._busy)

    def change_parts(self, changes: list, title: str = "Change part") -> bool:
        """Settings of the selected cabinet's parts: [(role, key, value or None)], one model change and one Undo
        step through the command layer (``part_change``); refused with the domain's reason."""
        changes = [tuple(change) for change in changes]
        if not changes or self._selected_model() is None:
            return False
        if self.form_is_dirty():
            self._message(tr("Apply or undo the form changes first, then change the part."), False)
            return False
        heights = [change for change in changes if change[1] == "front_height"]
        if heights:                     # November 2026: a drawer's front height is the cabinet's drawer heights
            role, _, value = heights[-1]
            return self.set_drawer_height(role, value)
        ok = self._dispatch("part_change", {**self._context(), "changes": changes, "title": title})
        if ok:
            self._select_in_view()
        return ok

    def edit_in_formniture(self, role: str) -> bool:
        """November 2026: open Formniture on a front of the selected cabinet (``view_hooks["formniture"]``); its
        design comes back through ``change_parts_of`` (one Undo step)."""
        model = self._selected_model()
        if model is None or not self.document:
            return False
        if self.form_is_dirty():
            self._message(tr("Apply or undo the form changes first, then change the part."), False)
            return False
        from formniture.services.session import target_from
        try:
            target = target_from(Cabinet.of(model["parameters"]), self.document, self.selected,
                                 model.get("label", ""), role)
        except ValueError as exc:
            self._message(str(exc), False)
            return False
        hook = self.view_hooks.get("formniture")
        if hook is None:
            return False
        self.preview_machining(None)
        hook(target)
        return True

    def draw_shape(self, role: str) -> bool:
        """November 2026: a board of the selected cabinet drawn in FreeCAD's Sketcher (``part_shape_sketch``)."""
        if self._selected_model() is None or not self.document:
            return False
        if self.form_is_dirty():
            self._message(tr("Apply or undo the form changes first, then change the part."), False)
            return False
        self.preview_machining(None)
        return self._dispatch("shape_sketch", {**self._context(), "role": role})

    def take_shape(self, role: str) -> bool:
        """November 2026: the drawing back as the board's shape (``part_shape_take``, one Undo step)."""
        if self._selected_model() is None or not self.document:
            return False
        return self._dispatch("shape_take", {**self._context(), "role": role})

    def bend_dialog(self, chosen: str = "") -> Any:
        """November 2026: the selected cabinet's bends on a cube (``bend_cube.BendDialog``), not shown yet; None
        without a cabinet."""
        from .bend_cube import BendDialog
        model = self._selected_model()
        if model is None or not self.document:
            return None
        spec = Cabinet.of(model["parameters"])
        kerf = (spec.kerf_width, spec.kerf_pitch, spec.kerf_skin)
        saved = self.prefs.get("kerfs", None)
        if not spec.bends and isinstance(saved, (list, tuple)) and len(saved) == 3:
            kerf = tuple(float(v) for v in saved)       # the first bend takes the workshop's kerfs

        def check(texts: tuple, values: tuple) -> str:
            try:
                replace(spec, bends=tuple(texts), kerf_width=values[0], kerf_pitch=values[1], kerf_skin=values[2])
            except ValueError as exc:
                return str(exc)
            return ""
        return BendDialog((spec.width, spec.height, spec.depth), spec.bends, kerf, spec.panel_thickness, check,
                          chosen, self.panel)

    def open_bends(self, chosen: str = "") -> bool:
        """November 2026: bend the selected cabinet's edges on a cube; OK applies them as one Undo step."""
        if self.form_is_dirty():
            self._message(tr("Apply or undo the form changes first, then change the part."), False)
            return False
        dialog = self.bend_dialog(chosen if isinstance(chosen, str) else "")
        if dialog is None:
            return False
        if not (getattr(dialog, "exec", None) or dialog.exec_)():
            return False
        return self.apply_bends(dialog.texts(), dialog.kerf, dialog.kerf_default)

    def apply_bends(self, texts: tuple, kerf: tuple, default: bool = False) -> bool:
        """The cabinet's bent edges and kerfs as the cube window gives them (one Undo step); the kerfs kept as the
        workshop's default when asked."""
        if default:
            self.prefs.set("kerfs", [float(v) for v in kerf])
        model = self._selected_model()
        if model is None or not self.document:
            return False
        spec = Cabinet.of(model["parameters"])
        width, pitch, skin = (float(v) for v in kerf)
        return self._change_spec(model, spec, {"bends": tuple(texts), "kerf_width": width, "kerf_pitch": pitch,
                                               "kerf_skin": skin}, tr("The edges were bent as set."))

    def _change_spec(self, model: dict, spec: Cabinet, changes: dict, done: str) -> bool:
        try:
            new = replace(spec, **changes)
        except ValueError as exc:
            self._message(str(exc), False)
            return False
        if new == spec:
            return False
        ok = self._dispatch("units_change", {**self._context(), "title": "Bend an edge",
                                             "units": [{"name": model["name"], "spec": asdict(new)}]})
        if ok and self.part_page_open():
            self._refresh_part_page()
        if ok:
            self._message(done, True)
        return ok

    def change_parts_of(self, name: str, changes: list, title: str = "Change part") -> bool:
        """The same for the parts of any cabinet of the project (the material window across the project): one Undo
        step for that cabinet."""
        if name == self.selected:
            return self.change_parts(changes, title)
        changes = [tuple(change) for change in changes]
        if not changes or not self.document:
            return False
        if self.form_is_dirty():
            self._message(tr("Apply or undo the form changes first, then change the part."), False)
            return False
        return self._dispatch("part_change", {"document": self.document, "name": name, "changes": changes,
                                              "title": title})

    def all_handles(self, how: str) -> bool:
        """Every handle of the selected cabinet: at the top, in the centre, at the bottom or by the rule (the cabinet's
        handle position; the handles' own alignments and moves go), or 10 mm up or down; one Undo step."""
        model = self._selected_model()
        if model is None or not self.document:
            return False
        if self.form_is_dirty():
            self._message(tr("Apply or undo the form changes first, then change the part."), False)
            return False
        spec = Cabinet.of(model["parameters"])
        if how in ("up", "down"):
            roles = [role for role in part_editor.handle_roles(spec, self._elevation(model))]
            if not roles:
                self._message(tr("This cabinet has no handle to move."), False)
                return False
            try:
                changes = part_editor.step_changes(spec, roles, "handle_offset", 1 if how == "up" else -1,
                                                   self._elevation(model))
            except ValueError as exc:
                self._message(str(exc), False)
                return False
            return self.change_parts(changes)
        kept = tuple(o for o in spec.overrides if o.key not in ("handle_align", "handle_offset"))
        new = replace(spec, handle_position=how, overrides=kept,     # November 2026: the drawers' own handles too
                      drawer_handle_position=how if spec.drawer_handles == "own" else spec.drawer_handle_position)
        if new == spec:
            self._message(tr("The handles are there already."), True)
            return False
        ok = self._dispatch("units_change", {**self._context(), "title": "Align the handles",
                                             "units": [{"name": model["name"], "spec": asdict(new)}]})
        if ok and self.part_page_open():
            self._refresh_part_page()
        return ok

    def hinge_info(self, roles: list[str] | tuple[str, ...]) -> tuple[str, str] | None:
        """November 2026: the hinge a door takes (``Cabinet.hinge_arm``: straight, half crank, inset crank) and why, in
        the workshop's words; None for no hinged door."""
        model = self._selected_model()
        if model is None or not roles:
            return None
        try:
            cabinet = Cabinet.of(model["parameters"])
        except (TypeError, ValueError):
            return None
        if cabinet.door_system == "sliding":
            return None
        leaf = next((l for l in cabinet.door_leaves() if l.role == roles[0]), None)
        if leaf is None:
            return None
        arm = cabinet.hinge_arm(leaf)
        if arm == "inset":
            why = tr("the door sits inside the opening (inset)")
        elif arm == "half" and cabinet.door_overlay == "half" and cabinet.hinge_upright(leaf) in ("left", "right", ""):
            why = tr("half overlay: the cabinet shares its side with the next one")
        elif arm == "half":
            why = tr("it shares the board it hangs on with the door beside it")
        else:
            why = tr("the door covers the carcass edge (full overlay)")
        return arm, why

    def sliding_choices(self) -> tuple[str, list] | None:
        """The sliding cabinet's track ("generic:<type>" or a maker's key) and every system: (title, key, type, why it
        is not built yet or "")."""
        from mobilya.domain.sliding import SYSTEMS
        model = self._selected_model()
        if model is None:
            return None
        try:
            cabinet = Cabinet.of(model["parameters"])
        except (TypeError, ValueError):
            return None
        if cabinet.door_system != "sliding":
            return None
        choice = cabinet.sliding_maker.key if cabinet.sliding_maker is not None else f"generic:{cabinet.sliding_system}"
        systems = [(tr("Freeniture generic · {system} (check with your catalogue)", system=tr(system.name)),
                    f"generic:{key}", system.carrier, "") for key, system in SYSTEMS.items()]
        systems += [(maker.title, maker.key, maker.carrier, maker.buildable)
                    for maker in sorted(self.catalog.sliding, key=lambda m: (m.brand.casefold(), m.title.casefold()))]
        return choice, systems

    def set_sliding_system(self, choice: str) -> bool:
        """November 2026: the selected sliding cabinet's track, from a door's page: one Undo step."""
        from mobilya.domain import suppliers
        model = self._selected_model()
        if model is None or not self.document or not choice:
            return False
        if self.form_is_dirty():
            self._message(tr("Apply or undo the form changes first, then change the part."), False)
            return False
        spec = Cabinet.of(model["parameters"])
        if choice.startswith("generic:"):
            changes = {"sliding_system": choice.split(":", 1)[1], "sliding_maker": None}
        else:
            maker = suppliers.find(self.catalog.sliding, choice)
            if maker is None or maker.buildable:
                self._message(maker.buildable if maker is not None else
                              tr("That sliding system is not in your catalogue."), False)
                return False
            changes = {"sliding_system": maker.carrier, "sliding_maker": maker}
        try:
            new = replace(spec, **changes)
        except ValueError as exc:
            self._message(str(exc), False)
            return False
        if new == spec:
            return False
        ok = self._dispatch("units_change", {**self._context(), "title": "Change hardware",
                                             "units": [{"name": model["name"], "spec": asdict(new)}]})
        if ok:
            self._load_selected()
            if self.part_page_open():
                self._refresh_part_page()
        return ok

    def runner_choices(self) -> tuple[list[tuple[str, str]], str]:
        """The drawer runner systems to choose from ("Freeniture standard" first) and the selected cabinet's."""
        model = self._selected_model()
        current = ""
        if model is not None:
            system = (model.get("parameters") or {}).get("runner_system")
            current = system.get("key", "") if isinstance(system, dict) else getattr(system, "key", "") or ""
        systems = sorted(self.catalog.runners, key=lambda s: (s.brand.casefold(), s.title.casefold()))
        return [(tr("Freeniture standard (no maker)"), "")] + [(s.title, s.key) for s in systems], current

    def set_runner_system(self, key: str) -> bool:
        """November 2026: the selected cabinet's drawer runners, from a drawer's page: one Undo step."""
        from mobilya.domain import suppliers
        model = self._selected_model()
        if model is None or not self.document:
            return False
        if self.form_is_dirty():
            self._message(tr("Apply or undo the form changes first, then change the part."), False)
            return False
        spec = Cabinet.of(model["parameters"])
        system = suppliers.find(self.catalog.runners, key) if key else None
        if key and system is None:
            self._message(tr("That runner system is not in your catalogue."), False)
            return False
        if (getattr(spec.runner_system, "key", "") or "") == key:
            return False
        try:
            new = replace(spec, runner_system=system)
        except ValueError as exc:
            self._message(str(exc), False)
            return False
        ok = self._dispatch("units_change", {**self._context(), "title": "Change hardware",
                                             "units": [{"name": model["name"], "spec": asdict(new)}]})
        if ok:
            self._load_selected()
            if self.part_page_open():
                self._refresh_part_page()
        return ok

    def step_parts(self, key: str, direction: int) -> bool:
        """▲ / ▼ on "This part": every selected shelf one pin row, every selected handle 10 mm."""
        model = self._selected_model()
        if model is None or not self._part_roles:
            return False
        if key == "front_height":       # November 2026: a drawer of the block 10 mm higher or lower
            setting = self.part_page.page.setting(key) if self.part_page.page else None
            if setting is None or setting.value is None:
                return False
            return self.set_drawer_height(self._part_roles[0],
                                          setting.value + direction * part_editor.FRONT_HEIGHT_STEP)
        try:
            changes = part_editor.step_changes(Cabinet.of(model["parameters"]), self._part_roles, key, direction,
                                               self._elevation(model))
        except ValueError as exc:
            self._message(str(exc), False)
            return False
        return self.change_parts(changes)

    def set_drawer_height(self, role: str, value: float) -> bool:
        """November 2026: one drawer of the block this high (its front pitch); the drawer next to it takes the
        difference. One Undo step; refused with the reason."""
        model = self._selected_model()
        if model is None:
            return False
        spec = Cabinet.of(model["parameters"])
        try:
            new = part_editor.front_height_spec(spec, role, value)
        except ValueError as exc:
            self.part_page.show_status(str(exc), False)
            return False
        if new == spec:
            return False
        ok = self._dispatch("units_change", {**self._context(), "title": "Change the drawer heights",
                                             "units": [{"name": model["name"], "spec": asdict(new)}]})
        if ok:
            if self.part_page_open():
                self._refresh_part_page()
        return ok

    def _select_in_view(self) -> None:
        hook = self.view_hooks.get("select")
        if hook is not None and self.document and self.selected and self._part_roles:
            try:
                hook(self.document, self.selected, self._part_roles)
            except Exception:  # noqa: BLE001 - showing the selection again is a convenience
                LOG.info("The parts could not be selected again in the 3D view", exc_info=True)

    def build_part_menu(self) -> QMenu:
        """"Choose a part": every shelf, door, drawer front and board of the selected cabinet (no mouse in 3D)."""
        menu = QMenu(self.panel)
        for title, roles in self.part_choices():
            if title:
                menu.addSection(title)
            for label, chosen in roles:
                action = menu.addAction(label)
                action.triggered.connect(lambda _=False, r=tuple(chosen): self.show_part_page(list(r)))
        return menu

    def _open_part_menu(self) -> None:
        menu = self.build_part_menu()
        button = self.choose_part_button
        (menu.exec if hasattr(menu, "exec") else menu.exec_)(button.mapToGlobal(button.rect().bottomLeft()))
        menu.deleteLater()

    def part_choices(self) -> list[tuple[str, list[tuple[str, list[str]]]]]:
        """The parts the menu offers, by kind: [(heading, [(label, roles)])]; "All shelves" and "All doors" first."""
        model = self._selected_model()
        if model is None:
            return []
        from mobilya.domain.cabinet import FRAME_ROLE
        from mobilya.services.overrides import editable_parts
        parts = [p for p in editable_parts(Cabinet.of(model["parameters"])) if not FRAME_ROLE.fullmatch(p.role)]
        sections = []
        for kind, heading, every in (("shelf", tr("Shelves"), tr("All shelves")), ("door", tr("Doors"), tr("All doors")),
                                     ("front", tr("Drawer fronts"), tr("All drawer fronts")),
                                     ("board", tr("Boards"), "")):
            found = [p for p in parts if p.kind == kind]
            if not found:
                continue
            items = [(every, [p.role for p in found])] if every and len(found) > 1 else []
            items += [(p.name, [p.role]) for p in found]
            sections.append((heading, items))
        return sections

    # ------------------------------------------------------------------ native edits (stage O2)
    def note_native_move(self, owner: str, role: str, position: tuple[float, float, float]) -> None:
        """A Freeniture board was moved in FreeCAD (Placement dialog, dragger); its expressions may put it back at the
        next recompute, so the attempt is remembered and offered as a part exception at the next refresh."""
        if self._busy:
            return
        model = next((c for c in (self.project or {}).get("cabinets", []) if c["name"] == owner), None)
        part = next((p for p in (model or {}).get("parts", []) if p.get("role") == role), None)
        if part is None:
            return
        known = part.get("position_mm", [])
        if len(known) == 3 and all(abs(a - b) <= part_editor.TOLERANCE for a, b in zip(position, known)):
            return
        self._attempts.setdefault(owner, {})[role] = tuple(float(v) for v in position)

    def forget_native_moves(self) -> None:
        """After FreeCAD's Undo/Redo: what was attempted before is no longer what the user sees."""
        self._attempts.clear()

    def _native_edits(self, model: dict[str, Any]) -> list[dict[str, Any]]:
        edits = [dict(edit) for edit in model.get("native_edits", [])]
        stuck = {edit["role"] for edit in edits if edit.get("what") == "position"}
        parts = {p.role: p for p in Cabinet.of(model["parameters"]).parts()}
        for role, position in self._attempts.get(model["name"], {}).items():
            part = parts.get(role)
            if part is None or role in stuck:
                continue
            for axis, value, rule in zip("xyz", position, part.position):
                if abs(value - rule) > part_editor.TOLERANCE:
                    edits.append({"role": role, "what": "position", "axis": axis, "value": round(value, 1),
                                  "rule": round(rule, 1), "sticky": False})
        return edits

    def native_captures(self) -> list:
        model = self._selected_model()
        if model is None:
            return []
        edits = self._native_edits(model)
        if not edits or (model["name"], repr(edits)) in self._dismissed:
            return []
        try:
            return part_editor.capture(Cabinet.of(model["parameters"]), edits, self._elevation(model))
        except (TypeError, ValueError):
            LOG.exception("Native edits could not be read")
            return []

    def _refresh_native(self) -> None:
        self.native_box.set_captures(self.native_captures(), self.cad is not None and not self._busy)

    def keep_native(self, changes: list) -> bool:
        """"Keep this as a part setting": the native edit becomes a part exception, one Undo step."""
        name = self.selected
        ok = self.change_parts(changes)
        if ok:
            self._attempts.pop(name, None)
            self._refresh_native()
        return ok

    def rebuild_selected(self) -> bool:
        """The selected cabinet built again by its settings (the native edits of its parts go back)."""
        if self._selected_model() is None:
            return False
        if self.form_is_dirty():
            self._message(tr("Apply or undo the form changes first, then change the part."), False)
            return False
        name = self.selected
        ok = self._dispatch("rebuild", self._context())
        if ok:
            self._attempts.pop(name, None)
            self._refresh_native()
        return ok

    def dismiss_native(self) -> None:
        model = self._selected_model()
        if model is not None:
            self._dismissed.add((model["name"], repr(self._native_edits(model))))
            self._attempts.pop(model["name"], None)
        self._refresh_native()

    # ------------------------------------------------------------------ marks (stage O2)
    def set_marks(self, on: bool) -> None:
        """Outline the parts made differently from the rule in 3D (remembered between sessions)."""
        self.marks_on = bool(on)
        self.prefs.set("mark_exceptions", self.marks_on)
        if self.document and self.cad is not None and hasattr(self.cad, "show_marks"):
            self._dispatch("marks", {**self._context(), "visible": self.marks_on})

    def _apply_marks(self, kind: str) -> None:
        if kind == "marks" or not self.document or not hasattr(self.cad, "show_marks"):
            return
        try:
            self.cad.show_marks(self.document, self.marks_on)
        except FurnitureError:
            LOG.exception("The 3D marks could not be shown")

    def delete_selected(self, confirm: bool = True) -> None:
        model = self._selected_model()
        if model is None:
            return
        if confirm:
            answer = fields.ask(
                self._dialog_parent(), tr("Delete cabinet"),
                tr("Delete '{name}' and its {count} parts from the project?\nFreeCAD's Undo can bring it back.",
                   name=model.get("label", model["name"]), count=model["part_count"]), danger=True)
            if not answer:
                return
        self._dispatch("delete", self._context())

    def set_view(self, name: str) -> None:
        """Turn the project's 3D view (FreeCAD standard views) and fit the model."""
        if not self.document:
            return
        try:
            import FreeCADGui
        except ImportError:
            return
        gui_doc = FreeCADGui.getDocument(self.document)
        views = gui_doc.mdiViewsOfType("Gui::View3DInventor") if gui_doc else []
        if not views:
            return
        view = views[0]
        {"isometric": view.viewIsometric, "front": view.viewFront, "top": view.viewTop,
         "right": view.viewRight}[name]()
        view.fitAll()

    def toggle_fronts(self, visible: bool) -> None:
        if self.document and not self._busy:
            self._dispatch("fronts", {**self._context(), "visible": visible})

    def open_project(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self._dialog_parent(), tr("Open project"), str(self.settings.output_dir),
                                              "FreeCAD (*.FCStd)")
        if path:
            self.open_path(Path(path))

    def open_path(self, path: Path) -> None:
        self._dispatch("open", {"path": str(path.resolve())})

    def save_project(self) -> None:
        if self.project and self.project.get("file"):
            self._dispatch("save_in_place", self._context())
        else:
            self.save_project_as()

    def save_project_as(self) -> None:
        self.settings.output_dir.mkdir(parents=True, exist_ok=True)
        target = free_name(self.settings.output_dir / f"{self._project_stem()}.FCStd")
        path, _ = QFileDialog.getSaveFileName(self._dialog_parent(), tr("Save project"), str(target),
                                              "FreeCAD (*.FCStd)", options=QFileDialog.Option.DontConfirmOverwrite)
        if path:
            path = Path(path)
            if path.suffix.lower() != ".fcstd":
                path = path.with_suffix(".FCStd")
            if self.make_room(path):
                self.save_path(path)

    def save_path(self, path: Path) -> None:
        if self.document:
            if path.suffix.lower() != ".fcstd":
                path = path.with_suffix(".FCStd")
            path.parent.mkdir(parents=True, exist_ok=True)
            self._dispatch("save", {**self._context(), "path": str(path.resolve())})

    def show_cutlist(self) -> None:
        self.tabs.setCurrentWidget(self.cutlist_tab)
        self.refresh()

    def _save_name(self, title: str, stem: str, suffix: str, filters: str) -> Path | None:
        self.settings.output_dir.mkdir(parents=True, exist_ok=True)
        target = free_name(self.settings.output_dir / f"{stem}_{self._project_stem()}_{datetime.now():%Y%m%d-%H%M}{suffix}")
        path, _ = QFileDialog.getSaveFileName(self._dialog_parent(), title, str(target), filters,
                                              options=QFileDialog.Option.DontConfirmOverwrite)
        if not path:
            return None
        path = Path(path)
        if path.suffix.lower() != suffix.lower() and suffix:
            path = path.with_suffix(suffix)
        return path if self.make_room(path) else None

    def make_room(self, path: Path) -> bool:
        """An existing file is replaced only after asking; the old one is kept beside it as a backup."""
        if not path.exists():
            return True
        backup = free_name(path.with_name(path.name + ".bak"))
        answer = fields.ask(
            self._dialog_parent(), tr("Replace file"),
            tr("'{name}' already exists. Replace it? The old file is kept as '{backup}'.",
               name=path.name, backup=backup.name))
        if not answer:
            return False
        try:
            path.rename(backup)
        except OSError:
            LOG.exception("Could not keep %s as a backup", path)
            self._message(tr("The file could not be written; check the folder permissions."), False, alert=True)
            return False
        # Quality round (N4): the export runs right after this; once it is over, an export that wrote nothing (it
        # failed, or was cancelled) puts the old file back under its own name.
        self._replacing.append((path, backup))
        QTimer.singleShot(0, self._settle_replaced)
        return True

    def _settle_replaced(self) -> None:
        """The old files kept as .bak by ``make_room`` go back where they were when nothing was written."""
        while self._replacing:
            path, backup = self._replacing.pop()
            if path.exists() or not backup.exists():
                continue
            try:
                backup.rename(path)
            except OSError:
                LOG.exception("Could not put %s back", backup)
                continue
            self._message(tr("Nothing was written; the old file is back under its name: {name}", name=path.name),
                          False)

    def export_cutlist(self) -> None:
        path = self._save_name(tr("Export cut list"), tr("cut_list"), ".csv", "CSV (*.csv)")
        if path:
            self.export_path(path)

    def export_path(self, path: Path) -> None:
        if self.document:
            if path.suffix.lower() != ".csv":
                path = path.with_suffix(".csv")
            self._dispatch("export_csv", {**self._context(), "path": str(path.resolve()),
                                          "scope": self.cut_scope.currentData(),
                                          "grouped": self.group_parts.isChecked(),
                                          "profile": self.csv_profile.currentData(),
                                          "columns": list(self.cut_columns()),
                                          "catalog": self.catalog})   # plain board may be rotated

    def _profile_changed(self, *_: Any) -> None:
        profile = self.csv_profile.currentData()
        self.prefs.set("cutlist_profile", profile)
        self.csv_profile.setToolTip(profile_help(profile))
        text = tr("CSV format: {help}", help=profile_help(profile))
        if profile == "custom":
            from mobilya.services.cutlist import custom_headers
            text += "\n" + tr("Columns: {columns}", columns=" · ".join(custom_headers(self.cut_columns())))
        self.profile_hint.setText(text)

    # ------------------------------------------------------------------ the cut list's own columns (November 2026)
    def cut_columns(self) -> tuple[str, ...]:
        """The columns of the "My columns" file, in their order: the user's choice, kept in the preferences."""
        from mobilya.services.cutlist import clean_columns
        return clean_columns(self.prefs.get("cutlist_columns", []))

    def set_cut_columns(self, keys: list[str] | tuple[str, ...]) -> None:
        """Keep the columns for every project and write the next files in the "My columns" format."""
        from mobilya.services.cutlist import clean_columns
        self.prefs.set("cutlist_columns", list(clean_columns(keys)))
        index = self.csv_profile.findData("custom")
        if self.csv_profile.currentIndex() != index:
            self.csv_profile.setCurrentIndex(index)      # _profile_changed shows the columns
        else:
            self._profile_changed()

    def choose_cut_columns(self) -> None:
        from mobilya.ui.cutlist_columns import ColumnsDialog
        dialog = ColumnsDialog(self.cut_columns(), self.cutlist_tab)
        if dialog.exec():
            self.set_cut_columns(dialog.columns())

    # ------------------------------------------------------------------ production IDs (stage E1)
    def project_code(self) -> str:
        """The code at the start of every part ID: the document's, or the one typed without FreeCAD."""
        stored = (self.project or {}).get("code") if self.document else ""
        return clean_project_code(stored or self._offline_code)

    def unit_id(self, name: str | None) -> str:
        """``M1-D3`` for a cabinet of the project; a cabinet still in the form gets the next free number."""
        cabinets = (self.project or {}).get("cabinets", [])
        units = unit_ids(cabinets, self.project_code())
        if name in units:
            return units[name]
        following = (self.project or {}).get("next_numbers", {}).get("D")   # E+: the document's counter
        if following:
            return production_id(self.project_code(), f"D{following}", "")
        return production_id(self.project_code(), next_cabinet_code([c.get("name", "") for c in cabinets],
                                                                    fixed_numbers(cabinets)), "")

    def form_unit_id(self) -> str:
        return self.unit_id(self.selected)

    def export_step(self) -> None:
        path = self._save_name(tr("STEP export"), "mobilya", ".step", "STEP (*.step *.stp)")
        if path:
            self.export_step_path(path)

    def export_step_path(self, path: Path) -> None:
        if self.document:
            if path.suffix.lower() not in {".step", ".stp"}:
                path = path.with_suffix(".step")
            path.parent.mkdir(parents=True, exist_ok=True)
            self._dispatch("export_step", {**self._context(), "path": str(path.resolve())})

    def export_report(self) -> None:
        path = self._save_name(tr("Production report PDF"), tr("production_report"), ".pdf", "PDF (*.pdf)")
        if path:
            self.export_report_path(path)

    def _offline_export(self, action, success: str, error_prefix: str) -> None:
        """Exports computed from the domain model; they work with or without FreeCAD."""
        self.commit_typing()
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            result = action()
        except ValueError as exc:
            self._message(error_prefix + str(exc), False, alert=True)
        except FurnitureError as exc:
            self._message(str(exc), False, alert=True)
        except OSError:
            LOG.exception("Export failed")
            self._message(tr("The file could not be written; check the folder permissions."), False, alert=True)
        except Exception:
            LOG.exception("Export failed")
            self._message(tr("The export failed. Details are in the Freeniture log file."), False, alert=True)
        else:
            self._message(success.format(result=result), True)
            self.exported.emit(success, str(result))
        finally:
            QApplication.restoreOverrideCursor()

    def export_report_path(self, path: Path) -> None:
        if path.suffix.lower() != ".pdf":
            path = path.with_suffix(".pdf")
        if not self.project or not self.analysis:
            self._message(tr("The report needs at least one cabinet in the project."), False)
            return
        project = {**self.project, "appliance_types": self.catalog.appliances}     # stage K: own model names
        self._offline_export(lambda: write_pdf(self.analysis, project, path.resolve(),
                                               self.draw_fronts.isChecked()),
                             tr("Production report saved: {result}"), "")

    def _drawing_sheets(self) -> list[DrawingSheet]:
        from mobilya.domain.drilling import model_extra
        if self.drawing_scope.currentData() == "project":
            return [DrawingSheet(m.get("label", m["name"]), Cabinet.of(m["parameters"]),
                                 m.get("placement", {}).get("z", 0.0), self.unit_id(m["name"]), model_extra(m),
                                 tuple(self.hosted_rows(m)), self.hosted_parts(m["name"]))
                    for m in (self.project or {}).get("cabinets", [])]
        spec = self._spec()
        model = self._selected_model() if self.document else None
        built = model is not None and Cabinet.of(model["parameters"]) == spec
        return [DrawingSheet(self._label(), spec, self.position_inputs["z"].value(), self.form_unit_id(),
                             self._joint_extra(spec), tuple(self.hosted_rows(model)) if built else (),
                             self.hosted_parts(model["name"]) if built else ())]

    def _draw_hosted(self) -> None:
        """The live drawing with the bound boards placed in the cabinet it shows (when it shows it as built)."""
        drawing = getattr(self, "drawing", None)
        if drawing is None or drawing.cabinet is None:
            return
        model = self._selected_model() if self.document else None
        built = model is not None and Cabinet.of(model["parameters"]) == drawing.cabinet
        drawing.set_cabinet(drawing.cabinet, drawing.error, drawing.elevation,
                            self.hosted_parts(model["name"]) if built else ())

    def loose_bound(self) -> list[dict[str, Any]]:
        """The bound parts placed in no cabinet (a carcass in a reference volume, shelves in a niche)."""
        from mobilya.services.bound import root_host
        cabinets = {m["name"] for m in (self.project or {}).get("cabinets", [])}
        models = [m for m in (self.project or {}).get("bound", []) or [] if "error" not in m]
        return [m for m in models if root_host(models, m) not in cabinets]

    def hosted_models(self, cabinet: str) -> list[dict[str, Any]]:
        """The bound parts placed in this cabinet (bound to its faces): parts of it."""
        from mobilya.services.bound import root_host
        models = [m for m in (self.project or {}).get("bound", []) or [] if "error" not in m]
        return [m for m in models if root_host(models, m) == cabinet]

    def hosted_parts(self, cabinet: str) -> tuple:
        """The boards of the bound parts placed in this cabinet, as parts in its frame (for its drawing)."""
        from mobilya.services.bound_joints import boards_of
        return tuple(part for model in self.hosted_models(cabinet) for part in boards_of(model).parts())

    def hosts(self, name: str) -> str:
        """The cabinet a bound part is placed in ("" for one on a wall, another bound part …)."""
        model = next((m for m in (self.project or {}).get("bound", []) or [] if m.get("name") == name), None)
        if model is None or "error" in model:
            return ""
        from mobilya.services.bound import root_host
        host = root_host((self.project or {}).get("bound", []) or [], model)
        return host if any(c["name"] == host for c in (self.project or {}).get("cabinets", [])) else ""

    def show_hosted_board(self, name: str) -> bool:
        """A board of a bound part placed in a cabinet was clicked: that cabinet, with this board's own page — the
        bound part page opens only on request (its place and joints)."""
        if self._busy or not self.hosts(name):
            return False
        model = next(m for m in self.project["bound"] if m.get("name") == name)
        choice = self.types.type_choice
        if choice.currentData() != "cabinet":
            choice.setCurrentIndex(choice.findData("cabinet"))
        host = self.hosts(name)
        if self.selected != host and not self.select_cabinet(host):
            return False
        self.hosted_page.show_board(model)
        self.cabinet_stack.setCurrentWidget(self.hosted_page)
        return True

    def _loose_boards(self) -> tuple:
        """The bound boards placed in no cabinet (a sheet each at the end of the project's drawing)."""
        if self.drawing_scope.currentData() != "project":
            return ()
        from mobilya.services.bound import rows as bound_rows
        cabinets = {m["name"] for m in (self.project or {}).get("cabinets", [])}
        bound = [m for m in (self.project or {}).get("bound", []) or [] if "error" not in m]
        return tuple(bound_rows(bound, self.project_code(), skip_hosts=cabinets)) if bound else ()

    def export_drawing(self) -> None:
        path = self._save_name(tr("Save drawing as PDF"), tr("drawing"), ".pdf", "PDF (*.pdf)")
        if path:
            self.export_drawing_path(path)

    def export_drawing_path(self, path: Path) -> None:
        if path.suffix.lower() != ".pdf":
            path = path.with_suffix(".pdf")

        def write() -> str:
            sheets, boards = self._drawing_sheets(), self._loose_boards()
            if not sheets and not boards:
                raise FurnitureError(tr("The project has no cabinet to draw; choose 'Cabinet in the form'."))
            return write_drawing_pdf(sheets, path.resolve(), (self.project or {}).get("label", ""),
                                     self.drawing_inside.isChecked(), self.drawing_parts.isChecked(), boards)
        self._offline_export(write, tr("Drawing saved: {result}"), tr("Fix the values for the drawing: "))

    # ------------------------------------------------------------------ drilling
    def _refresh_drilling(self, spec: Cabinet | None, error: str = "", elevation: float = 0.0) -> None:
        if spec is None:
            self._drill_plan = None
            self.drill_parts.clear()
            self.drill_faces.set_views([], message=error)
            self.drill_table.setRowCount(0)
            self.drill_summary.setText(tr("The holes appear here as soon as the values are valid."))
            self.drill_issues.setText("")
            return
        plan = drilling_plan(spec, elevation, self._joint_extra(spec))     # stage BP3: bound parts' joints too
        self.show_drilling(plan, self._label(), connector_name(spec.connector, spec))

    def show_drilling(self, plan: DrillingPlan, label: str, joints: str) -> None:
        """The Holes tab for a drilling plan: a cabinet's, or a bound part's while it is edited (stage BP3)."""
        current = self.drill_parts.currentItem()
        previous = current.data(Qt.ItemDataRole.UserRole) if current else None
        self._drill_plan = plan
        names = {p.role: p for p in plan.cabinet.parts()}
        issue_roles = {i.role for i in plan.issues if i.role}
        self.drill_parts.blockSignals(True)
        self.drill_parts.clear()
        for role in plan.roles():
            mark = "  ⚠" if role in issue_roles else ""
            grooves = len(plan.grooves_for(role))
            item = QListWidgetItem(tr("{part} — {count} holes", part=names[role].display_name,
                                      count=len(plan.for_role(role)))
                                   + (" · " + tr("{count} grooves", count=grooves) if grooves else "") + mark)
            item.setData(Qt.ItemDataRole.UserRole, role)
            self.drill_parts.addItem(item)
        self.drill_parts.blockSignals(False)
        roles = plan.roles()
        target = previous if previous in roles else (roles[0] if roles else None)
        if target is not None:
            self.drill_parts.setCurrentRow(roles.index(target))
        else:
            self.drill_faces.set_views([], message=tr("This cabinet has no holes."))
            self.drill_table.setRowCount(0)
        optional = sum(1 for h in plan.holes if h.optional)
        self.drill_summary.setText(tr("{cabinet}: {holes} holes in {parts} parts · {connector} · {optional} adjustment/"
                                      "pilot holes (dashed). Each face is seen from outside; (0,0) is the lower-left "
                                      "corner.", cabinet=label, holes=len(plan.holes), parts=len(roles),
                                      connector=joints, optional=optional))
        self.drill_issues.setText("\n".join(("ℹ " if i.code in ("pin_moved", "skipped", "confirmat_partition") else "⚠ ") + i.message
                                            for i in plan.issues))

    def _drill_part_selected(self, current: QListWidgetItem | None, _previous: Any = None) -> None:
        if current is None or self._drill_plan is None:
            return
        role = current.data(Qt.ItemDataRole.UserRole)
        part = next(p for p in self._drill_plan.cabinet.parts() if p.role == role)
        views = self._drill_plan.shown_views(role)     # November 2026: a bent board flat
        self.drill_faces.set_views(views, part.display_name)
        rows = [(view, number, u, v, hole) for view in views for number, (u, v, hole) in enumerate(view.points, 1)]
        self.drill_table.setRowCount(len(rows))
        for row, (view, number, u, v, hole) in enumerate(rows):
            notes = []
            if hole.through:
                notes.append(tr("through"))
            if hole.counter_diameter:
                notes.append(tr("countersink Ø{diameter}", diameter=f"{hole.counter_diameter:g}"))
            if hole.angled:
                notes.append(tr("15° pocket, with a jig"))
            if hole.optional:
                notes.append(tr("adjustment/pilot hole"))
            cells = [view.name, str(number), hole.name, i18n.number(hole.diameter), i18n.number(hole.depth),
                     i18n.number(round(u, 2)), i18n.number(round(v, 2)), ", ".join(notes)]
            for column, text in enumerate(cells):
                item = QTableWidgetItem(text)
                item.setData(Qt.ItemDataRole.UserRole, (view.face, number))
                self.drill_table.setItem(row, column, item)
        grooves = [(view, groove) for view in views for groove in view.grooves]
        self.drill_table.setRowCount(len(rows) + len(grooves))
        for row, (view, (u0, v0, u1, v1, groove)) in enumerate(grooves, len(rows)):
            note = tr("groove {width} mm wide, {length} mm long", width=f"{groove.width:g}", length=f"{groove.length:g}")
            cells = [view.name, "—", groove.name, i18n.number(groove.width), i18n.number(groove.depth),
                     i18n.number(round(u0, 2)), i18n.number(round(v0, 2)), note]
            for column, text in enumerate(cells):
                item = QTableWidgetItem(text)
                item.setData(Qt.ItemDataRole.UserRole, (view.face, 0))
                self.drill_table.setItem(row, column, item)

    def _drill_row_selected(self, row: int, *_: Any) -> None:
        item = self.drill_table.item(row, 0)
        if item is not None:
            face, number = item.data(Qt.ItemDataRole.UserRole)
            self.drill_faces.select(face, number)

    def _drilled_entries(self) -> list[DrilledCabinet]:
        from mobilya.domain.drilling import model_extra
        if self.drill_scope.currentData() == "project":
            entries = [DrilledCabinet.of(m.get("label", m["name"]), Cabinet.of(m["parameters"]),
                                         m.get("placement", {}).get("z", 0.0), self.unit_id(m["name"]), model_extra(m))
                       for m in (self.project or {}).get("cabinets", [])]
            from mobilya.services.bound_joints import drilled as bound_drilled       # stage BP3: drilled bound boards
            return entries + bound_drilled([m for m in self.bound.parts() if "error" not in m], self.project_code())
        from mobilya.services.bound_joints import drilled as bound_drilled
        spec = self._spec()
        entries = [DrilledCabinet.of(self._label(), spec, self.position_inputs["z"].value(), self.form_unit_id(),
                                     self._joint_extra(spec))]
        model = self._selected_model() if self.document else None
        if model is not None and Cabinet.of(model["parameters"]) == spec:    # its own bound parts, as on its cut list
            entries += bound_drilled([m for m in self.bound.parts() if "error" not in m], self.project_code(),
                                     host=model["name"])
        return entries

    def _joint_extra(self, spec: Cabinet) -> tuple:
        """Stage BP3: the holes bound parts' joints make in the selected cabinet, while the form shows it as built."""
        from mobilya.domain.drilling import model_extra
        model = self._selected_model() if self.document else None
        if model is None or not model.get("joint_holes") and not model.get("joint_grooves"):
            return ()
        try:
            return model_extra(model) if Cabinet.of(model["parameters"]) == spec else ()
        except (TypeError, ValueError):
            return ()

    def _export_drilling(self, action, success: str, allow_empty: bool = False) -> None:
        def run():
            entries = self._drilled_entries()
            if not entries and not allow_empty:
                raise FurnitureError(tr("The project has no cabinet; choose 'Cabinet in the form'."))
            return action(entries)
        self._offline_export(run, success, tr("Fix the values for the holes: "))

    def _project_stem(self) -> str:
        return ascii_name((self.project or {}).get("label") or self.label_input.text() or "mobilya")

    def export_drilling_pdf(self) -> None:
        path = self._save_name(tr("Drilling plan PDF"), tr("drilling_plan"), ".pdf", "PDF (*.pdf)")
        if path:
            self.export_drilling_pdf_path(path)

    def export_drilling_pdf_path(self, path: Path) -> None:
        if path.suffix.lower() != ".pdf":
            path = path.with_suffix(".pdf")
        project = (self.project or {}).get("label", "")
        self._export_drilling(lambda entries: write_drilling_pdf(entries, path.resolve(), project),
                              tr("Drilling plan saved: {result}"))

    def export_cnc_files(self, sheets: bool = False, only: str = "") -> None:
        """November 2026: the CNC programs on one simple screen (what will be made, for which cabinets, the machine,
        where; ``cnc_dialog``), then what was written with "Open folder". ``sheets``: from the Sheet plan tab, the sheet
        programs ticked; ``only``: this output alone. Without FreeCAD's window (tests, tools) only the folder is asked for, as before."""
        if self.host is None:
            self.settings.output_dir.mkdir(parents=True, exist_ok=True)
            base = QFileDialog.getExistingDirectory(self._dialog_parent(), tr("Choose a folder for the CNC programs"),
                                                    str(self.settings.output_dir))
            if base:
                stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                formats = (only,) if only else self.sheet_formats() if sheets else self.cnc_formats()
                folder = Path(base) / f"CNC_{self._project_stem()}_{stamp}"
                self.cnc_summary(folder, self.export_cnc_path(folder, formats,
                                                              "project" if sheets or only else None), formats)
            return
        from mobilya.ui.cnc_dialog import CncDialog
        dialog = CncDialog(self, self._dialog_parent(), sheets, only)
        if not self._run_dialog(dialog):
            return
        dialog.apply()
        folder, formats = dialog.target(), dialog.formats()
        folder.parent.mkdir(parents=True, exist_ok=True)
        self.cnc_summary(folder, self.export_cnc_path(folder, formats), formats)

    @staticmethod
    def _run_dialog(dialog) -> bool:
        return bool((getattr(dialog, "exec", None) or dialog.exec_)())

    def export_sheet_programs(self) -> None:
        """November 2026 (Sheet plan tab): the sheet programs and the operator's sheet pages."""
        self.export_cnc_files(sheets=True)

    def export_sheet_drawings(self) -> None:
        """December 2026 (Sheet plan tab): one DXF per sheet, every part in its place."""
        self.export_cnc_files(only="sheet_dxf")

    def sheet_formats(self) -> tuple[str, ...]:
        """The sheet programs, with their second sides when they are ticked on the Holes tab."""
        return ("sheet",) + (("flip",) if self.cnc_checks["flip"].isChecked() else ())

    def export_cnc_path(self, folder: Path, formats: tuple[str, ...] | None = None, scope: str | None = None):
        """The CNC files into a new ``folder``: ``formats`` (default: those ticked on the Holes tab) for ``scope`` ("form"
        or "project"; default: the Holes tab's). Returns the result (None when nothing was written)."""
        box = self.drill_scope
        kept = box.currentIndex()
        if scope is not None:
            box.setCurrentIndex(max(box.findData(scope), 0))
        try:
            return self._export_cnc(folder, tuple(formats) if formats else self.cnc_formats())
        finally:
            if scope is not None:
                box.setCurrentIndex(kept)

    def cnc_summary(self, folder: Path, result, formats: tuple[str, ...], show: bool = True):
        """What the CNC export wrote, in a small window with "Open folder"; when no sheet program could be written it
        says so first, with the machine profile one click away."""
        if result is None or not folder.exists():
            return None                         # the export said why (the panel and the log)
        from mobilya.ui.output_summary import describe_cnc, show_summary
        files = sum(1 for path in folder.rglob("*") if path.is_file())
        warnings, extra = list(result.warnings), None
        if "sheet" in formats and not result.sheets:
            warnings.insert(0, tr("No sheet program was written (the reason follows). The machine profile sets the "
                                  "cutter of the outlines (Tools) and how the parts are held (Sheets)."))
            extra = (tr("Machine profile…"), self.edit_machine_profile)
        self.last_summary = show_summary(self._dialog_parent(), tr("CNC programs"),
                                         tr("{count} files written", count=files), folder, describe_cnc(folder),
                                         warnings, extra, show)
        return self.last_summary

    def _export_cnc(self, folder: Path, formats: tuple[str, ...]):
        done: dict = {}
        worktops = self._worktop_jobs() if self.drill_scope.currentData() == "project" else []

        project_scope = self.drill_scope.currentData() == "project"
        rows = list(self.analysis.rows) if project_scope and self.analysis else None
        boards = self.bound.face_jobs() if project_scope else []      # stage BP1: the bound boards' outlines
        rack: list = []
        if project_scope and self.stock_check.isChecked() and {"sheet", "sheet_dxf"} & set(formats):
            from mobilya.services import stock as st       # December 2026: the sheets of the plan on the screen
            try:
                rack = st.load(self.settings.data_dir).on_rack()
            except FurnitureError as exc:
                self._message(str(exc), False)
                return None
            if not self.router_check.isChecked():
                self.router_check.setChecked(True)
                self._message(tr("The sheet plan now shows the sheets as the CNC cuts them from the stock."), True)

        def action(entries):
            result = export_cnc(entries, folder.resolve(), self.machine_profile, formats, worktops, self.catalog,
                                rows, self.project_code(), boards, rack)
            if result.sheets:      # E+: one page per sheet for the operator, next to the programs
                from mobilya.ui.sheet_pdf import write_sheet_pdf
                write_sheet_pdf(list(result.sheets), self.machine_profile, folder.resolve() / "sheets.pdf",
                                (self.project or {}).get("label", ""), result.second_sides)
            for warning in result.warnings[:20]:
                self._message(warning, False)
            if result.summary():
                self._message(result.summary(), True)
            done["result"] = result
            return result
        self._export_drilling(action, tr("CNC files saved (folder, number of files): {result}"), bool(boards))
        return done.get("result")

    # ------------------------------------------------------------------ CNC options (stage E3)
    def _build_cnc_options(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.addWidget(QLabel(tr("CNC files:")))
        chosen = self.prefs.get("cnc_formats", ["dxf"])
        self.cnc_checks: dict[str, QCheckBox] = {}
        texts = {"dxf": (tr("DXF drawings"), tr("One DXF per drilled face: outline, holes, grooves; worktop cut-outs "
                                                 "and bolt pockets. Every CAM program reads it.")),
                 "gcode": (tr("G-code (3-axis router)"), tr("A ready RS-274 program per large face for GRBL or "
                                                            "LinuxCNC/Mach routers. Dry-run every program first.")),
                 "svg": (tr("SVG preview"), tr("A picture of each face with its holes and the tool paths, opens in "
                                               "any browser.")),
                 "sheet": (tr("Sheet programs"), tr("One program per sheet of the sheet plan: drills and grooves every "
                                                    "part on the sheet, then cuts the parts out (small ones first). "
                                                    "With a picture and a page per sheet. Hold: tabs or onion skin "
                                                    "(Machine profile ▸ Sheets).")),
                 "sheet_dxf": (tr("DXF per sheet"), tr("One DXF drawing per sheet with every part in its place (outlines, "
                                                       "holes, grooves), for your own CAM program, in a new folder")),
                 "flip": (tr("Second sides"), tr("With the sheet programs: a program for the other face of every part "
                                                 "with work on both faces, after turning it over (Machine profile ▸ "
                                                 "Sheets).")),
                 "edge": (tr("Edge programs"), tr("Programs for the holes in panel edges (dowels, minifix bolts), for a "
                                                  "vertical clamp: the panel stands on edge, the edge to drill on top. "
                                                  "Read the README and Machine profile ▸ Edge clamp first.")),
                 "horizontal": (tr("Horizontal drilling"), tr("Programs for the edge holes of every panel, for a "
                                                              "horizontal drilling unit: the panel lies flat, drills "
                                                              "lying along X or Y drill its edges. Read the README "
                                                              "and Machine profile ▸ Horizontal unit first.")),
                 # stage M: a machine maker's own format, EXPERIMENTAL until tried on a real machine
                 "mpr": (tr("woodWOP MPR (Homag)"), tr("EXPERIMENTAL: one woodWOP program per panel side (holes, edge "
                                                       "holes, grooves, pockets, worktop cut-outs), checked against the "
                                                       "3D drilling plan. Open it in woodWOP and try it on the machine "
                                                       "before production. Machine profile ▸ Machine makers' formats."))}
        # E++: two rows, so the Holes tab still fits a 1366 × 768 screen: drawings, then the programs.
        programs = QHBoxLayout()
        programs.addSpacing(QLabel(tr("CNC files:")).sizeHint().width() + 6)
        vendor = QHBoxLayout()           # stage M: the machine makers' formats, each marked experimental
        vendor.addSpacing(QLabel(tr("CNC files:")).sizeHint().width() + 6)
        for key, (text, tip) in texts.items():
            box = QCheckBox(text)
            box.setToolTip(tip)
            box.setChecked(key in chosen)
            box.toggled.connect(self._cnc_formats_changed)
            self.cnc_checks[key] = box
            (row if key in ("dxf", "gcode", "svg") else vendor if key == "mpr" else programs).addWidget(box)
        programs.addStretch(1)
        self.vendor_hint = QLabel(tr("Experimental — do not use for production before it has been tried on the machine"))
        self.vendor_hint.setObjectName("warning")
        vendor.addWidget(self.vendor_hint)
        vendor.addStretch(1)
        self.machine_button = QPushButton(tr("Machine profile…"))
        self.machine_button.setToolTip(tr("Origin corner, units, layer names, controller, tools, feeds and safety "
                                          "heights of your machine"))
        self.machine_button.clicked.connect(self.edit_machine_profile)
        row.addWidget(self.machine_button)
        self.cutters_button = QPushButton(tr("Cutter Manager…"))
        self.cutters_button.setToolTip(tr("Every cutter with its picture; profile cutters from a DXF"))
        self.cutters_button.clicked.connect(self.edit_cutters)
        row.addWidget(self.cutters_button)
        row.addStretch(1)
        self.cnc_hint = QLabel(tr("⚠ Dry-run every G-code program on your machine first (in the air)."))
        self.cnc_hint.setObjectName("warning")
        self.cnc_hint.setWordWrap(True)
        from mobilya.ui.machine_dialog import load_profile
        from mobilya.services.cutters import register
        self.machine_profile = load_profile(self.prefs)
        register(self.machine_profile)          # the profile cutters the Formniture designs may name
        box = QVBoxLayout()
        box.addLayout(row)
        box.addLayout(programs)
        box.addLayout(vendor)
        box.addWidget(self.cnc_hint)
        return box

    def cnc_formats(self) -> tuple[str, ...]:
        chosen = tuple(key for key, box in self.cnc_checks.items() if box.isChecked()
                       and (key != "flip" or self.cnc_checks["sheet"].isChecked()))
        return chosen or ("dxf",)

    def _cnc_formats_changed(self, *_: Any) -> None:
        formats = self.cnc_formats()
        self.prefs.set("cnc_formats", list(formats))
        self.cnc_hint.setVisible(bool({"gcode", "sheet", "edge", "horizontal", "flip", "mpr"} & set(formats)))
        self.cnc_checks["flip"].setEnabled(self.cnc_checks["sheet"].isChecked())
        from mobilya.ui.output_summary import cnc_button_text, cnc_tooltip
        self.cnc_button.setText(cnc_button_text(formats))       # November 2026: it says what it writes
        self.cnc_button.setToolTip(cnc_tooltip(formats))
        self.machine_button.setVisible(any(box.isChecked() for box in self.cnc_checks.values()))
        self.cutters_button.setVisible(any(box.isChecked() for box in self.cnc_checks.values()))

    def edit_machine_profile(self) -> None:
        from mobilya.ui.machine_dialog import MachineDialog
        dialog = _root(MachineDialog(self.machine_profile, self._dialog_parent()))
        run = getattr(dialog, "exec", None) or dialog.exec_      # PySide2 (FreeCAD 1.0) has only exec_()
        if run():
            self.set_machine_profile(dialog.profile)

    def edit_cutters(self) -> bool:
        """The Cutter Manager (November 2026) on the machine profile; saved with it."""
        from mobilya.ui.tool_manager import edit_cutters
        changed = edit_cutters(self.machine_profile, self._dialog_parent())
        if changed is None:
            return False
        self.set_machine_profile(changed)
        return True

    def set_machine_profile(self, profile) -> None:
        from mobilya.services.cutters import register
        self.machine_profile = profile.check()
        self.prefs.set("machine_profile", profile.to_json())
        register(self.machine_profile)
        if self.stock_check.isChecked() and self.router_check.isChecked():
            self._fill_sheets()                 # the plan keeps this machine's cutter apart
        self._message(tr("Machine profile saved: {name}",
                         name=tr("Standard") if profile.name == "Standard" else profile.name), True)

    def _worktop_jobs(self) -> list:
        """Top and bottom faces of the project's worktop boards (cut-outs, bolt pockets)."""
        from mobilya.domain.layout import worktop_joints, worktop_pieces
        from mobilya.services.drilling_export import worktop_stem
        from mobilya.services.machining import worktop_jobs
        models = (self.project or {}).get("cabinets", [])
        pieces = worktop_pieces(models) if models else []
        code = self.project_code()
        return worktop_jobs(pieces, worktop_joints(pieces), code, lambda piece, side: worktop_stem(piece, side, code))

    def export_sheet_plan(self) -> None:
        path = self._save_name(tr("Sheet plan PDF"), tr("sheet_plan"), ".pdf", "PDF (*.pdf)")
        if path:
            self.export_sheet_plan_path(path)

    def export_sheet_plan_path(self, path: Path, analysis: ProjectAnalysis | None = None) -> None:
        """November 2026: the sheet plan as a PDF, a page per sheet: what the Sheet plan tab shows, or the plan of
        ``analysis`` (one cabinet sent to production)."""
        from mobilya.ui.sheet_plan_pdf import write_sheet_plan_pdf
        if path.suffix.lower() != ".pdf":
            path = path.with_suffix(".pdf")
        if analysis is None:
            layouts, outlines, rests = self.sheet_plan.layouts, self.sheet_plan.outlines, self.sheet_plan.offcuts
            summary = self.sheet_summary.text()
        else:
            from mobilya.services.nesting import offcuts, summaries
            from mobilya.ui.drawings import shape_outlines, sheet_summary_text
            layouts = list(analysis.nesting.layouts)
            outlines, rests = shape_outlines(analysis.rows), {i: offcuts(l) for i, l in enumerate(layouts)}
            summary = "\n".join(sheet_summary_text(material, thickness, found)
                                 for (material, thickness), found in sorted(summaries(analysis.nesting).items()))
        project = (self.project or {}).get("label", "")
        self._offline_export(lambda: write_sheet_plan_pdf(list(layouts), path.resolve(), project, outlines, rests,
                                                          summary), tr("Sheet plan saved: {result}"), "")

    def export_hole_list(self) -> None:
        path = self._save_name(tr("Hole list CSV"), tr("hole_list"), ".csv", "CSV (*.csv)")
        if path:
            self.export_hole_list_path(path)

    def export_hole_list_path(self, path: Path) -> None:
        if path.suffix.lower() != ".csv":
            path = path.with_suffix(".csv")
        self._export_drilling(lambda entries: export_hole_csv(entries, path.resolve()),
                              tr("Hole list saved: {result}"))

    # ------------------------------------------------------------------ send to production (October 2026)
    def send_to_production_dialog(self, run: bool = True):
        """November 2026: the short list of what goes in (remembered), the cabinet or the whole project and the folder,
        then every output in one new folder (``run`` False returns the window unopened, for tests)."""
        from mobilya.ui.send_production import SendDialog
        if not self._ready_to_send(None):
            return None
        dialog = SendDialog(self, self._dialog_parent())
        if not run:
            return dialog
        if (getattr(dialog, "exec", None) or dialog.exec_)():
            dialog.remember()
            self.send_to_production(Path(dialog.folder.text().strip() or str(self.settings.output_dir)),
                                    scope=dialog.scope(), items=dialog.chosen())
        return dialog

    def _ready_to_send(self, scope: str | None) -> bool:
        cabinets = [m for m in (self.project or {}).get("cabinets", []) if "error" not in m]
        if scope == "cabinet" and self._selected_model() is None:
            self._message(tr("Select a cabinet first: Send to production makes the files of one cabinet."), False)
            return False
        if not cabinets:
            self._message(tr("Send to production needs at least one cabinet in the project."), False)
            return False
        if self.form_is_dirty():
            self._message(tr("Apply or undo the form changes first, then send the cabinet to production."), False)
            return False
        return True

    def send_to_production(self, base: Path | None = None, open_folder: bool = True, scope: str = "cabinet",
                           items: set[str] | None = None) -> Path | None:
        """Every chosen output in one new folder (``send_production``): for the selected cabinet ("cabinet") or the whole
        project ("project"); ``items`` default to the ticks remembered. The scopes of the tabs are set for the export
        and given back afterwards. ``open_folder``: the summary window with "Open folder" at the end. Returns the
        folder."""
        from mobilya.ui import send_production
        if not self._ready_to_send(scope):
            return None
        model = self._selected_model() if scope == "cabinet" else None
        keys = set(items) if items is not None else send_production.remembered(self)
        folder = Path(base or self.settings.output_dir) / send_production.folder_name(self, scope, model)
        folder.mkdir(parents=True, exist_ok=True)
        self._sending = True
        self._collected = []                    # what went wrong, said once at the end (no window per file)
        try:
            send_production.send(self, folder, keys, scope, model)
        finally:
            self._sending = False
            problems = [text for text, ok in self._collected if not ok]
            self._collected = None
        files = sum(1 for path in folder.rglob("*") if path.is_file())
        self._message(tr("Sent to production: {count} files in {folder}", count=files, folder=str(folder)), True)
        if open_folder:
            from mobilya.ui.output_summary import describe_folder, show_summary
            what = tr("the whole project") if scope == "project" else (model.get("label") or model["name"])
            self.last_summary = show_summary(self._dialog_parent(), tr("Sent to production"),
                                             tr("{count} files for {what}", count=files, what=what), folder,
                                             describe_folder(folder), problems)
        return folder

    # ------------------------------------------------------------------ stage F: catalogues and units
    def open_production_rules(self) -> None:
        """Production rules: the workshop's rules, its rule sets, applying one and the preview."""
        from mobilya.ui.production_rules_dialog import ProductionRulesDialog
        dialog = _root(ProductionRulesDialog(self, self._dialog_parent()))
        (getattr(dialog, "exec", None) or dialog.exec_)()

    def open_edge_bands(self, roles: tuple = ()) -> None:
        """Edge bands: the workshop's bands (colour, thickness, width, price) and putting them on parts (``roles``
        chosen at once, from "This part")."""
        from mobilya.ui.edge_band_dialog import EdgeBandDialog
        dialog = _root(EdgeBandDialog(self, self._dialog_parent(), roles))
        (getattr(dialog, "exec", None) or dialog.exec_)()

    def open_materials(self) -> None:
        """Material management: every material and thickness of the product, changed for all cabinets at once."""
        from mobilya.ui.material_manager import MaterialManager
        dialog = _root(MaterialManager(self, self._dialog_parent()))
        (getattr(dialog, "exec", None) or dialog.exec_)()
        if self.part_page_open():
            self._refresh_part_page()

    def open_hole_templates(self) -> None:
        """Hole templates: how many connectors a carcass joint takes and how far from its ends, given to cabinets."""
        from mobilya.ui.hole_templates import HoleTemplatesDialog
        dialog = _root(HoleTemplatesDialog(self, self._dialog_parent()))
        (getattr(dialog, "exec", None) or dialog.exec_)()

    def hole_template_library(self) -> list:
        from mobilya.services import hole_templates
        try:
            return hole_templates.library(self.settings.data_dir)
        except FurnitureError as exc:
            self._message(str(exc), False)
            return []

    def hole_templates_changed(self) -> None:
        """The form's list of hole templates after the library was saved."""
        self.form.set_hole_templates(self.hole_template_library())

    def apply_hole_template(self, template: Any, names: list | None = None) -> int:
        """A hole template (or none: Freeniture's rule) on every cabinet, or on those named: its copy (their connectors
        stay), one model change and one Undo step. Returns how many cabinets changed (0 when nothing changes or it is refused)."""
        from mobilya.services import hole_templates
        if not self.project or not self.document:
            return 0
        if self.form_is_dirty():
            self._message(tr("Apply or undo the form changes first, then change the part."), False)
            return 0
        found = hole_templates.changed(self.project.get("cabinets", []), template, names)
        if not found:
            return 0
        units = [{"name": model["name"], "spec": asdict(cabinet)} for model, cabinet in found]
        ok = self._dispatch("units_change", {**self._context(), "units": units, "title": "Apply hole template"})
        return len(units) if ok else 0

    def open_connectors(self) -> None:
        """Connectors: the workshop's own carcass connectors described by their holes, drawn as they are written."""
        from mobilya.ui.own_connectors import ConnectorsDialog
        dialog = _root(ConnectorsDialog(self, self._dialog_parent()))
        (getattr(dialog, "exec", None) or dialog.exec_)()

    def own_connector_library(self) -> list:
        from mobilya.services import own_connectors
        try:
            return own_connectors.library(self.settings.data_dir)
        except FurnitureError as exc:
            self._message(str(exc), False)
            return []

    def own_connectors_changed(self) -> None:
        """The form's list of own connectors and the hole templates' connectors after the library was saved."""
        self.form.set_own_connectors(self.own_connector_library())

    def apply_own_connector(self, connector: Any, names: list | None = None) -> int:
        """The workshop's connector as the connector of every cabinet, or of those named: its copy, one model change
        and one Undo step. Returns how many cabinets changed (0 when nothing changes or it is refused)."""
        if not self.project or not self.document:
            return 0
        if self.form_is_dirty():
            self._message(tr("Apply or undo the form changes first, then change the part."), False)
            return 0
        wanted = set(names) if names is not None else None
        units = []
        for model in self.project.get("cabinets", []):
            if wanted is not None and model["name"] not in wanted:
                continue
            cabinet = Cabinet.of(model["parameters"])
            try:
                changed = replace(cabinet, connector="own", own_connector=connector.text())
            except ValueError as exc:
                raise ValueError(tr("{cabinet}: {problem}", cabinet=model.get("label", model["name"]),
                                    problem=str(exc))) from exc
            if changed != cabinet:
                units.append({"name": model["name"], "spec": asdict(changed)})
        if not units:
            return 0
        ok = self._dispatch("units_change", {**self._context(), "units": units, "title": "Use own connector"})
        return len(units) if ok else 0

    def drill_holes(self, on: bool = True) -> int:
        """October 2026 (Holes and connectors ▸ Drill the holes): every cabinet's holes cut into the 3D model, or taken
        out of it; one model change and one Undo step. Returns how many cabinets changed."""
        if not self.project or not self.document:
            self._message(tr("Open or create a project first."), False)
            return 0
        if self.form_is_dirty():
            self._message(tr("Apply or undo the form changes first, then change the part."), False)
            return 0
        units = []
        for model in self.project.get("cabinets", []):
            if "error" in model or bool(model["parameters"].get("model_holes")) == on:
                continue
            spec = replace(Cabinet.of(model["parameters"]), model_holes=on)
            units.append({"name": model["name"], "spec": asdict(spec)})
        if not units:
            self._message(tr("Every cabinet has its holes in the 3D model already.") if on else
                          tr("No cabinet has holes in the 3D model."), True)
            return 0
        title = "Drill the holes" if on else "Remove the holes from the 3D model"
        ok = self._dispatch("units_change", {**self._context(), "units": units, "title": title})
        return len(units) if ok else 0

    def holes_drilled(self) -> bool:
        """November 2026: every cabinet of the project has its holes in the 3D model (the on/off button's state)."""
        models = [m for m in (self.project or {}).get("cabinets", []) if "error" not in m]
        return bool(models) and all(bool(m["parameters"].get("model_holes")) for m in models)

    def open_joints(self) -> None:
        """Holes and connectors ▸ Joints and holes of the cabinet: the form's step (connector, sizes, template)."""
        choice = self.types.type_choice
        choice.setCurrentIndex(choice.findData("cabinet"))
        if self.cabinet_stack.currentIndex():        # This part open: back to the form
            self.close_part_page()
        self.form.step("joints").set_expanded(True)

    def apply_materials(self, choices: dict, names: list | None = None) -> int:
        """The material management's choices ({use: (material, thickness)}) on every cabinet (or ``names``): one model
        change, one Undo step. Returns how many cabinets changed (0 when refused); a ValueError when a choice does
        not fit a cabinet."""
        from mobilya.services import material_manager
        if not self.project or not self.document:
            return 0
        if self.form_is_dirty():
            self._message(tr("Apply or undo the form changes first, then change the part."), False)
            return 0
        found = material_manager.changed(self.project.get("cabinets", []), choices, names)
        if not found:
            return 0
        units = [{"name": model["name"], "spec": asdict(cabinet)} for model, cabinet in found]
        ok = self._dispatch("units_change", {**self._context(), "units": units, "title": "Change materials"})
        return len(units) if ok else 0

    def material_choices(self, thicknesses: list) -> list:
        """(name, colour, what the stock holds in these thicknesses, in stock) of every material, the stock's first."""
        from mobilya.services import stock as st
        from mobilya.ui.stock_dialog import material_choices
        try:
            stock = st.load(self.settings.data_dir)
        except FurnitureError:
            stock = st.Stock()
        return material_choices(self.catalog, stock, list(thicknesses))

    def part_material_choices(self, roles: tuple) -> list:
        """The materials offered on "This part": (name, colour, what the stock holds in the parts' thickness, in
        stock), those in stock first (``stock_dialog.material_choices``)."""
        from mobilya.services import part_editor
        from mobilya.services import stock as st
        from mobilya.ui.stock_dialog import material_choices
        model = self._selected_model()
        if model is None:
            return []
        try:
            cabinet = Cabinet.of(model["parameters"])
            stock = st.load(self.settings.data_dir)
        except (TypeError, ValueError, FurnitureError):
            return []
        thicknesses, extra = set(), []
        for part in cabinet.parts():
            target = part_editor.target(cabinet, part.role)
            if target is not None and target.role in roles:
                thicknesses.add(part.cut_dimensions[2])
                extra.append(part.material)
        return material_choices(self.catalog, stock, sorted(thicknesses), tuple(extra))

    def material_names_changed(self) -> None:
        """The material library changed: the form's and "This part"'s lists follow."""
        names = self.catalog.material_names()
        self.form.set_material_names(names)          # and the stock beside them
        self.part_page.materials = list(names)

    def open_stock(self) -> None:
        """The board stock: the workshop's sheets and offcuts with their codes, the materials, and which part is cut
        from which material."""
        from mobilya.ui.stock_dialog import StockDialog
        dialog = _root(StockDialog(self, self._dialog_parent()))
        (getattr(dialog, "exec", None) or dialog.exec_)()
        self.part_page_refresh()

    def stock_changed(self) -> None:
        """The stock window changed the stock: a sheet plan cut from the stock and the form's stock notes follow."""
        if self.stock_check.isChecked():
            self._fill_sheets()
        self.form.refresh_material_stock()

    def _stock_toggled(self, on: bool) -> None:
        self.prefs.set("sheet_plan_stock", bool(on))
        self.router_check.setEnabled(bool(on))
        self._fill_sheets()

    def _router_toggled(self, on: bool) -> None:
        self.prefs.set("sheet_plan_router", bool(on))
        self._fill_sheets()

    def stock_plan(self, rows: list, stock: Any) -> Any:
        """December 2026: the project cut from the stock, for the saw or ("on the CNC") exactly as the sheet programs
        and drawings lay it out, so what the stock window takes off the rack is what the machine cut."""
        from mobilya.services import stock as st
        if not (self.stock_check.isChecked() and self.router_check.isChecked()):
            return st.plan(rows, self.catalog, stock)
        from mobilya.services.sheet_cnc import router_catalog, router_spacing
        trim = router_spacing(self.machine_profile, self.catalog.kerf, self.catalog.trim)[1]
        return st.plan([row for row in rows if row.part_id], router_catalog(self.catalog, self.machine_profile), stock,
                       offcut_trim=trim)

    def open_catalogues(self) -> None:
        """Catalogues and units: the settings centre's hardware page (November 2026; the unit is on its interface page,
        the material libraries on its materials page)."""
        self.open_settings("hardware")

    def paint_edge_bands(self) -> None:
        """The 3D view shows the banded edges in the colours of the catalogue's bands (view only)."""
        if self.cad is None or not hasattr(self.cad, "paint_edge_bands"):
            return
        try:
            self.cad.paint_edge_bands(self.document, list(self.catalog.edge_bands),
                                      list(self.catalog.materials()))     # November 2026: the decors too
        except Exception:  # noqa: BLE001 - the colours are a convenience; the model is unchanged
            LOG.exception("Colouring the edge bands failed")

    def set_catalog(self, catalog: Catalog) -> None:
        """A catalogue changed by the user (a hardware library imported or removed): saved at once and used."""
        self.catalog = catalog
        self.paint_edge_bands()
        try:
            save_catalog(self.catalog, self.settings.catalog_overrides)
        except FurnitureError as exc:
            self._message(str(exc), False, alert=True)
        except OSError:
            LOG.exception("Saving the catalogue failed")
            self._message(tr("The prices could not be saved; is the user data folder writable?"), False)
        self.form.set_systems(self.catalog.hinges, self.catalog.runners, self.catalog.sliding)
        self._refresh_analysis()

    def apply_catalogue_choices(self, unit: str, libraries: list[str], defaults: dict[str, str]) -> None:
        """Remember the choices of the catalogue dialog; the panel follows (a new unit rebuilds it)."""
        if list(libraries) != list(self.catalog.libraries):
            self.prefs.set("material_libraries", list(libraries))
            try:
                catalog = load_catalog(self.settings.catalog_defaults, self.settings.catalog_overrides, libraries)
            except FurnitureError as exc:
                self._message(str(exc), False)
            else:
                # Prices typed but not saved yet stay.
                catalog.hardware_prices.update(self.catalog.hardware_prices)
                self.catalog = catalog
                self.form.set_material_names(self.catalog.material_names())
                self.form.set_systems(self.catalog.hinges, self.catalog.runners, self.catalog.sliding)
                self._refresh_analysis()
                self._message(tr("Material libraries: {names}", names=", ".join(libraries) or tr("none")), True)
        for kind in ("hinge", "runner"):
            self.prefs.set(f"{kind}_system", defaults.get(kind, ""))
        if self.selected is None:
            self.form.set_system_keys(defaults.get("hinge", ""), defaults.get("runner", ""))
            self._form_changed()
        if unit != units.unit():
            self.prefs.set("unit", unit)
            self._message(tr("Sizes are now shown in: {unit}", unit=units.unit_name(unit)), True)
            from mobilya.ui import workbench
            if workbench._state.get("app") is self:
                workbench.rebuild()                    # every field and table is built again in the new unit
            else:
                units.set_unit(unit)

    def choose_hardware_for_project(self, hinge: str, runner: str) -> bool:
        """Every cabinet of the project drilled for these systems ("" = Freeniture's generic hardware): one Undo step.
        Refused as a whole, with the cabinet and the reason, when one of them cannot take a system."""
        from mobilya.services.hardware_library import choose
        units_ = []
        for model in (self.project or {}).get("cabinets", []):
            spec = Cabinet.of(model["parameters"])
            if spec.is_gap:
                continue
            try:
                chosen = choose(spec, self.catalog, hinge if spec.door_count or spec.niche_door else None,
                                runner if spec.total_drawers else None)
            except FurnitureError as exc:
                self._message(tr("{cabinet}: {reason}", cabinet=model.get("label", model["name"]), reason=exc), False)
                return False
            if chosen != spec:
                units_.append({"name": model["name"], "spec": asdict(chosen)})
        if not units_:
            self._message(tr("Every cabinet already has these systems."), True)
            return False
        return self._dispatch("units_change", {**self._context(), "units": units_, "title": "Change hardware"})

    def save_prices(self) -> None:
        try:
            save_catalog(self.catalog, self.settings.catalog_overrides)
        except FurnitureError as exc:
            self._message(str(exc), False, alert=True)
            return
        except OSError:
            LOG.exception("Saving prices failed")
            self._message(tr("The prices could not be saved; is the user data folder writable?"), False)
            return
        self._catalog_dirty = False
        self._message(tr("Prices saved: {path}", path=self.settings.catalog_overrides), True)

    # ------------------------------------------------------------------ results
    def _success(self, result: dict[str, Any]) -> None:
        kind = result["kind"]
        previous = (self.document, self.selected)
        # A form without unsent edits follows the model (e.g. after FreeCAD's Undo); edits are kept.
        clean = self.selected is not None and not self.form_is_dirty()
        self.document = result["document"]
        self.project = result["project"]
        self.selected = result["selected"]
        self._refresh_project_label()
        self._refresh_cabinet_list()
        if kind == "open":                      # a project from before the band colours, or with other bands
            self.paint_edge_bands()
        # Reload the form only when the model changed or the selection moved; keep unsent edits.
        moved = previous != (self.document, self.selected)
        if self.selected:
            if moved or clean or kind in {"create", "update", "units_change", "open", "select"}:
                self._load_selected()
        elif moved or kind in {"new_project", "open", "delete", "select"}:
            if kind == "new_project":
                self._fresh_form()
            self._enter_create_mode()
        if self.project:
            fronts = all(c.get("fronts_visible", True) for c in self.project["cabinets"])
            self.fronts_checkbox.blockSignals(True)
            self.fronts_checkbox.setChecked(fronts)
            self.fronts_checkbox.blockSignals(False)
        self._default_scopes()
        self._refresh_analysis()
        left = [c.get("label", c["name"]) for c in (self.project or {}).get("cabinets", [])
                if c.get("holes", {}).get("strays")]
        if left:                        # November 2026: copies left outside a cabinet (seen after Undo)
            self._message(tr("Copies of parts were left outside {names} (after Undo). Select the cabinet and press "
                             "'Apply changes': they are removed.", names=", ".join(left)), False)
        stale = [c.get("label", c["name"]) for c in (self.project or {}).get("cabinets", [])
                 if c.get("holes", {}).get("stale") and not c.get("holes", {}).get("strays")]
        if stale:
            self._message(tr("The 3D holes are out of date: {names}. Select the cabinet and press 'Apply changes'.",
                             names=", ".join(stale)), False)
        stale = [c.get("label", c["name"]) for c in (self.project or {}).get("cabinets", [])
                 if c.get("fittings", {}).get("stale")]
        if stale:
            self._message(tr("The 3D handles, latches or legs are out of date: {names}. Select the cabinet and press "
                             "'Apply changes'.", names=", ".join(stale)), False)
        if (self.project or {}).get("worktops_stale"):
            self._message(tr("The worktops are out of date (a cabinet was changed in FreeCAD). Select a base cabinet "
                             "and press 'Apply changes'."), False)
        for problem in (self.project or {}).get("errors", []):
            self._message(f"{problem['label']}: {problem['error']}", False)
        if kind == "open":
            self._retired_notice()
        if kind != "refresh":
            self._message(_success_texts()[kind].format(path=result.get("path") or ""), True)
        model = self._selected_model()
        if kind in {"create", "update"} and model:
            # A detail for the log only: the panel keeps showing "Cabinet created" / "updated".
            self.log.appendPlainText(f"{datetime.now():%H:%M:%S} ✓ "
                                     + tr("{count} separate panels verified.", count=model["part_count"]))
        self._refresh_exceptions()
        self._refresh_part_page()
        self._apply_marks(kind)
        self.production.on_result(result)
        self.kitchen.on_result(result)
        self.bound.on_result(result)

    def _retired_notice(self) -> None:
        """November 2026: what an older file still holds of a feature taken out of the program (``cad.cabinets.
        RETIRED_KINDS``): those objects stay in the file as plain FreeCAD objects; said once, when the file opens."""
        old = (self.project or {}).get("retired") or {}
        if old.get("canvas"):
            self._message(tr("This file holds {count} furniture canvas(es) made with an older Freeniture. The canvas "
                             "was taken out of the program; they stay in the file as plain FreeCAD objects.",
                             count=old["canvas"]), False)
        if old.get("solid_furniture"):
            self._message(tr("This file holds {count} solid-wood piece(s) made with an older Freeniture. Solid-wood "
                             "furniture was taken out of the program; they stay in the file as plain FreeCAD "
                             "objects.", count=old["solid_furniture"]), False)

    def _refresh_project_label(self) -> None:
        if self.project:
            file = self.project.get("file") or ""
            self.project_label.setText(tr("Project: {name} · {file}", name=self.project.get("label", ""),
                                          file=Path(file).name if file else tr("not saved yet")))
            self.project_label.setToolTip(file)
        else:
            self.project_label.setText(tr("Project: create a new one or open one"))
            self.project_label.setToolTip("")

    def _refresh_cabinet_list(self) -> None:
        self.cabinet_list.blockSignals(True)
        self.cabinet_list.clear()
        for model in (self.project or {}).get("cabinets", []):
            p = model["parameters"]
            item = QListWidgetItem(f"{model.get('label', model['name'])}  ·  "
                                   + "×".join(i18n.number(p[key]) for key in ("width", "height", "depth")))
            item.setData(Qt.ItemDataRole.UserRole, model["name"])
            self.cabinet_list.addItem(item)
            if model["name"] == self.selected:
                self.cabinet_list.setCurrentItem(item)
        self.cabinet_list.setVisible(self.cabinet_list.count() > 0)
        if self.cabinet_list.count():
            # As tall as its rows (at most six): one cabinet does not take the room of six.
            rows = min(self.cabinet_list.count(), 6)
            row = self.cabinet_list.sizeHintForRow(0)
            self.cabinet_list.setFixedHeight(rows * row + 2 * self.cabinet_list.frameWidth() + 2)
        self.cabinet_list.blockSignals(False)
        self._refresh_tree()
        self._prefetch_decors()
        hook = self.view_hooks.get("holes_state")   # November 2026: "Holes in the 3D model" shows the model's state
        if hook is not None:
            hook(self.holes_drilled())

    def _prefetch_decors(self) -> None:
        """November 2026: the photos of the makers' decors the project uses, fetched in the background the first
        time (the render and the material lists find them; the 3D model has the colour at once)."""
        from mobilya.services import decors
        names = set()
        for model in (self.project or {}).get("cabinets", []):
            for key, value in model.get("parameters", {}).items():
                if key.endswith("material") and isinstance(value, str):
                    names.add(value)
            for override in model.get("parameters", {}).get("overrides", ()) or ():
                value = override.get("value") if isinstance(override, dict) else getattr(override, "value", None)
                if isinstance(value, str):
                    names.add(value)
        if names:
            decors.prefetch(names, self.settings.data_dir, self.prefs)

    def _update_summary(self) -> None:
        model = self._selected_model()
        if model is None:
            count = len((self.project or {}).get("cabinets", []))
            self.summary.setText(tr("New cabinet · {count} cabinets in the project", count=count) if self.document
                                 else tr("Create or open a project, then add cabinets."))
            return
        p = model["parameters"]
        spec = Cabinet(**p)
        bits = [f"{i18n.number(p['width'])} × {i18n.number(p['height'])} × {i18n.number(p['depth'])} mm",
                tr("{count} panels", count=model["part_count"])]
        if spec.partition_count:
            bits.append(tr("{count} bays", count=spec.bay_count))
        if spec.total_doors:
            bits.append(tr("{count} doors", count=spec.total_doors))
        if spec.total_drawers:
            bits.append(tr("{count} drawers", count=spec.total_drawers))
        shelves = sum(1 for part in spec.parts() if part.group == "shelf" and not part.role.endswith("_b"))
        if shelves:
            bits.append(tr("{count} shelves", count=shelves))
        self.summary.setText(f"{model.get('label', model['name'])}  ·  " + "  ·  ".join(bits))

    def _build_empty_covers(self) -> None:
        """A notice over each output tab while the project has nothing for it (no cabinet, no bound part): the
        tabs never show the template in the form as if it were in the model."""
        from mobilya.ui.empty_cover import EmptyCover
        no_cabinet = tr("There is no cabinet in the project yet. Add one from the Freeniture panel ('Add cabinet'); its "
                        "drawings, holes and lists appear here.")
        nothing = tr("There is nothing in the project yet. Add a cabinet from the Freeniture panel.")
        self._covers = [(EmptyCover(page, no_cabinet), "drawn") for page in (self.drawing_tab, self.drill_tab)]
        self._covers += [(EmptyCover(self.exploded.tab, no_cabinet), "cabinet"),
                         (EmptyCover(self.sheets.tab, no_cabinet), "board")]     # bound parts alone are drawn too
        self._covers += [(EmptyCover(page, no_cabinet), "board") for page in (   # bound parts are cut too
            self.cutlist_tab, self.sheet_tab, self.hardware_tab)]
        self._covers += [(EmptyCover(self.cost_tab, nothing), "any"), (EmptyCover(self.production.tab, nothing), "any")]
        self._update_empty_covers()

    def _update_empty_covers(self) -> None:
        project = self.project or {}
        cabinets = bool(project.get("cabinets"))
        bound = any("error" not in m for m in project.get("bound", []) or [])
        have = {"cabinet": cabinets, "board": cabinets or bound, "any": cabinets or bound,
                "drawn": cabinets}
        for cover, needs in getattr(self, "_covers", []):
            cover.set_empty(not have[needs])

    def _refresh_analysis(self) -> None:
        models = (self.project or {}).get("cabinets", [])
        bound = [m for m in (self.project or {}).get("bound", []) or [] if "error" not in m]     # stage BP1
        try:
            worktops = (self.project or {}).get("worktops")
            self.analysis = analyze(models, self.catalog, worktops, self.project_code(), bound)                 if models or bound else None
        except (FurnitureError, ValueError) as exc:
            LOG.exception("Analysis failed")
            self.analysis = None
            self._message(str(exc), False)
        self._base_cost = self.analysis.cost if self.analysis else None
        self._apply_cost_choices()
        self._update_summary()
        self._fill_cutlist()
        self._fill_sheets()
        self._fill_hardware()
        self._fill_cost()
        self._draw_hosted()
        if getattr(self, "production", None) is not None:
            self.production.refresh()
        if getattr(self, "quote_panel", None) is not None:
            self.quote_panel.refresh()
        if getattr(self, "kitchen", None) is not None:
            self.kitchen.refresh()
        if getattr(self, "bound", None) is not None:
            self.bound.refresh()
        if getattr(self, "hosted_page", None) is not None:
            self.hosted_page.refresh()
        if getattr(self, "exploded", None) is not None:
            self.exploded.refresh()
        if getattr(self, "assembly", None) is not None:
            self.assembly.refresh()
        if getattr(self, "sheets", None) is not None:
            self.sheets.refresh()
        self._update_empty_covers()

    def _cut_rows(self) -> list[CutlistRow]:
        return self._cut_rows_marked()[0]

    def _cut_rows_marked(self) -> tuple[list[CutlistRow], set[str]]:
        """The rows of the chosen scope and the keys of the rows made differently from the rule (stage O2)."""
        if self.cut_scope.currentData() == "project":
            rows = list(self.analysis.rows) if self.analysis else []
            models = (self.project or {}).get("cabinets", [])
        else:
            model = self._selected_model()
            rows = from_model(model, self.unit_id(model["name"])) + self.hosted_rows(model) if model else []
            models = [model] if model else []
        marks = exception_marks(models, rows, {m["name"]: self.unit_id(m["name"]) for m in models})
        return (group_rows(rows) if self.group_parts.isChecked() else rows), marks

    def hosted_rows(self, model: dict[str, Any]) -> list[CutlistRow]:
        """The bound parts placed in this cabinet (a shelf added between its faces) for its own lists."""
        from mobilya.services.bound import rows as bound_rows
        bound = [m for m in (self.project or {}).get("bound", []) or [] if "error" not in m]
        return bound_rows(bound, self.project_code(), model["name"]) if bound else []

    def _fill_cutlist(self, *_: Any) -> None:
        try:
            rows, marks = self._cut_rows_marked()
        except (FurnitureError, ValueError) as exc:
            rows, marks = [], set()
            self._message(str(exc), False)
        # Stage O2: a last column marks the parts made differently from the rule, only when there are some.
        mark_column = len(_cut_headers()) - 1
        self.parts_table.setColumnHidden(mark_column, not marks)
        self.parts_table.setRowCount(len(rows))
        for row_index, row in enumerate(rows):
            band = f"{row.band_length}/{row.band_width}" if row.band_thickness else "—"
            # Stage F: lengths in the unit chosen; the board thickness stays in mm.
            cells = [row.part_name, row.cabinet, str(row.quantity), units.size(row.length), units.size(row.width),
                     _number(row.thickness), material_label(row.material), band, GRAIN_TEXT()[row.grain],
                     units.size(row.cut_length), units.size(row.cut_width), str(row.holes) if row.holes else "—",
                     row.part_id]
            for column, text in enumerate(cells):
                item = QTableWidgetItem(text)
                if column in (2, 3, 4, 5, 9, 10):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.parts_table.setItem(row_index, column, item)
            marked = is_marked(row, marks)
            item = QTableWidgetItem(EXCEPTION_MARK if marked else "")
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            if marked:
                item.setToolTip(tr("Made differently from the rule (part exception)"))
            self.parts_table.setItem(row_index, mark_column, item)
        self.cut_summary.setText(tr("{parts} parts · {area} m² of board · {band} m of edge band. Edge band L/W: banded "
                                    "edges along the length/width; the cut size subtracts the band thickness.",
                                    parts=sum(r.quantity for r in rows), area=f"{sum(r.area_m2 for r in rows):.2f}",
                                    band=f"{sum(r.band_meters for r in rows):.1f}"))

    def _fill_sheets(self) -> None:
        if not self.analysis:
            self.sheet_plan.set_layouts([])
            self.sheet_summary.setText("")
            return
        nesting = self.analysis.nesting
        from mobilya.ui.drawings import shape_outlines
        if self.stock_check.isChecked() and self.analysis.rows:
            from mobilya.services import stock as st
            from mobilya.ui.stock_dialog import plan_text
            try:
                cut = self.stock_plan(self.analysis.rows, st.load(self.settings.data_dir))
            except FurnitureError as exc:
                self.sheet_plan.set_layouts(nesting.layouts, shape_outlines(self.analysis.rows))
                self.sheet_summary.setText("⚠ " + str(exc))
                return
            rests = {i: [(r.x, r.y, r.length, r.width) for r in cut.offcuts_of(i)]
                     for i in range(len(cut.nesting.layouts))}
            self.sheet_plan.set_layouts(cut.nesting.layouts, shape_outlines(self.analysis.rows), rests)
            self.sheet_summary.setText(plan_text(cut))
            return
        from mobilya.services.nesting import offcuts, summaries
        from mobilya.ui.drawings import sheet_summary_text
        rests = {i: offcuts(layout) for i, layout in enumerate(nesting.layouts)}
        self.sheet_plan.set_layouts(nesting.layouts, shape_outlines(self.analysis.rows), rests)
        text = "\n".join(sheet_summary_text(material, thickness, found)
                         for (material, thickness), found in sorted(summaries(nesting).items()))
        if nesting.oversized:
            text += "\n⚠ " + tr("Does not fit on a sheet: {parts}", parts="; ".join(nesting.oversized))
        self.sheet_summary.setText(text)

    def _fill_hardware(self) -> None:
        items = self.analysis.hardware if self.analysis else []
        self.hardware_table.setRowCount(len(items))
        for row, item in enumerate(items):
            for column, text in enumerate((item.name, str(item.quantity), item.unit)):
                self.hardware_table.setItem(row, column, QTableWidgetItem(text))
        self.drilling_notes.setPlainText("\n".join(self.analysis.drilling) if self.analysis else "")

    # ------------------------------------------------------------------ cost lines left out, the boxes (November 2026)
    def cost_excluded(self) -> list[tuple]:
        """The keys of the cost lines the user left out of this project's total."""
        stored = (self.prefs.get("cost_excluded", {}) or {}).get(self.project_code(), [])
        return [tuple(key) for key in stored]

    def set_cost_included(self, key: tuple, included: bool) -> None:
        everything = dict(self.prefs.get("cost_excluded", {}) or {})
        keys = [list(k) for k in self.cost_excluded() if tuple(k) != tuple(key)]
        if not included:
            keys.append(list(key))
        everything[self.project_code()] = keys
        self.prefs.set("cost_excluded", everything)
        self.refresh_cost()

    def _apply_cost_choices(self) -> None:
        """The estimate with the packing's boxes (by the m² of board) and the lines the user left out."""
        base = getattr(self, "_base_cost", None)
        if self.analysis is None or base is None:
            return
        packing = getattr(self, "packing", None)
        extra = packing.cost_lines() if packing is not None else []
        self.analysis.cost = base.choosing(self.cost_excluded(), extra)

    def refresh_cost(self) -> None:
        """The cost again (a line ticked or unticked, the boxes changed) without working out the project again."""
        self._apply_cost_choices()
        self._fill_cost()
        if getattr(self, "quote_panel", None) is not None:
            self.quote_panel.refresh()

    def _fill_cost(self) -> None:
        self.cost_table.blockSignals(True)
        lines = self.analysis.cost.lines if self.analysis else []
        self.cost_table.setRowCount(len(lines))
        for row, line in enumerate(lines):
            tick = QTableWidgetItem("")
            tick.setFlags((tick.flags() | Qt.ItemFlag.ItemIsUserCheckable) & ~Qt.ItemFlag.ItemIsEditable)
            tick.setCheckState(Qt.CheckState.Checked if line.included else Qt.CheckState.Unchecked)
            tick.setData(Qt.ItemDataRole.UserRole, line.key)
            tick.setToolTip(tr("Counted in the total"))
            self.cost_table.setItem(row, 0, tick)
            amount = (money(line.total) if line.included else tr("not included")) if line.priced else "—"
            cells = [line.category, line.description, f"{i18n.number(line.quantity)} {line.unit}",
                     _number(line.unit_price) if line.unit_price else "", amount]
            for column, text in enumerate(cells, 1):
                item = QTableWidgetItem(text)
                if column == 4:
                    item.setData(Qt.ItemDataRole.UserRole, line.key)
                    item.setToolTip(tr("Enter a unit price"))
                else:
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                if column >= 3:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if not line.included:
                    item.setForeground(QColor("#9aa6b5"))
                self.cost_table.setItem(row, column, item)
        self.cost_table.blockSignals(False)
        if self.analysis:
            cost = self.analysis.cost
            missing = ("  ·  " + tr("{count} items have no price", count=len(cost.unpriced))) if cost.unpriced else ""
            left = ("  ·  " + tr("{count} left out", count=len(cost.left_out))) if cost.left_out else ""
            self.cost_total.setText(tr("Materials total: {total} {currency}", total=money(cost.total),
                                       currency=cost.currency) + missing + left)
        else:
            self.cost_total.setText("")

    def _price_edited(self, item: QTableWidgetItem) -> None:
        if item.column() == 0:
            key = item.data(Qt.ItemDataRole.UserRole)
            included = item.checkState() == Qt.CheckState.Checked
            QTimer.singleShot(0, lambda: self.set_cost_included(tuple(key), included))
            return
        if item.column() != 4:
            return
        key = item.data(Qt.ItemDataRole.UserRole)
        try:
            price = parse_amount(item.text())
        except ValueError:
            self._message(tr("A price must be zero or a positive number (e.g. 1250,50)."), False)
            QTimer.singleShot(0, self._fill_cost)
            return
        if key[0] == "sheet" and len(key) > 3:           # another size of a board bought in several
            from mobilya.services import sheet_sizes
            self.catalog = sheet_sizes.put(self.catalog, key[1], [key[2]], key[3], key[4], price)
        elif key[0] == "sheet":
            sheet = self.catalog.sheet_for(key[1], key[2])
            self.catalog = self.catalog.with_sheet(replace(sheet, price=price, known=True)
                                                   if sheet.known else SheetMaterial(key[1], key[2], price=price))
        elif key[0] == "band" and len(key) > 2:          # a band of the edge band library
            self.catalog.edge_bands = [replace(b, price=price) if b.code == key[2] else b for b in self.catalog.edge_bands]
        elif key[0] == "band":
            self.catalog.band_prices[f"{key[1]:g}"] = price
        else:
            self.catalog.hardware_prices[key[1]] = price
        self._catalog_dirty = True
        QTimer.singleShot(0, self._refresh_analysis)

    def _saw_settings_changed(self) -> None:
        self.catalog = replace(self.catalog, kerf=self.kerf_input.value(), trim=self.trim_input.value(),
                               nest_goal=self.nest_goal.currentData() or "waste")
        self._catalog_dirty = True
        self._refresh_analysis()

    def _message(self, text: str, success: bool, alert: bool = False) -> None:
        LOG.info("UI: %s", text)
        collected = getattr(self, "_collected", None)
        if collected is not None:               # November 2026: sending to production, said in its summary
            collected.append((text, success))
            alert = False
        symbol = "✓" if success else "!"
        self.log.appendPlainText(f"{datetime.now():%H:%M:%S} {symbol} {text}")
        status = getattr(self.host, "statusBar", None)
        if callable(status):
            status().showMessage(text, 8000)
        # FreeCAD's report view is usually closed: the panel itself shows what just happened.
        page = getattr(self, "part_page", None)
        if page is not None and self.part_page_open():
            page.show_status(text, success)          # "This part" shows a refusal where the button was pressed
        label = getattr(self, "message_label", None)
        if label is not None:
            from html import escape
            from mobilya.ui.support import mentions_log
            if not success and mentions_log(text):
                label.setTextFormat(Qt.TextFormat.RichText)
                label.setText("⚠ " + escape(text) + f' <a href="report">{escape(tr("Report a problem…"))}</a>')
            else:
                label.setTextFormat(Qt.TextFormat.PlainText)
                label.setText(("✓ " if success else "⚠ ") + text)
            label.setObjectName("" if success else "error")
            label.style().unpolish(label)
            label.style().polish(label)
            label.show()
        if alert and not success and self.host is not None:
            fields.tell(self._dialog_parent(), tr("Something went wrong"), text)

    def report_problem(self) -> str:
        """The problem report copied and the log file opened (``ui.support``)."""
        from mobilya.ui.support import report_problem
        return report_problem(self._dialog_parent() if self.host is not None else None, self.settings)

    def ask_to_save_prices(self) -> None:
        """Offered when the workbench closes with edited prices."""
        if not self._catalog_dirty:
            return
        answer = fields.ask(self._dialog_parent(), tr("Unsaved prices"),
                                      tr("Prices or saw settings changed. Save them?"))
        if answer:
            self.save_prices()


def free_name(path: Path) -> Path:
    """``path`` itself, or with " (2)", " (3)"... before the suffix when it is taken."""
    if not path.exists():
        return path
    number = 2
    while True:
        candidate = path.with_name(f"{path.stem} ({number}){path.suffix}")
        if not candidate.exists():
            return candidate
        number += 1

