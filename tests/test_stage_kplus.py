"""Stage K+: islands and peninsulas, worktops at any angle, worktop ends, decor end panels, corner wall units,
hoods from their datasheet, service points (domain and services, no FreeCAD)."""
from dataclasses import asdict, replace
import math

import pytest

from mobilya.domain.appliances import DEFAULT_APPLIANCES, DEFAULTS_BY_KEY, ApplianceType
from mobilya.domain.cabinet import Cabinet, from_native
from mobilya.domain.drilling import drilling_plan, duct_boards
from mobilya.domain.hardware import drilling_notes, hardware
from mobilya.domain import kitchen
from mobilya.domain.layout import WorktopPiece, worktop_ends, worktop_joints, worktop_pieces
from mobilya.domain.production import part_code
from mobilya.domain.room import new_opening, preset
from mobilya.services import gcode
from mobilya.services.cutlist import worktop_rows
from mobilya.services.drilling_export import job_dxf
from mobilya.services.kitchen import (
    TEMPLATES, RunStyle, findings, free_run_units, island_units, kitchen_template, peninsula_units, placement_for,
    run_widths, unit_for,
)
from mobilya.services.machining import DEFAULT_PROFILE, with_overrides, worktop_jobs
from mobilya.services.materials import load_catalog
from mobilya.services.project import analyze, worktop_model, worktop_notes
from mobilya.services.project_json import export_data, validation_errors
from tests.helpers import ROOT_CATALOG
from tests.test_cabinet_features import inside_envelope, overlapping

STYLE = RunStyle()
TYPES = {a.key: a for a in DEFAULT_APPLIANCES}


def model(spec: Cabinet, placement: dict, name: str, label: str = "") -> dict:
    return {"name": name, "label": label or name, "parameters": asdict(spec), "placement": placement}


def run_on(room, walls, elevation=0.0, models=None, make=None):
    """Units placed one after the other on the given walls ({wall: [width, …]})."""
    models = [] if models is None else models
    for wall, widths in walls.items():
        for width in widths:
            spec = make(width) if make else STYLE.base(width=width, door_count=1, shelf_count=1)
            placement = placement_for(room, models, spec, elevation, wall)
            models.append(model(spec, placement, f"U{len(models)}", f"Dolap {len(models) + 1}"))
    return models


def with_parts(models):
    """Models as inspect_cabinet reports them, with their parts (for the cut list and the analysis)."""
    return [{**m, "parts": [{"valid": True, "solid_count": 1, "thickness_axis": p.thickness_axis,
                             "size_mm": list(p.size), "label": p.name, "role": p.role, "material": p.material}
                            for p in Cabinet(**m["parameters"]).parts()]} for m in models]


def codes(room, models):
    return sorted(f.code for f in findings(room, models))


# --- decor end panels and worktop overhangs ------------------------------------------------------
def test_decor_end_panels_are_cut_list_parts_flush_with_the_doors():
    spec = STYLE.base(width=600, door_count=1, shelf_count=1, end_panel_left=True, end_panel_right=True,
                      end_panel_back=True, worktop_back_overhang=300)
    parts = {p.role: p for p in spec.parts()}
    left, right, back = parts["end_panel_left"], parts["end_panel_right"], parts["end_panel_back"]
    assert left.position == (-18, -18, 0) and left.size == (18, 578, 820)          # floor to top, flush with doors
    assert right.position[0] == 600 and back.position == (-18, 560, 0) and back.size == (636, 18, 820)
    assert {p.group for p in (left, right, back)} == {"end_panel"} and left.material == spec.front_material
    assert left.band_counts == (2, 2) and left.grain_direction == "length"
    assert [part_code(r) for r in ("end_panel_left", "end_panel_right", "end_panel_back")] == ["89", "90", "91"]
    assert overlapping(spec.parts()) == []
    inside_envelope(spec)
    assert (spec.outer_left, spec.outer_right, spec.outer_back) == (18, 18, 578)
    # The worktop covers the panels and reaches 300 mm beyond the back; a cut-out stays centred over the cabinet.
    from mobilya.domain.layout import worktop_outline
    assert worktop_outline(spec) == [(-18, 618, -38, 878, "X")]
    sink = replace(spec, cutout="sink", cutout_width=560, cutout_depth=460)
    assert sink.cutout_outline()[2:] == pytest.approx((-38 + (598 - 460) / 2, -38 + (598 - 460) / 2 + 460))


