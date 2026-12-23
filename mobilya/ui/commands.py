"""FreeCAD commands (toolbar and menu) of the Freeniture workbench."""
from pathlib import Path

from mobilya.i18n import tr
from mobilya.ui import workbench

ICONS = Path(__file__).resolve().parents[2] / "resources" / "icons"
DOCS = Path(__file__).resolve().parents[2] / "docs"
# The start guide in the interface language; English for every other language.
GUIDES = {"tr": "KILAVUZ.md"}
DEFAULT_GUIDE = "GUIDE.md"


def _icon(name: str) -> str:
    path = ICONS / f"{name}.svg"
    return str(path) if path.is_file() else str(ICONS / "mobilya.svg")


class _Command:
    """Small adapter from a plain method to FreeCAD's command protocol."""

    def __init__(self, name: str, text: str, tip: str, icon: str, run, active="ready", accel: str = "",
                 checkable: bool = False):
        self.name, self.text, self.tip, self.icon, self.run, self.active, self.accel = \
            name, text, tip, icon, run, active, accel
        self.checkable = checkable          # an on/off mode: FreeCAD shows its state on the button

    def GetResources(self):  # noqa: N802 - FreeCAD API
        resources = {"Pixmap": _icon(self.icon), "MenuText": tr(self.text), "ToolTip": tr(self.tip)}
        if self.name == LESSONS:            # November 2026: unfinished lessons or every one finished
            done = lessons_done()
            resources["Pixmap"] = lessons_icon(done)
            resources["ToolTip"] = tr(self.tip) + " — " + (tr("every lesson finished") if done
                                                          else tr("some lessons are still to do"))
        if self.accel:
            resources["Accel"] = self.accel
        if self.checkable:
            resources["Checkable"] = False
        return resources

    def Activated(self, checked=None):  # noqa: N802 - a checkable command gets its new state
        if self.checkable:
            self.run(bool(checked))
        else:
            self.run()

    def IsActive(self):  # noqa: N802
        if self.active is None:
            return True
        return workbench.app().can(self.active)


def _with_app(method: str):
    def run() -> None:
        app = workbench.app()
        app.commit_typing()    # toolbar buttons do not take the focus: a number being typed still counts
        getattr(app, method)()
    return run


DRILL = "Mobilya_DrillHoles"


def sync_checked(name: str, on: bool) -> None:
    """Show an on/off command's state on its toolbar button and menu entry (FreeCAD keeps the state it was given
    first: a project opened with drilled holes must show the button pressed)."""
    try:
        import FreeCADGui
        for action in FreeCADGui.Command.get(name).getAction():
            if action.isCheckable() and action.isChecked() != bool(on):
                action.blockSignals(True)
                action.setChecked(bool(on))
                action.blockSignals(False)
    except Exception:  # noqa: BLE001 - outside FreeCAD, or the command not built yet
        pass


def _render() -> None:
    """A render with the Render tab's choices: the outputs come forward on that tab."""
    app = workbench.app()
    app.commit_typing()
    workbench.show_outputs()
    app.render.show_and_start()


def _settings_page(page: str, fallback) -> None:
    """November 2026: a page of the settings centre by its key ("interface", "render"); a centre that does not know
    page keys yet gives the older window instead."""
    app = workbench.app()
    app.commit_typing()
    try:
        app.open_settings(page)
    except (TypeError, ValueError, KeyError, IndexError):
        fallback()


def _render_settings() -> None:
    _settings_page("render", lambda: workbench.app().render.open_settings())


def _language_settings() -> None:
    _settings_page("interface", _choose_language)


def _text_size_settings() -> None:
    _settings_page("interface", _choose_text_size)


def _shortcuts() -> None:
    _settings_page("shortcuts", _open_guide)


def _joints() -> None:
    workbench.show_panel()
    workbench.app().open_joints()


def _remove_holes() -> None:
    app = workbench.app()
    app.commit_typing()
    app.drill_holes(False)
    sync_checked(DRILL, app.holes_drilled())


