"""Render (a photo of the design): the document's parts to a scene file, Blender run on it in the background, the
images back.

* ``parts(cad, document, project)`` reads what is shown (``cad.render_parts``) and adds what the model knows of each
  board: the way its grain runs and which of its edges are banded (by role, as the cut list does).
* ``prepare`` writes the scene (``domain.render.scene``) and gives the command line (``Job``); the panel runs it with
  ``QProcess`` (the drawing stays usable), ``run`` waits for it (the command ``render_image``). On a graphics card that
  fails the render is made again on the processor.
* Blender is the user's own (4.2 or newer): the path set in the render settings, else found where it is usually
  installed or unzipped (``find_blender``).
"""
from dataclasses import dataclass, field
from datetime import datetime
import json
import logging
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Any

from mobilya.domain import render as model
from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.settings import PACKAGE_DIR

LOG = logging.getLogger("mobilya.render")
ROOT = PACKAGE_DIR / "data" / "render"
SCRIPT = ROOT / "freeniture_render.py"
MIN_VERSION = (4, 2)
DOWNLOAD = "https://www.blender.org/download/"
PREFERENCES = {"render_blender": "", "render_light": "studio", "render_camera": "three_quarter",
               "render_quality": "normal", "render_device": "auto", "render_looks": {}, "render_in_quote": True,
               "render_blend": False}
FOLDER = "Render"
LINE = re.compile(r"^FRN (\w+)\s*(.*)$")


# ---------------------------------------------------------------------------------------------- Blender
def _candidates() -> list[Path]:
    """Where Blender usually is: on the PATH, installed, or a portable copy unzipped in the user's folders."""
    found: list[Path] = []
    on_path = shutil.which("blender")
    if on_path:
        found.append(Path(on_path))
    home = Path.home()
    if os.name == "nt":
        roots = [Path(os.environ.get(name, "")) / "Blender Foundation" for name in ("ProgramFiles", "ProgramW6432")]
        roots += [Path(os.environ.get("LOCALAPPDATA", "")) / "Programs", Path(r"C:\ProgramData\chocolatey\lib"),
                  Path(os.environ.get("ProgramFiles(x86)", "")) / "Steam" / "steamapps" / "common"]
        roots += [home / folder for folder in ("Tools", "Apps", "Programs", "Downloads", "Desktop", "Documents")]
        for root in roots:
            if root.is_dir():
                found += sorted(root.glob("[Bb]lender*/blender.exe"), reverse=True)
                found += sorted(root.glob("[Bb]lender*/*/blender.exe"), reverse=True)
                found += sorted(root.glob("[Bb]lender*/tools/*/blender.exe"), reverse=True)
    elif sys.platform == "darwin":
        found += [Path("/Applications/Blender.app/Contents/MacOS/Blender"),
                  home / "Applications/Blender.app/Contents/MacOS/Blender"]
    else:
        found += [Path("/usr/bin/blender"), Path("/snap/bin/blender"), Path("/usr/local/bin/blender")]
        found += sorted(home.glob("blender*/blender"), reverse=True) + sorted(home.glob("*/blender*/blender"),
                                                                             reverse=True)
    return [p for p in dict.fromkeys(found) if p.is_file()]


_VERSIONS: dict[str, tuple[int, int] | None] = {}


def version(path: str | Path) -> tuple[int, int] | None:
    """Blender's version (major, minor), or None when it does not answer like Blender."""
    key = str(path)
    if key not in _VERSIONS:
        try:
            out = subprocess.run([key, "--version"], capture_output=True, text=True, timeout=60,
                                 encoding="utf-8", errors="replace", **_hidden())
            found = re.search(r"Blender (\d+)\.(\d+)", out.stdout)
            _VERSIONS[key] = (int(found.group(1)), int(found.group(2))) if found else None
        except (OSError, subprocess.SubprocessError):
            _VERSIONS[key] = None
    return _VERSIONS[key]


def find_blender(chosen: str = "") -> str:
    """The Blender to use: the one chosen in the render settings, else the newest found; "" when there is none."""
    if chosen:
        return chosen if Path(chosen).is_file() else ""
    for path in _candidates():
        found = version(path)
        if found and found >= MIN_VERSION:
            return str(path)
    return ""


