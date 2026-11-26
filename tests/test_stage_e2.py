"""Stage E2: Code 128 and QR encoders against published reference vectors, label layouts and the label PDF.

A decoder (zxing-cpp) and a PDF renderer (PyMuPDF) are used when the development environment has them;
they are never needed at runtime and the tests that use them are skipped elsewhere (e.g. inside FreeCAD).
"""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya.domain.presets import PRESETS_BY_KEY
from mobilya.domain.solid.model import SolidFurniture
from mobilya.domain.solid.stock import group_stock, stock_rows
from mobilya.errors import FurnitureError
from mobilya.services.barcodes import (
    CODE128_PATTERNS, BarcodeError, add_ecc_and_interleave, alignment_positions, code128_modules, code128_values,
    encode_data, format_bits, qr_matrix, version_bits,
)
from mobilya.services.cutlist import from_project, group_rows
from mobilya.services.labels import LAYOUTS, LabelOptions, cabinet_labels, custom_layout, solid_labels
from tests.helpers import model_at, pdf_page_count


# ---------------------------------------------------------------------- Code 128 (ISO/IEC 15417)
def test_code128_symbol_table_is_complete_and_well_formed():
    assert len(CODE128_PATTERNS) == 107
    assert len(set(CODE128_PATTERNS)) == 107
    for value, pattern in enumerate(CODE128_PATTERNS):
        widths = [int(c) for c in pattern]
        assert sum(widths) == (13 if value == 106 else 11), value
        assert all(1 <= w <= 4 for w in widths)
    # The start symbols as printed in the standard's table.
    assert CODE128_PATTERNS[103:106] == ("211412", "211214", "211232")


def test_code128_check_symbol_and_code_sets():
    # Worked example: start B, P J J 1 2 3 C, check (104 + 48 + 2·42 + 3·42 + 4·17 + 5·18 + 6·19 + 7·35) mod 103.
    assert code128_values("PJJ123C") == [104, 48, 42, 42, 17, 18, 19, 35, 55]
    # An even run of digits uses code set C: two digits per symbol.
    assert code128_values("123456") == [105, 12, 34, 56, 44]
    modules = code128_modules("M1-D3-07")
    assert len(modules) == 10 + 11 * (1 + 8 + 1) + 13 + 10
    assert not any(modules[:10]) and not any(modules[-10:]) and modules[10]
    with pytest.raises(BarcodeError):
        code128_values("Çekmece")
    with pytest.raises(BarcodeError):
        code128_values("")


# ---------------------------------------------------------------------- QR Code (ISO/IEC 18004)
def test_qr_annex_i_example_01234567_version_1_m():
    version, data = encode_data("01234567", "M")
    assert version == 1
    assert data == [16, 32, 12, 86, 97, 128, 236, 17, 236, 17, 236, 17, 236, 17, 236, 17]
    assert add_ecc_and_interleave(data, 1, "M")[16:] == [165, 36, 212, 193, 237, 54, 199, 135, 44, 85]


def test_qr_hello_world_version_1_q():
    version, data = encode_data("HELLO WORLD", "Q")
    assert version == 1
    assert data == [32, 91, 11, 120, 209, 114, 220, 77, 67, 64, 236, 17, 236]
    assert add_ecc_and_interleave(data, 1, "Q")[13:] == [168, 72, 22, 82, 217, 54, 156, 0, 46, 15, 180, 122, 16]


FORMAT_TABLE = {   # ISO/IEC 18004 Annex C: format information for each level and mask 0–7
    "L": "111011111000100 111001011110011 111110110101010 111100010011101 110011000101111 110001100011000 "
         "110110001000001 110100101110110",
    "M": "101010000010010 101000100100101 101111001111100 101101101001011 100010111111001 100000011001110 "
         "100111110010111 100101010100000",
    "Q": "011010101011111 011000001101000 011111100110001 011101000000110 010010010110100 010000110000011 "
         "010111011011010 010101111101101",
    "H": "001011010001001 001001110111110 001110011100111 001100111010000 000011101100010 000001001010101 "
         "000110100001100 000100000111011",
}


def test_qr_format_version_and_alignment_tables():
    for level, words in FORMAT_TABLE.items():
        assert [format(format_bits(level, mask), "015b") for mask in range(8)] == words.split()
    assert [version_bits(v) for v in (7, 8, 9, 10)] == [0x07C94, 0x085BC, 0x09A99, 0x0A4D3]
    assert alignment_positions(1) == [] and alignment_positions(2) == [6, 18]
    assert alignment_positions(7) == [6, 22, 38] and alignment_positions(10) == [6, 28, 50]


