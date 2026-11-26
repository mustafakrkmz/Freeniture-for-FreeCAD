"""Stage O2 "click to adjust" in plain pytest: what "This part" offers per kind, multi-select, ▲/▼ steps, native
FreeCAD edits kept as part exceptions, the marks on changed parts (cut list, report, drawings) and the panel itself
(against the in-memory FreeCAD stand-in: every action is one Undo step, refusals keep the model and say why)."""
from dataclasses import replace

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.overrides import Override
from mobilya.domain.presets import PRESETS_BY_KEY
from mobilya.i18n import tr
from mobilya.services import overrides as ov
from mobilya.services import part_editor as pe
from mobilya.services.cutlist import exception_marks, from_model, group_rows, is_marked
from tests.helpers import fake_model, model_at

TALL = Cabinet(width=800, height=2000, depth=560, plinth_height=80, door_count=2, shelf_count=4)
DRAWERS = Cabinet(width=600, height=820, depth=560, plinth_height=100, shelf_count=0, drawer_count=3)


@pytest.fixture(autouse=True)
def turkish():
    """The texts below are checked in Turkish, whatever an earlier test left."""
    from mobilya import i18n
    i18n.set_language("tr")


def z(cabinet: Cabinet, role: str) -> float:
    return next(p for p in cabinet.parts() if p.role == role).position[2]


def xy(cabinet: Cabinet, role: str) -> tuple[float, float]:
    return next(p for p in cabinet.parts() if p.role == role).position[:2]


# ------------------------------------------------------------------------------------------- the page
def test_a_clicked_object_stands_for_its_part():
    framed = ov.change(TALL, [("door_1", "style", "framed")])
    assert pe.target(TALL, "shelf_02::drilled") == pe.Target("shelf_02")
    assert pe.target(framed, "door_1_stile_l") == pe.Target("door_1")
    assert pe.target(framed, "door_1_stile_r::handle") == pe.Target("door_1", "handle")
    assert pe.target(DRAWERS, "drawer_2_face::handle") == pe.Target("drawer_2_face", "handle")
    assert pe.target(TALL, "door_1::glass") == pe.Target("door_1")
    assert pe.target(TALL, "base::leg_1") is None and pe.target(TALL, "nothing") is None
    # A shelf left out by an exception still has its page (to bring it back).
    assert pe.target(ov.set_value(TALL, "shelf_03", "deleted", True), "shelf_03") == pe.Target("shelf_03")


def test_every_kind_offers_its_actions_with_the_rule_beside_the_current_value():
    shelf = pe.describe(TALL, ["shelf_02"])
    assert shelf.kind == "shelf" and shelf.title == "Raf 2" and shelf.present
    assert [s.key for s in shelf.settings] == ["deleted", "support", "height", "inset", "ops", "shape", "name",
                                              "thickness", "material", "band_long", "band_short", "grain"]
    height = shelf.setting("height")
    assert height.step == 32 and height.step_exact == 32 and height.anchor == height.value == height.rule
    assert height.group == "part" and height.value_text == f"{z(TALL, 'shelf_02'):g} mm".replace(".", ",") and not height.changed
    door = pe.describe(TALL, ["door_1"])
    assert [s.key for s in door.settings] == ["deleted", "hinge_side", "hinge_angle", "hinge_system", "hinges", "style", "handle", "handle_align", "handle_offset",
                                             "handle_spacing", "handle_edge", "handle_end", "ops", "shape", "name",
                                             "material", "band_long", "band_short", "grain"]
    assert door.setting("handle_offset").step == 10 and door.setting("handle_offset").value_text == \
        tr("where the rule puts it")
    assert [c[0] for c in door.setting("style").choices] == ["slab", "framed", "glass"]
    front = pe.describe(DRAWERS, ["drawer_2_face"])
    # November 2026: a drawer of the block starts with its own front height.
    assert front.kind == "front" and [s.key for s in front.settings][:4] == ["front_height", "handle", "handle_align",
                                                                            "handle_offset"]
    board = pe.describe(TALL, ["left"])
    assert board.kind == "board" and [s.group for s in board.settings] == ["joints"] * 2 + ["machining", "shape", "part", "part"] + ["board"] * 4   # its connector, its housings to the other face
    handle = pe.describe(TALL, ["door_2"], focus="handle")
    assert handle.kind == "handle" and handle.title == "Kulp · Kapak 2"
    assert [s.key for s in handle.settings] == ["handle", "handle_align", "handle_offset", "handle_spacing",
                                               "handle_edge", "handle_end"]
    # Changed: the current value, the rule's beside it, the state.
    moved = ov.change(TALL, [("shelf_02", "rows", 2), ("door_1", "style", "glass")])
    height = pe.describe(moved, ["shelf_02"]).setting("height")
    assert height.changed and height.value == pytest.approx(z(TALL, "shelf_02") + 64)
    assert height.rule == pytest.approx(z(TALL, "shelf_02")) and height.rule_text == f"{z(TALL, 'shelf_02'):g} mm".replace(".", ",")
    page = pe.describe(moved, ["door_1"])
    assert page.changed and page.setting("style").value_text == tr("Glass door (framed, with a glass pane)")
    assert [row.text for row in page.exceptions] == ["Kapak 1: Camlı kapak (çerçeveli, ortası cam)"]


