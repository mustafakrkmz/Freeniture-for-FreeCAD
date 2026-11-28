# Architecture

Freeniture is a FreeCAD workbench. Everything runs inside FreeCAD's own process and GUI thread;
there is no server, no second program and no other workbench to install.

```text
InitGui.py ── MobilyaWorkbench (toolbar, menu, Activated/Deactivated)
                │
mobilya/ui      workbench.py   dock "MobilyaPanel" (left), MDI tab "drawings and lists",
                │              document + selection observers, simple mode, language switch
                ├ commands.py  FreeCAD commands → MobilyaApp methods (IsActive → app.can())
                └ app.py       MobilyaApp: panel (guided CabinetForm) + outputs (tabs, exports)
                    │ run_task (tasks.py, synchronous)
mobilya/api     command layer: catalogue, schemas, validation, previews, batch runner, stdio adapter
                    │          (model changes of the panel go through api/panel.py)
mobilya/cad     local.py       LocalCad: one FreeCAD transaction per call, errors → FurnitureError
                cabinets.py    cabinet ⇄ native objects; holes.py 3D holes; project.py files/STEP;
                               fittings.py handles/legs; worktops.py worktop boards of the base runs
                solid/         solid-wood pieces ⇄ native solids (pieces.py), primitives → OCC (shapes.py)
                bound.py       bound parts: boards bound by expressions to the faces around them (BP1)
                bound_joints.py  their joints: drilled cuts with tools that follow the boards, cabinets' JointHoles (BP3);
                               shaped boards: the box minus its offcuts, the solid kept as BoardShape (BP4)
                own_templates.py, face_box.py  an own template made again in one transaction; boxes of faces (BP5)
                techdraw.py    native TechDraw pages (stage E)
                room.py, kitchen.py  walls as solids; kitchen/room/fit changes in one transaction (stage K);
                               islands and peninsulas added in one transaction, the room's TechDraw page (K+)
                    │
mobilya/services   cut list, nesting, materials, costing, project analysis, drilling export;
                   stage E: barcodes, labels, machining/G-code/SVG, labour and quote, JSON data
mobilya/domain     Cabinet + parts, expressions, presets, drilling model, hardware, checks, layout
mobilya/domain/solid  solid-wood pieces: model, chair, trestle, joints, geometry + hull, exceptions, boards,
                   stock list, checks, species
mobilya/domain/bound  bound parts (BP1): specification, panel models, frames and faces, scene, solver;
                   joint rules and rule sets, the joint planner (BP3); faces at an angle: convex board solids
                   (outline.py), the solver for them (angled.py), the shaped board's outputs (shaped.py) (BP4);
                   the workshop's own templates (BP5)
                   pick.py: from a clicked point to the space around it and a board for it (BP2)
mobilya/i18n.py    tr(): English source strings, translations/<code>.json catalogs
```

`domain` and `services` import neither FreeCAD nor Qt: they are tested with plain pytest and
reused unchanged inside FreeCAD. `ui` imports Qt only through `mobilya/ui/qt.py`, which picks
the binding FreeCAD already loaded (PySide2/Qt5 in FreeCAD 1.0, PySide6/Qt6 in newer builds).

## Domain (`mobilya/domain`)

- `cabinet.py`: the `Cabinet` specification and its `parts()`. X width, Y depth (carcass front at
  Y=0, fronts at Y<0), Z height, all in mm; positive finite numbers only. Each part carries a role
  (stable identity), display name, group, thickness axis, edge banding and grain. Blocking errors
  are raised in `Cabinet.__post_init__`; `PARAMETERS` maps the fields to native FreeCAD properties.
  The option lists, limits, part roles, exception keys and `PARAMETERS` live in `cabinet_options.py`; `cabinet.py`
  imports every one of them back, so `from mobilya.domain.cabinet import …` keeps working.
- `expressions.py`: part sizes and positions are FreeCAD expressions over the parameter names.
  Python evaluates the same text through an AST whitelist, so the model and the lists cannot
  disagree. Topology numbers (counts, drawer block position) are written as constants.
- `drilling/` (a package, one module per topic; every name is importable from `mobilya.domain.drilling`):
  `common.py` fitting sizes, `Hole`/`Groove`/`DrillingPlan`, faces and the hole builder; `carcass_joints.py`;
  `hinge_holes.py`; `shelf_holes.py`; `drawer_holes.py`; `handle_holes.py` (and push latches); `leg_holes.py`;
  `panel_screws.py` (fillers, end panels, ducts, back grooves); `sliding_doors.py`; `collisions.py`; `plan.py`
  (`drilling_plan` builds, checks and caches the whole plan). A topic module imports only `common` and the topics
  before it, never `plan`.
  One drilling model for every hole (role, purpose, face, origin, direction,
  diameter, depth, through, countersink, joint id), on the 32 mm system with the 37 mm line (each shelf's pins on a
  32 mm pitch around it; the rows of different shelves and the hinge plates are not one continuous grid).
  Quality round (October 2026): `_hinge_boards` takes every board against the upright from the carcass front to the
  plate line; `door_handle_rule` moves a door handle (only when needed) off the front edges of fixed boards behind the
  door (`handle_boards`, `HANDLE_HEAD`), `handle_board` reports what an exception still puts there; `_boards_on` counts
  the plinth and a loose shelf across its `SHELF_PLAY`; `framed_cup_minimum` (cup + MIN_WALL + panel groove) reports
  `cup_stile` while `framed_hinge_minimum` stays the refusal; phase 2 of the checks tests edge holes against the holes
  of other joints (`_crosses`, exact for axis-parallel cylinders, `CROSS_WALL`) and `_in_groove` tests a groove against
  holes from every face; no adjustment pin hole behind another shelf.
  Collision, bounds and depth checks; face views as seen from outside, never mirrored. Joints are
  generic T-joints (any rail end against any host face), so partitions, back rails, L-corner boards
  and plinths use the same code as the sides. A second check pass looks through boards drilled
  from both faces: pins at one spot become one through hole, a pin moves 32 mm, optional pilots
  yield, anything else is reported. Rails, slide screws and hinge plates on the right-hand face of a
  partition are staggered so this never happens by design. Milled grooves (`Groove`) live in the
  same plan: face views, DXF (`GROOVE_W…_Z…`), drilling PDF and 3D cuts.
- Fronts (stage B): `door_overlay` (full/half/inset) applies to doors and drawer fronts through
  reveal expressions at outer carcass edges and at the fixed middle panel; inset moves shelves, the
  divider and drawer boxes back by `FrontThickness`. `door_style="framed"` replaces a door by five
  parts (`door_<n>_stile_l/_stile_r/_rail_b/_rail_t/_panel`); `Cabinet.door_leaves()` gives the
  door outlines that hinges, handles, latches and drawings work with. `base_type` (plinth/legs/
  levellers) uses `plinth_height` as the base height; on legs the sides stop at the bottom panel.
  Older specifications stay valid: a bar handle with 0 mm spacing is a knob, missing native
  properties take the v0.5 defaults.
- Stage C: `partition_count` uprights stand between the bottom and the top (`partition_<k>`) and
  split the inside into bays of equal width or `bay_widths` (constants for the first bays, the last
  takes the rest). Every bay repeats the layout: `door_count`/`drawer_count` are per bay (unchanged
  meaning without partitions), shelves are per bay (`bay_shelves` overrides `shelf_count`). Every
  bay numbers its own shelves, doors and drawers (`shelf_b2_01` is the lowest shelf of bay 2, code
  `1201`; `door_b3_1` the first door of bay 3, `5301`; `drawer_b2_1_face` the lowest drawer front of
  bay 2, `6201`, its box `7201L`…; `shelf_01`, `door_1`, `drawer_1_face` without partitions), so
  changing one bay never renames, moves or re-drills another bay's parts (`door_identity`,
  `drawer_identity`, `shelf_identity`); dividers and back rails are named after their bay
  (`divider`, `divider_2`…), each part carries its `bay`. The doors over an appliance niche are
  always `door_3`/`door_4` (after the at most two doors above it). Single doors pair up across the
  bays by the place of their bay (`_rule_hinge_side`), and a door hinged on the right-hand face of a
  partition staggers its hinges whenever the bay on the left would hinge a door on the other face by
  the rule (`drilling._rule_plated`), also while that bay has drawers instead of doors.
  `cad.cabinets.upgrade_cabinets` renames the parts of older files once on opening (same number of
  parts under other names). Fronts meet on a partition's centre line like on the fixed middle panel.
  `back_type` is `surface` (unchanged), `groove` (sides/bottom/top full depth, the back in a
  groove `BACK_GROOVE_SETBACK` in from the rear edge) or `none` (a `back_rail` per bay). Corner
  units: `corner_type="l_shape"` builds two arms from rectangular boards (`bottom` + `bottom_b`…,
  `corner_end`, door 2 across the X axis, mirrored for `corner_side="left"`), `"blind"` adds a
  `blind_panel` and a `corner_filler` and fixes the door's hinge side. `filler_left/right/top` add
  front-material strips with `*_cleat` boards. Worktop fields only feed the project's worktop.
  Stage C+: `drawer_bays` (1-based, `()` = every bay) limits the drawers to some bays; the
  vertical layout helpers (`_shelf_bounds`, `_front_zone`, `_door_vertical`…) take the bay. The
  `cutout` fields put a sink/hob opening in the worktop over the cabinet (validated against the
  sides and the worktop edges). An L corner's `corner_cleats` adds `shelf_<n>_cleat` boards; files
  saved before the option open without them (`LEGACY_DEFAULTS` in `from_native`).
  List fields are stored natively as `600;400` strings; missing properties take the stage-B
  defaults, so older files open unchanged.
- `layout.py`: the floor plan of placed cabinets (right angles), where a run continues after a
  corner unit (rotated 90° clockwise along the other wall, after the cabinets already there) and
  the worktop pieces of every run (merged along touching cabinets with the same height, thickness,
  material and depth; corners butt-jointed; blind-corner filler gaps closed). Runs longer than
  `MAX_WORKTOP_LENGTH` are split over a cabinet side, a partition or an L's arm end, at least
  `MIN_CUTOUT_JOINT` from any cut-out (otherwise a reported "loose" joint); `worktop_joints` finds
  every place two boards meet (bolts), `worktop_issues` what the workshop must check. A corner on the
  left starts a run on its other wall (`continue_run(..., side="left")`, cabinets placed from the
  corner towards the room); the panel offers it as "along the other wall".
- `fittings.py`: handles, edge profiles, push latches, legs and levelling feet as boxes/cylinders
  in cabinet coordinates, placed on their drilled holes (handles, latch plates, leveller inserts).
  Used by the 3D model, the drawings and the tests; `fitting_signature` detects stale fittings.
- `presets.py` templates; `hardware.py` counts from the drilling model (stable `key` per item; the
  hinge key encodes fit, angle and push, keeping the v0.5 key for the default hinge);
  `checks.py` non-blocking workshop warnings.

## Services (`mobilya/services`)

