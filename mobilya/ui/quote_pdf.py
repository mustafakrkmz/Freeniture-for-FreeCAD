"""The customer quote as a PDF (stage E4, made ready to send): an A4 document a workshop gives its customer.

From the top: the workshop's logo and details, the quote number and dates, the customer, a 3D
picture of the project (when one was taken), the items with what each one is and its size, the
totals with VAT, the terms (validity, payment, delivery, warranty, what is included and what is
not, bank details), the notes, and a signature area for the workshop and the customer's
acceptance. Every page carries its number.

The item prices already contain overhead and margin, so they add up to the net total; VAT is added
at the end. The workshop's own breakdown (materials, labour per operation, overhead, margin) is
optional, starts on a page of its own and is off for the customer.

A missing or unreadable logo or picture never stops the PDF: it is made without them.
"""
from datetime import date, timedelta
from html import escape
import logging
from pathlib import Path
from typing import Any

from mobilya.ui.qt import QFont, QImage, QMarginsF, QPageLayout, QPageSize, QPdfWriter, Qt, QTextDocument, QUrl

from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.services.company import Company, QuoteTerms
from mobilya.services.labour import LabourLine, Quote, operation_name
from mobilya.ui.report import CSS, _print, _table, money
from mobilya.ui.pdf_files import publish, temporary_pdf

LOG = logging.getLogger("mobilya")
QUOTE_CSS = CSS + """
td.total { font-weight: bold; border-bottom: none; }
.big { font-size: 13pt; font-weight: bold; }
.box { border: 1px solid #d7dee8; padding: 6px; }
td.key { color: #697b8f; white-space: nowrap; padding-right: 10px; }
td.grand { font-size: 11pt; font-weight: bold; border-top: 1px solid #263445; border-bottom: none; }
td.panel { background-color: #f3f6fa; padding: 8px; border-bottom: none; }
td.plain { border-bottom: none; padding: 0; }
td.head { border-bottom: 2px solid #205d90; padding: 0 0 6px 0; }
td.sign { border: 1px solid #c3ccd8; padding: 8px; }
"""
LOGO_BOX = (230, 80)          # largest logo on the page, in document pixels (about 61 × 21 mm)
PICTURE_BOX = (560, 250)      # largest project picture: a small kitchen's quote stays on one page
KEEP_PIXELS = 3               # an image is kept at up to 3 × its shown size: sharp in print, small in the file


def _fit(size: tuple[int, int], box: tuple[int, int]) -> tuple[int, int]:
    """The shown size of a picture in ``box``: as large as fits, a small logo at most twice its own size."""
    width, height = max(1, size[0]), max(1, size[1])
    scale = min(box[0] / width, box[1] / height, 2.0)
    return max(1, round(width * scale)), max(1, round(height * scale))


def _img(name: str, size: tuple[int, int], box: tuple[int, int]) -> str:
    width, height = _fit(size, box)
    return f"<img src='img://{name}' width='{width}' height='{height}'>"


def _lines(text: str) -> str:
    return "<br>".join(escape(line.strip()) for line in (text or "").splitlines() if line.strip())


def _pairs(rows: list[tuple[str, str]]) -> str:
    """Key and value rows without a header (the terms, the quote's dates)."""
    body = "".join(f"<tr><td class='key'>{escape(key)}</td><td>{_lines(value)}</td></tr>"
                   for key, value in rows if value.strip())
    return f"<table width='100%' cellspacing='0'>{body}</table>"


def _header(company: Company, logo: tuple[int, int] | None) -> str:
    """The workshop: the logo on the left and its details on the right; without a logo the name leads."""
    details = company.details()
    block = (f"<span class='big'>{escape(company.name)}</span>" if company.name.strip() else "") + \
        ("<br><span class='muted'>" + "<br>".join(escape(line) for line in details) + "</span>" if details else "")
    if logo is None and not block:
        return ""
    if logo is None:
        cells = f"<td class='head' valign='bottom'>{block}</td>"
    else:
        cells = (f"<td class='head' valign='middle'>{_img('logo', logo, LOGO_BOX)}</td>"
                 f"<td class='head' align='right' valign='middle'><p align='right'>{block}</p></td>")
    return f"<table width='100%' cellspacing='0'><tr>{cells}</tr></table><p></p>"