def check_blender(path: str) -> str:
    """Why this Blender cannot render ("" when it can)."""
    if not path:
        return tr("Blender was not found. Download Blender 4.2 or newer (free) from {url} and choose blender.exe in "
                  "Settings ▸ Render settings.", url=DOWNLOAD)
    found = version(path)
    if found is None:
        return tr("{path} does not answer like Blender: choose blender.exe in Settings ▸ Render settings.", path=path)
    if found < MIN_VERSION:
        return tr("Blender {version} is too old: the render needs Blender {least} or newer ({url}).",
                  version=f"{found[0]}.{found[1]}", least=f"{MIN_VERSION[0]}.{MIN_VERSION[1]}", url=DOWNLOAD)
    return ""


def _hidden() -> dict[str, Any]:
    """No console window flashing up on Windows."""
    return {"creationflags": 0x08000000} if os.name == "nt" else {}


# ---------------------------------------------------------------------------------------------- the parts
def _vector(axes: list, letter: str) -> tuple[float, float, float]:
    return tuple(axes["XYZ".index(letter)])


def _board_axes(item: dict[str, Any]) -> dict[str, tuple]:
    """A board's thickness, length and width as world directions (the longer side of its face is its length; a tie
    keeps X, Y, Z — as the cut list)."""
    size = item["size"]
    thickness = item.get("thickness_axis") or "XYZ"[min(range(3), key=lambda i: size[i])]
    rest = sorted((a for a in "XYZ" if a != thickness), key=lambda a: -size["XYZ".index(a)])
    return {"t": _vector(item["axes"], thickness), "l": _vector(item["axes"], rest[0]),
            "w": _vector(item["axes"], rest[1])}


def _grain_and_bands(project: dict[str, Any]) -> dict[str, tuple[str, tuple[bool, bool]]]:
    """{FreeCAD name: (grain "l" / "w" / "", (edges along the length banded, along the width banded))} of the
    cabinets' panels and the bound parts' boards, from the model (by role, as the cut list reads them)."""
    found: dict[str, tuple[str, tuple[bool, bool]]] = {}
    for cabinet in project.get("cabinets") or []:
        try:
            from mobilya.domain.cabinet import Cabinet
            domain = {part.role: part for part in Cabinet.of(cabinet["parameters"]).parts()}
        except Exception:                       # a cabinet that cannot be read: plain boards
            continue
        for part in cabinet.get("parts") or []:
            meta = domain.get(part.get("role", ""))
            if meta is None:
                continue
            from dataclasses import replace
            actual = replace(meta, size=tuple(float(v) for v in part.get("size_mm", meta.size)),
                             thickness_axis=part.get("thickness_axis", meta.thickness_axis))
            length, width = actual.band_counts
            grain = {"length": "l", "width": "w"}.get(actual.grain_direction, "")
            found[part["name"]] = (grain, (length > 0, width > 0))
    for bound in project.get("bound") or []:
        for copy in bound.get("copies") or []:
            try:
                from mobilya.services.bound import board_of
                board = board_of(bound, copy)
                length, width = board.band_counts()
                found[copy["name"]] = ({"length": "l", "width": "w"}.get(board.grain(), ""), (length > 0, width > 0))
            except Exception:
                continue
    return found


def parts(cad: Any, document: str, project: dict[str, Any] | None) -> tuple[list[model.Part], dict | None]:
    """The shown parts of the document as the render's parts, and the 3D view's camera."""
    read = cad.render_parts(document)
    known = _grain_and_bands(project or {})
    found = []
    for item in read.get("parts") or []:
        kind = item["kind"]
        part = model.Part(item["name"], kind, item.get("material", ""), item["vertices"], item["triangles"],
                          owner=item.get("owner", ""))
        if kind in ("board", "front", "worktop", "solid") and item.get("axes") and item.get("size"):
            part.axes = _board_axes(item)
            grain, banded = known.get(item["name"]) or known.get(item.get("panel", ""), (
                "l" if kind in ("worktop", "solid") else "", (True, True) if kind != "board" else (True, False)))
            part.grain, part.banded = grain or "l", banded
        found.append(part)
    return found, read.get("view")


