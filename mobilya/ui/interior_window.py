"""The shelves-and-uprights window (November 2026, interior layout stage 3).

The cabinet from the front, to scale: its boards, and every space that is not split a box to click (Ctrl+click adds or
takes out, Shift+click adds). The tools split the chosen spaces horizontally (shelves) or vertically (uprights) into
equal spaces, merge spaces side by side, choose the space around the chosen one and set the sizes of the spaces a split
made (= an equal share, a size in mm). An upright on or under a shelf on pins asks first whether that shelf may become
fixed (it then stays fixed); a merge with boards inside asks first too. Every step is undone and redone in the
window; OK hands the cabinet to the form (``result``). The work itself is ``services.interior_editor``.

Stage 4: the second tab puts doors and drawers on the chosen spaces (one door over them, one on each, two doors
meeting in the middle, a drawer in each) and takes them off; the map then shows the fronts over the spaces.
"""
from typing import Any, Callable

from mobilya.domain import interior_tree as tree
from mobilya.domain.cabinet import Cabinet
from mobilya.i18n import tr
from mobilya.services import interior_editor as editor
from .qt import (
    QBrush, QColor, QDialog, QDialogButtonBox, QFont, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPainter, QPen,
    QGridLayout, QPointF, QPushButton, QRectF, QSizePolicy, QSpinBox, Qt, QTabWidget, QToolButton, QVBoxLayout,
    QWidget, Signal,
)

BOARD = QColor("#c9a46a")
FIXED = QColor("#9c7440")
LOCKED = QColor("#6d4c26")
SPACE = QColor("#fbf8f2")
HOVER = QColor("#e3eefa")
SELECTED = QColor("#f2a46b")
EDGE = QColor("#5b5048")
TEXT = QColor("#3d3530")
DOOR = QColor(74, 122, 176, 70)
DRAWER = QColor(196, 120, 60, 80)
FRONT_EDGE = QColor("#2f5a8a")
FITTING = QColor("#7d8a99")
MARGIN = 26.0


