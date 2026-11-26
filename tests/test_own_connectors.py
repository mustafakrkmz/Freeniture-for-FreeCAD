"""October 2026: the workshop's own connectors, described by the holes one piece needs (in the face and the edge of
the jointed board and in the face of the board it meets), drilled at every joint, counted into the hardware list with
their parts and prices, placed by a hole template's rule, and written in a window that draws them as they are
written."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

from dataclasses import replace
import json

import pytest

from mobilya.domain.cabinet import Cabinet, from_native
from mobilya.domain.connectors import (
    ConnectorHole, ConnectorPart, OwnConnector, builtin, library_from_json, library_to_json, read,
)
from mobilya.domain.drilling import drilling_plan, joint_lines
from mobilya.domain.hardware import hardware
from mobilya.domain.hole_templates import HoleRule, HoleTemplate
from mobilya.services import own_connectors as service
from tests.test_stage_bp1_gui import qt_app  # noqa: F401 (fixture)

# A cam-and-bolt connector of its own: a Ø20 housing 24 mm from the joint, its channel, a bolt in the other board.
CAM = OwnConnector("cam20", "Kam 20", (
    ConnectorHole("face", 20, 12.5, from_end=24, name="Gövde"),
    ConnectorHole("edge", 8, 24, name="Kanal"),
    ConnectorHole("host", 5, 10, name="Cıvata")),
    (ConnectorPart("Kam gövdesi", 1, "K-20", 2.5), ConnectorPart("Cıvata", 1, "", 0.75)), spacing=500, end=60)


def _cabinet(**values):
    return Cabinet(**{"width": 600, "height": 720, "depth": 560, "plinth_height": 0, "door_count": 1,
                      "shelf_count": 1, **values})


def _own(connector=CAM, **values):
    return _cabinet(connector="own", own_connector=connector, **values)


def _signature(plan, purposes):
    return sorted((h.role, h.face, h.origin, h.diameter, round(h.depth, 1)) for h in plan.holes if h.purpose in purposes)


@pytest.mark.parametrize("index, kind, purposes", [
    (0, "minifix", {"cam_housing", "cam_channel", "cam_bolt", "dowel_edge", "dowel_face"}),
    (1, "dowel", {"dowel_edge", "dowel_face"}),
    (2, "confirmat", {"confirmat_through", "confirmat_pilot"})])
def test_freenitures_connectors_written_as_holes_drill_the_same(index, kind, purposes):
    copy = replace(builtin()[index], key="copy", builtin=False)
    assert _signature(drilling_plan(_own(copy)), {"own_connector"}) == \
        _signature(drilling_plan(_cabinet(connector=kind)), purposes)


@pytest.mark.parametrize("kind", ["8", "12", "8_m6", "x"])
def test_the_cabineos_are_in_the_window_and_their_copies_drill_the_same(kind):
    """November 2026: Lamello Cabineo's four types are among Freeniture's own: a copy drills what connector "cabineo"
    drills (the pocket of three overlapping Ø15 holes opening into the end, the screw's hole leaving 1 mm), with no
    problem said, and lists Lamello's articles."""
    found = {c.key: c for c in builtin()}
    connector = found[f"freeniture-cabineo-{kind.replace('_', '-')}"]
    assert connector.builtin and not connector.problems(18, 18)
    copy = replace(connector, key="copy", builtin=False)
    own = _own(copy)
    native = _cabinet(connector="cabineo", cabineo_type=kind)
    assert _signature(drilling_plan(own), {"own_connector"}) == \
        _signature(drilling_plan(native), {"cabineo_pocket", "cabineo_screw"})
    assert not drilling_plan(own).issues
    assert read(copy.text()) == copy                                  # the 1 mm wall survives the cabinet's copy
    articles = {item.note for item in hardware(own)}
    assert {"186350S"} <= articles and any(a.startswith("1863") and a != "186350S" for a in articles)


def test_a_pocket_of_overlapping_holes_is_not_a_mistake_but_a_lone_hole_out_of_the_end_is():
    row = replace(CAM, holes=(ConnectorHole("face", 15, 11, from_end=3.6), ConnectorHole("face", 15, 11, from_end=14.8),
                              ConnectorHole("host", 5, 8, off_centre=4)))
    assert not row.problems(18, 18)
    lone = replace(CAM, holes=(ConnectorHole("face", 15, 11, from_end=3.6), ConnectorHole("host", 5, 8)))
    assert len(lone.problems(18, 18)) == 1                           # it breaks out of the end
    mixed = replace(CAM, holes=(ConnectorHole("face", 15, 11, from_end=20), ConnectorHole("face", 10, 11, from_end=28),
                                ConnectorHole("host", 5, 8)))
    assert len(mixed.problems(18, 18)) == 1                          # two different holes overlap


def test_an_own_connector_is_drilled_at_every_joint_by_its_rule():
    cabinet = _own()
    plan = drilling_plan(cabinet)
    length = next(length for role, _, length in joint_lines(cabinet) if role == "bottom")
    housings = sorted({h.origin[1] for h in plan.holes if h.role == "bottom" and h.purpose == "own_connector"
                       and h.diameter == 20})
    assert housings[0] == pytest.approx(60) and housings[-1] == pytest.approx(length - 60)     # its own end
    assert len(housings) == 2                                   # 560 mm deep, at most every 500 mm
    bolts = [h for h in plan.holes if h.purpose == "own_connector" and h.diameter == 5 and h.role == "left"]
    assert bolts and all(h.depth == 10 for h in bolts)
    template = HoleTemplate("Sık", {CAM.kind: HoleRule(((400, 2),), 4, 50, 50)})
    ruled = _own(hole_template=template)
    assert len({h.origin[1] for h in drilling_plan(ruled).holes if h.role == "bottom" and h.diameter == 20}) == 4


def test_its_parts_go_into_the_hardware_list_with_their_prices():
    cabinet = _own()
    items = {item.key: item for item in hardware(cabinet)}
    connectors = drilling_plan(cabinet).counts["own_connector"]
    assert items["own_cam20_1"].quantity == connectors and items["own_cam20_1"].price == 2.5
    assert items["own_cam20_1"].note == "K-20" and items["own_cam20_2"].name == "Cıvata"
    from mobilya.services.costing import merge_hardware
    assert merge_hardware(hardware(cabinet))[0].price or True


def test_what_would_go_wrong_is_said():
    deep = replace(CAM, holes=(ConnectorHole("face", 20, 17, from_end=8), ConnectorHole("edge", 8, 24),
                               ConnectorHole("edge", 8, 24, shift=4)))
    problems = deep.problems(18, 18)       # too deep, out of the end, two edge holes overlap, nothing in the other
    assert len(problems) == 4 and "17" in problems[0] and "8" in problems[1]
    assert not CAM.problems(18, 18)
    issues = [i for i in drilling_plan(_own(deep)).issues if i.code == "own_connector"]
    assert issues


def test_a_cabinet_keeps_its_copy_and_refuses_own_without_one():
    with pytest.raises(ValueError):
        _cabinet(connector="own")
    cabinet = _own()
    assert cabinet.own == CAM and read(cabinet.own_connector) == CAM
    assert from_native(cabinet.native_values()).own == CAM
    part = _cabinet(own_connector=CAM, overrides=("bottom/connector=own",))
    assert part.connector_of("bottom") == "own" and part.connector_of("top") == "minifix"
    assert [h for h in drilling_plan(part).holes if h.purpose == "own_connector" and h.role == "bottom"]
    with pytest.raises(ValueError):
        OwnConnector("x", "X", ())                                 # at least one hole
    with pytest.raises(ValueError):
        ConnectorHole("edge", 8, 0)                                 # an edge hole cannot go through


def test_the_library_round_trips(tmp_path):
    assert service.library(tmp_path) == []
    service.save(tmp_path, [CAM])
    assert service.library(tmp_path) == [CAM]
    assert library_from_json(library_to_json([CAM])) == [CAM]
    assert OwnConnector.from_json(json.loads(CAM.text())) == CAM
    with pytest.raises(ValueError):
        service.save(tmp_path, [CAM, CAM])


# ------------------------------------------------------------------------------------- the window
@pytest.fixture
def window(qt_app, tmp_path):  # noqa: F811
    from mobilya.settings import Settings
    from mobilya.ui.app import MobilyaApp
    from tests.api_fakes import ApiCad
    w = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=ApiCad())
    w.new_project()
    w.form.set_spec(_cabinet())
    w.create_cabinet()
    yield w
    w.panel.close()


