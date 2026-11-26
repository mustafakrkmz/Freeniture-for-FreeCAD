"""November 2026: one window for the shelves, uprights, doors and drawers — the door map's and the gap map's work moved
into it as icon tools that are greyed with the reason on their tooltip; the form has one "Doors and drawers" step with
small previews that open the window."""
from dataclasses import replace

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.services import interior_editor as editor

WARDROBE = Cabinet(width=800, height=2000, depth=560, plinth_height=100, shelf_count=3, door_count=0)
GAPS = ["B1G1", "B1G2", "B1G3", "B1G4"]


def test_the_door_map_tools_work_on_spaces():
    each = editor.add_door(WARDROBE, GAPS[:2], each=True).cabinet
    assert len(each.gap_doors) == 2
    offer = editor.offer(each, GAPS[:2])
    assert offer.can("merge") and not offer.can("split") and not offer.can("door")
    merged = editor.merge_doors(each, GAPS[:2]).cabinet
    assert len(merged.gap_doors) == 1
    offer = editor.offer(merged, GAPS[:1])
    assert offer.can("split") and offer.can("hinge") and not offer.can("merge")
    assert offer.door.role == "door_11" and set(offer.hinges) == {"left", "right", "bottom"}
    assert editor.split_door(merged, GAPS[:1]).cabinet.gap_doors == each.gap_doors
    hinged = editor.door_setting(merged, GAPS[:1], "hinge_side", "right").cabinet
    assert [(o.role, o.key, o.value) for o in hinged.overrides] == [("door_11", "hinge_side", "right")]
    assert editor.door_setting(hinged, GAPS[:1], "hinge_side", "right").cabinet == hinged      # no change
    refused = editor.door_setting(merged, GAPS[:1], "hinge_side", "top")
    assert refused.cabinet is None and refused.message
    inset = editor.door_setting(merged, GAPS[:1], "fit", "inset")        # a shelf at the front behind it: refused
    assert inset.cabinet is None and "18 mm" in inset.message
    paired = editor.pair_door(merged, GAPS[:1], True).cabinet
    offer = editor.offer(paired, GAPS[:1])
    assert offer.can("single") and not offer.can("hinge") and not offer.can("pair")
    assert editor.door_setting(paired, GAPS[:1], "hinge_side", "left").cabinet is None


def test_the_gap_map_tools_put_fittings_and_drawers():
    drawer = editor.add_drawer(WARDROBE, GAPS[1:2]).cabinet
    assert drawer.gap_drawers or drawer.space_drawers
    basket = editor.put_fitting(drawer, GAPS[1:2], "basket").cabinet        # a gap holds one thing
    assert basket.gap_fittings == ("1002:basket",) and not basket.gap_drawers
    rail = editor.put_fitting(basket, GAPS[-1:], "rail").cabinet
    assert {kind for kind, _ in editor.fittings(rail)} == {"basket", "rail"}
    assert editor.offer(rail, GAPS[-1:]).can("out") and not editor.offer(rail, GAPS[:1]).can("out")
    assert editor.take_out(rail, GAPS[-1:]).cabinet.gap_fittings == ("1002:basket",)
    split = editor.split(WARDROBE, GAPS[1:2], "x", confirm=True).cabinet     # its shelves made fixed
    inner = [s.name for s in editor.spaces(split) if "." in s.name]
    refused = editor.put_fitting(split, inner[:1], "rail")
    assert refused.cabinet is None and refused.message
    assert not editor.offer(split, inner[:1]).can("rail")
    assert all(editor.offer(WARDROBE, []).why.values())                     # nothing chosen: every tool waits


def test_the_window_greys_its_tools_with_the_reason(qt_app):
    from mobilya.ui.interior_window import InteriorWindow
    window = InteriorWindow(WARDROBE, ask=lambda text: True, tab=1)
    assert not window.door_button.isEnabled() and "\n" in window.door_button.toolTip()
    window.map.select(GAPS[:2])
    assert window.door_button.isEnabled() and window.doors_button.isEnabled()
    assert not window.merge_doors_button.isEnabled() and window.this_door.isHidden()
    window.doors_button.click()
    assert len(window.result().gap_doors) == 2 and window.merge_doors_button.isEnabled()
    window.merge_doors_button.click()
    assert len(window.result().gap_doors) == 1
    window.map.select(GAPS[:1])
    assert not window.this_door.isHidden() and window.split_button.isEnabled()
    window.hinge_tiles.setCurrentIndex(window.hinge_tiles.findData("right"))
    assert [(o.role, o.value) for o in window.result().overrides] == [("door_11", "right")]
    window.map.select(GAPS[-1:])
    window.rail_button.click()
    assert window.result().gap_fittings == ("1004:rail",) and window.map.fittings
    window.no_drawer_button.click()
    assert window.result().gap_fittings == ()
    window.undo()
    assert window.result().gap_fittings == ("1004:rail",)
    window.tabs.setCurrentIndex(0)
    window.map.select([])
    assert not window.shelves_button.isEnabled() and not window.tools["merge"].isEnabled()


def test_the_form_has_one_step_for_the_doors_and_the_drawers(qt_app, monkeypatch):
    from mobilya.i18n import tr
    from mobilya.ui import interior_window
    from mobilya.ui.cabinet_form import RETIRED_ROWS, CabinetForm
    form = CabinetForm(["Suntalam"])
    form.set_spec(replace(WARDROBE, gap_drawers=(1002,)))
    form._refresh()
    assert form.step("drawers") is form.step("doors") and form.step("doors").title == tr("Doors and drawers")
    assert form.sections[SECTION_INDEX["drawers"]].isHidden()
    assert form.row_visible("fronts_editor") and form.row_visible("fronts_preview")
    assert form.row_visible("interior_editor") and form.row_visible("interior_preview")
    assert not any(form.row_visible(key) for key in RETIRED_ROWS)
    assert form.spec().gap_drawers == (1002,)                       # the retired gap map still keeps the state
    form._refresh_previews()
    assert form.fronts_preview.cabinet is not None and form.fronts_preview.fronts
    opened = []

    class Fake:
        def __init__(self, cabinet, parent, tab=0, selected=()):
            opened.append((tab, list(selected)))

        def exec(self):
            return 0

    monkeypatch.setattr(interior_window, "InteriorWindow", Fake)
    form.fronts_preview.clicked.emit(["B1G2"])
    form.interior_preview.clicked.emit([])
    assert opened == [(1, ["B1G2"]), (0, [])]
    form.fronts_preview.show_cabinet(None, "broken")                # a broken cabinet: the preview says so
    assert form.fronts_preview.cabinet is None and form.fronts_preview.error == "broken"
    form.fronts_preview.grab()                                      # paints the words without failing


SECTION_INDEX = {"doors": 3, "drawers": 4}


@pytest.fixture(scope="module")
def qt_app():
    from mobilya.ui.qt import QApplication
    return QApplication.instance() or QApplication([])
