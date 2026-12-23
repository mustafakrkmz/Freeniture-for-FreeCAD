"""Edge band library: bands with colour and price, putting one on a part's edges, the cost per band, the window."""
import json
from dataclasses import replace

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.overrides import Override
from mobilya.errors import FurnitureError
from mobilya.services import edge_bands
from mobilya.services.edge_bands import EdgeBand
from mobilya.services.materials import Catalog, load_catalog
from mobilya.settings import PACKAGE_DIR

ANTHRACITE = EdgeBand("EB3", "Antrasit", "#3c3f44", 2.0, 22, 4.5)


def test_clicking_edges_follows_the_visible_edge_first_rule():
    assert edge_bands.toggle(0, 0, "L1") == (1, 0)
    assert edge_bands.toggle(0, 0, "L2") == (2, 0)          # the far edge of a bare side: both are banded
    assert edge_bands.toggle(1, 0, "L2") == (2, 0)
    assert edge_bands.toggle(1, 0, "L1") == (0, 0)
    assert edge_bands.toggle(2, 1, "W2") == (2, 2)
    assert edge_bands.toggle(2, 2, "W1") == (2, 1)
    assert edge_bands.edges_on(1, 2) == {"L1", "W1", "W2"}


def test_bands_are_checked_and_the_default_follows_the_thickness():
    with pytest.raises(FurnitureError):
        EdgeBand("EB9", "Kırmızı", "red").check()
    with pytest.raises(FurnitureError):
        edge_bands.checked([ANTHRACITE, replace(ANTHRACITE, name="Gri")])          # the same code twice
    white = EdgeBand("EB2", "Beyaz", thickness=2.0, default=True)
    bands = edge_bands.checked([ANTHRACITE, white, replace(white, code="EB5", default=True)])
    assert [b.default for b in bands] == [False, True, False]                        # one default per thickness
    assert edge_bands.for_part(bands, "", 2.0).code == "EB2"
    assert edge_bands.for_part(bands, "EB3", 0.8).code == "EB3"                       # its own band wins
    assert edge_bands.next_code(bands) == "EB6"


def test_a_part_takes_its_band_and_the_cut_size_follows_its_thickness():
    roles = ["shelf_01"]
    changes = edge_bands.changes(roles, ANTHRACITE, 2, 1)
    cabinet = Cabinet(shelf_count=2, overrides=tuple(Override(r, k, v) for r, k, v in changes))
    shelf = next(p for p in cabinet.parts() if p.role == "shelf_01")
    assert shelf.band_code == "EB3" and shelf.band_thickness == 2.0 and shelf.band_counts == (2, 1)
    bare = edge_bands.changes(roles, None, 0, 0)
    assert ("shelf_01", "band", None) in bare and ("shelf_01", "band_long", 0) in bare


def test_the_cost_has_a_line_per_band_with_its_price():
    from mobilya.services.costing import estimate
    from mobilya.services.cutlist import CutlistRow
    from mobilya.services.nesting import NestingResult
    rows = [CutlistRow("Raf", 1, 1000, 500, 18, "Suntalam", band_length=1, band_thickness=2.0, band_code="EB3"),
            CutlistRow("Yan", 1, 1000, 500, 18, "Suntalam", band_length=1, band_thickness=0.8)]
    catalog = Catalog(edge_bands=[ANTHRACITE, EdgeBand("EB1", "Beyaz", default=True, price=1.0)])
    lines = [line for line in estimate(rows, NestingResult([], []), [], catalog).lines
             if line.key[0] == "band"]
    assert [(line.key, line.unit_price) for line in lines] == [(("band", 0.8, "EB1"), 1.0), (("band", 2.0, "EB3"), 4.5)]
    assert "Antrasit 2 mm" in lines[1].description and lines[1].quantity == 1.1


def test_the_users_band_list_is_saved_and_replaces_the_shipped_one(tmp_path):
    shipped = load_catalog(PACKAGE_DIR / "data" / "materials.json")
    assert {b.code for b in shipped.edge_bands} >= {"EB1", "EB2"}
    local = tmp_path / "materials.json"
    local.write_text(json.dumps(Catalog(edge_bands=[ANTHRACITE]).to_json()), encoding="utf-8")
    assert load_catalog(PACKAGE_DIR / "data" / "materials.json", local).edge_bands == [ANTHRACITE.check()]


