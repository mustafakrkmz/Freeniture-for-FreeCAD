"""The Cutter Manager (November 2026): the cutter library's kinds and edges, cutters read from DXF drawings, profile
cutters in the Formniture designs and the machine programs, edge profiles milled with the library's edge cutters, and
the dialogs."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

from dataclasses import replace
import math

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.errors import FurnitureError
from mobilya.services import cutters as C
from mobilya.services import overrides as ov
from mobilya.services.cutter_dxf import CutterDxfError, cutter_dxf, cutter_from_segments, read_segments
from mobilya.services.drilling_export import DrilledCabinet, cabinet_jobs
from mobilya.services.gcode import generate, simulate, validate
from mobilya.services.machining import DEFAULT_PROFILE, MachineProfile, Tool

OGEE = Tool(40, "profile", 38.0, 16000, 3000.0, 800.0, 6.0, name="Ogee 38",
            profile=((6.35, 0.0), (8.0, 3.0), (11.0, 4.5), (14.0, 6.0), (17.0, 9.0), (19.0, 12.0)))
LIBRARY = replace(DEFAULT_PROFILE, tools=DEFAULT_PROFILE.tools + C.standard_cutters(DEFAULT_PROFILE) + (OGEE,))


@pytest.fixture(autouse=True)
def english():
    from mobilya import i18n
    before = i18n.language()
    i18n.set_language("en")
    yield
    i18n.set_language(before)
    C.register(DEFAULT_PROFILE)                 # no named cutters left for the other tests


# ------------------------------------------------------------------------------------------------ the library
def test_every_kind_has_its_cutting_edge_and_the_library_is_kept_with_the_profile():
    profile = LIBRARY.check()
    kinds = {t.kind for t in profile.tools}
    assert kinds == {"endmill", "drill", "vbit", "ballnose", "chamfer", "roundover", "cove", "profile"}
    for tool in profile.tools:
        edge = C.edge(tool)
        assert len(edge) >= 2 and all(b[1] >= a[1] for a, b in zip(edge, edge[1:])), tool.kind
        assert max(r for r, _ in edge) <= tool.diameter / 2 + 1e-6 and not C.tool_problem(tool)
    roundover = C.edge_cutter(profile, "roundover", 6.0)
    assert roundover.radius == 6 and C.edge(roundover)[0] == (6.35, 0.0) and C.edge(roundover)[-1][0] == 12.35
    cove = C.edge_cutter(profile, "cove", 8.0)
    edge = C.edge(cove)
    assert edge[-1] == (14.35, 8.0) and C.edge_placement(cove, 8.0) == (0.0, 8.0) or edge[1][0] == 6.35
    assert C.edge_cutter(profile, "chamfer", 3.0).kind == "chamfer"
    assert C.edge_cutter(DEFAULT_PROFILE, "chamfer", 3.0).number == 7          # the V90 does a 45° chamfer
    assert C.edge_cutter(DEFAULT_PROFILE, "roundover", 6.0) is None
    again = MachineProfile.from_json(profile.to_json())
    assert again == profile and again.tools[-1].profile == OGEE.profile
    assert not C.standard_cutters(profile)                                   # nothing usual is missing now


@pytest.mark.parametrize("tool, problem", [
    (replace(OGEE, name=""), "needs a name"),
    (replace(OGEE, name='Ogee "38"'), "no quotes"),
    (replace(OGEE, profile=((5.0, 0.0), (25.0, 4.0))), "inside its diameter"),
    (Tool(9, "roundover", 10.0, 1, 1, 1, 1, radius=6.0, tip=12.7), "wider than its diameter"),
    (Tool(9, "endmill", 6.0, 1, 1, 1, 1, radius=4.0), "corner radius"),
])
def test_a_cutter_that_cannot_be_is_refused_with_its_reason(tool, problem):
    assert problem in C.tool_problem(tool)
    with pytest.raises(FurnitureError, match="T9|T40"):
        replace(DEFAULT_PROFILE, tools=DEFAULT_PROFILE.tools + (tool,)).check()


def test_two_profile_cutters_of_one_name_are_refused():
    with pytest.raises(FurnitureError, match="same name"):
        replace(DEFAULT_PROFILE, tools=DEFAULT_PROFILE.tools + (OGEE, replace(OGEE, number=41, name="ogee 38"))).check()


# ------------------------------------------------------------------------------------------------ DXF
@pytest.mark.parametrize("tool, kind", [
    (Tool(1, "vbit", 32.0, 1, 1, 1, 1, 90.0), "vbit"),
    (Tool(1, "ballnose", 12.0, 1, 1, 1, 1), "ballnose"),
    (Tool(1, "endmill", 12.0, 1, 1, 1, 1, shank=8.0), "endmill"),
    (OGEE, "profile"),
    (Tool(1, "cove", 28.7, 1, 1, 1, 1, radius=8.0, tip=12.7), "profile"),
])
def test_a_cutter_drawn_in_a_dxf_reads_back_as_the_same_cutter(tool, kind):
    segments, warnings = read_segments(cutter_dxf(tool))
    drawing = cutter_from_segments(segments)
    assert drawing.kind == kind and not warnings
    assert drawing.diameter == pytest.approx(tool.diameter, abs=0.05)
    if kind == "vbit":
        assert drawing.angle == 90
    for r, h in C.edge(tool):                       # the edge read back follows the cutter's own (its outside)
        if h <= drawing.length and not (h < 1e-6 and r < drawing.edge[0][0]):
            assert min(math.dist((r, h), p) for p in _dense(drawing.edge)) < 0.1


def _dense(edge, step=0.05):
    points = []
    for (r0, h0), (r1, h1) in zip(edge, edge[1:]):
        count = max(1, int(math.dist((r0, h0), (r1, h1)) / step))
        points += [(r0 + (r1 - r0) * k / count, h0 + (h1 - h0) * k / count) for k in range(count + 1)]
    return points


def _dxf(entities: str, units: int = 4) -> str:
    return (f"0\nSECTION\n2\nHEADER\n9\n$INSUNITS\n70\n{units}\n0\nENDSEC\n0\nSECTION\n2\nENTITIES\n{entities}"
            "0\nENDSEC\n0\nEOF\n")


def _lwpolyline(points, bulges=None, closed=True) -> str:
    rows = ["0", "LWPOLYLINE", "8", "0", "90", str(len(points)), "70", "1" if closed else "0"]
    for i, (x, y) in enumerate(points):
        rows += ["10", f"{x}", "20", f"{y}"]
        if bulges and bulges[i]:
            rows += ["42", f"{bulges[i]}"]
    return "\n".join(rows) + "\n"


def test_half_a_drawn_cutter_with_an_arc_upside_down_in_inches():
    # half a ball nose Ø12 beside its axis at x = 10 (inches: 0.236" radius), drawn standing on its shank
    r = 6.0 / 25.4
    tip = 2.0
    half = [(10.0, tip), (10.0 + r, tip - r), (10.0 + r, tip - 1.0), (10.0, tip - 1.0)]
    text = _dxf(_lwpolyline(half, [math.tan(math.pi / 8) * -1, 0, 0, 0]), units=1)
    segments, _ = read_segments(text)
    drawing = cutter_from_segments(segments, upside_down=True)
    assert drawing.kind == "ballnose" and drawing.diameter == pytest.approx(12.0, abs=0.05)
    assert any("axis" in w for w in drawing.warnings)
    with pytest.raises(CutterDxfError):
        read_segments(_dxf(""))
    with pytest.raises(CutterDxfError):
        read_segments("not a dxf\nat all\n")


# ------------------------------------------------------------------------------------------------ Formniture
def test_a_profile_cutter_of_the_library_cuts_a_formniture_design_and_reaches_the_machine():
    from formniture.domain.build import build
    from formniture.domain.design import parse
    with pytest.raises(ValueError, match="no profile cutter called Ogee 38"):
        C.register(DEFAULT_PROFILE)
        parse('design frame=70; line tool="Ogee 38" depth=10')
    C.register(LIBRARY)
    design = parse('design frame=70; line tool="ogee 38" depth=10')
    assert design.passes[0].tool == "Ogee 38" and 'tool="Ogee 38"' in design.text()
    machining = build(design, 400, 700, 19)
    assert machining.depth_at("A", 70, 300) == pytest.approx(10.0)
    assert 0 < machining.depth_at("A", 70 + 9, 300) < 10.0                   # the ogee's slope
    with pytest.raises(ValueError, match="cuts only 12"):
        build(parse('design frame=70; line tool="Ogee 38" depth=14'), 400, 700, 19)
    cabinet = ov.change(Cabinet(door_count=2), [("door_1", "design", design.text())])
    job = next(j for j in cabinet_jobs([DrilledCabinet.of("K", cabinet)]) if j.designs)
    program = generate(job, LIBRARY)
    assert validate(job, LIBRARY, program.text).ok and 40 in program.tools
    missing = generate(job, DEFAULT_PROFILE)
    assert any("profile cutter Ogee 38" in w for w in missing.warnings)


# ------------------------------------------------------------------------------------------------ edge profiles
def test_edge_profiles_are_milled_by_the_librarys_edge_cutters_outside_the_edge():
    cabinet = ov.change(Cabinet(door_count=2), [("door_1", "design", "design frame=70 edge=roundover:3; pocket "
                                                                     "tool=E12 depth=4")])
    job = next(j for j in cabinet_jobs([DrilledCabinet.of("K", cabinet)]) if j.profiles)
    plain = generate(job, DEFAULT_PROFILE)
    assert len([w for w in plain.warnings if "Roundover" in w]) == 4 and "PROFILE_EDGE" not in plain.text
    program = generate(job, LIBRARY)
    check = validate(job, LIBRARY, program.text)
    assert check.ok and not program.warnings
    roundover = C.edge_cutter(LIBRARY, "roundover", 3.0)
    edges = [m for m in check.moves if m.op == "PROFILE_EDGE" and m.kind == "feed" and m.start[:2] != m.end[:2]]
    assert len(edges) == 4 and {m.tool for m in edges} == {roundover.number}
    xs = sorted({round(m.start[0], 3) for m in edges if abs(m.start[0] - m.end[0]) < 1e-6})
    assert xs == [-6.35, round(job.width + 6.35, 3)] and all(abs(m.start[2] + 3) < 1e-6 for m in edges)


# ------------------------------------------------------------------------------------------------ the dialogs
@pytest.fixture
def qt(qt_app):  # noqa: F811
    return qt_app


from tests.test_stage_bp1_gui import qt_app  # noqa: E402,F401 (fixture)


def test_the_cutter_manager_lists_shows_reads_a_dxf_and_saves(qt, tmp_path):
    from mobilya.ui.tool_manager import ToolManager
    manager = ToolManager(DEFAULT_PROFILE)
    try:
        headings = [manager.list.item(i).text() for i in range(manager.list.count())
                    if manager.list.item(i).data(0x0100) is None]
        assert headings == ["End mills", "V cutters", "Ball noses", "Drills"]
        assert manager.add_standard() == 11 and manager.add_standard() == 0
        (tmp_path / "ogee.dxf").write_text(cutter_dxf(OGEE))
        tool = manager.import_dxf(tmp_path / "ogee.dxf", "Ogee 38")
        assert tool.kind == "profile" and manager.current() == tool and manager.preview.tool == tool
        assert not manager.fields["angle"].isVisibleTo(manager) and manager.fields["tip"].isVisibleTo(manager)
        manager.fields["diameter"].setValue(40.0)
        assert manager.current().diameter == 40.0 and "Ø40" in manager.list.currentItem().text()
        manager.name.setText("")
        manager.name.textEdited.emit("")
        assert "needs a name" in manager.status.text()
        assert not manager.save() and "needs a name" in manager.status.text()
        manager.name.setText("Ogee 38")
        manager.name.textEdited.emit("Ogee 38")
        copy = manager.duplicate()
        assert copy.name == "Ogee 38 (2)" and copy.number == max(t.number for t in manager.tools)
        manager.delete()
        manager._fill(next(i for i, t in enumerate(manager.tools) if t.name == "Ogee 38"))
        manager.save_dxf(tmp_path / "back.dxf")
        assert cutter_from_segments(read_segments((tmp_path / "back.dxf").read_text())[0]).kind == "profile"
        assert manager.save()
        assert any(t.name == "Ogee 38" for t in manager.profile.tools) and len(manager.profile.tools) == 20
    finally:
        manager.close()
        manager.deleteLater()


def test_the_cutter_preview_draws_every_kind(qt):
    from mobilya.ui.cutter_preview import CutterPreview
    preview = CutterPreview()
    preview.resize(420, 220)
    for tool in LIBRARY.tools:
        preview.set_tool(tool)
        image = preview.grab().toImage()
        steel = sum(1 for x in range(0, 420, 3) for y in range(0, 220, 3)
                    if image.pixelColor(x, y).blue() > image.pixelColor(x, y).red() + 25)
        assert steel > 20, tool.label
        if tool.kind != "drill":
            assert preview.words and ("deep" in preview.words or "edge profile" in preview.words), tool.label
    preview.deleteLater()


def test_the_machine_profile_keeps_a_profile_cutter_and_opens_the_manager(qt, monkeypatch):
    from mobilya.ui import tool_manager
    from mobilya.ui.machine_dialog import MachineDialog
    dialog = MachineDialog(replace(DEFAULT_PROFILE, tools=DEFAULT_PROFILE.tools + (OGEE,)))
    try:
        assert dialog.collect().tools[-1] == OGEE
        monkeypatch.setattr(tool_manager, "edit_cutters", lambda profile, parent=None: LIBRARY)
        assert dialog.open_cutters() and dialog.collect().tools == LIBRARY.tools
    finally:
        dialog.close()
        dialog.deleteLater()


def test_formniture_offers_the_machines_cutters_and_opens_the_manager(qt, tmp_path, monkeypatch):
    from mobilya.services.preferences import Preferences
    from mobilya.ui import tool_manager
    from formniture.ui.panel import FormniturePanel
    Preferences(tmp_path).set("machine_profile", LIBRARY.to_json())
    C.register(LIBRARY)
    panel = FormniturePanel(tmp_path)
    try:
        texts = [panel.tool.itemText(i) for i in range(panel.tool.count())]
        assert texts[0].startswith("E6  —  T1") and any(t.startswith("Ogee 38  —  T40") for t in texts)
        panel.add_pass("line")
        panel.tool.setCurrentIndex(next(i for i, t in enumerate(texts) if t.startswith("Ogee 38")))
        assert panel.tool_code() == "Ogee 38"
        panel._pass_changed()
        assert panel.design.passes[-1].tool == "Ogee 38" and panel.tool_preview.tool.name == "Ogee 38"
        saved = []
        panel.profile_saver = saved.append
        monkeypatch.setattr(tool_manager, "edit_cutters", lambda profile, parent=None: replace(profile, tools=profile.tools[:-1]))
        assert panel.open_cutter_manager() and saved and not any(t.name == "Ogee 38" for t in saved[0].tools)
    finally:
        panel.close()
        panel.deleteLater()
