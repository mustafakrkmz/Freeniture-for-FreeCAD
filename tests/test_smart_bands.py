"""November 2026: smart edge banding: the edges people see are banded, the hidden ones left bare."""
import os
from dataclasses import asdict, replace

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.overrides import Override
from mobilya.domain.presets import PRESETS_BY_KEY as P
from mobilya.services import smart_bands as sb

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def shown(cabinet, **kwargs):
    return {found.role: set(found.shown) for found in sb.plan(cabinet, **kwargs)}


def hidden(cabinet, **kwargs):
    return {found.role: {(a, e): why for a, e, why in found.hidden} for found in sb.plan(cabinet, **kwargs)}


def test_fronts_drawers_and_the_carcass():
    cabinet = P["kitchen_drawer_base"].cabinet()
    seen, why = shown(cabinet), hidden(cabinet)
    all_four = {("X", "min"), ("X", "max"), ("Z", "min"), ("Z", "max")}
    assert seen["drawer_1_face"] == all_four                     # a drawer front: all four
    assert seen["drawer_1_side_l"] == {("Z", "max")}             # its box: the top edges only
    assert why["drawer_1_side_l"][("Y", "min")] == "drawer"      # behind its own front
    assert why["drawer_1_side_l"][("Z", "min")] == "under"
    assert seen["left"] == {("Y", "min")} and why["left"][("Y", "max")] == "wall"
    assert why["left"][("Z", "min")] == "floor" and why["left"][("Z", "max")] == "covered"   # the top over it
    assert seen["top"] == {("Y", "min"), ("X", "min"), ("X", "max")}
    assert seen["plinth"] == set()                               # under the bottom, between the sides, on the floor
    assert "back" not in seen and "drawer_1_bottom" not in seen  # thin boards are left as they are
    door = shown(P["kitchen_base"].cabinet())
    assert door["door_1"] == all_four and door["shelf_01"] == {("Y", "min")}   # a shelf's front behind the door
    flap = replace(P["kitchen_wall"].cabinet(), hinge_side="top", door_count=1)
    assert shown(flap)["door_1"] == all_four                     # a flap too


def test_a_hung_cabinet_shows_its_undersides_and_a_worktop_hides_the_tops():
    wall = P["kitchen_wall"].cabinet()
    assert ("Z", "min") not in shown(wall)["left"]
    assert ("Z", "min") in shown(replace(wall, hung=True))["left"]     # seen from below
    inside = Cabinet(top_mount="inside")
    assert ("Z", "max") in shown(inside)["left"]                 # the top between the sides: their top edges show
    assert hidden(replace(inside, worktop_thickness=38))["left"][("Z", "max")] == "worktop"


def test_the_back_edges_show_on_a_cabinet_without_a_back():
    bookcase = P["open_bookcase"].cabinet()
    assert bookcase.back_type == "none"
    assert shown(bookcase)["shelf_b1_01"] == {("Y", "min"), ("Y", "max")}
    assert shown(bookcase, wall=True)["shelf_b1_01"] == {("Y", "min")}
    # free-standing: the top's back edge is still hidden, by the nailed-on back over it (thin boards hide too)
    assert hidden(P["carcass"].cabinet(), wall=False)["top"][("Y", "max")] == "covered"


def test_cabinets_side_by_side_hide_the_ends_that_touch():
    cabinet = P["carcass"].cabinet()
    params = asdict(cabinet)
    here = {"name": "A", "parameters": params, "placement": {"x": 0, "y": 0, "z": 0, "rotation": 0}}
    beside = {"name": "B", "parameters": params, "placement": {"x": cabinet.width, "y": 0, "z": 0, "rotation": 0}}
    far = {"name": "C", "parameters": params, "placement": {"x": -3 * cabinet.width, "y": 0, "z": 0, "rotation": 0}}
    turned = {"name": "D", "parameters": params, "placement": {"x": 0, "y": 0, "z": 0, "rotation": 30}}
    boxes = sb.neighbour_boxes(here, [here, beside, far, turned])
    top = hidden(cabinet, neighbours=boxes)["top"]
    assert top[("X", "max")] == "covered" and ("X", "min") in shown(cabinet, neighbours=boxes)["top"]


@pytest.mark.parametrize("key", sorted(P))
def test_the_changes_band_exactly_what_shows(key):
    for cabinet in (P[key].cabinet(), replace(P[key].cabinet(), hung=True)):
        plans = sb.plan(cabinet)
        found = sb.changes(cabinet, plans)
        done = replace(cabinet, overrides=cabinet.overrides + tuple(Override(*c) for c in found if c[2] is not None))
        parts = {p.role: p for p in done.parts()}
        for plan in plans:
            assert sorted(parts[plan.role].banded_ends()) == sorted(set(plan.shown) - set(plan.left_out)), plan.role
        again = sb.changes(done, sb.plan(done))                  # once is enough: the same exceptions again
        assert {tuple(c) for c in again} <= {(o.role, o.key, o.value) for o in done.overrides}


def test_no_exception_where_the_rule_already_bands_so():
    cabinet = P["kitchen_base"].cabinet()
    assert sb.changes(cabinet, sb.plan(cabinet)) == [("plinth", "band_long", 0)]
    banded = replace(cabinet, overrides=(Override("shelf_01", "band_short", 2),))
    assert ("shelf_01", "band_short", None) in sb.changes(banded, sb.plan(banded))   # back to the rule: unmarked
    hung = replace(P["kitchen_wall"].cabinet(), hung=True, top_mount="inside")
    sides = {c[:2]: c[2] for c in sb.changes(hung, sb.plan(hung)) if c[0] == "left"}
    assert sides.get(("left", "band_short"), None) in (None, 2)            # both top and bottom edges show


class _Controller:
    def __init__(self, overrides=()):
        from mobilya.services.edge_bands import EdgeBand
        from mobilya.services.materials import Catalog
        self.catalog = Catalog(edge_bands=[EdgeBand("EB1", "Beyaz", default=True)])
        self.overrides = overrides
        self.changes = []

    def _selected_model(self):
        return {"name": "C1", "label": "Alt dolap", "parameters": {"shelf_count": 2, "overrides": self.overrides}}

    def set_catalog(self, catalog):
        self.catalog = catalog

    def change_parts(self, changes, title="Change part"):
        self.changes.append((changes, title))
        return True


def test_the_button_changes_the_cabinet_in_one_step():
    from mobilya.ui.qt import QApplication
    QApplication.instance() or QApplication([])
    from mobilya.ui.edge_band_dialog import EdgeBandPage
    controller = _Controller((Override("shelf_01", "band_short", 2),))
    page = EdgeBandPage(controller)
    page.pending["shelf_02"] = (2, 2, "EB1")
    assert not page.smart() and not controller.changes          # waiting changes first
    page.pending.clear()
    assert page.smart()
    changes, title = controller.changes[-1]
    assert title == "Smart edge banding" and ("shelf_01", "band_short", None) in changes
    assert len(controller.changes) == 1
    page.close()