def quote_html(quote: Quote, lines: list[LabourLine], customer: str, project: str, company: Company | str = "",
               validity_days: int = 15, notes: str = "", breakdown: bool = False, today: date | None = None,
               number: str = "", terms: QuoteTerms | None = None,
               images: dict[str, tuple[int, int]] | None = None) -> str:
    """The quote page. ``company`` is the workshop (older quotes kept it as text: name, then one detail per line);
    ``terms`` None prints the validity only (older quotes had their terms in the notes); ``images`` gives the pixel
    size of the pictures the document holds (``logo``, ``picture``): those not given are left out."""
    today = today or date.today()
    until = today + timedelta(days=int(validity_days))
    currency = quote.currency
    company = company if isinstance(company, Company) else Company.from_text(company or "")
    images = images or {}
    html = [_header(company, images.get("logo"))]
    # The title, the number and the dates; the customer and the project.
    facts = ([(tr("Quote no"), number)] if number else []) + \
        [(tr("Date"), f"{today:%d.%m.%Y}"), (tr("Valid until"), f"{until:%d.%m.%Y}")]
    html.append(f"<h1>{escape(tr('Quote'))}" + (f" {escape(number)}" if number else "") + "</h1>")
    who = (f"<span class='muted'>{escape(tr('Customer'))}</span><br><b>{_lines(customer) or '—'}</b>" +
           (f"<br><br><span class='muted'>{escape(tr('Project'))}</span><br>{escape(project)}" if project else ""))
    html.append(f"<table width='100%' cellspacing='0'><tr><td class='panel' width='58%' valign='top'>{who}</td>"
                f"<td class='plain' width='4%'></td><td class='plain' valign='top'>{_pairs(facts)}</td></tr></table>")
    if "picture" in images:
        html.append(f"<p align='center'>{_img('picture', images['picture'], PICTURE_BOX)}</p>"
                    f"<p align='center' class='muted'>{escape(tr('Illustration: colours and textures may differ.'))}"
                    "</p>")
    # The items and the totals.
    html.append(f"<h2>{escape(tr('Items'))}</h2>")
    rows = [[str(index), item.name, item.description, f"{money(item.price)} {currency}"]
            for index, item in enumerate(quote.items, 1)]
    html.append(_table([tr("No"), tr("Item"), tr("Description"), tr("Price")], rows, {0, 3}, wrap={1, 2}))
    if quote.unpriced:       # quality round (U14): never claim the material is included when it was not priced
        included = tr("Material prices are not entered yet: the prices include workmanship only.")
    else:
        included = tr("Prices include material and workmanship; VAT is added below.")
    totals = (f"<table width='100%' cellspacing='0'>"
              f"<tr><td>{escape(tr('Net total'))}</td><td class='n'>{money(quote.net)} {escape(currency)}</td></tr>"
              f"<tr><td>{escape(tr('VAT {rate} %', rate=f'{quote.vat_rate:g}'))}</td>"
              f"<td class='n'>{money(quote.vat)} {escape(currency)}</td></tr>"
              f"<tr><td class='grand'>{escape(tr('Total'))}</td>"
              f"<td class='grand' align='right'>{money(quote.total)} {escape(currency)}</td></tr></table>")
    html.append(f"<p></p><table width='100%' cellspacing='0'><tr><td class='plain' width='52%' valign='bottom'>"
                f"<span class='muted'>{escape(included)}</span></td><td class='plain' width='6%'></td>"
                f"<td class='plain' valign='top'>{totals}</td></tr></table>")
    # The terms.
    validity = tr("{days} days (until {date})", days=int(validity_days), date=f"{until:%d.%m.%Y}")
    rows = [(tr("Validity"), validity)]
    if terms is not None:
        rows += [(tr("Payment"), terms.payment_text()), (tr("Delivery time"), terms.delivery),
                 (tr("Warranty"), terms.warranty), (tr("Included in the price"), terms.included),
                 (tr("Not included in the price"), terms.excluded)]
    rows.append((tr("Bank details"), company.bank_line()))
    if terms is not None:
        rows.append((tr("Other terms"), terms.other))
    html.append(f"<h2>{escape(tr('Terms'))}</h2>" + _pairs(rows))
    if notes.strip():
        html.append(f"<h3>{escape(tr('Notes'))}</h3><p>{_lines(notes)}</p>")
    # The signatures: the workshop gives the quote, the customer accepts it.
    line = "_" * 34
    workshop = (f"<b>{escape(tr('For the workshop'))}</b><br><span class='muted'>{escape(company.name or ' ')}</span>"
                f"<br><br><br><br>{line}<br><span class='muted'>{escape(tr('Stamp and signature'))}</span>")
    accept = (f"<b>{escape(tr('Customer acceptance'))}</b><br><span class='muted'>"
              f"{escape(tr('I accept this quote and its terms.'))}</span><br><br>"
              f"{escape(tr('Name'))}: {line}<br><br>{escape(tr('Date'))}: {line}<br><br>"
              f"{escape(tr('Signature'))}: {line}")
    html.append(f"<p></p><table width='100%' cellspacing='0'><tr><td class='sign' width='48%' valign='top'>"
                f"{workshop}</td><td class='plain' width='4%'></td><td class='sign' width='48%' valign='top'>"
                f"{accept}</td></tr></table>")
    if breakdown:            # for the workshop only: on a page of its own, never on the customer's part
        html.append(f"<h2 style='page-break-before: always'>{escape(tr('Cost breakdown (internal)'))}</h2>")
        if quote.unpriced:
            html.append("<p class='warn'>" + escape(tr("{count} materials have no price in the catalogue; enter "
                                                       "their prices before sending this quote.",
                                                       count=quote.unpriced)) + "</p>")
        rows = [[tr("Materials"), "", f"{money(quote.material)} {currency}"]]
        rows += [[operation_name(line.operation), tr("{hours} h × {rate}", hours=f"{line.hours:.2f}",
                                                     rate=money(line.rate)), f"{money(line.amount)} {currency}"]
                 for line in lines]
        rows += [[tr("Overhead {rate} %", rate=f"{quote.overhead_rate:g}"), "", f"{money(quote.overhead)} {currency}"],
                 [tr("Margin {rate} %", rate=f"{quote.margin_rate:g}"), "", f"{money(quote.margin)} {currency}"],
                 [tr("Net total"), "", f"{money(quote.net)} {currency}"]]
        html.append(_table([tr("Item"), tr("Basis"), tr("Amount")], rows, {2}))
    return "".join(html)


