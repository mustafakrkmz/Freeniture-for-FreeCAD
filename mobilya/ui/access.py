"""Accessibility basics (stage G): keyboard, names for screen readers, a larger text size.

- Keyboard (while the focus is in the Freeniture panel): ``Ctrl+Enter`` presses the panel's main button (Add or Apply),
  ``Alt+1`` … ``Alt+9`` open that step of the form and put the cursor in its first field, ``Ctrl+F1`` shows the
  illustrated tip of the field with the cursor. Tab moves through the fields from top to bottom (the form's order).
- Buttons that show only a sign (−, +, ▲, 110°, 1 …) get an accessible name made of their field and their sign,
  so a screen reader says "Width: Increase" instead of "+".
- Text size 100 / 115 / 130 %: Freeniture's style sheet is scaled; the panel keeps its width and scrolls, so it still
  fits a 1366 × 768 screen.
"""
import re
from typing import Any

from mobilya.i18n import tr
from mobilya.ui.fields import row_label
from mobilya.ui.qt import (
    QAbstractButton, QApplication, QFormLayout, QKeySequence, QLabel, QLineEdit, QShortcut, Qt, QTabBar, QWidget,
)

SCALES = (1.0, 1.15, 1.3)
PREFERENCE = "text_scale"
SHORTCUTS = ("Ctrl+Return", "Ctrl+Enter", "Ctrl+F1") + tuple(f"Alt+{n}" for n in range(1, 10))
SIGN_NAMES = {"−": "Decrease", "-": "Decrease", "+": "Increase", "▲": "Up", "▼": "Down", "✕": "Remove"}


# ------------------------------------------------------------------------------------------------ names
def _letters(text: str) -> bool:
    return any(character.isalpha() for character in text)


def field_label(widget: QWidget) -> str:
    """The text of the form label of the row a widget sits in ("" when it has none)."""
    child = widget
    parent = widget.parentWidget()
    while parent is not None:
        layout = parent.layout()
        if isinstance(layout, QFormLayout):
            label = row_label(layout, child)        # also of a hidden row (out of the layout on Qt 5)
            if isinstance(label, QLabel) and label.text().strip():
                return label.text().strip()
        child, parent = parent, parent.parentWidget()
    return ""


def name_buttons(root: QWidget) -> int:
    """An accessible name for every button that shows only a sign or a number; returns how many were named."""
    count = 0
    for button in root.findChildren(QAbstractButton):
        text = button.text().replace("&", "").strip()
        if _letters(text) or button.accessibleName() or _qt_own(button):
            continue
        sign = tr(SIGN_NAMES[text]) if text in SIGN_NAMES else text
        label = field_label(button) or button.toolTip().split("\n")[0].strip()
        name = f"{label}: {sign}" if label and sign else (label or sign)
        if name:
            button.setAccessibleName(re.sub(r"\s+", " ", name))
            count += 1
    return count


def _qt_own(button: QAbstractButton) -> bool:
    """Qt's own buttons (a table's corner button, a tab bar's scroll arrows): Qt names them for screen readers."""
    # November 2026: a search box's clear button is the line edit's own action ("Clear text", named by Qt).
    return (button.objectName().startswith("qt_") or type(button) is QAbstractButton
            or isinstance(button.parentWidget(), (QTabBar, QLineEdit)))


def unnamed_buttons(root: QWidget) -> list[QAbstractButton]:
    """Buttons a screen reader could only read as a sign (the tests require none)."""
    return [b for b in root.findChildren(QAbstractButton)
            if not _qt_own(b) and not _letters(b.text()) and not _letters(b.accessibleName())]


# ------------------------------------------------------------------------------------------------ keyboard
def primary_button(app: Any) -> Any:
    """The button Ctrl+Enter presses: Add or Apply of the cabinet or of the solid-wood piece."""
    mode = app.solid.type_choice.currentData()
    if mode == "solid":
        solid = app.solid
        return solid.create_button if solid.selected is None else solid.update_button
    if mode == "cabinet":
        return app.create_button if app.selected is None else app.update_button
    if mode == "bound":                   # stage BP2: Add or Apply of the bound part
        bound = app.bound
        return bound.create_button if bound.selected is None else bound.update_button
    return None


def press_primary(app: Any) -> bool:
    button = primary_button(app)
    if button is None or not button.isEnabled() or not button.isVisible():
        return False
    app.commit_typing()
    button.click()
    return True


def visible_sections(app: Any) -> list:
    mode = app.solid.type_choice.currentData()
    if mode == "solid":
        return list(app.solid.form.sections)
    if mode == "room":
        return list(app.kitchen.sections)
    if mode == "bound":                   # stage BP2: the steps of the bound part form (Alt+1 … Alt+5)
        bound = app.bound
        return [bound.place_section, bound.a_section, bound.b_section, bound.joints.section, bound.board_section]
    if mode != "cabinet":
        return []
    # November 2026: in the order the user put the steps in (⚙ › Cabinet form steps), as they are numbered
    return [] if app.part_page_open() else list(getattr(app.form, "_order", app.form.sections))


