"""A small JSON Schema (draft 2020-12 subset) validator, so FreeCAD needs no extra package.

Supported keywords: type, enum, const, required, properties, additionalProperties (bool or schema),
items, minItems, minimum, maximum, exclusiveMinimum, minLength, maxLength, pattern, $ref to
``#/$defs/...``. Annotations (title, description, $id, $schema, examples, default, and extension
keywords starting with ``x-`` such as ``x-unit``) are ignored. Anything else in the schema is an error,
so the schema cannot silently use an unchecked keyword.
"""
import math
import re
from typing import Any

from mobilya.i18n import tr

ANNOTATIONS = {"title", "description", "$id", "$schema", "$comment", "examples", "default", "$defs"}
KEYWORDS = {"type", "enum", "const", "required", "properties", "additionalProperties", "items", "minItems",
            "minimum", "maximum", "exclusiveMinimum", "minLength", "maxLength", "pattern", "$ref"}
TYPES = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None)}


def type_name(kind: str) -> str:
    """Quality round (P3): a JSON type in the language of the message ("string" is "metin" in Turkish)."""
    names = {"string": tr("schema|string"), "number": tr("schema|number"), "integer": tr("schema|integer"),
             "boolean": tr("schema|boolean"), "object": tr("schema|object"), "array": tr("schema|array"),
             "null": tr("schema|null")}
    return names.get(kind, kind)


def _is_type(value: Any, name: str) -> bool:
    if name == "number":
        # Quality round (N6): NaN and infinity are not numbers here (a strict JSON client cannot even read them).
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    if name == "integer":
        return isinstance(value, int) and not isinstance(value, bool) or (isinstance(value, float) and value.is_integer())
    return isinstance(value, TYPES[name])


def errors(instance: Any, schema: dict, root: dict | None = None, path: str = "$") -> list[str]:
    """Every problem found, as ``path: message`` (empty when the instance is valid)."""
    root = root if root is not None else schema
    unknown = {key for key in schema if not key.startswith("x-")} - KEYWORDS - ANNOTATIONS
    if unknown:
        raise ValueError(f"unsupported schema keywords at {path}: {sorted(unknown)}")
    if "$ref" in schema:
        reference = schema["$ref"]
        if not reference.startswith("#/$defs/"):
            raise ValueError(f"unsupported $ref {reference}")
        return errors(instance, root["$defs"][reference.split("/")[-1]], root, path)
    found: list[str] = []
    if "type" in schema:
        kinds = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(_is_type(instance, kind) for kind in kinds):
            kinds_text = f" {tr('schema|or')} ".join(map(type_name, kinds))
            return [tr("{path}: expected {kinds}", path=path, kinds=kinds_text)]
    if "enum" in schema and instance not in schema["enum"]:
        found.append(tr("{path}: not one of {values}", path=path, values=schema["enum"]))
    if "const" in schema and instance != schema["const"]:
        found.append(tr("{path}: must be {value}", path=path, value=repr(schema["const"])))
    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if "minimum" in schema and instance < schema["minimum"]:
            found.append(tr("{path}: below {limit}", path=path, limit=schema["minimum"]))
        if "maximum" in schema and instance > schema["maximum"]:
            found.append(tr("{path}: above {limit}", path=path, limit=schema["maximum"]))
        if "exclusiveMinimum" in schema and instance <= schema["exclusiveMinimum"]:
            found.append(tr("{path}: must be above {limit}", path=path, limit=schema["exclusiveMinimum"]))
    if isinstance(instance, str):
        if len(instance) < schema.get("minLength", 0):
            found.append(tr("{path}: too short", path=path))
        if "maxLength" in schema and len(instance) > schema["maxLength"]:
            found.append(tr("{path}: too long", path=path))
        if "pattern" in schema and not re.search(schema["pattern"], instance):
            found.append(tr("{path}: does not match {pattern}", path=path, pattern=schema["pattern"]))
    if isinstance(instance, list):
        if len(instance) < schema.get("minItems", 0):
            found.append(tr("{path}: needs at least {count} items", path=path, count=schema["minItems"]))
        if "items" in schema:
            for index, item in enumerate(instance):
                found += errors(item, schema["items"], root, f"{path}[{index}]")
    if isinstance(instance, dict):
        for key in schema.get("required", ()):
            if key not in instance:
                found.append(tr("{path}: missing '{key}'", path=path, key=key))
        properties = schema.get("properties", {})
        extra = schema.get("additionalProperties", True)
        for key, value in instance.items():
            if key in properties:
                found += errors(value, properties[key], root, f"{path}.{key}")
            elif extra is False:
                found.append(tr("{path}: unexpected '{key}'", path=path, key=key))
            elif isinstance(extra, dict):
                found += errors(value, extra, root, f"{path}.{key}")
    return found
