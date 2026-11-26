"""The new left panel (November 2026, in trial: Settings › General › "New panel").

The cabinet at a glance instead of thirteen steps one under the other: its name and size, a drawing of it from the
front (click a door, a shelf or a board: "This part" opens for a cabinet in the model, the step that sets it for a new
one), its sizes as chips, every step as a tile with its summary, and a search box that finds any setting by its name.
A tile, a chip or a search result opens the steps as they are, with "‹ Overview" above them to come back. Nothing is
moved or copied: the steps, "This part" and the buttons at the bottom are the panel's own. Off, the panel is as it was.
"""
from typing import Any

from mobilya.domain.cabinet import Cabinet
from mobilya.i18n import tr
from .qt import (
    QBrush, QColor, QComboBox, QCompleter, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPainter, QPen, QPushButton, QRectF,
    QSizePolicy, QStringListModel, Qt, QToolButton, QVBoxLayout, QWidget, Signal,
)

PREFERENCE = "modern_panel"
BOARD = QColor("#d9bf8f")
BOARD_EDGE = QColor("#9c8157")
DOOR = QColor(37, 99, 168, 60)
DOOR_EDGE = QColor("#2563a8")
DRAWER = QColor(214, 140, 60, 70)
DRAWER_EDGE = QColor("#b86a1f")
HOVER = QColor(37, 99, 168, 110)
MARGIN = 10.0
# The steps' marks on the tiles (plain symbols every Windows font has).
GLYPHS = {"type": "▣", "size": "↔", "inside": "☰", "doors": "▯", "drawers": "▤", "base": "▁", "accessories": "◔",
          "joints": "⊕", "materials": "◧", "back": "▭", "fillers": "▮", "position": "⌖", "tops": "▔"}
# What a part clicked in a new cabinet's drawing opens (no model yet: no "This part").
ROLE_STEPS = (("door_", "doors"), ("drawer_", "doors"), ("shelf_", "inside"), ("ishelf_", "inside"),
              ("upright_", "inside"), ("partition_", "inside"), ("divider", "inside"), ("plinth", "base"),
              ("leg", "base"), ("back", "back"), ("filler", "fillers"), ("top", "tops"))


def step_of_role(role: str) -> str:
    """The step that sets a part of this role ("size" for the carcass itself)."""
    return next((step for prefix, step in ROLE_STEPS if role.startswith(prefix)), "size")


