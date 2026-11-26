"""Batch production: run a JSON list of commands, from FreeCAD's Python console or from FreeCADCmd.

A batch file is a list of steps, or an object with ``steps`` (and optionally ``stop_on_error``)::

    {"format": "mobilya-batch", "steps": [
        {"command": "project_new", "args": {"label": "Order 42", "code": "S42"}},
        {"command": "cabinet_create", "args": {"preset": "kitchen_base", "spec": {"width": 450}}, "repeat": 4},
        {"command": "export_cutlist_csv", "args": {"path": "order42_cut_list.csv"}},
        {"command": "project_save", "args": {"path": "order42.FCStd"}}]}

Every step is validated and run exactly like a single command (one Undo step per model change); the
batch stops at the first refused step unless ``stop_on_error`` is false. In FreeCAD's Python console::

    from mobilya.api.runner import run_file
    run_file(r"C:\\jobs\\order42.json")

Headless (no window)::

    freecadcmd tools/mobilya_headless.py --pass C:\\jobs\\order42.json [-- --dry-run]

Without FreeCAD only the read-only commands and previews (dry runs) work.
"""
import json
from pathlib import Path
import sys
from typing import Any, Iterable

from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from .registry import ApiError, catalogue
from .session import Session

BATCH_FORMAT = "mobilya-batch"
MAX_REPEAT = 500


def read_steps(source: Any) -> tuple[list[dict[str, Any]], bool]:
    """(steps, stop_on_error) from a path, JSON text, a list or a dict."""
    if isinstance(source, Path) or (isinstance(source, str) and not source.lstrip().startswith(("[", "{"))):
        try:
            source = Path(source).read_text(encoding="utf-8")
        except OSError as exc:
            raise ApiError(tr("The file could not be read."), "invalid_arguments") from exc
    if isinstance(source, str):
        try:
            source = json.loads(source)
        except json.JSONDecodeError as exc:
            raise ApiError(tr("This is not a JSON file."), "invalid_arguments") from exc
    stop = True
    if isinstance(source, dict):
        if source.get("format", BATCH_FORMAT) != BATCH_FORMAT:
            raise ApiError(tr("This is not a Freeniture batch file."), "invalid_arguments")
        stop = bool(source.get("stop_on_error", True))
        source = source.get("steps")
    if not isinstance(source, list) or not all(isinstance(step, dict) and isinstance(step.get("command"), str)
                                               for step in source):
        raise ApiError(tr("A batch is a list of steps, each with a command and its arguments."), "invalid_arguments")
    return source, stop


def run_batch(steps: Any, session: Session | None = None, stop_on_error: bool | None = None,
              dry_run: bool = False) -> dict[str, Any]:
    """Run every step in order; returns ``{"ok", "document", "results"}`` (JSON-ready)."""
    steps, stop = read_steps(steps)
    if stop_on_error is not None:
        stop = stop_on_error
    session = session or default_session()
    if dry_run:
        return _check_batch(steps, session, stop)
    results = []
    ok = True
    for index, step in enumerate(steps, 1):
        repeat = step.get("repeat", 1)
        if isinstance(repeat, bool) or not isinstance(repeat, int) or not 1 <= repeat <= MAX_REPEAT:
            result = {"ok": False, "command": step["command"], "code": "invalid_arguments",
                      "error": tr("repeat must be a whole number from 1 to {maximum}.", maximum=MAX_REPEAT)}
            results.append({"step": index, **result})
            ok = False
            if stop:
                break
            continue
        for _ in range(repeat):
            result = session.run(step["command"], step.get("args") or {}, dry_run or bool(step.get("dry_run")))
            results.append({"step": index, **result})
            if not result["ok"]:
                ok = False
                break
        if not ok and stop:
            break
    return {"ok": ok, "document": session.document, "steps": len(steps), "results": results}


DOCUMENT_STEPS = ("project_new", "project_open", "project_select")


