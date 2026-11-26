"""Cutting plan for solid-wood boards (stage D+): which part comes out of which rough board, and in what order.

Rough boards are bought sawn: a length, a width and a sawn thickness, with checks (end splits) at both ends and
wane or sapwood along both edges. The plan takes every part of the stock list at its rough size (the same allowances
as the stock list: + length for trimming, + width for jointing, the next sawn thickness), keeps the grain along the
board's length (a part is never turned), and cuts in the workshop's order:

1. trim the checked ends (``end_margin`` at each end);
2. crosscut the board into sections, each as long as its longest part (a short board is easier to handle and true);
3. rip each section into strips, ``edge_margin`` in from both edges;
4. crosscut each strip into the parts that lie end to end in it.

Every saw cut takes ``kerf``. Parts are placed longest first into the first strip, section or board they fit (the
strip that leaves the least width over first): a three-stage guillotine plan that a carpenter can follow with a
crosscut saw and a rip saw. The boards are those the workshop has (with how many of each) or, for the rest, a
standard board of the given size to buy. Parts wider than any board are reported (glue them up or buy wider stock);
wedges, keys, buttons and corner blocks come from the offcuts. Pure Python.
"""
from dataclasses import dataclass, field
import math

from mobilya.i18n import tr

END_MARGIN = 50.0          # checks at each end of a rough board
EDGE_MARGIN = 10.0         # wane or sapwood along each edge
KERF = 4.0                 # a circular saw's cut
DEFAULT_BOARD = (3000.0, 200.0)   # the longest and the usual width of a board to buy when the workshop has none
LENGTH_STEP = 500.0        # boards are sold in lengths of this step (the shortest that takes the parts is bought)
SHORTEST_BOARD = 1000.0
WIDTH_STEP = 10.0          # a wider board for a part wider than the usual one, in this step
WIDEST_BOARD = 600.0
OFFCUT_GROUPS = ("wedge", "key", "extra")


@dataclass(frozen=True)
class Board:
    """A rough board as bought: ``count`` of them (0 = as many as needed, to buy)."""
    species: str
    thickness: float
    length: float
    width: float
    count: int = 0

    def __post_init__(self) -> None:
        for name in ("thickness", "length", "width"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
                raise ValueError(tr("A board needs a positive length, width and thickness in mm."))
        if isinstance(self.count, bool) or not isinstance(self.count, int) or self.count < 0:
            raise ValueError(tr("The number of boards must be a whole number, 0 for as many as needed."))


@dataclass(frozen=True)
class Settings:
    end_margin: float = END_MARGIN
    edge_margin: float = EDGE_MARGIN
    kerf: float = KERF
    board_length: float = DEFAULT_BOARD[0]
    board_width: float = DEFAULT_BOARD[1]

    def __post_init__(self) -> None:
        values = (self.end_margin, self.edge_margin, self.kerf)
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= 500 for v in values):
            raise ValueError(tr("The margins and the saw kerf must be 0–500 mm."))
        if not 300 <= self.board_length <= 8000 or not 50 <= self.board_width <= 1000:
            raise ValueError(tr("A standard board must be 300–8000 mm long and 50–1000 mm wide."))


@dataclass(frozen=True)
class Piece:
    """One part to cut: rough length × width (grain along the length) from a board of ``thickness``."""
    label: str                 # production ID or the part's name
    name: str
    piece: str
    species: str
    thickness: float
    length: float
    width: float
    net: tuple[float, float, float]


@dataclass
class Strip:
    y: float                   # from the board's edge
    width: float
    parts: list = field(default_factory=list)     # (Piece, x from the section's start)
    used: float = 0.0


@dataclass
class Section:
    x: float                   # from the board's end
    length: float
    strips: list = field(default_factory=list)
    used: float = 0.0          # width taken by the strips (kerfs included)


@dataclass
class PlannedBoard:
    board: Board
    number: int
    to_buy: bool
    sections: list = field(default_factory=list)
    used: float = 0.0          # length taken by the sections from the first usable millimetre

    def pieces(self) -> list[Piece]:
        return [p for section in self.sections for strip in section.strips for p, _ in strip.parts]

    @property
    def volume(self) -> float:
        return self.board.length * self.board.width * self.board.thickness

    @property
    def net_volume(self) -> float:
        return sum(math.prod(p.net) for p in self.pieces())

    @property
    def yield_share(self) -> float:
        return self.net_volume / self.volume if self.volume else 0.0


