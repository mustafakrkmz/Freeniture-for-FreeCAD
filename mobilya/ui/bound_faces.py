"""The face card of the bound part page (November 2026): the six faces of the board in the workshop's words.

A bound board is a box with six faces. The card lists them — the bottom face and the top face, the left and the right
end, the front and the back edge, named by where they look — each with what holds it (the face it is bound to and
the gap, a fixed size from the other end, the thickness), the joint it gets and a colour dot matching the face's mark
in the 3D view (orange: the placing face, blue: direction a, green: direction b). A row is where everything about
that face is done:

- **⌖** binds the face: the next click in the 3D view on another face binds it there (the result is previewed under
  the mouse first); clicking the board's own face in the 3D view does the same;
- **✕** frees an end: it keeps its size, measured from the other end;
- the number is the gap (or the size of a free end, or the thickness), applied with Enter;
- the selected row also shows the **angle** of the face it is bound to (turned about one of its edges: a sloping
  shoe shelf, a leaning back) and its **joint** (a rule of its own or the rule set's).

``FaceCard`` only shows rows and says what was asked (signals); ``mobilya.ui.bound_click.BoundClicks`` does it
(``mobilya.domain.bound.relation``) and applies it like the click box's buttons: at once for a part being edited
(one Undo step), into the proposal for a new board.
"""
from typing import Any

from mobilya.domain.bound.panel_models import THICKNESS
from mobilya.domain.bound.relation import FaceBinding
from mobilya.domain.bound.rules import KINDS
from mobilya.domain.bound.joints import kind_name
from mobilya.i18n import tr
from mobilya.ui.fields import NoWheelCombo, NumberBox, hint_label
from mobilya.ui.qt import QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, Qt, QVBoxLayout, QWidget, Signal

ORDER = ("t1", "t2", "a1", "a2", "b1", "b2")
TONES = {"t": "#ee7811", "a": "#2173cc", "b": "#2e9e52"}        # the 3D marks' colours (bound_view.TONES)
TITLE = "The faces of this board"
HINT = ("Bind a face: press ⌖ on its row (or click the board's face in the 3D view), then move the mouse onto the face "
        "it should be bound to — the result is shown — and click.")
AGAINST_WORDS = {True: "against it", False: "flush with it"}
ROW_STYLE = ("QFrame#faceRow { border: 1px solid transparent; border-radius: 5px; }"
             "QFrame#faceRow[active=\"true\"] { background: #fff6dc; border: 1px solid #f0b400; }")


def _first_upper(text: str) -> str:
    return text[:1].upper() + text[1:] if text else text


