"""Edge bands in the 3D view (October 2026): the banded edge faces of every board in the colour of its band.

View only: the boards keep their size (the band is in their finished size already) and nothing is a model change.
A board's face is found by where it lies (on the low or high X, Y or Z side of the board), so the same works on the
plain box and on its drilled cut. The band colours come from the workshop's library (``set_bands``, kept up to date by
the panel); until then from the shipped catalogue.

The boards themselves (October 2026): a board whose material has a colour in the workshop's material library
(``set_materials``) is drawn in it ("Suntalam Antrasit" dark grey); a material without one keeps the part colours.
"""
import logging
from typing import Any

from mobilya.services import edge_bands

LOG = logging.getLogger(__name__)
TOLERANCE = 1e-4
_BANDS: list | None = None
_MATERIALS: dict[str, tuple] = {}       # material name (casefolded) -> RGB 0–1 of its colour


def set_materials(materials) -> None:
    """The material library's colours (``services.board_materials.BoardMaterial``; those without one are left out)."""
    global _MATERIALS
    _MATERIALS = {" ".join(m.name.split()).casefold(): rgb(m.hex) for m in materials if getattr(m, "hex", "")}


def rgb(color: str) -> tuple:
    return tuple(int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))


def material_color(material: str) -> tuple | None:
    """The colour of a material name; December 2026: a maker's decor name of before is drawn in its colour's."""
    from mobilya.domain.material_names import current
    found = _MATERIALS.get(" ".join(str(material).split()).casefold())
    if found is None and current(str(material)) != str(material):
        found = _MATERIALS.get(" ".join(current(str(material)).split()).casefold())
    return found


def set_bands(bands) -> None:
    global _BANDS
    _BANDS = list(bands)


def bands() -> list:
    global _BANDS
    if _BANDS is None:
        try:
            from mobilya.services.materials import load_catalog
            from mobilya.settings import PACKAGE_DIR
            _BANDS = list(load_catalog(PACKAGE_DIR / "data" / "materials.json").edge_bands)
        except Exception:  # noqa: BLE001 - without a catalogue the edges keep the board's colour
            LOG.exception("The shipped edge bands could not be read")
            _BANDS = []
    return _BANDS


def side_of(face: Any, whole: Any) -> str:
    """"X-" … "Z+" for a flat face on a side of the board's bounding box, "" for any other face (a hole's wall)."""
    box = face.BoundBox
    for axis in "XYZ":
        low, high = getattr(box, f"{axis}Min"), getattr(box, f"{axis}Max")
        if high - low > TOLERANCE:
            continue
        if abs(low - getattr(whole, f"{axis}Min")) < TOLERANCE:
            return axis + "-"
        if abs(high - getattr(whole, f"{axis}Max")) < TOLERANCE:
            return axis + "+"
    return ""


def face_colors(shape: Any, banded: dict[str, str], panel: tuple, thickness: float) -> list[tuple]:
    """One colour per face of the shape: the band's on banded sides, the board's elsewhere."""
    whole = shape.BoundBox
    base = tuple(panel[:3])
    colors = []
    for face in shape.Faces:
        side = side_of(face, whole)
        band = edge_bands.for_part(bands(), banded[side], thickness) if side in banded else None
        colors.append(edge_bands.shown_color(band.color, base) if band is not None else base)
    return colors


def paint(root: Any, spec: Any) -> int:
    """Colour the banded edges of the cabinet's boards (what is shown: the drilled cut where there is one); returns how
    many boards show a band."""
    from mobilya.cad import holes
    shown = holes.panels(root)
    shown.update(holes.drilled(root))
    count = 0
    for part in spec.placed(root.Placement.Base.z).parts():       # a hung cabinet's sides show their bottom edges
        obj = shown.get(part.role)
        view = getattr(obj, "ViewObject", None)
        if view is None or obj.Shape.isNull():
            continue
        own = material_color(part.material)
        if own is None and part.bought:         # November 2026: a metal drawer side in the maker's colour
            runner = spec.runner_system
            hexa = runner.box.colour(spec.box_colour)[3] if runner is not None and runner.box is not None else ""
            own = rgb(hexa) if hexa else (0.6, 0.6, 0.62)
        if own is None:
            from mobilya.cad.cabinets import DEFAULT_COLOR, GROUP_COLORS
            own = GROUP_COLORS.get(part.group, DEFAULT_COLOR)[:3]
        if tuple(round(v, 3) for v in tuple(view.ShapeColor)[:3]) != tuple(round(v, 3) for v in own):
            view.ShapeColor = own
        banded = edge_bands.banded_faces(part)
        colors = face_colors(obj.Shape, banded, tuple(view.ShapeColor), part.band_thickness)
        try:
            view.DiffuseColor = colors
        except Exception:  # noqa: BLE001 - a FreeCAD without per-face colours keeps the board's colour
            LOG.debug("Per-face colours are not available for %s", obj.Name)
            return count
        count += 1 if banded else 0
    return count
