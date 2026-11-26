"""The board cutting plan as data (stage D+): settings and boards from plain values, the plan as JSON."""
from typing import Any

from mobilya.domain.solid.boards import Board, BoardPlan, Settings, cut_steps, plan_boards, section_name

SETTING_KEYS = ("end_margin", "edge_margin", "kerf", "board_length", "board_width")


def settings_of(values: dict[str, Any] | None) -> Settings:
    values = values or {}
    return Settings(**{key: values[key] for key in SETTING_KEYS if values.get(key) is not None})


def boards_of(items) -> list[Board]:
    return [Board(str(item["species"]), item["thickness"], item["length"], item["width"], int(item.get("count", 0)))
            for item in items or ()]


def plan_of(rows, values: dict[str, Any] | None = None) -> BoardPlan:
    values = values or {}
    return plan_boards(rows, boards_of(values.get("boards")), settings_of(values))


def plan_data(plan: BoardPlan) -> dict[str, Any]:
    """Every board with its sections, strips and parts (mm from the board's end and edge), and the saw cuts."""
    groups = []
    for group in plan.groups:
        boards = []
        for board in group.boards:
            sections = []
            for index, section in enumerate(board.sections):
                sections.append({"name": section_name(index), "x": plan.settings.end_margin + section.x,
                                 "length": section.length, "strips": [
                                     {"y": plan.settings.edge_margin + strip.y, "width": strip.width,
                                      "parts": [{"id": piece.label, "name": piece.name, "x": at,
                                                 "length": piece.length, "width": piece.width} for piece, at in
                                                strip.parts]} for strip in section.strips]})
            boards.append({"number": board.number, "length": board.board.length, "width": board.board.width,
                           "to_buy": board.to_buy, "yield": round(board.yield_share, 4), "sections": sections,
                           "cuts": cut_steps(board, plan.settings)})
        groups.append({"species": group.species, "thickness": group.thickness, "boards": boards,
                       "yield": round(group.yield_share, 4),
                       "too_wide": [{"id": p.label, "length": p.length, "width": p.width} for p in group.too_big]})
    return {"groups": groups, "board_count": plan.board_count, "yield": round(plan.yield_share, 4),
            "offcuts": [{"name": row.part_name, "quantity": row.quantity} for row in plan.offcuts],
            "settings": {key: getattr(plan.settings, key) for key in SETTING_KEYS}}
