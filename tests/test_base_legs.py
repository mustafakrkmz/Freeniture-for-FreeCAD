"""The base and the legs (November 2026): a plinth (with one at the back and supports between them), legs of a
model in their size and colour, or hidden legs behind a clip-on plinth; and their step in the cabinet form."""
import pytest

from mobilya.domain import legs
from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import drilling_plan, leg_positions
from mobilya.domain.fittings import fittings
from mobilya.domain.hardware import hardware
from mobilya.domain.production import part_code
from mobilya.domain.render import material_look


def _parts(cabinet):
    return {p.role: p for p in cabinet.parts()}


def _quantities(cabinet):
    return {item.key: item.quantity for item in hardware(cabinet)}


@pytest.mark.parametrize("model", list(legs.MODELS))
def test_every_leg_model_stands_on_the_floor_under_the_carcass(model):
    height = legs.MODELS[model].heights[2]
    cabinet = Cabinet(width=1000, height=820, depth=560, plinth_height=height, base_type="legs", leg_model=model,
                      door_count=2)
    feet = [f for f in fittings(cabinet) if f.group == "base"]
    assert feet and all(f.solids and f.finish in legs.FINISHES for f in feet)
    for key in {f.key.removesuffix("_tip") for f in feet}:            # a leg and its metal tip
        boxes = [f.bounds() for f in feet if f.key.removesuffix("_tip") == key]
        low = [min(b[0][i] for b in boxes) for i in range(3)]
        high = [max(b[1][i] for b in boxes) for i in range(3)]
        assert low[2] == pytest.approx(0, abs=1e-6) and high[2] == pytest.approx(height)
        assert -1e-6 <= low[0] and high[0] <= 1000 + 1e-6 and -1e-6 <= low[1] and high[1] <= 560
    assert _parts(cabinet)["left"].position[2] == height              # the carcass stands on them
    plan = drilling_plan(cabinet)
    assert not [i for i in plan.issues if i.code in ("collision", "outside")]
    assert plan.counts["leg"] == len(leg_positions(cabinet))
    assert sum(q for k, q in _quantities(cabinet).items() if k.startswith(("leg_", "leveller"))
               and "screw" not in k) == plan.counts["leg"]


def test_a_furniture_leg_in_its_size_and_colours():
    cabinet = Cabinet(width=800, height=600, depth=400, plinth_height=180, base_type="legs", leg_model="cone_tip",
                      leg_top=60, leg_bottom=35, leg_colour="walnut", leg_accent="gold")
    feet = [f for f in fittings(cabinet) if f.group == "base"]
    bodies, tips = [f for f in feet if not f.key.endswith("_tip")], [f for f in feet if f.key.endswith("_tip")]
    assert len(bodies) == len(tips) == 4 and {f.finish for f in bodies} == {"walnut"} and {f.finish for f in tips} == {
        "gold"}
    assert bodies[0].solids[0].kind == "cone" and bodies[0].solids[0].size[0] == 60
    # At the corners: the centre half the leg and 15 mm in from each edge.
    assert min(x for x, _ in leg_positions(cabinet)) == pytest.approx(45) and min(
        y for _, y in leg_positions(cabinet)) == pytest.approx(45)
    name = next(i.name for i in hardware(cabinet) if i.key.startswith("leg_cone_tip"))
    assert "180 mm" in name and "Ø60/Ø35" in name and "Ceviz" in name and "Altın" in name
    assert material_look("brass", "leg")[0] == "brass" and material_look("", "leg")[0] == "black_metal"
    with pytest.raises(ValueError, match="Konik ayak şu renklerde gelir"):
        Cabinet(plinth_height=150, base_type="legs", leg_model="cone", leg_colour="chrome")
    with pytest.raises(ValueError, match="60–250"):
        Cabinet(plinth_height=40, base_type="legs")
    # A size or a tip the model does not have is left out; the older levelling feet are legs.
    assert Cabinet(plinth_height=100, base_type="legs", leg_top=50, leg_accent="gold").leg_top == 0
    old = Cabinet(plinth_height=20, base_type="levellers")
    assert (old.base_type, old.leg_model) == ("legs", "leveller")


