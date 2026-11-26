"""The Packing tab of "Drawings and lists" (November 2026): the boards of the project (or of the selected cabinet) in
as few, as small packages as possible (``domain.packing``).

The tab is four panes, two by two (November 2026), everything on one screen. Top left the choices, as four steps
side by side, each a question with large buttons rather than drop-down lists: **what** is packed, **how** (everything
in one box of the least volume, in a number of boxes the user gives, or in packages within the workshop's limits), the
boards packed **together** in a box of their own (chosen in a list), and the **box** (its FEFCO style by pictures, its
flute, how it opens, its codes; the sizes a box maker asks for under "Details"); under them the buttons. Top right the
chosen package in 3D (its layers apart, seen from above or from below) or laid flat as its box blank; bottom left the
packages; bottom right what is in the chosen one. A change of a choice packs again at once. A back larger
than the other boards gets a suggested split; the boxes' board (m² × the price) goes into the cost. A CSV of the
packages and a DXF of every box blank (barcode and QR code on it) go to the outputs folder."""
import csv
from dataclasses import asdict, replace
from typing import Any

from mobilya.domain import carton
from mobilya.domain.cabinet import Cabinet
from mobilya.domain.packing import PackingOptions, pack, pieces_from_cabinet, suggest_back_splits
from mobilya.i18n import tr
from .choice_icons import tiles
from .fields import Segmented
from .form_icons import box_flaps_icon
from .qt import (
    QAbstractItemView, QBoxLayout, QCheckBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QEvent, QFont, QFontMetrics,
    QFormLayout, QGridLayout, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem, QObject, QPushButton, QScrollArea, QSlider,
    QSpinBox, QSplitter, Qt, QTableWidget, QTableWidgetItem, QTabWidget, QTimer, QVBoxLayout, QWidget,
)
from .blank_view import BlankView
from .package_view import PackageView

PREFERENCE = "packing_options"
TOGETHER_PREFERENCE = "packing_together"
LIMITS = (("max_length", "Longest side", 300, 6000, "mm"), ("max_width", "Middle side", 200, 3000, "mm"),
          ("max_height", "Height (stack)", 50, 2000, "mm"), ("max_weight", "Weight", 5, 500, "kg"),
          ("padding", "Padding round it", 0, 100, "mm"))
METHOD_TEXTS = {"single": "One box, the least volume", "count": "In as many boxes as I say",
                "limits": "Within the package limits",
                "weight": "As few boxes as the weight allows"}          # November 2026: each box at most so many kg
CARTON_PREFERENCE = "carton_options"
OPENING_TEXTS = {"auto": "Least board", "top": "On top", "end": "At the end"}
OPENING_TIPS = {"auto": "The box closes on the face that takes the least cardboard.",
                "top": "The box closes on its large face, like a lid.",
                "end": "The box closes on its smallest face: a long box filled from its end."}
CARTON_SIZES = (("thickness", "Cardboard", 0.5, 15, 1), ("glue_flap", "Glue flap", 15, 80, 0),
                ("overlap", "Overlap", 1, 300, 0), ("max_blank", "Longest blank", 0, 6000, 0))
PRICE_KEY = "carton_m2_{flute}"         # the price of a m² of the flute's board, among the hardware prices


SECTION_PREFERENCE = "packing_section"
STEP_MARGINS = 60         # px: the step's margins, the pane's and a scroll bar, beside its two halves


def fit_bold(choices: Segmented) -> None:
    """A chosen segment is written in bold: every button wide enough for its text in bold, so none is clipped."""
    for button in choices.buttons():
        font = QFont(button.font())
        font.setBold(True)
        button.setMinimumWidth(QFontMetrics(font).horizontalAdvance(button.text()) + 22)


