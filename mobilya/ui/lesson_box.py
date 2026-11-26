"""The lesson box (stage G): guided lessons inside the Freeniture panel.

``LessonController`` belongs to ``MobilyaApp`` (``app.lessons``). It adds a "Lessons" link under the help box, the
lesson box at the top of the panel (step text, picture, Back / Leave / Next) and an orange outline around the control
the step is about. Every 0.4 s it asks the step's check (``mobilya.services.lessons``) whether the step is done —
model checks read the lesson's own project through the API's read commands — and lights up "Next" when it is.

A lesson never touches the user's documents: it starts in a new project of its own; leaving saves that project in
the user data folder (``lessons/``), remembers the step and shows the user's project again; resuming opens it again
(also after FreeCAD was restarted). The running lesson survives a rebuilt panel (language or unit changed).
"""
import json
import logging
import re
import time
from pathlib import Path
from typing import Any

from mobilya import units
from mobilya.domain.cabinet import Cabinet
from mobilya.domain.presets import PRESETS
from mobilya.i18n import tr
from mobilya.services import lessons as engine
from mobilya.services.lessons import Lesson, LessonRun, Progress
from mobilya.ui.fields import Section
from mobilya.ui.qt import (
    QColor, QDialog, QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QObject, QPainter, QPen, QPushButton,
    QRect, QRectF, QScrollArea, QStackedWidget, Qt, QTabWidget, QTimer, QVBoxLayout, QWidget,
)
from mobilya.ui.tips import Drawing

LOG = logging.getLogger("mobilya")
PREFERENCE = "lesson_progress"
DONE_PREFERENCE = "lessons_done"
TICK_MS = 400
HOLD_SECONDS = 3.0                 # after a start, FreeCAD showing another document is put back (late window events)
SCROLL_HEIGHTS = (48, 220)         # the step's words shrink (and scroll) down to this on a small screen
FOLDER = "lessons"
# The running lesson outlives one panel: a new language or unit builds the panel again around it.
_RUN: dict[str, Any] = {"progress": None}

BOX_STYLE = """
QFrame#lessonBox { background: #eef6ee; border: 2px solid #2e7d4f; border-radius: 8px; }
QLabel#lessonHeader { color: #2e7d4f; font-weight: 650; }
QLabel#lessonText { font-size: 10.5pt; }
QScrollArea#lessonScroll, QWidget#lessonInner { background: transparent; }
QFrame#lessonBox QPushButton { padding: 4px 9px; }
"""


# ------------------------------------------------------------------------------------------------ targets
def all_done(completed: set[str]) -> bool:
    """Every lesson of the book is among the finished ones."""
    return {lesson.key for lesson in shown_lessons()} <= set(completed)


def shown_lessons() -> list:
    """The lessons offered: those of the experimental features only while they are shown (November 2026)."""
    from mobilya import experimental
    return [lesson for lesson in engine.lessons()
            if experimental.enabled() or lesson.key not in experimental.LESSONS]


def _walk(root: Any, path: str) -> Any:
    found = root
    for part in re.findall(r"\[[^\]]*\]|[^.\[\]]+", path):
        if part.startswith("["):
            key = part[1:-1]
            found = found[key] if key in found else found[int(key)]
        else:
            found = getattr(found, part)
    return found


def resolve(app: Any, target: str) -> Any:
    """The widget a step points at: ``a.b[key]`` (attributes of the controller, table entries), ``…=value`` (one
    button of a choice), ``tab:…`` (the tab of that page in its tab widget, as (tab bar, rect)); None if missing."""
    if not target:
        return None
    tab = target.startswith("tab:")
    path = target[4:] if tab else target
    path, _, value = path.partition("=")
    try:
        found = _walk(app, path)
    except (AttributeError, KeyError, IndexError, TypeError, ValueError, RuntimeError):
        return None
    if tab:
        return _tab_of(found)
    if value and hasattr(found, "buttons") and hasattr(found, "findData"):
        index = found.findData(value)
        if index < 0:
            index = found.findData(int(value)) if value.isdigit() else -1
        return found.buttons()[index] if index >= 0 else None
    return found if isinstance(found, QWidget) else None


