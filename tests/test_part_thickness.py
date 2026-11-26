"""November 2026: a board in a thickness of its own ("This part" ▸ Board thickness): a 25 mm top in an 18 mm cabinet.
The board keeps its outer face (a side its outside, the top its top, the bottom and a shelf their underside, a
partition its centre); the boards meeting it get shorter, so the cabinet's outer size stays; the holes follow the
boards as built; where a drawer runs on the board it is refused with the reason."""
from dataclasses import replace

import pytest

from mobilya.domain import drilling
from mobilya.domain.cabinet import Cabinet, override_keys
from mobilya.domain.cabinet_exceptions import setting_text
from mobilya.domain.expressions import evaluate
from mobilya.domain.overrides import Override
from mobilya.services import overrides as ov
from mobilya.services import part_editor

WARDROBE = Cabinet(width=1000, height=2000, depth=560, plinth_height=100, shelf_count=4, partition_count=1,
                   door_count=2, back_type="groove")


def _thick(cabinet, *pairs):
    return replace(cabinet, overrides=tuple(Override(role, "thickness", value) for role, value in pairs))


def _parts(cabinet):
    return {p.role: p for p in cabinet.parts()}


def _native(cabinet):
    """Every part's expressions give its size and place (the FreeCAD model is built from them)."""
    values = cabinet.expression_values()
    for part in cabinet.parts():
        for expressions, numbers in ((part.size_expressions, part.size), (part.position_expressions, part.position)):
            for expression, number in zip(expressions, numbers):
                if expression:
                    assert evaluate(expression, values) == pytest.approx(number, abs=1e-3), (part.role, expression)


def test_a_thicker_top_keeps_its_top_and_the_sides_get_shorter():
    rule, top = _parts(WARDROBE), _parts(_thick(WARDROBE, ("top", 25)))
    assert top["top"].size[2] == 25 and top["top"].position[2] + 25 == WARDROBE.height
    for role in ("left", "right", "partition_1", "back"):
        assert top[role].size[2] == pytest.approx(rule[role].size[2] - 7), role
    # the back still reaches into the top's groove, as deep as before
    assert top["back"].position[2] + top["back"].size[2] - top["top"].position[2] == pytest.approx(
        rule["back"].position[2] + rule["back"].size[2] - rule["top"].position[2])
    assert top["bottom"] == rule["bottom"] and top["shelf_b1_01"] == rule["shelf_b1_01"]
    _native(_thick(WARDROBE, ("top", 25)))


def test_a_side_a_partition_a_shelf_and_the_bottom():
    rule = _parts(WARDROBE)
    left = _parts(_thick(WARDROBE, ("left", 25)))
    assert left["left"].position[0] == 0 and left["left"].size[0] == 25
    for role in ("bottom", "plinth", "shelf_b1_01", "back"):
        assert left[role].position[0] == pytest.approx(rule[role].position[0] + 7), role
        assert left[role].size[0] == pytest.approx(rule[role].size[0] - 7), role
    assert left["shelf_b1_01"].position[0] - left["left"].size[0] == pytest.approx(1)       # its play stays
    assert left["right"] == rule["right"] and left["shelf_b2_01"] == rule["shelf_b2_01"]
    partition = _parts(_thick(WARDROBE, ("partition_1", 30)))
    assert partition["partition_1"].size[0] == 30
    assert partition["partition_1"].position[0] + 15 == pytest.approx(rule["partition_1"].position[0] + 9)  # centre
    assert partition["shelf_b1_01"].size[0] == pytest.approx(rule["shelf_b1_01"].size[0] - 6)
    assert partition["shelf_b2_01"].position[0] == pytest.approx(rule["shelf_b2_01"].position[0] + 6)
    shelf = _parts(_thick(WARDROBE, ("shelf_b1_02", 25), ("bottom", 12)))
    assert shelf["shelf_b1_02"].position[2] == rule["shelf_b1_02"].position[2] and shelf["shelf_b1_02"].size[2] == 25
    assert shelf["bottom"].position[2] == rule["bottom"].position[2] and shelf["bottom"].size[2] == 12
    assert shelf["left"] == rule["left"]                            # the bottom lies between the sides
    assert shelf["partition_1"].size[2] == pytest.approx(rule["partition_1"].size[2] + 6)
    for cabinet in (_thick(WARDROBE, ("left", 25)), _thick(WARDROBE, ("partition_1", 30)),
                    _thick(WARDROBE, ("shelf_b1_02", 25), ("bottom", 12))):
        assert not cabinet.blocked_exceptions()
        _native(cabinet)


