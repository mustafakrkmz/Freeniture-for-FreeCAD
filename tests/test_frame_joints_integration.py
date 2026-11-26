"""Real FreeCAD: framed doors without rails running into their stiles (October 2026). A butt frame's boards meet face
to face; a mitred frame's full-length boards are cut at 45° in the corners, with or without the holes modelled, and
the cut is current after save and reopen."""
from dataclasses import replace

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.services import overrides as ov
from tests.test_features_integration import assert_matches

pytestmark = pytest.mark.integration

FRAMED = Cabinet(width=800, height=720, depth=560, plinth_height=0, door_count=2, shelf_count=1, door_style="framed")
FRAME = ("stile_l", "stile_r", "rail_b", "rail_t")


def _shapes(doc, name, door="door_1"):
    """The shown solid of every frame board of a door (the cut where there is one)."""
    import FreeCAD
    from mobilya.cad import holes
    root = FreeCAD.getDocument(doc).getObject(name)
    shown = {getattr(o, "FurnitureRole", "").split("::")[0]: o for o in holes.shown_objects(root)}
    return {board: shown[f"{door}_{board}"].Shape for board in FRAME}


def _frame_checks(shapes, width, height, frame, thickness=18.0, drilled=False):
    assert all(s.isValid() and len(s.Solids) == 1 for s in shapes.values())
    total = sum(s.Volume for s in shapes.values())
    frame_volume = (width * height - (width - 2 * frame) * (height - 2 * frame)) * thickness
    if drilled:                         # the hinge cups and handle holes take a little more
        assert frame_volume * 0.98 < total < frame_volume - 1
    else:
        assert total == pytest.approx(frame_volume, rel=1e-6)
    boards = list(shapes.values())
    for i, a in enumerate(boards):
        for b in boards[i + 1:]:
            assert a.common(b).Volume == pytest.approx(0, abs=1e-3)      # no board runs into another


def test_butt_and_mitred_frames_have_no_board_inside_another(cad, tmp_path):
    from mobilya.cad import holes
    import FreeCAD
    doc = cad.new_project()
    name = cad.create_cabinet(doc, FRAMED, "Çerçeveli")["name"]
    model = cad.inspect_cabinet(doc, name)
    assert_matches(model, FRAMED)
    _frame_checks(_shapes(doc, name), 397, 717, 60)
    assert not holes.drilled(FreeCAD.getDocument(doc).getObject(name))       # butt boards are plain boxes
    mitred = replace(FRAMED, frame_joint="mitre")
    cad.resize_cabinet(doc, name, mitred)
    model = cad.inspect_cabinet(doc, name)
    assert_matches(model, mitred)
    assert model["holes"]["modelled"] and not model["holes"]["stale"]
    shapes = _shapes(doc, name)
    _frame_checks(shapes, 397, 717, 60)
    assert shapes["rail_b"].BoundBox.XLength == pytest.approx(397)        # full length, cut at 45° in the corners
    # One glass door with its own 75 mm mitred profile and the holes modelled: the dowel-free mitres and the hinge
    # cups in one cut; save and reopen keep it current.
    glass = ov.change(replace(FRAMED, model_holes=True), [("door_2", "style", "glass"), ("door_2", "frame", 75),
                                                         ("door_2", "joint", "mitre")])
    cad.resize_cabinet(doc, name, glass)
    _frame_checks(_shapes(doc, name, "door_2"), 397, 717, 75, drilled=True)
    door_1 = _shapes(doc, name)
    rails = [s for k, s in door_1.items() if k.startswith("rail")]
    assert all(s.Volume < 277 * 60 * 18 for s in rails)                    # butt rails with their dowel holes
    path = tmp_path / "cerceve.FCStd"
    cad.save_document(doc, path)
    reopened = cad.reopen_document(doc, path)
    model = cad.inspect_cabinet(reopened, name)
    assert_matches(model, glass)
    assert model["holes"]["modelled"] and not model["holes"]["stale"]
    _frame_checks(_shapes(reopened, name, "door_2"), 397, 717, 75, drilled=True)


def test_a_door_with_its_own_mitred_frame_goes_back_to_flat(cad):
    """One door framed with its own profile and joint, then flat again: its frame boards go, the flat door is back."""
    import FreeCAD
    plain = replace(FRAMED, door_style="slab")
    doc = cad.new_project()
    name = cad.create_cabinet(doc, plain, "Düz")["name"]
    framed = ov.change(plain, [("door_1", "style", "framed"), ("door_1", "frame", 70), ("door_1", "joint", "mitre")])
    cad.resize_cabinet(doc, name, framed)
    roles = {p["role"] for p in cad.inspect_cabinet(doc, name)["parts"]}
    assert "door_1_stile_l" in roles and "door_1" not in roles
    flat = ov.set_value(framed, "door_1", "style", "slab")
    assert flat.overrides == ()
    cad.resize_cabinet(doc, name, flat)
    model = cad.inspect_cabinet(doc, name)
    assert_matches(model, flat)
    roles = {p["role"] for p in model["parts"]}
    assert "door_1" in roles and not any(r.startswith("door_1_") for r in roles)
    FreeCAD.closeDocument(doc)
