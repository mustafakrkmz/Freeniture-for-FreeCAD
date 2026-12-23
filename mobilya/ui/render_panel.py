"""The "Render" tab of the outputs and the render settings: a photo-like image of the design, made by the user's own
Blender in the background (``services.render``).

The tab chooses the light (studio, daylight, evening), the camera (as the 3D view, a preset, or several views) and
the quality, and renders with one button; the bar shows the samples, Cancel stops Blender, the image is shown and
saved in the output folder's Render folder. FreeCAD stays usable meanwhile (``QProcess``). A graphics card that fails
gives way to the processor by itself. The render settings keep Blender's path, the defaults, the look of every
material and whether the quote takes the last render; since November 2026 they are the Render page of the settings
centre (``settings_center``), and the look of each material is the ``MaterialLooks`` window it opens.
"""
import time
from pathlib import Path
from typing import Any

from mobilya.domain import render as model
from mobilya.errors import FurnitureError
from mobilya.domain.material_names import shown as material_label
from mobilya.i18n import tr
from mobilya.services import render as service
from mobilya.ui.fields import NoWheelCombo, hint_label
from mobilya.ui.qt import (
    QDesktopServices, QDialog, QDialogButtonBox, QHBoxLayout, QHeaderView, QLabel, QObject, QPixmap, QProcess,
    QProgressBar, QPushButton, QSizePolicy, Qt, QTableWidget, QUrl, QVBoxLayout, QWidget,
)


DEVICE_WORDS = {"auto": "The graphics card when it can (else the processor)", "cpu": "The processor"}


def _combo(words: dict[str, str], current: str) -> NoWheelCombo:
    box = NoWheelCombo()
    for key, text in words.items():
        box.addItem(tr(text), key)
    box.setCurrentIndex(max(box.findData(current), 0))
    return box


class Picture(QLabel):
    """The rendered image, fitted to the room the tab gives it."""

    def __init__(self) -> None:
        super().__init__()
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumSize(320, 220)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setStyleSheet("background: #f2f2f2; border: 1px solid #d7dee8;")
        self.original: QPixmap | None = None

    def show_image(self, path: Path | None) -> None:
        self.original = QPixmap(str(path)) if path is not None else None
        if self.original is not None and self.original.isNull():
            self.original = None
        self._fit()

    def resizeEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        super().resizeEvent(event)
        self._fit()

    def _fit(self) -> None:
        if self.original is None:
            self.setPixmap(QPixmap())
            self.setText(tr("The rendered image is shown here."))
            return
        self.setPixmap(self.original.scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio,
                                            Qt.TransformationMode.SmoothTransformation))


