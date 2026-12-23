""""This part" (Bu parça, stage O2): the page a click on a part opens, and the box for parts edited in FreeCAD itself.

The page is built from ``services.part_editor.PartPage``: big buttons and plain words first (▲ one hole up, hinges on
the right, glass door, leave this shelf out), the exact value next to them for experts (Tab moves between the fields,
Enter applies), the rule's value under every setting and "Back to the rule" where a part differs from it. The page
never changes the model itself: it asks for a change (``change_requested``) or a step (``step_requested``) and the
controller runs it through the command layer as one Undo step; a refused change comes back in the status line with
the domain's reason.

"Connectors and holes" (October 2026) lists the part's connectors by kind and the part they join it to, and its other
holes; the connector of its joints is chosen there. A click on a hole drilled into the 3D model shows what the hole is
(its purpose, size, face and joint) at the top of the page.

November 2026: a door or a drawer front shows its Formniture design (the "Formniture" row of its group): "Edit in
Formniture" opens the door designer on it (``formniture_requested``), and the design can be taken off here.

November 2026: and lets it be changed there (``hole_card``: its diameter, depth and place, or left out, on this part;
back to the rule). A click on a groove, a rabbet, a hole, a chamfer, a roundover or a cove of the part's own opens
it in "Machining" to change or remove (``show_feature``). The operation or hole being set is shown on the part in the
3D view (``preview_requested``).

November 2026: an operation copied on one part (⧉, ``copy_requested``) waits on the page as a paste line ("📋 … Paste"
on the part or parts shown, ``paste_requested``) until it is pasted or cleared; a click on the plain board sets the
machining form to the face and the edge clicked (``aim``).

November 2026: the material is chosen in a list with the colours (``material_picker.MaterialPicker``: searchable,
the recent ones and the project's first, a new name allowed) and put on these parts, or on every door and drawer
front, every carcass board or the whole cabinet (``material_group_requested``).

Every group folds open and shut on its heading (machining and the board start shut; the choice is kept while the
panel is open). The edge bands of a board are put on in the edge band window (``bands_requested``), with their colour,
thickness and price, instead of counting edges here.
"""
from typing import Any

from mobilya.domain.material_names import shown as material_label
from mobilya import i18n
from mobilya.i18n import tr
from mobilya.services.part_editor import Capture, PartPage, Setting
from .fields import NoWheelCombo, NumberBox
from .qt import (
    QButtonGroup, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSizePolicy, Qt, QToolButton,
    QVBoxLayout, QWidget, Signal,
)

STATE_MARKS = {"applied": "✓", "orphan": "◌", "blocked": "⚠"}
BIG = 32                            # the height of the beginner's buttons (px; November 2026: a compact page)
LABEL_WIDTH = 96                    # a short choice stands beside its label, this wide
INLINE_CHOICES = 4                  # at most this many short words beside the label
LIST_CHOICES = 5                    # a longer choice (a hinge line from the catalogues) is a list
FOLDED = {"machining", "board", "shape", "bend"}    # groups shut when the panel opens
BAND_KEYS = ("band_long", "band_short")     # put on in the edge band window, not counted here
MAX_PART_NAME = 60


def SHORT_LABELS() -> dict[str, dict[str, str]]:  # noqa: N802 - a table translated when shown
    """Short words on the segmented buttons (the long one is the tooltip): the panel is narrow."""
    return {"style": {"slab": tr("Flat"), "framed": tr("Framed"), "glass": tr("Glass")},
            "support": {"pins": tr("On pins"), "fixed": tr("Fixed"), "none": tr("No supports")},
            "hinge_side": {"left": tr("hinge side|Left"), "right": tr("hinge side|Right"),
                           "top": tr("hinge side|Top"), "bottom": tr("hinge side|Bottom")},
            "fit": {"overlay": tr("Over the edges"), "inset": tr("Inset")},
            "grain": {"length": tr("Along"), "width": tr("Across"), "none": tr("No grain")},
            "handle": {"bar": tr("Bar"), "knob": tr("Knob"), "none": tr("None")},
            "handle_align": {"top": tr("▲ Top"), "centre": tr("● Centre"), "bottom": tr("▼ Bottom"),
                             "auto": tr("By the rule")},
            "mount": {"inside": tr("Between the sides"), "over": tr("Over the sides")}}


def _hint(text: str, name: str = "hint") -> QLabel:
    label = QLabel(text)
    label.setObjectName(name)
    label.setWordWrap(True)
    return label


def _clear(layout: Any) -> None:
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            # Hidden at once (never painted again) but deleted later by Qt: the page is rebuilt from the clicked
            # button's own signal, so deleting it now (setParent(None) hands it to Python, which frees it at once)
            # would free the button while Qt is still inside its click.
            widget.hide()
            widget.deleteLater()
        elif item.layout() is not None:
            _clear(item.layout())


class ExactBox(NumberBox):
    """A number box that applies on Enter (``entered``); leaving the field applies nothing."""
    entered = Signal()

    def keyPressEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.interpretText()
            self.entered.emit()
            event.accept()
            return
        super().keyPressEvent(event)


