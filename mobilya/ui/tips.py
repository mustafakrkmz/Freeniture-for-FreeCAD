"""Illustrated tooltips (stage G): a small drawing, one plain sentence and the expert's detail.

For the fields a beginner stumbles on (door gap, front fit, plinth, grooved back, shelf pin row, cam lock, pilot hole,
edge band, grain, worktop overhang, hinge cup, runners, handle holes, framed doors, worktop cut-out) the usual text
tooltip is replaced by a popup with a drawing of ``mobilya.ui.tip_drawings`` in the tooltip's own colours (light and
dark themes), a plain sentence and — unless the simple interface is on — the standard or formula behind it, with the
numbers taken from the domain. Tips are attached through a registry (``FIELD_TIPS``) to the widgets the forms already
map to their help keys, so no form line changes; ``Ctrl+F1`` shows the tip of the field with the keyboard focus.
"""
from dataclasses import dataclass, field
from typing import Any, Callable

from mobilya import i18n
from mobilya.domain import cabinet as C
from mobilya.domain import drilling as D
from mobilya.i18n import tr
from mobilya.ui import tip_drawings
from mobilya.ui.qt import (
    QApplication, QEvent, QFrame, QLabel, QObject, QPainter, QPoint, QRectF, Qt, QTimer, QToolTip,
    QVBoxLayout, QWidget,
)

PROPERTY = "mobilyaTip"
HIDE_AFTER_MS = 20000


@dataclass(frozen=True)
class Tip:
    key: str
    drawing: str
    plain: str                      # one plain sentence (English source)
    expert: str                     # the standard or formula, with {placeholders} filled from the domain
    values: Callable[[], dict[str, Any]] = field(default=lambda: {})

    def plain_text(self) -> str:
        return tr(self.plain)

    def expert_text(self) -> str:
        values = {key: (f"{value:g}" if isinstance(value, float) else value) for key, value in self.values().items()}
        return tr(self.expert, **values) if values else tr(self.expert)


def _gap() -> dict[str, Any]:
    gap = float(C.Cabinet().front_gap)
    return {"gap": gap, "half": gap / 2}


def _overlay() -> dict[str, Any]:
    cabinet = C.Cabinet()
    t, gap = float(cabinet.panel_thickness), float(cabinet.front_gap)
    return {"t": t, "gap": gap, "full": t - gap / 2, "half": t / 2 - gap / 2}


def _plinth() -> dict[str, Any]:
    from mobilya.domain.legs import MODELS
    legs, feet = MODELS["adjustable"].heights, MODELS["leveller"].heights
    return {"setback": float(C.Cabinet().plinth_setback), "legs_low": legs[0], "legs_high": legs[1],
            "feet_low": feet[0], "feet_high": feet[1]}


