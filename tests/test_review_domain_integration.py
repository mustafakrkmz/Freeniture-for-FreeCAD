"""Real FreeCAD checks for the domain review fixes (run by tools/run_freecad_tests.py)."""
from dataclasses import replace

import pytest

from mobilya.domain.cabinet import Cabinet
from tests.helpers import freecad_run

pytestmark = pytest.mark.integration


def test_an_older_cut_out_cabinet_gets_its_top_rails_when_opened(cad):
    doc = cad.new_project()
    # A hob under a 60 mm worktop keeps its top; under 38 mm the hob reaches the carcass and rails replace it.
    spec = Cabinet(width=600, height=820, depth=560, plinth_height=100, door_count=1, shelf_count=1,
                   worktop_thickness=60, cutout="hob", cutout_width=560, cutout_depth=490)
    assert not spec.top_rails and replace(spec, worktop_thickness=38).top_rails
    name = cad.create_cabinet(doc, spec, "Ocak")["name"]
    # What a file saved before the rails holds: a 38 mm worktop and still the full top.
    freecad_run(f"d = FreeCAD.getDocument({doc!r})\nd.getObject({name!r}).Parameters.WorktopThickness = 38\n"
                "d.recompute()")
    assert cad.upgrade_numbers(doc)
    model = cad.inspect_cabinet(doc, name)
    roles = {p["role"] for p in model["parts"]}
    assert "top" not in roles and {"top_rail_front", "top_rail_back"} <= roles
    assert all(p["valid"] for p in model["parts"])
    assert cad.history(doc)["can_undo"]
    assert not cad.upgrade_numbers(doc)                     # once only
    # Changing the cabinet back to no cut-out brings the top back (the old rails are removed).
    cad.resize_cabinet(doc, name, replace(spec, worktop_thickness=38, cutout="none"))
    roles = {p["role"] for p in cad.inspect_cabinet(doc, name)["parts"]}
    assert "top" in roles and not roles & {"top_rail_front", "top_rail_back"}


def test_worktop_numbers_stay_when_another_run_is_added(cad):
    doc = cad.new_project()
    base = Cabinet(width=600, height=820, depth=560, plinth_height=100, door_count=1, worktop_thickness=38)
    cad.create_cabinet(doc, base, "A", {"x": 2000, "y": 0, "z": 0, "rotation": 0})
    cad.create_cabinet(doc, base, "B", {"x": 0, "y": 0, "z": 0, "rotation": 0})

    def roles():
        return {w["cabinets"][0]: w["role"] for w in cad.inspect_project(doc)["worktops"]}

    # A keeps WT-01 although B stands left of it (plan order used to renumber A when B came).
    assert roles() == {"A": "worktop_1", "B": "worktop_2"}
    cad.create_cabinet(doc, base, "C", {"x": 1000, "y": 0, "z": 0, "rotation": 0})
    assert roles() == {"A": "worktop_1", "B": "worktop_2", "C": "worktop_3"}
    model = next(c for c in cad.inspect_project(doc)["cabinets"] if c["label"] == "B")
    assert model["worktop_numbers"] == {"X": 2}
    # Deleting C does not give WT-03 again.
    name = next(c["name"] for c in cad.inspect_project(doc)["cabinets"] if c["label"] == "C")
    cad.delete_cabinet(doc, name)
    cad.create_cabinet(doc, base, "D", {"x": 1000, "y": 0, "z": 0, "rotation": 0})
    assert roles() == {"A": "worktop_1", "B": "worktop_2", "D": "worktop_4"}


WARDROBE = dict(width=1000, height=2200, depth=600, plinth_height=80, partition_count=1, door_count=1,
                bay_shelves=(1, 5), back_type="groove", shelf_support="fixed", model_holes=True)


def _children(doc, name):
    import FreeCAD
    return list(FreeCAD.getDocument(doc).getObject(name).Group)


def _shelves(cad, doc, name):
    """{role: (FreeCAD name, size, position)} of the shelf panels."""
    return {p["role"]: (p["name"], p["size_mm"], p["position_mm"]) for p in cad.inspect_cabinet(doc, name)["parts"]
            if p["group"] == "shelf"}


def test_a_shelf_change_in_bay_1_keeps_the_shelf_objects_of_bay_2(cad):
    doc = cad.new_project()
    spec = Cabinet(**WARDROBE)
    name = cad.create_cabinet(doc, spec, "Gardırop")["name"]
    before = _shelves(cad, doc, name)
    bay_2 = {role: value for role, value in before.items() if role.startswith("shelf_b2_")}
    assert len(bay_2) == 5 and set(before) == set(bay_2) | {"shelf_b1_01"}
    cad.resize_cabinet(doc, name, replace(spec, bay_shelves=(3, 5)))
    after = _shelves(cad, doc, name)
    # Same FreeCAD objects (names), sizes and places for bay 2; bay 1 keeps its first shelf object.
    assert {role: after[role] for role in bay_2} == bay_2
    assert after["shelf_b1_01"][0] == before["shelf_b1_01"][0]
    assert {"shelf_b1_02", "shelf_b1_03"} <= set(after)
    cad.resize_cabinet(doc, name, replace(spec, bay_shelves=(0, 5)))
    assert _shelves(cad, doc, name) == bay_2


def test_an_older_file_with_shelves_numbered_across_the_bays_is_brought_up_to_date(cad):
    doc = cad.new_project()
    spec = Cabinet(**WARDROBE)
    name = cad.create_cabinet(doc, spec, "Eski")["name"]
    expected = _shelves(cad, doc, name)
    # What a file saved before the bays numbered their own shelves holds: shelf_01 … shelf_06 across both bays
    # (the panels and their hole tools and cuts).
    freecad_run(f"import re\nd = FreeCAD.getDocument({doc!r})\nroot = d.getObject({name!r})\n"
                "counts = (1, 5)\n"
                "for child in root.Group:\n"
                "    m = re.fullmatch(r'shelf_b([0-9])_([0-9][0-9])(.*)', child.FurnitureRole)\n"
                "    if m:\n"
                "        number = sum(counts[:int(m.group(1)) - 1]) + int(m.group(2))\n"
                "        child.FurnitureRole = f'shelf_{number:02}' + m.group(3)\n"
                "d.recompute()")
    roles = {child.FurnitureRole for child in _children(doc, name)}
    assert {f"shelf_{n:02}" for n in range(1, 7)} <= roles
    assert cad.upgrade_numbers(doc)                 # rebuilt once when the file is opened
    after = _shelves(cad, doc, name)
    assert set(after) == set(expected)
    assert all(after[role][1:] == expected[role][1:] for role in expected)
    model = cad.inspect_cabinet(doc, name)
    assert all(p["valid"] for p in model["parts"]) and not model["holes"]["stale"]
    assert not cad.upgrade_numbers(doc)             # once only
    # Applying a change afterwards works as for any cabinet.
    cad.resize_cabinet(doc, name, replace(spec, bay_shelves=(2, 5)))
    assert "shelf_b1_02" in _shelves(cad, doc, name)

