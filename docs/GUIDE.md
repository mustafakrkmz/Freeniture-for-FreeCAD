# Freeniture Start Guide

Welcome. This guide shows Freeniture step by step: one action per step, with a picture for the important ones.
Words you see on the screen are written in **bold**.

> Tip: stuck? Look at the yellow box at the bottom of the panel. Click any field and it explains it.
> New to Freeniture? Take a lesson: the **Lessons** button on the Help toolbar (or **Help ▸ Lessons…**) guides you
> step by step inside FreeCAD.

*Türkçe: [KILAVUZ.md](KILAVUZ.md)*

## Contents

1. [Install](#1-install)
2. [The screen](#2-the-screen)
3. [My first cabinet](#3-my-first-cabinet)
4. [A kitchen](#4-a-kitchen)
5. [Sending it to the workshop](#5-sending-it-to-the-workshop)
6. [Common problems](#6-common-problems)
7. [Shortcuts and tips](#7-shortcuts-and-tips)

---

## 1. Install

1. Install **FreeCAD 1.0** or newer from [freecad.org](https://www.freecad.org).
2. In the Freeniture folder, double-click **`Install.cmd`** (Windows). On Linux or macOS run `python tools/install.py`.
3. A black window asks a question. Type **y** and press **Enter**.
4. When it says "Installed", press any key.
5. Restart FreeCAD.
6. Pick **Freeniture** in the workbench list on the toolbar. The panel opens on the left.

> Tip: `--uninstall` after the same command removes only the link; your files stay.

Your workshop's data (prices, stock, quotes, rules, templates) is kept in `%APPDATA%\FreeCAD\Freeniture`; the first
start copies an older `Mobilya` folder there. The outputs go to `Documents\Freeniture`.

---

## 2. The screen

### The panel on the left

![The Freeniture panel](guide/en/01_panel_start.png)

- **New project**, **Open project** and **Save project** are the first buttons of the Freeniture toolbar (no longer
  at the top of the panel). **⚙ Settings and management…** is on the Help toolbar beside **Find a command…**, and
  first in the **Freeniture ▸ Settings** menu (see "Settings and management" below).
- **Material management** (right of the project line): the project's materials; your boards and the edge bands
  open from it too (see "Board stock and materials" and "Edge bands" below).
- **3D**, **Front**, **Top**, **Side** turn the 3D view; **Doors** hides the doors so you can see inside.
- **Furniture type**: **Board furniture** or **Kitchen**. Board furniture is made as a cabinet, by its sizes and a
  template. The **Bound part** is experimental and hidden; with it shown (see "Hidden menus" below) a second row
  under **Board furniture** asks how you design it: **Cabinet furniture** or **Bound part** (a board between faces
  you choose).
- **The cabinets and the product tree share one window**, **Freeniture: cabinets and parts**, on the right of
  FreeCAD: the cabinet list on top (with **New cabinet**, **Duplicate** and **Delete**), the product tree under it.
  Drag it elsewhere like any FreeCAD window, or double-click its title to float it; FreeCAD remembers where it is.
  **Cabinets and parts** on the Freeniture toolbar (and at the top of the Freeniture menu) shows or hides it. The
  panel on the left keeps only the steps and **This part**.
- **The product tree** lists every cabinet of the project and its parts: the cabinet ▸ carcass, shelves, doors,
  drawers (each drawer front with its box), fillers, panels and worktop ▸ the part. Beside each part its cut size
  (largest first, the thickness last) and its material. Click a part: its cabinet is selected, **This part** opens
  and the part is selected in 3D; click a cabinet to select it (the form). A part clicked in 3D is marked in the tree
  too. For now it has the cabinets only (no bound parts, and no hardware such as
  handles, hinges and runners).
- Numbered steps; one step is open at a time. A step's header is a thin white bar with a blue left edge; the open
  step's header is blue with an orange edge. Click a header to open the step: whatever step you open, its header goes
  to the top of the panel with its fields right under it (the last steps too, and in the Kitchen panel as well).
- At the end of a step, **Next step: …** (it looks like a link) opens the next one.
- The small yellow help box, and the big buttons at the bottom: a new cabinet has only **＋ Add cabinet**; while a
  cabinet is edited **✓ Apply changes** comes first (wider), with **＋ Add cabinet** beside it (one more cabinet with
  the form's values; the selected one stays as it is).
- **✓ Apply changes** shows whether there is something to apply:
  - **green and bold**: the form differs from the selected cabinet; press it to change the cabinet;
  - **white with a dashed outline**: the form and the cabinet are the same. It still works: it builds the cabinet
    again;
  - **grey**: it cannot be used now (no cabinet selected, or the values cannot make a cabinet).
- **Choices are picture tiles**: a small picture with one or two words under it, in every step of the cabinet form, the
  kitchen and bound-part panels, **This part**, the packing and Formniture. The setting's name
  stands above its tiles; hold the mouse over a tile for its full words (the long explanations are in the tooltip).
  Colours (legs, metal tips, handles, Cabineo, metal drawer sides) are tiles with a colour sample: metals shine, woods
  show a grain, long names are shortened (Stainless, Matt black, Beech; the full name in the tooltip). Tiles of an angle
  (hinge opening, rotation) are read out by a screen reader as "Hinge opening 95°", "Rotation 90°". Lists stay where a
  list fits better: the hinge system (the makers' hinges share no common type), the worktop material, numbers such as
  bay widths, shelf counts, the wall number, dowel and Minifix sizes and the 40/65 kg load.
- **A narrow panel**: the panel can be made as narrow as 370 pixels. The tiles are cut to their picture or word (no
  empty sides); when the panel is narrow, tiles, rows of text buttons (the dowel and Minifix sizes) and the handle
  gallery flow onto the next line, and a long template name is shortened in the middle with "…".

**New panel (trial).** Tick **New panel (trial)** in **⚙ ▸ Interface** and the panel first shows the
cabinet at a glance (it is off by default; off, the panel is as described above):

- On top, **What do you want to change? Search a setting…**: type a setting's name (Width, Door gap …) and its
  step opens with the cursor on it; the "Step: …" lines open a step.
- **Cabinet: …** switches between the cabinets of the project; **＋ New cabinet** goes back to an empty form. With
  changes not applied yet it does not switch: it asks you to apply or undo them first (nothing is lost).
- A drawing of the cabinet from the front: doors blue, drawers orange. On a cabinet in the model a click on a part
  opens **This part**; on a new cabinet it opens the step that sets that part.
- The **Width / Height / Depth** chips open **Outside dimensions** at that setting.
- Every step is a tile with its name and a short summary. A click opens the steps as they are today; **‹ Overview**
  on top goes back.
- **Apply changes / Add cabinet** and the warnings are at the bottom in both views. **Furniture type** is above the
  steps in both views.

### Drawings and lists

Press **Drawings and lists** on the toolbar. A large tab opens with the outputs in the order of the work:
**Drawing**, **Drawing sheets**, **Exploded view**, **Assembly guide**, **Cut list**, **Sheet plan**, **Holes**,
**Hardware**, **Packing**, **Cost**, **Production**, then **Room**, and **Render** last. Each output is made on its tab, with its options (**Save drawing as PDF**,
**Drilling plan PDF**, **Production report PDF**, **Render**, STEP…); these buttons are no longer in the menu or on
the toolbar, and **Find a command…** finds them too.

![Drawings and lists](guide/en/07_outputs_drawing.png)

### Menus, toolbars and Find a command

The **Freeniture** menu and the toolbars follow the order of the work. The menu starts with **Find a command…** and the
three windows (**Freeniture panel**, **Cabinets and parts**, **Drawings and lists**), then **Project** (new, open,
save), **Cabinet** (add, apply, duplicate, delete, bent edges, templates), **Materials** (materials, edge bands, board
stock), **Holes and connectors**, **View** (3D view, open / close, X-Ray, measuring), **Outputs** (**Send to
production…**, **CNC programs…**, **Packing**), **Settings** and **Help** (with **Keyboard shortcuts…**). The toolbars
are **Freeniture** (the project and the windows), **Design** (the cabinet and its materials), **View**, **Outputs**
(only **Drawings and lists** and **Send to production…**) and **Help** (**Find a command…**, **⚙**, the lessons and the
guide). FreeCAD remembers where toolbars stood; after an update that changes their order, Freeniture puts its own in
line once. After that they stay where you drag them.

**Find a command…** (**Ctrl+Shift+P**, first in the menu and on the Help toolbar) opens a search box: type a word or
two in English or Turkish, with or without the Turkish letters ("labels", "cnc", "kapak boslugu", "x-ray"). It finds
the commands, the tabs of **Drawings and lists**, the settings of the cabinet form and of **⚙**, and the outputs that
left the menu (**Labels PDF**, **Sheet plan PDF**, **Edge-banding list CSV**…). Each line says where it is (Menu,
Toolbar, a tab, a setting of the cabinet); **↑ ↓** choose, **Enter** runs it or opens where it is, **Esc** closes.

**Holes in the 3D model** (View toolbar and **Holes and connectors** menu) is one on/off button instead of the
former "Drill the holes" and "Remove the holes": pressed in, every hole is cut into the 3D model (slower; the STEP
file takes them too); out, the model has no holes (faster). The button shows the state, also after a project is
opened. The drilling plan, the hole list and the CNC programs always have every hole.

### The 3D view

**3D view** on the toolbar goes back to the model. Click a board in 3D to select its cabinet in the panel.

When something new is added — a cabinet, a kitchen, a template — the 3D view
comes to the front, turns to the isometric view and fits everything in.

![A cabinet in FreeCAD (picture taken in FreeCAD)](cabinet_preview.png)

### Seeing inside and selecting behind: X-Ray, Select Through, Open / close

**Freeniture ▸ View** (and the toolbar, beside **3D view**) has five buttons. None of them changes the model; they
change only what you see and select.

- **X-Ray** (shortcut **X, R**): the visible parts of the furniture become 75 % transparent. Press again and every
  part gets its own transparency back. Hidden parts, reference volumes, the room and helpers do not change. X-Ray left
  on stays on: on parts that are built again, on new holes, after commands, in another document, and even after
  FreeCAD is closed and opened again. It is never saved in the project file.
- **Smart X-Ray** (**X, A**): only the parts in front of the selected part become 80 % transparent, again whenever the
  selection or the view changes. Press again to end it.
- **Select Through** (**X, S**): press it, then click where you want to select. Everything under the cursor (parts,
  faces, edges, vertices) is listed front to back; the one you choose opens **This part** or the **Bound part** as a
  normal click does. In FreeCAD 1.1 it opens FreeCAD's own **Clarify Selection**.
- **Shift+click** (in the Freeniture workbench): selects the part behind the one under the cursor (the whole part, not
  a face). Shift+click the same spot again for the next one back; after the last one, the front one again. The panel
  says "… selected (2 of 3 under the cursor)". Other workbenches keep their own Shift.
- When Shift+click or Select Through selects a part behind others, the parts in front of it become 80 % transparent
  so the selected part shows. A new selection or a click on empty space gives them their own look back. It works in
  every navigation style (TinkerCAD, CAD…).
- **Clicking through a see-through part**: while Smart X-Ray or Shift+click has made the parts in front transparent, a
  click on a transparent part selects the first visible part behind it; **Ctrl+click** adds it to the selection
  (Ctrl+click it again to take it out). So two shelves behind a door are selected together with Ctrl+click. With plain
  X-Ray everything is transparent, so a click selects the front part.
- **Show edge bands** (**X, B**): which edges are banded, on the model itself. The furniture becomes see-through and
  every banded edge is drawn in a strong colour, one colour per band (not the band's own colour: white on white would
  not show). A small key in the corner of the 3D view says which colour is which band and how many edges have it. The
  strips follow a change of the cabinet, open with the doors and go with a hidden part. Press again to end it.
- **Open / close** (**X, O**): opens the doors and drawers in the 3D view only. A door turns 90° out on its hinge
  edge; a drawer slides out by 70 % of its box's length; handles and glass go with them. With doors or drawers
  selected only those open, else every one in the document; press again to close them. The model, the Undo history,
  the drawings, the cut list and the CNC files do not change (they are always drawn closed), and nothing is saved in
  the file. When the cabinet is changed in the form, open fronts stay open at their new sizes. The boards of an open
  drawer's box can be clicked and changed with **This part**. Sliding doors slide sideways.

### Measuring: Cabinet size and Tape measure

Two more buttons on the Freeniture toolbar and in **Freeniture ▸ View** measure in the 3D view, with no FreeCAD tool
needed. Neither of them changes the model.

- **Cabinet size** (shortcut **M, S**): the selected cabinet's outside width, depth and height (every cabinet's when
  none is selected) are drawn beside it in the 3D view as dimension lines. They are the outside sizes of every board,
  the doors and the plinth included. The panel's messages say them too, for example "Kitchen base cabinet 1: Width
  800 · Depth 578 · Height 720 mm". Press again to hide them; with another cabinet selected, it draws that one's.
- **Tape measure** (**M, T**): click the first point and move the mouse (a dashed tape follows the
  cursor with its length), then click the second point. The distance stays drawn and the panel says the length and
  the X, Y and Z differences, for example "Distance: 845.2 mm · X 600 · Y 0 · Z 595.3"; a tape exactly along an axis
  says "along X". The points snap within 12 pixels of the cursor: an end point (green), a middle point (cyan), a point
  on an edge (red), a point on a face (blue). A tape along an axis takes that axis's colour (X red, Y green, Z blue).
  A new click starts a new measure. **Esc**, a right click or the button again ends the tool and the lines go. The
  clicks do not select parts.

Every shortcut is listed in **⚙ ▸ Keyboard shortcuts** (also **Help ▸ Keyboard shortcuts…**). They can be changed in
**Tools ▸ Customize ▸ Keyboard**.

### FreeCAD's own panels

FreeCAD's **Model** tree and its toolbars stay as you have them. The Freeniture panel is a tab in the same place as the
**Model** tree: click a tab at the edge of the panel to switch.

### Lessons

**Lessons** on the Help toolbar (or **Help ▸ Lessons…** in the **Freeniture** menu) lists the short lessons: your
first cabinet; doors, drawers and one part; a kitchen; sending it to the workshop; supplier hinges and inches. The
lessons of the experimental features (a bound shelf in a niche, your own template) are listed
only while those features are shown (see "Hidden menus" below).

The button's picture tells you how far you are: a blue cap with an orange **!** while some lessons are still to do,
a green cap with a tick when every lesson is finished. Hold the mouse over it and the tip says "some lessons are still
to do" or "every lesson finished".

![The Lessons button: lessons left, every lesson finished](guide/en/54_lessons_icon.png)

![The lessons](guide/en/33_lessons.png)

Pick one and press **Start**. The lesson opens a project of its own, so your own projects are never changed. A green
box at the top of the panel says what to do; an orange frame shows where. **Next** lights up only when the step is
really done (the lesson looks at the model itself). A template is named by its place in the **Template** menu, for
example "Choose Kitchen ▸ 'Kitchen base cabinet' in the Template menu".

![A lesson step](guide/en/34_lesson_step.png)

- **◂ Back** shows the previous step again.
- **Leave the lesson** stops; the lesson's project is saved and your own project comes back. **Resume where I
  left** in the list goes on from there, also after FreeCAD was closed.

### Tips with a picture

Hold the mouse still over a field such as **Door gap**, **Front fit**, the plinth, the back, the shelf holes,
the joints or the worktop overhang: a small drawing explains it in one sentence, with the
expert's numbers (standard, formula) under it.

![The tip of the door gap](guide/en/35_tip_gap.png)

![The tip of the cam lock](guide/en/36_tip_cam_lock.png)

With the keyboard: put the cursor in the field and press **Ctrl+F1**. In FreeCAD's dark theme the help pictures
keep a light background with dark lines, so they stay readable.

### Settings and management (⚙)

The **⚙** button on the Help toolbar (also first in the **Freeniture ▸ Settings** menu) opens **Freeniture settings**,
one window for every setting. On the left are 13 sections, in the order a workshop meets them: **Company and quotes**,
**New cabinet defaults**, **Materials and edge bands**, **Hardware and catalogues**, **Joints and holes**, **CNC and
machine**, **Drawings and labels**, **Render**, **Interface**, **Cabinet form steps**, **Assistant connection**, **Files
and backups** and **Hidden menus**. Under every setting a line says what it changes, its unit and its default ("Default:
on."). The box on top searches every setting (for example "minifix", "logo", "margin"); what it finds lights up yellow,
and it finds the steps of the cabinet form too, hidden ones included. **Back to defaults** at the bottom puts the open
section back to its defaults. The company details, materials, stock, edge bands, production rules, machine profile,
cutters, templates and quote history open their own windows from here.

- **Company and quotes**: **Company details, logo and quote terms…**, the **Quote number prefix**, **Quote valid
  for**, **Quote history…** and the **Prices**: **Overhead**, **Profit on cost (markup)**, **VAT** and **Currency**
  (kept with **Save prices**). Quotes already made keep their own prices.
- **New cabinet defaults**: type once the carcass sizes, the carcass, door and back materials and thicknesses, the
  drawer box thickness, how the top sits, shelves, back, plinth, how the doors fit and their gap, hinges, handles,
  drawer bottoms, runner length and the connector. The order is: the program < the workshop default < the template <
  the project < the cabinet itself < a part exception. Every row says where its value comes from; **↺** goes back to
  the value above it.
  - **Keep the changes for:** **Every new cabinet (workshop default)** or **New cabinets of this project only** (then
    the value is written into the project file).
  - Changing a default never changes cabinets already made. **Apply to cabinets made…** first shows what would
    change; after your yes it changes them in one **Undo** step (part exceptions stay).
  - A thickness the catalogue does not have gives a warning. **Take from the form** makes the form's values the
    defaults; **New cabinet with the defaults** fills the form with them.
- **Materials and edge bands**: **Material management…**, **Edge bands…**, **Board stock…**, the material libraries
  of the countries, and the **Decor photos**: **Fetch them from the makers' sites** (on; switched off, Freeniture never
  connects) and **Fetch all its photos** (a maker's photos at once, for a workshop without internet). See "Board stock
  and materials" below.
- **CNC and machine**: the **Machine profile…**, the **Cutter Manager…**, the **CNC files** formats, and the panel
  saw: **Saw kerf**, **Edge trim** and **Plan for** of the sheet plan.
- **Render**: Blender's path, the light, camera and quality a render starts with, the look of each material and the
  quote's picture (see "Render" in chapter 5).
- **Interface**: **Interface language** (English, Türkçe…; the panel and windows change at once, the menu and
  toolbar texts when FreeCAD is restarted), **Units**, **Text size**, **New panel (trial)** and
  **Exception marks**.
- **Cabinet form steps**: drag the steps of the cabinet form into the order you work in (or use **Up** / **Down**);
  untick a step to hide it (its values stay; a search opens it for a while). The first step cannot be hidden. **Back to
  defaults** shows every step in the program's order; a **Suggested order** is used only when you choose it (**Use this
  order**). The order is kept when FreeCAD opens again.
- **Files and backups**: **Back up the settings…** saves every preference in one file; **Restore settings…** lists
  what will change before anything changes and keeps the old file as `preferences.json.bak`. An older plain
  `preferences.json` is read too. **Open the data folder** shows where Freeniture keeps its data.
- **Hidden menus**: bound parts are hidden by default. The page warns that they are completely experimental,
  planned for later versions and not yet for production. Tick **Show the experimental features** and the panel, the
  lessons and the assistant get them back at once. While they are hidden the panel offers only the cabinet under
  board furniture; their lessons are hidden, and the assistant refuses their commands and says why. An older project
  with bound parts opens either way and keeps them; a bound part selected in 3D still opens its page.
  Solid-wood furniture and the furniture canvas were taken out of the program in November 2026: an older file with
  them still opens, their objects stay in it as plain FreeCAD objects, and the panel says so once when it opens.

### The assistant connection (voice commands)

An AI assistant on this computer (Claude Desktop, for example) can work on the project open in FreeCAD: you say or
type "make the shelves 7" and it changes the cabinet.

1. Press **⚙** and choose **Assistant connection**.
2. Tick **Let an assistant use Freeniture**. **It may change the model** (every change is one Undo step) and **It may
   save and export files** are separate permissions.
3. Press **Copy the MCP settings** and paste the text into Claude Desktop's file (**Settings › Developer › Edit
   Config**, `claude_desktop_config.json`); restart Claude Desktop.

It is off until you turn it on and listens only on this computer. The assistant knows the selected cabinet ("this
one", "make it 900 wide"). Speak to it with the Claude app's microphone or Windows dictation (**Win+H**).

What it can do, by the command names it uses:

- cabinets: every setting of the form, by name — for example `shelf_support` (`pins`, `rafix`, `hidden`, `fixed`),
  the handles (`handle_model`, `handle_finish`, `drawer_handles` = `same` / `own`, `drawer_handle_model`,
  `drawer_handle_spacing`, `drawer_handle_position`, `drawer_handle_finish`), the base and legs (`base_type` =
  `plinth`, `legs`, `plinth_legs`; `leg_model`, `leg_colour`, `leg_accent`, `leg_top`, `leg_bottom`, `leg_inset`,
  `plinth_back`, `plinth_back_setback`, `plinth_supports`, `plinth_support_positions`), the shelf spacing
  (`shelf_layouts`, e.g. `["300 = = 400"]`; `[]` back to equal spacing), the drawers' own heights (`drawer_heights`,
  from the bottom up, 0 = the common share), the bottom (`bottom_mount` = `inside` / `under`,
  `bottom_front_overhang`, `bottom_left_overhang`, `bottom_right_overhang`), the hinges from the door ends
  (`hinge_end`), the full-height pin rows (`shelf_pin_line` = `shelves` / `full`, `pin_line_bottom`,
  `pin_line_top`) and the bent edges (`bends`, `kerf_width`, `kerf_pitch`, `kerf_skin`);
- **part_change**: one part's exception, also its machining (`ops` with `chamfer`, `roundover`, `cove`), a changed
  rule hole (`holes`, e.g. `shelf_pin X+ 18/37/230 off`), its shape (`shape`, "round the right side's top front corner
  by 50"; **part_shape_sketch** / **part_shape_take**), a board's `thickness` and a drawer front's `depth` and `box`
  (inside height). One door's number of hinges, hinge side or opening angle is given to that door only (for example
  `{'role': 'door_b2_1', 'key': 'hinges', 'value': 4}`); the other doors do not change. A bar handle longer than its
  door is refused with the reason (the handle no longer disappears quietly);
- **view_xray** turns X-Ray on and off (`smart: true`: Smart X-Ray, only the parts in front of the selection);
- **assembly_note** writes your note on a page of the assembly guide (see "Assembly guide" in chapter 5);
- **drawing_sheets** and **export_sheets_pdf** for the drawing sheets; **export_cutlist_csv** with `profile:
  "custom"` and `columns` for your own cut list columns;
- **door_place**: doors on one or several bays, with their hinge side and number; **cabinet_options**: the joints,
  backs, bases and legs, doors, handles and drawers there are, by their names;
- **part_material**: a part's or the whole cabinet's material as you say it ("make the right side oak-coloured
  melamine", "make the doors anthracite", "make the shelves walnut"). One part becomes its own exception; doors,
  carcass, back and worktop go into the cabinet's settings; a colour the library does not have is added to it.
  **materials_list** and **material_save** (colour, grain, decor code, decor photo) for the library;
- **render_options** and **render_image** (light, camera, quality, looks) for a photo-like picture;
- **kitchen_plan** (wall, include, seed; `dry_run` only shows the plan) and **kitchen_module** (wall, module, width,
  wall unit) for the smart kitchen.

---

## 3. My first cabinet

1. Press **New project**.
2. In **1. Cabinet type and name**, press the **Template** button. A menu opens with a group per line; hold the mouse
   over **Kitchen ▸** and its templates open beside it. Pick **Kitchen base cabinet**. The template is used at once
   (no other button is needed) and the button then reads "Kitchen ▸ Kitchen base cabinet". In the menu the chosen
   template has a blue dot and is bold.

   ![Template picked](guide/en/02_template.png)

   The **Template** menu has these groups: **Empty starts** (Empty carcass (no shelves); Empty carcass (with
   shelves)), **Kitchen** (**Kitchen base cabinet**, **Kitchen base (drawer + door)**, **Kitchen drawer base** with
   three drawers, **Kitchen drawer base, 4 drawers**), **Kitchen wall cabinets** (**Kitchen wall cabinet**, **L-shaped
   corner wall cabinet**, **Blind corner wall cabinet**), **Kitchen corners** (**L-shaped corner base**, **Blind
   corner base**), **Wardrobes** (**Wardrobe carcass**, **Sliding-door wardrobe, 2 doors**), **Bookcases and
   shelves** (**Bookcase**, **Bookcase with drawers and doors**, **Wall shelf**), **Bedroom and living room**
   (**Double bed (160×200)**, **Nightstand**, **Chest of drawers**, **TV unit**), **Tables, desks and benches**
   (**Desk**, **Dining table with panel legs**, **Dining table on legs**, **Bench**), and **Own templates** at the end
   (your templates, with **Save the design as a template…** and **Manage own templates…**). Every template is a
   cabinet: the tables, benches and beds too (see "Tables, desks, benches and beds" below).

   Some older templates are no longer in the menu, because a few settings make them from another one: Shaker kitchen
   base, Gola drawer base, handle-less wall cabinet, wardrobe with partition, 3-door sliding wardrobe, open bookcase
   with partitions, single bed, drawer unit with edge profiles, inset sideboard and coffee table. Older projects and
   the assistant's commands still know them.

3. Press **Next step: Outside dimensions**. The sizes come in the order **Height**, **Width**, **Depth**, each with a
   small box picture of the edge it measures. Click the **Width** box, type **800** and press **Enter** (the template
   was 600 mm). The **−** / **+** buttons beside the box change it by 10 mm for small adjustments.

   ![Outside dimensions](guide/en/03_dimensions.png)

4. Open **3. Shelves and uprights** (click its header) and set **Number of shelves** to 2.

   ![Shelves and uprights](guide/en/04_shelves.png)

5. Press **＋ Add cabinet**. The cabinet appears in 3D and in the list; the banner says **✎ Editing**.

   ![Cabinet added](guide/en/05_added.png)

6. To change it, set **Width** to 900 and press **✓ Apply changes** (it is green while there is a change to
   apply). Before applying, **Undo form changes** puts the form back.

   ![A change waiting to be applied](guide/en/06_change.png)

7. Changed your mind after applying? Use FreeCAD's **Edit → Undo** (**Ctrl+Z**); the panel follows.
8. **＋ New cabinet** prepares the form for the next cabinet; it goes beside the others, its back in line with
   theirs (see "Position: several cabinets side by side" below). **Save** keeps the project as an `.FCStd` file.

Sizes are in mm. The depth includes the back panel; doors are added in front.

### The form's steps

The cabinet form has 12 steps. Each header shows a short summary of its step when it is shut.

1. **Cabinet type and name**: the template and the name.
2. **Outside dimensions**: **What it is** (tiles **Cabinet**, **Table**, **Bed**), height, width, depth; the **Shape**
   (**Straight**, **L corner**, **Blind**), on a corner cabinet the **Corner** (**Left**, **Right**, small tiles) and
   the **Corner fitting** (**Shelves**, **Carousel**, **Pull-out**).
3. **Shelves and uprights**: a small preview of the cabinet, shelves and what they stand on, the pin holes, their
   spacing, partitions, bays; in an appliance niche the **Appliance front** (**Open**, **Behind a door**).
4. **Doors and drawers**: a small preview with the fronts, then under **Doors** hinged or sliding, how the doors open
   and fit, their style, the hinges, and under **Drawers** the drawer block, its runners, the drawers between the
   shelves and the drawer box.
5. **Base and legs**: on the floor, plinth, legs or both.
6. **Accessories**: door and drawer handles.
7. **Joints and holes**: the carcass connector and the hole template.
8. **Materials and thicknesses**.
9. **Back panel**: the back, its split and, on tables and beds, the rails.
10. **Fillers and worktop**: fillers, worktop and its cut-out (**None**, **Sink**, **Hob**).
11. **Position (for several cabinets)**: where the cabinet's back left corner stands.
12. **Top and bottom**: where the top and the bottom lie and how far they reach past the carcass.

The drawers used to have a step of their own (**Drawers**); they are now on the **Doors and drawers** step, so the
steps after it are one number lower. A saved step order is moved over by itself. The door map and the gap map are no
longer in the form: the doors, drawers and fittings of single gaps are put on in the **Shelves, uprights, doors and
drawers** window (see below).

**Alt+1** … **Alt+9** open steps 1 to 9 from the keyboard; the order and the hidden steps can be changed (see
"Settings and management" above).

### Top and bottom

Step **12. Top and bottom** (the last step of the form) says where the top and the bottom lie and how far
they reach past the carcass. Both are chosen by four pictures (hold the mouse over one for its words):

1. between the sides;
2. only the left side between (the top lies over the left side, the right side reaches up to the top);
3. only the right side between;
4. over the sides (for the bottom: under the sides).

The one-sided choices make that side shorter while the other side stays full length: the top is joined to the end of
the full side, and the end of the shorter side is joined to the top.

**The top.** Tick **The top reaches past the carcass (overhang)** and give **Past the front**, **Past the left side**
and **Past the right side** one by one (a small picture beside each row shows the way). The top then sits on the
sides; doors and drawer fronts end under it; the cabinet beside it moves along by the overhang (one **Undo** step). A
side overhang is offered only on the side the top lies over. It does not go together with a worktop, a Gola
profile, or a filler or decor panel on the same side.

**The bottom.** **Bottom under the sides**: the sides stand on the bottom; the bottom's front and both ends are edge
banded; the joints are drilled from the sides' bottom edges into the bottom's top face. It can be chosen on legs or
without a base; with a plinth (the sides reach the floor) the choice is hidden and the step says why. Tick **The
bottom reaches past the carcass (overhang)** for **Past the front**, **Past the left side** and **Past the right side**
(0–150 mm each): the doors and drawer fronts start above the bottom; the cabinet beside it moves along to make room;
a filler or decor panel cannot be on the same side.

- **The doors always keep to the sides and the partitions**: a top or a bottom reaching past the sides changes
  neither the width nor the place of the doors.
- **Drawers split equally stay equal**: with the top (or the bottom) reaching past the front, all drawers stay equal
  in the **Equal** layout (before, only the top or the bottom front got shorter); **Fixed height** keeps the
  height given; in **Each its own** the drawers left at 0 share the rest. It is the same whether the drawers
  or the overhang came first.

### Shelves and uprights: what the shelves stand on

![Shelves and uprights with Rafix connectors](guide/en/52_shelves.png)

Step **3. Shelves and uprights** starts with a small preview of the cabinet from the front; a click on a space (or
**▦ Shelves and uprights…**) opens the shelves-and-uprights window with that space chosen (see below).

**Shelves stand on** chooses how every shelf of the cabinet is held, with four picture tiles: **Pins**, **Rafix**,
**Hidden**, **Fixed**. A line under it says what the choice means.

- **Shelf pins (adjustable)**: Ø5 pins in rows of holes 32 mm apart; the shelf lies on them and can be moved.
- **Rafix connectors (locked, adjustable)**: a Ø20 housing under each shelf end locks onto a bolt in a Ø5 system
  hole. The shelf is held fast and stiffens the carcass, and it still moves by the 32 mm rows.
- **Hidden shelf supports (nothing shows)**: Ø8 steel rods in the sides and in the shelf ends; nothing shows under
  the shelf.
- **Fixed (jointed like the carcass)**: joined to the sides with the carcass connector (step 7): the stiffest, not
  movable.

**Pin holes** (small tiles) is asked for pins, Rafix and hidden supports:

- **Around shelves** (as before): **Adjustment holes (each way)** says how many extra holes go above and below each
  shelf. It is 1 for a new cabinet (one hole above and one below); older projects keep their own value.
- **Full height** (a full 32 mm system): the sides are drilled from the bottom to the top every 32 mm, in every bay
  that has shelves and in the bays without shelves too, so a shelf can go anywhere later. **First hole above the
  bottom** and **Last hole below the top** (32 mm by default) set where the rows start and stop; the rows stop at the
  last 32 mm step that fits. Every shelf keeps its own holes; a row hole nearer than 32 mm to a shelf's hole is left
  out.

The holes:

- **Rafix** (Häfele Rafix 20 / Rafix TAB): a Ø20 housing bore in the underside of each shelf end, its centre 9.5 mm
  from the side, so it opens into the shelf's end where the bolt comes in. It is 12.7 mm deep in a 16 mm shelf and
  0.5 mm deeper for every extra mm (13.7 mm in an 18 mm shelf). In the side a Ø5 × 12 bolt hole at half the shelf's
  thickness, on the shelf-pin rows; the adjustment holes are 32 mm above and below.
- **Hidden supports**: Ø8 × 10 in the side and Ø8 × 30 into the shelf's end at half its thickness, on the same rows.
- Rafix and hidden supports need shelves of 16 mm or more; a thinner shelf gives a warning. An L-shaped corner cabinet
  takes only pins or fixed shelves.
- The **Hardware** list counts 4 per shelf: **Rafix 20 connector housing** with a **Rafix 20 connecting bolt for a Ø5
  hole**, or **Hidden shelf support Ø8**. The drilling notes say how to drill them.
- The holes are in the drilling plan, the CNC files (the holes in the shelf ends go to horizontal drilling) and the
  exploded view (in green, with the shelf pins).

One shelf can stand on something else: click it and choose under **Shelf support** on its **This part** page (see
"Changing one part" below).

**Shelf spacing.** **Equal spacing** (as before: the number of shelves) or **Gaps of my own**. With gaps of your own
every bay lists its gaps (the top one first, as they stand):

- Type a gap's clear height (300 mm) or leave it at 0: an **equal share** (the gaps without a size share the room
  left equally). The **÷** box splits a gap into equal gaps (shelves go inside it).
- **＋ Shelf** adds a gap at the top, **✕** takes a gap out (one shelf fewer), **Equal spacing** spreads the same number
  of shelves equally, **Same in every bay** gives every bay this bay's layout.
- Beside it the bay is drawn to scale: every gap with its clear height, the equal shares light blue; click a gap to
  choose its row.
- The box under it takes the layout as text: `300 = = 400`, `= 900/3` (900 mm at the top in three equal gaps),
  `=/2`. Without any `=` the room left goes to the top (`300 400` → `300 400 =`). A layout that does not fit says
  why.
- The doors and drawers of the shelves-and-uprights window and moving one shelf with **This part** work with the
  layout.

**Hinges meeting the shelves.** The holes already move a hinge away from a shelf or a fixed board it would meet. Where
that is not possible, the warning is now in the form, under **Shelves and uprights** and under **Doors and drawers ▸
Hinges** ("The current settings make the hinges meet the shelves (Shelf 1, Shelf 6). Check the number of shelves or the
hinges' distance from the door ends."). **Quick fix…** beside it lists hinge distances and numbers of shelves tried on
this cabinet that free every hinge, the nearest first. The one you choose is written into the form; the model changes
with **✓ Apply changes**. When none helps, it suggests moving the shelf on its **This part** page or changing the door's
number of hinges.

### The shelves-and-uprights window: splitting gaps, doors and drawers

A gap between the shelves can be split again vertically (an **intermediate upright**) or horizontally (an
**intermediate shelf**). The new spaces can be split again too. For example: an upright between two fixed shelves and
a shelf beside it. Press **▦ Shelves and uprights…** on the **3. Shelves and uprights** step, or click a space in the
step's small preview. The window **Shelves, uprights, doors and drawers** draws the cabinet from the front, to scale,
with the clear size of every space. It has two tabs: **Shelves and uprights** and **Doors and drawers** (the
**▦ Doors and drawers…** button and the preview of step **4. Doors and drawers** open the window on that tab).

![The shelves-and-uprights window](guide/en/55_interior_shelves.png)

- Click a space. Ctrl+click chooses more spaces.
- The tools are picture tiles; a tool that does not fit the chosen spaces is grey, and its tooltip says what it waits
  for (for example "Choose two or more spaces side by side (Ctrl+click).").
- Set *Into [2] equal parts*, then press **Split across** (shelves) or **Split up** (uprights).
- **Merge** joins spaces side by side or one above the other. When there are boards, doors or drawers inside, you are
  asked first; they go too.
- **The one around** chooses all of the larger space that holds the chosen one, so you can merge it with its
  neighbour.
- Type the sizes from the left or the bottom into *Sizes of the spaces beside it* and press **Apply**. They are written
  as in a shelf layout: `=` an equal share, `300` exactly 300 mm, `600/3` 600 mm split in three. The number of spaces
  stays the same.
- **Undo** and **Redo** work inside the window. **OK** updates the cabinet in the form.

**An intermediate upright stands only on and under fixed shelves.** When it would stand on a shelf on pins, you are
asked: *"For this upright Shelf 2 must be fixed. Make it so?"* On yes that shelf becomes fixed and stays so: it can no
longer be put on pins, Rafix or hidden supports, also once the upright is gone. The map shows these shelves dark brown.

- Splitting a full-height gap of the bay horizontally adds a real shelf of the bay; the other gaps keep their sizes.
  The splits, doors, drawers and exceptions of the gaps above move to their new numbers.
- The full-height partitions (the number of partitions) are still set in the form.
- An intermediate upright is joined to the boards under and over it with the cabinet's connector (dowels with
  confirmat). A fixed intermediate shelf is joined to the boards beside it. The pins of an intermediate shelf on pins
  are drilled only along its own space. Two uprights in the same place over and under a shelf shift their joints half
  a step.
- The intermediate boards are in the cut list, the drilling plan, the sections, the exploded view, the CNC files and
  the part numbers: 2U1G2N1 an upright, 1H1G2S1N1 a shelf.

The **Doors and drawers** tab puts doors, drawers and fittings on the chosen gaps and spaces (it replaces the door map
and the gap map of the form). The map shows doors in blue; their dashed lines meet at the hinge edge. Drawers are
orange, with a handle.

![The doors and drawers tab](guide/en/56_interior_fronts.png)

- **Doors**: **One door** (one door over the chosen gaps or spaces; bays side by side too), **One on each**, **Two
  leaves** and **One leaf** (a door made two doors meeting in its middle, hinged on their outer edges, or one again),
  **Merge doors** (one door instead of the doors of one row or one column), **Into its gaps**, **Into rows** (each row
  its own door across the bays), **Into bays** (each bay its own door over its gaps) and **Door off**. A tool that
  cannot work says why on its tooltip, for example "Choose a door over two or more gaps.".
- **This door** (shown when a door is chosen): how it sits, **Over the edges** or **Inset**, and its hinge edge,
  **Left**, **Right**, **Top**, **Bottom**; the edges it cannot hang on are grey.
- **Drawers and fittings**: **Drawer** (a whole gap gets a drawer between the shelves, a space of a split gap a drawer
  of its own), **Rail** (hanging rail), **Basket** (pull-out basket), **Trouser rack** and **Take out**. A gap holds one
  thing (see "Wardrobe and corner fittings" below).
- A selection that is not a rectangle (an L, a diagonal) is not stretched quietly: the window says which gaps are
  missing. A door made by merging or splitting starts with the cabinet's settings (its old hinge side does not carry
  over). The doors of a bay set by the form's **Number of doors** stay the form's.
- A door over a drawer: the drawer stays behind the door as an inner drawer (set back, no handle, its front inside the
  opening). A drawer with its own front needs its gap left out of the door.
- When the number of shelves or partitions changes, only the doors, drawers and fittings that no longer fit are taken
  out; the rest stay. A line under the step's preview says what went and why.
- The hinges go on the board at the door's edge: a side, a partition or an intermediate upright. An overlay door lies
  over half of an intermediate upright or shelf (half crank) and fully over the outer edges. When both faces of an
  intermediate upright carry hinges, the plates move half a step where they would meet. A flap may hang on a fixed
  intermediate shelf.
- A drawer's slides are screwed to the boards on both sides of its space. A drawer behind a door is an inner drawer:
  25 mm back, without a handle. The intermediate upright beside it must stand at the front for the slides, so the
  shelves under and over it cannot be set back; **This part** leaves that out of the range.
- Part numbers: 5D1G3S2 a door (T3: the last space, Y: the right leaf of a pair), 6F1G3S1S1 a drawer front, 7B1G3S1S1L a
  part of the drawer box.
- A door's hinge side, fit and style, and a drawer's front and depth are changed on the **This part** page too.
- Not yet: fittings (rails, baskets) in split spaces. Metal drawer boxes do not go behind doors.

A ready example: in the **Template** menu, **Bookcases and shelves ▸ Bookcase with drawers and doors**.

### Doors

Step **4. Doors and drawers** starts with a small preview of the cabinet with its doors and drawers; a click on a
space (or **▦ Doors and drawers…**) opens the **Doors and drawers** tab of the shelves-and-uprights window with that
space chosen (see above). Under the heading **Doors** come **Number of doors**, **Doors** (**Hinged** / **Sliding**,
see below), on a corner cabinet **Corner doors** (**Open**, **Bi-fold**), then two headings:

- **Opening and look**: **Opening side**, **Front fit**, **Door gap (reveal)**, **Door style**, the **CNC front
  design** and, on framed doors, the **Frame joint** (**Butt**, **Mitre**);
- **Hinges**: **Hinge opening**, **Hinges from the door ends**, **Hinge system** and the hinge-shelf warning (see
  "Handles, hinges and runners" below for the details).

The drawers follow under the heading **Drawers** (see "Drawers" below). The handle is in step **6. Accessories**.

**Picture tiles.** The choices of this step are tiles: a small picture with one word under it; hold the mouse over a
tile for its full words. The setting's name stands above its tiles, and the tiles take the panel's full width. Tiles
are used for the door system (**Hinged**, **Sliding**), the opening side (**Left**, **Right**, **Top**), the front fit
(**Full**, **Half**, **Inset**), the door style (**Flat**, **Framed**), the CNC front design (**Plain**, **Shaker**,
**Grooves**, **Finger grip**), the frame joint and the hinge opening (a picture of the opening door seen from above:
**95°**, **105°**, **110°**, **165°**; only the angles the chosen hinge system offers are shown). Sliding doors have
**Pull** tiles (**Flush pull**, **Own profile**). Step **6. Accessories** and the door and drawer pages of **This part**
use tiles too.

**Doors on single gaps.** With **Number of doors** at 0, the doors are put on the gaps in the **Doors and drawers**
tab of the shelves-and-uprights window (see above); the form no longer has a door map. A door's fit and hinge edge
are set there under **This door**, or on its **This part** page.

**CNC front design** (for flat doors): **Plain**, **Shaker look (routed pocket)** (a 4 mm pocket inside a 70 mm
border), **Vertical grooves** (100 mm apart) or **Routed finger grip (no handle)** (a grip routed behind the top edge).
The design goes into the 3D model, the drilling plan and the CNC files; a door that is not MDF gives a warning.

**A lift-up flap.** On a cabinet with one door and no partition, **Opening side ▸ Opens upwards** makes the door a
flap on gas struts. The strut (50–200 N) is chosen by the door's weight and height; a door over 600 mm wide gets two.
For a door over 700 mm high or a very heavy one, a folding flap is suggested.

**The hinge type is chosen by itself**, by how each door sits: a door over the carcass edge (full overlay, a single
unit) takes a **straight arm**, a door sharing its partition or shelf with the door beside it (and a half overlay
cabinet) a **half crank**, a door inside the opening an **inset crank**. Under the hinges the step says, for example,
"Hinges by door: 2 × straight arm, 1 × half crank"; a click on a door shows **Hinge: half crank** with its picture and
why on **This part**. The accessory list and the drilling plan use the same type.

### Sliding doors

**Doors ▸ Sliding** (step 4) puts 2 to 4 doors on a double track between the sides, as in a wardrobe.

1. Choose **Sliding**. A window first counts what changes in this cabinet: the doors' sizes and channels, the number of
   doors, the 80 mm the track takes and the depth left behind it (and the depth needed when that is too little for
   hanging clothes), the outside drawers and the doors on single gaps that go, the hinge settings that no longer apply.
   Nothing changes until you press **Yes**.
2. The last door is always in front; the others take the rear and front channels in turn (2 doors: rear, front;
   3 doors: front, rear, front). Each door is (inside width + (n − 1) × overlap) / n wide.
3. **Track type** (two picture tiles): **Top-hung** (the doors hang from rollers in the top track, only a guide
   below) or **Bottom-running** (the doors run on rollers on the bottom track, a guide above): the two kinds sliding
   wardrobes use most. The **Track system** list shows that type's systems only, and a line under it says what the
   chosen one gives: the door widths, the most weight, the overlap, the track depth, the gaps above and below the
   doors. Choosing a maker's series of the other type switches the type too. A click on a sliding door opens **This
   part** with **Sliding track of this cabinet**: the same tiles and list, for every door of the cabinet at once (one
   Undo step); systems mounted in front of the carcass (Hettich TopLine L) cannot be built yet and stay grey.
   **Track system**: first Freeniture's two generic systems, **Bottom-running, double track** (wheels below, up to
   60 kg per door, usual for wardrobes) and **Top-hung, double track** (40 kg), marked "check with your catalogue";
   then the makers' series: Häfele Slido Classic 40 IF C, Häfele HAWA-Combino 35 IF, Hettich SlideLine M (inside the
   carcass, 2 tracks), Samet SMT 100. Hettich TopLine L (in front of the carcass) is grey: it cannot be built yet.
   - A maker's series sizes the doors by the formula of its own document (from the inside height or the overall
     size, the overlap, the side gap), drills its fixing holes and the groove under the door, and checks its largest
     door height, weight and width as warnings. The cabinet keeps a copy of the series.
   - A value the document does not give (Samet's door height, for example) is filled with the generic one and the
     summary says so; a value read from a section drawing (SlideLine M − 27) is marked "check against a sample". The
     source document, the missing values and the system's note show under the summary and in the hardware notes.
     There are no article numbers.
4. The track takes the front 80 mm of the carcass (90 mm top-hung): shelves, partitions and inner drawers stay behind
   it by themselves. The doors are shorter than the inside height by the system's allowance.
5. **Overlap where the doors meet** (30 mm by default), **Pull** (tiles): **Flush pull** (Ø50, about 1 m from the
   floor, on the edge the door is pulled by; on a rear door past the overlap) or **Own profile**, and **Soft close**.

- The hinge rows, the handle and the outside drawers are hidden for sliding doors; put drawers inside, between the
  shelves (the **Doors and drawers** tab of the shelves-and-uprights window).
- A live summary and the warnings stay under the rows; the step's header says, for example, "2 sliding doors ·
  Bottom-running, double track". Warnings: a door heavier or wider than the system takes, a narrow and tall door (it
  warps), an inner drawer or basket that cannot pass the opening left by a pushed-aside door. A door's **This part**
  page says which channel it runs in.
- The hardware list has the top and bottom track (cut to the inside width), the carrier set, guides, stoppers, soft
  close, flush pulls, track screws and brush seal. The drawing marks the doors with a double arrow; **Open / close**
  slides them sideways.
- Template: **Wardrobes ▸ Sliding-door wardrobe, 2 doors** (1800 × 2200 × 650: full-height hanging and shelves). It
  is built without a warning. The 3-door sliding wardrobe is no longer in the menu; older projects keep it, and a
  wider wardrobe can take 3 sliding doors (**Number of doors**).

### Drawers

Under the heading **Drawers** of step **4. Doors and drawers** (the drawers no longer have a step of their own) the
drawer block is set: **Number of drawers** and the **Layout** first, then the headings **Drawer runners** (the
**Runner type** tiles, the **Drawer runner system**, the metal drawer box's rows, the slide length), **Between the
shelves** (the drawers and fittings in single gaps, see below) and **The drawer box** (**Drawer bottom**: **Nailed**,
**In a groove**, **In a rabbet**). The choices are picture tiles, as for the doors. The **Layout** tiles read
**Equal**, **Fixed height** and **Each its own**:

- **Equal** (split the front equally): the drawers share the front equally;
- **Fixed height**: every drawer is **Height of each drawer** high;
- **Each its own** (each drawer its own, with two or more drawers): a **Front height** box per drawer (the top one first), and
  beside them the drawer block drawn to scale, again at every change. **0 = the common share**: in a fixed-height
  layout the common drawer height, in an equal split an equal share of what the others leave (on a 620 mm front
  140 / 0 / 0 gives 140 / 240 / 240). When every box is filled and they do not add up to the front, the step says
  why ("leave one drawer at 0"). **Split equally** takes them all back to the common share. When the cabinet gets
  taller or lower, the drawers at 0 grow or shrink; those given a size stay. With shelves or doors in the cabinet too,
  **Common height (the drawers at 0)** and **Where the drawers are** show as well.

**Where the drawers are** has the tiles **At the bottom** and **On top**.

One drawer's front height, its depth (runner length) and its inside height are changed on its front's **This part**
page (see "Changing one part" below). The runners and the metal drawer box (Samet Smartbox) are described under
"Handles, hinges and runners" below.

### Drawers between the shelves

A drawer goes into a single gap in the **Doors and drawers** tab of the shelves-and-uprights window: choose the gap,
press **Drawer**; **Take out** takes it out. In step **4. Doors and drawers**, under the heading **Between the
shelves**, **Their fronts** (**Over the edges**, **Inset**) and **Their depth (slide length)** set those drawers. With
drawers in two gaps one above the other, the row **Between the drawers** appears:

- **Fixed board** (the default): the shelf between the two drawers is no shelf any more. It is jointed like the
  carcass (with the cabinet's connector: minifix, confirmat…) instead of resting on pins, and runs full width to the
  back.
- **No board**: that shelf is not made. The drawer fronts grow by half the shelf's thickness each, so only the door
  gap stays between them; the boxes and runners stay where they were.

The cut list, the holes and the exploded view follow. One shelf's support is still changed on its **This part** page.

### Wardrobe and corner fittings

The **Doors and drawers** tab of the shelves-and-uprights window has, under **Drawers and fittings**, **Drawer**,
**Rail** (hanging rail), **Basket** (pull-out basket) and **Trouser rack**. Choose the gaps and press one; **Take out**
takes it out. A gap holds one thing.

- **Hanging rail**: an oval 30 × 15 rail, 45 mm under the board above, in the middle of the depth left, on two end
  supports; a rail over 900 mm also gets a middle support under the board above. Warnings: less than 520 mm deep (a
  jacket rubs the door), less than 900 mm under the rail (shirts and jackets need 900, coats 1400).
- **Pull-out basket** and **Trouser rack**: the catalogue size that fits the bay (30, 40, 45, 50, 60, 80, 90 cm
  cabinets; trouser racks 60–100) and the longest runner that fits are chosen; more than 25 mm left free in the bay
  gives a warning. Behind a hinged door a runner spacer is added to the list; a 95° hinge gives a warning.
- **Corner fitting** (step 2, on corner cabinets, tiles **Shelves**, **Carousel**, **Pull-out**): **Corner carousel
  (3/4)** in an L-shaped corner (Ø700, 750 or 800 by the arms) or **Pull-out corner system** in a blind corner (a
  cabinet wider than 1000 mm, a door of 450–600 mm). The shelves go to 0: the fitting has its own trays.

### Base and legs

![Base and legs with a leg chosen](guide/en/50_base_legs.png)

Step **5. Base and legs** says what the cabinet stands on. **The cabinet stands on** has four picture tiles,
**On the floor**, **Plinth**, **Legs** and **Legs + plinth** (on a table only **On the floor** and **Legs**; the tiles
close up without a gap):

- **On the floor (no base)**;
- **Plinth (the sides reach the floor)**: **Plinth height**, **Plinth setback**, **A plinth at the back too** (with
  **Back plinth in from the back**) and **Plinth supports** (0–6), **Equally spaced** (one alone in the middle) or
  **At my sizes** (their centres from the left). The back plinth and the supports are for straight cabinets; the
  supports only in a plinth between the sides. The cut list has them as parts of their own.
- **Legs**: chosen from the pictures below;
- **Legs behind a plinth (clipped on)**: hidden adjustable legs with a clip-on plinth across the cabinet's width in
  front of them. Here one value, **Plinth and legs set back** (at most 100 mm), sets both: the front legs stand just
  behind the plinth and go back with it; with a back plinth the back legs follow it too.

**The leg gallery** shows the legs by their pictures, in groups: **Hidden and adjustable** (kitchen leg, adjustable
metal leg round or square, screw-in levelling foot), **Glides** (plastic glide, 4–7 mm, under the sides), **Furniture
legs** (conical, prism, square), **Solid wood and metal** (cone or prism with a metal tip) and **Luxury** (bun foot,
turned, hairpin, metal cone).

- Hold the mouse over a picture for a description. The chosen leg is shown large with its height range.
- **Size at the top** and **Size at the floor** (Ø or □); **Leg colour** and **Colour of the metal tip** are tiles with
  a colour sample, only the colours the chosen leg comes in; a hairpin leg has **Rods**: 2 (bent in a U), 3 or 4
  (meeting in a round foot).
- **I set how far in the legs stand**: **From the sides** and **From the front and the back** (with a clip-on plinth
  only **From the sides**). The line at the bottom says how many legs there are and where.
- The hardware list names the leg with its size and colour (for example "Solid wood conical leg, metal tip 180 mm,
  Ø50/Ø30, Walnut, metal tip: Gold (brass)"), with the plate screws, M8 inserts, glide screws, plinth clips and
  support screws. The render draws the leg in its colour.
- The leg models (conical, prism, square, metal tip, turned, hairpin, metal cone) go up to 900 mm, so a table can
  stand on them.
- Older projects' adjustable feet open as **Legs** with the **Screw-in levelling foot**.
- The kitchen-wide plinth height when a kitchen is made stays where it was.

### Handles, hinges and runners

![Accessories: a bow handle, drawers with their own handle](guide/en/51_accessories.png)

Step **6. Accessories** now has only the handles: **Door handles** and **Drawer handles**. The hinges and the drawer
runners are on step **4. Doors and drawers**, under the headings **Hinges** and **Drawer runners**, where you look for
them. A cabinet with no doors or drawers says so on the Accessories step. A cabinet whose doors are put on single gaps
(number of doors 0) shows the handle settings too.

**Door handles**

1. **Handle** is a row of picture tiles: **Bar**, **Knob**, **Profile**, **Push**, **Gola** (hold the mouse over a
   tile for its full name).
2. Under it a picture gallery: **Bar handles (two holes)** — Rail, Bow, Square bar, Flat bar, Long slim, Cup, Wood bar;
   **Knobs (one hole)** — Round knob, Square knob, Mushroom, T knob, Ring, Wood knob. Hold the mouse over a picture
   for a description. Clicking a knob's picture switches **Handle** to **Knob**.
3. **Hole spacing** offers the sizes the model is sold in (Rail 96–320, Long slim 192–1216, Cup 64 or 96 …).
4. **Colour** is a row of colour tiles with the model's colours: stainless steel, chrome, matt black metal, gold
   (brass), copper, anthracite; the wood ones oak, walnut, natural beech or black (short names under the tiles, the
   full name in the tooltip).
5. **Handle position**, as tiles: **Top**, **Centre**, **Bottom** or **By the rule** (a base door's at the top, a
   wall door's at the bottom, a tall door's 1 m from the floor).

**Drawer handles**: **Drawer fronts**: **Same as the doors** or **Their own handle**. Their own handle has its own
gallery, **Hole spacing**, **Colour** (colour tiles) and **Handle position**.

**Hinges** (step **4. Doors and drawers**): **Hinge opening** (tiles: 95° / 105° / 110° / 165°, the angles the
hinge system offers), under it **Hinges from the door ends** (60–300 mm, 100 by
default: the centre of the first and the last hinge cup from the door's bottom and top ends) and **Hinge system**
(see "Your supplier's hinges and runners" below). The hinge-shelf warning and **Quick fix…** show here too (see
"Shelves and uprights" above).

- **Hinge cup screws**: for hinges screwed on (the Freeniture standard and the makers' screw-on models: Blum, Grass,
  Hettich, Samet) the cup's two screws get Ø2.5×10 pilot holes: on the standard hinge 45 mm apart, 9.5 mm from the cup
  centre away from the edge; on a maker's hinge as its catalogue places them (e.g. Samet Star 48/6). They are optional
  pilot holes. Hinges pressed in with dowels (INSERTA, press-in) keep their Ø8 dowel holes. A folding (L corner)
  hinge's cup gets the same pilots. The drilling notes have a "Hinge cup screws: …" line.

**Drawer runners** (step **4. Doors and drawers**): **Runner type** tiles (**Side-mounted**, **Concealed**, **Metal
box**), the **Drawer runner system** list, then **Choose the slide length automatically** and the slide length. A
**Runner type** tile chooses the first system of that type in the list (**Side-mounted**: the Freeniture standard);
choosing a system of another type in the list moves the tile to it. The list is sorted by type. The **Hinge system**
stays a list: the makers' hinges share no common type, and the hinge type is chosen by itself for each door. A drawer's
own **This part** page offers the runner system too (see "A drawer front" below).

**A metal drawer box: Samet Smartbox.** Choose **Samet Smartbox** as the drawer runner system and three rows show:

- **Metal sides** (tiles **None**, **Single**, **Double**): **Without gallery rails** (99 mm), **Single gallery rail**
  (155 mm), **Double gallery rails** (219 mm). A drawer too low for the chosen height takes the highest that fits; when
  none fits (at least 102 mm without a gallery) the step says so.
- **Load**: 40 kg or 65 kg (the 65 kg runners from 450 mm; shorter drawers take 40 kg).
- **Colour**: **White** or **Grey** colour tiles (in the article numbers and in 3D).

The metal sides are bought with the runners: they are not on the cut list, the sheet plan, the labels or the CNC
files, and are not drilled. 3D, the technical drawing and the exploded view show them as a grey box (their **This
part** page says so and offers no change). For each drawer the workshop cuts only the **bottom** (inside width − 81 ×
runner length − 5) and the **back** (inside width − 90; 68 / 116 / 180 mm high), both in the **Drawer box board** of
step **8. Materials and thicknesses** (16 or 18 mm). The inside depth must be at least the runner length + 3 mm.

- Holes (Samet catalogue p. 290–295, Smartbox manual p. 4–5): the runner screws in the carcass sides 32 mm above the
  runner's bottom, 37 and 69 mm and 37 + D mm from the front edge (one more each on 65 kg), the lowest drawer's runner
  on the carcass bottom; the front fixing holes behind the front 51.5 and 83.5 mm above the runner's bottom, inside
  width − 35 apart; on drawers with gallery rails the rail holes Ø10×12 at 147.5 (and 211.5) mm, inside width − 29
  apart; the back bracket screws in the back face of the drawer back, 19 and 51 mm above the bottom, 9 mm from the
  ends.
- The hardware list: the basic set (runners + metal sides + front fittings), back brackets and gallery rails with
  their article numbers; on drawers 600 mm and wider a front stabiliser (its holes marked with the stabiliser
  itself); 3.5×16 screws.
- Not yet: inner drawers behind a door (Samet's "In-Box" models with a metal front; refused with the reason), a metal
  back, drilling the stabiliser holes, the true profile of the metal side in 3D.

- The holes stay as they were: two Ø5 holes for a bar handle, one for a knob. The 3D view, the render and the
  hardware list show the model and its colour, for example "Bow handle · 128 mm hole spacing · Gold (brass)".
- The step's header sums it up, for example "Bow handle 128 · drawers: Cup pull".

**Gola (handleless).** **Handle ▸ Gola** is for base and tall cabinets with flat overlay doors. Every door ends 30 mm
lower for the fingers; an L profile slot is cut at the top of the sides (and partitions), a C profile slot between the
doors; the top (or the front rail) sits back by the slot's depth (27 mm). The hardware list has the L and C profiles
at the cabinet's width, their end caps and screws. The Gola drawer base template is no longer in the menu: start from
**Kitchen ▸ Kitchen drawer base** and choose **Handle ▸ Gola**.

### The back panel

Step **9. Back panel** has the back on its own. **Back** is a row of small picture tiles (**Nailed on**, **In a
groove**, **In a rabbet**, **Open, a rail**, **No back**; the full words in the tooltip):

- **Nailed on (overlay)**: on the rear edges; the hardware list has back nails or staples (about one every 100 mm)
  instead of screws;
- **In a groove (set in from the back)**: **Groove from the rear edge** and **Groove depth**;
- **In a rabbet (flush with the back)**: **Rabbet depth**, at most 60 % of the carcass board (more gives a warning);
- **Open (no back, a rail at the top)**: no back board, a rail at the top back as before. On any cabinet with an open
  back the **Back rail height** can be set;
- **No back (no rail either)**: neither a back nor a back rail, for a cabinet fixed in a niche or to another cabinet.
  It is the open back with a rail height of 0. Going from **No back** to **Open** brings the rail back at its usual
  height (100 mm). Tables, benches and beds do not offer it: their rails are part of the carcass.

The back board and its material are in this step too, and the rails: **Back rail height**, and on tables, desks,
benches and beds **Front rail height** and **Headboard above the bed** (they were in **Outside dimensions** before).
Tables and beds show this step with only their rails.

**Split the back** (for packing; small tiles): **Whole**, **Equal** (**Number of pieces**, 2 to 10), **Every … mm**
(**A piece every**), **At the partitions** or **My sizes** (**Piece sizes**, written like a shelf layout: `600 = =`).
**Pieces**: **Side by side** or **One above the other** (at the partitions always side by side).

- The pieces are apart on the cut list, the labels and the 3D model: Back 1/3, 2/3 … (part numbers 05, 052, 053).
- Each piece is cut 1 mm shorter than its share, so the pieces go in side by side without forcing. The 1 mm comes off
  the piece's cut edge (a middle piece loses half a millimetre at each cut edge); the outer edges sit in the groove as
  before. For example, a 1200 mm back split every 500 mm gives 499, 499 and 199 mm.
- Where a cut falls on the middle of a partition (one above the other: of a fixed shelf), the pieces are nailed to
  it. Where it does not, a **back joining profile** of the cut's length goes into the hardware list and the cost
  (its price under the catalogue key `back_joint_profile_<length>`). The note under the step says how many pieces and
  profiles there are.

### Position: several cabinets side by side

Step **11. Position (for several cabinets)** says where the cabinet stands. **Back left corner, X** and **Back left
corner, Y** are the place of the back left corner of the cabinet's carcass; **Height above the floor (Z)** and
**Rotation** are there too. **Rotation** is four tiles (**0°**, **90°**, **180°**, **270°**; the cabinet seen from
above, its front a blue line), and after a corner **Next cabinet** chooses **This wall** or **Other wall** (a corner
seen from above).

- Cabinets with the same Y have their backs in one plane. A 320 mm deep wall cabinet and a 560 mm deep base cabinet
  meet at the wall with their backs, not with their fronts.
- With **Place side by side automatically** on, X and Y are set for you: a new cabinet goes next to the cabinets at
  the same height, its back on the line of their backs (after a corner cabinet it goes on along the other wall).
- **＋ Add cabinet** with a cabinet selected no longer puts the new cabinet in the selected one's place and name: it
  goes beside the others with a name of its own (the template's name and the next number). When the place you typed
  is taken by another cabinet, the new one goes beside it and the panel says so.
- When a cabinet gets wider, the cabinets touching it on the right are pushed along: every cabinet whose height
  overlaps it (a wall cabinet beside a tall cabinet too), and those on the same back line move with it.
- The assistant's commands still use the cabinet's own origin, the front left bottom corner of its carcass. A
  cabinet the assistant adds without a place gets its back on the others' back line.

### Tables, desks, benches and beds

The furniture of a home is made on the cabinet side. At the top of step **2. Outside dimensions**, **What it is**
has three tiles: **Cabinet** (a box), **Table** (a table, desk or bench: no bottom) or **Bed** (no top, a headboard).

- **Table, desk or bench**: no bottom. The top lies on the two sides (the sides stand on the floor), or, with
  **Legs** chosen in step **5. Base and legs**, the sides become aprons and the legs stand in the corners inside the
  aprons, screwed under the top (leg length = height − top). Step 5 then offers only **On the floor** and **Legs**;
  with legs the height row is **Under the aprons (the legs reach the top)**. The door, drawer and accessory steps are
  hidden; there are no partitions and no corners. The **Back panel** step shows only the rails: **Front rail height**
  (a table's apron, a bench's rail) and **Back rail height** (a desk's modesty panel; 0 = none). The top's overhang
  has **Past the back** too (tables only). A table stands on four corner legs (no leg in the middle).
- **Bed**: no top; the mattress lies on the bottom between the sides. In the **Back panel** step the **Front rail
  height** is the footboard; **Headboard above the bed** (0 = no headboard, a back rail instead) stands on the floor,
  and the sides and the bottom are joined to it. On a deep piece the legs are also set in rows along its length.
- Templates: **Tables, desks and benches** ▸ **Desk**, **Dining table with panel legs**, **Dining table on legs**,
  **Bench**; **Bookcases and shelves** ▸ **Wall shelf**; **Bedroom and living room** ▸ **Double bed (160×200)**,
  **Chest of drawers**. The coffee table and the single bed are no longer in the menu; older projects keep
  them.
- The drilling plan, the CNC files, the cut list, the hardware list and the **This part** page work for them as for
  any cabinet; the drilling notes have a "Table: …" or "Bed: …" line.

### Bent edges

A cabinet's edges can be bent round: the board is kerfed on its inside face and bent.

**Bent edges…** (an orange arc) is in the **Freeniture ▸ Cabinet** menu; it opens the cube window of the selected cabinet. On a side, the top or the bottom, **This part** ▸ **Bend round
the cabinet's edge** has **Bend the edges on the cube…** too.

The window shows a cube of the cabinet's size: drag it to turn it, click one of its 12 edges and that edge's settings
open beside it. Bent edges are round and orange on the cube, the chosen edge blue.

- **Bend this edge**, **Radius** (outside), **Board that bends** (at a side's top or bottom edge, the side bends
  into the top, or the top into the side).
- **Past the arc**: **Ends with the arc**, runs on by a size (**Runs on**) or **Runs on to the far side** (only at a
  side's top or bottom edge: the side takes the place of the top or the bottom).
- **Where the run meets a board** (dowels or glue only), **Support arcs** (quarter circles glued under the arc, how
  many), **Lining inside** (a flexible board hiding the kerfs, mm).
- Under them the number of kerfs and how much longer the flat board gets. A choice the cabinet cannot take says why
  and **OK** stays shut. **Remove every bend**.
- **Kerf settings…**: **Cutter width** (6 mm), **Kerf spacing** (centre to centre, 10 mm), **Skin left** (2 mm), the
  smallest radius (28 mm in an 18 mm board); **Use these for new bends too**. **OK** is one **Undo** step.

What follows by itself: the straight part of the bent board starts where the arc ends. Boards in the arc's plane
(tops and shelves at an upright edge, the back at a top edge) are cut to the arc at the corner; boards along the run
(plinth, rail, a shorter top or side) end beside the arc. Shelves that would enter the arc of a top or bottom front
edge move behind it by themselves, their shelf pins with them. Doors: at an upright front edge they start after the
arc, at a top or bottom front edge they end under (over) it, at a top or bottom side edge their corner is rounded with
the arc; the door is hinged on the other side from the bent side, and when both sides are bent (an arch) the hinges
come far enough in from the door ends to stay clear of the arcs. The end of a run is doweled to the far board (a run
to the far side: to that side).

Not possible (refused with the reason): two bent edges meeting in a corner; a front with drawers; two doors beside an
upright front edge; two front edges without a partition; a back edge with a grooved or rabbeted back; a top edge with a
worktop, an overhanging top or a rail; a top front edge with a Gola profile; a top edge with a lift-up flap; a bottom
side edge when the sides reach below the bottom (a plinth between); a bottom front edge over a plinth; a top or bottom
side edge with framed doors; corner cabinets, gaps, appliance niches, sliding doors, tables, beds; a filler or end
panel beside the arc.

- In the outputs: the cut list gives the bent board at its flat size with a note such as "top bend: 23 kerfs …", the
  lining as a strip of flexible board, the support arcs as boards shaped as quarter circles; the CNC face programs and
  DXF have the kerfs in the inside face and the holes in the run; in 3D the board, its kerfed arc and the run are one
  piece; the drawing sheets draw the arc, the kerfs and the lining in sections and views.
- For the assistant: cabinet_update `bends` (e.g. `["front_left radius=150 extend=40", "top_right radius=200
  board=top support=2 cover=3"]`, `extend=far`, `join=glue`), `kerf_width`, `kerf_pitch`, `kerf_skin`.
- Known limits: the front edge band of a bent board is at the end of the run; there is no bending three ways at one
  corner (a ball corner).

### Part exceptions

The rules make the cabinet: the number of shelves and doors, the handle. Sometimes one part must be different: one
shelf two holes higher, one door with glass, one handle a little lower. These are **part exceptions**.

1. Select a cabinet that has some. At the very bottom of the form (under the last step) a folded box says how many, for
   example **▸ Part exceptions: 3**; click its title to open it. When an exception cannot be applied, the box comes
   open by itself.
2. Each line names a part and what is made differently. Holes, cut list, labels and drawings follow them.
3. **Back to the rule** makes that part as the rule makes it again, in one **Undo** step.
4. With fewer shelves the exception of the shelf that went is kept: the line says the part is no longer there. Add
   the shelf again and the exception applies again; **Remove** deletes it for good.

![Part exceptions](guide/en/27_exceptions.png)

> Tip: an impossible exception (a shelf on a drawer, a hinge where no side is behind the door) is never made;
> Freeniture says why. **This part** on a line opens that part's page (below).

### Changing one part

With a cabinet selected the panel says "To change a part, click on it."

1. Click a shelf in the 3D view (or in the product tree). **This part** opens in the panel: the part's name on top,
   below it what this part can change. Without the mouse in the 3D view, use **Choose a part**.
2. Press **▲ One hole up**: the shelf moves one hole of its 32 mm row, and its holes go with it. Every press is one
   **Undo** step.
3. A setting that differs from the rule shows **Rule: …** under it and **Back to the rule**, which takes that setting
   back; a setting as the rule makes it shows nothing more.
4. A length is one row: **▼ 10**, the value, **▲ 10** and **Apply** (hold the mouse over a button for its full name).
   Type an exact value and press **Enter** or **Apply**. A shelf on pins, Rafix or hidden supports stays on its row of
   holes; for any other height make it **Fixed (jointed)** under **Shelf support** first, then type the height.

![This part: a shelf](guide/en/29_this_part_shelf.png)

- **Shelf support** (tiles): **Pins**, **Rafix**, **Hidden** or **Fixed**, for this shelf only.

**Board thickness.** The sides, the top and the bottom, the shelves, the partitions and the uprights and shelves that
split a gap have **Board thickness** (6–60 mm) in their first group (**Part**, or **Shelf**). Type the value and press
**Enter** or **Apply**; **▲** / **▼** change it by 1 mm. With several boards chosen (two sides, say) the value goes on
all of them. **Back to the rule** gives the board the cabinet's thickness again.

- The board keeps its outer face: a side its outside, the top its top face, the bottom and a shelf their underside, a
  partition its centre. The boards that meet it get shorter or longer by the difference, so the cabinet's outside size
  stays: with a 25 mm top the sides and partitions get 7 mm shorter, and so does a back in a groove.
- The holes follow the board's true thickness: the shelf pin depth, the back groove, the screws of a sliding door
  track. A thin board gets the joint warnings (a Minifix in a 12 mm side, for example).
- Where it cannot be done, the page says "Not applied" with the reason: a side that carries drawer runners, another
  part where the thicker board would go (an inset door, say), an L-shaped corner cabinet, a cabinet with bent edges,
  an appliance cabinet.
- The cut list and the sheet plan put boards of another thickness on sheets of their own.

A door's page is short. Its choices are picture tiles with one word under each (the full words when you hold the
mouse over a tile), as on the cabinet's steps: **Opens**: **Left** | **Right** | **Top** | **Bottom**, the hinge angle
(the angles its hinge offers), the number of hinges, the door style (**Flat**, **Framed**, **Glass**) and, on a framed
door, the frame joint (**Butt**, **Mitre**). **Hinge of this door** is a drop-down
list. Its handle (**Bar**, **Knob**, **None**) and **Leave this door out** are there too. A click on a handle shows the
handle only:

- **Align the handle** (tiles): **Top**, **Centre**, **Bottom** or **By the rule** (a base door's at the top, a wall
  door's at the bottom, a tall door's 1 m from the floor). Aligning it takes its own move back to 0.
- **▲ 10 mm up**, **▼ 10 mm down** and the exact position (+ up, − down from where it is aligned).
- **Hole spacing (bar length)**: a bar handle **▲ 32 mm longer** / **▼ 32 mm shorter** or an exact value (a multiple
  of 32). The bar is 12 mm longer at each end; the 3D model and the hardware list show it at its new size.
- Fine settings: **From the opening edge** (40 mm by the rule; a flap's from its free edge) and **From the top or
  bottom edge** (the nearest hole of a handle at the top or bottom, 60 mm by the rule).
- **Remove this handle**.
- **Every handle of this cabinet**: the same **Top / Centre / Bottom / By the rule** tiles and **10 mm down / up**,
  for all the handles of the cabinet at once (one Undo step). Aligning changes the cabinet's **Handle position** and
  takes out the handles' own alignments and moves.

The cabinet's own form (**6. Accessories**) has the **Handle position** too, as tiles: **Top**, **Centre**,
**Bottom**, **By the rule**, applied to the whole cabinet with **✓ Apply changes**.

The exact value boxes no longer put a value out of range quietly back: they say "… cannot be set: … goes from … to …",
with the range under the box. Under a length the page writes only its range (for example "From 64 to 416 mm"); what
the setting does is in its tooltip (hold the mouse over "ⓘ Point here for what it does" where there is no range). The **Stile and rail width (profile)** box of a framed door has this range:
- **The least:** enough that the hinge cup stays clear of the panel groove. With 110° hinges that is 53 mm (cup edge +
  cup radius + 3 mm of wood + 10 mm groove). For the groove and 20 mm of visible profile, no profile is under 30 mm.
- **The most:** take the smallest centre panel (50 mm) off the door's narrow side and halve the rest. A 397 mm wide
  door gets (397 − 50) / 2 = 173 mm.

Every board takes another material, edge bands and grain (**Along**, **Across**, **None**: tiles). The material is
chosen in the **material picker** (see "Board stock and materials" in chapter 5): a list with every material's colour,
and under it **Give to**: this part (or the parts chosen), **All doors and drawer fronts**, **All carcass boards**,
**The back and drawer bottoms** or **The whole cabinet**.

- **Number of hinges** follows the door's height (a flap's width); it can be changed here, but to at most two more
  than it asks for and never closer than 250 mm apart: a 500 mm door takes 2, a 1200 mm door 5, a 1720 mm door 6. More
  is refused with the reason; a production rule asking for more gives the door as many as it takes, with a warning.
- **Two leaves** (with the number of doors at 0, in the **Doors and drawers** tab of the shelves-and-uprights
  window): choose a merged door and press **Two leaves** — two doors meeting in its middle, hinged on their outer edges
  (the left leaf on the left, the right one on the right); **One leaf** makes it one again. **This door** (over the
  edges / inset) is set on both leaves together.

- **The door's hinge**: **Hinge opening** (95° / 110° / 165°; 165° for a corner or a door that must open wide) and
  **Hinge of this door** (**Freeniture standard (no maker)** or a maker's line from the library) are for this door
  only. Its holes, the hardware list (a line of its own) and the warnings follow this door; an angle the chosen line
  does not have is refused with the reason.
- **Connectors and holes** (a group of its own): the part's connectors by kind and number and the part they join it
  to, and its other holes. When the holes are drilled into the 3D model, a click on a hole tells at the top of the
  page what the hole is: its diameter, depth, face and joint. Two settings are here too:
  - **Joints of this board** (carcass boards: bottom, top, shelf, partition, plinth…): the connector of this board's
    joints only — **Minifix + dowel**, **Confirmat screw**, **Dowel + glue**, **Pocket screw**, **Angle connector**
    or your own connector. The other boards keep the cabinet's (step 7).
  - **⇅ Drill the holes on the other face** (boards with minifix housings or pocket holes: bottom, top, fixed shelf,
    partition, plinth, rail…): that board's minifix housings or pocket holes go into its other large face, e.g. where
    the board is seen from below or the machine drills from that side. The bolt and screw holes in the other board
    and the dowels stay. It takes angle connectors to the board's other face too (with a warning when no board meets
    it there). Press again for the rule; one **Undo** step. It is not offered for dowels and confirmat (a dowel goes
    into the edge, a confirmat through the side from outside). Bound parts already put the housings in the face
    opposite the board's good face; changing the good face turns them too.
  - **A click on a rule hole** opens a hole card at the top of the page: what it is (shelf pin, minifix …), its size,
    face and joint; under it **Diameter**, **Depth** and its two positions from the edges (from the face's left and
    bottom edge, as in the drilling plan); **✓ Apply**, **Remove this hole**, **↺ Back to the rule** when it was
    changed, and **Close**. While you type, the hole is previewed in 3D. The change is a part exception: it stays
    when the cabinet is built again, is listed and marked, and is one **Undo** step; a change that meets another hole
    or runs off the board is refused. The matching hole in the other part of the joint does not change (the card
    says so). When the cabinet changes so that the hole is no longer made, the change waits as "not applied". The
    group then has a line such as "✎ 2 rule holes changed · Back to the rule".
- **Groups fold open and shut**: click a heading. **Machining: grooves, rabbets, holes, edge profiles** and **Board**
  start shut; the heading says how many settings changed. The choice is kept while the panel is open.
- **The part's name**: type it in **Part name** and press **Rename** (or Enter). The cut list, labels, drawings and
  the model tree show it; **Back to the rule** gives the old name back. **☆** saves the name to your own part
  names (e.g. "Centre upright"), offered in the box's list on every part; **☆** on a saved name takes it off.
- **Edge bands**: the **Board** group shows the banded edges; **Edge bands…** opens the edge band window with this
  part chosen (band, colour, thickness, price and the edges are chosen there).

![This part: a door](guide/en/30_this_part_door.png)

- **Several parts at once**: hold **Ctrl** and click several shelves. The title says "3 shelves"; **▲** moves all of
  them one hole, still one **Undo** step. Parts of different kinds (a shelf and a side) share only the common
  settings (material, bands, grain). **Choose a part** also offers **All shelves**.
- **Changed parts are recognisable**: an orange outline in 3D (their colour stays; switch it with **✎ Mark in 3D**),
  ✎ at the end of their name in the tree, a ✎ column in the cut list and the production report, an orange mark and
  a legend on the drawings.
- **← Back to the cabinet** shows the cabinet's steps again; so does a click on the cabinet itself.
- The pages open about twice as fast as before, and so do a change of a part, the project's analysis and the sheet
  plan (with the same results); a second click on the same part opens its page at once.

![Changed shelves on the drawing](guide/en/32_marks_drawing.png)

**Edits made in FreeCAD itself**: move a shelf with FreeCAD's own **Placement** dialog, or give a board another
material in the property view, and the panel shows **Changed in FreeCAD itself** and asks "Keep this as a part
setting?". Press the proposal (for example **Put it on the nearest pin hole**): the edit becomes a part exception and
stays. **Put it back by the rule** puts the part where the rule makes it. For an edit Freeniture cannot keep (a
board's size, a side moved sideways) it says why; the next rebuild restores the rule.

![A shelf moved in FreeCAD](guide/en/31_native_edit.png)

#### A drawer front: its height, depth and inside height

A click on a drawer front of the drawer block (every drawer of it) opens its page:

- On top, **Front height** (**▼ 10** · value · **▲ 10** · **Apply**). The drawer above takes the difference (the top
  drawer: the one below); the total height stays; one **Undo** step ("Change the drawer heights"). A drawer that
  would get too low is refused with the reason.
- **Drawer depth (slide length)** can be chosen for every drawer of the block too (before, only for drawers between
  the shelves): only that drawer's box and runners change; the drilling plan and the hardware list (each runner
  length its own line) follow. Choosing the rule's value takes the exception away.
- **Drawer inside height**: the height of the drawer box's sides (lower for a shallow drawer), for this drawer only;
  at most what its front allows (more is refused with the reason), at least a 60 mm box. Drawers between the shelves
  have it too.
- Under the slide length, **Drawer runners of this cabinet (every drawer runs on them)**: the cabinet's **Drawer
  runner system** can be chosen here too. Every drawer of the cabinet runs on the same runners, so the choice changes
  the cabinet (its holes, slide lengths and hardware list follow), in one **Undo** step.
- The drawer page's choices (its front: **Over the edges** or **Inset**; its bottom: **Nailed**, **In a groove**,
  **In a rabbet**; its handle) are picture tiles too.

#### Machining: grooves, rabbets, holes, edge profiles

The **Machining: grooves, rabbets, holes, edge profiles** group adds work of the part's own.

- The kind is chosen by picture buttons (two rows of three): **Groove**, **Rabbet**, **Hole**, **Chamfer**,
  **Roundover**, **Cove**. Above the form a section picture of the chosen kind is drawn again at every change (the
  board's section near the edge, face B on top and A below, the sizes written under it; a groove far away is
  shortened with "≈"). The values are typed in boxes with − / + buttons.
- **Chamfer** (45°, its size), **Roundover** (its radius) and **Cove** (a hollow quarter circle, its radius) run along
  the **whole** chosen edge on one large face (A or B); there is no start or length. A corner takes one profile (or a
  rabbet); the profiles on both faces of one edge together must leave at least 1 mm of the thickness. A profile that
  would meet a hole (a minifix bolt or a dowel in the edge) is refused with the reason.
- Every change of the form is shown **on the part in 3D, orange and see-through** (what the work takes off the
  board); nothing is added to the document and there is no Undo step. The preview goes when the page is refreshed.
- **The place you click is chosen for you**: a click on a plain spot of the part fills the form with the face clicked
  and the nearest edge; a click on an edge takes that edge and the large face nearest the point. The form says, for
  example, "Where you clicked: Right face (inside), Back edge". A hole also takes its position from the point (its
  distance from the edge and its place along it; clicked on the edge face, the hole goes into the edge, at its height
  from face A); a groove is centred on the point. Changing the kind keeps the place. With the group open the 3D
  preview is drawn there; shut, only the form is set. While an operation is being changed, a click does not upset the
  form.
- In the part's list every operation has a small section picture in front and **✎** (change) and **✕** (take it off)
  at the end. **✎** loads it into the form: the button becomes **Apply the change**, with **Remove** and **Cancel**
  beside it. A click in 3D on the part's own groove, rabbet, hole, chamfer, roundover or cove (its surface or its edge)
  opens **This part** with the group open and that operation ready to change.
- **Copy to other parts**: **⧉** on a line copies that operation; **Copy all** copies them all. The copy waits in the
  group of every part you open (the group opens by itself) on an orange dashed line: "📋 Copied from Left side:
  Chamfer 3 mm — …" with **Paste** and **✕** (drop it). With several parts chosen with Ctrl+click the button says
  **Paste on 3 parts**; one **Undo** step. The same operation is not added twice; one that does not fit or meets a
  hole is refused with the reason. **The meaning is kept**: a front edge stays a front edge and an outside face an
  outside face (a chamfer on the left side's outside face goes to the right side's own outside face, B; on a top the
  outside face is its top face). On a part where that has no meaning (a shelf) the direction is kept, and where that
  has none either (a door has no "front edge") the A/B and L1/L2/S1/S2 codes stay as they are.
- **Edge bands**: a profiled edge gets no edge band (the cut list, band list, labels, CNC band allowances and cost
  follow); the part's other bands stay.
- In the outputs: the cut list has an **Edge profiles** column (e.g. "Chamfer 3 (L1·A); Cove R6 (L2·B)"); the
  drilling plan PDF draws the profile as an orange dashed strip on its face with a table line naming the cutter ("45°
  chamfer cutter, 3 mm"); the technical drawing PDF draws an orange line on the part views (seen from the end, the
  profile's own curve) with a note; the CNC DXF has layers such as `EDGE_CHAMFER_3`, `EDGE_ROUNDOVER_6`,
  `EDGE_COVE_8` (the strip the profile takes on the face); the labour has "N edge profiles, m"; the project JSON has
  `profiles`. G-code mills the profile only when the Cutter Manager has a fitting cutter (see "Cutter Manager"
  below); else G-code and woodWOP MPR leave it out and say in their header to mill it with a profile cutter.

#### The part's own shape

The group **Shape: corners, edges, an outline of its own** draws the part as it stands in the cabinet (an upright and
a door standing, a shelf lying), the rectangle it is cut from dashed and its shape filled; the edges are named S1/S2
(short) and L1/L2 (long).

- Ready shapes: **Rounded corner** (radius), **Chamfered corner** (along the length and the width), **Notched
  corner** (for a skirting or a pipe: length × width), **Arched edge** (ends down, middle full: an arched door),
  **Hollow edge** (middle in: a plinth line). The corner and the edge are chosen in the cabinet's words (Bottom edge ·
  Back edge); the shape shows in the picture before it is put on; a shape that does not fit says why. Every shape has
  a **✕**; **Back to the rectangle** takes them all off. An arched or hollow edge keeps its two corners square.
- **✏ Draw in the Sketcher**: the part's present outline is put on its face as a FreeCAD Sketcher drawing and opened
  (the rectangle it is cut from as a helper line). Draw lines, arcs and curves (B-splines too), close the Sketcher and
  press **Take the drawing**: the largest closed outline becomes the part's shape (one **Undo** step) and the drawing
  is removed. Arcs stay arcs; other curves are followed in 0.05 mm steps.
- A shape that would cut away a hole (minifix, dowel, pin, hinge cup) is refused with the reason. When the cabinet
  gets smaller and the shape no longer fits, it is kept but not made (⚠ in the part exceptions).
- Where it shows: the 3D model (cut out of the rectangle, with true arcs), the cut list (the rectangle stays the cut
  size; the shape is noted, e.g. "notch 100×60 (S1·L2)"), the CNC face programs and DXF (the outline milled,
  the band allowance taken off a banded edge; an inside corner or hollow narrower than the cutter is refused), the
  sheet program ("shaped part: the rectangle is cut, cut it with its own outline program"), the drawing sheets (a part
  seen from its face with its true outline) and the sections.
- Not yet: a curved edge's band is counted as long as the rectangle's edge; the woodWOP program does not cut the
  outline (the rectangle); holes inside the part are not taken from the Sketcher (use **Machining ▸ Hole**).

#### Bending its edges

A side, the top or the bottom has a group **Bend round the cabinet's edge** with **Bend the edges on the cube…** (see
"Bent edges" above).

#### A door designed in Formniture

A click on a door or a drawer front shows a **Formniture** row in its door group: **Design it in Formniture** (or
**Edit in Formniture**) opens Formniture on that front, and **Take the design off** takes the design away. See
"Formniture: the door designer" in chapter 5.

### A shelf or a partition between faces (bound part)

> **Experimental.** Bound parts (with the reference volume and your own templates made of them) are hidden by
> default and not yet meant for production: see "Hidden menus" in chapter 2.

A **bound part** is a board that takes its size from the faces around it: a shelf between the two sides of a
cabinet, shelves spread between its bottom and its top, a partition between two walls from the floor to the ceiling.
The quickest way is to click into the 3D view (see "A board by clicking into a space" below); the form below shows
every setting.

1. Choose **Bound part** under **Board furniture**. A new part starts as a shelf of the first cabinet: on its bottom,
   between its sides, from its front edge to its back.
2. In the form (**Show all settings**), every face is chosen with three lists: the object (**Cabinet 1**, **Room**,
   another bound part), the part (**Left side**, **Wall 2**, **Floor**) and the side (**inner face**, **front
   edge**…).
3. **1. Placing**: **On a face** (the face it stands on and a **Gap**, e.g. 300 mm above the bottom), **Spread evenly**
   (a start and an end face and the number of **Copies**: equal gaps) or **Repeat** (by a **Step** from the face,
   centred between two faces, or at given distances).
4. **2. Direction a** and **3. Direction b**: a first face, then the end as a tile, **To a face** (the board follows
   both) or **Fixed size** (out of the face or into it). The placing and the position are tiles too.
5. Choose the **Panel model** (material, thickness, edge bands, grain). The board is shown under the form, for example
   "764 × 392 × 18 mm · 4 pieces · Melamine chipboard 18 mm"; what cannot be built is shown in red with the reason.
6. Press **＋ Add bound part**. It is one **Undo** step.

![Four shelves spread between a bottom and a top](guide/en/37_bound_part.png)

- Make the cabinet wider (in the panel, or its **Width** in FreeCAD's property view): the shelf follows.
- A face whose part is gone (a shelf left out with **Leave this shelf out**) marks the bound part **◌**: it keeps its
  last size, the reason is shown, and it binds again when the part comes back.
- **Show all settings** shows the gaps of the directions, the edge bands per edge, the grain and the good face. Left
  as the panel model has it, the good face comes from where the board is: the top of a shelf (its underside above
  1.5 m), the front of a board standing across, else its left face; the cam housings go in the other face. The panel
  model's edge band goes on the long edge that does not lie against a wall or a side.
- A thickness the panel model does not have takes the material's panel model of that thickness; a thickness the
  material does not come in is refused with the thicknesses there are.
- A click on a bound board in 3D or in the tree selects it in the list; change it and press **✓ Apply changes**.
- A face turned by an angle (see "The faces of this board" below) shows in the lists as the face itself; its turn is
  kept.

#### Joints of a bound part

**4. Joints** says how every face of the board is fixed to the face it is bound to; the holes go into both boards.

1. **Rule set**: *Workshop standard* (a shelf on shelf pins, a partition with cam locks, a back in a groove; a cleat
   or angle brackets against a wall), *Cam locks everywhere*, *Dowels and glue*, *Confirmat screws*, *No joints*, or
   your own set.
2. **All faces**: one rule for every face where it fits (for example dowels), or **By the rule set**.
3. Every face has a line, named as you say it — **left end (a1)**, **back edge (b2)**, **bottom face (t1)** — with
   what it meets and what it gets under it: **✓** made (for example "✓ Shelf pins · Cabinet 1 ▸ Left side · 10 holes"),
   **·** touches nothing, **○** not used and why (an 8 mm back is too thin for a cam lock), **⚠** refused. Choose a rule
   for one face to make an exception (**As above** takes it away).
4. The drawing shows the board with its edges in the colour of their joint and its own holes; the **Holes** tab shows
   the board's faces while you change them.
5. Press **✓ Apply changes** (one **Undo** step). A joint that would meet a hole that is already there (a hinge plate,
   a pin of the cabinet, a bolt on the other face of a partition) or a rule a face cannot take is refused with the
   reason and nothing changes.

- **Dowels (Ø×length)** and **Minifix** show under **All faces** while a face may take dowels or cam locks (the dowel
  beside a cam lock takes that size too). They are the cabinets' sizes: 8×30 … 10×40; Ø15 · 34 mm, Ø15 · 24 mm (short
  bolt), Ø12 · 24 mm (Minifix 12, for 12 mm boards). The holes, the board thickness check, the hardware list and the
  CNC files follow the size chosen; older parts stay on 8×30 and Minifix 15 / 34 mm.
- Walls, the floor and the ceiling are never drilled: a shelf against a wall gets a **wall cleat**, a partition
  **angle brackets** (in the hardware list). Where two cleats meet in a corner the shorter one stops 20 mm short.
- A back **in a groove**: give its edges a negative gap (for example −7 mm into the sides, the bottom and the top);
  the groove is cut into those boards.
- For the **CNC router**, two interlocking joints, cut through the boards with a **dog-bone** (a hole the size of the
  cutter, 8 mm unless the rule says `cutter=6`) in every inner corner, so a square edge seats fully:
  - **Cross-halving slots**: two boards that cross (for example a shelf **↔ Between two faces** through a partition)
    are slotted half way each, from opposite edges. Give the rule to the edge the slots open from (for example
    **front edge (b1)** of the shelf); the board it crosses is slotted from its other edge. The slot is the other
    board's thickness and 0.5 mm wider (`play=0.2` for a tighter fit). If both boards have the rule on the same edge,
    it is refused.
  - **Tabs through slots**: give the edge a gap of minus the other board's thickness (for example −18 mm: the board
    reaches through it). Tabs of 60 mm (`tab=80`) stay on the edge, 50 mm from the ends and at most 300 mm apart; the
    edge between them is cut back to the other board's face, and the other board gets a through slot per tab.
  - A slot never meets a hole: a joint that would is refused with the reason. The cut list keeps the rectangle as the
    saw size and notes the slots; the label says "2 slots (CNC)"; the board sheet draws them in red; the CNC programs
    mill them through with no wider a cutter than the dog-bones (DXF layer `POCKET_W…`, the dog-bones as through
    holes).
- The workshop's own rule sets: the command `joint_set_save` or a rule file (`joint_set_import`/`joint_set_export`).

#### Under a sloped ceiling: trapezoids and triangles

An attic wardrobe stands under a ceiling that slopes; a partition there is a **trapezoid**, a filler can be a
**triangle**.

1. Give the room its slope: **Kitchen** ▸ **Room and walls** ▸ **Sloped ceiling (attic)**, then the wall it starts
   on, the **knee-wall** height and the angle (for example wall 1, 1000 mm, 45°). Press **Create the room** (or
   **✓ Apply room changes**): the walls are cut by the slope and the slope shows as a light plate.
2. In the bound part, choose the slope like any face: **Room** ▸ **Sloped ceiling 1**. For a partition square to the
   knee wall: **Placing** on a side wall's inner face with its gap; **Direction a** from the knee wall, a **Fixed
   size** (the depth); **Direction b** from the **Floor** to the **Sloped ceiling 1**.
3. The board is shown as "trapezoid 1600/1000 × 600 × 18 mm" (the high and the low edge, then the width) with a small
   drawing of its outline under **Shape of the board**.
4. Every end against a face at an angle has a choice: **Cut along the face** (it touches the slope), **Square at the
   nearest point** (a rectangle that stays under the slope; simpler on the saw) or, where it meets another bound part,
   **Bisector (mitre, both boards)**.
5. Shelves under the slope: spread them between the floor and the ceiling and give **Direction b** a **Fixed size**
   from the slope: their back edges are cut at the slope's angle (a bevel); the cut list keeps the depth you gave.
6. A triangle: a direction may run **Up to where the other faces meet**, or a fixed size past the point where the slope
   meets the other face.

- Change the slope's angle in the room: the boards under it follow in the same **Undo** step.
- The cut list gives the rectangle the board is cut from with "cut: trapezoid"; the sheet plan draws the outline in
  it; the CNC files cut the true outline; the labels draw it; edge bands are measured along the true edges; the notes
  give every angled edge's length and angle.
- Shelf pins or cam locks on an angled edge are not used (the page says why); a wall cleat follows the slope.

### Your own template

> **Experimental**, with the bound parts: its lesson is hidden until the experimental features are shown.

A cabinet you designed with bound parts — say a wardrobe with a partition in the middle and three shelves spread
beside it — can be kept as **your own template** and made again at another width and height: the partition stays in
the middle, the shelves spread evenly again, the joints are drilled again.

1. Select the cabinet (in the list or by clicking it), then **Save as template…** — under **Template ▾** on the bound
   part page, in the **Freeniture ▸ Cabinet** menu, or as **Own templates ▸ Save the design as a
   template…** at the end of the **Template** menu.
2. **What to keep**: the cabinet and its bound parts, a bound part and the parts it stands on, or the whole project.
   Give a **Name**, a **Category** (or a word of your own) and a sentence for the list.
3. **Values asked when it is made again**: width, height and depth are always asked; set the smallest and largest you
   allow. Tick the copies, steps or gaps of the bound parts you want to ask too, and give them your own name (for
   example *Number of shelves*, 1–8).
4. Read the line under the table: **✓ It rebuilds identically** — Freeniture has made the template again at its own
   sizes and compared every board and every joint with your design. Press **Save template**.

![Save as template](guide/en/45_own_template_save.png)

5. To make it again, open the **Template** menu: your templates are in the **Own templates** submenu, with a picture
   of their boards. Give the values, choose where it goes (the next free place, a wall of the room, or a position) and
   press **＋ Create**. The result is shown while you type; a value that does not fit is refused with the reason.
   Everything is made in **one Undo step**.

![Making an own template again](guide/en/46_own_template_make.png)

- **Own templates…** (**Freeniture ▸ Cabinet** menu, or **Own templates ▸ Manage own templates…** in the Template
  menu): rename, duplicate, delete, and **Export…** a file for another workshop or **Import…** one. An import never replaces one of your templates without
  asking.

![Own templates](guide/en/47_own_templates.png)

- A design that stands against the walls of the room (a partition in a niche between two walls, the floor and the
  ceiling) cannot take the walls with it: tick **Turn the faces outside into a box of faces** and the walls, the floor
  and the ceiling become the faces of a box of the niche's size; the template is then made in a box of the size you
  give.
- **Reference volume (dummy block):** the **Reference volume** submenu of **Template ▾** on the bound part page works
  with a volume the furniture is derived from. **Create reference volume…** asks its size, place, turn about the
  vertical and use: **Outer boundary: the furniture fills it** (boards inside) or **Inner space: kept free, boards round
  it**. **Use the selected object as reference volume** takes a box you drew in FreeCAD (Part ▸ Cube); other shapes are
  refused with the reason. **Add a bound part to it** starts the click flow: click one of its faces (left, right, top,
  bottom, back, front). Made wider with **Edit reference volume…**, the sides, top and bottom, shelves, their joints
  and holes follow. **Show / hide reference volume** hides it (it stays a reference, chosen in the tree), **Show its
  bound parts** selects everything that follows it, **Inspect reference relations…** lists the faces each part is
  bound to. It is never cut, listed, costed or sent to the CNC; it is kept with your own templates and made again at
  other sizes.

![A niche kept as a box of faces](guide/en/48_own_template_box.png)

### A board by clicking into a space

With **Bound part** chosen, the 3D view finds the faces for you.

1. **Point first.** While the bound part page is open, the face under the mouse in 3D gets a coloured frame and its
   name, and the board a click would make shows see-through. The line on top of the box says it in words ("Click:
   Shelf here — 764 × 552 × 18 mm · Melamine chipboard 18 mm"). Nothing is made yet, and there is no Undo step. Where no board
   can go, the face turns red and the line says why (⚠).
2. Click into the space where the board goes: on the back of an open cabinet, on a side or a shelf you see there, on
   the back of a wall niche — or on a door (Freeniture looks behind it). The 3D view shows the faces that close the
   space in colour with their names and the board-to-be, see-through. The list of those faces (**Below**, **Above**,
   **Left**, **Right**, **In front**, **Behind**, each with its name and distance) shows only with **Show all
   settings**; the face card below says the same.
3. Choose the board with its tile: **Shelf** (lying), **Partition** (standing across) or **Divider** (standing along
   the front); **⇅** flips through them. The back type, the placing, the position against a face and the drawer front
   are tiles too.
4. **Spread** shares the space between **Copies** with equal gaps (one shelf sits in the middle). **On the face** puts
   the board on the face you clicked (when it is parallel to the board): **Beyond**, **Centred** or **Before** it,
   with a **Gap**. Set the **Thickness** if you like.
5. Press the big **＋ Shelf here** (or **＋ Partition here**, **＋ Divider here**): one **Undo** step. From now on the
   board follows its faces.

![The faces of a clicked space](guide/en/38_bound_click.png)

**The top of the box** has one bold line that says what to do now, and three small buttons side by side: **⌖ Put on
a face**, **↔ Between two faces** and, while a part is open, **⇥ Bind a face**.

**What a click does:**

- **A face of the reference volume** places the board on that face, whatever board kind is chosen: the bottom face
  makes a **Bottom**, the top face a **Top**, the left and right faces a **Left side** / **Right side**, the back face
  a **Back**, the front face a **Front panel**. The line says, for example, "Click: Bottom here — 800 × 560 × 18 mm".
  In whatever order they are made, the later boards stand on the faces of the earlier ones (the sides on the bottom
  and under the top; the bottom and the top between the sides).
- **A board's large face** proposes a new board in the space in front of it (a side's inner face: a shelf in the
  middle); it no longer opens that board. A click on its **edge**, or choosing it in the list or the tree, opens it.
  A click on a face of the open part starts binding that face (as before).
- **A click on a board's face never puts a second board on it**: on the bottom's top face the shelf goes to the
  middle of the space (before, a second board stuck right on the bottom). For a board right on a face, choose **⌖ Put
  on a face**. Walls, the floor and the reference volume's faces (which are no boards) still put the board on the
  face.
- **Horizontal boards that close the carcass are no shelves**: without a side reaching above and below them (the
  bottom, the top) they take the rule set's partition joint (minifix in the Workshop standard), never shelf pins; the
  drilling plan and the hardware list follow. Shelves in the middle keep their pins.
- **Boards do not run into each other**: a board proposed by a click stops at the faces of the boards it would enter
  (it is fitted by itself). A change in the panel (the form, the face card, buttons such as the alignment) that would
  put a board inside another is refused with the reason ("Shelf would go into the Left side: press ⇲ Fit…") and the
  part stays as it was. **⇲ Fit** (shown while a board is inside another) binds every end that went in to that
  board's face (one **Undo** step); when it is inside across its thickness, the reason is given. A back in a groove
  and tabs in slots go in on purpose and do not count (before, they gave a needless warning). Walls only warn.
- **↔ Between two faces** may still pass through the boards between them (for cross-halving), but only when the
  board is first made.
- **In the list** new parts of the same name are numbered (Shelf, Shelf 2, Shelf 3); a part standing inside another
  board has **⧉** in front of it; the list grows up to six lines.
- After opening a back, a click for a new board takes the panel model of the last board made (or the workshop's),
  not the back's 8 mm MDF.
- The assistant's commands do not refuse a board inside another: they warn; the bound part's information has
  `overlaps`.

**Pointing while binding.** Click a face of the open board in 3D (for example the shelf's underside), then the face
it should be bound to: no button needs pressing first. While a face waits to be bound, moving the mouse over another
face shows the board as it would be once bound ("against" / "flush"); a face it cannot bind to turns red with the
reason. **Esc** cancels.

#### The faces of this board

The face card lists the six faces of the proposed or open board in workshop words: bottom face, top face, left end,
right end, front edge, back edge.

- Each line has a dot in the colour of its marker in 3D (orange placing, blue a, green b), what it is bound to
  (→ Left side ▸ inner face · against; "free: 300 mm from the other end"; "the board's thickness"; when spread, "3
  pieces: Bottom ▸ top face ↔ Top ▸ bottom face"), under it its joint (✓ Shelf pins · …), and on the right its number
  (the gap, the free end's size or the thickness; **Enter** applies it), **⌖** (bind this face to another face) and,
  on a direction bound at both ends, **✕** (free this end: the board keeps its size, measured from the other end).
  Freeing an end may swap the face names of that direction; the card always shows the face's own name.
- **Choose a line** and **Angle** and **Joint** show under it. The face it is bound to is turned about one of its
  edges (the other edge rises): for example the bottom's top face turned 15° about its front edge gives a shoe shelf
  rising to the back; a side's inner face turned 20° about its back edge an angled divider. The board follows the
  turned face (also when the cabinet gets wider). A board placed at an angle stands in its own tilted frame and is
  not part of the cabinet (it opens on the bound part page). **Joint**: the face's own rule or **As the rule set**
  (the same list as in step 4).
- On an open part every change on the card is one **Undo** step; on a proposed board (not added yet) only the
  proposal changes. A change that cannot be made is refused with "Not changed: …".
- **An end can be bound to an angled face**: an end (edge) of the board binds to a face tilted by up to 75° and is
  cut along it (as under a sloped ceiling; the corner is chosen under **Shape of the board**). Large faces still bind
  to a parallel face; turn them with the angle. A steeper face is refused ("The reference face stands at more than
  75° to this end of the board…").
- For the assistant: a face may carry `turn: {"edge": "-y", "angle": 15}`; in FreeCAD's properties the line reads
  `start=Cabinet001/bottom/+z/-y@15`.

#### More about bound boards

- An open front is closed by the front edges of the sides; a niche by the wall's face.
- **⌖** next to a face in the form (open the steps with **Show all settings**, a click on their title or
  **Alt+1…5**) takes the next face you click in 3D; **Esc** or **Cancel (Esc)** stops waiting.
- **A board added to a cabinet is a part of that cabinet.** Once a shelf or a partition bound to a cabinet's faces
  is added, the panel goes back to the cabinet and shows the board's own page: its name, ID, size, material and
  joints, **Rename** and **Delete this part**. Choosing it later opens the cabinet and this page too (not the bound
  part page). The board is on the cabinet's cut list, labels, the front, inside, section and 3D views of its drawing,
  its part sheets and CNC files. To add another board, choose **Bound part** at the top again.
- To change its place, copies or joints press **Edit its place and joints…** on its page: the bound part page opens
  it with all its copies selected and its faces marked. Its buttons (the board, **Spread** / **On the face**,
  **Copies**, the alignment) change it at once: one **Undo** step each. Gap and thickness are applied with **Enter**.
  Boards bound to no cabinet (a niche in a wall) open on the bound part page.
- **↔ Between two faces**: click a face (a side, a bottom, an upright), then the face opposite it: a board running
  from one to the other, sized by them whatever stands between, is previewed; **＋ Shelf here** adds it (one
  **Undo** step). Faces that do not look at each other are refused with the reason.
- **⇥ Bind a face** binds a face of the open bound board to another face: press it (or just click the board's face),
  click the board's face in 3D (a shelf's underside, a partition's front edge), then the reference face: one **Undo**
  step. Against it (a shelf on the shelf below) or flush with it (a front edge with the cabinet's front); an edge
  stretches or shrinks to it; a large face becomes the face the board lies on, the board staying on its side. A face
  that leaves the board no room is refused with the reason and the part stays as it was. **Esc** cancels.
- The lesson **Bound part: a shelf in a niche** (**Lessons** on the Help toolbar, with the experimental features
  shown) shows it step by step.

#### A cabinet of bound parts: sides, bottom, top, back

1. In a reference volume (or between walls) make the two sides, the bottom and the top as bound parts: click the
   volume's faces (see "What a click does" above).
2. **The back**: move the mouse onto the face at the back (the volume's back face, a wall). An opening framed by
   boards on all four sides is found; the line says "Click: ＋ Back (Nailed on) — 800 × 720 × 8 mm · MDF 8 mm" and
   the back shows see-through. One click makes it (one **Undo** step): its four edges are bound to the sides, the
   bottom and the top; MDF 8 mm (as on the cabinets).
3. On the back's page, instead of Shelf / Partition / Divider: **Nailed on**, **In a groove** or **In a rabbet**,
   with the cabinets' back sizes. Nailed on covers the rear edges of the sides, the bottom and the top (800 × 720); in
   a groove it reaches 7 mm into the four boards, its back face 18 mm in from their rear edges, and an 8 mm groove is
   cut into them; in a rabbet it is flush with the rear edges and a rabbet is cut along the four boards. Every change
   is one **Undo** step; the type chosen last is used for the next back too.

- When a side moves or the volume gets wider, the back follows (in the same **Undo** step).
- The screws or nails of a nailed-on back are not yet written into the hardware list (its joint shows "—").
- Only an opening in front of a face that is no board offers a back; a click on a board (an existing back, or a
  cabinet's back) proposes a shelf as before.
- With shelves or partitions inside the carcass the back still covers the whole carcass (the shelves between are
  skipped).

### Free furniture in older projects

Free furniture (boards placed freely) was removed: tables, benches and beds are made as cabinets now (see "Tables,
desks, benches and beds" above). A free furniture in an older document still opens: its volume becomes an ordinary
hidden reference volume and its boards ordinary bound parts (their sizes, joints and holes stay); the hinge, runner
and handle lines of its doors and drawers go.

---

## 4. A kitchen

1. Choose **Kitchen** under **Furniture type**.
2. In **1. Ready kitchens** press a kitchen, e.g. **L-shaped kitchen 3.0 × 2.3 m**. Room, cabinets and appliances
   are made in one step. **Kitchen with an island 4.2 × 3.8 m** has an island.

   ![Ready kitchens](guide/en/15_kitchen_templates.png)

   ![The kitchen in FreeCAD (picture taken in FreeCAD)](kitchen_3d.png)

3. **2. Room and walls**: pick the **Shape** with its tile (**One wall**, **L-shaped**, **U-shaped**, **Galley**,
   **Four walls**), type the wall lengths you measured, press **✓ Apply room changes**.
   Wall 1 is the wall on your left as you stand in the room; the others follow clockwise. When a wall is longer or
   shorter than planned, the corner cabinet stays in its corner and the run joined to it moves along; the difference
   opens at the other end of the run, against the wall, where the checks offer a filler.

   ![Room and walls](guide/en/16_kitchen_room.png)

4. **3. Windows, doors, columns**: press **＋ Window**, select it in the list, choose its wall, type
   **From the start of the wall** (from the end on your left as you face the wall), its sizes and
   **Sill height**, press **✓ Apply**. A door has the tiles **Left** / **Right** (its hinge) and **In** / **Out** (how
   it opens). Mark sockets, water, waste and gas too: Freeniture then checks every
   appliance against them (water and waste near the dishwasher, a socket near the oven…).

   ![A window](guide/en/17_kitchen_window.png)

5. **4. Smart kitchen**: fills a wall with cabinets and appliances for you (see "The smart kitchen" below).
6. **5. Appliances**: press an appliance's picture, then pick the **Model** from the list with its sizes. **Where**
   (tiles **Base cabinet**, **Tall cabinet**, **Wall cabinet**, **Slot**, **Worktop**) and **Put it**: in a new cabinet
   at the next free place, or in a cabinet of the kitchen it fits into (the selected one first): a built-in oven into
   a tall cabinet, a sink or a hob into the worktop of a base cabinet. Leave **Wall** on **Automatic** and press
   **＋ Add appliance**. A hood goes over the hob by itself. When the wall is full, the step says why and offers
   buttons such as **On wall 2** or a narrower model ("Chooses this instead; then press Add.").

   ![Appliances](guide/en/18_kitchen_appliances.png)

7. **6. Island or peninsula**: choose **Island** (free, facing a run) or **Peninsula** (turning off the end of a
   run), the wall, the **Length**, the **Walkway to the run** (1000 mm or more where you work) and whether the
   **Back side** has seats (**Stools**: the worktop reaches 300 mm beyond the back; **None**). The boxes stop at what
   fits the room; press **＋ Add island**. Its back and ends get decor panels.

   ![Island or peninsula](guide/en/27_kitchen_island.png)

   ![A plan with an island](guide/en/28_island_plan.png)

8. **7. Handles, hinges and accessories**: for **The selected cabinet** or **Every cabinet** at once: the
   **Handles** (tiles and the handle gallery), the **Hinge system**, the **Drawer runners** (runner type tiles and
   the **Drawer runner system**). Each choice says what it changes. **Accessories** shows what the selected cabinet can
   take: the **Corner fitting** (a 3/4 carousel in an L corner, a pull-out corner system in a blind corner),
   **Pull-out baskets** (in the lowest space or in every space) and, on a wall cabinet, **The door opens** (a lift-up
   flap with gas struts). Only what you changed is applied, in one **Undo** step. Cutlery trays, waste-bin pull-outs,
   plate racks and bottle pull-outs are not drawn yet.
9. **8. Worktop**: the **Worktop material**, its **Thickness** and how far it reaches **Past the fronts**, for every
   base cabinet at once. The worktop's holes (**Sink**, **Hob**) are listed under it.
10. **9. Checks and fitting**: lines marked 🔧 can be fixed by Freeniture: **Fix this** or
   **Fit every run to its wall**. ⓘ is information, ⚠ needs you.

   ![Checks](guide/en/19_kitchen_checks.png)

11. The **Room** tab of **Drawings and lists** shows the plan and every wall; save **Room drawing PDF**,
   **Installation drawing PDF** (below) and **Appliance list CSV** there, or make a **TechDraw page** of the room in
   FreeCAD.

   ![Room tab](guide/en/21_room_tab.png)

   ![Room drawing PDF, first page](guide/en/22_room_pdf.png)

> Tip: appliance sizes differ per brand. Check the installation sheet and change sizes in the **Appliance catalogue**
> (for a hood also its duct and its height above the hob).

> The cabinets of a kitchen stand side by side with their backs in line: a wall cabinet's back is on the base
> cabinets' back line whatever their depths (see "Position: several cabinets side by side" in chapter 3).

### The smart kitchen

![The smart kitchen step](guide/en/53_smart_kitchen.png)

In **4. Smart kitchen** choose the **Wall** and **How** (tiles): **Smart** (fill it smartly) or **Modules** (module by
module).

**Fill it smartly.** Tick what you want — **Fridge (a tall unit at an end)**, **Oven and hob, with a hood**, **Sink
and dishwasher**, **Wall cabinets** — and Freeniture places it on the free part of the wall as a kitchen is planned:

- the sink in the middle of the window, the dishwasher beside the sink;
- at least 600 mm of worktop between the sink and the hob; the hob at least 300 mm from a wall or a tall unit, with
  drawers beside it and a hood above;
- the rest in standard widths of 300–900 mm; no wall cabinet in front of a window.

Doors, columns and cabinets already there are skipped; an appliance the kitchen already has is not added again. The
line under the boxes lists the modules from left to right and the work triangle. **↻ Another suggestion** gives
another good arrangement (the fridge at the other end, sink and hob swapped, other widths, another mix of doors and
drawers). **＋ Fill the wall** makes it in one **Undo** step.

**Module by module.** The buttons **＋ Drawer cabinet**, **＋ Door cabinet**, **＋ Sink cabinet**, **＋ Dishwasher**,
**＋ Oven and hob**, **＋ Fridge cabinet**, **＋ Pantry cabinet**, **＋ Wall cabinet** and **＋ Hood**, with **Width**
(**Usual width** or 300–900 mm) and **A wall cabinet above it (a hood above the hob)**. Every click adds the module at
the first free place on the wall.

- **The work triangle** fridge – sink – hob: every side 1.2–2.7 m, together 4.0–7.9 m. In a single-run kitchen the
  sink should be between the fridge and the hob and at least 600 mm from each.
- In an L kitchen the second wall starts after the first wall's cabinet in the corner. A corner cabinet is not put in
  by itself: use a ready L kitchen or the cabinet form.

### Installation drawing

**Installation drawing PDF** (the **Room** tab, beside **Room drawing PDF**) is for the fitter on site, A4
landscape. A project without a room says in one sentence that it needs one.

- **Page 1, the fitter's sheet**: the order of work, the checks before fitting, the heights from the finished floor,
  what the job needs (legs, worktop joints and their bolts, wall-cabinet hangers, the hanging rail, plugs and screws),
  the cabinets in fitting order with their production IDs, and the warnings.
- **Page 2**: the plan with the fitting numbers. Then a page for every wall with cabinets and every island or
  peninsula.
- **The numbers are the fitting order**: first the tall units, then the base cabinets, then the wall cabinets; each
  from the corner where two walls meet outwards. Appliance gaps are measured but not numbered.
- **Wall pages**: running dimensions from the corner (0) and the sizes of the pieces (cabinets, fillers and end
  panels, gaps) adding up to the wall's length (✓; a warning when they do not). On the right the heights from the
  floor: plinth or legs, worktop top, underside and top of the wall cabinets, hanging rail. The hanging rail and its
  plug points are drawn as a red dashed line. Every service point (socket, water, waste, gas) shows its height (↑)
  and its distance from the corner (↔); a point behind a cabinet side or a worktop edge, or within 100 mm of a rail
  plug, gets a red ring and a line in the warnings.
- The hanging rail is not part of Freeniture's own hardware, so it is drawn by a standard assumption: its top edge
  30 mm below the top of the wall cabinets, plugs 50 mm in from the ends and at most 400 mm apart. Compare it with
  your hanger's catalogue page.

---

## 5. Sending it to the workshop

Everything is in **Drawings and lists**. Freeniture asks where to save each file and never overwrites a file
without asking.

- **Cut list CSV**: in **Cut list** pick the **Scope**, optionally **Group identical parts** and a **CSV format**,
  then press **Cut list CSV** on the same row. **Sheet plan** shows the nesting; set **Saw kerf** and **Edge trim**.
  Every banded part's row gives its **edge band code** (its own band, else the default band of its thickness;
  `EdgeBand` in the optimiser file); a board cut to a shape also gives its **corners** (`length/width` pairs round
  it) and the **true length of every edge**, a banded one marked `*`. Labels show the band code too. A material is
  a type and a colour ("Melamine chipboard" + "Oak" = "Melamine chipboard Oak"): the cut list, the sheet plan and the price count each
  one as a board of its own.
  - The cut size is in two cells, **Cut length** and **Cut width** (in the tab's table and in the report's cut list);
    copied into Excel, each size has its own cell.
  - **My columns (Excel)** among the CSV formats writes only the columns you choose, in your order, with the decimal
    mark and list separator of the interface language (as the Excel format). **Columns…** (beside the CSV format)
    opens the window: the ticked columns on top in the file's order, the others below. A ticked column goes to the end
    of the file, an unticked one leaves it; drag them or use **▲ ▼** to order them; "In the file: …" shows the order;
    **Default** goes back to the workshop list (Part ID, Part, Cabinet, Qty, Cut length, Cut width, Thickness,
    Material, Grain, Edge bands). **OK** makes the format **My columns (Excel)**. The columns to choose from: Part ID,
    Part, Cabinet, Qty, Cut length, Cut width, Finished length, Finished width, Thickness, Material, Grain, May be
    rotated, Edge bands, Band L1, Band L2, Band W1, Band W2 (each edge's band thickness, empty = no band), Band
    thickness, Edge band code, Edge band (m), Area (m²), Holes, Shape corners, Edge lengths, Edge profiles. The choice
    is a general setting: it holds for every project and stays when the program is closed (`cutlist_columns` in
    `preferences.json` of your data folder).
  - **Sheet plan** has **Plan for**: **Least waste** (the default) or **Big offcuts**. The program tries the saw plan
    several ways (the order of the parts, where each goes, how the rest is split, the first or the fullest sheet) and
    keeps the best for that aim. Both use the fewest sheets first; the choice is kept with the catalogue. Every board
    has a summary: the number of sheets, the waste in m² (%), the usable offcuts in m² and how many pieces, and the
    largest offcut's size. An offcut worth keeping is at least 300 × 100 mm (the stock's limit); the sheet pictures
    draw them with a green dashed line. The production report's "Sheet plan" has the same summary and green offcuts.
    The router (CNC) plan keeps its own choice.

  ![Cut list](guide/en/08_cut_list.png)

  ![Sheet plan](guide/en/09_sheet_plan.png)

- **Labels**: in **Production ▸ Labels** pick **Which parts** and **Label size** (and **Start at label** on a
  used sheet), then **Labels PDF**. Each part has an ID such as **M1-D1-01**, printed everywhere.
  **Edge-banding list CSV** is in the same tab. **Label fields…** chooses what a label shows; with **Place the
  fields freely** you drag every text, the barcode and the QR code on the label (drag the lower-right corner to
  size it; boxes snap to a 1 mm grid) or type their position in mm. Freeniture warns when a code gets too small to
  scan.

  ![Production tab](guide/en/11_production_labels.png)

  ![Label sheet](guide/en/14_labels_pdf.png)

- **CNC programs…**: one plain screen for the router's files. It opens from the top of **Drawings and lists** (on
  every tab, beside **Send to production…**), from the **Holes** tab (check the holes part by part there first), from
  **Sheet programs and sheet pages…** on the **Sheet plan** tab (with the sheet programs ticked) and from **Freeniture ▸
  Outputs**. Four steps, top to bottom:
  1. **What will be made**: **Sheet programs** (one program per sheet that drills and cuts the parts out, with the
     sheet pages PDF for the operator), **DXF drawing per sheet** (one drawing per sheet, every part in its place),
     **Drilling programs per part** (one program per large face, .nc) and **DXF
     drawings per part** (for your own CAM program). The rarer formats are under **More options ▸**: **Second sides**,
     **Edge programs** (vertical clamp), **Horizontal drilling**, **SVG pictures of every face** and **woodWOP MPR
     (Homag)** (experimental: try it on the machine before production), with the **Cutter Manager…**.
  2. **For**: the whole project or the selected cabinet.
  3. **Machine**: the machine in one line (profile, controller, units, origin corner); **Change…** opens the machine
     profile.
  4. **Where**: the folder (**Choose…**); a new folder `CNC_project_date` is made in it.

  **Make the CNC programs** writes them; a window then lists the files by kind (NC programs, DXF drawings, SVG
  pictures, woodWOP programs, `holes.csv`, `README.txt` on clamping and running them) with **Open folder**. The
  **Holes** tab keeps its **CNC files** ticks and **Machine profile…**; **Drilling plan PDF** is for drilling by hand.
  The **Sheet plan** tab also has **Sheet plan PDF** and **DXF per sheet…**: one true-size DXF per sheet for your own
  CAM program, with the sheet's border (layer `SHEET`), the closed outline of every part at its saw size (`OUTLINE`: run
  the cutter outside it), its holes, grooves and cut-outs, and the part IDs (`LABEL`). The parts lie as in the sheet
  programs, far enough apart for the cutter of the machine profile, so the sheets can differ from the saw plan on the
  screen. With **Cut from the stock** the offcuts and sheets of the stock are used first, and the file name ends with the
  piece's stock code. Work on the other face and in the edges is listed in `README.txt`. The layer of an own connector's hole is named by the machine
  profile from its diameter and depth. Edge profiles, shaped parts and Formniture designs are in the CNC files too
  (see "Changing one part" in chapter 3, "Formniture: the door designer" and "Cutter Manager" below).

  ![Holes and CNC options](guide/en/10_holes_cnc.png)

  **⚠ Dry-run every G-code program on your machine first (in the air). Check tools, clamps and the origin
  before cutting a board.**

- **Technical drawing PDF**: in **Drawing** choose **Cabinet in the form** or **All cabinets of the project** and
  press **Save drawing as PDF**: A4 landscape at a true scale with front, inside and side views, a 3D view and a title
  block. Overlay drawer fronts between the shelves are drawn in the side section too, and its depth dimension
  includes them (e.g. 560 + 18 = 578). Then every part on its own sheet: front, side and top views with dimensions
  (the front view is always the large face, the side and top views its edges) with the holes and grooves in red
  (solid on the face seen, dashed behind it or in an edge), its 3D view, and the barcode and QR code of its ID (as on
  its label); untick **PDF: a sheet for every part** to leave them out. Bound parts placed in a cabinet follow its
  parts; bound boards in no cabinet get their sheets at the end: a board cut to a shape (a partition under
  a sloped ceiling) is drawn as it is cut, every edge with its true length, the banded edges thick. The front, side
  and top views draw a bent board with its arc (in section or the area it takes, by the view) and a shaped board with
  its own outline; the side section cuts the bend and the boards cut to fit it. The side section of the **Drawing**
  tab is hatched by material too. For sheets of your own, with sections and details, see "Drawing sheets" below.

  ![Technical drawing PDF](guide/en/13_drawing_pdf.png)

- **Send to production…** (Outputs toolbar, **Freeniture ▸ Outputs** and the top of **Drawings and lists**): every
  file the workshop needs, in one new folder. Tick what goes in (16 outputs; the ticks are remembered; **Tick all** /
  **Tick none**): **Drawing PDF**, **Assembly guide PDF**, **Exploded view PDF**, **Production report PDF**, **Cut list
  CSV**, **Sheet plan PDF**, **Edge-banding list CSV**, **Labels PDF**, **Drilling plan PDF**, **Hole list CSV**, **CNC
  programs** (in the formats ticked on the Holes tab), **Sheet programs and sheet pages**, **Installation drawing
  PDF**, **Quote PDF**, **3D model (STEP)** and **Project data (JSON)**. Choose **The whole project** (the default) or
  **The selected cabinet**, and the **Folder**. The files are numbered in the order of the work, the programs go into a
  `CNC/` folder, and an output that cannot be made says why (for example "needs a room (Room tab)"). A window then
  lists the files with **Open folder**.
- **Production report PDF** (**Production** tab ▸ **Project files**, beside STEP and JSON): cabinets, cut list,
  banding, holes, hardware, sheet plan and material cost in one file.
- **Cost**: every line of the cost table starts with an **Include** tick. A line ticked off is left out of the total,
  the quote (the materials share), the production report ("not included") and the project JSON (`included: false`);
  the choice is kept by the project code. The **Packaging** line prices the boxes: the whole project is packed with
  the settings of the **Packing** tab, and the m² of all the box blanks is multiplied by the flute's price per m²
  (set under **Details** on the Packing tab, or by double-clicking the unit price in the cost table; kept with **Save
  prices**).
- **Quote**: see "The customer's quote" below.
- **Time sheet**: when your workshop's times differ from Freeniture's estimate, save the **Time sheet CSV** (in
  **Cost**), write the real minutes into **measured_min** and read it back with **Measured times…**; with **per
  cabinet** every cabinet is its own row, and after a few jobs Freeniture also suggests factors per cabinet type
  (drawer unit, corner, wall cabinet…) and per material. Only the factors you tick are used.

### Drawing sheets

The **Drawing sheets** tab (beside **Drawing**) holds the project's drawing sheets.

- **＋ Sheet** makes a sheet: paper A4, A3, A2, A1 or A0, **Landscape** or **Portrait**. Every sheet has a frame and a
  title block (Scale, Sheet name, Product name, Product code, Drawn by, Checked by, Description, the date, the company
  and its logo). The title block's texts are typed in the fields on the right; left empty, the product name and code
  are the project's; the logo and the company come from **⚙ ▸ Company and quotes**.
- Choose a **Cabinet** and press **3 views**: the front, top and left side views at once, laid out by the European
  method (first-angle projection): the top view under the front view, the left side view to its right, in line (the
  top view's width and the side view's height on the front view's lines) and at one scale. They go into the sheet's
  top left corner, with room left for the measures.
- One view at a time is in the **View** menu of the toolbar: **Front view**, **Side view**, **Top view** or **Left
  side view**. It goes on an empty place of the sheet at the standard scale that fits; **drag** it where it should
  stand. The **Side view** is the cabinet seen from the right; the **Left side view** sees it from the left (its front
  on the right of the picture), and sections and details can be taken from it too. **Scale** changes the chosen view's
  scale (5:1 … 1:50).
- **Ctrl+click** chooses more views (Ctrl+click again takes one out); dragging one of them moves them all, and the
  arrow keys and **Remove** / **Delete** work on all of them. The **arrow keys** move the chosen views by 1 mm (with
  **Shift** 10 mm); presses one after another are one **Undo** step.
- **Measure**: drag from one point of a view (a section and a detail too) to another; the ends snap to the corners
  (the legs' corners too, so the height with the legs can be measured). Sideways it measures a width, up or down a
  height, with **Shift** along the two points. The measure is drawn as ISO 129 asks: thin extension lines, filled
  arrows and the value over the line (a vertical one read from the right). The tool stays on for the next measure;
  **Esc** puts it down. Drag a measure's line to move it; choose it and press **Delete** to remove it. Measures belong
  to their view: they move and change scale with it and go when it is removed.
- **Overall measures**: the width and the height of the chosen views (of every front, side, top and left side view
  when none is chosen) in one click; a measure already there is not put on twice.
- **Section**: press it and drag across a front, side, top or left side view: up or down for a vertical section line,
  sideways for a horizontal one. The section (A–A) goes beside the view. **Drag** the section line along the view and
  the section changes at once. **Turn round** looks at the section from the other side.
- **Detail**: press it, press at the centre of the detail on a view or a section, and drag the **circle** outwards.
  The detail (B) goes beside it at its own scale (about 70 mm across); drag the circle to move it. A circle that takes
  in nothing is refused ("The circle takes in nothing of the drawing…"). A detail taken from a section has chains of
  measures.
- The wheel zooms, the middle button (or Space + left button) pans, **Fit** puts the whole sheet in the window.
  **Remove** (Delete) takes the chosen views off with the sections and details taken from them. **Undo** (**Ctrl+Z**)
  takes back the last change of the sheets and **Redo** (**Ctrl+Y** or Ctrl+Shift+Z) puts it back, while this tab is
  in front and the keyboard is in it; FreeCAD's undo of the cabinets does not work then (go back to the 3D view and
  press Ctrl+Z, or use **Edit ▸ Undo**, to undo a cabinet change). Inside a text box (sheet name, drawn by …) Ctrl+Z
  undoes that box's text. With nothing to undo or redo, a note says so. Every change is saved into the project file at
  once.
- **Save PDF**: every sheet a page of its own paper size, at true scale. For the assistant: `drawing_sheets`,
  `export_sheets_pdf`.

**A view's settings.** Double-click a view, a section or a detail (or a section line, a detail circle) to open its
settings: the **Scale** (from the list or typed: 1:3, 3:1), its place on the paper (from the left, from the top, in
mm), **Show its title**; on sections and details the **Letter** and **Draw the screws, dowels and connectors in the
holes**; on a section **Section at** (mm) and **Look from the other side**; on a detail the **Circle radius** and
**Show the chains of measures**; on the views **Hidden lines, dashed (edges behind, holes, connectors, grooves)**. A
letter another view of the sheet uses, or a circle that takes in nothing, is refused.

- **Lines**: the visible edges are drawn as before; the outer edge of a view is thicker (0.6 mm, about one pixel more
  on the screen); hidden (dashed) lines are a lighter grey. The views draw the cabinet's **legs** (adjustable legs
  too) and **handles**; seen from above, the legs under the cabinet are dashed.
- **Hidden lines**: on the front, side, top and left side views (and the details taken from them) the edges behind a
  nearer board and the holes, connector housings (cam, dowel, screw, hinge cup…) and grooves inside the boards are drawn
  as thin dashed lines, as ISO 128 asks. A hole or groove open towards the viewer is drawn solid. Hidden lines that fall
  on each other share the same dashes (they do not look solid); small holes get shorter dashes; holes smaller than 1 mm
  on the paper (a shelf pin at 1:10) are left out. Switched off, the front part hides the one behind as before. The
  setting is kept in the project; the PDF draws the same.
- **Hatches** are black-and-white technical-drawing hatches and come from the material's type and name by
  themselves: melamine chipboard (DIN 919: short strokes and dots every way; a laminate line on both faces), melamine
  or lacquered MDF (fine dashed lines along the board; a laminate or paint line), HDF (closer), plywood (layers from
  the true thickness), solid wood (year rings across the grain, grain lines along it), metal (ISO 128, 45° lines:
  handles, metal legs), plastic (crossed lines: adjustable legs, clips), glass. The patterns turn with the board.
  Choose your own in the **Hatch** column of **Board stock ▸ Materials** (see "Board stock and materials" below).
- **In a section**: the boards cut (with their grooves, holes, hinge cups, chamfer, roundover and cove profiles, the
  mitres of framed doors, the edge bands, laminate or lacquered faces), the cabinet's own worktop, the hardware cut
  (handle, leg, profile, glass), and what lies behind the section in thin lines. Bent and shaped boards are drawn with
  their arcs, kerfs and lining.
- **Connectors in sections and details** are drawn inside their holes as symbols (not the maker's own part): dowels
  (wood, fluted), screws (confirmat, pocket, box, front, hinge and runner screws: threaded, the head and countersink
  dark), minifix and Rafix (the cam body with its screwdriver slot, a threaded bolt), shelf pins and hidden supports,
  hinge cups, leg inserts. Adjustment holes and holes left empty stay empty. Cut along a hole: the body and the
  threads; across it: a circle (a star on a screw head, a slot on a cam). The chain of measures of a detail no longer
  measures the connector holes.
- Where the section does not pass right through a joint, the joint nearest the section at each meeting (an upright on
  the bottom, say) is drawn in the section, "turned" into its plane as technical drawings do. **Joints shown** in the
  settings: **Connectors first (Minifix, screws)** (the default), **Dowels first**, **The nearest to the section**.
  When the section passes through one hole of a joint, the holes in the other board are drawn too. A **pocket screw**
  (an angled hole) is drawn with its pocket, its head and the body entering the side board; an **angle connector** with
  its L body in the inside corner and its screws in both boards. All screws are drawn after the boards, so the hatch of
  the board beside them does not cover them.
- Not yet: a section of the whole project (every view is one cabinet's); hinge bodies and drawer runners are not
  drawn (only their holes); separate objects bound to a cabinet (bound parts) are not in the views.

### Packing

**Packing** on the Outputs toolbar and in the **Outputs** menu opens the **Packing** tab of **Drawings and lists**
(after **Hardware**). It packs the boards in as few, as small packages as it can.

The tab has four panes, two by two, all on one screen: top left the choices, top right the package (**3D** / **Box
blank**), bottom left **Packages** (the summary, the back split suggestions, the package table), bottom right **In the
package**. The lines between the panes can be dragged.

The choices are four steps side by side like tabs (**1. What**, **2. How**, **3. Together**, **4. Box**); under each
tab what it has chosen. The open step is remembered. **2. How** and **4. Box** show their two halves side by side in
a wide window (method | limits; box | details), one under the other in a narrow one. Under them **Pack the boards**,
**Packing list CSV** and **Box blanks DXF**. Once packed, every change of a choice packs again by itself.

1. **What is packed?** **Whole project** or **Selected cabinet**; **Boards may be turned**.
2. **How?** Four tiles in two rows: **One box**, **So many boxes**, **Within limits** and **By weight**.
   **One box, the least volume** (the default: every board in one box, no package limits, only the padding;
   the box is tried with the largest board's base and with wider or longer bases where two boards fit side by side or
   end to end, in three orders, and the smallest is kept), **In as many boxes as I say** ("pack it all in 2 boxes": the
   boards are shared out with the least total volume; several shares are tried, similar sizes together or volume and
   weight balanced; asking for more boxes than boards, or too few for the groups, gives a note) or **Within the
   package limits** (the longest side, the middle side, the height of the stack, the weight, plus **Each cabinet in
   its own packages** and **Fronts in packages of their own**) or **As few boxes as the weight allows**: type the
   limit in **At most … kg a box**; the boxes are as few as the weight allows and their total volume the least, with
   no size limit (only the padding). A board heavier than the limit goes to the "could not be packed" list with the
   reason; groups packed together still get a box of their own. Only the chosen method's settings show; **Padding
   round it** always shows.
3. **Packed together (if you like)**: **Choose boards to pack together…** opens a list grouped by cabinet, with a
   search; tick boards and they go into a box of their own (within the package limits, packages of their own). The
   groups show as buttons such as "Together 1: 4 boards ✕"; click one to undo it. They are kept by the project code.
4. **The box** (FEFCO): the style by picture buttons — **FEFCO 0201** (the standard corrugated box, its flaps meeting in
   the middle), **0202** (overlapping flaps, the overlap in mm), **0203** (fully overlapping flaps); the **Flute** E, B,
   C, EB or BC (the cardboard thickness comes from the flute, or is typed); **Closes** (tiles): **Least board** (the
   face that takes the least cardboard, the default), **On top** (its large face, like a lid) or **At the end**;
   **Barcode and QR code**. Under **Details**: the cardboard thickness, the glue flap (35 mm), the overlap, the longest
   blank your box maker can make (a warning when it is passed) and the price of a m².

How it packs: the boards lie flat in layers; each layer is filled like a saw plan, the largest board at the bottom,
doors and glass on top; every board goes where it makes the outer size grow least. The same input always gives the
same result.

- **Packages**: every package's outer size, weight, number of boards and how full it is; the chosen package's
  contents from the bottom up. A board that fits no package is listed with the reason. **Packing list CSV** is written
  into the output folder.
- **3D**: the chosen package with its boards lying flat; the slider opens the layers apart like an exploded view
  (**Packed** to **Layers apart**); every board's number is its place in the list (the order it is laid in, bottom
  up), doors blue; a board chosen in the list or the picture turns orange. **From above** / **From below**: from
  below the package is seen as if turned over.
- **Box blank**: the chosen package's blank (cuts red, creases blue dashed, the label's place), its size and m² under
  it; the package table has a "Box blank" column. The box's inside is the package's outer size (boards and padding).
  The panels go crease to crease: inside size + the cardboard thickness, depth + 2 thicknesses; a 0201 flap is half a
  panel's width. Check the allowances with your box maker before a die is made (the DXF's note says so too).
- **Box blanks DXF**: for every box of the present packing plan `kutu_acinimlari/<code>.dxf` in the output folder, with
  the layers CUT, CREASE (dashed), PRINT and NOTE (the information under the blank).
- **The label** is in the middle of the first long panel: the box code (project code-K01, K02 …), "Box 1/3", inside
  size, weight, cabinets; the code as a Code 128 barcode, the box data (code, project, box no., size, weight, number of
  parts, cabinets) as a QR code. They are drawn as solid fills; when a panel is too small for a readable code, that
  code is left out and a message says so.
- **Back split suggestion**: when a one-piece back is larger than the cabinet's other boards and splitting it makes the
  package at least 3 % smaller (or saves a package), a line under the summary suggests it: which cabinet, how to split
  it (at the partitions, 2–4 equal pieces side by side, 2–3 one above the other), the volume before and after, how many
  joining profiles. Of nearly equal volumes the one with the fewest profiles, then the fewest pieces, is chosen.
  **Split the back so** applies it to the cabinet (one **Undo** step) and packs again. A back you split yourself gets
  no suggestion.
- Not yet: the weight of the cardboard and corner guards (keep the weight limit a little low), packing hardware such
  as hinges and runners, two-piece and telescope boxes (FEFCO 03), folders (FEFCO 04), the cardboard's weight and
  price in the package.

### Assembly guide

The **Assembly guide** tab (after **Exploded view**): on the left the guide's summary (the number of steps, how many
people and why, the tools) and its pages (Cover, Parts, every step; the drawer steps D1, D2 …), on the right the chosen
page or step as the PDF draws it. **This cabinet** / **Whole project** and **Assembly guide PDF** (A4 portrait).

**Your own notes.** Under the page list, choose a page (the cover, the parts list or one step), write in **Your note on
this page** and press **Save the note**. The note is kept in the project file and printed on that page of the PDF on a
light yellow card ("Check the hinges before you hang the doors."). The assistant can write a note too
(`assembly_note`).

- The order is bottom up: the plinth (or the legs with the bottom), the bottom, the sides, the partitions, the fixed
  shelves, the top (a back in a groove before the top), the back (with a square check), fillers and decor panels, the
  loose shelves, the drawers, the doors, the handles; last levelling and fixing to the wall (tall and wall cabinets).
- **Drawers are built on their own**: the drawers of one box are a group; for each group the box, the runners and the
  front (with the numbers per drawer), then in the main order a step "slide the drawers in".
- Every step: a large number, what to do, the part numbers (of the parts list); in the picture **the parts fitted in
  that step orange**, a little away from their place with an arrow to it; parts fitted before in their own colour;
  that step's joint holes in their colours; one joint **close up under a magnifier** (with the connector's picture
  beside it). On the right **the screws and connectors of this step** (picture × number, name) and **the tools**
  (screwdriver, cordless drill, Allen key, hammer, rubber mallet, tape measure, spirit level; simple pictures).
- The connectors' numbers come from the hardware list and are shared out to the steps that make the joints (the steps
  add up to the list).
- **How many people**: a part longer than 1800 mm or heavier than 20 kg, or turning a carcass over 1500 mm / 25 kg,
  takes 2 people; over 2600 mm / 45 kg (carcass 2200 mm / 60 kg) 3. The step shows people icons and the reason; the
  cover the most.
- **The cover**: "Assembly guide", the module's name, code, project, size, number of parts and approximate weight, a
  picture of the finished cabinet, **what you need**: people, tools, every screw and connector with its picture. The
  second page is the parts list and advice before you start (check the parts, a soft floor, do not overtighten the
  screws, fix it to the wall).

### The customer's quote

1. In **Cost** double-click a **Unit price** to enter yours and press **Save prices**.
2. Before the first quote press **Your company and terms…**. A window opens:
   - on the left **Your company**: **Logo** (**Choose…** a PNG or JPG picture; it is copied into Freeniture's own
     folder), **Company name**, **Address**, **Phone**, **E-mail**, **Web**, **Tax office / no.**, **Bank** and IBAN;
   - on the right **Quote terms**, printed on every quote: **Advance** (%), **Payment**, **Delivery time**,
     **Warranty**, **Included in the price**, **Not included in the price**, **Other terms**. **Standard terms** puts
     back the suggested texts.

   The quote's validity is still set in the box beside **VAT**. Company details and payment and delivery terms typed
   in an older version are moved over by themselves; without a logo, the label logo is offered.
3. In **Labour and quote** set your **Rate / hour**, **Overhead**, **Margin**, **VAT**, **Valid for** and the
   **Customer**. Tick **3D picture** beside **Quote PDF** to put a picture of the design on the quote, then press
   **Quote PDF**.

![Cost and quote](guide/en/12_cost_quote.png)

The quote PDF has the logo and your company on top; the quote number, date and last valid day; a box with the
customer and the project; the **3D picture** (the 3D view is taken isometric, then turned back as it was — or the
project's last render, see below); the items (each cabinet's kind, size, doors and drawers, shelves, carcass,
handles); the totals and VAT; the terms and notes; signature boxes for the one who gives the quote and the customer's
approval; page numbers.

- **Add the cost breakdown** puts the breakdown on a page of its own: leave it off for the customer's copy.
- Old quotes are in **Quote history…**. A quote opened from the history gives the same document: the company, the
  terms and the picture of the day it was made.

### Render: a photo-like picture

Freeniture draws a photo-like picture of the design with your own **Blender** (4.2 or newer, free, from
[blender.org](https://www.blender.org)). It runs in the background; you can go on working in FreeCAD.

- **Render** on the **Render** tab of **Drawings and lists** (or through **Find a command…**) starts at once with the
  choices of that tab.
- The **Render** tab of **Drawings and lists** (after **Drawing** and **Exploded view**) has **Light**, **Camera** and
  **Quality**; the buttons **Render**, **Cancel**, **Open the folder** and **Render settings…**; a progress bar
  (samples) and the picture made.
- **Light**: **Studio** (a seamless grey backdrop, soft studio light: a catalogue picture), **Daylight** (the room's
  walls or a wall behind, a wood floor, sky and sun) or **Evening** (warm ceiling lights, LED strips under the wall
  cabinets). The light's strength follows the size of the furniture by itself.
- **Camera**: **As the 3D view** (in a perspective view exactly so; in a parallel view framed from the same
  direction), **From the front**, **Three-quarter, left**, **Three-quarter, right**, **Two-point perspective** (the
  uprights stay upright), **From above** or **Several views (front, left, right)** (three pictures at once). Room
  walls between the camera and the furniture are left out of the picture.
- **Quality**: **Draft (fast)** (960 px, a few seconds), **Normal** (1600 px; about 20 s on an ordinary laptop
  graphics card), **High** (2560 px). When the graphics card cannot do it, the processor takes over by itself.
- The pictures are saved as PNG in the output folder under `Render/<project name>/` (date_time_view.png).

**Render settings…** (on the **Render** tab, or the **Render** category of **⚙**):

- **Blender**: its path. Left empty, Freeniture looks in Program Files, Downloads, the Desktop… and writes the version
  it found.
- The usual **Light**, **Camera** and **Quality**, and **Render on** (the graphics card or the processor).
- **Put the project's last render on the quote**: the quote's picture is then the last render (without one, the 3D
  view as before).
- **Keep a Blender file (.blend) beside each image, to work on it in Blender**.
- **The look of each material**: the look Freeniture guessed for each material; choose another when the guess is
  wrong.

The looks: white matt or gloss, cream, light grey, anthracite (matt or gloss), black, sage green, navy blue, oak,
light ash, grey oak, dark oak, walnut, cherry, plywood, OSB, light or dark quartz, brushed steel, chrome, black metal,
brass, glass. Wood runs along the board's grain; an edge without a band shows the chipboard core; every edge is
rounded by 1 mm. Legs and handles are drawn in their own colours.

How a material's look is found, in this order:

1. the look chosen for it by hand in the render settings;
2. its **decor photo** (the most real: your own, or a maker's decor photo fetched from its site; see "Board stock and
   materials" below);
3. its colour: a material with grain takes the nearest wood photo tinted exactly to that colour, one without grain a
   plain colour; a name with Lake, Parlak or Gloss gets a gloss finish;
4. a guess from the name ("ceviz" walnut, "lake" or "gloss" white gloss, "meşe" oak, "antrasit", "mermer", "granit"
   or "kuvars" quartz…).

The colours come out true (walnut stays brown, anthracite stays dark). The textures are from Poly Haven (CC0).

### Exploded view PDF

The PDF of the **Exploded view** tab gives every cabinet a page: the cabinet pulled apart, a numbered balloon on every
part, the parts list on the right and the assembly order below. The drawers stay as one piece on the cabinet's page:
each drawer's front and box take one balloon (**D1**, **D2**, …) and one line of the list, without their holes. Each
kind of drawer follows on a page of its own: its sides, inner front, back, bottom and front pulled apart, with the
same part numbers, their holes and its own assembly order. Drawers with the same box share one page ("Drawer 1,
Drawer 3 (2 alike)"). The shelf pins, Rafix connectors and hidden shelf supports are drawn in green.

**Bent and shaped boards in every drawing.** The exploded view (the tab, the PDF and the live view in 3D) draws a bent
board with its arc and run-on, and the tops, shelves and doors cut to fit the bend, the lining and the support arcs
in their own shapes. The drilling plan (the tab and the PDF) shows a bent board's large faces flat (unrolled), the
holes where they fall on it and the kerfs on the inside face as hatched strips. Formniture designs show on the
drilling plan PDF, the hole view and the part sheets of the technical drawing as purple lines, and on the doors of
the cabinet's front view.

### Your supplier's hinges and runners, your boards, inches

Freeniture drills for a common Ø35 hinge and a ball-bearing slide until you choose a maker:

1. In step **4. Doors and drawers**, under **Hinges**, pick a **Hinge system** (e.g. *Blum CLIP top BLUMOTION 110°
   INSERTA*). The line below shows the article number, the boring distance and the mounting plate Freeniture chose for
   your doors.
2. In the same step, under **Drawer runners**, pick a **Drawer runner system** (e.g. *Blum TANDEM plus BLUMOTION
   560H*). Concealed runners make the drawer box narrower and shorter, as the maker's catalogue asks. The runner holes
   follow the catalogue too: the carcass screws where and how high the catalogue puts them for each nominal length
   (Blum, Hettich, Grass), the rear hook hole in the end of the drawer side (Blum, Samet) or in the drawer back
   (Hettich, Grass); Samet SO Class's carcass and drawer-side holes from its table. Where the catalogue gives no
   height (Samet Smartfull) the carcass is not drilled and the notes point to the maker's template; every system's
   note says which page its values come from.
3. Press **✓ Apply changes**. The **Hardware** tab lists the article numbers; type their prices in **Cost** once.

**Hardware and catalogues…** (the **Freeniture ▸ Settings** menu, the **Hardware and catalogues** section of **⚙**,
or the button in the **Hardware** tab):

- **Hardware**: every system with the catalogue its values come from. **Hinges/Runners for new cabinets** sets your
  usual supplier; **Use for every cabinet of the project** changes them all in one Undo step. **Import a library
  file…** adds a supplier's file; nothing you already have is replaced without a question.
- **Materials**: tick **Turkey** to add Kastamonu, AGT, Yıldız Entegre and Starwood boards with their real sheet
  sizes. Prices stay yours.
- **Units**: millimetres, or inches (23 5/8″ or 23.625″). You can always type another unit: `600 mm`, `23 5/8`.
  Holes and CNC files always stay in mm.

> Tip: the values come from the makers' public catalogues; check a new system once against a real hinge or runner
> before a whole kitchen.

---

### Holes and connectors

The **Freeniture ▸ Holes and connectors** menu keeps the work on holes and connectors together:

- **Joints and holes of the cabinet…**: opens step **7. Joints and holes** in the selected cabinet's form (the
  carcass joints, the dowel and minifix sizes, the hole template).
- **Hole templates…**, **Connectors…** and **Production rules…** (below).
- **Holes in the 3D model** (one on/off button, on the View toolbar too): on, every hole of every cabinet is cut
  into the 3D model (the model gets slower; the STEP file takes the holes too); off, the model without holes again.
  One **Undo** step. The drilling plan, the hole list and the CNC programs are not affected; they always have every
  hole.

Step **7. Joints and holes** chooses the **Carcass joints** with seven picture tiles: **Minifix** (Minifix + dowel),
**Confirmat** (confirmat screw), **Dowel** (dowel + glue), **Pocket screw**, **Angle** (angle connector), **Cabineo**
(Lamello Cabineo) or **My own** (one of your own connectors, chosen in the row under it; see "Your own connector"
below). Two rows show with the connector that uses them:

- **Dowels (Ø×length)**: 8×30 (the default; older projects stay as they were), 8×35, 8×40, 10×35, 10×40. The face hole
  is 12 mm deep (15 mm for the 40 mm dowels), the edge hole takes the rest.
- **Minifix**: Ø15 · 34 mm (long bolt, the default), Ø15 · 24 mm (short bolt, for narrow boards), Ø12 · 24 mm
  (Minifix 12, for boards from 12 mm). Bound parts (their **Joints** step) choose the same sizes.

**Angle connector.** With **Angle** chosen, a row **Angle connector** with the small tiles **Plastic** and **Zamak**
(metal) shows under it. Each of the two parts of the connector is screwed to its own board with two screws; the bolt in
the middle pulls the two parts together and gets no hole. The holes follow the maker's drawing (Ø2.5×10 pilots):

| Kind | Board joined (bottom, top, shelf) | Side |
| --- | --- | --- |
| Plastic | 24.6 mm apart, 15.29 mm from the side's face | 22 mm apart, 18 mm from the joined board's face |
| Zamak | 24.1 mm apart, 15.1 mm | 24.2 mm apart, 17.2 mm |

The hardware list shows "Angle connector, plastic/zamak (two parts with the joining bolt)" and 4 **Chipboard screw
3.5×16** per connector. The pilot holes are optional (dashed on the drilling plan): a chipboard screw holds without
one, and drilled on the CNC they mark the connector's place; one that meets another hole is left out with a "drill on
site" note. Hole templates and production rules offer the connector too.

**Lamello Cabineo.** With **Lamello Cabineo** chosen, two rows open:

- **Lamello Cabineo**: **Cabineo 8** (8 mm screw; the other board at least 9 mm), **Cabineo 12** (12 mm screw; the
  other board at least 13 mm; the strongest), **Cabineo 8 M6** (a metric screw into a brass M6 insert, for work taken
  apart often; the insert by the board's thickness: 14–16 mm a 12.3 mm insert, 17–25 mm a 15.3 mm insert) or
  **Cabineo X** (open body; with the 12 mm screw when the other board is 13 mm or thicker, else the 8 mm one).
- **Cabineo colour**: **White** or **Black**, colour tiles (the connector's and the cap's article numbers follow).

The holes (Lamello Cabineo user manual Art. 986320VS, "on the surface", option 1):

- in the face of the joined board **a pocket of three Ø15 holes**, 11.2 mm apart and 11 mm deep, their centres 3.6 /
  14.8 / 26 mm in from the board's end. So the first hole runs over the end and stays **open like a half circle**. The
  Cabineo is pressed in there; there is no edge hole;
- without a Ø15 drill the CNC program mills the pocket with an end mill; at the end hole the cutter runs past the board
  (into the air), on purpose;
- in the other board a screw hole 5 mm below the pocket's face: Ø5 × 8 or 12 mm; for M6, Ø8 × 13.5 or 16.5 mm for the
  insert;
- the pocket goes into the face the minifix housing would go into; **⇅ Drill the holes on the other face** on the
  **This part** page turns the Cabineo pockets too;
- at most 300 mm between the connectors. A thin board (12 mm for the pocket, the variant's least for the screw) gives
  a warning on the drilling plan.

The hardware list has the Cabineo (the article of the box of 500), the M6 inserts or the Cabineo X screws, and the
Cabineo caps (optional), with Lamello's article numbers. In the **Connectors…** window Cabineo 8, 12, 8 M6 and X are
among Freeniture's own (locked) connectors, with their holes and Lamello article numbers (white; the black ones' in
the note). Not yet: the "flush with the surface" and "with a cover" options, Cabineo X as a shelf support.

The shelves' support (pins, Rafix, hidden supports, fixed) is in step **3. Shelves and uprights**. One board's
connector, or the face its housings are drilled into, is changed on its **This part** page, in **Connectors and
holes** (see "Changing one part" above).

### Hole templates: how many connectors, how far from the ends

Your own templates say how many connectors a carcass joint takes (where the bottom, the top and a fixed shelf meet
the sides, a partition the bottom and top) and how far the first and the last stand in from its ends.
**Freeniture ▸ Holes and connectors ▸ Hole templates…**, or **Templates…** beside **Hole template** in step **7.
Joints and holes** of the cabinet form, opens the window.

On the left are only the templates' names. At the top **Freeniture template**: the program's own rule, which cannot be
changed; **Copy** makes a copy of it that is yours. Under it the workshop's templates: a new installation has only
**User template**; **＋ New** and **Copy** add as many as you like, **Delete** takes one out.

On the right the template's **Name** and the **Connector** list: **Minifix + dowel**, **Confirmat screw**, **Dowel +
glue**, **Pocket screw**, **Angle connector**, **Shelf pins** and your own connectors. The chosen connector's rule is a
table under it:

- **Ranges**: rows of **Starts at – Ends at – How many** ("0 mm – 400 mm: 2", "400 mm – 800 mm: 3" …; as many ranges as
  you like with **＋ Add a range**), and the last row "800 mm **and longer**: 4". Every range starts where the one
  before ends. The length is the joint's: the depth of the bottom, top or fixed shelf, the height of a partition.
- **First one from the start (front edge)** and **Last one from the end (back edge)**, in mm. The ones in between
  are spread evenly, never closer than 32 mm.
- For Minifix, **A dowel beside every cam lock**.
- For **Shelf pins** the length is the shelf's depth: how many rows of pins, **First pin from the front of the
  shelf** and **Last pin from the back of the shelf**.

A template no longer changes the cabinet's connector: whatever connector the cabinet is joined with (step 7, or a
part's own connector), the template's rule for that connector is used. A connector the template has no rule for shows
as "(Freeniture's rule)" and is drilled by the program's rule.

Below, the joints of the selected cabinet are drawn with the template's holes. **Save the templates** keeps the list.
**Give to the selected cabinet** or **Give to every cabinet** writes a copy of the template into the cabinets; Edit ▸
Undo takes it all back. To give a cabinet the program's rule back, give it the **Freeniture template**.

The **Hole template** list of the cabinet form chooses one too: its first choice is **Freeniture template**; under it
the chosen template's rule for the cabinet's connector (and the shelf pins) is shown, and **✓ Apply changes** gives it
to the cabinet. A cabinet keeps its own copy: a template changed later does not change it until it is given again.
Hole templates saved by an older version are read: each keeps its rule as the rule of its own connector, and **User
template** is added at the top of the list.

For finer rules (the number of hinges by the door's height, the least connectors by the kind of joint) there are
**Freeniture ▸ Holes and connectors ▸ Production rules…**; when a production rule asks for more connectors than the
template, the rule wins.

### Your own connector

Your workshop uses a carcass connector Freeniture does not know? Describe it by the holes one piece of it needs.
**Freeniture ▸ Holes and connectors ▸ Connectors…** (or **Connectors…** in step **7. Joints and holes**) opens the
window.

- At the top of the list are Freeniture's own connectors, locked (Minifix + dowel, Dowel + glue, Confirmat screw,
  Cabineo 8, 12, 8 M6 and X: the program drills them exactly so); **Copy** one to start from it (a copied Cabineo
  drills the same holes as the built-in one). **＋ New** starts an empty one.
- **Holes** (**＋ Add a hole**), a row per hole: **Where it is** (**Face of the jointed board**, **Edge of the jointed
  board** or **Face of the board it meets**), **Ø**, **Depth** (0 = through; not in an edge), **From the joint** (for
  a hole in a face), **Off the middle** (for the edge and the board it meets; + towards the face side), **Along the
  joint** (a hole beside the connector, like a dowel: +32 towards the middle of the joint) and a **Name**. The pattern
  is mirrored to both ends of the board by itself.
- **One piece is**: its parts (**Part**, **How many**, **Article**, **Price**; **＋ Add a part**). They go into the
  hardware list and the price (a catalogue price comes first).
- **Without a template**: how far apart at most, and the first and last from the ends — Freeniture's rule then uses
  these.
- **The joint, drawn**: two views at the board thicknesses you choose (**Jointed board**, **Board it meets**): a
  section across the joint, and from above on the face of the jointed board. Every hole in its own colour with its
  number; under them the problems (too deep, past the end of the board, does not fit in the edge, two holes into each
  other, no hole in the board it meets).
- **Save the connectors**; **Use in the selected cabinet** or **Use in every cabinet** joins the cabinets with it
  (they keep a copy; one **Undo** step).
- A row of face holes of the same diameter and depth running into each other counts as **one pocket** (as the
  Cabineo's): there is no "into each other" warning, and the row's first hole may open at the board's end. A single
  hole running past the end is still warned about.
- Behind a hole of the built-in Cabineo 1 mm of wood stays (Lamello's value); behind the holes you describe yourself
  3 mm (not changed in the table; a copied hole keeps its own value).

In step 7, **My own** with your connector chosen under it does the same; a part can take it as its own
connector too. Your connectors are also in the **Connector** list of the hole templates.

### Edge bands

**Edge bands** is a tab of the **Material management** window; **Freeniture ▸ Materials ▸ Edge bands…** (or the button
on the Design toolbar) and **Edge bands…** on a part's **This part** page open the same page as a window of its own.

![The Edge bands tab](guide/en/58_edge_bands.png)

- **My bands** (on top): every band as a colour strip with its name and thickness × width; **★** marks the default of
  its thickness (used on boards without a band of their own). **Change this band** opens a row with the chosen band's
  name, colour (**Colour…**), thickness and width (choose or type), price per metre, **Default of its thickness** and
  **Remove**. While the row is open, a click on a band only shows it and puts it on no part. A change is kept at once;
  with another thickness, the cut sizes of the project's parts that have the band follow it. **＋ New band** makes a band
  in the chosen band's thickness and width. Removing a band that is used in the project asks first; those parts get the
  default band again. The cost table shows every band on its own line with its price, and the edge-banding list names
  the band of every part.
- Boards are banded with 0.8 mm and fronts with 2 mm by the rule. When the list has no band of one of these, a warning
  says so: such edges would have no colour and no price.
- **The parts** (below): a row per part with its size, the cells **L1 L2 W1 W2** (a banded edge has ✓ and the band's
  colour strip; L1 the visible long edge, L2 the other long edge, W1 and W2 the ends) and its band. A click on an edge
  cell bands that edge or takes the band off; the chosen band works like a brush: an edge you add takes it, and a part
  that only loses an edge keeps its own band. A click on a band gives it to the chosen parts. On the right a drawing
  and **All four edges**, **Visible edge only**, **Long edges**, **No band** (for every chosen part). **Select the same
  kind** picks all shelves or all doors.
- Changes wait, marked yellow with "●"; **✓ Apply (n parts)** is one **Undo** step, **Undo the changes** drops them;
  closing with changes not applied asks first. With several cabinets in the project, the cabinet is chosen on top.
  The cut size follows the band's thickness.
- An edge with an edge profile (chamfer, roundover, cove) gets no band.
- **3D view:** banded edges show in the band's colour (a white band on a white door is drawn a little darker, so it
  shows). Changing a colour repaints the model at once.

**Smart edge banding.** Above the parts (on the tab and in the **Edge bands** window) two buttons band
every edge that shows and leave the hidden ones bare: **✨ Smart banding: this cabinet** and **Every cabinet of the
project**. One cabinet is one **Undo** step; the whole project one step per cabinet. Changes waiting in the table must
be applied or undone first.

- Every edge is looked at from outside, in the direction it faces. When another board lies in front of it (touching
  it or further out), it is hidden.
- Moving parts are thought of on their own. A door or a flap opens alone, so all four of its edges show. A drawer
  front moves with its box: it covers the front edges of its own box, and only the box's top edges show. Doors and
  drawers do not hide the carcass (sides, top and bottom, shelves, partitions, rails, plinth): a shelf behind a door
  gets its front edge banded.
- The room: an edge facing back is against the wall. A choice in the same box: **Back edges: against the wall,
  unless it has no back** | **Back edges: always against the wall** | **Back edges: seen (free-standing)** (an island,
  a room divider). An edge facing down shows only on a wall cabinet (not under a base cabinet or a drawer box), an edge
  on the floor never. On a cabinet with a worktop the top edge facing up is under the worktop. The bottom edge of a
  door is always banded.
- Cabinets standing side by side in the project (turned by 0°, 90°, 180° or 270°) hide the edges that touch: the ends
  of two tops that meet are not banded. A cabinet more than 3 mm away hides nothing.
- When at least 30 mm of an edge shows, the whole edge is banded. Boards under 10 mm (the back, drawer bottoms, the
  panel of a framed door), the stiles and rails of a framed door, bought parts and bent parts stay as they are.
- A part the rule already bands that way gets no exception (it is not marked); a part that comes out differently gets
  a part exception. Two new exceptions: **Single edge band: left or right end** and **Single edge band: bottom or top
  edge**. The line at the bottom says how many edges were banded on how many boards, how many hidden edges were left
  bare and how many parts changed.
- Compared with the rule below: the top edge of the plinth (under the bottom) and the top edge of the rails of
  tables, coffee tables and bookcases (under the top) are left bare; on a corner cabinet, edges half covered are
  banded.

Which edges the rule bands:

- doors and drawer fronts all four edges; the back none;
- a top **over the sides**: its front edge and both ends; the sides only their front edge;
- a top **between the sides**: only its front edge; the sides their front and top edges (the top edge stays bare
  when a worktop covers it);
- a top that reaches past the front: its back edge is not banded;
- a wall cabinet (300 mm or more above the floor): the sides' bottom edges too. Put the cabinet down on the floor and
  that band goes by itself.

### Board stock and materials: colours, decors, offcuts and barcodes

**Freeniture ▸ Materials ▸ Board stock…** (or **Board stock…** on the Design toolbar and on the **Sheet plan** tab) opens
a window with three tabs: **Stock**, **Materials** and **Materials of the parts**.

**Materials.** Every material is a type (Melamine chipboard, Melamine MDF, Lacquered MDF…) and a colour
(White, Anthracite, Walnut…); its name comes from both: "Melamine chipboard Anthracite". Click the swatch to choose the colour the 3D model shows it in; the decor
code (the maker's) and the grain are here too. **＋ New material** adds a colour or a type, **Save the materials**
keeps them. A material without a colour ("Melamine chipboard") keeps the model's part colours. Parts name their material by its
name: renaming a material does not rename it on the parts. The
shipped types and plain colours are shown in the language of the interface; a project keeps their Turkish names
(Suntalam, Antrasit…), so it opens the same in either language.

- **The default catalogue** is plain colours: melamine chipboard, melamine MDF and lacquered MDF in White, Cream,
  Cashmere, Light grey, Grey, Anthracite, Black and Brown (the two melamine boards also in a general Walnut and Oak
  colour), and plain melamine chipboard, MDF, HDF, plywood and laminate worktop.
- **The makers' decors** (AGT, Kastamonu, Starwood, Yıldız; 781 of them) are in the material lists too, named by
  maker, series, code and name, such as "Kastamonu Evogloss P012 Soft Mat Mavi". The decor's colour shows in 3D at
  once. Typing in a material list keeps those with the text anywhere in the name ("ceviz", "P012", "evogloss").
- **The decor photos are not in the program**: when a decor is used (in the background when the cabinet is applied, and
  before a render), its photo is fetched once from the maker's site and kept in the `decors` folder of your data folder;
  the render uses it as the texture. Without internet the colour stays. **⚙ ▸ Materials and edge bands** can switch this
  off or fetch all of a maker's photos at once (see "Settings and management").
- The decors are not written into the workshop's own material list (**Board stock ▸ Materials**); a record of your
  own with the same name wins. When the assistant finds a material by words ("oak-coloured melamine") it still looks
  in the workshop's list.
- Known limits: AGT's site has small pictures (preview size), so they may look low-resolution in a render. The
  catalogue has no thickness or price: a decor is used in the form's thickness (18 mm, say) and its price is typed in
  the cost table. To renew the list: `python tools/import_decor_catalog.py <catalogue folder>` (only the list is
  written, no photos are copied).
- **Hatch**: the **Hatch** column gives a material its technical-drawing hatch ("Automatic: …" or one you choose), and
  **Hatch file (.pat)…** reads a .pat hatch file (the AutoCAD format); its patterns can then be chosen as "Own: NAME"
  (see "Drawing sheets" in chapter 5).

- **Decor photo**: the column shows whether a material has the maker's picture of its decor. **Decor photo…** chooses
  the picture (.jpg or .png) and asks how many mm of the board it shows; the file is copied into the `decors` folder
  of Freeniture's data folder. **Remove the photo** takes it off. The render then draws the board with this photo
  (see "Render" above).

**Stock.** Every sheet and offcut has its own code (like ST000012), printed on its label as a barcode.

- On top, a tab for every board type that has pieces in the stock (**All**, **Melamine chipboard (13)**, **Melamine MDF
  (2)**…). Matt, high-gloss and acrylic decors are faced MDF, so they lie under **Melamine MDF**; names of an unknown
  type lie under **Other**. Pieces of one material, thickness and size are one row with their count. With **Each piece**
  every piece is a row with its code; material, thickness, size, place and note are corrected there.
- **＋ Add boards** opens the box that adds them: whole sheets or an offcut, **Board type**, **Colour** (pick one or type a
  new one), thickness, size (**Another size…** when it is not in the list: type the length and the width), how many and
  the place (e.g. Rack A). Every sheet gets its own code; **Labels (PDF)…** prints the chosen pieces' labels with their
  barcode.
- **The search field:** type a material and the list keeps what matches. Scan a label with a barcode scanner, or type the
  code and press Enter (12 is enough for ST000012): the piece is selected, a used one too.
- **The chosen piece:** on the right, where it was cut from, the job it went into, the offcuts it left and its history.
  Change **Board type** there when it is wrong (your matt panel is on chipboard, say): every piece of that material moves
  to the other tab.
- **To take out a board type entered by mistake:** choose it in **＋ Add boards** and press the **✕** beside it. **Remove**
  on the **Materials** tab takes out one material. Both are saved at once; the pieces in the stock stay.
- **Scrapped** takes a damaged piece out, **Back on the rack** undoes a piece taken out by mistake, **Delete** removes
  an entry made by mistake. Every change is saved at once.
- **This project:** the open project's saw plan is cut from the stock first: offcuts (the smallest that takes the
  part), then the stock's whole sheets, then new sheets. Per board: the codes used, the new sheets to buy, the offcuts
  it leaves and the waste (m²). Click **Offcuts are kept from 300 × 100…** to change what is an offcut and what is waste.
- **The job is cut: update the stock:** the sheets and offcuts of the plan leave the stock (with the job's name), the
  offcuts it leaves come in with new codes, their source the code of the sheet they were cut from. **Labels of the new
  offcuts…** prints their barcodes at once.
- On the **Sheet plan** tab, **Cut from the stock** draws the plan from the stock: the title names the sheet or offcut
  used, and the offcuts each sheet leaves are drawn dashed green with their size. **on the CNC** beside it keeps the
  parts the cutter's width apart; the DXF per sheet and the sheet programs are cut from these same sheets. Writing them
  ticks the box by itself, so **The job is cut** takes off the rack what the machine cut.

**Materials of the parts.** Which part is cut from which material. On top, **the cabinet selected in the panel** or
**the whole project**. On the left the parts (with their material's colour); **Select the same kind** picks all doors
or all shelves (across the project too), **Select the same material** those in the same material and thickness. On
the right the materials: those in stock first, each with how many sheets and offcuts the stock holds in that
thickness; those not in stock are listed too. Choose a material (or type one) and **Apply to the chosen parts**: one
Undo step per cabinet; the thickness stays. **The cabinet's material** takes the chosen parts back to the material of
the cabinet's settings. Below, how many parts and m² each material takes. A framed door takes its material as one
door.

**The material picker.** Every material is chosen in one list with its colour (the decor photo once it has been
fetched): on **This part** in **Board: material, edge bands, grain**, with the **…** button beside every material of
the cabinet form, and with **Replace with…** of the material management. The list is grouped: **Recently used**, **In
this project**, **In stock**, **Your materials** and **Makers' decors**; every line shows the name, the thicknesses it
comes in and what the rack holds. Type to search (a word anywhere in the name or the type, with or without the Turkish
letters). A name that is not in the list can be typed too: it is kept by its name. On **This part**, **Give to**
chooses where it goes: this part (or the parts chosen), **All doors and drawer fronts**, **All carcass boards**, **The
back and drawer bottoms** or **The whole cabinet**.

**Material management.** The **Material management** button of the panel (or **Freeniture ▸ Materials ▸ Material
management…**) opens a window with three tabs: **Project materials**, **My boards** and **Edge bands**.

- **Project materials**: one row per board of the project (a material in a thickness), with its colour, its
  **Thickness**, what it is **Used for** (carcass, doors and drawer fronts, back, drawer boxes, worktop, parts with a
  material of their own), its **Parts**, its **Area** (m²) and what the **Stock** says: "✓ 2 from the stock", "sheets
  to buy: 3", or "size not entered" (orange) when it is not among your boards. **Show** **every cabinet** or **the
  selected cabinet**; the search box finds a board by its name, its use or its thickness ("antrasit 18").
  - **Replace with…** puts another material or thickness in place of the chosen board in every cabinet shown, in one
    **Undo** step (double-click a row does the same).
  - **Edit board…** opens its sheet size and price in **My boards**; **+ Add a material…** enters a new board.
  - **Back to the cabinet's material** takes the parts' own materials off again.
- **My boards** lists the workshop's boards with their size and price (material, thickness, sheet size with its m² in
  the tip, price per sheet, price per m², grain, on the rack). The search box finds a material by a word and a thickness by a number
  ("antrasit 18"). The card on the right: the material; thickness buttons (3, 5, 8, 12, 16, 18, 22, 25, 30, 38 mm;
  tick several, each becomes a board of its own) and **Another**; **standard size buttons**: 2800 × 2100 (usual
  particleboard and MDF lam in Turkey), 3660 × 1830 (the long particleboard sheet), 2800 × 2070 (decor boards, usual in
  Europe), 2440 × 1220 (MDF, plywood, HDF; 4 × 8 feet), 2500 × 1250 (plywood), 3050 × 1220 (plywood, HPL), 4100 × 650
  (laminate worktop) and the sizes of your own entered before; the length × width boxes and **⇄** (the length runs
  along the grain; written as 1830 × 3660 the button still lights up and a "turned" note shows); the price per sheet
  and per m²; **Grain**; **On your rack**: how many whole sheets of each ticked thickness go into the stock, each with
  its own code, and where. **✓ Save** keeps the boards in the catalogue at once (the saw plan nests on this size, the
  cost table prices by it); **Remove** takes boards out of the list (one that came with the program comes back at its
  own size when the program opens).
  A board can have **several sizes**: choose it in the list, click the other size, tick **I buy this size too** and save.
  Each size is a row of the list. The sheet plan takes, sheet by sheet, the size that costs least (by the price when
  every size has one, else by the area).
- **Edge bands**: see "Edge bands" above.

![My boards](guide/en/57_my_boards.png)

**The cabinet form.** In step **8. Materials and thicknesses** each material has its thickness right under it and what
the stock holds under that; **…** beside a material opens the material picker. The back's material is in
step **9. Back panel**.

**3D view.** A part in a material with a colour is drawn in it; its edge bands keep their own colour.

**By voice.** The assistant (see "The assistant connection" in chapter 2) changes materials and colours as you say
them: "make the doors anthracite", "make the carcass zebrano".

The stock is one file in the workshop's data folder (`stock.json`, the previous one kept as `.bak`); the materials are
in the same file as the prices (`materials.local.json`).

### Formniture: the door designer

**Formniture** is a second workbench in the same folder as Freeniture (it has its own place in the workbench list).
It designs the routing of doors and drawer fronts:

- **Frame and shape**: the frame (**Frame (sides)**, **Frame (top)**, **Frame (bottom)**), the **Top** and the
  **Bottom** of the design line as tiles (**Flat**, **Arch**, **Cathedral**; its **Rise** and **Shoulder**), the
  **Corner radius** and the **Front edges** tiles (**None**, **Chamfer**, **Roundover**, **Cove**; its **Profile size**
  under them). On a narrow door an arch or a cathedral that does not fit is not refused: it is lowered to a half
  circle (a cathedral's shoulders with it), and the panel's status line says by how much (for example the 297 mm doors
  of a 600 mm two-door cabinet).
- The groove direction (**Vertical**, **Across**) and an own pattern's **Size** and **Copies** are tiles too.
- **Passes of the tools**: **+ Line** (the tool along the line: a V groove, a bead), **+ Pocket** (the inside of the
  line lowered: the panel), **+ Grooves** (straight grooves side by side, by their spacing or their number; "off the
  door's edges" gives lambri), **+ Opening** (the inside of the line cut out, for glass; a pocket on the back face for
  the glazing bead) and **+ Own pattern** (below). Every pass has its tool (E6 end mill 6 mm, B12 ball nose 12 mm, V90 V
  cutter 90°; V90x25 = 25 mm across), its depth, its distance from the design line (+ inwards, − outwards) and its face
  (front or back); a V cutter along a line can **square corners**.
- With grooves in the design, a **Groove spacing** box always shows above the passes (for every grooves pass at
  once). A line can be repeated: **Repeat** times, **Step** mm apart (+ inwards, − outwards; **Inwards and outwards**
  for both sides). Copies that do not fit the door are left out and the status line says so; a pass whose cut runs over
  the edge of the door is made, with a line in the status line; a step narrower than the groove is refused with the
  reason (as text: `repeat=3 step=12 both`).
- **+ Own pattern**: a drawing of your own that the tool follows. Take it **From DXF…** (a drawing in millimetres:
  lines, arcs, circles, polylines) or **From the sketch** (draw it in FreeCAD's Sketcher and select the sketch); it asks
  for a name and keeps it in your data folder (✕ removes it). It is placed by values: **Size** **Fit** (its shape kept)
  / **Stretch** (filling the panel) / **Own size**; **Margin**; **Copies** and **Gap**, **Above each other** / **Side by
  side**. One that runs out of the panel's shape says why. Once put on a door, the pattern is saved in the FreeCAD
  document too, so the document opens on another computer (as text: `motif pattern="Baklava" fit=contain margin=20
  copies=3 gap=30`).
- **Catalogue**: Shaker, V Shaker, Arched, Cathedral, Double line, Bead, Grooved, Framed grooves, Glass opening. A
  changed design no longer carries the catalogue name ("Own design"); **Keep as my design…** adds it to the
  workshop's own catalogue.

**With Freeniture.** Click a door or a drawer front in Freeniture: the door group of **This part** has a
**Formniture** row. **Design it in Formniture** (or **Edit in Formniture**) opens Formniture on that front; the design
shows live in 3D in the door's place (nothing is added to the document). **Apply to this front** or **Apply to every
front of the cabinet** goes back to Freeniture in one **Undo** step; **Back to Freeniture** changes nothing; **Take the
design off** is on **This part**.

- A design that does not fit the door (the frame leaves no panel, the cabinet got narrower) is kept but not made, and
  the reason is shown. A hinge cup or a handle hole must stay at least 3 mm from the design's cuts (else it is
  refused); on a melamine board there is an "it needs MDF" warning; an edge with the design's edge profile gets no PVC
  band. The cut list says, for example, "Formniture: Cathedral".
- **An L-shaped corner cabinet**: its second door (the one at the side) takes a design too; **Edit in Formniture**
  opens on it as on any door.
- **A loose door**: in Formniture a door bound to no cabinet (type its size, **Add the door to the document**); select
  it and **Edit the selected front** opens it again.

**On the CNC.**

- **Machine profile ▸ Tools**: the kinds are end mill, drill, **V cutter** (a new **V angle °** column) and **ball
  nose**. The standard profile has a T7 V cutter 90° Ø32 and a T8 ball nose Ø12 ready (for the catalogue designs).
- A design asks for a cutter by its shape (V90, B12, E12); the CNC output writes the T number of the cutter of the
  same shape in the machine's table. A pocket or an opening can also take a smaller end mill (it follows the design's
  wall and clears the pocket ring by ring). A cutter missing from the table gets no pass, and the warnings name it.
- Under **Passes of the tools** the Formniture panel lists **Cutters on the machine:** each cutter with ✓ (e.g. T7 V
  cutter 90°) or ⚠ (not in the machine's tool table); **Add the missing cutters to the machine** adds them with
  starting values (check the speed and feed in the machine profile).
- The outputs: for every designed face of a door its own G-code (arcs as G2/G3; on sharp-cornered V lines the cutter
  lifts out of the corner on the last pass; an opening is cut through — hold the piece inside), in the DXF every pass on
  its own layer (`DESIGN_V90_Z5`, `DESIGN_FLOOR_E12_Z5`, true arcs), an SVG preview, contour milling in woodWOP MPR
  (EXPERIMENTAL; there the V corners stay round, with a warning). Sheet (nesting) programs only cut the designed door
  out, with a "run the door's own program" note.
- The drilling plan PDF, the hole view and the part sheet of the technical drawing show the design in purple lines;
  the cabinet's front view shows the design lines on the doors.

The pass's cutter list shows the machine's cutters first ("V90 — T7 …"), then the profile cutters by name, and the pass
is previewed with its cutter at its depth (see "Cutter Manager" below). A profile cutter goes into the design by its
name (`tool="Ogee 38"`) and cuts its own section in the 3D model and on the CNC. A name not in the library stops the
design and says why.

### Cutter Manager

**Cutter Manager…** opens from **⚙ ▸ CNC and machine**, the **CNC programs…** screen, **Machine profile ▸ Tools**, the
Formniture panel and its toolbar. Every cutter of the machine is grouped there with its picture: end mills (with a
corner radius if they have one), V cutters, ball noses, edge cutters (chamfer, roundover, cove), profile cutters (from
a DXF) and drills.

- Each cutter shows only the fields of its kind: **Name**, **Tool number (T)**, **Diameter**, **Angle**, **Radius**,
  **Tip / pilot Ø**, **Cutting length**, **Shank Ø**, **Speed**, **Feed**, **Plunge**, **Step-down**, **Step-over**,
  **Notes**. Under them a **preview**: the cutter from the side (the cutting part blue, the shank grey, with sizes) and
  the cut it makes in the board at the **Preview depth**; for an edge cutter the profile it cuts in the edge.
- **+ New** (of a kind), **From DXF…** (a cutter drawn from the side, in mm or inches; the whole outline or one half;
  the shank is taken off; an end mill, a V cutter or a ball nose is recognised by itself, anything else becomes a
  profile cutter; "turn it over" and "the axis is on the other side" put it right in the preview), **Duplicate**,
  **Delete**, **Add the usual cutters** (end mills 3–20, V cutters 60/90/120°, ball noses, a chamfer, R3/R6 roundovers,
  an R8 cove) and **Save as DXF…**. Nothing changes until you press **Save**.
- **Edge profiles**: when the library has a fitting chamfer (90°), roundover or cove cutter, the G-code mills the
  part's edge profile itself (the cutter outside the edge, open by its pilot's radius); without one, the warning to cut
  it with a profile cutter stays. In the standard profile the V90 cutter mills the 45° chamfers.

## 6. Common problems

- **A button is grey.** **＋ Add cabinet** is grey when the values cannot make a cabinet: the red line above it
  says why. **✓ Apply changes** needs a cabinet selected in the list (white with a dashed outline means it is
  ready, but the form has no change yet); **Save** needs something in the project; the view buttons need an open
  project. With **Kitchen** chosen, the cabinet buttons wait for **Board furniture**.

  ![A grey button and the reason](guide/en/20_grey_button.png)

- **"Open or create a project first."** Press **New project** or **Open project** on the toolbar.
- **"The project was closed in FreeCAD; open it again."** Press **Open project** and open the project again.
- **"Copies of parts were left outside … (after Undo)."** After FreeCAD's Undo a cabinet's drilled cuts, boards or
  handles can be left outside the cabinet's group (the report view warns "Link(s) … go out of the allowed scope", doors
  lie over each other). Select the cabinet and press **✓ Apply changes**: the copies are removed. Every rebuild of the
  cabinet clears them first too.
- **"The current settings make the hinges meet the shelves (…)."** Press **Quick fix…** beside the warning (see
  "Shelves and uprights" in chapter 3), or move the shelf or change the door's number of hinges on **This part**.
- **"Create the room first (step 2)."** Press **Create the room** in **2. Room and walls**, or use a ready kitchen.
- **The panel does not fit the screen.** Steps open one at a time; scroll inside the panel (the mouse wheel never
  changes a value); drag the panel's edge wider; double-click its title to float it;
  hide steps you do not use (**⚙ ▸ Cabinet form steps**); drag the message box of **Drawings and lists** down.
  The cabinet list and the product tree are a window of their own on the right; close it with **Cabinets and parts**
  on the toolbar. The panel itself can be made as narrow as 370 pixels: the tiles flow onto the next line.
- **"… already exists. Replace it?"** **Yes** writes the new file and keeps the old one with `.bak` at the end;
  **No** changes nothing.

  ![File already exists](guide/en/26_replace_file.png)

- **Menu texts are still in the old language.** The panel changes at once; menu and toolbar texts change after
  FreeCAD is restarted.
- **The render does not start.** Install Blender 4.2 or newer; if Freeniture does not find it, give its path in
  **Render settings…**. A render that takes too long is stopped: try **Draft (fast)**.
- **FreeCAD tests while FreeCAD is open** (developers only): `tools/run_freecad_tests.py` stops with
  "FreeCAD is open". Close FreeCAD first; your own profile is never touched.
- **"The operation failed."** Details are in the Freeniture log file. Save, restart FreeCAD and try again.

---

## 7. Shortcuts and tips

| What | How |
|---|---|
| Undo the last change | **Ctrl+Z** (FreeCAD's **Undo**) |
| Redo | **Ctrl+Y** |
| Undo / redo on the drawing sheets | **Ctrl+Z** / **Ctrl+Y** while the **Drawing sheets** tab is in front |
| Move a view on a drawing sheet | arrow keys (1 mm; **Shift**: 10 mm); **Ctrl+click** chooses more views |
| Confirm a typed number | **Enter** |
| Next field | **Tab** |
| Change a value quickly | hold **+** or **−** |
| Panel or drawings gone | **Freeniture panel** or **Drawings and lists** on the toolbar |
| Cabinet list or product tree gone | **Cabinets and parts** on the toolbar |
| Find any command, output or setting | **Find a command…** (**Ctrl+Shift+P**) |
| Open this guide | **Guide** on the Help toolbar or in the **Freeniture ▸ Help** menu |
| Change one part | click it in 3D (or **Choose a part**) |
| Change several parts at once | hold **Ctrl** and click |
| Press **Add** or **Apply** | **Ctrl+Enter** (the cursor in the panel) |
| Open step 1–9 of the form | **Alt+1** … **Alt+9** |
| The picture tip of a field | **Ctrl+F1** |
| See inside the furniture | **X-Ray** (**X, R**) or **Smart X-Ray** (**X, A**) |
| Select the part behind | **Shift+click** or **Select Through** (**X, S**) |
| See which edges are banded | **Show edge bands** (**X, B**) |
| Open the doors and drawers (view only) | **Open / close** (**X, O**) |
| Show a cabinet's outside sizes | **Cabinet size** (**M, S**) |
| Measure between two points | **Tape measure** (**M, T**); **Esc** or a right click ends it |
| Every shortcut in one list | **⚙ ▸ Keyboard shortcuts** or **Help ▸ Keyboard shortcuts…** |
| Settings, defaults, step order, language | **⚙** on the Help toolbar |
| Larger text | **Text size…** in the **Freeniture ▸ Settings** menu (100, 115 or 130 %) |
| Learn step by step | **Lessons** on the Help toolbar, or **Help ▸ Lessons…** |

- **+** and **−** change sizes in 10 mm steps; type the box for an exact size.
- The form is not the model: only **＋ Add cabinet** and **✓ Apply changes** change the model.
- Your prices and appliance sizes are stored on this computer only; updates never overwrite them.
- Sizes follow the 32 mm system and European hardware; check them against your supplier's catalogue.

---

*The panel pictures are made from the program itself by `tools/guide_screens.py`, so they stay up to date.
The 3D pictures were taken in FreeCAD.*
