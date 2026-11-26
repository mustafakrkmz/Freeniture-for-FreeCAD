"""November 2026: the form's choices as tiles, a picture with a word under it. Every tile has its picture, its word
and the word's Turkish; the carcass's choices (what it is, its shape and corner, the back, the base, an appliance
front) are tiles; a hidden tile leaves no hole."""
import json
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from mobilya.ui import choice_icons
from tests.test_placement_gui import app  # noqa: F401 (fixture)

TURKISH = json.loads((Path(__file__).parents[1] / "mobilya/translations/tr.json").read_text(encoding="utf-8"))
CARCASS = ("body", "corner_type", "corner_side", "corner_fitting", "back_type", "back_split", "back_split_axis",
           "base_kind", "niche_front", "cabineo_colour", "connector", "angle_type", "runner_mount",
           # stage 3: shelves and gaps, the doors' smaller choices, the worktop and the position
           "shelf_support", "gap_kind", "gap_drawer_front", "drawer_shelves", "door_fit", "door_leaves", "door_hinge",
           "corner_doors", "frame_joint", "hinge_angle", "sliding_pull", "box_height", "box_colour", "cutout",
           "run_wall", "rotation_input")


def test_every_word_under_a_picture_is_in_turkish():
    missing = sorted({text for text in choice_icons.SHORT.values() if text not in TURKISH})
    assert not missing


def test_every_picture_has_its_word():
    assert not [key for key in choice_icons.DRAWINGS if key not in choice_icons.SHORT and key[0] != "handle"
                and key[0] not in choice_icons.NUMBERED]


def test_an_angle_tile_is_drawn_for_any_hinge(app):  # noqa: F811 (a pixmap needs the application)
    assert choice_icons.icon("hinge_angle", 120) is not None and choice_icons.short("hinge_angle", 120) == ""


@pytest.fixture
def form(app):  # noqa: F811
    return app.form


@pytest.mark.parametrize("key", CARCASS)
def test_the_carcass_choices_are_tiles(form, key):
    from mobilya.ui.qt import QToolButton
    choice = form.choices[key] if key in form.choices else getattr(form, key)
    for button in choice.buttons():
        assert isinstance(button, QToolButton) and button.objectName() == "choiceTile"
        assert not button.icon().isNull() and button.text() and button.toolTip()


def test_a_table_closes_up_the_base_tiles(form):
    form.choices["body"].setCurrentIndex(form.choices["body"].findData("table"))
    form._refresh()
    shown = [b for b in form.base_kind.buttons() if not b.isHidden()]
    layout = form.base_kind.layout()
    assert [layout.getItemPosition(layout.indexOf(b))[:2] for b in shown] == [(0, 0), (0, 1)]


def test_a_runner_tile_chooses_the_first_system_of_its_kind(app):  # noqa: F811
    form = app.form
    combo = form.system_inputs["runner"]
    keys = [combo.itemData(i) for i in range(combo.count())]
    assert keys[0] == "" and form.runner_mount.currentData() == "side"
    form.runner_mount.setCurrentIndex(form.runner_mount.findData("box"))
    assert form.system_key("runner") == "samet_smartbox"
    form.runner_mount.setCurrentIndex(form.runner_mount.findData("under"))
    assert form.system_value("runner").mount == "under"
    combo.setCurrentIndex(0)                                    # the list chooses: the tile follows
    assert form.runner_mount.currentData() == "side"


def test_a_hinge_angle_tile_closes_up_to_the_hinge_s_angles(form):
    angle = form.choices["hinge_angle"]
    angle.set_available({110})
    shown = [b for b in angle.buttons() if not b.isHidden()]
    assert len(shown) == 1 and angle.layout().getItemPosition(angle.layout().indexOf(shown[0]))[:2] == (0, 0)


def test_the_angle_connector_is_summed_up(form):
    form.choices["connector"].setCurrentIndex(form.choices["connector"].findData("angle"))
    form._update_summaries()                                    # it raised before (no currentText on tiles)


def test_the_colours_of_a_leg_and_a_handle_are_samples_filled_again_for_each_model(form):
    """Stage 4: a leg's colours, its metal tip's and the handles' are sample tiles, filled again for every model."""
    from mobilya.domain.handles import MODELS as HANDLES
    from mobilya.domain.legs import MODELS as LEGS
    from mobilya.ui.qt import QToolButton
    form.base_kind.setCurrentIndex(form.base_kind.findData("legs"))
    for key, leg in LEGS.items():
        if len(leg.colours) > 1 and leg.accents:
            break
    form.leg_gallery.setCurrentIndex(form.leg_gallery.findData(key))
    assert [form.leg_colour._data[i] for i in range(form.leg_colour.count())] == list(leg.colours)
    for widget in (form.leg_colour, form.leg_accent):
        for button in widget.buttons():
            assert isinstance(button, QToolButton) and button.objectName() == "choiceTile"
            assert not button.icon().isNull() and button.text() and "(" not in button.text()
    form.leg_colour.setCurrentIndex(form.leg_colour.findData(leg.colours[-1]))
    assert form.spec().leg_colour == leg.colours[-1]
    many = max(HANDLES, key=lambda k: len(HANDLES[k].finishes))
    form._fill_handle(False, many, 128, "")
    assert form.handle_finish.count() == len(HANDLES[many].finishes) == len(form.handle_finish.buttons())
    form._fill_handle(False, min(HANDLES, key=lambda k: len(HANDLES[k].finishes)), 128, "")
    assert form.handle_finish.count() == len(form.handle_finish.buttons()) and form.handle_finish.currentIndex() == 0


def _all_tiles(choice):
    from mobilya.ui.qt import QToolButton
    assert choice.buttons()
    for button in choice.buttons():
        assert isinstance(button, QToolButton) and button.objectName() == "choiceTile"
        assert not button.icon().isNull() and button.text() and button.toolTip()


def test_the_other_panels_choices_are_tiles(app):  # noqa: F811
    """Stage 5: the kitchen's, the solid-wood form's, the canvas's and the bound part's choices are tiles too."""
    kitchen = app.kitchen
    for choice in (kitchen.shape, kitchen.opening_hinge, kitchen.opening_swing, kitchen.variant_choice,
                   kitchen.plan_mode, kitchen.free_kind, kitchen.free_seating):
        _all_tiles(choice)
    assert kitchen.free_seating.currentData() > 0                  # the seating overhang in mm, drawn with stools
    for key in ("kind", "leg_shape", "stretchers", "top_fixing", "back_style", "joint", "tenon_style",
                "stretcher_tenon"):
        _all_tiles(app.solid.form.choices[key])
    _all_tiles(app.solid.form.rotation_input)
    for choice in (app.canvas.fit, app.canvas.function, app.canvas.kind):
        _all_tiles(choice)
    from mobilya.ui.bound_click import ClickBox
    box = ClickBox()
    for choice in (box.kind, box.back_type, box.placing, box.align, box.gap_front):
        _all_tiles(choice)


def test_an_angle_tile_reads_its_number_and_its_name(form):
    button = form.choices["hinge_angle"].buttons()[0]
    assert button.text().endswith("°") and any(c.isalpha() for c in button.accessibleName())
