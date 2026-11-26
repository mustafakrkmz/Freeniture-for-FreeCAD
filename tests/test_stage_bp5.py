"""Stage BP5 (the workshop's own templates) in plain Python: the template model and its strict file, making a
template again with other values, saving a design (what is collected, faces outside refused or turned into a box of
faces, the identical rebuild), the library (no silent replace, import/export round trip), boxes of faces in the scene,
the joints and the project data, the commands and the lesson."""
from dataclasses import asdict
import json

import pytest

from mobilya import api
from mobilya.domain.bound import templates as model
from mobilya.domain.bound.scene import scene_of
from mobilya.domain.bound.solver import solve
from mobilya.domain.bound.spec import Anchor, BoundPart, FaceRef, Layout, Span
from mobilya.domain.bound.templates import BOX, OwnTemplate, Parameter, Target, TemplateBox, TemplatePart
from mobilya.domain.cabinet import Cabinet
from mobilya.domain.room import preset
from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.services import own_templates as service
from mobilya.settings import Settings
from tests.api_fakes import ApiCad

CABINET = Cabinet(width=1000, height=2000, depth=600, plinth_height=0, door_count=0, shelf_count=0)


def F(obj: str, role: str, side: str) -> dict:
    return {"object": obj, "role": role, "side": side}


def partition_spec(cabinet: str = "Cabinet") -> dict:
    """A partition spread (one copy) between the cabinet's sides: always in the middle; cam locks top and bottom."""
    return {"layout": {"mode": "spread", "start": {"face": F(cabinet, "left", "+x")},
                       "end": {"face": F(cabinet, "right", "-x")}, "count": 1},
            "a": {"first": {"face": F(cabinet, "bottom", "+z")}, "second": {"face": F(cabinet, "top", "-z")}},
            "b": {"first": {"face": F(cabinet, "left", "-y")}, "second": {"face": F(cabinet, "back", "-y")}},
            "joints": {"set": "standard"}}


def shelves_spec(partition: str, number: int, cabinet: str = "Cabinet", count: int = 3) -> dict:
    """Shelves spread between the bottom and the top, from the left side to the partition, on pins."""
    return {"layout": {"mode": "spread", "start": {"face": F(cabinet, "bottom", "+z")},
                       "end": {"face": F(cabinet, "top", "-z")}, "count": count},
            "a": {"first": {"face": F(cabinet, "left", "+x")},
                  "second": {"face": F(partition, f"bound_{number}_01", "-x")}},
            "b": {"first": {"face": F(cabinet, "left", "-y"), "gap": 20}, "second": {"face": F(cabinet, "back", "-y")}},
            "joints": {"set": "standard"}}


