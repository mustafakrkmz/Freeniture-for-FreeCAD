"""Technical drawing PDF: one A4 landscape sheet per cabinet, at a true standard scale.

Each sheet shows the front view with fronts, the interior front view without fronts and
the side section, all at the same scale, plus a title block (antet). E+: a column on the right
holds a pictorial view ("Perspektif görünüm", isometric, not to scale) and, for cabinets with
doors or drawers, a small one without the fronts; the notes shrink to fit their box, so views,
pictures, notes and title block never overlap (``sheet_layout``).

After each cabinet's sheet comes one sheet per part, in the order of the cabinet: its front, side and top views
at a true scale (first-angle projection; the front view is always the large face of the board, the side and top
views its edges), with its holes and grooves, its pictorial view, and the Code 128 barcode and QR code of its
production ID, as on its label (``part_sheet_layout``). The boards of bound parts and canvases get a sheet too
(``board_sheet``, from their cut-list rows): a board cut to a shape is drawn as it is cut, every edge with its length.
"""
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from mobilya.domain.material_names import shown as material_label
from mobilya import i18n
from mobilya import units
from mobilya.ui.qt import QMarginsF, QPointF, QPolygonF, QRectF, Qt
from mobilya.ui.qt import QColor, QFont, QPageLayout, QPageSize, QPainter, QPdfWriter, QPen, font_points

from mobilya.domain.cabinet import (
    Cabinet, CabinetPart, back_name, corner_name, cutout_kind_name, handle_name, overlay_name,
)
from mobilya.domain.drilling import AXIS_INDEX, drilling_plan, face_name, leg_positions
from mobilya.domain.production import part_code, production_id
from mobilya.domain.hardware import hinge_description, widest_door_hinges
from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.ui.pdf_files import publish, temporary_pdf
from mobilya.ui.drawings import (
    ELEVATION_INSETS, GROUP_FILL, OUTLINE, PLAN_INSETS, SECTION_INSETS, _dimension, _font, drawing_extent,
    paint_elevation, paint_plan, paint_section, plan_span, section_span, shows_plan,
)
from mobilya.ui.labels_pdf import paint_code128, paint_qr
from mobilya.ui.pictorial_paint import paint_pictorial

DPI = 96                      # device units: fonts and pen widths behave like on screen
PX_PER_MM = DPI / 25.4
PAGE_W, PAGE_H = 297.0, 210.0
MARGIN = 10.0
TITLE_H = 34.0
STANDARD_SCALES = (1, 2, 5, 10, 15, 20, 25, 50, 100)
VIEW_GAP_PX = 8
PADDING_PX = 4
PICTORIAL_MIN, PICTORIAL_MAX = 55.0, 95.0   # mm: the column with the pictorial views on the right of the sheet
INSIDE_SHARE = 0.4            # of that column for the small view without fronts
NOTE_POINTS = (7.5, 7.0, 6.5, 6.0, 5.5)
PART_COLUMN = 80.0            # mm: the pictorial view, barcode and QR code of a part sheet, on the right
PART_INSETS = (12, 22, 44, 34)  # px around each view of a part: title above, dimensions below and on the right
BARCODE_H, QR_SIDE = 16.0, 38.0  # mm
ID_TEXT_PX = 14               # the ID in letters under the barcode
BAND_EDGE = QColor("#2f7d4f")  # a banded edge of a board cut to a shape
HOLE_PEN = QColor("#b3261e")  # holes and grooves on the part views
PROFILE_PEN = QColor("#d35400")  # November 2026: edge profiles (chamfer, roundover, cove) on the part views


@dataclass(frozen=True)
class DrawingSheet:
    label: str
    cabinet: Cabinet
    elevation: float = 0.0
    code: str = ""              # production ID of the cabinet (stage E1), e.g. "M1-D3"; parts are <code>-NN
    extra: tuple = ()           # the holes and grooves bound parts' joints make in it (``drilling.model_extra``)
    boards: tuple = ()          # the cut-list rows of the bound parts placed in it: a sheet each after its parts
    hosted: tuple = ()          # those boards as parts in its frame (``bound_joints.boards_of``): in its views

    def __post_init__(self) -> None:          # a hung cabinet's sides show their bottom edges (edge banded)
        object.__setattr__(self, "cabinet", self.cabinet.placed(self.elevation))


def _view_sizes(cabinet: Cabinet, denominator: int) -> list[tuple[float, float]]:
    """Front view, inside view and the side section (a plan view for corner units), in device px."""
    k = PX_PER_MM / denominator
    low, high = drawing_extent(cabinet)
    width, height = high[0] - low[0], high[2] - low[2]
    if shows_plan(cabinet):                 # December 2026: a bent vertical edge as well
        (x0, x1), (y0, y1) = plan_span(cabinet)
        third = (x1 - x0, y1 - y0)
    else:
        near, far = section_span(cabinet)
        third = (far - near, height)
    sizes = []
    for (span_u, span_v), insets in (((width, height), ELEVATION_INSETS), ((width, height), ELEVATION_INSETS),
                                     (third, PLAN_INSETS if shows_plan(cabinet) else SECTION_INSETS)):
        sizes.append((span_u * k + insets[0] + insets[2], span_v * k + insets[1] + insets[3]))
    return sizes


def views_width(cabinet: Cabinet, denominator: int) -> float:
    sizes = _view_sizes(cabinet, denominator)
    return sum(w for w, _ in sizes) + VIEW_GAP_PX * (len(sizes) - 1)


def choose_scale(cabinet: Cabinet, area_width_px: float, area_height_px: float, reserve_px: float = 0.0) -> int:
    """Largest standard scale (smallest denominator) at which all three views fit (``reserve_px`` kept free)."""
    for denominator in STANDARD_SCALES:
        sizes = _view_sizes(cabinet, denominator)
        if views_width(cabinet, denominator) + reserve_px <= area_width_px \
                and max(h for _, h in sizes) <= area_height_px:
            return denominator
    return STANDARD_SCALES[-1]