class PartPageView(QWidget):
    """``change_requested(changes, title)``: [(role, key, value or None)] and the Undo step's name;
    ``step_requested(key, direction)``: ▲ (+1) / ▼ (−1); ``back_requested()``: back to the cabinet form."""
    change_requested = Signal(object, str)
    step_requested = Signal(str, int)
    back_requested = Signal()
    template_save_requested = Signal(str, str)      # a part's operations kept as a machining template
    template_delete_requested = Signal(str)
    bands_requested = Signal(object)    # the edge band window for these roles
    handles_requested = Signal(str)     # every handle of the cabinet: top | centre | bottom | auto, or up | down
    part_names_changed = Signal(object)     # the workshop's saved part names (a list, sorted)
    built = Signal()                # stage G: the page was built again (illustrated tips are attached to it)
    preview_requested = Signal(object)  # November 2026: an operation's text, a hole card's values (dict) or None
    hole_requested = Signal(object)     # … and a hole card's change: {"spot", "action", "diameter", …}
    copy_requested = Signal(str)        # November 2026: operations of this part copied (their text)
    paste_requested = Signal()          # … pasted on the parts shown
    formniture_requested = Signal(str)  # November 2026: edit this front's design in Formniture
    runner_requested = Signal(str)      # November 2026: the cabinet's drawer runner system (its key, "" = Freeniture's)
    sliding_requested = Signal(str)     # … and its sliding door system ("generic:top" | "generic:bottom" | a maker's key)
    shape_sketch_requested = Signal(str)    # November 2026: draw this board's shape in the Sketcher (its role)
    shape_take_requested = Signal(str)      # … and take the drawing back as its shape
    bend_requested = Signal(str)            # November 2026: the cube of bent edges, at this board's first edge
    material_group_requested = Signal(str, str)    # November 2026: a material on a group of the cabinet (key, name)

    def __init__(self, materials: list[str] | None = None) -> None:
        super().__init__()
        self.setObjectName("partPage")
        self.materials = list(materials or [])
        # October 2026: (name, colour, stock note, in stock) of the materials for these roles (the panel's stock and
        # material library); None: the plain names.
        self.material_info: Any = None
        # November 2026: the pickers' list (``material_picker.MaterialSource``: the recent and the project's materials
        # first); None: the list is made from ``material_info`` alone.
        self.material_source: Any = None
        self.page: PartPage | None = None
        self.enabled = True
        self.templates: dict[str, str] = {}      # the workshop's machining templates (name -> operations)
        self.part_names: list[str] = []          # the workshop's own part names ("Orta dikme"), offered by name
        self.operations_box: Any = None
        self.controls: dict[str, Any] = {}       # key -> its main widget (tests, keyboard focus)
        self.buttons: dict[str, QPushButton] = {}    # named action buttons ("up:height", "reset:all", …)
        self.folded: set[str] = set(FOLDED)         # groups shut on their heading
        self.groups: dict[str, QToolButton] = {}    # group -> its heading (tests)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 4, 0)
        layout.setSpacing(5)
        self.back_button = QPushButton(tr("← Back to the cabinet"))
        self.back_button.setMinimumHeight(30)
        self.back_button.setToolTip(tr("Close 'This part' and show the cabinet's steps again"))
        self.back_button.clicked.connect(self.back_requested.emit)
        layout.addWidget(self.back_button)
        self.heading = QLabel(tr("This part"))
        self.heading.setObjectName("hint")
        layout.addWidget(self.heading)
        self.title = QLabel("")
        self.title.setObjectName("title")
        self.title.setWordWrap(True)
        layout.addWidget(self.title)
        self.subtitle = _hint("")
        layout.addWidget(self.subtitle)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        self.status.hide()
        layout.addWidget(self.status)
        self.hole_box = _hint("", "modeBanner")     # October 2026: the hole a click landed in
        self.hole_box.hide()
        layout.addWidget(self.hole_box)
        self.hole_card: Any = None                  # November 2026: … to change it (``hole_card.HoleCard``)
        self.clipboard: tuple = ()                  # November 2026: copied operations (``CopiedOperation``)
        self.hole_host = QVBoxLayout()
        self.hole_host.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(self.hole_host)
        self.body_host = QWidget()
        self.body = QVBoxLayout(self.body_host)
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(6)
        layout.addWidget(self.body_host)
        layout.addStretch(1)

    # ------------------------------------------------------------------ building
    def set_page(self, page: PartPage, cabinet: str = "", enabled: bool = True) -> None:
        # The field or button that had the keyboard focus gets it back on the new page (Tab, type, Enter, again).
        focused = self.focusWidget() if self.isAncestorOf(self.focusWidget() or self) else None
        again = next((name for name, widget in {**self.controls, **self.buttons}.items() if widget is focused), None)
        same = self.page is not None and self.page.roles == page.roles
        self.show_hole(None)            # a change made the holes anew: the card of the old one goes
        self.preview_requested.emit(None)
        self.page, self.enabled = page, enabled
        self.controls, self.buttons = {}, {}
        if self.clipboard:              # something copied to paste: the machining group stands open
            self.folded.discard("machining")
        _clear(self.body)
        self.title.setText(page.title)
        names = ", ".join(page.names) if len(page.names) > 1 else ""
        self.subtitle.setText(" · ".join(bit for bit in (cabinet, names, page.hint) if bit))
        if not page.present:
            self.body.addWidget(self._exceptions(page))
            self.body.addWidget(self._reset_all(page, primary=True))
            self.built.emit()
            return
        groups = [("part", self._part_heading(page)), ("handle", tr("Handle")),
                  ("joints", tr("Connectors and holes")),
                  ("machining", tr("Machining: grooves, rabbets, holes, edge profiles")),
                  ("shape", tr("Shape: corners, edges, an outline of its own")),
                  ("bend", tr("Bend round the cabinet's edge")),
                  ("board", tr("Board: material, edge bands, grain"))]
        self.operations_box = None
        self.groups = {}
        for group, heading in groups:
            # The everyday actions first; leaving a part out (a red button) at the end of its group.
            settings = sorted((s for s in page.settings if s.group == group and s.key not in BAND_KEYS),
                              key=lambda s: (s.kind == "flag", s.key != "name"))      # the name first
            banded = group == "board" and any(s.key in BAND_KEYS for s in page.settings)
            joined = group == "joints" and bool(page.connections)
            bent = group == "bend" and bool(page.bend)
            if not settings and not banded and not joined and not bent:
                continue
            changed = sum(1 for s in page.settings if s.group == group and s.changed)
            box, inner = self._group_box(heading, group, changed)
            if joined:
                inner.addWidget(self._connections(page))
            for setting in settings:
                inner.addWidget(self._operations(setting) if setting.kind == "operations" else
                                self._shape(setting) if setting.kind == "shape" else self._row(setting))
                if setting.key == "depth" and callable(self.runner_source):     # the runners under the slide length
                    inner.addWidget(self._runners())
            if banded:
                inner.addWidget(self._bands(page))
            if group == "handle" and page.focus == "handle":
                inner.addWidget(self._remove_handle(page))
            if group == "handle":
                inner.addWidget(self._all_handles())
            if group == "part" and page.kind == "door" and callable(self.hinge_source):
                found = self.hinge_source(page.roles)
                if found:
                    inner.addWidget(self._hinge_card(*found))
            if group == "part" and page.kind == "door" and callable(self.sliding_source):
                found = self.sliding_source()
                if found:
                    inner.addWidget(self._sliding_card(*found))
            if group == "part" and page.design:
                inner.addWidget(self._formniture(page.design))
            if bent:
                inner.addWidget(self._bend(page.bend))
            self.body.addWidget(box)
        if not page.settings:
            self.body.addWidget(_hint(tr("These parts have no setting in common."), "warning"))
        if page.exceptions:
            self.body.addWidget(self._exceptions(page))
        if page.changed:
            self.body.addWidget(self._reset_all(page))
        self.set_enabled(enabled)
        target = {**self.controls, **self.buttons}.get(again) if same and again else None
        if hasattr(target, "setFocus"):
            target.setFocus()
        self.built.emit()

    def _connections(self, page: PartPage) -> QWidget:
        """The part's connectors (kind × count, with which part) and its other holes, one line each."""
        host = QWidget()
        lines = QVBoxLayout(host)
        lines.setContentsMargins(0, 0, 0, 0)
        lines.setSpacing(3)
        for row in page.connections:
            label = QLabel(("🔩 " if row.kind == "connector" else "◦ ") + row.text())
            label.setWordWrap(True)
            lines.addWidget(label)
        lines.addWidget(_hint(tr("With the holes drilled into the 3D model (Holes and connectors ▸ Drill the holes), "
                                 "click a hole to change it or leave it out on this part.")))
        changed = next((row for row in page.exceptions if row.key == "holes"), None)
        if changed is not None:
            row = QHBoxLayout()
            label = QLabel("✎ " + changed.text + (f"\n{changed.reason}" if changed.reason else ""))
            label.setWordWrap(True)
            if changed.state != "applied":
                label.setObjectName("warning")
            row.addWidget(label, 1)
            reset = QPushButton(tr("Back to the rule"))
            reset.setObjectName("link")
            reset.setToolTip(tr("Every hole of this part as the rules drill it"))
            reset.clicked.connect(lambda: self._reset("holes"))
            self.buttons["reset:holes"] = reset
            row.addWidget(reset)
            lines.addLayout(row)
        return host

    def show_hole(self, info: Any) -> None:
        """The hole a click landed in (``services.part_editor.HoleInfo``), or nothing."""
        if self.hole_card is not None:
            self.hole_card.hide()
            self.hole_card.deleteLater()
            self.hole_card = None
        if info is None:
            self.hole_box.hide()
            self.hole_box.setText("")
            return
        self.hole_box.setText("ⓘ " + "\n".join(info.lines()))
        self.hole_box.show()

    def show_feature(self, hit: Any) -> bool:
        """November 2026: what a click on the part landed on (``services.part_editor.FeatureHit``): one of its own
        operations opened in "Machining" to change, or the card of a rule's hole; None: nothing (the plain board)."""
        self.show_hole(None)
        if hit is None:
            return False
        if hit.kind == "operation":
            if self.operations_box is None or self.operations_box.various:
                return False
            toggle = self.groups.get("machining")
            if toggle is not None and not toggle.isChecked():
                toggle.click()
            if not self.operations_box.edit(hit.index):
                return False
            self._scroll_to(self.operations_box.form_title)
            return True
        if hit.spot is None or not self.enabled:
            return False
        from .hole_card import HoleCard
        card = HoleCard(hit.spot)
        card.requested.connect(self.hole_requested.emit)
        card.preview.connect(self.preview_requested.emit)
        card.closed.connect(lambda: (self.show_hole(None), self.preview_requested.emit(None)))
        self.hole_card = card
        self.hole_host.addWidget(card)
        self._scroll_to(card)
        return True

    def _scroll_to(self, widget: Any) -> None:
        parent = self.parentWidget()
        while parent is not None and not hasattr(parent, "ensureWidgetVisible"):
            parent = parent.parentWidget()
        if parent is not None:
            parent.ensureWidgetVisible(widget, 0, 40)

    @staticmethod
    def _part_heading(page: PartPage) -> str:
        return {"shelf": tr("Shelf"), "door": tr("part|Door"), "front": tr("Drawer front")}.get(page.kind, tr("Part"))

    def _group_box(self, heading: str, group: str = "", changed: int = 0) -> tuple[QFrame, QVBoxLayout]:
        """A white box under its heading; a group's heading folds it open and shut (``inner`` is its body)."""
        box = QFrame()
        box.setObjectName("partGroup")
        box.setStyleSheet("QFrame#partGroup { background: white; border: 1px solid #d7dee8; border-radius: 6px; }")
        outer = QVBoxLayout(box)
        outer.setContentsMargins(8, 5, 8, 7)
        outer.setSpacing(5)
        if not group:
            label = QLabel(heading)
            label.setStyleSheet("font-weight: 650; font-size: 10pt;")
            outer.addWidget(label)
            return box, outer
        toggle = QToolButton()
        toggle.setText(heading + (f"  ·  {tr('{count} changed', count=changed)}" if changed else ""))
        toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        toggle.setCheckable(True)
        toggle.setChecked(group not in self.folded)
        toggle.setArrowType(Qt.ArrowType.DownArrow if toggle.isChecked() else Qt.ArrowType.RightArrow)
        toggle.setStyleSheet("QToolButton { border: none; font-weight: 650; font-size: 10pt; text-align: left; }")
        toggle.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        outer.addWidget(toggle)
        body = QWidget()
        inner = QVBoxLayout(body)
        inner.setContentsMargins(0, 0, 0, 0)
        inner.setSpacing(7)
        if not toggle.isChecked():              # only hidden before it has a parent: shown, it would flash as a window
            body.hide()
        outer.addWidget(body)

        def fold(open_: bool, g=group, b=body, t=toggle) -> None:
            b.setVisible(open_)
            t.setArrowType(Qt.ArrowType.DownArrow if open_ else Qt.ArrowType.RightArrow)
            (self.folded.discard if open_ else self.folded.add)(g)
        toggle.toggled.connect(fold)
        self.groups[group] = toggle
        return box, inner

    def _formniture(self, info) -> QWidget:
        """November 2026: the front's Formniture design, "Edit in Formniture" and taking it off."""
        box = QWidget()
        column = QVBoxLayout(box)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(2)
        row = QHBoxLayout()
        row.setSpacing(6)
        label = QLabel("Formniture")           # the program's name: the same in every language
        label.setToolTip(tr("Formniture design"))
        label.setStyleSheet("font-weight: 600;")
        label.setFixedWidth(LABEL_WIDTH)
        row.addWidget(label)
        edit = QPushButton(tr("Edit in Formniture") if info.text else tr("Design it in Formniture"))
        edit.setObjectName("primary")
        edit.setToolTip(tr("Open the door designer on this front; its design comes back here when you apply it"))
        edit.setEnabled(info.usable)
        edit.clicked.connect(lambda _=False, r=info.role: self.formniture_requested.emit(r))
        self.buttons["formniture"] = edit
        row.addWidget(edit, 1)
        column.addLayout(row)
        if info.text:                   # a plain front says so on its button ("Design it in Formniture")
            line = QHBoxLayout()
            line.setSpacing(6)
            line.addWidget(_hint(info.name), 1)
            remove = QPushButton(tr("Take the design off"))
            remove.setObjectName("link")
            remove.setToolTip(tr("Take the Formniture design off this front"))
            remove.clicked.connect(lambda _=False, r=info.role: self.change_requested.emit(
                [(r, "design", None)], "Take the Formniture design off"))
            self.buttons["formniture:remove"] = remove
            line.addWidget(remove, 0, Qt.AlignmentFlag.AlignTop)
            column.addLayout(line)
        if info.reason:
            column.addWidget(_hint(info.reason, "warning"))
        return box

    def _bands(self, page: PartPage) -> QWidget:
        """The edge bands: what the board has now and the button to the edge band window."""
        from mobilya.services.edge_bands import edges_on
        host = QWidget()
        column = QVBoxLayout(host)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(4)
        label = QLabel(tr("Edge bands"))
        label.setStyleSheet("font-weight: 600;")
        column.addWidget(label)
        counts = [page.setting(key) for key in BAND_KEYS]
        if any(s is None or s.various for s in counts):
            text = tr("Different on the selected parts")
        else:
            text = ", ".join(sorted(edges_on(int(counts[0].value or 0), int(counts[1].value or 0)))) or tr("no band")
        column.addWidget(_hint(tr("Banded edges: {edges}", edges=text)))
        button = QPushButton(tr("Edge bands…"))
        button.setMinimumHeight(34)
        button.setToolTip(tr("Choose the band (colour, thickness, price) and click the edges to band, in the edge "
                             "band window"))
        button.clicked.connect(lambda: self.bands_requested.emit(tuple(self._roles())))
        self.buttons["bands"] = button
        column.addWidget(button)
        return host

    def _row(self, setting: Setting) -> QWidget:
        """One setting (November 2026, compact): a short choice or a list beside its label, the others under it; the
        rule's value and "Back to the rule" only where the part differs from the rule."""
        if setting.key == "material":
            return self._material(setting)
        widget = QWidget()
        column = QVBoxLayout(widget)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(2)
        if setting.kind == "flag":
            column.addWidget(self._flag(setting))
        else:
            label = QLabel(setting.label)
            label.setWordWrap(True)
            label.setStyleSheet("font-weight: 600;")
            control = self._control(setting)
            if self._inline(setting):
                top = QHBoxLayout()
                top.setSpacing(6)
                label.setFixedWidth(LABEL_WIDTH)
                top.addWidget(label)
                top.addWidget(control, 1)
                column.addLayout(top)
            else:
                column.addWidget(label)
                column.addWidget(control)
        facts = self._facts(setting)
        if facts.text() or setting.changed:
            line = QHBoxLayout()
            line.setSpacing(6)
            line.addWidget(facts, 1)
            if setting.changed and setting.kind != "flag":
                reset = QPushButton(tr("Back to the rule"))
                reset.setObjectName("link")
                reset.setToolTip(tr("Make this setting as the rule makes it again"))
                reset.clicked.connect(lambda _=False, k=setting.key: self._reset(k))
                self.buttons[f"reset:{setting.key}"] = reset
                line.addWidget(reset, 0, Qt.AlignmentFlag.AlignTop)
            column.addLayout(line)
        return widget

    def _control(self, setting: Setting) -> QWidget:
        if setting.kind == "choice" and len(setting.choices) > LIST_CHOICES:
            return self._list(setting)
        if setting.kind in ("choice", "int"):
            return self._segments(setting)
        if setting.kind == "length":
            return self._length(setting)
        return self._text(setting)

    def _inline(self, setting: Setting) -> bool:
        """A list, or a few short words, stands beside its label (tiles stand under it)."""
        if setting.kind == "choice" and len(setting.choices) > LIST_CHOICES:
            return True
        if self._pictures(setting):
            return False
        if setting.kind not in ("choice", "int"):
            return False
        choices = self._choices(setting)
        short = SHORT_LABELS().get(setting.key, {})
        return len(choices) <= INLINE_CHOICES and all(len(short.get(v, t)) <= 10 for v, t in choices)

    @staticmethod
    def _choices(setting: Setting) -> tuple:
        return setting.choices or tuple((value, str(value)) for value in range(int(setting.minimum or 0),
                                                                               int(setting.maximum or 0) + 1))

    def _list(self, setting: Setting) -> QWidget:
        """A long choice in a list (the hinge lines of the catalogues): choosing one changes the part."""
        combo = NoWheelCombo()
        for value, text in setting.choices:
            combo.addItem(text, value)
            if setting.rule == value:
                combo.setItemData(combo.count() - 1, tr("This is what the rule makes"), Qt.ItemDataRole.ToolTipRole)
        if setting.various:
            combo.insertItem(0, tr("Different on the selected parts"), None)
            combo.setCurrentIndex(0)
        else:
            combo.setCurrentIndex(max(0, combo.findData(setting.value)))
        combo.setMinimumHeight(28)
        combo.setToolTip(setting.label)

        def chosen(_index: int, k=setting.key, c=combo) -> None:
            value = c.currentData()
            if value is not None and (setting.various or value != setting.value):
                self._set(k, value)
        combo.activated.connect(chosen)
        self.controls[setting.key] = combo
        return combo

    def _facts(self, setting: Setting) -> QLabel:
        """"Now: 872.8 mm · Rule: 840.8 mm" and why an exception waits; nothing where the part follows the rule."""
        bits = []
        if setting.kind != "flag":
            if setting.various:
                bits.append(tr("Now: different on the selected parts"))
            if setting.changed or setting.various:
                bits.append(tr("Rule: {value}", value=setting.rule_text))
        if setting.kind == "length" and setting.exact and setting.minimum is not None \
                and setting.maximum is not None and setting.key != "handle_offset":
            bits.append(tr("From {low} to {high} mm", low=_number(setting.minimum), high=_number(setting.maximum)))
        label = _hint(" · ".join(bits))
        if setting.note and setting.kind == "length":           # November 2026: the long words in the tooltip
            label.setToolTip(setting.note)
            if not bits:
                label.setText("ⓘ  " + tr("Point here for what it does"))
        if setting.state != "applied" and setting.reason:
            label.setText(label.text() + ("\n" if bits else "") + "⚠ " + tr("Not applied: {reason}",
                                                                            reason=setting.reason))
            label.setObjectName("warning")
        return label

    def _flag(self, setting: Setting) -> QPushButton:
        if setting.key == "flip_holes":
            return self._toggle(setting)
        text = {"deleted": {"shelf": tr("Leave this shelf out"), "door": tr("Leave this door out (open bay)")}}
        label = text.get(setting.key, {}).get(self.page.kind if self.page else "", setting.label)
        if len(self.page.roles) > 1 and setting.key == "deleted":
            label = tr("Leave these parts out")
        button = QPushButton("✕  " + label)
        button.setObjectName("danger")
        button.setMinimumHeight(BIG)
        button.setToolTip(tr("The part, its holes, its cut-list row and its label go; 'Back to the rule' brings it "
                             "back. One Undo step."))
        button.clicked.connect(lambda _=False, k=setting.key: self._set(k, True))
        self.buttons[f"set:{setting.key}"] = button
        self.controls[setting.key] = button
        return button

    def _toggle(self, setting: Setting) -> QPushButton:
        """A setting that is on or off (October 2026: the holes on the other face): pressed, it is on; pressed again,
        the part goes back to the rule."""
        button = QPushButton("⇅  " + setting.label)
        button.setCheckable(True)
        button.setChecked(bool(setting.value))
        button.setMinimumHeight(BIG)
        button.setToolTip(setting.note)
        # The button's own state, not the signal's argument: FreeCAD's Qt 5 sends clicked() without it.
        button.clicked.connect(lambda *_, k=setting.key, b=button: self._set(k, True) if b.isChecked()
                               else self._reset(k))
        self.buttons[f"set:{setting.key}"] = button
        self.controls[setting.key] = button
        return button

    @staticmethod
    def _pictures(setting: Setting) -> dict:
        """November 2026: the tiles' pictures of a choice ({value: icon}); {} when one of its choices has none."""
        if setting.kind != "choice" or not setting.choices:
            return {}
        from mobilya.ui import choice_icons
        found = {value: choice_icons.icon(setting.key, value) for value, _ in setting.choices}
        return found if all(found.values()) else {}

    def _tiles(self, setting: Setting, pictures: dict) -> QWidget:
        """A choice as tiles: its picture, a word under it, the long words its tooltip; one click changes the part."""
        from mobilya.ui import choice_icons
        from .qt import QSize
        host = QWidget()
        grid = QGridLayout(host)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(4)
        group = QButtonGroup(host)
        group.setExclusive(False)
        short = SHORT_LABELS().get(setting.key, {})
        columns = min(len(setting.choices), 4)
        for index, (value, text) in enumerate(setting.choices):
            button = QToolButton()
            button.setObjectName("choiceTile")
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            button.setIcon(pictures[value])
            button.setIconSize(QSize(34, 25))
            button.setText(choice_icons.short(setting.key, value) or short.get(value, text))
            button.setToolTip(text + (chr(10) + tr("This is what the rule makes") if setting.rule == value and
                                      setting.changed else ""))
            # an angle's words are its number: the setting's name with it, for a screen reader
            button.setAccessibleName(text if any(c.isalpha() for c in text) else f"{setting.label} {text}")
            button.setCheckable(True)
            button.setChecked(not setting.various and value == setting.value)
            button.setMinimumHeight(48)
            button.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            button.clicked.connect(lambda _=False, k=setting.key, v=value, b=button: self._choose(k, v, b))
            group.addButton(button)
            grid.addWidget(button, index // columns, index % columns)
            grid.setColumnStretch(index % columns, 1)
            self.buttons[f"choice:{setting.key}:{value}"] = button
        self.controls[setting.key] = group
        return host

    def _segments(self, setting: Setting) -> QWidget:
        pictures = self._pictures(setting)
        if pictures:
            return self._tiles(setting, pictures)
        host = QWidget()
        grid = QGridLayout(host)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(0)
        grid.setVerticalSpacing(4)
        choices = self._choices(setting)
        short = SHORT_LABELS().get(setting.key, {})
        group = QButtonGroup(host)
        group.setExclusive(False)
        longest = max((len(short.get(value, text)) for value, text in choices), default=0)
        per_row = min(len(choices), 4 if longest <= 10 else 3 if longest <= 13 else 2 if longest <= 22 else 1)
        if setting.key == "handle_align":           # top, centre, bottom, by the rule: one row of short words
            per_row = len(choices)
        for index, (value, text) in enumerate(choices):
            button = QPushButton(short.get(value, text))
            if value in short:
                button.setToolTip(text)
            button.setObjectName("segment")
            button.setCheckable(True)
            button.setMinimumHeight(BIG if setting.kind == "choice" else 30)
            # Never wider than the panel: the buttons share the width they are given.
            button.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            button.setMinimumWidth(40)
            button.setChecked(not setting.various and value == setting.value)
            if setting.rule == value and setting.changed:
                button.setToolTip((button.toolTip() + "\n" if button.toolTip() else "") + tr("This is what the rule makes"))
            button.clicked.connect(lambda _=False, k=setting.key, v=value, b=button: self._choose(k, v, b))
            group.addButton(button)
            grid.addWidget(button, index // per_row, index % per_row)
            self.buttons[f"choice:{setting.key}:{value}"] = button
        self.controls[setting.key] = group
        return host

    def _length(self, setting: Setting) -> QWidget:
        """A length in one row (November 2026): ▼ the exact value ▲ and Apply; the steps' words in their tips."""
        host = QWidget()
        column = QVBoxLayout(host)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(4)
        row = QHBoxLayout()
        row.setSpacing(4)
        steps = []
        if setting.step:
            step = f"{setting.step:g}"
            words = {"height": (tr("▼  One hole down"), tr("▲  One hole up")),
                     "handle_offset": (tr("▼  {step} mm down", step=step), tr("▲  {step} mm up", step=step)),
                     "handle_spacing": (tr("▼  {step} mm shorter", step=step), tr("▲  {step} mm longer", step=step))}
            down_text, up_text = words.get(setting.key, ("▼", "▲"))
            for direction, text in ((-1, down_text), (1, up_text)):
                # With the exact value beside them the buttons show the sign and the step; the words stay their
                # tip and their name for a screen reader.
                button = QPushButton(("▲ " if direction > 0 else "▼ ") + step if setting.exact else text)
                name = text.strip("▲▼ ") or f"{setting.label}: {'+' if direction > 0 else '−'}{step} mm"
                button.setAccessibleName(name)
                button.setMinimumHeight(BIG)
                button.setStyleSheet("font-weight: 600;")
                button.setToolTip(name + "\n" + tr("{step} mm per press; one Undo step each",
                                                   step=f"{setting.step:g}"))
                button.clicked.connect(lambda _=False, k=setting.key, d=direction: self._step(k, d))
                self.buttons[f"{'up' if direction > 0 else 'down'}:{setting.key}"] = button
                steps.append(button)
        if steps:
            row.addWidget(steps[0], 1 if not setting.exact else 0)
        if setting.exact:
            # October 2026: the box takes any number; one out of range is refused with the range (a spin box
            # would quietly put the old value back).
            box = ExactBox(-10000, 10000, setting.step_exact or 1.0, 1, " mm")
            if setting.value is not None:
                box.setValue(float(setting.value))
            box.setToolTip(tr("Exact value") + ": " + tr("Type the value and press Enter")
                           + (f"\n{setting.note}" if setting.note else ""))
            box.setAccessibleName(f"{setting.label}: {tr('Exact value')}")
            box.entered.connect(lambda s=setting, b=box: self._exact(s, b.value()))
            row.addWidget(box, 1)
            self.controls[setting.key] = box
        if steps:
            row.addWidget(steps[1], 1 if not setting.exact else 0)
        if setting.exact:
            apply = QPushButton(tr("Apply"))
            apply.setMinimumHeight(BIG)
            apply.setToolTip(tr("Apply the exact value (or press Enter in the field)"))
            apply.clicked.connect(lambda _=False, s=setting, b=box: self._exact(s, b.value()))
            row.addWidget(apply)
            self.buttons[f"apply:{setting.key}"] = apply
        column.addLayout(row)
        if not setting.exact and setting.various:
            column.addWidget(_hint(tr("The selected parts stand at different heights: ▲ / ▼ move them all together.")))
        return host

    def _text(self, setting: Setting) -> QWidget:
        host = QWidget()
        row = QHBoxLayout(host)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        if setting.key == "name":       # the part's own name: typed or picked from the saved names, then Rename
            names = NoWheelCombo()
            names.setEditable(True)
            names.addItems(self.part_names)
            names.setCurrentText("" if setting.various else str(setting.value or ""))
            names.lineEdit().setMaxLength(MAX_PART_NAME)
            names.lineEdit().setPlaceholderText(tr("Name of the part"))
            names.setToolTip(tr("Type a name or pick one of your saved part names, then press Enter"))
            names.lineEdit().returnPressed.connect(lambda k=setting.key, c=names: self._set_text(k, c.currentText()))
            names.activated.connect(lambda _i, k=setting.key, c=names: self._set_text(k, c.currentText()))
            row.addWidget(names, 1)
            rename = QPushButton(tr("Rename"))
            rename.setMinimumHeight(28)
            rename.clicked.connect(lambda _=False, k=setting.key, c=names: self._set_text(k, c.currentText()))
            row.addWidget(rename)
            keep = QPushButton("☆")
            keep.setMinimumHeight(28)
            keep.setToolTip(tr("Save this name to your part names (pick it later on any part); press again to "
                               "take it off the list"))
            keep.clicked.connect(lambda _=False, c=names: self.toggle_part_name(c.currentText()))
            row.addWidget(keep)
            self.buttons[f"apply:{setting.key}"] = rename
            self.buttons["keep:name"] = keep
            self.controls[setting.key] = names
            return host
        line = QLineEdit("" if setting.various else str(setting.value or ""))
        line.returnPressed.connect(lambda k=setting.key, c=line: self._set_text(k, c.text()))
        row.addWidget(line, 1)
        apply = QPushButton(tr("Apply"))
        apply.setMinimumHeight(30)
        apply.clicked.connect(lambda _=False, k=setting.key, c=line: self._set_text(k, c.text()))
        row.addWidget(apply)
        self.buttons[f"apply:{setting.key}"] = apply
        self.controls[setting.key] = line
        return host

    # ------------------------------------------------------------------ the material
    def _material_items(self, setting: Setting) -> list:
        """The picker's list for these parts: the stock's note in their thickness, the recent and project's first."""
        from .material_picker import PLAIN, Entry
        rows = list(self.material_info(self.page.roles)) if callable(self.material_info) and self.page else []
        rows += [(str(v), "", "", False) for v in (setting.value, setting.rule) if v]
        if self.material_source is not None:
            return self.material_source.from_rows(rows)
        info: dict[str, tuple] = {}
        for row in rows + [(name, "", "", False) for name in self.materials]:
            info.setdefault(row[0].casefold(), row)
        return [Entry(name, colour or PLAIN, note=note, held=bool(held)) for name, colour, note, held in info.values()]

    def _material(self, setting: Setting) -> QWidget:
        """November 2026: the material of the parts: what they have now (its colour, whether it is the cabinet's),
        the picker, where the one chosen goes (these parts, or a group of the cabinet) and Apply."""
        from .material_picker import PLAIN, MaterialPicker, swatch_icon
        from mobilya.services.material_manager import group_note
        host = QWidget()
        column = QVBoxLayout(host)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(6)
        items = self._material_items(setting)
        current = "" if setting.various else str(setting.value or "")
        known = {entry.name.casefold(): entry for entry in items}
        top = QHBoxLayout()
        top.setSpacing(8)
        entry = known.get(current.casefold())
        mark = QLabel()
        mark.setPixmap(swatch_icon(entry.colour if entry else PLAIN, entry.photo if entry else "", 30).pixmap(30, 30))
        mark.setFixedSize(30, 30)
        if not current:                         # (not shown before it is in the page: it would flash as a window)
            mark.hide()
        top.addWidget(mark, 0, Qt.AlignmentFlag.AlignTop)
        words = QVBoxLayout()
        words.setSpacing(0)
        name = QLabel(material_label(current) or tr("Different materials"))
        name.setWordWrap(True)
        name.setStyleSheet("font-weight: 650; font-size: 10.5pt;")
        words.addWidget(name)
        if setting.various:
            state = tr("The selected parts have different materials.")
        elif setting.changed:
            state = tr("Its own material; the cabinet's is {rule}", rule=material_label(setting.rule_text or str(setting.rule or "")))
        else:
            state = tr("The cabinet's material")
        thickness = self.page.board[2] if self.page is not None and len(self.page.board) == 3 else None
        if thickness:
            state += f" · {_number(thickness)} mm"
        words.addWidget(_hint(state))
        top.addLayout(words, 1)
        if setting.changed:
            reset = QPushButton(tr("Back to the cabinet's"))
            reset.setObjectName("link")
            reset.setToolTip(tr("These parts take their cabinet's material again"))
            reset.clicked.connect(lambda: self._reset("material"))
            self.buttons["reset:material"] = reset
            top.addWidget(reset, 0, Qt.AlignmentFlag.AlignTop)
        column.addLayout(top)
        picker = MaterialPicker(items, current, rows=5)
        picker.setAccessibleName(tr("Material"))
        column.addWidget(picker)
        self.controls["material"] = picker
        scope_row = QHBoxLayout()
        scope_row.setSpacing(6)
        scope_label = QLabel(tr("Give to"))
        scope_row.addWidget(scope_label)
        scope = NoWheelCombo()
        count = len(self._roles())
        scope.addItem(tr("This part") if count == 1 else tr("These {count} parts", count=count), "")
        for key, label, parts in (self.page.material_groups if self.page is not None else ()):
            scope.addItem(tr("{group} ({count} parts)", group=label, count=parts), key)
            scope.setItemData(scope.count() - 1, group_note(key), Qt.ItemDataRole.ToolTipRole)
        scope.setToolTip(tr("Only the parts selected, or every part of that kind in this cabinet (their own "
                            "materials go)"))
        if scope.count() <= 1:                  # hidden only: shown before it is in the page it flashes as a window
            scope_label.hide()
            scope.hide()
        scope_row.addWidget(scope, 1)
        if scope.count() <= 1:
            scope_row.addStretch(1)
        apply = QPushButton(tr("Apply"))
        apply.setObjectName("primary")
        apply.setMinimumHeight(30)
        apply.setToolTip(tr("Give the parts the material chosen (one Undo step)"))
        scope_row.addWidget(apply)
        column.addLayout(scope_row)
        self.controls["material_scope"] = scope
        self.buttons["apply:material"] = apply
        stock = _hint("")
        column.addWidget(stock)
        self.controls["material_stock"] = stock

        def show(text: str) -> None:
            text = text.strip()
            found = known.get(text.casefold())
            if not text:
                stock.setText(tr("Choose a material in the list, or type a new name."))
            elif found is None:
                stock.setText(tr("{name}: a new name, not in your material list yet.", name=text))
            else:
                stock.setText(found.note or tr("not in stock"))
            apply.setEnabled(bool(text) and self.enabled)

        picker.current_changed.connect(lambda _t: show(picker.text()))
        picker.search.textChanged.connect(lambda _t: show(picker.text()))
        picker.chosen.connect(lambda text: self._set_material(text, scope.currentData() or ""))
        apply.clicked.connect(lambda _=False: self._set_material(picker.text(), scope.currentData() or ""))
        show(picker.text())
        return host

    def _set_material(self, text: str, group: str = "") -> None:
        """The material chosen: on these parts (an exception each), or on a group of the cabinet."""
        text = " ".join(str(text).split())
        if not text or len(text) > 120:
            self.show_status(tr("A material name must have 1–120 characters."), False)
            return
        if self.material_source is not None:
            self.material_source.remember(text)
        if group:
            self.material_group_requested.emit(group, text)
        else:
            self._set_text("material", text)

    def _operations(self, setting: Setting) -> QWidget:
        from .operations_box import OperationsBox
        host = QWidget()
        column = QVBoxLayout(host)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(4)
        if setting.changed:
            reset = QPushButton(tr("Back to the rule"))
            reset.setObjectName("link")
            reset.setToolTip(tr("Take every groove, rabbet, hole and edge profile of its own off the part"))
            reset.clicked.connect(lambda: self._reset("ops"))
            self.buttons["reset:ops"] = reset
            column.addWidget(reset, 0, Qt.AlignmentFlag.AlignRight)
        thickness = self.page.board[2] if self.page is not None and len(self.page.board) == 3 else 18.0
        box = OperationsBox(setting.value or "", dict(setting.choices), self.templates, setting.various, thickness)
        box.changed.connect(self._operations_changed)
        box.preview.connect(lambda text: self.preview_requested.emit(text or None))
        box.copied.connect(self.copy_requested.emit)
        if self.clipboard:
            column.insertWidget(0, self._paste_line())
        box.save_template.connect(self.template_save_requested.emit)
        box.delete_template.connect(self.template_delete_requested.emit)
        self.operations_box = box
        self.controls["ops"] = box
        column.addWidget(box)
        if setting.state != "applied" and setting.reason:
            column.addWidget(_hint(tr("Not applied: {reason}", reason=setting.reason), "warning"))
        elif setting.note:
            column.addWidget(_hint(setting.note))
        return host

    def _shape(self, setting: Setting) -> QWidget:
        """November 2026: the board's shape (``shape_box.ShapeBox``): ready corners and edges, or the Sketcher."""
        from .shape_box import ShapeBox
        host = QWidget()
        column = QVBoxLayout(host)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(4)
        if setting.changed:
            reset = QPushButton(tr("Back to the rectangle"))
            reset.setObjectName("link")
            reset.setToolTip(tr("Take the board's own shape off: it is its rectangle again"))
            reset.clicked.connect(lambda: self._reset("shape"))
            self.buttons["reset:shape"] = reset
            column.addWidget(reset, 0, Qt.AlignmentFlag.AlignRight)
        board = self.page.board if self.page is not None and len(self.page.roles) == 1 else ()
        box = ShapeBox(setting.value or "", dict(setting.choices), board, setting.upright, setting.various)
        box.changed.connect(self._shape_changed)
        roles = self._roles()
        box.sketch_requested.connect(lambda: self.shape_sketch_requested.emit(roles[0]) if len(roles) == 1 else None)
        box.take_requested.connect(lambda: self.shape_take_requested.emit(roles[0]) if len(roles) == 1 else None)
        self.controls["shape"] = box
        column.addWidget(box)
        if setting.state != "applied" and setting.reason:
            column.addWidget(_hint(tr("Not applied: {reason}", reason=setting.reason), "warning"))
        elif setting.note:
            column.addWidget(_hint(setting.note))
        return host

    def _bend(self, info) -> QWidget:
        """November 2026: the board's bent edges in words, and the button to the cube of bent edges
        (``bend_cube.BendDialog``)."""
        host = QWidget()
        column = QVBoxLayout(host)
        column.setContentsMargins(0, 0, 0, 0)
        if info.reason:
            column.addWidget(_hint(info.reason, "warning"))
            return host
        column.addWidget(_hint(info.words or tr("No edge of this board is bent.")))
        button = QPushButton(tr("Bend the edges on the cube…"))
        button.clicked.connect(lambda _=False, edge=info.edge: self.bend_requested.emit(edge))
        column.addWidget(button)
        self.controls["bend"] = button
        return host

    def _shape_changed(self, text: str) -> None:
        if text.startswith("!"):            # the box's values do not make a shape that fits
            self.show_status(text[1:], False)
            return
        self._set("shape", text or None)

    def _paste_line(self) -> QWidget:
        """The copied operations, "Paste" on the parts shown and ✕ to forget them."""
        host = QFrame()
        host.setObjectName("pasteLine")
        host.setStyleSheet("QFrame#pasteLine { background: #fff4e5; border: 1px dashed #d35400; border-radius: 6px; } "
                           "QFrame#pasteLine > QLabel { color: #263445; }")
        row = QHBoxLayout(host)
        row.setContentsMargins(6, 4, 4, 4)
        row.setSpacing(6)
        first = self.clipboard[0]
        words = first.words if len(self.clipboard) == 1 else tr("{count} operations", count=len(self.clipboard))
        label = QLabel("📋 " + tr("Copied from {part}: {operations}", part=first.source, operations=words))
        label.setWordWrap(True)
        label.setToolTip(tr("The front edge stays the front edge and the outer face the outer face on the part it "
                            "is pasted on"))
        row.addWidget(label, 1)
        count = len(self.page.roles) if self.page is not None else 1
        paste = QPushButton(tr("Paste") if count == 1 else tr("Paste on {count} parts", count=count))
        paste.setObjectName("primary")
        paste.setMinimumHeight(28)
        paste.setToolTip(tr("Put the copied operations on this part as well (one Undo step)"))
        paste.clicked.connect(self.paste_requested.emit)
        self.buttons["paste"] = paste
        row.addWidget(paste)
        forget = QPushButton("✕")
        forget.setFixedWidth(28)
        forget.setToolTip(tr("Forget the copied operations"))
        forget.clicked.connect(self.clear_clipboard)
        self.buttons["paste:clear"] = forget
        row.addWidget(forget)
        return host

    def set_clipboard(self, items: tuple) -> None:
        self.clipboard = tuple(items)

    def clear_clipboard(self) -> None:
        self.clipboard = ()
        line = self.buttons.get("paste")
        if line is not None:
            line.parentWidget().hide()

    def aim(self, spot: Any) -> bool:
        """November 2026: a click on the plain board: the machining form takes the face and the edge clicked (shown
        on the part in 3D only while the machining group is open)."""
        if self.operations_box is None or spot is None:
            return False
        toggle = self.groups.get("machining")
        return self.operations_box.aim(spot, preview=toggle is not None and toggle.isChecked())

    def _operations_changed(self, text: str) -> None:
        if text.startswith("!"):            # the form's values do not make an operation
            self.show_status(text[1:], False)
            return
        self._set("ops", text or None)

    runner_source: Any = None           # () -> ([(title, key)], current key): the drawer runner systems (the app's)
    hinge_source: Any = None            # (roles) -> (arm, why) of a door's hinge, or None (the app's)
    sliding_source: Any = None          # () -> (choice, [(title, key, carrier, why not)]) of a sliding cabinet, or None

    def _hinge_card(self, arm: str, why: str) -> QWidget:
        """November 2026: the hinge this door takes, chosen by how it sits (straight, half crank, inset crank), and
        why: a picture, its workshop name and one line."""
        from mobilya.ui import choice_icons
        host = QWidget()
        row = QHBoxLayout(host)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        picture = QLabel()
        icon = choice_icons.icon("hinge_arm", arm)
        if icon is not None:
            picture.setPixmap(icon.pixmap(30, 22))
        row.addWidget(picture)
        name = QLabel(f"<b>{tr('Hinge: {arm}', arm=choice_icons.short('hinge_arm', arm))}</b> · {why}")
        name.setWordWrap(True)
        row.addWidget(name, 1)
        host.setToolTip(tr("Chosen by itself from how the door sits: a straight arm over the carcass edge, a half crank "
                           "over a board it shares with the door beside it, an inset crank inside the opening."))
        self.controls["hinge_arm"] = name
        return host

    def _sliding_card(self, choice: str, systems: list) -> QWidget:
        """November 2026: on a sliding door's page, the cabinet's track: its type as two tiles, then whose system
        (that type's only); one click changes every door of the cabinet (one Undo step)."""
        from mobilya.ui import choice_icons
        from .qt import QSize
        host = QFrame()
        host.setObjectName("card")
        column = QVBoxLayout(host)
        column.setContentsMargins(8, 4, 8, 6)
        column.setSpacing(4)
        column.addWidget(_hint(tr("Sliding track of this cabinet (every door runs on it)")))
        carrier = next((c for _, key, c, _ in systems if key == choice), "bottom")
        tiles = QHBoxLayout()
        tiles.setSpacing(4)
        for kind in ("top", "bottom"):
            button = QToolButton()
            button.setObjectName("choiceTile")
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            button.setIcon(choice_icons.icon("sliding_carrier", kind))
            button.setIconSize(QSize(40, 29))
            button.setText(choice_icons.short("sliding_carrier", kind))
            button.setCheckable(True)
            button.setChecked(kind == carrier)
            button.setMinimumHeight(52)
            button.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            button.clicked.connect(lambda _=False, k=kind: self.sliding_requested.emit(f"generic:{k}")
                                   if k != carrier else None)
            tiles.addWidget(button, 1)
            self.buttons[f"sliding_carrier:{kind}"] = button
        column.addLayout(tiles)
        combo = NoWheelCombo()
        for title, key, kind, why in systems:
            if kind != carrier:
                continue
            combo.addItem(title, key)
            if why:
                combo.setItemData(combo.count() - 1, why, Qt.ItemDataRole.ToolTipRole)
                combo.model().item(combo.count() - 1).setEnabled(False)
        combo.setCurrentIndex(max(0, combo.findData(choice)))
        combo.activated.connect(lambda _: self.sliding_requested.emit(combo.currentData() or ""))
        column.addWidget(combo)
        self.controls["sliding_system"] = combo
        return host

    def _runners(self) -> QWidget:
        """November 2026: on a drawer's page, the drawer runners: the cabinet's runner system (every drawer of the
        cabinet runs on it; one Undo step). The slide length stays the drawer's own (above)."""
        host = QFrame()
        host.setObjectName("card")
        column = QVBoxLayout(host)
        column.setContentsMargins(8, 4, 8, 6)
        column.setSpacing(4)
        column.addWidget(_hint(tr("Drawer runners of this cabinet (every drawer runs on them)")))
        choices, current = self.runner_source()
        combo = NoWheelCombo()
        for title, key in choices:
            combo.addItem(title, key)
        combo.setCurrentIndex(max(0, combo.findData(current)))
        combo.setToolTip(tr("The runner system of every drawer of this cabinet: the holes, the slide lengths and the "
                            "accessory list follow it. One Undo step."))
        combo.activated.connect(lambda _: self.runner_requested.emit(combo.currentData() or ""))
        column.addWidget(combo)
        self.controls["runner_system"] = combo
        return host

    def _all_handles(self) -> QWidget:
        """Every handle of the cabinet at once (the cabinet's handle position, one Undo step)."""
        host = QFrame()
        host.setObjectName("card")
        column = QVBoxLayout(host)
        column.setContentsMargins(8, 4, 8, 6)
        column.setSpacing(4)
        column.addWidget(_hint(tr("Every handle of this cabinet")))
        from mobilya.ui import choice_icons
        from .qt import QSize
        tiles = QHBoxLayout()
        tiles.setSpacing(4)
        for key in ("top", "centre", "bottom", "auto"):
            button = QToolButton()
            button.setObjectName("choiceTile")
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)    # the picture says it; words below
            button.setIcon(choice_icons.icon("handle_align", key))
            button.setIconSize(QSize(34, 25))
            button.setText(choice_icons.short("handle_align", key))
            button.setAccessibleName(choice_icons.short("handle_align", key))
            button.setMinimumHeight(34)
            button.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            button.setToolTip(choice_icons.short("handle_align", key) + " · "
                              + tr("Every handle of this cabinet, at once (one Undo step)"))
            button.clicked.connect(lambda _=False, k=key: self.handles_requested.emit(k))
            tiles.addWidget(button, 1)
            self.buttons[f"all_handles:{key}"] = button
        row = tiles                         # November 2026: the four pictures and ▼ ▲ in one row
        for keys in (("down", "up"),):
            for key in keys:
                text = {"down": tr("▼  {step} mm down", step="10"), "up": tr("▲  {step} mm up", step="10")}.get(
                    key) or SHORT_LABELS()["handle_align"][key]
                button = QPushButton(text)
                button.setMinimumHeight(28)
                button.setToolTip(tr("Every handle of this cabinet, at once (one Undo step)"))
                button.clicked.connect(lambda _=False, k=key: self.handles_requested.emit(k))
                row.addWidget(button, 1)
                self.buttons[f"all_handles:{key}"] = button
            column.addLayout(row)
        return host

    def _exact(self, setting: Setting, number: float) -> None:
        value = _value(number)
        low, high = setting.minimum, setting.maximum
        if (low is not None and value < low - 1e-9) or (high is not None and value > high + 1e-9):
            self.show_status(tr("{value} mm cannot be set: {setting} goes from {low} to {high} mm.",
                                value=_number(value), setting=setting.label,
                                low=_number(low if low is not None else -10000),
                                high=_number(high if high is not None else 10000)), False)
            return
        self._set(setting.key, value)

    def _remove_handle(self, page: PartPage) -> QPushButton:
        button = QPushButton("✕  " + (tr("Remove these handles") if len(page.roles) > 1 else tr("Remove this handle")))
        button.setObjectName("danger")
        button.setMinimumHeight(BIG)
        button.setToolTip(tr("No handle on this front: its holes go too. One Undo step."))
        button.clicked.connect(lambda: self._set("handle", "none"))
        self.buttons["set:handle:none"] = button
        return button

    def _exceptions(self, page: PartPage) -> QWidget:
        box, inner = self._group_box(tr("Part exceptions of this part"))
        for row in page.exceptions:
            text = f"{STATE_MARKS.get(row.state, '')} {row.text}"
            if row.state == "orphan":
                text += "\n" + row.reason
            elif row.state == "blocked":
                text += "\n" + tr("Not applied: {reason}", reason=row.reason)
            label = QLabel(text)
            label.setWordWrap(True)
            if row.state != "applied":
                label.setObjectName("warning")
            inner.addWidget(label)
        if not page.exceptions:
            inner.addWidget(_hint(tr("None: this part is made as the rule makes it.")))
        return box

    def _reset_all(self, page: PartPage, primary: bool = False) -> QPushButton:
        if not page.present:
            text = tr("↺  Bring it back (back to the rule)")
        elif len(page.roles) > 1:
            text = tr("↺  Back to the rule (all selected parts)")
        else:
            text = tr("↺  Back to the rule (this part)")
        button = QPushButton(text)
        button.setObjectName("primary" if primary else "")
        button.setMinimumHeight(BIG)
        button.setToolTip(tr("Every part exception of the selected parts is taken away; one Undo step"))
        button.clicked.connect(lambda: self._reset(None))
        self.buttons["reset:all"] = button
        return button

    # ------------------------------------------------------------------ actions
    def toggle_part_name(self, text: str) -> None:
        """A name onto the saved part names, or off them when it is there already (``part_names_changed``)."""
        text = text.strip()[:MAX_PART_NAME]
        if not text:
            self.show_status(tr("A part name must have 1–{count} characters.", count=MAX_PART_NAME), False)
            return
        known = text.casefold() in {name.casefold() for name in self.part_names}
        self.part_names = sorted((name for name in self.part_names if name.casefold() != text.casefold()),
                                 key=str.casefold) if known else sorted(self.part_names + [text], key=str.casefold)
        self.part_names_changed.emit(list(self.part_names))
        self.show_status(tr("{name} taken off your part names.", name=text) if known
                         else tr("{name} saved to your part names.", name=text), True)
        combo = self.controls.get("name")
        if combo is not None:
            current = combo.currentText()
            combo.blockSignals(True)
            combo.clear()
            combo.addItems(self.part_names)
            combo.setCurrentText(current)
            combo.blockSignals(False)

    def _roles(self) -> tuple[str, ...]:
        return self.page.roles if self.page else ()

    def _set(self, key: str, value: Any) -> None:
        changes = [(role, key, value) for role in self._roles()]
        if key == "handle" and value == "none":      # no handle: its own place and size go with it (one step)
            own = {(row.role, row.key) for row in (self.page.exceptions if self.page else ())
                   if row.key in HANDLE_PLACE_KEYS}
            changes += [(role, name, None) for role, name in sorted(own) if role in self._roles()]
        self.change_requested.emit(changes, "Change part")

    def _set_text(self, key: str, text: str) -> None:
        text = text.strip()
        if not text:
            self.show_status(tr("A part name must have 1–{count} characters.", count=MAX_PART_NAME) if key == "name"
                             else tr("A material name must have 1–120 characters."), False)
            return
        current = self.page.setting(key) if self.page else None
        if current is not None and not current.various and current.value == text:
            return
        self._set(key, text)

    def _choose(self, key: str, value: Any, button: QPushButton) -> None:
        setting = self.page.setting(key) if self.page else None
        if setting is not None and not setting.various and setting.value == value:
            button.setChecked(True)            # already so: nothing to change, no Undo step
            return
        button.setChecked(setting is not None and not setting.various and setting.value == value)
        self._set(key, value)

    def _step(self, key: str, direction: int) -> None:
        self.step_requested.emit(key, direction)

    def _reset(self, key: str | None) -> None:
        rows = [row for row in (self.page.exceptions if self.page else ()) if
                key is None or row.key == key or (key == "height" and row.key == "rows")]
        title = "Remove part exception" if rows and all(r.state == "orphan" for r in rows) else "Reset part to the rule"
        self.change_requested.emit([(row.role, row.key, None) for row in rows], title)

    # ------------------------------------------------------------------ state
    def show_status(self, text: str, success: bool) -> None:
        self.status.setText(("✓ " if success else "⚠ ") + text if text else "")
        self.status.setObjectName("" if success else "error")
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)
        self.status.setVisible(bool(text))

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = enabled
        self.body_host.setEnabled(enabled)


