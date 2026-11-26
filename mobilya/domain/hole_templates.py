"""Hole templates (delik şablonu, October 2026): how many connectors a carcass joint takes by its length, how far the
first and the last stand from its ends, and the same for the shelf pins across a shelf. The workshop keeps its own
templates in a library and gives one to a cabinet (or to every cabinet) in one click. Pure Python: no FreeCAD, no Qt.

A template is a name and one **rule** for each kind of connector (minifix, confirmat, dowel, pocket screw, angle
connector, shelf pin). A rule is a few ranges anyone can read aloud:

    0–300 mm: 2 · 300–500 mm: 3 · 500–700 mm: 5 · longer than 700 mm: 6
    the first 50 mm from the start (the front edge), the last 50 mm from the end (the back edge)

The connectors in between are spread evenly. A joint's length is the jointed board's size along the joint: the depth
of a bottom, top or fixed shelf, the height of a partition; a shelf pin rule's length is the depth of the shelf, its
first pin from the front of the shelf. "Longer" may be automatic (0): then Freeniture's largest spacing for the
connector decides. A joint too short for two connectors and the two distances keeps the cabinets' own short-joint
rule. A kind the template has no rule for is drilled by Freeniture's rule, and so is every kind of a cabinet without
a template: **Freeniture's template** is that rule, shown in the same words (``freeniture_template``).

The cabinet's connector stays the cabinet's (step 8 of the form, a part's own): the template only says how many and
where, for whichever connector a joint has. A cabinet keeps a **copy** of its template (``Cabinet.hole_template``, a
short JSON text), so a project opens the same on any computer and a template changed later does not change the
cabinets made with it until it is given again. Production rules (``domain.production_rules``) still apply on top:
their least number of connectors wins when it is more. Templates of the first form (one connector each, file
version 1) are read as a template with a rule for that connector.
"""
from dataclasses import dataclass, replace
from functools import lru_cache
import json
import math
from typing import Any

from mobilya.i18n import tr

FORMAT = "mobilya-hole-templates"
VERSION = 2
KINDS = ("minifix", "confirmat", "dowel", "pocket", "angle", "shelf_pin")
JOINT_KINDS = KINDS[:-1]
CONNECTORS = JOINT_KINDS        # the kinds a template of the first form had
END_RANGE = (10.0, 300.0)       # mm: the first / last connector from the ends of the joint
COUNT_RANGE = (1, 20)
LENGTH_RANGE = (50.0, 3000.0)   # mm: where a range ends
MAX_STEPS = 20
MAX_NAME = 60
MAX_TEXT = 8000
PITCH = 32.0                    # the least distance between two connectors (one step of the 32 mm system)
NO_SPACING = 1e9                # shelf pins: automatic is two rows, however deep the shelf


def _text(value: Any) -> str:
    if not isinstance(value, str) or not 0 < len(value.strip()) <= MAX_NAME:
        raise ValueError(tr("A hole template needs a name of 1–{count} characters.", count=MAX_NAME))
    return value.strip()


def _number(value: Any, low: float, high: float, what: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) \
            or not low <= value <= high:
        raise ValueError(tr("Hole template: {what} must be from {low} to {high}.", what=what, low=f"{low:g}",
                            high=f"{high:g}"))
    return round(float(value), 1)


def _count(value: Any, what: str, allow_zero: bool = False) -> int:
    low = 0 if allow_zero else COUNT_RANGE[0]
    if isinstance(value, bool) or not isinstance(value, (int, float)) or float(value) != int(value) \
            or not low <= value <= COUNT_RANGE[1]:
        raise ValueError(tr("Hole template: {what} must be a whole number from {low} to {high}.", what=what,
                            low=low, high=COUNT_RANGE[1]))
    return int(value)


def own_kind(kind: Any) -> bool:
    """A rule for one of the workshop's own connectors ("own:<key>", domain/connectors.py)."""
    return isinstance(kind, str) and kind.startswith("own:") and 4 < len(kind) <= 52


def kind_name(kind: str, connector: Any = None) -> str:
    """The connector's name as the form says it ("Minifix + dowel", …, "Shelf pin"; an own connector's own name)."""
    if kind == "shelf_pin":
        return tr("Shelf pin")
    if own_kind(kind):
        return connector.name if connector is not None else kind[4:]
    from mobilya.domain.drilling import connector_name
    return connector_name(kind)