def _mm(value: float) -> float:
    return value * PX_PER_MM


def _border() -> QRectF:
    return QRectF(_mm(MARGIN), _mm(MARGIN), _mm(PAGE_W - 2 * MARGIN), _mm(PAGE_H - 2 * MARGIN))


def view_area() -> QRectF:
    """Drawing area inside the border, above the title block (views and the pictorial column share it)."""
    border = _border()
    return QRectF(border.left() + PADDING_PX, border.top() + PADDING_PX, border.width() - 2 * PADDING_PX,
                  border.height() - _mm(TITLE_H) - 3 * PADDING_PX)


def has_fronts(cabinet: Cabinet) -> bool:
    return any(part.group == "front" for part in cabinet.parts())


def sheet_layout(cabinet: Cabinet, inside_view: bool = True) -> dict[str, QRectF]:
    """Where everything goes on the sheet (device px): views, pictorial(s), title block and notes."""
    border = _border()
    full = view_area()
    block = QRectF(border.right() - _mm(120), border.bottom() - _mm(TITLE_H), _mm(120), _mm(TITLE_H))
    # The views get the largest scale that leaves the narrowest column free; the column takes what is left.
    gap = 2 * VIEW_GAP_PX
    denominator = choose_scale(cabinet, full.width(), full.height(), _mm(PICTORIAL_MIN) + gap)
    width = min(max(full.width() - views_width(cabinet, denominator) - gap, _mm(PICTORIAL_MIN)), _mm(PICTORIAL_MAX))
    column = QRectF(full.right() - width, full.top(), width, full.height())
    layout = {"border": border, "block": block,
              "views": QRectF(full.left(), full.top(), column.left() - gap - full.left(), full.height()),
              "notes": QRectF(border.left() + 8, block.top(), block.left() - border.left() - 20, block.height() - 4)}
    if inside_view and has_fronts(cabinet):
        split = column.height() * (1 - INSIDE_SHARE)
        layout["pictorial"] = QRectF(column.left(), column.top(), column.width(), split - VIEW_GAP_PX / 2)
        layout["inside"] = QRectF(column.left(), column.top() + split + VIEW_GAP_PX / 2, column.width(),
                                  column.height() - split - VIEW_GAP_PX / 2)
    else:
        layout["pictorial"] = column
    return layout


def paint_notes(painter: QPainter, rect: QRectF, lines: list[str]) -> QRectF:
    """The notes in the largest size that fits the box (bottom-aligned); lines that never fit end in "…"."""
    flags = Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap
    font = QFont("Segoe UI")
    shown = list(lines)
    while True:
        text = tr("Notes:") + "\n" + "\n".join("• " + n for n in shown)
        for points in NOTE_POINTS:
            font.setPointSizeF(font_points(painter, points))
            painter.setFont(font)
            needed = painter.fontMetrics().boundingRect(rect.toRect(), int(flags), text)
            if needed.height() <= rect.height():
                painter.setPen(QColor("#263445"))
                painter.drawText(rect, int(flags), text)
                return QRectF(needed)
        if len(shown) <= 1:
            break
        shown = shown[:-2] + ["…"]          # drop the last note (and an earlier "…"), mark the cut
    painter.setPen(QColor("#263445"))
    painter.drawText(rect, int(flags), text)
    return rect


def _title_block(painter: QPainter, rect: QRectF, rows: list[tuple[str, str]]) -> None:
    painter.save()
    painter.setPen(QPen(QColor("#263445"), 1.2))
    painter.drawRect(rect)
    row_h = rect.height() / len(rows)
    key_w = rect.width() * 0.26
    font = QFont("Segoe UI")
    for index, (key, value) in enumerate(rows):
        top = rect.top() + index * row_h
        if index:
            painter.drawLine(int(rect.left()), int(top), int(rect.right()), int(top))
        font.setPointSizeF(font_points(painter, 7))
        font.setBold(False)
        painter.setFont(font)
        painter.setPen(QColor("#697b8f"))
        painter.drawText(QRectF(rect.left() + 4, top, key_w - 6, row_h), Qt.AlignmentFlag.AlignVCenter, key)
        font.setPointSizeF(font_points(painter, 8.5 if index else 10))
        font.setBold(index == 0)
        painter.setFont(font)
        painter.setPen(QColor("#263445"))
        painter.drawText(QRectF(rect.left() + key_w, top, rect.width() - key_w - 4, row_h),
                         Qt.AlignmentFlag.AlignVCenter, value)
    painter.drawLine(int(rect.left() + key_w - 2), int(rect.top()), int(rect.left() + key_w - 2), int(rect.bottom()))
    painter.restore()


def _door_style_text(cabinet: Cabinet) -> str:
    """slab / framed (with the frame width) / glass — every style the doors have (O1: one door may differ)."""
    texts = {"slab": tr("slab"), "framed": tr("framed, {frame} mm frame", frame=units.size(cabinet.frame_width)),
             "glass": tr("glass")}
    if not cabinet.overrides:
        return texts["framed"] if cabinet.door_style == "framed" else texts["slab"]
    styles = {"glass" if leaf.glass else "framed" if leaf.framed else "slab" for leaf in cabinet.door_leaves()}
    return " / ".join(texts[style] for style in ("slab", "framed", "glass") if style in styles)


def _shelves_moved(cabinet: Cabinet) -> bool:
    return any(o.key in ("rows", "height", "deleted") and o.role.startswith("shelf_") for o in cabinet.overrides)


