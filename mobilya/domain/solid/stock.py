"""Stock list of a solid-wood piece: net and rough sizes, volume, board feet, yield, weight, cost.

Grain always runs along the length of a part. Net sizes are the finished blanks (tenons
included); rough sizes add the workshop allowances and round the thickness up to the next sawn
board thickness. The timber to buy is the rough volume plus a waste factor (knots, splits,
offcuts), which gives the yield.
"""
from dataclasses import dataclass, replace
import math
import re

from mobilya.domain.hardware import HardwareItem
from mobilya.i18n import tr
from .joints import Joint
from .model import FIGURE8_DIAMETER, SolidFurniture
from .species import WoodSpecies

LENGTH_ALLOWANCE = 50.0      # rough-cut over-length: planer snipe and squaring to length, 25 mm each end (the
                             # boards' checked ends are the waste factor here, the end margin in the board plan)
WIDTH_ALLOWANCE = 10.0       # ripping and jointing the edges
PLANING_ALLOWANCE = 5.0      # planing both faces flat from sawn stock
SAWN_THICKNESSES = (20, 26, 32, 40, 52, 65, 80, 100, 120)
DEFAULT_WASTE = 0.25         # share added to the rough volume for defects and offcuts
BOARD_FOOT_M3 = 0.0023597372   # 1 board foot = 144 cubic inches
SHAPE_NOTES = {"turned": "turned from a square", "tapered": "tapered on the inside faces",
               "sawn": "sawn from a wider board", "glued": "glued up edge to edge", "offcut": "cut from offcuts",
               "splayed": "splayed: both ends cut level at a compound angle"}


@dataclass(frozen=True)
class StockRow:
    part_name: str
    piece: str
    quantity: int
    species: str
    net: tuple[float, float, float]        # length (grain) × width × thickness, mm
    rough: tuple[float, float, float]
    note: str = ""
    role: str = ""
    group: str = ""
    finished_m3: float = 0.0               # volume after shaping and joints, whole row
    part_id: str = ""                      # production ID(s), e.g. "M1-S2-01" (stage E1)

    @property
    def net_m3(self) -> float:
        return self.quantity * math.prod(self.net) / 1e9

    @property
    def rough_m3(self) -> float:
        return self.quantity * math.prod(self.rough) / 1e9


def sawn_thickness(net: float) -> float:
    """The thinnest sawn board that still leaves the planing allowance."""
    wanted = net + PLANING_ALLOWANCE
    return float(next((t for t in SAWN_THICKNESSES if t >= wanted - 1e-9), math.ceil(wanted)))


def rough_size(net: tuple[float, float, float]) -> tuple[float, float, float]:
    length, width, thickness = net
    return length + LENGTH_ALLOWANCE, width + WIDTH_ALLOWANCE, sawn_thickness(thickness)


def stock_rows(spec: SolidFurniture, piece: str = "", unit_id: str = "") -> list[StockRow]:
    """`unit_id` (e.g. ``M1-S2``) gives every row its production ID ``M1-S2-<part number>``."""
    from mobilya.domain.production import production_id, solid_part_code

    def part_id(role: str) -> str:
        return production_id("", unit_id, solid_part_code(role)) if unit_id else ""
    rows = []
    plural = spec.plank_count > 1
    for part in spec.parts():
        shape = part.shape or ("glued" if part.group in ("top", "seat") and plural else "")
        note = tr(SHAPE_NOTES[shape]) if shape else ""
        rows.append(StockRow(part.name, piece, 1, part.species or spec.species,
                             tuple(round(v, 1) for v in part.blank),
                             tuple(round(v, 1) for v in rough_size(part.blank)), note, part.role, part.group,
                             part.volume() / 1e9, part_id(part.role)))
    for extra in spec.assembly().extras:
        rows.append(StockRow(extra.name, piece, extra.quantity, spec.species, extra.blank, rough_size(extra.blank),
                             tr("cut from offcuts"), extra.key, "extra", extra.quantity * math.prod(extra.blank) / 1e9,
                             part_id(extra.key)))
    return rows


