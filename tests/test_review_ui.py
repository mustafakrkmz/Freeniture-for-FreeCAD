"""Usability review fixes: no lost edits, typed values count, clear mode, safe replace, project scope."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya.ui import fields

from mobilya.domain.cabinet import Cabinet
from mobilya.ui.qt import QMessageBox, Qt
from tests.test_gui import fake_project, qt_app, window  # noqa: F401 - shared fixtures


def item_of(window, name):
    for row in range(window.cabinet_list.count()):
        item = window.cabinet_list.item(row)
        if item.data(Qt.ItemDataRole.UserRole) == name:
            return item
    raise AssertionError(name)


@pytest.mark.parametrize("choice, stays", [("cancel", True), ("discard", False)])
def test_a_list_click_never_drops_unapplied_edits_silently(window, monkeypatch, choice, stays):
    fake_project(window)
    window.inputs["height"].setValue(612)
    asked = []
    monkeypatch.setattr(window, "ask_unapplied", lambda: asked.append(1) or choice)
    window.cabinet_list.setCurrentItem(item_of(window, "Cabinet0"))
    assert asked == [1]
    if stays:
        assert window.selected == "Cabinet1" and window.inputs["height"].value() == 612
        assert window.cabinet_list.currentItem().data(Qt.ItemDataRole.UserRole) == "Cabinet1"
    else:
        assert window.selected == "Cabinet0" and window._spec().width == 600


def test_a_clean_form_switches_without_asking(window, monkeypatch):
    fake_project(window)
    monkeypatch.setattr(window, "ask_unapplied", lambda: pytest.fail("asked without edits"))
    window.cabinet_list.setCurrentItem(item_of(window, "Cabinet0"))
    assert window.selected == "Cabinet0"


def test_a_number_typed_without_enter_counts(window):
    box = window.inputs["width"]
    box.lineEdit().selectAll()
    box.lineEdit().insert("650")
    assert window._spec().width != 650          # not yet confirmed
    window.commit_typing()
    assert window._spec().width == 650


def test_the_banner_names_the_cabinet_being_edited(window):
    fake_project(window)
    assert "Komodin" in window.mode_label.text()
    window._enter_create_mode()
    assert "Komodin" not in window.mode_label.text() and window.mode_label.text()


def test_picking_a_template_fills_the_form_at_once(window):
    combo = window.preset_selector
    index = combo.findData("kitchen_wall")
    combo.setCurrentIndex(index)
    combo.activated.emit(index)
    assert window.position_inputs["z"].value() == 1450
    assert not window.apply_preset_button.isVisibleTo(window.panel)


def test_replacing_a_file_asks_and_keeps_a_backup(window, tmp_path, monkeypatch):
    target = tmp_path / "kesim.csv"
    target.write_text("old", encoding="utf-8")
    monkeypatch.setattr(fields, "ask", lambda *a, **k: False)
    assert window.make_room(target) is False and target.read_text(encoding="utf-8") == "old"
    monkeypatch.setattr(fields, "ask", lambda *a, **k: True)
    assert window.make_room(target) is True and not target.exists()
    assert (tmp_path / "kesim.csv.bak").read_text(encoding="utf-8") == "old"
    target.write_text("newer", encoding="utf-8")
    assert window.make_room(target) is True
    assert (tmp_path / "kesim.csv (2).bak").read_text(encoding="utf-8") == "newer"


def test_messages_show_in_the_panel(window):
    window._message("Kaydedildi", True)
    assert window.message_label.text() == "✓ Kaydedildi" and window.message_label.objectName() == ""
    window._message("Olmadı", False)
    assert window.message_label.text() == "⚠ Olmadı" and window.message_label.objectName() == "error"


def test_a_scope_chosen_by_the_user_is_kept(window):
    fake_project(window)
    window.cut_scope.setCurrentIndex(window.cut_scope.findData("cabinet"))
    window.cut_scope.activated.emit(window.cut_scope.currentIndex())
    fake_project(window)
    assert window.cut_scope.currentData() == "cabinet"


def test_a_room_only_project_can_be_saved(window):
    from tests.test_gui import FakeCad
    window.cad = FakeCad()
    window._success({"kind": "select", "environment": {}, "document": "Doc", "selected": None,
                     "project": {"document": "Doc", "label": "Mutfak", "file": "", "cabinets": [],
                                 "room": {"walls": []}}, "path": None})
    assert window.save_button.isEnabled()
