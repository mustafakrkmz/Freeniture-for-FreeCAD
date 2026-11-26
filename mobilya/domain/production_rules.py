"""Production rules (üretim kuralları): the workshop's own rules, without programming. Pure Python: no FreeCAD, no Qt.

A rule is **target → condition → action**: what it looks at (a door, a joint of the carcass, a cabinet, a bound part),
when it applies (a value of that target, in mm or a choice) and what it sets. Three kinds, nothing more:

- **threshold** (eşik): one condition (``<``, ``<=``, ``>``, ``>=``, ``=``, or a range ``from–to``, both ends in);
- **steps** (kademe): one value of the target in bands — "up to 1200 mm: 2; up to 1800 mm: 3; above: 4" (each band's
  upper end belongs to it, the last band has none);
- **combined** (birleşik): up to three conditions, all of them (AND).

No formula language, no ``eval``: fields, operators and actions are fixed lists. The actions are inputs of engines that
exist already: a door's number of hinges (the hinge layout and every hardware check stay ``domain.drilling``'s), the
least number of connectors along a joint (positions by ``drilling.joint_positions``), the carcass connector and the
shelf support of a cabinet, and a bound part's joint rule set (stage BP3). A rule computes no hole.

Rules live in a library (``mobilya-production-rules``, versioned, every rule an id that never changes) and are grouped
in named **rule sets** (a set lists rule ids; its version goes up at every change, so a cabinet records which version
was applied). ``evaluate`` turns a set (and the rules of the project, which come first) into proposed values for one
cabinet: the same model and rules always give the same result (rules in their set order, parts by role).
"""
from dataclasses import dataclass, field, replace
import json
import math
import re
from typing import Any, Iterable

from mobilya.i18n import tr

FORMAT = "mobilya-production-rules"
VERSION = 1
KINDS = ("threshold", "steps", "combined")
KIND_NAMES = {"threshold": "Threshold", "steps": "Steps", "combined": "Combined"}
TARGETS = ("door", "joint", "cabinet", "bound")
TARGET_NAMES = {"door": "Door", "joint": "Joint of the carcass", "cabinet": "Cabinet", "bound": "Bound part"}
# target -> field -> kind ("length" in mm or "choice" with its values)
FIELDS = {
    "door": {"height": "length", "width": "length", "thickness": "length"},
    "joint": {"length": "length", "depth": "length"},
    "cabinet": {"width": "length", "height": "length", "depth": "length", "panel_thickness": "length"},
    "bound": {"length": "length", "width": "length", "thickness": "length", "kind": "choice"},
}
FIELD_NAMES = {"height": "Height", "width": "Width", "thickness": "Thickness", "length": "Length",
               "depth": "Depth of the cabinet", "panel_thickness": "Carcass board", "kind": "Kind of board"}
CHOICES = {"kind": ("shelf", "partition", "divider")}
OPERATORS = ("lt", "le", "gt", "ge", "eq", "between")
OPERATOR_SIGNS = {"lt": "<", "le": "≤", "gt": ">", "ge": "≥", "eq": "=", "between": "–"}
# target -> action -> (kind, low, high or the choices)
ACTIONS = {
    "door": {"hinges": ("int", 2, 8)},
    "joint": {"connectors": ("int", 2, 12)},
    "cabinet": {"connector": ("choice", ("minifix", "confirmat", "dowel", "pocket", "angle", "cabineo")),
                "shelf_support": ("choice", ("pins", "rafix", "hidden", "fixed"))},
    "bound": {"joint_set": ("text",)},
}
ACTION_NAMES = {"hinges": "Number of hinges", "connectors": "Least number of connectors",
                "connector": "Carcass joints", "shelf_support": "Shelf support", "joint_set": "Joint rule set"}
JOINT_CLASSES = ("carcass", "fixed_shelf", "divider", "partition", "rail", "plinth")
JOINT_NAMES = {"carcass": "Bottom and top to the sides", "fixed_shelf": "Fixed shelves", "divider":
               "Fixed middle panels", "partition": "Partitions", "rail": "Back rails", "plinth": "Plinth"}
