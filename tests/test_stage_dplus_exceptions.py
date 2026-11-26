"""Stage D+ (1): per-part exceptions of solid-wood pieces on the O1 layer — roles, storage, effects, refusals,
orphans, blocked exceptions, the service and the command layer (in-memory CAD; FreeCAD in the integration file)."""
from dataclasses import asdict, replace
import json

import pytest

from mobilya import api
from mobilya.domain.overrides import Override
from mobilya.domain.production import solid_part_code
from mobilya.domain.solid.checks import check_solid, joint_issues, weight
from mobilya.domain.solid.exceptions import exception_notes, exception_states
from mobilya.domain.solid.model import SolidFurniture, from_native, plain_parameters
from mobilya.domain.solid.presets import PRESETS_BY_KEY, SOLID_PRESETS
from mobilya.domain.solid.species import DEFAULT_SPECIES
from mobilya.domain.solid.stock import group_stock, solid_hardware, stock_rows, totals
from mobilya.services import solid_overrides as so
from mobilya.settings import Settings
from tests.api_fakes import ApiCad

OAK = DEFAULT_SPECIES[0]
WOODS = {s.name: s for s in DEFAULT_SPECIES}
TABLE = SolidFurniture(stretchers="box")
CHAIR = PRESETS_BY_KEY["dining_chair_slats"].furniture()


def roles(spec: SolidFurniture) -> list[str]:
    return [p.role for p in spec.parts()]


def part(spec: SolidFurniture, role: str):
    return spec.assembly().part(role)


# ---------------------------------------------------------------------------------------------- step 0: roles
def test_roles_never_shift_when_counts_change():
    rails = PRESETS_BY_KEY["kitchen_chair_rails"].furniture(back_rail_height=45)
    for count in (2, 3, 4):
        back = [r for r in roles(replace(rails, back_count=count)) if r.startswith("back_rail")]
        # The top and the lowest rail keep their roles; the ones between are numbered from the top.
        assert back[0] == "back_rail_top" and "back_rail_bottom" in back
        assert sorted(back) == sorted(["back_rail_top", "back_rail_bottom"] +
                                      [f"back_rail_{i}" for i in range(2, count)])
    bottom = {count: part(replace(rails, back_count=count), "back_rail_bottom").bounds()[0][2] for count in (2, 3, 4)}
    assert len({round(z, 6) for z in bottom.values()}) == 1          # the same rail in the same place
    # Stretchers, aprons and legs are named by their place, never by a count.
    for layout in ("sides", "h", "box"):
        spec = replace(TABLE, stretchers=layout)
        assert {r for r in roles(spec) if r.startswith(("leg", "apron"))} == {
            "leg_fl", "leg_fr", "leg_bl", "leg_br", "apron_front", "apron_back", "apron_left", "apron_right"}
    # Planks are counted from the front, slats from the left: a wider top adds one at the back.
    assert [r for r in roles(replace(TABLE, width=900)) if r.startswith("top_")][:5] == \
        [r for r in roles(TABLE) if r.startswith("top_")]
    # Every role of every template has its own production number (no fallback in capitals).
    for preset in SOLID_PRESETS:
        for role in roles(preset.furniture()):
            code = solid_part_code(role)
            assert code.isdigit() or (code[0] in "WK" and code[1:].isdigit()), (preset.key, role, code)


# ---------------------------------------------------------------------------------------------- storage
def test_exceptions_have_one_normal_form_in_every_format():
    lines = ("top_2/species=Ceviz", "leg_fl/length_offset=4", "stretcher_front/deleted=true")
    a = SolidFurniture(stretchers="box", overrides=lines)
    b = SolidFurniture(stretchers="box", overrides=[{"role": "leg_fl", "key": "length_offset", "value": 4.0},
                                                    ("stretcher_front", "deleted", True),
                                                    Override("top_2", "species", "Ceviz")])
    assert a == b and [o.role for o in a.overrides] == ["leg_fl", "stretcher_front", "top_2"]
    native = a.native_values()["Overrides"]
    assert native == ["leg_fl/length_offset=4", "stretcher_front/deleted=true", "top_2/species=Ceviz"]
    assert from_native(a.native_values()) == a
    assert SolidFurniture(**asdict(a)) == a
    json.dumps(asdict(a))
    # A piece without exceptions keeps its parameters (signature, JSON) as before.
    assert "overrides" not in plain_parameters(asdict(SolidFurniture())) and "overrides" in plain_parameters(asdict(a))
    for bad in ("apron_front/deleted=true", "leg_fl/height=10", "top_1/length_offset=3", "leg_fl/length_offset=31",
                "Leg/species=Meşe"):
        with pytest.raises(ValueError):
            SolidFurniture(overrides=(bad,))
    with pytest.raises(ValueError):
        SolidFurniture(overrides=("leg_fl/length_offset=4", "leg_fl/length_offset=5"))


