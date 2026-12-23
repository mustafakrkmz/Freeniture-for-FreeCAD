"""Find a command (November 2026): every command, output and setting by a word or two (Ctrl+Shift+P).

Somebody new to Freeniture knows what they want ("etiket", "cnc", "kapak boşluğu"), not where it is. The search window
lists what matches with what it does and where it lives; Enter or a click runs a command or opens the place: a tab of
the drawings and lists, a page of the settings centre (its own search, ``SettingsCenter.entries``) or a setting of the
cabinet form (the overview's search, ``MobilyaApp.form_fields``). Words are matched in the interface language and in
English, without minding Turkish letters (ç/c, ğ/g, ı/i, ö/o, ş/s, ü/u) or capitals.
"""
from dataclasses import dataclass
import logging
import unicodedata
from typing import Any, Callable

from mobilya.i18n import tr
from mobilya.ui.qt import (
    QDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, Qt, QVBoxLayout, QWidget,
)

LOG = logging.getLogger("mobilya")
MAX_RESULTS = 40


def fold(text: str) -> str:
    """Lower case without accents: "Çekmece İç" → "cekmece ic"."""
    text = text.replace("ı", "i").replace("İ", "i").casefold()
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


@dataclass
class Entry:
    title: str              # what is shown, in the interface language
    text: str               # what it does
    where: str              # where it lives: "Menu › Outputs", "Drawings and lists › Cut list", "Settings › …"
    run: Callable[[], Any]
    words: str = ""         # more words to find it by (the English texts, ids)

    def haystack(self) -> tuple[str, str]:
        return fold(self.title), fold(" ".join((self.text, self.where, self.words)))


def score(entry: Entry, query: str) -> int:
    """0: not found; more for words in the title, at a word's start, the whole query in the title."""
    words = fold(query).split()
    if not words:
        return 0
    title, rest = entry.haystack()
    total = 0
    for word in words:
        if word in title:
            total += 4 + (3 if title.startswith(word) or f" {word}" in title else 0)
        elif word in rest:
            total += 1
        else:
            return 0
    return total + (6 if fold(query.strip()) in title else 0)


def search(entries: list[Entry], query: str) -> list[Entry]:
    found = [(score(entry, query), index, entry) for index, entry in enumerate(entries)]
    return [entry for value, _, entry in sorted((f for f in found if f[0]), key=lambda f: (-f[0], f[1]))][:MAX_RESULTS]


# ------------------------------------------------------------------------------------------------ the entries
def _menu_paths() -> dict[str, str]:
    from mobilya.ui import commands
    where = {}
    for path, names in commands.shown_menus():
        place = " › ".join([tr("Menu"), "Freeniture"] + [tr(word) for word in path])
        for name in names:
            where.setdefault(name, place)
    for title, names in commands.shown_toolbars():
        for name in names:
            where.setdefault(name, tr("Toolbar"))
    return where


def run_command(name: str) -> None:
    """Run a Freeniture command as its toolbar button does (an on/off one is switched)."""
    from mobilya.ui import commands
    try:
        import FreeCADGui
        actions = FreeCADGui.Command.get(name).getAction()
        if actions:
            actions[0].trigger()
            return
        FreeCADGui.runCommand(name)
        return
    except ImportError:
        pass
    command = next(c for c in commands.COMMANDS if c.name == name)
    if command.checkable:
        command.Activated(True)
    else:
        command.Activated()


def command_entries(run: Callable[[str], Any] = run_command) -> list[Entry]:
    from mobilya import experimental
    from mobilya.ui import commands
    where = _menu_paths()
    entries = []
    for command in commands.COMMANDS:
        if command.name == "Mobilya_FindCommand":
            continue
        if not experimental.enabled() and command.name in experimental.FREECAD_COMMANDS:
            continue
        place = where.get(command.name, tr("Command (not in the menu)"))
        if command.accel:
            place += f" · {command.accel}"
        entries.append(Entry(tr(command.text), tr(command.tip), place, lambda n=command.name: run(n),
                             f"{command.text} {command.tip} {command.name}"))
    return entries


