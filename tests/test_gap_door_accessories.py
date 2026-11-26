"""November 2026: doors set only on the door map (no door count) are doors for the Accessories step: the handles,
the hinges and the overlay are offered, the summaries count them, and a handle chosen there reaches the cabinet."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

from mobilya.domain.cabinet import Cabinet
from tests.test_stage_bp1_gui import qt_app  # noqa: F401 (fixture)

MAPPED = Cabinet(width=800, height=1800, depth=560, door_count=0, shelf_count=2, gap_doors=(1010103,),
                 handle_type="bar", handle_spacing=128)


def test_door_map_doors_bring_the_handles_and_hinges(qt_app):  # noqa: F811
    from mobilya.ui.cabinet_form import CabinetForm
    from mobilya.i18n import tr
    form = CabinetForm(["Suntalam", "MDF"])
    form.set_spec(MAPPED)
    for key in ("handle_type", "handle_model", "handle_spacing", "hinge_system", "door_overlay", "door_style"):
        assert form.row_visible(key), key
    assert not form.row_visible("door_system")              # sliding is for counted doors only
    assert tr("no doors or drawers") not in form.step("accessories").summary
    assert form.accessories_note.text() == ""
    knob = form.choices["handle_type"]
    knob.setCurrentIndex(knob.findData("knob"))
    spec = form.spec()
    assert spec.handle_type == "knob" and spec.gap_doors == MAPPED.gap_doors
    plain = Cabinet(width=800, height=1800, depth=560, door_count=0, shelf_count=2)
    form.set_spec(plain)
    assert not form.row_visible("handle_type") and tr("no doors or drawers") in form.step("accessories").summary
