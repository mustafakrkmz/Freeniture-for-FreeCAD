"""November 2026: Lamello Cabineo as a carcass connector, its four types (Lamello drilling system brochure EN: the
articles pp. 10–17, 30–31; the machining drawing "on the surface", pp. 32–33)."""
from dataclasses import replace

import pytest

from mobilya.domain.cabinet import CABINEO_TYPES, Cabinet
from mobilya.domain.drilling import drilling_plan
from mobilya.domain.hardware import drilling_notes, hardware
from mobilya.domain.presets import PRESETS_BY_KEY as P

BASE = replace(P["kitchen_base"].cabinet(), connector="cabineo")


def _holes(cabinet: Cabinet, purpose: str, role: str = "") -> list:
    return [h for h in drilling_plan(cabinet).holes if h.purpose == purpose and (not role or h.role == role)]


def test_the_pocket_and_the_screw_hole_are_the_brochures():
    plan = drilling_plan(BASE)
    pockets = [h for h in plan.holes if h.role == "bottom" and h.purpose == "cabineo_pocket"]
    joint = pockets[0].joint
    one = sorted((h for h in pockets if h.joint == joint), key=lambda h: h.origin[0])
    # Operating instructions (Art. 986320VS, "on the surface", option 1): the centres 3.6, 14.8 and 26 mm from the
    # board's end, so the first hole opens into the end (half round).
    assert [h.origin[0] for h in one] == pytest.approx([3.6, 14.8, 26.0])
    assert {(h.diameter, h.depth, h.face) for h in one} == {(15, 11, "Z+")}     # in the bottom's top face
    assert not any(i.code == "outside" for i in plan.issues)
    screw = next(h for h in plan.holes if h.joint == joint and h.purpose == "cabineo_screw")
    bottom = next(p for p in BASE.parts() if p.role == "bottom")
    assert screw.role == "left" and screw.face == "X+" and (screw.diameter, screw.depth) == (5, 8)
    assert screw.origin[2] == pytest.approx(bottom.position[2] + bottom.size[2] - 5)     # 5 mm under the pocket face
    assert screw.origin[1] == pytest.approx(one[0].origin[1])                           # in line with the pocket
    assert not plan.issues and not _holes(BASE, "cam_housing") and not _holes(BASE, "dowel_edge")


@pytest.mark.parametrize("kind, diameter, depth, extra", [
    ("8", 5, 8, None), ("12", 5, 12, None), ("8_m6", 8, 16.5, "cabineo:insert_15.3"), ("x", 5, 12, "cabineo:screw_12")])
def test_each_type_drills_its_own_hole_and_lists_its_articles(kind, diameter, depth, extra):
    cabinet = replace(BASE, cabineo_type=kind, cabineo_colour="black")
    plan = drilling_plan(cabinet)
    screws = [h for h in plan.holes if h.purpose == "cabineo_screw"]
    assert {(h.diameter, h.depth) for h in screws} == {(diameter, depth)}
    if extra:
        assert plan.counts[extra] == plan.counts["cabineo"]
    items = {i.key: i for i in hardware(cabinet, plan)}
    code = CABINEO_TYPES[kind][3][1]                                    # black
    assert items[f"lamello:{code}"].quantity == plan.counts["cabineo"] == len(screws)
    assert items["lamello:186350T"].quantity == plan.counts["cabineo"]  # black cover caps
    assert "minifix15" not in items


def test_thin_boards_and_the_insert_by_thickness():
    thin = replace(BASE, cabineo_type="12", panel_thickness=12)
    assert any("13" in i.message for i in drilling_plan(thin).issues)  # a 12 mm screw needs 13 mm
    sixteen = replace(BASE, cabineo_type="8_m6", panel_thickness=16)
    plan = drilling_plan(sixteen)
    assert plan.counts["cabineo:insert_12.3"] and {h.depth for h in plan.holes if h.purpose == "cabineo_screw"} == {13.5}
    assert replace(BASE, cabineo_type="x", panel_thickness=12).cabineo_type == "x"
    assert {h.depth for h in drilling_plan(replace(BASE, cabineo_type="x", panel_thickness=12)).holes
            if h.purpose == "cabineo_screw"} == {8}                    # Cabineo X: the 8 mm screw in a 12 mm side


def test_a_partition_and_the_notes():
    cabinet = Cabinet(width=900, height=720, depth=560, partition_count=1, shelf_count=1, connector="cabineo",
                      cabineo_type="12")
    plan = drilling_plan(cabinet)
    assert plan.counts["cabineo"] and not plan.issues
    assert any("Cabineo 12" in note for note in drilling_notes(cabinet, plan))
    with pytest.raises(ValueError):
        Cabinet(connector="cabineo", cabineo_type="16")
    with pytest.raises(ValueError):
        Cabinet(connector="cabineo", cabineo_colour="red")


def test_the_form_offers_the_types(qt_app):
    from mobilya.ui.cabinet_form import CabinetForm
    form = CabinetForm(["Suntalam"])
    form.set_spec(BASE)
    assert form.row_visible("cabineo_type") and form.row_visible("cabineo_colour")
    form.choices["cabineo_type"].setCurrentIndex(form.choices["cabineo_type"].findData("8_m6"))
    form.choices["cabineo_colour"].setCurrentIndex(form.choices["cabineo_colour"].findData("black"))
    spec = form.spec()
    assert (spec.connector, spec.cabineo_type, spec.cabineo_colour) == ("cabineo", "8_m6", "black")
    assert "Cabineo 8 M6" in form.step("joints").summary
    form.set_spec(replace(BASE, connector="minifix"))
    assert not form.row_visible("cabineo_type")


def test_the_open_pocket_is_milled_inside_its_own_circle():
    """The first pocket hole opens into the board's end: with no Ø15 drill the endmill circles out past the end, in
    the air, and the face program passes its check; a hole that runs off elsewhere still fails it."""
    from mobilya.services.drilling_export import DrilledCabinet
    from mobilya.services.gcode import generate, validate
    from mobilya.services.machining import DEFAULT_PROFILE, view_job
    entry = DrilledCabinet.of("C", BASE)
    bottom = next(p for p in BASE.parts() if p.role == "bottom")
    view = next(v for v in entry.plan.face_views("bottom") if v.face == "Z+")
    job = view_job(view, bottom)
    program = generate(job, DEFAULT_PROFILE)
    assert "OP BORE D15" in program.text and not program.warnings
    assert validate(job, DEFAULT_PROFILE, program.text).ok
    others = replace(job, bores=type(job.bores)(b for b in job.bores if b.diameter != 15))
    assert not validate(others, DEFAULT_PROFILE, program.text).ok     # the same moves, no open hole to excuse them


@pytest.fixture(scope="module")
def qt_app():
    from mobilya.ui.qt import QApplication
    return QApplication.instance() or QApplication([])
