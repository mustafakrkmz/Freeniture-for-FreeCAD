# Freeniture — features in detail

**[Türkçe](OZELLIKLER.md)** · [README](../README.md) · [Start guide](GUIDE.md) · [Commands](API.md)

Everything Freeniture does, in detail. New to it? The illustrated [start guide](GUIDE.md) walks you through a first
cabinet; this page is the reference.

## Who it is for

Anyone who builds furniture: a hobbyist making a first shelf, a small workshop pricing a
kitchen, a factory sending holes to a CNC, a teacher showing the 32 mm system. The panel asks
plain questions in numbered steps; experts still get every number, the native FreeCAD model
and standard file formats.

## What it does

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
- **Templates**: empty carcass (with or without shelves); kitchen base, drawer (3 or 4 drawers), combo and wall
  units; L-shaped and blind corner base and wall units; bookcase (also with drawers and doors), wardrobe, sliding-door
  wardrobe, nightstand, chest of drawers, TV unit and wall shelf; desk, dining tables (panel legs or legs), bench and
  double bed.
- **Shelf and partition insets**: "Shelves set back from the front" in *3. Shelves and uprights* sets
  every shelf back (5 mm steps, any value can be typed); *This part* sets one shelf back, or a partition back from the
  front edges of the sides, with "Align the shelves" for the shelves on both sides of it (a partition carrying hinges
  or drawer runners stays at the front; fixed shelves never stand in front of the partition they are jointed into).
  The front pin row moves back with a shelf or partition (always 32 mm behind its front edge). A new cabinet has its
  shelves flush with the sides, its top over the sides (*Top*: over or between them) and a 20 mm plinth setback;
  cabinets made with older versions keep their 5 mm shelf setback and the top between the sides.
