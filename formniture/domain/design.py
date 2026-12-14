"""A door design: its frame, the shape of its line and the passes of the tools, in one short text.

The design line is the inner edge of the frame: ``frame`` in from the sides, ``frame_top`` from the top and
``frame_bottom`` from the bottom of the door. At the top (and the bottom) it is ``flat``, an ``arch`` rising ``rise``
in the middle, or a ``cathedral`` (the arch between two shoulders of radius ``shoulder``); its flat corners may be
rounded (``corner``). December 2026: the top or the bottom may also be an ``inverse`` arch (ters kemer: from the
frame's corners it dips ``rise`` into the panel in the middle), and the flat corners have a style
(``corner_style``): ``round`` (as before), ``cove`` (a quarter circle cut into the panel about the corner), ``chamfer``
or ``step`` (a square notch), ``corner`` their size. Every pass follows a line ``offset`` from the design line (> 0 inwards, < 0 outwards):

* ``line``: the tool runs along the line (a V groove, a ball-nose bead, a slot); ``sharp`` lifts a V cutter out of the
  corners so they come out square (köşe keskinleştirme);
* ``pocket``: the inside of the line is lowered to ``depth`` (göbek boşaltma);
* ``grooves``: straight grooves inside the line, vertical (``dir=v``) or across (``dir=h``), ``pitch`` apart or
  ``count`` of them; ``through`` runs them off the door's edges (lambri);
* ``cutout``: the inside of the line is cut out (a glass opening); a ``pocket`` on face B outside it is the rebate;
* ``motif``: the tool follows the workshop's own drawing (``motifs``) placed inside the line: ``pattern`` its name,
  ``fit`` contain | stretch | fixed, ``margin`` from the line, ``copies`` of it ``gap`` apart along ``dir``.

November 2026: a ``line`` is repeated ``repeat`` times ``step`` apart (> 0 inwards, < 0 outwards; ``both``: the
copies on both sides of it), the frames of a frame design one inside the other; a copy that would not fit the door
(it vanishes inside or runs off the door) is left out.

``face`` A is the front of the door, B its back (seen through the door, so a design reads the same on both). The
outer edges of the front may carry a profile (``edge=roundover:3``, also ``chamfer`` and ``cove``: Freeniture's own
edge profiles).

Text form, the header first, one pass per ``;``::

    design name="Kemerli" frame=70 top=arch rise=80; line tool=V90 depth=5 sharp; pocket tool=E12 depth=5

A value with a space is written in quotes. ``normalise`` reads a text and writes it back in its one form: the part
exception's parser. Pure Python.
"""
from dataclasses import dataclass, field, replace
import math
import shlex

from mobilya.i18n import tr
from . import tools as tool_codes

SHAPES = ("flat", "arch", "cathedral", "inverse")
CORNER_STYLES = ("round", "cove", "chamfer", "step")
PASS_KINDS = ("line", "pocket", "grooves", "cutout", "motif")
FITS = ("contain", "stretch", "fixed")
MAX_REPEAT = 30
FACES = ("A", "B")
EDGE_KINDS = ("chamfer", "roundover", "cove")
DIRECTIONS = ("v", "h")
MAX_PASSES = 12
MAX_TEXT = 2000
MAX_NAME = 60
MAX_SIZE = 3000.0