# ---------------------------------------------------------------------------------------------- effects
def test_a_leg_made_longer_or_shorter_for_an_uneven_floor():
    longer = so.set_value(TABLE, "leg_fl", "length_offset", 6)
    leg, rule = part(longer, "leg_fl"), part(TABLE, "leg_fl")
    assert leg.bounds()[0][2] == -6 and leg.bounds()[1][2] == rule.bounds()[1][2]       # the top stays level
    assert leg.blank[0] == rule.blank[0] + 6 and leg.volume() == pytest.approx(rule.volume() + 6 * 50 * 50)
    shorter = so.set_value(TABLE, "leg_br", "length_offset", -8)
    assert part(shorter, "leg_br").bounds()[0][2] == 8 and joint_issues(shorter) == []
    for shape in ("tapered", "turned"):
        spec = replace(SolidFurniture(leg_shape=shape, foot_size=30), overrides=("leg_fr/length_offset=-10",))
        low = part(spec, "leg_fr").bounds()[0][2]
        assert low == 10 and joint_issues(spec) == [] and exception_states(spec)[0].state == "applied"
    chair = so.change(CHAIR, [("back_leg_l", "length_offset", 5), ("leg_fr", "length_offset", -5)])
    assert part(chair, "back_leg_l").bounds()[0][2] == -5 and part(chair, "leg_fr").bounds()[0][2] == 5
    assert joint_issues(chair) == []
    # Not so short that the lowest joint loses the wood below it (stretchers 20 mm up need 20 mm).
    low = SolidFurniture(stretchers="sides", stretcher_elevation=30)
    with pytest.raises(ValueError, match="en az 20 mm"):
        so.set_value(low, "leg_fl", "length_offset", -15)


def test_one_rail_higher_lower_thicker_or_moved():
    lower = so.set_value(TABLE, "apron_front", "height", 70)
    apron = part(lower, "apron_front")
    assert apron.blank[1] == 70 and apron.bounds()[1][2] == TABLE.leg_top          # flush with the leg tops
    joint = next(j for j in lower.joints() if j.rail == "apron_front" and j.host == "leg_fl")
    rule = next(j for j in TABLE.joints() if j.rail == "apron_front" and j.host == "leg_fl")
    assert joint.width < rule.width and joint.haunch[0] > 0                        # tenon and haunch follow
    thick = so.set_value(TABLE, "apron_left", "thickness", 28)
    assert part(thick, "apron_left").blank[2] == 28
    assert next(j for j in thick.joints() if j.rail == "apron_left").thickness == 10    # a third, on a chisel
    assert part(thick, "apron_left").bounds()[0][0] == part(TABLE, "apron_left").bounds()[0][0]  # outer face stays
    # Staggered stretchers: their mortises no longer meet in the legs, so the tenons can be longer.
    staggered = so.set_value(TABLE, "stretcher_front", "elevation", 220)
    front = part(staggered, "stretcher_front")
    assert front.body[0].low[2] == 220
    longer = max(j.length for j in staggered.joints() if j.rail == "stretcher_front")
    assert longer > max(j.length for j in TABLE.joints() if j.rail == "stretcher_front")
    assert joint_issues(staggered) == [] and check_solid(staggered, OAK) == check_solid(TABLE, OAK)
    sides = so.set_value(SolidFurniture(stretchers="sides"), "stretcher_left", "thickness", 30)
    body = part(sides, "stretcher_left").body[0]
    assert body.size[0] == 30 and body.low[0] + 15 == pytest.approx(80 + 25)          # still centred on the leg


