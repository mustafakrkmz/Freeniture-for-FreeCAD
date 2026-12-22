"""Stage K in the panel: a beginner plans a kitchen with the 'Room and appliances' step (in-memory model)."""
import json
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya.ui import fields
from mobilya.ui.qt import QApplication, QMessageBox, QTest, Qt

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.kitchen import attachment
from mobilya.settings import Settings
from mobilya.ui.app import MobilyaApp
from tests.helpers import pdf_page_count
from tests.kitchen_fakes import MemoryCad


@pytest.fixture(scope="module")
def qt_app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(qt_app, tmp_path):
    w = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=MemoryCad())
    yield w
    w._catalog_dirty = False
    for widget in (w.panel, w.outputs):
        widget.close()
        widget.deleteLater()


def click(button) -> None:
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)


def room_mode(window):
    choice = window.types.type_choice
    choice.setCurrentIndex(choice.findData("room"))
    return window.kitchen


def log(window) -> str:
    return window.log.toPlainText()


def build_room(window, shape="l", lengths=(3000, 2400)):
    kitchen = room_mode(window)
    kitchen.shape.setCurrentIndex(kitchen.shape.findData(shape))
    for (field, *_), length in zip(kitchen.wall_rows, lengths):
        field.box.setValue(length)
    click(kitchen.room_button)
    return kitchen


def add_appliance(kitchen, kind, key=None, variant=None):
    kitchen.kind_buttons[kind].click()
    if key:
        kitchen.type_choice.setCurrentIndex(kitchen.type_choice.findData(key))
    if variant:
        kitchen.variant_choice.setCurrentIndex(kitchen.variant_choice.findData(variant))
    click(kitchen.add_appliance_button)


def test_room_and_appliances_is_a_third_choice_that_stays_out_of_the_way(window):
    choice = window.types.type_choice
    # Stage BP1 adds the bound parts as the third choice.
    assert [choice._data[i] for i in range(choice.count())] == ["cabinet", "room", "bound"]
    assert choice.buttons()[1].text() == "Mutfak"
    assert window.kitchen.page.isHidden() and not window.cabinet_page.isHidden()
    kitchen = room_mode(window)
    assert not kitchen.page.isHidden() and window.cabinet_page.isHidden()
    assert window.tabs.currentWidget() is kitchen.tab and window.tabs.tabText(window.tabs.indexOf(kitchen.tab)) == "Oda"
    # Without a room nothing else asks for attention: openings wait for the room, checks have nothing to say.
    assert not kitchen.add_buttons["window"].isEnabled()
    assert kitchen.check_list.item(0).text() == "✓ Henüz kontrol edilecek bir şey yok."
    choice.setCurrentIndex(choice.findData("cabinet"))
    assert kitchen.page.isHidden() and not window.cabinet_page.isHidden()
    assert not window.form.row_visible("wall")          # no room: the position step is unchanged


def test_beginner_draws_an_l_shaped_room_with_two_lengths(window):
    kitchen = room_mode(window)
    kitchen.shape.setCurrentIndex(kitchen.shape.findData("l"))
    assert kitchen.wall_rows[1][0].isVisibleTo(kitchen.page) or not kitchen.wall_rows[1][0].isHidden()
    assert kitchen.wall_rows[2][0].isHidden()
    kitchen.wall_rows[0][0].box.setValue(3000)
    kitchen.wall_rows[1][0].box.setValue(2400)
    assert kitchen.room_button.text() == "Odayı oluştur" and kitchen.room_button.isEnabled()
    click(kitchen.room_button)
    assert window.cad.transactions == ["Create room"]
    room = kitchen.room()
    assert [w.length for w in room.walls] == [3000, 2400] and room.shape == "l"
    assert "Oda oluşturuldu." in log(window)
    assert kitchen.sections[1].summary == "L · 3000 + 2400 mm"
    assert not kitchen.room_button.isEnabled()        # nothing changed since
    # The cabinet form now places cabinets against the walls.
    assert window.form.row_visible("wall") and not window.form.row_visible("x")