class _Row(QFrame):
    """One face: the dot and the name, what holds it, the joint, the number, ⌖ and ✕."""

    def __init__(self, card: "FaceCard", face: str) -> None:
        super().__init__()
        self.card, self.face = card, face
        self.setObjectName("faceRow")
        self.setProperty("active", False)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        grid = QGridLayout(self)
        grid.setContentsMargins(4, 2, 4, 2)
        grid.setHorizontalSpacing(4)
        grid.setVerticalSpacing(0)
        grid.setColumnStretch(1, 1)
        self.name = QLabel(face)
        self.name.setStyleSheet("font-weight: 600; border: none;")
        self.name.setMinimumWidth(84)
        grid.addWidget(self.name, 0, 0)
        self.what = QLabel("")
        self.what.setWordWrap(True)
        self.what.setStyleSheet("border: none;")
        grid.addWidget(self.what, 0, 1)
        self.value = NumberBox(-5000, 10000, 1, 1, " mm")
        self.value.use_length_unit()
        self.value.setFixedWidth(84)
        self.value.setMinimumHeight(28)
        grid.addWidget(self.value, 0, 2)
        self.bind_button = QPushButton("⌖")
        self.bind_button.setFixedSize(30, 28)
        self.bind_button.setStyleSheet("padding: 0px;")
        self.bind_button.setCheckable(True)
        self.bind_button.setAccessibleName(tr("Bind this face"))
        grid.addWidget(self.bind_button, 0, 3)
        self.free_button = QPushButton("✕")
        self.free_button.setFixedSize(30, 28)
        self.free_button.setStyleSheet("padding: 0px;")
        self.free_button.setAccessibleName(tr("Free this end"))
        self.free_button.setToolTip(tr("Free this end: it keeps the board's size, measured from the other end."))
        grid.addWidget(self.free_button, 0, 4)
        self.joint = QLabel("")
        self.joint.setObjectName("hint")
        self.joint.setWordWrap(True)
        grid.addWidget(self.joint, 1, 0, 1, 5)
        self.binding: FaceBinding | None = None
        self.value.valueChanged.connect(self._typed)
        self.bind_button.clicked.connect(lambda: card.bind_requested.emit(face))
        self.free_button.clicked.connect(lambda: card.free_requested.emit(face))

    def mousePressEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        self.card.select(self.face)
        super().mousePressEvent(event)

    def _typed(self, value: float) -> None:
        if not self.card.loading:
            self.card.select(self.face, emit=False)
            self.card.value_entered.emit(self.face, float(value))

    def set_active(self, active: bool) -> None:
        if bool(self.property("active")) != active:
            self.setProperty("active", active)
            self.style().unpolish(self)
            self.style().polish(self)

    def show_binding(self, row: FaceBinding, freeable: bool, joint: str, armed: bool) -> None:
        self.binding = row
        tone = TONES[row.face[0]]
        self.name.setText(f"<span style='color:{tone}'>●</span> {_first_upper(row.word)}")
        if row.state == "bound":
            how = f" · {tr(AGAINST_WORDS[row.against])}" if row.against is not None else ""
            text = f"→ {row.label}{how}"
        else:
            text = row.label
        self.what.setText(text)
        self.what.setToolTip(row.full or row.label)
        self.value.setVisible(bool(row.kind))
        if row.kind == "thickness":
            self.value.setRange(THICKNESS[0], THICKNESS[1])
            self.value.setToolTip(tr("The board's thickness (Enter applies it)"))
        elif row.kind == "size":
            self.value.setRange(1, 10000)
            self.value.setToolTip(tr("The size of the board from its other end (Enter applies it)"))
        else:
            self.value.setRange(-5000, 5000)
            self.value.setToolTip(tr("The gap from the face it is bound to; negative reaches into it (a back in a "
                                     "groove). Enter applies it."))
        self.value.setValue(row.value)
        self.bind_button.setChecked(armed)
        self.bind_button.setToolTip(tr("Bind the {face} to another face: then move the mouse onto that face in the 3D "
                                       "view (the result is shown) and click.", face=row.word))
        self.free_button.setVisible(freeable)
        self.joint.setText(joint)
        self.joint.setVisible(bool(joint))


