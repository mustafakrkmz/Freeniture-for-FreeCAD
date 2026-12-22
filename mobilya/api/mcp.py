"""Freeniture as an MCP server (November 2026): an assistant (Claude Desktop, Claude Code …) drives the FreeCAD window
the user is looking at, e.g. by voice.

    python -m mobilya.api.mcp --data-dir "<FreeCAD user data>/Freeniture"

It speaks MCP (JSON-RPC 2.0, one message per line on stdin/stdout) and needs only the standard library. The tools
are a chosen set of the command catalogue (the whole catalogue would fill an assistant's context) plus
``freeniture_command`` for any other command and ``freeniture_help`` for its arguments. Each tool call is sent to the
assistant bridge of the running Freeniture panel (``mobilya.ui.agent_bridge``: 127.0.0.1, the port and the secret
token from ``agent_bridge.json`` in the data folder, or in the same folder of another FreeCAD version's
user data beside it), so it runs there, in one Undo step, with the permissions the
user gave; when the panel or the bridge is not running, the tool says how to turn it on.
"""
import argparse
import json
import os
import re
import socket
import sys
from pathlib import Path
from typing import IO, Any

PROTOCOL_VERSION = "2025-06-18"
# The tools an assistant sees, by what people make: projects; cabinets (doors, drawers, parts); kitchens and rooms;
# the checks. Every other command (exports, rules, bound parts …) is one freeniture_command away.
TOOLS = ("panel_state", "project_describe", "project_new", "project_open", "project_save", "project_select",
         "templates_list", "cabinet_options", "cabinet_create", "cabinet_update", "cabinet_delete",
         "cabinet_duplicate", "cabinet_move", "door_place", "part_material", "part_adjustable", "part_change",
         "part_reset",
         "room_create", "kitchen_create", "kitchen_plan", "kitchen_module", "appliance_add", "kitchen_fit",
         "view_fronts", "view_xray", "checks_run", "model_undo", "model_redo")
# What a tool gets when the assistant does not say otherwise: the short answers (the long ones cost every later step).
SHORT = {"templates_list": {"details": False}, "project_describe": {"brief": True, "parts": False}}
EXPORTS = ("export_cutlist_csv", "export_banding_csv", "export_quote_pdf", "export_drawing_pdf",
           "export_drilling_pdf", "export_labels_pdf", "export_installation_pdf",
           "export_cnc", "export_step", "export_json", "render_image", "export_sheets_pdf")
