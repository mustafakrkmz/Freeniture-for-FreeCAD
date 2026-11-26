"""The exploded view: offsets from each cabinet's own centre, parts moved their own way, stable numbers, the settings
text, the PDF (one page per cabinet) and the tab of the outputs."""
from dataclasses import replace
import math

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.services.exploded import (
    ExplodeSettings, PartMove, assembly_steps, cabinet_centre, explode, fitting_offsets, world_offset, world_point,
)

CABINET = Cabinet(door_count=2, drawer_count=1, drawer_height=150)


def parts(cabinet=CABINET, settings=None, code="M1-D1"):
    return {p.role: p for p in explode(cabinet, settings, code)}


def test_every_part_moves_away_from_its_cabinets_centre_and_keeps_its_size():
    exploded = parts()
    centre = cabinet_centre(CABINET)
    assert exploded["left"].offset[0] < 0 < exploded["right"].offset[0]
    assert exploded["bottom"].offset[2] < 0 < exploded["top"].offset[2]
    assert exploded["back"].offset[1] > 0 > exploded["door_1"].offset[1]
    original = {p.role: p for p in CABINET.parts()}
    for role, part in exploded.items():
        assert all(math.isclose(h - lo, s) for lo, h, s in zip(part.low, part.high, original[role].size))
    # A drawer moves as one: its box parts keep their places to each other; its front comes further out.
    box = {exploded[r].offset for r in ("drawer_1_side_l", "drawer_1_side_r", "drawer_1_bottom", "drawer_1_back")}
    assert len(box) == 1 and exploded["drawer_1_face"].offset[1] < exploded["drawer_1_side_l"].offset[1]
    assert all(p.offset == (0.0, 0.0, 0.0) for p in explode(CABINET, ExplodeSettings(0.0)))
    assert centre == pytest.approx(cabinet_centre(replace(CABINET, height=CABINET.height)))


def test_numbers_follow_the_production_ids_and_never_shift_with_another_cabinet():
    numbers = {role: (p.number, p.part_id) for role, p in parts().items()}
    assert numbers["left"] == (1, "M1-D1-01") and numbers["top"] == (4, "M1-D1-04")
    assert sorted(n for n, _ in numbers.values()) == list(range(1, len(numbers) + 1))
    again = {role: (p.number, p.part_id) for role, p in parts(settings=ExplodeSettings(1.5)).items()}
    assert again == numbers                         # pulling further apart never renumbers


def test_a_part_moved_its_own_way_by_xyz_or_by_angle_and_distance():
    settings = ExplodeSettings(0.6).with_part("top", PartMove("xyz", 0, 0, 400))
    settings = settings.with_part("door_1", PartMove("polar", angle=180, elevation=0, distance=300))
    exploded = parts(settings=settings)
    assert exploded["top"].offset == (0, 0, 400) and exploded["top"].custom
    assert exploded["door_1"].offset == pytest.approx((-300, 0, 0), abs=1e-6)
    assert not exploded["left"].custom
    # The settings text opens again the same; "auto" takes a part back to the rule; bad values are refused.
    assert ExplodeSettings.from_json(settings.text()) == settings
    assert "top" not in settings.with_part("top", PartMove()).parts
    assert ExplodeSettings().text() == "" and ExplodeSettings.read("{broken") == ExplodeSettings()
    with pytest.raises(ValueError):
        PartMove("polar", elevation=120)
    with pytest.raises(ValueError):
        ExplodeSettings(9)


def test_offsets_turn_with_the_cabinet_into_the_projects_axes_and_fittings_follow_their_part():
    assert world_offset((100, 0, 5), {"rotation": 90}) == pytest.approx((0, 100, 5))
    assert world_point((100, 0, 0), {"x": 1000, "y": 50, "z": 900, "rotation": 180}) == pytest.approx((900, 50, 900))
    exploded = explode(CABINET, code="M1-D1")
    offsets = fitting_offsets(CABINET, exploded)
    by_role = {p.role: p.offset for p in exploded}
    assert offsets["door_1::handle"] == by_role["door_1"]


def test_the_assembly_order_lists_the_parts_and_their_joints():
    exploded = explode(CABINET, code="M1-D1")
    steps = assembly_steps(CABINET, exploded)
    assert len(steps) == 5 and "minifix" in steps[0][1] and "4" in steps[-1][1]


def test_one_pdf_page_per_cabinet(qt_app, tmp_path):
    fitz = pytest.importorskip("fitz")
    from mobilya.ui.exploded_pdf import ExplodedSheet, write_exploded_pdf
    sheets = [ExplodedSheet("A", CABINET, "M1-D1"),
              ExplodedSheet("B", Cabinet(width=1200, height=2000, partition_count=1, door_count=1, shelf_count=4,
                                         gap_drawers=(1002,)), "M1-D2", ExplodeSettings(1.0))]
    path = write_exploded_pdf(sheets, tmp_path / "exploded.pdf", "Test")
    document = fitz.open(path)
    # A page per cabinet, and after each one a page per kind of its drawers (the drawers' own assembly).
    from mobilya.ui.exploded_pdf import pages_of
    pages = pages_of(sheets)
    assert document.page_count == len(pages) and [p.label for p in pages if not p.drawers] == ["A", "B"]
    assert all(p.drawers for p in pages if p not in sheets) and len(pages) > 2
    # Every part has its balloon, inside the picture's column; the parts list beside it.
    from mobilya.ui.exploded_pdf import paint_sheet
    from mobilya.ui.qt import QImage, QPainter
    image = QImage(1123, 794, QImage.Format.Format_RGB32)
    painter = QPainter(image)
    try:
        drawn = paint_sheet(painter, sheets[1], "Test", 2, 2)
    finally:
        painter.end()
    # A drawer is one numbered item on its cabinet's page (its parts are on its own page).
    from mobilya.ui.exploded_pdf import page_parts
    assert len(drawn["balloons"]) == len(page_parts(sheets[1])[1]) < drawn["parts"] == len(sheets[1].cabinet.parts())
    assert drawn["holes"] > 0 and 0 < drawn["holes_shown"] <= drawn["holes"]       # those turned to the viewer
    layout = drawn["layout"]
    assert layout["view"].right() < layout["table"].left() and layout["steps"].right() < layout["block"].left()