def test_hairpin_rods_and_the_legs_insets_from_the_sides_and_the_front():
    for rods in (2, 3, 4):
        cabinet = Cabinet(width=800, height=800, depth=450, plinth_height=300, base_type="legs", leg_model="hairpin",
                          leg_rods=rods)
        foot = next(f for f in fittings(cabinet) if f.group == "base")
        assert sum(1 for s in foot.solids if s.kind == "cylinder" and s.size[1] > 200) == rods     # the long rods
    assert Cabinet(plinth_height=150, base_type="legs", leg_model="cone", leg_rods=4).leg_rods == 2
    cabinet = Cabinet(width=800, depth=560, plinth_height=150, base_type="legs", leg_model="cone", leg_inset=100,
                      leg_edge=60)
    assert sorted(set(leg_positions(cabinet))) == [(100, 60), (100, 492), (700, 60), (700, 492)]


def test_glides_are_screwed_under_the_sides():
    cabinet = Cabinet(width=800, height=720, depth=400, plinth_height=5, base_type="legs", leg_model="glide",
                      leg_colour="beige")
    xs = sorted({x for x, _ in leg_positions(cabinet)})
    assert xs == [10, 790]                          # under the 18 mm sides, the 20 mm glide inside the carcass
    found = _quantities(cabinet)
    assert found["glide_screw_3.5x16"] == 8 and found["leg_glide_5_beige"] == 4
    with pytest.raises(ValueError, match="4–7"):
        Cabinet(plinth_height=10, base_type="legs", leg_model="glide")


def test_a_plinth_at_the_back_and_supports_between_them():
    cabinet = Cabinet(width=1800, height=820, depth=560, plinth_height=100, plinth_setback=40, plinth_back=True,
                      plinth_back_setback=20, plinth_supports=2)
    parts = _parts(cabinet)
    front, back = parts["plinth"], parts["plinth_back"]
    assert front.position[1] == 40 and back.position[1] + back.size[1] == pytest.approx(552 - 20)
    for k, centre in ((1, 600), (2, 1200)):
        support = parts[f"plinth_support_{k}"]
        assert support.position[0] + support.size[0] / 2 == pytest.approx(centre)
        assert support.position[1] == pytest.approx(58) and support.position[1] + support.size[1] == pytest.approx(
            back.position[1])
    assert (part_code("plinth_back"), part_code("plinth_support_2")) == ("92", "062")
    plan = drilling_plan(cabinet)
    assert any(h.role == "plinth_back" for h in plan.holes)                 # jointed to the sides like the front
    assert not [i for i in plan.issues if i.code in ("collision", "outside")]
    assert _quantities(cabinet)["plinth_support_screw_4x40"] == 8
    centred = Cabinet(width=1200, plinth_height=100, plinth_supports=1)
    assert centred.plinth_support_centres == (600.0,)
    given = Cabinet(width=1200, plinth_height=100, plinth_supports=2, plinth_support_positions=(300, 900))
    assert given.plinth_support_centres == (300.0, 900.0)
    with pytest.raises(ValueError, match="düz dolaplar"):
        Cabinet(width=900, corner_type="l_shape", plinth_height=100, plinth_back=True)
    with pytest.raises(ValueError, match="yanların arasında"):
        Cabinet(width=1200, plinth_height=100, plinth_supports=1, plinth_support_positions=(5,))
    # On legs there are no supports (they would stand on the legs' place): one way to write it.
    assert Cabinet(plinth_height=100, base_type="legs", plinth_supports=2).plinth_supports == 0


def test_hidden_legs_behind_a_clip_on_plinth():
    cabinet = Cabinet(width=800, height=820, depth=560, plinth_height=100, base_type="plinth_legs", plinth_setback=50,
                      plinth_back=True)
    parts = _parts(cabinet)
    assert parts["left"].position[2] == 100                                  # the carcass stands on the legs
    assert parts["plinth"].position[0] == 0 and parts["plinth"].size[0] == 800     # as wide as the cabinet
    front = min(y for _, y in leg_positions(cabinet))
    assert front == 50 + 18 + 30 + 5                 # right behind the plinth: its setback moves them
    moved = Cabinet(width=800, depth=560, plinth_height=100, base_type="plinth_legs", plinth_setback=90, leg_edge=200)
    assert min(y for _, y in leg_positions(moved)) == front + 40 and moved.leg_edge == 0
    with pytest.raises(ValueError, match="en fazla 100 mm"):
        Cabinet(plinth_height=100, base_type="plinth_legs", plinth_setback=120)
    plan = drilling_plan(cabinet)
    assert not any(h.role.startswith("plinth") for h in plan.holes)          # clipped on: no joints
    assert _quantities(cabinet)["plinth_clip"] == 4                          # front and back legs
    with pytest.raises(ValueError, match="gizli ayarlı ayaklar"):
        Cabinet(plinth_height=150, base_type="plinth_legs", leg_model="cone")


