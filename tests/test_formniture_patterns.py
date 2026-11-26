"""November 2026: Formniture's repeated lines (frames inwards and outwards), the groove spacing in sight, and the
workshop's own patterns from a DXF, placed by parameters, kept in the library and with the documents."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from formniture.domain import motifs, paths as P
from formniture.domain.build import build
from formniture.domain.design import parse
from formniture.services import library
from formniture.services.motif_dxf import motif_from_text
from tests.test_stage_bp1_gui import qt_app  # noqa: F401 (fixture)

DIAMOND = [((0, 0), (50, 40)), ((50, 40), (0, 80)), ((0, 80), (-50, 40)), ((-50, 40), (0, 0)), ((0, 20), (0, 60))]


def _dxf(segments) -> str:
    """A DXF R12 text of these lines."""
    rows = ["0", "SECTION", "2", "ENTITIES"]
    for (x0, y0), (x1, y1) in segments:
        rows += ["0", "LINE", "8", "0", "10", str(x0), "20", str(y0), "30", "0", "11", str(x1), "21", str(y1), "31",
                 "0"]
    rows += ["0", "CIRCLE", "8", "0", "10", "0", "20", "40", "30", "0", "40", "8"]
    return "\n".join(rows + ["0", "ENDSEC", "0", "EOF"]) + "\n"


def _extent(machining):
    boxes = [P.bounds(s.path) for s in machining.sweeps]
    return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))


@pytest.fixture(autouse=True)
def clean_registry():
    motifs.register([], notify=False)
    yield
    motifs.register([], notify=False)


# ------------------------------------------------------------------------------------------------ repeated lines
def test_a_line_repeats_inwards_and_outwards_and_leaves_out_what_does_not_fit():
    design = parse("design frame=70; line tool=V90 depth=4 sharp repeat=3 step=15 both")
    assert parse(design.text()) == design
    m = build(design, 400, 700, 19)
    boxes = sorted(P.bounds(s.path) for s in m.sweeps)
    assert len(boxes) == 5 and boxes[0][0] == pytest.approx(40) and boxes[-1][0] == pytest.approx(100)
    many = build(parse("design frame=70; line tool=V90 depth=4 repeat=12 step=30"), 400, 700, 19)
    assert len(many.sweeps) < 12 and "sığmıyor" in many.notes[0]
    with pytest.raises(ValueError, match="birbirine"):
        build(parse("design frame=70; line tool=V90 depth=4 repeat=3 step=4"), 400, 700, 19)
    with pytest.raises(ValueError):
        parse("design frame=70; pocket tool=E12 depth=4 repeat=2 step=10")


# ------------------------------------------------------------------------------------------------ own patterns
def test_a_pattern_from_a_dxf_is_placed_by_parameters():
    motif, warnings = motif_from_text("Baklava", _dxf(DIAMOND))
    assert (motif.width, motif.height) == (100, 80) and len(motif.paths) == 3 and not warnings
    assert sorted(p.closed for p in motif.paths) == [False, True, True]          # the diamond, the circle; the stem
    motifs.register([motif])
    door = (400, 700, 19)
    fitted = build(parse("design frame=70; motif tool=V60 depth=3 pattern=Baklava margin=20"), *door)
    x0, y0, x1, y1 = _extent(fitted)
    assert round(x1 - x0) == 220 and round(y1 - y0) == 176                      # 260 − 2 × 20 wide, its shape kept
    stretched = build(parse("design frame=70; motif tool=V60 depth=3 pattern=Baklava fit=stretch margin=20"), *door)
    x0, y0, x1, y1 = _extent(stretched)
    assert round(x1 - x0) == 220 and round(y1 - y0) == 520
    own = build(parse("design frame=70; motif tool=V60 depth=3 pattern=Baklava fit=fixed copies=3 gap=40"), *door)
    assert len(own.sweeps) == 9
    tops = sorted(round(P.bounds(s.path)[3]) for s in own.sweeps if s.path.closed and len(s.path.vertices) == 4)
    assert tops[1] - tops[0] == 120                                             # 80 high + 40 apart
    with pytest.raises(ValueError, match="büyük"):
        build(parse("design frame=70; motif tool=V60 depth=3 pattern=Baklava fit=fixed copies=8 gap=40"), *door)
    with pytest.raises(ValueError, match="Yok"):
        build(parse("design frame=70; motif tool=V60 depth=3 pattern=Yok"), *door)


def test_patterns_are_kept_in_the_library_and_with_a_document(tmp_path):
    motif = motifs.from_segments("Yaprak", DIAMOND)
    library.save_motif(tmp_path, motif)
    with pytest.raises(ValueError, match="zaten"):
        library.save_motif(tmp_path, motif)
    assert list(library.own_motifs(tmp_path)) == ["Yaprak"] and motifs.get("yaprak").name == "Yaprak"
    text = motifs.dumps([motif])
    motifs.register([], notify=False)
    motifs.add_loader(lambda name: next((m for m in motifs.loads(text) if m.name == name), None))
    assert motifs.get("Yaprak").width == 100                                   # found with the document
    library.delete_motif(tmp_path, "Yaprak")
    assert library.own_motifs(tmp_path) == {}


def test_the_panel_shows_the_groove_spacing_repeats_a_line_and_takes_a_dxf_pattern(qt_app, tmp_path):  # noqa: F811
    from formniture.ui.panel import FormniturePanel
    panel = FormniturePanel(tmp_path)
    panel._quiet_names = True
    panel.load(parse("design frame=0; grooves tool=V90 depth=3 pitch=100 through"))
    assert not panel.quick.isHidden() and panel.spacing.value() == 100
    panel.spacing.setValue(60)                                                  # "Groove spacing", always in sight
    assert panel.design.passes[0].pitch == 60
    panel.load(parse("design frame=70; line tool=V90 depth=4 sharp"))
    assert panel.quick.isHidden()
    panel.pass_fields["repeat"].setValue(3)
    panel.pass_fields["step"].setValue(-15)                                     # outwards
    assert panel.design.passes[0].text().endswith("repeat=3 step=-15")
    assert len(panel.machining.sweeps) == 3
    dxf = tmp_path / "Baklava.dxf"
    dxf.write_text(_dxf(DIAMOND), encoding="utf-8")
    assert panel.take_pattern_from_dxf(str(dxf))
    panel.add_pass("motif")
    p = panel.design.passes[-1]
    assert p.kind == "motif" and p.pattern == "Baklava" and panel.machining is not None
    panel.fit.setCurrentIndex(panel.fit.findData("stretch"))
    panel.pass_fields["copies"].setValue(2)
    assert panel.design.passes[-1].fit == "stretch" and panel.design.passes[-1].copies == 2
    assert library.own_motifs(tmp_path)["Baklava"].height == 80
    panel.close()


def test_a_pattern_and_repeated_frames_reach_the_cnc_program():
    from mobilya.domain.cabinet import Cabinet
    from mobilya.services import overrides as ov
    from mobilya.services.drilling_export import DrilledCabinet, cabinet_jobs
    from mobilya.services.gcode import generate, validate
    from mobilya.services.machining import DEFAULT_PROFILE
    motifs.register([motifs.from_segments("Baklava", DIAMOND)])
    text = ("design frame=70; line tool=V90 depth=3 sharp repeat=2 step=14; "
            "motif tool=V90 depth=3 pattern=Baklava margin=25 copies=2 gap=30")
    cabinet = ov.change(Cabinet(door_count=2), [("door_1", "design", text)])
    jobs = [j for j in cabinet_jobs([DrilledCabinet.of("K", cabinet, code="M1")]) if j.designs]
    front = next(j for j in jobs if j.designs)
    program = generate(front, DEFAULT_PROFILE)
    check = validate(front, DEFAULT_PROFILE, program.text)
    assert check.ok, check.problems[:3]
    assert not program.warnings and program.text.count("MOBILYA OP DESIGN") >= 1
    assert len(front.designs) == 2 + 2 * 2           # two frames, two copies of the pattern's two lines
