"""The blank of a box as a DXF R12 file for the box maker (November 2026): ``CUT`` the outline (red), ``CREASE`` the
fold lines (blue, dashed), ``PRINT`` the box's label on its first long panel (its code as text, a Code 128 barcode
and a QR code, drawn as filled SOLIDs so any plotter or printing plate takes them) and ``NOTE`` the box's data
beside the blank. mm, x right, y up; the blank as ``domain.carton`` lays it out."""
from dataclasses import dataclass, field

from mobilya.domain.carton import ASCII, Blank
from mobilya.services.barcodes import BarcodeError, code128_modules, qr_matrix

LAYERS = (("CUT", 1, "CONTINUOUS"), ("CREASE", 5, "DASHED"), ("PRINT", 7, "CONTINUOUS"), ("NOTE", 8, "CONTINUOUS"))
MARGIN = 10.0               # mm round the label inside its panel
MIN_BAR = 0.25              # mm: the narrowest bar a scanner reads from cardboard print
MIN_MODULE = 0.5            # mm: the smallest QR module
QR_QUIET = 2                # modules of quiet zone round the QR code
LABEL = (190.0, 90.0)       # mm: the label's largest size (smaller on a small panel)


@dataclass(frozen=True)
class BoxLabel:
    """What is printed on a box: its code (barcode), the QR text and a few lines of text."""
    code: str
    qr: str
    lines: tuple[str, ...] = ()


@dataclass
class _Drawing:
    entities: list[str] = field(default_factory=list)

    def line(self, x1: float, y1: float, x2: float, y2: float, layer: str) -> None:
        self.entities += ["0", "LINE", "8", layer, "10", _n(x1), "20", _n(y1), "30", "0", "11", _n(x2), "21", _n(y2),
                          "31", "0"]

    def polyline(self, points, layer: str) -> None:
        self.entities += ["0", "POLYLINE", "8", layer, "66", "1", "10", "0", "20", "0", "30", "0", "70", "1"]
        for x, y in points:
            self.entities += ["0", "VERTEX", "8", layer, "10", _n(x), "20", _n(y), "30", "0"]
        self.entities += ["0", "SEQEND", "8", layer]

    def box(self, x: float, y: float, w: float, h: float, layer: str) -> None:
        """A filled rectangle (a SOLID: its corners in the zigzag order DXF wants)."""
        self.entities += ["0", "SOLID", "8", layer, "10", _n(x), "20", _n(y), "30", "0", "11", _n(x + w), "21", _n(y),
                          "31", "0", "12", _n(x), "22", _n(y + h), "32", "0", "13", _n(x + w), "23", _n(y + h),
                          "33", "0"]

    def text(self, x: float, y: float, height: float, value: str, layer: str) -> None:
        clean = "".join(ch if 32 <= ord(ch) < 127 else "?" for ch in value.translate(ASCII))
        self.entities += ["0", "TEXT", "8", layer, "10", _n(x), "20", _n(y), "30", "0", "40", _n(height), "1", clean]


def _n(value: float) -> str:
    return format(round(value, 3), "g")


def label_fits(item: Blank, label: BoxLabel) -> list[str]:
    """Which of the label's codes do not fit the panel at a size a scanner reads: "barcode", "qr"."""
    return [key for key, ok in _layout(item, label)[1].items() if not ok]


def _layout(item: Blank, label: BoxLabel):
    """(the places of the text, barcode and QR code, which of them fit) on side panel 0."""
    px, py, pw, ph = item.panel(0)
    w, h = min(pw - 2 * MARGIN, LABEL[0]), min(ph - 2 * MARGIN, LABEL[1])        # the label in the panel's middle
    x0, y0 = px + (pw - w) / 2, py + (ph - h) / 2
    try:
        matrix = qr_matrix(label.qr) if label.qr else None
    except BarcodeError:
        matrix = None
    try:
        bars = code128_modules(label.code) if label.code else None
    except BarcodeError:
        bars = None
    qr_side = min(h, 70.0, w * 0.4) if matrix else 0.0
    qr_ok = bool(matrix) and qr_side / (len(matrix) + 2 * QR_QUIET) >= MIN_MODULE
    if not qr_ok:
        qr_side = 0.0
    left = w - qr_side - (MARGIN if qr_side else 0.0)
    bar_w = min(left, 100.0)
    bar_h = min(18.0, h * 0.35)
    bar_ok = bool(bars) and bar_w / len(bars) >= MIN_BAR and bar_h >= 8
    places = {"qr": (x0 + w - qr_side, y0 + (h - qr_side) / 2, qr_side), "bar": (x0, y0, bar_w, bar_h),
              "text": (x0, y0 + (bar_h + 3 if bar_ok else 0.0), left, h - (bar_h + 3 if bar_ok else 0.0)),
              "frame": (x0 - 4, y0 - 4, w + 8, h + 8)}
    return (places, matrix, bars), {"barcode": bar_ok, "qr": qr_ok}


