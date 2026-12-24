"""The settings centre (November 2026): every setting of Freeniture in one window, opened by the ⚙ button of the
Freeniture toolbar, Settings in the menu and the settings buttons of the outputs.

Left the categories in the order a workshop meets them, right the chosen category: its title, one line on what it is
for, then one row per setting - its name, its control and one plain line on what it changes, in which unit and what
the program's value is. The search on top finds a setting by its words in English and in Turkish (with or without the
Turkish letters) and opens its category with the row lit. A category with settings that are safe to undo has
"Back to defaults" at the bottom.

It keeps nothing of its own: every value is the preference, the catalogue or the widget the program already reads (the
outputs' own choices are changed through their widgets, so both places always show the same), and every large manager
(company, materials, edge bands, stock, hardware library, production rules, hole templates, connectors, machine
profile, cutters, templates, quote history) is the window the program already has, opened with a button that says
what it holds. Small things are changed here and kept at once.
"""
import json
import unicodedata
from pathlib import Path
from typing import Any, Callable

from mobilya import units
from mobilya.domain.material_names import shown as material_label, typed as material_typed
from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.services import defaults
from mobilya.services.preferences import backup_data, preview, read_backup
from mobilya.services.setting_names import choices, labels
from mobilya.ui.fields import NoWheelCombo, NumberBox, ask
from mobilya.ui.qt import (
    QAbstractItemView, QCheckBox, QComboBox, QDesktopServices, QDialog, QFileDialog, QFrame,
    QGridLayout, QHBoxLayout, QIcon, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton,
    QScrollArea, QSize, QSizePolicy, QStackedWidget, Qt, QTimer, QUrl, QVBoxLayout, QWidget,
)

ICONS = Path(__file__).resolve().parents[2] / "resources" / "icons"
LENGTHS = {"width", "height", "depth", "panel_thickness", "back_thickness", "plinth_height", "plinth_setback",
           "front_thickness", "front_gap", "handle_spacing", "drawer_box_thickness", "drawer_slide_length", "hinge_end"}
MATERIALS = {"material", "back_material", "front_material", "worktop_material"}
LABEL_WIDTH = 190              # the names' column: every row of every page lines up on it
FLASH_MS = 2600                # how long a setting found by the search stays lit
KERF_PREFERENCE = "kerfs"      # the workshop's kerfs of new bends (the cube of bent edges keeps them too)
# The centre's own look on top of the panel's style sheet (sizes in pt, so the text size scales them too).
CENTER_STYLE = """
QLabel#pageTitle { font-size: 14pt; font-weight: 650; color: #1d4f7a; }
QLabel#settingName { font-weight: 600; color: #2f4256; padding-top: 5px; }
QLabel#sectionTitle { color: #205d90; font-weight: 650; font-size: 10pt; padding: 10px 0 3px 2px;
                      border-bottom: 1px solid #e3e8ef; }
QWidget#settingsPage { background: white; }
QScrollArea#pageScroll { border: 1px solid #d7dee8; border-radius: 6px; background: white; }
QFrame#settingRow { border: 1px solid transparent; border-radius: 6px; }
QFrame#settingRow[found="true"] { background: #fff4d6; border: 1px solid #f0c36a; }
QListWidget#categories { padding: 2px; border-radius: 6px; }
QListWidget#categories::item { padding: 7px 2px; border-radius: 4px; }
QListWidget#results::item { padding: 7px; border-bottom: 1px solid #eef1f5; }
QLabel#warning { color: #8a5300; }
QLabel#shortcutKey { font-weight: 600; color: #2f4256; background: #f2f5f9; border: 1px solid #ccd5e0;
                     border-radius: 4px; padding: 2px 7px; }
"""
TURKISH: dict[str, dict[str, str]] = {}     # the Turkish catalogue, read once: Turkish words find English settings


def fold(text: str) -> str:
    """Text as the search compares it: no case, no accents, the Turkish dotless i as an i ("Kapak boşluğu" and
    "kapak boslugu" are the same words)."""
    plain = unicodedata.normalize("NFKD", str(text).casefold().replace("ı", "i"))
    return "".join(c for c in plain if not unicodedata.combining(c))


def _both(text: str) -> str:
    """A text with its other language: the Turkish of an English text, the English of a Turkish one."""
    if not TURKISH:
        from mobilya.i18n import load_catalog
        TURKISH["tr"] = load_catalog("tr")
        TURKISH["en"] = {value: key for key, value in TURKISH["tr"].items() if value}
    return " ".join((text, TURKISH["tr"].get(text, ""), TURKISH["en"].get(text, "")))


def _breakable(path: str) -> str:
    """A folder's path that a line may break after any of its slashes (a long path never widens the page)."""
    return path.replace("\\", "\\\u200b").replace("/", "/\u200b")


