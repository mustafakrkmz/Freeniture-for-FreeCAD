"""October 2026: handleless Gola fronts and CNC front designs — the notches in the sides, the lower fronts, the top
standing back, the profiles in the list and in 3D; the shaker pocket, the grooves and the finger grip on the fronts."""
import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import drilling_plan
from mobilya.domain.fittings import fittings
from mobilya.domain.front_designs import GOLA_C, GOLA_DROP, GOLA_L, SHAKER, channels
from mobilya.domain.hardware import hardware
from mobilya.domain.presets import PRESETS_BY_KEY

BASE = dict(width=600, height=720, depth=560, plinth_height=100, shelf_count=0, drawer_count=3)


def _parts(cabinet: Cabinet) -> dict:
    return {p.role: p for p in cabinet.parts()}


def test_gola_lowers_the_fronts_notches_the_sides_and_sets_the_top_back():
    plain, gola = Cabinet(**BASE, handle_type="knob"), Cabinet(**BASE, handle_type="gola")
    faces = lambda c: [p for p in c.parts() if p.role.endswith("_face")]              # noqa: E731
    assert all(round(a.size[2] - b.size[2], 3) == GOLA_DROP for a, b in zip(faces(plain), faces(gola)))
    found = channels(gola, _parts(gola))
    assert [kind for kind, *_ in found] == ["C", "C", "L"]
    assert found[-1][1:] == (720 - GOLA_L[0], 720) and found[0][2] - found[0][1] == GOLA_C[0]
    cuts = gola.own_operations()
    assert set(cuts) == {"left", "right"} and all(c.kind == "gola" and c.face == "X+" for c in cuts["left"])
    assert all(c.high[1] == GOLA_L[1] and c.high[0] == 18 for c in cuts["left"])          # through the side
    top = _parts(gola)["top"]
    assert top.position[1] == GOLA_L[1] and top.size[1] == _parts(plain)["top"].size[1] - GOLA_L[1]
    plan = drilling_plan(gola)
    assert not [h for h in plan.holes if h.purpose == "handle"]
    assert not [i for i in plan.issues if i.code in ("collision", "outside", "meet", "groove_clash")]
    assert sum(1 for g in plan.grooves if g.kind == "gola") == 6


def test_the_gola_profiles_in_the_list_and_in_3d():
    gola = Cabinet(**BASE, handle_type="gola")
    items = {i.key: i.quantity for i in hardware(gola)}
    assert items["gola_l_600"] == 1 and items["gola_c_600"] == 2 and items["gola_cap"] == 6
    assert not any(key.startswith(("handle", "knob")) for key in items)
    assert {"gola::c_1", "gola::c_2", "gola::l_3"} <= {f.key for f in fittings(gola)}
    door = Cabinet(width=600, height=720, depth=560, plinth_height=100, door_count=1, shelf_count=1, handle_type="gola")
    assert [kind for kind, *_ in channels(door, _parts(door))] == ["L"]
    assert PRESETS_BY_KEY["gola_drawer_base"].cabinet().handle_type == "gola"


@pytest.mark.parametrize("change", [dict(corner_type="l_shape", door_count=2, drawer_count=0),
                                    dict(door_overlay="inset"),
                                    dict(door_count=2, drawer_count=0, door_system="sliding")])
def test_gola_only_on_a_straight_cabinet_with_overlay_fronts(change):
    with pytest.raises(ValueError):
        Cabinet(**{**BASE, "handle_type": "gola", **change})


def test_cnc_designs_are_milled_into_the_slab_fronts():
    door = dict(width=600, height=720, depth=560, door_count=1, shelf_count=1, front_material="MDF Lake")
    shaker = Cabinet(**door, front_design="shaker")
    pocket, = shaker.own_operations()["door_1"]
    border, depth = SHAKER
    leaf = shaker.door_leaves()[0]
    assert pocket.kind == "pocket" and pocket.low == (border, 0.0, border) and pocket.high[1] == depth
    assert pocket.high[0] == leaf.size[0] - border
    grooves = Cabinet(**door, front_design="grooves").own_operations()["door_1"]
    assert len(grooves) >= 4 and all(g.kind == "groove" and g.high[2] == leaf.size[2] for g in grooves)
    finger = Cabinet(**door, front_design="finger")
    grip, = finger.own_operations()["door_1"]
    assert grip.face == "Y+" and grip.kind == "rabbet"
    assert not [h for h in drilling_plan(finger).holes if h.purpose == "handle"]          # no handle needed
    assert "cnc_material" in {i.code for i in drilling_plan(Cabinet(**{**door, "front_material": "Suntalam"},
                                                                     front_design="shaker")).issues}
    assert "cnc_material" not in {i.code for i in drilling_plan(shaker).issues}


def test_the_form_offers_gola_and_the_designs():
    from mobilya.ui.qt import QApplication
    QApplication.instance() or QApplication([])
    from mobilya.ui.cabinet_form import CabinetForm
    form = CabinetForm(["Suntalam", "MDF", "Laminat Tezgah"])
    spec = Cabinet(**BASE, handle_type="gola", front_design="grooves", front_material="MDF")
    form.set_spec(spec)
    assert form.spec() == spec and form.row_visible("front_design")
