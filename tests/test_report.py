import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path

import pytest
from mobilya.ui.qt import QRectF
from mobilya.ui.qt import QColor, QImage, QPainter
from mobilya.ui.qt import QApplication

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.presets import PRESETS
from mobilya.errors import FurnitureError
from mobilya.services.materials import load_catalog
from mobilya.services.project import analyze
from mobilya.ui.drawings import paint_cabinet, paint_sheet
from mobilya.ui.report import money, write_pdf
from tests.helpers import ROOT_CATALOG, model_at


@pytest.fixture(scope="module")
def qt_app():
    return QApplication.instance() or QApplication([])


def painted(width, height, paint):
    image = QImage(width, height, QImage.Format.Format_ARGB32)
    image.fill(QColor("white"))
    painter = QPainter(image)
    paint(painter)
    painter.end()
    # Something other than the white background must have been drawn.
    return sum(1 for x in range(0, width, 7) for y in range(0, height, 7) if image.pixelColor(x, y) != QColor("white"))


@pytest.mark.parametrize("preset", PRESETS, ids=lambda p: p.key)
def test_every_preset_draws(qt_app, preset):
    for fronts in (True, False):
        assert painted(800, 400, lambda p: paint_cabinet(p, QRectF(0, 0, 800, 400), preset.cabinet(), fronts)) > 50


def test_money_uses_turkish_separators():
    assert money(1234567.891) == "1.234.567,89"


def test_pdf_report_written_once(qt_app, tmp_path):
    models = [model_at(Cabinet(door_count=2), 0, label="Dolap 1"),
              model_at(Cabinet(width=450, height=500, depth=400, shelf_count=0, drawer_count=3), 800, label="Komodin")]
    analysis = analyze(models, load_catalog(ROOT_CATALOG))
    layout = analysis.nesting.layouts[0]
    assert painted(700, 560, lambda p: paint_sheet(p, QRectF(0, 0, 700, 560), layout, "Levha")) > 50
    target = tmp_path / "rapor.pdf"
    write_pdf(analysis, {"label": "Test Projesi", "file": ""}, target)
    data = target.read_bytes()
    assert data.startswith(b"%PDF") and len(data) > 20000
    assert not [p for p in tmp_path.iterdir() if p.name.startswith(".")], "temporary file left behind"
    with pytest.raises(FurnitureError, match="zaten var"):
        write_pdf(analysis, {"label": "Test"}, target)
    assert target.read_bytes() == data
    with pytest.raises(FurnitureError):
        write_pdf(analysis, {}, Path("relative.pdf"))


def test_drawing_scale_is_a_true_standard_scale():
    from mobilya.ui.drawing_pdf import choose_scale, view_area
    area = (view_area().width(), view_area().height())
    assert choose_scale(Cabinet(), *area) == 10
    assert choose_scale(PRESETS[6].cabinet(), *area) in (15, 20)   # 2200 mm wardrobe
    assert choose_scale(Cabinet(width=300, height=300, depth=300, shelf_count=1), *area) == 5


def test_drawing_pdf_refuses_overwrite(qt_app, tmp_path):
    from mobilya.ui.drawing_pdf import DrawingSheet, write_drawing_pdf
    target = tmp_path / "c.pdf"
    write_drawing_pdf([DrawingSheet("A", preset.cabinet()) for preset in PRESETS], target, "Proje")
    data = target.read_bytes()
    with pytest.raises(FurnitureError, match="zaten var"):
        write_drawing_pdf([DrawingSheet("A", Cabinet())], target)
    assert target.read_bytes() == data
    with pytest.raises(FurnitureError, match="Çizilecek"):
        write_drawing_pdf([], tmp_path / "bos.pdf")
