"""November 2026: a board's own shape: ready corners and edges, an own outline, and every output that follows it."""
from dataclasses import replace
import math

import pytest

from mobilya.domain import board_shape as B
from mobilya.domain.drilling import drilling_plan
from mobilya.domain.presets import PRESETS_BY_KEY as P
from mobilya.services.overrides import change

NOTCH = "notch corner=S1L2 length=100 width=60"


def _cabinet(**shapes):
    return change(P["kitchen_base"].cabinet(), [(role, "shape", text) for role, text in shapes.items()])


def _part(cabinet, role):
    return next(p for p in cabinet.parts() if p.role == role)


def test_the_text_reads_one_way_and_wrong_shapes_are_refused():
    assert B.normalise_text("notch  corner=l2s1 length=100 width=60; round corner=S2L1 radius=40") == \
        "round corner=S2L1 radius=40; notch corner=S1L2 length=100 width=60"
    assert B.normalise_text("outline 0,0 600,0 600,700,-1 0,700") == "outline 0,0 600,0 600,700,-1 0,700"
    for wrong in ("round corner=S1 radius=5", "arch edge=L3 rise=5", "round corner=S1L1", "drill corner=S1L1",
                  "round corner=S1L1 radius=0.1", "outline 0,0 1,1", "outline 0,0 600,0 600,700,2 0,700",
                  "arch edge=L2 rise=50; round corner=S2L2 radius=5", "outline 0,0 5,0 5,5; round corner=S1L1 radius=4"):
        with pytest.raises(ValueError):
            B.normalise_text(wrong)


def test_ready_shapes_make_their_outline_and_it_must_fit_the_board():
    rounded = B.outline("round corner=S1L1 radius=50", 600, 700)
    assert B.area(rounded) == pytest.approx(600 * 700 - 50 * 50 * (1 - math.pi / 4), rel=1e-4)
    notched = B.outline(NOTCH, 600, 700)
    assert B.area(notched) == pytest.approx(600 * 700 - 100 * 60)
    arched = B.outline("arch edge=L2 rise=50", 600, 700)
    assert max(v for _, v in B.polygon(arched)) == pytest.approx(700, abs=0.1)      # the middle stays at the top
    assert (0, 650, 0) in [(round(u), round(v), b) for u, v, b in arched]           # its ends are lower
    hollow = B.outline("hollow edge=L1 rise=30", 600, 700)
    assert B.crossings(B.polygon(hollow, math.radians(0.5)), 0, 300)[0][0] == pytest.approx(30, abs=0.1)
    clockwise = B.outline("outline 0,0 0,700 600,700 600,0", 600, 700)
    assert B.area(clockwise) == pytest.approx(420000) and B._signed_area(B.polygon(clockwise)) > 0
    for wrong in ("notch corner=S1L1 length=600 width=10", "round corner=S1L1 radius=400; round corner=S2L1 "
                  "radius=300", "outline 0,0 600,0 0,700 600,700", "outline 0,0 700,0 700,700 0,700",
                  "arch edge=L2 rise=700"):
        with pytest.raises(ValueError):
            B.outline(B.normalise_text(wrong), 600, 700)


def test_a_cabinet_board_takes_its_shape_and_a_hole_it_would_cut_away_refuses_it():
    cabinet = _cabinet(left=NOTCH + "; round corner=S2L1 radius=40")
    left = _part(cabinet, "left")
    assert left.shape and cabinet.board_shapes()["left"] == left.shape
    assert B.area(left.shape) < 552 * 802
    with pytest.raises(ValueError, match="Minifix"):
        _cabinet(left="round corner=S1L1 radius=200")
    issues = [i for i in drilling_plan(cabinet).issues if i.code == "shape_hole"]
    assert not issues
    rounded = _cabinet(left="round corner=S2L1 radius=40; round corner=S2L2 radius=40")
    smaller = replace(rounded, depth=80)                        # the corners no longer fit: kept, not applied
    assert not _part(smaller, "left").shape and ("left", "shape") in smaller.blocked_exceptions()


def test_the_cut_list_names_the_shape_and_keeps_the_rectangle():
    from mobilya.services.cutlist import _excel_rows, from_model, group_rows
    cabinet = _cabinet(left=NOTCH, right=NOTCH.replace("width=60", "width=50"))
    model = {"parameters": {f.name: getattr(cabinet, f.name) for f in cabinet.__dataclass_fields__.values()},
             "label": "Alt", "placement": {"z": 0.0},
             "parts": [{"role": p.role, "label": p.display_name, "size_mm": list(p.size), "valid": True,
                        "solid_count": 1, "material": p.material, "thickness_axis": p.thickness_axis}
                       for p in cabinet.parts()]}
    rows = {row.role: row for row in from_model(model)}
    assert rows["left"].shape.startswith("çentik 100×60") or rows["left"].shape.startswith("notch 100×60")
    assert (rows["left"].length, rows["left"].width) == (802, 552)
    assert sum(1 for row in group_rows(rows.values()) if row.shape) == 2          # two notches, two rows
    assert any(rows["left"].shape in str(values) for values in _excel_rows([rows["left"]], ","))


