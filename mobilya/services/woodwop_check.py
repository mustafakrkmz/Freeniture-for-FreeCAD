"""Reading woodWOP MPR files back and checking them against the 3D drilling plan (stage M).

Independent of the writer (``services/woodwop.py``): nothing here uses its placement, its face views or
its numbers. ``read_mpr`` parses a file as the MPR4x format describes it (header ``[H``, variables
``[001``, contours ``]n``/``$E``, macros ``<id \\name\\`` with ``KEY="value"`` rows, ``!``) and
``syntax_problems`` checks the format: CR LF line ends, ASCII, the block order, known macros with
their required keys, numbers or simple expressions of the variables, the workpiece macro agreeing with
the header, contours that start with a point and are referenced correctly by the routing macro.

``check_part`` compares one part's programs with the truth in 3D: the part as a box in its own
coordinates, every hole (entry point, direction, diameter, depth, through, countersink) and every
milled box (groove, pocket, cut-out) of the drilling plan. For each program it searches the 24 proper
rotations of the box (never a mirror) for the one that puts the box on [0, L] × [0, B] × [0, D] (Z = 0
the underside) so that every operation of the program is a planned one entering the top face (or,
horizontal holes, an edge) and every planned operation on that face is in the program: positions,
diameters and depths within 0.01 mm, horizontal holes at their height above the underside and drilling
the right way. Then: the programs together hold every planned hole except pocket screws (jig) and the
edge through holes the writer leaves out, nothing twice, and a second side is the first one turned
over about the axis the README names (a rotation by 180°), never mirrored. Pure Python.
"""
from dataclasses import dataclass, field
import itertools
import math
import re
from typing import Any, Iterable

from mobilya.services.machining import square_area

TOL = 0.011
KNOWN = {100: "WerkStck", 101: "Kommentar", 102: "BohrVert", 103: "BohrHoriz", 105: "Konturfraesen", 112: "Tasche"}
REQUIRED = {100: ("LA", "BR", "DI"), 102: ("XA", "YA", "BM", "TI", "DU"), 103: ("XA", "YA", "ZA", "BM", "TI", "DU"),
            105: ("EA", "EE", "RK", "TNO", "ZA"), 112: ("XA", "YA", "LA", "BR", "RD", "TI", "T_")}
HEADER_NUMBERS = ("_BSX", "_BSY", "_BSZ")
DIRECTIONS = {"XP": (1, 0, 0), "XM": (-1, 0, 0), "YP": (0, 1, 0), "YM": (0, -1, 0)}


# ------------------------------------------------------------------------------------------ reading
@dataclass
class Mpr:
    header: dict = field(default_factory=dict)
    variables: dict = field(default_factory=dict)
    contours: dict = field(default_factory=dict)      # number → [(kind, {X, Y, Z…})]
    macros: list = field(default_factory=list)        # (id, name, {key: value}) in file order
    comments: list = field(default_factory=list)      # KM rows of the comment macro
    problems: list = field(default_factory=list)


_TOKEN = re.compile(r"\s*(\d+\.?\d*|\.\d+|[A-Za-z_][A-Za-z_0-9]*|[-+*/()])")


def evaluate(text: str, names: dict) -> float:
    """A number or a simple expression (+ − * / and brackets) of the variables; ValueError otherwise."""
    tokens = []
    position = 0
    text = text.strip()
    while position < len(text):
        match = _TOKEN.match(text, position)
        if not match:
            raise ValueError(text)
        tokens.append(match.group(1))
        position = match.end()
    if not tokens:
        raise ValueError(text)
    index = 0

    def atom() -> float:
        nonlocal index
        token = tokens[index]
        index += 1
        if token == "(":
            value = expr()
            if index >= len(tokens) or tokens[index] != ")":
                raise ValueError(text)
            index += 1
            return value
        if token in "+-":
            return atom() if token == "+" else -atom()
        if token[0].isdigit() or token[0] == ".":
            return float(token)
        if token in names:
            return float(names[token])
        raise ValueError(text)

    def term() -> float:
        nonlocal index
        value = atom()
        while index < len(tokens) and tokens[index] in "*/":
            op = tokens[index]
            index += 1
            other = atom()
            value = value * other if op == "*" else value / other
        return value

    def expr() -> float:
        nonlocal index
        value = term()
        while index < len(tokens) and tokens[index] in "+-":
            op = tokens[index]
            index += 1
            other = term()
            value = value + other if op == "+" else value - other
        return value
    result = expr()
    if index != len(tokens):
        raise ValueError(text)
    return result


