"""Quote numbers and the quote history (E+): every quote PDF gets a number and is kept.

Numbers are ``<prefix>-<year>-<sequence>``, e.g. ``T-2026-0001``: the prefix is the user's (default
``T`` for teklif), the sequence starts again at 1 every year. Each quote is one JSON file
``<number>.json`` in ``<user data>/Freeniture/quotes``, outside the add-on and outside the project, so a
quote stays as it was sent even when the project changes:

- a new quote is created with exclusive file creation: two sessions can never write the same
  number, a taken number is skipped;
- what was quoted (items, prices, labour lines, customer, notes, date) never changes afterwards;
  "duplicate" makes a new quote with a new number and today's date;
- only the status changes (draft → sent → accepted / rejected); every change is added to the
  file's own status history, the file is replaced atomically and a file changed by someone else
  since it was read is not overwritten.

Pure Python: no FreeCAD, no Qt.
"""
from dataclasses import asdict, dataclass, field, replace
from datetime import date, datetime, timedelta
import json
import logging
import os
from pathlib import Path
import re
import shutil
from typing import Any

from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.services.labour import LabourLine, Quote, QuoteItem

LOG = logging.getLogger("mobilya")
FORMAT = "mobilya-quote"
VERSION = 1
FOLDER = "quotes"
DEFAULT_PREFIX = "T"
MAX_PREFIX = 6
STATUSES = ("draft", "sent", "accepted", "rejected")
NUMBER = re.compile(r"([A-Z0-9]{1,6})-(\d{4})-(\d{4,6})")


def status_names() -> dict[str, str]:
    return {"draft": tr("draft"), "sent": tr("sent"), "accepted": tr("accepted"), "rejected": tr("rejected")}


def clean_prefix(text: str | None) -> str:
    """Upper-case ASCII letters and digits, at most 6; empty → ``T``."""
    folded = (text or "").translate(str.maketrans("çğıöşüâîûÇĞİÖŞÜÂÎÛ", "cgiosuaiuCGIOSUAIU")).upper()
    return re.sub(r"[^A-Z0-9]", "", folded)[:MAX_PREFIX] or DEFAULT_PREFIX


def quote_number(prefix: str, year: int, sequence: int) -> str:
    return f"{clean_prefix(prefix)}-{int(year):04d}-{int(sequence):04d}"


@dataclass
class StoredQuote:
    number: str
    created: str                           # ISO date and time of the quote
    customer: str = ""
    project: str = ""
    company: str = ""
    notes: str = ""
    validity_days: int = 15
    breakdown: bool = False
    status: str = "draft"
    quote: dict = field(default_factory=dict)
    lines: list = field(default_factory=list)
    history: list = field(default_factory=list)      # [{"status": ..., "at": ISO time}]
    copied_from: str = ""
    # The customer quote: the company (with its logo) and the terms as they were when the quote was made, and the
    # project's 3D picture (a file next to the quote). Older quotes have none of these: ``company`` text is used.
    company_info: dict = field(default_factory=dict)
    terms: dict = field(default_factory=dict)
    picture: str = ""

    @property
    def day(self) -> date:
        return datetime.fromisoformat(self.created).date()

    @property
    def valid_until(self) -> date:
        return self.day + timedelta(days=int(self.validity_days))

    @property
    def total(self) -> float:
        return self.to_quote().total

    @property
    def currency(self) -> str:
        return str(self.quote.get("currency", ""))

    def to_quote(self) -> Quote:
        data = dict(self.quote)
        items = [QuoteItem(**item) for item in data.pop("items", [])]
        return Quote(items, **data)

    def to_lines(self) -> list[LabourLine]:
        return [LabourLine(**line) for line in self.lines]

    def to_json(self) -> dict[str, Any]:
        return {"format": FORMAT, "version": VERSION, **asdict(self)}

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> "StoredQuote":
        if not isinstance(data, dict) or data.get("format") != FORMAT:
            raise ValueError("not a Freeniture quote")
        known = {key: data[key] for key in cls.__dataclass_fields__ if key in data}
        stored = cls(**known)
        if not NUMBER.fullmatch(stored.number) or stored.status not in STATUSES:
            raise ValueError("bad quote number or status")
        stored.to_quote()                  # every stored quote must still open
        return stored

    @classmethod
    def of(cls, number: str, quote: Quote, lines: list[LabourLine], customer: str, project: str, company: str,
           validity_days: int, notes: str, breakdown: bool, when: datetime) -> "StoredQuote":
        data = asdict(quote)
        return cls(number, when.isoformat(timespec="seconds"), customer, project, company, notes,
                   int(validity_days), bool(breakdown), "draft", data, [asdict(line) for line in lines],
                   [{"status": "draft", "at": when.isoformat(timespec="seconds")}])