`cutlist.py` (real model sizes + domain metadata, saw sizes, banding, CSV), `nesting.py`
(guillotine, kerf, trim, grain lock), `drilling_export.py` (hole CSV, DXF R12 per face, English
ASCII layer and file names), `materials.py` (shipped catalogue + the user's
`materials.local.json` prices in FreeCAD's user data folder), `costing.py`, `project.py`
(whole-project analysis with worktop rows, automatic placement of base and wall runs that turn at
corner units). Files are created exclusively: an existing file is never overwritten.

## Model in FreeCAD (`mobilya/cad`)

A cabinet is an `App::Part` with a native `App::FeaturePython` parameter object outside its
group (no Python proxy, so files open without Freeniture and no group→child expression cycle).
Each part is a native `Part::Box` driven by expressions, with `FurnitureRole`, `FurnitureOwner`,
`PanelMaterial` and `ThicknessAxis`. Updates keep each role's object, delete only roles that no
longer exist and stop if the group holds an object Freeniture did not create. `_verify` compares
every part with the domain after each change. Older cabinets get missing properties on update.

3D holes (`holes.py`): per drilled panel a static fused drill tool (`Part::Feature`) and a
`Part::Cut` of the expression-driven box; the box is hidden but keeps its identity.
`HoleSignature` reports holes made stale by an edit inside FreeCAD. Visibility toggles and STEP
use only the shown objects.

Worktops (`worktops.py`): one native `Part::Box` per worktop piece inside a "Worktops" `App::Part`
(`FurnitureKind="worktops"`), sizes from `domain.layout.worktop_pieces` of all cabinets. They are
rebuilt inside every create/resize/delete transaction (one Undo step with the cabinet change); a
board with cut-outs gets a static tool (`worktop_<n>::cutouts`) and a `Part::Cut` (`::cut`) that is
shown and exported instead of the hidden box;
`WorktopSignature` reveals pieces made stale by native edits; `inspect_project` reports them and
the cut list and STEP export include them.

Fittings (`fittings.py`): one static `Part::Feature` per handle, profile, latch, leg or foot (the
fused solids of `domain.fittings`), tagged `FittingKind`/`FittingHost`, regenerated in the same
transaction as the panels; `FittingSignature` on the cabinet reports fittings made stale by native
edits. They are not panels (no cut-list row); front handles hide with the fronts; STEP exports
them.

Every change is one document transaction named in the interface language ("Dolabı
boyutlandır", "Resize cabinet"), so FreeCAD's own Undo/Redo works and reads naturally. The
workbench's document observer refreshes the panel after Undo, Redo, saves and document
switches (250 ms debounce); the selection observer selects the cabinet of a clicked board
without discarding unsent form edits and opens "This part" for the clicked parts (stage O2). `inspect_project` reports an inconsistent cabinet
separately and still returns the others.

## Interface (`mobilya/ui`)

`MobilyaApp` owns two widgets: the panel (project buttons, cabinet list, the nine-step
`CabinetForm`, help box, add/apply) docked on the left, and the outputs (drawing, holes, cut
list, sheet plan, hardware, cost tabs and exports) in a FreeCAD tab next to the 3D view.
Model operations go through `run_task` synchronously under a wait cursor; after each one the
project is read back from FreeCAD and the analyses are recomputed locally. Drawings and PDFs are
painted from the domain with QPainter, so they also work for a cabinet not yet in the model.

Simple mode hides FreeCAD's expert docks and toolbars (keeping Freeniture, workbench switching and
Edit/Undo) and restores exactly what it hid. Settings live in
`User parameter:BaseApp/Preferences/Mod/Mobilya` (`SimpleMode`, `Language`).

## Solid-wood furniture (stage D)

Tables, coffee tables, benches and chairs live beside the cabinets in the same project and share
the panel, the transactions, the observers and the outputs; their code sits in its own modules.

- `domain/solid/model.py`: `SolidFurniture` (one frozen specification for every type; fields that
  do not apply to a type are ignored) and the frame builder for tables, coffee tables and benches.
  A piece stands in its own frame (X length, Y front→back from the front of the top, Z up from the
  floor). `assembly()` returns the parts (`SolidPart`: stable role, display name, group, net blank
  length×width×thickness with the grain along the length, body primitives, cuts, tenons) and the
  joints; it is cached per specification and language. Blocking errors are raised in
  `__post_init__` (e.g. tapered legs with stretchers, a shelf on a dining table, tenons longer than
  the legs allow; since the quality round every joint is tried there with `joint_lengths(_all_ends)`,
  so an accepted spec always builds); `PARAMETERS` maps the fields to native properties, `from_native`
  fills missing ones with defaults.
- `domain/solid/chair.py`: chairs. Back legs upright to the top of the seat rails, then a box
  tilted by the back angle about X (the piece is sawn from a wider board); back rails and slats share
  the tilt, so their mortises are square to the rake. The seat (planks across the chair, to
  `seat_extent` = the back face of the back seat rail) is two boxes per plank where it meets the back
  legs: full width in front of them, a tongue between them (`seat_boards`); `seat_fixing` says where it
  is screwed in round holes (back; an arm chair: front) and the room it keeps (`back_play`, `front_play`:
  half its movement, from `species.design_movement`); `seat_clearances`/`seat_slot` give the checks and the
  figure with the catalogue's woods.
- `domain/solid/geometry.py`: FreeCAD-free primitives — `Box` (optionally tilted about X),
  `Cylinder` (holes), `Prism`, `Loft` (tapered legs: one ruled solid through the foot, the end of the
  taper and the top) and `Revolve` (turned sections) — with volumes, bounds, convex sections and
  overlap/containment tests. The CAD layer, the drawings and the checks all use them.
- `domain/solid/joints.py`: one description of a rail end (`RailEnd`: host, axis, direction,
  shoulder plane, thickness and height ranges, flush with the host top, tilt) gives mortise and
  tenon (a third of the rail on a chisel size, shoulders, haunch when flush), dowels (32 mm pitch;
  `dowel_row`: at least two, 2 Ø apart, a smaller size on a low rail, refused under `min_dowel_rail`),
  bridle (open slot) and slat stub tenons. `reach_limit` keeps each tenon `MIN_WALL` short of the far
  face and `MIN_GAP` away from the perpendicular mortise in the same host.
- `domain/solid/stock.py`: stock rows (net and rough sizes, notes), grouping, totals per species
  (m³, board feet, purchase with waste, yield, weight, cost) and the hardware (stable keys
  `solid_…`). `checks.py`: joint geometry checks, wood movement, top and shelf sag, leg
  slenderness, tipping, wide single tenons; `figures` gives the numbers for the outputs. They read the
  piece as built (`_frame_rails` with the exceptions, `unbraced_length` per leg, `wood_of` a part's own
  wood for movement and stiffness, the weight with the offcut pieces). `species.py`: `WoodSpecies`
  and the shipped defaults; `presets.py`: 3–4 templates per type.
- `services/materials.py` keeps the species in the same catalogue as the sheets (`species` in
  `materials.json` and the user's `materials.local.json`, matched by name, local entries win);
  `services/solid_stock.py` writes the stock list CSV.
- CAD (`cad/solid/pieces.py`): a piece is an `App::Part` (`FurnitureKind="solid_furniture"`)
  with a native parameter object (`App::FeaturePython` without proxy) outside its group and one
  `Part::Feature` per part, tagged `FurnitureRole`/`FurnitureOwner`/`FurnitureGroup`/`WoodSpecies`/
  `BlankSize`. The shapes are the finished parts (fused body minus joints, built by
  `cad/solid/shapes.py`); a change replaces only the shapes, so every role keeps its object, roles
  that no longer exist are deleted, and `_verify` checks each part is one valid solid with the
  domain's volume (±0.5 %). `SolidSignature` reveals parts made stale by editing the parameters in
  FreeCAD. Transactions: "Create/Change/Delete solid-wood piece". STEP exports every part.
  Not driven by expressions: tapers, turnings and joints are not box expressions; the parameter
  object is native and editable, and Apply regenerates.
- UI: `ui/solid_panel.py` (`SolidController`, created by `MobilyaApp`): the furniture-type choice,
  its own page beside `MobilyaApp.cabinet_page` (piece list, `SolidForm`, add/apply) and the
  **Solid wood** outputs tab. Model changes go through `MobilyaApp._dispatch` → `tasks.run_task`
  (`solid_create`/`solid_update`/`solid_delete`); `run_task` adds `project["solids"]`
  (`LocalCad.inspect_solids`). Hooks in the app: `_success` → `solid.on_result`,
  `_refresh_analysis` → `solid.refresh`, `_controls` → `solid.controls`. `ui/solid_form.py`,
  `ui/solid_drawings.py` (views, joint detail), `ui/solid_pdf.py` (drawing PDF, report chapter).

## Production outputs (stage E)

Open, documented formats: CSV, JSON (+ JSON Schema), DXF R12, RS-274 G-code, SVG, PDF, STEP
and native TechDraw pages (stage M adds woodWOP MPR as an experimental machine maker's format, below). Everything except TechDraw is pure Python in `domain`/`services` and
painted with QPainter in `ui`, so it is tested with plain pytest and works without a model.

- **Part IDs** (`domain/production.py`): `<project>-<unit>-<part>`. The project code lives in the
  FreeCAD document (`Document.Meta["MobilyaProjectCode"]`, `cad/project.py`, task `project_code`).
  The unit number comes from the root's internal name (`Cabinet001` → `D2`) or, for an imported
  project, from its `ProductionNumber` property (`fixed_numbers`); the part number from the role
  table. `cutlist.unit_ids` maps cabinets to units; `CutlistRow.part_id`, `StockRow.part_id`,
  `DrilledCabinet.code`, `DrawingSheet.code`, `SolidSheet.code` carry it to every output; grouped
  rows join their IDs. Old callers without a code get the old output.
- **Lists**: `services/cutlist.py` writes the CSV `PROFILES` (generic, optimizer, excel) and the
  edge-banding list (`band_rows`, `band_summary`; edges L1/L2/W1/W2 from the band counts).
  `services/preferences.py` keeps the user's choices in `preferences.json` next to the local prices.
- **Labels**: `services/barcodes.py` (Code 128 B/C, QR versions 1–10 with Reed–Solomon, masks and
  penalties; reference vectors in the tests), `services/labels.py` (layouts, one `Label` per piece),
  `ui/labels_pdf.py` (600 dpi PDF, preview image).
- **CNC**: `services/machining.py` describes each face as a `FaceJob` (holes, grooves, worktop
  cut-outs and bolt pockets) and holds the `MachineProfile` (`Placement` turns face coordinates into
  machine coordinates). `services/drilling_export.py` writes DXF from jobs (the default profile is
  byte-identical to stage D), `services/gcode.py` generates GRBL/LinuxCNC programs and simulates
  them back (canned cycles expanded) for `validate`; `services/svg_preview.py` draws faces and tool
  paths. `ui/machine_dialog.py` edits the profile.
- **Labour and quote**: `services/labour.py` (time model per operation and item, `LabourSettings`
  stored as `Catalog.labour` in `materials.local.json`, `quote_items`, `build_quote`),
  `ui/quote_panel.py` (Cost tab), `ui/quote_pdf.py`.
- **TechDraw**: `cad/techdraw.py` makes a page (template, first-angle projection group, dimensions
  added once TechDraw's threaded view computation has finished) in one transaction; the project page
  uses a hidden static compound. Task `techdraw`, `LocalCad.create_techdraw`.
- **Open data**: `services/project_json.py` (export, write after schema check, `read_project`),
  `services/json_schema.py` (validator for the schema's keyword subset), schema
  `data/project.schema.json`. Task `import_json` rebuilds the project in a new document and sets
  `ProductionNumber` so the IDs survive.
- UI: `ui/production_panel.py` (`ProductionController`, the Production tab: project code, banding,
  labels, TechDraw pages, JSON), the Cut list tab's CSV format, the Holes tab's CNC formats and
  machine profile, the Cost tab's labour and quote.

## Production follow-ups (E+)

- **Persistent unit numbers** (`domain/production.assign_numbers`, `cad/numbering.py`): every
  cabinet and solid piece gets `ProductionNumber` at creation from a per-document counter in
  `Document.Meta` (`MobilyaNextCabinetNumber`, `MobilyaNextPieceNumber`) that never goes down and
  that FreeCAD's Undo does not touch. Older files (no counter) keep the name-rule numbers, frozen by
  `numbering.freeze` outside any transaction (on open/switch in the panel and before every model
  change), so an Undo cannot take them away. A repeated number (FreeCAD copy) stays with the first
  object. `inspect_*` report the effective number (so lists and files agree before the next freeze)
  and `inspect_project` the `next_numbers`.
- **Sheet programs** (`services/sheet_cnc.py`): `sheet_plan` re-nests the cut-list rows with the
  router's gap and trim when the saw plan is too tight (`nesting.Placement.key` carries the part
  ID), places each part's busiest large face on the sheet (turned, never mirrored, band thickness
  off), `generate_sheet` writes one RS-274 program (tools grouped, then outlines small to large with
  tabs or onion skin + skin pass) and `validate_sheet` re-simulates it (inside the sheet, no tool
  disk inside another part, outlines never into their own part, every part separated except its
  tabs, after its own work). `svg_preview.sheet_svg`, `ui/sheet_pdf.py` (one page per sheet).
- **Edge programs** (`services/edge_cnc.py`): edge faces as `FaceJob(fixture=True)` for the
  documented vertical clamp (X0 stop, Y0 fence, Z0 top of the edge; `MachineProfile.edge_x/edge_y`
  move it via `Placement.offset`); `generate_edge` reuses `gcode.generate` with a fixture profile
  (pecking drills) and writes its own header; `validate_edge` adds hole-in-edge and depth checks.
- **Tool order and time** (`services/gcode.py`): `tool_sequence` (drills, endmills, the outline
  endmill last), `short_path` (nearest neighbour + 2-opt, never longer than the row order),
  `Program.loads/naive_loads`, `machine_time`; `drilling_export.ProgramStats`/`CncResult.summary`.
- **Quote history** (`services/quote_history.py`, `ui/quote_history_dialog.py`): one JSON per quote
  in `<user data>/Freeniture/quotes`, numbers `<prefix>-<year>-<nnnn>` created with exclusive files;
  only the status changes afterwards (atomic replace, refused when changed elsewhere).
- **Label designs** (`services/labels.LabelDesign`, `ui/label_design_dialog.py`): fields, order,
  sizes and drawings of a label in `LabelOptions.design`; the default paints the stage E2 label.
- **Labour calibration** (`services/labour_calibration.py`, `ui/calibration_dialog.py`): time sheet
  CSV out, measured sheets in, factor per operation suggested and applied only when ticked
  (`LabourSettings.factors`).
- **Pictorial views** (`services/pictorial.py`, `ui/pictorial_paint.py`): domain parts as convex
  solids (boxes, tilted boxes, lofts, turned bodies as faceted frustums, fittings), back faces
  culled, solids ordered by axis separation (a topological sort; `ordering_problems` for tests),
  flat shading and edge lines. `drawing_pdf.sheet_layout` / `solid_pdf.solid_layout` place the views,
  the 3D column, the joint detail, notes (`paint_notes` shrinks them) and the title block;
  `cad/techdraw.page_layout` places the TechDraw projection group and its isometric `DrawViewPart`.

## Production leftovers (E++)

- **Machine dialects** (`services/gcode.py`): `"fanuc"` writes ISO 6983 as FANUC-style controls read it
  (`FANUC_SOURCES`): `%` and `O0001` around the program (`_Writer.start/begin/finish/warn` frame every
  program family), a decimal point in every number (`_Writer.n`; comments use `plain`), `T… M06` and
  `G0 G43 Z… H…`, `G4 P` in milliseconds, G81/G83 with G98 like LinuxCNC (`CANNED_CYCLES`).
  `fanuc_problems` checks the word format in `validate`; `export_cnc` numbers a folder's programs
  O1001, O1002… in the order written and lists them in the README. The simulator skips dwells and
  tracks `(MOBILYA HEAD …)`.
- **Horizontal drilling unit** (`services/horizontal_cnc.py`): `MachineProfile.horizontal` holds
  `HorizontalDrill`s (number, Ø, rpm, feed into the edge, feed down, peck, reach, directions: where the
  tip moves while drilling; several = an angle head turned by hand at an M0), `horizontal_clearance`
  and `horizontal_low` (how far the unit reaches below the drill axis). `horizontal_jobs` makes one
  `HorizontalJob` per panel with edge holes: the face lying up (`up_face`, the busiest large face as on
  its sheet) placed by the profile like its face program, and every edge hole as an `EdgeBore` (entry
  point and direction in that face's coordinates, axis depth below it). `generate_horizontal` moves the
  tip at the travel height (`travel_height`), down beside the panel, in (pecks), out, up;
  `validate_horizontal` models the drill as a box from its tip back by its reach and checks it against
  the panel box (only inside a planned hole along its axis), every hole's depth, rapid moves into
  undrilled material, the table and the head direction; `drilled_holes` reads the holes from the moves
  alone for the tests. `horizontal_svg` draws the panel, the holes from above and the paths.
- **Second sides** (`services/flip_cnc.py`): `sheet_cnc._Source.other` keeps the opposite large face
  with work (and a worktop's bolt-pocket face), `SheetPart.rotated` how the part lies, and
  `sheet_cnc.face_to_sheet` the (u, v) → sheet mapping that `_place_part` uses. `second_side` maps the
  other face through (W − u, v) under the first face, the sheet placement and the turn about
  `MachineProfile.flip_axis` (x: (x, Sy − y); y: (Sx − x, y)) into a saw-size `FaceJob` with (0, 0) at
  the part's lower-left corner; `generate_flip` is `gcode.generate` with `flip_profile` (no outline,
  not turned again) and a header on how to turn and re-reference; `validate_flip` adds the turning-sense
  check (signed area of three face corners). Sheets turned on the machine get none (warning).
- **Free nesting** (`services/nesting.py`): `nest(method="free", holes_of=…)` (MaxRects with best short
  side, best area and bottom-left fit, three sort orders, against the guillotine plan; fewest sheets,
  then the shortest reach along the sheets). Parts are inflated by the gap on their right and top;
  `holes_of` gives a placed part's through cut-outs (`sheet_cnc.drop_holes`: worktop cut-outs the
  outline endmill cuts), whose drop becomes free space (part-in-part). `layout_problems` checks
  every layout geometrically and `sheet_plan` refuses a plan that fails. With
  `MachineProfile.router_nesting = "free"` the router sheets use it; `sheet_cnc.drops` finds cut-outs
  holding parts, `generate_sheet` cuts them right before their worktop's outline (or its last pass)
  with a `PART` tag, `validate_sheet` treats the drop as free space and checks the parts in it are cut
  out first; `label_box` keeps a host's label beside its cut-out on the sheet page and SVG.
- **Label free placement** (`services/labels.py`, `ui/labels_pdf.paint_free`,
  `ui/label_design_dialog.LabelCanvas`): `LabelDesign.free/boxes/size/grid`; `auto_boxes` mirrors the
  automatic layout in mm, `placed` switches with nothing moved, `with_box` keeps a box on the label,
  `box` scales to other label sizes, `design_warnings` (Code 128 module < 0.19 mm, QR module < 0.30 mm,
  moved fields overlapping). `paint_label` is untouched for automatic designs.
- **Calibration per type and material** (`services/labour.py`, `services/labour_calibration.py`):
  `Work.kind/material` (`cabinet_kind`: corner, appliance, wall (hanging), tall (≥ 1500 mm), drawer,
  open, base; worktop; `solid_<type>`), `LabourSettings.kind_factors/material_factors` and
  `factor(work)`/`extra(work)` (exactly 1.0 without them, so every number stays as before);
  `timesheet_rows(detail=True)` writes `FIELDS_DETAIL`; `suggest` adds `GroupSuggestion`s fitted
  alternately on top of the suggested operation factor (≥ `MIN_RECORDS` rows, ≥ 2 types or materials);
  `Calibration.error` is the row-by-row error; `apply` takes the ticked groups.

## Machine formats and an independent G-code check (stage M)

- **woodWOP MPR, EXPERIMENTAL** (`services/woodwop.py`): `part_sides` turns every drilled panel into one or two
  `PartSide`s — side 1 is the face `horizontal_cnc.up_face` puts up (the same face as on its sheet) with its
  vertical holes, round and rectangular pockets, grooves and through cut-outs plus every edge hole
  (`horizontal_cnc.edge_bores`, shared with the horizontal programs), placed with X along the long side
  (`machining.Placement` of a fixed profile: left below, never mirrored); side 2 is the opposite large face when it
  has work, mapped through (W − u, v) under side 1 and turned over about `MachineProfile.flip_axis` (x: (X, B − Y);
  y: (L − X, Y)). Worktops pair their top (cut-outs) and bottom (bolt pockets) jobs the same way. `write_mpr`
  writes the format as sourced (`SOURCES`): `[H` with VERSION="4.0 Alpha" and `_BSX/_BSY/_BSZ`, `[001` L/B/D,
  contours `]n` (a counter-clockwise rectangle per cut-out), `<100 \WerkStck\`, a `<101>` comment (part,
  EXPERIMENTAL, side, how to turn), `<102 \BohrVert\` (LS blind / LSL through, counterbores as a second bore),
  `<103 \BohrHoriz\` (XP/XM/YP/YM = where the drill moves, ZA = height above the underside), `<112 \Tasche\`
  (centre, LA along X, BR along Y; RD = 0, round pockets RD = Ø/2; past an edge it reaches by `EDGE_RUN`),
  `<105 \Konturfraesen\` (RK=WRKL, ZA = −overcut) and `!`; CR LF, ASCII. The router tool number is
  `MachineProfile.mpr_tool`. `CHECK_ON_MACHINE` lists what only a machine can confirm.
- **Its reader and validator** (`services/woodwop_check.py`), independent of the writer: `read_mpr` /
  `syntax_problems` (CR LF, ASCII, block order, known macros and required keys, numbers or expressions of the
  variables, workpiece = header, contour references) and `check_part` against a `Truth` built straight from the
  drilling plan (`truth_of_part`: holes with entry point, direction, Ø, depth, countersink; grooves as boxes with
  the direction they are milled from) or from the worktop face jobs (`truth_of_worktop`). For each program it
  tries the 24 proper rotations of the part's box (never a mirror) and keeps those under which every program
  operation is a planned one on the top face (or an edge, side 1 only) and every planned one is there; the
  programs together must hold every planned hole except pocket screws and edge through holes, nothing twice, and
  side 2 must be side 1 turned by 180° about the README's axis. `drilling_export._export_mpr` writes a part's
  files only when its check is empty (else a warning), into `MPR/`, with a README section; format `"mpr"` in
  `FORMATS` (`VENDOR_FORMATS`), the Holes tab's third row with the "Experimental — …" label, the machine dialog's
  *Machine makers' formats* tab, the command API's `export_cnc` (its answer carries `experimental`).
- **CAMotics check** (`tools/camotics_check.py`, `tests/test_camotics.py`): finds `camsim` / `gcodetool`
  (`--camotics`, `MOBILYA_CAMOTICS`, PATH, the usual folders), writes each program with a `.camotics` project
  (the profile's tools as cylinders, the panel or sheet as the workpiece, a grid of 1 mm or coarser for big
  workpieces), runs `gcodetool --linearize` (warnings; moves compared with `gcode.simulate`: drill bottoms, depth
  levels, feed length, box per tool, tool order) and `camsim` (the cut workpiece as STL, read with numpy: vertical
  rays at every planned feature, beside every hole, along every sheet part's outline; the removed volume against
  an uncut simulation and a raster of the plan). The simulation copy only adds `Tn M6` after a GRBL tool-change
  comment and turns `G83 … Q` into `G81` (CAMotics 1.2 does not implement G83). `after_pauses` checks that every
  M0 is followed by a move straight up.

## Kitchen room and appliances (stage K)

A kitchen is planned with the same cabinets: an appliance is never a new kind of object but lives in
a unit of the run, so placement, worktops, production IDs, Undo, the cut list and every output keep
one pipeline. Only the room is new.

- `domain/room.py`: `Room` (walls, layout `chain`/`galley`, galley width, origin, openings, the shape it
  was started from) and `Opening` (window, door with hinge side and swing, column, niche, box-out,
  socket/water/waste/gas marker; stable `opening_<id>`). The walls form a chain walked clockwise seen
  from above, the room on the right of each wall: wall 1 runs along +X, a cabinet standing against a
  wall has the wall's direction as its rotation, so the cabinets' usual rotation 0 is wall 1 and a run
  turning at a corner on the right continues on wall 2. `frames()`, mitred `outline()`, `door_swing()`.
- `domain/cabinet.py`: `unit_type="gap"` is an **appliance slot** (no carcass; with `door_count` 1 a decor
  front panel `appliance_front` and its plinth; the worktop may pass over it). `niche_heights`,
  `niche_bottom`, `niche_front` (open/door), `niche_split` make an **appliance cabinet**: niche boards
  (`niche_floor`, `niche_shelf`, `niche_top`) jointed like fixed shelves and stopping `NICHE_VENT_GAP`
  short of the back, the back split around the niche (`back`, `back_upper`), drawers or a
  `niche_blind` panel below, doors and shelves above, doors over a fridge niche (`DoorLeaf.niche`);
  the existing zone helpers (`_shelf_bounds`, `_front_zone`, `_pitch`…) take the niche into account.
  `appliance`, `appliance_size`, `niche_appliances`, `cutout_appliance` name the appliances (catalogue
  keys; the first word is the kind). Every new field defaults to "no kitchen", so older specs, files
  and outputs are unchanged; production codes 81–86 are added to the frozen table.
- `domain/appliances.py`: `ApplianceType` (catalogue entry: slot, niche or cut-out mount, sizes, niche
  ranges, adjustable feet, cut-out) with `DEFAULT_APPLIANCES`, merged with the user's own in the
  catalogue (`services/materials.py`, `materials.local.json`: only changed or own entries are stored,
  local wins). `appliance_fittings()` builds the grey stand-ins as `Fitting`s (kind `appliance`, group
  `appliance`) from the unit's fields only, so they are created, verified, exported to STEP and drawn
  like handles and legs, never cut-listed. `unit_appliances()` locates them for the checks and lists.
- `domain/kitchen.py`: attachment of a unit to a wall is derived from its placement (rotation = the
  wall's, back on the inner face) — nothing is stored on the unit; `occupied()`, `free_offset()`,
  `default_wall()`, `place_on_wall()` place units against walls round columns, doors and windows, corner
  units into their corner; `fit_suggestions()` and `apply_changes()` close gaps with fillers or a
  wider cabinet; `kitchen_checks()` gives room and kitchen rules as `Finding`s (code, message, fix).
- `services/kitchen.py`: `RunStyle` (heights, depths, materials of the runs already there), `unit_for()`
  (the slot or appliance cabinet an appliance needs), `with_cutout()`, kitchen templates, room moves,
  the appliance list and its CSV.
- CAD: `cad/room.py` keeps the room as JSON on a native parameter object and builds every wall as a
  `Part::Feature` (prism with windows, doors and niches cut out, see-through grey), columns, box-outs
  and markers as their own solids; roles `wall_<n>`/`opening_<id>`; a signature reveals native edits.
  `cad/kitchen.py` runs a whole kitchen, a room change with the units on its walls, or a fit to wall
  as one transaction (`cabinets._create`/`_resize` without their own transaction, worktops once).
- UI: `ui/kitchen_panel.py` (`KitchenController`: the "Room and appliances" choice, its five steps, the
  Room tab, placement of the form's cabinet against a wall), `ui/room_drawings.py` (plan and wall
  elevations), `ui/room_pdf.py` (room drawing PDF). The cabinet form keeps a unit's appliance fields,
  shows niche rows and hides the carcass steps of a slot. JSON export carries the room and writes the
  kitchen fields only when used.

## Command API (`mobilya/api`)

One validated, documented layer through which the panel, scripts, batch jobs and — later — an assistant or
an MCP server change and export a project (docs/API.md). No free Python code is ever run: a command is a
name from the catalogue with JSON arguments.

- `registry.py`: `Command` (name, English summary/description translated through `tr()`, access `read` /
  `model` / `export`, `undo_steps`, argument schema, domain `check`, handler `(session, args, dry_run)`),
  the `@command` decorator (one registration per command), `catalogue()` (every command, its JSON Schema
  and its texts in English and Turkish). `Command.validate` builds the domain objects first, so anything the
  domain refuses comes back with its own translated message; the JSON Schema then refuses unknown
  arguments and wrong types.
- `schemas.py`: JSON Schemas generated from `Cabinet`, `SolidFurniture`, `Wall` and `Opening` (types and
  defaults from the dataclass fields, choices and ranges from the domain constants, units as `x-unit`,
  descriptions from the panel's own labels). `services/json_schema.py` ignores `x-` annotations.
- `session.py`: `Session(cad, document)` — the project as the panel reads it (`inspect_project`,
  `inspect_solids`, `inspect_room`, read once per command), the user's catalogue and preferences;
  `execute` raises `ApiError` (a `FurnitureError` with a `code`), `run` returns a JSON envelope.
  Without a `cad` it is pure Python (templates, previews, catalogue).
- `preview.py`: dry runs from the domain alone: parts with stable roles and production IDs (the next number
  of the document's counter), sizes, design warnings, drilling summary, hardware, automatic placement (the
  panel's rules), kitchen findings with their fixes.
- `commands/`: catalogue, project, cabinets, solids, kitchen, checks, exports. Every model change calls the
  same `LocalCad` function the panel uses (one transaction, one Undo step; a resize that moves neighbours
  uses `change_units` like the panel). Exports reuse the panel's services and painters (PDFs need Qt: an
  offscreen `QApplication` is made in FreeCADCmd) and `files.py`'s rule: an existing target is refused
  unless `overwrite`, then kept as `.bak` and restored if writing fails.
- `panel.py`: `run_task` passes the panel's create/update/delete, units_change, solid, room and kitchen
  tasks here; `Session.light` skips every model read, so the panel behaves and performs as before.
- `runner.py` (batch files, `run_file`, `write_catalogue`), `stdio.py` (JSON lines, off by default,
  read-only unless started with `--allow-model` / `--allow-export`, no network), `__main__.py`
  (`python -m mobilya.api --catalogue|--batch|--stdio`), `tools/mobilya_headless.py` (the same in
  FreeCADCmd; the CAD layer skips view fitting when `FreeCAD.GuiUp` is false).
- `texts.py` lists the texts that reach `tr()` through tables (command texts, field labels) for the
  catalogue test.

## Kitchen follow-ups (stage K+)

- **Decor panels** (`domain/cabinet.py`): `end_panel_left/right/back` add decor panels in the door material
  (`end_panel_*`, group `end_panel`, production codes 89–91): the side ones from the floor to the top and
  flush with the doors, the back one over the whole back. `worktop_back_overhang` (seating side, up to
  600 mm) and `worktop_end_overhang` (beyond a side panel) widen the worktop only; the cut-out stays centred
  over the cabinet. `outer_left/right/back` are the unit's outer edges (fillers and panels), used by every
  placement (`kitchen.attachment`, `place_on_wall`, `layout._follow`, `project.next_position`). The panels
  are screwed from inside (`drilling._end_panel_screws`: through the side in two columns, through the back
  for the back panel, clear of the boards and holes inside, pilots `MIN_WALL` short of the decor face).
  `duct_diameter` drills a hood's duct (Ø + 10 mm) through every board above its niche (`duct_boards`).
  The new fields default to "none" and are written to JSON only when used.
- **Worktops at any angle** (`domain/layout.py`): cabinets that are not at a right angle get worktop strips
  in their own frame (`_Strip`: u along the run, v towards the wall); touching strips merge, and where two
  runs that are not both right-angled meet, `_mitre` cuts both along the line from the wall corner (where
  their backs meet) to where their fronts meet and lengthens them up to it (at most `MITRE_REACH`; never when
  the mitre would cross a board, never further apart than `MITRE_GAP`, and an island's or peninsula's board
  — one with a decor back or a seating overhang — only where it joins the other run). Splits never leave a
  board without a cabinet under it. Such
  boards are `WorktopPiece`s with `angle`, `origin` (front left corner), `board` (the rectangle they are cut
  from) and `outline` (the mitred shape in the board's frame); `x0…y1` stay their plan box, cut-outs carry
  `local` board coordinates. Long boards are split with the same `_split`. Right-angled kitchens never take
  this path (their output is unchanged). Joints between framed boards come from their shared outline edges
  (`WorktopJoint.angle`); the CNC top/bottom faces (`machining._framed_jobs`) carry the outline
  (`FaceJob.outline`, DXF polyline, G-code contour round its corners) and bolt channels square to the
  mitre (`Area.angle`, turned zig-zag). In FreeCAD a framed board is a turned `Part::Box` with a cut tool
  holding its cut-outs and the mitre's offcuts (`Worktop.waste`), so the native model stays simple.
- **Peninsulas and islands** (`domain/kitchen.py`, `services/kitchen.py`): `free_runs` finds floor units not
  against a wall standing side by side; a run touching a run on a wall is a peninsula. `island_placements`
  puts an island facing a wall's run, its worktop `aisle` from that run's worktop; `peninsula_placements`
  turns 90° clockwise off a corner unit (`corner_anchor`, any angle). `free_run_units` makes the cabinets
  (drawers and doors in turn, decor back, decor ends, seating overhang), `peninsula_corner` the blind corner
  at the end of the run. `_butt_corners` lengthens the run's board to a peninsula's outer edge. Checks:
  `_aisle_checks` measure every side of a free run to units, walls and columns (front `WORK_AISLE` 1000, ends
  `aisle_end` and back `WALKWAY` 900, behind the seats `SEATING_SPACE` 800); the front one moves the island
  (`Change.across`). The island keeps clear of the walls meeting its wall. `island_room`/`peninsula_room`/
  `room_depth` give upper limits; `services.kitchen.island_limits` confirms them by placing the island and
  checking it. `room_moves` moves a peninsula with its corner cabinet and an island with the wall it faces.
  An L-shaped corner unit at a corner that is not 90° is reported (`corner_angle`).
- **Worktop ends** (`layout.worktop_ends`): an end against a tall unit (sealed), over a decor panel or past
  the cabinets (an end strip) goes into the notes and the hardware; a mitred board reaching far past its
  cabinets asks for a support batten (`free_ends`, issue `corner_support`).
- **Hoods and service points**: `ApplianceType` has `duct`, `above_hob` (electric, gas), `chimney` (height
  range with the chimney) and `gas`; hood units hang at their datasheet height, `_hood_check` uses it (with a
  fix for a slot), `_chimney_checks` compares the chimney with the ceiling. `_service_checks` run once the
  room has service markers: `SERVICE_NEEDS` per appliance kind, reaches `SINK_REACH`, `HOSE_REACH`,
  `CABLE_REACH`, `GAS_REACH`, and sockets `SOCKET_WET` away from the sink and the hob.
- **Corner units in the room** go into a corner only where another wall meets the wall (`free_offset`);
  fit-to-wall leaves the rest of a wall free beyond a corner unit (a peninsula).
- **TechDraw room page** (`cad/techdraw.create_room_page`): `room_views` (plan, every wall with units or
  openings, every island/peninsula from its front) and `room_page_layout` (rows above the title block at
  one standard scale) are pure Python; each view is a `DrawViewPart` of a hidden snapshot (the walls'
  inner faces as plates with their openings for the elevations), with its overall dimensions, all in one
  transaction. The room PDF draws the walkways and an elevation page per island/peninsula
  (`room_drawings.paint_run_elevation`).
- **Panel** (`ui/kitchen_panel.py`): step 5 "Island or peninsula" (what, wall, length, walkway, seating);
  the boxes stop at what fits; units are created with `kitchen_create` and the transaction "Add island" /
  "Add peninsula". The cabinet form shows the decor panel toggles and the overhangs, and keeps
  `duct_diameter`.

## Per-part exceptions (stage O1)

Rules first, then exceptions keyed by the part's stable role.

- `domain/overrides.py` (generic, reusable for solid wood): `Override(role, key, value)`, its native line
  `role/key=value`, `KeySpec` (what a key accepts), `normalise` (one sorted normal form; unknown keys, wrong
  values, duplicates and exclusive pairs refused), `OverrideState` (applied / orphan / blocked + reason) and
  `Adjustable` (what an editor offers: kind, unit, range, step and anchor such as the 32 mm pin row, current and rule
  value).
- `domain/cabinet.py`: `Cabinet.overrides` (native `Overrides`, an `App::PropertyStringList`), `override_keys(role)`
  by role pattern (panel keys for every board; shelf, door and front keys). `parts()` builds the rule parts, then
  `_apply_shelf_exceptions` (left out; moved by pin `rows` — the Z expression gets `+ 64 mm` — or to a `height`;
  each move checked against the bay's zone and every other part with `SHELF_CLEARANCE`, jointly, blocked moves stay
  at the rule) and `_apply_panel_exceptions` (material, bands, grain; a framed door's material reaches its parts).
  Doors take theirs before the parts are made: `_choose_leaves` (cached) gives every rule leaf its hinge side
  (only with an upright behind it), style (framed/glass after `_frame_problem`) or None (left out);
  `door_leaves()` returns the chosen leaves, `rule_leaves()` the rule's. `shelf_fixed(role)` and
  `handle_choice(role)` answer per part; `blocked_exceptions()` collects the reasons. Parts, leaf choices and the
  role table are cached per (immutable) cabinet and language like before.
- `domain/drilling` reads only those: fixed shelves are rails, pin groups take the pin shelves, `door_handle` /
  `face_handle` place each handle by the rule plus its offset (an offset that leaves the front is blocked, the
  handle stays at the rule; the door rule depends on the elevation, so `handle_problems(cabinet, elevation)` reports
  it), and `DrillingPlan.elevation` carries the elevation to the notes.
- `domain/cabinet_exceptions.py`: `exception_states` (orphans: the rules took the part away or another exception left
  it out), part names by role (also for parts that are gone), `setting_text`/`describe` and `exception_notes`
  ("Made differently from the rule: …", "⚠ Exception not applied: …") used by the drilling notes, the drawing sheet
  and `checks.check` (`exception_orphan`, `exception_blocked`).
- Glass doors: the frame parts are boards; the 4 mm pane is a fitting (`<door>::glass`, see-through in FreeCAD,
  drawn in the views and the pictorial, in STEP) and a hardware line per size (`glass_pane_4_<w>x<h>`).
- `services/overrides.py`: the API for O2 and the command layer — `editable_parts`, `part_kind`, `adjustable`,
  `change` (several at once, all or nothing; a value equal to the rule removes the exception; refused with the
  reason when blocked, when another exception would stop applying, on a new drilling issue or a new part overlap),
  `set_value`, `reset`, `exceptions`, `orphans`, `summary`.
- CAD: `cabinets.change_parts` validates with the service and rebuilds the cabinet in one transaction
  ("Change part", "Reset part to the rule", "Remove part exception"; holes, fittings and worktops in the same step);
  `LocalCad.change_parts`; panel task `part_change` through the command `part_change` (`api/commands/parts.py`
  also has `part_adjustable`, `part_exceptions`, `part_reset`; the cabinet schema's `overrides` is a list of
  `{role, key, value}`). JSON: `parameters.overrides` only when there are some (`$defs/part_exception`).
- UI: `ui/exceptions_box.py` above the form lists the selected cabinet's exceptions with "Back to the rule" /
  "Remove" (one Undo step each, refused while the form has unapplied edits) and, since O2, "This part" and the
  "✎ Mark in 3D" switch; `CabinetForm` keeps the exceptions through every edit and template, a new cabinet starts
  without.

## Click to adjust (stage O2)

Clicking a part opens "This part" (Bu parça) with the actions of its kind.

- `services/part_editor.py` (pure Python) decides what the page offers: `target(cabinet, clicked_role)` maps a
  clicked object to its part (`shelf_02::drilled` → the shelf, a frame part → its door, `<role>::handle` → that door
  or drawer front with the handle in focus; legs have none); `describe(cabinet, roles, elevation, focus)` returns a
  `PartPage` of `Setting`s built from `services.overrides.adjustable` — merged over several parts (the same kind:
  every setting, "various" when they differ, ▲/▼ for all; mixed kinds: the common board settings), each with its
  value and the rule's value in words, the ▲/▼ step (`SHELF_STEP` 32 mm, `HANDLE_STEP` 10 mm), range, anchor and
  the state of its exceptions; `step_changes` (▲/▼ as a change list), `reset_changes` (back to the rule, with the
  name of the Undo step), `capture(cabinet, edits)` (native edits → `Capture`s with `Proposal`s already checked by
  `overrides.change`, or the reason they cannot be kept).
- `services/overrides.marked_roles(cabinet, elevation)`: the built parts with an applied exception (a door's marks
  all its parts). `services/cutlist.exception_marks` / `is_marked` mark cut-list rows (by production ID, so grouped
  rows too). Drawings: `ui/drawings.paint_exception_marks` (a drawn ✎ badge per visible part or door, a legend);
  the report's cut list gets a ✎ column; all only when a cabinet has applied exceptions, so other outputs are
  unchanged.
- CAD: `cad/marks.py` — tree labels end in " ✎" (set by `_synchronize` inside the change's transaction, only the
  mark is ever added or taken away), a view-only orange outline (`LineColor`/`LineWidth`; only outlines Freeniture drew
  are reset; `cabinets.show_marks`, the panel's "✎ Mark in 3D" switch, preference `mark_exceptions`) and
  `native_edits(root, spec)`: boards whose position or size differs from the settings (expression cleared in
  FreeCAD), another `PanelMaterial`, a rotation, a handle moved (its `Placement`) or deleted. `inspect_cabinet`
  reports them as `native_edits` instead of failing (missing or extra parts still fail);
  `cabinets.rebuild_cabinet` builds the cabinet again by its settings ("Rebuild cabinet by its rules", one step).
- Panel: `ui/part_page.py` — `PartPageView` (the page; it emits `change_requested(changes, title)` and
  `step_requested(key, direction)`, the controller runs them through `run_task("part_change")` → command
  `part_change` → `LocalCad.change_parts`, one transaction; a refusal comes back on the page's status line) and
  `NativeEditsBox` ("Changed in FreeCAD itself": a button per proposal, "Put it back by the rule" → task `rebuild`
  → command `cabinet_rebuild`, "Not now"). `MobilyaApp` stacks the page over the cabinet steps
  (`cabinet_stack`), shows the hint row with "Choose a part" (a menu of every shelf, door, drawer front and board,
  "All shelves" first), refreshes the page after every result (Undo included) and remembers moves FreeCAD put back
  by itself (`note_native_move`, from the document observer's `Placement` events; forgotten on Undo/Redo).
- Workbench: the selection observer debounces a selection (40 ms), resolves a 3D click (the cabinet's `App::Part`
  with the board in its sub-element path) with `getSubObject`, and calls `select_parts(owner, roles)`; the cabinet
  itself closes the page. After a change `select_in_view` selects the page's parts again (their drilled cuts are
  made anew) with the observer muted. `PanelMaterial` is watched like the sizes.
- Commands: `part_describe` (read: the page as JSON, also for clicked objects such as `door_1::handle`),
  `part_step` (model: ▲/▼ for several parts, one step), `part_native_edits` (read: edits and checked proposals),
  `cabinet_rebuild` (model, one step).

## Solid-wood follow-ups (stage D+)

- `domain/solid/hull.py`: convex polyhedra (`Poly`: corners and outward faces) with volume, containment, clipping
  by planes (`intersect`, `intersection_volume`) and the 3D separating-axis test (`penetration`). `geometry.overlap`
  and `contains` use it whenever a `Poly` is involved (the older primitives keep their slab tests, so older pieces
  are checked exactly as before). `removed_volume(body, cuts)` gives the exact wood a part loses when its cuts open
  on a sloped face or meet; `SolidPart.correction` carries the difference to the older formula (0 for older parts).
- Per-part exceptions on the O1 layer: `SolidFurniture.overrides` (native `Overrides`, JSON `parameters.overrides`
  only when used) normalised by `domain/solid/exceptions.py` (`solid_override_keys(role)`: `species` for every part,
  `length_offset` for legs, `height`/`thickness` for aprons and seat rails, plus `elevation`/`deleted` for
  stretchers, `deleted` for slats and middle back rails). The builders apply them while making the rails
  (`adjusted_rails`: the rules' limits, the 40 mm gap to the aprons, every leg keeping a stretcher, a trial of the
  joints) before the joints are cut; what cannot be applied is logged in `Assembly.blocked`. `exception_states`,
  `describe`, `exception_notes` (drawing notes, report). `SolidPart.species` reaches the stock rows, the weight
  (`checks.weight(spec, species, others)`, `Catalog.woods(spec)`), the colours and the `WoodSpecies` tag. Service:
  `services/solid_overrides.py` (the O1 API). The `part_*` commands serve cabinets and pieces (`_Target`); CAD:
  `cad/solid/pieces.change_parts` (one transaction "Change part"…), `LocalCad.change_solid_parts`, panel task
  `solid_part_change`. `pieces.upgrade_pieces` renames the roles of older files once (the lowest of several chair
  back rails is now always `back_rail_bottom`). Signatures and the project JSON leave the D+ fields out while they
  hold their defaults (`model.LATER_DEFAULTS`, `plain_parameters`), so older files stay fresh and exports unchanged.
- Joints: `joints.make_joint(end, length, style, far, mitre)`; `Joint.style` "mitred" (`mitre_partners`,
  `mitre_line`, `mitre_length`: only where the blind tenons are stopped short by each other and the outer wall and
  the 0.8 depth share allow), "through", "wedged" (straight + flared convex pieces; kerf cuts; `JointExtra` wedges),
  "tusk" (a visible projection, the key hole, a `JointExtra` key). `model.cut_joints` is the one joint cutter of
  every builder; `rail_part`, `joint_extras` (wedges and keys as parts `wedge_<rail>_<leg>_<k>`, `key_<rail>_<leg>`,
  production numbers `W…`/`K…`), `exact`. Checks: tenons in `Poly` mortises, mitred tips `MITRE_GAP` apart (the
  shared cavity is not a collision), wedges and keys inside their holes (`extra_fit`), part collisions net of cuts.
- `domain/solid/trestle.py`: kind `trestle` (feet, posts, bearers as `Prism`/members, the middle stretcher,
  slotted screw holes from the top planks' movement — `screw_points` with `species.design_movement`, the check
  `slot_needs` with the catalogue's woods — sag/slenderness/tipping); `chair.py` arms (`_Arm`, `arm_ends`,
  seat notches, the back zone above the arms); splayed legs in `model.py` (`splay_x`, `splay_y`, `lean(z)`,
  `splayed_leg` as sheared convex pieces, `_Rail.slope/ref/at(z)` for angled shoulders, `saw_angles`, feet in
  `checks._feet`; the exceptions change the upright rails and `_splayed_rails` then moves every rail to the legs at
  its own height).
- `domain/solid/boards.py`: the cutting plan for rough boards (three-stage guillotine: crosscut, rip, cut to
  length; the workshop's boards first, then boards to buy chosen by length in 500 mm steps), `services/board_plan.py`
  (settings, JSON data), `ui/board_pdf.py` (the cutting sheet), commands `solid_board_plan`, `export_board_plan_pdf`.
- UI: `ui/part_editor.py` (generic editor over `Adjustable`; reusable by O2) and `ExceptionsBox` on the solid page;
  the form's joint styles, trestle fields, arms and splay; the joint detail draws mitres, through, wedged and keyed
  tenons and angled shoulders; `pictorial` orders convex solids that only touch at a slope by their separating plane.

## Catalogues and units (stage F)

- `domain/suppliers.py`: `HingeSystem` (cup Ø and depth, boring distance per angle or the maker's **overlay rule**
  `arms` (fit → base) with `boring_range`, cup `fixing` pattern (spacing, offset away from the edge) and
  `fixing_hole`, `plate_holes` relative to the hinge height and the front edge, `plate_hole`, `inset_back`,
  `door_thickness`, `articles` per fit/angle/push, `plates` with their distance D) and `RunnerSystem` (`mount`
  side/under, `lengths`, `depth_extra`, `play` — outside width of a side-mounted box or inside width of a concealed
  one —, `box_length`, `setback`, `carcass_holes`/`drawer_holes` per length, `hole_height`, `rear_hole`,
  `bottom_recess`, `max_side`, `load`, `articles`), each with `Source`s (document, edition, URL, pages).
  `hinge_setting` picks the smallest plate distance D whose boring distance B = overlay − base + D is in range (a
  problem is reported, never hidden). `Library` files (`format: mobilya-hardware-library`) are read strictly
  (unknown fields, doubled keys refused); the shipped ones are `data/hardware/{blum,hettich,grass,samet}.json`.
- `domain/cabinet.py`: `hinge_system` / `runner_system` (native `HingeSystem`/`RunnerSystem`, kind `system`: compact
  JSON; `None`/"" = generic). A bare shipped key is expanded on construction; the cabinet keeps its **copy**, so a
  file drills the same everywhere and after library updates (`suppliers.newer` tells when the library differs).
  Runners: `slide_clearance` and `drawer_slide_length_resolved` follow the system; concealed runners build the box
  walls on the runners and the bottom between the four walls `bottom_recess` up; refusals with the system's name
  (`_check_runner`), the hinge angle may be one of the system's (Blum 105°).
- `domain/drilling`: `hinge_geometry(cabinet)` (cached) gives cup, edge distance, fixing and plate holes —
  `_hinges` drills them (`hinge_fixing` holes), `_hinge_system_issues` reports overlay, door thickness and missing
  articles; `_runner_patterns` gives carcass/partition/drawer screw positions (generic, side-mounted with the
  catalogue's pattern or Freeniture's behind the setback, concealed only with a sourced height), `slide_rear` holes.
  Without a system every hole is exactly as before.
- `domain/hardware.py`: `_system_hinges` / `_system_runners` list articles with price keys `brand:code`
  (`suppliers.article_key`), plates chosen by the rule, screws; `_hinge_system_notes`, `_system_door_note`,
  `_runner_notes` say what comes from which catalogue and what to check.
- `services/materials.py`: `Catalog.hinges/runners` (shipped + the user's own; `own_systems` are stored in
  `materials.local.json` as `hinge_systems`/`runner_systems`, like the appliances), `with_system`, `without_system`.
  Material libraries `data/material_libraries/{tr,eu}.json` (`MaterialLibrary`, never prices); `load_catalog(…,
  libraries)` adds the chosen ones between the shipped sheets and the user's file; `SheetMaterial` gained
  `brand/kind/product/source` (written only when set).
- `services/hardware_library.py`: `rows`, `import_library` (added / replaced only with `replace_existing` /
  conflicts left / unchanged), `library_of`, `write_library` (exclusive), `choose` (only the systems change; the
  domain refuses the rest), `catalogue_keys` for the translation test.
- `mobilya/units.py`: `set_unit` (mm, in, in_dec), `size`/`sizes` (in mm exactly `format(value, spec)`, so mm output
  is byte-identical; inches to 1/32 or 0.001 with ″), `number` (CSV), `header`, `mm_suffix`, `parse` (mm, cm, m,
  in, fractions, feet+inches; a fraction is always inches), `step`. `i18n.tr` drops a template's " mm" after an
  inch value. Applied in the panel (`NumberBox.use_length_unit`, size fields only), the cut list table and CSV
  (generic: decimal inches + `length_unit` column; Excel: headers with "(in)"; the optimiser profile stays mm),
  labels, drawings and the drawing PDF, the room drawings and PDF, the report and the cost lines. The drilling plan,
  hole lists, DXF, G-code, sheet pages, JSON and TechDraw stay mm.
- API (`api/commands/hardware.py`): `hardware_list`, `hardware_describe`, `hardware_choose` (one cabinet or all,
  `change_units` with the transaction "Change hardware"), `hardware_import`, `hardware_export`,
  `material_libraries`; the session loads the user's chosen material libraries.
- UI: `CabinetForm` (hinge system in step Doors, runner system in step Drawers, notes with article, boring distance
  and plate, angles of the chosen hinge; `set_systems`, `system_value` keeps the cabinet's copy, a foreign system is
  kept "from the file"), `ui/catalogue_dialog.py` (units, material libraries, hardware library with import/export/
  remove, defaults, the project), `MobilyaApp.open_catalogues/apply_catalogue_choices/choose_hardware_for_project/
  set_catalog`, command `Mobilya_Catalogues`, `workbench.rebuild()` for a new unit. Preferences: `unit`,
  `material_libraries`, `hinge_system`, `runner_system`.

## Bound parts (stage BP1)

Boards whose size and place come from the faces around them ("bağlı parça").

- `domain/bound/spec.py`: `FaceRef(object, role, side)` (a side ±x/±y/±z in the object's own frame; or a free plane,
  point + normal), `Anchor(face, gap)`, `Span(first, second | size + sense)`, `Layout(mode, start, end, align, count,
  step, distances)` (modes `face`, `spread`, `step`, `step_centred`, `distances`), `BoundPart` (role `bound_<n>`,
  label, thickness, a copy of its `PanelModel`, bands per edge face, grain, good face); refusals in the dataclasses;
  `native_values`/`from_native` (the FreeCAD properties), JSON, `with_faces` (renamed objects). The board's faces are
  named `a1 a2 b1 b2 t1 t2` (edge bands now, joint rules in BP3).
- `domain/bound/geometry.py`: `Frame` (origin + turn about Z), `Lin` (a value and the linear FreeCAD expression that
  computes it), `Box` (a part as an axis-parallel box in its frame with the native expressions of its corners),
  `Plane`.
- `domain/bound/scene.py`: `scene_of(project)` — every referenceable part of a project: cabinet boards by stable
  role (O1 exceptions applied), the room's walls (each in its own frame), floor, ceiling and openings, solid-wood
  parts (bounding boxes), other bound parts' copies; readable face names ("Dolap 1 ▸ Sol Yan ▸ iç yüz");
  `candidate_faces`.
- `domain/bound/solver.py`: `solve` — host frame = the frame of the first face's box; every face as a plane of it
  (`plane_in`; faces not square to it are BP4's `Slant`s); the three directions across each other; spans and the copies of
  every mode (overlap and fit refused); orphans from `Memory` (the last planes); overlap warnings. `solve_all` in
  dependency order (`order`, cycles refused), `nearest_faces` (six directions around a point, for BP2's click).
  `board.py`: `Board` — length/width/thickness, the cut list's edges `L1 L2 W1 W2` on the board's faces, bands, grain.
  Quality round (October 2026): `against_faces` (faces lying against a face the part is bound to, AGAINST 10 mm) make
  the other long edge L1; `good_face` finds the good face from where the board is (the part's own `reference` or a
  panel model's "near" still decide); `Board.reference_face` is what the CNC outline, the band sides and the cam
  housings use. The solver refuses boards under `MIN_SAW` (10 mm, finished or to saw), warns about a thickness that is
  not the panel model's and about spread/step faces looking away from the space, keeps an orphan whose placing face is
  gone in its object's frame (not the room's), and names the bound part that cannot be built in a chain. The joint
  planner: soft issues (`skipped`, `pin_moved`) make a joint try its shifts (`_new_soft`), shifts move connectors
  towards the middle (`EDGE_MARGIN` 22.5 mm), short cam-lock joints share a middle dowel (`_cam_dowels`), no pins
  behind the board below, `CONFIRMAT_MAX` 25 mm, cleats in a corner stop `WALL_CLEAT` short (`_finish_cleats`),
  `placing_of(solution, scene)` calls a board across the depth a back only at a cabinet's rear or in grooves.
- `domain/bound/panel_models.py`: `PanelModel`, the catalogue's defaults (`catalogue_models` from the sheets), the
  workshop's own (`merged`, strict files `mobilya-panel-models`, `import_models` never replacing silently).
- CAD (`cad/bound.py`): an `App::Part` (`FurnitureKind="bound_part"`, `ProductionNumber`, counter
  `MobilyaNextBoundNumber`) with a proxy-less parameter object (the specification as native properties; Freeniture's
  `BoundState`, `BoundProblems`, `BoundOrphans`, `LastPlanes`, `BoardFaces`) and one `Part::Box` per copy. The
  container's `Placement` is bound by expression to the host's; the boards' `Placement.Base` and sizes are the
  solver's `Lin` expressions over the referenced boards, the placements of other objects and the parameter
  object's gaps/thickness/step, so native edits are followed at the recompute. `document_ops.transaction` calls
  `release` (expressions → values) when any Freeniture change starts and `sync` (solve in order, rebuild, bind again,
  check every board) before it is committed: a cabinet, room or bound-part change carries its bound parts along in
  its one Undo step. `check` refuses before any transaction; `inspect` (in `inspect_project` as `bound`) reports
  states, orphans, warnings, real sizes and staleness. Transactions "Create/Change/Delete bound part", "Update bound
  parts". STEP and the project TechDraw page include the boards. `project.export_step` writes every shown shape at its
  global placement (copies in a hidden throw-away document), so cabinets, pieces and bound parts stand in STEP where
  they stand in the room.
- Services (`services/bound.py`): `rows` (cut list, `<project>-B<n>-<copy>`), `face_jobs` (CNC outline of the good
  face), `export_data`/`imported` (project JSON `bound_parts`, faces named by production unit), `describe_solution`,
  the panel model library (`panel_models.json` in the user data folder). `services/project.analyze(bound=)` puts them
  into the cut list, nesting, cost; `services/labour` adds a quote line and work per bound part; the report a table.
- API (`api/commands/bound.py`): `bound_create`, `bound_update`, `bound_delete`, `bound_rebuild` (one Undo step,
  dry runs that solve against the project), `bound_describe`, `bound_faces`, `bound_nearest`, `panel_model_list/save/
  delete/import/export`; `project_describe` and `checks_run` list the bound parts.
- UI (`ui/bound_panel.py`): `BoundController` — the fourth furniture type "Bound part" with its page (list with
  states, the faces as object ▸ part ▸ side lists, placing, directions, panel model, edges and grain, the board as text
  while typing, add/apply/delete/update through `run_task` → `api/panel.py`); a click on a board selects its part
  (`workbench`).

### Bound parts by clicking (stage BP2)

- `domain/bound/pick.py` (pure Python): `face_at(scene, point, owner, role)` — the face under a picked point (within
  1 mm of its plane and over it; the clicked part wins where faces meet; a point in a hole takes the clicked part's
  nearest face) as a `Hit`. `space_at(scene, hit)` steps 1 mm off the face (through a door or drawer front: behind
  it) and `space_around` finds a `Bound` in each of the six directions of the clicked box's frame: the nearest face
  looking into the space (`nearest_faces`, fronts left out) or, nearer still or where none looks in, the plane of an
  edge of the parts around it (the parts found, the clicked part, any part the point lies inside: a niche's wall);
  distances from the clicked point. `propose(space, kind, placing, count, align, gap, thickness, panel, label, on,
  role)` makes a `BoundPart`: kind `shelf` / `partition` / `divider` = thickness along z / x / y of that frame,
  directions a and b between the space's bounds (a side open: a fixed `OPEN_SIZE`), placing `spread` (copies with
  equal gaps), `face` (the clicked face when it is parallel to the board, else the face below/left/front, alignment
  from whether it looks into the space) or `auto`. `marks(scene, solution, space, proposal)` → `Marks`: the
  referenced faces as world rectangles around the boards (`FaceMark` slot, tone, corners, name · gap) and the boards
  (`BoardMark`, 8 world corners); `centre_of`, `kind_of` for editing a part in its own space.
- `ui/bound_click.py`: `BoundClicks` (`bound.clicks`) and its `ClickBox` at the top of the bound part form (inside
  its scroll area). The form stays the single source of truth: a proposal is loaded with
  `BoundController.show_proposal(spec)` (`_load_selected(proposal)`), the box's count, alignment, gap and thickness
  write the form's own fields; Add/Apply are BP1's (`bound_create`/`bound_update`). Modes: idle (a hint), proposal
  (a clicked space), part (a bound part selected: its buttons apply at once — orientation and placing re-propose it
  in the space around its first copy, keeping its role, label, panel model, bands and grain; refused while the form
  has unapplied changes). `view_clicked(picks, click)` routes a click (pick mode → the face; a bound board → its page
  and all its copies selected; another face → a new space). Pick mode: `AnchorPicker.pick_requested` (⌖) arms it;
  an application event filter takes Esc (`ShortcutOverride` accepted, so no FreeCAD shortcut swallows it). The box
  follows every form change (`BoundController._changed` → `form_changed`): `_sync` and `draw` (marks through
  `app.view_hooks["bound_preview"]`; FreeCAD's selection through `view_hooks["bound_select"]`). Simple page: the
  form's face sections closed (open with **Show all settings**, a header click or Alt+1…5).
- `ui/bound_view.py` (FreeCAD GUI): `show(document, marks)` puts one unpickable `SoSeparator` (`MobilyaBoundMarks`)
  under the 3D view's scene graph — see-through coloured quads with `SoText2` names, the boards see-through (a
  proposal) or outlined (editing), a dot at the click — replaced on every call, removed with `None`; never a document
  object (no Undo step, nothing saved).
- `ui/workbench.py`: the selection observer keeps the last click (object, sub-element, picked point) and hands every
  click to `bound.clicks.view_clicked` while the bound part page is shown; `select_objects` selects (or clears)
  without being taken as a click; the view hooks.
- **Face to face (November 2026).** `domain/bound/spec.py`: `FaceRef.turn = (edge, angle)` — a face turned about one
  of its edges (text `Cabinet001/bottom/+z/-y@15`, JSON `turn: {edge, angle}`); `scene.turned_box` resolves it as a
  plane box (group `TURNED`, `plane_box` frames) whose point on the edge keeps the part's native terms; a board placed
  on it is hosted by no object (`Host("")`, frozen origin: its container stands still, its expressions follow).
  `angled._direction` runs a direction from its first face towards its second whichever way they look (a face flush
  with an end, seen from a tilted frame). `domain/bound/relation.py`: `relate(..., gap)` (an end may meet a face at
  up to `MAX_EDGE_ANGLE`), `bindings` (the face card's rows: word, state bound/free/point/thickness/copies, short and
  full label, value, against/flush), `release` (an end free with its present size; x1 ↔ x2 swap their bands, joint
  rules and corners), `set_value`, `hinges`, `turn`. `pick.py`: `face_rect`, `board_face_rect`, `hover_marks`;
  `marks` draws a face at an angle to the board's frame by its own rectangle.
  `ui/bound_faces.py`: `FaceCard` (signals only) under the click box's big button; `BoundClicks` does what it asks
  (`bind_face`, `free_face`, `set_face_value`, `turn_face`, `joint_face`, `mark_face` → `_apply_spec`: a part at once,
  one Undo step; a proposal in the form). A click on the selected part's own board starts binding that face
  (`_own_face_click`). `hovered(point, owner, role)` → `_hover_for` answers per state (idle: the board a click would
  make; a face waiting: the board bound there or the reason, tone `refused`; the edited board: the face a click picks)
  through `view_hooks["bound_hover"]` (`bound_view.show_hover`, node `MobilyaBoundHover`). `ui/bound_hover.py` (FreeCAD
  GUI): `track(document, target)` — a `SoLocation2Event` callback, at most one `getObjectInfo` per 60 ms
  (`view_hooks["bound_hover_track"]`, started and stopped by `BoundClicks._track` with the page).
- **A back for a frame of bound boards (November 2026).** `domain/bound/backs.py`: `opening_at(scene, hit)` — a
  clicked face that is no board, the space in front of it closed by four boards (faces looking in) whose rear edges
  reach it → `Opening` (inner faces, outermost faces each way, the rear edge plane); `propose_back(opening, kind)`
  for the cabinets' `surface` / `groove` / `rabbet` (−7 mm into the four inner faces, 18 mm set back or flush);
  `back_type(spec, scene)` reads it back (placing face an edge of a board); `opening_of` / `retype` find the opening
  again in front of the back. `joints._groove`: a groove that runs out of the other board's edge by at most half its
  play is a `back_rabbet`. `BoundClicks.add_back` makes it on the click (one Undo step); `set_back_type` and the
  `back_type` choice (preference `bound_back_type`) on a back's page; the hover offers it.
- **Roles and overlaps (November 2026).** `joints.closes_carcass` / `placing_of` → "carcass" for a lying board that a
  part its ends are bound to does not reach past both ways (bottom, top: the set's partition rule, never shelf
  pins). `solver._overlaps` skips intended reach (anchors with a negative gap, halving/tab rules) and keeps
  `Solution.overlaps` (boards only, not the room); `relation.fit` rebinds the ends that run into a board,
  `overlap_text` says it. `pick.default_placing`: "face" only on a face that is no board. `backs._framed` looks past
  shelves and partitions inside the carcass. The panel: a click on a reference volume face sets the kind and
  name (`VOLUME_NAMES`); a large face of another bound board proposes into its space (its edge, the list or the
  tree opens it); proposals are fitted, changes that add an overlap are refused (`_overlap`, `_apply_now`,
  `BoundController._refused_overlap`), ⇲ Fit; `unique_label`, the ⧉ list mark, `board_panel` / `part_panel`
  (a new board never takes the shown part's panel model).
- `api/commands/bound.py`: `bound_space` (read) — what the click does, for scripts: the face, the space's bounds
  and lines, a proposed spec ready for `bound_create` with its board (or the problem).
- Teaching: `services/lesson_bound.py` registers "Bound part: a shelf in a niche" (order 65, imported by
  `lesson_book`), `lesson_box.panel_state` reads `bound.space` / `bound.kind` / `bound.armed`; tips `bound_space`,
  `bound_align` with their drawings (and `bound_shelf`, `bound_copies`, `bound_follow` for the lesson);
  `access.primary_button` / `visible_sections` know the bound part page (Ctrl+Enter, Alt+1…5).

## Teaching and accessibility (stage G)

- `services/lessons.py` (pure Python): `Lesson` (key, title, summary, `Step`s, the panel page it starts on, an order),
  `Step` (English text and expert detail, a picture key, a target control, a `check(context) -> bool`, `lasting`
  for model state), `register` / `lessons()` (a later stage adds its own lessons, e.g. bound parts), `LessonRun`
  (current step, Next/Back, `resume_at`: the first lasting step no longer done), `Progress` (JSON in the
  preferences), check helpers (`has_cabinet(**where)`, `has_solid`, `has_room`, `has_exception`,
  `no_finding(codes)`, `panel_is/in/test`, `exported(message)`, `all_of`, `any_of`). A `Context` gives
  `project()` (`project_describe` of the lesson's own document), `read(command)` (any read command of the API,
  e.g. `checks_run`), `panel(key)` (the panel's state: mode, open tab, form values, "This part", unit, CNC formats)
  and `exported(message)` (an export finished with that message since the step began).
- `services/lesson_book.py`: the six shipped lessons (first cabinet; doors, drawers and one part; kitchen; workshop
  outputs; solid-wood table; supplier hinges and inches; BP2 adds a seventh, `lesson_bound.py`), targets written as attribute paths of `MobilyaApp`
  (`form.fields[width]`, `solid.type_choice=room`, `tab:cutlist_tab`).
- `ui/lesson_box.py`: `LessonController` (`app.lessons`, created by `MobilyaApp._teaching`) adds the lesson box at
  the top of the panel (its words scroll, the header and Back / Leave / Next always show), "🎓 Lessons" under the
  help boxes of the cabinet and solid-wood forms, the `LessonList` dialog and the orange `Highlight` over the
  target (`resolve` → `locate`: a closed step's header or the tab to open first; only the visible part, scrolled
  into view once). A 0.4 s timer asks the step's check; model reads are cached until the next `operation_done`.
  `PanelContext` reads through `Session(app.cad, lesson document).execute(...)`. A lesson starts with
  `new_project` (a document of its own, activated in FreeCAD), leaving saves it with the panel's save task into
  `<user data>/Freeniture/lessons/<key>.FCStd` (a free name, or in place) and shows the user's document again;
  resuming activates or opens it. The running lesson is module state (`_RUN`), so a panel rebuilt for a new
  language or unit carries on; the old controller goes quiet when its panel is destroyed.
- `ui/tip_drawings.py`: 40 drawings (41 names, five of them BP2's bound part drawings) painted with QPainter on a 240 × 140 logical canvas (`Canvas`: boards, dimension
  lines, holes, grain, floor), colours from the palette they are shown with plus two accents for light and dark
  themes, every number from `domain.cabinet` / `domain.drilling`; `render`, `themed_palette` for tests and guides.
- `ui/tips.py`: `Tip` (drawing, plain sentence, expert detail with values from the domain), `FIELD_TIPS` (help keys
  of the cabinet form → tip; `connector:minifix`/`connector:confirmat` per button), `PART_TIPS` ("This part":
  bands, grain, shelf height); `attach` sets a dynamic property and one event filter that replaces the text tooltip
  by `TipPopup` (a `Qt.ToolTip` window: drawing, sentence, expert line hidden in simple mode). Tips are attached
  through the forms' existing `_help_of` maps and `PartPageView.built`, so no form line changed.
- `ui/access.py`: shortcuts on the panel (`WidgetWithChildrenShortcut`: Ctrl+Enter the main button, Alt+1…9 a step,
  Ctrl+F1 the tip; none taken from FreeCAD, checked in FreeCAD), `tab_order` (header, fields, "Next step" of each
  step), accessible names for sign-only buttons (`name_buttons`, `name_part_page`), text size (`scaled` multiplies
  the point sizes of Freeniture's style sheet; preference `text_scale`; command `Mobilya_TextSize`).
- `MobilyaApp.exported(message, result)`: emitted by `_offline_export` after every successful export (lesson checks).

## Joints of the bound parts (stage BP3)

A joint rule per face of a bound part, holes in both boards.

- `domain/bound/rules.py`: `JointRule(kind, end, spacing, line, steps, play)` (kinds none, minifix, dowel, confirmat,
  shelf_pins, groove, glue, wall_cleat, wall_bracket; the defaults are the cabinets' numbers), `JointSet` (the rule of
  a lying board, a partition, a back, and of faces against a wall; `DEFAULT_SETS` ship, the workshop's own in
  `joint_sets.json`, strict files `mobilya-joint-sets`, `import_sets` never replacing silently) and `Joints` (a copy of
  the set, a rule for all faces, per-face exceptions; native `JointSet` JSON and `JointRules` lines `all=…`, `a1=…`).
  `BoundPart.joints` (None: no joints; older parts and their JSON unchanged).
- `domain/bound/joints.py`: `plan_joints(scene, solutions, cabinets)` — every face of every copy (in dependency order)
  is jointed to the referenced face it meets (from the solver's memory planes: same plane, facing, within the joint's
  play; reaching into it for a groove); the rule comes from the face, all faces, or the set by `placing_of` (shelf,
  partition, back; a room face takes the set's wall rule; the set never drills a back panel). The kinds build holes
  the way `drilling` does (cam housing on the hidden face 34 mm in, channel, bolt and the dowel beside it; dowels;
  confirmat through the other board, refused when a scene box covers the screw heads; pins in the other board's 32 mm
  rows — a cabinet upright's own rows — with adjustment holes kept inside the free zone; grooves; wall fixings as
  counts only). The other board's holes are made in host axes and mapped into its own frame. Every proposal is checked
  with the holes already in both boards (`drilling.drilling_plan(cabinet, z, extra)` for cabinets, `checked_plan` for
  bound boards: new blocking issues collision / meet / outside / groove_clash) and by `_crosses` (holes from different
  faces meeting inside a board); connector joints try `SHIFTS` along the joint. `JointPlan`: holes and grooves per
  (owner, role), `FaceJoint`s (state made / none / free / unused / refused with the reason), counts → `items`
  (HardwareItems with the cabinets' keys), `messages`, `signature`; `refusal(before, after, key)` for a part being
  made or changed.
- `domain/drilling`: `drilling_plan(cabinet, elevation, extra=())` — the raw plan is cached once (`_raw_plan`) and
  checked with the extras first (an adjustment pin yields to them, a shelf pin moves a pitch); `extra=()` is exactly
  the old plan. `checked_plan`, `hole_data`/`hole_from_data`, `model_extra`/`model_plan` (an inspected cabinet with
  `joint_holes`/`joint_grooves`). `joint_positions(kind, length, end, spacing)`.
- Services (`services/bound_joints.py`): `plan_project(project, replaced)` (solve every bound part, add their boxes to
  the scene, plan), `check_part` (the CAD layer's and the commands' refusal), `attach` (cabinets get `joint_holes`,
  bound parts `joints` with faces, holes per copy, items, problems, signature → `stale`), `drilled` (bound parts as
  `drilling_export.DrilledBound` entries, `Boards` with `_BoundPart` copies whose `banded_sides` the CNC uses), the
  rule set library. `cutlist.from_model`, `labour`, `project_json`, `report` read cabinets through `model_plan`;
  `services/bound.rows` counts the holes, `face_jobs` leaves drilled copies to their entries; `project.analyze` adds
  the joints' hardware and notes.
- CAD (`cad/bound_joints.py`): `bound.sync` plans after building the boards (`_joints`) and `apply`s: cabinets keep
  `JointHoles` on their `App::Part` (`holes.apply_holes`/`status` read it; cuts rebuilt only when it changes), every
  drilled copy gets `Part::Feature` tools (one per joint face, `Placement.Base` bound to the box corner by expression,
  so a natively widened cabinet takes the end holes along), a `Part::MultiFuse` when several, and a shown
  `Part::Cut` (`HoleSignature`: rebuilt only when its holes change); `JointSignature` on the parameter object.
  `bound.boards` leaves the hole objects out, `export_objects` exports the cuts, `delete_bound` removes them first,
  `check` refuses through `check_part` before any transaction. `cabinets.inspect_project` plans the joints of a
  project with joint rules (`attach`), so every output reads them; documents without joints get nothing new.
- API (`api/commands/bound_joints.py`): `bound_joints_set`, `bound_joints_reset`, `bound_joints`, `joint_set_list/
  save/delete/import/export`; `bound_create`/`bound_update` take `spec.joints` (a set key resolved to a copy) and
  refuse like the CAD layer; `exports._drilled` adds the cabinets' extras and the drilled bound parts.
- UI (`ui/bound_joints.py`): `JointSection` — step 4 of the bound part page (rule set, all faces, a rule per face
  with the faces in words, what each face meets and gets planned while typing, `JointDrawing`); hooked into
  `bound_panel` by a few lines; `MobilyaApp.show_drilling` shows the edited bound part on the Holes tab; the project's
  drilling PDF and CNC export include the bound parts.

## Bound parts between faces at an angle (stage BP4)

Trapezoids, triangles, bevels and mitres: a board whose end stands against a face at an angle (a sloped attic ceiling,
an angled wall, a board turned to the host).

- `domain/bound/geometry.py`: `Frame.tilt` (a turn about the frame's own x after the turn about Z; 0 for everything
  Freeniture builds, and then the BP1 arithmetic exactly), `Slant(normal, offset)` — a referenced face not square to the
  host (`plane_in` returns it instead of refusing).
- `domain/bound/outline.py`: `Half` (a half-space `normal · p ≥ offset` with a `Lin` offset and a face tag), `build`
  (the convex solid of the half-spaces: corners by every three planes, each corner's `Lin` from the plane offsets with
  the constant normals, faces named by their half-space, `OpenBoard`/`EmptyBoard`), `Shape` (the solid as data
  relative to its box: projections, face outlines, true edge lengths, bevels), `offcuts` (one convex piece per face
  that cuts the box, the box 1 mm larger all round), `kind` (rectangle, trapezoid, triangle, quadrilateral, polygon).
- `domain/bound/angled.py`: `build` — the thickness as in BP1 (`solver._bases`), the directions as half-spaces (a square
  face keeps its BP1 sense; a face at an angle on the side it looks to, its gap along its normal; a fixed size from a
  face at an angle is the box's size in that direction; `point`: up to where the other faces meet), the axes of the
  directions (a square face fixes its direction's; faces flatter than 5° to the board refused), one solid per copy,
  corners `square` (a square end at the nearest point, clear of the face) and `bisector` (the plane through the inner
  and outer lines of the two boards; the other bound part's copy is cut too: `Solution.cuts`, applied by `solve_all`);
  a solid that fills its box is a plain box again. `Copy.outline` holds the solid; `low`/`high` are its box (`Lin`s).
- `domain/bound/shaped.py`: `ShapedBoard(board, shape)` — the outline on a large face (length × width), kind, text
  ("yamuk 1600/1000 × 600 × 18 mm"), true edge lengths and banded length, bevels, angles, notes; `inset` (the saw
  outline, bands taken off).
- `domain/room.py`: `Slope(wall, knee, angle | height + run)`, `Room.slopes` (left out of the JSON when empty),
  `slope_plane`, `ceiling_at`, `slope_reach`; openings above a slope refused. `scene.slope_boxes`: every slope as a box
  in a tilted frame whose `-z` face looks into the room (role `slope_<wall>`).
- CAD: `cad/room.py` cuts every wall and column by the slopes' half-spaces and shows each slope as a see-through plate;
  the wall volumes are checked against `sloped_volume` (the domain's convex solid). `cad/bound_joints.apply_bound`
  keeps a shaped copy's solid on its box (`BoardShape`) and cuts the offcuts with the joints' holes in one `Part::Cut`
  (`::shape` tool bound to the box's corner), checked against the true volume; `cad/bound.inspect` reports the
  outline and is `stale` when a fresh solve gives another solid.
- Joints (`domain/bound/joints.py`): a square edge of a shaped board joins along its true extent (`_Face.bounds`); an
  edge at an angle takes glue, a wall cleat or brackets along its true length, other rules are not used with the
  reason (`_shaped_face`); a hole that would come out of an angled edge is refused (an adjustment pin hole is left
  out) in the board and in a shaped board it joins (`_outside`, `_comes_out`).
- Outputs: `services/bound` (`shaped_of`, cut-list rows with `shape`, `outline`, `outline_bands`, `band_mm` and the
  note in the name; `face_outline` for the outline programs; `shape_notes`; JSON `shape`/`outline`/`edge_lengths`/
  `bevels`), `machining.view_job` asks a drilled shaped board for its face outline (`_BoundPart.face_outline`),
  `sheet_cnc` notes a shaped part (`LeftOut("shape")`), `ui/drawings.paint_sheet(outlines=)` and the labels draw the
  outline. Projects without faces at an angle are byte-identical (the new row fields are left
  out while they hold their defaults).
- API: `bound_create`/`bound_update` take `corners` and the sense `point`; `room_create`/`room_update` take `slopes`.
- UI: `ui/bound_shape.py` `ShapeBox` (outline drawing, a corner choice per end at an angle or against another bound
  part) hooked into `bound_panel` by a few lines; the room step's **Sloped ceiling (attic)** (`kitchen_panel`).

## Own templates of bound parts (stage BP5)

A design — a cabinet with its bound parts and their joints, or bound parts only in a box of faces — kept as the
workshop's own template and made again at other sizes.

- `domain/bound/templates.py`: `OwnTemplate` (key, name, description, category, host `cabinet` or `box`, the cabinets
  `TemplateCabinet` C1 (main) C2 … with their specifications and places relative to C1, the box `TemplateBox`, the
  bound parts `TemplatePart` P1 … in dependency order whose faces name slots — `C1/left/+x`, `P1/bound_1_01/-x`,
  `BOX/inside/-z` —, `Parameter`s with `Target`s: width, height and depth of C1 or BOX, and named ones on a part's
  `count`, `step`, `start_gap`, `end_gap`, each with its range; the picture `outline` and the `preview` text);
  `instantiate` (the values applied: C1's size, another cabinet keeps its size and moves with C1's right side, top or
  back when it stood there; the box's size; the parts' copies, steps and gaps), `rename`/`bind` (slots → objects, a
  bound part's boards renumbered `bound_1_01` → `bound_7_01`), the strict versioned file `mobilya-own-templates`
  (`library_data`, `read_library`) and `import_templates` (never replacing silently: conflicts, replace, copies).
- `domain/bound/scene.py`: `face_box` — a box of faces is an `Owner` of kind `box` with one `cavity` box `inside`
  (faces look in), its far sides the native `Length`/`Width`/`Height` of its `Part::Box`, so bound parts follow it in
  FreeCAD itself. `domain/bound/joints.py`: a face against a box of faces meets nothing to joint to.
- `services/own_templates.py`: `capture` (the selection — cabinets bring every bound part standing in them, bound parts
  every part they stand on — named by slots; a face outside refused with the reason or, `outside="box"`, turned into a
  face of a box of faces: the box takes the frame of one of the faces around it, the first frame in which everything
  comes out the same, and a part whose host frame changes keeps its banded edges by name; the template made again in a
  project of its own and compared board by board — world place and size, bands, grain — and joint by joint — state,
  holes, rule —, a face against a converted wall only noted), `build` (an instance placed in a copy of the project and
  solved with every joint planned and refused like `bound_joints.check_part`, before any transaction), `creation`
  (what the CAD layer builds), `outline`, `summary`, `describe`, the library in `<user data>/Freeniture/own_templates.json`
  (atomic, the previous file kept as `.bak`; save/rename/duplicate/delete/import/export).
- CAD: `cad/face_box.py` — a `Part::Box` with `FurnitureKind="face_box"` and `BoxNumber`, wireframe, no Python proxy;
  `inspect` (in `inspect_project` and `bound.project_of` as `face_boxes`, only when there are some), create/update/
  delete each one transaction ("Create/Change/Delete box of faces"), the bound parts following in the same step.
  `cad/own_templates.create` — one transaction "Create from own template": the cabinets (`cabinets._create`, worktops
  once), the box, then every bound part's container and parameter object with its number, its faces bound to the real
  objects; solved once inside the step so a part that comes out otherwise stops it (nothing left).
- Project data: `face_boxes` (`box<n>`, size, placement) only in projects that have some; bound parts name a box's
  faces by its unit; the import builds the boxes before the bound parts.
- API (`api/commands/own_templates.py`): `own_template_list`, `_describe`, `_save`, `_create` (one step; the template by
  key or whole), `_rename`, `_duplicate`, `_delete`, `_import`, `_export`; `face_box_create`, `_update`, `_delete`.
- UI (`ui/own_templates.py`): `OwnTemplatesController` — the own section of the template list (pictures drawn by
  `ui/own_template_drawings.py`), `UseDialog` (values, place, the result while typing through the command's own
  planner on the panel's project, Create through `run_task` → `api/panel.py`), `SaveDialog` (scope, name, category,
  parameters with ranges, the check, the box-of-faces choice), `ManageDialog`, `BoxDialog`, a "Template ▾" menu in the bound
  part page's button row; FreeCAD commands `Mobilya_SaveTemplate`, `Mobilya_OwnTemplates`; the lesson "Your own template"
  (`services/lesson_own_template.py`, registered with stage G's engine).

## Quality round (October 2026): services, command layer, interface

- `services/materials.py`: `save_catalog` keeps `materials.local.json.bak` and refuses (FurnitureError) while the
  catalogue stands in for an unreadable own file (`Catalog.override_error`, set by `stand_in_catalog`) or while the
  file on disk cannot be read; the panel, the kitchen panel and the API session use the shipped catalogue as that
  stand-in.
- `api/runner.py` `_check_batch`: `--dry-run` runs the steps on hidden copies (`cad.project.scratch_document`:
  `saveCopy` of the open project, a copy of a file, or an empty document; `close_scratch` closes them and removes
  the temporary file); model steps really run there, exports and the save are previews. Without FreeCAD the document
  steps are reported and the steps that need the project are `skipped`. `runner.write_new` keeps an existing
  report or catalogue file as `.bak`.
- `api/files.py` `write`: a failed writer's half target is removed and the backup renamed back; `resolve` adds the
  suffix to a dotted name (`FILE_SUFFIXES` are replaced). The panel's `make_room` puts the old file back when the
  export after it wrote nothing (`_settle_replaced`).
- `services/kitchen.py` `room_moves`/`_corner_shifts`: a unit flush in the corner at a wall's end keeps that corner
  when the wall's length changes, with the run joined to it; `domain/kitchen.py` never suggests a cabinet narrower
  than `MIN_CABINET_WIDTH`.
- `services/cutlist.py`: `exception_marks(models, rows, unit_of)` keys cabinets by unit ID; `write_csv` guards text
  cells of the spreadsheet files against formulas (`formula_safe`), not the optimiser file.
- `ui/report.py` `_table(…, wrap, caption)`: headers, numbers and sizes never wrap; the caption is a header row that
  repeats on every page. `paginate`/`a4_writer` lay a report out as printed (also for tests).
- `ui/app.py`: `_fresh_form` (a new project never starts from a cabinet the form only showed), `follow_document` parks
  unapplied edits with their project and puts them back (`_parked`, `_unpark`); `ui/fields.py` `NumberBox.fixup` says when a typed size cannot be read, `fit_contents`.
- `services/labour.py`: `item_description`, `quote_company`; `labour_calibration.sheet_headers`.

## Formniture: the door designer (November 2026)

Formniture is a second workbench in the same add-on folder (``formniture/`` beside ``mobilya/``, registered by the same
``InitGui.py``). It designs the machining of a door; Freeniture keeps the cabinets, the cut list, the drilling and
the outputs. It shares Freeniture's translations (``mobilya/translations``, ``keys.py`` scans both packages), its
units, its panel style (``STYLE``, ``fields.Section``/``NumberField``/``Segmented``), its simple mode and its command
layer, so the two read and behave as one program.

```text
formniture/domain   design.py   the design in one text: frame widths, the top and bottom of the design line (flat,
                                arch, cathedral), corner radius, edge profile, passes (line, pocket, grooves, cutout
                                on face A or B); ``normalise`` is the exception key's parser
                    tools.py    cutters by their shape: E<d> end mill, B<d> ball nose, V<angle>[x<d>] V cutter
                    paths.py    lines of straight pieces and true arcs (bulge form), offsets that keep arcs concentric
                                and drop what vanishes, containment, distance, clipping
                    build.py    a design on a door of any size: ``Machining`` (sweeps: a tool along a path at one
                                depth; floors: a pocket's or an opening's inside), checks with translated reasons
                                (the frame leaves no panel, too deep, a V cutter too short, front and back meeting),
                                ``depth_at`` for the holes of the back
                    catalog.py  the shipped designs (Shaker, V Shaker, Arched, Cathedral, Double line, Bead, Grooved,
                                Framed grooves, Glass opening), written in the same text
formniture/services library.py  the workshop's own designs (``formniture_designs.json`` in Freeniture's data folder)
                    session.py  ``Target``: the front being edited (or a loose door) and the changes that go back
formniture/cad      solids.py   the cuts as exact solids: a section pushed along a line, turned about an arc's centre,
                                the cutter's own body at a corner, the part a lifted V cutter removes for a square
                                corner; ``on_board`` places them on a Freeniture door (thickness along Y)
formniture/ui       panel.py    the dock: the door's picture, catalogue, frame and shape, passes, loose door, apply
                    drawing.py  the front painted from the machining (preview, catalogue pictures)
                    view3d.py   the live 3D preview drawn into the view (never into the document), the door hidden
                    workbench.py, commands.py   the dock, the round trip, loose doors, the workbench's commands
```

On a Freeniture front the design is the part exception ``design`` of a door or a drawer front
(``mobilya/domain/formniture_link.py``): it is saved, undone, copied, exported and listed like every other exception.
``Cabinet.front_machining()`` gives the machining of the fronts it fits; one that no longer fits (a narrower cabinet)
is kept and blocked with the reason. ``cad.holes`` cuts it into the door's ``Part::Cut`` with its holes (its signature
carries the design), the design's edge profile becomes four Freeniture edge profiles (the front is not edge banded
there), the cabinet's own ``front_design`` leaves such a front alone, the cut list names it ("Formniture: Kemerli"),
and the drilling plan reports a hole meeting the design (``design_hole``: a hinge cup behind a deep pocket is refused
when the design is set) and a design in chipboard (``design_material``, informational). The machines mill the designs (stage F2, ``mobilya/services/design_cnc.py``): ``formniture_link.face_cuts`` gives a front's cuts on each face it cuts (``DesignCut``: the tool's path in the face's view coordinates, the back seen from behind and still anticlockwise), ``DrillingPlan.face_views`` adds those faces and ``FaceJob.designs`` carries them to every writer. A design asks for its cutters by their shape; the machine profile's tool table has V cutters (``vbit`` with their angle) and ball noses beside the end mills and drills (T7 V90 and T8 B12 by default), and ``design_cnc.cutter`` finds the one of the same shape (a V cutter of the angle that reaches the depth; for a pocket's wall or an opening a smaller end mill, run along the design wall). ``design_jobs`` makes the strokes: lines and grooves in step-downs, the V corner lift on the last pass of a square-cornered line, a pocket's floor in offset rings from the middle out, an opening through by the profile's overcut, grooves over the edges cut off where their half width leaves the board; a pass without its cutter is left out and named. G-code writes them with G2/G3 (reversed when the profile mirrors) and its validator checks them like every other move (``DESIGN_EDGE`` may leave the panel by the tool radius); the DXF draws every pass as a POLYLINE with bulges on ``DESIGN_<cutter>_Z<depth>``; the SVG shows them; woodWOP MPR writes each stroke as a contour with KL/KA elements and a 105 contour routing (RK=NOWRK, ZA the tip's height, TNO the profile's tool number; the corner lifts are left out with a warning) and ``woodwop_check`` reads the routes back against the plan's own strokes (``TRoute``). The sheet programs cut such a front out only (``LeftOut('design')``). The drilling plan, the face view and the part sheet of the drawings draw the design, the cabinet's front view its lines. Formniture's panel lists the design's cutters against Freeniture's machine profile and adds the missing ones with starting values.

The round trip: "This part" of a door or a drawer front has a "Formniture" row (its design, take it off); "Edit in Formniture"
(``MobilyaApp.edit_in_formniture`` → ``view_hooks["formniture"]``) builds a ``Target`` (size, current design, the
cabinet's other fronts) and opens the Formniture workbench on it. "Apply" sends ``[(role, "design", text)]`` (or every
front it fits) through ``MobilyaApp.change_parts_of`` (Undo name "Formniture design", one step, refused with the
domain's reason, which Formniture shows) and goes back to Freeniture with the front's page open; "Back to Freeniture"
changes nothing. A loose door (not on a cabinet) is a ``Part::Feature`` with ``FormnitureKind = door``, its design and
size, added or made again in one transaction.

### The Cutter Manager: the workshop's cutter library (November 2026)

The machine profile's tool table is the cutter library (``machining.Tool``): besides end mills (with a corner radius:
a bull nose) and drills it holds V cutters (angle, tip flat), ball noses, the edge cutters chamfer, roundover and cove
(radius, pilot), and profile cutters with any drawn edge. ``services/cutters.py`` gives every kind's cutting edge
((r, h) from the tip up), its silhouette and the section of a pass, checks a cutter (``tool_problem``), finds the edge
cutter of an edge profile and where it runs (``edge_cutter``, ``edge_placement``: the axis outside the edge by the
pilot radius, the tip as deep as the profile), adds the usual set (``standard_cutters``) and hands the profile cutters
to Formniture (``register``: a design names one in quotes, ``tool="Ogee 38"``; Formniture's ``Tool`` kind ``P`` works
from its edge in the 3D model, the checks and the depths; an unknown name blocks the design with the reason; a
FreeCAD document recomputed before any panel reads the saved profile once). ``services/cutter_dxf.py`` reads a cutter
drawn from the side in a DXF (lines, arcs, circles, polylines with bulges; mm or inches; whole or half with its axis;
shank found; flat end mill, V cutter or ball nose recognised, else a profile cutter) and writes one back.
``ui/cutter_preview.py`` draws the tool and the cut it makes (in a board or at its edge); ``ui/tool_manager.py`` is
the dialog (grouped list with pictures, the fields of each kind, preview at a depth, New, From DXF… with its own
preview, Duplicate, Delete, the usual set, Save as DXF…), opened from the Settings centre, the CNC outputs, the machine
profile's Tools tab (which keeps each row's other values) and Formniture (panel button, toolbar). The G-code mills an
edge profile with its edge cutter when the library has one (``design_cnc.edge_jobs``, op ``PROFILE_EDGE``), else names
it as before; Formniture's pass editor lists the machine's cutters first and previews the pass's cutter.

## Translations (`mobilya/i18n.py`)

Source strings are English. `tr("{count} holes", count=3)` looks the template up in the active
catalog and formats it; `"context|Text"` keys separate identical English words with different
meanings (`cut|Width` → "En", `Width` → "Genişlik"). Tables keep English text and translate when
shown; hardware prices use stable keys, so changing language never loses a price. Language
order: Freeniture's own setting, FreeCAD's language, `MOBILYA_LANG`, the system locale, English. Stage G: every
`translations/<code>.json` present is a language (`available_languages()`, names from `NAMES`: its own name and
FreeCAD's English name), `coverage(code)` is the share translated (shown in **Language…** when incomplete);
`tools/i18n_kit.py` makes templates of what is missing, merges them (placeholders checked, `.bak` kept) and reports
the coverage of every catalogue.
`translations/keys.py` lists every key (the solid-wood tables through `ui/solid_keys.py`); tests
require a complete catalog with matching placeholders. It also finds `tr(CONSTANT)` (a module-level string),
`tr(a or "…")` and `tr(x if c else y)` (quality round).

**Numbers people read** (quality round): `i18n.number(value, spec)`, `i18n.money(value)` and `i18n.decimals(text)`
write the decimal sign of the language (`DECIMAL_COMMA`: Turkish and the other comma languages write "551,2" and
"1.500,00"; English "551.2" and "1,500.00"). `units.size` uses them, so every size on a screen, label, drawing and
PDF follows; `tr()` formats a float placeholder (whatever its spec) and a text placeholder that is only a number or
sizes (`f"{area:.2f}"`, "820 × 551.2") the same way, and separates a list of decimals with semicolons
("100; 634,7"). The user's own text, dates, versions and names are never touched. Machine files (generic CSV, the
optimiser CSV, DXF, G-code, MPR, JSON) never go through these helpers and keep the point.

## Tests

`pytest` runs the unit tests (domain, services, GUI widgets, PDFs, the command layer against an in-memory
adapter) with PySide6, in Turkish so every message also checks the catalog. `python tools/run_freecad_tests.py` starts a real FreeCAD
in a throw-away profile and runs the integration tests (real model, workbench, observers, simple
mode, languages) there; `--suite all` runs everything under FreeCAD's own Python and Qt.
