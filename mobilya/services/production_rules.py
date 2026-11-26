"""Production rules as a service: the workshop's rule library, a project's own rules, and the plan of an apply.

Pure Python (no FreeCAD, no Qt). Three small layers:

- **store**: the library in ``<user data>/Freeniture/production_rules.json`` (``mobilya-production-rules``; the shipped
  sets when there is none). An unreadable file is reported and never written over; every save is atomic and keeps the
  previous file as ``production_rules.json.bak``. Import adds sets (nothing replaced silently), export writes chosen
  sets with their rules. A project can keep a copy of a set as its own rules (the document's metadata).
- **evaluator**: ``domain.production_rules`` proposes values (the project's rules first, then the chosen set).
- **plan**: ``plan`` turns the proposals into new cabinet specifications — the rule layer (``Cabinet.rule_values``),
  the carcass connector and shelf support, the set's stamp — and checks each with the cabinet's own checks (the
  drilling plan's problems and parts running into each other, like a part exception): a value that would make a
  problem is refused and listed, the others are kept. The rule layer of a cabinet is computed from its geometry and
  the set each time (only values that change what the engine drills are stored), so applying the same set again
  changes nothing. The panel and the command layer apply the plan through ``units_change`` (one Undo step for every
  cabinet) and ``bound_update`` (each bound part).
"""
from dataclasses import dataclass, field, replace
import json
from pathlib import Path
from typing import Any, Iterable

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.overrides import Override, by_role
from mobilya.domain.production_rules import (
    DEFAULT_LIBRARY, Library, Proposal, Rule, RuleSet, evaluate_bound, evaluate_cabinet, export_data, merged,
)
from mobilya.errors import FurnitureError
from mobilya.i18n import tr

FILE_NAME = "production_rules.json"
PROJECT_KEY = "MobilyaProductionRules"          # the document's metadata: the project's own rule set (JSON)
TITLE = "Apply production rules"
RULE_KEYS = ("hinges", "connectors")


# ---------------------------------------------------------------------------------------------- store
def library_path(data_dir: Path) -> Path:
    return Path(data_dir) / FILE_NAME


