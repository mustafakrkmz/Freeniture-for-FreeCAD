"""Real FreeCAD (Qt 5): a hidden form row takes no room and comes back in its place; the shelves between stacked
drawers are built as fixed boards or left out, and kept through save and reopen."""
import itertools

import pytest

from mobilya.domain.cabinet import Cabinet

pytestmark = pytest.mark.integration
STACKED = dict(width=800, height=720, depth=560, plinth_height=100, shelf_count=2, door_count=0,
               gap_drawers=(1001, 1002, 1003), gap_drawer_front="overlay")


def test_hidden_rows_of_the_cabinet_form_take_no_room():
    from mobilya.ui.cabinet_form import CabinetForm
    from mobilya.ui.fields import set_row_visible
    from mobilya.ui.qt import QFormLayout, QLabel, QWidget
    host, short = QWidget(), QWidget()
    form, two = QFormLayout(host), QFormLayout(short)
    fields = []
    for i in range(12):
        field = QLabel(f"field {i}")
        form.addRow(QLabel(f"label {i}"), field)
        fields.append(field)
    for i in (0, 11):
        two.addRow(QLabel(f"label {i}"), QLabel(f"field {i}"))
    for field in fields[1:11]:
        set_row_visible(form, field, False)
    form.invalidate()
    assert host.sizeHint().height() == short.sizeHint().height()
    set_row_visible(form, fields[5], True)
    assert form.getWidgetPosition(fields[5])[0] == 5 and form.labelForField(fields[5]).text() == "label 5"
    cabinet_form = CabinetForm(["Suntalam"])
    cabinet_form.set_spec(Cabinet(**STACKED))
    assert cabinet_form.row_visible("drawer_shelves") and not cabinet_form.row_visible("door_style")
    cabinet_form.set_spec(Cabinet(door_count=2))
    assert cabinet_form.row_visible("door_style") and not cabinet_form.row_visible("drawer_shelves")


def test_the_shelves_between_stacked_drawers_in_freecad(cad, tmp_path):
    import FreeCAD
    doc = cad.new_project()
    fixed = cad.create_cabinet(doc, Cabinet(**STACKED))["name"]
    gone = cad.create_cabinet(doc, Cabinet(**STACKED, drawer_shelves="none"), None,
                              {"x": 1000, "y": 0, "z": 0, "rotation": 0})["name"]
    for name, shelves in ((fixed, {"shelf_01", "shelf_02"}), (gone, set())):
        model = cad.inspect_cabinet(doc, name)
        roles = {p["role"] for p in model["parts"]}
        assert {r for r in roles if r.startswith("shelf_")} == shelves
        assert {"drawer_11_face", "drawer_12_face", "drawer_13_face"} <= roles
        assert all(p["valid"] and p["solid_count"] == 1 for p in model["parts"])
        root = FreeCAD.getDocument(doc).getObject(name)
        boards = [o for o in root.Group if hasattr(o, "Shape") and getattr(o, "FurnitureRole", "") and
                  "FittingKind" not in o.PropertiesList and not o.Shape.isNull()]
        met = [(a.FurnitureRole, b.FurnitureRole) for a, b in itertools.combinations(boards, 2)
               if a.Shape.BoundBox.intersect(b.Shape.BoundBox) and a.Shape.common(b.Shape).Volume > 1.0]
        assert met == [], name
    path = tmp_path / "drawers.FCStd"
    cad.save_document(doc, path)
    reopened = cad.reopen_document(doc, path)
    assert Cabinet(**cad.inspect_cabinet(reopened, gone)["parameters"]).drawer_shelves == "none"
