"""November 2026, the bound part revision (stage 5): the "child test". The owner's measure: "Bir çocuk bile efektif
şekilde kullanabilmeli." The everyday jobs are done through the real panel (in-memory FreeCAD) and every user action
is counted: with the bound part page open each job takes at most 3 clicks and no typing; the page itself stays short
(the words a user reads, at most 80, against 238 idle and 396 after a click before the revision)."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.i18n import tr
from mobilya.ui.qt import QAbstractButton, QApplication, QLabel, Qt, QTest
from tests.test_bound_place_gui import page  # noqa: F401 (fixture)
from tests.test_stage_bp2_gui import BACK_CLICK, _bound, qt_app, window  # noqa: F401 (fixtures)

MAX_CLICKS = 3
MAX_WORDS = 80
MIDDLE = ("Cabinet", "Cabinet_back.Face1", (400.0, 552.0, 360.0))      # the back, between the two shelves
SIDE = Cabinet(width=600, height=720, depth=560, plinth_height=0, door_count=0, shelf_count=0)


class Job:
    """What a user does: clicks on the panel's buttons and clicks in the 3D view; typing would be counted apart."""

    def __init__(self) -> None:
        self.clicks = 0
        self.typed = 0

    def click(self, button: QAbstractButton) -> None:
        assert button.isVisible() and button.isEnabled(), button.text()
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        self.clicks += 1
        QApplication.processEvents()

    def view(self, window, picks, click) -> None:
        assert window.bound.clicks.view_clicked(picks, click)
        self.clicks += 1
        QApplication.processEvents()

    def easy(self) -> bool:
        return self.clicks <= MAX_CLICKS and self.typed == 0


def words(root) -> int:
    QApplication.processEvents()
    return sum(len(label.text().split()) for label in root.findChildren(QLabel)
               if label.isVisibleTo(root) and label.text().strip())


@pytest.fixture
def empty(qt_app, tmp_path):
    """A window with an empty project (no cabinet), its panel shown."""
    from mobilya.settings import Settings
    from mobilya.ui.app import MobilyaApp
    from tests.api_fakes import ApiCad
    w = MobilyaApp(Settings(output_dir=tmp_path / "out", data_dir=tmp_path / "data"), cad=ApiCad())
    w.view_hooks["bound_preview"] = lambda document, marks: None
    w.view_hooks["bound_select"] = lambda document, names: None
    w.panel.resize(420, 760)
    w.panel.show()
    w.new_project()
    yield w
    w.bound.clicks.disarm()
    w._catalog_dirty = False
    for widget in (w.panel, w.outputs):
        widget.close()
        widget.deleteLater()
    QApplication.processEvents()


def _mode(window, mode: str) -> None:
    choice = window.types.type_choice
    choice.setCurrentIndex(choice.findData(mode))
    QApplication.processEvents()


def _room(window, shape: str, walls: tuple, slope: tuple | None = None) -> str:
    _mode(window, "room")
    kitchen = window.kitchen
    kitchen.shape.setCurrentIndex(kitchen.shape.findData(shape))
    for (field, *_), length in zip(kitchen.wall_rows, walls):
        field.box.setValue(length)
    if slope is not None:
        kitchen.slope_check.setChecked(True)
        kitchen.slope_wall.setCurrentIndex(kitchen.slope_wall.findData(slope[0]))
        kitchen.slope_knee.setValue(slope[1])
        kitchen.slope_angle.setValue(slope[2])
    kitchen.apply_room()
    return window.project["room"]["name"]


def _sizes(window) -> list:
    return [copy["size_mm"] for part in window.bound.parts() for copy in part.get("copies", ())]


def test_the_page_is_short_before_and_after_a_click(window):
    bound = window.bound
    _mode(window, "bound")
    assert words(bound.page) <= MAX_WORDS                            # idle: what to do, nothing else
    bound.clicks.view_clicked([("Cabinet", "back")], MIDDLE)
    assert words(bound.page) <= MAX_WORDS                            # the card for a space of the cabinet
    bound.clicks.inside.set_into("bound")
    assert words(bound.page) <= MAX_WORDS                            # the same card for a bound part
    bound.advanced.setChecked(True)
    assert words(bound.page) > 2 * MAX_WORDS                         # everything is still there, one click away
    bound.advanced.setChecked(False)
    assert words(bound.page) <= MAX_WORDS


