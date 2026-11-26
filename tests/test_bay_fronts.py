"""Every bay numbers its own doors and drawers (stage O1, step 0): changing one bay — its shelves, whether it has
drawers — never renames, moves, resizes or re-drills the doors, drawers and shelves of another bay, and never
changes their production IDs or fittings. Per-part exceptions are keyed by these roles, so they must not shift."""
from dataclasses import replace
import re

import pytest

from mobilya.domain.cabinet import MAX_PARTITIONS, Cabinet
from mobilya.domain.drilling import drilling_plan
from mobilya.domain.fittings import fittings
from mobilya.domain.presets import PRESETS, PRESETS_BY_KEY
from mobilya.domain.production import part_code
from mobilya.i18n import tr
from mobilya.services.cutlist import from_model
from tests.helpers import fake_model

BASE = dict(height=1400, depth=560, plinth_height=100)
MULTI_BAY = {
    **{preset.key: preset.spec for preset in PRESETS if preset.spec.get("partition_count")},
    "pins_three_bays": dict(width=1500, height=2000, depth=400, plinth_height=80, partition_count=2,
                            bay_shelves=(2, 4, 3), door_count=1),
    "drawers_in_bay_2": dict(width=1500, partition_count=2, drawer_count=2, drawer_height=180, drawer_bays=(2,),
                             door_count=1, shelf_count=2, **BASE),
    "full_drawers_two_doors": dict(width=1800, partition_count=2, drawer_count=3, drawer_bays=(2,), door_count=2,
                                   shelf_count=1, **BASE),
    "full_drawers_outer_bays": dict(width=1800, partition_count=2, drawer_count=3, drawer_bays=(1, 3), door_count=2,
                                    shelf_count=2, **BASE),
    "full_drawers_one_door": dict(width=1800, partition_count=2, drawer_count=3, drawer_bays=(1,), door_count=1,
                                  shelf_count=1, **BASE),
    "top_drawers_framed_knobs": dict(width=1800, partition_count=2, drawer_count=1, drawer_height=170,
                                     drawer_position="top", drawer_bays=(1, 3), door_count=2, shelf_count=2,
                                     door_style="framed", front_thickness=20, handle_type="knob", **BASE),
    "push_four_bays": dict(width=2400, height=2200, depth=600, plinth_height=80, partition_count=3, door_count=1,
                           drawer_count=2, drawer_bays=(2, 3), shelf_count=3, handle_type="push",
                           shelf_support="fixed"),
    "five_bays_open_back": dict(width=2600, height=2000, depth=450, plinth_height=60, partition_count=4,
                                door_count=1, drawer_count=4, drawer_bays=(3,), shelf_count=2, back_type="none"),
}


def _counts(cabinet: Cabinet) -> list[int]:
    return [cabinet.bay_shelf_count(bay) for bay in range(cabinet.bay_count)]


def _changes():
    """(base cabinet, changed bay, changed cabinet) for every change that touches one bay only."""
    for key, spec in MULTI_BAY.items():
        base = Cabinet(**spec)
        for bay in range(base.bay_count):
            for delta in (-1, 1):
                counts = _counts(base)
                counts[bay] += delta
                if counts[bay] >= 0:
                    yield key, f"shelves{delta:+d}", base, bay, dict(bay_shelves=tuple(counts))
            if base.drawer_count:
                chosen = {b + 1 for b in base.drawer_bay_indices()} ^ {bay + 1}
                change = dict(drawer_bays=tuple(sorted(chosen))) if chosen else dict(drawer_count=0, drawer_bays=())
                yield key, "drawers" + ("-" if bay in base.drawer_bay_indices() else "+"), base, bay, change
            else:
                yield key, "drawers+", base, bay, dict(drawer_count=2, drawer_height=200, drawer_bays=(bay + 1,))


def _params():
    for key, what, base, bay, change in _changes():
        try:
            changed = replace(base, **change)
        except ValueError:
            continue                    # no room for it: refused like in the form
        yield pytest.param(base, bay, changed, id=f"{key}-bay{bay + 1}-{what}")


def _ids(cabinet: Cabinet) -> dict[str, str]:
    return {row.role: row.part_id for row in from_model(fake_model(cabinet), "M1-D1") if row.role}