# ---------------------------------------------------------------------------------------------- the job
@dataclass
class Job:
    """A render to run: Blender's command line, the scene file and the images it writes."""
    command: list[str]
    scene: Path
    outputs: list[Path]
    options: model.Options
    started: float = field(default_factory=time.time)
    device: str = ""
    tried_cpu: bool = False
    shot: int = 1                               # the image being rendered (of a batch)

    def on_processor(self) -> "Job":
        """The same render on the processor (after a graphics card failed)."""
        data = json.loads(self.scene.read_text(encoding="utf-8"))
        data["device"] = "cpu"
        self.scene.write_text(json.dumps(data), encoding="utf-8")
        return Job(self.command, self.scene, self.outputs, self.options, tried_cpu=True)


def options_of(prefs: Any, **given: Any) -> model.Options:
    """The render's options: the ones given (a command's arguments), else the render settings'."""
    values = {name: given.get(name) or prefs.get(f"render_{name}", PREFERENCES[f"render_{name}"])
              for name in ("light", "camera", "quality", "device")}
    try:
        return model.Options(**values)
    except ValueError:
        return model.Options()


def output_folder(output_dir: Path, project_name: str) -> Path:
    stem = re.sub(r"[^\w\-]+", "_", project_name or "proje").strip("_") or "proje"
    return output_dir / FOLDER / stem


DECORS = "decors"                   # the data folder's decor photos (the material library's ``photo``)


def store_photo(data_dir: Path, source: Path, material: str) -> str:
    """A decor photo copied into the data folder's decors under the material's name (it stays when the original is
    moved); its file name."""
    if source.suffix.lower() not in (".jpg", ".jpeg", ".png") or not source.is_file():
        raise FurnitureError(tr("A decor photo is a .jpg or .png file: {path}", path=str(source)))
    folder = Path(data_dir) / DECORS
    folder.mkdir(parents=True, exist_ok=True)
    stem = re.sub(r"[^\w\-]+", "_", material).strip("_") or "decor"
    name = f"{stem}{source.suffix.lower()}"
    if source.resolve() != (folder / name).resolve():
        shutil.copyfile(source, folder / name)
    return name


def decors_of(catalog: Any, data_dir: Path | None) -> dict[str, model.Decor]:
    """The material library for the render: {lower-case name: Decor}, a decor photo as a whole path."""
    found = {}
    every = catalog.materials() if hasattr(catalog, "materials") else getattr(catalog, "board_materials", None)
    for material in every or []:
        photo = getattr(material, "photo", "")
        if photo and not Path(photo).is_absolute() and data_dir is not None:
            photo = str(Path(data_dir) / DECORS / photo)
        found[" ".join(material.name.split()).casefold()] = model.Decor(
            material.hex, material.grain, photo if photo and Path(photo).is_file() else "",
            getattr(material, "size", 0.0))
    from mobilya.domain.material_names import renamed
    for old, today in renamed().items():        # December 2026: a model built before still names a maker's decor
        if old not in found and (look := found.get(today.casefold())) is not None:
            found[old] = look
    return found


