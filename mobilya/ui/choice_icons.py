"""Small pictures for the door and drawer choices (November 2026): a choice read at a glance, a word under it.

``icon(key, value)`` draws the picture of one choice of a setting (the form's and "This part"'s keys: an opening side,
how a front sits on the carcass, a door style, a CNC design, how the drawers share the front, where they are, how
their bottom is held, a handle and where it sits); None for a choice without one. ``short(key, value)`` is the word
under it (the long words stay the tooltip). Drawn with QPainter at twice the size, so they stay sharp.
"""
from typing import Any, Callable

from mobilya.i18n import tr
from mobilya.ui.qt import QColor, QIcon, QPainter, QPen, QPixmap, QPointF, QRectF, Qt

SIZE = (52, 38)
TRIM_PAD = 3            # November 2026: px of empty canvas kept beside the drawing (the rest of the sides is cut)
WOOD = QColor("#e3b57a")
WOOD_EDGE = QColor("#a87a3f")
FRONT = QColor("#dde3ea")
INK = QColor("#263445")
ACCENT = QColor("#205d90")
GLASS = QColor("#bfe0f2")
ORANGE = QColor("#f0a73a")

# The word under each picture (English source, translated when shown).
SHORT = {
    ("door_system", "hinged"): "Hinged", ("door_system", "sliding"): "Sliding",
    ("hinge_side", "left"): "hinge side|Left", ("hinge_side", "right"): "hinge side|Right",
    ("hinge_side", "top"): "hinge side|Top", ("hinge_side", "bottom"): "hinge side|Bottom",
    ("door_overlay", "full"): "Full", ("door_overlay", "half"): "Half", ("door_overlay", "inset"): "Inset",
    ("fit", "overlay"): "Over the edges", ("fit", "inset"): "Inset",
    ("door_style", "slab"): "Flat", ("door_style", "framed"): "Framed",
    ("style", "slab"): "Flat", ("style", "framed"): "Framed", ("style", "glass"): "Glass",
    ("front_design", "none"): "Plain", ("front_design", "shaker"): "Shaker", ("front_design", "grooves"): "Grooves",
    ("front_design", "finger"): "Finger grip",
    ("drawer_mode", "auto"): "Equal", ("drawer_mode", "fixed"): "Fixed height", ("drawer_mode", "each"): "Each its own",
    ("drawer_position", "bottom"): "At the bottom", ("drawer_position", "top"): "On top",
    ("drawer_bottom", "nailed"): "Nailed", ("drawer_bottom", "groove"): "In a groove",
    ("drawer_bottom", "rabbet"): "In a rabbet",
    ("handle_type", "bar"): "handle|Bar", ("handle_type", "knob"): "handle|Knob",
    ("handle_type", "profile"): "handle|Profile", ("handle_type", "push"): "handle|Push",
    ("handle_type", "gola"): "handle|Gola",
    ("handle", "bar"): "handle|Bar", ("handle", "knob"): "handle|Knob", ("handle", "none"): "None",
    ("handle_align", "top"): "handle place|Top", ("handle_align", "centre"): "handle place|Centre",
    ("handle_align", "bottom"): "handle place|Bottom",
    ("handle_align", "auto"): "By the rule",
    ("sliding_carrier", "top"): "Top-hung", ("sliding_carrier", "bottom"): "Bottom-running",
    ("body", "carcass"): "body|Cabinet", ("body", "table"): "body|Table", ("body", "bed"): "body|Bed",
("corner_type", "none"): "corner|Straight", ("corner_type", "l_shape"): "corner|L corner",
("corner_type", "blind"): "corner|Blind",
("corner_side", "left"): "corner side|Left", ("corner_side", "right"): "corner side|Right",
("corner_fitting", "none"): "corner fitting|Shelves", ("corner_fitting", "carousel"): "corner fitting|Carousel",
("corner_fitting", "magic"): "corner fitting|Pull-out",
("back_type", "surface"): "back|Nailed on", ("back_type", "groove"): "back|In a groove",
("back_type", "rabbet"): "back|In a rabbet", ("back_type", "none"): "back|Open, a rail", ("back_type", "bare"): "back|No back",
("back_split", "none"): "split|Whole", ("back_split", "count"): "split|Equal", ("back_split", "every"): "split|Every … mm",
("shelf_pin_line", "shelves"): "pins|Around shelves", ("shelf_pin_line", "full"): "pins|Full height",
("back_split", "bays"): "split|At the partitions", ("back_split", "sizes"): "split|My sizes",
("back_split_axis", "width"): "pieces|Side by side", ("back_split_axis", "height"): "pieces|One above the other",
("base_kind", "none"): "base|On the floor", ("base_kind", "plinth"): "base|Plinth", ("base_kind", "legs"): "base|Legs",
("base_kind", "plinth_legs"): "base|Legs + plinth",
("niche_front", "open"): "niche|Open", ("niche_front", "door"): "niche|Behind a door",
("connector", "minifix"): "joint|Minifix", ("connector", "confirmat"): "joint|Confirmat",
("connector", "dowel"): "joint|Dowel", ("connector", "pocket"): "joint|Pocket screw",
("connector", "angle"): "joint|Angle", ("connector", "cabineo"): "joint|Cabineo", ("connector", "own"): "joint|My own", ("connector", "none"): "joint|None",
("angle_type", "plastic"): "angle|Plastic", ("angle_type", "zamak"): "angle|Zamak",
("runner_mount", "side"): "runner|Side-mounted", ("runner_mount", "under"): "runner|Concealed",
("runner_mount", "box"): "runner|Metal box",
("cabineo_colour", "white"): "colour|White", ("cabineo_colour", "black"): "colour|Black",
("shelf_support", "pins"): "shelf|Pins", ("shelf_support", "rafix"): "shelf|Rafix",
("shelf_support", "hidden"): "shelf|Hidden", ("shelf_support", "fixed"): "shelf|Fixed",
("shelf_support", "none"): "shelf|None",
("gap_kind", "drawer"): "Drawer", ("gap_kind", "rail"): "gap|Rail", ("gap_kind", "basket"): "gap|Basket",
("gap_kind", "trouser"): "Trouser rack",
("drawer_shelves", "fixed"): "between|Fixed board", ("drawer_shelves", "none"): "between|No board",
("door_leaves", 1): "One door", ("door_leaves", 2): "Two doors",
("corner_doors", 0): "corner doors|Open", ("corner_doors", 2): "corner doors|Bi-fold",
("frame_joint", "butt"): "frame|Butt", ("frame_joint", "mitre"): "frame|Mitre",
("sliding_pull", "flush"): "Flush pull", ("sliding_pull", "none"): "pull|Own profile",
("cutout", "none"): "cutout|None", ("cutout", "sink"): "Sink", ("cutout", "hob"): "Hob",
("cutout_shape", "rect"): "cut-out shape|Rectangle", ("cutout_shape", "round"): "cut-out shape|Round",
("cutout_shape", "ellipse"): "cut-out shape|Ellipse",
("run_wall", "this"): "next|This wall", ("run_wall", "other"): "next|Other wall",
("box_height", "none"): "rails|None", ("box_height", "single"): "rails|Single", ("box_height", "double"): "rails|Double",
("box_colour", "white"): "colour|White", ("box_colour", "grey"): "colour|Grey",
("room_shape", "single"): "One wall", ("room_shape", "l"): "L-shaped", ("room_shape", "u"): "U-shaped",
("room_shape", "galley"): "Galley", ("room_shape", "closed"): "Four walls",
("appliance_place", "base"): "place|Base cabinet", ("appliance_place", "tall"): "place|Tall cabinet",
("appliance_place", "wall"): "place|Wall cabinet", ("appliance_place", "slot"): "place|Slot",
("appliance_place", "worktop"): "place|Worktop",
("room_door_hinge", "left"): "hinge side|Left", ("room_door_hinge", "right"): "hinge side|Right",
("room_door_swing", "in"): "swing|In", ("room_door_swing", "out"): "swing|Out",
("plan_mode", "smart"): "plan|Smart", ("plan_mode", "modules"): "plan|Modules",
("free_kind", "island"): "Island", ("free_kind", "peninsula"): "Peninsula",
("free_seating", True): "seating|Stools", ("free_seating", False): "seating|None",
("solid_kind", "table"): "Table", ("solid_kind", "coffee_table"): "Coffee table", ("solid_kind", "bench"): "Bench",
("solid_kind", "chair"): "Chair", ("solid_kind", "trestle"): "solid kind|Trestle",
("leg_shape", "square"): "leg shape|Square", ("leg_shape", "tapered"): "leg shape|Tapered",
("leg_shape", "turned"): "leg shape|Turned",
("stretchers", "none"): "stretcher|None", ("stretchers", "sides"): "stretcher|Ends", ("stretchers", "h"): "stretcher|H",
("stretchers", "box"): "stretcher|Box",
("top_fixing", "figure8"): "fixing|Figure 8", ("top_fixing", "buttons"): "fixing|Buttons",
("back_style", "slats"): "chair back|Slats", ("back_style", "rails"): "chair back|Rails",
("solid_joint", "mortise_tenon"): "solid joint|Mortise", ("solid_joint", "dowel"): "solid joint|Dowels",
("solid_joint", "bridle"): "solid joint|Bridle",
("tenon_style", "blind"): "tenon|Blind", ("tenon_style", "mitred"): "tenon|Mitred",
("stretcher_tenon", "blind"): "tenon|Blind", ("stretcher_tenon", "through"): "tenon|Through",
("stretcher_tenon", "wedged"): "tenon|Wedged", ("stretcher_tenon", "tusk"): "tenon|Keyed",
("board_kind", "shelf"): "Shelf", ("board_kind", "partition"): "Partition", ("board_kind", "divider"): "Divider",
("placing", "spread"): "placing|Spread", ("placing", "face"): "placing|On the face", ("placing", "repeat"): "Repeat",
("plane_align", "above"): "align|Beyond", ("plane_align", "centre"): "align|Centred",
("plane_align", "below"): "align|Before",
("bound_end", "face"): "bound end|To a face", ("bound_end", "size"): "Fixed size",
("grain", "length"): "grain|Along", ("grain", "width"): "grain|Across", ("grain", "none"): "grain|None",
("pack_method", "single"): "pack|One box", ("pack_method", "count"): "pack|So many boxes",
("pack_method", "limits"): "pack|Within limits", ("pack_method", "weight"): "pack|By weight",
("pack_opening", "auto"): "Least board", ("pack_opening", "top"): "On top", ("pack_opening", "end"): "At the end",
("door_shape", "flat"): "shape|Flat", ("door_shape", "arch"): "Arch", ("door_shape", "cathedral"): "Cathedral",
("door_shape_bottom", "flat"): "shape|Flat", ("door_shape_bottom", "arch"): "Arch",
("door_shape_bottom", "cathedral"): "Cathedral",
("door_shape", "inverse"): "Inverse arch", ("door_shape_bottom", "inverse"): "Inverse arch",
("corner_style", "round"): "corner|Round", ("corner_style", "cove"): "corner|Cove",
("corner_style", "chamfer"): "corner|Chamfer", ("corner_style", "step"): "corner|Step",
("edge_profile", ""): "edge|None", ("edge_profile", "chamfer"): "Chamfer", ("edge_profile", "roundover"): "Roundover",
("edge_profile", "cove"): "Cove",
("groove_dir", "v"): "Vertical", ("groove_dir", "h"): "Across",
("motif_fit", "contain"): "Fit", ("motif_fit", "stretch"): "Stretch", ("motif_fit", "fixed"): "Own size",
("motif_dir", "v"): "Above each other", ("motif_dir", "h"): "Side by side",
("finish", "steel"): "finish|Stainless", ("finish", "black_metal"): "finish|Matt black",
("finish", "beech"): "finish|Beech",
("hinge_arm", "full"): "straight arm", ("hinge_arm", "half"): "half crank", ("hinge_arm", "inset"): "inset crank",
}
# Keys that draw like another (the form's and the part page's names of one thing).
SAME = {"bottom": "drawer_bottom", "handle_position": "handle_align", "drawer_handle_position": "handle_align",
        "door_hinge": "hinge_side", "door_fit": "fit", "gap_drawer_front": "fit",
        # "This part"'s names (services/part_editor.py) of the form's choices
        "front": "fit", "joint": "frame_joint", "support": "shelf_support"}
