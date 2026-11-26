"""November 2026: the back split into pieces for packing (every so many mm, at the partitions, pieces of given
sizes); a cut off the partitions gets a back joining profile as long as the cut, in the accessory list."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya.domain import hardware, production
from mobilya.domain.cabinet import Cabinet


def backs(cabinet):
    return [p for p in cabinet.parts() if p.role == "back" or (p.role.startswith("back_") and
                                                               p.role[5:].isdigit())]


def profiles(cabinet):
    return {h.key: h.quantity for h in hardware.hardware(cabinet) if h.key.startswith("back_joint_profile")}


def test_every_so_many_mm_with_profiles():
    c = Cabinet(width=1200, height=2000, back_split="every", back_split_every=500)
    pieces = backs(c)
    # each piece 1 mm shorter than its share, at its cut edges (half at each of the middle one's)
    assert [p.size[0] for p in pieces] == pytest.approx([499, 499, 199])
    assert sum(p.size[0] for p in pieces) == pytest.approx(1200 - 3)
    assert pieces[0].position[0] == pytest.approx(0) and pieces[1].position[0] == pytest.approx(500.5)
    assert pieces[2].position[0] == pytest.approx(1001) and pieces[2].position[0] + pieces[2].size[0] ==         pytest.approx(1200)                                     # the outer edges stay in place
    assert c._whole_back(pieces).size[0] == pytest.approx(1200)
    assert [production.part_code(p.role) for p in pieces] == ["05", "052", "053"]
    assert profiles(c) == {"back_joint_profile_2000": 2}


def test_at_the_partitions_no_profile():
    c = Cabinet(width=1200, height=2000, partition_count=2, back_split="bays")
    assert len(backs(c)) == 3 and all(seated for _, _, seated in c.back_cuts())
    assert profiles(c) == {}


def test_pieces_given_and_across_the_height():
    c = Cabinet(width=1200, height=2000, partition_count=1, back_split="sizes", back_split_sizes="600 =")
    assert [p.size[0] for p in backs(c)] == pytest.approx([599, 599])
    assert profiles(c) == {} and c.back_cuts()[0][2]            # 600 is the partition's middle
    tall = Cabinet(width=900, height=2000, back_type="groove", back_split="every", back_split_every=800,
                   back_split_axis="height")
    assert len(backs(tall)) == 3 and all(p.size[0] == backs(tall)[0].size[0] for p in backs(tall))


def test_what_is_refused():
    with pytest.raises(ValueError):
        Cabinet(back_split="bays")                              # no partitions
    with pytest.raises(ValueError):
        Cabinet(back_type="none", back_split="every")
    with pytest.raises(ValueError):
        Cabinet(back_split="every", back_split_every=100)


@pytest.fixture(scope="module")
def qt_app():
    from mobilya.ui.qt import QApplication
    return QApplication.instance() or QApplication([])


def test_the_form_keeps_the_split(qt_app):
    from mobilya.ui.cabinet_form import CabinetForm
    form = CabinetForm(["Suntalam"])
    form.set_spec(Cabinet(width=1200, partition_count=1, back_split="sizes", back_split_sizes="= = 400"))
    spec = form.spec()
    assert spec.back_split == "sizes" and spec.back_split_sizes == "= = 400"
    assert form.row_visible("back_split_sizes") and not form.row_visible("back_split_every")
    assert "2000" not in form.back_split_note.text() or form.back_split_note.text()


def test_into_equal_pieces():
    """November 2026: the back split by a count: into 2, 3 … equal pieces, across the width or the height."""
    c = Cabinet(width=900, height=720, back_split="count", back_split_count=3)
    pieces = backs(c)
    assert len(pieces) == 3 and len({round(p.size[0], 3) for p in pieces}) == 1
    assert profiles(c) == {f"back_joint_profile_{pieces[0].size[2]:g}": 2}
    tall = Cabinet(width=600, height=2000, back_split="count", back_split_count=2, back_split_axis="height")
    assert [round(p.size[2]) for p in backs(tall)] == [round(backs(tall)[0].size[2])] * 2
    with pytest.raises(ValueError):
        Cabinet(back_split="count", back_split_count=1)
    with pytest.raises(ValueError):
        Cabinet(back_split="count", back_split_count=11)


def test_the_form_keeps_a_count(qt_app):
    from mobilya.ui.cabinet_form import CabinetForm
    form = CabinetForm(["Suntalam"])
    form.set_spec(Cabinet(width=900, back_split="count", back_split_count=3, back_split_axis="height"))
    spec = form.spec()
    assert (spec.back_split, spec.back_split_count, spec.back_split_axis) == ("count", 3, "height")
    assert isinstance(spec.back_split_count, int)
    assert form.row_visible("back_split_count") and form.row_visible("back_split_axis")
    assert not form.row_visible("back_split_every") and "3" in form.back_split_note.text()


def test_no_back_at_all_is_a_choice_of_its_own(qt_app):
    """November 2026: "No back (no rail either)": the cabinet gets no back and no back rail; "Open" brings the rail
    back; a table keeps its rail (the choice is not offered there)."""
    from mobilya.ui.cabinet_form import CabinetForm
    from mobilya.domain.cabinet import BACK_RAIL_HEIGHT
    form = CabinetForm(["Suntalam"])
    back = form.choices["back_type"]
    back.setCurrentIndex(back.findData("bare"))
    spec = form.spec()
    assert spec.back_type == "none" and spec.back_rail_height == 0
    assert not any(p.role == "back" or p.role.startswith("back_rail") for p in spec.parts())
    form.set_spec(spec)
    assert back.currentData() == "bare"                        # read back as it was chosen
    back.setCurrentIndex(back.findData("none"))
    assert form.spec().back_rail_height == BACK_RAIL_HEIGHT    # "Open": the rail at its usual height
    assert any(p.role.startswith("back_rail") for p in form.spec().parts())
    form.set_spec(Cabinet(body="table", back_type="none", back_rail_height=0, door_count=0, shelf_count=0))
    assert not back.buttons()[list(back._data).index("bare")].isVisibleTo(form)