class RenderController(QObject):
    def __init__(self, app: Any) -> None:
        super().__init__()
        self.app = app
        self.process: QProcess | None = None
        self.job: service.Job | None = None
        self._cancelled = False
        self.tab = self._build()
        app.tabs.addTab(self.tab, tr("Render"))

    # ------------------------------------------------------------------ building
    def _build(self) -> QWidget:
        prefs = self.app.prefs
        tab = QWidget()
        layout = QVBoxLayout(tab)
        row = QHBoxLayout()
        self.light = _combo(model.LIGHT_WORDS, prefs.get("render_light", "studio"))
        self.camera = _combo(model.CAMERA_WORDS, prefs.get("render_camera", "three_quarter"))
        self.quality = _combo(model.QUALITY_WORDS, prefs.get("render_quality", "normal"))
        for label, box in ((tr("Light"), self.light), (tr("Camera"), self.camera), (tr("Quality"), self.quality)):
            row.addWidget(QLabel(label))
            row.addWidget(box, 1)
        layout.addLayout(row)
        buttons = QHBoxLayout()
        self.render_button = QPushButton(tr("Render"))
        self.render_button.setObjectName("primary")
        self.render_button.setToolTip(tr("A photo-like image of what the 3D view shows, made by Blender"))
        self.render_button.clicked.connect(self.start)
        self.cancel_button = QPushButton(tr("Cancel"))
        self.cancel_button.clicked.connect(self.cancel)
        self.cancel_button.setEnabled(False)
        self.folder_button = QPushButton(tr("Open the folder"))
        self.folder_button.clicked.connect(self.open_folder)
        self.settings_button = QPushButton(tr("Render settings…"))
        self.settings_button.clicked.connect(self.open_settings)
        for button in (self.render_button, self.cancel_button, self.folder_button, self.settings_button):
            buttons.addWidget(button)
        buttons.addStretch(1)
        layout.addLayout(buttons)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setValue(0)
        self.bar.setTextVisible(False)
        layout.addWidget(self.bar)
        self.status = hint_label(tr("Choose the light, the camera and the quality, then Render. The image is saved in "
                                    "the output folder's Render folder."))
        layout.addWidget(self.status)
        self.picture = Picture()
        layout.addWidget(self.picture, 1)
        self.picture.show_image(None)
        return tab

    # ------------------------------------------------------------------ rendering
    def options(self) -> model.Options:
        return model.Options(self.light.currentData(), self.camera.currentData(), self.quality.currentData(),
                             self.app.prefs.get("render_device", "auto"))

    def _project_name(self) -> str:
        return (self.app.project or {}).get("label", "") or self.app.document or ""

    def show_and_start(self) -> None:
        """The toolbar's Render: this tab in front, rendering with the choices shown."""
        self.app.tabs.setCurrentWidget(self.tab)
        self.start()

    def running(self) -> bool:
        return self.process is not None and self.process.state() != QProcess.ProcessState.NotRunning

    def start(self) -> None:
        if self.running():
            return
        if self.app.cad is None or not self.app.document:
            self._say(tr("Open or start a project first."), False)
            return
        options = self.options()
        for name in ("light", "camera", "quality"):
            self.app.prefs.set(f"render_{name}", getattr(options, name))
        self._ask_for_photos()
        try:
            job = service.prepare(self.app.cad, self.app.document, self.app.project, options, self.app.prefs,
                                  self.app.settings.output_dir, self._project_name(), catalog=self.app.catalog,
                                  data_dir=self.app.settings.data_dir)
        except FurnitureError as exc:
            self._say(str(exc), False)
            return
        self._run(job)

    def _ask_for_photos(self) -> None:
        """December 2026: the first render that uses a decor colour asks once whether its photo may be downloaded
        from the board maker's website; the answer is kept (⚙ › Materials and edge bands changes it)."""
        from mobilya.services import decors
        if not decors.undecided(self.app.prefs) or self.app.host is None:
            return
        analysis = getattr(self.app, "analysis", None)
        materials = {row.material for row in getattr(analysis, "rows", ())}
        if not decors.used(materials):
            return
        from mobilya.ui.fields import ask
        yes = ask(self.app._dialog_parent(), tr("Decor photos"), tr(
            "This render uses decor colours. May Freeniture download their photos from the board makers' and their "
            "dealers' websites? They are kept on this computer for the render; nothing about you or your project is "
            "sent. Without them the decors are rendered in their plain colour.") + "\n\n" + tr(
            "You can change this later in ⚙ › Materials and edge bands."))
        self.app.prefs.set(decors.PREFERENCE, bool(yes))

    def _run(self, job: service.Job) -> None:
        self.job = job
        self.process = QProcess(self)
        self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.process.readyReadStandardOutput.connect(self._read)
        self.process.finished.connect(self._finished)
        self.bar.setValue(0)
        self._say(tr("Blender is starting…"), True)
        self._buttons()
        self.process.start(job.command[0], job.command[1:])

    def _read(self) -> None:
        if self.process is None or self.job is None:
            return
        text = bytes(self.process.readAllStandardOutput()).decode("utf-8", "replace")
        for line in text.splitlines():
            share, words = service.progress(line, self.job)
            if share is not None:
                self.bar.setValue(int(share * 1000))
            if words:
                self.status.setText(words)

    def _finished(self, *_: Any) -> None:
        job, self.process = self.job, None
        if job is None:
            return
        done = [p for p in job.outputs if p.is_file()]
        if len(done) == len(job.outputs):
            self.bar.setValue(1000)
            seconds = time.time() - job.started
            self.picture.show_image(done[0])
            self._say(tr("Rendered in {seconds} s: {files}", seconds=f"{seconds:.0f}",
                         files=", ".join(p.name for p in done)) + f"  ({done[0].parent})", True)
        elif job.device.startswith("GPU") and not job.tried_cpu and not self._cancelled:
            self._say(tr("The graphics card could not render it; rendering on the processor…"), True)
            self._run(job.on_processor())
            return
        else:
            self._say(tr("The render failed. Details are in the Freeniture log file."), False)
        self._cancelled = False
        self._buttons()

    def cancel(self) -> None:
        if self.running():
            self._cancelled = True
            self.process.kill()
            self._say(tr("Cancelled."), True)

    def _buttons(self) -> None:
        busy = self.running()
        self.render_button.setEnabled(not busy)
        self.cancel_button.setEnabled(busy)

    def _say(self, text: str, success: bool) -> None:
        self.status.setText(text if success else "⚠ " + text)
        self.app._message(text, success)

    def open_folder(self) -> None:
        folder = service.output_folder(self.app.settings.output_dir, self._project_name())
        folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def open_settings(self) -> None:
        """Render settings…: the Render page of the settings centre (November 2026); the tab follows what changed."""
        self.app.open_settings("render")
        self.follow_settings()

    def follow_settings(self) -> None:
        """The tab's light, camera and quality as the settings keep them."""
        defaults = {"light": "studio", "camera": "three_quarter", "quality": "normal"}
        for box, name in ((self.light, "light"), (self.camera, "camera"), (self.quality, "quality")):
            box.blockSignals(True)
            box.setCurrentIndex(max(box.findData(self.app.prefs.get(f"render_{name}", defaults[name])), 0))
            box.blockSignals(False)


