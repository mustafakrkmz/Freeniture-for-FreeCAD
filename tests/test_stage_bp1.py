"""Stage BP1 (bound parts) in plain Python: the specification and its refusals, the solver (host frames, every
placing mode, orphans, cycles, faces at an angle, nearest faces), the native expressions FreeCAD follows, panel
models, the outputs (cut list, banding, CNC outline, JSON round trip, cost and quote) and the commands."""
from dataclasses import asdict, replace
import json

import pytest

from mobilya import api
from mobilya.domain.bound import panel_models
from mobilya.domain.bound.geometry import Frame, Lin
from mobilya.domain.bound.scene import candidate_faces, scene_of
from mobilya.domain.bound.solver import ERROR, OK, ORPHAN, Input, Memory, nearest_faces, order, solve, solve_all
from mobilya.domain.bound.spec import Anchor, BoundPart, FaceRef, Layout, Span, from_native, native_values
from mobilya.domain.cabinet import Cabinet
from mobilya.domain.room import preset
from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.settings import Settings
from tests.api_fakes import ApiCad
from tests.kitchen_fakes import _model

CABINET = Cabinet(width=800, height=720, depth=560, plinth_height=0, door_count=0, shelf_count=2)


def F(role: str, side: str, obj: str = "Cabinet") -> FaceRef:
    return FaceRef(obj, role, side)


def shelf(gap: float = 300.0, layout: Layout | None = None, **values) -> BoundPart:
    return BoundPart(layout or Layout("face", Anchor(F("bottom", "+z"), gap)),
                     Span(Anchor(F("left", "+x")), Anchor(F("right", "-x"))),
                     Span(Anchor(F("left", "-y"), 20), Anchor(F("back", "-y"))), **values)


def project(placement: dict | None = None, cabinet: Cabinet = CABINET, **extra) -> dict:
    return {"cabinets": [_model("Cabinet", cabinet, "Dolap 1", placement or {})], **extra}


# ---------------------------------------------------------------------------------------------- specification
def test_the_specification_refuses_what_cannot_be_a_board():
    good = shelf()
    assert good.role == "bound_1" and good.count == 1 and good.reference_face == "t2"
    with pytest.raises(ValueError, match=tr("The board thickness must be {low}–{high} mm.", low="3", high="80")):
        replace(good, thickness=120)
    with pytest.raises(ValueError, match=tr("A fixed size must be more than 0 mm.")):
        Span(Anchor(F("left", "+x")), None, 0)
    with pytest.raises(ValueError):
        Span(Anchor(F("left", "+x")), Anchor(F("left", "+x")))            # one face twice
    with pytest.raises(ValueError, match=tr("Spreading and centring need a start and an end face.")):
        Layout("spread", Anchor(F("bottom", "+z")), count=3)
    with pytest.raises(ValueError):
        Layout("step", Anchor(F("bottom", "+z")), count=2, step=0)
    with pytest.raises(ValueError):
        Layout("spread", Anchor(F("bottom", "+z")), Anchor(F("top", "-z")), count=0)
    assert Layout("face", Anchor(F("bottom", "+z")), count=5).count == 1
    with pytest.raises(ValueError):
        Layout("distances", Anchor(F("bottom", "+z")), distances=())
    with pytest.raises(ValueError):
        FaceRef("Cabinet", "left", "x")
    with pytest.raises(ValueError, match=tr("A face can be used only once by one bound part.")):
        BoundPart(Layout("face", Anchor(F("left", "+x"))), Span(Anchor(F("left", "+x")), Anchor(F("right", "-x"))),
                  good.b)
    with pytest.raises(ValueError):
        replace(good, role="shelf_1")
    assert Layout("distances", Anchor(F("bottom", "+z")), distances=(0, 320)).count == 2


