"""Doors and drawers opened and closed in the 3D view (October 2026): visual only.

Each moving object (the door's slab or frame parts, the drawer's front and box, the handles and the glass hosted on
them, their drilled copies) gets a ``SoTransform`` at the head of its view's scene graph, in the cabinet's frame
(``services.opening``). Nothing of the document changes: no property, no placement, no Undo step; a save stores none
of it, and the technical drawing, the lists and the machine files are made from the model, so they show everything
closed. The command opens or closes the selected doors and drawers, or, with none selected, all of them; a cabinet
rebuilt (a form change) is opened again by its new sizes; a closed document forgets its open fronts.
"""
from typing import Any

from mobilya.services.opening import Motion, motion_of, motions

# (document, cabinet) -> {motion key: [(object name, node)]}
_state: dict[str, Any] = {"open": {}, "observer": None, "pending": False}


def _roots(doc: Any) -> list[Any]:
    from mobilya.cad.cabinets import cabinet_roots
    return cabinet_roots(doc)


def _motions(root: Any) -> list[Motion]:
    from mobilya.cad.cabinets import _spec
    try:
        return motions(_spec(root))
    except Exception:  # noqa: BLE001 - a cabinet whose parameters no longer make a cabinet: it stays closed
        return []


def _role(obj: Any) -> str:
    """The part an object shows: a drilled copy's part, a fitting's host."""
    if "FittingHost" in getattr(obj, "PropertiesList", ()):
        return obj.FittingHost
    return getattr(obj, "FurnitureRole", "").split("::")[0]


def _node(motion: Motion) -> Any:
    import math
    from pivy import coin
    node = coin.SoTransform()
    if motion.angle:
        node.rotation.setValue(coin.SbVec3f(*motion.axis), math.radians(motion.angle))
        node.center.setValue(*motion.center)
    node.translation.setValue(*motion.shift)
    return node


def is_open(doc: Any, root: Any, key: str) -> bool:
    return key in _state["open"].get((doc.Name, root.Name), {})


def open_count(doc: Any) -> int:
    return sum(len(keys) for (name, _), keys in _state["open"].items() if name == doc.Name)


def _open(doc: Any, root: Any, motion: Motion) -> None:
    opened = _state["open"].setdefault((doc.Name, root.Name), {})
    if motion.key in opened:
        return
    placed = []
    for obj in root.Group:
        view = getattr(obj, "ViewObject", None)
        if view is None or _role(obj) not in motion.roles:
            continue
        node = _node(motion)
        view.RootNode.insertChild(node, 0)        # first: in the cabinet's frame, before the object's placement
        placed.append((obj.Name, node))
    opened[motion.key] = placed


def _close(doc: Any, root_name: str, key: str) -> None:
    opened = _state["open"].get((doc.Name, root_name), {})
    for name, node in opened.pop(key, []):
        obj = doc.getObject(name)
        view = getattr(obj, "ViewObject", None) if obj is not None else None
        if view is None:
            continue
        index = view.RootNode.findChild(node)
        if index >= 0:
            view.RootNode.removeChild(index)
    if not opened:
        _state["open"].pop((doc.Name, root_name), None)


def close_all(doc: Any) -> None:
    for name, root_name in [k for k in _state["open"] if k[0] == doc.Name]:
        for key in list(_state["open"].get((name, root_name), {})):
            _close(doc, root_name, key)


def _selected(doc: Any) -> list[tuple[Any, Motion]]:
    """The doors and drawers a selected part belongs to (each once)."""
    import FreeCADGui
    from mobilya.ui.xray import _leaf
    found, seen = [], set()
    for selection in FreeCADGui.Selection.getSelectionEx(doc.Name, 0):
        for sub in selection.SubElementNames or ("",):
            obj = _leaf(selection.Object, sub) if sub else selection.Object
            root = obj.getParentGeoFeatureGroup() if hasattr(obj, "getParentGeoFeatureGroup") else None
            if root is None or getattr(root, "FurnitureKind", "") != "cabinet":
                continue
            motion = motion_of(_motions(root), _role(obj))
            if motion is not None and (root.Name, motion.key) not in seen:
                seen.add((root.Name, motion.key))
                found.append((root, motion))
    return found


def toggle() -> str:
    """The command: the selected doors and drawers open (or close, when all of them are open); with none selected,
    every one of the active document opens, or closes when some are open. Returns "opened", "closed" or ""."""
    import FreeCAD
    doc = FreeCAD.ActiveDocument
    if doc is None:
        return ""
    _install()
    chosen = _selected(doc)
    if chosen:
        if all(is_open(doc, root, motion.key) for root, motion in chosen):
            for root, motion in chosen:
                _close(doc, root.Name, motion.key)
            return "closed"
        for root, motion in chosen:
            _open(doc, root, motion)
        return "opened"
    if open_count(doc):
        close_all(doc)
        return "closed"
    every = [(root, motion) for root in _roots(doc) for motion in _motions(root)]
    for root, motion in every:
        _open(doc, root, motion)
    return "opened" if every else ""


def _reopen(doc: Any) -> None:
    """After a rebuild: the same doors and drawers open again by the cabinets' sizes now."""
    _state["pending"] = False
    keys = {k: list(v) for k, v in _state["open"].items() if k[0] == doc.Name}
    close_all(doc)
    for (_, root_name), opened in keys.items():
        root = doc.getObject(root_name)
        if root is None:
            continue
        found = {motion.key: motion for motion in _motions(root)}
        for key in opened:
            if key in found:
                _open(doc, root, found[key])


class _DocumentObserver:
    def slotRecomputedDocument(self, doc):  # noqa: N802 - FreeCAD API
        if open_count(doc) and not _state["pending"]:
            from mobilya.ui.qt import QTimer
            _state["pending"] = True
            QTimer.singleShot(0, lambda: _reopen(doc))

    def slotDeletedDocument(self, doc):  # noqa: N802
        for key in [k for k in _state["open"] if k[0] == doc.Name]:
            del _state["open"][key]


def _install() -> None:
    if _state["observer"] is None:
        import FreeCAD
        _state["observer"] = _DocumentObserver()
        FreeCAD.addDocumentObserver(_state["observer"])


__all__ = ["close_all", "is_open", "open_count", "toggle"]
