"""November 2026: the saw plan tried several ways, kept for the least waste or the biggest offcuts, and measured."""
import pytest

from mobilya.domain.presets import PRESETS_BY_KEY as P
from mobilya.services import nesting as N
from mobilya.services.cutlist import from_project
from mobilya.services.materials import Catalog, load_catalog
from tests.helpers import ROOT_CATALOG, fake_model

CABINETS = ([P["kitchen_drawer_base"].cabinet(width=w) for w in (600, 800, 450, 900)]
            + [P["kitchen_wall"].cabinet(width=w) for w in (600, 800, 450, 900, 600, 500)]
            + [P["wardrobe_partition"].cabinet(), P["bookcase"].cabinet(), P["chest_of_drawers"].cabinet()])


@pytest.fixture(scope="module")
def rows():
    return from_project([fake_model(c, f"D{i}") for i, c in enumerate(CABINETS)])


@pytest.fixture(scope="module")
def catalog():
    return load_catalog(ROOT_CATALOG)


def _single(rows, catalog):
    """Today's single plan before November 2026: the first way of every list."""
    layouts = []
    for (material, thickness), pieces in N._groups(rows, catalog).items():
        layouts += N._saw_plan(pieces, catalog, material, thickness, [], N.SAW_ORDERS[0], "short", "shorter",
                               "first")[0]
    return layouts


def test_the_plan_never_needs_more_sheets_and_keeps_less_waste(rows, catalog):
    single = _single(rows, catalog)
    plan = N.nest(rows, catalog, goal="waste")
    assert len(plan.layouts) <= len(single)
    assert N.summary(plan.layouts).waste <= N.summary(single).waste + 1e-6
    assert sorted(p.key or p.label for l in plan.layouts for p in l.placements) == \
        sorted(p.key or p.label for l in single for p in l.placements)
    for layout in plan.layouts:
        assert N.layout_problems(layout, catalog.kerf) == []


def test_big_offcuts_keep_a_bigger_offcut_than_least_waste(rows, catalog):
    waste = N.summaries(N.nest(rows, catalog, goal="waste"))
    offcut = N.summaries(N.nest(rows, catalog, goal="offcut"))
    assert {k: s.sheets for k, s in waste.items()} == {k: s.sheets for k, s in offcut.items()}
    assert all(offcut[k].largest_area >= waste[k].largest_area - 0.005 for k in waste)
    assert any(offcut[k].largest_area > waste[k].largest_area + 0.1 for k in waste)


def test_the_summary_adds_up_and_the_goal_is_kept_in_the_catalogue(rows, catalog):
    plan = N.nest(rows, catalog)
    for found in N.summaries(plan).values():
        assert found.parts + found.offcuts + found.waste == pytest.approx(found.area)
        assert found.largest[0] >= found.largest[1] >= N.MIN_OFFCUT_WIDTH
    data = Catalog(nest_goal="offcut").to_json()
    assert Catalog.from_json(data).nest_goal == "offcut"
    assert Catalog.from_json({**data, "nest_goal": "rubbish"}).nest_goal == "waste"
