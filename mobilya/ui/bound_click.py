"""Bound parts by clicking in the 3D view (stage BP2).

``BoundClicks`` belongs to the bound part page (``mobilya.ui.bound_panel.BoundController``). While that page is
shown, the workbench's selection observer hands every click in the 3D view to ``view_clicked``:

- **a click into a space** (on the back of an open cabinet, a side, a shelf, the back of a wall niche, through a
  door): the face is found from the picked point, then what closes the space in front of it in the six directions
  of the clicked object's frame (``mobilya.domain.bound.pick``). The click box lists those faces with their names
  and distances, the 3D view shows them and the board-to-be (see-through), and one big button makes it:
  **＋ Shelf here** (a lying board), **＋ Partition here** (standing across), **＋ Divider here** (standing along).
  The three orientation buttons and **⇅** flip the board (which way its thickness runs); the board is spread evenly
  in the space (copies) or lies on the clicked face (alignment beyond / centred / before, gap); thickness.
- **a click on a bound board**: its page opens (all its copies are selected in 3D); the faces it is bound to are
  shown on the model while it is edited; the click box's buttons change it at once, one Undo step each.
- **pick mode** (the ⌖ button next to a face of the form): the next click on a face sets that face; Esc cancels.
- **bind to a face** (the box's "⌖ Put on a face" button, October 2026): the next click on a face builds the board on
  it — its two other directions run between the faces around the space in front of it — for a new part, or for the
  part being edited (its new reference; its name, panel, edges, grain and joints stay). The box's steps say where the
  user is: 1 the part, 2 the face, 3 the gap and how it lies, 4 add or apply.
- **between two faces** (the box's "↔ Between two faces" button, October 2026): a click on a face, then on the face
  opposite it: the board is proposed from one to the other (``pick.space_between``), sized by them, however many parts
  stand between; Add makes it.
- **a new relation** (the box's "⇥ Bind a face" button on a part being edited, October 2026): click a face of the
  board, then the reference face in the same plane (against it or flush with it); the face is bound to it at once
  (``mobilya.domain.bound.relation``), one Undo step; a face at an angle is refused with the reason.

November 2026, the face-to-face redesign:

- **the mouse shows before the click** (``hovered``, fed by ``mobilya.ui.bound_hover``): over a space the board that a
  click would make is shown see-through with the face's name; while a face of the board waits for its reference, the
  board as it would be once bound (or the reason it cannot be, in red); over the board being edited, the face a click
  would pick. The line under the tools says it in words;
- **the face card** (``mobilya.ui.bound_faces``) lists the six faces of the proposal or the part being edited with what
  holds each one; ⌖ binds a face, ✕ frees an end, the number is its gap or size, the angle turns the face it is bound
  to, the joint is its own rule;
- **a click on a face of the board being edited** picks that face for binding (the "⇥ Bind a face" button is the same
  without the first click), the next click on another face binds it — no mode to choose first.

Nothing here changes the model by itself: the click box fills the bound part form, whose Add / Apply go through the
command layer (``bound_create`` / ``bound_update``: one transaction, one Undo step). The 3D marks are drawn by a
view hook of the workbench (``bound_preview``, Coin nodes outside the document: no Undo step, nothing saved).
"""
from dataclasses import asdict, replace
import logging
from typing import Any

from mobilya.domain.bound import backs, pick, relation
from mobilya.domain.bound.geometry import side_axis
from mobilya.domain.bound.panel_models import DEFAULT_MODEL, THICKNESS
from mobilya.domain.bound.scene import scene_of
from mobilya.domain.bound.solver import Memory, solve
from mobilya.domain.bound.spec import ALIGNS, MAX_COUNT, BoundPart
from mobilya.domain.cabinet import GAP_DRAWER_BASE, Cabinet
from mobilya.domain.overrides import replaced
from mobilya.i18n import tr
from mobilya.services import bound as service, space_words
from mobilya.ui.bound_faces import FaceCard
from mobilya.ui.choice_icons import tiles
from mobilya.ui.fields import NumberBox, Segmented, hint_label
from mobilya.ui.space_card import MAX_PIECES, InsideFlow, cabinet_at
from mobilya.ui.qt import (
    QApplication, QEvent, QFormLayout, QFrame, QHBoxLayout, QLabel, QObject, QPushButton, QSpinBox, Qt, QVBoxLayout,
    QWidget,
)

LOG = logging.getLogger("mobilya")
# English source strings (translated when shown).
KIND_TEXTS = (("shelf", "Shelf"), ("partition", "Partition"), ("divider", "Divider"))
KIND_TIPS = {"shelf": "A lying board: a shelf between the faces left and right, in front and behind.",
             "partition": "A standing board across the front: a partition from the face below to the face above.",
             "divider": "A standing board along the front: a divider or a second back."}
CREATE_TEXTS = {"shelf": "＋ Shelf here", "partition": "＋ Partition here", "divider": "＋ Divider here"}
PLACE_TEXTS = (("spread", "placing|Spread"), ("face", "placing|On the face"))
PLACE_TIPS = {"spread": "Spread in the space: the copies share it with equal gaps (one copy sits in the middle).",
              "face": "On the clicked face: the board lies on it (beyond, centred or before it, with a gap)."}
ALIGN_SHORT = (("above", "align|Beyond"), ("centre", "align|Centred"), ("below", "align|Before"))
ALIGN_LONG = {"above": "Beyond the plane", "centre": "Centred", "below": "Before the plane"}
TITLE = "Click into a space"
HINT = ("Click in the 3D view into the space where the board goes: on the back, a side or a shelf you see there "
        "(through a door too). The faces around it are found and the board is shown before it is made.")
PART_NOTE = "Each button changes this bound part at once: one Undo step (Edit ▸ Undo)."
DOT_NOTE = ("<span style='color:#ee7811'>●</span> The orange dot in 3D is where you clicked: the board is proposed for "
            "the space in front of it. It is a marker, not a handle; click elsewhere to move the proposal there.")
# What can go into a clicked gap between the shelves of a cabinet besides a board (a pull-out basket can join later).
GAP_FILLS = (("drawer", "＋ Drawer in this gap", "− Take the drawer out of this gap"),)
STYLE = "QFrame#clickBox { background: white; border: 2px solid #205d90; border-radius: 8px; }"
STEP_NAMES = ("Part", "Face", "Gap and placing", "Add or apply")


# November 2026: what to do now, one line at the top of the box (English source strings, translated when shown).
LEADS = {"idle": "Move the mouse over a space in the 3D view: the board that would go there is shown. Click to choose "
                 "it.",
         "proposal": "Add the board. Another space under the mouse shows what would go there; its faces are under "
                     "'Advanced'.",
         "part": "To bind a face: click it on the board in the 3D view, then the face it goes to. Each face on its "
                 "own row: 'Advanced'."}
AGAINST_TEXTS = {True: "against it", False: "flush with it"}
# November 2026: a back closing a frame of bound boards (``domain.bound.backs``), the cabinets' three ways.
BACK_TEXTS = {"surface": "back|Nailed on", "groove": "back|In a groove", "rabbet": "back|In a rabbet"}
BACK_TIPS = {"surface": "Nailed on the back (overlay): it covers the rear edges of the sides, the bottom and the top.",
             "groove": "In a groove: it reaches 7 mm into the four boards, 18 mm in from their rear edges; the grooves "
                       "are cut into them.",
             "rabbet": "In a rabbet: flush with the rear edges, in a rabbet cut along the four boards."}
BACK_PREFERENCE = "bound_back_type"
# November 2026: a click on a face of a reference volume puts the board against it, named by where it is.
VOLUME_NAMES = {"-z": "Bottom", "+z": "Top", "-x": "Left side", "+x": "Right side", "+y": "Back", "-y": "Front panel"}
FIT_TEXT = "⇲ Fit"
FIT_TIP = ("The board stands inside another board: each end that runs into one stops at its face (bound to it). One "
           "Undo step.")


def volume_side(hit) -> str:
    """The side of a reference volume (kept full: the furniture fills it) a click landed on, "" for anything else."""
    if hit is None or hit.box.group != "face_box" or hit.box.kind != "cavity":
        return ""
    return hit.side


def spec_kind(spec: BoundPart) -> str:
    return backs.back_type(spec) or "surface"


def steps_text(done: int) -> str:
    """The four steps, the first ``done`` ticked and the next one in bold."""
    words = []
    for index, name in enumerate(STEP_NAMES):
        text = f"{index + 1}. {tr(name)}"
        words.append(f"✓ {text}" if index < done else f"<b>● {text}</b>" if index == done else f"○ {text}")
    return "  →  ".join(words)


def _flip(kind: str) -> str:
    """⇅: lying → standing across → standing along → lying."""
    kinds = pick.KINDS
    return kinds[(kinds.index(kind) + 1) % len(kinds)]