def test_native_lines_and_json_give_back_the_same_part():
    spec = shelf(layout=Layout("step", Anchor(F("bottom", "+z"), 10), Anchor(F("top", "-z"), 5), "centre", 2, 320),
                 role="bound_4", label="Raflar", bands=("b1", "a2"), grain="a", reference="t1")
    values = native_values(spec)
    assert values["References"][0] == "start=Cabinet/bottom/+z" and values["Bands"] == "a2;b1"
    assert from_native(values, "Raflar") == spec
    assert BoundPart.from_json(json.loads(json.dumps(spec.to_json()))) == spec
    plane = FaceRef(point=(0, 0, 300), normal=(0, 0, 2))
    assert plane.normal == (0.0, 0.0, 1.0) and FaceRef.parse(plane.text()) == plane
    with pytest.raises(ValueError, match="bound_1_01|start"):
        from_native({**values, "References": values["References"][1:]})


# ---------------------------------------------------------------------------------------------- solving
def test_a_shelf_between_the_sides_and_its_native_expressions():
    scene = scene_of(project())
    solution = solve(scene, shelf(), "BoundPart", params="BoundPartParameters")
    assert solution.state == OK and solution.axes == {"t": 2, "a": 0, "b": 1}
    copy = solution.copies[0]
    assert copy.size == (764.0, 532.0, 18.0) and copy.position == (18.0, 20.0, 318.0)
    assert copy.low[0].expression() == ("Cabinet_Cabinet_Left.Placement.Base.x + Cabinet_Cabinet_Left.Length + "
                                        "BoundPartParameters.GapA1")
    assert (copy.high[2] - copy.low[2]).expression() == "BoundPartParameters.Thickness"
    # What FreeCAD computes after the cabinet is made 200 mm wider natively (its right side moves) is what the
    # solver gives for the wider cabinet: the expressions follow the faces.
    wider = solve(scene_of(project(cabinet=replace(CABINET, width=1000))), shelf(), "BoundPart")
    values = {path: 0.0 for lin in copy.low + copy.high for path in lin.paths()}
    for part in project()["cabinets"][0]["parts"]:
        for axis, value in zip("xyz", part["position_mm"]):
            values[f"{part['name']}.Placement.Base.{axis}"] = value + (200 if part["role"] == "right" and axis == "x"
                                                                       else 0)
        for prop, value in zip(("Length", "Width", "Height"), part["size_mm"]):
            values[f"{part['name']}.{prop}"] = value
    values.update({"BoundPartParameters.GapA1": 0, "BoundPartParameters.GapA2": 0, "BoundPartParameters.GapB1": 20,
                   "BoundPartParameters.GapB2": 0, "BoundPartParameters.StartGap": 300,
                   "BoundPartParameters.Thickness": 18})
    native = [(hi - lo).evaluate(values) for lo, hi in zip(copy.low, copy.high)]
    assert native == list(wider.copies[0].size)


def test_every_placing_mode():
    scene = scene_of(project())
    inner = 720 - 36
    spread = solve(scene, shelf(layout=Layout("spread", Anchor(F("bottom", "+z")), Anchor(F("top", "-z")), count=4)))
    gap = (inner - 4 * 18) / 5
    assert [c.position[2] for c in spread.copies] == pytest.approx([18 + gap * (k + 1) + 18 * k for k in range(4)])
    step = solve(scene, shelf(layout=Layout("step", Anchor(F("bottom", "+z")), count=3, step=200)))
    assert [c.position[2] for c in step.copies] == [18, 218, 418]
    centred = solve(scene, shelf(layout=Layout("step_centred", Anchor(F("bottom", "+z")), Anchor(F("top", "-z")),
                                               count=2, step=320)))
    margin = (inner - 338) / 2
    assert [c.position[2] for c in centred.copies] == pytest.approx([18 + margin, 18 + margin + 320])
    distances = solve(scene, shelf(layout=Layout("distances", Anchor(F("bottom", "+z"), 100), distances=(0, 250))))
    assert [c.position[2] for c in distances.copies] == [118, 368]
    for align, z in (("above", 318), ("centre", 309), ("below", 300)):
        assert solve(scene, shelf(layout=Layout("face", Anchor(F("bottom", "+z"), 300), align=align))
                     ).copies[0].position[2] == z
    # Under the top, looking down: "above" is the side the face looks to (downwards).
    under = solve(scene, shelf(layout=Layout("face", Anchor(F("top", "-z"), 100))))
    assert under.copies[0].position[2] == 702 - 100 - 18
    # A fixed size from the front edge into the cabinet.
    fixed = BoundPart(Layout("face", Anchor(F("bottom", "+z"), 300)), shelf().a,
                      Span(Anchor(F("left", "-y"), 30), None, 250, "in"))
    assert solve(scene, fixed).copies[0].position[1] == 30 and solve(scene, fixed).copies[0].size[1] == 250
    assert solve(scene, replace(fixed, b=replace(fixed.b, sense="out"))).copies[0].position[1] == -280


