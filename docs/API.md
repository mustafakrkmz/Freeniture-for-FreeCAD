# Freeniture command API

**English** · [Türkçe](#türkçe)

Everything the panel can do to a project is also a **command**: a name from a fixed catalogue and its
arguments as JSON. Commands are checked by the same rules as the panel (a cabinet that cannot be built is
refused with the same message), can be **previewed** without changing anything, and each change is
**one FreeCAD Undo step**. Scripts, batch jobs and — later — an assistant or an MCP server all use this
one layer; nothing ever runs free Python code that came from outside.

Describing a piece of furniture in words and letting a program build it (plan stage 8) is **not** part of
Freeniture today. This layer is the ground it would stand on: an assistant would only ever choose commands
from the catalogue and fill in their arguments, and the user would see the preview first.

## The ideas in short

| | |
|---|---|
| **Command** | `cabinet_create`, `export_cutlist_csv`… — 93 of them, listed below and in `commands.json`. |
| **Arguments** | A JSON object. Its JSON Schema (types, choices, ranges, units, defaults) is generated from the domain classes (`Cabinet`, `SolidFurniture`, `Wall`, `Opening`). |
| **Units** | Lengths in **mm**, angles in **degrees** (`x-unit` in the schema). |
| **Access** | `read` never changes the model or writes a file; `model` changes the FreeCAD document; `export` writes files. |
| **Dry run** | `"dry_run": true` (or `dry_run=True`) checks everything and returns what would happen — parts with their production IDs, sizes, warnings, kitchen checks, the position, the target file — without touching the document or the disk. |
| **Undo** | Each `model` command with `undo_steps: 1` is exactly one transaction, named in the interface language ("Dolabı boyutlandır"), so Edit ▸ Undo reverts it whole (a wider cabinet and the neighbours it pushes are one step). `project_new`, `project_open`, `project_set_code`, `view_fronts` and `view_xray` add no Undo step. |
| **Files** | An existing file is never overwritten. With `"overwrite": true` the old file (or CNC folder) is first renamed to `<name>.bak` (`<name> (2).bak`…), exactly as the panel does after asking, and put back if writing fails. A relative path goes to the Freeniture output folder. |
| **Results** | Always plain JSON. `Session.run` answers `{"ok": true, "result": …}` or `{"ok": false, "code": …, "error": "<translated message>"}`; `Session.execute` raises `ApiError` instead. |

Error codes: `invalid_arguments` (the schema), `refused` (the domain's rules), `not_found`, `exists` (the
target file), `empty` (nothing to export), `no_document`, `no_freecad`, `no_qt`, `permission` (stdio
adapter), `unknown_command`, `failed`.

## Where to use it

### In FreeCAD's Python console

```python
from mobilya import api
s = api.Session.freecad()          # FreeCAD's active document; Session.freecad(None) for none
s.execute("templates_list", {"kind": "cabinet"})
s.execute("cabinet_create", {"preset": "kitchen_base", "spec": {"width": 450}}, dry_run=True)
s.execute("cabinet_create", {"preset": "kitchen_base", "spec": {"width": 450}})
s.execute("cabinet_update", {"name": "Cabinet", "spec": {"door_count": 2}})
s.execute("export_cutlist_csv", {"path": "cut_list.csv", "profile": "optimizer"})
```

The panel follows FreeCAD's document observer, so it shows what a script changed.

### Batch production (FreeCAD's console or FreeCADCmd, no window)

A batch file is a list of steps; `repeat` runs a step several times. Example `order42.json` — "build these
cabinets and export the cut list":

```json
{"format": "mobilya-batch", "steps": [
  {"command": "project_new", "args": {"label": "Order 42", "code": "S42"}},
  {"command": "cabinet_create", "args": {"preset": "kitchen_base", "spec": {"width": 450}}, "repeat": 3},
  {"command": "cabinet_create", "args": {"preset": "kitchen_drawer_base"}},
  {"command": "cabinet_create", "args": {"preset": "kitchen_wall"}, "repeat": 4},
  {"command": "checks_run"},
  {"command": "export_cutlist_csv", "args": {"path": "order42_cut_list.csv"}},
  {"command": "export_labels_pdf", "args": {"path": "order42_labels.pdf"}},
  {"command": "export_cnc", "args": {"folder": "order42_cnc", "formats": ["dxf", "sheet"]}},
  {"command": "project_save", "args": {"path": "order42.FCStd"}}
]}
```

```text
FreeCAD console:  from mobilya.api.runner import run_file; run_file(r"C:\jobs\order42.json")
FreeCADCmd:       freecadcmd tools/mobilya_headless.py --pass C:\jobs\order42.json -- --out report.json
Check only:       freecadcmd tools/mobilya_headless.py --pass C:\jobs\order42.json -- --dry-run
```

FreeCAD 1.0 passes only the one value after `--pass` through to the script; the options after it go after `--`.
The batch stops at the first refused step (`"stop_on_error": false` goes on); the report lists every step
with its result. In FreeCADCmd the PDFs are painted offscreen with FreeCAD's own Qt. For an AI agent turning an
order into these files there is a short recipe in Turkish: [AJAN_TARIFI.md](AJAN_TARIFI.md).

**Check only** (`--dry-run`, `run_file(..., dry_run=True)`) runs the steps on a hidden, throw-away copy of the
project: `project_new` starts an empty copy, `project_open` a copy of the file, so the steps build on each other
("3 × kitchen_base" gives three cabinets side by side) and the report shows what the real run would do. The model
steps are really run on the copy, the exports and the save are previews (no file is written); the copies are closed
at the end and your open projects and files stay exactly as they were. Every result says `"dry_run": true`.

### Without FreeCAD (plain Python)

```text
python -m mobilya.api --catalogue commands.json     # the catalogue for a tool-calling client
python -m mobilya.api --batch jobs.json --dry-run   # previews only
```

Templates, previews and the catalogue work; model changes answer `no_freecad`. A check-only batch reports the
document steps (`"would": "create a new project"`) and previews each model step on its own; a step that needs
the project in FreeCAD (checks, exports, save) is reported as `"skipped": true` and counted in `not_checked` —
run the check with FreeCADCmd to check those too.

### The local adapter (reference for an MCP server or an assistant) — off by default

`mobilya/api/stdio.py` answers one JSON object per line on stdin/stdout. Nothing starts it on its own,
it opens **no network port** and it has **no AI or network dependency**. Permissions are fixed when it
is started:

| Started with | read commands | dry runs | model changes | exports, save |
|---|---|---|---|---|
| (nothing) | yes | yes | refused | refused |
| `--allow-model` | yes | yes | yes | refused |
| `--allow-export` | yes | yes | refused | yes (never overwriting without `overwrite`, `.bak` kept) |

```text
freecadcmd tools/mobilya_headless.py --pass --stdio -- --allow-model --allow-export
→ {"id": 1, "command": "hello"}
← {"id": 1, "ok": true, "result": {"protocol": "mobilya-jsonl/1", "permissions": {...}, ...}}
→ {"id": 2, "command": "cabinet_create", "args": {"preset": "bookcase"}, "dry_run": true}
← {"id": 2, "ok": true, "dry_run": true, "result": {"parts": [...], "warnings": [...], "placement": {...}}}
→ {"id": 3, "command": "catalogue", "language": "tr"}
```

An MCP server would map each catalogue entry to a tool (`name`, `description`, `input_schema`), keep the
same permission switches and show the dry-run result to the user before the real call.

## The catalogue (`commands.json`)

`api.catalogue()` / `python -m mobilya.api --catalogue commands.json` writes:

```json
{"format": "mobilya-commands", "version": "1.0", "languages": ["en", "tr"],
 "notes": {"units": "...", "access": {"read": "...", "model": "...", "export": "..."}},
 "commands": [{"name": "cabinet_create", "summary": "Create a cabinet", "description": "...",
               "access": "model", "undo_steps": 1, "needs_document": false, "dry_run": true,
               "input_schema": {"type": "object", "properties": {"preset": {...}, "spec": {...}, ...}},
               "examples": [...],
               "translations": {"tr": {"summary": "Dolap oluştur", "description": "...",
                                       "arguments": {"preset": "...", ...}}}}]}
```

`input_schema` is JSON Schema 2020-12 (checked with `jsonschema` in the tests) and uses only keywords the
add-on's own validator knows, so FreeCAD needs no extra package.

## Commands

**Bold** arguments are required. Every `model` and `export` command also takes `dry_run`.

| Command | Access | Undo steps | What it does — arguments |
|---|---|---|---|
| `templates_list` | read | – | Cabinet, solid-wood, kitchen, room-shape templates and the appliance catalogue with all values — kind |
| `commands_list` | read | – | The commands with access level and preview support |
| `project_list` | read | – | Documents open in FreeCAD |
| `project_select` | read | – | Work on another open document — **document** |
| `project_describe` | read | – | Units, every cabinet/piece with parameters, position, production ID and parts (roles, sizes, materials), worktops, room, stale parts, errors — parts, checks |
| `checks_run` | read | – | Design warnings, drilling problems, worktop joints, kitchen rules with fixes, solid-wood checks, stale parts — spec (check one specification instead) |
| `project_new` | model | 0 | New document — label, code |
| `project_open` | model | 0 | Open an .FCStd (older files get their numbers frozen, as in the panel) — **path** |
| `project_set_code` | model | 0 | Project code of the part IDs — **code** |
| `project_save` | export | – | Save in place, or to a new path — path, overwrite |
| `cabinet_create` | model | 1 | From a template and/or parameters; automatic position in the run or against a wall — preset, spec, label, placement, elevation, wall, offset, other_wall |
| `cabinet_update` | model | 1 | Only the values given change; a wider cabinet moves its neighbours in the same step — **name**, spec, label, placement, keep_run |
| `cabinet_move` | model | 1 | Move or turn without changing — **name**, **placement** |
| `cabinet_duplicate` | model | 1 | A copy at the next free place — **name**, label |
| `cabinet_delete` | model | 1 | Delete (its number is never given again) — **name** |
| `units_change` | model | 1 | Several cabinets in one step — **units**, title |
| `solid_create` | model | 1 | Table, coffee table, bench, chair (also with arms), trestle table — preset, spec, label, placement |
| `solid_update` | model | 1 | — **name**, spec, label, placement |
| `solid_delete` | model | 1 | — **name** |
| `room_create` | model | 1 | Walls from a shape or a whole room, openings — shape, wall_lengths, wall_thickness, wall_height, galley_width, room, add_openings, slopes, label |
| `room_update` | model | 1 | Walls/openings; cabinets against the walls move with them — the same plus remove_openings, move_units, moves. Stage BP4: `slopes` (`[{wall, knee, angle}]` or `{wall, knee, height, run}`: sloped ceilings rising from a wall's inner face into the room; `[]` removes them) replaces the room's sloped ceilings; the walls are cut by them and the bound parts under them follow in the same step |
| `room_delete` | model | 1 | Walls and openings; the cabinets stay |
| `kitchen_create` | model | 1 | A whole kitchen template (or given units) in one step, by default in a new project — template, label, new_project, room, units |
| `kitchen_fit` | model | 1 | Close the gaps at the walls (the Room tab's "fix all") — codes |
| `appliance_add` | model | 1 | The slot or appliance cabinet an appliance needs, or a hob/sink in a host's worktop — **appliance**, variant, host, wall, offset, label |
| `part_adjustable` | read | – | Stage O1: the parts that can take an exception (kind shelf/door/front/board; on a solid-wood piece leg/rail/stretcher/slat/plank/part, stage D+); with a role its settings — kind, unit, range, steps (the 32 mm pin row), current and rule value, state — **name** (a cabinet or a piece), role |
| `part_exceptions` | read | – | Every part exception with its state (applied, orphan, blocked), reason and text — **name**, orphans_only |
| `part_change` | model | 1 | Set exceptions of single parts, several together or none (value null = back to the rule); refused with the reason when impossible; no step when nothing changes — **name**, **changes** [{role, key, value}], title |
| `part_reset` | model | 1 | A part back to the rule (one key or all; an orphan is removed); no step when it has none — **name**, **role**, key |
| `part_describe` | read | – | Stage O2: what "This part" shows for one or several clicked parts (a drilled cut, a frame part or `door_1::handle` stand for their part): kind, title, the common settings with current and rule value (various when they differ), up/down step, range, exceptions — **name**, role, roles, focus |
| `part_step` | model | 1 | The up/down buttons: every selected shelf one 32 mm pin row (`height`) or handle 10 mm (`handle_offset`), up or down, count times; checked like part_change — **name**, role/roles, **key**, **direction** (+1/−1), count |
| `part_shape_sketch` | model | – | A board's shape drawn in FreeCAD's Sketcher: a sketch of its outline as it is now on its face, the rectangle it is cut from as construction lines, opened in the Sketcher; outside the cabinet (a rebuild never touches it) — **name**, **role**, edit |
| `part_shape_take` | model | 1 | The board's sketch read back as its `shape` exception (its largest closed outline: lines, arcs, other curves in 0.05 mm steps), checked like part_change (inside the board, not crossing itself, no hole cut away); the sketch is removed — **name**, **role** |
| `part_native_edits` | read | – | Parts edited in FreeCAD itself (moved, resized, another PanelMaterial, a handle moved or deleted) with checked proposals to keep them as part exceptions, or the reason they cannot be kept — **name** |
| `cabinet_rebuild` | model | 1 | The cabinet built again by its rules and part exceptions: native edits of its parts go back — **name** |
| `cabinet_explode` | model | 1 | The exploded view settings of a cabinet: how far it is pulled apart (factor 0–3) and parts moved their own way (X/Y/Z or angle/elevation/distance); parts and outputs stay as they are — **name**, **settings** |
| `drawing_sheets` | model | – | The project's technical drawing sheets: papers (A4–A0, landscape or portrait) with their title block and the views placed on them (a cabinet's front, side or top view, sections taken from those, details taken from any view or section), each where it stands and at its scale; kept in the project file — **sheets** |
| `assembly_note` | model | – | The user's own note on one page of a cabinet's assembly guide (cover, parts or a step by its mark: 1, 2, D1 …); printed on that page of the PDF, kept in the project file; an empty text takes it away — **name**, **page**, **text** |
| `export_techdraw` | model | 1 | Native TechDraw page of a cabinet, a piece or the project — **drawing**, name |
| `hardware_list` | read | – | Stage F: the hinge and runner systems of the hardware library (shipped Blum, Hettich, Grass, Samet and the workshop's own) with article numbers and the catalogues (edition) they come from — kind, brand |
| `hardware_describe` | read | – | One system with every value as the library file stores it — **key**, kind |
| `hardware_choose` | model | 1 | Drill one cabinet or every cabinet of the project for a hinge and/or runner system ("" = Freeniture's generic hardware); nothing else changes, what does not fit is refused for all; no step when nothing changes — name, all, hinge, runner |
| `material_libraries` | read | – | Board libraries per country (sheet sizes and thicknesses, never prices), which ones the user chose; with code its sheets — code |
| `model_undo` / `model_redo` | model | – | FreeCAD's Undo/Redo of the last Freeniture step (refused for other steps) |
| `view_fronts` | model | 0 | Show/hide doors and drawer fronts in 3D — **visible** |
| `view_xray` | model | 0 | X-Ray on/off in the 3D view (smart: only the parts in front of the selection) — **on**, smart |
| `export_cutlist_csv` | export | – | Cut list (generic, optimizer, excel) — **path**, overwrite, names, profile, grouped |
| `export_banding_csv` | export | – | Edge-banding list — **path**, overwrite, names |
| `export_hole_csv` | export | – | Hole list — **path**, overwrite, names |
| `export_stock_csv` | export | – | Solid-wood stock list — **path**, overwrite |
| `export_appliance_csv` | export | – | Appliance list — **path**, overwrite |
| `export_report_pdf` | export | – | Production report — **path**, overwrite, fronts |
| `export_drawing_pdf` | export | – | Cabinet drawings — **path**, overwrite, names, inside_view |
| `export_drilling_pdf` | export | – | Drilling plan — **path**, overwrite, names |
| `export_exploded_pdf` | export | – | Exploded view, one page per cabinet with its stored `cabinet_explode` settings (as the panel's tab saves it) — **path**, overwrite, names, holes |
| `export_sheets_pdf` | export | – | Every drawing sheet, a page each at its paper size and true scale, cut boards hatched by material — **path**, overwrite, sheets |
| `export_solid_drawing_pdf` | export | – | Solid-wood drawings — **path**, overwrite, names |
| `solid_board_plan` | read | – | Stage D+: the cutting plan for rough boards as data (boards, sections, strips, parts in mm, the saw cuts, yield) — boards, board_length, board_width, end_margin, edge_margin, kerf, names |
| `export_board_plan_pdf` | export | – | Stage D+: the cutting sheet for the boards — **path**, overwrite, and the same as `solid_board_plan` |
| `export_room_pdf` | export | – | Room plan and wall elevations — **path**, overwrite |
| `export_installation_pdf` | export | – | Installation drawing for the fitter: installation sheet, numbered plan, every wall with running dimensions from the corner, heights, hanging rail and service points; refused (`empty`) without a room — **path**, overwrite |
| `export_labels_pdf` | export | – | Part labels in the panel's label design — **path**, overwrite, scope, name, material, layout, start, company |
| `export_quote_pdf` | export | – | Numbered quote, kept in the quote history — **path**, overwrite, **customer**, notes, breakdown |
| `export_cnc` | export | – | New CNC folder (DXF, G-code, SVG, sheet, edge, horizontal and second-side programs, experimental woodWOP MPR files, README) — **folder**, overwrite, formats, names, machine |
| `export_json` | export | – | Open project data (project.schema.json) — **path**, overwrite |
| `export_step` | export | – | STEP of what is shown — **path**, overwrite |
| `hardware_import` | export | – | Add a library file's systems to the user's catalogue; existing keys with other values are left unless replace; the dry run only reports — **path**, replace |
| `hardware_export` | export | – | The user's own systems (or keys) as a library file — **path**, keys, name, overwrite |
| `bound_create` | model | 1 | Stage BP1: a bound part — a board sized and placed by the faces around it. **spec**: `layout` (mode face / spread / step / step_centred / distances, `start` and `end` faces with gaps, align above / centre / below, count, step, distances), `a` and `b` (first face, then a second face or a fixed size out of / into the first face), thickness, panel (a key from `panel_model_list` or a model), bands, grain, reference; a face is `{object, role, side}` (side ±x/±y/±z in the object's own frame) or `{point, normal}`. Refused with the reason (no room, faces that leave the board open, copies overlapping or not fitting, a circle of bound parts); the dry run gives the board, the copies with IDs, the faces and warnings — **spec**, label. Stage BP4: a face may stand at an angle (a sloped ceiling `slope_<wall>` of the room, an angled wall, a board turned to the host): the board is then a trapezoid, a triangle or another convex outline; `corners` (`{a2: "square" \| "bisector", …}`, default cut along the face) and the sense `point` (up to where the other direction's faces meet) shape its ends; the dry run's `board` adds `shape`, `outline`, `edge_lengths`, `bevels` and `angles` |
| `bound_update` | model | 1 | Only the values given change (`layout`, `a`, `b` as a whole); a new panel model brings its thickness unless one is given; a thickness the panel model is not takes the library's model of the same material in that thickness, or is refused when the material does not come in it (also in `bound_create`); no step when nothing changes — **name**, spec, label |
| `bound_delete` | model | 1 | The bound parts standing on it keep their size as orphans (the dry run names them) — **name** |
| `bound_rebuild` | model | 1 | Solve every bound part again from the model (after native edits its expressions could not follow) |
| `bound_describe` | read | – | Every bound part (or one): unit ID, state (bound / orphan with the reason / cannot be built), the faces it is bound to, the board, the copies with sizes and IDs — name |
| `bound_faces` | read | – | Every face a bound part can use, object ▸ part ▸ side with its reference — object |
| `bound_nearest` | read | – | The nearest face in each of the six directions around a point — **point**, frame |
| `bound_space` | read | – | Stage BP2, what a click on the bound part page does: the face under a point (the clicked object and part decide where faces meet), what closes the space in front of it in the six directions of that object's frame (a face looking in, or the plane of an edge: an open front, a niche's wall; doors looked through), and a bound part for it ready for `bound_create` (shelf / partition / divider, spread or on the clicked face) with its board, or the problem — **point**, object, role, kind, placing, count, align, gap, thickness, panel |
| `panel_model_list` | read | – | The panel models (the catalogue's boards and the workshop's own) and the default |
| `panel_model_save` | export | – | Add the workshop's own panel model (replaced only with replace) — **model**, replace, default |
| `panel_model_delete` | export | – | Remove one of the workshop's own panel models — **key** |
| `panel_model_import` | export | – | A panel model file's models added; conflicts left unless replace; the dry run only reports — **path**, replace |
| `panel_model_export` | export | – | The workshop's own models (or keys) as a file — **path**, keys, overwrite |
| `bound_joints_set` | model | 1 | Stage BP3: the joints of a bound part's faces — **name**, set (a key from `joint_set_list` or a set; the part keeps a copy; null: none), all (one rule for every face where it fits; null takes it away), faces (`{a1: rule, …}`, null takes a face's rule away), replace (the face rules as given), dowel_size / minifix_size (the cabinets' sizes: `8x30` … `10x40`, `15`, `15_24`, `12`; kept only when not `8x30` / `15`). A rule is a kind — `none`, `minifix`, `dowel`, `confirmat`, `shelf_pins`, `groove`, `glue`, `wall_cleat`, `wall_bracket` — or `{kind, end, spacing, line, steps, play}`. Holes go into both boards by the cabinets' rules; a joint that would meet a hole (after moving 16/32/24/8 mm along the joint), a face rule that does not fit, or a joint another bound part would lose is refused with the reason; the dry run returns what every face would get, the hardware and the notes |
| `bound_joints_reset` | model | 1 | Back to the part's rule set (to: set), the workshop's default set (default) or no joints (none); no step when nothing changes — **name**, to |
| `bound_joints` | read | – | Every bound part (or one): its rules, what every face of every copy got (rule and its source face/all/set, the part it meets, made / none / free / unused / refused with the reason, holes), the hardware, the problems — name |
| `joint_set_list` | read | – | The rule sets (shipped and the workshop's own), the default (preference `bound_joint_set`) and the kinds |
| `joint_set_save` | export | – | Add the workshop's own rule set (replaced only with replace) — **set** (key, name, shelf, partition, back, shelf_wall, wall), replace, default |
| `joint_set_delete` | export | – | Remove one of the workshop's own rule sets — **key** |
| `joint_set_import` | export | – | A rule file's sets added (`mobilya-joint-sets`); conflicts left unless replace; the dry run only reports — **path**, replace |
| `joint_set_export` | export | – | The workshop's own sets (or keys) as a rule file — **path**, keys, overwrite |
| `own_template_save` | export | – | Stage BP5: keep a design as the workshop's own template — **name**, key, category, description, objects (cabinets, bound parts or a box of faces; a cabinet brings every bound part standing in it, a bound part every part it stands on; default: the whole project), outside (`refuse` or `box`: faces of anything outside turned into a box of faces), parameters (`[{key, label, min, max}]`: width, height, depth always, the named ones from the dry run's `candidates` — `p<k>_count`, `p<k>_step`, `p<k>_start_gap`), replace. The template is made again at its own sizes and every board (place, size, bands, grain) and joint (rule, outcome, holes) compared first; a face outside or a difference is refused with the reason. The dry run returns the template, the candidates and the notes |
| `own_template_create` | model | 1 | Make an own template again, all in one step — **key** (or the whole `template`), values (`{width, height, depth, p2_count…}`; a value not given takes its default), label, placement, elevation, wall, offset, other_wall (a cabinet template goes where a cabinet would: the next free place of its run or against a wall; a box of faces beside the project). Everything is solved and jointed against the project first: a value out of its range or a part that cannot be made is refused before anything is built; the dry run returns the cabinets, every part's board and copies with their IDs, the joints |
| `own_template_list` | read | – | The workshop's own templates: key, name, category, description, host (cabinet or box), size, bound parts, parameters with their ranges, preview, where it was saved from |
| `own_template_describe` | read | – | One template in full (cabinets, box, bound parts with their slot faces `C1/left/+x`, `P1/bound_1_01/-x`, `BOX/inside/-z`, parameters, picture) and what it makes with the values given — **key**, values |
| `own_template_rename` | export | – | Another name, category or description (what is not given stays; a name in use is refused) — **key**, name, category, description |
| `own_template_duplicate` | export | – | A copy under a new key and name — **key**, name |
| `own_template_delete` | export | – | Remove a template from the library (the previous file stays as `.bak`; what was made from it stays) — **key** |
| `own_template_import` | export | – | A template file's templates added (each checked to build); one with a known key and other content is left unless replace, or kept beside it with copies; the dry run only reports — **path**, replace, copies |
| `own_template_export` | export | – | The templates (or keys) as a file to share (`mobilya-own-templates`) — **path**, keys, overwrite |
| `face_box_create` | model | 1 | A box of faces: six faces looking into a box (front = its −y face) for a design without a cabinet; bound parts are bound to its faces (`{object: "FaceBox", role: "inside", side}`); no board — **size** ({width, height, depth}), placement, label |
| `face_box_update` | model | 1 | A new size, position or name; the bound parts in it follow in the same step; no step when nothing changes — **name**, size, placement, label |
| `face_box_delete` | model | 1 | The bound parts in it keep their size as orphans (the dry run names them) — **name** |

`bound_create` and `bound_update` take the joints in the specification too (`spec.joints`: `set` — a key or a set —,
`all`, `faces`), refuse what `bound_joints_set` refuses, and their dry runs return `joints` (what every face would get).
`bound_describe` gives every part's `joints` summary; `checks_run` lists the joints that could not be made
(`bound_joint`); `project_describe`, the cut list (hole counts), the hardware list, the drilling plan, the hole list,
the CNC folder and the JSON data carry the holes of the joints in both boards.

Stage BP4 (faces at an angle): `bound_describe`'s `summary` names the shape ("yamuk 1600/1000 × 600 × 18 mm"); the
cut list keeps the rectangle with the note "kesim: yamuk" and measures the edge bands along the true edges; the CNC
folder cuts the true outline (the sheet programs cut the rectangle and say so); the JSON data carries each shaped
board's `shape`, `outline`, `edge_lengths` and `bevels`, and the room's `slopes`.

The exports work the data out exactly as the panel: the user's prices, labour rates, machine profile,
label design, quote prefix and CSV/CNC choices come from the same local files.

## What the panel does with it

`MobilyaApp._dispatch` → `ui/tasks.run_task` → **`api/panel.py`** for: add, apply (also with the
neighbours that move), duplicate and delete a cabinet; several units at once (fit to wall, resize with
neighbours); create, change and delete a solid-wood piece; create, change and delete the room; a whole
kitchen; a part back to the rule from the list of part exceptions (`part_change`); the bound parts of stage
BP1 (`bound_create`, `bound_update`, `bound_delete`, `bound_rebuild`; since BP3 the joints are part of the
specification `bound_update` sends); since BP5 an own template made again (`own_template_create`, the template
sent whole) and a box of faces added (`face_box_create`). The panel has already
decided everything, so these calls read nothing from the model in between
(`Session.light`): the panel is as fast as before and every message is the same.

Still direct (documented, low value or no model change): new/open/select/refresh/save of the project,
the fronts toggle, the project code, TechDraw pages, the JSON import, and the panel's own exports (they
paint from the form, which may hold a cabinet that is not in the model yet). Their command versions call
the same functions.

Stage G: the lessons read the lesson's own project only through read commands — `project_describe` (cabinets
with their parameters and part exceptions, solid-wood pieces, the room) and `checks_run` (the kitchen findings) —
so a step counts as done only when the model really is so. No new command was needed.

Stage BP2: a click in the 3D view on the bound part page only reads (the face, the space, a proposal — the same
`domain/bound/pick.py` that `bound_space` runs); the board is made by the panel's `bound_create` and every change of
a clicked part is a `bound_update`, one Undo step each. The 3D marks are view nodes, not model changes.

## Adding a command

1. Write a handler in a module of `mobilya/api/commands/` (a new file is added to
   `commands/__init__.py`) and register it — that is the whole registration (`commands/parts.py`, the
   per-part exceptions of stage O1, is a complete example):

   ```python
   @command("part_change", "Change parts of a cabinet", "Sets exceptions of single parts … One Undo step.",
            access=MODEL, undo_steps=1, needs_document=True, required=("name", "role"),
            properties=lambda: {"name": name_schema(), "role": {"type": "string", "description": tr("Part role")},
                                "override": {...}},
            check=_check)            # build the domain objects; raise ValueError with the domain's message
   def part_change(session, args, dry_run):
       if dry_run:
           return preview.cabinet_preview(...)          # what would be built
       session.cad.<the same function the panel calls>(session.document, ...)   # one transaction
       return {"document": session.document, ...}
   ```

2. Texts: summary, description and every argument description are English source strings; add their
   Turkish to `mobilya/translations/tr.json` (`tests/test_i18n.py` finds them through
   `mobilya/api/texts.py`). Schema helpers (`describe`, `placement_schema`…) are picked up automatically.
3. Tests: add the command to `examples()` in `tests/test_api.py` (a command without an example fails
   `test_every_command_has_an_example_and_texts_in_both_languages`), and to the Undo sequence in
   `tests/test_api_integration.py` when it changes the model.
4. `python -m mobilya.api --catalogue commands.json` regenerates the catalogue.

---

## Türkçe

Panelin bir projeye yapabildiği her şey aynı zamanda bir **komuttur**: sabit bir katalogdan bir ad ve
JSON olarak bağımsız değişkenleri. Komutlar panelle aynı kurallarla denetlenir (yapılamayacak bir dolap
aynı mesajla reddedilir), hiçbir şey değiştirmeden **önizlenebilir** ve her değişiklik **tek bir FreeCAD
Geri Al adımıdır**. Betikler, toplu işler ve ileride bir asistan ya da MCP sunucusu hep bu tek katmanı
kullanır; dışarıdan gelen serbest Python kodu hiçbir zaman çalıştırılmaz.

Mobilyayı sözle tarif edip programa kurdurmak (plan 8. aşama) bugün Freeniture'ın parçası **değildir**. Bu
katman onun üzerinde duracağı zemindir: bir asistan yalnız katalogdaki komutları seçip bağımsız
değişkenlerini doldurabilir, kullanıcı da önce önizlemeyi görür.

- **Erişim**: `read` modeli hiç değiştirmez, dosya yazmaz; `model` FreeCAD belgesini değiştirir;
  `export` dosya yazar.
- **Önizleme (dry run)**: `"dry_run": true` her şeyi denetler ve ne olacağını döndürür (üretim
  kimlikleriyle parçalar, ölçüler, uyarılar, mutfak denetimleri, konum, hedef dosya); belgeye ve diske
  dokunmaz.
- **Geri Al**: her model komutu tek işlemdir, arayüz dilinde adlandırılır ("Dolabı boyutlandır");
  Düzen ▸ Geri Al onu bütünüyle geri alır (genişleyen dolap ve ittiği komşuları tek adımdır).
- **Dosyalar**: var olan dosyanın üzerine hiç yazılmaz. `"overwrite": true` verilirse eski dosya önce
  `<ad>.bak` olarak saklanır (panelin sorduktan sonra yaptığı gibi); yazma başarısız olursa yerine
  konur. Göreli yol Freeniture çıktı klasörüne gider.
- **Ölçüler** mm, açılar derecedir.

Kullanım yerleri:

- **FreeCAD Python konsolu**: `from mobilya import api; s = api.Session.freecad();
  s.execute("cabinet_create", {"preset": "kitchen_base", "spec": {"width": 450}})`.
- **Toplu üretim**: yukarıdaki gibi bir JSON adım listesi;
  `freecadcmd tools/mobilya_headless.py --pass siparis.json` (pencere açmadan) ya da konsolda
  `run_file(...)`. İlk reddedilen adımda durur; rapor her adımı yazar. **Yalnız denetim** (`--dry-run`) adımları
  projenin gizli, atılacak bir kopyasında çalıştırır (`project_new` boş bir kopya, `project_open` dosyanın bir
  kopyasını açar); adımlar birbirinin üstüne kurulur, dışa aktarmalar ve kaydetme yalnız önizlenir, sonunda kopyalar
  kapanır; açık projeleriniz ve dosyalarınız olduğu gibi kalır. FreeCAD'siz (`python -m mobilya.api`) belge
  gerektiren adımlar `"skipped": true` ile "denetlenmedi" olarak bildirilir.
- **Katalog**: `python -m mobilya.api --catalogue commands.json` — her komut, JSON şeması, İngilizce ve
  Türkçe açıklamaları.
- **Yerel bağdaştırıcı** (ileride MCP sunucusu ya da asistan için örnek): stdin/stdout üzerinde satır
  başına bir JSON. Kendiliğinden başlamaz, **ağ portu açmaz**, yapay zekâ ya da ağ bağımlılığı yoktur.
  Başlatılırken izin verilmedikçe yalnız okuma ve önizleme yapar; `--allow-model` model değişikliğine,
  `--allow-export` dosya yazmaya izin verir.

Panel; dolap ekleme, uygulama, kopyalama ve silmeyi, birden çok birimi değiştirmeyi, masif mobilyayı,
odayı, bütün bir mutfağı ve parçaya özel ayarların "Kurala dön" düğmesini bu katmandan geçirir; davranışı,
mesajları ve hızı değişmedi.

**Parçaya özel ayarlar** (O1 aşaması): `part_adjustable` bir parçada neyin değişebileceğini (tür, birim,
aralık, 32 mm'lik pim sırası gibi adımlar, şimdiki ve kuralın değeri), `part_exceptions` dolabın özel
ayarlarını durumlarıyla (uygulandı, parçası yok, uygulanamıyor) verir; `part_change` bir ya da birkaç ayarı
birlikte yapar (null = kurala dön), `part_reset` parçayı kurala döndürür. Her biri tek Geri al adımıdır;
olmayacak bir ayar nedeniyle reddedilir.

**Bu parça** (O2 aşaması): `part_describe` tıklanan bir ya da birkaç parçanın sayfasını verir (ortak ayarlar, şimdiki ve kuralın değeri, yukarı/aşağı adımı); `part_step` seçili rafları 32 mm'lik pim sırasında, kulpları 10 mm yukarı ya da aşağı taşır (tek Geri al adımı); `part_native_edits` FreeCAD'in kendisinde değiştirilen parçaları ve onları parçaya özel ayar olarak saklama önerilerini, `cabinet_rebuild` dolabı ayarlarına göre baştan kurar (tek adım).

**Kataloglar** (F aşaması): `hardware_list` ve `hardware_describe` aksesuar kütüphanesini (Blum, Hettich, Grass,
Samet ve atölyenin kendi sistemleri; ürün kodları ve kaynak kataloglarıyla) verir, `hardware_choose` bir dolabı ya
da projenin tüm dolaplarını bir menteşe ve/veya ray sistemine göre deler (tek Geri al adımı; uymayan seçim hepsi
için gerekçesiyle reddedilir), `hardware_import` / `hardware_export` kütüphane dosyası alıp verir (var olan bir
sistemin üzerine `replace` olmadan yazılmaz), `material_libraries` ülkelere göre levha kütüphanelerini listeler.

**Açılı yüzler** (BP4 aşaması): `room_create`/`room_update` `slopes` alır (bir duvarın iç yüzünden diz duvarı yüksekliğinde başlayıp açısıyla odaya doğru yükselen eğik tavanlar; `[]` kaldırır); duvarlar onlara göre kesilir, altındaki bağlı parçalar aynı adımda izler. `bound_create`/`bound_update` açılı yüzler arasında yamuk, üçgen ya da başka dışbükey biçimli levhalar kurar; `corners` (`square`: en yakın noktada gönyesinde, `bisector`: iki levha da açıortaya — gönye birleşim) ve `point` yönü (öbür yönün yüzlerinin buluştuğu noktaya kadar) uçlarını biçimlendirir; önizleme `shape`, `outline`, `edge_lengths`, `bevels` verir.

**Bağlı parçalar** (BP1 aşaması): `bound_create` ölçüsü ve yeri çevresindeki yüzlerden gelen bir levha kurar (yerleşim yüzü ya da kopyalar için başlangıç ve bitiş yüzü; a ve b yönlerinde ikinci bir yüz ya da sabit ölçü; boşluklar, kalınlık, levha modeli); yapılamayacaksa nedeniyle reddeder, önizlemesi levhayı, kimlikleriyle kopyaları ve uyarıları verir. `bound_update`, `bound_delete`, `bound_rebuild` tek Geri al adımıdır (levha modelinde olmayan bir kalınlık malzemenin o kalınlıktaki modelini alır, malzeme o kalınlıkta gelmiyorsa reddedilir); `bound_describe` durumları (bağlı, yüzü yok, yapılamıyor), `bound_faces` seçilebilecek her yüzü (nesne ▸ parça ▸ taraf), `bound_nearest` bir noktanın çevresindeki en yakın yüzleri verir. `panel_model_*` levha modellerini (katalogdakiler ve atölyenin kendileri) listeler, kaydeder, kaldırır, içe ve dışa aktarır; hiçbir şeyin üzerine sormadan yazılmaz.

**Tıklayarak bağlı parça** (BP2 aşaması): `bound_space` bağlı parça sayfasındaki bir tıklamanın yaptığını yapar —
bir noktanın altındaki yüz, önündeki boşluğu o nesnenin altı yönünde neyin kapattığı (boşluğa bakan bir yüz ya da
bir kenarın düzlemi: açık ön, nişin duvarı; kapakların arkasına bakılır) ve `bound_create` için hazır bir bağlı parça
(raf / dikme / ara levha, eşit dağıtılmış ya da tıklanan yüze konmuş) ile levhası ya da sorunu. Panel levhayı
`bound_create` ile yapar, tıklanan bir parçadaki her değişiklik bir `bound_update`'tir: her biri tek Geri al adımı.

**Dersler** (G aşaması): bir ders adımının yapılıp yapılmadığını dersin kendi projesini okuma komutlarıyla
(`project_describe`, `checks_run`) okuyarak anlar; yeni komut gerekmedi.

**Birleştirmeler** (BP3 aşaması): `bound_joints_set` bağlı parçanın yüzlerine bağlantılarını verir — bir kural takımı (anahtarı ya da kendisi; parça kopyasını saklar), tüm yüzler için bir kural, tek tek yüzlerin kuralları (`a1` … `t2`; `null` kaldırır), kavela ve minifix ölçüsü (`dowel_size`, `minifix_size`: dolaptaki ölçüler); kural bir türdür (`none`, `minifix`, `dowel`, `confirmat`, `shelf_pins`, `groove`, `glue`, `wall_cleat`, `wall_bracket`) ya da ayarlarıyla bir nesne (`end`, `spacing`, `line`, `steps`, `play`). Delikler dolapların kurallarıyla iki levhaya da açılır; başka bir delikle buluşacak bir bağlantı (bağlantı boyunca 16/32/24/8 mm kaydırıldıktan sonra da), yüzün alamayacağı açıkça verilmiş bir kural ya da başka bir bağlı parçanın kaybedeceği bir bağlantı nedeniyle reddedilir; tek Geri al adımıdır, önizlemesi her yüzün ne alacağını verir. `bound_joints_reset` parçanın kural takımına, atölyenin varsayılan takımına ya da bağlantısıza döner; `bound_joints` her kopyanın her yüzünün ne aldığını, aksesuarları ve yapılamayanları verir. `joint_set_*` kural takımlarını (Freeniture ile gelenler ve atölyenin kendileri) listeler, kaydeder, kaldırır, içe ve dışa aktarır; hiçbir şeyin üzerine sormadan yazılmaz. `bound_create` ve `bound_update` bağlantıları tanımın içinde de alır (`spec.joints`).

**Kendi şablonlar** (BP5 aşaması): `own_template_save` projedeki bir tasarımı atölyenin kendi şablonu olarak saklar (bir dolap bağlı parçalarıyla, bir bağlı parça üzerinde durduklarıyla, bir yüz kutusu ya da bütün proje); kaydetmeden önce şablon kendi ölçüleriyle yeniden yapılır ve her levha ve birleştirme karşılaştırılır; dışarıdaki bir yüz nedeniyle reddedilir ya da `outside: "box"` ile bir yüz kutusunun yüzüne dönüştürülür; aynı ad ya da anahtarla bir şablonun yerine yalnız `replace` ile yazılır. `own_template_create` şablonu verilen değerlerle (genişlik, yükseklik, derinlik ve adlı değerler) tek Geri al adımında yeniden yapar; önce her şey projeye karşı çözülür, uymayan bir değer hiçbir şey yapılmadan reddedilir. `own_template_list` / `_describe` kitaplığı okur; `_rename`, `_duplicate`, `_delete`, `_import`, `_export` onu yönetir (kullanıcı veri klasöründe bir dosya; içe aktarma sormadan hiçbir şeyin yerine yazmaz). `face_box_create` / `_update` / `_delete` yüz kutusunu değiştirir (tek Geri al adımı; içindeki bağlı parçalar izler).

Yeni bir komut eklemek tek bir `@command(...)` kaydıdır (yukarıda İngilizce bölümde örnek); metinlerin
Türkçesi `tr.json`'a, örneği `tests/test_api.py`'ye eklenir.
