"""Material management of a product (October 2026): every material of the project's cabinets by where it is used.

A cabinet takes its materials from a few settings: the carcass (sides, top, bottom, shelves, partitions and the
drawer boxes), the doors and drawer fronts (with the fillers and end panels), the back (with the drawer bottoms) and
the worktop, each with its thickness; the drawer boxes have a thickness of their own in the carcass material. ``uses``
says what the cabinets have in each, ``changed`` makes the cabinets with new choices (one model change for the whole
project), ``own_parts`` lists the parts that have a material of their own (a part exception), and ``needs`` what
each board takes: its parts, its area, the sheets from the stock and the sheets to buy (``services.stock.plan``).

November 2026, for the material screens: ``lines`` lists every board of the project (a material in a thickness) with
what it is used for, its parts and its area; ``replaced`` puts another material (or thickness) in its place in every
cabinet at once; ``groups_for`` and ``group_changed`` give a material to a whole group of a cabinet's parts (every
door and drawer front, every carcass board, the whole cabinet) from "This part". Pure Python.
"""
from dataclasses import dataclass, replace
from typing import Any, Iterable

from mobilya.domain.cabinet import Cabinet
from mobilya.i18n import tr

__all__ = ["GROUPS", "USES", "Line", "Need", "Use", "changed", "group_changed", "groups_for", "lines", "needs",
           "own_parts", "project_materials", "replaced", "uses"]

# key, the setting of its material ("" = the carcass material), the setting of its thickness, English label
USES = (("carcass", "material", "panel_thickness", "Carcass"),
        ("front", "front_material", "front_thickness", "Doors and drawer fronts"),
        ("back", "back_material", "back_thickness", "Back and drawer bottoms"),
        ("drawer", "", "drawer_box_thickness", "Drawer boxes"),
        ("worktop", "worktop_material", "worktop_thickness", "Worktop"))
DETAILS = {"carcass": "sides, top, bottom, shelves, partitions", "front": "with the fillers and end panels",
           "back": "", "drawer": "in the carcass material", "worktop": ""}
# November 2026: the groups a material can go on from "This part": key, label, the settings it changes, the uses whose
# parts follow it (their own materials go).
GROUPS = (("front", "All doors and drawer fronts", ("front_material",), ("front",)),
          ("carcass", "All carcass boards", ("material",), ("carcass", "drawer")),
          ("back", "The back and drawer bottoms", ("back_material",), ("back",)),
          ("cabinet", "The whole cabinet", ("material", "front_material"), ("carcass", "drawer", "front")))
GROUP_NOTES = {"front": "the doors, the drawer fronts, the fillers and end panels",
               "carcass": "sides, top, bottom, shelves, partitions and the drawer boxes",
               "back": "", "cabinet": "carcass, shelves, drawer boxes, doors and drawer fronts; the back stays"}
PROBE = "⁣probe⁣"          # a name no material has: the parts that take it follow that setting


def label(key: str) -> str:
    return tr(next(text for k, _, _, text in USES if k == key))


def detail(key: str) -> str:
    return tr(DETAILS[key]) if DETAILS[key] else ""


@dataclass(frozen=True)
class Use:
    key: str
    materials: tuple[str, ...]          # what the cabinets have (several when they differ)
    thicknesses: tuple[float, ...]
    cabinets: int                       # how many cabinets have this use

    @property
    def material(self) -> str:
        return self.materials[0] if len(self.materials) == 1 else ""

    @property
    def thickness(self) -> float | None:
        return self.thicknesses[0] if len(self.thicknesses) == 1 else None


def _specs(models: Iterable[dict]) -> list[tuple[dict, Cabinet]]:
    found = []
    for model in models:
        try:
            found.append((model, Cabinet.of(model["parameters"])))
        except (TypeError, ValueError, KeyError):
            continue
    return found


def _has(cabinet: Cabinet, key: str) -> bool:
    if key == "worktop":
        return bool(cabinet.worktop_thickness)
    if key == "drawer":
        return any(part.group == "drawer" for part in cabinet.parts())
    return True


def uses(models: Iterable[dict]) -> list[Use]:
    """Each use the cabinets have, with the materials and thicknesses they have in it."""
    specs = _specs(models)
    result = []
    for key, material, thickness, _ in USES:
        having = [cabinet for _, cabinet in specs if _has(cabinet, key)]
        if not having:
            continue
        materials = tuple(dict.fromkeys(getattr(c, material or "material") for c in having))
        thicknesses = tuple(dict.fromkeys(float(getattr(c, thickness)) for c in having))
        result.append(Use(key, materials, thicknesses, len(having)))
    return result


