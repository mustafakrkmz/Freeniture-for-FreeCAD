"""Render: a photo-like image of the design, made by the user's own Blender (Cycles) in the background.

``render_options`` says what can be chosen (lights, cameras, qualities, the looks) and which look each material of
the project gets; ``render_image`` renders and waits (the panel's Render tab does the same without waiting).
"""
from typing import Any

from mobilya.domain import render as model
from mobilya.i18n import tr
from mobilya.services import render as service
from ..registry import EXPORT, READ, command


def _project_name(session: Any) -> str:
    """The project's name (its renders' folder, the one the quote takes its picture from)."""
    return (session.project() or {}).get("label", "") or session.document or ""


def _look_name(material: str, chosen: dict[str, str], decors: dict) -> str:
    """The look a material gets: a look's key, or "material library" when its colour or photo is used."""
    key, _ = model.material_look(material, "board", chosen, decors)
    return "material library" if key.startswith("material:") else key


@command("render_options", "Render options",
         "What a render can be: the light presets (studio, daylight, evening), the cameras (as the 3D view, from the "
         "front, three-quarter left or right, two-point perspective, from above, or several views), the qualities, the "
         "looks a board can have, the look each material of the project gets (the user's choice in the render "
         "settings, else guessed from its name), and whether Blender was found.",
         access=READ, examples=({},))
def render_options(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    prefs = session.prefs
    chosen = dict(prefs.get("render_looks", {}) or {})
    blender = service.find_blender(str(prefs.get("render_blender", "") or ""))
    project = session.project() if session.document else None
    decors = service.decors_of(session.catalog, session.settings.data_dir)
    return {"lights": {k: tr(v) for k, v in model.LIGHT_WORDS.items()},
            "cameras": {k: tr(v) for k, v in model.CAMERA_WORDS.items()},
            "qualities": {k: tr(v) for k, v in model.QUALITY_WORDS.items()},
            "looks": {k: tr(model.LOOKS[k].name) for k in model.BOARD_LOOKS},
            "materials": {m: _look_name(m, chosen, decors) for m in service.materials(project)},
            "blender": blender, "blender_problem": service.check_blender(blender),
            "defaults": {name: prefs.get(f"render_{name}", service.PREFERENCES[f"render_{name}"])
                         for name in ("light", "camera", "quality", "device")}}


@command("render_image", "Render an image",
         "A photo-like image of what the 3D view shows (cabinets, worktops, canvases, bound parts, solid-wood pieces, "
         "the room's walls), rendered by Blender's Cycles in the background and saved as PNG in the output folder's "
         "Render folder. light: studio (a seamless backdrop), daylight (the room, sky and sun) or evening (warm "
         "lights, LED strips under the wall units). camera: view (as the 3D view), front, three_quarter, "
         "three_quarter_right, two_point (uprights stay vertical), top, or batch (front and both three-quarters). "
         "quality: draft, normal or high. looks: {material: look} for this render only (render_options lists both). "
         "Needs Blender 4.2 or newer (the user's own; its path in the render settings). Takes seconds to minutes.",
         access=EXPORT, needs_document=True,
         properties=lambda: {"light": {"type": "string", "enum": list(model.LIGHTS)},
                             "camera": {"type": "string", "enum": [*model.CAMERAS, "batch"]},
                             "quality": {"type": "string", "enum": list(model.QUALITIES)},
                             "device": {"type": "string", "enum": list(model.DEVICES)},
                             "looks": {"type": "object", "additionalProperties": {
                                 "type": "string", "enum": list(model.LOOKS)}}},
         examples=({"light": "studio", "camera": "three_quarter", "quality": "draft"},))
def render_image(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    options = service.options_of(session.prefs, **{k: args.get(k) for k in ("light", "camera", "quality", "device")})
    if dry_run:
        blender = service.find_blender(str(session.prefs.get("render_blender", "") or ""))
        return {"dry_run": True, "options": options.__dict__, "blender": blender,
                "blender_problem": service.check_blender(blender)}
    job = service.prepare(session.require_cad(), session.document, session.project(), options, session.prefs,
                          session.settings.output_dir, _project_name(session), args.get("looks"), session.catalog,
                          session.settings.data_dir)
    job = service.run(job)
    return {"images": [str(p) for p in job.outputs], "device": job.device, "options": options.__dict__}