def test_qr_symbol_structure():
    matrix = qr_matrix("M1-D3-07;Mutfak")
    size = len(matrix)
    assert size == 25 and all(len(row) == size for row in matrix)            # version 2
    finder = [[max(abs(x - 3), abs(y - 3)) not in (2, 4) for x in range(7)] for y in range(7)]
    assert [row[:7] for row in matrix[:7]] == finder
    assert [row[size - 7:] for row in matrix[:7]] == finder
    assert [row[:7] for row in matrix[size - 7:]] == finder
    assert [matrix[6][x] for x in range(8, size - 8)] == [x % 2 == 0 for x in range(8, size - 8)]
    assert matrix[size - 8][8]                                                   # the dark module
    with pytest.raises(BarcodeError):
        qr_matrix("x" * 400)


def _qr_image(matrix, scale=6, quiet=4):
    numpy = pytest.importorskip("numpy")
    size = (len(matrix) + 2 * quiet) * scale
    image = numpy.full((size, size), 255, numpy.uint8)
    for y, row in enumerate(matrix):
        for x, dark in enumerate(row):
            if dark:
                image[(y + quiet) * scale:(y + quiet + 1) * scale, (x + quiet) * scale:(x + quiet + 1) * scale] = 0
    return image


@pytest.mark.parametrize("text", ["M1-D3-07;Mutfak", "01234567", "HELLO WORLD", "AK-D12-501L;Çalışma odası ğüşiöç",
                                  "M1-S2-403;" + "x" * 120])
def test_qr_decodes_with_an_independent_reader(text):
    zxing = pytest.importorskip("zxingcpp", reason="decoder only in the development environment")
    for level in "LMQH":
        try:
            matrix = qr_matrix(text, level)
        except BarcodeError:
            continue   # longer texts do not fit version 10 at level H
        results = zxing.read_barcodes(_qr_image(matrix))
        assert [r.text for r in results] == [text], level