def _notes(cabinet: Cabinet, elevation: float = 0.0) -> list[str]:
    notes = [tr("Carcass {material} {thickness} mm, back {back} {back_thickness} mm.", material=material_label(cabinet.material),
                thickness=f"{cabinet.panel_thickness:g}", back=material_label(cabinet.back_material),
                back_thickness=f"{cabinet.back_thickness:g}")]
    if cabinet.has_plinth:
        notes.append(tr("Plinth {height} mm, set back {setback} mm from the front.",
                        height=units.size(cabinet.plinth_height), setback=units.size(cabinet.plinth_setback)))
    elif cabinet.on_feet:
        from mobilya.domain.legs import describe
        notes.append(tr("{base}, {count} pieces.", count=len(leg_positions(cabinet)), base=describe(
            cabinet.leg_model, cabinet.leg_length, cabinet.leg_top, cabinet.leg_bottom, cabinet.leg_colour,
            cabinet.leg_accent, cabinet.leg_rods)))
        if cabinet.clip_plinth:
            notes.append(tr("Plinth {height} mm clipped on the legs, set back {setback} mm from the front.",
                            height=units.size(cabinet.plinth_height), setback=units.size(cabinet.plinth_setback)))
    if cabinet.plinth_back:
        notes.append(tr("Back plinth {setback} mm in from the back.", setback=f"{cabinet.plinth_back_setback:g}"))
    if cabinet.plinth_support_centres:
        notes.append(tr("Plinth supports at {positions} mm from the left side (centres): screwed through the plinths "
                        "into their ends.", positions=", ".join(f"{c:g}" for c in cabinet.plinth_support_centres)))
    if cabinet.is_corner:
        if cabinet.corner_type == "l_shape":
            notes.append(tr("{shape}: arms {width} and {corner} mm, corner on the {side}.",
                            shape=corner_name(cabinet.corner_type), width=units.size(cabinet.width),
                            corner=units.size(cabinet.corner_width), side=_side(cabinet.corner_side)))
        else:
            notes.append(tr("{shape}: blind part {blind} mm on the {side}, corner filler {filler} mm.",
                            shape=corner_name(cabinet.corner_type), blind=units.size(cabinet.blind_width),
                            side=_side(cabinet.corner_side), filler=units.size(cabinet.corner_filler)))
    if cabinet.partition_count:
        widths = " / ".join(units.size(w) if units.imperial() else i18n.number(round(w, 1))
                            for w in cabinet.bay_clear_widths())
        notes.append(tr("{count} partitions; bays {widths} mm clear.", count=cabinet.partition_count, widths=widths))
    if cabinet.back_type != "surface":
        notes.append(tr("Back: {back}.", back=back_name(cabinet.back_type)))
    if cabinet.total_doors:
        width, height = cabinet.door_size
        positions = ", ".join(i18n.number(p) for p in widest_door_hinges(cabinet))
        style = _door_style_text(cabinet)
        notes.append(tr("{count} doors {width}×{height} mm ({style}), gap {gap} mm; hinge cups {positions} mm from "
                        "the bottom.", count=cabinet.total_doors, width=units.size(width), height=units.size(height),
                        style=style, gap=f"{cabinet.front_gap:g}", positions=positions))
        notes.append(tr("Hinges: {type}.", type=hinge_description(cabinet)))
    if cabinet.has_fronts:
        notes.append(tr("Fronts: {fit} · handle: {handle}.", fit=overlay_name(cabinet.door_overlay),
                        handle=handle_name(cabinet.handle_type) + (f" {cabinet.handle_spacing:g} mm"
                                                                   if cabinet.handle_spacing else "")))
    if cabinet.drawer_count:
        mode = tr("equally split") if cabinet.auto_drawers else tr("{height} mm pitch",
                                                                   height=units.size(cabinet.drawer_height))
        notes.append(tr("{count} drawers ({mode}), slide {length} mm.", count=cabinet.total_drawers, mode=mode,
                        length=f"{cabinet.drawer_slide_length_resolved:g}"))
    shelves = sum(1 for p in cabinet.parts() if p.group == "shelf" and not p.role.endswith("_b"))
    if shelves and cabinet.has_upper_zone and _shelves_moved(cabinet):
        notes.append(tr("{count} shelves; some are placed by part exceptions (see below).", count=shelves))
    elif shelves and cabinet.has_upper_zone:
        notes.append(tr("{count} shelves, clear spacing {gap} mm.", count=shelves,
                        gap=units.size(cabinet.shelf_gap, ".1f")))
    fillers = [(tr("left"), cabinet.filler_left), (tr("right"), cabinet.filler_right), (tr("top"), cabinet.filler_top)]
    fillers = [f"{name} {units.size(value)}" for name, value in fillers if value]
    if fillers:
        notes.append(units.header(tr("Fillers (mm): {fillers}.", fillers=", ".join(fillers))))
    if cabinet.worktop_thickness:
        notes.append(tr("Worktop {thickness} mm {material}, {overhang} mm in front of the doors.",
                        thickness=f"{cabinet.worktop_thickness:g}", material=material_label(cabinet.worktop_material),
                        overhang=units.size(cabinet.worktop_overhang)))
    ends = [name for name, on in ((tr("left"), cabinet.end_panel_left), (tr("right"), cabinet.end_panel_right),
                                  (tr("back"), cabinet.end_panel_back)) if on]
    if ends:                          # K+
        notes.append(tr("Decor panels: {sides}.", sides=", ".join(ends)))
    if cabinet.duct_diameter:
        from mobilya.domain.cabinet import DUCT_CLEARANCE
        notes.append(tr("Duct hole Ø{hole} mm through the boards above the hood (Ø{duct} mm duct).",
                        hole=f"{cabinet.duct_diameter + DUCT_CLEARANCE:g}", duct=f"{cabinet.duct_diameter:g}"))
    if cabinet.worktop_back_overhang:
        notes.append(tr("Worktop {overhang} mm beyond the back (seating side).",
                        overhang=units.size(cabinet.worktop_back_overhang)))
    if cabinet.cutout != "none":
        notes.append(tr("{kind} cut-out {width}×{depth} mm, centre {centre} mm from the left side.",
                        kind=cutout_kind_name(cabinet.cutout, cabinet.cutout_shape), width=units.size(cabinet.cutout_width),
                        depth=units.size(cabinet.cutout_depth), centre=units.size(sum(cabinet.cutout_span()) / 2)))
    if cabinet.overrides:               # stage O1: what is made differently from the rule
        from mobilya.domain.cabinet_exceptions import exception_notes
        notes.extend(exception_notes(cabinet, elevation))
    if cabinet.bends:                   # December 2026: each bent edge, its radius and its kerfs
        from mobilya.domain.bends import edge_name
        for part in cabinet.parts():
            for bend in part.bends:
                notes.append(tr("{edge}: R{radius}", edge=edge_name(bend.edge), radius=f"{bend.radius:g}") + " · " +
                             bend.kerfs.text() + ".")
    return notes