def read_mpr(data: bytes | str) -> Mpr:
    """Parse an MPR file (bytes as written, or text); format problems go to ``Mpr.problems``."""
    mpr = Mpr()
    if isinstance(data, bytes):
        if b"\n" in data.replace(b"\r\n", b"") or b"\r" in data.replace(b"\r\n", b""):
            mpr.problems.append("line ends must be CR LF")
        try:
            text = data.decode("ascii")
        except UnicodeDecodeError:
            mpr.problems.append("only ASCII characters are written")
            text = data.decode("cp1252", errors="replace")
    else:
        text = data
    lines = text.replace("\r\n", "\n").split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    block, current, contour, element = None, None, None, None
    seen_end = False
    for number, raw in enumerate(lines, 1):
        line = raw.rstrip()
        if seen_end:
            if line.strip():
                mpr.problems.append(f"line {number}: text after the end mark !")
            continue
        if not line.strip():
            continue
        if line == "!":
            seen_end = True
            continue
        if line == "[H":
            if block is not None:
                mpr.problems.append(f"line {number}: the header must come first")
            block = "H"
            continue
        if re.fullmatch(r"\[\d{3}", line):
            block = "V"
            continue
        match = re.fullmatch(r"\](\d+)", line)
        if match:
            block, contour = "K", int(match.group(1))
            if contour in mpr.contours:
                mpr.problems.append(f"line {number}: contour {contour} twice")
            mpr.contours[contour] = []
            element = None
            continue
        match = re.fullmatch(r"<(\d+) \\([A-Za-z_]+)\\", line)
        if match:
            block = "M"
            ident, name = int(match.group(1)), match.group(2)
            if ident not in KNOWN:
                mpr.problems.append(f"line {number}: macro {ident} is not one Freeniture writes")
            elif KNOWN[ident] != name:
                mpr.problems.append(f"line {number}: macro {ident} is called {KNOWN[ident]}, not {name}")
            current = (ident, name, {})
            mpr.macros.append(current)
            continue
        if block == "K":
            match = re.fullmatch(r"\$E(\d+)", line)
            if match:
                element = [None, {}]
                if int(match.group(1)) != len(mpr.contours[contour]):
                    mpr.problems.append(f"line {number}: contour elements must be numbered from $E0")
                mpr.contours[contour].append(element)
                continue
            if element is not None and element[0] is None and line in ("KP", "KL", "KA"):
                element[0] = line
                continue
            match = re.fullmatch(r"([A-Z]{1,2})=(-?\d+\.?\d*)", line)
            if element is not None and match:
                element[1][match.group(1)] = float(match.group(2))
                continue
            mpr.problems.append(f"line {number}: not a contour row: {line}")
            continue
        quoted = re.fullmatch(r"([A-Z_][A-Z0-9_]*)=\"([^\"]*)\"", line)
        bare = re.fullmatch(r"(_[A-Z]+)=(-?\d+\.\d+)", line)
        if block == "H" and (quoted or bare):
            key, value = (quoted or bare).groups()
            mpr.header[key] = value
            continue
        if block == "V" and quoted:
            key, value = quoted.groups()
            if key != "KM":
                mpr.variables[key] = value
            continue
        if block == "M" and quoted and current is not None:
            key, value = quoted.groups()
            if key == "KM":
                mpr.comments.append(value)
            elif key in current[2]:
                mpr.problems.append(f"line {number}: {key} twice in macro {current[0]}")
            else:
                current[2][key] = value
            continue
        mpr.problems.append(f"line {number}: cannot read: {line}")
    if not seen_end:
        mpr.problems.append("the end mark ! is missing")
    if not lines or lines[0] != "[H":
        mpr.problems.append("the file must start with [H")
    return mpr


def names_of(mpr: Mpr) -> dict:
    names = {}
    for key in HEADER_NUMBERS:
        if key in mpr.header:
            names[key] = float(mpr.header[key])
    for key, value in mpr.variables.items():
        names[key] = evaluate(value, names)
    return names


