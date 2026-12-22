"""The workbench inside a real FreeCAD GUI: panel, outputs tab, observers, FreeCAD's own panels, languages."""
import csv
import json
from pathlib import Path
from uuid import uuid4

import pytest

from mobilya.i18n import tr

pytestmark = pytest.mark.integration
ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def gui():
    FreeCADGui = pytest.importorskip("FreeCADGui", reason="runs inside the FreeCAD GUI")
    if FreeCADGui.getMainWindow() is None:
        pytest.skip("FreeCAD runs without its interface")
    FreeCADGui.activateWorkbench("MobilyaWorkbench")
    from mobilya.ui import workbench
    yield FreeCADGui, workbench
    controller = workbench._state["app"]
    if controller is not None:
        controller._catalog_dirty = False


def settle(seconds: float = 0.6) -> None:
    """Run Qt's event loop for a while, so FreeCAD's observers (250 ms debounce) react as for a user."""
    from mobilya.ui.qt import QEventLoop, QTimer
    loop = QEventLoop()
    QTimer.singleShot(int(seconds * 1000), loop.quit)
    (loop.exec if hasattr(loop, "exec") else loop.exec_)()  # PySide2 names it exec_


def last_line(controller) -> str:
    return controller.log.toPlainText().splitlines()[-1]


def ok(controller, action, *args) -> None:
    action(*args)
    line = last_line(controller)
    assert " ✓ " in line, controller.log.toPlainText()


def test_workbench_installs_panel_outputs_and_commands(gui):
    FreeCADGui, workbench = gui
    from mobilya.ui.qt import QDockWidget, QMdiArea
    commands = set(FreeCADGui.listCommands())
    assert {"Mobilya_Panel", "Mobilya_AddCabinet", "Mobilya_DrillingPlan", "Mobilya_CNC", "Mobilya_Language",
            "Mobilya_Stock", "Mobilya_Materials"} <= commands
    window = FreeCADGui.getMainWindow()
    dock = window.findChild(QDockWidget, workbench.PANEL_DOCK)
    assert dock is not None and dock.isVisible()
    assert dock.widget() is workbench.app().panel
    workbench.show_outputs()
    area = window.findChild(QMdiArea)
    assert area.activeSubWindow().windowTitle() == tr("Freeniture: drawings and lists")
    assert workbench._state["observers"] is not None


def test_freecads_own_panels_stay_and_the_panel_is_a_tab_beside_the_tree(gui):
    FreeCADGui, workbench = gui
    from mobilya.ui.qt import QDockWidget, QToolBar
    window = FreeCADGui.getMainWindow()
    tree = next(d for d in window.findChildren(QDockWidget) if d.objectName() in ("Model", "Combo View"))
    files = next(b for b in window.findChildren(QToolBar) if b.objectName() == "File")
    panel = window.findChild(QDockWidget, workbench.PANEL_DOCK)
    tree.show()
    files.show()
    assert panel in window.tabifiedDockWidgets(tree)
    workbench.activated()
    assert not tree.isHidden() and files.isVisible(), "Freeniture hides nothing of FreeCAD's"
    # Until December 2026 they were hidden, and FreeCAD kept them so: they come back once, then the choice is the user's.
    tree.hide()
    files.hide()
    workbench.activated()
    assert tree.isHidden() and not files.isVisible()
    workbench._params().SetBool("SimpleMode", True)
    workbench.activated()
    assert not tree.isHidden() and files.isVisible()
    assert "SimpleMode" not in (workbench._params().GetBools() or [])


