"""Document-level operations: projects are FreeCAD documents that contain cabinets."""
from pathlib import Path
from typing import Any, Iterable
from uuid import uuid4

from mobilya.i18n import tr
from .cabinets import cabinet_roots
from .document_ops import document
from . import fittings, holes, worktops

PROJECT_KIND = "furniture_project"


def unnamed_label(taken: Iterable[str]) -> str:
    """What a project is called until it is saved: "New project", "New project 2"… beside the ones open."""
    taken, name, number = set(taken), tr("New project"), 2
    label = name
    while label in taken:
        label, number = f"{name} {number}", number + 1
    return label


def new_project(label: str = "") -> str:
    import FreeCAD
    label = str(label)[:120] or unnamed_label(d.Label for d in FreeCAD.listDocuments().values())
    doc = FreeCAD.newDocument(f"Mobilya_{uuid4().hex[:8]}")
    doc.Label = label
    doc.UndoMode = 1
    return doc.Name


def activate_document(name: str) -> None:
    import FreeCAD
    doc = document(name)
    FreeCAD.setActiveDocument(doc.Name)
    if not FreeCAD.GuiUp:       # FreeCADCmd (batch jobs): no window to bring forward
        return
    import FreeCADGui
    gui_doc = FreeCADGui.getDocument(doc.Name)
    if gui_doc is not None:
        FreeCADGui.ActiveDocument = gui_doc


def open_document(path: str) -> str:
    import FreeCAD
    target = Path(path)
    if not target.is_absolute() or target.suffix.lower() != ".fcstd" or not target.is_file():
        raise ValueError(tr("Choose an existing .FCStd file."))
    for doc in FreeCAD.listDocuments().values():
        if doc.FileName and Path(doc.FileName).resolve() == target.resolve():
            activate_document(doc.Name)
            return doc.Name
    doc = FreeCAD.openDocument(str(target))
    activate_document(doc.Name)
    return doc.Name


def _check_target(path: str, suffixes: set[str], kind: str) -> Path:
    target = Path(path)
    if not target.is_absolute() or target.suffix.lower() not in suffixes:
        raise ValueError(tr("An absolute {kind} path is required.", kind=kind))
    if target.exists():
        raise RuntimeError(tr("The file already exists; nothing was overwritten."))
    if not target.parent.is_dir():
        raise RuntimeError(tr("The target folder does not exist."))
    return target


def save_document(name: str, path: str) -> str:
    doc = document(name)
    target = _check_target(path, {".fcstd"}, ".FCStd")
    if doc.recompute() is False:
        raise RuntimeError(tr("Recompute failed before saving."))
    doc.saveAs(str(target))
    if not target.is_file() or target.stat().st_size == 0:
        raise RuntimeError(tr("The FCStd file could not be verified."))
    return str(target)


def save_in_place(name: str) -> str:
    doc = document(name)
    if not doc.FileName:
        raise RuntimeError(tr("The project has not been saved yet; use Save As."))
    if doc.recompute() is False:
        raise RuntimeError(tr("Recompute failed before saving."))
    doc.save()
    target = Path(doc.FileName)
    if not target.is_file() or target.stat().st_size == 0:
        raise RuntimeError(tr("The FCStd file could not be verified."))
    return str(target)


def document_info(name: str) -> dict[str, Any]:
    doc = document(name)
    return {"document": doc.Name, "label": doc.Label, "file": doc.FileName or ""}


# Stage E1: the project code at the start of every production ID lives in the document's own
# metadata (saved in the FCStd, readable without Freeniture: Document.Meta["MobilyaProjectCode"]).
PROJECT_CODE_KEY = "MobilyaProjectCode"


def project_code(doc: Any) -> str:
    meta = getattr(doc, "Meta", None) or {}
    return str(meta.get(PROJECT_CODE_KEY, ""))


