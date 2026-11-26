"""November 2026: a metal drawer box (Samet Smartbox): the maker's metal sides with the runners, the wooden bottom
and back cut by its catalogue's formulas, the holes, the lists. The numbers are the catalogue's (Samet general
catalogue pp. 290–295, the Smartbox manual pp. 4–5)."""
import pytest

from mobilya.domain import suppliers
from mobilya.domain.cabinet import GAP_CODE, Cabinet
from mobilya.domain.drilling import drilling_plan
from mobilya.domain.hardware import drilling_notes, hardware
from mobilya.services.cutlist import spec_rows


def _drawers(**values) -> Cabinet:
    base = dict(width=600, height=720, depth=560, drawer_count=3, drawer_height=0, shelf_count=0, door_count=0,
                runner_system="samet_smartbox")
    base.update(values)
    return Cabinet(**base)


def _parts(cabinet: Cabinet) -> dict:
    return {p.role: p for p in cabinet.parts()}


def test_the_library_reads_the_catalogue_and_builds_its_article_numbers():
    runner = suppliers.shipped("runner")["samet_smartbox"]
    box = runner.box
    assert runner.mount == "box" and runner.lengths == (270, 300, 350, 400, 450, 500, 550, 600, 650)
    assert [(h.key, h.side, h.back, h.gallery) for h in box.heights] == [
        ("none", 99, 68, ()), ("single", 155, 116, (147.5,)), ("double", 219, 180, (147.5, 211.5))]
    # The catalogue's own example: 40 kg, 500 mm, white, 16 mm bottom = 127140261.
    assert box.fill(box.package(40, 500)[2], 16, runner.length_digit(500), "white") == "127140261"
    assert box.package(65, 400)[0] == 40 and box.package(65, 450)[0] == 65    # the heavy one from 450 mm
    assert box.fill(box.height("double").holder(18), 18, "", "grey") == "12791873"
    assert runner.holes_for(450) == (37, 69, 389) and runner.holes_for(650) == (37, 69, 357, 549)
    assert suppliers.RunnerSystem.from_json(runner.to_json()) == runner


def test_the_drawer_is_the_makers_sides_with_a_bottom_and_a_back_cut_by_the_formulas():
    cabinet = _drawers(box_height="double")
    parts = _parts(cabinet)
    inside = cabinet.bay_clear_widths()[0]                  # 564 mm between the sides
    left, right = parts["drawer_1_side_l"], parts["drawer_1_side_r"]
    bottom, back = parts["drawer_1_bottom"], parts["drawer_1_back"]
    assert left.bought == right.bought == "metal_side" and "drawer_1_front" not in parts
    assert left.position[0] == 18 and right.position[0] + right.size[0] == pytest.approx(582)
    assert left.size[1] == 500 and left.size[2] == 219                      # the runner's length, the double height
    assert left.position[2] == 18                                           # on the carcass bottom
    assert bottom.size == pytest.approx((inside - 81, 500 - 5, 16)) and bottom.position[2] == pytest.approx(18 + 13)
    assert back.size == pytest.approx((inside - 90, 16, 180)) and back.position[2] == pytest.approx(18 + 13 + 16)
    assert back.position[1] + back.size[1] == pytest.approx(bottom.position[1] + bottom.size[1])     # on its rear end
    assert [cabinet.box_height_of(f"drawer_{k}").key for k in (1, 2, 3)] == ["double"] * 3


def test_a_drawer_too_low_for_the_height_wanted_takes_the_highest_that_fits_and_too_low_for_any_is_refused():
    cabinet = _drawers(drawer_count=4, box_height="double")      # 180 mm a drawer: double does not fit
    assert {cabinet.box_height_of(f"drawer_{k}").key for k in range(1, 5)} == {"single"}
    with pytest.raises(ValueError, match="102 mm"):
        _drawers(drawer_count=8)


