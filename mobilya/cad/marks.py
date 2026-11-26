"""Parts made differently from the rule, recognisable in FreeCAD (stage O2), and native edits of Freeniture parts.

- Tree: the label of a part with an applied part exception ends in " ✎" (set inside the change's own transaction,
  so Undo takes it back; a label the user typed keeps its text, only the mark is added or taken away).
- 3D: a coloured outline (``LineColor``/``LineWidth`` of the view object; the faces keep their material colour).
  View-only, outside any transaction, switchable; only outlines Freeniture drew are ever reset.
- ``native_edits``: where a part, its material or a handle differs from what the cabinet's settings make (moved or
  resized boxes whose expressions were cleared, another ``PanelMaterial``, a moved or deleted handle).

Files stay plain FreeCAD files: a label and two view properties, nothing that needs Freeniture.
"""
import logging
from typing import Any

from mobilya.domain.cabinet import Cabinet
from . import fittings, holes

LOG = logging.getLogger("mobilya")
MARK = " ✎"
COLOR = (0.93, 0.47, 0.05)          # outline of a changed part (orange; the faces keep their colour)
WIDTH = 3.0
VIEW_PARAMS = "User parameter:BaseApp/Preferences/View"
HANDLE_KINDS = ("bar", "knob")
TOLERANCE = 0.05


def plain(label: str) -> str:
    """A label without the mark."""
    return label[:-len(MARK)] if label.endswith(MARK) else label


def marked(label: str, on: bool) -> str:
    return plain(label) + MARK if on else plain(label)


def mark_labels(root: Any, roles: set[str]) -> None:
    """Inside the caller's transaction: the tree labels of the cabinet's boards, drilled cuts and handles."""
    for child in root.Group:
        role = getattr(child, "FurnitureRole", "")
        base, _, suffix = role.partition("::")
        on = base in roles and suffix in ("", "drilled", "handle", "glass")
        wanted = marked(child.Label, on)
        if wanted != child.Label:
            child.Label = wanted


# ------------------------------------------------------------------------------------------------ 3D outline
def _default_line() -> tuple[tuple[float, float, float], float]:
    try:
        import FreeCAD
        params = FreeCAD.ParamGet(VIEW_PARAMS)
        packed = params.GetUnsigned("DefaultShapeLineColor", 421075455)
        color = tuple(((packed >> shift) & 0xFF) / 255.0 for shift in (24, 16, 8))
        return color, float(params.GetInt("DefaultShapeLineWidth", 2))
    except Exception:  # noqa: BLE001 - defaults of FreeCAD 1.0
        return (0.098, 0.098, 0.098), 2.0


def _is_mark(view: Any) -> bool:
    color = tuple(view.LineColor)[:3]
    return all(abs(a - b) < 0.01 for a, b in zip(color, COLOR)) and abs(view.LineWidth - WIDTH) < 0.01


def outline(root: Any, roles: set[str], on: bool) -> int:
    """Outline the shown objects (drilled cut or board, and handles) of these roles; returns how many are marked."""
    count = 0
    color, width = _default_line()
    shown = list(holes.shown_objects(root)) + list(fittings.objects(root).values())
    for obj in shown:
        view = getattr(obj, "ViewObject", None)
        if view is None or "LineColor" not in view.PropertiesList:
            continue
        role = getattr(obj, "FurnitureRole", "")
        base, _, suffix = role.partition("::")
        if suffix and suffix not in ("drilled", "handle", "glass"):
            continue
        host = getattr(obj, "FittingHost", "") if suffix in ("handle", "glass") else base
        want = on and (host in roles or base in roles)
        if want:
            count += 1
            if not _is_mark(view):
                view.LineColor, view.LineWidth = COLOR, WIDTH
        elif _is_mark(view):          # only an outline Freeniture drew is taken away
            view.LineColor, view.LineWidth = color, width
    return count


# ------------------------------------------------------------------------------------------------ native edits
def native_edits(root: Any, spec: Cabinet) -> list[dict[str, Any]]:
    """Differences between the native parts and what the cabinet's settings make (see services.part_editor)."""
    from mobilya.domain.fittings import fittings as domain_fittings
    edits: list[dict[str, Any]] = []
    expected = {part.role: part for part in spec.parts()}
    for role, child in holes.panels(root).items():
        part = expected.get(role)
        if part is None:
            continue
        base = child.Placement.Base
        for axis, actual, wanted in zip("xyz", (base.x, base.y, base.z), part.position):
            if abs(actual - wanted) > TOLERANCE:
                edits.append({"role": role, "what": "position", "axis": axis, "value": round(actual, 1),
                              "rule": round(wanted, 1)})
        for axis, prop, wanted in zip("xyz", ("Length", "Width", "Height"), part.size):
            actual = getattr(child, prop).Value
            if abs(actual - wanted) > TOLERANCE:
                edits.append({"role": role, "what": "size", "axis": axis, "value": round(actual, 1),
                              "rule": round(wanted, 1)})
        if abs(child.Placement.Rotation.Angle) > 1e-6:
            edits.append({"role": role, "what": "rotation"})
        material = getattr(child, "PanelMaterial", part.material)
        if material.strip() and material != part.material:
            edits.append({"role": role, "what": "material", "value": material, "rule": part.material})
    found = fittings.objects(root)
    for key, obj in found.items():
        if getattr(obj, "FittingKind", "") not in HANDLE_KINDS:
            continue
        placement = obj.Placement
        for axis, value in zip("xyz", (placement.Base.x, placement.Base.y, placement.Base.z)):
            if abs(value) > TOLERANCE:
                edits.append({"role": key, "what": "position", "axis": axis, "value": round(value, 1), "rule": 0.0})
        if abs(placement.Rotation.Angle) > 1e-6:
            edits.append({"role": key, "what": "rotation"})
    if getattr(root, "FittingSignature", ""):         # the fittings were built: a handle missing was deleted
        for fitting in domain_fittings(spec, root.Placement.Base.z):
            if fitting.kind in HANDLE_KINDS and fitting.key not in found:
                edits.append({"role": fitting.key, "what": "missing"})
    return edits