@pytest.mark.parametrize("connector", ["minifix", "confirmat", "dowel", "pocket"])
def test_decor_panels_are_screwed_from_inside_clear_of_every_hole(connector):
    for values in (dict(door_count=1, shelf_count=1), dict(drawer_count=3, shelf_count=0),
                   dict(door_count=2, shelf_count=2, width=900, partition_count=1)):
        spec = STYLE.base(**{"width": 600, **values}, connector=connector, end_panel_left=True,
                          end_panel_right=True, end_panel_back=True)
        plan = drilling_plan(spec)
        assert plan.issues == []
        screws = [h for h in plan.holes if h.purpose == "end_panel_screw"]
        pilots = [h for h in plan.holes if h.purpose == "end_panel_pilot"]
        assert len(screws) == len(pilots) >= 8 and all(h.through for h in screws)
        assert all(h.depth == 15 for h in pilots)                     # 18 mm panel: 3 mm left behind the pilot
        assert len([h for h in plan.holes if h.purpose == "back_panel_screw"]) >= 4
        items = {i.key: i.quantity for i in hardware(spec)}
        assert items["end_panel_screw_4x30"] == len(screws) and items["back_panel_screw_4x20"] >= 4
    notes = " ".join(drilling_notes(spec))
    assert "Dekor paneller" in notes


def test_decor_panels_refuse_what_cannot_be_built():
    with pytest.raises(ValueError, match="dolgu"):
        STYLE.base(width=600, filler_left=50, end_panel_left=True)
    with pytest.raises(ValueError, match="arkalığı vidalı"):
        STYLE.base(width=600, back_type="groove", end_panel_back=True)
    with pytest.raises(ValueError):
        STYLE.base(width=600, worktop_back_overhang=700)
    with pytest.raises(ValueError, match="L köşe"):
        STYLE.base(width=900, corner_width=900, corner_type="l_shape", door_count=2, end_panel_left=True)
    # One way to write a unit: a slot has no panels, overhangs need a worktop (and an end panel).
    slot = unit_for(TYPES["dishwasher_60_integrated"], STYLE).spec
    assert not replace(slot, end_panel_left=True).end_panel_left
    assert Cabinet(width=600, worktop_back_overhang=300).worktop_back_overhang == 0
    assert STYLE.base(width=600, worktop_end_overhang=50).worktop_end_overhang == 0
    # A blind corner's side at a peninsula shows: it takes a decor panel there.
    blind = STYLE.base(width=1000, corner_type="blind", corner_side="right", blind_width=578, door_count=1,
                       end_panel_right=True)
    assert "end_panel_right" in {p.role for p in blind.parts()} and drilling_plan(blind).issues == []


def test_older_cabinets_open_without_the_new_properties():
    spec = STYLE.base(width=600, door_count=1)
    values = {k: v for k, v in spec.native_values().items()
              if k not in ("EndPanelLeft", "EndPanelRight", "EndPanelBack", "WorktopBackOverhang",
                           "WorktopEndOverhang", "DuctDiameter")}
    assert from_native(values) == spec


# --- worktops at any angle -------------------------------------------------------------------------
def angled_run(angle: float, first=(600, 600, 600), second=(600, 600, 600)):
    room = preset("l", [3000, 2400])
    room = replace(room, walls=(room.walls[0], replace(room.walls[1], angle=angle)))
    return room, run_on(room, {1: list(first), 2: list(second)})


@pytest.mark.parametrize("angle, count", [(75, 3), (120, 4), (135, 4), (150, 4), (240, 4)])
def test_worktops_meet_in_a_mitre_on_walls_at_any_angle(angle, count):
    room, models = angled_run(angle, (600,) * count)
    pieces = worktop_pieces(models)
    assert len(pieces) == 2 and all(p.framed and p.outline for p in pieces)
    (joint,) = worktop_joints(pieces)
    # The mitre runs from the inner wall corner to where the front edges meet: half the corner angle.
    depth = 598.0
    assert joint.length == pytest.approx(depth / math.sin(math.radians(angle / 2)), abs=0.5)
    corner = room.frame(2).start
    first, second = pieces
    assert any(math.dist(p, corner) < 0.5 for p in first.polygon())
    assert any(math.dist(p, corner) < 0.5 for p in second.polygon())
    # The two outlines share the mitre and never overlap.
    shared = [p for p in first.polygon() if any(math.dist(p, q) < 0.5 for q in second.polygon())]
    assert len(shared) == 2
    assert kitchen.overlap(first.polygon(), second.polygon()) <= 0.5
    # Every board is cut from its rectangle; the area of the outline is what is left of it.
    for piece in pieces:
        assert piece.board[1] == pytest.approx(depth) and piece.length == piece.board[0]
        assert _area(piece.shape()) < piece.board[0] * piece.board[1]


