"""The bends of a cabinet on a cube (November 2026): one window, the cabinet as a box to turn with the mouse, its
twelve edges to click.

``CubeView`` draws the cabinet's box in its own proportions, turned as the user drags it; a bent edge is drawn round
(a strip of the arc's colour between its faces, the faces' corners rounded there) with its radius beside it. A click
on an edge chooses it (``edge_clicked``). ``BendDialog`` puts the cube beside the chosen edge's settings: bent or not,
the radius, the board that bends, where the bend ends (at the arc, a measure further, or as far as the board it
replaces), how the run meets the next board, formers under the arc and a lining inside it; the kerfs for the whole
cabinet (``KerfDialog``). Every change is checked against the cabinet as a whole (``check``: the reason it would be
refused, or ""); OK gives the bends (``bends()``) and the kerfs (``kerf``). Pure Qt and the bend rules: the app
applies the result as one Undo step.
"""
import math
from typing import Any, Callable

from mobilya.domain import bends as B
from mobilya.i18n import tr
from .fields import NumberBox, NumberField
from .qt import (
    QBrush, QCheckBox, QColor, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QPainter,
    QPainterPath, QPen, QPointF, QPushButton, QRectF, QSizePolicy, QSpinBox, Qt, QVBoxLayout, QWidget, Signal,
)

FACE = QColor("#efe6d8")
FACE_LINE = QColor("#6b5f52")
HIDDEN = QColor("#b9b0a4")
ARC = QColor("#d9822b")
CHOSEN = QColor("#2f6db5")
HOVER = QColor("#7fb0e6")
STEPS = 8                   # facets of a drawn arc


def board_name(role: str) -> str:
    return {"left": tr("Left side"), "right": tr("Right side"), "top": tr("Top"), "bottom": tr("Bottom")}.get(role, role)


def _edge_frame(edge: str, size: tuple) -> tuple[list, int, list]:
    """(the edge's fixed coordinates [x|None, y|None, z|None], its free axis, the two inward directions)."""
    width, height, depth = size
    fixed: list = [None, None, None]
    inward = []
    for word in edge.split("_"):
        if word in ("left", "right"):
            fixed[0] = 0.0 if word == "left" else width
            inward.append((1 if word == "left" else -1, 0, 0))
        elif word in ("front", "back"):
            fixed[1] = 0.0 if word == "front" else depth
            inward.append((0, 1 if word == "front" else -1, 0))
        else:
            fixed[2] = 0.0 if word == "bottom" else height
            inward.append((0, 0, 1 if word == "bottom" else -1))
    free = fixed.index(None)
    return fixed, free, inward