def changed(models: Iterable[dict], choices: dict[str, tuple[str | None, float | None]],
            names: Iterable[str] | None = None) -> list[tuple[dict, Cabinet]]:
    """(model, new cabinet) for every cabinet the choices change: {use: (material or None, thickness or None)}; only
    the cabinets ``names`` when given. A translated ValueError names the cabinet a choice does not fit."""
    names = set(names) if names is not None else None
    result = []
    for model, cabinet in _specs(models):
        if names is not None and model["name"] not in names:
            continue
        values = {}
        for key, material, thickness, _ in USES:
            if key not in choices or not _has(cabinet, key):
                continue
            new_material, new_thickness = choices[key]
            if new_material and material:
                values[material] = new_material.strip()
            if new_thickness:
                values[thickness] = float(new_thickness)
        values = {k: v for k, v in values.items() if getattr(cabinet, k) != v}
        if not values:
            continue
        try:
            result.append((model, replace(cabinet, **values)))
        except ValueError as exc:
            raise ValueError(tr("{cabinet}: {problem}", cabinet=model.get("label", model["name"]),
                                problem=str(exc))) from exc
    return result


def own_parts(models: Iterable[dict]) -> list[tuple[str, str, str, str]]:
    """(cabinet name, cabinet label, part title, material) of every part with a material of its own."""
    from mobilya.domain.cabinet_exceptions import part_title
    found = []
    for model, cabinet in _specs(models):
        for override in cabinet.overrides:
            if override.key == "material":
                found.append((model["name"], model.get("label", model["name"]), part_title(cabinet, override.role),
                              str(override.value)))
    return found


@dataclass(frozen=True)
class Need:
    """What one board (material and thickness) takes in the project."""
    material: str
    thickness: float
    parts: int
    area: float                         # m², the parts' cut sizes
    from_stock: int                     # stock pieces the saw plan cuts
    to_buy: int                         # new sheets


def needs(rows: Iterable[Any], catalog: Any, stock: Any) -> list[Need]:
    """Per board of the cut list: its parts and area, and the sheets the saw plan takes from the stock and buys."""
    from mobilya.services import stock as st
    from mobilya.services.materials import _key
    rows = list(rows)
    if not rows:
        return []
    cut = st.plan(rows, catalog, stock)
    boards: dict[tuple, list] = {}
    for row in rows:
        entry = boards.setdefault(_key(row.material, row.thickness), [row.material, row.thickness, 0, 0.0, 0, 0])
        entry[2] += row.quantity
        entry[3] += row.quantity * row.cut_length * row.cut_width / 1e6
    for layout in cut.nesting.layouts:
        entry = boards.get(_key(layout.material, layout.thickness))
        if entry is not None:
            entry[4 if layout.stock_code else 5] += 1
    return [Need(m, t, parts, round(area, 3), stock_count, buy) for m, t, parts, area, stock_count, buy
            in sorted(boards.values(), key=lambda e: (e[0].casefold(), e[1]))]


# ------------------------------------------------------------------------------------------------ November 2026
def _same(a: str, b: str) -> bool:
    return " ".join(str(a).split()).casefold() == " ".join(str(b).split()).casefold()


def _following(cabinet: Cabinet, setting: str) -> list[Any]:
    """The parts that take their material from a setting (their own materials left out)."""
    probe = replace(cabinet, overrides=tuple(o for o in cabinet.overrides if o.key != "material"), **{setting: PROBE})
    return [part for part in probe.parts() if part.material == PROBE and not part.bought]


def _role(cabinet: Cabinet, role: str) -> str:
    """The role a part is edited by on "This part" (a framed door's stile: its door)."""
    from mobilya.services.part_editor import target
    aim = target(cabinet, role)
    return aim.role if aim is not None else role


def use_roles(cabinet: Cabinet) -> dict[str, tuple[str, ...]]:
    """The roles ("This part") of the parts of each use: carcass, drawer (the boxes), front, back."""
    found: dict[str, list[str]] = {"carcass": [], "drawer": [], "front": [], "back": []}
    for setting, key in (("material", "carcass"), ("front_material", "front"), ("back_material", "back")):
        for part in _following(cabinet, setting):
            use = "drawer" if key == "carcass" and part.group == "drawer" else key
            role = _role(cabinet, part.role)
            if role not in found[use]:
                found[use].append(role)
    return {key: tuple(roles) for key, roles in found.items()}