def test_several_parts_of_one_kind_change_together_and_mixed_kinds_share_only_the_common_settings():
    shelves = pe.describe(TALL, ["shelf_01", "shelf_02", "shelf_03"])
    assert shelves.title == "3 raf" and shelves.kind == "shelf"
    height = shelves.setting("height")
    assert height.various and height.value is None and height.step == 32 and not height.exact
    assert shelves.setting("support").value == "pins" and not shelves.setting("support").various
    doors = pe.describe(TALL, ["door_1", "door_2"])
    assert doors.title == "2 kapak" and doors.setting("hinge_side").various
    mixed = pe.describe(TALL, ["shelf_02", "left", "door_1"])
    assert mixed.kind == "mixed" and [s.key for s in mixed.settings] == ["ops", "shape", "name", "material", "band_long", "band_short",
                                                                         "grain"]
    assert mixed.setting("band_long").minimum == 0 and mixed.setting("band_long").maximum == 2
    with pytest.raises(ValueError, match="dolapta yok"):
        pe.describe(TALL, ["shelf_09"])


def test_a_left_out_part_offers_only_back_to_the_rule():
    spec = ov.set_value(TALL, "shelf_03", "deleted", True)
    page = pe.describe(spec, ["shelf_03"])
    assert not page.present and page.settings == () and page.changed
    changes, title = pe.reset_changes(spec, ["shelf_03"])
    assert changes == [("shelf_03", "deleted", None)] and title == "Reset part to the rule"
    assert ov.change(spec, changes) == TALL


def test_up_and_down_move_shelves_one_pin_row_and_handles_ten_mm():
    changes = pe.step_changes(TALL, ["shelf_01", "shelf_02"], "height", 1)
    assert changes == [("shelf_01", "height", pytest.approx(z(TALL, "shelf_01") + 32)),
                       ("shelf_02", "height", pytest.approx(z(TALL, "shelf_02") + 32))]
    moved = ov.change(TALL, changes)
    assert moved.overrides == (Override("shelf_01", "rows", 1), Override("shelf_02", "rows", 1))
    back = ov.change(moved, pe.step_changes(moved, ["shelf_01", "shelf_02"], "height", -1))
    assert back.overrides == ()                         # the rule's place again: no exception left
    assert pe.step_changes(TALL, ["door_1"], "handle_offset", -1, count=3) == [("door_1", "handle_offset", -30)]
    knobless = ov.set_value(TALL, "door_1", "handle", "none")
    with pytest.raises(ValueError, match="kulp yok"):
        pe.step_changes(knobless, ["door_1"], "handle_offset", 1)
    with pytest.raises(ValueError):
        pe.step_changes(TALL, ["shelf_01"], "material", 1)
    with pytest.raises(ValueError):
        pe.step_changes(TALL, ["shelf_01"], "height", 2)
    # A step that runs into the bottom is refused by the same check as every change.
    low = pe.step_changes(TALL, ["shelf_01"], "height", -1, count=20)
    with pytest.raises(ValueError):
        ov.change(TALL, low)


def test_back_to_the_rule_names_its_undo_step():
    spec = ov.change(TALL, [("shelf_02", "rows", 1), ("shelf_02", "material", "Meşe")])
    changes, title = pe.reset_changes(spec, ["shelf_02"], "height")
    assert changes == [("shelf_02", "rows", None)] and title == "Reset part to the rule"
    fewer = replace(spec, shelf_count=1)
    changes, title = pe.reset_changes(fewer, ["shelf_02"])
    assert {c[1] for c in changes} == {"rows", "material"} and title == "Remove part exception"


