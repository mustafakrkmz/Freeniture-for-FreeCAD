"""November 2026: shelves on Rafix connectors and hidden supports (holes, hardware, CNC), the handle models with the
drawers' own handle (holes, 3D, hardware), and the form's Shelves and uprights and Accessories steps."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import RAFIX_CENTRE, drilling_plan, rafix_depth
from mobilya.domain.fittings import fittings
from mobilya.domain.hardware import drilling_notes, hardware
from mobilya.services.drilling_export import DrilledCabinet, face_dxf, read_dxf_entities
from mobilya.services.horizontal_cnc import horizontal_jobs


def _holes(cabinet, purpose, role=None):
    return [h for h in drilling_plan(cabinet).holes if h.purpose == purpose and (role is None or h.role == role)]


def test_a_rafix_shelf_has_its_housings_on_the_bolts_rows_and_the_cnc_drills_them():
    cabinet = Cabinet(shelf_count=1, shelf_support="rafix")
    shelf = next(p for p in cabinet.parts() if p.role == "shelf_01")
    housings = _holes(cabinet, "rafix_housing", "shelf_01")
    bolts = _holes(cabinet, "rafix_bolt", "left")
    assert len(housings) == 4 and len(bolts) == 2 and not _holes(cabinet, "shelf_pin")
    side = shelf.position[0] - 1.0                                  # the side panel's face (1 mm shelf play)
    assert {round(shelf.position[0] + h.origin[0] - side, 1) for h in housings if h.origin[0] < 100} == {RAFIX_CENTRE}
    assert {h.origin[1] for h in housings} == {b.origin[1] for b in bolts}          # on the bolts' rows
    assert all(h.face == "Z-" and h.diameter == 20 and h.depth == rafix_depth(18) == 13.7 for h in housings)
    assert all(b.origin[2] == pytest.approx(shelf.position[2] + 9) for b in bolts)  # half the shelf's thickness
    assert {i.key: i.quantity for i in hardware(cabinet) if i.key.startswith("rafix")} == \
        {"rafix_20_housing": 4, "rafix_20_bolt": 4}
    assert any("Rafix" in note for note in drilling_notes(cabinet))
    entry = DrilledCabinet.of("R", cabinet)
    view = next(v for v in entry.plan.face_views("shelf_01") if v.face == "Z-")
    assert "DRILL_D20_Z13_7" in {e["8"] for e in read_dxf_entities(face_dxf(view))}


def test_hidden_supports_go_into_the_shelf_ends_and_to_horizontal_drilling():
    cabinet = Cabinet(shelf_count=1, shelf_support="hidden")
    ends = _holes(cabinet, "hidden_support_shelf", "shelf_01")
    assert sorted(h.face for h in ends) == ["X+", "X+", "X-", "X-"] and all(h.diameter == 8 for h in ends)
    assert len(_holes(cabinet, "hidden_support", "right")) == 2
    assert {i.key: i.quantity for i in hardware(cabinet)}["hidden_support_8"] == 4
    bores = [b for job in horizontal_jobs([DrilledCabinet.of("H", cabinet)]) for b in job.bores
             if b.diameter == 8 and b.depth == 30]
    assert len(bores) == 4 and all(b.depth == 30 and b.below == 9 for b in bores)    # at half the shelf's thickness


def test_a_thin_shelf_is_told_and_an_l_corner_keeps_pins_or_fixed():
    thin = drilling_plan(Cabinet(shelf_count=1, shelf_support="rafix", panel_thickness=15))
    assert any(i.code == "support_thin" for i in thin.issues)
    assert Cabinet(corner_type="l_shape", shelf_support="hidden").shelf_support == "pins"
    own = Cabinet(shelf_count=2, overrides=("shelf_01/support=rafix",))
    assert own.shelf_kind("shelf_01") == "rafix" and own.shelf_kind("shelf_02") == "pins"


DRAWERS = dict(door_count=2, drawer_count=1, drawer_height=180)


def test_doors_and_drawers_get_their_own_handle_models():
    cabinet = Cabinet(**DRAWERS, handle_model="bow", handle_finish="gold", drawer_handles="own",
                      drawer_handle_model="cup", drawer_handle_spacing=96, drawer_handle_position="top")
    assert cabinet.handle_choice("door_1")[:2] == ("bar", 128) and cabinet.handle_choice("drawer_1_face")[:2] == \
        ("bar", 96)
    assert cabinet.handle_of("door_1") == ("bow", "gold") and cabinet.handle_of("drawer_1_face") == ("cup", "")
    handles = {f.host: f for f in fittings(cabinet) if f.key.endswith("::handle")}
    assert handles["door_1"].finish == "gold" and handles["drawer_1_face"].finish == "black_metal"
    assert any(s.kind == "cone" for s in handles["door_1"].solids)            # the bow's tapered ends
    items = {i.key: i for i in hardware(cabinet)}
    assert items["handle_bow_128_gold"].quantity == 2 and items["handle_cup_96"].quantity == 1
    assert "handle_128" not in items
    assert any("96 mm" in note for note in drilling_notes(cabinet))          # the drawers' own handle


def test_handle_settings_have_one_way_to_be_written():
    usual = Cabinet(**DRAWERS, handle_model="rail", handle_finish="steel")
    assert (usual.handle_model, usual.handle_finish) == ("", "")
    assert {i.key for i in hardware(usual)} >= {"handle_128"}                  # the price list's old key
    assert Cabinet(handle_type="knob", handle_model="rail").handle_model == ""  # the kind said wins
    assert Cabinet(drawer_handles="own", drawer_handle_model="mushroom").drawer_handle_spacing == 0
    same = Cabinet(drawer_handles="same", drawer_handle_model="cup", drawer_handle_spacing=96)
    assert (same.drawer_handle_model, same.drawer_handle_spacing) == ("", 128)
    with pytest.raises(ValueError, match="nope"):
        Cabinet(handle_model="nope")


# --- the panel ------------------------------------------------------------------------------------------------------
from tests.test_panel_compact import qt_app, window  # noqa: E402,F401 - shared fixtures


def test_the_steps_shelves_and_accessories_in_the_form(window):
    from mobilya.i18n import tr
    form = window.form
    assert form.sections[2].title == tr("Shelves and uprights") and form.step("accessories").title == tr("Accessories")
    assert form.sections[3].title == tr("Doors and drawers") and form.step("joints").number == 7
    form.set_spec(Cabinet(**DRAWERS, shelf_count=2))
    form.choices["shelf_support"].setCurrentIndex(form.choices["shelf_support"].findData("rafix"))
    assert form.spec().shelf_support == "rafix" and "Ø20" in form.shelf_support_note.text()
    form.handle_gallery.button("t_knob").click()
    spec = form.spec()
    assert (spec.handle_type, spec.handle_model, spec.handle_spacing) == ("knob", "t_knob", 0)
    form.choices["drawer_handles"].setCurrentIndex(form.choices["drawer_handles"].findData("own"))
    assert form.row_visible("drawer_handle_model")
    form.drawer_handle_gallery.button("slim").click()
    form.drawer_handle_input.setCurrentIndex(form.drawer_handle_input.findData(320))
    spec = form.spec()
    assert (spec.drawer_handles, spec.drawer_handle_model, spec.drawer_handle_spacing) == ("own", "slim", 320)
    form.set_spec(spec)                                                 # loads back as it was
    assert form.spec() == spec


def test_the_apply_button_waits_while_the_form_differs(window):
    window.form.set_spec(Cabinet(**DRAWERS))
    window.create_cabinet()
    assert window.update_button.objectName() == "applyIdle"
    window.inputs["width"].setValue(900)
    window._form_changed()
    assert window.update_button.objectName() == "apply" and window.update_button.isEnabled()
