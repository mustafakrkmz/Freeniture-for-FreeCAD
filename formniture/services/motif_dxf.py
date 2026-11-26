"""A pattern from a DXF drawing (November 2026): Formniture's "Own pattern ▸ From DXF…".

Draw the pattern in any CAD program, in millimetres (inches when the file says so), with lines, arcs, circles and
polylines; save it as DXF. The drawing's pieces are joined end to end into lines the tool follows (a line whose ends
meet is closed), moved to (0, 0) and kept at their own size; on a door the design places it by parameters (fitted,
stretched or at its own size, copies, margin: ``domain.motifs.place``). Splines and texts are left out (named in the
warnings). Pure Python.
"""
from pathlib import Path

from mobilya.i18n import tr
from mobilya.services.cutter_dxf import CutterDxfError, read_segments
from formniture.domain import motifs


def motif_from_text(name: str, text: str) -> tuple:
    """(Motif, warnings) from a DXF file's text; a translated ValueError when it has nothing to draw."""
    try:
        segments, warnings = read_segments(text)
    except CutterDxfError as exc:
        raise ValueError(str(exc)) from None
    return motifs.from_segments(name, segments), warnings


def read_motif(path: Path, name: str = "") -> tuple:
    """(Motif, warnings) from a DXF file; the pattern is named after the file unless a name is given."""
    path = Path(path)
    if path.suffix.lower() != ".dxf" or not path.is_file():
        raise ValueError(tr("Choose a DXF file."))
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise ValueError(tr("The file cannot be read: {reason}", reason=str(exc))) from None
    return motif_from_text(name or path.stem, text)


__all__ = ["motif_from_text", "read_motif"]
