"""Real FreeCAD, furniture canvas phase 1: a rectangle with panels on its sides, split in two by a shared panel, shelves
in one space; the divider moved through Freeniture and in the property editor, Undo, save and reopen, a merge that retires
the spaces and deletes the panel once, a move that would leave a space too small refused."""
import pytest

from mobilya.domain.canvas.design import Design, merge, move, push, set_function, split
from tests.helpers import freecad_run

pytestmark = pytest.mark.integration

FRAME = Design(1200, 720, 560, outer=(("left", 18), ("right", 18), ("bottom", 18), ("top", 18)))


def _doc(name):
    import FreeCAD
    return FreeCAD.getDocument(name)


def _boards(cad, doc, canvas):
    """{key: [(x0, x1, z0, z1) of each board]} of the canvas's own bound parts, as the project reads them."""
    found = {}
    for model in cad.inspect_project(doc)["bound"]:
        if model.get("canvas") == canvas:
            assert model["state"] == "ok", (model["canvas_key"], model["problems"])
            found[model["canvas_key"]] = [(round(c["position_mm"][0], 1), round(c["position_mm"][0] + c["size_mm"][0], 1),
                                           round(c["position_mm"][2], 1), round(c["position_mm"][2] + c["size_mm"][2], 1))
                                          for c in model["copies"]]
    return found


def _design(cad, doc, name):
    model = next(m for m in cad.inspect_project(doc)["canvases"] if m["name"] == name)
    return Design.from_json(model["design"])


def test_split_a_rectangle_with_a_shared_panel_and_shelves_and_move_the_divider(cad, tmp_path):
    doc = cad.new_project()
    name = cad.create_canvas(doc, FRAME, "TV ünitesi")["name"]
    assert set(_boards(cad, doc, name)) == {"outer:left", "outer:right", "outer:bottom", "outer:top"}
    design = set_function(split(FRAME, "S1", "x", "from_low", 600, "shared"), "S3", "shelves", 2)
    assert cad.change_canvas(doc, name, design)["changed"]
    boards = _boards(cad, doc, name)
    assert boards["D1"] == [(591.0, 609.0, 18.0, 702.0)]                       # one shared panel on the line
    assert [b[:2] for b in boards["S3:shelves"]] == [(609.0, 1182.0)] * 2       # in the clear space beside it
    assert [b[2] for b in boards["S3:shelves"]] == [234.0, 468.0]
    parts = [m for m in cad.inspect_project(doc)["bound"] if m.get("canvas") == name]
    assert len([m for m in parts if m["canvas_key"] == "D1"]) == 1
    # Moved through Freeniture (typed): the panel and the shelves follow; one Undo step takes it back.
    cad.change_canvas(doc, name, move(design, "D1", 700))
    assert _boards(cad, doc, name)["D1"] == [(691.0, 709.0, 18.0, 702.0)]
    assert _boards(cad, doc, name)["S3:shelves"][0][:2] == (709.0, 1182.0)
    _doc(doc).undo()
    _doc(doc).recompute()
    assert _boards(cad, doc, name)["D1"] == [(591.0, 609.0, 18.0, 702.0)]
    assert _design(cad, doc, name).divider("D1").value == 600
    # Typed in FreeCAD's property editor: FreeCAD's own recompute moves the boards (expressions), no Freeniture call.
    params = _doc(doc).getObject(name).Parameters.Name
    freecad_run(f"d = FreeCAD.getDocument({doc!r})\nd.getObject({params!r}).D1 = 450\nd.recompute()")
    boards = _boards(cad, doc, name)
    assert boards["D1"] == [(441.0, 459.0, 18.0, 702.0)] and boards["S3:shelves"][0][:2] == (459.0, 1182.0)
    assert _design(cad, doc, name).divider("D1").value == 450
    path = tmp_path / "tuval.FCStd"
    cad.save_document(doc, path)
    reopened = cad.reopen_document(doc, path)
    assert _boards(cad, reopened, name) == boards
    # Too small a space is refused before any change.
    with pytest.raises(Exception, match="50 mm"):
        cad.change_canvas(reopened, name, move(_design(cad, reopened, name), "D1", 40))
    assert _boards(cad, reopened, name) == boards
    # Merged: the spaces S2 and S3 are retired, the panel and their shelves go, the identities are never reused.
    merged = merge(_design(cad, reopened, name), "D1")
    cad.change_canvas(reopened, name, merged)
    assert set(_boards(cad, reopened, name)) == {"outer:left", "outer:right", "outer:bottom", "outer:top"}
    again = split(_design(cad, reopened, name), "S1", "z", "ratio", 0.5, "shared")
    assert again.divider("D2").low == "S4"
    cad.change_canvas(reopened, name, again)
    assert _boards(cad, reopened, name)["D2"] == [(18.0, 1182.0, 351.0, 369.0)]     # a level shared panel
    # The canvas's boards are bound parts: the cut list and the production numbers take them.
    from mobilya.services.bound import rows
    listed = rows([m for m in cad.inspect_project(reopened)["bound"]], "TV")
    assert len(listed) == 5 and all(row.thickness == 18 for row in listed)


def _widths(cad, doc, name, keys):
    boards = _boards(cad, doc, name)
    return [boards[k][0] for k in keys]


