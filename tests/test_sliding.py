"""October 2026: sliding doors — the doors on a double track, the inside behind the track, no hinges, the track set
in the hardware list, the flush pulls, the warnings a workshop needs, the form and the template."""
import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import drilling_plan
from mobilya.domain.fittings import fittings
from mobilya.domain.hardware import hardware
from mobilya.domain.presets import GROUPS, PRESETS_BY_KEY
from mobilya.domain.sliding import SYSTEMS, door_width, tracks
from mobilya.services import overrides as ov
from mobilya.services.opening import motions

WARDROBE = dict(width=1800, height=2200, depth=620, plinth_height=80, door_count=2, door_system="sliding",
                shelf_count=2)


def _parts(cabinet: Cabinet) -> dict:
    return {p.role: p for p in cabinet.parts()}


def test_doors_share_the_clear_width_with_their_overlaps_in_two_channels():
    cabinet = Cabinet(**WARDROBE)
    spec = SYSTEMS["bottom"]
    leaves = cabinet.door_leaves()
    assert [leaf.track for leaf in leaves] == ["rear", "front"] and tracks(3) == ["front", "rear", "front"]
    width = door_width(1800 - 36, 2, spec.overlap)
    assert [round(leaf.size[0], 3) for leaf in leaves] == [round(width, 3)] * 2
    left, right = leaves
    assert left.position[0] == 18 and round(right.position[0] + width, 3) == 1782         # between the sides
    assert round(left.position[0] + width - right.position[0], 3) == spec.overlap         # they overlap
    assert right.position[1] == spec.setback and left.position[1] == spec.setback + spec.pitch
    assert left.position[2] == 80 + 18 + spec.bottom
    assert round(left.size[2], 3) == 2200 - 80 - 36 - spec.top - spec.bottom
    assert all(leaf.hinge_side == "sliding" for leaf in leaves)


def test_the_inside_stands_behind_the_double_track():
    cabinet = Cabinet(**{**WARDROBE, "partition_count": 1, "gap_drawers": (2001,)})
    parts = _parts(cabinet)
    track = SYSTEMS["bottom"].track_depth
    assert parts["partition_1"].position[1] == track
    assert all(p.position[1] >= track for p in parts.values() if p.group in ("shelf", "drawer"))
    face = parts["drawer_b2_11_face"]
    assert face.position[1] >= track                      # the inner drawer's front behind the rear door
    assert parts["bottom"].position[1] == 0 and parts["top"].position[1] == 0


@pytest.mark.parametrize("change, words", [
    (dict(door_count=1), "2–4"), (dict(door_count=5), "2–4"),
    (dict(drawer_count=2, drawer_height=200), "drawers inside"),
    (dict(width=600, door_count=3), "fewer doors"), (dict(depth=300), "deeper"),
    (dict(sliding_overlap=5), "overlap"), (dict(front_thickness=25), "thick"),
])
def test_what_a_track_cannot_carry_is_refused(change, words):
    from mobilya import i18n
    i18n.set_language("en")
    try:
        with pytest.raises(ValueError) as error:
            Cabinet(**{**WARDROBE, **change})
        message = str(error.value).replace("to", "–") if words == "2–4" else str(error.value)
        assert words in message or words.replace("–", " to ") in str(error.value), error.value
    finally:
        i18n.set_language("tr")


def test_no_hinges_but_track_screws_and_flush_pulls_beyond_the_overlap():
    cabinet = Cabinet(**WARDROBE)
    plan = drilling_plan(cabinet)
    purposes = {h.purpose for h in plan.holes}
    assert not purposes & {"hinge_cup", "hinge_plate", "handle"}
    screws = [h for h in plan.holes if h.purpose == "track_screw"]
    assert {h.role for h in screws} == {"bottom", "top"} and plan.counts["track_screw"] == len(screws)
    assert all(h.face == ("Z+" if h.role == "bottom" else "Z-") for h in screws)
    pulls = {h.role: h for h in plan.holes if h.purpose == "flush_pull"}
    assert set(pulls) == {"door_1", "door_2"} and all(h.face == "Y-" and h.diameter == 50 for h in pulls.values())
    assert pulls["door_1"].origin[0] == 70                # the rear door by its left edge, at the side
    width = cabinet.door_leaves()[1].size[0]
    assert round(pulls["door_2"].origin[0], 3) == round(width - 70, 3)       # the front door by its right edge
    assert round(pulls["door_1"].origin[2] + cabinet.door_leaves()[0].position[2], 3) == 1000   # 1 m off the floor
    three = Cabinet(**{**WARDROBE, "width": 2400, "door_count": 3})
    middle = next(h for h in drilling_plan(three).holes if h.purpose == "flush_pull" and h.role == "door_2")
    assert middle.origin[0] == 70 + 30                     # the rear door between two front doors: past the overlap
    assert not [i for i in plan.issues if i.code in ("collision", "outside", "meet")]