class _Controller:
    def __init__(self):
        self.catalog = Catalog(edge_bands=[EdgeBand("EB1", "Beyaz", default=True), ANTHRACITE])
        self.changes = []

    def _selected_model(self):
        return {"label": "Alt dolap", "parameters": {"shelf_count": 2}}

    def set_catalog(self, catalog):
        self.catalog = catalog

    def change_parts(self, changes, title="Change part"):
        self.changes.append((changes, title))
        return True


def test_the_window_puts_the_chosen_band_on_the_clicked_edges(qtbot_free_app):
    """November 2026: the band shelf and every part's four edges in a table; the changes wait for one Apply."""
    from mobilya.ui.edge_band_dialog import EDGE_COLUMNS, EdgeBandDialog
    controller = _Controller()
    dialog = EdgeBandDialog(controller)
    page = dialog.page
    roles = [page.parts.item(i, 0).data(256) for i in range(page.parts.rowCount())]
    assert "shelf_01" in roles and page.shelf.count() == 2
    page.select_roles(["shelf_01"])
    page.select_same_kind()
    assert set(page.chosen_roles()) == {"shelf_01", "shelf_02"}
    page.choose_band("EB3")
    page.set_counts(0, 0)
    page.click_edge("L1")
    page.click_edge("W2")
    assert page.diagram.on == {"L1", "W1", "W2"} and page.diagram.color == "#3c3f44"
    assert set(page.pending) == {"shelf_01", "shelf_02"} and not controller.changes        # waiting, marked
    assert page.parts.item(roles.index("shelf_01"), 0).text().startswith("●")
    # a click on an edge cell of the table: that part only
    column = next(c for c, edge in EDGE_COLUMNS.items() if edge == "L1")
    before = page.state("bottom")
    page._cell_clicked(roles.index("bottom"), column)
    assert page.state("bottom") == (0, 0, None) and "bottom" in page.pending       # its front edge bared
    page._cell_clicked(roles.index("bottom"), column)
    assert before[2] == "EB1" and page.state("bottom") == (1, 0, "EB3")    # banded again with the chosen band
    assert page.apply_button.isEnabled()
    assert page.apply()
    changes, title = controller.changes[-1]
    assert title == "Edge bands" and ("shelf_02", "band", "EB3") in changes and ("shelf_01", "band_short", 2) in changes
    assert ("bottom", "band", "EB3") in changes
    assert len(controller.changes) == 1 and not page.pending                # one Undo step
    assert page.add_band()                              # a new band, coloured, kept with the catalogue at once
    assert page.set_color("#aa0000")
    assert controller.catalog.edge_bands[-1].color == "#aa0000" and controller.catalog.edge_bands[-1].code == "EB4"
    page.band_name.setText("Kırmızı")
    page._band_edited()
    assert controller.catalog.edge_bands[-1].name == "Kırmızı"
    assert controller.catalog.edge_bands[-1].thickness == 2.0          # of the chosen band's kind (Antrasit 2 mm)
    page.band_default.setChecked(True)
    assert [b.code for b in controller.catalog.edge_bands if b.default] == ["EB1", "EB4"]
    from mobilya import i18n
    page.band_thickness.setCurrentText(i18n.number(0.8))
    page._band_edited()                                 # the default of 0.8 mm now: the white one gives it up
    assert [b.code for b in controller.catalog.edge_bands if b.default] == ["EB4"]
    assert page.remove_band() and len(controller.catalog.edge_bands) == 2
    page.pending.clear()
    dialog.close()


def test_the_page_drops_the_waiting_changes_and_asks_before_another_cabinet(qtbot_free_app):
    from mobilya.ui.edge_band_dialog import EdgeBandPage
    controller = _Controller()
    page = EdgeBandPage(controller, roles=("shelf_01",))
    assert page.chosen_roles() == ["shelf_01"]
    page.choose_band("EB3")                             # a band clicked: the chosen part takes it
    assert page.state("shelf_01")[2] == "EB3" and "shelf_01" in page.pending
    page.select_roles(["top"])                          # the band stays the brush: choosing a part keeps it
    assert page.band_code() == "EB3"
    long_count, short_count, own = page.state("top")
    page.toggle_edge("top", "W2")                       # an edge taken off: the part keeps its own band
    assert page.state("top")[2] == own and page.state("top")[1] == short_count - 1
    page.select_roles(["shelf_01"])
    page.set_counts(0, 0)
    assert page.state("shelf_01") == (0, 0, None)
    page.drop_pending()
    assert not page.pending and not page.apply()
    page.close()


