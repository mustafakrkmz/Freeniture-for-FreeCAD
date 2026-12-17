"""Hardware list and drilling notes, counted from the drilling model.

Connector, hinge, handle and screw quantities are the holes the plan actually drills, so the
list, the drawings and the CNC files always agree. Each item has a language-independent ``key``
(prices are stored by key) and a translated ``name``.
"""
from collections import Counter
from dataclasses import dataclass, field, replace
import math

from mobilya.i18n import tr
from .cabinet import (
    APPLIANCE_FRONT, BACK_GROOVE_SETBACK, BACK_GROOVE_WIDTH_PLAY, EDGE_PROFILE_HEIGHT, FRAME_GROOVE,
    FRAME_PANEL_CLEARANCE, GLASS_THICKNESS, INNER_DRAWER_SETBACK, NICHE_VENT_GAP, Cabinet,
    cutout_kind_name, cutout_name, overlay_name,
)
from .drilling import (
    ANGLE_PILOT, BIFOLD_EDGE, BIFOLD_PLATE_LINE, CONFIRMAT_LENGTH, DOWEL, DOWEL_LENGTH, FILLER_SCREW_LENGTHS, HANDLE_CLEARANCE, HINGE_ARMS, HINGE_STAGGER,
    LEVELLER_INSERT, leg_positions, MINIFIX_A, OWN_HINGE, ANGLE_SCREWS, SHELF_PIN, SHELF_PIN_DEPTH, SYSTEM_LINE, DrillingPlan,
    HIDDEN_SUPPORT, HINGE_FIXING, HINGE_SCREW_PILOT, RAFIX_BOLT, RAFIX_CENTRE, RAFIX_HOUSING, connector_name,
    drilling_plan, hinge_count, hinge_edge, hinge_geometry, hinge_positions, system_line,
)
from .cabinet import ANGLE_TYPE_NAMES, ANGLE_TYPES, CABINEO_COLOURS, CABINEO_NAMES, CABINEO_TYPES, DOWEL_SIZES, \
    MINIFIX_SIZES
from .drilling import CABINEO_AXIS, CABINEO_DEPTH, CABINEO_FIRST, CABINEO_PITCH, CABINEO_POCKET
from .suppliers import article_key, sources_text

__all__ = ["HardwareItem", "hardware", "drilling_notes", "hinge_arms", "hinge_count", "hinge_positions", "hinge_key",
           "hinge_description", "widest_door_hinges", "minifix_line", "dowel_line", "wall_hangers", "hanging_note"]
BACK_SCREW_SPACING = 150
BACK_NAIL_SPACING = 100         # November 2026: a nailed (stapled) back, about every 100 mm along the edges
LEG_SCREWS = 4              # screws per leg mounting plate
GLIDE_SCREWS = 2            # screws per plastic glide
SUPPORT_SCREWS = 4          # a plinth support: two into each end
BRACKET_SPACING = 400       # blind panel brackets: two per edge, one more for every 400 mm of height
WORKTOP_SCREW_SPACING = 600
CLEAT_SCREW_SPACING = 200


def _legs(cabinet: Cabinet, count: int, add) -> None:
    """November 2026: the legs of the cabinet's model (by its size and colours), what fixes them, the clips of a
    plinth clipped on them and the screws of the plinth supports."""
    from .legs import describe
    leg, height = cabinet.leg, cabinet.leg_length
    if leg.key == "adjustable":
        add(f"leg_{height:g}", tr("Adjustable cabinet leg {height} mm", height=f"{height:g}"), count)
    elif leg.key == "leveller":
        add("leveller_m8", tr("Levelling foot M8"), count)
    else:
        top, bottom = cabinet.leg_sizes
        tip = f"_{cabinet.leg_tip_finish}" if leg.accents else ""
        size = f"_{top:g}x{bottom:g}" if leg.top[2] else f"_{cabinet.leg_rods}rods" if leg.key == "hairpin" else ""
        add(f"leg_{leg.key}_{height:g}{size}_{cabinet.leg_finish}{tip}",
            describe(leg.key, height, cabinet.leg_top, cabinet.leg_bottom, cabinet.leg_colour, cabinet.leg_accent,
                     cabinet.leg_rods), count)
    if leg.mount == "plate":
        add("leg_screw_4x16", tr("Leg plate screw 4×16"), count * LEG_SCREWS,
            note=tr("{count} per leg", count=LEG_SCREWS))
    elif leg.mount == "insert":
        add("insert_m8", tr("Threaded insert M8"), count,
            note=tr("Ø{diameter}×{depth} hole", diameter=f"{LEVELLER_INSERT[0]:g}", depth=f"{LEVELLER_INSERT[1]:g}"))
    else:
        add("glide_screw_3.5x16", tr("Glide screw 3.5×16"), count * GLIDE_SCREWS,
            note=tr("{count} per glide", count=GLIDE_SCREWS))
    if cabinet.clip_plinth:
        rows = len({round(y, 1) for _, y in leg_positions(cabinet)}) or 1
        front = count // rows if cabinet.corner_type != "l_shape" else count // 2
        add("plinth_clip", tr("Plinth clip (on the leg)"), front * (2 if cabinet.plinth_back else 1),
            note=tr("one on each leg behind a plinth"))


def _back_perimeter(cabinet: Cabinet) -> float:
    """Length of the edges a nailed back is fixed along (both backs of an L corner); December 2026: a back in a rabbet
    too, round its own edges (nothing else holds it there)."""
    if cabinet.back_type == "rabbet" and not cabinet.is_gap:
        backs = [p for p in cabinet.parts() if p.group == "back"]
        return sum(2 * (max(p.position[i] + p.size[i] for p in backs) - min(p.position[i] for p in backs))
                   for i in (0, 2)) if backs else 0.0
    if cabinet.back_type != "surface" or cabinet.is_gap:
        return 0.0
    if cabinet.has_niche:           # the backs below and above the appliance niches
        return sum(2 * (p.size[0] + p.size[2]) for p in cabinet.parts() if p.group == "back")
    height = cabinet.height - cabinet.plinth_height
    if cabinet.corner_type == "l_shape":
        return 2 * (cabinet.width + height) + 2 * (cabinet.corner_width + height)
    return 2 * (cabinet.width + height)


def hinge_key(cabinet: Cabinet, arm: str | None = None) -> str:
    """Price key of the hinge; the v0.5 key is kept for the default (full overlay, 110°, with spring). ``arm``: the
    hinge of one door (full, half, inset; ``Cabinet.hinge_arm``), else the cabinet's front fit."""
    arm = arm or cabinet.door_overlay
    key = f"hinge_35_{arm}_overlay" if arm != "inset" else "hinge_35_inset"
    if cabinet.hinge_angle != 110:
        key += f"_{cabinet.hinge_angle}"
    return key + ("_push" if cabinet.handle_type == "push" else "")


def hinge_description(cabinet: Cabinet, arm: str | None = None) -> str:
    """e.g. "Full overlay, straight arm, 110°" — what to order from the hinge maker."""
    arm = arm or cabinet.door_overlay
    return tr("{fit}, {arm}, {angle}°", fit=overlay_name(arm), arm=tr(HINGE_ARMS[arm]), angle=cabinet.hinge_angle)


def hinge_arms(cabinet: Cabinet, plan: DrillingPlan | None = None) -> dict[str, int]:
    """{full | half | inset: hinges} as drilled: every door gets the hinge its hinge edge needs (``hinge_arm``); the
    doors with their own hinge are left out (``own_hinges``)."""
    counts = (plan or drilling_plan(cabinet)).counts
    ruled = counts["hinge"] - sum(own_hinges(cabinet, plan).values())
    arms = {arm: counts[f"hinge_{arm}"] for arm in ("full", "half", "inset") if counts[f"hinge_{arm}"]}
    if sum(arms.values()) != ruled:          # a plan counted without the arms
        return {cabinet.door_overlay: ruled} if ruled else {}
    return arms


def own_hinges(cabinet: Cabinet, plan: DrillingPlan | None = None) -> dict[tuple[str, int, str], int]:
    """{(arm, angle, system key or "generic"): hinges} of the doors with their own hinge (October 2026)."""
    counts = (plan or drilling_plan(cabinet)).counts
    found = {}
    for key, count in counts.items():
        if key.startswith(OWN_HINGE) and count:
            arm, angle, system = key[len(OWN_HINGE):].split("|")
            found[(arm, int(angle), system)] = count
    return found


def _own_hinge_cabinet(cabinet: Cabinet, angle: int, system: str) -> Cabinet:
    from dataclasses import replace
    from .suppliers import system_from
    chosen = None if system == "generic" else (
        cabinet.hinge_system if cabinet.hinge_system is not None and cabinet.hinge_system.key == system
        else system_from(system, "hinge"))
    return replace(cabinet, hinge_angle=angle, hinge_system=chosen)


