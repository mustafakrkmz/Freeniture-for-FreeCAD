from dataclasses import asdict
import math
import logging
import re
from typing import Any

from mobilya.domain.cabinet import Cabinet, DERIVED_PARAMETERS, EXPRESSION_NAMES, NUMERIC_KINDS, PARAMETERS, from_native
from mobilya.i18n import LANGUAGES, load_catalog, tr
from mobilya.services.overrides import PART_TRANSACTIONS
from .document_ops import is_valid
from . import edge_colors, exploded, fittings, holes, marks, numbering, worktops
from .document_ops import document, transaction, validate_shape

LOG = logging.getLogger("mobilya")
PROPERTY_TYPES = {"length": "App::PropertyLength", "int": "App::PropertyInteger", "str": "App::PropertyString",
                  "bool": "App::PropertyBool", "list": "App::PropertyString", "texts": "App::PropertyString", "overrides": "App::PropertyStringList",
                  "system": "App::PropertyString"}
# Tooltips in FreeCAD's property editor, so the file explains itself without Freeniture.
PROPERTY_DOCS = {"Overrides": "Freeniture part exceptions: one line per exception, role/key=value (e.g. shelf_02/rows=2, "
                              "door_1/hinge_side=right, left/material=Oak). The parts are built with them.",
                 "HingeSystem": "Freeniture: the supplier hinge system the doors are drilled for, a copy of its library "
                                "entry as JSON (maker, article numbers, cup and plate drilling, catalogue). Empty = "
                                "Freeniture's generic hinge.",
                 "RunnerSystem": "Freeniture: the supplier drawer runner system the drawers are built and drilled for, "
                                 "a copy of its library entry as JSON. Empty = Freeniture's generic ball-bearing slide."}
# Read-only mirrors on the App::Part; numeric only (expressions cannot bind strings).
MIRRORED = tuple(prop for prop, kind in PARAMETERS.values() if kind in NUMERIC_KINDS)
# Panel colours by group (RGB 0–1). The carcass uses the familiar light wood tone.
DEFAULT_COLOR = (0.969, 0.725, 0.424)
GROUP_COLORS = {
    "back": (0.93, 0.91, 0.86, 1.0),
    "plinth": (0.33, 0.33, 0.35, 1.0),
    "front": (0.96, 0.95, 0.92, 1.0),
    "drawer": (0.86, 0.80, 0.70, 1.0),
    "filler": (0.90, 0.89, 0.85, 1.0),
    "end_panel": (0.96, 0.95, 0.92, 1.0),
}
FRONT_GROUPS = {"front"}
# Stage O1: a part exception set, reset to the rule, or removed (its part gone) — one Undo step each
# (PART_TRANSACTIONS, from the pure-Python service).
TRANSACTIONS = ("Create cabinet", "Resize cabinet", "Delete cabinet", "Move cabinet", "Update cabinet",
                *PART_TRANSACTIONS, "Rebuild cabinet by its rules",
                "Change hardware",      # stage F: supplier systems for one or all cabinets
                "Apply production rules",   # a rule set applied to one, several or every cabinet
                "Drawer in a gap",      # a drawer into a gap between the shelves (the click flow of bound parts)
                "Change materials",
                "Align the handles",
                "Bend an edge",             # November 2026: a vertical edge bent round by kerfs in the side
                "Change the drawer heights",    # November 2026: a drawer's front height on "This part"
                "Apply hole template",      # a hole template given to one or every cabinet
                "Use own connector",        # the workshop's connector made the connector of one or every cabinet
                "Split the back",           # November 2026: a back split as the packing suggests
                "Drill the holes", "Remove the holes from the 3D model")      # every cabinet's 3D holes       # every handle of a cabinet at the top, in the centre, at the bottom     # the material management: materials and thicknesses of every cabinet


def history_names() -> tuple[str, ...]:
    """Every transaction Freeniture opens: cabinets, kitchens, the room, solid-wood pieces and TechDraw pages."""
    from . import bound, canvas, face_box, kitchen, own_templates, room, techdraw
    from .solid import pieces
    return tuple(dict.fromkeys(TRANSACTIONS + exploded.TRANSACTIONS + kitchen.TRANSACTIONS + room.TRANSACTIONS
                               + pieces.TRANSACTIONS
                               + techdraw.TRANSACTIONS + bound.TRANSACTIONS
                               + face_box.TRANSACTIONS + own_templates.TRANSACTIONS     # stage BP5
                               + canvas.TRANSACTIONS))


