"""The command catalogue: one registration per command, validation, the machine-readable listing.

A command is a name, a short summary and a description (English source strings, translated through
``tr()`` when shown), a JSON Schema for its arguments, its access level and a handler. Adding one is a
single ``@command(...)`` registration in a module of ``mobilya.api.commands`` (see docs/API.md):

    @command("cabinet_move", "Move a cabinet", "Moves a cabinet ...", access=MODEL, undo_steps=1,
             properties=lambda: {"name": name_schema(), "placement": placement_schema()}, required=("name",))
    def cabinet_move(session, args, dry_run):
        ...

Validation runs in this order: the arguments must be a JSON object; the command's own domain check
(``check=``) builds the domain objects and raises the domain's translated message for anything it
refuses; then the JSON Schema catches what the domain does not see (unknown arguments, wrong types).
Pure Python: no FreeCAD, no Qt.
"""
from contextlib import contextmanager
from dataclasses import dataclass, field
import json
from typing import Any, Callable, Iterator

from mobilya import i18n
from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.services import json_schema

READ = "read"          # never changes the model and never writes a file
MODEL = "model"        # changes the FreeCAD document (one Undo step, or none for documents/views)
EXPORT = "export"      # writes files; never overwrites without ``overwrite: true`` (the old file is kept as .bak)
ACCESS = (READ, MODEL, EXPORT)
CATALOGUE_FORMAT = "mobilya-commands"
CATALOGUE_VERSION = "1.0"


class ApiError(FurnitureError):
    """A refused or failed command; ``code`` tells callers why (the message is for people)."""

    def __init__(self, message: str, code: str = "refused") -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class Command:
    name: str
    summary: str                                   # English source string
    description: str                               # English source string
    access: str
    handler: Callable[..., dict[str, Any]]         # (session, args, dry_run) -> JSON-ready result
    properties: Callable[[], dict[str, Any]] = dict   # builds the argument schemas (translated at call time)
    required: tuple[str, ...] = ()
    check: Callable[[Any, dict[str, Any]], None] | None = None   # domain validation; raises ValueError/FurnitureError
    undo_steps: int = 0                            # FreeCAD Undo steps a run adds (model commands)
    needs_document: bool = False
    dry_run: bool = True                           # a preview is possible (read commands are always safe)
    examples: tuple[dict[str, Any], ...] = field(default_factory=tuple)

    def schema(self) -> dict[str, Any]:
        """The JSON Schema of the arguments, descriptions in the active language."""
        properties = dict(self.properties())
        if self.access != READ and self.dry_run:
            properties["dry_run"] = {"type": "boolean", "default": False, "description": tr(
                "Only check and preview: return what would happen (parts, warnings, checks, files) without "
                "changing the model or writing a file.")}
        schema: dict[str, Any] = {"type": "object", "properties": properties, "additionalProperties": False}
        if self.required:
            schema["required"] = list(self.required)
        return schema

    def validate(self, session: Any, args: Any) -> dict[str, Any]:
        """The arguments as plain JSON values; refused with the domain's (translated) message first."""
        if args is None:
            args = {}
        if not isinstance(args, dict):
            raise ApiError(tr("The arguments of a command must be a JSON object."), "invalid_arguments")
        args = plain(args)
        args.pop("dry_run", None)
        problems = json_schema.errors(args, self.schema())
        if self.check is not None:
            try:
                self.check(session, args)
            except ApiError:
                raise
            except (FurnitureError, ValueError) as exc:
                raise ApiError(str(exc), "refused") from exc
            except (TypeError, KeyError, AttributeError, IndexError):
                if not problems:        # shapes the schema allows but the check cannot read
                    raise ApiError(tr("The arguments of a command must be a JSON object."), "invalid_arguments")
        if problems:
            raise ApiError(tr("Invalid arguments for {command}: {problem}", command=self.name, problem=problems[0]),
                           "invalid_arguments")
        return args

    def listing(self) -> dict[str, Any]:
        """The command in the active language (for a tool-calling client or the documentation)."""
        return {"name": self.name, "summary": tr(self.summary), "description": tr(self.description),
                "access": self.access, "undo_steps": self.undo_steps, "needs_document": self.needs_document,
                "dry_run": self.dry_run or self.access == READ, "input_schema": self.schema(),
                "examples": [dict(example) for example in self.examples]}


REGISTRY: dict[str, Command] = {}


def command(name: str, summary: str, description: str, access: str = READ, **options: Any) -> Callable:
    """Decorator: register ``handler(session, args, dry_run)`` as the command ``name``."""
    if access not in ACCESS:
        raise ValueError(f"unknown access level {access!r}")
    if not name.replace("_", "").isalnum() or not name.islower() or len(name) > 64:
        raise ValueError(f"command names are lower-case snake_case: {name!r}")

    def register(handler: Callable[..., dict[str, Any]]) -> Callable[..., dict[str, Any]]:
        if name in REGISTRY:
            raise ValueError(f"command {name!r} is registered twice")
        REGISTRY[name] = Command(name, summary, description, access, handler, **options)
        return handler
    return register


def _load() -> None:
    from mobilya.api import commands  # noqa: F401 - registers every command module


def get(name: str) -> Command:
    _load()
    found = REGISTRY.get(name)
    if found is None:
        raise ApiError(tr("Unknown command: {name}", name=name), "unknown_command")
    return found


def names() -> list[str]:
    _load()
    return sorted(REGISTRY)


def plain(value: Any) -> Any:
    """Tuples become lists, dict keys strings: the value as JSON would give it back."""
    if isinstance(value, dict):
        return {str(k): plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(v) for v in value]
    return value


def json_ready(value: Any) -> Any:
    """``value`` with everything JSON cannot hold turned into text (results must be serialisable)."""
    return json.loads(json.dumps(plain(value), default=str, ensure_ascii=False))


@contextmanager
def language(code: str) -> Iterator[None]:
    """Run with another interface language, then restore the previous one."""
    previous = i18n.language()
    i18n.set_language(code)
    try:
        yield
    finally:
        i18n.set_language(previous)


def catalogue(languages: tuple[str, ...] = ("en", "tr")) -> dict[str, Any]:
    """Every command with its schema, in English (``input_schema``) and the other languages.

    The English schema is the one to hand to a tool-calling client; ``translations`` carries the summary,
    the description and the argument descriptions in each further language.
    """
    _load()
    commands = []
    for name in sorted(REGISTRY):
        entry = REGISTRY[name]
        with language(languages[0]):
            item = entry.listing()
        item["translations"] = {}
        for code in languages[1:]:
            with language(code):
                other = entry.listing()
            item["translations"][code] = {
                "summary": other["summary"], "description": other["description"],
                "arguments": {key: value.get("description", "")
                              for key, value in other["input_schema"]["properties"].items()}}
        commands.append(item)
    with language(languages[0]):
        notes = {"units": tr("Lengths in millimetres, angles in degrees."),
                 "access": {READ: tr("Reads the project; never changes the model or writes a file."),
                            MODEL: tr("Changes the FreeCAD document: each run is one Undo step (Edit ▸ Undo)."),
                            EXPORT: tr("Writes files. An existing file is replaced only with overwrite: true, and "
                                       "the old one is kept beside it as .bak.")}}
    return {"format": CATALOGUE_FORMAT, "version": CATALOGUE_VERSION, "languages": list(languages),
            "notes": notes, "commands": commands}