# Choices whose word is their number (an angle): a picture, no word to translate.
NUMBERED = ("hinge_angle", "rotation")


def short(key: str, value: Any) -> str:
    key = SAME.get(key, key)
    text = SHORT.get((key, value))
    return tr(text) if text else ""


def tiles(key: str, items: Any, columns: int, compact: bool = False, look: Any = None) -> Any:
    """November 2026: a choice as tiles (``fields.Segmented``), each a picture of ``key`` with its word under it; the
    long words are each tile's tooltip. ``items``: (value, long words) pairs. ``look``: the value a picture is drawn
    for, when it is not the value itself (a seating overhang in mm drawn as with or without stools)."""
    from mobilya.ui.fields import Segmented
    result = Segmented(tiles=columns, compact=compact)
    for value, text in items:
        shown = look(value) if look else value
        word = short(key, shown) or (f"{shown:g}°" if key in NUMBERED else text)    # an angle: its number
        result.addTile(icon(key, shown), word, value, text)
    return result


def icon(key: str, value: Any) -> QIcon | None:
    key = SAME.get(key, key)
    draw = DRAWINGS.get((key, value))
    if draw is None and key == "hinge_angle" and isinstance(value, (int, float)):
        draw = _hinge_angle(value)              # any hinge's opening angle (a library's hinge may open 120°)
    if draw is None:
        return None
    width, height = SIZE
    pixmap = QPixmap(width * 2, height * 2)
    pixmap.setDevicePixelRatio(2.0)
    pixmap.fill(QColor(0, 0, 0, 0))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    draw(painter)
    painter.end()
    pixmap = _trimmed(pixmap)
    result = QIcon(pixmap)
    result.addPixmap(pixmap, QIcon.Mode.Selected)
    result.addPixmap(pixmap, QIcon.Mode.Active)
    return result


def _trimmed(pixmap: QPixmap) -> QPixmap:
    """November 2026: the picture without the empty canvas on its left and right (``TRIM_PAD`` kept), so a tile is
    no wider than its drawing or its word needs; the drawing itself is neither cut nor scaled, its height stays."""
    from mobilya.ui.qt import QBitmap, QRegion
    box = QRegion(QBitmap.fromImage(pixmap.toImage().createAlphaMask())).boundingRect()
    if box.isEmpty():
        return pixmap
    ratio = pixmap.devicePixelRatio()
    pad = int(round(TRIM_PAD * ratio))
    left, right = max(0, box.left() - pad), min(pixmap.width(), box.right() + 1 + pad)
    if left == 0 and right == pixmap.width():
        return pixmap
    cut = pixmap.copy(left, 0, right - left, pixmap.height())
    cut.setDevicePixelRatio(ratio)
    return cut


def drawn_width(icon: QIcon | None, height: float) -> float:
    """How wide ``icon`` is drawn at ``height`` (its trimmed picture keeps its proportions); 0 without one."""
    sizes = icon.availableSizes() if icon is not None else []
    if not sizes or not sizes[0].height():
        return 0.0
    return sizes[0].width() / sizes[0].height() * height


# ---------------------------------------------------------------------------------------------- pieces
def _pen(colour: QColor, width: float = 1.4, dashed: bool = False) -> QPen:
    pen = QPen(colour, width)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    if dashed:
        pen.setStyle(Qt.PenStyle.DashLine)
    return pen


def _box(p: QPainter, rect: QRectF, fill: QColor, edge: QColor = INK, width: float = 1.4) -> None:
    p.setPen(_pen(edge, width))
    p.setBrush(fill)
    p.drawRect(rect)


def _front(p: QPainter, rect: QRectF = QRectF(14, 3, 24, 32)) -> QRectF:
    _box(p, rect, FRONT)
    return rect


def _bar(p: QPainter, a: tuple, b: tuple, colour: QColor = INK, width: float = 2.4) -> None:
    p.setPen(_pen(colour, width))
    p.drawLine(QPointF(*a), QPointF(*b))


def _dot(p: QPainter, x: float, y: float, radius: float = 2.0, colour: QColor = ACCENT) -> None:
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(colour)
    p.drawEllipse(QPointF(x, y), radius, radius)


def _carcass(p: QPainter, rect: QRectF = QRectF(12, 2, 28, 34)) -> QRectF:
    _box(p, rect, WOOD, WOOD_EDGE, 1.4)
    return rect


# ---------------------------------------------------------------------------------------------- doors
def _hinged(side: str) -> Callable[[QPainter], None]:
    def draw(p: QPainter) -> None:
        r = _front(p)
        if side in ("left", "right"):
            x = r.left() + 3.5 if side == "left" else r.right() - 3.5
            for y in (r.top() + 6, r.bottom() - 6):
                _dot(p, x, y)
            hx = r.right() - 4 if side == "left" else r.left() + 4
            _bar(p, (hx, r.center().y() - 5), (hx, r.center().y() + 5))
            # the way it swings open: the free edge comes out
            p.setPen(_pen(ORANGE, 1.4, True))
            edge = r.right() if side == "left" else r.left()
            out = edge + 9 if side == "left" else edge - 9
            p.drawLine(QPointF(edge, r.top() + 2), QPointF(out, r.top() + 7))
            p.drawLine(QPointF(edge, r.bottom() - 2), QPointF(out, r.bottom() - 7))
        else:
            y = r.top() + 3.5 if side == "top" else r.bottom() - 3.5
            for x in (r.left() + 6, r.right() - 6):
                _dot(p, x, y)
            hy = r.bottom() - 4 if side == "top" else r.top() + 4
            _bar(p, (r.center().x() - 5, hy), (r.center().x() + 5, hy))
            p.setPen(_pen(ORANGE, 1.4, True))
            edge = r.bottom() if side == "top" else r.top()
            out = edge + 6 if side == "top" else edge - 6
            p.drawLine(QPointF(r.left() + 2, edge), QPointF(r.left() - 4, out))
            p.drawLine(QPointF(r.right() - 2, edge), QPointF(r.right() + 4, out))
    return draw


def _sliding(p: QPainter) -> None:
    _box(p, QRectF(8, 4, 22, 26), FRONT)
    _box(p, QRectF(22, 6, 22, 26), QColor("#c9d2dd"))
    p.setPen(_pen(ORANGE, 1.6))
    p.drawLine(QPointF(14, 35), QPointF(38, 35))
    for x, d in ((14, 1), (38, -1)):
        p.drawLine(QPointF(x, 35), QPointF(x + 3 * d, 33))
        p.drawLine(QPointF(x, 35), QPointF(x + 3 * d, 37))


def _carrier(where: str) -> Callable[[QPainter], None]:
    """A sliding door from the front: the track that carries it (thick, with its rollers) and the guide (thin)."""
    def draw(p: QPainter) -> None:
        _box(p, QRectF(8, 2, 36, 34), WOOD, WOOD_EDGE, 1.2)
        top, bottom = QRectF(10, 4, 32, 3 if where == "bottom" else 5), QRectF(10, 31 if where == "bottom" else 32,
                                                                              32, 5 if where == "bottom" else 2)
        _box(p, top, QColor("#9aa6b5"), INK, 0.8)
        _box(p, bottom, QColor("#9aa6b5"), INK, 0.8)
        door = QRectF(13, top.bottom() + (2.5 if where == "top" else 1), 22, 0)
        door.setBottom(bottom.top() - (1 if where == "top" else 2.5))
        _box(p, door, FRONT, INK, 1.0)
        y = top.bottom() + 1.2 if where == "top" else bottom.top() - 1.2
        for x in (door.left() + 4, door.right() - 4):
            _dot(p, x, y, 2.0, ACCENT)
        p.setPen(_pen(ORANGE, 1.4))
        p.drawLine(QPointF(20, door.center().y()), QPointF(30, door.center().y()))
        p.drawLine(QPointF(30, door.center().y()), QPointF(27, door.center().y() - 2.5))
        p.drawLine(QPointF(30, door.center().y()), QPointF(27, door.center().y() + 2.5))
    return draw


def _overlay(kind: str) -> Callable[[QPainter], None]:
    """Seen from above: the two sides of the carcass and the front over (or between) them."""
    def draw(p: QPainter) -> None:
        for x in (10, 38):
            _box(p, QRectF(x, 14, 4, 22), WOOD, WOOD_EDGE, 1.0)
        p.setPen(_pen(WOOD_EDGE, 1.0, True))
        p.drawLine(QPointF(14, 35), QPointF(38, 35))
        if kind in ("full", "overlay"):
            _box(p, QRectF(10, 9, 32, 4), ACCENT, ACCENT, 1.0)
        elif kind == "half":
            _box(p, QRectF(12, 9, 28, 4), ACCENT, ACCENT, 1.0)
        else:
            _box(p, QRectF(14.5, 14, 23, 4), ACCENT, ACCENT, 1.0)
    return draw


def _style(kind: str) -> Callable[[QPainter], None]:
    def draw(p: QPainter) -> None:
        r = _front(p)
        if kind in ("framed", "glass"):
            inner = r.adjusted(5, 5, -5, -5)
            _box(p, inner, GLASS if kind == "glass" else QColor("#eef1f5"), INK, 1.0)
            if kind == "glass":
                p.setPen(_pen(QColor("#ffffff"), 1.4))
                p.drawLine(QPointF(inner.left() + 3, inner.top() + 9), QPointF(inner.left() + 9, inner.top() + 3))
                p.drawLine(QPointF(inner.left() + 3, inner.top() + 15), QPointF(inner.left() + 12, inner.top() + 6))
    return draw