def _is_ours(label: str) -> bool:
    """Transaction names are translated, so a document saved in another language still counts."""
    return any(label in {key, *(load_catalog(code).get(key, key) for code in LANGUAGES)} for key in history_names())
MAX_LABEL = 80
PARAMETERS_BY_PROP = {prop: kind for prop, kind in PARAMETERS.values()}


def _root(doc: Any, name: str) -> Any:
    root = doc.getObject(name)
    if root is None or not root.isDerivedFrom("App::Part") or getattr(root, "FurnitureKind", "") != "cabinet":
        raise RuntimeError(tr("Cabinet not found; the document may have been closed."))
    return root


def _native(params: Any) -> dict[str, Any]:
    values = {}
    for prop, kind in PARAMETERS.values():
        if prop in params.PropertiesList:
            value = getattr(params, prop)
            values[prop] = value.Value if kind == "length" else value
    return values


def _spec(root: Any) -> Cabinet:
    """Older models lack newer properties; from_native fills their v0.2 defaults."""
    return from_native(_native(root.Parameters))


def _ensure_properties(root: Any) -> None:
    params = root.Parameters
    for prop, kind in PARAMETERS.values():
        if prop not in params.PropertiesList:
            params.addProperty(PROPERTY_TYPES[kind], prop, "Cabinet", PROPERTY_DOCS.get(prop, ""))
        if kind not in NUMERIC_KINDS:
            # November 2026: no board's expression reads a text or a switch (only the numbers, MIRRORED): changing
            # one (a material, the exceptions) must not mark every board and its drilled cut to be made again. The
            # boards that do change get their own expressions written (``_synchronize``); Undo keeps it.
            _output(params, prop)
    for prop in DERIVED_PARAMETERS:
        if prop not in params.PropertiesList:
            params.addProperty("App::PropertyLength", prop, "Cabinet (hesaplanan)")
            params.setEditorMode(prop, 1)
    for prop in MIRRORED:
        if prop not in root.PropertiesList:
            root.addProperty(PROPERTY_TYPES[PARAMETERS_BY_PROP[prop]], prop, "Cabinet")
        if root.ExpressionEngine and any(path == prop for path, _ in root.ExpressionEngine):
            continue
        root.setExpression(prop, f"{params.Name}.{prop}")
        root.setEditorMode(prop, 1)


def _set_parameters(root: Any, spec: Cabinet) -> None:
    """The cabinet's values on its Parameters object. November 2026: only those that change are written: writing a
    value marks the object changed, and every board bound to it (and its drilled cut) is made again."""
    params = root.Parameters
    for prop, value in spec.native_values().items():
        if not _same(getattr(params, prop, None), value):
            setattr(params, prop, value)


def _same(current: Any, value: Any) -> bool:
    """A property's value is already ``value`` (a length's mm, a list as a tuple, a float within 1e-9)."""
    current = getattr(current, "Value", current)
    if isinstance(current, (list, tuple)) or isinstance(value, (list, tuple)):
        return isinstance(current, (list, tuple)) and isinstance(value, (list, tuple)) and \
            len(current) == len(value) and all(_same(a, b) for a, b in zip(current, value))
    if isinstance(current, bool) or isinstance(value, bool):
        return current is value or (isinstance(current, bool) and isinstance(value, bool) and current == value)
    if isinstance(current, (int, float)) and isinstance(value, (int, float)):
        return abs(float(current) - float(value)) <= 1e-9
    return current == value


def _set_expression(obj: Any, path: str, expression: str) -> None:
    """November 2026: an expression is set only when it changes (setting it again marks the board changed)."""
    for bound, text in obj.ExpressionEngine or ():
        if bound == path:
            if text == expression:
                return
            break
    obj.setExpression(path, expression)


def _output(obj: Any, prop: str) -> None:
    """A property whose change does not mark its object changed (its value is information, not geometry)."""
    if "Output" not in obj.getPropertyStatus(prop):
        obj.setPropertyStatus(prop, "Output")


def _set_if_changed(obj: Any, prop: str, value: Any) -> None:
    if getattr(obj, prop) != value:
        setattr(obj, prop, value)


def _bind(root: Any, expression: str) -> str:
    return re.sub(r"\b(" + "|".join(EXPRESSION_NAMES) + r")\b",
                  lambda m: f"{root.Parameters.Name}.{m.group(0)}", expression)