def _drill_toggle(on: bool) -> None:
    """November 2026: "Holes in the 3D model" is one on/off button: on drills every cabinet's holes into the model,
    off takes them out; a refused change (unsent form edits) puts the button back as the model is."""
    app = workbench.app()
    app.commit_typing()
    app.drill_holes(on)
    sync_checked(DRILL, app.holes_drilled())


def _find_command() -> None:
    from mobilya.ui.command_search import open_search
    open_search(workbench.app(), workbench._main_window())


def _send_to_production() -> None:
    """The short list of what goes in, then every output in one new folder (``send_production``)."""
    app = workbench.app()
    app.commit_typing()
    app.send_to_production_dialog()


def _xray(on: bool) -> None:
    from mobilya.ui import xray
    xray.set_xray(on)


def _show_bands(on: bool) -> None:
    from mobilya.ui import band_view
    band_view.set_bands_shown(workbench.app(), on)


def _smart_xray(on: bool) -> None:
    from mobilya.ui import xray
    xray.set_smart(on)


def _cabinet_size() -> None:
    from mobilya.ui import measure
    measure.show_sizes(workbench.app())


def _tape(on: bool) -> None:
    from mobilya.ui import measure
    measure.set_tape(on)


def _open_close() -> None:
    from mobilya.ui import open_close
    if not open_close.toggle():
        from mobilya.ui import fields
        fields.tell(workbench._main_window(), tr("Open / close"), tr("This document has no doors or drawers."))


def _select_through() -> None:
    from mobilya.ui import xray
    if not xray.select_through():
        from mobilya.ui import fields
        fields.tell(workbench._main_window(), tr("Select Through"), tr("Open a 3D view first."))


def language_choices() -> list[tuple[str, str]]:
    """(code, text) of every language whose catalogue is present (stage G); an incomplete one shows how much of
    Freeniture it covers, so a translator's work in progress can be tried at once."""
    import mobilya.i18n as i18n
    choices = []
    for code, name in i18n.available_languages().items():
        share = i18n.coverage(code)
        choices.append((code, name if share >= 0.995 else tr("{language} ({percent} % translated)", language=name,
                                                           percent=f"{share * 100:.0f}")))
    return choices


def _choose_language() -> None:
    from mobilya.ui.qt import QInputDialog
    import mobilya.i18n as i18n
    choices = language_choices()
    texts = [text for _, text in choices]
    current = next((i for i, (code, _) in enumerate(choices) if code == i18n.language()), 0)
    text, ok = QInputDialog.getItem(workbench._main_window(), tr("Language"), tr("Interface language"),
                                    texts, current, False)
    code = next((code for code, label in choices if label == text), None)
    if ok and code and code != i18n.language():
        workbench.set_language(code)
        # FreeCAD keeps command texts it has already shown; the panel changes at once.
        workbench.app()._message(tr("Menu and toolbar texts change after FreeCAD is restarted."), True)


def _about() -> None:
    from mobilya import __version__
    from mobilya.ui.qt import QMessageBox
    QMessageBox.about(workbench._main_window(), tr("About Freeniture"), tr(
        "Freeniture {version}: parametric furniture design for FreeCAD.\nCarcasses, shelves, plinths, doors, "
        "drawers, connectors and holes; cut lists, sheet plans, hardware, costs, drawings, drilling plans and "
        "CNC files.\n\nFree and open source.", version=__version__))


def _report_problem() -> None:
    """November 2026: the versions and the end of the log to the clipboard, the log file opened (``ui.support``)."""
    from mobilya.ui.support import report_problem
    report_problem(workbench._main_window())


def _open_lessons() -> None:
    workbench.show_panel()
    workbench.app().lessons.open_list()


LESSONS = "Mobilya_Lessons"


def lessons_icon(done: bool) -> str:
    """The Lessons button's picture: a cap with an orange mark while lessons are left, a green tick when all are done."""
    return _icon("lessons_done" if done else "lessons")


