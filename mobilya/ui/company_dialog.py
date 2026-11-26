"""Your company and terms: the one place where the quote's workshop details and standing terms are edited.

Left, the company as it heads every quote (logo, name, address, phone, e-mail, web, tax office and
number, bank and IBAN); right, the terms printed on every quote (advance, payment, delivery,
warranty, what the price includes and excludes, other terms). Everything is kept in the
preferences when the dialog is saved; the logo is copied into the user data folder.
"""
from pathlib import Path
from typing import Any

from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.services.company import COMPANY_KEY, LOGO_FOLDER, TERMS_KEY, Company, QuoteTerms, company_of, keep_logo, terms_of
from mobilya.ui.fields import NumberBox, NumberField
from mobilya.ui.qt import (
    QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QImage, QLabel, QLineEdit,
    QMessageBox, QPixmap, QPlainTextEdit, QPushButton, Qt, QVBoxLayout, QWidget,
)

PREVIEW = (160, 56)


def _text_box(text: str, placeholder: str = "", height: int = 46) -> QPlainTextEdit:
    box = QPlainTextEdit(text)
    box.setPlaceholderText(placeholder)
    box.setMaximumHeight(height)
    box.setTabChangesFocus(True)
    return box


class CompanyDialog(QDialog):
    def __init__(self, prefs: Any, data_dir: Path, validity_days: int = 15, parent: QWidget | None = None):
        super().__init__(parent)
        self.prefs = prefs
        self.data_dir = Path(data_dir)
        company = company_of(prefs)
        terms = terms_of(prefs)
        self.logo = company.logo
        self.setWindowTitle(tr("Your company and terms"))
        self.resize(900, 560)
        layout = QVBoxLayout(self)
        hint = QLabel(tr("Printed on every quote. Enter them once; a quote already made keeps the details it was "
                         "made with."))
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        columns = QHBoxLayout()
        layout.addLayout(columns, 1)

        group = QGroupBox(tr("Your company"))
        form = QFormLayout(group)
        logo_row = QHBoxLayout()
        self.logo_preview = QLabel()
        self.logo_preview.setFixedSize(*PREVIEW)
        self.logo_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.logo_preview.setStyleSheet("border: 1px solid #c3ccd8; background: white;")
        logo_row.addWidget(self.logo_preview)
        buttons = QVBoxLayout()
        choose = QPushButton(tr("Choose…"))
        choose.setToolTip(tr("A PNG or JPG picture; it is copied into Freeniture's own folder"))
        choose.clicked.connect(self.choose_logo)
        remove = QPushButton(tr("Remove"))
        remove.clicked.connect(lambda: self.set_logo(""))
        buttons.addWidget(choose)
        buttons.addWidget(remove)
        buttons.addStretch()
        logo_row.addLayout(buttons)
        logo_row.addStretch()
        form.addRow(tr("Logo"), logo_row)
        self.name = QLineEdit(company.name)
        self.name.setPlaceholderText(tr("e.g. Yılmaz Mobilya"))
        form.addRow(tr("Company name"), self.name)
        self.address = _text_box(company.address, tr("street, district, city"))
        form.addRow(tr("Address"), self.address)
        self.phone = QLineEdit(company.phone)
        form.addRow(tr("Phone"), self.phone)
        self.email = QLineEdit(company.email)
        form.addRow(tr("E-mail"), self.email)
        self.web = QLineEdit(company.web)
        form.addRow(tr("Web"), self.web)
        tax = QHBoxLayout()
        self.tax_office = QLineEdit(company.tax_office)
        self.tax_office.setPlaceholderText(tr("tax office"))
        self.tax_number = QLineEdit(company.tax_number)
        self.tax_number.setPlaceholderText(tr("tax number"))
        tax.addWidget(self.tax_office, 3)
        tax.addWidget(self.tax_number, 2)
        form.addRow(tr("Tax office / no."), tax)
        self.bank = QLineEdit(company.bank)
        form.addRow(tr("Bank"), self.bank)
        self.iban = QLineEdit(company.iban)
        self.iban.setPlaceholderText("TR00 0000 0000 0000 0000 0000 00")
        form.addRow("IBAN", self.iban)
        columns.addWidget(group, 1)

        group = QGroupBox(tr("Quote terms"))
        form = QFormLayout(group)
        self.advance = NumberBox(0, 100, 5, 0, " %")
        self.advance.setValue(terms.advance)
        self.advance.setToolTip(tr("Paid with the order; 0 = no advance"))
        form.addRow(tr("Advance"), NumberField(self.advance))
        self.payment = _text_box(terms.payment)
        form.addRow(tr("Payment"), self.payment)
        self.delivery = QLineEdit(terms.delivery)
        form.addRow(tr("Delivery time"), self.delivery)
        self.warranty = _text_box(terms.warranty)
        form.addRow(tr("Warranty"), self.warranty)
        self.included = _text_box(terms.included)
        form.addRow(tr("Included in the price"), self.included)
        self.excluded = _text_box(terms.excluded)
        form.addRow(tr("Not included in the price"), self.excluded)
        self.other = _text_box(terms.other, tr("anything else every quote should say"))
        form.addRow(tr("Other terms"), self.other)
        validity = QLabel(tr("Valid for {days} days: change it next to VAT in the Cost tab.", days=int(validity_days)))
        validity.setObjectName("hint")
        validity.setWordWrap(True)
        form.addRow("", validity)
        defaults = QPushButton(tr("Standard terms"))
        defaults.setToolTip(tr("Put back Freeniture's suggested terms (your other terms stay)"))
        defaults.clicked.connect(self.standard_terms)
        form.addRow("", defaults)
        columns.addWidget(group, 1)

        box = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        box.button(QDialogButtonBox.StandardButton.Save).setText(tr("Save"))
        box.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("Cancel"))
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        layout.addWidget(box)
        self._show_logo()

    # -------------------------------------------------------------- logo
    def choose_logo(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, tr("Choose a logo"), "", tr("Images (*.png *.jpg *.jpeg)"))
        if path:
            self.set_logo(path)

    def set_logo(self, path: str) -> bool:
        """Keep a copy of the chosen picture (or remove the logo with ""); False when it cannot be used."""
        if not path:
            self.logo = ""
            self._show_logo()
            return True
        if QImage(path).isNull():
            self._warn(tr("The logo must be a PNG or JPG picture of at most 8 MB."))
            return False
        try:
            self.logo = str(keep_logo(Path(path), self.data_dir))
        except (FurnitureError, OSError) as exc:
            self._warn(str(exc))
            return False
        self._show_logo()
        return True

    def _show_logo(self) -> None:
        image = QImage(self.logo) if self.logo else QImage()
        if image.isNull():
            self.logo_preview.setPixmap(QPixmap())
            self.logo_preview.setText(tr("no logo"))
            return
        pixmap = QPixmap.fromImage(image).scaled(PREVIEW[0] - 8, PREVIEW[1] - 8, Qt.AspectRatioMode.KeepAspectRatio,
                                                 Qt.TransformationMode.SmoothTransformation)
        self.logo_preview.setText("")
        self.logo_preview.setPixmap(pixmap)

    def _warn(self, text: str) -> None:
        if self.isVisible():
            QMessageBox.warning(self, tr("Logo"), text)

    # -------------------------------------------------------------- values
    def standard_terms(self) -> None:
        terms = QuoteTerms.defaults()
        self.advance.setValue(terms.advance)
        for name in ("payment", "warranty", "included", "excluded"):
            getattr(self, name).setPlainText(getattr(terms, name))
        self.delivery.setText(terms.delivery)

    def company(self) -> Company:
        return Company(self.name.text(), self.address.toPlainText(), self.phone.text(), self.email.text(),
                       self.web.text(), self.tax_office.text(), self.tax_number.text(), self.bank.text(),
                       self.iban.text(), self.logo)

    def terms(self) -> QuoteTerms:
        return QuoteTerms(float(self.advance.value()), self.payment.toPlainText(), self.delivery.text(),
                          self.warranty.toPlainText(), self.included.toPlainText(), self.excluded.toPlainText(),
                          self.other.toPlainText())

    def save(self) -> None:
        if self.logo and Path(self.logo).parent != self.data_dir / LOGO_FOLDER:
            try:                 # e.g. the labels' logo, offered at first: keep a copy of it too
                self.logo = str(keep_logo(Path(self.logo), self.data_dir))
            except (FurnitureError, OSError):
                self.logo = ""
        self.prefs.set(COMPANY_KEY, self.company().to_json())
        self.prefs.set(TERMS_KEY, self.terms().to_json())

    def accept(self) -> None:
        self.save()
        super().accept()