def _area(points):
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1]))) / 2


def test_right_angled_kitchens_keep_their_butt_joints():
    room, models = angled_run(90)
    pieces = worktop_pieces(models)
    assert not any(p.framed for p in pieces) and [p.axis for p in pieces] == ["X", "Y"]


def test_a_mitred_corner_gives_cut_list_cnc_notes_and_json():
    room, models = angled_run(135)
    pieces = worktop_pieces(models)
    rows = worktop_rows([worktop_model(p) for p in pieces], "M1")
    assert [(r.length, r.width) for r in rows] == [(p.board[0], p.board[1]) for p in pieces]
    notes = worktop_notes(pieces, models)
    assert all("gönye kesim" in n and "22,5°" in n for n in notes)
    jobs = worktop_jobs(pieces, worktop_joints(pieces))
    assert [j.stem for j in jobs] == ["worktop_1__top", "worktop_1__bottom", "worktop_2__top", "worktop_2__bottom"]
    for job in jobs:
        assert job.outline and _area(list(job.outline)) == pytest.approx(_area(list(pieces[0 if "1" in job.stem
                                                                                     else 1].shape())), rel=1e-6)
        dxf = job_dxf(job)
        assert dxf.count("LINE") >= len(job.outline)
        for profile in (DEFAULT_PROFILE, with_overrides(DEFAULT_PROFILE, contour=True),
                        with_overrides(DEFAULT_PROFILE, contour=True, mirror=True, origin="top_right"),
                        with_overrides(DEFAULT_PROFILE, dialect="linuxcnc", contour=True)):
            program = gcode.generate(job, profile)
            assert gcode.validate(job, profile, program.text).problems == []
    bottom = jobs[1]
    # Bolt pockets 65 mm inside the mitre, channels square to it reaching its edge.
    assert len(bottom.bores) == 3 and all(a.angle and a.width == 12 for a in bottom.areas)
    catalog = load_catalog(ROOT_CATALOG)
    data = export_data({"label": "Açılı", "cabinets": with_parts(models), "code": "M1"},
                       analyze(with_parts(models), catalog), catalog)
    assert validation_errors(data) == []
    assert all("frame" in w and len(w["outline"]) == 4 for w in data["worktops"])


def test_an_angled_run_with_a_sink_keeps_its_cut_out_on_the_board():
    room = preset("l", [3000, 2400])
    room = replace(room, walls=(room.walls[0], replace(room.walls[1], angle=135)))
    sink = STYLE.base(width=800, door_count=2, shelf_count=0, cutout="sink", cutout_width=560, cutout_depth=460)
    models = run_on(room, {1: [600] * 4})
    models = run_on(room, {2: [600]}, models=models)
    models.append(model(sink, placement_for(room, models, sink, 0.0, 2), "Sink", "Evye"))
    pieces = worktop_pieces(models)
    piece = next(p for p in pieces if p.cutouts)
    (cutout,) = piece.cutouts
    u0, u1, v0, v1 = cutout.local
    assert (u1 - u0, v1 - v0) == pytest.approx((560, 460)) and 0 < u0 and u1 < piece.length
    assert v0 == pytest.approx((598 - 460) / 2)
    job = worktop_jobs([piece], [])[0]
    assert job.areas[0].kind == "cutout" and (job.areas[0].x0, job.areas[0].y0) == pytest.approx((u0, v0))


# --- islands and peninsulas ---------------------------------------------------------------------------
def test_island_cabinets_have_decor_backs_ends_and_a_seating_side():
    assert run_widths(1800) == [600, 600, 600] and run_widths(2000) == [600, 600, 800]
    assert run_widths(1900) == [600, 600, 700] and run_widths(1300) == [600, 700]
    specs = free_run_units(STYLE, 1800)
    assert [s.drawer_count for s in specs] == [3, 0, 3]
    assert all(s.end_panel_back and s.worktop_back_overhang == 300 for s in specs)
    assert specs[0].end_panel_left and specs[-1].end_panel_right and not specs[1].end_panel_left
    peninsula = free_run_units(STYLE, 1800, kind="peninsula")
    assert not peninsula[0].end_panel_left and peninsula[-1].end_panel_right
    with pytest.raises(ValueError):
        free_run_units(STYLE, 600)