def check_quote_target(target: Path) -> None:
    if not target.is_absolute() or target.suffix.lower() != ".pdf":
        raise FurnitureError(tr("An absolute .pdf output path is required."))
    if target.exists():
        raise FurnitureError(tr("The PDF file already exists; choose another name."))


def trim_white(image: QImage, margin: float = 0.03) -> QImage:
    """The picture without the white around the model (FreeCAD's fitted view leaves a wide border), keeping a thin
    margin. Looked for on a small copy, so it stays quick for a large capture."""
    small = image.scaled(160, 160, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.FastTransformation)
    width, height = small.width(), small.height()
    if width < 2 or height < 2:
        return image
    rows, columns = [], []
    for y in range(height):
        for x in range(width):
            color = small.pixelColor(x, y)
            if min(color.red(), color.green(), color.blue()) < 245:
                rows.append(y)
                columns.append(x)
    if not rows:
        return image
    sx, sy = image.width() / width, image.height() / height
    pad = round(max(image.width(), image.height()) * margin)
    left = max(0, int(min(columns) * sx) - pad)
    top = max(0, int(min(rows) * sy) - pad)
    right = min(image.width(), int((max(columns) + 1) * sx) + pad)
    bottom = min(image.height(), int((max(rows) + 1) * sy) + pad)
    return image.copy(left, top, right - left, bottom - top)