def _apply_placement(root: Any, placement: dict[str, Any] | None) -> None:
    if placement is None:
        return
    import FreeCAD
    values = [placement.get(key, 0) for key in ("x", "y", "z", "rotation")]
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in values):
        raise ValueError(tr("The cabinet position must be finite mm/degree values."))
    if any(abs(v) > 100000 for v in values[:3]):
        raise ValueError(tr("The cabinet position must be within ±100 m."))
    x, y, z, rotation = values
    root.Placement = FreeCAD.Placement(FreeCAD.Vector(x, y, z), FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), rotation))


def _apply_label(root: Any, label: str | None) -> None:
    if label is None:
        return
    if not isinstance(label, str) or not label.strip() or len(label.strip()) > MAX_LABEL:
        raise ValueError(tr("A cabinet name must have 1–{maximum} characters.", maximum=MAX_LABEL))
    root.Label = label.strip()


def _new_panel(doc: Any, part: Any) -> Any:
    """A native parametric board: Part::Box with furniture metadata (no add-on required)."""
    import FreeCAD
    panel = doc.addObject("Part::Box", part.name)
    for prop, value in zip(("Length", "Width", "Height"), part.size):
        setattr(panel, prop, FreeCAD.Units.Quantity(f"{value} mm"))
    for prop in ("FurnitureRole", "PanelMaterial", "ThicknessAxis"):
        panel.addProperty("App::PropertyString", prop, "Furniture")
    panel.FurnitureRole = part.role
    if panel.ViewObject is not None:
        panel.ViewObject.ShapeColor = GROUP_COLORS.get(part.group, DEFAULT_COLOR)[:3]
    return panel


def _synchronize(doc: Any, root: Any, spec: Cabinet) -> None:
    # Do not remove unrelated children or silently repair externally modified topology.
    existing = {}
    for child in root.Group:
        if getattr(child, "FurnitureOwner", "") != root.Name:
            raise RuntimeError(tr("The cabinet group contains a part that does not belong to the application; "
                                  "stopped."))
    fronts_visible = _fronts_shown(root)
    holes.remove_strays(doc, root)      # November 2026: copies left outside the group (after Undo) go first
    fittings.remove(doc, root)
    # November 2026: the cuts the spec makes again exactly as they are stay (``holes.kept_roles``): with the holes
    # modelled, a change rebuilds only the boards it changes.
    keep = holes.kept_roles(root, spec)
    holes.remove_holes(doc, root, keep)
    for child in root.Group:
        if holes.is_hole_object(child):     # a kept cut and its tool (``keep``) are not boards
            continue
        if child.FurnitureRole in existing:
            raise RuntimeError(tr("Cabinet part roles are duplicated."))
        existing[child.FurnitureRole] = child
    parts = spec.parts()
    desired = {part.role for part in parts}
    # Every owned child was generated from a role; roles no longer generated are removed.
    for role, child in existing.items():
        if role not in desired:
            doc.removeObject(child.Name)
    for part in parts:
        child = existing.get(part.role)
        if child is None:
            child = _new_panel(doc, part)
            child.Label = part.display_name
            child.addProperty("App::PropertyString", "FurnitureOwner", "Furniture")
            child.FurnitureOwner = root.Name
            root.addObject(child)
        elif marks.plain(child.Label) != part.display_name:      # renamed on "This part" (the ✎ mark follows)
            child.Label = part.display_name
        if "FurnitureGroup" not in child.PropertiesList:
            child.addProperty("App::PropertyString", "FurnitureGroup", "Furniture")
        # November 2026: only what changes is written (a board marked changed is made again, its drilled cut too);
        # its group, material and thickness axis are information, not geometry.
        for prop in ("FurnitureGroup", "PanelMaterial", "ThicknessAxis"):
            _output(child, prop)
        _set_if_changed(child, "FurnitureGroup", part.group)
        _set_if_changed(child, "PanelMaterial", part.material)
        _set_if_changed(child, "ThicknessAxis", part.thickness_axis)
        for prop, expr in zip(("Length", "Width", "Height"), part.size_expressions):
            _set_expression(child, prop, _bind(root, expr))
        for axis, expr in zip(("x", "y", "z"), part.position_expressions):
            _set_expression(child, f"Placement.Base.{axis}", _bind(root, expr))
    doc.recompute()
    holes.apply_holes(doc, root, spec, keep)
    fittings.apply(doc, root, spec, fronts_visible)
    # Stage O2: parts made differently from the rule end in " ✎" in the tree (in this transaction: Undo takes it).
    from mobilya.services.overrides import marked_roles
    marks.mark_labels(root, marked_roles(spec, root.Placement.Base.z))
    doc.recompute()                       # the drilled cuts have their faces before the edges are coloured
    edge_colors.paint(root, spec)


