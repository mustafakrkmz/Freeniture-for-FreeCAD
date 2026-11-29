"""November 2026: what bound parts add is drawn and listed, and fasteners are drawn by the rules of technical drawing.

Before, a bound board placed in a cabinet was on its cut list but in no picture (the live drawing, the drawing sheets'
views, sections and details), nor were the halves of its joints in it; a carcass built of bound parts in a reference
volume (or shelves in a niche) had no picture at all, and with no cabinet selected its lists were empty. And the
fasteners in a section were coloured shapes the size of their holes (a grey Minifix bolt filling its Ø 8 channel,
slanted ticks for a thread, a wooden dowel with flutes) instead of a technical drawing's: never hatched, drawn in view
at their own sizes, the thread's crest thick and its root thin (ISO 6410-1), the centre lines thin long dash and dot.
"""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya.domain.assembly import Assembly
from mobilya.domain.bound.rules import DEFAULT_SET, Joints
from mobilya.domain.bound.spec import BoundPart
from mobilya.domain.cabinet import Cabinet
from mobilya.services import sections as S
from mobilya.services import sheets as SH
from mobilya.services.drawn_units import PREFIX, units
from mobilya.ui.qt import QApplication, QColor, QImage, QPainter, QPointF
from tests.test_bound_backs import HEIGHT, WIDTH, _build, session  # noqa: F401 (fixture)
from tests.test_bound_place_gui import page  # noqa: F401 (fixture)
from tests.test_stage_bp2_gui import qt_app, window  # noqa: F401 (fixtures)

BASE = dict(width=600, height=720, depth=560, plinth_height=0, door_count=0, shelf_count=1)


def _jointed(session) -> tuple[str, dict]:
    """A carcass of four bound parts in a reference volume, jointed by the workshop standard (Minifix and dowels)."""
    box, names = _build(session)
    for model in session.project()["bound"]:
        spec = BoundPart.from_json(model["spec"]).to_json()
        spec["joints"] = Joints(DEFAULT_SET).to_json()
        session.execute("bound_update", {"name": model["name"], "spec": {k: v for k, v in spec.items() if k != "panel"}})
    return box, names


def _symbols(found: S.Section, kind: str) -> list:
    return [f.symbol for face in found.faces for f in face.fills if f.kind == kind and f.symbol is not None]


# ---------------------------------------------------------------------------------------------- drawn and listed
def test_a_bound_board_placed_in_a_cabinet_is_in_its_drawings(window, page):
    project = window.project
    found, models, skipped = units(project)
    unit = found["Cabinet"]
    assert isinstance(unit, Assembly) and not skipped and set(models) == {"Cabinet"}
    roles = {b.role for b in unit.boards}
    assert roles == {"bound_1_01", "bound_1_02"} and roles <= {p.role for p in unit.parts()}
    section = S.section(unit, S.Cut("A", "front", "X", 400.0))        # the sheets' section through the middle
    assert roles <= {face.role for face in section.faces}
    assert roles <= {role for role, _, _ in S.view_outlines(unit, "front")}
    assert len(window.drawing.extra) == 2                            # the live drawing draws them too
    sheet = SH.Sheet("S1", "S", views=(SH.View("V1", "front", "Cabinet", 100, 100, 0.1),
                                       SH.View("V2", "section", "Cabinet", 250, 100, 0.1, "V1", "X", 400.0,
                                               label="A")))
    picture = SH.picture(sheet, sheet.view("V2"), found, (), models)
    assert roles <= {face.role for face in picture.section.faces}


def test_a_carcass_of_bound_parts_is_a_unit_of_its_own_with_its_joints(session):
    box, names = _jointed(session)
    found, _, skipped = units(session.project())
    assert not skipped and set(found) == {PREFIX + box}
    unit = found[PREFIX + box]
    assert unit.cabinet is None and len(unit.boards) == 4 and unit.holes
    assert S.view_extent(unit, "front") == pytest.approx((0.0, 0.0, WIDTH, HEIGHT))
    assert S.view_hidden(unit, "front")                              # the joints' holes seen through the boards
    section = S.section(unit, S.Cut("A", "front", "Y", 37.0))         # through the front joints of the corners
    kinds = {f.kind for face in section.faces for f in face.fills}
    assert {"cam", "bolt"} <= kinds
    assert len(section.faces) == 4 and section.notes


def test_a_shelf_on_a_bound_partition_is_placed_in_the_cabinet_of_the_partition():
    from mobilya.services.bound import root_host, rows
    partition = {"name": "P", "host": "Cabinet"}
    shelf = {"name": "S", "host": "P"}
    loop = {"name": "L", "host": "L2"}, {"name": "L2", "host": "L"}
    assert root_host([partition, shelf], shelf) == "Cabinet"
    assert root_host(loop, loop[0]) == "L"                           # a loop never hangs
    assert rows([], "M1", "Cabinet") == []


