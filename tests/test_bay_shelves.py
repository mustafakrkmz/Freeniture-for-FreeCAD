"""Every bay numbers its own shelves: changing the shelves of one bay never renames, moves or renumbers those of
another bay (FreeCAD objects, production IDs and per-part overrides follow the role)."""
from dataclasses import replace
import re

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import drilling_plan
from mobilya.domain.presets import PRESETS, PRESETS_BY_KEY
from mobilya.domain.production import part_code
from mobilya.i18n import tr
from mobilya.services.cutlist import from_model
from tests.helpers import ROOT_CATALOG, fake_model, model_at

MULTI_BAY = {
    "open_bookcase": PRESETS_BY_KEY["open_bookcase"].spec,
    "wardrobe_partition": PRESETS_BY_KEY["wardrobe_partition"].spec,
    "pins_three_bays": dict(width=1500, height=2000, depth=400, plinth_height=80, partition_count=2,
                            bay_shelves=(2, 4, 3), door_count=1),
    "drawers_in_bay_2": dict(width=1500, height=1400, depth=560, plinth_height=100, partition_count=2, drawer_count=2,
                             drawer_height=180, drawer_bays=(2,), door_count=1, shelf_count=2),
}


def _bay_shelves(cabinet: Cabinet) -> tuple:
    return tuple(cabinet.bay_shelf_count(bay) for bay in range(cabinet.bay_count))


def _changes():
    for key, spec in MULTI_BAY.items():
        for support in ("pins", "fixed"):
            base = Cabinet(**dict(spec, shelf_support=support))
            for bay in range(base.bay_count):
                for delta in (-1, 1, 3):
                    counts = list(_bay_shelves(base))
                    counts[bay] += delta
                    if counts[bay] < 0:
                        continue
                    yield pytest.param(base, bay, tuple(counts), id=f"{key}-{support}-bay{bay + 1}{delta:+d}")


def _ids(cabinet: Cabinet) -> dict[str, str]:
    """Production IDs as the cut list prints them."""
    return {row.role: row.part_id for row in from_model(fake_model(cabinet), "M1-D1") if row.role}


def _bay(cabinet: Cabinet, bay: int, ids: dict[str, str], plan, changed: int) -> dict:
    """Everything the shelves of one bay and the uprights facing it are made of.

    A partition shared with the changed bay is left out: pins at the same height on both of its faces are drilled
    through once, so its holes follow both bays."""
    shelves = [p for p in cabinet.parts() if p.group == "shelf" and p.bay == bay]
    roles = {p.role for p in shelves}
    left, right = cabinet.bay_uprights(bay)
    shared = set(cabinet.bay_uprights(changed))
    faces = {(role, face) for role, face in ((left, "X+"), (right, "X-")) if role not in shared}
    return {"shelves": [(p.role, p.name, p.display_name, p.size, p.position, ids[p.role]) for p in shelves],
            "shelf_holes": sorted(repr(h) for h in plan.holes if h.role in roles),
            "upright_holes": sorted(repr(h) for h in plan.holes if (h.role, h.face) in faces)}


@pytest.mark.parametrize("base, bay, counts", list(_changes()))
def test_changing_one_bays_shelves_leaves_the_other_bays_alone(base, bay, counts):
    try:
        changed = replace(base, bay_shelves=counts)
    except ValueError:
        return                       # no room for that many shelves
    assert _bay_shelves(changed) == counts
    before_plan, after_plan = drilling_plan(base), drilling_plan(changed)
    before_ids, after_ids = _ids(base), _ids(changed)
    for other in range(base.bay_count):
        if other == bay:
            continue
        assert _bay(base, other, before_ids, before_plan, bay) == _bay(changed, other, after_ids, after_plan, bay), other
    # The changed bay keeps the shelf numbers it still has; the others never get them.
    own = [p.role for p in changed.parts() if p.group == "shelf" and p.bay == bay]
    assert own == [f"shelf_b{bay + 1}_{i:02}" for i in range(1, counts[bay] + 1)]
    codes = list(after_ids.values())
    assert len(codes) == len(set(codes))


def _single_bay_configs():
    for preset in PRESETS:
        for extra in ({}, dict(shelf_support="fixed"), dict(shelf_count=0), dict(shelf_count=12)):
            try:
                cabinet = preset.cabinet(**extra)
            except ValueError:
                continue
            if not cabinet.partition_count:
                yield pytest.param(cabinet, id=f"{preset.key}-{extra}")


