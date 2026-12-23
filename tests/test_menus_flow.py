"""November 2026: the menus and toolbars in the order of the work, one window for the cabinets and the product tree,
"Holes in the 3D model" on and off, the CNC programs on one simple screen, what an export wrote, and "Find a command"."""
import pytest

from tests.test_stage_bp1_gui import qt_app  # noqa: F401 (fixture)


@pytest.fixture
def window(qt_app, tmp_path):  # noqa: F811
    from mobilya.settings import Settings
    from mobilya.ui.app import MobilyaApp
    from tests.api_fakes import ApiCad
    w = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=ApiCad())
    w.new_project()
    yield w
    w.panel.close()
    w.outputs.close()


def test_the_menu_and_the_toolbars_follow_the_work():
    from mobilya.ui import commands
    kinds = [path[0] for path, _ in commands.MENUS if path]
    assert kinds == ["Project", "Cabinet", "Materials", "Holes and connectors", "View", "Outputs", "Settings", "Help"]
    assert commands.MENUS[0][1][0] == "Mobilya_FindCommand"
    assert [title for title, _ in commands.TOOLBARS] == ["Freeniture", "Design", "View", "Outputs", "Help"]
    assert dict(commands.TOOLBARS)["Outputs"] == ["Mobilya_Outputs", "Mobilya_SendToProduction"]
    for gone in ("Mobilya_Render", "Mobilya_DrillingPlan", "Mobilya_Drawing", "Mobilya_Report", "Mobilya_Tree",
                 "Mobilya_RemoveHoles"):
        assert gone not in commands.TOOLBAR and gone not in commands.MENU and gone in commands.UNLISTED
    registered = {c.name for c in commands.COMMANDS}
    assert set(commands.UNLISTED) <= registered                       # the API, the tests and the lessons use them
    by_name = {c.name: c for c in commands.COMMANDS}
    assert by_name["Mobilya_DrillHoles"].checkable and by_name["Mobilya_FindCommand"].accel == "Ctrl+Shift+P"
    assert by_name["Mobilya_DrillHoles"].GetResources()["Checkable"] is False
    assert "Mobilya_Settings" in commands.TOOLBAR and "Mobilya_Settings" in dict(commands.MENUS)[("Settings",)]


def test_one_window_holds_the_cabinets_and_the_product_tree(window):
    assert window.tree_panel is window.cabinets_panel
    assert window.product_tree.window() is window.cabinets_panel and window.cabinet_list.window() is window.cabinets_panel
    window.show_product_tree(False)
    assert window.tree_host.isHidden() and window.prefs.get("product_tree") is False
    window.show_product_tree(True)
    assert not window.tree_host.isHidden() and window.tree_button.isChecked()


def test_the_holes_button_shows_whether_the_model_is_drilled(window):
    states = []
    window.view_hooks["holes_state"] = states.append
    window.create_cabinet()
    assert window.holes_drilled() is False and states[-1] is False
    assert window.drill_holes(True) == 1
    assert window.holes_drilled() and states[-1] is True                  # shown pressed, also after opening
    window.drill_holes(False)
    assert states[-1] is False


def test_the_cnc_programs_say_what_they_write(window, tmp_path, monkeypatch):
    from mobilya.ui import app as app_module
    from mobilya.ui.cnc_dialog import CncDialog, machine_text
    from mobilya.ui.output_summary import describe_cnc, format_items
    window.create_cabinet()
    window.cnc_checks["dxf"].setChecked(True)
    window.cnc_checks["gcode"].setChecked(True)
    assert window.cnc_button.text().startswith("CNC") and "NC" in window.cnc_button.text()
    assert "DXF" in window.cnc_button.text() and "holes.csv" in window.cnc_button.toolTip()
    dialog = CncDialog(window, None, sheets=True)                       # from the Sheet plan tab
    assert dialog.checks["sheet"].isChecked() and dialog.whole.isChecked() and dialog.more.isHidden()
    assert dialog.formats() == ("dxf", "gcode", "sheet") and "README.txt" in dialog.summary.text()
    assert dialog.machine.text() == machine_text(window.machine_profile)
    dialog.checks["flip"].setChecked(True)
    dialog.checks["sheet"].setChecked(False)
    assert "flip" not in dialog.formats() and not dialog.checks["flip"].isEnabled()   # second sides need sheets
    for box in dialog.checks.values():
        box.setChecked(False)
    assert not dialog.make_button.isEnabled()
    dialog.deleteLater()
    assert any("sheets.pdf" in line for line in format_items(("sheet",)))

    class Folder:                                                          # the folder chosen
        @staticmethod
        def getExistingDirectory(*_args, **_kwargs):
            return str(tmp_path)
    monkeypatch.setattr(app_module, "QFileDialog", Folder)
    window.export_sheet_programs()                                         # the Sheet plan tab's button
    folders = [p for p in tmp_path.iterdir() if p.is_dir() and p.name.startswith("CNC_")]
    assert len(folders) == 1 and (folders[0] / "sheets.pdf").is_file() and any(folders[0].glob("*.nc"))
    assert not any(folders[0].glob("*.dxf"))                               # only the sheet programs
    summary = window.last_summary
    lines = [summary.files.item(i).text() for i in range(summary.files.count())]
    assert lines == describe_cnc(folders[0]) and any("sheets.pdf" in line for line in lines)
    assert summary.extra_button is None and summary.open_button.isDefault()
    summary.close()
    assert window.drill_scope.currentData() == "form"                      # the Holes tab's own choice given back