def _design(kind: str) -> Callable[[QPainter], None]:
    def draw(p: QPainter) -> None:
        r = _front(p)
        if kind == "shaker":
            p.setPen(_pen(INK, 1.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r.adjusted(4.5, 4.5, -4.5, -4.5), 2, 2)
        elif kind == "grooves":
            p.setPen(_pen(INK, 1.0))
            for x in (r.left() + 6, r.center().x(), r.right() - 6):
                p.drawLine(QPointF(x, r.top() + 3), QPointF(x, r.bottom() - 3))
        elif kind == "finger":
            p.setPen(_pen(INK, 1.2))
            p.setBrush(QColor("#ffffff"))
            p.drawChord(QRectF(r.center().x() - 7, r.top() - 4, 14, 9), 180 * 16, 180 * 16)
    return draw


# ---------------------------------------------------------------------------------------------- drawers
def _drawers(kind: str) -> Callable[[QPainter], None]:
    def draw(p: QPainter) -> None:
        r = _carcass(p)
        inner = r.adjusted(2, 2, -2, -2)
        heights = {"auto": (1, 1, 1), "each": (0.6, 1.0, 1.4), "fixed": (0.75, 0.75)}[kind]
        total = sum((1, 1, 1)) if kind == "fixed" else sum(heights)
        bottom = inner.bottom()
        for share in reversed(heights):
            h = inner.height() * share / total
            front = QRectF(inner.left(), bottom - h + 0.8, inner.width(), h - 1.6)
            _box(p, front, FRONT, INK, 1.0)
            _bar(p, (front.center().x() - 4, front.top() + 3.2), (front.center().x() + 4, front.top() + 3.2),
                 INK, 1.6)
            bottom -= h
        if kind == "fixed":                       # the height given: a measure beside the fronts
            p.setPen(_pen(ORANGE, 1.2))
            x = r.right() + 4
            p.drawLine(QPointF(x, inner.bottom()), QPointF(x, inner.bottom() - inner.height() * 0.25 + 0.8))
    return draw


def _drawer_place(where: str) -> Callable[[QPainter], None]:
    def draw(p: QPainter) -> None:
        r = _carcass(p)
        inner = r.adjusted(2, 2, -2, -2)
        h = inner.height() * 0.32
        drawer = QRectF(inner.left(), inner.top(), inner.width(), h) if where == "top" else \
            QRectF(inner.left(), inner.bottom() - h, inner.width(), h)
        door = QRectF(inner.left(), drawer.bottom() + 1, inner.width(), inner.height() - h - 1) if where == "top" \
            else QRectF(inner.left(), inner.top(), inner.width(), inner.height() - h - 1)
        _box(p, drawer, ACCENT, INK, 1.0)
        _bar(p, (drawer.center().x() - 4, drawer.center().y()), (drawer.center().x() + 4, drawer.center().y()),
             QColor("#ffffff"), 1.6)
        _box(p, door, FRONT, INK, 1.0)
        _bar(p, (door.right() - 3, door.center().y() - 3), (door.right() - 3, door.center().y() + 3), INK, 1.6)
    return draw


def _bottom(kind: str) -> Callable[[QPainter], None]:
    """A cut through the drawer's side wall and its bottom."""
    def draw(p: QPainter) -> None:
        wall = QRectF(12, 4, 6, 30)
        if kind == "nailed":
            _box(p, wall, WOOD, WOOD_EDGE, 1.0)
            _box(p, QRectF(12, 34, 30, 3), ACCENT, ACCENT, 1.0)
            p.setPen(_pen(INK, 1.0))
            p.drawLine(QPointF(15, 31), QPointF(15, 37))
        elif kind == "groove":
            _box(p, wall, WOOD, WOOD_EDGE, 1.0)
            _box(p, QRectF(15, 25, 27, 3), ACCENT, ACCENT, 1.0)
        else:
            _box(p, QRectF(12, 4, 6, 26), WOOD, WOOD_EDGE, 1.0)
            _box(p, QRectF(12, 30, 3, 4), WOOD, WOOD_EDGE, 1.0)
            _box(p, QRectF(15, 30, 27, 4), ACCENT, ACCENT, 1.0)
    return draw


# ---------------------------------------------------------------------------------------------- handles
def _handle(kind: str) -> Callable[[QPainter], None]:
    def draw(p: QPainter) -> None:
        r = _front(p)
        cx, top = r.center().x(), r.top() + 6
        if kind == "bar":
            _bar(p, (cx - 6, top), (cx + 6, top), INK, 2.6)
        elif kind == "knob":
            _dot(p, cx, top, 2.6, INK)
        elif kind == "profile":
            _box(p, QRectF(r.left(), r.top() - 1.5, r.width(), 3), QColor("#9aa6b5"), INK, 0.8)
        elif kind == "gola":
            p.setPen(_pen(INK, 1.2))
            p.setBrush(QColor("#c9d2dd"))
            p.drawRect(QRectF(r.left(), r.top(), r.width(), 4))
        elif kind == "push":
            p.setPen(_pen(ORANGE, 1.6))
            p.drawLine(QPointF(cx - 6, r.center().y()), QPointF(cx + 4, r.center().y()))
            p.drawLine(QPointF(cx + 4, r.center().y()), QPointF(cx, r.center().y() - 4))
            p.drawLine(QPointF(cx + 4, r.center().y()), QPointF(cx, r.center().y() + 4))
    return draw


def _align(where: str) -> Callable[[QPainter], None]:
    def draw(p: QPainter) -> None:
        r = _front(p)
        cx = r.center().x()
        ys = {"top": [r.top() + 5], "centre": [r.center().y()], "bottom": [r.bottom() - 5],
              "auto": [r.top() + 5, r.center().y(), r.bottom() - 5]}[where]
        for y in ys:
            _bar(p, (cx - 6, y), (cx + 6, y), INK if where != "auto" else QColor("#9aa6b5"), 2.4)
        if where == "auto":
            _bar(p, (cx - 6, ys[0]), (cx + 6, ys[0]), ACCENT, 2.4)
    return draw


# ---------------------------------------------------------------------------------------------- the carcass
PALE = QColor("#f6efe4")
BACK = QColor("#a9cbe8")
FLOOR = QColor("#9aa6b5")


def _poly(p: QPainter, points: list, fill: QColor, edge: QColor = WOOD_EDGE, width: float = 1.4,
          dashed: bool = False) -> None:
    from mobilya.ui.qt import QPolygonF
    p.setPen(_pen(edge, width, dashed))
    p.setBrush(fill)
    p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in points]))


def _body(kind: str) -> Callable[[QPainter], None]:
    def draw(p: QPainter) -> None:
        if kind == "carcass":
            _box(p, QRectF(12, 3, 28, 31), WOOD, WOOD_EDGE)
            _box(p, QRectF(15, 6, 22, 25), PALE, WOOD_EDGE, 1.0)
            _bar(p, (15, 18.5), (37, 18.5), WOOD_EDGE, 2.2)
        elif kind == "table":
            _box(p, QRectF(5, 8, 42, 4), WOOD, WOOD_EDGE)
            _box(p, QRectF(8, 12, 4, 23), WOOD, WOOD_EDGE)
            _box(p, QRectF(40, 12, 4, 23), WOOD, WOOD_EDGE)
        else:
            _box(p, QRectF(5, 5, 4, 30), WOOD, WOOD_EDGE)
            _box(p, QRectF(9, 17, 38, 5), FRONT)
            _box(p, QRectF(9, 22, 38, 6), WOOD, WOOD_EDGE)
            _box(p, QRectF(43, 28, 4, 7), WOOD, WOOD_EDGE)
    return draw


def _l_plan(side: str = "left") -> list:
    """An L corner seen from above, its corner on the left (or the right), the fronts towards the bottom."""
    points = [(8, 4), (20, 4), (20, 22), (44, 22), (44, 34), (8, 34)]
    return points if side == "left" else [(52 - x, y) for x, y in points]


def _corner(kind: str) -> Callable[[QPainter], None]:
    def draw(p: QPainter) -> None:
        if kind == "none":
            _box(p, QRectF(8, 13, 36, 14), WOOD, WOOD_EDGE)
        elif kind == "l_shape":
            _poly(p, _l_plan(), WOOD)
        else:
            _box(p, QRectF(8, 3, 13, 13), PALE, FLOOR, 1.0)       # the other run, in front of the hidden part
            _box(p, QRectF(8, 16, 36, 14), WOOD, WOOD_EDGE)
            p.setPen(_pen(INK, 1.0, True))
            p.setBrush(QColor(0, 0, 0, 40))
            p.drawRect(QRectF(8, 16, 13, 14))
    return draw


def _corner_side(side: str) -> Callable[[QPainter], None]:
    def draw(p: QPainter) -> None:
        _poly(p, _l_plan(side), WOOD)
        x = 14 if side == "left" else 38
        _dot(p, x, 28, 2.6)
    return draw


def _fitting(kind: str) -> Callable[[QPainter], None]:
    def draw(p: QPainter) -> None:
        _poly(p, _l_plan(), PALE)
        if kind == "none":
            _box(p, QRectF(11, 7, 6, 24), WOOD, WOOD_EDGE, 1.0)
            _box(p, QRectF(17, 25, 24, 6), WOOD, WOOD_EDGE, 1.0)
        elif kind == "carousel":
            p.setPen(_pen(INK, 1.2))
            p.setBrush(ORANGE)
            p.drawPie(QRectF(9, 12, 22, 22), 90 * 16, 270 * 16)
        else:
            _box(p, QRectF(11, 24, 11, 7), FRONT, INK, 1.0)
            _box(p, QRectF(24, 24, 11, 7), FRONT, INK, 1.0)
            p.setPen(_pen(ORANGE, 1.6))
            p.drawLine(QPointF(29.5, 31), QPointF(29.5, 37))
            p.drawLine(QPointF(29.5, 37), QPointF(27, 34.5))
            p.drawLine(QPointF(29.5, 37), QPointF(32, 34.5))
    return draw


def _back(kind: str) -> Callable[[QPainter], None]:
    """The back seen from above, at the bottom of the picture, between (or over) the two sides."""
    def draw(p: QPainter) -> None:
        length = 32 if kind == "groove" else 30
        for x in (10, 38):
            _box(p, QRectF(x, 4, 4, length - 4 + 4), WOOD, WOOD_EDGE, 1.2)
        if kind == "surface":
            _box(p, QRectF(10, 34, 32, 2.6), BACK, ACCENT, 1.0)
        elif kind == "groove":
            _box(p, QRectF(12.6, 28, 26.8, 2.6), BACK, ACCENT, 1.0)
        elif kind == "rabbet":
            _box(p, QRectF(12.4, 31.4, 27.2, 2.6), BACK, ACCENT, 1.0)
        elif kind == "none":
            _box(p, QRectF(14, 27, 24, 6), WOOD, WOOD_EDGE, 1.0)          # the rail at the top
            p.setPen(_pen(FLOOR, 1.0, True))
            p.drawLine(QPointF(14, 35.5), QPointF(38, 35.5))
        else:
            p.setPen(_pen(FLOOR, 1.0, True))
            p.drawLine(QPointF(14, 35.5), QPointF(38, 35.5))
    return draw


def _split(kind: str) -> Callable[[QPainter], None]:
    """The back from behind, cut into its pieces."""
    def draw(p: QPainter) -> None:
        if kind == "bays":
            for x in (19, 32):
                _box(p, QRectF(x - 1.5, 3, 3, 32), WOOD, WOOD_EDGE, 0.8)
        _box(p, QRectF(7, 4, 38, 30), BACK, ACCENT, 1.2)
        cuts = {"none": [], "count": [19.7, 32.3], "every": [16, 25, 34], "bays": [19, 32], "sizes": [14, 36]}[kind]
        for x in cuts:
            _bar(p, (x, 4), (x, 34), INK, 1.6)
        if kind == "every":
            p.setPen(_pen(ORANGE, 1.2))
            p.drawLine(QPointF(7.5, 9), QPointF(15.5, 9))
        if kind == "sizes":
            for x in (10.5, 25, 40.5):
                _dot(p, x, 19, 1.6, ORANGE)
    return draw


def _axis(kind: str) -> Callable[[QPainter], None]:
    def draw(p: QPainter) -> None:
        _box(p, QRectF(9, 4, 34, 30), BACK, ACCENT, 1.2)
        if kind == "width":
            for x in (20.3, 31.6):
                _bar(p, (x, 4), (x, 34), INK, 1.6)
        else:
            for y in (14, 24):
                _bar(p, (9, y), (43, y), INK, 1.6)
    return draw


def _base(kind: str) -> Callable[[QPainter], None]:
    """The cabinet from the front on the floor: on it, on a plinth, on legs, on legs behind a plinth."""
    def draw(p: QPainter) -> None:
        if kind == "none":
            _box(p, QRectF(10, 7, 32, 28), WOOD, WOOD_EDGE)
        else:
            _box(p, QRectF(10, 3, 32, 25), WOOD, WOOD_EDGE)
        if kind == "plinth":
            _box(p, QRectF(10, 28, 3, 7), WOOD, WOOD_EDGE, 1.0)
            _box(p, QRectF(39, 28, 3, 7), WOOD, WOOD_EDGE, 1.0)
            _box(p, QRectF(13, 29.5, 26, 5.5), QColor("#c99a5e"), WOOD_EDGE, 1.0)
        elif kind == "legs":
            for x in (13, 36):
                _box(p, QRectF(x, 28, 3, 7), QColor("#6d7886"), INK, 0.8)
        elif kind == "plinth_legs":
            for x in (14, 35):
                _box(p, QRectF(x, 28, 3, 7), QColor("#6d7886"), INK, 0.8)
            p.setPen(_pen(INK, 1.0, True))
            p.setBrush(QColor(221, 227, 234, 150))
            p.drawRect(QRectF(10, 29, 32, 6))
        _bar(p, (4, 35.5), (48, 35.5), FLOOR, 1.2)
    return draw


def _niche(kind: str) -> Callable[[QPainter], None]:
    def draw(p: QPainter) -> None:
        _box(p, QRectF(12, 2, 28, 34), WOOD, WOOD_EDGE)
        if kind == "open":
            _box(p, QRectF(15, 8, 22, 22), QColor("#c9d2dd"), INK, 1.2)
            _bar(p, (33, 12), (33, 20), INK, 2.0)
        else:
            _box(p, QRectF(13, 3, 26, 32), FRONT)
            p.setPen(_pen(FLOOR, 1.0, True))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(QRectF(16, 8, 20, 22))
            _bar(p, (35, 15), (35, 23), INK, 2.0)
    return draw


