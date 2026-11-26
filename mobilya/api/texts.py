"""Every translatable text of the command layer that does not reach ``tr()`` as a literal.

Command summaries and descriptions, the field tables of ``schemas`` and the literal texts given to the
schema helpers (``describe``, ``placement_schema``...) are listed here for the catalogue test
(``mobilya/translations/keys.py``), so a new command's texts are checked like every other string.
"""
import ast
from pathlib import Path

HELPERS = {"describe": (0, 2), "placement_schema": (0,), "cabinet_spec_schema": (0,), "solid_spec_schema": (0,)}


def _helper_literals() -> set[str]:
    keys: set[str] = set()
    for path in Path(__file__).resolve().parent.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "id", None) in HELPERS:
                for index in HELPERS[node.func.id]:
                    if index < len(node.args) and isinstance(node.args[index], ast.Constant) \
                            and isinstance(node.args[index].value, str):
                        keys.add(node.args[index].value)
    return keys


def api_keys() -> set[str]:
    from . import registry, schemas
    registry._load()
    keys = {c.summary for c in registry.REGISTRY.values()} | {c.description for c in registry.REGISTRY.values()}
    for table in (schemas.CABINET_FIELDS, schemas.SOLID_FIELDS):
        for label, _unit, note in table.values():
            keys |= {label, note}
    keys |= {label for label, _unit in schemas.WALL_TEXTS.values()}
    keys |= {label for label, _unit in schemas.OPENING_TEXTS.values()}
    keys |= set(schemas.NAME_TEXTS.values()) | set(schemas.WORD_UNITS)
    return {key for key in keys | _helper_literals() if key.strip()}
