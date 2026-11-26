"""The cut list's sizes in their own cells and the user's own columns (November 2026)."""
import pytest

from mobilya.services.cutlist import (
    COLUMN_KEYS, DEFAULT_COLUMNS, PROFILES, clean_columns, custom_headers, export_csv,
)
from mobilya.services.preferences import Preferences
from tests.test_stage_e1 import close, load, make_window, qt_app, read, rows_for_export  # noqa: F401 - fixture


def test_clean_columns_keeps_known_keys_once_in_their_order():
    assert clean_columns(["cut_width", "nonsense", "part_id", "cut_width", 5]) == ("cut_width", "part_id")
    assert clean_columns([]) == clean_columns(None) == clean_columns(["x"]) == DEFAULT_COLUMNS
    assert "custom" in PROFILES and set(DEFAULT_COLUMNS) <= set(COLUMN_KEYS)
    assert len(custom_headers(COLUMN_KEYS)) == len(set(custom_headers(COLUMN_KEYS))) == len(COLUMN_KEYS)


def test_custom_profile_writes_only_the_chosen_columns_in_their_order(tmp_path):
    rows = rows_for_export()
    keys = ["cut_width", "cut_length", "part_id", "band_l1", "band_w2", "can_rotate", "area"]
    target = tmp_path / "benim.csv"
    export_csv(rows, target, "custom", language="tr", columns=keys)
    header = target.read_text(encoding="utf-8-sig").splitlines()[0]
    assert header.split(";") == ["Kesim eni", "Kesim boyu", "Parça kimliği", "Bant L1", "Bant W2", "Döndürülebilir",
                                 "Alan (m²)"]
    data = read(target, ";")
    assert len(data) == len(rows)
    for row, line in zip(rows, data):
        # every size in its own cell, with the Turkish decimal comma
        assert line["Kesim boyu"] == format(round(row.cut_length, 3), ".12g").replace(".", ",")
        assert line["Kesim eni"] == format(round(row.cut_width, 3), ".12g").replace(".", ",")
        assert line["Parça kimliği"] == row.part_id
    door_row, door = next((row, line) for row, line in zip(rows, data) if row.band_width == 2)
    assert door["Bant L1"] == door["Bant W2"] == format(door_row.band_thickness, "g").replace(".", ",")
    side = next(line for row, line in zip(rows, data) if row.band_length == 1 and row.band_width == 0)
    assert side["Bant L1"] == "0,8" and side["Bant W2"] == ""
    assert {line["Döndürülebilir"] for line in data} <= {"Evet", "Hayır"}
    english = tmp_path / "mine.csv"
    export_csv(rows, english, "custom", language="en", columns=["part_name", "cut_length"])
    assert english.read_text(encoding="utf-8-sig").splitlines()[0] == "Parça,Kesim boyu"   # tr interface, en Excel
    plain = tmp_path / "varsayilan.csv"
    export_csv(rows, plain, "custom", language="tr")                       # no choice: the workshop list
    assert plain.read_text(encoding="utf-8-sig").splitlines()[0].split(";") == list(custom_headers(None))


def test_the_table_and_the_report_give_the_cut_size_two_cells(qt_app, tmp_path):
    window = make_window(tmp_path)
    try:
        load(window)
        headers = [window.parts_table.horizontalHeaderItem(i).text() for i in range(window.parts_table.columnCount())]
        assert "Kesim ölçüsü" not in headers
        length, width = headers.index("Kesim boyu"), headers.index("Kesim eni")
        assert width == length + 1
        cells = [(window.parts_table.item(r, length).text(), window.parts_table.item(r, width).text())
                 for r in range(window.parts_table.rowCount())]
        assert cells and all("×" not in a and "×" not in b and float(a.replace(",", ".")) > 0 for a, b in cells)
        from mobilya.ui.report import build_document
        text = build_document(window.analysis, window.project).toPlainText()
        assert "Kesim boyu" in text and "Kesim eni" in text and "Kesim ölçüsü" not in text
    finally:
        close(window)


def test_chosen_columns_are_kept_for_every_project_after_a_restart(qt_app, tmp_path):
    from mobilya.ui.cutlist_columns import ColumnsDialog
    from mobilya.ui.qt import Qt
    window = make_window(tmp_path)
    try:
        assert window.cut_columns() == DEFAULT_COLUMNS
        dialog = ColumnsDialog(window.cut_columns())
        assert dialog.columns() == DEFAULT_COLUMNS
        # tick a column: it goes to the end of the file; untick one: it leaves the file
        item = next(dialog.list.item(i) for i in range(dialog.list.count())
                    if dialog.list.item(i).data(Qt.ItemDataRole.UserRole) == "band_metres")
        item.setCheckState(Qt.CheckState.Checked)
        assert dialog.columns() == DEFAULT_COLUMNS + ("band_metres",)
        first = dialog.list.item(0)
        first.setCheckState(Qt.CheckState.Unchecked)
        assert dialog.columns() == DEFAULT_COLUMNS[1:] + ("band_metres",)
        dialog.list.setCurrentRow(dialog.columns().index("cut_width"))
        dialog.move(-1)
        chosen = dialog.columns()
        assert chosen.index("cut_width") < chosen.index("cut_length")
        assert "Kenar bandı (m)" in dialog.order.text()
        while dialog.columns():                       # an unticked row moves down: the next ticked one is first
            dialog.list.item(0).setCheckState(Qt.CheckState.Unchecked)
        assert not dialog.ok_button.isEnabled()
        dialog.reset_button.click()
        assert dialog.columns() == DEFAULT_COLUMNS and dialog.ok_button.isEnabled()
        window.set_cut_columns(chosen)
        assert window.csv_profile.currentData() == "custom"
        assert "Kenar bandı (m)" in window.profile_hint.text()
    finally:
        close(window)
    assert Preferences(tmp_path / "data").get("cutlist_columns", []) == list(chosen)
    again = make_window(tmp_path)                       # the program closed and opened again
    try:
        assert again.cut_columns() == chosen and again.csv_profile.currentData() == "custom"
    finally:
        close(again)


def test_export_payload_carries_the_columns(qt_app, tmp_path, monkeypatch):
    window = make_window(tmp_path)
    try:
        load(window)
        sent = {}
        monkeypatch.setattr(window, "_dispatch", lambda kind, payload: sent.update(payload, kind=kind))
        window.set_cut_columns(["material", "cut_length"])
        window.export_path(tmp_path / "x.csv")
        assert sent["kind"] == "export_csv" and sent["profile"] == "custom"
        assert sent["columns"] == ["material", "cut_length"]
    finally:
        close(window)


def test_custom_columns_through_the_api(tmp_path):
    from mobilya.api.commands.exports import _columns_schema, _profile_schema
    assert "custom" in _profile_schema()["enum"]
    assert _columns_schema()["items"]["enum"] == list(COLUMN_KEYS)


@pytest.mark.parametrize("key", COLUMN_KEYS)
def test_every_column_has_a_value(tmp_path, key):
    rows = rows_for_export()
    target = tmp_path / f"{key}.csv"
    export_csv(rows, target, "custom", language="tr", columns=[key])
    assert len(read(target, ";")) == len(rows)
