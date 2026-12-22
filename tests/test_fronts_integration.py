"""Real FreeCAD acceptance for stage B: front fit, framed doors, hinges, handles, push latches, legs."""
from dataclasses import asdict, replace
import itertools
import json

import pytest

from mobilya.domain.cabinet import BASE_TYPES, DOOR_OVERLAYS, HANDLE_TYPES, Cabinet
from mobilya.domain.drilling import drilling_plan
from mobilya.domain.fittings import fittings
from mobilya.domain.presets import PRESETS_BY_KEY
from mobilya.i18n import tr
from mobilya.services.cutlist import from_model
from tests.helpers import freecad_run
from tests.test_features_integration import assert_matches

pytestmark = pytest.mark.integration


def fitting_report(doc: str, name: str) -> dict:
    """Every fitting object as FreeCAD sees it: key -> kind, validity, solids, bounds, visibility."""
    return json.loads(freecad_run(
        f"import json\nr = FreeCAD.getDocument({doc!r}).getObject({name!r})\n"
        "out = {}\n"
        "for o in r.Group:\n"
        "    if 'FittingKind' in o.PropertiesList:\n"
        "        s = o.Shape\n"
        "        b = s.optimalBoundingBox(False) if hasattr(s, 'optimalBoundingBox') else s.BoundBox\n"
        "        out[o.FurnitureRole] = [o.FittingKind, o.Shape.isValid(), len(o.Shape.Solids), o.TypeId,\n"
        "                                [b.XMin, b.YMin, b.ZMin, b.XMax, b.YMax, b.ZMax], o.ViewObject.Visibility,\n"
        "                                o.FurnitureGroup]\n"
        "print(json.dumps(out))"))


def assert_fittings(doc: str, name: str, spec: Cabinet, elevation: float = 0.0) -> dict:
    expected = {f.key: f for f in fittings(spec, elevation)}
    found = fitting_report(doc, name)
    assert set(found) == set(expected)
    for key, (kind, valid, solids, type_id, bounds, _, group) in found.items():
        assert valid and solids == 1 and type_id == "Part::Feature", key
        assert kind == expected[key].kind and group == expected[key].group
        low, high = expected[key].bounds()
        # BoundBox and the triangulated optimal box are approximate around curved faces; the exact
        # (non-triangulated) optimal box matches the domain solids.
        assert bounds == pytest.approx([*low, *high], abs=0.01), key
    return found


@pytest.mark.parametrize("fit", DOOR_OVERLAYS)          # a document each: one with all of them gets slower and slower
@pytest.mark.parametrize("door", ("slab", "framed"))
def test_every_fit_style_handle_and_base_builds_in_freecad(cad, fit, door):
    doc = cad.new_project()
    x = 0.0
    built = 0
    for overlay, style, handle, base in itertools.product((fit,), (door,), HANDLE_TYPES, BASE_TYPES):
        if handle == "gola" and overlay == "inset":
            continue                    # the Gola profile takes overlay fronts (refused otherwise)
        height = {"plinth": 100, "legs": 120, "plinth_legs": 120}[base]
        spec = Cabinet(width=600, height=820, plinth_height=height, base_type=base, door_overlay=overlay,
                       door_style=style, handle_type=handle, front_thickness=20, door_count=1, shelf_count=1,
                       drawer_count=1, drawer_height=170, drawer_position="top",
                       hinge_angle=(95, 110, 165)[built % 3])
        name = cad.create_cabinet(doc, spec, f"{overlay}-{style}-{handle}-{base}",
                                  {"x": x, "y": 0, "z": 0, "rotation": 0})["name"]
        x += 650
        model = cad.inspect_cabinet(doc, name)
        assert_matches(model, spec)
        assert model["fittings"]["stale"] is False
        assert model["fittings"]["count"] == model["fittings"]["expected"] == len(fittings(spec))
        assert_fittings(doc, name, spec)
        # The cut list reads the native model; fittings never become panels.
        assert len(from_model(model)) == len(spec.parts())
        built += 1
    assert built == len(HANDLE_TYPES) * 3 - (3 if fit == "inset" else 0)