def test_a_stretcher_or_a_slat_left_out_where_the_structure_allows():
    open_front = so.set_value(TABLE, "stretcher_front", "deleted", True)
    assert "stretcher_front" not in roles(open_front)
    assert not [j for j in open_front.joints() if j.rail == "stretcher_front"]       # no mortises left behind
    assert len(part(open_front, "leg_fl").cuts) == len(part(TABLE, "leg_fl").cuts) - 1
    with pytest.raises(ValueError, match="Ön Sol Ayak"):                           # each leg keeps one stretcher
        so.set_value(open_front, "stretcher_left", "deleted", True)
    with pytest.raises(ValueError, match="yan alt kayıtları"):
        so.set_value(SolidFurniture(stretchers="h"), "stretcher_left", "deleted", True)
    assert "stretcher_middle" not in roles(so.set_value(SolidFurniture(stretchers="h"), "stretcher_middle",
                                                        "deleted", True))
    with pytest.raises(ValueError, match="iki yan alt kayda"):
        so.set_value(SolidFurniture(stretchers="h"), "stretcher_left", "elevation", 200)
    shelf = PRESETS_BY_KEY["coffee_table_shelf"].furniture()
    with pytest.raises(ValueError, match="Raf çıtaları"):
        so.set_value(shelf, "stretcher_front", "deleted", True)
    fewer = so.set_value(shelf, "shelf_2", "deleted", True)
    assert "shelf_2" not in roles(fewer)
    screws = {h.key: h.quantity for h in solid_hardware(fewer)}
    assert screws["solid_screw_4x40"] == 4 * sum(1 for r in roles(fewer) if r.startswith("shelf_"))
    slats = so.set_value(CHAIR, "back_slat_2", "deleted", True)
    assert "back_slat_2" not in roles(slats) and not [j for j in slats.joints() if j.rail == "back_slat_2"]
    assert joint_issues(slats) == []
    rails = PRESETS_BY_KEY["kitchen_chair_rails"].furniture(back_count=3)
    assert "back_rail_2" not in roles(so.set_value(rails, "back_rail_2", "deleted", True))
    with pytest.raises(ValueError):          # the top and bottom rails hold the back legs together
        so.set_value(rails, "back_rail_bottom", "deleted", True)
    with pytest.raises(ValueError, match="çıkarılamazlar|değiştirilemez"):
        so.set_value(TABLE, "apron_front", "deleted", True)


def test_a_species_per_part_reaches_the_stock_list_weight_and_totals():
    spec = so.change(TABLE, [("top_3", "species", "Ceviz"), ("stretcher_front", "species", "Ceviz")])
    rows = stock_rows(spec, "Masa")
    assert {r.role: r.species for r in rows}["top_3"] == "Ceviz"
    assert {r.role: r.species for r in rows}["top_2"] == "Meşe"
    grouped = group_stock(rows)
    assert sum(r.quantity for r in grouped if r.group == "top" and r.species == "Ceviz") == 1
    by_species = {t.species.name: t for t in totals(rows, WOODS)}
    assert set(by_species) == {"Meşe", "Ceviz"}
    walnut = part(spec, "top_3").volume() + part(spec, "stretcher_front").volume()
    assert by_species["Ceviz"].finished_m3 == pytest.approx(walnut / 1e9)
    assert weight(spec, OAK, WOODS) == pytest.approx(
        weight(TABLE, OAK) - walnut / 1e9 * (OAK.density - WOODS["Ceviz"].density))
    assert so.set_value(TABLE, "top_3", "species", "Meşe") == TABLE        # the rule's wood: no exception


# ---------------------------------------------------------------------------------------------- states
def test_orphans_are_kept_and_reattach_and_blocked_ones_wait():
    spec = so.change(SolidFurniture(stretchers="h"), [("stretcher_middle", "species", "Ceviz")])
    none = replace(spec, stretchers="none")
    state = exception_states(none)[0]
    assert state.state == "orphan" and state.reason
    assert replace(none, stretchers="h").overrides == spec.overrides
    assert exception_states(replace(none, stretchers="h"))[0].state == "applied"
    high = so.set_value(SolidFurniture(), "apron_front", "height", 250)
    low = replace(high, height=300)                 # the apron no longer fits (60 mm of leg must stay below it)
    state = exception_states(low)[0]
    assert state.state == "blocked" and part(low, "apron_front").blank[1] == low.apron_height
    assert any("not applied" in n or "uygulanmadı" in n for n in exception_notes(low))
    assert exception_states(replace(low, height=750))[0].state == "applied"
    # Exceptions of a part left out wait for it.
    gone = so.change(TABLE, [("stretcher_front", "species", "Ceviz"), ("stretcher_front", "deleted", True)])
    assert {s.override.key: s.state for s in exception_states(gone)} == {"deleted": "applied", "species": "orphan"}


