"""Commands for an assistant that is spoken to (November 2026): what a person says in one sentence, one command.

``cabinet_options`` gives every choice of a cabinet with its name in the interface language and the words it is
known by, so "adjustable legs", "confirmat" or "back in a groove" maps to the right value of ``cabinet_update``.
``door_place`` puts a door over whole bays ("a door on the left bay with three hinges"): the door map's cells and
codes, its pair and the door's hinge side and number of hinges are worked out here instead of by the assistant.
"""
from dataclasses import replace
from typing import Any

from mobilya.domain.cabinet import DOOR_HINGE_SIDES, Cabinet, gap_door_span
from mobilya.domain.overrides import Override
from mobilya.i18n import tr
from mobilya.services import door_map
from mobilya.services.setting_names import choices, labels
from .. import preview
from ..registry import MODEL, READ, ApiError, command
from ..schemas import name_schema

# What only makes sense together, said once so an assistant never has to guess it.
NOTES = (
    "base_type only matters when plinth_height > 0: plinth (a plinth panel, the sides reach the floor), legs, or "
    "plinth_legs (hidden legs behind a clip-on plinth); plinth_height 0 = no base, the cabinet stands on its bottom. "
    "The legs are leg_model (adjustable kitchen legs, adjustable metal legs, levelling feet, plastic glides 4–7 mm, "
    "conical, prism, square, solid wood with a metal tip, bun, turned, hairpin, metal cone) in leg_colour (and "
    "leg_accent for a metal tip), sized by leg_top/leg_bottom (0 = usual); plinth_height is their height. A plinth "
    "can have plinth_back (one at the back) and plinth_supports between the two.",
    "connector is the carcass joint of the whole cabinet; dowel_size goes with connector dowel, minifix_size with "
    "minifix.",
    "back_type surface = nailed on the back (overlay, the standard), groove = in a groove (back_groove_setback, back_groove_depth), rabbet = in "
    "a rabbet (back_rabbet_depth), none = open back.",
    "partition_count splits the cabinet into bays (partition_count 1 = two equal bays); bay_shelves gives the shelves "
    "of each bay from the left (e.g. [3, 7]); shelf_count is the shelves of every bay when bay_shelves is empty. shelf_layouts sets the gaps between the shelves "
    "of each bay from the bottom instead of equal spacing: '=' an equal share, 300 a 300 mm gap, 600/3 600 mm split "
    "into 3 equal gaps (e.g. ['300 = = 400']); [] goes back to equal spacing.",
    "door_count puts doors over the whole front of every bay; for a door on one bay use door_place. A door's number of "
    "hinges and its hinge side are part exceptions (part_change with key hinges / hinge_side on the door's role).",
)
NUMBERS = ("width", "height", "depth", "panel_thickness", "back_thickness", "front_thickness", "plinth_height",
           "shelf_count", "partition_count", "door_count", "drawer_count", "front_gap", "handle_spacing")


@command("cabinet_options", "The choices of a cabinet by name",
         "Every setting of a cabinet that has choices (joints, back, base and legs, doors, handles, drawers, top, "
         "shelves, corner) with each value's name in the interface language, the main sizes, and notes on what goes "
         "together. Use it to turn spoken words into the values of cabinet_create and cabinet_update.", access=READ)