class MaterialLooks(QDialog):
    """The look of each material in the render (the settings centre's Render page opens it)."""

    def __init__(self, app: Any, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.app = app
        prefs = app.prefs
        self.setWindowTitle(tr("The look of each material"))
        self.resize(640, 480)
        layout = QVBoxLayout(self)
        layout.addWidget(hint_label(tr("Automatic: the material library's decor photo or colour (Board stock and materials ▸ "
                                       "Materials), else a guess from the name (\"ceviz\" walnut, \"lake\" a gloss "
                                       "lacquer…). Choose a look here only to override it for the render.")))
        chosen = dict(prefs.get("render_looks", {}) or {})
        decors = service.decors_of(app.catalog, app.settings.data_dir)
        names = service.materials(app.project)
        names += [m for m in sorted({s.material for s in getattr(app.catalog, "sheets", [])}) if m not in names]
        names += [m for m in chosen if m not in names]
        self.table = QTableWidget(len(names), 2)
        self.table.setHorizontalHeaderLabels([tr("Material"), tr("Look")])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(1, 300)
        self.table.verticalHeader().setVisible(False)
        self.looks: dict[str, NoWheelCombo] = {}
        for row, name in enumerate(names):
            label = QLabel(material_label(name))
            label.setContentsMargins(4, 0, 4, 0)
            self.table.setCellWidget(row, 0, label)
            box = NoWheelCombo()
            own = model.decor_look(name, decors.get(" ".join(name.split()).casefold()))
            box.addItem(tr("Automatic: the material library's colour or photo") if own is not None else
                        tr("Automatic: {look}", look=tr(model.LOOKS[model.guess_look(name)].name)), "")
            for key in model.BOARD_LOOKS:
                box.addItem(tr(model.LOOKS[key].name), key)
            box.setCurrentIndex(max(box.findData(chosen.get(name, "")), 0))
            self.table.setCellWidget(row, 1, box)
            self.looks[name] = box
        self.table.setMinimumHeight(220)
        layout.addWidget(self.table, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr("OK"))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("Cancel"))
        layout.addWidget(buttons)

    def store(self) -> None:
        self.app.prefs.set("render_looks", {name: box.currentData() for name, box in self.looks.items()
                                            if box.currentData()})