INSTRUCTIONS = (
    "Freeniture designs cabinets, kitchens and furniture in FreeCAD; lengths are millimetres. The user often speaks "
    "Turkish: answer in the user's language, in a sentence or two.\n"
    "Work with few calls (every call resends the whole conversation): call panel_state once at the start and again "
    "only after the user clicked or switched projects ('it', 'bunu' = the selected cabinet, else the last one made). "
    "When the request already gives the values, call cabinet_create or cabinet_update directly; look at "
    "cabinet_options only for words you cannot map (joints, back, base and legs, handles, drawer bottoms), "
    "templates_list only when a template is asked for or helps, project_describe only when you need the cabinets' "
    "values. cabinet_update takes only the values that change. The cabinet 'spec' lists every setting by name; "
    "freeniture_help with a command name gives the full meaning of each.\n"
    "Doors on one bay: door_place. Shelves per bay: bay_shelves; shelves at given gaps or a gap split equally: shelf_layouts. Drawers: drawer_count (every bay) or drawer_bays. "
    "One door or one part only (a door's number of hinges, hinge side or opening angle, its style or handle, a shelf's "
    "height, a board's thickness or material): part_change with that part's role, e.g. {'role': 'door_b2_1', 'key': "
    "'hinges', 'value': 4}; part_adjustable with only the cabinet's name lists the roles (door_1, door_b2_1, shelf_02 "
    "…), with a role what it can change. Never rebuild the cabinet or its doors for one part. "
    "See through the furniture: view_xray (on true/false; smart true: only the parts in front of the selection); "
    "hide the doors and fronts: view_fronts. "
    "A board's own shape (rounded, chamfered or notched corners, an arched or hollow edge, an outline): part_change key "
    "'shape', e.g. 'round corner=S2L1 radius=50' (freeniture_help part_shape_sketch). "
    "A cabinet's edge rounded by bending a board (kerfs; any of its 12 edges): cabinet_update spec bends, e.g. "
    "['front_left radius=150 extend=40', 'top_right radius=200 board=top support=2'] (kerf_width, kerf_pitch, "
    "kerf_skin: 6, 10, 2 mm). "
    "Drawers in a metal drawer box (metal sides with the runners, only the bottom and the back cut): spec "
    "runner_system 'samet_smartbox' with box_height none|single|double (gallery rails), box_load 40|65 and "
    "box_colour white|grey; not behind doors. "
    "Carcass joints with Lamello Cabineo: spec connector 'cabineo' with cabineo_type 8|12|8_m6|x and cabineo_colour "
    "white|black. "
    "A gap between the shelves split again (an upright between two shelves, a shelf beside it): spec splits, one text "
    "per split, e.g. ['B1G2 x = 300', 'B1G2.1 z = ='] (bay 1, gap 2 from the bottom; x uprights, z shelves; sizes like "
    "a shelf layout); an upright stands only on fixed shelves: list them in fixed_shelves (they stay fixed). "
    "A door over such spaces: spec space_doors (['B1G2.2', 'B1G2.1.2-3 pair']); a drawer in one: spec space_drawers "
    "(['B1G2.1.1']). "
    "A part's or the whole cabinet's material or colour: part_material with the words as said ('sağ dikmeyi meşe "
    "rengi suntalam yap' → part 'sağ dikme', material 'meşe rengi suntalam'; 'kapakları antrasit yap' → part "
    "'kapaklar', material 'antrasit'). A photo-like picture: render_image through freeniture_command. "
    "Kitchens: room_create, then kitchen_create (a template), kitchen_plan (a wall filled smartly; dry_run shows it, "
    "another seed gives another arrangement) or kitchen_module (one module at the next free place), appliance_add, "
    "kitchen_fit.\n"
    "Verify: after a kitchen, appliances, corner units or changes to several cabinets, run checks_run and tell the "
    "user any problem it finds in plain words; a refused command explains why, say it and offer a fix.\n"
    "Ask one short question instead of guessing when the request is ambiguous (which cabinet, shelves per bay after a "
    "partition, a door's side). Before deleting or changing several cabinets say what will happen and wait for a "
    "yes; dry_run: true shows a result without changing anything. 'Geri al' = model_undo. Outputs go through "
    "freeniture_command: " + ", ".join(EXPORTS) + " (the user must have allowed exports).")
NOT_RUNNING = ("Freeniture is not reachable: open FreeCAD with the Freeniture workbench and turn on ⚙ › Assistant "
               "connection.")
SPEC_NOTE = ("Cabinet settings by name (mm); give only the ones you set or change. Choices and their names: "
             "cabinet_options; meanings: freeniture_help.")


def _catalogue() -> dict[str, dict[str, Any]]:
    from mobilya.api.registry import catalogue
    return {entry["name"]: entry for entry in catalogue(("en",))["commands"]}


def _sentence(text: str, limit: int = 160) -> str:
    """The first sentence of a description, at most ``limit`` characters."""
    first = re.split(r"(?<!e\.g\.)(?<!i\.e\.)(?<=[.;])\s", text.strip(), maxsplit=1)[0]
    return first if len(first) <= limit else first[:limit - 1].rstrip() + "…"


def _is_cabinet(schema: dict[str, Any]) -> bool:
    props = schema.get("properties")
    return isinstance(props, dict) and len(props) > 60 and {"shelf_count", "door_count", "connector"} <= set(props)


def _bare(schema: Any) -> Any:
    """Only what checks a value: its type, choices, range and items (no descriptions)."""
    if not isinstance(schema, dict):
        return schema
    kept = {k: schema[k] for k in ("type", "enum", "minimum", "maximum") if k in schema}
    if "items" in schema:
        kept["items"] = _bare(schema["items"])
    for key in ("anyOf", "oneOf"):
        if key in schema:
            kept[key] = [_bare(s) for s in schema[key]]
    return kept or {}


