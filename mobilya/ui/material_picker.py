"""The material picker (November 2026): one list of every material, with its colour, to give a part, several parts or
a cabinet a material.

The list is searchable (a word anywhere in the name or the type; Turkish letters or not) and grouped: the materials
used recently first, then those of this project, those the board stock holds, the workshop's own materials and the
decor colours (by board type and colour, December 2026). Each line shows the colour (the decor photo when it has been fetched), the name, the thicknesses it
comes in and what the rack holds. A name that is not in the list can still be typed: "Use … as a new material". The
value kept on the cabinet stays the material's name, as before.

``MaterialPicker`` is the list itself (on "This part" and in the dialogs), ``PickerDialog`` a window round it (the
cabinet form's "Choose…" buttons, the material management's "Replace with…"), ``MaterialSource`` what the panel
offers (the catalogue, the stock, the project and the recent names) and ``entries`` the pure ordering.
"""
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from mobilya import i18n
from mobilya.domain.material_names import shown as material_label, typed as material_typed
from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.ui.qt import (
    QAbstractItemView, QColor, QComboBox, QDialog, QDialogButtonBox, QFont, QHBoxLayout, QIcon, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QPainter, QPen, QPixmap, QRect, QSize, QStyle, QStyledItemDelegate, Qt,
    QVBoxLayout, QWidget, Signal,
)

PREFERENCE = "recent_materials"         # the names chosen last, newest first (preferences.json)
RECENT = 6                              # how many are kept
PLAIN = "#e9e3d7"                       # the swatch of a material without a colour of its own
SECTIONS = {"new": "", "recent": "Recently used", "project": "In this project", "stock": "In stock",
            "workshop": "Your materials", "decors": "Decor colours"}
ROW = 44                                # px: one material
HEAD = 26                               # px: a section's heading
ENTRY = Qt.ItemDataRole.UserRole        # an item's Entry (None on a heading)


@dataclass(frozen=True)
class Entry:
    """One material of the list."""
    name: str
    colour: str = PLAIN                 # #rrggbb
    kind: str = ""                      # its type: Suntalam, MDF Lam, Parlak Panel…
    thicknesses: tuple[float, ...] = ()     # mm: the catalogue's sheets and the stock's
    note: str = ""                      # what the rack holds of it ("in stock: 2 sheets…"), or ""
    held: bool = False
    section: str = "workshop"           # recent | project | stock | workshop | decors | new
    photo: str = ""                     # a decor photo on disk (its swatch), or ""

    def detail(self) -> str:
        """The second line: "Suntalam · 18, 8 mm · in stock: 2 sheets, 0 offcuts (11.76 m²)"."""
        bits = [material_label(self.kind)] if self.kind and self.kind.casefold() != self.name.casefold() else []
        if self.thicknesses:
            bits.append(tr("{values} mm", values=", ".join(i18n.number(t) for t in self.thicknesses)))
        if self.note and self.held:
            bits.append(self.note)
        return " · ".join(bits)


def fold(text: str) -> str:
    from mobilya.services.part_words import fold as _fold
    return _fold(text)


def matches(entry: Entry, words: str) -> bool:
    """Every word typed is in the name or the type (Turkish letters or not, any case)."""
    haystack = fold(f"{entry.name} {entry.kind} {material_label(entry.name)} {material_label(entry.kind)}")
    return all(word in haystack for word in fold(words).split())


