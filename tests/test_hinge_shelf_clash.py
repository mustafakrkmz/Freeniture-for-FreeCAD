"""November 2026: hinges against the shelves - the hinges' distance from the door ends (a cabinet setting), the
warning while a hinge stays at a shelf's height (its board would need a notch) and the Quick fix that offers checked
distances and shelf counts."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

from dataclasses import replace

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import (
    HINGE_CUP_GAP, HINGE_MIN_END, drilling_plan, hinge_clash_fixes, hinge_clash_text, hinge_positions, hinge_shelf_clashes,
)
from tests.test_stage_bp1_gui import qt_app  # noqa: F401 (fixture)

CROWDED = Cabinet(width=600, height=720, depth=560, plinth_height=100, door_count=1, shelf_count=6)


def _cups(cabinet, role="door_1"):
    return sorted(round(h.origin[2], 1) for h in drilling_plan(cabinet).holes
                  if h.purpose == "hinge_cup" and h.joint.startswith(f"{role}-hinge-"))


def test_the_hinges_distance_from_the_door_ends():
    assert hinge_positions(700) == [100.0, 600.0]                         # the usual 100 mm, as before
    assert hinge_positions(700, end=150) == [150.0, 550.0]
    low, high = hinge_positions(300, end=150)                            # a short door keeps its cups apart
    assert high - low == pytest.approx(HINGE_CUP_GAP) and low >= HINGE_MIN_END
    assert hinge_positions(1500, end=300) == [300.0, 750.0, 1200.0]
    plain = Cabinet(width=600, height=720, depth=560, plinth_height=100, door_count=1, shelf_count=0)
    door = next(p for p in plain.parts() if p.role == "door_1")
    assert _cups(replace(plain, hinge_end=150)) == [150.0, round(door.size[2] - 150, 1)]
    for wrong in (40, 400, True):
        with pytest.raises(ValueError):
            Cabinet(width=600, height=720, depth=560, door_count=1, hinge_end=wrong)


def test_a_hinge_at_a_shelf_is_warned_and_the_fixes_clear_every_hinge():
    clashes = hinge_shelf_clashes(CROWDED)
    assert clashes and {c.role for c in clashes} <= {p.role for p in CROWDED.parts()}
    assert "Shelf 1" in hinge_clash_text(CROWDED, clashes) or "Raf 1" in hinge_clash_text(CROWDED, clashes)
    assert not hinge_shelf_clashes(replace(CROWDED, shelf_count=2))
    fixes = hinge_clash_fixes(CROWDED)
    assert fixes
    for fix in fixes:
        assert not hinge_shelf_clashes(replace(CROWDED, **{fix.key: fix.value}))
    shelves = [f.value for f in fixes if f.key == "shelf_count"]
    assert shelves and shelves[0] == 5                                    # the nearest first
    assert hinge_clash_fixes(replace(CROWDED, shelf_count=2)) == []


def test_the_form_warns_and_the_quick_fix_goes_into_it(qt_app):  # noqa: F811
    from mobilya.ui.cabinet_form import CabinetForm
    form = CabinetForm(["Suntalam", "MDF"])
    form.set_spec(replace(CROWDED, shelf_count=2))
    assert form.row_visible("hinge_end") and not form.row_visible("hinge_clash") and form.hinge_clash() == ""
    form.inputs["shelf_count"].setValue(6)
    assert form.row_visible("hinge_clash") and form.row_visible("hinge_clash_inside")
    assert form.hinge_clash().startswith("⚠")
    dialog = form.open_hinge_fix(run=False)
    assert dialog.choices.count() == len(form.hinge_fixes()) > 0
    form.apply_hinge_fix(dialog.choices.item(0).data(256))                # Qt.UserRole
    assert not form.row_visible("hinge_clash") and not hinge_shelf_clashes(form.spec())
    form.inputs["hinge_end"].setValue(150)
    spec = form.spec()
    assert spec.hinge_end == 150
    form.set_spec(spec)
    assert form.inputs["hinge_end"].value() == 150