@dataclass
class GroupPlan:
    species: str
    thickness: float
    boards: list = field(default_factory=list)
    too_big: list = field(default_factory=list)

    @property
    def volume(self) -> float:
        return sum(b.volume for b in self.boards)

    @property
    def net_volume(self) -> float:
        return sum(b.net_volume for b in self.boards)

    @property
    def yield_share(self) -> float:
        return self.net_volume / self.volume if self.volume else 0.0


@dataclass
class BoardPlan:
    groups: list
    offcuts: list              # stock rows cut from the offcuts (wedges, keys, buttons, corner blocks)
    settings: Settings

    @property
    def board_count(self) -> int:
        return sum(len(g.boards) for g in self.groups)

    @property
    def yield_share(self) -> float:
        volume = sum(g.volume for g in self.groups)
        return sum(g.net_volume for g in self.groups) / volume if volume else 0.0


# ---------------------------------------------------------------------------------------------- planning
def pieces_of(rows) -> tuple[list[Piece], list]:
    """The stock rows as pieces to cut (one per part) and the rows that come from the offcuts."""
    pieces, offcuts = [], []
    for row in rows:
        if row.group in OFFCUT_GROUPS:
            offcuts.append(row)
            continue
        for index in range(row.quantity):
            label = row.part_id.split(",")[index].strip() if row.part_id and "," in row.part_id else row.part_id
            pieces.append(Piece(label or row.part_name, row.part_name, row.piece, row.species, row.rough[2],
                                row.rough[0], row.rough[1], row.net))
    return pieces, offcuts


def plan_boards(rows, boards: list[Board] = (), settings: Settings = Settings()) -> BoardPlan:
    """The cutting plan of these stock rows (``stock_rows``) on the given boards, and standard boards for the rest."""
    pieces, offcuts = pieces_of(rows)
    groups: dict[tuple[str, float], GroupPlan] = {}
    for piece in pieces:
        groups.setdefault((piece.species, piece.thickness), GroupPlan(piece.species, piece.thickness))
    stock = {key: [b for b in boards if (b.species.strip().casefold(), float(b.thickness)) ==
                   (key[0].strip().casefold(), float(key[1]))] for key in groups}
    left = {id(b): b.count for b in boards}
    order = sorted(pieces, key=lambda p: (-p.length, -p.width, p.label))
    for index, piece in enumerate(order):
        group = groups[(piece.species, piece.thickness)]
        if not _place(piece, group, settings):
            rest = [p for p in order[index:] if (p.species, p.thickness) == (piece.species, piece.thickness)]
            board = _new_board(piece, group, stock[(piece.species, piece.thickness)], left, settings, rest)
            if board is None:
                group.too_big.append(piece)
                continue
            group.boards.append(board)
            if not _place(piece, group, settings, only=board):
                group.boards.pop()
                group.too_big.append(piece)
    return BoardPlan([groups[key] for key in sorted(groups)], offcuts, settings)


def _usable(board: Board, settings: Settings) -> tuple[float, float]:
    return board.length - 2 * settings.end_margin, board.width - 2 * settings.edge_margin


def _new_board(piece: Piece, group: GroupPlan, boards: list[Board], left: dict, settings: Settings,
               rest: list[Piece] = ()):
    """The first board the workshop has (and has left) that takes the piece, else a board to buy: the usual width
    (wider in steps for a wider part), and the shortest length in steps that takes the parts still to place."""
    for board in boards:
        length, width = _usable(board, settings)
        if (board.count == 0 or left[id(board)] > 0) and piece.length <= length and piece.width <= width:
            if board.count:
                left[id(board)] -= 1
            return PlannedBoard(board, len(group.boards) + 1, board.count == 0)
    width = max(settings.board_width,
                math.ceil((piece.width + 2 * settings.edge_margin) / WIDTH_STEP - 1e-9) * WIDTH_STEP)
    if width > WIDEST_BOARD:
        return None
    longest = max(settings.board_length, math.ceil((piece.length + 2 * settings.end_margin) / LENGTH_STEP - 1e-9)
                  * LENGTH_STEP)
    shortest = max(min(SHORTEST_BOARD, longest),
                   math.ceil((piece.length + 2 * settings.end_margin) / LENGTH_STEP - 1e-9) * LENGTH_STEP)
    # The length that uses the board best for the parts still to place (tried on a board of its own), the shorter
    # on a tie: a board for one long part is not bought twice as long.
    best = None
    length = shortest
    while length <= longest + 1e-9:
        trial = PlannedBoard(Board(piece.species, piece.thickness, length, width), 0, True)
        group_trial = GroupPlan(piece.species, piece.thickness, [trial])
        for item in rest or [piece]:
            _place(item, group_trial, settings, only=trial)
        used = sum(p.length * p.width for p in trial.pieces()) / (length * width)
        if best is None or used > best[0] + 1e-9:
            best = (used, length)
        length += LENGTH_STEP
    length = best[1]
    return PlannedBoard(Board(piece.species, piece.thickness, length, width), len(group.boards) + 1, True)