class TogetherDialog(QDialog):
    """The project's boards in a list to tick: the ticked ones are packed together, in a box of their own."""

    def __init__(self, pieces: list, taken: set[str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("Boards packed together"))
        self.resize(460, 520)
        layout = QVBoxLayout(self)
        note = QLabel(tr("Tick the boards that go into one box together (e.g. the fronts of a cabinet). Boards "
                         "already in a group are greyed."))
        note.setWordWrap(True)
        layout.addWidget(note)
        self.search = QLineEdit()
        self.search.setObjectName("search")
        self.search.setPlaceholderText(tr("Search a board or a cabinet"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)
        layout.addWidget(self.search)
        self.list = QListWidget()
        cabinet = None
        for piece in pieces:
            if piece.cabinet != cabinet:
                cabinet = piece.cabinet
                head = QListWidgetItem(cabinet)
                head.setFlags(Qt.ItemFlag.ItemIsEnabled)
                font = head.font()
                font.setBold(True)
                head.setFont(font)
                head.setData(Qt.ItemDataRole.UserRole, None)
                self.list.addItem(head)
            item = QListWidgetItem(f"{piece.label}  ({piece.length:.0f} × {piece.width:.0f} × {piece.thickness:g})")
            item.setData(Qt.ItemDataRole.UserRole, piece.id)
            item.setData(Qt.ItemDataRole.UserRole + 1, f"{cabinet} {piece.label}".casefold())
            if piece.id in taken:
                item.setFlags(Qt.ItemFlag.NoItemFlags)
            else:
                item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Unchecked)
            self.list.addItem(item)
        layout.addWidget(self.list, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr("Pack them together"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _filter(self, text: str) -> None:
        wanted = text.strip().casefold()
        for index in range(self.list.count()):
            item = self.list.item(index)
            words = item.data(Qt.ItemDataRole.UserRole + 1)
            item.setHidden(bool(wanted) and words is not None and wanted not in words)

    def chosen(self) -> list[str]:
        return [self.list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.list.count())
                if self.list.item(i).data(Qt.ItemDataRole.UserRole)
                and self.list.item(i).flags() & Qt.ItemFlag.ItemIsUserCheckable
                and self.list.item(i).checkState() == Qt.CheckState.Checked]


class PackingController(QObject):
    def __init__(self, app: Any) -> None:
        super().__init__()
        self.app = app
        self.plan = None
        self.suggested: list = []
        self._again = QTimer(self)
        self._again.setSingleShot(True)
        self._again.setInterval(250)
        self._again.timeout.connect(self._pack_again)
        self.tab = self._build()
        app.tabs.addTab(self.tab, tr("Packing"))

    # ------------------------------------------------------------------ layout
    def _build(self) -> QWidget:
        """Four panes, two by two (November 2026): the choices and the 3D view on top, the packages and what is in
        the chosen one below; the two splitters of a row move together, so the panes stay in two columns."""
        tab = QWidget()
        outer = QVBoxLayout(tab)
        outer.setContentsMargins(6, 6, 6, 6)
        saved = self.app.prefs.get(PREFERENCE, {}) or {}
        defaults = PackingOptions()
        self.sections: dict[str, tuple[QPushButton, QWidget, str]] = {}
        self._halves: list[QBoxLayout] = []          # the steps laid out in two halves, side by side when wide
        self._step_bar = QHBoxLayout()
        self._step_bar.setSpacing(3)
        self._step_bodies = QVBoxLayout()
        self._step_bodies.setContentsMargins(0, 0, 0, 0)
        self._what_card(saved, defaults)
        self._how_card(saved, defaults)
        self._together_card()
        self._box_card()
        top = QSplitter(Qt.Orientation.Horizontal)
        self.choices = self._choices_pane()
        self.choices.installEventFilter(self)
        top.addWidget(self.choices)
        top.addWidget(self._pane(tr("The package"), self._view_pane()))
        bottom = QSplitter(Qt.Orientation.Horizontal)
        bottom.addWidget(self._pane(tr("Packages"), self._packages_pane()))
        bottom.addWidget(self._pane(tr("In the package"), self._contents_pane()))
        for row in (top, bottom):
            row.setChildrenCollapsible(False)
            row.setSizes([500, 500])
        top.splitterMoved.connect(lambda *_: bottom.setSizes(top.sizes()))
        bottom.splitterMoved.connect(lambda *_: top.setSizes(bottom.sizes()))
        self.grid = QSplitter(Qt.Orientation.Vertical)
        self.grid.setChildrenCollapsible(False)
        self.grid.addWidget(top)
        self.grid.addWidget(bottom)
        self.grid.setSizes([520, 480])
        self.rows = (top, bottom)
        outer.addWidget(self.grid, 1)
        for choices in (self.scope, self.method, self.flute, self.opening, self.side):
            fit_bold(choices)
        self._method_changed()
        self._style_changed()
        self.open_section(self.app.prefs.get(SECTION_PREFERENCE, "how") or "how")
        return tab

    def eventFilter(self, watched: Any, event: Any) -> bool:  # noqa: N802 - Qt API
        if watched is getattr(self, "choices", None) and event.type() == QEvent.Type.Resize:
            self.fit_halves()
        return False

    def fit_halves(self) -> None:
        """A step's two halves side by side when the choices pane is wide enough for both, else one under the
        other (a hidden half, the box's details folded away, takes no room)."""
        for halves in self._halves:
            items = [halves.itemAt(i) for i in range(halves.count())]
            widths = [item.minimumSize().width() for item in items if not item.isEmpty()]
            needed = sum(widths) + halves.spacing() * max(len(widths) - 1, 0) + STEP_MARGINS
            wide = self.choices.width() >= needed
            direction = QBoxLayout.Direction.LeftToRight if wide else QBoxLayout.Direction.TopToBottom
            if halves.direction() != direction:
                halves.setDirection(direction)

    def _pane(self, title: str, body: QWidget) -> QWidget:
        """One of the four panes: a white card with its title."""
        pane = QWidget()
        pane.setObjectName("overviewCard")
        pane.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        column = QVBoxLayout(pane)
        column.setContentsMargins(8, 6, 8, 8)
        column.setSpacing(4)
        if title:
            heading = QLabel(title)
            heading.setObjectName("overviewTitle")
            column.addWidget(heading)
        column.addWidget(body, 1)
        return pane

    def _choices_pane(self) -> QWidget:
        """Top left: the four steps side by side (a tab each, saying what it has chosen), the open one under them,
        and the buttons."""
        pane = QWidget()
        pane.setObjectName("overviewCard")
        pane.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        column = QVBoxLayout(pane)
        column.setContentsMargins(8, 8, 8, 8)
        column.setSpacing(0)
        column.addLayout(self._step_bar)
        holder = QWidget()
        holder.setObjectName("stepBody")
        holder.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        holder.setLayout(self._step_bodies)
        scroll = QScrollArea()
        scroll.setObjectName("stepScroll")
        scroll.setWidget(holder)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        column.addWidget(scroll, 1)
        actions = QHBoxLayout()
        actions.setContentsMargins(0, 8, 0, 0)
        self.run_button = QPushButton(tr("Pack the boards"))
        self.run_button.setObjectName("primary")
        self.run_button.clicked.connect(self.run)
        actions.addWidget(self.run_button)
        actions.addStretch(1)
        self.csv_button = QPushButton(tr("Packing list CSV"))
        self.csv_button.clicked.connect(self.export_csv)
        actions.addWidget(self.csv_button)
        self.dxf_button = QPushButton(tr("Box blanks DXF"))
        self.dxf_button.clicked.connect(self.export_dxf)
        actions.addWidget(self.dxf_button)
        column.addLayout(actions)
        pane.setMinimumWidth(380)
        return pane

    def _card(self, key: str, title: str, hint: str = "", short: str = "") -> tuple[QWidget, QVBoxLayout]:
        """A step of the choices: its tab (a button with ``short`` and what it has chosen: opens it, closes the
        others) and its body, with the step's question (``title``) on top."""
        header = QPushButton(short or title)
        header.setObjectName("stepTab")
        header.setCheckable(True)
        header.setToolTip(title)
        header.clicked.connect(lambda _checked, k=key: self.open_section(k))
        self._step_bar.addWidget(header, 1)
        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(12, 10, 12, 10)
        question = QLabel(title)
        question.setObjectName("subhead")
        layout.addWidget(question)
        if hint:
            note = QLabel(hint)
            note.setObjectName("hint")
            note.setWordWrap(True)
            layout.addWidget(note)
        self._step_bodies.addWidget(body)
        self.sections[key] = (header, body, short or title)
        return body, layout

    def open_section(self, key: str) -> None:
        """Open one step, close the others; remembered for the next time (an unknown key opens "how")."""
        if key not in getattr(self, "sections", {}):
            key = "how"
        for name, (header, body, _) in self.sections.items():
            header.setChecked(name == key)
            body.setVisible(name == key)
        self.app.prefs.set(SECTION_PREFERENCE, key)
        self._refresh_titles()

    def section_summary(self, key: str) -> str:
        """What a card has chosen, in a few words (on its heading)."""
        if key == "what":
            return tr("Whole project") if self.scope.currentData() == "project" else tr("Selected cabinet")
        if key == "how":
            method = self.method.currentData()
            if method == "count":
                return tr("{count} boxes", count=self.box_count.value())
            if method == "weight":
                return tr("At most {weight} kg a box", weight=f"{self.box_weight.value():g}")
            return tr("One box") if method == "single" else tr("Package limits")
        if key == "together":
            groups = len(self.together())
            return tr("{count} groups", count=groups) if groups else tr("none")
        text = f"FEFCO {self.style.currentData()} · " + tr("{flute} flute", flute=self.flute.currentData())
        return text + (" · " + tr("codes") if self.codes.isChecked() else "")

    def _refresh_titles(self) -> None:
        """Every step's tab: its name, and under it what it has chosen."""
        for key, (header, _, title) in getattr(self, "sections", {}).items():
            header.setText(title + "\n" + self.section_summary(key))

    def _what_card(self, saved: dict, defaults: PackingOptions) -> QWidget:
        card, layout = self._card("what", tr("1. What is packed?"), short=tr("1. What"))
        self.scope = Segmented()
        self.scope.addItem(tr("Whole project"), "project")
        self.scope.addItem(tr("Selected cabinet"), "selected")
        self.scope.currentIndexChanged.connect(self._changed)
        layout.addWidget(self.scope)
        self.turning = QCheckBox(tr("Boards may be turned"))
        self.turning.setChecked(bool(saved.get("allow_turning", defaults.allow_turning)))
        self.turning.toggled.connect(self._changed)
        layout.addWidget(self.turning)
        return card

    def _how_card(self, saved: dict, defaults: PackingOptions) -> QWidget:
        card, layout = self._card("how", tr("2. How?"), short=tr("2. How"))
        # the method on the left, what it asks for on the right
        sides = QHBoxLayout()
        sides.setSpacing(14)
        layout.addLayout(sides)
        self._halves.append(sides)
        right = QVBoxLayout()
        self.method = tiles("pack_method", tuple((key, tr(text)) for key, text in METHOD_TEXTS.items()), 2,
                            compact=True)       # November 2026: by pictures (ui/choice_icons.py)
        method = saved.get("method") or ("single" if saved.get("single_box", True) else "limits")
        self.method.setCurrentIndex(max(self.method.findData(method), 0))
        self.method.currentIndexChanged.connect(self._method_changed)
        sides.addWidget(self.method, 0, Qt.AlignmentFlag.AlignTop)
        sides.addLayout(right, 1)
        # "In as many boxes as I say": every board shared out to that many boxes, the least volume in all.
        self.count_row = QWidget()
        row = QHBoxLayout(self.count_row)
        row.setContentsMargins(0, 4, 0, 0)
        row.addWidget(QLabel(tr("Number of boxes")))
        self.box_count = QSpinBox()
        self.box_count.setRange(1, 50)
        self.box_count.setValue(int(saved.get("box_count", 2) or 2))
        self.box_count.valueChanged.connect(self._changed)
        row.addWidget(self.box_count)
        row.addStretch(1)
        right.addWidget(self.count_row)
        # November 2026: "As few boxes as the weight allows": each box at most so many kg, no size limit.
        self.weight_row = QWidget()
        row = QHBoxLayout(self.weight_row)
        row.setContentsMargins(0, 4, 0, 0)
        row.addWidget(QLabel(tr("At most a box")))
        self.box_weight = QDoubleSpinBox()
        self.box_weight.setRange(1, 500)
        self.box_weight.setDecimals(0)
        self.box_weight.setSuffix(" kg")
        self.box_weight.setValue(float(saved.get("box_weight", 0) or saved.get("max_weight", defaults.max_weight)))
        self.box_weight.valueChanged.connect(self._changed)
        row.addWidget(self.box_weight)
        row.addStretch(1)
        right.addWidget(self.weight_row)
        # "Within the package limits": the sizes and the weight of a package, cabinets and fronts apart.
        self.limits_box = QWidget()
        grid = QGridLayout(self.limits_box)
        grid.setContentsMargins(0, 4, 0, 0)
        self.limits: dict[str, QDoubleSpinBox] = {}
        for index, (key, label, low, high, unit) in enumerate(LIMITS):
            box = QDoubleSpinBox()
            box.setRange(low, high)
            box.setDecimals(0)
            box.setSuffix(f" {unit}")
            box.setValue(float(saved.get(key, getattr(defaults, key))))
            box.valueChanged.connect(self._changed)
            self.limits[key] = box
            if key == "padding":
                continue
            grid.addWidget(QLabel(tr(label)), index // 2, (index % 2) * 2)      # two pairs a row
            grid.addWidget(box, index // 2, (index % 2) * 2 + 1)
        self.apart = QCheckBox(tr("Each cabinet in its own packages"))
        self.fronts = QCheckBox(tr("Fronts in packages of their own"))
        self.apart.setChecked(bool(saved.get("keep_cabinets_apart", defaults.keep_cabinets_apart)))
        self.fronts.setChecked(bool(saved.get("fronts_apart", defaults.fronts_apart)))
        for offset, box in enumerate((self.apart, self.fronts)):
            box.toggled.connect(self._changed)
            grid.addWidget(box, len(LIMITS) + offset, 0, 1, 4)
        right.addWidget(self.limits_box)
        padding = QHBoxLayout()
        padding.addWidget(QLabel(tr("Padding round it")))
        padding.addWidget(self.limits["padding"])
        padding.addStretch(1)
        right.addLayout(padding)
        right.addStretch(1)
        layout.addStretch(1)
        return card

    def _together_card(self) -> QWidget:
        card, layout = self._card("together", tr("3. Packed together (if you like)"),
                                  tr("Boards you choose go into a box of their own, together."), tr("3. Together"))
        self.groups_box = QWidget()
        self.group_rows = QVBoxLayout(self.groups_box)
        self.group_rows.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.groups_box)
        self.together_button = QPushButton(tr("Choose boards to pack together…"))
        self.together_button.clicked.connect(self.choose_together)
        layout.addWidget(self.together_button)
        self._show_groups()
        layout.addStretch(1)
        return card

    def _box_card(self) -> QWidget:
        card, layout = self._card("box", tr("4. The box"), short=tr("4. Box"))
        sides = QHBoxLayout()
        sides.setSpacing(14)
        layout.addLayout(sides)
        self._halves.append(sides)
        left = QVBoxLayout()
        sides.addLayout(left)
        saved = self.app.prefs.get(CARTON_PREFERENCE, {}) or {}
        defaults = carton.CartonOptions()
        self.style = Segmented()
        for key in carton.STYLES:
            self.style.addIconItem(box_flaps_icon(key), f"FEFCO {key}: {tr(carton.STYLE_NAMES[key])}", key)
            self.style.buttons()[-1].setText(key)
        self.flute = Segmented()
        for name, thickness in carton.FLUTES:
            self.flute.addItem(name, name)
            self.flute.buttons()[-1].setToolTip(tr("{flute} flute ({thickness} mm)", flute=name,
                                                   thickness=f"{thickness:g}"))
        self.opening = tiles("pack_opening", tuple((key, tr(OPENING_TIPS[key])) for key in carton.OPENINGS), 3,
                             compact=True)
        form = QFormLayout()
        form.addRow(tr("Style"), self.style)
        form.addRow(tr("Flute"), self.flute)
        form.addRow(tr("Closes"), self.opening)
        left.addLayout(form)
        for box, key in ((self.style, "style"), (self.flute, "flute"), (self.opening, "opening")):
            box.setCurrentIndex(max(box.findData(saved.get(key, getattr(defaults, key))), 0))
        self.codes = QCheckBox(tr("Barcode and QR code"))
        self.codes.setChecked(bool(saved.get("codes", True)))
        left.addWidget(self.codes)
        # The sizes a box maker asks about, and the price of the board: folded away until wanted.
        self.details_button = QPushButton(tr("Details ▸"))
        self.details_button.setObjectName("link")
        self.details_button.setCheckable(True)
        self.details_button.toggled.connect(self._details_toggled)
        left.addWidget(self.details_button, 0, Qt.AlignmentFlag.AlignLeft)
        left.addStretch(1)
        self.details = QWidget()
        sizes = QFormLayout(self.details)
        sizes.setContentsMargins(0, 0, 0, 0)
        self.carton_sizes: dict[str, QDoubleSpinBox] = {}
        for key, label, low, high, decimals in CARTON_SIZES:
            box = QDoubleSpinBox()
            box.setRange(low, high)
            box.setDecimals(decimals)
            box.setSuffix(" mm")
            if key == "max_blank":
                box.setSpecialValueText(tr("no limit"))
            box.setValue(float(saved.get(key, getattr(defaults, key))))
            box.valueChanged.connect(self._box_changed)
            self.carton_sizes[key] = box
            sizes.addRow(tr(label), box)
        self.price = QDoubleSpinBox()
        self.price.setRange(0, 100000)
        self.price.setDecimals(2)
        self.price.setSpecialValueText(tr("no price"))
        self.price.valueChanged.connect(self._price_changed)
        sizes.addRow(tr("Price of a m²"), self.price)
        self.details.setVisible(False)
        sides.addWidget(self.details, 0, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)  # when asked
        sides.addStretch(1)
        layout.addStretch(1)
        self.flute.currentIndexChanged.connect(self._flute_changed)
        self.style.currentIndexChanged.connect(self._style_changed)
        for box in (self.style, self.flute, self.opening):
            box.currentIndexChanged.connect(self._box_changed)
        self.codes.toggled.connect(self._box_changed)
        self._show_price()
        return card

    def _packages_pane(self) -> QWidget:
        """Bottom left: what the packing came to, the back splits it suggests, and the packages."""
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(0, 0, 0, 0)
        self.summary = QLabel(tr("Press 'Pack the boards'."))
        self.summary.setWordWrap(True)
        outer.addWidget(self.summary)
        # A back larger than the other boards: how to split it for a smaller package, applied with one click.
        self.suggestions = QWidget()
        self.suggestion_rows = QVBoxLayout(self.suggestions)
        self.suggestion_rows.setContentsMargins(0, 0, 0, 0)
        self.suggestions.setVisible(False)
        outer.addWidget(self.suggestions)
        self.packages = QTableWidget(0, 7)
        self.packages.setHorizontalHeaderLabels([tr("Package"), tr("Outer size (mm)"), tr("Weight (kg)"),
                                                 tr("Boards"), tr("Fill"), tr("Cabinets"), tr("Box blank")])
        self.packages.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.packages.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.packages.verticalHeader().setVisible(False)
        self.packages.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.packages.horizontalHeader().setStretchLastSection(True)
        self.packages.currentCellChanged.connect(lambda row, *_: self._show_package(row))
        outer.addWidget(self.packages, 1)
        self.unpacked = QLabel("")
        self.unpacked.setObjectName("warning")
        self.unpacked.setWordWrap(True)
        outer.addWidget(self.unpacked)
        return page

    def _view_pane(self) -> QWidget:
        """Top right: the chosen package in 3D, its layers pulled apart (how to make it, bottom to top), from above or
        below; or laid flat as its box blank."""
        middle = QWidget()
        column = QVBoxLayout(middle)
        column.setContentsMargins(0, 0, 0, 0)
        self.view = PackageView()
        self.view.picked.connect(self.contents_row)
        column.addWidget(self.view, 1)
        row = QHBoxLayout()
        self.side = Segmented()
        self.side.addItem(tr("From above"), False)
        self.side.addItem(tr("From below"), True)
        self.side.currentIndexChanged.connect(lambda *_: self.view.set_flipped(self.side.currentData()))
        row.addWidget(self.side)
        row.addSpacing(10)
        row.addWidget(QLabel(tr("Packed")))
        self.explode = QSlider(Qt.Orientation.Horizontal)
        self.explode.setRange(0, 100)
        self.explode.setValue(60)
        self.explode.valueChanged.connect(lambda value: self.view.set_explode(value / 100))
        row.addWidget(self.explode, 1)
        row.addWidget(QLabel(tr("Layers apart")))
        column.addLayout(row)
        self.views = QTabWidget()
        self.views.addTab(middle, tr("3D"))
        self.blank_view = BlankView()
        self.views.addTab(self.blank_view, tr("Box blank"))
        return self.views

    def _contents_pane(self) -> QWidget:
        """Bottom right: the boards of the chosen package, layer by layer; a row picks the board in the 3D view."""
        self.contents = QTableWidget(0, 6)
        self.contents.setHorizontalHeaderLabels(["#", tr("Layer height (mm)"), tr("Board"), tr("Cabinet"),
                                                 tr("Size (mm)"), tr("Turned")])
        self.contents.verticalHeader().setVisible(False)
        self.contents.currentCellChanged.connect(lambda row, *_: self.view.choose(row))
        self.contents.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.contents.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.contents.horizontalHeader().setStretchLastSection(True)
        return self.contents

    # ------------------------------------------------------------------ choices
    def _changed(self, *_: Any) -> None:
        """A choice changed: packed again in a moment (once it has been packed), the cost with it."""
        self._refresh_titles()
        if self.plan is not None:
            self._again.start()
        else:
            self._cost_changed()

    def _pack_again(self) -> None:
        self.run()

    def _cost_changed(self) -> None:
        if getattr(self.app, "analysis", None) is not None:
            self.app.refresh_cost()

    def _method_changed(self, *_: Any) -> None:
        """Only what the way of packing uses is shown: the number of boxes, or the limits."""
        method = self.method.currentData()
        self.count_row.setVisible(method == "count")
        self.weight_row.setVisible(method == "weight")
        self.limits_box.setVisible(method == "limits")
        self._changed()

    def _details_toggled(self, shown: bool) -> None:
        self.details.setVisible(shown)
        self.fit_halves()
        self.details_button.setText(tr("Details ▾") if shown else tr("Details ▸"))

    def _style_changed(self, *_: Any) -> None:
        self.carton_sizes["overlap"].setEnabled(self.style.currentData() == "0202")

    def _flute_changed(self, *_: Any) -> None:
        self.carton_sizes["thickness"].setValue(carton.flute_thickness(self.flute.currentData()))
        self._show_price()

    def _box_changed(self, *_: Any) -> None:
        self._refresh_titles()
        if self.plan is not None:
            self._fill_packages()
            self._show_package(self.packages.currentRow())
        self._cost_changed()

    def price_key(self) -> str:
        return PRICE_KEY.format(flute=self.flute.currentData())

    def _show_price(self) -> None:
        self.price.blockSignals(True)
        self.price.setValue(float(self.app.catalog.hardware_prices.get(self.price_key(), 0.0) or 0.0))
        self.price.setSuffix(f" {self.app.catalog.currency}")
        self.price.blockSignals(False)

    def _price_changed(self, value: float) -> None:
        """The price of a m² of the flute's board, kept with the other prices (Save prices)."""
        if value > 0:
            self.app.catalog.hardware_prices[self.price_key()] = float(value)
        else:
            self.app.catalog.hardware_prices.pop(self.price_key(), None)
        self.app._catalog_dirty = True
        self._cost_changed()

    # ------------------------------------------------------------------ boards packed together
    def together(self) -> list[list[str]]:
        stored = (self.app.prefs.get(TOGETHER_PREFERENCE, {}) or {}).get(self.app.project_code(), [])
        return [list(group) for group in stored if group]

    def set_together(self, groups: list[list[str]]) -> None:
        everything = dict(self.app.prefs.get(TOGETHER_PREFERENCE, {}) or {})
        everything[self.app.project_code()] = [list(group) for group in groups if group]
        self.app.prefs.set(TOGETHER_PREFERENCE, everything)
        self._show_groups()
        self._changed()

    def add_together(self, ids: list[str]) -> None:
        if len(ids) >= 1:
            self.set_together(self.together() + [list(ids)])

    def choose_together(self) -> None:
        pieces = self.pieces(everything=True)
        if not pieces:
            self.app._message(tr("There are no cabinets to pack yet (or none is selected)."), False)
            return
        taken = {piece_id for group in self.together() for piece_id in group}
        dialog = TogetherDialog(pieces, taken, self.tab)
        if (dialog.exec if hasattr(dialog, "exec") else dialog.exec_)():      # PySide2 has only exec_()
            self.add_together(dialog.chosen())

    def _show_groups(self) -> None:
        while self.group_rows.count():
            item = self.group_rows.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        names = {piece.id: f"{piece.cabinet}: {piece.label}" for piece in self.pieces(everything=True)}
        for index, group in enumerate(self.together()):
            chip = QPushButton(tr("Together {number}: {count} boards  ✕", number=index + 1, count=len(group)),
                               self.groups_box)
            chip.setObjectName("chip")
            chip.setToolTip("\n".join(names.get(piece_id, piece_id) for piece_id in group) + "\n\n" +
                            tr("Click to undo the group."))
            chip.clicked.connect(lambda _=False, i=index: self.set_together(
                [g for k, g in enumerate(self.together()) if k != i]))
            self.group_rows.addWidget(chip)
        self.groups_box.setVisible(bool(self.together()))
        self._refresh_titles()

    # ------------------------------------------------------------------ the box
    def carton_options(self) -> carton.CartonOptions:
        values = {key: box.value() for key, box in self.carton_sizes.items()}
        values.update(style=self.style.currentData(), flute=self.flute.currentData(),
                      opening=self.opening.currentData())
        self.app.prefs.set(CARTON_PREFERENCE, {**values, "codes": self.codes.isChecked()})
        return carton.CartonOptions(**values)

    def blank_of(self, package: Any, options: carton.CartonOptions | None = None) -> Any:
        """The package's box laid flat (its inside the package's outer size); None when the options are wrong."""
        try:
            return carton.blank(package.outer, options or self.carton_options())
        except ValueError:
            return None

    def label_of(self, package: Any, count: int | None = None) -> Any:
        from mobilya.services.carton_dxf import BoxLabel
        count = count or (len(self.plan.packages) if self.plan else 1)
        code = carton.box_id(self.app.project_code(), package.number)
        project = (self.app.project or {}).get("label", "")
        size = "{:.0f} x {:.0f} x {:.0f} mm".format(*package.outer)
        text = carton.qr_text(project, code, package.number, count, package.outer, package.weight, package.cabinets,
                              len(package.placed))
        lines = (tr("Package {number}/{count}", number=package.number, count=count), size,
                 f"{package.weight:.1f} kg", ", ".join(package.cabinets)[:60])
        return BoxLabel(code, text, lines)

    def cost_lines(self) -> list:
        """The cardboard of the boxes as a cost line: the m² of every blank of the whole project's packing (as this
        tab packs it) at the flute's price."""
        from mobilya.services.costing import CostLine
        entries = self.cabinets(everything=True)
        pieces = [p for key, cabinet, name in entries for p in pieces_from_cabinet(cabinet, name, key)]
        if not pieces:
            return []
        try:
            plan = pack(pieces, self.options())
            options = self.carton_options()
            blanks = [carton.blank(package.outer, options) for package in plan.packages]
        except ValueError:
            return []
        if not blanks:
            return []
        self._show_price()
        area = sum(blank.area for blank in blanks)
        price = self.app.catalog.hardware_prices.get(self.price_key()) or None
        description = tr("Cardboard boxes, FEFCO {style}, {flute} flute: {count} boxes", style=options.style,
                         flute=options.flute, count=len(blanks))
        return [CostLine(tr("Packaging"), description, round(area, 3), "m²", price, ("carton", self.price_key()))]

    def export_dxf(self) -> list:
        """Every package's box blank as a DXF in the outputs folder (kutu_acinimlari/<box code>.dxf)."""
        from mobilya.services.carton_dxf import carton_dxf, label_fits
        from mobilya.services.drilling_export import ascii_name
        if self.plan is None:
            self.run()
        if self.plan is None or not self.plan.packages:
            return []
        try:
            options = self.carton_options()
            options.check()
        except ValueError as exc:
            self.app._message(str(exc), False)
            return []
        folder = self.app.settings.output_dir / "kutu_acinimlari"
        folder.mkdir(parents=True, exist_ok=True)
        written, small = [], []
        for package in self.plan.packages:
            item = carton.blank(package.outer, options)
            label = self.label_of(package) if self.codes.isChecked() else None
            if label is not None and label_fits(item, label):
                small.append(label.code)
            width, height = item.size
            notes = (f"FEFCO {item.style} - {options.flute} {options.thickness:g} mm",
                     tr("Inside {length} x {width} x {depth} mm; blank {blank_w} x {blank_h} mm, {area} m2",
                        length=f"{item.inside[0]:.0f}", width=f"{item.inside[1]:.0f}", depth=f"{item.inside[2]:.0f}",
                        blank_w=f"{width:.0f}", blank_h=f"{height:.0f}", area=f"{item.area:.2f}"),
                     tr("CUT: cut, CREASE: crease, PRINT: print. Panels crease to crease: inside + board, depth + 2 "
                        "boards; check the allowances with the box maker before making a die."),
                     *carton.warnings(item, options))
            code = carton.box_id(self.app.project_code(), package.number)
            path = folder / f"{ascii_name(code)}.dxf"
            path.write_text(carton_dxf(item, label, notes), encoding="ascii", errors="replace")
            written.append(path)
        message = tr("{count} box blanks saved: {path}", count=len(written), path=str(folder))
        if small:
            message += " " + tr("The panel is too small for a readable code on: {boxes}.", boxes=", ".join(small))
        self.app._message(message, True)
        return written

    # ------------------------------------------------------------------ packing
    def single_box(self) -> bool:
        return self.method.currentData() == "single"

    def options(self) -> PackingOptions:
        method = self.method.currentData()
        values = {key: box.value() for key, box in self.limits.items()}
        values.update(keep_cabinets_apart=self.apart.isChecked(), fronts_apart=self.fronts.isChecked(),
                      allow_turning=self.turning.isChecked(), single_box=method == "single",
                      box_count=self.box_count.value() if method == "count" else 0,
                      box_weight=self.box_weight.value() if method == "weight" else 0.0)
        self.app.prefs.set(PREFERENCE, {**values, "method": method, "box_count": self.box_count.value(),
                                        "box_weight": self.box_weight.value()})
        return PackingOptions(**values, together=tuple(tuple(group) for group in self.together()))

    def cabinets(self, everything: bool = False) -> list[tuple[str, Cabinet, str]]:
        """(model name, cabinet, name in the plan) of the cabinets packed (``everything``: the whole project's)."""
        models = (self.app.project or {}).get("cabinets", [])
        if self.scope.currentData() == "selected" and not everything:
            models = [m for m in models if m["name"] == self.app.selected]
        found = []
        for model in models:
            try:
                cabinet = Cabinet.of(model["parameters"])
            except (TypeError, ValueError, KeyError):
                continue
            found.append((model["name"], cabinet, model.get("label") or model["name"]))
        return found

    def pieces(self, everything: bool = False) -> list:
        return [piece for key, cabinet, name in self.cabinets(everything)
                for piece in pieces_from_cabinet(cabinet, name, key)]

    def run(self) -> None:
        self._again.stop()
        entries = self.cabinets()
        pieces = [piece for key, cabinet, name in entries for piece in pieces_from_cabinet(cabinet, name, key)]
        self._show_suggestions([])
        if not pieces:
            self.plan = None
            self.packages.setRowCount(0)
            self.contents.setRowCount(0)
            self.view.set_package(None)
            self.blank_view.set_blank(None)
            self.summary.setText(tr("There are no cabinets to pack yet (or none is selected)."))
            self.unpacked.setText("")
            return
        options = self.options()
        self.plan = pack(pieces, options)
        self._show_suggestions(suggest_back_splits(entries, options))
        self.summary.setText("\n".join(self.plan.summary()))
        self._fill_packages()
        self.unpacked.setText("\n".join(f"⚠ {piece.label} ({piece.cabinet}): {reason}"
                                        for piece, reason in self.plan.unpacked))
        if self.plan.packages:
            self.packages.selectRow(0)
            self._show_package(0)
        self._cost_changed()

    def _fill_packages(self) -> None:
        self.packages.setRowCount(len(self.plan.packages))
        options = self.carton_options()
        for row, package in enumerate(self.plan.packages):
            length, width, height = package.outer
            item = self.blank_of(package, options)
            blank = f"{item.size[0]:.0f} × {item.size[1]:.0f} ({item.area:.2f} m²)" if item else ""
            cells = (str(package.number), f"{length:.0f} × {width:.0f} × {height:.0f}", f"{package.weight:.1f}",
                     str(len(package.placed)), f"{package.fill * 100:.0f} %", ", ".join(package.cabinets), blank)
            for column, text in enumerate(cells):
                self.packages.setItem(row, column, QTableWidgetItem(text))

    def _show_package(self, row: int) -> None:
        if self.plan is None or not 0 <= row < len(self.plan.packages):
            self.contents.setRowCount(0)
            self.view.set_package(None)
            self.blank_view.set_blank(None)
            return
        self.view.set_package(self.plan.packages[row])
        self._show_blank(self.plan.packages[row])
        placed = self.plan.packages[row].placed
        self.contents.setRowCount(len(placed))
        for index, item in enumerate(placed):
            size = " × ".join(f"{v:.0f}" for v in item.size)
            cells = (str(index + 1), f"{item.z:.0f}", item.piece.label, item.piece.cabinet, size,
                     tr("yes") if item.turned else "")
            for column, text in enumerate(cells):
                self.contents.setItem(index, column, QTableWidgetItem(text))

    def _show_suggestions(self, suggestions: list) -> None:
        """A row for each back worth splitting: what it saves, and a button that splits it so."""
        self.suggested = list(suggestions)
        while self.suggestion_rows.count():
            item = self.suggestion_rows.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        for suggestion in self.suggested:
            row = QWidget(self.suggestions)
            line = QHBoxLayout(row)
            line.setContentsMargins(0, 0, 0, 0)
            text = QLabel("\U0001F4A1 " + suggestion.text(), row)
            text.setObjectName("helpBox")
            text.setWordWrap(True)
            line.addWidget(text, 1)
            button = QPushButton(tr("Split the back so"), row)
            button.clicked.connect(lambda _=False, s=suggestion: self.apply(s))
            line.addWidget(button)
            self.suggestion_rows.addWidget(row)
        self.suggestions.setVisible(bool(self.suggested))

    def apply(self, suggestion: Any) -> bool:
        """A suggested back split into the cabinet (one model change, one Undo step), then packed again."""
        if self.app.form_is_dirty():
            self.app._message(tr("Apply or undo the form changes first, then change the part."), False)
            return False
        model = next((m for m in (self.app.project or {}).get("cabinets", []) if m["name"] == suggestion.key), None)
        if model is None:
            return False
        try:
            spec = replace(Cabinet.of(model["parameters"]), **dict(suggestion.values))
        except (TypeError, ValueError) as exc:
            self.app._message(str(exc), False)
            return False
        ok = self.app._dispatch("units_change", {**self.app._context(), "title": "Split the back",
                                                 "units": [{"name": model["name"], "spec": asdict(spec)}]})
        if ok:
            self.run()
        return ok

    def _show_blank(self, package: Any) -> None:
        from mobilya.services.carton_dxf import _layout
        options = self.carton_options()
        item = self.blank_of(package, options)
        if item is None:
            self.blank_view.set_blank(None)
            return
        frame = _layout(item, self.label_of(package))[0][0]["frame"] if self.codes.isChecked() else None
        width, height = item.size
        caption = tr("FEFCO {style}: blank {width} × {height} mm, {area} m², box inside {inside} mm", style=item.style,
                     width=f"{width:.0f}", height=f"{height:.0f}", area=f"{item.area:.2f}",
                     inside=" × ".join(f"{v:.0f}" for v in item.inside))
        warning = carton.warnings(item, options)
        self.blank_view.set_blank(item, frame, caption + ("  ⚠ " + warning[0] if warning else ""))

    def contents_row(self, index: int) -> None:
        """A board clicked in the 3D view: its row in the list."""
        self.contents.selectRow(index)

    def export_csv(self) -> None:
        """Every board of every package as a row (package, its size and weight, the board, its place)."""
        if self.plan is None:
            self.run()
        if self.plan is None:
            return
        path = self.app.settings.output_dir / "paketleme.csv"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle, delimiter=";")
            writer.writerow([tr("Package"), tr("Outer size (mm)"), tr("Weight (kg)"), tr("Board"), tr("Cabinet"),
                             tr("Size (mm)"), "X", "Y", "Z", tr("Turned")])
            for package in self.plan.packages:
                outer = " × ".join(f"{v:.0f}" for v in package.outer)
                for item in package.placed:
                    writer.writerow([package.number, outer, f"{package.weight:.1f}", item.piece.label,
                                     item.piece.cabinet, " × ".join(f"{v:.0f}" for v in item.size),
                                     f"{item.x:.0f}", f"{item.y:.0f}", f"{item.z:.0f}",
                                     tr("yes") if item.turned else ""])
        self.app._message(tr("Packing list saved: {path}", path=str(path)), True)


__all__ = ["PackingController", "PREFERENCE", "TogetherDialog"]