TIPS: dict[str, Tip] = {tip.key: tip for tip in (
    Tip("front_gap", "front_gap", "The gap around and between the doors, so they open without rubbing.",
        "Default {gap} mm (2–3 mm usual). Full overlay: each door stops {half} mm short of the carcass's outer face; "
        "between two doors the whole gap.", _gap),
    Tip("overlay", "overlay", "How the doors sit on the carcass: over the side edges, over half of them, or inside.",
        "Side edge covered: full t − gap/2 = {full} mm, half t/2 − gap/2 = {half} mm; inset doors sit {gap} mm inside "
        "the opening (t = {t} mm). Hinge arms: straight, half crank, inset crank.", _overlay),
    Tip("plinth", "plinth", "Height from the floor to the underside of the cabinet bottom.",
        "Kitchens: usually 100 mm. The plinth board stands {setback} mm behind the carcass front; adjustable legs "
        "{legs_low}–{legs_high} mm, levelling feet {feet_low}–{feet_high} mm.", _plinth),
    Tip("plinth_setback", "plinth", "How far the plinth stands back from the front, so your toes fit under the doors.",
        "Default {setback} mm; the sides reach the floor and the plinth board is screwed between them.", _plinth),
    Tip("back_groove", "back_groove", "The back board sits in a groove cut into the sides, top and bottom.",
        "Groove {depth} mm deep; the back's rear face {setback} mm in from the rear edge; the groove {play} mm wider "
        "than the back. Backs thicker than {max} mm are screwed on.",
        lambda: {"depth": C.BACK_GROOVE_DEPTH, "setback": C.BACK_GROOVE_SETBACK, "play": C.BACK_GROOVE_WIDTH_PLAY,
                 "max": C.MAX_GROOVED_BACK}),
    Tip("shelf_pins", "shelf_pins", "Shelves rest on pins in a row of holes 32 mm apart, so they can be moved later.",
        "System 32: Ø{pin} × {depth} mm holes, {line} mm from the front and back edges, {pitch} mm apart; the hole "
        "centre is {drop} mm under the shelf.",
        lambda: {"pin": D.SHELF_PIN, "depth": D.SHELF_PIN_DEPTH, "line": D.SYSTEM_LINE, "pitch": D.SYSTEM_PITCH,
                 "drop": D.SHELF_PIN_DROP}),
    Tip("cam_lock", "cam_lock", "Minifix: a round cam in one board pulls a bolt in the other; the joint comes apart "
                                "again.",
        "Cam housing Ø{housing} mm, its centre {a} mm from the joining face; bolt hole Ø{bolt} × {bolt_depth} mm; edge "
        "hole Ø{edge} mm; a Ø{dowel} mm dowel beside each; the first and last {end} mm from the ends.",
        lambda: {"housing": D.MINIFIX_HOUSING, "a": D.MINIFIX_A, "bolt": D.MINIFIX_BOLT[0],
                 "bolt_depth": D.MINIFIX_BOLT[1], "edge": D.MINIFIX_EDGE_HOLE, "dowel": D.DOWEL,
                 "end": D.JOINT_END_OFFSET}),
    Tip("pilot", "pilot", "Pilot hole (kılavuz delik): a thin hole drilled first, so the screw goes in straight and "
                          "the edge does not split.",
        "Confirmat: Ø{through} mm through the side with a Ø{head} mm countersink, a Ø{pilot} mm pilot into the edge "
        "for a {length} mm screw. Small screws get Ø{small} mm pilots.",
        lambda: {"through": D.CONFIRMAT_THROUGH, "head": D.CONFIRMAT_HEAD[0], "pilot": D.CONFIRMAT_PILOT,
                 "length": D.CONFIRMAT_LENGTH, "small": D.FACE_PILOT[0]}),
    Tip("edge_band", "edge_band", "Edge band: a thin strip glued on the visible edges of a board.",
        "Carcass {carcass} mm, doors and fronts {front} mm. Cut size = finished size − the band on each banded edge; "
        "0, 1 or 2 long (L) and short (W) edges.",
        lambda: {"carcass": C.CARCASS_BAND_THICKNESS, "front": C.FRONT_BAND_THICKNESS}),
    Tip("grain", "grain", "The direction of the wood pattern on the board.",
        "Along: the pattern runs with the part's length and the sheet plan never turns the part. No grain (plain "
        "colours): the part may be turned to save board."),
    Tip("worktop_overhang", "worktop_overhang", "How far the worktop reaches beyond the door fronts.",
        "Usually {overhang} mm (at most {max} mm); a laminate worktop is usually 38 mm thick.",
        lambda: {"overhang": float(C.Cabinet().worktop_overhang), "max": C.MAX_WORKTOP_OVERHANG}),
    Tip("hinge", "hinge", "Concealed hinge: a round cup drilled into the door and a plate screwed to the side.",
        "Cup Ø{cup} × {depth} mm, its centre {edge} mm from the door edge (K = {k} mm at 110°), {end} mm from the door "
        "ends; plate screws {spread} mm apart.",
        lambda: {"cup": D.HINGE_CUP, "depth": D.HINGE_CUP_DEPTH, "edge": D.HINGE_EDGE,
                 "k": D.HINGE_CUP_DISTANCE[110], "end": D.HINGE_END, "spread": D.HINGE_PLATE_SPREAD}),
    Tip("slide", "slide", "Drawer runners: their length must fit the inside depth of the cabinet.",
        "Ball-bearing runners: box width = opening − 2 × {clear} mm; the runner at least 10 mm shorter than the inside "
        "depth; lengths {low}–{high} mm in 50 mm steps.",
        lambda: {"clear": C.DRAWER_SLIDE_CLEARANCE, "low": C.STANDARD_SLIDE_LENGTHS[0],
                 "high": C.STANDARD_SLIDE_LENGTHS[-1]}),
    Tip("handle_spacing", "handle_spacing", "The distance between the two screws of a bar handle; it is printed on "
                                            "the pack.",
        "Holes Ø{hole} mm; on doors {edge} mm from the opening edge; usual spacings {spacings} mm.",
        lambda: {"hole": D.HANDLE_HOLE, "edge": D.HANDLE_EDGE,
                 "spacings": ", ".join(i18n.number(s) for s in D.HANDLE_SPACINGS)}),
    Tip("frame", "frame", "A framed (shaker) door: two stiles and two rails around a thin centre panel.",
        "Stiles and rails at least 43 mm wide (room for the Ø35 hinge cup); the panel groove {groove} mm deep; the "
        "panel stops {clear} mm short of the groove bottom.",
        lambda: {"groove": C.FRAME_GROOVE, "clear": C.FRAME_PANEL_CLEARANCE}),
    Tip("cutout", "cutout", "The hole in the worktop for the sink or the hob.",
        "At least {edge} mm of worktop in front and behind; never a worktop joint next to a cut-out; check the size "
        "against the appliance's template.", lambda: {"edge": C.MIN_CUTOUT_EDGE}),
    # Stage BP2: bound parts by clicking.
    Tip("bound_space", "bound_space", "Click into the space where the board goes: Freeniture finds the faces around it.",
        "In the frame of the cabinet or wall clicked: in each of the six directions the nearest face looking into the "
        "space; where none does (an open front), the plane of the nearest edge (the sides' front edges). Doors and "
        "drawer fronts are looked through. Nothing is made before '＋ … here'."),
    Tip("bound_align", "bound_align", "Where the board lies on its placing face: beyond it, centred on it or before "
                                      "it.",
        "The placing plane is the face moved by the gap. Beyond: on the side the face looks to (a shelf on a cleat: "
        "gap = the cleat's height). Centred: half on each side. Before: between the face and the plane."),
)}