def entries(rows: Iterable[tuple], catalog: Any, stock: Any = None, recent: Iterable[str] = (),
            project: Iterable[str] = (), data_dir: Path | str | None = None) -> list[Entry]:
    """The list in its order: the recent names, this project's, the stock's, the workshop's, the decor colours.
    ``rows`` are (name, colour, stock note, in stock) as ``stock_dialog.material_choices`` gives them."""
    from mobilya.services.materials import _key
    sizes: dict[str, set] = {}
    for sheet in getattr(catalog, "sheets", ()):
        sizes.setdefault(_key(sheet.material, 0)[0], set()).add(float(sheet.thickness))
    for item in (stock.on_rack() if stock is not None else ()):
        sizes.setdefault(_key(item.material, 0)[0], set()).add(float(item.thickness))
    own = {" ".join(m.name.split()).casefold() for m in getattr(catalog, "board_materials", ())} | {
        _key(s.material, 0)[0] for s in getattr(catalog, "sheets", ())}
    recent = [" ".join(str(n).split()) for n in recent if str(n).strip()]
    project = [" ".join(str(n).split()) for n in project if str(n).strip()]
    by_name: dict[str, tuple] = {}
    for name, colour, note, held in rows:
        by_name.setdefault(" ".join(name.split()).casefold(), (" ".join(name.split()), colour, note, held))
    for name in recent + project:               # a typed name the library does not know is still offered
        by_name.setdefault(name.casefold(), (name, "", "", False))
    rank = {name.casefold(): ("recent", index) for index, name in enumerate(recent)}
    for index, name in enumerate(project):
        rank.setdefault(name.casefold(), ("project", index))
    found = []
    for key, (name, colour, note, held) in by_name.items():
        section, order = rank.get(key, ("stock" if held else "workshop" if key in own else "decors", 0))
        material = catalog.board_material(name) if catalog is not None else None
        photo = ""
        if material is not None and material.photo and data_dir:
            path = Path(data_dir) / "decors" / material.photo
            photo = str(path) if path.is_file() else ""
        hex_colour = colour if colour and colour != PLAIN else (material.hex if material is not None else "")
        found.append((list(SECTIONS).index(section), order, name.casefold(), Entry(
            name, hex_colour or PLAIN, material.type if material is not None else "",
            tuple(sorted(sizes.get(key, ()), reverse=True)), note, bool(held), section, photo)))
    found.sort(key=lambda item: item[:3])
    return [entry for *_, entry in found]


class MaterialSource:
    """What the pickers of the panel offer: the catalogue's materials and decors, what the stock holds, the project's
    materials and the names chosen last (kept in the preferences)."""

    def __init__(self, controller: Any):
        self.controller = controller

    def _stock(self) -> Any:
        from mobilya.services import stock as st
        try:
            return st.load(self.controller.settings.data_dir)
        except (FurnitureError, AttributeError):
            return st.Stock()

    def recent(self) -> list[str]:
        prefs = getattr(self.controller, "prefs", None)
        names = prefs.get(PREFERENCE, []) if prefs is not None else []
        return [str(n) for n in names if str(n).strip()][:RECENT]

    def remember(self, name: str) -> None:
        """A material chosen: first among the recent ones."""
        name = " ".join(str(name).split())
        prefs = getattr(self.controller, "prefs", None)
        if not name or prefs is None:
            return
        prefs.set(PREFERENCE, ([name] + [n for n in self.recent() if n.casefold() != name.casefold()])[:RECENT])

    def project(self) -> list[str]:
        from mobilya.services.material_manager import project_materials
        return project_materials((getattr(self.controller, "project", None) or {}).get("cabinets", []))

    def entries(self, thicknesses: Iterable[float] = (), extra: Iterable[str] = ()) -> list[Entry]:
        """Every material, with what the stock holds of it in these thicknesses."""
        from mobilya.ui.stock_dialog import material_choices
        stock = self._stock()
        rows = material_choices(self.controller.catalog, stock, sorted({float(t) for t in thicknesses if t}),
                                tuple(extra))
        return self.from_rows(rows, stock)

    def from_rows(self, rows: Iterable[tuple], stock: Any = None) -> list[Entry]:
        """The list of (name, colour, stock note, in stock) rows given elsewhere ("This part": in the parts'
        thicknesses), in the picker's order."""
        return entries(rows, self.controller.catalog, stock if stock is not None else self._stock(), self.recent(),
                       self.project(), getattr(self.controller.settings, "data_dir", None))