def test_refusals_overlaps_room_and_angles():
    scene = scene_of(project())
    cases = [
        (shelf(layout=Layout("step", Anchor(F("bottom", "+z")), Anchor(F("top", "-z")), count=3, step=340)),
         "do not fit"),
        (shelf(layout=Layout("step", Anchor(F("bottom", "+z")), count=2, step=10)), "overlap"),
        (shelf(layout=Layout("distances", Anchor(F("bottom", "+z")), distances=(0, 10))), "overlap"),
        (shelf(layout=Layout("spread", Anchor(F("bottom", "+z")), Anchor(F("top", "-z")), count=40)), "fit"),
        (BoundPart(Layout("face", Anchor(F("bottom", "+z"))), shelf().a,
                   Span(Anchor(F("left", "-x")), Anchor(F("back", "-y")))), "parallel"),
        (BoundPart(Layout("face", Anchor(F("bottom", "+z"))), shelf().a,
                   Span(Anchor(F("shelf_01", "+z")), Anchor(F("top", "-z")))), "across"),
        (replace(shelf(), a=Span(Anchor(F("left", "+x"), 500), Anchor(F("right", "-x"), 300))), "no room"),
    ]
    english = {}
    from mobilya import i18n
    i18n.set_language("en")
    try:
        for spec, words in cases:
            solution = solve(scene, spec)
            assert solution.state == ERROR and solution.copies == []
            assert words in solution.problems[0], (words, solution.problems)
            english[words] = solution.problems[0]
    finally:
        i18n.set_language("tr")
    # A wall at 30° to the cabinet: refused in stage BP1; since stage BP4 the shelf follows the wall (its back edge
    # at the wall's angle: a trapezoid, see tests/test_stage_bp4.py).
    room = preset("single", (3000,))
    turned = scene_of(project({"x": 500, "y": -800, "z": 0, "rotation": 30}, room={"name": "Room", "spec":
                                                                                    room.to_json()}))
    spec = BoundPart(Layout("face", Anchor(F("bottom", "+z"))), shelf().a,
                     Span(Anchor(F("left", "-y")), Anchor(FaceRef("Room", "wall_1", "-y"))))
    solution = solve(turned, spec)
    assert solution.state == OK and solution.copies[0].shaped
    assert solution.labels["b2"] == f"{tr('Room')} ▸ {tr('Wall {number}', number=1)} ▸ {tr('inner face')}"
    # A bound part reaching into another part is built, with a warning.
    crossing = solve(scene, shelf(gap=216))            # 234 is shelf_01's underside: 18 + 216 + 18 = 252 > 234
    assert crossing.state == OK and crossing.warnings