def _bay(cabinet: Cabinet, bay: int, changed: int) -> dict:
    """What the doors, drawers, shelves and other parts of one bay are, and the holes and fittings they carry.

    A partition shared with the changed bay is left out: pins at the same height on both faces are drilled through
    once and the fixed boards of both bays are jointed to it, so its holes follow both bays."""
    plan = drilling_plan(cabinet)
    ids = _ids(cabinet)
    own = [p for p in cabinet.parts() if p.bay == bay]
    roles = {p.role for p in own}
    left, right = cabinet.bay_uprights(bay)
    shared = set(cabinet.bay_uprights(changed))
    faces = {(role, face) for role, face in ((left, "X+"), (right, "X-")) if role not in shared}
    leaves = [(leaf.role, leaf.label, leaf.hinge_side, leaf.position, leaf.size, cabinet.hinge_upright(leaf))
              for leaf in cabinet.door_leaves() if leaf.bay == bay]
    items = [(f.key, f.kind, f.host, f.solids) for f in fittings(cabinet) if f.host in roles or f.key.split("::")[0]
             in roles]
    # Sizes and places as numbers: a shelf count given per bay writes the same heights with other expression text.
    return {"parts": [(p.role, p.name, p.display_name, p.size, p.position, p.material, p.band_edges, p.grain_axis,
                       ids[p.role]) for p in own],
            "leaves": leaves, "holes": sorted(repr(h) for h in plan.holes if h.role in roles),
            "upright_holes": sorted(repr(h) for h in plan.holes if (h.role, h.face) in faces), "fittings": items}


@pytest.mark.parametrize("base, bay, changed", list(_params()))
def test_changing_one_bay_leaves_the_doors_drawers_and_shelves_of_the_other_bays_alone(base, bay, changed):
    for other in range(base.bay_count):
        if other != bay:
            assert _bay(base, other, bay) == _bay(changed, other, bay), other
    codes = list(_ids(changed).values())
    assert len(codes) == len(set(codes))


def test_every_multi_bay_template_is_covered():
    assert {"open_bookcase", "wardrobe_partition"} <= set(MULTI_BAY)
    assert len(list(_params())) >= 80


@pytest.mark.parametrize("spec", MULTI_BAY.values(), ids=MULTI_BAY)
def test_doors_and_drawers_are_named_after_their_bay(spec):
    cabinet = Cabinet(**spec)
    for leaf in cabinet.door_leaves():
        if leaf.track:                  # sliding doors run across every bay: door_1, door_2 (October 2026)
            assert leaf.role == f"door_{leaf.index + 1}"
            continue
        assert leaf.role == f"door_b{leaf.bay + 1}_{leaf.index + 1}" and leaf.number == leaf.index + 1
        assert leaf.title == f"{tr('Door {number}', number=leaf.number)} ({tr('Bay {number}', number=leaf.bay + 1)})"
        for role in leaf.part_roles():
            assert part_code(role).startswith(f"5{leaf.bay + 1}{leaf.number:02}")
    for bay in range(cabinet.bay_count):
        drawers = [p for p in cabinet.parts() if p.group == "front" and p.role.endswith("_face") and p.bay == bay
                   and cabinet.gap_of(p.role) is None]          # the drawer block (drawers in gaps count from 11)
        assert [p.position[2] for p in drawers] == sorted(p.position[2] for p in drawers)
        for number, face in enumerate(drawers, 1):
            assert face.role == f"drawer_b{bay + 1}_{number}_face" and face.name == f"Drawer_B{bay + 1}_{number}_Face"
            assert part_code(face.role) == f"6{bay + 1}{number:02}"
            assert tr("Bay {number}", number=bay + 1) in face.display_name
            box = [p for p in cabinet.parts() if p.group == "drawer" and p.role.startswith(f"drawer_b{bay + 1}_{number}_")]
            assert sorted(part_code(p.role)[-1] for p in box) == sorted("LRFKM")
    assert not [p for p in cabinet.parts() if re.fullmatch(r"(door|drawer)_\d+.*", p.role)] or cabinet.sliding