def test_openings_take_a_few_fields_and_stay_on_their_wall(window):
    kitchen = build_room(window)
    kitchen.opening_wall.setCurrentIndex(kitchen.opening_wall.findData(2))
    click(kitchen.add_buttons["window"])
    room = kitchen.room()
    (window_,) = room.openings
    assert (window_.kind, window_.wall, window_.width, window_.elevation) == ("window", 2, 1200, 1000)
    assert kitchen.opening_list.count() == 1 and kitchen.selected_opening == window_.id
    # The width box stops at the wall; the position box at what is left of it.
    boxes = kitchen.opening_boxes
    boxes["width"].setValue(5000)
    assert boxes["width"].value() == 2400 and boxes["position"].maximum() == 0
    boxes["width"].setValue(900)
    boxes["position"].setValue(300)
    assert kitchen.opening_apply.isEnabled()
    click(kitchen.opening_apply)
    assert kitchen.room().openings[0].width == 900 and kitchen.room().openings[0].position == 300
    # A door asks for its hinge side and the way it opens; a column for its depth.
    click(kitchen.add_buttons["door"])
    assert not kitchen.opening_hinge.isHidden() and kitchen.room().openings[1].kind == "door"
    kitchen.other_kind.setCurrentIndex(kitchen.other_kind.findData("socket"))
    click(kitchen.add_other)
    assert kitchen.room().openings[-1].kind == "socket"
    click(kitchen.opening_delete)
    assert [o.kind for o in kitchen.room().openings] == ["window", "door"]
    # A wall cannot be made shorter than the openings on it.
    assert kitchen.wall_rows[1][0].box.minimum() >= max(o.span()[1] for o in kitchen.room().openings if o.wall == 2)


def test_appliances_are_placed_on_the_walls_with_their_cabinets(window):
    kitchen = build_room(window)
    add_appliance(kitchen, "fridge", "fridge_builtin_178")
    add_appliance(kitchen, "dishwasher")
    add_appliance(kitchen, "oven")
    add_appliance(kitchen, "hob")
    add_appliance(kitchen, "sink")
    models = window.project["cabinets"]
    room = kitchen.room()
    labels = [m["label"] for m in models]
    assert labels == ["Buzdolabı dolabı 1", "Bulaşık makinesi 1", "Fırın dolabı 1", "Evye dolabı 1"], labels
    assert [attachment(room, m).offset for m in models[:3]] == [0, 600, 1200]
    oven = Cabinet(**models[2]["parameters"])
    assert oven.cutout == "hob" and oven.cutout_appliance == "hob_60"    # the hob went into the oven's worktop
    assert window.cad.transactions.count("Resize cabinet") == 1
    sink = Cabinet(**models[3]["parameters"])
    assert sink.cutout == "sink" and attachment(room, models[3]).wall == 1
    kinds = [kitchen.appliance_table.item(r, 2).text() for r in range(kitchen.appliance_table.rowCount())]
    assert kinds == ["Ankastre buzdolabı, 178 cm niş", "Tam ankastre bulaşık makinesi 60 cm", "Ankastre fırın 60 cm",
                     "Ocak 60 cm", "Tek gözlü evye"]
    # The checks speak plainly: the dishwasher is far from the sink, the hob has no hood.
    messages = [kitchen.check_list.item(i).text() for i in range(kitchen.check_list.count())]
    assert any("bulaşık makinesi evyeden" in m for m in messages)
    assert any("davlumbaz yok" in m for m in messages)


def test_a_hob_or_a_sink_only_goes_where_it_fits(window):
    kitchen = build_room(window, "single", (3600,))
    kitchen.kind_buttons["sink"].click()
    kitchen.type_choice.setCurrentIndex(kitchen.type_choice.findData("sink_double"))
    hosts = [kitchen.host_choice.itemData(i) for i in range(kitchen.host_choice.count())]
    assert hosts == [""]                       # nothing in the project yet: a new cabinet is made for it
    click(kitchen.add_appliance_button)
    sink = Cabinet(**window.project["cabinets"][0]["parameters"])
    assert sink.width == 900 and sink.cutout_width == 860       # wide enough for the double sink
    add_appliance(kitchen, "oven")
    kitchen.kind_buttons["sink"].click()
    hosts = [kitchen.host_choice.itemText(i) for i in range(kitchen.host_choice.count())]
    assert hosts == ["Ona yeni bir dolap"]     # never a sink over the oven


