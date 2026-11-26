from dataclasses import asdict
import itertools

import pytest

from mobilya.domain.cabinet import (
    BACK_GROOVE_DEPTH, Cabinet, DRAWER_SLIDE_CLEARANCE, EXPRESSION_NAMES, FRAME_GROOVE, MIN_DRAWER_BOX_HEIGHT,
    from_native,
)
from mobilya.domain.expressions import evaluate, names
from mobilya.domain.presets import PRESETS


def _door(role):
    bits = role.split("_")
    return "_".join(bits[:2]) if bits[0] == "door" and len(bits) > 2 else None


def overlapping(parts):
    """Overlapping part pairs; a framed door's tongues and panel may only reach FRAME_GROOVE into its grooves,
    a back in a groove only BACK_GROOVE_DEPTH into the sides, bottom and top."""
    pairs = []
    for i, a in enumerate(parts):
        for b in parts[i + 1:]:
            inter = [min(a.position[k] + a.size[k], b.position[k] + b.size[k]) - max(a.position[k], b.position[k])
                     for k in range(3)]
            if min(inter) > 1e-6:
                joinery = _door(a.role) is not None and _door(a.role) == _door(b.role)
                if joinery and min(inter[0], inter[2]) <= FRAME_GROOVE + 1e-6:
                    continue
                grooved = "back" in (a.role, b.role) and {a.role, b.role} & {"left", "right", "bottom", "top"}
                if grooved and min(inter) <= BACK_GROOVE_DEPTH + 1e-6:
                    continue
                pairs.append((a.role, b.role))
    return pairs


def inside_envelope(cabinet):
    """Every part stands on the cabinet's floor plan (L corners and fillers included) and below its top."""
    outline = cabinet.plan_outline()

    def on_plan(x, y):
        return any(x0 - 1e-6 <= x <= x1 + 1e-6 and y0 - 1e-6 <= y <= y1 + 1e-6 for x0, x1, y0, y1 in outline)

    for p in cabinet.parts():
        low = p.position
        high = [p.position[k] + p.size[k] for k in range(3)]
        for fx, fy in itertools.product((0, 0.25, 0.5, 0.75, 1), repeat=2):
            assert on_plan(low[0] + fx * p.size[0], low[1] + fy * p.size[1]), p.role
        assert low[2] >= -1e-6 and high[2] <= cabinet.height + cabinet.filler_top + cabinet.headboard_height + 1e-6, p.role


@pytest.mark.parametrize("preset", PRESETS, ids=lambda p: p.key)
def test_presets_are_valid_solid_and_non_overlapping(preset):
    cabinet = preset.cabinet()
    assert overlapping(cabinet.parts()) == []
    inside_envelope(cabinet)
    assert len({p.role for p in cabinet.parts()}) == len(cabinet.parts())


def test_configuration_grid_never_overlaps():
    checked = 0
    for width, plinth, doors, drawers, height, position, shelves in itertools.product(
            (450, 800), (0, 100), (0, 1, 2), (0, 2, 3), (0, 180), ("bottom", "top"), (0, 1, 3)):
        try:
            cabinet = Cabinet(width=width, height=820, depth=560, plinth_height=plinth, door_count=doors,
                              drawer_count=drawers, drawer_height=height, drawer_position=position,
                              shelf_count=shelves)
        except ValueError:
            continue
        checked += 1
        assert overlapping(cabinet.parts()) == [], asdict(cabinet)
        inside_envelope(cabinet)
    assert checked > 100


def test_plinth_raises_bottom_and_shortens_back():
    cabinet = Cabinet(height=820, plinth_height=100, plinth_setback=50)
    parts = {p.role: p for p in cabinet.parts()}
    assert parts["bottom"].position[2] == 100
    assert parts["back"].size[2] == 720 and parts["back"].position[2] == 100
    assert parts["plinth"].size == (764, 18, 100)
    assert parts["plinth"].position == (18, 50, 0)
    assert parts["left"].size[2] == 820 - 18          # under the top, which lies over the sides


def test_doors_full_overlay_with_gaps():
    cabinet = Cabinet(width=800, height=720, door_count=2, front_gap=3, front_thickness=18)
    doors = [p for p in cabinet.parts() if p.role.startswith("door_")]
    assert [d.size for d in doors] == [(397, 18, 717)] * 2
    assert [d.position for d in doors] == [(1.5, -18, 1.5), (401.5, -18, 1.5)]
    assert cabinet.door_hinge_sides() == ["left", "right"]
    assert cabinet.outer_size == (800, 578, 720)


def test_single_door_hinge_side_and_odd_doors():
    assert Cabinet(door_count=1, hinge_side="right").door_hinge_sides() == ["right"]
    # Three single doors need partitions to hinge on; the middle one takes the hinge side.
    # Single doors of the bays pair up by the place of their bay, the middle bay on hinge_side.
    assert Cabinet(width=1200, partition_count=2, door_count=1, hinge_side="right").door_hinge_sides() ==         ["left", "right", "right"]


