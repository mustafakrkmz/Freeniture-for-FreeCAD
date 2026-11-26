"""Every translatable English string of the add-on (used by the catalog completeness test).

Direct ``tr("...")`` literals are found in the source; strings kept in tables and translated
when shown (labels, help texts, part purposes, presets, commands) are listed by importing them.
"""
import ast
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1]


def _texts(node: ast.AST, constants: dict[str, str]) -> list[str]:
    """The English texts a ``tr`` argument can be: a literal, a module constant (``tr(LOCKED)``) and every
    alternative of ``tr(a or "…")`` and ``tr("…" if c else "…")`` (quality round, N5)."""
    if isinstance(node, ast.Constant):
        return [node.value] if isinstance(node.value, str) else []
    if isinstance(node, ast.Name):
        return [constants[node.id]] if node.id in constants else []
    if isinstance(node, ast.BoolOp):
        return [text for value in node.values for text in _texts(value, constants)]
    if isinstance(node, ast.IfExp):
        return _texts(node.body, constants) + _texts(node.orelse, constants)
    return []


def literal_keys() -> set[str]:
    keys: set[str] = set()
    # November 2026: Formniture (the door designer beside Freeniture) shares this catalogue.
    for path in [*PACKAGE.rglob("*.py"), *(PACKAGE.parent / "formniture").rglob("*.py")]:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        constants = {target.id: node.value.value for node in tree.body if isinstance(node, ast.Assign)
                     and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)
                     for target in node.targets if isinstance(target, ast.Name)}
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "tr" and node.args:
                keys.update(_texts(node.args[0], constants))
    return keys


