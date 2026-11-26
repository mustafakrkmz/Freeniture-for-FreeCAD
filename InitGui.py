# Freeniture workbench for FreeCAD: parametric furniture design for everyone.
# FreeCAD runs this file at start-up; the add-on folder is on sys.path, so ``mobilya`` imports.
import FreeCADGui as Gui


class MobilyaWorkbench(Gui.Workbench):
    MenuText = "Freeniture"
    ToolTip = "Parametric furniture design: cabinets, drawers, holes, cut lists, CNC"

    def __init__(self):
        import os
        import mobilya
        self.__class__.Icon = os.path.join(os.path.dirname(os.path.dirname(mobilya.__file__)),
                                           "resources", "icons", "mobilya.svg")

    def Initialize(self):
        from mobilya import i18n
        i18n.set_language(i18n.detect_language())
        from mobilya.i18n import tr
        from mobilya.ui import commands
        commands.register()
        for title, names in commands.shown_toolbars():      # November 2026: experimental features hidden
            self.appendToolbar(commands.toolbar_name(title), names)
        for path, names in commands.shown_menus():
            self.appendMenu([tr("&Freeniture")] + [tr(word) for word in path], names)

    def Activated(self):
        from mobilya.ui import workbench
        workbench.activated()

    def Deactivated(self):
        from mobilya.ui import workbench
        workbench.deactivated()

    def GetClassName(self):
        return "Gui::PythonWorkbench"


# November 2026: the add-on folder may be seen twice (FreeCAD 1.0's Mod folder and 1.1's own both pointing at it):
# the second time it is not added again ("'MobilyaWorkbench' already exists").
if "MobilyaWorkbench" not in Gui.listWorkbenches():
    Gui.addWorkbench(MobilyaWorkbench())


class FormnitureWorkbench(Gui.Workbench):
    """November 2026: Formniture, the door designer beside Freeniture (``formniture`` package, same add-on folder):
    a door of a Freeniture cabinet comes here with "Edit in Formniture" and goes back with its design."""
    MenuText = "Formniture"
    ToolTip = "Door designer: frames, arches, pockets, V lines, grooves and glass openings for Freeniture's fronts"

    def __init__(self):
        import os
        import formniture
        self.__class__.Icon = os.path.join(os.path.dirname(os.path.dirname(formniture.__file__)),
                                           "resources", "icons", "formniture.svg")

    def Initialize(self):
        from mobilya import i18n
        i18n.set_language(i18n.detect_language())
        from mobilya.i18n import tr
        from formniture.ui import commands
        commands.register()
        for title, names in commands.TOOLBARS:
            self.appendToolbar(title, names)
        for path, names in commands.MENUS:
            self.appendMenu(["&Formniture"] + [tr(word) for word in path], names)

    def Activated(self):
        from formniture.ui import workbench
        workbench.activated()

    def Deactivated(self):
        from formniture.ui import workbench
        workbench.deactivated()

    def GetClassName(self):
        return "Gui::PythonWorkbench"


if "FormnitureWorkbench" not in Gui.listWorkbenches():
    Gui.addWorkbench(FormnitureWorkbench())