def spacing_of(kind: str, connector: Any = None) -> float:
    """Freeniture's largest spacing for the kind: what an automatic "longer" goes by."""
    if kind == "shelf_pin":
        return NO_SPACING
    if own_kind(kind):
        return float(connector.spacing) if connector is not None else 300.0
    from mobilya.domain.drilling import JOINT_SPACINGS
    return float(JOINT_SPACINGS[kind])


@dataclass(frozen=True)
class HoleRule:
    """How many connectors of one kind by the length, and how far from the ends."""
    steps: tuple = ()               # ((up to mm, count), …), the lengths rising: the ranges 0–a, a–b, …
    longer: int = 0                 # longer than the last range; 0: by Freeniture's largest spacing (automatic)
    start: float = 50.0             # mm: the first from the start (the front edge)
    end: float = 50.0               # mm: the last from the end (the back edge)
    dowels: bool = True             # minifix: a dowel beside every cam lock

    def __post_init__(self) -> None:
        if not isinstance(self.steps, (list, tuple)) or len(self.steps) > MAX_STEPS:
            raise ValueError(tr("Hole template: at most {count} lines.", count=MAX_STEPS))
        steps = []
        for step in self.steps:
            if not isinstance(step, (list, tuple)) or len(step) != 2:
                raise ValueError(tr("Hole template: a line is a length and a number of connectors."))
            length = _number(step[0], *LENGTH_RANGE, tr("the length of a line"))
            if steps and length <= steps[-1][0]:
                raise ValueError(tr("Hole template: the lengths of the lines must rise ({length} mm after {previous} "
                                    "mm).", length=f"{length:g}", previous=f"{steps[-1][0]:g}"))
            steps.append((length, _count(step[1], tr("the number of connectors"))))
        object.__setattr__(self, "steps", tuple(steps))
        object.__setattr__(self, "longer", _count(self.longer, tr("the number on a longer joint"), allow_zero=True))
        object.__setattr__(self, "start", _number(self.start, *END_RANGE, tr("the distance from the start")))
        object.__setattr__(self, "end", _number(self.end, *END_RANGE, tr("the distance from the end")))
        if not isinstance(self.dowels, bool):
            raise ValueError(tr("Hole template: the dowels beside the cam locks are yes or no."))

    # --- what it drills --------------------------------------------------------------------------------------
    def count(self, length: float) -> int:
        """How many on this length by the ranges; 0: automatic (the largest spacing decides)."""
        for up_to, count in self.steps:
            if length <= up_to + 1e-6:
                return count
        return self.longer

    def positions(self, length: float, spacing: float, minimum: int = 0) -> list[float] | None:
        """Positions from the start, spread evenly from ``start`` to ``length − end``; None when the length is too
        short for two (the caller keeps its short-joint rule)."""
        room = length - self.start - self.end
        if room < PITCH - 1e-6:
            return None
        count = self.count(length) or max(2, math.ceil(room / spacing) + 1)
        count = max(count, int(minimum or 0))
        count = min(count, int(room // PITCH) + 1)          # never closer than 32 mm
        if count == 1:
            return [round(self.start + room / 2, 1)]
        return [round(self.start + i * room / (count - 1), 1) for i in range(count)]

    # --- words --------------------------------------------------------------------------------------------------
    def ranges(self) -> list[tuple[float, float | None, int]]:
        """(from mm, to mm or None for "longer", count); count 0: automatic."""
        result, low = [], 0.0
        for up_to, count in self.steps:
            result.append((low, up_to, count))
            low = up_to
        result.append((low, None, self.longer))
        return result

    def lines(self, kind: str = "minifix", connector: Any = None) -> list[str]:
        """"0–300 mm: 2", "300–500 mm: 3", …, "longer than 700 mm: 6"."""
        result = []
        for low, high, count in self.ranges():
            if high is not None:
                result.append(tr("{low}–{high} mm: {count}", low=f"{low:g}", high=f"{high:g}", count=count))
            elif not self.steps:
                result.append(tr("{count} at every length", count=count) if count else
                              tr("one every {spacing} mm at most", spacing=f"{spacing_of(kind, connector):g}"))
            elif count:
                result.append(tr("longer than {length} mm: {count}", length=f"{low:g}", count=count))
            else:
                result.append(tr("longer than {length} mm: one every {spacing} mm at most", length=f"{low:g}",
                                 spacing=f"{spacing_of(kind, connector):g}"))
        return result

    def describe(self, kind: str, connector: Any = None) -> str:
        """One line: "Minifix + dowel · 0–300 mm: 2 · longer than 300 mm: 3 · 50 mm from the start, …"."""
        ends = tr("the first {start} mm from the front of the shelf, the last {end} mm from its back",
                  start=f"{self.start:g}", end=f"{self.end:g}") if kind == "shelf_pin" else \
            tr("{start} mm from the start, {end} mm from the end", start=f"{self.start:g}", end=f"{self.end:g}")
        words = [kind_name(kind, connector), *self.lines(kind, connector), ends]
        if kind == "minifix" and not self.dowels:
            words.append(tr("no dowel beside the cam locks"))
        return " · ".join(words)

    # --- stored forms ------------------------------------------------------------------------------------------
    def to_json(self, kind: str) -> dict[str, Any]:
        data: dict[str, Any] = {"steps": [[_plain(length), count] for length, count in self.steps],
                                "longer": self.longer, "start": _plain(self.start), "end": _plain(self.end)}
        if kind == "minifix":
            data["dowels"] = self.dowels
        return data

    @classmethod
    def from_json(cls, data: Any) -> "HoleRule":
        if not isinstance(data, dict):
            raise ValueError(tr("Hole template: a rule is an object with its lines and distances."))
        known = {"steps", "longer", "start", "end", "dowels"}
        unknown = sorted(set(data) - known)
        if unknown:
            raise ValueError(tr("Hole template: unknown field {field}.", field=unknown[0]))
        return cls(**{key: (tuple(tuple(step) if isinstance(step, list) else step for step in value)
                            if key == "steps" and isinstance(value, list) else value)
                      for key, value in data.items()})


def _rules(value: Any) -> tuple:
    """((kind, HoleRule), …) in the order of KINDS, from a dict or such pairs."""
    pairs = list(value.items()) if isinstance(value, dict) else value
    if not isinstance(pairs, (list, tuple)):
        raise ValueError(tr("Hole template: its rules are one for each kind of connector."))
    found: dict[str, HoleRule] = {}
    for pair in pairs:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise ValueError(tr("Hole template: its rules are one for each kind of connector."))
        kind, rule = pair
        if kind not in KINDS and not own_kind(kind):
            raise ValueError(tr("Hole template: {kind} is not a kind of connector.", kind=kind))
        found[kind] = rule if isinstance(rule, HoleRule) else HoleRule.from_json(rule)
    return tuple((kind, found[kind]) for kind in (*KINDS, *sorted(k for k in found if own_kind(k))) if kind in found)


@dataclass(frozen=True)
class HoleTemplate:
    name: str
    rules: Any = ()                 # ((kind, HoleRule), …); a kind left out is drilled by Freeniture's rule

    def __post_init__(self) -> None:
        object.__setattr__(self, "name", _text(self.name))
        object.__setattr__(self, "rules", _rules(self.rules))

    def rule(self, kind: str) -> HoleRule | None:
        return dict(self.rules).get(kind)

    def with_rule(self, kind: str, rule: HoleRule | None) -> "HoleTemplate":
        """This template with the kind's rule changed (None: back to Freeniture's)."""
        rules = {k: r for k, r in self.rules if k != kind}
        if rule is not None:
            rules[kind] = rule
        return replace(self, rules=rules)

    def describe(self, kind: str, connector: Any = None) -> str:
        """The kind's rule in one line; a kind without a rule says it follows Freeniture's."""
        rule = self.rule(kind)
        if rule is None:
            return tr("{connector}: Freeniture's rule", connector=kind_name(kind, connector))
        return rule.describe(kind, connector)

    # --- stored forms ------------------------------------------------------------------------------------------
    def to_json(self) -> dict[str, Any]:
        return {"name": self.name, "rules": {kind: rule.to_json(kind) for kind, rule in self.rules}}

    @classmethod
    def from_json(cls, data: Any) -> "HoleTemplate":
        if not isinstance(data, dict):
            raise ValueError(tr("A hole template is an object with a name and its rules."))
        if "connector" in data:                                     # the first form: one connector
            data = dict(data)
            kind = data.pop("connector")
            if kind not in CONNECTORS:
                raise ValueError(tr("Hole template: the connector must be minifix, confirmat, dowel or pocket."))
            name = data.pop("name", None)
            return cls(name, {kind: HoleRule.from_json(data)})
        unknown = sorted(set(data) - {"name", "rules"})
        if unknown:
            raise ValueError(tr("Hole template: unknown field {field}.", field=unknown[0]))
        rules = data.get("rules", {})
        if not isinstance(rules, dict):
            raise ValueError(tr("Hole template: its rules are one for each kind of connector."))
        return cls(data.get("name"), rules)

    def text(self) -> str:
        """The copy a cabinet keeps (one short JSON line)."""
        return json.dumps(self.to_json(), ensure_ascii=False, separators=(",", ":"))


def _plain(value: float) -> float | int:
    return int(value) if float(value).is_integer() else value


# --- Freeniture's own rule, in the same words ------------------------------------------------------------------
def freeniture_rule(kind: str, connector: Any = None) -> HoleRule:
    """The cabinets' own rule as a template rule: two, three and four connectors while the spacing allows, then one
    every largest spacing; shelf pins two rows, 37 mm from the front and the back of the shelf. An own connector goes
    by its own spacing and distance from the ends."""
    from mobilya.domain.drilling import JOINT_END_OFFSET, SYSTEM_LINE
    if kind == "shelf_pin":
        return HoleRule((), 2, SYSTEM_LINE, SYSTEM_LINE)
    spacing = spacing_of(kind, connector)
    end = float(connector.end) if own_kind(kind) and connector is not None else JOINT_END_OFFSET
    steps = tuple(((n - 1) * spacing + 2 * end, n) for n in (2, 3, 4))
    return HoleRule(tuple(step for step in steps if step[0] <= LENGTH_RANGE[1]) or ((LENGTH_RANGE[1], 2),), 0, end,
                    end)


def freeniture_template() -> HoleTemplate:
    """Freeniture's template: what a cabinet without a template drills (shown, not stored, not changed)."""
    return HoleTemplate(tr("Freeniture template"), {kind: freeniture_rule(kind) for kind in KINDS})


def starting_rule(kind: str, connector: Any = None) -> HoleRule:
    """A workshop's rule to begin with: Freeniture's numbers, with a number of its own on longer joints."""
    rule = freeniture_rule(kind, connector)
    return rule if kind == "shelf_pin" else replace(rule, longer=rule.steps[-1][1] + 1)


def user_template(name: str = "") -> HoleTemplate:
    """The workshop's template Freeniture ships with: Freeniture's numbers for every kind, to change."""
    return HoleTemplate(name or tr("User template"), {kind: starting_rule(kind) for kind in KINDS})


@lru_cache(maxsize=256)
def read(text: str) -> HoleTemplate | None:
    """A cabinet's copy of its template; None for "" (Freeniture's rule)."""
    if not text:
        return None
    if not isinstance(text, str) or len(text) > MAX_TEXT:
        raise ValueError(tr("The hole template of a cabinet is a short text."))
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(tr("The hole template of a cabinet could not be read: {error}", error=str(exc))) from exc
    return HoleTemplate.from_json(data)


def normalise(value: Any) -> str:
    """A cabinet's ``hole_template`` in its one stored form: "" or the template's text (a dict is accepted too)."""
    if value in ("", None):
        return ""
    if isinstance(value, HoleTemplate):
        return value.text()
    if isinstance(value, dict):
        return HoleTemplate.from_json(value).text()
    template = read(value)
    return template.text() if template is not None else ""


def defaults() -> list[HoleTemplate]:
    """The library Freeniture ships with (Freeniture's own template is shown above it, not kept in it)."""
    return [user_template()]


def library_to_json(templates: list[HoleTemplate]) -> dict[str, Any]:
    return {"format": FORMAT, "version": VERSION, "templates": [t.to_json() for t in templates]}


def library_from_json(data: Any) -> list[HoleTemplate]:
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise ValueError(tr("This is not a Freeniture hole template file."))
    version = data.get("version")
    if version not in (1, VERSION):
        raise ValueError(tr("Hole template file version {version} cannot be read.", version=version))
    templates = [HoleTemplate.from_json(item) for item in data.get("templates", [])]
    if version == 1:
        # The first form had a template per connector: those stay (a rule for their connector each), and the
        # workshop's template with a rule for every kind comes first, as a new library has it.
        names = {t.name.casefold() for t in templates}
        if user_template().name.casefold() not in names:
            templates.insert(0, user_template())
    names = [t.name.casefold() for t in templates]
    if len(set(names)) != len(names):
        raise ValueError(tr("Two hole templates have the same name."))
    return templates


__all__ = ["KINDS", "JOINT_KINDS", "HoleRule", "HoleTemplate", "defaults", "freeniture_rule", "freeniture_template",
           "kind_name", "library_from_json", "library_to_json", "normalise", "read", "spacing_of", "starting_rule",
           "user_template"]
