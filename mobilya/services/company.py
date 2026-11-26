"""The workshop's identity and standing quote terms, kept once in the preferences (customer quote).

``Company`` is what heads every quote: name, address, phone, e-mail, web, tax office and number,
bank and IBAN, and a logo. The logo is copied into ``<user data>/Freeniture/company`` under a name
made from its content, so changing the logo later never changes a quote already kept in the
history. ``QuoteTerms`` are the terms printed on every quote (advance, payment, delivery, warranty,
what the price includes and excludes); until the user edits them they are sensible defaults in the
interface language.

Older preferences had the company as free text (``quote_company``: the name, then one detail per
line) and the terms as free text (``quote_terms``); they are read when the new keys are missing.

Pure Python: no FreeCAD, no Qt.
"""
from dataclasses import asdict, dataclass, fields
import hashlib
from pathlib import Path
import re
from typing import Any

from mobilya.errors import FurnitureError
from mobilya.i18n import tr

COMPANY_KEY = "company"                 # preference: dict of Company
TERMS_KEY = "quote_conditions"          # preference: dict of QuoteTerms
LOGO_FOLDER = "company"
LOGO_TYPES = (".png", ".jpg", ".jpeg")
MAX_LOGO_BYTES = 8 * 1024 * 1024
TERM_FIELDS = ("payment", "delivery", "warranty", "included", "excluded", "other")


@dataclass
class Company:
    name: str = ""
    address: str = ""
    phone: str = ""
    email: str = ""
    web: str = ""
    tax_office: str = ""
    tax_number: str = ""
    bank: str = ""
    iban: str = ""
    logo: str = ""                      # absolute path of the kept copy; "" = none

    @property
    def empty(self) -> bool:
        return not any(str(getattr(self, f.name)).strip() for f in fields(self) if f.name != "logo")

    def contact(self) -> str:
        """Phone · e-mail · web on one line."""
        return " · ".join(bit.strip() for bit in (self.phone, self.email, self.web) if bit.strip())

    def tax(self) -> str:
        bits = []
        if self.tax_office.strip():
            office = self.tax_office.strip()
            bits.append(office if re.search(r"(?i)(vergi|v\.\s*d|tax)", office)
                        else tr("{office} Tax Office", office=office))
        if self.tax_number.strip():
            bits.append(tr("Tax no. {number}", number=self.tax_number.strip()))
        return " · ".join(bits)

    def bank_line(self) -> str:
        iban = format_iban(self.iban)
        return " · ".join(bit for bit in (self.bank.strip(), f"IBAN {iban}" if iban else "") if bit)

    def details(self) -> list[str]:
        """The lines under the name at the head of a quote."""
        lines = [line.strip() for line in self.address.splitlines() if line.strip()]
        return [line for line in [*lines, self.contact(), self.tax()] if line]

    def text(self) -> str:
        """The company as plain text (the quote history's summary; older quotes kept only this)."""
        return "\n".join(line for line in [self.name.strip(), *self.details(), self.bank_line()] if line)

    def to_json(self) -> dict[str, str]:
        return {key: str(value).strip() for key, value in asdict(self).items()}

    @classmethod
    def from_json(cls, data: Any) -> "Company":
        if not isinstance(data, dict):
            return cls()
        return cls(**{f.name: str(data.get(f.name, "") or "").strip() for f in fields(cls)})

    @classmethod
    def from_text(cls, text: str) -> "Company":
        """The older free-text company: the name first, then one detail per line, sorted into the fields."""
        lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
        if not lines:
            return cls()
        company = cls(name=lines[0])
        address = []
        for line in lines[1:]:
            compact = re.sub(r"\s", "", line).upper()
            if re.search(r"TR\d{2}\d{5,}", compact) or re.match(r"(?i)\s*iban\b", line):
                company.iban = company.iban or re.sub(r"(?i)^\s*iban\s*:?\s*", "", line)
            elif "@" in line and not company.email:
                company.email = line
            elif re.match(r"(?i)^(https?://|www\.)", line) and not company.web:
                company.web = line
            elif re.search(r"(?i)\b(tel|telefon|gsm|phone)\b", line) or re.fullmatch(r"[+\d\s()\-/]{7,}", line):
                company.phone = company.phone + (" · " if company.phone else "") + line
            elif re.search(r"(?i)(vergi|v\.\s*d\.|vkn|tax)", line):
                company.tax_office = company.tax_office + (" · " if company.tax_office else "") + line
            else:
                address.append(line)
        company.address = "\n".join(address)
        return company


