"""October 2026: hole templates: a name and a rule for each kind of connector and for the shelf pins (how many by the
length, in ranges the workshop writes, how far from the ends), kept in the workshop's library and given to one or every
cabinet without changing its connector; Freeniture's own template is its rule, shown and not changed. And the
exploded view with each drawer as one piece on the cabinet's page and every kind of drawer on a page of its own."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import json

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import carcass_joint_positions, drilling_plan, joint_lines, joint_positions
from mobilya.domain.hole_templates import (
    KINDS, HoleRule, HoleTemplate, freeniture_rule, freeniture_template, library_from_json, library_to_json, read,
    user_template,
)
from mobilya.services import exploded as ex
from mobilya.services import hole_templates as service
from tests.test_stage_bp1_gui import qt_app  # noqa: F401 (fixture)

SCREWS = HoleTemplate("Vida", {"confirmat": HoleRule(((300, 2), (500, 3), (700, 5)), 6, 50, 50)})


def _cabinet(depth=560, **values):
    return Cabinet(**{"width": 600, "height": 720, "depth": depth, "plinth_height": 0, "door_count": 1,
                      "shelf_count": 1, **values})


def _bottom(cabinet, purpose="confirmat_pilot"):
    return sorted({h.origin[1] for h in drilling_plan(cabinet).holes if h.purpose == purpose and h.role == "bottom"})


@pytest.mark.parametrize("depth, count", [(300, 2), (500, 3), (560, 5), (700, 5), (900, 6)])
def test_the_ranges_say_how_many_by_the_joint_length(depth, count):
    cabinet = service.assigned(_cabinet(depth, connector="confirmat"), SCREWS)
    assert read(cabinet.hole_template) == SCREWS
    positions = _bottom(cabinet)
    length = next(length for role, _, length in joint_lines(cabinet) if role == "bottom")
    assert len(positions) == count
    assert positions[0] == pytest.approx(50) and positions[-1] == pytest.approx(length - 50)
    gaps = {round(b - a, 1) for a, b in zip(positions, positions[1:])}
    assert max(gaps) - min(gaps) <= 0.2                     # spread evenly


def test_giving_a_template_keeps_the_connector_and_a_kind_without_a_rule_drills_by_freenitures():
    cabinet = service.assigned(_cabinet(connector="minifix"), SCREWS)
    assert cabinet.connector == "minifix"                   # the template does not choose the connector
    assert _bottom(cabinet, "cam_channel") == _bottom(_cabinet(connector="minifix"), "cam_channel")
    assert SCREWS.describe("minifix").endswith(": Freeniture's rule") or "Freeniture" in SCREWS.describe("minifix")


def test_the_distances_from_the_ends_and_no_dowel_beside_the_cam_lock():
    template = HoleTemplate("Minifix", {"minifix": HoleRule(((800, 3),), 4, 37, 80, dowels=False)})
    cabinet = service.assigned(_cabinet(), template)
    plan = drilling_plan(cabinet)
    housings = sorted({h.origin[1] for h in plan.holes if h.purpose == "cam_channel" and h.role == "bottom"})
    length = next(length for role, _, length in joint_lines(cabinet) if role == "bottom")
    assert housings[0] == pytest.approx(37) and housings[-1] == pytest.approx(length - 80) and len(housings) == 3
    assert not [h for h in plan.holes if h.purpose == "dowel_edge" and h.role == "bottom"]
    with_dowels = service.assigned(_cabinet(), HoleTemplate("M", {"minifix": HoleRule(((800, 3),), 4, 37, 80)}))
    assert [h for h in drilling_plan(with_dowels).holes if h.purpose == "dowel_edge" and h.role == "bottom"]


def test_the_shelf_pins_take_the_rule_from_the_front_of_the_shelf():
    plain = _cabinet(600, shelf_count=1)
    rows = {round(h.origin[1], 1) for h in drilling_plan(plain).holes if h.purpose == "shelf_pin" and h.role == "left"}
    assert len(rows) == 2
    three = HoleTemplate("Derin", {"shelf_pin": HoleRule(((400, 2),), 3, 50, 40)})
    cabinet = service.assigned(plain, three)
    pins = sorted({round(h.origin[1], 1) for h in drilling_plan(cabinet).holes
                   if h.purpose == "shelf_pin" and h.role == "left"})
    assert len(pins) == 3 and pins[0] == pytest.approx(min(rows) - 37 + 50)
    assert drilling_plan(cabinet).counts["shelf_pin"] == 2 * 3 * 1


def test_a_short_joint_keeps_the_rule_and_a_production_rule_minimum_still_counts():
    template = HoleTemplate("Az", {"dowel": HoleRule(((2000, 2),), 2, 50, 50)})
    cabinet = service.assigned(_cabinet(connector="dowel"), template)
    assert carcass_joint_positions(cabinet, "dowel", 120, "bottom") == [44, 76]     # too short: the rule's pair
    assert len(carcass_joint_positions(cabinet, "dowel", 552, "bottom", minimum=4)) == 4


def test_freenitures_template_is_its_rule_and_the_library_ships_the_user_template(tmp_path):
    for kind in KINDS[:-1]:
        rule = freeniture_rule(kind)
        for length in (400, 700, 1100, 1700, 2600):
            mine = rule.positions(length, {"minifix": 600, "confirmat": 250, "dowel": 150, "pocket": 200,
                                           "angle": 400}[kind])
            assert mine == pytest.approx(joint_positions(kind, length), abs=0.5)     # the rule rounds to 0.5 mm
    assert [t.name for t in service.library(tmp_path)] == [user_template().name]
    assert {kind for kind, _ in user_template().rules} == set(KINDS) and freeniture_template().rule("shelf_pin")
    assert "0–700 mm: 2" in freeniture_rule("minifix").lines("minifix")[0].replace(" ", " ")


def test_a_template_is_checked_and_round_trips():
    with pytest.raises(ValueError):
        HoleTemplate("", {})
    with pytest.raises(ValueError):
        HoleTemplate("x", {"nails": HoleRule()})
    with pytest.raises(ValueError):
        HoleRule(((500, 2), (300, 3)))                                  # the lengths must rise
    with pytest.raises(ValueError):
        HoleRule(start=5)
    assert HoleTemplate.from_json(json.loads(SCREWS.text())) == SCREWS
    assert library_from_json(library_to_json([SCREWS, user_template()])) == [SCREWS, user_template()]
    assert _cabinet(hole_template=SCREWS.to_json()).hole_template == SCREWS.text()       # an object is taken too
    with pytest.raises(ValueError):
        _cabinet(hole_template="{not json")


def test_the_first_form_is_still_read():
    """A cabinet's copy and a library of the first form (one connector each) open as they were."""
    old = {"name": "Vida", "connector": "confirmat", "steps": [[300, 2], [500, 3], [700, 5]], "longer": 6,
           "start": 50, "end": 50}
    assert read(json.dumps(old)) == SCREWS
    library = library_from_json({"format": "mobilya-hole-templates", "version": 1, "templates": [old]})
    assert [t.name for t in library] == [user_template().name, "Vida"]


