"""Interior layout stage 4 (November 2026): doors over the spaces of the splits and drawers in them — the
model, the hinges on the board beside the door, the slides on the boards beside the drawer, the part codes and the
editor's tools."""
from dataclasses import replace

import pytest

from mobilya.domain import drilling, interior_tree as tree, production
from mobilya.domain.cabinet import Cabinet, DOOR_ROLE, FRONT_ROLE, override_keys
from mobilya.services import interior_editor as editor

BASE = Cabinet(width=1000, height=2000, depth=560, plinth_height=100, shelf_count=4, partition_count=1,
               door_count=0, splits=("B1G3 x = =", "B1G3.1 z = = ="), fixed_shelves=("shelf_b1_02", "shelf_b1_03"))


def test_fronts_are_read_and_written_one_way():
    assert tree.parse_fronts("B1G2.1.2-3 pair; b1g2.1; B1G2.1.3-3") == ("B1G2.1", "B1G2.1.2-3 pair", "B1G2.1.3")
    front = tree.parse_front("B1G2.1.2-3 pair")
    assert front.spaces() == ["B1G2.1.2", "B1G2.1.3"]
    assert (front.door_role(), front.door_role(True)) == ("door_s_b1g2_1_2to3", "door_s_b1g2_1_2to3_r")
    assert tree.front_of_role("door_s_b1g2_1_2to3_r") == ("door", "B1G2.1.2-3")
    assert tree.front_of_role("drawer_s_b1g2_1_2_side_l") == ("drawer", "B1G2.1.2")
    with pytest.raises(ValueError):
        tree.parse_fronts(("B1G2.1-2",), drawers=True)
    with pytest.raises(ValueError):
        tree.parse_front("B1G2")                # a whole gap is the door map's
    for role in ("door_s_b1g2_1", "door_s_b1g2_1_2to3_r"):
        assert DOOR_ROLE.fullmatch(role) and "hinge_side" in override_keys(role)
    assert FRONT_ROLE.fullmatch("drawer_s_b1g2_1_face") and "front" in override_keys("drawer_s_b1g2_1_face")


def test_a_door_over_spaces_and_its_hinges():
    cabinet = replace(BASE, space_doors=("B1G3.2", "B1G3.1.2-3 pair"))
    leaves = {leaf.role: leaf for leaf in cabinet.door_leaves()}
    right = leaves["door_s_b1g3_2"]
    assert right.space == "B1G3.2" and right.hinge_side == "left"
    assert cabinet.hinge_upright(right) == "upright_b1g3_1"     # the intermediate upright beside it
    assert cabinet.hinge_arm(right) == "half"                    # over half of that upright
    left, other = leaves["door_s_b1g3_1_2to3"], leaves["door_s_b1g3_1_2to3_r"]
    assert (left.pair, other.pair) == (1, 2)
    assert cabinet.hinge_upright(left) == "left" and cabinet.hinge_arm(left) == "full"
    assert cabinet.hinge_upright(other) == "upright_b1g3_1"
    boxes = cabinet.space_boxes()
    # Over the boards around it: half of the upright on its left, half of the shelf above and below it.
    x0, x1, z0, z1 = boxes["B1G3.2"]
    t, g = cabinet.panel_thickness, cabinet.front_gap
    assert right.position[0] == pytest.approx(x0 - t / 2 + g / 2)
    assert right.position[2] == pytest.approx(z0 - t / 2 + g / 2)
    assert right.size[2] == pytest.approx(z1 - z0 + t - g)
    plan = drilling.drilling_plan(cabinet)
    plates = [h for h in plan.holes if h.purpose == "hinge_plate" and h.role == "upright_b1g3_1"]
    assert {h.face for h in plates} == {"X+", "X-"}               # from both faces, staggered
    assert not [i for i in plan.issues if i.code == "meet"]


def test_an_inset_door_sits_in_the_opening():
    cabinet = replace(BASE, door_overlay="inset", space_doors=("B1G3.2",))
    leaf = cabinet.door_leaves()[0]
    x0, x1, z0, z1 = cabinet.space_boxes()["B1G3.2"]
    assert leaf.fit == "inset" and leaf.position[0] == pytest.approx(x0 + cabinet.front_gap / 2)
    assert leaf.size[0] == pytest.approx(x1 - x0 - cabinet.front_gap)
    assert cabinet.hinge_arm(leaf) == "inset"