def test_the_tab_lists_the_parts_stores_a_move_and_draws_the_preview(qt_app, tmp_path):
    from mobilya.settings import Settings
    from mobilya.ui.app import MobilyaApp
    from tests.test_gui import fake_project
    window = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=None)
    try:
        tab = window.exploded
        assert tab.table.rowCount() == 0
        fake_project(window)
        model = tab.model()
        assert tab.table.rowCount() == len(Cabinet(**model["parameters"]).parts())
        sent, drawn = [], []
        window._dispatch = lambda kind, payload: sent.append((kind, payload)) or True
        window.view_hooks["exploded"] = lambda document, cabinets: drawn.append(cabinets)
        tab.table.selectRow(0)
        tab.mode.setCurrentIndex(tab.mode.findData("xyz"))
        for box, value in zip(tab.values, (0, 0, 250)):
            box.setValue(value)
        assert tab.apply_part()
        kind, payload = sent[-1]
        assert kind == "explode" and payload["name"] == model["name"]
        assert ExplodeSettings.from_json(payload["settings"]).parts[tab._parts[0].role].offset() == (0, 0, 250)
        window.document = "Doc"
        tab.preview.setChecked(True)
        assert drawn and len(drawn[-1]) == len(window.project["cabinets"])
        tab.preview.setChecked(False)
        assert drawn[-1] is None
    finally:
        window.panel.close()
        window.outputs.close()


@pytest.fixture(scope="module")
def qt_app():
    from mobilya.ui.qt import QApplication
    return QApplication.instance() or QApplication([])


def test_the_holes_move_with_their_part_and_the_plan_stays_as_it_is():
    from mobilya.domain.drilling import drilling_plan
    from mobilya.services.exploded import exploded_holes
    plan = drilling_plan(CABINET)
    exploded = explode(CABINET, ExplodeSettings(1.0))
    holes = exploded_holes(CABINET, exploded)
    assert len(holes) == sum(1 for h in plan.holes if not h.optional)
    assert len(exploded_holes(CABINET, exploded, optional=True)) == len(plan.holes)
    by_role = {p.role: p for p in exploded}
    original = {p.role: p for p in CABINET.parts()}
    hole, drilled = holes[0], next(h for h in plan.holes if not h.optional)
    expected = [original[hole.role].position[i] + drilled.origin[i] + by_role[hole.role].offset[i] for i in range(3)]
    assert hole.centre == pytest.approx(expected)
    assert drilling_plan(CABINET).holes == plan.holes              # only read
    # Holes that meet in a joint share a colour: a minifix bolt and its housing, the two ends of a dowel.
    families = {(h.purpose, h.family) for h in holes}
    assert ("cam_bolt", "minifix") in families and ("cam_housing", "minifix") in families
    assert ("dowel_edge", "dowel") in families and ("dowel_face", "dowel") in families


def test_the_tab_picture_follows_the_values_before_they_are_applied(qt_app, tmp_path):
    from mobilya.settings import Settings
    from mobilya.ui.app import MobilyaApp
    from tests.test_gui import fake_project
    window = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=None)
    try:
        fake_project(window)
        tab = window.exploded
        assert tab.canvas.sheet is not None and tab.canvas.sheet.holes
        tab.table.selectRow(0)
        role = tab._parts[0].role
        tab.mode.setCurrentIndex(tab.mode.findData("xyz"))
        tab.values[2].setValue(333)
        assert tab.canvas.highlight == role
        assert tab.canvas.sheet.settings.parts[role].offset() == (tab.values[0].value(), tab.values[1].value(), 333)
        tab.factor.setValue(1.5)
        assert tab.canvas.sheet.settings.factor == 1.5 and tab.settings_of(tab.model()).factor != 1.5   # not stored
        tab.holes.setChecked(False)
        assert not tab.canvas.sheet.holes and not tab.preview_data()[0]["holes"]
        # Without FreeCAD the 3D preview says why; with it, the 3D view comes forward.
        messages = []
        window._message = lambda text, ok=True, **_: messages.append(text)
        assert not tab.show_preview(True) and messages
        calls = []
        window.document = "Doc"
        window.view_hooks.update(exploded=lambda document, cabinets: True, show_3d=lambda: calls.append("3d"))
        assert tab.show_preview(True) and calls == ["3d"]
    finally:
        window.panel.close()
        window.outputs.close()