@pytest.fixture
def qtbot_free_app():
    from mobilya.ui.qt import QApplication
    return QApplication.instance() or QApplication([])


def test_the_banded_edges_are_found_on_the_faces_of_the_board():
    """3D colours: a shelf banded on its front edge shows the band on its Y- face only, all four: on Y± and X±."""
    cabinet = Cabinet(shelf_count=1, overrides=tuple(Override(r, k, v) for r, k, v in
                                                     edge_bands.changes(["shelf_01"], ANTHRACITE, 1, 0)))
    shelf = next(p for p in cabinet.parts() if p.role == "shelf_01")
    assert edge_bands.banded_faces(shelf) == {"Y-": "EB3"}
    both = replace(shelf, band_edges=(("X", 2), ("Y", 2)))
    assert set(edge_bands.banded_faces(both)) == {"Y-", "Y+", "X-", "X+"}
    assert edge_bands.shown_color("#3c3f44", (0.97, 0.73, 0.42)) == pytest.approx((60 / 255, 63 / 255, 68 / 255))
    white = edge_bands.shown_color("#f4f4f2", (0.96, 0.95, 0.92))            # white on a white front: darker
    assert all(c < 0.7 for c in white)


def test_the_faces_are_coloured_where_they_lie(monkeypatch):
    from types import SimpleNamespace as Box
    from mobilya.cad import edge_colors
    monkeypatch.setattr(edge_colors, "_BANDS", [ANTHRACITE])
    whole = Box(XMin=0, XMax=500, YMin=0, YMax=300, ZMin=0, ZMax=18)

    def face(**bounds):
        return Box(BoundBox=Box(**{**whole.__dict__, **bounds}))
    shape = Box(BoundBox=whole, Faces=[face(XMax=0), face(YMax=0), face(YMin=300), face(ZMax=0),
                                       face(XMin=100, XMax=105, YMin=100, YMax=105)])           # last: a hole's wall
    colors = edge_colors.face_colors(shape, {"Y-": "EB3"}, (1.0, 0.5, 0.2, 0.0), 2.0)
    assert colors[1] == pytest.approx((60 / 255, 63 / 255, 68 / 255))
    assert colors[0] == colors[2] == colors[3] == colors[4] == (1.0, 0.5, 0.2)


def test_a_bound_board_keeps_its_own_fields_beside_the_cabinet_parts_ones():
    """A field added to CabinetPart (the edge band's code) must not shift a bound board's banded faces and shape."""
    from mobilya.domain.bound.joints import board_part
    part = board_part("bound_1_01", "Raf", (0, 0, 0), (600, 400, 18), 2, "MDF", 0.8, ("Y-",), {"kind": "box"},
                      ("a1",))
    assert (part.banded, part.band_tags, part.band_code) == (("Y-",), ("a1",), "")
    assert part.shape_json == '{"kind": "box"}'


def test_the_cut_list_csv_and_the_labels_carry_the_band_code_and_a_shape(tmp_path):
    """The generic, Excel and optimiser files give the band's code (the default band's for a part on it) and, for a
    board cut to a shape, its corners and the true length of every edge (a banded one marked *); labels show it."""
    import csv
    from types import SimpleNamespace
    from mobilya.services.cutlist import CutlistRow, export_csv
    from mobilya.services.labels import cabinet_labels
    bands = [EdgeBand("EB1", "Beyaz", "#ffffff", 0.8, default=True), EdgeBand("EB3", "Antrasit", "#3c3f44", 0.8)]
    catalog = SimpleNamespace(edge_bands=bands, sheet_for=lambda *_: SimpleNamespace(grain=False))
    rows = [CutlistRow("Raf", 1, 600, 400, 18, "MDF", "A", 1, 0, "", 0.8, "shelf", part_id="P-1"),
            CutlistRow("Bölme", 1, 1600, 600, 18, "MDF", "", 1, 0, "", 0.8, "bound_1_01", "bound", 0, "P-2",
                       shape="trapezoid", outline=((0, 0), (1600, 0), (1000, 600), (0, 600)),
                       outline_bands=(False, True, False, False), band_code="EB3"),
            CutlistRow("Arkalık", 1, 600, 400, 8, "HDF", "A", part_id="P-3")]
    path = export_csv(rows, tmp_path / "liste.csv", catalog=catalog)
    with open(path, encoding="utf-8-sig") as stream:
        found = list(csv.DictReader(stream, delimiter=";"))
    assert [r["band_code"] for r in found] == ["EB1", "EB3", ""]
    assert found[1]["outline"] == "0/0 1600/0 1000/600 0/600" and found[1]["edge_lengths"] == "1600 848.5* 1000 600"
    assert found[0]["outline"] == "" and found[0]["edge_lengths"] == ""
    excel = export_csv(rows, tmp_path / "excel.csv", "excel", "tr", catalog)
    assert "848,5*" in open(excel, encoding="utf-8-sig").read()
    optimizer = export_csv(rows, tmp_path / "opt.csv", "optimizer", catalog=catalog)
    with open(optimizer, encoding="utf-8") as stream:
        assert [r["EdgeBand"] for r in csv.DictReader(stream)] == ["EB1", "EB3", ""]
    labels = cabinet_labels(rows, "Proje", bands)
    assert [label.band_code for label in labels] == ["EB1", "EB3", ""]
    assert labels[1].material_text.endswith("EB3") and "EB" not in labels[2].material_text