def _gola_lines(cabinet: Cabinet, add) -> None:
    """October 2026: the Gola profiles cut to the cabinet's width, their end caps and screws."""
    from .front_designs import gola_profiles
    profiles = gola_profiles(cabinet)
    for kind in ("L", "C"):
        lengths = [length for k, length, _, _ in profiles if k == kind]
        if lengths:
            length = lengths[0]
            name = tr("Gola L profile (top), aluminium, {length} mm", length=f"{length:g}") if kind == "L" else \
                tr("Gola C profile (between fronts), aluminium, {length} mm", length=f"{length:g}")
            add(f"gola_{kind.lower()}_{length:g}", name, len(lengths), note=tr("cut to the cabinet width"))
    if profiles:
        add("gola_cap", tr("Gola profile end cap"), 2 * len(profiles), note=tr("2 per profile"))
        add("gola_screw_3.5x16", tr("Gola profile screw 3.5×16"), 4 * len(profiles),
            note=tr("2 into each side per profile"))


def _sliding_lines(cabinet: Cabinet, counts, add) -> None:
    """A sliding cabinet's track set: the two tracks cut to the clear width, a carrier set and the guides for every
    door, the end stops, the soft-close dampers when chosen, the flush pulls and the track screws."""
    if not cabinet.sliding:
        return
    spec = cabinet.sliding_spec
    doors = cabinet.door_count
    length = float(cabinet.width) - 2 * float(cabinet.panel_thickness)
    system = tr(spec.name)
    add(f"sliding_track_top_{length:g}", tr("Sliding top track, aluminium, {length} mm ({system})",
                                            length=f"{length:g}", system=system), 1,
        note=tr("cut to the clear width between the sides"))
    add(f"sliding_track_bottom_{length:g}", tr("Sliding bottom track, aluminium, {length} mm ({system})",
                                               length=f"{length:g}", system=system), 1,
        note=tr("cut to the clear width between the sides"))
    carrier = tr("Sliding door carrier set (2 rollers)") if spec.carrier == "bottom" else \
        tr("Sliding door hanger set (2 trolleys)")
    add(f"sliding_carrier_{spec.key}", carrier, doors, note=tr("1 set per door"))
    add(f"sliding_guide_{spec.key}", tr("Sliding door guide"), doors * 2, note=tr("2 per door"))
    add("sliding_stop", tr("Sliding door end stop"), 4, note=tr("2 per channel"))
    if cabinet.sliding_soft_close:
        add(f"sliding_soft_close_{spec.key}", tr("Soft-close damper for sliding doors"), doors * 2,
            note=tr("2 per door: closing and opening"))
    add("flush_pull_50", tr("Flush pull, round Ø50"), counts["flush_pull"],
        note=tr("pressed into a Ø50×12 hole"))
    add("track_screw_3.5x16", tr("Track screw 3.5×16"), counts["track_screw"])
    add("sliding_brush", tr("Brush seal strip for sliding doors"), doors * 2, note=tr("on both vertical edges"))


def sliding_notes(cabinet: Cabinet) -> list[str]:
    from .sliding import opening
    spec, overlap = cabinet.sliding_spec, cabinet.sliding_overlap_mm
    leaves = cabinet.door_leaves()
    width, height = leaves[0].size[0], leaves[0].size[2]
    tracks = ", ".join(tr("front") if leaf.track == "front" else tr("rear") for leaf in leaves)
    maker = cabinet.sliding_maker
    source = [tr("Sliding system: {system}; from {sources}.", system=maker.title,
                 sources="; ".join(s.text for s in maker.sources) or tr("the workshop's own values"))] \
        if maker is not None else [tr("Sliding system: Freeniture's generic values, not a maker's: check the door "
                                      "sizes and the fittings against your system's catalogue before cutting.")]
    return source + [tr("Sliding doors: {count} × {width}×{height} mm on {system}; {overlap} mm overlap; channels from the "
               "left: {tracks}. The doors are {top} mm shorter than the clear height ({bottom} mm under, the rest "
               "above).", count=len(leaves), width=f"{width:g}", height=f"{height:g}", system=tr(spec.name),
               overlap=f"{overlap:g}", tracks=tracks, top=f"{spec.top + spec.bottom:g}", bottom=f"{spec.bottom:g}"),
            tr("The double track takes the front {depth} mm of the carcass: shelves, partitions and drawers stand "
               "behind it. An open door leaves an opening of {opening} mm.", depth=f"{spec.track_depth:g}",
               opening=f"{opening(width, overlap):g}")]


def widest_door_hinges(cabinet: Cabinet, plan: DrillingPlan | None = None) -> list[float]:
    """Hinge cup heights (from the door bottom) of the widest door as drilled: hinges move off the shelves."""
    leaves = cabinet.door_leaves()
    if not leaves or cabinet.sliding:
        return []
    widest = max(leaves, key=lambda leaf: leaf.size[0])
    plan = plan or drilling_plan(cabinet)
    cups = sorted(round(h.origin[2], 1) for h in plan.holes
                  if h.purpose == "hinge_cup" and h.joint.startswith(f"{widest.role}-hinge-"))
    return cups or hinge_positions(widest.size[2], end=cabinet.hinge_end)


@dataclass(frozen=True)
class HardwareItem:
    key: str
    name: str
    quantity: int
    unit: str = ""
    note: str = ""
    price: float = 0.0          # a unit price the item comes with (an own connector's part); the catalogue's wins
    # December 2026: where the assembly guide puts an item its key does not tell (an article number): "doors",
    # "runner" (a drawer's slides), "drawer", "inside"; "" = by its key
    use: str = field(default="", compare=False)


def minifix_line(size: str) -> tuple[str, str, str]:
    """(key, name, note) of the cam locks of a size (``MINIFIX_SIZES``): cabinets and bound parts alike."""
    cam, cam_a, _ = MINIFIX_SIZES[size]
    return (f"minifix{cam:g}" + ("" if cam_a == MINIFIX_A or cam != 15 else f"_{cam_a:g}"),
            tr("Minifix {size} (cam housing + bolt)", size=f"{cam:g}"),
            tr("Housing centre {distance} mm from the edge", distance=f"{cam_a:g}"))


def dowel_line(size: str) -> tuple[str, str]:
    """(key, name) of the dowels of a size (``DOWEL_SIZES``)."""
    diameter, length, _ = DOWEL_SIZES[size]
    return (f"dowel_{diameter:g}x{length:g}",
            tr("Dowel Ø{diameter}×{length}", diameter=f"{diameter:g}", length=f"{length:g}"))