def test_framed_inset_door_with_push_latch_and_levellers_drilled_in_3d(cad, tmp_path):
    import math
    doc = cad.new_project()
    spec = Cabinet(width=800, height=800, depth=450, plinth_height=20, base_type="levellers", door_count=2,
                   shelf_count=1, door_overlay="inset", door_style="framed", front_thickness=20, hinge_angle=165,
                   handle_type="push", model_holes=True)
    name = cad.create_cabinet(doc, spec, "Shaker gömme")["name"]
    model = cad.inspect_cabinet(doc, name)
    assert_matches(model, spec)
    plan = drilling_plan(spec)
    assert model["holes"]["modelled"] and not model["holes"]["stale"]
    assert model["holes"]["drilled_parts"] == len(plan.roles())
    assert {"door_1_stile_l", "door_2_stile_r", "top", "bottom"} <= set(plan.roles())
    # Leveller inserts and latch plate holes remove exactly their cylinders from the bottom and the top.
    for role, purposes in (("bottom", {"leveller_insert"}), ("top", {"latch_plate"})):
        own = [h for h in plan.for_role(role) if h.purpose in purposes]
        assert own
        volumes = json.loads(freecad_run(
            f"import json\nr = FreeCAD.getDocument({doc!r}).getObject({name!r})\n"
            f"box = next(c for c in r.Group if c.FurnitureRole == {role!r})\n"
            f"cut = next(c for c in r.Group if c.FurnitureRole == {role + '::drilled'!r})\n"
            "print(json.dumps([box.Shape.Volume - cut.Shape.Volume, len(cut.Shape.Solids)]))"))
        removed_by_own = sum(math.pi * (h.diameter / 2) ** 2 * h.depth for h in own)
        assert volumes[1] == 1 and volumes[0] >= removed_by_own - 1e-3
    assert_fittings(doc, name, spec)
    assert {f.kind for f in fittings(spec)} == {"latch", "leveller"}
    # STEP: one solid per panel (drilled where drilled) and per fitting.
    path = tmp_path / "shaker.step"
    cad.export_step(doc, path)
    solids = json.loads(freecad_run("import json, Import\nd = FreeCAD.newDocument('StepCheckB')\n"
                                    f"Import.insert({str(path)!r}, d.Name)\n"
                                    "n = sum(len(o.Shape.Solids) for o in d.Objects "
                                    "if o.isDerivedFrom('Part::Feature'))\n"
                                    "FreeCAD.closeDocument(d.Name)\nprint(json.dumps(n))"))
    assert solids == model["part_count"] + model["fittings"]["count"]


def test_option_transitions_keep_identities_and_undo(cad):
    doc = cad.new_project()
    spec = Cabinet(width=600, height=820, plinth_height=100, door_count=1, shelf_count=1)
    name = cad.create_cabinet(doc, spec, "Geçişler")["name"]
    identities = {p["role"]: p["name"] for p in cad.inspect_cabinet(doc, name)["parts"]}
    steps = [
        replace(spec, door_style="framed", handle_type="knob"),
        replace(spec, door_style="framed", handle_type="profile", door_overlay="inset"),
        replace(spec, base_type="legs", handle_type="push", door_overlay="half", hinge_angle=95),
        replace(spec, base_type="levellers", plinth_height=25, drawer_count=1, drawer_height=170,
                drawer_position="top", handle_type="profile"),
        spec,
    ]
    for step in steps:
        cad.resize_cabinet(doc, name, step)
        model = cad.inspect_cabinet(doc, name)
        assert_matches(model, step)
        assert_fittings(doc, name, step)
        for part in model["parts"]:
            if part["role"] in ("left", "right", "bottom", "top", "back", "shelf_01"):
                assert part["name"] == identities[part["role"]], part["role"]
    # Legs: the plinth board went away; back to the plinth it is a new board, the carcass is the same.
    assert cad.undo(doc) == tr("Resize cabinet")
    assert_matches(cad.inspect_cabinet(doc, name), steps[-2])
    assert_fittings(doc, name, steps[-2])
    assert cad.redo(doc) == tr("Resize cabinet")
    assert_fittings(doc, name, spec)