def test_an_island_faces_the_run_at_the_working_aisle():
    room = preset("closed", [4200, 3800, 4200, 3800])
    models = run_on(room, {1: [600] * 7})
    units = island_units(room, models, STYLE, 1, 1800)
    island = [model(Cabinet(**u["spec"]), u["placement"], f"I{i}", u["label"]) for i, u in enumerate(units)]
    assert all(u["placement"]["rotation"] == 180 for u in units)
    pieces = worktop_pieces(models + island)
    run, top = pieces[0], next(p for p in pieces if any("Ada" in c for c in p.cabinets))
    assert run.y0 - top.y1 == pytest.approx(1000)                    # worktop edge to worktop edge
    assert top.y1 - top.y0 == pytest.approx(598 + 18 + 300)           # decor back and seating overhang
    assert (top.x0 + top.x1) / 2 == pytest.approx(2100)              # centred on the run
    (free,) = kitchen.free_runs(room, models + island)
    assert free.kind == "island" and free.seating and len(free.units) == 3
    assert codes(room, models + island) == []
    ends = worktop_ends(top, island, pieces)
    assert sorted(e.kind for e in ends) == ["panel", "panel"]


def test_aisle_checks_find_narrow_walkways_and_move_the_island():
    room = preset("closed", [4200, 3000, 4200, 3000])
    models = run_on(room, {1: [600] * 7})
    units = island_units(room, models, STYLE, 1, 1800, aisle=800)
    island = [model(Cabinet(**u["spec"]), u["placement"], f"I{i}", u["label"]) for i, u in enumerate(units)]
    found = {f.code: f for f in findings(room, models + island)}
    assert "aisle_work" in found and "800 mm" in found["aisle_work"].message
    # Behind the seats: 3000 - 598 - 800 - 38 - 578 - 300 = 686 mm to wall 3.
    assert "aisle_seat" in found and "686 mm" in found["aisle_seat"].message
    moved = kitchen.apply_changes(models + island, found["aisle_work"].changes)
    assert len(moved) == 3
    after = [m if m["name"] not in {x["name"] for x, *_ in moved} else
             {**m, "placement": next(p for x, _, p in moved if x["name"] == m["name"])} for m in models + island]
    run, top = worktop_pieces(after)[:2]
    assert run.y0 - top.y1 == pytest.approx(1000)
    # Too close to a side wall: walking past its end.
    near = island_units(room, models, STYLE, 1, 1800, aisle=1000)
    shifted = [model(Cabinet(**u["spec"]), {**u["placement"], "x": u["placement"]["x"] - 700}, f"N{i}")
               for i, u in enumerate(near)]
    assert "aisle_end" in codes(room, models + shifted)


def test_a_peninsula_turns_off_the_end_of_a_run_under_one_closed_worktop():
    room = preset("l", [4000, 3000])
    models = run_on(room, {1: [600, 600, 600]})
    units = peninsula_units(room, models, STYLE, 1, 1800)
    corner = Cabinet(**units[0]["spec"])
    assert corner.corner_type == "blind" and corner.end_panel_right and corner.blind_width == 578
    assert all(u["placement"]["rotation"] == 270 for u in units[1:])
    added = [model(Cabinet(**u["spec"]), u["placement"], f"P{i}", u["label"]) for i, u in enumerate(units)]
    everything = models + added
    assert kitchen.attachment(room, everything[3]) is not None              # the corner stands on wall 1
    (free,) = kitchen.free_runs(room, everything)
    assert free.kind == "peninsula" and free.wall == 1 and len(free.units) == 3
    first, second = worktop_pieces(everything)
    assert first.x1 == pytest.approx(1800 + 1000 + 18 + 300)               # the run's board reaches the seating edge
    assert second.y1 == pytest.approx(first.y0) and second.x1 == pytest.approx(first.x1)
    (joint,) = worktop_joints([first, second])
    assert joint.length == pytest.approx(916)
    assert codes(room, everything) == []
    ends = {(p.role, e.kind) for p in (first, second) for e in worktop_ends(p, everything, (first, second))}
    assert ends == {("worktop_1", "free"), ("worktop_2", "panel")}
    with pytest.raises(ValueError):
        peninsula_units(room, [], STYLE, 1, 1800)


