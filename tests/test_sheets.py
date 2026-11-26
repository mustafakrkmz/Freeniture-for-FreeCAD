"""November 2026: drawing sheets and hatch patterns (pure Python)."""
from dataclasses import replace

import pytest

from mobilya.domain import hatch_patterns as HP
from mobilya.domain.hatches import material_hatch
from mobilya.domain.presets import PRESETS_BY_KEY as P
from mobilya.services import sheets as SH
from mobilya.services.board_materials import BoardMaterial

CABINET = replace(P["wardrobe"].cabinet(width=600, height=2100, depth=580), back_type="groove")
CABINETS = {"Cabinet": CABINET}


def _sheet() -> SH.Sheet:
    sheet = SH.Sheets().new_sheet("A3", "landscape")
    sheet = sheet.with_view(SH.View("V1", "front", "Cabinet", 70, 140, 0.1))
    sheet = sheet.with_view(SH.View("V2", "section", "Cabinet", 150, 140, 0.1, "V1", "X", 300, -1, label="A"))
    return sheet.with_view(SH.View("V3", "detail", "Cabinet", 290, 120, 1.0, "V2", centre=(20, 60), radius=60,
                                   label="B"))


def test_a_pat_file_is_read_and_the_shipped_patterns_are_din_919():
    patterns = HP.parse("*MINE, my own\n45, 0,0, 0,3.175\n0, 0,0, 1,2, 0.5,-0.5 ; a comment\n")
    assert patterns[0].name == "MINE" and len(patterns[0].families) == 2
    assert patterns[0].families[1].dashes == (0.5, -0.5)
    for wrong in ("45, 0,0, 0,3", "*X\n45, 0, 0", "*X\n45, 0,0, 0,0", "*bad name!\n45,0,0,0,3"):
        with pytest.raises(ValueError):
            HP.parse(wrong)
    assert HP.shipped("chipboard").name == "CHIPBOARD" and HP.shipped("plywood") is None


def test_own_patterns_are_imported_into_the_data_folder_and_chosen_per_material(tmp_path):
    source = tmp_path / "atolye.pat"
    source.write_text("*SUNTA_ATOLYE, bizim sunta\n30, 0,0, 1,2, 0.6,-1.2\n", encoding="utf-8")
    assert HP.import_file(tmp_path / "data", source) == ["SUNTA_ATOLYE"]
    assert "SUNTA_ATOLYE" in HP.own_patterns(tmp_path / "data")
    assert material_hatch("Suntalam Beyaz", "Suntalam", "pat:SUNTA_ATOLYE") == ("pat:SUNTA_ATOLYE", "")
    assert BoardMaterial("X", "Suntalam", hatch="pat:SUNTA_ATOLYE").check().hatch == "pat:SUNTA_ATOLYE"
    with pytest.raises(ValueError):
        HP.import_file(tmp_path / "data", tmp_path / "not.txt")


def test_sheets_round_trip_and_a_view_takes_what_was_taken_from_it():
    sheet = _sheet()
    sheets = SH.Sheets().with_sheet(sheet)
    assert SH.Sheets.from_json(sheets.text()) == sheets
    assert sheet.next_label() == "C" and sheet.next_id() == "V4"
    assert [v.id for v in sheet.without("V1").views] == []                     # its section and the detail too
    assert [v.id for v in sheet.without("V3").views] == ["V1", "V2"]
    assert sheet.size == (420.0, 297.0) and replace(sheet, orientation="portrait").size == (297.0, 420.0)
    with pytest.raises(ValueError):
        SH.Sheets.from_json({"sheets": [{"id": "P1", "paper": "B5", "views": []}]})
    with pytest.raises(ValueError):
        SH.Sheets.from_json({"sheets": [{"id": "P1", "views": [{"id": "V2", "kind": "detail", "cabinet": "C",
                                                                   "x": 0, "y": 0, "scale": 1, "source": "V9",
                                                                   "radius": 5}]}]})


def test_views_draw_what_they_show_and_a_detail_of_nothing_is_refused():
    sheet = _sheet()
    front = SH.picture(sheet, sheet.view("V1"), CABINETS)
    section = SH.picture(sheet, sheet.view("V2"), CABINETS)
    detail = SH.picture(sheet, sheet.view("V3"), CABINETS)
    assert front.boxes and section.section.faces and detail.clip == ((20, 60), 60)
    assert section.extent[3] - section.extent[1] == pytest.approx(CABINET.height, abs=2)
    assert SH.shows_something(section, (20, 60), 60)
    assert not SH.shows_something(section, (5000, 5000), 30)
    moved = sheet.with_view(replace(sheet.view("V2"), at=150))
    assert SH.picture(moved, moved.view("V2"), CABINETS).section.cut.at == 150
    with pytest.raises(ValueError):
        SH.picture(sheet, replace(sheet.view("V1"), cabinet="Gone"), CABINETS)