class CubeView(QWidget):
    """The cabinet's box seen turned; ``edge_clicked(edge)`` on a click near an edge."""
    edge_clicked = Signal(str)

    def __init__(self, size: tuple = (600.0, 720.0, 560.0)) -> None:
        super().__init__()
        self.setMouseTracking(True)
        self.setMinimumSize(320, 320)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        width, height, depth = size
        self.size_mm = (float(width), float(height), float(depth))
        self.radii: dict[str, float] = {}           # edge -> radius of the bent ones
        self.chosen = ""
        self.hover = ""
        self.yaw, self.pitch = math.radians(-30), math.radians(24)
        self._drag: Any = None
        self._lines: dict[str, list] = {}           # edge -> its line on the screen (for the clicks)

    def set_state(self, radii: dict, chosen: str) -> None:
        self.radii, self.chosen = dict(radii), chosen
        self.update()

    def turn(self, yaw: float, pitch: float) -> None:
        self.yaw = yaw
        self.pitch = max(math.radians(-80), min(math.radians(80), pitch))
        self.update()

    # ------------------------------------------------------------------ geometry
    def _point3(self, x: float, y: float, z: float) -> tuple[float, float, float]:
        """The cabinet's frame (x right, y back, z up) about its middle, turned: (screen x, screen y, depth)."""
        width, height, depth = self.size_mm
        x, y, z = x - width / 2, y - depth / 2, z - height / 2
        c, s = math.cos(self.yaw), math.sin(self.yaw)
        x, y = c * x - s * y, s * x + c * y
        c, s = math.cos(self.pitch), math.sin(self.pitch)
        y, z = c * y - s * z, s * y + c * z         # seen from a little above
        return x, -z, y

    def _scale(self) -> tuple[float, float, float]:
        width, height, depth = self.size_mm
        reach = math.sqrt(width ** 2 + height ** 2 + depth ** 2)
        scale = 0.86 * min(self.width(), self.height()) / reach
        return scale, self.width() / 2, self.height() / 2

    def _screen(self, point: tuple) -> tuple[QPointF, float]:
        scale, cx, cy = self._scale()
        x, y, depth = self._point3(*point)
        return QPointF(cx + x * scale, cy + y * scale), depth

    def _radius(self, edge: str) -> float:
        radius = self.radii.get(edge, 0.0)
        return min(radius, 0.45 * min(self.size_mm)) if radius else 0.0

    def _vertex_bend(self, vertex: tuple, skip: str = "") -> tuple[str, float]:
        """The bent edge at a corner of the box (at most one: two bent edges never meet), and its radius."""
        for edge in self.radii:
            if edge == skip:
                continue
            fixed, free, _ = _edge_frame(edge, self.size_mm)
            if all(fixed[i] is None or abs(fixed[i] - vertex[i]) < 1e-6 for i in range(3)):
                return edge, self._radius(edge)
        return "", 0.0

    def _faces(self) -> list[tuple[str, list, tuple]]:
        """(name, 3D outline, outward normal) of the six faces: shrunk where a bent edge runs along them, rounded
        at a corner where a bent edge stands across them."""
        width, height, depth = self.size_mm
        faces = []
        for axis, value, normal, name in ((1, 0.0, (0, -1, 0), "front"), (1, depth, (0, 1, 0), "back"),
                                          (0, 0.0, (-1, 0, 0), "left"), (0, width, (1, 0, 0), "right"),
                                          (2, 0.0, (0, 0, -1), "bottom"), (2, height, (0, 0, 1), "top")):
            u, v = [i for i in range(3) if i != axis]
            ends = [(0.0, self.size_mm_axis(u)), (0.0, self.size_mm_axis(v))]
            corners = [(ends[0][0], ends[1][0]), (ends[0][1], ends[1][0]), (ends[0][1], ends[1][1]),
                       (ends[0][0], ends[1][1])]
            outline = []
            for k, (cu, cv) in enumerate(corners):
                vertex = [0.0, 0.0, 0.0]
                vertex[axis], vertex[u], vertex[v] = value, cu, cv
                du = 1 if cu == ends[0][0] else -1
                dv = 1 if cv == ends[1][0] else -1
                # a bent edge along this face's side through this corner: the side moves in
                shift_u = shift_v = 0.0
                for edge, radius in ((e, self._radius(e)) for e in self.radii):
                    fixed, free, _ = _edge_frame(edge, self.size_mm)
                    if fixed[axis] is None or abs(fixed[axis] - value) > 1e-6 or free == axis:
                        continue
                    if free == v and abs(fixed[u] - cu) < 1e-6:
                        shift_u = radius
                    if free == u and abs(fixed[v] - cv) < 1e-6:
                        shift_v = radius
                across, radius = self._vertex_bend(tuple(vertex))
                if across and _edge_frame(across, self.size_mm)[1] == axis:
                    # rounded corner: from the side along v to the side along u
                    centre = (cu + du * radius, cv + dv * radius)
                    sweep = [(centre[0] - du * radius * math.cos(a), centre[1] - dv * radius * math.sin(a))
                             for a in (math.pi / 2 * i / STEPS for i in range(STEPS + 1))]
                    if k % 2:
                        sweep.reverse()
                    for pu, pv in sweep:
                        point = list(vertex)
                        point[u], point[v] = pu, pv
                        outline.append(tuple(point))
                else:
                    point = list(vertex)
                    point[u], point[v] = cu + du * shift_u, cv + dv * shift_v
                    outline.append(tuple(point))
            faces.append((name, outline, normal))
        return faces

    def size_mm_axis(self, axis: int) -> float:
        width, height, depth = self.size_mm
        return (width, depth, height)[axis]

    def _strips(self) -> list[tuple[str, list, tuple]]:
        """The bent edges' arcs as facets: (edge, 3D quad, outward normal)."""
        found = []
        for edge in self.radii:
            radius = self._radius(edge)
            fixed, free, inward = _edge_frame(edge, self.size_mm)
            length = self.size_mm_axis(free)
            for k in range(STEPS):
                quad, normals = [], []
                for angle in (math.pi / 2 * k / STEPS, math.pi / 2 * (k + 1) / STEPS):
                    out = [-inward[0][i] * math.cos(angle) - inward[1][i] * math.sin(angle) for i in range(3)]
                    normals.append(out)
                    for along in (0.0, length):
                        point = [0.0, 0.0, 0.0]
                        for i in range(3):
                            base = fixed[i] if fixed[i] is not None else along
                            point[i] = base + radius * (inward[0][i] + inward[1][i]) + radius * out[i]
                        quad.append(tuple(point))
                quad = [quad[0], quad[1], quad[3], quad[2]]
                normal = tuple((normals[0][i] + normals[1][i]) / 2 for i in range(3))
                found.append((edge, quad, normal))
        return found

    def _edge_line(self, edge: str) -> list:
        """The 3D line a click on the edge is measured against (the middle of the arc of a bent one)."""
        fixed, free, inward = _edge_frame(edge, self.size_mm)
        length = self.size_mm_axis(free)
        radius = self._radius(edge)
        ends = []
        for along in (0.0, length):
            point = [fixed[i] if fixed[i] is not None else along for i in range(3)]
            if radius:
                slant = (1 - math.sqrt(0.5)) * radius
                point = [point[i] + slant * (inward[0][i] + inward[1][i]) for i in range(3)]
            else:
                bent, other = self._vertex_bend(tuple(point), edge)
                if bent:                        # cut back where the arc of the edge across turns
                    step = other if along == 0.0 else -other
                    point[free] += step
            ends.append(tuple(point))
        return ends

    def _facing(self, normal: tuple) -> bool:
        a = self._point3(*[n + m for n, m in zip(normal, self._centre())])
        b = self._point3(*self._centre())
        return a[2] - b[2] < 0                  # towards the viewer (smaller depth)

    def _centre(self) -> tuple:
        width, height, depth = self.size_mm
        return width / 2, depth / 2, height / 2

    # ------------------------------------------------------------------ drawing
    def paintEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        shapes = [("face", name, outline, normal) for name, outline, normal in self._faces()]
        shapes += [("arc", edge, quad, normal) for edge, quad, normal in self._strips()]
        back = [s for s in shapes if not self._facing(s[3])]
        front = [s for s in shapes if self._facing(s[3])]
        for kind, name, outline, _ in back:
            path = self._path(outline)
            pen = QPen(HIDDEN, 1.0, Qt.PenStyle.DashLine)
            painter.setPen(pen if kind == "face" else Qt.PenStyle.NoPen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(path)
        front.sort(key=lambda s: -sum(self._point3(*p)[2] for p in s[2]) / len(s[2]))
        for kind, name, outline, _ in front:
            path = self._path(outline)
            if kind == "face":
                painter.setPen(QPen(FACE_LINE, 1.2))
                painter.setBrush(QBrush(FACE))
            else:
                colour = CHOSEN if name == self.chosen else ARC
                painter.setPen(QPen(colour.darker(115), 0.6))
                painter.setBrush(QBrush(colour))
            painter.drawPath(path)
        for kind, name, outline, _ in front:            # the faces' names
            if kind != "face":
                continue
            points = [self._screen(p)[0] for p in outline]
            centre = QPointF(sum(p.x() for p in points) / len(points), sum(p.y() for p in points) / len(points))
            painter.setPen(QPen(HIDDEN.darker(130)))
            painter.drawText(QRectF(centre.x() - 45, centre.y() - 9, 90, 18), Qt.AlignmentFlag.AlignCenter,
                             self.face_word(name))
        self._lines = {}
        for edge in B.EDGES:
            a, b = (self._screen(p)[0] for p in self._edge_line(edge))
            self._lines[edge] = (a, b)
            if edge in (self.chosen, self.hover):
                painter.setPen(QPen(CHOSEN if edge == self.chosen else HOVER, 4 if edge == self.chosen else 3,
                                    Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                painter.drawLine(a, b)
            if edge in self.radii:
                middle = QPointF((a.x() + b.x()) / 2, (a.y() + b.y()) / 2)
                painter.setPen(QPen(ARC.darker(140)))
                painter.drawText(middle + QPointF(6, -6), f"R{self.radii[edge]:g}")
        painter.end()

    @staticmethod
    def face_word(name: str) -> str:
        word = tr(name)                 # "front", "back", … as the cabinet's faces are named elsewhere
        return word[:1].upper() + word[1:]

    def _path(self, outline: list) -> Any:
        path = QPainterPath()
        points = [self._screen(p)[0] for p in outline]
        path.moveTo(points[0])
        for point in points[1:]:
            path.lineTo(point)
        path.closeSubpath()
        return path

    # ------------------------------------------------------------------ the mouse
    def edge_at(self, point: QPointF, reach: float = 9.0) -> str:
        """The edge nearest a point of the widget (within ``reach`` pixels), "" for none."""
        self._lines = {edge: tuple(self._screen(p)[0] for p in self._edge_line(edge)) for edge in B.EDGES}
        best, found = reach, ""
        for edge, (a, b) in self._lines.items():
            dx, dy = b.x() - a.x(), b.y() - a.y()
            length = dx * dx + dy * dy
            k = 0.0 if length < 1e-9 else max(0.0, min(1.0, ((point.x() - a.x()) * dx + (point.y() - a.y()) * dy)
                                                         / length))
            distance = math.hypot(point.x() - a.x() - k * dx, point.y() - a.y() - k * dy)
            if distance < best:
                best, found = distance, edge
        return found

    def edge_point(self, edge: str) -> QPointF:
        """Where on the widget an edge's middle is drawn (tests, tours)."""
        a, b = (self._screen(p)[0] for p in self._edge_line(edge))
        return QPointF((a.x() + b.x()) / 2, (a.y() + b.y()) / 2)

    def mousePressEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        point = event.position() if hasattr(event, "position") else QPointF(event.pos())
        self._drag = (point, self.yaw, self.pitch, False)

    def mouseMoveEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        point = event.position() if hasattr(event, "position") else QPointF(event.pos())
        if self._drag is not None:
            start, yaw, pitch, moved = self._drag
            dx, dy = point.x() - start.x(), point.y() - start.y()
            if moved or abs(dx) + abs(dy) > 4:
                self._drag = (start, yaw, pitch, True)
                self.turn(yaw - dx * 0.01, pitch + dy * 0.01)
            return
        hover = self.edge_at(point)
        if hover != self.hover:
            self.hover = hover
            self.setCursor(Qt.CursorShape.PointingHandCursor if hover else Qt.CursorShape.OpenHandCursor)
            self.update()

    def mouseReleaseEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        point = event.position() if hasattr(event, "position") else QPointF(event.pos())
        dragged = self._drag is not None and self._drag[3]
        self._drag = None
        if not dragged:
            edge = self.edge_at(point)
            if edge:
                self.edge_clicked.emit(edge)


ENDINGS = ("arc", "measure", "far")


class BendDialog(QDialog):
    """The cabinet's bends on a cube. ``check(texts, kerf)``: why the cabinet would refuse these bends, or ""."""

    def __init__(self, size: tuple, bends: tuple, kerf: tuple, thickness: float,
                 check: Callable[[tuple, tuple], str] | None = None, chosen: str = "", parent: Any = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("Bent edges"))
        self.resize(820, 520)
        self.bends: dict[str, B.Bend] = {b.edge: b for b in B.bends_of(B.parse(bends))}
        self.kerf = tuple(float(v) for v in kerf)
        self.kerf_default = False
        self.thickness = float(thickness)
        self.check = check
        self.chosen = ""
        self._quiet = False
        layout = QVBoxLayout(self)
        intro = QLabel(tr("Click an edge of the cabinet to bend it; drag the cube to turn it."))
        intro.setObjectName("hint")
        intro.setWordWrap(True)
        layout.addWidget(intro)
        row = QHBoxLayout()
        layout.addLayout(row, 1)
        self.cube = CubeView(size)
        self.cube.edge_clicked.connect(self.choose)
        row.addWidget(self.cube, 3)
        side = QVBoxLayout()
        row.addLayout(side, 2)
        self.title = QLabel(tr("No edge chosen"))
        self.title.setObjectName("sectionTitle")
        side.addWidget(self.title)
        self.on = QCheckBox(tr("Bend this edge"))
        side.addWidget(self.on)
        form = QFormLayout()
        side.addLayout(form)
        self.radius = NumberBox(1, 2000, 5, 0, " mm")
        self.radius.setValue(150)
        form.addRow(tr("Radius"), NumberField(self.radius))
        self.board = QComboBox()
        form.addRow(tr("Board that bends"), self.board)
        self.ending = QComboBox()
        form.addRow(tr("Past the arc"), self.ending)
        self.extend = NumberBox(0, 3000, 5, 0, " mm")
        form.addRow(tr("Runs on"), NumberField(self.extend))
        self.join = QComboBox()
        self.join.addItem(tr("Dowels"), "dowel")
        self.join.addItem(tr("Glue only"), "glue")
        form.addRow(tr("Where the run meets a board"), self.join)
        self.support = QSpinBox()
        self.support.setRange(0, B.MAX_SUPPORTS)
        self.support.setToolTip(tr("Quarter discs glued under the arc to hold its shape"))
        form.addRow(tr("Support arcs"), self.support)
        self.cover = NumberBox(0, B.COVER_RANGE[1], 1, 0, " mm")
        self.cover.setToolTip(tr("A lining of flexible board inside the arc that hides the kerfs (0: none)"))
        form.addRow(tr("Lining inside"), NumberField(self.cover))
        self.words = QLabel("")
        self.words.setObjectName("hint")
        self.words.setWordWrap(True)
        side.addWidget(self.words)
        self.problem = QLabel("")
        self.problem.setObjectName("warning")
        self.problem.setWordWrap(True)
        side.addWidget(self.problem)
        side.addStretch(1)
        buttons = QHBoxLayout()
        self.kerf_button = QPushButton(tr("Kerf settings…"))
        self.kerf_button.clicked.connect(self._kerfs)
        self.clear_button = QPushButton(tr("Remove every bend"))
        self.clear_button.clicked.connect(self.clear)
        buttons.addWidget(self.kerf_button)
        buttons.addWidget(self.clear_button)
        side.addLayout(buttons)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        for signal in (self.on.toggled, self.radius.valueChanged, self.extend.valueChanged,
                       self.support.valueChanged, self.cover.valueChanged):
            signal.connect(self._edited)
        for combo in (self.board, self.ending, self.join):
            combo.currentIndexChanged.connect(self._edited)
        self.choose(chosen or next(iter(self.bends), "front_left"))

    # ------------------------------------------------------------------ state
    def smallest(self) -> float:
        width, pitch, skin = self.kerf
        return max(B.min_radius(self.thickness, width, pitch, skin), self.thickness + 1)

    def texts(self) -> tuple[str, ...]:
        """The bends as the cabinet keeps them (canonical texts); a combination the rules refuse raises ValueError."""
        return B.parse([bend.text() for bend in self.bends.values()])

    def choose(self, edge: str) -> None:
        """Show an edge's settings (the cube marks it)."""
        self.chosen = edge
        self._quiet = True
        bend = self.bends.get(edge)
        self.title.setText(B.edge_name(edge))
        self.on.setChecked(bend is not None)
        self.board.clear()
        for role in B.boards_of(edge):
            self.board.addItem(board_name(role), role)
        self.ending.clear()
        self.ending.addItem(tr("Ends with the arc"), "arc")
        self.ending.addItem(tr("Runs on by a measure"), "measure")
        if edge in ("top_left", "top_right", "bottom_left", "bottom_right"):
            self.ending.addItem(tr("Runs on to the far side"), "far")
        if bend is not None:
            self.radius.setValue(bend.radius)
            self.board.setCurrentIndex(max(0, self.board.findData(bend.bent)))
            self.ending.setCurrentIndex(self.ending.findData("far" if bend.far else
                                                             "measure" if bend.run else "arc"))
            self.extend.setValue(bend.run)
            self.join.setCurrentIndex(max(0, self.join.findData(bend.join)))
            self.support.setValue(bend.support)
            self.cover.setValue(bend.cover)
        else:
            self.radius.setValue(max(150.0, math.ceil(self.smallest())))
            self.ending.setCurrentIndex(0)
            self.extend.setValue(0)
            self.join.setCurrentIndex(0)
            self.support.setValue(0)
            self.cover.setValue(0)
        self._quiet = False
        self._show()

    def _wanted(self) -> "B.Bend | None":
        if not self.on.isChecked():
            return None
        ending = self.ending.currentData()
        extend: Any = "far" if ending == "far" else round(self.extend.value(), 1) if ending == "measure" else 0.0
        role = self.board.currentData() or B.boards_of(self.chosen)[0]
        cover = round(self.cover.value(), 1)
        if cover and cover < B.COVER_RANGE[0]:
            cover = B.COVER_RANGE[0]
        return B.Bend(self.chosen, round(self.radius.value(), 1), extend,
                      "" if role == B.boards_of(self.chosen)[0] else role, self.join.currentData() or "dowel",
                      int(self.support.value()), cover)

    def _edited(self, *_: Any) -> None:
        if self._quiet or not self.chosen:
            return
        wanted = self._wanted()
        if wanted is None:
            self.bends.pop(self.chosen, None)
        else:
            self.bends[self.chosen] = wanted
        self._show()

    def clear(self) -> None:
        self.bends.clear()
        self.choose(self.chosen)

    def _show(self) -> None:
        on = self.on.isChecked()
        edge = self.chosen
        horizontal_side = edge in ("top_left", "top_right", "bottom_left", "bottom_right")
        for widget in (self.radius, self.board, self.ending, self.support, self.cover):
            widget.setEnabled(on)
        self.board.setEnabled(on and self.board.count() > 1)
        self.extend.setEnabled(on and self.ending.currentData() == "measure")
        self.join.setEnabled(on and horizontal_side)
        self.cube.set_state({e: b.radius for e, b in self.bends.items()}, edge)
        words = ""
        if on:
            radius = self.radius.value()
            if radius < self.smallest() - 1e-9:
                words = "⚠ " + tr("Tighter than these kerfs close: at least {radius} mm.",
                                  radius=f"{math.ceil(self.smallest()):g}")
            else:
                width, pitch, skin = self.kerf
                kerfs = B.kerfs(radius, self.thickness, width, pitch, skin)
                words = tr("{kerfs}; the flat board {length} mm longer.", kerfs=kerfs.text(),
                           length=f"{kerfs.arc + self.extend.value() - radius:.0f}") \
                    if self.ending.currentData() != "far" else kerfs.text()
        self.words.setText(words)
        problem = ""
        try:
            texts = self.texts()
        except ValueError as exc:
            problem = str(exc)
        else:
            if self.check is not None:
                problem = self.check(texts, self.kerf)
        self.problem.setText(("⚠ " + problem) if problem else "")
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(not problem)

    def _kerfs(self) -> None:
        from .bend_box import KerfDialog
        dialog = KerfDialog(self.kerf, self.thickness, self)
        if (getattr(dialog, "exec", None) or dialog.exec_)():
            self.set_kerf(dialog.values(), dialog.default.isChecked())

    def set_kerf(self, values: tuple, default: bool = False) -> None:
        self.kerf = tuple(float(v) for v in values)
        self.kerf_default = self.kerf_default or default
        self._show()


__all__ = ["BendDialog", "CubeView", "board_name"]