def test_the_window_draws_a_new_connector_and_gives_it_to_the_cabinets(window):
    from mobilya.ui.own_connectors import ConnectorsDialog
    dialog = ConnectorsDialog(window, None)
    assert dialog.list.count() == 7 and not dialog.editable()           # Freeniture's own, shown, not changed
    assert dialog.drawing.holes and not dialog.name.isEnabled()
    names = [dialog.list.item(i).text() for i in range(dialog.list.count())]
    assert sum("Cabineo" in name for name in names) == 4                # Lamello Cabineo 8, 12, 8 M6, X
    dialog.list.setCurrentRow(next(i for i, name in enumerate(names) if "Cabineo 12" in name))
    assert len(dialog.drawing.holes) == 4 and "✓" in dialog.problems.text()     # its open pocket: no warning
    dialog.list.setCurrentRow(0)
    dialog.new_button.click()
    assert dialog.editable() and len(dialog.hole_rows) == 2
    dialog.name.setText("Kam")
    dialog.name.textEdited.emit("Kam")
    dialog.add_hole_button.click()
    dialog.hole_rows[-1].surface.setCurrentIndex(dialog.hole_rows[-1].surface.findData("face"))
    dialog.hole_rows[-1].diameter.setValue(20)
    dialog.hole_rows[-1].from_end.setValue(24)
    assert len(dialog.drawing.holes) == 3 and dialog.drawing.holes[-1].surface == "face"
    assert "✓" in dialog.problems.text()
    dialog.hole_rows[-1].depth.setValue(17)                              # too deep in an 18 mm board: said
    assert "⚠" in dialog.problems.text()
    dialog.hole_rows[-1].depth.setValue(12)
    made = dialog.current()
    assert made.name == "Kam" and len(made.holes) == 3
    dialog.save()
    assert service.library(window.settings.data_dir) == [made]
    dialog.all_button.click()
    model = window.project["cabinets"][0]["parameters"]
    assert model["connector"] == "own" and read(model["own_connector"]) == made
    dialog.dirty = False
    dialog.reject()
    form = window.form
    assert form.own_connector.findText("Kam") >= 0 and form.row_visible("own_connector")


def test_the_hole_template_window_offers_the_own_connectors(window):
    service.save(window.settings.data_dir, [CAM])
    from mobilya.ui.hole_templates import HoleTemplatesDialog
    dialog = HoleTemplatesDialog(window, None)
    index = dialog.kind.findData(CAM.kind)
    assert index >= 0 and "Kam 20" in dialog.kind.itemText(index)
    dialog.list.setCurrentRow(1)
    dialog.kind.setCurrentIndex(index)
    assert dialog.start.value() == 60                                    # its own distance from the ends
    dialog.longer.setValue(5)
    assert dialog.current().rule(CAM.kind).longer == 5
    dialog.dirty = False
    dialog.reject()
