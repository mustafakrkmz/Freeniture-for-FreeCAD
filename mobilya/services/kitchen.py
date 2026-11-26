"""Kitchen planning services: units for appliances, kitchen templates, the appliance list, room moves.

Pure Python. Everything here is worked out from the project, so a first-time user only picks what
they want ("a fridge", "a straight kitchen") and the program chooses the sizes, the wall and the
place; an expert can change every number afterwards in the guided form.
"""
from collections import Counter
from dataclasses import asdict, dataclass, replace
import math
from pathlib import Path
from typing import Any, Iterable

from mobilya.domain.appliances import (
    DEFAULT_APPLIANCES, HOOD_ABOVE_HOB, ApplianceType, find_type, kind_name, mount_name, unit_appliances,
)
from mobilya.domain.cabinet import Cabinet
from mobilya.domain.kitchen import (
    FLOOR_ROW_LIMIT, WORK_AISLE, Finding, attachment, default_wall, fit_suggestions, free_offset, island_placements,
    is_tall, kitchen_checks, peninsula_placements, place_on_wall, row_of, run_end, spec_of,
)
from mobilya.domain.production import production_id
from mobilya.domain.room import Room, new_opening, preset
from mobilya.i18n import tr
from mobilya.services.cutlist import unit_ids, write_csv

# Shared by every unit of a run, taken from the cabinets already there (or these workshop defaults).
STYLE_FIELDS = ("material", "back_material", "front_material", "panel_thickness", "back_thickness",
                "front_thickness", "front_gap", "handle_type", "handle_spacing", "door_overlay", "connector",
                "handle_model", "handle_finish", "drawer_handles", "drawer_handle_model", "drawer_handle_spacing",
                "drawer_handle_finish")     # November 2026: the run's handles look alike


@dataclass(frozen=True)
class RunStyle:
    """How the runs of the kitchen are built: what a new unit must match."""
    height: float = 820.0             # base units, plinth included (the worktop sits on top)
    depth: float = 560.0
    plinth_height: float = 100.0
    plinth_setback: float = 20.0
    worktop_thickness: float = 38.0
    worktop_overhang: float = 20.0
    worktop_material: str = "Laminat Tezgah"
    wall_elevation: float = 1450.0    # underside of the wall units
    wall_height: float = 720.0
    wall_depth: float = 320.0
    common: tuple = ()                # (field, value) shared by every unit: materials, fronts, handles

    @property
    def tall_height(self) -> float:
        """Tall units end where the wall units end."""
        return self.wall_elevation + self.wall_height

    @property
    def worktop_top(self) -> float:
        return self.height + self.worktop_thickness

    def fields(self) -> dict[str, Any]:
        values = dict(self.common)
        if values.get("door_overlay") == "inset":
            values["door_overlay"] = "full"     # appliance cabinets take overlay fronts
        return values

    @classmethod
    def from_models(cls, models: Iterable[dict[str, Any]]) -> "RunStyle":
        """The most common base and wall sizes of the project's units (the defaults when there are none)."""
        floor, wall = [], []
        for model in models:
            spec = spec_of(model)
            if spec.is_gap or spec.is_corner:
                continue
            if row_of(model) == "wall":
                wall.append((model, spec))
            elif spec.height <= 1100:
                floor.append((model, spec))
        style = cls()
        if floor:
            def most(attribute: str) -> Any:
                return Counter(getattr(spec, attribute) for _, spec in floor).most_common(1)[0][0]
            worktops = [spec for _, spec in floor if spec.worktop_thickness]
            style = replace(style, height=float(most("height")), depth=float(most("depth")),
                            plinth_height=float(most("plinth_height")), plinth_setback=float(most("plinth_setback")),
                            common=tuple((name, most(name)) for name in STYLE_FIELDS))
            if worktops:
                style = replace(style, worktop_thickness=float(worktops[0].worktop_thickness),
                                worktop_overhang=float(worktops[0].worktop_overhang),
                                worktop_material=worktops[0].worktop_material)
        if wall:
            heights = Counter((float(m["placement"].get("z", 0.0)), float(s.height), float(s.depth)) for m, s in wall)
            z, height, depth = heights.most_common(1)[0][0]
            style = replace(style, wall_elevation=z, wall_height=height, wall_depth=depth)
        return style

    def worktop(self) -> dict[str, Any]:
        return {"worktop_thickness": self.worktop_thickness, "worktop_overhang": self.worktop_overhang,
                "worktop_material": self.worktop_material}

    def base(self, **values: Any) -> Cabinet:
        """An ordinary base unit of the run."""
        fields = {**self.fields(), "height": self.height, "depth": self.depth, "plinth_height": self.plinth_height,
                  "plinth_setback": self.plinth_setback, **self.worktop(), **values}
        return Cabinet(**fields)

    def wall_unit(self, **values: Any) -> Cabinet:
        return Cabinet(**{**self.fields(), "height": self.wall_height, "depth": self.wall_depth, **values})

    def tall(self, **values: Any) -> Cabinet:
        return Cabinet(**{**self.fields(), "height": self.tall_height, "depth": self.depth,
                          "plinth_height": self.plinth_height, "plinth_setback": self.plinth_setback, **values})

    def wall_corner(self, kind: str = "l_shape", side: str = "right", **values: Any) -> Cabinet:
        """K+: a corner wall unit (L-shaped with bi-fold doors, or blind), for a wall run that turns a corner."""
        if kind == "l_shape":
            arms = 600.0
            return self.wall_unit(**{"width": arms, "corner_width": arms, "corner_type": "l_shape",
                                     "corner_side": side, "door_count": 2, "shelf_count": 2,
                                     "handle_type": "bar" if self.fields().get("handle_type", "bar") != "knob"
                                     else "knob", **values})
        blind = self.wall_depth + float(self.fields().get("front_thickness", 18))
        return self.wall_unit(**{"width": 800.0, "corner_type": "blind", "corner_side": side, "blind_width": blind,
                                 "corner_filler": 50, "door_count": 1, "shelf_count": 2, **values})


# --- a unit for an appliance --------------------------------------------------------------
VARIANTS = {"oven": ("base", "tall"), "microwave": ("tall",), "fridge": ("tall",), "hood": ("wall",)}
VARIANT_NAMES = {"base": "In a base cabinet", "tall": "In a tall cabinet", "wall": "In a wall cabinet",
                 "slot": "In a slot of the run", "worktop": "In the worktop"}
UNIT_NAMES = {"oven": "Oven cabinet", "microwave": "Microwave cabinet", "fridge": "Fridge cabinet",
              "hood": "Hood cabinet"}


def variants(appliance: ApplianceType) -> tuple[str, ...]:
    """Where an appliance can go; the first is what a beginner gets."""
    if appliance.mount == "gap":
        return ("slot",)
    if appliance.mount == "cutout":
        return ("worktop",)
    return VARIANTS.get(appliance.kind, ("tall",))


def variant_name(key: str) -> str:
    return tr(VARIANT_NAMES[key])


