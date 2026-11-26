"""The lessons shipped with Freeniture (stage G). Texts are English sources, translated when shown.

Targets name panel controls as ``mobilya.ui.lesson_box.resolve`` reads them (attribute paths of the panel's
controller, ``[key]`` for a table entry, ``=value`` for one button of a choice, ``tab:`` for a tab of the outputs).
Model checks read the lesson's own project through the API's read commands; see ``mobilya.services.lessons``.
"""
from typing import Any

from .lessons import (
    Lesson, Step, all_of, exported, has_cabinet, has_exception, has_room, has_solid, no_finding, panel_in, panel_is,
    panel_test, register,
)


def _starts(prefix: str):
    return lambda value: isinstance(value, str) and value.startswith(prefix)


def _blum(value: Any) -> bool:
    """A cabinet's hinge system is Blum's (the cabinet keeps a copy: a dict in the model, a key in a form)."""
    if isinstance(value, dict):
        return value.get("brand") == "Blum"
    return isinstance(value, str) and value.startswith("blum")


FIRST_CABINET = Lesson(
    "first_cabinet", "Your first cabinet",
    "Pick a template, set the sizes, add the cabinet, change it and see its cut list.", (
        Step("template", "Choose Kitchen ▸ 'Kitchen base cabinet' in the Template menu. The form fills in its values.",
             "A template only fills the form: the FreeCAD model changes when you press Add or Apply.",
             "template", "form.preset_button", panel_is("form.preset", "kitchen_base")),
        Step("width", "Open step 2, 'Outside dimensions', and make the width 500 mm: type 500 and press Enter, or "
                      "use − and +.",
             "You may type 50 cm or 19 3/4 in as well; the value counts when you press Enter or leave the field.",
             "dimensions", "form.fields[width]", panel_is("form.width", 500)),
        Step("add", "Press '＋ Add cabinet'. The cabinet appears in the 3D view, board by board.",
             "One Undo step (Edit ▸ Undo). Every board is a FreeCAD solid with a name that never changes.",
             "add", "create_button", has_cabinet(width=500.0), lasting=True),
        Step("change", "Now make it 450 mm wide in the same field.",
             "The form says when it differs from the model; nothing changes in 3D yet.",
             "dimensions", "form.fields[width]", all_of(has_cabinet(), panel_is("form.width", 450))),
        Step("apply", "Press '✓ Apply changes': the cabinet in the model takes the new width.",
             "The boards keep their names; drawings, holes and lists follow at once.",
             "apply", "update_button", has_cabinet(width=450.0), lasting=True),
        Step("cut_list", "Open 'Drawings and lists' on the Freeniture toolbar and choose the 'Cut list' tab: every board "
                         "with its size, edge bands and grain.",
             "Cut size = finished size − edge band. 'Cut list CSV' writes it for the saw, an optimiser or Excel.",
             "cut_list", "tab:cutlist_tab", panel_is("tab", "cutlist")),
    ), order=10)

FRONTS_AND_ONE_PART = Lesson(
    "fronts_and_parts", "Doors, drawers, shelves and one part",
    "Shape the front with doors and drawers, then change one shelf by clicking it.", (
        Step("template", "Choose Kitchen ▸ 'Kitchen base (drawer + door)' in the Template menu.",
             "A drawer on top, a door and a shelf below.",
             "template", "form.preset_button", panel_is("form.preset", "kitchen_combo_base")),
        Step("doors", "Step 2: make the width 800 mm. Step 4, 'Doors': choose 2 doors.",
             "Over 600 mm wide, two doors open better and sag less. The door gap is in this step, under the front fit.",
             "doors", "form.fields[door_count]", all_of(panel_is("form.width", 800), panel_is("form.door_count", 2))),
        Step("drawers", "Step 5, 'Drawers': make it 2 drawers.",
             "With 'Fixed height' every drawer front stays 170 mm high; the doors take the rest of the front.",
             "drawers", "form.fields[drawer_count]", panel_is("form.drawer_count", 2)),
        Step("add", "Press '＋ Add cabinet'.", "",
             "add", "create_button", has_cabinet(width=800.0, door_count=2, drawer_count=2), lasting=True),
        Step("choose_shelf", "Click the shelf in the 3D view (untick 'Doors' to see inside), or press 'Choose a part "
                             "▾' and pick the shelf. 'This part' opens.",
             "Ctrl+click picks several parts of one cabinet; they change together.",
             "this_part", "choose_part_button", panel_is("part_kind", "shelf")),
        Step("shelf_up", "Press '▲ One hole up': the shelf moves one pin hole (32 mm) up, with its holes.",
             "Only this shelf changes: a part exception (✎). The cabinet's rule stays. One Undo step.",
             "shelf_pins", "part_page.buttons[up:height]", has_exception(role_prefix="shelf"), lasting=True),
        Step("back", "Press '← Back to the cabinet'. The changed shelf is listed with ✎ and marked in the cut list.",
             "'Back to the rule' in that list puts the shelf where the rule puts it.",
             "this_part", "part_page.back_button",
             all_of(panel_is("part_page", ()), has_exception(role_prefix="shelf"))),
    ), order=20)

