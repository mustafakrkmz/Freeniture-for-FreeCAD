"""Stage D+ (6): the cutting plan for rough boards — crosscut, rip, cut to length; grain along every part."""
import itertools
from pathlib import Path

import pytest

from mobilya.domain.solid.boards import Board, Settings, cut_steps, pieces_of, plan_boards
from mobilya.domain.solid.presets import PRESETS_BY_KEY, SOLID_PRESETS
from mobilya.domain.solid.stock import stock_rows
from mobilya.services.board_plan import plan_data, plan_of


def rows_of(*keys):
    rows = []
    for index, key in enumerate(keys, 1):
        rows += stock_rows(PRESETS_BY_KEY[key].furniture(), key, f"M1-S{index}")
    return rows


def placed(plan):
    """(board, rectangle on the board in mm, piece) of every part."""
    s = plan.settings
    for group in plan.groups:
        for board in group.boards:
            for section in board.sections:
                for strip in section.strips:
                    for piece, at in strip.parts:
                        x0 = s.end_margin + section.x + at
                        y0 = s.edge_margin + strip.y
                        yield board, (x0, y0, x0 + piece.length, y0 + piece.width), piece


def test_every_part_is_on_a_board_once_inside_the_sound_wood_and_never_turned():
    for preset in SOLID_PRESETS:
        rows = stock_rows(preset.furniture(), preset.key, "M1-S1")
        plan = plan_boards(rows)
        pieces, offcuts = pieces_of(rows)
        on_boards = list(placed(plan))
        assert sorted(p.label for _, _, p in on_boards) == sorted(p.label for p in pieces), preset.key
        assert {r.group for r in offcuts} <= {"wedge", "key", "extra"}
        s = plan.settings
        for board, (x0, y0, x1, y1), piece in on_boards:
            assert x0 >= s.end_margin - 1e-9 and x1 <= board.board.length - s.end_margin + 1e-9
            assert y0 >= s.edge_margin - 1e-9 and y1 <= board.board.width - s.edge_margin + 1e-9
            assert (x1 - x0, y1 - y0) == pytest.approx((piece.length, piece.width))   # grain along: never turned
            assert board.board.thickness == piece.thickness
        # No two parts share wood, and every saw cut leaves its kerf between them.
        for (b1, r1, p1), (b2, r2, p2) in itertools.combinations(on_boards, 2):
            if b1 is b2:
                apart = (r1[2] + s.kerf <= r2[0] + 1e-9 or r2[2] + s.kerf <= r1[0] + 1e-9 or
                         r1[3] + s.kerf <= r2[1] + 1e-9 or r2[3] + s.kerf <= r1[1] + 1e-9)
                assert apart, (preset.key, p1.label, p2.label)


def test_rough_sizes_come_from_the_stock_list():
    rows = rows_of("dining_table_4")
    pieces, _ = pieces_of(rows)
    leg = next(r for r in rows if r.role == "leg_fl")
    piece = next(p for p in pieces if p.label == leg.part_id)
    assert (piece.length, piece.width, piece.thickness) == leg.rough and piece.net == leg.net


def test_the_workshops_own_boards_come_first_then_boards_to_buy():
    rows = rows_of("dining_table_6")
    boards = [Board("Meşe", 40, 2100, 180, 2)]
    plan = plan_boards(rows, boards)
    forty = next(g for g in plan.groups if g.thickness == 40)
    own = [b for b in forty.boards if not b.to_buy]
    assert len(own) == 2 and all(b.board.length == 2100 for b in own)
    assert all(b.to_buy for b in forty.boards[2:])
    # A board to buy is as short as the parts allow, in 500 mm steps, and never longer than asked.
    for group in plan.groups:
        for board in group.boards:
            if board.to_buy:
                assert board.board.length % 500 == 0 and board.board.length <= 3000


def test_the_cut_order_and_the_yield():
    plan = plan_boards(rows_of("dining_bench"))
    board = plan.groups[0].boards[0]
    steps = cut_steps(board, plan.settings)
    assert steps[0].startswith("Her uçtan")
    crosscuts = [s for s in steps if s.startswith("Uçtan")]
    assert len(crosscuts) == len(board.sections)
    assert 0 < plan.yield_share < 1 and 0 < board.yield_share <= 1
    data = plan_data(plan)
    assert data["board_count"] == plan.board_count and data["groups"][0]["boards"][0]["cuts"] == steps


def test_wider_parts_get_a_wider_board_and_settings_are_checked():
    rows = rows_of("trestle_knockdown")
    plan = plan_boards(rows, (), Settings(board_width=150))
    planks = [b for b, _, p in placed(plan) if p.name.startswith(("Tabla", "Top"))]
    assert planks and all(b.board.width >= 190 + 20 for b in planks)
    assert not any(g.too_big for g in plan.groups)
    with pytest.raises(ValueError):
        Settings(kerf=-1)
    with pytest.raises(ValueError):
        Board("Meşe", 32, 0, 200)
    assert plan_of(rows, {"kerf": 3, "boards": [{"species": "Meşe", "thickness": 40, "length": 2500, "width": 250,
                                                 "count": 1}]}).settings.kerf == 3


def test_the_cutting_sheet_is_written(tmp_path):
    from mobilya.ui.qt import QApplication
    QApplication.instance() or QApplication([])
    from mobilya.ui.board_pdf import write_board_plan_pdf
    plan = plan_boards(rows_of("dining_table_6", "dining_chair_slats"))
    path = Path(write_board_plan_pdf(plan, tmp_path / "boards.pdf", "Proje"))
    assert path.stat().st_size > 5000
    with pytest.raises(Exception):
        write_board_plan_pdf(plan, tmp_path / "boards.pdf", "Proje")          # never overwritten


def test_the_command_layer_plans_and_exports_the_boards(tmp_path):
    from mobilya import api
    from mobilya.settings import Settings as AppSettings
    from tests.api_fakes import ApiCad
    session = api.Session(ApiCad(), None, AppSettings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Masif", "code": "T1"})
    session.execute("solid_create", {"preset": "trestle_wedged"})
    data = session.execute("solid_board_plan", {"kerf": 3, "boards": [{"species": "Meşe", "thickness": 40,
                                                                       "length": 2500, "width": 220, "count": 2}]})
    assert data["settings"]["kerf"] == 3 and data["board_count"] >= 3
    forty = next(g for g in data["groups"] if g["thickness"] == 40)
    assert [b["to_buy"] for b in forty["boards"][:2]] == [False, False]
    assert all(part["id"].startswith("T1-S1-") for g in data["groups"] for b in g["boards"]
               for s in b["sections"] for strip in s["strips"] for part in strip["parts"])
    preview = session.execute("export_board_plan_pdf", {"path": str(tmp_path / "k.pdf")}, dry_run=True)
    assert preview["boards"] >= 3 and not (tmp_path / "k.pdf").exists()
    result = session.execute("export_board_plan_pdf", {"path": str(tmp_path / "k.pdf")})
    assert Path(result["path"]).stat().st_size > 5000
    answer = session.run("solid_board_plan", {"kerf": -2})
    assert not answer["ok"]