def syntax_problems(data: bytes | str) -> list[str]:
    """Everything a woodWOP-like reader would refuse or misread (see the module docstring)."""
    mpr = read_mpr(data)
    problems = list(mpr.problems)
    if mpr.header.get("VERSION") != "4.0 Alpha":
        problems.append('the header needs VERSION="4.0 Alpha"')
    if mpr.header.get("INCH", "0") != "0":
        problems.append("Freeniture writes millimetres (INCH=0)")
    for key in HEADER_NUMBERS:
        if key not in mpr.header:
            problems.append(f"the header needs {key}")
    try:
        names = names_of(mpr)
    except (ValueError, ZeroDivisionError):
        return problems + ["a variable cannot be read"]
    if not mpr.macros or mpr.macros[0][0] != 100:
        problems.append("the first macro must be the workpiece (100 WerkStck)")
    for ident, _, values in mpr.macros:
        for key in REQUIRED.get(ident, ()):
            if key not in values:
                problems.append(f"macro {ident} needs {key}")
        for key, value in values.items():
            if key in ("BM", "RK", "MDA", "MDE", "EA", "EE", "S_", "F_", "KO", "KM", "KAT", "MNM"):
                continue
            try:
                evaluate(value, names)
            except (ValueError, ZeroDivisionError, IndexError):
                problems.append(f"macro {ident}: {key}={value!r} is not a number")
        if ident == 100:
            for key, header in (("LA", "_BSX"), ("BR", "_BSY"), ("DI", "_BSZ")):
                try:
                    if abs(evaluate(values.get(key, "nan"), names) - names.get(header, math.nan)) > 1e-6:
                        problems.append(f"the workpiece {key} differs from {header}")
                except (ValueError, ZeroDivisionError):
                    pass
        if ident == 102 and values.get("BM") not in ("LS", "LSL"):
            problems.append(f"BohrVert BM={values.get('BM')!r}: Freeniture writes LS (blind) or LSL (through)")
        if ident == 103 and values.get("BM") not in DIRECTIONS:
            problems.append(f"BohrHoriz BM={values.get('BM')!r}: XP, XM, YP or YM")
        if ident == 105:
            if values.get("RK") not in ("WRKL", "WRKR", "NOWRK"):
                problems.append(f"contour routing RK={values.get('RK')!r}")
            for key in ("EA", "EE"):
                match = re.fullmatch(r"(\d+):(\d+)", values.get(key, ""))
                if not match or int(match.group(1)) not in mpr.contours or \
                        int(match.group(2)) >= len(mpr.contours[int(match.group(1))]):
                    problems.append(f"contour routing {key}={values.get(key)!r} names no contour element")
    for number, elements in mpr.contours.items():
        if not elements or elements[0][0] != "KP":
            problems.append(f"contour {number} must start with a point (KP)")
        for kind, values in elements:
            if kind not in ("KP", "KL", "KA") or "X" not in values or "Y" not in values:
                problems.append(f"contour {number}: Freeniture writes points, lines and arcs with X and Y")
            elif kind == "KA" and (any(key not in values for key in ("I", "J", "R", "DS"))
                                   or values["DS"] not in (0, 1, 2, 3)
                                   or abs(math.dist((values["X"], values["Y"]), (values["I"], values["J"]))
                                          - values["R"]) > 0.01):
                problems.append(f"contour {number}: an arc needs its centre I, J, its radius R and DS 0-3")
    return list(dict.fromkeys(problems))


# ------------------------------------------------------------------------------------------ operations
@dataclass(frozen=True)
class Op:
    kind: str                  # "vertical" | "horizontal" | "round" | "rect" | "cutout"
    x: float
    y: float
    z: float = 0.0
    diameter: float = 0.0
    depth: float = 0.0
    through: bool = False
    direction: tuple = ()
    rect: tuple = ()           # (x0, y0, x1, y1) for "rect" / "cutout"