@dataclass(frozen=True)
class NewUnit:
    spec: Cabinet
    elevation: float
    label: str


def unit_for(appliance: ApplianceType, style: RunStyle, variant: str | None = None) -> NewUnit:
    """The unit an appliance needs: its slot, or an appliance cabinet whose niche fits it."""
    variant = variant or variants(appliance)[0]
    if variant not in variants(appliance):
        raise ValueError(tr("This appliance cannot go there."))
    if appliance.mount == "gap":
        return _slot(appliance, style)
    if appliance.mount == "cutout":
        raise ValueError(tr("A hob or a sink goes into the worktop of a base cabinet."))
    return _housing(appliance, style, variant)


def _slot(appliance: ApplianceType, style: RunStyle) -> NewUnit:
    fields = style.fields()
    common = {"unit_type": "gap", "appliance": appliance.key, "width": appliance.slot_width,
              "front_material": fields.get("front_material", "Suntalam"),
              "front_thickness": fields.get("front_thickness", 18), "front_gap": fields.get("front_gap", 3),
              "handle_type": fields.get("handle_type", "bar"), "handle_spacing": fields.get("handle_spacing", 128),
              "material": fields.get("material", "Suntalam")}
    label = kind_name(appliance.kind)
    if appliance.kind == "hood":
        # K+: the hood hangs as high above the hob as its datasheet asks (electric hob; a gas hob is checked).
        elevation = style.worktop_top + appliance.hood_height()
        height = max(style.tall_height - elevation, 120.0)
        size = (appliance.width, height, appliance.depth)
        return NewUnit(Cabinet(**common, height=height, depth=appliance.depth, appliance_size=size), elevation, label)
    if appliance.under_counter:
        body = appliance.height
        if appliance.adjust:
            body = min(max(style.height, appliance.adjust[0]), appliance.adjust[1])
        spec = Cabinet(**common, height=style.height, depth=style.depth, door_count=1 if appliance.integrated else 0,
                       plinth_height=style.plinth_height if appliance.integrated else 0,
                       plinth_setback=style.plinth_setback, appliance_size=(appliance.width, body, appliance.depth),
                       **style.worktop())
        return NewUnit(spec, 0.0, label)
    depth = max(style.depth, appliance.depth)
    spec = Cabinet(**common, height=appliance.height, depth=depth,
                   appliance_size=(appliance.width, appliance.height, appliance.depth))
    return NewUnit(spec, 0.0, label)


def _niche_fields(appliance: ApplianceType, style: RunStyle, variant: str, height: float, plinth: float,
                  t: float) -> dict[str, Any]:
    """The niche of an appliance cabinet `height` high (plinth `plinth`, sides `t`) and what is round it: shared by a
    new appliance cabinet and a cabinet the appliance is put into (November 2026)."""
    niche = appliance.niche_default
    common = {"niche_heights": (niche,), "niche_appliances": appliance.key}
    if variant == "base":
        return {**common, "niche_bottom": height - t - niche, "shelf_count": 0, "door_count": 0, "drawer_count": 0}
    if variant == "wall":
        return {**common, "niche_bottom": 0, "door_count": 1, "shelf_count": 1 if height - niche - 2 * t > 400 else 0,
                "duct_diameter": appliance.duct if appliance.kind == "hood" else 0}
    if appliance.kind == "fridge":
        bottom = plinth + t
        top_zone = height - t - (bottom + niche) - t
        return {**common, "niche_bottom": bottom, "niche_front": "door", "door_count": 1,
                "shelf_count": 1 if top_zone > 400 else 0, "hinge_side": appliance.hinge or "right", "drawer_count": 0}
    # An oven or a microwave in a tall cabinet: drawers below, the niche at a comfortable height, a door above.
    bottom = style.height if appliance.kind == "oven" else style.height + 600.0 + t
    return {**common, "niche_bottom": bottom, "drawer_count": 2 if bottom - plinth > 500 else 1, "door_count": 1,
            "shelf_count": 1}


def _housing(appliance: ApplianceType, style: RunStyle, variant: str) -> NewUnit:
    niche = appliance.niche_default
    t = float(style.fields().get("panel_thickness", 18))
    label = tr(UNIT_NAMES[appliance.kind]) if appliance.kind in UNIT_NAMES else tr("Appliance cabinet")
    width = 600.0
    if appliance.niche_width and not appliance.niche_width[0] <= width - 2 * t <= appliance.niche_width[1]:
        width = round(sum(appliance.niche_width) / 2 + 2 * t)
    if variant == "base":
        spec = style.base(width=width, **_niche_fields(appliance, style, variant, style.height, style.plinth_height, t))
        return NewUnit(spec, 0.0, label)
    if variant == "wall":
        # A hood hangs 650 mm over the hob; its cabinet ends with the other wall units.
        elevation = style.worktop_top + appliance.hood_height() if appliance.kind == "hood" else \
            style.wall_elevation
        height = max(style.tall_height - elevation, niche + 2 * t + 100)
        spec = Cabinet(**{**style.fields(), "width": width, "height": height,
                          "depth": max(style.wall_depth, appliance.niche_depth + 10), "plinth_height": 0,
                          **_niche_fields(appliance, style, variant, height, 0.0, t)})
        return NewUnit(spec, elevation, label)
    spec = style.tall(width=width, **_niche_fields(appliance, style, variant, style.tall_height, style.plinth_height,
                                                   t))
    return NewUnit(spec, 0.0, label)


def with_cutout(spec: Cabinet, appliance: ApplianceType) -> Cabinet:
    """A base cabinet with the hob or sink cut into its worktop (centred; November 2026: the catalogue's appliances take
    a rectangular cut-out)."""
    width, depth = appliance.cutout
    return replace(spec, cutout=appliance.kind, cutout_width=width, cutout_depth=depth, cutout_position=0,
                   cutout_appliance=appliance.key, cutout_shape="rect")


def cutout_hosts(models: Iterable[dict[str, Any]], appliance: ApplianceType) -> list[str]:
    """Names of the base cabinets whose worktop can take the hob or sink (the others are not offered)."""
    result = []
    for model in models:
        spec = spec_of(model)
        if spec.is_gap or spec.is_corner or not spec.worktop_thickness or spec.cutout != "none":
            continue
        if appliance.kind == "sink" and spec.has_niche:     # no sink over an oven: water and heat
            continue
        try:
            with_cutout(spec, appliance)
        except ValueError:
            continue
        result.append(model["name"])
    return result


def hosted_kinds(spec: Cabinet) -> list[str]:
    return [a.kind for a in unit_appliances(spec)]


# --- an appliance in one or two clicks (November 2026) --------------------------------------
def appliance_unit(appliance: ApplianceType, style: RunStyle, variant: str | None = None) -> NewUnit:
    """The new unit an appliance needs: its slot or appliance cabinet, or for a hob or a sink a base cabinet wide
    enough for its cut-out (the panel's step and ``appliance_add`` make the same)."""
    if appliance.mount != "cutout":
        return unit_for(appliance, style, variant)
    width = 800.0 if appliance.kind == "sink" else 600.0
    while width - 36 < appliance.cutout[0]:
        width += 100
    base = style.base(width=width, door_count=2 if width > 600 else 1,
                      shelf_count=0 if appliance.kind == "sink" else 1)
    label = tr("Sink cabinet") if appliance.kind == "sink" else tr("Base cabinet")
    return NewUnit(with_cutout(base, appliance), 0.0, label)


