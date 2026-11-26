"""The names in the room plan never overlap each other (stage K drawing polish)."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.kitchen import row_of
from mobilya.services.kitchen import TEMPLATES, kitchen_template
from mobilya.ui.qt import QApplication, QImage, QPainter, QPolygonF, QRectF, QTransform
from mobilya.ui.drawings import _font, _Frame
from mobilya.ui.room_drawings import plan_extent, plan_label
from tests.kitchen_fakes import _model


@pytest.fixture(scope="module")
def qt_app():
    return QApplication.instance() or QApplication([])


def _boxes(models, painter):
    x0, x1, y0, y1 = plan_extent(None, models)
    frame = _Frame(QRectF(0, 0, 1000, 700), (x0, x1), (y0, y1), None)
    _font(painter, 6.5)
    boxes = []
    for model in models:
        spec = Cabinet(**model["parameters"])
        found = plan_label(frame, model, spec, painter.fontMetrics(), row_of(model) == "wall")
        if found:
            anchor, angle, box, text = found
            turn = QTransform().translate(anchor.x(), anchor.y()).rotate(angle)
            boxes.append((text, turn.map(QPolygonF(box))))
    return boxes


@pytest.mark.parametrize("key", TEMPLATES)
def test_plan_labels_do_not_overlap(qt_app, key):
    room, units = kitchen_template(key)
    models = [_model(f"Cabinet{i:03d}", Cabinet(**u["spec"]), u.get("label") or f"U{i}", u["placement"])
              for i, u in enumerate(units)]
    image = QImage(1000, 700, QImage.Format.Format_ARGB32)
    painter = QPainter(image)
    try:
        boxes = _boxes(models, painter)
    finally:
        painter.end()
    assert len(boxes) == len(models)
    for i, (text_a, a) in enumerate(boxes):
        for text_b, b in boxes[i + 1:]:
            assert a.intersected(b).boundingRect().width() < 0.5, (key, text_a, text_b)