def _joint(kind: str, colour: QColor | None = None) -> Callable[[QPainter], None]:
    """A carcass joint in section: the side standing on the left, a board butting into it, and what holds them."""
    def draw(p: QPainter) -> None:
        _box(p, QRectF(8, 3, 7, 32), WOOD, WOOD_EDGE, 1.2)
        _box(p, QRectF(15, 21, 30, 7), WOOD, WOOD_EDGE, 1.2)
        metal = QColor("#7d8a99")
        if kind == "minifix":
            _bar(p, (11, 24.5), (25, 24.5), metal, 2.0)
            p.setPen(_pen(INK, 1.2))
            p.setBrush(metal)
            p.drawEllipse(QPointF(26, 24.5), 3.6, 3.6)
            _bar(p, (12, 26.6), (21, 26.6), ORANGE, 1.6)               # the dowel beside it
        elif kind == "confirmat":
            _bar(p, (6, 24.5), (30, 24.5), INK, 2.2)
            _box(p, QRectF(4.5, 21.5, 3, 6), metal, INK, 0.8)
        elif kind == "dowel":
            for y in (23.2, 25.8):
                _bar(p, (11, y), (24, y), ORANGE, 1.8)
        elif kind == "pocket":
            _bar(p, (30, 21.5), (13, 25.5), INK, 2.0)
            p.setPen(_pen(INK, 1.0))
            p.setBrush(QColor(255, 255, 255, 180))
            p.drawEllipse(QPointF(31, 22), 2.6, 1.6)
        elif kind == "angle":
            _poly(p, [(15, 11), (18.5, 11), (18.5, 17.5), (27, 17.5), (27, 21), (15, 21)], colour or metal, INK, 1.0)
        elif kind == "cabineo":
            _box(p, QRectF(16, 17.5, 11, 4.5), ACCENT, INK, 0.8)
            _bar(p, (16, 19.7), (10, 19.7), INK, 1.8)
        elif kind == "none":                                        # nothing holds them: a cross
            _bar(p, (24, 9), (36, 17), RED, 2.0)
            _bar(p, (36, 9), (24, 17), RED, 2.0)
        else:
            for x, r in ((22, 2.6), (30, 2.0), (37, 1.6)):
                p.setPen(_pen(ACCENT, 1.2, True))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(QPointF(x, 24.5), r, r)
    return draw


def _runner(mount: str) -> Callable[[QPainter], None]:
    """A drawer in the carcass from the front: its runners on the sides, under the bottom, or metal sides."""
    def draw(p: QPainter) -> None:
        for x in (4, 44):
            _box(p, QRectF(x, 3, 4, 32), WOOD, WOOD_EDGE, 1.0)
        metal = QColor("#8f9aa8")
        if mount == "box":
            for x in (11, 38):
                _box(p, QRectF(x, 10, 3, 20), metal, INK, 0.9)
            _box(p, QRectF(14, 27, 24, 3), WOOD, WOOD_EDGE, 0.9)
            return
        for x in (12, 37):
            _box(p, QRectF(x, 9, 3, 21), WOOD, WOOD_EDGE, 0.9)
        _box(p, QRectF(15, 27, 22, 3), WOOD, WOOD_EDGE, 0.9)
        if mount == "side":
            for x in (8.5, 40.5):
                _box(p, QRectF(x, 17, 3, 5), metal, INK, 0.8)
                _dot(p, x + 1.5, 19.5, 1.0, INK)
        else:
            p.setPen(_pen(INK, 0.9, True))
            p.setBrush(metal)
            p.drawRect(QRectF(12, 30.5, 4, 3))
            p.drawRect(QRectF(36, 30.5, 4, 3))
    return draw


# ---------------------------------------------------------------------------------------------- shelves and gaps
def _support(kind: str) -> Callable[[QPainter], None]:
    """A shelf's end in section beside the side that carries it: on a pin, a Rafix, a hidden rod, or jointed."""
    def draw(p: QPainter) -> None:
        _box(p, QRectF(8, 3, 7, 32), WOOD, WOOD_EDGE, 1.2)
        _box(p, QRectF(15.5, 15, 29, 6), WOOD, WOOD_EDGE, 1.2)
        metal = QColor("#7d8a99")
        if kind in ("pins", "rafix"):
            for y in (8, 29):                                       # the row of system holes
                p.setPen(_pen(WOOD_EDGE, 0.9))
                p.setBrush(PALE)
                p.drawEllipse(QPointF(11.5, y), 1.4, 1.4)
        if kind == "pins":
            _bar(p, (11, 22.6), (21, 22.6), metal, 2.2)
        elif kind == "rafix":
            _bar(p, (11, 22.5), (19, 22.5), INK, 1.6)
            _box(p, QRectF(17, 21, 8, 4.5), ACCENT, INK, 0.8)
        elif kind == "none":                                        # nothing carries it: a cross
            _bar(p, (24, 25), (36, 33), RED, 2.0)
            _bar(p, (36, 25), (24, 33), RED, 2.0)
        elif kind == "hidden":
            _bar(p, (11, 18), (26, 18), metal, 2.2)
            p.setPen(_pen(INK, 0.9, True))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(QRectF(15.5, 16.6, 11, 2.8))
        else:
            for y in (16.8, 19.2):
                _bar(p, (11, y), (23, y), ORANGE, 1.6)
    return draw


def _gap(kind: str) -> Callable[[QPainter], None]:
    """A gap between two shelves from the front, and what goes into it."""
    def draw(p: QPainter) -> None:
        _box(p, QRectF(8, 2, 36, 34), WOOD, WOOD_EDGE, 1.2)
        _box(p, QRectF(11, 5, 30, 28), PALE, WOOD_EDGE, 0.9)
        metal = QColor("#7d8a99")
        if kind == "drawer":
            front = QRectF(12, 20, 28, 12)
            _box(p, front, FRONT, INK, 1.0)
            _bar(p, (22, 24), (30, 24), INK, 1.8)
        elif kind == "rail":
            _bar(p, (11, 10), (41, 10), metal, 2.4)
            for x in (19, 31):                                      # two hangers on it
                p.setPen(_pen(INK, 1.1))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawLine(QPointF(x, 10), QPointF(x, 13))
                _poly(p, [(x, 13), (x - 6, 19), (x + 6, 19)], QColor(0, 0, 0, 0), INK, 1.1)
        elif kind == "basket":
            _box(p, QRectF(13, 19, 26, 13), QColor(0, 0, 0, 0), INK, 1.1)
            p.setPen(_pen(metal, 0.9))
            for x in (17.5, 22, 26.5, 31, 35.5):
                p.drawLine(QPointF(x, 19), QPointF(x, 32))
            p.drawLine(QPointF(13, 25.5), QPointF(39, 25.5))
        else:
            for y in (11, 16, 21, 26):
                _bar(p, (14, y), (38, y), metal, 1.8)
            _bar(p, (14, 9), (14, 28), INK, 1.4)
    return draw


def _between(kind: str) -> Callable[[QPainter], None]:
    """Two drawers in a gap: a fixed board between them kept, or left out."""
    def draw(p: QPainter) -> None:
        _box(p, QRectF(8, 2, 36, 34), WOOD, WOOD_EDGE, 1.2)
        for top in (5, 20):
            _box(p, QRectF(11.5, top, 29, 12.5), FRONT, INK, 1.0)
            _bar(p, (22, top + 3.5), (30, top + 3.5), INK, 1.6)
        if kind == "fixed":
            _box(p, QRectF(11, 17.6, 30, 2.4), WOOD, WOOD_EDGE, 0.9)
        else:
            p.setPen(_pen(ORANGE, 1.2, True))
            p.drawLine(QPointF(11, 18.8), QPointF(41, 18.8))
    return draw


# ---------------------------------------------------------------------------------------------- doors (more)
def _leaves(count: int) -> Callable[[QPainter], None]:
    def draw(p: QPainter) -> None:
        if count == 1:
            _hinged("left")(p)
            return
        for rect, side in ((QRectF(9, 3, 16.6, 32), "left"), (QRectF(26.4, 3, 16.6, 32), "right")):
            _box(p, rect, FRONT)
            x = rect.left() + 3 if side == "left" else rect.right() - 3
            for y in (rect.top() + 6, rect.bottom() - 6):
                _dot(p, x, y, 1.8)
            hx = rect.right() - 3 if side == "left" else rect.left() + 3
            _bar(p, (hx, rect.center().y() - 4), (hx, rect.center().y() + 4), INK, 2.0)
    return draw


def _corner_doors(count: int) -> Callable[[QPainter], None]:
    """An L corner from above, its fronts open or closed by two doors hinged together."""
    def draw(p: QPainter) -> None:
        _poly(p, _l_plan(), WOOD)
        if count:
            _bar(p, (20.5, 4), (20.5, 22), ACCENT, 2.6)
            _bar(p, (20.5, 22), (44, 22), ACCENT, 2.6)
            _dot(p, 20.5, 22, 2.2, ORANGE)
        else:
            p.setPen(_pen(FLOOR, 1.2, True))
            p.drawLine(QPointF(20.5, 4), QPointF(20.5, 22))
            p.drawLine(QPointF(20.5, 22), QPointF(44, 22))
    return draw


def _frame_joint(kind: str) -> Callable[[QPainter], None]:
    """A framed door's top corner: the stile and the rail, butted or mitred."""
    def draw(p: QPainter) -> None:
        _box(p, QRectF(18, 10, 22, 24), QColor("#eef1f5"), INK, 0.8)
        if kind == "mitre":
            _poly(p, [(10, 3), (44, 3), (44, 10), (18, 10), (18, 36), (10, 36)], FRONT, INK, 1.2)
            _bar(p, (10, 3), (18, 10), INK, 1.4)
        else:
            _box(p, QRectF(10, 3, 8, 33), FRONT, INK, 1.2)
            _box(p, QRectF(18, 3, 26, 7), FRONT, INK, 1.2)
            for y in (5, 8):                                         # the dowels across the joint
                _bar(p, (14, y), (22, y), ORANGE, 1.4)
    return draw