def test_fit_to_wall_adds_the_filler_in_one_step(window):
    kitchen = build_room(window, "single", (1837,))
    room_mode(window).set_mode("cabinet")
    window.types.type_choice.setCurrentIndex(0)
    window.preset_selector.setCurrentIndex(window.preset_selector.findData("kitchen_base"))
    window.apply_preset()
    for _ in range(3):
        window._enter_create_mode()
        click(window.create_button)
    kitchen = room_mode(window)
    (finding,) = kitchen.findings
    assert finding.code == "fit_filler" and kitchen.fix_all_button.isEnabled()
    click(kitchen.fix_all_button)
    assert window.cad.transactions[-1] == "Fit run to wall"
    assert "Duvarda 37 mm boşluk kalıyor: 'Dolap 3' dolabının sağına 37 mm dolgu eklendi." in log(window)
    assert Cabinet(**window.project["cabinets"][2]["parameters"]).filler_right == 37
    assert kitchen.findings == [] and kitchen.check_list.item(0).text() == "✓ Mutfakta sorun bulunmadı."


def test_cabinets_follow_the_room_when_a_wall_changes(window):
    kitchen = build_room(window)
    for _ in range(6):
        add_appliance(kitchen, "dishwasher")
    on_second = [m for m in window.project["cabinets"] if attachment(kitchen.room(), m).wall == 2]
    assert on_second
    kitchen.wall_rows[0][0].box.setValue(3600)
    assert kitchen.room_button.isEnabled() and kitchen.room_button.text() == "✓ Oda değişikliklerini uygula"
    click(kitchen.room_button)
    assert window.cad.transactions[-1] == "Change room"
    room = kitchen.room()
    for model in window.project["cabinets"]:
        assert attachment(room, model) is not None, model["label"]
    assert min(m["placement"]["x"] for m in window.project["cabinets"] if m["placement"]["rotation"] == 270) > 3000


def test_the_room_form_follows_undo_until_the_user_types(window):
    kitchen = build_room(window, "single", (3600,))
    window.cad.documents[window.document]["room"]["walls"][0]["length"] = 3000.0    # e.g. FreeCAD's Undo
    window.refresh()
    assert kitchen.wall_rows[0][0].box.value() == 3000 and not kitchen.room_button.isEnabled()
    kitchen.wall_rows[0][0].box.setValue(3300)
    window.cad.documents[window.document]["room"]["walls"][0]["length"] = 2800.0
    window.refresh()
    assert kitchen.wall_rows[0][0].box.value() == 3300 and kitchen.room_button.isEnabled()   # typed values stay


def test_a_room_changed_in_freecad_can_be_rebuilt(window):
    kitchen = build_room(window, "single", (3600,))
    assert not kitchen.room_button.isEnabled()
    window.cad.documents[window.document]["stale"] = True       # someone edited RoomSpec in FreeCAD
    window.refresh()
    assert "Duvarlar güncel değil" in log(window) and kitchen.room_button.isEnabled()
    click(kitchen.room_button)
    assert window.cad.transactions[-1] == "Change room" and not kitchen.room_button.isEnabled()


def test_the_position_step_offers_the_walls(window):
    kitchen = build_room(window)
    window.types.type_choice.setCurrentIndex(0)
    form = window.form
    assert form.row_visible("wall") and form.wall() == "auto"
    assert not form.row_visible("x") and not form.row_visible("rotation")
    window.preset_selector.setCurrentIndex(window.preset_selector.findData("kitchen_base"))
    window.apply_preset()
    form.wall_choice.setCurrentIndex(form.wall_choice.findData(2))
    click(window.create_button)
    model = window._selected_model()
    assert attachment(kitchen.room(), model).wall == 2 and model["placement"]["rotation"] == 270
    # The selected cabinet shows its wall and its distance; typing another distance moves it.
    assert form.wall() == 2 and form.row_visible("wall_offset") and form.wall_offset.value() == 0
    form.wall_offset.setValue(500)
    assert window.form_is_dirty()
    click(window.update_button)
    assert attachment(kitchen.room(), window._selected_model()).offset == 500
    form.wall_choice.setCurrentIndex(form.wall_choice.findData("free"))
    assert form.row_visible("x") and form.row_visible("rotation")