def group_label(key: str) -> str:
    return tr(next(text for k, text, *_ in GROUPS if k == key))


def group_note(key: str) -> str:
    return tr(GROUP_NOTES[key]) if GROUP_NOTES.get(key) else ""


def groups_for(cabinet: Cabinet, roles: Iterable[str]) -> tuple[tuple[str, str, int], ...]:
    """(key, label, how many parts) of the groups a material for these parts can also go on: the group of the parts'
    own kind (doors, carcass boards, the back) and the whole cabinet."""
    roles = set(roles)
    by_use = use_roles(cabinet)
    result = []
    for key, _, _, follow in GROUPS:
        members = {role for use in follow for role in by_use.get(use, ())}
        if members and (key == "cabinet" or roles & members):
            result.append((key, group_label(key), len(members)))
    return tuple(result)


def group_changed(cabinet: Cabinet, group: str, material: str) -> Cabinet:
    """The cabinet with a material on a whole group: its settings take the material, and the group's parts with a
    material of their own take it too (one model change). A translated ValueError for an empty name."""
    material = " ".join(str(material).split())
    if not material or len(material) > 120:
        raise ValueError(tr("A material name must have 1–120 characters."))
    _, _, settings, follow = next(entry for entry in GROUPS if entry[0] == group)
    by_use = use_roles(cabinet)
    members = {role for use in follow for role in by_use.get(use, ())}
    kept = tuple(o for o in cabinet.overrides if not (o.key == "material" and o.role in members))
    return replace(cabinet, overrides=kept, **{setting: material for setting in settings})


@dataclass(frozen=True)
class Line:
    """One board of the project (a material in a thickness): what it is used for, its parts and its area."""
    material: str
    thickness: float
    uses: tuple[str, ...]               # use keys in the order of USES, then "own" (parts with their own material)
    cabinets: tuple[str, ...]           # the cabinets' names (models)
    parts: int
    area: float                         # m², the parts' sizes
    own: tuple[tuple[str, str, str], ...] = ()     # (cabinet name, role, "Cabinet · part") of the parts' own material

    @property
    def key(self) -> tuple[str, float]:
        return " ".join(self.material.split()).casefold(), round(float(self.thickness), 3)

    @property
    def only_drawers(self) -> bool:
        """Only drawer boxes: they are cut from the carcass material, only their thickness changes on its own."""
        return set(self.uses) == {"drawer"}


def use_words(line: Line) -> str:
    """"Carcass, Drawer boxes, Dolap 1 · Left side (its own material)": what a board is used for, in words."""
    bits = [label(key) for key in line.uses if key != "own"]
    if len(line.own) == 1:
        bits.append(tr("{part} (its own material)", part=line.own[0][2]))
    elif line.own:
        bits.append(tr("{count} parts with their own material", count=len(line.own)))
    return ", ".join(bits)


def lines(models: Iterable[dict]) -> list[Line]:
    """Every board the cabinets are made of, by material and thickness: what each is used for (the uses and the parts
    with a material of their own), in which cabinets, how many parts and how many m²."""
    from mobilya.domain.cabinet_exceptions import part_title
    found: dict[tuple, dict] = {}
    order = [key for key, *_ in USES] + ["own"]

    def add(material: str, thickness: float, use: str, name: str, area: float, own: tuple = ()) -> None:
        material = " ".join(str(material).split())
        entry = found.setdefault((material.casefold(), round(float(thickness), 3)), {
            "material": material, "thickness": float(thickness), "uses": set(), "cabinets": [], "parts": 0,
            "area": 0.0, "own": []})
        entry["uses"].add(use)
        if name not in entry["cabinets"]:
            entry["cabinets"].append(name)
        entry["parts"] += 1
        entry["area"] += area
        if own and own not in entry["own"]:
            entry["own"].append(own)

    for model, cabinet in _specs(models):
        name = model["name"]
        owned = {o.role for o in cabinet.overrides if o.key == "material"}
        by_role: dict[str, str] = {}
        for use, roles in use_roles(cabinet).items():
            for role in roles:
                by_role.setdefault(role, use)
        for part in cabinet.parts():
            if part.bought or not part.material:
                continue
            role = _role(cabinet, part.role)
            length, width, thickness = part.cut_dimensions
            area = length * width / 1e6
            if role in owned:
                add(part.material, thickness, "own", name, area,
                    (name, role, f"{model.get('label', name)} · {part_title(cabinet, role)}"))
            else:
                use = by_role.get(role) or {"drawer": "drawer", "back": "back", "front": "front"}.get(part.group,
                                                                                                 "carcass")
                add(part.material, thickness, use, name, area)
        if cabinet.worktop_thickness:
            add(cabinet.worktop_material, cabinet.worktop_thickness, "worktop", name,
                cabinet.width * cabinet.worktop_depth / 1e6)
    result = [Line(e["material"], e["thickness"], tuple(k for k in order if k in e["uses"]), tuple(e["cabinets"]),
                   e["parts"], round(e["area"], 3), tuple(e["own"])) for e in found.values()]
    return sorted(result, key=lambda line: (min(order.index(k) for k in line.uses), line.material.casefold(),
                                            line.thickness))