def _single_bay():
    for preset in PRESETS:
        cabinet = preset.cabinet()
        if not cabinet.partition_count:
            yield pytest.param(cabinet, id=preset.key)


@pytest.mark.parametrize("cabinet", list(_single_bay()))
def test_a_cabinet_without_partitions_keeps_its_door_and_drawer_numbers(cabinet):
    """Unchanged scheme: door_N from the left (code 5nn), drawer_N from the bottom (6nn, box 7nnX)."""
    # The doors over the spaces of a split and the drawers in them have their own names (door_s_…, drawer_s_…).
    for k, leaf in enumerate((leaf for leaf in cabinet.door_leaves() if not leaf.space), 1):
        assert (leaf.role, leaf.number, leaf.title) == (f"door_{k}", k, tr("Door {number}", number=k))
    faces = [p for p in cabinet.parts() if p.role.endswith("_face") and not p.role.startswith("drawer_s_")]
    assert [p.role for p in faces] == [f"drawer_{k}_face" for k in range(1, len(faces) + 1)]
    assert [part_code(p.role) for p in faces] == [f"6{k:02}" for k in range(1, len(faces) + 1)]


def test_bay_codes_never_meet_another_code():
    cabinet = Cabinet(width=3000, height=2400, depth=600, partition_count=MAX_PARTITIONS, door_count=2,
                      drawer_count=3, drawer_height=150, bay_shelves=(1, 3, 12, 0, 5), filler_left=50,
                      back_type="none", shelf_support="fixed", door_style="framed", front_thickness=20)
    codes = [part_code(p.role) for p in cabinet.parts()]
    assert len(codes) == len(set(codes)) and all(code.isdigit() or code[:-1].isdigit() for code in codes)
    assert part_code("door_b3_2") == "5302" and part_code("door_b3_2_rail_t") == "5302T"
    assert part_code("drawer_b5_10_face") == "6510" and part_code("drawer_b1_2_back") == "7102K"
    assert part_code("door_2") == "502" and part_code("drawer_2_face") == "602"


# ------------------------------------------------------------------------- doors over an appliance niche
FRIDGE = dict(width=600, height=2170, depth=560, plinth_height=100, niche_heights=(1780,), niche_bottom=118,
              niche_front="door", niche_split=700, shelf_count=0)


@pytest.mark.parametrize("above", [0, 1, 2])
def test_the_doors_over_a_niche_keep_their_roles_when_the_doors_above_change(above):
    """door_3 (the lower fridge door) and door_4 stay door_3 and door_4 with 0, 1 or 2 doors above the niche."""
    cabinet = Cabinet(**FRIDGE, door_count=above)
    niche = [leaf for leaf in cabinet.door_leaves() if leaf.niche]
    assert [leaf.role for leaf in niche] == ["door_3", "door_4"]
    assert [leaf.role for leaf in cabinet.door_leaves() if not leaf.niche] == [f"door_{k}" for k in range(1, above + 1)]
    reference = Cabinet(**FRIDGE, door_count=2)
    plan, reference_plan = drilling_plan(cabinet), drilling_plan(reference)
    for role in ("door_3", "door_4"):
        assert next(p for p in cabinet.parts() if p.role == role) == next(p for p in reference.parts() if p.role == role)
        assert sorted(map(repr, plan.for_role(role))) == sorted(map(repr, reference_plan.for_role(role)))
    assert [part_code(leaf.role) for leaf in niche] == ["503", "504"]


def test_hinge_sides_follow_the_place_of_the_bay_not_the_other_bays():
    """Single doors pair up across the cabinet by bay: a bay that gets drawers to the floor turns no door round."""
    spec = dict(width=1800, partition_count=2, drawer_count=3, door_count=1, shelf_count=1, hinge_side="right",
                **BASE)
    sides = {}
    for bays in ((1,), (2,), (3,), (1, 3)):
        cabinet = Cabinet(**spec, drawer_bays=bays)
        sides[bays] = {leaf.bay: leaf.hinge_side for leaf in cabinet.door_leaves()}
    assert sides[(1,)] == {1: "right", 2: "right"} and sides[(2,)] == {0: "left", 2: "right"}
    assert sides[(3,)] == {0: "left", 1: "right"} and sides[(1, 3)] == {1: "right"}