def load_image(path: str | Path | None, box: tuple[int, int], trim: bool = False) -> QImage | None:
    """A PNG or JPG for the page, made no larger than it is needed; None when there is none or it cannot be read."""
    if not path:
        return None
    try:
        if not Path(path).is_file():
            return None
        image = QImage(str(path))
    except (OSError, ValueError):
        return None
    if image.isNull():
        LOG.warning("The picture %s could not be read; the quote is made without it", path)
        return None
    if trim:
        image = trim_white(image)
    width, height = _fit((image.width(), image.height()), box)
    if image.width() > width * KEEP_PIXELS:
        image = image.scaled(width * KEEP_PIXELS, height * KEEP_PIXELS, Qt.AspectRatioMode.KeepAspectRatio,
                             Qt.TransformationMode.SmoothTransformation)
    return image


def write_quote_pdf(quote: Quote, lines: list[LabourLine], target: Path, customer: str, project: str,
                    company: Company | str = "", validity_days: int = 15, notes: str = "", breakdown: bool = False,
                    number: str = "", today: date | None = None, terms: QuoteTerms | None = None,
                    picture: Path | None = None) -> str:
    check_quote_target(target)
    if not quote.items:
        raise FurnitureError(tr("The quote needs at least one cabinet or piece."))
    company = company if isinstance(company, Company) else Company.from_text(company or "")
    target.parent.mkdir(parents=True, exist_ok=True)
    with temporary_pdf(target) as temporary:
        writer = QPdfWriter(str(temporary))
        writer.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Portrait,
                                         QMarginsF(18, 16, 18, 16), QPageLayout.Unit.Millimeter))
        writer.setResolution(150)
        if writer.logicalDpiY() != writer.resolution():  # PySide2 reports 72 dpi whatever is set
            writer.setResolution(writer.logicalDpiY())
        writer.setTitle(tr("Quote") + (f" {number}" if number else "") + (f" — {project}" if project else ""))
        writer.setCreator(company.name or "FreeCAD Freeniture")
        document = QTextDocument()
        font = QFont("Segoe UI")
        font.setPointSizeF(9)
        document.setDefaultFont(font)
        document.setDefaultStyleSheet(QUOTE_CSS)
        sizes = {}
        for name, path, box in (("logo", company.logo, LOGO_BOX), ("picture", picture, PICTURE_BOX)):
            image = load_image(path, box, trim=name == "picture")
            if image is not None:
                document.addResource(QTextDocument.ResourceType.ImageResource, QUrl(f"img://{name}"), image)
                sizes[name] = (image.width(), image.height())
        document.setHtml(quote_html(quote, lines, customer, project, company, validity_days, notes, breakdown, today,
                                    number, terms, sizes))
        try:
            _print(document, writer)
        finally:
            del writer
        publish(temporary, target)
    return str(target)


def write_stored_quote(stored: Any, target: Path, history: Any = None) -> str:
    """The PDF of a quote kept in the history, exactly as it was made: its number, date, prices, company, terms and
    picture (older quotes: their company text, and the terms that were in their notes)."""
    company = Company.from_json(stored.company_info) if stored.company_info else stored.company
    terms = QuoteTerms.from_json(stored.terms) if stored.terms else None
    picture = history.picture_path(stored) if history is not None else None
    return write_quote_pdf(stored.to_quote(), stored.to_lines(), target, stored.customer, stored.project, company,
                           stored.validity_days, stored.notes, stored.breakdown, stored.number, stored.day, terms,
                           picture)
