"""November 2026 in the panel (in-memory FreeCAD): "This part" adds a chamfer from its picture button with the live
section and the 3D preview, a click on the chamfer opens it to change, a click on a shelf pin hole opens its card to
change it, leave it out and put it back by the rule."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import drilling_plan
from tests.test_stage_bp1_gui import qt_app, window  # noqa: F401 (fixtures)


def _model(window):
    return next(c for c in window.project["cabinets"] if c["name"] == "Cabinet")


def _overrides(window):
    return {(o["role"], o["key"]): o["value"] for o in _model(window)["parameters"]["overrides"]}


def _world(window, role, local):
    model = _model(window)
    spec = Cabinet(**model["parameters"])
    part = next(p for p in spec.parts() if p.role == role)
    placement = model.get("placement", {}) or {}
    return tuple(part.position[i] + local[i] + float(placement.get("xyz"[i], 0.0) or 0.0) for i in range(3))


def test_a_chamfer_from_its_picture_button_then_clicked_and_changed(window):
    drawn = []
    window.view_hooks["operation_preview"] = lambda document, polygons: drawn.append(len(polygons))
    assert window.show_part_page(["left"])
    box = window.part_page.operations_box
    assert box.picture is not None and len(box.kind.buttons) == 6
    box.kind.buttons[box.kind.findData("chamfer")].click()          # the picture button
    assert box.kind.currentData() == "chamfer" and box.picture.kind == "chamfer"
    assert box.labels["width"].text() == "Pah ölçüsü" and box.fields["depth"].isHidden()
    assert drawn[-1] == 5                                             # the chamfer's prism shown on the part
    box.boxes["width"].setValue(4)
    assert box.picture.values["width"] == 4                           # the section follows the value
    box.add_button.click()
    assert _overrides(window)[("left", "ops")] == "chamfer face=A edge=L1 width=4"
    assert drawn[-1] == 0                                             # the new page: the preview is gone
    # A click on the chamfer's face in the 3D view opens it to change.
    window.show_clicked_hole(["left"], _world(window, "left", (2.0, 2.0, 300.0)))
    box = window.part_page.operations_box
    assert box.editing == 0 and window.part_page.groups["machining"].isChecked()
    assert not box.delete_button.isHidden() and box.boxes["width"].value() == 4
    box.kind.buttons[box.kind.findData("roundover")].click()
    box.boxes["width"].setValue(5)
    box.add_button.click()                                            # "Apply the change"
    assert _overrides(window)[("left", "ops")] == "roundover face=A edge=L1 width=5"
    window.show_clicked_hole(["left"], _world(window, "left", (1.0, 1.0, 300.0)))
    window.part_page.operations_box.delete_button.click()             # ✕ Remove, from the click
    assert ("left", "ops") not in _overrides(window)


def test_a_click_on_a_rule_hole_changes_it_leaves_it_out_and_puts_it_back(window):
    drawn = []
    window.view_hooks["operation_preview"] = lambda document, polygons: drawn.append(len(polygons))
    assert window.show_part_page(["left"])
    spec = Cabinet(**_model(window)["parameters"])
    pin = sorted((h for h in drilling_plan(spec).holes if h.role == "left" and h.purpose == "shelf_pin"),
                 key=lambda h: h.origin)[0]
    on_wall = (pin.origin[0] - 5.0, pin.origin[1] + pin.diameter / 2, pin.origin[2])
    window.show_clicked_hole(["left"], _world(window, "left", on_wall))
    card = window.part_page.hole_card
    assert card is not None and card.boxes["diameter"].value() == 5 and card.reset_button.isHidden()
    card.boxes["diameter"].setValue(6)
    assert drawn[-1] == 18                                            # the hole as it would be, on the part
    card.apply_button.click()
    value = _overrides(window)[("left", "holes")]
    assert value.startswith("shelf_pin X+ 18/37/") and "diameter=6" in value
    assert "reset:holes" in window.part_page.buttons                  # "Connectors and holes" says so
    # Clicked again: changed, "Back to the rule" offered; left out; back to the rule from the page.
    window.show_clicked_hole(["left"], _world(window, "left", on_wall))
    card = window.part_page.hole_card
    assert not card.reset_button.isHidden() and card.boxes["diameter"].value() == 6
    card.remove_button.click()
    assert _overrides(window)[("left", "holes")].endswith(" off")
    window.part_page.buttons["reset:holes"].click()
    assert ("left", "holes") not in _overrides(window)


def test_an_operation_copied_and_pasted_on_a_mirrored_part_and_on_two_shelves(window):
    assert window.show_part_page(["left"])
    assert window.change_parts([("left", "ops", "chamfer face=A edge=L1 width=3")])     # the outer face, the front
    page = window.part_page
    page.operations_box.copy_buttons[0].click()                     # ⧉
    assert len(page.clipboard) == 1 and "paste" in page.buttons      # the paste line, here too
    assert window.show_part_page(["right"])
    assert page.groups["machining"].isChecked()                      # opened: something waits to be pasted
    page.buttons["paste"].click()
    assert _overrides(window)[("right", "ops")] == "chamfer face=B edge=L1 width=3"   # its outer face is B
    assert window.show_part_page(["shelf_01", "shelf_02"])
    assert page.buttons["paste"].text() == "2 parçaya yapıştır"
    page.buttons["paste"].click()
    overrides = _overrides(window)
    assert overrides[("shelf_01", "ops")] == overrides[("shelf_02", "ops")] == "chamfer face=A edge=L1 width=3"
    page.buttons["paste:clear"].click()
    assert page.clipboard == ()


def test_a_click_on_the_plain_board_picks_its_face_edge_and_place(window):
    drawn = []
    window.view_hooks["operation_preview"] = lambda document, polygons: drawn.append(len(polygons))
    assert window.show_part_page(["left"])
    page = window.part_page
    if not page.groups["machining"].isChecked():
        page.groups["machining"].click()
    window.show_clicked_hole(["left"], _world(window, "left", (18.0, 540.0, 400.0)))    # inner face, by the back
    box = page.operations_box
    assert (box.face.currentData(), box.edge.currentData()) == ("B", "L2")
    assert not box.spot_label.isHidden() and drawn and drawn[-1] == 6      # a groove there, shown on the part
    box.kind.buttons[box.kind.findData("hole")].click()                     # a hole: where the click was
    assert (box.boxes["at"].value(), box.boxes["start"].value()) == (12, 400)
    window.show_clicked_hole(["left"], _world(window, "left", (9.0, 0.0, 300.0)))      # the front edge itself
    box = page.operations_box
    box.kind.buttons[box.kind.findData("hole")].click()
    assert box.face.currentData() == "L1" and box.boxes["start"].value() == 300 and box.boxes["at"].value() == 9
    box.kind.buttons[box.kind.findData("roundover")].click()                # a profile: that edge, nearer face
    assert (box.face.currentData(), box.edge.currentData()) == ("A", "L1")