# --- worktop ends at tall units -----------------------------------------------------------------------
def test_a_worktop_stops_at_a_tall_unit_with_a_sealed_square_end():
    room, units = kitchen_template("straight_36")
    models = [model(Cabinet(**u["spec"]), u["placement"], f"T{i}", u["label"]) for i, u in enumerate(units)]
    pieces = worktop_pieces(models)
    (end,) = worktop_ends(pieces[0], models, pieces)
    assert end.kind == "tall" and end.end == "start" and "Buzdolabı" in end.unit
    catalog = load_catalog(ROOT_CATALOG)
    analysis = analyze(with_parts(models), catalog)
    assert any("boy dolabına dayanır" in n for n in analysis.drilling)
    assert any(i.key == "worktop_sealant" for i in analysis.hardware)


# --- corner wall cabinets --------------------------------------------------------------------------------
@pytest.mark.parametrize("kind", ["l_shape", "blind"])
def test_corner_wall_cabinets_turn_the_wall_run(kind):
    room = preset("l", [2400, 2400])
    corner = STYLE.wall_corner(kind)
    widths = [600, 600, 600] if kind == "l_shape" else [600, 600]
    models = run_on(room, {1: widths}, STYLE.wall_elevation, make=lambda w: STYLE.wall_unit(width=w, door_count=1))
    models.append(model(corner, placement_for(room, models, corner, STYLE.wall_elevation), "Corner", "Köşe"))
    for _ in range(2):
        spec = STYLE.wall_unit(width=600, door_count=1)
        models.append(model(spec, placement_for(room, models, spec, STYLE.wall_elevation), f"W{len(models)}"))
    walls = [kitchen.attachment(room, m) for m in models]
    assert walls[len(widths)].wall == 1 and walls[len(widths)].end == pytest.approx(2400)   # in the corner
    assert [w.wall for w in walls[-2:]] == [2, 2]
    first = walls[-2].offset
    assert first == pytest.approx(600 if kind == "l_shape" else 338 + 50)    # after the arm / the blind filler
    assert not {"overlap", "run_too_long"} & set(codes(room, models))


# --- hood from its datasheet ---------------------------------------------------------------------------------
def test_hood_units_follow_the_datasheet():
    hood = TYPES["hood_integrated_60"]
    assert hood.duct == 150 and hood.hood_height() == 650 and hood.hood_height(gas=True) == 750
    unit = unit_for(hood, STYLE, "wall")
    assert unit.elevation == STYLE.worktop_top + 650 and unit.spec.duct_diameter == 150
    boards = {b.role for b in duct_boards(unit.spec)}
    assert boards == {"top", "niche_top", "shelf_01"}
    plan = drilling_plan(unit.spec, unit.elevation)
    holes = [h for h in plan.holes if h.purpose == "duct"]
    assert len(holes) == 3 and all(h.diameter == 160 and h.through for h in holes) and plan.issues == []
    own = replace(hood, key="hood_own_1", name="Benim", above_hob=(700, 800))
    assert unit_for(own, STYLE, "wall").elevation == STYLE.worktop_top + 700
    chimney = unit_for(TYPES["hood_chimney_60"], STYLE)
    assert chimney.elevation == STYLE.worktop_top + 650
    with pytest.raises(ValueError):
        replace(hood, duct=20)
    assert ApplianceType.from_json(hood.to_json()) == hood


def test_a_gas_hob_wants_its_hood_higher_and_a_gas_point():
    room, units = kitchen_template("straight_36")
    models = [model(Cabinet(**u["spec"]), u["placement"], f"T{i}", u["label"]) for i, u in enumerate(units)]
    oven = next(m for m in models if Cabinet(**m["parameters"]).cutout == "hob")
    gas = replace(Cabinet(**oven["parameters"]), cutout_appliance="hob_60_gas", cutout_width=560, cutout_depth=480)
    models = [m if m is not oven else {**m, "parameters": asdict(gas)} for m in models]
    found = {f.code: f for f in findings(room, models)}
    assert "750 mm" in found["hood_low"].message and found["hood_low"].fixable
    moved = kitchen.apply_changes(models, found["hood_low"].changes)
    (hood, parameters, placement), = moved
    assert placement["z"] == pytest.approx(hood["placement"]["z"] + 100)
    assert parameters["height"] + placement["z"] == pytest.approx(Cabinet(**hood["parameters"]).height +
                                                                   hood["placement"]["z"])
    fixed = [m if m["name"] != hood["name"] else {**m, "parameters": parameters, "placement": placement}
             for m in models]
    assert "hood_low" not in codes(room, fixed)


