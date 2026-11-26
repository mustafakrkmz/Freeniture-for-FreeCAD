"""The kitchen's own small pictures (November 2026): the appliances of the gallery and the pull-out baskets.

Drawn like the choice tiles (``ui/choice_icons.py``: the same colours and pieces, at twice the size so they stay
sharp); ``kitchen_tiles`` makes a choice of them, each picture with its word under it and the long words as its
tooltip.
"""
from typing import Any, Callable

from mobilya.i18n import tr
from mobilya.ui.choice_icons import (
    ACCENT, DARK, FLOOR, GLASS, INK, PALE, SIZE, WOOD, WOOD_EDGE, _bar, _box, _dot, _pen, _poly,
)
from mobilya.ui.qt import QColor, QIcon, QPainter, QPixmap, QPointF, QRectF, Qt

STEEL = QColor("#c9ced5")
WHITE = QColor("#f4f6f8")
DARK_GLASS = QColor("#2b3038")
HOT = QColor("#e05a3a")
METAL = QColor("#7d8a99")
APPLIANCE_KINDS = ("fridge", "oven", "microwave", "dishwasher", "washer", "cooker", "hob", "sink", "hood")
# The word under each picture (English source, translated when shown).
SHORT = {
    ("appliance_kind", "fridge"): "Fridge", ("appliance_kind", "oven"): "Oven",
    ("appliance_kind", "microwave"): "Microwave", ("appliance_kind", "dishwasher"): "appliance|Dishwasher",
    ("appliance_kind", "washer"): "appliance|Washer", ("appliance_kind", "cooker"): "Cooker",
    ("appliance_kind", "hob"): "Hob", ("appliance_kind", "sink"): "Sink", ("appliance_kind", "hood"): "appliance|Hood",
    ("basket_place", "none"): "basket|None", ("basket_place", "bottom"): "basket|Lowest",
    ("basket_place", "every"): "basket|Every space",
}


def _appliance(kind: str) -> Callable[[QPainter], None]:
    """An appliance from the front, as the kitchen's appliance gallery shows it."""
    def draw(p: QPainter) -> None:
        if kind == "fridge":
            _box(p, QRectF(16, 1, 20, 35), WHITE, INK, 1.2)
            _bar(p, (16, 13), (36, 13), INK, 1.0)
            _bar(p, (33, 4), (33, 10), FLOOR, 1.8)
            _bar(p, (33, 16), (33, 24), FLOOR, 1.8)
        elif kind == "oven":
            _box(p, QRectF(9, 6, 34, 26), DARK, INK, 1.0)
            _bar(p, (12, 9.5), (40, 9.5), STEEL, 1.6)
            _box(p, QRectF(13, 13, 26, 15), DARK_GLASS, STEEL, 1.0)
        elif kind == "microwave":
            _box(p, QRectF(9, 11, 34, 18), DARK, INK, 1.0)
            _box(p, QRectF(12, 14, 20, 12), DARK_GLASS, STEEL, 1.0)
            for y in (16, 20, 24):
                _dot(p, 37, y, 1.1, STEEL)
        elif kind in ("dishwasher", "washer"):
            _box(p, QRectF(11, 6, 30, 30), WHITE, INK, 1.2)
            _bar(p, (11, 11), (41, 11), FLOOR, 1.0)
            _dot(p, 36, 8.5, 1.1, ACCENT)
            if kind == "washer":
                p.setPen(_pen(INK, 1.3))
                p.setBrush(GLASS)
                p.drawEllipse(QPointF(26, 23.5), 8, 8)
            else:
                _bar(p, (20, 15), (32, 15), FLOOR, 1.8)
        elif kind == "cooker":
            _box(p, QRectF(11, 6, 30, 30), STEEL, INK, 1.2)
            _box(p, QRectF(11, 3, 30, 3), DARK, INK, 0.8)
            _box(p, QRectF(14, 15, 24, 15), DARK_GLASS, INK, 0.9)
            for x in (16, 22, 30, 36):
                _dot(p, x, 10, 1.2, INK)
        elif kind == "hob":
            _box(p, QRectF(5, 9, 42, 22), DARK_GLASS, INK, 1.2)
            p.setPen(_pen(HOT, 1.3))
            p.setBrush(Qt.BrushStyle.NoBrush)
            for x, y, r in ((16, 16, 4.5), (35, 16, 3.5), (16, 25, 3.5), (35, 25, 4.5)):
                p.drawEllipse(QPointF(x, y), r, r)
        elif kind == "sink":
            _box(p, QRectF(4, 14, 44, 18), STEEL, INK, 1.2)
            _box(p, QRectF(8, 17, 20, 12), QColor("#aab2bc"), INK, 1.0)
            for y in (19, 22, 25):
                _bar(p, (32, y), (44, y), FLOOR, 1.0)
            _bar(p, (18, 14), (18, 5), INK, 1.8)
            _bar(p, (18, 5), (24, 5), INK, 1.8)
        else:                                                   # a chimney hood
            _box(p, QRectF(20, 1, 12, 20), STEEL, INK, 1.1)
            _poly(p, [(8, 30), (44, 30), (36, 21), (16, 21)], STEEL, INK, 1.2)
            _bar(p, (10, 32), (42, 32), DARK, 2.0)
    return draw


def _basket_place(where: str) -> Callable[[QPainter], None]:
    """Pull-out baskets in a cabinet behind its door: none, in the lowest space, in every space."""
    def draw(p: QPainter) -> None:
        _box(p, QRectF(10, 2, 32, 34), WOOD, WOOD_EDGE, 1.2)
        _box(p, QRectF(13, 5, 26, 28), PALE, WOOD_EDGE, 0.9)
        _bar(p, (13, 19), (39, 19), WOOD_EDGE, 1.6)
        for top in {"none": (), "bottom": (24,), "every": (10, 24)}[where]:
            _box(p, QRectF(15, top, 22, 8), QColor(0, 0, 0, 0), INK, 1.0)
            p.setPen(_pen(METAL, 0.8))
            for x in (19.5, 24, 28.5, 33):
                p.drawLine(QPointF(x, top), QPointF(x, top + 8))
    return draw


DRAWINGS: dict[tuple[str, Any], Callable[[QPainter], None]] = {
    **{("appliance_kind", kind): _appliance(kind) for kind in APPLIANCE_KINDS},
    **{("basket_place", where): _basket_place(where) for where in ("none", "bottom", "every")},
}


def short(key: str, value: Any) -> str:
    text = SHORT.get((key, value))
    return tr(text) if text else ""


def icon(key: str, value: Any) -> QIcon | None:
    draw = DRAWINGS.get((key, value))
    if draw is None:
        return None
    width, height = SIZE
    pixmap = QPixmap(width * 2, height * 2)
    pixmap.setDevicePixelRatio(2.0)
    pixmap.fill(QColor(0, 0, 0, 0))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    draw(painter)
    painter.end()
    return QIcon(pixmap)


def kitchen_tiles(key: str, items: Any, columns: int, compact: bool = False) -> Any:
    """A choice of these pictures as tiles (``fields.Segmented``), like ``choice_icons.tiles``."""
    from mobilya.ui.fields import Segmented
    result = Segmented(tiles=columns, compact=compact)
    for value, text in items:
        result.addTile(icon(key, value), short(key, value) or text, value, text)
    return result
