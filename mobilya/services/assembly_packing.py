"""Where each board of a cabinet is in the packages (November 2026): the assembly guide says, for the parts of a step,
which package to open and where in it the board lies. Pure Python.

The packing plan is the one the "Packing" tab makes with the method and limits chosen there (its saved options, the
pieces packed together of this project): the whole project's cabinets, so a package's number is the same on every
cabinet's guide and on the packages' labels. Nothing of the packing is changed here (``domain.packing`` packs).

A board's place: its package (number, of how many), its layer counted from the bottom of the package (the boards lie
flat, their thickness up), and its rectangle in the package's footprint, with the other boards of that layer, so the
guide can draw the package from above and mark the board.
"""
from dataclasses import dataclass
from typing import Any, Iterable

from mobilya.domain.packing import PackingOptions, PackingPlan, pack, pieces_from_cabinet

LIMIT_KEYS = ("max_length", "max_width", "max_height", "max_weight", "padding")
FLAG_KEYS = ("keep_cabinets_apart", "fronts_apart", "allow_turning")


@dataclass(frozen=True)
class PackPlace:
    """One board in its package."""
    package: int                                    # the package's number (1 …)
    packages: int                                   # how many packages the plan has
    layer: int                                      # 1 = the bottom layer
    layers: int
    slot: int                                       # its row in the package's contents (bottom to top), 1 …
    footprint: tuple[float, float]                  # mm: the package's inner X × Y
    rect: tuple[float, float, float, float]         # mm: x, y, width, depth of the board in the footprint
    others: tuple[tuple[float, float, float, float], ...] = ()     # the other boards of its layer
    pieces: int = 0                                 # boards in the package
    cabinets: tuple[str, ...] = ()                  # the cabinets packed in the package


def options_from(saved: dict | None, together: Iterable[Iterable[str]] = ()) -> PackingOptions:
    """The packing tab's saved choices (``prefs["packing_options"]``) as options; anything missing: the default."""
    saved = dict(saved or {})
    defaults = PackingOptions()
    values: dict[str, Any] = {}
    for key in LIMIT_KEYS:
        value = saved.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0 or \
                (key == "padding" and isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0):
            values[key] = float(value)
    for key in FLAG_KEYS:
        if isinstance(saved.get(key), bool):
            values[key] = saved[key]
    method = saved.get("method") or ("single" if saved.get("single_box", True) else "limits")     # as the tab
    values["single_box"] = method == "single"
    count, weight = saved.get("box_count", 0), saved.get("box_weight", 0.0)
    values["box_count"] = int(count) if method == "count" and isinstance(count, (int, float)) and count >= 1 else 0
    values["box_weight"] = float(weight) if method == "weight" and isinstance(weight, (int, float)) and weight > 0 \
        else 0.0
    groups = tuple(tuple(str(i) for i in group) for group in together if group)
    try:
        return PackingOptions(**{**defaults.__dict__, **values, "together": groups})
    except (TypeError, ValueError):
        return PackingOptions(together=groups)


def project_plan(models: list[dict], saved: dict | None = None, together: Iterable = ()) -> PackingPlan | None:
    """The packing plan of every cabinet of the project, as the packing tab packs the whole project; None without
    boards."""
    from mobilya.domain.cabinet import Cabinet
    pieces = []
    for model in models:
        if "error" in model:
            continue
        try:
            cabinet = Cabinet.of(model["parameters"])
        except (TypeError, ValueError, KeyError):
            continue
        pieces += pieces_from_cabinet(cabinet, model.get("label") or model["name"], model["name"])
    if not pieces:
        return None
    return pack(pieces, options_from(saved, together))


def places(plan: PackingPlan | None, key: str) -> dict[str, PackPlace]:
    """role -> its place, for the boards of the cabinet whose pieces' ids start with ``key:``."""
    if plan is None:
        return {}
    found: dict[str, PackPlace] = {}
    prefix = f"{key}:"
    total = len(plan.packages)
    for package in plan.packages:
        levels = sorted({round(placed.z, 1) for placed in package.placed})
        for slot, placed in enumerate(package.placed, 1):
            if not placed.piece.id.startswith(prefix):
                continue
            level = round(placed.z, 1)
            sx, sy, _ = placed.size
            others = tuple((o.x, o.y, o.size[0], o.size[1]) for o in package.placed
                           if o is not placed and round(o.z, 1) == level)
            found[placed.piece.id[len(prefix):]] = PackPlace(
                package.number, total, levels.index(level) + 1, len(levels), slot,
                (package.inner[0], package.inner[1]), (placed.x, placed.y, sx, sy), others, len(package.placed),
                package.cabinets)
    return found


__all__ = ["PackPlace", "options_from", "places", "project_plan"]