def test_the_library_keeps_the_workshop_list(tmp_path):
    service.save(tmp_path, [SCREWS])
    assert service.library(tmp_path) == [SCREWS]
    with pytest.raises(ValueError):
        service.save(tmp_path, [SCREWS, SCREWS])                       # two of the same name
    (tmp_path / service.FILE_NAME).write_text("{broken", encoding="utf-8")
    from mobilya.errors import FurnitureError
    with pytest.raises(FurnitureError):
        service.library(tmp_path)


# ------------------------------------------------------------------------------------- the panel
@pytest.fixture
def window(qt_app, tmp_path):  # noqa: F811
    from mobilya.settings import Settings
    from mobilya.ui.app import MobilyaApp
    from tests.api_fakes import ApiCad
    w = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=ApiCad())
    w.new_project()
    w.form.set_spec(_cabinet())
    w.create_cabinet()
    w._enter_create_mode()
    w.form.set_spec(_cabinet(400))
    w.create_cabinet()
    yield w
    w.panel.close()


def _templates(window):
    return [c["parameters"]["hole_template"] for c in window.project["cabinets"]]


def test_the_window_lists_names_and_writes_a_rule_for_each_connector(window):
    from mobilya.ui.hole_templates import HoleTemplatesDialog
    dialog = HoleTemplatesDialog(window, None)
    names = [dialog.list.item(i).text() for i in range(dialog.list.count())]
    assert names == [freeniture_template().name, user_template().name] and dialog.preview.rows
    dialog.list.setCurrentRow(0)                                          # Freeniture's: shown, not changed
    assert not dialog.name.isEnabled() and not dialog.delete_button.isEnabled() and not dialog.fixed_note.isHidden()
    dialog.new_button.click()
    dialog.name.setText("Atölye")
    dialog.name.textEdited.emit("Atölye")
    dialog.kind.setCurrentIndex(dialog.kind.findData("confirmat"))
    while dialog.range_rows:
        dialog.range_rows[0].remove.click()
    dialog.add_range_button.click()
    dialog.range_rows[0].high.setValue(300)
    dialog.range_rows[0].count.setValue(2)
    dialog.add_range_button.click()                                       # 300–500 mm: 3
    assert dialog.range_rows[1].low.text().startswith("300")
    dialog.longer.setValue(4)
    dialog.start.setValue(40)
    made = dialog.current()
    assert made.name == "Atölye" and made.rule("confirmat") == HoleRule(((300, 2), (500, 3)), 4, 40, 50)
    dialog.kind.setCurrentIndex(dialog.kind.findData("shelf_pin"))      # another connector: its own rule
    assert dialog.longer.value() == 2 and not dialog.range_rows
    dialog.save()
    assert service.library(window.settings.data_dir)[-1] == made
    connectors = [c["parameters"]["connector"] for c in window.project["cabinets"]]
    dialog.all_button.click()
    assert _templates(window) == [made.text()] * 2
    assert [c["parameters"]["connector"] for c in window.project["cabinets"]] == connectors   # unchanged
    dialog.list.setCurrentRow(0)
    dialog.cabinet_button.click()                         # Freeniture's template: the selected cabinet's copy goes
    assert sorted(_templates(window)) == ["", made.text()]
    dialog.dirty = False
    dialog.reject()
    assert window.form.hole_template.findText("Atölye") >= 0           # the form's list follows the library