HANDLE_PLACE_KEYS = ("handle_align", "handle_offset", "handle_spacing", "handle_edge", "handle_end")


def _number(value: float) -> str:
    return i18n.number(round(float(value), 1))


def _value(number: float) -> float | int:
    number = round(float(number), 1)
    return int(number) if number.is_integer() else number


class NativeEditsBox(QFrame):
    """Parts of the selected cabinet edited in FreeCAD itself: keep each as a part exception, or rebuild by the rules.

    ``keep_requested(changes)``, ``rebuild_requested()``, ``dismiss_requested()``."""
    keep_requested = Signal(object)
    rebuild_requested = Signal()
    dismiss_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("nativeBox")
        self.setStyleSheet("QFrame#nativeBox { background: #fff8e6; border: 1px solid #f0d9a0; border-radius: 6px; }")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(6)
        title = QLabel(tr("Changed in FreeCAD itself"))
        title.setStyleSheet("font-weight: 650;")
        layout.addWidget(title)
        self.rows_host = QWidget()
        self.rows = QVBoxLayout(self.rows_host)
        self.rows.setContentsMargins(0, 0, 0, 0)
        self.rows.setSpacing(6)
        layout.addWidget(self.rows_host)
        actions = QHBoxLayout()
        self.rebuild_button = QPushButton(tr("↺ Put it back by the rule"))
        self.rebuild_button.setToolTip(tr("Build the cabinet again exactly by its settings (one Undo step)"))
        self.rebuild_button.clicked.connect(self.rebuild_requested.emit)
        self.dismiss_button = QPushButton(tr("Not now"))
        self.dismiss_button.setObjectName("link")
        self.dismiss_button.setToolTip(tr("Hide this note; the next rebuild still puts the part back by the rule"))
        self.dismiss_button.clicked.connect(self.dismiss_requested.emit)
        actions.addWidget(self.rebuild_button, 1)
        actions.addWidget(self.dismiss_button)
        layout.addLayout(actions)
        self.buttons: list[QPushButton] = []
        self.captures: list[Capture] = []
        self.hide()

    def set_captures(self, captures: list[Capture], enabled: bool = True) -> None:
        _clear(self.rows)
        self.buttons, self.captures = [], list(captures)
        for item in captures:
            label = QLabel(item.text)
            label.setWordWrap(True)
            self.rows.addWidget(label)
            if item.proposals:
                self.rows.addWidget(_hint(tr("Keep this as a part setting?")))
            for index, proposal in enumerate(item.proposals):
                button = QPushButton("✓  " + proposal.label)
                button.setObjectName("primary" if index == 0 else "")
                button.setMinimumHeight(38)
                button.setToolTip(tr("Kept as a part exception of this part: one Undo step"))
                button.clicked.connect(lambda _=False, c=list(proposal.changes): self.keep_requested.emit(c))
                button.setEnabled(enabled)
                self.rows.addWidget(button)
                self.buttons.append(button)
            if item.reason:
                note = item.reason
                if item.sticky:
                    note += " " + tr("The next rebuild puts it back as the settings make it.")
                self.rows.addWidget(_hint(note, "warning"))
        sticky = any(item.sticky for item in captures)
        self.rebuild_button.setVisible(sticky)
        self.rebuild_button.setEnabled(enabled)
        self.dismiss_button.setText(tr("Not now") if sticky else tr("Leave it as the rule makes it"))
        self.setVisible(bool(captures))

    def set_enabled(self, enabled: bool) -> None:
        for button in self.buttons + [self.rebuild_button]:
            button.setEnabled(enabled)