def test_a_partition_between_walls_floor_and_ceiling_follows_the_room():
    def partition(lengths):
        room = preset("u", lengths, height=2600)
        scene = scene_of({"cabinets": [], "room": {"name": "Room", "spec": room.to_json()}})
        spec = BoundPart(Layout("face", Anchor(FaceRef("Room", "wall_2", "-y"), 600)),
                         Span(Anchor(FaceRef("Room", "wall_1", "-y")), Anchor(FaceRef("Room", "wall_3", "-y"))),
                         Span(Anchor(FaceRef("Room", "floor", "+z")), Anchor(FaceRef("Room", "ceiling", "-z"))))
        return solve(scene, spec, "BoundPart")
    first = partition((2400, 3600, 2400))
    assert first.state == OK and first.host.frame.angle == 270
    assert sorted(first.copies[0].size) == [18, 2600, 3600]
    assert partition((2400, 3000, 2400)).copies[0].size[0] == 3000
    corner = first.host.frame.world(first.copies[0].position)
    assert corner[0] == pytest.approx(2400 - 600 - 18)
    labels = first.labels
    assert labels["a1"].endswith(tr("inner face")) and labels["b2"] == f"{tr('Room')} ▸ {tr('Ceiling')}"


def test_a_turned_cabinet_hosts_the_board_in_its_frame():
    scene = scene_of(project({"x": 500, "y": 200, "z": 100, "rotation": 90}))
    solution = solve(scene, shelf(), "BoundPart")
    assert solution.host.placement == "Cabinet.Placement" and solution.host.frame.angle == 90
    assert solution.copies[0].position == (18.0, 20.0, 318.0)
    low = solution.host.frame.world(solution.copies[0].position)
    assert low == pytest.approx((500 - 20, 200 + 18, 100 + 318))


def test_orphans_keep_their_place_and_reattach():
    spec = shelf(layout=Layout("face", Anchor(F("shelf_02", "+z"), 100)))
    solution = solve(scene_of(project()), spec, "BoundPart")
    assert solution.state == OK
    memory = solution.memory
    gone = replace(CABINET, overrides=({"role": "shelf_02", "key": "deleted", "value": True},))
    orphan = solve(scene_of(project(cabinet=gone)), spec, "BoundPart", memory)
    assert orphan.state == ORPHAN and orphan.copies[0].position == solution.copies[0].position
    assert orphan.orphans[0][0] == "start" and "shelf_02" in orphan.orphans[0][1]
    assert not orphan.copies[0].low[2].is_native        # the last place is a constant
    # Still bound to the sides: a wider cabinet makes the orphan wider.
    wider = solve(scene_of(project(cabinet=replace(gone, width=900))), spec, "BoundPart", orphan.memory)
    assert wider.state == ORPHAN and wider.copies[0].size[0] == 864
    back = solve(scene_of(project()), spec, "BoundPart", orphan.memory)
    assert back.state == OK and not back.orphans
    # A new or changed part must find every face.
    assert solve(scene_of(project(cabinet=gone)), spec, "BoundPart", memory, new=True).state == ERROR
    assert solve(scene_of(project(cabinet=gone)), spec, "BoundPart", Memory()).state == ERROR


def test_chains_in_order_and_cycles_refused():
    first = shelf(gap=200, role="bound_1", label="Alt")
    second = shelf(layout=Layout("face", Anchor(FaceRef("BoundPart", "bound_1_01", "+z"), 150)), role="bound_2",
                   label="Üst")
    results, ordered = solve_all(scene_of(project()), [Input("BoundPart001", second), Input("BoundPart", first)])
    assert ordered == ["BoundPart", "BoundPart001"]
    assert results["BoundPart001"].copies[0].position[2] == 18 + 200 + 18 + 150
    cyclic = replace(first, layout=Layout("face", Anchor(FaceRef("BoundPart001", "bound_2_01", "+z"), 10)))
    results, ordered = solve_all(scene_of(project()), [Input("BoundPart001", second), Input("BoundPart", cyclic)])
    assert ordered == [] and all(r.state == ERROR for r in results.values())
    assert "Alt" in results["BoundPart"].problems[0]
    assert order({"A": replace(first, layout=Layout("face", Anchor(FaceRef("A", "bound_1_01", "+z"))))})[1] == ["A"]


