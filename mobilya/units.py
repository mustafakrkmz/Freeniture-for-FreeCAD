"""Units shown to people: millimetres (the default) or inches, as fractions or as decimals.

Every value inside Freeniture stays in millimetres: the model, the domain, the files, the JSON data, the CNC
programs and the machine data. Only what people read and type changes: the panel's size fields, the cut
list, the labels, the drawings, the report and the quote. Board and edge-band thicknesses, fittings and
everything drilled (Ø, hole positions on the 32 mm system) keep their millimetres, because the boards
and the fittings are sold and drilled by them.

``size(600)`` is ``"600"`` in millimetres, exactly the text the outputs always wrote (``format(value, spec)``),
so every output in mm stays byte for byte what it was; in inches it is ``"23 5/8″"`` (nearest 1/32) or
``"23.622″"``. A translated template's " mm" after such a value is dropped by ``i18n.tr`` (see
``strip_mm``). ``parse(text)`` reads what people type: ``600``, ``600 mm``, ``60 cm``, ``23 5/8``,
``23-5/8"``, ``23.625 in``, ``2' 3 1/2"``; a bare number is in the unit chosen. Pure Python.
"""
from fractions import Fraction
import math
import re

UNITS = ("mm", "in", "in_dec")      # millimetres | inches with fractions | inches with decimals
UNIT_NAMES = {"mm": "Millimetres (mm)", "in": "Inches, fractions (23 5/8″)", "in_dec": "Inches, decimals (23.625″)"}
INCH = 25.4
FOOT = 12 * INCH
MARK = "″"                          # the inch mark shown (U+2033): never confused with a quotation mark
DENOMINATOR = 32                    # fractions to the nearest 1/32 inch (0.8 mm)
DECIMALS = 3                        # decimal inches to 0.001 inch (0.025 mm)
_unit = "mm"


def set_unit(code: str) -> str:
    """Choose the unit (an unknown code is millimetres); returns the unit in use."""
    global _unit
    _unit = code if code in UNITS else "mm"
    from mobilya import i18n
    i18n.set_unit_mark(MARK if _unit != "mm" else "")
    return _unit


def unit() -> str:
    return _unit


def imperial() -> bool:
    return _unit != "mm"


def symbol() -> str:
    """``mm`` or ``in``: column headers, CSV headers, help texts."""
    return "in" if imperial() else "mm"


def unit_name(code: str) -> str:
    from mobilya.i18n import tr
    return tr(UNIT_NAMES[code])


def fraction_text(inches: float) -> str:
    """``23 5/8``, ``5/8``, ``24``, ``-1 1/2``: the nearest 1/32 inch, reduced."""
    sign = "-" if inches < 0 else ""
    value = Fraction(round(abs(inches) * DENOMINATOR), DENOMINATOR)
    whole, rest = divmod(value, 1)
    if not rest:
        return f"{sign}{int(whole)}"
    part = f"{rest.numerator}/{rest.denominator}"
    return f"{sign}{int(whole)} {part}" if whole else f"{sign}{part}"


def decimal_text(inches: float) -> str:
    text = f"{inches:.{DECIMALS}f}".rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


def inches(value_mm: float) -> str:
    """The value in inches without the mark (fraction or decimal as chosen)."""
    value = float(value_mm) / INCH
    return decimal_text(value) if _unit == "in_dec" else fraction_text(value)


def size(value_mm: float, spec: str = "g") -> str:
    """A size people read: in mm ``format(value, spec)`` (as before), in inches with the mark; with the decimal
    sign of the language (quality round: "551,2" in Turkish, "551.2" in English)."""
    from mobilya import i18n
    if _unit == "mm":
        return i18n.number(value_mm, spec)
    return i18n.decimals(inches(value_mm)) + MARK


def sizes(values, separator: str = " × ", spec: str = "g") -> str:
    """``800 × 720 × 560`` or ``31 1/2″ × 28 3/8″ × 22 1/16″``."""
    return separator.join(size(v, spec) for v in values)


def number(value_mm: float) -> float:
    """A size as a plain number in the chosen unit (CSV columns): mm unchanged, inches to 0.001."""
    if _unit == "mm":
        return value_mm
    return round(float(value_mm) / INCH, DECIMALS)