def test_a_drawer_in_a_space_runs_on_the_boards_beside_it():
    cabinet = replace(BASE, space_drawers=("B1G3.1.1",))
    parts = {p.role: p for p in cabinet.parts()}
    x0, x1, z0, z1 = cabinet.space_boxes()["B1G3.1.1"]
    side_l, side_r = parts["drawer_s_b1g3_1_1_side_l"], parts["drawer_s_b1g3_1_1_side_r"]
    assert side_l.position[0] == pytest.approx(x0 + cabinet.slide_clearance)
    assert side_r.position[0] + side_r.size[0] == pytest.approx(x1 - cabinet.slide_clearance)
    assert cabinet.drawer_boxes() == [(0, "drawer_s_b1g3_1_1")]
    assert cabinet.drawer_uprights("drawer_s_b1g3_1_1", 0) == ("left", "upright_b1g3_1")
    plan = drilling.drilling_plan(cabinet)
    carcass = {h.role for h in plan.holes if h.purpose == "slide_carcass"}
    assert carcass == {"left", "upright_b1g3_1"}
    assert {production.part_code(r) for r in ("drawer_s_b1g3_1_1_face", "drawer_s_b1g3_1_1_side_l")} == \
        {"6F1G3S1S1", "7B1G3S1S1L"}
    assert production.part_code("door_s_b1g3_1_2to3_r") == "5D1G3S1S2T3Y"


def test_a_drawer_behind_a_door_over_its_space_is_an_inner_drawer():
    cabinet = replace(BASE, space_doors=("B1G3.1",), space_drawers=("B1G3.1.1",))
    assert cabinet.space_door_over("B1G3.1.1") == "overlay"
    assert cabinet.space_front("B1G3.1.1") == "inset"
    assert cabinet.inner_drawer("drawer_s_b1g3_1_1_face")
    face = {p.role: p for p in cabinet.parts()}["drawer_s_b1g3_1_1_face"]
    assert face.position[1] >= 25 - 1e-6                         # set back behind the door's hinges


def test_what_is_refused():
    with pytest.raises(ValueError, match="böyle bir boşluk yok"):
        replace(BASE, space_doors=("B1G3.3",))
    with pytest.raises(ValueError, match="iki kapak"):
        replace(BASE, space_doors=("B1G3.1", "B1G3.1.2"))
    with pytest.raises(ValueError, match="bölünmüş"):
        replace(BASE, space_drawers=("B1G3.1",))
    with pytest.raises(ValueError, match="kapak sayısı"):
        replace(BASE, door_count=1, space_doors=("B1G3.2",))
    whole = Cabinet.gap_door_code(0, 0, 3, 3)
    with pytest.raises(ValueError, match="kapak haritası"):
        replace(BASE, gap_doors=(whole,), space_doors=("B1G3.2",))


def test_the_editor_puts_doors_and_drawers_on_spaces():
    cabinet = BASE
    change = editor.add_door(cabinet, ["B1G3.1.2", "B1G3.1.3"])
    assert change.cabinet.space_doors == ("B1G3.1.2-3",)
    cabinet = editor.pair_door(change.cabinet, ["B1G3.1.3"], True).cabinet
    assert cabinet.space_doors == ("B1G3.1.2-3 pair",)
    whole = editor.add_door(cabinet, ["B1G3.1.1", "B1G3.1.2", "B1G3.1.3"])
    assert "zaten kapak var" in whole.message
    gap = editor.add_door(cabinet, ["B2G1", "B2G2"]).cabinet
    assert gap.gap_doors == (Cabinet.gap_door_code(1, 1, 1, 2),)
    all_of_it = editor.add_door(BASE, ["B1G3.1.1", "B1G3.1.2", "B1G3.1.3"]).cabinet
    assert all_of_it.space_doors == ("B1G3.1",)                   # the split space whole: one door over it
    assert "dikdörtgen" in editor.add_door(BASE, ["B1G3.1.1", "B1G3.1.3"]).message
    drawers = editor.add_drawer(cabinet, ["B1G3.1.1", "B1G2"]).cabinet
    assert drawers.space_drawers == ("B1G3.1.1",) and drawers.gap_drawers == (1002,)
    out = editor.remove_drawer(drawers, ["B1G3.1.1"]).cabinet
    assert out.space_drawers == () and out.gap_drawers == (1002,)
    assert editor.remove_door(cabinet, ["B1G3.1.2"]).cabinet.space_doors == ()
    kinds = {(f.kind, f.role) for f in editor.fronts(drawers)}
    assert ("drawer", "drawer_s_b1g3_1_1") in kinds and ("door", "door_s_b1g3_1_2to3_r") in kinds


