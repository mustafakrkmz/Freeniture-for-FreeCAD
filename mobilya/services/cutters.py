"""The cutter library (November 2026): every tool of the machine profile's table by its shape, for the Cutter Manager,
the Formniture door designs, the edge profiles and the machine programs.

A cutter is a solid of revolution; ``edge`` gives its cutting edge from the tip up as (r, h): r from the axis, h up
from the tip, mm. Each kind has its own edge from a few numbers (``machining.Tool``):

* end mill: flat, or with a corner radius (a bull nose); ball nose: a quarter circle; drill: a 118° point;
* V cutter and chamfer cutter: a cone of the included angle, a flat of ``tip`` at the point;
* roundover (radius R): a concave quarter circle from the pilot (``tip``) out: it rounds an edge over;
* cove (radius R): a convex quarter circle from the pilot out: it cuts a hollow into an edge;
* profile: its own drawn edge (``profile``), e.g. read from a DXF (``services.cutter_dxf``).

An edge cutter cuts an edge profile of its size with its axis outside the edge by its pilot radius and its tip that
deep below the face (``edge_placement``); the same rule holds for a V cutter of 90° making a 45° chamfer. The
Formniture designs use the end mills, ball noses and V cutters by their code (E12, B12, V90) and a profile cutter by
its name (``formniture_tool``, ``register``). ``standard_cutters`` is a starting set a workshop can add with one
click. Pure Python.
"""
from dataclasses import replace
import math

from mobilya.i18n import tr

ARC = 12                           # pieces of a quarter circle in an edge
DRILL_POINT = 118.0


def _r(tool) -> float:
    return tool.diameter / 2


def cutting_length(tool) -> float:
    """How long the cutting part is (the tool's own value, else its kind's usual one)."""
    if tool.length > 0:
        return tool.length
    radius = _r(tool)
    if tool.kind in ("vbit", "chamfer"):
        return round((radius - tool.tip / 2) / math.tan(math.radians(max(tool.angle, 1.0)) / 2), 3)
    if tool.kind in ("roundover", "cove"):
        return tool.radius
    if tool.kind == "profile" and tool.profile:
        return max(h for _, h in tool.profile)
    if tool.kind == "drill":
        return max(20.0, 6 * tool.diameter)
    return float(min(50.0, max(10.0, 2.5 * tool.diameter)))


def edge(tool) -> list[tuple[float, float]]:
    """The cutting edge ((r, h), …) from the tip (h = 0) up to the cutting length, h never falling."""
    radius = _r(tool)
    length = cutting_length(tool)
    kind = tool.kind
    points: list[tuple[float, float]] = []
    if kind == "profile":
        points = [(float(r), float(h)) for r, h in tool.profile]
    elif kind == "ballnose":
        points = [(radius * math.sin(math.pi / 2 * k / ARC), radius * (1 - math.cos(math.pi / 2 * k / ARC)))
                  for k in range(ARC + 1)]
    elif kind == "endmill" and tool.radius > 1e-9:
        corner = min(tool.radius, radius)
        points = [(0.0, 0.0)] + [(radius - corner + corner * math.sin(math.pi / 2 * k / ARC),
                                  corner * (1 - math.cos(math.pi / 2 * k / ARC))) for k in range(ARC + 1)]
    elif kind == "endmill":
        points = [(0.0, 0.0), (radius, 0.0)]
    elif kind == "drill":
        points = [(0.0, 0.0), (radius, radius / math.tan(math.radians(DRILL_POINT / 2)))]
    elif kind in ("vbit", "chamfer"):
        start = tool.tip / 2
        height = (radius - start) / math.tan(math.radians(max(tool.angle, 1.0)) / 2)
        points = ([(0.0, 0.0)] if start > 1e-9 else []) + [(start, 0.0), (radius, height)]
    elif kind == "roundover":
        pilot, size = tool.tip / 2, tool.radius
        points = [(pilot + size - math.sqrt(max(0.0, size * size - h * h)), h)
                  for h in (size * k / ARC for k in range(ARC + 1))]
    elif kind == "cove":
        pilot, size = tool.tip / 2, tool.radius
        points = [(pilot + math.sqrt(max(0.0, size * size - (size - h) ** 2)), h)
                  for h in (size * k / ARC for k in range(ARC + 1))]
        if pilot > 1e-9:
            points = [(0.0, 0.0)] + points
    if not points:
        return []
    if points[-1][1] < length - 1e-9:
        points.append((points[-1][0] if kind in ("roundover", "cove", "profile") else radius, length))
    return [(round(r, 4), round(h, 4)) for r, h in points]