def prepare(cad: Any, document: str, project: dict[str, Any] | None, options: model.Options, prefs: Any,
            output_dir: Path, project_name: str = "", looks: dict[str, str] | None = None, catalog: Any = None,
            data_dir: Path | None = None) -> Job:
    """The scene file of the document and the command that renders it (refused with the reason when there is nothing
    to render or no usable Blender); ``catalog``: its material library gives the materials' colours and photos."""
    blender = find_blender(str(prefs.get("render_blender", "") or ""))
    problem = check_blender(blender)
    if problem:
        raise FurnitureError(problem)
    found, view = parts(cad, document, project)
    if not any(p.kind != "wall" for p in found):
        raise FurnitureError(tr("There is nothing to render: make a cabinet, a piece or a canvas first."))
    folder = output_folder(output_dir, project_name)
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    outputs = [folder / f"{stamp}_{name}.png" for name in options.cameras()]
    work = Path(tempfile.mkdtemp(prefix="freeniture_render_"))
    chosen = {**dict(prefs.get("render_looks", {}) or {}), **(looks or {})}
    blend = str(folder / f"{stamp}.blend") if prefs.get("render_blend", False) else ""
    if data_dir is not None:            # November 2026: the makers' decor photos of the materials used, fetched now
        from mobilya.services import decors
        if decors.allowed(prefs):
            decors.fetch_all(decors.used({p.material for p in found}), data_dir)
    data = model.scene(found, options, [str(p) for p in outputs], str(ROOT / "textures"), str(ROOT / "hdri"),
                       view, chosen, blend, decors_of(catalog, data_dir))
    scene = work / "scene.json"
    scene.write_text(json.dumps(data), encoding="utf-8")
    command = [blender, "-b", "--factory-startup", "-noaudio", "-P", str(SCRIPT), "--", str(scene)]
    return Job(command, scene, outputs, options)


def progress(line: str, job: Job) -> tuple[float | None, str]:
    """(share done 0…1 or None, words) of a line Blender printed."""
    found = LINE.match(line.strip())
    if not found:
        return None, ""
    what, rest = found.groups()
    shots = len(job.outputs)
    if what == "DEVICE":
        job.device = rest
        return None, tr("Rendering on {device}", device=rest.replace("GPU ", tr("the graphics card") + " ")
                        if rest.startswith("GPU") else tr("the processor"))
    if what == "BUILD":
        return 0.02, tr("Building the scene…")
    if what in ("SHOT", "SAMPLE"):
        numbers = re.match(r"(\d+)/(\d+)", rest)
        if numbers:
            done, total = int(numbers.group(1)), max(int(numbers.group(2)), 1)
            if what == "SHOT":
                job.shot = done
                return 0.05 + 0.95 * (done - 1) / shots, tr("Image {number} of {count}", number=done, count=shots)
            share = (job.shot - 1 + done / total) / shots
            return 0.05 + 0.95 * share, tr("Rendering: {done}/{total} samples", done=done, total=total)
    if what == "ERROR":
        return None, rest
    return None, ""


def run(job: Job, timeout: float = 3600.0) -> Job:
    """Render and wait (the command ``render_image``); a graphics card that fails gives way to the processor."""
    try:
        out = subprocess.run(job.command, capture_output=True, text=True, encoding="utf-8", errors="replace",
                             timeout=timeout, **_hidden())
    except subprocess.TimeoutExpired as exc:
        raise FurnitureError(tr("The render took too long and was stopped: try the draft quality.")) from exc
    for line in out.stdout.splitlines():
        progress(line, job)
    if out.returncode != 0 or not all(p.is_file() for p in job.outputs):
        LOG.warning("Blender failed (%s): %s", out.returncode, out.stdout[-4000:] + out.stderr[-2000:])
        if not job.tried_cpu and job.device.startswith("GPU"):
            return run(job.on_processor(), timeout)
        error = next((LINE.match(l).group(2) for l in out.stdout.splitlines() if l.startswith("FRN ERROR")), "")
        raise FurnitureError(tr("The render failed: {reason}. Details are in the Freeniture log file.",
                                reason=error or tr("Blender stopped")))
    return job


def last_render(output_dir: Path, project_name: str) -> Path | None:
    """The newest image rendered for a project (for the quote), or None."""
    folder = output_folder(output_dir, project_name)
    images = sorted(folder.glob("*.png"), key=lambda p: p.stat().st_mtime) if folder.is_dir() else []
    return images[-1] if images else None


def materials(project: dict[str, Any] | None) -> list[str]:
    """The board materials of the project (for the looks of the render settings)."""
    found: list[str] = []
    for cabinet in (project or {}).get("cabinets") or []:
        found += [p.get("material", "") for p in cabinet.get("parts") or []]
    for bound in (project or {}).get("bound") or []:
        found += [c.get("material", "") for c in bound.get("copies") or []]
    found += [w.get("material", "") for w in (project or {}).get("worktops") or []]
    return sorted({m for m in found if m})
