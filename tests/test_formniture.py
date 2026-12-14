"""Formniture (November 2026): the door designer's model, its fit on a door, and its link to Freeniture's fronts."""
from dataclasses import replace
import math

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import drilling_plan
from mobilya.services import overrides as ov
from formniture.domain import catalog, paths as P, tools, words
from formniture.domain.build import MIN_WALL, build, design_line, fits
from formniture.domain.design import Design, Pass, normalise, parse
from formniture.services import library
from formniture.services.session import Target, apply_changes, target_from

ARCHED = catalog.SHIPPED["Arched"]


@pytest.fixture(autouse=True)
def english():
    """The reasons are compared in English (the source); the Turkish catalogue is checked by test_i18n."""
    from mobilya import i18n
    before = i18n.language()
    i18n.set_language("en")
    yield
    i18n.set_language(before)


# ------------------------------------------------------------------------------------------------ the text
def test_every_shipped_design_reads_back_in_its_one_form_and_fits_a_usual_door():
    for key, text in catalog.SHIPPED.items():
        design = parse(text)
        assert normalise(design.text()) == design.text() == normalise(text)
        assert design.name == key
        assert fits(design, 446, 716, 18) == "", key


def test_a_design_text_is_canonical_and_quoted_names_survive():
    text = 'design   name="Benim kapağım" frame=60 frame_top=80 top=arch rise=70; line tool=v90 depth=4 sharp'
    design = parse(text)
    assert design.name == "Benim kapağım" and design.top_frame == 80 and design.bottom_frame == 60
    assert design.text() == 'design name="Benim kapağım" frame=60 frame_top=80 top=arch rise=70; ' \
                            'line tool=V90 depth=4 sharp'


@pytest.mark.parametrize("text", [
    "", "frame=70", "design frame=-5", "design top=round rise=5", "design top=arch",
    "design top=cathedral rise=50 shoulder=60", "design; spiral tool=E6", "design; line tool=X6 depth=3",
    "design; pocket tool=E12 depth=0", "design; line tool=E6 depth=3 sharp", "design; cutout tool=V90",
    "design; pocket tool=E6 depth=3 pitch=50", "design edge=bevel:3", "design; grooves tool=V90 depth=2 pitch=2",
])
def test_bad_designs_are_refused_with_a_reason(text):
    with pytest.raises(ValueError):
        normalise(text)


def test_tool_codes_and_their_sections():
    assert tools.parse("v90").code == "V90" and tools.parse("V90x25").diameter == 25
    assert tools.parse("E12").code == "E12" and tools.parse("b 6").code == "B6"
    v = tools.parse("V90")
    assert v.cutting_height() == pytest.approx(16)
    assert v.half_width(5) == pytest.approx(5)              # a 90° V: as wide on each side as it is deep
    assert v.section(5, 1) == [pytest.approx((-6, 1)), pytest.approx((0, -5)), pytest.approx((6, 1))]
    e = tools.parse("E10")
    assert e.section(4, 1)[0] == pytest.approx((-5, 1)) and e.half_width(4) == 5
    b = tools.parse("B12")
    assert b.height_at(6) == pytest.approx(6) and b.height_at(0) == 0 and math.isinf(b.height_at(7))
    with pytest.raises(ValueError):
        tools.parse("V10")
    with pytest.raises(ValueError):
        tools.parse("E6x3")


# ------------------------------------------------------------------------------------------------ the lines
def test_offsets_keep_lines_parallel_and_arcs_concentric():
    square = P.rectangle(0, 0, 100, 50, 10)
    inner = P.offset(square, 15)                    # the corner radius vanishes: sharp corners
    assert inner.points() == [pytest.approx(p) for p in [(15, 15), (85, 15), (85, 35), (15, 35)]]
    outer = P.offset(square, -5, sharp=False)
    assert P.area(outer) == pytest.approx(P.area(square) + 5 * P.length(square) + math.pi * 25, rel=1e-6)
    with pytest.raises(P.OffsetError):
        P.offset(square, 30)
    line = design_line(parse(ARCHED), 446, 716)
    moved = P.offset(line, 10)
    assert P.bounds(moved) == pytest.approx((80, 80, 366, 636), abs=1e-6)
    assert min(P.distance(moved, p) for p in P.sample(line, 5)) == pytest.approx(10, abs=0.05)


