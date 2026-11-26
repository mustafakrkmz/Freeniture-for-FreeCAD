"""Real FreeCAD: the banded edges of a board are shown in the band's colour, on the drilled cut too."""
import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.services import edge_bands
from mobilya.services.edge_bands import EdgeBand

pytestmark = pytest.mark.integration

RED = EdgeBand("EB7", "Kırmızı", "#cc0000", 2.0)


def test_the_banded_edge_is_painted_in_the_band_colour(cad):
    import FreeCAD
    from mobilya.cad import holes
    doc = cad.new_project()
    cad.paint_edge_bands(None, [RED])
    name = cad.create_cabinet(doc, Cabinet(shelf_count=1, model_holes=True), "Bant")["name"]
    cad.change_parts(doc, name, edge_bands.changes(["shelf_01"], RED, 1, 0), "Edge bands")
    root = FreeCAD.getDocument(doc).getObject(name)
    shown = {**holes.panels(root), **holes.drilled(root)}["shelf_01"]
    whole = shown.Shape.BoundBox
    red = [i for i, c in enumerate(shown.ViewObject.DiffuseColor) if abs(c[0] - 0.8) < 0.01 and c[1] < 0.01]
    assert red, shown.ViewObject.DiffuseColor
    for index in red:                              # every red face lies on the front (lowest Y) side of the shelf
        box = shown.Shape.Faces[index].BoundBox
        assert abs(box.YMax - whole.YMin) < 1e-4 and abs(box.YMin - whole.YMin) < 1e-4
    left = holes.panels(root)["left"]
    assert not any(abs(c[0] - 0.8) < 0.01 and c[1] < 0.01 for c in left.ViewObject.DiffuseColor)
    assert cad.paint_edge_bands(doc, [replace_color(RED, "#0000cc")]) >= 1          # a new colour, view only
    assert any(c[2] > 0.79 and c[0] < 0.01 for c in shown.ViewObject.DiffuseColor)


def replace_color(band: EdgeBand, color: str) -> EdgeBand:
    from dataclasses import replace
    return replace(band, color=color)


def test_a_renamed_part_keeps_its_name_in_the_tree(cad):
    import FreeCAD
    from mobilya.cad import holes
    doc = cad.new_project()
    name = cad.create_cabinet(doc, Cabinet(shelf_count=1), "Ad")["name"]
    cad.change_parts(doc, name, [("shelf_01", "name", "Cam rafı")])
    root = FreeCAD.getDocument(doc).getObject(name)
    assert holes.panels(root)["shelf_01"].Label == "Cam rafı ✎"
    cad.change_parts(doc, name, [("shelf_01", "name", None)], "Reset part to the rule")
    assert not holes.panels(root)["shelf_01"].Label.startswith("Cam")


def test_a_board_is_drawn_in_its_materials_colour(cad):
    """October 2026: a part in "Suntalam Antrasit" is drawn dark grey, its banded edge still in the band's colour; a
    material without a colour keeps the part colours; a new library colour repaints at once (view only)."""
    import FreeCAD
    from mobilya.cad import holes
    from mobilya.cad.cabinets import DEFAULT_COLOR
    from mobilya.services.board_materials import BoardMaterial
    grey = BoardMaterial("Suntalam Antrasit", "Suntalam", "Antrasit", "#404040")
    doc = cad.new_project()
    cad.paint_edge_bands(None, [RED], [grey])
    try:
        name = cad.create_cabinet(doc, Cabinet(shelf_count=1, model_holes=True), "Renk")["name"]
        cad.change_parts(doc, name, [("left", "material", "Suntalam Antrasit")] +
                         edge_bands.changes(["left"], RED, 1, 0), "Change part")
        root = FreeCAD.getDocument(doc).getObject(name)
        shown = {**holes.panels(root), **holes.drilled(root)}
        left, right = shown["left"].ViewObject, shown["right"].ViewObject
        assert tuple(round(v, 3) for v in left.ShapeColor[:3]) == (0.251, 0.251, 0.251)
        assert any(abs(c[0] - 0.8) < 0.01 and c[1] < 0.01 for c in left.DiffuseColor)         # the band
        assert tuple(round(v, 3) for v in right.ShapeColor[:3]) == tuple(round(v, 3) for v in DEFAULT_COLOR)
        cad.paint_edge_bands(doc, [RED], [BoardMaterial("Suntalam Antrasit", "Suntalam", "Antrasit", "#808080")])
        assert round(left.ShapeColor[0], 3) == 0.502
        cad.paint_edge_bands(doc, [RED], [])
        assert tuple(round(v, 3) for v in left.ShapeColor[:3]) == tuple(round(v, 3) for v in DEFAULT_COLOR)
    finally:
        cad.paint_edge_bands(None, [RED], [])