def _check_batch(steps: list[dict[str, Any]], session: Session, stop: bool) -> dict[str, Any]:
    """Quality round (M2): "check only". Inside FreeCAD the steps build on a hidden, throw-away copy of the project
    (or a new empty one after project_new, a copy of the file after project_open): the model steps are really run
    there, so "3 × kitchen_base" places three cabinets side by side; the export and save steps are previews (no file
    is written). The copies are closed at the end; the user's documents are never touched. Without FreeCAD the
    document steps are only checked and reported, and the other steps are previewed one by one."""
    from .registry import EXPORT, MODEL, get
    cad = session.cad
    scratch = cad is not None and hasattr(cad, "scratch_document")
    check = Session(cad, None, session.settings, session._catalog)
    opened: list[str] = []
    results, ok, skipped = [], True, 0
    active = cad.active_document() if scratch and hasattr(cad, "active_document") else None

    def copy_of(source: str | None = None, path: Any = None) -> str:
        document = cad.scratch_document(source, path)
        opened.append(document)
        return document

    try:
        if scratch and session.document and session.document in cad.inspect_environment()["documents"]:
            check.document = copy_of(session.document)
        for index, step in enumerate(steps, 1):
            name, args = step["command"], step.get("args") or {}
            repeat = step.get("repeat", 1)
            if isinstance(repeat, bool) or not isinstance(repeat, int) or not 1 <= repeat <= MAX_REPEAT:
                results.append({"step": index, "ok": False, "command": name, "code": "invalid_arguments",
                                "error": tr("repeat must be a whole number from 1 to {maximum}.", maximum=MAX_REPEAT)})
                ok = False
                if stop:
                    break
                continue
            for _ in range(repeat):
                if name in DOCUMENT_STEPS:
                    result = _check_document_step(check, session, name, args, copy_of if scratch else None)
                else:
                    try:
                        access = get(name).access
                    except ApiError:
                        access = None
                    real = scratch and check.document is not None and access == MODEL
                    result = check.run(name, args, dry_run=access in (MODEL, EXPORT) and not real)
                    if result["ok"] and access in (MODEL, EXPORT):
                        result["dry_run"] = True
                    if not scratch and not result["ok"] and result.get("code") in ("no_freecad", "no_document"):
                        # Without FreeCAD there is no project to check this step on: said, not counted as refused.
                        result = {"ok": True, "command": name, "dry_run": True, "skipped": True,
                                  "note": tr("Not checked: this step needs the project in FreeCAD (run the check with "
                                             "FreeCADCmd).")}
                        skipped += 1
                result["document"] = session.document
                results.append({"step": index, **result})
                if not result["ok"]:
                    ok = False
                    break
            if not ok and stop:
                break
    finally:
        for document in opened:
            try:
                cad.close_scratch(document)
            except Exception:  # noqa: BLE001 - a copy that cannot be closed is left hidden, never saved
                pass
        # A model step on a copy may have made it the active document: FreeCAD shows the user's one again.
        if active is not None and hasattr(cad, "activate_document") \
                and active in cad.inspect_environment()["documents"]:
            try:
                cad.activate_document(active)
            except Exception:  # noqa: BLE001 - the check's report matters more than the active tab
                pass
    return {"ok": ok, "document": session.document, "steps": len(steps), "results": results, "dry_run": True,
            "not_checked": skipped}