# ------------------------------------------------------------------------------------------------ the list
_photos: dict[str, Any] = {}


def _photo(path: str, side: int) -> QPixmap | None:
    if not path:
        return None
    key = f"{path}:{side}"
    if key not in _photos:
        pixmap = QPixmap(path)
        _photos[key] = pixmap.scaled(side, side, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                     Qt.TransformationMode.SmoothTransformation) if not pixmap.isNull() else None
    return _photos[key]


def paint_swatch(painter: QPainter, rect: QRect, colour: str, photo: str = "") -> None:
    """A material's square: its decor photo, else its colour, in a thin frame."""
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    picture = _photo(photo, rect.width())
    if picture is not None:
        painter.setClipRect(rect)
        painter.drawPixmap(rect.topLeft(), picture)
        painter.setClipping(False)
    else:
        painter.setBrush(QColor(colour or PLAIN))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(rect, 4, 4)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor("#8d98a6"), 1))
    painter.drawRoundedRect(rect.adjusted(0, 0, -1, -1), 4, 4)
    painter.restore()


def swatch_icon(colour: str, photo: str = "", side: int = 18) -> QIcon:
    pixmap = QPixmap(side, side)
    pixmap.fill(QColor(0, 0, 0, 0))
    painter = QPainter(pixmap)
    paint_swatch(painter, QRect(0, 0, side, side), colour, photo)
    painter.end()
    icon = QIcon(pixmap)
    icon.addPixmap(pixmap, QIcon.Mode.Selected)         # the colour stays true on a selected row
    return icon