def _tab_of(page: Any) -> tuple[QWidget, QRect] | None:
    parent = page.parentWidget() if isinstance(page, QWidget) else None
    while parent is not None and not isinstance(parent, QTabWidget):
        parent = parent.parentWidget()
    if parent is None:
        return None
    index = parent.indexOf(page)
    return (parent.tabBar(), parent.tabBar().tabRect(index)) if index >= 0 else None


def locate(found: Any) -> tuple[QWidget, QRect] | None:
    """Where to draw the outline: the widget itself, or what has to be opened first to reach it (a closed step of
    the form, another tab); None while it cannot be seen at all."""
    if found is None:
        return None
    if isinstance(found, tuple):
        widget, rect = found
        return (widget, rect) if widget.isVisible() else None
    widget = found
    parent = widget.parentWidget()
    while parent is not None:
        if isinstance(parent, Section) and not parent.is_expanded():
            return (parent.header, parent.header.rect()) if parent.header.isVisible() else None
        if isinstance(parent, QStackedWidget) and isinstance(parent.parentWidget(), QTabWidget):
            tabs = parent.parentWidget()
            page = next((tabs.widget(i) for i in range(tabs.count()) if tabs.widget(i).isAncestorOf(widget)), None)
            if page is not None and tabs.currentWidget() is not page:
                return _tab_of(page) if tabs.isVisible() else None
        parent = parent.parentWidget()
    return (widget, widget.rect()) if widget.isVisible() else None


class Highlight(QWidget):
    """An orange frame drawn over the control to use (the clicks go through it)."""

    def __init__(self) -> None:
        super().__init__(None)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.target: QWidget | None = None
        self.hide()

    def follow(self, located: tuple[QWidget, QRect] | None) -> None:
        if located is None:
            self.target = None
            self.hide()
            return
        widget, rect = located
        try:
            # Only the part that can be seen (a field scrolled out of its form is not outlined over other things).
            seen = widget.visibleRegion().boundingRect()
            rect = rect.intersected(seen) if not seen.isEmpty() else QRect()
            if rect.isEmpty():
                self.target = None
                self.hide()
                return
            window = widget.window()
            if self.parentWidget() is not window:
                self.setParent(window)
            corner = widget.mapTo(window, rect.topLeft())
            self.setGeometry(QRect(corner.x() - 5, corner.y() - 5, rect.width() + 10, rect.height() + 10))
            self.target = widget
            self.show()
            self.raise_()
        except RuntimeError:            # the widget was deleted (a rebuilt page)
            self.target = None
            self.hide()

    def paintEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pen = QPen(QColor("#e07b00"))
        pen.setWidthF(3.0)
        painter.setPen(pen)
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(2, 2, -2, -2), 6, 6)
        painter.end()


# ------------------------------------------------------------------------------------------------ what checks see
TABS = {"drawing_tab": "drawing", "drill_tab": "holes", "cutlist_tab": "cutlist", "sheet_tab": "sheet",
        "hardware_tab": "hardware", "cost_tab": "cost"}


def panel_state(app: Any, key: str, default: Any = None) -> Any:
    """The panel's state for the lesson checks (``mode``, ``tab``, ``form.*``, ``solid.*``, ``part_page`` …)."""
    if key == "mode":
        return app.solid.type_choice.currentData()
    if key == "tab":
        if not app.outputs.isVisible():
            return ""
        current = app.tabs.currentWidget()
        names = {getattr(app, attribute): name for attribute, name in TABS.items()}
        names.update({app.production.tab: "production", app.solid.tab: "solid", app.kitchen.tab: "room"})
        return names.get(current, "")
    if key == "part_page":
        return tuple(app._part_roles) if app.part_page_open() else ()
    if key == "part_kind":
        page = app.part_page.page
        return page.kind if app.part_page_open() and page is not None else ""
    if key == "unit":
        return units.unit()
    if key == "cnc_formats":
        return tuple(app.cnc_formats())
    if key == "document":
        return app.document
    if key.startswith("bound."):          # stage BP2: the bound part click flow (``space``, ``kind``, ``armed``)
        bound = getattr(app, "bound", None)
        clicks = getattr(bound, "clicks", None)
        return clicks.state(key[len("bound."):]) if clicks is not None else default
    if key == "solid.details":
        pages = ("stock", "checks", "hardware", "prices")
        index = app.solid.details.currentIndex()
        return pages[index] if 0 <= index < len(pages) else ""
    scope, _, name = key.partition(".")
    form = {"form": app.form, "solid": app.solid.form}.get(scope)
    if form is None:
        return default
    if name == "preset":
        return form.preset_selector.currentData()
    if name == "hinge_system" and scope == "form":
        return form.system_key("hinge")
    if name in form.inputs:
        return form.inputs[name].value()
    if name in form.choices:
        return form.choices[name].currentData()
    if name == "drawer_mode" and scope == "form":
        return form.drawer_mode.currentData()
    return default


