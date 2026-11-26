"""SVG preview of one machined face (stage E3): what the machine will cut, before it cuts it.

The face is drawn as the machine sees it (the machine profile's origin, mirroring and turning),
with the origin marked, holes (blind blue, through dark, counterbores dashed), grooves and
pockets (orange), cut-outs (red) and, when given, the simulated tool path: feed moves as thin
lines, rapid moves dashed. Plain SVG 1.1, millimetres, opens in any browser.
"""
from html import escape

from mobilya.services.machining import DEFAULT_PROFILE, FaceJob, MachineProfile, Placement

MARGIN = 20.0
COLORS = {"blind": "#2d6fb3", "through": "#1d2633", "counter": "#2d6fb3", "pocket_hole": "#8e44ad",
          "groove": "#e67e22", "pocket": "#e67e22", "cutout": "#c0392b", "feed": "#16a085", "rapid": "#95a5a6",
          "outline": "#263445", "panel": "#f6efe2"}


def _n(value: float) -> str:
    return format(round(value, 3), "g")


def job_svg(job: FaceJob, profile: MachineProfile = DEFAULT_PROFILE, moves=None) -> str:
    place = Placement.of(job, profile)
    x0, y0, x1, y1 = place.panel
    reach = max((t.diameter for t in profile.tools), default=0) if moves else 0
    left, bottom = x0 - MARGIN - reach, y0 - MARGIN - reach
    width, height = x1 - x0 + 2 * (MARGIN + reach), y1 - y0 + 2 * (MARGIN + reach) + 14
    stroke = max(width, height) / 900
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{_n(width)}mm" height="{_n(height)}mm" '
             f'viewBox="{_n(left)} {_n(-(bottom + height))} {_n(width)} {_n(height)}">',
             f"<title>{escape(job.part_id + ' ' + job.title)}</title>",
             f'<rect x="{_n(left)}" y="{_n(-(bottom + height))}" width="{_n(width)}" height="{_n(height)}" fill="white"/>',
             f'<text x="{_n(x0)}" y="{_n(-(y1 + MARGIN * 0.4))}" font-family="Segoe UI, Arial, sans-serif" '
             f'font-size="{_n(min(12.0, width / 40))}" fill="#263445">{escape(job.part_id + "  " + job.title)}</text>',
             '<g transform="scale(1,-1)">',
             f'<rect x="{_n(x0)}" y="{_n(y0)}" width="{_n(x1 - x0)}" height="{_n(y1 - y0)}" fill="{COLORS["panel"]}" '
             f'stroke="{COLORS["outline"]}" stroke-width="{_n(stroke * 2)}"/>']
    if job.outline:     # K+: a mitred worktop: the rectangle it is cut from (above) and its real outline
        points = " ".join(f"{_n(px)},{_n(py)}" for px, py in (place.point(u, v) for u, v in job.outline))
        parts.append(f'<polygon points="{points}" fill="#e2d6bf" stroke="{COLORS["outline"]}" '
                     f'stroke-width="{_n(stroke * 2.5)}"/>')
    for area in job.areas:
        color = COLORS.get(area.kind, COLORS["pocket"])
        if area.angle:
            points = " ".join(f"{_n(px)},{_n(py)}" for px, py in (place.point(u, v) for u, v in area.corners()))
            parts.append(f'<polygon points="{points}" fill="{color}" fill-opacity="0.25" stroke="{color}" '
                         f'stroke-width="{_n(stroke * 1.5)}"/>')
            continue
        ax0, ay0, ax1, ay1 = place.rect(area.x0, area.y0, area.x1, area.y1)
        if getattr(area, "curved", False):          # November 2026: a round or elliptic cut-out
            parts.append(f'<ellipse cx="{_n((ax0 + ax1) / 2)}" cy="{_n((ay0 + ay1) / 2)}" rx="{_n((ax1 - ax0) / 2)}" '
                         f'ry="{_n((ay1 - ay0) / 2)}" fill="{color}" fill-opacity="0.25" stroke="{color}" '
                         f'stroke-width="{_n(stroke * 1.5)}"/>')
            continue
        parts.append(f'<rect x="{_n(ax0)}" y="{_n(ay0)}" width="{_n(ax1 - ax0)}" height="{_n(ay1 - ay0)}" '
                     f'fill="{color}" fill-opacity="0.25" stroke="{color}" stroke-width="{_n(stroke * 1.5)}"/>')
    for cut in getattr(job, "designs", ()):       # November 2026: a Formniture design, its tool's centre lines
        from formniture.domain import paths as P
        points = P.sample(P.Path(tuple(cut.vertices), cut.closed), 0.3)
        if cut.closed:
            points.append(points[0])
        line = " ".join(f"{_n(px)},{_n(py)}" for px, py in (place.point(u, v) for u, v in points))
        color = COLORS["cutout"] if cut.through else COLORS["groove"]
        fill = f'fill="{color}" fill-opacity="0.15"' if cut.kind == "floor" else 'fill="none"'
        parts.append(f'<polyline points="{line}" {fill} stroke="{color}" stroke-width="{_n(stroke * 1.5)}"/>')
    for bore in job.bores:
        x, y = place.point(bore.x, bore.y)
        if bore.angled is not None:
            dx, dy = place.vector(*bore.angled)
            parts.append(f'<line x1="{_n(x)}" y1="{_n(y)}" x2="{_n(x + dx * bore.depth)}" y2="{_n(y + dy * bore.depth)}" '
                         f'stroke="{COLORS["pocket_hole"]}" stroke-width="{_n(stroke * 2)}"/>')
            continue
        kind = "through" if bore.through else "groove" if bore.kind == "pocket" else "blind"
        parts.append(f'<circle cx="{_n(x)}" cy="{_n(y)}" r="{_n(bore.diameter / 2)}" fill="{COLORS[kind]}" '
                     f'fill-opacity="{0.85 if bore.through else 0.45}" stroke="{COLORS[kind]}" '
                     f'stroke-width="{_n(stroke)}"/>')
        if bore.counter_diameter:
            parts.append(f'<circle cx="{_n(x)}" cy="{_n(y)}" r="{_n(bore.counter_diameter / 2)}" fill="none" '
                         f'stroke="{COLORS["counter"]}" stroke-dasharray="{_n(stroke * 3)}" stroke-width="{_n(stroke)}"/>')
    for move in moves or ():
        kind = "rapid" if move.kind == "rapid" else "feed"
        points = move.points()
        if len(points) < 2 or all(abs(a[0] - b[0]) < 1e-9 and abs(a[1] - b[1]) < 1e-9 for a, b in zip(points, points[1:])):
            continue
        path = " ".join(f"{_n(px)},{_n(py)}" for px, py, _ in points)
        dash = f' stroke-dasharray="{_n(stroke * 4)}"' if kind == "rapid" else ""
        parts.append(f'<polyline points="{path}" fill="none" stroke="{COLORS[kind]}" stroke-width="{_n(stroke * 0.8)}"'
                     f'{dash} stroke-opacity="0.8"/>')
    # The machine origin: a small cross with X and Y arrows.
    size = min(30.0, (x1 - x0) / 6, (y1 - y0) / 3)
    parts.append(f'<path d="M0,0 L{_n(size)},0 M0,0 L0,{_n(size)}" stroke="#c0392b" stroke-width="{_n(stroke * 2.5)}"/>')
    parts.append(f'<circle cx="0" cy="0" r="{_n(size / 8)}" fill="#c0392b"/>')
    parts.append("</g></svg>")
    return "\n".join(parts) + "\n"