def test_the_router_follows_the_shape_and_refuses_a_hollow_tighter_than_its_endmill():
    from mobilya.services import gcode
    from mobilya.services.machining import MachineProfile, view_job
    cabinet = _cabinet(left=NOTCH, shelf_01="hollow edge=L1 rise=20")
    plan = drilling_plan(cabinet)
    profile = replace(MachineProfile(), contour=True)
    for role in ("left", "shelf_01"):
        part = _part(cabinet, role)
        assert role in plan.roles()
        view = next(v for v in plan.face_views(role) if v.face[0] == part.thickness_axis)
        job = view_job(view, part)
        assert job.shaped and len(job.outline) > 4
        program = gcode.generate(job, profile)
        assert not gcode.validate(job, profile, program.text).problems
    slot = _cabinet(shelf_01="outline 0,0 562,0 562,547 300,547 300,300 296,300 296,547 0,547")
    part = _part(slot, "shelf_01")
    view = next(v for v in drilling_plan(slot).face_views("shelf_01") if v.face[0] == part.thickness_axis)
    with pytest.raises(gcode.GcodeError):
        gcode.generate(view_job(view, part), profile)


def test_sections_and_views_draw_the_shape():
    from mobilya.services import sections as S
    cabinet = _cabinet(left=NOTCH)
    across = S.section(cabinet, S.Cut("A", "front", "X", 9, 1))           # through the side's thickness
    face = next(f for f in across.faces if f.role == "left")
    assert len(face.outline) == 6
    along = S.section(cabinet, S.Cut("A", "side", "Z", 50, 1))            # through the notch's height
    plain = S.section(P["kitchen_base"].cabinet(), S.Cut("A", "side", "Z", 50, 1))
    face = next(f for f in along.faces if f.role == "left")
    assert max(p[1] for p in face.outline) - min(p[1] for p in face.outline) == pytest.approx(552 - 60)
    assert len(face.voids) == len(next(f for f in plain.faces if f.role == "left").voids)
    boards = lambda view: {role for role in S.view_shapes(cabinet, view) if not role.startswith("fitting:")}
    assert boards("side") == {"left"} and not boards("front")          # the door's handle is drawn too


def test_the_part_page_offers_the_shape_in_the_cabinets_words():
    from mobilya.domain.cabinet_exceptions import describe
    from mobilya.domain.overrides import Override
    from mobilya.services.part_editor import describe as page
    cabinet = _cabinet(left=NOTCH)
    setting = next(s for s in page(cabinet, ["left"]).settings if s.key == "shape")
    assert (setting.group, setting.kind, setting.upright, setting.changed) == ("shape", "shape", True, True)
    assert dict(setting.choices)["S1"] and "100" in describe(cabinet, Override("left", "shape", NOTCH))


def test_the_commands_set_a_shape_and_take_one_drawn_in_the_sketcher(tmp_path):
    from mobilya import api
    from mobilya.settings import Settings
    from tests.api_fakes import ApiCad
    cad = ApiCad()
    session = api.Session(cad, None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Biçim"})
    name = session.execute("cabinet_create", {"preset": "kitchen_base"})["name"]
    cad.transactions.clear()
    session.execute("part_change", {"name": name, "changes": [{"role": "door_1", "key": "shape",
                                                               "value": "arch edge=S2 rise=60"}]})
    assert cad.transactions == ["Change part"]
    refused = session.run("part_change", {"name": name, "changes": [{"role": "left", "key": "shape",
                                                                     "value": "round corner=S1L1 radius=200"}]})
    assert not refused["ok"] and "Minifix" in str(refused["error"])
    assert session.execute("part_shape_sketch", {"name": name, "role": "left"})["sketch"]
    drawn = "outline 0,0 802,0 802,552 100,552 100,492 0,492"
    cad.documents[session.document]["sketches"][(name, "left")] = drawn          # what the user drew
    result = session.execute("part_shape_take", {"name": name, "role": "left"})
    assert result["shape"] == drawn and result["corners"] == 6 and cad.transactions[-1] == "Part shape"
    assert not session.run("part_shape_take", {"name": name, "role": "left"})["ok"]     # the sketch is gone
    assert not session.run("part_shape_sketch", {"name": name, "role": "nothing"})["ok"]
