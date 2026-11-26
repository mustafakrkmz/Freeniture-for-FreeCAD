"""Per-part exceptions (stage O1): rules first, then exceptions keyed by a part's stable role.

A piece of furniture is made by its rules (a cabinet's width, shelf count, door style …). An *exception*
changes one setting of one part afterwards: ``shelf_b1_03/deleted=true``, ``door_2/hinge_side=right``,
``left/material=Oak decor``. Exceptions are stored with the furniture (the cabinet's ``overrides`` field, the
native ``Overrides`` property of its parameter object, the project JSON), so every output that reads the parts —
holes, cut list, edge banding, hardware, cost, labels, drawings, CNC, STEP, TechDraw — follows them.

The role is the key, so an exception survives every rule change that keeps its part. When a rule change takes
the part away (fewer shelves) the exception stays and is reported as an *orphan*; it applies again when the part
comes back, and only the user removes it. An exception that the new rules make impossible (a shelf that would
now hit a drawer) is *blocked*: kept, reported with the reason, and not applied until it fits again.

This module is generic (no cabinet knowledge), so solid-wood pieces can use the same layer later: an
``Override`` value, the text form of the native property, the key vocabulary (``KeySpec``), states
(``OverrideState``) and what a property offers to an editor (``Adjustable``). Pure Python, no FreeCAD, no Qt.
"""
from dataclasses import dataclass, field
import math
import re
from typing import Any, Callable, Iterable

from mobilya.i18n import tr

ROLE_PATTERN = re.compile(r"[a-z][a-z0-9_]{0,63}")
KEY_PATTERN = re.compile(r"[a-z][a-z_]{0,31}")
MAX_TEXT = 120
APPLIED, ORPHAN, BLOCKED = "applied", "orphan", "blocked"
STATES = (APPLIED, ORPHAN, BLOCKED)


@dataclass(frozen=True)
class Override:
    """One exception: ``role``/``key`` = ``value`` (text, whole number, mm or yes)."""
    role: str
    key: str
    value: Any

    def text(self) -> str:
        """The native line, e.g. ``shelf_02/rows=2`` (readable in FreeCAD's property editor)."""
        return f"{self.role}/{self.key}={format_value(self.value)}"


def format_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def parse_value(text: str) -> Any:
    """``"true"`` → True, ``"2"`` → 2, ``"512.5"`` → 512.5, anything else stays text."""
    stripped = text.strip()
    if stripped in ("true", "false"):
        return stripped == "true"
    if re.fullmatch(r"[+-]?\d+", stripped):
        return int(stripped)
    if re.fullmatch(r"[+-]?(\d+\.\d*|\.\d+|\d+)([eE][+-]?\d+)?", stripped):
        return float(stripped)
    return text


def parse(item: Any) -> Override:
    """An ``Override`` from itself, a ``{"role", "key", "value"}`` dict (JSON), a triple or a native line."""
    if isinstance(item, Override):
        return item
    if isinstance(item, dict):
        if set(item) != {"role", "key", "value"}:
            raise ValueError(tr("A part exception needs a role, a key and a value."))
        return Override(item["role"], item["key"], item["value"])
    if isinstance(item, (tuple, list)) and len(item) == 3:
        return Override(*item)
    if isinstance(item, str):
        target, separator, value = item.partition("=")
        role, slash, key = target.strip().partition("/")
        if separator and slash:
            return Override(role.strip(), key.strip(), parse_value(value))
    raise ValueError(tr("A part exception must be written as role/key=value: {line}", line=str(item)[:80]))


