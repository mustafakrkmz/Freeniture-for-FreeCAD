"""Stage E4: workshop time model, hourly rates stored with the prices, quote totals and the quote PDF."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

from dataclasses import replace

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import drilling_plan
from mobilya.domain.hardware import hardware
from mobilya.domain.solid.model import SolidFurniture
from mobilya.errors import FurnitureError
from mobilya.services import labour
from mobilya.services.cutlist import from_model
from mobilya.services.labour import (
    DEFAULT_RATES, LabourSettings, build_quote, cabinet_work, labour_lines, project_work, quote_items,
)
from mobilya.services.materials import load_catalog, save_catalog
from mobilya.services.project import analyze
from mobilya.ui.solid_pdf import SolidSheet
from tests.helpers import ROOT_CATALOG, model_at, pdf_page_count


def models():
    first = dict(model_at(Cabinet(door_count=2, back_type="groove"), 0, label="Dolap"), name="Cabinet")
    second = dict(model_at(Cabinet(width=450, height=500, depth=400, shelf_count=0, drawer_count=3), 800,
                           label="Dolap"), name="Cabinet001")          # the same label on purpose
    return [first, second]


def priced_catalog():
    catalog = load_catalog(ROOT_CATALOG)
    catalog = catalog.with_sheet(replace(catalog.sheet_for("Suntalam", 18), price=2400.0, known=True))
    catalog = catalog.with_sheet(replace(catalog.sheet_for("MDF", 8), price=900.0, known=True))
    catalog = catalog.with_sheet(replace(catalog.sheet_for("Suntalam", 16), price=2200.0, known=True))
    catalog.band_prices.update({"0.8": 6.0, "2": 14.0})
    return catalog


def test_settings_merge_defaults_and_ignore_bad_values():
    settings = LabourSettings.from_json({"rates": {"cutting": 750, "drilling": -5, "unknown": 3},
                                         "setup": {"cutting": "x"}, "quote": {"vat": 10}})
    assert settings.rates["cutting"] == 750 and settings.rates["drilling"] == DEFAULT_RATES["drilling"]
    assert "unknown" not in settings.rates and settings.setup["cutting"] == labour.DEFAULT_SETUP["cutting"]
    assert settings.quote["vat"] == 10 and settings.quote["margin"] == labour.DEFAULT_QUOTE["margin"]
    assert LabourSettings.from_json(settings.to_json()) == settings


def test_cabinet_time_counts_what_the_workshop_does():
    spec = Cabinet(door_count=2, back_type="groove")
    rows = from_model(model_at(spec), "M1-D1")
    work = {w.operation: w for w in cabinet_work("M1-D1", rows, spec, 0.0, hardware(spec), sheets=1.0)}
    plan = drilling_plan(spec)
    faces = sum(len(plan.face_views(role)) for role in plan.roles())
    assert work["drilling"].minutes == pytest.approx(len(plan.holes) * labour.HOLE_TIME + faces * labour.FACE_TIME)
    edges = sum(r.band_length + r.band_width for r in rows)
    metres = sum(r.band_meters for r in rows)
    assert work["banding"].minutes == pytest.approx(edges * labour.BAND_EDGE + metres / labour.BAND_FEED)
    assert work["grooving"].minutes > 0 and str(len(plan.grooves)) in work["grooving"].basis
    assert work["assembly"].minutes == pytest.approx(labour.CABINET_ASSEMBLY + len(rows) * labour.PART_ASSEMBLY)
    hinges = next(h for h in hardware(spec) if h.key.startswith("hinge"))
    assert work["hardware"].minutes >= hinges.quantity * labour.HARDWARE_TIME["hinge"]
    cut = len(rows) * 2 * labour.CUT_HANDLING + sum(r.length + r.width for r in rows) / 1000 / labour.SAW_FEED
    assert work["cutting"].minutes == pytest.approx(cut + labour.SHEET_HANDLING + 4 * labour.CUT_HANDLING)


def test_setup_counts_once_and_lines_follow_the_rates():
    analysis = analyze(models(), priced_catalog())
    settings = LabourSettings.from_json({"rates": {"drilling": 1200}, "setup": {"drilling": 30}})
    work = project_work(analysis)
    lines = {line.operation: line for line in labour_lines(work, settings)}
    drilling = sum(w.minutes for w in work if w.operation == "drilling")
    assert lines["drilling"].hours == pytest.approx((drilling + 30) / 60)
    assert lines["drilling"].amount == pytest.approx(lines["drilling"].hours * 1200)
    assert {w.item for w in work} == {"M1-D1", "M1-D2"}       # two items although both are labelled "Dolap"


def test_quote_totals_and_item_prices_add_up():
    catalog = priced_catalog()
    analysis = analyze(models(), catalog)
    chair = SolidFurniture()
    species = replace(catalog.species_for(chair.species), price=30000.0)
    solids = [SolidSheet("Masa", chair, species, "M1-S1")]
    items, material, unpriced = quote_items(analysis, catalog, solids, 0.25)
    assert [key for key, *_ in items] == ["M1-D1", "M1-D2", "M1-S1"]
    assert material == pytest.approx(analysis.cost.total + items[-1][3])
    assert sum(cost for *_, cost in items) == pytest.approx(material, rel=1e-6)
    settings = LabourSettings.from_json({"quote": {"overhead": 10, "margin": 20, "vat": 20}})
    work = project_work(analysis, solids)
    quote = build_quote(items, work, settings, material, "TL", unpriced)
    assert quote.labour == pytest.approx(sum(line.amount for line in labour_lines(work, settings)))
    assert quote.net == pytest.approx((quote.material + quote.labour) * 1.1 * 1.2)
    assert quote.total == pytest.approx(quote.net * 1.2)
    assert sum(item.price for item in quote.items) == pytest.approx(quote.net)
    assert all(item.price > 0 for item in quote.items)


def test_rates_are_saved_with_the_local_prices(tmp_path):
    catalog = load_catalog(ROOT_CATALOG)
    settings = LabourSettings.from_json({"rates": {"assembly": 450}, "quote": {"vat": 18}})
    catalog.labour = settings.to_json()
    local = tmp_path / "materials.local.json"
    save_catalog(catalog, local)
    again = load_catalog(ROOT_CATALOG, local)
    assert LabourSettings.from_json(again.labour) == settings
    assert load_catalog(ROOT_CATALOG).labour == {}


# ---------------------------------------------------------------------- interface and PDF
@pytest.fixture(scope="module")
def qt_app():
    from mobilya.ui.qt import QApplication
    return QApplication.instance() or QApplication([])


def test_cost_tab_shows_labour_and_writes_the_quote(qt_app, tmp_path):
    from tests.test_stage_e1 import close, load, make_window
    window = make_window(tmp_path)
    try:
        load(window)
        panel = window.quote_panel
        operations = [panel.table.item(r, 0).text() for r in range(panel.table.rowCount())]
        assert "Montaj" in operations and "Delme" in operations
        row = next(r for r in range(panel.table.rowCount()) if panel.table.item(r, 0).text() == "Delme")
        before = panel.quote.labour
        panel.table.item(row, 3).setText("1800")
        qt_app.processEvents()
        panel.refresh()
        assert panel.quote.labour > before and window._catalog_dirty
        panel.rate_inputs["vat"].setValue(10)
        assert panel.quote.vat_rate == 10 and "KDV" in panel.totals.text()
        panel.customer.setText("Ayşe Yılmaz, Düzce")
        panel.breakdown.setChecked(True)
        dialog = panel.edit_workshop(run=False)          # the company and terms, kept once in the preferences
        dialog.name.setText("Atölye Mobilya")
        dialog.iban.setText("TR33 0006 1005 1978 6457 8413 26")
        dialog.advance.setValue(40)
        dialog.accept()
        panel.export_quote_path(tmp_path / "teklif.pdf")
        assert pdf_page_count(tmp_path / "teklif.pdf")[0] >= 1
        stored = panel.history.quotes()[0]
        assert stored.company_info["name"] == "Atölye Mobilya" and stored.terms["advance"] == 40
        assert stored.company.startswith("Atölye Mobilya") and not stored.picture      # no FreeCAD: no picture
        window.save_prices()
    finally:
        close(window)
    again = make_window(tmp_path)
    try:
        assert LabourSettings.from_json(again.catalog.labour).rates["drilling"] == 1800
        assert LabourSettings.from_json(again.catalog.labour).quote["vat"] == 10
    finally:
        close(again)


def test_quote_pdf_never_overwrites(qt_app, tmp_path):
    from mobilya.ui.quote_pdf import write_quote_pdf
    analysis = analyze(models(), priced_catalog())
    items, material, unpriced = quote_items(analysis, priced_catalog())
    work = project_work(analysis)
    settings = LabourSettings()
    quote = build_quote(items, work, settings, material, "TL", unpriced)
    target = tmp_path / "teklif.pdf"
    write_quote_pdf(quote, labour_lines(work, settings), target, "Müşteri", "Mutfak")
    with pytest.raises(FurnitureError, match="zaten var"):
        write_quote_pdf(quote, [], target, "", "")
    with pytest.raises(FurnitureError):
        write_quote_pdf(build_quote([], [], settings, 0, "TL"), [], tmp_path / "bos.pdf", "", "")


# ---------------------------------------------------------------------- the customer quote document
def _sample_quote():
    analysis = analyze(models(), priced_catalog())
    items, material, unpriced = quote_items(analysis, priced_catalog())
    work = project_work(analysis)
    settings = LabourSettings()
    return build_quote(items, work, settings, material, "TL", unpriced), labour_lines(work, settings)


def _company(logo: str = ""):
    from mobilya.services.company import Company
    return Company("Atölye Mobilya", "Sanayi Sitesi 4. Blok No 12\nDüzce", "0380 555 11 22", "info@atolye.com",
                   "www.atolye.com", "Düzce", "1234567890", "Ziraat Bankası", "TR330006100519786457841326", logo)


def _picture(path, width=400, height=250, color="#c8a878"):
    from mobilya.ui.qt import QColor, QImage, QPainter
    image = QImage(width, height, QImage.Format.Format_RGB32)
    image.fill(QColor("white"))
    painter = QPainter(image)
    painter.fillRect(width // 4, height // 4, width // 2, height // 2, QColor(color))
    painter.end()
    assert image.save(str(path))
    return path


def test_items_read_as_the_customer_knows_them():
    from mobilya.i18n import tr
    item = labour.item_description(Cabinet(door_count=1, shelf_count=1))
    assert item.startswith(tr("Base cabinet") + " · ") and tr("{count} shelves", count=1) in item
    assert tr("{count} doors", count=1) in item
    assert not labour.item_description(Cabinet(), label=tr("Base cabinet") + " 1").startswith(tr("Base cabinet"))
    assert labour.item_description(Cabinet(), 1400).startswith(tr("Wall cabinet"))


def test_quote_html_heads_with_the_company_and_ends_with_terms_and_signatures():
    from datetime import date
    from mobilya.i18n import tr
    from mobilya.services.company import QuoteTerms
    from mobilya.ui.quote_pdf import quote_html
    quote, lines = _sample_quote()
    terms = QuoteTerms.defaults()
    terms.other = "Ölçü değişirse fiyat yeniden hesaplanır."
    html = quote_html(quote, lines, "Ayşe Yılmaz", "Mutfak", _company(), 15, "Renk beyaz", False, date(2026, 3, 14),
                      "T-2026-0001", terms, {"logo": (300, 100), "picture": (1600, 1000)})
    assert "img://logo" in html and "img://picture" in html and "Atölye Mobilya" in html
    assert "0380 555 11 22 · info@atolye.com · www.atolye.com" in html and "1234567890" in html
    assert "TR33 0006 1005 1978 6457 8413 26" in html and "Ziraat Bankası" in html
    for text in (terms.payment_text(), terms.delivery, terms.warranty, terms.included, terms.excluded, terms.other,
                 tr("Customer acceptance"), tr("I accept this quote and its terms."), tr("Stamp and signature")):
        assert text and text.replace("'", "&#x27;") in html, text
    assert tr("{days} days (until {date})", days=15, date="29.03.2026") in html
    assert html.index(tr("Items")) < html.index(tr("Terms")) < html.index(tr("Customer acceptance"))
    # The customer's copy: no breakdown, no overhead or margin; the workshop's copy has it on a page of its own.
    assert tr("Cost breakdown (internal)") not in html and tr("Overhead {rate} %", rate="20") not in html
    internal = quote_html(quote, lines, "Ayşe", "Mutfak", _company(), breakdown=True, terms=terms)
    assert "page-break-before: always" in internal and tr("Cost breakdown (internal)") in internal
    # Without a logo the company's name leads; without a picture there is none.
    plain = quote_html(quote, lines, "Ayşe", "Mutfak", _company(), terms=terms)
    assert "img://" not in plain and "Atölye Mobilya" in plain


def test_older_company_text_and_terms_are_carried_over(tmp_path):
    from mobilya.services.company import Company, company_of, terms_of
    from mobilya.services.preferences import Preferences
    old = Company.from_text("Atölye Mobilya\nSanayi Sitesi No 12, Düzce\nTel: 0380 555 11 22\ninfo@atolye.com\n"
                            "Düzce V.D. 1234567890\nIBAN: TR33 0006 1005 1978 6457 8413 26")
    assert old.name == "Atölye Mobilya" and old.address == "Sanayi Sitesi No 12, Düzce"
    assert old.phone == "Tel: 0380 555 11 22" and old.email == "info@atolye.com"
    assert old.tax_office == "Düzce V.D. 1234567890" and old.iban.replace(" ", "") == "TR330006100519786457841326"
    prefs = Preferences(tmp_path)
    prefs.set("quote_company", "Atölye Mobilya\nDüzce")
    prefs.set("quote_terms", "%40 kapora")
    assert company_of(prefs).name == "Atölye Mobilya" and company_of(prefs).address == "Düzce"
    assert terms_of(prefs).other == "%40 kapora" and terms_of(prefs).advance == 50
    prefs.set("company", _company().to_json())
    assert company_of(prefs) == _company()
    labels = Preferences(tmp_path / "labels")
    labels.set("label_company", "Etiket Atölyesi")
    assert company_of(labels).name == "Etiket Atölyesi"


def test_the_logo_is_kept_in_the_user_folder(tmp_path):
    from mobilya.services.company import keep_logo
    source = _picture(tmp_path / "logo.png")
    kept = keep_logo(source, tmp_path / "data")
    assert kept.parent == tmp_path / "data" / "company" and kept.read_bytes() == source.read_bytes()
    assert keep_logo(source, tmp_path / "data") == kept                      # the same picture: the same copy
    _picture(source, color="#205d90")
    assert keep_logo(source, tmp_path / "data") != kept and kept.is_file()  # a new logo never replaces the old
    (tmp_path / "logo.gif").write_bytes(b"GIF89a")
    with pytest.raises(FurnitureError):
        keep_logo(tmp_path / "logo.gif", tmp_path / "data")


def test_quote_pdf_with_logo_and_picture_and_without_a_lost_logo(qt_app, tmp_path):
    from datetime import date
    from mobilya.services.company import QuoteTerms
    from mobilya.ui.quote_pdf import write_quote_pdf
    quote, lines = _sample_quote()
    quote.items = quote.items * 30                                         # a long list runs over pages
    logo = _picture(tmp_path / "logo.png", 600, 200, "#205d90")
    picture = _picture(tmp_path / "view.png", 1600, 1000)
    full = write_quote_pdf(quote, lines, tmp_path / "full.pdf", "Ayşe", "Mutfak", _company(str(logo)), 15, "",
                           False, "T-2026-0001", date(2026, 3, 14), QuoteTerms.defaults(), picture)
    assert pdf_page_count(full)[0] >= 2
    lost = write_quote_pdf(quote, lines, tmp_path / "lost.pdf", "Ayşe", "Mutfak",
                           _company(str(tmp_path / "gone.png")), terms=QuoteTerms.defaults(),
                           picture=tmp_path / "gone_too.png")
    (tmp_path / "broken.png").write_bytes(b"not a picture")
    broken = write_quote_pdf(quote, lines, tmp_path / "broken.pdf", "Ayşe", "Mutfak",
                             _company(str(tmp_path / "broken.png")), picture=tmp_path / "broken.png")
    assert pdf_page_count(lost)[0] >= 1 and pdf_page_count(broken)[0] >= 1


def test_quote_history_keeps_company_terms_and_picture(qt_app, tmp_path):
    import json
    from datetime import datetime
    from mobilya.services.company import QuoteTerms
    from mobilya.services.quote_history import QuoteHistory
    from mobilya.ui.quote_pdf import write_stored_quote
    quote, lines = _sample_quote()
    history = QuoteHistory(tmp_path / "quotes")
    picture = _picture(tmp_path / "view.png")
    terms = QuoteTerms.defaults()
    stored = history.add(quote, lines, "T", "Ayşe", "Mutfak", _company().text(), 15, "", False,
                         datetime(2026, 3, 14), company_info=_company().to_json(), terms=terms.to_json(),
                         picture=picture)
    assert stored.picture == "T-2026-0001.png" and history.picture_path(stored).read_bytes() == picture.read_bytes()
    again = history.get(stored.number)
    assert again.company_info == _company().to_json() and QuoteTerms.from_json(again.terms) == terms
    first = write_stored_quote(again, tmp_path / "a.pdf", history)
    second = write_stored_quote(history.get(stored.number), tmp_path / "b.pdf", history)
    assert pdf_page_count(first) == pdf_page_count(second)
    copy = history.duplicate(stored.number, "T", datetime(2026, 4, 1))
    assert history.picture_path(copy) == history.picture_path(stored)
    # A quote kept before the company and terms were: it opens and prints as before.
    old = json.loads(history.path(stored.number).read_text(encoding="utf-8"))
    for key in ("company_info", "terms", "picture"):
        old.pop(key)
    old["number"] = "T-2025-0001"
    history.path("T-2025-0001").write_text(json.dumps(old, ensure_ascii=False), encoding="utf-8")
    assert pdf_page_count(write_stored_quote(history.get("T-2025-0001"), tmp_path / "old.pdf", history))[0] >= 1


def test_company_dialog_keeps_the_details_once(qt_app, tmp_path):
    from mobilya.services.company import company_of, terms_of
    from mobilya.services.preferences import Preferences
    from mobilya.ui.company_dialog import CompanyDialog
    prefs = Preferences(tmp_path)
    prefs.set("quote_company", "Eski Atölye\nDüzce")
    dialog = CompanyDialog(prefs, tmp_path / "data")
    assert dialog.name.text() == "Eski Atölye" and dialog.address.toPlainText() == "Düzce"
    assert not dialog.set_logo(str(tmp_path / "missing.png"))
    assert dialog.set_logo(str(_picture(tmp_path / "logo.png")))
    dialog.tax_number.setText("1234567890")
    dialog.advance.setValue(30)
    dialog.other.setPlainText("Montaj 1 gün sürer.")
    dialog.accept()
    company, terms = company_of(prefs), terms_of(prefs)
    assert company.tax_number == "1234567890" and company.logo.startswith(str(tmp_path / "data"))
    assert terms.advance == 30 and terms.other == "Montaj 1 gün sürer." and terms.warranty
    dialog = CompanyDialog(prefs, tmp_path / "data")
    dialog.payment.setPlainText("")
    dialog.standard_terms()
    assert dialog.payment.toPlainText() and dialog.other.toPlainText() == "Montaj 1 gün sürer."
    dialog.reject()