def host_variant(model: dict[str, Any], spec: Cabinet | None = None) -> str:
    """What kind of cabinet a unit is for an appliance put into it: a wall, tall or base cabinet."""
    spec = spec or spec_of(model)
    if row_of(model) == "wall":
        return "wall"
    return "tall" if is_tall(model, spec) else "base"


HOST_WORDS = {"base": "a base cabinet", "tall": "a tall cabinet", "wall": "a wall cabinet"}
_EMPTY_INSIDE = ("gap_doors", "gap_drawers", "gap_fittings", "splits", "space_doors", "space_drawers")


def with_niche(spec: Cabinet, appliance: ApplianceType, variant: str, style: RunStyle) -> Cabinet:
    """An existing cabinet made into the appliance's cabinet: its niche where an appliance cabinet of that kind has it,
    in the cabinet's own width, height and depth; refused, with the reason, when the appliance does not fit it."""
    if appliance.mount != "niche":
        raise ValueError(tr("Only a built-in appliance goes into a cabinet."))
    if spec.is_gap or spec.is_corner:
        raise ValueError(tr("It is a corner unit or an appliance slot."))
    if spec.has_niche:
        raise ValueError(tr("It already has an appliance."))
    if spec.cutout == "sink":
        raise ValueError(tr("It has the sink: no appliance under the water."))
    if variant not in variants(appliance):
        raise ValueError(tr("This is {host}; a {kind} goes into {where}.", kind=kind_name(appliance.kind).lower(),
                            where=" / ".join(tr(HOST_WORDS[v]) for v in variants(appliance) if v in HOST_WORDS),
                            host=tr(HOST_WORDS[variant])))
    t = float(spec.panel_thickness)
    inside = float(spec.width) - 2 * t
    if appliance.niche_width and not appliance.niche_width[0] - 1e-6 <= inside <= appliance.niche_width[1] + 1e-6:
        raise ValueError(tr("It is {inside} mm wide inside; the appliance needs {low}–{high} mm (a {width} mm "
                            "cabinet).", inside=f"{inside:g}", low=f"{appliance.niche_width[0]:g}",
                            high=f"{appliance.niche_width[1]:g}",
                            width=f"{round(sum(appliance.niche_width) / 2 + 2 * t):g}"))
    fields = _niche_fields(appliance, style, variant, float(spec.height), float(spec.plinth_height), t)
    if fields["niche_bottom"] < 0 or fields["niche_bottom"] + appliance.niche_default + t > float(spec.height) + 1e-6:
        raise ValueError(tr("It is {height} mm high; the appliance's niche does not fit in it.",
                            height=f"{float(spec.height):g}"))
    empty = {name: () for name in _EMPTY_INSIDE if getattr(spec, name, ())}
    return replace(spec, **empty, **fields)


def niche_hosts(models: Iterable[dict[str, Any]], appliance: ApplianceType, style: RunStyle) -> list[str]:
    """Names of the cabinets a built-in appliance can go into (an oven into a tall or a base cabinet…)."""
    result = []
    for model in models:
        spec = spec_of(model)
        try:
            with_niche(spec, appliance, host_variant(model, spec), style)
        except ValueError:
            continue
        result.append(model["name"])
    return result


def appliance_hosts(models: Iterable[dict[str, Any]], appliance: ApplianceType, style: RunStyle) -> list[str]:
    """The cabinets of the project an appliance can go into: a worktop for a hob or a sink, a cabinet for a built-in
    one; none for a freestanding appliance (it stands in a slot of its own)."""
    if appliance.mount == "cutout":
        return cutout_hosts(models, appliance)
    if appliance.mount == "niche":
        return niche_hosts(models, appliance, style)
    return []


def _cutout_reason(spec: Cabinet, appliance: ApplianceType) -> str:
    """Why a hob or a sink does not go into a cabinet's worktop ("" when it does)."""
    if spec.is_gap or spec.is_corner:
        return tr("It is a corner unit or an appliance slot.")
    if not spec.worktop_thickness:
        return tr("It has no worktop.")
    if spec.cutout != "none":
        return tr("Its worktop already has a cut-out.")
    if appliance.kind == "sink" and spec.has_niche:
        return tr("It has an appliance: no sink over it.")
    try:
        with_cutout(spec, appliance)
    except ValueError as exc:
        return str(exc)
    return ""


@dataclass(frozen=True)
class Fix:
    """A way out of a refusal: its words, and what the request takes instead ((key, value) pairs: wall, appliance,
    host, offset)."""
    text: str
    values: tuple = ()

    def args(self) -> dict[str, Any]:
        return dict(self.values)


class Refusal(ValueError):
    """An appliance that cannot go where it was asked: why, and the fixes the program can offer."""

    def __init__(self, message: str, fixes: Iterable[Fix] = ()) -> None:
        super().__init__(message)
        self.fixes = tuple(fixes)


@dataclass(frozen=True)
class AppliancePlan:
    """Where an appliance goes: a new unit (``host`` None) or a cabinet changed (its model)."""
    appliance: ApplianceType
    spec: Cabinet
    label: str
    placement: dict[str, float] | None
    host: dict[str, Any] | None = None
    wall: int = 0
    offset: float = 0.0
    over_hob: bool = False

    def text(self) -> str:
        """What adding it does, in one sentence."""
        name = self.appliance.title
        if self.host is not None:
            if self.appliance.mount == "cutout":
                return tr("{appliance} is cut into the worktop of {cabinet}.", appliance=name, cabinet=self.label)
            return tr("{cabinet} becomes the cabinet of the {appliance}: its niche, and the fronts round it.",
                      cabinet=self.label, appliance=name)
        unit = self.label.rsplit(" ", 1)[0].lower()
        width = f"{_span(self.spec):g}"
        if self.over_hob:
            return tr("{appliance} over the hob on wall {wall}, {offset} mm from its start.", appliance=name,
                      wall=self.wall, offset=f"{self.offset:g}")
        if self.wall:
            return tr("A {width} mm {unit} for it on wall {wall}, {offset} mm from its start.", width=width,
                      unit=unit, wall=self.wall, offset=f"{self.offset:g}")
        return tr("A {width} mm {unit} for it beside the last cabinet.", width=width, unit=unit)


def _label(label: str, models: Iterable[dict[str, Any]]) -> str:
    taken = {m.get("label", "") for m in models}
    number = 1
    while f"{label} {number}" in taken:
        number += 1
    return f"{label} {number}"


def _span(spec: Cabinet) -> float:
    return float(spec.width + spec.outer_left + spec.outer_right)


