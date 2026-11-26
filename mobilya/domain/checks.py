"""Non-blocking workshop design checks. Errors are raised by Cabinet itself."""
from dataclasses import dataclass

from mobilya.i18n import tr
from .cabinet import Cabinet
from .drilling import drilling_plan

MAX_DOOR_WIDTH = 600
MAX_DOOR_HEIGHT = 2300
MAX_DRAWER_WIDTH = 1000
MIN_SHELF_GAP = 150
SHEET_LONG, SHEET_SHORT = 2800, 2100
OPEN_BACK_HEIGHT = 1000
MAX_WORKTOP_CABINET = 1000


@dataclass(frozen=True)
class DesignWarning:
    code: str
    message: str


def shelf_span_limit(thickness: float) -> float:
    """Rule of thumb for particle board under book load: ~45× thickness."""
    return 45 * thickness


def check(cabinet: Cabinet, elevation: float = 0.0) -> list[DesignWarning]:
    """`elevation` (the cabinet's bottom above the floor) only matters for the handle of a part exception."""
    warnings: list[DesignWarning] = []
    # The widest bay carries the longest shelves (the whole inside without partitions).
    span = max(cabinet.bay_clear_widths())
    if cabinet.corner_type == "l_shape":
        # The two halves of an L shelf are doweled together and carried at both arm ends.
        span = max(cabinet.width, cabinet.corner_width) - cabinet.depth
    has_shelves = cabinet.has_shelves and cabinet.has_upper_zone
    if has_shelves and span > shelf_span_limit(cabinet.panel_thickness):
        warnings.append(DesignWarning("shelf_span", tr(
            "Shelf span {span} mm; {thickness} mm board may sag. Add a middle upright, a thicker shelf or a rear batten.",
            span=f"{span:g}", thickness=f"{cabinet.panel_thickness:g}")))
    if has_shelves and cabinet.shelf_gap < MIN_SHELF_GAP:
        warnings.append(DesignWarning("shelf_gap", tr("Shelf spacing {gap} mm; may be too tight to use.",
                                                         gap=f"{cabinet.shelf_gap:.0f}")))
    if cabinet.door_count or cabinet.gap_doors:
        width, height = cabinet.door_size
        if width > MAX_DOOR_WIDTH:
            warnings.append(DesignWarning("door_width", tr("Door width {width} mm; doors over {limit} mm sag. "
                                                           "Add more doors.", width=f"{width:g}", limit=MAX_DOOR_WIDTH)))
        if height > MAX_DOOR_HEIGHT:
            warnings.append(DesignWarning("door_height", tr("Door height {height} mm; high risk of warping.",
                                                            height=f"{height:g}")))
    widths = cabinet.bay_clear_widths()
    drawer_width = cabinet.width if not cabinet.partition_count else \
        max((widths[bay] for bay in cabinet.drawer_bay_indices()), default=0) + 2 * cabinet.panel_thickness
    if cabinet.drawer_count and drawer_width > MAX_DRAWER_WIDTH:
        warnings.append(DesignWarning("drawer_width", tr("Drawer width {width} mm; check the load limit of the slides.",
                                                         width=f"{drawer_width:g}")))
    if cabinet.has_fronts and not 1.5 <= cabinet.front_gap <= 4:
        warnings.append(DesignWarning("front_gap", tr("Front gap {gap} mm; 2–3 mm is recommended.",
                                                      gap=f"{cabinet.front_gap:g}")))
    if cabinet.has_plinth and cabinet.plinth_height < 50:
        warnings.append(DesignWarning("plinth", tr("Plinth under 50 mm; little room for cleaning/feet.")))
    for part in cabinet.parts():
        length, width, _ = part.cut_dimensions
        if length > SHEET_LONG - 20 or width > SHEET_SHORT - 20:
            warnings.append(DesignWarning("sheet_size", tr(
                "{part} ({length}×{width}) may not fit a standard {long}×{short} sheet.", part=part.display_name,
                length=f"{length:g}", width=f"{width:g}", long=SHEET_LONG, short=SHEET_SHORT)))
    if cabinet.height > 2400:
        warnings.append(DesignWarning("height", tr("Height over 2400 mm; check the ceiling and fitting allowance.")))
    if cabinet.height > 1200 and cabinet.depth < 350:
        warnings.append(DesignWarning("tipping", tr("A tall, shallow cabinet can tip over; fix it to the wall.")))
    if cabinet.back_type == "none" and cabinet.height > OPEN_BACK_HEIGHT and cabinet.shelf_support == "pins":
        warnings.append(DesignWarning("open_back", tr(
            "An open back lets a tall cabinet rack; use fixed shelves or fix the back rail to the wall.")))
    if cabinet.worktop_thickness and cabinet.height > MAX_WORKTOP_CABINET:
        warnings.append(DesignWarning("worktop_height", tr(
            "A worktop on a {height} mm high cabinet; worktops normally sit on base cabinets.",
            height=f"{cabinet.height:g}")))
    # Stage O1: exceptions the rules leave without a part or cannot apply now (kept, never dropped silently).
    if cabinet.overrides:
        from .cabinet_exceptions import describe, exception_states
        for state in exception_states(cabinet, elevation):
            if state.state != "applied":
                warnings.append(DesignWarning(f"exception_{state.state}", tr(
                    "Exception not applied: {item} — {reason}", item=describe(cabinet, state.override),
                    reason=state.reason)))
    # Drilling problems (informational moves such as relocated pins are shown in the Delikler tab).
    for issue in drilling_plan(cabinet).issues:
        if issue.code not in ("pin_moved", "skipped", "confirmat_partition"):
            warnings.append(DesignWarning(f"drill_{issue.code}", issue.message))
    return warnings
