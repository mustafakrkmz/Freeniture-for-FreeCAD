"""October 2026 requests in the panel (in-memory FreeCAD): the bound part page and a drawer put into a gap keep the
outputs on the tab the user is looking at; the shelf inset and the place of the top in the cabinet form."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

from tests.test_stage_bp2_gui import BACK_CLICK, click, qt_app, window  # noqa: F401 (fixtures)


def _card(window):
    """The bound part page; a click into a gap of the cabinet: its card for the cabinet's own parts, a drawer chosen
    (November 2026: the card's "Drawer" does what the page's "＋ Drawer in this gap" did)."""
    from tests.test_stage_bp2_gui import choose
    choice = window.types.type_choice
    choice.setCurrentIndex(choice.findData("bound"))
    clicks = window.bound.clicks
    assert clicks.view_clicked([("Cabinet", "back")], BACK_CLICK)
    card = clicks.inside.card
    assert card.isVisible() and card.body.isVisible()
    choose(card.kind, "drawer")
    return clicks, card


def test_a_drawer_put_into_a_gap_keeps_the_outputs_on_their_tab(window):
    window.tabs.setCurrentWidget(window.drawing_tab)
    clicks, card = _card(window)
    assert window.tabs.currentWidget() is window.drawing_tab          # the bound part page does not jump away
    steps = list(window.cad.transactions)
    click(card.button)
    assert window.cad.transactions[len(steps):] == ["Drawer in a gap"]
    assert window.tabs.currentWidget() is window.drawing_tab
    model = next(c for c in window.project["cabinets"] if c["name"] == "Cabinet")
    assert tuple(model["parameters"]["gap_drawers"]) == (1003,)


def test_a_drawer_put_into_a_gap_can_get_its_front_over_the_carcass_edges(window):
    from tests.test_stage_bp2_gui import choose
    clicks, card = _card(window)
    box = clicks.box
    assert box.gap_front.isVisible() and box.gap_front.currentData() == "inset"
    choose(box.gap_front, "overlay")
    click(card.button)
    model = next(c for c in window.project["cabinets"] if c["name"] == "Cabinet")
    overrides = {(o["role"], o["key"]): o["value"] for o in model["parameters"]["overrides"]}
    assert overrides == {("drawer_13_face", "front"): "overlay"}
    face = next(p for p in model["parts"] if p["role"] == "drawer_13_face")
    assert face["position_mm"][1] == -18 and face["size_mm"][0] == 800 - 3


def test_the_form_offers_the_shelf_inset_the_top_and_the_drawer_bottom(window):
    from dataclasses import replace
    from mobilya.domain.cabinet import Cabinet
    form = window.form
    spec = form.spec()
    assert spec.shelf_inset == 0 and spec.top_mount == "over" and spec.drawer_bottom == "nailed"
    assert not form.row_visible("shelf_inset") and form.row_visible("shelf_inset_toggle")
    form.shelf_inset_toggle.setChecked(True)
    assert form.row_visible("shelf_inset") and form.spec().shelf_inset == 5        # the box offers 5 mm first
    form.inputs["shelf_inset"].setValue(35)
    form.choices["top_mount"].setCurrentIndex(form.choices["top_mount"].findData("inside"))
    spec = form.spec()
    assert (spec.shelf_inset, spec.top_mount) == (35, "inside")
    form.shelf_inset_toggle.setChecked(False)
    assert form.spec().shelf_inset == 0
    form.set_spec(Cabinet(shelf_count=2, drawer_count=1, drawer_height=150, shelf_inset=15, drawer_bottom="rabbet",
                          gap_drawers=(1002,), gap_drawer_front="overlay", gap_drawer_depth=400))
    assert form.shelf_inset_toggle.isChecked() and form.inputs["shelf_inset"].value() == 15
    assert form.row_visible("drawer_bottom") and form.row_visible("gap_drawer_front")
    spec = form.spec()
    assert (spec.drawer_bottom, spec.gap_drawer_front, spec.gap_drawer_depth) == ("rabbet", "overlay", 400)
    assert replace(spec, overrides=()) == spec


def test_the_frame_settings_show_with_a_framed_or_a_glass_door(window):
    from mobilya.domain.cabinet import Cabinet
    from mobilya.domain.overrides import Override
    form = window.form
    form.set_spec(Cabinet(width=800, door_count=2, shelf_count=1))
    assert not form.row_visible("frame_width") and not form.row_visible("frame_joint")
    style = form.choices["door_style"]
    style.setCurrentIndex(style.findData("framed"))
    assert form.row_visible("frame_width") and form.row_visible("frame_joint")
    joint = form.choices["frame_joint"]
    joint.setCurrentIndex(joint.findData("mitre"))
    assert form.spec().frame_joint == "mitre"
    # A slab cabinet with one door made a glass door in "This part" shows the frame settings as well.
    form.set_spec(Cabinet(width=800, door_count=2, shelf_count=1,
                          overrides=(Override("door_2", "style", "glass"),)))
    assert form.row_visible("frame_width") and form.row_visible("frame_joint")
    assert form.spec().frame_joint == "butt"
