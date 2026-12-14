"""Formniture in the panel (November 2026, in-memory FreeCAD): "This part" of a door shows its Formniture design and
"Edit in Formniture" hands the front over; the design comes back as one change; Formniture's own panel builds the
design from the catalogue, the frame and the passes, refuses what does not fit and keeps own designs."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

from dataclasses import replace

import pytest

from mobilya.domain.cabinet import Cabinet
from formniture.domain import catalog
from formniture.domain.design import parse
from tests.test_stage_bp1_gui import qt_app  # noqa: F401 (fixture)

CABINET = Cabinet(width=800, height=720, depth=560, door_count=2, shelf_count=1)
ARCHED = parse(catalog.SHIPPED["Arched"]).text()


@pytest.fixture
def window(qt_app, tmp_path):  # noqa: F811 - the fixture above
    from mobilya.settings import Settings
    from mobilya.ui.app import MobilyaApp
    from tests.api_fakes import ApiCad
    w = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=ApiCad())
    w.panel.resize(420, 760)
    w.new_project()
    w.form.set_spec(CABINET)
    w.create_cabinet()
    yield w
    w._catalog_dirty = False
    for widget in (w.panel, w.outputs):
        widget.close()
        widget.deleteLater()


@pytest.fixture
def panel(qt_app, tmp_path):  # noqa: F811
    from formniture.ui.panel import FormniturePanel
    widget = FormniturePanel(tmp_path)
    widget.resize(400, 900)
    yield widget
    widget.close()
    widget.deleteLater()


def _overrides(window):
    model = next(c for c in window.project["cabinets"] if c["name"] == window.selected)
    return {(o["role"], o["key"]): o["value"] for o in model["parameters"]["overrides"]}


def test_this_part_of_a_door_hands_it_to_formniture_and_takes_the_design_back(window):
    handed = []
    window.view_hooks["formniture"] = handed.append
    assert window.show_part_page(["door_1"])
    page = window.part_page
    edit = page.buttons["formniture"]
    assert edit.isEnabled() and "formniture:remove" not in page.buttons
    edit.click()
    target = handed[-1]
    assert target.linked and target.role == "door_1" and target.cabinet == window.selected
    assert target.size == (397.0, 717.0, 18.0) and [role for role, *_ in target.others] == ["door_2"]
    from formniture.services.session import apply_changes
    changes, _ = apply_changes(target, ARCHED)
    assert window.change_parts_of(target.cabinet, changes, "Formniture design"), window.log.toPlainText()[-300:]
    assert _overrides(window)[("door_1", "design")] == ARCHED
    assert window.show_part_page(["door_1"])
    assert "formniture:remove" in page.buttons and page.buttons["formniture"].isEnabled()
    page.buttons["formniture:remove"].click()                     # taken off from "This part": one change
    assert ("door_1", "design") not in _overrides(window)


def test_a_framed_door_cannot_be_designed_in_formniture(window):
    assert window.change_parts([("door_2", "style", "framed")])
    assert window.show_part_page(["door_2"])
    assert not window.part_page.buttons["formniture"].isEnabled()
    assert window.show_part_page(["left"]) and "formniture" not in window.part_page.buttons


def test_the_panel_builds_a_design_from_the_catalogue_and_the_fields(panel):
    from formniture.services.session import target_from
    target = target_from(CABINET, "Doc", "Cabinet", "Base", "door_1")
    panel.set_target(target)
    assert panel.apply_button.isVisible() is False or panel.apply_button.isEnabled()
    arched = next(panel.catalogue.item(i) for i in range(panel.catalogue.count())
                  if panel.catalogue.item(i).data(0x0100 + 2) == "Arched")
    panel._picked(arched)
    assert panel.text() == ARCHED
    panel.fields["frame"].setValue(60)
    assert panel.design.frame == 60 and panel.design.frame_top is None    # the top and bottom follow the sides
    assert "name=" not in panel.text()                                     # changed: no longer the catalogue's
    panel.fields["frame_top"].setValue(90)
    assert panel.design.frame_top == 90 and panel.design.frame == 60
    panel.add_pass("grooves")
    assert len(panel.design.passes) == 3 and panel.pass_list.currentRow() == 2
    panel.pass_fields["depth"].setValue(30)                                # too deep: shown with the reason
    assert not panel.apply_button.isEnabled() and panel.machining is None and "30" in panel.status.text()
    panel.pass_fields["depth"].setValue(2)
    assert panel.apply_button.isEnabled() and panel.design.passes[2].depth == 2
    panel.fields["shape"].setCurrentIndex(panel.fields["shape"].findData("cathedral"))
    assert panel.design.top == "cathedral" and 0 < panel.design.shoulder < panel.design.rise
    panel.remove_pass()
    assert len(panel.design.passes) == 2
    sent = []
    panel.apply_requested.connect(lambda text, everywhere: sent.append((text, everywhere)))
    panel.all_button.click()
    assert sent == [(panel.text(), True)] and parse(sent[0][0]).top == "cathedral"
    # December 2026: the inverse arch and the corner styles are tiles too
    panel.fields["bottom_shape"].setCurrentIndex(panel.fields["bottom_shape"].findData("inverse"))
    assert panel.design.bottom == "inverse" and panel.design.bottom_rise > 0
    panel.fields["corner"].setValue(20)
    panel.fields["corner_style"].setCurrentIndex(panel.fields["corner_style"].findData("chamfer"))
    assert panel.design.corner_style == "chamfer" and "corner_style=chamfer" in panel.text()
    panel.load(parse("design frame=70 corner=15 corner_style=step"))
    assert panel.fields["corner_style"].currentData() == "step"


def test_a_loose_door_and_own_designs(panel, tmp_path, monkeypatch):
    from formniture.services import library
    from formniture.ui import panel as panel_module
    assert panel.sections["door"].isVisibleTo(panel) and not panel.apply_button.isVisibleTo(panel)
    panel.size_fields[0].setValue(150)                       # too narrow for the 70 mm frames
    assert panel.machining is None and not panel.loose_button.isEnabled()
    panel.size_fields[0].setValue(500)
    assert panel.machining is not None and panel.machining.width == 500
    monkeypatch.setattr(panel_module.QInputDialog, "getText", lambda *a, **k: ("Benim kapağım", True))
    assert panel.save_design()
    assert "Benim kapağım" in library.own(tmp_path)
    assert panel.catalogue.count() == len(catalog.SHIPPED) + 1
    own = panel.catalogue.item(panel.catalogue.count() - 1)
    panel.catalogue.setCurrentItem(own)
    monkeypatch.setattr(panel_module, "ask", lambda *a, **k: True)
    assert panel.delete_design() and library.own(tmp_path) == {}
    loose = []
    panel.loose_requested.connect(lambda text, size: loose.append((text, size)))
    panel.loose_button.click()
    assert loose and loose[0][1] == (500.0, 716.0, 18.0) and parse(loose[0][0]).passes


def test_the_panel_fits_a_narrow_dock(panel):
    from mobilya.ui.qt import QScrollArea
    panel.show()
    host = panel.findChild(QScrollArea).widget()
    assert host.minimumSizeHint().width() <= 340



def test_the_panel_matches_the_cutters_with_the_machine_and_adds_the_missing_ones(panel, tmp_path):
    from mobilya.services.preferences import Preferences
    from mobilya.ui.machine_dialog import load_profile
    panel.load(parse("design frame=70; line tool=V60 depth=3 sharp; pocket tool=E12 depth=4"))
    text = panel.cutters.text()
    assert "T1" in text and "V60" not in text.split("⚠")[0]            # E12: the Ø6 end mill runs the pocket
    assert "⚠" in text and panel.add_cutters_button.isVisibleTo(panel)
    assert panel.add_missing_cutters()
    tools = load_profile(Preferences(tmp_path)).tools
    assert any(t.kind == "vbit" and t.angle == 60 and t.number == 29 for t in tools)    # after the drilling unit
    assert "⚠" not in panel.cutters.text().split("\n")[1] and not panel.add_cutters_button.isVisibleTo(panel)