def test_the_form_keeps_the_appliance_of_a_unit(window):
    kitchen = build_room(window, "single", (3600,))
    add_appliance(kitchen, "oven", variant="tall")
    add_appliance(kitchen, "dishwasher")
    window.types.type_choice.setCurrentIndex(0)
    oven_model, slot_model = window.project["cabinets"]
    window.select_cabinet(oven_model["name"])
    form = window.form
    assert form.row_visible("niche_heights") and form.row_visible("niche_bottom")
    assert "Fırın" in form.unit_note.text()
    assert window._spec() == Cabinet(**oven_model["parameters"])      # nothing is lost on Apply
    assert not window.form_is_dirty()
    window.select_cabinet(slot_model["name"])
    assert window._spec() == Cabinet(**slot_model["parameters"])
    assert all(form.sections[i].isHidden() for i in (2, 3, 4, 5))
    assert [s.number for s in form.sections if not s.isHidden()] == [1, 2, 3, 4, 5]
    assert form.row_visible("appliance_front") and form.appliance_front.isChecked()
    form.appliance_front.setChecked(False)
    assert window._spec().door_count == 0 and window._spec().plinth_height == 0


def test_a_ready_kitchen_in_one_step(window, monkeypatch):
    kitchen = room_mode(window)
    click(kitchen.template_buttons["straight_36"])
    assert window.cad.transactions == ["Create kitchen"]
    assert len(window.project["cabinets"]) == 10 and kitchen.room() is not None
    assert kitchen.findings == []
    assert kitchen.view_choice.count() == 2         # plan and wall 1
    # A second template goes into a new project when the user agrees.
    monkeypatch.setattr(fields, "ask", lambda *a, **k: True)
    first = window.document
    click(kitchen.template_buttons["l_30_23"])
    assert window.document != first and len(window.cad.documents) == 2
    assert len(kitchen.room().walls) == 2 and kitchen.findings == []


def test_room_drawing_and_appliance_list_files(window, tmp_path):
    kitchen = room_mode(window)
    click(kitchen.template_buttons["l_30_23"])
    target = tmp_path / "oda.pdf"
    kitchen.export_pdf_path(target)
    assert pdf_page_count(target) == (3, True)       # plan + two walls, A4 landscape
    kitchen.export_csv_path(tmp_path / "cihazlar.csv")
    lines = (tmp_path / "cihazlar.csv").read_text(encoding="utf-8-sig").splitlines()
    assert lines[0] == "unit;unit_id;appliance;kind;mount;size_mm;fit;note" and len(lines) == 7
    kitchen.export_pdf_path(target)                  # never overwritten
    assert "zaten var" in log(window)


def test_the_appliance_catalogue_is_editable_and_kept_locally(window):
    kitchen = room_mode(window)
    table = kitchen.catalogue
    row = next(r for r in range(table.rowCount()) if table.item(r, 0).data(Qt.ItemDataRole.UserRole) == "oven_60")
    table.item(row, 5).setText("598")
    QApplication.processEvents()
    assert window.catalog.appliance("oven_60").niche_default == 598 and window._catalog_dirty
    table.setCurrentCell(row, 0)
    click(kitchen.copy_type_button)
    QApplication.processEvents()
    assert window.catalog.appliance("oven_own_1").title == "Ankastre fırın 60 cm (benim)"
    click(kitchen.save_types_button)
    stored = json.loads(window.settings.catalog_overrides.read_text(encoding="utf-8"))["appliances"]
    assert {a["key"] for a in stored} == {"oven_60", "oven_own_1"}
    table.item(row, 1).setText("abc")
    QApplication.processEvents()
    assert "Bir ölçü girin" in log(window) and window.catalog.appliance("oven_60").width == 595


def test_deleting_the_room_keeps_the_cabinets(window, monkeypatch):
    kitchen = room_mode(window)
    click(kitchen.template_buttons["straight_36"])
    monkeypatch.setattr(fields, "ask", lambda *a, **k: True)
    click(kitchen.delete_room_button)
    assert kitchen.room() is None and len(window.project["cabinets"]) == 10
    assert "dolaplar yerinde kaldı" in log(window)
    assert not window.form.row_visible("wall")