def _place(piece: Piece, group: GroupPlan, settings: Settings, only: PlannedBoard | None = None) -> bool:
    kerf = settings.kerf
    boards = [only] if only is not None else group.boards
    # 1. an open strip: as long as needed and the least width over.
    best = None
    for board in boards:
        for section in board.sections:
            if section.length < piece.length - 1e-9:
                continue
            for strip in section.strips:
                start = strip.used + (kerf if strip.parts else 0.0)
                if strip.width >= piece.width - 1e-9 and start + piece.length <= section.length + 1e-9:
                    waste = strip.width - piece.width
                    if best is None or waste < best[0]:
                        best = (waste, strip, start)
    if best is not None:
        _, strip, start = best
        strip.parts.append((piece, start))
        strip.used = start + piece.length
        return True
    # 2. a new strip ripped from a section long enough.
    for board in boards:
        _, width = _usable(board.board, settings)
        for section in board.sections:
            start = section.used + (kerf if section.strips else 0.0)
            if section.length >= piece.length - 1e-9 and start + piece.width <= width + 1e-9:
                strip = Strip(start, piece.width, [(piece, 0.0)], piece.length)
                section.strips.append(strip)
                section.used = start + piece.width
                return True
    # 3. a new section crosscut from a board long enough.
    for board in boards:
        length, width = _usable(board.board, settings)
        start = board.used + (kerf if board.sections else 0.0)
        if start + piece.length <= length + 1e-9 and piece.width <= width + 1e-9:
            section = Section(start, piece.length, [Strip(0.0, piece.width, [(piece, 0.0)], piece.length)],
                              piece.width)
            board.sections.append(section)
            board.used = start + piece.length
            return True
    return False


# ---------------------------------------------------------------------------------------------- the cut list
def section_name(index: int) -> str:
    return chr(ord("A") + index) if index < 26 else f"S{index + 1}"


def cut_steps(board: PlannedBoard, settings: Settings) -> list[str]:
    """The saw cuts of one board in the order the workshop makes them."""
    steps = [tr("Trim {margin} mm off each end (checks).", margin=f"{settings.end_margin:g}")]
    for index, section in enumerate(board.sections):
        at = settings.end_margin + section.x + section.length
        steps.append(tr("Crosscut at {at} mm from the end: section {name}, {length} mm long.", at=f"{at:g}",
                        name=section_name(index), length=f"{section.length:g}"))
    for index, section in enumerate(board.sections):
        widths = " | ".join(f"{strip.width:g}" for strip in section.strips)
        if len(section.strips) == 1:
            steps.append(tr("Rip section {name} to {width} mm ({margin} mm off each edge).", name=section_name(index),
                            width=widths, margin=f"{settings.edge_margin:g}"))
        else:
            steps.append(tr("Rip section {name} into {count} strips: {widths} mm ({margin} mm off each edge).",
                            name=section_name(index), count=len(section.strips), widths=widths,
                            margin=f"{settings.edge_margin:g}"))
        for number, strip in enumerate(section.strips, 1):
            parts = ", ".join(f"{piece.label} ({piece.length:g})" for piece, _ in strip.parts)
            steps.append(tr("Crosscut strip {name}{number}: {parts}.", name=section_name(index), number=number,
                            parts=parts))
    return steps


__all__ = ["Board", "BoardPlan", "GroupPlan", "Piece", "PlannedBoard", "Settings", "cut_steps", "plan_boards"]