class _Project(_Controller):
    """Two cabinets, the first selected and hung; the changes are really made."""
    def __init__(self):
        super().__init__()
        own = [Override("shelf_01", "band", "EB3"), Override("shelf_01", "band_thickness", 2.0)]
        self.project = {"cabinets": [
            {"name": "C1", "label": "Üst", "parameters": {"shelf_count": 2}, "placement": {"z": 1400.0}},
            {"name": "C2", "label": "Alt", "parameters": {"shelf_count": 2, "overrides": tuple(own)}}]}

    def _selected_model(self):
        return self.project["cabinets"][0]

    def change_parts(self, changes, title="Change part"):
        return self.change_parts_of("C1", changes, title)

    def change_parts_of(self, name, changes, title="Change part"):
        from mobilya.domain.overrides import replaced
        self.changes.append((name, changes))
        parameters = next(m for m in self.project["cabinets"] if m["name"] == name)["parameters"]
        for change in changes:
            parameters["overrides"] = replaced(parameters.get("overrides", ()), *change)
        return True


def test_a_band_used_in_another_cabinet_follows_its_thickness_and_can_be_removed(qtbot_free_app):
    """December 2026: the parts of every cabinet follow a band whose thickness changes; removing a used band asks, and
    its parts go back to the rule's band."""
    from mobilya import i18n
    from mobilya.ui.edge_band_dialog import EdgeBandPage
    controller = _Project()
    page = EdgeBandPage(controller)
    hung = Cabinet(shelf_count=2).placed(1400.0)
    side = next(p for p in hung.parts() if p.role == "left")
    assert page.state("left")[:2] == side.band_counts                      # as it hangs, not as if it stood
    page.edit_button.setChecked(True)
    page.select_roles(["shelf_02"])
    page.choose_band("EB3")
    assert not page.pending                                                # editing the list touches no part
    page.band_thickness.setCurrentText(i18n.number(1.0))
    page._band_edited()
    other = Cabinet.of(controller.project["cabinets"][1]["parameters"])
    assert next(p for p in other.parts() if p.role == "shelf_01").band_thickness == 1.0
    asked = []
    assert not page.remove_band(lambda text: asked.append(text)) and asked
    assert page.remove_band(lambda text: True)
    other = Cabinet.of(controller.project["cabinets"][1]["parameters"])
    shelf = next(p for p in other.parts() if p.role == "shelf_01")
    assert shelf.band_code == "" and shelf.band_thickness == 0.8
    assert not page.remove_band(lambda text: True) and len(controller.catalog.edge_bands) == 1     # the last one stays
    assert "2" in page.missing_text.text()                                 # the fronts' 2 mm band is in no list
    page.close()


def test_the_banding_list_tells_two_bands_of_one_thickness_apart(tmp_path):
    from mobilya.services.cutlist import CutlistRow, band_summary, export_band_csv
    bands = [EdgeBand("EB2", "Beyaz", thickness=2.0, default=True), ANTHRACITE]
    rows = [CutlistRow("Kapak", 1, 700, 400, 18, "MDF", band_length=2, band_width=2, band_thickness=2.0),
            CutlistRow("Kapak 2", 1, 700, 400, 18, "MDF", band_length=2, band_thickness=2.0, band_code="EB3")]
    assert {(t.code, t.edges) for t in band_summary(rows, bands)} == {("EB2", 4), ("EB3", 2)}
    export_band_csv(rows, tmp_path / "b.csv", bands)
    text = (tmp_path / "b.csv").read_text(encoding="utf-8-sig")
    assert "EB3;" in text and "PVC 2 mm" in text