# ------------------------------------------------------------------------------------------- native edits
def test_a_native_shelf_move_is_offered_on_its_pin_row_or_fixed():
    rule = z(TALL, "shelf_02")
    on_row, = pe.capture(TALL, [pe.NativeEdit("shelf_02", "position", "z", rule + 64, rule)])
    assert on_row.part == "Raf 2" and "3B modelde" in on_row.text and on_row.sticky
    assert [p.changes for p in on_row.proposals] == [(("shelf_02", "height", pytest.approx(rule + 64)),)]
    assert ov.change(TALL, on_row.proposals[0].changes).overrides == (Override("shelf_02", "rows", 2),)
    between, = pe.capture(TALL, [{"role": "shelf_02", "what": "position", "axis": "z", "value": rule + 50,
                                  "rule": rule, "sticky": False}])
    assert len(between.proposals) == 2 and not between.sticky
    nearest, fixed = between.proposals
    assert nearest.changes == (("shelf_02", "height", pytest.approx(rule + 64)),)
    assert fixed.changes == (("shelf_02", "support", "fixed"), ("shelf_02", "height", pytest.approx(rule + 50)))
    built = ov.change(TALL, fixed.changes)
    assert built.shelf_fixed("shelf_02") and z(built, "shelf_02") == pytest.approx(rule + 50)
    # Into the next shelf: refused with the reason, nothing proposed.
    crash, = pe.capture(TALL, [pe.NativeEdit("shelf_02", "position", "z", z(TALL, "shelf_03") + 5, rule)])
    assert crash.proposals == () and crash.reason


def test_a_native_material_and_a_moved_handle_are_kept_and_other_edits_explained():
    found = pe.capture(TALL, [pe.NativeEdit("left", "material", value="Meşe", rule="Suntalam"),
                              pe.NativeEdit("door_1::handle", "position", "z", 40.0, 0.0),
                              pe.NativeEdit("right", "size", "x", 30.0, 18.0),
                              pe.NativeEdit("door_2::handle", "missing"),
                              pe.NativeEdit("bottom", "position", "x", 5.0, 18.0)])
    material, handle, size, missing, sideways = found
    assert material.proposals[0].changes == (("left", "material", "Meşe"),)
    assert handle.role == "door_1" and handle.proposals[0].changes == (("door_1", "handle_offset", 40.0),)
    assert "40 mm yukarı" in handle.text
    assert size.proposals == () and "saklayamaz" in size.reason
    assert missing.proposals[0].changes == (("door_2", "handle", "none"),)
    assert sideways.proposals == () and sideways.reason
    assert pe.capture(TALL, []) == []


# ------------------------------------------------------------------------------------------- marks
def test_marked_roles_follow_the_applied_exceptions():
    spec = ov.change(TALL, [("door_1", "style", "framed"), ("shelf_02", "rows", 1), ("shelf_04", "deleted", True)])
    roles = ov.marked_roles(spec)
    assert roles == {"door_1_stile_l", "door_1_stile_r", "door_1_rail_b", "door_1_rail_t", "door_1_panel", "shelf_02"}
    assert ov.marked_roles(TALL) == set()


def test_the_cut_list_marks_changed_parts_also_when_grouped():
    spec = ov.change(TALL, [("shelf_02", "rows", 1)])
    model = model_at(spec, label="Dolap 1")
    rows = from_model(model, "M1-D1")
    marks = exception_marks([model], rows)
    marked = [r.role for r in rows if is_marked(r, marks)]
    assert marked == ["shelf_02"]
    grouped = group_rows(rows)
    shelves = next(r for r in grouped if "Raf 2" in r.part_name)
    assert is_marked(shelves, marks)                    # four identical shelves, one of them moved
    plain = fake_model(TALL)
    assert exception_marks([plain], from_model(plain, "M1-D1")) == set()


@pytest.fixture(scope="module")
def qt_app():
    from mobilya.ui.qt import QApplication
    return QApplication.instance() or QApplication([])


