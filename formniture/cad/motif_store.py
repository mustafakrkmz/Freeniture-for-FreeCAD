"""Own patterns in FreeCAD (November 2026): one drawn in the Sketcher, and the patterns kept with a document.

``from_shape`` makes a pattern of a sketch (or any object with edges lying in a plane, e.g. a drawing made with the
Draft workbench): its edges cut into short pieces (arcs within 0.05 mm), seen in the sketch's own plane, joined into
the lines a tool follows. ``store`` writes the patterns a design names into the document (its ``Meta``), so a
document carries them to another computer; ``_from_documents`` finds a pattern in the open documents when the
workshop's library has none of that name (``domain.motifs.add_loader``). FreeCAD only.
"""
from typing import Any

from formniture.domain import motifs

META = "FormnitureMotifs"
DEFLECTION = 0.05


def from_shape(obj: Any, name: str) -> Any:
    """A Motif from the edges of a sketch (in its own plane) or of any flat shape; a translated ValueError when it
    has none."""
    from mobilya.i18n import tr
    shape = getattr(obj, "Shape", None)
    edges = list(getattr(shape, "Edges", []) or [])
    if not edges:
        raise ValueError(tr("The selected object has no lines to make a pattern of: draw it in a sketch."))
    inverse = obj.getGlobalPlacement().inverse() if obj.TypeId.startswith("Sketcher::") else None
    segments = []
    for edge in edges:
        points = edge.discretize(Deflection=DEFLECTION)
        if inverse is not None:
            points = [inverse.multVec(p) for p in points]
        points = [(round(p.x, 4), round(p.y, 4)) for p in points]
        segments += [(a, b) for a, b in zip(points, points[1:])]
    return motifs.from_segments(name, segments)


def _meta(doc: Any) -> dict:
    try:
        return dict(doc.Meta)
    except Exception:  # noqa: BLE001 - a document without its meta data
        return {}


def stored(doc: Any) -> list:
    return motifs.loads(_meta(doc).get(META, ""))


def store(doc: Any, design_text: str) -> int:
    """The patterns a design names written into the document (beside the ones it has); how many it carries."""
    from formniture.domain.design import parse
    try:
        names = {p.pattern for p in parse(design_text).passes if p.kind == "motif"}
    except ValueError:
        return 0
    if not names:
        return 0
    kept = {m.name.casefold(): m for m in stored(doc)}
    for name in names:
        try:
            motif = motifs.get(name)
        except ValueError:
            continue
        kept[motif.name.casefold()] = motif
    meta = _meta(doc)
    meta[META] = motifs.dumps(kept.values())
    doc.Meta = meta
    return len(kept)


def _from_documents(name: str) -> Any:
    import FreeCAD
    key = str(name).strip().casefold()
    for doc in FreeCAD.listDocuments().values():
        for motif in stored(doc):
            if motif.name.casefold() == key:
                return motif
    return None


motifs.add_loader(_from_documents)


__all__ = ["META", "from_shape", "store", "stored"]