def output_entries(app: Any) -> list[Entry]:
    """Every tab of the drawings and lists, and the exports that sit on a tab without a command of their own."""
    entries = []
    tabs = app.tabs
    outputs = tr("Drawings and lists")
    for index in range(tabs.count()):
        widget = tabs.widget(index)
        title = tabs.tabText(index).replace("&", "")
        entries.append(Entry(tr("Open the tab: {name}", name=title), tr("A tab of the drawings and lists"),
                             f"{outputs} › {title}", lambda w=widget: app.show_output_tab(w), "tab sekme"))
    production = getattr(app, "production", None)
    if production is not None:
        entries += [
            Entry(tr("Labels PDF"), tr("A label per part: ID, size, edge bands and barcode"),
                  f"{outputs} › {tr('Production')}", lambda: _on_tab(app, production.tab, production.export_labels),
                  "labels etiket"),
            Entry(tr("Edge-banding list CSV"), tr("Which edges get a band and how many metres of each"),
                  f"{outputs} › {tr('Production')}",
                  lambda: _on_tab(app, production.tab, production.export_banding), "edge band bant"),
            Entry(tr("Export project JSON"), tr("Every cabinet and part with its values, for other programs"),
                  f"{outputs} › {tr('Production')}", lambda: _on_tab(app, production.tab, production.export_json),
                  "json data"),
        ]
    entries += [
        Entry(tr("Sheet plan PDF"), tr("How the parts lie on the sheets for the saw, a page per sheet"),
              f"{outputs} › {tr('Sheet plan')}", lambda: _on_tab(app, app.sheet_tab, app.export_sheet_plan),
              "sheet plan nesting levha"),
        Entry(tr("DXF per sheet…"), tr("One DXF drawing per sheet with every part in its place (outlines, holes, "
                                       "grooves), for your own CAM program, in a new folder"),
              f"{outputs} › {tr('Sheet plan')}", lambda: _on_tab(app, app.sheet_tab, app.export_sheet_drawings),
              "dxf cam nesting sheet levha plaka"),
        Entry(tr("Sheet programs and sheet pages…"), tr("For a CNC router that cuts the parts out of the sheets: an "
                                                        "NC program per sheet and sheets.pdf for the operator"),
              f"{outputs} › {tr('Sheet plan')}", lambda: _on_tab(app, app.sheet_tab, app.export_sheet_programs),
              "cnc nc nesting sheet program operator levha"),
        Entry(tr("Machine profile…"), tr("Origin corner, units, layer names, controller, tools, feeds and safety "
                                         "heights of your machine"), f"{outputs} › {tr('Holes')}",
              app.edit_machine_profile, "machine cnc router makine"),
    ]
    return entries


def _on_tab(app: Any, tab: QWidget, action: Callable[[], Any]) -> None:
    app.show_output_tab(tab)
    action()


def form_entries(app: Any) -> list[Entry]:
    """The settings of the cabinet form (the overview's search): the step opens at that setting."""
    entries = []
    try:
        found = app.form_fields()
    except Exception:  # noqa: BLE001 - the form is the panel's; a search without it still works
        LOG.exception("The form's settings could not be read for the search")
        return entries
    for label, key, step in found:
        entries.append(Entry(label, tr("A setting of the cabinet"), f"{tr('Cabinet form')} › {step}",
                             lambda k=key: app.open_field(k), key))
    return entries


def settings_entries(app: Any) -> list[Entry]:
    """The settings centre's own list (its pages and settings); choosing one opens the centre there."""
    try:
        center = app.open_settings(0, run=False)
    except Exception:  # noqa: BLE001 - the centre is optional for the search
        LOG.exception("The settings centre could not be read for the search")
        return []
    entries = []
    try:
        for entry in list(center.entries):      # (category, title, words, …, its explanation)
            category, title, words = entry[0], entry[1], entry[2]
            if category < 0:
                continue                        # the form's steps: found with the form's settings
            explain = entry[5] if len(entry) > 5 and entry[5] else tr("Settings and management")
            page = center.categories.item(category).text()
            entries.append(Entry(title, explain, f"{tr('Settings')} › {page}",
                                 lambda c=category, t=title: app.open_setting(c, t), words))
    finally:
        center.deleteLater()
    return entries


