from contextlib import contextmanager
from typing import Any, Iterator

from mobilya.i18n import tr


def document(name: str) -> Any:
    import FreeCAD
    doc = FreeCAD.listDocuments().get(name)
    if doc is None:
        raise RuntimeError(tr("FreeCAD document not found; it may have been closed."))
    return doc


_VALID: dict[tuple, bool] = {}


def is_valid(shape: Any) -> bool:
    """``shape.isValid()``, remembered per shape.

    OCC's validity check is the slowest part of reading a project (about 2 ms per drilled panel). A
    recomputed object gets a new shape, so the key changes whenever the geometry does; the bound box
    and solid count guard against a reused identity."""
    if shape.isNull():
        return False
    box = shape.BoundBox
    key = (shape.hashCode(), shape.ShapeType, len(shape.Solids),
           round(box.XMin, 6), round(box.YMin, 6), round(box.ZMin, 6),
           round(box.XMax, 6), round(box.YMax, 6), round(box.ZMax, 6))
    found = _VALID.get(key)
    if found is None:
        if len(_VALID) > 50000:
            _VALID.clear()
        found = _VALID[key] = bool(shape.isValid())
    return found


def fuse_checked(shapes: list) -> Any:
    """One solid of many overlapping tools, checked (November 2026): OCC's general fuse of many touching tools can
    come back broken (a Formniture arch's pocket and its floor on some door sizes left a few mm³ of it, or no
    shape), so the result must be valid and at least as large as its largest tool; otherwise the tools are fused one
    at a time, which holds."""
    if len(shapes) == 1:
        return shapes[0]
    largest = max(shape.Volume for shape in shapes)

    def sound(shape: Any) -> bool:
        return not shape.isNull() and shape.isValid() and shape.Volume >= largest * (1 - 1e-6) - 1e-3

    try:
        shape = shapes[0].multiFuse(shapes[1:])
        if sound(shape):
            return shape
    except Exception:  # noqa: BLE001 - OCC's "Null shape": fused one by one below
        pass
    shape = shapes[0]
    for other in shapes[1:]:
        try:
            joined = shape.fuse(other)
        except Exception:  # noqa: BLE001
            joined = None
        if joined is None or joined.isNull() or not joined.isValid() or                 joined.Volume < max(shape.Volume, other.Volume) * (1 - 1e-6) - 1e-3:
            joined = shape.fuse(other, 1e-5)            # once more with a little fuzz
        shape = joined
    return shape


def managed_panel(doc: Any, name: str) -> Any:
    panel = doc.getObject(name)
    if panel is None or not panel.isDerivedFrom("Part::Box") or not hasattr(panel, "FurnitureRole"):
        raise RuntimeError(tr("The panel made by the application was not found."))
    if getattr(panel, "FurnitureOwner", ""):
        raise RuntimeError(tr("Do not change a cabinet part on its own; use Apply changes."))
    return panel


def validate_shape(obj: Any) -> None:
    if obj.Shape.isNull() or not is_valid(obj.Shape) or len(obj.Shape.Solids) != 1:
        raise RuntimeError(tr("Geometry error: {part}", part=obj.Label))
    if "Invalid" in obj.State or "Error" in obj.State:
        raise RuntimeError(tr("Recompute error: {part}", part=obj.Label))


def _panels(doc: Any) -> list[Any]:
    return [obj for obj in doc.Objects if obj.isDerivedFrom("Part::Box") and hasattr(obj, "FurnitureRole")]


def _broken(doc: Any) -> set[str]:
    """Names of the Freeniture panels that are already invalid (e.g. edited by hand in FreeCAD)."""
    names = set()
    for obj in _panels(doc):
        try:
            validate_shape(obj)
        except RuntimeError:
            names.add(obj.Name)
    return names


@contextmanager
def transaction(doc: Any, label: str) -> Iterator[None]:
    doc.UndoMode = 1
    # A panel that was broken before this change (another cabinet, edited by hand) must not roll back every
    # change in the document: the check after the change covers the panels it may have broken. Each operation
    # also verifies its own cabinet or piece in full.
    before = _broken(doc)
    doc.openTransaction(tr(label))  # shown in FreeCAD's Edit menu
    try:
        # Stage BP1: bound parts follow every change in the same step (their expressions are let go while the
        # change deletes or rebuilds what they reference, then solved and bound again); nothing without them.
        from . import bound
        bound.release(doc)
        yield
        bound.sync(doc)
        if doc.recompute() is False:
            raise RuntimeError(tr("FreeCAD recompute failed."))
        for obj in _panels(doc):
            if obj.Name not in before:
                validate_shape(obj)
        doc.commitTransaction()
    except Exception:
        doc.abortTransaction()
        doc.recompute()
        raise
