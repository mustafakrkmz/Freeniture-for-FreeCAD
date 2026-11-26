"""What Formniture is editing: a Freeniture front (the round trip) or a loose door of its own. Pure Python.

A ``Target`` carries all Formniture needs to show and check the design (the door's size and its current design) and
all Freeniture needs to take it back (the document, the cabinet, the front's role). ``apply_changes`` gives the
exception changes for Freeniture's command layer (``MobilyaApp.change_parts_of``): one Undo step.
"""
from dataclasses import dataclass, field

from mobilya.i18n import tr

LOOSE_SIZE = (446.0, 716.0, 18.0)       # a loose door to start with: a usual 45 cm wall cabinet door


@dataclass(frozen=True)
class Target:
    document: str = ""
    cabinet: str = ""                   # the cabinet's object name ("" for a loose door)
    cabinet_label: str = ""
    role: str = ""                      # door_1, drawer_2_face …
    title: str = ""                     # "Door 1"
    size: tuple = LOOSE_SIZE            # width, height, thickness (mm)
    text: str = ""                      # its design when the edit began ("" none)
    others: tuple = field(default_factory=tuple)    # (role, title, size) of the cabinet's other fronts
    loose: str = ""                     # a loose Formniture door's object name
    front: str = "Y-"                   # the front's face to the room ("X-" / "X+": an L corner's second door)

    @property
    def linked(self) -> bool:
        return bool(self.cabinet and self.role)

    def heading(self) -> str:
        width, height, thickness = self.size
        size = f"{width:g} × {height:g} × {thickness:g} mm"
        if self.linked:
            return " · ".join(bit for bit in (self.cabinet_label, self.title, size) if bit)
        return tr("Loose door · {size}", size=size)


def apply_changes(target: Target, text: str, everywhere: bool = False) -> tuple[list, list[str]]:
    """([(role, "design", text or None)], titles of the fronts left as they are because the design does not fit them).
    ``everywhere``: on every front of the cabinet the design fits (the others are named)."""
    if not target.linked:
        return [], []
    changes = [(target.role, "design", text or None)]
    skipped = []
    if everywhere and text:
        from formniture.domain.build import fits
        from formniture.domain.design import parse
        design = parse(text)
        for role, title, (width, height, thickness) in target.others:
            if fits(design, width, height, thickness):
                skipped.append(title)
            else:
                changes.append((role, "design", text))
    return changes, skipped


def _usable(part) -> bool:
    """A door or a drawer front facing the room: the cabinet's front, or across (an L corner's second door)."""
    return part.group == "front" and part.thickness_axis in ("X", "Y")


def target_from(spec, document: str, cabinet: str, label: str, role: str) -> Target:
    """The target for a Freeniture front (``spec``: its cabinet, ``mobilya.domain.cabinet.Cabinet``); a translated
    ValueError when the part cannot take a design."""
    from mobilya.domain.cabinet import override_keys
    from mobilya.domain.cabinet_exceptions import part_title
    parts = {p.role: p for p in spec.parts()}
    part = parts.get(role)
    if "design" not in override_keys(role):
        raise ValueError(tr("Formniture designs doors and drawer fronts: click one of them."))
    if part is None or not _usable(part):
        raise ValueError(tr("A Formniture design goes on a flat door: make this door flat first."))

    from mobilya.domain.formniture_link import front_face, front_size

    def size(p) -> tuple:
        return tuple(round(value, 2) for value in front_size(p))

    others = tuple((p.role, part_title(spec, p.role), size(p)) for p in parts.values()
                   if p.role != role and "design" in override_keys(p.role) and _usable(p))
    text = spec.overrides_by_role().get(role, {}).get("design", "")
    return Target(document, cabinet, label, role, part_title(spec, role), size(part), text, others,
                  front=front_face(spec, part))


__all__ = ["LOOSE_SIZE", "Target", "apply_changes", "target_from"]