- **Doors on single gaps**: with the number of doors at 0, every gap between the shelves of every bay is a space in
  the **Doors and drawers** tab of the shelves-and-uprights window (**▦ Doors and drawers…** on step *4. Doors and
  drawers*). Click a gap (Ctrl+click more) and put one door over them (merged across a column of gaps, a row
  of bays or a block), a door on each, or merge, split and remove doors. A selected door sits **inside the opening or
  over the edges** (an inset door over a shelf or partition needs it set back by the door's thickness) and hangs on the
  **left, right, top or bottom** — top and bottom (a flap) only where a fixed board runs along that edge (the top, the
  bottom, a middle panel, a fixed shelf). The hinge is chosen by the edge: a straight arm over the carcass edge, a half
  crank over a board shared with the next front (two doors on one partition), an inset crank inside the opening; the
  hardware list orders each. A drawer behind such a door stands back from it.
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
  combinations are prevented rather than reported.
- **Kitchens**: the room's walls, windows, doors and columns, runs that follow the walls, appliances
  in slots or in appliance cabinets, kitchen checks with the fix (see *Kitchen: room and appliances*).
- **Languages**: English and Turkish. Freeniture follows FreeCAD's language and can be switched from
  the toolbar. Adding a language is one JSON file ([CONTRIBUTING.md](../CONTRIBUTING.md)).

## Production outputs

The main outputs use open, documented formats (CSV, JSON, DXF, G-code, SVG, PDF, STEP and FreeCAD's
own TechDraw pages). A machine maker's own program format is also written, as an **experimental**
output: woodWOP MPR for Homag machines, marked "Experimental — do not use for production before it has
been tried on the machine" until it has been checked on a real machine.

- **Part IDs**: every produced piece gets a short ID such as `M1-D3-07`: the project code (typed
  in the **Production** tab and stored in the project file; `M1` until you change it), the cabinet
  (`D3`) or bound part (`B1`) number, and the part number from a fixed table (`01` left side,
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
  Choose all parts, the cabinet in the form, or one material; start at any label of a
  partly used sheet. **Label fields…** chooses which lines a label shows, their order (▲ ▼) and text
  size, and the barcode, QR code, banding drawing and company; three ready designs (standard, large ID
  and size, plain) and a live preview; your design is kept. **Place the fields freely** turns the
  label into a drawing board: drag a field to move it, its lower-right corner to size it (snapped to
  a 1 mm grid, or 0.5 / 2 mm, or off), or type its X, Y, width and height in mm; every field starts
  where it was, and Freeniture warns when a barcode or QR code gets too small to scan or moved fields
  overlap. The barcode and QR encoders are plain Python and tested against the published reference
  examples.
- **DXF per sheet** (Sheet plan tab): one true-size drawing per sheet with every part in its place (closed outlines at
  the saw size, holes, grooves, cut-outs, part IDs), for any CAM program; cut from the board stock first when asked.
- **Several sheet sizes per board**: the sheet plan takes the size that costs least, sheet by sheet.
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
  worktop cut-outs and joints, assembly and hardware fitting; your hourly rate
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
  cabinet* the sheet has one row per cabinet (worktops) and operation with its type
  (base, wall, tall, drawer, corner, open, appliance unit…) and material; from several filled sheets
  Freeniture also suggests factors per cabinet type and per material on top of the operation's factor
  (each from at least 3 records), with the row-by-row error now and with the ticked factors.
- **FreeCAD drawing pages** (Production tab): native TechDraw pages for the selected cabinet or the
  whole project: front, top and side views at a standard scale, the
  overall dimensions, an isometric view on the right and a filled title block. Edit them in TechDraw
  and export them with FreeCAD's own PDF, SVG or DXF export.
- **3D view on the drawing PDFs**: every cabinet drawing sheet has a shaded
  isometric picture on its right ("Perspektif görünüm", not to scale) drawn from the parts, with
  closed fronts, and for cabinets with fronts a small one without them (option on the drawing tab);
  turned and tapered legs are drawn as they are. The views keep the largest scale that leaves room
  for it; notes shrink to fit their box; nothing overlaps.
- **Open project data** (Production tab): the whole project as one JSON file (parameters, every
  part with ID, sizes, material, bands, grain, holes and grooves, worktops, hardware, costs),
  described by the JSON Schema `mobilya/data/project.schema.json`. **Import project JSON…**
  rebuilds the project in a new document with the same part IDs.

## Kitchen: room and appliances

Choose **Room and appliances** at the top of the panel. Projects that are not kitchens never see it.
Six numbered steps, each with plain words and sensible defaults:

| Room and appliances | Room drawing | FreeCAD model |
|---|---|---|
| ![Room and appliances](guide/en/18_kitchen_appliances.png) | ![Room plan](guide/en/21_room_tab.png) | ![Kitchen in 3D](kitchen_3d.png) |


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

## Catalogues and units

**Catalogues and units…** (toolbar, menu, and the button in the Hardware tab) has three tabs:

- **Hardware**: the hinge and drawer runner systems of the makers used in Turkey, with their article
  numbers and the catalogue (with its edition) every value comes from — **Blum** (CLIP top BLUMOTION 110°
  INSERTA and screw-on, 105° screw-on; TANDEM plus BLUMOTION 560H), **Hettich** (Sensys 8645i TB 45 and TH 52;
  Actro 5D L, Quadro V6 YOU M), **Grass** (Tiomos 110°; Dynapro 40 kg) and **Samet** (Master Soft-Close 45/48,
  Star 48; SO Class 46 mm ball-bearing, SmartFull concealed). Pick a system in a cabinet's steps *4. Doors and
  drawers*, as the default for new cabinets, or for **every cabinet of the project** at once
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
  the shipped names (Melamine chipboard, Laminate worktop…) stay. Prices are never shipped: they stay yours.
- **Units**: millimetres (default), inches as fractions (23 5/8″) or decimals (23.625″). The panel's size
  fields, the cut list, the labels, the drawings, the room drawing, the report and the quote show sizes in
  the unit; you can always type another: `600 mm`, `60 cm`, `23 5/8`, `2' 3 1/2"`. Board and edge band
  thicknesses, fittings and holes (the 32 mm system) stay in mm; the model, the JSON data, the drilling
  plan, the DXF and G-code files are always mm (the machines' unit).

The values of every library are listed with their sources in
`mobilya/data/hardware/*.json`; check them against the hardware you buy.

## Bound parts (experimental)

> **Experimental and hidden by default.** Bound parts are not finished: menus, results and files may still change,
> and they are not meant for production yet. To try them: ⚙ › **Hidden menus** › *Show the experimental features*.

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
`bound_space`, `panel_model_*` ([docs/API.md](API.md)).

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

**Edge bands and faces**: the visible long edge (L1, the panel model's default band) is the one that does not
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

**Faces at an angle**: the attic wardrobe under a sloped ceiling, a niche with an angled wall, a corner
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

**By clicking**: with **Bound part** chosen, click in the 3D view into the space where the board goes —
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

## Your own templates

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

The lesson **Your own template** (Lessons…, shown with the experimental features) goes through it in five steps. Commands: `own_template_save`,
`own_template_create`, `own_template_list`, `own_template_describe`, `own_template_rename`,
`own_template_duplicate`, `own_template_delete`, `own_template_import`, `own_template_export`, `face_box_create`,
`face_box_update`, `face_box_delete` ([docs/API.md](API.md)).

## Learning Freeniture: lessons, picture tips, keyboard, languages

- **Lessons** (**🎓 Lessons** under the yellow help box, **Lessons…** on the toolbar and in the menu): short
  lessons of 5–7 steps inside FreeCAD — your first cabinet; doors, drawers and one part changed by clicking it; a
  kitchen with a sink, a dishwasher, a hob and its hood; drilling plan, labels, sheet plan and CNC programs;
  supplier hinges and inches; and, with the experimental features shown, a bound shelf clicked into a niche that
  follows the cabinet and your own template. A green box at the top of the panel
  says what to do with a small drawing, an orange frame shows the control, and **Next** lights up only when the
  step is really done: the lesson reads its own project through the command layer's read commands (a cabinet
  500 mm wide, a shelf one hole up, a hood above the hob…). Every lesson works in a project of its own, so your
  projects are never touched; **Leave the lesson** saves it (FreeCAD user data folder, `Freeniture/lessons/`) and
  brings your project back, **Resume where I left** goes on — also after FreeCAD was closed.
- **Tips with a picture**: on the door gap, front fit, plinth and its setback, grooved back, shelf pin row,
  minifix and confirmat (pilot hole), hinge, runners, handle holes, framed door, worktop overhang and cut-out, and in
  *This part* on edge bands and grain, the tooltip is a small drawing made by the program (light and dark themes),
  one plain sentence and the expert's numbers, taken from Freeniture's own rules.
  **Ctrl+F1** shows it from the keyboard.
- **Keyboard and reading**: **Ctrl+Enter** presses Add or Apply, **Alt+1…9** opens a step of the form, **Tab** goes
  through a step from top to bottom; buttons that show only a sign (−, +, ▲, 110°) carry a name for screen readers;
  **Text size…** (100, 115, 130 %) — the panel still fits a 1366 × 768 screen.
- **More languages**: every catalogue `mobilya/translations/<code>.json` present appears in **Language…** (with how
  much is translated); `python tools/i18n_kit.py coverage | template <code> | merge <code> <file>` helps a
  translator — see [CONTRIBUTING.md](../CONTRIBUTING.md). No machine translations are shipped.

## Sizes, files and conventions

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

## Commands, scripts and batch jobs

Everything the panel does is also available as a **command** with checked JSON arguments
([docs/API.md](API.md)): for a script in FreeCAD's Python console, for a batch file that builds
many cabinets and writes the cut list without opening a window, and for the optional assistant
connection (off by default; see the [start guide](GUIDE.md)). A command is refused with the same message as the panel when something cannot be built,
can be **previewed** first (`dry_run`: parts, IDs, warnings, without changing anything) and is one
Undo step. Exports never overwrite a file unless asked, and then keep the old one as `.bak`.

```text
freecadcmd tools/mobilya_headless.py --pass order42.json     # a batch, no window
freecadcmd tools/mobilya_headless.py --pass order42.json -- --dry-run   # check only, on a throw-away copy
python -m mobilya.api --catalogue commands.json              # every command with its schema
```
