"""A click into a space of a cabinet on the bound part page puts the cabinet's own parts there (November 2026).

The owner's decision for the bound part revision (stage 1): inside a cabinet the cabinet's own interior does the work.
A shelf, an upright, a drawer or a door put into the clicked space is a part of the cabinet (its cut list, holes,
labels, "This part", ▲▼), made exactly as the "Shelves and uprights…" window makes it (``services.interior_editor``).
Bound parts keep what a cabinet cannot do: niches, between walls or cabinets, slopes, angled boards, joints of their
own. Inside a cabinet one choice above the card still gives a bound part ("Bound part"); it is remembered for the
next click.

``SpaceCard`` holds the card's widgets; ``InsideFlow`` does its work and belongs to ``ui.bound_click.BoundClicks``.
One change is one Undo step (``units_change``). The cabinet form itself does not change.
"""
from dataclasses import asdict
import math
from typing import Any

from mobilya.domain import interior_tree as tree
from mobilya.domain.cabinet import Cabinet
from mobilya.i18n import tr
from mobilya.services import interior_editor as editor
from mobilya.ui.choice_icons import tiles
from mobilya.ui.fields import Segmented, ask, hint_label
from mobilya.ui.qt import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

INTO = (("cabinet", "Part of the cabinet"), ("bound", "Bound part"))
INTO_TIPS = {"cabinet": "The new part becomes a part of the cabinet, as with 'Shelves and uprights…': it follows the "
                        "cabinet and works in its cut list, holes, labels and 'This part'.",
             "bound": "A bound part: a board between the faces you choose, with its own placing and joints (for what "
                      "the cabinet cannot do itself)."}
KINDS = ("shelf", "upright", "drawer", "door")
KIND_TIPS = {"shelf": "Shelves lying in this space, equal gaps between them.",
             "upright": "Uprights standing in this space, equal widths between them.",
             "drawer": "A drawer filling this space.",
             "door": "A door closing this space."}
MAX_PIECES = 5
TITLE = "Put into a space"          # the Undo step (cad.cabinets.TRANSACTIONS)
STYLE = "QFrame#spaceCard { border: none; }"


def cabinet_at(project: dict | None, space: Any) -> tuple[dict, Cabinet, float, float] | None:
    """(cabinet model, its spec, x, z in the cabinet's own mm) of the point a space was clicked at, when that space's
    host is a cabinet."""
    if space is None:
        return None
    model = next((m for m in (project or {}).get("cabinets", []) if m.get("name") == space.host), None)
    if model is None:
        return None
    try:
        spec = Cabinet.of(model["parameters"])
    except (TypeError, ValueError, KeyError):
        return None
    placement = model.get("placement", {})
    angle = math.radians(-float(placement.get("rotation", 0.0)))
    dx = space.point[0] - float(placement.get("x", 0.0))
    dy = space.point[1] - float(placement.get("y", 0.0))
    x = dx * math.cos(angle) - dy * math.sin(angle)
    z = space.point[2] - float(placement.get("z", 0.0))
    return model, spec, x, z


def leaf_at(spec: Cabinet, x: float, z: float, slack: float = 0.5) -> editor.Space | None:
    """The space of the cabinet that is not split further and holds (x, z) (its clear box, a little slack for a click
    on a board's face)."""
    try:
        found = editor.spaces(spec)
    except (ValueError, KeyError):
        return None
    for space in found:
        x0, x1, z0, z1 = space.box
        if x0 - slack <= x <= x1 + slack and z0 - slack <= z <= z1 + slack:
            return space
    return None