def test_scenario_a_an_asymmetric_tv_unit_without_a_template(cad, tmp_path):
    """Sections of other widths, heights and depths; open shelves and a shelf tower; a width typed in FreeCAD."""
    from mobilya.domain.canvas.design import set_edge, set_space, split_equal
    doc = cad.new_project()
    design = Design(2400, 1200, 450, outer=(("left", 18), ("right", 18), ("bottom", 18)))
    design = split(design, "S1", "x", "width_high", 600, "shared")       # the low part | a tower 600 clear
    design = split(design, "S2", "z", "width_low", 500)                  # the low part 500 high | air above it
    design = set_edge(set_edge(design, "S4", "top", 18), "S3", "top", 18)
    design = split_equal(design, "S4", "x", 3, "shared")                 # three equal bays
    design = set_function(set_space(design, "S8", depth=350), "S8", "shelves", 1)
    design = set_function(design, "S3", "shelves", 4)
    name = cad.create_canvas(doc, design, "TV ünitesi")["name"]
    boards = _boards(cad, doc, name)
    assert set(boards) == {"outer:left", "outer:right", "outer:bottom", "S4:top", "S3:top", "D1", "D3", "D4",
                           "S8:shelves", "S3:shelves"}
    assert boards["D1"] == [(1764.0, 1782.0, 18.0, 1200.0)]                # the tower's side, full height
    assert boards["S4:top"] == [(18.0, 1764.0, 518.0, 536.0)]              # the low part 500 clear, its own top
    assert boards["D3"][0][3] == 518.0 and len(boards["S3:shelves"]) == 4
    bays = [(18.0, boards["D3"][0][0]), (boards["D3"][0][1], boards["D4"][0][0]), (boards["D4"][0][1], 1764.0)]
    assert max(b - a for a, b in bays) - min(b - a for a, b in bays) < 0.2       # equal clear widths
    shelf = next(m for m in cad.inspect_project(doc)["bound"] if m.get("canvas_key") == "S8:shelves")
    assert shelf["copies"][0]["size_mm"][1] == 350                         # the shallower middle bay
    # The tower made wider in the property editor: the bays stay equal (FreeCAD's own recompute).
    params = _doc(doc).getObject(name).Parameters.Name
    freecad_run(f"d = FreeCAD.getDocument({doc!r})\nd.getObject({params!r}).D1 = 700\nd.recompute()")
    boards = _boards(cad, doc, name)
    assert boards["D1"] == [(1664.0, 1682.0, 18.0, 1200.0)]
    bays = [(18.0, boards["D3"][0][0]), (boards["D3"][0][1], boards["D4"][0][0]), (boards["D4"][0][1], 1664.0)]
    assert max(b - a for a, b in bays) - min(b - a for a, b in bays) < 0.2
    path = tmp_path / "tv.FCStd"
    cad.save_document(doc, path)
    assert _boards(cad, cad.reopen_document(doc, path), name) == boards


def test_scenario_c_a_wardrobe_of_bays_with_shared_panels(cad):
    """Bays of other widths, shared panels, shelves, a minimum clearance; Undo of one change."""
    from mobilya.domain.canvas.design import set_space, split_equal
    doc = cad.new_project()
    design = Design(2400, 2200, 600, outer=(("left", 18), ("right", 18), ("bottom", 18), ("top", 18), ("back", 8)))
    name = cad.create_canvas(doc, design, "Gardırop")["name"]
    design = split(_design(cad, doc, name), "S1", "x", "width_low", 1000, "shared")   # a hanging bay 1000 clear
    design = split_equal(design, "S3", "x", 2, "shared")                              # two shelf bays
    design = set_function(set_function(design, "S4", "shelves", 5), "S5", "shelves", 3)
    design = split(design, "S2", "z", "width_high", 400, "shared")                   # a top shelf over the rail
    design = set_space(design, "S6", min_height=1500)                                 # room to hang clothes
    cad.change_canvas(doc, name, design)
    boards = _boards(cad, doc, name)
    assert boards["D1"][0][:2] == (1018.0, 1036.0) and boards["outer:back"][0][:2] == (18.0, 2382.0)
    assert boards["D3"][0][2:] == (1764.0, 1782.0)                          # the top shelf 400 under the top
    assert len(boards["S4:shelves"]) == 5 and len(boards["S5:shelves"]) == 3
    assert len([m for m in cad.inspect_project(doc)["bound"] if m.get("canvas_key") == "D1"]) == 1
    with pytest.raises(Exception, match="en az 1500 mm"):
        cad.change_canvas(doc, name, move(_design(cad, doc, name), "D3", 700))    # the hanging space too low
    cad.change_canvas(doc, name, move(_design(cad, doc, name), "D1", 1100))
    assert _boards(cad, doc, name)["D1"][0][:2] == (1118.0, 1136.0)
    _doc(doc).undo()
    _doc(doc).recompute()
    assert _boards(cad, doc, name)["D1"][0][:2] == (1018.0, 1036.0)


def test_pulled_out_on_the_left_the_furniture_grows_to_the_left_and_the_rest_stays(cad):
    doc = cad.new_project()
    design = split(FRAME, "S1", "x", "from_low", 600, "shared")
    name = cad.create_canvas(doc, design, "Sola uzayan")["name"]
    before = _boards(cad, doc, name)
    cad.change_canvas(doc, name, push(design, "left", -100), shift=-100)
    after = _boards(cad, doc, name)
    placement = next(m for m in cad.inspect_project(doc)["canvases"] if m["name"] == name)["placement"]
    assert placement["x"] == pytest.approx(-100)                            # the canvas's origin moved left
    assert after["D1"][0][0] == before["D1"][0][0] + 100                   # in the canvas: so the same place in the room
    assert after["outer:left"][0][0] == before["outer:left"][0][0]