def test_the_sheet_plan_tab_writes_a_dxf_per_sheet(window, tmp_path, monkeypatch):
    from mobilya.ui import app as app_module
    from mobilya.ui.cnc_dialog import CncDialog
    window.create_cabinet()
    before = window.cnc_formats()
    dialog = CncDialog(window, None, only="sheet_dxf")
    assert dialog.formats() == ("sheet_dxf",) and dialog.whole.isChecked()
    dialog.apply()
    assert window.cnc_formats() == before                                  # the Holes tab keeps its ticks
    dialog.deleteLater()

    class Folder:
        @staticmethod
        def getExistingDirectory(*_args, **_kwargs):
            return str(tmp_path)
    monkeypatch.setattr(app_module, "QFileDialog", Folder)
    window.sheet_dxf_button.click()
    folder, = [p for p in tmp_path.iterdir() if p.is_dir() and p.name.startswith("CNC_")]
    assert any(folder.glob("*SH01__*.dxf")) and not any(folder.glob("*.nc"))
    window.last_summary.close()


def test_the_sheet_plan_pdf(window, tmp_path):
    from tests.helpers import pdf_page_count
    window.create_cabinet()
    window._fill_sheets()
    target = tmp_path / "plan.pdf"
    window.export_sheet_plan_path(target)
    assert target.is_file() and pdf_page_count(target)[0] == len(window.sheet_plan.layouts) >= 1


def test_find_a_command_by_its_words(window):
    from mobilya.ui.command_search import SearchDialog, all_entries, fold, search
    assert fold("Çekmece İÇİ Şişe") == "cekmece ici sise"
    ran = []
    entries = all_entries(window, run=ran.append)
    titles = {entry.title for entry in entries}
    from mobilya.i18n import tr
    assert tr("Find a command…") not in titles                               # not itself
    found = search(entries, "send production")                               # the English words find it too
    assert found and found[0].title == tr("Send to production…")
    found[0].run()
    assert ran == ["Mobilya_SendToProduction"]
    assert search(entries, "cekmece")                                         # without the Turkish letters
    assert any(e.where.startswith(tr("Cabinet form")) for e in search(entries, "derinlik"))
    tab = next(e for e in entries if e.title == tr("Open the tab: {name}", name=tr("Sheet plan")))
    tab.run()
    assert window.tabs.currentWidget() is window.sheet_tab
    dialog = SearchDialog(window, None, entries)
    dialog.query.setText("x-ray")
    assert dialog.found and dialog.results.currentRow() == 0
    dialog.run_current()
    assert ran[-1] in ("Mobilya_XRay", "Mobilya_SmartXRay")
    dialog.query.setText("qqqzzz")
    assert not dialog.found and dialog.results.count() == 1                  # "Nothing found"
    dialog.deleteLater()


def test_a_remembered_row_of_toolbars_gets_the_new_order_once():
    """December 2026: FreeCAD kept "Help" before "Design" for whoever used Freeniture before."""
    from mobilya.ui import commands
    ours = ["Freeniture", "Freeniture · Tasarım", "Freeniture · Yardım"]
    saved = "Edit,Workbench,Freeniture,Freeniture · Yardım,Freeniture · Design,Break,Other"
    assert commands.toolbar_order(saved, ours) == "Edit,Workbench," + ",".join(ours) + ",Break,Other"
    assert commands.toolbar_order("Edit", ours) == "Edit," + ",".join(ours)


def test_the_shortcuts_page_lists_every_key_of_the_commands(window):
    from mobilya.ui import commands, shortcuts
    listed = {key for _, rows in shortcuts.groups() for _, key in rows}
    assert {shortcuts.spoken(c.accel) for c in commands.COMMANDS if c.accel} <= listed
    center = window.open_settings("shortcuts", run=False)
    assert center.current_key() == "shortcuts" and any(entry[2].count("ctrl+f1") for entry in center.entries)
    center.close()