def test_bound_parts_alone_are_listed_without_choosing_the_whole_project(qt_app, tmp_path):
    from mobilya.settings import Settings
    from mobilya.ui.app import MobilyaApp
    from tests.api_fakes import ApiCad
    from tests.test_bound_child_gui import _mode, _room
    w = MobilyaApp(Settings(output_dir=tmp_path / "out", data_dir=tmp_path / "data"), cad=ApiCad())
    w.view_hooks["bound_preview"] = lambda document, marks: None
    w.view_hooks["bound_select"] = lambda document, names: None
    w.panel.resize(420, 760)
    w.panel.show()
    try:
        w.new_project()
        name = _room(w, "u", (600, 1000, 600))
        _mode(w, "bound")
        box = w.bound.clicks.box
        w.bound.clicks.view_clicked([(name, "wall_2")], (name, "Face1", (600.0, -500.0, 1000.0)))
        box.create_button.click()
        QApplication.processEvents()
        assert w.loose_bound() and w.cut_scope.currentData() == "project"
        assert w.parts_table.rowCount() == 1                         # the niche shelf, not an empty list
        found, _, _ = units(w.project)
        assert list(found) == [PREFIX + name]
        w.sheets.refresh()
        assert w.sheets.cabinet.findData(PREFIX + name) >= 0          # the drawing sheets can draw it
        from mobilya.ui.empty_cover import EmptyCover
        cover = next(c for c, _ in w._covers if c.parent() is w.sheets.tab)
        assert isinstance(cover, EmptyCover) and cover.isHidden()
    finally:
        w.bound.clicks.disarm()
        w._catalog_dirty = False
        for widget in (w.panel, w.outputs):
            widget.close()
            widget.deleteLater()
        QApplication.processEvents()


def test_the_sheets_pdf_draws_a_unit_of_bound_parts(session, tmp_path, qt_app):
    box, _ = _jointed(session)
    sheets = SH.Sheets()
    sheet = sheets.new_sheet("A4", "landscape")
    sheet = sheet.with_view(SH.View("V1", "front", PREFIX + box, 100, 100, 0.1))
    from mobilya.services.drawn_units import units as drawn
    from mobilya.ui.sheet_paint import pictures_of, write_sheets_pdf
    found, models, _ = drawn(session.project())
    assert isinstance(pictures_of(sheet, found, (), models)["V1"], SH.Picture)
    target = tmp_path / "sheets.pdf"
    write_sheets_pdf([sheet], target, found, (), models)
    assert target.stat().st_size > 1000


# ---------------------------------------------------------------------------------------------- technical drawing
def test_a_dowel_is_one_piece_across_the_joint_with_its_chamfers_and_axis():
    cabinet = Cabinet(connector="dowel", **BASE)
    found = S.section(cabinet, S.Cut("A", "front", "Y", 37.0), prefer="dowel")
    dowels = _symbols(found, "dowel")
    assert dowels
    for symbol in dowels:
        assert symbol.axis and not symbol.roots                      # a dowel has no thread, but a centre line
        assert len(symbol.body) == 6                                 # its rectangle, its far end chamfered
        assert all(len(edge) >= 4 for edge in symbol.edges)
        first, last = symbol.edges[0][0], symbol.edges[0][-1]
        assert first != last                                         # open at the joint: the other half goes on


def test_a_confirmat_is_drawn_at_its_own_thread_over_its_pilot_hole():
    from mobilya.domain.drilling import drilling_plan
    cabinet = Cabinet(connector="confirmat", **BASE)
    found = S.section(cabinet, S.Cut("A", "front", "Y", 50.0))
    screws = _symbols(found, "screw")
    threaded = [s for s in screws if s.roots]
    assert threaded and any(s.limits == () for s in threaded)
    pilot = next(h for h in drilling_plan(cabinet).holes if h.purpose == "confirmat_pilot")
    for symbol in threaded:
        (a, b), (c, d) = symbol.roots
        root_gap = abs(a[1] - c[1]) if abs(a[0] - b[0]) > abs(a[1] - b[1]) else abs(a[0] - c[0])
        assert root_gap == pytest.approx(pilot.diameter)             # its root on the pilot hole's wall …
        us = [p[1] if abs(a[0] - b[0]) > abs(a[1] - b[1]) else p[0] for p in symbol.body]
        assert max(us) - min(us) == pytest.approx(7.0)               # … its crest Ø 7, over the wood
    end_on = S.section(cabinet, S.Cut("B", "side", "X", 1.0))        # the head, seen from outside the side
    heads = [s for s in _symbols(end_on, "screw") if s.circle]
    assert heads and heads[0].recess == "cross" and heads[0].circle[1] == pytest.approx(5.0)