def test_code128_matches_an_independent_encoder_and_decodes():
    zxing = pytest.importorskip("zxingcpp", reason="encoder/decoder only in the development environment")
    numpy = pytest.importorskip("numpy")
    for text in ("AB-C1-D2", "Freeniture Test", "M-D-X"):   # no digit pairs: both encoders use code set B
        theirs = numpy.array(zxing.create_barcode(text, zxing.BarcodeFormat.Code128).to_image(
            scale=1, add_quiet_zones=False))
        row = theirs[theirs.shape[0] // 2]
        assert [bool(v < 128) for v in row] == code128_modules(text, quiet=0), text
    for text in ("M1-D3-07", "AK-D12-501L", "123456"):
        bars = numpy.array([0 if dark else 255 for dark in code128_modules(text)], numpy.uint8)
        image = numpy.repeat(numpy.repeat(bars[None, :], 40, 0), 3, 1)
        assert [r.text for r in zxing.read_barcodes(image)] == [text]


# ---------------------------------------------------------------------- layouts and label data
def test_preset_layouts_fit_on_their_pages():
    for key, layout in LAYOUTS.items():
        layout.check()
        assert layout.per_page == layout.columns * layout.rows
    assert LAYOUTS["a4_3x8"].per_page == 24 and LAYOUTS["a4_2x7"].per_page == 14
    assert LAYOUTS["a4_3x7"].per_page == 21
    assert LAYOUTS["roll_100x50"].page == (100.0, 50.0) and LAYOUTS["roll_80x40"].roll
    assert LAYOUTS["a4_3x7"].position(22) == pytest.approx((7.25 + 63.5 + 2.54, 15.15))   # page 2, label 2


def test_custom_layout_derives_the_label_size():
    layout = custom_layout(4, 10, 8, 10, 8, 10, 2, 0)
    assert layout.label == pytest.approx(((210 - 16 - 6) / 4, (297 - 20) / 10))
    with pytest.raises(FurnitureError):
        custom_layout(10, 20, 30, 30, 30, 30, 5, 5)      # labels too small
    with pytest.raises(FurnitureError):
        custom_layout(0, 7, 5, 5, 5, 5)


def test_every_piece_gets_its_own_label():
    models = [dict(model_at(PRESETS_BY_KEY["kitchen_combo_base"].cabinet(), 0, label="Alt"), name="Cabinet")]
    rows = from_project(models, [], "M1")
    grouped = group_rows(rows)
    labels = cabinet_labels(grouped, "Mutfak")
    assert sorted(label.part_id for label in labels) == sorted(row.part_id for row in rows)
    door = next(label for label in labels if label.part_id == "M1-D1-501")
    assert door.edges == (True, True, True, True) and door.band_thickness == 2
    assert door.qr_text == "M1-D1-501;Mutfak" and door.material_text == "Suntalam 18 mm"
    side = next(label for label in labels if label.part_id == "M1-D1-01")
    assert side.edges == (True, False, False, False) and side.holes > 0 and side.grain == "length"
    solid = solid_labels(group_stock(stock_rows(SolidFurniture(), "Masa", "M1-S1")), "Mutfak")
    assert {label.part_id for label in solid} >= {"M1-S1-01", "M1-S1-02", "M1-S1-03", "M1-S1-04"}
    assert all(label.grain == "length" and label.part_id for label in solid)
    assert not any(label.part_id.endswith(("-91", "-92")) for label in solid)       # offcut blocks


# ---------------------------------------------------------------------- PDF
@pytest.fixture(scope="module")
def qt_app():
    from mobilya.ui.qt import QApplication
    return QApplication.instance() or QApplication([])


def project_labels():
    models = [dict(model_at(PRESETS_BY_KEY["kitchen_combo_base"].cabinet(), 0, label="Alt"), name="Cabinet"),
              dict(model_at(PRESETS_BY_KEY["shaker_base"].cabinet(), 600, label="Shaker"), name="Cabinet001")]
    return cabinet_labels(from_project(models, [], "M1"), "Mutfak")


def test_label_pdf_pages_and_no_overwrite(qt_app, tmp_path):
    from mobilya.ui.labels_pdf import write_labels_pdf
    labels = project_labels()
    target = tmp_path / "etiket.pdf"
    write_labels_pdf(labels, target, LabelOptions(LAYOUTS["a4_3x7"], skip=20))
    assert pdf_page_count(target)[0] == 1 + -(-(len(labels) - 1) // 21)
    assert not [p for p in tmp_path.iterdir() if p.name.startswith(".")]
    with pytest.raises(FurnitureError, match="zaten var"):
        write_labels_pdf(labels, target, LabelOptions())
    roll = tmp_path / "rulo.pdf"
    write_labels_pdf(labels[:3], roll, LabelOptions(LAYOUTS["roll_80x40"], company="Atölye"))
    pages, landscape = pdf_page_count(roll)
    assert pages == 3 and landscape
    with pytest.raises(FurnitureError):
        write_labels_pdf([], tmp_path / "bos.pdf", LabelOptions())


def test_label_pdf_barcodes_scan(qt_app, tmp_path):
    fitz = pytest.importorskip("fitz", reason="PDF renderer only in the development environment")
    zxing = pytest.importorskip("zxingcpp", reason="decoder only in the development environment")
    numpy = pytest.importorskip("numpy")
    from mobilya.ui.labels_pdf import write_labels_pdf
    labels = project_labels()[:21]
    target = tmp_path / "okunur.pdf"
    write_labels_pdf(labels, target, LabelOptions(LAYOUTS["a4_3x7"]))
    pixmap = fitz.open(target)[0].get_pixmap(dpi=300)
    image = numpy.frombuffer(pixmap.samples, numpy.uint8).reshape(pixmap.height, pixmap.width, pixmap.n)[:, :, 0]
    found = zxing.read_barcodes(image.copy())
    codes = sorted(r.text for r in found if r.format == zxing.BarcodeFormat.Code128)
    qrs = sorted(r.text for r in found if r.format == zxing.BarcodeFormat.QRCode)
    assert codes == sorted(label.part_id for label in labels)
    assert qrs == sorted(label.qr_text for label in labels)


# ---------------------------------------------------------------------- interface
def test_labels_section_shows_options_only_where_they_matter(qt_app, tmp_path):
    from tests.test_stage_e1 import close, load, make_window
    window = make_window(tmp_path)
    try:
        load(window)
        production = window.production
        production.refresh()
        assert not production.custom_box.isVisibleTo(production.tab)
        assert not production.label_material.isVisibleTo(production.tab)
        assert production._label_count == len(window.analysis.rows)
        assert "etiket" in production.label_summary.text()
        assert not production.label_preview.pixmap().isNull()
        production.label_scope.setCurrentIndex(production.label_scope.findData("material"))
        assert production.label_material.isVisibleTo(production.tab)
        materials = [production.label_material.itemData(i) for i in range(production.label_material.count())]
        assert "MDF" in materials
        production.label_material.setCurrentIndex(production.label_material.findData("MDF"))
        assert production._label_count == sum(1 for r in window.analysis.rows if r.material == "MDF")
        production.label_scope.setCurrentIndex(production.label_scope.findData("cabinet"))
        assert all(label.part_id.startswith("AK-D2-") for label in production.labels())
        production.label_layout.setCurrentIndex(production.label_layout.findData("roll_80x40"))
        assert not production.skip_input.isVisibleTo(production.tab)
        production.label_layout.setCurrentIndex(production.label_layout.findData("custom"))
        assert production.custom_box.isVisibleTo(production.tab)
        production.custom_inputs["columns"].setValue(10)
        production.custom_inputs["rows"].setValue(20)
        assert "⚠" in production.label_summary.text() and not production.labels_button.isEnabled()
        production.custom_inputs["columns"].setValue(2)
        production.custom_inputs["rows"].setValue(8)
        assert production.labels_button.isEnabled()
        production.export_labels_path(tmp_path / "etiketler.pdf")
        assert (tmp_path / "etiketler.pdf").is_file()
    finally:
        close(window)
    again = make_window(tmp_path)
    try:
        assert again.production.label_layout.currentData() == "custom"
        assert again.production.custom_inputs["columns"].value() == 2
    finally:
        close(again)