class InteriorMap(QWidget):
    """``selection_changed()``: ``selected`` (space names) changed."""
    selection_changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setMouseTracking(True)
        self.setMinimumSize(460, 460)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.cabinet: Cabinet | None = None
        self.spaces: list[editor.Space] = []
        self.selected: list[str] = []
        self._hover: str | None = None
        self.show_fronts = False                # the doors and drawers tab: the fronts over the spaces
        self.fronts: list[editor.FrontBox] = []
        self.fittings: list = []                 # November 2026: the rails, baskets and trouser racks of the gaps
        self.margin = MARGIN

    def set_cabinet(self, cabinet: Cabinet, keep: list[str] | None = None) -> None:
        self.cabinet = cabinet
        self.spaces = editor.spaces(cabinet)
        self.fronts = editor.fronts(cabinet)
        self.fittings = editor.fittings(cabinet)
        names = {space.name for space in self.spaces}
        self.selected = [name for name in (self.selected if keep is None else keep) if name in names]
        self._hover = None
        self.update()
        self.selection_changed.emit()

    def select(self, names: list[str]) -> None:
        known = {space.name for space in self.spaces}
        self.selected = [name for name in names if name in known]
        self.update()
        self.selection_changed.emit()

    # ------------------------------------------------------------------ geometry
    def _scale(self) -> tuple[float, float, float]:
        cabinet = self.cabinet
        width, height = float(cabinet.width), float(cabinet.height)
        s = min((self.width() - 2 * self.margin) / width, (self.height() - 2 * self.margin) / height)
        left = (self.width() - width * s) / 2
        bottom = (self.height() + height * s) / 2
        return s, left, bottom

    def _rect(self, x0: float, x1: float, z0: float, z1: float) -> QRectF:
        s, left, bottom = self._scale()
        return QRectF(left + x0 * s, bottom - z1 * s, (x1 - x0) * s, (z1 - z0) * s)

    def space_at(self, x: float, y: float) -> str | None:
        if self.cabinet is None:
            return None
        for space in self.spaces:
            if self._rect(*space.box).contains(x, y):
                return space.name
        return None

    # ------------------------------------------------------------------ drawing
    def paintEvent(self, _event: Any) -> None:  # noqa: N802 - Qt API
        if self.cabinet is None:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        cabinet = self.cabinet
        locked = set(cabinet.fixed_shelves)
        for part in cabinet.parts():
            if part.group not in ("carcass", "shelf") or part.thickness_axis not in ("X", "Z") or part.bought:
                continue
            x0, z0 = part.position[0], part.position[2]
            rect = self._rect(x0, x0 + part.size[0], z0, z0 + part.size[2])
            fixed = part.group == "shelf" and cabinet.shelf_fixed(part.role)
            colour = LOCKED if part.role in locked else (FIXED if fixed else BOARD)
            painter.setPen(QPen(EDGE, 1))
            painter.setBrush(QBrush(colour))
            painter.drawRect(rect)
        font = QFont(self.font())
        font.setPointSizeF(max(7.0, font.pointSizeF() - 1))
        painter.setFont(font)
        for space in self.spaces:
            rect = self._rect(*space.box)
            colour = SELECTED if space.name in self.selected else (HOVER if space.name == self._hover else SPACE)
            painter.setPen(QPen(EDGE, 1, Qt.PenStyle.DotLine))
            painter.setBrush(QBrush(colour))
            painter.drawRect(rect.adjusted(1, 1, -1, -1))
            words = f"{space.width:.0f} × {space.height:.0f}"
            if rect.width() > painter.fontMetrics().horizontalAdvance(words) + 6 and rect.height() > 16:
                painter.setPen(TEXT)
                painter.drawText(rect, int(Qt.AlignmentFlag.AlignCenter), words)
        if self.show_fronts:
            self._paint_fronts(painter)
        painter.end()

    def _paint_fittings(self, painter: QPainter) -> None:
        """November 2026: a hanging rail (a tube under the board above), a pull-out basket (a wire box at the bottom),
        a trouser rack (its bars) in their gaps."""
        for kind, box in self.fittings:
            rect = self._rect(*box).adjusted(6, 6, -6, -6)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            if kind == "rail":
                painter.setPen(QPen(FITTING, 4))
                y = rect.top() + min(14.0, rect.height() / 6)
                painter.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))
                painter.setPen(QPen(FITTING, 1.5))
                for x in (rect.left() + rect.width() / 3, rect.left() + rect.width() * 2 / 3):
                    painter.drawLine(QPointF(x, y), QPointF(x - 14, y + 18))
                    painter.drawLine(QPointF(x, y), QPointF(x + 14, y + 18))
                    painter.drawLine(QPointF(x - 14, y + 18), QPointF(x + 14, y + 18))
            elif kind == "basket":
                basket = QRectF(rect.left(), rect.bottom() - rect.height() * 0.45, rect.width(), rect.height() * 0.45)
                painter.setPen(QPen(FITTING, 1.5))
                painter.drawRect(basket)
                step = max(basket.width() / 8, 6.0)
                x = basket.left() + step
                while x < basket.right() - 2:
                    painter.drawLine(QPointF(x, basket.top()), QPointF(x, basket.bottom()))
                    x += step
            else:
                painter.setPen(QPen(FITTING, 3))
                rows = 5
                for index in range(rows):
                    y = rect.top() + rect.height() * (index + 1) / (rows + 1)
                    painter.drawLine(QPointF(rect.left() + 10, y), QPointF(rect.right(), y))
                painter.drawLine(QPointF(rect.left() + 10, rect.top()), QPointF(rect.left() + 10, rect.bottom()))

    def _paint_fronts(self, painter: QPainter) -> None:
        """Every door (its opening lines meet at the hinge edge) and drawer front, see-through over the spaces."""
        self._paint_fittings(painter)
        for front in self.fronts:
            rect = self._rect(*front.box)
            painter.setPen(QPen(FRONT_EDGE, 2))
            painter.setBrush(QBrush(DOOR if front.kind == "door" else DRAWER))
            painter.drawRect(rect.adjusted(2, 2, -2, -2))
            painter.setPen(QPen(FRONT_EDGE, 1, Qt.PenStyle.DashLine))
            if front.kind == "drawer":
                middle = rect.center()
                half = min(rect.width() / 5, 30)
                painter.setPen(QPen(FRONT_EDGE, 3))
                painter.drawLine(QPointF(middle.x() - half, rect.top() + 10), QPointF(middle.x() + half,
                                                                                    rect.top() + 10))
                continue
            corners = {"left": (rect.topLeft(), rect.bottomLeft(), QPointF(rect.right(), rect.center().y())),
                       "right": (rect.topRight(), rect.bottomRight(), QPointF(rect.left(), rect.center().y())),
                       "top": (rect.topLeft(), rect.topRight(), QPointF(rect.center().x(), rect.bottom())),
                       "bottom": (rect.bottomLeft(), rect.bottomRight(), QPointF(rect.center().x(), rect.top()))}
            first, second, tip = corners.get(front.hinge, corners["left"])
            painter.drawLine(first, tip)
            painter.drawLine(second, tip)

    # ------------------------------------------------------------------ mouse
    def mouseMoveEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        point = event.position() if hasattr(event, "position") else event.pos()
        hover = self.space_at(point.x(), point.y())
        if hover != self._hover:
            self._hover = hover
            self.update()

    def mousePressEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        point = event.position() if hasattr(event, "position") else event.pos()
        name = self.space_at(point.x(), point.y())
        modifiers = event.modifiers()
        if name is None:
            if not modifiers:
                self.select([])
            return
        if modifiers & Qt.KeyboardModifier.ControlModifier:
            self.select([n for n in self.selected if n != name] if name in self.selected else self.selected + [name])
        elif modifiers & Qt.KeyboardModifier.ShiftModifier:
            self.select(self.selected + ([name] if name not in self.selected else []))
        else:
            self.select([name])