# The name of a row of identical blanks of different parts: their family (a role without its side or number).
FAMILY_ROLE = re.compile(r"(?P<family>leg|back_leg|apron|seat_rail|stretcher|foot|bearer|post|arm|back_rail|back_slat|"
                         r"top|seat|shelf)_(?P<side>fl|fr|bl|br|l|r|front|back|left|right|middle|top|bottom|\d+)")
FAMILY_NAMES = {"leg": "Legs", "back_leg": "chair|Back legs", "apron": "Aprons", "seat_rail": "Seat rails",
                "stretcher": "Stretchers", "foot": "Feet", "bearer": "Bearers", "post": "Posts", "arm": "Arms",
                "back_rail": "Back rails", "back_slat": "Back slats", "top": "solid|Top", "seat": "Seat",
                "shelf": "Shelf"}
LEG_PAIRS = {frozenset(("fl", "fr")): "Front legs", frozenset(("bl", "br")): "Back legs",
             frozenset(("fl", "bl")): "Left legs", frozenset(("fr", "br")): "Right legs"}
SIDE_PAIRS = {frozenset(("front", "back")): "{parts}, front and back", frozenset(("left", "right")): "{parts}, left and right",
              frozenset(("l", "r")): "{parts}, left and right"}


def group_stock(rows: list[StockRow]) -> list[StockRow]:
    """Identical blanks of one species and piece in one row (four legs → 4 ×), named after what they are: their own
    name when it is one part's, else their family ("Feet", "Back rails"), told apart by their sides where the piece
    has two rows of one family ("Aprons, front and back")."""
    from mobilya.domain.production import join_ids
    grouped: dict[tuple, StockRow] = {}
    roles: dict[tuple, list[str]] = {}
    seen: dict[tuple, set[str]] = {}
    for row in rows:
        key = (row.piece, row.species, row.net, row.rough, row.note, row.group)
        known = grouped.get(key)
        roles.setdefault(key, []).append(row.role)
        seen.setdefault(key, set()).add(row.part_name)
        if known is None:
            grouped[key] = row
            continue
        grouped[key] = StockRow(known.part_name, row.piece, known.quantity + row.quantity, row.species, row.net,
                                row.rough, row.note, known.role, row.group, known.finished_m3 + row.finished_m3,
                                join_ids([known.part_id, row.part_id]))
    names = {}
    for key, row in grouped.items():
        names[key] = row.part_name if len(seen[key]) == 1 else _family_name(row, roles[key])
    # Two rows of one piece with the same family name: tell them apart by their sides.
    family = dict(names)
    for key, row in grouped.items():
        clash = [k for k in grouped if k[0] == key[0] and k != key and family[k] == family[key]]
        sides = _sides(roles[key])
        if clash and sides in SIDE_PAIRS and len(seen[key]) > 1:
            names[key] = tr(SIDE_PAIRS[sides], parts=family[key])
    return [replace(row, part_name=names[key]) for key, row in grouped.items()]


def _sides(roles: list[str]) -> frozenset:
    matches = [FAMILY_ROLE.fullmatch(role) for role in roles]
    if not all(matches) or len({m.group("family") for m in matches}) != 1:
        return frozenset()
    return frozenset(m.group("side") for m in matches)


def _family_name(row: StockRow, roles: list[str]) -> str:
    from .model import GROUP_NAMES, SHELF_RAIL_NAMES
    matches = [FAMILY_ROLE.fullmatch(role) for role in roles]
    families = {m.group("family") for m in matches if m}
    if all(matches) and len(families) == 1:
        family = families.pop()
        sides = frozenset(m.group("side") for m in matches)
        if family == "leg" and sides in LEG_PAIRS:
            return tr(LEG_PAIRS[sides])
        if family == "stretcher" and row.part_name in {tr(name) for name in SHELF_RAIL_NAMES.values()}:
            return tr("Shelf rails")
        return tr(FAMILY_NAMES[family])
    return tr(GROUP_NAMES[row.group]) if row.group in GROUP_NAMES else row.part_name