def test_a_room_drawn_after_the_cabinets_puts_wall_1_behind_them(window):
    window.preset_selector.setCurrentIndex(window.preset_selector.findData("kitchen_base"))
    window.apply_preset()
    for _ in range(2):
        window._enter_create_mode()
        click(window.create_button)
    assert [m["placement"]["y"] for m in window.project["cabinets"]] == [0, 0]
    kitchen = build_room(window, "single", (3000,))
    room = kitchen.room()
    assert room.origin == (0, 560)
    assert [attachment(room, m).offset for m in window.project["cabinets"]] == [0, 600]
    assert [f.code for f in kitchen.findings] == ["fit_space"]      # 1800 mm still free: add cabinets


def test_the_room_drawing_has_a_page_for_every_wall_with_something_on_it(window, tmp_path):
    kitchen = build_room(window, "u", (2400, 3000, 2400))
    add_appliance(kitchen, "fridge", "fridge_free_60")
    kitchen.export_pdf_path(tmp_path / "u.pdf")
    assert pdf_page_count(tmp_path / "u.pdf") == (2, True)          # the plan and wall 1 (the others are empty)
    kitchen.opening_wall.setCurrentIndex(kitchen.opening_wall.findData(3))
    click(kitchen.add_buttons["door"])
    kitchen.export_pdf_path(tmp_path / "u2.pdf")
    assert pdf_page_count(tmp_path / "u2.pdf") == (3, True)


def test_an_appliance_that_cannot_be_built_is_explained_not_raised(window):
    kitchen = build_room(window, "single", (3600,))
    window.types.type_choice.setCurrentIndex(0)
    window.preset_selector.setCurrentIndex(window.preset_selector.findData("kitchen_base"))
    window.apply_preset()
    window.inputs["height"].setValue(720)                # a low base run: no 600 mm oven niche fits
    click(window.create_button)
    kitchen = room_mode(window)
    kitchen.kind_buttons["oven"].click()
    kitchen.variant_choice.setCurrentIndex(kitchen.variant_choice.findData("base"))
    assert kitchen.appliance_note.text().startswith("⚠ Bu mutfaktaki dolap sırasının ölçüleriyle yapılamıyor")
    assert not kitchen.add_appliance_button.isEnabled()
    add_appliance(kitchen, "dishwasher")                # later changes still refresh the panel
    assert len(window.project["cabinets"]) == 2
    kitchen.kind_buttons["oven"].click()
    assert kitchen.variant_choice.currentData() == "base"   # a new kind starts from its first variant


def test_editing_an_opening_keeps_the_fields_it_does_not_show(window):
    kitchen = build_room(window, "single", (3600,))
    kitchen.other_kind.setCurrentIndex(kitchen.other_kind.findData("boxout"))
    click(kitchen.add_other)
    assert not kitchen.opening_apply.isEnabled()         # nothing changed
    kitchen.opening_boxes["position"].setValue(100)
    click(kitchen.opening_apply)
    boxout = kitchen.room().openings[0]
    assert boxout.position == 100 and boxout.height == 0      # still floor to ceiling
    click(kitchen.add_buttons["column"])
    assert not kitchen.opening_apply.isEnabled()


def test_the_form_has_one_done_hint_and_modes_never_show_two_pages(window):
    from mobilya.ui.qt import QLabel
    shown = lambda: [s for s in window.form._order if not s.isHidden()]
    hints = lambda: [l for l in shown()[-1].body.findChildren(QLabel) if "Bitti" in l.text()]
    assert len(hints()) == 1
    for button in window.form._next_buttons[:3]:
        button.click()
    assert len(hints()) == 1
    kitchen = room_mode(window)
    assert not window.create_button.isEnabled() and not window.can("add")
    window.types.type_choice.setCurrentIndex(window.types.type_choice.findData("bound"))
    assert kitchen.page.isHidden() and not window.bound.page.isHidden()


def test_a_room_whose_data_cannot_be_read_can_be_rebuilt_or_deleted(window, monkeypatch):
    kitchen = build_room(window, "single", (3600,))
    cad = window.cad
    monkeypatch.setattr(cad, "inspect_room", lambda document: {"name": "Room", "label": "Oda", "spec": None,
                                                                "stale": True, "parts": []})
    window.refresh()
    assert kitchen.room() is None and kitchen.room_exists()
    assert kitchen.room_button.text() == "✓ Oda değişikliklerini uygula" and kitchen.room_button.isEnabled()
    assert kitchen.delete_room_button.isEnabled()
    monkeypatch.undo()
    click(kitchen.room_button)
    assert cad.transactions[-1] == "Change room" and kitchen.room() is not None