def test_the_form_chooses_a_template_and_keeps_the_connector(window):
    form = window.form
    assert form.row_visible("hole_template")
    combo = form.hole_template
    assert combo.itemText(0) == freeniture_template().name
    connector = form.choices["connector"].currentData()
    combo.setCurrentIndex(combo.findText(user_template().name))
    assert form.choices["connector"].currentData() == connector
    assert "mm" in form.hole_template_note.text()
    window.update_cabinet()
    model = next(c for c in window.project["cabinets"] if c["name"] == window.selected)
    assert model["parameters"]["hole_template"] == user_template().text()
    combo.setCurrentIndex(0)
    assert form.spec().hole_template == ""


# ------------------------------------------------------------------------------------- the exploded view
DRAWERS = Cabinet(width=600, height=720, depth=560, plinth_height=100, door_count=0, shelf_count=0, drawer_count=3)


def test_the_drawers_are_marked_and_alike_ones_share_a_page():
    found = ex.drawers(DRAWERS)
    assert [d.mark for d in found] == [ex.tr("D{number}", number=n) for n in (1, 2, 3)]
    assert all(len(d.roles) == 6 for d in found)
    kinds = ex.drawer_kinds(DRAWERS)
    assert sorted(len(kind) for kind in kinds) == [1, 2]                 # drawers 1 and 3 have the same box
    numbers = {p.role: p.number for p in ex.explode(DRAWERS)}
    parts = ex.explode_drawer(DRAWERS, found[0], numbers, "M1-D1")
    assert {p.role for p in parts} == set(found[0].roles) and all(p.number == numbers[p.role] for p in parts)
    steps = ex.drawer_steps(DRAWERS, parts, 2)
    assert len(steps) == 4 and ex.tr("{count} drawers", count=2) in steps[-1][1]


def test_the_cabinet_page_shows_a_drawer_as_one_and_each_kind_on_its_page(qt_app, tmp_path):  # noqa: F811
    from mobilya.ui.exploded_pdf import ExplodedSheet, page_parts, pages_of, write_exploded_pdf
    sheet = ExplodedSheet("Dolap 1", DRAWERS, "M1-D1")
    parts, marks, rows = page_parts(sheet)
    inside = {role for d in ex.drawers(DRAWERS) for role in d.roles}
    assert len(parts) == len(DRAWERS.parts())                           # the picture has every part
    assert len(marks) == len(rows) == len(DRAWERS.parts()) - len(inside) + 3
    pages = pages_of([sheet])
    assert len(pages) == 3 and [len(p.drawers) for p in pages] == [0, 2, 1]
    _, drawer_marks, drawer_rows = page_parts(pages[1])
    assert len(drawer_marks) == len(drawer_rows) == 6
    flat = page_parts(ExplodedSheet("Dolap 1", DRAWERS, "M1-D1", grouped=False))
    assert len(flat[1]) == len(DRAWERS.parts()) and len(pages_of([ExplodedSheet("D", DRAWERS, grouped=False)])) == 1
    target = tmp_path / "patlatilmis.pdf"
    write_exploded_pdf([sheet], target, "Deneme")
    assert target.read_bytes().count(b"/Type /Page") - target.read_bytes().count(b"/Type /Pages") == 3