def test_a_chimney_hood_is_checked_against_the_ceiling():
    room, units = kitchen_template("straight_36")
    models = [model(Cabinet(**u["spec"]), u["placement"], f"T{i}", u["label"]) for i, u in enumerate(units)]
    high = replace(room, walls=(replace(room.walls[0], height=3000),))
    assert "hood_chimney_short" in codes(high, models)
    low = replace(room, walls=(replace(room.walls[0], height=2100),), openings=())
    assert "hood_chimney_long" in codes(low, models)


# --- service points ---------------------------------------------------------------------------------------------
def test_appliances_are_checked_against_the_service_points():
    room, units = kitchen_template("island_42")
    models = [model(Cabinet(**u["spec"]), u["placement"], f"T{i}", u["label"]) for i, u in enumerate(units)]
    assert codes(room, models) == []
    # Without the water and waste points, the sink and the dishwasher are reported.
    dry = replace(room, openings=tuple(o for o in room.openings if o.kind not in ("water", "waste")))
    found = [f for f in findings(dry, models) if f.code.startswith("service_")]
    assert sorted({f.code for f in found}) == ["service_waste", "service_water"]
    assert any("Bulaşık" in f.message or "bulaşık" in f.message for f in found)
    # A socket right beside the sink.
    wet = room.with_opening(new_opening(room, "socket", 1, position=2150, elevation=1000))
    assert "service_socket_wet" in codes(wet, models)
    # A gas hob needs a gas point.
    oven = next(m for m in models if Cabinet(**m["parameters"]).cutout == "hob")
    gas = replace(Cabinet(**oven["parameters"]), cutout_appliance="hob_60_gas", cutout_width=560, cutout_depth=480)
    gassy = [m if m is not oven else {**m, "parameters": asdict(gas)} for m in models]
    assert "service_gas" in codes(room, gassy)
    with_gas = room.with_opening(new_opening(room, "gas", 1, position=1300, elevation=600))
    assert "service_gas" not in codes(with_gas, gassy)
    # No markers at all: nothing is checked (a room drawn without its services).
    bare = replace(room, openings=tuple(o for o in room.openings if not o.is_marker))
    assert not [c for c in codes(bare, models) if c.startswith("service_")]


def test_every_template_builds_without_warnings_and_the_island_one_has_an_island():
    assert "island_42" in TEMPLATES
    room, units = kitchen_template("island_42")
    models = [model(Cabinet(**u["spec"]), u["placement"], f"T{i}", u["label"]) for i, u in enumerate(units)]
    (island,) = kitchen.free_runs(room, models)
    assert island.kind == "island" and len(island.units) == 3
    assert sum(1 for o in room.openings if o.is_marker) == 6


def test_a_mitre_far_past_the_cabinets_asks_for_a_support_batten():
    from mobilya.domain.layout import worktop_issues
    room, models = angled_run(135)                       # three cabinets: the board reaches 1200 mm into the corner
    issues = worktop_issues(worktop_pieces(models))
    assert [code for _, code, _ in issues] == ["corner_support"] and "1200 mm" in issues[0][2]
    room, models = angled_run(135, (600,) * 4)
    assert [code for _, code, _ in worktop_issues(worktop_pieces(models))] == ["corner_support"]
    assert "600 mm" in worktop_issues(worktop_pieces(models))[0][2]