def _side(side: str) -> str:
    return tr("left") if side == "left" else tr("right")


def _paint_sheet(painter: QPainter, sheet: DrawingSheet, project: str, page: int, pages: int,
                 inside_view: bool = True) -> dict:
    """Paint one sheet; returns what went where (device px), for the layout checks."""
    from mobilya.services.pictorial import cabinet_direction, cabinet_solids, picture
    cabinet = sheet.cabinet
    layout = sheet_layout(cabinet, inside_view)
    border = layout["border"]
    painter.setPen(QPen(QColor("#263445"), 1.6))
    painter.drawRect(border)
    area = layout["views"]
    denominator = choose_scale(cabinet, area.width(), area.height())     # the same scale sheet_layout chose
    k = PX_PER_MM / denominator
    sizes = _view_sizes(cabinet, denominator)
    total = sum(w for w, _ in sizes) + VIEW_GAP_PX * (len(sizes) - 1)
    left = area.left() + (area.width() - total) / 2
    titles = (tr("Front view"), tr("Inside view (without doors)"),
              tr("Plan view") if shows_plan(cabinet) else tr("Side section"))
    drawn: dict = {"views": [], "block": layout["block"]}
    for index, (width, height) in enumerate(sizes):
        rect = QRectF(left, area.top() + (area.height() - height) / 2, width, height)
        drawn["views"].append(rect)
        if index == 2 and shows_plan(cabinet):
            paint_plan(painter, rect, cabinet, titles[index], px_per_mm=k, extra=sheet.hosted)
        elif index == 2:
            paint_section(painter, rect, cabinet, titles[index], px_per_mm=k, extra=sheet.hosted)
        else:
            paint_elevation(painter, rect, cabinet, index == 0, titles[index], px_per_mm=k,
                            elevation=sheet.elevation, extra=sheet.hosted)
        left += width + VIEW_GAP_PX
    direction = cabinet_direction(cabinet)
    drawn["pictorial"] = layout["pictorial"]
    drawn["picture"] = paint_pictorial(painter, layout["pictorial"], picture(cabinet_solids(cabinet, True,
                                                                                            sheet.elevation,
                                                                                            sheet.hosted),
                                                                             direction),
                                       tr("Perspective view"), tr("isometric, not to scale"))
    if "inside" in layout:
        drawn["inside"] = layout["inside"]
        paint_pictorial(painter, layout["inside"], picture(cabinet_solids(cabinet, False, sheet.elevation,
                                                                          sheet.hosted), direction),
                        tr("Without doors and drawer fronts"))
    block = layout["block"]
    width, depth, height = cabinet.outer_size
    if cabinet.corner_type == "l_shape":
        depth = cabinet.corner_width
    _title_block(painter, block, [
        (tr("Cabinet"), f"{sheet.label}   ·   {sheet.code}" if sheet.code else sheet.label),
        (tr("Project"), project or tr("Furniture project")),
        (tr("Outside size"), f"{units.size(width)} × {units.size(height)} × {units.size(depth)}{units.mm_suffix()} "
                             f"({tr('W × H × D (mm)').split(' (')[0]})"),
        (tr("Scale"), f"1:{denominator}   ·   "
                      f"{tr('dimensions in inches, holes in mm') if units.imperial() else tr('dimensions in mm')}"),
        (tr("Date / Page"), f"{datetime.now():%d.%m.%Y}   ·   {page}/{pages}"),
    ])
    drawn["notes"] = paint_notes(painter, layout["notes"], _notes(cabinet, sheet.elevation))
    return drawn


def part_ids(sheet: DrawingSheet) -> dict[str, str]:
    """Production ID of every part of the sheet's cabinet (as on the cut list and the labels); empty without a code."""
    return {p.role: production_id("", sheet.code, part_code(p.role)) if sheet.code else ""
            for p in sheet.cabinet.parts()}


def part_view_axes(part: CabinetPart) -> list[tuple[str, str]]:
    """(right, up) axes of the front, side and top views: the front looks at the large face (upright as the part
    stands when it stands, else its short side up), the side at the end edge and the top at the long edge, lined up
    with the front (first-angle projection)."""
    thickness = part.thickness_axis
    in_plane = [a for a in "XYZ" if a != thickness]
    up = "Z" if "Z" in in_plane else part.plane_axes()[1][0]
    right = next(a for a in in_plane if a != up)
    return [(right, up), (thickness, up), (right, thickness)]


def _part_spans(part: CabinetPart) -> list[tuple[float, float]]:
    """Width and height of the front, side and top views, mm."""
    return [(part.size[AXIS_INDEX[u]], part.size[AXIS_INDEX[v]]) for u, v in part_view_axes(part)]


def _part_view_sizes(part: CabinetPart | None, denominator: int, spans: list | None = None
                     ) -> list[tuple[float, float]]:
    k = PX_PER_MM / denominator
    left, top, right, bottom = PART_INSETS
    return [(u * k + left + right, v * k + top + bottom) for u, v in (spans or _part_spans(part))]


