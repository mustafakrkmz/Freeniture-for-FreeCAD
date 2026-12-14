"""A design and its passes in plain words, for the panel, the cut list and the drawings. Pure Python."""
from mobilya.i18n import tr
from .design import Design, Pass
from .tools import describe as tool_words, parse as tool_of


def _n(value: float) -> str:
    value = round(float(value), 1)
    return str(int(value)) if value.is_integer() else f"{value:g}"


def kind_name(kind: str) -> str:
    return {"line": tr("Line"), "pocket": tr("Pocket"), "grooves": tr("Grooves"), "cutout": tr("Cut-out"),
            "motif": tr("Own pattern")}[kind]


def fit_name(fit: str) -> str:
    return {"contain": tr("fitted"), "stretch": tr("stretched"), "fixed": tr("its own size")}[fit]


def shape_name(shape: str) -> str:
    return {"flat": tr("shape|Flat"), "arch": tr("Arch"), "cathedral": tr("Cathedral"),
            "inverse": tr("Inverse arch")}[shape]


def corner_name(style: str) -> str:
    """December 2026: the style of a design line's flat corners."""
    return {"round": tr("corner|Round"), "cove": tr("corner|Cove"), "chamfer": tr("corner|Chamfer"),
            "step": tr("corner|Step")}[style]


def edge_name(kind: str) -> str:
    return {"chamfer": tr("Chamfer"), "roundover": tr("Roundover"), "cove": tr("Cove")}[kind]


def describe_pass(p: Pass) -> str:
    """"Line: V cutter 90° Ø32, 5 mm deep, square corners"."""
    bits = [tool_words(tool_of(p.tool))]
    if p.kind != "cutout":
        bits.append(tr("{depth} mm deep", depth=_n(p.depth)))
    if p.offset:
        bits.append(tr("{offset} mm in", offset=_n(p.offset)) if p.offset > 0
                    else tr("{offset} mm out", offset=_n(-p.offset)))
    if p.sharp:
        bits.append(tr("square corners"))
    if p.kind == "grooves":
        bits.append(tr("vertical") if p.dir == "v" else tr("across"))
        bits.append(tr("{count} of them", count=p.count) if p.count else tr("every {pitch} mm", pitch=_n(p.pitch)))
        if p.through:
            bits.append(tr("off the edges"))
    if p.kind == "line" and p.repeat > 1:             # November 2026: frames one inside the other
        bits.append(tr("{count} lines {step} mm apart", count=p.repeat, step=_n(abs(p.step))) + " "
                    + (tr("inwards and outwards") if p.both else tr("inwards") if p.step > 0 else tr("outwards")))
    if p.kind == "motif":
        bits.insert(0, f"«{p.pattern}»")
        bits.append(fit_name(p.fit))
        if p.margin:
            bits.append(tr("{margin} mm margin", margin=_n(p.margin)))
        if p.copies > 1:
            bits.append(tr("{count} copies {gap} mm apart", count=p.copies, gap=_n(p.gap)))
    if p.face == "B":
        bits.append(tr("on the back"))
    return f"{kind_name(p.kind)}: " + ", ".join(bits)


def summary(design: Design) -> str:
    """One short line: "Frame 70 · Arch 80 · 2 passes"."""
    bits = [tr("Frame {size}", size=_n(design.frame))]
    if design.top != "flat":
        bits.append(f"{shape_name(design.top)} {_n(design.rise)}")
    if design.bottom != "flat":
        bits.append(tr("bottom: {shape} {rise}", shape=shape_name(design.bottom), rise=_n(design.bottom_rise)))
    if design.corner and design.corner_style == "round":
        bits.append(f"R{_n(design.corner)}")
    elif design.corner:
        bits.append(tr("{style} corners {size}", style=corner_name(design.corner_style), size=_n(design.corner)))
    profile = design.edge_profile()
    if profile:
        bits.append(f"{edge_name(profile[0])} {_n(profile[1])}")
    bits.append(tr("{count} passes", count=len(design.passes)) if len(design.passes) != 1 else tr("1 pass"))
    return " · ".join(bits)


__all__ = ["corner_name", "describe_pass", "edge_name", "fit_name", "kind_name", "shape_name", "summary"]
