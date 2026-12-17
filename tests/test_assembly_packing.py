"""November 2026: the assembly guide shows where each board of a step is packed (its package, its layer, its place
from above), packed as the packing tab packs the whole project; the connectors are drawn as they look."""
from dataclasses import asdict, replace

import pytest

from mobilya.domain.packing import PackingOptions, pack, pieces_from_cabinet
from mobilya.domain.presets import PRESETS_BY_KEY
from mobilya.services import assembly_packing
from mobilya.services.assembly import glyph_of, guide


def _models(*keys):
    return [{"name": f"M{index}", "label": f"Dolap {index}", "parameters": asdict(PRESETS_BY_KEY[key].cabinet())}
            for index, key in enumerate(keys, 1)]


def test_the_saved_choices_of_the_packing_tab_become_its_options():
    saved = {"max_length": 2000, "max_width": 900, "max_height": 200, "max_weight": 25, "padding": 5,
             "keep_cabinets_apart": False, "fronts_apart": True, "allow_turning": False, "method": "count",
             "box_count": 3, "box_weight": 40}
    options = assembly_packing.options_from(saved, [["M1:door_1", "M1:door_2"]])
    assert options == PackingOptions(2000.0, 900.0, 200.0, 25.0, 5.0, False, True, False, box_count=3,
                                     together=(("M1:door_1", "M1:door_2"),))
    assert assembly_packing.options_from({}) == PackingOptions(single_box=True)      # as the packing tab
    assert assembly_packing.options_from({"method": "single"}).single_box
    assert assembly_packing.options_from({"method": "weight", "box_weight": 20}).box_weight == 20.0
    assert assembly_packing.options_from({"method": "limits", "max_length": "x", "padding": -1}) == PackingOptions()


def test_every_board_has_its_package_layer_and_place():
    models = _models("kitchen_combo_base", "wardrobe")
    plan = assembly_packing.project_plan(models, {"method": "limits"})
    for model in models:
        places = assembly_packing.places(plan, model["name"])
        cabinet = PRESETS_BY_KEY["kitchen_combo_base" if model["name"] == "M1" else "wardrobe"].cabinet()
        boards = {p.id.split(":", 1)[1] for p in pieces_from_cabinet(cabinet, model["label"], model["name"])}
        unpacked = {u.piece.id.split(":", 1)[1] for u in plan.unpacked if u.piece.id.startswith(model["name"] + ":")}
        assert set(places) == boards - unpacked
        for place in places.values():
            assert 1 <= place.package <= place.packages == len(plan.packages)
            assert 1 <= place.layer <= place.layers and 1 <= place.slot <= place.pieces
            x, y, w, d = place.rect
            assert -1e-6 <= x and x + w <= place.footprint[0] + 1e-6 and -1e-6 <= y and y + d <= place.footprint[1] + 1e-6
            assert model["label"] in place.cabinets


def test_the_numbers_follow_the_plan_of_the_packing_tab():
    models = _models("kitchen_base")
    options = assembly_packing.options_from({"method": "single"})
    cabinet = PRESETS_BY_KEY["kitchen_base"].cabinet()
    plan = pack(pieces_from_cabinet(cabinet, "Dolap 1", "M1"), options)
    assert assembly_packing.project_plan(models, {"method": "single"}) == plan
    places = assembly_packing.places(plan, "M1")
    assert {p.package for p in places.values()} == {1} and all(p.packages == 1 for p in places.values())
    assert assembly_packing.places(None, "M1") == {} and assembly_packing.project_plan([]) is None


def test_the_guide_knows_the_packages_of_its_boards():
    cabinet = PRESETS_BY_KEY["kitchen_base"].cabinet()
    plain = guide(cabinet, "Dolap 1")
    assert plain.pack_of("left") is None and plain.packages == ()
    places = assembly_packing.places(assembly_packing.project_plan(_models("kitchen_base")), "M1")
    packed = replace(plain, packing=tuple(places.items()))
    assert packed.pack_of("left") == places["left"] and packed.packages == tuple(sorted({p.package for p in
                                                                                         places.values()}))