@pytest.fixture
def session(tmp_path):
    """A cabinet with a bound partition and three bound shelves spread beside it, with their joints."""
    session = api.Session(ApiCad(), None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Atölye", "code": "AT"})
    session.execute("cabinet_create", {"spec": asdict(CABINET), "label": "Dolap 1",
                                       "placement": {"x": 0, "y": 0, "z": 0, "rotation": 0}})
    made = session.execute("bound_create", {"spec": partition_spec(), "label": "Bölme"})
    session.execute("bound_create", {"spec": shelves_spec(made["name"], 1), "label": "Raf"})
    session.cad.transactions.clear()
    return session


def saved(session, **extra) -> dict:
    args = {"name": "Bölmeli dolap", "objects": ["Cabinet"], "category": "wardrobe",
            "parameters": [{"key": "p2_count", "label": "Raf sayısı", "max": 8}], **extra}
    return session.execute("own_template_save", args)


def boards(session, name: str) -> list:
    model_ = next(m for m in session.project()["bound"] if m["name"] == name)
    return [(tuple(c["size_mm"]), tuple(c["position_mm"])) for c in model_["copies"]]


# ---------------------------------------------------------------------------------------------- the model
def test_a_saved_design_names_its_faces_by_slots_and_keeps_its_copies(session):
    captured = service.capture(session.project(), ["Cabinet"], "Bölmeli dolap",
                               parameters=[{"key": "p2_count"}])
    assert captured.ok, captured.problems
    template = captured.template
    assert template.key == "bolmeli_dolap" and template.host == "cabinet" and template.made_from == "Atölye"
    assert captured.objects == {"Cabinet": "C1", "BoundPart": "P1", "BoundPart001": "P2"}
    assert [c.slot for c in template.cabinets] == ["C1"] and template.cabinets[0].parameters["width"] == 1000
    partition, shelves = (p.spec for p in template.parts)
    assert partition.role == "bound_1" and shelves.role == "bound_2"
    assert partition.layout.start.face == FaceRef("C1", "left", "+x")
    assert shelves.a.second.face == FaceRef("P1", "bound_1_01", "-x")       # a part on a part, by slot
    assert shelves.joints.rules.key == "standard" and shelves.panel.key == "suntalam_18"   # copies kept
    assert [p.key for p in template.parameters] == ["width", "height", "depth", "p2_count"]
    assert template.parameter("width").targets == (Target("C1", "width"),)
    assert {c.key for c in captured.candidates} == {"p1_count", "p2_count"}
    assert template.preview == tr("Cabinet {size}", size=tr("{width} × {height} × {depth} mm", width="1000",
                                                              height="2000", depth="600")) + " · " + \
        tr("{count} bound parts ({boards} boards)", count=2, boards=4)
    assert template.outline["size"] == [1000, 2000] and any(b[4] == "bound" for b in template.outline["boards"])
    again = OwnTemplate.from_json(json.loads(json.dumps(template.to_json())))
    assert again == template


def test_the_template_file_is_strict_and_versioned(session):
    template = service.capture(session.project(), ["Cabinet"], "Bölmeli dolap").template
    data = model.library_data([template])
    assert data["format"] == "mobilya-own-templates" and data["version"] == 1
    assert model.read_library(json.loads(json.dumps(data))) == [template]
    with pytest.raises(ValueError, match=tr("This is not a Freeniture own template file.")):
        model.read_library({"format": "mobilya-panel-models", "templates": []})
    with pytest.raises(ValueError, match="2"):
        model.read_library({**data, "version": 2})
    with pytest.raises(ValueError):
        model.read_library({**data, "templates": [template.to_json(), template.to_json()]})     # a key twice
    item = template.to_json()
    with pytest.raises(ValueError):
        model.read_library({**data, "templates": [{**item, "colour": "red"}]})
    outside = json.loads(json.dumps(item))
    outside["parts"][0]["spec"]["layout"]["start"]["face"]["object"] = "Cabinet007"
    with pytest.raises(ValueError, match="Cabinet007"):
        OwnTemplate.from_json(outside)
    later = json.loads(json.dumps(item))
    later["parts"] = list(reversed(later["parts"]))
    with pytest.raises(ValueError):
        OwnTemplate.from_json(later)                                        # P1, P2 … in order
    wrong = json.loads(json.dumps(item))
    wrong["parameters"][0]["targets"] = [{"slot": "C1", "field": "height"}]
    with pytest.raises(ValueError, match=tr("Own template: width, height and depth are those of the main cabinet "
                                            "or of the box.")):
        OwnTemplate.from_json(wrong)
    with pytest.raises(ValueError):
        Parameter("p1_count", "count", 2.5, 1, 5, (Target("P1", "count"),))
    with pytest.raises(ValueError):
        Parameter("p1_count", "length", 2, 1, 5, (Target("P1", "count"),))     # a count is no length
    with pytest.raises(ValueError):
        Parameter("width", "length", 50, 100, 500, (Target("C1", "width"),))    # default out of range
    with pytest.raises(ValueError):
        Target("P1", "colour")
    with pytest.raises(ValueError):
        TemplateBox(20, 2000, 600)


def test_making_it_again_applies_the_values_and_refuses_what_does_not_fit(session):
    template = service.capture(session.project(), ["Cabinet"], "Bölmeli dolap",
                               parameters=[{"key": "p2_count", "max": 8}]).template
    instance = model.instantiate(template, {"width": 1400, "height": 2200, "p2_count": 4})
    spec = instance.cabinets[0][2]
    assert (spec.width, spec.height, spec.depth) == (1400, 2200, 600)
    assert dict(instance.parts)["P2"].layout.count == 4 and dict(instance.parts)["P1"].layout.count == 1
    assert model.values_of(template, {})["p2_count"] == 3
    with pytest.raises(ValueError, match=tr("{name} must be {low}–{high}{unit}.", name=tr("{part}: number of copies",
                                                                                           part="Raf"),
                                            low="1", high="8", unit="")):
        model.instantiate(template, {"p2_count": 9})
    with pytest.raises(ValueError):
        model.instantiate(template, {"p2_count": 2.5})
    with pytest.raises(ValueError, match="colour"):
        model.instantiate(template, {"colour": 1})
    with pytest.raises(ValueError):
        model.instantiate(template, {"width": 99})
    built = service.build(template, {"width": 1400, "height": 2200, "p2_count": 4}, {}, {"x": 0, "y": 0, "z": 0,
                                                                                          "rotation": 0})
    partition = built.solutions[built.names["P1"]]
    assert partition.copies[0].size == pytest.approx((18, 592, 2164))
    assert partition.copies[0].position == pytest.approx((691, 0, 18))            # still in the middle
    shelves = built.solutions[built.names["P2"]]
    assert len(shelves.copies) == 4 and shelves.copies[0].size == pytest.approx((673, 572, 18))
    gaps = [shelves.copies[0].position[2] - 18] + [b.position[2] - a.position[2] - 18
                                                    for a, b in zip(shelves.copies, shelves.copies[1:])]
    assert gaps == pytest.approx([gaps[0]] * 4)                                   # spread evenly
    assert built.plan is not None and sum(f.holes for f in built.plan.face_list(built.names["P2"])) > 0


def test_other_cabinets_keep_their_size_and_their_place_against_the_main_one():
    base = Cabinet(width=600, height=720, depth=560, plinth_height=0, door_count=0, shelf_count=0)
    wall = Cabinet(width=600, height=600, depth=320, plinth_height=0, door_count=0, shelf_count=0)
    right = model.TemplateCabinet("C3", "Yan", asdict(base), {"x": 600, "y": 0, "z": 0, "rotation": 0})
    above = model.TemplateCabinet("C2", "Üst", asdict(wall), {"x": 0, "y": 240, "z": 720, "rotation": 0})
    part = TemplatePart("P1", BoundPart(Layout("face", Anchor(FaceRef("C1", "bottom", "+z"), 300)),
                                        Span(Anchor(FaceRef("C1", "left", "+x")), Anchor(FaceRef("C1", "right", "-x"))),
                                        Span(Anchor(FaceRef("C1", "left", "-y")), Anchor(FaceRef("C1", "back", "-y")))))
    sizes = [Parameter(k, "length", v, 100, 3000, (Target("C1", k),)) for k, v in (("width", 600), ("height", 720),
                                                                                   ("depth", 560))]
    template = OwnTemplate("uc_dolap", "Üç dolap", "cabinet", (part,), tuple(sizes),
                           (model.TemplateCabinet("C1", "Ana", asdict(base)), above, right))
    instance = model.instantiate(template, {"width": 800, "height": 820})
    places = {slot: place for slot, _, _, place in instance.cabinets}
    assert places["C3"]["x"] == 800 and places["C2"]["z"] == 820 and places["C2"]["x"] == 0   # moved with its side/top
    assert instance.cabinets[1][2].width == 600                                             # its own size stays
    assert service.compose({"x": 100, "y": 0, "z": 0, "rotation": 90}, {"x": 600, "y": 0, "z": 0}) == \
        {"x": 100.0, "y": 600.0, "z": 0.0, "rotation": 90.0}
    assert service.relative({"x": 100, "y": 0, "z": 0, "rotation": 90}, {"x": 100, "y": 600, "z": 0,
                                                                          "rotation": 90})["x"] == 600


# ---------------------------------------------------------------------------------------------- saving
def test_saving_collects_the_bound_parts_and_rebuilds_them_identically(session):
    whole = service.capture(session.project(), None, "Hepsi")
    assert whole.ok and whole.objects == {"Cabinet": "C1", "BoundPart": "P1", "BoundPart001": "P2"}
    only = service.capture(session.project(), ["BoundPart001"], "Raflar")
    assert not only.ok and only.template is None
    assert tr("These faces are outside the template: {faces}{more}. {hint}", faces="", more="", hint="")[:20] in \
        only.problems[0]
    assert "Dolap 1" in only.problems[0] and not only.box_possible       # a cabinet's faces are not a box
    assert tr("Two faces looking the same way stand at different places ({face}): they cannot be one face of a "
              "box.", face="")[:30] in only.box_reason
    # a part that stands on the partition comes with it (what it stands on)
    first = service.capture(session.project(), ["Cabinet", "BoundPart001"], "Raflar")
    assert first.ok and set(first.objects) == {"Cabinet", "BoundPart", "BoundPart001"}


def test_a_refused_save_writes_nothing_and_says_why(session, tmp_path):
    with pytest.raises(FurnitureError, match="Dolap 1"):
        session.execute("own_template_save", {"name": "Raflar", "objects": ["BoundPart001"]})
    assert not (tmp_path / "data" / "own_templates.json").exists()
    assert session.cad.transactions == []
    with pytest.raises(FurnitureError):
        session.execute("own_template_save", {"name": "Raflar", "objects": ["Nope"]})
    with pytest.raises(FurnitureError, match="colour"):
        session.execute("own_template_save", {"name": "Raflar", "objects": ["Cabinet"],
                                              "parameters": [{"key": "colour"}]})
    assert not (tmp_path / "data" / "own_templates.json").exists()


def test_an_orphan_or_a_stale_part_is_not_saved(session):
    project = session.project()
    project["bound"][1]["state"] = "orphan"
    project["bound"][1]["orphans"] = ["a2: gone"]
    captured = service.capture(project, ["Cabinet"], "Raflar")
    assert not captured.ok and "Raf" in captured.problems[0]
    project = session.project()
    project["bound"][0]["stale"] = True
    assert not service.capture(project, ["Cabinet"], "Raflar").ok


def niche_project(tmp_path) -> dict:
    """A U room: a partition 600 mm in front of wall 2 between walls 1 and 3, floor to ceiling, and shelves spread
    between the partition and wall 2 (wall cleats and brackets by the workshop standard)."""
    room = preset("u", (2400, 3600, 2400), height=2600)
    cad = ApiCad()
    session = api.Session(cad, None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Niş"})
    cad.create_room(session.document, room.to_json())
    face = lambda role, side, gap=0: {"face": F("Room", role, side), "gap": gap}       # noqa: E731
    partition = session.execute("bound_create", {"spec": {
        "layout": {"mode": "face", "start": face("wall_2", "-y", 600)},
        "a": {"first": face("wall_1", "-y"), "second": face("wall_3", "-y")},
        "b": {"first": face("floor", "+z"), "second": face("ceiling", "-z")}, "joints": {"set": "standard"}},
        "label": "Bölme"})
    session.execute("bound_create", {"spec": {
        "layout": {"mode": "spread", "start": face("floor", "+z"), "end": face("ceiling", "-z"), "count": 4},
        "a": {"first": face("wall_1", "-y"), "second": face("wall_3", "-y")},
        "b": {"first": {"face": F(partition["name"], "bound_1_01", "+y")}, "second": face("wall_2", "-y")},
        "joints": {"set": "standard"}}, "label": "Raf"})
    return session.project()


def test_faces_of_the_room_become_a_box_of_faces_on_request(tmp_path):
    project = niche_project(tmp_path)
    refused = service.capture(project, None, "Niş dolabı")
    assert not refused.ok and refused.box_possible and len(refused.outside) == 10
    assert tr("Add these objects to the selection, or turn the faces into a box of faces.") in refused.problems[0]
    captured = service.capture(project, None, "Niş dolabı", outside="box", parameters=[{"key": "p2_count"}])
    assert captured.ok, captured.problems
    template = captured.template
    assert template.host == "box" and not template.cabinets
    # The box takes the first frame in which every board and joint comes out the same: the frame of wall 2 (the
    # partition's placing face). A partition 600 mm in front of the wall is no back (quality round: only a board
    # within 50 mm of the rear is), so the shelves keep their pins on it in that frame too.
    assert captured.placement["rotation"] == 270
    assert template.box.size == pytest.approx((3600, 2600, 618))         # walls 1–3, floor–ceiling, wall 2 to the front
    starts = {p.slot: p.spec.layout.start.face for p in template.parts}
    assert starts["P1"] == FaceRef(BOX, "inside", "+y") and starts["P2"] == FaceRef(BOX, "inside", "-z")
    shelves = template.part("P2").spec
    assert shelves.b.first.face.object == "P1" and shelves.bands == ("b1",)      # its banded edge kept by name
    # wall cleats and brackets had nothing to hold against a box: noted, not refused
    assert captured.notes and all(tr("{part} ▸ {face}: against the box of faces it gets no {rule}.", part="",
                                     face="", rule="")[4:20] in note for note in captured.notes)
    # made again at three sizes: the boards follow the box
    for length in (2400, 3000, 3600):
        built = service.build(template, {"width": length, "height": 2400}, {}, captured.placement)
        partition = built.solutions[built.names["P1"]]
        assert sorted(partition.copies[0].size) == pytest.approx(sorted((length, 18, 2400)))
        shelves = built.solutions[built.names["P2"]]
        assert len(shelves.copies) == 4 and sorted(shelves.copies[0].size) == pytest.approx(sorted((length, 600, 18)))


def test_a_corner_shelf_takes_the_two_walls_and_the_floor_as_its_box(tmp_path):
    room = preset("l", (3000, 3000), height=2600)
    cad = ApiCad()
    session = api.Session(cad, None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "L"})
    cad.create_room(session.document, room.to_json())
    face = lambda role, side, gap=0: {"face": F("Room", role, side), "gap": gap}       # noqa: E731
    session.execute("bound_create", {"spec": {
        "layout": {"mode": "face", "start": face("floor", "+z", 900)},
        "a": {"first": face("wall_1", "-y"), "size": 400, "sense": "out"},
        "b": {"first": face("wall_2", "-y"), "size": 500, "sense": "out"}}, "label": "Raf"})
    captured = service.capture(session.project(), None, "Köşe rafı", outside="box")
    assert captured.ok, captured.problems
    assert captured.template.box.size == pytest.approx((500, 918, 400))     # its width, height and depth
    built = service.build(captured.template, {"height": 1200}, {}, captured.placement)
    assert built.solutions[built.names["P1"]].copies[0].position[2] == pytest.approx(900)


# ---------------------------------------------------------------------------------------------- the library
def test_the_library_never_replaces_silently_and_keeps_a_backup(session, tmp_path):
    data = tmp_path / "data"
    assert saved(session)["result"] == "added"
    assert (data / "own_templates.json").is_file() and not (data / "own_templates.json.bak").exists()
    with pytest.raises(FurnitureError, match=tr("An own template '{name}' already exists; nothing was replaced.",
                                                name="Bölmeli dolap")):
        saved(session)
    assert saved(session, replace=True)["result"] == "unchanged"          # the same design: nothing written
    assert saved(session, replace=True, description="Yeni")["result"] == "replaced"
    assert (data / "own_templates.json.bak").is_file()
    copy = session.execute("own_template_duplicate", {"key": "bolmeli_dolap"})
    assert copy["key"] == "bolmeli_dolap_2" and copy["name"] == tr("{name} (copy)", name="Bölmeli dolap")
    session.execute("own_template_rename", {"key": copy["key"], "name": "İkinci", "category": "Benim"})
    with pytest.raises(FurnitureError):
        session.execute("own_template_rename", {"key": copy["key"], "name": "Bölmeli dolap"})
    listed = session.execute("own_template_list")["templates"]
    assert [(t["key"], t["name"], t["category_name"]) for t in listed] == [
        ("bolmeli_dolap", "Bölmeli dolap", tr("Wardrobe")), ("bolmeli_dolap_2", "İkinci", "Benim")]
    session.execute("own_template_delete", {"key": "bolmeli_dolap_2"})
    assert [t["key"] for t in session.execute("own_template_list")["templates"]] == ["bolmeli_dolap"]
    broken = data / "own_templates.json"
    text = broken.read_text(encoding="utf-8")
    broken.write_text("{", encoding="utf-8")
    with pytest.raises(FurnitureError):
        session.execute("own_template_list")
    with pytest.raises(FurnitureError):
        saved(session, name="Başka")                   # a broken library is never overwritten
    assert broken.read_text(encoding="utf-8") == "{"
    broken.write_text(text, encoding="utf-8")


def test_export_and_import_round_trip_identically_and_conflicts_are_asked(session, tmp_path):
    saved(session)
    first = tmp_path / "out" / "paylas.json"
    session.execute("own_template_export", {"path": str(first)})
    with pytest.raises(FurnitureError):
        session.execute("own_template_export", {"path": str(first)})          # never overwritten silently
    other = api.Session(ApiCad(), None, Settings(tmp_path / "out2", tmp_path / "data2"))
    report = other.execute("own_template_import", {"path": str(first)}, dry_run=True)
    assert report["added"] == ["bolmeli_dolap"] and not (tmp_path / "data2" / "own_templates.json").exists()
    other.execute("own_template_import", {"path": str(first)})
    second = tmp_path / "out" / "geri.json"
    other.execute("own_template_export", {"path": str(second)})
    assert second.read_bytes() == first.read_bytes()                            # the file round-trips identically
    assert other.execute("own_template_import", {"path": str(first)})["unchanged"] == ["bolmeli_dolap"]
    changed = json.loads(first.read_text(encoding="utf-8"))
    changed["templates"][0]["description"] = "Komşu atölyenin"
    path = tmp_path / "out" / "komsu.json"
    path.write_text(json.dumps(changed), encoding="utf-8")
    assert other.execute("own_template_import", {"path": str(path)})["conflicts"] == ["bolmeli_dolap"]
    copied = other.execute("own_template_import", {"path": str(path), "copies": True})
    assert copied["copied"] == [{"from": "bolmeli_dolap", "key": "bolmeli_dolap_2"}]
    names = [t["name"] for t in other.execute("own_template_list")["templates"]]
    assert names == ["Bölmeli dolap", "Bölmeli dolap (2)"]
    broken = json.loads(first.read_text(encoding="utf-8"))
    broken["templates"][0]["parts"][1]["spec"]["a"]["second"]["face"]["role"] = "bound_1_09"
    path.write_text(json.dumps(broken), encoding="utf-8")
    with pytest.raises(FurnitureError, match=tr("Own template '{name}' cannot be made: {reason}",
                                                name="Bölmeli dolap", reason="")[:12]):
        other.execute("own_template_import", {"path": str(path)})            # each one is checked to build


# ---------------------------------------------------------------------------------------------- making it again
def test_making_a_template_again_is_one_step_and_the_bound_parts_follow(session):
    saved(session)
    preview = session.execute("own_template_create", {"key": "bolmeli_dolap",
                                                      "values": {"width": 1400, "height": 2200, "p2_count": 4}},
                              dry_run=True)
    assert preview["placement"] == {"x": 1000.0, "y": 0.0, "z": 0.0, "rotation": 0.0}     # next to the run
    assert preview["unit_ids"] == {"P1": "AT-B3", "P2": "AT-B4"} and preview["first_cabinet_id"] == "AT-D2"
    assert [len(p["copies"]) for p in preview["parts"]] == [1, 4] and session.cad.transactions == []
    result = session.execute("own_template_create", {"key": "bolmeli_dolap",
                                                     "values": {"width": 1400, "height": 2200, "p2_count": 4}})
    assert session.cad.transactions == ["Create from own template"]
    assert result["cabinets"] == ["Cabinet001"] and result["bound"] == ["BoundPart002", "BoundPart003"]
    project = session.project()
    cabinet = next(c for c in project["cabinets"] if c["name"] == "Cabinet001")
    assert cabinet["label"] == "Bölmeli dolap 1" and cabinet["parameters"]["width"] == 1400
    assert boards(session, "BoundPart002") == [((18.0, 592.0, 2164.0), (691.0, 0.0, 18.0))]
    shelves = boards(session, "BoundPart003")
    assert len(shelves) == 4 and shelves[0][0] == (673.0, 572.0, 18.0)
    spec = next(m for m in project["bound"] if m["name"] == "BoundPart003")["spec"]
    assert spec["a"]["second"]["face"] == F("BoundPart002", "bound_3_01", "-x") and spec["role"] == "bound_4"
    assert all(m["state"] == "ok" for m in project["bound"])
    # the original is untouched; the old parts keep their boards
    assert boards(session, "BoundPart") == [((18.0, 592.0, 1964.0), (491.0, 0.0, 18.0))]
    with pytest.raises(FurnitureError, match="8"):
        session.execute("own_template_create", {"key": "bolmeli_dolap", "values": {"p2_count": 9}})
    with pytest.raises(FurnitureError):
        session.execute("own_template_create", {"key": "nope"})
    assert session.cad.transactions == ["Create from own template"]


def test_a_cabinet_template_goes_against_a_wall_of_the_room(session):
    saved(session)
    session.cad.create_room(session.document, preset("single", (4000,)).to_json())
    preview = session.execute("own_template_create", {"key": "bolmeli_dolap", "wall": 1, "offset": 2000},
                              dry_run=True)
    assert preview["placement"]["x"] == pytest.approx(2000) and preview["placement"]["rotation"] == 0
    exact = session.execute("own_template_create", {"key": "bolmeli_dolap", "placement": {"x": 50, "y": 900}},
                            dry_run=True)
    assert exact["placement"] == {"x": 50.0, "y": 900.0, "z": 0.0, "rotation": 0.0}


def test_without_a_project_a_new_one_is_made(tmp_path):
    first = api.Session(ApiCad(), None, Settings(tmp_path / "out", tmp_path / "data"))
    first.execute("project_new", {"label": "A"})
    first.execute("cabinet_create", {"spec": asdict(CABINET), "placement": {"x": 0, "y": 0, "z": 0, "rotation": 0}})
    made = first.execute("bound_create", {"spec": partition_spec(), "label": "Bölme"})
    first.execute("own_template_save", {"name": "Tek bölme", "objects": ["Cabinet"]})
    cad = ApiCad()
    second = api.Session(cad, None, Settings(tmp_path / "out", tmp_path / "data"))
    result = second.execute("own_template_create", {"key": "tek_bolme"})
    assert result["document"] and cad.transactions == ["Create from own template"] and made


def test_a_box_of_faces_template_made_at_three_sizes(tmp_path):
    session = api.Session(ApiCad(), None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Kutu"})
    box = session.execute("face_box_create", {"size": {"width": 900, "height": 2000, "depth": 550}})["name"]
    sides = []
    for side in ("-x", "+x"):
        sides.append(session.execute("bound_create", {"spec": {
            "layout": {"mode": "face", "start": {"face": F(box, "inside", side)}},
            "a": {"first": {"face": F(box, "inside", "-z")}, "second": {"face": F(box, "inside", "+z")}},
            "b": {"first": {"face": F(box, "inside", "-y")}, "second": {"face": F(box, "inside", "+y")}},
            "joints": {"set": "standard"}}, "label": "Yan"}))
    session.execute("bound_create", {"spec": {
        "layout": {"mode": "spread", "start": {"face": F(box, "inside", "-z")}, "end": {"face": F(box, "inside", "+z")},
                   "count": 4},
        "a": {"first": {"face": F(sides[0]["name"], "bound_1_01", "+x")},
              "second": {"face": F(sides[1]["name"], "bound_2_01", "-x")}},
        "b": {"first": {"face": F(box, "inside", "-y")}, "second": {"face": F(box, "inside", "+y")}},
        "joints": {"set": "standard"}}, "label": "Raf"})
    project = session.project()
    shelf = next(m for m in project["bound"] if m["label"] == "Raf")
    faces = {f["face"]: f for f in shelf["joints"]["faces"] if f["copy"].endswith("_01")}
    assert faces["a1"]["state"] == "made" and faces["b1"]["state"] == "free"        # the box is no board
    assert faces["b1"]["reason"] == tr("a box of faces: there is nothing to joint to.")
    saved_ = session.execute("own_template_save", {"name": "Kutu dolap", "objects": [box],
                                                   "parameters": [{"key": "p3_count"}]})
    assert saved_["template"]["host"] == "box" and saved_["objects"][box] == BOX
    session.cad.transactions.clear()
    widths = []
    for width in (600, 900, 1500):
        session.execute("own_template_create", {"key": "kutu_dolap", "values": {"width": width, "p3_count": 3}})
        project = session.project()
        made = project["bound"][-3:]
        assert [m["state"] for m in made] == ["ok"] * 3
        widths.append(made[2]["copies"][0]["size_mm"][0])
        assert len(made[2]["copies"]) == 3
    assert widths == [564.0, 864.0, 1464.0]
    assert session.cad.transactions == ["Create from own template"] * 3
    boxes = project["face_boxes"]
    assert [b["size"][0] for b in boxes] == [900, 600, 900, 1500]
    xs = [b["placement"]["x"] for b in boxes]
    assert xs == sorted(xs) and len(set(xs)) == 4                                   # beside each other


def test_the_box_of_faces_commands(tmp_path):
    session = api.Session(ApiCad(), None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Kutu"})
    with pytest.raises(FurnitureError, match=tr("A box of faces is {low}–{high} mm in each direction.", low="50",
                                                high="10000")):
        session.execute("face_box_create", {"size": {"width": 20, "height": 2000, "depth": 550}})
    box = session.execute("face_box_create", {"size": {"width": 900, "height": 2000, "depth": 550}})["name"]
    part = session.execute("bound_create", {"spec": {
        "layout": {"mode": "face", "start": {"face": F(box, "inside", "-z")}},
        "a": {"first": {"face": F(box, "inside", "-x")}, "second": {"face": F(box, "inside", "+x")}},
        "b": {"first": {"face": F(box, "inside", "-y")}, "second": {"face": F(box, "inside", "+y")}}}, "label": "Alt"})
    session.execute("face_box_update", {"name": box, "size": {"width": 1200, "height": 2000, "depth": 550}})
    assert boards(session, part["name"])[0][0] == (1200.0, 550.0, 18.0)               # the part follows the box
    assert session.execute("project_describe")["face_boxes"][0]["size"] == [1200, 2000, 550]
    faces = session.execute("bound_faces", {"object": box})["faces"]
    assert {f["side"] for f in faces} == {"-x", "+x", "-y", "+y", "-z", "+z"}
    assert faces[0]["label"].startswith(tr("Box of faces {number}", number=1))
    dry = session.execute("face_box_delete", {"name": box}, dry_run=True)
    assert dry["orphaned"] == [part["name"]]
    session.execute("face_box_delete", {"name": box})
    assert session.project()["bound"][0]["state"] == "orphan"


def test_a_box_of_faces_in_the_scene_and_its_native_expressions():
    project = {"cabinets": [], "face_boxes": [{"name": "FaceBox", "label": "Kutu", "size": [900, 2000, 550],
                                               "placement": {"x": 100, "y": 50, "z": 0, "rotation": 90}}]}
    scene = scene_of(project)
    owner = scene.owner("FaceBox")
    assert owner.kind == "box" and owner.placement == "FaceBox.Placement"
    box = scene.boxes[("FaceBox", "inside")]
    assert box.kind == "cavity" and box.high[0].expression() == "FaceBox.Length"
    assert box.high[1].expression() == "FaceBox.Width" and box.high[2].expression() == "FaceBox.Height"
    spec = BoundPart(Layout("face", Anchor(FaceRef("FaceBox", "inside", "-z"), 100)),
                     Span(Anchor(FaceRef("FaceBox", "inside", "-x")), Anchor(FaceRef("FaceBox", "inside", "+x"))),
                     Span(Anchor(FaceRef("FaceBox", "inside", "-y")), Anchor(FaceRef("FaceBox", "inside", "+y"))))
    solution = solve(scene, spec, "BoundPart")
    assert solution.ok and solution.host.placement == "FaceBox.Placement"
    assert solution.copies[0].size == pytest.approx((900, 550, 18))
    assert solution.copies[0].high[0].expression() == "FaceBox.Length"         # wider box, wider board (natively)
    assert solution.labels["start"] == f"Kutu ▸ {tr('Inside')} ▸ {tr('bottom')}"


def test_boxes_of_faces_travel_in_the_project_data(tmp_path):
    from mobilya.services.project_json import read_project, validation_errors
    session = api.Session(ApiCad(), None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Kutu", "code": "KT"})
    box = session.execute("face_box_create", {"size": {"width": 900, "height": 2000, "depth": 550}})["name"]
    session.execute("bound_create", {"spec": {
        "layout": {"mode": "face", "start": {"face": F(box, "inside", "-z")}},
        "a": {"first": {"face": F(box, "inside", "-x")}, "second": {"face": F(box, "inside", "+x")}},
        "b": {"first": {"face": F(box, "inside", "-y")}, "second": {"face": F(box, "inside", "+y")}}}, "label": "Alt"})
    target = tmp_path / "out" / "kutu.json"
    session.execute("export_json", {"path": str(target)})
    data = json.loads(target.read_text(encoding="utf-8"))
    assert not validation_errors(data)
    assert data["face_boxes"] == [{"id": "box1", "label": tr("Box of faces {number}", number=1),
                                   "size": {"width": 900, "height": 2000, "depth": 550},
                                   "placement": {"x": 0, "y": 0, "z": 0, "rotation": 0}}]
    assert data["bound_parts"][0]["spec"]["layout"]["start"]["face"]["object"] == "box1"
    imported = read_project(target)
    assert imported.boxes[0][0] == "box1" and imported.bound
    # a project without boxes of faces carries no key
    plain = api.Session(ApiCad(), None, Settings(tmp_path / "out", tmp_path / "data"))
    plain.execute("project_new", {"label": "Düz"})
    plain.execute("cabinet_create", {"spec": asdict(CABINET)})
    other = tmp_path / "out" / "duz.json"
    plain.execute("export_json", {"path": str(other)})
    assert "face_boxes" not in json.loads(other.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------------------------- the commands
def test_describe_and_list_show_the_template_and_what_it_makes(session):
    saved(session)
    listed = session.execute("own_template_list")
    row = listed["templates"][0]
    assert row["host"] == "cabinet" and row["size"] == [1000, 2000, 600] and row["bound_parts"] == 2
    assert [p["label"] for p in row["parameters"]] == [tr("Width"), tr("Height"), tr("Depth"), "Raf sayısı"]
    assert listed["categories"]["wardrobe"] == tr("Wardrobe")
    described = session.execute("own_template_describe", {"key": "bolmeli_dolap", "values": {"width": 1200}})
    assert described["made"]["cabinets"][0]["size"] == [1200, 2000, 600]
    assert [p["slot"] for p in described["made"]["parts"]] == ["P1", "P2"]
    assert described["template"]["parts"][1]["spec"]["a"]["second"]["face"]["object"] == "P1"
    with pytest.raises(FurnitureError):
        session.execute("own_template_describe", {"key": "bolmeli_dolap", "values": {"p2_count": 0}})


def test_the_save_dry_run_offers_the_named_parameters(session):
    dry = session.execute("own_template_save", {"name": "Deneme", "objects": ["Cabinet"]}, dry_run=True)
    assert [c["key"] for c in dry["candidates"]] == ["p1_count", "p2_count"]
    assert dry["candidates"][1]["label"] == tr("{part}: number of copies", part="Raf")
    assert dry["result"] == "added" and dry["template"]["host"] == "cabinet"
    assert not (session.settings.data_dir / "own_templates.json").exists()


# ---------------------------------------------------------------------------------------------- the lesson
class Context:
    def __init__(self, project=None, templates=(), panel=None):
        self._project = project or {}
        self._templates = list(templates)
        self._panel = panel or {}

    def project(self):
        return self._project

    def read(self, command, args=None):
        return {"templates": self._templates} if command == "own_template_list" else {}

    def panel(self, key, default=None):
        return self._panel.get(key, default)

    def exported(self, message):
        return False


def test_the_lesson_is_registered_and_its_checks_read_the_model():
    from mobilya.services import lessons
    from mobilya.services.lesson_own_template import has_saved_template, has_spread_shelves, made_again
    lesson = lessons.lesson("own_template")
    assert 4 <= len(lesson.steps) <= 6 and [s.key for s in lesson.steps][2] == "save"
    assert all(step.text and step.picture and step.target for step in lesson.steps)
    spread = {"spec": {"layout": {"mode": "spread", "count": 3, "start": {"face": F("Cabinet", "bottom", "+z")}}},
              "state": "ok"}
    project = {"label": "Ders: Kendi şablonun", "cabinets": [{"name": "Cabinet", "parameters": {"width": 1000}}],
               "bound_parts": [spread]}
    assert has_spread_shelves(Context(project)) and not has_spread_shelves(Context({}))
    assert not has_saved_template(Context(project, [{"made_from": "Başka", "bound_parts": 1}]))
    assert has_saved_template(Context(project, [{"made_from": "Ders: Kendi şablonun", "bound_parts": 1}]))
    assert not made_again(Context(project))
    wide = {**project, "cabinets": project["cabinets"] + [{"name": "Cabinet001", "parameters": {"width": 1400}}],
            "bound_parts": [spread, {"spec": {"layout": {"start": {"face": F("Cabinet001", "bottom", "+z")}}},
                                     "state": "ok"}]}
    assert made_again(Context(wide))
    texts = lessons.texts([lesson])
    assert all(text in __import__("mobilya.i18n", fromlist=["load_catalog"]).load_catalog("tr") for text in texts)