def test_the_assistant_puts_a_cabinet_on_walnut_conical_legs(tmp_path):
    from mobilya import api
    from mobilya.settings import Settings
    from tests.api_fakes import ApiCad
    session = api.Session(ApiCad(), None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Salon", "code": "S1"})
    name = session.execute("cabinet_create", {"preset": "tv_unit", "label": "Konsol"})["name"]
    session.execute("cabinet_update", {"name": name, "spec": {"base_type": "legs", "leg_model": "cone_tip",
                                                              "plinth_height": 180, "leg_colour": "walnut",
                                                              "leg_accent": "gold"}})
    spec = Cabinet(**session.cabinet(name)["parameters"])
    assert (spec.leg_model, spec.leg_finish, spec.leg_tip_finish, spec.plinth_height) == ("cone_tip", "walnut",
                                                                                         "gold", 180)


# --- the form's step ------------------------------------------------------------------------------
from tests.test_gui import fake_project, qt_app, window  # noqa: E402,F401 - shared fixtures


def test_the_base_step_is_the_sixth_and_chooses_legs_by_their_pictures(window):
    form = window.form
    assert [s.key for s in form.sections][5] == "base" and form.step("base").title == "Baza ve ayak"
    assert "5. Baza ve ayak" in form.step("base").header.text()        # the drawers are on the doors' step
    form.base_kind.setCurrentIndex(form.base_kind.findData("legs"))
    form.leg_gallery.button("prism").click()
    assert form.row_visible("leg_top") and form.row_visible("leg_bottom") and not form.row_visible("leg_accent")
    spec = window._spec()
    assert (spec.leg_model, spec.plinth_height, spec.leg_top, spec.leg_colour) == ("prism", 100, 0, "")
    form.leg_colour.setCurrentIndex(form.leg_colour.findData("walnut"))
    form.inputs["leg_top"].setValue(55)
    spec = window._spec()
    assert (spec.leg_colour, spec.leg_top) == ("walnut", 55) and "Ceviz" in form.step("base").summary
    assert not form.leg_picture.pixmap().isNull() and "4 ayak" in form.base_note.text()
    form.leg_gallery.button("hairpin").click()
    form.choices["leg_rods"].setCurrentIndex(form.choices["leg_rods"].findData(3))
    form.leg_inset_toggle.setChecked(True)
    form.inputs["leg_edge"].setValue(80)
    spec = window._spec()
    assert (spec.leg_rods, spec.leg_edge) == (3, 80) and form.row_visible("leg_rods")
    # Behind a plinth only the hidden legs are offered; a furniture leg gives way to the kitchen leg.
    form.base_kind.setCurrentIndex(form.base_kind.findData("plinth_legs"))
    assert form.leg_gallery.button("cone").isHidden() and not form.leg_gallery.button("metal_round").isHidden()
    spec = window._spec()
    assert (spec.base_type, spec.leg_model, spec.plinth_height) == ("plinth_legs", "adjustable", 100)
    # One setback for the plinth and the legs, up to 100 mm; only the side inset is the legs' own.
    form.leg_inset_toggle.setChecked(True)
    assert form.inputs["plinth_setback"].maximum() == 100 and not form.row_visible("leg_edge")
    assert form.row_visible("leg_inset")


def test_plinth_supports_centred_or_where_given(window):
    form = window.form
    form.base_kind.setCurrentIndex(form.base_kind.findData("plinth"))
    window.inputs["width"].setValue(1800)
    form.plinth_back.setChecked(True)
    form.inputs["plinth_supports"].setValue(1)
    assert form.row_visible("plinth_back_setback") and form.row_visible("support_mode")
    assert not form.row_visible("plinth_support_positions")
    spec = window._spec()
    assert spec.plinth_back and spec.plinth_support_centres == (900.0,) and spec.plinth_support_positions == ()
    form.support_mode.setCurrentIndex(form.support_mode.findData("given"))
    form.support_positions.boxes[0].setValue(700)
    assert window._spec().plinth_support_positions == (700,)
    form.set_spec(window._spec())
    assert form.support_mode.currentData() == "given" and form.support_positions.boxes[0].value() == 700


def test_a_saved_order_without_the_new_step_puts_it_after_the_drawers(window):
    form = window.form
    form.apply_layout(["type", "size", "drawers", "inside", "doors", "joints", "materials", "back", "fillers",
                       "position"])
    order, _ = form.layout_state()
    # the new steps: the base and the accessories after the drawers, the top and bottom after the size
    assert order[:7] == ["type", "size", "tops", "drawers", "base", "accessories", "inside"]