def open_step(app: Any, number: int) -> bool:
    """Alt+<number>: open that step and put the keyboard focus in its first field."""
    sections = [s for s in visible_sections(app) if not s.isHidden()]
    # November 2026: the step whose header shows that number (a hidden step, the drawers' merged into the doors',
    # never shifts the others); a form without numbers by its place.
    section = next((s for s in sections if getattr(s, "number", None) == number), None)
    if section is None:
        if not 1 <= number <= len(sections):
            return False
        section = sections[number - 1]
    section.set_expanded(True)
    for widget in section.body.findChildren(QWidget):
        if widget.isVisibleTo(section) and widget.focusPolicy() & Qt.FocusPolicy.TabFocus and widget.isEnabled():
            widget.setFocus(Qt.FocusReason.ShortcutFocusReason)
            break
    else:
        section.header.setFocus(Qt.FocusReason.ShortcutFocusReason)
    return True


def show_tip(app: Any) -> bool:
    from mobilya.ui import tips
    widget = QApplication.focusWidget()
    if widget is None or not app.panel.isAncestorOf(widget):
        widget = app.panel.focusWidget()          # the panel's field with the cursor (its window may be inactive)
    return tips.show_for(widget)


def install_shortcuts(app: Any) -> list:
    shortcuts = []

    def add(sequence: str, action) -> None:
        shortcut = QShortcut(QKeySequence(sequence), app.panel)
        shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        shortcut.activated.connect(action)
        shortcuts.append(shortcut)

    add("Ctrl+Return", lambda: press_primary(app))
    add("Ctrl+Enter", lambda: press_primary(app))
    add("Ctrl+F1", lambda: show_tip(app))
    for number in range(1, 10):
        add(f"Alt+{number}", lambda n=number: open_step(app, n))
    return shortcuts


# ------------------------------------------------------------------------------------------------ text size
def scaled(style: str, scale: float) -> str:
    """The style sheet with every point size multiplied by ``scale``."""
    if abs(scale - 1.0) < 1e-6:
        return style
    return re.sub(r"(\d+(?:\.\d+)?)pt", lambda m: f"{float(m.group(1)) * scale:.1f}pt", style)


def text_scale(app: Any) -> float:
    value = app.prefs.get(PREFERENCE, 1.0)
    return float(value) if isinstance(value, (int, float)) and 0.8 <= float(value) <= 1.6 else 1.0


def apply_text_scale(app: Any, scale: float | None = None) -> float:
    """Scale Freeniture's text (panel, outputs, lesson box); remembered between sessions."""
    from mobilya.ui.app import STYLE
    from mobilya.ui.lesson_box import BOX_STYLE
    if scale is None:
        scale = text_scale(app)
    else:
        app.prefs.set(PREFERENCE, float(scale))
    for widget in (app.panel, app.outputs):
        widget.setStyleSheet(scaled(STYLE, scale))
    lessons = getattr(app, "lessons", None)
    if lessons is not None:
        lessons.box.setStyleSheet(scaled(BOX_STYLE, scale))
    return scale


def tab_order(form: Any) -> list[QWidget]:
    """Tab goes through a form step by step: a step's header, its fields from top to bottom, its "Next step" button,
    then the next step (the "Next step" buttons are made last, so Qt's own order would visit them at the end)."""
    sections = list(getattr(form, "sections", []))
    nexts = list(getattr(form, "_next_buttons", []))
    if not sections:
        return []
    chain, widget = [], sections[0].header
    for _ in range(5000):
        if form.isAncestorOf(widget) and widget.focusPolicy() & Qt.FocusPolicy.TabFocus:
            chain.append(widget)
        widget = widget.nextInFocusChain()
        if widget is sections[0].header:
            break

    def place(widget: QWidget) -> tuple[int, int]:
        index = next((i for i, s in enumerate(sections) if s.isAncestorOf(widget)), len(sections))
        return index, 2 if widget in nexts else 0 if widget is getattr(sections[min(index, len(sections) - 1)],
                                                                         "header", None) else 1
    ordered = sorted(chain, key=place)          # sorted() keeps Qt's order inside a step
    for first, second in zip(ordered, ordered[1:]):
        QWidget.setTabOrder(first, second)
    return ordered


def name_part_page(page: Any) -> int:
    """"This part": a choice button showing only a number (edge bands 0 / 1 / 2) is named after its setting."""
    count = 0
    settings = {setting.key: setting.label for setting in getattr(page.page, "settings", ())} if page.page else {}
    for name, button in getattr(page, "buttons", {}).items():
        parts = name.split(":")
        if len(parts) == 3 and parts[0] == "choice" and not _letters(button.text()) and parts[1] in settings:
            button.setAccessibleName(f"{settings[parts[1]]}: {button.text().strip()}")
            count += 1
    return count + name_buttons(page)


def install(app: Any) -> None:
    app.shortcuts = install_shortcuts(app)
    for form in (app.form, app.solid.form):
        tab_order(form)
    for root in (app.panel, app.outputs):
        name_buttons(root)
    page = getattr(app, "part_page", None)
    if page is not None and hasattr(page, "built"):
        page.built.connect(lambda: name_part_page(page))
    if text_scale(app) != 1.0:
        apply_text_scale(app)