def test_drawings_and_the_report_mark_changed_parts_with_a_legend(qt_app, tmp_path):
    from mobilya.services.project import analyze
    from mobilya.services.materials import load_catalog
    from mobilya.ui.drawings import _Frame
    from mobilya.ui.qt import QImage, QPainter, QRectF
    from mobilya.ui.report import build_document
    from tests.helpers import ROOT_CATALOG
    spec = ov.change(TALL, [("door_1", "style", "framed"), ("door_2", "handle", "knob"), ("shelf_02", "rows", 1)])
    image = QImage(800, 600, QImage.Format.Format_RGB32)
    painter = QPainter(image)
    frame = _Frame(QRectF(0, 0, 800, 600), (0, 800), (0, 2000))
    parts = list(spec.parts())
    try:
        _marks_counted(painter, frame, spec, parts)
    finally:
        painter.end()
    catalog = load_catalog(ROOT_CATALOG)
    with_marks = build_document(analyze([model_at(spec, label="Dolap 1")], catalog), {"label": "P"}).toHtml()
    without = build_document(analyze([model_at(TALL, label="Dolap 1")], catalog), {"label": "P"}).toHtml()
    assert "✎" in with_marks and "parçaya özel ayar" in with_marks
    assert "✎" not in without


def _marks_counted(painter, frame, spec, parts):
    from mobilya.ui.drawings import paint_exception_marks
    from mobilya.ui.qt import QRectF
    # With the fronts: one badge per door (the framed door's five parts are one door); the shelf is behind them.
    assert paint_exception_marks(painter, QRectF(0, 0, 800, 600), frame, spec, parts) == 2
    inside = [p for p in parts if p.group != "front"]
    assert paint_exception_marks(painter, QRectF(0, 0, 800, 600), frame, spec, inside, show_fronts=False) == 1
    assert paint_exception_marks(painter, QRectF(0, 0, 800, 600), frame, TALL, list(TALL.parts())) == 0


# ------------------------------------------------------------------------------------------- the panel
@pytest.fixture
def window(qt_app, tmp_path):
    from mobilya.settings import Settings
    from mobilya.ui.app import MobilyaApp
    from tests.kitchen_fakes import MemoryCad
    w = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=MemoryCad())
    w.panel.resize(420, 760)
    w.new_project()
    yield w
    w._catalog_dirty = False
    for widget in (w.panel, w.outputs):
        widget.close()
        widget.deleteLater()


def _cabinet(window, spec: Cabinet = TALL) -> str:
    window.form.set_spec(spec)
    window.create_cabinet()
    return window.selected


def _spec(window) -> Cabinet:
    return Cabinet(**window._selected_model()["parameters"])


def test_a_selected_cabinet_says_how_to_change_a_part_and_lists_its_parts(window):
    assert window.part_hint.isHidden()
    _cabinet(window)
    assert not window.part_hint.isHidden()
    assert window.part_hint_label.text() == "Bir parçayı değiştirmek için üzerine tıklayın."
    sections = dict(window.part_choices())
    assert list(sections) == ["Raflar", "Kapaklar", "Levhalar"]
    assert sections["Raflar"][0] == ("Bütün raflar", ["shelf_01", "shelf_02", "shelf_03", "shelf_04"])
    menu = window.build_part_menu()
    labels = [a.text() for a in menu.actions() if a.text()]
    assert "Raf 2" in labels and "Kapak 1" in labels and "Sol Yan" in labels
    next(a for a in menu.actions() if a.text() == "Raf 2").trigger()
    menu.deleteLater()
    assert window.part_page_open() and window.part_page.title.text() == "Raf 2"


def test_the_parts_of_the_page_are_shown_selected_in_the_3d_view(window):
    name = _cabinet(window)
    seen = []
    window.view_hooks["select"] = lambda document, owner, roles: seen.append((owner, tuple(roles)))
    window.show_part_page(["door_1"])                       # from the menu or the exceptions list: select it in 3D
    assert seen == [(name, ("door_1",))]
    window.select_parts(name, ["shelf_02"])                 # clicked in 3D: already selected there
    assert seen == [(name, ("door_1",))]
    window.part_page.buttons["up:height"].click()          # its objects are made anew: selected again
    assert seen[-1] == (name, ("shelf_02",))


def test_up_down_and_back_to_the_rule_are_one_undo_step_each(window):
    _cabinet(window)
    assert window.select_parts(window.selected, ["shelf_02::drilled"])
    page = window.part_page
    rule = z(TALL, "shelf_02")
    page.buttons["up:height"].click()
    assert window.cad.transactions[-1:] == ["Change part"]
    assert z(_spec(window), "shelf_02") == pytest.approx(rule + 32)
    assert window.part_page_open() and "reset:height" in page.buttons      # the page follows the model
    assert "Kural:" in page.status.text() or page.status.text().startswith("✓")
    page.buttons["up:height"].click()
    assert _spec(window).overrides == (Override("shelf_02", "rows", 2),) and len(window.cad.transactions) == 3
    page.buttons["reset:height"].click()
    assert window.cad.transactions[-1] == "Reset part to the rule" and _spec(window).overrides == ()
    assert "reset:height" not in page.buttons