def set_production_number(name: str, root_name: str, number: int) -> int:
    """Stage E6: an imported cabinet or piece keeps the unit number of its production ID.

    E+: the document's counter moves past it, and a number another object has is refused.
    """
    from . import numbering
    doc = document(name)
    root = doc.getObject(root_name)
    if root is None or not root.isDerivedFrom("App::Part") or numbering.unit_of(root) is None:
        raise RuntimeError(tr("Cabinet not found; the document may have been closed."))
    numbering.freeze(doc)
    return numbering.set_number(doc, root, int(number))


def upgrade_numbers(name: str) -> bool:
    """E+: freeze the production numbers of an older file (no Undo step; nothing when up to date).

    Also brings older cabinets up to date: a cabinet under a sink or hob gets its top rails (one Undo step)."""
    from . import cabinets, numbering
    doc = document(name)
    frozen = numbering.freeze(doc)
    return cabinets.upgrade_cabinets(doc) or frozen


def set_project_code(name: str, code: str) -> str:
    from mobilya.domain.production import clean_project_code
    doc = document(name)
    code = clean_project_code(code)
    if project_code(doc) != code:
        meta = dict(getattr(doc, "Meta", None) or {})
        meta[PROJECT_CODE_KEY] = code
        doc.Meta = meta
    return code


def set_production_rules(name: str, text: str) -> str:
    """The project's own production rules (a set and its rules as JSON, "" = none) in the document's metadata: saved
    with the file, readable without Freeniture."""
    from mobilya.services.production_rules import PROJECT_KEY
    doc = document(name)
    meta = dict(getattr(doc, "Meta", None) or {})
    if meta.get(PROJECT_KEY, "") != text:
        if text:
            meta[PROJECT_KEY] = text
        else:
            meta.pop(PROJECT_KEY, None)
        doc.Meta = meta
    return text


def set_drawing_sheets(name: str, text: str) -> str:
    """November 2026: the project's drawing sheets (``services.sheets``, JSON, "" = none) in the document's metadata,
    like its production rules: saved with the file, readable without Freeniture."""
    from mobilya.services.sheets import META_KEY, Sheets
    text = Sheets.from_json(text).text() if text else ""
    doc = document(name)
    meta = dict(getattr(doc, "Meta", None) or {})
    if meta.get(META_KEY, "") != text:
        if text:
            meta[META_KEY] = text
        else:
            meta.pop(META_KEY, None)
        doc.Meta = meta
    return text


def set_assembly_notes(name: str, text: str) -> str:
    """November 2026: the user's own notes in the assembly guide, page by page (``services.assembly_notes``, JSON,
    "" = none) in the document's metadata, saved with the file."""
    from mobilya.services.assembly_notes import META_KEY, read
    from mobilya.services.assembly_notes import text as written
    text = written(read(text))
    doc = document(name)
    meta = dict(getattr(doc, "Meta", None) or {})
    if meta.get(META_KEY, "") != text:
        if text:
            meta[META_KEY] = text
        else:
            meta.pop(META_KEY, None)
        doc.Meta = meta
    return text


def set_project_defaults(name: str, text: str) -> str:
    """November 2026: the project's own starting values for new cabinets (``services.defaults``, JSON, "" = none) in
    the document's metadata, like the project's production rules. Cabinets already made never change by it."""
    from mobilya.services.defaults import PROJECT_META
    doc = document(name)
    meta = dict(getattr(doc, "Meta", None) or {})
    if meta.get(PROJECT_META, "") != text:
        if text:
            meta[PROJECT_META] = text
        else:
            meta.pop(PROJECT_META, None)
        doc.Meta = meta
    return text


