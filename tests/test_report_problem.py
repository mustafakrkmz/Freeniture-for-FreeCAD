"""November 2026: "Report a problem": the failure messages say the details are in the log file, and now the program
gets the user there: a report (versions, the end of the log) on the clipboard and the log opened, from the Help menu
and from a link beside such a failure in the panel."""
from mobilya.settings import Settings
from mobilya.ui.qt import QApplication
from tests.api_fakes import ApiCad
from tests.test_stage_bp1_gui import qt_app  # noqa: F401 (fixture)


def test_the_report_has_the_versions_and_the_end_of_the_log(qt_app, tmp_path):  # noqa: F811
    from mobilya import __version__
    from mobilya.ui import support
    settings = Settings(output_dir=tmp_path, data_dir=tmp_path / "data")
    path = support.log_path(settings)
    path.parent.mkdir(parents=True)
    path.write_text("\n".join(f"line {n}" for n in range(400)), encoding="utf-8")
    text = support.report_problem(None, settings)
    assert QApplication.clipboard().text() == text
    assert f"Freeniture {__version__}" in text and "line 399" in text and "line 100" not in text
    empty = Settings(output_dir=tmp_path, data_dir=tmp_path / "empty")
    assert str(support.log_path(empty)) in support.report(empty)


def test_a_failure_with_its_details_in_the_log_carries_the_link(qt_app, tmp_path):  # noqa: F811
    from mobilya.i18n import tr
    from mobilya.ui.app import MobilyaApp
    app = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=ApiCad())
    try:
        app._message(tr("The operation failed. Details are in the Freeniture log file."), False)
        assert 'href="report"' in app.message_label.text()
        app._message(tr("Cabinet created."), True)
        assert "href" not in app.message_label.text()
        app._message("A <b>plain</b> refusal", False)
        assert app.message_label.text() == "⚠ A <b>plain</b> refusal"      # shown as it is, never as HTML
    finally:
        app._catalog_dirty = False
        for widget in (app.panel, app.outputs):
            widget.close()
            widget.deleteLater()


def test_the_command_is_in_the_help_menu():
    from mobilya.ui import commands
    names = {c.name: c for c in commands.COMMANDS}
    assert "Mobilya_ReportProblem" in names and "Mobilya_ReportProblem" in commands.MENU
