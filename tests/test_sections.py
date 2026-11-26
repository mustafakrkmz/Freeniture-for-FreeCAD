"""November 2026: sections and details of a cabinet, hatched by material (pure Python)."""
from dataclasses import replace

import pytest

from mobilya.domain.drilling import drilling_plan
from mobilya.domain.hatches import fitting_hatch, material_hatch
from mobilya.domain.presets import PRESETS_BY_KEY as P
from mobilya.services import sections as S
from mobilya.services.board_materials import BoardMaterial

BASE = replace(P["kitchen_base"].cabinet(), back_type="groove",
               overrides=("left/ops=roundover face=A edge=L1 width=6",))


def test_the_hatch_comes_from_the_words_of_the_material_or_its_own():
    assert material_hatch("Suntalam Antrasit") == ("chipboard", "laminate")
    assert material_hatch("MDF Lam Beyaz") == ("mdf", "laminate")
    assert material_hatch("MDF Lake Krem") == ("mdf", "lacquer")
    assert material_hatch("HDF") == ("hdf", "")
    assert material_hatch("Kontrplak") == ("plywood", "")
    assert material_hatch("Masif Meşe")[0] == "solid"
    assert material_hatch("Cam Füme")[0] == "glass"
    assert material_hatch("Kendi levham")[0] == "generic"
    assert material_hatch("Kendi levham", "Suntalam")[0] == "chipboard"            # its type in the library
    assert material_hatch("Kendi levham", "", "plywood")[0] == "plywood"           # its own hatch
    assert fitting_hatch("bar") == "metal" and fitting_hatch("leveller") == "plastic"
    assert fitting_hatch("leg", "oak") == "solid" and fitting_hatch("leg", "chrome") == "metal"
    assert fitting_hatch("appliance") == ""
    with pytest.raises(Exception):
        BoardMaterial("X", "Suntalam", hatch="stone").check()
    assert BoardMaterial.from_json(BoardMaterial("X", "Suntalam", hatch="mdf").check().to_json()).hatch == "mdf"


def test_a_side_section_cuts_the_boards_their_grooves_bands_and_the_fronts():
    cut = S.Cut("A", "front", "X", 300, -1)
    found = S.section(BASE, cut)
    roles = {f.role for f in found.faces}
    assert {"top", "bottom", "back", "door_1"} <= roles and "left" not in roles
    bottom = next(f for f in found.faces if f.role == "bottom")
    assert bottom.hatch == "chipboard" and bottom.coating == "laminate" and bottom.thickness == "v"
    assert bottom.voids and any("8" in n.text for n in found.notes)              # the back's groove
    assert any(f.bands for f in found.faces)
    u0, v0, u1, v1 = found.extent()
    assert v1 - v0 == pytest.approx(BASE.height, abs=1)
    assert found.beyond                                                           # the left side beyond


def test_a_plan_section_shows_the_roundover_and_a_hinge_cup_is_a_hole():
    found = S.section(BASE, S.Cut("B", "front", "Z", 400, -1))
    left = next(f for f in found.faces if f.role == "left")
    assert any(len(void) > 4 for void in left.voids)                             # the profile's curve
    plan = drilling_plan(BASE)
    cup = next(h for h in plan.holes if h.diameter >= 30)
    door = next(p for p in BASE.parts() if p.role == cup.role)
    across = S.section(BASE, S.Cut("C", "front", "Z", door.position[2] + cup.origin[2], -1), plan)
    face = next(f for f in across.faces if f.role == cup.role)
    assert face.voids and any("35" in n.text for n in across.notes)


def test_a_detail_measures_what_it_shows():
    found = S.section(BASE, S.Cut("A", "front", "X", 300, -1))
    top = next(f for f in found.faces if f.role == "top")
    v_top = max(p[1] for p in top.outline)
    window = (-40, v_top - 60, 80, v_top + 5)
    us, vs = S.detail_measures(found, window)
    assert len(us) >= 3 and len(vs) >= 2
    assert round(v_top, 2) in vs and round(v_top - BASE.panel_thickness, 2) in vs       # the top's thickness
    assert S.detail_faces(found, window)


def test_the_worktop_and_the_mitres_of_a_framed_door_are_cut_too():
    worktop = replace(P["kitchen_base"].cabinet(), worktop_thickness=38)
    found = S.section(worktop, S.Cut("A", "front", "X", 300, -1))
    top = next(f for f in found.faces if f.role == "worktop_1")
    assert (top.hatch, top.coating) == ("chipboard", "laminate")
    assert max(p[1] for p in top.outline) == pytest.approx(worktop.height + 38)
    framed = replace(P["shaker_base"].cabinet(), frame_joint="mitre")
    stile = next(p for p in framed.parts() if p.role == "door_1_stile_l")
    across = S.section(framed, S.Cut("B", "side", "Y", stile.position[1] + stile.size[1] / 2, 1))
    rail = next(f for f in across.faces if f.role == "door_1_rail_b")
    assert any(len(void) == 3 for void in rail.voids)                        # the mitre's triangle
