"""The "Assembly guide" tab of "Drawings and lists" (November 2026): the cabinet chosen in the panel put together
step by step, from the bottom up (``services.assembly``), seen page by page before the PDF is saved.

On the left what the guide comes to (how many people, the tools, the steps) and its pages: the cover, the parts and
every step (the drawers' own steps marked D1, D2 …); on the right the page or the step chosen, painted by the PDF's
own code. "Assembly guide PDF" writes this cabinet's guide or every cabinet's (``ui/assembly_pdf.py``).

November 2026: under the pages a box for the user's own note on the page chosen (the cover, the parts or a step);
"Save the note" keeps it in the project file (``assembly_note``) and the PDF prints it on that page."""
from dataclasses import replace
from pathlib import Path
from typing import Any

from mobilya.domain.cabinet import Cabinet
from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.services import assembly_notes
from mobilya.services.assembly import TOOL_NAMES, Guide, guide
from .fields import Segmented
from .qt import (
    QColor, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QObject, QPainter, QPlainTextEdit, QPushButton, QRectF,
    QSizePolicy, QSplitter, Qt, QVBoxLayout, QWidget,
)


class GuidePreview(QWidget):
    """A page (cover, parts) or a step of the guide, as the PDF paints it, fitted into the widget."""

    def __init__(self) -> None:
        super().__init__()
        self.setMinimumSize(360, 300)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.guide: Guide | None = None
        self.page: tuple = ()
        self.project = ""

    def show_page(self, guide_: Guide | None, page: tuple, project: str = "") -> None:
        self.guide, self.page, self.project = guide_, page, project
        self.update()

    def paintEvent(self, _event: Any) -> None:  # noqa: N802 - Qt API
        from mobilya.ui.assembly_pdf import _mm, note_area, page_rect, paint_cover, paint_parts, paint_step
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor("#e9edf2"))
        if self.guide is None or not self.page:
            painter.setPen(QColor("#6b7a8c"))
            painter.drawText(self.rect(), int(Qt.AlignmentFlag.AlignCenter), tr("Choose a cabinet in the panel."))
            painter.end()
            return
        kind, value = self.page
        page = page_rect()
        if kind == "step":
            area = QRectF(page.left(), page.top(), page.width(), (page.height() - _mm(4)) / 2)
        else:
            area = page.adjusted(-_mm(6), -_mm(6), _mm(6), _mm(12))
        scale = min((self.width() - 16) / area.width(), (self.height() - 16) / area.height())
        painter.translate((self.width() - area.width() * scale) / 2, (self.height() - area.height() * scale) / 2)
        painter.scale(scale, scale)
        painter.translate(-area.left(), -area.top())
        painter.fillRect(area, QColor("#ffffff"))
        if kind == "cover":
            paint_cover(painter, note_area(painter, page, self.guide.note("cover")), self.guide, self.project)
        elif kind == "parts":
            paint_parts(painter, note_area(painter, page, self.guide.note("parts")), self.guide)
        else:
            paint_step(painter, area, self.guide, value)
        painter.end()