def test_a_minifix_bolt_is_narrower_than_its_channel_and_its_thread_seen_end_on_has_a_root():
    cabinet = Cabinet(connector="minifix", **BASE)
    found = S.section(cabinet, S.Cut("A", "front", "Y", 37.0))
    channel = [f for face in found.faces for f in face.fills if f.kind == "bolt" and f.symbol and not f.symbol.roots]
    assert channel
    for fill in channel:
        hole = S._box(fill.outline)
        body = S._box(fill.symbol.body)
        across = min(hole[2] - hole[0], hole[3] - hole[1])
        assert across == pytest.approx(8.0)
        shank = min(body[2] - body[0], body[3] - body[1])
        assert shank == pytest.approx(2 * S.MINIFIX_HEAD[0])         # its head the widest of it, still in the hole
    across = S.section(cabinet, S.Cut("B", "side", "X", 9.0))
    bolts = [s for s in _symbols(across, "bolt") if s.circle and s.root]
    assert bolts and bolts[0].root < bolts[0].circle[1]


def test_a_shelf_pin_stands_out_of_the_side_under_the_shelf():
    cabinet = Cabinet(connector="minifix", **BASE)
    found = S.section(cabinet, S.Cut("A", "front", "Y", 37.0))
    pins = [(face, f) for face in found.faces for f in face.fills if f.kind == "pin" and f.symbol]
    assert pins
    face, fill = pins[0]
    board = S._box(face.outline)
    body = S._box(fill.symbol.body)
    assert body[0] < board[0] - 1 or body[2] > board[2] + 1            # out of the side's face


def _pixels(found: S.Section) -> tuple[QImage, dict]:
    sheet = SH.Sheet("S1", "S", views=(SH.View("V1", "front", "C", 100, 100, 0.1),
                                       SH.View("V2", "section", "C", 210, 150, 0.3, "V1", "Y", 37.0, label="A")))
    picture = SH.Picture("section", found.extent(), section=found)
    from mobilya.ui.sheet_paint import paint_view
    k = 8.0
    image = QImage(int(420 * k), int(297 * k), QImage.Format.Format_ARGB32)
    image.fill(QColor("white"))
    painter = QPainter(image)
    paint_view(painter, sheet, sheet.view("V2"), picture, QPointF(0, 0), k)
    painter.end()
    return image, {"sheet": sheet, "picture": picture, "k": k}


def test_fasteners_are_drawn_in_view_never_coloured(qt_app):
    cabinet = Cabinet(connector="dowel", **BASE)
    found = S.section(cabinet, S.Cut("A", "front", "Y", 37.0), prefer="dowel")
    image, info = _pixels(found)
    colours = {image.pixelColor(x, y).name() for x in range(0, image.width(), 5) for y in range(0, image.height(), 5)}
    assert "#efdcb4" not in colours and "#b4bcc6" not in colours and "#7d8793" not in colours
    symbol = _symbols(found, "dowel")[0]
    us, vs = [p[0] for p in symbol.body], [p[1] for p in symbol.body]
    sheet, picture, k = info["sheet"], info["picture"], info["k"]
    view = sheet.view("V2")
    x, y = SH.to_paper(view, picture, (min(us) + max(us)) / 2 + 2.0, (min(vs) + max(vs)) / 2 + 2.0)
    assert 0 <= x * k < image.width() and 0 <= y * k < image.height()
    assert image.pixelColor(int(x * k), int(y * k)).name() == "#ffffff"      # the paper inside it, not a hatch


def test_a_pocket_screw_is_drawn_with_its_root_lines_and_axis(qt_app):
    from mobilya.domain.drilling import drilling_plan
    from dataclasses import replace
    from mobilya.domain.presets import PRESETS_BY_KEY as P
    cabinet = replace(P["kitchen_base"].cabinet(), connector="pocket")
    hole = next(h for h in drilling_plan(cabinet).holes if h.purpose == "pocket" and h.role == "bottom")
    found = S.section(cabinet, S.Cut("A", "front", "Y", hole.origin[1], 1))
    image, _ = _pixels(found)                                        # painted without a colour of its own
    colours = {image.pixelColor(x, y).name() for x in range(0, image.width(), 4) for y in range(0, image.height(), 4)}
    assert "#7d8793" not in colours and "#b4bcc6" not in colours