def _fronts_shown(root: Any) -> bool:
    fronts = [c for c in holes.shown_objects(root)
              if getattr(c, "FurnitureGroup", "") in FRONT_GROUPS and c.ViewObject is not None]
    return all(c.ViewObject.Visibility for c in fronts) if fronts else True


def _verify(doc: Any, root: Any, spec: Cabinet, fresh_holes: bool = True, tolerate_edits: bool = False) -> None:
    """Every part as the spec makes it. ``tolerate_edits`` (reading the model): a part moved or resized natively in
    FreeCAD is reported by ``marks.native_edits`` instead (stage O2); missing or extra parts still fail."""
    doc.recompute()
    children = holes.panels(root)
    parts = spec.parts()
    if set(children) != {part.role for part in parts}:
        raise RuntimeError(tr("The cabinet parts do not match its parameters. Change the number of "
                              "shelves/doors/drawers from the Freeniture panel."))
    for part in parts:
        child = children[part.role]
        validate_shape(child)
        actual_size = [child.Length.Value, child.Width.Value, child.Height.Value]
        actual_pos = [child.Placement.Base.x, child.Placement.Base.y, child.Placement.Base.z]
        for actual, expected in zip(actual_size + actual_pos, list(part.size) + list(part.position)):
            if not tolerate_edits and not math.isclose(actual, expected, rel_tol=0, abs_tol=1e-6):
                LOG.error("Mismatch %s actual_size=%s expected_size=%s actual_pos=%s expected_pos=%s expressions=%s",
                          child.Name, actual_size, part.size, actual_pos, part.position, child.ExpressionEngine)
                raise RuntimeError(tr("Cabinet size/position error: {part}", part=child.Label))
    holes.verify_holes(doc, root, fresh_holes)
    fittings.verify(root, spec, fresh_holes)


def create_cabinet(document_name: str, spec: dict[str, Any], label: str | None = None,
                   placement: dict[str, Any] | None = None) -> dict[str, str]:
    cabinet = Cabinet(**spec)
    doc = document(document_name)
    numbering.freeze(doc)   # E+: older files keep their numbers before a new one is given
    with transaction(doc, "Create cabinet"):
        root = _create(doc, cabinet, label, placement)
    _fit(doc)
    return {"document": doc.Name, "name": root.Name}


def _create(doc: Any, cabinet: Cabinet, label: str | None, placement: dict[str, Any] | None,
            worktops_too: bool = True) -> Any:
    """A new cabinet inside the caller's transaction (stage K builds a whole kitchen in one)."""
    root = doc.addObject("App::Part", "Cabinet")
    root.Label = tr("Cabinet")
    # Keep dependencies outside the group: App::Part itself depends on its children.
    params = doc.addObject("App::FeaturePython", "CabinetParameters")
    params.addProperty("App::PropertyString", "FurnitureKind", "Furniture")
    params.FurnitureKind = "cabinet_parameters"
    root.addProperty("App::PropertyLink", "Parameters", "Cabinet")
    root.Parameters = params
    root.addProperty("App::PropertyString", "FurnitureKind", "Cabinet")
    root.FurnitureKind = "cabinet"
    numbering.give(doc, root)   # E+: a number that is never reused, also for whole kitchens
    _ensure_properties(root)
    _apply_label(root, label)
    params.Label = tr("{cabinet} · Parameters", cabinet=root.Label)
    _apply_placement(root, placement)
    _set_parameters(root, cabinet)
    _synchronize(doc, root, cabinet)
    _verify(doc, root, cabinet)
    if worktops_too:
        _sync_worktops(doc)
    return root


def resize_cabinet(document_name: str, name: str, spec: dict[str, Any], label: str | None = None,
                   placement: dict[str, Any] | None = None) -> dict[str, str]:
    cabinet = Cabinet(**spec)
    doc = document(document_name)
    root = _root(doc, name)
    numbering.freeze(doc)
    with transaction(doc, "Resize cabinet"):
        _resize(doc, root, cabinet, label, placement)
    return {"document": doc.Name, "name": root.Name}


def _resize(doc: Any, root: Any, cabinet: Cabinet, label: str | None, placement: dict[str, Any] | None,
            worktops_too: bool = True) -> None:
    """Change a cabinet inside the caller's transaction."""
    _ensure_properties(root)
    _apply_label(root, label)
    _apply_placement(root, placement)
    _set_parameters(root, cabinet)
    _synchronize(doc, root, cabinet)
    _verify(doc, root, cabinet)
    if worktops_too:
        _sync_worktops(doc)