def tool_problem(tool) -> str:
    """Why a tool cannot be a cutter of its kind ("" when it can)."""
    radius = _r(tool)
    if tool.kind == "endmill" and not 0 <= tool.radius <= radius + 1e-9:
        return tr("the corner radius is at most half the diameter.")
    if tool.kind in ("roundover", "cove"):
        if tool.radius <= 0:
            return tr("a roundover or cove cutter needs its radius.")
        if tool.tip / 2 + tool.radius > radius + 1e-6:
            return tr("its pilot and radius make it wider than its diameter.")
    if tool.kind in ("vbit", "chamfer") and not 0 <= tool.tip < tool.diameter:
        return tr("the flat at its tip is narrower than the cutter.")
    if tool.kind == "profile":
        if not tool.name.strip():
            return tr("a profile cutter needs a name: the designs call it by it.")
        if any(char in tool.name for char in '";=') or tool.name.strip()[0].isdigit():
            return tr("a profile cutter's name has no quotes, ; or = and does not start with a digit.")
        points = tool.profile
        if len(points) < 2 or any(b[1] < a[1] - 1e-9 for a, b in zip(points, points[1:])) or \
                any(r < -1e-9 or r > radius + 0.05 for r, _ in points) or points[-1][1] <= points[0][1]:
            return tr("its drawn edge must climb from the tip, inside its diameter.")
    if any(value < 0 for value in (tool.tip, tool.length, tool.shank, tool.stepover)) or tool.stepover > 100:
        return tr("tip, lengths and step-over cannot be negative (step-over up to 100 %).")
    return ""


def shank_diameter(tool) -> float:
    if tool.shank > 0:
        return tool.shank
    return tool.diameter if tool.diameter <= 12 else (12.7 if tool.kind in ("roundover", "cove", "chamfer")
                                                      else 12.0)


def silhouette(tool) -> list[tuple[float, float]]:
    """The right half of the whole tool seen from the side, from the tip up: the cutting edge, then the shank."""
    points = edge(tool)
    if not points:
        return []
    top = points[-1][1]
    shank = shank_diameter(tool) / 2
    neck = top + max(2.0, 0.15 * top)
    return points + [(min(points[-1][0], max(shank, points[-1][0])), neck), (shank, neck),
                     (shank, neck + max(25.0, 1.2 * top))]


def section(tool, depth: float, above: float = 0.0) -> list[tuple[float, float]]:
    """What one straight pass of the tool removes at ``depth`` (its tip that deep), seen along the pass: a closed
    polygon (u, w), u across the pass, w up from the surface; Formniture's own section of the same edge."""
    return formniture_tool(tool).section(depth, above)


def kind_text(kind: str) -> str:
    return {"endmill": tr("End mill"), "drill": tr("Drill"), "vbit": tr("V cutter"), "ballnose": tr("Ball nose"),
            "chamfer": tr("Chamfer cutter"), "roundover": tr("Roundover cutter"), "cove": tr("Cove cutter"),
            "profile": tr("Profile cutter")}[kind]


def kind_group(kind: str) -> str:
    """The Cutter Manager's group of a kind."""
    return {"endmill": tr("End mills"), "drill": tr("Drills"), "vbit": tr("V cutters"), "ballnose": tr("Ball noses"),
            "chamfer": tr("Edge cutters"), "roundover": tr("Edge cutters"), "cove": tr("Edge cutters"),
            "profile": tr("Profile cutters (DXF)")}[kind]


def describe(tool) -> str:
    """One line on what the cutter is: "V cutter 90° · Ø32 · cuts 16 mm"."""
    words = [tool.name or kind_text(tool.kind)]
    if tool.kind in ("vbit", "chamfer"):
        words.append(f"{tool.angle:g}°")
    if tool.kind in ("roundover", "cove") or (tool.kind == "endmill" and tool.radius):
        words.append(f"R{tool.radius:g}")
    words.append(f"Ø{tool.diameter:g}")
    words.append(tr("cuts {length} mm", length=f"{cutting_length(tool):g}"))
    return " · ".join(words)


# ------------------------------------------------------------------------------------------------ Formniture
def formniture_tool(tool):
    """The tool as a Formniture cutter: E/B/V by its code, any other one by its edge (kind "P")."""
    from formniture.domain.tools import Tool as Cutter, parse
    code = tool.shape if tool.kind != "profile" else ""
    if code:
        try:
            return parse(code)
        except ValueError:
            pass
    return Cutter("P", tool.diameter, 0.0, tuple(edge(tool)), tool.name or tool.label)


