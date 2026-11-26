"""Translations: English source strings, JSON catalogs per language (``translations/<code>.json``).

``tr("Width")`` returns the text in the active language; placeholders use ``str.format``:
``tr("{count} holes", count=12)``. The catalog key is always the English template, so adding a
language is one JSON file. Pure Python: shared by the domain, the services and FreeCAD.
"""
from functools import cache
import json
import locale
import os
from pathlib import Path
import re

PARAM_PATH = "User parameter:BaseApp/Preferences/Mod/Mobilya"
_DIRECTORY = Path(__file__).resolve().parent / "translations"
# Stage G: a language is there when its catalogue ``translations/<code>.json`` is. Its own name and FreeCAD's
# (English) name for it come from this table; a code not in it is shown as it is.
NAMES = {"en": ("English", "English"), "tr": ("Türkçe", "Turkish"), "de": ("Deutsch", "German"),
         "fr": ("Français", "French"), "es": ("Español", "Spanish"), "it": ("Italiano", "Italian"),
         "pt": ("Português", "Portuguese"), "pt-BR": ("Português (Brasil)", "Portuguese, Brazilian"),
         "nl": ("Nederlands", "Dutch"), "pl": ("Polski", "Polish"), "cs": ("Čeština", "Czech"),
         "sk": ("Slovenčina", "Slovak"), "hu": ("Magyar", "Hungarian"), "ro": ("Română", "Romanian"),
         "bg": ("Български", "Bulgarian"), "el": ("Ελληνικά", "Greek"), "ru": ("Русский", "Russian"),
         "uk": ("Українська", "Ukrainian"), "sr": ("Српски", "Serbian"), "hr": ("Hrvatski", "Croatian"),
         "sl": ("Slovenščina", "Slovenian"), "sv": ("Svenska", "Swedish"), "nb": ("Norsk bokmål", "Norwegian"),
         "da": ("Dansk", "Danish"), "fi": ("Suomi", "Finnish"), "ar": ("العربية", "Arabic"),
         "fa": ("فارسی", "Persian"), "az": ("Azərbaycanca", "Azerbaijani"), "ka": ("ქართული", "Georgian"),
         "zh-CN": ("简体中文", "Chinese Simplified"), "zh-TW": ("繁體中文", "Chinese Traditional"),
         "ja": ("日本語", "Japanese"), "ko": ("한국어", "Korean"), "id": ("Bahasa Indonesia", "Indonesian"),
         "vi": ("Tiếng Việt", "Vietnamese")}


def available_languages() -> dict[str, str]:
    """English (the source) and every language whose catalogue file is present, by their own names."""
    found = {"en": NAMES["en"][0]}
    for path in sorted(_DIRECTORY.glob("*.json")):
        code = path.stem
        if re.fullmatch(r"[a-z]{2,3}(-[A-Za-z]{2,4})?", code) and code != "en":
            found[code] = NAMES.get(code, (code, code))[0]
    return found


LANGUAGES = available_languages()
FREECAD_LANGUAGES = {NAMES.get(code, (code, code))[1]: code for code in LANGUAGES}
_catalog: dict[str, str] = {}
_language = "en"
_unit_mark = ""         # stage F: the inch mark while sizes are shown in inches (mobilya.units)


@cache
def load_catalog(code: str) -> dict[str, str]:
    """The catalog of one language (read once; treat as read-only)."""
    if code == "en":
        return {}
    path = _DIRECTORY / f"{code}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def set_language(code: str) -> str:
    global _catalog, _language
    _language = code if code in LANGUAGES else "en"
    _catalog = load_catalog(_language)
    return _language


def language() -> str:
    return _language


# --- numbers people read ---------------------------------------------------------------------------------
# Quality round: one display rule for decimals. The languages below write a decimal comma and group thousands
# with a dot ("1.500,25"); English writes "1,500.25". Only what people read follows it: screens, PDFs, labels and
# messages. Machine files (generic CSV, DXF, G-code, MPR, JSON) keep the dot, they never go through these helpers.
DECIMAL_COMMA = frozenset({"tr", "de", "fr", "es", "it", "pt", "pt-BR", "nl", "pl", "cs", "sk", "hu", "ro", "bg",
                           "el", "ru", "uk", "sr", "hr", "sl", "sv", "nb", "da", "fi", "az", "ka", "id", "vi"})
# A decimal point between digits that is not part of a date (17.10.2026), a version (v1.2), a name (file_1.5) or a
# number already grouped the other way (1.500,25).
_POINT = re.compile(r"(?<![\w.,])(\d+)\.(\d+)(?![.,]?\d)")
# A placeholder value that is only a number or sizes ("551.2", "820 × 551.2", "3.5×16", "-0.5"): a value with
# letters in it (a label, a path, a message) is the user's text and is left as it is.
_NUMERIC = re.compile(r"[\s\d.×x/+\-−–()″%]*\d\.\d[\s\d.×x/+\-−–()″%]*")
_NUMBER_LIST = re.compile(r"\s*-?\d+(?:\.\d+)?(?:\s*,\s+-?\d+(?:\.\d+)?)+\s*")     # "100, 634.7, 1169.3"


