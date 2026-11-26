"""Sliding doors (October 2026): the track systems a sliding wardrobe is built for, and the rules of the doors.

A sliding cabinet has two to four doors between its sides, on a double track: the top track under the top, the bottom
track on the bottom. The doors run in the front and the rear channel by turns, the last one always in front (two
doors: rear, front; three: front, rear, front), and overlap their neighbours by ``overlap``, so the clear width
``W`` gives every door ``(W + (n - 1) · overlap) / n``. The double track takes the front ``track_depth`` of the
carcass: shelves, partitions and the drawers inside stand behind it. A door opened fully leaves an opening of its
width less one overlap; a drawer inside must pass through it.

The two systems are generic ones (the sizes most 16–19 mm board systems on the Turkish market share); the values a
manufacturer gives in its catalogue (door height deduction, overlap, maximum weight) replace them by editing this
table. Sliding doors take flush pulls (a round cup pressed into a hole): a bar or a knob on a rear door would hit the
front door sliding past it.
"""
from dataclasses import dataclass

from mobilya.i18n import tr


@dataclass(frozen=True)
class SlidingSystem:
    key: str
    name: str                   # shown in the form (translated)
    carrier: str                # "bottom": rollers under the door carry it | "top": the door hangs from the top track
    track_depth: float          # mm of the carcass depth the double track takes behind the carcass front
    setback: float              # the front door's face behind the carcass front
    pitch: float                # from the front door plane to the rear one (face to face)
    top: float                  # the door's top edge below the top's underside (the guides run in the top track)
    bottom: float               # the door's bottom edge above the bottom's top face (track and rollers)
    track_height: tuple[float, float]   # (top track, bottom track) heights, for the model and the drawings
    overlap: float              # where two doors meet, each covers the other by this much
    min_width: float            # door width the rollers and guides are made for
    max_width: float
    max_weight: float           # kg per door
    thickness: tuple[float, float]      # door thickness the fittings take
    side_gap: float = 0.0       # between an outer door and the side, each side
    max_height: float = 0.0     # the tallest door the fittings carry (0: no limit given)


SYSTEMS = {
    "bottom": SlidingSystem("bottom", "Bottom-running, double track", "bottom", 80.0, 4.0, 36.0, 12.0, 14.0,
                            (18.0, 8.0), 30.0, 450.0, 1200.0, 60.0, (16.0, 19.0)),
    "top": SlidingSystem("top", "Top-hung, double track", "top", 90.0, 4.0, 38.0, 42.0, 8.0,
                         (45.0, 6.0), 30.0, 450.0, 1000.0, 40.0, (16.0, 19.0)),
}
DOOR_SYSTEMS = ("hinged", "sliding")
SLIDING_PULLS = ("flush", "none")      # a round flush pull in every door | none (an aluminium edge profile, a grip)
MIN_DOORS, MAX_DOORS = 2, 4
MIN_OVERLAP, MAX_OVERLAP = 10.0, 80.0
PULL = (50.0, 12.0)                    # the flush pull's hole: Ø, depth (a 50 mm round cup pull)
PULL_EDGE = 70.0                       # its centre from the door edge it is pulled by (beyond any overlap)
PULL_HEIGHT = 1000.0                   # its centre above the floor (the doors' middle when they are lower)
TRACK_SCREW_PITCH = 400.0              # the tracks are screwed on every this many mm (and 50 mm from each end)
TRACK_SCREW_END = 50.0
TRACK_PILOT = (3.0, 10.0)              # a pilot hole for a track screw: Ø, depth
BOARD_DENSITY = 0.00000068             # kg/mm³: chipboard (MDF is a little heavier, close enough for the check)
NARROW_RATIO = 4.5                     # a door more than this many times as tall as it is wide racks and jams
DRAWER_PLAY = 10.0                     # a drawer face this much narrower than the opening passes through it


def spec_from(maker, generic: SlidingSystem, panel: float = 18.0) -> SlidingSystem:
    """A maker's library system as the sizes the cabinet builds with; what its document does not give is the generic
    system's (of the same carrier). A height given over the outside of the top and the bottom (``panel`` thick each)
    becomes one from the clear inside height."""
    bottom = maker.bottom_gap or generic.bottom
    deduction = maker.height_deduction
    if deduction and maker.height_reference == "outside":
        deduction -= 2 * panel
    top = (deduction - bottom) if deduction else generic.top
    low, high = maker.width or (generic.min_width, generic.max_width)
    low = low or generic.min_width          # a document that gives only the widest door
    return SlidingSystem(maker.key, maker.title, maker.carrier, maker.track_depth or generic.track_depth,
                         maker.setback or generic.setback, maker.pitch or generic.pitch, max(top, 0.0), bottom,
                         maker.track_height or generic.track_height, maker.overlap or generic.overlap, low, high,
                         maker.max_weight or generic.max_weight, maker.thickness or generic.thickness,
                         maker.side_gap, maker.max_height)


def system(key: str) -> SlidingSystem:
    if key not in SYSTEMS:
        raise ValueError(tr("A sliding door system is one of: {systems}.", systems=", ".join(SYSTEMS)))
    return SYSTEMS[key]


def overlap_of(sliding_system: SlidingSystem, overlap: float) -> float:
    """The cabinet's overlap, or the system's when it is 0."""
    return float(overlap) if overlap else sliding_system.overlap