def carton_dxf(item: Blank, label: BoxLabel | None = None, notes: tuple[str, ...] = ()) -> str:
    """DXF R12 text of the blank, its label printed on it, the notes under it."""
    drawing = _Drawing()
    for outline in item.cuts:
        drawing.polyline(outline, "CUT")
    for x1, y1, x2, y2 in item.creases:
        drawing.line(x1, y1, x2, y2, "CREASE")
    if label is not None:
        (places, matrix, bars), ok = _layout(item, label)
        fx, fy, fw, fh = places["frame"]
        for x1, y1, x2, y2 in ((fx, fy, fx + fw, fy), (fx + fw, fy, fx + fw, fy + fh), (fx + fw, fy + fh, fx, fy + fh),
                               (fx, fy + fh, fx, fy)):
            drawing.line(x1, y1, x2, y2, "PRINT")
        tx, ty, tw, th = places["text"]
        lines = [label.code, *label.lines]
        size = max(2.5, min(8.0, th / (1.6 * max(len(lines), 1)), tw / max(0.75 * max(map(len, lines)), 1)))
        y = ty + th - size * 1.3
        for index, value in enumerate(lines):
            if y < ty:
                break
            drawing.text(tx, y, size * (1.25 if index == 0 else 1.0), value, "PRINT")
            y -= size * 1.6
        if ok["barcode"]:
            bx, by, bw, bh = places["bar"]
            module = bw / len(bars)
            start = None
            for index, dark in enumerate(bars + [False]):
                if dark and start is None:
                    start = index
                elif not dark and start is not None:
                    drawing.box(bx + start * module, by, (index - start) * module, bh, "PRINT")
                    start = None
        if ok["qr"]:
            qx, qy, side = places["qr"]
            count = len(matrix) + 2 * QR_QUIET
            module = side / count
            for r, row in enumerate(matrix):
                y = qy + side - (r + QR_QUIET + 1) * module            # row 0 at the top
                start = None
                for c, dark in enumerate(row + [False]):
                    if dark and start is None:
                        start = c
                    elif not dark and start is not None:
                        drawing.box(qx + (start + QR_QUIET) * module, y, (c - start) * module, module, "PRINT")
                        start = None
    width, height = item.size
    y = -12.0
    for value in notes:
        drawing.text(0, y, 5.0, value, "NOTE")
        y -= 8.0
    tables = ["0", "SECTION", "2", "TABLES",
              "0", "TABLE", "2", "LTYPE", "70", "2",
              "0", "LTYPE", "2", "CONTINUOUS", "70", "0", "3", "Solid line", "72", "65", "73", "0", "40", "0.0",
              "0", "LTYPE", "2", "DASHED", "70", "0", "3", "__ __ __", "72", "65", "73", "2", "40", "15.0",
              "49", "10.0", "49", "-5.0", "0", "ENDTAB",
              "0", "TABLE", "2", "LAYER", "70", str(len(LAYERS))]
    for name, colour, linetype in LAYERS:
        tables += ["0", "LAYER", "2", name, "70", "0", "62", str(colour), "6", linetype]
    tables += ["0", "ENDTAB", "0", "ENDSEC"]
    header = ["0", "SECTION", "2", "HEADER", "9", "$ACADVER", "1", "AC1009", "9", "$INSUNITS", "70", "4",
              "9", "$EXTMIN", "10", "0", "20", _n(y), "30", "0",
              "9", "$EXTMAX", "10", _n(width), "20", _n(height), "30", "0", "0", "ENDSEC"]
    body = ["0", "SECTION", "2", "ENTITIES", *drawing.entities, "0", "ENDSEC", "0", "EOF"]
    return "\n".join(header + tables + body) + "\n"


__all__ = ["BoxLabel", "carton_dxf", "label_fits"]
