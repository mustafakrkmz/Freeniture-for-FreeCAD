"""The "Joints" step of the bound part page (stage BP3): a rule for the faces of the board, from the workshop's rule
sets, with a rule for all faces and per-face exceptions, the faces named the way the workshop says them ("sol uç",
"arka kenar"), what each face meets and gets, and a small drawing of the board with its joints. The sizes of the
dowels and the cam locks (the cabinets' choices) show while a face may take them.

``JointSection`` lives in its own module and is hooked into ``ui.bound_panel.BoundController`` with a few lines: the
section is added to the form, ``value()`` goes into the specification (``joints``), ``set_value`` loads a part,
``show(solution)`` plans the joints against the project while the user types (the same planner as the model and the
commands), ``reset()`` starts a new part with the workshop's default rule set. A change is applied with the page's
"Apply changes" (one Undo step), like every other setting of the part.
"""
import logging
from typing import Any

from mobilya.domain.bound import rules as joint_rules
from mobilya.domain.bound.joints import FaceJoint, face_words, kind_name
from mobilya.domain.bound.rules import DOWEL_SIZE, FACES, KINDS, MINIFIX_SIZE, JointRule, Joints, JointSet
from mobilya.domain.bound.solver import Solution
from mobilya.domain.cabinet import DOWEL_SIZES, MINIFIX_SIZES
from mobilya.i18n import tr
from mobilya.services import bound_joints as service
from mobilya.ui.fields import NoWheelCombo, Section
from mobilya.ui.qt import (
    QColor, QFont, QGridLayout, QHBoxLayout, QLabel, QObject, QPainter, QPen, QPushButton, QRectF, QSizePolicy, Qt,
    QVBoxLayout, QWidget, Signal,
)

LOG = logging.getLogger("mobilya")
KEPT = "__kept__"
HELP = ("Each face of the board is jointed to the face it is bound to, the way the cabinets are jointed: the rule set "
        "gives a shelf, a partition or a back its joint; walls, the floor and the ceiling get a cleat or angle brackets "
        "(no holes). A face can have a rule of its own. Holes go into both boards and never meet another hole. For "
        "the CNC router: cross-halving slots on the edge the slots open from (for the boards the board crosses), tabs "
        "through slots on an edge that reaches through the other board.")
STATE_MARKS = {"made": "✓", "none": "—", "free": "·", "unused": "○", "refused": "⚠"}
COLORS = {"minifix": "#b03a2e", "dowel": "#8e5a2b", "confirmat": "#34495e", "shelf_pins": "#1f6fb2",
          "groove": "#7d3c98", "glue": "#b7950b", "wall_cleat": "#566573", "wall_bracket": "#566573", "none": "#c8ccd2",
          "halving": "#117a65", "tab": "#a04000"}
SHORT = {"minifix": "Cam lock", "dowel": "Dowels", "confirmat": "Confirmat", "shelf_pins": "Pins", "groove": "Groove",
         "glue": "Glue", "wall_cleat": "Cleat", "wall_bracket": "Brackets", "halving": "Halving", "tab": "Tabs",
         "none": "—"}


def size_choices() -> tuple[NoWheelCombo, NoWheelCombo]:
    """The dowel and the cam lock choices (the cabinet form's, as short lists for the narrow panel): 8×30 … 10×40;
    Ø15 · 34 mm, Ø15 · 24 mm, Ø12 · 24 mm."""
    dowel = NoWheelCombo()
    for key in DOWEL_SIZES:
        dowel.addItem(key.replace("x", "×"), key)
    dowel.setToolTip(tr("The dowels' diameter and length: 8×30 or 8×35 for 16–18 mm boards, 8×40 or 10× for thicker "
                        "or heavier carcasses. The holes take the size (the face hole about a third of the dowel, the "
                        "edge hole the rest)."))
    minifix = NoWheelCombo()
    for key, (cam, bolt, _) in MINIFIX_SIZES.items():
        minifix.addItem(tr("Ø{housing} · {bolt} mm", housing=f"{cam:g}", bolt=f"{bolt:g}"), key)
    minifix.setToolTip(tr("The cam lock: Minifix 15 with the long bolt (housing 34 mm from the edge), with the short "
                          "bolt (24 mm) for narrow boards, or Minifix 12 for boards from 12 mm."))
    return dowel, minifix