class AssemblyController(QObject):
    def __init__(self, app: Any) -> None:
        super().__init__()
        self.app = app
        self.guide: Guide | None = None
        self._dirty = True
        self.tab = self._build()
        app.tabs.addTab(self.tab, tr("Assembly guide"))
        app.tabs.currentChanged.connect(lambda *_: self._shown())

    def _build(self) -> QWidget:
        tab = QWidget()
        outer = QHBoxLayout(tab)
        split = QSplitter(Qt.Orientation.Horizontal)
        side = QWidget()
        column = QVBoxLayout(side)
        column.setContentsMargins(0, 0, 4, 0)
        self.title = QLabel("")
        self.title.setObjectName("overviewTitle")
        self.title.setWordWrap(True)
        column.addWidget(self.title)
        self.summary = QLabel("")
        self.summary.setWordWrap(True)
        self.summary.setObjectName("hint")
        column.addWidget(self.summary)
        self.pages = QListWidget()
        self.pages.currentRowChanged.connect(self._page_chosen)
        column.addWidget(self.pages, 1)
        # November 2026: the user's own note on the page chosen, printed on it in the PDF.
        self.note_title = QLabel(tr("Your note on this page"))
        self.note_title.setObjectName("tileTitle")
        column.addWidget(self.note_title)
        self.note = QPlainTextEdit()
        self.note.setPlaceholderText(tr("e.g. Check the hinges before you hang the doors. Printed on this page."))
        self.note.setMaximumHeight(90)
        self.note.setTabChangesFocus(True)
        column.addWidget(self.note)
        self.note_button = QPushButton(tr("Save the note"))
        self.note_button.clicked.connect(lambda: self.save_note())
        column.addWidget(self.note_button)
        self.scope = Segmented()
        self.scope.addItem(tr("This cabinet"), "cabinet")
        self.scope.addItem(tr("Whole project"), "project")
        column.addWidget(self.scope)
        self.pdf_button = QPushButton(tr("Assembly guide PDF"))
        self.pdf_button.setObjectName("primary")
        self.pdf_button.clicked.connect(self.export_pdf)
        column.addWidget(self.pdf_button)
        split.addWidget(side)
        self.preview = GuidePreview()
        split.addWidget(self.preview)
        split.setStretchFactor(1, 1)
        split.setSizes([300, 700])
        outer.addWidget(split)
        return tab

    # ------------------------------------------------------------------ the cabinet shown
    def _models(self) -> list[dict[str, Any]]:
        return [m for m in (self.app.project or {}).get("cabinets", []) if "error" not in m]

    def model(self) -> dict[str, Any] | None:
        models = self._models()
        chosen = next((m for m in models if m["name"] == self.app.selected), None)
        return chosen or (models[0] if models else None)

    def guide_of(self, model: dict[str, Any]) -> Guide:
        found = guide(Cabinet.of(model["parameters"]), model.get("label") or model["name"],
                      self.app.unit_id(model["name"]), float(model.get("placement", {}).get("z", 0.0)))
        return replace(found, notes=assembly_notes.of(self.app.project, model["name"]),
                       packing=tuple(self.places(model["name"]).items()))

    def places(self, name: str) -> dict:
        """November 2026: where each board of the cabinet is in the packages, packed as the packing tab packs the
        whole project with its saved method and limits (``services.assembly_packing``)."""
        from mobilya.services import assembly_packing
        prefs = getattr(self.app, "prefs", None)
        if prefs is None:
            return {}
        try:
            together = (prefs.get("packing_together", {}) or {}).get(self.app.project_code(), [])
        except Exception:  # noqa: BLE001 - no project code yet: nothing packed together
            together = []
        try:
            plan = assembly_packing.project_plan(self._models(), prefs.get("packing_options", {}) or {}, together)
        except (TypeError, ValueError):
            return {}
        return assembly_packing.places(plan, name)

    def refresh(self) -> None:
        """The project changed: worked out again now when the tab is in front, otherwise when it comes forward."""
        self._dirty = True
        if self.app.tabs.currentWidget() is self.tab:
            self.rebuild()

    def _shown(self) -> None:
        if self._dirty and self.app.tabs.currentWidget() is self.tab:
            self.rebuild()

    def rebuild(self) -> None:
        self._dirty = False
        model = self.model()
        self.pages.blockSignals(True)
        self.pages.clear()
        self.pages.blockSignals(False)
        self.pdf_button.setEnabled(model is not None)
        self._note_page("")
        if model is None:
            self.guide = None
            self.title.setText(tr("There is no cabinet to put together yet."))
            self.summary.setText("")
            self.preview.show_page(None, ())
            return
        try:
            self.guide = self.guide_of(model)
        except (TypeError, ValueError) as exc:
            self.guide = None
            self.title.setText(str(exc))
            self.preview.show_page(None, ())
            return
        found = self.guide
        self.title.setText(tr("Assembly guide: {cabinet}", cabinet=found.label))
        people = tr("1 person") if found.people == 1 else tr("{count} people", count=found.people)
        tools = ", ".join(tr(TOOL_NAMES[t]) for t in found.tools)
        steps = found.sequence()
        self.summary.setText("\n".join(line for line in (
            tr("{count} steps", count=len(steps)) + "  ·  " + people, found.reason, tr("Tools: {tools}", tools=tools))
            if line))
        entries = [(tr("Cover: what you need"), ("cover", None)), (tr("Parts"), ("parts", None))]
        entries += [(f"{step.mark}.  {step.title}", ("step", step)) for step in steps]
        for text, page in entries:
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, page)
            item.setToolTip(text)
            self.pages.addItem(item)
        self.pages.setCurrentRow(0)

    def _page_chosen(self, row: int) -> None:
        item = self.pages.item(row)
        if item is None or self.guide is None:
            self.preview.show_page(None, ())
            self._note_page("")
            return
        page = item.data(Qt.ItemDataRole.UserRole)
        self._note_page(self.page_key(page))
        self.preview.show_page(self.guide, page, (self.app.project or {}).get("label", ""))

    # ------------------------------------------------------------------ the user's notes
    @staticmethod
    def page_key(page: tuple) -> str:
        """The note's page: "cover", "parts" or the step's mark."""
        kind, value = page
        return value.mark if kind == "step" else kind

    def _note_page(self, key: str) -> None:
        self._note_key = key
        self.note.setPlainText(self.guide.note(key) if key and self.guide is not None else "")
        for widget in (self.note, self.note_button):
            widget.setEnabled(bool(key) and self.app.document is not None)
        self.note.setToolTip("" if self.app.document is not None else tr("Notes are kept in the project file: "
                                                                          "start or open a project first."))

    def save_note(self) -> bool:
        """The note typed for the page chosen, kept in the project file; the same page stays chosen."""
        model, key = self.model(), getattr(self, "_note_key", "")
        if model is None or not key:
            return False
        row = self.pages.currentRow()
        stored = self.app._dispatch("assembly_note", {"document": self.app.document, "name": model["name"],
                                                      "page": key, "text": self.note.toPlainText()})
        if stored:
            self.rebuild()
            self.pages.setCurrentRow(row)
        return stored

    # ------------------------------------------------------------------ the PDF
    def guides(self) -> list[Guide]:
        models = self._models() if self.scope.currentData() == "project" else [m for m in [self.model()] if m]
        return [self.guide_of(m) for m in models]

    def export_pdf(self) -> None:
        path = self.app._save_name(tr("Save the assembly guide as PDF"), tr("assembly_guide"), ".pdf", "PDF (*.pdf)")
        if path:
            self.export_pdf_path(path)

    def export_pdf_path(self, path: Path) -> None:
        from mobilya.ui.assembly_pdf import write_assembly_pdf
        if path.suffix.lower() != ".pdf":
            path = path.with_suffix(".pdf")

        def write() -> str:
            found = self.guides()
            if not found:
                raise FurnitureError(tr("There is no cabinet to draw."))
            return write_assembly_pdf(found, path.resolve(), (self.app.project or {}).get("label", ""))
        self.app._offline_export(write, tr("Assembly guide saved: {result}"), tr("Fix the values for the drawing: "))


__all__ = ["AssemblyController", "GuidePreview"]
