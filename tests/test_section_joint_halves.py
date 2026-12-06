"""December 2026: a section's joint is drawn in both boards it joins, and a hole drilled into a board's face opens it.

The user took a detail of the side section (a plane through the middle of a cabinet joined by dowels, its top laid
over the sides): the top, cut, showed the dowels' face holes, but the side seen beyond it did not show the dowels'
edge holes at all; and under a hole the top's edge ran on across the hole's mouth as if the board were not drilled
(Qt's subtraction kept a hole touching the outline as an inner ring, and the side's edge beyond showed through it).
"""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.services import sections as S
from mobilya.services import sheets as SH

TOP = 702.0             # the underside of the top laid over the sides (720 high, 18 thick)


@pytest.fixture(scope="module")
def qt_app():
    from mobilya.ui.qt import QApplication
    return QApplication.instance() or QApplication([])


def _side_section(connector: str = "dowel", top_mount: str = "over") -> S.Section:
    return S.section(Cabinet(connector=connector, top_mount=top_mount), S.Cut("A", "front", "X", 400.0))


def test_a_dowel_joint_is_drawn_in_the_top_cut_and_in_the_side_seen_beyond():
    found = _side_section()
    top = next(f for f in found.faces if f.role == "top")
    assert {f.role for f in found.faces}.isdisjoint({"left", "right"})        # the sides are not cut
    face_holes = sorted(round((min(p[0] for p in v) + max(p[0] for p in v)) / 2, 1) for v in top.holes)
    assert face_holes and all(abs(min(p[1] for p in v) - TOP) < 1e-6 for v in top.holes)
    seen = [s for s in getattr(found, "seen", ()) if s.role in ("left", "right")]
    assert len(seen) == 1 and seen[0].role == "right"         # the side ahead of the viewer, not the one behind
    half = seen[0]
    edge_holes = sorted(round((min(p[0] for p in v) + max(p[0] for p in v)) / 2, 1) for v in half.voids)
    assert edge_holes == face_holes                            # each dowel's edge hole under its face hole
    for void in half.voids:                                    # down into the side from its top edge, 19 deep
        assert abs(max(p[1] for p in void) - TOP) < 1e-6 and abs(min(p[1] for p in void) - (TOP - 19.0)) < 1e-6
    assert {f.kind for f in half.fills} == {"dowel"} and all(f.symbol is not None for f in half.fills)
    for edge in half.edges:                                    # the walls, open at the mouth on the side's edge
        for a, b in zip(edge, edge[1:]):
            assert not (abs(a[1] - TOP) < 1e-6 and abs(b[1] - TOP) < 1e-6)


@pytest.mark.parametrize("connector", ["minifix", "confirmat"])
def test_a_connector_shows_its_half_in_the_side_seen_beyond_too(connector):
    found = _side_section(connector)
    assert any(s.role == "right" and s.voids and s.fills for s in getattr(found, "seen", ()))


def test_a_section_crossing_both_boards_still_draws_both_halves():
    for mount in ("over", "inside"):
        found = S.section(Cabinet(connector="dowel", top_mount=mount), S.Cut("A", "front", "Y", 200.0))
        faces = {f.role: f for f in found.faces}
        assert faces["top"].holes and faces["left"].holes and faces["right"].holes
        assert not found.seen


def _render(fasteners: bool):
    from mobilya.ui.qt import QColor, QImage, QPainter, QPointF
    from mobilya.ui.sheet_paint import paint_view
    cabinet = Cabinet(connector="dowel", top_mount="over")
    found = _side_section()
    top = next(f for f in found.faces if f.role == "top")
    holes = sorted(v for v in top.voids if abs(min(p[1] for p in v) - TOP) < 1e-6)
    hole = holes[2]
    u = (min(p[0] for p in hole) + max(p[0] for p in hole)) / 2
    sheet = SH.Sheet("S1", "S", views=(
        SH.View("V1", "front", "C", 100, 100, 0.1),
        SH.View("V2", "section", "C", 250, 100, 0.1, "V1", "X", 400.0, label="A"),
        SH.View("V3", "detail", "C", 200, 150, 2.0, "V2", centre=(u, TOP), radius=22.0, label="B",
                fasteners=fasteners, measures=False)))
    pictures = {v.id: SH.picture(sheet, v, {"C": cabinet}) for v in sheet.views}
    k = 8.0
    image = QImage(int(420 * k), int(297 * k), QImage.Format.Format_ARGB32)
    image.fill(QColor("white"))
    painter = QPainter(image)
    view = sheet.view("V3")
    paint_view(painter, sheet, view, pictures["V3"], QPointF(0, 0), k)
    painter.end()

    def pixel(du: float, dv: float) -> str:
        x, y = SH.to_paper(view, pictures["V3"], u + du, TOP + dv)
        return image.pixelColor(int(round(x * k)), int(round(y * k))).name()
    return pixel


def test_no_line_runs_across_the_mouth_of_a_hole(qt_app):
    pixel = _render(fasteners=False)
    across = [pixel(du, dv / 20) for du in (-2.5, -1.5, 1.5, 2.5) for dv in range(-6, 7)]     # ± 0.3 mm
    assert set(across) == {"#ffffff"}
    beside = [pixel(du, dv / 20) for du in (-12.0, 12.0) for dv in range(-6, 7)]             # the top's edge
    assert any(c != "#ffffff" for c in beside)
    walls = [pixel(4.0, -dv) for dv in (5, 10, 15)]             # the edge hole's wall drawn in the side
    assert any(c != "#ffffff" for c in walls)


def test_the_cut_outline_of_a_board_is_open_at_a_hole_on_its_face(qt_app):
    """Qt's subtraction can keep a hole whose mouth lies on the outline as an inner ring touching it: the board's
    edge then runs on across the mouth. These very coordinates did so before the void was grown a hair."""
    from mobilya.ui.qt import QPointF, QPolygonF
    from mobilya.ui.sheet_paint import _path

    class Flat:                                         # model mm as device units, v down
        k = 1.0

        @staticmethod
        def polygon(points):
            return QPolygonF([QPointF(a, -b) for a, b in points])
    board = ((-552.0, TOP), (0.0, TOP), (0.0, TOP + 18.0), (-552.0, TOP + 18.0))
    hole = ((-280.0, TOP), (-272.0, TOP), (-272.0, TOP + 12.0), (-280.0, TOP + 12.0))
    assert len(_path(Flat, board, (hole,)).toSubpathPolygons()) == 1     # one outline, into the hole
