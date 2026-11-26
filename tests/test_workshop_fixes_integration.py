"""The workshop's October 2026 list in a real FreeCAD: a drawer put into a gap between the shelves and a top over the
sides are built, drilled and kept through save and reopen; inset fronts meet no board."""
import itertools

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.services import overrides as ov


@pytest.mark.integration
def test_a_gap_drawer_and_a_top_over_the_sides_in_freecad(cad, tmp_path):
    import FreeCAD
    doc = cad.new_project()
    spec = Cabinet(height=1400, shelf_count=2, door_count=2, door_overlay="inset", drawer_count=1, drawer_height=180,
                   gap_drawers=(1002,))
    spec = ov.set_value(spec, "top", "mount", "over")
    name = cad.create_cabinet(doc, spec)["name"]
    model = cad.inspect_cabinet(doc, name)
    roles = {p["role"] for p in model["parts"]}
    assert {"drawer_12_face", "drawer_12_side_l", "drawer_1_face", "divider"} <= roles
    assert all(p["valid"] and p["solid_count"] == 1 for p in model["parts"])
    root = FreeCAD.getDocument(doc).getObject(name)
    boards = [o for o in root.Group if hasattr(o, "Shape") and getattr(o, "FurnitureRole", "") and
              "FittingKind" not in o.PropertiesList and not o.Shape.isNull()]
    met = [(a.FurnitureRole, b.FurnitureRole) for a, b in itertools.combinations(boards, 2)
           if a.Shape.BoundBox.intersect(b.Shape.BoundBox) and a.Shape.common(b.Shape).Volume > 1.0]
    assert met == []
    path = tmp_path / "workshop.FCStd"
    cad.save_document(doc, path)
    reopened = cad.reopen_document(doc, path)
    again = Cabinet(**cad.inspect_cabinet(reopened, name)["parameters"])
    assert again.gap_drawers == (1002,) and again.top_over


@pytest.mark.integration
def test_every_appliance_stand_in_is_one_solid_in_freecad(cad):
    """Each kind's details (handles, round door, burners, bowls, tap) fuse with its body into one valid solid."""
    import FreeCAD
    from mobilya.cad.fittings import objects
    from mobilya.domain.appliances import DEFAULT_APPLIANCES
    from mobilya.services.kitchen import RunStyle, unit_for
    doc = cad.new_project()
    x = 0.0
    for appliance in DEFAULT_APPLIANCES:
        if appliance.mount == "cutout":
            kind = "hob" if appliance.kind == "hob" else "sink"
            spec = Cabinet(width=900, height=820, depth=560, plinth_height=100, door_count=2, worktop_thickness=38,
                           cutout=kind, cutout_width=appliance.cutout[0], cutout_depth=appliance.cutout[1],
                           cutout_appliance=appliance.key)
        else:
            spec = unit_for(appliance, RunStyle()).spec
        name = cad.create_cabinet(doc, spec, appliance.key, {"x": x, "y": 0, "z": 0, "rotation": 0})["name"]
        x += spec.width + 100
        found = objects(FreeCAD.getDocument(doc).getObject(name))
        stand_ins = [obj for key, obj in found.items() if key.endswith("::appliance")]
        assert stand_ins and all(len(obj.Shape.Solids) == 1 and obj.Shape.isValid() for obj in stand_ins), \
            appliance.key


@pytest.mark.integration
def test_the_outputs_tab_closed_with_its_cross_comes_back_with_its_contents():
    from mobilya.ui import workbench
    from mobilya.ui.qt import QApplication
    workbench.show_outputs()
    QApplication.processEvents()
    workbench._state["subwindow"].close()            # the × of the tab
    QApplication.processEvents()
    workbench.show_outputs()
    QApplication.processEvents()
    app = workbench.app()
    assert workbench._state["subwindow"].isVisible() and app.outputs.isVisible() and app.tabs.isVisible()