def lessons_done() -> bool:
    """Every lesson finished, read from the preferences (without building the panel)."""
    try:
        from mobilya.services.preferences import Preferences
        from mobilya.settings import Settings
        from mobilya.ui.lesson_box import DONE_PREFERENCE, all_done
        finished = Preferences(Settings.default().data_dir).get(DONE_PREFERENCE, [])
        return all_done({key for key in finished if isinstance(key, str)})
    except Exception:  # noqa: BLE001 - the icon is a hint; unread preferences show the lessons as still to do
        return False


def refresh_lessons_icon(done: bool) -> None:
    """Show the new state on the toolbar button and the menu entry at once (FreeCAD keeps the first picture)."""
    try:
        from mobilya.ui.qt import QAction, QIcon
        window = workbench._main_window()
    except Exception:  # noqa: BLE001 - outside FreeCAD there is no toolbar
        return
    if window is None:
        return
    for action in window.findChildren(QAction):
        if action.objectName() == LESSONS:
            action.setIcon(QIcon(lessons_icon(done)))


def _choose_text_size() -> None:
    from mobilya.ui import access
    from mobilya.ui.qt import QInputDialog
    app = workbench.app()
    texts = [f"{scale * 100:.0f} %" for scale in access.SCALES]
    current = min(range(len(access.SCALES)), key=lambda i: abs(access.SCALES[i] - access.text_scale(app)))
    text, ok = QInputDialog.getItem(workbench._main_window(), tr("Text size"), tr("Size of Freeniture's text"), texts,
                                    current, False)
    if ok:
        access.apply_text_scale(app, access.SCALES[texts.index(text)])


def _save_own_template() -> None:
    """Stage BP5: keep the design of the project as the workshop's own template."""
    workbench.show_panel()
    app = workbench.app()
    app.commit_typing()
    app.own_templates.open_save()


def _own_templates() -> None:
    workbench.show_panel()
    workbench.app().own_templates.open_manage()


def guide_path(language: str | None = None) -> Path:
    """The start guide (Markdown) for a language (default: the interface language)."""
    import mobilya.i18n as i18n
    return DOCS / GUIDES.get(language or i18n.language(), DEFAULT_GUIDE)


def guide_page(language: str | None = None) -> Path:
    """What the Guide command opens: the HTML copy, which every web browser shows with its pictures
    (many Windows computers have no program for .md files); the Markdown file if the copy is missing."""
    source = guide_path(language)
    page = source.with_suffix(".html")
    return page if page.is_file() else source


def _open_guide() -> None:
    from mobilya.ui import fields
    from mobilya.ui.qt import QDesktopServices, QUrl
    path = guide_page()
    if not path.is_file():
        fields.tell(workbench._main_window(), tr("Guide"), tr("The start guide was not found: {path}", path=str(path)))
        return
    if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
        fields.tell(workbench._main_window(), tr("Guide"),
                    tr("No program could open the guide. Open this file yourself: {path}", path=str(path)))