def operations(mpr: Mpr) -> tuple[tuple[float, float, float], list[Op], list[str]]:
    """((L, B, D), operations, problems) of a parsed file."""
    names = names_of(mpr)
    problems = []
    size = (names.get("_BSX", 0.0), names.get("_BSY", 0.0), names.get("_BSZ", 0.0))
    ops = []

    def num(values: dict, key: str) -> float:
        return evaluate(values[key], names)
    for ident, _, values in mpr.macros:
        try:
            if ident == 102:
                ops.append(Op("vertical", num(values, "XA"), num(values, "YA"), diameter=num(values, "DU"),
                              depth=num(values, "TI"), through=values["BM"] == "LSL"))
            elif ident == 103:
                ops.append(Op("horizontal", num(values, "XA"), num(values, "YA"), num(values, "ZA"), num(values, "DU"),
                              num(values, "TI"), direction=DIRECTIONS[values["BM"]]))
            elif ident == 112:
                length, width, radius = num(values, "LA"), num(values, "BR"), num(values, "RD")
                x, y = num(values, "XA"), num(values, "YA")
                if abs(length - width) < 1e-6 and abs(radius - length / 2) < 1e-6:
                    ops.append(Op("round", x, y, diameter=length, depth=num(values, "TI")))
                else:
                    ops.append(Op("rect", x, y, depth=num(values, "TI"),
                                  rect=(x - length / 2, y - width / 2, x + length / 2, y + width / 2)))
            elif ident == 105 and values.get("RK") == "NOWRK":     # November 2026: a Formniture design pass
                number = int(values["EA"].split(":")[0])
                points = [(v["X"], v["Y"]) for _, v in mpr.contours.get(number, [])]
                z = num(values, "ZA")
                ops.append(Op("route", points[0][0], points[0][1], depth=size[2] - z, through=z <= 1e-6,
                              rect=(*points[0], *points[-1])))
            elif ident == 105:
                number = int(values["EA"].split(":")[0])
                elements = mpr.contours.get(number, [])
                points = [(v["X"], v["Y"]) for _, v in elements]
                if len(points) != 5 and len(points) > 2 and points[0] == points[-1]:
                    # November 2026: a round (two arcs) or elliptic (many short lines) cut-out: its box, its turn
                    traced = _traced(elements)
                    xs, ys = [p[0] for p in traced], [p[1] for p in traced]
                    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(traced, traced[1:])) / 2
                    if not ((area > 0 and values["RK"] == "WRKL") or (area < 0 and values["RK"] == "WRKR")):
                        problems.append(f"contour {number}: the tool must run inside the cut-out")
                    if num(values, "ZA") > 1e-6:
                        problems.append(f"contour {number}: a cut-out must go through (ZA at or below 0)")
                    ops.append(Op("cutout", min(xs), min(ys), depth=size[2], through=True,
                                  rect=(min(xs), min(ys), max(xs), max(ys))))
                    continue
                if len(points) != 5 or points[0] != points[-1]:
                    problems.append(f"contour {number} is not a closed rectangle")
                    continue
                xs, ys = [p[0] for p in points], [p[1] for p in points]
                area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:])) / 2
                inside = (area > 0 and values["RK"] == "WRKL") or (area < 0 and values["RK"] == "WRKR")
                if not inside or any(not (abs(x - min(xs)) < 1e-6 or abs(x - max(xs)) < 1e-6) for x in xs):
                    problems.append(f"contour {number}: the tool must run inside the rectangle")
                if num(values, "ZA") > 1e-6:
                    problems.append(f"contour {number}: a cut-out must go through (ZA at or below 0)")
                ops.append(Op("cutout", min(xs), min(ys), depth=size[2], through=True,
                              rect=(min(xs), min(ys), max(xs), max(ys))))
        except (KeyError, ValueError, ZeroDivisionError):
            problems.append(f"macro {ident} cannot be read")
    return size, ops, problems


def _traced(elements: list) -> list[tuple[float, float]]:
    """November 2026: a contour's points with its arcs (KA) followed in steps of at most 5 degrees."""
    points: list[tuple[float, float]] = []
    for kind, v in elements:
        end = (v["X"], v["Y"])
        if kind == "KA" and points:
            cx, cy, radius = v["I"], v["J"], v["R"]
            start = math.atan2(points[-1][1] - cy, points[-1][0] - cx)
            stop = math.atan2(end[1] - cy, end[0] - cx)
            anticlockwise = v["DS"] in (1, 3)
            sweep = (stop - start) % (2 * math.pi) if anticlockwise else -((start - stop) % (2 * math.pi))
            if abs(sweep) < 1e-9:
                sweep = 2 * math.pi if anticlockwise else -2 * math.pi
            steps = max(2, math.ceil(abs(sweep) / math.radians(5)))
            points += [(cx + radius * math.cos(start + sweep * k / steps), cy + radius * math.sin(start + sweep * k / steps))
                       for k in range(1, steps)]
        points.append(end)
    return points