class PanelContext:
    """``mobilya.services.lessons.Context`` on the real panel: the model through the API's read commands (read once
    after every model change), the rest from the panel."""

    def __init__(self, controller: "LessonController") -> None:
        self.controller = controller
        self.cache: dict[tuple[str, str], dict[str, Any]] = {}
        self.exports: list[str] = []

    def invalidate(self, *_: Any) -> None:
        self.cache.clear()

    def read(self, command: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
        app = self.controller.app
        progress = _RUN["progress"]
        document = progress.document if progress is not None else None
        if app.cad is None or not document:
            return {}
        key = (command, json.dumps(args or {}, sort_keys=True))
        if key not in self.cache:
            from mobilya.api import ApiError, Session
            try:
                session = Session(app.cad, document, app.settings, app.catalog)
                self.cache[key] = session.execute(command, dict(args or {}))
            except ApiError:
                self.cache[key] = {}
        return self.cache[key]

    def project(self) -> dict[str, Any]:
        return self.read("project_describe", {"parts": False})

    def panel(self, key: str, default: Any = None) -> Any:
        return panel_state(self.controller.app, key, default)

    def exported(self, message: str) -> bool:
        return tr(message) in self.exports


# ------------------------------------------------------------------------------------------------ widgets
class LessonBox(QFrame):
    """Step text, picture, the state of the step and the buttons; it never changes the model itself."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("lessonBox")
        self.setStyleSheet(BOX_STYLE)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 5, 8, 5)
        layout.setSpacing(3)
        self.header = QLabel("")
        self.header.setObjectName("lessonHeader")
        self.header.setWordWrap(True)
        layout.addWidget(self.header)
        # The words and the picture scroll when the screen is small; the header and the buttons always show.
        self.scroll = QScrollArea()
        self.scroll.setObjectName("lessonScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setMinimumHeight(SCROLL_HEIGHTS[0])
        self.scroll.setMaximumHeight(SCROLL_HEIGHTS[1])
        inner = QWidget()
        inner.setObjectName("lessonInner")
        body = QVBoxLayout(inner)
        body.setContentsMargins(0, 0, 4, 0)
        body.setSpacing(5)
        self.scroll.setWidget(inner)
        layout.addWidget(self.scroll, 1)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.picture = Drawing("", 108, 63)
        self.picture.setAccessibleName(tr("Picture of the step"))
        row.addWidget(self.picture, 0, Qt.AlignmentFlag.AlignTop)
        self.text = QLabel("")
        self.text.setObjectName("lessonText")
        self.text.setWordWrap(True)
        self.text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        row.addWidget(self.text, 1)
        body.addLayout(row)
        self.detail = QLabel("")
        self.detail.setObjectName("hint")
        self.detail.setWordWrap(True)
        body.addWidget(self.detail)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        body.addWidget(self.status)
        body.addStretch(1)
        self.return_button = QPushButton(tr("Back to the lesson's project"))
        self.return_button.setObjectName("link")
        self.return_button.hide()
        layout.addWidget(self.return_button)
        buttons = QHBoxLayout()
        self.back_button = QPushButton(tr("◂ Back"))
        self.back_button.setToolTip(tr("The previous step of the lesson"))
        self.leave_button = QPushButton(tr("Leave the lesson"))
        self.leave_button.setToolTip(tr("Stop here: the lesson's project is kept and 'Lessons' resumes it"))
        self.next_button = QPushButton(tr("Next ▸"))
        for button in (self.back_button, self.leave_button, self.next_button):
            button.setMinimumHeight(30)
            buttons.addWidget(button, 1)
        layout.addLayout(buttons)

    def show_step(self, lesson: Lesson, number: int, count: int, run: LessonRun) -> None:
        step = run.step
        self.header.setText(tr("🎓 Lesson {number} of {count}: {title} · step {step} of {steps}", number=number,
                               count=count, title=tr(lesson.title), step=run.index + 1, steps=len(lesson.steps)))
        self.text.setText(tr(step.text))
        self.detail.setText(tr(step.detail) if step.detail else "")
        self.detail.setVisible(bool(step.detail))
        self.picture.set_name(step.picture)
        self.picture.setVisible(bool(step.picture))
        self.back_button.setEnabled(run.index > 0)
        self.next_button.setText(tr("✓ Finish") if run.last else tr("Next ▸"))
        self._state = None
        self.set_done(False)

    def set_done(self, done: bool) -> None:
        state = (done, self.next_button.text())
        if getattr(self, "_state", None) == state:
            return
        self._state = state
        if not done and self.next_button.hasFocus():
            # A disabled button hands the keyboard focus on, in FreeCAD often to another document's 3D view, which
            # would make that document the active one: keep the focus in the box.
            (self.back_button if self.back_button.isEnabled() else self.leave_button).setFocus()
        self.next_button.setEnabled(done)
        self.next_button.setObjectName("primary" if done else "")
        self.next_button.style().unpolish(self.next_button)
        self.next_button.style().polish(self.next_button)
        self.status.setText(tr("✓ Done. Press '{next}'.", next=self.next_button.text().strip(" ▸✓"))
                            if done else tr("Do what the step says; '{next}' lights up when it is done.",
                                            next=self.next_button.text().strip(" ▸✓")))
        self.status.setObjectName("" if done else "hint")
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)


class LessonList(QDialog):
    """The list of lessons: start one, or resume the one left."""

    def __init__(self, controller: "LessonController", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.controller = controller
        self.setWindowTitle(tr("Lessons"))
        self.setMinimumWidth(520)
        layout = QVBoxLayout(self)
        intro = QLabel(tr("Short lessons inside FreeCAD. Each one works in a project of its own: your projects are "
                          "never changed. Leave whenever you like and resume later."))
        intro.setWordWrap(True)
        layout.addWidget(intro)
        self.list = QListWidget()
        self.list.setWordWrap(True)
        self.list.setTextElideMode(Qt.TextElideMode.ElideNone)     # quality round (U9): wrapped, never cut with "…"
        self.list.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setSpacing(3)
        layout.addWidget(self.list, 1)
        saved = controller.saved()
        done = controller.completed()
        for number, lesson in enumerate(shown_lessons(), 1):
            state = ""
            if saved is not None and saved.lesson == lesson.key:
                state = "  · " + tr("left at step {step} of {count}", step=saved.step + 1, count=len(lesson.steps))
            elif lesson.key in done:
                state = "  · ✓"
            item = QListWidgetItem(f"{number}. {tr(lesson.title)}  ({tr('{count} steps', count=len(lesson.steps))})"
                                   f"{state}\n{tr(lesson.summary)}")
            item.setData(Qt.ItemDataRole.UserRole, lesson.key)
            self.list.addItem(item)
        row = QHBoxLayout()
        self.start_button = QPushButton(tr("Start"))
        self.start_button.setObjectName("primary")
        self.resume_button = QPushButton(tr("Resume where I left"))
        self.close_button = QPushButton(tr("Close"))
        for button in (self.start_button, self.resume_button, self.close_button):
            button.setMinimumHeight(34)
            row.addWidget(button)
        layout.addLayout(row)
        self.start_button.clicked.connect(lambda: self._go(False))
        self.resume_button.clicked.connect(lambda: self._go(True))
        self.close_button.clicked.connect(self.reject)
        self.list.currentItemChanged.connect(lambda *_: self._buttons())
        self.list.itemDoubleClicked.connect(lambda *_: self._go(self.resume_button.isEnabled()))
        first = saved.lesson if saved is not None else next(
            (lesson.key for lesson in shown_lessons() if lesson.key not in done), "")
        for index in range(self.list.count()):
            if self.list.item(index).data(Qt.ItemDataRole.UserRole) == first:
                self.list.setCurrentRow(index)
        if self.list.currentRow() < 0 and self.list.count():
            self.list.setCurrentRow(0)
        self._buttons()

    def chosen(self) -> str:
        item = self.list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item is not None else ""

    def choose(self, key: str) -> None:
        for index in range(self.list.count()):
            if self.list.item(index).data(Qt.ItemDataRole.UserRole) == key:
                self.list.setCurrentRow(index)

    def _buttons(self) -> None:
        saved = self.controller.saved()
        key = self.chosen()
        self.start_button.setEnabled(bool(key))
        self.resume_button.setEnabled(bool(key) and saved is not None and saved.lesson == key)

    def _go(self, resume: bool) -> None:
        key = self.chosen()
        if not key:
            return
        self.accept()
        self.controller.start(key, resume=resume)


# ------------------------------------------------------------------------------------------------ the controller
class LessonController(QObject):
    def __init__(self, app: Any) -> None:
        super().__init__()
        self.app = app
        self.context = PanelContext(self)
        self.run: LessonRun | None = None
        self._scrolled = None
        self._hold = 0.0
        self.box = LessonBox()
        # Its words scroll when they must: with the box the panel still fits a 1366 × 768 screen at any text size.
        self.area = self.box                # what is shown and hidden at the top of the panel
        self.area.hide()
        app.panel.layout().insertWidget(0, self.area)
        self.highlight = Highlight()
        self.timer = QTimer(self)
        self.timer.setInterval(TICK_MS)
        self.timer.timeout.connect(self.tick)
        self.box.next_button.clicked.connect(self.next)
        self.box.back_button.clicked.connect(self.back)
        self.box.leave_button.clicked.connect(lambda: self.leave())
        self.box.return_button.clicked.connect(self.return_to_lesson)
        app.operation_done.connect(self.context.invalidate)
        app.panel.destroyed.connect(self._dispose)      # a rebuilt panel: this controller goes quiet
        if hasattr(app, "exported"):
            app.exported.connect(self._exported)
        # November 2026: the lessons are opened from the toolbar and the Help menu (their icon says whether every
        # lesson is finished); the panel keeps its room for the form.
        self.buttons: list[QPushButton] = []
        progress = _RUN["progress"]
        if progress is not None:          # the panel was built again (language, unit): carry on
            try:
                self.run = LessonRun(engine.lesson(progress.lesson), progress.step)
            except KeyError:
                _RUN["progress"] = None
            else:
                self._show()

    # ---------------------------------------------------------------------- state
    def saved(self) -> Progress | None:
        return Progress.from_json(self.app.prefs.get(PREFERENCE, {}))

    def completed(self) -> set[str]:
        return {key for key in self.app.prefs.get(DONE_PREFERENCE, []) if isinstance(key, str)}

    def all_done(self) -> bool:
        """Every lesson finished: the toolbar's Lessons icon shows it."""
        return all_done(self.completed())

    @property
    def progress(self) -> Progress | None:
        return _RUN["progress"]

    def running(self) -> bool:
        return self.run is not None and _RUN["progress"] is not None

    def _documents(self) -> list[str]:
        try:
            return list(self.app.cad.inspect_environment()["documents"])
        except Exception:  # noqa: BLE001 - no FreeCAD: nothing is open
            return []

    def _activate(self, document: str | None) -> None:
        """Show a document in FreeCAD and in the panel (the workbench's observer then agrees)."""
        if not document or document not in self._documents():
            return
        activate = getattr(self.app.cad, "activate_document", None)
        if activate is not None:
            try:
                activate(document)
            except Exception:  # noqa: BLE001 - showing it is a convenience; the panel follows anyway
                LOG.info("Document %s could not be activated", document, exc_info=True)
        self.app.follow_document(document)
        import sys
        if "FreeCADGui" in sys.modules:       # its 3D view in front too, so FreeCAD's active document agrees
            from mobilya.ui import workbench
            if workbench._state.get("app") is self.app:
                try:
                    workbench.show_3d_view()
                except Exception:  # noqa: BLE001
                    LOG.info("The 3D view of %s could not be shown", document, exc_info=True)

    # ---------------------------------------------------------------------- the list
    def open_list(self) -> None:
        dialog = LessonList(self, self.app._dialog_parent())
        from mobilya.ui.app import _root
        _root(dialog)
        (dialog.exec if hasattr(dialog, "exec") else dialog.exec_)()

    # ---------------------------------------------------------------------- start, leave, finish
    def start(self, key: str, resume: bool = False) -> bool:
        app = self.app
        lesson = engine.lesson(key)
        if app.cad is None:
            app._message(tr("Lessons need the Freeniture workbench in FreeCAD."), False)
            return False
        if self.running():
            self.leave(show_previous=False)
        if app.selected is not None and app.form_is_dirty():
            app._message(tr("Apply or undo the form changes first, then start the lesson."), False)
            return False
        saved = self.saved() if resume else None
        if saved is not None and saved.lesson != key:
            saved = None
        previous = saved.previous if saved is not None else app.document
        step = 0
        if saved is not None and saved.document in self._documents():
            self._activate(saved.document)
            document, step = saved.document, saved.step
        elif saved is not None and saved.file and Path(saved.file).is_file():
            app.open_path(Path(saved.file))
            document, step = app.document, saved.step
        else:
            if saved is not None:
                app._message(tr("The lesson's project was not found; the lesson starts again."), False)
            saved = None
            if not app._dispatch("new_project", {"label": tr("Lesson: {title}", title=tr(lesson.title))}):
                return False
            document = app.document
            self._activate(document)          # FreeCAD shows the lesson's project, never the user's, from now on
            self._fresh_panel(lesson)
        progress = Progress(key, step, document, saved.file if saved is not None else "", previous,
                            list(saved.done) if saved is not None else [])
        _RUN["progress"] = progress
        self.context.invalidate()
        self._hold = time.monotonic() + HOLD_SECONDS
        self.run = LessonRun(lesson, step)
        if saved is not None:
            self.run.index = self.run.resume_at(self.context, step)
        self._remember()
        self._show()
        return True

    def _fresh_panel(self, lesson: Lesson) -> None:
        """A new lesson starts from a plain form, so no step is done before the user does it."""
        app = self.app
        choice = app.solid.type_choice
        choice.setCurrentIndex(choice.findData(lesson.mode))
        app._enter_create_mode()
        app.preset_selector.setCurrentIndex(app.preset_selector.findData(PRESETS[0].key))
        app.form.set_spec(Cabinet())
        app.label_input.setText("")
        app._form_changed()
        app.solid.form.preset_selector.setCurrentIndex(0)
        app.tabs.setCurrentWidget(app.drawing_tab)

    def _remember(self) -> None:
        progress = _RUN["progress"]
        if progress is not None and self.run is not None:
            progress.step = self.run.index
            self.app.prefs.set(PREFERENCE, progress.to_json())

    def leave(self, show_previous: bool = True) -> None:
        """Stop the lesson here: its project is saved in the lessons folder and the user's project shown again."""
        progress = _RUN["progress"]
        if progress is None or self.run is None:
            return
        progress.step = self.run.index
        if progress.document in self._documents() and self._has_content():
            progress.file = self._save(progress) or progress.file
        self.app.prefs.set(PREFERENCE, progress.to_json())
        self._stop()
        if show_previous:
            self._activate(progress.previous)
        self.app._message(tr("Lesson left at step {step}; 'Lessons' resumes it.", step=progress.step + 1), True)

    def _has_content(self) -> bool:
        project = self.context.project()
        return bool(project.get("cabinets") or project.get("solids") or project.get("room"))

    def _save(self, progress: Progress) -> str:
        app = self.app
        current = (app.project or {}).get("file", "") if app.document == progress.document else ""
        if progress.file and current and Path(current) == Path(progress.file):
            ok = app._dispatch("save_in_place", {"document": progress.document, "name": app.selected})
            return progress.file if ok else ""
        from mobilya.ui.app import free_name
        folder = app.settings.data_dir / FOLDER
        folder.mkdir(parents=True, exist_ok=True)
        path = free_name(folder / f"{progress.lesson}.FCStd")
        if app._dispatch("save", {"document": progress.document, "name": app.selected, "path": str(path)}):
            return str(path)
        return ""

    def finish(self) -> None:
        progress = _RUN["progress"]
        if progress is None or self.run is None:
            return
        lesson = self.run.lesson
        self.app.prefs.set(DONE_PREFERENCE, sorted(self.completed() | {lesson.key}))
        self.app.prefs.set(PREFERENCE, {})
        from mobilya.ui import commands
        commands.refresh_lessons_icon(self.all_done())
        self._stop()
        self._activate(progress.previous)
        self.app._message(tr("Lesson finished: {title}. Its project stays open; close it when you like.",
                             title=tr(lesson.title)), True)

    def _dispose(self, *_: Any) -> None:
        """The panel was deleted (language or unit changed): stop polling; the new panel's controller carries on."""
        self.timer.stop()
        self.run = None
        try:
            self.highlight.hide()
            self.highlight.deleteLater()
        except RuntimeError:
            pass

    def _stop(self) -> None:
        _RUN["progress"] = None
        self.run = None
        self.timer.stop()
        self.area.hide()
        self._links(True)
        self.highlight.follow(None)

    def _links(self, visible: bool) -> None:
        for button in self.buttons:
            if button is not None:
                button.setVisible(visible)

    def return_to_lesson(self) -> None:
        progress = _RUN["progress"]
        if progress is not None:
            self._activate(progress.document)

    # ---------------------------------------------------------------------- steps
    def _show(self) -> None:
        if self.run is None:
            return
        lessons_ = shown_lessons()
        number = next((i for i, lesson in enumerate(lessons_, 1) if lesson.key == self.run.lesson.key), 1)
        self.box.show_step(self.run.lesson, number, len(lessons_), self.run)
        self.area.show()
        self._links(False)                  # the box is open: the "Lessons" links make room for it
        self.box.scroll.verticalScrollBar().setValue(0)
        self.context.exports.clear()
        self._scrolled = None
        self.timer.start()
        self.tick()

    def next(self) -> None:
        if self.run is None or not self.run.done(self.context):
            return
        progress = _RUN["progress"]
        if progress is not None and self.run.step.key not in progress.done:
            progress.done.append(self.run.step.key)
        if self.run.last:
            self.finish()
            return
        self.run.next()
        self._remember()
        self._show()

    def back(self) -> None:
        if self.run is not None and self.run.back():
            self._remember()
            self._show()

    def done(self) -> bool:
        return self.run is not None and self.run.done(self.context)

    def tick(self) -> None:
        if self.run is None or self.app._busy:
            return
        try:
            self._tick()
        except RuntimeError:            # a widget of a panel being rebuilt
            LOG.info("Lesson box: a control is gone", exc_info=True)

    def _tick(self) -> None:
        progress = _RUN["progress"]
        away = progress is not None and self.app.document != progress.document
        if away and time.monotonic() < self._hold:
            # FreeCAD brought the user's document forward on its own just after the start (a window being made):
            # the lesson's project comes back, so nothing the user does next lands in their own document.
            self._activate(progress.document)
            away = self.app.document != progress.document
        self.box.return_button.setVisible(away)
        self.box.set_done(not away and self.run.done(self.context))
        located = locate(resolve(self.app, self.run.step.target))
        if located is not None and self._scrolled is not located[0]:
            self._scrolled = located[0]          # brought into view once; the user may scroll away again
            self._scroll_to(located[0])
        self.highlight.follow(located)

    @staticmethod
    def _scroll_to(widget: QWidget) -> None:
        area = widget.parentWidget()
        while area is not None and not isinstance(area, QScrollArea):
            area = area.parentWidget()
        if area is not None:
            area.ensureWidgetVisible(widget, 20, 30)

    def _exported(self, message: str, _result: str = "") -> None:
        self.context.exports.append(message)