def test_auto_drawers_split_full_front_equally():
    cabinet = Cabinet(width=450, height=500, depth=400, shelf_count=0, drawer_count=3)
    faces = [p for p in cabinet.parts() if p.role.endswith("_face")]
    assert len(faces) == 3
    pitch = 500 / 3
    for i, face in enumerate(faces):
        assert face.size[2] == pytest.approx(pitch - 3)
        assert face.position[2] == pytest.approx(i * pitch + 1.5)
    assert "divider" not in {p.role for p in cabinet.parts()}
    assert cabinet.drawer_slide_length_resolved == 350


def test_drawer_box_clears_slides_and_carcass():
    cabinet = Cabinet(width=600, height=820, plinth_height=100, drawer_count=1, drawer_height=200,
                      door_count=1, shelf_count=1)
    parts = {p.role: p for p in cabinet.parts()}
    left, side = parts["left"], parts["drawer_1_side_l"]
    assert side.position[0] - (left.position[0] + left.size[0]) == DRAWER_SLIDE_CLEARANCE
    bottom = parts["drawer_1_bottom"]
    assert bottom.size == (600 - 36 - 25, 500, 8)
    box_height = side.size[2] + cabinet.back_thickness
    assert box_height >= MIN_DRAWER_BOX_HEIGHT
    assert parts["divider"].position[2] == 100 + 200 - 9
    # Door above the drawer block, starting at the drawer zone top.
    assert parts["door_1"].position[2] == 300 + 1.5


def test_drawers_on_top_put_doors_below():
    cabinet = Cabinet(width=600, height=820, plinth_height=100, drawer_count=1, drawer_height=170,
                      drawer_position="top", door_count=1, shelf_count=1)
    parts = {p.role: p for p in cabinet.parts()}
    assert parts["drawer_1_face"].position[2] == 820 - 170 + 1.5
    assert parts["door_1"].position[2] == 101.5
    assert parts["door_1"].size[2] == 820 - 170 - 100 - 3
    assert parts["divider"].position[2] == 650 - 9
    assert parts["shelf_01"].position[2] + 18 < parts["divider"].position[2]


@pytest.mark.parametrize("kwargs, message", [
    ({"drawer_count": 2, "shelf_count": 1}, "otomatik"),
    ({"drawer_count": 2, "shelf_count": 0, "door_count": 1}, "otomatik"),
    ({"drawer_count": 1, "shelf_count": 0, "depth": 200}, "iç derinlik"),
    ({"drawer_count": 1, "shelf_count": 0, "drawer_slide_length": 600}, "sığmıyor"),
    ({"drawer_count": 5, "drawer_height": 140, "height": 720}, "boşluk"),
    ({"drawer_count": 8, "shelf_count": 0, "height": 500}, "Çekmece yüksekliği"),
    ({"door_count": 7}, "Kapak sayısı"),
    ({"hinge_side": "middle"}, "Menteşe"),
    ({"drawer_position": "side"}, "Çekmece konumu"),
    ({"front_gap": 12}, "boşluğu"),
    ({"plinth_height": 700}, "Baza"),
    ({"plinth_height": 100, "plinth_setback": 540}, "Baza"),
    ({"front_material": " "}, "Malzeme"),
    ({"plinth_height": -1}, "plinth_height"),
])
def test_invalid_feature_combinations(kwargs, message):
    with pytest.raises(ValueError, match=message):
        Cabinet(**kwargs)


def test_expressions_only_reference_native_parameters():
    cabinet = Cabinet(width=800, height=2000, plinth_height=80, door_count=2, drawer_count=2, drawer_height=200,
                      shelf_count=3)
    allowed = set(EXPRESSION_NAMES)
    for part in cabinet.parts():
        for expression in part.size_expressions + part.position_expressions:
            assert names(expression) <= allowed, expression


def test_numbers_are_the_evaluated_expressions():
    cabinet = Cabinet(plinth_height=60, door_count=2, drawer_count=1, drawer_height=150, drawer_position="top")
    values = cabinet.expression_values()
    for part in cabinet.parts():
        assert tuple(evaluate(e, values) for e in part.size_expressions) == part.size


def test_from_native_fills_defaults_for_older_models():
    old = {"Width": 900.0, "Height": 720.0, "Depth": 560.0, "PanelThickness": 18.0, "BackThickness": 8.0,
           "ShelfCount": 3, "PanelMaterial": "Suntalam", "BackPanelMaterial": "MDF"}
    spec = from_native(old)
    # What came later keeps what the model was made with: shelves 5 mm back, the top between the sides.
    assert spec == Cabinet(width=900, shelf_count=3, shelf_inset=5, top_mount="inside")
    assert isinstance(spec.width, int)


def test_cut_metadata_banding_and_grain():
    cabinet = Cabinet(width=300, door_count=1)
    parts = {p.role: p for p in cabinet.parts()}
    # Narrow bottom: the banded front edge (runs along X) is the shorter side.
    bottom = parts["bottom"]
    assert bottom.cut_dimensions == (552, 264, 18)
    assert bottom.band_counts == (0, 1)
    assert bottom.grain_direction == "width"
    door = parts["door_1"]
    assert door.band_counts == (2, 2) and door.grain_direction == "length"
    assert parts["back"].band_counts == (0, 0) and parts["back"].grain_direction == ""