def set_size(choice: NoWheelCombo, key: str) -> None:
    choice.blockSignals(True)
    choice.setCurrentIndex(max(choice.findData(key), 0))
    choice.blockSignals(False)


def _rule_with(kind: str, *sources: JointRule | None) -> JointRule:
    """A rule of this kind with the settings of the first source of the same kind (the set's, the part's)."""
    for source in sources:
        if source is not None and source.kind == kind:
            return source
    return JointRule(kind)


class JointDrawing(QWidget):
    """The board seen on a large face: its edges coloured by their joint, the faces named, its own holes as dots."""

    def __init__(self) -> None:
        super().__init__()
        self.setMinimumHeight(150)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.rows: list[FaceJoint] = []
        self.solution: Solution | None = None
        self.holes: list = []

    def set_data(self, solution: Solution | None, rows: list[FaceJoint], holes: list) -> None:
        self.solution, self.rows, self.holes = solution, rows, holes
        self.update()

    def _axes(self) -> tuple[int, int] | None:
        solution = self.solution
        if solution is None or not solution.ok or not solution.copies or "t" not in solution.axes:
            return None
        in_plane = [i for i in range(3) if i != solution.axes["t"]]
        if 2 in in_plane:
            return next(i for i in in_plane if i != 2), 2          # an elevation: up is up
        return 0, 1                                               # a lying board from above: the back at the top

    def paintEvent(self, _event: Any) -> None:  # noqa: N802 - Qt
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        try:
            self._paint(painter)
        finally:
            painter.end()

    def _paint(self, painter: QPainter) -> None:
        axes = self._axes()
        width, height = self.width(), self.height()
        font = QFont(self.font())
        font.setPointSizeF(max(7.0, font.pointSizeF() - 1))
        painter.setFont(font)
        if axes is None:
            painter.setPen(QColor("#697b8f"))
            painter.drawText(QRectF(0, 0, width, height), Qt.AlignmentFlag.AlignCenter, tr("The board appears here."))
            return
        u, v = axes
        copy = self.solution.copies[0]
        size_u, size_v = copy.size[u], copy.size[v]
        side = width * 0.27                       # room for the names of the left and right faces
        line = 15                                 # one line of text above and below the board
        room_w, room_h = width - 2 * side - 8, height - 3 * line - 6
        scale = min(room_w / max(size_u, 1.0), room_h / max(size_v, 1.0))
        w, h = size_u * scale, size_v * scale
        x0, y0 = (width - w) / 2, line + 3 + (room_h - h) / 2
        rect = QRectF(x0, y0, w, h)
        shape = copy.outline.shape(copy.position) if copy.shaped else None     # stage BP4: a shaped board
        if shape is None:
            painter.fillRect(rect, QColor("#f3e3c3"))
            painter.setPen(QPen(QColor("#9c7a45"), 1))
            painter.drawRect(rect)
        else:
            from mobilya.ui.qt import QPointF, QPolygonF
            painter.setPen(QPen(QColor("#c8ccd2"), 1, Qt.PenStyle.DashLine))
            painter.drawRect(rect)
            painter.setPen(QPen(QColor("#9c7a45"), 1))
            painter.setBrush(QColor("#f3e3c3"))
            painter.drawPolygon(QPolygonF([QPointF(x0 + pu * scale, y0 + h - pv * scale)
                                           for pu, pv in shape.projected(u, v)]))
            painter.setBrush(Qt.BrushStyle.NoBrush)
        by_face = {row.face: row for row in self.rows}
        edges = {}
        for face in FACES:
            if face not in self.solution.faces:
                continue
            axis, sign = self.solution.faces[face]
            if axis == u:
                edges[face] = ("right" if sign > 0 else "left")
            elif axis == v:
                edges[face] = ("top" if sign > 0 else "bottom")
        lines = {"left": (x0, y0, x0, y0 + h), "right": (x0 + w, y0, x0 + w, y0 + h),
                 "top": (x0, y0, x0 + w, y0), "bottom": (x0, y0 + h, x0 + w, y0 + h)}
        words = face_words(self.solution)
        flags = Qt.AlignmentFlag
        for face, place in edges.items():
            row = by_face.get(face)
            kind = row.kind if row is not None and row.state == "made" else "none"
            pen = QPen(QColor(COLORS.get(kind, COLORS["none"])), 5 if kind != "none" else 2)
            if row is not None and row.problem:
                pen = QPen(QColor("#d35400"), 3, Qt.PenStyle.DashLine)
            painter.setPen(pen)
            x1, y1, x2, y2 = lines[place]
            if shape is not None:               # stage BP4: the face's true edge (none where the board ends in a point)
                points = [(x0 + p[u] * scale, y0 + h - p[v] * scale) for p in shape.polygon(face)]
                if len(points) < 2:
                    continue
                (x1, y1), (x2, y2) = max(((a, b) for a in points for b in points),
                                         key=lambda pair: (pair[0][0] - pair[1][0]) ** 2 + (pair[0][1] - pair[1][1]) ** 2)
            painter.drawLine(int(x1), int(y1), int(x2), int(y2))
            painter.setPen(QColor("#263445"))
            name, rule = words[face], tr(SHORT.get(kind, kind))
            if place == "top":
                painter.drawText(QRectF(0, y0 - line - 1, width, line), flags.AlignHCenter, f"{name}: {rule}")
            elif place == "bottom":
                painter.drawText(QRectF(0, y0 + h + 1, width, line), flags.AlignHCenter, f"{name}: {rule}")
            else:
                if place == "left":
                    box = QRectF(2, y0 + h / 2 - line, x0 - 8, 2 * line)
                else:
                    box = QRectF(x0 + w + 6, y0 + h / 2 - line, width - x0 - w - 8, 2 * line)
                align = (flags.AlignRight if place == "left" else flags.AlignLeft) | flags.AlignVCenter
                painter.drawText(box, align | Qt.TextFlag.TextWordWrap, f"{name}:\n{rule}")
        painter.setPen(QPen(QColor("#263445"), 1))
        for hole in self.holes:
            pu = hole.origin[u] * scale
            pv = hole.origin[v] * scale
            radius = max(1.5, hole.diameter / 2 * scale)
            painter.drawEllipse(QRectF(x0 + pu - radius, y0 + h - pv - radius, 2 * radius, 2 * radius))
        large = [by_face[face] for face in ("t1", "t2") if face in by_face and by_face[face].state == "made"]
        if large:
            text = " · ".join(f"{words[row.face]}: {tr(SHORT.get(row.kind, row.kind))}" for row in large)
            painter.drawText(QRectF(0, height - line, width, line), flags.AlignHCenter, text)