# Help keys of the cabinet form (and of "This part") → tip. "connector:<value>" is one button of a choice.
FIELD_TIPS = {
    "front_gap": "front_gap", "door_overlay": "overlay", "plinth": "plinth", "plinth_height": "plinth",
    "base_type": "plinth", "base_kind": "plinth", "plinth_setback": "plinth_setback", "back_type": "back_groove",
    "shelf_pin_steps": "shelf_pins", "shelf_pin_line": "shelf_pins", "shelf_support": "shelf_pins", "connector:minifix": "cam_lock",
    "connector:confirmat": "pilot", "hinge_angle": "hinge", "hinge_system": "hinge", "drawer_slide_length": "slide",
    "slide_auto": "slide", "runner_system": "slide", "handle_spacing": "handle_spacing", "frame_width": "frame",
    "frame_panel_thickness": "frame", "worktop_overhang": "worktop_overhang", "worktop_thickness": "worktop_overhang",
    "cutout": "cutout", "cutout_size": "cutout", "cutout_width": "cutout", "cutout_depth": "cutout",
    "cutout_shape": "cutout",       # November 2026
}
PART_TIPS = {"band_long": "edge_band", "band_short": "edge_band", "bands": "edge_band", "grain": "grain",
             "height": "shelf_pins", "support": "shelf_pins"}
