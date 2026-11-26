"""November 2026: the user's own notes in the assembly guide, page by page: kept in the project file, printed on
their page of the PDF, typed in the Assembly guide tab or given by the assistant (assembly_note)."""
import pytest

from mobilya import api
from mobilya.services import assembly_notes
from mobilya.settings import Settings
from tests.api_fakes import ApiCad
from tests.test_stage_bp1_gui import qt_app  # noqa: F401 (fixture)


@pytest.fixture
def session(tmp_path):
    session = api.Session(ApiCad(), None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Notlar"})
    session.execute("cabinet_create", {"spec": {"width": 600, "height": 720, "depth": 560}})
    return session


def test_notes_are_kept_per_cabinet_and_page(session):
    session.execute("assembly_note", {"name": "Cabinet", "page": "cover", "text": "Kutudan çıkınca kontrol edin."})
    session.execute("assembly_note", {"name": "Cabinet", "page": "3", "text": "Menteşeyi ayarlayın."})
    notes = assembly_notes.read(session.project()["assembly_notes"])
    assert notes == {"Cabinet": {"cover": "Kutudan çıkınca kontrol edin.", "3": "Menteşeyi ayarlayın."}}
    session.execute("assembly_note", {"name": "Cabinet", "page": "3", "text": "  "})       # empty: taken away
    assert assembly_notes.of(session.project(), "Cabinet") == (("cover", "Kutudan çıkınca kontrol edin."),)


def test_wrong_pages_cabinets_and_long_notes_are_refused(session):
    for args in ({"name": "Cabinet", "page": "back", "text": "x"}, {"name": "Nope", "page": "1", "text": "x"},
                 {"name": "Cabinet", "page": "1", "text": "x" * (assembly_notes.MAX_NOTE + 1)}):
        with pytest.raises(Exception):
            session.execute("assembly_note", args)
    assert not session.project().get("assembly_notes")
    assert assembly_notes.read("not json") == {} and assembly_notes.check_page("D2") == "D2"


def test_the_pdf_prints_each_note_on_its_page(qt_app, tmp_path):
    from dataclasses import replace
    from mobilya.domain.cabinet import Cabinet
    from mobilya.services.assembly import guide
    from mobilya.ui import assembly_pdf
    from mobilya.ui.qt import QImage, QPainter
    found = guide(Cabinet(), "Dolap")
    mark = found.sequence()[0].mark
    noted = replace(found, notes=(("cover", "Kapak notu"), (mark, "Adım notu")))
    assert noted.note(mark) == "Adım notu" and noted.note("parts") == ""
    image = QImage(800, 1100, QImage.Format.Format_RGB32)
    painter = QPainter(image)
    try:
        rect = assembly_pdf.page_rect()
        painter.scale(800 / rect.right(), 800 / rect.right())
        assert assembly_pdf.note_area(painter, rect, "Kapak notu").height() < rect.height()
        assert assembly_pdf.note_area(painter, rect, "") == rect
        plain = assembly_pdf.paint_step(painter, rect, found, found.sequence()[0])
        with_note = assembly_pdf.paint_step(painter, rect, noted, noted.sequence()[0])
        assert with_note["view"].top() > plain["view"].top()        # the note takes room above the picture
    finally:
        painter.end()
    target = tmp_path / "guide.pdf"
    assembly_pdf.write_assembly_pdf([noted], target, "Notlar")
    assert target.stat().st_size > 1000


def test_the_tab_saves_the_note_of_the_page_chosen(qt_app, tmp_path):
    from mobilya.ui.app import MobilyaApp
    app = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=ApiCad())
    try:
        app.new_project()
        app.create_cabinet()
        tab = app.assembly
        app.tabs.setCurrentWidget(tab.tab)
        tab.rebuild()
        tab.pages.setCurrentRow(2)                      # the first step
        key = tab._note_key
        tab.note.setPlainText("Önce arkalığı takın.")
        assert tab.save_note(), app.log.toPlainText().splitlines()[-3:]
        assert tab.guide.note(key) == "Önce arkalığı takın." and tab.pages.currentRow() == 2
        assert tab.note.toPlainText() == "Önce arkalığı takın."
        tab.pages.setCurrentRow(0)
        assert tab._note_key == "cover" and tab.note.toPlainText() == ""
    finally:
        app._catalog_dirty = False
        for widget in (app.panel, app.outputs):
            widget.close()
            widget.deleteLater()