class FaceCard(QFrame):
    """The six faces of a bound board (see the module text)."""

    bind_requested = Signal(str)            # ⌖ on a row
    free_requested = Signal(str)            # ✕ on a row
    value_entered = Signal(str, float)      # a gap, a size or the thickness typed
    row_selected = Signal(str)              # a row clicked (its face is marked in 3D)
    turn_entered = Signal(str, str, float)  # face, the edge it turns about, the angle
    joint_chosen = Signal(str, str)         # face, a joint rule of its own ("": as the rule set)

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("faceCard")
        self.setStyleSheet("QFrame#faceCard { border: none; } " + ROW_STYLE)
        self.loading = False
        self.active = ""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(1)
        self.title = QLabel(tr(TITLE))
        self.title.setStyleSheet("font-weight: 650; border: none;")
        layout.addWidget(self.title)
        self.rows: dict[str, _Row] = {}
        for face in ORDER:
            row = _Row(self, face)
            self.rows[face] = row
            layout.addWidget(row)
        self.editor = QWidget()
        editor = QGridLayout(self.editor)
        editor.setContentsMargins(6, 4, 6, 2)
        editor.setColumnStretch(1, 1)
        self.editor_title = QLabel("")
        self.editor_title.setStyleSheet("font-weight: 600;")
        editor.addWidget(self.editor_title, 0, 0, 1, 3)
        self.angle_label = QLabel(tr("Angle"))
        editor.addWidget(self.angle_label, 1, 0)
        self.angle = NumberBox(-89, 89, 1, 1, "°")
        self.angle.setToolTip(tr("Turn the face it is bound to about one of its edges: the far edge rises (a sloping "
                                 "shoe shelf, a leaning back). The board follows the turned face. Enter applies it."))
        editor.addWidget(self.angle, 1, 1)
        self.hinge = NoWheelCombo()
        self.hinge.setToolTip(tr("The edge of that face it turns about"))
        editor.addWidget(self.hinge, 1, 2)
        self.joint_label = QLabel(tr("Joint"))
        editor.addWidget(self.joint_label, 2, 0)
        self.joint = NoWheelCombo()
        self.joint.addItem(tr("As the rule set"), "")
        for kind in KINDS:
            self.joint.addItem(kind_name(kind), kind)
        self.joint.setToolTip(tr("How this face is fastened to the face it meets: a rule of its own, or the rule set's "
                                 "(step Joints)."))
        editor.addWidget(self.joint, 2, 1, 1, 2)
        layout.addWidget(self.editor)
        self.hint = hint_label(tr(HINT))
        layout.addWidget(self.hint)
        self.angle.valueChanged.connect(lambda *_: self._turn())
        self.hinge.currentIndexChanged.connect(lambda *_: self._turn())
        self.joint.currentIndexChanged.connect(lambda *_: self._joint())
        self.editor.hide()

    # ------------------------------------------------------------------ showing
    def show_rows(self, rows: list[FaceBinding], freeable: set[str], joints: dict[str, str], armed: str = "",
                  hinges: dict[str, list[tuple[str, str]]] | None = None, joint_rules: dict[str, str] | None = None,
                  title: str = "") -> None:
        """The rows of a board; ``hinges``: the edges the face holding each bound face can turn about;
        ``joint_rules``: each face's own joint rule ("" as the rule set)."""
        self.loading = True
        try:
            self._hinges = hinges or {}
            self._rules = joint_rules or {}
            self._bindings = {row.face: row for row in rows}
            self.title.setText(title or tr(TITLE))
            for face, widget in self.rows.items():
                row = self._bindings.get(face)
                widget.setVisible(row is not None)
                if row is not None:
                    widget.show_binding(row, face in freeable, joints.get(face, ""), armed == face)
            if self.active not in self._bindings:
                self.active = ""
            self._show_editor()
        finally:
            self.loading = False

    def select(self, face: str, emit: bool = True) -> None:
        if face not in self.rows:
            return
        self.active = face
        self.loading, was = True, self.loading
        try:
            self._show_editor()
        finally:
            self.loading = was
        if emit:
            self.row_selected.emit(face)

    def _show_editor(self) -> None:
        for face, widget in self.rows.items():
            widget.set_active(face == self.active)
        row = getattr(self, "_bindings", {}).get(self.active)
        self.editor.setVisible(row is not None)
        if row is None:
            return
        self.editor_title.setText(_first_upper(row.word))
        hinges = self._hinges.get(self.active, [])
        turnable = row.state == "bound" and bool(hinges)
        for widget in (self.angle_label, self.angle, self.hinge):
            widget.setVisible(turnable)
        if turnable:
            self.hinge.blockSignals(True)
            self.hinge.clear()
            for edge, word in hinges:
                self.hinge.addItem(word, edge)
            turn = row.ref.turn if row.ref is not None else None
            self.hinge.setCurrentIndex(max(self.hinge.findData(turn[0]) if turn else 0, 0))
            self.hinge.blockSignals(False)
            self.angle.blockSignals(True)
            self.angle.setValue(turn[1] if turn else 0.0)
            self.angle.blockSignals(False)
        jointed = self.active in self._rules
        for widget in (self.joint_label, self.joint):
            widget.setVisible(jointed)
        if jointed:
            self.joint.blockSignals(True)
            self.joint.setCurrentIndex(max(self.joint.findData(self._rules.get(self.active, "")), 0))
            self.joint.blockSignals(False)

    # ------------------------------------------------------------------ asked
    def _turn(self) -> None:
        if self.loading or not self.active:
            return
        self.turn_entered.emit(self.active, self.hinge.currentData() or "", float(self.angle.value()))

    def _joint(self) -> None:
        if self.loading or not self.active:
            return
        self.joint_chosen.emit(self.active, self.joint.currentData() or "")


__all__ = ["FaceCard", "HINT", "ORDER", "TITLE"]
