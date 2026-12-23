"""The workshop's starting values for new cabinets (November 2026), resolved in one order everywhere.

A cabinet setting is looked up through layers, the more specific first wins:

1. ``program``  - the program's own value (``Cabinet``'s field default);
2. ``workshop`` - the workshop's own default, kept once in the preferences (``cabinet_defaults``);
3. ``template`` - what a chosen template (preset) sets explicitly;
4. ``project``  - the project's own defaults, kept in the document's metadata (``MobilyaProjectDefaults``);
5. ``cabinet``  - what the cabinet itself has (its stored parameters);
6. ``part``     - a part exception (``Cabinet.overrides``; resolved by the cabinet itself, listed here only by name).

A layer only gives the keys it sets. A new cabinet is made from layers 1-4 once, when it is created; afterwards its own
parameters are what it is, so changing a default never changes a cabinet already in a project. Applying new defaults
to existing cabinets is a separate step with a preview (``changes``) that the user confirms.

The stored values are checked like a cabinet (``Cabinet(**values)``): a key the program does not know, a value of the
wrong type or a combination a cabinet refuses is dropped with a log line, never raised at the user, so a broken file
falls back to the program's values and nothing is deleted from it. Pure Python: no FreeCAD, no Qt.
"""
from dataclasses import fields, replace
import json
import logging
import math
from typing import Any, Iterable

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.material_names import shown as material_label
from mobilya.i18n import tr

LOG = logging.getLogger("mobilya")
PREFERENCE = "cabinet_defaults"            # preferences.json: {"version": 1, "values": {...}}
PROJECT_META = "MobilyaProjectDefaults"    # the document's metadata: the same JSON
VERSION = 1
LAYERS = ("program", "workshop", "template", "project", "cabinet", "part")

# The settings a workshop sets once, by the group the settings centre shows them in.
GROUPS = {
    "carcass": ("width", "height", "depth", "material", "panel_thickness", "top_mount", "bottom_mount", "shelf_count",
                "shelf_support", "back_type", "back_material", "back_thickness", "base_type", "plinth_height",
                "plinth_setback", "worktop_material"),
    "fronts": ("front_material", "front_thickness", "door_overlay", "front_gap", "hinge_side", "hinge_angle",
               "hinge_end", "handle_type", "handle_spacing", "handle_position"),
    "drawers": ("drawer_box_thickness", "drawer_bottom", "gap_drawer_front", "drawer_slide_length",
                "drawer_position"),
    "joints": ("connector", "dowel_size", "minifix_size", "angle_type", "cabineo_type", "cabineo_colour",
               "shelf_pin_steps", "shelf_pin_line", "pin_line_bottom", "pin_line_top"),
}
KEYS = tuple(key for keys in GROUPS.values() for key in keys)
# Thickness and the material it is cut from, for the catalogue check.
THICKNESS_OF = {"panel_thickness": "material", "front_thickness": "front_material", "back_thickness": "back_material",
                "drawer_box_thickness": "material"}
_FIELDS = {f.name: f for f in fields(Cabinet)}
PROGRAM = {key: _FIELDS[key].default for key in KEYS}


def _plain(key: str, value: Any) -> Any:
    """``value`` as the type the cabinet field has, or None when it cannot be one."""
    default = PROGRAM[key]
    if isinstance(value, bool) or value is None:
        return value if isinstance(default, bool) else None
    if isinstance(default, str):
        return value.strip() if isinstance(value, str) and len(value) < 200 else None
    if not isinstance(default, (int, float)) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    if isinstance(default, int):
        return int(value) if float(value).is_integer() else None
    return float(value)


def checked(values: Any) -> dict[str, Any]:
    """The values a cabinet takes: unknown keys and wrong types left out, then the combination checked; a value that
    makes a cabinet refuse the whole is left out one by one (logged), so the rest still apply."""
    if not isinstance(values, dict):
        return {}
    kept = {}
    for key, value in values.items():
        if key in PROGRAM and (plain := _plain(key, value)) is not None:
            kept[key] = plain
        else:
            LOG.warning("Default %s=%r is not a cabinet setting; left out", key, value)
    try:
        Cabinet(**kept)
        return kept
    except (TypeError, ValueError):
        pass
    for key in list(kept):
        try:
            Cabinet(**{key: kept[key]})
        except (TypeError, ValueError):
            LOG.warning("Default %s=%r is refused by a cabinet; left out", key, kept.pop(key))
    try:
        Cabinet(**kept)
    except (TypeError, ValueError):
        LOG.warning("Defaults %r do not make a cabinet together; the program's values are used", kept)
        return {}
    return kept