def cabinet_options(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    names = labels()
    found = {}
    for key, values in choices().items():
        found[key] = {"name": names.get(key, (key.replace("_", " "), ""))[0],
                      "choices": [{"value": value, "name": text} for value, text in values]}
    sizes = {key: names[key][0] if key in names else key.replace("_", " ") for key in NUMBERS}
    return {"choices": found, "numbers": sizes, "units": "mm", "notes": list(NOTES)}


def _properties() -> dict[str, Any]:
    return {
        "name": name_schema(),
        "bays": {"type": "array", "items": {"type": "integer", "minimum": 1, "maximum": 20}, "description": tr(
            "The bays (1 = the leftmost) that get a door; all bays when left out.")},
        "lowest_gap": {"type": "integer", "minimum": 1, "description": tr(
            "The lowest gap between the shelves the door covers (1 = the lowest); the whole height when left out.")},
        "highest_gap": {"type": "integer", "minimum": 1, "description": tr(
            "The highest gap the door covers; the whole height when left out.")},
        "one_door": {"type": "boolean", "default": False, "description": tr(
            "One door over all the bays given instead of one door in each.")},
        "pair": {"type": "boolean", "default": False, "description": tr(
            "Two leaves meeting in the middle, hinged on their outer edges.")},
        "hinge_side": {"type": "string", "enum": list(DOOR_HINGE_SIDES), "description": tr(
            "The hinge side of the new door(s).")},
        "hinges": {"type": "integer", "minimum": 2, "maximum": 8, "description": tr(
            "The number of hinges of each new door; the rule's number when left out.")},
        "replace_front_doors": {"type": "boolean", "default": False, "description": tr(
            "The cabinet has doors over its whole front (door_count): take them off first.")},
    }


@command("door_place", "Put a door on bays",
         "Puts a door over whole bays (or some of their gaps) of a cabinet, with its hinge side and number of hinges, "
         "e.g. a door on the left bay with three hinges: {\"name\": \"Cabinet001\", \"bays\": [1], \"hinges\": 3}. "
         "Drawers it closes in front become inner drawers (said in the warnings). One Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, properties=_properties, required=("name",),
         examples=({"name": "Cabinet001", "bays": [1], "hinge_side": "left", "hinges": 3},))
def door_place(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    model = session.cabinet(args["name"])
    cabinet = Cabinet.of(model["parameters"])
    warnings = []
    if cabinet.door_count:
        if not args.get("replace_front_doors"):
            raise ApiError(tr("This cabinet has doors over its whole front ({count} in every bay). Take them off with "
                              "replace_front_doors, or change door_count.", count=cabinet.door_count), "refused")
        cabinet = replace(cabinet, door_count=0)
        warnings.append(tr("The doors over the whole front were taken off."))
    cells = sorted({(bay, gap) for bay, gap, *_ in cabinet.gaps()})
    present = sorted({bay for bay, _ in cells})
    wanted = sorted({bay - 1 for bay in args.get("bays") or ()}) or present
    missing = [bay + 1 for bay in wanted if bay not in present]
    if missing:
        raise ApiError(tr("The cabinet has {count} bays; there is no bay {bays}.", count=len(present),
                          bays=", ".join(map(str, missing))), "refused")
    low, high = args.get("lowest_gap", 1), args.get("highest_gap", 10 ** 6)
    groups = [wanted] if args.get("one_door") else [[bay] for bay in wanted]
    codes, added = tuple(cabinet.gap_doors), []
    for group in groups:
        selection = [(bay, gap) for bay, gap in cells if bay in group and low <= gap <= high]
        if not selection:
            raise ApiError(tr("Bay {bay} has no gap {low}–{high}.", bay=group[0] + 1, low=low,
                              high=min(high, max(g for b, g in cells if b == group[0]))), "refused")
        new = door_map.add_merged(replace(cabinet, gap_doors=codes), selection)
        added += sorted(set(new) - set(codes))
        codes = new
    if args.get("pair"):
        paired = [Cabinet.gap_door_code(*gap_door_span(code), pair=True) for code in added]
        codes = tuple(sorted((set(codes) - set(added)) | set(paired)))
        added = paired
    spec = replace(cabinet, gap_doors=codes, overrides=door_map.kept_overrides(cabinet, codes))
    roles = sorted(door_map.roles(spec, added))
    own = {key: args[key] for key in ("hinge_side", "hinges") if key in args}
    if own:
        kept = [o for o in spec.overrides if not (o.role in roles and o.key in own)]
        spec = replace(spec, overrides=tuple(kept) + tuple(Override(role, key, value) for role in roles
                                                            for key, value in own.items()))
    behind = door_map.behind_text(door_map.behind(cabinet, added))
    if behind:
        warnings.append(behind)
    label = model.get("label", model["name"])
    if dry_run:
        result = preview.cabinet_preview(spec, label, preview.project_units(session).get(model["name"], ""),
                                         model.get("placement", {}).get("z", 0.0), None)
        result.update(doors=roles, notes=warnings)
        return result
    session.cad.resize_cabinet(session.document, model["name"], spec, None, None)
    return {"document": session.document, "name": model["name"], "label": label, "doors": roles,
            "warnings": warnings + preview.warnings(spec)}
