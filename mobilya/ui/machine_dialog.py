"""The machine profile dialog (stage E3): how the CNC files are placed, named and cut.

Beginners keep the defaults (the files of the earlier stages); experts set the origin corner,
mirroring, units, layer names, the G-code dialect, safety heights, the tool table with speeds and
feeds and a feed percentage per material. The profile is saved for this user (preferences.json).
E++: the FANUC-style ISO dialect, how router sheets are nested, the axis parts are turned over
about for their second side, and the "Horizontal unit" tab (its drills, directions and reach).
Stage M: the "Machine makers' formats" tab: woodWOP MPR (Homag), EXPERIMENTAL, with its router tool number.
"""
from dataclasses import replace
from typing import Any

from mobilya import i18n
from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.services.machining import (
    DEFAULT_LAYERS, DEFAULT_PROFILE, FLIP_AXES, HEAD_DIRECTIONS, ORIGINS, ROUTER_NESTING, SHEET_HOLDS, UNITS,
    HorizontalDrill, MachineProfile, Tool, layer_names,
)
from mobilya.ui.fields import NoWheelCombo, NumberBox
from mobilya.ui.qt import (
    QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox,
    QPushButton, Qt, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget,
)

TOOL_COLUMNS = ("T", "Type", "Ø mm", "rpm", "Feed mm/min", "Plunge mm/min", "Step-down / peck mm", "V angle °")
# E++ the horizontal unit's table; "Points" lists the directions: X+, X-, Y+, Y- (several = an angle head).
HORIZONTAL_COLUMNS = ("T", "Ø mm", "rpm", "Into the edge mm/min", "Down mm/min", "Peck mm", "Reach mm", "Points")


def origin_names() -> dict[str, str]:
    return {"bottom_left": tr("lower left"), "top_left": tr("upper left"), "bottom_right": tr("lower right"),
            "top_right": tr("upper right")}


def load_profile(prefs: Any) -> MachineProfile:
    data = prefs.get("machine_profile", {})
    if not data:
        return DEFAULT_PROFILE
    try:
        return MachineProfile.from_json(data)
    except FurnitureError:
        return DEFAULT_PROFILE


