"""A local JSON-lines adapter: the reference for a future MCP server or assistant. OFF by default.

Nothing starts it on its own and it opens no network port: a program that wants to drive Freeniture starts
it as a child process and talks over stdin/stdout, one JSON object per line::

    → {"id": 1, "command": "templates_list", "args": {"kind": "cabinet"}}
    ← {"id": 1, "ok": true, "result": {...}}
    → {"id": 2, "command": "cabinet_create", "args": {"preset": "kitchen_base"}, "dry_run": true}
    ← {"id": 2, "ok": true, "dry_run": true, "result": {"parts": [...], "warnings": [...], ...}}

Special requests: ``{"command": "catalogue"}`` (every command with its schema, see ``registry.catalogue``)
and ``{"command": "hello"}`` (version and permissions).

Permissions are given when the adapter is started and cannot be changed by a request:

* read-only commands (``access: read``) and every dry run are always allowed;
* model changes (``access: model``) only with ``allow_model`` (``--allow-model``);
* exports and saving (``access: export``) only with ``allow_export`` (``--allow-export``); even then an
  existing file is replaced only with ``overwrite: true`` and kept as ``.bak`` (``mobilya.api.files``).

Inside FreeCAD (FreeCADCmd)::

    freecadcmd tools/mobilya_headless.py --pass --stdio --allow-model --allow-export

``python -m mobilya.api --stdio`` runs it without FreeCAD (catalogue, templates and previews only).
"""
from dataclasses import dataclass
import json
import sys
from typing import IO, Any

from mobilya import __version__
from mobilya.i18n import tr
from .registry import EXPORT, MODEL, READ, ApiError, catalogue, get, language
from .session import Session

PROTOCOL = "mobilya-jsonl/1"


@dataclass(frozen=True)
class Permissions:
    allow_model: bool = False
    allow_export: bool = False

    def allows(self, access: str, dry_run: bool) -> bool:
        if access == READ or dry_run:
            return True
        return {MODEL: self.allow_model, EXPORT: self.allow_export}.get(access, False)

    def to_json(self) -> dict[str, bool]:
        return {"read": True, "dry_run": True, "model": self.allow_model, "export": self.allow_export}


def handle(request: Any, session: Session, permissions: Permissions) -> dict[str, Any]:
    """One answer for one request (never raises)."""
    if not isinstance(request, dict) or not isinstance(request.get("command"), str):
        return {"ok": False, "code": "invalid_request",
                "error": tr("A request is a JSON object with a command and its arguments.")}
    ident = request.get("id")
    name = request["command"]
    answer: dict[str, Any]
    if name == "hello":
        answer = {"ok": True, "result": {"protocol": PROTOCOL, "version": __version__,
                                         "permissions": permissions.to_json(), "document": session.document,
                                         "freecad": session.cad is not None}}
    elif name == "catalogue":
        # Quality round (P4): only the languages the catalogue has; anything else is English.
        code = request.get("language", "en")
        code = code if code in ("en", "tr") else "en"
        with language(code):
            answer = {"ok": True, "result": catalogue((code, "tr" if code == "en" else "en"))}
    else:
        args = request.get("args") or {}
        dry_run = bool(request.get("dry_run")) or (isinstance(args, dict) and bool(args.get("dry_run")))
        try:
            entry = get(name)
        except ApiError as exc:
            answer = {"ok": False, "command": name, "code": exc.code, "error": str(exc)}
        else:
            if not permissions.allows(entry.access, dry_run and entry.dry_run):
                answer = {"ok": False, "command": name, "code": "permission", "error": tr(
                    "Not allowed: this adapter was started without permission for '{access}' commands; a dry run "
                    "is always allowed.", access=entry.access)}
            else:
                answer = session.run(name, args, dry_run)
    if ident is not None:
        answer = {"id": ident, **answer}
    return answer


def _no_constant(name: str) -> None:
    """NaN, Infinity and -Infinity are not JSON: a request with them is refused."""
    raise ValueError(name)


def serve(session: Session | None = None, permissions: Permissions | None = None, stdin: IO[str] | None = None,
          stdout: IO[str] | None = None) -> int:
    """Answer requests line by line until the input ends; returns the number of requests answered."""
    session = session or Session()
    permissions = permissions or Permissions()
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    count = 0
    for line in stdin:
        if not line.strip():
            continue
        try:
            request = json.loads(line, parse_constant=_no_constant)
        except ValueError:          # also json.JSONDecodeError
            answer = {"ok": False, "code": "invalid_request", "error": tr("This is not a JSON file.")}
        else:
            answer = handle(request, session, permissions)
        try:
            text = json.dumps(answer, ensure_ascii=False, allow_nan=False)    # quality round (N6): strict JSON
        except ValueError:
            text = json.dumps({**({"id": answer["id"]} if "id" in answer else {}), "ok": False, "code": "failed",
                               "error": tr("The answer held a number that is not finite; nothing was sent.")},
                              ensure_ascii=False)
        stdout.write(text + "\n")
        stdout.flush()
        count += 1
    return count