COMMANDS = [
    _Command("Mobilya_Panel", "Freeniture panel", "Show or hide the guided design panel", "mobilya",
             workbench.toggle_panel, None),
    # November 2026: the cabinets of the project and the product tree in one window (on the right); the tree's own
    # command opens that window with the tree shown.
    _Command("Mobilya_Cabinets", "Cabinets and parts", "Show or hide the window with the project's cabinets and, "
             "under them, every part by kind (the product tree); click a part to open \"This part\"",
             "cabinets", workbench.toggle_cabinets, None),
    _Command("Mobilya_Tree", "Product tree", "Open the cabinets window with the product tree shown (every part by "
             "kind); press again to hide the tree", "tree", workbench.toggle_tree, None),
    _Command("Mobilya_Outputs", "Drawings and lists", "Every output of the project in a tab beside the 3D view: "
             "drawings, assembly guide, cut list, sheet plan, holes and CNC programs, hardware, cost and production",
             "outputs", workbench.show_outputs, None),
    _Command("Mobilya_FindCommand", "Find a command…", "Find any command, output or setting by a word or two, see "
             "what it does and run it or open where it is (Ctrl+Shift+P)", "find", _find_command, None,
             "Ctrl+Shift+P"),
    _Command("Mobilya_3DView", "3D view", "Go back to the 3D model", "view3d", workbench.show_3d_view, None),
    # October 2026: seeing and selecting through the furniture (visual only; FreeCAD's own transparency and picking).
    _Command("Mobilya_XRay", "X-Ray", "See through the furniture: its parts about 75 % transparent; press again for "
             "their own look back (nothing of the model changes)", "xray", _xray, None, "X, R", checkable=True),
    _Command("Mobilya_SmartXRay", "Smart X-Ray", "The parts between you and the selection become transparent, "
             "again when the selection or the view changes; press again to end", "xray_smart", _smart_xray, None,
             "X, A", checkable=True),
    _Command("Mobilya_ShowBands", "Show edge bands", "Which edges are banded, on the model: the furniture becomes "
             "see-through and every banded edge is drawn in a strong colour, a colour per band; press again for their "
             "own look back (nothing of the model changes)", "show_bands", _show_bands, None, "X, B", checkable=True),
    _Command("Mobilya_SelectThrough", "Select Through", "Select a part, face, edge or vertex behind the one in front: "
             "click, then choose from everything under the cursor (FreeCAD 1.1: its Clarify Selection). Quicker: "
             "Shift+click selects the part behind, again the next one back",
             "select_through", _select_through, None, "X, S"),
    _Command("Mobilya_OpenClose", "Open / close", "Open the doors and drawers in the 3D view (the selected ones, or "
             "all); press again to close them. Only the view: the model, the drawings and the lists stay closed",
             "open_close", _open_close, None, "X, O"),
    # November 2026: measuring for people who do not know FreeCAD.
    _Command("Mobilya_CabinetSize", "Cabinet size", "The selected cabinet's outside width, depth and height (every "
             "cabinet's when none is selected), drawn beside it in the 3D view; press again to hide them",
             "measure_size", _cabinet_size, None, "M, S"),
    _Command("Mobilya_Tape", "Tape measure", "Measure between two points: click a point, then the "
             "second one; the points snap to corners, middles, edges and faces. Esc or a right click ends it",
             "tape", _tape, None, "M, T", checkable=True),
    _Command("Mobilya_NewProject", "New project", "Start a new furniture project", "new", _with_app("new_project")),
    _Command("Mobilya_OpenProject", "Open project", "Open a saved project", "open", _with_app("open_project")),
    _Command("Mobilya_Save", "Save project", "Save the project", "save", _with_app("save_project"), "save"),
    _Command("Mobilya_SaveAs", "Save project as…", "Save the project under another name or in another folder",
             "save", _with_app("save_project_as"), "save"),
    _Command("Mobilya_AddCabinet", "Add cabinet", "Add the cabinet in the form to the project", "add",
             _with_app("create_cabinet"), "add"),
    _Command("Mobilya_Apply", "Apply changes", "Update the selected cabinet", "apply", _with_app("update_cabinet"),
             "update"),
    _Command("Mobilya_Duplicate", "Duplicate cabinet", "Copy the selected cabinet next to the run", "duplicate",
             _with_app("duplicate_selected"), "duplicate"),
    _Command("Mobilya_Delete", "Delete cabinet", "Delete the selected cabinet", "delete",
             _with_app("delete_selected"), "delete"),
    # November 2026: the bent edges of the selected cabinet, on a cube (``bend_cube.BendDialog``).
    _Command("Mobilya_Bends", "Bent edges…", "Bend the selected cabinet's edges round: click an edge of the cube, "
             "give its radius", "bends", _with_app("open_bends"), "bends"),
    _Command("Mobilya_CutList", "Cut list CSV", "Export the cut list", "csv", _with_app("export_cutlist"),
             "outputs"),
    _Command("Mobilya_Packing", "Packing", "Pack the boards of the project in as few, as small packages as possible "
             "(Drawings and lists › Packing)", "packing", _with_app("open_packing"), None),
    _Command("Mobilya_Report", "Production report PDF", "Export the production report", "report",
             _with_app("export_report"), "outputs"),
    _Command("Mobilya_SendToProduction", "Send to production…", "Every output in one new folder, for the selected "
             "cabinet or the whole project: drawings, assembly guide, cut list, edge banding, labels, sheet plan, "
             "drilling plan, CNC programs and more; you tick what goes in", "production", _send_to_production,
             "production"),
    _Command("Mobilya_Drawing", "Drawing PDF", "Export the technical drawing", "drawing",
             _with_app("export_drawing"), "drawing"),
    _Command("Mobilya_DrillingPlan", "Drilling plan PDF", "Export the drilling plan", "drill",
             _with_app("export_drilling_pdf"), "drilling"),
    _Command("Mobilya_HoleList", "Hole list CSV", "Export every hole of the project as a list", "csv",
             _with_app("export_hole_list"), "drilling"),
    _Command("Mobilya_CNC", "CNC programs…", "The router's files in a new folder, in the formats ticked on the Holes "
             "tab: NC programs, DXF drawings, sheet programs with a page per sheet for the operator, MPR…; a summary "
             "says what was written", "cnc", _with_app("export_cnc_files"), "drilling"),
    _Command("Mobilya_Step", "STEP export", "Export the 3D model as STEP", "step", _with_app("export_step"),
             "outputs"),
    _Command("Mobilya_Render", "Render", "A photo-like image of what the 3D view shows, made by Blender in the "
             "background (light, camera and quality in the Render tab of the outputs)", "render", _render),
    _Command("Mobilya_RenderSettings", "Render settings…", "Blender's path, the render's defaults, the look of each "
             "material and the quote's picture", "render", _render_settings, None),
    _Command("Mobilya_Language", "Language…", "Choose the interface language", "language", _language_settings, None),
    # November 2026: the settings and management centre on the toolbar (it left the panel's top row).
    _Command("Mobilya_Settings", "Settings and management…", "Settings and management: company, defaults of new "
             "cabinets, materials, stock, prices, CNC, the menu layout, the language and backups", "settings",
             _with_app("open_settings"), None),
    _Command("Mobilya_Catalogues", "Hardware and catalogues…", "Units (mm or inch), material libraries per country and the "
             "supplier hardware library (Blum, Hettich, Grass, Samet and your own)", "catalogue",
             _with_app("open_catalogues"), None),
    _Command("Mobilya_About", "About Freeniture", "Version and licence", "mobilya", _about, None),
    _Command("Mobilya_Guide", "Guide", "Open the start guide", "guide", _open_guide, None),
    _Command("Mobilya_Shortcuts", "Keyboard shortcuts…", "Every key and mouse shortcut of Freeniture in one list",
             "shortcuts", _shortcuts, None),
    _Command("Mobilya_ReportProblem", "Report a problem", "Copy the versions and the latest lines of the log, to "
             "paste into an e-mail when something went wrong; the log file opens too", "report_problem",
             _report_problem, None),
    _Command("Mobilya_Lessons", "Lessons…", "Short guided lessons inside FreeCAD, step by step", "lessons",
             _open_lessons, None),
    _Command("Mobilya_TextSize", "Text size…", "Make Freeniture's text larger or smaller", "textsize",
             _text_size_settings, None),
    # Stage BP5: the workshop's own templates.
    _Command("Mobilya_SaveTemplate", "Save as template…", "Keep a cabinet with its bound parts (or bound parts in a "
             "box of faces) as your own template, to make it again at other sizes", "own_template_save",
             _save_own_template),
    _Command("Mobilya_ProductionRules", "Production rules…", "Your production rules: rule sets for hinges, cam "
             "locks and joints, applied to a part, a cabinet or the project with a preview", "rules",
             _with_app("open_production_rules"), None),
    _Command("Mobilya_HoleTemplates", "Hole templates…", "For each connector and the shelf pins: how many by the "
             "length and how far the first and last stand from the ends; your templates, given to one or every cabinet",
             "hole_templates", _with_app("open_hole_templates"), None),
    _Command("Mobilya_Connectors", "Connectors…", "Your own carcass connectors, described by the holes one piece "
             "needs and drawn as you write them", "hole_templates", _with_app("open_connectors"), None),
    _Command("Mobilya_EdgeBands", "Edge bands…", "Your edge bands with colour and price per metre, and putting "
             "them on the edges of parts", "edge_band", _with_app("open_edge_bands"), None),
    _Command("Mobilya_Materials", "Material management…", "Every material and thickness of the product: change them "
             "for all cabinets at once, with what the board stock holds", "materials", _with_app("open_materials"),
             None),
    _Command("Mobilya_Stock", "Board stock…", "Your sheets and offcuts by type and colour, a barcode each: the rack, "
             "the materials, which part is cut from which material, and the saw plan cut from the stock", "stock",
             _with_app("open_stock"), None),
    # October 2026: holes and connectors in one menu.
    _Command("Mobilya_Joints", "Joints and holes of the cabinet…", "The connector of the carcass, the dowel and "
             "minifix sizes and the hole template of the selected cabinet (the form's Joints and holes step)", "hole_templates",
             _joints, None),
    # November 2026: one on/off button (it shows whether the model has its holes, also after a project is opened).
    _Command("Mobilya_DrillHoles", "Holes in the 3D model", "On: every hole of every cabinet is cut into the 3D "
             "model (slower; the STEP file takes them too). Off: the model without holes (faster). The drilling "
             "plan, the hole list and the CNC programs always have every hole. One Undo step.", "drill_holes",
             _drill_toggle, "drilling", checkable=True),
    _Command("Mobilya_RemoveHoles", "Remove the holes from the 3D model", "The 3D model without holes again (faster); "
             "the drilling plan, the hole list and the CNC files keep every hole", "remove_holes",
             _remove_holes, "drilling"),
    _Command("Mobilya_OwnTemplates", "Own templates…", "Your workshop's templates: use, rename, duplicate, delete, "
             "import and export", "own_template", _own_templates, None),
]
# The menu and the toolbars. December 2026: a submenu per thing one works on, each short, in the order of the work: the
# project, the cabinet, its materials, its holes, looking at it, the outputs; the settings and the help last. The windows
# come first of all. The exports that "Drawings and lists" holds with their options (drawing, drilling plan, report, cut
# list, hole list, STEP, render) and the render's settings (on its tab and in the settings) are in no menu: they stay
# commands (``UNLISTED``), found by "Find a command…" and run by the assistant and the lessons.
MENUS = [
    ((), ["Mobilya_FindCommand", "Separator", "Mobilya_Panel", "Mobilya_Cabinets", "Mobilya_Outputs"]),
    (("Project",), ["Mobilya_NewProject", "Mobilya_OpenProject", "Separator", "Mobilya_Save", "Mobilya_SaveAs"]),
    (("Cabinet",), ["Mobilya_AddCabinet", "Mobilya_Apply", "Mobilya_Duplicate", "Mobilya_Delete", "Separator",
                    "Mobilya_Bends", "Separator", "Mobilya_SaveTemplate", "Mobilya_OwnTemplates"]),
    (("Materials",), ["Mobilya_Materials", "Mobilya_EdgeBands", "Mobilya_Stock"]),
    (("Holes and connectors",), ["Mobilya_Joints", "Mobilya_DrillHoles", "Separator", "Mobilya_HoleTemplates",
                                 "Mobilya_Connectors", "Mobilya_ProductionRules"]),
    (("View",), ["Mobilya_3DView", "Mobilya_OpenClose", "Separator", "Mobilya_XRay", "Mobilya_SmartXRay",
                 "Mobilya_SelectThrough", "Separator", "Mobilya_ShowBands", "Mobilya_CabinetSize", "Mobilya_Tape"]),
    (("Outputs",), ["Mobilya_SendToProduction", "Mobilya_CNC", "Mobilya_Packing"]),
    (("Settings",), ["Mobilya_Settings", "Mobilya_Catalogues", "Separator", "Mobilya_Language", "Mobilya_TextSize"]),
    (("Help",), ["Mobilya_Lessons", "Mobilya_Guide", "Mobilya_Shortcuts", "Separator", "Mobilya_ReportProblem",
                 "Mobilya_About"]),
]
# The toolbars, the same order, only what is pressed often: the project and its two windows; the cabinet and its
# materials; the view; the outputs; the help. One row on a usual screen.
TOOLBARS = [
    ("Freeniture", ["Mobilya_NewProject", "Mobilya_OpenProject", "Mobilya_Save", "Separator", "Mobilya_Panel",
                    "Mobilya_Cabinets"]),
    ("Design", ["Mobilya_AddCabinet", "Mobilya_Apply", "Mobilya_Duplicate", "Mobilya_Delete", "Separator",
                "Mobilya_Materials", "Mobilya_EdgeBands", "Mobilya_Stock"]),
    ("View", ["Mobilya_3DView", "Mobilya_OpenClose", "Mobilya_DrillHoles", "Separator", "Mobilya_XRay",
              "Mobilya_SmartXRay", "Mobilya_SelectThrough", "Separator", "Mobilya_ShowBands", "Mobilya_CabinetSize", "Mobilya_Tape"]),
    ("Outputs", ["Mobilya_Outputs", "Mobilya_SendToProduction"]),
    ("Help", ["Mobilya_FindCommand", "Mobilya_Settings", "Mobilya_Lessons", "Mobilya_Guide"]),
]
MENU = [name for _, names in MENUS for name in names if name != "Separator"]
TOOLBAR = [name for _, names in TOOLBARS for name in names if name != "Separator"]
# Registered, in no menu: their work is on a tab of the drawings and lists (with its options), or merged into another
# command (the product tree into "Cabinets and parts", removing the holes into "Holes in the 3D model").
UNLISTED = ("Mobilya_Tree", "Mobilya_CutList", "Mobilya_Report", "Mobilya_Drawing", "Mobilya_DrillingPlan",
            "Mobilya_HoleList", "Mobilya_Step", "Mobilya_Render", "Mobilya_RenderSettings", "Mobilya_RemoveHoles")