@pytest.mark.parametrize("cabinet", list(_single_bay_configs()))
def test_a_cabinet_without_partitions_keeps_its_shelf_numbers(cabinet):
    """Unchanged scheme: shelf_NN from the bottom (code 1nn); an L shelf's arm B shelf_NN_b (2nn), its cleat 3nn."""
    shelves = [p for p in cabinet.parts() if p.group == "shelf"]
    own = [p for p in shelves if not p.role.endswith("_b")]
    assert [p.position[2] for p in own] == sorted(p.position[2] for p in own)
    for number, part in enumerate(own, 1):
        assert (part.role, part.name, part.display_name, part_code(part.role)) == (
            f"shelf_{number:02}", f"Shelf_{number:02}", tr("Shelf {number}", number=number), f"1{number:02}")
    arm_b = [p for p in shelves if p.role.endswith("_b")]
    assert [(p.role, part_code(p.role)) for p in arm_b] == [
        (f"shelf_{n:02}_b", f"2{n:02}") for n in range(1, len(arm_b) + 1)]
    cleats = [p.role for p in cabinet.parts() if p.role.endswith("_cleat") and p.role.startswith("shelf_")]
    assert [part_code(r) for r in cleats] == [f"3{n:02}" for n in range(1, len(cleats) + 1)]


@pytest.mark.parametrize("spec", MULTI_BAY.values(), ids=MULTI_BAY)
def test_shelves_of_a_bay_are_named_after_their_bay(spec):
    cabinet = Cabinet(**spec)
    for bay in range(cabinet.bay_count):
        shelves = [p for p in cabinet.parts() if p.group == "shelf" and p.bay == bay]
        assert [p.position[2] for p in shelves] == sorted(p.position[2] for p in shelves)
        for number, part in enumerate(shelves, 1):
            assert part.role == f"shelf_b{bay + 1}_{number:02}" and part.name == f"Shelf_B{bay + 1}_{number:02}"
            assert part_code(part.role) == f"1{bay + 1}{number:02}"
            assert tr("Bay {number}", number=bay + 1) in part.display_name
    assert not [p for p in cabinet.parts() if re.fullmatch(r"shelf_\d+", p.role)]


def test_per_bay_shelf_codes_never_meet_another_code():
    from mobilya.domain.cabinet import MAX_PARTITIONS
    cabinet = Cabinet(width=3000, height=2400, depth=600, partition_count=MAX_PARTITIONS, door_count=2,
                      drawer_count=2, drawer_height=150, bay_shelves=(1, 3, 12, 0, 5), filler_left=50,
                      back_type="none", shelf_support="fixed")
    codes = [part_code(p.role) for p in cabinet.parts()]
    assert len(codes) == len(set(codes)) and all(code.isdigit() or code[:-1].isdigit() for code in codes)
    assert part_code("shelf_b3_12") == "1312" and part_code("shelf_12") == "112"


# ---------------------------------------------------------------------------------------------- JSON
def _export(cabinet_model: dict) -> dict:
    from mobilya.services.materials import load_catalog
    from mobilya.services.project import analyze
    from mobilya.services.project_json import export_data
    project = {"label": "Bölmeli", "code": "AK", "cabinets": [cabinet_model], "solids": []}
    catalog = load_catalog(ROOT_CATALOG)
    return export_data(project, analyze(project["cabinets"], catalog, project_code="AK"), catalog, [])


def test_per_bay_shelves_round_trip_through_the_project_json(tmp_path):
    from mobilya.services.project_json import comparable, read_project, validation_errors, write_json
    cabinet = Cabinet(**MULTI_BAY["wardrobe_partition"])
    exported = _export(dict(model_at(cabinet, label="Dolap"), name="Cabinet"))
    assert validation_errors(exported) == []
    shelves = {p["role"]: p["id"] for p in exported["cabinets"][0]["parts"] if p["group"] == "shelf"}
    assert shelves == {"shelf_b1_01": "AK-D1-1101", **{f"shelf_b2_{n:02}": f"AK-D1-12{n:02}" for n in range(1, 6)}}
    target = tmp_path / "proje.json"
    write_json(exported, target)
    imported = read_project(target)
    rebuilt = Cabinet(**imported.items[0].parameters)
    assert rebuilt == cabinet
    again = _export(dict(model_at(rebuilt, label="Dolap"), name="Cabinet"))
    assert comparable(again) == comparable(exported)


def test_an_older_model_with_shelves_numbered_across_the_bays_still_exports():
    """A file saved before the bays had their own shelf numbers: nothing breaks before its next Apply."""
    from mobilya.services.project_json import validation_errors
    cabinet = Cabinet(**MULTI_BAY["wardrobe_partition"])
    model = dict(model_at(cabinet, label="Eski"), name="Cabinet")
    old = iter(range(1, 100))
    for part in model["parts"]:
        if part["role"].startswith("shelf_"):
            number = next(old)
            part["role"], part["label"] = f"shelf_{number:02}", f"Shelf_{number:02}"
    rows = from_model(model, "M1-D1")
    assert len(rows) == len(model["parts"])
    assert {r.part_id for r in rows if r.part_name.startswith("Shelf_")} == {f"M1-D1-1{n:02}" for n in range(1, 7)}
    assert validation_errors(_export(model)) == []
