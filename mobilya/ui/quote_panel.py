"""Labour and quote in the Cost tab (stage E4).

``QuoteController`` belongs to ``MobilyaApp``: under the material cost it shows the workshop time
per operation (what was counted, hours, the user's hourly rate and setup time), overhead, margin
and VAT, the totals, and writes the quote PDF. Rates live in the catalogue and are saved with the
prices ("Save prices"), outside the add-on.
"""
from pathlib import Path
from typing import Any

from mobilya import i18n
from mobilya.i18n import tr
from mobilya.services.quote_history import DEFAULT_PREFIX, FOLDER, QuoteHistory, clean_prefix
from mobilya.services.company import company_of, terms_of
from mobilya.services.labour import (
    LabourSettings, build_quote, labour_lines, operation_name, project_work, quote_items, summed_bases,
)
from mobilya.ui.fields import NumberBox, NumberField
from mobilya.ui.qt import (
    QCheckBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QObject, QPushButton, Qt, QTableWidget, QTableWidgetItem,
    QTimer, QVBoxLayout, QWidget,
)
from mobilya.ui.quote_pdf import check_quote_target, write_stored_quote
from mobilya.ui.report import money
from mobilya.services.numbers import parse_amount
from mobilya.ui import fields

EDITABLE = {3: "rates", 4: "setup"}


