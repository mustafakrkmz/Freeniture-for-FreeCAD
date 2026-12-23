"""Real FreeCAD: the Freeniture menu has a submenu per kind of work, the toolbars are split the same way."""
import pytest

pytestmark = pytest.mark.integration


def test_the_menu_and_the_toolbars_are_built_by_kind_of_work():
    import FreeCADGui as Gui
    from mobilya.ui import commands
    from mobilya.ui.qt import QApplication, QToolBar
    Gui.activateWorkbench("MobilyaWorkbench")
    for _ in range(5):
        Gui.updateGui()
        QApplication.processEvents()
    window = Gui.getMainWindow()
    bars = {b.objectName() for b in window.findChildren(QToolBar) if b.objectName().startswith("Freeniture")}
    assert bars == {commands.toolbar_name(title) for title, _ in commands.TOOLBARS}
    actions = window.menuBar().actions()                # kept: the menus live as long as their actions here
    top = next(a for a in actions if "Freeniture" in a.text().replace("&", ""))
    items = top.menu().actions()
    submenus = {a.text(): len([b for b in a.menu().actions() if b.text()]) for a in items if a.menu()}
    first = [name for name in commands.MENUS[0][1] if name != "Separator"]
    assert len(submenus) == 8 and sum(submenus.values()) == len(commands.MENU) - len(first)   # all but the first


def test_the_bent_edges_button_and_the_cabinets_panel():
    """November 2026: "Bent edges…" (December 2026: in the Cabinet menu, off the toolbar); the cabinets and, under them, the product tree in one dock;
    "Holes in the 3D model" is an on/off button."""
    import FreeCADGui as Gui
    from mobilya.ui import workbench
    from mobilya.ui.qt import QApplication, QDockWidget, QToolBar
    Gui.activateWorkbench("MobilyaWorkbench")
    for _ in range(5):
        Gui.updateGui()
        QApplication.processEvents()
    window = Gui.getMainWindow()
    actions = {a.objectName(): a for b in window.findChildren(QToolBar) if b.objectName().startswith("Freeniture")
               for a in b.actions()}
    assert "Mobilya_Bends" not in actions and {"Mobilya_Cabinets", "Mobilya_DrillHoles", "Mobilya_FindCommand"} <= set(actions)
    assert "Mobilya_Tree" not in actions and actions["Mobilya_DrillHoles"].isCheckable()
    docks = {d.objectName(): d for d in window.findChildren(QDockWidget)}
    controller = workbench.app()
    cabinets = docks[workbench.CABINETS_DOCK]
    assert cabinets.widget() is controller.cabinets_panel and cabinets.isAncestorOf(controller.product_tree)
    controller.show_product_tree(True)
    workbench.show_cabinets()
    assert cabinets.isVisible() and controller.tree_host.isVisible()
    workbench.toggle_tree()
    assert cabinets.isVisible() and not controller.tree_button.isChecked()
    workbench.toggle_tree()
    assert controller.tree_button.isChecked()
    workbench.toggle_cabinets()
    assert not cabinets.isVisible()
    workbench.toggle_cabinets()
    assert cabinets.isVisible()


def test_toolbars_remembered_in_an_old_order_are_put_in_line_once():
    """December 2026: whoever used Freeniture before kept "Help" before "Design", whatever the program's order was."""
    import FreeCAD
    import FreeCADGui as Gui
    from mobilya.ui import commands, workbench
    from mobilya.ui.qt import QApplication, Qt, QToolBar

    def settle():
        for _ in range(5):
            Gui.updateGui()
            QApplication.processEvents()

    def order():
        settle()
        bars = [b for b in window.findChildren(QToolBar) if b.objectName() in names]
        return [b.objectName() for b in sorted(bars, key=lambda b: (b.y(), b.x()))]
    Gui.activateWorkbench("MobilyaWorkbench")
    settle()
    window = Gui.getMainWindow()
    names = [commands.toolbar_name(title) for title, _ in commands.shown_toolbars()]
    assert order() == names
    bars = {b.objectName(): b for b in window.findChildren(QToolBar)}
    old = [names[0], names[4], names[1], names[3], names[2]]
    for name in old:
        window.addToolBar(Qt.ToolBarArea.TopToolBarArea, bars[name])
    saved = FreeCAD.ParamGet("User parameter:Tux/PersistentToolbars/User/MobilyaWorkbench")
    saved.SetBool("Saved", True)
    saved.SetString("Top", ",".join(["Workbench"] + old))
    assert order() == old
    workbench._arrange_toolbars()
    assert order() == old                                      # already done once: the user's own order stays
    workbench._params().SetString("ToolbarLayout", "")
    workbench._arrange_toolbars()
    assert order() == names and saved.GetString("Top") == ",".join(["Workbench"] + names)
    Gui.activateWorkbench("PartWorkbench")
    settle()
    Gui.activateWorkbench("MobilyaWorkbench")                  # FreeCAD restores the order it remembers
    assert order() == names