class _Delegate(QStyledItemDelegate):
    """A material on two lines beside its swatch; a section's heading in small capitals."""

    def __init__(self, picker: "MaterialPicker"):
        super().__init__(picker)
        self.picker = picker

    def sizeHint(self, option: Any, index: Any) -> QSize:      # noqa: N802
        hint = index.data(Qt.ItemDataRole.SizeHintRole)
        height = hint.height() if isinstance(hint, QSize) and hint.height() > 0 else \
            ROW if index.data(ENTRY) is not None else HEAD
        return QSize(option.rect.width(), height)

    def paint(self, painter: QPainter, option: Any, index: Any) -> None:
        entry = index.data(ENTRY)
        rect = option.rect
        painter.save()
        if entry is None:                               # a heading
            font = QFont(option.font)
            font.setPointSizeF(max(7.5, font.pointSizeF() - 1.5))
            font.setBold(True)
            painter.setFont(font)
            painter.setPen(QColor("#697b8f"))
            painter.drawText(rect.adjusted(10, 6, -8, 0), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                             i18n_upper(str(index.data(Qt.ItemDataRole.DisplayRole) or "")))
            painter.restore()
            return
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        if selected or hovered:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#dce9f6" if selected else "#f1f5fa"))
            painter.drawRoundedRect(rect.adjusted(3, 1, -3, -1), 6, 6)
        side = 28
        swatch = QRect(rect.left() + 10, rect.top() + (rect.height() - side) // 2, side, side)
        if entry.section == "new":
            painter.setPen(QPen(QColor("#205d90"), 1, Qt.PenStyle.DashLine))
            painter.setBrush(QColor("#f3f7fb"))
            painter.drawRoundedRect(swatch, 4, 4)
            painter.drawText(swatch, int(Qt.AlignmentFlag.AlignCenter), "+")
        else:
            paint_swatch(painter, swatch, entry.colour, entry.photo)
        left = swatch.right() + 10
        right = rect.right() - 10
        current = bool(self.picker.current) and entry.name.casefold() == self.picker.current.casefold() \
            and entry.section != "new"
        if current:
            mark = QFont(option.font)
            mark.setBold(True)
            painter.setFont(mark)
            painter.setPen(QColor("#2e7d4f"))
            painter.drawText(QRect(right - 18, rect.top(), 18, rect.height()), int(Qt.AlignmentFlag.AlignCenter), "✓")
            right -= 22
        name = QFont(option.font)
        name.setBold(current or entry.section == "new")
        painter.setFont(name)
        painter.setPen(QColor("#205d90" if entry.section == "new" else "#1f2d3d"))
        top = QRect(left, rect.top() + 4, right - left, rect.height() // 2 - 3)
        text = tr("Use “{name}” as a new material", name=entry.name) if entry.section == "new" \
            else material_label(entry.name)
        painter.drawText(top, int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                         painter.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, top.width()))
        small = QFont(option.font)
        small.setPointSizeF(max(7.0, small.pointSizeF() - 1.5))
        painter.setFont(small)
        bottom = QRect(left, rect.top() + rect.height() // 2, right - left, rect.height() // 2 - 4)
        detail = tr("Not in your list yet: it is kept by its name.") if entry.section == "new" else entry.detail()
        painter.setPen(QColor("#2e7d4f" if entry.held and entry.section != "new" else "#697b8f"))
        painter.drawText(bottom, int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                         painter.fontMetrics().elidedText(detail, Qt.TextElideMode.ElideRight, bottom.width()))
        painter.restore()


def i18n_upper(text: str) -> str:
    """Capitals the Turkish way in Turkish (i → İ)."""
    return text.replace("i", "İ").upper() if i18n.language() == "tr" else text.upper()


class MaterialPicker(QWidget):
    """A search line over the list of materials. ``chosen(name)``: a material double-clicked or Enter pressed (the
    typed name when it is new); ``current_changed(name)``: the material selected now ("" for none)."""
    chosen = Signal(str)
    current_changed = Signal(str)

    def __init__(self, items: Iterable[Entry] = (), current: str = "", rows: int = 6, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("materialPicker")
        self.current = current              # the material the parts have now (marked ✓)
        self._entries: list[Entry] = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self.search = QLineEdit()
        self.search.setObjectName("search")
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText(tr("Search, or type a new name…"))
        self.search.setToolTip(tr("Type a word of the name or the colour (meşe, antrasit, lake…); Enter takes the "
                                  "material selected, or the name typed as a new material"))
        self.search.textChanged.connect(lambda _: self._fill())
        self.search.returnPressed.connect(self._enter)
        layout.addWidget(self.search)
        self.list = QListWidget()
        self.list.setObjectName("materialList")
        self.list.setItemDelegate(_Delegate(self))
        self.list.setMouseTracking(True)
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setStyleSheet("QListWidget#materialList { background: white; border: 1px solid #d7dee8; "
                                "border-radius: 6px; padding: 2px; } QListWidget#materialList::item { padding: 0; }")
        self.list.setMinimumHeight(HEAD + ROW * max(2, rows) + 8)
        self.list.currentItemChanged.connect(lambda *_: self.current_changed.emit(self.selected()))
        self.list.itemDoubleClicked.connect(self._take)
        layout.addWidget(self.list, 1)
        self.empty = QLabel("")
        self.empty.setObjectName("hint")
        self.empty.setWordWrap(True)
        self.empty.hide()
        layout.addWidget(self.empty)
        self.set_entries(items, current)

    # ------------------------------------------------------------------ filling
    def set_entries(self, items: Iterable[Entry], current: str | None = None) -> None:
        self._entries = list(items)
        if current is not None:
            self.current = current
        self._fill()
        if self.current:
            self.select(self.current)

    def _fill(self) -> None:
        words = self.search.text().strip()
        keep = self.selected()
        self.list.blockSignals(True)
        self.list.clear()
        shown = [e for e in self._entries if not words or matches(e, words)]
        known = {e.name.casefold() for e in self._entries}
        if words and " ".join(words.split()).casefold() not in known:      # a new name: after what matches
            shown.append(Entry(" ".join(words.split()), section="new"))
        section = None
        for entry in shown:
            if entry.section == "new" and section is not None:
                spacer = QListWidgetItem("")
                spacer.setFlags(Qt.ItemFlag.NoItemFlags)
                spacer.setData(ENTRY, None)
                spacer.setSizeHint(QSize(0, 8))
                self.list.addItem(spacer)
            if entry.section != section and SECTIONS.get(entry.section):
                heading = QListWidgetItem(tr(SECTIONS[entry.section]))
                heading.setFlags(Qt.ItemFlag.NoItemFlags)
                heading.setData(ENTRY, None)
                heading.setSizeHint(QSize(0, HEAD))
                self.list.addItem(heading)
            section = entry.section
            item = QListWidgetItem(material_label(entry.name) if entry.section != "new" else entry.name)
            item.setData(ENTRY, entry)
            item.setSizeHint(QSize(0, ROW))
            item.setToolTip("\n".join(bit for bit in (material_label(entry.name), entry.detail(), "" if entry.held else entry.note)
                                      if bit))
            self.list.addItem(item)
        self.list.blockSignals(False)
        real = [e for e in shown if e.section != "new"]
        self.empty.setVisible(bool(words) and not real)
        self.empty.setText(tr("No material has “{words}” in its name. Press Enter to use it as a new name, or clear "
                              "the search.", words=words) if words and not real else "")
        if words and shown:
            first = next((row for row in range(self.list.count()) if self.list.item(row).data(ENTRY) is not None
                          and self.list.item(row).data(ENTRY).section != "new"), 0)
            self._select_row(first)
        elif keep:
            self.select(keep)
        self.current_changed.emit(self.selected())

    def _select_row(self, row: int) -> None:
        if 0 <= row < self.list.count():
            self.list.setCurrentRow(row)
            self.list.scrollToItem(self.list.item(row), QAbstractItemView.ScrollHint.PositionAtCenter)

    # ------------------------------------------------------------------ the choice
    def entries(self) -> list[Entry]:
        """The materials shown now, in their order (the headings left out)."""
        return [self.list.item(r).data(ENTRY) for r in range(self.list.count())
                if self.list.item(r).data(ENTRY) is not None]

    def headings(self) -> list[str]:
        return [self.list.item(r).text() for r in range(self.list.count())
                if self.list.item(r).data(ENTRY) is None and self.list.item(r).text()]

    def selected(self) -> str:
        item = self.list.currentItem()
        entry = item.data(ENTRY) if item is not None else None
        return entry.name if entry is not None else ""

    def text(self) -> str:
        """The material chosen: the one selected, else the name typed."""
        return self.selected() or material_typed(" ".join(self.search.text().split()))

    def select(self, name: str) -> bool:
        """Select a material by name (any case; in English also as the interface shows it); a name the list lacks
        is typed in the search as a new one."""
        name = material_typed(" ".join(str(name).split()))
        for row in range(self.list.count()):
            entry = self.list.item(row).data(ENTRY)
            if entry is not None and entry.section != "new" and entry.name.casefold() == name.casefold():
                self._select_row(row)
                return True
        if name and self.search.text().strip():
            self.search.setText("")
            return self.select(name)
        if name and name.casefold() not in {e.name.casefold() for e in self._entries}:
            self.search.setText(name)
            return True
        return False

    # the words of a combo box, for callers that set a material by its name
    def currentText(self) -> str:      # noqa: N802
        return self.text()

    def setCurrentText(self, name: str) -> None:       # noqa: N802
        self.select(name)

    def _take(self, item: QListWidgetItem | None) -> None:
        entry = item.data(ENTRY) if item is not None else None
        if entry is not None:
            self.chosen.emit(entry.name)

    def _enter(self) -> None:
        name = self.text()
        if name:
            self.chosen.emit(name)


class PickerDialog(QDialog):
    """A material chosen in a window: the list and, for a board, its thickness (``thicknesses``)."""

    def __init__(self, parent: QWidget | None, title: str, items: Iterable[Entry], current: str = "",
                 subtitle: str = "", thicknesses: Iterable[float] = (), thickness: float | None = None,
                 lock_material: str = "", button: str = ""):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(560, 600)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)
        heading = QLabel(title)
        heading.setObjectName("title")
        heading.setWordWrap(True)
        layout.addWidget(heading)
        if subtitle:
            line = QLabel(subtitle)
            line.setObjectName("hint")
            line.setWordWrap(True)
            layout.addWidget(line)
        self.picker = MaterialPicker(items, current, rows=7)
        self.picker.chosen.connect(lambda _: self.accept())
        layout.addWidget(self.picker, 1)
        self.lock = bool(lock_material)
        if lock_material:                      # only the thickness changes (the drawer boxes)
            self.picker.setEnabled(False)
            note = QLabel(lock_material)
            note.setObjectName("warning")
            note.setWordWrap(True)
            layout.addWidget(note)
        self.thickness: QComboBox | None = None
        values = sorted({float(t) for t in thicknesses if t} | ({float(thickness)} if thickness else set()))
        if values:
            row = QHBoxLayout()
            row.addWidget(QLabel(tr("Thickness")))
            self.thickness = QComboBox()
            self.thickness.setEditable(True)
            for value in values:
                self.thickness.addItem(f"{i18n.number(value)} mm", value)
            if thickness:
                self.thickness.setCurrentIndex(self.thickness.findData(float(thickness)))
            self.thickness.setMinimumWidth(110)
            self.thickness.setToolTip(tr("Pick a thickness or type one in mm"))
            row.addWidget(self.thickness)
            row.addStretch(1)
            layout.addLayout(row)
        self.status = QLabel("")
        self.status.setObjectName("error")
        self.status.setWordWrap(True)
        self.status.hide()
        layout.addWidget(self.status)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.ok_button = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.ok_button.setText(button or tr("Use this material"))
        self.ok_button.setObjectName("primary")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("Cancel"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.picker.search.setFocus()

    def material(self) -> str:
        return self.picker.text()

    def thickness_value(self) -> float | None:
        if self.thickness is None:
            return None
        text = self.thickness.currentText().replace("mm", "").strip()
        try:
            from mobilya.services.numbers import parse_amount
            value = float(parse_amount(text)) if text else None
        except ValueError:
            return None
        return value if value and 0 < value <= 200 else None

    def accept(self) -> None:
        if not self.lock and not self.material():
            self.status.setText(tr("Choose a material from the list, or type its name."))
            self.status.show()
            return
        if self.thickness is not None and self.thickness_value() is None:
            self.status.setText(tr("Type the thickness in mm (for example 18)."))
            self.status.show()
            return
        super().accept()


def choose(parent: QWidget | None, source: MaterialSource, title: str, current: str = "",
           thicknesses: Iterable[float] = (), subtitle: str = "") -> str:
    """A material chosen in a ``PickerDialog`` (kept among the recent ones), or "" when cancelled."""
    from mobilya.ui.app import _root
    dialog = _root(PickerDialog(parent, title, source.entries(thicknesses), current, subtitle))
    if not (getattr(dialog, "exec", None) or dialog.exec_)():
        return ""
    name = dialog.material()
    source.remember(name)
    return name


def attach(app: Any) -> MaterialSource:
    """The panel's pickers wired once: "This part" and the cabinet form take the list (``MaterialSource``), and a
    material put on a group of the cabinet from "This part" is applied (``material_manager.apply_group``)."""
    source = getattr(app, "material_source", None)
    if isinstance(source, MaterialSource):
        return source
    from mobilya.ui.material_manager import apply_group
    source = MaterialSource(app)
    app.material_source = source
    app.part_page.material_source = source
    app.part_page.material_group_requested.connect(lambda group, name: apply_group(app, group, name))
    app.form.set_material_picker(source)
    return source