def table_keys() -> set[str]:
    from mobilya.cad.cabinets import TRANSACTIONS
    from mobilya.domain import cabinet, drilling, presets
    from mobilya.ui import cabinet_form, drill_view, drilling_pdf
    keys = set(drilling.CONNECTOR_NAMES.values()) | set(drilling.PURPOSES.values()) | set(drilling.SIDE_WORD.values())
    keys |= set(drilling.HINGE_ARMS.values()) | set(drilling.GROOVE_NAMES.values())
    keys |= set(cabinet.FRAME_PART_WORDS.values())          # October 2026: the parts of a door of the map
    from mobilya.domain import sliding
    keys |= {system.name for system in sliding.SYSTEMS.values()}      # October 2026: sliding door track systems
    from mobilya.domain import suppliers
    keys |= {system.note for system in suppliers.shipped("sliding").values() if system.note}   # their notes
    from mobilya.domain import interior
    from mobilya.ui import gap_map
    keys |= set(interior.FITTING_NAMES.values()) | set(gap_map.FITTING_WORDS.values())      # interior fittings
    from mobilya.ui import operations_box
    keys |= {label for label, *_ in operations_box.FIELDS.values()}
    keys |= set(operations_box.SIZE_LABELS.values())
    from mobilya.ui import canvas_panel
    keys |= set(canvas_panel.SIDE_WORDS.values())                       # the furniture canvas
    keys |= {title for _, title in canvas_panel.GROUPS.values()} | set(canvas_panel.PANEL_WORDS.values())
    keys |= set(canvas_panel.SIZE_LABELS.values()) | {w for words in canvas_panel.SIZE_CHOICES.values() for w in words}
    keys |= set(canvas_panel.FURNITURE_SIDES.values())
    from mobilya.domain import render as render_model           # the render: looks, lights, cameras, qualities
    from mobilya.ui import render_panel
    keys |= {look.name for look in render_model.LOOKS.values()} | set(render_model.LIGHT_WORDS.values())
    keys |= set(render_model.CAMERA_WORDS.values()) | set(render_model.QUALITY_WORDS.values())
    keys |= set(render_panel.DEVICE_WORDS.values())
    from mobilya.ui import packing_tab                          # November 2026: the packing tab's limits
    keys |= {label for _, label, *_ in packing_tab.LIMITS}
    keys |= {label for _, label, *_ in packing_tab.CARTON_SIZES} | set(packing_tab.OPENING_TEXTS.values())
    keys |= set(packing_tab.METHOD_TEXTS.values()) | set(packing_tab.OPENING_TIPS.values())
    from mobilya.services import assembly                       # November 2026: the assembly guide
    keys |= set(assembly.STEP_TEXTS.values()) | set(assembly.TOOL_NAMES.values())
    from mobilya.domain import carton                           # November 2026: the box blanks (FEFCO)
    keys |= set(carton.STYLE_NAMES.values())
    from mobilya.services import cutlist                        # November 2026: the cut list's own columns
    keys |= {column.title for column in cutlist.COLUMNS} | {column.tip for column in cutlist.COLUMNS if column.tip}
    from mobilya.domain.canvas import importer as canvas_importer, junctions as canvas_junctions
    keys |= set(canvas_importer.NOT_CARRIED.values()) | set(canvas_importer.SKIPPED_GROUPS.values())
    keys |= set(canvas_junctions.SIDE_WORDS.values())
    from mobilya.ui import bound_click
    keys |= set(bound_click.STEP_NAMES)
    from mobilya.cad import canvas as cad_canvas
    keys |= set(cad_canvas.TRANSACTIONS)
    from mobilya.domain.canvas import fronts as canvas_fronts
    keys |= set(canvas_fronts.DOOR_WORDS.values()) | set(canvas_fronts.SIDE_WORDS.values())
    from mobilya.services import canvas_templates
    keys |= {name for name, _ in canvas_templates.SHIPPED.values()}
    keys |= set(cabinet.BASE_NAMES.values()) | set(cabinet.OVERLAY_NAMES.values()) | set(cabinet.HANDLE_NAMES.values())
    keys |= set(cabinet.FRAME_PART_NAMES.values()) | set(cabinet.GAP_DRAWER_PARTS.values())
    keys |= set(cabinet.SPACE_DRAWER_PARTS.values())                 # November 2026: drawers in split spaces
    keys |= set(cabinet.BACK_NAMES.values()) | set(cabinet.BACK_SIZE_NAMES.values()) | set(cabinet.CORNER_NAMES.values()) | set(cabinet.CUTOUT_NAMES.values())
    keys |= set(cabinet_form.CUTOUT_TEXTS.values()) | set(cabinet_form.RUN_WALLS.values())
    keys |= set(cabinet.CUTOUT_SHAPE_NAMES.values())          # November 2026: rectangle, round, ellipse
    keys |= set(cabinet_form.OVERLAY_TEXTS.values()) | set(cabinet_form.HANDLE_TEXTS.values())
    keys |= set(cabinet_form.CORNER_TEXTS.values()) | set(cabinet_form.BACK_TEXTS.values())
    keys |= set(cabinet_form.BACK_SPLIT_TEXTS.values()) | set(cabinet_form.BACK_SPLIT_AXIS_TEXTS.values())
    keys |= set(cabinet_form.TOP_MOUNT_TEXTS.values()) | set(cabinet_form.BOTTOM_MOUNT_TEXTS.values())
    keys |= set(cabinet_form.TOGGLES.values())
    keys |= set(cabinet_form.BOX_HEIGHT_TEXTS.values()) | set(cabinet_form.BOX_COLOUR_TEXTS.values())
    from mobilya.services import material_manager           # the material management's uses
    keys |= {text for *_, text in material_manager.USES} | {text for text in material_manager.DETAILS.values() if text}
    keys |= {text for _, text, *_ in material_manager.GROUPS} | {t for t in material_manager.GROUP_NOTES.values() if t}
    from mobilya.ui import material_picker                  # November 2026: the material picker's sections
    keys |= {text for text in material_picker.SECTIONS.values() if text}
    from mobilya.ui import choice_icons                     # November 2026: the words under the choice tiles
    keys |= set(choice_icons.SHORT.values())
    from mobilya.services import measure                    # November 2026: the tape measure's snaps
    keys |= set(measure.KINDS.values())
    from mobilya.services import sheet_sizes                # November 2026: the standard sheet sizes
    keys |= {size.note for size in sheet_sizes.STANDARD_SIZES} | {sheet_sizes.OWN_SIZE}
    from mobilya.ui import edge_band_dialog                 # the edge band page's quick buttons
    keys |= {text for text, _ in edge_band_dialog.QUICK}
    from mobilya.api.commands import cabinets as cabinet_commands
    keys |= set(cabinet_commands.RUN_TITLES)
    keys |= set(cabinet_form.BASE_HEIGHT_LABELS.values()) | {text for _, text in cabinet_form.DRAWER_SHELF_TEXTS}
    keys |= set(cabinet_form.BASE_KIND_TEXTS.values())        # November 2026: the base and the legs
    from mobilya.ui import sheet_view_dialog                  # November 2026: the sheets' view titles
    keys |= set(sheet_view_dialog.KIND_TEXTS.values())
    from mobilya.domain import legs
    keys |= {m.name for m in legs.MODELS.values()} | {m.note for m in legs.MODELS.values()} | {
        m.short for m in legs.MODELS.values()}
    keys |= set(legs.GROUPS.values()) | {f.name for f in legs.FINISHES.values()} | {"top", "bottom"}
    from mobilya.domain import handles               # November 2026: the handle models, shelf supports, accessories
    keys |= {m.name for m in handles.MODELS.values()} | {m.note for m in handles.MODELS.values()} | {
        m.short for m in handles.MODELS.values()} | set(handles.GROUPS.values())
    keys |= set(cabinet.SHELF_SUPPORT_NAMES.values()) | set(cabinet_form.SHELF_SUPPORT_TEXTS.values())
    keys |= set(cabinet.ANGLE_TYPE_NAMES.values()) | set(cabinet.BODY_NAMES.values())
    keys |= set(cabinet.CABINEO_NAMES.values()) | set(cabinet.CABINEO_COLOURS.values())
    from mobilya.domain.hardware import CABINEO_EXTRAS
    keys |= {words for _, words in CABINEO_EXTRAS.values()}
    from mobilya.domain import hatches               # November 2026: section hatches
    keys |= set(hatches.NAMES.values())
    keys |= set(cabinet_form.SHELF_SUPPORT_NOTES.values()) | set(cabinet_form.HANDLE_SHORT.values())
    keys |= {text for _, text in cabinet_form.DRAWER_HANDLE_TEXTS}
    keys |= {p.name for p in presets.PRESETS} | {p.description for p in presets.PRESETS}
    keys |= {group for group, _ in presets.GROUPS}            # the template list's headings (October 2026)
    from mobilya.ui.solid_panel import FAMILIES
    keys |= {text for _, text in FAMILIES}
    keys |= {label for label, *_ in cabinet_form.NUMBERS.values()} | {unit for *_, unit in cabinet_form.NUMBERS.values()}
    keys |= set(cabinet_form.POSITIONS.values()) | set(cabinet_form.MATERIALS.values())
    keys |= set(cabinet_form.HELP.values()) | {cabinet_form.DEFAULT_HELP}
    keys |= set(TRANSACTIONS) | set(drill_view.CATEGORY_NAMES.values()) | {name for name, _ in drilling_pdf.COLUMNS}
    from mobilya.ui.solid_keys import solid_keys
    keys |= solid_keys()   # stage D
    from mobilya.ui import machine_dialog
    keys |= set(machine_dialog.TOOL_COLUMNS[1:])   # stage E3
    keys |= set(machine_dialog.HORIZONTAL_COLUMNS[1:])   # stage E++
    from mobilya.services import drilling_export
    keys |= set(drilling_export.README_TEXTS)      # the CNC folder's README.txt
    from mobilya.services.labour import WORK_TEMPLATES
    keys |= set(WORK_TEMPLATES)   # stage E4
    from mobilya.ui.kitchen_keys import kitchen_keys
    keys |= kitchen_keys()   # stage K
    from mobilya.api.texts import api_keys
    keys |= api_keys()   # the command layer (mobilya.api)
    from mobilya.services.hardware_library import catalogue_keys
    keys |= catalogue_keys()   # stage F: hardware and material libraries, units
    from mobilya.ui.bound_keys import bound_keys
    keys |= bound_keys()   # stage BP1: bound parts
    from mobilya.cad.exploded import TRANSACTIONS as EXPLODED_TRANSACTIONS
    keys |= set(EXPLODED_TRANSACTIONS)
    from mobilya.services.exploded import STEPS
    from mobilya.ui.exploded_tab import MODE_TEXTS, VALUE_LABELS
    from mobilya.ui.exploded_pdf import HOLE_NAMES
    keys |= set(HOLE_NAMES.values())
    keys |= {text for *_, text in STEPS} | {text for _, text in MODE_TEXTS}      # the exploded view
    keys |= {text for texts in VALUE_LABELS.values() for text in texts if text not in ("X", "Y", "Z")}
    from mobilya.ui.reference_volume import ACTIONS as VOLUME_ACTIONS, MODE_TEXTS as VOLUME_MODES
    keys |= {text for _, *texts in VOLUME_ACTIONS for text in texts} | {text for _, text in VOLUME_MODES}
    from mobilya.domain import production_rules as rules_model
    from mobilya.ui import production_rules_dialog as rules_dialog
    for table in (rules_model.KIND_NAMES, rules_model.TARGET_NAMES, rules_model.FIELD_NAMES, rules_model.ACTION_NAMES,
                  rules_model.JOINT_NAMES, rules_dialog.CHOICE_TEXTS):
        keys |= set(table.values())                  # production rules
    keys |= {text for _, text in rules_dialog.OPERATOR_TEXTS + rules_dialog.SCOPES}
    keys |= {r.name for r in rules_model.DEFAULT_RULES} | {s.name for s in rules_model.DEFAULT_SETS}
    from mobilya.services.production_rules import TITLE as RULES_TITLE
    keys.add(RULES_TITLE)
    from mobilya.ui.bound_click import GAP_FILLS
    keys |= {text for _, *texts in GAP_FILLS for text in texts}      # what goes into a clicked gap
    from mobilya.ui.own_template_keys import own_template_keys
    keys |= own_template_keys()   # stage BP5: own templates, boxes of faces
    from mobilya.services.lessons import texts as lesson_texts
    keys |= lesson_texts()        # stage G: the lessons
    from mobilya.ui.tips import tip_keys
    from mobilya.ui.access import SIGN_NAMES
    keys |= tip_keys() | set(SIGN_NAMES.values())    # stage G: illustrated tips, names of sign-only buttons
    try:
        from mobilya.ui import commands
        keys |= {c.text for c in commands.COMMANDS} | {c.tip for c in commands.COMMANDS}
        keys |= {word for path, _ in commands.MENUS for word in path} | {title for title, _ in commands.TOOLBARS}
    except ImportError:  # pragma: no cover - FreeCAD-only module chain
        pass
    from formniture.ui import commands as formniture_commands      # November 2026: the door designer
    keys |= formniture_commands.table_texts()
    return keys


def all_keys() -> set[str]:
    # Context-only keys translate to themselves in English and need no entry if identical.
    return {k for k in literal_keys() | table_keys() if k.strip()}
