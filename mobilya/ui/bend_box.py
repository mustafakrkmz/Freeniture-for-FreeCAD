"""The kerfs of a cabinet's bends (November 2026): the cutter's width, centre to centre, the skin left on the outer
face, with the tightest radius they close; for this cabinet and, when asked, as the default of new bends. Opened from
the cube of bent edges (``bend_cube.BendDialog``).
"""
from mobilya.domain import bends as B
from mobilya.i18n import tr
from .fields import NumberBox, NumberField
from .qt import QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QVBoxLayout


class KerfDialog(QDialog):
    """The kerfs of the cabinet's bends: the cutter's width, centre to centre, the skin left on the outer face."""

    def __init__(self, kerf: tuple, thickness: float, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("Kerf settings"))
        self.thickness = thickness
        layout = QVBoxLayout(self)
        note = QLabel(tr("For every bent edge of this cabinet."))
        note.setWordWrap(True)
        layout.addWidget(note)
        form = QFormLayout()
        layout.addLayout(form)
        self.width = NumberBox(1, 30, 0.5, 1, " mm")
        self.pitch = NumberBox(2, 100, 0.5, 1, " mm")
        self.skin = NumberBox(0.5, 10, 0.5, 1, " mm")
        for box, value in zip((self.width, self.pitch, self.skin), kerf):
            box.setValue(value)
        self.width.setToolTip(tr("The cutter's diameter or the saw blade: how wide a kerf is"))
        self.pitch.setToolTip(tr("From the middle of one kerf to the middle of the next"))
        self.skin.setToolTip(tr("What is left of the board on its outer face under a kerf"))
        form.addRow(tr("Cutter width"), NumberField(self.width))
        form.addRow(tr("Kerf spacing"), NumberField(self.pitch))
        form.addRow(tr("Skin left"), NumberField(self.skin))
        self.smallest = QLabel("")
        self.smallest.setObjectName("hint")
        self.smallest.setWordWrap(True)
        layout.addWidget(self.smallest)
        self.default = QCheckBox(tr("Use these for new bends too"))
        layout.addWidget(self.default)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        for box in (self.width, self.pitch, self.skin):
            box.valueChanged.connect(self._show)
        self._show()

    def values(self) -> tuple[float, float, float]:
        return round(self.width.value(), 1), round(self.pitch.value(), 1), round(self.skin.value(), 1)

    def _show(self) -> None:
        width, pitch, skin = self.values()
        if pitch <= width or skin >= self.thickness - 1:
            self.smallest.setText("⚠ " + tr("The kerfs must be further apart than they are wide, and the skin thinner "
                                             "than the board."))
            return
        smallest = max(B.min_radius(self.thickness, width, pitch, skin), self.thickness + 1)
        self.smallest.setText(tr("{depth} mm deep in this {thickness} mm board; the tightest radius they close: "
                                 "{radius} mm.", depth=f"{self.thickness - skin:g}", thickness=f"{self.thickness:g}",
                                 radius=f"{smallest:.0f}"))


__all__ = ["KerfDialog"]