def experimental_refusal() -> str:
    return tr("This belongs to the experimental features (bound parts), which are hidden: ⚙ › Hidden menus shows "
              "them.")


def _shown(groups: list) -> list:
    """Menus or toolbars without the hidden experimental commands (and without a separator left at an end or
    doubled); a group left empty goes."""
    from mobilya import experimental
    if experimental.enabled():
        return groups
    result = []
    for key, names in groups:
        kept = [name for name in names if name not in experimental.FREECAD_COMMANDS]
        tidy: list[str] = []
        for name in kept:
            if name == "Separator" and (not tidy or tidy[-1] == "Separator"):
                continue
            tidy.append(name)
        while tidy and tidy[-1] == "Separator":
            tidy.pop()
        if tidy:
            result.append((key, tidy))
    return result


def shown_menus() -> list:
    """November 2026: the menus as FreeCAD builds them (the experimental features hidden unless shown)."""
    return _shown(MENUS)


def shown_toolbars() -> list:
    return _shown(TOOLBARS)


def toolbar_name(title: str) -> str:
    """A toolbar's name (its object name too): ``Freeniture`` and ``Freeniture · <kind>``."""
    return "Freeniture" if title == "Freeniture" else f"Freeniture · {tr(title)}"


OWN_BAR = ("Freeniture · ", "Mobilya")      # our toolbars, also those of before and of the other languages


def toolbar_order(saved: str, ours: list[str]) -> str:
    """FreeCAD's remembered row of toolbars ("Edit,Workbench,Freeniture,…,Break,…") with ours together in their own
    order, where the first of them stood; everything else keeps its place."""
    result, placed = [], False
    for name in (n for n in saved.split(",") if n):
        if name == "Freeniture" or name.startswith(OWN_BAR):
            if not placed:
                result += ours
                placed = True
            continue
        result.append(name)
    return ",".join(result if placed else result + ours)


def register() -> None:
    import FreeCADGui
    for command in COMMANDS:
        FreeCADGui.addCommand(command.name, command)