class SpaceCard(QFrame):
    """What goes into the clicked space of a cabinet: the kind, how many and one button."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("spaceCard")
        self.setStyleSheet(STYLE)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)
        self.into = Segmented()
        for key, text in INTO:
            self.into.addItem(tr(text), key)
        for button, (key, _) in zip(self.into.buttons(), INTO):
            button.setToolTip(tr(INTO_TIPS[key]))
        layout.addWidget(self.into)
        self.body = QWidget()
        body = QVBoxLayout(self.body)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(5)
        self.title = QLabel(tr("What goes into this space?"))
        self.title.setStyleSheet("font-weight: 650; border: none;")
        body.addWidget(self.title)
        self.where = QLabel("")
        self.where.setWordWrap(True)
        self.where.setStyleSheet("border: none;")
        body.addWidget(self.where)
        self.kind = tiles("space_fill", tuple((key, tr(KIND_TIPS[key])) for key in KINDS), 4, compact=True)
        body.addWidget(self.kind)
        row = QHBoxLayout()
        self.count_label = QLabel(tr("How many?"))
        self.count_label.setStyleSheet("border: none;")
        row.addWidget(self.count_label)
        self.count = Segmented()
        for number in range(1, MAX_PIECES + 1):
            self.count.addItem(str(number), number)
        for button, number in zip(self.count.buttons(), range(1, MAX_PIECES + 1)):
            button.setAccessibleName(f"{tr('How many?')} {number}")
        self.count.setAccessibleName(tr("How many?"))
        row.addWidget(self.count, 1)
        body.addLayout(row)
        self.front_slot = QVBoxLayout()         # the drawer's front inside the opening or over the edges (the box's)
        self.front_slot.setContentsMargins(0, 0, 0, 0)
        body.addLayout(self.front_slot)
        self.info = hint_label("")
        body.addWidget(self.info)
        self.button = QPushButton(tr("＋ Put in a shelf"))
        self.button.setObjectName("primary")
        self.button.setMinimumHeight(46)
        body.addWidget(self.button)
        self.note = hint_label(tr("It becomes a part of the cabinet: its cut list, holes, labels and 'This part' work "
                                  "at once. One Undo step."))
        body.addWidget(self.note)
        layout.addWidget(self.body)


class InsideFlow:
    """The card's work for ``BoundClicks``: which space of which cabinet was clicked and what the button puts there."""

    def __init__(self, clicks: Any) -> None:
        self.clicks = clicks
        self.app = clicks.app
        self.into = "cabinet"               # remembered for the next click (the user's choice of the two)
        self.card = SpaceCard()
        card = self.card
        card.into.currentIndexChanged.connect(lambda *_: self.set_into(card.into.currentData()))
        card.kind.currentIndexChanged.connect(lambda *_: self.clicks._sync())
        card.count.currentIndexChanged.connect(lambda *_: self.clicks._sync())
        card.button.clicked.connect(self.put)
        card.front_slot.addWidget(clicks.box.gap_front)     # a new drawer's front: chosen on the card
        self.ask = lambda text: ask(self.card, tr("Shelves and uprights"), text)     # tests answer it themselves

    # ------------------------------------------------------------------ state
    def target(self, space: Any = None) -> tuple[dict, Cabinet, editor.Space] | None:
        """(cabinet model, its spec, the clicked space) when the clicked space (or ``space``, one under the mouse) is
        inside a cabinet."""
        found = cabinet_at(self.app.project, space if space is not None else self.clicks.space)
        if found is None:
            return None
        model, spec, x, z = found
        leaf = leaf_at(spec, x, z)
        return (model, spec, leaf) if leaf is not None else None

    def active(self) -> bool:
        """The card does the work (not the bound part form): a space of a cabinet, "Part of the cabinet" chosen."""
        return self.into == "cabinet" and self.clicks._mode() == "proposal" and self.target() is not None

    def set_into(self, into: str) -> None:
        if into not in dict(INTO) or into == self.into:
            return
        self.into = into
        self.clicks._sync()
        self.clicks.draw()

    def kind(self) -> str:
        return self.card.kind.currentData() or "shelf"

    def pieces(self) -> int:
        return int(self.card.count.currentData() or 1) if self.kind() in ("shelf", "upright") else 1

    def reset(self) -> None:
        """A new job starts from one piece again."""
        self.card.count.blockSignals(True)
        self.card.count.setCurrentIndex(0)
        self.card.count.blockSignals(False)

    # ------------------------------------------------------------------ the card follows the click
    def sync(self, mode: str) -> None:
        """Called at the end of ``BoundClicks._sync``: the card shown for a space of a cabinet; while it does the work
        the bound part form, its buttons and its help step back."""
        c, box, card = self.clicks.controller, self.clicks.box, self.card
        target = self.target() if mode == "proposal" else None
        card.setVisible(target is not None)
        active = target is not None and self.into == "cabinet"
        card.into.blockSignals(True)
        card.into.setCurrentIndex(max(0, card.into.findData(self.into)))
        card.into.blockSignals(False)
        card.body.setVisible(active)
        if not active:
            return                          # the page shows the rest by "Advanced" (BoundController.fold)
        for widget in (c.form_rest, c.preview, c.help_box, c.create_button, c.update_button, c.joints.line,
                       c.advanced):
            widget.setVisible(False)
        for widget in (box.face_button, box.between_button, box.hover_line, box.title, box.hint, box.faces,
                       box.dot_note, box.kind_row, box.back_type, box.placing, box.align, box.count_label, box.count,
                       box.gap_label, box.gap, box.thickness_label, box.thickness, box.create_button, box.fit_button,
                       box.card, box.note, box.where, box.pieces_row, *box.fill_buttons.values()):
            widget.setVisible(False)
        box.step_hint.setText(tr("Choose what goes into this space of the cabinet. Another click shows another space."))
        model, spec, leaf = target
        kind, count = self.kind(), self.pieces()
        card.where.setText(self.where(model, spec, leaf))
        counted = kind in ("shelf", "upright")
        card.count_label.setVisible(counted)
        card.count.setVisible(counted)
        box.gap_front.setVisible(kind == "drawer" and self._front_wanted(spec, leaf))
        text, enabled, info = self._offer(spec, leaf, kind, count)
        card.info.setText(info)
        card.info.setVisible(bool(info))
        card.button.setText(text)
        card.button.setEnabled(enabled and self.app.cad is not None and not self.app._busy)

    @staticmethod
    def where(model: dict, spec: Cabinet, leaf: editor.Space) -> str:
        """"Cabinet 1 · bay 1, gap 2: 764 × 216 mm"."""
        return tr("{cabinet} · {space}: {width} × {height} mm", cabinet=model.get("label") or model.get("name", ""),
                  space=tree.label(leaf.name), width=f"{leaf.width:.0f}", height=f"{leaf.height:.0f}")

    def _front_wanted(self, spec: Cabinet, leaf: editor.Space) -> bool:
        """A new drawer in a whole gap of a bay without doors: its front inside the opening or over the edges."""
        if not leaf.grid:
            return False
        bay, gap, _ = tree.space_parts(leaf.name)
        return (bay, gap) not in spec.gap_drawer_slots() and bay not in spec.door_bays()

    def _offer(self, spec: Cabinet, leaf: editor.Space, kind: str, count: int) -> tuple[str, bool, str]:
        """(button text, whether it can be pressed, a line under the choices) for the kind and the count."""
        thickness = float(spec.panel_thickness)
        if kind == "shelf":
            share = (leaf.height - count * thickness) / (count + 1)
            text = tr("＋ Put in a shelf") if count == 1 else tr("＋ Put in {count} shelves", count=count)
            if share < 1:
                return text, False, tr("The space is too low for so many shelves.")
            return text, True, tr("Equal gaps: {size} mm", size=f"{share:.0f}")
        if kind == "upright":
            share = (leaf.width - count * thickness) / (count + 1)
            text = tr("＋ Put in an upright") if count == 1 else tr("＋ Put in {count} uprights", count=count)
            if share < 1:
                return text, False, tr("The space is too narrow for so many uprights.")
            return text, True, tr("Equal widths: {size} mm. It stands in this space only; for one the cabinet's "
                                  "whole height give the cabinet one more bay in its form.", size=f"{share:.0f}")
        offer = editor.offer(spec, [leaf.name])
        if kind == "drawer":
            if offer.can("drawer"):
                return tr("＋ Put in a drawer"), True, ""
            return tr("− Take the drawer out"), True, ""
        if offer.can("door"):
            return tr("＋ Put a door on it"), True, ""
        if offer.can("remove"):
            return tr("− Take the door off"), True, ""
        return tr("＋ Put a door on it"), False, offer.why.get("door", "")

    # ------------------------------------------------------------------ the button
    def put(self) -> bool:
        """The chosen parts into the clicked space: the cabinet changes, one Undo step; the click flow starts again."""
        target = self.target()
        if target is None or self.app._busy:
            return False
        model, spec, leaf = target
        kind, count = self.kind(), self.pieces()
        where = tree.label(leaf.name)
        if kind == "drawer" and leaf.grid:
            # A whole gap: the gap drawer of the bound part page (it keeps the front chosen on the card).
            if not self.clicks.fill_gap("drawer"):
                return False
            return self._done(self.clicks.box.status.text())
        offer = editor.offer(spec, [leaf.name]) if kind in ("drawer", "door") else None
        if kind == "shelf":
            def step(confirm: bool) -> editor.Change:
                return editor.split(spec, [leaf.name], "z", count + 1, confirm)
            said = tr("Shelves put into {space}: {count}.", space=where, count=count)
        elif kind == "upright":
            def step(confirm: bool) -> editor.Change:
                return editor.split(spec, [leaf.name], "x", count + 1, confirm)
            said = tr("Uprights put into {space}: {count}.", space=where, count=count)
        elif kind == "drawer":
            adding = offer.can("drawer")

            def step(confirm: bool) -> editor.Change:
                return (editor.add_drawer if adding else editor.remove_drawer)(spec, [leaf.name])
            said = tr("Drawer put into {space}.", space=where) if adding else \
                tr("Drawer taken out of {space}.", space=where)
        else:
            adding = offer.can("door")

            def step(confirm: bool) -> editor.Change:
                return (editor.add_door if adding else editor.remove_door)(spec, [leaf.name])
            said = tr("Door put on {space}.", space=where) if adding else tr("Door taken off {space}.", space=where)
        change = step(False)
        if change.question:
            if not self.ask(change.question):
                return False
            change = step(True)
        if change.cabinet is None:
            self.clicks._say(change.message, False)
            self.clicks._sync()
            return False
        shown = self.app.tabs.currentWidget()             # the outputs stay on the tab the user is looking at
        ok = self.app._dispatch("units_change", {"document": self.app.document, "title": TITLE,
                                                 "units": [{"name": model["name"], "spec": asdict(change.cabinet)}]})
        if self.app.tabs.currentWidget() is not shown:
            self.app.tabs.setCurrentWidget(shown)
        if not ok:
            self.clicks._sync()
            return False
        return self._done(said + ("\n" + change.message if change.message else ""))

    def _done(self, message: str) -> bool:
        self.clicks.reset()
        self.reset()
        self.clicks._say(message + " " + tr("Edit ▸ Undo takes it back."))
        return True


__all__ = ["INTO", "InsideFlow", "KINDS", "SpaceCard", "cabinet_at", "leaf_at"]