def tracks(count: int) -> list[str]:
    """front | rear of each door from the left: the last always in front, the others by turns."""
    return ["front" if (count - 1 - k) % 2 == 0 else "rear" for k in range(count)]


def door_width(clear: float, count: int, overlap: float) -> float:
    return (clear + (count - 1) * overlap) / count


def opening(width: float, overlap: float) -> float:
    """The clear opening a door leaves when it is pushed over its neighbour."""
    return width - overlap


def door_weight(width: float, height: float, thickness: float) -> float:
    return width * height * thickness * BOARD_DENSITY


def pull_edge(index: int, count: int) -> str:
    """The edge a door is pulled by: the first door by its left edge, the last by its right, a middle door (always in
    the rear channel between two front doors) by its left edge, beyond the overlap."""
    return "right" if index == count - 1 else "left"


HANGER_DEPTH = 520.0                   # a coat on a hanger: the inside behind the track should be at least this deep


def _channels(leaves) -> str:
    return ", ".join(tr("front") if leaf.track == "front" else tr("rear") for leaf in leaves)


def describe(cabinet) -> list[str]:
    """What a sliding cabinet is, in a few lines for the form: the doors, the track, the opening, the depth left."""
    if not cabinet.sliding:
        return []
    spec, overlap = cabinet.sliding_spec, cabinet.sliding_overlap_mm
    leaves = cabinet.door_leaves()
    width, _, height = leaves[0].size
    inside = float(cabinet.interior_depth) - spec.track_depth
    lines = [tr("{count} sliding doors of {width} × {height} mm on {system}; channels from the left: {channels}.",
                count=len(leaves), width=f"{width:.0f}", height=f"{height:.0f}", system=tr(spec.name),
                channels=_channels(leaves)),
             tr("An open door leaves {opening} mm; the track takes the front {track} mm, {inside} mm of depth stay "
                "behind it.", opening=f"{opening(width, overlap):.0f}", track=f"{spec.track_depth:g}",
                inside=f"{inside:.0f}")]
    if inside < HANGER_DEPTH:
        lines.append(tr("For hanging clothes {need} mm are needed behind the track: make the cabinet at least {depth} "
                        "mm deep.", need=f"{HANGER_DEPTH:g}",
                        depth=f"{float(cabinet.depth) + HANGER_DEPTH - inside:.0f}"))
    maker = cabinet.sliding_maker
    if maker is None:
        lines.append(tr("Freeniture's generic values: no maker's document. Choose your system in the list, or check the "
                        "door sizes against its catalogue before cutting."))
    else:
        lines.append(tr("From {sources}.", sources="; ".join(s.text for s in maker.sources)))
        if maker.missing():
            lines.append(tr("Not in its document, so Freeniture's generic value is used: {values}.",
                            values=", ".join(maker.missing())))
        if maker.note:
            lines.append(tr(maker.note))        # a shipped system's note is in the catalogue
    return lines


def switch_effects(before, after) -> list[str]:
    """What changes when a hinged cabinet becomes a sliding one (``after``), in plain words for the question."""
    spec = after.sliding_spec
    leaves = after.door_leaves()
    width, _, height = leaves[0].size
    inside = float(after.interior_depth) - spec.track_depth
    lines = [tr("The doors move between the sides onto a double track: {count} doors of {width} × {height} mm, "
                "channels from the left: {channels}.", count=len(leaves), width=f"{width:.0f}",
                height=f"{height:.0f}", channels=_channels(leaves))]
    if before.door_count != after.door_count:
        lines.append(tr("The number of doors becomes {count} (a sliding cabinet has 2 to 4).", count=after.door_count))
    lines.append(tr("The track takes the front {track} mm: the shelves, partitions and drawers inside move back; "
                    "{inside} mm of depth stay behind it.", track=f"{spec.track_depth:g}", inside=f"{inside:.0f}"))
    if inside < HANGER_DEPTH:
        lines.append(tr("That is too shallow for clothes on hangers ({need} mm): make the cabinet at least {depth} mm "
                        "deep.", need=f"{HANGER_DEPTH:g}",
                        depth=f"{float(after.depth) + HANGER_DEPTH - inside:.0f}"))
    if before.drawer_count:
        lines.append(tr("The {count} drawers below the doors are taken away: put drawers inside, between the shelves "
                        "(they must be narrower than the {opening} mm an open door leaves).",
                        count=before.drawer_count * len(before.drawer_bay_indices()),
                        opening=f"{opening(width, after.sliding_overlap_mm):.0f}"))
    if before.gap_doors or before.space_doors:
        lines.append(tr("The doors of the door map are taken away."))
    hinged = [o for o in before.overrides if o.key in ("hinge_side", "hinge_angle", "hinge_system", "hinges", "fit",
                                                      "deleted") and o.role.startswith("door_")]
    if hinged:
        lines.append(tr("{count} door settings of This part (hinges, opening side) no longer apply.",
                        count=len(hinged)))
    lines.append(tr("No hinges: every door gets a Ø50 flush pull; the hardware list gets the track set."))
    return lines


__all__ = ["DOOR_SYSTEMS", "MAX_DOORS", "MIN_DOORS", "PULL", "SLIDING_PULLS", "SYSTEMS", "SlidingSystem",
           "describe", "door_weight", "spec_from", "door_width", "opening", "overlap_of", "pull_edge", "switch_effects", "system",
           "tracks"]