class ClickBox(QFrame):
    """The click flow on the bound part page: the faces found, the orientation, how it is placed, the big button."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("clickBox")
        self.setStyleSheet(STYLE)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)      # keeps the keyboard focus when a button disappears
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(5)
        self.steps = QLabel("")             # the four steps of October 2026 (kept for the lessons; not shown)
        self.steps.setWordWrap(True)
        self.steps.setStyleSheet("border: none;")
        self.steps.hide()
        layout.addWidget(self.steps)
        self.step_hint = QLabel("")         # November 2026: one line saying what to do now
        self.step_hint.setWordWrap(True)
        self.step_hint.setStyleSheet("border: none; font-weight: 600; color: #205d90;")
        layout.addWidget(self.step_hint)
        tools = QHBoxLayout()
        tools.setSpacing(4)
        self.face_button = QPushButton(tr("⌖ Put on a face"))
        self.face_button.setToolTip(tr("The next click on a face in the 3D view builds the board on it: its other two "
                                       "directions run between the faces around the space in front of it."))
        self.between_button = QPushButton(tr("↔ Between two faces"))
        self.between_button.setCheckable(True)
        self.between_button.setToolTip(tr("Click a face, then the face opposite it: a board sized to run from one to "
                                          "the other is shown, ready to add."))
        self.relation_button = QPushButton(tr("⇥ Bind a face"))
        self.relation_button.setCheckable(True)
        self.relation_button.setToolTip(tr("Bind one face of this board to another face: click the board's face, then "
                                           "the face it goes to (against it, flush with it or at an angle for an end); "
                                           "the result shows under the mouse first. One Undo step."))
        for button in (self.face_button, self.between_button, self.relation_button):
            button.setMinimumHeight(34)
            tools.addWidget(button)
        layout.addLayout(tools)
        self.hover_line = hint_label("")    # November 2026: what is under the mouse and what a click there does
        self.hover_line.hide()
        layout.addWidget(self.hover_line)
        self.title = QLabel(tr(TITLE))
        self.title.setStyleSheet("font-weight: 650; border: none;")
        layout.addWidget(self.title)
        self.where = QLabel("")             # stage 4: where the clicked space is ("Niche between Wall 1 and Wall 3")
        self.where.setWordWrap(True)
        self.where.setStyleSheet("border: none;")
        self.where.hide()
        layout.addWidget(self.where)
        self.hint = hint_label(tr(HINT))
        layout.addWidget(self.hint)
        self.faces = QLabel("")
        self.faces.setWordWrap(True)
        self.faces.setStyleSheet("border: none;")
        self.faces.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.faces)
        self.dot_note = hint_label(tr(DOT_NOTE))
        layout.addWidget(self.dot_note)

        self.kind_row = QWidget()
        kind_row = QHBoxLayout(self.kind_row)
        kind_row.setContentsMargins(0, 0, 0, 0)
        kind_row.setSpacing(4)
        # November 2026: the choices by their pictures (ui/choice_icons.py), the long words their tooltips.
        self.kind = tiles("board_kind", tuple((key, tr(KIND_TIPS[key])) for key, _ in KIND_TEXTS), 3, compact=True)
        kind_row.addWidget(self.kind, 1)
        self.flip_button = QPushButton("⇅")
        self.flip_button.setFixedSize(40, 40)
        self.flip_button.setStyleSheet("padding: 0px; font-size: 14pt;")
        self.flip_button.setToolTip(tr("Flip the board: lying → standing across → standing along (which way its "
                                       "thickness runs)"))
        self.flip_button.setAccessibleName(tr("Flip the board"))
        kind_row.addWidget(self.flip_button)
        layout.addWidget(self.kind_row)
        self.back_type = tiles("back_type", tuple((key, tr(BACK_TIPS[key])) for key in backs.TYPES), 3,
                               compact=True)        # November 2026: a back's type, as the cabinets' backs
        self.back_type.hide()
        layout.addWidget(self.back_type)

        self.placing = tiles("placing", tuple((key, tr(PLACE_TIPS[key])) for key, _ in PLACE_TEXTS), 2, compact=True)
        layout.addWidget(self.placing)

        self.align = tiles("plane_align", tuple((key, f"{tr('Alignment')}: {tr(ALIGN_LONG[key])}") for key in ALIGNS),
                           3, compact=True)
        layout.addWidget(self.align)

        values = QFormLayout()
        values.setContentsMargins(0, 0, 0, 0)
        self.count = QSpinBox()
        self.count.setRange(1, MAX_COUNT)
        self.count.setMinimumHeight(34)
        self.count.setKeyboardTracking(False)          # typed "12" is one change, not "1" then "12"
        self.count.setToolTip(tr("How many boards share the space with equal gaps"))
        self.count_label = QLabel(tr("Copies"))
        values.addRow(self.count_label, self.count)
        self.gap = NumberBox(-5000, 5000, 1, 1, " mm")
        self.gap.use_length_unit()
        self.gap.setToolTip(tr("Distance from the face; negative reaches into the part (a back in a groove)."))
        self.gap_label = QLabel(tr("Gap"))
        values.addRow(self.gap_label, self.gap)
        self.thickness = NumberBox(THICKNESS[0], THICKNESS[1], 1, 1, " mm")
        self.thickness_label = QLabel(tr("Thickness"))
        values.addRow(self.thickness_label, self.thickness)
        layout.addLayout(values)

        # Stage 4: "How many?" 1–5 as on the card for a space of a cabinet (the copies field: under "Advanced").
        self.pieces_row = QWidget()
        pieces = QHBoxLayout(self.pieces_row)
        pieces.setContentsMargins(0, 0, 0, 0)
        self.pieces_label = QLabel(tr("How many?"))
        self.pieces_label.setStyleSheet("border: none;")
        pieces.addWidget(self.pieces_label)
        self.pieces = Segmented()
        for number in range(1, MAX_PIECES + 1):
            self.pieces.addItem(str(number), number)
        for button, number in zip(self.pieces.buttons(), range(1, MAX_PIECES + 1)):
            button.setAccessibleName(f"{tr('How many?')} {number}")
        self.pieces.setAccessibleName(tr("How many?"))
        pieces.addWidget(self.pieces, 1)
        self.pieces_row.hide()
        layout.addWidget(self.pieces_row)

        self.create_button = QPushButton(tr(CREATE_TEXTS["shelf"]))
        self.create_button.setObjectName("primary")
        self.create_button.setMinimumHeight(46)
        self.create_button.setToolTip(tr("Make this board: one Undo step. It follows its faces from now on."))
        layout.addWidget(self.create_button)
        self.fit_button = QPushButton(tr(FIT_TEXT))   # November 2026: a board standing inside another one
        self.fit_button.setToolTip(tr(FIT_TIP))
        self.fit_button.setMinimumHeight(38)
        self.fit_button.hide()
        layout.addWidget(self.fit_button)
        self.card = FaceCard()              # November 2026: the six faces of the board
        self.card.hide()
        layout.addWidget(self.card)
        # October 2026: the new drawer's front inside the opening or over the carcass edges (no doors in the bay).
        self.gap_front = tiles("fit", (("inset", tr("Inside the opening")), ("overlay", tr("Over the carcass edges"))), 2,
                               compact=True)
        self.gap_front.setToolTip(tr("Where the front of the new drawer sits. Its depth and how its bottom is held: "
                                     "click its front and open 'This part'."))
        self.gap_front.hide()
        layout.addWidget(self.gap_front)
        self.fill_buttons: dict[str, QPushButton] = {}
        for key, text, _ in GAP_FILLS:
            button = QPushButton(tr(text))
            button.setMinimumHeight(40)
            button.setToolTip(tr("The clicked space is a gap between the shelves of the cabinet: put a drawer into it "
                                 "(it follows the shelves; one Undo step)."))
            button.hide()
            layout.addWidget(button)
            self.fill_buttons[key] = button
        self.note = hint_label(tr(PART_NOTE))
        layout.addWidget(self.note)
        status_row = QHBoxLayout()
        self.status = QLabel("")
        self.status.setWordWrap(True)
        self.status.setStyleSheet("border: none;")
        status_row.addWidget(self.status, 1)
        self.cancel_button = QPushButton(tr("Cancel (Esc)"))
        self.cancel_button.setObjectName("link")
        self.cancel_button.hide()
        status_row.addWidget(self.cancel_button)
        layout.addLayout(status_row)


class _EscapeFilter(QObject):
    """Esc anywhere in FreeCAD cancels picking a face (installed only while picking)."""

    def __init__(self, clicks: "BoundClicks") -> None:
        super().__init__()
        self.clicks = clicks

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802 - Qt API
        kind = event.type()
        if kind in (QEvent.Type.ShortcutOverride, QEvent.Type.KeyPress) and (
                self.clicks.armed is not None or self.clicks.relating or self.clicks.between):
            if event.key() == Qt.Key.Key_Escape:
                if kind == QEvent.Type.ShortcutOverride:
                    event.accept()          # no FreeCAD shortcut takes it: the key press comes to us
                else:
                    self.clicks.disarm(cancelled=True)
                return True
        return False


class BoundClicks(QObject):
    def __init__(self, controller: Any) -> None:
        super().__init__()
        self.controller = controller
        self.app = controller.app
        self.space: pick.Space | None = None
        self.kind = "shelf"
        self.volume = ""                 # November 2026: the reference volume's side the proposal stands against
        self.crossing = False            # the proposal runs across other boards on purpose (between two faces)
        self.placing = "auto"            # auto: on the clicked face when it is parallel to the board, else spread
        self.align_choice = ""
        self.armed: Any = None           # the face picker waiting for a click in 3D
        self.binding = False             # the armed click binds the board to the face (step 2), not one face only
        self.relating = ""               # a new relation: "face" (the board's face comes), "reference" (its plane)
        self.relation_face = ""          # the board's face of the relation (a1 … t2) and the way it looks (world)
        self.relation_normal: tuple | None = None
        self.between = ""                # between two faces: "first" (its first face comes), "second"
        self.between_hit: pick.Hit | None = None
        self.marks: pick.Marks | None = None
        self.hover: pick.Marks | None = None      # November 2026: what the mouse shows (None: nothing)
        self._scenes: dict = {}                   # the scenes of the project shown, for the mouse (built once)
        self._syncing = False
        self._filter = _EscapeFilter(self)
        self.box = ClickBox()
        box = self.box
        # November 2026 (bound part revision): a space of a cabinet gets the cabinet's own parts from a card.
        self.inside = InsideFlow(self)
        box.layout().insertWidget(box.layout().indexOf(box.step_hint) + 1, self.inside.card)
        card = box.card
        card.bind_requested.connect(self.bind_face)
        card.free_requested.connect(self.free_face)
        card.value_entered.connect(self.set_face_value)
        card.turn_entered.connect(self.turn_face)
        card.joint_chosen.connect(self.joint_face)
        card.row_selected.connect(self.mark_face)
        box.kind.currentIndexChanged.connect(lambda *_: self.set_kind(box.kind.currentData()))
        box.back_type.currentIndexChanged.connect(lambda *_: self.set_back_type(box.back_type.currentData()))
        box.flip_button.clicked.connect(self.flip)
        box.placing.currentIndexChanged.connect(lambda *_: self.set_placing(box.placing.currentData()))
        box.align.currentIndexChanged.connect(lambda *_: self.set_align(box.align.currentData()))
        box.count.valueChanged.connect(self.set_count)
        box.pieces.currentIndexChanged.connect(lambda *_: self._pieces_chosen())
        box.gap.valueChanged.connect(lambda value: self._mirror(controller.start.gap, value))
        box.thickness.valueChanged.connect(lambda value: self._mirror(controller.thickness, value))
        for field in (box.gap, box.thickness):
            field.lineEdit().returnPressed.connect(self._apply_typed)
        box.create_button.clicked.connect(self.create)
        box.fit_button.clicked.connect(self.fit)
        box.face_button.clicked.connect(self.arm_binding)
        box.relation_button.clicked.connect(self.start_relation)
        box.between_button.clicked.connect(self.start_between)
        for key, button in box.fill_buttons.items():
            button.clicked.connect(lambda _=False, k=key: self.fill_gap(k))
        box.cancel_button.clicked.connect(lambda: self.disarm(cancelled=True))
        for picker in self.pickers():
            picker.pick_requested.connect(lambda p=picker: self.arm(p))
        controller.expert.toggled.connect(self.set_full)
        controller.new_button.clicked.connect(self.reset)
        body = controller.form_body
        body.insertWidget(0, self.box)              # at the top of the form: the click flow comes first
        self.app.types.type_choice.currentIndexChanged.connect(lambda *_: self._mode_changed())
        self.app.operation_done.connect(self._operation_done)
        self._tips()
        self.set_full(controller.expert.isChecked())
        self._sync()

    def _mode_changed(self) -> None:
        if self.controller.mode == "bound":
            self.form_changed()
        else:
            self.clear()
        self._track()

    def _track(self) -> None:
        """November 2026: follow the mouse in the 3D view while the page is shown (stop otherwise)."""
        hook = self.app.view_hooks.get("bound_hover_track")
        if hook is None:
            return
        want = self.controller.mode == "bound" and bool(self.app.document)
        try:
            hook(self.app.document or "", self.hovered if want else None)
        except Exception:  # noqa: BLE001 - the hover is a convenience; the page works without it
            LOG.info("The 3D view could not be followed", exc_info=True)

    def _operation_done(self, kind: str, ok: bool) -> None:
        """A made or deleted part, another project: the clicked space is used up."""
        if ok and kind in ("bound_create", "bound_delete", "open", "select", "new_project", "import_json"):
            self.space = None
            self.crossing = False
            if self.volume:              # a board against a volume face: the next click starts from a shelf again
                self.kind, self.volume = "shelf", ""
            if kind in ("new_project", "open", "import_json"):
                # Every project starts with one shelf spread in the space (the lessons say so).
                self.kind, self.placing, self.align_choice = "shelf", "auto", ""
                for field, value in ((self.box.count, 1), (self.box.gap, 0.0), (self.controller.count, 1)):
                    field.blockSignals(True)
                    field.setValue(value)
                    field.blockSignals(False)
            elif kind == "bound_create":
                # November 2026: the next part starts from one copy again (two shelves made a partition come out
                # twice: the count stayed from the last part).
                for field in (self.box.count, self.controller.count):
                    field.blockSignals(True)
                    field.setValue(1)
                    field.blockSignals(False)
            self.form_changed()
        else:
            self._sync()                    # the buttons are usable again after the change

    def reset(self) -> None:
        """＋ New bound part: back to the start of the click flow."""
        self.disarm()
        self.space = None
        self._say("")
        self.form_changed()

    def _tips(self) -> None:
        try:
            from mobilya.ui import tips
            tips.attach(self.box.hint, "bound_space")
            tips.attach(self.box.title, "bound_space")
            for button in self.box.align.buttons() + self.controller.align.buttons():
                tips.attach(button, "bound_align")
        except (ImportError, KeyError):            # pragma: no cover - the tips are a convenience
            LOG.info("Bound part tips not attached", exc_info=True)

    # ------------------------------------------------------------------ state
    def pickers(self) -> list:
        c = self.controller
        return [c.start, c.end, c.span_a.first, c.span_a.second, c.span_b.first, c.span_b.second]

    def wants_clicks(self) -> bool:
        """The bound part page is shown: a click in 3D is about bound parts (not "This part" of a cabinet)."""
        return self.controller.mode == "bound" and self.app.document is not None

    def state(self, key: str) -> Any:
        """What the lessons read: ``space`` (the host of a clicked space or ""), ``kind``, ``armed``, ``into``,
        ``place``, ``pieces``."""
        if key == "space":
            return self.space.host_label if self.space is not None else ""
        if key == "kind":
            return self.kind
        if key == "armed":
            return self.armed is not None
        if key == "into":                   # November 2026: "cabinet" (its own parts) or "bound" in a cabinet
            return self.inside.into
        if key == "place":                  # stage 4: "niche", "cabinets", "between", "front" ("" before a click)
            if self.space is None:
                return ""
            try:
                return space_words.kind_of(self.controller.scene(), self.space)
            except (KeyError, AttributeError, ValueError):
                return ""
        if key == "pieces":                 # how many boards the new one makes
            return self.controller.count.value()
        return None

    def _mode(self) -> str:
        c = self.controller
        if c.selected is not None:
            return "part"
        return "proposal" if self.space is not None else "idle"

    def set_full(self, full: bool) -> None:
        """Simple mode: the click flow and the big buttons; the face lists stay one click (or Alt+1…3) away."""
        c = self.controller
        for section in (c.place_section, c.a_section, c.b_section):
            section.set_expanded(full)

    def _say(self, text: str, ok: bool = True) -> None:
        self.box.status.setText(text)
        self.box.status.setObjectName("" if ok else "error")
        self.box.status.style().unpolish(self.box.status)
        self.box.status.style().polish(self.box.status)

    # ------------------------------------------------------------------ a gap between the shelves
    def gap_target(self) -> tuple[dict, Cabinet, int, int] | None:
        """(cabinet model, its spec, bay, gap) when the clicked space is a gap between the shelves of a cabinet."""
        at = cabinet_at(self.app.project, self.space)
        if at is None:
            return None
        model, spec, x, z = at
        found = spec.gap_at(x, z)
        return (model, spec, *found) if found is not None else None

    def fill_gap(self, kind: str = "drawer") -> bool:
        """Put a drawer into the clicked gap (or take it out): the cabinet changes, one Undo step."""
        target = self.gap_target()
        if target is None or kind != "drawer":
            return False
        model, spec, bay, gap = target
        chosen = set(spec.gap_drawers) ^ {spec.gap_drawer_code(bay, gap)}
        face = f"{spec.drawer_identity(bay, GAP_DRAWER_BASE + gap - 1)[1]}_face"
        front = self.box.gap_front.currentData() if not self.box.gap_front.isHidden() else None
        overrides = replaced(tuple(spec.overrides), face, "front")       # a new drawer starts from the rule
        if len(chosen) > len(spec.gap_drawers) and front and front != spec.gap_drawer_front:
            overrides = replaced(overrides, face, "front", front)
        try:
            changed = replace(spec, gap_drawers=tuple(sorted(chosen)), overrides=overrides)
        except ValueError as exc:
            self._say(str(exc), False)
            return False
        shown = self.app.tabs.currentWidget()         # the outputs stay on the tab the user is looking at
        ok = self.app._dispatch("units_change", {"document": self.app.document, "title": "Drawer in a gap",
                                                 "units": [{"name": model["name"], "spec": asdict(changed)}]})
        if self.app.tabs.currentWidget() is not shown:
            self.app.tabs.setCurrentWidget(shown)
        if ok:
            self._say(tr("Drawer put into gap {gap} of bay {bay}.", gap=gap, bay=bay + 1)
                      if len(chosen) > len(spec.gap_drawers) else
                      tr("Drawer taken out of gap {gap} of bay {bay}.", gap=gap, bay=bay + 1))
        self._sync()
        return ok

    def _sync_fills(self, mode: str) -> None:
        target = self.gap_target() if mode == "proposal" else None
        empty = target is not None and (target[2], target[3]) not in target[1].gap_drawer_slots()
        shown = empty and target[2] not in target[1].door_bays()       # behind doors a front stays inside
        self.box.gap_front.setVisible(shown)
        where = (target[0]["name"], target[2], target[3]) if shown else None
        if shown and where != getattr(self, "_front_for", None):     # a new gap starts from the cabinet's rule
            self.box.gap_front.setCurrentIndex(max(0, self.box.gap_front.findData(target[1].gap_drawer_front)))
        self._front_for = where
        for key, text, out_text in GAP_FILLS:
            button = self.box.fill_buttons[key]
            button.setVisible(False)            # November 2026: the card's "Drawer" does it (ui/space_card.py)
            if target is not None:
                _, spec, bay, gap = target
                button.setText(tr(out_text) if (bay, gap) in spec.gap_drawer_slots() else tr(text))
                button.setEnabled(self.app.cad is not None and not self.app._busy)

    # ------------------------------------------------------------------ the box follows the form
    def form_changed(self) -> None:
        """The bound part form changed (typed, loaded, refreshed): the box and the 3D marks follow."""
        self._scenes.clear()                # the project may have changed: the mouse's scenes are built again
        self._sync()
        self.draw()
        if self.controller.mode == "bound":
            self._track()

    def _sync(self) -> None:
        c, box = self.controller, self.box
        mode = self._mode()
        self._syncing = True
        try:
            idle = mode == "idle"
            box.hint.setVisible(idle)
            box.title.setText(tr(TITLE) if mode != "part" else tr("This bound part"))
            lines = self.space.lines() if mode == "proposal" and self.space is not None else []
            if mode == "proposal" and self.space is not None:
                sizes = [self.space.size(axis) for axis in range(3)]
                if all(size is not None for size in sizes):
                    lines.append(tr("Space: {sizes}", sizes=" × ".join(pick.length(s) for s in sizes)))
            box.faces.setText("\n".join(lines))
            box.faces.setVisible(bool(lines) and c.expert.isChecked())     # the face card says it (Nov 2026)
            box.dot_note.setVisible(mode == "proposal" and self.space is not None and self.space.hit is not None)
            layout_mode = c._layout_mode()
            kind = self._part_kind() if mode == "part" else self.kind
            box.kind.setCurrentIndex(box.kind.findData(kind))
            placing = "spread" if layout_mode == "spread" else "face" if layout_mode == "face" else ""
            if placing:
                box.placing.setCurrentIndex(box.placing.findData(placing))
            back = self._back_kind() if mode == "part" else ""
            box.back_type.setVisible(bool(back))
            if back:
                box.back_type.setCurrentIndex(box.back_type.findData(back))
            for widget in (box.kind_row, box.placing):
                widget.setVisible(not idle and not back and (bool(placing) or widget is box.kind_row))
            box.flip_button.setVisible(True)            # in the kind's row; ``_simple`` hides it with "Advanced" closed
            counted = layout_mode in ("spread", "step", "step_centred")
            for widget in (box.count_label, box.count):
                widget.setVisible(not idle and counted)
            box.count.setValue(c.count.value())
            aligned = layout_mode in ("face", "step", "distances")
            box.align.setVisible(not idle and aligned and not back)
            box.align.setCurrentIndex(max(box.align.findData(c.align.currentData()), 0))
            for widget in (box.gap_label, box.gap):
                widget.setVisible(not idle and layout_mode == "face" and not back)
            box.gap.setValue(c.start.gap.value())
            for widget in (box.thickness_label, box.thickness):
                widget.setVisible(not idle)
            box.thickness.setValue(c.thickness.value())
            box.create_button.setText(tr(CREATE_TEXTS[self.kind]))
            if mode != "proposal" and box.create_button.hasFocus():
                # A hidden button with the keyboard focus hands it on, in FreeCAD maybe to another document's 3D
                # view, which makes that document active: the box keeps it.
                box.setFocus(Qt.FocusReason.OtherFocusReason)
            box.create_button.setVisible(mode == "proposal")
            ready = self.app.cad is not None and not self.app._busy and not getattr(c, "_error", "")
            box.create_button.setEnabled(ready)
            self._sync_fills(mode)
            box.note.setVisible(mode == "part")
            canvas = (c._selected_model() or {}).get("canvas") if mode == "part" else ""
            box.face_button.setVisible(not canvas)       # a canvas's board is placed by its canvas
            box.face_button.setEnabled(self.app.cad is not None and not self.app._busy and self.armed is None
                                   and not self.relating)
            box.relation_button.setVisible(mode == "part" and not canvas)
            box.relation_button.setEnabled(self.app.cad is not None and not self.app._busy and self.armed is None)
            box.relation_button.setChecked(bool(self.relating))
            box.between_button.setVisible(mode != "part")
            box.between_button.setEnabled(self.app.cad is not None and not self.app._busy and self.armed is None
                                          and not self.relating)
            box.between_button.setChecked(bool(self.between))
            done = 1 if mode == "idle" else 3 if mode == "part" and c.form_is_dirty() else 2
            box.steps.setText(steps_text(done))
            box.step_hint.setText(tr(LEADS[mode]) if not canvas else tr(
                "This board belongs to a canvas: its place and size come from the canvas. Its material, edge bands, "
                "grain, holes and joints are set here."))
            self._sync_card(mode, canvas)
            box.fit_button.setVisible(mode in ("proposal", "part") and not canvas and bool(self._overlaps()))
            self._simple(mode, counted)
            c.fold(mode)
            self.inside.sync(mode)
        finally:
            self._syncing = False

    def _simple(self, mode: str, counted: bool) -> None:
        """Stage 4: a new board with "Advanced" closed is offered like a space of a cabinet: "What goes into this
        space?", where it is, the kind, "How many?" and the button; the placing, the alignment, the gap and the
        thickness are under "Advanced"."""
        c, box = self.controller, self.box
        simple = mode == "proposal" and self.space is not None and not c.advanced.isChecked()
        box.where.setVisible(simple)
        box.pieces_row.setVisible(simple and counted)
        if not simple:
            return
        box.title.setText(tr("What goes into this space?"))
        try:
            box.where.setText(space_words.words(c.scene(), self.space))
        except (KeyError, AttributeError, ValueError):
            box.where.setText("")
        for widget in (box.placing, box.align, box.gap_label, box.gap, box.thickness_label, box.thickness,
                       box.count_label, box.count, box.flip_button, box.dot_note, box.faces):
            widget.setVisible(False)
        box.pieces.blockSignals(True)
        box.pieces.setCurrentIndex(box.pieces.findData(c.count.value()))
        box.pieces.blockSignals(False)

    def _pieces_chosen(self) -> None:
        number = self.box.pieces.currentData()
        if not self._syncing and number:
            self.box.count.setValue(int(number))

    def _overlaps(self) -> list:
        try:
            solution = self.controller._solution()
        except ValueError:
            return []
        return list(solution.overlaps) if solution.ok else []

    def _sync_card(self, mode: str, canvas: Any) -> None:
        """November 2026: the face card shows the proposal's or the part's six faces."""
        c, card = self.controller, self.box.card
        rows = []
        if mode in ("proposal", "part") and not canvas:
            try:
                spec = c.spec()
                solution = c._solution()
            except ValueError:
                spec = solution = None
            if spec is not None:
                scene = c.scene()
                rows = relation.bindings(spec, solution if solution.ok else None, scene)
        card.setVisible(bool(rows) and c.advanced.isChecked())     # the faces: under "Advanced" (stage 3)
        if not rows:
            return
        by_face = {row.face: row for row in rows}
        freeable = {face for name in ("a", "b") for face in (f"{name}1", f"{name}2")
                    if by_face[f"{name}1"].state == by_face[f"{name}2"].state == "bound"}
        joints = getattr(c, "joints", None)
        states = {face: label.text() for face, label in joints.face_states.items()} if joints is not None else {}
        rules = {face: choice.currentData() or "" for face, choice in joints.face_choices.items()} \
            if joints is not None else {}
        hinges = {row.face: relation.hinges(scene, row.ref) for row in rows
                  if row.ref is not None and row.state == "bound"}
        armed = self.relation_face if self.relating == "reference" else ""
        card.show_rows(rows, freeable, states, armed, hinges, rules)

    def _part_kind(self) -> str:
        try:
            return pick.kind_of(self.controller._solution())
        except ValueError:
            return self.kind

    # ------------------------------------------------------------------ 3D
    def draw(self) -> None:
        """The marks of the form's board in the 3D view (none while the page is hidden or the form is untouched)."""
        c = self.controller
        marks = None
        if c.mode == "bound" and self.app.document and self.inside.active():
            marks = pick.marks(c.scene(), None, self.space)      # the cabinet's parts: only where the user clicked
        elif c.mode == "bound" and self.app.document and (self.space is not None or c.selected is not None
                                                          or not getattr(c, "_fresh", True)):
            try:
                solution = c._solution()
            except ValueError:
                solution = None
            proposal = c.selected is None or c.form_is_dirty()
            marks = pick.marks(c.scene(), solution, self.space if c.selected is None else None, proposal)
        self.marks = marks
        self._hook("bound_preview", marks)

    def clear(self) -> None:
        """The page is left or the project changed: nothing of the preview stays in 3D."""
        self.disarm()
        self.marks = None
        self._hook("bound_preview", None)
        self._show_hover(None)

    def _hook(self, name: str, *values: Any) -> None:
        hook = self.app.view_hooks.get(name)
        if hook is None or not self.app.document:
            return
        try:
            hook(self.app.document, *values)
        except Exception:  # noqa: BLE001 - the 3D marks are a convenience; the panel works without them
            LOG.info("The bound part view hook %s failed", name, exc_info=True)

    # ------------------------------------------------------------------ clicks
    def view_clicked(self, picks: list[tuple[str, str]], click: tuple | None) -> bool:
        """A click in the 3D view (or the tree) while the bound part page is shown. ``picks``: (owner, role) of the
        selected Freeniture objects; ``click``: (object, sub-element, picked point) of the last click."""
        c, app = self.controller, self.app
        if app._busy or not app.document:
            return False
        _name, element, point = click if click else ("", "", None)
        in_view = point is not None and bool(element)
        owner, role = picks[-1] if picks else ("", "")
        role = role.split("::")[0]
        self._show_hover(None)              # the click is answered; the mouse shows again when it moves
        if self.relating:
            return self._relation_click(point if in_view else None, owner, role)
        if self.between:
            return self._between_click(point if in_view else None, owner, role)
        if self.armed is not None:
            return self._picked(point if in_view else None, owner, role)
        names = [m.get("name") for m in c.parts()]
        if owner in names:
            if owner == c.selected and in_view and not (c._selected_model() or {}).get("canvas"):
                # November 2026: a face of the board being edited: it is the face to bind; the next click binds it.
                return self._own_face_click(point, owner, role)
            if not (in_view and self._large_face(point, owner, role)):
                return self._open_part(owner, [o for o, _ in picks if o in names and o != owner])
            # November 2026: the large face of another bound board: the space in front of it, as a cabinet's board
            # (a shelf on the side's inner face); its edge, the list or the tree opens it.
        if not in_view:
            self._say(tr("Click a face in the 3D view: the space in front of it is used."), False)
            return True
        if c.form_is_dirty():
            self._say(tr("Apply or undo the form changes first, then click a new space."), False)
            return True
        scene = scene_of(app.project)
        hit = pick.face_at(scene, point, owner, role)
        if hit is None:
            self._say(tr("No face of a Freeniture part there: click a face of a cabinet, a wall or a bound part."), False)
            return True
        opening = backs.opening_at(scene, hit)
        if opening is not None:                     # November 2026: the rear of a frame of boards: its back
            return self.add_back(opening)
        if c.selected is not None or getattr(c, "part_panel", False):
            c.use_board_panel()                     # not the shown part's model (a back's MDF 8 mm)
        self.space = pick.space_at(scene, hit)
        self.placing, self.align_choice = "auto", ""
        self.crossing = False
        side = volume_side(hit)
        if side:                                    # November 2026: the board against that face of the volume
            self.kind, self.volume = pick.kind_of_axis(side_axis(side)), side
        elif self.volume:
            self.kind, self.volume = "shelf", ""
        c.selected, c._loaded = None, None
        c._refresh_list()
        self._say("")
        self.propose_here(fresh=True)
        self._hook("bound_select", ())
        self._scroll_up()
        return True

    def _large_face(self, point: tuple, owner: str, role: str) -> bool:
        """Whether a click on a bound board landed on one of its large faces (not on an edge)."""
        hit = pick.face_at(scene_of(self.app.project), point, owner, role)
        return hit is not None and hit.box.owner == owner and side_axis(hit.side) == hit.box.thickness_axis

    def _scroll_up(self) -> None:
        """The click box at the top of the form comes into view."""
        area = self.box.parentWidget()
        while area is not None and not hasattr(area, "verticalScrollBar"):
            area = area.parentWidget()
        if area is not None:
            area.verticalScrollBar().setValue(0)

    def _open_part(self, name: str, others: list[str]) -> bool:
        c = self.controller
        if name != c.selected and c.form_is_dirty():
            self._say(tr("Apply or undo the form changes first, then pick another bound part."), False)
            return True
        self.space = None
        c.select_part(name)
        self._say(tr("One bound part at a time: {name} is shown.", name=self._label(name)) if others else "", True)
        model = c._selected_model() or {}
        self._hook("bound_select", tuple(copy.get("name", "") for copy in model.get("copies", ()) if copy.get("name")))
        self.form_changed()
        return True

    def _label(self, name: str) -> str:
        model = next((m for m in self.controller.parts() if m.get("name") == name), {})
        return model.get("label", name)

    # ------------------------------------------------------------------ proposals
    def _label_for(self, kind: str) -> str | None:
        """The kind's name (or, against a reference volume's face, where it is: Bottom, Left side…), unless the user
        typed a name of their own."""
        typed = self.controller.label_input.text().strip()
        automatic = {pick.kind_name(k) for k in pick.KINDS} | {tr(name) for name in VOLUME_NAMES.values()}
        if typed and typed not in automatic:
            return typed
        if self.volume and pick.kind_of_axis(side_axis(self.volume)) == kind:
            return tr(VOLUME_NAMES[self.volume])
        return pick.kind_name(kind)

    def propose_here(self, fresh: bool = False) -> bool:
        """Fill the form with a board for the clicked space (nothing is made yet); ``fresh`` (a new click): with the
        workshop's default joint rule set (stage BP3), otherwise with the joints chosen in the form."""
        c, box = self.controller, self.box
        if self.space is None:
            return False
        try:
            spec = pick.propose(self.space, self.kind, self.placing, box.count.value(), self.align_choice,
                                box.gap.value() if self.placing == "face" else 0.0, c.thickness.value(),
                                c._model() or DEFAULT_MODEL, self._label_for(self.kind))
        except ValueError as exc:
            self._say(str(exc), False)
            self._sync()
            return False
        self._say("")
        joints = getattr(c, "joints", None)
        if joints is not None:
            from mobilya.domain.bound.rules import Joints
            spec = replace(spec, joints=Joints(joints.default_set()) if fresh else joints.value())
        # Stage 4: under a sloped ceiling the board goes up to the slope, not to the flat ceiling above it.
        sloped = space_words.onto_slope(spec, c.scene(), self.space)
        if sloped is not None and self._solved(sloped, c.scene()).ok:
            spec = sloped
        c.show_proposal(spec if self.crossing else self._fitted(spec, c.scene()))
        return True

    def _fitted(self, spec: BoundPart, scene) -> BoundPart:
        """November 2026: a new board never stands inside another one: its ends stop at the boards they run into."""
        try:
            fitted = relation.fit(spec, lambda s: self._solved(s, scene), scene)
        except ValueError:
            return spec
        return fitted or spec

    def fit(self) -> None:
        """⇲ Fit: the board being shown (with the form's changes) kept out of the boards it stands inside (a part: one
        Undo step)."""
        c = self.controller
        try:
            spec = c.spec()
        except ValueError as exc:
            self._say(str(exc), False)
            return
        scene = c.scene()
        fitted = relation.fit(spec, lambda s: self._solved(s, scene), scene)
        if fitted is None:
            self._say(tr("It cannot be fitted by its ends: it lies inside the other board across its thickness. Move "
                         "it (its gap) or bind its large face to another face."), False)
            return
        if fitted != spec and self._apply_spec(fitted):
            self._say(tr("Fitted: its ends stop at the boards they ran into."))

    def _respec(self, kind: str, placing: str) -> BoundPart | None:
        """The part being edited, turned or placed again in the space it fills (its faces are found again)."""
        c = self.controller
        try:
            old = c.spec()
            solution = c._solution()
        except ValueError as exc:
            self._say(str(exc), False)
            return None
        centre = pick.centre_of(solution)
        if centre is None:
            self._say(tr("The bound part cannot be built now, so it cannot be turned."), False)
            return None
        host = solution.host
        space = pick.space_around(c.scene(), centre, host.frame, host.owner)
        on = old.layout.start.face if placing == "face" and pick.THICKNESS_AXIS[kind] == solution.axes.get("t") \
            else None
        label = pick.kind_name(kind) if old.label in {pick.kind_name(k) for k in pick.KINDS} else old.label
        try:
            spec = pick.propose(space, kind, placing, old.layout.count, old.layout.align if on else "",
                                old.layout.start.gap if on else 0.0, old.thickness, old.panel, label, on, old.role)
        except ValueError as exc:
            self._say(str(exc), False)
            return None
        return replace(spec, bands=old.bands, grain=old.grain, reference=old.reference, joints=old.joints)

    def _apply_now(self) -> bool:
        """A button's change of the part being edited, applied at once; refused (a board inside another, the
        command's reason), the form goes back to the part as it is."""
        c = self.controller
        if c.update_part():
            return True
        c._load_selected()
        self._sync()
        return False

    def _change_part(self, spec: BoundPart | None) -> bool:
        """An edit of the part being edited: into the form and applied at once (one Undo step)."""
        c = self.controller
        if spec is None:
            self._sync()
            return False
        c.show_proposal(spec, keep=True)
        self._apply_now()
        return True

    def _clean_part(self) -> bool:
        c = self.controller
        if c.form_is_dirty():
            self._say(tr("Apply or undo the form changes first, then change the part."), False)
            self._sync()
            return False
        return True

    # ------------------------------------------------------------------ the buttons
    def set_kind(self, kind: str) -> None:
        if self._syncing or kind not in pick.KINDS:
            return
        mode = self._mode()
        if mode == "part":
            if kind == self._part_kind() or not self._clean_part():
                self._sync()
                return
            self._change_part(self._respec(kind, pick.placing_of(self.controller.spec())))
            return
        self.kind = kind
        if mode == "proposal":
            self.placing, self.align_choice = "auto", ""     # another board: its own way of lying in the space
            self.propose_here()
        else:
            self._sync()

    def flip(self) -> None:
        current = self._part_kind() if self._mode() == "part" else self.kind
        self.set_kind(_flip(current))

    def set_placing(self, placing: str) -> None:
        if self._syncing or placing not in ("spread", "face"):
            return
        mode = self._mode()
        if mode == "part":
            if not self._clean_part() or placing == pick.placing_of(self.controller.spec()):
                self._sync()
                return
            self._change_part(self._respec(self._part_kind(), placing))
            return
        if mode == "proposal":
            self.placing = placing
            self.propose_here()

    def set_align(self, align: str) -> None:
        if self._syncing or align not in ALIGNS:
            return
        c = self.controller
        if self._mode() == "part" and not self._clean_part():
            return
        self.align_choice = align
        c.align.setCurrentIndex(c.align.findData(align))
        if self._mode() == "part" and c.form_is_dirty():
            self._apply_now()

    def set_count(self, count: int) -> None:
        if self._syncing:
            return
        c = self.controller
        if self._mode() == "part" and not self._clean_part():
            return
        c.count.setValue(count)
        if self._mode() == "part" and c.form_is_dirty():
            self._apply_now()

    def _mirror(self, field: Any, value: float) -> None:
        """Gap and thickness of the box are the form's own fields."""
        if self._syncing:
            return
        field.setValue(value)

    def _apply_typed(self) -> None:
        """Enter in the gap or thickness of a part being edited applies it (one Undo step)."""
        c = self.controller
        if self._mode() == "part" and c.form_is_dirty():
            self._apply_now()

    def create(self) -> None:
        if self._mode() == "proposal":
            self.controller.create_part()

    # ------------------------------------------------------------------ picking one face
    def arm(self, picker: Any) -> None:
        """⌖ next to a face: the next click on a face in 3D sets it (Esc or ⌖ again cancels)."""
        if self.armed is picker:
            self.disarm(cancelled=True)
            return
        self.disarm()
        self.armed = picker
        picker.pick_button.setChecked(True)
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self._filter)
        self.box.cancel_button.show()
        self._say(tr("Click a face in the 3D view for '{slot}'. Esc cancels.", slot=picker.title.text()))

    def arm_binding(self) -> None:
        """Step 2: the next click on a face binds the board to it."""
        c = self.controller
        if self.armed is not None:          # pressed again: cancelled
            self.disarm(cancelled=True)
            return
        if c.selected is not None and c.form_is_dirty():
            self._say(tr("Apply or undo the form changes first, then bind the part to another face."), False)
            return
        self.arm(c.start)
        self.binding = True
        self._say(tr("Click the face the board stands on in the 3D view (Esc cancels)."))

    def bind_to(self, hit: pick.Hit) -> bool:
        """The board bound to a picked face: on it (the gap in the form), its other two directions between the faces
        around the space in front of it; a part being edited keeps its name, panel, thickness, edges, grain and joints
        and gets this face as its new reference (Apply changes it, one Undo step)."""
        c = self.controller
        if hit.see_through:
            self._say(tr("A door or a drawer front carries no board: pick a face inside the cabinet."), False)
            return False
        scene = c.scene()
        space = pick.space_at(scene, hit)
        kind = pick.kind_of_axis(side_axis(hit.side))
        old = None
        if c.selected is not None:
            try:
                old = c.spec()
            except ValueError:
                old = c._loaded
        try:
            spec = pick.propose(space, kind, "face", 1, "", c.start.gap.value(), c.thickness.value(),
                                c._model() or DEFAULT_MODEL, self._label_for(kind), hit.ref,
                                old.role if old is not None else "bound_1")
        except ValueError as exc:
            self._say(str(exc), False)
            self._sync()
            return False
        if old is not None:
            spec = replace(spec, label=old.label, panel=old.panel, thickness=old.thickness, bands=old.bands,
                           grain=old.grain, reference=old.reference, joints=old.joints)
        else:
            self.space, self.kind, self.placing, self.align_choice = space, kind, "face", ""
        c.show_proposal(spec, keep=old is not None)
        self._say(tr("Bound to {face}: set the gap and how it lies on it, then add or apply.",
                     face=scene.label(hit.ref)))
        self._hook("bound_select", ())
        return True

    # ------------------------------------------------------------------ between two faces
    def start_between(self) -> None:
        """↔ Between two faces: the next click picks the first face, the one after it the face opposite."""
        if self.between or self.armed is not None or self.relating:     # pressed again: cancelled
            self.disarm(cancelled=True)
            self._sync()
            return
        self.between = "first"
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self._filter)
        self.box.cancel_button.show()
        self._say(tr("1/2: click the first face in the 3D view (a side, a bottom, an upright…). Esc cancels."))
        self._sync()

    def _between_click(self, point: tuple | None, owner: str, role: str) -> bool:
        c = self.controller
        if point is None:
            self._say(tr("Click a face in the 3D view (Esc cancels)."), False)
            return True
        scene = c.scene()
        hit = pick.face_at(scene, point, owner, role)
        if hit is None:
            self._say(tr("No face of a Freeniture part there: click a face of a cabinet, a wall or a bound part."), False)
            return True
        if self.between == "first":
            if hit.see_through:
                self._say(tr("A door or a drawer front carries no board: pick faces inside the cabinet."), False)
                return True
            self.between, self.between_hit = "second", hit
            self._say(tr("2/2: click the face opposite {face}: the board runs from one to the other.",
                         face=scene.label(hit.ref)))
            return True
        try:
            space = pick.space_between(scene, self.between_hit, hit)
        except ValueError as exc:
            self._say(str(exc), False)              # still waiting: another face can be clicked
            return True
        self.disarm()
        self.space, self.kind = space, pick.kind_between(space)
        self.placing, self.align_choice = "auto", ""
        c.selected, c._loaded = None, None
        c._refresh_list()
        self.crossing = True                        # from face to face across what stands between: on purpose
        if self.propose_here(fresh=True):
            self._say(tr("From {first} to {second}: check the board in 3D, then add it.",
                         first=scene.label(space.hit.ref), second=scene.label(hit.ref)))
        self._hook("bound_select", ())
        self._scroll_up()
        return True

    # ------------------------------------------------------------------ binding a face (a relation)
    def _listen(self) -> None:
        """Esc cancels the waiting click; the Cancel link shows."""
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self._filter)
        self.box.cancel_button.show()

    def start_relation(self) -> None:
        """⇥ Bind a face: the next click picks a face of the board, the one after it the face it goes to."""
        c = self.controller
        if self.relating or self.armed is not None:         # pressed again: cancelled
            self.disarm(cancelled=True)
            self._sync()
            return
        if c.selected is None:
            self._say(tr("Pick a bound part first: click its board in the 3D view."), False)
            self._sync()
            return
        if not self._clean_part():
            return
        self.relating = "face"
        self._listen()
        self._say(tr("1/2: click the face of the board you want to bind, in the 3D view (Esc cancels)."))
        self._sync()

    def _word(self, face: str) -> str:
        row = next((r for r in self._rows() if r.face == face), None)
        return row.word if row is not None else face

    def _rows(self) -> list:
        c = self.controller
        try:
            spec, solution = c.spec(), c._solution()
        except ValueError:
            return []
        return relation.bindings(spec, solution if solution.ok else None, None)

    def bind_face(self, face: str) -> None:
        """⌖ on a row of the face card (or a click on the board's face): the next click binds that face."""
        c = self.controller
        if self.relating == "reference" and self.relation_face == face:     # pressed again: cancelled
            self.disarm(cancelled=True)
            self._sync()
            return
        if c.selected is not None and not self._clean_part():
            return
        try:
            solution = c._solution()
        except ValueError as exc:
            self._say(str(exc), False)
            self._sync()
            return
        normal = relation.world_normal(solution if solution.ok else None, face)
        if normal is None:
            self._say(tr("The bound part cannot be built now, so its faces cannot be bound."), False)
            self._sync()
            return
        self.disarm()
        self.relating, self.relation_face, self.relation_normal = "reference", face, normal
        self._listen()
        self.box.card.select(face, emit=False)
        self._say(tr("Move the mouse onto the face the {face} should be bound to: the result is shown. Click to bind "
                     "it (Esc cancels).", face=self._word(face)))
        self._sync()
        self.mark_face(face)

    def _own_face_click(self, point: tuple, owner: str, role: str) -> bool:
        """A click on a face of the board being edited: that face waits for the face it goes to."""
        if not self._clean_part():
            return True
        self.relating = "face"
        self._listen()
        return self._relation_click(point, owner, role)

    def _relation_click(self, point: tuple | None, owner: str, role: str) -> bool:
        c = self.controller
        if point is None:
            self._say(tr("Click a face in the 3D view (Esc cancels)."), False)
            return True
        if self.relating == "face":
            full = scene_of(self.app.project)
            hit = pick.face_at(full, point, owner, role)
            try:
                solution = c._solution()
            except ValueError as exc:
                self._say(str(exc), False)
                return True
            if hit is None or hit.box.owner != c.selected:
                self._say(tr("Click a face of {name} first: the board you are binding.", name=self._label(c.selected)),
                          False)
                return True
            normal = relation.face_normal(hit.box, hit.side)
            face = relation.board_face(solution, normal)
            if not face:
                self._say(tr("The bound part cannot be built now, so its faces cannot be bound."), False)
                return True
            self.relating, self.relation_face, self.relation_normal = "reference", face, normal
            self.box.card.select(face, emit=False)
            self._say(tr("2/2: move the mouse onto the face the {face} should be bound to (the result is shown) and "
                         "click it; Esc cancels.", face=self._word(face)))
            self._sync()
            self.mark_face(face)
            return True
        scene = c.scene()
        if owner and owner == c.selected:
            self._say(tr("That is this board itself: click the face it should be bound to."), False)
            return True
        hit = pick.face_at(scene, point, owner, role)
        if hit is None:
            self._say(tr("No face of a Freeniture part there: click a face of a cabinet, a wall or a bound part."), False)
            return True
        try:
            spec = relation.relate(c.spec(), self.relation_face, hit.ref, self.relation_normal,
                                   relation.reference_normal(scene, hit.ref), c.selected or "")
        except ValueError as exc:
            self._say(str(exc), False)              # still waiting: another reference face can be clicked
            return True
        word = self._word(self.relation_face)
        self.disarm()
        if self._apply_spec(spec):
            self._say(tr("The {face} is bound to {target}.", face=word, target=scene.label(hit.ref))
                      + (" " + tr("Edit ▸ Undo takes it back.") if c.selected is not None else ""))
        self._hook("bound_select", ())
        return True

    # ------------------------------------------------------------------ a back (November 2026)
    def _new_panel(self) -> tuple:
        """(thickness, panel model) of a new board: the form's, or while a part is shown the board's (not its own)."""
        c = self.controller
        if c.selected is not None or getattr(c, "part_panel", False):
            model, thickness = c.board_panel()
            return thickness, model
        return c.thickness.value(), c._model() or DEFAULT_MODEL

    def _back_choice(self) -> str:
        kind = self.app.prefs.get(BACK_PREFERENCE, "surface")
        return kind if kind in backs.TYPES else "surface"

    def _back_kind(self) -> str:
        try:
            return backs.back_type(self.controller.spec(), self.controller.scene())
        except ValueError:
            return ""

    def _back_spec(self, opening: backs.Opening, kind: str = "") -> BoundPart:
        """The back of an opening of the type chosen last, on the cabinets' back panel (MDF 8 mm), its joints the
        workshop's rule set (grooves and rabbets cut) or none (screwed on)."""
        c = self.controller
        kind = kind or self._back_choice()
        panel = backs.back_panel(c.models) or c._model() or DEFAULT_MODEL
        spec = backs.propose_back(opening, kind, panel.thickness, panel)
        return replace(spec, joints=self._back_joints(kind, None))

    def _back_joints(self, kind: str, joints):
        from mobilya.domain.bound.rules import Joints
        if kind == "surface":
            return None                             # screwed on: no holes, no grooves
        if joints is not None and joints.rules is not None and joints.rules.key != "none":
            return joints
        section = getattr(self.controller, "joints", None)
        return Joints(section.default_set()) if section is not None else None

    def add_back(self, opening: backs.Opening) -> bool:
        """A click at the rear of a frame of boards: the back is made at once (one Undo step), its four edges bound
        to the boards round it."""
        c = self.controller
        spec = self._back_spec(opening)
        self.space = None
        c.selected, c._loaded = None, None
        c._refresh_list()
        c.show_proposal(spec)
        problem = getattr(c, "_error", "")
        if problem:
            self._say(tr("No back here: {reason}", reason=problem), False)
            c._enter_create_mode()
            return True
        c.create_part()
        if c.selected:
            self._say(tr("Back added ({kind}): its four edges follow the boards round it. Change its type here; "
                         "Edit ▸ Undo takes it back.", kind=tr(backs.TYPE_NAMES[spec_kind(spec)])))
        self._hook("bound_select", ())
        self._scroll_up()
        return True

    def set_back_type(self, kind: str) -> None:
        """The back being edited screwed on, in a groove or in a rabbet (one Undo step)."""
        if self._syncing or kind not in backs.TYPES:
            return
        c = self.controller
        if self._mode() != "part" or kind == self._back_kind() or not self._clean_part():
            self._sync()
            return
        self.app.prefs.set(BACK_PREFERENCE, kind)
        try:
            spec = backs.retype(c.scene(), c.spec(), c._solution(), kind)
        except ValueError as exc:
            self._say(str(exc), False)
            self._sync()
            return
        spec = replace(spec, joints=self._back_joints(kind, spec.joints))
        if self._apply_spec(spec):
            self._say(tr("The back is now: {kind}.", kind=tr(backs.TYPE_NAMES[kind])))

    # ------------------------------------------------------------------ the face card
    def _apply_spec(self, spec: BoundPart) -> bool:
        """A change of the proposal (into the form) or of the part being edited (applied at once, one Undo step); a
        change that cannot be built leaves everything as it was and says why."""
        c = self.controller
        overlap = self._overlap(spec)
        if overlap:
            self._say(overlap, False)
            self._sync()
            return False
        if c.selected is not None:
            c.show_proposal(spec, keep=True)
            problem = getattr(c, "_error", "")
            if problem:
                c._load_selected()                  # the part stays as it was
                self._say(tr("Not changed: {reason}", reason=problem), False)
                self._sync()
                return False
            if not c.update_part():                 # refused by the command: the panel's message says why
                self._say("")
                self._sync()
                return False
            return True
        try:
            old = c.spec()
        except ValueError:
            old = None
        c.show_proposal(spec)
        problem = getattr(c, "_error", "")
        if problem and old is not None:
            c.show_proposal(old)
            self._say(tr("Not changed: {reason}", reason=problem), False)
            self._sync()
            return False
        return True

    def _overlap(self, spec: BoundPart) -> str:
        """Why the board would stand inside another one ("" when it does not, or it already did before)."""
        c = self.controller
        if self.crossing and c.selected is None:
            return ""                               # between two faces: it crosses them on purpose (cross-halving)
        scene = c.scene()
        try:
            solution = self._solved(spec, scene)
        except ValueError:
            return ""
        if not solution.ok or not solution.overlaps:
            return ""
        try:
            before = self._solved(c._loaded, scene) if c._loaded is not None else None
        except ValueError:
            before = None
        if before is not None and set(solution.overlaps) <= set(before.overlaps):
            return ""                               # no worse than it was: the user is fixing it step by step
        return relation.overlap_text(solution, scene)

    def _card_spec(self) -> tuple[BoundPart, Any] | None:
        c = self.controller
        if c.selected is not None and not self._clean_part():
            return None
        try:
            return c.spec(), c._solution()
        except ValueError as exc:
            self._say(str(exc), False)
            return None

    def free_face(self, face: str) -> None:
        """✕ on a row: the end is free; it keeps its size, measured from the other end."""
        found = self._card_spec()
        if found is None:
            return
        try:
            spec = relation.release(found[0], face, found[1], self.controller.scene())
        except ValueError as exc:
            self._say(str(exc), False)
            return
        word = self._word(face)
        if self._apply_spec(spec):
            self._say(tr("The {face} is free: the board keeps its size.", face=word))

    def set_face_value(self, face: str, value: float) -> None:
        """A gap, a size or the thickness typed on a row (Enter)."""
        found = self._card_spec()
        if found is None:
            return
        try:
            spec = relation.set_value(found[0], face, value)
        except ValueError as exc:
            self._say(str(exc), False)
            self._sync()
            return
        if spec != found[0]:
            self._apply_spec(spec)

    def turn_face(self, face: str, edge: str, angle: float) -> None:
        """The angle of the face a board face is bound to (turned about one of its edges)."""
        found = self._card_spec()
        if found is None:
            return
        try:
            spec = relation.turn(found[0], face, edge, angle)
        except ValueError as exc:
            self._say(str(exc), False)
            self._sync()
            return
        if spec != found[0] and self._apply_spec(spec):
            if angle:
                self._say(tr("The face the {face} is bound to is turned {angle}°.", face=self._word(face),
                             angle=f"{angle:g}"))
            else:
                self._say(tr("The {face} is bound to the face itself again.", face=self._word(face)))

    def joint_face(self, face: str, kind: str) -> None:
        """A joint rule of the face's own ("": the rule set's), as in step Joints."""
        c = self.controller
        joints = getattr(c, "joints", None)
        if joints is None or face not in joints.face_choices:
            return
        if c.selected is not None and not self._clean_part():
            return
        choice = joints.face_choices[face]
        choice.setCurrentIndex(max(choice.findData(kind), 0))
        if c.selected is not None and c.form_is_dirty():
            self._apply_now()

    def mark_face(self, face: str) -> None:
        """A row of the card chosen: its face of the board is marked in 3D."""
        c = self.controller
        try:
            solution = c._solution()
        except ValueError:
            return
        if not solution.ok:
            return
        self._show_hover(pick.hover_marks(None, self._word(face), "active", None, (solution, face)), "")

    # ------------------------------------------------------------------ the mouse (November 2026)
    def _scene(self, full: bool) -> Any:
        key = (id(self.app.project), full, self.controller.selected)
        scene = self._scenes.get(key)
        if scene is None:
            scene = scene_of(self.app.project) if full else self.controller.scene()
            self._scenes[key] = scene
        return scene

    def _show_hover(self, marks: pick.Marks | None, text: str = "") -> None:
        self.hover = marks
        self.box.hover_line.setText(text)
        self.box.hover_line.setVisible(bool(text))
        self._hook("bound_hover", marks)

    def hovered(self, point: tuple | None, owner: str = "", role: str = "") -> None:
        """The mouse over the 3D view (``bound_hover``): show what a click there would do. Changes nothing."""
        c, app = self.controller, self.app
        if point is None or app._busy or not app.document or c.mode != "bound":
            self._show_hover(None)
            return
        try:
            marks, text = self._hover_for(tuple(point), owner, role.split("::")[0])
        except ValueError as exc:
            marks, text = None, f"⚠ {exc}"
        self._show_hover(marks, text)

    def _solved(self, spec: BoundPart, scene: Any) -> Any:
        c = self.controller
        model = c._selected_model() if c.selected else None
        memory = Memory.from_json(model.get("memory")) if model else Memory()
        return solve(scene, spec, c.selected or "", memory, "", True if model is None else set())

    @staticmethod
    def _size_text(solution: Any) -> str:
        return service.summary(solution)

    def _hover_for(self, point: tuple, owner: str, role: str) -> tuple[pick.Marks | None, str]:
        c = self.controller
        if self.relating == "reference":
            return self._hover_reference(point, owner, role)
        full = self._scene(True)
        if self.relating == "face" or (c.selected is not None and owner == c.selected and self.armed is None
                                       and not self.between):
            if owner != c.selected:
                return None, tr("Move the mouse onto the board you are binding.")
            hit = pick.face_at(full, point, owner, role)
            solution = c._solution()
            face = relation.board_face(solution, relation.face_normal(hit.box, hit.side)) if hit else ""
            if not face:
                return None, ""
            word = self._word(face)
            return pick.hover_marks(None, word, "active", None, (solution, face)), tr(
                "Click: the {face} is the face to bind; then click the face it goes to.", face=word)
        hit = pick.face_at(full, point, owner, role)
        if hit is None:
            return None, ""
        label = full.label(hit.ref)
        if self.between == "second" and self.between_hit is not None:
            try:
                space = pick.space_between(full, self.between_hit, hit)
                kind = pick.kind_between(space)
                spec = pick.propose(space, kind, "auto", 1, "", 0.0, *self._new_panel(),
                                    pick.kind_name(kind))
            except ValueError as exc:
                return pick.hover_marks(hit, label, "refused"), f"⚠ {exc}"
            solution = solve(full, spec, "", None, "", True)
            return pick.hover_marks(hit, label, "hover", solution if solution.ok else None), tr(
                "Click: from {first} to here — {size}", first=full.label(self.between_hit.ref),
                size=self._size_text(solution))
        if not self.binding and self.armed is None and not self.between:
            opening = backs.opening_at(full, hit)
            if opening is not None:                 # the rear of a frame of boards: a click adds its back
                spec = self._back_spec(opening)
                solution = solve(full, spec, "", None, "", True)
                if solution.ok:
                    return pick.hover_marks(hit, label, "hover", solution), tr(
                        "Click: ＋ back ({kind}) — {size}", kind=tr(backs.TYPE_NAMES[spec_kind(spec)]),
                        size=self._size_text(solution))
                reason = solution.problems[0] if solution.problems else ""
                return pick.hover_marks(hit, label, "refused"), f"⚠ {reason}"
        if self.binding or (self.armed is None and not self.between and not c.form_is_dirty()):
            names = [m.get("name") for m in c.parts()]
            if hit.box.owner in names and not self.binding and side_axis(hit.side) != hit.box.thickness_axis:
                return pick.hover_marks(hit, label), tr("Click: open {name}.", name=self._label(hit.box.owner))
            try:
                space = pick.space_at(full, hit)
                if self.binding:
                    kind = pick.kind_of_axis(side_axis(hit.side))
                    spec = pick.propose(space, kind, "face", 1, "", c.start.gap.value(), *self._new_panel(),
                                        pick.kind_name(kind), hit.ref)
                else:
                    inside = self.inside.target(space) if self.inside.into == "cabinet" else None
                    if inside is not None:          # a space of a cabinet: the card offers the cabinet's own parts
                        return pick.hover_marks(hit, label), tr(
                            "Click: choose what goes into this space of the cabinet ({space}).",
                            space=self.inside.where(*inside))
                    side = volume_side(hit)
                    kind = pick.kind_of_axis(side_axis(side)) if side else ("shelf" if self.volume else self.kind)
                    name = tr(VOLUME_NAMES[side]) if side else pick.kind_name(kind)
                    spec = pick.propose(space, kind, "auto", 1 if side else self.box.count.value(), "", 0.0,
                                        *self._new_panel(), name)
                    spec = self._fitted(spec, full)
            except ValueError as exc:
                return pick.hover_marks(hit, label, "refused"), f"⚠ {exc}"
            solution = solve(full, spec, "", None, "", True)
            if not solution.ok:
                reason = solution.problems[0] if solution.problems else ""
                return pick.hover_marks(hit, label, "refused"), f"⚠ {reason}"
            if solution.overlaps:
                return pick.hover_marks(hit, label, "refused", solution), "⚠ " + relation.overlap_text(solution, full)
            return pick.hover_marks(hit, label, "hover", solution), tr(
                "Click: {kind} here — {size}", kind=spec.label or pick.kind_name(kind), size=self._size_text(solution))
        return pick.hover_marks(hit, label), label

    def _hover_reference(self, point: tuple, owner: str, role: str) -> tuple[pick.Marks | None, str]:
        """A face of the board waits for its reference: the board as it would be once bound to the face there."""
        c = self.controller
        if owner and owner == c.selected:
            return None, tr("That is this board itself: move onto the face it should be bound to.")
        scene = self._scene(False)
        hit = pick.face_at(scene, point, owner, role)
        if hit is None:
            return None, ""
        label = scene.label(hit.ref)
        ref_n = relation.reference_normal(scene, hit.ref)
        try:
            spec = relation.relate(c.spec(), self.relation_face, hit.ref, self.relation_normal, ref_n,
                                   c.selected or "")
        except ValueError as exc:
            return pick.hover_marks(hit, label, "refused"), f"⚠ {exc}"
        solution = self._solved(spec, scene)
        if not solution.ok:
            reason = solution.problems[0] if solution.problems else ""
            return pick.hover_marks(hit, label, "refused"), f"⚠ {reason}"
        how = tr(AGAINST_TEXTS[sum(a * b for a, b in zip(self.relation_normal, ref_n)) < 0])
        return pick.hover_marks(hit, label, "hover", solution), tr(
            "Click: the {face} is bound to {target} ({how}) — {size}", face=self._word(self.relation_face),
            target=label, how=how, size=self._size_text(solution))

    def disarm(self, cancelled: bool = False) -> None:
        self.binding = False
        was_relating, self.relating, self.relation_face, self.relation_normal = self.relating, "", "", None
        was_relating = was_relating or self.between
        self.between, self.between_hit = "", None
        self.box.between_button.setChecked(False)
        picker, self.armed = self.armed, None
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self._filter)
        self.box.cancel_button.hide()
        self.box.relation_button.setChecked(False)
        for row in self.box.card.rows.values():
            row.bind_button.setChecked(False)
        if was_relating:
            self._show_hover(None)
        if picker is not None:
            try:
                picker.pick_button.setChecked(False)
            except RuntimeError:            # a rebuilt panel
                pass
        if cancelled and (picker is not None or was_relating):
            self._say(tr("Picking cancelled; the face stays as it was."))

    def _picked(self, point: tuple | None, owner: str, role: str) -> bool:
        if point is None:
            self._say(tr("Click a face in the 3D view (Esc cancels)."), False)
            return True
        c = self.controller
        scene = c.scene()
        hit = pick.face_at(scene, point, owner, role)
        if hit is None:
            self._say(tr("No face of a Freeniture part there: click a face of a cabinet, a wall or a bound part."), False)
            return True
        picker = self.armed
        title = picker.title.text()
        binding = self.binding
        self.disarm()
        if binding:
            self.bind_to(hit)
            return True
        picker.set_face(hit.ref)
        self._say(tr("{slot}: {face}", slot=title, face=scene.label(hit.ref)))
        self._hook("bound_select", ())
        return True


__all__ = ["BoundClicks", "ClickBox"]