def test_the_splits_boards_take_a_thickness_too():
    split = replace(WARDROBE, splits=("B1G3 x = =",), fixed_shelves=("shelf_b1_02", "shelf_b1_03"))
    assert "thickness" in override_keys("upright_b1g3_1") and "thickness" in override_keys("ishelf_b1g3_1_1")
    assert "thickness" not in override_keys("door_1") and "thickness" not in override_keys("back")
    rule, thick = _parts(split), _parts(_thick(split, ("shelf_b1_02", 25)))
    assert thick["upright_b1g3_1"].size[2] == pytest.approx(rule["upright_b1g3_1"].size[2] - 7)   # stands on it


def test_the_holes_follow_the_boards_as_built():
    rule = drilling.drilling_plan(WARDROBE)
    cabinet = _thick(WARDROBE, ("top", 25))
    plan = drilling.drilling_plan(cabinet)
    assert len(plan.holes) == len(rule.holes)
    bottom = _thick(WARDROBE, ("bottom", 25))
    left = next(g for g in drilling.drilling_plan(bottom).grooves if g.role == "left")
    parts = _parts(bottom)          # the groove in the side starts in the thicker bottom's groove
    assert left.low[2] == pytest.approx(parts["bottom"].position[2] + 25 - bottom.back_seat_depth)
    thin = drilling.drilling_plan(_thick(WARDROBE, ("left", 12)))
    pins = [h for h in thin.holes if h.role == "left" and h.purpose == "shelf_pin"]
    assert pins and all(h.depth <= 12 - drilling.MIN_WALL for h in pins)
    assert any("12 mm" in issue.message for issue in thin.issues)


def test_refused_where_a_drawer_runs_on_the_side():
    drawers = Cabinet(width=600, height=720, depth=560, shelf_count=0, door_count=0, drawer_count=3)
    blocked = _thick(drawers, ("left", 25)).blocked_exceptions()
    assert blocked[("left", "thickness")]                       # with the reason
    assert _parts(_thick(drawers, ("left", 25)))["left"].size[0] == 18           # kept as the rule makes it
    assert not _thick(drawers, ("top", 30)).blocked_exceptions()


def test_this_part_offers_the_thickness():
    page = part_editor.describe(WARDROBE, ["top"])
    setting = page.setting("thickness")
    assert setting.group == "part" and setting.value == 18
    assert (setting.minimum, setting.maximum) == (15, 60)             # Minifix 15 needs 15 mm boards
    shelf = part_editor.describe(WARDROBE, ["shelf_b1_01"]).setting("thickness")
    assert (shelf.minimum, shelf.maximum) == (6, 60)
    changed = ov.change(WARDROBE, [("top", "thickness", 25)])
    setting = part_editor.describe(changed, ["top"]).setting("thickness")
    assert (setting.value, setting.rule, setting.changed) == (25, 18, True)
    assert "25" in setting_text(changed, Override("top", "thickness", 25))
    both = part_editor.describe(WARDROBE, ["left", "right"]).setting("thickness")
    assert both.exact and both.minimum == 15                        # one value typed for both sides
    door = next(p.role for p in WARDROBE.parts() if p.role.startswith("door_"))
    assert part_editor.describe(WARDROBE, [door]).setting("thickness") is None
    rows = {p.role: p.cut_dimensions for p in changed.parts()}
    assert rows["top"][2] == 25 and rows["left"][2] == 18


def test_not_offered_where_it_cannot_change():
    drawers = Cabinet(width=600, height=720, depth=560, shelf_count=0, door_count=0, drawer_count=3)
    assert part_editor.describe(drawers, ["left"]).setting("thickness") is None        # drawer runners on it
    assert part_editor.describe(drawers, ["top"]).setting("thickness") is not None