class QuoteController(QObject):
    def __init__(self, app: Any) -> None:
        super().__init__()
        self.app = app
        self.quote = None
        self.lines = []
        self.history = QuoteHistory(app.settings.data_dir / FOLDER)     # E+: numbered quotes, kept
        layout = app.cost_tab.layout()
        layout.addWidget(self._build())
        # Wood prices or the form may have changed while another tab was shown.
        app.tabs.currentChanged.connect(lambda index: self.refresh() if app.tabs.widget(index) is app.cost_tab
                                        else None)
        self.refresh()

    @property
    def settings(self) -> LabourSettings:
        return LabourSettings.from_json(self.app.catalog.labour)

    def _store(self, settings: LabourSettings) -> None:
        self.app.catalog.labour = settings.to_json()
        self.app._catalog_dirty = True

    # ------------------------------------------------------------------ layout
    def _build(self) -> QWidget:
        box = QWidget()
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 6, 0, 0)
        title = QLabel(tr("Labour and quote"))
        title.setStyleSheet("font-weight: 650; font-size: 10.5pt;")
        layout.addWidget(title)
        hint = QLabel(tr("Workshop time is estimated from the cut list, banding, holes, grooves, worktops, assembly "
                         "and hardware. Double-click an hourly rate or a setup time to enter yours; they are saved "
                         "with the prices."))
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        headers = [tr("Operation"), tr("What was counted"), tr("Hours"), tr("Rate / hour"), tr("Setup min"),
                   tr("Amount")]
        self.table = QTableWidget(0, len(headers))
        self.table.setHorizontalHeaderLabels(headers)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.itemChanged.connect(self._edited)
        layout.addWidget(self.table, 1)
        measured = QHBoxLayout()
        self.factor_label = QLabel("")
        self.factor_label.setObjectName("hint")
        self.factor_label.setWordWrap(True)
        measured.addWidget(self.factor_label, 1)
        self.timesheet_button = QPushButton(tr("Time sheet CSV"))
        self.timesheet_button.setToolTip(tr("Freeniture's estimate per operation with an empty column for the minutes "
                                            "you measure in the workshop"))
        self.timesheet_button.clicked.connect(self.export_timesheet)
        measured.addWidget(self.timesheet_button)
        self.timesheet_detail = QCheckBox(tr("per cabinet"))
        self.timesheet_detail.setToolTip(tr("One row per cabinet and operation, with its type and material: from "
                                            "many such sheets Freeniture also suggests factors per cabinet type and "
                                            "per material. Write the minutes of each cabinet's own work (no setup)."))
        self.timesheet_detail.setChecked(bool(self.app.prefs.get("timesheet_detail", False)))
        self.timesheet_detail.toggled.connect(lambda on: self.app.prefs.set("timesheet_detail", bool(on)))
        measured.addWidget(self.timesheet_detail)
        self.measured_button = QPushButton(tr("Measured times…"))
        self.measured_button.setToolTip(tr("Read filled time sheets and see how far the estimate is off; you decide "
                                           "which corrections to use"))
        self.measured_button.clicked.connect(self.import_measured)
        measured.addWidget(self.measured_button)
        layout.addLayout(measured)
        rates = QHBoxLayout()
        self.rate_inputs: dict[str, NumberBox] = {}
        for key, text, maximum in (("overhead", tr("Overhead"), 300), ("margin", tr("Margin"), 300),
                                   ("vat", tr("VAT"), 100), ("validity", tr("Valid for"), 365)):
            box_input = NumberBox(0, maximum, 1, 1 if key != "validity" else 0, " %" if key != "validity" else
                                  " " + tr("days"))
            box_input.valueChanged.connect(lambda value, k=key: self._rate_changed(k, value))
            self.rate_inputs[key] = box_input
            rates.addWidget(QLabel(text))
            rates.addWidget(NumberField(box_input))
        rates.addStretch()
        layout.addLayout(rates)
        self.totals = QLabel("")
        self.totals.setWordWrap(True)
        self.totals.setStyleSheet("font-weight: 600;")
        layout.addWidget(self.totals)
        row = QHBoxLayout()
        row.addWidget(QLabel(tr("Customer")))
        self.customer = QLineEdit()
        self.customer.setPlaceholderText(tr("name and address"))
        row.addWidget(self.customer, 2)
        row.addWidget(QLabel(tr("Notes")))
        self.notes = QLineEdit()
        self.notes.setPlaceholderText(tr("e.g. delivery and installation included"))
        row.addWidget(self.notes, 2)
        self.breakdown = QCheckBox(tr("Add the cost breakdown"))
        self.breakdown.setToolTip(tr("For your own files: materials, labour per operation, overhead and margin. "
                                     "Leave it off for the customer."))
        row.addWidget(self.breakdown)
        self.picture = QCheckBox(tr("3D picture"))
        self.picture.setToolTip(tr("A picture of the project from the 3D view (isometric, white background) under "
                                   "the customer's name"))
        self.picture.setChecked(bool(self.app.prefs.get("quote_picture", True)))
        self.picture.toggled.connect(lambda on: self.app.prefs.set("quote_picture", bool(on)))
        row.addWidget(self.picture)
        self.quote_button = QPushButton(tr("Quote PDF"))
        self.quote_button.setObjectName("primary")
        self.quote_button.clicked.connect(self.export_quote)
        row.addWidget(self.quote_button)
        layout.addLayout(row)
        numbers = QHBoxLayout()
        self.number_label = QLabel("")
        self.number_label.setObjectName("hint")
        numbers.addWidget(self.number_label, 1)
        self.history_button = QPushButton(tr("Quote history…"))
        self.history_button.setToolTip(tr("Every quote you made, with its number and status; open one again or "
                                          "copy it as a new quote"))
        self.history_button.clicked.connect(self.show_history)
        # Quality round (U14), customer quote: the workshop's details, logo and standing terms, kept once.
        self.workshop_button = QPushButton(tr("Your company and terms…"))
        self.workshop_button.setToolTip(tr("The logo, name, address, phone, tax and bank details at the head of every "
                                           "quote, and your payment, delivery and warranty terms"))
        self.workshop_button.clicked.connect(self.edit_workshop)
        numbers.addWidget(self.workshop_button)
        numbers.addWidget(self.history_button)
        layout.addLayout(numbers)
        return box

    # ------------------------------------------------------------------ calibration (E+)
    def _show_factors(self, settings: LabourSettings) -> None:
        changed = [f"{operation_name(op)} × {i18n.number(value)}" for op, value in settings.factors.items()
                   if value != 1.0]
        groups = sum(len(values) for values in settings.kind_factors.values()) + \
            sum(len(values) for values in settings.material_factors.values())
        if groups:                     # E++
            changed.append(tr("{count} factors per cabinet type or material", count=groups))
        self.factor_label.setText(tr("Your factors from measured times: {factors}", factors=", ".join(changed))
                                  if changed else tr("Measure your real times to make the estimate yours: write the "
                                                     "minutes into the time sheet and read it back."))

    def export_timesheet(self) -> None:
        path = self.app._save_name(tr("Time sheet CSV"), tr("time_sheet"), ".csv", "CSV (*.csv)")
        if path:
            self.export_timesheet_path(path)

    def export_timesheet_path(self, path: Path) -> None:
        from mobilya.services.labour_calibration import timesheet_rows, write_timesheet
        if path.suffix.lower() != ".csv":
            path = path.with_suffix(".csv")
        project = (self.app.project or {}).get("label", "") or self.app.project_code()
        work = project_work(self.app.analysis)
        detail = self.timesheet_detail.isChecked()           # E++: per cabinet, for type and material factors
        self.app._offline_export(lambda: write_timesheet(timesheet_rows(work, self.settings, project, detail),
                                                         path.resolve()),
                                 tr("Time sheet saved: {result}"), "")

    def import_measured(self) -> None:
        from mobilya.ui.qt import QFileDialog
        paths, _ = QFileDialog.getOpenFileNames(self.app._dialog_parent(), tr("Measured times"),
                                                str(self.app.settings.output_dir), "CSV (*.csv *.txt)")
        if paths:
            self.calibrate([Path(p) for p in paths])

    def calibrate(self, paths: list, decide=None) -> bool:
        """Read measured times and let the user accept factors (``decide`` replaces the dialog in tests)."""
        from mobilya.errors import FurnitureError
        from mobilya.services.labour_calibration import read_files, suggest
        try:
            measurements, problems = read_files(paths)
        except FurnitureError as exc:
            self.app._message(str(exc), False)
            return False
        if not measurements:
            self.app._message(tr("No measured minutes were found: fill the measured_min column of the time sheet."),
                              False)
            return False
        calibration = suggest(measurements, self.settings, problems)
        if decide is None:
            from mobilya.ui.calibration_dialog import CalibrationDialog
            dialog = CalibrationDialog(calibration, self.settings, self.app._dialog_parent())
            run = getattr(dialog, "exec", None) or dialog.exec_      # PySide2 (FreeCAD 1.0) has only exec_()
            settings = dialog.result_settings() if run() else None
        else:
            settings = decide(calibration, self.settings)
        if settings is None:
            self.app._message(tr("The factors were not changed."), True)
            return False
        self._store(settings)
        self.refresh()
        self.app._message(tr("Factors applied; save the prices to keep them."), True)
        return True

    # ------------------------------------------------------------------ numbers (E+)
    @property
    def prefix(self) -> str:
        return clean_prefix(self.app.prefs.get("quote_prefix", DEFAULT_PREFIX))

    def set_prefix(self, text: str) -> str:
        prefix = clean_prefix(text)
        self.app.prefs.set("quote_prefix", prefix)
        self._show_number()
        return prefix

    def _show_number(self) -> None:
        self.number_label.setText(tr("Next quote number: {number} · the PDF keeps it in the quote history",
                                     number=self.history.next_number(self.prefix)))

    def show_history(self) -> None:
        from mobilya.ui.quote_history_dialog import QuoteHistoryDialog
        dialog = QuoteHistoryDialog(self, self.app._dialog_parent())
        run = getattr(dialog, "exec", None) or dialog.exec_      # PySide2 (FreeCAD 1.0) has only exec_()
        run()
        self._show_number()

    # ------------------------------------------------------------------ data
    def refresh(self) -> None:
        settings = self.settings
        for key, box in self.rate_inputs.items():
            box.blockSignals(True)
            box.setValue(settings.quote[key])
            box.blockSignals(False)
        analysis = self.app.analysis
        work = project_work(analysis)
        self.lines = labour_lines(work, settings)
        items, material, unpriced = quote_items(analysis, self.app.catalog)
        self.quote = build_quote(items, work, settings, material, self.app.catalog.currency, unpriced) \
            if items else None
        counted = summed_bases(work)
        self.table.blockSignals(True)
        self.table.setRowCount(len(self.lines))
        for row, line in enumerate(self.lines):
            cells = [operation_name(line.operation), counted.get(line.operation, ""), i18n.number(line.hours, ".2f"),
                     i18n.number(line.rate), i18n.number(line.setup), money(line.amount)]
            for column, text in enumerate(cells):
                item = QTableWidgetItem(text)
                if column in EDITABLE:
                    item.setData(Qt.ItemDataRole.UserRole, line.operation)
                    item.setToolTip(tr("Double-click to change"))
                else:
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                if column >= 2:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.table.setItem(row, column, item)
        self.table.blockSignals(False)
        quote = self.quote
        if quote is None:
            self.totals.setText(tr("Add a cabinet to get a quote."))
        else:
            currency = quote.currency
            self.totals.setText(tr(
                "Material {material} + labour {labour} + overhead {overhead} + margin {margin} = net {net} {currency}; "
                "VAT {vat}; total {total} {currency}", material=money(quote.material), labour=money(quote.labour),
                overhead=money(quote.overhead), margin=money(quote.margin), net=money(quote.net), vat=money(quote.vat),
                total=money(quote.total), currency=currency)
                + ("  ·  " + tr("{count} items have no price", count=quote.unpriced) if quote.unpriced else "")
                + ("  ·  ⚠ " + tr("example labour rates") if settings.example_rates else ""))
        self.quote_button.setEnabled(quote is not None and not self.app._busy)
        self.timesheet_button.setEnabled(bool(self.lines))
        self._show_number()
        self._show_factors(settings)

    def _edited(self, item: QTableWidgetItem) -> None:
        kind = EDITABLE.get(item.column())
        if kind is None:
            return
        try:
            value = parse_amount(item.text())
        except ValueError:
            self.app._message(tr("A price must be zero or a positive number (e.g. 1250,50)."), False)
            QTimer.singleShot(0, self.refresh)
            return
        settings = self.settings
        getattr(settings, kind)[item.data(Qt.ItemDataRole.UserRole)] = value
        self._store(settings)
        QTimer.singleShot(0, self.refresh)

    def _rate_changed(self, key: str, value: float) -> None:
        settings = self.settings
        settings.quote[key] = value
        self._store(settings)
        self.refresh()

    # ------------------------------------------------------------------ export
    def export_quote(self) -> None:
        path = self.app._save_name(tr("Quote PDF"), f"{tr('quote')}_{self.history.next_number(self.prefix)}", ".pdf",
                                   "PDF (*.pdf)")
        if path:
            self.export_quote_path(path)

    def export_quote_path(self, path: Path) -> None:
        if path.suffix.lower() != ".pdf":
            path = path.with_suffix(".pdf")
        self.refresh()
        if not self.ready_to_send():
            return

        def write() -> str:
            import tempfile
            from mobilya.errors import FurnitureError
            if self.quote is None:
                raise FurnitureError(tr("The quote needs at least one cabinet or piece."))
            target = path.resolve()
            check_quote_target(target)
            project = (self.app.project or {}).get("label", "")
            company, terms = company_of(self.app.prefs), terms_of(self.app.prefs)
            with tempfile.TemporaryDirectory(prefix="mobilya-quote-") as folder:
                picture = None
                if self.picture.isChecked():
                    from mobilya.ui.quote_picture import capture_project
                    picture = capture_project(getattr(self.app, "document", "") or "", Path(folder) / "picture.png")
                stored = self.history.add(self.quote, self.lines, self.prefix, self.customer.text().strip(),
                                          project, company.text(), int(self.settings.quote["validity"]),
                                          self.notes.text().strip(), self.breakdown.isChecked(),
                                          company_info=company.to_json(), terms=terms.to_json(), picture=picture)
            written = self.write_stored(stored, target)
            self._show_number()
            return tr("{number} → {path}", number=stored.number, path=written)
        self.app._offline_export(write, tr("Quote saved: {result}"), "")

    def edit_workshop(self, run: bool = True):
        """The company and terms dialog (``run`` False returns it unopened, for tests)."""
        from mobilya.ui.company_dialog import CompanyDialog
        dialog = CompanyDialog(self.app.prefs, self.app.settings.data_dir, int(self.settings.quote["validity"]),
                               self.app._dialog_parent())
        if run:
            (getattr(dialog, "exec", None) or dialog.exec_)()      # PySide2 (FreeCAD 1.0) has only exec_()
        return dialog

    def ready_to_send(self) -> bool:
        """A quote goes to a customer: missing prices or a missing name are asked about first."""
        problems = []
        if self.quote is not None and self.quote.unpriced:
            problems.append(tr("{count} materials have no price yet, so they are counted as 0.",
                               count=self.quote.unpriced))
        if self.settings.example_rates:          # December 2026: the shipped rates are no workshop's
            problems.append(tr("The labour rates are still Freeniture's examples (600 an hour), not your workshop's: "
                               "type your own rates into the table first."))
        if not self.customer.text().strip():
            problems.append(tr("The customer name is empty."))
        if not problems or self.app.host is None:
            return True
        answer = fields.ask(self.app._dialog_parent(), tr("Check the quote"),
                                      "\n".join(problems) + "\n\n" + tr("Make the quote anyway?"))
        return answer

    def write_stored(self, stored, target: Path) -> str:
        """The PDF of a kept quote, exactly as it was made (its number, date, prices, company, terms and picture)."""
        return write_stored_quote(stored, target, self.history)