def _taken(room: Room, models: list[dict[str, Any]], spec: Cabinet, elevation: float, wall: int) -> list[Any]:
    from mobilya.domain.kitchen import occupied
    front = spec.front_thickness if spec.has_fronts and not spec.inset else 0.0
    return occupied(room, models, wall, (elevation, elevation + spec.height), spec.depth + front)


def widest_free(room: Room, models: list[dict[str, Any]], spec: Cabinet, elevation: float, wall: int) -> float:
    """The longest free stretch of a wall at a unit's height and depth (0 when the wall is full)."""
    length, position, widest = room.frame(wall).length, 0.0, 0.0
    for item in _taken(room, models, spec, elevation, wall):
        widest = max(widest, min(item.start, length) - position)
        position = max(position, item.end)
    return round(max(widest, length - position, 0.0), 1)


def _over_hob(room: Room, models: list[dict[str, Any]], spec: Cabinet, elevation: float
              ) -> tuple[int, float] | None:
    """(wall, offset) centred over the first hob of the kitchen when the space there is free."""
    for model in models:
        hob = spec_of(model)
        if hob.cutout != "hob":
            continue
        found = attachment(room, model, hob)
        if found is None:
            continue
        offset = round(found.offset + (found.end - found.offset - _span(spec)) / 2, 1)
        if offset < 0 or offset + _span(spec) > room.frame(found.wall).length + 1.0:
            continue
        taken = _taken(room, models, spec, elevation, found.wall)
        if not any(o.start < offset + _span(spec) - 1.0 and o.end > offset + 1.0 for o in taken):
            return found.wall, offset
    return None


def plan_appliance(room: Room | None, models: list[dict[str, Any]], types: Iterable[ApplianceType],
                   appliance: ApplianceType, variant: str | None = None, wall: int | str | None = "auto",
                   offset: float | None = None, host: str | None = None, style: RunStyle | None = None,
                   label: str | None = None) -> AppliancePlan:
    """Where an appliance goes, worked out before anything changes: into a cabinet (`host`: a worktop for a hob or a
    sink, a cabinet for a built-in appliance), or a new unit at the next free place of a wall (`wall` "auto": the
    wall of the last unit of its row; a hood goes over the hob when the space there is free). A place where it does
    not go raises ``Refusal`` with the reason and the fixes the program can offer (another wall, a narrower model, a
    new cabinet instead)."""
    models = list(models)
    types = list(types)
    style = style or RunStyle.from_models(models)
    if host:
        model = next((m for m in models if m.get("name") == host), None)
        if model is None:
            raise Refusal(tr("There is no cabinet {name} in the project.", name=host))
        spec = spec_of(model)
        cabinet = model.get("label") or host
        new_one = Fix(tr("A new cabinet for it"), (("host", ""),))
        if appliance.mount == "cutout":
            reason = _cutout_reason(spec, appliance)
            if reason:
                raise Refusal(tr("{appliance} does not go into {cabinet}. {reason}", appliance=appliance.title,
                                 cabinet=cabinet, reason=reason), (new_one,))
            return AppliancePlan(appliance, with_cutout(spec, appliance), cabinet, model.get("placement"), model)
        if appliance.mount != "niche":
            raise Refusal(tr("{appliance} stands in a slot of its own, not in a cabinet.", appliance=appliance.title),
                          (new_one,))
        try:
            changed = with_niche(spec, appliance, host_variant(model, spec), style)
        except ValueError as exc:
            raise Refusal(tr("{appliance} does not go into {cabinet}. {reason}", appliance=appliance.title,
                             cabinet=cabinet, reason=str(exc)), (new_one,)) from exc
        return AppliancePlan(appliance, changed, cabinet, model.get("placement"), model)
    try:
        unit = appliance_unit(appliance, style, variant)
    except ValueError as exc:
        raise Refusal(tr("It cannot be made with the sizes of this kitchen's run: {reason}", reason=str(exc))) \
            from exc
    name = label or _label(unit.label, models)
    if room is None or wall == "free":
        from mobilya.services.project import next_position
        return AppliancePlan(appliance, unit.spec, name, next_position(models, unit.spec, unit.elevation))
    span = _span(unit.spec)
    if wall in (None, "auto") and offset is None and appliance.kind == "hood":
        found = _over_hob(room, models, unit.spec, unit.elevation)
        if found is not None:
            placement = place_on_wall(room, unit.spec, found[0], found[1], unit.elevation)
            return AppliancePlan(appliance, unit.spec, name, placement, None, found[0], found[1], True)
    number = default_wall(room, models, unit.spec, unit.elevation) if wall in (None, "auto") else int(wall)
    if not 1 <= number <= len(room.walls):
        raise Refusal(tr("The room has no wall {wall}.", wall=number), (Fix(tr("Automatic"), (("wall", "auto"),)),))
    length = room.frame(number).length
    if offset is not None:
        if offset + span > length + 1.0:
            raise Refusal(tr("At {offset} mm it would reach past the end of wall {wall} ({length} mm long).",
                             offset=f"{offset:g}", wall=number, length=f"{length:g}"),
                          (Fix(tr("The next free place"), (("offset", None),)),))
        place = offset
    else:
        place = free_offset(room, models, unit.spec, unit.elevation, number)
        if place + span > length + 1.0:
            raise _no_room(room, models, types, appliance, variant, style, unit, number, wall in (None, "auto"))
    return AppliancePlan(appliance, unit.spec, name, place_on_wall(room, unit.spec, number, place, unit.elevation),
                         None, number, round(place, 1))


def _no_room(room: Room, models: list[dict[str, Any]], types: list[ApplianceType], appliance: ApplianceType,
             variant: str | None, style: RunStyle, unit: NewUnit, wall: int, auto: bool = False) -> Refusal:
    """The wall is full: how much is left, and the fixes: another wall where it fits, a narrower model that fits."""
    from mobilya.domain.kitchen import fits_on_wall
    free = widest_free(room, models, unit.spec, unit.elevation, wall)
    fixes = [Fix(tr("On wall {wall}", wall=number), (("wall", number),))
             for number in range(1, len(room.walls) + 1)
             if number != wall and fits_on_wall(room, models, unit.spec, unit.elevation, number)]
    for other in sorted((t for t in types if t.kind == appliance.kind and t.key != appliance.key),
                        key=lambda t: t.slot_width if t.mount == "gap" else t.width):
        try:
            smaller = appliance_unit(other, style, variant if variant in variants(other) else None)
        except ValueError:
            continue
        if _span(smaller.spec) < _span(unit.spec) and fits_on_wall(room, models, smaller.spec, smaller.elevation,
                                                                     wall):
            fixes.append(Fix(other.title, (("appliance", other.key),)))
            break
    if auto and not any(f.values[0][0] == "wall" for f in fixes):         # every wall full at that height
        message = tr("No wall has a free place for the {width} mm {unit}.", width=f"{_span(unit.spec):g}",
                     unit=unit.label.lower())
    elif free < 1.0:
        message = tr("Wall {wall} is full: no free place for the {width} mm {unit}.", wall=wall,
                     width=f"{_span(unit.spec):g}", unit=unit.label.lower())
    else:
        message = tr("No free place on wall {wall} for the {width} mm {unit}: the longest free stretch there is "
                     "{free} mm.", wall=wall, width=f"{_span(unit.spec):g}", unit=unit.label.lower(), free=f"{free:g}")
    if not fixes:
        message += " " + tr("Make room: delete or narrow a cabinet, or make the wall longer in step 2.")
    return Refusal(message, fixes)


