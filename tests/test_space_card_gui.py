"""November 2026, the bound part revision (stage 1) in the panel (in-memory FreeCAD): on the bound part page a click
into a space of a cabinet opens a card that puts the cabinet's own parts there (shelves, uprights, a drawer, a door:
one Undo step each, the cabinet form unchanged); "Bound part" above it still gives a bound part and is remembered. Also
the two faults the audit found: the copies carried over to the next part, and an empty band under the furniture type."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

from mobilya.i18n import tr
from mobilya.ui.qt import QApplication, QLabel
from tests.test_stage_bp2_gui import BACK_CLICK, _bound, choose, click, qt_app, window  # noqa: F401 (fixtures)

MIDDLE = ("Cabinet", "Cabinet_back.Face1", (400.0, 552.0, 360.0))      # the back, between the two shelves


def _page(window):
    choice = window.types.type_choice
    choice.setCurrentIndex(choice.findData("bound"))
    return window.bound.clicks


def _model(window):
    return next(c for c in window.project["cabinets"] if c["name"] == "Cabinet")["parameters"]


def _words(widget):
    return sum(len(label.text().split()) for label in widget.findChildren(QLabel)
               if label.isVisibleTo(widget) and label.text().strip())


def test_a_click_into_a_cabinet_offers_its_own_parts_and_puts_two_shelves_in_one_step(window):
    clicks = _page(window)
    card, bound = clicks.inside.card, window.bound
    assert card.isHidden()                                           # nothing clicked yet
    assert clicks.view_clicked([("Cabinet", "back")], BACK_CLICK)
    assert card.isVisible() and card.body.isVisible() and card.into.currentData() == "cabinet"
    assert tr("bay {bay}, gap {gap}", bay=1, gap=3) in card.where.text() and "764 × 216 mm" in card.where.text()
    # the bound part form, its two add buttons and its help step back: one way to add, few words to read
    for widget in (bound.form_rest, bound.create_button, bound.help_box, clicks.box.create_button):
        assert not widget.isVisible()
    assert _words(bound.page) <= 90, _words(bound.page)
    choose(card.count, 2)
    assert card.button.text() == tr("＋ Put in {count} shelves", count=2)
    assert card.info.text() == tr("Equal gaps: {size} mm", size="60")
    steps = list(window.cad.transactions)
    click(card.button)
    assert window.cad.transactions[len(steps):] == ["Put into a space"]          # one Undo step
    params = _model(window)
    assert tuple(params["shelf_layouts"]) == ("= = =/3",)           # real shelves of the bay: its top gap in three
    assert clicks.space is None and card.isHidden() and card.count.currentData() == 1           # ready for the next
    assert tr("Shelves put into {space}: {count}.", space=tr("bay {bay}, gap {gap}", bay=1, gap=3), count=2) \
        in clicks.box.status.text()
    assert window.types.type_choice.currentData() == "bound"         # the page stays: the next space is one click


def test_an_upright_asks_before_it_makes_the_shelves_fixed(window):
    clicks = _page(window)
    card = clicks.inside.card
    clicks.view_clicked([("Cabinet", "back")], MIDDLE)
    choose(card.kind, "upright")
    assert card.count.isVisible() and card.button.text() == tr("＋ Put in an upright")
    asked = []
    clicks.inside.ask = lambda text: asked.append(text) or False
    steps = list(window.cad.transactions)
    click(card.button)
    assert asked and window.cad.transactions == steps                # "No": nothing changes
    clicks.inside.ask = lambda text: True
    click(card.button)
    params = _model(window)
    assert tuple(params["splits"]) == ("B1G2 x = =",) and set(params["fixed_shelves"]) == {"shelf_01", "shelf_02"}
    assert window.cad.transactions[len(steps):] == ["Put into a space"]


def test_a_door_on_a_space_of_a_split_and_off_again(window):
    clicks = _page(window)
    card = clicks.inside.card
    clicks.inside.ask = lambda text: True
    clicks.view_clicked([("Cabinet", "back")], MIDDLE)
    choose(card.kind, "upright")
    click(card.button)
    clicks.view_clicked([("Cabinet", "back")], ("Cabinet", "Cabinet_back.Face1", (200.0, 552.0, 360.0)))
    assert clicks.inside.kind() == "upright"                         # the kind stays for the next job
    choose(card.kind, "door")
    assert not card.count.isVisible() and card.button.text() == tr("＋ Put a door on it")
    click(card.button)
    assert tuple(_model(window)["space_doors"]) == ("B1G2.1",)
    clicks.view_clicked([("Cabinet", "back")], ("Cabinet", "Cabinet_back.Face1", (200.0, 552.0, 360.0)))
    assert card.button.text() == tr("− Take the door off")
    click(card.button)
    assert tuple(_model(window)["space_doors"]) == ()


def test_bound_part_stays_one_choice_away_and_is_remembered(window):
    clicks = _page(window)
    card, bound = clicks.inside.card, window.bound
    clicks.view_clicked([("Cabinet", "back")], BACK_CLICK)
    choose(card.into, "bound")
    assert card.isVisible() and not card.body.isVisible()            # the choice stays above the bound part form
    assert clicks.box.create_button.isVisible() and bound.joints.line.isVisible() and bound.advanced.isVisible()
    assert bound.form_rest.isHidden() and bound.create_button.isHidden()      # stage 3: the form under 'Advanced'
    assert clicks.state("into") == "bound"
    clicks.view_clicked([("Cabinet", "back")], MIDDLE)
    assert card.into.currentData() == "bound" and clicks.box.create_button.isVisible()
    choose(card.into, "cabinet")
    assert card.body.isVisible() and not clicks.box.create_button.isVisible()


def test_no_card_outside_the_cabinet_and_the_mouse_says_what_a_click_does(window):
    clicks = _page(window)
    clicks.view_clicked([("Cabinet", "top")], ("Cabinet", "Cabinet_top.Face1", (400.0, 280.0, 720.0)))
    assert clicks.inside.card.isHidden()
    _marks, text = clicks._hover_for((400.0, 552.0, 360.0), "Cabinet", "back")
    assert text.startswith(tr("Click: choose what goes into this space of the cabinet ({space}).", space="")[:20])
    clicks.inside.set_into("bound")
    _marks, text = clicks._hover_for((400.0, 552.0, 360.0), "Cabinet", "back")
    assert not text.startswith(tr("Click: choose what goes into this space of the cabinet ({space}).", space="")[:20])


def test_the_next_bound_part_starts_from_one_copy(window):
    bound = _bound(window)
    clicks, box = bound.clicks, bound.clicks.box
    clicks.view_clicked([("Cabinet", "back")], BACK_CLICK)
    box.count.setValue(2)
    click(box.create_button)
    QApplication.processEvents()
    assert box.count.value() == 1 and bound.count.value() == 1      # it stayed 2: a partition next came out twice


def test_no_empty_band_under_the_furniture_type_on_the_bound_part_page(window):
    _page(window)
    QApplication.processEvents()
    assert not window.tree_splitter.isVisible()                      # the cabinet steps' empty splitter goes too
    choice = window.types.type_choice
    choice.setCurrentIndex(choice.findData("cabinet"))
    QApplication.processEvents()
    assert window.tree_splitter.isVisible() and window.cabinet_page.isVisible()
