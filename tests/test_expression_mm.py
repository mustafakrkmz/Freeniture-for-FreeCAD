"""November 2026: two refusals found by the design demo in real FreeCAD (the in-memory stand-in let both through)."""
from mobilya.domain.cabinet import _mm
from mobilya.domain.handles import shape


def test_a_length_in_an_expression_keeps_its_decimals():
    # ``:g`` wrote 1064.667 as 1064.67: the third piece of a back split at the partitions of a 1600 mm cabinet was
    # 0.003 mm off and the cabinet was refused ("Back 3/3").
    assert _mm(1064.667) == "1064.667 mm"
    assert _mm(1064.6666666667) == "1064.666667 mm"
    assert _mm(100.0) == "100 mm" and _mm(0.5) == "0.5 mm" and _mm(-0.0) == "0 mm" and _mm(-18.0) == "-18 mm"


def test_the_bow_handles_ends_reach_into_its_bar():
    # Ending exactly on the bar's axis, the cones' tops only touched the bar and the fusion failed on some doors.
    for spacing in (64, 128, 192):
        cones = [s for s in shape("bow", spacing) if s[0] == "cone"]
        bar = next(s for s in shape("bow", spacing) if s[0] == "cylinder")
        bar_axis = bar[1][2]
        assert all(cone[2][1] > bar_axis for cone in cones)