class FrontView(QWidget):
    """The cabinet from the front, to scale: its boards and its fronts; a click names the part under the mouse."""
    part_clicked = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setMouseTracking(True)
        self.setMinimumHeight(220)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cabinet: Cabinet | None = None
        self.error = ""
        self._boards: list[tuple[str, tuple[float, float, float, float], str]] = []
        self._hover = ""
        self._names: dict[str, str] = {}

    def set_cabinet(self, cabinet: Cabinet | None, error: str = "") -> None:
        self.cabinet, self.error = cabinet, error
        self._boards, self._names = [], {}
        if cabinet is not None:
            try:
                parts = cabinet.parts()
            except ValueError as exc:
                parts, self.error = (), str(exc)
            for part in parts:
                if part.bought or part.group in ("drawer", "back", "hardware"):
                    continue
                x, _, z = part.position
                kind = "front" if part.group == "front" else "board"
                if kind == "board" and part.thickness_axis == "Y":
                    continue                    # a board lying across the front (a rail): hidden by the fronts
                self._boards.append((part.role, (x, x + part.size[0], z, z + part.size[2]), kind))
                self._names[part.role] = part.display_name
        self._hover = ""
        self.update()

    # ------------------------------------------------------------------ geometry
    def _extent(self) -> tuple[float, float, float, float]:
        xs = [v for _, b, _ in self._boards for v in b[:2]] or [0.0, 1.0]
        zs = [v for _, b, _ in self._boards for v in b[2:]] or [0.0, 1.0]
        return min(xs), max(xs), min(zs), max(zs)

    def _rect(self, box: tuple[float, float, float, float]) -> QRectF:
        x0, x1, z0, z1 = self._extent()
        width, height = max(x1 - x0, 1.0), max(z1 - z0, 1.0)
        s = min((self.width() - 2 * MARGIN) / width, (self.height() - 2 * MARGIN) / height)
        left = (self.width() - width * s) / 2
        bottom = (self.height() + height * s) / 2
        return QRectF(left + (box[0] - x0) * s, bottom - (box[3] - z0) * s, (box[1] - box[0]) * s,
                      (box[3] - box[2]) * s)

    def part_at(self, x: float, y: float) -> str:
        """The part under a point of the drawing: a front over the boards behind it, a thin board over a big one."""
        found = [(kind != "front", (b[1] - b[0]) * (b[3] - b[2]), role) for role, b, kind in self._boards
                 if self._rect(b).adjusted(-2, -2, 2, 2).contains(x, y)]
        return min(found)[2] if found else ""

    # ------------------------------------------------------------------ drawing
    def paintEvent(self, _event: Any) -> None:  # noqa: N802 - Qt API
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self._boards:
            painter.setPen(QColor("#6b7a8c"))
            painter.drawText(self.rect().adjusted(8, 8, -8, -8), int(Qt.AlignmentFlag.AlignCenter |
                             Qt.TextFlag.TextWordWrap), self.error or tr("The cabinet is drawn here."))
            painter.end()
            return
        for role, box, kind in sorted(self._boards, key=lambda b: b[2] == "front"):
            rect = self._rect(box)
            if kind == "front":
                drawer = role.startswith("drawer_")
                fill = DRAWER if drawer else DOOR
                edge = DRAWER_EDGE if drawer else DOOR_EDGE
            else:
                fill, edge = BOARD, BOARD_EDGE
            if role == self._hover:
                fill = HOVER
            painter.setPen(QPen(edge, 1.2))
            painter.setBrush(QBrush(fill))
            painter.drawRect(rect)
            if kind == "front" and role.startswith("drawer_") and rect.width() > 24:
                y = rect.top() + min(10.0, rect.height() / 3)
                painter.setPen(QPen(DRAWER_EDGE, 2.4))
                painter.drawLine(int(rect.center().x() - rect.width() / 6), int(y),
                                 int(rect.center().x() + rect.width() / 6), int(y))
        painter.end()

    # ------------------------------------------------------------------ mouse
    def mouseMoveEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        point = event.position() if hasattr(event, "position") else event.pos()
        role = self.part_at(point.x(), point.y())
        if role != self._hover:
            self._hover = role
            self.setToolTip(self._names.get(role, ""))
            self.update()

    def leaveEvent(self, _event: Any) -> None:  # noqa: N802 - Qt API
        if self._hover:
            self._hover = ""
            self.update()

    def mousePressEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        point = event.position() if hasattr(event, "position") else event.pos()
        role = self.part_at(point.x(), point.y())
        if role:
            self.part_clicked.emit(role)