def sheet_svg(sheet, profile: MachineProfile = DEFAULT_PROFILE, moves=None) -> str:
    """E+: a whole sheet as the machine sees it: parts with their IDs, operations and the tool paths."""
    job = sheet.face_job()
    place = Placement.of(job, profile)
    x0, y0, x1, y1 = place.panel
    left, bottom = x0 - MARGIN, y0 - MARGIN
    width, height = x1 - x0 + 2 * MARGIN, y1 - y0 + 2 * MARGIN + 40
    stroke = max(width, height) / 1400
    font = max(9.0, min(width, height) / 90)
    title = f"{sheet.sheet_id}  {sheet.material} {sheet.thickness:g} mm  {sheet.length:g} x {sheet.width:g}"
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{_n(width / 4)}mm" height="{_n(height / 4)}mm" '
             f'viewBox="{_n(left)} {_n(-(bottom + height))} {_n(width)} {_n(height)}">',
             f"<title>{escape(title)}</title>",
             f'<rect x="{_n(left)}" y="{_n(-(bottom + height))}" width="{_n(width)}" height="{_n(height)}" fill="white"/>',
             f'<text x="{_n(x0)}" y="{_n(-(y1 + MARGIN * 0.6))}" font-family="Segoe UI, Arial, sans-serif" '
             f'font-size="{_n(font * 1.6)}" fill="#263445">{escape(title)}</text>',
             '<g transform="scale(1,-1)">',
             f'<rect x="{_n(x0)}" y="{_n(y0)}" width="{_n(x1 - x0)}" height="{_n(y1 - y0)}" fill="#ece4d4" '
             f'stroke="{COLORS["outline"]}" stroke-width="{_n(stroke * 2)}"/>']
    labels = []
    for part in sheet.parts:
        px0, py0, px1, py1 = place.rect(*part.rect)
        parts.append(f'<rect x="{_n(px0)}" y="{_n(py0)}" width="{_n(px1 - px0)}" height="{_n(py1 - py0)}" '
                     f'fill="{COLORS["panel"]}" stroke="{COLORS["outline"]}" stroke-width="{_n(stroke * 1.5)}"/>')
        from mobilya.services.sheet_cnc import label_box
        lx0, ly0, lx1, ly1 = place.rect(*label_box(sheet, part))      # E++: beside a cut-out holding parts
        labels.append((part.part_id, (lx0 + lx1) / 2, (ly0 + ly1) / 2, min(lx1 - lx0, ly1 - ly0)))
    for area in job.areas:
        ax0, ay0, ax1, ay1 = place.rect(area.x0, area.y0, area.x1, area.y1)
        color = COLORS.get(area.kind, COLORS["pocket"])
        if getattr(area, "curved", False):          # November 2026: a round or elliptic cut-out
            parts.append(f'<ellipse cx="{_n((ax0 + ax1) / 2)}" cy="{_n((ay0 + ay1) / 2)}" rx="{_n((ax1 - ax0) / 2)}" '
                         f'ry="{_n((ay1 - ay0) / 2)}" fill="{color}" fill-opacity="0.3" stroke="{color}" '
                         f'stroke-width="{_n(stroke)}"/>')
            continue
        parts.append(f'<rect x="{_n(ax0)}" y="{_n(ay0)}" width="{_n(ax1 - ax0)}" height="{_n(ay1 - ay0)}" '
                     f'fill="{color}" fill-opacity="0.3" stroke="{color}" stroke-width="{_n(stroke)}"/>')
    for bore in job.bores:
        x, y = place.point(bore.x, bore.y)
        kind = "through" if bore.through else "blind"
        parts.append(f'<circle cx="{_n(x)}" cy="{_n(y)}" r="{_n(bore.diameter / 2)}" fill="{COLORS[kind]}" '
                     f'fill-opacity="{0.85 if bore.through else 0.5}"/>')
    for move in moves or ():
        points = move.points()
        if len(points) < 2 or all(abs(a[0] - b[0]) < 1e-9 and abs(a[1] - b[1]) < 1e-9 for a, b in zip(points, points[1:])):
            continue
        kind = "rapid" if move.kind == "rapid" else "feed"
        color = "#c0392b" if move.op == "CONTOUR" and kind == "feed" else COLORS[kind]
        dash = f' stroke-dasharray="{_n(stroke * 6)}"' if kind == "rapid" else ""
        path = " ".join(f"{_n(px)},{_n(py)}" for px, py, _ in points)
        parts.append(f'<polyline points="{path}" fill="none" stroke="{color}" stroke-width="{_n(stroke)}"{dash} '
                     f'stroke-opacity="0.7"/>')
    size = min(60.0, (x1 - x0) / 20)
    parts.append(f'<path d="M0,0 L{_n(size)},0 M0,0 L0,{_n(size)}" stroke="#c0392b" stroke-width="{_n(stroke * 3)}"/>')
    parts.append(f'<circle cx="0" cy="0" r="{_n(size / 8)}" fill="#c0392b"/>')
    parts.append("</g>")
    for text, cx, cy, room in labels:      # upright text over the flipped drawing
        size_text = max(font * 0.8, min(font * 2.2, room / 6))
        for paint in (f'fill="white" stroke="white" stroke-width="{_n(size_text / 6)}"', 'fill="#263445"'):
            parts.append(f'<text x="{_n(cx)}" y="{_n(-cy)}" text-anchor="middle" dominant-baseline="middle" '
                         f'font-family="Segoe UI, Arial, sans-serif" font-size="{_n(size_text)}" font-weight="bold" '
                         f'{paint}>{escape(text)}</text>')
    parts.append("</svg>")
    return "\n".join(parts) + "\n"