@dataclass(frozen=True)
class Pass:
    kind: str                       # line | pocket | grooves | cutout
    tool: str = "E6"                # a tool code (``tools.parse``)
    depth: float = 3.0
    offset: float = 0.0
    face: str = "A"
    sharp: bool = False             # line: square corners with a V cutter
    dir: str = "v"                  # grooves: v (vertical) | h (across)
    pitch: float = 100.0            # grooves: the distance between them
    count: int = 0                  # grooves: this many (0: as many as the pitch gives)
    through: bool = False           # grooves: off the door's edges
    repeat: int = 1                 # line: this many lines (November 2026) …
    step: float = 0.0               # … this far apart (> 0 inwards, < 0 outwards)
    both: bool = False              # … on both sides of the first one
    pattern: str = ""               # motif: the workshop's drawing by its name
    fit: str = "contain"            # motif: contain | stretch | fixed
    margin: float = 0.0             # motif: from its line
    copies: int = 1                 # motif: this many …
    gap: float = 0.0                # … this far apart (along ``dir``)

    def text(self) -> str:
        words = [self.kind]
        if self.offset:
            words.append(f"offset={_n(self.offset)}")
        words.append(f'tool="{self.tool}"' if not tool_codes.CODE.fullmatch(self.tool) else f"tool={self.tool}")
        if self.kind != "cutout":
            words.append(f"depth={_n(self.depth)}")
        if self.face != "A":
            words.append(f"face={self.face}")
        if self.kind == "line" and self.sharp:
            words.append("sharp")
        if self.kind == "grooves":
            if self.dir != "v":
                words.append(f"dir={self.dir}")
            words.append(f"count={self.count}" if self.count else f"pitch={_n(self.pitch)}")
            if self.through:
                words.append("through")
        if self.kind == "line" and self.repeat > 1:
            words += [f"repeat={self.repeat}", f"step={_n(self.step)}"] + (["both"] if self.both else [])
        if self.kind == "motif":
            words.append(f"pattern={_quote(self.pattern)}")
            if self.fit != "contain":
                words.append(f"fit={self.fit}")
            if self.margin:
                words.append(f"margin={_n(self.margin)}")
            if self.copies != 1:
                words += [f"copies={self.copies}", f"gap={_n(self.gap)}"]
                if self.dir != "v":
                    words.append(f"dir={self.dir}")
        return " ".join(words)


@dataclass(frozen=True)
class Design:
    name: str = ""
    frame: float = 70.0
    frame_top: float | None = None          # None: as the sides
    frame_bottom: float | None = None
    top: str = "flat"
    rise: float = 0.0
    shoulder: float = 0.0
    bottom: str = "flat"
    bottom_rise: float = 0.0
    bottom_shoulder: float = 0.0
    corner: float = 0.0
    corner_style: str = "round"             # round | cove | chamfer | step (December 2026)
    edge: str = ""                          # "" | "roundover:3" | "chamfer:2" | "cove:6"
    passes: tuple = field(default_factory=tuple)

    @property
    def top_frame(self) -> float:
        return self.frame if self.frame_top is None else self.frame_top

    @property
    def bottom_frame(self) -> float:
        return self.frame if self.frame_bottom is None else self.frame_bottom

    def edge_profile(self) -> tuple[str, float] | None:
        if not self.edge:
            return None
        kind, _, size = self.edge.partition(":")
        return kind, float(size)

    def text(self) -> str:
        words = ["design"]
        if self.name:
            words.append(f"name={_quote(self.name)}")
        words.append(f"frame={_n(self.frame)}")
        if self.frame_top is not None:
            words.append(f"frame_top={_n(self.frame_top)}")
        if self.frame_bottom is not None:
            words.append(f"frame_bottom={_n(self.frame_bottom)}")
        for prefix, shape, rise, shoulder in (("", self.top, self.rise, self.shoulder),
                                              ("bottom_", self.bottom, self.bottom_rise, self.bottom_shoulder)):
            if shape != "flat":
                words.append(f"{'bottom' if prefix else 'top'}={shape}")
                words.append(f"{prefix}rise={_n(rise)}")
                if shape == "cathedral":
                    words.append(f"{prefix}shoulder={_n(shoulder)}")
        if self.corner:
            words.append(f"corner={_n(self.corner)}")
        if self.corner_style != "round":
            words.append(f"corner_style={self.corner_style}")
        if self.edge:
            words.append(f"edge={self.edge}")
        return "; ".join([" ".join(words)] + [p.text() for p in self.passes])


def _n(value: float) -> str:
    value = round(float(value), 2)
    return str(int(value)) if value.is_integer() else f"{value:g}"


def _quote(text: str) -> str:
    return text if text and not any(c.isspace() or c in "\"';=" for c in text) else '"' + text.replace('"', "'") + '"'


# ------------------------------------------------------------------------------------------------ reading
def _bad(text: str) -> ValueError:
    return ValueError(tr("A design cannot be read: {item}", item=text[:80]))


def _number(name: str, value: str, item: str) -> float:
    try:
        number = float(value.replace(",", "."))
    except ValueError:
        raise _bad(item) from None
    if not math.isfinite(number):
        raise _bad(item)
    return round(number, 2)


def _words(item: str) -> list[str]:
    try:
        return shlex.split(item, posix=True)
    except ValueError:
        raise _bad(item) from None