def test_doors_and_drawers_follow_their_spaces():
    cabinet = replace(BASE, space_doors=("B1G3.1.2-3 pair",), space_drawers=("B1G3.1.1",),
                      overrides=("door_s_b1g3_1_2to3/style=framed", "drawer_s_b1g3_1_1_face/front=overlay"))
    below = editor.split(cabinet, ["B1G1"], "z", 2).cabinet       # a shelf under them: the gap is B1G4 now
    assert below.space_doors == ("B1G4.1.2-3 pair",) and below.space_drawers == ("B1G4.1.1",)
    assert {o.text() for o in below.overrides} >= {"door_s_b1g4_1_2to3/style=framed",
                                                  "drawer_s_b1g4_1_1_face/front=overlay"}
    merged = editor.merge(cabinet, ["B1G3.1.2", "B1G3.1.3"]).cabinet
    assert merged.space_doors == ("B1G3.1.2 pair",)                # over exactly them: stays over the one space
    asked = editor.merge(cabinet, ["B1G3.1.1", "B1G3.1.2"])
    assert asked.question and "kapak ya da çekmece" in asked.question
    gone = editor.merge(cabinet, ["B1G3.1.1", "B1G3.1.2"], confirm=True).cabinet
    assert gone.space_doors == () and gone.space_drawers == ()
    split = editor.split(cabinet, ["B1G3.1.1"], "x", confirm=True)
    assert split.cabinet.space_drawers == () and "çıkarıldı" in split.message


def test_the_example_bookcase_and_this_part():
    """The template: two drawers and two doors in the split lower gaps; This part offers a space drawer's front and
    depth, and only the shelf moves and set-backs the drawers and doors inside still allow."""
    from mobilya.domain.presets import PRESETS_BY_KEY
    from mobilya.services import overrides as ov
    cabinet = PRESETS_BY_KEY["bookcase_split"].cabinet()
    assert not drilling.drilling_plan(cabinet).issues
    keys = {item.key: item for item in ov.adjustable(cabinet, "drawer_s_b1g1_1_face")}
    assert {"front", "depth", "box"} <= set(keys)
    assert ov.set_value(cabinet, "drawer_s_b1g1_1_face", "front", "inset").space_front("B1G1.1") == "inset"
    inset = {item.key: item for item in ov.adjustable(cabinet, "shelf_01")}["inset"]
    assert inset.maximum == 0               # the upright beside the drawers stays at the front
    with pytest.raises(ValueError, match="geride duruyor"):
        ov.set_value(cabinet, "shelf_01", "inset", 20)
    height = {item.key: item for item in ov.adjustable(cabinet, "shelf_01")}["height"]
    for value in (height.minimum, height.maximum):
        ov.set_value(cabinet, "shelf_01", "height", value)


def test_the_window_tab_puts_doors_and_drawers(qt_app):
    from mobilya.ui.interior_window import InteriorWindow
    window = InteriorWindow(BASE, ask=lambda text: True)
    window.tabs.setCurrentIndex(1)
    assert window.map.show_fronts and not window.door_button.isEnabled()
    window.map.select(["B1G3.1.2", "B1G3.1.3"])
    window.door_button.click()
    assert window.result().space_doors == ("B1G3.1.2-3",)
    window.pair_button.click()
    assert window.result().space_doors == ("B1G3.1.2-3 pair",)
    window.map.select(["B1G3.1.1"])
    window.drawer_button.click()
    assert window.result().space_drawers == ("B1G3.1.1",)
    assert {f.role for f in window.map.fronts} >= {"door_s_b1g3_1_2to3", "drawer_s_b1g3_1_1"}
    window.undo()
    assert window.result().space_drawers == ()
    window.map.select(["B1G3.1.2"])
    window.no_door_button.click()
    assert window.result().space_doors == ()


def test_the_form_keeps_them(qt_app):
    from mobilya.ui.cabinet_form import CabinetForm
    form = CabinetForm(["Suntalam"])
    spec = replace(BASE, space_doors=("B1G3.2",), space_drawers=("B1G3.1.1",))
    form.set_spec(spec)
    again = form.spec()
    assert again.space_doors == ("B1G3.2",) and again.space_drawers == ("B1G3.1.1",)


@pytest.fixture(scope="module")
def qt_app():
    from mobilya.ui.qt import QApplication
    return QApplication.instance() or QApplication([])
