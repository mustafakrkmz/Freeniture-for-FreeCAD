"""December 2026: FreeCAD closed with Freeniture in front must not remember its own panels as hidden."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def host(monkeypatch):
    from mobilya.ui import workbench
    from mobilya.ui.qt import QApplication, QDockWidget, QMainWindow, QToolBar, Qt, Signal

    class Window(QMainWindow):
        mainWindowClosed = Signal()

    application = QApplication.instance() or QApplication([])
    window = Window()
    model, tasks = QDockWidget("Model", window), QDockWidget("Tasks", window)
    for dock in (model, tasks):
        dock.setObjectName(dock.windowTitle())
        window.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, dock)
    bar = QToolBar("File", window)
    bar.setObjectName("File")
    window.addToolBar(bar)
    window.show()
    tasks.hide()                                    # hidden by the user: stays so
    application.processEvents()

    class Params:
        def SetBool(self, *_):                      # noqa: N802 - FreeCAD's name
            pass
    monkeypatch.setattr(workbench, "_main_window", lambda: window)
    monkeypatch.setattr(workbench, "_params", Params)
    monkeypatch.setitem(workbench._state, "hidden", None)
    monkeypatch.setitem(workbench._state, "closing", False)
    yield workbench, window, model, tasks, bar
    window.close()


def test_closing_shows_what_simple_mode_hid(host):
    workbench, window, model, tasks, bar = host
    workbench.set_simple_mode(True)
    assert not model.isVisible() and not bar.isVisible()
    window.mainWindowClosed.emit()                  # FreeCAD sends it, then writes down what is visible
    assert model.isVisible() and bar.isVisible() and not tasks.isVisible()
    assert workbench._state["hidden"] is None


def test_leaving_and_coming_back_hides_and_shows_again(host):
    workbench, window, model, _tasks, bar = host
    for _ in range(2):
        workbench.set_simple_mode(True)
        assert not model.isVisible()
        workbench.show_hidden()
        assert model.isVisible() and bar.isVisible()
    workbench.show_hidden()                         # nothing hidden: nothing to do


def test_a_window_without_the_signal_still_works(host, monkeypatch):
    workbench, _window, model, _tasks, _bar = host
    from mobilya.ui.qt import QMainWindow
    plain = QMainWindow()
    monkeypatch.setattr(workbench, "_main_window", lambda: plain)
    workbench.set_simple_mode(True)
    assert workbench._state["closing"] is False