KITCHEN = Lesson(
    "kitchen", "A kitchen with a sink and a hob",
    "Draw the room, add the sink, the dishwasher, the hob and the hood; the worktop follows.", (
        Step("room_mode", "At the top of the panel choose 'Kitchen'.",
             "A project can hold cabinets, a room and solid-wood pieces together.",
             "room", "solid.type_choice=room", panel_is("mode", "room")),
        Step("room", "Step 'Room and walls': choose one wall, make wall 1 3000 mm long and press 'Create the room'.",
             "Walls are see-through solids. L, U and galley rooms turn the runs at the corners.",
             "room", "kitchen.room_button", has_room, lasting=True),
        Step("sink", "Step 'Appliances': choose 'Sink' and press '＋ Add appliance'. A sink cabinet comes with the "
                     "worktop and its cut-out.",
             "The cut-out keeps at least 50 mm of worktop in front and behind; check it against the sink's template.",
             "worktop", "kitchen.kind_buttons[sink]", has_cabinet(cutout="sink"), lasting=True),
        Step("dishwasher", "Choose 'Dishwasher' and add it: it stands next to the sink, where its hoses reach.",
             "An integrated dishwasher gets a decor front and plinth; the worktop runs over it.",
             "appliances", "kitchen.kind_buttons[dishwasher]", has_cabinet(appliance=_starts("dishwasher")),
             lasting=True),
        Step("hob", "Choose 'Hob' and add it: a base cabinet with the hob's cut-out in the worktop.",
             "Keep the hob at least one cabinet away from a fridge or a tall unit.",
             "worktop", "kitchen.kind_buttons[hob]", has_cabinet(cutout="hob"), lasting=True),
        Step("hood", "A hob needs a hood above it. Choose 'Hood', wall 1, untick 'Next free place on the wall', type "
                     "1400 (where the hob cabinet starts) and add it.",
             "'Checks and fitting' warns while it is missing; the hood hangs at the height its datasheet asks.",
             "hood", "kitchen.appliance_auto",
             all_of(has_cabinet(appliance=_starts("hood")), no_finding("hood_missing")), lasting=True),
        Step("room_pdf", "In 'Drawings and lists', tab 'Room', press 'Room drawing PDF': the plan and the wall with the "
                         "worktop and the appliances.",
             "'Checks and fitting' in the panel says what is still free on the wall.",
             "kitchen_plan", "kitchen.pdf_button", exported("Room drawing saved: {result}")),
    ), mode="cabinet", order=30)

PRODUCTION = Lesson(
    "production", "Sending it to the workshop",
    "Drilling plan, labels, sheet plan and CNC programs for one cabinet.", (
        Step("cabinet", "Choose Kitchen ▸ 'Kitchen drawer base' in the Template menu and press '＋ Add cabinet'.", "",
             "add", "form.preset_button", has_cabinet(), lasting=True),
        Step("holes", "Open 'Drawings and lists' and the 'Holes' tab: every board with its numbered holes, seen from "
                      "outside.",
             "The 32 mm system: shelf pin holes 37 mm from the front edge, 32 mm apart.",
             "holes", "tab:drill_tab", panel_is("tab", "holes")),
        Step("drilling_pdf", "Press 'Drilling plan PDF' and save it: a page per board with its hole table.", "",
             "holes", "drill_pdf_button", exported("Drilling plan saved: {result}")),
        Step("labels", "Open the 'Production' tab and press 'Labels PDF': a label for every part, with its barcode.",
             "Choose a sheet (A4 3×8 …) or a roll printer; 'Label fields…' moves the fields.",
             "labels", "production.labels_button", exported("Labels saved: {result}")),
        Step("sheets", "Open the 'Sheet plan' tab: how the parts lie on the sheets for the saw.",
             "Saw kerf and edge trim are set above the plan; parts with grain are never turned.",
             "sheet", "tab:sheet_tab", panel_is("tab", "sheet")),
        Step("cnc", "Back in 'Holes', tick 'Sheet programs' and press 'CNC programs': a router program per sheet and "
                    "a page per sheet for the operator in a new folder.",
             "Dry-run every program on your machine first (in the air). The folder's README says how to clamp.",
             "cnc", "cnc_checks[sheet]",
             all_of(panel_test("cnc_formats", lambda formats: "sheet" in formats),
                    exported("CNC files saved (folder, number of files): {result}"))),
    ), order=40)