def test_the_room_offers_only_islands_and_peninsulas_that_fit():
    room = preset("closed", [4200, 3800, 4200, 3800])
    models = run_on(room, {1: [600] * 7})
    assert kitchen.room_depth(room, 1, 2100) == pytest.approx(3800)
    longest, widest = kitchen.island_room(room, models, 1, 578 + 38 + 18 + 300, True)
    assert longest == 2400 and widest == pytest.approx(3800 - 598 - 934 - 800)
    small = preset("closed", [3000, 2200, 3000, 2200])
    assert kitchen.island_room(small, run_on(small, {1: [600] * 5}), 1, 934, True) == (0.0, 0.0)
    l_room = preset("l", [4000, 3000])
    run = run_on(l_room, {1: [600, 600, 600]})
    assert kitchen.peninsula_room(l_room, run, 1, 1018) == 4800       # open room: as long as a run may be
    assert kitchen.peninsula_room(l_room, run, 1, 2300) == 0.0        # the corner cabinet would not fit


def test_the_room_page_lays_out_every_view_at_one_scale():
    from mobilya.cad.techdraw import ROOM_AREA, room_page_layout, room_views
    for key in TEMPLATES:
        room, units = kitchen_template(key)
        models = [model(Cabinet(**u["spec"]), u["placement"], f"T{i}", u["label"]) for i, u in enumerate(units)]
        views = room_views(room, models)
        assert views[0]["kind"] == "plan" and all(v["kind"] in ("plan", "wall", "island") for v in views)
        scale, centres = room_page_layout([v["size"] for v in views])
        boxes = []
        for view, (x, y) in zip(views, centres):
            w, h = (s / scale for s in view["size"])
            boxes.append((x - w / 2 - 8, y - h / 2 - 8 - 8, x + w / 2 + 8, y + h / 2 + 8))
        for x0, y0, x1, y1 in boxes:             # inside the area above the title block
            assert ROOM_AREA[0] - 1e-6 <= x0 and x1 <= ROOM_AREA[2] + 1e-6
            assert ROOM_AREA[1] - 1e-6 <= y0 and y1 <= ROOM_AREA[3] + 1e-6
        for i, a in enumerate(boxes):            # and never on top of each other
            for b in boxes[i + 1:]:
                assert min(a[2], b[2]) - max(a[0], b[0]) <= 0 or min(a[3], b[3]) - max(a[1], b[1]) <= 0
    room, units = kitchen_template("island_42")
    models = [model(Cabinet(**u["spec"]), u["placement"], f"T{i}", u["label"]) for i, u in enumerate(units)]
    island = room_views(room, models)[-1]
    assert island["kind"] == "island" and island["size"][0] == pytest.approx(1836)
    assert island["direction"] == pytest.approx((0, 1, 0), abs=1e-9)     # looking at its fronts from the run


def test_corner_wall_presets_build_and_drill():
    from mobilya.domain.presets import PRESETS_BY_KEY
    for key in ("corner_wall", "blind_corner_wall"):
        preset_ = PRESETS_BY_KEY[key]
        spec = preset_.cabinet()
        assert preset_.elevation == 1450 and spec.is_corner
        assert drilling_plan(spec, preset_.elevation).issues == []
        assert overlapping(spec.parts()) == []


# --- review fixes ------------------------------------------------------------------------------------
def test_an_island_is_never_mitred_into_a_run_across_its_walkway():
    from mobilya.domain.kitchen import island_placements
    room = preset("l", [4200, 4200])
    room = replace(room, walls=(room.walls[0], replace(room.walls[1], angle=100)))
    models = run_on(room, {1: [600] * 5, 2: [600] * 4})
    specs = free_run_units(STYLE, 1800, 300, "island")
    island = [model(s, p, f"I{i}") for i, (s, p) in
              enumerate(zip(specs, island_placements(room, models, specs, 1, 1000)))]
    before = {p.cabinets: (p.length, p.outline) for p in worktop_pieces(models)}
    pieces = worktop_pieces(models + island)
    top = next(p for p in pieces if {"I0", "I1", "I2"} & set(p.units))
    assert top.length == pytest.approx(1836) and not top.outline
    assert {p.cabinets: (p.length, p.outline) for p in pieces if p is not top} == before


def test_a_split_of_a_mitred_run_keeps_a_cabinet_under_every_board():
    room = preset("l", [4600, 3000])
    room = replace(room, walls=(room.walls[0], replace(room.walls[1], angle=120)))
    models = run_on(room, {1: [600] * 6, 2: [600] * 3})
    pieces = worktop_pieces(models)
    assert all(p.cabinets for p in pieces) and len(pieces) == 3
    from mobilya.domain.layout import worktop_issues
    assert "corner_support" in [code for _, code, _ in worktop_issues(pieces)]