def test_every_offered_value_is_built_or_refused_with_a_reason():
    """For every template, part and setting: the ends of the offered range build without joint problems."""
    for preset in SOLID_PRESETS:
        spec = preset.furniture()
        for info in so.editable_parts(spec):
            for item in so.adjustable(spec, info.role):
                if item.kind != "length":
                    continue
                for value in (item.minimum, item.maximum):
                    try:
                        changed = so.set_value(spec, info.role, item.key, value)
                    except ValueError as exc:
                        assert str(exc), (preset.key, info.role, item.key, value)
                        continue
                    assert joint_issues(changed) == [], (preset.key, info.role, item.key, value)
                    assert all(s.state == "applied" for s in exception_states(changed))


def test_service_texts_reset_and_summary():
    spec = so.change(TABLE, [("leg_fl", "length_offset", 4), ("apron_front", "height", 80)])
    rows = so.exceptions(spec)
    assert [r.text for r in rows] == ["Ön Kuşak: 80 mm yüksek", "Ön Sol Ayak: 4 mm daha uzun (terazileme)"]
    assert so.summary(spec) == "2 parçaya özel ayar" or so.summary(spec).startswith("2")
    assert so.reset(spec, "leg_fl").overrides == (Override("apron_front", "height", 80),)
    assert so.set_value(spec, "apron_front", "height", TABLE.apron_height).overrides == (
        Override("leg_fl", "length_offset", 4),)
    with pytest.raises(ValueError, match="mobilyada yok"):
        so.set_value(TABLE, "stretcher_middle", "species", "Ceviz")
    offered = {a.key: a for a in so.adjustable(spec, "apron_front")}
    assert offered["height"].changed and offered["height"].rule == 100 and offered["height"].current == 80
    assert so.part_kind(spec, "leg_fl") == "leg" and so.part_kind(spec, "top_1") == "plank"
    assert any("Kuraldan farklı" in n for n in exception_notes(spec))


# ---------------------------------------------------------------------------------------------- command layer
@pytest.fixture
def session(tmp_path):
    cad = ApiCad()
    session = api.Session(cad, None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Masif", "code": "T1"})
    session.execute("solid_create", {"preset": "dining_table_6"})
    cad.transactions.clear()
    return session


def test_the_part_commands_serve_solid_wood_pieces(session):
    cad = session.cad
    name = session.solids()[0]["name"]
    listed = session.execute("part_adjustable", {"name": name})
    kinds = {p["role"]: p["kind"] for p in listed["parts"]}
    assert kinds["leg_fl"] == "leg" and kinds["stretcher_middle"] == "stretcher" and kinds["top_1"] == "plank"
    leg = session.execute("part_adjustable", {"name": name, "role": "leg_fl"})
    offset = next(s for s in leg["settings"] if s["key"] == "length_offset")
    assert offset["unit"] == "mm" and offset["maximum"] == 30 and offset["rule"] == 0
    change = {"name": name, "changes": [{"role": "leg_fl", "key": "length_offset", "value": 5},
                                        {"role": "top_2", "key": "species", "value": "Ceviz"}]}
    preview = session.execute("part_change", change, dry_run=True)
    assert cad.transactions == [] and preview["changed"]
    assert {p["role"]: p["species"] for p in preview["parts"]}["top_2"] == "Ceviz"
    result = session.execute("part_change", change)
    assert cad.transactions == ["Change part"] and result["changed"] and result["warnings"] == []
    rows = session.execute("part_exceptions", {"name": name})["exceptions"]
    assert [(r["role"], r["state"]) for r in rows] == [("leg_fl", "applied"), ("top_2", "applied")]
    session.execute("part_reset", {"name": name, "role": "leg_fl"})
    assert cad.transactions[-1] == "Reset part to the rule"
    answer = session.run("part_change", {"name": name, "changes": [{"role": "stretcher_left", "key": "deleted",
                                                                    "value": True}]})
    assert not answer["ok"] and "H" in answer["error"]
    assert session.run("part_adjustable", {"name": name, "role": "shelf_9"})["code"] == "not_found"
    assert len(cad.transactions) == 2
    # The JSON export carries the exceptions; the piece rebuilds from them.
    exported = session.execute("export_json", {"path": str(session.settings.output_dir / "p.json")})
    data = json.loads(open(exported["path"], encoding="utf-8").read())
    assert data["solid_pieces"][0]["parameters"]["overrides"] == [{"role": "top_2", "key": "species",
                                                                  "value": "Ceviz"}]