def test_the_connectors_have_pictures_of_their_own():
    assert glyph_of("minifix15") == "cam" and glyph_of("dowel_8x30") == "dowel"
    assert glyph_of("angle_connector_zamak") == "angle" and glyph_of("rafix_20_housing") == "rafix"
    assert glyph_of("rafix_20_bolt") == "screw" and glyph_of("insert_m8") == "insert"
    assert glyph_of("lamello:186310") == "cabineo" and glyph_of("lamello:186350S") == "cap"
    assert glyph_of("lamello:186371") == "insert" and glyph_of("lamello:186382") == "screw"


@pytest.mark.parametrize("glyph", ["cam", "cabineo", "dowel", "confirmat", "screw", "cap", "angle", "rafix",
                                   "insert", "pin"])
def test_every_connector_picture_is_drawn(qt_app, glyph):
    from mobilya.ui.assembly_pdf import paint_glyph
    from mobilya.ui.qt import QColor, QImage, QPainter, QRectF
    image = QImage(60, 60, QImage.Format.Format_ARGB32)
    image.fill(QColor("#ffffff"))
    painter = QPainter(image)
    paint_glyph(painter, QRectF(0, 0, 60, 60), glyph)
    painter.end()
    inked = sum(1 for x in range(0, 60, 2) for y in range(0, 60, 2) if image.pixelColor(x, y).lightness() < 200)
    assert inked > 20


def test_a_step_and_the_parts_list_show_the_packages(qt_app):
    from mobilya.i18n import tr
    from mobilya.ui import assembly_pdf as ap
    from mobilya.ui.qt import QColor, QImage, QPainter, QRectF
    cabinet = PRESETS_BY_KEY["kitchen_combo_base"].cabinet()
    places = assembly_packing.places(assembly_packing.project_plan(_models("kitchen_combo_base")), "M1")
    packed = replace(guide(cabinet, "Dolap 1"), packing=tuple(places.items()))
    step = next(s for s in packed.sequence() if s.stage == "sides")
    image = QImage(int(ap._mm(210)), int(ap._mm(150)), QImage.Format.Format_ARGB32)
    image.fill(QColor("#ffffff"))
    painter = QPainter(image)
    drawn = ap.paint_step(painter, QRectF(0, 0, image.width(), image.height()), packed, step)
    ap.paint_parts(painter, QRectF(0, 0, image.width(), image.height()), packed)
    painter.end()
    assert drawn["packed"] > 0
    plain = ap.paint_step(QPainter(image), QRectF(0, 0, image.width(), image.height()),
                          guide(cabinet, "Dolap 1"), step)
    assert plain["packed"] == 0
    words = ap.pack_words(places["left"])
    assert words == tr("Package {package} of {packages} · layer {layer} of {layers}", package=places["left"].package,
                       packages=places["left"].packages, layer=places["left"].layer, layers=places["left"].layers)


@pytest.fixture
def qt_app():
    from mobilya.ui.qt import QApplication
    return QApplication.instance() or QApplication([])


def test_the_tab_packs_as_the_packing_tab_chose(qt_app, tmp_path):
    from mobilya.settings import Settings
    from mobilya.ui.app import MobilyaApp
    from tests.kitchen_fakes import MemoryCad
    w = MobilyaApp(Settings(output_dir=tmp_path / "out", data_dir=tmp_path / "data"), cad=MemoryCad())
    try:
        w.new_project()
        w.create_cabinet()
        w.prefs.set("packing_options", {"method": "single"})
        model = w.assembly.model()
        found = w.assembly.guide_of(model)
        assert found.packing and found.packages == (1,)            # one box: every board in package 1
        w.prefs.set("packing_options", {"method": "limits", "max_height": 60, "max_weight": 10})
        assert len(w.assembly.guide_of(model).packages) > 1
    finally:
        w._catalog_dirty = False
        for widget in (w.panel, w.outputs):
            widget.close()
            widget.deleteLater()