@pytest.mark.parametrize("angle", [75, 100, 135, 240])
def test_bolt_pockets_stay_inside_a_mitred_board(angle):
    room, models = angled_run(angle, (600,) * (3 if angle < 90 else 4))
    pieces = worktop_pieces(models)
    for job in worktop_jobs(pieces, worktop_joints(pieces)):
        outline = list(job.outline)
        for bore in job.bores:
            from mobilya.services.machining import _clear_inside
            assert _clear_inside(outline, (bore.x, bore.y), bore.diameter / 2 + 5), (angle, job.stem, bore)
        assert len(job.bores) >= 2 or not job.stem.endswith("bottom")


def test_a_gap_beside_a_corner_unit_in_a_wall_corner_is_still_reported():
    room = preset("l", [3000, 2400])
    models = run_on(room, {1: [600, 600, 600]})
    corner = STYLE.base(width=1000, corner_type="blind", corner_side="right", blind_width=578, door_count=1)
    models.append(model(corner, kitchen.place_on_wall(room, corner, 1, 1940, 0.0), "Corner"))
    assert "fit_space" in codes(room, models)


def test_the_offered_island_and_peninsula_always_fit():
    from mobilya.services.kitchen import island_limits
    for room, run in ((preset("closed", [4200, 3800, 4200, 3800]), [600] * 3),
                      (preset("closed", [4200, 3800, 4200, 3800]), [600] * 7),
                      (preset("closed", [5000, 4000, 5000, 4000]), [600] * 6)):
        models = run_on(room, {1: run})
        length, aisle = island_limits(room, models, STYLE, 1, 300)
        assert length >= 900
        for size, walkway in ((length, 1000), (900, aisle)):
            units = island_units(room, models, STYLE, 1, size, walkway)
            island = [model(Cabinet(**u["spec"]), u["placement"], f"I{i}") for i, u in enumerate(units)]
            assert not {"island_wall", "aisle_end", "aisle_walk", "aisle_seat", "overlap"} & \
                set(codes(room, models + island)), (size, walkway)
    room = preset("closed", [4000, 3000, 4000, 3000])
    models = run_on(room, {1: [600] * 3})
    first = free_run_units(STYLE, 900, kind="peninsula")[0]
    corner = __import__("mobilya.services.kitchen", fromlist=["x"]).peninsula_corner(STYLE, first)
    longest = kitchen.peninsula_room(room, models, 1, corner.width + corner.outer_right)
    units = peninsula_units(room, models, STYLE, 1, math.floor(longest / 100) * 100)
    added = [model(Cabinet(**u["spec"]), u["placement"], f"P{i}") for i, u in enumerate(units)]
    assert not [c for c in codes(room, models + added) if c.startswith("aisle")]


def test_islands_and_peninsulas_move_with_the_room():
    from mobilya.services.kitchen import room_moves
    room = preset("l", [4000, 4000])
    models = run_on(room, {1: [600] * 3, 2: [600] * 3})
    units = peninsula_units(room, models, STYLE, 2, 1800)
    everything = models + [model(Cabinet(**u["spec"]), u["placement"], f"P{i}") for i, u in enumerate(units)]
    longer = replace(room, walls=(replace(room.walls[0], length=4300), room.walls[1]))
    moves = {m["name"]: m["placement"] for m in room_moves(room, longer, everything)}
    assert {"P0", "P1", "P2", "P3"} <= set(moves)
    after = [{**m, "placement": moves.get(m["name"], m["placement"])} for m in everything]
    (run,) = kitchen.free_runs(longer, after)
    assert run.kind == "peninsula" and not [c for c in codes(longer, after) if c.startswith("aisle")]


def test_an_l_corner_unit_needs_a_right_angled_corner():
    room = preset("l", [3000, 2400])
    room = replace(room, walls=(room.walls[0], replace(room.walls[1], angle=120)))
    corner = STYLE.base(width=900, corner_width=900, corner_type="l_shape", corner_side="right", door_count=2)
    models = [model(corner, kitchen.place_on_wall(room, corner, 1, 2100, 0.0), "L")]
    assert "corner_angle" in codes(room, models)
    square = preset("l", [3000, 2400])
    assert "corner_angle" not in codes(square, [model(corner, kitchen.place_on_wall(square, corner, 1, 2100, 0.0),
                                                      "L")])