class MachineDialog(QDialog):
    def __init__(self, profile: MachineProfile, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle(tr("Machine profile"))
        self.resize(760, 560)
        self.profile = profile
        layout = QVBoxLayout(self)
        hint = QLabel(tr("Leave the defaults if you are not sure: the DXF files then stay as they were. Change only "
                         "what your machine or CAM program asks for, then dry-run every G-code program first."))
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        tabs = QTabWidget()
        tabs.addTab(self._placement_tab(), tr("Placement"))
        tabs.addTab(self._gcode_tab(), tr("G-code"))
        tabs.addTab(self._sheets_tab(), tr("Sheets"))
        tabs.addTab(self._edge_tab(), tr("Edge clamp"))
        tabs.addTab(self._horizontal_tab(), tr("Horizontal unit"))
        tabs.addTab(self._vendor_tab(), tr("Machine makers' formats"))
        tabs.addTab(self._tools_tab(), tr("Tools"))
        tabs.addTab(self._layers_tab(), tr("DXF layers"))
        layout.addWidget(tabs, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr("Save"))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("Cancel"))
        reset = buttons.addButton(tr("Defaults"), QDialogButtonBox.ButtonRole.ResetRole)
        reset.clicked.connect(lambda: self.show_profile(DEFAULT_PROFILE))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.show_profile(profile)

    # -------------------------------------------------------------- tabs
    def _placement_tab(self) -> QWidget:
        page = QWidget()
        form = QFormLayout(page)
        self.name_input = QLineEdit()
        form.addRow(tr("Profile name"), self.name_input)
        self.origin = NoWheelCombo()
        for key in ORIGINS:
            self.origin.addItem(origin_names()[key], key)
        self.origin.setToolTip(tr("The panel corner where the machine's X0 Y0 is; the face is seen from above."))
        form.addRow(tr("Origin corner"), self.origin)
        self.mirror = QCheckBox(tr("Mirror the face left-right (for machines that see it from behind)"))
        form.addRow("", self.mirror)
        self.long_x = QCheckBox(tr("Turn the face so its long side runs along X"))
        form.addRow("", self.long_x)
        self.units = NoWheelCombo()
        for key in UNITS:
            self.units.addItem(tr("millimetres") if key == "mm" else tr("inches"), key)
        form.addRow(tr("Units"), self.units)
        return page

    def _gcode_tab(self) -> QWidget:
        page = QWidget()
        form = QFormLayout(page)
        self.dialect = NoWheelCombo()
        self.dialect.addItem("GRBL 1.1", "grbl")
        self.dialect.addItem("LinuxCNC / Mach3", "linuxcnc")
        self.dialect.addItem(tr("ISO, FANUC style"), "fanuc")
        self.dialect.setToolTip(tr("GRBL: canned cycles written out, tool changes as pauses (M0). LinuxCNC/Mach: "
                                   "G81/G83 drilling cycles and T… M6 tool changes. ISO, FANUC style: % and an O "
                                   "number, a decimal point in every number, T… M06 and G43 Z… H…, dwell in "
                                   "milliseconds."))
        form.addRow(tr("Controller"), self.dialect)
        self.z_zero = NoWheelCombo()
        self.z_zero.addItem(tr("top of the panel"), "top")
        self.z_zero.addItem(tr("machine table (spoilboard)"), "table")
        form.addRow(tr("Z0 is on the"), self.z_zero)
        self.safe_z = NumberBox(1, 100, 1, 1, " mm")
        self.safe_z.setToolTip(tr("Every rapid move over the panel happens at least this high above it."))
        form.addRow(tr("Safe height"), self.safe_z)
        self.overcut = NumberBox(0, 3, 0.1, 1, " mm")
        form.addRow(tr("Through cuts go below the panel by"), self.overcut)
        self.dwell = NumberBox(0, 20, 0.5, 1, " s")
        form.addRow(tr("Wait for the spindle"), self.dwell)
        self.rapid_feed = NumberBox(100, 100000, 500, 0, " mm/min")
        self.rapid_feed.setToolTip(tr("Only for the time estimate: how fast the machine makes rapid moves."))
        form.addRow(tr("Rapid speed"), self.rapid_feed)
        self.tool_change_time = NumberBox(0, 3600, 5, 0, " s")
        self.tool_change_time.setToolTip(tr("Only for the time estimate: a change by hand takes longer than an "
                                            "automatic one."))
        form.addRow(tr("Time per tool change"), self.tool_change_time)
        self.contour = QCheckBox(tr("Cut the panel out along its outline (saw size, holding tabs)"))
        self.contour.toggled.connect(self._contour_toggled)
        form.addRow("", self.contour)
        self.tab_width = NumberBox(0, 50, 1, 1, " mm")
        self.tab_height = NumberBox(0, 10, 0.5, 1, " mm")
        self.tab_labels = (QLabel(tr("Tab width")), QLabel(tr("Tab height")))
        form.addRow(self.tab_labels[0], self.tab_width)
        form.addRow(self.tab_labels[1], self.tab_height)
        return page

    def _sheets_tab(self) -> QWidget:
        """E+: how the sheet programs hold the parts and space them."""
        page = QWidget()
        form = QFormLayout(page)
        hint = QLabel(tr("Sheet programs drill and groove every part on a sheet, then cut the parts out: small parts "
                         "first, the largest last. Tabs work on any table; the onion skin needs a vacuum table."))
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        form.addRow(hint)
        self.sheet_hold = NoWheelCombo()
        names = {"tabs": tr("tabs (small bridges; break the parts out)"),
                 "onion": tr("onion skin (thin layer, cut through by a last pass)")}
        for key in SHEET_HOLDS:
            self.sheet_hold.addItem(names[key], key)
        form.addRow(tr("Hold the parts with"), self.sheet_hold)
        self.skin = NumberBox(0.1, 2, 0.1, 1, " mm")
        self.skin.setToolTip(tr("What is left under the parts until the last pass (onion skin)."))
        form.addRow(tr("Onion skin"), self.skin)
        self.part_gap = NumberBox(0, 20, 0.5, 1, " mm")
        self.part_gap.setToolTip(tr("Space between parts on top of the outline endmill's diameter; the sheets are "
                                    "planned again when the saw plan is tighter."))
        form.addRow(tr("Extra gap between parts"), self.part_gap)
        form.addRow("", QLabel(tr("Tab width and height: see the G-code tab.")))
        self.router_nesting = NoWheelCombo()
        names = {"saw": tr("in saw cuts, like the sheet plan"),
                 "free": tr("freely: small parts between large ones and in worktop cut-outs")}
        for key in ROUTER_NESTING:
            self.router_nesting.addItem(names[key], key)
        self.router_nesting.setToolTip(tr("A router needs no straight through-cuts, so it can nest the parts more "
                                          "tightly. The sheet plan in the report stays in saw cuts."))
        form.addRow(tr("Nest the router sheets"), self.router_nesting)
        self.flip_axis = NoWheelCombo()
        names = {"x": tr("about X: the front edge goes to the back"), "y": tr("about Y: the left edge goes to the right")}
        for key in FLIP_AXES:
            self.flip_axis.addItem(names[key], key)
        self.flip_axis.setToolTip(tr("Second sides: how the part is turned over after the sheet program. Then push "
                                     "its corner at the origin against the stops."))
        form.addRow(tr("Turn parts over"), self.flip_axis)
        return page

    def _horizontal_tab(self) -> QWidget:
        """E++: the horizontal drilling unit the horizontal drilling programs are written for."""
        page = QWidget()
        layout = QVBoxLayout(page)
        hint = QLabel(tr("The panel lies flat with the face named in the program up, placed like that face's own "
                         "program. Each drill lies along X or Y; its TIP is the controlled point (set its offsets in "
                         "the tool table). \"X+\" means the drill moves towards +X while drilling, so it drills the "
                         "edge facing −X. Several directions = an angle head turned by hand (the program stops). "
                         "Reach: how far the tip stands out of the unit."))
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.horizontal = QTableWidget(0, len(HORIZONTAL_COLUMNS))
        self.horizontal.setHorizontalHeaderLabels(["T"] + [tr(c) for c in HORIZONTAL_COLUMNS[1:]])
        self.horizontal.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.horizontal.verticalHeader().setVisible(False)
        layout.addWidget(self.horizontal, 1)
        row = QHBoxLayout()
        add = QPushButton(tr("Add drill"))
        add.clicked.connect(lambda: self._add_horizontal(HorizontalDrill(self._next_number(), 8.0, 6000, 1000.0, 500.0,
                                                                         0.0, ("X+",), 40.0)))
        remove = QPushButton(tr("Remove drill"))
        remove.clicked.connect(lambda: self.horizontal.removeRow(self.horizontal.currentRow())
                               if self.horizontal.currentRow() >= 0 else None)
        row.addWidget(add)
        row.addWidget(remove)
        row.addStretch()
        layout.addLayout(row)
        form = QFormLayout()
        self.horizontal_clearance = NumberBox(1, 50, 1, 1, " mm")
        self.horizontal_clearance.setToolTip(tr("Where every hole starts: this far outside the edge, then down beside "
                                                "the panel."))
        form.addRow(tr("Start outside the edge"), self.horizontal_clearance)
        self.horizontal_low = NumberBox(0, 200, 1, 1, " mm")
        self.horizontal_low.setToolTip(tr("How far the unit's body reaches below the drill axis. Moves over the panel "
                                          "stay this much higher; holes too close to the table are refused. 0 = "
                                          "nothing below the drill (e.g. the panel lies raised on pods)."))
        form.addRow(tr("Unit below the drill"), self.horizontal_low)
        layout.addLayout(form)
        return page

    def _vendor_tab(self) -> QWidget:
        """Stage M: programs in a machine maker's own format (woodWOP MPR for Homag), EXPERIMENTAL."""
        page = QWidget()
        form = QFormLayout(page)
        warning = QLabel(tr("Experimental — do not use for production before it has been tried on the machine"))
        warning.setObjectName("warning")
        warning.setWordWrap(True)
        form.addRow(warning)
        hint = QLabel(tr("woodWOP MPR (Homag): one program per panel side. Side 1 has the face with the most work up "
                         "and every edge hole; side 2 is the other face after turning the part over as set in Sheets ▸ "
                         "Turn parts over. X along the length, Y along the width, Z0 = the underside. Open every file in "
                         "woodWOP, compare it with the drilling plan and run it in the air or on a scrap board first."))
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        form.addRow(hint)
        self.mpr_tool = NumberBox(1, 99999, 1, 0, "")
        self.mpr_tool.setToolTip(tr("The router's number in your woodWOP tool table, for grooves, pockets and worktop "
                                    "cut-outs (T_ and TNO in the MPR file)."))
        form.addRow(tr("woodWOP router tool number"), self.mpr_tool)
        missing = QLabel(tr("Biesse CIX and SCM Xilog are not written yet: their public descriptions do not say enough "
                            "(which face is which, the reference corner). A program exported from such a machine would "
                            "make it possible."))
        missing.setObjectName("hint")
        missing.setWordWrap(True)
        form.addRow(missing)
        return page

    def _edge_tab(self) -> QWidget:
        """E+: the vertical clamp the edge programs are written for."""
        page = QWidget()
        form = QFormLayout(page)
        hint = QLabel(tr("Edge programs drill the holes in panel edges from above. Fix a straight fence along X with "
                         "an end stop at its left end. Stand the panel on edge, the edge to drill on top; put the face "
                         "named in the program against the fence and the end named there against the stop. Set Z0 "
                         "on top of the edge. X0 is the stop, Y0 the fence."))
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        form.addRow(hint)
        self.edge_x = NumberBox(-5000, 5000, 1, 1, " mm")
        self.edge_y = NumberBox(-5000, 5000, 1, 1, " mm")
        for box in (self.edge_x, self.edge_y):
            box.setToolTip(tr("Leave 0 when you set the work zero on the stop and the fence. Enter where they are "
                              "when the clamp is fixed on the table and the work zero stays elsewhere."))
        form.addRow(tr("End stop at X"), self.edge_x)
        form.addRow(tr("Fence at Y"), self.edge_y)
        return page

    def _tools_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        hint = QLabel(tr("Holes get the drill of their diameter; holes without one, grooves, pockets and the outline "
                         "are milled with the largest endmill that fits. The values are starting points for "
                         "chipboard/MDF: check them against your tools.") + " " +
                      tr("Formniture door designs take the V cutter of their angle and the ball nose of their "
                         "diameter from this table."))
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.tools = QTableWidget(0, len(TOOL_COLUMNS))
        self.tools.setHorizontalHeaderLabels(["T"] + [tr(c) for c in TOOL_COLUMNS[1:]])
        self.tools.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.tools.verticalHeader().setVisible(False)
        layout.addWidget(self.tools, 2)
        row = QHBoxLayout()
        self.cutters_button = QPushButton(tr("Cutter Manager…"))
        self.cutters_button.setObjectName("primary")
        self.cutters_button.setToolTip(tr("Every cutter with its picture: V cutters, ball noses, edge cutters, "
                                          "profile cutters from a DXF"))
        self.cutters_button.clicked.connect(self.open_cutters)
        row.addWidget(self.cutters_button)
        add = QPushButton(tr("Add tool"))
        add.clicked.connect(lambda: self._add_tool(Tool(self._next_number(), "drill", 5.0, 6000, 0.0, 1000.0, 0.0)))
        remove = QPushButton(tr("Remove tool"))
        remove.clicked.connect(lambda: self.tools.removeRow(self.tools.currentRow()) if self.tools.currentRow() >= 0
                               else None)
        row.addWidget(add)
        row.addWidget(remove)
        row.addStretch()
        layout.addLayout(row)
        layout.addWidget(QLabel(tr("Feed per material (100 % = the tool's feed; * = every other material)")))
        self.feeds = QTableWidget(0, 2)
        self.feeds.setHorizontalHeaderLabels([tr("Material"), tr("Feed %")])
        self.feeds.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.feeds.verticalHeader().setVisible(False)
        layout.addWidget(self.feeds, 1)
        add_feed = QPushButton(tr("Add material"))
        add_feed.clicked.connect(lambda: self._add_feed("", 100.0))
        layout.addWidget(add_feed)
        return page

    def _layers_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        hint = QLabel(tr("{d} is replaced by the diameter, {w} by the width and {z} by the depth (mm)."))
        hint.setObjectName("hint")
        layout.addWidget(hint)
        self.layers = QTableWidget(len(DEFAULT_LAYERS), 2)
        self.layers.setHorizontalHeaderLabels([tr("What"), tr("Layer name")])
        self.layers.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.layers.verticalHeader().setVisible(False)
        names = layer_names()
        for index, key in enumerate(DEFAULT_LAYERS):
            item = QTableWidgetItem(names[key])
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            item.setData(Qt.ItemDataRole.UserRole, key)
            self.layers.setItem(index, 0, item)
        layout.addWidget(self.layers)
        return page

    # -------------------------------------------------------------- values
    def _next_number(self) -> int:
        numbers = [int(table.item(r, 0).text()) for table in (self.tools, self.horizontal)
                   for r in range(table.rowCount()) if table.item(r, 0) and table.item(r, 0).text().isdigit()]
        return max(numbers, default=0) + 1

    def _add_horizontal(self, drill: HorizontalDrill) -> None:
        row = self.horizontal.rowCount()
        self.horizontal.insertRow(row)
        for column, value in enumerate((drill.number, drill.diameter, drill.rpm, drill.feed, drill.plunge,
                                        drill.stepdown, drill.reach)):
            self.horizontal.setItem(row, column, QTableWidgetItem(i18n.number(value)))
        self.horizontal.setItem(row, 7, QTableWidgetItem(" ".join(drill.directions)))

    def _add_tool(self, tool: Tool) -> None:
        row = self.tools.rowCount()
        self.tools.insertRow(row)
        from mobilya.services.cutters import kind_text
        from mobilya.ui.cutter_preview import cutter_icon
        kind = NoWheelCombo()
        for key in ("endmill", "drill", "vbit", "ballnose", "chamfer", "roundover", "cove", "profile"):
            kind.addItem(kind_text(key) if key not in ("endmill", "drill") else tr(key), key)
        kind.setCurrentIndex(max(0, kind.findData(tool.kind)))
        self.tools.setCellWidget(row, 1, kind)
        for column, value in ((0, tool.number), (2, tool.diameter), (3, tool.rpm), (4, tool.feed), (5, tool.plunge),
                              (6, tool.stepdown), (7, tool.angle)):
            self.tools.setItem(row, column, QTableWidgetItem(i18n.number(value)))
        first = self.tools.item(row, 0)
        first.setData(Qt.ItemDataRole.UserRole, tool)          # the cutter's other values (name, edge…) stay
        first.setIcon(cutter_icon(tool, 22))
        if tool.name:
            first.setToolTip(tool.name)

    def open_cutters(self) -> bool:
        """The Cutter Manager on the tools as they are in the table; its result comes back into the table."""
        from mobilya.ui.tool_manager import edit_cutters
        try:
            current = replace(self.profile, tools=self.collect().tools)
        except FurnitureError as exc:
            QMessageBox.warning(self, tr("Machine profile"), str(exc))
            return False
        changed = edit_cutters(current, self)
        if changed is None:
            return False
        self.tools.setRowCount(0)
        for tool in changed.tools:
            self._add_tool(tool)
        return True

    def _add_feed(self, material: str, value: float) -> None:
        row = self.feeds.rowCount()
        self.feeds.insertRow(row)
        self.feeds.setItem(row, 0, QTableWidgetItem(material))
        self.feeds.setItem(row, 1, QTableWidgetItem(i18n.number(value)))

    def _contour_toggled(self, on: bool) -> None:
        for widget in (self.tab_width, self.tab_height, *self.tab_labels):
            widget.setEnabled(on)

    def show_profile(self, profile: MachineProfile) -> None:
        # The built-in profile keeps its English name in files and G-code; the dialog shows it translated.
        self.name_input.setText(tr("Standard") if profile.name == DEFAULT_PROFILE.name else profile.name)
        self.origin.setCurrentIndex(self.origin.findData(profile.origin))
        self.mirror.setChecked(profile.mirror)
        self.long_x.setChecked(profile.long_x)
        self.units.setCurrentIndex(self.units.findData(profile.units))
        self.dialect.setCurrentIndex(self.dialect.findData(profile.dialect))
        self.z_zero.setCurrentIndex(self.z_zero.findData(profile.z_zero))
        self.safe_z.setValue(profile.safe_z)
        self.overcut.setValue(profile.overcut)
        self.dwell.setValue(profile.dwell)
        self.contour.setChecked(profile.contour)
        self._contour_toggled(profile.contour)
        self.tab_width.setValue(profile.tab_width)
        self.tab_height.setValue(profile.tab_height)
        self.sheet_hold.setCurrentIndex(self.sheet_hold.findData(profile.sheet_hold))
        self.skin.setValue(profile.skin)
        self.part_gap.setValue(profile.part_gap)
        self.edge_x.setValue(profile.edge_x)
        self.edge_y.setValue(profile.edge_y)
        self.router_nesting.setCurrentIndex(self.router_nesting.findData(profile.router_nesting))
        self.flip_axis.setCurrentIndex(self.flip_axis.findData(profile.flip_axis))
        self.horizontal.setRowCount(0)
        for drill in profile.horizontal:
            self._add_horizontal(drill)
        self.horizontal_clearance.setValue(profile.horizontal_clearance)
        self.horizontal_low.setValue(profile.horizontal_low)
        self.mpr_tool.setValue(profile.mpr_tool)
        self.rapid_feed.setValue(profile.rapid_feed)
        self.tool_change_time.setValue(profile.tool_change_time)
        self.tools.setRowCount(0)
        for tool in profile.tools:
            self._add_tool(tool)
        self.feeds.setRowCount(0)
        for material, value in profile.material_feed.items():
            self._add_feed(material, value)
        for row in range(self.layers.rowCount()):
            key = self.layers.item(row, 0).data(Qt.ItemDataRole.UserRole)
            self.layers.setItem(row, 1, QTableWidgetItem(profile.layers.get(key, DEFAULT_LAYERS[key])))

    def _number(self, table: QTableWidget, row: int, column: int) -> float:
        item = table.item(row, column)
        text = (item.text() if item else "").strip().replace(",", ".")
        try:
            return float(text)
        except ValueError as exc:
            raise FurnitureError(tr("Row {row}: a number is needed.", row=row + 1)) from exc

    def _directions(self, row: int) -> tuple[str, ...]:
        item = self.horizontal.item(row, 7)
        text = (item.text() if item else "").upper().replace(",", " ").replace("−", "-").replace(";", " ")
        found = tuple(word for word in text.split() if word)
        if not found or any(word not in HEAD_DIRECTIONS for word in found):
            raise FurnitureError(tr("Row {row}: the drill points X+, X-, Y+ or Y- (several with spaces).", row=row + 1))
        return found

    def collect(self) -> MachineProfile:
        horizontal = tuple(
            HorizontalDrill(int(self._number(self.horizontal, row, 0)), self._number(self.horizontal, row, 1),
                            int(self._number(self.horizontal, row, 2)), self._number(self.horizontal, row, 3),
                            self._number(self.horizontal, row, 4), self._number(self.horizontal, row, 5),
                            self._directions(row), self._number(self.horizontal, row, 6))
            for row in range(self.horizontal.rowCount()))
        tools = []
        for row in range(self.tools.rowCount()):
            kind = self.tools.cellWidget(row, 1).currentData()
            angle = self._number(self.tools, row, 7) if kind in ("vbit", "chamfer") else 0.0
            values = dict(number=int(self._number(self.tools, row, 0)), kind=kind,
                          diameter=self._number(self.tools, row, 2), rpm=int(self._number(self.tools, row, 3)),
                          feed=self._number(self.tools, row, 4), plunge=self._number(self.tools, row, 5),
                          stepdown=self._number(self.tools, row, 6), angle=angle)
            kept = self.tools.item(row, 0).data(Qt.ItemDataRole.UserRole) if self.tools.item(row, 0) else None
            tools.append(replace(kept, **values) if isinstance(kept, Tool) else Tool(**values))
        feeds = {}
        for row in range(self.feeds.rowCount()):
            name = (self.feeds.item(row, 0).text() if self.feeds.item(row, 0) else "").strip()
            if name:
                feeds[name] = self._number(self.feeds, row, 1)
        layers = {}
        for row in range(self.layers.rowCount()):
            name = self.layers.item(row, 1)
            layers[self.layers.item(row, 0).data(Qt.ItemDataRole.UserRole)] = name.text().strip() if name else ""
        name = self.name_input.text().strip()
        if name in ("", tr("Standard")):
            name = DEFAULT_PROFILE.name
        return replace(DEFAULT_PROFILE, name=name,
                       units=self.units.currentData(), origin=self.origin.currentData(), mirror=self.mirror.isChecked(),
                       long_x=self.long_x.isChecked(), layers=layers, dialect=self.dialect.currentData(),
                       safe_z=self.safe_z.value(), z_zero=self.z_zero.currentData(), overcut=self.overcut.value(),
                       contour=self.contour.isChecked(), tab_width=self.tab_width.value(),
                       tab_height=self.tab_height.value(), dwell=self.dwell.value(), tools=tuple(tools),
                       material_feed=feeds or {"*": 100.0}, sheet_hold=self.sheet_hold.currentData(),
                       skin=self.skin.value(), part_gap=self.part_gap.value(), edge_x=self.edge_x.value(),
                       edge_y=self.edge_y.value(), rapid_feed=self.rapid_feed.value(),
                       tool_change_time=self.tool_change_time.value(), horizontal=horizontal,
                       horizontal_clearance=self.horizontal_clearance.value(),
                       horizontal_low=self.horizontal_low.value(), flip_axis=self.flip_axis.currentData(),
                       router_nesting=self.router_nesting.currentData(), mpr_tool=int(round(self.mpr_tool.value()))).check()

    def accept(self) -> None:
        try:
            self.profile = self.collect()
        except FurnitureError as exc:
            QMessageBox.warning(self, tr("Machine profile"), str(exc))
            return
        super().accept()
