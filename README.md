# Freeniture — furniture design for FreeCAD

**[English](#english) · [Türkçe](#türkçe)**

Freeniture is a free, open-source FreeCAD workbench for designing cabinet furniture step by step,
from a single bookcase to a full kitchen, and solid-wood tables, coffee tables, benches, chairs, arm chairs
and trestle tables.
You fill in a guided form and get a real, parametric FreeCAD model, plus everything the workshop
needs: cut list or timber stock list, sheet plan, hardware list, costs, a scaled technical drawing,
drilling plans and CNC files.

| Guided panel | Drawings and lists | FreeCAD model |
|---|---|---|
| ![Freeniture panel](docs/gui_panel.png) | ![Drawings and lists](docs/gui_cabinet.png) | ![3D model](docs/cabinet_preview.png) |

---

## English

**New to Freeniture?** Read the illustrated [start guide](docs/GUIDE.md) (Turkish: [Başlangıç kılavuzu](docs/KILAVUZ.md)). Inside FreeCAD, **Guide** on the Freeniture toolbar opens it.

**Formniture**, the door designer, comes with it as a second workbench: arches, cathedral tops, pockets, V lines
with square corners, grooves and glass openings on any door. Click a door in Freeniture, choose **Edit in Formniture**,
and the design comes back to the cabinet in one Undo step.

### Who it is for

Anyone who builds furniture: a hobbyist making a first shelf, a small workshop pricing a
kitchen, a factory sending holes to a CNC, a teacher showing the 32 mm system. The panel asks
plain questions in numbered steps; experts still get every number, the native FreeCAD model
and standard file formats.

### What it does

- **Carcass**: sides, bottom, top, back and evenly spaced shelves; it stands on a **plinth**,
  on **adjustable legs** (60–250 mm, more legs on wide cabinets) or on **levelling feet**
  (8–40 mm, drilled for M8 inserts).
- **Doors** (1–6, gap and hinge side) and **drawers** (equal fronts or fixed heights, above or
  below the doors; drawer boxes with slide clearance and the longest standard slide that fits).
- **Partitions and bays**: up to 4 vertical partitions split the inside into bays of equal or
  given widths (the last bay takes the rest). Every bay gets the same doors (0–2); the drawers go
  in every bay or only in the bays you tick, the other bays keeping their shelves and doors;
  shelves can be the same in every bay or set per bay. Partitions are jointed to the bottom and
  top like the sides and drilled on the 32 mm system; pins at the same height on both faces are
  drilled through, and joints, slide screws and hinge plates on the two faces are staggered so
  they never meet inside the board.
- **Corner units**: an **L-shaped corner** (two arms, built from rectangular boards doweled edge
  to edge, a cleat under the back corner of every shelf, closed by a pair of bi-fold doors whose
  hinge plates are pre-drilled) and a **blind corner** (one end hidden behind the other run, closed
  by a blind panel, with a corner filler in the other run's front line; the door opens away from the
  corner). After a corner on the right, new cabinets continue along the other wall, rotated (a U
  turns twice); from a corner on the left you choose "along the other wall" and the cabinets go
  down that wall from the corner. Base and wall runs both turn.
- **Backs and open modules**: the back is screwed on, sits **in a groove** (milled 18 mm in from
  the rear edge; the groove is in the drilling plan, the CNC files and the 3D holes) or is left
  **open**, with a rail at the top of every bay. Open shelving and end units have no doors.
- **Fillers**: strips in the door line to a wall on the left or right and up to the ceiling, each
  glued to a cleat screwed from inside the cabinet.
- **Worktop**: one worktop covers every touching base cabinet that has it, around corners too
  (butt-jointed), with its thickness, overhang and material; it is a real board in the 3D model
  and the STEP file, and it is in the cut list, the sheet plan (on worktop slabs) and the cost.
  **Sink and hob cut-outs** (common sizes or your own, centred or placed over the cabinet) are cut
  into the 3D board. A run longer than a slab (4080 mm) is split at a joint over a cabinet side or
  partition, never next to a cut-out; joint bolts are counted and every joint is listed.
- **Front fit**: **full overlay**, **half overlay** or **inset** for doors and drawer fronts.
  Inset fronts sit flush inside the carcass; shelves, the fixed middle panel and the drawer boxes
  move back, hinge plates and slides follow.
- **Door style**: **slab** or **framed (shaker)**: two stiles, two rails and a floating centre panel, each a separate
  part in the cut list with its true saw size. **Frame joint**: butt (the rails between the full-height stiles, on
  two Ø8 dowels at each end) or mitred (all four full length, cut at 45° in the corners in 3D too); a framed or glass
  door also takes its own stile and rail width (profile) and joint in *This part*.
- **Hinges**: 95°, 110° or 165° (wide angle). The arm (straight, half crank, inset crank) follows
  the front fit, the angle sets the cup distance from the door edge; framed doors are drilled in
  the stile. Lists and notes say what to order.
- **Handles**: **bar** (any 32 mm spacing), **knob**, aluminium **edge profile** (no holes; the
  front is lower by the profile) or **push to open** (latches on the 32 mm line, hinges without
  spring, push units on the drawer slides). Handles, profiles, latches and legs are real 3D solids
  in the model and the STEP file, drawn in the views and counted in the hardware list.
- **Part exceptions ("this part only")**: after the rules, single parts can be made differently and the cabinet
  remembers it by the part's identity: a shelf moved along its 32 mm pin row, fixed instead of on pins or left out;
  a door hinged on the other side, framed, with a glass pane (ordered from the glazier) or left out; another handle,
  none, or the handle higher or lower on one door or drawer front; another material, edge banding or grain on one
  board. Holes, cut list, labels, hardware, cost, drawings, CNC files and STEP follow, and every production ID stays.
  An impossible exception is refused with the reason (a shelf on a drawer, a hinge where no side is behind the door,
  a handle off the front); an exception whose part a later change takes away is kept and comes back with the part.
  The panel lists the selected cabinet's exceptions with **Back to the rule** (one Undo step each). With partitions
  every bay numbers its own shelves, doors and drawers (`door_b2_1`), so a change in one bay never renames another
  bay's parts.
- **Click to adjust ("This part")**: click a shelf, door, handle or board in the 3D view or the tree (or use
  **Choose a part**) and the panel shows what that part can change, in plain words with big buttons: **▲ One hole
  up** / **▼ One hole down** on the 32 mm pin row, *on pins* or *fixed*, *leave this shelf out*; hinges left or
  right, flat, framed or glass door (with its own profile width and butt or mitred joint); bar, knob or no handle and **▲ 10 mm up**; material, edge bands and grain.
  Experts type exact values (Tab moves on, Enter applies). The rule's value stands under every setting and **Back
  to the rule** takes the exception away. Ctrl+click several parts of one kind (all shelves of a bay, three doors)
  and they change together; every press is one Undo step, an impossible change is refused with the reason. Changed
  parts are recognisable: an orange outline in 3D (switchable), ✎ in the tree, a ✎ column in the cut list and the
  report, a badge and a legend on the drawings. A part moved or given another material in FreeCAD itself is
  offered as a part setting (**Keep this as a part setting?**) or put back by the rule in one step.
- **Projects**: many cabinets in one FreeCAD document. Base and wall runs line up on their own
  and turn at corner units; name, X/Y/Z position and 0/90/180/270° rotation. Duplicate, delete, and
  use FreeCAD's own Undo/Redo.
- **Templates**: kitchen base, wall, drawer and combo units, bookcase, wardrobe, nightstand, TV unit,
  shaker kitchen base on legs, handle-less wall cabinet, inset sideboard on levelling feet, drawer
  unit with edge profiles, L-shaped corner base, blind corner base, open bookcase with partitions,
  wardrobe with partition.
- **Shelf and partition insets, defaults (October 2026)**: "Shelves set back from the front" in *Inside layout* sets
  every shelf back (5 mm steps, any value can be typed); *This part* sets one shelf back, or a partition back from the
  front edges of the sides, with "Align the shelves" for the shelves on both sides of it (a partition carrying hinges
  or drawer runners stays at the front; fixed shelves never stand in front of the partition they are jointed into).
  The front pin row moves back with a shelf or partition (always 32 mm behind its front edge). A new cabinet has its
  shelves flush with the sides, its top over the sides (*Top*: over or between them) and a 20 mm plinth setback;
  cabinets made before, and project files of version 1.0, keep their 5 mm shelf setback and the top between the sides.
- **Door map**: with the number of doors at 0, every gap between the shelves of every bay is a cell on a map in
  *Doors and handles*. Click a gap (Ctrl+click more) and put one door over them (merged across a column of gaps, a row
  of bays or a block), a door on each, or merge, split and remove doors. A selected door sits **inside the opening or
  over the edges** (an inset door over a shelf or partition needs it set back by the door's thickness) and hangs on the
  **left, right, top or bottom** — top and bottom (a flap) only where a fixed board runs along that edge (the top, the
  bottom, a middle panel, a fixed shelf). The hinge is chosen by the edge: a straight arm over the carcass edge, a half
  crank over a board shared with the next front (two doors on one partition), an inset crank inside the opening; the
  hardware list orders each. A drawer behind a door of the map stands back from it.
- **Grooves, rabbets and holes on any part**: *This part* ▸ *Machining* puts a groove (from a chosen edge, its width
  and depth, the whole length or from–to), a rabbet along an edge or holes (one or a row with its pitch, on a face or
  into an edge) on any board. Faces A/B and edges L1/L2 (long), S1/S2 (short) are named in the cabinet's words ("Front
  edge", "Right face (inner)"). An operation that meets a connector hole (Minifix, dowel, hinge plate, shelf pin) or
  runs off the board is refused with the reason; the operations are cut in the 3D model, the drilling plan and the CNC
  files. **Templates**: keep a part's operations under a name and put them on other parts (``part_operations``).
- **Drawers between the shelves**: their fronts inside the opening or over the carcass edges (as wide as the cabinet
  or its bay, like an overlay drawer; behind doors always inside), their depth (the slide lengths that fit) and the
  drawer bottoms nailed under the walls, in a groove (10 mm up) or in a rabbet; in the cabinet form, in the bound-part
  click box ("＋ Drawer in this gap") and for one drawer in *This part*. The grooves are in the drilling plan and the
  CNC files.
- **Joints and holes**: Minifix + dowel, confirmat, dowel + glue or 15° pocket screws.
  Adjustable shelves use pins on the 32 mm system and are sawn to go in: 1 mm short of each side, flush with the front
  edges of the sides (or set back, see below) and 5 mm short of the back; fixed shelves get joints instead and the full
  clear width. Each shelf's pins and adjustment holes are on the 37 mm line, 32 mm apart around
  that shelf; the rows of different shelves and the hinge plates are not one continuous grid (a line borer is set per
  shelf). Hinges move off every board between the carcass front and the plate line (under a sink the front rail
  stands on edge there), and door handles keep their screw heads off the front edge of a fixed board behind the door
  (below that rail). Every hole
  (hinge cups and plates, shelf pins, connectors, slide pilots, drawer box and front screws,
  handles, push latch plates, leveller inserts) comes from one drilling model, so drawings, lists and CNC files always agree.
  Collisions, shallow holes and thin boards are reported; a colliding pin moves by 32 mm.
  Holes can also be cut into the 3D model.
- **Outputs**: cut list (finished and saw sizes, edge banding, grain) as CSV; guillotine sheet
  plan with kerf and trim; hardware counts; costs from your own prices; an A4 technical drawing
  PDF at a true scale; drilling plan PDF; one DXF per panel face for CNC (layers carry diameter and
  depth) and a hole list CSV; production report PDF; STEP; native FCStd; and the production outputs
  below (labels, G-code, quote, TechDraw, JSON).
- **Checks while you type**: shelf sag (per bay), wide or tall doors, tight shelf spacing, parts
  larger than a sheet, tipping risk, a tall open cabinet that may rack, a worktop on a tall cabinet.
- **For everyone**: big − / + buttons with workshop steps, the mouse wheel never changes a value,
  fields appear only when they matter, a help box explains the field you are in, and impossible
  combinations are prevented rather than reported. A **simple interface** mode hides FreeCAD's
  expert panels; one click brings them back.
- **Kitchens**: the room's walls, windows, doors and columns, runs that follow the walls, appliances
  in slots or in appliance cabinets, kitchen checks with the fix (see *Kitchen: room and appliances*).
- **Languages**: English and Turkish. Freeniture follows FreeCAD's language and can be switched from
  the toolbar. Adding a language is one JSON file ([CONTRIBUTING.md](CONTRIBUTING.md)).

### Solid-wood furniture

Choose **Solid-wood furniture** at the top of the panel (a project can hold cabinets and solid-wood
pieces together). The guided form has its own steps: type and name, size, legs, aprons and
stretchers, top (for chairs: seat and back), joints, wood, position.

- **Types and templates**: dining and work tables, coffee tables, benches and chairs, with 3–4
  templates each (dining table for 4 and for 6, work table, farmhouse table; coffee table with
  shelf, square, turned; dining bench, hall bench with shelf, short bench; dining chair with slats,
  kitchen chair with rails, side chair with tapered legs).
- **Parts**: every part is a separate FreeCAD solid with a stable role (`leg_fl`, `apron_front`,
  `top_3`, `back_slat_2`…): square legs, aprons under a top glued up from equal planks no wider
  than you choose, overhangs, stretchers (at both ends, H-shaped or all round), a slatted lower
  shelf for coffee tables and benches; chairs have front legs, back legs raked by the back angle
  above the seat (sawn from a wider board), seat rails, back rails or slats and a seat that runs between
  the back legs over the back seat rail, notched round them. The seat moves front to back with the
  seasons: it is screwed in round holes at the back and in slots at the front (an arm chair's seat is held
  at the front by the legs rising through it, slotted at the back and kept clear of the back legs by half
  its movement).
- **Joints**, cut into the 3D model as mortises and tenons (each part stays one valid solid):
  **mortise and tenon** (tenon a third of the rail, the nearest chisel size; shoulders; a haunch where
  the rail is flush with the top of the leg; the mortise 2 mm deeper), **dowels** (Ø about half the
  rail, 32 mm apart, holes in both parts; always at least two, at least 2 Ø apart: a low rail takes a
  smaller dowel, one under 30 mm takes tenons) or a **bridle** (the leg top slotted, the whole apron
  height in it). Tenons from two sides of a leg stay 2 mm apart; the tenon length (into the front and
  back legs) is automatic or chosen up to what fits. A piece whose joints cannot be made is refused.
  Checks: wood left beside a mortise, tenon length against the leg, tenons that would run into another
  part, parts or mortises that meet, single tenons wider than 125 mm (make twin tenons).
- **Legs**: square, **tapered** on the two inside faces below the apron, or **turned** (a revolved
  profile with square blocks where the rails join). Tapered legs take no stretchers, so the rails
  never meet a slanted face.
- **Top fixing**: figure-8 fasteners (recessed into the apron tops) or wooden buttons in a groove
  along the aprons, both letting the top move; a check compares the seasonal movement (width ×
  species coefficient × 4 % moisture change) with what the fixing takes up.
- **Stock list**: net sizes (tenons included), rough sizes with length, width and planing
  allowances (thickness rounded up to a sawn board), grain always along the length, m³ and board
  feet, timber to buy with a waste factor, yield, weight from the density and cost per m³ by
  species. Wooden buttons and chair corner blocks are listed as offcut pieces.
- **Species catalogue**: oak, beech, ash, walnut, cherry, maple, chestnut and pine with density,
  movement coefficient and stiffness, in the same catalogue as the sheets; prices per m³ you enter in
  the **Solid wood → Wood prices** tab are kept on your computer and never overwritten.
- **Outputs**: the **Solid wood** tab (live front, side and top views and a joint detail, stock
  list, joints and checks, hardware, wood prices), a drawing PDF (A4 landscape at a true scale with
  front, side and top views, a joint detail, notes and title block), stock list CSV, the production
  report (drawings, stock list, timber to buy, joints, checks, hardware) and STEP.
- **Design checks**: top sag between the legs, shelf slat sag, leg slenderness, tipping when
  someone leans on the end or side of a top, and for chairs leaning back, sitting on the front edge
  and on the side. They are worked out from the piece as built: an apron or stretcher changed by a
  per-part setting and a part of its own wood (its movement, its stiffness) count; the weight includes
  the buttons and corner blocks, as the stock list does.
- **Stage D+**:
  - **One part after the rules** ("parçaya özel ayar"): select a piece, press **Change one part…**, pick
    the part and change it — one leg longer or shorter for an uneven floor (±30 mm, the top stays level),
    one apron higher, lower, thicker or thinner, a stretcher moved (stagger the mortises), resized or left
    out where every leg keeps one, a shelf slat, back slat or middle back rail left out, any part in another
    wood (stock list, weight, cost, colour follow). Each change is one Undo step, kept in the file and the
    JSON; impossible ones are refused with the reason, parts the rules take away keep their settings.
  - **Joints**: **mitred tenons** where two aprons meet in a leg (both run across, their tips cut at 45°
    with 1 mm between, so they are longer); **through** and **wedged through tenons** on the stretchers
    (two saw kerfs, two 5° wedges as parts in the stock list, the mortise flared along the leg's grain);
    **keyed (tusk) tenons** on trestle tables (no glue, the table comes apart). The joint detail draws them.
  - **Trestle tables** (3 templates): feet on two pads, posts tenoned into the feet and the bearers, the
    middle stretcher through the posts, the top screwed to the bearers in slots sized for the movement of
    the top planks' own wood (a wood the built-in table does not know gets the most mobile one's slots; the
    check says when your catalogue's value needs longer ones).
  - **Arm chairs** (2 templates): the front legs rise through the notched seat into arm supports, the arms
    are cut to the rake and tenoned into the back legs.
  - **Splayed legs** at a compound angle (0–10° at the ends and at the sides; square or tapered legs): the
    aprons stay upright with their shoulders and mortises cut at the angle; the drawing gives the saw
    angles for the level top and foot; stability from where the feet stand.
  - **Cutting plan for the boards**: every part at its rough size on the boards you buy or have, grain
    along the board, cut in the workshop's order (trim the checked ends, crosscut, rip, cut to length),
    with the yield and a printable cutting sheet (**Solid wood → Cutting plan PDF**).

### Production outputs

The main outputs use open, documented formats (CSV, JSON, DXF, G-code, SVG, PDF, STEP and FreeCAD's
own TechDraw pages). Since stage M a machine maker's own program format is added as an **experimental**
output: woodWOP MPR for Homag machines, marked "Experimental — do not use for production before it has
been tried on the machine" until it has been checked on a real machine.

- **Part IDs**: every produced piece gets a short ID such as `M1-D3-07`: the project code (typed
  in the **Production** tab and stored in the project file; `M1` until you change it), the cabinet
  (`D3`) or solid-wood piece (`S1`) number, and the part number from a fixed table (`01` left side,
  `05` back, `1nn` shelf nn, `1bnn` shelf nn of bay b, `5nn` door nn, `6nn` drawer front…, see `mobilya/domain/production.py`).
  IDs never change when other cabinets are added, deleted or renamed. A new cabinet or piece takes
  its number from a counter kept in the project file that never goes down, so a deleted cabinet's
  number is never given again (its labels may still be in the workshop); copies get new numbers,
  older files keep the numbers they had. The same ID is on the cut list, labels, CNC file names, the
  hole list, the drilling plan and the drawings.
- **Cut list CSV formats** (Cut list tab, remembered): *generic* (every column, new `part_id`
  column at the end), *cut optimiser import* (`Length,Width,Quantity,Material,Thickness,Label,
  Grain,CanRotate,EdgeL1,EdgeL2,EdgeW1,EdgeW2,…`; saw sizes, comma, decimal point) and *Excel*
  (headers in your language, your decimal sign and list separator).
- **Edge-banding list** (Production tab): which edges of each part get a band (L1 front long edge,
  L2 other long edge, W1/W2 ends), band type and thickness, metres per band type with 10 % for
  trimming; CSV export.
- **Labels** (Production tab): PDF label sheets on A4 3 × 8, 2 × 7, 3 × 7 or your own grid, or roll
  labels 100 × 50 and 80 × 40 mm. Each label shows the ID, part name, cabinet and project, finished
  size, material and thickness, a banding diagram, the grain arrow, the hole count, a Code 128
  barcode of the ID and a QR code of `ID;project`, and optionally your company name and logo.
  Choose all parts, the cabinet or piece in the form, or one material; start at any label of a
  partly used sheet. **Label fields…** chooses which lines a label shows, their order (▲ ▼) and text
  size, and the barcode, QR code, banding drawing and company; three ready designs (standard, large ID
  and size, plain) and a live preview; your design is kept. **Place the fields freely** turns the
  label into a drawing board: drag a field to move it, its lower-right corner to size it (snapped to
  a 1 mm grid, or 0.5 / 2 mm, or off), or type its X, Y, width and height in mm; every field starts
  where it was, and Freeniture warns when a barcode or QR code gets too small to scan or moved fields
  overlap. The barcode and QR encoders are plain Python and tested against the published reference
  examples.
- **CNC** (Holes tab): **DXF** per drilled face (now also worktop cut-outs from the top and joint
  bolt pockets from below), **G-code** for 3-axis routers (GRBL, LinuxCNC/Mach-style, or ISO
  FANUC-style: `%` and an O number per program, a decimal point in every number, `T… M06` with
  `G43 Z… H…`, dwell in milliseconds; following ISO 6983-1 and the FANUC 0i manuals) and
  an **SVG preview** of every face with its tool paths. **Machine profile…** sets the origin
  corner, mirroring, long side along X, units (mm/inch), layer names, controller, safe height, the
  tool table with speeds and feeds, feed per material and an optional outline cut at the saw size
  with holding tabs. Every G-code program is simulated and checked before it is written: no move
  outside the panel except the outline cut, no cut deeper than the board except through holes and
  cut-outs, no rapid move below the safe height. **Dry-run every program on your machine first.**
  With the default profile and DXF only, the files are the same as before (now with the part ID at
  the start of each name). Every program loads each tool once (drills first, the outline endmill
  last) and visits the holes in a short path; the panel and the README show the number of tool
  changes, how many grouping saved, and the estimated machine time (rapid speed and tool-change
  time in the machine profile).
- **Sheet programs** (Holes tab, option): one program per sheet of the sheet plan, cut and drilled
  in one clamping: every hole, groove and cut-out of the parts on the sheet, then each part cut out
  with the tool outside it, small parts first and the largest last, held by **tabs** or an **onion
  skin** cut through by a last pass (vacuum table) (Machine profile ▸ Sheets). When the saw plan
  leaves less than the endmill's diameter between parts, the router sheets are planned again with
  that gap. Each program lists the sheet ID (`M1-SH01`), the parts with their IDs and what is left
  for elsewhere (the other face, edge holes, pocket screws), and is simulated: nothing outside the
  sheet, no tool into another part, every part separated except its tabs, after all its own work.
  An SVG picture per sheet and **sheets.pdf** (one page per sheet: ID with barcode and QR, the
  sheet with parts numbered in cutting order, the part list) come with them. Machine profile ▸
  Sheets ▸ *Nest the router sheets: freely* nests the router sheets without saw cuts (small parts in
  the spaces between large ones, and in a worktop's sink or hob cut-out when parts of the same board
  fit there: they are cut out before the cut-out); every layout is checked so no two parts come
  closer than the router gap. The sheet plan in the report stays in saw cuts.
- **Second sides** (Holes tab, with the sheet programs): a part with work on both large faces gets a
  second program for the face that lay underneath. After the sheet program turn the part over about
  the machine axis of the profile (*about X*: the front edge goes to the back; *about Y*: the left
  edge goes to the right), push its origin corner against the stops and run it: the holes land where
  the drilling plan says, turned over, never mirrored (checked for every part). The sheet page and
  the README name each part's second program; the bolt pockets under joined worktops are second
  sides too.
- **Edge programs** (Holes tab, option): G-code for the holes in panel edges (dowels, minifix bolts,
  confirmat pilots) for a **vertical clamp**: a fence along X with an end stop at its left end; the
  panel stands on edge with the edge to drill on top; X0 = the stop, Y0 = the fence, Z0 = the top of
  the edge. Each program names the face against the fence and the end against the stop (Machine
  profile ▸ Edge clamp moves a clamp fixed on the table). Without such a clamp use a horizontal
  drilling unit (below): the edge DXF and holes.csv stay as before.
- **Horizontal drilling** (Holes tab, option): one program per panel with edge holes for a router
  with a **horizontal drilling unit** (drills lying along X or Y; Machine profile ▸ Horizontal unit:
  the drills, their diameter, speed, feeds, reach and direction, how far outside the edge a hole
  starts and how far the unit reaches below the drill). The panel lies flat with the same face up and
  at the same corner as in its own face program, so both run in one clamping; the drill's tip is the
  controlled point (offsets in the tool table, `G43 H`; GRBL stops at each change). A drill pointing
  X+ moves towards +X while it drills, so it drills the edge facing −X; a drill with several
  directions is an angle head that the program asks you to turn. Every program is simulated: the
  drill never touches the panel except inside its holes and along them, every hole is drilled where
  the drilling plan says to its depth, never deeper than the drill reaches, never into the table.
- **woodWOP MPR for Homag — experimental** (Holes tab ▸ *woodWOP MPR (Homag)*; Machine profile ▸
  Machine makers' formats): a folder `MPR` with one woodWOP program per panel side.
  `<part ID>__<cabinet>__<part>__1.mpr` has the face with the most work up (the same face as on its
  sheet), its vertical holes (`BohrVert`), every edge hole (`BohrHoriz`, for the horizontal drilling
  unit), grooves and pockets (`Tasche`, a groove that runs out at an edge goes 10 mm past it) and
  worktop cut-outs (a contour routed inside it); `__2.mpr` the other large face after turning the part
  over about X or Y (Machine profile ▸ Sheets ▸ Turn parts over), never mirrored. X runs along the
  length, Y along the width, Z0 is the underside; pockets and cut-outs name the router tool number you
  set (101 by default, the number in HOMAG's own examples). Every file is read back by an independent
  reader before it is written and compared with the 3D drilling plan (positions, diameters, depths,
  faces, drilling directions, the turn of the second side); one that differs is not written. Sources:
  HOMAG's MPR4x format description and files written by woodWOP 9.0.152. Biesse
  CIX and SCM Xilog are not written: the public descriptions do not say which face is which or where
  the reference corner is.
- **Independent G-code check with CAMotics** (`python tools/camotics_check.py --pictures`): runs face,
  sheet, edge, horizontal and second-side programs for GRBL, LinuxCNC and FANUC-style controls through
  the free CAMotics simulator (its own interpreter and cutting simulation), compares its moves with
  Freeniture's simulator and checks the simulated workpiece against the drilling plan (depth at every
  hole, groove and cut-out, the top untouched beside the holes, the removed volume, every sheet part
  cut free); it writes `.camotics` projects to open in the CAMotics window and pictures of the result.
- **Labour and quote** (Cost tab): workshop time from the cut list, banding, holes, grooves,
  worktop cut-outs and joints, assembly, hardware fitting and solid-wood joints; your hourly rate
  and setup time per operation (saved with your prices); overhead, margin and VAT; a **quote PDF**
  with your company block (name, address, phone, tax number) and your payment and delivery terms
  (**Your company and terms ▸**, kept between quotes), customer, date, validity, items described as a customer
  reads them (size, carcass board, doors and drawers with their material, handle) and totals (and, if you want,
  the internal cost breakdown).
  Every quote gets a number (`T-2026-0001`; prefix of your choice, a new sequence each year) and is
  kept in **Quote history…** (your user data folder; a quote is never overwritten): set its status
  (draft, sent, accepted, rejected), write its PDF again, copy it as a new quote or reuse its
  customer and notes. **Time sheet CSV** writes Freeniture's estimate per operation with an empty
  column for the minutes you measure; **Measured times…** reads filled sheets and suggests a factor
  per operation with the error before and after; only the factors you tick are used. With *per
  cabinet* the sheet has one row per cabinet (worktops, solid-wood piece) and operation with its type
  (base, wall, tall, drawer, corner, open, appliance unit…) and material; from several filled sheets
  Freeniture also suggests factors per cabinet type and per material on top of the operation's factor
  (each from at least 3 records), with the row-by-row error now and with the ticked factors.
- **FreeCAD drawing pages** (Production tab): native TechDraw pages for the selected cabinet, the
  selected solid-wood piece or the whole project: front, top and side views at a standard scale, the
  overall dimensions, an isometric view on the right and a filled title block. Edit them in TechDraw
  and export them with FreeCAD's own PDF, SVG or DXF export.
- **3D view on the drawing PDFs**: every cabinet and solid-wood drawing sheet has a shaded
  isometric picture on its right ("Perspektif görünüm", not to scale) drawn from the parts, with
  closed fronts, and for cabinets with fronts a small one without them (option on the drawing tab);
  turned and tapered legs are drawn as they are. The views keep the largest scale that leaves room
  for it; notes shrink to fit their box; nothing overlaps.
- **Open project data** (Production tab): the whole project as one JSON file (parameters, every
  part with ID, sizes, material, bands, grain, holes and grooves, worktops, hardware, costs),
  described by the JSON Schema `mobilya/data/project.schema.json`. **Import project JSON…**
  rebuilds the project in a new document with the same part IDs.

### Kitchen: room and appliances

Choose **Room and appliances** at the top of the panel. Projects that are not kitchens never see it.
Six numbered steps, each with plain words and sensible defaults:

| Room and appliances | Room drawing | FreeCAD model |
|---|---|---|
| ![Room and appliances](docs/kitchen_panel.png) | ![Room plan](docs/kitchen_plan.png) | ![Kitchen in 3D](docs/kitchen_3d.png) |


1. **Ready kitchens**: a straight 3.6 m kitchen, an L-shaped 3.0 × 2.3 m kitchen, a 3.0 m galley or a
   4.2 × 3.8 m kitchen with an island (water, waste and sockets marked) in one step (room, cabinets,
   appliances); change anything afterwards.
2. **Room and walls**: pick the shape (one wall, L, U, galley) and type only the wall lengths. Wall 1 is
   the wall on your left as you stand in the room; the others follow clockwise. Thickness, height
   and any corner angle (90° by default) are one tick away.
3. **Windows, doors, columns**: add a window, a door (hinge side, opening into or out of the room, its
   swing is drawn), a column, a wall niche, a box-out or a socket, water, waste or gas point, each with
   a few fields measured from the start of its wall. The boxes stop at what fits the wall.
4. **Appliances**: pick what you want (fridge, dishwasher, oven, microwave, hob, sink, hood, washing
   machine, cooker) and a model; the program makes what it needs and puts it on the right wall at the
   next free place:
   - a **slot in the run** for a freestanding fridge, a washing machine, a dishwasher or a chimney
     hood; a fully integrated dishwasher gets a decor front panel (a cut-list part, no hinges) and
     the plinth in front, and the worktop runs over it;
   - an **appliance cabinet** for a built-in oven (base or tall), oven + microwave, a built-in fridge
     (178/122/88 cm niche, one or two doors) or an integrated hood: the niche follows the appliance,
     the boards round it stop 50 mm short of the back and the back stays open behind it for air,
     drawers below, doors and shelves above;
   - a **hob or sink** cut into the worktop of a base cabinet where it fits (a hob goes over the
     oven when there is one).
5. **Island or peninsula** (K+): an **island** facing the run on a wall, or a **peninsula** turning off the
   end of a run into the room (after a blind corner cabinet). Give its length, the walkway to the run and
   whether it has a seating side; the boxes stop at what fits the room (a walkway on every side) and the
   step offers nothing where nothing fits. Its cabinets get a decor panel over their backs, decor end
   panels on the visible ends, and a worktop that reaches 300 mm beyond the back for bar stools.
6. **Checks and fitting**: short sentences that say what to do, for example *"Duvarda 37 mm boşluk
   kalıyor: sağa 37 mm dolgu eklendi"*. One button fills the gaps between a run and its walls with
   fillers (or widens a cabinet). The checks: units in front of a window, over a door's swing or in
   front of a door, hitting a column, longer than the wall; the worktop too close to a window sill;
   a hob under a window, less than 300 mm from a tall unit, the fridge or a wall, without a hood or
   with the hood lower than 650 mm; the dishwasher far from the sink; a fridge door opening against a
   wall; a dishwasher or oven door in a corner; a niche or slot too small for its appliance; overlaps.
   K+ adds: walkways round islands and peninsulas (at least 1000 mm in front where you work, 900 mm past
   the ends and behind, 800 mm behind the seats; a button moves the island); a hood lower than its
   datasheet asks over the hob (higher over a gas hob; a button hangs it higher) or a chimney that does
   not reach the ceiling or does not fit under it; and, once service points are marked in the room,
   every appliance against them: the sink, dishwasher and washing machine need water and a waste pipe
   close by, a gas hob a gas point, the oven, hob, fridge, hood and microwave a socket, and no socket
   right beside the sink or the hob.

With a room, every new cabinet stands against a wall (**9. Position**: automatic, or a wall and the
distance from its start); runs turn at L and U corners, corner cabinets (base and, K+, the L-shaped and
blind corner wall cabinets) go into their corner and the run turns there, and changing a wall moves the
cabinets standing against it. On walls that do not meet at a right angle the worktops are boards with
their own direction, **mitred** where two runs meet (the cut list keeps the rectangle a board is cut
from; the 3D model, the DXF and G-code have the mitred outline, the bolt pockets sit square to the
mitre, the notes give the angle). A worktop stops square at a tall unit (sealed with silicone) and
gets an end strip where its end shows; **decor end panels** (door material, floor to top, flush with
the doors) close the visible ends of a run and are cut-list parts, screwed on from inside. The walls are see-through native FreeCAD
solids with real openings; the appliances are grey stand-ins in 3D, the drawings and STEP, but never
in the cut list, sheet plan or cost. The **Room** tab shows the plan and every wall seen from the room
(and every island), saves the **room drawing PDF** (plan with the walkways, wall and island elevations at
true scale), makes a native FreeCAD **TechDraw page** of the room (plan and elevations at one standard
scale, one Undo step), the **appliance list** (CSV,
also summarised in the production report) and holds the **appliance catalogue**: change any size or add
your own model; it is saved beside your prices and updates never overwrite it.

Default appliance sizes (European, check the appliance's installation sheet): oven niche 560–568 ×
595–600 × 550 mm (built 600 high); compact oven 450–455; microwave niche 362–382 (38 cm, built 380)
and 450–455 (45 cm); fully integrated dishwasher 60/45 cm, 815–875 mm high; built-in fridge niche
1772–1788 (built 1780), 1218–1224, 874–880 mm, 560–570 wide, 550 deep; freestanding fridge 60/70 cm
(slots 620/720), side-by-side 91 cm (940); washing machine 60 cm, 850 mm high; hobs 60/75/90 cm
(cut-outs 560×490, 750×490, 860×490), gas hob 60 cm (560×480); sinks with cut-outs 560×460, 760×460,
860×480; chimney hoods 60/90 cm, at least 650 mm above the hob (750 over gas), Ø150 duct, 640–1100 mm high
with the chimney; integrated hood 60 cm in a wall cabinet with a Ø160 duct hole through the boards above
it. The hood fields (duct, height above the hob, height with the chimney) are columns of the catalogue:
type your hood's datasheet values there.

### Catalogues and units

**Catalogues and units…** (toolbar, menu, and the button in the Hardware tab) has three tabs:

- **Hardware**: the hinge and drawer runner systems of the makers used in Turkey, with their article
  numbers and the catalogue (with its edition) every value comes from — **Blum** (CLIP top BLUMOTION 110°
  INSERTA and screw-on, 105° screw-on; TANDEM plus BLUMOTION 560H), **Hettich** (Sensys 8645i TB 45 and TH 52;
  Actro 5D L, Quadro V6 YOU M), **Grass** (Tiomos 110°; Dynapro 40 kg) and **Samet** (Master Soft-Close 45/48,
  Star 48; SO Class 46 mm ball-bearing, SmartFull concealed). Pick a system in a cabinet's steps *Doors and
  handles* and *Drawers*, as the default for new cabinets, or for **every cabinet of the project** at once
  (one Undo step). Freeniture standard (no maker) stays the default, so nothing changes until you choose.
  With a system: the hinge cups, the cups' dowels and the mounting plate holes are drilled as its datasheet
  says — the boring distance and the plate come from the maker's overlay rule (e.g. Blum: overlay = 11 +
  boring distance − plate distance), so the door covers exactly the cabinet's overlay; concealed runners
  get the drawer box their catalogue asks for (inside width − 42 mm, nominal length − 10 mm, the bottom
  raised for the runner) and the rear hook holes; the hardware list shows the article numbers and the cost
  takes prices by article. A cabinet keeps a copy of its system in the file: a library update never
  changes a saved design. A supplier's or another workshop's **library file** (JSON, the format of
  `mobilya/data/hardware/*.json`) is imported — nothing already in your catalogue is replaced without
  asking — and your own systems are exported for others.
- **Materials**: board libraries per country — **Turkey** (Kastamonu Entegre, AGT, Yıldız Entegre,
  Starwood: real sheet sizes 2800×2100, 3660×1830, 2800×1220, 2440×1830 and their thicknesses; MDF lam,
  particleboard, gloss, matt lacquer, foil, acrylic, compact laminate) and **Europe and international**
  (Egger 2800×2070, Pfleiderer, Finsa, a 4 × 8 ft plywood sheet). They are added to the material lists;
  the shipped names (Suntalam, Laminat Tezgah…) stay. Prices are never shipped: they stay yours.
- **Units**: millimetres (default), inches as fractions (23 5/8″) or decimals (23.625″). The panel's size
  fields, the cut list, the labels, the drawings, the room drawing, the report and the quote show sizes in
  the unit; you can always type another: `600 mm`, `60 cm`, `23 5/8`, `2' 3 1/2"`. Board and edge band
  thicknesses, fittings and holes (the 32 mm system) stay in mm; the model, the JSON data, the drilling
  plan, the DXF and G-code files are always mm (the machines' unit).

The values of every library are listed with their sources in
`mobilya/data/hardware/*.json`; check them against the hardware you buy.

### Bound parts

A **bound part** is a board whose size and place come from the faces around it, not from typed coordinates: a
shelf between the inner faces of a cabinet's sides, four shelves spread evenly between its bottom and its top, a
partition in a room niche from the floor to the ceiling between two walls, a shelf on another bound part. Choose
**Bound part** under **Furniture type**, then pick the faces from lists (object ▸ part ▸ side, e.g. "Cabinet 1 ▸
Left side ▸ inner face"):

- **Placing**: the face it stands on with a gap and where the board lies on that plane (beyond it, centred,
  before it); or copies **spread evenly** between a start and an end face, or **repeated** by a step from a face, by
  a step centred between two faces, or at given distances.
- **Direction a** and **direction b**: a first face (with a gap), then a second face — the size follows the faces —
  or a fixed size out of the first face or into it.
- **Panel model** (material, thickness, banded edges L1 L2 W1 W2 and band thickness, grain, good face): the
  catalogue's boards (and the chosen material libraries) or the workshop's own; the part keeps a copy.

The board is shown as text while you type, and anything that cannot be a board is refused with the reason: no room
between the faces, faces that leave the board open on a side, copies that overlap or do not fit, bound parts bound to
each other in a circle. When a face moves — the
cabinet made wider in the panel or in FreeCAD's property editor, a moved wall, the bound part below changed — the
board follows in the same Undo step (natively through FreeCAD expressions where the face is a native property). A
face whose part is gone (a shelf left out by a part exception) is an **orphan**: the board keeps its last size, the
reason is shown, and it binds again when the part comes back. Bound parts have production IDs (`M1-B2-01`) and are in
the cut list, edge-banding list, sheet plan, cost and quote, labels, report, JSON data, STEP and the CNC files.
Commands: `bound_create`, `bound_update`, `bound_delete`, `bound_describe`, `bound_faces`, `bound_nearest`,
`bound_space`, `panel_model_*` ([docs/API.md](docs/API.md)).

**Joints** (step 4 of the bound part page): every face of the board is jointed to the face it is bound to, the way
Freeniture joints its cabinets, with holes in **both** boards:

- a **rule set** says what the board gets by what it is: the shipped *Workshop standard* puts a shelf on **shelf pins**
  in the neighbour's 32 mm rows (37 mm in from its front and back; a cabinet side's own rows, with two adjustment
  holes above and below), joins a partition with **cam locks** (Minifix 15 and a dowel 32 mm beside each, the first
  50 mm from the ends of the joint, at most 600 mm apart) and sets a back in a **groove** (the back reaches into the
  boards around it: a negative gap; the groove is 0.5 mm wider and 1 mm deeper). Others ship too (cam locks
  everywhere, dowels and glue, confirmat screws, no joints); the workshop saves its own sets (`joint_set_save`, a rule
  file to import and export; nothing replaced silently) and the part keeps a copy;
- **All faces** gives one rule to every face where it fits, and every face (named as the workshop says it: *left
  end*, *back edge*, *bottom face*) can have a rule of its own: cam lock, dowels, confirmat, shelf pins, groove, glue
  only, none;
- **walls, the floor and the ceiling get no holes**: a face against them gets a **wall cleat** (a shelf: the batten
  with wall plugs every 400 mm) or **angle brackets** (a partition), as hardware lines;
- the page shows what every face meets and gets (✓ made, · touches nothing, ○ not used with the reason) and a small
  drawing of the board with its joints; **Apply changes** is one Undo step.

Holes **never meet another hole**: every joint is checked with the holes already in both boards by the cabinets' own
rules (and inside the board from every face); a cam lock or dowel row that would meet one moves along the joint
(16 mm first, like the rails on the right-hand face of a partition), and a joint that still cannot be drilled — or a
rule a face cannot take (too thin, a door, a wall, nothing there, screw heads against another cabinet) — is refused
with the reason, without an Undo step. The holes go into the 3D model of both boards (the bound board's end holes even
follow a cabinet made wider in FreeCAD's property editor), the drilling plan PDF, the hole list, the DXF, G-code, edge,
horizontal, sheet and woodWOP programs (each checked before it is written), the hardware list and cost, the labels'
hole counts, labour and the JSON data. A cabinet's own holes change only where a bound part touches it. Commands:
`bound_joints_set`, `bound_joints_reset`, `bound_joints`, `joint_set_*`.

**Quality round (October 2026)**: the visible long edge (L1, the panel model's default band) is the one that does not
lie against a face the part is bound to (a wall, a side), then the front one; the **good face** comes from where the
board is unless the part chooses it — the face away from what it lies against, the top of a lying board (its
underside above 1.5 m), the front face of a standing one (else its left face) — and the cam housings go in the other
face, whichever face the board was placed from. A thickness the panel model does not have takes the material's model
of that thickness, or is refused when the material does not come in it (an older part whose thickness differs is
reported). A board narrower than 10 mm (finished or to saw) is refused; a shelf is not put on pins right above another
board; confirmat 7×50 goes through boards up to 25 mm; cam locks on short joints share one dowel in the middle; a joint
that would cost a cabinet a runner pilot moves first (connectors towards the middle, at least 22.5 mm from the ends);
two wall cleats meeting in a corner do not overlap (the shorter stops 20 mm short); a board standing across a cabinet's
depth is a back only at its rear (or in grooves), otherwise a partition. A bound part whose placing face is gone moves
with its cabinet; copies spread between faces that look away from the space are reported.

**Faces at an angle** (stage BP4): the attic wardrobe under a sloped ceiling, a niche with an angled wall, a corner
filler. A face that ends the board may stand at an angle — a **sloped ceiling**, a wall at an angle, a board turned to
the host — and the board becomes a **trapezoid**, a **triangle** or another convex outline, still a flat panel square
to its placing face (a shelf against a slope gets a **bevelled** back edge). Choose the faces at an angle first: a
direction may have two faces that are not parallel (a wedge), and the other direction closes it with two faces, a
fixed size (the size of the rectangle it is cut from) or *up to where the other faces meet* (a triangle).

- **Sloped ceilings** in the room step (**Sloped ceiling (attic)**: the wall it starts on, the knee-wall height, the
  angle; or two heights through the commands): the ceiling rises into the room until it meets the flat ceiling, the
  see-through walls are cut by it, and it is a face to bind to ("Room ▸ Sloped ceiling 1"). Nothing on a wall may reach
  above it. Change the angle and every board under it follows in the room's one Undo step.
- **Corners**: an end against a face at an angle is **cut along the face** (true contact), **square at the nearest
  point** (simpler for the saw: the board stays clear of the face) or, where two boards meet, cut to the **bisector**
  (a mitre: both boards cut, in one step — also at 90°).
- **Outputs**: the 3D board is its box minus the offcuts (one valid solid, its true volume; STEP the same); the cut
  list keeps the rectangle with the note "kesim: yamuk" and the outline in the sheet plan; DXF, G-code and SVG cut the
  true outline at the saw size (checked like every program; the sheet programs cut the rectangle and say so); labels
  draw the outline; edge bands are measured along the true edges (an angled edge is longer); the notes give every
  angled edge's length and angle and every bevel; the JSON carries the shape and the outline.
- **Joints** on an angled edge follow its true length (a wall cleat along the slope) and a rule that cannot work at
  that angle (shelf pins, cam locks into a slope) is not used, with the reason; a square edge of a trapezoid is jointed
  along its true length, and no hole may come out of an angled edge.
- The page shows the board as "yamuk 1600/1000 × 600 × 18 mm", a small drawing of its outline and the corner choice of
  every end at an angle.

**By clicking** (stage BP2): with **Bound part** chosen, click in the 3D view into the space where the board goes —
on the back of an open cabinet, a side or a shelf you see there, the back of a wall niche, or through a door. Freeniture
finds what closes that space in each direction of the cabinet or wall you clicked (the nearest face looking into it;
for an open front the plane of the sides' front edges; doors and drawer fronts are looked through), lists the faces
with their names and distances, and shows them in the 3D view with the board-to-be, see-through — nothing is made
yet. Choose **Shelf** (lying), **Partition** (standing across) or **Divider** (standing along; **⇅** flips through
them), **Spread** (copies with equal gaps; one sits in the middle) or **On the face** (beyond, centred on or before
the clicked face, with a gap), the copies and the thickness, then press the big **＋ Shelf here** / **＋ Partition
here** / **＋ Divider here**: one Undo step. **⌖** next to a face of the form takes the next face you click in 3D
(**Esc** cancels). A click on a bound board opens it, selects all its copies and shows the faces it is bound to; its
buttons then change it at once, one Undo step each. The simple page shows the click flow and the big buttons, the face
lists stay one click away (**Alt+1…5**, **Show all settings** opens them). The lesson **Bound part: a shelf in a
niche** walks through it.

### Your own templates

Design a cabinet once — a cabinet of Freeniture with bound shelves and partitions and their joints, or bound parts only
standing in a **box of faces** — and keep it as **your own template**, to make it again later at other sizes; the bound
parts follow by their faces.

- **Save as template…** (**Template ▾** on the bound part page, the toolbar, the Freeniture menu, or the end of the
  template list): choose
  what to keep — the selected cabinet with its bound parts, the selected bound part with what it stands on, or the
  whole project —, a name, a category and a description, and the values to ask when it is made again: width, height
  and depth always (with the smallest and largest you allow), and the number of copies, the step or the gap of each
  bound part (e.g. *number of shelves*, under a name of your own). Before saving, Freeniture makes the template again at
  its own sizes and compares every board (place, size, edge bands, grain) and every joint (rule, outcome, holes) with
  your design: only a template that comes out the same is saved. A face of anything outside (a wall of the room, the
  floor, another cabinet) is refused with the reason, or — when you tick it — turned into a face of a box of faces: a
  partition in a niche between the floor, the ceiling and two walls becomes a template of its own size. The cabinet
  keeps its parts, part exceptions and hardware; the bound parts keep their copies of their panel models and joint
  rule sets.
- **Make it again**: your templates are in the **Template** list under **— Own templates —**, each with a picture
  drawn from its boards. Choosing one asks for its values (each with its range) and where it goes — like a cabinet:
  the next free place of the run, against a wall of the room, or at a position — and shows the result while you type
  (a value that does not fit is refused with the reason before anything is built). **＋ Create** makes the cabinets,
  the box of faces and the bound parts with their joints in **one Undo step**.
- **Own templates…**: every template with its picture; use, rename, duplicate, delete, and **export** a file to share
  with another workshop. An **import** checks that every template in the file can be made and never replaces one of
  yours without asking (a template that differs can be kept beside yours as a copy). The library is a file in your
  user data folder (`own_templates.json`, format `mobilya-own-templates`; the previous file is kept as `.bak`).
- **＋ Box of faces** (**Template ▾** on the bound part page): six faces looking into a box of the size you give, to design in when there
  is no cabinet; bind the sides, top, bottom and shelves to its faces. It is no board (nothing is cut, listed or
  drilled); made larger in FreeCAD's property editor, its bound parts follow.

The lesson **Your own template** (Lessons…) goes through it in five steps. Commands: `own_template_save`,
`own_template_create`, `own_template_list`, `own_template_describe`, `own_template_rename`,
`own_template_duplicate`, `own_template_delete`, `own_template_import`, `own_template_export`, `face_box_create`,
`face_box_update`, `face_box_delete` ([docs/API.md](docs/API.md)).

### Learning Freeniture: lessons, picture tips, keyboard, languages

- **Lessons** (**🎓 Lessons** under the yellow help box, **Lessons…** on the toolbar and in the menu): eight short
  lessons of 5–7 steps inside FreeCAD — your first cabinet; doors, drawers and one part changed by clicking it; a
  kitchen with a sink, a dishwasher, a hob and its hood; drilling plan, labels, sheet plan and CNC programs; a
  solid-wood table with its joints and stock list; supplier hinges and inches; a bound shelf clicked into a niche
  that follows the cabinet (stage BP2); your own template (stage BP5). A green box at the top of the panel
  says what to do with a small drawing, an orange frame shows the control, and **Next** lights up only when the
  step is really done: the lesson reads its own project through the command layer's read commands (a cabinet
  500 mm wide, a shelf one hole up, a hood above the hob…). Every lesson works in a project of its own, so your
  projects are never touched; **Leave the lesson** saves it (FreeCAD user data folder, `Freeniture/lessons/`) and
  brings your project back, **Resume where I left** goes on — also after FreeCAD was closed.
- **Tips with a picture**: on the door gap, front fit, plinth and its setback, grooved back, shelf pin row,
  minifix and confirmat (pilot hole), hinge, runners, handle holes, framed door, worktop overhang and cut-out, and in
  *This part* on edge bands and grain, the tooltip is a small drawing made by the program (light and dark themes),
  one plain sentence and — with the simple interface off — the expert's numbers, taken from Freeniture's own rules.
  **Ctrl+F1** shows it from the keyboard.
- **Keyboard and reading**: **Ctrl+Enter** presses Add or Apply, **Alt+1…9** opens a step of the form, **Tab** goes
  through a step from top to bottom; buttons that show only a sign (−, +, ▲, 110°) carry a name for screen readers;
  **Text size…** (100, 115, 130 %) — the panel still fits a 1366 × 768 screen.
- **More languages**: every catalogue `mobilya/translations/<code>.json` present appears in **Language…** (with how
  much is translated); `python tools/i18n_kit.py coverage | template <code> | merge <code> <file>` helps a
  translator — see [CONTRIBUTING.md](CONTRIBUTING.md). No machine translations are shipped.

### Install

Needs **FreeCAD 1.0 or newer** (Windows, Linux or macOS). Nothing else: no other workbench and no
extra Python packages.

1. Install [FreeCAD](https://www.freecad.org), start it once and close it.
2. Download Freeniture: on this page **Code → Download ZIP**, then unzip it into a folder you keep (for example
   `Documents\Freeniture`). FreeCAD runs Freeniture from that folder, so do not delete or move it afterwards.
   With git: `git clone https://github.com/mustafakrkmz/Freeniture-for-FreeCAD.git`.
3. On Windows double-click **`Install.cmd`** in that folder (if Windows warns about an unknown publisher:
   *More info → Run anyway*). On Linux or macOS run `python3 tools/install.py` in that folder.
   It asks first (type **y**, then Enter), then links the folder into the `Mod` folder of your FreeCAD; FreeCAD 1.1
   and newer keep their add-ons per version and are found by themselves (`--mod-dir` names another folder).
4. Restart FreeCAD and pick **Freeniture** in the workbench list.

To update, download the ZIP again and unzip it over the same folder (with git: `git pull`), then restart FreeCAD.
To remove, run the same command with `--uninstall`: it removes only the link, the folder and your data stay.
Once published, Freeniture will also be found in *Tools → Addon manager*.

### Use

1. Open FreeCAD and choose **Freeniture** in the workbench list.
2. Press **New project**.
3. Work through the numbered steps on the left. Start with **1. Cabinet type and name**: pick a
   template; it fills the form at once. Change values with − / + or type them and press Enter.
4. Press **＋ Add cabinet**. The next cabinet lines up next to the previous one.
5. Pick a cabinet in the list (or click a board in 3D) to change it, then press **✓ Apply changes**.
   Part identities are kept, so FreeCAD links and expressions keep working.
   To change one part only (a shelf, a door, a handle), click it: **This part** opens beside the 3D view.
6. Open **Drawings and lists** for the drawing, holes, cut list, sheet plan, hardware and cost tabs
   and their exports. **3D view** goes back to the model.

Sizes are in mm (or inches, see *Catalogues and units*): X width, Y depth, Z height. The cabinet depth includes the back panel; doors and
drawer fronts are added in front. CNC files go into a new folder with one DXF per panel face, seen
from outside with (0,0) at the lower-left corner. Layers: `OUTLINE`, `DRILL_D<dia>_Z<depth>`,
`DRILL_D<dia>_THROUGH`, `COUNTERSINK_…`, `POCKET_15DEG` (drilled with a jig, not on the CNC) and
`GROOVE_W<width>_Z<depth>` (a milled groove as a closed rectangle).
Dimensions follow the common 32 mm system and European hardware (Minifix 15, dowel Ø8×30,
confirmat 7×50, Ø35 hinge cup 22.5 mm from the edge at 110°, 21.5 mm at 165°, 20.5 mm at 95°;
framed-door groove 10 mm; edge profile 20 mm; back groove 8 mm deep, 18 mm in from the rear edge;
worktop 20 mm in front of the doors; sink cut-outs 560×460, 760×460, 860×480 and hob cut-outs
560×490, 750×490 mm, at least 50 mm from the worktop edges and 100 mm from its ends and joints);
check them against your supplier's catalogue.

Prices you enter in the **Cost** tab are stored only on your computer, in FreeCAD's user data
folder (`Freeniture/materials.local.json`); updates never overwrite them, every save keeps the previous file as
`materials.local.json.bak`, and a file that cannot be read (after a hand edit) is never saved over: Freeniture says so
and keeps it until you fix it. Exports replace an existing file only after asking; the old one is kept as `.bak`.

### Commands, scripts and batch jobs

Everything the panel does is also available as a **command** with checked JSON arguments
([docs/API.md](docs/API.md)): for a script in FreeCAD's Python console, for a batch file that builds
many cabinets and writes the cut list without opening a window, and as the ground for a future
assistant. A command is refused with the same message as the panel when something cannot be built,
can be **previewed** first (`dry_run`: parts, IDs, warnings, without changing anything) and is one
Undo step. Exports never overwrite a file unless asked, and then keep the old one as `.bak`.

```text
freecadcmd tools/mobilya_headless.py --pass order42.json     # a batch, no window
freecadcmd tools/mobilya_headless.py --pass order42.json -- --dry-run   # check only, on a throw-away copy
python -m mobilya.api --catalogue commands.json              # every command with its schema
```

Freeniture has no AI and opens no network connection; describing furniture in words (plan stage 8) is not
part of it yet.

### Status

Version 0.5 with stage B (front fit, framed doors, hinge angles, handle types, legs), stage C
(partitions, corner units, open modules, grooved backs, fillers, worktops) with its follow-ups
(drawers in chosen bays, sink and hob cut-outs, long worktops split at joints, L shelf cleats, runs
from a left-hand corner), stage D (solid-wood tables, coffee tables, benches and chairs) and stage E
(production outputs: part IDs, CSV formats, banding list, labels with barcodes and QR codes, CNC DXF,
G-code and SVG with machine profiles, labour and quote, TechDraw pages, open JSON project data) and
its follow-ups E+ (production numbers that are never reused, sheet and edge-hole programs, tool
grouping with time estimates, numbered quotes with a history, a label field editor, labour
calibration from measured times, 3D views on the drawings) and E++ (horizontal drilling unit
programs, second-side programs after turning a part over, free router nesting with parts in worktop
cut-outs, the ISO FANUC-style dialect, freely placed label fields, labour factors per cabinet type and
material) and stage M (experimental woodWOP MPR files for Homag machines, checked against the 3D drilling
plan by an independent reader, and an independent G-code check with CAMotics).
Cabinet and solid-wood furniture are tested in a real FreeCAD (see [docs/](docs)). Stage K adds
kitchen room planning: walls with windows, doors and columns, runs against the walls, appliance slots
and appliance cabinets, kitchen checks and the room drawing; its follow-ups K+ add islands and
peninsulas, mitred worktops on walls at any angle, decor end panels, corner wall cabinets in the room,
hoods from their datasheet, appliances checked against the service points and the room's TechDraw page.
Stage O1 adds per-part exceptions (the model layer, kept in the file, with orphans that
wait for their part) and O2 makes them by clicking a part ("This part", multi-select, marks on changed parts,
native FreeCAD edits kept as part settings). Stage F adds the catalogues: supplier hinge and runner systems (Blum,
Hettich, Grass, Samet and your own library files) drilled as their datasheets say, material libraries per country
and sizes in millimetres or inches. Stage BP1 adds bound parts: boards sized and placed by the faces around them
(shelves, partitions, copies spread or repeated), following those faces in Freeniture and natively in FreeCAD; BP3 joints
every face of them to what it is bound to (cam locks, dowels, confirmat, shelf pins, grooves, wall fixings) with holes
in both boards, from the workshop's rule sets; BP4 lets them end against faces at an angle (trapezoids and triangles
under a sloped attic ceiling, bevels, mitres) with the true outline in 3D and in the CNC programs; BP5 keeps a
design of them as the workshop's own template (a cabinet with its bound parts, or bound parts in a box of faces),
checked to rebuild identically and made again at other sizes in one Undo step. BP2 makes them by clicking into a space in the 3D view.
Stage G teaches it: guided lessons inside FreeCAD, tips with drawings, keyboard and text size,
and the tools for translators.

### Licence

Free and open source: Copyright (C) 2026 Mustafa Korkmaz, licensed under **GPL-3.0-or-later**
([LICENSE](LICENSE)), with additional terms on the name "Freeniture" ([NOTICE.md](NOTICE.md)). Anyone may use it
freely, in paid work too; whoever passes it on must pass on its source code, and changed versions need another name.
Contributions are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md).

Drilling conventions were cross-checked against the
[Woodworking workbench](https://github.com/dprojects/Woodworking) by Darek L (MIT), which
Freeniture does not need at run time.

---

## Türkçe

**Freeniture'ı ilk kez mi kullanıyorsunuz?** Resimli [başlangıç kılavuzunu](docs/KILAVUZ.md) okuyun (English: [start guide](docs/GUIDE.md)). FreeCAD içinde Freeniture araç çubuğundaki **Kılavuz** onu açar.

Kapak tasarımcısı **Formniture** de ikinci bir tezgâh olarak birlikte gelir: her ölçüde kapağa kemer, katedral, göbek,
keskin köşeli V hat, derz ve cam yeri. Freeniture'da bir kapağa tıklayıp **Formniture'da düzenle** deyin; tasarım tek
Geri Al adımıyla dolaba geri gelir.

### Kimin için

Mobilya yapan herkes için: ilk rafını yapan amatör, mutfak fiyatlayan küçük atölye, delikleri CNC'ye
gönderen fabrika, 32 mm sistemini anlatan öğretmen. Panel numaralı adımlarda sade sorular sorar;
uzman kullanıcı yine her ölçüye, gerçek FreeCAD modeline ve standart dosya biçimlerine ulaşır.

### Neler yapar

- **Gövde**: yanlar, alt/üst tabla, arkalık, eşit aralıklı raflar; dolap **baza**, **ayarlı
  ayaklar** (60–250 mm, geniş dolapta ortada da ayak) veya **ayar ayakları** (8–40 mm, M8 burç
  deliğiyle) üzerinde durur.
- **Kapaklar** (1–6 adet, kapak boşluğu ve menteşe yönü) ve **çekmeceler** (eşit bölünmüş ön yüz veya sabit
  klapa yüksekliği, kapakların altında ya da üstünde; ray boşluklu çekmece kutusu ve iç derinliğe
  sığan en uzun standart ray).
- **Raf ve dikme girintisi, varsayılanlar (Ekim 2026)**: *İç düzen*'de "Raf girintisi var" bütün rafları önden içeri
  alır (5 mm adımlarla; istenen değer yazılabilir); *Bu parça* tek bir rafı ya da bir ara dikmeyi yan tablaların
  önünden içeri alır, "Rafları eşitle" işaretliyse dikmenin iki yanındaki raflar da onunla içeri girer (menteşe ya da
  çekmece rayı taşıyan dikme önde kalır; sabit raflar bağlandıkları dikmenin önüne çıkmaz). Ön pim sırası raf ya da
  dikmeyle birlikte geriye kayar (ön kenarın her zaman 32 mm arkasında). Yeni dolapta raflar yan tablalarla aynı
  hizadadır, üst tabla yanların üstüne bindirilir (*Üst tabla*: üstünde ya da arasında) ve baza girintisi 20 mm'dir;
  önceki dolaplar ve 1.0 sürümlü proje dosyaları 5 mm raf geri çekmesini ve yanların arasındaki üst tablayı korur.
- **Kapak haritası**: kapak sayısı 0 iken her bölmenin raflar arasındaki her boşluğu *Kapaklar ve kulplar*
  adımındaki haritada bir hücredir. Bir boşluğa tıklayın (daha fazlası için Ctrl+tık), sonra hepsine tek kapak
  (bir sütun boşluk, yan yana bölmeler ya da bir blok boyunca birleşik) ya da her birine kapak ekleyin veya kapakları
  birleştirin, ayırın, kaldırın. Seçili kapak **gömme ya da yüzeyde** olur (önünü kapattığı raf veya dikme kapak
  kalınlığı kadar içeride olmalı) ve **solda, sağda, üstte ya da altta** menteşelenir; üst ve alt (yukarı/aşağı
  açılır) yalnız o kenar boyunca sabit bir levha varsa (üst tabla, alt tabla, ara tabla, sabit raf). Menteşe kenara göre
  seçilir: gövde kenarı üstünde düz, sonraki kapakla ortak levha üstünde (aynı dikmede iki kapak) yarım deve boynu,
  gömmede tam deve boynu; hırdavat listesi her birini ayrı yazar. Haritadaki bir kapağın arkasındaki çekmece geride
  durur.
- **Her parçaya kanal, lamba ve delik**: *Bu parça* ▸ *İşlemler* her levhaya kanal (seçilen kenardan uzaklığı,
  genişliği, derinliği, tam boy ya da başlangıç–uzunluk), kenar boyunca lamba ya da delik (tek ya da aralıklı sıra,
  yüzde ya da kenara) ekler. A/B yüzleri ve L1/L2 (uzun), S1/S2 (kısa) kenarları dolabın diliyle adlandırılır ("Ön
  kenar", "Sağ yüz (iç)"). Bir bağlantı deliğine (Minifix, kavela, menteşe tabanı, raf pimi) denk gelen ya da levhadan
  taşan işlem nedeniyle reddedilir; işlemler 3B modelde, delik planında ve CNC dosyalarında açılır. **Şablonlar**: bir
  parçanın işlemlerini bir adla saklayın ve başka parçalara uygulayın (``part_operations``).
- **Raflar arasındaki çekmeceler**: klapaları boşluğun içinde ya da yan tablalara bindirilmiş (dolap ya da bölme
  genişliğinde; kapakların arkasında her zaman içeride), derinlikleri (sığan ray boyları) ve tabanları çakma, kanallı
  (10 mm yukarıda) ya da lambalı; dolap formunda, bağlı parça tıklama kutusunda ("＋ Bu boşluğa çekmece") ve tek bir
  çekmece için *Bu parça*'da. Kanallar delik planında ve CNC dosyalarındadır.
- **Ara dikmeler ve bölmeler**: en çok 4 ara dikme iç hacmi eşit ya da verilen genişlikte bölmelere
  ayırır (son bölme kalanı alır). Her bölmeye aynı kapaklar (0–2) gelir; çekmeceler her bölmeye ya da
  yalnız işaretlenen bölmelere gelir, diğer bölmelerde raflar ve kapaklar kalır; raflar her bölmede
  aynı ya da bölmeye göre farklı olabilir. Ara dikmeler alt ve üst tablaya yanlar gibi
  bağlanır ve 32 mm sistemine göre delinir; iki yüzde aynı yükseklikteki pim delikleri boydan boya
  delinir, iki yüzdeki bağlantı, ray vidası ve menteşe tabanları kaydırılır; levhanın içinde
  birbirine değmez.
- **Köşe dolapları**: **L köşe** (iki kol; kenar kenara kavelalanan dikdörtgen tablalardan yapılır,
  her rafın arka köşesinin altında çıta olur, menteşe tabanları delinmiş bir çift katlanır kapakla
  kapanır) ve **kör köşe** (bir ucu diğer sıranın arkasında kalır, kör panelle kapanır; diğer sıranın
  kapak hizasında köşe dolgusu olur; kapak köşenin tersine açılır). Köşesi sağda olan dolaptan sonra
  yeni dolaplar diğer duvar boyunca, döndürülmüş olarak dizilir (U'da iki kez döner); köşesi solda
  olan dolapta "diğer duvar boyunca" seçilince dolaplar köşeden başlayarak o duvara dizilir. Hem alt
  hem üst sıra döner.
- **Arkalık ve açık modüller**: arkalık arkaya vidalanır, arka kenardan 18 mm içeride açılan
  **kanala geçer** (kanal delik planında, CNC dosyalarında ve 3B deliklerde yer alır) ya da **açık**
  bırakılır; o zaman her bölmenin üstünde bir kuşak olur. Açık raflar ve uç modüller kapaksızdır.
- **Dolgular**: solda veya sağda duvara, üstte tavana kadar kapak hizasında dolgu parçaları; her
  biri dolabın içinden vidalanan bir çıtaya yapıştırılır.
- **Tezgâh**: bu seçeneği açık olan, yan yana duran bütün alt dolapları tek tezgâh kaplar; köşede de
  döner (alın birleşimli). Kalınlık, taşma ve malzeme seçilir; tezgâh 3B modelde ve STEP dosyasında
  gerçek bir parçadır, kesim listesinde, levha planında (tezgâh boylarına göre) ve maliyette yer alır.
  **Eviye ve ocak delikleri** (yaygın ölçüler ya da kendi ölçünüz, ortalı ya da konumu verilmiş) 3B
  tezgâha oyulur. Tezgâh boyundan (4080 mm) uzun dolap sırası, kesiğin yanına değil, bir dolap yanı ya da ara
  dikmesi üstünde birleştirilerek bölünür; birleştirme cıvataları sayılır, her birleşim listelenir.
- **Kapak bindirmesi**: kapak ve klapalar için **tam bindirme**, **yarım bindirme** veya **gömme**.
  Gömme kapaklar gövdenin içinde, ön yüzle aynı hizada durur; raflar, ara tabla ve çekmece kutuları
  geri çekilir, menteşe tabanı ve raylar buna göre delinir.
- **Kapak tipi**: **düz** veya **çerçeveli (shaker)**: iki dikme, iki kayıt ve kanalda yüzen orta panel; kesim
  listesinde her parça gerçek kesim ölçüsüyle ayrı satırdır. **Profil birleşimi**: düz (kayıtlar tam boy dikmelerin
  arasında, her uçta iki Ø8 kavelayla) ya da gönye (dördü de tam boy, köşelerde 45° kesik, 3B'de de); çerçeveli ya da
  camlı bir kapak *Bu parça*'da kendi profil enini ve birleşimini de alır.
- **Menteşeler**: 95°, 110° veya 165° (geniş açı). Kol tipi (düz, yarım kıvrık, gömme) bindirmeden
  gelir, açı kap deliğinin kenara uzaklığını belirler; çerçeveli kapakta dikmeye delinir.
- **Kulplar**: **çubuk kulp** (32 mm katı aralık), **düğme kulp**, alüminyum **profil kulp**
  (deliksiz; kapak profil kadar kısalır) veya **bas-aç** (32 mm hattında mekanizma, yaysız menteşe,
  çekmece raylarında bas-aç ünitesi). Kulp, profil, bas-aç ve ayaklar modelde ve STEP dosyasında
  gerçek 3B katılardır; çizimlerde görünür, aksesuar listesinde sayılır.
- **Parçaya özel ayarlar**: kurallardan sonra tek tek parçalar farklı yapılabilir ve dolap bunu parçanın
  kimliğiyle hatırlar: 32 mm'lik pim sırasında kaydırılan, pim yerine sabitlenen ya da hiç konmayan raf; öbür
  yandan menteşelenen, çerçeveli, ortası cam (camcıdan) ya da hiç konmayan kapak; bir kapakta ya da klapada başka
  kulp, kulpsuz ya da daha yukarıda/aşağıda kulp; bir levhada başka malzeme, bant ya da desen yönü. Delikler, kesim
  listesi, etiketler, aksesuar, maliyet, çizimler, CNC dosyaları ve STEP bunu izler; hiçbir üretim numarası
  değişmez. Olmayacak bir ayar nedeniyle birlikte reddedilir (çekmeceye çarpan raf, arkasında yan olmayan
  menteşe, klapadan taşan kulp); sonraki bir değişiklikle parçası kalkan ayar silinmez, parça geri gelince
  yine uygulanır. Panel seçili dolabın ayarlarını **Kurala dön** düğmesiyle listeler (her biri tek Geri al adımı).
  Ara dikmeli dolapta her bölme kendi raflarını, kapaklarını ve çekmecelerini numaralar (`door_b2_1`); bir
  bölmedeki değişiklik başka bölmenin parçalarının adını değiştirmez.
- **Tıkla ve değiştir ("Bu parça")**: 3B görünümde ya da ağaçta bir rafa, kapağa, kulba ya da levhaya tıklayın
  (ya da **Parça seç**): panel o parçada neyin değişebileceğini sade sözlerle ve büyük düğmelerle gösterir:
  32 mm'lik pim sırasında **▲ Bir delik yukarı** / **▼ Bir delik aşağı**, *pimli* ya da *sabit*, *bu rafı koyma*;
  menteşe solda ya da sağda, düz, çerçeveli ya da camlı kapak (kendi profil eni, düz ya da gönye birleşimiyle); çubuk, düğme ya da kulpsuz ve **▲ 10 mm yukarı**;
  malzeme, kenar bandı ve desen. Uzmanlar tam değeri yazar (Tab sonraki alana geçer, Enter uygular). Her ayarın
  altında kuralın değeri yazar, **Kurala dön** özel ayarı kaldırır. Aynı türden birkaç parçayı Ctrl+tık ile seçin
  (bir bölmenin bütün rafları, üç kapak): birlikte değişirler; her basış tek Geri al adımıdır, olmayacak bir
  değişiklik nedeniyle reddedilir. Değiştirilen parçalar tanınır: 3B'de turuncu kenar çizgisi (kapatılabilir),
  ağaçta ✎, kesim listesinde ve raporda ✎ sütunu, çizimlerde işaret ve açıklaması. FreeCAD'in kendisinde
  taşınan ya da malzemesi değiştirilen bir parça parçaya özel ayar olarak önerilir (**Bu, parçaya özel ayar
  olarak kalsın mı?**) ya da tek adımda kurala göre geri konur.
- **Proje**: bir FreeCAD belgesinde birden çok dolap; alt ve üst dolap sıraları kendiliğinden yan
  yana dizilir ve köşe dolabında döner; ad, X/Y/Z konum, 0/90/180/270° dönüş; kopyala, sil;
  FreeCAD'in kendi Geri al/Yinele'si.
- **Şablonlar**: mutfak alt, üst, çekmeceli ve kapak+çekmece; kitaplık, gardırop, komodin, TV ünitesi,
  ayaklı shaker mutfak alt dolabı, kulpsuz üst dolap, ayar ayaklı gömme kapaklı konsol, profil kulplu
  çekmece dolabı, L köşe alt dolabı, kör köşe alt dolabı, ara dikmeli açık kitaplık, ara dikmeli
  gardırop.
- **Bağlantı ve delikler**: Minifix + kavela, konfirmat, kavela + tutkal veya 15° cep vidası.
  Hareketli raflar 32 mm sisteminde pimlenir ve yerine girecek ölçüde kesilir: her yandan 1 mm kısa, ön kenardan 5 mm
  içeride (kapak kulplarının vida başları önünden geçer) ve arkalıktan 5 mm kısa; sabit raflar bağlantı ve tam iç ölçü
  alır. Her rafın pimleri ve ayar delikleri 37 mm hattında, o rafın çevresinde 32 mm arayla dizilir; farklı rafların
  sıraları ve menteşe tabanları tek bir kesintisiz ızgara değildir (sıra delik makinesi her raf için ayarlanır).
  Menteşeler gövde önü ile taban hattı arasındaki her levhadan kaçar (evye altında ön kayıt orada dik durur), kapak
  kulpları da vida başlarını kapağın arkasındaki sabit bir levhanın ön kenarından uzak tutar (o kaydın altına iner).
  Tüm delikler (menteşe kabı
  ve tabanı, raf pimi, bağlantı elemanları, ray kılavuz delikleri, çekmece kutusu ve klapa vidaları, kulp,
  bas-aç tabanı, ayar ayağı burcu)
  tek bir delik modelinden üretilir; çizim, liste ve CNC dosyaları hep tutarlıdır. Çakışma, sığ delik
  ve ince levha uyarılır; çakışan raf pimi 32 mm kaydırılır. Delikler 3B modele de oyulabilir.
- **Çıktılar**: kesim listesi (bitmiş ve kesim ölçüsü, kenar bandı, desen yönü) CSV; testere payı ve
  kenar traşlamalı giyotin levha planı; aksesuar adetleri; kendi fiyatlarınızla maliyet; gerçek ölçekli
  A4 teknik çizim PDF; delik planı PDF; CNC için panel yüzü başına DXF (katman adında çap ve derinlik)
  ve delik listesi CSV; üretim raporu PDF; STEP; FCStd.
- **Yazarken kontroller**: raf sehimi (bölme bölme), geniş/uzun kapak, dar raf aralığı, levhaya
  sığmayan parça, devrilme riski, yamulabilecek yüksek arkalıksız dolap, yüksek dolapta tezgâh.
- **Herkes için**: büyük − / + düğmeleri (atölye adımlarıyla), fare tekerleği hiçbir değeri
  değiştirmez, alanlar yalnız gerektiğinde görünür, sarı kutu bulunduğunuz alanı açıklar, hataya
  düşüren seçimler baştan engellenir. **Sade arayüz** FreeCAD'in uzman panellerini gizler; tek
  tıkla geri gelir.
- **Mutfaklar**: odanın duvarları, pencereleri, kapıları ve kolonları, duvarı izleyen dolap sıraları, boşlukta
  ya da cihaz dolabında cihazlar, düzeltmesini söyleyen mutfak kontrolleri (bkz. *Mutfak: oda ve cihazlar*).
- **Diller**: Türkçe ve İngilizce. Freeniture FreeCAD'in dilini izler; araç çubuğundan değiştirilebilir.

### Masif ahşap mobilya

Panelin üstünde **Masif ahşap mobilya**'yı seçin (bir projede dolaplar ve masif mobilyalar birlikte
olabilir). Rehberli formun kendi adımları vardır: tür ve ad, ölçüler, ayaklar, kuşaklar ve alt
kayıtlar, tabla (sandalyede oturak ve sırt), birleştirmeler, ahşap, konum.

- **Türler ve şablonlar**: yemek ve çalışma masası, sehpa, bank ve sandalye; her biri için 3–4 şablon
  (4 ve 6 kişilik yemek masası, çalışma masası, köy masası; raflı, kare ve torna ayaklı orta sehpa;
  yemek bankı, raflı antre bankı, kısa bank; çıtalı yemek sandalyesi, kayıtlı mutfak sandalyesi, konik
  ayaklı sandalye).
- **Parçalar**: her parça sabit rolü olan ayrı bir FreeCAD katısıdır (`leg_fl`, `apron_front`, `top_3`,
  `back_slat_2`…): kare ayaklar, seçtiğiniz genişliği aşmayan eşit tahtalardan tutkallanmış tablanın
  altında kuşaklar, taşmalar, alt kayıtlar (iki uçta, H şeklinde veya dört yanda), sehpa ve banklarda
  çıtalı alt raf; sandalyede ön ayaklar, oturağın üstünde sırt açısı kadar geriye yatan (geniş
  tahtadan kesilen) sırt dikmeleri, oturak kayıtları, sırt kayıtları veya çıtaları ve sırt dikmelerinin
  arasından arka oturak kaydının üstüne kadar uzanan, dikmelerin çevresinden oyulmuş oturak. Oturak
  mevsimle önden arkaya çalışır: arkada yuvarlak, önde oval deliklerden vidalanır (kolçaklı sandalyede
  oturağı içinden yükselen ön ayaklar önde tutar; arkada oval delik, sırt dikmelerinde çalışmasının yarısı
  kadar boşluk).
- **Birleştirmeler** 3B modele zıvana deliği ve zıvana olarak oyulur (her parça tek, geçerli bir katı
  kalır): **zıvana** (kayıt kalınlığının üçte biri, en yakın keski ölçüsü; omuzlar; kayıt ayağın
  tepesiyle aynı hizadaysa topuk; zıvana deliği 2 mm daha derin), **kavela** (çapı kaydın yarısı
  kadar, 32 mm arayla, iki parçada delik; her zaman en az iki, aralarında en az 2 Ø: alçak kayda daha
  ince kavela, 30 mm'nin altındaki kayda zıvana) veya **çatal zıvana** (ayağın tepesi yarılır, kuşağın
  tüm yüksekliği girer). Bir ayağa iki yandan giren zıvanalar arasında 2 mm kalır; zıvana boyu (ön ve
  arka ayaklara) otomatik ya da sığan en büyük değere kadar seçilir. Birleştirmeleri yapılamayan parça
  reddedilir. Kontroller: zıvana deliği yanında kalan et, ayağa göre zıvana boyu, başka parçaya giren
  zıvana, iç içe geçen parça veya delikler, 125 mm'den geniş tek zıvana (çift zıvana yapın).
- **Ayaklar**: kare, kuşağın altında iki iç yüzü **konik**, ya da **torna** (kayıtların birleştiği
  yerler kare kalır). Konik ayaklarda alt kayıt olmaz; kayıt hiçbir zaman eğik yüze gelmez.
- **Tabla bağlantısı**: kuşak üstüne gömülen 8 tipi bağlantı sacları ya da kuşaktaki kanala oturan ahşap
  takozlar; ikisi de tablanın çalışmasına izin verir. Mevsimlik çalışma (en × tür katsayısı × %4
  rutubet farkı) bağlantının karşıladığı miktarla karşılaştırılır.
- **Kereste listesi**: net ölçüler (zıvanalar dahil), boy, en ve rende paylı kaba ölçüler (kalınlık
  bir üst biçilmiş kereste kalınlığına yuvarlanır), lif her zaman boyuna, m³ ve board feet, fire payıyla
  alınacak kereste, verim, yoğunluktan ağırlık ve türe göre m³ fiyatından maliyet. Ahşap takozlar ve
  sandalye köşe takozları artıktan kesilen parçalar olarak listelenir.
- **Ağaç türü kataloğu**: meşe, kayın, dişbudak, ceviz, kiraz, akçaağaç, kestane ve çam; yoğunluk,
  çalışma katsayısı ve elastisite modülüyle, levhalarla aynı katalogda. **Masif ahşap → Kereste
  fiyatları** sekmesinde girdiğiniz m³ fiyatları bu bilgisayarda saklanır, üzerine yazılmaz.
- **Çıktılar**: **Masif ahşap** sekmesi (canlı ön, yan, üst görünüş ve birleştirme detayı, kereste
  listesi, birleştirmeler ve kontroller, aksesuar, kereste fiyatları), gerçek ölçekli A4 yatay teknik
  çizim PDF (ön, yan, üst görünüş, birleştirme detayı, notlar, antet), kereste listesi CSV, üretim
  raporu (çizimler, kereste listesi, alınacak kereste, birleştirmeler, kontroller, aksesuar) ve STEP.
- **Tasarım kontrolleri**: ayaklar arasında tabla sehimi, raf çıtası sehimi, ayak narinliği, tablanın
  ucuna veya yanına yaslanınca devrilme; sandalyede geriye yaslanma, ön kenara ve yana oturma. Freeniture
  yapıldığı gibi hesaplanır: parçaya özel ayarla değişen kuşak ya da alt kayıt ve kendi ağacından bir parça
  (çalışması, rijitliği) hesaba girer; ağırlık, kereste listesindeki gibi takozları da içerir.
- **D+ aşaması**:
  - **Kurallardan sonra tek parça** (parçaya özel ayar): mobilyayı seçin, **Tek bir parçayı değiştir…**'e
    basın, parçayı seçip değiştirin — düz olmayan zemin için bir ayak daha uzun ya da kısa (±30 mm, tabla
    düz kalır), bir kuşak daha yüksek, alçak, kalın ya da ince, bir alt kayıt kaydırılmış (zıvana deliklerini
    şaşırtmak için), boyutu değiştirilmiş ya da her ayakta bir alt kayıt kalacak şekilde çıkarılmış, bir raf
    çıtası, sırt çıtası ya da ara sırt kaydı çıkarılmış, herhangi bir parça başka ağaçtan (kereste listesi,
    ağırlık, maliyet, renk izler). Her değişiklik tek Geri al adımıdır, dosyada ve JSON'da saklanır;
    yapılamayanlar gerekçesiyle reddedilir, kuralların kaldırdığı parçaların ayarları korunur.
  - **Birleştirmeler**: iki kuşağın bir ayakta buluştuğu yerde **uçları gönyeli zıvanalar** (ikisi de karşıya
    geçer, uçları 1 mm aralıkla 45° kesilir, daha uzun olurlar); alt kayıtlarda **geçme** ve **kamalı geçme
    zıvanalar** (iki testere yarığı, kereste listesinde parça olarak iki 5° kama, zıvana deliği ayağın lifi
    boyunca genişletilir); sehpa ayaklı masalarda **kilit kamalı zıvanalar** (tutkal yok, masa sökülür).
    Birleştirme detayı bunları çizer.
  - **Sehpa ayaklı masalar** (3 şablon): iki basma yüzeyli tabanlar, tabanlara ve taşıyıcı kayıtlara
    zıvanalı dikmeler, dikmelerden geçen orta alt kayıt, tabla taşıyıcılara tabla tahtalarının kendi
    ağacının çalışmasına göre boyutlanmış oval deliklerden vidalı (yerleşik tablonun bilmediği ağaca en çok
    çalışanınki; kataloğunuzdaki değer daha uzun delik istiyorsa kontrol söyler).
  - **Kolçaklı sandalyeler** (2 şablon): ön ayaklar oturağın oyuğundan kolçak dikmesi olarak yükselir,
    kolçaklar sırt eğimine göre kesilip sırt dikmelerine zıvanalanır.
  - **Dışa açık ayaklar**, bileşik açıyla (uçlarda ve yanlarda 0–10°; kare ya da konik ayak): kuşaklar dik
    kalır, omuzları ve zıvana delikleri açıyla kesilir; çizim üst ve taban kesimleri için testere açılarını
    verir; devrilme kontrolü tabanların durduğu yerden yapılır.
  - **Kalas kesim planı**: her parça kaba ölçüsüyle aldığınız ya da elinizdeki kalaslara, lif kalas boyunca,
    atölye sırasıyla (çatlak uçları kes, enine kes, boyuna yar, boya kes) yerleşir; verim ve basılabilir
    kesim föyü (**Masif ahşap → Kesim planı PDF**).

### Üretim çıktıları

Ana çıktılar açık ve belgelenmiş biçimler kullanır (CSV, JSON, DXF, G-kodu, SVG, PDF, STEP ve
FreeCAD'in kendi TechDraw sayfaları). M aşamasından beri bir makine üreticisinin kendi program biçimi
**deneysel** çıktı olarak eklendi: Homag makineleri için woodWOP MPR; gerçek bir makinede denenene kadar
"Deneysel — makinede denenmeden üretime vermeyin" diye işaretlidir.

- **Parça kimlikleri**: üretilen her parça `M1-D3-07` gibi kısa bir kimlik alır: proje kodu
  (**Üretim** sekmesinde yazılır ve proje dosyasında saklanır; değiştirene kadar `M1`), dolap (`D3`)
  ya da masif parça (`S1`) numarası ve sabit bir tablodan parça numarası (`01` sol yan, `05` arkalık,
  `1nn` nn. raf, `1bnn` b. bölmenin nn. rafı, `5nn` nn. kapak, `6nn` çekmece klapası…, bkz. `mobilya/domain/production.py`).
  Başka dolaplar eklense, silinse ya da adı değişse de kimlik değişmez. Yeni dolap ya da parça
  numarasını proje dosyasında tutulan ve hiç geri gitmeyen bir sayaçtan alır; silinen bir dolabın
  numarası (etiketleri hâlâ atölyede olabilir) bir daha verilmez, kopyalar yeni numara alır, eski
  dosyalar numaralarını korur. Aynı kimlik kesim listesinde, etiketlerde, CNC dosya adlarında, delik
  listesinde, delik planında ve çizimlerde yazar.
- **Kesim listesi CSV biçimleri** (Kesim listesi sekmesi, hatırlanır): *genel* (tüm sütunlar, sonda
  yeni `part_id` sütunu), *ebatlama optimizasyonu* (`Length,Width,Quantity,Material,Thickness,Label,
  Grain,CanRotate,EdgeL1,EdgeL2,EdgeW1,EdgeW2,…`; kesim ölçüleri, virgül ayraç, ondalık nokta) ve
  *Excel* (başlıklar sizin dilinizde, ondalık virgül ve noktalı virgül).
- **Bantlama listesi** (Üretim sekmesi): her parçanın hangi kenarları bantlanır (L1 ön uzun kenar,
  L2 diğer uzun kenar, W1/W2 uçlar), bant türü ve kalınlığı, bant türü başına metre (uç kesimi için
  +%10); CSV olarak kaydedilir.
- **Etiketler** (Üretim sekmesi): A4 3 × 8, 2 × 7, 3 × 7 ya da kendi ızgaranızda etiket sayfaları
  veya 100 × 50 ve 80 × 40 mm rulo etiketler, PDF olarak. Her etikette kimlik, parça adı, dolap ve
  proje, bitmiş ölçü, malzeme ve kalınlık, bantlama şeması, desen yönü oku, delik sayısı, kimliğin
  Code 128 barkodu, `kimlik;proje` QR kodu ve isteğe bağlı firma adı ve logosu vardır. Tüm parçalar,
  formdaki dolap ya da masif parça veya tek malzeme seçilebilir; kısmen kullanılmış sayfada
  istenen etiketten başlanır. **Etiket alanları…** etikette hangi satırların, hangi sırada (▲ ▼) ve
  hangi boyda yazacağını, barkod, QR kod, bant çizimi ve firmanın olup olmayacağını seçer; üç hazır
  düzen (standart, büyük kimlik ve ölçü, sade) ve canlı önizleme vardır; düzeniniz saklanır.
  **Alanları serbest yerleştir** etiketi bir çizim tahtasına çevirir: bir alanı taşımak için
  sürükleyin, boyutlamak için sağ alt köşesinden çekin (1 mm ızgaraya oturur; 0,5 / 2 mm ya da kapalı
  da olur) veya X, Y, genişlik ve yüksekliğini mm olarak yazın; her alan bulunduğu yerden başlar,
  barkod ya da QR kod okunamayacak kadar küçülürse veya taşınan alanlar üst üste binerse Freeniture
  uyarır. Barkod ve QR kodlayıcılar düz Python'dur ve yayımlanmış referans örneklerle test edilir.
- **CNC** (Delikler sekmesi): delikli her yüz için **DXF** (artık tezgâh kesimleri üstten, birleşim
  cıvata cepleri alttan da), 3 eksen routerlar için **G-kodu** (GRBL, LinuxCNC/Mach ya da ISO FANUC
  tarzı: her programda `%` ve bir O numarası, her sayıda ondalık nokta, `T… M06` ile `G43 Z… H…`,
  milisaniye bekleme; ISO 6983-1 ve FANUC 0i kılavuzlarına göre) ve
  her yüzün takım yollarıyla **SVG önizlemesi**. **Makine profili…** sıfır köşesini, aynalamayı,
  uzun kenarı X'e çevirmeyi, birimi (mm/inç), katman adlarını, kontrol ünitesini, güvenli yüksekliği,
  devir ve ilerlemeli takım tablosunu, malzemeye göre ilerlemeyi ve isteğe bağlı, köprülü dış hat
  kesimini (kesim ölçüsünde) ayarlar. Her G-kodu programı yazılmadan önce benzetilip denetlenir:
  dış hat kesimi dışında panel dışına hareket yok, boydan boya delik ve kesimler dışında levhadan
  derin kesim yok, güvenli yüksekliğin altında hızlı hareket yok. **Her programı önce makinenizde
  boşta deneyin.** Varsayılan profil ve yalnız DXF ile dosyalar öncekiyle aynıdır (adlarının başında
  artık parça kimliği var). Her program her takımı bir kez takar (önce matkaplar, dış hat frezesi en
  son) ve delikleri kısa bir yolla gezer; panel ve README takım değişimi sayısını, gruplamanın kaç
  değişim kazandırdığını ve tahmini makine süresini gösterir (boşta hız ve takım değişim süresi makine
  profilinde).
- **Levha programları** (Delikler sekmesi, seçenek): levha planındaki her levhaya tek bağlamada
  delen ve kesen bir program: levhadaki parçaların tüm delik, kanal ve kesikleri, sonra her parça
  freze dışında kalacak şekilde kesilir, önce küçükler, en büyüğü en son; parçaları **köprüler** ya da
  son geçişte kesilen bir **alt zar** tutar (vakumlu tabla) (Makine profili ▸ Levhalar). Testere
  planı parçalar arasında freze çapından az boşluk bırakıyorsa router levhaları o boşlukla yeniden
  yerleştirilir. Her program levha kimliğini (`M1-SH01`), parçaları kimlikleriyle ve başka yerde
  yapılacak işleri (öbür yüz, kenar delikleri, cep vidaları) yazar ve benzetilip denetlenir: levha
  dışına çıkış yok, başka parçaya giren takım yok, her parça köprüleri dışında tamamen ayrılır, kendi
  işleri bittikten sonra. Her levhaya bir SVG resmi ve **sheets.pdf** (levha başına bir sayfa: barkod
  ve QR ile kimlik, kesim sırasıyla numaralı parçalar, parça listesi) yazılır. Makine profili ▸
  Levhalar ▸ *Router levhalarını yerleştir: serbest* router levhalarını testere kesimine bağlı
  kalmadan yerleştirir (küçük parçalar büyüklerin arasındaki boşluklara, aynı levhadan parçalar sığarsa
  tezgâhın eviye ya da ocak kesiminin içine: bunlar kesimden önce kesilir); her yerleşim, hiçbir iki
  parça router aralığından yakın olmasın diye denetlenir. Rapordaki levha planı testere kesimleriyle
  kalır.
- **İkinci yüzler** (Delikler sekmesi, levha programlarıyla): iki büyük yüzünde de işi olan parça,
  altta kalan yüz için ikinci bir program alır. Levha programından sonra parçayı profildeki makine
  ekseni etrafında çevirin (*X etrafında*: ön kenar arkaya gider; *Y etrafında*: sol kenar sağa
  gider), sıfır köşesini dayamalara yaslayıp çalıştırın: delikler delik planında yazan yere gelir,
  parça ters çevrilmiştir, asla aynalanmaz (her parça için denetlenir). Levha sayfası ve README her
  parçanın ikinci programını yazar; birleşen tezgâhların altındaki cıvata cepleri de ikinci yüzdür.
- **Kenar programları** (Delikler sekmesi, seçenek): panel kenarlarındaki delikler (kavela, minifix
  pimi, konfirmat kılavuz deliği) için **dik bağlama** G-kodu: X boyunca bir dayama cetveli ve sol
  ucunda boy dayaması; panel delinecek kenarı üstte kalacak şekilde dik durur; X0 = dayama, Y0 =
  cetvel, Z0 = kenarın üstü. Her program cetvele yaslanacak yüzü ve dayamaya gelecek ucu yazar
  (Makine profili ▸ Dik bağlama, tablaya sabit bir bağlamanın yerini girer). Böyle bir bağlama yoksa
  yatay delme ünitesi kullanın (aşağıda): kenarın DXF'i ve holes.csv eskisi gibi kalır.
- **Yatay delme** (Delikler sekmesi, seçenek): **yatay delme ünitesi** olan router için kenar deliği
  olan her panele bir program (X ya da Y boyunca yatan matkaplar; Makine profili ▸ Yatay ünite:
  matkaplar, çapları, devir, ilerleme, uzanma ve yönleri, deliğin kenarın ne kadar dışından
  başlayacağı ve ünitenin matkabın ne kadar altına uzandığı). Panel kendi yüz programındaki gibi aynı
  yüzü üstte ve aynı köşede yatar, böylece ikisi tek bağlamada çalışır; kontrol noktası matkabın
  ucudur (düzeltmeler takım tablosunda, `G43 H`; GRBL her değişimde durur). X+ yönüne bakan matkap
  delerken +X'e ilerler, yani −X'e bakan kenarı deler; birden çok yönü olan matkap, programın
  çevirmenizi istediği açı kafasıdır. Her program benzetilip denetlenir: matkap deliklerinin içi ve
  ekseni dışında panele değmez, her delik delik planında yazan yere derinliğine kadar delinir,
  matkabın uzanabildiğinden derin olmaz, tablaya inmez.
- **Homag için woodWOP MPR — deneysel** (Delikler sekmesi ▸ *woodWOP MPR (Homag)*; Makine profili ▸
  Makine üreticisi biçimleri): `MPR` klasöründe her panel tarafına bir woodWOP programı.
  `<parça kimliği>__<dolap>__<parça>__1.mpr` en çok işi olan yüzü üstte tutar (levhadakiyle aynı yüz):
  o yüzün dikey delikleri (`BohrVert`), bütün kenar delikleri (`BohrHoriz`, yatay delme ünitesi için),
  kanallar ve cepler (`Tasche`; kenara çıkan kanal kenarı 10 mm geçer) ve tezgâh kesimleri (içinden
  kontur frezeleme); `__2.mpr` parça X ya da Y etrafında çevrildikten sonraki öbür büyük yüz (Makine
  profili ▸ Levhalar ▸ Parçaları çevir), asla aynalanmaz. X boy boyunca, Y en boyunca, Z0 alt yüz;
  cepler ve kesimler girdiğiniz freze takım numarasını kullanır (varsayılan 101, HOMAG'ın kendi
  örneklerindeki numara). Her dosya yazılmadan önce bağımsız bir okuyucuyla geri okunur ve 3B delik
  planıyla karşılaştırılır (konum, çap, derinlik, yüz, delme yönü, ikinci tarafın çevrilişi); farklı
  olan yazılmaz. Kaynaklar: HOMAG'ın MPR4x biçim açıklaması ve woodWOP 9.0.152'nin yazdığı dosyalar.
  Biesse CIX ve SCM Xilog yazılmıyor: açık kaynaklardaki tarifler hangi yüzün hangisi olduğunu ve
  referans köşesini söylemiyor.
- **CAMotics ile bağımsız G-kodu denetimi** (`python tools/camotics_check.py --pictures`): yüz, levha,
  kenar, yatay delme ve ikinci yüz programlarını GRBL, LinuxCNC ve FANUC tarzı denetleyiciler için
  ücretsiz CAMotics benzetim programından geçirir (kendi yorumlayıcısı ve kesim benzetimi), hareketlerini
  Freeniture'ın benzetimiyle karşılaştırır ve benzetilen parçayı delik planıyla denetler (her delik, kanal
  ve kesimde derinlik, deliklerin yanında üst yüzün sağlamlığı, kaldırılan hacim, levhadaki her parçanın
  serbest kalması); CAMotics penceresinde açılacak `.camotics` projeleri ve sonucun resimlerini yazar.
- **İşçilik ve teklif** (Maliyet sekmesi): ebatlama, bantlama, delik, kanal, tezgâh kesim ve
  birleşimleri, montaj, aksesuar montajı ve masif birleştirmelerden atölye süresi; işlem başına saat
  ücreti ve hazırlık süresi (fiyatlarınızla saklanır); genel gider, kâr ve KDV; müşteri, tarih,
  geçerlilik, firmanızın bilgileri (ad, adres, telefon, vergi numarası) ve ödeme/teslim koşullarınız (**Firma ve
  koşullar ▸**, teklifler arasında saklanır), müşterinin okuyacağı kalem açıklamaları (ölçü, gövde levhası,
  malzemesiyle kapak ve çekmeceler, kulp) ve toplamlarla **teklif PDF'i** (isterseniz iç maliyet dökümüyle). Her teklif
  bir numara alır (`T-2026-0001`; ön ek sizin, her yıl yeniden 1'den) ve **Teklif geçmişi…** içinde
  saklanır (kullanıcı veri klasörünüzde; bir teklifin üzerine asla yazılmaz): durumunu seçin (taslak,
  gönderildi, kabul, ret), PDF'ini yeniden yazın, yeni teklif olarak kopyalayın ya da müşteri ve
  notlarını kullanın. **Zaman çizelgesi CSV** işlem başına Freeniture tahminini ve ölçtüğünüz dakikalar
  için boş bir sütunu yazar; **Ölçülen süreler…** doldurulmuş çizelgeleri okuyup işlem başına bir
  çarpan önerir, önceki ve sonraki sapmayı gösterir; yalnız işaretlediğiniz çarpanlar kullanılır.
  *Dolap başına* seçilince çizelgede her dolap (tezgâhlar, masif parça) ve işlem için türü (alt, üst,
  boy, çekmeceli, köşe, açık, cihaz dolabı…) ve malzemesiyle bir satır vardır; birkaç doldurulmuş
  çizelgeden Freeniture işlem çarpanının üstüne dolap türü ve malzeme başına da çarpan önerir (her biri en
  az 3 kayıttan), satır satır sapmayı şimdi ve işaretli çarpanlarla gösterir.
- **FreeCAD çizim sayfaları** (Üretim sekmesi): seçili dolap, seçili masif parça ya da tüm proje
  için doğal TechDraw sayfaları: standart ölçekte ön, üst ve yan görünüş, genel ölçüler, sağda
  izometrik görünüş ve doldurulmuş antet. TechDraw'da düzenleyip FreeCAD'in kendi PDF, SVG ya da DXF
  dışa aktarımıyla kaydedin.
- **Çizim PDF'lerinde 3B görünüş**: her dolap ve masif çizim sayfasının sağında parçalardan çizilmiş,
  gölgeli bir izometrik resim vardır ("Perspektif görünüm", ölçeksiz), kapaklar kapalı; kapaklı
  dolaplarda kapaksız küçük bir resim de (teknik çizim sekmesinde seçenek). Torna ve konik ayaklar
  olduğu gibi çizilir. Görünüşler ona yer bırakan en büyük ölçeği alır; notlar kutusuna sığacak kadar
  küçülür; hiçbir şey üst üste binmez.
- **Açık proje verisi** (Üretim sekmesi): tüm proje tek bir JSON dosyasında (parametreler, kimliği,
  ölçüleri, malzemesi, bantları, desen yönü, delik ve kanallarıyla her parça, tezgâhlar, aksesuarlar,
  maliyet); biçimi `mobilya/data/project.schema.json` JSON şemasında tanımlıdır. **Proje JSON içe
  aktar…** projeyi aynı parça kimlikleriyle yeni bir belgede yeniden kurar.

### Mutfak: oda ve cihazlar

Panelin üstünde **Oda ve cihazlar**'ı seçin; mutfak olmayan projelerde hiç görünmez. Altı numaralı
adım, sade sözcükler ve akla yatkın varsayılanlar (görüntüler İngilizce bölümde):

1. **Hazır mutfaklar**: tek adımda 3,6 m düz mutfak, 3,0 × 2,3 m L mutfak, 3,0 m paralel mutfak ya da
   4,2 × 3,8 m adalı mutfak (su, gider ve prizler işaretli) — oda, dolaplar, cihazlar; sonra istediğinizi
   değiştirin.
2. **Oda ve duvarlar**: biçimi seçin (tek duvar, L, U, paralel) ve yalnız duvar uzunluklarını yazın.
   Duvar 1, odada dururken solunuzdaki duvardır; ötekiler saat yönünde sıralanır. Kalınlık, yükseklik
   ve köşe açısı (varsayılan 90°) bir tık ötede.
3. **Pencere, kapı, kolon**: pencere, kapı (menteşe tarafı, içeri/dışarı açılış; açılma alanı çizilir),
   kolon, duvar nişi, tesisat kutusu ya da priz, su, gider, gaz noktası; her biri duvar başından ölçülen
   birkaç alanla. Kutular duvara sığmayan değeri kabul etmez.
4. **Cihazlar**: ne istediğinizi (buzdolabı, bulaşık makinesi, fırın, mikrodalga, ocak, eviye,
   davlumbaz, çamaşır makinesi, ocaklı fırın) ve bir model seçin; program gerekeni yapar ve doğru
   duvarda ilk boş yere koyar:
   - solo buzdolabı, çamaşır makinesi, bulaşık makinesi ya da bacalı davlumbaz için **dolap sırasında boşluk**;
     tam ankastre bulaşık makinesi ön panel (kesim listesinde, menteşesiz) ve önünde baza alır, tezgâh
     üstünden geçer;
   - ankastre fırın (alt ya da boy dolabı), fırın + mikrodalga, ankastre buzdolabı (178/122/88 cm niş,
     bir ya da iki kapak) ya da gömme davlumbaz için **cihaz dolabı**: niş cihaza göre ayarlanır,
     çevresindeki tablalar arkaya 50 mm kala biter ve hava için cihazın arkası açık kalır; altında
     çekmeceler, üstünde kapak ve raflar;
   - sığdığı bir alt dolabın tezgâhına **ocak ya da eviye** deliği (fırın varsa ocak onun üstüne gider).
5. **Ada ya da yarımada** (K+): bir duvardaki dolap sırasının karşısında **ada** ya da bir dolap sırasının
   ucundan (kör köşe dolabından sonra) odaya dönen **yarımada**. Uzunluğunu, sıraya geçiş koridorunu ve
   oturma tarafı olup olmadığını verin; kutular odaya sığana kadar gider (her yanda geçiş kalır), sığmayan
   hiçbir şey önerilmez. Dolaplarının arkasına dekor panel, görünen uçlarına dekor yan panel gelir; tezgâh
   bar tabureleri için arkadan 300 mm taşar.
6. **Kontrol ve duvara sığdırma**: ne yapılacağını söyleyen kısa cümleler, örneğin *"Duvarda 37 mm boşluk
   kalıyor: sağa 37 mm dolgu eklendi"*. Bir düğme dolap sıraları ile duvarlar arasındaki boşlukları dolguyla kapatır
   (ya da bir dolabı genişletir). Kontroller: pencere önünde, kapının açılma alanında ya da kapı önünde
   duran, kolona çarpan, duvardan uzun dolap sırası; pencere denizliğine fazla yakın tezgâh; pencere altında,
   boy dolabına, buzdolabına ya da duvara 300 mm'den yakın, davlumbazsız ya da davlumbazı 650 mm'den alçak
   ocak; eviyeden uzak bulaşık makinesi; duvara doğru açılan buzdolabı kapağı; köşede bulaşık makinesi ya
   da fırın kapağı; cihazına küçük gelen niş ya da boşluk; iç içe giren birimler. K+ ile: ada ve yarımada
   çevresindeki geçişler (çalışılan önde en az 1000 mm, uçlarda ve arkada 900 mm, oturanların arkasında
   800 mm; bir düğme adayı kaydırır); teknik föyünün istediğinden alçak davlumbaz (gazlı ocakta daha yüksek;
   bir düğme yukarı asar), tavana yetmeyen ya da sığmayan baca; odada tesisat noktaları işaretlenince her
   cihaz onlara göre: eviye, bulaşık ve çamaşır makinesine yakında su ve gider, gazlı ocağa gaz, fırın,
   ocak, buzdolabı, davlumbaz ve mikrodalgaya priz; eviyenin ya da ocağın hemen yanında priz olmaz.

Oda varken her yeni dolap bir duvara dayanır (**9. Konum**: otomatik ya da duvar ve başından uzaklık);
dolap sıraları L ve U köşelerde döner, köşe dolapları (alt dolaplar ve K+ ile L ve kör köşe üst dolapları)
köşeye gider ve sıra orada döner, bir duvar değişince ona dayalı dolaplar da onunla kayar. Dik açıyla
birleşmeyen duvarlarda tezgâhlar kendi yönünde levhalardır; iki sıranın birleştiği yerde **gönye**
kesilir (kesim listesi levhanın kesildiği dikdörtgeni tutar; 3B model, DXF ve G-kodu gönyeli şekli, cıvata
yuvaları gönyeye dik, notlar açıyı verir). Tezgâh boy dolabına dik kesilip silikonla biter, ucu görünen
yerde uç bandı alır; dolap sırasının görünen uçlarını **dekor yan paneller** (kapak malzemesi, yerden üste,
kapaklarla aynı hizada) kapatır, kesim listesinde yer alır ve içeriden vidalanır. Duvarlar gerçek açıklıkları olan yarı saydam FreeCAD katılarıdır; cihazlar 3B'de,
çizimlerde ve STEP'te gri yer tutuculardır ama kesim listesine, levha planına ve maliyete girmez.
**Oda** sekmesi planı ve odadan görünen her duvarı (ve her adayı) gösterir, **oda çizimi PDF**'ini (geçişleri
ölçülü plan, gerçek ölçekte duvar ve ada görünüşleri) kaydeder, odanın FreeCAD'e özgü **TechDraw
sayfasını** yapar (tek standart ölçekte plan ve görünüşler, tek Geri al adımı), **cihaz listesi**ni (CSV;
üretim raporunda da özetlenir) kaydeder ve
**cihaz kataloğu**nu tutar: her ölçüyü değiştirin ya da kendi modelinizi ekleyin; fiyatlarınızın
yanında saklanır, güncellemeler üzerine yazmaz.

Varsayılan cihaz ölçüleri (Avrupa; cihazın montaj kılavuzuyla doğrulayın): fırın nişi 560–568 ×
595–600 × 550 mm (600 yapılır); kompakt fırın 450–455; mikrodalga nişi 362–382 (38 cm, 380 yapılır) ve
450–455 (45 cm); tam ankastre bulaşık makinesi 60/45 cm, 815–875 mm yükseklik; ankastre buzdolabı nişi
1772–1788 (1780 yapılır), 1218–1224, 874–880 mm, 560–570 genişlik, 550 derinlik; solo buzdolabı 60/70 cm
(boşluk 620/720), gardırop tipi 91 cm (940); çamaşır makinesi 60 cm, 850 mm yükseklik; ocak 60/75/90 cm
(delik 560×490, 750×490, 860×490), gazlı ocak 60 cm (560×480); eviye delikleri 560×460, 760×460, 860×480;
bacalı davlumbaz 60/90 cm, ocaktan en az 650 mm yukarıda (gazlıda 750), Ø150 baca, bacasıyla 640–1100 mm
yükseklik; üst dolapta gömme davlumbaz 60 cm, üstündeki tablalarda Ø160 baca deliği. Davlumbaz alanları
(baca, ocağın üstündeki yükseklik, bacayla yükseklik) katalogda sütundur: davlumbazınızın teknik föyündeki
değerleri oraya yazın.

### Kataloglar ve birimler

**Kataloglar ve birimler…** (araç çubuğu, menü ve Aksesuar sekmesindeki düğme) üç sekmedir:

- **Aksesuar**: Türkiye'de kullanılan üreticilerin menteşe ve çekmece rayı sistemleri, ürün kodları ve her
  değerin alındığı katalogla (baskısıyla) — **Blum** (CLIP top BLUMOTION 110° INSERTA ve vidalı, 105° vidalı;
  TANDEM plus BLUMOTION 560H), **Hettich** (Sensys 8645i TB 45 ve TH 52; Actro 5D L, Quadro V6 YOU M),
  **Grass** (Tiomos 110°; Dynapro 40 kg) ve **Samet** (Master Soft-Close 45/48, Star 48; SO Class 46 mm
  bilyalı, SmartFull gizli ray). Sistemi dolabın *Kapaklar ve kulplar* ile *Çekmeceler* adımlarında, yeni
  dolaplar için varsayılan olarak ya da **projenin tüm dolapları** için bir kerede seçin (tek Geri al adımı).
  Freeniture standardı (üreticisiz) varsayılan olarak kalır; siz seçmedikçe hiçbir şey değişmez. Bir sistemle:
  menteşe kapları, kap dübelleri ve montaj tabanı delikleri teknik föydeki gibi delinir — kap kenar mesafesi
  ve taban, üreticinin bindirme kuralından gelir (örn. Blum: bindirme = 11 + kap kenar mesafesi − taban
  mesafesi), kapak dolabın bindirmesini tam kapatır; gizli raylarda çekmece kutusu kataloğun istediği gibi
  olur (iç genişlik − 42 mm, ray boyu − 10 mm, taban ray için yukarıda) ve arka kanca delikleri açılır;
  aksesuar listesi ürün kodlarını gösterir, maliyet fiyatı ürün koduna göre alır. Dolap sistemin bir
  kopyasını dosyasında saklar: kütüphane güncellemesi kaydedilmiş bir tasarımı asla değiştirmez. Bir
  tedarikçinin ya da başka bir atölyenin **kütüphane dosyası** (JSON, `mobilya/data/hardware/*.json`
  biçimi) içe aktarılır — kataloğunuzda olan hiçbir şey sormadan değiştirilmez — kendi sistemleriniz de
  başkaları için dışa aktarılır.
- **Malzemeler**: ülkelere göre levha kütüphaneleri — **Türkiye** (Kastamonu Entegre, AGT, Yıldız Entegre,
  Starwood: gerçek levha ölçüleri 2800×2100, 3660×1830, 2800×1220, 2440×1830 ve kalınlıkları; MDF lam, yonga
  levha, parlak, mat lake, folyo, akrilik, kompakt laminat) ve **Avrupa ve uluslararası** (Egger 2800×2070,
  Pfleiderer, Finsa, 4 × 8 ft kontrplak). Malzeme listelerine eklenir; hazır adlar (Suntalam, Laminat
  Tezgah…) kalır. Fiyat hiçbir zaman verilmez: fiyatlar sizindir.
- **Birimler**: milimetre (varsayılan), inç kesirli (23 5/8″) ya da ondalık (23.625″). Paneldeki ölçü alanları,
  kesim listesi, etiketler, çizimler, oda çizimi, rapor ve teklif ölçüleri bu birimde gösterir; her zaman
  başka bir birim yazabilirsiniz: `600 mm`, `60 cm`, `23 5/8`. Levha ve bant kalınlıkları, aksesuarlar ve
  delikler (32 mm sistemi) mm kalır; model, JSON verisi, delik planı, DXF ve G-code dosyaları her zaman mm'dir
  (makinelerin birimi).

Her kütüphanenin değerleri kaynaklarıyla `mobilya/data/hardware/*.json` dosyalarında listelenir;
satın aldığınız aksesuarla karşılaştırın.

### Bağlı parçalar

**Bağlı parça**, ölçüsü ve yeri yazılan koordinatlardan değil çevresindeki yüzlerden gelen bir levhadır: dolabın
iki yanının iç yüzleri arasında bir raf, altı ile üstü arasına eşit dağıtılmış dört raf, odadaki bir nişte zeminden
tavana iki duvar arasında bir bölme, başka bir bağlı parçanın üstünde bir raf. **Mobilya türü**'nde **Bağlı
parça**'yı seçin, sonra yüzleri listelerden seçin (nesne ▸ parça ▸ taraf, örn. "Dolap 1 ▸ Sol Yan ▸ iç yüz"):

- **Yerleşim**: oturduğu yüz, boşluğu ve levhanın o düzlemde nerede durduğu (ötesinde, ortasında, berisinde); ya da
  bir başlangıç ve bir bitiş yüzü arasına **eşit dağıtılmış** kopyalar ya da bir yüzden adım adım, iki yüzün
  ortasında adım adım veya verilen uzaklıklarda **tekrarlanan** kopyalar.
- **A yönü** ve **B yönü**: bir ilk yüz (boşluğuyla), sonra ikinci bir yüz — ölçü yüzleri izler — ya da ilk yüzün
  dışına veya içine doğru sabit bir ölçü.
- **Levha modeli** (malzeme, kalınlık, bantlı kenarlar L1 L2 W1 W2 ve bant kalınlığı, desen, iyi yüz): kataloğun
  levhaları (ve seçilen malzeme kütüphaneleri) ya da atölyenin kendi modelleri; parça bir kopyasını saklar.

Levha siz yazarken metin olarak görünür; levha olamayacak her şey nedeniyle reddedilir: yüzler arasında yer
kalmaması, levhayı bir yanda açık bırakan yüzler, üst üste binen ya da sığmayan kopyalar, birbirine daire gibi
bağlanmış bağlı parçalar. Bir yüz kayınca — dolap
panelde ya da FreeCAD'in özellik düzenleyicisinde genişletilince, duvar oynayınca, alttaki bağlı parça değişince —
levha aynı Geri al adımında onu izler (yüz FreeCAD'de bir özellikse FreeCAD ifadeleriyle kendiliğinden). Parçası
kalkan yüz (parçaya özel ayarla kaldırılmış bir raf) **yüzü yok** durumuna geçer: levha son ölçüsünü korur, nedeni
gösterilir, parça geri gelince yeniden bağlanır. Bağlı parçaların üretim kimlikleri vardır (`M1-B2-01`); kesim
listesinde, bantlama listesinde, levha planında, maliyet ve teklifte, etiketlerde, raporda, JSON verisinde, STEP'te
ve CNC dosyalarında yer alırlar. Komutlar: `bound_create`, `bound_update`, `bound_delete`, `bound_describe`,
`bound_faces`, `bound_nearest`, `bound_space`, `panel_model_*` ([docs/API.md](docs/API.md)).

**Birleştirmeler** (bağlı parça sayfasının 4. adımı): levhanın her yüzü bağlı olduğu yüze, Freeniture dolaplarını nasıl
birleştiriyorsa öyle bağlanır; delikler **iki** levhaya da açılır:

- bir **kural takımı** levhanın ne olduğuna göre ne alacağını söyler: Freeniture ile gelen *Atölye standardı* rafı
  komşusunun 32 mm sıralarındaki **raf pimlerine** oturtur (önünden ve arkasından 37 mm içeride; dolap yanında
  dolabın kendi sıraları, altında ve üstünde ikişer ayar deliği), bölmeyi **eksantrikle** bağlar (Minifix 15 ve her
  birinin 32 mm yanında bir kavela; ilki bağlantının ucundan 50 mm, aralık en çok 600 mm) ve arkalığı **kanala**
  geçirir (arkalık çevresindeki levhaların içine girer: eksi bir boşluk; kanal 0,5 mm geniş ve 1 mm derin). Başkaları
  da gelir (her yerde eksantrik, kavela ve tutkal, konfirmat vida, bağlantısız); atölye kendi takımlarını kaydeder
  (`joint_set_save`, içe ve dışa aktarılan bir kural dosyası; hiçbir şeyin üzerine sormadan yazılmaz) ve parça bir
  kopyasını saklar;
- **Tüm yüzler** her yüze uyduğu yerde tek bir kural verir; her yüzün (atölyenin dediği gibi adlandırılmış: *sol uç*,
  *arka kenar*, *alt yüz*) kendi kuralı da olabilir: eksantrik, kavela, konfirmat, raf pimi, kanal, yalnız tutkal,
  bağlantı yok;
- **duvara, zemine ve tavana delik açılmaz**: onlara değen yüze aksesuar satırı olarak **duvar çıtası** (raf: 400 mm'de
  bir dübelli çıta) ya da **köşebent** (bölme) gelir;
- sayfa her yüzün neye değdiğini ve ne aldığını (✓ yapıldı, · hiçbir şeye değmiyor, ○ kullanılmadı ve nedeni) ve
  levhanın birleştirmeleriyle küçük bir çizimini gösterir; **Değişiklikleri uygula** tek Geri al adımıdır.

Delikler **hiçbir zaman başka bir delikle buluşmaz**: her birleştirme iki levhadaki deliklerle dolapların kendi
kurallarıyla (ve levhanın içinde her yüzden) denetlenir; buluşacak bir eksantrik ya da kavela sırası bağlantı boyunca
kayar (önce 16 mm, bölmenin sağ yüzündeki traversler gibi); yine delinemeyen bir birleştirme — ya da yüzün alamayacağı
bir kural (çok ince, kapak, duvar, değdiği bir şey yok, vida başları başka bir dolaba dayanıyor) — Geri al adımı
eklenmeden nedeniyle reddedilir. Delikler iki levhanın 3B modeline (bağlı levhanın uç delikleri dolap FreeCAD'in
özellik düzenleyicisinde genişletilince bile onu izler), delik planı PDF'ine, delik listesine, DXF, G-code, kenar,
yatay, levha ve woodWOP programlarına (her biri yazılmadan önce denetlenir), aksesuar listesine ve maliyete,
etiketlerdeki delik sayısına, işçiliğe ve JSON verisine gider. Bir dolabın kendi delikleri yalnız bağlı parçanın
değdiği yerde değişir. Komutlar: `bound_joints_set`, `bound_joints_reset`, `bound_joints`, `joint_set_*`.

**Kalite turu (Ekim 2026)**: görünen uzun kenar (L1, levha modelinin varsayılan bandı) parçanın bağlı olduğu bir
yüze (duvar, yan) dayanmayan kenardır, sonra öndeki; **iyi yüz** parça seçmedikçe levhanın durduğu yerden bulunur —
dayandığı şeyden uzaktaki yüz, yatan levhanın üstü (1,5 m'nin üstünde altı), dikey levhanın ön yüzü (yoksa sol yüzü)
— ve eksantrik yuvaları, levha hangi yüzden yerleştirilmiş olursa olsun öbür yüze açılır. Levha modelinde olmayan bir
kalınlık, malzemenin o kalınlıktaki modelini alır; malzeme o kalınlıkta gelmiyorsa reddedilir (kalınlığı farklı eski
bir parça bildirilir). 10 mm'den dar (bitmiş ya da kesilecek ölçüde) levha reddedilir; bir raf başka bir levhanın hemen
üstünde pime oturtulmaz; 7×50 konfirmat en çok 25 mm'lik levhadan geçer; kısa eksantrik birleştirmelerinde iki
eksantrik ortada tek kavelayı paylaşır; bir dolabın ray kılavuz deliğini götürecek bir birleştirme önce kayar
(bağlantılar ortaya doğru, uçlardan en az 22,5 mm); köşede buluşan iki duvar çıtası üst üste binmez (kısası 20 mm kısa
kalır); dolap derinliğine dik duran levha yalnız arkada (ya da kanalda) arkalıktır, yoksa bölmedir. Yerleşim yüzü
kalkan bağlı parça dolabıyla birlikte taşınır; boşluğa bakmayan yüzler arasına dağıtılan kopyalar bildirilir.

**Açılı yüzler** (BP4 aşaması): eğik tavan altındaki çatı katı dolabı, açılı duvarlı bir niş, bir köşe dolgusu.
Levhayı bitiren bir yüz açılı durabilir — bir **eğik tavan**, açılı bir duvar, ana nesneye göre dönük bir levha — ve
levha **yamuk**, **üçgen** ya da başka bir dışbükey biçim olur; yine yerleşim yüzüne dik, düz bir levhadır (eğime
dayanan rafın arka kenarı **açılı kesilir**). Önce açılı yüzleri seçin: bir yönün iki yüzü paralel olmayabilir (bir
kama), öbür yön onu iki yüzle, sabit bir ölçüyle (kesildiği dikdörtgenin ölçüsü) ya da *öbür yüzlerin buluştuğu
noktaya kadar* (üçgen) kapatır.

- **Eğik tavanlar** oda adımında (**Eğik tavan (çatı katı)**: başladığı duvar, diz duvarı yüksekliği, açı; ya da
  komutlarla iki yükseklik): tavan düz tavana ulaşana dek odaya doğru yükselir, saydam duvarlar ona göre kesilir ve
  bağlanılacak bir yüzdür ("Oda ▸ Eğik tavan 1"). Duvardaki hiçbir şey onun üstüne çıkamaz. Açıyı değiştirin, altındaki
  her levha odanın tek Geri al adımında onu izler.
- **Köşeler**: açılı bir yüze gelen uç **yüz boyunca kesilir** (tam temas), **en yakın noktada gönyesinde** kesilir
  (testerede daha kolay: levha yüzden uzak kalır) ya da iki levhanın buluştuğu yerde **açıortaya** kesilir (gönye
  birleşim: iki levha da aynı adımda kesilir — 90°'de de).
- **Çıktılar**: 3B levha kutusundan kesim artıkları çıkarılmış hâlidir (tek geçerli katı, gerçek hacmi; STEP de öyle);
  kesim listesi dikdörtgeni "kesim: yamuk" notuyla tutar, levha planı biçimi dikdörtgenin içinde gösterir; DXF, G-code
  ve SVG gerçek biçimi testere ölçüsünde keser (her program gibi denetlenir; levha programları dikdörtgeni keser ve
  bunu söyler); etiketler biçimi çizer; kenar bantları gerçek kenarlar boyunca ölçülür (açılı kenar daha uzundur);
  notlar her açılı kenarın uzunluğunu ve açısını, her açılı kesimi verir; JSON biçimi ve dış hatları taşır.
- Açılı bir kenardaki **birleştirmeler** gerçek uzunluğunu izler (eğim boyunca duvar çıtası); o açıda çalışmayan bir
  kural (raf pimi, eğime eksantrik) nedeniyle kullanılmaz; yamuğun gönyeli kenarı gerçek uzunluğunca birleştirilir ve
  hiçbir delik açılı bir kenardan dışarı çıkamaz.
- Sayfa levhayı "yamuk 1600/1000 × 600 × 18 mm" olarak, biçiminin küçük bir çizimiyle ve açılı her ucun köşe
  seçimiyle gösterir.

### Kendi şablonlarınız

Bir dolabı bir kez tasarlayın — bağlı raflarıyla, bölmeleriyle ve birleştirmeleriyle bir Freeniture dolabı, ya da bir
**yüz kutusunun** içinde duran yalnız bağlı parçalar — ve **kendi şablonunuz** olarak saklayın; sonra başka ölçülerde
yeniden yapın, bağlı parçalar yüzlerine göre izler.

- **Şablon olarak kaydet…** (bağlı parça sayfasında **Şablon ▾**, araç çubuğu, Freeniture menüsü ya da şablon
  listesinin sonu): neyin
  saklanacağını seçin — seçili dolap ve bağlı parçaları, seçili bağlı parça ve üzerinde durdukları ya da bütün proje
  —, bir ad, bir kategori ve bir açıklama, yeniden yapılırken sorulacak değerler: genişlik, yükseklik ve derinlik her
  zaman (izin verdiğiniz en küçük ve en büyük değerle), her bağlı parçanın adedi, adımı ya da boşluğu (örn. kendi
  verdiğiniz adla *raf sayısı*). Kaydetmeden önce Freeniture şablonu kendi ölçüleriyle yeniden yapar ve her levhayı
  (yeri, ölçüsü, kenar bantları, deseni) ve her birleştirmeyi (kuralı, sonucu, delikleri) tasarımınızla karşılaştırır:
  yalnız aynısı çıkan şablon kaydedilir. Dışarıdaki bir şeyin yüzü (odanın bir duvarı, zemin, başka bir dolap)
  nedeniyle reddedilir, ya da — işaretlerseniz — bir yüz kutusunun yüzüne dönüştürülür: zeminle tavan ve iki duvar
  arasındaki bir nişte duran bölme kendi ölçüsünde bir şablon olur. Dolap parçalarını, parçaya özel ayarlarını ve
  aksesuarını; bağlı parçalar levha modellerinin ve kural takımlarının kopyalarını saklar.
- **Yeniden yapmak**: şablonlarınız **Şablon** listesinde **— Kendi şablonlarım —** altındadır, her biri levhalarından
  çizilmiş bir resimle. Birini seçince değerleri (her biri aralığıyla) ve nereye gideceği sorulur — bir dolap gibi:
  dolap sırasının sonraki boş yeri, odanın bir duvarı ya da bir konum — ve sonuç siz yazarken gösterilir (uymayan bir
  değer hiçbir şey yapılmadan nedeniyle reddedilir). **＋ Oluştur** dolapları, yüz kutusunu ve bağlı parçaları
  birleştirmeleriyle **tek Geri Al adımında** yapar.
- **Kendi şablonlarım…**: her şablon resmiyle; kullanın, yeniden adlandırın, kopyalayın, silin, başka bir atölyeyle
  paylaşmak için **dışa aktarın**. **İçe aktarma** dosyadaki her şablonun yapılabildiğini denetler ve sizinkilerden
  hiçbirinin yerine sormadan yazmaz (farklı olan bir şablon sizinkinin yanına kopya olarak eklenebilir). Kitaplık
  kullanıcı veri klasörünüzde bir dosyadır (`own_templates.json`, biçimi `mobilya-own-templates`; önceki dosya `.bak`
  olarak saklanır).
- **＋ Yüz kutusu** (bağlı parça sayfasında **Şablon ▾**): verdiğiniz ölçüde bir kutunun içine bakan altı yüz; dolap olmadan içinde
  tasarım yapmak için. Yanları, üstü, altı ve rafları yüzlerine bağlayın. Kendisi levha değildir (kesilmez,
  listelenmez, delinmez); FreeCAD'in özellik düzenleyicisinde büyütülünce bağlı parçaları izler.

**Kendi şablonun** dersi (Dersler…) bunu beş adımda gösterir. Komutlar: `own_template_save`, `own_template_create`,
`own_template_list`, `own_template_describe`, `own_template_rename`, `own_template_duplicate`, `own_template_delete`,
`own_template_import`, `own_template_export`, `face_box_create`, `face_box_update`, `face_box_delete`
([docs/API.md](docs/API.md)).

**Tıklayarak** (BP2 aşaması): **Bağlı parça** seçiliyken 3B görünümde levhanın gireceği boşluğa tıklayın — açık bir
dolabın arkalığına, orada gördüğünüz bir yana ya da rafa, bir duvar nişinin dibine ya da bir kapağın üstüne.
Freeniture tıkladığınız dolabın ya da duvarın her yönünde o boşluğu neyin kapattığını bulur (boşluğa bakan en yakın yüz;
açık önde yanların ön kenarlarının düzlemi; kapakların ve çekmece klapalarının arkasına bakılır), yüzleri adları ve
uzaklıklarıyla listeler, 3B görünümde yapılacak levhayla birlikte saydam olarak gösterir — henüz hiçbir şey yapılmaz.
**Raf** (yatan), **Dikme** (öne dik) ya da **Ara levha** (öne paralel; **⇅** sırayla çevirir), **Eşit dağıt**
(eşit aralıklı kopyalar; tek levha ortaya oturur) ya da **Yüze koy** (tıklanan yüzün ötesinde, ortasında ya da
berisinde, bir boşlukla), adet ve kalınlık seçin, sonra büyük **＋ Buraya raf** / **＋ Buraya dikme** / **＋ Buraya ara
levha** düğmesine basın: tek Geri al adımı. Formdaki bir yüzün yanındaki **⌖**, 3B'de tıklayacağınız bir sonraki yüzü
alır (**Esc** vazgeçer). Bir bağlı levhaya tıklamak onu açar, bütün kopyalarını seçer ve bağlı olduğu yüzleri
gösterir; düğmeleri onu hemen değiştirir, her biri tek Geri al adımı. Sade sayfa tıklama akışını ve büyük düğmeleri
gösterir, yüz listeleri bir tık uzaktadır (**Alt+1…5**; **Tüm ayarları göster** açar). **Bağlı parça: nişe raf**
dersi adım adım gösterir.

### Freeniture'ı öğrenmek: dersler, resimli ipuçları, klavye, diller

- **Dersler** (sarı yardım kutusunun altında **🎓 Dersler**, araç çubuğunda ve menüde **Dersler…**): FreeCAD'in
  içinde 5–7 adımlık sekiz kısa ders — ilk dolabınız; kapaklar, çekmeceler ve tıklanarak değiştirilen tek bir
  parça; eviyeli, bulaşık makineli, ocaklı ve davlumbazlı bir mutfak; delik planı, etiketler, levha planı ve CNC
  programları; birleştirmeleri ve kereste listesiyle masif bir masa; üretici menteşeleri ve inç; bir nişe
  tıklanarak konan ve dolabı izleyen bağlı bir raf (BP2 aşaması); kendi şablonunuz (BP5 aşaması). Panelin üstündeki
  yeşil kutu ne yapılacağını küçük bir çizimle söyler, turuncu çerçeve düğmeyi gösterir; **İleri** yalnızca adım
  gerçekten yapılınca yanar: ders kendi projesini komut katmanının okuma komutlarıyla okur (500 mm genişliğinde bir
  dolap, bir delik yukarı alınmış bir raf, ocağın üstünde bir davlumbaz…). Her ders kendi projesinde çalışır; sizin
  projelerinize hiç dokunmaz. **Dersten çık** dersin projesini kaydeder (FreeCAD kullanıcı veri klasöründe
  `Freeniture/lessons/`) ve sizin projenizi geri getirir; **Kaldığım yerden devam et** sürdürür — FreeCAD kapatılıp
  açılsa bile.
- **Resimli ipuçları**: kapak boşluğu, kapak bindirmesi, baza ve geri çekmesi, kanallı arkalık, raf pimi delikleri,
  minifix ve konfirmat (kılavuz delik), menteşe, raylar, kulp delikleri, çerçeveli kapak, tezgâh taşması ve tezgâh
  deliği ile *Bu parça*'da kenar bandı ve desen yönünde ipucu, programın çizdiği küçük bir resimdir (açık ve koyu
  temada), sade bir cümle ve — sade arayüz kapalıyken — Freeniture'ın kendi kurallarından gelen ustalık ölçüleri.
  Klavyeden **Ctrl+F1**.
- **Klavye ve okuma**: **Ctrl+Enter** Ekle ya da Uygula'ya basar, **Alt+1…9** formun bir adımını açar, **Tab** bir
  adımı yukarıdan aşağı gezer; yalnızca işaret gösteren düğmelerin (−, +, ▲, 110°) ekran okuyucu için adı vardır;
  **Yazı boyu…** (%100, %115, %130) — panel yine 1366 × 768 ekrana sığar.
- **Başka diller**: `mobilya/translations/<kod>.json` kataloğu olan her dil **Dil…** listesinde görünür (ne kadarı
  çevrildiğiyle); `python tools/i18n_kit.py coverage | template <kod> | merge <kod> <dosya>` çevirmene yardım eder —
  bkz. [CONTRIBUTING.md](CONTRIBUTING.md). Makine çevirisi konmaz.

### Kurulum

**FreeCAD 1.0 veya yenisi** yeterlidir (Windows, Linux, macOS); başka bir çalışma ortamı (workbench) ya da
Python paketi gerekmez.

1. [FreeCAD](https://www.freecad.org)'i kurun, bir kez açıp kapatın.
2. Freeniture'ı indirin: bu sayfada **Code → Download ZIP**, sonra ZIP'i saklayacağınız bir klasöre açın (örneğin
   `Belgeler\Freeniture`). FreeCAD Freeniture'ı o klasörden çalıştırır; sonradan silmeyin, taşımayın.
   git ile: `git clone https://github.com/mustafakrkmz/Freeniture-for-FreeCAD.git`.
3. Windows'ta o klasördeki **`Install.cmd`** dosyasına çift tıklayın (Windows "bilinmeyen yayıncı" derse: *Ek bilgi →
   Yine de çalıştır*). Linux ve macOS'ta o klasörde `python3 tools/install.py` çalıştırın. Önce sorar (**e** yazıp
   Enter), sonra klasörü FreeCAD'inizin `Mod` klasörüne bağlar; eklentileri sürüm sürüm tutan FreeCAD 1.1 ve yenisi
   kendiliğinden bulunur (`--mod-dir` başka bir klasör verir).
4. FreeCAD'i yeniden başlatın, tezgâh listesinden **Freeniture**'ı seçin.

Güncellemek için ZIP'i yeniden indirip aynı klasörün üzerine açın (git ile: `git pull`), FreeCAD'i yeniden başlatın.
Kaldırmak için aynı komutu `--uninstall` ile çalıştırın: yalnız bağlantı silinir, klasör ve verileriniz kalır.
Yayımlandığında Freeniture *Araçlar → Eklenti yöneticisi*nde de bulunacak.

### Kullanım

1. FreeCAD'i açın, tezgâh listesinden **Freeniture**'ı seçin.
2. **Yeni proje**'ye basın.
3. Soldaki numaralı adımları doldurun. **1. Dolap tipi ve adı** adımında bir şablon seçin; form
   hemen dolar. Değerleri − / + ile ya da yazıp Enter'a basarak değiştirin.
4. **＋ Dolabı ekle**'ye basın. Sonraki dolap öncekinin yanına dizilir.
5. Değiştirmek için listeden bir dolap seçin (ya da 3B'de bir levhaya tıklayın), sonra
   **✓ Değişiklikleri uygula**'ya basın. Parça kimlikleri korunur; FreeCAD bağlantıları bozulmaz.
   Yalnız tek bir parçayı (bir raf, bir kapak, bir kulp) değiştirmek için ona tıklayın: **Bu parça** açılır.
6. **Çizimler ve listeler** teknik çizim, delikler, kesim listesi, levha planı, aksesuar ve maliyet
   sekmelerini ve çıktılarını açar. **3B görünüm** modele döner.

Ölçüler mm'dir (ya da inç, bkz. *Kataloglar ve birimler*): X genişlik, Y derinlik, Z yükseklik. Gövde derinliği arkalık dahildir; kapak ve
klapalar öne eklenir. CNC dosyaları yeni bir klasöre, panel yüzü başına bir DXF olarak yazılır
(yüze dışarıdan bakılır, sol alt köşe 0,0). Katmanlar: `OUTLINE`, `DRILL_D<çap>_Z<derinlik>`,
`DRILL_D<çap>_THROUGH`, `COUNTERSINK_…`, `POCKET_15DEG` (şablonla açılır, CNC'de delinmez),
`GROOVE_W<genişlik>_Z<derinlik>` (kanal, kapalı dikdörtgen olarak). Katman
adları makinelerin tanıması için İngilizcedir. Ölçüler yaygın 32 mm sistemine ve Avrupa bağlantı
elemanlarına göredir; tedarikçinizin kataloğuyla doğrulayın.

**Maliyet** sekmesine girdiğiniz fiyatlar yalnız bu bilgisayarda, FreeCAD kullanıcı veri klasöründe
(`Freeniture/materials.local.json`) saklanır; güncellemeler üzerine yazmaz, her kayıt önceki dosyayı
`materials.local.json.bak` olarak saklar; elle düzenlendikten sonra okunamayan bir dosyanın üzerine hiç yazılmaz:
Freeniture bunu söyler ve siz düzeltene kadar dosyaya dokunmaz. Dışa aktarmalar var olan bir dosyayı yalnız sorduktan
sonra değiştirir; eskisi `.bak` olarak saklanır.

### Komutlar, betikler ve toplu işler

Panelin yaptığı her şey denetlenen JSON bağımsız değişkenleriyle bir **komut** olarak da kullanılabilir
([docs/API.md](docs/API.md)): FreeCAD Python konsolunda bir betik için, pencere açmadan çok sayıda
dolap kurup kesim listesini yazan bir toplu iş dosyası için ve ileride bir asistanın üzerinde duracağı
zemin olarak. Yapılamayacak bir şey panelle aynı mesajla reddedilir; komut önce **önizlenebilir**
(`dry_run`: parçalar, kimlikler, uyarılar; hiçbir şey değişmez) ve tek bir Geri al adımıdır. Dışa
aktarmalar istenmedikçe dosyanın üzerine yazmaz; istenirse eskisini `.bak` olarak saklar.

```text
freecadcmd tools/mobilya_headless.py --pass siparis42.json   # toplu iş, pencere açmadan
freecadcmd tools/mobilya_headless.py --pass siparis42.json -- --dry-run   # yalnız denetim, atılacak bir kopyada
python -m mobilya.api --catalogue commands.json              # her komut ve şeması
```

Freeniture'da yapay zekâ yoktur ve ağ bağlantısı açmaz; mobilyayı sözle tarif etmek (plan 8. aşama) henüz
onun parçası değildir.

### Durum ve lisans

Sürüm 0.5 + B aşaması (kapak bindirmesi, çerçeveli kapak, menteşe açıları, kulp tipleri, ayaklar)
+ C aşaması (ara dikmeler, köşe dolapları, açık modüller, kanallı arkalık, dolgular, tezgâh) ve
eklemeleri (seçili bölmelerde çekmece, eviye/ocak kesiği, uzun tezgâhın bölünmesi, L raf çıtası, sol
köşeden başlayan dolap sırası) + D aşaması (masif ahşap masa, sehpa, bank ve sandalye) + E aşaması (üretim
çıktıları: parça kimlikleri, CSV biçimleri, bantlama listesi, barkodlu ve QR kodlu etiketler, makine
profilli CNC DXF, G-kodu ve SVG, işçilik ve teklif, TechDraw sayfaları, açık JSON proje verisi) + E+
eklemeleri (asla yeniden kullanılmayan üretim numaraları, levha ve kenar deliği programları, süre
tahminli takım gruplama, numaralı teklifler ve geçmişi, etiket alanı düzenleyici, ölçülen sürelerle
işçilik ayarı, çizimlerde 3B görünüş) + E++ eklemeleri (yatay delme ünitesi programları, parça
çevrilince ikinci yüz programları, tezgâh kesimlerine de parça koyan serbest router yerleşimi, ISO FANUC
tarzı G-kodu, serbest yerleştirilen etiket alanları, dolap türü ve malzeme başına işçilik çarpanları)
+ M aşaması (Homag makineleri için deneysel woodWOP MPR dosyaları, bağımsız bir okuyucuyla 3B delik
planına karşı denetlenmiş, ve CAMotics ile bağımsız G-kodu denetimi):
dolap ve
masif mobilya gerçek FreeCAD'de test edildi. K aşaması mutfak planlamasını ekler: pencere, kapı ve
kolonlu duvarlar, duvara dayalı dolap sıraları, cihaz boşlukları ve cihaz dolapları, mutfak kontrolleri ve oda
çizimi; K+ eklemeleri ada ve yarımada, her açıdaki duvarda gönyeli tezgâh, dekor yan paneller, odada köşe üst
dolapları, teknik föyden davlumbaz, tesisat noktalarına göre cihaz kontrolleri ve odanın TechDraw sayfasını
getirir. O1 aşaması parçaya özel ayarları ekler (model katmanı, dosyada saklanır; parçası kalkan
ayar parçasını bekler); O2 onları parçaya tıklayarak yaptırır ("Bu parça", çoklu seçim, değişen parçalarda
işaret, FreeCAD'de yapılan değişikliği parçaya özel ayar olarak saklama). F aşaması katalogları ekler: teknik
föylerine göre delinen tedarikçi menteşe ve ray sistemleri (Blum, Hettich, Grass, Samet ve kendi kütüphane
dosyalarınız), ülkelere göre malzeme kütüphaneleri ve milimetre ya da inç ölçüler. BP1 aşaması bağlı parçaları
ekler: ölçüsü ve yeri çevresindeki yüzlerden gelen, bu yüzleri Freeniture'da ve FreeCAD'in kendisinde izleyen levhalar
(raflar, bölmeler, eşit dağıtılmış ya da tekrarlanan kopyalar); BP3 her yüzlerini bağlı oldukları yere atölyenin
kural takımlarıyla bağlar (eksantrik, kavela, konfirmat, raf pimi, kanal, duvar bağlantısı), delikler iki levhaya
da açılır; BP4 onları açılı yüzlere dayandırır (eğik çatı tavanı altında yamuk ve üçgen levhalar, açılı kesimler,
gönye birleşimler), gerçek biçimleri 3B'de ve CNC programlarında; BP5 onlardan bir tasarımı atölyenin kendi şablonu
olarak saklar (bağlı parçalarıyla bir dolap ya da bir yüz kutusundaki bağlı parçalar), aynısının yeniden yapıldığı
denetlenir ve başka ölçülerde tek Geri Al adımında yeniden yapılır; BP2 onları 3B görünümde bir boşluğa tıklayarak
yaptırır. G aşaması öğretir: FreeCAD içinde adım adım dersler,
çizimli ipuçları, klavye ve yazı boyu, çevirmen araçları.
Ücretsiz ve açık kaynak: Telif hakkı (C) 2026 Mustafa Korkmaz, lisans **GPL-3.0-or-later** ([LICENSE](LICENSE)),
"Freeniture" adıyla ilgili ek koşullar [NOTICE.md](NOTICE.md) dosyasında. Herkes ücretli işte de rahatça kullanabilir;
başkasına veren kaynak kodunu da vermek zorundadır, değiştirilmiş sürümler başka bir ad taşır.