def hardware_changes(models: Iterable[dict[str, Any]], values: dict[str, Any]
                     ) -> tuple[list[tuple[dict[str, Any], Cabinet]], list[tuple[str, str]]]:
    """November 2026: the same handles, hinges or drawer runners on several cabinets: (model, new cabinet) for every
    cabinet the values apply to and change, and (label, reason) for those that refuse them. A value only reaches the
    cabinets it is for: handles the cabinets with fronts, hinges those with hinged doors, runners those with
    drawers."""
    changed, refused = [], []
    for model in models:
        spec = spec_of(model)
        if spec.is_gap:
            continue
        own = {}
        for key, value in values.items():
            if key.startswith(("handle", "drawer_handle")):
                if not spec.has_fronts:
                    continue
            elif key == "hinge_system":
                if not spec.door_count or spec.sliding:
                    continue
            elif key in RUNNER_KEYS:
                if not (spec.drawer_count or spec.gap_drawers or getattr(spec, "space_drawers", ())):
                    continue
            own[key] = value
        if not own:
            continue
        try:
            new = replace(spec, **own)
        except ValueError as exc:
            refused.append((model.get("label") or model.get("name", ""), str(exc)))
            continue
        if new != spec:
            from mobilya.domain.drilling import handle_misfits
            misfits = handle_misfits(new, spec)     # November 2026: a bar longer than a front: named, not applied
            if misfits:
                refused.append((model.get("label") or model.get("name", ""), misfits[0]))
                continue
            changed.append((model, new))
    return changed, refused


RUNNER_KEYS = ("runner_system", "box_height", "box_colour", "box_load")


# --- placing on the room's walls ----------------------------------------------------------
def placement_for(room: Room | None, models: list[dict[str, Any]], spec: Cabinet, elevation: float,
                  wall: int | None = None, offset: float | None = None, skip: str | None = None) -> dict[str, float]:
    """Where a unit goes: against a wall of the room (next free place, or the offset asked for)."""
    if room is None:
        from mobilya.services.project import next_position
        return next_position([m for m in models if m.get("name") != skip], spec, elevation)
    others = [m for m in models if m.get("name") != skip]
    wall = wall or default_wall(room, others, spec, elevation)
    wall = min(max(int(wall), 1), len(room.walls))
    if offset is None:
        offset = free_offset(room, others, spec, elevation, wall)
    return place_on_wall(room, spec, wall, offset, elevation)


CORNER_FLUSH = 1.0      # mm: a unit whose end is this close to the wall's end stands in that corner


def _corner_shifts(old: Room, new: Room, attached: list[tuple[dict[str, Any], Cabinet, Any]]) -> dict[str, float]:
    """Quality round (U4): how far each unit moves along its wall when the wall's length changes.

    A unit standing in the corner at the end of a wall (its end flush with the wall's end, where another wall
    meets it) stays in that corner: an L corner unit carries the other run and the worktop joint. The units joined to
    it along the wall (touching or above/below it) move with it as one run, so the difference opens at the run's
    other end, where a filler against the wall takes it up. When that end stands in a corner too (a U kitchen) or the
    run would leave the wall, only the corner units move and the difference opens beside them."""
    shifts: dict[str, float] = {}
    for number in range(1, min(len(old.walls), len(new.walls)) + 1):
        before, after = old.frame(number).length, new.frame(number).length
        delta = after - before
        if abs(delta) <= 1e-6 or not (old.joined(number)[1] and new.joined(number)[1]):
            continue
        units = [(m["name"], found.offset, found.end) for m, _, found in attached if found.wall == number]
        anchors = {name for name, _, end in units if abs(end - before) <= CORNER_FLUSH}
        if not anchors:
            continue
        run, grown = set(anchors), True
        while grown:
            grown = False
            for name, start, end in units:
                if name not in run and any(start <= o_end + CORNER_FLUSH and o_start <= end + CORNER_FLUSH
                                           for o_name, o_start, o_end in units if o_name in run):
                    run.add(name)
                    grown = True
        held = new.joined(number)[0] and any(start <= CORNER_FLUSH for name, start, _ in units if name in run)
        leaves = any(start + delta < -CORNER_FLUSH for name, start, _ in units if name in run)
        for name in (anchors if held or leaves else run):
            shifts[name] = delta
    return shifts