def _check_document_step(check: Session, session: Session, name: str, args: dict[str, Any], copy_of: Any
                         ) -> dict[str, Any]:
    """project_new / project_open / project_select in a check-only batch: validated, reported, and (inside FreeCAD)
    followed by a throw-away copy the next steps build on."""
    from . import files
    from .registry import get
    try:
        values = get(name).validate(check, args)
        if name == "project_new":
            would = {"would": "create a new project", "label": values.get("label", "")}
            if copy_of is not None:
                check.document = copy_of()
                if values.get("code"):
                    would["code"] = check.cad.set_project_code(check.document, values["code"])
        elif name == "project_open":
            path = files.resolve(check, values["path"])
            if not path.is_file():
                raise ApiError(tr("Choose an existing .FCStd file."), "not_found")
            would = {"would": "open the project", "path": str(path)}
            if copy_of is not None:
                check.document = copy_of(None, path)
                if hasattr(check.cad, "upgrade_numbers"):
                    check.cad.upgrade_numbers(check.document)
        else:
            if check.cad is None or values["document"] not in check.cad.inspect_environment()["documents"]:
                raise ApiError(tr("The project was closed in FreeCAD; open it again."), "not_found")
            would = {"would": "work on the project", "document": values["document"]}
            if copy_of is not None:
                check.document = copy_of(values["document"])
        check.changed()
    except ApiError as exc:
        return {"ok": False, "command": name, "code": exc.code, "error": str(exc)}
    except (FurnitureError, ValueError, OSError) as exc:
        return {"ok": False, "command": name, "code": "failed", "error": str(exc)}
    return {"ok": True, "command": name, "dry_run": True, "result": would}


def default_session() -> Session:
    """FreeCAD's model when FreeCAD is loaded (the console or FreeCADCmd), pure Python otherwise."""
    if "FreeCAD" in sys.modules:
        return Session.freecad(document=None)
    return Session()


def run_file(path: str | Path, dry_run: bool = False, document: str | None = None) -> dict[str, Any]:
    """Run a batch file in the running FreeCAD (new project unless ``document`` or a step chooses one)."""
    session = default_session()
    if document:
        session.document = document
    return run_batch(Path(path), session, dry_run=dry_run)


def write_new(target: Path, text: str) -> Path | None:
    """Quality round (P1): write ``text`` to ``target``; an existing file is never overwritten silently, it is kept
    beside it as ``<name>.bak`` (a free name). Returns the backup, or None."""
    from .files import backup_name
    target.parent.mkdir(parents=True, exist_ok=True)
    backup = None
    if target.exists():
        backup = backup_name(target)
        target.rename(backup)
    try:
        with target.open("x", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    except BaseException:
        if backup is not None and not target.exists():
            backup.rename(target)
        raise
    return backup


def write_catalogue(path: str | Path) -> str:
    """``commands.json``: every command, its JSON Schema and its texts in English and Turkish (an existing file is
    kept as ``<name>.bak``)."""
    target = Path(path)
    write_new(target, json.dumps(catalogue(), ensure_ascii=False, indent=1) + "\n")
    return str(target)


def main(arguments: Iterable[str] | None = None) -> int:
    """``batch.json [--dry-run] [--out result.json]`` (FreeCADCmd: after ``--pass``)."""
    arguments = list(sys.argv[1:] if arguments is None else arguments)
    if "--pass" in arguments:
        arguments = arguments[arguments.index("--pass") + 1:]
    dry_run = "--dry-run" in arguments
    out = None
    if "--out" in arguments:
        position = arguments.index("--out")
        out = arguments[position + 1] if position + 1 < len(arguments) else None
        del arguments[position:position + 2]
    files = [a for a in arguments if not a.startswith("--")]
    if len(files) != 1:
        print("usage: batch.json [--dry-run] [--out result.json]")
        return 2
    try:
        report = run_file(files[0], dry_run)
    except ApiError as exc:
        report = {"ok": False, "error": str(exc), "code": exc.code, "results": []}
    text = json.dumps(report, ensure_ascii=False, indent=1)
    if out:
        write_new(Path(out), text + "\n")
    print_json(report, text)
    return 0 if report["ok"] else 1


def print_json(value: Any, text: str) -> None:
    """``text`` on stdout; a console or pipe that cannot show every sign (a Turkish Windows code page and "▸") gets
    the same JSON with ``\\u`` escapes instead of an error after the work is done."""
    try:
        print(text)
    except UnicodeEncodeError:
        print(json.dumps(value, ensure_ascii=True, indent=1))