SAME_FROM = 1200        # characters: a part of a schema this big is given once, later tools point to it


def compact(schema: Any, seen: dict[str, str] | None = None, where: str = "") -> Any:
    """A tool's arguments as an assistant needs them every step: descriptions cut to their first sentence, examples
    and notes left out, a cabinet's settings every one by name with its type and choices but without its description
    (``freeniture_help`` has them all), and a big part met before in another tool (the cabinet settings of
    cabinet_update, checks_run and kitchen_create, the room of kitchen_create)
    only named: "the same as cabinet_create's spec"."""
    seen = {} if seen is None else seen
    if isinstance(schema, list):
        return [compact(item, seen, where) for item in schema]
    if not isinstance(schema, dict):
        return schema
    if _is_cabinet(schema):
        found: dict[str, Any] = {"type": "object", "description": SPEC_NOTE,
                                 "properties": {k: _bare(v) for k, v in schema["properties"].items()}}
    else:
        found = {}
        for key, value in schema.items():
            if key in ("examples", "x-unit", "title", "$comment", "x-units"):
                continue
            if key == "description" and isinstance(value, str):
                found[key] = _sentence(value, 120)
            elif key == "properties" and isinstance(value, dict):
                found[key] = {name: compact(sub, seen, f"{where}.{name}" if where else name)
                              for name, sub in value.items()}
            else:
                found[key] = compact(value, seen, where)
    text = json.dumps(found, sort_keys=True)
    if len(text) < SAME_FROM or not where:
        return found
    if text in seen:
        return {"type": found.get("type", "object"), "description": f"The same as {seen[text]}."}
    seen[text] = where
    return found


def _without_defaults(schema: Any) -> Any:
    """The schema without its ``default`` values: an assistant's client fills a missing value from them, so a
    ``cabinet_update`` with one value given would send every other value at its default and the cabinet would lose
    them. A value left out is filled by the command itself (the current value, the template's); only the short
    answers (``SHORT``) are given back as defaults, on purpose."""
    if isinstance(schema, dict):
        found = {key: _without_defaults(value) for key, value in schema.items() if key not in ("default", "properties")}
        if isinstance(schema.get("properties"), dict):        # a setting may itself be called "default"
            found["properties"] = {name: _without_defaults(value) for name, value in schema["properties"].items()}
        return found
    if isinstance(schema, list):
        return [_without_defaults(value) for value in schema]
    return schema


def tools() -> list[dict[str, Any]]:
    entries = _catalogue()
    found = [{"name": "panel_state", "description": "The open project, its cabinets and the cabinet selected in the "
              "panel. Call it first and after the user clicked something.",
              "inputSchema": {"type": "object", "properties": {}}}]
    seen: dict[str, str] = {}
    for name in TOOLS[1:]:
        entry = entries[name]
        schema = _without_defaults(compact(entry["input_schema"], seen, name))
        props = dict(schema.get("properties", {}))
        for key, value in SHORT.get(name, {}).items():
            if key in props:
                props[key] = {**props[key], "default": value}
        if entry["dry_run"] and entry["access"] != "read":
            props["dry_run"] = {"type": "boolean", "description": "Only show what would happen."}
        schema = {**schema, "properties": props}
        found.append({"name": name, "description": f"{entry['summary']}. {_sentence(entry['description'], 300)}",
                      "inputSchema": schema, "annotations": {"readOnlyHint": entry["access"] == "read"}})
    found.append({"name": "freeniture_command", "description": "Run any other Freeniture command by name: exports, "
                  "rules, bound parts … (freeniture_help lists them).",
                  "inputSchema": {"type": "object", "required": ["command"], "properties": {
                      "command": {"type": "string"}, "args": {"type": "object"},
                      "dry_run": {"type": "boolean"}}}})
    found.append({"name": "freeniture_help", "description": "Without a name: every command with its summary. With a "
                  "name: its full description and arguments (every cabinet setting explained).",
                  "inputSchema": {"type": "object", "properties": {"name": {"type": "string"}}}})
    return found

