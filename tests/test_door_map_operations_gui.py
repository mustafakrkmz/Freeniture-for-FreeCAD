"""October 2026 in the panel (in-memory FreeCAD): the door map of the cabinet form (select, Ctrl+select, add merged,
split, the selected door's fit and hinge edge) and the machining box of "This part" (add a groove, refused where it
meets a connector, keep and put on a template)."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

from mobilya.domain.cabinet import Cabinet
from tests.test_stage_bp1_gui import qt_app, window  # noqa: F401 (fixtures)

code = Cabinet.gap_door_code


def _model(window):
    return next(c for c in window.project["cabinets"] if c["name"] == "Cabinet")


def test_the_door_map_adds_merged_doors_and_sets_one_door(window):
    form = window.form
    # November 2026: the door map is no longer shown on the form (the window does it); it still keeps its state.
    assert not form.row_visible("gap_doors") and form.row_visible("fronts_editor")
    gaps = sorted(form.door_map.cells())
    assert gaps == [(0, 1), (0, 2), (0, 3)]
    form.door_map.click_cell(0, 1)
    form.door_map.click_cell(0, 2, add=True)               # Ctrl+click
    form._door_map_action("add")
    assert form.spec().gap_doors == (code(0, 0, 1, 2),)
    form.door_map.click_cell(0, 3)
    form._door_map_action("each")
    form.door_map.click_cell(0, 1)                          # the merged door: both its gaps are selected
    assert form.door_map.selected == {(0, 1), (0, 2)}
    hinge = form.door_hinge
    # Left, right, and the bottom board below it; a shelf on pins above it carries no hinge.
    assert [b.isHidden() for b in hinge.buttons()] == [False, False, True, False]
    hinge.setCurrentIndex(hinge.findData("right"))
    assert [(o.role, o.key, o.value) for o in form.spec().overrides] == [("door_11", "hinge_side", "right")]
    form._door_map_action("split")
    assert form.spec().gap_doors == (code(0, 0, 1, 1), code(0, 0, 2, 2), code(0, 0, 3, 3))
    window.update_cabinet()
    model = _model(window)
    assert tuple(model["parameters"]["gap_doors"]) == (code(0, 0, 1, 1), code(0, 0, 2, 2), code(0, 0, 3, 3))
    assert {p["role"] for p in model["parts"] if p["role"].startswith("door_")} == {"door_11", "door_12", "door_13"}


def test_this_part_adds_a_groove_and_keeps_it_as_a_template(window, tmp_path):
    assert window.show_part_page(["left"])
    box = window.part_page.operations_box
    assert box is not None and not box.operations
    box.kind.setCurrentIndex(box.kind.findData("groove"))
    box.face.setCurrentIndex(box.face.findData("B"))
    box.edge.setCurrentIndex(box.edge.findData("L1"))
    box.boxes["at"].setValue(30)                            # over the shelf pin row: refused with the reason
    box.boxes["width"].setValue(15)
    box.boxes["depth"].setValue(10)
    box.add_button.click()
    assert "kanal" in window.part_page.status.text() and not window.part_page.status.isHidden()
    box = window.part_page.operations_box
    box.kind.setCurrentIndex(box.kind.findData("groove"))
    box.face.setCurrentIndex(box.face.findData("B"))
    box.edge.setCurrentIndex(box.edge.findData("L1"))
    box.boxes["at"].setValue(150)
    box.boxes["width"].setValue(15)
    box.boxes["depth"].setValue(8)
    box.add_button.click()
    overrides = {(o["role"], o["key"]): o["value"] for o in _model(window)["parameters"]["overrides"]}
    assert overrides[("left", "ops")] == "groove face=B edge=L1 at=150 width=15 depth=8"
    box = window.part_page.operations_box
    assert len(box.operations) == 1 and box.save_button.isEnabled()
    box.template_name.setText("Orta kanal")
    box.save_button.click()
    assert window.part_page.templates == {"Orta kanal": "groove face=B edge=L1 at=150 width=15 depth=8"}
    assert window.show_part_page(["right"])
    box = window.part_page.operations_box
    assert box.template_choice.currentText() == "Orta kanal"
    box.apply_template.click()
    overrides = {(o["role"], o["key"]): o["value"] for o in _model(window)["parameters"]["overrides"]}
    assert overrides[("right", "ops")] == "groove face=B edge=L1 at=150 width=15 depth=8"
    window.part_page.operations_box.remove_buttons[0].click()          # ✕ takes it off again
    overrides = {(o["role"], o["key"]) for o in _model(window)["parameters"]["overrides"]}
    assert ("right", "ops") not in overrides


def test_a_merged_door_made_two_doors_and_one_again(window):
    """A door over two gaps as a pair: two leaves meeting in its middle, hinged on the outer edges (no hinge edge to
    choose), the fit set on both; made one door again."""
    form = window.form
    form.door_map.click_cell(0, 1)
    form.door_map.click_cell(0, 2, add=True)
    form._door_map_action("add")
    form.door_map.click_cell(0, 1)
    assert form.door_leaves.currentData() == 1
    form.door_leaves.setCurrentIndex(form.door_leaves.findData(2))
    assert form.spec().gap_doors == (code(0, 0, 1, 2, pair=True),)
    leaves = {leaf.role: leaf for leaf in form.spec().door_leaves()}
    assert set(leaves) == {"door_11", "door_51"}
    assert (leaves["door_11"].hinge_side, leaves["door_51"].hinge_side) == ("left", "right")
    assert abs(leaves["door_11"].size[0] - leaves["door_51"].size[0]) < 1e-6
    # A pair on the top gap too, set inside the opening: both its leaves.
    form.door_map.click_cell(0, 3)
    form._door_map_action("each")
    form.door_map.click_cell(0, 3)
    form.door_leaves.setCurrentIndex(form.door_leaves.findData(2))
    form.door_map.click_cell(0, 3)
    form.door_fit.setCurrentIndex(form.door_fit.findData("inset"))
    assert {(o.role, o.key, o.value) for o in form.spec().overrides} == {("door_13", "fit", "inset"),
                                                                        ("door_53", "fit", "inset")}
    window.update_cabinet()
    model = _model(window)
    assert {p["role"] for p in model["parts"] if p["role"].startswith("door_")} == {"door_11", "door_51", "door_13",
                                                                                    "door_53"}
    form.door_map.click_cell(0, 1)
    form.door_leaves.setCurrentIndex(form.door_leaves.findData(1))
    assert form.spec().gap_doors == (code(0, 0, 1, 2), code(0, 0, 3, 3, pair=True))
    form.door_map.click_cell(0, 3)
    form.door_leaves.setCurrentIndex(form.door_leaves.findData(1))
    assert not any(o.role == "door_53" for o in form.spec().overrides)          # the right leaf's settings went


def test_both_maps_show_the_doors_and_the_drawers_of_the_other(window):
    """A gap closed by a door of the door map is shown as that door on the drawers' gap map (a drawer put there stands
    behind it); a gap with a drawer is shown as that drawer on the door map."""
    form = window.form
    form.door_map.click_cell(0, 1)
    form._door_map_action("each")
    assert form.gap_map.doors == {(0, 1)} and not form.door_map.drawer((0, 1))
    form.gap_map.click_gap(0, 3)
    assert form.spec().gap_drawers == (1003,) and form.door_map.drawer((0, 3))
    assert form.gap_map.doors == {(0, 1)}
    form.gap_map.click_gap(0, 1)                            # a drawer behind the door
    assert form.spec().gap_drawers == (1001, 1003) and form.spec().inner_drawer("drawer_11_face")


def test_shift_selects_a_column_a_drawer_behind_a_door_is_told_and_fewer_shelves_keep_the_other_doors(window):
    form = window.form
    form.door_map.click_cell(0, 1)
    form.door_map.click_cell(0, 3, extend=True)             # Shift+click: the whole column
    assert form.door_map.selected == {(0, 1), (0, 2), (0, 3)}
    form.door_map.click_cell(0, 3)
    form._door_map_action("each")
    form.gap_kind.setCurrentIndex(form.gap_kind.findData("drawer"))
    form.gap_map.click_gap(0, 3)                            # behind the door: an inner drawer, and the form says so
    assert form.spec().inner_drawer("drawer_13_face") and "iç çekmece" in form.gap_note.text()
    form.door_map.click_cell(0, 1)
    form.door_map.click_cell(0, 2, add=True)
    form._door_map_action("add")
    assert form.spec().gap_doors == (code(0, 0, 1, 2), code(0, 0, 3, 3))
    form.inputs["shelf_count"].setValue(1)                  # the door over gap 3 has no gap 3 any more
    assert form.spec().gap_doors == (code(0, 0, 1, 2),)
    assert "kaldırıldı" in form.door_map_note.text() and "çıkarıldı" in form.gap_note.text()
