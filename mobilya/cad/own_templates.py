"""The workshop's own template made again in the FreeCAD model (stage BP5): one transaction, one Undo step.

``create`` receives what ``services.own_templates.creation`` planned (the cabinets with their places in the room, the
box of faces, the bound parts with the template's slot faces) after the plan was solved against the project in pure
Python — so the refusals came first and nothing was touched. Inside the one transaction "Create from own template" the
cabinets are built (``cabinets._create``: their production numbers, parts, holes and worktops as always), then the box
of faces, then the bound parts in order: each gets its production number, its faces are bound to the real objects
(``templates.rename``: ``C1`` → ``Cabinet003``, ``P1/bound_1_01`` → ``BoundPart004/bound_7_01``) and its parameters
are written; the transaction's own ``bound.sync`` solves and builds them all, binds their expressions and plans their
joints. A bound part that comes out otherwise than planned stops the transaction (nothing is left).
"""
from dataclasses import replace
from typing import Any

from mobilya.domain.bound import templates as model
from mobilya.domain.bound.spec import BoundPart
from mobilya.domain.cabinet import Cabinet
from mobilya.i18n import tr
from . import bound, cabinets, face_box, numbering, worktops
from .document_ops import document, transaction

TRANSACTIONS = ("Create from own template",)


def _add_bound(doc: Any, label: str) -> tuple[Any, Any, int]:
    """A new bound part's container and parameter object (as ``bound.create_bound`` makes them), its number."""
    root = doc.addObject("App::Part", "BoundPart")
    params = doc.addObject("App::FeaturePython", "BoundPartParameters")
    params.addProperty("App::PropertyString", "FurnitureKind", "Furniture")
    params.FurnitureKind = bound.PARAMETER_KIND
    root.addProperty("App::PropertyLink", "Parameters", "Bound part")
    root.Parameters = params
    root.addProperty("App::PropertyString", "FurnitureKind", "Bound part")
    root.FurnitureKind = bound.KIND
    number = numbering.give(doc, root)
    root.Label = label or tr("Bound part {number}", number=number)
    params.Label = tr("{part} · Parameters", part=root.Label)
    return root, params, number


def create(document_name: str, plan: dict[str, Any], label: str | None = None) -> dict[str, Any]:
    """Build a planned template (see the module text); returns the names of what was made."""
    doc = document(document_name)
    numbering.freeze(doc)
    names: dict[str, str] = {}
    made: list[str] = []
    with transaction(doc, "Create from own template"):
        for index, item in enumerate(plan.get("cabinets", [])):
            spec = Cabinet(**{k: tuple(v) if isinstance(v, list) and isinstance(getattr(Cabinet(), k), tuple) else v
                              for k, v in item["spec"].items()})
            text = (label if index == 0 and label else item.get("label")) or None
            root = cabinets._create(doc, spec, text, item["placement"], worktops_too=False)
            names[item["slot"]] = root.Name
        if plan.get("cabinets"):
            worktops.sync(doc)
            worktops.verify(doc)
        box = plan.get("box")
        if box is not None:
            obj = face_box._create(doc, box["size"], box["placement"], (label if not plan.get("cabinets") and label
                                                                         else box.get("label")),
                                   box.get("mode", "outer"))
            names[model.BOX] = obj.Name
        numbers: dict[str, int] = {}
        roots = []
        for item in plan.get("parts", []):
            root, params, number = _add_bound(doc, item.get("label", ""))
            names[item["slot"]] = root.Name
            numbers[item["slot"]] = number
            roots.append((item, root, params))
        for item, root, params in roots:
            spec = BoundPart.from_json(item["spec"])
            spec = model.rename(spec, names, {s: n for s, n in numbers.items() if model.PART_SLOT.fullmatch(s)})
            spec = replace(spec, role=f"bound_{numbers[item['slot']]}", label=root.Label)
            bound._ensure_properties(params)
            bound._set(params, spec)
            made.append(root.Name)
        # Solved here once so that a part that does not come out as planned stops the whole step (sync itself never
        # blocks a change); the transaction's own sync then finds everything in place.
        bound.sync(doc)
        for name in made:
            root = doc.getObject(name)
            state = getattr(root.Parameters, "BoundState", "") or "ok"
            if state != "ok":
                problems = list(getattr(root.Parameters, "BoundProblems", []) or [])
                raise RuntimeError(tr("{part} could not be built: {reason}", part=root.Label,
                                      reason=problems[0] if problems else state))
    cabinets._fit(doc)
    return {"document": doc.Name, "names": dict(names), "bound": made,
            "cabinets": [names[c["slot"]] for c in plan.get("cabinets", [])], "box": names.get(model.BOX)}


__all__ = ["TRANSACTIONS", "create"]
