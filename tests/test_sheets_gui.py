"""November 2026 in the panel: a drawing sheet laid out by hand: views, a section moved, a detail, undo, the PDF."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya.domain.presets import PRESETS_BY_KEY as P
from mobilya.services import sheets as SH
from tests.test_stage_bp1_gui import qt_app  # noqa: F401 (fixture)


@pytest.fixture
def window(qt_app, tmp_path):  # noqa: F811
    from mobilya.settings import Settings
    from mobilya.ui.app import MobilyaApp
    from tests.api_fakes import ApiCad
    w = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=ApiCad())
    w.new_project()
    w.form.set_spec(P["kitchen_base"].cabinet())
    w.create_cabinet()
    w.sheets.canvas.resize(1000, 700)
    yield w
    w._catalog_dirty = False
    for widget in (w.panel, w.outputs):
        widget.close()
        widget.deleteLater()


def _sheet(window) -> SH.Sheet:
    return window.sheets.sheets().sheets[0]


def _paint(tab) -> None:
    tab.canvas.grab()                       # painted: where everything is drawn is known


def test_a_sheet_gets_a_view_a_section_moved_along_and_a_detail(window, tmp_path):
    from mobilya.ui.qt import QPointF
    tab = window.sheets
    tab.refresh()
    assert tab.new_sheet() and len(window.sheets.sheets().sheets) == 1
    assert tab.add_view("front")
    front = _sheet(window).views[0]
    assert front.kind == "front" and front.scale in SH.SCALES
    _paint(tab)
    box = tab.canvas.drawn.boxes[front.id]
    x = box.left() + box.width() * 0.5
    tab._set_mode("section")
    tab._press(QPointF(x, box.top() + 20), None)
    tab._release(QPointF(x + 2, box.bottom() - 20), None)              # dragged down: a vertical line
    section = next(v for v in _sheet(window).views if v.kind == "section")
    assert (section.axis, section.label, section.source) == ("X", "A", front.id) and tab.mode == "select"
    _paint(tab)
    a, b = tab.canvas.drawn.lines[section.id]
    middle = (a + b) / 2
    tab._press(middle, None)
    tab._move(middle + QPointF(30, 0), None)
    tab._release(middle + QPointF(30, 0), None)                          # the line dragged to the right
    moved = next(v for v in _sheet(window).views if v.kind == "section")
    assert moved.at > section.at + 1 and (moved.x, moved.y) == (section.x, section.y)
    _paint(tab)
    sbox = tab.canvas.drawn.boxes[moved.id]
    tab._set_mode("detail")
    tab._press(QPointF(sbox.left() + 8, sbox.top() + 8), None)
    tab._release(QPointF(sbox.left() + 28, sbox.top() + 8), None)
    detail = next(v for v in _sheet(window).views if v.kind == "detail")
    assert detail.source == moved.id and detail.label == "B" and detail.scale >= moved.scale
    _paint(tab)
    count = len(_sheet(window).views)
    tab._set_mode("detail")                                              # a circle round nothing is refused
    corner = tab.canvas.origin() + QPointF(15 * tab.canvas.k(), 15 * tab.canvas.k())
    tab._press(corner, None)
    tab._release(corner + QPointF(10, 0), None)
    assert len(_sheet(window).views) == count and "⚠" in tab.note.text()
    tab._set_mode("select")
    tab.selected = front.id
    tab._show()
    view_box = tab.canvas.drawn.boxes[front.id]
    tab._press(view_box.center(), None)
    tab._move(view_box.center() + QPointF(0, 40), None)
    tab._release(view_box.center() + QPointF(0, 40), None)               # the front view dragged down
    assert _sheet(window).view(front.id).y > front.y
    assert tab.undo() and _sheet(window).view(front.id).y == front.y
    tab.texts["drawn"].setText("Mustafa")
    tab._text_changed("drawn")
    assert _sheet(window).field("drawn") == "Mustafa"
    tab.export_pdf_path(tmp_path / "pafta.pdf")
    assert (tmp_path / "pafta.pdf").is_file()
    tab.selected = front.id
    assert tab.remove() and _sheet(window).views == ()                   # the section and detail go with it


def test_a_double_click_opens_the_views_settings_and_they_are_kept(window):
    from mobilya.ui.sheet_view_dialog import ViewDialog
    tab = window.sheets
    tab.refresh()
    tab.new_sheet()
    tab.add_view("front")
    front = _sheet(window).views[0]
    sheet = _sheet(window)
    section = SH.View(sheet.next_id(), "section", front.cabinet, 250, 140, front.scale, front.id, "X", 300, -1,
                      label="A")
    tab._store_sheet(sheet.with_view(section))
    dialog = ViewDialog(_sheet(window).view(section.id), "Alt")
    dialog.scale.setEditText("1:3")
    dialog.at.setValue(250)
    dialog.other_side.setChecked(True)
    dialog.fasteners.setChecked(False)
    dialog.label.setText("c")
    assert tab.apply_view(dialog.view())
    kept = _sheet(window).view(section.id)
    assert (kept.scale, kept.at, kept.look, kept.fasteners, kept.label) == (pytest.approx(1 / 3), 250, 1, False, "C")
    dialog = ViewDialog(kept, "Alt")
    dialog.scale.setEditText("rubbish")
    with pytest.raises(ValueError):
        dialog.view()
    taken = SH.View(_sheet(window).next_id(), "detail", front.cabinet, 300, 100, 1.0, kept.id, centre=(0, 0),
                    radius=30, label="D")
    tab._store_sheet(_sheet(window).with_view(taken))
    assert not tab.apply_view(dataclass_replace(_sheet(window).view(taken.id), label="C"))   # a letter already used
    assert "C" in tab.note.text()
    assert not tab.apply_view(dataclass_replace(_sheet(window).view(taken.id), centre=(90000, 0)))  # round nothing


def dataclass_replace(view, **changes):
    from dataclasses import replace
    return replace(view, **changes)


def test_ctrl_z_and_ctrl_y_on_the_sheets_are_theirs_not_freecads(window):
    """November 2026: FreeCAD's Undo is a shortcut and went before the sheet's key press: Ctrl+Z on a sheet took back
    the cabinet. The tab claims the keys while it is in front (ShortcutOverride) and takes back its own change."""
    from dataclasses import replace
    from mobilya.ui.qt import QApplication, QEvent, QKeyEvent, Qt
    tab = window.sheets
    tab.refresh()
    assert tab.new_sheet() and tab.add_view("front")
    front = _sheet(window).views[0]
    assert tab._store_sheet(_sheet(window).with_view(replace(front, y=front.y + 30)))

    def key(widget, kind, code, modifiers=Qt.KeyboardModifier.ControlModifier):
        event = QKeyEvent(kind, code, modifiers)
        if kind == QEvent.Type.ShortcutOverride:
            event.ignore()                  # as Qt sends it: nobody has claimed the key yet
        QApplication.sendEvent(widget, event)
        return event.isAccepted()

    window.tabs.setCurrentWidget(window.tabs.widget(0))
    assert not key(tab.fit_button, QEvent.Type.ShortcutOverride, Qt.Key.Key_Z)      # another tab: FreeCAD's
    window.tabs.setCurrentWidget(tab.tab)
    for widget in (tab.canvas, tab.fit_button, tab.cabinet, window.tabs.tabBar()):
        assert key(widget, QEvent.Type.ShortcutOverride, Qt.Key.Key_Z), widget          # the sheets' own
        assert key(widget, QEvent.Type.ShortcutOverride, Qt.Key.Key_Y), widget
    assert not key(tab.fit_button, QEvent.Type.ShortcutOverride, Qt.Key.Key_Z, Qt.KeyboardModifier.NoModifier)
    key(tab.fit_button, QEvent.Type.KeyPress, Qt.Key.Key_Z)
    assert _sheet(window).view(front.id).y == front.y and tab.redo_button.isEnabled()
    key(tab.canvas, QEvent.Type.KeyPress, Qt.Key.Key_Y)
    assert _sheet(window).view(front.id).y == front.y + 30 and not tab.redo_button.isEnabled()
    key(tab.canvas, QEvent.Type.KeyPress, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    assert _sheet(window).view(front.id).y == front.y
    key(tab.canvas, QEvent.Type.KeyPress, Qt.Key.Key_Z,
        Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)          # Ctrl+Shift+Z: redo
    assert _sheet(window).view(front.id).y == front.y + 30
    assert tab.add_view("side") and not tab.redo_button.isEnabled()                    # a new change: no redo
    while tab._undo:
        assert tab.undo()
    assert not tab.undo() and tab.note.text()                                          # nothing left: says so