@dataclass(frozen=True)
class KeySpec:
    """What one exception key accepts: ``kind`` is ``text``, ``choice``, ``int``, ``length`` (mm), ``flag`` or
    ``spec`` (structured text, read and written back in its one form by ``parser``)."""
    key: str
    kind: str
    choices: tuple = ()
    low: float | None = None
    high: float | None = None
    parser: Callable[[str], str] | None = field(default=None, compare=False)

    def check(self, value: Any, role: str) -> Any:
        """The value in its one normal form; a translated ValueError when it does not fit the key."""
        bad = ValueError(tr("{role}: {value} is not a valid value for {key}.", role=role, key=self.key,
                            value=str(value)[:40]))
        if self.kind == "flag":
            if value is not True:
                raise bad
            return True
        if self.kind == "spec":
            if not isinstance(value, str) or self.parser is None:
                raise bad
            return self.parser(value)
        if self.kind == "text":
            if not isinstance(value, str) or not 0 < len(value.strip()) <= MAX_TEXT:
                raise ValueError(tr("A material name must have 1–120 characters."))
            return value.strip()
        if self.kind == "choice":
            if value not in self.choices:
                raise bad
            return value
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise bad
        if self.kind == "int":
            if isinstance(value, float) and not value.is_integer():
                raise bad
            value = int(value)
        else:
            value = round(float(value), 1)
            value = int(value) if value.is_integer() else value
        if (self.low is not None and value < self.low) or (self.high is not None and value > self.high):
            raise bad
        return value


Vocabulary = Callable[[str], dict[str, KeySpec]]


def normalise(items: Any, vocabulary: Vocabulary,
              exclusive: Iterable[tuple[str, str]] = ()) -> tuple[Override, ...]:
    """Every exception checked against the keys its role takes, in one order (by role, then key).

    ``items`` may be a tuple of Overrides/dicts/lines (JSON, the form) or the native string list. Two values for
    one role and key, or two keys of an ``exclusive`` pair on one role, are refused: nothing is guessed."""
    if items is None or items == "":
        return ()
    if isinstance(items, str):
        items = [line for line in items.splitlines() if line.strip()]
    result: dict[tuple[str, str], Override] = {}
    for item in items:
        override = parse(item)
        if not isinstance(override.role, str) or not ROLE_PATTERN.fullmatch(override.role):
            raise ValueError(tr("A part exception names a part that cannot exist: {role}", role=str(override.role)[:64]))
        keys = vocabulary(override.role)
        if not isinstance(override.key, str) or override.key not in keys:
            raise ValueError(tr("{role}: {key} cannot be changed for this part.", role=override.role,
                                key=str(override.key)[:32]))
        value = keys[override.key].check(override.value, override.role)
        slot = (override.role, override.key)
        if slot in result:
            raise ValueError(tr("{role}: two values for {key}.", role=override.role, key=override.key))
        result[slot] = Override(override.role, override.key, value)
    for first, second in exclusive:
        for role, key in list(result):
            if key == first and (role, second) in result:
                raise ValueError(tr("{role}: {first} and {second} cannot both be set.", role=role, first=first,
                                    second=second))
    return tuple(result[slot] for slot in sorted(result))


def native_lines(overrides: Iterable[Override]) -> list[str]:
    return [override.text() for override in overrides]


def by_role(overrides: Iterable[Override]) -> dict[str, dict[str, Any]]:
    """``{role: {key: value}}``."""
    table: dict[str, dict[str, Any]] = {}
    for override in overrides:
        table.setdefault(override.role, {})[override.key] = override.value
    return table


def replaced(overrides: Iterable[Override], role: str, key: str, value: Any = None) -> tuple[Override, ...]:
    """The exceptions with ``role``/``key`` set to ``value`` (None: taken out)."""
    kept = [o for o in overrides if (o.role, o.key) != (role, key)]
    if value is not None:
        kept.append(Override(role, key, value))
    return tuple(sorted(kept, key=lambda o: (o.role, o.key)))


@dataclass(frozen=True)
class OverrideState:
    """How an exception stands with the current rules."""
    override: Override
    state: str                      # applied | orphan (its part is gone) | blocked (cannot be applied now)
    reason: str = ""                # translated: why it is an orphan or blocked


@dataclass(frozen=True)
class Adjustable:
    """One setting of a part an editor can offer (stage O2 "click to adjust").

    ``kind`` as in KeySpec; ``step``/``anchor`` describe the allowed values of a length (e.g. the 32 mm pin row
    through the rule height: anchor + k·step); ``choices`` are (value, translated label) pairs.
    """
    key: str
    label: str
    kind: str
    unit: str = ""
    minimum: float | None = None
    maximum: float | None = None
    step: float | None = None
    anchor: float | None = None
    choices: tuple = ()
    current: Any = None
    rule: Any = None
    changed: bool = False
    note: str = ""
    state: str = APPLIED
    reason: str = ""
    extra: dict = field(default_factory=dict, compare=False)