def test_a_cathedral_line_has_its_shoulders_and_its_apex():
    design = parse("design frame=70 top=cathedral rise=110 shoulder=30")
    line = design_line(design, 446, 716)
    assert P.bounds(line) == pytest.approx((70, 70, 376, 646), abs=0.1)
    assert P.contains(line, (223, 640)) and not P.contains(line, (75, 640))
    assert P.simple(line) and P.area(line) > 0


def _arcs(line):
    return [(p0, p1, b) for p0, p1, b in line.segments() if abs(b) > 1e-9]


@pytest.mark.parametrize("where", ["top", "bottom"])
def test_an_inverse_arch_dips_into_the_panel(where):
    """December 2026: an inverse arch (ters kemer) starts at the frame's corners and dips into the panel by its rise
    in the middle: the bottom of a wall unit's door, the top of a drawer front under an arched door."""
    flat = design_line(parse("design frame=70"), 446, 716)
    text = "design frame=70 top=inverse rise=60" if where == "top" else "design frame=70 bottom=inverse bottom_rise=60"
    design = parse(text)
    assert design.text() == text
    line = design_line(design, 446, 716)
    assert P.bounds(line) == pytest.approx((70, 70, 376, 646), abs=0.1)       # its corners are the frame's
    arc, = _arcs(line)
    centre, radius, _ = P.arc_of(*arc)
    middle = 646 - 60 if where == "top" else 70 + 60
    assert math.dist(centre, (223, middle)) == pytest.approx(radius, abs=0.05)  # through the middle point, dipped
    assert P.contains(line, (223, middle + (-3 if where == "top" else 3)))
    assert not P.contains(line, (223, middle + (3 if where == "top" else -3)))
    assert P.simple(line) and P.area(line) < P.area(flat)
    assert fits(parse(text + "; line tool=V90 depth=5 sharp; pocket tool=E12 depth=5"), 446, 716, 18) == ""
    with pytest.raises(ValueError):
        design_line(parse("design frame=70 top=inverse rise=200"), 446, 716)   # more than half the panel's width


def test_the_flat_corners_of_a_design_line_by_their_style():
    """December 2026: the flat corners of the design line rounded (as before), coved (a quarter circle cut into the
    panel about the corner), chamfered or stepped (a square notch), ``corner`` their size."""
    plain = design_line(parse("design frame=70"), 446, 716)
    styles = {}
    for style in ("round", "cove", "chamfer", "step"):
        text = f"design frame=70 corner=25" + ("" if style == "round" else f" corner_style={style}")
        design = parse(text)
        assert design.corner_style == style and design.text() == text
        styles[style] = line = design_line(design, 446, 716)
        assert P.simple(line) and P.bounds(line) == pytest.approx((70, 70, 376, 646), abs=0.1)
        assert not P.contains(line, (72, 72))                                   # the corner itself is gone
        assert P.contains(line, (223, 358))
    cove = _arcs(styles["cove"])
    assert len(cove) == 4
    assert {tuple(round(c, 3) for c in P.arc_of(*arc)[0]) for arc in cove} == {(70, 70), (376, 70), (376, 646),
                                                                                (70, 646)}
    assert all(P.arc_of(*arc)[1] == pytest.approx(25) for arc in cove)
    assert P.contains(styles["round"], (90, 72)) and not P.contains(styles["cove"], (90, 72))
    assert not _arcs(styles["chamfer"]) and len(styles["chamfer"].vertices) == 8
    assert not _arcs(styles["step"]) and len(styles["step"].vertices) == 12
    assert (95, 95) in {(round(x, 6), round(y, 6)) for x, y, _ in styles["step"].vertices}   # the notch's corner
    area = P.area(plain)
    assert P.area(styles["chamfer"]) == pytest.approx(area - 4 * 25 * 25 / 2, abs=0.5)
    assert P.area(styles["step"]) == pytest.approx(area - 4 * 25 * 25, abs=0.5)
    assert P.area(styles["cove"]) == pytest.approx(area - math.pi * 25 * 25, abs=1)
    for style in ("cove", "chamfer", "step"):                                     # the shipped passes run on them
        assert fits(parse(f"design frame=70 corner=25 corner_style={style}; line tool=V90 depth=5 sharp; "
                          "pocket tool=E12 depth=5"), 446, 716, 18) == "", style
    with pytest.raises(ValueError):
        parse("design frame=70 corner_style=cove")                               # a style needs its size
    with pytest.raises(ValueError):
        parse("design frame=70 corner=20 corner_style=wavy")
    with pytest.raises(ValueError):
        design_line(parse("design frame=70 corner=200 corner_style=step"), 446, 716)   # larger than the panel