def choose_part_scale(part: CabinetPart | None, area_width_px: float, area_height_px: float,
                      spans: list | None = None) -> int:
    """Largest standard scale at which the front and the side side by side, the top under the front, fit."""
    for denominator in STANDARD_SCALES:
        (fw, fh), (sw, sh), (tw, th) = _part_view_sizes(part, denominator, spans)
        if max(fw, tw) + VIEW_GAP_PX + sw <= area_width_px and max(fh, sh) + VIEW_GAP_PX + th <= area_height_px:
            return denominator
    return STANDARD_SCALES[-1]


def part_sheet_layout(part: CabinetPart | None, spans: list | None = None) -> dict:
    """Where everything goes on a part sheet (device px): the three views, the pictorial, barcode and QR code
    (``spans``: the views' sizes in mm, for a board that is no cabinet part)."""
    border = _border()
    full = view_area()
    block = QRectF(border.right() - _mm(120), border.bottom() - _mm(TITLE_H), _mm(120), _mm(TITLE_H))
    column = QRectF(full.right() - _mm(PART_COLUMN), full.top(), _mm(PART_COLUMN), full.height())
    area = QRectF(full.left(), full.top(), column.left() - 2 * VIEW_GAP_PX - full.left(), full.height())
    denominator = choose_part_scale(part, area.width(), area.height(), spans)
    (fw, fh), (sw, sh), (tw, th) = _part_view_sizes(part, denominator, spans)
    left = area.left() + (area.width() - max(fw, tw) - VIEW_GAP_PX - sw) / 2
    row = max(fh, sh)
    top = area.top() + (area.height() - row - VIEW_GAP_PX - th) / 2
    views = [QRectF(left, top + row - fh, fw, fh),                              # front
             QRectF(left + max(fw, tw) + VIEW_GAP_PX, top + row - sh, sw, sh),  # side, right of the front
             QRectF(left, top + row + VIEW_GAP_PX, tw, th)]                     # top, under the front
    codes_h = _mm(BARCODE_H + QR_SIDE) + 3 * VIEW_GAP_PX + ID_TEXT_PX
    pictorial = QRectF(column.left(), column.top(), column.width(), column.height() - codes_h)
    barcode = QRectF(column.left() + _mm(6), pictorial.bottom() + VIEW_GAP_PX, column.width() - _mm(12),
                     _mm(BARCODE_H))
    qr = QRectF(column.center().x() - _mm(QR_SIDE) / 2, barcode.bottom() + ID_TEXT_PX + VIEW_GAP_PX, _mm(QR_SIDE),
                _mm(QR_SIDE))
    return {"border": border, "block": block, "views": views, "scale": denominator, "pictorial": pictorial,
            "barcode": barcode, "qr": qr,
            "notes": QRectF(border.left() + 8, block.top(), block.left() - border.left() - 20, block.height() - 4)}


def _near_sign(axis: str, holes: list, grooves: list) -> str:
    """The side a view looks from along ``axis``: the face with the most holes and grooves ("+" on a tie)."""
    faces = [h.face for h in holes] + [g.face for g in grooves]
    return "-" if sum(f == f"{axis}-" for f in faces) > sum(f == f"{axis}+" for f in faces) else "+"


def _paint_part_view(painter: QPainter, rect: QRectF, span: tuple[float, float], k: float, title: str,
                     fill: QColor | None, part: CabinetPart | None = None, axes: tuple[str, str] = ("X", "Z"),
                     holes: list = (), grooves: list = (), profiles: list = (), machining=None) -> int:
    """One view of a part with its holes, grooves and edge profiles (solid on the face seen, dashed behind or
    inside), and on the large face a front's Formniture design; returns how many holes it drew."""
    left, top, _, _ = PART_INSETS
    painter.save()
    _font(painter, 8.5, True)
    painter.setPen(QColor("#263445"))
    painter.drawText(QRectF(rect.left(), rect.top(), rect.width(), 18), Qt.AlignmentFlag.AlignHCenter, title)
    body = QRectF(rect.left() + left, rect.top() + top, span[0] * k, span[1] * k)
    if fill is not None:                # None: the face is drawn by its caller (a board cut to a shape)
        painter.setPen(QPen(OUTLINE, 1.2))
        painter.setBrush(fill)
        painter.drawRect(body)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    drawn = _paint_part_holes(painter, body, k, part, axes, holes, grooves, profiles) if part is not None else 0
    if machining is not None and part is not None and part.thickness_axis not in axes:
        _paint_part_design(painter, body, k, part, axes, holes, grooves, machining)
    painter.setPen(QPen(OUTLINE, 1.2))
    _font(painter, 7.5)
    _dimension(painter, body.bottomLeft(), body.bottomRight(), units.size(span[0]), QPointF(0, 16))
    _dimension(painter, body.topRight(), body.bottomRight(), units.size(span[1]), QPointF(22, 0))
    painter.restore()
    return drawn