SOLID_TABLE = Lesson(
    "solid_table", "A solid-wood table",
    "A table from timber: template, mortise and tenon joints, the stock list.", (
        Step("solid_mode", "At the top of the panel choose 'Solid-wood furniture'.",
             "Tables, benches and chairs are made of timber parts with joints, not of boards.",
             "table", "solid.type_choice=solid", panel_is("mode", "solid")),
        Step("template", "Pick 'Dining table for 6' in the Template list.", "",
             "table", "solid.form.preset_selector", panel_is("solid.preset", "dining_table_6")),
        Step("joints", "Step 'Joints': under 'Where two tenons meet' choose 'Mitred tenons meeting in the leg'.",
             "Two tenons meeting in one leg are mitred so both stay long; the drawing shows the joint.",
             "tenon", "solid.form.choices[tenon_style]=mitred", panel_is("solid.tenon_style", "mitred")),
        Step("add", "Press '＋ Add piece': the table is built in 3D with its joints cut.",
             "Each part is one solid and no two parts share wood (checked).",
             "table", "solid.create_button", has_solid(tenon_style="mitred"), lasting=True),
        Step("checks", "In 'Drawings and lists', tab 'Solid wood', open 'Joints and checks': every joint with its "
                       "sizes and the strength checks.",
             "Sag of the top and the rails, slender legs, tipping, wood movement of the top.",
             "tenon", "tab:solid.checks_text", all_of(panel_is("tab", "solid"), panel_is("solid.details", "checks"))),
        Step("stock_csv", "Open 'Stock list' next to it and press 'Stock list CSV': every part's net and rough size, "
                          "for buying the timber.",
             "Rough = net + planing and length allowance; m³, board feet and weight per species.",
             "stock", "solid.stock_button", exported("Stock list saved: {result}")),
    ), order=50)

CATALOGUES = Lesson(
    "catalogues", "Supplier hinges and inches",
    "Drill for a maker's hinges and show the sizes in inches.", (
        Step("cabinet", "Choose Kitchen ▸ 'Kitchen base cabinet' in the Template menu and press '＋ Add cabinet'.", "",
             "add", "form.preset_button", has_cabinet(door_count=1), lasting=True),
        Step("hinge", "Step 7, 'Accessories': in 'Hinge system' choose a Blum hinge.",
             "Cups, dowels and plate holes are then drilled as the maker's catalogue says.",
             "hinge", "form.system_inputs[hinge]", panel_test("form.hinge_system", _blum)),
        Step("apply", "Press '✓ Apply changes'.",
             "The cabinet keeps a copy of the system, so the file drills the same on every computer.",
             "apply", "update_button", has_cabinet(hinge_system=_blum), lasting=True),
        Step("hardware", "Open the 'Hardware' tab: the hinges are listed with Blum's article numbers.", "",
             "hinge", "tab:hardware_tab", panel_is("tab", "hardware")),
        Step("inches", "Press 'Catalogues and units…' (Hardware tab or the Freeniture menu), choose inches and press OK.",
             "The panel, cut list, labels and drawings change; CNC files, DXF and JSON stay in mm.",
             "inch", "catalogue_button", panel_in("unit", ("in", "in_dec"))),
        Step("type_inches", "Type 31 1/2 as the width in step 2 and press '✓ Apply changes'.",
             "31 1/2 in = 800.1 mm. A fraction is always inches; type '800 mm' for millimetres.",
             "inch", "form.fields[width]", has_cabinet(width=lambda width: abs(float(width) - 800.1) < 0.05),
             lasting=True),
        Step("millimetres", "Back to millimetres: 'Catalogues and units…', choose millimetres, OK.", "",
             "inch", "catalogue_button", panel_is("unit", "mm")),
    ), order=60)

SHIPPED = (FIRST_CABINET, FRONTS_AND_ONE_PART, KITCHEN, PRODUCTION, SOLID_TABLE, CATALOGUES)
for _lesson in SHIPPED:
    register(_lesson, replace_existing=True)

from . import lesson_bound  # noqa: E402,F401 - stage BP2: "Bound part: a shelf in a niche" (registers itself)
from . import lesson_own_template  # noqa: E402,F401  (stage BP5: "Your own template")