def test_an_exact_value_applies_on_enter_and_a_wrong_one_is_refused_with_the_reason(window):
    from mobilya.ui.qt import QTest, Qt
    _cabinet(window)
    window.show_part_page(["shelf_02"])
    box = window.part_page.controls["height"]
    count = len(window.cad.transactions)
    box.setValue(z(TALL, "shelf_02") + 10)
    QTest.keyClick(box, Qt.Key.Key_Return)
    assert len(window.cad.transactions) == count                     # not on the pin row: nothing changed
    assert "32 mm" in window.part_page.status.text() and not window.part_page.status.isHidden()
    window.part_page.buttons["choice:support:fixed"].click()
    assert window.cad.transactions[-1] == "Change part" and _spec(window).shelf_fixed("shelf_02")
    box = window.part_page.controls["height"]
    box.setValue(1000)
    QTest.keyClick(box, Qt.Key.Key_Enter)
    assert z(_spec(window), "shelf_02") == 1000                       # a fixed shelf stands at any height
    assert window.part_page.buttons["reset:all"].text().startswith("↺")


def test_doors_handles_and_boards(window):
    _cabinet(window)
    window.show_part_page(["door_1"])
    count = len(window.cad.transactions)
    window.part_page.buttons["choice:hinge_side:right"].click()     # no upright on its right: refused, why
    assert len(window.cad.transactions) == count
    assert "menteşe" in window.part_page.status.text()
    window.part_page.buttons["choice:style:glass"].click()
    assert _spec(window).leaf("door_1").glass
    window.part_page.buttons["choice:style:glass"].click()            # already so: no Undo step
    assert len(window.cad.transactions) == count + 1
    assert window.select_parts(window.selected, ["door_2::handle"])
    page = window.part_page
    assert [s.key for s in page.page.settings] == ["handle", "handle_align", "handle_offset", "handle_spacing", "handle_edge", "handle_end"]
    page.buttons["down:handle_offset"].click()
    assert _spec(window).overrides_by_role()["door_2"] == {"handle_offset": -10}
    page.buttons["set:handle:none"].click()
    assert _spec(window).handle_choice("door_2")[0] == "none"
    window.show_part_page(["left"])
    picker = window.part_page.controls["material"]          # November 2026: a new name typed in the picker
    picker.setCurrentText("Meşe Kaplama")
    picker.search.returnPressed.emit()
    assert next(p for p in _spec(window).parts() if p.role == "left").material == "Meşe Kaplama"
    assert "choice:band_short:2" not in window.part_page.buttons          # the bands: in the edge band window
    opened = []
    window.open_edge_bands = lambda roles: opened.append(roles)
    window.part_page.bands_requested.disconnect()
    window.part_page.bands_requested.connect(window.open_edge_bands)
    window.part_page.buttons["bands"].click()
    assert opened == [("left",)]
    window.part_page.controls["name"].setCurrentText("Orta dikme")          # the part renamed, one Undo step
    window.part_page.buttons["keep:name"].click()                             # and kept on the saved names
    assert window.prefs.get("part_names") == ["Orta dikme"]
    window.part_page.buttons["apply:name"].click()
    assert next(p for p in _spec(window).parts() if p.role == "left").display_name == "Orta dikme"
    combo = window.part_page.controls["name"]
    assert [combo.itemText(i) for i in range(combo.count())] == ["Orta dikme"]   # offered on the rebuilt page
    window.part_page.buttons["keep:name"].click()                             # again: off the list
    assert window.prefs.get("part_names") == []
    assert window.part_page.groups["machining"].isChecked() is False         # machining starts folded


