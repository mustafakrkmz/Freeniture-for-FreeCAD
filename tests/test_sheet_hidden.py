"""November 2026: hidden lines on the drawing sheets' views, and connectors drawn whole in sections."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from dataclasses import replace

import pytest

from mobilya.domain.presets import PRESETS_BY_KEY as P
from mobilya.services import sections as S
from mobilya.services import sheets as SH


@pytest.fixture(scope="module")
def qt_app():
    from mobilya.ui.qt import QApplication
    return QApplication.instance() or QApplication([])


def test_a_view_sees_the_grooves_and_the_holes_inside_the_boards():
    cabinet = replace(P["kitchen_base"].cabinet(), back_type="groove", connector="minifix")
    side = S.view_hidden(cabinet, "side")
    grooves = [h for h in side if h.kind == "groove"]
    assert {h.role for h in grooves} >= {"left", "right"}
    # the left side's groove faces the inside (the viewer of a side view looks at the right side's outer face):
    # "open", yet behind the right side; the right side's groove faces away from the viewer
    assert any(h.open for h in grooves if h.role == "left") and not any(h.open for h in grooves if h.role == "right")
    front = S.view_hidden(cabinet, "front")
    cups = [h for h in front if h.role.startswith("door") and S._box(h.outline)[2] - S._box(h.outline)[0] > 30]
    assert cups and not any(h.open for h in cups)                # drilled from the door's inside: hidden
    assert any(h.kind == "groove" for h in front if h.role == "bottom")    # the back's groove, seen through
    pocket = replace(cabinet, connector="pocket")
    slants = [h for h in S.view_hidden(pocket, "front") if h.role == "bottom" and len(h.outline) == 4]
    xs = [p[0] for h in slants for p in h.outline]
    assert slants and max(xs) - min(xs) > 20                    # the pocket hole seen slanted, not as a dot


def test_the_hidden_lines_are_kept_with_the_view_and_ride_into_its_details():
    cabinet = replace(P["kitchen_base"].cabinet(), back_type="groove")
    sheet = SH.Sheets().new_sheet("A3", "landscape")
    sheet = sheet.with_view(SH.View("V1", "front", "C", 80, 140, 0.1))
    sheet = sheet.with_view(SH.View("V2", "detail", "C", 250, 140, 1.0, "V1", centre=(30, 100), radius=40,
                                    label="B"))
    front = SH.picture(sheet, sheet.view("V1"), {"C": cabinet})
    detail = SH.picture(sheet, sheet.view("V2"), {"C": cabinet})
    assert front.hidden and detail.hidden == front.hidden
    off = sheet.with_view(replace(sheet.view("V1"), hidden=False))
    again = SH.Sheets.from_json(SH.Sheets().with_sheet(off).text()).sheets[0]
    assert not again.view("V1").hidden and again.view("V2").hidden
    assert "hidden" not in sheet.view("V1").to_json() and again.view("V1").to_json()["hidden"] is False


def _ink(image, x0: int, y0: int, x1: int, y1: int, light: int = 128) -> int:
    return sum(1 for x in range(x0, x1) for y in range(y0, y1) if image.pixelColor(x, y).lightness() < light)


PALE = 215                      # November 2026: the hidden edges are paler than the seen ones (sheet_paint.HIDDEN_INK)


def test_edges_behind_the_door_are_dashed_and_turned_off_on_request(qt_app):
    from mobilya.ui.qt import QColor, QImage, QPainter, QPointF
    from mobilya.ui.sheet_paint import paint_sheet, pictures_of
    cabinet = P["kitchen_base"].cabinet()
    shelf = next(p for p in cabinet.parts() if p.role.startswith("shelf"))
    sheet = SH.Sheets().new_sheet("A4", "landscape")
    sheet = sheet.with_view(SH.View("V1", "front", "C", 100, 100, 0.1, title=False))

    def painted(view_sheet) -> tuple:
        k = 6.0
        image = QImage(int(297 * k), int(210 * k), QImage.Format.Format_ARGB32)
        image.fill(QColor("white"))
        painter = QPainter(image)
        pictures = pictures_of(view_sheet, {"C": cabinet})
        paint_sheet(painter, view_sheet, pictures, QPointF(0, 0), k)
        painter.end()
        view, found = view_sheet.view("V1"), pictures["V1"]
        x0, y0 = SH.to_paper(view, found, cabinet.width * 0.3, shelf.position[2] + shelf.size[2])
        x1, _ = SH.to_paper(view, found, cabinet.width * 0.7, 0)
        row = int(y0 * k)
        return image, int(x0 * k), int(x1 * k), row
    image, x0, x1, row = painted(sheet)
    band = [_ink(image, x, row - 3, x + 1, row + 4, PALE) > 0 for x in range(x0, x1)]
    assert 0.35 < sum(band) / len(band) < 0.95                  # the shelf's top edge behind the door: dashes
    image, x0, x1, row = painted(sheet.with_view(replace(sheet.view("V1"), hidden=False)))
    assert _ink(image, x0, row - 3, x1, row + 4, PALE) == 0     # turned off: the door hides it


@pytest.mark.parametrize("connector", ["angle", "pocket"])
def test_connectors_are_drawn_whole_in_a_section(connector):
    from mobilya.domain.drilling import drilling_plan
    cabinet = replace(P["kitchen_base"].cabinet(), connector=connector)
    purpose = {"angle": "angle_pilot", "pocket": "pocket"}[connector]
    hole = next(h for h in drilling_plan(cabinet).holes if h.purpose == purpose and h.role == "bottom")
    found = S.section(cabinet, S.Cut("A", "front", "Y", hole.origin[1], 1))
    fills = {face.role: face.fills for face in found.faces}
    if connector == "angle":
        # both boards' screws (pilots, "optional" holes) and the connector's body in the corner
        assert any(f.kind == "screw" for f in fills["bottom"]) and any(f.kind == "screw" for f in fills["left"])
        assert [f.kind for f in found.extras].count("bracket") >= 2
        body = S._box(found.extras[0].outline)
        assert body[2] - body[0] > 15 and body[3] - body[1] > 15
    else:
        slanted = [f for f in fills["bottom"] if f.along == "slant"]
        assert any(f.head for f in slanted) and any(not f.head for f in slanted)
        shank = next(f for f in slanted if not f.head)
        side = next(p for p in cabinet.parts() if p.role == "left")
        assert min(p[0] for p in shank.outline) < side.position[0] + side.size[0]     # on into the side
    assert all(fill.outline in face.voids for face in found.faces for fill in face.fills)


def test_a_cut_joint_keeps_its_other_half(qt_app):
    """Before, a twin of the cut hole on the same line took the whole joint out: the screws into the side went."""
    from mobilya.domain.drilling import drilling_plan
    cabinet = replace(P["kitchen_base"].cabinet(), connector="angle")
    plan = drilling_plan(cabinet)
    hole = next(h for h in plan.holes if h.purpose == "angle_pilot" and h.role == "bottom")
    found = S.section(cabinet, S.Cut("A", "front", "Y", hole.origin[1], 1))
    bottom = next(p for p in cabinet.parts() if p.role == "bottom")
    top_face = bottom.position[2] + bottom.size[2]
    side_screws = [f for face in found.faces if face.role == "left" for f in face.fills
                   if f.kind == "screw" and top_face < S._box(f.outline)[1] < top_face + 40]
    assert len(side_screws) == 1                                 # its two screws on one line: drawn once