def replaced(models: Iterable[dict], material: str, thickness: float, new_material: str | None,
             new_thickness: float | None = None, names: Iterable[str] | None = None
             ) -> tuple[list[tuple[dict, Cabinet]], list[str]]:
    """Another material (or thickness) in place of a board in every cabinet (or ``names``): the settings that have
    it take the new one, and so do the parts that have it as their own material. Returns (model, new cabinet) of the
    cabinets that change and notes in words of what stays. A translated ValueError names the cabinet a change does
    not fit."""
    from mobilya.services import overrides as ov
    from mobilya.domain.cabinet_exceptions import part_title
    names = set(names) if names is not None else None
    new_material = " ".join(str(new_material or "").split()) or None
    if new_material and len(new_material) > 120:
        raise ValueError(tr("A material name must have 1–120 characters."))
    new_thickness = float(new_thickness) if new_thickness else None

    def same_thickness(value: float) -> bool:
        return abs(float(value) - float(thickness)) < 1e-6

    result, notes = [], []
    for model, cabinet in _specs(models):
        if names is not None and model["name"] not in names:
            continue
        title = model.get("label", model["name"])
        values: dict[str, Any] = {}
        drawers = False
        for key, setting, size, _ in USES:
            if not _has(cabinet, key) or not _same(getattr(cabinet, setting or "material"), material) \
                    or not same_thickness(getattr(cabinet, size)):
                continue
            if key == "drawer":
                drawers = True
                if new_thickness:
                    values[size] = new_thickness
                continue
            if new_material:
                values[setting] = new_material
            if new_thickness:
                values[size] = new_thickness
        if drawers and new_material and not _same(new_material, material) and "material" not in values:
            notes.append(tr("{cabinet}: the drawer boxes are cut from the carcass material and keep it.",
                            cabinet=title))
        values = {k: v for k, v in values.items() if getattr(cabinet, k) != v}
        changes: list[tuple[str, str, Any]] = []
        if new_material and not _same(new_material, material):
            owned = {o.role for o in cabinet.overrides if o.key == "material" and _same(str(o.value), material)}
            for part in cabinet.parts():
                role = _role(cabinet, part.role)
                if role in owned and same_thickness(part.cut_dimensions[2]) \
                        and (role, "material", new_material) not in changes:
                    changes.append((role, "material", new_material))
        if not values and not changes:
            continue
        try:
            new = replace(cabinet, **values)
            if changes:
                new = ov.change(new, changes)
        except ValueError as exc:
            raise ValueError(tr("{cabinet}: {problem}", cabinet=title, problem=str(exc))) from exc
        if new_thickness and changes:
            notes.append(tr("{cabinet}: {parts} keep their thickness (a material of their own).", cabinet=title,
                            parts=", ".join(part_title(cabinet, role) for role, _, _ in changes)))
        result.append((model, new))
    return result, notes


def project_materials(models: Iterable[dict]) -> list[str]:
    """The materials the cabinets are made of, each once, in the order they come (the pickers show them first)."""
    found: dict[str, str] = {}
    for _, cabinet in _specs(models):
        names = [cabinet.material, cabinet.front_material, cabinet.back_material]
        if cabinet.worktop_thickness:
            names.append(cabinet.worktop_material)
        names += [str(o.value) for o in cabinet.overrides if o.key == "material"]
        for name in names:
            name = " ".join(str(name).split())
            if name:
                found.setdefault(name.casefold(), name)
    return list(found.values())