MAX_CONDITIONS = 3
MAX_STEPS = 8
MAX_NAME = 80
ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,47}")
KEY = re.compile(r"[a-z0-9][a-z0-9_]{0,47}")


def _text(value: Any, name: str, maximum: int = MAX_NAME) -> str:
    if not isinstance(value, str) or not 0 < len(value.strip()) <= maximum:
        raise ValueError(tr("Production rules: {field} must be a text of 1–{maximum} characters.", field=name,
                            maximum=maximum))
    return value.strip()


def _number(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        raise ValueError(tr("Production rules: {field} must be a number of 0 or more.", field=name))
    return float(value)


def check_value(target: str, action: str, value: Any) -> Any:
    """The action's value in its one normal form; a translated ValueError when it does not fit."""
    spec = ACTIONS[target][action]
    if spec[0] == "int":
        if isinstance(value, bool) or not isinstance(value, (int, float)) or float(value) != int(value) or \
                not spec[1] <= int(value) <= spec[2]:
            raise ValueError(tr("{action}: a whole number from {low} to {high}.", action=tr(ACTION_NAMES[action]),
                                low=spec[1], high=spec[2]))
        return int(value)
    if spec[0] == "choice":
        if value not in spec[1]:
            raise ValueError(tr("{action}: one of {choices}.", action=tr(ACTION_NAMES[action]),
                                choices=", ".join(spec[1])))
        return value
    if not isinstance(value, str) or not KEY.fullmatch(value):
        raise ValueError(tr("{action}: the key of a joint rule set.", action=tr(ACTION_NAMES[action])))
    return value


@dataclass(frozen=True)
class Condition:
    field: str
    op: str
    value: Any                      # a number (mm), (low, high) for "between", a choice for a choice field

    def check(self, target: str) -> "Condition":
        if self.field not in FIELDS[target]:
            raise ValueError(tr("Production rules: a {target} has no value {field}.",
                                target=tr(TARGET_NAMES[target]).lower(), field=self.field))
        kind = FIELDS[target][self.field]
        if kind == "choice":
            if self.op != "eq" or self.value not in CHOICES[self.field]:
                raise ValueError(tr("Production rules: {field} is one of {choices}.",
                                    field=tr(FIELD_NAMES[self.field]), choices=", ".join(CHOICES[self.field])))
            return self
        if self.op not in OPERATORS:
            raise ValueError(tr("Production rules: unknown comparison {op}.", op=str(self.op)[:12]))
        if self.op == "between":
            if not isinstance(self.value, (list, tuple)) or len(self.value) != 2:
                raise ValueError(tr("Production rules: a range needs its two ends."))
            low, high = (_number(v, tr(FIELD_NAMES[self.field])) for v in self.value)
            if low > high:
                raise ValueError(tr("Production rules: the range {low}–{high} is upside down.", low=f"{low:g}",
                                    high=f"{high:g}"))
            return replace(self, value=(low, high))
        return replace(self, value=_number(self.value, tr(FIELD_NAMES[self.field])))

    def holds(self, values: dict[str, Any]) -> bool:
        found = values.get(self.field)
        if found is None:
            return False
        if self.op == "eq":
            return found == self.value if isinstance(self.value, str) else abs(float(found) - self.value) < 1e-6
        found = float(found)
        if self.op == "between":
            return self.value[0] - 1e-6 <= found <= self.value[1] + 1e-6
        return {"lt": found < self.value - 1e-6, "le": found <= self.value + 1e-6,
                "gt": found > self.value + 1e-6, "ge": found >= self.value - 1e-6}[self.op]

    def text(self) -> str:
        name = tr(FIELD_NAMES[self.field])
        if self.op == "between":
            return f"{name} {self.value[0]:g}–{self.value[1]:g} mm"
        if isinstance(self.value, str):
            return f"{name} = {self.value}"
        return f"{name} {OPERATOR_SIGNS[self.op]} {self.value:g} mm"

    def to_json(self) -> dict[str, Any]:
        return {"field": self.field, "op": self.op,
                "value": list(self.value) if isinstance(self.value, tuple) else self.value}


@dataclass(frozen=True)
class Step:
    upto: float | None              # the band's upper end (in the band); None: the last band, no end
    value: Any


@dataclass(frozen=True)
class Rule:
    id: str
    name: str
    target: str
    action: str
    kind: str = "threshold"
    conditions: tuple = ()          # threshold: one; combined: up to MAX_CONDITIONS (all of them)
    value: Any = None               # threshold and combined: what the action sets
    field: str = ""                 # steps: the value looked at
    steps: tuple = ()               # steps: the bands, upper ends rising, the last one open
    joints: tuple = ()              # target joint: the joint classes it applies to (() = every joint)
    enabled: bool = True

    def __post_init__(self) -> None:
        if not isinstance(self.id, str) or not ID.fullmatch(self.id):
            raise ValueError(tr("Production rules: a rule id is 1–48 small letters, digits, - or _."))
        object.__setattr__(self, "name", _text(self.name, tr("the rule's name")))
        if self.target not in TARGETS:
            raise ValueError(tr("Production rules: unknown target {target}.", target=str(self.target)[:20]))
        if self.action not in ACTIONS[self.target]:
            raise ValueError(tr("Production rules: a {target} rule cannot set {action}.",
                                target=tr(TARGET_NAMES[self.target]).lower(), action=str(self.action)[:24]))
        if self.kind not in KINDS:
            raise ValueError(tr("Production rules: a rule is a threshold, steps or combined."))
        if not isinstance(self.enabled, bool):
            raise ValueError(tr("Production rules: enabled is true or false."))
        conditions = tuple(c if isinstance(c, Condition) else Condition(**dict(c)) for c in self.conditions)
        conditions = tuple(c.check(self.target) for c in conditions)
        object.__setattr__(self, "conditions", conditions)
        if self.kind == "threshold" and len(conditions) != 1:
            raise ValueError(tr("Production rules: a threshold rule has one condition."))
        if self.kind == "combined" and not 1 <= len(conditions) <= MAX_CONDITIONS:
            raise ValueError(tr("Production rules: a combined rule has 1–{maximum} conditions.",
                                maximum=MAX_CONDITIONS))
        if self.kind == "steps":
            if conditions:
                raise ValueError(tr("Production rules: a steps rule has its bands, not conditions."))
            if self.field not in FIELDS[self.target] or FIELDS[self.target][self.field] != "length":
                raise ValueError(tr("Production rules: the steps of a rule go along a length."))
            steps = tuple(s if isinstance(s, Step) else Step(**dict(s)) for s in self.steps)
            if not 2 <= len(steps) <= MAX_STEPS:
                raise ValueError(tr("Production rules: a steps rule has 2–{maximum} bands.", maximum=MAX_STEPS))
            uppers = [s.upto for s in steps]
            if uppers[-1] is not None or any(u is None for u in uppers[:-1]):
                raise ValueError(tr("Production rules: only the last band is open at the top."))
            ends = [_number(u, tr("a band's end")) for u in uppers[:-1]]
            if any(b <= a for a, b in zip(ends, ends[1:])):
                raise ValueError(tr("Production rules: the bands' ends must rise."))
            steps = tuple(Step(end, check_value(self.target, self.action, s.value))
                          for end, s in zip([*ends, None], steps))
            object.__setattr__(self, "steps", steps)
        else:
            if self.steps or self.field:
                raise ValueError(tr("Production rules: only a steps rule has bands."))
            object.__setattr__(self, "value", check_value(self.target, self.action, self.value))
        joints = tuple(self.joints or ())
        if self.target != "joint" and joints:
            raise ValueError(tr("Production rules: only a joint rule names joints."))
        if any(j not in JOINT_CLASSES for j in joints) or len(set(joints)) != len(joints):
            raise ValueError(tr("Production rules: the joints are some of {classes}.", classes=", ".join(JOINT_CLASSES)))
        object.__setattr__(self, "joints", tuple(j for j in JOINT_CLASSES if j in joints))

    def result(self, values: dict[str, Any], joint: str = "") -> Any:
        """What the rule sets for a target with these values (None: it does not apply)."""
        if not self.enabled or (self.joints and joint not in self.joints):
            return None
        if self.kind == "steps":
            found = values.get(self.field)
            if found is None:
                return None
            for step in self.steps:
                if step.upto is None or float(found) <= step.upto + 1e-6:
                    return step.value
            return None
        return self.value if all(c.holds(values) for c in self.conditions) else None

    def text(self) -> str:
        """The rule in words: "Door: Height 1200–1800 mm → Number of hinges 3"."""
        action = tr(ACTION_NAMES[self.action])
        if self.kind == "steps":
            bands = []
            low = None
            for step in self.steps:
                bands.append(f"≤ {step.upto:g}: {step.value}" if step.upto is not None else
                             f"> {low:g}: {step.value}")
                low = step.upto
            return f"{tr(TARGET_NAMES[self.target])}: {tr(FIELD_NAMES[self.field])} → {action} ({'; '.join(bands)})"
        conditions = tr(" and ").join(c.text() for c in self.conditions)
        joints = f" [{', '.join(tr(JOINT_NAMES[j]) for j in self.joints)}]" if self.joints else ""
        return f"{tr(TARGET_NAMES[self.target])}{joints}: {conditions} → {action} {self.value}"

    def to_json(self) -> dict[str, Any]:
        data: dict[str, Any] = {"id": self.id, "name": self.name, "target": self.target, "action": self.action,
                                "kind": self.kind}
        if self.kind == "steps":
            data["field"] = self.field
            data["steps"] = [{"upto": s.upto, "value": s.value} for s in self.steps]
        else:
            data["conditions"] = [c.to_json() for c in self.conditions]
            data["value"] = self.value
        if self.joints:
            data["joints"] = list(self.joints)
        if not self.enabled:
            data["enabled"] = False
        return data

    @classmethod
    def from_json(cls, data: Any) -> "Rule":
        if not isinstance(data, dict):
            raise ValueError(tr("Production rules: a rule must be an object."))
        known = {"id", "name", "target", "action", "kind", "conditions", "value", "field", "steps", "joints", "enabled"}
        if set(data) - known:
            raise ValueError(tr("Production rules: unknown fields {fields}.", fields=", ".join(sorted(set(data) - known))))
        return cls(data.get("id"), data.get("name"), data.get("target"), data.get("action"),
                   data.get("kind", "threshold"), tuple(data.get("conditions") or ()), data.get("value"),
                   data.get("field", ""), tuple(data.get("steps") or ()), tuple(data.get("joints") or ()),
                   data.get("enabled", True))


@dataclass(frozen=True)
class RuleSet:
    key: str
    name: str
    rules: tuple = ()               # rule ids, in the order they are looked at
    version: int = 1

    def __post_init__(self) -> None:
        if not isinstance(self.key, str) or not KEY.fullmatch(self.key):
            raise ValueError(tr("Production rules: a set key is 1–48 small letters, digits or _."))
        object.__setattr__(self, "name", _text(self.name, tr("the set's name")))
        rules = tuple(self.rules)
        if any(not isinstance(r, str) or not ID.fullmatch(r) for r in rules) or len(set(rules)) != len(rules):
            raise ValueError(tr("Production rules: a set lists its rules once each, by id."))
        object.__setattr__(self, "rules", rules)
        if isinstance(self.version, bool) or not isinstance(self.version, int) or self.version < 1:
            raise ValueError(tr("Production rules: a set's version is a whole number of 1 or more."))

    @property
    def stamp(self) -> str:
        """What a cabinet records: ``key@version``."""
        return f"{self.key}@{self.version}"

    def to_json(self) -> dict[str, Any]:
        return {"key": self.key, "name": self.name, "version": self.version, "rules": list(self.rules)}

    @classmethod
    def from_json(cls, data: Any) -> "RuleSet":
        if not isinstance(data, dict) or set(data) - {"key", "name", "version", "rules"}:
            raise ValueError(tr("Production rules: a set has a key, a name, a version and its rules."))
        return cls(data.get("key"), data.get("name"), tuple(data.get("rules") or ()), data.get("version", 1))


@dataclass(frozen=True)
class Library:
    rules: tuple = ()               # Rule
    sets: tuple = ()                # RuleSet

    def __post_init__(self) -> None:
        ids = [r.id for r in self.rules]
        if len(set(ids)) != len(ids):
            raise ValueError(tr("Production rules: two rules with one id."))
        keys = [s.key for s in self.sets]
        if len(set(keys)) != len(keys):
            raise ValueError(tr("Production rules: two sets with one key."))
        for item in self.sets:
            missing = [r for r in item.rules if r not in ids]
            if missing:
                raise ValueError(tr("Production rules: the set {set} names rules that are not there: {rules}.",
                                    set=item.name, rules=", ".join(missing)))

    def rule(self, rule_id: str) -> Rule | None:
        return next((r for r in self.rules if r.id == rule_id), None)

    def set(self, key: str) -> RuleSet | None:
        return next((s for s in self.sets if s.key == key), None)

    def rules_of(self, item: RuleSet) -> list[Rule]:
        return [self.rule(r) for r in item.rules]

    def to_json(self) -> dict[str, Any]:
        return {"format": FORMAT, "version": VERSION, "rules": [r.to_json() for r in self.rules],
                "sets": [s.to_json() for s in self.sets]}

    @classmethod
    def from_json(cls, data: Any) -> "Library":
        if not isinstance(data, dict) or data.get("format") != FORMAT:
            raise ValueError(tr("This is not a production rule file."))
        if data.get("version") != VERSION:
            raise ValueError(tr("Production rule file version {version} is not supported.",
                                version=str(data.get("version"))[:12]))
        if set(data) - {"format", "version", "rules", "sets"}:
            raise ValueError(tr("Production rules: unknown fields in the file."))
        return cls(tuple(Rule.from_json(r) for r in data.get("rules") or ()),
                   tuple(RuleSet.from_json(s) for s in data.get("sets") or ()))


def new_id(existing: Iterable[str], name: str) -> str:
    """A rule id from its name that no other rule has (ids never change afterwards)."""
    folded = str(name).translate(str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")).lower()
    base = (re.sub(r"[^a-z0-9]+", "-", folded).strip("-") or "rule")[:40].strip("-") or "rule"
    taken = set(existing)
    candidate, number = base, 2
    while candidate in taken:
        candidate = f"{base}-{number}"
        number += 1
    return candidate


def changed_set(item: RuleSet, **changes: Any) -> RuleSet:
    """The set with its changes and the next version (a cabinet keeps which version it was made with)."""
    return replace(item, **changes, version=item.version + 1)


def export_data(library: Library, keys: Iterable[str]) -> dict[str, Any]:
    """These sets with the rules they use (a file to take to another computer or project)."""
    sets = [library.set(k) for k in keys]
    if any(s is None for s in sets):
        raise ValueError(tr("Production rules: a set to export is not there."))
    ids = {r for s in sets for r in s.rules}
    return Library(tuple(r for r in library.rules if r.id in ids), tuple(sets)).to_json()


def merged(library: Library, incoming: Library) -> tuple[Library, list[str]]:
    """The library with the sets (and their rules) of another file: nothing replaced silently — a rule id or set key
    that is already there with other content comes in under a new id / key. Returns the library and what was added."""
    rules = list(library.rules)
    sets = list(library.sets)
    renamed: dict[str, str] = {}
    for rule in incoming.rules:
        current = next((r for r in rules if r.id == rule.id), None)
        if current is None:
            rules.append(rule)
        elif current != rule:
            new = new_id([r.id for r in rules], rule.name)
            renamed[rule.id] = new
            rules.append(replace(rule, id=new))
    added = []
    for item in incoming.sets:
        item = replace(item, rules=tuple(renamed.get(r, r) for r in item.rules))
        current = next((s for s in sets if s.key == item.key), None)
        if current == item:
            continue
        if current is not None:
            base, number = item.key, 2
            while any(s.key == f"{base}_{number}"[:48] for s in sets):
                number += 1
            item = replace(item, key=f"{base}_{number}"[:48], version=1)
        sets.append(item)
        added.append(item.key)
    return Library(tuple(rules), tuple(sets)), added


# ---------------------------------------------------------------------------------------------- defaults
def _r(rule_id, name, target, action, **values) -> Rule:
    return Rule(rule_id, name, target, action, **values)


DEFAULT_RULES = (
    _r("hinges-by-height", "Hinges by door height", "door", "hinges", kind="steps", field="height",
       steps=(Step(1200, 2), Step(1800, 3), Step(None, 4))),
    _r("minifix-long-joints", "A centre cam lock on joints over 500 mm", "joint", "connectors",
       conditions=(Condition("length", "gt", 500),), value=3, joints=("carcass", "fixed_shelf", "divider")),
    _r("deep-cabinet-minifix", "Three cam locks in deep cabinets", "joint", "connectors", kind="combined",
       conditions=(Condition("length", "gt", 500), Condition("depth", "ge", 560)), value=3, joints=("carcass",)),
    _r("carcass-minifix", "Cam locks in the carcass", "cabinet", "connector", conditions=(
        Condition("panel_thickness", "ge", 16),), value="minifix"),
    _r("wardrobe-fixed-shelves", "Fixed shelves in tall cabinets", "cabinet", "shelf_support",
       conditions=(Condition("height", "gt", 1800),), value="fixed"),
    _r("bound-shelves-standard", "Bound shelves on the standard joints", "bound", "joint_set",
       conditions=(Condition("kind", "eq", "shelf"),), value="standard"),
)
DEFAULT_SETS = (
    RuleSet("standard_board", "Standard chipboard", ("hinges-by-height", "minifix-long-joints", "carcass-minifix",
                                                     "bound-shelves-standard")),
    RuleSet("kitchen", "Kitchen cabinets", ("hinges-by-height", "deep-cabinet-minifix", "carcass-minifix")),
    RuleSet("wardrobe", "Wardrobe", ("hinges-by-height", "minifix-long-joints", "wardrobe-fixed-shelves")),
    RuleSet("solid_wood", "Solid-wood furniture", ()),
)
DEFAULT_LIBRARY = Library(DEFAULT_RULES, DEFAULT_SETS)


# ---------------------------------------------------------------------------------------------- evaluation
@dataclass(frozen=True)
class Proposal:
    """One value a rule set proposes for one part (or the cabinet), and what becomes of it."""
    unit: str                       # the cabinet's (or bound part's) name
    role: str                       # the part's role ("" for the cabinet itself)
    target: str
    key: str                        # hinges | connectors | connector | shelf_support | joint_set
    current: Any
    proposed: Any
    rule: str = ""                  # the rule's id
    rule_name: str = ""
    status: str = "change"          # change | same | kept (the part's own setting wins) | conflict | refused
    reason: str = ""
    source: str = "set"             # project | set: where the rule came from
    part: str = ""                  # the part's name, to show


def _matches(rules: list[Rule], values: dict[str, Any], joint: str = "") -> list[tuple[Rule, Any]]:
    return [(rule, value) for rule in rules for value in [rule.result(values, joint)] if value is not None]


def _decide(groups: list[tuple[str, list[Rule]]], values: dict[str, Any], joint: str = "") -> tuple:
    """(rule, value, source, conflict text) by priority: the first group with a match decides; two different values in
    that group are a conflict (nothing is set)."""
    for source, rules in groups:
        found = _matches(rules, values, joint)
        if not found:
            continue
        distinct = {json.dumps(v) for _, v in found}
        if len(distinct) > 1:
            names = "; ".join(f"{r.name} → {v}" for r, v in found)
            return found[0][0], None, source, tr("Rules disagree: {rules}", rules=names)
        return found[0][0], found[0][1], source, ""
    return None, None, "", ""


def evaluate_cabinet(cabinet, name: str, groups: list[tuple[str, list[Rule]]]) -> list[Proposal]:
    """What the rules (``groups``: (source, rules) by priority, the project's first) propose for one cabinet: its doors'
    hinges, its joints' least connectors, its carcass connector and shelf support. Values a part has set itself are
    kept; whether a value can be built is checked by ``services.production_rules`` (the cabinet's own checks)."""
    from mobilya.domain.drilling import carcass_joint_positions, hinge_count, joint_lines
    groups = [(source, [r for r in rules if r.enabled]) for source, rules in groups]
    result: list[Proposal] = []
    own = cabinet.overrides_by_role() if cabinet.overrides else {}
    by_target = {t: [(s, [r for r in rules if r.target == t]) for s, rules in groups] for t in TARGETS}
    for leaf in sorted(cabinet.door_leaves(), key=lambda leaf: leaf.role):
        if leaf.bifold or leaf.track:
            continue
        values = {"height": leaf.size[2], "width": leaf.size[0], "thickness": leaf.size[1]}
        rule, value, source, conflict = _decide(by_target["door"], values)
        if rule is None:
            continue
        current = cabinet.hinges_for(leaf.role) or hinge_count(leaf.size[2])
        item = Proposal(name, leaf.role, "door", "hinges", current, value, rule.id, rule.name, source=source,
                        part=leaf.title)
        if conflict:
            item = replace(item, status="conflict", reason=conflict)
        elif "hinges" in own.get(leaf.role, {}):
            item = replace(item, status="kept", reason=tr("This door has its own number of hinges (This part)."))
        elif value == current:
            item = replace(item, status="same")
        result.append(item)
    parts = {p.role: p for p in cabinet.parts()}
    for role, joint, length in sorted(joint_lines(cabinet)):
        values = {"length": length, "depth": float(cabinet.depth)}
        rule, value, source, conflict = _decide(by_target["joint"], values, joint)
        if rule is None:
            continue
        # The joint engine says how many connectors the joint has now and would have with the rule's least number
        # (the count shown; the rule's number is what is stored).
        current = len(carcass_joint_positions(cabinet, cabinet.connector, length, role))
        item = Proposal(name, role, "joint", "connectors", current, value, rule.id, rule.name, source=source,
                        part=parts[role].display_name if role in parts else role)
        if conflict:
            item = replace(item, status="conflict", reason=conflict)
        elif len(carcass_joint_positions(cabinet, cabinet.connector, length, role, value)) == current:
            item = replace(item, status="same")          # the joint has that many connectors already
        result.append(item)
    values = {"width": float(cabinet.width), "height": float(cabinet.height), "depth": float(cabinet.depth),
              "panel_thickness": float(cabinet.panel_thickness)}
    for action in ("connector", "shelf_support"):
        rule, value, source, conflict = _decide([(s, [r for r in rules if r.action == action])
                                                 for s, rules in by_target["cabinet"]], values)
        if rule is None:
            continue
        current = getattr(cabinet, action)
        item = Proposal(name, "", "cabinet", action, current, value, rule.id, rule.name, source=source,
                        part=tr("Cabinet"))
        if conflict:
            item = replace(item, status="conflict", reason=conflict)
        elif value == current:
            item = replace(item, status="same")
        result.append(item)
    return result


def evaluate_bound(model: dict[str, Any], groups: list[tuple[str, list[Rule]]], current_set: str) -> Proposal | None:
    """A bound part's joint rule set by the rules (its thickness, its first board's length and width, its kind)."""
    copies = model.get("copies") or []
    spec = model.get("spec") or {}
    if not copies:
        return None
    size = sorted((float(v) for v in copies[0].get("size_mm", (0, 0, 0))), reverse=True)
    axes = model.get("axes") or {}
    kind = {0: "partition", 1: "divider", 2: "shelf"}.get(axes.get("t"), "")      # its thickness direction
    values = {"length": size[0], "width": size[1], "thickness": float(spec.get("thickness", size[2])), "kind": kind}
    rules = [(s, [r for r in rules if r.target == "bound" and r.enabled]) for s, rules in groups]
    rule, value, source, conflict = _decide(rules, values)
    if rule is None:
        return None
    item = Proposal(model.get("name", ""), "", "bound", "joint_set", current_set or "—", value, rule.id, rule.name,
                    source=source, part=model.get("label", model.get("name", "")))
    if conflict:
        return replace(item, status="conflict", reason=conflict)
    if value == current_set:
        return replace(item, status="same")
    return item


__all__ = ["ACTIONS", "DEFAULT_LIBRARY", "Condition", "FIELDS", "FORMAT", "JOINT_CLASSES", "KINDS", "Library",
           "Proposal", "Rule", "RuleSet", "Step", "TARGETS", "VERSION", "changed_set", "check_value",
           "evaluate_bound", "evaluate_cabinet", "export_data", "merged", "new_id"]