def mm_suffix() -> str:
    """" mm" after sizes in millimetres; nothing in inches (the size carries its mark)."""
    return "" if imperial() else " mm"


def header(text: str) -> str:
    """A column header or label written with "(mm)" or "mm" for sizes: the unit chosen instead."""
    if _unit == "mm":
        return text
    return text.replace("(mm)", "(in)").replace("mm)", "in)")


# --- typing -------------------------------------------------------------------------------------------
_SUFFIXES = {"mm": 1.0, "cm": 10.0, "m": 1000.0, "in": INCH, "inch": INCH, "inches": INCH, "inç": INCH, "inc": INCH,
             "ft": FOOT, "feet": FOOT, "foot": FOOT}       # quality round (U7): Turkish "inç" too
_NUMBER = r"\d+(?:[.,]\d+)?"
_PART = re.compile(r"\s*(?:(?P<whole>" + _NUMBER + r")\s*[- ]\s*(?P<num>\d+)\s*/\s*(?P<den>\d+)"
                   r"|(?P<num_only>\d+)\s*/\s*(?P<den_only>\d+)|(?P<whole_only>" + _NUMBER + r"))"
                   r"\s*(?P<unit>mm|cm|m|inches|inch|inç|inc|in|feet|foot|ft)?\s*")


def _decimal(text: str, metric: bool) -> float:
    if metric:
        from mobilya.services.numbers import parse_amount
        return parse_amount(text)
    return float(text.replace(",", "."))


def parse(text: str, default: str | None = None) -> float:
    """Millimetres from what someone typed; a bare number is in ``default`` (the unit chosen).

    ``23 5/8``, ``23-5/8″``, ``23.625 in``, ``2' 3 1/2"``, ``5/8``, ``600 mm``, ``60 cm``, ``1,5 m``. Raises
    ValueError for anything else (and for negative or endless values)."""
    default = default or _unit
    cleaned = (text or "").strip().lower()
    for mark in ("″", "”", "“", '"', "''"):
        cleaned = cleaned.replace(mark, " in ")
    for mark in ("′", "’", "'"):
        cleaned = cleaned.replace(mark, " ft ")
    cleaned = cleaned.replace(" ", " ").strip()
    if not cleaned:
        raise ValueError(text)
    total, position, parts, last_unit = 0.0, 0, [], None
    while position < len(cleaned):
        match = _PART.match(cleaned, position)
        if not match or match.end() == position:
            raise ValueError(text)
        whole = match.group("whole") or match.group("whole_only")
        num, den = match.group("num") or match.group("num_only"), match.group("den") or match.group("den_only")
        parts.append((whole, num, den, match.group("unit")))
        position = match.end()
    if len(parts) > 2 or (len(parts) == 2 and (parts[0][3] not in ("ft", "feet", "foot")
                                               or parts[1][3] not in (None, "in", "inch", "inches", "inç", "inc"))):
        raise ValueError(text)                  # only feet and inches go together: 2' 3 1/2"
    for index, (whole, num, den, suffix) in enumerate(parts):
        if suffix is None:
            # Only the last number may go without a unit: "2 ft 3" is 2 ft 3 in; "600" is the default unit.
            if index != len(parts) - 1:
                raise ValueError(text)
            # A fraction is always inches (there are no fractions of a millimetre).
            suffix = "in" if num or last_unit in ("ft", "feet", "foot") or default != "mm" else "mm"
        metric = suffix in ("mm", "cm", "m")
        value = 0.0
        if whole:
            value += _decimal(whole, metric and not num)
        if num:
            if metric or int(den) == 0:
                raise ValueError(text)          # no fractions of a millimetre
            value += int(num) / int(den)
        total += value * _SUFFIXES[suffix]
        last_unit = suffix
    if not math.isfinite(total) or total < 0:
        raise ValueError(text)
    return total


def step(step_mm: float) -> float:
    """A −/+ step in mm for a size field in the unit chosen: 10 mm → 1/2″, 5 mm → 1/4″, 1 mm → 1/16″."""
    if _unit == "mm":
        return step_mm
    for limit, inch in ((10, 0.5), (5, 0.25), (2, 0.125)):
        if step_mm >= limit:
            return inch * INCH
    return INCH / 16