def test_the_holes_are_the_catalogues():
    cabinet = _drawers(box_height="single", box_load=65)
    plan = drilling_plan(cabinet)
    carcass = sorted({(h.origin[1], h.origin[2]) for h in plan.holes if h.role == "left" and h.purpose == "slide_carcass"})
    rows = {z for _, z in carcass}
    assert rows == {18 + 32, 240 + 32, 480 + 32}     # the lowest on the bottom, the others on their drawer's line
    first = sorted(y for y, z in carcass if z == 50)
    assert first == [28, 37, 69, 421, 453]          # 500 mm, 65 kg: 37, 69, 37 + 416, and 28 and 453 − 32
    face = [h for h in plan.holes if h.role == "drawer_1_face"]
    fronts = sorted((h.origin[0], h.origin[2]) for h in face if h.purpose == "box_front")
    inside, x0 = 564, 18 - 1.5                      # the face starts 1.5 mm in from the carcass edge
    middle = x0 + inside / 2
    assert {round(x - middle, 3) for x, _ in fronts} == {-(inside - 35) / 2, (inside - 35) / 2}
    assert {z for _, z in fronts} == {18 + 51.5 - 1.5, 18 + 83.5 - 1.5}
    gallery = [h for h in face if h.purpose == "box_gallery"]
    assert len(gallery) == 2 and {h.diameter for h in gallery} == {10} and {h.depth for h in gallery} == {12}
    assert {round(h.origin[0] - middle, 3) for h in gallery} == {-(inside - 29) / 2, (inside - 29) / 2}
    backs = [h for h in plan.holes if h.role == "drawer_1_back"]
    assert sorted({h.origin[2] for h in backs}) == [19, 51] and {h.origin[0] for h in backs} == {9, 474 - 9}
    assert not [h for h in plan.holes if h.role.endswith(("_side_l", "_side_r"))]     # bought: never drilled
    assert not plan.issues


def test_the_cut_list_leaves_the_metal_sides_out_and_the_hardware_list_has_the_packages():
    cabinet = _drawers(box_height="single", box_colour="grey", width=700)
    rows = [r for r in spec_rows(cabinet, "M1") if r.group == "drawer"]
    assert sorted(r.role for r in rows if r.role.startswith("drawer_1")) == ["drawer_1_back", "drawer_1_bottom"]
    items = {i.key: i for i in hardware(cabinet)}
    assert items["samet:127140263"].quantity == 3                     # 40 kg, 500 mm, grey, 16 mm bottom
    assert items["samet:12791823"].quantity == 3                      # back holders, single gallery, 16 mm, grey
    assert items["samet:127901463"].quantity == 3                     # a set of gallery rails a drawer
    assert items["samet_smartbox_stabiliser"].quantity == 3           # 664 mm inside: 600 or wider
    assert "box_screw_4x35" not in items and "bottom_nail" not in items
    assert any("Smartbox" in note for note in drilling_notes(cabinet))


def test_what_the_maker_does_not_offer_is_refused():
    with pytest.raises(ValueError, match="16 / 18"):
        _drawers(drawer_box_thickness=15)
    with pytest.raises(ValueError, match="none, single, double"):
        _drawers(box_height="triple")
    with pytest.raises(ValueError, match="40 / 65"):
        _drawers(box_load=50)
    with pytest.raises(ValueError, match="gap 1|1. bölmenin 1"):
        Cabinet(width=800, height=720, depth=560, shelf_count=2, door_count=1, gap_drawers=(GAP_CODE + 1,),
                runner_system="samet_smartbox")


def test_a_drawer_between_the_shelves_stands_on_the_shelf_below():
    cabinet = Cabinet(width=800, height=720, depth=560, shelf_count=2, door_count=0, gap_drawers=(GAP_CODE + 1,),
                      runner_system="samet_smartbox")
    parts = _parts(cabinet)
    side, bottom = parts["drawer_11_side_l"], parts["drawer_11_bottom"]
    assert side.position[2] == 18 and bottom.size[0] == pytest.approx(764 - 81)
    assert any(h.purpose == "box_front" for h in drilling_plan(cabinet).holes)
