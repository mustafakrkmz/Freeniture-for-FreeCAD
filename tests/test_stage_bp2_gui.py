"""Stage BP2 in the panel (in-memory FreeCAD): a click into a space fills the bound part form and shows its faces,
the big buttons, flip, alignment, copies, picking one face (Esc cancels), editing a part by clicking it (one Undo
step per change), the simple and the full page, keyboard and screen-reader names, and the bound part lesson."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya.domain.bound.spec import FaceRef
from mobilya.domain.cabinet import Cabinet
from mobilya.i18n import tr
from mobilya.ui.qt import QApplication, QEvent, QKeyEvent, QMouseEvent, QPoint, QPointF, Qt, QTest

CABINET = Cabinet(width=800, height=720, depth=560, plinth_height=0, door_count=0, shelf_count=2)
BACK_CLICK = ("Cabinet", "Cabinet_back.Face1", (400.0, 552.0, 600.0))      # the back, above the top shelf


@pytest.fixture(scope="module")
def qt_app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(qt_app, tmp_path):
    from mobilya.settings import Settings
    from mobilya.ui.app import MobilyaApp
    from tests.api_fakes import ApiCad
    w = MobilyaApp(Settings(output_dir=tmp_path / "out", data_dir=tmp_path / "data"), cad=ApiCad())
    w.drawn, w.selected_in_view = [], []
    w.view_hooks["bound_preview"] = lambda document, marks: w.drawn.append(marks)
    w.view_hooks["bound_select"] = lambda document, names: w.selected_in_view.append(tuple(names))
    w.panel.resize(420, 760)
    w.panel.show()
    w.new_project()
    w.form.set_spec(CABINET)
    w.create_cabinet()
    yield w
    w.bound.clicks.disarm()
    w.lessons._stop()
    w._catalog_dirty = False
    for widget in (w.panel, w.outputs):
        widget.close()
        widget.deleteLater()
    QApplication.processEvents()


def _bound(window):
    choice = window.types.type_choice
    choice.setCurrentIndex(choice.findData("bound"))
    # November 2026: inside a cabinet the page offers the cabinet's own parts first (ui/space_card.py, its own tests);
    # these tests are about bound parts in a cabinet, so "Bound part" is chosen as a user would once.
    window.bound.clicks.inside.set_into("bound")
    return window.bound


def edit_made(window):
    """A board made in a cabinet is one of its parts: the panel is back on the cabinet with its page; its place and
    joints on the bound part page on request (returns that page)."""
    QApplication.processEvents()
    assert window.cabinet_stack.currentWidget() is window.hosted_page, "the made board's page is not shown"
    window.hosted_page.edit()
    return window.bound


def click(button):
    assert button.isVisible() and button.isEnabled(), button.text()
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)


def choose(segmented, data):
    for row, value in getattr(segmented, "shown_as", lambda d: [(segmented, d)])(data):   # the types: two rows
        click(row.buttons()[row.findData(value)])


def test_a_click_into_a_space_fills_the_form_and_adds_a_shelf_in_one_step(window):
    bound = _bound(window)
    clicks, box = bound.clicks, bound.clicks.box
    assert clicks.marks is None and not box.hint.isHidden() and box.create_button.isHidden()    # nothing shown yet
    steps = list(window.cad.transactions)
    assert clicks.view_clicked([("Cabinet", "back")], BACK_CLICK)
    assert window.cad.transactions == steps                          # a preview makes nothing
    assert bound.selected is None and clicks.space is not None and box.hint.isHidden()
    lines = box.faces.text().splitlines()
    assert len(lines) == 7 and lines[-1] == tr("Space: {sizes}", sizes="764 mm × 552 mm × 216 mm")
    # The form holds the board: spread between the top shelf and the top, between the sides, front edges to back.
    assert bound.placing.currentData() == "spread" and bound.count.value() == 1
    assert bound.start.face() == FaceRef("Cabinet", "shelf_02", "+z") and bound.end.face() == FaceRef("Cabinet", "top",
                                                                                                         "-z")
    assert bound.span_b.first.face() == FaceRef("Cabinet", "left", "-y")
    assert bound.span_b.second.face() == FaceRef("Cabinet", "back", "-y")
    assert "764 × 552 × 18 mm" in bound.preview.text() and bound.label_input.text() == tr("Shelf")
    # The 3D view shows the six faces with names and the see-through board.
    marks = window.drawn[-1]
    assert marks is clicks.marks and marks.proposal and len(marks.boards) == 1
    assert [m.slot for m in marks.faces] == ["start", "end", "a1", "a2", "b1", "b2"]
    assert window.selected_in_view[-1] == ()                        # FreeCAD's green selection is cleared
    assert box.create_button.text() == tr("＋ Shelf here")
    click(box.create_button)
    assert window.cad.transactions[len(steps):] == ["Create bound part"]
    edit_made(window)
    model = bound._selected_model()
    assert bound.selected == "BoundPart" and model["copies"][0]["position_mm"][2] == pytest.approx(585)
    # Stage BP3: a board made by clicking gets the workshop's default joint rule set, like one made in the form.
    assert model["spec"]["joints"]["set"]["key"] == bound.joints.default_set().key
    assert clicks.space is None and clicks._mode() == "part" and not box.note.isHidden()
    assert window.drawn[-1] is not None and not window.drawn[-1].proposal         # its faces shown while editing


def test_the_flip_button_is_there_when_advanced_is_opened_after_the_click(window):
    """December 2026: a click with "Advanced" closed hid ⇅, and nothing ever showed it again."""
    bound = _bound(window)
    box = bound.clicks.box
    bound.clicks.view_clicked([("Cabinet", "back")], BACK_CLICK)
    assert box.flip_button.isHidden()
    bound.advanced.setChecked(True)
    assert not box.flip_button.isHidden() and not box.kind_row.isHidden()
    bound.advanced.setChecked(False)
    assert box.flip_button.isHidden()


def test_flip_placing_alignment_copies_gap_and_thickness_only_change_the_preview(window):
    bound = _bound(window)
    bound.advanced.setChecked(True)                                  # ⇅, placing, gap: 'Advanced'
    clicks, box = bound.clicks, bound.clicks.box
    clicks.view_clicked([("Cabinet", "back")], BACK_CLICK)
    steps = list(window.cad.transactions)
    click(box.flip_button)                                           # lying → standing across
    assert clicks.kind == "partition" and "552 × 216 × 18 mm" in bound.preview.text()
    assert box.create_button.text() == tr("＋ Partition here") and bound.label_input.text() == tr("Partition")
    click(box.flip_button)                                           # → standing along: in the space (Nov 2026)
    assert clicks.kind == "divider" and bound.placing.currentData() == "spread"
    choose(box.placing, "face")                                      # on the clicked back when asked
    assert bound.start.face() == FaceRef("Cabinet", "back", "-y") and not box.align.isHidden()
    choose(box.align, "below")                                       # before the back: into it
    assert bound.align.currentData() == "below"
    choose(box.align, "above")
    box.gap.setValue(20)
    assert bound.start.gap.value() == 20 and bound._solution().copies[0].position[1] == pytest.approx(552 - 20 - 18)
    choose(box.kind, "shelf")
    assert clicks.kind == "shelf" and bound.placing.currentData() == "spread" and box.align.isHidden()
    box.count.setValue(3)
    assert bound.count.value() == 3 and tr("{count} pieces", count=3) in bound.preview.text()
    box.thickness.setValue(25)
    assert bound.thickness.value() == 25 and "× 25 mm" in bound.preview.text()
    choose(box.placing, "face")                                      # on a face: the shelf below the space
    assert bound.placing.currentData() == "face" and bound.start.face() == FaceRef("Cabinet", "shelf_02", "+z")
    choose(box.placing, "spread")
    assert window.cad.transactions == steps and all(m.proposal for m in window.drawn[-6:] if m is not None)
    bound.label_input.setText("Kitap rafı")                          # a name of one's own stays through a flip
    click(box.flip_button)
    assert bound.label_input.text() == "Kitap rafı"


def test_picking_one_face_in_3d_and_esc_cancels(window):
    bound = _bound(window)
    clicks = bound.clicks
    bound.create_part()                                              # BP1's default shelf, on the bottom
    edit_made(window)
    bound.advanced.setChecked(True)                                  # the form: under 'Advanced' (stage 3)
    bound.expert.setChecked(True)                                    # the face lists are open on the full page
    picker = bound.span_b.first
    click(picker.pick_button)
    assert clicks.armed is picker and picker.pick_button.isChecked() and not clicks.box.cancel_button.isHidden()
    # Esc (anywhere in FreeCAD) cancels; the face stays.
    before = picker.face()
    QApplication.sendEvent(window.panel, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Escape,
                                                    Qt.KeyboardModifier.NoModifier))
    assert clicks.armed is None and not picker.pick_button.isChecked() and picker.face() == before
    assert clicks.box.status.text() == tr("Picking cancelled; the face stays as it was.")
    # ⌖ again cancels too.
    click(picker.pick_button)
    click(picker.pick_button)
    assert clicks.armed is None
    # A click on a face sets it; Apply makes the change, one Undo step.
    click(picker.pick_button)
    steps = list(window.cad.transactions)
    shelf = next(p for p in CABINET.parts() if p.role == "shelf_01")       # on pins: set back from the front
    shelf_front = ("Cabinet", "Cabinet_shelf_01.Face1", (400.0, shelf.position[1], shelf.position[2] + 6))
    assert clicks.view_clicked([("Cabinet", "shelf_01")], shelf_front)
    assert picker.face() == FaceRef("Cabinet", "shelf_01", "-y") and clicks.armed is None
    assert bound.form_is_dirty() and window.cad.transactions == steps
    click(bound.update_button)
    assert window.cad.transactions[len(steps):] == ["Change bound part"]
    # A click on nothing Freeniture knows keeps waiting.
    click(picker.pick_button)
    clicks.view_clicked([], ("Box", "Face1", (5000.0, 5000.0, 5000.0)))
    assert clicks.armed is picker and clicks.box.status.objectName() == "error"
    clicks.disarm()


def test_clicking_a_bound_board_opens_it_and_its_buttons_change_it_one_step_each(window):
    bound = _bound(window)
    bound.advanced.setChecked(True)                                  # ⇅, placing, gap: 'Advanced'
    clicks, box = bound.clicks, bound.clicks.box
    clicks.view_clicked([("Cabinet", "back")], BACK_CLICK)
    clicks.create()
    edit_made(window)
    first = bound.selected
    clicks.view_clicked([("Cabinet", "shelf_01")], ("Cabinet", "Cabinet_back.Face1", (400.0, 552.0, 100.0)))
    clicks.create()
    edit_made(window)
    second = bound.selected
    assert first != second
    # A click on the first one's board (its front edge; a large face adds into the space in front of it, November
    # 2026): its page, all its copies selected in 3D, its faces marked.
    assert clicks.view_clicked([(first, "bound_1_01")], (first, "BoundBoard.Face1", (400.0, 0.0, 594.0)))
    assert bound.selected == first and window.selected_in_view[-1] == ("BoundPart_01",)
    assert clicks._mode() == "part" and not window.drawn[-1].proposal and len(window.drawn[-1].faces) == 6
    steps = len(window.cad.transactions)
    box.count.setValue(2)                                            # one Undo step
    assert window.cad.transactions[steps:] == ["Change bound part"] and len(bound._selected_model()["copies"]) == 2
    click(box.flip_button)                                           # turned in its space: one Undo step
    assert window.cad.transactions[steps:] == ["Change bound part"] * 2
    assert bound._selected_model()["copies"][0]["size_mm"] == pytest.approx([18, 552, 216])
    choose(box.placing, "face")                                      # on its first face (the left side)
    assert window.cad.transactions[steps:] == ["Change bound part"] * 3 and not box.align.isHidden()
    # Centred on the side's face it would stand half inside the side: refused (November 2026), the part unchanged.
    choose(box.align, "centre")
    assert window.cad.transactions[steps:] == ["Change bound part"] * 3 and not bound.form_is_dirty()
    assert box.status.objectName() == "error" and "⇲" in box.status.text()
    # Unapplied form changes are never sent by a button.
    bound.start.gap.setValue(40)
    box.count.setValue(3)
    choose(box.align, "below")
    assert window.cad.transactions[steps:] == ["Change bound part"] * 3
    assert box.status.text() == tr("Apply or undo the form changes first, then change the part.")
    clicks.view_clicked([(second, "bound_2_01")], (second, "BoundBoard001.Face1", (400.0, 300.0, 100.0)))
    assert bound.selected == first                                   # not left with unapplied changes
    bound._load_selected()
    # Two bound parts clicked together: the last one is shown, with a message.
    clicks.view_clicked([(first, "bound_1_01"), (second, "bound_2_01")], ("x", "", None))
    assert bound.selected == second and tr("One bound part at a time: {name} is shown.", name=tr("Shelf") + " 2") in \
        box.status.text()
    # Ctrl+Enter is Apply on the bound part page; Alt+1 opens its first face list.
    from mobilya.ui import access
    assert access.primary_button(window) is bound.update_button
    assert access.visible_sections(window)[0] is bound.place_section


def test_a_tree_click_a_dirty_form_and_a_miss_are_explained(window):
    bound = _bound(window)
    clicks = bound.clicks
    clicks.view_clicked([("Cabinet", "")], ("Cabinet", "", None))      # the cabinet in the tree
    assert clicks.space is None and clicks.box.status.text() == tr(
        "Click a face in the 3D view: the space in front of it is used.")
    clicks.view_clicked([], ("Box", "Face1", (5000.0, 5000.0, 5000.0)))
    assert clicks.space is None and clicks.box.status.objectName() == "error"
    bound.create_part()
    edit_made(window)
    bound.start.gap.setValue(120)
    clicks.view_clicked([("Cabinet", "back")], BACK_CLICK)
    assert clicks.space is None and bound.selected is not None
    # Outside the bound part page a click opens "This part" as before.
    choice = window.types.type_choice
    choice.setCurrentIndex(choice.findData("cabinet"))
    assert not clicks.wants_clicks() and window.drawn[-1] is None


def test_simple_page_full_page_names_and_the_narrow_panel(window):
    bound = _bound(window)
    sections = (bound.place_section, bound.a_section, bound.b_section)
    assert not any(s.is_expanded() for s in sections) and not bound.clicks.box.isHidden()
    bound.expert.setChecked(True)
    assert all(s.is_expanded() for s in sections)
    bound.clicks.view_clicked([("Cabinet", "back")], BACK_CLICK)
    QApplication.processEvents()
    assert bound.page.minimumSizeHint().width() <= 420
    from mobilya.ui import access
    access.name_buttons(window.panel)
    assert not access.unnamed_buttons(window.panel), [b.text() for b in access.unnamed_buttons(window.panel)]
    assert bound.start.pick_button.accessibleName() == tr("{face}: pick in 3D", face=tr("Placing face"))
    assert bound.clicks.box.flip_button.accessibleName() == tr("Flip the board")
    from mobilya.ui import tips
    assert tips.tip_of(bound.clicks.box.hint).key == "bound_space"
    assert tips.tip_of(bound.align.buttons()[0]).key == "bound_align"
    bound.expert.setChecked(False)
    assert not any(s.is_expanded() for s in sections)


NICHE_CLICK = (600.0, -500.0, 1000.0)     # the inner face of wall 2 of a U-shaped room 600 / 1000 / 600 mm


def test_the_bound_part_lesson_by_clicking(window):
    """November 2026 (the bound part revision, stage 4): the lesson is in a real niche, three shelves in three clicks."""
    from tests.test_stage_g_gui import Lesson
    user = window.document
    lesson = Lesson(window, "bound_niche")
    assert window.document != user
    kitchen = window.kitchen
    lesson.do("room_mode", lambda: choose(window.types.type_choice, "room"))

    def room():
        if not kitchen.sections[1].is_expanded():
            click(kitchen.sections[1].header)
        choose(kitchen.shape, "u")
        for (field, *_), length in zip(kitchen.wall_rows, (600, 1000, 600)):
            field.box.setValue(length)
        click(kitchen.room_button)
    lesson.do("room", room)
    lesson.do("mode", lambda: choose(window.types.type_choice, "bound"))
    clicks = window.bound.clicks
    name = window.project["room"]["name"]
    actions = []                                                     # the child test: at most 3 clicks, no typing

    def counted(action):
        actions.append(action)
        action()
    lesson.do("click", lambda: counted(lambda: clicks.view_clicked([(name, "wall_2")], (name, "Face1", NICHE_CLICK))))
    assert clicks.state("place") == "niche" and clicks.box.where.isVisible() and clicks.box.where.text()
    from mobilya.ui.lesson_box import resolve
    assert resolve(window, "bound.clicks.box.pieces=3") is clicks.box.pieces.buttons()[2]
    lesson.do("pieces", lambda: counted(lambda: click(clicks.box.pieces.buttons()[2])))
    lesson.do("shelf", lambda: counted(lambda: click(clicks.box.create_button)))
    assert len(actions) == 3
    QApplication.processEvents()

    def wider():
        choose(window.types.type_choice, "room")
        kitchen.wall_rows[1][0].box.setValue(1200)
        click(kitchen.room_button)
    lesson.do("follow", wider)
    assert window.lessons.run is None and "bound_niche" in window.prefs.get("lessons_done")
    assert window.document == user
    clicks.kind = "divider"
    window.new_project()
    assert clicks.kind == "shelf"                                    # every project starts with one shelf
    assert clicks.box.count.value() == 1 and window.bound.count.value() == 1
