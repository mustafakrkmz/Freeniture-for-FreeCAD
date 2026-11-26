"""Real FreeCAD acceptance of the 19 October 2026 audit fixes (F03, F04) and the October requests: the new cabinet
settings and exceptions in the native model, through save and reopen, and an older model without them."""
from dataclasses import asdict, replace

import pytest

from mobilya import api
from mobilya.domain.cabinet import Cabinet
from mobilya.settings import Settings
from tests.helpers import freecad_run
from tests.test_features_integration import assert_matches

pytestmark = pytest.mark.integration

BASE = dict(height=820, depth=560, plinth_height=100, worktop_thickness=38)


def _doc(name):
    import FreeCAD
    return FreeCAD.getDocument(name)


# ------------------------------------------------------------------------------------------- F03
def test_removing_the_last_worktop_never_deletes_a_users_object_in_its_group(cad):
    doc = cad.new_project()
    name = cad.create_cabinet(doc, Cabinet(width=600, door_count=1, shelf_count=1, **BASE), "Alt 1")["name"]
    from mobilya.cad import worktops
    document = _doc(doc)
    root = worktops.container(document)
    assert root is not None and worktops.objects(document)
    fixture = document.addObject("Part::Box", "UserFixture")
    root.addObject(fixture)
    document.recompute()
    with pytest.raises(Exception):
        cad.delete_cabinet(doc, name)
    document = _doc(doc)
    assert document.getObject("UserFixture") is not None and document.getObject(name) is not None
    assert worktops.container(document) is not None and worktops.objects(document)
    # Without the user's object the worktop goes with the last cabinet as before.
    root = worktops.container(document)
    root.removeObject(document.getObject("UserFixture"))
    document.removeObject("UserFixture")
    cad.delete_cabinet(doc, name)
    assert worktops.container(_doc(doc)) is None


# ------------------------------------------------------------------------------------------- F04
def test_a_native_edit_that_breaks_a_bound_part_is_reported_as_an_error(cad, tmp_path):
    from tests.test_stage_bp1_integration import CABINET, shelf_spec
    session = api.Session(cad, None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "F04", "code": "BP"})
    cabinet = session.execute("cabinet_create", {"spec": asdict(CABINET), "label": "Dolap 1",
                                                 "placement": {"x": 0, "y": 0, "z": 0, "rotation": 0}})["name"]
    name = session.execute("bound_create", {"spec": shelf_spec(cabinet), "label": "Raf"})["name"]
    assert session.execute("bound_describe", {"name": name})["state"] == "ok"
    document = _doc(session.document)
    document.getObject(name).Parameters.GapA1 = 800          # in the property editor: no room left between the faces
    document.recompute()
    described = session.execute("bound_describe", {"name": name})
    assert described["state"] == "error" and described["problems"]
    from mobilya.cad import bound
    assert next(b for b in bound.inspect(document) if b["name"] == name)["stored_state"] == "ok"


# ------------------------------------------------------------------------------------------- the October requests
def test_insets_the_top_and_drawer_options_live_in_the_native_model_and_survive_reopening(cad, tmp_path):
    from mobilya.services import overrides as ov
    doc = cad.new_project()
    spec = Cabinet(width=1500, height=2000, depth=560, partition_count=2, shelf_count=4, door_count=0,
                   shelf_inset=25, top_mount="inside", plinth_height=80, drawer_bottom="groove",
                   gap_drawers=(1002, 1004), gap_drawer_front="overlay", gap_drawer_depth=450)
    spec = ov.change(spec, [("partition_2", "inset", 60), ("partition_2", "shelves", True),
                            ("shelf_b3_04", "inset", 10), ("drawer_b1_14_face", "bottom", "rabbet")])
    name = cad.create_cabinet(doc, spec, "Girintili")["name"]
    assert_matches(cad.inspect_cabinet(doc, name), spec)
    properties = freecad_run(f"r = FreeCAD.getDocument({doc!r}).getObject({name!r}).Parameters\n"
                             "print(r.ShelfInset.Value, r.TopMount, r.DrawerBottom, r.GapDrawerFront, "
                             "r.GapDrawerDepth.Value)")
    assert properties.split() == ["25.0", "inside", "groove", "overlay", "450.0"]
    path = tmp_path / "girinti.FCStd"
    cad.save_document(doc, path)
    reopened = cad.reopen_document(doc, path)
    model = cad.inspect_cabinet(reopened, name)
    assert_matches(model, spec)
    # A change in the property editor: every shelf 40 mm in (the aligned and the own ones keep theirs).
    _doc(reopened).getObject(name).Parameters.ShelfInset = 40
    _doc(reopened).recompute()
    shelves = {p["role"]: p["position_mm"][1] for p in cad.inspect_cabinet(reopened, name)["parts"]
               if p["role"].startswith("shelf_")}
    assert shelves["shelf_b1_01"] == 40 and shelves["shelf_b2_01"] == 60 and shelves["shelf_b3_04"] == 10


def test_a_model_made_before_the_october_settings_keeps_its_shelves_and_top(cad, tmp_path):
    doc = cad.new_project()
    spec = Cabinet(door_count=1, shelf_count=2, plinth_height=100, shelf_inset=5, top_mount="inside")
    name = cad.create_cabinet(doc, spec, "Eski")["name"]
    new = ["ShelfInset", "TopMount", "DrawerBottom", "GapDrawerFront", "GapDrawerDepth"]
    freecad_run(f"d = FreeCAD.getDocument({doc!r})\nr = d.getObject({name!r})\n"
                f"for prop in {new!r}:\n    r.Parameters.removeProperty(prop)\n"
                f"for prop in ('ShelfInset', 'GapDrawerDepth'):\n"
                f"    if prop in r.PropertiesList:\n        r.setExpression(prop, None)\n        r.removeProperty(prop)\n"
                f"d.recompute()")
    path = tmp_path / "eski.FCStd"
    cad.save_document(doc, path)
    reopened = cad.reopen_document(doc, path)
    model = cad.inspect_cabinet(reopened, name)
    assert model["parameters"] == asdict(spec)
    assert_matches(model, spec)
    upgraded = replace(spec, shelf_inset=0, top_mount="over")
    cad.resize_cabinet(reopened, name, upgraded)
    assert_matches(cad.inspect_cabinet(reopened, name), upgraded)
