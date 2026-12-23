"""October 2026: holes and connectors - the angle connector (açılı çektirme), the dowel and minifix sizes, a board's
own connector, a door's own hinge, the menu of their own and the holes drilled into the 3D model from it."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import drilling_plan
from mobilya.domain.hardware import hardware
from mobilya.errors import FurnitureError
from mobilya.services import overrides as ov
from tests.test_stage_bp1_gui import qt_app  # noqa: F401 (fixture)


def _holes(cabinet, purpose, role=None):
    return [h for h in drilling_plan(cabinet).holes if h.purpose == purpose and (role is None or h.role == role)]


def _items(cabinet):
    return {item.key: item.quantity for item in hardware(cabinet)}


def test_an_angle_connector_screws_into_both_boards_in_the_inside_corner():
    cabinet = Cabinet(connector="angle", shelf_count=1, door_count=1, plinth_height=100)
    plan = drilling_plan(cabinet)
    pilots = _holes(cabinet, "angle_pilot")
    assert plan.counts["angle"] and len(pilots) == 4 * plan.counts["angle"]      # two screws into each board
    assert not _holes(cabinet, "cam_housing") and not _holes(cabinet, "dowel_edge")
    bottom = {h.face for h in pilots if h.role == "bottom"}
    assert bottom == {"Z+"}                                            # inside the cabinet, on the bottom's top face
    items = _items(cabinet)
    assert items["angle_connector"] == plan.counts["angle"] and items["chipboard_screw_3.5x16"] == 4 * items[
        "angle_connector"]
    flipped = ov.change(cabinet, [("bottom", "flip_holes", True)], 0.0)     # under the bottom, beside the plinth
    assert {h.face for h in _holes(flipped, "angle_pilot", "bottom")} == {"Z-"}
    with pytest.raises((FurnitureError, ValueError)):          # no plinth: the sides end at the bottom's underside
        ov.change(Cabinet(connector="angle", door_count=1), [("bottom", "flip_holes", True)], 0.0)


@pytest.mark.parametrize("kind, rail, host", [("plastic", (24.6, 15.29), (22.0, 18.0)),
                                               ("zamak", (24.1, 15.1), (24.2, 17.2))])
def test_plastic_and_zamak_angle_connectors_take_two_screws_in_each_board_by_their_drawing(kind, rail, host):
    """November 2026: the maker's drawing; nothing for the bolt joining the halves; the pilots are optional."""
    cabinet = Cabinet(connector="angle", angle_type=kind, door_count=1, plinth_height=100)
    plan = drilling_plan(cabinet)
    joint = next(h.joint for h in plan.holes if h.purpose == "angle_pilot" and h.role == "bottom")
    holes = [h for h in plan.holes if h.joint == joint]
    assert {h.purpose for h in holes} == {"angle_pilot"} and all(h.optional for h in holes)
    on_bottom = sorted((h for h in holes if h.role == "bottom"), key=lambda h: h.origin[1])
    on_side = sorted((h for h in holes if h.role != "bottom"), key=lambda h: h.origin[1])
    assert len(on_bottom) == len(on_side) == 2
    assert on_bottom[1].origin[1] - on_bottom[0].origin[1] == pytest.approx(rail[0])
    assert {round(h.origin[0], 2) for h in on_bottom} == {rail[1]}           # from the side's face
    assert on_side[1].origin[1] - on_side[0].origin[1] == pytest.approx(host[0])
    bottom = next(p for p in cabinet.parts() if p.role == "bottom")
    assert {round(h.origin[2], 2) for h in on_side} == {round(bottom.position[2] + bottom.size[2] + host[1], 2)}
    items = _items(cabinet)
    assert items["angle_connector" if kind == "plastic" else "angle_connector_zamak"] == plan.counts["angle"]
    with pytest.raises(ValueError):
        Cabinet(connector="angle", angle_type="steel")


def test_screw_on_hinge_cups_get_their_screw_pilots_and_press_in_cups_their_dowels():
    generic = drilling_plan(Cabinet(door_count=1))
    pilots = [h for h in generic.holes if h.purpose == "hinge_screw_pilot"]
    cups = [h for h in generic.holes if h.purpose == "hinge_cup"]
    assert len(pilots) == 2 * len(cups) and all(h.optional and h.diameter == 2.5 for h in pilots)
    for cup in cups:                    # 45 mm apart, 9.5 mm from the cup centre away from the hinge edge
        own = sorted((h for h in pilots if h.joint == cup.joint), key=lambda h: h.origin[2])
        assert own[1].origin[2] - own[0].origin[2] == pytest.approx(45)
        assert {round(h.origin[0] - cup.origin[0], 2) for h in own} == {9.5}
    screw = Cabinet(door_count=1, hinge_system="samet_star_110_48")
    star = [h for h in drilling_plan(screw).holes if h.purpose == "hinge_screw_pilot"]
    assert star and {round(abs(a.origin[2] - b.origin[2]), 1) for a, b in zip(star[::2], star[1::2])} == {48.0}
    press = drilling_plan(Cabinet(door_count=1, hinge_system="blum_clip_top_blumotion_110_inserta")).holes
    assert {h.diameter for h in press if h.purpose == "hinge_fixing"} == {8.0}
    assert not [h for h in press if h.purpose == "hinge_screw_pilot"]