@dataclass(frozen=True)
class SpeciesTotal:
    species: WoodSpecies
    net_m3: float
    rough_m3: float
    finished_m3: float
    waste: float

    @property
    def purchase_m3(self) -> float:
        return self.rough_m3 * (1 + self.waste)

    @property
    def board_feet(self) -> float:
        return self.purchase_m3 / BOARD_FOOT_M3

    @property
    def yield_share(self) -> float:
        return self.net_m3 / self.purchase_m3 if self.purchase_m3 else 0.0

    @property
    def weight(self) -> float:
        """Finished weight in kg."""
        return self.finished_m3 * self.species.density

    @property
    def cost(self) -> float:
        return self.purchase_m3 * self.species.price


def totals(rows: list[StockRow], species: dict[str, WoodSpecies], waste: float = DEFAULT_WASTE) -> list[SpeciesTotal]:
    """Per species, in the order they first appear."""
    result: dict[str, list[float]] = {}
    for row in rows:
        values = result.setdefault(row.species, [0.0, 0.0, 0.0])
        values[0] += row.net_m3
        values[1] += row.rough_m3
        values[2] += row.finished_m3
    return [SpeciesTotal(species[name], net, rough, finished, waste) for name, (net, rough, finished) in result.items()]


# ---------------------------------------------------------------------- hardware
def solid_hardware(spec: SolidFurniture) -> list[HardwareItem]:
    """Fasteners, dowels and screws of the piece; keys are stable for prices."""
    assembly = spec.assembly()
    items: list[HardwareItem] = []
    fasteners = len(assembly.fasteners)
    if fasteners and spec.top_fixing == "figure8":
        items.append(HardwareItem("solid_figure8", tr("Figure-8 top fastener Ø{diameter}",
                                                      diameter=f"{FIGURE8_DIAMETER:g}"), fasteners, tr("pcs")))
        items.append(HardwareItem("solid_screw_4x16", tr("Screw 4×16 (figure-8 fasteners)"), 2 * fasteners, tr("pcs")))
    elif fasteners:
        items.append(HardwareItem("solid_screw_4.5x30", tr("Screw 4.5×30 (wooden buttons)"), fasteners, tr("pcs")))
    dowels: dict[tuple[float, float], int] = {}
    for joint in assembly.joints:
        if joint.kind == "dowel":
            key = (joint.thickness, joint.dowel_length)
            dowels[key] = dowels.get(key, 0) + joint.count
    for (diameter, length), count in sorted(dowels.items()):
        items.append(HardwareItem(f"solid_dowel_{diameter:g}x{length:g}",
                                  tr("Fluted beech dowel Ø{diameter}×{length}", diameter=f"{diameter:g}",
                                     length=f"{length:g}"), count, tr("pcs")))
    slats = sum(1 for p in assembly.parts if p.group == "shelf")
    if slats:
        items.append(HardwareItem("solid_screw_4x40", tr("Screw 4×40 (shelf slats, two at each end)"), 4 * slats,
                                  tr("pcs")))
    if spec.kind == "trestle":
        from .trestle import screw_points
        items.append(HardwareItem("solid_screw_5x70", tr("Screw 5×70 with washer (top to the bearers, in slots)"),
                                  2 * len(screw_points(spec)), tr("pcs")))
    if spec.is_chair:
        items.append(HardwareItem("solid_corner_block_screw", tr("Screw 4.5×50 (seat through the corner blocks)"), 8,
                                  tr("pcs")))
    glue_joints = sum(1 for j in assembly.joints)
    if glue_joints:
        items.append(HardwareItem("solid_glue", tr("Wood glue D3 (joints and glue-up)"), 1, tr("bottle")))
    return items


def joint_summary(joints: tuple[Joint, ...]) -> list[tuple[str, int, str]]:
    """(joint description, count, kind) of identical joints."""
    counts: dict[tuple[str, str], int] = {}
    for joint in joints:
        key = (joint.describe(), joint.kind)
        counts[key] = counts.get(key, 0) + 1
    return [(text, count, kind) for (text, kind), count in counts.items()]
