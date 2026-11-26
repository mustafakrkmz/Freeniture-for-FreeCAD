"""The project's 3D picture for the customer quote.

FreeCAD's own view capture (``saveImage`` on a white background: OpenGL views cannot be grabbed as
widgets). The view is turned to the isometric direction and fitted for the picture, then put back
where the user had it. Without FreeCAD's interface, without a 3D view, or when anything fails, there
is simply no picture: a quote is never stopped by it.
"""
import logging
from pathlib import Path

LOG = logging.getLogger("mobilya")
WIDTH, HEIGHT = 1600, 1000


def capture_project(document: str, target: Path, width: int = WIDTH, height: int = HEIGHT) -> Path | None:
    """Save the 3D view of FreeCAD document ``document`` as a PNG at ``target``; the path, or None."""
    if not document:
        return None
    try:
        import FreeCADGui
    except ImportError:
        return None
    try:
        gui_doc = FreeCADGui.getDocument(document)
        views = gui_doc.mdiViewsOfType("Gui::View3DInventor") if gui_doc else []
        if not views:
            return None
        view = views[0]
        camera = None
        try:
            camera = view.getCamera()
        except Exception:        # noqa: BLE001 - an older view without a camera string: leave it turned
            camera = None
        try:
            view.viewIsometric()
            view.fitAll()
            target = Path(target)
            target.parent.mkdir(parents=True, exist_ok=True)
            view.saveImage(str(target), int(width), int(height), "White")
        finally:
            if camera:
                try:
                    view.setCamera(camera)
                except Exception:    # noqa: BLE001
                    LOG.debug("The 3D view could not be put back", exc_info=True)
        return target if target.is_file() and target.stat().st_size > 0 else None
    except Exception:            # noqa: BLE001 - FreeCAD raises its own errors; the quote goes on without a picture
        LOG.exception("The 3D picture of the quote could not be taken")
        return None
