"""The exploded view in a real FreeCAD: its settings are one Undo step that leaves every part as it was, they open
again with the file, and the live preview hides the cabinets while it is drawn and shows them again after."""
import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.i18n import tr
from mobilya.services.exploded import ExplodeSettings, PartMove, explode


@pytest.mark.integration
def test_exploded_settings_and_preview_leave_the_model_as_it_is(cad, tmp_path):
    import FreeCAD
    doc = cad.new_project()
    spec = Cabinet(door_count=2, drawer_count=1, drawer_height=150)
    name = cad.create_cabinet(doc, spec)["name"]
    second = cad.create_cabinet(doc, spec, "Ikinci", {"x": 1500, "y": 0, "z": 0, "rotation": 90})["name"]
    before = cad.inspect_cabinet(doc, name)
    settings = ExplodeSettings(1.2).with_part("top", PartMove("xyz", 0, 0, 500))
    cad.set_explode(doc, name, settings.to_json())
    after = cad.inspect_cabinet(doc, name)
    assert ExplodeSettings.read(after["explode"]) == settings
    assert [p["bounds_mm"] for p in after["parts"]] == [p["bounds_mm"] for p in before["parts"]]
    assert after["holes"] == before["holes"] and after["fittings"]["count"] == before["fittings"]["count"]
    assert cad.undo(doc) == tr("Exploded view settings")
    assert cad.inspect_cabinet(doc, name)["explode"] == ""
    cad.redo(doc)
    path = tmp_path / "exploded.FCStd"
    cad.save_document(doc, path)
    reopened = cad.reopen_document(doc, path)
    assert ExplodeSettings.read(cad.inspect_cabinet(reopened, name)["explode"]) == settings

    from mobilya.ui import exploded_view
    models = [cad.inspect_cabinet(reopened, n) for n in (name, second)]
    cabinets = [{"name": m["name"], "placement": m["placement"],
                 "parts": explode(Cabinet(**m["parameters"]), ExplodeSettings.read(m["explode"]), "M1-D1"),
                 "fittings": [], "holes": []} for m in models]
    from mobilya.services.exploded import exploded_holes
    cabinets[0]["holes"] = exploded_holes(Cabinet(**models[0]["parameters"]), cabinets[0]["parts"])
    assert exploded_view.show(reopened, cabinets) is True
    root = FreeCAD.getDocument(reopened).getObject(name)
    try:
        assert exploded_view.shown()
        drawn = exploded_view.info()["cabinets"]
        assert set(drawn) == {name, second} and drawn[second]["parts"] == len(spec.parts())
        assert drawn[name]["holes"] == len(cabinets[0]["holes"]) > 0
        # The turned cabinet's parts move in the project's axes: its X offsets go along Y.
        left = next(p for p in cabinets[1]["parts"] if p.role == "left")
        assert drawn[second]["world_offsets"]["left"][1] == pytest.approx(left.offset[0])
        assert not root.ViewObject.Visibility
    finally:
        exploded_view.show(reopened, None)
    assert root.ViewObject is None or root.ViewObject.Visibility


@pytest.mark.integration
def test_the_live_exploded_view_draws_a_bent_board_as_it_is(cad):
    """November 2026: a bent side, the boards cut round its arc and the lining inside it drawn as prisms."""
    from dataclasses import replace
    from mobilya.domain.presets import PRESETS_BY_KEY as P
    from mobilya.ui import exploded_view
    doc = cad.new_project()
    spec = replace(P["kitchen_wall"].cabinet(), bends=("top_left radius=150 extend=40 cover=3",))
    name = cad.create_cabinet(doc, spec)["name"]
    cabinets = [{"name": name, "placement": {}, "parts": explode(spec), "fittings": [], "holes": [], "spec": spec}]
    assert exploded_view.show(doc, cabinets) is True
    assert exploded_view.info()["cabinets"][name]["parts"] == len(spec.parts())
    exploded_view.show(doc, None)
