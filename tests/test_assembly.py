"""November 2026: the assembly guide: the steps from the bottom up, the drawers on their own, the hardware shared
out to the steps (adding up to the hardware list), the tools, the people, and the PDF."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya.domain.presets import PRESETS_BY_KEY
from mobilya.services.assembly import CARCASS_STAGES, STAGES, guide, glyph_of


def _guide(key, **overrides):
    return guide(PRESETS_BY_KEY[key].cabinet(**overrides), key, "M1-D1")


@pytest.mark.parametrize("key", ["kitchen_combo_base", "wardrobe", "bookcase_split", "chest_of_drawers",
                                 "kitchen_wall", "desk", "corner_base"])
def test_every_part_once_bottom_up_and_the_hardware_adds_up(key):
    found = _guide(key)
    boards = {p.role for p in found.cabinet.parts()}
    mounted = [role for step in found.steps for role in step.new]
    assert sorted(mounted) == sorted(boards)                     # every part once in the carcass steps
    stages = [step.stage for step in found.steps]
    later = [s for s in stages if s not in (*CARCASS_STAGES, "start", "aside", "group")]      # the carcass by its joints (test_assembly_order)
    assert stages[len(stages) - len(later):] == later == sorted(later, key=STAGES.index)
    for index, step in enumerate(found.steps):                   # nothing is mounted on what is not there yet
        assert set(step.done) == {r for s in found.steps[:index] for r in s.new}
    drawers = sum(len(kind.drawers) for kind in found.drawer_kinds)
    counted: dict[str, int] = {}
    for step in found.steps:
        for item in step.items:
            counted[item.key] = counted.get(item.key, 0) + item.quantity
    for kind in found.drawer_kinds:
        for step in kind.steps:
            for item in step.items:
                counted[item.key] = counted.get(item.key, 0) + item.quantity * len(kind.drawers)
    for item in found.items:
        assert counted.get(item.key, 0) == pytest.approx(item.quantity, abs=drawers), item.key


def test_the_drawers_are_put_together_on_their_own_before_they_are_slid_in():
    found = _guide("chest_of_drawers")
    sequence = found.sequence()
    slide_in = next(i for i, s in enumerate(sequence) if s.stage == "drawers")
    own = [i for i, s in enumerate(sequence) if s.drawer]
    assert own and max(own) < slide_in
    from mobilya.i18n import tr
    assert [s.mark for s in sequence if s.drawer][0] == tr("D{number}", number=1)
    first = found.drawer_kinds[0].steps
    assert [s.stage for s in first] == ["drawer_box", "drawer_slides", "drawer_front"]
    assert all(found.cabinet.parts()[0].role not in s.new for s in first)


def test_people_tools_and_the_close_up():
    small = _guide("nightstand")
    assert small.people == 1 and not small.reason
    tall = _guide("wardrobe")
    assert tall.people == 3 and "77 kg" in tall.reason
    assert {"screwdriver", "mallet", "level"} <= set(tall.tools)
    sides = next(s for s in tall.steps if s.stage == "sides")
    assert sides.zoom and sides.joints and sides.people == 2
    doors = next(s for s in tall.steps if s.stage == "doors")
    assert "hinge" in doors.zoom and any(i.glyph == "hinge" for i in doors.items)
    assert glyph_of("minifix15") == "cam" and glyph_of("dowel_8x30") == "dowel" and glyph_of("slide_500") == "slide"


def test_a_back_in_grooves_goes_in_before_the_top():
    found = _guide("kitchen_combo_base", back_type="groove")
    stages = [s.stage for s in found.steps]
    assert stages.index("back") < stages.index("top")


@pytest.fixture(scope="module")
def qt_app():
    from mobilya.ui.qt import QApplication
    return QApplication.instance() or QApplication([])


def test_the_pages_are_painted_and_the_pdf_written(qt_app, tmp_path):
    from mobilya.ui.assembly_pdf import page_plan, paint_page, write_assembly_pdf
    from mobilya.ui.qt import QColor, QImage, QPainter
    found = _guide("wardrobe")
    plan = page_plan(found)
    assert [p[0] for p in plan[:2]] == ["cover", "parts"] and all(len(p[1]) <= 2 for p in plan[2:])
    image = QImage(794, 1123, QImage.Format.Format_ARGB32)
    image.fill(QColor("white"))
    painter = QPainter(image)
    cover = paint_page(painter, plan[0], found, "Test", 1, len(plan))
    steps = paint_page(painter, plan[3], found, "Test", 4, len(plan))["steps"]
    painter.end()
    assert cover["view"].height() > 200
    assert all(s["picture"].width() > 50 for s in steps)
    assert any(s["arrows"] for s in steps) and any(s["zoom"] is not None for s in steps)
    assert any(s["holes"] for s in steps)
    target = write_assembly_pdf([found, _guide("chest_of_drawers")], tmp_path / "montaj.pdf", "Test")
    data = (tmp_path / "montaj.pdf").read_bytes()
    assert target.endswith("montaj.pdf") and data.startswith(b"%PDF")
    assert data.count(b"/Type /Page") - data.count(b"/Type /Pages") == \
        len(plan) + len(page_plan(_guide("chest_of_drawers")))


@pytest.fixture
def window(qt_app, tmp_path):
    from mobilya.settings import Settings
    from mobilya.ui.app import MobilyaApp
    from tests.kitchen_fakes import MemoryCad
    w = MobilyaApp(Settings(output_dir=tmp_path / "out", data_dir=tmp_path / "data"), cad=MemoryCad())
    yield w
    w._catalog_dirty = False
    for widget in (w.panel, w.outputs):
        widget.close()
        widget.deleteLater()


@pytest.mark.parametrize("key", ["kitchen_base", "kitchen_combo_base", "wardrobe", "open_bookcase"])
def test_a_close_up_shows_holes_never_the_blank_face_of_a_board(qt_app, key):
    """December 2026: the board lifted off stood in front of the joint, and the close-up was a plain circle."""
    from mobilya.ui.assembly_pdf import paint_step_picture
    from mobilya.ui.qt import QImage, QPainter, QRectF
    found, shown = guide(PRESETS_BY_KEY[key].cabinet(), key), 0
    for step in found.sequence():
        image = QImage(1400, 900, QImage.Format.Format_RGB32)
        image.fill(0xffffffff)
        painter = QPainter(image)
        circle = paint_step_picture(painter, QRectF(0, 0, 1400, 900), found, step)["zoom"]
        painter.end()
        if circle is None:
            continue
        shown += 1
        centre, reach = circle.center(), circle.width() * 0.4
        colours = {image.pixel(int(centre.x() + i / 20 * reach), int(centre.y() + j / 20 * reach))
                   for i in range(-20, 21) for j in range(-20, 21) if i * i + j * j <= 400}
        assert len(colours) > 2, step.title
    assert shown


def test_the_assembly_tab(window, tmp_path):
    tabs = window.tabs
    assert tabs.indexOf(window.assembly.tab) == tabs.indexOf(window.exploded.tab) + 1
    window.new_project()
    window.create_cabinet()
    assert window.assembly._dirty                                 # worked out only when the tab comes forward
    window.open_assembly()
    pages = window.assembly.pages
    assert pages.count() == 2 + len(window.assembly.guide.sequence())
    assert window.assembly.preview.page[0] == "cover"
    pages.setCurrentRow(3)
    assert window.assembly.preview.page[0] == "step"
    window.assembly.preview.resize(600, 420)
    assert not window.assembly.preview.grab().isNull()
    window.assembly.export_pdf_path(tmp_path / "out" / "montaj.pdf")
    assert (tmp_path / "out" / "montaj.pdf").read_bytes().startswith(b"%PDF")