# ------------------------------------------------------------------------------------------ the truth in 3D
@dataclass(frozen=True)
class THole:
    origin: tuple[float, float, float]      # entry point, part coordinates
    direction: tuple[float, float, float]   # into the material
    diameter: float
    depth: float
    through: bool = False
    counter: tuple[float, float] = (0.0, 0.0)
    kind: str = "drill"                     # "drill" | "pocket" (round pocket) | "jig" (angled pocket screw)


@dataclass(frozen=True)
class TBox:
    low: tuple[float, float, float]
    high: tuple[float, float, float]
    entry: tuple[float, float, float]       # the direction into the material from the face it is milled from
    through: bool = False


@dataclass(frozen=True)
class TRoute:
    """November 2026: one pass of a Formniture design at one depth: where it starts and ends on the face."""
    start: tuple[float, float, float]       # part coordinates, on the face
    end: tuple[float, float, float]
    entry: tuple[float, float, float]       # into the material
    depth: float
    through: bool = False


@dataclass(frozen=True)
class Truth:
    name: str
    size: tuple[float, float, float]
    holes: tuple[THole, ...]
    boxes: tuple[TBox, ...]
    refused: tuple[str, ...] = ()           # F02: what an MPR program cannot carry (a slanted pocket or groove)
    routes: tuple[TRoute, ...] = ()


def _inward(face: str) -> tuple[float, float, float]:
    vector = [0.0, 0.0, 0.0]
    vector["XYZ".index(face[0])] = 1.0 if face[1] == "-" else -1.0
    return tuple(vector)


def truth_of_part(part: Any, plan: Any, name: str = "", profile: Any = None) -> Truth:
    """A cabinet panel and its holes and grooves from the drilling plan (part coordinates); with a machine profile
    also the passes of a front's Formniture design."""
    holes = []
    for hole in plan.for_role(part.role):
        kind = "jig" if hole.angled else "drill"
        holes.append(THole(tuple(hole.origin), tuple(hole.direction), hole.diameter, hole.depth, hole.through,
                           (hole.counter_diameter, hole.counter_depth), kind))
    boxes = tuple(TBox(tuple(g.low), tuple(g.high), _inward(g.face)) for g in plan.grooves_for(part.role))
    routes = _design_routes(part, plan, profile) if profile is not None else ()
    return Truth(name or part.role, tuple(part.size), tuple(holes), boxes, routes=routes)


def _design_routes(part: Any, plan: Any, profile: Any) -> tuple[TRoute, ...]:
    """The design's passes from its cuts on the faces in part coordinates (the face's own view, not the writer's)."""
    designs = getattr(plan, "designs", dict)()
    if part.role not in designs:
        return ()
    from mobilya.services.design_cnc import design_jobs
    from mobilya.services.machining import view_job
    found = []
    for view in plan.face_views(part.role):
        if not view.designs:
            continue
        axis = "XYZ".index(view.face[0])
        u_axis, v_axis = "XYZ".index(view.u_axis), "XYZ".index(view.v_axis)
        level = 0.0 if view.face[1] == "-" else part.size[axis]

        def at(u: float, v: float) -> tuple[float, float, float]:
            point = [0.0, 0.0, 0.0]
            point[axis] = level
            point[u_axis] = view.width - u if view.flip_u else u
            point[v_axis] = v
            return tuple(point)
        jobs, _ = design_jobs(view_job(view, part), profile)
        for design in jobs:
            for stroke in design.strokes:
                depth = stroke.points[0][2]
                kept = [p for p in stroke.points if abs(p[2] - depth) <= 1e-9]
                if len(kept) < 2:
                    continue
                found.append(TRoute(at(*kept[0][:2]), at(*kept[-1][:2]), _inward(view.face),
                                    part.size[axis] if stroke.through else depth, stroke.through))
    return tuple(found)