def _paint_part_holes(painter: QPainter, body: QRectF, k: float, part: CabinetPart, axes: tuple[str, str],
                      holes: list, grooves: list, profiles: list = ()) -> int:
    u_axis, v_axis = axes
    normal = next(a for a in "XYZ" if a not in axes)
    u, v, n = AXIS_INDEX[u_axis], AXIS_INDEX[v_axis], AXIS_INDEX[normal]
    near = f"{normal}{_near_sign(normal, holes, grooves)}"
    # seen from the minus side, the right-hand axis runs the other way (the view is never mirrored)
    cyclic = "XYZ".index(v_axis) == ("XYZ".index(u_axis) + 1) % 3
    flip = cyclic != (near[1] == "+")

    def point(p) -> QPointF:
        across = part.size[u] - p[u] if flip else p[u]
        return QPointF(body.left() + across * k, body.bottom() - p[v] * k)

    solid, dashed = QPen(HOLE_PEN, 0.9), QPen(HOLE_PEN, 0.8, Qt.PenStyle.DashLine)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    for groove in grooves:
        corner_a, corner_b = point(groove.low), point(groove.high)
        painter.setPen(solid if groove.face == near or groove.through else dashed)
        painter.drawRect(QRectF(corner_a, corner_b).normalized())
    # November 2026: an edge profile seen end on is its own section (a chamfer's slant, a roundover's or cove's
    # arc); seen from a face or along an edge it is the strip it takes, its inner line where the profile starts.
    from mobilya.domain.operations import profile_points
    for profile in profiles:
        start, _ = profile_points(profile)
        run = 3 - AXIS_INDEX[profile.face[0]] - AXIS_INDEX[profile.edge[0]]
        painter.setPen(QPen(PROFILE_PEN, 1.0) if profile.face == near or run == n else QPen(PROFILE_PEN, 0.8,
                                                                                            Qt.PenStyle.DashLine))
        if run == n:
            painter.drawPolyline(QPolygonF([point(p) for p in start[1:]]))
        else:
            painter.drawRect(QRectF(point(profile.low), point(profile.high)).normalized())
    count = 0
    for hole in holes:
        start = point(hole.origin)
        radius = max(hole.diameter * k / 2, 0.8)
        if hole.face[0] == normal and abs(hole.direction[n]) > 0.99:     # seen end on: a circle
            painter.setPen(solid if hole.face == near or hole.through else dashed)
            painter.drawEllipse(start, radius, radius)
            if hole.counter_diameter:
                painter.drawEllipse(start, hole.counter_diameter * k / 2, hole.counter_diameter * k / 2)
        else:                                                              # seen from the side: its depth, dashed
            end = point([hole.origin[i] + hole.direction[i] * hole.depth for i in range(3)])
            dx, dy = end.x() - start.x(), end.y() - start.y()
            length = (dx * dx + dy * dy) ** 0.5
            painter.setPen(dashed)
            if length < 0.5:
                painter.drawEllipse(start, radius, radius)
            else:
                ox, oy = -dy / length * radius, dx / length * radius
                painter.drawPolygon(QPolygonF([QPointF(start.x() + ox, start.y() + oy),
                                               QPointF(end.x() + ox, end.y() + oy),
                                               QPointF(end.x() - ox, end.y() - oy),
                                               QPointF(start.x() - ox, start.y() - oy)]))
        count += 1
    return count


def _paint_part_design(painter: QPainter, body: QRectF, k: float, part: CabinetPart, axes: tuple[str, str],
                       holes: list, grooves: list, machining) -> None:
    """November 2026: the design on the front view of a front: the face seen solid, the other one dashed."""
    from mobilya.ui.drawings import paint_front_design
    normal = next(a for a in "XYZ" if a not in axes)
    near = f"{normal}{_near_sign(normal, holes, grooves)}"
    u_axis, v_axis = axes
    cyclic = "XYZ".index(v_axis) == ("XYZ".index(u_axis) + 1) % 3
    flip = cyclic != (near[1] == "+")          # as _paint_part_holes: the view is never mirrored

    def point(x: float, z: float) -> QPointF:
        across = part.size[AXIS_INDEX[u_axis]] - x if flip else x
        return QPointF(body.left() + across * k, body.bottom() - z * k)
    seen = "A" if near == "Y-" else "B"
    for face in ("A", "B"):
        paint_front_design(painter, point, 0.0, 0.0, machining, face, dashed=face != seen)


def _part_notes(part: CabinetPart, cabinet: Cabinet | None = None, holes: list = (), grooves: list = (),
                profiles: list = ()) -> list[str]:
    from collections import Counter
    from mobilya.services.cutlist import GRAIN_TEXT
    notes = [tr("Front view: the large face of the part; side and top views: its edges (first-angle projection).")]
    if holes or grooves:
        face = f"{part.thickness_axis}{_near_sign(part.thickness_axis, holes, grooves)}"
        sizes = Counter(f"Ø{i18n.number(h.diameter)}" for h in holes)
        notes.append(tr("Holes and grooves in red: solid on the face seen, dashed behind it or inside the board. "
                        "Front view seen from: {face}.",
                        face=face_name(cabinet, part, face) if cabinet is not None else face))
        if holes:
            notes.append(tr("Holes: {list}.", list=", ".join(f"{n} × {s}" for s, n in sorted(sizes.items()))))
    if profiles:                        # November 2026: chamfers, roundovers, coves (in orange)
        words = []
        for profile in profiles:
            where = face_name(cabinet, part, profile.edge) if cabinet is not None else profile.edge
            words.append(f"{profile.name} {i18n.number(profile.size)} mm — {where.lower()}")
        notes.append(tr("Edge profiles (orange): {list}; a profiled edge is not edge banded.",
                        list="; ".join(words)))
    band_length, band_width = part.band_counts
    if band_length or band_width:
        notes.append(tr("Edge banding {thickness} mm: {length} along the length, {width} along the width.",
                        thickness=f"{part.band_thickness:g}", length=band_length, width=band_width))
    if part.grain_direction:
        notes.append(f"{tr('Grain')}: {GRAIN_TEXT()[part.grain_direction]}.")
    return notes