def test_several_parts_change_together_in_one_undo_step(window):
    _cabinet(window)
    assert window.select_parts(window.selected, ["shelf_01", "shelf_03::drilled", "shelf_04"])
    assert window.part_page.title.text() == "3 raf"
    count = len(window.cad.transactions)
    window.part_page.buttons["up:height"].click()
    assert len(window.cad.transactions) == count + 1
    assert {o.role for o in _spec(window).overrides} == {"shelf_01", "shelf_03", "shelf_04"}
    window.part_page.buttons["reset:all"].click()
    assert len(window.cad.transactions) == count + 2 and _spec(window).overrides == ()
    assert window.select_parts(window.selected, ["shelf_02", "left"])        # mixed: only the board settings
    assert {s.group for s in window.part_page.page.settings} == {"part", "machining", "shape", "board"}   # + name
    assert not window.select_parts(window.selected, ["base::leg_1"]) and not window.part_page_open()


def test_the_page_never_takes_unapplied_form_edits_and_closes_with_the_cabinet(window):
    name = _cabinet(window)
    window.form.inputs["width"].setValue(900)
    assert not window.select_parts(name, ["shelf_02"]) and not window.part_page_open()
    assert "Önce formdaki değişiklikleri" in window.message_label.text()
    window._load_selected()
    assert window.show_part_page(["shelf_02"])
    window.part_page.back_requested.emit()
    assert not window.part_page_open()
    window.show_part_page(["shelf_02"])
    window._enter_create_mode()
    assert not window.part_page_open()


def test_a_left_out_shelf_comes_back_from_its_page_and_the_exceptions_box_opens_pages(window):
    _cabinet(window)
    window.show_part_page(["shelf_03"])
    window.part_page.buttons["set:deleted"].click()
    assert "shelf_03" not in {p.role for p in _spec(window).parts()}
    assert window.part_page_open() and not window.part_page.page.present
    window.part_page.buttons["reset:all"].click()
    assert "shelf_03" in {p.role for p in _spec(window).parts()}
    window.close_part_page()
    window.change_parts([("door_2", "handle", "knob")])
    window.exceptions_box.open_buttons[0].click()
    assert window.part_page_open() and window.part_page.page.roles == ("door_2",)


def test_native_edits_are_offered_kept_rebuilt_or_dismissed(window):
    name = _cabinet(window)
    model = window.cad.documents[window.document]["cabinets"][name]
    rule = z(TALL, "shelf_02")
    model["native_edits"] = [{"role": "shelf_02", "what": "position", "axis": "z", "value": rule + 64, "rule": rule}]
    window.refresh()
    box = window.native_box
    assert not box.isHidden() and len(box.buttons) == 1 and not box.rebuild_button.isHidden()
    count = len(window.cad.transactions)
    box.buttons[0].click()
    assert window.cad.transactions[count:] == ["Change part"] and box.isHidden()
    assert _spec(window).overrides == (Override("shelf_02", "rows", 2),)
    # A material changed in FreeCAD: "Put it back by the rule" rebuilds in one step.
    window.cad.documents[window.document]["cabinets"][name]["native_edits"] = [
        {"role": "left", "what": "material", "value": "Meşe", "rule": "Suntalam"}]
    window.refresh()
    box.rebuild_button.click()
    assert window.cad.transactions[-1] == "Rebuild cabinet by its rules" and box.isHidden()
    # FreeCAD put the shelf back itself (expressions): the attempt is offered, "Leave it" forgets it.
    window.note_native_move(name, "shelf_01", (*xy(_spec(window), "shelf_01"), z(_spec(window), "shelf_01") + 32))
    window.refresh()
    assert not box.isHidden() and box.rebuild_button.isHidden()
    assert box.dismiss_button.text() == "Kuralın yaptığı gibi kalsın"
    box.dismiss_button.click()
    assert box.isHidden()
    window.note_native_move(name, "shelf_01", (*xy(_spec(window), "shelf_01"), z(_spec(window), "shelf_01")))  # nothing
    window.refresh()
    assert box.isHidden()


def test_changed_parts_are_marked_in_3d_and_the_switch_is_remembered(window, tmp_path):
    _cabinet(window, ov.change(TALL, [("shelf_02", "rows", 1)]))
    assert window.cad.marks[window.selected] == ["shelf_02"]
    window.exceptions_box.marks.setChecked(False)
    assert window.cad.marks[window.selected] == [] and window.prefs.get("mark_exceptions") is False
    window._fill_cutlist()
    assert not window.parts_table.isColumnHidden(window.parts_table.columnCount() - 1)
    marked = [window.parts_table.item(r, 0).text() for r in range(window.parts_table.rowCount())
              if window.parts_table.item(r, window.parts_table.columnCount() - 1).text()]
    assert marked == ["Raf 2"]