def _help(name: str | None) -> dict[str, Any]:
    entries = _catalogue()
    if not name:
        return {"commands": {n: f"{e['summary']} ({e['access']})" for n, e in sorted(entries.items())}}
    entry = entries.get(name)
    if entry is None:
        return {"error": f"Unknown command: {name}"}
    return {key: entry[key] for key in ("name", "summary", "description", "access", "dry_run", "input_schema")}


FILE_NAME = "agent_bridge.json"
STILL_ACTIVE = 259                      # GetExitCodeProcess while a Windows process runs


def _alive(pid: Any) -> bool | None:
    """Whether the process that wrote a bridge file still runs (None: cannot tell)."""
    if isinstance(pid, bool) or not isinstance(pid, int) or pid <= 0:
        return None
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        handle = kernel.OpenProcess(0x1000, False, pid)          # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return True if ctypes.get_last_error() == 5 else False   # access denied: it is there
        code = wintypes.DWORD()
        try:
            if not kernel.GetExitCodeProcess(handle, ctypes.byref(code)):
                return None
        finally:
            kernel.CloseHandle(handle)
        return code.value == STILL_ACTIVE
    try:
        os.kill(pid, 0)                                         # POSIX only: signal 0 only asks
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return None
    return True


def bridge_files(data_dir: Path) -> list[Path]:
    """Where the panel may have written its bridge file: the given folder first; when that is FreeCAD's own
    Freeniture folder, also the same folder of every FreeCAD user data folder beside it. FreeCAD 1.1 keeps its user
    data per version (``FreeCAD/v1-1``, earlier ``FreeCAD1-1``), so an assistant set up for one FreeCAD would
    otherwise lose the panel each time FreeCAD moves it (December 2026)."""
    data_dir = Path(data_dir)
    found = [data_dir / FILE_NAME]
    if data_dir.name.lower() not in ("freeniture", "mobilya"):
        return found
    home = next((p for p in list(data_dir.parents)[:3] if p.name.lower().startswith("freecad")), None)
    if home is None:
        return found
    for pattern in (f"FreeCAD*/{data_dir.name}/{FILE_NAME}", f"FreeCAD*/*/{data_dir.name}/{FILE_NAME}"):
        found += sorted(home.parent.glob(pattern))
    seen, unique = set(), []
    for path in found:
        key = str(path.resolve()).lower() if sys.platform == "win32" else str(path.resolve())
        if key not in seen:
            seen.add(key)
            unique.append(path)
    return unique


class Bridge:
    """The way to the running panel: one connection per request."""

    def __init__(self, data_dir: Path, timeout: float = 120.0):
        self.path = Path(data_dir) / FILE_NAME
        self.timeout = timeout

    def targets(self) -> list[tuple[int, str]]:
        """(port, token) of every bridge file that may be the running panel's: those whose FreeCAD still runs,
        the newest first; a file left by a FreeCAD that has ended is not tried."""
        ranked = []
        for path in bridge_files(self.path.parent):
            try:
                found = json.loads(path.read_text(encoding="utf-8"))
                port, token, written = int(found["port"]), str(found["token"]), path.stat().st_mtime
            except (OSError, ValueError, KeyError, TypeError):
                continue
            alive = _alive(found.get("pid"))
            if alive is not False:
                ranked.append((alive is True, written, port, token))
        ranked.sort(key=lambda item: (item[0], item[1]), reverse=True)
        return [(port, token) for _, _, port, token in ranked]

    def send(self, request: dict[str, Any]) -> dict[str, Any]:
        refused = None
        for port, token in self.targets():
            try:
                connection = socket.create_connection(("127.0.0.1", port), timeout=self.timeout)
            except OSError:
                continue                                        # not this one: the next file
            try:
                with connection:
                    connection.sendall((json.dumps({**request, "token": token}, ensure_ascii=False) + "\n").encode())
                    data = b""
                    while not data.endswith(b"\n"):
                        chunk = connection.recv(65536)
                        if not chunk:
                            break
                        data += chunk
            except OSError:
                return {"ok": False, "code": "not_running", "error": NOT_RUNNING}
            try:
                answer = json.loads(data.decode("utf-8"))
            except ValueError:
                return {"ok": False, "code": "failed", "error": "Freeniture gave no answer."}
            if answer.get("code") == "wrong_key" and not answer.get("ok"):  # not "permission": that is the user's no
                refused = answer                                # an old key: nothing was run, try the next file
                continue
            return answer
        return refused or {"ok": False, "code": "not_running", "error": NOT_RUNNING}


