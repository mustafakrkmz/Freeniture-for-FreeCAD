""""Edit in canvas": the preview before a model becomes a canvas copy (Freeniture Tuvali).

The dialog shows what the copy would be — its front view, what became what, what is not carried over and why — and
the questions the boards leave open, each a choice with the answer the source's own values give. Nothing is made
until "Create the canvas copy" (``canvas_import``, one Undo step); the source stays as it is, unless the user asks to
hide it. The preview is the command's dry run, so what is shown is what is made.
"""
from typing import Any

from mobilya import api
from mobilya.domain.canvas.design import Design
from mobilya.i18n import tr
from .canvas_view import CanvasView
from .fields import NoWheelCombo, hint_label
from .qt import (
    QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget,
)


class ImportDialog(QDialog):
    def __init__(self, app: Any, sources: list[str]) -> None:
        super().__init__(app._dialog_parent())
        self.app, self.sources = app, list(sources)
        self.choices: dict[str, str] = {}
        self.preview: dict[str, Any] | None = None
        self.setWindowTitle(tr("Edit in canvas"))
        self.resize(560, 640)
        layout = QVBoxLayout(self)
        layout.addWidget(hint_label(tr("A canvas copy of the model is made beside it; the model itself is not "
                                       "changed. What cannot be carried over is listed with the reason.")))
        self.title = QLabel("")
        self.title.setStyleSheet("font-weight: 650;")
        self.title.setWordWrap(True)
        layout.addWidget(self.title)
        self.view = CanvasView(editable=False)
        self.view.setMinimumHeight(220)
        layout.addWidget(self.view, 1)
        self.questions = QWidget()
        self.form = QFormLayout(self.questions)
        self.form.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.questions)
        self.report = QPlainTextEdit()
        self.report.setReadOnly(True)
        self.report.setMaximumHeight(170)
        layout.addWidget(self.report)
        self.hide_source = QCheckBox(tr("Hide the model after the copy (it can be shown again)"))
        self.hide_source.setToolTip(tr("While the model stays hidden, the copy takes its place in the cut list, the "
                                       "labels, the drawings and the CNC files: the same furniture is not counted "
                                       "twice. Shown again, the model counts again."))
        layout.addWidget(self.hide_source)
        buttons = QDialogButtonBox()
        self.create_button = QPushButton(tr("Create the canvas copy"))
        self.create_button.setObjectName("primary")
        buttons.addButton(self.create_button, QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton(QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.create)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.refresh()

    def _args(self) -> dict[str, Any]:
        return {"sources": self.sources, "choices": dict(self.choices),
                "place": "same" if self.hide_source.isChecked() else "beside"}

    def refresh(self) -> None:
        """The dry run again (with the choices made): the preview, the report and the questions."""
        session = api.Session(self.app.cad, self.app.document, self.app.settings)
        answer = session.run("canvas_import", self._args(), dry_run=True)
        self.preview = answer.get("result") if answer.get("ok") else None
        while self.form.rowCount():
            self.form.removeRow(0)
        if self.preview is None:
            self.title.setText(tr("This cannot be brought onto a canvas: {reason}", reason=answer.get("error", "")))
            self.view.set_design(None)
            self.report.setPlainText("")
            self.create_button.setEnabled(False)
            return
        size = " × ".join(f"{v:g}" for v in self.preview["size"])
        self.title.setText(tr("{label}: {size} mm", label=self.preview["label"], size=size))
        self.view.set_design(Design.from_json(self.preview["design"]))
        for question in self.preview["questions"]:
            combo = NoWheelCombo()
            for key, text in question["options"]:
                combo.addItem(text, key)
            combo.setCurrentIndex(max(combo.findData(question["chosen"]), 0))
            combo.currentIndexChanged.connect(lambda _=0, q=question["key"], c=combo: self._chosen(q, c))
            label = QLabel(question["text"])
            label.setWordWrap(True)
            self.form.addRow(label, combo)
        lines = [f"✓ {line}" for line in self.preview["converted"]] + \
            [f"— {line}" for line in self.preview["skipped"]]
        self.report.setPlainText("\n".join(lines))
        self.create_button.setEnabled(self.app.cad is not None and not self.app._busy)

    def _chosen(self, key: str, combo: Any) -> None:
        self.choices[key] = combo.currentData()
        self.refresh()

    def create(self) -> None:
        if self.preview is None:
            return
        self.app.canvas.import_model(self._args() | {"hide_source": self.hide_source.isChecked()})
        self.accept()


__all__ = ["ImportDialog"]