def _hinge_angle(angle: int) -> Callable[[QPainter], None]:
    """From above: the side, the door swung open by the angle, and the arc it swept."""
    import math

    def draw(p: QPainter) -> None:
        hx, hy, length = 24.0, 11.0, 21.0
        _box(p, QRectF(20, 1, 4, 10), WOOD, WOOD_EDGE, 1.0)
        _box(p, QRectF(24, 1, 22, 10), PALE, WOOD_EDGE, 0.8)
        p.setPen(_pen(FLOOR, 1.0, True))
        p.drawLine(QPointF(hx, hy + 1), QPointF(hx + length, hy + 1))
        p.setPen(_pen(ORANGE, 1.2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(hx - 9, hy - 9, 18, 18), 0, -angle * 16)
        end = (hx + length * math.cos(math.radians(angle)), hy + length * math.sin(math.radians(angle)))
        _bar(p, (hx, hy), end, ACCENT, 3.0)
        _dot(p, hx, hy, 1.8, INK)
    return draw


def _sliding_pull(kind: str) -> Callable[[QPainter], None]:
    def draw(p: QPainter) -> None:
        r = _front(p, QRectF(13, 3, 26, 32))
        if kind == "flush":
            p.setPen(_pen(INK, 1.1))
            p.setBrush(QColor("#c9d2dd"))
            p.drawRoundedRect(QRectF(r.right() - 7, r.center().y() - 6, 4, 12), 2, 2)
        else:
            _box(p, QRectF(r.right() - 2.5, r.top(), 4, r.height()), QColor("#9aa6b5"), INK, 0.9)
    return draw


# ---------------------------------------------------------------------------------------------- worktop, position
def _cutout(kind: str) -> Callable[[QPainter], None]:
    """The worktop from above, and what is cut into it."""
    def draw(p: QPainter) -> None:
        _box(p, QRectF(4, 7, 44, 24), QColor("#d9d4cc"), QColor("#8d867b"), 1.2)
        if kind == "sink":
            p.setPen(_pen(INK, 1.1))
            p.setBrush(QColor("#c9d2dd"))
            p.drawRoundedRect(QRectF(14, 11, 24, 16), 3.5, 3.5)
            _dot(p, 26, 19, 1.6, INK)
        elif kind == "hob":
            _box(p, QRectF(12, 10, 28, 18), QColor("#2f343a"), INK, 1.0)
            p.setPen(_pen(QColor("#e05a3a"), 1.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            for x, y, r in ((19, 15, 3.2), (33, 15, 2.6), (19, 23.5, 2.6), (33, 23.5, 3.2)):
                p.drawEllipse(QPointF(x, y), r, r)
    return draw


def _cutout_shape(shape: str) -> Callable[[QPainter], None]:
    """November 2026: the worktop from above with the hole's shape: a rectangle, a circle or an ellipse."""
    def draw(p: QPainter) -> None:
        _box(p, QRectF(4, 7, 44, 24), QColor("#d9d4cc"), QColor("#8d867b"), 1.2)
        p.setPen(_pen(INK, 1.1))
        p.setBrush(QColor("#c9d2dd"))
        if shape == "round":
            p.drawEllipse(QPointF(26, 19), 8.5, 8.5)
        elif shape == "ellipse":
            p.drawEllipse(QPointF(26, 19), 13.0, 8.0)
        else:
            p.drawRect(QRectF(13, 11, 26, 16))
        _dot(p, 26, 19, 1.4, INK)
    return draw


def _run_wall(kind: str) -> Callable[[QPainter], None]:
    """A corner of the room from above: the run along the back wall, and where the next cabinet goes."""
    def draw(p: QPainter) -> None:
        p.setPen(_pen(INK, 2.0))
        p.drawLine(QPointF(4, 36), QPointF(4, 3))
        p.drawLine(QPointF(4, 3), QPointF(48, 3))
        _box(p, QRectF(5.5, 4.5, 13, 10), WOOD, WOOD_EDGE, 1.0)
        _box(p, QRectF(18.5, 4.5, 13, 10), WOOD, WOOD_EDGE, 1.0)
        nxt = QRectF(31.5, 4.5, 13, 10) if kind == "this" else QRectF(5.5, 15.5, 10, 14)
        p.setPen(_pen(ACCENT, 1.4, True))
        p.setBrush(QColor(32, 93, 144, 40))
        p.drawRect(nxt)
        p.setPen(_pen(ORANGE, 1.4))
        if kind == "this":
            p.drawLine(QPointF(22, 22), QPointF(36, 22))
            p.drawLine(QPointF(36, 22), QPointF(33, 19.5))
            p.drawLine(QPointF(36, 22), QPointF(33, 24.5))
        else:
            p.drawLine(QPointF(22, 18), QPointF(22, 32))
            p.drawLine(QPointF(22, 32), QPointF(19.5, 29))
            p.drawLine(QPointF(22, 32), QPointF(24.5, 29))
    return draw


def _rotation(angle: int) -> Callable[[QPainter], None]:
    """A cabinet from above turned by the angle: its front (blue) faces down at 0°, right at 90°, up at 180°."""
    def draw(p: QPainter) -> None:
        box = QRectF(17, 10, 18, 18)
        _box(p, box, WOOD, WOOD_EDGE, 1.2)
        front = {0: QRectF(17, 26, 18, 3), 90: QRectF(33, 10, 3, 18), 180: QRectF(17, 9, 18, 3),
                 270: QRectF(16, 10, 3, 18)}[angle]
        _box(p, front, ACCENT, ACCENT, 1.0)
        if angle:
            p.setPen(_pen(ORANGE, 1.3))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawArc(QRectF(10, 3, 32, 32), -90 * 16, angle * 16)
    return draw


def _box_rails(count: int) -> Callable[[QPainter], None]:
    """A metal drawer box's side from the side: the low metal side and its gallery rails above."""
    def draw(p: QPainter) -> None:
        metal = QColor("#9aa6b5")
        _box(p, QRectF(5, 24, 42, 9), metal, INK, 1.0)
        _box(p, QRectF(47, 10, 2.5, 23), FRONT, INK, 0.8)
        for index in range(count):
            y = 19 - index * 6
            _bar(p, (7, y), (46, y), INK, 1.6)
            _bar(p, (7, y), (7, 24), INK, 1.2)
    return draw


def _swatch(colour: str) -> Callable[[QPainter], None]:
    """A colour as a small sample (a white one gets a darker edge)."""
    def draw(p: QPainter) -> None:
        p.setPen(_pen(QColor("#7d8a99"), 1.0))
        p.setBrush(QColor(colour))
        p.drawRoundedRect(QRectF(12, 5, 28, 28), 6, 6)
    return draw


# ---------------------------------------------------------------------------------------------- kitchen and room
WALL = QColor("#4a5563")
DARK = QColor("#3a4048")
STONE = QColor("#d9d4cc")
STONE_EDGE = QColor("#8d867b")


def _wall(p: QPainter, *points: tuple) -> None:
    p.setPen(_pen(WALL, 2.6))
    for a, b in zip(points, points[1:]):
        p.drawLine(QPointF(*a), QPointF(*b))


def _room(shape: str) -> Callable[[QPainter], None]:
    """The room from above: its walls and the cabinets along them."""
    def draw(p: QPainter) -> None:
        if shape == "single":
            _wall(p, (4, 6), (48, 6))
            _box(p, QRectF(8, 7.5, 36, 8), WOOD, WOOD_EDGE, 1.0)
        elif shape == "l":
            _wall(p, (6, 35), (6, 4), (48, 4))
            _poly(p, [(7.5, 5.5), (44, 5.5), (44, 13.5), (15.5, 13.5), (15.5, 32), (7.5, 32)], WOOD, WOOD_EDGE, 1.0)
        elif shape == "u":
            _wall(p, (6, 35), (6, 4), (46, 4), (46, 35))
            _poly(p, [(7.5, 5.5), (44.5, 5.5), (44.5, 32), (36.5, 32), (36.5, 13.5), (15.5, 13.5), (15.5, 32),
                      (7.5, 32)], WOOD, WOOD_EDGE, 1.0)
        elif shape == "galley":
            _wall(p, (4, 4), (48, 4))
            _wall(p, (4, 34), (48, 34))
            _box(p, QRectF(8, 5.5, 36, 8), WOOD, WOOD_EDGE, 1.0)
            _box(p, QRectF(8, 24.5, 36, 8), WOOD, WOOD_EDGE, 1.0)
        else:
            _wall(p, (20, 34), (6, 34), (6, 4), (46, 4), (46, 34), (34, 34))
            _poly(p, [(7.5, 5.5), (44.5, 5.5), (44.5, 13.5), (15.5, 13.5), (15.5, 32.5), (7.5, 32.5)], WOOD,
                  WOOD_EDGE, 1.0)
    return draw


def _oven(p: QPainter, rect: QRectF) -> None:
    _box(p, rect, DARK, INK, 1.0)
    _box(p, rect.adjusted(2.5, 3.5, -2.5, -2.5), QColor("#5d6875"), QColor("#5d6875"), 0.6)


def _appliance_place(where: str) -> Callable[[QPainter], None]:
    """Where an appliance goes, from the front: in a base, tall or wall cabinet, in a slot of the run, in the
    worktop."""
    def draw(p: QPainter) -> None:
        _bar(p, (3, 36), (49, 36), FLOOR, 1.2)
        if where == "tall":
            _box(p, QRectF(16, 2, 20, 33), WOOD, WOOD_EDGE, 1.2)
            _oven(p, QRectF(18, 12, 16, 11))
        elif where == "wall":
            _box(p, QRectF(6, 21, 40, 14), WOOD, WOOD_EDGE, 1.0)
            _box(p, QRectF(12, 2, 28, 11), WOOD, WOOD_EDGE, 1.2)
            _oven(p, QRectF(15, 4, 22, 7))
        elif where == "slot":
            _box(p, QRectF(4, 16, 14, 19), WOOD, WOOD_EDGE, 1.0)
            _box(p, QRectF(34, 16, 14, 19), WOOD, WOOD_EDGE, 1.0)
            _bar(p, (4, 15), (48, 15), STONE_EDGE, 2.0)
            _box(p, QRectF(19, 17, 14, 18), QColor("#e9edf1"), INK, 1.0)
            _bar(p, (21, 20), (31, 20), INK, 1.4)
        elif where == "worktop":
            _box(p, QRectF(6, 16, 40, 19), WOOD, WOOD_EDGE, 1.0)
            _box(p, QRectF(4, 12.5, 44, 3.5), STONE, STONE_EDGE, 1.0)
            _box(p, QRectF(15, 10.5, 22, 2.5), DARK, INK, 0.8)
            p.setPen(_pen(QColor("#e05a3a"), 1.2))
            for x in (20, 32):
                p.drawLine(QPointF(x - 2.5, 7.5), QPointF(x + 2.5, 7.5))
        else:
            _bar(p, (6, 15), (46, 15), STONE_EDGE, 2.0)
            _box(p, QRectF(6, 16, 40, 19), WOOD, WOOD_EDGE, 1.2)
            _oven(p, QRectF(14, 18, 24, 14))
    return draw


def _room_door(hinge: str, swing: str) -> Callable[[QPainter], None]:
    """A door in a wall from above: hinged on the left or the right, opening into the room (down) or out (up)."""
    def draw(p: QPainter) -> None:
        y = 19.0
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(PALE)                                       # the room, below the wall
        p.drawRect(QRectF(2, y, 48, 37 - y))
        _wall(p, (2, y), (17, y))
        _wall(p, (35, y), (50, y))
        hx = 18.0 if hinge == "left" else 34.0
        sign = 1 if swing == "in" else -1
        ex, ey = hx + (2.8 if hinge == "left" else -2.8), y + sign * 15.7
        _bar(p, (hx, y), (ex, ey), ACCENT, 2.6)
        _dot(p, hx, y, 1.8, INK)
        p.setPen(_pen(ORANGE, 1.1, True))
        p.setBrush(Qt.BrushStyle.NoBrush)
        r = 16.0
        rect = QRectF(hx - r, y - r, 2 * r, 2 * r)
        start = 0 if hinge == "left" else 180
        span = -80 if (hinge == "left") == (swing == "in") else 80
        p.drawArc(rect, start * 16, span * 16)
    return draw


def _plan_mode(mode: str) -> Callable[[QPainter], None]:
    def draw(p: QPainter) -> None:
        _wall(p, (3, 8), (49, 8))
        if mode == "smart":
            x = 5.0
            for width in (12, 8, 14, 9):
                _box(p, QRectF(x, 9.5, width - 1, 14), WOOD, WOOD_EDGE, 1.0)
                x += width
            p.setPen(_pen(ORANGE, 1.4))
            for a, b in (((26, 26), (26, 36)), ((21, 31), (31, 31)), ((22.5, 27.5), (29.5, 34.5)),
                         ((29.5, 27.5), (22.5, 34.5))):
                p.drawLine(QPointF(*a), QPointF(*b))
        else:
            _box(p, QRectF(5, 9.5, 13, 14), WOOD, WOOD_EDGE, 1.0)
            p.setPen(_pen(ACCENT, 1.2, True))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(QRectF(19, 9.5, 13, 14))
            _bar(p, (25.5, 13), (25.5, 20), ACCENT, 1.8)
            _bar(p, (22, 16.5), (29, 16.5), ACCENT, 1.8)
    return draw


def _free_run(kind: str) -> Callable[[QPainter], None]:
    """An island facing the run, or a peninsula off its end, from above."""
    def draw(p: QPainter) -> None:
        _wall(p, (3, 4), (49, 4))
        _box(p, QRectF(5, 5.5, 34, 8), WOOD, WOOD_EDGE, 1.0)
        if kind == "island":
            _box(p, QRectF(10, 24, 30, 10), WOOD, WOOD_EDGE, 1.2)
        else:
            _box(p, QRectF(39, 5.5, 8, 28), WOOD, WOOD_EDGE, 1.2)
    return draw


def _seating(stools: bool) -> Callable[[QPainter], None]:
    """An island from above: its worktop over the cabinets, reaching out on the seating side with stools."""
    def draw(p: QPainter) -> None:
        _box(p, QRectF(8, 6, 36, 12), WOOD, WOOD_EDGE, 1.2)
        _box(p, QRectF(6, 4.5, 40, 22 if stools else 14.5), QColor(217, 212, 204, 150), STONE_EDGE, 0.9)
        if stools:
            for x in (14, 26, 38):
                p.setPen(_pen(INK, 1.0))
                p.setBrush(QColor("#c99a5e"))
                p.drawEllipse(QPointF(x, 31), 3.6, 3.6)
    return draw


# ---------------------------------------------------------------------------------------------- solid wood
SOLID = QColor("#c9925a")
SOLID_EDGE = QColor("#8a5a2b")
SOLID_LIGHT = QColor("#e0b07a")
HIDDEN = QColor(0, 0, 0, 30)


def _solid(p: QPainter, rect: QRectF) -> None:
    _box(p, rect, SOLID, SOLID_EDGE, 1.1)


def _solid_kind(kind: str) -> Callable[[QPainter], None]:
    """The piece from the side."""
    def draw(p: QPainter) -> None:
        _bar(p, (2, 36.5), (50, 36.5), FLOOR, 1.0)
        if kind == "table":
            _solid(p, QRectF(4, 9, 44, 3.5))
            _solid(p, QRectF(8, 12.5, 36, 4))
            for x in (8, 40):
                _solid(p, QRectF(x, 12.5, 4, 23.5))
        elif kind == "coffee_table":
            _solid(p, QRectF(3, 20, 46, 3.5))
            _solid(p, QRectF(7, 23.5, 38, 3))
            for x in (7, 41):
                _solid(p, QRectF(x, 23.5, 4, 12.5))
        elif kind == "bench":
            _solid(p, QRectF(3, 19, 46, 5))
            for x in (8, 40):
                _solid(p, QRectF(x, 24, 4, 12))
            _solid(p, QRectF(12, 29, 28, 2.5))
        elif kind == "chair":
            _solid(p, QRectF(30, 2, 4, 34))
            _solid(p, QRectF(13, 18, 21, 3.5))
            _solid(p, QRectF(13, 21.5, 4, 14.5))
            for y in (6, 11):
                _solid(p, QRectF(26, y, 4, 2.5))
        else:
            _solid(p, QRectF(3, 8, 46, 3.5))
            for x in (11, 37):
                _poly(p, [(x - 1.5, 11.5), (x + 1.5, 11.5), (x + 4, 35), (x + 1.5, 35), (x, 20), (x - 1.5, 35),
                          (x - 4, 35)], SOLID, SOLID_EDGE, 1.0)
            _solid(p, QRectF(13, 22, 26, 2.6))
    return draw


def _solid_leg(shape: str) -> Callable[[QPainter], None]:
    def draw(p: QPainter) -> None:
        _solid(p, QRectF(10, 3, 32, 4))
        if shape == "square":
            _solid(p, QRectF(21, 7, 9, 29))
        elif shape == "tapered":
            _poly(p, [(21, 7), (30, 7), (30, 36), (25, 36)], SOLID, SOLID_EDGE, 1.1)
        else:
            _poly(p, [(21, 7), (30, 7), (30, 13), (32, 15.5), (29.5, 18), (28.5, 33), (30, 36), (21, 36), (22.5, 33),
                      (21.5, 18), (19, 15.5), (21, 13)], SOLID, SOLID_EDGE, 1.1)
    return draw


def _stretchers(kind: str) -> Callable[[QPainter], None]:
    """The legs from above, and the stretchers between them."""
    def draw(p: QPainter) -> None:
        rails = {"none": [], "sides": [((10, 10), (10, 28)), ((42, 10), (42, 28))],
                 "h": [((10, 10), (10, 28)), ((42, 10), (42, 28)), ((12, 19), (40, 19))],
                 "box": [((10, 10), (10, 28)), ((42, 10), (42, 28)), ((12, 8), (40, 8)), ((12, 30), (40, 30))]}[kind]
        if kind == "none":
            p.setPen(_pen(FLOOR, 1.0, True))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(QRectF(10, 8, 32, 22))
        for a, b in rails:
            _bar(p, a, b, SOLID_EDGE, 3.0)
        for x, y in ((8, 6), (40, 6), (8, 28), (40, 28)):
            _solid(p, QRectF(x, y, 4, 4))
    return draw


def _top_fixing(kind: str) -> Callable[[QPainter], None]:
    """In section: the top above, the apron below it, and what holds the top so it can move."""
    def draw(p: QPainter) -> None:
        _solid(p, QRectF(3, 5, 46, 6))
        _solid(p, QRectF(10, 12, 7, 24))
        if kind == "figure8":
            p.setPen(_pen(INK, 1.0))
            p.setBrush(QColor("#7d8a99"))
            p.drawEllipse(QPointF(13.5, 12.6), 2.6, 2.6)
            p.drawEllipse(QPointF(19, 12.6), 2.6, 2.6)
        else:
            _poly(p, [(14, 15), (30, 15), (30, 11.2), (22, 11.2), (22, 19), (14, 19)], SOLID_LIGHT, SOLID_EDGE, 1.0)
            _bar(p, (26, 9), (26, 17), INK, 1.4)
    return draw


def _chair_back(kind: str) -> Callable[[QPainter], None]:
    def draw(p: QPainter) -> None:
        for x in (8, 40):
            _solid(p, QRectF(x, 2, 4, 34))
        _solid(p, QRectF(12, 4, 28, 4))
        _solid(p, QRectF(12, 26, 28, 3.5))
        if kind == "slats":
            for x in (17, 24.5, 32):
                _solid(p, QRectF(x - 1.5, 8, 3, 18))
        else:
            for y in (12, 18):
                _solid(p, QRectF(12, y, 28, 3))
    return draw


def _solid_joint(kind: str) -> Callable[[QPainter], None]:
    """A rail meeting a leg, from the front: a tenon in a mortise, dowels, or a bridle at the top of the leg."""
    def draw(p: QPainter) -> None:
        if kind == "bridle":
            _solid(p, QRectF(14, 10, 10, 26))
            _solid(p, QRectF(4, 10, 44, 8))
            p.setPen(_pen(SOLID_EDGE, 1.0))
            for x in (14, 24):
                p.drawLine(QPointF(x, 10), QPointF(x, 18))
            p.setPen(_pen(INK, 0.9, True))
            p.drawLine(QPointF(14, 12.5), QPointF(24, 12.5))
            p.drawLine(QPointF(14, 15.5), QPointF(24, 15.5))
            return
        _solid(p, QRectF(10, 2, 9, 34))
        _solid(p, QRectF(19, 10, 28, 10))
        if kind == "mortise_tenon":
            p.setPen(_pen(INK, 1.0, True))
            p.setBrush(HIDDEN)
            p.drawRect(QRectF(12, 12.5, 7, 5))
        else:
            for y in (12.5, 17.5):
                _bar(p, (13, y), (25, y), ORANGE, 1.8)
    return draw


def _tenon_style(kind: str) -> Callable[[QPainter], None]:
    """From above: a leg and the two rails meeting at it, their tenons stopped short of each other or mitred."""
    def draw(p: QPainter) -> None:
        _solid(p, QRectF(30, 4, 14, 14))
        _solid(p, QRectF(4, 7, 26, 8))
        _solid(p, QRectF(33, 18, 8, 18))
        if kind == "mitred":
            _poly(p, [(30, 9), (37, 9), (37, 13), (30, 13)], HIDDEN, INK, 1.0, True)
            _poly(p, [(35, 18), (35, 13), (37, 9), (39, 9), (39, 18)], HIDDEN, INK, 1.0, True)
        else:
            _poly(p, [(30, 9), (34, 9), (34, 13), (30, 13)], HIDDEN, INK, 1.0, True)
            _poly(p, [(35, 18), (35, 14.5), (39, 14.5), (39, 18)], HIDDEN, INK, 1.0, True)
    return draw


def _through(kind: str) -> Callable[[QPainter], None]:
    """A stretcher's tenon in a leg, from the front: stopped inside, through it, wedged, or keyed beyond it."""
    def draw(p: QPainter) -> None:
        _solid(p, QRectF(20, 2, 10, 34))
        _solid(p, QRectF(2, 15, 18, 8))
        if kind == "blind":
            _poly(p, [(20, 16.5), (26, 16.5), (26, 21.5), (20, 21.5)], HIDDEN, INK, 1.0, True)
            return
        end = 40 if kind == "tusk" else 30
        _box(p, QRectF(20, 16.5, end - 20, 5), SOLID_LIGHT, SOLID_EDGE, 1.0)
        if kind == "wedged":
            for y in (16.6, 21.4):
                _poly(p, [(30, y - 1.4), (30, y + 1.4), (25, y)], ORANGE, INK, 0.8)
        elif kind == "tusk":
            _poly(p, [(32, 12), (35.5, 12), (35, 26), (32.5, 26)], ORANGE, INK, 0.9)
    return draw


# ---------------------------------------------------------------------------------------------- bound parts
def _space(p: QPainter) -> QRectF:
    """An open space of a carcass from the front."""
    _box(p, QRectF(8, 2, 36, 34), WOOD, WOOD_EDGE, 1.2)
    inner = QRectF(11, 5, 30, 28)
    _box(p, inner, PALE, WOOD_EDGE, 0.8)
    return inner


def _board_kind(kind: str) -> Callable[[QPainter], None]:
    """The new board in the space: lying (a shelf), standing across (a partition), standing along (a divider, its
    face towards you)."""
    def draw(p: QPainter) -> None:
        inner = _space(p)
        if kind == "shelf":
            _box(p, QRectF(inner.left(), 17.5, inner.width(), 3), ACCENT, ACCENT, 1.0)
        elif kind == "partition":
            _box(p, QRectF(24.5, inner.top(), 3, inner.height()), ACCENT, ACCENT, 1.0)
        else:
            p.setPen(_pen(ACCENT, 1.2))
            p.setBrush(QColor(32, 93, 144, 70))
            p.drawRect(inner.adjusted(2, 2, -2, -2))
            for x in (18, 26, 34):
                _bar(p, (x, inner.top() + 3), (x - 4, inner.bottom() - 3), QColor(32, 93, 144, 110), 0.8)
    return draw


def _placing(kind: str) -> Callable[[QPainter], None]:
    """Where the boards go in the space: spread with equal gaps, on a face (with a gap), repeated by a step."""
    def draw(p: QPainter) -> None:
        inner = _space(p)
        if kind == "spread":
            ys = (12, 19.5, 27)
        elif kind == "face":
            ys = (25.5,)
        else:
            ys = (25.5, 18.5, 11.5)
        for y in ys:
            _box(p, QRectF(inner.left(), y - 1.2, inner.width(), 2.4), ACCENT, ACCENT, 0.8)
        p.setPen(_pen(ORANGE, 1.1))
        if kind == "spread":
            for a, b in ((inner.top(), 10.8), (13.2, 18.3), (20.7, 25.8), (28.2, inner.bottom())):
                p.drawLine(QPointF(17, a + 0.6), QPointF(17, b - 0.6))
        elif kind == "face":
            p.drawLine(QPointF(17, 26.7), QPointF(17, inner.bottom() - 0.5))
            _bar(p, (inner.left(), inner.bottom() - 0.3), (inner.right(), inner.bottom() - 0.3), ORANGE, 1.4)
        else:
            _bar(p, (inner.left(), inner.bottom() - 0.3), (inner.right(), inner.bottom() - 0.3), ORANGE, 1.4)
            for a, b in ((26.7, inner.bottom()), (19.7, 24.3), (12.7, 17.3)):
                p.drawLine(QPointF(35, a + 0.5), QPointF(35, b - 0.5))
    return draw


def _plane_align(where: str) -> Callable[[QPainter], None]:
    """The placing plane (dashed) and the board beyond it, centred on it or before it."""
    def draw(p: QPainter) -> None:
        _box(p, QRectF(6, 30, 40, 5), WOOD, WOOD_EDGE, 1.0)              # the face it is measured from
        p.setPen(_pen(ORANGE, 1.1))
        p.drawLine(QPointF(10, 29.5), QPointF(10, 19.5))
        p.setPen(_pen(ORANGE, 1.2, True))
        p.drawLine(QPointF(4, 19), QPointF(48, 19))
        y = {"above": 14.5, "centre": 17, "below": 19.5}[where]
        _box(p, QRectF(14, y, 28, 4.5) if where != "above" else QRectF(14, 14.5, 28, 4.5), ACCENT, ACCENT, 1.0)
    return draw


def _bound_end(kind: str) -> Callable[[QPainter], None]:
    """A board between two faces (its length follows them), or a board of its own length from the first face."""
    def draw(p: QPainter) -> None:
        for x in (5, 43):
            if kind == "face" or x == 5:
                _box(p, QRectF(x, 4, 4, 30), WOOD, WOOD_EDGE, 1.0)
        if kind == "face":
            _box(p, QRectF(9, 17, 34, 4), ACCENT, ACCENT, 1.0)
            for x, d in ((9, 1), (43, -1)):
                _bar(p, (x + 3 * d, 13), (x, 13), ORANGE, 1.4)
        else:
            _box(p, QRectF(9, 17, 22, 4), ACCENT, ACCENT, 1.0)
            p.setPen(_pen(ORANGE, 1.1))
            p.drawLine(QPointF(9, 26), QPointF(31, 26))
            for x in (9, 31):
                p.drawLine(QPointF(x, 23.5), QPointF(x, 28.5))
    return draw


# ---------------------------------------------------------------------------------------------- part page, packing
def _grain(kind: str) -> Callable[[QPainter], None]:
    """A board and the way its grain runs: along its length, across it, or no grain (a plain decor)."""
    def draw(p: QPainter) -> None:
        rect = QRectF(5, 9, 42, 20)
        _box(p, rect, WOOD, WOOD_EDGE, 1.2)
        p.setPen(_pen(WOOD_EDGE, 0.9))
        p.setBrush(Qt.BrushStyle.NoBrush)
        if kind == "length":
            for y in (13, 17.5, 22, 26):
                p.drawArc(QRectF(2, y - 2, 48, 5), 20 * 16, 140 * 16)
        elif kind == "width":
            for x in (11, 18, 25, 32, 39):
                p.drawLine(QPointF(x, 10), QPointF(x + 1.5, 28))
        else:
            _box(p, rect, QColor("#ece6dc"), WOOD_EDGE, 1.2)
    return draw


def _carton(p: QPainter, rect: QRectF) -> None:
    _box(p, rect, QColor("#d7b98a"), QColor("#8a6a3c"), 1.1)


def _pack_method(kind: str) -> Callable[[QPainter], None]:
    """How the parts are packed: one box, so many boxes, boxes within the size and weight limits."""
    def draw(p: QPainter) -> None:
        if kind == "single":
            _carton(p, QRectF(10, 8, 32, 26))
            for y in (12, 17, 22, 27):
                _bar(p, (13, y), (39, y), WOOD_EDGE, 1.6)
        elif kind == "count":
            for x in (4, 19, 34):
                _carton(p, QRectF(x, 12, 13, 20))
            _dot(p, 10.5, 22, 2.0, ACCENT)
            _dot(p, 25.5, 22, 2.0, ACCENT)
            _dot(p, 40.5, 22, 2.0, ACCENT)
        elif kind == "weight":                          # November 2026: a box and a weight beside it
            _carton(p, QRectF(4, 12, 22, 22))
            p.setPen(_pen(QColor("#2f3a44"), 1.8))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawArc(QRectF(33, 9, 10, 11), 0, 180 * 16)
            _poly(p, [(32, 16), (44, 16), (47, 34), (29, 34)], QColor("#5b6670"), QColor("#2f3a44"), 1.0)
        else:
            _carton(p, QRectF(6, 14, 18, 18))
            _carton(p, QRectF(27, 18, 18, 14))
            p.setPen(_pen(ORANGE, 1.2, True))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(QRectF(3, 9, 46, 26))
    return draw


def _pack_opening(kind: str) -> Callable[[QPainter], None]:
    """A long box and the face it closes on: its large top like a lid, its small end, or whichever takes the least
    cardboard."""
    def draw(p: QPainter) -> None:
        top = [(8, 14), (36, 14), (44, 8), (16, 8)]
        front = QRectF(8, 14, 28, 18)
        side = [(36, 14), (44, 8), (44, 26), (36, 32)]
        _poly(p, top, QColor("#e6cfa6"), QColor("#8a6a3c"), 1.0)
        _box(p, front, QColor("#d7b98a"), QColor("#8a6a3c"), 1.0)
        _poly(p, side, QColor("#c9a774"), QColor("#8a6a3c"), 1.0)
        if kind == "top":
            _poly(p, top, QColor(32, 93, 144, 120), ACCENT, 1.4)
        elif kind == "end":
            _poly(p, side, QColor(32, 93, 144, 120), ACCENT, 1.4)
        else:
            p.setPen(_pen(ORANGE, 1.4))
            for a, b in (((4, 3), (4, 11)), ((0, 7), (8, 7)), ((1.2, 4.2), (6.8, 9.8)), ((6.8, 4.2), (1.2, 9.8))):
                p.drawLine(QPointF(a[0] + 2, a[1]), QPointF(b[0] + 2, b[1]))
    return draw


# ---------------------------------------------------------------------------------------------- Formniture
def _door_shape(shape: str, bottom: bool = False) -> Callable[[QPainter], None]:
    """A door and its design line: flat at the top, an arch, or a cathedral (shoulders under the arch); the bottom's
    is the same upside down."""
    def draw(p: QPainter) -> None:
        if bottom:
            p.translate(0, 38)
            p.scale(1, -1)
        _box(p, QRectF(13, 2, 26, 34), FRONT, INK, 1.2)
        from mobilya.ui.qt import QPainterPath
        path = QPainterPath()
        path.moveTo(18, 31)
        if shape == "flat":
            path.lineTo(18, 7)
            path.lineTo(34, 7)
        elif shape == "arch":
            path.lineTo(18, 12)
            path.quadTo(26, 2, 34, 12)
        elif shape == "inverse":               # December 2026: dipping into the panel
            path.lineTo(18, 7)
            path.quadTo(26, 15, 34, 7)
        else:
            path.lineTo(18, 13)
            path.quadTo(18, 10, 21, 10)
            path.quadTo(26, 2, 31, 10)
            path.quadTo(34, 10, 34, 13)
        path.lineTo(34, 31)
        path.closeSubpath()
        p.setPen(_pen(ACCENT, 1.4))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
    return draw


def _corner_style(style: str) -> Callable[[QPainter], None]:
    """December 2026: the corner of a door's design line: rounded, coved, chamfered or stepped."""
    def draw(p: QPainter) -> None:
        _box(p, QRectF(8, 4, 36, 32), FRONT, INK, 1.2)
        from mobilya.ui.qt import QPainterPath
        path = QPainterPath()
        path.moveTo(14, 36)
        if style == "round":
            path.lineTo(14, 20)
            path.quadTo(14, 10, 24, 10)
        elif style == "cove":
            path.lineTo(14, 20)
            path.quadTo(24, 20, 24, 10)
        elif style == "chamfer":
            path.lineTo(14, 20)
            path.lineTo(24, 10)
        else:
            path.lineTo(14, 18)
            path.lineTo(22, 18)
            path.lineTo(22, 10)
        path.lineTo(44, 10)
        p.setPen(_pen(ACCENT, 1.4))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
    return draw


def _edge_profile(kind: str) -> Callable[[QPainter], None]:
    """A door's edge in section: square, chamfered, rounded over, or a cove."""
    def draw(p: QPainter) -> None:
        from mobilya.ui.qt import QPainterPath
        path = QPainterPath()
        path.moveTo(6, 30)
        path.lineTo(6, 12)
        if kind == "chamfer":
            path.lineTo(36, 12)
            path.lineTo(44, 20)
        elif kind == "roundover":
            path.lineTo(36, 12)
            path.quadTo(44, 12, 44, 20)
        elif kind == "cove":
            path.lineTo(36, 12)
            path.quadTo(36, 20, 44, 20)
        else:
            path.lineTo(44, 12)
        path.lineTo(44, 30)
        path.closeSubpath()
        p.setPen(_pen(INK, 1.2))
        p.setBrush(FRONT)
        p.drawPath(path)
        if kind:
            p.setPen(_pen(ORANGE, 1.4))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(41, 15), 6, 6)
    return draw


def _groove_dir(direction: str) -> Callable[[QPainter], None]:
    def draw(p: QPainter) -> None:
        r = _front(p)
        p.setPen(_pen(INK, 1.0))
        if direction == "v":
            for x in (r.left() + 6, r.center().x(), r.right() - 6):
                p.drawLine(QPointF(x, r.top() + 3), QPointF(x, r.bottom() - 3))
        else:
            for y in (r.top() + 8, r.center().y(), r.bottom() - 8):
                p.drawLine(QPointF(r.left() + 3, y), QPointF(r.right() - 3, y))
    return draw


def _motif_fit(kind: str) -> Callable[[QPainter], None]:
    """A pattern in its panel: as large as fits (its shape kept), stretched to fill it, or its own size."""
    def draw(p: QPainter) -> None:
        panel = QRectF(13, 3, 26, 32)
        _box(p, panel, FRONT, INK, 1.2)
        inner = panel.adjusted(3, 3, -3, -3)
        if kind == "contain":
            ellipse = QRectF(inner.left(), inner.center().y() - inner.width() / 2, inner.width(), inner.width())
        elif kind == "stretch":
            ellipse = inner
        else:
            ellipse = QRectF(inner.center().x() - 5, inner.center().y() - 5, 10, 10)
        p.setPen(_pen(ACCENT, 1.4))
        p.setBrush(QColor(32, 93, 144, 50))
        p.drawEllipse(ellipse)
    return draw


def _motif_dir(direction: str) -> Callable[[QPainter], None]:
    def draw(p: QPainter) -> None:
        _front(p, QRectF(11, 3, 30, 32))
        p.setPen(_pen(ACCENT, 1.4))
        p.setBrush(QColor(32, 93, 144, 50))
        centres = ((26, 12), (26, 26)) if direction == "v" else ((19.5, 19), (32.5, 19))
        for x, y in centres:
            p.drawEllipse(QPointF(x, y), 5, 5)
    return draw


# ---------------------------------------------------------------------------------------------- the interior window
RED = QColor("#c2412d")


def _cross(p: QPainter, x: float, y: float, size: float = 5.0) -> None:
    p.setPen(_pen(RED, 2.2))
    p.drawLine(QPointF(x - size, y - size), QPointF(x + size, y + size))
    p.drawLine(QPointF(x - size, y + size), QPointF(x + size, y - size))


def _door_box(p: QPainter, rect: QRectF, knob: str = "right", fill: QColor = FRONT) -> None:
    _box(p, rect, fill, INK, 1.1)
    if knob:
        x = rect.right() - 2.5 if knob == "right" else rect.left() + 2.5
        _bar(p, (x, rect.center().y() - 2.5), (x, rect.center().y() + 2.5), INK, 1.4)


def _tool(kind: str) -> Callable[[QPainter], None]:
    """The interior window's tools: what each does to the chosen spaces."""
    def draw(p: QPainter) -> None:
        if kind in ("shelves", "uprights", "merge", "parent"):
            inner = _space(p)
            if kind == "shelves":
                for y in (14, 23.5):
                    _box(p, QRectF(inner.left(), y - 1.2, inner.width(), 2.4), ACCENT, ACCENT, 0.8)
            elif kind == "uprights":
                for x in (21, 31):
                    _box(p, QRectF(x - 1.2, inner.top(), 2.4, inner.height()), ACCENT, ACCENT, 0.8)
            elif kind == "merge":
                p.setPen(_pen(ORANGE, 1.2, True))
                p.drawLine(QPointF(26, inner.top()), QPointF(26, inner.bottom()))
                for x, d in ((15, 1), (37, -1)):
                    _bar(p, (x, 19), (x + 6 * d, 19), ACCENT, 1.6)
                    _bar(p, (x + 6 * d, 19), (x + 3.5 * d, 16.5), ACCENT, 1.6)
                    _bar(p, (x + 6 * d, 19), (x + 3.5 * d, 21.5), ACCENT, 1.6)
            else:
                _box(p, QRectF(19, 13, 14, 12), QColor(242, 164, 107, 160), INK, 0.9)
                p.setPen(_pen(ORANGE, 1.4, True))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRect(inner.adjusted(1.5, 1.5, -1.5, -1.5))
            return
        if kind in ("drawer", "rail", "basket", "trouser"):
            _gap(kind)(p)
            return
        if kind == "out":
            _gap("drawer")(p)
            _cross(p, 26, 13)
            return
        _box(p, QRectF(8, 2, 36, 34), WOOD, WOOD_EDGE, 1.2)
        if kind == "door":
            _door_box(p, QRectF(11, 5, 30, 28))
        elif kind == "each":
            _door_box(p, QRectF(11, 5, 30, 13.5))
            _door_box(p, QRectF(11, 19.5, 30, 13.5))
        elif kind == "pair":
            _door_box(p, QRectF(11, 5, 14.8, 28), "right")
            _door_box(p, QRectF(26.2, 5, 14.8, 28), "left")
        elif kind == "single":
            _door_box(p, QRectF(11, 5, 30, 28))
            p.setPen(_pen(ORANGE, 1.1, True))
            p.drawLine(QPointF(26, 6), QPointF(26, 32))
        elif kind == "merge_doors":
            _door_box(p, QRectF(11, 5, 30, 28))
            p.setPen(_pen(ORANGE, 1.1, True))
            p.drawLine(QPointF(12, 19), QPointF(40, 19))
            _bar(p, (26, 10), (26, 16), ACCENT, 1.5)
            _bar(p, (26, 28), (26, 22), ACCENT, 1.5)
        elif kind == "split":
            _door_box(p, QRectF(11, 5, 30, 13.5))
            _door_box(p, QRectF(11, 19.5, 30, 13.5))
            _bar(p, (5, 19), (47, 19), ORANGE, 1.4)
        elif kind == "rows":
            for y in (5, 19.5):
                _door_box(p, QRectF(11, y, 30, 13.5))
            p.setPen(_pen(WOOD_EDGE, 1.0, True))
            p.drawLine(QPointF(26, 3), QPointF(26, 35))
            _bar(p, (5, 19), (47, 19), ORANGE, 1.4)
        elif kind == "columns":
            _door_box(p, QRectF(11, 5, 14.5, 28), "right")
            _door_box(p, QRectF(26.5, 5, 14.5, 28), "right")
            _bar(p, (26, 1), (26, 37), ORANGE, 1.4)
        elif kind == "remove":
            _door_box(p, QRectF(11, 5, 30, 28), "", QColor(221, 227, 234, 120))
            _cross(p, 26, 19, 6)
    return draw


TOOL_WORDS = {"shelves": "tool|Split across", "uprights": "tool|Split up", "merge": "tool|Merge",
              "parent": "tool|The one around", "door": "tool|One door", "each": "tool|One on each",
              "pair": "tool|Two leaves", "single": "tool|One leaf", "merge_doors": "tool|Merge doors",
              "split": "tool|Into its gaps", "rows": "tool|Into rows", "columns": "tool|Into bays",
              "remove": "tool|Door off", "drawer": "Drawer", "rail": "gap|Rail", "basket": "gap|Basket",
              "trouser": "Trouser rack", "out": "tool|Take out"}
SHORT.update({("tool", kind): word for kind, word in TOOL_WORDS.items()})
# November 2026: what goes into a clicked space of a cabinet on the bound part page (ui/space_card.py).
SPACE_FILLS = {"shelf": "shelves", "upright": "uprights", "drawer": "drawer", "door": "door"}
SHORT.update({("space_fill", "shelf"): "Shelf", ("space_fill", "upright"): "Partition",
              ("space_fill", "drawer"): "Drawer", ("space_fill", "door"): "part|Door"})


def finish_icon(finish: str) -> QIcon:
    """A leg's or a handle's colour as a sample tile (``domain.legs.FINISHES``): metals shine, woods show a grain."""
    from mobilya.domain.legs import FINISHES, METALS
    colour = QColor.fromRgbF(*FINISHES[finish].rgb) if finish in FINISHES else QColor("#cccccc")

    def draw(p: QPainter) -> None:
        from mobilya.ui.qt import QLinearGradient
        rect = QRectF(12, 5, 28, 28)
        fill: Any = colour
        if finish in METALS:
            fill = QLinearGradient(rect.topLeft(), rect.bottomRight())
            fill.setColorAt(0.0, colour.lighter(135))
            fill.setColorAt(0.45, colour)
            fill.setColorAt(0.55, colour.lighter(120))
            fill.setColorAt(1.0, colour.darker(135))
        p.setPen(_pen(QColor("#7d8a99"), 1.0))
        p.setBrush(fill)
        p.drawRoundedRect(rect, 6, 6)
        if finish in ("oak", "walnut", "beech"):
            p.setPen(_pen(colour.darker(125), 0.9))
            p.setBrush(Qt.BrushStyle.NoBrush)
            for y in (11, 17, 23, 28):
                p.drawArc(QRectF(10, y - 3, 32, 7), 20 * 16, 140 * 16)
    width, height = SIZE
    pixmap = QPixmap(width * 2, height * 2)
    pixmap.setDevicePixelRatio(2.0)
    pixmap.fill(QColor(0, 0, 0, 0))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    draw(painter)
    painter.end()
    pixmap = _trimmed(pixmap)
    result = QIcon(pixmap)
    result.addPixmap(pixmap, QIcon.Mode.Selected)
    result.addPixmap(pixmap, QIcon.Mode.Active)
    return result


DRAWINGS: dict[tuple[str, Any], Callable[[QPainter], None]] = {
    **{("body", kind): _body(kind) for kind in ("carcass", "table", "bed")},
    **{("corner_type", kind): _corner(kind) for kind in ("none", "l_shape", "blind")},
    **{("corner_side", side): _corner_side(side) for side in ("left", "right")},
    **{("corner_fitting", kind): _fitting(kind) for kind in ("none", "carousel", "magic")},
    **{("back_type", kind): _back(kind) for kind in ("surface", "groove", "rabbet", "none", "bare")},
    **{("back_split", kind): _split(kind) for kind in ("none", "count", "every", "bays", "sizes")},
    **{("back_split_axis", kind): _axis(kind) for kind in ("width", "height")},
    **{("base_kind", kind): _base(kind) for kind in ("none", "plinth", "legs", "plinth_legs")},
    **{("niche_front", kind): _niche(kind) for kind in ("open", "door")},
    **{("connector", kind): _joint(kind) for kind in ("minifix", "confirmat", "dowel", "pocket", "angle", "cabineo",
                                                      "own", "none")},
    ("angle_type", "plastic"): _joint("angle", QColor("#f2f2ee")), ("angle_type", "zamak"): _joint("angle"),
    **{("runner_mount", mount): _runner(mount) for mount in ("side", "under", "box")},
    **{("tool", kind): _tool(kind) for kind in TOOL_WORDS},
    **{("space_fill", kind): _tool(tool) for kind, tool in SPACE_FILLS.items()},
    **{("grain", kind): _grain(kind) for kind in ("length", "width", "none")},
    **{("pack_method", kind): _pack_method(kind) for kind in ("single", "count", "limits", "weight")},
    **{("pack_opening", kind): _pack_opening(kind) for kind in ("auto", "top", "end")},
    **{("door_shape", shape): _door_shape(shape) for shape in ("flat", "arch", "cathedral", "inverse")},
    **{("door_shape_bottom", shape): _door_shape(shape, True) for shape in ("flat", "arch", "cathedral", "inverse")},
    **{("corner_style", style): _corner_style(style) for style in ("round", "cove", "chamfer", "step")},
    **{("edge_profile", kind): _edge_profile(kind) for kind in ("", "chamfer", "roundover", "cove")},
    **{("groove_dir", direction): _groove_dir(direction) for direction in ("v", "h")},
    **{("motif_fit", kind): _motif_fit(kind) for kind in ("contain", "stretch", "fixed")},
    **{("motif_dir", direction): _motif_dir(direction) for direction in ("v", "h")},
    **{("board_kind", kind): _board_kind(kind) for kind in ("shelf", "partition", "divider")},
    **{("placing", kind): _placing(kind) for kind in ("spread", "face", "repeat")},
    **{("plane_align", where): _plane_align(where) for where in ("above", "centre", "below")},
    **{("bound_end", kind): _bound_end(kind) for kind in ("face", "size")},
    **{("room_shape", shape): _room(shape) for shape in ("single", "l", "u", "galley", "closed")},
    **{("appliance_place", where): _appliance_place(where) for where in ("base", "tall", "wall", "slot", "worktop")},
    **{("room_door_hinge", side): _room_door(side, "in") for side in ("left", "right")},
    **{("room_door_swing", swing): _room_door("left", swing) for swing in ("in", "out")},
    **{("plan_mode", mode): _plan_mode(mode) for mode in ("smart", "modules")},
    **{("free_kind", kind): _free_run(kind) for kind in ("island", "peninsula")},
    **{("free_seating", stools): _seating(stools) for stools in (True, False)},
    **{("solid_kind", kind): _solid_kind(kind) for kind in ("table", "coffee_table", "bench", "chair", "trestle")},
    **{("leg_shape", shape): _solid_leg(shape) for shape in ("square", "tapered", "turned")},
    **{("stretchers", kind): _stretchers(kind) for kind in ("none", "sides", "h", "box")},
    **{("top_fixing", kind): _top_fixing(kind) for kind in ("figure8", "buttons")},
    **{("back_style", kind): _chair_back(kind) for kind in ("slats", "rails")},
    **{("solid_joint", kind): _solid_joint(kind) for kind in ("mortise_tenon", "dowel", "bridle")},
    **{("tenon_style", kind): _tenon_style(kind) for kind in ("blind", "mitred")},
    **{("stretcher_tenon", kind): _through(kind) for kind in ("blind", "through", "wedged", "tusk")},
    **{("shelf_support", kind): _support(kind) for kind in ("pins", "rafix", "hidden", "fixed", "none")},
    **{("gap_kind", kind): _gap(kind) for kind in ("drawer", "rail", "basket", "trouser")},
    **{("drawer_shelves", kind): _between(kind) for kind in ("fixed", "none")},
    **{("door_leaves", count): _leaves(count) for count in (1, 2)},
    **{("corner_doors", count): _corner_doors(count) for count in (0, 2)},
    **{("frame_joint", kind): _frame_joint(kind) for kind in ("butt", "mitre")},
    **{("sliding_pull", kind): _sliding_pull(kind) for kind in ("flush", "none")},
    **{("cutout", kind): _cutout(kind) for kind in ("none", "sink", "hob")},
    **{("cutout_shape", shape): _cutout_shape(shape) for shape in ("rect", "round", "ellipse")},
    **{("run_wall", kind): _run_wall(kind) for kind in ("this", "other")},
    **{("rotation", angle): _rotation(angle) for angle in (0, 90, 180, 270)},
    **{("box_height", key): _box_rails(count) for key, count in (("none", 0), ("single", 1), ("double", 2))},
    ("box_colour", "white"): _swatch("#f4f4f2"), ("box_colour", "grey"): _swatch("#8e939a"),
    ("cabineo_colour", "white"): _swatch("#f4f4f2"), ("cabineo_colour", "black"): _swatch("#26282b"),
    ("door_system", "hinged"): _hinged("left"), ("door_system", "sliding"): _sliding,
    **{("hinge_side", side): _hinged(side) for side in ("left", "right", "top", "bottom")},
    **{("door_overlay", kind): _overlay(kind) for kind in ("full", "half", "inset")},
    **{("fit", kind): _overlay(kind) for kind in ("overlay", "inset")},
    **{("door_style", kind): _style(kind) for kind in ("slab", "framed")},
    **{("style", kind): _style(kind) for kind in ("slab", "framed", "glass")},
    **{("front_design", kind): _design(kind) for kind in ("none", "shaker", "grooves", "finger")},
    **{("drawer_mode", kind): _drawers(kind) for kind in ("auto", "fixed", "each")},
    **{("drawer_position", where): _drawer_place(where) for where in ("bottom", "top")},
    **{("drawer_bottom", kind): _bottom(kind) for kind in ("nailed", "groove", "rabbet")},
    **{("handle_type", kind): _handle(kind) for kind in ("bar", "knob", "profile", "push", "gola")},
    **{("handle", kind): _handle(kind) for kind in ("bar", "knob", "none")},
    **{("handle_align", where): _align(where) for where in ("top", "centre", "bottom", "auto")},
    **{("sliding_carrier", where): _carrier(where) for where in ("top", "bottom")},
    **{("hinge_arm", kind): _overlay(kind) for kind in ("full", "half", "inset")},
}