class InteriorPreview(InteriorMap):
    """November 2026: the cabinet's spaces (with its doors and drawers on the fronts step) small in the form's step, to
    see at a glance; a click opens the window on the space clicked (``clicked(names)``)."""
    clicked = Signal(list)

    def __init__(self, fronts: bool = False) -> None:
        super().__init__()
        self.setMinimumSize(160, 260)
        self.setMaximumHeight(300)
        self.margin = 6.0
        self.show_fronts = fronts
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.error = ""

    def show_cabinet(self, cabinet: Cabinet | None, error: str = "") -> None:
        self.error = error
        if cabinet is None:
            self.cabinet, self.spaces, self.fronts, self.fittings = None, [], [], []
            self.update()
            return
        try:
            self.set_cabinet(cabinet, [])
        except (ValueError, KeyError, TypeError) as exc:
            self.show_cabinet(None, str(exc))

    def paintEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        if self.cabinet is None:
            painter = QPainter(self)
            painter.setPen(TEXT)
            painter.drawText(QRectF(self.rect()).adjusted(8, 8, -8, -8),
                             int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap),
                             self.error or tr("Correct the cabinet first."))
            painter.end()
            return
        super().paintEvent(event)

    def mousePressEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        point = event.position() if hasattr(event, "position") else event.pos()
        name = self.space_at(point.x(), point.y()) if self.cabinet is not None else None
        self.clicked.emit([name] if name else [])