class JointSection(QObject):
    """The section of the bound part page: rule set, a rule for all faces, a rule per face, what each face gets."""

    changed = Signal()

    def __init__(self, controller: Any, number: int = 4) -> None:
        super().__init__()
        self.controller = controller
        self._loading = False
        self._loaded: Joints | None = None
        self.sets: list[JointSet] = []
        self.section = Section(number, tr("Joints"))
        # November 2026 (the bound part revision, stage 3): the joints in one line on the page ("Joints: Shelf pins ·
        # Workshop standard ✓  Change"); the rule set and the faces' own rules are in the section, under "Advanced".
        self.line = QWidget()
        line = QHBoxLayout(self.line)
        line.setContentsMargins(0, 0, 0, 0)
        self.line_text = QLabel("")
        self.line_text.setWordWrap(True)
        self.line_button = QPushButton(tr("Change"))
        self.line_button.setObjectName("link")
        self.line_button.setToolTip(tr("Choose another rule set, one joint for all faces or a face's own joint"))
        self.line_button.setAccessibleName(tr("Change the joints"))
        line.addWidget(self.line_text, 1)
        line.addWidget(self.line_button)
        self._made: list[str] = []
        layout = QVBoxLayout(self.section.body)
        layout.setContentsMargins(6, 6, 6, 6)
        grid = QGridLayout()
        grid.setColumnStretch(1, 1)
        self.set_choice = NoWheelCombo()
        self.set_choice.setToolTip(tr("The workshop's rules: which joint a shelf, a partition and a back get, and what a "
                                      "face against a wall gets. Save your own with joint_set_save or a rule file."))
        grid.addWidget(QLabel(tr("Rule set")), 0, 0)
        grid.addWidget(self.set_choice, 0, 1)
        self.all_choice = NoWheelCombo()
        self.all_choice.setToolTip(tr("One rule for every face (where it fits); the faces' own rules still win."))
        grid.addWidget(QLabel(tr("All faces")), 1, 0)
        grid.addWidget(self.all_choice, 1, 1)
        self.dowel_size, self.minifix_size = size_choices()
        self.size_rows = {"dowel": (QLabel(tr("Dowels (Ø×length)")), self.dowel_size),
                          "minifix": (QLabel(tr("Minifix")), self.minifix_size)}
        for row, (label, choice) in enumerate(self.size_rows.values(), 2):
            grid.addWidget(label, row, 0)
            grid.addWidget(choice, row, 1)
            choice.currentIndexChanged.connect(lambda *_: self._changed())
        layout.addLayout(grid)
        self.drawing = JointDrawing()
        layout.addWidget(self.drawing)
        faces = QGridLayout()
        faces.setColumnStretch(1, 1)
        faces.setHorizontalSpacing(6)
        faces.setVerticalSpacing(2)
        self.face_labels: dict[str, QLabel] = {}
        self.face_choices: dict[str, NoWheelCombo] = {}
        self.face_states: dict[str, QLabel] = {}
        for row, face in enumerate(FACES):
            label = QLabel(face)
            label.setMinimumWidth(90)
            choice = NoWheelCombo()
            choice.setToolTip(tr("A rule of this face's own (it wins over the rule set and the rule for all faces)"))
            state = QLabel("")
            state.setObjectName("hint")
            state.setWordWrap(True)
            faces.addWidget(label, 2 * row, 0)
            faces.addWidget(choice, 2 * row, 1)
            faces.addWidget(state, 2 * row + 1, 0, 1, 2)
            self.face_labels[face], self.face_choices[face], self.face_states[face] = label, choice, state
            choice.currentIndexChanged.connect(lambda *_: self._changed())
        layout.addLayout(faces)
        self.notes = QLabel("")
        self.notes.setObjectName("hint")
        self.notes.setWordWrap(True)
        layout.addWidget(self.notes)
        hint = QLabel(tr(HELP))
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self._fill_kinds()
        self.fill_sets()
        self.set_choice.currentIndexChanged.connect(lambda *_: self._changed())
        self.all_choice.currentIndexChanged.connect(lambda *_: self._changed())

    # ------------------------------------------------------------------ lists
    def _fill_kinds(self) -> None:
        self.all_choice.blockSignals(True)
        self.all_choice.clear()
        self.all_choice.addItem(tr("By the rule set"), "")
        for kind in KINDS:
            self.all_choice.addItem(kind_name(kind), kind)
        self.all_choice.blockSignals(False)
        for choice in self.face_choices.values():
            choice.blockSignals(True)
            choice.clear()
            choice.addItem(tr("As above"), "")
            for kind in KINDS:
                choice.addItem(kind_name(kind), kind)
            choice.blockSignals(False)

    def fill_sets(self) -> None:
        app = self.controller.app
        try:
            self.sets = service.library(app.settings.data_dir)
        except Exception:  # noqa: BLE001 - an unreadable file: the shipped sets
            LOG.exception("The joint rule sets could not be read")
            self.sets = list(joint_rules.DEFAULT_SETS)
        current = self.set_choice.currentData()
        self.set_choice.blockSignals(True)
        self.set_choice.clear()
        for item in self.sets:
            self.set_choice.addItem(item.title, item.key)
        if current:
            index = self.set_choice.findData(current)
            self.set_choice.setCurrentIndex(index if index >= 0 else 0)
        self.set_choice.blockSignals(False)

    def default_set(self) -> JointSet:
        return service.default_set(self.controller.app.prefs, self.sets)

    # ------------------------------------------------------------------ value
    def _chosen_set(self) -> JointSet | None:
        key = self.set_choice.currentData()
        if key == KEPT:
            return self._loaded.rules if self._loaded is not None else None
        return joint_rules.find(self.sets, key or "")

    def value(self) -> Joints | None:
        """The joints the section describes (None: no joints at all)."""
        rules = self._chosen_set()
        loaded = self._loaded
        everything = None
        kind = self.all_choice.currentData()
        if kind:
            everything = _rule_with(kind, loaded.all if loaded else None, *self._set_rules(rules))
        faces = []
        for face, choice in self.face_choices.items():
            kind = choice.currentData()
            if kind:
                faces.append((face, _rule_with(kind, loaded.exception(face) if loaded else None,
                                               *self._set_rules(rules))))
        if rules is not None and rules.key == "none" and everything is None and not faces:
            return None
        joints = Joints(rules, everything, tuple(faces), self.dowel_size.currentData() or DOWEL_SIZE,
                        self.minifix_size.currentData() or MINIFIX_SIZE)
        return None if joints.empty else joints

    def _size_rows(self) -> None:
        """The dowel sizes while a face may take dowels or a cam lock (its dowel beside it), the cam lock's while one
        may take a cam lock."""
        joints = self.value()
        kinds = joints.kinds() if joints is not None else set()
        for key, needs in (("dowel", {"dowel", "minifix"}), ("minifix", {"minifix"})):
            for widget in self.size_rows[key]:
                widget.setVisible(bool(kinds & needs))

    @staticmethod
    def _set_rules(rules: JointSet | None) -> tuple:
        if rules is None:
            return ()
        return (rules.shelf, rules.partition, rules.back, rules.shelf_wall, rules.wall)

    def set_value(self, joints: Joints | None) -> None:
        self._loading = True
        try:
            self._loaded = joints
            for widget in [self.set_choice, self.all_choice, *self.face_choices.values()]:
                widget.blockSignals(True)
            self.fill_sets()
            self.set_choice.blockSignals(True)
            index = self.set_choice.findData(KEPT)
            if index >= 0:
                self.set_choice.removeItem(index)
            rules = joints.rules if joints is not None else joint_rules.find(self.sets, "none")
            if rules is not None:
                library = joint_rules.find(self.sets, rules.key)
                if library is not None and library == rules:
                    self.set_choice.setCurrentIndex(self.set_choice.findData(rules.key))
                else:                       # the part's own copy differs from the library (or is not in it)
                    self.set_choice.addItem(tr("{name} (kept by the part)", name=rules.title), KEPT)
                    self.set_choice.setCurrentIndex(self.set_choice.count() - 1)
            self.all_choice.setCurrentIndex(max(self.all_choice.findData(joints.all.kind if joints and joints.all
                                                                         else ""), 0))
            for face, choice in self.face_choices.items():
                rule = joints.exception(face) if joints is not None else None
                choice.setCurrentIndex(max(choice.findData(rule.kind if rule is not None else ""), 0))
            set_size(self.dowel_size, joints.dowel_size if joints is not None else DOWEL_SIZE)
            set_size(self.minifix_size, joints.minifix_size if joints is not None else MINIFIX_SIZE)
        finally:
            for widget in [self.set_choice, self.all_choice, *self.face_choices.values()]:
                widget.blockSignals(False)
            self._loading = False
        self._size_rows()
        self._show_line()

    def reset(self) -> None:
        """A new part: the workshop's default rule set, no exceptions."""
        self.fill_sets()
        self.set_value(Joints(self.default_set()))
        self._loaded = None

    def _changed(self) -> None:
        if not self._loading:
            self._size_rows()
            self._show_line()
            self.changed.emit()

    def standard(self) -> bool:
        """The workshop's default rule set, with no rule of the part's own (no rule for all faces, none per face)."""
        joints = self.value()
        default = self.default_set()
        return (joints is not None and joints.all is None and not joints.faces and joints.rules is not None
                and joints.rules == default)

    def line_words(self) -> str:
        """The joints in one line: what the faces get and where the rule comes from."""
        joints = self.value()
        what = ", ".join(self._made) if self._made else tr("no joints")
        if joints is None:
            return tr("Joints: none")
        if self.standard():
            source = tr("workshop standard ✓")
        else:
            bits = [joints.rules.title] if joints.rules is not None else []
            if joints.all is not None:
                bits.append(tr("all faces: {kind}", kind=kind_name(joints.all.kind)))
            if joints.faces:
                bits.append(tr("own rule on {count} faces", count=len(joints.faces)))
            source = " · ".join(bits)
        return tr("Joints: {what} · {source}", what=what, source=source) if source else tr(
            "Joints: {what}", what=what)

    def _show_line(self) -> None:
        self.line_text.setText(self.line_words())

    # ------------------------------------------------------------------ what the faces get
    def show(self, solution: Solution | None, error: str = "") -> None:
        """Name the faces by the board's place and show what each would get (planned against the project)."""
        if solution is None or not solution.ok or not solution.copies:
            for face in FACES:
                self.face_labels[face].setText(face)
                self.face_states[face].setText("")
            self.drawing.set_data(None, [], [])
            self.notes.setText("")
            self.section.set_summary("")
            self._made = []
            self._show_line()
            return
        words = face_words(solution)
        for face in FACES:
            self.face_labels[face].setText(f"{words[face]} ({face})")
        rows: list[FaceJoint] = []
        holes: list = []
        notes: list[str] = []
        spec = solution.spec
        if spec.joints is not None or self._project_has_joints():
            try:
                plan, key = service.preview(self.controller.app.project if self.controller.app.document else None,
                                            spec, self.controller.selected)
                first = solution.copies[0].role
                rows = [row for row in plan.face_list(key) if row.copy == first]
                holes = plan.holes(key, first)
                notes = plan.messages(key)
                self._show_holes(solution, plan, key, rows)
            except Exception as exc:  # noqa: BLE001 - the preview never breaks the form
                LOG.exception("The joints could not be previewed")
                notes = [str(exc)]
        by_face = {row.face: row for row in rows}
        for face in FACES:
            row = by_face.get(face)
            self.face_states[face].setText(self._state_text(row) if row is not None else "")
            self.face_states[face].setToolTip(row.reason if row is not None else "")
        self.drawing.set_data(solution, rows, holes)
        self.notes.setText("\n".join(f"⚠ {note}" for note in notes[:3]))
        made = sorted({kind_name(row.kind) for row in rows if row.state == "made"})
        self.section.set_summary(", ".join(made) if made else tr("no joints"))
        self._made = made
        self._show_line()

    def _show_holes(self, solution: Solution, plan: Any, key: str, rows: list[FaceJoint]) -> None:
        """The Holes tab shows the bound part being edited (its copies' holes as they would be drilled)."""
        app = self.controller.app
        if self.controller.mode != "bound" or not hasattr(app, "show_drilling"):
            return
        app.show_drilling(service.solution_plan(solution, plan, key), solution.spec.label or tr("Bound part"),
                          service.faces_text(rows) or tr("no joints"))

    def _project_has_joints(self) -> bool:
        return service.has_joints(self.controller.app.project if self.controller.app.document else None)

    @staticmethod
    def _state_text(row: FaceJoint) -> str:
        mark = STATE_MARKS.get(row.state, "")
        if row.state == "made":
            what = kind_name(row.kind)
            holes = tr("{count} holes", count=row.holes) if row.holes else ""
            return " · ".join(bit for bit in (f"{mark} {what}", row.other, holes) if bit)
        if row.state == "none":
            return f"{mark} {row.other}" if row.other else mark
        reason = row.reason or ""
        return f"{mark} {reason}".strip()


__all__ = ["JointDrawing", "JointSection", "HELP"]