def change_parts(document_name: str, name: str, changes: list, title: str = "Change part") -> dict[str, Any]:
    """Stage O1: set or reset exceptions of one cabinet's parts — ``[(role, key, value), ...]``, value None = back to
    the rule — checked together by ``services.overrides.change`` and built as one transaction (one Undo step).

    Holes, fittings and worktops follow in the same step; a refused change raises ValueError with the reason."""
    if title not in PART_TRANSACTIONS:
        raise ValueError(tr("Unknown panel operation."))
    from mobilya.services.overrides import change
    doc = document(document_name)
    root = _root(doc, name)
    spec = _spec(root)
    wanted = change(spec, [tuple(item) for item in changes], root.Placement.Base.z)
    if wanted == spec:
        return {"document": doc.Name, "name": root.Name, "changed": False}
    numbering.freeze(doc)
    with transaction(doc, title):
        _resize(doc, root, wanted, None, None)
    return {"document": doc.Name, "name": root.Name, "changed": True}


def open_shape_sketch(document_name: str, name: str, role: str, edit: bool = True) -> dict[str, Any]:
    """November 2026: a board's shape drawn in FreeCAD's Sketcher (``shape_sketch``): the sketch on its face, opened."""
    from . import shape_sketch
    doc = document(document_name)
    root = _root(doc, name)
    label = shape_sketch.open_sketch(doc, root, _spec(root), role, edit)
    return {"document": doc.Name, "name": root.Name, "role": role, "sketch": label}


def take_shape_sketch(document_name: str, name: str, role: str) -> dict[str, Any]:
    """November 2026: the board's sketch read back as its shape (one Undo step), then the sketch removed."""
    from . import shape_sketch
    doc = document(document_name)
    root = _root(doc, name)
    text = shape_sketch.read_sketch(doc, root, _spec(root), role)
    result = change_parts(document_name, name, [(role, "shape", text)], "Part shape")
    shape_sketch.remove_sketch(doc, root, role)
    return {**result, "role": role, "shape": text}


def rebuild_cabinet(document_name: str, name: str) -> dict[str, Any]:
    """Stage O2: build a cabinet again exactly by its settings (rules and part exceptions), one Undo step: parts
    moved, resized or given another material in FreeCAD itself go back to what the settings make."""
    doc = document(document_name)
    root = _root(doc, name)
    spec = _spec(root)
    numbering.freeze(doc)
    with transaction(doc, "Rebuild cabinet by its rules"):
        import FreeCAD
        for child in holes.panels(root).values():        # a board turned in FreeCAD (the rotation has no expression)
            if abs(child.Placement.Rotation.Angle) > 1e-9:
                child.Placement = FreeCAD.Placement(child.Placement.Base, FreeCAD.Rotation())
        _resize(doc, root, spec, None, None)
    return {"document": doc.Name, "name": root.Name}


def show_marks(document_name: str, on: bool = True) -> int:
    """Stage O2, view only (no transaction): outline the parts made differently from the rule in 3D, or take the
    outlines away; returns how many objects carry one."""
    if not isinstance(on, bool):
        raise ValueError(tr("Visibility must be true or false."))
    from mobilya.services.overrides import marked_roles
    doc = document(document_name)
    count = 0
    for root in cabinet_roots(doc):
        try:
            roles = marked_roles(_spec(root), root.Placement.Base.z)
        except ValueError:
            roles = set()
        count += marks.outline(root, roles, on)
    return count


def paint_edge_bands(document_name: str | None, bands: list, materials: list | None = None) -> int:
    """View only (no transaction): the band colours of the library on the banded edges of every cabinet and the
    material library's colours on its boards (``materials``); with no document, only the colours are kept for the next
    cabinet built. Returns how many boards show a band."""
    edge_colors.set_bands(bands)
    if materials is not None:
        edge_colors.set_materials(materials)
    if not document_name:
        return 0
    doc = document(document_name)
    count = 0
    for root in cabinet_roots(doc):
        try:
            count += edge_colors.paint(root, _spec(root))
        except ValueError:
            continue
    return count


def _sync_worktops(doc: Any) -> None:
    """The worktops follow the base run in the same transaction (one Undo step)."""
    worktops.sync(doc)
    worktops.verify(doc)


