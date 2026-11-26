"""November 2026: doors that came out wrong with a Formniture design.

* The second door of an L corner (standing across, its thickness along X) took no design at all: one door of the
  corner carved, the other plain. It now takes it on its face to the room, and its holes are checked against it.
* An arch or a cathedral higher than half its panel refused the door: the Arched and the Cathedral designs did not go
  on a 600 mm cabinet's 297 mm doors. The arch is now lowered to a half circle there, and the note says so.
* A line whose cut runs over the door's edge is said (it is not refused: a V line on the edge chamfers it).
The FreeCAD side (the cuts on the corner door, the checked fuse of many touching tools) is in
``test_formniture_doors_fixed_integration``."""
import pytest

from formniture.domain.build import build, design_line, fitted_shape
from formniture.domain.catalog import shipped
from formniture.domain.design import parse
from formniture.services.session import target_from
from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import drilling_plan
from mobilya.domain.formniture_link import faces_of, front_size
from mobilya.domain.overrides import Override

from mobilya import i18n


@pytest.fixture(autouse=True)
def english():
    before = i18n.language()
    i18n.set_language("en")
    yield
    i18n.set_language(before)


ARCHED = parse(shipped()["Arched"].text())
CORNER = dict(corner_type="l_shape", width=900, corner_width=900, height=720, depth=560, door_count=2)


def _corner(side: str, text: str) -> Cabinet:
    return Cabinet(**CORNER, corner_side=side, overrides=(Override("door_1", "design", text),
                                                           Override("door_2", "design", text)))


@pytest.mark.parametrize("side, front", [("left", "X+"), ("right", "X-")])
def test_both_doors_of_an_l_corner_take_the_design(side, front):
    cabinet = _corner(side, ARCHED.text())
    assert set(cabinet.front_machining()) == {"door_1", "door_2"} and not cabinet.blocked_exceptions()
    door = {p.role: p for p in cabinet.parts()}["door_2"]
    assert faces_of(cabinet, door) == {"A": front, "B": "X+" if front == "X-" else "X-"}
    width, height, thickness = front_size(door)
    assert (width, thickness) == (door.size[1], door.size[0])
    views = [v for v in drilling_plan(cabinet).face_views("door_2") if v.designs]
    assert [v.face for v in views] == [front] and views[0].width == pytest.approx(width)
    target = target_from(cabinet, "Doc", "Cabinet", "Corner", "door_2")
    assert target.front == front and target.size == (round(width, 2), round(height, 2), round(thickness, 2))


@pytest.mark.parametrize("side", ["left", "right"])
def test_the_corner_door_s_hinge_cups_are_checked_against_its_design(side):
    deep = "design frame=30; pocket tool=E12 depth=8"           # the cups on the back meet this deep pocket
    issues = [i for i in drilling_plan(_corner(side, deep)).issues if i.code == "design_hole"]
    assert "door_2" in {i.role for i in issues}


def test_an_arch_too_high_for_a_narrow_door_is_lowered_to_a_half_circle():
    m = build(ARCHED, 297, 717, 18)                           # a 600 mm cabinet's door: a 157 mm panel
    assert "78.5" in m.notes[0]
    assert design_line(fitted_shape(ARCHED, 297)[0], 297, 717).vertices[2][2] == pytest.approx(1.0)  # half circle
    assert build(ARCHED, 450, 720, 18).notes == ()            # a design that fits keeps its values
    assert fitted_shape(ARCHED, 450) == (ARCHED, [])
    cathedral = shipped()["Cathedral"]
    lowered, notes = fitted_shape(cathedral, 297)
    assert lowered.rise == 78.5 and lowered.shoulder == pytest.approx(30 * 78.5 / 110, abs=0.01) and notes
    bottom = parse("design frame=70 bottom=arch bottom_rise=120; line tool=V90 depth=4")
    assert "bottom" in build(bottom, 297, 717, 18).notes[0]
    with pytest.raises(ValueError, match="frame leaves no panel"):
        build(ARCHED, 150, 717, 18)                           # no panel at all: still refused


def test_a_line_over_the_door_s_edge_is_said():
    m = build(parse("design frame=0; line tool=V90 depth=3"), 400, 600, 18)
    assert any("edge of the door" in note for note in m.notes)
    assert not build(parse("design frame=70; line tool=V90 depth=3"), 400, 600, 18).notes