def test_the_warnings_a_workshop_needs():
    codes = lambda c: {i.code for i in drilling_plan(c).issues}       # noqa: E731
    assert not codes(Cabinet(**WARDROBE)) & {"sliding_weight", "sliding_width", "sliding_narrow", "sliding_drawer"}
    heavy = Cabinet(**{**WARDROBE, "width": 2600, "height": 2700, "front_thickness": 19, "sliding_system": "top"})
    assert {"sliding_weight", "sliding_width"} <= codes(heavy)
    assert "sliding_narrow" in codes(Cabinet(**{**WARDROBE, "width": 1500, "door_count": 3, "height": 2600}))
    # A drawer as wide as a door's opening cannot pass it; behind a narrower bay it can.
    assert "sliding_drawer" in codes(Cabinet(**{**WARDROBE, "partition_count": 1, "gap_drawers": (2001,)}))
    narrow = Cabinet(**{**WARDROBE, "partition_count": 1, "bay_widths": (1000,), "gap_drawers": (2001,)})
    assert "sliding_drawer" not in codes(narrow)


def test_the_track_set_replaces_the_hinges_in_the_hardware_list():
    cabinet = Cabinet(**{**WARDROBE, "sliding_soft_close": True})
    items = {item.key: item.quantity for item in hardware(cabinet)}
    assert not any(key.startswith("hinge") for key in items) and "door_bumper" not in items
    assert items["sliding_track_top_1764"] == items["sliding_track_bottom_1764"] == 1
    assert items["sliding_carrier_bottom"] == 2 and items["sliding_guide_bottom"] == 4
    assert items["sliding_soft_close_bottom"] == 4 and items["flush_pull_50"] == 2 and items["sliding_stop"] == 4
    assert "sliding_soft_close_bottom" not in {i.key for i in hardware(Cabinet(**WARDROBE))}
    keys = {f.key for f in fittings(cabinet)}
    assert {"bottom::track", "top::track", "door_1::pull", "door_2::pull"} <= keys


def test_a_sliding_door_slides_and_this_part_offers_only_its_style():
    cabinet = Cabinet(**WARDROBE)
    rear, front = motions(cabinet)
    step = cabinet.door_leaves()[0].size[0] - 30
    assert rear.shift == (step, 0.0, 0.0) and front.shift == (-step, 0.0, 0.0) and not rear.angle
    offered = {item.key for item in ov.adjustable(cabinet, "door_1")}
    assert "style" in offered and not offered & {"hinge_side", "hinge_angle", "deleted", "hinge_system"}
    blocked = Cabinet(**{**WARDROBE, "overrides": (("door_1", "hinge_side", "right"),)})
    assert blocked.door_leaves()[0].track == "rear"       # the exception is kept but not applied


def test_the_template_and_the_form():
    assert "sliding_wardrobe" in dict(GROUPS)["Wardrobes"]           # the 3-door one is kept out of the list
    for key in ("sliding_wardrobe", "sliding_wardrobe_3"):
        wardrobe = PRESETS_BY_KEY[key].cabinet()
        assert wardrobe.sliding and not drilling_plan(wardrobe).issues, key     # no warning at all: built right
    from mobilya.ui.qt import QApplication
    QApplication.instance() or QApplication([])
    from mobilya.ui.cabinet_form import CabinetForm
    form = CabinetForm(["Suntalam", "MDF", "Laminat Tezgah"])
    hinged = Cabinet(width=1800, height=2200, depth=620, plinth_height=80, door_count=1, shelf_count=2)
    form.set_spec(hinged)
    assert form.spec() == hinged and not form.row_visible("sliding_system")
    system = form.choices["door_system"]
    asked = []
    form.ask_sliding = lambda text: asked.append(text) or False            # "No": nothing changes
    system.setCurrentIndex(system.findData("sliding"))
    assert form.spec() == hinged and "80 mm" in asked[0]
    form.ask_sliding = lambda text: True
    system.setCurrentIndex(system.findData("sliding"))
    spec = form.spec()
    assert spec.sliding and spec.door_count == 2 and spec.sliding_overlap == 0       # two at least; the system's
    assert form.row_visible("sliding_system") and not form.row_visible("hinge_angle")
    assert not form.row_visible("door_overlay") and not form.row_visible("handle_type")
    assert form.row_visible("sliding_note") and "897" in form.sliding_note.text()       # 2 doors of 897 mm now
    form.inputs["door_count"].setValue(4)
    assert form.spec().door_count == 4
    form.set_spec(form.spec())
    assert form.spec().door_count == 4                    # a sliding cabinet loads with its four doors