def saved_profile(prefs):
    """The machine profile kept in the preferences (the default one when there is none or it cannot be read)."""
    from mobilya.errors import FurnitureError
    from mobilya.services.machining import DEFAULT_PROFILE, MachineProfile
    data = prefs.get("machine_profile", {}) if prefs is not None else {}
    if not data:
        return DEFAULT_PROFILE
    try:
        return MachineProfile.from_json(data)
    except FurnitureError:
        return DEFAULT_PROFILE


def library_tool(cutter, number: int = 0):
    """A Formniture cutter as a tool of the library (for its preview when the machine has no such tool)."""
    from mobilya.services.machining import Tool
    kind = {"E": "endmill", "B": "ballnose", "V": "vbit", "P": "profile"}[cutter.kind]
    return Tool(number, kind, cutter.diameter, 18000, 3000.0, 800.0, 5.0, cutter.angle, name=cutter.name,
                profile=tuple(cutter.curve) if cutter.kind == "P" else ())


def register(profile) -> None:
    """The profile cutters of a machine profile become the named cutters the Formniture designs may use."""
    from formniture.domain.tools import register as known
    known([formniture_tool(t) for t in profile.tools if t.kind == "profile" and t.name.strip()])


# ------------------------------------------------------------------------------------------------ edge profiles
def edge_cutter(profile, kind: str, size: float):
    """The library's cutter for an edge profile of this kind and size (None when there is none): a roundover or
    cove cutter of that radius; for a 45° chamfer a chamfer cutter or V cutter of 90° that reaches it."""
    tools = list(profile.tools)
    if kind in ("roundover", "cove"):
        return next((t for t in tools if t.kind == kind and abs(t.radius - size) < 0.05), None)
    if kind == "chamfer":
        fitting = [t for t in tools if t.kind in ("chamfer", "vbit") and abs(t.angle - 90.0) < 0.5
                   and t.tip / 2 + size <= _r(t) + 1e-6]
        return min(fitting, key=lambda t: (t.kind != "chamfer", t.diameter), default=None)
    return None


def edge_placement(tool, size: float) -> tuple[float, float]:
    """(how far the axis stands outside the edge, how deep the tip goes) for an edge profile of ``size``."""
    points = edge(tool)
    return (points[0][0] if points else 0.0), size


# ------------------------------------------------------------------------------------------------ a starting set
def standard_cutters(profile) -> tuple:
    """The usual cutters of a panel and door workshop the table does not have yet, numbered after its tools (the
    values are starting points: check them against the cutters' own data)."""
    from mobilya.services.machining import Tool
    wanted = (
        Tool(0, "endmill", 3.0, 22000, 1500.0, 400.0, 3.0),
        Tool(0, "endmill", 8.0, 18000, 4000.0, 800.0, 8.0),
        Tool(0, "endmill", 12.0, 18000, 5000.0, 1000.0, 8.0),
        Tool(0, "endmill", 20.0, 16000, 5000.0, 1000.0, 6.0),
        Tool(0, "vbit", 32.0, 18000, 4000.0, 1000.0, 6.0, 90.0),
        Tool(0, "vbit", 25.0, 18000, 4000.0, 1000.0, 6.0, 60.0),
        Tool(0, "vbit", 32.0, 18000, 4000.0, 1000.0, 6.0, 120.0),
        Tool(0, "ballnose", 6.0, 20000, 2500.0, 600.0, 3.0),
        Tool(0, "ballnose", 12.0, 18000, 3000.0, 800.0, 4.0),
        Tool(0, "chamfer", 32.0, 18000, 5000.0, 1000.0, 6.0, 90.0),
        Tool(0, "roundover", 18.7, 18000, 5000.0, 1000.0, 3.0, radius=3.0, tip=12.7),
        Tool(0, "roundover", 24.7, 18000, 5000.0, 1000.0, 6.0, radius=6.0, tip=12.7),
        Tool(0, "cove", 28.7, 18000, 5000.0, 1000.0, 8.0, radius=8.0, tip=12.7),
    )

    def same(a, b) -> bool:
        return a.kind == b.kind and abs(a.diameter - b.diameter) < 0.05 and abs(a.angle - b.angle) < 0.5 \
            and abs(a.radius - b.radius) < 0.05
    number = max([t.number for t in profile.tools] + [d.number for d in profile.horizontal], default=0)
    added = []
    for tool in wanted:
        if any(same(tool, t) for t in profile.tools):
            continue
        number += 1
        added.append(replace(tool, number=number))
    return tuple(added)


def next_number(tools, horizontal=()) -> int:
    return max([t.number for t in tools] + [d.number for d in horizontal], default=0) + 1


__all__ = ["saved_profile", "cutting_length", "describe", "edge", "edge_cutter", "edge_placement", "formniture_tool", "kind_group",
           "kind_text", "register", "section", "shank_diameter", "silhouette", "standard_cutters", "tool_problem"]