def test_the_page_fits_the_narrow_panel(window):
    _cabinet(window, PRESETS_BY_KEY["wardrobe"].cabinet())
    for roles, focus in ((["door_1"], ""), (["shelf_02"], ""), (["door_1", "door_2"], "handle"), (["left"], "")):
        window.show_part_page(roles, focus)
        assert window.part_page.minimumSizeHint().width() <= 400, roles


def test_a_door_page_is_compact_with_its_hinge_lines_in_a_list(window):
    """November 2026: the catalogues' hinge lines in one list beside their label, short words beside theirs, no
    "as the rule makes it" under every setting."""
    _cabinet(window)
    window.show_part_page(["door_1"])
    page = window.part_page
    combo = page.controls["hinge_system"]
    assert combo.count() == len(page.page.setting("hinge_system").choices) > 5
    assert not [name for name in page.buttons if name.startswith("choice:hinge_system:")]
    assert page.sizeHint().height() < 1550           # November 2026: + the folded "Shape" group
    assert page.buttons["choice:hinge_side:left"].text() == "Solda"
    count = len(window.cad.transactions)
    combo.setCurrentIndex(combo.findData("samet_star_110_48"))
    combo.activated.emit(combo.currentIndex())
    assert len(window.cad.transactions) == count + 1
    assert _spec(window).overrides_by_role()["door_1"]["hinge_system"] == "samet_star_110_48"
    assert window.part_page.buttons["reset:hinge_system"].isVisibleTo(window.part_page)


# ------------------------------------------------------------------------------------------- commands
@pytest.fixture
def session(tmp_path):
    from mobilya import api
    from mobilya.settings import Settings
    from tests.api_fakes import ApiCad
    cad = ApiCad()
    session = api.Session(cad, None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "O2"})
    session.execute("cabinet_create", {"spec": {"width": 800, "height": 2000, "depth": 560, "plinth_height": 80,
                                                "door_count": 2, "shelf_count": 4}, "label": "Uzun"})
    cad.transactions.clear()
    return session


def test_the_commands_describe_step_and_capture_like_the_panel(session):
    name = session.cabinets()[0]["name"]
    page = session.execute("part_describe", {"name": name, "roles": ["shelf_01", "shelf_02::drilled"]})
    assert page["kind"] == "shelf" and page["roles"] == ["shelf_01", "shelf_02"] and page["title"] == "2 raf"
    height = next(s for s in page["settings"] if s["key"] == "height")
    assert height["step"] == 32 and height["various"]
    handle = session.execute("part_describe", {"name": name, "role": "door_1::handle"})
    assert handle["kind"] == "handle" and [s["key"] for s in handle["settings"]] == ["handle", "handle_align", "handle_offset", "handle_spacing", "handle_edge", "handle_end"]
    answer = session.run("part_describe", {"name": name, "role": "base::leg_1"})
    assert not answer["ok"] and "kurallara uyar" in answer["error"]
    preview = session.execute("part_step", {"name": name, "roles": ["shelf_02"], "key": "height", "direction": 1},
                              dry_run=True)
    assert session.cad.transactions == [] and preview["changed"]
    session.execute("part_step", {"name": name, "roles": ["shelf_02"], "key": "height", "direction": 1, "count": 2})
    assert session.cad.transactions == ["Change part"]
    rows = session.execute("part_exceptions", {"name": name})["exceptions"]
    assert [(r["role"], r["key"], r["value"]) for r in rows] == [("shelf_02", "rows", 2)]
    refused = session.run("part_step", {"name": name, "roles": ["shelf_01"], "key": "height", "direction": -1,
                                        "count": 20})
    assert not refused["ok"] and session.cad.transactions == ["Change part"]
    session.cad.documents[session.document]["cabinets"][name]["native_edits"] = [
        {"role": "left", "what": "material", "value": "Meşe", "rule": "Suntalam"}]
    found = session.execute("part_native_edits", {"name": name})
    capture, = found["captures"]
    assert capture["proposals"][0]["changes"] == [{"role": "left", "key": "material", "value": "Meşe"}]
    session.execute("part_change", {"name": name, "changes": capture["proposals"][0]["changes"]})
    session.execute("cabinet_rebuild", {"name": name})
    assert session.cad.transactions == ["Change part", "Change part", "Rebuild cabinet by its rules"]
    assert session.execute("part_native_edits", {"name": name})["captures"] == []