def all_entries(app: Any, run: Callable[[str], Any] = run_command) -> list[Entry]:
    return command_entries(run) + output_entries(app) + form_entries(app) + settings_entries(app)


# ------------------------------------------------------------------------------------------------ the window
class SearchDialog(QDialog):
    def __init__(self, app: Any, parent: QWidget | None = None, entries: list[Entry] | None = None) -> None:
        super().__init__(parent)
        from mobilya.ui.app import STYLE
        self.app = app
        self.setObjectName("mobilyaRoot")
        self.setStyleSheet(STYLE)
        self.setWindowTitle(tr("Find a command"))
        self.resize(640, 460)
        self.entries = entries if entries is not None else all_entries(app)
        layout = QVBoxLayout(self)
        self.query = QLineEdit()
        self.query.setObjectName("search")
        self.query.setPlaceholderText(tr("🔍  What do you want to do? Labels, CNC, door gap, X-Ray…"))
        self.query.setClearButtonEnabled(True)
        self.query.textChanged.connect(self.refresh)
        self.query.returnPressed.connect(self.run_current)
        self.query.installEventFilter(self)
        layout.addWidget(self.query)
        self.results = QListWidget()
        self.results.setWordWrap(True)
        self.results.itemActivated.connect(lambda item: self.run_item(item))
        self.results.itemClicked.connect(lambda item: self.run_item(item))
        layout.addWidget(self.results, 1)
        self.hint = QLabel(tr("↑ ↓ choose · Enter runs it or opens where it is · Esc closes"))
        self.hint.setObjectName("hint")
        layout.addWidget(self.hint)
        self.found: list[Entry] = []
        self.refresh("")

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 - Qt API
        from mobilya.ui.qt import QEvent
        if watched is self.query and event.type() == QEvent.Type.KeyPress and \
                event.key() in (Qt.Key.Key_Down, Qt.Key.Key_Up):
            row = self.results.currentRow() + (1 if event.key() == Qt.Key.Key_Down else -1)
            if 0 <= row < self.results.count():
                self.results.setCurrentRow(row)
            return True
        return super().eventFilter(watched, event)

    def refresh(self, text: str) -> None:
        self.results.clear()
        self.found = search(self.entries, text) if text.strip() else []
        for entry in self.found:
            item = QListWidgetItem(f"{entry.title}\n    {entry.text}  ·  {entry.where}")
            item.setToolTip(f"{entry.title}\n{entry.text}\n{entry.where}")
            self.results.addItem(item)
        if self.found:
            self.results.setCurrentRow(0)
        elif text.strip():
            self.results.addItem(tr("Nothing found. Try another word."))

    def run_current(self) -> None:
        row = self.results.currentRow()
        if 0 <= row < len(self.found):
            self.run_entry(self.found[row])

    def run_item(self, item: QListWidgetItem) -> None:
        row = self.results.row(item)
        if 0 <= row < len(self.found):
            self.run_entry(self.found[row])

    def run_entry(self, entry: Entry) -> None:
        self.accept()
        try:
            entry.run()
        except Exception:  # noqa: BLE001 - a command that fails says so in the log, the search stays usable
            LOG.exception("The command %s failed", entry.title)
            self.app._message(tr("This could not be done: {name}. Details are in the Freeniture log file.",
                                 name=entry.title), False)


def open_search(app: Any, parent: QWidget | None = None, run: bool = True) -> SearchDialog:
    app.commit_typing()
    dialog = SearchDialog(app, parent or app._dialog_parent())
    if run:
        (getattr(dialog, "exec", None) or dialog.exec_)()
    return dialog


__all__ = ["Entry", "SearchDialog", "all_entries", "fold", "open_search", "run_command", "score", "search"]
