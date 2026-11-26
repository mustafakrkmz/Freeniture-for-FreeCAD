"""The installation drawing (montaj resmi): numbering, running dimensions, rails, service points and the PDF."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

from dataclasses import asdict

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.kitchen import place_on_wall
from mobilya.domain.room import new_opening, preset
from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.services.cutlist import unit_ids
from mobilya.services.installation import (
    HANGER_RAIL_DROP, RAIL_END_INSET, RAIL_PLUG_SPACING, install_plan, installation_order, needs_room, numbers_text,
    plug_points, wall_chain,
)
from mobilya.services.kitchen import kitchen_template
from tests.helpers import pdf_page_count


def _template(key):
    room, units = kitchen_template(key)
    models = [{"name": f"C{i}", "label": u["label"], "parameters": u["spec"], "placement": u["placement"]}
              for i, u in enumerate(units)]
    return room, models


def _unit(room, name, spec, wall, offset, elevation=0.0):
    return {"name": name, "label": name, "parameters": asdict(spec),
            "placement": place_on_wall(room, spec, wall, offset, elevation)}


# --- the order of work ---------------------------------------------------------------------------------
def test_an_l_kitchen_is_numbered_tall_base_wall_from_the_corner_outward():
    room, models = _template("l_30_23")
    fitted = installation_order(room, models, unit_ids(models, "P1"))
    numbered = [(f.number, f.group, f.wall, f.start) for f in fitted if f.number]
    # The fridge (the tall unit) first; then the base units from the L corner (wall 1's end) back along wall 1 and on
    # along wall 2; the wall units the same way.
    assert numbered[0] == (1, "tall", 1, 0.0)
    assert [(n, w, s) for n, g, w, s in numbered if g == "base"] == [
        (2, 1, 2100.0), (3, 1, 1800.0), (4, 1, 1200.0), (5, 1, 600.0), (6, 2, 900.0)]
    assert [(n, w, s) for n, g, w, s in numbered if g == "wall"] == [
        (7, 1, 2100.0), (8, 1, 1800.0), (9, 1, 600.0), (10, 2, 338.0), (11, 2, 1700.0)]
    slots = [f for f in fitted if f.slot]
    assert slots and all(f.number == 0 for f in slots)          # appliance slots are dimensioned, not numbered
    assert fitted[0].code == "P1-D1"


def test_the_running_dimensions_start_at_the_corner_and_close_to_the_wall():
    room, models = _template("l_30_23")
    plan = install_plan(room, models)
    one, two = plan.walls[1], plan.walls[2]
    assert (one.origin, two.origin) == ("end", "start")       # both measured from the L corner
    assert one.floor.closes and one.floor.total == 3000.0
    assert one.floor.running(3000.0) == 0.0 and one.floor.running(0.0) == 3000.0
    assert [(s.kind, s.width) for s in two.floor.segments] == [("free", 900.0), ("unit", 800.0), ("slot", 600.0)]
    assert [(s.kind, s.width, s.number) for s in two.upper.segments][:2] == [("free", 338.0, 0), ("unit", 562.0, 10)]


def test_fillers_get_their_own_dimension_and_an_overlap_does_not_close():
    room = preset("single", [2000])
    first = Cabinet(width=600, filler_left=50)
    models = [_unit(room, "A", first, 1, 0.0), _unit(room, "B", Cabinet(width=600), 1, 650.0)]
    chain = wall_chain(installation_order(room, models), 1, "floor", 2000.0, "start")
    assert [(s.kind, s.width) for s in chain.segments] == [("filler", 50.0), ("unit", 600.0), ("unit", 600.0),
                                                          ("free", 750.0)]
    assert chain.closes and chain.marks == [0.0, 50.0, 650.0, 1250.0, 2000.0]
    overlapping = [_unit(room, "A", Cabinet(width=600), 1, 0.0), _unit(room, "B", Cabinet(width=600), 1, 500.0)]
    plan = install_plan(room, overlapping)
    assert not plan.walls[1].floor.closes and plan.walls[1].floor.overlap == 100.0
    assert any("100" in warning for warning in plan.warnings)


def test_wall_units_hang_on_one_rail_with_plugs_at_the_stated_spacing():
    room, models = _template("straight_36")
    plan = install_plan(room, models)
    rails = plan.walls[1].rails
    assert all(r.top == 1450.0 + 720.0 - HANGER_RAIL_DROP for r in rails)
    assert [(r.start, r.end) for r in rails] == [(600.0, 1000.0), (1600.0, 2200.0), (3000.0, 3600.0)]  # hood
    for rail in rails:
        assert rail.plugs[0] == rail.start + RAIL_END_INSET and rail.plugs[-1] == rail.end - RAIL_END_INSET
        assert all(b - a <= RAIL_PLUG_SPACING for a, b in zip(rail.plugs, rail.plugs[1:]))
    assert plug_points(0.0, 1200.0) == (50.0, 417.0, 783.0, 1150.0)
    hangers = next(s for s in plan.supplies if s.source == "standard" and s.unit != "m" and s.name == tr("Wall-cabinet hanger, concealed and adjustable"))
    assert hangers.quantity == 2 * 3


def test_service_points_behind_a_side_or_beside_a_plug_are_warned_about():
    room = preset("single", [2000])
    room = room.with_opening(new_opening(room, "socket", 1, position=605.0, elevation=400.0))     # behind a side
    room = room.with_opening(new_opening(room, "water", 1, position=300.0, elevation=500.0))      # inside a unit
    room = room.with_opening(new_opening(room, "socket", 1, position=1270.0, elevation=1900.0))   # beside a plug
    models = [_unit(room, "A", Cabinet(width=600, height=820, plinth_height=100), 1, 0.0),
              _unit(room, "B", Cabinet(width=600, height=820, plinth_height=100), 1, 600.0),
              _unit(room, "W", Cabinet(width=600, height=720, depth=320), 1, 1200.0, 1450.0)]
    points = install_plan(room, models).walls[1].services
    side = next(p for p in points if p.along == 605.0)
    water = next(p for p in points if p.kind == "water")
    high = next(p for p in points if p.along == 1270.0)
    assert side.problems and water.behind == "1" and not water.problems
    assert high.problems and high.height == 1900.0 and high.running == 1270.0


def test_a_project_without_a_room_gets_one_sentence(qt_app, tmp_path):
    from mobilya.ui.installation_pdf import write_installation_pdf
    with pytest.raises(FurnitureError) as error:
        install_plan(None, [{"name": "A", "parameters": asdict(Cabinet()), "placement": {}}])
    assert str(error.value) == needs_room() and str(error.value).count(".") == 1
    target = tmp_path / "montaj.pdf"
    with pytest.raises(FurnitureError):
        write_installation_pdf(None, [], target)
    assert not target.exists()


def test_numbers_text_shortens_runs():
    assert numbers_text([1, 2, 3, 5, 7, 8]) == "1–3, 5, 7, 8"


# --- the PDF -------------------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def qt_app():
    from mobilya.ui.qt import QApplication
    return QApplication.instance() or QApplication([])


@pytest.mark.parametrize("key, pages", [("l_30_23", 4), ("island_42", 4), ("galley_30", 4)])
def test_the_installation_pdf_has_the_sheet_the_plan_and_every_wall(qt_app, tmp_path, key, pages):
    """Sheet + plan + a page per wall with units (+ the island)."""
    from mobilya.ui.installation_pdf import write_installation_pdf
    room, models = _template(key)
    target = tmp_path / f"{key}.pdf"
    assert write_installation_pdf(room, models, target, "Demo", unit_ids(models, "P1")) == str(target)
    assert pdf_page_count(target) == (pages, True)
    assert sorted(p.name for p in tmp_path.iterdir()) == [f"{key}.pdf"]          # no temporary file left
    with pytest.raises(FurnitureError):                                          # never replaced
        write_installation_pdf(room, models, target)
