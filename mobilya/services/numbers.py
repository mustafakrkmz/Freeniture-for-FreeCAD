"""Numbers typed by people: Turkish and English habits both work.

"1.250" and "1.250,50" are Turkish (dot groups thousands), "1,250.50" is English, "2,5" and "2.5"
are both two and a half. A dot followed by exactly three digits groups thousands; a single comma is a
decimal comma. Pure Python: used by the price and labour tables. Stage F: ``parse_length`` reads lengths in
millimetres or inches (``mobilya.units``).
"""
import math
import re

_GROUPED_DOTS = re.compile(r"[1-9]\d{0,2}(\.\d{3})+")
_GROUPED_COMMAS = re.compile(r"[1-9]\d{0,2}(,\d{3}){2,}")


def parse_amount(text: str) -> float:
    """A non-negative number from what the user typed; raises ValueError for anything else."""
    cleaned = (text or "").strip().replace(" ", "").replace("\u00a0", "").replace("₺", "")
    cleaned = re.sub(r"(?i)(tl|try)$", "", cleaned)
    if not cleaned:
        return 0.0
    if "," in cleaned and "." in cleaned:
        decimal = "," if cleaned.rfind(",") > cleaned.rfind(".") else "."
        group = "." if decimal == "," else ","
        cleaned = cleaned.replace(group, "").replace(decimal, ".")
    elif "." in cleaned and _GROUPED_DOTS.fullmatch(cleaned):
        cleaned = cleaned.replace(".", "")
    elif "," in cleaned:
        cleaned = cleaned.replace(",", "") if _GROUPED_COMMAS.fullmatch(cleaned) else cleaned.replace(",", ".")
    value = float(cleaned)
    if value < 0 or not math.isfinite(value):
        raise ValueError(cleaned)
    return value


def parse_length(text: str, unit: str | None = None) -> float:
    """Stage F: a length in mm from what the user typed: mm, cm, m, inches (fractions or decimals) or feet and
    inches; a bare number is in ``unit`` (default: the unit chosen, see ``mobilya.units``). Raises ValueError."""
    from mobilya import units
    return units.parse(text, unit)