def hardware(cabinet: Cabinet, plan: DrillingPlan | None = None) -> list[HardwareItem]:
    plan = plan or drilling_plan(cabinet)
    counts = plan.counts
    items: list[HardwareItem] = []
    pieces = tr("pcs")

    def add(key: str, name: str, quantity: int, unit: str = "", note: str = "", price: float = 0.0) -> None:
        if quantity:
            items.append(HardwareItem(key, name, int(quantity), unit or pieces, note, price))

    def used(use: str):
        """``add`` for items the assembly guide uses there."""
        def put(*args, **values) -> None:
            before = len(items)
            add(*args, **values)
            items[before:] = [replace(item, use=use) for item in items[before:]]
        return put

    key, name, note = minifix_line(cabinet.minifix_size)
    add(key, name, counts["minifix"], note=note)
    add("minifix_cap", tr("Minifix cover cap"), counts["minifix"])
    add(*dowel_line(cabinet.dowel_size), counts["dowel"])
    for angle_type in ANGLE_TYPES:          # November 2026: plastic or zamak, two parts joined by their bolt
        add("angle_connector" + ("" if angle_type == "plastic" else f"_{angle_type}"),
            tr("Angle connector, {kind} (two parts with the joining bolt)", kind=tr(ANGLE_TYPE_NAMES[angle_type]).lower()),
            counts[f"angle:{angle_type}"], note=tr("in the inside corner of the joint"))
    add("chipboard_screw_3.5x16", tr("Chipboard screw 3.5×16"), counts["angle"] * ANGLE_SCREWS,
        note=tr("{count} per angle connector", count=ANGLE_SCREWS))
    add(f"confirmat_7x{CONFIRMAT_LENGTH:g}", tr("Confirmat screw 7×{length}", length=f"{CONFIRMAT_LENGTH:g}"),
        counts["confirmat"])
    _cabineo_lines(cabinet, counts, add)
    add("confirmat_cap", tr("Confirmat cover cap"), counts["confirmat"])
    add("pocket_screw_4x30", tr("Pocket screw 4×30 (coarse thread)"), counts["pocket"], note=tr("15° pocket hole"))
    own = cabinet.own
    if own is not None:             # the workshop's connector: what one piece is made of, per connector
        for index, part in enumerate(own.parts, start=1):
            add(f"own_{own.key}_{index}", part.name, counts["own_connector"] * part.count, note=part.article,
                price=part.price)
        if not own.parts:
            add(f"own_{own.key}", own.name, counts["own_connector"])
    # November 2026: a split back's cuts off the partitions are joined by a profile as long as the cut.
    joints: dict[float, int] = {}
    for _, length, seated in cabinet.back_cuts() if cabinet.back_split != "none" else ():
        if not seated:
            joints[length] = joints.get(length, 0) + 1
    for length, count in sorted(joints.items()):
        add(f"back_joint_profile_{length:g}", tr("Back joining profile {length} mm", length=f"{length:g}"), count,
            note=tr("joins the pieces of the split back where no partition is behind the cut"))
    # November 2026: the overlay back (and one in a rabbet) is nailed on (nails or staples), the workshop's standard.
    add("back_nail", tr("Back panel nail or staple"), math.ceil(_back_perimeter(cabinet) / BACK_NAIL_SPACING),
        note=tr("about every {spacing} mm", spacing=BACK_NAIL_SPACING))
    add(f"shelf_pin_{SHELF_PIN:g}", tr("Shelf pin Ø{diameter}", diameter=f"{SHELF_PIN:g}"), counts["shelf_pin"],
        note=tr("4 per shelf"))
    # November 2026: Rafix connectors (a housing in the shelf, a bolt in the side) and hidden shelf supports.
    add("rafix_20_housing", tr("Rafix 20 connector housing"), counts["rafix"], note=tr("4 per shelf, Ø20 bore"))
    add("rafix_20_bolt", tr("Rafix 20 connecting bolt for a Ø5 hole"), counts["rafix"])
    add(f"hidden_support_{HIDDEN_SUPPORT[0]:g}", tr("Hidden shelf support Ø{diameter}",
                                                     diameter=f"{HIDDEN_SUPPORT[0]:g}"),
        counts["hidden_support"], note=tr("4 per shelf"))
    push = cabinet.handle_type == "push"
    if cabinet.hinge_system is None:
        for arm, count in hinge_arms(cabinet, plan).items():
            hinge_name = tr("Hinge Ø35 cup, {type} (with mounting plate)", type=hinge_description(cabinet, arm))
            if push:
                hinge_name += " · " + tr("without spring, for push to open")
            add(hinge_key(cabinet, arm), hinge_name, count,
                note=tr("cup {edge} mm from the door edge", edge=f"{hinge_edge(cabinet.hinge_angle):g}"))
    else:
        _system_hinges(cabinet, counts["hinge"] - sum(own_hinges(cabinet, plan).values()), used("doors"))
    for (arm, angle, system), count in own_hinges(cabinet, plan).items():       # doors with their own hinge
        own = _own_hinge_cabinet(cabinet, angle, system)
        if own.hinge_system is None:
            hinge_name = tr("Hinge Ø35 cup, {type} (with mounting plate)", type=hinge_description(own, arm))
            add(hinge_key(own, arm), hinge_name + (" · " + tr("without spring, for push to open") if push else ""),
                count, note=tr("cup {edge} mm from the door edge", edge=f"{hinge_edge(angle):g}"))
        else:
            _system_hinges(own, count, used("doors"))
    add("hinge_bifold", tr("Bi-fold hinge Ø35 cup, joins two doors at 90°"), counts["bifold_hinge"],
        note=tr("cup {edge} mm from the corner edge of door 2", edge=f"{BIFOLD_EDGE:g}"))
    # The cup is screwed into its Ø2.5 pilots with chipboard screws (a press-in cup sits on its dowels); the mounting
    # plate goes into the Ø5 system holes of the 37 line, which take Euro screws 6.3 mm, not chipboard screws.
    pressed = cabinet.hinge_system is not None and bool(cabinet.hinge_system.fixing_hole)
    cups = (0 if pressed else counts["hinge"] * 2) + counts["bifold_hinge"] * 4
    add("hinge_screw_3.5x16", tr("Hinge screw 3.5×16"), cups,
        note=tr("2 per hinge cup, in its Ø2.5 pilot holes (a bi-fold hinge: 4)"))
    own = own_hinges(cabinet, plan)
    plate_screws = _plate_screws(cabinet, counts["hinge"] - sum(own.values()))
    for (_, angle, system), count in own.items():
        plate_screws += _plate_screws(_own_hinge_cabinet(cabinet, angle, system), count)
    add("euro_screw_6.3x13", tr("Euro screw 6.3×13 (system screw)"), plate_screws,
        note=tr("for the hinges' mounting plates, in the Ø5 system holes"))
    fronts = (0 if cabinet.sliding else cabinet.total_doors) + cabinet.total_drawers      # sliding: their stops
    _sliding_lines(cabinet, counts, add)
    _gola_lines(cabinet, add)
    from .interior import hardware_lines as interior_lines
    merged: dict[str, list] = {}
    for key, name, quantity, unit, note in interior_lines(cabinet, counts):      # one line per kind and size
        if key in merged:
            merged[key][2] += quantity
        else:
            merged[key] = [key, name, quantity, unit, note]
    for key, name, quantity, unit, note in merged.values():
        used("doors" if key.startswith("lift_strut") else "inside")(key, name, quantity, unit, note)
    _handles(add, counts)
    long_screws = counts["handle_screw_long"]
    add("handle_screw_m4", tr("Handle screw M4"), counts["handle_bar"] * 2 + counts["handle_knob"] - long_screws)
    add("handle_screw_m4_long", tr("Handle screw M4, long (drawers)"), long_screws,
        note=tr("through the drawer front and the drawer box front: {thickness} mm of board",
                thickness=f"{cabinet.front_thickness + cabinet.drawer_box_thickness:g}"))
    if cabinet.handle_type == "profile":
        lengths = [leaf.size[0] for leaf in cabinet.door_leaves() if not leaf.track]
        lengths += [p.size[0] for p in cabinet.parts() if (p.role.endswith("_face") and not cabinet.inner_drawer(p.role))
                    or p.role == APPLIANCE_FRONT]
        for length in sorted(set(lengths), reverse=True):
            add(f"edge_profile_{length:g}", tr("Edge profile handle, aluminium, {length} mm", length=f"{length:g}"),
                lengths.count(length), note=tr("on the top edge; the front is {height} mm lower",
                                                height=f"{EDGE_PROFILE_HEIGHT:g}"))
    if push:
        add("push_latch", tr("Push-to-open latch with adapter plate"), counts["latch"],
            note=tr("under the panel above the door"))
        add("push_drawer", tr("Push-to-open unit for drawer slides"), cabinet.total_drawers)
    else:
        add("door_bumper", tr("Door bumper (silicone)"), fronts * 2, note=tr("2 per door/drawer front"))
    if cabinet.total_drawers:
        # One line per slide length: the drawer block's and the shorter ones behind doors (drawers between shelves).
        slides = cabinet.drawer_slides()
        if cabinet.metal_box:           # November 2026: the maker's packages, back holders and gallery rails
            _metal_boxes(cabinet, counts, used("drawer"))
        elif cabinet.runner_system is None:
            for slide, count in slides.items():
                add(f"slide_{slide:g}", tr("Ball-bearing drawer slide {length} mm", length=f"{slide:g}"), count,
                    tr("pairs"), note=tr("12.5 mm side clearance per side"))
            add("slide_screw_3.5x16", tr("Slide screw 3.5×16"), counts["slide_screw"])
        else:
            for slide, count in slides.items():
                _system_runners(cabinet, slide, count, used("runner"))
            runner = cabinet.runner_system
            used("runner")(f"{runner.key}_screw", tr("Runner screw for {runner}", runner=runner.title), counts["slide_screw"],
                note=tr("as the runner's catalogue gives them"))
        if not cabinet.metal_box:
            add("box_screw_4x35", tr("Drawer box screw 4×35"), counts["box_screw"])
            add("front_screw_4x25", tr("Drawer front screw 4×25"), counts["face_screw"])
            add("bottom_nail", tr("Bottom nail/staple"), cabinet.total_drawers * 16, note=tr("about 16 per box"))
    if cabinet.on_feet:
        _legs(cabinet, counts["leg"], add)
    if cabinet.plinth_support_centres:
        add("plinth_support_screw_4x40", tr("Plinth support screw 4×40"),
            len(cabinet.plinth_support_centres) * SUPPORT_SCREWS,
            note=tr("two through the front plinth, two through the back plinth (or down through the bottom)"))
    if cabinet.corner_type == "blind":
        per_edge = 2 + int((cabinet.height - cabinet.plinth_height) // (2 * BRACKET_SPACING))
        add("corner_bracket", tr("Angle bracket with screws"), per_edge * 2 + (2 if cabinet.corner_filler else 0),
            note=tr("blind panel fixed from inside; the corner filler on the blind panel"))
    cleats = [p for p in cabinet.parts() if p.role.startswith("shelf_") and p.role.endswith("_cleat")]
    add("cleat_screw_3.5x30", tr("Cleat screw 3.5×30"),
        sum(math.ceil(p.size[1] / CLEAT_SCREW_SPACING) + 1 for p in cleats),
        note=tr("through the second back into the shelf cleats"))
    for length in sorted(FILLER_SCREW_LENGTHS, reverse=True):     # narrow cleats take shorter screws
        add(f"filler_screw_4x{length:g}", tr("Filler screw 4×{length}", length=f"{length:g}"),
            counts[f"filler_screw_{length:g}"], note=tr("through the carcass into the filler cleat"))
    for length in sorted(FILLER_SCREW_LENGTHS, reverse=True):
        add(f"end_panel_screw_4x{length:g}", tr("Decor end panel screw 4×{length}", length=f"{length:g}"),
            counts[f"end_panel_screw_{length:g}"], note=tr("from inside through the side into the decor end panel"))
        add(f"back_panel_screw_4x{length:g}", tr("Decor back panel screw 4×{length}", length=f"{length:g}"),
            counts[f"back_panel_screw_{length:g}"], note=tr("from inside through the back into the decor back panel"))
    _glass_panes(cabinet, add)
    if cabinet.niche_door:
        add("vent_grille", tr("Ventilation grille, at least 200 cm²"), 2,
            note=tr("in the plinth and at the top: air for the built-in fridge"))
    if cabinet.worktop_thickness and not cabinet.is_gap:
        add("worktop_screw_4x40", tr("Worktop screw 4×40"),
            2 * (math.ceil(cabinet.width / WORKTOP_SCREW_SPACING) + 1),
            note=tr("from inside through the top rails") if cabinet.top_rails
            else tr("from inside through the top panel"))
    return items


CABINEO_EXTRAS = {          # November 2026: Lamello's article numbers (drilling system brochure EN, pp. 14–17, 30–31)
    "insert_12.3": ("186371", "Cabineo insert M6 × 12.3 (brass, hammered in)"),
    "insert_15.3": ("186376", "Cabineo insert M6 × 15.3 (brass, hammered in)"),
    "screw_8": ("186382", "Cabineo 8 screw (for Cabineo X)"), "screw_12": ("186380", "Cabineo 12 screw (for Cabineo X)"),
}
CABINEO_CAPS = {"white": "186350S", "black": "186350T"}      # RAL 9003 signal white, RAL 9005 jet black


def _cabineo_lines(cabinet: Cabinet, counts, add) -> None:
    """November 2026: Lamello Cabineo: the connectors (with their screw), the inserts or the screws a type needs and the
    cover caps, with Lamello's article numbers (the 500-piece packs)."""
    count = counts["cabineo"]
    if not count:
        return
    _, _, _, codes = CABINEO_TYPES[cabinet.cabineo_type]
    black = cabinet.cabineo_colour == "black"
    code = codes[1] if black else codes[0]
    name = tr(CABINEO_NAMES[cabinet.cabineo_type])
    colour = tr(CABINEO_COLOURS[cabinet.cabineo_colour]).lower()
    add(f"lamello:{code}", tr("Lamello {name}, {colour} — {code}", name=name, colour=colour, code=code), count,
        note=tr("pressed into its pocket; about 2.5 Nm with the hex bit"))
    for key, (extra, words) in CABINEO_EXTRAS.items():
        add(f"lamello:{extra}", tr("Lamello {name} — {code}", name=tr(words), code=extra), counts[f"cabineo:{key}"])
    cap = CABINEO_CAPS[cabinet.cabineo_colour]
    add(f"lamello:{cap}", tr("Lamello Cabineo cover cap, {colour} — {code}", colour=colour, code=cap), count,
        note=tr("optional: over the visible pockets"))


def _cabineo_note(cabinet: Cabinet) -> str:
    """Where a Cabineo is machined (the brochure's drawing "on the surface")."""
    _, diameter, least, _ = CABINEO_TYPES[cabinet.cabineo_type]
    if cabinet.cabineo_type == "8_m6":
        hole = tr("a Ø8 hole for the threaded insert M6 (13.5 mm deep for boards of 14–16 mm, 16.5 mm for 17–25 mm)")
    elif cabinet.cabineo_type == "x":
        hole = tr("a Ø5 hole as deep as its screw (8 mm, or 12 mm in boards of 13 mm and more)")
    else:
        hole = tr("a Ø{diameter}×{depth} hole", diameter=f"{diameter:g}",
                  depth=f"{CABINEO_TYPES[cabinet.cabineo_type][0]:g}")
    return tr("Lamello {name}: a pocket of three Ø{pocket} holes {depth} mm deep, {pitch} mm apart, the first one's centre "
              "{first} mm from the board's end so that it opens into the end, in the face of the jointed board "
              "(pressed in, no edge holes); in the other board "
              "{hole}, {axis} mm under the pocket's face. Boards from {least} mm for the screw, from 12 mm for the "
              "pocket; at most 300 mm between connectors.", name=tr(CABINEO_NAMES[cabinet.cabineo_type]),
              pocket=f"{CABINEO_POCKET:g}", depth=f"{CABINEO_DEPTH:g}", pitch=f"{CABINEO_PITCH:g}",
              first=f"{CABINEO_FIRST:g}", hole=hole, axis=f"{CABINEO_AXIS:g}",
              least=f"{least:g}")


def _plate_screws(cabinet: Cabinet, count: int) -> int:
    """December 2026: the Euro screws for ``count`` mounting plates: one per plate hole, none when the supplier's
    plate comes with its Euro screws pre-mounted (Hettich's and Grass's cross plates)."""
    system = cabinet.hinge_system
    if count <= 0:
        return 0
    if system is None:
        return count * 2                                # Freeniture's plate: two holes 32 mm apart
    plate = hinge_geometry(cabinet).setting.plate
    offered = [plate] if plate is not None else system.plate_codes(cabinet.door_overlay)
    if offered and all("euro screw" in (a.text or "").lower() for a in offered):
        return 0
    return count * len(system.plate_holes)


def _system_hinges(cabinet: Cabinet, count: int, add) -> None:
    """Stage F: the supplier's hinge and mounting plate with their article numbers (prices are kept by them)."""
    system = cabinet.hinge_system
    geometry = hinge_geometry(cabinet)
    setting = geometry.setting
    push = cabinet.handle_type == "push"
    article = system.article(cabinet.door_overlay, cabinet.hinge_angle, push)
    note = tr("cup {edge} mm from the door edge (boring distance {boring} mm)", edge=f"{geometry.edge:g}",
              boring=f"{setting.boring:g}")
    if article is not None:
        name = tr("{brand} hinge {code} — {article}", brand=system.brand, code=article.code,
                  article=article.text or system.series)
        if push and not article.push:
            name += " · " + tr("without spring, for push to open: ask the supplier")
        add(article_key(system.brand, article.code), name, count, note=note)
    else:
        add(f"{system.key}_{cabinet.door_overlay}_{cabinet.hinge_angle}",
            tr("{hinge} hinge, {fit}, {angle}° (article number: ask the supplier)", hinge=system.title,
               fit=overlay_name(cabinet.door_overlay), angle=cabinet.hinge_angle), count, note=note)
    plate = setting.plate
    if plate is not None:
        add(article_key(system.brand, plate.code), tr("{brand} mounting plate {code} — {article}", brand=system.brand,
                                                      code=plate.code, article=plate.text or system.series), count)
    elif system.plate_codes(cabinet.door_overlay):
        codes = ", ".join(a.code for a in system.plate_codes(cabinet.door_overlay))
        add(f"{system.key}_plate", tr("{brand} mounting plate: {codes} (choose the height for the overlay)",
                                      brand=system.brand, codes=codes), count)
    else:
        add(f"{system.key}_plate", tr("Mounting plate for {hinge}", hinge=system.title), count)


def _system_runners(cabinet: Cabinet, length: float, count: int, add) -> None:
    """Stage F: the supplier's runners of one length with their article numbers (``count`` pairs)."""
    runner = cabinet.runner_system
    article = runner.article(length)
    note = tr("{clearance} mm between the carcass and each drawer side", clearance=f"{cabinet.slide_clearance:g}")
    if article is not None:
        add(article_key(runner.brand, article.code), tr("{brand} runner {code} — {article}", brand=runner.brand,
                                                        code=article.code, article=article.text or runner.series),
            count, tr("pairs"), note=note)
    else:
        add(f"{runner.key}_{length:g}", tr("{runner} runner {length} mm (article number: ask the supplier)",
                                           runner=runner.title, length=f"{length:g}"),
            count, tr("pairs"), note=note)


def _metal_boxes(cabinet: Cabinet, counts, add) -> None:
    """November 2026: drawers in a metal drawer box: the maker's basic package (runners, metal sides, front
    connection pieces with their screws, covers) by length and load, the back holders by height and board thickness,
    the gallery rails, a front stabiliser for a wide drawer and the screws the plan drills for."""
    runner = cabinet.runner_system
    box = runner.box
    colour = box.colour(cabinet.box_colour)
    thickness = cabinet.drawer_box_thickness
    packages: Counter = Counter()
    holders: Counter = Counter()
    rails: Counter = Counter()
    wide = 0
    parts = {p.role: p for p in cabinet.parts()}
    for _, prefix in cabinet.drawer_boxes():
        side_l, side_r = parts[f"{prefix}_side_l"], parts[f"{prefix}_side_r"]
        length = round(side_l.size[1], 3)
        length = int(length) if float(length).is_integer() else length
        height = cabinet.box_height_of(prefix)
        package = box.package(cabinet.box_load, length)
        packages[(length, package[0] if package else 0.0, package[2] if package else "")] += 1
        holders[height.key] += 1
        if height.gallery_sets:
            rails[length] += height.gallery_sets
        if box.stabiliser_from and side_r.position[0] + side_r.size[0] - side_l.position[0] >= box.stabiliser_from - 1e-6:
            wide += 1
    colour_words = tr(colour[1]) if colour[1] else ""
    for (length, load, pattern), count in sorted(packages.items()):
        code = box.fill(pattern, thickness, runner.length_digit(length), colour[0])
        words = tr("{system} basic package {length} mm, {load} kg, {colour}, for a {thickness} mm bottom",
                   system=runner.title, length=f"{length:g}", load=f"{load:g}", colour=colour_words,
                   thickness=f"{thickness:g}")
        note = tr("runners and metal sides (right and left), 2 front connection pieces with their screws, 2 covers")
        if code:
            add(article_key(runner.brand, code), tr("{name} — {code}", name=words, code=code), count, tr("sets"),
                note=note)
        else:
            add(f"{runner.key}_{length:g}_{load:g}", tr("{name} (article number: ask the supplier)", name=words), count,
                tr("sets"), note=note)
    for key, count in sorted(holders.items()):
        height = box.height(key)
        code = box.fill(height.holder(thickness), thickness, "", colour[0])
        words = tr("{system} back holders, {height}, for a {thickness} mm back", system=runner.title,
                   height=tr(height.name), thickness=f"{thickness:g}")
        if code:
            add(article_key(runner.brand, code), tr("{name} — {code}", name=words, code=code), count, tr("sets"))
        else:
            add(f"{runner.key}_holder_{key}", tr("{name} (article number: ask the supplier)", name=words), count,
                tr("sets"))
    for length, count in sorted(rails.items()):
        code = box.fill(box.gallery_code, thickness, runner.length_digit(length), colour[0])
        words = tr("{system} gallery rails {length} mm", system=runner.title, length=f"{length:g}")
        if code:
            add(article_key(runner.brand, code), tr("{name} — {code}", name=words, code=code), count, tr("sets"),
                note=tr("Ø10 into the front's holes"))
        else:
            add(f"{runner.key}_gallery_{length:g}", tr("{name} (article number: ask the supplier)", name=words), count,
                tr("sets"), note=tr("Ø10 into the front's holes"))
    if wide:
        add(f"{runner.key}_stabiliser", tr("{system} front stabiliser{code}", system=runner.title,
                                           code=f" — {box.stabiliser}" if box.stabiliser else ""), wide,
            note=tr("drawers {width} mm wide or wider; mark its two Ø10×10 holes in the front with it",
                    width=f"{box.stabiliser_from:g}"))
    add("box_screw_3.5x16", tr("Chipboard screw 3.5×16"), counts["slide_screw"] + counts["box_back_screw"],
        note=tr("the runners in the carcass and the back holders"))


def _glass_panes(cabinet: Cabinet, add) -> None:
    """Stage O1: the panes of glass doors, one line per size (ordered from the glazier)."""
    if not cabinet.overrides:
        return
    from .fittings import glass_pane
    sizes = Counter(tuple(round(v, 1) for v in glass_pane(cabinet, leaf)[1][::2])
                    for leaf in cabinet.door_leaves() if leaf.glass)
    for (width, height), count in sorted(sizes.items(), reverse=True):
        add(f"glass_pane_{GLASS_THICKNESS:g}_{width:g}x{height:g}",
            tr("Glass pane {thickness} mm, {width} × {height} mm", thickness=f"{GLASS_THICKNESS:g}",
               width=f"{width:g}", height=f"{height:g}"), count,
            note=tr("safety glass from the glazier; it sits {depth} mm deep in the frame grooves",
                    depth=f"{FRAME_GROOVE - FRAME_PANEL_CLEARANCE:g}"))


def _handles(add, counts) -> None:
    """The handles by model, hole spacing and colour (November 2026); the usual rail handle and round knob in their
    usual colour keep the keys and names they always had (a price list knows them)."""
    from .handles import DEFAULTS, describe
    models = sorted(key for key in counts if key.startswith("handle:") and counts[key])
    if not models:              # a plan that does not count them by model (nothing to tell apart)
        for spacing in sorted({float(key.removeprefix("handle_bar_")) for key in counts
                               if key.startswith("handle_bar_")}):
            add(f"handle_{spacing:g}", tr("Handle, hole spacing {spacing} mm", spacing=f"{spacing:g}"),
                counts[f"handle_bar_{spacing:g}"])
        add("knob", tr("Knob"), counts["handle_knob"])
        return
    for key in models:
        _, model, spacing, finish = key.split(":")
        spacing = float(spacing)
        if model == DEFAULTS["bar"] and not finish:
            add(f"handle_{spacing:g}", tr("Handle, hole spacing {spacing} mm", spacing=f"{spacing:g}"), counts[key])
        elif model == DEFAULTS["knob"] and not finish:
            add("knob", tr("Knob"), counts[key])
        else:
            code = f"handle_{model}" + (f"_{spacing:g}" if spacing else "") + (f"_{finish}" if finish else "")
            add(code, describe(model, spacing, finish), counts[key])


WALL_HANGERS = 2            # December 2026: one in each top back corner of a wall unit (an L corner: two per arm)


def wall_hangers(cabinet: Cabinet) -> HardwareItem:
    """December 2026: the hangers of a cabinet hung on the wall (the project knows it hangs: ``kitchen.row_of``). A
    concealed, adjustable hanger hooks over a steel wall rail behind a back set in (a groove 18 mm in from the rear
    edge); a back nailed on the rear edges leaves it no room, so that cabinet needs hangers made for it."""
    count = WALL_HANGERS * (2 if cabinet.corner_type == "l_shape" else 1)
    if cabinet.back_type == "surface":
        return HardwareItem("wall_hanger_surface", tr("Wall-cabinet hanger for a back nailed on"), count, tr("pcs"),
                            tr("{count} per wall unit, in its top back corners", count=count))
    return HardwareItem("wall_hanger", tr("Wall-cabinet hanger, concealed and adjustable"), count, tr("pcs"),
                        tr("{count} per wall unit, in its top back corners", count=count))


def hanging_note(cabinet: Cabinet) -> str:
    """December 2026: what to know before hanging a wall unit whose back is nailed on."""
    if cabinet.back_type != "surface":
        return ""
    return tr("Hangs on the wall with its back nailed on: a concealed hanger on a wall rail needs the back set in "
              "(groove, 18 mm in from the rear edge). Use hangers made for a nailed-on back, or screw the cabinet to "
              "the wall through a hanging rail; never let the back carry the cabinet.")


def drilling_notes(cabinet: Cabinet, plan: DrillingPlan | None = None) -> list[str]:
    plan = plan or drilling_plan(cabinet)
    if cabinet.is_gap:
        return _slot_notes(cabinet, plan)
    details = {
        "minifix": tr("Ø15 cam housing in the panel {distance} mm from the edge, Ø8 channel in the edge, Ø5×11 bolt "
                      "hole in the side; a Ø8 dowel next to it.", distance=f"{MINIFIX_A:g}"),
        "confirmat": tr("Ø7 clearance in the side (Ø10 countersink), Ø5 pilot in the panel edge."),
        "dowel": tr("Ø8 dowel holes in the panel edge and the side face; glued assembly."),
        "pocket": tr("15° pocket holes on the hidden faces of the panels (with a pocket-hole jig)."),
        "angle": _angle_note(cabinet),
        "cabineo": _cabineo_note(cabinet),
        "own": cabinet.own.describe() + "." if cabinet.own is not None else "",
        "none": tr("Nothing is drilled for them: the carcass is joined your own way."),
    }
    notes = [tr("Carcass joints: {connector}. {details}", connector=connector_name(cabinet.connector, cabinet),
                details=details[cabinet.connector])]
    if cabinet.has_fronts:
        overlay = cabinet.overlay
        cover = (tr("they cover {overlay} mm of the carcass edges", overlay=f"{overlay:g}") if overlay > 0
                 else tr("they sit inside the carcass with a {gap} mm gap, flush with its front",
                         gap=f"{-overlay:g}"))
        notes.append(tr("Fronts: {fit}; {cover}.", fit=overlay_name(cabinet.door_overlay), cover=cover))
    notes.extend(_construction_notes(cabinet, plan))
    if cabinet.sliding:
        notes.extend(sliding_notes(cabinet))
    elif cabinet.door_leaves():
        notes.append(tr("Hinges: {type}.", type="; ".join(hinge_description(cabinet, arm)
                                                          for arm in hinge_arms(cabinet, plan) or [None])))
        if cabinet.hinge_system is not None:
            notes.extend(_hinge_system_notes(cabinet))
        for leaf in cabinet.door_leaves():
            if leaf.bifold:
                continue
            width, height = leaf.size[0], leaf.size[2]
            if leaf.flap:
                notes.append(_flap_note(cabinet, leaf, plan))
                continue
            cups = sorted(round(h.origin[2], 1) for h in plan.holes
                          if h.purpose == "hinge_cup" and h.joint.startswith(f"{leaf.role}-hinge-"))
            positions = ", ".join(f"{p:g}" for p in cups or hinge_positions(height, end=cabinet.hinge_end))
            side = leaf.hinge_side
            if cabinet.hinge_system is not None:
                notes.append(_system_door_note(cabinet, leaf, positions))
                continue
            notes.append(tr("{door} ({width}×{height}): Ø35×13 mm cup holes on the {side} edge, {edge} mm from "
                            "the edge; {positions} mm from the bottom. Plate holes in the carcass side {line} mm from "
                            "the front edge, ±16 mm around the cup centre.", door=leaf.title, width=f"{width:g}",
                            height=f"{height:g}", side=tr("left") if side == "left" else tr("right"),
                            edge=f"{hinge_edge(cabinet.hinge_angle):g}", positions=positions,
                            line=f"{system_line(cabinet):g}"))
        if any(h.purpose == "hinge_screw_pilot" for h in plan.holes) and cabinet.hinge_system is None:
            notes.append(_cup_screw_note(HINGE_FIXING))
        frames = sorted({(cabinet.frame_of(leaf), cabinet.joint_of(leaf)) for leaf in cabinet.door_leaves()
                         if leaf.framed})
        for frame, joint in frames:
            if joint == "mitre":
                notes.append(tr("Framed doors: {frame} mm stiles and rails, {groove} mm deep groove for the {panel} mm "
                                "centre panel; all four full length, mitred at 45° in the corners and glued.",
                                frame=f"{frame:g}", groove=f"{FRAME_GROOVE:g}",
                                panel=f"{cabinet.frame_panel_thickness:g}"))
            else:
                notes.append(tr("Framed doors: {frame} mm stiles and rails, {groove} mm deep groove for the {panel} mm "
                                "centre panel; the rails between the stiles, on Ø{dowel} mm dowels at each end.",
                                frame=f"{frame:g}", groove=f"{FRAME_GROOVE:g}",
                                panel=f"{cabinet.frame_panel_thickness:g}", dowel=f"{DOWEL:g}"))
    pin_side = "left" if any(h.role == "left" and h.purpose == "shelf_pin" for h in plan.holes) else "right"
    pins = [h for h in plan.holes if h.purpose == "shelf_pin" and h.role == pin_side]
    if pins:
        # Hole origins are part-local: a partition (or a side on feet) starts above the floor.
        bottoms = {p.role: p.position[2] for p in cabinet.parts()}
        heights = sorted({round(bottoms[h.role] + h.origin[2], 1) for h in plan.holes
                          if h.purpose == "shelf_pin" and h.role in cabinet.uprights()})
        adjust = sum(1 for h in plan.holes if h.purpose == "shelf_pin_adjust" and h.role == pin_side) // 2
        notes.append(tr("Shelf pins Ø{diameter}×{depth}: {line} mm from the front/back edge, at {heights} mm from "
                        "the floor; plus {adjust} adjustment positions (32 mm).", diameter=f"{SHELF_PIN:g}",
                        depth=f"{SHELF_PIN_DEPTH:g}", line=f"{SYSTEM_LINE:g}",
                        heights=", ".join(f"{z:g}" for z in heights), adjust=adjust))
    bolts = [h for h in plan.holes if h.purpose == "rafix_bolt" and h.role == "left"]
    if bolts or any(h.purpose == "rafix_housing" for h in plan.holes):
        shelf = next(h for h in plan.holes if h.purpose == "rafix_housing")
        notes.append(tr("Rafix connectors: a Ø{housing}×{depth} bore under each shelf end, its centre {centre} mm from "
                        "the side panel, in the rows of the Ø{bolt} bolt holes {line} mm from the front/back edge, at "
                        "half the shelf's thickness; turn the housing to lock the shelf.",
                        housing=f"{RAFIX_HOUSING:g}", depth=f"{shelf.depth:g}", centre=f"{RAFIX_CENTRE:g}",
                        bolt=f"{RAFIX_BOLT[0]:g}", line=f"{SYSTEM_LINE:g}"))
    if any(h.purpose == "hidden_support_shelf" for h in plan.holes):
        notes.append(tr("Hidden shelf supports: Ø{diameter}×{side} holes in the sides and Ø{diameter}×{shelf} holes in "
                        "the shelf ends at half their thickness, {line} mm from the front/back edge; slide the shelf "
                        "onto the rods.", diameter=f"{HIDDEN_SUPPORT[0]:g}", side=f"{HIDDEN_SUPPORT[1]:g}",
                        shelf=f"{HIDDEN_SUPPORT[2]:g}", line=f"{SYSTEM_LINE:g}"))
    if cabinet.drawer_count and cabinet.runner_system is not None:
        notes.extend(_runner_notes(cabinet, plan))
    elif cabinet.total_drawers:
        notes.append(tr("Slides: Ø3 pilot holes in the carcass sides and drawer sides, {line} mm from the front edge "
                        "and multiples of 32 mm; slide length {length} mm.", line=f"{SYSTEM_LINE:g}",
                        length=" / ".join(f"{length:g}" for length in cabinet.drawer_slides())))
    if cabinet.gap_drawers or cabinet.space_drawers:
        notes.append(tr("Drawers between the shelves: their slides start at the back of their fronts; behind doors the "
                        "front stands {setback} mm back and has no handle (a grip on its top edge). Check that the "
                        "hinges clear the slides.", setback=f"{INNER_DRAWER_SETBACK:g}"))
    # A blind panel under an oven is the only front of a base oven cabinet: it gets no handle.
    handled = cabinet.has_fronts and not (cabinet.niche_blind and not cabinet.door_count and not cabinet.drawer_count
                                          and not cabinet.niche_door)
    if handled and cabinet.handle_type in ("bar", "knob"):
        handle = (tr("two Ø5 holes {spacing} mm apart", spacing=f"{cabinet.handle_spacing:g}")
                  if cabinet.handle_spacing else tr("one Ø5 hole (knob)"))
        notes.append(tr("Handle: {handle}, drilled from the inside; on doors 40 mm from the opening edge.",
                        handle=handle))
        if cabinet.drawer_handles == "own" and cabinet.total_drawers:     # November 2026: the drawers' own
            spacing = cabinet.drawer_handle_spacing
            notes.append(tr("Drawer fronts: their own handle, {handle}.",
                            handle=tr("two Ø5 holes {spacing} mm apart", spacing=f"{spacing:g}") if spacing
                            else tr("one Ø5 hole (knob)")))
        if plan.counts["handle_screw_long"]:
            notes.append(tr("Drawer handles: drill the drawer box front too, Ø{diameter} at the same place as the "
                            "holes in the drawer front; the screws go through both.",
                            diameter=f"{HANDLE_CLEARANCE:g}"))
    elif handled and cabinet.handle_type == "profile":
        notes.append(tr("Handle: aluminium edge profile on the top edge of every front (glued or screwed from "
                        "behind); the fronts are {height} mm lower for it.", height=f"{EDGE_PROFILE_HEIGHT:g}"))
    elif handled:
        notes.append(tr("Push to open: no handles. A latch under the panel above each door on Ø5 holes {line} and "
                        "{line2} mm from the front edge; hinges without spring; push-to-open units on the drawer "
                        "slides.", line=f"{system_line(cabinet):g}", line2=f"{system_line(cabinet) + 32:g}"))
    if cabinet.on_feet:
        from .legs import describe
        points = leg_positions(cabinet)
        inset = min(min(x, cabinet.width - x) for x, _ in points)
        edge = min(y for _, y in points)
        notes.append(tr("{legs}: {count} pieces, centres {inset} mm from the sides and {edge} mm from the front.",
                        legs=describe(cabinet.leg_model, cabinet.leg_length, cabinet.leg_top, cabinet.leg_bottom,
                                      cabinet.leg_colour, cabinet.leg_accent, cabinet.leg_rods),
                        count=plan.counts["leg"], inset=f"{inset:g}", edge=f"{edge:g}"))
        if cabinet.leg_model == "glide":
            notes.append(tr("Glides: screwed under the bottom edges of the sides, along the depth."))
    if cabinet.clip_plinth:
        notes.append(tr("Plinth clipped on the legs, {setback} mm behind the front; cut it to the height the legs "
                        "are set to.", setback=f"{cabinet.plinth_setback:g}"))
    if cabinet.plinth_back:
        notes.append(tr("Back plinth {setback} mm in from the back.", setback=f"{cabinet.plinth_back_setback:g}"))
    if cabinet.plinth_support_centres:
        notes.append(tr("Plinth supports at {positions} mm from the left side (centres): screwed through the plinths "
                        "into their ends.", positions=", ".join(f"{c:g}" for c in cabinet.plinth_support_centres)))
    if cabinet.overrides:
        from .cabinet_exceptions import exception_notes
        notes.extend(exception_notes(cabinet, plan.elevation))
    notes.extend("⚠ " + issue.message for issue in plan.issues)
    return notes


def _body_note(cabinet: Cabinet) -> str:
    """November 2026: how a table or a bed is put together."""
    rails = []
    if cabinet.has_back_rail:
        rails.append(tr("a {height} mm back rail", height=f"{cabinet.back_rail_height:g}"))
    if cabinet.front_rail_height:
        rails.append(tr("a {height} mm footboard", height=f"{cabinet.front_rail_height:g}") if cabinet.is_bed
                     else tr("a {height} mm front rail", height=f"{cabinet.front_rail_height:g}"))
    joined = ", ".join(rails) or tr("no rails")
    if cabinet.is_bed:
        head = tr("a headboard {height} mm above the bed, from the floor", height=f"{cabinet.headboard_height:g}")             if cabinet.has_headboard else tr("no headboard")
        return tr("Bed: no top; the mattress lies on the bottom between the sides; {rails}; {head}. The sides and the "
                  "bottom are jointed to the headboard.", rails=joined, head=head)
    legs = tr("on legs in the corners inside the aprons, screwed under the top ({length} mm)",
              length=f"{cabinet.leg_length:g}") if cabinet.on_feet else tr("the sides stand on the floor")
    return tr("Table: a top on two sides, no bottom; {rails}; {legs}.", rails=joined, legs=legs)


def _cup_screw_note(fixing: tuple) -> str:
    return tr("Hinge cup screws: Ø{diameter}×{depth} pilot holes {spacing} mm apart, {offset} mm from the cup centre "
              "away from the edge (pilot holes: the screws also bite without them).",
              diameter=f"{HINGE_SCREW_PILOT[0]:g}", depth=f"{HINGE_SCREW_PILOT[1]:g}", spacing=f"{fixing[0]:g}",
              offset=f"{fixing[1]:g}")


def _angle_note(cabinet: Cabinet) -> str:
    """Where a cabinet's angle connectors are screwed (November 2026: two screws into each board)."""
    rail_spacing, rail_from, host_spacing, host_from, _ = ANGLE_TYPES[cabinet.angle_type]
    return tr("A {kind} angle connector in each inside corner, two screws into each board: Ø{diameter} pilot holes "
              "{rail_spacing} mm apart, {rail_from} mm from the other board, in the jointed board (bottom, top, "
              "shelf); {host_spacing} mm apart, {host_from} mm from the jointed board, in the side. Nothing is "
              "drilled for the bolt that joins the two parts; the pilot holes only mark the place (the screws "
              "also bite without them).", kind=tr(ANGLE_TYPE_NAMES[cabinet.angle_type]).lower(),
              diameter=f"{ANGLE_PILOT[0]:g}", rail_spacing=f"{rail_spacing:g}", rail_from=f"{rail_from:g}",
              host_spacing=f"{host_spacing:g}", host_from=f"{host_from:g}")


def _hinge_system_notes(cabinet: Cabinet) -> list[str]:
    """Stage F: which supplier hinge the doors are drilled for, how it is set and where the values come from."""
    system = cabinet.hinge_system
    setting = hinge_geometry(cabinet).setting
    notes = [tr("Hinge system: {hinge} ({sources}).", hinge=system.title, sources=sources_text(system) or "–")]
    if setting.rule:
        notes.append(tr("Boring distance {boring} mm with a {spacing} mm mounting plate: the {overlay} mm overlay by "
                        "{brand}'s rule.", boring=f"{setting.boring:g}", spacing=f"{setting.spacing:g}",
                        overlay=f"{cabinet.overlay:g}", brand=system.brand))
    elif system.cup_distance(cabinet.hinge_angle) is not None:
        notes.append(tr("Boring distance {boring} mm from {brand}'s catalogue.", boring=f"{setting.boring:g}",
                        brand=system.brand))
    else:
        notes.append(tr("Boring distance {boring} mm: Freeniture's value, the library gives none for this hinge; check "
                        "it against the maker's table.", boring=f"{setting.boring:g}"))
    if system.note:
        notes.append(tr(system.note))
    return notes


def _flap_note(cabinet: Cabinet, leaf, plan: DrillingPlan) -> str:
    """A door hinged at its top or bottom edge: where its cups and the plates on the board behind it go."""
    cups = sorted(round(h.origin[0], 1) for h in plan.holes
                  if h.purpose == "hinge_cup" and h.joint.startswith(f"{leaf.role}-hinge-"))
    board = next((p.display_name for p in cabinet.parts() if p.role == cabinet.hinge_upright(leaf)), "")
    return tr("{door} ({width}×{height}): hinged at its {side} edge (a flap); Ø35 cup holes {edge} mm from that edge, "
              "{positions} mm from the left end; plate holes in {board}, {line} mm from the front edge.",
              door=leaf.title, width=f"{leaf.size[0]:g}", height=f"{leaf.size[2]:g}",
              side=tr("top") if leaf.hinge_side == "top" else tr("bottom"), edge=f"{hinge_geometry(cabinet).edge:g}",
              positions=", ".join(f"{p:g}" for p in cups), board=board or "—", line=f"{system_line(cabinet):g}")


def _system_door_note(cabinet: Cabinet, leaf, positions: str) -> str:
    geometry = hinge_geometry(cabinet)
    side = tr("left") if leaf.hinge_side == "left" else tr("right")
    text = tr("{door} ({width}×{height}): Ø{cup}×{depth} mm cup holes on the {side} edge, {edge} mm from the edge; "
              "{positions} mm from the bottom.", door=leaf.title, width=f"{leaf.size[0]:g}", height=f"{leaf.size[2]:g}",
              cup=f"{geometry.cup:g}", depth=f"{geometry.cup_depth:g}", side=side, edge=f"{geometry.edge:g}",
              positions=positions)
    if geometry.fixing and geometry.fixing_hole:
        text += " " + tr("Cup dowels Ø{diameter}×{depth}: {spacing} mm apart, {offset} mm from the cup centre away from "
                         "the edge.", diameter=f"{geometry.fixing_hole[0]:g}", depth=f"{geometry.fixing_hole[1]:g}",
                         spacing=f"{geometry.fixing[0]:g}", offset=f"{geometry.fixing[1]:g}")
    elif geometry.fixing:
        text += " " + _cup_screw_note(geometry.fixing)
    holes = ", ".join(tr("{line} mm from the front edge at {offset} mm", line=f"{y:g}", offset=f"{dz:+g}")
                      for y, dz in geometry.plate)
    text += " " + tr("Plate holes Ø{diameter}×{depth} in the carcass side: {holes} from the cup centre.",
                     diameter=f"{geometry.plate_hole[0]:g}", depth=f"{geometry.plate_hole[1]:g}", holes=holes)
    return text


def _runner_notes(cabinet: Cabinet, plan: DrillingPlan) -> list[str]:
    """Stage F: the supplier's runners: what the drawer box and the carcass must be for them."""
    runner = cabinet.runner_system
    if runner.box is not None:
        return _metal_box_notes(cabinet)
    length = cabinet.drawer_slide_length_resolved
    box = next(p for p in cabinet.parts() if p.group == "drawer" and p.role.endswith("_side_l"))
    notes = [tr("Runners: {runner} ({sources}), nominal length {length} mm; the inside depth must be at least {depth} "
                "mm; drawer boxes {box} mm long, {clearance} mm from the carcass on each side.", runner=runner.title,
                sources=sources_text(runner) or "–", length=f"{length:g}", depth=f"{length + runner.depth_extra:g}",
                box=f"{box.size[1]:g}", clearance=f"{cabinet.slide_clearance:g}")]
    positions = runner.holes_for(length)
    drilled = any(h.purpose == "slide_carcass" for h in plan.holes)
    if positions and not drilled:
        notes.append(tr("Runner screws in the carcass sides at {positions} mm from the front edge (the catalogue gives "
                        "no height: set them with the runner or the maker's template).",
                        positions=", ".join(f"{y:g}" for y in positions)))
    elif drilled:
        notes.append(tr("Runner screws: Ø{diameter} pilot holes in the carcass sides and drawer sides as drilled in "
                        "the plan.", diameter=f"{runner.pilot[0]:g}"))
    if runner.rear_hole and runner.rear_hole_in == "back":
        diameter, inward, up, depth = runner.rear_hole
        notes.append(tr("The drawer back gets a Ø{diameter}×{depth} mm hole in its rear face beside each side, {inward} "
                        "mm from the side's inner face and {up} mm above the drawer bottom's underside, for the "
                        "runner's rear hook.", diameter=f"{diameter:g}", depth=f"{depth:g}", inward=f"{inward:g}",
                        up=f"{up:g}"))
    elif runner.rear_hole:
        diameter, inward, up, depth = runner.rear_hole
        notes.append(tr("Each drawer side gets a Ø{diameter}×{depth} mm hole in its rear end, {inward} mm from its "
                        "outer face and {up} mm up, for the runner's rear hook.", diameter=f"{diameter:g}",
                        depth=f"{depth:g}", inward=f"{inward:g}", up=f"{up:g}"))
    if runner.mount == "under" and runner.bottom_recess:
        notes.append(tr("The drawer bottom sits {recess} mm above the lower edges of the drawer sides, between the "
                        "four walls, so the runners fit under it.", recess=f"{runner.bottom_recess:g}"))
    if runner.note:
        notes.append(tr(runner.note))
    return notes


def _metal_box_notes(cabinet: Cabinet) -> list[str]:
    """November 2026: a metal drawer box: what the workshop cuts and drills for it."""
    runner = cabinet.runner_system
    box = runner.box
    length = cabinet.drawer_slide_length_resolved
    t = cabinet.drawer_box_thickness
    notes = [tr("Drawers: {system} ({sources}), metal sides {colour}, nominal length {length} mm, {load} kg; the inside "
                "depth must be at least {depth} mm. The workshop cuts each drawer's bottom (inside width − {bottom} × "
                "nominal length − {bottom_length}, {thickness} mm) and back (inside width − {back}, {thickness} mm) "
                "and fits its front.", system=runner.title, sources=sources_text(runner) or "–",
                colour=tr(box.colour(cabinet.box_colour)[1]), length=f"{length:g}", load=f"{cabinet.box_load:g}",
                depth=f"{length + runner.depth_extra:g}", bottom=f"{box.bottom_width:g}",
                bottom_length=f"{box.bottom_length:g}", thickness=f"{t:g}", back=f"{box.back_width:g}"),
             tr("The runners stand on the board under the drawer (the lowest) or on the drawer's line; their screws "
                "are drilled {row} mm above it, the front's connection holes {holes} mm above it.",
                row=f"{box.carcass_row:g}", holes=" / ".join(f"{z:g}" for z in box.front_holes))]
    if runner.note:
        notes.append(tr(runner.note))
    return notes


def _slot_notes(cabinet: Cabinet, plan: DrillingPlan) -> list[str]:
    """An appliance slot: what the workshop leaves free and makes for it."""
    notes = [tr("Appliance slot {width} × {height} × {depth} mm: no carcass; leave it free for the appliance.",
                width=f"{cabinet.width:g}", height=f"{cabinet.height:g}", depth=f"{cabinet.depth:g}")]
    if cabinet.door_count:
        front = next(p for p in cabinet.parts() if p.role == APPLIANCE_FRONT)
        notes.append(tr("Decor front panel {width} × {height} mm, no hinges: it is screwed to the appliance's door "
                        "with the fixing set and template that come with the appliance.",
                        width=f"{front.size[0]:g}", height=f"{front.size[2]:g}"))
        if cabinet.has_plinth:
            notes.append(tr("The plinth runs on in front of the appliance; cut it to the height its door needs "
                            "(see the appliance's installation sheet)."))
    if cabinet.worktop_thickness:
        notes.append(tr("The worktop runs over the slot; fix the appliance's brackets to its underside."))
    notes.extend("⚠ " + issue.message for issue in plan.issues)
    return notes


def _construction_notes(cabinet: Cabinet, plan: DrillingPlan) -> list[str]:
    """Stage C: partitions, backs, corner units and fillers."""
    notes = []
    if cabinet.partition_count:
        widths = " / ".join(f"{w:.1f}".rstrip("0").rstrip(".") for w in cabinet.bay_clear_widths())
        notes.append(tr("Partitions: {count}, bays {widths} mm clear. They stand between the bottom and the top and "
                        "are jointed like the sides; shelf pins at the same height on both faces are drilled "
                        "through; joints from the right-hand bay are moved {shift} mm back.",
                        count=cabinet.partition_count, widths=widths, shift="16"))
        if cabinet.door_count == 2 and any(h.purpose == "hinge_plate" and h.role.startswith("partition_")
                                           for h in plan.holes):
            notes.append(tr("Two doors hinge on each partition from both faces; the right-hand door's hinges are "
                            "{stagger} mm closer to its middle so the plate screws do not meet.",
                            stagger=f"{HINGE_STAGGER:g}"))
    if cabinet.back_type == "groove":
        back = next(p for p in cabinet.parts() if p.role == "back")
        notes.append(tr("Back in a groove: mill a {width}×{depth} mm groove {setback} mm from the rear edge in the "
                        "sides, the bottom and the top; the back panel is {length}×{height} mm.",
                        width=f"{cabinet.back_thickness + BACK_GROOVE_WIDTH_PLAY:g}",
                        depth=f"{cabinet.groove_depth:g}", setback=f"{cabinet.back_groove_setback:g}",
                        length=f"{back.size[0]:g}", height=f"{back.size[2]:g}"))
    elif cabinet.back_type == "rabbet":
        back = next(p for p in cabinet.parts() if p.role == "back")
        notes.append(tr("Back in a rabbet: mill a {width}×{depth} mm rabbet along the rear inner edge of the sides, "
                        "the bottom and the top; the back panel is {length}×{height} mm, flush with the rear.",
                        width=f"{cabinet.back_thickness + BACK_GROOVE_WIDTH_PLAY / 2:g}",
                        depth=f"{cabinet.back_rabbet_depth:g}", length=f"{back.size[0]:g}",
                        height=f"{back.size[2]:g}"))
    elif cabinet.has_back_rail and cabinet.body == "carcass":
        notes.append(tr("Open back: a {height} mm rail at the top back of every bay keeps the carcass square and "
                        "fixes it to the wall.", height=f"{cabinet.back_rail_height:g}"))
    if cabinet.body != "carcass":
        notes.append(_body_note(cabinet))
    if cabinet.corner_type == "l_shape":
        notes.append(tr("L-shaped corner {width}×{corner} mm: the bottom, top and shelves are two boards each, "
                        "glued edge to edge on Ø8 dowels.", width=f"{cabinet.width:g}",
                        corner=f"{cabinet.corner_width:g}"))
        if cabinet.door_count:
            notes.append(tr("Door 2 hangs on door 1 with bi-fold hinges: cups {edge} mm from its corner edge, the "
                            "hinge plates on the back of door 1 on Ø2.5 pilots {line} mm from its corner edge, ±16 mm "
                            "around each hinge (check the hinge maker's template); the handle is on door 2.",
                            edge=f"{BIFOLD_EDGE:g}", line=f"{BIFOLD_PLATE_LINE:g}"))
        cleats = [p for p in cabinet.parts() if p.role.startswith("shelf_") and p.role.endswith("_cleat")]
        if cleats:
            notes.append(tr("Each L shelf rests at its back corner on a {thickness}×{height} mm cleat along the "
                            "second back, glued and screwed through the back.",
                            thickness=f"{cabinet.panel_thickness:g}", height=f"{cleats[0].size[2]:g}"))
    elif cabinet.corner_type == "blind":
        side = tr("left") if cabinet.corner_side == "left" else tr("right")
        notes.append(tr("Blind corner: the {side} {blind} mm sit behind the other run and are closed by a blind "
                        "panel fixed from inside with angle brackets; the door opens away from the corner.",
                        side=side, blind=f"{cabinet.blind_width:g}"))
        if cabinet.corner_filler:
            notes.append(tr("Corner filler {filler} mm: stands in the front plane of the other run, on the blind "
                            "panel, so its doors and this door clear each other.",
                            filler=f"{cabinet.corner_filler:g}"))
    if cabinet.cutout != "none":
        low, high = cabinet.cutout_span()
        notes.append(tr("Worktop cut-out for a {kind}: {width}×{depth} mm, {left} mm from the cabinet's left side, "
                        "centred in the worktop depth; seal the cut edges.",
                        kind=cutout_kind_name(cabinet.cutout, cabinet.cutout_shape).lower(),
                        width=f"{cabinet.cutout_width:g}", depth=f"{cabinet.cutout_depth:g}", left=f"{low:g}"))
        if cabinet.top_rails:
            notes.append(tr("The {kind} reaches below the worktop, so the carcass has no top: a front and a back rail "
                            "are jointed between the sides instead, clear of the cut-out.",
                            kind=cutout_name(cabinet.cutout).lower()))
    if cabinet.has_niche:
        heights = " + ".join(f"{h:g}" for h in cabinet.niche_heights)
        notes.append(tr("Appliance niche {width} × {heights} mm (clear), from {bottom} mm above the floor of the "
                        "cabinet. The boards round it stop {vent} mm short of the back and the back is left open "
                        "behind the appliance, so air can flow; check the sizes against the appliance's installation "
                        "sheet.", width=f"{cabinet.width - 2 * cabinet.panel_thickness:g}", heights=heights,
                        bottom=f"{cabinet.niche_bottom:g}", vent=f"{NICHE_VENT_GAP:g}"))
        if cabinet.niche_door:
            notes.append(tr("The door in front of the niche is fixed to the appliance's door with the slide fittings "
                            "that come with the appliance; put ventilation grilles in the plinth and at the top."))
    if cabinet.drawer_bays:
        notes.append(tr("Drawers only in bay(s) {bays}; the other bays keep their shelves and doors.",
                        bays=", ".join(str(b) for b in cabinet.drawer_bays)))
    fillers = [(tr("left"), cabinet.filler_left), (tr("right"), cabinet.filler_right), (tr("top"), cabinet.filler_top)]
    fillers = [f"{name} {value:g} mm" for name, value in fillers if value]
    if fillers:
        notes.append(tr("Fillers: {fillers}; each is glued to a cleat that is screwed from inside through the "
                        "carcass; scribe the wall/ceiling edge on site.", fillers=", ".join(fillers)))
    ends = [name for name, on in ((tr("left"), cabinet.end_panel_left), (tr("right"), cabinet.end_panel_right),
                                  (tr("back"), cabinet.end_panel_back)) if on]
    if ends:
        notes.append(tr("Decor panels ({sides}): {thickness} mm {material}, banded all round, from the floor to the "
                        "top of the cabinet and flush with the doors; glued and screwed from inside (the screws "
                        "never come through).", sides=", ".join(ends), thickness=f"{cabinet.end_thickness:g}",
                        material=cabinet.front_material))
    if cabinet.duct_diameter:
        from .cabinet import DUCT_CLEARANCE
        notes.append(tr("Hood duct: a Ø{hole} mm hole through {count} board(s) above the hood (top included) for a "
                        "Ø{duct} mm duct, centred across the cabinet; cut it with a hole saw or the router and check "
                        "the hood's datasheet for where its outlet is.",
                        hole=f"{cabinet.duct_diameter + DUCT_CLEARANCE:g}", count=plan.counts["duct"],
                        duct=f"{cabinet.duct_diameter:g}"))
    if cabinet.worktop_back_overhang:
        notes.append(tr("The worktop reaches {overhang} mm beyond the back (a seating side): {support}.",
                        overhang=f"{cabinet.worktop_back_overhang:g}",
                        support=tr("no support is needed") if cabinet.worktop_back_overhang <= 300
                        else tr("fix worktop support brackets or a leg under it, at least every 600 mm")))
    return notes