def read(data: Any) -> dict[str, Any]:
    """The values of a stored layer: ``{"version": 1, "values": {...}}``, or a bare dict (written before versions)."""
    if isinstance(data, str):
        try:
            data = json.loads(data) if data.strip() else {}
        except ValueError:
            LOG.warning("Stored defaults are not JSON; the program's values are used")
            return {}
    if isinstance(data, dict) and "values" in data:
        if int(data.get("version", VERSION) or VERSION) > VERSION:
            LOG.warning("Defaults of a newer version (%s); the known settings are used", data.get("version"))
        data = data["values"]
    return checked(data)


def stored(values: dict[str, Any]) -> dict[str, Any]:
    """What is kept: only the values that differ from the program's, with the version. A refused value raises the
    cabinet's own (translated) ValueError, so nothing wrong is ever saved."""
    clean = {key: _plain(key, value) for key, value in values.items() if key in PROGRAM}
    if any(value is None for value in clean.values()):
        raise ValueError(tr("A default has a value of the wrong kind."))
    Cabinet(**clean)
    return {"version": VERSION, "values": {k: v for k, v in sorted(clean.items()) if v != PROGRAM[k]}}


def workshop(prefs: Any) -> dict[str, Any]:
    return read(prefs.get(PREFERENCE, {}))


def project(project_data: dict[str, Any] | None) -> dict[str, Any]:
    return read((project_data or {}).get("defaults") or "")


def resolve(*layers: tuple[str, dict[str, Any]]) -> tuple[dict[str, Any], dict[str, str]]:
    """Every setting and the layer it comes from, the program's values under the given (name, values) layers in
    order (later wins)."""
    values, sources = dict(PROGRAM), dict.fromkeys(PROGRAM, "program")
    for name, layer in layers:
        for key, value in (layer or {}).items():
            if key in values:
                values[key], sources[key] = value, name
    return values, sources


def template_values(cabinet: Cabinet) -> dict[str, Any]:
    """What a template sets explicitly: the settings it gives a value other than the program's."""
    return {key: getattr(cabinet, key) for key in KEYS if getattr(cabinet, key) != PROGRAM[key]}


def new_cabinet(prefs: Any, project_data: dict[str, Any] | None = None, template: Cabinet | None = None,
                **given: Any) -> Cabinet:
    """A new cabinet: the program's values, the workshop's, the template's, then the project's (``given`` last: what
    the user typed). A combination a cabinet refuses falls back layer by layer, the user's input never silently."""
    layers = [("workshop", workshop(prefs))]
    if template is not None:
        layers.append(("template", template_values(template)))
    layers.append(("project", project(project_data)))
    base = template or Cabinet()
    values, _ = resolve(*layers)
    try:
        return replace(base, **{**values, **given})
    except ValueError:
        LOG.warning("Defaults do not fit together; the template's own values are used")
        return replace(base, **given)


def source_name(layer: str) -> str:
    return {"program": tr("program"), "workshop": tr("workshop default"), "template": tr("template"),
            "project": tr("this project"), "cabinet": tr("this cabinet"), "part": tr("this part")}.get(layer, layer)


def thickness_warning(catalog: Any, material: str, thickness: float) -> str:
    """A warning when the catalogue has sheets of ``material`` but none ``thickness`` thick ("" when it fits or the
    material has no sheets in the catalogue at all)."""
    name = " ".join(str(material).split()).casefold()
    have = sorted({float(s.thickness) for s in getattr(catalog, "sheets", ())
                   if " ".join(s.material.split()).casefold() == name})
    if not have or any(abs(t - float(thickness)) < 1e-6 for t in have):
        return ""
    return tr("{material} is not in the catalogue {thickness:g} mm thick (it has: {have}).", material=material_label(material),
              thickness=float(thickness), have=", ".join(f"{t:g} mm" for t in have))


def thickness_warnings(catalog: Any, values: dict[str, Any]) -> list[str]:
    merged, _ = resolve(("given", values))
    found = []
    for thickness, material in THICKNESS_OF.items():
        text = thickness_warning(catalog, merged[material], merged[thickness])
        if text and text not in found:
            found.append(text)
    return found


def changes(models: Iterable[dict], values: dict[str, Any], keys: Iterable[str]) -> list[tuple[dict, Cabinet, list]]:
    """The preview of applying these defaults to cabinets already made: (model, new cabinet, [(key, old, new)]) for
    each cabinet they change; a cabinet the values do not fit is left out (its exceptions and the rest stay)."""
    wanted = {key: values[key] for key in keys if key in values}
    found = []
    for model in models:
        try:
            cabinet = Cabinet.of(model["parameters"])
            new = replace(cabinet, **wanted)
        except (TypeError, ValueError, KeyError):
            continue
        diff = [(key, getattr(cabinet, key), value) for key, value in wanted.items() if getattr(cabinet, key) != value]
        if diff:
            found.append((model, new, diff))
    return found