def _paint_part_sheet(painter: QPainter, sheet: DrawingSheet, part: CabinetPart, part_id: str, solid, project: str,
                      page: int, pages: int, plan=None) -> dict:
    """Paint the sheet of one part (``plan``: the cabinet's drilling plan, for the holes; made when not given);
    returns what went where (device px), for the layout checks."""
    from mobilya.services.pictorial import cabinet_direction, picture
    layout = part_sheet_layout(part)
    painter.setPen(QPen(QColor("#263445"), 1.6))
    painter.drawRect(layout["border"])
    denominator = layout["scale"]
    fill = GROUP_FILL.get("metal" if getattr(part, "bought", "") else part.group, GROUP_FILL["carcass"])
    plan = plan if plan is not None else drilling_plan(sheet.cabinet, sheet.elevation, sheet.extra)
    holes, grooves = plan.for_role(part.role), plan.grooves_for(part.role)
    profiles = plan.profiles_for(part.role) if hasattr(plan, "profiles_for") else []
    machining = getattr(plan, "designs", dict)().get(part.role)       # November 2026: a Formniture design
    drawn = dict(layout)
    drawn["holes"] = [_paint_part_view(painter, rect, span, PX_PER_MM / denominator, title, fill, part, axes, holes,
                                       grooves, profiles, machining)
                      for rect, span, axes, title in zip(layout["views"], _part_spans(part), part_view_axes(part),
                                                         (tr("Front view"), tr("Side view"), tr("Top view")))]
    if solid is not None:
        drawn["picture"] = paint_pictorial(painter, layout["pictorial"],
                                           picture([solid], cabinet_direction(sheet.cabinet)),
                                           tr("Perspective view"), tr("isometric, not to scale"))
    painter.save()
    barcode = layout["barcode"]
    if part_id:
        drawn["coded"] = paint_code128(painter, barcode, part_id) and \
            paint_qr(painter, layout["qr"], f"{part_id};{project}" if project else part_id)
        _font(painter, 8, True)
        painter.setPen(QColor("#263445"))
        painter.drawText(QRectF(barcode.left(), barcode.bottom(), barcode.width(), ID_TEXT_PX),
                         Qt.AlignmentFlag.AlignCenter, part_id)
    else:
        _font(painter, 7.5)
        painter.setPen(QColor("#697b8f"))
        painter.drawText(barcode, int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap),
                         tr("No production ID yet: add the cabinet to the project."))
    painter.restore()
    length, width, thickness = part.cut_dimensions
    name = part.display_name or part.name
    _title_block(painter, layout["block"], [
        (tr("Part"), f"{name}   ·   {part_id}" if part_id else name),
        (tr("Cabinet"), f"{sheet.label}   ·   {sheet.code}" if sheet.code else sheet.label),
        (tr("Project"), project or tr("Furniture project")),
        (tr("Size"), f"{units.size(length)} × {units.size(width)} × {i18n.number(thickness)} mm"),
        (tr("Material"), material_label(part.material)),
        (tr("Scale"), f"1:{denominator}   ·   "
                      f"{tr('dimensions in inches, holes in mm') if units.imperial() else tr('dimensions in mm')}"),
        (tr("Date / Page"), f"{datetime.now():%d.%m.%Y}   ·   {page}/{pages}"),
    ])
    drawn["notes"] = paint_notes(painter, layout["notes"], _part_notes(part, sheet.cabinet, holes, grooves, profiles))
    return drawn


def board_spans(row: Any) -> list[tuple[float, float]]:
    """Front (length × width: the face), side (thickness × width) and top (length × thickness) of a board, mm."""
    return [(row.length, row.width), (row.thickness, row.width), (row.length, row.thickness)]


def _paint_board_face(painter: QPainter, rect: QRectF, row: Any, k: float, fill: QColor) -> list[str]:
    """The face of a board as it is cut: its outline (a shape) with every edge's length, the banded edges thick; a
    rectangle otherwise. Returns the lengths written on the edges."""
    left, top, _, _ = PART_INSETS
    body = QRectF(rect.left() + left, rect.top() + top, row.length * k, row.width * k)
    points = [tuple(p) for p in row.outline] or [(0.0, 0.0), (row.length, 0.0), (row.length, row.width),
                                                 (0.0, row.width)]
    corners = [QPointF(body.left() + u * k, body.bottom() - v * k) for u, v in points]
    painter.save()
    painter.setPen(QPen(OUTLINE, 1.2))
    painter.setBrush(fill)
    painter.drawPolygon(QPolygonF(corners))
    written = []
    if row.outline:
        bands = tuple(row.outline_bands)
        centre = QPointF(sum(c.x() for c in corners) / len(corners), sum(c.y() for c in corners) / len(corners))
        _font(painter, 7)
        for index, (a, b) in enumerate(zip(corners, corners[1:] + corners[:1])):
            (u0, v0), (u1, v1) = points[index], points[(index + 1) % len(points)]
            if index < len(bands) and bands[index]:
                painter.setPen(QPen(BAND_EDGE, 3.0))
                painter.drawLine(a, b)
            middle = QPointF((a.x() + b.x()) / 2, (a.y() + b.y()) / 2)
            out = QPointF(middle.x() - centre.x(), middle.y() - centre.y())
            size = max((out.x() ** 2 + out.y() ** 2) ** 0.5, 1e-9)
            spot = QPointF(middle.x() + out.x() / size * 16, middle.y() + out.y() / size * 16)
            length = round(((u1 - u0) ** 2 + (v1 - v0) ** 2) ** 0.5, 1)
            text = units.size(length)
            written.append(text)
            if abs(v1 - v0) < 1e-6 and abs(length - row.length) < 0.05 or \
                    abs(u1 - u0) < 1e-6 and abs(length - row.width) < 0.05:
                continue                        # the full length or width: its dimension line says it
            painter.setPen(QColor("#263445"))
            painter.drawText(QRectF(spot.x() - 30, spot.y() - 7, 60, 14), Qt.AlignmentFlag.AlignCenter, text)
    # Interlocking joints: the slots cut through the board and the dog-bones at their inner corners.
    painter.setPen(QPen(HOLE_PEN, 0.9))
    painter.setBrush(QColor("#ffffff"))
    for u0, v0, u1, v1 in getattr(row, "slots", ()):
        painter.drawRect(QRectF(QPointF(body.left() + u0 * k, body.bottom() - v0 * k),
                                QPointF(body.left() + u1 * k, body.bottom() - v1 * k)).normalized())
    painter.setBrush(Qt.BrushStyle.NoBrush)
    for u, v, diameter in getattr(row, "reliefs", ()):
        radius = max(diameter * k / 2, 0.8)
        painter.drawEllipse(QPointF(body.left() + u * k, body.bottom() - v * k), radius, radius)
    painter.restore()
    return written