def format_iban(iban: str) -> str:
    """``TR330006100519786457841326`` → ``TR33 0006 1005 1978 6457 8413 26``."""
    compact = re.sub(r"\s", "", iban or "").upper()
    return " ".join(compact[i:i + 4] for i in range(0, len(compact), 4))


@dataclass
class QuoteTerms:
    advance: float = 50.0                # % paid with the order; 0 = none
    payment: str = ""
    delivery: str = ""
    warranty: str = ""
    included: str = ""
    excluded: str = ""
    other: str = ""

    @classmethod
    def defaults(cls) -> "QuoteTerms":
        return cls(50.0, tr("The rest is paid on delivery, in cash or by bank transfer."),
                   tr("4 weeks from the order confirmation and the advance payment."),
                   tr("2 years on workmanship and materials; hinges and runners carry their maker's warranty."),
                   tr("Measuring, production, transport and installation."),
                   tr("Built-in appliances, sink and tap, electrical and plumbing work, wall and floor repairs."))

    def payment_text(self) -> str:
        advance = tr("{rate} % advance with the order.", rate=_percent(self.advance)) if self.advance > 0 else ""
        return " ".join(bit for bit in (advance, self.payment.strip()) if bit)

    def to_json(self) -> dict[str, Any]:
        return {"advance": float(self.advance), **{name: str(getattr(self, name)).strip() for name in TERM_FIELDS}}

    @classmethod
    def from_json(cls, data: Any) -> "QuoteTerms":
        if not isinstance(data, dict):
            return cls.defaults()
        try:
            advance = min(100.0, max(0.0, float(data.get("advance", 0) or 0)))
        except (TypeError, ValueError):
            advance = 0.0
        return cls(advance, *(str(data.get(name, "") or "").strip() for name in TERM_FIELDS))


def _percent(value: float) -> str:
    from mobilya import i18n
    return str(int(value)) if float(value).is_integer() else i18n.number(value)


def company_of(prefs: Any) -> Company:
    """The workshop's identity: the preference, else the older free-text block, else the labels' name; the logo
    of the labels when the quote has none."""
    data = prefs.get(COMPANY_KEY, {})
    if isinstance(data, dict) and data:
        company = Company.from_json(data)
    else:
        company = Company.from_text(str(prefs.get("quote_company", "") or prefs.get("label_company", "") or ""))
    if not company.logo:
        label_logo = str(prefs.get("label_logo", "") or "")
        if label_logo and Path(label_logo).is_file():
            company.logo = label_logo
    return company


def terms_of(prefs: Any) -> QuoteTerms:
    """The standing quote terms: the preference, else the defaults with the older free-text terms as "other"."""
    data = prefs.get(TERMS_KEY, {})
    if isinstance(data, dict) and data:
        return QuoteTerms.from_json(data)
    terms = QuoteTerms.defaults()
    terms.other = str(prefs.get("quote_terms", "") or "").strip()
    return terms


def keep_logo(source: Path, data_dir: Path) -> Path:
    """Copy a PNG or JPG logo into the user data folder (named by its content, so a kept quote's logo never
    changes) and return the copy's path."""
    source = Path(source)
    if source.suffix.lower() not in LOGO_TYPES:
        raise FurnitureError(tr("The logo must be a PNG or JPG picture of at most 8 MB."))
    try:
        data = source.read_bytes()
    except OSError as exc:
        raise FurnitureError(tr("The logo could not be read: {path}", path=str(source))) from exc
    if not data or len(data) > MAX_LOGO_BYTES:
        raise FurnitureError(tr("The logo must be a PNG or JPG picture of at most 8 MB."))
    suffix = ".jpg" if source.suffix.lower() == ".jpeg" else source.suffix.lower()
    folder = Path(data_dir) / LOGO_FOLDER
    target = folder / f"logo-{hashlib.sha1(data).hexdigest()[:12]}{suffix}"
    if not target.is_file():
        folder.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(target.name + ".tmp")
        temporary.write_bytes(data)
        temporary.replace(target)
    return target