def test_a_hung_cabinet_shows_the_bottom_edges_of_its_sides_banded(cad):
    """October 2026: from 300 mm above the floor the sides' bottom edges are banded (painted, on the cut list); moved
    down to the floor they are bare again. The model's parameters stay as given."""
    import FreeCAD
    from mobilya.cad import holes
    from mobilya.services.cutlist import from_model
    doc = cad.new_project()
    cad.paint_edge_bands(None, [EdgeBand("EB8", "Mavi", "#0000cc", 0.8, default=True)])
    name = cad.create_cabinet(doc, Cabinet(door_count=1, depth=320), "Üst", {"x": 0, "y": 0, "z": 1450,
                                                                             "rotation": 0})["name"]
    root = FreeCAD.getDocument(doc).getObject(name)

    def banded(role):
        part = holes.panels(root)[role]
        whole = part.Shape.BoundBox
        base = tuple(round(c, 3) for c in part.ViewObject.ShapeColor[:3])
        return sorted(f"{'Y' if abs(f.BoundBox.YMax - f.BoundBox.YMin) < 1e-4 else 'Z'}"
                      f"{'-' if min(abs(f.BoundBox.YMin - whole.YMin), abs(f.BoundBox.ZMin - whole.ZMin)) < 1e-4 else '+'}"
                      for f, c in zip(part.Shape.Faces, part.ViewObject.DiffuseColor)
                      if tuple(round(v, 3) for v in c[:3]) != base)

    assert banded("left") == ["Y-", "Z-"]                     # the front edge and the bottom one
    model = cad.inspect_cabinet(doc, name)

    def left_row(model):
        return next(row for row in from_model(model) if row.role == "left")

    assert model["parameters"]["hung"] is False and left_row(model).band_width == 1
    cad.resize_cabinet(doc, name, Cabinet(door_count=1, depth=320), None, {"x": 0, "y": 0, "z": 0, "rotation": 0})
    assert banded("left") == ["Y-"] and left_row(cad.inspect_cabinet(doc, name)).band_width == 0


def test_smart_banding_goes_through_freecad_in_one_step(cad):
    """November 2026: the smart banding's exceptions are kept and undone in one step."""
    import FreeCAD
    from dataclasses import replace
    from mobilya.domain.overrides import Override
    from mobilya.i18n import tr
    from mobilya.services import smart_bands
    doc = cad.new_project()
    cabinet = Cabinet(shelf_count=1, plinth_height=100, overrides=(Override("shelf_01", "band_short", 2),))
    name = cad.create_cabinet(doc, cabinet, "Alt")["name"]
    found = smart_bands.changes(cabinet, smart_bands.plan(cabinet))
    assert ("shelf_01", "band_short", None) in found             # the shelf's ends against the sides: bare again
    cad.change_parts(doc, name, found, "Smart edge banding")
    document = FreeCAD.getDocument(doc)
    assert list(document.UndoNames)[0] == tr("Smart edge banding")
    keep = {(c[0], c[1]) for c in found}
    applied = replace(cabinet, overrides=tuple(o for o in cabinet.overrides if (o.role, o.key) not in keep)
                      + tuple(Override(*c) for c in found if c[2] is not None))
    plans = {p.role: p for p in smart_bands.plan(applied)}
    for part in applied.parts():
        if part.role in plans:
            assert sorted(part.banded_ends()) == sorted(plans[part.role].shown)