def truth_of_worktop(top: Any, bottom: Any = None) -> Truth:
    """A worktop from its face jobs: the top seen from above, the bottom seen from below (mirrored)."""
    job = top or bottom
    length, width, thickness = job.width, job.height, job.thickness
    holes, boxes, refused = [], [], []
    for face, z, sign in ((top, thickness, -1.0), (bottom, 0.0, 1.0)):
        if face is None:
            continue
        for bore in face.bores:
            x = bore.x if sign < 0 else length - bore.x
            holes.append(THole((x, bore.y, z), (0.0, 0.0, sign), bore.diameter, bore.depth, bore.through,
                               (bore.counter_diameter, bore.counter_depth),
                               "jig" if bore.angled is not None else bore.kind))
        for planned in face.areas:
            area = square_area(planned)
            if area is None:
                refused.append(f"{planned.name or planned.kind} turned by {planned.angle:g} degrees")
                continue
            x0, x1 = (area.x0, area.x1) if sign < 0 else (length - area.x1, length - area.x0)
            depth = thickness if area.through else area.depth
            low_z, high_z = (thickness - depth, thickness) if sign < 0 else (0.0, depth)
            boxes.append(TBox((x0, area.y0, low_z), (x1, area.y1, high_z), (0.0, 0.0, sign), area.through))
    return Truth(job.title.split(" — ")[0], (length, width, thickness), tuple(holes), tuple(boxes), tuple(refused))


# ------------------------------------------------------------------------------------------ matching
def _rotations():
    """The 24 proper rotations of a box (signed permutation matrices with determinant +1)."""
    found = []
    for perm in itertools.permutations(range(3)):
        for signs in itertools.product((1, -1), repeat=3):
            matrix = [[0] * 3 for _ in range(3)]
            for row, column in enumerate(perm):
                matrix[row][column] = signs[row]
            det = (matrix[0][0] * (matrix[1][1] * matrix[2][2] - matrix[1][2] * matrix[2][1])
                   - matrix[0][1] * (matrix[1][0] * matrix[2][2] - matrix[1][2] * matrix[2][0])
                   + matrix[0][2] * (matrix[1][0] * matrix[2][1] - matrix[1][1] * matrix[2][0]))
            if det == 1:
                found.append(tuple(tuple(r) for r in matrix))
    return found


ROTATIONS = _rotations()


def _apply(matrix, vector):
    return tuple(sum(matrix[i][j] * vector[j] for j in range(3)) for i in range(3))


@dataclass(frozen=True)
class Expected:
    kind: str
    x: float
    y: float
    z: float = 0.0
    diameter: float = 0.0
    depth: float = 0.0
    through: bool = False
    direction: tuple = ()
    rect: tuple = ()
    key: tuple = ()            # which truth item (for the coverage over all programs)


def expected_ops(truth: Truth, matrix, size) -> tuple[list[Expected], list[tuple]]:
    """Under ``matrix`` (part → program): what the top face and the edges carry, and the keys of the rest."""
    corners = [_apply(matrix, (x, y, z)) for x in (0, truth.size[0]) for y in (0, truth.size[1])
               for z in (0, truth.size[2])]
    shift = tuple(-min(c[i] for c in corners) for i in range(3))
    L, B, D = size

    def at(point):
        p = _apply(matrix, point)
        return tuple(round(p[i] + shift[i], 4) for i in range(3))
    top, elsewhere = [], []
    for index, hole in enumerate(truth.holes):
        if hole.kind == "jig":
            continue
        x, y, z = at(hole.origin)
        e = _apply(matrix, hole.direction)
        key = ("hole", index)
        if e == (0, 0, -1) and abs(z - D) < TOL:
            if hole.kind == "pocket":
                top.append(Expected("round", x, y, diameter=hole.diameter, depth=hole.depth, key=key))
                continue
            depth = D if hole.through else hole.depth
            top.append(Expected("vertical", x, y, diameter=hole.diameter, depth=depth, through=hole.through, key=key))
            if hole.counter[0] and hole.counter[1]:
                top.append(Expected("vertical", x, y, diameter=hole.counter[0], depth=hole.counter[1],
                                    key=("counter", index)))
        elif e[2] == 0:
            if not hole.through:
                top.append(Expected("horizontal", x, y, z, hole.diameter, hole.depth, direction=e, key=key))
            else:
                elsewhere.append(("edge_through", index))
        else:
            elsewhere.append(key)
            if hole.counter[0] and hole.counter[1]:
                elsewhere.append(("counter", index))
    for index, box in enumerate(truth.boxes):
        a, b = at(box.low), at(box.high)
        lo = tuple(min(a[i], b[i]) for i in range(3))
        hi = tuple(max(a[i], b[i]) for i in range(3))
        key = ("box", index)
        through = lo[2] < TOL and hi[2] > D - TOL
        if _apply(matrix, box.entry) == (0, 0, -1) and hi[2] > D - TOL:
            top.append(Expected("cutout" if through else "rect", lo[0], lo[1], depth=D if through else D - lo[2],
                                through=through, rect=(lo[0], lo[1], hi[0], hi[1]), key=key))
        else:
            elsewhere.append(key)
    for index, route in enumerate(truth.routes):
        start, end = at(route.start), at(route.end)
        key = ("route", index)
        if _apply(matrix, route.entry) == (0, 0, -1) and abs(start[2] - D) < TOL:
            top.append(Expected("route", start[0], start[1], depth=D if route.through else route.depth,
                                through=route.through, rect=(start[0], start[1], end[0], end[1]), key=key))
        else:
            elsewhere.append(key)
    return top, elsewhere


