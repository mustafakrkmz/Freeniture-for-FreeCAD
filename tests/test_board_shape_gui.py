"""November 2026 in the panel (in-memory FreeCAD): "This part" rounds a side's corner from its shape box, shows the
shape before it is put on, takes it off again, and draws the board in the Sketcher and takes the drawing back."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

from tests.test_stage_bp1_gui import qt_app, window  # noqa: F401 (fixtures)


def _overrides(window):
    model = next(c for c in window.project["cabinets"] if c["name"] == "Cabinet")
    return {(o["role"], o["key"]): o["value"] for o in model["parameters"]["overrides"]}


def _box(window):
    return window.part_page.controls["shape"]


def test_a_corner_rounded_from_the_shape_box_and_taken_off_again(window):
    assert window.show_part_page(["left"])
    box = _box(window)
    assert box.picture.upright and not box.features
    box.kind.setCurrentIndex(box.kind.findData("round"))
    box.place.setCurrentIndex(box.place.findData("S2L1"))
    box.first.setValue(40)
    assert len(box.picture.vertices) == 5 and box.put.isEnabled()      # shown before it is put on
    box.first.setValue(5000)                                            # too big: said, not put on
    assert not box.note.isHidden() and not box.put.isEnabled()
    box.first.setValue(40)
    box.put.click()
    assert _overrides(window)[("left", "shape")] == "round corner=S2L1 radius=40"
    box = _box(window)                                                  # the page built again
    assert len(box.features) == 1
    box.kind.setCurrentIndex(box.kind.findData("chamfer"))
    box.place.setCurrentIndex(box.place.findData("S2L2"))
    box.first.setValue(20)
    box.second.setValue(20)
    box.put.click()
    assert _overrides(window)[("left", "shape")] == \
        "round corner=S2L1 radius=40; chamfer corner=S2L2 length=20 width=20"
    window.part_page.buttons["reset:shape"].click()                     # back to the rectangle
    assert ("left", "shape") not in _overrides(window)


def test_a_side_drawn_in_the_sketcher_and_the_drawing_taken_back(window):
    assert window.show_part_page(["left"])
    _box(window).draw.click()
    sketches = window.cad.documents[window.document]["sketches"]
    assert ("Cabinet", "left") in sketches
    drawn = "outline 0,0 702,0 702,552 400,552 400,500 300,500 300,552 0,552"       # a slot in the back edge
    sketches[("Cabinet", "left")] = drawn
    _box(window).take.click()
    assert _overrides(window)[("left", "shape")] == drawn
    assert len(_box(window).features) == 1