def test_corner_styles_and_the_inverse_arch_in_words():
    design = parse("design frame=70 top=inverse rise=40 corner=20 corner_style=cove; pocket tool=E12 depth=4")
    assert words.summary(design) == "Frame 70 · Inverse arch 40 · Cove corners 20 · 1 pass"
    assert words.summary(parse("design frame=70 corner=20; pocket tool=E12 depth=4")) == "Frame 70 · R20 · 1 pass"


# ------------------------------------------------------------------------------------------------ on a door
def test_a_design_on_a_door_its_passes_and_how_deep_they_reach():
    m = build(parse(ARCHED), 446, 716, 18)
    assert len(m.floors) == 1 and [s.kind for s in m.sweeps] == ["line", "pocket"]
    assert m.depth_at("A", 223, 300) == pytest.approx(5)            # the panel
    assert m.depth_at("A", 70, 300) == pytest.approx(5)             # the bottom of the V on the design line
    assert m.depth_at("A", 66, 300) == pytest.approx(1)             # up its outer side
    assert m.depth_at("A", 30, 300) == 0 and m.depth_at("B", 223, 300) == 0
    glass = build(parse(catalog.SHIPPED["Glass"]), 446, 716, 18)
    assert glass.cut_through() and glass.depth_at("A", 223, 358) == 18
    assert glass.depth_at("B", 75, 300) == pytest.approx(8)         # the rebate behind the opening's edge


def test_a_design_that_does_not_fit_says_why():
    design = parse(ARCHED)
    assert "frame" in fits(design, 150, 700, 18)
    assert "too deep" in fits(parse("design frame=60; pocket tool=E12 depth=16"), 400, 700, 18)
    assert "V cutter reaches" in fits(parse("design frame=60; line tool=V120 depth=12"), 400, 700, 30)
    assert "too large" in fits(parse("design frame=60; pocket offset=80 tool=E20 depth=4"), 300, 700, 18)
    meet = parse("design frame=60; pocket tool=E12 depth=9; pocket tool=E12 depth=8 face=B")
    assert f"{MIN_WALL:g} mm must stay" in fits(meet, 400, 700, 18)
    assert fits(replace(meet, passes=meet.passes[:1] + (replace(meet.passes[1], depth=6),)), 400, 700, 18) == ""


def test_grooves_spread_evenly_and_run_off_the_edges_when_asked():
    m = build(parse("design frame=0; grooves tool=V90 depth=3 pitch=100 through"), 400, 700, 18)
    assert [s.path.points()[0][0] for s in m.sweeps] == pytest.approx([100, 200, 300])
    assert all(s.path.points()[0][1] < 0 and s.path.points()[1][1] > 700 for s in m.sweeps)
    framed = build(parse("design frame=70; grooves tool=V90 depth=3 count=2"), 400, 700, 18)
    xs = [s.path.points()[0][0] for s in framed.sweeps]
    assert xs == pytest.approx([70 + 260 / 3, 70 + 520 / 3])
    assert all(s.path.points()[0][1] == pytest.approx(73) for s in framed.sweeps)   # inside the line


def test_words():
    design = parse(ARCHED)
    assert words.summary(design) == "Frame 70 · Arch 80 · 2 passes"
    assert words.describe_pass(design.passes[0]) == "Line: V cutter 90° Ø32, 5 mm deep, square corners"
    assert catalog.shown_name("Glass") == "Glass opening" and catalog.shown_name("Mine") == "Mine"


# ------------------------------------------------------------------------------------------------ on Freeniture's fronts
CABINET = Cabinet(door_count=2)


def test_a_front_takes_a_design_as_its_exception_and_keeps_it_when_it_no_longer_fits():
    cabinet = ov.change(CABINET, [("door_1", "design", ARCHED.replace("frame=70", "frame=70 "))])
    assert cabinet.overrides_by_role()["door_1"]["design"] == parse(ARCHED).text()
    assert set(cabinet.front_machining()) == {"door_1"}
    assert not cabinet.blocked_exceptions()
    lowered = replace(cabinet, width=400)                   # 197 mm doors: the arch lowered to a half circle
    assert set(lowered.front_machining()) == {"door_1"} and not lowered.blocked_exceptions()
    assert "lowered" in lowered.front_machining()["door_1"].notes[0]
    narrow = replace(cabinet, width=300)                    # 147 mm doors: no room for two 70 mm frames
    assert "frame leaves no panel" in narrow.blocked_exceptions()[("door_1", "design")]
    assert narrow.front_machining() == {}
    with pytest.raises(ValueError):
        ov.change(CABINET, [("left", "design", ARCHED)])     # a side takes no design