def room_moves(old: Room, new: Room, models: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """The units standing against the old room's walls, placed at the same offsets on the new walls; a unit in
    the corner at a wall's end keeps its corner, with the run joined to it (quality round, U4)."""
    moves = []
    models = list(models)
    attached = []
    for model in models:
        spec = spec_of(model)
        found = attachment(old, model, spec)
        if found is not None and found.wall <= len(new.walls):
            attached.append((model, spec, found))
    shifts = _corner_shifts(old, new, attached)
    for model, spec, found in attached:
        z = float(model.get("placement", {}).get("z", 0.0))
        target = place_on_wall(new, spec, found.wall, found.offset + shifts.get(model["name"], 0.0), z)
        current = model.get("placement", {})
        if any(abs(float(current.get(k, 0.0)) - target[k]) > 1e-6 for k in ("x", "y", "rotation")):
            moves.append({"name": model["name"], "spec": None, "placement": target})
    return moves + _free_run_moves(old, new, list(models), moves)


def _free_run_moves(old: Room, new: Room, models: list[dict[str, Any]], moves: list[dict[str, Any]]
                    ) -> list[dict[str, Any]]:
    """K+: a peninsula moves (and turns) with the corner cabinet it starts from; an island keeps its place in
    front of the wall it faces."""
    from mobilya.domain.kitchen import _direction, free_runs
    moved = {m["name"]: m["placement"] for m in moves}
    result = []
    for run in free_runs(old, models):
        transform = None
        if run.kind == "peninsula":
            corner = next((u for u in _touching(models, run) if u["name"] in run.joined), None)
            if corner is not None and corner["name"] in moved:
                before, after = corner["placement"], moved[corner["name"]]
                transform = _rigid((float(before.get("x", 0.0)), float(before.get("y", 0.0))),
                                   float(before.get("rotation", 0.0)), (after["x"], after["y"]), after["rotation"])
        else:
            _, n = _direction(run.rotation)
            facing = [f for f in old.frames() if f.outward[0] * n[0] + f.outward[1] * n[1] < -0.99]
            if facing and facing[0].number <= len(new.walls):
                frame_old, frame_new = facing[0], new.frame(facing[0].number)

                def transform(x: float, y: float, rotation: float, a=frame_old, b=frame_new):
                    along, out = a.local(x, y)
                    nx, ny = b.point(along, out)
                    return nx, ny, (rotation + b.angle - a.angle) % 360
        if transform is None:
            continue
        for unit in run.units:
            place = unit.model.get("placement", {})
            x, y, rotation = transform(float(place.get("x", 0.0)), float(place.get("y", 0.0)),
                                       float(place.get("rotation", 0.0)))
            target = {"x": round(x, 6) + 0.0, "y": round(y, 6) + 0.0, "z": float(place.get("z", 0.0)),
                      "rotation": round(rotation, 9) + 0.0}
            if any(abs(float(place.get(k, 0.0)) - target[k]) > 1e-6 for k in ("x", "y", "rotation")):
                result.append({"name": unit.name, "spec": None, "placement": target})
    return result


def _touching(models: list[dict[str, Any]], run: Any) -> list[dict[str, Any]]:
    from mobilya.domain.kitchen import JOIN, _plan_distance, footprint
    own = [p for u in run.units for p in u.polygons]
    return [m for m in models if any(_plan_distance(p, q) <= JOIN for p in footprint(m) for q in own)]


def _rigid(origin: tuple, rotation: float, target: tuple, turned: float):
    """The move that takes a placement (origin, rotation) to (target, turned), for any other point."""
    delta = math.radians(turned - rotation)

    def apply(x: float, y: float, own: float) -> tuple[float, float, float]:
        dx, dy = x - origin[0], y - origin[1]
        return (target[0] + dx * math.cos(delta) - dy * math.sin(delta),
                target[1] + dx * math.sin(delta) + dy * math.cos(delta), (own + turned - rotation) % 360)
    return apply


def findings(room: Room | None, models: Iterable[dict[str, Any]],
             types: Iterable[ApplianceType] = DEFAULT_APPLIANCES) -> list[Finding]:
    """Every kitchen warning, then the fit-to-wall suggestions."""
    models = list(models)
    return kitchen_checks(room, models, types) + fit_suggestions(room, models)


# --- the appliance list -------------------------------------------------------------------
@dataclass(frozen=True)
class ApplianceRow:
    unit: str                 # the unit's name
    unit_id: str              # its production ID, e.g. M1-D4
    appliance: str            # the appliance's name
    kind: str
    mount: str
    size: str                 # "598 × 815 × 550"
    fit: str                  # the niche, slot or cut-out it needs
    note: str


def appliance_rows(models: Iterable[dict[str, Any]], types: Iterable[ApplianceType] = DEFAULT_APPLIANCES,
                   project_code: str = "") -> list[ApplianceRow]:
    """Every appliance of the project, unit by unit: for ordering and for the fitter."""
    models = list(models)
    types = list(types)
    units = unit_ids(models, project_code) if project_code else {}
    rows = []
    for model in models:
        spec = spec_of(model)
        label = model.get("label") or model.get("name", "")
        for placed in unit_appliances(spec, model.get("name", ""), label):
            found = find_type(types, placed.key)
            name = found.title if found else (placed.key or kind_name(placed.kind))
            size = found and (found.width, found.height, found.depth) or placed.size
            if placed.mount == "niche":
                low, high = placed.local[4], placed.local[5]
                fit = tr("niche {width} × {height} mm", width=f"{spec.width - 2 * spec.panel_thickness:g}",
                         height=f"{high - low:g}")
            elif placed.mount == "cutout":
                fit = tr("cut-out {width} × {depth} mm", width=f"{spec.cutout_width:g}", depth=f"{spec.cutout_depth:g}")
            else:
                fit = tr("slot {width} mm wide", width=f"{spec.width:g}")
            notes = []
            if spec.is_gap and spec.door_count:
                front = production_id(units.get(model.get("name", ""), ""), "", "86") if units else ""
                notes.append(tr("decor front panel {id}", id=front).strip() if front else tr("decor front panel"))
            if spec.is_gap and spec.worktop_thickness:
                notes.append(tr("under the worktop"))
            if placed.mount == "niche" and spec.niche_door:
                notes.append(tr("behind the cabinet door"))
            rows.append(ApplianceRow(model.get("name", ""), units.get(model.get("name", ""), ""), name, placed.kind,
                                     placed.mount, " × ".join(f"{v:g}" for v in size), fit, "; ".join(notes)))
    return rows


APPLIANCE_HEADERS = ("unit", "unit_id", "appliance", "kind", "mount", "size_mm", "fit", "note")


def export_appliance_csv(rows: Iterable[ApplianceRow], target: Path) -> str:
    """The appliance list as CSV (UTF-8 with BOM, ';'); an existing file is never overwritten."""
    if not target.is_absolute() or target.suffix.lower() != ".csv":
        raise ValueError(tr("An absolute .csv output path is required."))
    target.parent.mkdir(parents=True, exist_ok=True)
    data = [{"unit": r.unit, "unit_id": r.unit_id, "appliance": r.appliance, "kind": kind_name(r.kind),
             "mount": mount_name(r.mount), "size_mm": r.size, "fit": r.fit, "note": r.note} for r in rows]
    return write_csv(target, APPLIANCE_HEADERS, data)


# --- kitchen templates --------------------------------------------------------------------
# --- islands and peninsulas (K+) -----------------------------------------------------------
SEATING = 300.0           # a seating overhang for bar stools at the worktop's height (knee room)
ISLAND_LENGTH = (900.0, 4800.0)      # the island's cabinets side by side
END_OVERHANG = 0.0        # the worktop over a decor end panel: flush (more for a seat at the end)


def run_widths(length: float) -> list[float]:
    """Cabinet widths for a free run of this length: 600 mm cabinets, the rest in one more (300 mm or wider)
    or added to the last."""
    count, rest = divmod(round(length), 600)
    widths = [600.0] * count
    if rest:
        if rest >= 300 or not widths:
            widths.append(float(rest))
        else:
            widths[-1] += rest
    return widths


def free_run_units(style: RunStyle, length: float, seating: float = SEATING, kind: str = "island") -> list[Cabinet]:
    """The base cabinets of an island or peninsula: drawers and doors in turn, a decor back panel and the worktop
    reaching `seating` beyond it, decor end panels on the free ends (both for an island, the far one for a
    peninsula)."""
    if not ISLAND_LENGTH[0] <= length <= ISLAND_LENGTH[1]:
        raise ValueError(tr("An island or peninsula is {low}–{high} mm long.", low=f"{ISLAND_LENGTH[0]:g}",
                            high=f"{ISLAND_LENGTH[1]:g}"))
    widths = run_widths(length)
    specs = []
    for index, width in enumerate(widths):
        content = dict(drawer_count=3, shelf_count=0, door_count=0) if index % 2 == 0 else \
            dict(door_count=1 if width <= 600 else 2, shelf_count=1)
        specs.append(style.base(width=width, end_panel_back=True, worktop_back_overhang=seating,
                                end_panel_left=index == 0 and kind == "island",
                                end_panel_right=index == len(widths) - 1, worktop_end_overhang=END_OVERHANG,
                                **content))
    return specs


def island_limits(room: Room, models: list[dict[str, Any]], style: RunStyle, wall: int, seating: float
                  ) -> tuple[float, float]:
    """(longest island, widest walkway) in front of a wall that leave every walkway open, found by placing the
    island (centred on the run) and checking it; (0, 0) when none fits."""
    from mobilya.domain.kitchen import island_room
    first = free_run_units(style, ISLAND_LENGTH[0], seating)[0]
    depth = first.outer_back + first.front_thickness + first.worktop_overhang + seating
    longest, widest = island_room(room, models, wall, depth, seating > 0)
    if not longest:
        return 0.0, 0.0
    length = min(ISLAND_LENGTH[1], math.floor(longest / 100) * 100)
    while length >= ISLAND_LENGTH[0]:
        if not _island_problems(room, models, style, wall, length, WORK_AISLE, seating, ("end",)):
            break
        length -= 100
    else:
        return 0.0, 0.0
    aisle = math.floor(widest / 50) * 50
    while aisle > 900 and _island_problems(room, models, style, wall, ISLAND_LENGTH[0], aisle, seating,
                                            ("back", "seat")):
        aisle -= 50
    return float(length), float(aisle)


def _island_problems(room: Room, models: list[dict[str, Any]], style: RunStyle, wall: int, length: float,
                     aisle: float, seating: float, sides: tuple) -> bool:
    from mobilya.domain.kitchen import kitchen_checks
    units = island_units(room, models, style, wall, length, aisle, seating)
    names = {f"__island{i}" for i in range(len(units))}
    trial = models + [{"name": f"__island{i}", "label": u["label"], "parameters": u["spec"],
                       "placement": u["placement"]} for i, u in enumerate(units)]
    for finding in kitchen_checks(room, trial):
        if finding.subject not in names and not any(n in finding.message for n in names):
            continue
        if finding.code in ("island_wall", "overlap"):
            return True
        if finding.code == "aisle_end" and "end" in sides:
            return True
        if finding.code in ("aisle_walk", "aisle_seat") and "back" in sides:
            return True
    return False


def peninsula_corner(style: RunStyle, first: Cabinet) -> Cabinet:
    """The blind corner at the end of a wall run that a peninsula starts from; its side shows on the seating side."""
    blind = first.outer_back + first.front_thickness - first.end_thickness
    width = math.ceil((blind + 420) / 50) * 50
    return style.base(width=width, corner_type="blind", corner_side="right", blind_width=blind, corner_filler=50,
                      door_count=1, shelf_count=1, end_panel_right=True)


def island_units(room: Room, models: list[dict[str, Any]], style: RunStyle, wall: int, length: float,
                 aisle: float = WORK_AISLE, seating: float = SEATING) -> list[dict[str, Any]]:
    """An island facing the run on a wall: its units (spec, label, placement), centred on that run."""
    specs = free_run_units(style, length, seating, "island")
    placements = island_placements(room, models, specs, wall, aisle)
    return [{"spec": asdict(spec), "label": tr("Island cabinet {number}", number=index), "placement": placement}
            for index, (spec, placement) in enumerate(zip(specs, placements), 1)]


def peninsula_units(room: Room, models: list[dict[str, Any]], style: RunStyle, wall: int, length: float,
                    seating: float = SEATING) -> list[dict[str, Any]]:
    """A peninsula at the end of the run on a wall: a blind corner cabinet after the last unit, then the
    peninsula's cabinets turning into the room (90° clockwise), the seating side away from the kitchen."""
    specs = free_run_units(style, length, seating, "peninsula")
    corner = peninsula_corner(style, specs[0])
    last, end = run_end(room, models, wall)
    if last is None:
        raise ValueError(tr("Wall {wall} has no run of base cabinets for a peninsula to start from.", wall=wall))
    frame = room.frame(wall)
    if end + corner.width + corner.outer_right > frame.length + 1.0:
        raise ValueError(tr("There is no room for the peninsula's corner cabinet ({width} mm) at the end of the run "
                            "on wall {wall}.", width=f"{corner.width:g}", wall=wall))
    placement = place_on_wall(room, corner, wall, end, 0.0)
    corner_model = {"name": "Corner", "parameters": asdict(corner), "placement": placement}
    units = [{"spec": asdict(corner), "label": tr("Peninsula corner cabinet"), "placement": placement}]
    for index, (spec, place) in enumerate(zip(specs, peninsula_placements(corner_model, specs)), 1):
        units.append({"spec": asdict(spec), "label": tr("Peninsula cabinet {number}", number=index),
                      "placement": place})
    return units


TEMPLATES = ("straight_36", "l_30_23", "galley_30", "island_42")
TEMPLATE_NAMES = {"straight_36": "Straight kitchen 3.6 m", "l_30_23": "L-shaped kitchen 3.0 × 2.3 m",
                  "galley_30": "Galley kitchen 3.0 m", "island_42": "Kitchen with an island 4.2 × 3.8 m"}
TEMPLATE_DESCRIPTIONS = {
    "straight_36": "One 3.6 m wall: built-in fridge, oven under the hob, drawers, sink with a window above and a "
                   "dishwasher; wall cabinets and a chimney hood.",
    "l_30_23": "Two walls with an L-shaped corner cabinet: built-in fridge, drawers, oven and hob on the long wall; "
               "sink under the window and the dishwasher on the short wall.",
    "galley_30": "Two facing 3.0 m walls, 2.4 m apart: built-in fridge, drawers, oven and hob with a hood on one side; "
                 "sink under the window and the dishwasher on the other.",
    "island_42": "A 4.2 m wall with fridge, oven and hob, sink under the window and dishwasher; an island 1.8 m long "
                 "facing it with drawers and a seating side; water, waste and sockets marked.",
}


def template_name(key: str) -> str:
    return tr(TEMPLATE_NAMES[key])


def template_description(key: str) -> str:
    return tr(TEMPLATE_DESCRIPTIONS[key])


def kitchen_template(key: str, types: Iterable[ApplianceType] = DEFAULT_APPLIANCES,
                     style: RunStyle | None = None) -> tuple[Room, list[dict[str, Any]]]:
    """A ready kitchen: its room and every unit (spec, label, placement), placed wall by wall, left to right."""
    types = list(types)
    style = style or RunStyle()

    def kind(appliance_key: str) -> ApplianceType:
        found = find_type(types, appliance_key) or find_type(DEFAULT_APPLIANCES, appliance_key)
        return found

    if key == "straight_36":
        room = preset("single", [3600])
        room = room.with_opening(new_opening(room, "window", 1, position=2200, width=800, height=1100,
                                             elevation=1100))
        floor = [("app", "fridge_builtin_178", "tall"), ("base", dict(width=400, door_count=1, shelf_count=1)),
                 ("app", "oven_60", "base", "hob_60"), ("base", dict(width=600, drawer_count=3, shelf_count=0)),
                 ("sink", dict(width=800, door_count=2, shelf_count=0), "sink_drainer"),
                 ("app", "dishwasher_60_integrated", None)]
        wall = [("wall", dict(width=400, door_count=1, shelf_count=2), 600), ("app", "hood_chimney_60", None, 1000),
                ("wall", dict(width=600, door_count=1, shelf_count=2), 1600),
                ("wall", dict(width=600, door_count=1, shelf_count=2), 3000)]
        plan = [(1, floor), (1, wall)]
    elif key == "l_30_23":
        room = preset("l", [3000, 2300])
        room = room.with_opening(new_opening(room, "window", 2, position=900, width=800, height=1100, elevation=1100))
        corner = dict(width=900, corner_width=900, corner_type="l_shape", corner_side="right", door_count=2,
                      shelf_count=1, handle_type="bar" if style.fields().get("handle_type", "bar") != "knob" else "knob")
        first = [("app", "fridge_builtin_178", "tall"), ("base", dict(width=600, drawer_count=3, shelf_count=0)),
                 ("app", "oven_60", "base", "hob_60"), ("base", dict(width=300, door_count=1, shelf_count=1)),
                 ("base", corner)]
        second = [("sink", dict(width=800, door_count=2, shelf_count=0), "sink_drainer"),
                  ("app", "dishwasher_60_integrated", None)]
        wall_first = [("wall", dict(width=600, door_count=1, shelf_count=2), 600),
                      ("app", "hood_chimney_60", None, 1200), ("wall", dict(width=300, door_count=1, shelf_count=2),
                                                                1800),
                      ("wall", dict(width=900, door_count=2, shelf_count=2), 2100)]
        # The first wall cabinet of the short wall starts in front of the long wall's corner cabinet.
        wall_second = [("wall", dict(width=562, door_count=1, shelf_count=2), None),
                       ("wall", dict(width=600, door_count=1, shelf_count=2), 1700)]
        plan = [(1, first), (2, second), (1, wall_first), (2, wall_second)]
    elif key == "galley_30":
        room = preset("galley", [3000, 3000], galley_width=2400)
        room = room.with_opening(new_opening(room, "window", 2, position=1000, width=800, height=1100,
                                             elevation=1100))
        first = [("app", "fridge_builtin_178", "tall"), ("base", dict(width=600, drawer_count=3, shelf_count=0)),
                 ("app", "oven_60", "base", "hob_60"), ("base", dict(width=600, door_count=1, shelf_count=1)),
                 ("base", dict(width=600, drawer_count=2, shelf_count=0))]
        second = [("base", dict(width=400, door_count=1, shelf_count=1)),
                  ("base", dict(width=600, door_count=1, shelf_count=1)),
                  ("sink", dict(width=800, door_count=2, shelf_count=0), "sink_drainer"),
                  ("app", "dishwasher_60_integrated", None), ("base", dict(width=600, drawer_count=3, shelf_count=0))]
        wall_first = [("wall", dict(width=600, door_count=1, shelf_count=2), 600),
                      ("app", "hood_chimney_60", None, 1200), ("wall", dict(width=600, door_count=1, shelf_count=2),
                                                                1800),
                      ("wall", dict(width=600, door_count=1, shelf_count=2), 2400)]
        wall_second = [("wall", dict(width=400, door_count=1, shelf_count=2), 0),
                       ("wall", dict(width=600, door_count=1, shelf_count=2), 400),
                       ("wall", dict(width=600, door_count=1, shelf_count=2), 1800),
                       ("wall", dict(width=600, door_count=1, shelf_count=2), 2400)]
        plan = [(1, first), (2, second), (1, wall_first), (2, wall_second)]
    elif key == "island_42":
        room = preset("closed", [4200, 3800, 4200, 3800])
        for kind_, wall_, values in (("window", 1, dict(position=2200, width=800, height=1100, elevation=1100)),
                                     ("door", 3, dict(position=600, width=900)),
                                     ("water", 1, dict(position=2650, elevation=500)),
                                     ("waste", 1, dict(position=2850, elevation=400)),
                                     ("socket", 1, dict(position=300, elevation=2050)),
                                     ("socket", 1, dict(position=1300, elevation=300)),
                                     ("socket", 1, dict(position=3800, elevation=300)),
                                     ("socket", 1, dict(position=1300, elevation=2200))):
            room = room.with_opening(new_opening(room, kind_, wall_, **values))
        floor = [("app", "fridge_builtin_178", "tall"), ("base", dict(width=400, door_count=1, shelf_count=1)),
                 ("app", "oven_60", "base", "hob_60"), ("base", dict(width=600, drawer_count=3, shelf_count=0)),
                 ("sink", dict(width=800, door_count=2, shelf_count=0), "sink_drainer"),
                 ("app", "dishwasher_60_integrated", None), ("base", dict(width=600, door_count=1, shelf_count=1))]
        wall = [("wall", dict(width=400, door_count=1, shelf_count=2), 600), ("app", "hood_chimney_60", None, 1000),
                ("wall", dict(width=600, door_count=1, shelf_count=2), 1600),
                ("wall", dict(width=600, door_count=1, shelf_count=2), 3000),
                ("wall", dict(width=600, door_count=1, shelf_count=2), 3600)]
        plan = [(1, floor), (1, wall), (1, ["island"])]
    else:
        raise ValueError(tr("Unknown kitchen template."))
    models: list[dict[str, Any]] = []
    units: list[dict[str, Any]] = []
    counts: Counter = Counter()
    for wall_number, items in plan:
        for item in items:
            if item == "island":
                for unit in island_units(room, models, style, wall_number, 1800.0):
                    units.append(unit)
                    models.append({"name": f"Template{len(models)}", "label": unit["label"],
                                   "parameters": unit["spec"], "placement": unit["placement"]})
                continue
            new = _template_unit(item, style, kind)
            offset = item[3] if item[0] == "app" and len(item) > 3 and isinstance(item[3], (int, float)) else \
                item[2] if item[0] == "wall" else None
            placement = placement_for(room, models, new.spec, new.elevation, wall_number, offset)
            counts[new.label] += 1
            label = f"{new.label} {counts[new.label]}"
            units.append({"spec": asdict(new.spec), "label": label, "placement": placement})
            models.append({"name": f"Template{len(models)}", "label": label, "parameters": asdict(new.spec),
                           "placement": placement})
    return room, units


def _template_unit(item: tuple, style: RunStyle, kind) -> NewUnit:
    what = item[0]
    if what == "base":
        return NewUnit(style.base(**item[1]), 0.0, tr("Base cabinet"))
    if what == "sink":
        return NewUnit(with_cutout(style.base(**item[1]), kind(item[2])), 0.0, tr("Sink cabinet"))
    if what == "wall":
        return NewUnit(style.wall_unit(**item[1]), style.wall_elevation, tr("Wall cabinet"))
    appliance = kind(item[1])
    variant = item[2] if len(item) > 2 and isinstance(item[2], str) else None
    new = unit_for(appliance, style, variant)
    if len(item) > 3 and isinstance(item[3], str):
        new = replace(new, spec=with_cutout(new.spec, kind(item[3])))
    return new


def is_floor(elevation: float) -> bool:
    return elevation < FLOOR_ROW_LIMIT
