"""Send to production: every output of the selected cabinet in one new folder, the tabs' scopes given back."""
import pytest

from tests.helpers import pdf_page_count


@pytest.fixture
def qt_app():
    from mobilya.ui.qt import QApplication
    return QApplication.instance() or QApplication([])


def test_one_click_puts_every_output_of_the_cabinet_in_a_folder(qt_app, tmp_path):
    from mobilya.ui import commands
    from tests.test_stage_e1 import close, load, make_window
    assert dict(commands.TOOLBARS)["Outputs"] == ["Mobilya_Outputs", "Mobilya_SendToProduction"]
    window = make_window(tmp_path)
    try:
        load(window)
        window.drawing_scope.setCurrentIndex(window.drawing_scope.findData("project"))
        folder = window.send_to_production(tmp_path / "out", open_folder=False)
        names = sorted(p.name for p in folder.iterdir())
        # November 2026: in the order of the work; no CSV cut list without FreeCAD, no installation without a room
        assert [n[:3] for n in names if n[0].isdigit()] == ["01_", "02_", "04_", "06_", "07_", "08_", "09_", "10_"]
        assert "CNC" in names and any((folder / "CNC").iterdir())
        drawing = next(folder.glob("01_*.pdf"))
        model = window._selected_model()
        from mobilya.domain.cabinet import Cabinet
        assert pdf_page_count(drawing)[0] == 1 + len(Cabinet(**model["parameters"]).parts())     # this cabinet only
        assert window.drawing_scope.currentData() == "project"                                  # given back
        assert folder.name.startswith("uretim_Mutfak_")
    finally:
        close(window)


def test_the_whole_project_with_the_ticks_remembered_and_a_summary(qt_app, tmp_path):
    """November 2026: the short window says what goes in (ticks remembered), for the cabinet or the whole project;
    the sheet programs and their pages go in with the CNC programs; the summary lists the files with Open folder."""
    from mobilya.ui import send_production
    from tests.test_stage_e1 import close, load, make_window
    window = make_window(tmp_path)
    try:
        load(window)
        dialog = window.send_to_production_dialog(run=False)
        assert dialog.whole.isChecked() and dialog.cabinet.isEnabled()          # the usual case: the whole project
        assert not dialog.checks["cutlist"].isEnabled() and "FreeCAD" in dialog.checks["cutlist"].text()
        assert not dialog.checks["installation"].isEnabled()                    # no room
        assert dialog.checks["drawing"].isChecked() and not dialog.checks["quote"].isChecked()
        dialog.checks["sheets"].setChecked(True)
        dialog.checks["exploded"].setChecked(True)
        dialog.checks["labels"].setChecked(False)
        dialog.cabinet.setChecked(True)
        dialog.remember()
        assert window.prefs.get(send_production.PREF_SCOPE) == "cabinet"
        assert send_production.remembered(window) >= {"sheets", "exploded"} and "labels" not in \
            send_production.remembered(window)
        dialog.deleteLater()
        folder = window.send_to_production(tmp_path / "out", scope="project",
                                           items={"drawing", "sheetplan", "banding", "cnc", "sheets", "exploded"})
        names = sorted(p.name for p in folder.iterdir())
        assert [n[:3] for n in names if n[0].isdigit()] == ["01_", "03_", "06_", "07_"]
        assert folder.name.startswith("uretim_Mutfak_2")                        # no cabinet in the name
        cnc = folder / "CNC"
        assert (cnc / "sheets.pdf").is_file() and any(cnc.glob("*.nc")) and any(cnc.glob("*.dxf"))
        drawing = next(folder.glob("01_*.pdf"))
        from mobilya.domain.cabinet import Cabinet
        parts = sum(1 + len(Cabinet(**m["parameters"]).parts()) for m in window.project["cabinets"])
        assert pdf_page_count(drawing)[0] == parts                                # every cabinet
        summary = window.last_summary
        lines = [summary.files.item(i).text() for i in range(summary.files.count())]
        assert names[0] in lines and any("sheets.pdf" in line for line in lines)
        assert summary.open_button.text() and summary.folder == folder
        summary.close()
    finally:
        close(window)


def test_sending_needs_a_cabinet_and_applied_changes(qt_app, tmp_path):
    from tests.test_stage_e1 import close, make_window
    window = make_window(tmp_path)
    try:
        assert window.send_to_production(tmp_path, open_folder=False, scope="project") is None
        assert not list(tmp_path.glob("uretim_*")) and not window.can("production")
    finally:
        close(window)


def test_report_pictures_are_sharp(qt_app):
    from mobilya.ui.report import SHARPNESS, _image
    image, painter = _image(100, 40)
    painter.end()
    assert (image.width(), image.height()) == (100 * SHARPNESS, 40 * SHARPNESS) and SHARPNESS >= 3