def test_a_design_meeting_a_hinge_cup_is_refused_and_a_chipboard_front_is_only_reported():
    with pytest.raises(ValueError, match="Formniture"):
        ov.change(CABINET, [("door_1", "design", "design frame=20; pocket tool=E12 depth=8")])
    cabinet = ov.change(CABINET, [("door_1", "design", "design frame=60; pocket tool=E12 depth=4")])
    codes = {issue.code for issue in drilling_plan(cabinet).issues}
    assert "design_material" in codes and "design_hole" not in codes


def test_the_edge_profile_of_a_design_unbands_the_front_and_shows_in_the_cut_list():
    from mobilya.services.cutlist import profile_texts
    text = "design name=Shaker frame=70 edge=roundover:3; pocket tool=E12 depth=4"
    cabinet = ov.change(CABINET, [("door_2", "design", text)])
    door = next(p for p in cabinet.parts() if p.role == "door_2")
    assert len(door.band_off) == 4
    assert [c.kind for c in cabinet.own_operations()["door_2"]] == ["roundover"] * 4
    assert profile_texts(cabinet)["door_2"].startswith("Formniture: Shaker")


def test_a_cabinet_wide_cnc_design_leaves_a_front_with_its_own_design():
    cabinet = ov.change(replace(CABINET, front_design="shaker"), [("door_1", "design", ARCHED)])
    cuts = cabinet.own_operations()
    assert "door_2" in cuts and "door_1" not in cuts


def test_this_part_shows_the_design_of_a_front_and_a_framed_door_cannot_take_one():
    from mobilya.services.part_editor import describe
    cabinet = ov.change(CABINET, [("door_1", "design", ARCHED)])
    info = describe(cabinet, ["door_1"]).design
    assert info.text == parse(ARCHED).text() and info.name == "Arched" and info.usable and not info.reason
    assert describe(cabinet, ["door_2"]).design.text == ""
    assert describe(cabinet, ["left"]).design == ()
    framed = ov.change(CABINET, [("door_2", "style", "framed")])
    assert describe(framed, ["door_2"]).design.usable is False


def test_the_round_trip_target_and_its_changes():
    cabinet = Cabinet(door_count=1, drawer_count=2, drawer_height=150, shelf_count=0)
    roles = [p.role for p in cabinet.parts() if p.group == "front"]
    door = next(r for r in roles if r.startswith("door_"))
    target = target_from(cabinet, "Doc", "Cabinet", "Base unit", door)
    assert target.linked and target.size[2] == 18 and target.text == ""
    assert {role for role, _, _ in target.others} == {r for r in roles if r != door}
    changes, skipped = apply_changes(target, parse(ARCHED).text(), everywhere=True)
    assert changes[0] == (door, "design", parse(ARCHED).text())
    assert skipped                                          # the low drawer fronts have no room for the arch
    assert apply_changes(target, "")[0] == [(door, "design", None)]
    with pytest.raises(ValueError):
        target_from(cabinet, "Doc", "Cabinet", "Base unit", "left")
    assert not Target().linked and "Loose door" in Target().heading()


def test_own_designs_are_kept_apart_from_the_shipped_ones(tmp_path):
    design = parse(ARCHED)
    assert library.save(tmp_path, "  Benim   kemerim ", design) == "Benim kemerim"
    assert library.own(tmp_path)["Benim kemerim"].name == "Benim kemerim"
    with pytest.raises(ValueError):
        library.save(tmp_path, "Benim kemerim", design)
    library.save(tmp_path, "Benim kemerim", replace(design, frame=60), replace_existing=True)
    assert library.own(tmp_path)["Benim kemerim"].frame == 60
    with pytest.raises(ValueError):
        library.save(tmp_path, "Shaker", design)
    rows = library.every(tmp_path)
    assert [own for *_, own in rows].count(True) == 1 and len(rows) == len(catalog.SHIPPED) + 1
    library.delete(tmp_path, "Benim kemerim")
    assert library.own(tmp_path) == {}
    (tmp_path / library.FILE).write_text("{not json", encoding="utf-8")
    assert library.own(tmp_path) == {}


def test_a_new_design_and_the_passes_by_hand():
    blank = catalog.blank("Yeni")
    assert blank.name == "Yeni" and len(blank.passes) == 1
    design = replace(blank, passes=blank.passes + (Pass("cutout", "E10"),))
    assert fits(design, 446, 716, 18) == "" and isinstance(design, Design)