class QuoteHistory:
    """The quotes in one folder (``<user data>/Freeniture/quotes``)."""

    def __init__(self, folder: Path):
        self.folder = Path(folder)

    def path(self, number: str) -> Path:
        if not NUMBER.fullmatch(number or ""):
            raise FurnitureError(tr("Quote number {number} is not valid.", number=number))
        return self.folder / f"{number}.json"

    def quotes(self) -> list[StoredQuote]:
        """Every readable quote, newest first; broken files are skipped (and logged), never deleted."""
        found = []
        if not self.folder.is_dir():
            return found
        for path in self.folder.glob("*.json"):
            if not NUMBER.fullmatch(path.stem):
                continue
            try:
                found.append(StoredQuote.from_json(json.loads(path.read_text(encoding="utf-8"))))
            except (OSError, ValueError, TypeError, KeyError):
                LOG.exception("Quote file %s could not be read; it is left as it is", path)
        return sorted(found, key=lambda q: (q.created, q.number), reverse=True)

    def get(self, number: str) -> StoredQuote:
        try:
            return StoredQuote.from_json(json.loads(self.path(number).read_text(encoding="utf-8")))
        except FileNotFoundError as exc:
            raise FurnitureError(tr("Quote {number} was not found.", number=number)) from exc
        except (OSError, ValueError, TypeError, KeyError) as exc:
            raise FurnitureError(tr("Quote {number} could not be read.", number=number)) from exc

    def next_number(self, prefix: str, year: int | None = None) -> str:
        """The number the next quote of this prefix and year gets (taken numbers and gaps are never reused)."""
        prefix, year = clean_prefix(prefix), int(year or date.today().year)
        highest = 0
        if self.folder.is_dir():
            for path in self.folder.iterdir():
                match = NUMBER.fullmatch(path.stem.split(".")[0])
                if match and match.group(1) == prefix and int(match.group(2)) == year:
                    highest = max(highest, int(match.group(3)))
        return quote_number(prefix, year, highest + 1)

    def picture_path(self, stored: StoredQuote) -> Path | None:
        """The 3D picture kept with a quote, when it has one and the file is still there."""
        if not stored.picture or Path(stored.picture).name != stored.picture:
            return None
        path = self.folder / stored.picture
        return path if path.is_file() else None

    def _create(self, stored: StoredQuote, prefix: str, picture: Path | None = None) -> StoredQuote:
        self.folder.mkdir(parents=True, exist_ok=True)
        year = datetime.fromisoformat(stored.created).year
        for _ in range(1000):
            number = self.next_number(prefix, year)
            stored = replace(stored, number=number, picture=f"{number}.png" if picture else stored.picture)
            try:
                with self.path(stored.number).open("x", encoding="utf-8") as stream:
                    json.dump(stored.to_json(), stream, ensure_ascii=False, indent=1)
            except FileExistsError:      # another session took the number a moment ago: take the next one
                continue
            if picture:
                try:
                    shutil.copyfile(picture, self.folder / stored.picture)
                except OSError:          # the quote is kept; its PDF is made without the picture
                    LOG.exception("The picture of quote %s could not be kept", stored.number)
            return stored
        raise FurnitureError(tr("No free quote number was found."))

    def add(self, quote: Quote, lines: list[LabourLine], prefix: str, customer: str = "", project: str = "",
            company: str = "", validity_days: int = 15, notes: str = "", breakdown: bool = False,
            when: datetime | None = None, company_info: dict | None = None, terms: dict | None = None,
            picture: Path | None = None) -> StoredQuote:
        """Keep a new quote under the next number (status: draft), with the company and terms of that moment and
        a copy of the project's picture (``<number>.png``) when one was taken."""
        when = when or datetime.now()
        stored = StoredQuote.of("", quote, lines, customer, project, company, validity_days, notes, breakdown, when)
        stored = replace(stored, company_info=dict(company_info or {}), terms=dict(terms or {}))
        return self._create(stored, prefix, picture if picture and Path(picture).is_file() else None)

    def duplicate(self, number: str, prefix: str, when: datetime | None = None) -> StoredQuote:
        """The same items and prices as a new quote: new number, today's date, draft."""
        when = when or datetime.now()
        old = self.get(number)
        moment = when.isoformat(timespec="seconds")
        copy = replace(old, number="", created=moment, status="draft",
                       history=[{"status": "draft", "at": moment}], copied_from=old.number)
        return self._create(copy, prefix)

    def set_status(self, number: str, status: str, when: datetime | None = None) -> StoredQuote:
        """Change only the status; the change is added to the quote's own history."""
        if status not in STATUSES:
            raise FurnitureError(tr("Unknown quote status."))
        path = self.path(number)
        try:
            raw = path.read_text(encoding="utf-8")
        except FileNotFoundError as exc:
            raise FurnitureError(tr("Quote {number} was not found.", number=number)) from exc
        stored = StoredQuote.from_json(json.loads(raw))
        if stored.status == status:
            return stored
        moment = (when or datetime.now()).isoformat(timespec="seconds")
        stored = replace(stored, status=status, history=[*stored.history, {"status": status, "at": moment}])
        temporary = path.with_name(f".{path.stem}.{os.getpid()}.tmp")
        temporary.write_text(json.dumps(stored.to_json(), ensure_ascii=False, indent=1), encoding="utf-8")
        try:
            if path.read_text(encoding="utf-8") != raw:      # changed by someone else since it was read
                raise FurnitureError(tr("Quote {number} was changed elsewhere; open the history again.",
                                        number=number))
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
        return stored
