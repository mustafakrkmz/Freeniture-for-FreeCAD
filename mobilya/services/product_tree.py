"""The product tree (November 2026): every cabinet of the project and its parts, by kind, in the workshop's words.

Cabinet › carcass, shelves, doors, drawers (each drawer with its front and its box), fillers and panels › part. A
part row carries its cut size and material; a click on it opens "This part" (``MobilyaApp.select_from_tree``). Pure
Python, no FreeCAD, no Qt: the panel's ``ProductTreeView`` only draws these nodes.
"""
from dataclasses import dataclass
import re
from typing import Any

from mobilya import units
from mobilya.domain.cabinet import Cabinet, CabinetPart
from mobilya.domain.material_names import shown as material_label
from mobilya.i18n import tr

DRAWER = re.compile(r"(drawer(?:_b\d+)?_\d+)_")
# The kinds in the order they are built: (key, heading). Doors and drawer fronts are both "front" parts.
KINDS = (("carcass", "Carcass"), ("shelves", "Shelves"), ("doors", "Doors"), ("drawers", "Drawers"),
         ("other", "Fillers, panels and worktop"))
CARCASS_GROUPS = {"carcass", "back", "plinth"}


@dataclass(frozen=True)
class TreeNode:
    title: str
    detail: str = ""
    kind: str = "group"         # project | cabinet | group | drawer | part
    owner: str = ""             # the cabinet's document name
    roles: tuple[str, ...] = ()  # what a click selects ("This part"); empty for a heading
    children: tuple["TreeNode", ...] = ()

    def count(self) -> int:
        """Parts under this node (a part counts itself)."""
        return 1 if self.kind == "part" else sum(child.count() for child in self.children)


def _kind(part: CabinetPart) -> str:
    if part.group in CARCASS_GROUPS:
        return "carcass"
    if part.group == "shelf":
        return "shelves"
    if part.group == "drawer" or (part.group == "front" and DRAWER.match(part.role)):
        return "drawers"
    if part.group == "front":
        return "doors"
    return "other"


def part_detail(part: CabinetPart) -> str:
    """The cut size, the largest first and the thickness last, and the material: "1782 × 552 × 18 mm · Suntalam"."""
    length, width, thickness = sorted(part.size, reverse=True)
    size = units.sizes((length, width, thickness))
    return " · ".join(filter(None, (size + units.mm_suffix(), material_label(part.material))))


def _part(owner: str, part: CabinetPart) -> TreeNode:
    return TreeNode(part.display_name or part.role, part_detail(part), "part", owner, (part.role,))


def _group(owner: str, title: str, children: list[TreeNode]) -> TreeNode:
    count = sum(child.count() for child in children)
    return TreeNode(title, tr("{count} parts", count=count), "group", owner, (), tuple(children))


def _drawers(owner: str, parts: list[CabinetPart]) -> list[TreeNode]:
    """One node per drawer: its front first, then its box; a click on the drawer opens its front."""
    found: dict[str, list[CabinetPart]] = {}
    loose = []
    for part in parts:
        match = DRAWER.match(part.role)
        if match:
            found.setdefault(match.group(1), []).append(part)
        else:
            loose.append(part)
    nodes = []
    for key, members in found.items():
        members.sort(key=lambda p: not p.role.endswith("_face"))
        face = members[0]
        title = _drawer_title(face) if face.role.endswith("_face") else (face.display_name or key)
        roles = (face.role,) if face.role.endswith("_face") else ()
        nodes.append(TreeNode(title, tr("{count} parts", count=len(members)), "drawer", owner, roles,
                              tuple(_part(owner, p) for p in members)))
    return nodes + [_part(owner, p) for p in loose]


def _drawer_title(face: CabinetPart) -> str:
    """"Drawer 1 (Bay 2)" from the front's role: the number and the bay as the parts' own names write them."""
    match = re.fullmatch(r"drawer(?:_b(\d+))?_(\d+)_face", face.role)
    if match is None:
        return face.display_name or face.role
    bay, number = match.groups()
    text = tr("Drawer {number}", number=int(number))
    return f"{text} ({tr('Bay {number}', number=int(bay))})" if bay else text


def cabinet_node(model: dict[str, Any]) -> TreeNode:
    """A cabinet of the project with its parts by kind; a cabinet whose values no longer build says why."""
    owner = model.get("name", "")
    label = model.get("label") or owner
    try:
        cabinet = Cabinet.of(model["parameters"])
    except (TypeError, ValueError, KeyError) as exc:
        return TreeNode(label, f"⚠ {exc}", "cabinet", owner)
    size = units.sizes((cabinet.width, cabinet.height, cabinet.depth))
    by_kind: dict[str, list[CabinetPart]] = {key: [] for key, _ in KINDS}
    for part in cabinet.parts():
        by_kind[_kind(part)].append(part)
    groups = []
    for key, heading in KINDS:
        parts = by_kind[key]
        if not parts:
            continue
        children = _drawers(owner, parts) if key == "drawers" else [_part(owner, p) for p in parts]
        groups.append(_group(owner, tr(heading), children))
    count = sum(group.count() for group in groups)
    return TreeNode(label, tr("{size} · {count} parts", size=size + units.mm_suffix(), count=count),
                    "cabinet", owner, (), tuple(groups))


def project_tree(project: dict[str, Any] | None) -> TreeNode:
    """The project with its cabinets, in the order they were made."""
    cabinets = tuple(cabinet_node(model) for model in (project or {}).get("cabinets", []))
    title = (project or {}).get("label") or (project or {}).get("name") or tr("Project")
    return TreeNode(title, tr("{count} cabinets", count=len(cabinets)), "project", "", (), cabinets)


def find(node: TreeNode, owner: str, roles: tuple[str, ...] = ()) -> TreeNode | None:
    """The node of a cabinet (no roles) or of the part(s) with these roles, for showing a 3D pick in the tree."""
    if node.owner == owner and ((not roles and node.kind == "cabinet") or (roles and node.roles == tuple(roles))):
        return node
    for child in node.children:
        hit = find(child, owner, roles)
        if hit is not None:
            return hit
    return None