class InteriorWindow(QDialog):
    """``result()``: the cabinet as the window left it. ``ask(question) -> bool`` asks the user (a message box).
    ``tab``: 0 the shelves and uprights, 1 the doors and drawers (November 2026: the form opens either)."""

    def __init__(self, cabinet: Cabinet, parent: QWidget | None = None,
                 ask: Callable[[str], bool] | None = None, tab: int = 0, selected: list | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("Shelves, uprights, doors and drawers"))
        self.resize(1040, 720)
        self.history: list[Cabinet] = [cabinet]
        self.index = 0
        self.ask = ask or self._question
        self.tools: dict[str, QToolButton] = {}         # November 2026: every tool by its name (its tile)
        body = QHBoxLayout(self)
        self.map = InteriorMap()
        self.map.selection_changed.connect(self._selection_changed)
        body.addWidget(self.map, 3)
        outer = QVBoxLayout()
        self.tabs = QTabWidget()
        self.tabs.addTab(self._boards_tab(), tr("Shelves and uprights"))
        self.tabs.addTab(self._fronts_tab(), tr("Doors and drawers"))
        self.tabs.currentChanged.connect(self._tab_changed)
        outer.addWidget(self.tabs)
        self.chosen = QLabel("")
        self.chosen.setWordWrap(True)
        outer.addWidget(self.chosen)
        steps = QHBoxLayout()
        self.undo_button = QPushButton(tr("Undo"))
        self.undo_button.clicked.connect(self.undo)
        self.redo_button = QPushButton(tr("Redo"))
        self.redo_button.clicked.connect(self.redo)
        steps.addWidget(self.undo_button)
        steps.addWidget(self.redo_button)
        outer.addLayout(steps)
        self.message = QLabel("")
        self.message.setWordWrap(True)
        outer.addWidget(self.message)
        outer.addStretch()
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)
        body.addLayout(outer, 2)
        self.map.set_cabinet(cabinet)
        if tab:
            self.tabs.setCurrentIndex(tab)
        if selected:
            self.map.select(list(selected))
        self._enable()

    # ------------------------------------------------------------------ the tools as tiles
    def _tool(self, name: str, tip: str, slot: Callable[[], None]) -> QToolButton:
        """A tool as a tile: its picture and word (``choice_icons``), its words the tooltip; a tool that cannot work
        on the chosen spaces is greyed and its tooltip says why (``_enable``)."""
        from mobilya.ui import choice_icons
        from .qt import QSize
        button = QToolButton()
        button.setObjectName("choiceTile")
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        button.setIcon(choice_icons.icon("tool", name))
        button.setIconSize(QSize(40, 29))
        button.setText(choice_icons.short("tool", name))
        button.setAccessibleName(tip)
        button.setMinimumHeight(54)
        button.setMinimumWidth(64)
        button.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        button.clicked.connect(slot)
        button._tip = tip
        button.setToolTip(tip)
        self.tools[name] = button
        return button

    @staticmethod
    def _grid(buttons: list, columns: int = 3) -> QWidget:
        holder = QWidget()
        grid = QGridLayout(holder)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(4)
        for index, button in enumerate(buttons):
            grid.addWidget(button, index // columns, index % columns)
        for column in range(columns):
            grid.setColumnStretch(column, 1)
        return holder

    @staticmethod
    def _head(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("subhead")
        font = label.font()
        font.setBold(True)
        label.setFont(font)
        return label

    def _boards_tab(self) -> QWidget:
        page = QWidget()
        side = QVBoxLayout(page)
        hint = QLabel(tr("Click a space (Ctrl+click: more spaces), then split it into shelves or uprights, or merge "
                         "spaces side by side. An upright stands only on fixed shelves: you are asked first."))
        hint.setWordWrap(True)
        hint.setObjectName("hint")
        side.addWidget(hint)
        row = QHBoxLayout()
        row.addWidget(QLabel(tr("Into")))
        self.count = QSpinBox()
        self.count.setRange(2, 20)
        self.count.setValue(2)
        row.addWidget(self.count)
        row.addWidget(QLabel(tr("equal parts")))
        row.addStretch()
        side.addLayout(row)
        self.shelves_button = self._tool("shelves", tr("Split horizontally (shelves)"), lambda: self.split("z"))
        self.uprights_button = self._tool("uprights", tr("Split vertically (uprights)"), lambda: self.split("x"))
        self.merge_button = self._tool("merge", tr("Merge the spaces"), self.merge)
        self.parent_button = self._tool("parent", tr("Choose the space around it"), self.choose_parent)
        side.addWidget(self._grid([self.shelves_button, self.uprights_button, self.merge_button, self.parent_button],
                                  4))
        side.addWidget(QLabel(tr("Sizes of the spaces beside it (from the left or the bottom; = an equal share)")))
        sizes = QHBoxLayout()
        self.sizes = QLineEdit()
        self.sizes.returnPressed.connect(self.apply_sizes)
        sizes.addWidget(self.sizes, 1)
        self.sizes_button = QPushButton(tr("Apply"))
        self.sizes_button.clicked.connect(self.apply_sizes)
        sizes.addWidget(self.sizes_button)
        side.addLayout(sizes)
        side.addStretch()
        return page

    def _fronts_tab(self) -> QWidget:
        """November 2026: the doors (as the form's door map made them, and over the spaces), their fit and hinge edge,
        the drawers and the fittings of the gaps (the form's gap map), all on the chosen spaces."""
        from mobilya.ui import choice_icons
        page = QWidget()
        side = QVBoxLayout(page)
        hint = QLabel(tr("Choose spaces, then use a tool. A greyed tool says on its tooltip what it waits for; the "
                         "doors of a bay set by their number stay the form's."))
        hint.setWordWrap(True)
        hint.setObjectName("hint")
        side.addWidget(hint)
        side.addWidget(self._head(tr("Doors")))
        doors = [("door", tr("One door over them"), lambda: self._fronts(lambda c, n: editor.add_door(c, n))),
                 ("each", tr("A door on each"), lambda: self._fronts(lambda c, n: editor.add_door(c, n, each=True))),
                 ("pair", tr("Make it two doors"), lambda: self._fronts(lambda c, n: editor.pair_door(c, n, True))),
                 ("single", tr("Make it one door"), lambda: self._fronts(lambda c, n: editor.pair_door(c, n, False))),
                 ("merge_doors", tr("One door instead of the doors on them (one row or one column)"),
                  lambda: self._fronts(editor.merge_doors)),
                 ("split", tr("A door on each gap of the door"),
                  lambda: self._fronts(lambda c, n: editor.split_door(c, n, "each"))),
                 ("rows", tr("A door on each row of the door, across its bays"),
                  lambda: self._fronts(lambda c, n: editor.split_door(c, n, "rows"))),
                 ("columns", tr("A door in each bay of the door, over its gaps"),
                  lambda: self._fronts(lambda c, n: editor.split_door(c, n, "columns"))),
                 ("remove", tr("Take the door off"), lambda: self._fronts(editor.remove_door))]
        made = [self._tool(name, tip, slot) for name, tip, slot in doors]
        side.addWidget(self._grid(made, 3))
        (self.door_button, self.doors_button, self.pair_button, self.single_button, self.merge_doors_button,
         self.split_button, self.rows_button, self.columns_button, self.no_door_button) = made
        # the one door on them: inside the opening or over the edges, and its hinge edge
        self.this_door = QWidget()
        door = QVBoxLayout(self.this_door)
        door.setContentsMargins(0, 0, 0, 0)
        door.addWidget(self._head(tr("This door")))
        self.fit_tiles = choice_icons.tiles("fit", (("overlay", tr("Over the carcass edges")),
                                                    ("inset", tr("Inside the opening (inset)"))), 2, compact=True)
        self.fit_tiles.currentIndexChanged.connect(
            lambda _i: self._door_setting("fit", self.fit_tiles.currentData()))
        door.addWidget(self.fit_tiles)
        self.hinge_tiles = choice_icons.tiles("hinge_side", (("left", tr("hinge|Left")), ("right", tr("hinge|Right")),
                                                            ("top", tr("hinge|Top")), ("bottom", tr("hinge|Bottom"))),
                                              4, compact=True)
        self.hinge_tiles.currentIndexChanged.connect(
            lambda _i: self._door_setting("hinge_side", self.hinge_tiles.currentData()))
        door.addWidget(self.hinge_tiles)
        side.addWidget(self.this_door)
        side.addWidget(self._head(tr("Drawers and fittings")))
        inside = [("drawer", tr("A drawer in each"), lambda: self._fronts(editor.add_drawer)),
                  ("rail", tr("A hanging rail in each gap"),
                   lambda: self._fronts(lambda c, n: editor.put_fitting(c, n, "rail"))),
                  ("basket", tr("A pull-out basket in each gap"),
                   lambda: self._fronts(lambda c, n: editor.put_fitting(c, n, "basket"))),
                  ("trouser", tr("A trouser rack in each gap"),
                   lambda: self._fronts(lambda c, n: editor.put_fitting(c, n, "trouser"))),
                  ("out", tr("Take the drawers and fittings out"), lambda: self._fronts(editor.take_out))]
        made = [self._tool(name, tip, slot) for name, tip, slot in inside]
        side.addWidget(self._grid(made, 3))
        self.drawer_button, self.rail_button, self.basket_button, self.trouser_button, self.no_drawer_button = made
        self.front_buttons = tuple(self.tools[name] for name, _, _ in doors + inside)
        side.addStretch()
        return page

    def _tab_changed(self, index: int) -> None:
        self.map.show_fronts = index == 1
        self.map.update()
        self._enable()

    def _fronts(self, step: Callable[[Cabinet, list[str]], editor.Change]) -> None:
        names = list(self.map.selected)
        self._apply(lambda confirm: step(self.cabinet(), names), names)

    def _door_setting(self, key: str, value: Any) -> None:
        if getattr(self, "_quiet", False) or not self.map.selected:
            return
        names = list(self.map.selected)
        self._apply(lambda confirm: editor.door_setting(self.cabinet(), names, key, value), names)

    # ------------------------------------------------------------------ state
    def cabinet(self) -> Cabinet:
        return self.history[self.index]

    def result(self) -> Cabinet:  # noqa: D401 - the dialog's outcome
        return self.cabinet()

    def _question(self, text: str) -> bool:
        answer = QMessageBox.question(self, tr("Shelves and uprights"), text)
        return answer == QMessageBox.StandardButton.Yes

    def say(self, text: str, error: bool = False) -> None:
        self.message.setText(("⚠ " if error else "") + text if text else "")
        self.message.setObjectName("error" if error else "hint")

    def _push(self, cabinet: Cabinet, keep: list[str]) -> None:
        self.history = self.history[:self.index + 1] + [cabinet]
        self.index += 1
        self.map.set_cabinet(cabinet, keep)
        self._enable()

    def _apply(self, step: Callable[[bool], editor.Change], keep: list[str]) -> bool:
        change = step(False)
        if change.question:
            if not self.ask(change.question):
                return False
            change = step(True)
        if change.cabinet is None:
            self.say(change.message, error=True)
            self._enable()
            return False
        if change.cabinet == self.cabinet():        # nothing changed (a door already so): no Undo step
            self.say(change.message, error=bool(change.message))
            return True
        self._push(change.cabinet, keep)
        self.say(change.message, error=bool(change.message))
        return True

    # ------------------------------------------------------------------ tools
    def split(self, axis: str) -> None:
        names = list(self.map.selected)
        count = self.count.value()
        first = names[0] if len(names) == 1 else ""
        keep = [f"{first}.1"] if first else []
        if self._apply(lambda confirm: editor.split(self.cabinet(), names, axis, count, confirm), keep) and first \
                and not self.map.selected:
            self.map.select([first])            # a gap of the bay split into shelves keeps its name for its lowest

    def merge(self) -> None:
        names = list(self.map.selected)
        self._apply(lambda confirm: editor.merge(self.cabinet(), names, confirm), [])

    def choose_parent(self) -> None:
        """All the spaces inside the space around the chosen one (then they can be merged with its neighbour)."""
        if not self.map.selected:
            return
        above = tree.parent(self.map.selected[0])
        if above is None:
            prefix = f"B{tree.space_parts(self.map.selected[0])[0] + 1}G"
            self.map.select([s.name for s in self.map.spaces if s.name.startswith(prefix)])
            return
        self.map.select([s.name for s in self.map.spaces if s.name.startswith(above + ".")])

    def apply_sizes(self) -> None:
        if not self.map.selected:
            self.say(tr("Choose a space first."), error=True)
            return
        owner = editor.parent_of(self.cabinet(), self.map.selected[0])
        text = self.sizes.text()
        self._apply(lambda confirm: editor.set_sizes(self.cabinet(), owner, text), list(self.map.selected))

    def undo(self) -> None:
        if self.index:
            self.index -= 1
            self.map.set_cabinet(self.cabinet(), list(self.map.selected))
            self._enable()
            self.say("")

    def redo(self) -> None:
        if self.index + 1 < len(self.history):
            self.index += 1
            self.map.set_cabinet(self.cabinet(), list(self.map.selected))
            self._enable()
            self.say("")

    # ------------------------------------------------------------------ view
    def _selection_changed(self) -> None:
        cabinet = self.cabinet()
        boxes = {space.name: space for space in self.map.spaces}
        lines = [f"{cabinet.space_label(name)} — {boxes[name].width:.0f} × {boxes[name].height:.0f} mm"
                 for name in self.map.selected if name in boxes]
        self.chosen.setText("\n".join(lines) if lines else tr("No space chosen."))
        if self.map.selected:
            self.sizes.setText(editor.sizes_text(cabinet, editor.parent_of(cabinet, self.map.selected[0])))
        else:
            self.sizes.clear()
        self._enable()

    # the doors-and-drawers tools by their name in ``editor.offer``
    OFFERS = {"door": "door", "each": "each", "pair": "pair", "single": "single", "merge_doors": "merge",
              "split": "split", "rows": "rows", "columns": "columns", "remove": "remove", "drawer": "drawer",
              "rail": "rail", "basket": "basket", "trouser": "trouser", "out": "out"}

    def _enable(self) -> None:
        """November 2026: every tool on for what the chosen spaces allow; a greyed one's tooltip says why."""
        names = list(self.map.selected)
        pick = tr("Choose one or more spaces first.")
        why = {"shelves": "" if names else pick, "uprights": "" if names else pick, "parent": "" if names else pick,
               "merge": "" if len(names) > 1 else tr("Choose two or more spaces side by side (Ctrl+click).")}
        if hasattr(self, "front_buttons"):
            offer = editor.offer(self.cabinet(), names)
            why.update({tool: offer.why.get(key, "") for tool, key in self.OFFERS.items()})
            self._show_door(offer)
        for name, button in self.tools.items():
            reason = why.get(name, "")
            button.setEnabled(not reason)
            button.setToolTip(button._tip + ("\n" + reason if reason else ""))
        self.sizes_button.setEnabled(bool(names))
        self.undo_button.setEnabled(self.index > 0)
        self.redo_button.setEnabled(self.index + 1 < len(self.history))

    def _show_door(self, offer: editor.Offer) -> None:
        """The chosen door's fit and hinge edge (the edges it can hang on); hidden without a door."""
        self.this_door.setVisible(bool(offer.doors))
        if not offer.doors:
            return
        self._quiet = True
        try:
            fits = {leaf.fit for leaf in offer.doors}
            if len(fits) == 1:
                self.fit_tiles.setCurrentIndex(max(0, self.fit_tiles.findData(fits.pop())))
            self.hinge_tiles.setVisible(offer.door is not None)
            if offer.door is not None:
                self.hinge_tiles.set_available(set(offer.hinges))
                self.hinge_tiles.setCurrentIndex(max(0, self.hinge_tiles.findData(offer.door.hinge_side)))
        finally:
            self._quiet = False


__all__ = ["InteriorMap", "InteriorPreview", "InteriorWindow"]