def test_the_nearest_faces_around_a_point():
    frame = Frame(1000, 0, 0, 30)
    scene = scene_of(project({"x": 1000, "y": 0, "z": 0, "rotation": 30}))
    found = nearest_faces(scene, frame.world((300, 280, 400)), frame)
    assert {k: v.ref.role for k, v in found.items()} == {"+x": "right", "-x": "left", "+y": "back",
                                                         "+z": "shelf_02", "-z": "shelf_01"}
    assert found["-x"].distance == pytest.approx(282) and found["+z"].distance == pytest.approx(68)
    rows = candidate_faces(scene, ["Cabinet"])
    assert {"object", "role", "side", "label", "ref"} <= set(rows[0]) and len(rows) == 6 * len(CABINET.parts())


# ---------------------------------------------------------------------------------------------- the board
def test_edges_bands_and_grain_on_the_board():
    solution = solve(scene_of(project()), shelf(), "BoundPart")
    board = solution.board()
    assert (board.length, board.width, board.thickness) == (764, 532, 18)
    assert board.edges() == {"L1": "b1", "L2": "b2", "W1": "a1", "W2": "a2"}       # L1 the front edge
    assert board.bands() == ("b1",) and board.band_counts() == (1, 0)
    own = solve(scene_of(project()), shelf(bands=("a1", "a2", "b1"), grain="b"), "BoundPart").board()
    assert own.band_counts() == (1, 2) and own.grain() == "width"
    grained = replace(panel_models.DEFAULT_MODEL, grain="length", edges=(True, True, True, True))
    four = solve(scene_of(project()), shelf(panel=grained), "BoundPart").board()
    assert four.grain() == "length" and four.band_counts() == (2, 2)


def test_panel_models_from_the_catalogue_and_the_workshop(tmp_path):
    from mobilya.services import bound as service
    from mobilya.services.materials import load_catalog
    from tests.helpers import ROOT_CATALOG
    catalog = load_catalog(ROOT_CATALOG)
    models = service.library(catalog, tmp_path)
    keys = {m.key for m in models}
    assert {"suntalam_18", "mdf_18", "suntalam_ahsap_desen_18"} <= keys
    assert not any("tezgah" in key for key in keys)                    # worktops are the kitchen's
    assert panel_models.find(models, "suntalam_ahsap_desen_18").grain == "length"
    assert panel_models.find(models, "mdf_8").edges == (False, False, False, False)
    own = panel_models.PanelModel("mese_18", "Meşe 18", "MDF Lam", 18, 2.0, (True, True, False, False))
    assert service.save_model(tmp_path, own) == "added"
    assert service.save_model(tmp_path, own) == "unchanged"
    with pytest.raises(FurnitureError):
        service.save_model(tmp_path, replace(own, band=1.0))
    assert service.save_model(tmp_path, replace(own, band=1.0), replace_existing=True) == "replaced"
    assert panel_models.find(service.library(catalog, tmp_path), "mese_18").band == 1.0
    with pytest.raises(FurnitureError):
        service.delete_model(tmp_path, "suntalam_18")
    path = tmp_path / "models.json"
    service.write_models(path, [replace(own, band=0.5), replace(own, key="ceviz_18", name="Ceviz 18")])
    with pytest.raises(FurnitureError):
        service.write_models(path, [own])                               # never overwritten
    result = service.import_models(tmp_path, path)
    assert result.added == ("ceviz_18",) and result.conflicts == ("mese_18",)
    assert panel_models.find(service.own_models(tmp_path), "mese_18").band == 1.0
    service.delete_model(tmp_path, "ceviz_18")
    assert [m.key for m in service.own_models(tmp_path)] == ["mese_18"]
    with pytest.raises(ValueError):
        panel_models.read_library({"format": panel_models.FORMAT, "models": [own.to_json(), own.to_json()]})