# The fields stage G was asked for: every one must carry its tip (tests).
REQUIRED = ("front_gap", "door_overlay", "plinth_height", "plinth_setback", "back_type", "shelf_pin_steps",
            "connector:minifix", "connector:confirmat", "worktop_overhang", "bands", "grain")   # bands: the window


def tip_keys() -> set[str]:
    """English texts of every tip (for the translation catalogue)."""
    return {text for tip in TIPS.values() for text in (tip.plain, tip.expert)}


def _freecad_simple() -> bool:
    import sys
    if "FreeCAD" not in sys.modules:
        return False
    try:
        from mobilya.ui import workbench
        return workbench.simple_mode_enabled()
    except Exception:  # noqa: BLE001 - outside the workbench: show everything
        return False


simple_mode: Callable[[], bool] = _freecad_simple     # the workbench's "Simple interface" (tests replace it)


# ------------------------------------------------------------------------------------------------ the popup
class Drawing(QWidget):
    """One drawing of ``tip_drawings`` in the colours of the widget's palette."""

    def __init__(self, name: str = "", width: int = 240, height: int = 140, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.name = name
        self.setFixedSize(width, height)

    def set_name(self, name: str) -> None:
        self.name = name
        self.update()

    def paintEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        painter = QPainter(self)
        tip_drawings.paint(self.name, painter, QRectF(self.rect()), self.palette())
        painter.end()


def light_palette():
    """Paper and ink of the tip window: light in every theme."""
    from .qt import QColor, QPalette
    palette = QPalette(QToolTip.palette())
    paper, ink = QColor("#fffdf7"), QColor("#263445")
    for role in (QPalette.ColorRole.Window, QPalette.ColorRole.Base, QPalette.ColorRole.ToolTipBase):
        palette.setColor(role, paper)
    for role in (QPalette.ColorRole.WindowText, QPalette.ColorRole.Text, QPalette.ColorRole.ToolTipText):
        palette.setColor(role, ink)
    return palette


class TipPopup(QFrame):
    """The tooltip window: drawing, plain sentence, expert detail (not in simple mode)."""

    def __init__(self) -> None:
        super().__init__(None, Qt.WindowType.ToolTip)
        self.setObjectName("mobilyaTip")
        # November 2026: always light paper and dark ink, whatever FreeCAD's theme gives its tooltips (the drawings'
        # black lines vanished on a dark tooltip).
        self.setPalette(light_palette())
        self.setStyleSheet("QFrame#mobilyaTip { background: #fffdf7; border: 1px solid #d8cfae; } "
                           "QFrame#mobilyaTip QLabel { color: #263445; background: transparent; }")
        self.setAutoFillBackground(True)
        self.setFrameShape(QFrame.Shape.Box)
        self.setLineWidth(1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(6)
        self.drawing = Drawing()
        self.drawing.setPalette(light_palette())
        layout.addWidget(self.drawing, 0, Qt.AlignmentFlag.AlignHCenter)
        self.plain = QLabel("")
        self.plain.setWordWrap(True)
        self.plain.setStyleSheet("font-weight: 600;")
        layout.addWidget(self.plain)
        self.expert = QLabel("")
        self.expert.setWordWrap(True)
        layout.addWidget(self.expert)
        for label in (self.plain, self.expert):
            label.setFixedWidth(280)
        self.tip: Tip | None = None
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.hide)

    def show_tip(self, tip: Tip, position: QPoint) -> None:
        self.tip = tip
        self.drawing.set_name(tip.drawing)
        self.plain.setText(tip.plain_text())
        self.expert.setText(tip.expert_text())
        self.expert.setVisible(not simple_mode())
        self.adjustSize()
        screen = QApplication.screenAt(position) if hasattr(QApplication, "screenAt") else None
        area = (screen or QApplication.primaryScreen()).availableGeometry()
        x = min(max(position.x() + 14, area.left()), area.right() - self.width())
        y = position.y() + 20
        if y + self.height() > area.bottom():
            y = position.y() - self.height() - 10
        self.move(QPoint(x, max(y, area.top())))
        self.show()
        self.raise_()
        self.timer.start(HIDE_AFTER_MS)


class TipFilter(QObject):
    """Shows the popup instead of the text tooltip on every widget that carries a tip."""

    def __init__(self) -> None:
        super().__init__(QApplication.instance())
        self.popup: TipPopup | None = None

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802 - Qt API
        kind = event.type()
        if kind == QEvent.Type.ToolTip:
            tip = TIPS.get(str(watched.property(PROPERTY) or ""))
            if tip is not None:
                self.show(tip, event.globalPos())
                return True
        elif kind in (QEvent.Type.Leave, QEvent.Type.MouseButtonPress, QEvent.Type.Hide, QEvent.Type.FocusOut,
                      QEvent.Type.KeyPress) and self.popup is not None and self.popup.isVisible():
            self.popup.hide()
        return False

    def show(self, tip: Tip, position: QPoint) -> TipPopup:
        if self.popup is None:
            self.popup = TipPopup()
        self.popup.show_tip(tip, position)
        return self.popup

    def hide(self) -> None:
        if self.popup is not None:
            self.popup.hide()


_filter: list[TipFilter] = []


def tip_filter() -> TipFilter:
    if not _filter:
        _filter.append(TipFilter())
    return _filter[0]


def attach(widget: QWidget, key: str) -> None:
    """Give ``widget`` the illustrated tip ``key`` (the plain sentence also becomes its accessible description)."""
    tip = TIPS[key]
    widget.setProperty(PROPERTY, key)
    widget.installEventFilter(tip_filter())
    widget.setAccessibleDescription(tip.plain_text())


def tip_of(widget: QWidget | None) -> Tip | None:
    """The tip of a widget or of the field it belongs to (the box inside a −/+ field, a button of a choice)."""
    while widget is not None:
        key = widget.property(PROPERTY)
        if key:
            return TIPS.get(str(key))
        widget = widget.parentWidget()
    return None


def show_for(widget: QWidget | None) -> bool:
    """Ctrl+F1: the tip of the focused field, shown under it."""
    tip = tip_of(widget)
    if tip is None or widget is None:
        return False
    tip_filter().show(tip, widget.mapToGlobal(QPoint(0, widget.height())))
    return True


def attach_form(form: Any) -> int:
    """Every widget of a form whose help key has a tip (``form._help_of``: widget → help key); returns the count."""
    count = 0
    for widget, key in list(getattr(form, "_help_of", {}).items()):
        if key == "connector":
            continue
        name = FIELD_TIPS.get(key)
        if name is not None:
            attach(widget, name)
            count += 1
    choice = getattr(form, "choices", {}).get("connector")
    if choice is not None:
        for value, button in zip(choice._data, choice.buttons()):
            name = FIELD_TIPS.get(f"connector:{value}")
            if name is not None:
                attach(button, name)
                count += 1
    return count


def attach_part_page(page: Any) -> int:
    """The settings of "This part" that have a tip (its page is rebuilt on every change)."""
    count = 0
    for name, widget in {**getattr(page, "controls", {}), **getattr(page, "buttons", {})}.items():
        key = name.split(":")[1] if ":" in name else name
        tip = PART_TIPS.get(key)
        if tip is not None and isinstance(widget, QWidget):
            attach(widget, tip)
            count += 1
    return count


def install(app: Any) -> None:
    """Tips on the cabinet form and on "This part" of a Freeniture panel."""
    attach_form(app.form)
    page = getattr(app, "part_page", None)
    if page is not None and hasattr(page, "built"):
        page.built.connect(lambda: attach_part_page(page))
        attach_part_page(page)

