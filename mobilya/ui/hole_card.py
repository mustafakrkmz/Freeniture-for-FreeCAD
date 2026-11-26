"""The card of a clicked hole in "This part" (November 2026): what the hole is, and changing it on this part.

A click on a hole the drilling rules made opens this card at the top of the page: the hole in words (what it is, its
size, the face, the joint), and its diameter, depth and place on its face (from the face's left and bottom edges, as
the drilling plan draws it) to change; "Remove this hole" leaves it out; "Back to the rule" puts it back as the rules
drill it. Every change is one part exception of the part (``<role>/holes``, one Undo step), checked by the drilling
plan; the mating hole in the other board stays as the rules make it. The card asks the page (``requested``) and shows
every change of its fields on the part in the 3D view (``preview``).
"""
from typing import Any

from mobilya import i18n
from mobilya.i18n import tr
from .fields import NumberBox, NumberField
from .qt import QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, Signal

CONNECTOR_PURPOSES = ("cam_housing", "cam_channel", "cam_bolt", "dowel_edge", "dowel_face", "confirmat_through",
                      "confirmat_pilot")


def _n(value: float) -> str:
    return i18n.number(round(float(value), 1))


class HoleCard(QFrame):
    """``requested(dict)``: {"spot", "action": "change" | "off" | "reset", "diameter", "depth", "u", "v"};
    ``preview(dict)``: the same values while they are typed; ``closed()``."""
    requested = Signal(object)
    preview = Signal(object)
    closed = Signal()

    def __init__(self, spot: Any) -> None:
        super().__init__()
        self.spot = spot
        self.setObjectName("holeCard")
        self.setStyleSheet("QFrame#holeCard { background: #eef5fc; border: 1px solid #9cc3e6; border-radius: 6px; } "
                           "QFrame#holeCard > QLabel { color: #263445; }")
        column = QVBoxLayout(self)
        column.setContentsMargins(8, 6, 8, 8)
        column.setSpacing(5)
        info = spot.info
        lines = info.lines() if info is not None else [spot.purpose]
        title = QLabel("ⓘ " + lines[0])
        title.setStyleSheet("font-weight: 650;")
        title.setWordWrap(True)
        column.addWidget(title)
        rest = QLabel("\n".join(lines[1:]))
        rest.setWordWrap(True)
        rest.setObjectName("hint")
        column.addWidget(rest)
        if spot.changed:
            changed = QLabel(tr("Changed on this part; the rule drills it Ø{diameter} × {depth} mm.",
                                diameter=_n(spot.rule_diameter), depth=_n(spot.rule_depth)))
            changed.setObjectName("warning")
            changed.setWordWrap(True)
            column.addWidget(changed)
        grid = QGridLayout()
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(4)
        self.boxes: dict[str, NumberBox] = {}
        rows = (("diameter", tr("Diameter"), spot.diameter, 1, 60, 0.5),
                ("depth", tr("Depth"), spot.depth, 0.5, 3000, 1),
                ("u", tr("From the {edge} edge", edge=spot.left), spot.u, -10000, 10000, 1),
                ("v", tr("From the {edge} edge", edge=spot.bottom), spot.v, -10000, 10000, 1))
        for row, (key, label, value, low, high, step) in enumerate(rows):
            box = NumberBox(low, high, step, 1, " mm")
            box.setValue(float(value))
            box.setMinimumHeight(28)
            box.valueChanged.connect(self._typed)
            self.boxes[key] = box
            grid.addWidget(QLabel(label), row, 0)
            grid.addWidget(NumberField(box), row, 1)
        column.addLayout(grid)
        if spot.purpose in CONNECTOR_PURPOSES:
            note = QLabel(tr("The mating hole in the other board stays as the rules drill it."))
            note.setObjectName("hint")
            note.setWordWrap(True)
            column.addWidget(note)
        buttons = QHBoxLayout()
        buttons.setSpacing(6)
        self.apply_button = QPushButton("✓  " + tr("Apply"))
        self.apply_button.setObjectName("primary")
        self.apply_button.setMinimumHeight(30)
        self.apply_button.setToolTip(tr("Drill this hole with these values on this part (one Undo step)"))
        self.apply_button.clicked.connect(lambda: self._ask("change"))
        buttons.addWidget(self.apply_button, 1)
        self.remove_button = QPushButton("✕  " + tr("Remove this hole"))
        self.remove_button.setObjectName("danger")
        self.remove_button.setMinimumHeight(30)
        self.remove_button.setToolTip(tr("This hole is not drilled on this part (one Undo step)"))
        self.remove_button.clicked.connect(lambda: self._ask("off"))
        buttons.addWidget(self.remove_button)
        column.addLayout(buttons)
        last = QHBoxLayout()
        self.reset_button = QPushButton("↺  " + tr("Back to the rule"))
        self.reset_button.setObjectName("link")
        self.reset_button.setVisible(spot.changed)
        self.reset_button.clicked.connect(lambda: self._ask("reset"))
        last.addWidget(self.reset_button)
        last.addStretch(1)
        self.close_button = QPushButton(tr("Close"))
        self.close_button.setObjectName("link")
        self.close_button.clicked.connect(self.closed.emit)
        last.addWidget(self.close_button)
        column.addLayout(last)

    def values(self) -> dict:
        return {key: float(box.value()) for key, box in self.boxes.items()}

    def _typed(self, *_: Any) -> None:
        self.preview.emit({"spot": self.spot, **self.values()})

    def _ask(self, action: str) -> None:
        self.requested.emit({"spot": self.spot, "action": action, **self.values()})


__all__ = ["HoleCard"]