def _board_notes(row: Any) -> list[str]:
    from mobilya.services.cutlist import GRAIN_TEXT
    notes = [tr("Front view: the face of the board as it is cut; side and top views: its edges (first-angle "
                "projection).")]
    if row.outline:
        notes.append(tr("Cut to a shape from its {length} × {width} mm rectangle: every edge with its length; the "
                        "banded edges drawn thick.", length=units.size(row.length), width=units.size(row.width)))
    if row.band_thickness and (row.band_length or row.band_width):
        notes.append(tr("Edge banding {thickness} mm: {length} along the length, {width} along the width.",
                        thickness=f"{row.band_thickness:g}", length=row.band_length, width=row.band_width))
    if row.grain:
        notes.append(f"{tr('Grain')}: {GRAIN_TEXT()[row.grain]}.")
    if row.holes:
        notes.append(tr("{count} holes: see the drilling plan and the CNC files.", count=row.holes))
    if getattr(row, "slots", ()):
        notes.append(tr("{count} slots cut through the board (drawn in red, with the dog-bones at their inner "
                        "corners): the saw size is the rectangle, the slots are cut on the CNC router.",
                        count=len(row.slots)))
    return notes


def board_sheet(painter: QPainter, row: Any, project: str, page: int, pages: int) -> dict:
    """The sheet of a bound or canvas board, from its cut-list row; returns what went where (device px)."""
    spans = board_spans(row)
    layout = part_sheet_layout(None, spans)
    painter.setPen(QPen(QColor("#263445"), 1.6))
    painter.drawRect(layout["border"])
    denominator = layout["scale"]
    k = PX_PER_MM / denominator
    fill = GROUP_FILL["carcass"]
    front, side, top = layout["views"]
    drawn = dict(layout)
    drawn["edges"] = _paint_board_face(painter, front, row, k, fill)
    _paint_part_view(painter, front, spans[0], k, tr("Front view"), None)
    _paint_part_view(painter, side, spans[1], k, tr("Side view"), fill)
    _paint_part_view(painter, top, spans[2], k, tr("Top view"), fill)
    painter.save()
    barcode = layout["barcode"]
    part_id = row.part_id
    if part_id:
        drawn["coded"] = paint_code128(painter, barcode, part_id) and \
            paint_qr(painter, layout["qr"], f"{part_id};{project}" if project else part_id)
        _font(painter, 8, True)
        painter.setPen(QColor("#263445"))
        painter.drawText(QRectF(barcode.left(), barcode.bottom(), barcode.width(), ID_TEXT_PX),
                         Qt.AlignmentFlag.AlignCenter, part_id)
    painter.restore()
    _title_block(painter, layout["block"], [
        (tr("Part"), f"{row.part_name}   ·   {part_id}" if part_id else row.part_name),
        (tr("Cabinet"), row.cabinet or "—"),
        (tr("Project"), project or tr("Furniture project")),
        (tr("Size"), f"{units.size(row.length)} × {units.size(row.width)} × {i18n.number(row.thickness)} mm"),
        (tr("Material"), material_label(row.material)),
        (tr("Scale"), f"1:{denominator}   ·   "
                      f"{tr('dimensions in inches, holes in mm') if units.imperial() else tr('dimensions in mm')}"),
        (tr("Date / Page"), f"{datetime.now():%d.%m.%Y}   ·   {page}/{pages}"),
    ])
    drawn["notes"] = paint_notes(painter, layout["notes"], _board_notes(row))
    return drawn


def write_drawing_pdf(sheets: list[DrawingSheet], target: Path, project: str = "", inside_view: bool = True,
                      part_sheets: bool = True, boards: tuple = ()) -> str:
    """One sheet per cabinet; ``inside_view`` adds the small pictorial without fronts (E+), ``part_sheets`` a sheet
    for every part after its cabinet's (and for every bound part placed in it), ``boards`` the cut-list rows of the
    other bound and canvas boards, a sheet each at the end."""
    from mobilya.services.pictorial import cabinet_solids
    if not target.is_absolute() or target.suffix.lower() != ".pdf":
        raise FurnitureError(tr("An absolute .pdf output path is required."))
    if target.exists():
        raise FurnitureError(tr("The PDF file already exists; choose another name."))
    boards = tuple(boards) if part_sheets else ()
    if not sheets and not boards:
        raise FurnitureError(tr("There is no cabinet to draw."))
    target.parent.mkdir(parents=True, exist_ok=True)
    pages = sum(1 + (len(sheet.cabinet.parts()) + len(sheet.boards) if part_sheets else 0) for sheet in sheets) \
        + len(boards)
    with temporary_pdf(target) as temporary:
        writer = QPdfWriter(str(temporary))
        writer.setResolution(DPI)
        writer.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Landscape,
                                         QMarginsF(0, 0, 0, 0), QPageLayout.Unit.Millimeter))
        writer.setTitle(tr("Technical drawing — {project}", project=project) if project else tr("Technical drawing"))
        writer.setCreator("FreeCAD Freeniture")
        painter = QPainter(writer)
        page = 0
        try:
            for sheet in sheets:
                if page:
                    writer.newPage()
                page += 1
                _paint_sheet(painter, sheet, project, page, pages, inside_view)
                if not part_sheets:
                    continue
                ids = part_ids(sheet)
                plan = drilling_plan(sheet.cabinet, sheet.elevation, sheet.extra)
                solids = {s.key: s for s in cabinet_solids(sheet.cabinet, True, sheet.elevation)}
                for part in sheet.cabinet.parts():
                    writer.newPage()
                    page += 1
                    _paint_part_sheet(painter, sheet, part, ids[part.role], solids.get(part.role), project, page,
                                      pages, plan)
                for row in sheet.boards:
                    writer.newPage()
                    page += 1
                    board_sheet(painter, row, project, page, pages)
            for row in boards:
                if page:
                    writer.newPage()
                page += 1
                board_sheet(painter, row, project, page, pages)
        finally:
            painter.end()
            del painter, writer
        publish(temporary, target)
    return str(target)