def delete_cabinet(document_name: str, name: str) -> str:
    doc = document(document_name)
    root = _root(doc, name)
    params = root.Parameters
    numbering.freeze(doc)   # E+: the deleted cabinet's number is never given again
    with transaction(doc, "Delete cabinet"):
        for child in list(root.Group):
            if getattr(child, "FurnitureOwner", "") != root.Name:
                raise RuntimeError(tr("The cabinet group contains a part that does not belong to the application; "
                                      "nothing was deleted."))
        fittings.remove(doc, root)
        holes.remove_holes(doc, root)
        children = [child.Name for child in root.Group]
        origin = root.Origin.Name if getattr(root, "Origin", None) else None
        root.Group = []
        for child in children:
            doc.removeObject(child)
        doc.removeObject(root.Name)
        if origin and doc.getObject(origin):
            # App::Origin owns its axes/planes and removes them with itself.
            doc.removeObject(origin)
        if params is not None and doc.getObject(params.Name):
            doc.removeObject(params.Name)
        _sync_worktops(doc)
    return name


# Part families whose numbering changed: a model with the same number of parts under other names is an older file.
RENUMBERED_FAMILIES = (re.compile(r"shelf_.*"), re.compile(r"door_.*"), re.compile(r"drawer_.*"))


def _outdated(root: Any, spec: Cabinet) -> bool:
    """The cabinet still has the parts of an older version (see upgrade_cabinets)."""
    roles = holes.panels(root)
    if spec.top_rails and "top" in roles:
        return True
    # Before every bay counted its own shelves, doors and drawers, a cabinet with partitions numbered them across
    # the bays (shelf_05, door_3, drawer_4_face), and the doors over an appliance niche came right after the doors
    # above it. Same parts, other names: the parts take their new roles. A part deleted by hand in FreeCAD (fewer
    # parts) is not "repaired" here; inspect_project reports it.
    wanted = [part.role for part in spec.parts()]
    for family in RENUMBERED_FAMILIES:
        have = {role for role in roles if family.fullmatch(role)}
        want = {role for role in wanted if family.fullmatch(role)}
        if have != want and len(have) == len(want):
            return True
    return False


def upgrade_cabinets(doc: Any) -> bool:
    """Brings the cabinets of an older file up to date, once each, as one Undo step (holes and fittings follow).

    - Files made before the top rails: a cabinet under a sink or hob still has its full top; the front and back
      rails replace it.
    - Files made before the shelves, doors and drawers of a bay had their own numbers (``shelf_b2_01``,
      ``door_b2_1``, ``drawer_b2_1_face``) or before the doors over an appliance niche kept theirs (``door_3``):
      the parts take their new roles (same boards, same places).

    A cabinet that cannot be rebuilt stays as it is; inspect_project reports it."""
    changed = False
    for root in cabinet_roots(doc):
        try:
            spec = _spec(root)
        except ValueError:
            continue                    # reported by inspect_project
        if not _outdated(root, spec):
            continue
        try:
            with transaction(doc, "Update cabinet"):
                _synchronize(doc, root, spec)
                _verify(doc, root, spec)
        except (RuntimeError, ValueError):
            LOG.exception("Cabinet %s could not be brought up to date", root.Name)
            continue
        changed = True
    return changed


def _fit(doc: Any) -> None:
    import FreeCAD
    FreeCAD.setActiveDocument(doc.Name)
    if not FreeCAD.GuiUp:       # FreeCADCmd (batch jobs): there is no view to turn
        return
    import FreeCADGui
    gui_doc = FreeCADGui.getDocument(doc.Name)
    view = gui_doc.activeView() if gui_doc else None
    if view is not None and hasattr(view, "viewIsometric"):
        view.viewIsometric()
        view.fitAll()


def _placement(root: Any) -> dict[str, float]:
    base = root.Placement.Base
    axis, angle = root.Placement.Rotation.Axis, math.degrees(root.Placement.Rotation.Angle)
    if axis.z < 0:
        angle = -angle
    return {"x": base.x, "y": base.y, "z": base.z, "rotation": round(angle % 360, 9)}