def test_two_shelves_in_a_space_of_a_cabinet(window):
    _mode(window, "bound")
    job, card = Job(), window.bound.clicks.inside.card
    job.view(window, [("Cabinet", "back")], MIDDLE)
    job.click(card.count.buttons()[1])
    job.click(card.button)
    assert job.easy() and window.cad.transactions[-1] == "Put into a space"


def test_three_shelves_in_a_niche_between_two_walls(empty):
    name = _room(empty, "u", (600, 1000, 600))
    _mode(empty, "bound")
    job, box = Job(), empty.bound.clicks.box
    job.view(empty, [(name, "wall_2")], (name, "Face1", (600.0, -500.0, 1000.0)))
    job.click(box.pieces.buttons()[2])
    job.click(box.create_button)
    assert job.easy() and _sizes(empty) == [[600.0, 1000.0, 18.0]] * 3


def test_a_shelf_between_two_cabinets(empty):
    for _ in range(2):
        empty.form.set_spec(SIDE)
        empty.create_cabinet()
    first, second = (c["name"] for c in empty.project["cabinets"])
    empty.cad.change_units(empty.document, [{"name": second, "placement": {"x": 1000, "y": 0, "z": 0, "rotation": 0}}],
                           "Move cabinet")
    empty.refresh()
    _mode(empty, "bound")
    job, box = Job(), empty.bound.clicks.box
    job.view(empty, [(first, "right")], (first, "Face1", (600.0, 280.0, 360.0)))      # the outer face of its side
    assert empty.bound.clicks.state("place") == "cabinets" and box.where.isVisible()
    job.click(box.create_button)
    assert job.easy() and any(400.0 in size for size in _sizes(empty))


def test_a_partition_under_a_sloped_ceiling_follows_the_slope(empty):
    name = _room(empty, "closed", (3600, 1200, 3600, 1200), slope=(1, 1000, 45))
    _mode(empty, "bound")
    job, box = Job(), empty.bound.clicks.box
    job.view(empty, [(name, "wall_1")], (name, "Face1", (1800.0, 0.0, 500.0)))
    assert tr("under the sloped ceiling") in box.where.text()
    job.click(box.kind.buttons()[box.kind.findData("partition")])
    job.click(box.create_button)
    assert job.easy()
    spec = empty.bound.parts()[-1]["spec"]
    assert "slope_1" in str(spec)                                    # its top runs along the slope, not the ceiling


def test_a_bound_board_moved_32_mm(window, page):
    name = page.model()["name"]
    job = Job()
    window.show_hosted_board(name)                                   # what a click on the board in 3D does
    job.clicks += 1
    QApplication.processEvents()
    before = page.place.clearances
    job.click(page.rows[1][2])                                       # ▲
    assert job.easy() and page.place.clearances == (before[0], before[1] + 32)


def test_a_slope_over_part_of_the_space_is_said_and_the_board_keeps_the_ceiling(empty):
    name = _room(empty, "closed", (3600, 2400, 3600, 2400), slope=(1, 1000, 45))
    _mode(empty, "bound")
    box = empty.bound.clicks.box
    empty.bound.clicks.view_clicked([(name, "wall_1")], (name, "Face1", (1800.0, 0.0, 500.0)))
    assert tr("partly under the sloped ceiling") in box.where.text()
    box.kind.setCurrentIndex(box.kind.findData("partition"))
    assert "slope_1" not in str(empty.bound.spec().to_json())       # a top along the slope only where it covers all


def test_the_joints_are_one_line_and_change_opens_them(window):
    bound = _bound(window)
    bound.clicks.view_clicked([("Cabinet", "back")], BACK_CLICK)
    joints = bound.joints
    assert joints.line.isVisible() and bound.form_rest.isHidden() and not bound.advanced.isChecked()
    assert joints.standard() and tr("workshop standard ✓") in joints.line_text.text()
    Job().click(joints.line_button)                                  # "Change"
    assert bound.advanced.isChecked() and joints.section.is_expanded() and joints.set_choice.isVisible()
    assert joints.line.isHidden()
    joints.set_choice.setCurrentIndex(joints.set_choice.findData("dowel"))
    assert not joints.standard() and tr("workshop standard ✓") not in joints.line_words()
    Job().click(bound.advanced)                                      # folded again: the line says the new rule set
    assert joints.line.isVisible() and bound.form_rest.isHidden()
