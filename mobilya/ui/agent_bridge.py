"""The assistant bridge (November 2026): commands from an assistant run in the FreeCAD window the user is looking at.

OFF until the user turns it on (⚙ › General preferences). It listens on 127.0.0.1 only, on a free port, and answers
JSON lines like ``api.stdio`` (``{"token": …, "id": 1, "command": "cabinet_update", "args": {…}}``); a request
without the secret token is refused. The port and the token are written to ``<user data>/agent_bridge.json`` (removed
when it stops), where the MCP server (``python -m mobilya.api.mcp``) finds them.

Requests are taken by a timer on the main thread (FreeCAD's documents and the panel are only ever touched there), run
through the same command layer as the panel and the scripts with the permissions the user gave, and afterwards the
panel shows the project as it is now (the changed cabinet selected, unless the form holds changes not applied yet).
``panel_state`` tells the assistant which project is open and which cabinet is selected: "make it 7 shelves" means
that one.
"""
import hmac
import json
import logging
import os
import secrets
import socket
from pathlib import Path
from typing import Any

from mobilya.i18n import tr
from mobilya.ui.qt import QObject, QTimer

LOG = logging.getLogger("mobilya")
FILE_NAME = "agent_bridge.json"
PREFERENCE = "agent_bridge"            # {"enabled": bool, "model": bool, "export": bool}
MAX_REQUEST = 1024 * 1024
_bridge: "AgentBridge | None" = None


def settings(prefs: Any) -> dict[str, bool]:
    stored = prefs.get(PREFERENCE, {})
    return {key: bool(stored.get(key, default)) for key, default in (("enabled", False), ("model", True),
                                                                      ("export", False))}


class AgentBridge(QObject):
    def __init__(self, app: Any, allow_model: bool = True, allow_export: bool = False):
        super().__init__()
        from mobilya.api.stdio import Permissions
        self.app = app
        self.permissions = Permissions(allow_model, allow_export)
        self.token = secrets.token_hex(16)
        self.server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server.bind(("127.0.0.1", 0))
        self.server.listen(4)
        self.server.setblocking(False)
        self.port = self.server.getsockname()[1]
        self.clients: list[tuple[socket.socket, bytearray]] = []
        self.path = Path(app.settings.data_dir) / FILE_NAME
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({"port": self.port, "token": self.token, "pid": os.getpid()}),
                             encoding="utf-8")
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(50)

    def stop(self) -> None:
        self.timer.stop()
        for client, _ in self.clients:
            client.close()
        self.clients.clear()
        self.server.close()
        try:
            if json.loads(self.path.read_text(encoding="utf-8")).get("token") == self.token:
                self.path.unlink()
        except (OSError, ValueError):
            pass

    # ------------------------------------------------------------------ sockets
    def poll(self) -> None:
        while True:
            try:
                client, _ = self.server.accept()
            except (BlockingIOError, OSError):
                break
            client.setblocking(False)
            self.clients.append((client, bytearray()))
        for client, buffer in list(self.clients):
            try:
                data = client.recv(65536)
            except BlockingIOError:
                continue
            except OSError:
                data = b""
            if not data:
                self._drop(client)
                continue
            buffer += data
            if len(buffer) > MAX_REQUEST:
                self._drop(client)
                continue
            while b"\n" in buffer:
                line, _, rest = bytes(buffer).partition(b"\n")
                buffer[:] = rest
                if line.strip():
                    self._send(client, self.answer(line))

    def _drop(self, client: socket.socket) -> None:
        client.close()
        self.clients = [(c, b) for c, b in self.clients if c is not client]

    def _send(self, client: socket.socket, answer: dict[str, Any]) -> None:
        client.setblocking(True)
        try:
            client.sendall((json.dumps(answer, ensure_ascii=False, default=str) + "\n").encode("utf-8"))
        except OSError:
            self._drop(client)
            return
        client.setblocking(False)

    # ------------------------------------------------------------------ requests
    def answer(self, line: bytes) -> dict[str, Any]:
        try:
            request = json.loads(line.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            return {"ok": False, "code": "invalid_request", "error": tr("This is not a JSON file.")}
        if not isinstance(request, dict) or not hmac.compare_digest(str(request.get("token", "")), self.token):
            return {"ok": False, "code": "permission", "error": tr("The assistant's key is wrong.")}
        ident = {"id": request["id"]} if "id" in request else {}
        if request.get("command") == "panel_state":
            return {**ident, "ok": True, "result": self.state()}
        if self.app._busy:
            return {**ident, "ok": False, "code": "busy", "error": tr("Freeniture is busy; try again in a moment.")}
        return {**ident, **self.run(request)}

    def state(self) -> dict[str, Any]:
        app = self.app
        cabinets = [{"name": c["name"], "label": c.get("label", c["name"])}
                    for c in (app.project or {}).get("cabinets", [])]
        selected = next((c for c in cabinets if c["name"] == app.selected), None)
        return {"document": app.document, "project": (app.project or {}).get("label", ""), "cabinets": cabinets,
                "selected": selected, "form_has_unapplied_changes": bool(app.selected and app.form_is_dirty()),
                "permissions": self.permissions.to_json()}

    def run(self, request: dict[str, Any]) -> dict[str, Any]:
        from mobilya.api.registry import MODEL, get
        from mobilya.api.session import Session
        from mobilya.api.stdio import handle
        from mobilya import experimental
        app = self.app
        if experimental.command_hidden(request.get("command", "")):      # November 2026
            from mobilya.ui.commands import experimental_refusal
            return {"ok": False, "code": "permission", "error": experimental_refusal()}
        session = Session(app.cad, app.document, app.settings, app.catalog)
        dirty = bool(app.selected and app.form_is_dirty())
        answer = handle({k: v for k, v in request.items() if k not in ("token", "id")}, session, self.permissions)
        try:
            changed = answer.get("ok") and not answer.get("dry_run") and get(request["command"]).access == MODEL
        except Exception:
            changed = False
        if changed:
            self._show(session, answer.get("result") or {}, dirty)
        return answer

    def _show(self, session: Any, result: dict[str, Any], dirty: bool) -> None:
        """The panel as the project is now: another document followed, the changed cabinet selected and shown."""
        app = self.app
        try:
            if session.document and session.document != app.document:
                app.follow_document(session.document)
            else:
                app.refresh()
            name = result.get("name") if isinstance(result, dict) else None
            if dirty or not name or not app.project:
                return
            if name == app.selected:
                app._load_selected()
            else:
                app.select_cabinet(name)
        except Exception:
            LOG.exception("The panel could not follow the assistant's change")


def start(app: Any) -> "AgentBridge | None":
    """Start (or start again, with the permissions now set) the bridge when the user turned it on."""
    global _bridge
    stop()
    chosen = settings(app.prefs)
    if not chosen["enabled"] or app.cad is None:
        return None
    try:
        _bridge = AgentBridge(app, chosen["model"], chosen["export"])
        from mobilya.ui.qt import QApplication
        instance = QApplication.instance()
        if instance is not None and not getattr(instance, "_freeniture_bridge_stop", False):
            instance.aboutToQuit.connect(stop)          # the token file never outlives FreeCAD
            instance._freeniture_bridge_stop = True
    except OSError:
        LOG.exception("The assistant bridge could not start")
        return None
    return _bridge


def stop() -> None:
    global _bridge
    if _bridge is not None:
        _bridge.stop()
        _bridge = None


def current() -> "AgentBridge | None":
    return _bridge