def test_placing_scales_and_free_room_on_the_paper():
    assert SH.scale_text(0.1) == "1:10" and SH.scale_text(2.0) == "2:1" and SH.scale_text(1 / 15) == "1:15"
    assert SH.nearest_scale(0.13) == 0.1 and SH.nearest_scale(3.0) == 2.0
    sheet = _sheet()
    view = sheet.view("V1")
    found = SH.picture(sheet, view, CABINETS)
    a, b, c, d = SH.paper_box(view, found)
    assert (a + c) / 2 == pytest.approx(70) and (b + d) / 2 == pytest.approx(140)
    assert SH.from_paper(view, found, *SH.to_paper(view, found, 123, 456)) == pytest.approx((123, 456))
    assert SH.fitting_scale((0, 0, 600, 2100), (120, 230)) == 0.1
    x, y = SH.free_place(sheet, (50, 50), taken=[(0, 0, 420, 150)])
    assert y - 25 >= 150


def test_a_typed_scale_and_the_view_options_round_trip():
    assert SH.parse_scale("1:3") == pytest.approx(1 / 3) and SH.parse_scale("3:1") == 3.0
    assert SH.parse_scale("15") == pytest.approx(1 / 15) and SH.scale_text(1 / 3) == "1:3"
    for wrong in ("abc", "1:0", "1:1000"):
        with pytest.raises(ValueError):
            SH.parse_scale(wrong)
    sheet = _sheet().with_view(replace(_sheet().view("V3"), title=False, fasteners=False, measures=False))
    again = SH.Sheets.from_json(SH.Sheets().with_sheet(sheet).text()).sheets[0]
    assert again.view("V3") == sheet.view("V3") and again.view("V1").fasteners
    assert not SH.label_free(sheet, sheet.view("V3"), "A") and SH.label_free(sheet, sheet.view("V3"), "C")


@pytest.mark.parametrize("connector, purpose, kinds", [
    ("minifix", "cam_housing", {"cam", "bolt"}), ("confirmat", "confirmat_pilot", {"screw"}),
    ("dowel", "dowel_edge", {"dowel"})])
def test_the_fasteners_sit_in_their_holes(connector, purpose, kinds):
    from mobilya.domain.drilling import drilling_plan
    from mobilya.services import sections as S
    cabinet = replace(P["kitchen_base"].cabinet(), connector=connector)
    hole = next(h for h in drilling_plan(cabinet).holes if h.purpose == purpose and h.role in ("bottom", "left"))
    part = next(p for p in cabinet.parts() if p.role == hole.role)
    found = S.section(cabinet, S.Cut("A", "side", "Y", part.position[1] + hole.origin[1], 1))
    fills = [fill for face in found.faces for fill in face.fills]
    assert kinds <= {fill.kind for fill in fills}
    assert all(fill.outline in face.voids for face in found.faces for fill in face.fills)


def test_a_section_off_the_joints_still_draws_the_nearest_joint_as_chosen():
    from mobilya.services import sections as S
    cabinet = P["kitchen_base"].cabinet()
    cut = S.Cut("A", "side", "Y", cabinet.depth / 2, 1)              # half way: through no hole at all

    def kinds(prefer: str) -> set:
        found = S.section(cabinet, cut, prefer=prefer)
        return {fill.kind for face in found.faces for fill in face.fills}
    assert {"cam", "bolt"} <= kinds("connector")
    assert "dowel" in kinds("dowel") and "cam" not in kinds("dowel")
    found = S.section(cabinet, cut)
    for face in found.faces:                                         # nothing drawn over another
        boxes = [S._box(fill.outline) for fill in face.fills]
        assert all(fill.outline in face.voids for fill in face.fills)
    sheet = _sheet().with_view(replace(_sheet().view("V2"), joints="dowel"))
    assert SH.Sheets.from_json(SH.Sheets().with_sheet(sheet).text()).sheets[0].view("V2").joints == "dowel"
    with pytest.raises(ValueError):
        SH.Sheets.from_json({"sheets": [{"id": "P1", "views": [{"id": "V1", "kind": "front", "cabinet": "C", "x": 0,
                                                                  "y": 0, "scale": 1, "joints": "glue"}]}]})