def _note(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("hint")
    label.setWordWrap(True)
    return label


def _switch_language(code: str) -> None:
    """The interface in another language at once (the panel is built again around the same project); FreeCAD keeps
    the menu and toolbar texts it has shown until it is restarted."""
    from mobilya.ui import workbench
    workbench.set_language(code)
    workbench.app()._message(tr("Menu and toolbar texts change after FreeCAD is restarted."), True)


def _switch_unit(app: Any, code: str) -> None:
    """Sizes in another unit: the panel is built again in it (as the old catalogue window did on OK)."""
    app.apply_catalogue_choices(code, list(app.catalog.libraries), _systems(app))


def _systems(app: Any) -> dict[str, str]:
    return {kind: app.prefs.get(f"{kind}_system", "") or "" for kind in ("hinge", "runner")}


def _run(dialog: Any) -> Any:
    return (getattr(dialog, "exec", None) or dialog.exec_)()      # PySide2 (FreeCAD 1.0) has only exec_()


def _combo(items: Any = (), current: Any = None, length: int = 18) -> NoWheelCombo:
    """A choice that never changes under the mouse wheel while the page scrolls, as wide as ``length`` letters."""
    box = NoWheelCombo()
    box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    box.setMinimumContentsLength(length)
    for value, text in items:
        box.addItem(text, value)
    if current is not None:
        box.setCurrentIndex(max(0, box.findData(current)))
    return box


def _number(low: float, high: float, step: float = 1, decimals: int = 1, suffix: str = "") -> NumberBox:
    """A number as the panel's fields take it (typed, no arrows), as wide as its value needs."""
    box = NumberBox(low, high, step, decimals, suffix)
    box.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
    box.setMinimumWidth(120)
    return box


def setting_row(name: str, fields: Any, explain: Any = "", wide: bool = False) -> QFrame:
    """One setting: its name in the names' column, its control(s) and one plain line on what it changes under them."""
    row = QFrame()
    row.setObjectName("settingRow")
    line = QHBoxLayout(row)
    line.setContentsMargins(8, 5, 8, 5)
    line.setSpacing(14)
    label = QLabel(name)
    label.setObjectName("settingName")
    label.setWordWrap(True)
    label.setFixedWidth(LABEL_WIDTH)
    line.addWidget(label, 0, Qt.AlignmentFlag.AlignTop)
    column = QVBoxLayout()
    column.setSpacing(3)
    controls = QHBoxLayout()
    controls.setSpacing(8)
    for index, widget in enumerate(fields if isinstance(fields, (list, tuple)) else [fields]):
        controls.addWidget(widget, 1 if wide and index == 0 else 0)     # wide: the first control takes the room
    if not wide:
        controls.addStretch(1)
    column.addLayout(controls)
    hint = explain if isinstance(explain, QLabel) else _note(explain) if explain else None
    if hint is not None:
        column.addWidget(hint)
    line.addLayout(column, 1)
    row.name_label, row.hint = label, hint
    return row


class Page(QWidget):
    """A category: its title, one line on what it is for, its settings row under row, and what "Back to defaults"
    does on it (None: nothing on it is safe to put back by one button)."""

    def __init__(self, title: str, intro: str = "") -> None:
        super().__init__()
        self.setObjectName("settingsPage")
        self.reset: Callable[[], Any] | None = None
        self.reset_text = ""
        self.column = QVBoxLayout(self)
        self.column.setContentsMargins(18, 14, 18, 14)
        self.column.setSpacing(2)
        heading = QLabel(title)
        heading.setObjectName("pageTitle")
        heading.setWordWrap(True)
        self.column.addWidget(heading)
        if intro:
            line = _note(intro)
            line.setContentsMargins(0, 2, 0, 6)
            self.column.addWidget(line)

    def add(self, widget: QWidget) -> QWidget:
        self.column.addWidget(widget)
        return widget

    def section(self, title: str) -> QLabel:
        label = QLabel(title)
        label.setObjectName("sectionTitle")
        return self.add(label)

    def finish(self) -> None:
        self.column.addStretch(1)


class DefaultsEditor(QWidget):
    """The defaults of some cabinet settings, each with where its value comes from and a way back to the value above
    it. They are kept for the workshop (every new cabinet) or for the open project only; a cabinet already made never
    changes by them, unless the user applies them after seeing the preview."""

    def __init__(self, center: "SettingsCenter", sections: tuple):
        super().__init__()
        self.center, self.app = center, center.app
        self.keys = tuple(key for _, keys in sections for key in keys)
        self.editors: dict[str, QWidget] = {}
        self.sources: dict[str, QLabel] = {}
        self.rows: dict[str, QFrame] = {}
        names, options = labels(), choices()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        self.scope = _combo(length=24)
        self.scope.addItem(tr("Every new cabinet (workshop default)"), "workshop")
        if self.app.document:
            self.scope.addItem(tr("New cabinets of this project only"), "project")
        self.scope.currentIndexChanged.connect(lambda _i: self.refresh())
        layout.addWidget(setting_row(tr("Keep the changes for:"), self.scope, tr(
            "The workshop's defaults are used by every new cabinet; a project's own come before them, in that project "
            "only.")))
        for title, keys in sections:
            if title:
                label = QLabel(title)
                label.setObjectName("sectionTitle")
                layout.addWidget(label)
            for key in keys:
                layout.addWidget(self._row(key, names[key], options))
        self.warning = QLabel()
        self.warning.setObjectName("warning")
        self.warning.setWordWrap(True)
        layout.addWidget(self.warning)
        take = QPushButton(tr("Take from the form"))
        take.setToolTip(tr("The values the cabinet form shows now become these defaults"))
        take.clicked.connect(self.take_from_form)
        start = QPushButton(tr("New cabinet with the defaults"))
        start.setToolTip(tr("Fill the form for a new cabinet with the defaults"))
        start.clicked.connect(self._start)
        self.apply_button = QPushButton(tr("Apply to cabinets made…"))
        self.apply_button.setToolTip(tr("Shows what would change in the cabinets of the project first; nothing "
                                        "changes without your yes"))
        self.apply_button.clicked.connect(lambda: self.apply_to_cabinets())
        self.apply_button.setEnabled(bool(self.app.project and self.app.project.get("cabinets")))
        buttons = QWidget()
        stack = QVBoxLayout(buttons)          # one under the other: they never squeeze at a large text size
        stack.setContentsMargins(0, 0, 0, 0)
        stack.setSpacing(4)
        for button in (take, start, self.apply_button):
            stack.addWidget(button)
        layout.addWidget(setting_row(tr("Use the defaults"), buttons, tr(
            "Take them from the form, start a new cabinet with them, or give them to cabinets already made "
            "(after a preview; one Undo step).")))
        self.refresh()

    def _row(self, key: str, name_help: tuple, options: dict) -> QFrame:
        name, help_text = name_help
        if key in options:
            editor = _combo(options[key])
            editor.currentIndexChanged.connect(lambda _i, k=key: self._edited(k))
        elif key in MATERIALS:
            editor = _combo(length=16)
            editor.setEditable(True)
            editor.addItems([material_label(name) for name in self.app.catalog.material_names()])
            editor.lineEdit().editingFinished.connect(lambda k=key: self._edited(k))
            editor.activated.connect(lambda _i, k=key: self._edited(k))
        elif key in LENGTHS or not isinstance(defaults.PROGRAM[key], int):     # 800 mm is a length, not a count
            editor = _number(0, 5000, 1, 1, " mm" if key in LENGTHS else "")
            editor.valueChanged.connect(lambda _v, k=key: self._edited(k))
        else:
            editor = _number(0, 20, 1, 0)
            editor.valueChanged.connect(lambda _v, k=key: self._edited(k))
        editor.setToolTip(help_text)
        self.editors[key] = editor
        source = QLabel()
        source.setObjectName("hint")
        back = QPushButton("↺")
        back.setObjectName("link")
        back.setFixedWidth(28)
        back.setToolTip(tr("Back to the value above this one (the program's or the workshop's)"))
        back.setAccessibleName(tr("{setting}: back to the value above", setting=name))
        back.clicked.connect(lambda _=False, k=key: self.reset(k))
        self.sources[key] = source
        explain = f"{help_text} " + tr("Program value: {value}.", value=self.shown(key, defaults.PROGRAM[key]))
        row = setting_row(name, [editor, source, back], explain)
        self.rows[key] = row
        self.center.add_entry(name, explain, key.replace("_", " "), editor, row)
        return row

    @staticmethod
    def shown(key: str, value: Any) -> str:
        """A value as the form shows it: a choice by its name, a length with its unit."""
        named = dict(choices().get(key, ()))
        if key in MATERIALS:            # December 2026: a material in the interface's language
            return material_label(str(value))
        if value in named:
            return named[value]
        if key in LENGTHS:
            return f"{float(value):g} mm"
        return f"{value:g}" if isinstance(value, float) else str(value)

    # ------------------------------------------------------------------ values
    def layer(self) -> dict[str, Any]:
        return defaults.project(self.app.project) if self.scope.currentData() == "project" \
            else defaults.workshop(self.app.prefs)

    def resolved(self) -> tuple[dict[str, Any], dict[str, str]]:
        return defaults.resolve(*self.app.default_layers())

    def _value(self, key: str) -> Any:
        editor = self.editors[key]
        if isinstance(editor, QComboBox):
            if editor.isEditable():
                text = editor.currentText().strip()
                return material_typed(text) if key in MATERIALS else text
            return editor.currentData()
        return editor.value()

    def refresh(self) -> None:
        values, sources = self.resolved()
        for key, editor in self.editors.items():
            editor.blockSignals(True)
            value = values[key]
            if isinstance(editor, QComboBox) and not editor.isEditable():
                editor.setCurrentIndex(max(0, editor.findData(value)))
            elif isinstance(editor, QComboBox):
                editor.setEditText(material_label(str(value)) if key in MATERIALS else str(value))
            else:
                editor.setValue(value)
            editor.blockSignals(False)
            self.sources[key].setText(defaults.source_name(sources[key]))
        self.warning.setText("\n".join(defaults.thickness_warnings(self.app.catalog, values)))
        self.warning.setVisible(bool(self.warning.text()))

    def save(self, layer: dict[str, Any]) -> bool:
        try:
            if self.scope.currentData() == "project":
                self.app.set_project_defaults(layer)
            else:
                self.app.prefs.set(defaults.PREFERENCE, defaults.stored(layer))
        except ValueError as exc:
            self.center.show_message(str(exc), False)
            self.refresh()
            return False
        self.center.show_message(tr("Saved. Cabinets already made do not change."), True)
        self.refresh()
        return True

    def _edited(self, key: str) -> None:
        value = self._value(key)
        if value in (None, "") or value == self.resolved()[0][key]:
            return
        self.save({**self.layer(), key: value})

    def set_value(self, key: str, value: Any) -> bool:
        """Set one default as if typed (for tests and the search)."""
        return self.save({**self.layer(), key: value})

    def reset(self, key: str) -> None:
        layer = self.layer()
        if layer.pop(key, None) is not None:
            self.save(layer)

    def reset_all(self) -> bool:
        """Every setting of this editor back to the value above it, in the chosen scope (the other editors' stay)."""
        layer = self.layer()
        kept = {key: value for key, value in layer.items() if key not in self.keys}
        return kept == layer or self.save(kept)

    def take_from_form(self) -> None:
        spec = self.app._spec()
        self.save({**self.layer(), **{key: getattr(spec, key) for key in self.keys}})

    def _start(self) -> None:
        self.center.accept()
        self.app.fill_with_defaults()

    def apply_to_cabinets(self, confirm: Callable[[str], bool] | None = None) -> int:
        values, _ = self.resolved()
        found = defaults.changes(self.app.project.get("cabinets", []) if self.app.project else [], values, self.keys)
        if not found:
            self.center.show_message(tr("The cabinets of the project already have these values."), True)
            return 0
        names = labels()
        lines = [f"{model.get('label', model['name'])}: " + ", ".join(
            f"{names[k][0]} {old} → {new}" for k, old, new in diff) for model, _, diff in found]
        text = tr("These cabinets would change (one Undo step; their part exceptions stay):") + "\n\n" + \
            "\n".join(lines[:30]) + ("\n…" if len(lines) > 30 else "")
        if confirm is None:
            confirm = lambda message: QMessageBox.question(self, tr("Apply the defaults"), message) == \
                QMessageBox.StandardButton.Yes
        if not confirm(text):
            return 0
        count = self.app.apply_defaults_to_cabinets(values, list(self.keys))
        self.center.show_message(tr("{count} cabinets changed.", count=count), bool(count))
        return count


class SettingsCenter(QDialog):
    """The settings centre: categories left, the chosen one right, a search over all of them on top."""

    def __init__(self, app: Any, parent: QWidget | None = None, category: int | str = 0):
        super().__init__(parent)
        self.app = app
        # category, title, folded words, the control, its row, its line of explanation
        self.entries: list[tuple[int, str, str, Any, Any, str]] = []
        self.keys: list[str] = []
        self.page_widgets: list[Page] = []
        self.highlighted: QWidget | None = None
        self._category = 0
        self.setWindowTitle(tr("Freeniture settings"))
        self.resize(940, 660)
        self.setMinimumSize(760, 520)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 10)
        layout.setSpacing(8)
        self.search = QLineEdit()
        self.search.setObjectName("search")
        self.search.setPlaceholderText(tr("Search every setting: drawer bottom, minifix, company logo, margin…"))
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName(tr("Search the settings"))
        self.search.textChanged.connect(self._search)
        self.search.returnPressed.connect(self._first_result)
        layout.addWidget(self.search)
        body = QHBoxLayout()
        body.setSpacing(10)
        layout.addLayout(body, 1)
        self.categories = QListWidget()
        self.categories.setObjectName("categories")
        self.categories.setIconSize(QSize(18, 18))
        self.categories.setFixedWidth(232)
        self.categories.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.categories.setWordWrap(True)
        self.categories.setTextElideMode(Qt.TextElideMode.ElideNone)      # a long name wraps, never "Yeni dolap …"
        body.addWidget(self.categories)
        self.right = QStackedWidget()
        body.addWidget(self.right, 1)
        self.pages = QStackedWidget()
        self.right.addWidget(self.pages)
        found = QWidget()
        found_column = QVBoxLayout(found)
        found_column.setContentsMargins(0, 0, 0, 0)
        self.results_title = QLabel()
        self.results_title.setObjectName("pageTitle")
        self.results_title.setWordWrap(True)
        found_column.addWidget(self.results_title)
        self.results = QListWidget()
        self.results.setObjectName("results")
        self.results.setWordWrap(True)
        self.results.itemActivated.connect(self._result_chosen)
        self.results.itemClicked.connect(self._result_chosen)
        found_column.addWidget(self.results, 1)
        self.right.addWidget(found)
        self.found_page = found
        bottom = QHBoxLayout()
        self.message = QLabel()
        self.message.setWordWrap(True)
        bottom.addWidget(self.message, 1)
        self.reset_button = QPushButton(tr("Back to defaults"))
        self.reset_button.clicked.connect(lambda: self.reset_page())
        bottom.addWidget(self.reset_button)
        close = QPushButton(tr("Close"))
        close.setObjectName("primary")
        close.setDefault(True)
        close.clicked.connect(self.accept)
        bottom.addWidget(close)
        layout.addLayout(bottom)
        self._flash = QTimer(self)
        self._flash.setSingleShot(True)
        self._flash.timeout.connect(self._unlight)
        for index, (key, title, intro, icon, build) in enumerate(self._categories()):
            self._category = index
            self.keys.append(key)
            item = QListWidgetItem(QIcon(str(ICONS / f"{icon}.svg")), title)
            item.setToolTip(intro)
            self.categories.addItem(item)
            self.entries.append((index, title, fold(_both(title) + " " + _both(intro)), None, None, intro))
            page = Page(title, intro)
            build(page)
            page.finish()
            self.page_widgets.append(page)
            scroll = QScrollArea()
            scroll.setObjectName("pageScroll")
            scroll.setWidgetResizable(True)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            scroll.setWidget(page)
            self.pages.addWidget(scroll)
        self._form_steps()
        self.categories.currentRowChanged.connect(self._show_page)
        self.categories.setCurrentRow(self.index(category))
        self._show_page(self.categories.currentRow())

    def _categories(self) -> tuple:
        """(key, title, what it is for, icon, builder) in the order a workshop meets them."""
        return (
            ("company", tr("Company and quotes"), tr("Printed on quotes, labels and drawings; a quote keeps the "
                                                     "details and prices it was made with."), "report", self._company),
            ("defaults", tr("New cabinet defaults"), tr("New cabinets start with these values; a template's own values "
                                                        "come first, then the project's. A part changed on 'This "
                                                        "part' keeps its own value."), "cabinets", self._defaults),
            ("materials", tr("Materials and edge bands"), tr("One library: the materials, sheets, edge bands and "
                                                             "hardware here are the ones the cut list, the stock and "
                                                             "the quote use."), "materials", self._materials),
            ("hardware", tr("Hardware and catalogues"), tr("Hinge and runner systems (their sizes and drilling) come "
                                                           "from the hardware catalogue, never from guessed numbers."),
             "catalogue", self._hardware),
            ("joints", tr("Joints and holes"), tr("How the carcass boards are joined and drilled: the connector, the "
                                                  "hole templates and the workshop's production rules."),
             "hole_templates", self._joints),
            ("cnc", tr("CNC and machine"), tr("Your machine: its profile and cutters, the CNC files Freeniture writes "
                                              "and the panel saw's sheet plan."), "cnc", self._cnc),
            ("drawings", tr("Drawings and labels"), tr("What the drawing PDF, the part labels and the cut list file "
                                                       "contain."), "drawing", self._drawings),
            ("render", tr("Render"), tr("A photo-like image of the design is rendered by your own Blender (free, "
                                        "blender.org) in the background: its path, the light, camera and quality it "
                                        "starts with, the look of each material and whether the quote takes the last "
                                        "render."), "render", self._render),
            ("interface", tr("Interface"), tr("Language, units and text size of Freeniture, and how much of FreeCAD "
                                              "you see. The theme is FreeCAD's own (Edit › Preferences › General)."),
             "language", self._interface),
            ("shortcuts", tr("Keyboard shortcuts"), tr("What can be done without the mouse, and with it. The keys of "
                                                       "the commands are changed in FreeCAD's own Tools › Customize › "
                                                       "Keyboard; look for the command's name there."), "shortcuts", self._shortcuts),
            ("steps", tr("Cabinet form steps"), tr("Drag the steps of the cabinet form into the order you work in; "
                                                   "untick the ones you do not use. A hidden step keeps its values and "
                                                   "is found with the search above. The first step cannot be hidden; "
                                                   "this window opens with the ⚙ button of the Freeniture toolbar."),
             "step", self._steps_page),
            ("assistant", tr("Assistant connection"), tr("Off until you turn it on. It listens only on this computer, "
                                                         "with a secret key; the assistant sees the open project and "
                                                         "the selected cabinet."), "guide", self._assistant),
            ("files", tr("Files and backups"), tr("Freeniture keeps its data in {folder}: preferences, prices, stock, "
                                                  "quotes, rules and templates.",
                                                  folder=_breakable(str(self.app.settings.data_dir))), "save",
             self._files),
            ("hidden", tr("Hidden menus"), tr("Features that are not finished yet, hidden unless you show them."),
             "settings", self._hidden),
        )

    def index(self, category: int | str) -> int:
        """A category by its place or its key ("render", "interface"…); an unknown one is the first."""
        if isinstance(category, str):
            return self.keys.index(category) if category in self.keys else 0
        return int(category) if 0 <= int(category) < len(self.keys) else 0

    def open_page(self, category: int | str) -> None:
        self._clear_search()
        self.categories.setCurrentRow(self.index(category))

    def current_key(self) -> str:
        return self.keys[self.categories.currentRow()]

    def page(self, category: int | str) -> Page:
        return self.page_widgets[self.index(category)]

    def _show_page(self, row: int) -> None:
        if row < 0:
            return
        self.pages.setCurrentIndex(row)
        page = self.page_widgets[row]
        self.reset_button.setVisible(page.reset is not None)
        self.reset_button.setToolTip(page.reset_text)

    def restyle(self) -> None:
        """The panel's look and the centre's own, at the user's text size (called after the window is made and when
        the text size changes)."""
        from mobilya.ui import access
        from mobilya.ui.app import STYLE
        self.setStyleSheet(access.scaled(STYLE + CENTER_STYLE, access.text_scale(self.app)))

    # ------------------------------------------------------------------ search
    def add_entry(self, title: str, explain: str, words: str, widget: Any, row: QWidget | None) -> None:
        """A setting the search finds: its name and explanation in both languages and some more words."""
        self.entries.append((self._category, title, fold(f"{_both(title)} {_both(explain)} {words}"), widget, row,
                             explain))

    def _form_steps(self) -> None:
        """The cabinet form's steps are found too, a hidden one as well (choosing it shows it for now)."""
        _, hidden = self.app.form.layout_state()
        for section in self.app.form.sections:
            title = tr("Form step: {title}", title=section.title) + (f" ({tr('hidden')})" if section.key in hidden
                                                                    else "")
            self.entries.append((-1, title, fold(f"{_both(title)} {section.key}"), section, None, ""))

    def matches(self, text: str) -> list[tuple]:
        words = fold(text).split()
        return [entry for entry in self.entries if words and all(w in entry[2] for w in words)]

    def _search(self, text: str) -> None:
        self.results.clear()
        if not text.strip():
            self.right.setCurrentWidget(self.pages)
            self._show_page(self.categories.currentRow())
            return
        found = self.matches(text)
        for category, title, _, _, _, explain in found:
            where = self.categories.item(category).text() if category >= 0 else tr("Cabinet form")
            item = QListWidgetItem(f"{title}   ·   {where}" + (f"\n{explain}" if explain else ""))
            item.setData(Qt.ItemDataRole.UserRole, (category, title))
            item.setToolTip(explain or title)
            self.results.addItem(item)
        self.reset_button.hide()                 # it belongs to a page, not to the search
        self.results_title.setText(tr("{count} found for “{words}”", count=len(found), words=text.strip()) if found
                                   else tr("Nothing found for “{words}”: try fewer or other words.", words=text.strip()))
        self.right.setCurrentWidget(self.found_page)

    def _first_result(self) -> None:
        if self.right.currentWidget() is self.found_page and self.results.count():
            self._result_chosen(self.results.item(0))

    def _result_chosen(self, item: QListWidgetItem) -> None:
        data = item.data(Qt.ItemDataRole.UserRole)
        if data:
            self.go_to(*data)

    def _clear_search(self) -> None:
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        self.right.setCurrentWidget(self.pages)
        self._show_page(self.categories.currentRow())

    def go_to(self, category: int, title: str) -> None:
        """Open what the search found: its category with its row lit, or the step of the cabinet form."""
        entry = next((e for e in self.entries if e[0] == category and e[1] == title), None)
        if entry is None:
            return
        if category < 0:                        # a step of the cabinet form
            self.accept()
            self.app.form.reveal(entry[3].key)
            return
        self.open_page(category)
        widget, row = entry[3], entry[4]
        target = row or widget
        if target is not None:
            self.pages.currentWidget().ensureWidgetVisible(target, 0, 60)
            self._light(target)
        if widget is not None and widget.isEnabled():
            widget.setFocus(Qt.FocusReason.OtherFocusReason)

    def _light(self, row: QWidget) -> None:
        self._unlight()
        self.highlighted = row
        row.setProperty("found", True)
        row.style().unpolish(row)
        row.style().polish(row)
        self._flash.start(FLASH_MS)

    def _unlight(self) -> None:
        row, self.highlighted = self.highlighted, None
        if row is not None:
            row.setProperty("found", False)
            row.style().unpolish(row)
            row.style().polish(row)

    def show_message(self, text: str, success: bool) -> None:
        self.message.setText(text)
        self.message.setStyleSheet("color: #15803d;" if success else "color: #b91c1c;")

    # ------------------------------------------------------------------ helpers
    def _setting(self, page: Page, name: str, fields: Any, explain: Any = "", words: str = "",
                 wide: bool = False, focus: QWidget | None = None) -> QFrame:
        """A row on ``page`` the search finds by its name, its explanation and ``words``."""
        row = page.add(setting_row(name, fields, explain, wide))
        text = explain.text() if isinstance(explain, QLabel) else explain
        first = fields[0] if isinstance(fields, (list, tuple)) else fields
        self.add_entry(name, text, words, focus or first, row)
        return row

    def _opener(self, page: Page, name: str, button: str, explain: str, action: Callable[[], Any],
                words: str = "") -> QPushButton:
        """A row that opens a larger window: its name, a button saying what opens, what it holds."""
        opener = QPushButton(button)
        opener.setToolTip(explain)
        opener.clicked.connect(lambda: action())
        self._setting(page, name, opener, explain, f"{button} {words}")
        return opener

    @staticmethod
    def _check(text: str, on: Any, changed: Callable[[bool], Any]) -> QCheckBox:
        box = QCheckBox(text)
        box.setChecked(bool(on))
        box.toggled.connect(lambda value: changed(bool(value)))
        return box

    def reset_page(self, confirm: Callable[[str], bool] | None = None) -> bool:
        """"Back to defaults" of the open category, after a yes."""
        page = self.page_widgets[self.categories.currentRow()]
        if page.reset is None:
            return False
        if confirm is None:
            confirm = lambda text: ask(self, tr("Back to defaults"), text)
        if not confirm(page.reset_text):
            return False
        page.reset()
        self.show_message(tr("The settings of “{page}” are back to their defaults.",
                             page=self.categories.currentItem().text()), True)
        return True

    # ------------------------------------------------------------------ company and quotes
    def _company(self, page: Page) -> None:
        from mobilya.services.company import company_of
        from mobilya.services.labour import DEFAULT_QUOTE
        from mobilya.services.quote_history import DEFAULT_PREFIX
        company = company_of(self.app.prefs)
        quote = self.app.quote_panel
        summary = tr("Now: {name}.", name=company.name) if company.name.strip() else \
            tr("No company entered yet: quotes and documents have no company heading.")
        self._opener(page, tr("Company details"), tr("Company details, logo and quote terms…"), summary + " " + tr(
            "Name, address, phone, e-mail, web, tax details, bank and the logo printed on quotes"),
            lambda: quote.edit_workshop(), "logo firma address tax iban unvan adres vergi banka")
        page.section(tr("Quotes"))
        prefix = QLineEdit(quote.prefix)
        prefix.setMaximumWidth(120)
        prefix.editingFinished.connect(lambda: prefix.setText(quote.set_prefix(prefix.text())))
        self._setting(page, tr("Quote number prefix"), prefix, tr(
            "Up to 6 letters and digits before every quote number; the next number is {number}. Default: {prefix}.",
            number=quote.history.next_number(quote.prefix), prefix=DEFAULT_PREFIX), "teklif numara numbering")
        validity = _number(1, 365, 1, 0, tr(" days"))
        validity.setValue(int(quote.settings.quote["validity"]))
        validity.valueChanged.connect(lambda v: quote._rate_changed("validity", float(int(v))))
        self._setting(page, tr("Quote valid for"), validity, tr("Printed on every quote. Default: {days} days.",
                                                                days=f"{DEFAULT_QUOTE['validity']:g}"),
                      "validity geçerlilik süre")
        self._opener(page, tr("Quote history"), tr("Quote history…"), tr("Every quote made, as it was sent"),
                     lambda: quote.show_history(), "geçmiş history")
        page.section(tr("Prices"))
        self.rates: dict[str, NumberBox] = {}
        rates = {"overhead": (tr("Overhead"), tr("Added to the cost of materials and work: rent, power, tools. "
                                                 "Default: {value} %.", value=f"{DEFAULT_QUOTE['overhead']:g}")),
                 "margin": (tr("Profit on cost (markup)"), None),
                 "vat": (tr("VAT"), tr("Added to the net price on the quote. Default: {value} %.",
                                       value=f"{DEFAULT_QUOTE['vat']:g}"))}
        for key, (name, explain) in rates.items():
            box = _number(0, 500, 1, 1, " %")
            box.setValue(float(quote.settings.quote[key]))
            box.valueChanged.connect(lambda v, k=key: self.set_rate(k, v))
            self.rates[key] = box
            if explain is None:
                self.margin_note = _note("")
                self._show_margin()
                explain = self.margin_note
            self._setting(page, name, box, explain, "kâr marjı markup margin genel gider kdv vergi")
        currency = QLineEdit(self.app.catalog.currency)
        currency.setMaximumWidth(90)
        currency.editingFinished.connect(lambda: self._set_currency(currency.text()))
        self._setting(page, tr("Currency"), currency, tr("Shown after every price: TL, EUR, USD… Kept with the "
                                                         "prices."), "para birimi")
        save = QPushButton(tr("Save prices"))
        save.setToolTip(tr("Keep the rates and prices for the next session"))
        save.clicked.connect(lambda: self.app.save_prices())
        self._setting(page, tr("Keep the prices"), save, tr(
            "Material prices, the band prices and the hourly rates are set in the Cost tab and the catalogue; a quote "
            "already made keeps the prices it was made with."), "kaydet fiyat")

    def set_rate(self, key: str, value: float) -> None:
        self.app.quote_panel._rate_changed(key, float(value))
        self._show_margin()
        self.show_message(tr("Used by new calculations; press 'Save prices' to keep it."), True)

    def _show_margin(self) -> None:
        markup = float(self.app.quote_panel.settings.quote["margin"])
        self.margin_note.setText(tr("Profit on cost (markup) is added to the cost: cost 100 + {markup:g} % = price "
                                    "{price:g}. The margin is the profit's share of the price: {margin:.1f} % here.",
                                    markup=markup, price=100 + markup, margin=100 * markup / (100 + markup)))

    def _set_currency(self, text: str) -> None:
        text = text.strip()[:8]
        if text and text != self.app.catalog.currency:
            self.app.catalog.currency = text
            self.app._catalog_dirty = True
            self.show_message(tr("Used by new calculations; press 'Save prices' to keep it."), True)

    # ------------------------------------------------------------------ new cabinet defaults
    def _defaults(self, page: Page) -> None:
        from mobilya.domain.cabinet import Cabinet
        groups = defaults.GROUPS
        editor = DefaultsEditor(self, ((tr("Size and carcass"), groups["carcass"]), (tr("Doors"), groups["fronts"]),
                                       (tr("Drawers"), groups["drawers"])))
        self.defaults_cabinet = self.defaults_carcass = self.defaults_fronts = editor
        page.add(editor)
        page.section(tr("Bent edges"))
        self.kerf_inputs: dict[str, NumberBox] = {}
        program = Cabinet()
        saved = self.app.prefs.get(KERF_PREFERENCE, None)
        values = saved if isinstance(saved, (list, tuple)) and len(saved) == 3 else \
            (program.kerf_width, program.kerf_pitch, program.kerf_skin)
        for index, (key, name, explain, low, high, default) in enumerate((
                ("width", tr("Cutter width"), tr("The cutter's diameter or the saw blade: how wide a kerf is"), 1, 30,
                 program.kerf_width),
                ("pitch", tr("Kerf spacing"), tr("From the middle of one kerf to the middle of the next"), 2, 100,
                 program.kerf_pitch),
                ("skin", tr("Skin left"), tr("What is left of the board on its outer face under a kerf"), 0.5, 10,
                 program.kerf_skin))):
            box = _number(low, high, 0.5, 1, " mm")
            box.setValue(float(values[index]))
            box.valueChanged.connect(lambda _v: self._kerfs_changed())
            self.kerf_inputs[key] = box
            self._setting(page, name, box, explain + ". " + tr("For the first bend of a cabinet. Program value: "
                                                                "{value} mm.", value=f"{default:g}"),
                          "kerf büküm kavis bend kanal")
        page.reset = self._reset_defaults
        page.reset_text = tr("Every default of new cabinets back to the program's values (in the scope chosen at the "
                             "top) and the kerfs of new bends too? Cabinets already made do not change.")

    def _kerfs_changed(self) -> None:
        self.app.prefs.set(KERF_PREFERENCE, [float(self.kerf_inputs[k].value()) for k in ("width", "pitch", "skin")])
        self.show_message(tr("Saved. Cabinets already made do not change."), True)

    def _reset_defaults(self) -> None:
        from mobilya.domain.cabinet import Cabinet
        self.defaults_cabinet.reset_all()
        self.app.prefs.reset(KERF_PREFERENCE)
        program = Cabinet()
        for key, value in (("width", program.kerf_width), ("pitch", program.kerf_pitch), ("skin", program.kerf_skin)):
            box = self.kerf_inputs[key]
            box.blockSignals(True)
            box.setValue(value)
            box.blockSignals(False)

    # ------------------------------------------------------------------ materials and edge bands
    def _materials(self, page: Page) -> None:
        from mobilya.services.materials import material_libraries
        self._opener(page, tr("Materials"), tr("Material management…"), tr(
            "Every material and thickness of the product: change them for all cabinets at once, with what the board "
            "stock holds"), lambda: self.app.open_materials(), "malzeme kalınlık material")
        self._opener(page, tr("Edge bands"), tr("Edge bands…"), tr(
            "The workshop's bands: colour, thickness, width, price"), lambda: self.app.open_edge_bands(), "bant band")
        self._opener(page, tr("Board stock"), tr("Board stock…"), tr(
            "The stock window keeps every sheet and offcut with its code and writes every change to the history; "
            "nothing is rewritten or deleted silently."), lambda: self.app.open_stock(),
            "stok artık offcut depo movement")
        page.section(tr("Material libraries"))
        chosen = set(self.app.catalog.libraries)
        self.library_boxes: dict[str, QCheckBox] = {}
        holder = QWidget()
        column = QVBoxLayout(holder)
        column.setContentsMargins(0, 0, 0, 0)
        for library in material_libraries():
            box = QCheckBox(tr("{name} ({count} sheets)", name=tr(library.name), count=len(library.sheets)))
            box.setChecked(library.code in chosen)
            box.setToolTip(tr(library.note))
            box.toggled.connect(lambda _on: self.set_libraries(self.libraries()))
            self.library_boxes[library.code] = box
            column.addWidget(box)
        self._setting(page, tr("Countries"), holder, tr(
            "Add the board products of a country to the material lists, with the sheet sizes and thicknesses their "
            "makers give. The materials you have stay as they are; prices are always yours (Cost tab).") + " " +
            tr("Default: none."), "kütüphane library ülke country türkiye europe avrupa",
            focus=next(iter(self.library_boxes.values()), None))
        self._decors(page)

    def libraries(self) -> list[str]:
        return [code for code, box in self.library_boxes.items() if box.isChecked()]

    def set_libraries(self, codes: list[str]) -> None:
        """The material libraries of the material lists (kept at once, as the catalogue window's OK did)."""
        if list(codes) != list(self.app.catalog.libraries):
            self.app.apply_catalogue_choices(units.unit(), list(codes), _systems(self.app))
            self.show_message(tr("Material libraries: {names}", names=", ".join(codes) or tr("none")), True)

    def _decors(self, page: Page) -> None:
        """November 2026: the decor colours (December 2026: by colour only, no maker's name): the list comes with
        Freeniture, each photo from a maker's site the first time the colour is used; downloads can be turned off,
        and the photos of a board type fetched at once."""
        from mobilya.services import decors
        counts: dict[str, int] = {}
        for decor in decors.decors():
            counts[decor.type] = counts.get(decor.type, 0) + 1
        page.section(tr("Decor colours"))
        self.decor_downloads = QCheckBox(tr("Fetch them from the makers' sites"))
        self.decor_downloads.setChecked(decors.allowed(self.app.prefs))
        self.decor_downloads.toggled.connect(lambda on: self.app.prefs.set(decors.PREFERENCE, bool(on)))
        self._setting(page, tr("Decor photos"), self.decor_downloads, tr(
            "Decor colours: {count} colours in {types}. Each colour is a material in every board type it comes in "
            "(its 3D colour at once); its photo comes from a maker's site the first time it is used and is kept on "
            "this computer for the render.", count=len(decors.colours()),
            types=", ".join(f"{kind} ({count})" for kind, count in counts.items())) + " " + tr(
            "Default: asked the first time a render needs a photo."),
            "dekor desen renk resim fotoğraf indir internet decor colour photo download")
        self.decor_type = _combo([(kind, f"{kind} ({count})") for kind, count in counts.items()], length=12)
        fetch = QPushButton(tr("Fetch all its photos"))
        fetch.setToolTip(tr("For a workshop without the internet: every photo of the board type now, in the "
                            "background"))
        fetch.clicked.connect(lambda: self.fetch_type(self.decor_type.currentData()))
        self.decor_status = _note(tr("For a workshop without the internet: every photo of the board type now, in the "
                                     "background"))
        kind = QWidget()
        stack = QVBoxLayout(kind)                  # the type over its button: never wider than the page
        stack.setContentsMargins(0, 0, 0, 0)
        stack.setSpacing(4)
        stack.addWidget(self.decor_type)
        stack.addWidget(fetch)
        self._setting(page, tr("Offline photos"), kind, self.decor_status, "dekor desen renk resim toplu indir offline",
                      focus=self.decor_type)

    def fetch_type(self, kind: str, wait: bool = False) -> None:
        """Every photo of a board type's colours, four at a time in the background; the line under it counts them."""
        import threading
        from mobilya.services import decors
        chosen = list({d.key: d for d in decors.decors() if d.type == kind}.values())   # one photo once
        if not chosen:
            return
        state = {"done": 0, "count": len(chosen), "ok": None}

        def run() -> None:
            state["ok"] = decors.fetch_all(chosen, self.app.settings.data_dir,
                                           lambda done, count: state.update(done=done))

        def show() -> None:
            if state["ok"] is None:
                self.decor_status.setText(tr("Fetching {brand}: {done} / {count}", brand=kind, done=state["done"],
                                             count=state["count"]))
                return
            timer.stop()
            self.decor_status.setText(tr("{brand}: {ok} of {count} photos on this computer.", brand=kind,
                                         ok=state["ok"], count=state["count"]))

        timer = QTimer(self)
        timer.timeout.connect(show)
        worker = threading.Thread(target=run, name="freeniture-decor-type", daemon=True)
        worker.start()
        timer.start(400)
        show()
        if wait:
            worker.join()
            show()

    # ------------------------------------------------------------------ hardware and catalogues
    def _hardware(self, page: Page) -> None:
        self.system_inputs: dict[str, NoWheelCombo] = {}
        texts = {"hinge": (tr("Hinges for new cabinets"), tr("The hinge system new doors are drilled for. Default: "
                                                             "Freeniture standard (no maker).")),
                 "runner": (tr("Runners for new cabinets"), tr("The drawer runner system new drawers are made for. "
                                                               "Default: Freeniture standard (no maker)."))}
        for kind, (name, explain) in texts.items():
            box = _combo(length=30)
            box.activated.connect(lambda _i: self.set_systems())
            self.system_inputs[kind] = box
            self._setting(page, name, box, explain, "menteşe ray hinge runner blum hettich grass samet sistem", True)
        self._fill_systems()
        self._opener(page, tr("Hardware library"), tr("Open the hardware library…"), tr(
            "Hinges and drawer runners of the makers, with their article numbers and the catalogue each value comes "
            "from; import a supplier's file, export your own, or use a system for every cabinet of the project."),
            lambda: self.open_hardware_library(), "katalog donanım hardware aksesuar import export")
        page.reset = lambda: self.set_systems("", "")
        page.reset_text = tr("New cabinets back to Freeniture's standard hinges and runners? Cabinets already made keep "
                             "theirs.")

    def _fill_systems(self) -> None:
        chosen = _systems(self.app)
        for kind, box in self.system_inputs.items():
            box.blockSignals(True)
            box.clear()
            box.addItem(tr("Freeniture standard (no maker)"), "")
            for system in sorted(self.app.catalog.systems(kind), key=lambda s: (s.brand.casefold(),
                                                                                  s.title.casefold())):
                box.addItem(system.title, system.key)
            box.setCurrentIndex(max(0, box.findData(chosen[kind])))
            box.blockSignals(False)

    def set_systems(self, hinge: str | None = None, runner: str | None = None) -> None:
        """The hinge and runner systems of new cabinets (the form follows while it makes a new cabinet)."""
        values = {"hinge": self.system_inputs["hinge"].currentData() if hinge is None else hinge,
                  "runner": self.system_inputs["runner"].currentData() if runner is None else runner}
        self.app.apply_catalogue_choices(units.unit(), list(self.app.catalog.libraries),
                                         {kind: value or "" for kind, value in values.items()})
        self._fill_systems()
        self.show_message(tr("Saved. Cabinets already made do not change."), True)

    def open_hardware_library(self, run: bool = True) -> Any:
        """The hardware library window (the makers' systems and their files) over this one."""
        from mobilya.ui.app import _root
        from mobilya.ui.catalogue_dialog import CatalogueDialog
        dialog = _root(CatalogueDialog(self.app, self, only="hardware"))
        if run and _run(dialog):
            self.app.apply_catalogue_choices(units.unit(), list(self.app.catalog.libraries), dialog.defaults())
        self._fill_systems()
        return dialog

    # ------------------------------------------------------------------ joints and holes
    def _joints(self, page: Page) -> None:
        self.defaults_joints = DefaultsEditor(self, (("", defaults.GROUPS["joints"]),))
        page.add(self.defaults_joints)
        page.section(tr("Libraries and rules"))
        self._opener(page, tr("Hole templates"), tr("Hole templates…"), tr(
            "How many connectors a joint takes and how far from its ends"), lambda: self.app.open_hole_templates(),
            "delik şablon")
        self._opener(page, tr("Own connectors"), tr("Own connectors…"), tr("The workshop's own connectors"),
                     lambda: self.app.open_connectors(), "bağlantı connector")
        self._opener(page, tr("Production rules"), tr("Production rules…"), tr(
            "Rule sets by board thickness, depth and length"), lambda: self.app.open_production_rules(),
            "üretim kural rule")
        self._opener(page, tr("Selected cabinet"), tr("Joints of the selected cabinet…"),
                     tr("The joints of one cabinet"), lambda: self.app.open_joints(), "birleşim")
        page.reset = self.defaults_joints.reset_all
        page.reset_text = tr("The joints of new cabinets back to the program's values (in the scope chosen at the "
                             "top)? Cabinets already made do not change.")

    # ------------------------------------------------------------------ CNC and machine
    def _cnc(self, page: Page) -> None:
        profile = self.app.machine_profile
        name = tr("Standard") if profile.name == "Standard" else profile.name
        self._opener(page, tr("Machine profile"), tr("Machine profile…"), tr(
            "Active machine profile: {name}. The origin, axes, tools, safe heights and output formats belong to the "
            "machine profile, never to one value for every machine.", name=name),
            lambda: self.app.edit_machine_profile(), "cnc makine takım tool postprocessor origin")
        self._opener(page, tr("Cutters"), tr("Cutter Manager…"), tr(
            "Every cutter with its picture; profile cutters from a DXF"), lambda: self.app.edit_cutters(),
            "bıçak freze takım kütüphane cutter dxf profil")
        self.cnc_mirrors: dict[str, QCheckBox] = {}
        checks = getattr(self.app, "cnc_checks", {}) or {}
        if checks:
            holder = QWidget()
            grid = QGridLayout(holder)
            grid.setContentsMargins(0, 0, 0, 0)
            grid.setHorizontalSpacing(16)
            for index, (key, source) in enumerate(checks.items()):
                box = QCheckBox(source.text())
                box.setToolTip(source.toolTip())
                box.setChecked(source.isChecked())
                box.toggled.connect(lambda on, k=key: self.set_cnc_format(k, on))
                self.cnc_mirrors[key] = box
                grid.addWidget(box, index, 0)          # one under the other: they never widen the page
            self._setting(page, tr("CNC files"), holder, tr(
                "What 'CNC files' writes. Default: DXF drawings only. ⚠ Dry-run every G-code program on your machine "
                "first (in the air); the machine makers' formats are experimental."),
                "cnc gcode dxf svg mpr woodwop homag biçim format", focus=next(iter(self.cnc_mirrors.values())))
            self._cnc_enable()
        page.section(tr("Panel saw and sheet plan"))
        self.saw_inputs: dict[str, Any] = {}
        for key, label, low, high, step, explain in (
                ("kerf", tr("Saw kerf"), 0, 10, 0.5, tr("The saw blade's cut, left between parts on the sheet plan. "
                                                        "Default: 4 mm.")),
                ("trim", tr("Edge trim"), 0, 50, 1, tr("Trimmed off every sheet side before the parts are cut. "
                                                       "Default: 10 mm."))):
            box = _number(low, high, step, 1, " mm")
            box.setValue(float(getattr(self.app.catalog, key)))
            box.valueChanged.connect(lambda value, k=key: self.set_saw(k, value))
            self.saw_inputs[key] = box
            self._setting(page, label, box, explain, "testere kerf trim tıraş levha sheet")
        premill = _number(0, 3, 0.1, 1, " mm")               # December 2026: the edge bander's pre-milling
        premill.setValue(float(getattr(self.app.catalog, "premill", 0.0)))
        premill.valueChanged.connect(self.set_premill)
        self.saw_inputs["premill"] = premill
        self._setting(page, tr("Edge bander pre-milling"), premill, tr(
            "An edge bander that pre-mills takes this much off every edge before it bands it: the saw size keeps it "
            "on (finished size − band + pre-milling, for every banded edge). Default: 0 mm (only the band is taken "
            "off)."), "bant bantlama ön freze premill pre-milling kesim ölçüsü cut size")
        goal = getattr(self.app, "nest_goal", None)
        if goal is not None:
            plan = _combo([(goal.itemData(i), goal.itemText(i)) for i in range(goal.count())], goal.currentData())
            plan.currentIndexChanged.connect(lambda _i: self.set_saw("goal", plan.currentData()))
            self.saw_inputs["goal"] = plan
            self._setting(page, tr("Plan for"), plan, goal.toolTip() + " " + tr("Default: least waste."),
                          "nesting yerleşim fire waste offcut artık")
        stock = getattr(self.app, "stock_check", None)
        if stock is not None:
            mirror = self._check(stock.text(), stock.isChecked(), stock.setChecked)
            self.saw_inputs["stock"] = mirror
            self._setting(page, tr("Board stock"), mirror, stock.toolTip() + ". " + tr("Default: off."),
                          "stok stock offcut")
        page.add(_note(tr("The saw settings are kept with the prices: press Save prices (Company and quotes) or answer "
                          "Yes when Freeniture asks on closing.")))
        page.reset = self._reset_cnc
        page.reset_text = tr("The CNC files back to DXF only and the saw back to a 4 mm kerf, a 10 mm trim, no "
                             "pre-milling, the least waste and no stock? The machine profile and the cutters stay as "
                             "they are.")

    def set_cnc_format(self, key: str, on: bool) -> None:
        source = self.app.cnc_checks.get(key)
        if source is not None and source.isChecked() != on:
            source.setChecked(on)
        self._cnc_enable()

    def _cnc_enable(self) -> None:
        if "flip" in self.cnc_mirrors and "sheet" in self.cnc_mirrors:
            self.cnc_mirrors["flip"].setEnabled(self.cnc_mirrors["sheet"].isChecked())

    def set_saw(self, key: str, value: Any) -> None:
        """The outputs' own saw boxes take the value: the sheet plan and the catalogue follow them."""
        target = {"kerf": "kerf_input", "trim": "trim_input", "goal": "nest_goal"}.get(key)
        widget = getattr(self.app, target, None) if target else None
        if isinstance(widget, QComboBox):
            widget.setCurrentIndex(max(0, widget.findData(value)))
        elif widget is not None:
            widget.setValue(float(value))
        self.show_message(tr("Used by new calculations; press 'Save prices' to keep it."), True)

    def set_premill(self, value: float) -> None:
        """December 2026: the edge bander's pre-milling, kept with the saw settings (the catalogue)."""
        from dataclasses import replace
        from mobilya.services import cutlist
        if abs(float(value) - float(getattr(self.app.catalog, "premill", 0.0))) < 1e-9:
            return
        self.app.catalog = replace(self.app.catalog, premill=float(value))
        cutlist.set_premill(value)
        self.app._catalog_dirty = True
        QTimer.singleShot(0, self.app._refresh_analysis)
        self.show_message(tr("Used by new calculations; press 'Save prices' to keep it."), True)

    def _reset_cnc(self) -> None:
        for key, box in self.cnc_mirrors.items():
            box.setChecked(key == "dxf")
        for key, value in (("kerf", 4.0), ("trim", 10.0), ("premill", 0.0)):
            self.saw_inputs[key].setValue(value)
        if "goal" in self.saw_inputs:
            self.saw_inputs["goal"].setCurrentIndex(max(0, self.saw_inputs["goal"].findData("waste")))
        if "stock" in self.saw_inputs:
            self.saw_inputs["stock"].setChecked(False)

    # ------------------------------------------------------------------ drawings and labels
    def _drawings(self, page: Page) -> None:
        self.drawing_mirrors: dict[str, QCheckBox] = {}
        page.section(tr("Drawing PDF"))
        for key, name, words in (("drawing_inside", tr("3D view without fronts"), "iç görünüm inside"),
                                 ("drawing_parts", tr("Part sheets"), "parça sayfası part sheet barkod qr")):
            source = getattr(self.app, key, None)
            if source is None:
                continue
            box = self._check(source.text(), source.isChecked(), source.setChecked)
            self.drawing_mirrors[key] = box
            self._setting(page, name, box, source.toolTip() + ". " + tr("Default: on."), f"çizim drawing pdf {words}")
        page.section(tr("Labels"))
        production = getattr(self.app, "production", None)
        layout = getattr(production, "label_layout", None)
        if layout is not None:
            self.label_size = _combo([(layout.itemData(i), layout.itemText(i)) for i in range(layout.count())],
                                     layout.currentData(), 24)
            self.label_size.currentIndexChanged.connect(
                lambda _i: layout.setCurrentIndex(max(0, layout.findData(self.label_size.currentData()))))
            self._setting(page, tr("Label size"), self.label_size, tr(
                "The label sheet the labels PDF is printed on. A custom A4 sheet's sizes are set in the Labels tab. "
                "Default: {layout}.", layout=layout.itemText(max(0, layout.findData(self._default_layout())))),
                "etiket label sheet a4", True)
        if production is not None:
            self._opener(page, tr("Label design"), tr("Label design…"),
                         tr("What the part labels show and how big they are"),
                         lambda: production.edit_label_design(), "etiket label tasarım")
        page.section(tr("Cut list"))
        profile = getattr(self.app, "csv_profile", None)
        if profile is not None:
            self.csv_profile = _combo([(profile.itemData(i), profile.itemText(i)) for i in range(profile.count())],
                                      profile.currentData(), 24)
            self.csv_profile.currentIndexChanged.connect(
                lambda _i: profile.setCurrentIndex(max(0, profile.findData(self.csv_profile.currentData()))))
            self._setting(page, tr("CSV format"), self.csv_profile, tr(
                "The columns and separators of the cut list file, for your saw or optimiser program. Default: "
                "{format}.", format=profile.itemText(max(0, profile.findData("generic")))),
                "kesim listesi cut list csv optimizer", True)
        if hasattr(self.app, "choose_cut_columns"):
            self._opener(page, tr("Own columns"), tr("Columns…"),
                         tr("Choose which columns the cut list file has and in which order"),
                         lambda: self.app.choose_cut_columns(), "sütun column")
        page.reset = self._reset_drawings
        page.reset_text = tr("The drawing PDF, the label size and the cut list format back to their defaults? The label "
                             "design and your own columns stay.")

    @staticmethod
    def _default_layout() -> str:
        from mobilya.services.labels import DEFAULT_LAYOUT
        return DEFAULT_LAYOUT

    def _reset_drawings(self) -> None:
        for box in self.drawing_mirrors.values():
            box.setChecked(True)
        if hasattr(self, "label_size"):
            self.label_size.setCurrentIndex(max(0, self.label_size.findData(self._default_layout())))
        if hasattr(self, "csv_profile"):
            self.csv_profile.setCurrentIndex(max(0, self.csv_profile.findData("generic")))

    # ------------------------------------------------------------------ render
    def _render(self, page: Page) -> None:
        from mobilya.domain import render as model
        from mobilya.ui.render_panel import DEVICE_WORDS
        prefs = self.app.prefs
        self.blender = QLineEdit(prefs.get("render_blender", ""))
        self.blender.setPlaceholderText(tr("Found by itself (Program Files, Downloads, Desktop…)"))
        self.blender.editingFinished.connect(lambda: self.set_blender(self.blender.text()))
        browse = QPushButton(tr("Browse…"))
        browse.clicked.connect(self._browse_blender)
        self.blender_found = _note("")
        self._setting(page, tr("Blender"), [self.blender, browse], self.blender_found, "blender yol path exe", True)
        self._show_blender()
        self.render_inputs: dict[str, QComboBox] = {}
        for key, name, words, default, explain in (
                ("light", tr("Light"), model.LIGHT_WORDS, "studio", tr("The light a render starts with.")),
                ("camera", tr("Camera"), model.CAMERA_WORDS, "three_quarter", tr("Where a render looks from.")),
                ("quality", tr("Quality"), model.QUALITY_WORDS, "normal", tr("Better quality takes longer.")),
                ("device", tr("Render on"), DEVICE_WORDS, "auto", tr("A graphics card that fails gives way to the "
                                                                     "processor by itself."))):
            box = _combo([(value, tr(text)) for value, text in words.items()], prefs.get(f"render_{key}", default), 30)
            box.currentIndexChanged.connect(lambda _i, k=key, b=box: self.set_render(k, b.currentData()))
            self.render_inputs[key] = box
            self._setting(page, name, box, explain + " " + tr("Default: {value}.", value=tr(words[default])),
                          "render görsel ışık kamera kalite")
        self.render_checks = {
            "in_quote": self._check(tr("Put the last render on the quote"),
                                    prefs.get("render_in_quote", True), lambda on: self.set_render("in_quote", on)),
            "blend": self._check(tr("Keep a .blend beside each image"),
                                 prefs.get("render_blend", False), lambda on: self.set_render("blend", on))}
        self._setting(page, tr("On the quote"), self.render_checks["in_quote"], tr(
            "The quote shows the project's last render as its picture. Default: on."),
                      "teklif resim quote picture")
        self._setting(page, tr("Blender file"), self.render_checks["blend"], tr(
            "A Blender file (.blend) beside each image, to work on it in Blender. Default: off."), "blend dosya")
        self._opener(page, tr("Material looks"), tr("The look of each material…"), tr(
            "Automatic: the material library's decor photo or colour, else a guess from the name. Choose a look only "
            "to override it for the render."), lambda: self.open_material_looks(), "malzeme görünüm look ceviz lake")
        page.reset = self._reset_render
        page.reset_text = tr("The light, camera, quality, the quote's picture and the Blender file back to their "
                             "defaults? Blender's path and the material looks stay.")

    def set_render(self, key: str, value: Any) -> None:
        self.app.prefs.set(f"render_{key}", value)
        render = getattr(self.app, "render", None)
        if render is not None and hasattr(render, "follow_settings"):
            render.follow_settings()

    def set_blender(self, path: str) -> None:
        self.app.prefs.set("render_blender", path.strip())
        self._show_blender()

    def _show_blender(self) -> None:
        from mobilya.services import render as service
        blender = service.find_blender(self.blender.text().strip())
        problem = service.check_blender(blender)
        if problem:
            self.blender_found.setText("⚠ " + problem)
            return
        found = service.version(blender)
        self.blender_found.setText(tr("Blender {version}: {path}", version=f"{found[0]}.{found[1]}", path=blender))

    def _browse_blender(self) -> None:
        name = "blender.exe" if Path("C:/").exists() else "blender"
        path, _ = QFileDialog.getOpenFileName(self, tr("Choose Blender"), self.blender.text() or str(Path.home()),
                                              f"Blender ({name});;" + tr("All files") + " (*)")
        if path:
            self.blender.setText(path)
            self.set_blender(path)

    def open_material_looks(self, run: bool = True) -> Any:
        from mobilya.ui.app import _root
        from mobilya.ui.render_panel import MaterialLooks
        dialog = _root(MaterialLooks(self.app, self))
        if run and _run(dialog):
            dialog.store()
        return dialog

    def _reset_render(self) -> None:
        for key, value in (("light", "studio"), ("camera", "three_quarter"), ("quality", "normal"),
                           ("device", "auto")):
            self.render_inputs[key].setCurrentIndex(max(0, self.render_inputs[key].findData(value)))
        self.render_checks["in_quote"].setChecked(True)
        self.render_checks["blend"].setChecked(False)

    # ------------------------------------------------------------------ interface
    def _interface(self, page: Page) -> None:
        import mobilya.i18n as i18n
        from mobilya.ui import access
        from mobilya.ui.commands import language_choices
        from mobilya.ui.overview import PREFERENCE
        self.language = _combo(language_choices(), i18n.language())
        self.language.activated.connect(lambda _: self.choose_language(self.language.currentData()))
        self._setting(page, tr("Interface language"), self.language, tr(
            "Freeniture's panel and windows change at once; the menu and toolbar texts after FreeCAD is restarted. "
            "Default: FreeCAD's language."), "language dil english ingilizce türkçe turkish")
        self.unit_choice = _combo([(code, units.unit_name(code)) for code in units.UNITS], units.unit(), 24)
        self.unit_choice.activated.connect(lambda _: self.choose_unit(self.unit_choice.currentData()))
        self._setting(page, tr("Units"), self.unit_choice, tr(
            "Sizes of cabinets and parts are shown and typed in this unit; board thicknesses, holes, the model and "
            "the CNC files stay in millimetres. Default: millimetres."), "birim inç inch mm ölçü unit")
        self.text_size = _combo([(scale, f"{scale * 100:.0f} %") for scale in access.SCALES], None, 8)
        scale = access.text_scale(self.app)
        self.text_size.setCurrentIndex(min(range(len(access.SCALES)), key=lambda i: abs(access.SCALES[i] - scale)))
        self.text_size.currentIndexChanged.connect(lambda _i: self.set_text_size(self.text_size.currentData()))
        self._setting(page, tr("Text size"), self.text_size, tr(
            "The size of Freeniture's text: the panel, the outputs and this window. Default: 100 %."),
            "yazı boyu büyük font text size")
        self.modern = self._check(tr("New panel (trial)"), self.app.prefs.get(PREFERENCE, False),
                                  self.app.set_modern_panel)
        self._setting(page, tr("New panel"), self.modern, tr(
            "The cabinet at a glance, a drawing to click and a search for the settings.") + " " + tr(
            "Off, the panel is as it was; every step and button stays where it is either way.") + " " +
            tr("Default: off."),
                      "yeni panel modern genel bakış arama overview")
        self.marks = self._check(tr("Outline them in 3D"), self.app.marks_on,
                                 self.app.set_marks)
        self._setting(page, tr("Exception marks"), self.marks, tr(
            "A part made differently from the rule gets an outline in the 3D view. Default: on."),
            "x-ray seçim işaret istisna")
        page.reset = self._reset_interface
        page.reset_text = tr("Text size 100 %, the old panel and the exception marks on? The language and the unit "
                             "stay.")

    def set_text_size(self, scale: float) -> None:
        from mobilya.ui import access
        access.apply_text_scale(self.app, float(scale))
        self.restyle()

    def choose_language(self, code: str) -> None:
        """Another language: this window closes and the panel is built again in it (it cannot be built again under
        an open window of its own)."""
        import mobilya.i18n as i18n
        if not code or code == i18n.language():
            return
        self.accept()
        QTimer.singleShot(0, lambda: _switch_language(code))

    def choose_unit(self, code: str) -> None:
        """Another unit: as a language, the panel is built again in it after this window closes."""
        if not code or code == units.unit():
            return
        self.accept()
        app = self.app
        QTimer.singleShot(0, lambda: _switch_unit(app, code))

    def _reset_interface(self) -> None:
        self.text_size.setCurrentIndex(0)
        self.modern.setChecked(False)
        self.marks.setChecked(True)

    # ------------------------------------------------------------------ keyboard shortcuts
    def _shortcuts(self, page: Page) -> None:
        """December 2026: every key and mouse shortcut, by where it works."""
        from mobilya.ui import shortcuts
        for where, keys in shortcuts.groups():
            page.section(where)
            for what, key in keys:
                row = QFrame()
                row.setObjectName("settingRow")
                line = QHBoxLayout(row)
                line.setContentsMargins(6, 2, 6, 2)
                label = QLabel(key)
                label.setObjectName("shortcutKey")
                label.setAccessibleName(f"{what}: {key}")
                holder = QWidget()
                holder.setFixedWidth(LABEL_WIDTH)
                cell = QHBoxLayout(holder)
                cell.setContentsMargins(0, 0, 0, 0)
                cell.addWidget(label)
                cell.addStretch()
                line.addWidget(holder)
                text = QLabel(what)
                text.setWordWrap(True)
                line.addWidget(text, 1)
                row.name_label, row.hint = label, text          # as every row of the settings
                page.add(row)
                self.add_entry(f"{what} ({key})", where, "kısayol tuş klavye fare shortcut key keyboard mouse", row, row)

    # ------------------------------------------------------------------ cabinet form steps
    def _steps_page(self, page: Page) -> None:
        self.steps = QListWidget()
        self.steps.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.steps.setMinimumHeight(260)
        self._fill_steps()
        self.steps.model().rowsMoved.connect(lambda *_: self._steps_changed())
        self.steps.itemChanged.connect(lambda *_: self._steps_changed())
        up = QPushButton(tr("Up"))
        up.clicked.connect(lambda: self.move_step(-1))
        down = QPushButton(tr("Down"))
        down.clicked.connect(lambda: self.move_step(1))
        moves = QWidget()
        column = QVBoxLayout(moves)
        column.setContentsMargins(0, 0, 0, 0)
        column.addWidget(up)
        column.addWidget(down)
        column.addStretch(1)
        self._setting(page, tr("Order of the form steps"), [self.steps, moves], tr(
            "Ticked steps are shown, in this order, for every new project. Default: every step, in the program's "
            "order."), "menu menü order sıra hide gizle başlık adım step", True)
        self.suggestion = _combo(length=14)
        for title, order in self.suggestions():
            self.suggestion.addItem(title, order)
        use = QPushButton(tr("Use this order"))
        use.clicked.connect(lambda: self.set_layout(self.suggestion.currentData(), self.app.form.layout_state()[1]))
        self._setting(page, tr("Suggested orders"), [self.suggestion, use], tr(
            "A ready order for a kind of work; the steps change only when you press the button."), "öneri sıra order",
            True)
        page.reset = lambda: self.set_layout([], [])
        page.reset_text = tr("Every step shown, in the program's order")

    @staticmethod
    def suggestions() -> list[tuple[str, list[str]]]:
        return [(tr("Drawer units: drawers first"), ["type", "size", "drawers", "inside", "doors"]),
                (tr("Wall cabinets: doors first"), ["type", "size", "doors", "inside"]),
                (tr("Open shelving: inside and materials first"), ["type", "size", "inside", "materials", "back"])]

    def _fill_steps(self) -> None:
        order, hidden = self.app.form.layout_state()
        titles = {s.key: s.title for s in self.app.form.sections}
        self.steps.blockSignals(True)
        self.steps.clear()
        from mobilya.ui.cabinet_form import MERGED_STEPS
        for key in order:
            if key in MERGED_STEPS:             # November 2026: the drawers are on the doors' step
                continue
            item = QListWidgetItem(titles[key])
            item.setData(Qt.ItemDataRole.UserRole, key)
            flags = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsDragEnabled
            item.setFlags(flags if key == "type" else flags | Qt.ItemFlag.ItemIsUserCheckable)   # always shown
            item.setCheckState(Qt.CheckState.Unchecked if key in hidden else Qt.CheckState.Checked)
            self.steps.addItem(item)
        self.steps.blockSignals(False)

    def _steps_changed(self) -> None:
        order, hidden = [], []
        for row in range(self.steps.count()):
            item = self.steps.item(row)
            order.append(item.data(Qt.ItemDataRole.UserRole))
            if item.checkState() == Qt.CheckState.Unchecked:
                hidden.append(order[-1])
        self.app.set_form_layout(order, hidden)
        self.show_message(tr("The form's steps are in this order now; kept for the next time."), True)

    def move_step(self, direction: int) -> None:
        row = self.steps.currentRow()
        target = row + direction
        if row < 0 or not 0 <= target < self.steps.count():
            return
        item = self.steps.takeItem(row)
        self.steps.insertItem(target, item)
        self.steps.setCurrentRow(target)
        self._steps_changed()

    def set_layout(self, order: list, hidden: list) -> None:
        self.app.set_form_layout(list(order), list(hidden))
        self._fill_steps()
        self.show_message(tr("The form's steps are in this order now; kept for the next time."), True)

    # ------------------------------------------------------------------ assistant connection
    def _assistant(self, page: Page) -> None:
        """The assistant connection: an assistant (e.g. Claude Desktop, spoken to) drives this window."""
        from mobilya.ui import agent_bridge
        chosen = agent_bridge.settings(self.app.prefs)
        self.bridge_on = QCheckBox(tr("Let an assistant use Freeniture"))
        self.bridge_model = QCheckBox(tr("It may change the model"))
        self.bridge_export = QCheckBox(tr("It may save and export files"))
        for box, key in ((self.bridge_on, "enabled"), (self.bridge_model, "model"), (self.bridge_export, "export")):
            box.setChecked(chosen[key])
            box.toggled.connect(lambda _on: self.set_bridge())
        self.bridge_status = _note("")
        self._setting(page, tr("Assistant"), self.bridge_on, self.bridge_status,
                      "ajan asistan yapay zeka ses sesli mcp claude voice")
        self._setting(page, tr("Model changes"), self.bridge_model, tr("Every change is one Undo step.") + " " +
                      tr("Default: on."), "ajan model değişiklik")
        self._setting(page, tr("Files"), self.bridge_export, tr("Default: off."), "ajan dosya kaydet export")
        self.mcp_text = QLineEdit()
        self.mcp_text.setReadOnly(True)
        copy = QPushButton(tr("Copy the MCP settings"))
        copy.clicked.connect(self.copy_mcp)
        self._setting(page, tr("MCP settings"), [self.mcp_text, copy], tr(
            "For claude_desktop_config.json (Claude Desktop › Settings › Developer › Edit Config)"), "mcp claude json",
            True)
        self._show_bridge()

    def set_bridge(self, confirm: Callable[[str], bool] | None = None) -> None:
        """Kept at once; turning the connection on, or letting it do more, is asked first (December 2026)."""
        from mobilya.ui import agent_bridge
        before = agent_bridge.settings(self.app.prefs)
        boxes = {"enabled": self.bridge_on, "model": self.bridge_model, "export": self.bridge_export}
        more = [key for key, box in boxes.items() if box.isChecked() and not (before["enabled"] and before[key])]
        if self.bridge_on.isChecked() and more:
            confirm = confirm or (lambda text: ask(self, tr("Assistant connection"), text, danger=True))
            if not confirm(agent_bridge.warning() + "\n\n" + tr("Allow this?")):
                for key, box in boxes.items():              # as it was: nothing starts
                    box.blockSignals(True)
                    box.setChecked(before[key])
                    box.blockSignals(False)
                self._show_bridge()
                return
        self.bridge_model.setEnabled(self.bridge_on.isChecked())
        self.bridge_export.setEnabled(self.bridge_on.isChecked())
        self.app.set_agent_bridge(self.bridge_on.isChecked(), self.bridge_model.isChecked(),
                                  self.bridge_export.isChecked())
        self._show_bridge()

    def _show_bridge(self) -> None:
        from mobilya.ui import agent_bridge
        bridge = agent_bridge.current()
        self.bridge_model.setEnabled(self.bridge_on.isChecked())
        self.bridge_export.setEnabled(self.bridge_on.isChecked())
        self.bridge_status.setText((tr("Running on port {port}; an assistant can connect now.", port=bridge.port)
                                    if bridge else tr("Not running.")) + " " + tr("Default: off."))
        self.mcp_text.setText(json.dumps(self.app.mcp_config(), ensure_ascii=False))
        self.mcp_text.setCursorPosition(0)

    def copy_mcp(self) -> None:
        from mobilya.ui.qt import QApplication
        QApplication.clipboard().setText(json.dumps(self.app.mcp_config(), ensure_ascii=False, indent=2))
        self.show_message(tr("Copied. Paste it into claude_desktop_config.json and restart Claude Desktop."), True)

    # ------------------------------------------------------------------ files and backups
    def _files(self, page: Page) -> None:
        data = str(self.app.settings.data_dir)
        output = str(self.app.settings.output_dir)
        self._opener(page, tr("Data folder"), tr("Open the data folder"), _breakable(data),
                     lambda: self._open_folder(data),
                     "klasör folder veri data appdata")
        self._opener(page, tr("Output folder"), tr("Open the output folder"), tr(
            "Drawings, lists and CNC files are saved here unless you choose another place: {folder}",
            folder=_breakable(output)),
            lambda: self._open_folder(output), "çıktı klasör output folder")
        self._opener(page, tr("Own templates"), tr("Own templates…"), tr(
            "Saved cabinets, canvases and bound parts: use, export, delete"),
            lambda: self.app.own_templates.open_manage(), "şablon tuval bağlı parça template")
        page.section(tr("Settings backup"))
        self._opener(page, tr("Back up"), tr("Back up the settings…"), tr("Every preference in one file"),
                     lambda: self._export(), "yedek backup dışa aktar export")
        self._opener(page, tr("Restore"), tr("Restore settings…"), tr("Shows what changes before anything changes"),
                     lambda: self._import(), "geri yükle import içe aktar")

    @staticmethod
    def _open_folder(folder: str) -> None:
        Path(folder).mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    # ------------------------------------------------------------------ hidden menus
    def _hidden(self, page: Page) -> None:
        """November 2026: the experimental features, hidden unless the user shows them."""
        from mobilya import experimental
        warning = QLabel(tr("⚠ These features are completely experimental. They are planned for later versions of "
                            "Freeniture and are not finished: menus, results and files may still change, and they "
                            "are not meant for production yet."))
        warning.setObjectName("warning")
        warning.setWordWrap(True)
        page.add(warning)
        self.experimental = QCheckBox(tr("Show the experimental features"))
        self.experimental.setChecked(experimental.enabled())
        self.experimental.toggled.connect(self.show_experimental)
        self._setting(page, tr("Experimental features"), self.experimental, tr(
            "Bound parts.") + " " + tr(
            "Shown, they come back in the panel (Furniture type), in the lessons and for the assistant. A project that "
            "already holds such pieces opens and keeps them either way.") + " " + tr("Default: off."),
            "gizli deneysel experimental bağlı bound hidden menü")
        page.reset = lambda: self.experimental.setChecked(False)
        page.reset_text = tr("Hide the experimental features again? Projects that hold such pieces keep them.")

    def show_experimental(self, on: bool) -> None:
        from mobilya import experimental
        experimental.set_enabled(on)
        self.app.types.apply_experimental()
        self.show_message(tr("Experimental features shown.") if on else tr("Experimental features hidden."), True)

    # ------------------------------------------------------------------ backup
    def export_settings(self, path: Path) -> Path:
        path = Path(path)
        path.write_text(json.dumps(backup_data(self.app.prefs), ensure_ascii=False, indent=1), encoding="utf-8")
        self.show_message(tr("Settings saved: {path}", path=path), True)
        return path

    def import_settings(self, path: Path, confirm: Callable[[list], bool] | None = None) -> int:
        """Restore a backup after the user saw what changes; the old file is kept as preferences.json.bak."""
        try:
            data = read_backup(Path(path))
        except FurnitureError as exc:
            self.show_message(str(exc), False)
            return 0
        keys = preview(self.app.prefs, data)
        if not keys:
            self.show_message(tr("The settings are already like this."), True)
            return 0
        if confirm is None:
            confirm = lambda changed: QMessageBox.question(self, tr("Restore settings"), tr(
                "These settings would change: {keys}. The current ones are kept as preferences.json.bak.",
                keys=", ".join(changed))) == QMessageBox.StandardButton.Yes
        if not confirm(keys):
            return 0
        try:
            self.app.prefs.restore({k: data[k] for k in keys})
        except OSError:
            self.show_message(tr("The settings could not be written."), False)
            return 0
        self.app._apply_form_layout()
        self._fill_steps()
        self.show_message(tr("{count} settings restored; some take effect when Freeniture opens again.",
                             count=len(keys)), True)
        return len(keys)

    def _export(self) -> None:
        name, _ = QFileDialog.getSaveFileName(self, tr("Back up the settings"),
                                              str(self.app.settings.output_dir / "freeniture-settings.json"),
                                              "JSON (*.json)")
        if name:
            self.export_settings(Path(name))

    def _import(self) -> None:
        name, _ = QFileDialog.getOpenFileName(self, tr("Restore settings"), str(self.app.settings.output_dir),
                                              "JSON (*.json)")
        if name:
            self.import_settings(Path(name))
