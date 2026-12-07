"""The computer's region (December 2026): a first catalogue that fits the country, not only Turkey.

A workshop that has not set its own currency or chosen a material library yet gets those of the region its computer
is set to (Windows: the user's format locale; elsewhere the ``LC_ALL``/``LANG`` locale): Turkey keeps TL and the
Turkish sheets alone, the United States and Canada get the 4 × 8 ft sheets, every other country the international
set. The workshop's own choices always win (⚙ › Materials and edge bands). Pure Python, never raises.
"""
from functools import lru_cache
import locale
import os
import re

EURO = {"AT", "BE", "BG", "CY", "DE", "EE", "ES", "FI", "FR", "GR", "HR", "IE", "IT", "LT", "LU", "LV", "MT", "NL", "PT",
        "SI", "SK", "AD", "MC", "SM", "VA", "ME", "XK"}
CURRENCIES = {"TR": "TL", "US": "USD", "CA": "CAD", "GB": "GBP", "AU": "AUD", "NZ": "NZD", "CH": "CHF", "LI": "CHF",
              "SE": "SEK", "NO": "NOK", "DK": "DKK", "IS": "ISK", "PL": "PLN", "CZ": "CZK", "HU": "HUF", "RO": "RON",
              "RS": "RSD", "BA": "BAM", "MK": "MKD", "AL": "ALL", "UA": "UAH", "RU": "RUB", "BY": "BYN", "GE": "GEL",
              "AZ": "AZN", "AM": "AMD", "KZ": "KZT", "UZ": "UZS", "IL": "ILS", "SA": "SAR", "AE": "AED", "QA": "QAR",
              "KW": "KWD", "BH": "BHD", "OM": "OMR", "JO": "JOD", "LB": "LBP", "IQ": "IQD", "IR": "IRR", "EG": "EGP",
              "MA": "MAD", "DZ": "DZD", "TN": "TND", "LY": "LYD", "ZA": "ZAR", "NG": "NGN", "KE": "KES", "IN": "INR",
              "PK": "PKR", "BD": "BDT", "CN": "CNY", "HK": "HKD", "TW": "TWD", "JP": "JPY", "KR": "KRW", "SG": "SGD",
              "MY": "MYR", "ID": "IDR", "TH": "THB", "VN": "VND", "PH": "PHP", "MX": "MXN", "BR": "BRL", "AR": "ARS",
              "CL": "CLP", "CO": "COP", "PE": "PEN"}
# Windows' long locale names ("English_United States") for the countries a short code cannot be read from.
_NAMES = {"turkish": "TR", "türkiye": "TR", "turkey": "TR", "united states": "US", "canada": "CA",
          "united kingdom": "GB", "germany": "DE", "france": "FR", "italy": "IT", "spain": "ES", "netherlands": "NL",
          "austria": "AT", "switzerland": "CH", "australia": "AU", "poland": "PL"}
FOUR_BY_EIGHT = {"US", "CA"}        # the 4 × 8 ft sheets are the usual ones there


def _windows_locale() -> str:
    try:
        import ctypes
        buffer = ctypes.create_unicode_buffer(85)
        if ctypes.windll.kernel32.GetUserDefaultLocaleName(buffer, 85):
            return buffer.value
    except (AttributeError, OSError, ValueError):
        pass
    return ""


def region_of(name: str) -> str:
    """The country code a locale name gives: "de-DE", "en_US.UTF-8", "English_United States.1252" → "DE", "US",
    "US"; "" when none."""
    text = str(name or "").split(".")[0].split("@")[0]
    found = re.fullmatch(r"[A-Za-z]{2,3}[-_](?:[A-Za-z]{4}[-_])?([A-Za-z]{2})", text)
    if found:
        return found.group(1).upper()
    lowered = text.casefold()
    return next((code for word, code in _NAMES.items() if word in lowered), "")


@lru_cache(maxsize=1)
def system_region() -> str:
    """The computer's country code ("TR", "US"…; "" when it cannot be told). ``MOBILYA_REGION`` sets it by hand."""
    own = os.environ.get("MOBILYA_REGION", "").strip().upper()
    if own:
        return own
    for name in (_windows_locale() if os.name == "nt" else "", os.environ.get("LC_ALL", ""),
                 os.environ.get("LC_MONETARY", ""), os.environ.get("LANG", "")):
        if code := region_of(name):
            return code
    try:
        return region_of(locale.getlocale()[0] or "")
    except (ValueError, TypeError):
        return ""


def currency(region: str | None = None) -> str:
    """The currency written after prices for a region: TL in Turkey (as Freeniture always wrote it), else the ISO
    code ("EUR", "USD"…); "EUR" for a country not known."""
    code = system_region() if region is None else region
    if code in EURO:
        return "EUR"
    return CURRENCIES.get(code, "TL" if code == "" and _turkish_language() else "EUR")


def libraries(region: str | None = None) -> list[str]:
    """The material libraries a new workshop starts with: none in Turkey (the shipped sheets are Turkish), the 4 × 8
    ft sheets in the United States and Canada, the international set elsewhere."""
    code = system_region() if region is None else region
    if code == "TR" or (code == "" and _turkish_language()):
        return []
    return ["na"] if code in FOUR_BY_EIGHT else ["eu"]


def _turkish_language() -> bool:
    from mobilya import i18n
    return i18n.language() == "tr"
