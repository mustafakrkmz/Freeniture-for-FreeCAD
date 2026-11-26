"""The lesson "Your own template" (stage BP5), registered with the lesson engine of stage G.

A cabinet with three shelves spread as bound parts is saved as the workshop's own template and made again wider:
the shelves follow by their faces. Checks read the lesson's own project (``project_describe``) and the own template
library (``own_template_list``) through the API's read commands, like every lesson. Pure Python.
"""
from typing import Any

from .lessons import Context, Lesson, Step, all_of, has_cabinet, panel_is, register


def _spread_parts(context: Context, count: int = 3) -> list[dict[str, Any]]:
    found = []
    for part in (context.project() or {}).get("bound_parts", []) or []:
        layout = (part.get("spec") or {}).get("layout") or {}
        if layout.get("mode") == "spread" and layout.get("count") == count and part.get("state") == "ok":
            found.append(part)
    return found


def has_spread_shelves(context: Context) -> bool:
    """A bound part of three copies spread evenly, in the lesson's project."""
    return bool(_spread_parts(context))


def has_saved_template(context: Context) -> bool:
    """The library has a template saved from the lesson's own project."""
    label = (context.project() or {}).get("label", "")
    templates = context.read("own_template_list", {}).get("templates", [])
    return bool(label) and any(t.get("made_from") == label and t.get("bound_parts") for t in templates)


def made_again(context: Context) -> bool:
    """A second cabinet, 1400 mm wide, with bound parts standing in it (made from the template)."""
    project = context.project() or {}
    wide = [c for c in project.get("cabinets", []) if abs(float((c.get("parameters") or {}).get("width", 0)) - 1400)
            <= 0.5]
    if len(project.get("cabinets", [])) < 2 or not wide:
        return False
    names = {c["name"] for c in wide}
    for part in project.get("bound_parts", []) or []:
        spec = part.get("spec") or {}
        start = ((spec.get("layout") or {}).get("start") or {}).get("face") or {}
        if start.get("object") in names and part.get("state") == "ok":
            return True
    return False


OWN_TEMPLATE = Lesson(
    "own_template", "Your own template",
    "Save a cabinet with its bound shelves as a template of your own and make it again wider: the shelves follow.", (
        Step("cabinet", "Pick 'Empty carcass (with shelves)' in the Template list, make its width 1000 mm, set the "
                        "number of shelves to 0 in step 3 and press '＋ Add cabinet'.",
             "The shelves come next, as bound parts: they will follow the cabinet's faces.",
             "template", "form.preset_selector", has_cabinet(width=1000.0, shelf_count=0), lasting=True),
        Step("shelves", "Choose 'Bound part' at the top of the panel. In '1. Placing' choose 'Spread evenly' with 3 "
                        "copies, then press '＋ Add bound part'.",
             "Spread evenly: equal gaps between the bottom and the top, whatever the height. One Undo step.",
             "own_template", "solid.type_choice=bound", has_spread_shelves, lasting=True),
        Step("save", "On this page press 'Template ▾' and choose 'Save as template…'. Give it a name (e.g. 'Cabinet "
                     "with three shelves') and press 'Save template'.",
             "Freeniture makes the template again at its own sizes and compares every board and joint before it saves "
             "it; the file is in your user data folder.",
             "own_template", "own_templates.menu_button", has_saved_template, lasting=True),
        Step("make", "Choose 'Cabinet' at the top, open the Template list: under '— Own templates —' pick yours. Make "
                     "the width 1400 mm and press '＋ Create'.",
             "The cabinet, its shelves and their joints are made in one step; Edit ▸ Undo takes them away together.",
             "own_template_make", "form.preset_selector", made_again, lasting=True),
        Step("share", "'Own templates…' in the Freeniture menu lists your templates with a picture: rename, duplicate, "
                      "or export them to share with another workshop.",
             "An import never replaces one of your templates without asking; a template that differs can be kept "
             "beside yours as a copy.",
             "own_template", "form.preset_selector", all_of(made_again, panel_is("mode", "cabinet"))),
    ), mode="cabinet", order=65)

register(OWN_TEMPLATE, replace_existing=True)

__all__ = ["OWN_TEMPLATE", "has_saved_template", "has_spread_shelves", "made_again"]
