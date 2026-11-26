"""November 2026: the decor end and back panels in a thickness of their own (``end_panel_thickness``; 0 = the doors').

The panel grows outwards from the carcass (the doors' plane stays), the back panel's width follows the side panels,
the worktop's ends and the run's positions follow the outer edge, the screws from inside stay MIN_WALL short of the
visible face. 0 keeps every cabinet exactly as before (a decor panel takes no "This part" thickness of its own).
"""
import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import MIN_WALL, drilling_plan
from mobilya.domain.layout import worktop_outline
from mobilya.i18n import tr
from tests.test_stage_bp1_gui import qt_app  # noqa: F401 (fixture)

BASE = dict(width=600, height=820, depth=560, plinth_height=100, door_count=1, shelf_count=1,
            worktop_thickness=38, back_type="surface")


def _parts(spec):
    return {p.role: p for p in spec.parts()}


def test_zero_keeps_the_door_board_and_every_part_as_before():
    old = Cabinet(end_panel_left=True, end_panel_right=True, end_panel_back=True, **BASE)
    same = Cabinet(end_panel_left=True, end_panel_right=True, end_panel_back=True, end_panel_thickness=0, **BASE)
    assert old.parts() == same.parts() and old.end_thickness == old.front_thickness
    panel = _parts(old)["end_panel_left"]
    assert panel.size_expressions[0] == "FrontThickness"


def test_own_thickness_grows_outwards_and_the_back_panel_follows():
    spec = Cabinet(end_panel_left=True, end_panel_right=True, end_panel_back=True, end_panel_thickness=36, **BASE)
    parts = _parts(spec)
    left, right, back = parts["end_panel_left"], parts["end_panel_right"], parts["end_panel_back"]
    assert left.size[0] == 36 and left.position[0] == -36 and right.size[0] == 36 and right.position[0] == 600
    assert left.position[1] == -spec.front_thickness                      # flush with the doors, as before
    assert back.size == (600 + 2 * 36, 36, 820) and back.position[0] == -36
    assert spec.end_thickness == 36 and spec.outer_left == 36 and spec.outer_right == 36
    assert spec.outer_size[0] == 672 and spec.outer_back == 560 + 36
    assert left.size_expressions[0] == "EndPanelThickness"


def test_worktop_end_overhang_starts_at_the_thicker_panel():
    thin = Cabinet(end_panel_left=True, worktop_end_overhang=50, **BASE)
    thick = Cabinet(end_panel_left=True, worktop_end_overhang=50, end_panel_thickness=40, **BASE)
    left = min(x0 for x0, *_ in worktop_outline(thin))
    assert min(x0 for x0, *_ in worktop_outline(thick)) == pytest.approx(left - (40 - thin.front_thickness))


def test_screws_from_inside_stay_short_of_the_visible_face():
    for thickness in (12, 18, 40):
        spec = Cabinet(end_panel_left=True, end_panel_thickness=thickness, **BASE)
        pilots = [h for h in drilling_plan(spec).holes if h.purpose == "end_panel_pilot"]
        assert pilots and all(h.depth <= thickness - MIN_WALL + 1e-6 for h in pilots)


def test_no_panel_no_thickness_and_the_range_is_checked():
    assert Cabinet(end_panel_thickness=36, **BASE).end_panel_thickness == 0
    with pytest.raises(ValueError):
        Cabinet(end_panel_left=True, end_panel_thickness=80, **BASE)
    with pytest.raises(ValueError):
        Cabinet(end_panel_left=True, end_panel_thickness=4, **BASE)


def test_the_form_shows_the_thickness_only_with_a_decor_panel(qt_app):
    from mobilya.ui.cabinet_form import CabinetForm
    form = CabinetForm([])
    form.set_spec(Cabinet(**BASE))
    assert not form.row_visible("end_panel_own") and not form.row_visible("end_panel_thickness")
    form.toggles["end_panel_left"].setChecked(True)
    assert form.row_visible("end_panel_own") and not form.row_visible("end_panel_thickness")
    assert form.spec().end_panel_thickness == 0
    form.toggles["end_panel_own"].setChecked(True)
    assert form.row_visible("end_panel_thickness")
    assert form.inputs["end_panel_thickness"].value() == pytest.approx(18)      # starts from the doors' board
    form.inputs["end_panel_thickness"].setValue(36)
    assert form.spec().end_panel_thickness == 36
    form.set_spec(form.spec())
    assert form.toggles["end_panel_own"].isChecked() and form.spec().end_panel_thickness == 36
    form.toggles["end_panel_left"].setChecked(False)
    assert not form.row_visible("end_panel_own") and form.spec().end_panel_thickness == 0
    assert tr("Decor panels in a thickness of their own") == form.toggles["end_panel_own"].text()
