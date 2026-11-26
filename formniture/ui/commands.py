"""FreeCAD commands (toolbar and menu) of the Formniture workbench."""
from pathlib import Path

from mobilya.i18n import tr

ICONS = Path(__file__).resolve().parents[2] / "resources" / "icons"


def _icon(name: str) -> str:
    path = ICONS / f"{name}.svg"
    return str(path) if path.is_file() else str(ICONS / "formniture.svg")


class _Command:
    def __init__(self, text: str, tip: str, icon: str, run):
        self.text, self.tip, self.icon, self.run = text, tip, icon, run

    def GetResources(self):  # noqa: N802 - FreeCAD API
        return {"Pixmap": _icon(self.icon), "MenuText": tr(self.text), "ToolTip": tr(self.tip)}

    def IsActive(self):  # noqa: N802 - FreeCAD API
        return True

    def Activated(self):  # noqa: N802 - FreeCAD API
        self.run()


def _workbench():
    from formniture.ui import workbench
    return workbench


COMMANDS = {
    "Formniture_Panel": ("Formniture panel", "Show or hide Formniture's panel", "formniture",
                         lambda: _workbench().toggle_panel()),
    "Formniture_EditSelected": ("Edit the selected front", "Design the Freeniture door or drawer front (or the loose "
                                "door) selected in the 3D view", "edit_canvas", lambda: _workbench().edit_selected()),
    "Formniture_Back": ("Back to Freeniture", "Leave the design as it was and go back to Freeniture", "mobilya",
                        lambda: _workbench().back()),
    "Formniture_Cutters": ("Cutter Manager", "Every cutter of the machine with its picture; profile cutters from a "
                           "DXF", "cutters", lambda: _workbench().panel().open_cutter_manager()),
}
TOOLBARS = [("Formniture", ["Formniture_Panel", "Formniture_EditSelected", "Formniture_Cutters", "Formniture_Back"])]
MENUS = [((), ["Formniture_Panel", "Formniture_EditSelected", "Formniture_Cutters", "Separator", "Formniture_Back"])]


def register() -> None:
    import FreeCADGui
    for name, (text, tip, icon, run) in COMMANDS.items():
        FreeCADGui.addCommand(name, _Command(text, tip, icon, run))


def table_texts() -> set[str]:
    """The texts of the commands (translated when shown; the catalogue's completeness test lists them)."""
    return {text for text, tip, _, _ in COMMANDS.values()} | {tip for _, tip, _, _ in COMMANDS.values()}


__all__ = ["COMMANDS", "MENUS", "TOOLBARS", "register", "table_texts"]