def inspect_cabinet(document_name: str, name: str, number: int | None = None) -> dict[str, Any]:
    doc = document(document_name)
    root = _root(doc, name)
    spec = _spec(root)
    _verify(doc, root, spec, fresh_holes=False, tolerate_edits=True)
    parts = []
    shown = {getattr(obj, "FurnitureRole", "").split("::")[0]: obj for obj in holes.shown_objects(root)}
    fronts_visible = True
    for role, child in holes.panels(root).items():
        box = child.Shape.BoundBox
        group = getattr(child, "FurnitureGroup", "")
        visible_object = shown.get(role, child)
        if group in FRONT_GROUPS and visible_object.ViewObject is not None and not visible_object.ViewObject.Visibility:
            fronts_visible = False
        parts.append({
            "name": child.Name, "label": child.Label, "role": child.FurnitureRole,
            "size_mm": [child.Length.Value, child.Width.Value, child.Height.Value],
            "position_mm": [child.Placement.Base.x, child.Placement.Base.y, child.Placement.Base.z],
            "bounds_mm": [box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax],
            "valid": bool(is_valid(child.Shape)), "solid_count": len(child.Shape.Solids),
            "material": child.PanelMaterial, "thickness_axis": child.ThicknessAxis,
            "parent": child.FurnitureOwner, "type": child.TypeId, "group": group,
        })
    # The envelope: every panel plus what the cabinet stands on (handles stand out and are not counted).
    bounds = [p["bounds_mm"] for p in parts]
    if not bounds:      # stage K: an appliance slot without a front panel has no panels at all
        low, high = spec.extent()
        bounds.append([*low, *high])
    for obj in fittings.objects(root).values():
        if obj.FurnitureGroup == "base":
            box = obj.Shape.BoundBox
            bounds.append([box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax])
    mins = [min(b[i] for b in bounds) for i in range(3)]
    maxs = [max(b[i + 3] for b in bounds) for i in range(3)]
    return {"document": doc.Name, "name": root.Name, "label": root.Label,
            "parameters": asdict(spec), "placement": _placement(root),
            "parts": parts, "part_count": len(parts), "fronts_visible": fronts_visible,
            "holes": holes.status(root, spec), "fittings": fittings.status(root, spec),
            "bbox_mm": [b-a for a, b in zip(mins, maxs)],
            # E+: the unit number of the IDs (ProductionNumber; an older file's until it is frozen)
            "number": number if number is not None else numbering.numbers(doc, "D").get(root.Name, 0),
            "worktop_numbers": worktops.remembered(root),     # the persistent WT numbers (domain.layout)
            "explode": exploded.stored(root),                 # the exploded view's settings ("" = automatic)
            "native_edits": marks.native_edits(root, spec)}   # O2: parts changed in FreeCAD itself


def cabinet_roots(doc: Any) -> list[Any]:
    return [obj for obj in doc.Objects
            if obj.isDerivedFrom("App::Part") and getattr(obj, "FurnitureKind", "") == "cabinet"]