def _matches(op: Op, want: Expected, size) -> bool:
    L, B, _ = size
    if op.kind != want.kind:
        return False
    if op.kind in ("vertical", "round", "horizontal"):
        if abs(op.x - want.x) > TOL or abs(op.y - want.y) > TOL or abs(op.diameter - want.diameter) > TOL:
            return False
        if op.kind == "vertical" and op.through != want.through:
            return False
        if op.kind == "horizontal" and (abs(op.z - want.z) > TOL or tuple(op.direction) != tuple(want.direction)):
            return False
        return abs(op.depth - want.depth) <= TOL
    if op.kind == "route":
        return op.through == want.through and (op.through or abs(op.depth - want.depth) <= TOL) and \
            all(abs(p - q) <= TOL for p, q in zip(op.rect, want.rect))
    if abs(op.depth - want.depth) > TOL:
        return False
    if op.kind == "cutout":
        return all(abs(p - q) <= TOL for p, q in zip(op.rect, want.rect))
    # a rectangle may run past an edge it reaches (so no corner is left there), never past one it does not reach
    bounds = (0.0, 0.0, L, B)
    for i in range(4):
        reaches = abs(want.rect[i] - bounds[i]) <= TOL
        clipped = max(op.rect[i], bounds[i]) if i < 2 else min(op.rect[i], bounds[i])
        if abs(clipped - want.rect[i]) > TOL:
            return False
        if not reaches and abs(op.rect[i] - want.rect[i]) > TOL:
            return False
    return True


@dataclass
class Fit:
    matrix: tuple
    matched: dict              # truth key → op index
    missing: list              # expected on this face, not in the program
    extra: list                # program operations that match nothing planned
    elsewhere: list


def fits(truth: Truth, size, ops: list[Op], edges: bool = True) -> list[Fit]:
    """Every proper rotation that puts the part on the program's box, best first (fewest missing + extra)."""
    found = []
    for matrix in ROTATIONS:
        dims = tuple(abs(v) for v in _apply(matrix, truth.size))
        if any(abs(a - b) > TOL for a, b in zip(dims, size)):
            continue
        wanted, elsewhere = expected_ops(truth, matrix, size)
        if not edges:
            elsewhere += [w.key for w in wanted if w.kind == "horizontal"]
            wanted = [w for w in wanted if w.kind != "horizontal"]
        free = list(range(len(ops)))
        matched, missing = {}, []
        for want in wanted:
            hit = next((i for i in free if _matches(ops[i], want, size)), None)
            if hit is None:
                missing.append(want)
            else:
                free.remove(hit)
                matched[want.key] = hit
        found.append(Fit(matrix, matched, missing, [ops[i] for i in free], elsewhere))
    return sorted(found, key=lambda f: (len(f.missing) + len(f.extra), -len(f.matched)))


def _describe(item) -> str:
    what = {"vertical": "hole", "horizontal": "edge hole", "round": "round pocket", "rect": "pocket/groove",
            "cutout": "cut-out", "route": "design pass"}[item.kind]
    where = f"X{item.rect[0]:.2f}..{item.rect[2]:.2f} Y{item.rect[1]:.2f}..{item.rect[3]:.2f}" if item.rect else \
        f"X{item.x:.2f} Y{item.y:.2f}" + (f" Z{item.z:.2f}" if item.kind == "horizontal" else "")
    return f"{what} D{item.diameter:g} at {where} depth {item.depth:g}"


def _edge(truth: Truth, hole: THole) -> bool:
    """A hole drilled into an edge: along one of the two larger sizes of the panel."""
    thin = min(range(3), key=lambda i: truth.size[i])
    return abs(hole.direction[thin]) < 1e-9


