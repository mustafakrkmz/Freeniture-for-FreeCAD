"""Cutters by their shape: a design names a tool by a short code, so it means the same cutter on every machine.

* ``E<d>``: an end mill (düz freze) of diameter d: a flat bottom and straight sides;
* ``B<d>``: a ball nose (küre uç) of diameter d: a round bottom;
* ``V<a>x<d>``: a V cutter (V-bıçak) of angle a (degrees, between its cutting edges) and diameter d; ``V90`` is
  ``V90x32``.

* a name (``"Ogee 38"``): a profile cutter of the workshop's cutter library (Freeniture's Cutter Manager, any edge
  drawn or read from a DXF); ``register`` makes the library's profile cutters known here (kind ``P``, its edge).

The machine's own tool number, speeds and name for a code belong to the workshop's tool table
(``mobilya.services.cutters``), not to the design. ``profile`` is the cutting edge from the tip outwards as (r, h): r from the
tool's axis, h up from its tip; ``section`` is what one straight pass removes, seen along the pass. Pure Python.
"""
from dataclasses import dataclass
import math
import re

from mobilya.i18n import tr

KINDS = ("E", "B", "V", "P")
DEFAULT_V_DIAMETER = 32.0
ARC_STEPS = 8                       # a ball nose's quarter circle in this many straight pieces (sections only)
CODE = re.compile(r"\s*([EBVebv])\s*(\d+(?:[.,]\d+)?)\s*(?:[xX×]\s*(\d+(?:[.,]\d+)?))?\s*")


@dataclass(frozen=True)
class Tool:
    kind: str                       # E | B | V | P (a profile cutter of the library: its own edge)
    diameter: float
    angle: float = 0.0              # V only
    curve: tuple = ()               # P: the cutting edge ((r, h), …) from the tip up
    name: str = ""                  # P: its name in the cutter library

    @property
    def radius(self) -> float:
        return self.diameter / 2

    @property
    def code(self) -> str:
        if self.kind == "P":
            return self.name
        if self.kind == "V":
            text = f"V{_n(self.angle)}"
            return text if abs(self.diameter - DEFAULT_V_DIAMETER) < 1e-9 else f"{text}x{_n(self.diameter)}"
        return f"{self.kind}{_n(self.diameter)}"

    def cutting_height(self) -> float:
        """How deep the shaped part of the cutter reaches (deeper, an end mill or a ball nose cuts straight walls)."""
        if self.kind == "V":
            return self.radius / math.tan(math.radians(self.angle) / 2)
        if self.kind == "B":
            return self.radius
        if self.kind == "P":
            return self.curve[-1][1]
        return 0.0

    def _edge_at(self, h: float) -> float:
        """P: the edge's radius at height h above the tip."""
        curve = self.curve
        if h <= curve[0][1]:
            return curve[0][0]
        for (r0, h0), (r1, h1) in zip(curve, curve[1:]):
            if h <= h1 + 1e-12:
                return r1 if h1 - h0 < 1e-12 else r0 + (r1 - r0) * (h - h0) / (h1 - h0)
        return curve[-1][0]

    def profile(self) -> list[tuple[float, float]]:
        """The cutting edge (r, h) from the tip to the full radius."""
        if self.kind == "P":
            return [tuple(point) for point in self.curve]
        if self.kind == "E":
            return [(0.0, 0.0), (self.radius, 0.0)]
        if self.kind == "V":
            return [(0.0, 0.0), (self.radius, self.cutting_height())]
        r = self.radius
        return [(r * math.sin(math.pi / 2 * k / ARC_STEPS), r - r * math.cos(math.pi / 2 * k / ARC_STEPS))
                for k in range(ARC_STEPS + 1)]

    def half_width(self, depth: float, height: float = 0.0) -> float:
        """Half the width of the cut at ``height`` above the tip when the tip is ``depth`` deep (the surface: 0)."""
        h = depth + height
        if self.kind == "P":
            return self._edge_at(h) if h > 0 else (self.curve[0][0] if h == 0 else 0.0)
        if h <= 0:
            return 0.0 if self.kind != "E" else self.radius
        if self.kind == "E":
            return self.radius
        if self.kind == "V":
            return min(self.radius, h * math.tan(math.radians(self.angle) / 2))
        r = self.radius
        return r if h >= r else math.sqrt(max(0.0, r * r - (r - h) ** 2))

    def height_at(self, r: float) -> float:
        """The height of the cutting edge above the tip at distance r from the axis (inf outside the cutter)."""
        if r > self.radius + 1e-9:
            return math.inf
        if self.kind == "P":            # where the edge first reaches r, going up from the tip
            curve = self.curve
            if r <= curve[0][0] + 1e-12:
                return curve[0][1]
            for (r0, h0), (r1, h1) in zip(curve, curve[1:]):
                if r1 >= r - 1e-12 > r0 - 1e-12 or (r0 >= r and r1 >= r):
                    return h0 if r0 >= r else h0 + (h1 - h0) * (r - r0) / (r1 - r0)
            return math.inf
        if self.kind == "E":
            return 0.0
        if self.kind == "V":
            return r / math.tan(math.radians(self.angle) / 2)
        return self.radius - math.sqrt(max(0.0, self.radius ** 2 - r * r))

    def section(self, depth: float, above: float) -> list[tuple[float, float]]:
        """What a straight pass removes, as a closed polygon (u, w): u across the pass, w up from the surface (the
        tip at w = −depth), up to ``above`` over the surface (so the cut leaves the board cleanly)."""
        outer = self.curve[-1][0] if self.kind == "P" else self.radius
        edge = [(r, h - depth) for r, h in self.profile()] + [(outer, above + depth + 1.0)]
        half = [edge[0]]
        for (r0, w0), (r1, w1) in zip(edge, edge[1:]):
            if w1 >= above:         # the edge leaves the cut here: end it on the line ``above``
                t = (above - w0) / (w1 - w0) if w1 > w0 else 1.0
                half.append((r0 + t * (r1 - r0), above))
                break
            half.append((r1, w1))
        right = _dedupe(half)
        left = [(-r, w) for r, w in reversed(right) if r > 1e-9]
        return _dedupe(left + [p for p in right if p[0] <= 1e-9] + [p for p in right if p[0] > 1e-9])