def export_step(name: str, path: str) -> str:
    doc = document(name)
    target = _check_target(path, {".step", ".stp"}, ".step")
    roots = cabinet_roots(doc)
    from . import bound
    boards = bound.export_objects(doc)     # stage BP1: bound parts
    if not roots and not boards:
        raise RuntimeError(tr("There is no cabinet to export."))
    doc.recompute()
    # Only what is shown: drilled cuts instead of their hidden panels, fittings and worktops; never the drill tools.
    shown = [obj for root in roots for obj in holes.shown_objects(root) + list(fittings.objects(root).values())]
    _export_in_place(shown + worktops.shown(doc) + boards, str(target))
    if not target.is_file() or target.stat().st_size == 0:
        raise RuntimeError(tr("The STEP file could not be verified."))
    return str(target)


def _export_in_place(objects: list[Any], path: str) -> None:
    """STEP of the objects where they stand in the room. The parts live in their cabinet's (piece's, bound part's)
    App::Part, and an object exported on its own loses that placement; each one is exported as a copy of its shape
    at its global placement, from a hidden throw-away document, so the project's own document is not touched."""
    import FreeCAD
    import Import
    active = FreeCAD.ActiveDocument
    temp = FreeCAD.newDocument("MobilyaStepExport", "MobilyaStepExport", True, True)
    try:
        copies = []
        for obj in objects:
            shape = obj.Shape.copy()
            shape.Placement = obj.getGlobalPlacement()
            copy = temp.addObject("Part::Feature", obj.Name)
            copy.Label = obj.Label
            copy.Shape = shape
            copies.append(copy)
        Import.export(copies, path)
    finally:
        FreeCAD.closeDocument(temp.Name)
        if active is not None and active.Name in FreeCAD.listDocuments():
            FreeCAD.setActiveDocument(active.Name)


def reopen_document(name: str, path: str) -> str:
    """Close a saved project and load it again from disk (used by acceptance tests)."""
    import FreeCAD
    doc = document(name)
    target = Path(path).resolve()
    if not doc.FileName or Path(doc.FileName).resolve() != target or not target.is_file():
        raise RuntimeError(tr("The document is not saved at this path."))
    FreeCAD.closeDocument(doc.Name)
    reopened = FreeCAD.openDocument(str(target))
    return reopened.Name


# Quality round (M2): a check-only batch builds on a hidden, throw-away copy of the project. It is never shown,
# never saved under the user's name and closed afterwards; the user's documents and the active one stay as they were.
SCRATCH_PREFIX = "MobilyaCheck_"


def scratch_document(source: str | None = None, path: str | None = None) -> str:
    """A hidden copy of the open document ``source``, of the project file ``path``, or a new empty one."""
    import FreeCAD
    import shutil
    import tempfile
    active = FreeCAD.ActiveDocument.Name if FreeCAD.ActiveDocument is not None else None
    try:
        if source is None and path is None:
            doc = FreeCAD.newDocument(f"{SCRATCH_PREFIX}{uuid4().hex[:8]}", hidden=True)
        else:
            copy = Path(tempfile.mkdtemp(prefix="mobilya_check_")) / f"{SCRATCH_PREFIX}{uuid4().hex[:8]}.FCStd"
            if source is not None:
                document(source).saveCopy(str(copy))
            else:
                target = Path(path)
                if not target.is_absolute() or target.suffix.lower() != ".fcstd" or not target.is_file():
                    raise ValueError(tr("Choose an existing .FCStd file."))
                shutil.copyfile(target, copy)
            doc = FreeCAD.openDocument(str(copy), hidden=True)
        doc.UndoMode = 1
        return doc.Name
    finally:
        if active is not None and active in FreeCAD.listDocuments():
            FreeCAD.setActiveDocument(active)


def close_scratch(name: str) -> None:
    """Close a throw-away copy made by ``scratch_document`` and delete its temporary file."""
    import FreeCAD
    import shutil
    if not name.startswith(SCRATCH_PREFIX) or name not in FreeCAD.listDocuments():
        return
    file = FreeCAD.getDocument(name).FileName
    FreeCAD.closeDocument(name)
    if file and Path(file).parent.name.startswith("mobilya_check_"):
        shutil.rmtree(Path(file).parent, ignore_errors=True)
