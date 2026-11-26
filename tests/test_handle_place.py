"""October 2026: a clicked handle aligned on its front (top, centre, bottom, by the rule), given its own bar (hole
spacing) and its distances from the edges; every handle of a cabinet aligned at once (the cabinet's handle position,
in the form and on the handle page); exact values out of range refused with the range (the profile width of a framed
door)."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import HANDLE_END, door_handle, drilling_plan, face_handle
from mobilya.domain.fittings import fittings
from mobilya.domain.hardware import hardware
from mobilya.services import overrides as ov
from tests.test_stage_bp1_gui import qt_app  # noqa: F401 (fixture)

BASE = Cabinet(width=800, height=720, depth=560, plinth_height=0, door_count=2, shelf_count=1)
DRAWERS = Cabinet(width=600, height=720, depth=560, plinth_height=0, door_count=0, shelf_count=0, drawer_count=3)


def _holes(cabinet, role):
    return sorted(h.origin for h in drilling_plan(cabinet).holes if h.purpose == "handle" and h.role.startswith(role))


def test_a_door_handle_aligned_longer_and_further_in():
    leaf = BASE.leaf("door_1")
    height = leaf.size[2]
    assert door_handle(BASE, leaf)[2] == pytest.approx(height - HANDLE_END - 64)      # a base door: at the top
    changed = ov.change(BASE, [("door_1", "handle_align", "centre"), ("door_1", "handle_spacing", 320),
                               ("door_1", "handle_edge", 60)])
    kind, spacing, centre, problem = door_handle(changed, changed.leaf("door_1"))
    assert (kind, spacing, centre, problem) == ("bar", 320, pytest.approx(height / 2), "")
    (x1, _, z1), (x2, _, z2) = _holes(changed, "door_1")
    assert x1 == x2 == pytest.approx(leaf.size[0] - 60) and z2 - z1 == pytest.approx(320)
    bar = next(f for f in fittings(changed) if f.key == "door_1::handle")
    assert bar.kind == "bar" and max(s.size[1] for s in bar.solids) == pytest.approx(320 + 2 * 12)  # the bar
    items = {item.key: item.quantity for item in hardware(changed)}
    assert items["handle_320"] == 1 and items["handle_128"] == 1          # door 2 keeps the cabinet's bar
    bottom = ov.change(changed, [("door_1", "handle_offset", 30)])
    bottom = ov.change(bottom, [("door_1", "handle_align", "bottom"), ("door_1", "handle_end", 40)])
    assert not any(o.key == "handle_offset" for o in bottom.overrides)   # aligned anew: its own move goes
    # 40 mm above the bottom edge, moved up as little as needed: no screw head against the bottom board behind it
    assert 40 + 160 < door_handle(bottom, bottom.leaf("door_1"))[2] < 40 + 160 + 20


def test_a_handle_setting_that_does_not_fit_is_refused_with_the_reason():
    with pytest.raises(ValueError, match="32"):
        ov.change(BASE, [("door_1", "handle_spacing", 100)])
    with pytest.raises(ValueError, match="198"):
        ov.change(BASE, [("door_1", "handle_edge", 300)])
    with pytest.raises(ValueError, match="(?i)bar|çubuk"):
        ov.change(BASE, [("door_1", "handle", "knob"), ("door_1", "handle_spacing", 160)])
    with pytest.raises(ValueError, match="middle|ortas"):
        ov.change(DRAWERS, [("drawer_1_face", "handle_edge", 50)])


def test_the_cabinet_handle_position_puts_every_handle_in_its_place():
    centre = Cabinet(**{**BASE.__dict__, "handle_position": "centre"})
    for leaf in centre.door_leaves():
        assert door_handle(centre, leaf)[2] == pytest.approx(leaf.size[2] / 2)
    top = Cabinet(**{**DRAWERS.__dict__, "handle_position": "top"})
    for face in (p for p in top.parts() if p.role.endswith("_face")):
        assert face_handle(top, face)[2] == pytest.approx(max(face.size[2] - HANDLE_END, face.size[2] / 2))
    with pytest.raises(ValueError):
        Cabinet(**{**BASE.__dict__, "handle_position": "left"})


def test_a_framed_door_profile_below_the_groove_and_cup_is_refused_with_why():
    framed = Cabinet(**{**BASE.__dict__, "door_style": "framed"})
    with pytest.raises(ValueError, match="30"):
        ov.change(framed, [("door_1", "frame", 20)])
    with pytest.raises(ValueError, match="53"):
        ov.change(framed, [("door_1", "frame", 45)])
    item = next(a for a in ov.adjustable(framed, "door_1") if a.key == "frame")
    assert item.minimum == 53 and item.maximum == 173           # the hinge cup; (397 − 50) / 2
    assert ov.change(framed, [("door_1", "frame", 80)]).leaf("door_1").frame == 80


@pytest.fixture
def window(qt_app, tmp_path):  # noqa: F811
    from mobilya.settings import Settings
    from mobilya.ui.app import MobilyaApp
    from tests.api_fakes import ApiCad
    w = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=ApiCad())
    w.new_project()
    w.form.set_spec(Cabinet(**{**BASE.__dict__, "door_style": "framed"}))
    w.create_cabinet()
    yield w
    w.panel.close()


def _model(window):
    return window.project["cabinets"][0]["parameters"]


def test_the_handle_page_aligns_sizes_and_moves_handles(window):
    assert window.show_part_page(["door_1"], "handle")
    page = window.part_page
    page.buttons["choice:handle_align:centre"].click()
    window.part_page.buttons["up:handle_spacing"].click()
    assert {(o["key"], o["value"]) for o in _model(window)["overrides"]} == {("handle_align", "centre"),
                                                                            ("handle_spacing", 160)}
    box = window.part_page.controls["handle_edge"]
    box.setValue(5)                                 # below 10 mm: refused with the range, nothing changes
    window.part_page.buttons["apply:handle_edge"].click()
    assert "10" in window.part_page.status.text() and not window.part_page.status.isHidden()
    window.part_page.buttons["all_handles:bottom"].click()     # every handle: the cabinet's position, one step
    assert _model(window)["handle_position"] == "bottom"
    assert {o["key"] for o in _model(window)["overrides"]} == {"handle_spacing"}
    window.part_page.buttons["all_handles:up"].click()
    assert {(o["role"], o["key"], o["value"]) for o in _model(window)["overrides"]
            if o["key"] == "handle_offset"} == {("door_1", "handle_offset", 10), ("door_2", "handle_offset", 10)}


def test_the_profile_width_box_says_why_a_value_is_not_taken(window):
    assert window.show_part_page(["door_1"])
    page = window.part_page
    page.controls["frame"].setValue(300)            # over the most: the range, not a quiet return to 60
    page.buttons["apply:frame"].click()
    assert "173" in window.part_page.status.text()
    window.part_page.controls["frame"].setValue(80)
    window.part_page.buttons["apply:frame"].click()
    assert {(o["key"], o["value"]) for o in _model(window)["overrides"]} == {("frame", 80)}


def test_the_form_puts_every_handle_of_the_cabinet_in_the_centre(window):
    form = window.form
    assert form.row_visible("handle_position")
    position = form.choices["handle_position"]
    position.setCurrentIndex(position.findData("centre"))
    assert form.spec().handle_position == "centre"
    window.update_cabinet()
    assert _model(window)["handle_position"] == "centre"
    form.choices["handle_type"].setCurrentIndex(form.choices["handle_type"].findData("push"))
    assert not form.row_visible("handle_position")