def _dedupe(points: list) -> list:
    out = []
    for p in points:
        if not out or math.dist(out[-1], p) > 1e-6:
            out.append(p)
    if len(out) > 1 and math.dist(out[0], out[-1]) < 1e-6:
        out.pop()
    return out


def _n(value: float) -> str:
    value = round(float(value), 2)
    return str(int(value)) if value.is_integer() else f"{value:g}"


_NAMED: dict = {}                   # casefolded name -> Tool (kind P): the library's profile cutters
_LOADED: list = []                  # the library was looked up once (``register`` or the lazy fallback)
CHANGED: list = []                  # called when the named cutters change (caches of built machinings)


def register(cutters) -> None:
    """The profile cutters the designs may name (the workshop's library); the caches of built designs are cleared."""
    _NAMED.clear()
    for cutter in cutters:
        if cutter.kind == "P" and cutter.name.strip() and len(cutter.curve) >= 2:
            _NAMED[cutter.name.strip().casefold()] = cutter
    _LOADED[:] = [True]
    for hook in list(CHANGED):
        hook()


def named() -> list[Tool]:
    """The profile cutters known by name, by name."""
    return sorted(_NAMED.values(), key=lambda t: t.name.casefold())


def _load_library() -> None:
    """Once, when a design names a cutter before Freeniture registered the library: read the saved machine profile
    (a FreeCAD document recomputed on opening, before any panel)."""
    _LOADED[:] = [True]
    try:
        from mobilya.services.cutters import register as from_profile, saved_profile
        from mobilya.services.preferences import Preferences
        from mobilya.settings import Settings
        from_profile(saved_profile(Preferences(Settings.default().data_dir)))
    except Exception:           # noqa: BLE001 - no library: the name stays unknown, with the reason below
        pass


def parse(code: str) -> Tool:
    """A tool from its code; a translated ValueError when it cannot be read or has no sensible size."""
    text = str(code or "").strip().strip('"').strip()
    found = CODE.fullmatch(text)
    if not found and text and not text[0].isdigit():
        if text.casefold() not in _NAMED and not _LOADED:
            _load_library()
        if text.casefold() in _NAMED:
            return _NAMED[text.casefold()]
        if not CODE.match(text) or " " in text:
            raise ValueError(tr("The cutter library has no profile cutter called {name}: add it in the Cutter "
                                "Manager (Freeniture's machine profile) or choose another cutter.", name=text[:40]))
    if not found:
        raise ValueError(tr("A tool is written E6 (end mill 6 mm), B12 (ball nose 12 mm) or V90 (V cutter 90°, "
                            "V90x25 for a 25 mm one): {code}", code=str(code)[:20]))
    kind = found.group(1).upper()
    first = float(found.group(2).replace(",", "."))
    second = float(found.group(3).replace(",", ".")) if found.group(3) else None
    if kind == "V":
        tool = Tool("V", second if second is not None else DEFAULT_V_DIAMETER, first)
        if not 15 <= tool.angle <= 160:
            raise ValueError(tr("A V cutter's angle is 15–160°."))
    else:
        if second is not None:
            raise ValueError(tr("Only a V cutter has two numbers (its angle and diameter)."))
        tool = Tool(kind, first)
    if not 1 <= tool.diameter <= 80:
        raise ValueError(tr("A tool's diameter is 1–80 mm."))
    return tool


def kind_name(kind: str) -> str:
    return {"E": tr("End mill"), "B": tr("Ball nose"), "V": tr("V cutter"), "P": tr("Profile cutter")}[kind]


def describe(tool: Tool) -> str:
    """"V cutter 90° Ø32", "End mill Ø12", "Profile cutter Ogee 38 Ø38"."""
    if tool.kind == "P":
        return f"{kind_name('P')} {tool.name} Ø{_n(tool.diameter)}"
    if tool.kind == "V":
        return tr("V cutter {angle}° Ø{diameter}", angle=_n(tool.angle), diameter=_n(tool.diameter))
    return f"{kind_name(tool.kind)} Ø{_n(tool.diameter)}"


__all__ = ["CHANGED", "KINDS", "Tool", "describe", "kind_name", "named", "parse", "register"]
