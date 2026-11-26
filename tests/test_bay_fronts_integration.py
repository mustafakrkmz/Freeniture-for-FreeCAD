"""Real FreeCAD: every bay keeps its own door and drawer objects, and older files take the new roles once."""
from dataclasses import replace

import pytest

from mobilya.domain.cabinet import Cabinet
from tests.helpers import freecad_run

pytestmark = pytest.mark.integration

THREE_BAYS = dict(width=1500, height=1400, depth=560, plinth_height=100, partition_count=2, drawer_count=2,
                  drawer_height=180, drawer_bays=(2,), door_count=1, shelf_count=2, model_holes=True)
FRIDGE = dict(width=600, height=2170, depth=560, plinth_height=100, niche_heights=(1780,), niche_bottom=118,
              niche_front="door", niche_split=700, door_count=1, shelf_count=0, model_holes=True)


def _fronts(cad, doc, name) -> dict:
    """{role: (FreeCAD name, size, position)} of the doors, drawer fronts and drawer boxes."""
    return {p["role"]: (p["name"], p["size_mm"], p["position_mm"]) for p in cad.inspect_cabinet(doc, name)["parts"]
            if p["role"].startswith(("door_", "drawer_"))}


def test_drawers_added_to_bay_1_leave_the_objects_of_bays_2_and_3_alone(cad):
    doc = cad.new_project()
    spec = Cabinet(**THREE_BAYS)
    name = cad.create_cabinet(doc, spec, "Üç bölme")["name"]
    before = _fronts(cad, doc, name)
    others = {role: value for role, value in before.items() if not role.startswith(("door_b1_", "drawer_b1_"))}
    assert {"door_b2_1", "door_b3_1", "drawer_b2_1_face", "drawer_b2_2_bottom"} <= set(others)
    assert before["door_b3_1"][0] == "Door_B3_1"
    cad.resize_cabinet(doc, name, replace(spec, drawer_bays=(1, 2)))
    after = _fronts(cad, doc, name)
    # Same FreeCAD objects (names), sizes and places for bays 2 and 3; bay 1 gets its own drawers.
    assert {role: after[role] for role in others} == others
    assert {"drawer_b1_1_face", "drawer_b1_2_face"} <= set(after)
    cad.undo(doc)                                       # one step back
    assert _fronts(cad, doc, name) == before
    model = cad.inspect_cabinet(doc, name)
    assert not model["holes"]["stale"] and not model["fittings"]["stale"]


def _old_roles(doc: str, name: str, mapping: dict[str, str]) -> None:
    """What a file saved before the bays numbered their own doors and drawers holds (panels, tools and cuts)."""
    freecad_run(f"d = FreeCAD.getDocument({doc!r})\nroot = d.getObject({name!r})\nmapping = {mapping!r}\n"
                "for child in root.Group:\n"
                "    role, _, rest = child.FurnitureRole.partition('::')\n"
                "    for new, old in mapping.items():\n"
                "        if role == new or role.startswith(new + '_'):\n"
                "            child.FurnitureRole = old + role[len(new):] + ('::' + rest if rest else '')\n"
                "            break\n"
                "d.recompute()")


def _roles(doc: str, name: str) -> set[str]:
    import FreeCAD
    return {child.FurnitureRole for child in FreeCAD.getDocument(doc).getObject(name).Group}


def test_an_older_file_with_doors_and_drawers_numbered_across_the_bays_is_brought_up_to_date(cad):
    doc = cad.new_project()
    spec = Cabinet(**THREE_BAYS)
    name = cad.create_cabinet(doc, spec, "Eski")["name"]
    expected = _fronts(cad, doc, name)
    _old_roles(doc, name, {"door_b1_1": "door_1", "door_b2_1": "door_2", "door_b3_1": "door_3",
                           "drawer_b2_1": "drawer_1", "drawer_b2_2": "drawer_2"})
    assert {"door_1", "door_3", "drawer_2_face", "drawer_2_face::drilled"} <= _roles(doc, name)
    assert cad.upgrade_numbers(doc)                     # rebuilt once when the file is opened
    after = _fronts(cad, doc, name)
    assert set(after) == set(expected)
    assert all(after[role][1:] == expected[role][1:] for role in expected)
    assert cad.history(doc)["can_undo"]
    assert not cad.upgrade_numbers(doc)                 # once only


def test_an_older_fridge_cabinet_gives_its_niche_doors_their_own_numbers(cad):
    doc = cad.new_project()
    spec = Cabinet(**FRIDGE)
    name = cad.create_cabinet(doc, spec, "Buzdolabı")["name"]
    expected = _fronts(cad, doc, name)
    assert {"door_1", "door_3", "door_4"} == set(expected)
    _old_roles(doc, name, {"door_3": "door_2", "door_4": "door_3"})     # the old numbers: right after door_1
    assert cad.upgrade_numbers(doc)
    after = _fronts(cad, doc, name)
    assert set(after) == set(expected) and all(after[r][1:] == expected[r][1:] for r in expected)
    # One door more above the niche never renames the fridge doors.
    cad.resize_cabinet(doc, name, replace(spec, door_count=2))
    again = _fronts(cad, doc, name)
    assert {role: again[role] for role in ("door_3", "door_4")} == {role: after[role] for role in ("door_3", "door_4")}
