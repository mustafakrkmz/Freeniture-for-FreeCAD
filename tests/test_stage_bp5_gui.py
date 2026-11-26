"""Stage BP5 in the panel: the own section of the template list, "Save as template" with its check, making a
template again (its values, where it goes, the result while typing, one Undo step), the library dialog (rename,
duplicate, delete, export and import) and the box of faces from the bound part page."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")


import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.room import preset
from mobilya.i18n import tr

CABINET = Cabinet(width=1000, height=2000, depth=600, plinth_height=0, door_count=0, shelf_count=0)


def F(obj, role, side):
    return {"object": obj, "role": role, "side": side}


@pytest.fixture(scope="module")
def qt_app():
    from mobilya.ui.qt import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(qt_app, tmp_path):
    """The panel with a cabinet, a bound partition and three bound shelves; dialogs are kept, never run modally."""
    from mobilya.settings import Settings
    from mobilya.ui.app import MobilyaApp
    from tests.api_fakes import ApiCad
    w = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=ApiCad())
    w.panel.resize(420, 760)
    w.new_project()
    w.form.set_spec(CABINET)
    w.create_cabinet()
    session = _session(w)
    made = session.execute("bound_create", {"spec": {
        "layout": {"mode": "spread", "start": {"face": F("Cabinet", "left", "+x")},
                   "end": {"face": F("Cabinet", "right", "-x")}, "count": 1},
        "a": {"first": {"face": F("Cabinet", "bottom", "+z")}, "second": {"face": F("Cabinet", "top", "-z")}},
        "b": {"first": {"face": F("Cabinet", "left", "-y")}, "second": {"face": F("Cabinet", "back", "-y")}},
        "joints": {"set": "standard"}}, "label": "Bölme"})
    session.execute("bound_create", {"spec": {
        "layout": {"mode": "spread", "start": {"face": F("Cabinet", "bottom", "+z")},
                   "end": {"face": F("Cabinet", "top", "-z")}, "count": 3},
        "a": {"first": {"face": F("Cabinet", "left", "+x")}, "second": {"face": F(made["name"], "bound_1_01", "-x")}},
        "b": {"first": {"face": F("Cabinet", "left", "-y"), "gap": 20}, "second": {"face": F("Cabinet", "back", "-y")}},
        "joints": {"set": "standard"}}, "label": "Raf"})
    w.refresh()
    w.own_templates._show = lambda dialog: setattr(w.own_templates, "dialog", dialog)
    yield w
    w._catalog_dirty = False
    for widget in (w.panel, w.outputs):
        widget.close()
        widget.deleteLater()


def _session(window):
    from mobilya.api import Session
    return Session(window.cad, window.document, window.settings, window.catalog)


def _own_items(window):
    selector = window.preset_selector
    return [(selector.itemText(i), selector.itemData(i)) for i in range(selector.count())
            if str(selector.itemData(i) or "").startswith("own:")]


def _save(window, name="Bölmeli dolap", count=True):
    window.own_templates.open_save()
    dialog = window.own_templates.dialog
    dialog.name_input.setText(name)
    if count:
        dialog.rows["p2_count"]["check"].setChecked(True)
        dialog.rows["p2_count"]["label"].setText("Raf sayısı")
        dialog.rows["p2_count"]["max"].setValue(8)
    assert dialog.save(), dialog.check_label.text()
    return dialog


def test_the_template_list_has_an_own_section_and_saving_fills_it(window):
    items = _own_items(window)
    assert [data for _, data in items] == ["own:__header__", "own:__save__", "own:__manage__"]
    assert items[0][0] == tr("— Own templates —")
    dialog = _save(window)
    assert dialog.saved_key == "bolmeli_dolap"
    items = _own_items(window)
    assert [data for _, data in items] == ["own:__header__", "own:bolmeli_dolap", "own:__save__", "own:__manage__"]
    assert items[1][0] == f"Bölmeli dolap ({tr('Cabinet')})"
    index = window.preset_selector.findData("own:bolmeli_dolap")
    assert not window.preset_selector.itemIcon(index).isNull()                # its picture
    assert window.cad.transactions[-1] != "Create from own template"          # saving never touches the model


def test_the_save_dialog_offers_the_parts_values_and_checks_the_rebuild(window):
    window.own_templates.open_save()
    dialog = window.own_templates.dialog
    assert dialog.scope.itemData(0) == ["Cabinet"] and dialog.scope.itemData(dialog.scope.count() - 1) is None
    assert set(dialog.rows) == {"width", "height", "depth", "p1_count", "p2_count"}
    assert dialog.rows["width"]["check"].isChecked() and not dialog.rows["width"]["check"].isEnabled()
    assert not dialog.rows["p2_count"]["check"].isChecked()
    assert dialog.check_label.text().startswith("✓") and dialog.box_check.isHidden()
    assert not dialog.save_button.isEnabled()                                 # a name first
    dialog.name_input.setText("Deneme")
    assert dialog.save_button.isEnabled()
    dialog.rows["width"]["min"].setValue(1500)                                # the saved width is 1000: refused
    assert dialog.check_label.text().startswith("⚠") and not dialog.save_button.isEnabled()
    dialog.rows["width"]["min"].setValue(600)
    assert dialog.check_label.text().startswith("✓")


def test_a_second_save_with_the_same_name_asks_before_replacing(window, monkeypatch):
    from mobilya.ui import own_templates as ui
    _save(window)
    asked = []
    monkeypatch.setattr(ui, "ask", lambda *args, **kwargs: asked.append(args[2]) or False)
    window.own_templates.open_save()
    dialog = window.own_templates.dialog
    dialog.name_input.setText("Bölmeli dolap")
    dialog.description.setText("Yeni açıklama")
    assert not dialog.save() and asked                                         # not replaced without a yes
    monkeypatch.setattr(ui, "ask", lambda *args, **kwargs: True)
    assert dialog.save()
    from mobilya.services import own_templates as service
    assert [t.description for t in service.own(window.settings.data_dir)] == ["Yeni açıklama"]


def test_choosing_an_own_template_makes_it_again_in_one_step(window):
    _save(window)
    selector = window.preset_selector
    before = selector.currentIndex()
    selector.setCurrentIndex(selector.findData("own:bolmeli_dolap"))
    window.apply_preset()                                     # what the list's "activated" calls
    assert selector.currentIndex() == before                  # the list shows the built-in choice again
    dialog = window.own_templates.dialog
    assert dialog.template.key == "bolmeli_dolap"
    assert set(dialog.fields) == {"width", "height", "depth", "p2_count"}
    dialog.fields["width"].setValue(1400)
    dialog.fields["height"].setValue(2200)
    dialog.fields["p2_count"].setValue(4)
    dialog.refresh()
    assert "1400 × 2200 × 600" in dialog.preview.text() and dialog.create_button.isEnabled()
    assert dialog.args()["values"] == {"width": 1400, "height": 2200, "depth": 600, "p2_count": 4}
    dialog.fields["p2_count"].setValue(8)
    dialog.fields["height"].setValue(100)                     # eight shelves do not fit in 64 mm
    dialog.refresh()
    assert dialog.preview.text().startswith("⚠") and not dialog.create_button.isEnabled()
    dialog.fields["height"].setValue(2200)
    dialog.fields["p2_count"].setValue(4)
    count = len(window.cad.transactions)
    assert dialog.create(), (dialog.preview.text(), window.log.toPlainText()[-300:])
    assert window.cad.transactions[count:] == ["Create from own template"]
    assert window.selected == "Cabinet001" and dialog.result_ok
    cabinet = next(c for c in window.project["cabinets"] if c["name"] == "Cabinet001")
    assert cabinet["parameters"]["width"] == 1400 and cabinet["placement"]["x"] == 1000
    made = [m for m in window.project["bound"] if m["name"] in ("BoundPart002", "BoundPart003")]
    assert [len(m["copies"]) for m in made] == [1, 4] and all(m["state"] == "ok" for m in made)


def test_a_template_goes_against_a_wall_or_to_a_position(window):
    _save(window, count=False)
    window.cad.create_room(window.document, preset("single", (4000,)).to_json())
    window.refresh()
    window.own_templates.open_use("bolmeli_dolap")
    dialog = window.own_templates.dialog
    walls = [dialog.where.itemData(i) for i in range(dialog.where.count())]
    assert walls == ["auto", 1, "free"]
    dialog.where.setCurrentIndex(1)
    assert dialog.args()["wall"] == 1 and "placement" not in dialog.args()
    assert dialog.position_row.isHidden() and not dialog.elevation.isHidden()
    dialog.where.setCurrentIndex(2)
    dialog.position["x"].setValue(2500)
    assert dialog.args()["placement"] == {"x": 2500, "y": 0, "z": 0, "rotation": 0}
    dialog.refresh()
    assert dialog.placement["x"] == 2500


def test_the_library_dialog_renames_duplicates_deletes_and_shares(window, monkeypatch, tmp_path):
    from mobilya.ui import own_templates as ui
    _save(window)
    window.own_templates.open_manage()
    dialog = window.own_templates.dialog
    assert dialog.list.count() == 1 and not dialog.list.item(0).icon().isNull()
    assert "Bölmeli dolap" in dialog.details.text() and "Raf sayısı" in dialog.details.text()
    monkeypatch.setattr(ui.QInputDialog, "getText", staticmethod(lambda *args, **kwargs: ("Gardırop 2 bölme", True)))
    dialog.rename()
    assert dialog.list.item(0).text().startswith("Gardırop 2 bölme")
    dialog.duplicate()
    assert dialog.list.count() == 2 and dialog.current_key() == "bolmeli_dolap_2"
    assert [data for _, data in _own_items(window)][1:3] == ["own:bolmeli_dolap", "own:bolmeli_dolap_2"]
    target = tmp_path / "paylas.json"
    dialog.export_file(str(target))
    assert target.is_file()
    dialog.delete(confirm=False)
    dialog.list.setCurrentRow(0)
    dialog.delete(confirm=False)
    assert dialog.list.count() == 0 and _own_items(window)[1][1] == "own:__save__"
    assert dialog.details.text() == tr("No own template yet: build a cabinet with bound parts, then 'Save as "
                                       "template…'.")
    dialog.import_file(str(target))
    assert dialog.list.count() == 2


def test_the_bound_part_page_saves_and_adds_a_box_of_faces(window):
    choice = window.solid.type_choice
    choice.setCurrentIndex(choice.findData("bound"))
    controller = window.own_templates
    assert not controller.menu_button.isHidden() and controller.save_action.isEnabled()
    assert controller.menu_button.parentWidget() is window.bound.page                # in the page's own button row
    assert window.bound.page.minimumSizeHint().width() <= 420
    controller.box_action.trigger()
    dialog = controller.dialog
    dialog.size["width"].setValue(900)
    count = len(window.cad.transactions)
    assert dialog.create()
    assert window.cad.transactions[count:] == ["Create box of faces"]
    assert window.project["face_boxes"][0]["size"] == [900, 2000, 600]
    window.bound._scene_changed()
    labels = [window.bound.start.object.itemText(i) for i in range(window.bound.start.object.count())]
    assert tr("Box of faces {number}", number=1) in labels                   # its faces are in the lists


def test_a_design_against_the_room_is_kept_in_a_box_of_faces(window):
    window.cad.create_room(window.document, preset("u", (2400, 3600, 2400), height=2600).to_json())
    session = _session(window)
    face = lambda role, side, gap=0: {"face": F("Room", role, side), "gap": gap}        # noqa: E731
    session.execute("bound_create", {"spec": {
        "layout": {"mode": "face", "start": face("wall_2", "-y", 600)},
        "a": {"first": face("wall_1", "-y"), "second": face("wall_3", "-y")},
        "b": {"first": face("floor", "+z"), "second": face("ceiling", "-z")}}, "label": "Niş bölmesi"})
    window.refresh()
    window.bound.selected = window.project["bound"][-1]["name"]
    window.solid.type_choice.setCurrentIndex(window.solid.type_choice.findData("bound"))
    window.own_templates.open_save()
    dialog = window.own_templates.dialog
    dialog.scope.setCurrentIndex(dialog.scope.findData([window.bound.selected]))
    dialog.name_input.setText("Niş bölmesi")
    assert dialog.check_label.text().startswith("⚠") and not dialog.box_check.isHidden()
    dialog.box_check.setChecked(True)
    assert dialog.check_label.text().startswith("✓"), dialog.check_label.text()
    assert dialog.save()
    from mobilya.services import own_templates as service
    assert service.own(window.settings.data_dir)[0].host == "box"
