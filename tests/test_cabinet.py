import pytest
from mobilya.domain.cabinet import Cabinet


def test_cabinet_part_count():
    assert len(Cabinet(shelf_count=2).parts()) == 7
    assert len(Cabinet(shelf_count=0).parts()) == 5


def test_cabinet_outer_dimensions():
    parts = Cabinet().parts()
    for axis, expected in enumerate((800, 560, 720)):
        assert min(p.position[axis] for p in parts) == 0
        assert max(p.position[axis]+p.size[axis] for p in parts) == expected


def test_shelf_spacing():
    spec = Cabinet()
    shelves = [p for p in spec.parts() if p.role.startswith("shelf_")]
    assert [p.position[2] for p in shelves] == [234, 468]
    gaps = [shelves[0].position[2]-18,
            shelves[1].position[2] - (shelves[0].position[2]+18),
            702 - (shelves[1].position[2]+18)]
    assert gaps == [spec.shelf_gap]*3


@pytest.mark.parametrize("kwargs", [
    {"width": 36}, {"height": 72}, {"depth": 8}, {"panel_thickness": 0},
    {"back_thickness": float("nan")}, {"shelf_count": -1},
    {"shelf_count": 1.5}, {"shelf_count": True}, {"material": ""},
])
def test_invalid_cabinet_dimensions(kwargs):
    with pytest.raises(ValueError):
        Cabinet(**kwargs)


def test_parts_do_not_overlap():
    parts = Cabinet().parts()
    for i, a in enumerate(parts):
        for b in parts[i+1:]:
            intersection = [min(a.position[k]+a.size[k], b.position[k]+b.size[k])
                            - max(a.position[k], b.position[k]) for k in range(3)]
            assert min(intersection) <= 1e-6


def test_thickness_is_not_shortest_edge_assumption():
    spec = Cabinet(width=50, height=720, depth=40, panel_thickness=18, back_thickness=8, shelf_count=0)
    bottom = next(p for p in spec.parts() if p.role == "bottom")
    assert bottom.cut_dimensions == (32, 14, 18)
