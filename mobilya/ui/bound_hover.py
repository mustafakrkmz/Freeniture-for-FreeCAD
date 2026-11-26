"""Following the mouse in the 3D view for the bound part page (November 2026).

While the bound part page is shown, ``track(document, target)`` listens to the mouse moving over the document's 3D
view (a Coin ``SoLocation2Event`` callback) and, at most every ``INTERVAL`` ms, asks the view what is under the
cursor (``getObjectInfo``): ``target(point, owner, role)`` gets the world point and the Freeniture part there (the
``FurnitureOwner``/``FurnitureRole`` of the object, as a click gives them), or ``(None, "", "")`` over empty space.
The page answers with the hover layer of ``bound_view`` (the face, what a click there would do, the board it would
make or change). Nothing is selected, nothing changes in the document. ``track(document, None)`` stops.

FreeCAD GUI only; the panel reaches it through ``MobilyaApp.view_hooks["bound_hover_track"]``.
"""
import logging
from typing import Any, Callable

from mobilya.ui.qt import QTimer

LOG = logging.getLogger("mobilya")
INTERVAL = 60            # ms between two looks under the cursor while the mouse moves
EVENT = "SoLocation2Event"

_state: dict[str, Any] = {"view": None, "callback": None, "document": "", "target": None, "position": None,
                          "timer": None, "last": None}


def tracking() -> str:
    """The document followed now ("" when none)."""
    return _state["document"] if _state["callback"] is not None else ""


def stop() -> None:
    view, callback, timer = _state["view"], _state["callback"], _state["timer"]
    if view is not None and callback is not None:
        try:
            view.removeEventCallback(EVENT, callback)
        except Exception:  # noqa: BLE001 - the view was closed with its document
            pass
    if timer is not None:
        timer.stop()
    _state.update(view=None, callback=None, document="", target=None, position=None, last=None)


def track(document: str, target: Callable[[Any, str, str], None] | None) -> None:
    """Follow the mouse in the document's 3D view, or stop (``target`` None)."""
    if target is not None and document and _state["callback"] is not None and _state["document"] == document:
        _state["target"] = target           # already listening to that view
        return
    stop()
    if target is None or not document:
        return
    from mobilya.ui.bound_view import _view
    view = _view(document)
    if view is None or not hasattr(view, "addEventCallback"):
        return
    timer = _state["timer"]
    if timer is None:
        timer = QTimer()
        timer.setSingleShot(True)
        timer.setInterval(INTERVAL)
        timer.timeout.connect(_look)
        _state["timer"] = timer
    try:
        callback = view.addEventCallback(EVENT, _moved)
    except Exception:  # noqa: BLE001 - no Coin view: the page works without the hover
        LOG.info("The 3D view cannot be followed", exc_info=True)
        return
    _state.update(view=view, callback=callback, document=document, target=target)


def _moved(info: dict) -> None:
    try:
        _state["position"] = tuple(int(v) for v in info.get("Position", ()))[:2]
    except (TypeError, ValueError):
        return
    timer = _state["timer"]
    if timer is not None and not timer.isActive():
        timer.start()           # at most one look per INTERVAL while the mouse keeps moving


def _object(doc: Any, value: Any) -> Any:
    if not value:
        return None
    if isinstance(value, str):
        return doc.getObject(value)
    return value if hasattr(value, "PropertiesList") else None


def owner_role(document: str, info: dict) -> tuple[str, str]:
    """The Freeniture part under the cursor as (owner, role), from the view's object info ("", "" for none)."""
    import FreeCAD
    try:
        doc = FreeCAD.getDocument(document)
    except Exception:  # noqa: BLE001 - the document was closed
        return "", ""
    candidates = [_object(doc, info.get("Object"))]
    parent = _object(doc, info.get("ParentObject"))      # FreeCAD 1.0 gives the object itself, others its name
    sub = info.get("SubName", "") or ""
    if parent is not None and sub:
        try:
            candidates.insert(0, parent.getSubObject(sub, 1))
        except Exception:  # noqa: BLE001 - an odd path: the object itself
            pass
    for obj in candidates:
        if obj is None or not hasattr(obj, "PropertiesList"):
            continue
        owner = getattr(obj, "FurnitureOwner", "")
        if owner:
            return owner, getattr(obj, "FurnitureRole", "")
        if getattr(obj, "FurnitureKind", "") in ("cabinet", "solid_furniture", "bound_part"):
            return obj.Name, ""
    return "", ""


def _look() -> None:
    view, target, position, document = _state["view"], _state["target"], _state["position"], _state["document"]
    if view is None or target is None or position is None:
        return
    try:
        info = view.getObjectInfo(position)
    except Exception:  # noqa: BLE001 - the view is going away
        info = None
    try:
        if not info:
            found = (None, "", "")
        else:
            point = tuple(float(info.get(key, 0.0)) for key in ("x", "y", "z"))
            found = (point, *owner_role(document, info))
    except Exception:  # noqa: BLE001 - an odd answer of the view: nothing under the mouse
        LOG.info("What is under the mouse could not be read", exc_info=True)
        found = (None, "", "")
    if found == _state["last"]:
        return
    _state["last"] = found
    try:
        target(*found)
    except Exception:  # noqa: BLE001 - the hover is a convenience; the page works without it
        LOG.info("The bound part hover failed", exc_info=True)


__all__ = ["INTERVAL", "owner_role", "stop", "track", "tracking"]