def _turned(matrix, flip_axis: str):
    turn = ((1, 0, 0), (0, -1, 0), (0, 0, -1)) if flip_axis == "x" else ((-1, 0, 0), (0, 1, 0), (0, 0, -1))
    return tuple(tuple(sum(turn[i][k] * matrix[k][j] for k in range(3)) for j in range(3)) for i in range(3))


def check_part(truth: Truth, programs: Iterable[bytes | str], flip_axis: str = "x") -> list[str]:
    """Problems of one part's MPR programs (side 1 first) against its plan (see the module docstring)."""
    if truth.refused:          # F02: refused, never written as an unturned (wrong) pocket
        return [f"{truth.name}: MPR cannot carry a slanted pocket or groove ({what}); use the NC programs"
                for what in truth.refused[:3]]
    problems: list[str] = []
    candidates = []
    for number, data in enumerate(programs, 1):
        problems += [f"{truth.name} program {number}: {p}" for p in syntax_problems(data)]
        size, ops, found = operations(read_mpr(data))
        problems += [f"{truth.name} program {number}: {p}" for p in found]
        options = fits(truth, size, ops, edges=number == 1)
        if not options:
            problems.append(f"{truth.name} program {number}: the part {size} does not fit the plan {truth.size}")
            return problems
        perfect = [f for f in options if not f.missing and not f.extra]
        if not perfect:
            best = options[0]
            for item in best.missing[:5]:
                problems.append(f"{truth.name} program {number}: missing {_describe(item)}")
            for item in best.extra[:5]:
                problems.append(f"{truth.name} program {number}: not in the plan: {_describe(item)}")
            return problems
        candidates.append(perfect)
    if not candidates:
        if any(h.kind != "jig" and not (h.through and _edge(truth, h)) for h in truth.holes) \
                or truth.boxes or truth.routes:
            problems.append(f"{truth.name}: the plan has work but there is no program")
        return problems
    if len(candidates) > 2:
        problems.append(f"{truth.name}: more than two programs")
    # side 2 must be side 1 turned over about the README's axis (a rotation): look for such a pair
    chosen = None
    for first in candidates[0]:
        if len(candidates) == 1:
            chosen = [first]
            break
        second = next((f for f in candidates[1] if f.matrix == _turned(first.matrix, flip_axis)), None)
        if second is not None:
            chosen = [first, second]
            break
    if chosen is None:
        problems.append(f"{truth.name}: the second side is not the first one turned over about {flip_axis.upper()}")
        chosen = [c[0] for c in candidates]
    done: dict = {}
    for result in chosen:
        for key in result.matched:
            done[key] = done.get(key, 0) + 1
    planned = set()
    for index, hole in enumerate(truth.holes):
        if hole.kind == "jig":
            continue
        planned.add(("hole", index))
        if hole.counter[0] and hole.counter[1]:
            planned.add(("counter", index))
    planned |= {("box", i) for i in range(len(truth.boxes))}
    planned |= {("route", i) for i in range(len(truth.routes))}
    left_out = {("hole", key[1]) for key in chosen[0].elsewhere if key[0] == "edge_through"}
    for key in sorted(planned - left_out):
        if done.get(key, 0) == 0:
            problems.append(f"{truth.name}: {key[0]} {key[1]} of the plan is in no program")
        elif done[key] > 1:
            problems.append(f"{truth.name}: {key[0]} {key[1]} of the plan is in {done[key]} programs")
    return problems


def truths(entries: Iterable[Any], worktops: Iterable[Any] = (), profile: Any = None) -> dict:
    """``{(entry index, role) or ("worktop", ID): Truth}`` for every drilled panel and worktop of an export (with the
    export's machine profile: the passes of the Formniture designs too)."""
    found = {}
    for number, entry in enumerate(entries):
        parts = {p.role: p for p in entry.cabinet.parts()}
        for role in entry.plan.roles():
            name = f"{entry.part_id(role)} {parts[role].display_name}".strip()
            found[(number, role)] = truth_of_part(parts[role], entry.plan, name, profile)
    pairs: dict = {}
    for job in worktops:
        key = job.part_id or job.stem.rsplit("__", 1)[0]
        pairs.setdefault(key, {})["bottom" if job.stem.endswith("__bottom") else "top"] = job
    for key, pair in pairs.items():
        found[("worktop", key)] = truth_of_worktop(pair.get("top"), pair.get("bottom"))
    return found
