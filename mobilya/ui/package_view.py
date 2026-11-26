"""How to make a package, seen in 3D (November 2026): the boards of one package in a slanted view from above, its
layers pulled apart like an exploded view (the slider closes them again), every board numbered as in the list beside
it, the fronts blue. Drawn with QPainter: no 3D view needed. The order to lay them is the numbers', bottom to top."""
import math
from typing import Any

from mobilya.i18n import tr
from .qt import QColor, QPainter, QPen, QPointF, QPolygonF, QSizePolicy, Qt, QWidget, Signal

BOARD = (QColor("#e8d3a8"), QColor("#d4b886"), QColor("#c2a372"))        # top, left and right faces
FRONT = (QColor("#bcd4ee"), QColor("#9cbde3"), QColor("#86abd6"))
CHOSEN = (QColor("#f6c38b"), QColor("#eaa863"), QColor("#dc944c"))
EDGE = QColor("#5b4a33")
COS, SIN = math.cos(math.radians(30)), math.sin(math.radians(30))


class PackageView(QWidget):
    """``picked(index)``: a board clicked (its index in the package's ``placed``)."""
    picked = Signal(int)

    def __init__(self) -> None:
        super().__init__()
        self.setMinimumSize(320, 260)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.package: Any = None
        self.explode = 0.6               # 0: the package as packed, 1: the layers far apart
        self.chosen = -1
        self.flipped = False             # November 2026: the package turned over: seen from below
        self._faces: list[tuple[int, QPolygonF]] = []

    def set_package(self, package: Any) -> None:
        self.package, self.chosen = package, -1
        self.update()

    def set_explode(self, share: float) -> None:
        self.explode = max(0.0, min(1.0, share))
        self.update()

    def set_flipped(self, flipped: bool) -> None:
        self.flipped = bool(flipped)
        self.update()

    def choose(self, index: int) -> None:
        self.chosen = index
        self.update()

    # ------------------------------------------------------------------ geometry
    def _boxes(self) -> list[tuple[int, tuple[float, float, float], tuple[float, float, float]]]:
        """(index, corner, size) of every board, its layer lifted by the explode share."""
        placed = self.package.placed
        levels = sorted({round(p.z, 1) for p in placed})
        lift = max(self.package.inner[0], self.package.inner[1]) * 0.18 * self.explode
        result = []
        for index, item in enumerate(placed):
            layer = levels.index(round(item.z, 1))
            result.append((index, (item.x, item.y, item.z + layer * lift), item.size))
        if self.flipped:                 # turned over about its length: the bottom up, the back to the front
            top = max(z + sz for _, (_, _, z), (_, _, sz) in result)
            deep = max(y + sy for _, (_, y, _), (_, sy, _) in result)
            result = [(index, (x, deep - y - sy, top - z - sz), (sx, sy, sz))
                      for index, (x, y, z), (sx, sy, sz) in result]
        return result

    @staticmethod
    def _iso(x: float, y: float, z: float) -> tuple[float, float]:
        return (x - y) * COS, -z + (x + y) * SIN

    def _transform(self, boxes) -> tuple[float, float, float]:
        points = [self._iso(x + dx, y + dy, z + dz) for _, (x, y, z), (sx, sy, sz) in boxes
                  for dx in (0, sx) for dy in (0, sy) for dz in (0, sz)]
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        width, height = max(max(xs) - min(xs), 1.0), max(max(ys) - min(ys), 1.0)
        scale = min((self.width() - 30) / width, (self.height() - 30) / height)
        return scale, (self.width() - width * scale) / 2 - min(xs) * scale, \
            (self.height() - height * scale) / 2 - min(ys) * scale

    # ------------------------------------------------------------------ drawing
    def paintEvent(self, _event: Any) -> None:  # noqa: N802 - Qt API
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._faces = []
        if self.package is None or not self.package.placed:
            painter.setPen(QColor("#6b7a8c"))
            painter.drawText(self.rect(), int(Qt.AlignmentFlag.AlignCenter), tr("Choose a package to see it."))
            painter.end()
            return
        boxes = self._boxes()
        scale, ox, oy = self._transform(boxes)

        def point(x: float, y: float, z: float) -> QPointF:
            u, v = self._iso(x, y, z)
            return QPointF(ox + u * scale, oy + v * scale)

        # Far boards first: the ones nearer and higher are drawn over them.
        for index, (x, y, z), (sx, sy, sz) in sorted(boxes, key=lambda b: (b[1][2], b[1][0] + b[1][1])):
            piece = self.package.placed[index].piece
            colours = CHOSEN if index == self.chosen else FRONT if piece.fragile else BOARD
            top = QPolygonF([point(x, y, z + sz), point(x + sx, y, z + sz), point(x + sx, y + sy, z + sz),
                             point(x, y + sy, z + sz)])
            left = QPolygonF([point(x, y + sy, z), point(x + sx, y + sy, z), point(x + sx, y + sy, z + sz),
                              point(x, y + sy, z + sz)])
            right = QPolygonF([point(x + sx, y, z), point(x + sx, y + sy, z), point(x + sx, y + sy, z + sz),
                               point(x + sx, y, z + sz)])
            painter.setPen(QPen(EDGE, 0.8))
            for face, colour in ((left, colours[1]), (right, colours[2]), (top, colours[0])):
                painter.setBrush(colour)
                painter.drawPolygon(face)
            self._faces.append((index, top))
            centre = point(x + sx / 2, y + sy / 2, z + sz)
            if min(sx, sy) * scale > 18:
                painter.setPen(EDGE)
                painter.drawText(QPointF(centre.x() - 6, centre.y() + 4), str(index + 1))
        painter.end()

    def mousePressEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        position = event.position() if hasattr(event, "position") else event.pos()
        for index, face in reversed(self._faces):         # the last drawn lies on top
            if face.containsPoint(QPointF(position.x(), position.y()), Qt.FillRule.OddEvenFill):
                self.choose(index)
                self.picked.emit(index)
                return


__all__ = ["PackageView"]