def _split(text: str) -> list[str]:
    """The items between ``;`` outside quotes."""
    items, current, quoted = [], [], False
    for char in text:
        if char == '"':
            quoted = not quoted
        if char == ";" and not quoted:
            items.append("".join(current))
            current = []
            continue
        current.append(char)
    items.append("".join(current))
    return [item.strip() for item in items if item.strip()]


HEADER_NUMBERS = ("frame", "frame_top", "frame_bottom", "rise", "shoulder", "bottom_rise", "bottom_shoulder", "corner")
PASS_NUMBERS = ("depth", "offset", "pitch", "step", "margin", "gap")
PASS_FLAGS = ("sharp", "through", "both")
PASS_COUNTS = ("count", "repeat", "copies")


def parse(text: str) -> Design:
    """A design from its text; a translated ValueError when it cannot be read or a value is out of range."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError(tr("A design is empty."))
    if len(text) > MAX_TEXT:
        raise ValueError(tr("A design is longer than {count} characters.", count=MAX_TEXT))
    items = _split(text)
    head = _words(items[0])
    if not head or head[0] != "design":
        raise ValueError(tr("A design starts with the word design: {item}", item=text[:60]))
    values: dict = {}
    for word in head[1:]:
        name, separator, value = word.partition("=")
        if not separator or name in values:
            raise _bad(items[0])
        if name in HEADER_NUMBERS:
            values[name] = _number(name, value, items[0])
        elif name in ("top", "bottom"):
            values[name] = value.lower()
        elif name == "name":
            values[name] = value.strip()
        elif name in ("edge", "corner_style"):
            values[name] = value.lower()
        else:
            raise _bad(items[0])
    passes = []
    for item in items[1:]:
        words = _words(item)
        if not words or words[0] not in PASS_KINDS:
            raise ValueError(tr("A pass is line, pocket, grooves, cutout or motif: {item}", item=item[:60]))
        found: dict = {"kind": words[0]}
        for word in words[1:]:
            name, separator, value = word.partition("=")
            if not separator:
                if word not in PASS_FLAGS or word in found:
                    raise _bad(item)
                found[word] = True
                continue
            if name in found:
                raise _bad(item)
            if name in PASS_NUMBERS:
                found[name] = _number(name, value, item)
            elif name in PASS_COUNTS:
                number = _number(name, value, item)
                if not number.is_integer():
                    raise _bad(item)
                found[name] = int(number)
            elif name == "pattern":
                found[name] = value.strip()
            elif name == "fit":
                found[name] = value.lower()
            elif name == "tool":
                found[name] = tool_codes.parse(value).code
            elif name in ("face", "dir"):
                found[name] = value.upper() if name == "face" else value.lower()
            else:
                raise _bad(item)
        passes.append(Pass(**found))
    design = Design(**values, passes=tuple(passes))
    check(design)
    return design


def check(design: Design) -> None:
    """The values on their own (whether they fit a door is ``build``'s question)."""
    if len(design.name) > MAX_NAME:
        raise ValueError(tr("A design's name has at most {count} characters.", count=MAX_NAME))
    for name in HEADER_NUMBERS:
        value = getattr(design, name)
        if value is not None and not 0 <= value <= MAX_SIZE:
            raise ValueError(tr("{name} of a design is 0–{high} mm.", name=name, high=_n(MAX_SIZE)))
    for shape in (design.top, design.bottom):
        if shape not in SHAPES:
            raise ValueError(tr("The top and the bottom of a design are flat, arch, cathedral or inverse."))
    if design.corner_style not in CORNER_STYLES:
        raise ValueError(tr("The corners of a design are round, cove, chamfer or step."))
    if design.corner_style != "round" and not design.corner:
        raise ValueError(tr("A corner style needs the corner's size (corner=…)."))
    for shape, rise, shoulder in ((design.top, design.rise, design.shoulder),
                                  (design.bottom, design.bottom_rise, design.bottom_shoulder)):
        if shape != "flat" and rise <= 0:
            raise ValueError(tr("An arch needs its rise (how high it climbs in the middle)."))
        if shape == "cathedral" and not 0 < shoulder < rise:
            raise ValueError(tr("A cathedral's shoulders are larger than 0 and smaller than its rise."))
    if design.edge:
        kind, _, size = design.edge.partition(":")
        try:
            number = float(size)
        except ValueError:
            number = -1.0
        if kind not in EDGE_KINDS or not 0 < number <= 20:
            raise ValueError(tr("The edge profile is chamfer, roundover or cove with its size (1–20 mm): "
                                "roundover:3."))
    if len(design.passes) > MAX_PASSES:
        raise ValueError(tr("A design has at most {count} passes.", count=MAX_PASSES))
    for p in design.passes:
        tool = tool_codes.parse(p.tool)
        if p.face not in FACES:
            raise ValueError(tr("A pass is on face A (the front) or B (the back)."))
        if p.kind != "cutout" and not 0 < p.depth <= 60:
            raise ValueError(tr("A pass needs a depth (up to 60 mm)."))
        if not -MAX_SIZE <= p.offset <= MAX_SIZE:
            raise ValueError(tr("A pass is at most {high} mm from the design line.", high=_n(MAX_SIZE)))
        if p.sharp and (p.kind != "line" or tool.kind != "V"):
            raise ValueError(tr("Only a V cutter running along a line squares its corners."))
        if p.kind == "grooves":
            if p.dir not in DIRECTIONS:
                raise ValueError(tr("Grooves run vertically (dir=v) or across (dir=h)."))
            if p.count < 0 or p.count > 100 or (not p.count and not 5 <= p.pitch <= MAX_SIZE):
                raise ValueError(tr("Grooves need a pitch (5 mm or more) or a count (up to 100)."))
        elif p.through or p.count or (p.dir != "v" and p.kind != "motif") or p.pitch != 100.0:
            raise ValueError(tr("dir, pitch, count and through belong to grooves only."))
        if p.kind == "line":
            if not 1 <= p.repeat <= MAX_REPEAT:
                raise ValueError(tr("A line is repeated 1–{count} times.", count=MAX_REPEAT))
            if p.repeat > 1 and not 0.5 <= abs(p.step) <= MAX_SIZE:
                raise ValueError(tr("Repeated lines need a step (+ inwards, − outwards) of at least 0.5 mm."))
        elif p.repeat != 1 or p.step or p.both:
            raise ValueError(tr("repeat, step and both belong to lines only."))
        if p.kind == "line" and p.both and p.repeat < 2:
            raise ValueError(tr("Lines on both sides need at least 2 lines (repeat)."))
        if p.kind == "motif":
            if not p.pattern or len(p.pattern) > 60:
                raise ValueError(tr("A motif pass names its pattern (pattern=…)."))
            if p.fit not in FITS:
                raise ValueError(tr("A pattern is fitted contain, stretch or fixed."))
            if not 0 <= p.margin <= MAX_SIZE or not 0 <= p.gap <= MAX_SIZE:
                raise ValueError(tr("A pattern's margin and gap are 0–{high} mm.", high=_n(MAX_SIZE)))
            if not 1 <= p.copies <= 20:
                raise ValueError(tr("A pattern is placed 1–20 times."))
            if p.dir not in DIRECTIONS:
                raise ValueError(tr("Grooves run vertically (dir=v) or across (dir=h)."))
        elif p.pattern or p.fit != "contain" or p.margin or p.copies != 1 or p.gap:
            raise ValueError(tr("pattern, fit, margin, copies and gap belong to motifs only."))
        if p.kind == "cutout" and tool.kind != "E":
            raise ValueError(tr("A cut-out is cut with an end mill."))


def normalise(text) -> str:
    """The exception key's parser: the canonical text."""
    if not isinstance(text, str):
        raise ValueError(tr("A design is a text."))
    return parse(text).text()


def with_values(design: Design, **values) -> Design:
    changed = replace(design, **values)
    check(changed)
    return changed


def with_pass(design: Design, index: int, **values) -> Design:
    passes = list(design.passes)
    passes[index] = replace(passes[index], **values)
    return with_values(design, passes=tuple(passes))


def name_of(text: str) -> str:
    """The name in a design's text ("" when it has none or cannot be read)."""
    try:
        return parse(text).name
    except ValueError:
        return ""


__all__ = ["CORNER_STYLES", "DIRECTIONS", "Design", "EDGE_KINDS", "FACES", "FITS", "PASS_KINDS", "Pass", "SHAPES", "check", "name_of",
           "normalise", "parse", "with_pass", "with_values"]