def test_handles_hide_with_the_fronts_and_wall_handles_sit_low(cad):
    doc = cad.new_project()
    wall = PRESETS_BY_KEY["kitchen_wall"]
    name = cad.create_cabinet(doc, wall.cabinet(), "Üst", {"x": 0, "y": 0, "z": wall.elevation, "rotation": 0})["name"]
    found = assert_fittings(doc, name, wall.cabinet(), wall.elevation)
    (bounds,) = [v[4] for v in found.values()]
    assert bounds[2] < 720 / 2                                                   # handle near the bottom edge
    assert cad.set_fronts_visible(doc, False) == 1                               # one door; its handle follows
    assert not any(v[5] for v in fitting_report(doc, name).values())
    assert cad.inspect_cabinet(doc, name)["fronts_visible"] is False
    # Updating while the fronts are hidden keeps the new handles hidden too.
    cad.resize_cabinet(doc, name, wall.cabinet(handle_type="knob"),
                       placement={"x": 0, "y": 0, "z": wall.elevation, "rotation": 0})
    assert not any(v[5] for v in fitting_report(doc, name).values())
    cad.set_fronts_visible(doc, True)
    assert all(v[5] for v in fitting_report(doc, name).values())


def test_fittings_survive_save_and_report_native_edits_as_stale(cad, tmp_path):
    doc = cad.new_project()
    spec = PRESETS_BY_KEY["shaker_base"].cabinet()
    name = cad.create_cabinet(doc, spec, "Shaker")["name"]
    path = tmp_path / "shaker.FCStd"
    cad.save_document(doc, path)
    reopened = cad.reopen_document(doc, path)
    restored = cad.inspect_cabinet(reopened, name)
    assert_matches(restored, spec)
    assert restored["fittings"]["stale"] is False
    assert_fittings(reopened, name, spec)
    # Native edits move the parametric panels; the static fittings are reported until the app updates them.
    freecad_run(f"d = FreeCAD.getDocument({reopened!r})\np = d.getObject({name!r}).Parameters\n"
                "p.Width = 700\np.FrameWidth = 70\np.PlinthHeight = 120\nd.recompute()")
    edited = replace(spec, width=700, frame_width=70, plinth_height=120)
    model = cad.inspect_cabinet(reopened, name)
    assert_matches(model, edited)
    assert model["fittings"]["stale"] is True
    cad.resize_cabinet(reopened, name, edited)
    assert cad.inspect_cabinet(reopened, name)["fittings"]["stale"] is False
    assert_fittings(reopened, name, edited)


def test_v05_cabinet_without_stage_b_properties_opens_and_upgrades(cad):
    doc = cad.new_project()
    spec = Cabinet(door_count=1, handle_spacing=0)
    name = cad.create_cabinet(doc, spec, "v0.5")["name"]
    new = ["BaseType", "HingeAngle", "DoorOverlay", "DoorStyle", "FrameWidth", "FramePanelThickness", "HandleType"]
    mirrors = ["HingeAngle", "FrameWidth", "FramePanelThickness"]
    freecad_run(f"d = FreeCAD.getDocument({doc!r})\nr = d.getObject({name!r})\n"
                f"for prop in {mirrors!r}:\n    r.setExpression(prop, None)\n    r.removeProperty(prop)\n"
                f"for prop in {new!r}:\n    r.Parameters.removeProperty(prop)\n"
                "for o in [o for o in r.Group if 'FittingKind' in o.PropertiesList]:\n    d.removeObject(o.Name)\n"
                "r.removeProperty('FittingSignature')\nd.recompute()")
    model = cad.inspect_cabinet(doc, name)
    assert model["parameters"] == asdict(Cabinet(door_count=1, handle_type="knob"))
    assert model["fittings"] == {"count": 0, "expected": 1, "stale": True, "kinds": {}}
    cad.resize_cabinet(doc, name, Cabinet(door_count=1, handle_type="knob"))
    upgraded = cad.inspect_cabinet(doc, name)
    assert upgraded["fittings"]["stale"] is False and upgraded["fittings"]["kinds"] == {"knob": 1}
