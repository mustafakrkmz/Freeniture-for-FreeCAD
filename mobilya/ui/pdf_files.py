"""How every PDF writer puts its file in place: painted into a temporary file, then published.

A PDF is painted into a hidden temporary file next to the target and then published under the
target name, never replacing a file that is already there (not even one that appeared while the
PDF was being painted). Publishing is a hard link where the file system has them; FAT32/exFAT
sticks and some network shares do not, so the file is then copied into a newly created target
(exclusive creation keeps the never-overwrite promise). The temporary file is removed whatever
happens, also when painting fails. No Qt here: the writers own the painting.
"""
from contextlib import contextmanager
import os
from pathlib import Path
import shutil
from typing import Iterator
from uuid import uuid4

from mobilya.errors import FurnitureError
from mobilya.i18n import tr


def _exists() -> FurnitureError:
    return FurnitureError(tr("The PDF file already exists; choose another name."))


@contextmanager
def temporary_pdf(target: Path) -> Iterator[Path]:
    """A hidden temporary path next to ``target``; the file is deleted on leaving, whatever happened."""
    temporary = target.with_name(f".{target.stem}_{uuid4().hex[:8]}.pdf")
    try:
        yield temporary
    finally:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass    # still open (painting failed half-way on Windows): never hide the real error


def publish(temporary: Path, target: Path) -> None:
    """Make the finished ``temporary`` file appear as ``target``; an existing ``target`` is never replaced."""
    try:
        os.link(temporary, target)
        return
    except FileExistsError as exc:
        raise _exists() from exc
    except OSError:
        pass        # no hard links on this file system: copy into a new file instead
    try:
        stream = open(target, "xb")
    except FileExistsError as exc:
        raise _exists() from exc
    try:
        with stream, open(temporary, "rb") as source:
            shutil.copyfileobj(source, stream)
    except BaseException:
        target.unlink(missing_ok=True)      # created above by this call: never leave half a PDF
        raise