def inspect_project(document_name: str) -> dict[str, Any]:
    """Every cabinet of the document; one inconsistent cabinet does not hide the others."""
    doc = document(document_name)
    cabinets, errors = [], []
    numbers = numbering.numbers(doc, "D")
    for root in cabinet_roots(doc):
        try:
            cabinets.append(inspect_cabinet(doc.Name, root.Name, numbers.get(root.Name, 0)))
        except (RuntimeError, ValueError) as exc:
            LOG.exception("Cabinet %s could not be inspected", root.Name)
            errors.append({"name": root.Name, "label": root.Label, "error": str(exc)})
    try:
        boards, stale = worktops.inspect(doc)
    except (RuntimeError, ValueError) as exc:
        LOG.exception("Worktops could not be inspected")
        boards, stale = [], True
        errors.append({"name": "Worktops", "label": tr("Worktops"), "error": str(exc)})
    meta = getattr(doc, "Meta", None) or {}
    from . import bound
    try:
        bound_parts = bound.inspect(doc)          # stage BP1 (an empty list without bound parts)
    except (RuntimeError, ValueError) as exc:
        LOG.exception("Bound parts could not be inspected")
        bound_parts = []
        errors.append({"name": "BoundParts", "label": tr("Bound parts"), "error": str(exc)})
    project = {"document": doc.Name, "label": doc.Label, "file": doc.FileName or "",
               "cabinets": cabinets, "errors": errors, "worktops": boards, "worktops_stale": stale,
               "bound": bound_parts,
               "code": str(meta.get("MobilyaProjectCode", "")),   # stage E1, see project.PROJECT_CODE_KEY
               # production rules: the project's own set (services.production_rules.PROJECT_KEY), "" = none
               "production_rules": str(meta.get("MobilyaProductionRules", "")),
               "defaults": str(meta.get("MobilyaProjectDefaults", "")),   # services.defaults.PROJECT_META
               "sheets": str(meta.get("MobilyaDrawingSheets", "")),       # services.sheets.META_KEY (November 2026)
               "assembly_notes": str(meta.get("MobilyaAssemblyNotes", "")),   # services.assembly_notes.META_KEY
               "next_numbers": numbering.next_numbers(doc)}        # E+: what the next cabinet/piece gets
    from . import canvas, face_box
    gone = canvas.replaced(doc)                   # hidden sources of a canvas copy: the copy is what is made
    if gone:
        project["replaced"] = [{"name": m["name"], "label": m.get("label", m["name"]), "by": gone[m["name"]],
                                "kind": kind, "model": m}
                               for kind, key in (("cabinet", "cabinets"), ("bound", "bound"))
                               for m in project[key] if m.get("name") in gone]
        project["cabinets"] = [m for m in project["cabinets"] if m.get("name") not in gone]
        project["bound"] = [m for m in project["bound"] if m.get("name") not in gone]
    boxes = face_box.inspect(doc)                 # stage BP5: boxes of faces (only documents that have some)
    if boxes:
        project["face_boxes"] = boxes
    canvases = canvas.inspect(doc)                # the furniture canvas (only documents that have one)
    if canvases:
        project["canvases"] = canvases
    from mobilya.services.bound_joints import attach, has_joints, plan_project
    if has_joints(project):
        # Stage BP3: the joints of the bound parts, planned as every output reads them (holes in the cabinets too),
        # with the room and the solid-wood pieces as the bound parts see them.
        try:
            attach(project, plan_project(bound.project_of(doc)))
        except (RuntimeError, ValueError, KeyError, TypeError) as exc:
            LOG.exception("The joints of the bound parts could not be planned")
            errors.append({"name": "BoundJoints", "label": tr("Bound parts"), "error": str(exc)})
    if canvases:
        from mobilya.services.canvas import attach_fronts
        try:                                      # the canvas's doors and drawers: hinges, runners, handles
            attach_fronts(project)
        except (ValueError, KeyError, TypeError) as exc:
            LOG.exception("The fronts of the canvases could not be planned")
            errors.append({"name": "CanvasFronts", "label": tr("Canvas"), "error": str(exc)})
    return project


def list_cabinets() -> list[dict[str, str]]:
    import FreeCAD
    return [{"document": doc.Name, "name": obj.Name, "label": f"{doc.Label} / {obj.Label}"}
            for doc in FreeCAD.listDocuments().values() for obj in cabinet_roots(doc)]


def set_fronts_visible(document_name: str, visible: bool) -> int:
    """View-only toggle (no model change, no transaction) to look inside cabinets."""
    if not isinstance(visible, bool):
        raise ValueError(tr("Visibility must be true or false."))
    doc = document(document_name)
    count = 0
    for root in cabinet_roots(doc):
        # Toggle what is shown (a drilled cut hides its panel), never both.
        for child in holes.shown_objects(root):
            if getattr(child, "FurnitureGroup", "") in FRONT_GROUPS and child.ViewObject is not None:
                child.ViewObject.Visibility = visible
                count += 1
        # Handles and profiles on the fronts go with them (not counted: the count is of fronts).
        for child in fittings.objects(root).values():
            if child.FurnitureGroup in FRONT_GROUPS and child.ViewObject is not None:
                child.ViewObject.Visibility = visible
    return count


def _check_history_label(labels: list[str]) -> None:
    if not labels:
        raise RuntimeError(tr("There is nothing to undo/redo."))
    if not _is_ours(labels[0]):
        raise RuntimeError(tr("The last operation does not belong to the application ('{name}'); undo it in "
                              "FreeCAD.", name=labels[0]))


def undo(document_name: str) -> str:
    doc = document(document_name)
    _check_history_label(list(doc.UndoNames))
    label = doc.UndoNames[0]
    doc.undo()
    _retouch(doc)
    return label


def redo(document_name: str) -> str:
    doc = document(document_name)
    _check_history_label(list(doc.RedoNames))
    label = doc.RedoNames[0]
    doc.redo()
    _retouch(doc)
    return label


def history(document_name: str) -> dict[str, Any]:
    doc = document(document_name)
    undo_names, redo_names = list(doc.UndoNames), list(doc.RedoNames)
    return {"can_undo": bool(undo_names) and _is_ours(undo_names[0]),
            "can_redo": bool(redo_names) and _is_ours(redo_names[0]),
            "undo": undo_names[:1], "redo": redo_names[:1]}


def _retouch(doc: Any) -> None:
    for obj in doc.Objects:
        obj.touch()
    doc.recompute()