def load(data_dir: Path) -> Library:
    """The workshop's library (the shipped sets when there is no file). An unreadable file raises (never replaced)."""
    path = library_path(data_dir)
    if not path.is_file():
        return DEFAULT_LIBRARY
    try:
        return Library.from_json(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        raise FurnitureError(tr("The production rule file could not be read and is left as it is: {path} ({problem})",
                                path=str(path), problem=str(exc)[:200])) from exc


def save(data_dir: Path, library: Library) -> None:
    """Atomically, the previous file kept as ``production_rules.json.bak``."""
    path = library_path(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(library.to_json(), ensure_ascii=False, indent=1) + "\n"
    temporary = path.with_suffix(".tmp")
    temporary.write_text(text, encoding="utf-8", newline="\n")
    if path.is_file():
        path.with_name(path.name + ".bak").write_bytes(path.read_bytes())
    temporary.replace(path)


def import_file(data_dir: Path, source: Path) -> list[str]:
    """Add the sets of a rule file (checked first; a bad file changes nothing). Returns the keys added."""
    try:
        incoming = Library.from_json(json.loads(Path(source).read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        raise FurnitureError(tr("The rule file cannot be imported: {problem}", problem=str(exc)[:200])) from exc
    library, added = merged(load(data_dir), incoming)
    if added:
        save(data_dir, library)
    return added


def export_file(library: Library, keys: Iterable[str], target: Path) -> str:
    try:
        data = export_data(library, list(keys))
    except ValueError as exc:
        raise FurnitureError(str(exc)) from exc
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    return str(target)


def project_library(project: dict[str, Any] | None) -> Library | None:
    """The project's own rules (a copy of one set and its rules), None without; an unreadable copy is ignored."""
    text = (project or {}).get("production_rules") or ""
    if not text:
        return None
    try:
        library = Library.from_json(json.loads(text))
    except (ValueError, TypeError, json.JSONDecodeError):
        return None
    return library if len(library.sets) == 1 else None


def project_text(library: Library, key: str) -> str:
    """The metadata text that makes a set (with its rules) the project's own rules."""
    return json.dumps(export_data(library, [key]), ensure_ascii=False, sort_keys=True)


# ---------------------------------------------------------------------------------------------- the plan
@dataclass
class Plan:
    """What applying a set does: every proposal with its status, the new cabinets, the bound parts' new specs."""
    stamp: str
    proposals: list[Proposal] = field(default_factory=list)
    units: list[dict[str, Any]] = field(default_factory=list)       # {"name", "spec"} for units_change
    bound: list[dict[str, Any]] = field(default_factory=list)       # {"name", "spec"} for bound_update
    notes: list[str] = field(default_factory=list)

    @property
    def empty(self) -> bool:
        return not self.units and not self.bound

    def count(self, status: str) -> int:
        return sum(1 for p in self.proposals if p.status == status)


def _groups(library: Library, key: str, project: Library | None) -> tuple[list[tuple[str, list[Rule]]], str]:
    chosen = library.set(key)
    if chosen is None:
        raise FurnitureError(tr("Rule set not found: {key}", key=key))
    groups: list[tuple[str, list[Rule]]] = []
    stamp = chosen.stamp
    if project is not None:
        own = project.sets[0]
        if own.key != chosen.key or own.version != chosen.version:
            groups.append(("project", project.rules_of(own)))
            stamp = f"{own.stamp}+{chosen.stamp}"
    groups.append(("set", library.rules_of(chosen)))
    return groups, stamp


def _default_value(cabinet: Cabinet, item: Proposal) -> int:
    """What the engine makes without a rule (a hinge count by the door height, connectors by the joint length)."""
    from mobilya.domain.drilling import hinge_count, joint_lines, joint_positions
    if item.key == "hinges":
        leaf = cabinet.leaf(item.role)
        return hinge_count(leaf.size[2]) if leaf is not None else 0
    length = next((length for role, _, length in joint_lines(cabinet) if role == item.role), 0.0)
    return len(joint_positions(cabinet.connector, length))


def _layer(cabinet: Cabinet, proposals: list[Proposal], roles: set[str] | None) -> tuple:
    """The cabinet's rule layer after this apply: entries of parts outside the scope stay; inside it, a rule's value is
    stored when it changes what the engine makes by itself."""
    from mobilya.domain.drilling import joint_lines, joint_positions
    kept = [o for o in cabinet.rule_values if roles is not None and o.role not in roles]
    lengths = {role: length for role, _, length in joint_lines(cabinet)}
    for item in proposals:
        if item.key not in RULE_KEYS or item.status not in ("change", "same"):
            continue
        if roles is not None and item.role not in roles:
            continue
        if item.key == "hinges":
            useful = item.proposed != _default_value(cabinet, item)
        else:
            useful = len(joint_positions(cabinet.connector, lengths.get(item.role, 0.0), minimum=item.proposed)) != \
                _default_value(cabinet, item)
        if useful:
            kept.append(Override(item.role, item.key, item.proposed))
    return tuple(kept)


def _candidate(cabinet: Cabinet, proposals: list[Proposal], roles: set[str] | None, stamp: str) -> Cabinet:
    changes: dict[str, Any] = {"rule_values": _layer(cabinet, proposals, roles), "rule_set": stamp}
    for item in proposals:
        if item.target == "cabinet" and item.status == "change":
            changes[item.key] = item.proposed
    return replace(cabinet, **changes)


def _problems(before: Cabinet, after: Cabinet, elevation: float) -> list[str]:
    """New problems the change brings: the drilling plan's (not the informational ones) and parts running into each
    other — the same checks as a part exception."""
    from mobilya.domain.drilling import drilling_plan
    from mobilya.services.overrides import INFORMATIONAL, _overlaps
    known = {(i.code, i.message) for i in drilling_plan(before, elevation).issues}
    found = [i.message for i in drilling_plan(after, elevation).issues
             if i.code not in INFORMATIONAL and (i.code, i.message) not in known]
    names = {p.role: p.display_name for p in after.parts()}
    found += [tr("{part} would run into {other}.", part=names[a], other=names[b])
              for a, b in sorted(_overlaps(after) - _overlaps(before))]
    return found


def plan_cabinet(cabinet: Cabinet, name: str, groups: list, stamp: str, roles: set[str] | None = None,
                 elevation: float = 0.0) -> tuple[list[Proposal], Cabinet]:
    """The proposals for one cabinet and the cabinet they make; values that cannot be built are refused (and kept
    out), every other one goes in."""
    proposals = evaluate_cabinet(cabinet, name, groups)
    if roles is not None:
        proposals = [p for p in proposals if p.role in roles or (not p.role and "" in roles)]
    try:
        candidate = _candidate(cabinet, proposals, roles, stamp)
        problems = _problems(cabinet, candidate, elevation)
    except ValueError as exc:
        candidate, problems = None, [str(exc)]
    if problems:
        # Find the values that bring problems one by one, in order (deterministic); the rest go in.
        accepted: list[Proposal] = [p for p in proposals if p.status != "change"]
        for index, item in enumerate(proposals):
            if item.status != "change":
                continue
            trial = accepted + [item]
            try:
                found = _problems(cabinet, _candidate(cabinet, trial, roles, stamp), elevation)
            except ValueError as exc:
                found = [str(exc)]
            if found:
                proposals[index] = replace(item, status="refused", reason="; ".join(found))
            else:
                accepted.append(item)
        candidate = _candidate(cabinet, accepted, roles, stamp)
    return proposals, candidate


def plan(project: dict[str, Any], library: Library, key: str, names: Iterable[str] | None = None,
         roles: Iterable[str] | None = None, bound: bool = True, joint_sets: Iterable[Any] = ()) -> Plan:
    """What applying the set ``key`` (after the project's own rules) to these cabinets (default: every one) does;
    ``roles``: only these parts of them (a part chosen in the panel; "" = the cabinet itself)."""
    from dataclasses import asdict
    groups, stamp = _groups(library, key, project_library(project))
    wanted = set(names) if names is not None else None
    scope = set(roles) if roles is not None else None
    result = Plan(stamp)
    for model in (project or {}).get("cabinets", []) or []:
        if "error" in model or (wanted is not None and model["name"] not in wanted):
            continue
        try:
            cabinet = Cabinet.of(model["parameters"])
        except (TypeError, ValueError) as exc:
            result.notes.append(tr("{cabinet}: {reason}", cabinet=model.get("label", model["name"]), reason=str(exc)))
            continue
        elevation = float((model.get("placement") or {}).get("z", 0.0))
        proposals, candidate = plan_cabinet(cabinet, model["name"], groups, stamp, scope, elevation)
        result.proposals += [replace(p, unit=model.get("label", model["name"])) for p in proposals]
        # Only the set's stamp would change (every rule already so, kept or in conflict): the cabinet stays untouched.
        if replace(candidate, rule_set=cabinet.rule_set) != cabinet:
            result.units.append({"name": model["name"], "spec": asdict(candidate)})
    if bound and wanted is None and scope is None:
        _plan_bound(project, groups, joint_sets, result)
    return result


def _plan_bound(project: dict[str, Any], groups: list, joint_sets: Iterable[Any], result: Plan) -> None:
    from mobilya.domain.bound.rules import Joints
    from mobilya.domain.bound.spec import BoundPart
    sets = {item.key: item for item in joint_sets}
    for model in (project or {}).get("bound", []) or []:
        if "error" in model:
            continue
        spec = BoundPart.from_json(model["spec"])
        current = spec.joints.rules.key if spec.joints is not None and spec.joints.rules is not None else ""
        item = evaluate_bound(model, groups, current)
        if item is None:
            continue
        if item.status == "change":
            chosen = sets.get(item.proposed)
            if chosen is None:
                item = replace(item, status="refused", reason=tr("Joint rule set not found: {key}", key=item.proposed))
            else:
                joints = spec.joints or Joints()
                new = replace(spec, joints=replace(joints, rules=chosen))    # its own per-face rules stay
                result.bound.append({"name": model["name"], "spec": new.to_json()})
        result.proposals.append(item)


def status_text(item: Proposal) -> str:
    return {"change": tr("will change"), "same": tr("already so"), "kept": tr("kept: its own setting"),
            "conflict": tr("conflict: nothing changed"), "refused": tr("cannot be applied")}[item.status]


__all__ = ["FILE_NAME", "PROJECT_KEY", "Plan", "TITLE", "export_file", "import_file", "library_path", "load", "plan",
           "plan_cabinet", "project_library", "project_text", "save", "status_text"]