def test_kitchen_project_end_to_end(gui, tmp_path):
    FreeCADGui, workbench = gui
    import FreeCAD
    controller = workbench.app()
    output = tmp_path
    stem = f"mutfak_{uuid4().hex[:8]}"

    ok(controller, controller.new_project)
    document = controller.document
    assert FreeCAD.ActiveDocument.Name == document
    controller.label_input.setText("Gövde")
    ok(controller, controller.create_cabinet)
    model = controller._selected_model()
    assert model["bbox_mm"] == pytest.approx([800, 560, 720]) and model["part_count"] == 7
    identities = {p["role"]: p["name"] for p in model["parts"]}
    controller.inputs["width"].setValue(900)
    controller.shelves.setValue(3)
    assert controller.form_is_dirty()
    ok(controller, controller.update_cabinet)
    model = controller._selected_model()
    assert model["bbox_mm"] == pytest.approx([900, 560, 720]) and model["part_count"] == 8
    assert all(p["name"] == identities[p["role"]] for p in model["parts"] if p["role"] in identities)

    # FreeCAD's own Undo/Redo: the observer refreshes the panel.
    FreeCADGui.runCommand("Std_Undo")
    settle()
    assert controller._selected_model()["part_count"] == 7
    assert controller.inputs["width"].value() == 800
    FreeCADGui.runCommand("Std_Redo")
    settle()
    assert controller._selected_model()["part_count"] == 8
    controller.delete_selected(confirm=False)
    assert controller.project["cabinets"] == []

    # Kitchen run: base cabinets side by side, a wall cabinet above.
    for key in ("kitchen_combo_base", "kitchen_drawer_base", "kitchen_wall"):
        controller._enter_create_mode()
        controller.preset_selector.setCurrentIndex(controller.preset_selector.findData(key))
        controller.apply_preset()
        ok(controller, controller.create_cabinet)
    cabinets = controller.project["cabinets"]
    assert [c["placement"]["x"] for c in cabinets] == [0, 600, 0]
    assert [c["placement"]["z"] for c in cabinets] == [0, 0, 1450]
    assert [c["part_count"] for c in cabinets] == [15, 24, 8]
    ok(controller, controller.duplicate_selected)
    assert controller._selected_model()["placement"]["x"] == 600
    assert len(controller.project["cabinets"]) == 4

    # Clicking a board in 3D selects its cabinet.
    first = cabinets[0]
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(document, first["parts"][0]["name"])
    settle(0.2)
    assert controller.selected == first["name"]
    FreeCADGui.Selection.clearSelection()

    # Drilling: confirmat joints with real holes in 3D.
    connector = controller.form.choices["connector"]
    connector.setCurrentIndex(connector.findData("confirmat"))
    controller.form.model_holes.setChecked(True)
    ok(controller, controller.update_cabinet)
    drilled = controller._selected_model()
    assert drilled["parameters"]["connector"] == "confirmat"
    assert drilled["holes"]["modelled"] and not drilled["holes"]["stale"]
    controller.drill_scope.setCurrentIndex(controller.drill_scope.findData("project"))
    ok(controller, controller.export_drilling_pdf_path, output / f"{stem}_delik.pdf")
    ok(controller, controller.export_cnc_path, output / f"{stem}_cnc")
    assert len(list((output / f"{stem}_cnc").glob("*.dxf"))) > 20

    controller.fronts_checkbox.setChecked(False)
    assert not any(c["fronts_visible"] for c in controller.project["cabinets"])
    controller.set_view("front")
    controller.fronts_checkbox.setChecked(True)

    path = output / f"{stem}.FCStd"
    ok(controller, controller.save_path, path)
    assert path.is_file() and controller.project["file"] == str(path)
    ok(controller, controller.open_path, path)
    assert len(controller.project["cabinets"]) == 4
    controller.cut_scope.setCurrentIndex(controller.cut_scope.findData("project"))
    controller.group_parts.setChecked(True)
    csv_path = output / f"{stem}.csv"
    ok(controller, controller.export_path, csv_path)
    with csv_path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream, delimiter=";"))
    assert sum(int(r["quantity"]) for r in rows) == 15 + 24 + 8 + 8
    back = next(r for r in rows if r["part_name"].startswith("Arkalık"))
    assert back["thickness"] == "8"
    ok(controller, controller.export_report_path, output / f"{stem}.pdf")
    ok(controller, controller.export_step_path, output / f"{stem}.step")
    assert (output / f"{stem}.step").stat().st_size > 10000
    ok(controller, controller.save_project)
    assert "Kaydedildi" in last_line(controller)

    # Evidence screenshots, in the test's own folder (never in the repository: they show the test's paths).
    workbench.show_outputs()
    controller.tabs.setCurrentWidget(controller.drawing_tab)
    settle(0.3)
    assert controller.outputs.grab().save(str(output / "gui_cabinet.png"))
    controller.tabs.setCurrentWidget(controller.sheet_tab)
    settle(0.3)
    assert controller.outputs.grab().save(str(output / "gui_sheet_plan.png"))
    assert controller.panel.grab().save(str(output / "gui_panel.png"))
    workbench.show_3d_view()
    controller.set_view("isometric")
    settle(0.3)
    view = FreeCADGui.getDocument(controller.document).mdiViewsOfType("Gui::View3DInventor")[0]
    view.saveImage(str(output / "cabinet_preview.png"), 1400, 900, "White")  # OpenGL: grab() sees nothing
    assert (output / "cabinet_preview.png").stat().st_size > 5000
    summary = [{k: c[k] for k in ("label", "parameters", "placement", "part_count", "bbox_mm")}
               for c in controller.project["cabinets"]]
    report = {"acceptance": "PASS", "freecad": ".".join(FreeCAD.Version()[:3]), "cabinets": summary,
              "sheet_counts": {f"{m} {t:g}": n for (m, t), n in controller.analysis.nesting.sheet_counts().items()}}
    (output / "gui_evidence.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    FreeCAD.closeDocument(controller.document)
    settle()
    assert controller.document is None


def test_the_3d_view_brought_forward_is_the_panels_own_project(gui):
    """December 2026: the window was looked for by the project's name in its title, so "Mutfak" could bring "Mutfak 2"
    forward (and the panel followed it), and a window without its title yet was not found at all."""
    import FreeCAD
    FreeCADGui, workbench = gui
    controller = workbench.app()
    names = []
    try:
        for label in ("Mutfak 2", "Mutfak"):
            controller.new_project()
            settle()
            names.append(controller.document)
            FreeCAD.getDocument(controller.document).Label = label
            settle()
        other, mine = names
        assert controller.document == mine
        workbench.show_3d_view()
        settle()
        assert (FreeCAD.ActiveDocument.Name, controller.document) == (mine, mine)
        # Another project's window came forward while the panel worked: the panel's own comes back.
        controller._busy = True
        FreeCADGui.getMainWindow().setActiveWindow(FreeCADGui.getDocument(other).ActiveView)
        controller._busy = False
        assert FreeCAD.ActiveDocument.Name == other
        workbench.show_3d_view()
        settle()
        assert (FreeCAD.ActiveDocument.Name, controller.document) == (mine, mine)
    finally:
        controller._busy = False
        for name in names:
            FreeCAD.closeDocument(name)
        settle()


def test_language_switch_rebuilds_the_panel_around_the_same_project(gui):
    FreeCADGui, workbench = gui
    import FreeCAD
    controller = workbench.app()
    ok(controller, controller.new_project)
    ok(controller, controller.create_cabinet)
    document, selected = controller.document, controller.selected
    try:
        workbench.set_language("en")
        english = workbench.app()
        assert english is not controller
        assert english.create_button.text() == "＋ Add cabinet"
        assert english.document == document and english.project["cabinets"][0]["name"] == selected
        assert workbench._state["dock"].widget() is english.panel
    finally:
        workbench.set_language("tr")
    assert workbench.app().create_button.text() == "＋ Dolabı ekle"
    FreeCAD.closeDocument(document)
    settle()


def test_edits_made_in_freecad_reach_the_panel(gui):
    """Renaming a cabinet or deleting one of its boards in FreeCAD itself refreshes the panel."""
    FreeCADGui, workbench = gui
    import FreeCAD
    controller = workbench.app()
    ok(controller, controller.new_project)
    ok(controller, controller.create_cabinet)
    document, name = controller.document, controller.selected
    doc = FreeCAD.getDocument(document)
    doc.getObject(name).Label = "Elle adlandırılan"
    settle()
    assert next(c for c in controller.project["cabinets"] if c["name"] == name)["label"] == "Elle adlandırılan"
    shelf = next(o for o in doc.Objects if getattr(o, "FurnitureOwner", "") == name
                 and getattr(o, "FurnitureRole", "").startswith("shelf"))
    doc.removeObject(shelf.Name)
    doc.recompute()
    settle()
    # The broken cabinet is reported instead of silently keeping the deleted board in lists and files.
    assert name not in [c["name"] for c in controller.project["cabinets"]]
    assert any(e["name"] == name for e in controller.project["errors"])
    FreeCAD.closeDocument(document)
    settle()


def test_a_clicked_handle_aligned_and_longer_and_every_handle_at_once(gui):
    """October 2026: the handle page centres one bar and makes it 32 mm longer (the 3D bar follows); 'every handle of
    this cabinet' puts them all at the bottom in one Undo step; the profile width box of a framed door applies."""
    FreeCADGui, workbench = gui
    import FreeCAD
    from mobilya.domain.cabinet import Cabinet
    controller = workbench.app()
    ok(controller, controller.new_project)
    controller.form.set_spec(Cabinet(width=800, height=720, depth=560, plinth_height=0, door_count=2, shelf_count=1,
                                     door_style="framed"))
    ok(controller, controller.create_cabinet)
    doc = FreeCAD.getDocument(controller.document)

    def bar(role):
        obj = next(o for o in doc.Objects if getattr(o, "FurnitureRole", "").startswith(f"{role}_")   # on its stile
                   and o.FurnitureRole.endswith("::handle"))
        return obj.Shape.BoundBox

    before = bar("door_1")
    assert controller.show_part_page(["door_1"], "handle")
    controller.part_page.buttons["choice:handle_align:centre"].click()
    controller.part_page.buttons["up:handle_spacing"].click()
    after = bar("door_1")
    assert after.ZLength == pytest.approx(before.ZLength + 32, abs=0.01)
    door = next(o for o in doc.Objects if getattr(o, "FurnitureRole", "") == "door_1_stile_r").Shape.BoundBox
    assert (after.ZMin + after.ZMax) / 2 == pytest.approx((door.ZMin + door.ZMax) / 2, abs=0.01)
    controller.part_page.buttons["all_handles:bottom"].click()
    assert " ✓ " in last_line(controller), controller.log.toPlainText()
    assert list(doc.UndoNames)[0] == tr("Align the handles")
    assert bar("door_2").ZMin < 200
    assert controller.show_part_page(["door_1"])
    controller.part_page.controls["frame"].setValue(80)
    controller.part_page.buttons["apply:frame"].click()
    stile = next(o for o in doc.Objects if getattr(o, "FurnitureRole", "") == "door_1_stile_l")
    assert stile.Shape.BoundBox.XLength == pytest.approx(80, abs=0.01)
    FreeCAD.closeDocument(controller.document)
    settle()


def test_a_hole_template_given_to_every_cabinet_in_one_undo_step(gui):
    """October 2026: a hole template on every cabinet: the bottom's joints take its number of screws, one Undo."""
    FreeCADGui, workbench = gui
    import FreeCAD
    from mobilya.domain.cabinet import Cabinet
    from mobilya.domain.drilling import drilling_plan
    from mobilya.domain.hole_templates import HoleRule, HoleTemplate
    controller = workbench.app()
    ok(controller, controller.new_project)
    controller.form.set_spec(Cabinet(width=600, height=720, depth=560, plinth_height=0, door_count=1, shelf_count=1,
                                     connector="confirmat"))
    ok(controller, controller.create_cabinet)
    controller._enter_create_mode()
    ok(controller, controller.create_cabinet)
    template = HoleTemplate("Vida", {"confirmat": HoleRule(((300, 2), (500, 3), (700, 5)), 6, 50, 50)})
    assert controller.apply_hole_template(template) == 2
    doc = FreeCAD.getDocument(controller.document)
    assert list(doc.UndoNames)[0] == tr("Apply hole template")
    for model in controller.project["cabinets"]:
        spec = Cabinet(**model["parameters"])
        screws = {h.origin[1] for h in drilling_plan(spec).holes if h.purpose == "confirmat_pilot" and
                  h.role == "bottom"}
        assert spec.connector == "confirmat" and len(screws) == 5
    FreeCADGui.runCommand("Std_Undo")
    settle()
    assert all(not m["parameters"].get("hole_template") for m in controller.project["cabinets"])
    FreeCAD.closeDocument(controller.document)
    settle()


def test_a_wider_cabinet_pushes_its_neighbour_in_one_undo_step(gui):
    """The owner's case: two cabinets side by side, the first made wider: the second moves along."""
    FreeCADGui, workbench = gui
    import FreeCAD
    controller = workbench.app()
    ok(controller, controller.new_project)
    ok(controller, controller.create_cabinet)
    first = controller.selected
    controller._enter_create_mode()
    ok(controller, controller.create_cabinet)
    second = controller.selected
    place = lambda name: next(c for c in controller.project["cabinets"] if c["name"] == name)["placement"]["x"]
    width = next(c for c in controller.project["cabinets"] if c["name"] == first)["parameters"]["width"]
    assert place(second) == pytest.approx(width)
    assert controller.select_cabinet(first)
    controller.inputs["width"].setValue(width + 150)
    controller.update_cabinet()
    assert place(second) == pytest.approx(width + 150)
    names = list(FreeCAD.getDocument(controller.document).UndoNames)
    assert names[0] == tr("Resize cabinet")
    FreeCADGui.runCommand("Std_Undo")
    settle()
    assert place(second) == pytest.approx(width)       # one Ctrl+Z puts both back
    FreeCAD.closeDocument(controller.document)
    settle()


def test_the_board_stock_window_and_the_sheet_plan_cut_from_the_stock(gui, tmp_path, monkeypatch):
    """Real FreeCAD (PySide2): sheets put into the stock, the project cut from them, the cut recorded with its
    offcuts and their barcode labels; the sheet plan tab shows the stock's codes. A stock file of its own (never the
    workshop's)."""
    from dataclasses import replace
    from mobilya.services import stock as st
    from mobilya.ui.stock_dialog import StockDialog
    _, workbench = gui
    controller = workbench._state["app"]
    monkeypatch.setattr(controller, "settings", replace(controller.settings, output_dir=tmp_path,
                                                         data_dir=tmp_path / "data"))
    ok(controller, controller.new_project)
    ok(controller, controller.create_cabinet)
    material = controller.analysis.rows[0].material
    dialog = StockDialog(controller, controller._dialog_parent())
    dialog.add_type.setCurrentText(material)
    dialog.add_colour.setCurrentText("")
    dialog.add_thickness.setValue(18)
    dialog.add_count.setValue(2)
    dialog.add_button.click()
    dialog.find_input.setText("2")
    dialog.find()
    assert dialog.selected() == ["ST000002"]
    used = list(dialog.cut.used)
    assert used
    dialog.record_cut()
    stock = st.load(tmp_path / "data")
    assert all(stock.item(code).status == "used" for code in used) and dialog.new_codes
    pdf = dialog.write_labels([stock.item(code) for code in dialog.new_codes], tmp_path / "artik.pdf")
    assert pdf and Path(pdf).stat().st_size > 1000
    dialog.close()
    controller.stock_check.setChecked(True)
    try:
        assert any(layout.stock_code for layout in controller.sheet_plan.layouts) or not stock.on_rack()
        assert controller.sheet_plan.offcuts
    finally:
        controller.stock_check.setChecked(False)
    # The materials tab: the cabinet's sides in another material, one Undo step.
    dialog = StockDialog(controller, controller._dialog_parent())
    for index in range(dialog.parts.count()):
        item = dialog.parts.item(index)
        item.setSelected(item.data(0x0100)[1] in ("left", "right"))
    assert dialog.apply_material("MDF Lake Beyaz")
    parts = {p["role"]: p["material"] for p in controller._selected_model()["parts"]}
    assert parts["left"] == parts["right"] == "MDF Lake Beyaz" and parts["bottom"] != "MDF Lake Beyaz"
    dialog.close()
    # Material management: the fronts of every cabinet in one Undo step.
    from mobilya.ui.material_manager import MaterialManager
    ok(controller, controller.create_cabinet)
    manager = MaterialManager(controller, controller._dialog_parent())
    front = controller.project["cabinets"][0]["parameters"]
    assert manager.select(front["front_material"], front["front_thickness"])
    assert manager.replace(manager.current_line(), "MDF Lake Kaşmir")
    assert {m["parameters"]["front_material"] for m in controller.project["cabinets"]} == {"MDF Lake Kaşmir"}
    manager.close()


def test_an_own_connector_is_kept_in_the_file_and_undone_in_one_step(gui, tmp_path):
    """October 2026: the workshop's connector given to every cabinet: its holes in the drilling plan, its copy kept in
    the FreeCAD file (the cabinet reads the same after reopening), one Undo takes it back."""
    FreeCADGui, workbench = gui
    import FreeCAD
    from mobilya.domain.cabinet import Cabinet
    from mobilya.domain.connectors import ConnectorHole, OwnConnector
    from mobilya.domain.drilling import drilling_plan
    controller = workbench.app()
    ok(controller, controller.new_project)
    controller.form.set_spec(Cabinet(width=600, height=720, depth=560, plinth_height=0, door_count=1, shelf_count=1))
    ok(controller, controller.create_cabinet)
    cam = OwnConnector("cam20", "Kam 20", (ConnectorHole("face", 20, 12.5, from_end=24),
                                           ConnectorHole("edge", 8, 24), ConnectorHole("host", 5, 10)))
    assert controller.apply_own_connector(cam) == 1
    doc = FreeCAD.getDocument(controller.document)
    assert list(doc.UndoNames)[0] == tr("Use own connector")
    spec = Cabinet(**controller.project["cabinets"][0]["parameters"])
    assert spec.connector == "own" and spec.own == cam
    assert [h for h in drilling_plan(spec).holes if h.purpose == "own_connector" and h.diameter == 20]
    name = controller.project["cabinets"][0]["name"]
    path = tmp_path / "own_connector.FCStd"
    doc.saveAs(str(path))
    FreeCAD.closeDocument(doc.Name)
    settle()
    reopened = FreeCAD.openDocument(str(path))
    settle()
    from mobilya.cad.cabinets import _root, _spec
    assert _spec(_root(reopened, name)).own == cam
    FreeCAD.closeDocument(reopened.Name)
    settle()