def decimal_comma(code: str | None = None) -> bool:
    """True when the language (default: the active one) writes a decimal comma."""
    return (code or _language) in DECIMAL_COMMA


def _swap(text: str) -> str:
    """``1,500.25`` → ``1.500,25``: a number formatted by Python, in the decimal-comma style."""
    return text.replace(",", "\0").replace(".", ",").replace("\0", ".")


def number(value: float, spec: str = "g") -> str:
    """A number people read, in the active language: ``number(551.2)`` is "551.2" in English and "551,2" in
    Turkish; ``spec`` is Python's (``".2f"``, ``",.2f"`` with thousands groups)."""
    text = format(value, spec)
    return _swap(text) if decimal_comma() else text


def money(value: float) -> str:
    """An amount with two decimals and thousands groups: "1,500.00" in English, "1.500,00" in Turkish."""
    return number(value, ",.2f")


def decimals(text: str) -> str:
    """Decimal points between digits in a finished text, written the way the active language writes them
    ("12.55 m²" → "12,55 m²" in Turkish). Dates, versions, names and already grouped numbers are left alone."""
    return _POINT.sub(r"\1,\2", text) if decimal_comma() and "." in text else text


class _Decimal(float):
    """A float placeholder of ``tr``: formatted by the template's own spec, then with the language's decimal sign."""

    def __format__(self, spec: str) -> str:
        return _swap(float.__format__(self, spec))


def _local(value: object) -> object:
    if isinstance(value, float):
        return _Decimal(value)
    if isinstance(value, str) and "." in value:
        if "," not in value and _NUMERIC.fullmatch(value):
            return decimals(value)
        if _NUMBER_LIST.fullmatch(value):
            # "100, 634.7, 1169.3" would read as "100, 634,7, 1169,3": the items are separated by semicolons.
            return "; ".join(decimals(item.strip()) for item in value.split(","))
    return value


def tr(text: str, **values: object) -> str:
    """Translate; ``"context|Text"`` separates identical English words with different meanings.

    In a decimal-comma language a number given as a placeholder (a float, or a text that is only a number or sizes
    such as ``f"{area:.2f}"``) is shown with the decimal comma."""
    template = _catalog.get(text)
    if template is None:
        template = text.split("|", 1)[1] if "|" in text and not text.startswith("|") else text
    if not values:
        return template
    if _language in DECIMAL_COMMA:
        values = {key: _local(value) for key, value in values.items()}
    text = template.format(**values)
    # Stage F: a size shown in inches carries its mark; the template's " mm" after it is dropped.
    return text.replace(_unit_mark + " mm", _unit_mark) if _unit_mark else text


def coverage(code: str) -> float:
    """Share (0–1) of Freeniture's texts the catalogue of a language translates (English: 1)."""
    if code == "en":
        return 1.0
    # November 2026: measured against the Turkish catalogue, which translates every text (the tests see to it);
    # reading every source file for the texts (``translations.keys.all_keys``) took seconds each time.
    keys = [key for key, value in load_catalog("tr").items() if value]
    catalog = load_catalog(code)
    return sum(1 for key in keys if catalog.get(key)) / len(keys) if keys else 1.0


def set_unit_mark(mark: str) -> None:
    """Called by ``mobilya.units.set_unit``: the mark of sizes in inches ("" in millimetres)."""
    global _unit_mark
    _unit_mark = mark


def _freecad_preference() -> str | None:
    try:
        import FreeCAD
    except ImportError:
        return None
    own = FreeCAD.ParamGet(PARAM_PATH).GetString("Language", "auto")
    if own in LANGUAGES:
        return own
    return FREECAD_LANGUAGES.get(FreeCAD.ParamGet("User parameter:BaseApp/Preferences/General").GetString("Language"))


def detect_language() -> str:
    """Own preference > FreeCAD's language > MOBILYA_LANG > system locale > English."""
    chosen = _freecad_preference() or os.environ.get("MOBILYA_LANG")
    if not chosen:
        system = (locale.getlocale()[0] or "").lower()
        chosen = "tr" if system.startswith(("tr", "turkish")) else "en"
    return chosen if chosen in LANGUAGES else "en"


def save_preference(code: str) -> None:
    try:
        import FreeCAD
    except ImportError:
        return
    FreeCAD.ParamGet(PARAM_PATH).SetString("Language", code)


set_language(os.environ.get("MOBILYA_LANG", "en"))
