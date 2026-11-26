"""Real FreeCAD 1.0 (November 2026): a pattern drawn in the Sketcher taken into Formniture, cut into a door of a
cabinet with repeated frame lines (one Undo step), carried by the document; a drawer box of its own height."""
import pytest

from mobilya.domain.cabinet import Cabinet
from tests.test_stage_bp2_integration import (  # noqa: F401 (fixtures)
    choose, click, documents, gui, settle, state,
)

pytestmark = pytest.mark.integration

CABINET = Cabinet(width=800, height=720, depth=560, plinth_height=0, door_count=2, shelf_count=1)


def test_a_sketch_pattern_and_repeated_frames_cut_into_a_door(gui, documents, tmp_path):
    import FreeCAD
    import Part
    import Sketcher
    from mobilya.cad import holes
    from formniture.cad import motif_store
    from formniture.domain import motifs
    from formniture.ui import workbench as formniture
    app = gui.app()
    choose(app.solid.type_choice, "cabinet")
    app.new_project()
    app.form.set_spec(CABINET)
    app.create_cabinet()
    settle()
    doc = FreeCAD.getDocument(app.document)
    root = doc.getObject(app.selected)
    # A diamond with a circle in it, drawn in a sketch standing anywhere in the document.
    sketch = doc.addObject("Sketcher::SketchObject", "Baklava")
    sketch.Placement = FreeCAD.Placement(FreeCAD.Vector(1500, 0, 0), FreeCAD.Rotation(FreeCAD.Vector(1, 0, 0), 90))
    corners = [FreeCAD.Vector(*p) for p in ((0, 0, 0), (40, 50, 0), (0, 100, 0), (-40, 50, 0))]
    for a, b in zip(corners, corners[1:] + corners[:1]):
        sketch.addGeometry(Part.LineSegment(a, b))
    sketch.addGeometry(Part.Circle(FreeCAD.Vector(0, 50, 0), FreeCAD.Vector(0, 0, 1), 12))
    doc.recompute()
    motif = motif_store.from_shape(sketch, "Baklava")
    assert (round(motif.width), round(motif.height)) == (80, 100) and len(motif.paths) == 2
    panel = formniture.panel()
    panel.data_dir = tmp_path
    panel._quiet_names = True
    panel._keep_pattern(motif, [])
    text = ("design name=Desenli frame=70; line tool=V90 depth=3 sharp repeat=3 step=12; "
            "motif tool=V60 depth=3 pattern=Baklava margin=30 copies=2 gap=40")
    before = state(doc)
    motif_store.store(doc, text)
    assert app.change_parts([("door_1", "design", text)])
    settle()
    assert doc.UndoCount == before[1] + 1
    cut = holes.drilled(root)["door_1"].Shape
    box = holes.panels(root)["door_1"].Shape
    assert cut.isValid() and len(cut.Solids) == 1 and cut.Volume < box.Volume - 1000
    # The document carries the pattern: without the library it is found with the document.
    motifs.register([], notify=False)
    assert motifs.get("Baklava").height == 100
    assert [m.name for m in motif_store.stored(doc)] == ["Baklava"]
    doc.removeObject(sketch.Name)


def test_a_drawer_box_lower_than_its_front_in_the_native_model(cad):
    from mobilya.services import overrides as ov
    doc = cad.new_project()
    spec = ov.change(Cabinet(width=600, height=720, depth=560, plinth_height=100, door_count=0, shelf_count=0,
                             drawer_count=3), [("drawer_2_face", "box", 100)])
    name = cad.create_cabinet(doc, spec, "Sığ çekmece")["name"]
    model = cad.inspect_cabinet(doc, name)
    sides = {p["role"]: p["size_mm"][2] for p in model["parts"] if p["role"].endswith("_side_l")}
    assert sides["drawer_2_side_l"] == 100 and sides["drawer_1_side_l"] > 100