# ---------------------------------------------------------------------------------------------- outputs
@pytest.fixture
def session(tmp_path):
    session = api.Session(ApiCad(), None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Bağlı", "code": "BP"})
    session.execute("cabinet_create", {"spec": asdict(CABINET), "label": "Dolap 1",
                                       "placement": {"x": 0, "y": 0, "z": 0, "rotation": 0}})
    return session


def _create(session, spec: BoundPart, label: str) -> str:
    return session.execute("bound_create", {"spec": {k: v for k, v in spec.to_json().items() if k != "panel"},
                                            "label": label})["name"]


def test_bound_boards_in_the_cut_list_banding_cost_quote_and_labels(session, tmp_path):
    from mobilya.services.labels import cabinet_labels
    from mobilya.services.labour import project_work, quote_items
    from mobilya.services.project import analyze
    _create(session, shelf(layout=Layout("spread", Anchor(F("bottom", "+z")), Anchor(F("top", "-z")), count=3)),
            "Raflar")
    bound = session.project()["bound"]
    analysis = analyze(session.cabinets(), session.catalog, None, "BP", bound)
    rows = [r for r in analysis.rows if r.group == "bound"]
    assert [r.part_id for r in rows] == ["BP-B1-01", "BP-B1-02", "BP-B1-03"]
    assert {(r.part_name, r.length, r.width, r.thickness, r.band_length, r.cut_width) for r in rows} == {
        (f"Raflar ({k})", 764, 532, 18, 1, 531.2) for k in (1, 2, 3)}
    assert sum(r.quantity for r in analysis.rows) == len(CABINET.parts()) + 3
    assert any("BP-B1-02" in p.key for layout in analysis.nesting.layouts for p in layout.placements)
    items, material, _ = quote_items(analysis, session.catalog)
    assert [key for key, *_ in items] == ["BP-D1", "BP-B1"]
    assert sum(value for *_, value in items) == pytest.approx(material)
    assert any(w.item == "BP-B1" and w.operation == "cutting" for w in project_work(analysis))
    labels = cabinet_labels(analysis.rows, "Bağlı")
    assert "BP-B1-03" in {label.part_id for label in labels}
    # Without bound parts the analysis is exactly as before.
    plain = analyze(session.cabinets(), session.catalog, None, "BP")
    assert [r for r in plain.rows] == [r for r in analysis.rows if r.group != "bound"]


def test_the_cnc_outline_of_a_bound_board_passes_its_checks(session):
    from mobilya.services.bound import face_jobs
    from mobilya.services.gcode import generate, validate
    from mobilya.services.machining import DEFAULT_PROFILE
    _create(session, shelf(bands=("b1", "a1")), "Raf")
    job = face_jobs(session.project()["bound"], "BP")[0]
    assert job.stem.startswith("BP-B1-01__") and (job.width, job.height, job.thickness) == (764, 532, 18)
    assert sorted(job.band) == [0.0, 0.0, 0.8, 0.8]
    for dialect in ("grbl", "linuxcnc", "fanuc"):
        profile = replace(DEFAULT_PROFILE, contour=True, dialect=dialect)
        program = generate(job, profile)
        check = validate(job, profile, program.text)
        assert check.ok, (dialect, check.problems)


def test_the_project_json_carries_the_bound_parts_by_unit(session, tmp_path):
    from mobilya.services.project_json import read_project, validation_errors
    name = _create(session, shelf(), "Raf")
    chain = shelf(layout=Layout("face", Anchor(FaceRef(name, "bound_1_01", "+z"), 100)))
    _create(session, chain, "Üst")
    session.execute("export_json", {"path": str(tmp_path / "p.json")})
    data = json.loads((tmp_path / "p.json").read_text(encoding="utf-8"))
    assert not validation_errors(data)
    second = data["bound_parts"][1]
    assert second["id"] == "BP-B2" and second["spec"]["layout"]["start"]["face"]["object"] == "B1"
    assert second["parts"][0]["id"] == "BP-B2-01" and second["parts"][0]["edges"]["L1"] == 0.8
    imported = read_project(tmp_path / "p.json")
    assert [(label, number) for label, number, _ in imported.bound] == [("Raf", 1), ("Üst", 2)]
    rebuilt = imported.bound[1][2].with_faces({"D1": "Cabinet", "B1": "BoundPart"})
    assert rebuilt.layout.start.face.object == "BoundPart"


def test_the_bound_part_commands(session, tmp_path):
    cad = session.cad
    spec = {k: v for k, v in shelf().to_json().items() if k not in ("panel", "role", "label")}
    preview = session.execute("bound_create", {"spec": spec}, dry_run=True)
    assert preview["state"] == "ok" and preview["unit_id"] == "BP-B1" and preview["copies"][0]["id"] == "BP-B1-01"
    assert preview["board"]["length"] == 764 and cad.transactions[-1] != "Create bound part"
    before = len(cad.transactions)
    name = session.execute("bound_create", {"spec": spec, "label": "Raf"})["name"]
    assert cad.transactions[before:] == ["Create bound part"]
    described = session.execute("bound_describe", {"name": name})
    assert described["unit_id"] == "BP-B1" and described["state"] == "ok"
    assert described["faces"]["a1"] == f"Dolap 1 ▸ {tr('Left side')} ▸ {tr('inner face')}"
    # Only what is given changes; the thickness follows a new panel model unless it is given.
    session.execute("bound_update", {"name": name, "spec": {"panel": "mdf_8"}})
    assert session.execute("bound_describe", {"name": name})["copies"][0]["size"][2] == 8
    assert session.execute("bound_update", {"name": name, "spec": {"panel": "mdf_8"}})["changed"] is False
    with pytest.raises(api.ApiError) as refused:
        session.execute("bound_update", {"name": name, "spec": {"thickness": 200}})
    assert refused.value.code in ("refused", "invalid_arguments")
    faces = session.execute("bound_faces", {"object": "Cabinet"})
    assert len(faces["faces"]) == 6 * len(CABINET.parts())
    near = session.execute("bound_nearest", {"point": [300, 280, 400], "frame": "Cabinet"})
    assert near["faces"]["-x"]["ref"] == {"object": "Cabinet", "role": "left", "side": "+x"}
    assert session.execute("bound_delete", {"name": name}, dry_run=True)["orphaned"] == []
    session.execute("bound_delete", {"name": name})
    assert cad.transactions[-1] == "Delete bound part" and session.project()["bound"] == []
    models = session.execute("panel_model_list")
    assert models["default"] == "suntalam_18" and any(m["key"] == "mdf_18" for m in models["models"])
    own = {"key": "mese_18", "name": "Meşe 18", "material": "MDF Lam", "thickness": 18}
    assert session.execute("panel_model_save", {"model": own, "default": True})["result"] == "added"
    assert session.execute("panel_model_list")["default"] == "mese_18"
    exported = session.execute("panel_model_export", {"path": str(tmp_path / "m.json")})
    assert exported["models"] == 1
    assert session.execute("panel_model_import", {"path": str(tmp_path / "m.json")}, dry_run=True)["unchanged"] == \
        ["mese_18"]
    session.execute("panel_model_delete", {"key": "mese_18"})
    with pytest.raises(api.ApiError):
        session.execute("panel_model_delete", {"key": "suntalam_18"})


def test_lin_expressions_are_what_freecad_reads():
    value = Lin.native("Left.Placement.Base.x", 0) + Lin.native("Left.Length", 18) - Lin.constant(2.5)
    assert value.expression() == "Left.Placement.Base.x + Left.Length - 2.5 mm" and value.value == 15.5
    assert Lin.native("A.B", 4).scale(0.5).expression() == "0.5 * A.B"
    assert (Lin.native("A.B", 4) - Lin.native("A.B", 4)).expression() is None
    assert Lin.constant(3).expression() is None
    assert Lin.native("A.B", 1).scale(-1).expression() == "-A.B"
