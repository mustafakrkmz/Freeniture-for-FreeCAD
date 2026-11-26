"""November 2026: in the panel, cabinets open side by side with their backs in line (also when one is selected), the
position step shows the back left corner, the runners are chosen on the drawers' step and on a drawer's own page."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from mobilya.domain.cabinet import Cabinet


@pytest.fixture
def app(tmp_path):
    from mobilya.ui.qt import QApplication
    QApplication.instance() or QApplication([])
    from mobilya.settings import Settings
    from mobilya.ui import fields
    from mobilya.ui.app import MobilyaApp
    from tests.kitchen_fakes import MemoryCad
    asked = fields.ask
    fields.ask = lambda *a, **k: True
    window = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=MemoryCad())
    window.new_project()
    yield window
    fields.ask = asked
    window._catalog_dirty = False
    window.panel.close()


def _add(window, key, selected_stays=False):
    selector = window.preset_selector
    if not selected_stays:
        window._enter_create_mode()
    selector.setCurrentIndex(selector.findData(key))
    window.apply_preset()
    window.create_cabinet()
    return window.project["cabinets"][-1]


def _box(model):
    spec, p = Cabinet(**model["parameters"]), model["placement"]
    parts = spec.parts()
    low = [p[k] + min(q.position[i] for q in parts) for i, k in enumerate("xyz")]
    high = [p[k] + max(q.position[i] + q.size[i] for q in parts) for i, k in enumerate("xyz")]
    return low, high


def _inside(a, b):
    (al, ah), (bl, bh) = _box(a), _box(b)
    return all(min(ah[i], bh[i]) - max(al[i], bl[i]) > 1 for i in range(3))


def test_adding_while_a_cabinet_is_selected_goes_beside_the_others_with_a_name_of_its_own(app):
    for key in ("kitchen_base", "kitchen_base", "kitchen_base", "kitchen_wall"):
        _add(app, key)
    names = [m["name"] for m in app.project["cabinets"]]
    app.select_cabinet(names[1])
    app.delete_selected()
    assert app.selected is not None                       # another one is selected after the delete
    bookcase = _add(app, "bookcase", selected_stays=True)
    others = [m for m in app.project["cabinets"] if m is not bookcase]
    assert not any(_inside(bookcase, other) for other in others)
    assert bookcase["label"] not in {m["label"] for m in others}
    backs = {round(_box(m)[1][1]) for m in app.project["cabinets"] if not m["placement"].get("rotation")}
    assert backs == {560}                                 # every back on one line (the wall), whatever the depth


def test_the_position_step_shows_the_back_left_corner(app):
    _add(app, "kitchen_base")
    wall = _add(app, "kitchen_wall")
    app.select_cabinet(wall["name"])
    assert app.position_inputs["y"].value() == 560        # its back, on the base cabinet's back
    assert wall["placement"]["y"] == 560 - Cabinet(**wall["parameters"]).depth
    app.auto_position.setChecked(False)
    app.position_inputs["y"].setValue(600)                # moved back 40 mm by its back corner
    placement = app._placement(app._spec(), creating=False)
    assert placement["y"] == 600 - Cabinet(**wall["parameters"]).depth


def test_the_runners_are_on_the_drawers_step_and_on_a_drawers_page(app):
    form = app.form
    drawers = form.step("drawers")
    assert drawers.isAncestorOf(form.system_inputs["runner"]) and form.step("doors").isAncestorOf(
        form.system_inputs["hinge"])
    model = _add(app, "kitchen_drawer_base")
    app.select_cabinet(model["name"])
    app.select_parts(app.selected, ["drawer_1_face"])
    combo = app.part_page.controls["runner_system"]
    keys = [combo.itemData(i) for i in range(combo.count())]
    assert keys[0] == "" and len(keys) > 1
    assert app.set_runner_system(keys[1])
    system = app._selected_model()["parameters"]["runner_system"]
    assert (system.get("key") if isinstance(system, dict) else system.key) == keys[1]
    assert app.part_page.controls["runner_system"].currentData() == keys[1]      # the page shows it again
    assert app.form.system_key("runner") == keys[1]                               # and the form
