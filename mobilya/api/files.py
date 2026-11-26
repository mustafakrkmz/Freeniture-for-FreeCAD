"""Where exports go, and the rule that nothing is overwritten silently.

The writers of ``mobilya.services`` and ``mobilya.ui`` create their files exclusively. The panel asks
before replacing a file and keeps the old one as ``<name>.bak``; commands cannot ask, so they refuse an
existing target unless the caller passes ``overwrite: true`` — then the old file (or folder) is renamed to
a free ``.bak`` name first, exactly like the panel; if writing fails, what was half written is removed and the old
file put back (quality round, N4). Pure Python.
"""
from pathlib import Path
from typing import Any, Callable

from mobilya.i18n import tr
from .registry import ApiError


# File extensions a target name may carry by mistake (replaced by the right one); anything else after a dot is part
# of the name.
FILE_SUFFIXES = frozenset({".csv", ".pdf", ".json", ".fcstd", ".fcstd1", ".step", ".stp", ".dxf", ".svg", ".nc",
                           ".gcode", ".tap", ".ngc", ".mpr", ".txt", ".xml", ".png", ".jpg", ".jpeg", ".zip", ".xls",
                           ".xlsx", ".ods", ".doc", ".docx", ".html", ".htm", ".md", ".bak", ".tmp"})


def free_name(path: Path) -> Path:
    """``path`` itself, or with " (2)", " (3)"... before the suffix when it is taken (as in the panel)."""
    if not path.exists():
        return path
    number = 2
    while True:
        candidate = path.with_name(f"{path.stem} ({number}){path.suffix}")
        if not candidate.exists():
            return candidate
        number += 1


def backup_name(path: Path) -> Path:
    return free_name(path.with_name(path.name + ".bak"))


def resolve(session: Any, raw: str, suffixes: tuple[str, ...] = ()) -> Path:
    """An absolute target: a relative path is taken from the output folder; a wrong suffix is replaced."""
    path = Path(str(raw)).expanduser()
    if not path.is_absolute():
        path = Path(session.settings.output_dir) / path
    if suffixes and path.suffix.lower() not in suffixes:
        # Quality round (P5): "teklif v1.2" or "Mutfak.2024" keep their name and get the suffix added; only a real
        # file extension ("kesim.txt") is replaced.
        known = path.suffix.lower() in FILE_SUFFIXES
        path = path.with_suffix(suffixes[0]) if known else path.with_name(path.name + suffixes[0])
    return path.resolve()


def plan(path: Path, overwrite: bool) -> dict[str, Any]:
    """What writing ``path`` would do; refused when it exists and ``overwrite`` is not given."""
    exists = path.exists()
    if exists and not overwrite:
        raise ApiError(tr("'{name}' already exists; nothing was overwritten. Pass overwrite: true to replace it (the "
                          "old file is then kept as '{backup}').", name=path.name, backup=backup_name(path).name),
                       "exists")
    return {"path": str(path), "exists": exists, "backup": str(backup_name(path)) if exists else None}


def write(path: Path, overwrite: bool, writer: Callable[[Path], Any]) -> tuple[Any, str | None]:
    """Run ``writer(path)`` after keeping an existing target as .bak; returns (its result, the backup)."""
    plan(path, overwrite)
    backup = None
    if path.exists():
        backup = backup_name(path)
        try:
            path.rename(backup)
        except OSError as exc:
            raise ApiError(tr("The file could not be written; check the folder permissions."), "failed") from exc
    try:
        result = writer(path)
    except BaseException:
        # Quality round (N4): whatever the failed writer left under the name (a half folder, a part of a file) goes,
        # and the old file or folder goes back where it was. Nothing at ``path`` is the user's now: the old one was
        # moved to the backup name, or there was none.
        discard(path)
        if backup is not None and not path.exists():
            backup.rename(path)
        raise
    return result, str(backup) if backup is not None else None


def discard(path: Path) -> None:
    """Remove a half-written target (file or folder); a target that cannot be removed is left."""
    import shutil
    try:
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
        elif path.exists() or path.is_symlink():
            path.unlink()
    except OSError:
        pass