class Overview(QWidget):
    """``step_requested(key)``: open a step; ``field_requested(key)``: open the step of a field and go to it;
    ``part_requested(role)``: a part clicked in the drawing; ``cabinet_requested(name)``: another cabinet of the
    project chosen ("" for a new one)."""
    cabinet_requested = Signal(str)
    step_requested = Signal(str)
    field_requested = Signal(str)
    part_requested = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("overview")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 4, 0)
        layout.setSpacing(8)
        self.search = QLineEdit()
        self.search.setObjectName("search")
        self.search.setPlaceholderText(tr("🔍  What do you want to change? Search a setting…"))
        self.search.setClearButtonEnabled(True)
        for button in self.search.findChildren(QToolButton):      # read by its name, never as a bare sign
            button.setAccessibleName(tr("Clear"))
        self._entries: dict[str, tuple[str, str]] = {}
        self._model = QStringListModel()
        self.completer = QCompleter(self._model, self)
        self.completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.completer.setFilterMode(Qt.MatchFlag.MatchContains)
        self.completer.setMaxVisibleItems(12)
        self.completer.activated.connect(self._chosen)
        self.search.setCompleter(self.completer)
        self.search.returnPressed.connect(lambda: self._chosen(self.search.text()))
        layout.addWidget(self.search)
        self.switcher = QComboBox()             # the project's cabinets, one click from each other
        self.switcher.setObjectName("switcher")
        self.switcher.setToolTip(tr("Another cabinet of the project, or a new one"))
        self.switcher.activated.connect(lambda index: self.cabinet_requested.emit(
            str(self.switcher.itemData(index) or "")))
        layout.addWidget(self.switcher)
        card = QWidget()
        card.setObjectName("overviewCard")
        inner = QVBoxLayout(card)
        inner.setContentsMargins(10, 8, 10, 10)
        inner.setSpacing(6)
        self.title = QLabel("")
        self.title.setObjectName("overviewTitle")
        self.title.setWordWrap(True)
        inner.addWidget(self.title)
        self.front = FrontView()
        self.front.part_clicked.connect(self.part_requested)
        inner.addWidget(self.front, 1)
        self.front_hint = QLabel("")
        self.front_hint.setObjectName("hint")
        self.front_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.front_hint.setWordWrap(True)
        inner.addWidget(self.front_hint)
        chips = QHBoxLayout()
        chips.setSpacing(6)
        self.chips: dict[str, QPushButton] = {}
        words = {"width": tr("Width"), "height": tr("Height"), "depth": tr("Depth")}
        for key in ("width", "height", "depth"):
            chip = QPushButton(words[key])
            chip.setAccessibleName(words[key])
            chip.setObjectName("chip")
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            chip.clicked.connect(lambda _=False, k=key: self.field_requested.emit(k))
            self.chips[key] = chip
            chips.addWidget(chip)
        inner.addLayout(chips)
        layout.addWidget(card, 3)
        self.tiles_host = QWidget()
        self.tiles = QGridLayout(self.tiles_host)
        self.tiles.setContentsMargins(0, 0, 0, 0)
        self.tiles.setSpacing(6)
        layout.addWidget(self.tiles_host)
        self._tile_buttons: dict[str, QToolButton] = {}

    # ------------------------------------------------------------------ filling
    def refresh(self, cabinet: Cabinet | None, error: str, name: str, editing: bool, sections: list,
                fields: list[tuple[str, str, str]], cabinets: list[tuple[str, str]] = (),
                selected: str = "") -> None:
        """Show this cabinet. ``sections``: the steps shown, in the user's order; ``fields``: (label, field key,
        step title) of every setting the search can find; ``cabinets``: (name, label) of the project's cabinets."""
        self.switcher.blockSignals(True)
        self.switcher.clear()
        for key, label in cabinets:
            self.switcher.addItem(tr("Cabinet: {name}", name=label or key), key)
        self.switcher.addItem(tr("＋ New cabinet"), "")
        self.switcher.setCurrentIndex(max(self.switcher.findData(selected if editing else ""), 0))
        self.switcher.blockSignals(False)
        self.switcher.setVisible(bool(cabinets))
        if editing:
            self.title.setText(tr("✎ {name}", name=name or tr("Cabinet")))
            self.front_hint.setText(tr("Click a door, a shelf or a board: 'This part' opens for it."))
        else:
            self.title.setText(tr("＋ New cabinet") + (f" · {name}" if name else ""))
            self.front_hint.setText(tr("Click a part: the step that sets it opens."))
        self.front.set_cabinet(cabinet, error)
        if cabinet is not None:
            sizes = {"width": cabinet.width, "height": cabinet.height, "depth": cabinet.depth}
            words = {"width": tr("Width"), "height": tr("Height"), "depth": tr("Depth")}
            for key, chip in self.chips.items():
                chip.setText(f"{words[key]}  {float(sizes[key]):g}")
                chip.setToolTip(tr("Change the {size}", size=words[key].lower()))
        for chip in self.chips.values():
            chip.setVisible(cabinet is not None)
        self._fill_tiles(sections)
        self._entries = {}
        for section in sections:
            self._entries[tr("Step: {title}", title=section.title)] = ("step", section.key)
        for label, key, step in fields:
            self._entries.setdefault(f"{label} — {step}", ("field", key))
        self._model.setStringList(list(self._entries))

    def _fill_tiles(self, sections: list) -> None:
        for button in self._tile_buttons.values():
            self.tiles.removeWidget(button)
            button.hide()
        for index, section in enumerate(sections):
            button = self._tile_buttons.get(section.key)
            if button is None:
                button = QToolButton()
                button.setObjectName("tile")
                button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
                button.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)   # never widens
                button.setCursor(Qt.CursorShape.PointingHandCursor)
                button.clicked.connect(lambda _=False, k=section.key: self.step_requested.emit(k))
                self._tile_buttons[section.key] = button
            summary = section.summary or ""
            short = summary if len(summary) <= 22 else summary[:21].rstrip() + "…"
            button.setText(f"{GLYPHS.get(section.key, '•')}  {section.title}" + (f"\n{short}" if short else ""))
            button.setToolTip(f"{section.title}: {summary}" if summary else section.title)
            self.tiles.addWidget(button, index // 2, index % 2)
            button.show()

    def _chosen(self, text: str) -> None:
        found = self._entries.get(text)
        if found is None:
            matches = [t for t in self._entries if text.strip().casefold() in t.casefold()] if text.strip() else []
            found = self._entries.get(matches[0]) if matches else None
        if found is None:
            return
        self.search.clear()
        kind, key = found
        (self.step_requested if kind == "step" else self.field_requested).emit(key)


__all__ = ["FrontView", "Overview", "PREFERENCE", "step_of_role"]