def test_the_dowel_and_minifix_sizes():
    doweled = Cabinet(connector="dowel", dowel_size="10x40", door_count=1)
    sizes = {(h.purpose, h.diameter, h.depth) for h in _holes(doweled, "dowel_edge") + _holes(doweled, "dowel_face")}
    assert sizes == {("dowel_edge", 10.0, 26.0), ("dowel_face", 10.0, 15.0)}
    assert _items(doweled)["dowel_10x40"]
    small = Cabinet(minifix_size="12", door_count=1)
    assert {h.diameter for h in _holes(small, "cam_housing")} == {12.0} and _items(small)["minifix12"]
    short = Cabinet(minifix_size="15_24", door_count=1)
    bottom = _holes(short, "cam_channel", "bottom")
    assert {h.depth for h in bottom} == {24.0}
    with pytest.raises(ValueError):
        Cabinet(dowel_size="6x30")


def test_a_board_takes_its_own_connector():
    cabinet = Cabinet(shelf_count=1, door_count=1)
    own = ov.change(cabinet, [("bottom", "connector", "confirmat")], 0.0)
    assert _holes(own, "confirmat_pilot", "bottom") and not _holes(own, "cam_channel", "bottom")
    assert {h.role for h in _holes(own, "cam_channel")} - {"bottom"}    # the others keep the cabinet's
    item = next(a for a in ov.adjustable(own, "bottom") if a.key == "connector")
    assert item.current == "confirmat" and item.rule == "minifix"
    assert "connector" not in {a.key for a in ov.adjustable(cabinet, "door_1")}


def test_a_door_takes_its_own_hinge():
    cabinet = Cabinet(door_count=2)
    wide = ov.change(cabinet, [("door_1", "hinge_angle", 165)], 0.0)
    items = _items(wide)
    assert items["hinge_35_full_overlay"] == 2 and items["hinge_35_full_overlay_165"] == 2
    maker = "blum_clip_top_blumotion_110_screw"
    blum = ov.change(cabinet, [("door_2", "hinge_system", maker)], 0.0)
    assert any("Blum" in item.name for item in hardware(blum)) and _items(blum)["hinge_35_full_overlay"] == 2
    with pytest.raises((FurnitureError, ValueError)):                  # that hinge line opens 110° only
        ov.change(blum, [("door_2", "hinge_angle", 165)], 0.0)
    offered = {a.key: a for a in ov.adjustable(cabinet, "door_1")}
    assert offered["hinge_angle"].current == 110 and maker in dict(offered["hinge_system"].choices)


@pytest.fixture
def window(qt_app, tmp_path):  # noqa: F811
    from mobilya.settings import Settings
    from mobilya.ui.app import MobilyaApp
    from tests.api_fakes import ApiCad
    w = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=ApiCad())
    w.new_project()
    yield w
    w.panel.close()


def test_the_form_shows_the_sizes_of_its_connector_and_the_menu_drills_the_holes(window):
    form = window.form
    form.choices["connector"].setCurrentIndex(form.choices["connector"].findData("dowel"))
    assert form.row_visible("dowel_size") and not form.row_visible("minifix_size")
    assert not form.row_visible("model_holes")                          # in the menu now
    form.choices["connector"].setCurrentIndex(form.choices["connector"].findData("angle"))
    assert not form.row_visible("dowel_size") and form.row_visible("angle_type")
    form.choices["angle_type"].setCurrentIndex(form.choices["angle_type"].findData("zamak"))
    assert form.spec().angle_type == "zamak"
    form.choices["connector"].setCurrentIndex(form.choices["connector"].findData("minifix"))
    form.choices["minifix_size"].setCurrentIndex(form.choices["minifix_size"].findData("12"))
    window.create_cabinet()
    window._enter_create_mode()
    window.create_cabinet()
    assert window.drill_holes(True) == 2
    assert all(c["parameters"]["model_holes"] for c in window.project["cabinets"])
    assert window.drill_holes(True) == 0 and window.drill_holes(False) == 2
    assert window.project["cabinets"][0]["parameters"]["minifix_size"] == "12"
    from mobilya.ui import commands
    menus = dict(commands.MENUS)
    assert menus[("Holes and connectors",)] == ["Mobilya_Joints", "Mobilya_DrillHoles", "Separator",
                                                "Mobilya_HoleTemplates", "Mobilya_Connectors",
                                                "Mobilya_ProductionRules"]             # one on/off button
    assert "Mobilya_RemoveHoles" in commands.UNLISTED
    window.open_joints()
    assert form.step("joints").is_expanded()
