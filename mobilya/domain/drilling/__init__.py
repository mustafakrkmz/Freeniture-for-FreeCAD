"""Drilling model: every hole of a cabinet, generated from the specification.

One source of truth for the drilling plan, hardware counts, technical drawings, CNC files
and the holes shown in the 3D FreeCAD model. Pure Python; shared with FreeCAD 3.11.

Coordinates are part-local millimetres (origin at the panel's minimum corner, cabinet axes:
X width, Y depth, Z height). A hole starts at ``origin`` on its entry ``face`` and goes
``depth`` along ``direction`` into the material. Grooves (a back panel in a groove) are
milled boxes in the same part-local coordinates.

Fitting dimensions follow the common 32 mm system and widely used European fittings
(Minifix 15, Ø8×30 dowels, 7×50 confirmat, Ø35 hinge cups). They are defaults, not a
standard: the drilling plan states them so the workshop can check them against its fittings.

The model is split by topic, one module each: ``common``, ``leg_holes``, ``carcass_joints``, ``panel_screws``, ``collisions``, ``sliding_doors``, ``shelf_holes``, ``hinge_holes``, ``handle_holes``, ``drawer_holes``, ``plan``.
Every name stays importable from ``mobilya.domain.drilling``.
"""
from .common import (  # noqa: F401
    ADJUST_PURPOSES, ANGLE_PILOT, ANGLE_SCREWS, AXIS_INDEX, BACK_PANEL_EDGE, BACK_PANEL_SPACING, BIFOLD_EDGE,
    BIFOLD_PILOT, BIFOLD_PLATE_LINE, _blind, BOARDS_INSIDE, _boards_on, BOX_PILOT, BOX_SCREW, _Builder, CABINEO_AXIS,
    CABINEO_DEPTH, CABINEO_FIRST, CABINEO_INSERTS, CABINEO_MIN_BOARD, CABINEO_PITCH, CABINEO_POCKET, _capital,
    CONFIRMAT_HEAD, CONFIRMAT_LENGTH, CONFIRMAT_PILOT, CONFIRMAT_THROUGH, connector_name, CONNECTOR_NAMES, CROSS_WALL,
    DOWEL, DOWEL_FACE_DEPTH, DOWEL_LENGTH, drawer_box_of, DrillingPlan, DrillIssue, EDGE_DOWEL_DEPTH, EdgeProfile,
    END_PANEL_EDGE, END_PANEL_SPACING, face_name, _face_order, FACE_PILOT, face_view, _faces_interior, FaceView,
    FILLER_PILOT, FILLER_SCREW, FILLER_SCREW_END, FILLER_SCREW_LENGTHS, flat_view, GLIDE_EDGE, Groove, GROOVE_NAMES,
    HANDLE_CLEARANCE, HANDLE_EDGE, HANDLE_END, HANDLE_HEAD, HANDLE_HEAD_PROUD, HANDLE_HEAD_ROOM, HANDLE_HOLE,
    HANDLE_SPACINGS, HIDDEN_MIN_SHELF, HIDDEN_SUPPORT, HINGE_ARMS, HINGE_BOARD_CLEARANCE, HINGE_CUP, HINGE_CUP_DEPTH,
    HINGE_CUP_DISTANCE, HINGE_CUP_GAP, HINGE_EDGE, HINGE_END, HINGE_FIXING, HINGE_MIN_END, HINGE_MIN_SPACING,
    HINGE_PLATE_HOLE, HINGE_PLATE_SPREAD, HINGE_SCREW_PILOT, HINGE_STAGGER, Hole, JOINT_END_OFFSET, KerfStrip,
    LATCH_EDGE, LATCH_LENGTH, LATCH_PLATE_HOLE, LEG_EDGE, LEG_INSET, LEG_PARTITION_CLEARANCE, LEG_PLINTH_ROOM,
    LEG_SPACING, LEVELLER_INSERT, MIN_WALL, MINIFIX_A, MINIFIX_BOLT, MINIFIX_EDGE_HOLE, MINIFIX_HOUSING,
    MINIFIX_MIN_THICKNESS, NICHE_BOARDS, OPEN_PURPOSES, OPPOSITE, OPTIONAL_PURPOSES, POCKET, POCKET_ANGLE, PURPOSES,
    RAFIX_BOLT, RAFIX_CENTRE, RAFIX_HOUSING, RAFIX_MIN_SHELF, _round, _round_mm, SHELF_PIN, SHELF_PIN_DEPTH,
    SHELF_PIN_DROP, SIDE_SUPPORTS, SIDE_WORD, side_word, SLIDE_AXIS, SLIDE_PILOT, SLOT_KINDS, _spread, SYSTEM_LINE,
    system_line, SYSTEM_PITCH, _thickness, _vector,
)
from .leg_holes import (  # noqa: F401
    _clear_of_bends, _glide_positions, _l_leg_positions, _leg_frame, _leg_half, leg_positions, _leg_rule_positions,
    _levellers,
)
from .carcass_joints import (  # noqa: F401
    _angle_fits, _bend_seams, _between, _cabineo, _cabineo_checks, cabineo_hole, cabineo_hole_of,
    carcass_joint_positions, _carcass_joints, _dowel, _edge_dowels, _End, FACED_PURPOSES, _facing, flipped_roles,
    frame_dowel_heights, _frame_dowels, joint_class, JOINT_CLASSES, joint_lines, joint_positions, JOINT_SPACINGS,
    _l_rails, _own_connector, _pocket, _pocket_face_sign, _rails, _split_rails,
)
from .panel_screws import (  # noqa: F401
    _back_grooves, _clear_on, _count_filler_screw, duct_boards, duct_centre, _duct_holes, _end_panel_screws,
    filler_pilot_depth, filler_screw_length, _filler_screws, _free_positions, _uncovered,
)
from .collisions import (  # noqa: F401
    _check_collisions_and_bounds, _clashes, _crosses, _in_groove, _meets, _priority, _relocated_pin, _span,
    _through_pair, _too_close,
)
from .sliding_doors import _sliding, sliding_pull_points  # noqa: F401
from .shelf_holes import (  # noqa: F401
    _bent_upright, _full_rows, _pin_groups, _pin_setback, rafix_depth, _shelf_holes, _shelf_pins, _support, _Upright,
)
from .hinge_holes import (  # noqa: F401
    _bifold, bifold_face, _clear_of_boards, _count_hinge, _cup_fixing, door_hinge_problems, _flap_hinges,
    framed_cup_minimum, framed_hinge_minimum, _hinge_board_issues, _hinge_boards, _hinge_cabinet, hinge_cabinet,
    hinge_clash_text, hinge_count, hinge_edge, HINGE_EXTRA, _hinge_geometry, hinge_geometry, HINGE_MIN_PITCH,
    hinge_positions, _hinge_system_issues, HingeFix, HingeGeometry, _hinges, max_hinges, OWN_HINGE, _rule_plated,
)
from .handle_holes import (  # noqa: F401
    _bifold_handle, _boards_at, _box_front, _count_model, _door_boards, _door_centre, door_handle, door_handle_layout,
    door_handle_rule, door_handle_x, _door_place, face_handle, face_handle_rule, front_handle_layout, _handle_blocked,
    handle_boards, _handle_centre, _handle_clearance, _handle_holes, handle_issue, handle_place, handle_problems,
    _handle_role, handle_setup, _handles, HandleSetup, latch_positions, _latch_rail, _latches, _meets_box,
    _through_box, _top_rail_issues,
)
from .drawer_holes import (  # noqa: F401
    _bottom_grooves, _clear_of_handle, _drawers, _metal_box, metal_box_holes, _runner_patterns,
    _shifted_slide_pattern, _slide_pattern,
)
from .plan import (  # noqa: F401
    BLOCKING, _build_plan, _cached_plan, checked_plan, drilling_plan, faced_roles, flip_problems, _formniture_designs,
    _front_design_issues, groove_data, groove_from_data, handle_choice_misfits, handle_misfits, hinge_clash_fixes,
    hinge_shelf_clashes, _hole_changes, hole_data, hole_from_data, hole_signature, _interior, model_extra, model_plan,
    _own_operations, raw_issues, _raw_plan, _shape_issues, SHAPE_PLAY, unmatched_hole_changes,
)
from ..cabinet import (  # noqa: F401
    ANGLE_TYPES, APPLIANCE_FRONT, BACK_GROOVE_SETBACK, BACK_GROOVE_WIDTH_PLAY, CABINEO_NAMES, CABINEO_TYPES, Cabinet,
    CabinetPart, CONNECTORS, cutout_name, DoorLeaf, DOWEL_SIZES, FACE_HANDLE_EDGE, FRAME_GROOVE, handle_name,
    HINGE_END_RANGE, MINIFIX_SIZES, NO_CONNECTOR, NO_SUPPORT, SHELF_FRONT_SETBACK, SHELF_PLAY, shelf_support_name,
    SHELF_SUPPORTS, TOP_RAIL_ROLES,
)
from ..cabinet import HANDLE_KEYS as _HANDLE_KEYS  # noqa: F401
from .. import interior_tree  # noqa: F401
from ..connectors import OWN  # noqa: F401
from ..suppliers import HingeSetting  # noqa: F401
from ..suppliers import hinge_setting  # noqa: F401
