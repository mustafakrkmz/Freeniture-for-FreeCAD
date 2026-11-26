"""Opening the workbench shows no window of its own for a moment: every field is inside its panel before it is
shown (November 2026: rows of the shelf layout, the drawer heights and the CNC buttons flashed as windows)."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya.settings import Settings
from mobilya.ui.qt import QApplication, QEvent, QObject
from tests.kitchen_fakes import MemoryCad


@pytest.fixture(scope="module")
def qt_app():
    return QApplication.instance() or QApplication([])


class Spy(QObject):
    def __init__(self):
        super().__init__()
        self.windows = []

    def eventFilter(self, obj, event):  # noqa: N802 - Qt API
        if event.type() == QEvent.Type.Show and hasattr(obj, "isWindow") and obj.isWindow():
            self.windows.append(type(obj).__name__)
        return False


@pytest.mark.parametrize("modern", [False, True])
def test_building_the_panel_opens_no_window(qt_app, tmp_path, modern):
    from mobilya.ui.app import MobilyaApp
    spy = Spy()
    qt_app.installEventFilter(spy)
    try:
        app = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=MemoryCad())
        app.set_modern_panel(modern)
        QApplication.processEvents()
    finally:
        qt_app.removeEventFilter(spy)
    try:
        assert spy.windows == []
    finally:
        app._catalog_dirty = False
        for widget in (app.panel, app.outputs):
            widget.close()
            widget.deleteLater()


def test_this_part_opens_no_window(qt_app, tmp_path):
    """November 2026: the material card, the folded groups and the "Give to" choice of "This part" were made visible
    before they were in the page and flashed as windows for a moment."""
    from mobilya.domain.cabinet import Cabinet
    from mobilya.services import overrides as ov
    from mobilya.ui.app import MobilyaApp
    app = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=MemoryCad())
    try:
        app.panel.show()
        app.new_project()
        app.form.set_spec(Cabinet(width=800, height=900, shelf_count=1, door_count=2, drawer_count=1,
                                  drawer_height=150, handle_type="bar"))
        app.create_cabinet()
        model = next(m for m in app.project["cabinets"])
        cabinet = Cabinet(**model["parameters"])
        kinds = {}
        for info in ov.editable_parts(cabinet):
            kinds.setdefault(ov.part_kind(cabinet, info.role), info.role)
        roles = [[role] for role in kinds.values()] + [["left", "right"]]
        QApplication.processEvents()
        spy = Spy()
        qt_app.installEventFilter(spy)
        try:
            for chosen in roles:
                assert app.show_part_page(chosen), chosen
                QApplication.processEvents()
        finally:
            qt_app.removeEventFilter(spy)
        assert len(kinds) >= 3 and spy.windows == []
    finally:
        app._catalog_dirty = False
        for widget in (app.panel, app.outputs):
            widget.close()
            widget.deleteLater()
