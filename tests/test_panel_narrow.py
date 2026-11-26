"""November 2026: a narrower left panel. The choice tiles' pictures lose the empty canvas on their left and right (the
drawing itself is neither cut nor scaled), a tile is as wide as its picture or its word needs, and the tiles, the rows
of words, the handle gallery and a long template name make room when the panel is narrow: the panel goes down to
``PANEL_MIN_WIDTH`` (was 400) with nothing squeezed."""
import pytest

from mobilya.ui.qt import QApplication, QScrollArea, QToolButton
from tests.test_stage_bp1_gui import qt_app  # noqa: F401 (fixture)


def test_a_picture_keeps_its_drawing_and_loses_its_empty_sides(qt_app):  # noqa: F811
    from mobilya.ui import choice_icons
    icon = choice_icons.icon("back_type", "surface")
    size = icon.availableSizes()[0]
    assert size.height() == 2 * choice_icons.SIZE[1]                   # the height (and the scale) stays
    assert size.width() < 2 * choice_icons.SIZE[0]                     # the empty sides are gone
    image = icon.pixmap(size).toImage()
    edges = [max(image.pixelColor(x, y).alpha() for y in range(image.height())) for x in (0, image.width() - 1)]
    assert edges == [0, 0]                                             # … but a little room is kept beside it
    assert choice_icons.drawn_width(icon, 38) == pytest.approx(size.width() / 2)


def test_a_tile_is_as_wide_as_its_picture_or_its_word(qt_app):  # noqa: F811
    from mobilya.ui import choice_icons
    from mobilya.ui.fields import TILE_FRAME, tile_width
    row = choice_icons.tiles("back_type", [("surface", "Nailed on"), ("bare", "No back at all, nothing behind")], 5)
    short, long_ = row.buttons()
    assert short.iconSize().width() < 52 and short.minimumWidth() >= short.iconSize().width() + TILE_FRAME
    assert long_.minimumWidth() == tile_width(long_.text(), long_.iconSize().width())
    assert tile_width("A much longer word under it", 30) > tile_width("A", 30)


@pytest.mark.parametrize("tiles", [5, 0])
def test_tiles_and_rows_of_words_flow_onto_more_rows_when_narrow(qt_app, tiles):  # noqa: F811
    from mobilya.ui.fields import Segmented
    row = Segmented(tiles=tiles)
    for word in ("First choice", "Second choice", "Third", "Fourth choice", "Fifth"):
        row.addTile(None, word, word) if tiles else row.addItem(word, word)
    row.resize(1000, 80)
    row.show()
    QApplication.processEvents()
    assert row._shown_columns == 5
    row.resize(row.minimumSizeHint().width(), 80)
    QApplication.processEvents()
    assert row._shown_columns == 3                                      # three to a row, or a row of words on two
    rows = {row._layout.getItemPosition(row._layout.indexOf(b))[0] for b in row.buttons()}
    assert rows == {0, 1}
    row.close()


def test_the_handle_gallery_shows_three_to_a_row_when_narrow(qt_app):  # noqa: F811
    from mobilya.ui.handle_gallery import COLUMNS, HandleGallery
    gallery = HandleGallery()
    gallery.resize(1000, 600)
    gallery.show()
    QApplication.processEvents()
    assert gallery._columns == COLUMNS
    gallery.resize(gallery.minimumSizeHint().width(), 600)
    QApplication.processEvents()
    assert gallery._columns == HandleGallery.LEAST_COLUMNS
    gallery.close()


def test_a_long_template_name_does_not_hold_the_panel_wide(qt_app):  # noqa: F811
    from mobilya.ui.fields import CascadeMenu
    from mobilya.ui.qt import QComboBox
    combo = QComboBox()
    combo.addItem("A very long template name that would hold the panel wide on its own")
    menu = CascadeMenu(combo)
    assert menu.minimumSizeHint().width() <= CascadeMenu.LEAST
    assert menu.text().startswith("A very long template name")          # the whole name stays the button's text


def test_the_panel_goes_down_to_its_new_width_with_nothing_squeezed(qt_app, tmp_path):  # noqa: F811
    from mobilya.domain.cabinet import Cabinet
    from mobilya.settings import Settings
    from mobilya.ui.app import PANEL_MIN_WIDTH, MobilyaApp
    from tests.kitchen_fakes import MemoryCad
    assert PANEL_MIN_WIDTH < 400
    app = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=MemoryCad())
    try:
        app.new_project()
        assert app.panel.minimumWidth() == PANEL_MIN_WIDTH
        app.panel.show()
        app.panel.resize(PANEL_MIN_WIDTH, 1200)
        app.form.set_spec(Cabinet(drawer_count=2, drawer_height=150, door_count=1, shelf_count=1))
        for section in [s for s in app.form.sections if not s.isHidden()]:
            for other in app.form.sections:
                other.set_expanded(other is section)
            for _ in range(4):
                QApplication.processEvents()
            for scroll in app.panel.findChildren(QScrollArea):
                if scroll.isVisibleTo(app.panel) and scroll.widget() is not None:
                    assert scroll.widget().minimumSizeHint().width() <= scroll.viewport().width() + 1, section.key
            for tile in app.panel.findChildren(QToolButton, "choiceTile"):
                if tile.isVisibleTo(app.panel):
                    assert tile.width() + 1 >= tile.minimumWidth(), (section.key, tile.text())
    finally:
        app._catalog_dirty = False
        for widget in (app.panel, app.outputs):
            widget.close()
            widget.deleteLater()
