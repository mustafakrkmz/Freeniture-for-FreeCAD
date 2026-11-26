"""Checks shared by the commands: the same rules and messages as the CAD layer, without touching FreeCAD."""
from dataclasses import asdict, fields
import math
from typing import Any

from mobilya.domain.cabinet import Cabinet
from mobilya.i18n import tr
from ..registry import ApiError

MAX_LABEL = 80        # mobilya.cad.cabinets.MAX_LABEL and mobilya.cad.solid.pieces.MAX_LABEL
CABINET_FIELDS = frozenset(f.name for f in fields(Cabinet))


def check_label(label: Any, what: str = "cabinet") -> None:
    if label is None:
        return
    if not isinstance(label, str) or not label.strip() or len(label.strip()) > MAX_LABEL:
        if what == "cabinet":
            raise ValueError(tr("A cabinet name must have 1–{maximum} characters.", maximum=MAX_LABEL))
        raise ValueError(tr("A name must have 1–{maximum} characters.", maximum=MAX_LABEL))


def check_placement(placement: Any, what: str = "cabinet") -> None:
    if placement is None:
        return
    values = [placement.get(key, 0) for key in ("x", "y", "z", "rotation")]
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in values):
        if what == "cabinet":
            raise ValueError(tr("The cabinet position must be finite mm/degree values."))
        raise ValueError(tr("The position must be finite mm/degree values."))
    if any(abs(v) > 100000 for v in values[:3]):
        if what == "cabinet":
            raise ValueError(tr("The cabinet position must be within ±100 m."))
        raise ValueError(tr("The position must be within ±100 m."))


def check_length(value: Any, name: str) -> None:
    """Quality round (N6): a height or distance in mm given beside a position: finite and within ±100 m, like the
    position itself (the dry run refuses what the real run would)."""
    if value is None:
        return
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)             or abs(value) > 100000:
        raise ValueError(tr("{name} must be a number of millimetres within ±100 m.", name=name))


def spec_values(cls: type, values: dict[str, Any], what: str) -> dict[str, Any]:
    """Domain values: unknown names refused (as the JSON import does), lists as the domain's tuples."""
    known = {f.name for f in fields(cls)}
    unknown = set(values) - known
    if unknown:
        raise ValueError(tr("{what}: unknown parameters {names}.", what=what, names=", ".join(sorted(unknown))))
    defaults = cls()
    return {k: tuple(v) if isinstance(getattr(defaults, k), tuple) and isinstance(v, list) else v
            for k, v in values.items()}


def build_cabinet(base: dict[str, Any], overrides: dict[str, Any] | None) -> Cabinet:
    """``base`` (a template's or the current parameters) with ``overrides``; the domain refuses the impossible."""
    values = spec_values(Cabinet, {**base, **(overrides or {})}, tr("Cabinet"))
    return Cabinet(**values)


def cabinet_base(args: dict[str, Any]) -> tuple[dict[str, Any], Any]:
    """(parameters, preset) a new cabinet starts from: a template, or the defaults."""
    from mobilya.domain.presets import PRESETS_BY_KEY
    key = args.get("preset")
    if key is None:
        return {}, None
    preset = PRESETS_BY_KEY.get(key)
    if preset is None:
        raise ApiError(tr("Unknown template: {key}", key=key), "not_found")
    return dict(preset.spec), preset


def full_spec(values: Any) -> bool:
    """Every field of a cabinet is given (the panel's calls): nothing has to be read from the model."""
    return isinstance(values, dict) and CABINET_FIELDS <= set(values)


def merged_placement(current: dict[str, Any], given: dict[str, Any] | None) -> dict[str, float]:
    result = {k: float(current.get(k, 0.0)) for k in ("x", "y", "z", "rotation")}
    result.update({k: v for k, v in (given or {}).items()})
    return result


def next_label(title: str, labels: list[str]) -> str:
    """``Title 3`` after the highest number in use (the panel's labels for cabinet templates)."""
    import re
    numbers = [int(match.group(1)) for label in labels if (match := re.fullmatch(re.escape(title) + r" (\d+)", label))]
    return f"{title} {max(numbers, default=0) + 1}"


def numbered(title: str, labels: set[str]) -> str:
    """``Title 3``: the first number not taken (the panel's labels for solid-wood templates)."""
    number = 1
    while f"{title} {number}" in labels:
        number += 1
    return f"{title} {number}"


def parameters(spec: Any) -> dict[str, Any]:
    return asdict(spec)