def call(bridge: Bridge, name: str, arguments: dict[str, Any]) -> tuple[Any, bool]:
    """(what the tool answers, whether it is an error)."""
    arguments = dict(arguments or {})
    if name == "freeniture_help":
        answer = _help(arguments.get("name"))
        return answer, "error" in answer
    if name == "freeniture_command":
        request = {"command": arguments.get("command", ""), "args": arguments.get("args") or {},
                   "dry_run": bool(arguments.get("dry_run"))}
    elif name == "panel_state" or name in TOOLS:
        dry_run = bool(arguments.pop("dry_run", False))
        arguments = {**SHORT.get(name, {}), **arguments}
        request = {"command": name, "args": arguments, "dry_run": dry_run}
    else:
        return {"error": f"Unknown tool: {name}"}, True
    answer = bridge.send(request)
    if answer.get("ok"):
        return ({"dry_run": True, **answer} if answer.get("dry_run") else answer.get("result")), False
    return {k: answer[k] for k in ("code", "error") if k in answer}, True


def respond(message: dict[str, Any], bridge: Bridge) -> dict[str, Any] | None:
    """The answer to one JSON-RPC message (None for a notification)."""
    method, ident = message.get("method"), message.get("id")
    if ident is None:
        return None
    if method == "initialize":
        from mobilya import __version__
        requested = (message.get("params") or {}).get("protocolVersion") or PROTOCOL_VERSION
        result: Any = {"protocolVersion": requested, "capabilities": {"tools": {}},
                       "serverInfo": {"name": "freeniture", "version": __version__}, "instructions": INSTRUCTIONS}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": tools()}
    elif method == "tools/call":
        params = message.get("params") or {}
        content, error = call(bridge, str(params.get("name", "")), params.get("arguments") or {})
        result = {"content": [{"type": "text", "text": json.dumps(content, ensure_ascii=False, default=str)}],
                  "isError": error}
    else:
        return {"jsonrpc": "2.0", "id": ident, "error": {"code": -32601, "message": f"Unknown method: {method}"}}
    return {"jsonrpc": "2.0", "id": ident, "result": result}


def serve(bridge: Bridge, stdin: IO[str] | None = None, stdout: IO[str] | None = None) -> None:
    stdin, stdout = stdin or sys.stdin, stdout or sys.stdout
    for line in stdin:
        line = line.lstrip("﻿")            # a byte order mark some shells put before the first line
        if not line.strip():
            continue
        try:
            message = json.loads(line)
        except ValueError:
            answer: dict[str, Any] | None = {"jsonrpc": "2.0", "id": None,
                                             "error": {"code": -32700, "message": "Parse error"}}
        else:
            try:
                answer = respond(message, bridge) if isinstance(message, dict) else None
            except Exception as exc:        # a tool must never stop the server
                answer = {"jsonrpc": "2.0", "id": message.get("id"), "error": {"code": -32603, "message": str(exc)}}
        if answer is not None:
            stdout.write(json.dumps(answer, ensure_ascii=False) + "\n")
            stdout.flush()


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m mobilya.api.mcp", description="Freeniture MCP server")
    parser.add_argument("--data-dir", help="Freeniture's data folder (FreeCAD user data/Freeniture)")
    options = parser.parse_args(arguments)
    if options.data_dir:
        data_dir = Path(options.data_dir)
    else:
        from mobilya.settings import Settings
        data_dir = Settings.default().data_dir
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdin.reconfigure(encoding="utf-8")
    serve(Bridge(data_dir))
    return 0


if __name__ == "__main__":
    sys.exit(main())
