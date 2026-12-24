"""November 2026: driving Freeniture by spoken sentences - the assistant's commands, the bridge into the running
panel and the MCP server in front of it."""
import json
import re

import pytest

from mobilya.api import Session
from mobilya.domain.cabinet import Cabinet
from tests.api_fakes import ApiCad


@pytest.fixture
def session(tmp_path):
    from mobilya.settings import Settings
    cad = ApiCad()
    s = Session(cad, cad.new_project("Kitaplık"), Settings(output_dir=tmp_path, data_dir=tmp_path / "data"))
    return s


def _cabinet(session, name):
    return Cabinet(**session.cabinet(name)["parameters"])


def test_a_bookcase_said_in_five_sentences(session):
    # "5 raflı, 600 genişliğinde, 1800 yüksekliğinde, 400 derinliğinde bir kitaplık oluştur."
    made = session.execute("cabinet_create", {"spec": {"width": 600, "height": 1800, "depth": 400,
                                                       "shelf_count": 5, "door_count": 0}})
    name = made["name"]
    # "Raf sayısını 7'ye çıkar."  "Ortadan bir dikme ekle."
    session.execute("cabinet_update", {"name": name, "spec": {"shelf_count": 7}})
    session.execute("cabinet_update", {"name": name, "spec": {"partition_count": 1}})
    # "Sol tarafa 3 menteşeli bir kapak at."
    preview = session.execute("door_place", {"name": name, "bays": [1], "hinges": 3, "hinge_side": "left"},
                              dry_run=True)
    assert preview["doors"] and _cabinet(session, name).gap_doors == ()              # a preview changes nothing
    done = session.execute("door_place", {"name": name, "bays": [1], "hinges": 3, "hinge_side": "left"})
    cabinet = _cabinet(session, name)
    assert cabinet.partition_count == 1 and cabinet.shelf_count == 7 and len(cabinet.gap_doors) == 1
    door = done["doors"][0]
    leaf = next(d for d in cabinet.door_leaves() if d.role == door)
    assert leaf.bay == 0 and leaf.size[2] > 1500 and leaf.hinge_side == "left"        # the whole left bay
    assert cabinet.hinges_for(door) == 3
    # "Bağlantıyı konfirmat yap, arkalığı kanala al, ayarlı ayak koy."
    session.execute("cabinet_update", {"name": name, "spec": {"connector": "confirmat", "back_type": "groove",
                                                              "base_type": "legs", "plinth_height": 100}})
    cabinet = _cabinet(session, name)
    assert (cabinet.connector, cabinet.back_type, cabinet.base_type) == ("confirmat", "groove", "legs")
    assert len(cabinet.gap_doors) == 1                                                  # the door stays


def test_a_door_where_there_is_none_to_put_is_refused_with_the_reason(session):
    from mobilya.api import ApiError
    name = session.execute("cabinet_create", {"spec": {"door_count": 2, "shelf_count": 2}})["name"]
    with pytest.raises(ApiError, match="door_count"):
        session.execute("door_place", {"name": name, "bays": [1]})
    with pytest.raises(ApiError, match="3"):
        session.execute("door_place", {"name": name, "bays": [3], "replace_front_doors": True})
    done = session.execute("door_place", {"name": name, "replace_front_doors": True, "pair": True})
    assert len(done["doors"]) == 2 and _cabinet(session, name).door_count == 0       # both leaves of the pair


def test_the_options_name_every_choice_an_assistant_maps_words_to(session):
    options = session.execute("cabinet_options")
    values = {key: {c["value"] for c in entry["choices"]} for key, entry in options["choices"].items()}
    assert {"minifix", "confirmat", "dowel"} <= values["connector"]
    assert {"plinth", "legs", "plinth_legs"} == values["base_type"]
    assert {"cone", "glide", "hairpin"} <= values["leg_model"]
    assert {"surface", "groove", "rabbet", "none"} == values["back_type"]
    assert any("plinth_height" in note for note in options["notes"])
    json.dumps(options)


# ------------------------------------------------------------------------------------- the bridge and the MCP server
@pytest.fixture
def window(tmp_path):
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")
    from tests.test_stage_bp1_gui import qt_app  # noqa: F401
    from mobilya.settings import Settings
    from mobilya.ui.app import MobilyaApp
    from mobilya.ui.qt import QApplication
    QApplication.instance() or QApplication([])
    w = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=ApiCad())
    w.new_project()
    yield w
    from mobilya.ui import agent_bridge
    agent_bridge.stop()
    w.panel.close()


def _call(name, arguments, data_dir):
    """A tool call from another thread (like the MCP server's process) while the panel's event loop runs."""
    import threading
    from mobilya.api import mcp
    from mobilya.ui.qt import QApplication
    found = {}
    thread = threading.Thread(target=lambda: found.update(answer=mcp.call(mcp.Bridge(data_dir, 20), name,
                                                                         arguments)))
    thread.start()
    while thread.is_alive():
        QApplication.processEvents()
        thread.join(0.01)
    return found["answer"]


def test_an_assistant_drives_the_open_panel_through_the_bridge(window):
    from mobilya.api import mcp
    from mobilya.ui import agent_bridge
    data = window.settings.data_dir
    assert agent_bridge.current() is None and _call("panel_state", {}, data)[1]          # off until turned on
    assert window.set_agent_bridge(True, True, False)
    state, error = _call("panel_state", {}, data)
    assert not error and state["document"] == window.document and state["permissions"]["model"]
    made, error = _call("cabinet_create", {"spec": {"width": 600, "height": 1800, "depth": 400, "shelf_count": 5,
                                                    "door_count": 0}}, data)
    assert not error and window.selected == made["name"]                            # the panel shows it, selected
    _call("cabinet_update", {"name": made["name"], "spec": {"shelf_count": 7, "partition_count": 1}}, data)
    assert window.inputs["shelf_count"].value() == 7 and not window.form_is_dirty()
    doors, error = _call("door_place", {"name": made["name"], "bays": [1], "hinges": 3}, data)
    assert not error and doors["doors"]
    assert _call("freeniture_command", {"command": "export_cutlist_csv", "args": {"path": "x.csv"}}, data)[0][
        "code"] == "permission"                                                     # exports were not allowed
    bad = agent_bridge.current().answer(json.dumps({"token": "wrong", "command": "panel_state"}).encode())
    assert bad["code"] == "wrong_key"
    answer = mcp.respond({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, mcp.Bridge(data))
    names = {tool["name"] for tool in answer["result"]["tools"]}
    assert {"panel_state", "door_place", "cabinet_options", "freeniture_command"} <= names
    assert len(json.dumps(answer)) < 120_000                                       # fits an assistant's context
    for tool in answer["result"]["tools"]:            # a client would fill the values left out from the defaults
        for key, value in tool["inputSchema"].get("properties", {}).items():
            assert '"default"' not in json.dumps({k: v for k, v in value.items() if k != "default"}), tool["name"]
            assert "default" not in value or key in mcp.SHORT.get(tool["name"], {}), (tool["name"], key)
    window.set_agent_bridge(False, True, False)
    assert not (data / agent_bridge.FILE_NAME).exists() and _call("panel_state", {}, data)[0]["code"] == "not_running"


# ------------------------------------------------------------------------------------- what an assistant pays for
def test_the_tools_stay_small_and_lose_no_choice():
    """Every step of an assistant resends every tool: they stay small, yet every cabinet setting keeps its name, type
    and choices, and a part given once is pointed to by a tool that exists."""
    from mobilya.api import mcp
    tools = {tool["name"]: tool for tool in mcp.tools()}
    assert len(json.dumps(list(tools.values()))) // 4 < 13_000                     # about 11 000 tokens now
    assert {"kitchen_create", "room_create", "appliance_add", "checks_run"} <= set(tools)
    full = mcp._catalogue()["cabinet_create"]["input_schema"]["properties"]["spec"]["properties"]
    short = tools["cabinet_create"]["inputSchema"]["properties"]["spec"]["properties"]
    assert set(short) == set(full)
    assert all(short[k].get("enum") == full[k].get("enum") for k in full)
    for tool in tools.values():
        for target in re.findall(r"The same as ([\w.]+)\.", json.dumps(tool)):
            schema = tools[target.split(".")[0]]["inputSchema"]
            for key in target.split(".")[1:]:
                schema = schema["properties"][key]
            assert "The same as" not in schema.get("description", "")


def test_the_long_answers_are_short_unless_asked(session):
    from mobilya.api import mcp
    sent = []

    class Spy(mcp.Bridge):
        def send(self, request):
            sent.append(request)
            return {"ok": True, "result": {}}
    mcp.call(Spy(session.settings.data_dir), "templates_list", {})
    mcp.call(Spy(session.settings.data_dir), "project_describe", {"parts": True})
    assert sent[0]["args"] == {"details": False} and sent[1]["args"] == {"brief": True, "parts": True}
    for _ in range(3):
        session.execute("cabinet_create", {"preset": "kitchen_base"})
    full, brief = session.execute("project_describe"), session.execute("project_describe", {"brief": True,
                                                                                            "parts": False})
    assert len(json.dumps(brief)) * 5 < len(json.dumps(full)) and brief["cabinets"][0]["parameters"]
    templates = session.execute("templates_list", {"details": False})
    assert templates["cabinet"][0].keys() <= set(mcp_brief_keys()) and "parameters" not in templates["cabinet"][0]


def mcp_brief_keys():
    from mobilya.api.commands.catalogue import BRIEF
    return BRIEF


def _bridge_file(folder, port, token, pid):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "agent_bridge.json").write_text(json.dumps({"port": port, "token": token, "pid": pid}),
                                              encoding="utf-8")


def test_the_assistant_finds_the_panel_when_freecad_keeps_its_data_per_version(tmp_path, monkeypatch):
    # December 2026: FreeCAD 1.1.4 writes its user data to FreeCAD/v1-1; the assistant was set up with FreeCAD/Freeniture
    # and kept reading a file an earlier FreeCAD had left there.
    import os
    import socket
    import threading
    from mobilya.api import mcp
    server = socket.create_server(("127.0.0.1", 0))
    closed = socket.create_server(("127.0.0.1", 0))
    closed_port = closed.getsockname()[1]
    closed.close()
    seen = {}

    def panel():
        client, _ = server.accept()
        with client:
            data = b""
            while not data.endswith(b"\n"):
                data += client.recv(65536)
            seen.update(json.loads(data))
            client.sendall(b'{"ok": true, "result": {"panel": "v1-1"}}\n')

    thread = threading.Thread(target=panel)
    thread.start()
    monkeypatch.setattr(mcp, "_alive", lambda pid: {1: False, 2: None}.get(pid, pid == os.getpid()))
    configured = tmp_path / "Roaming" / "FreeCAD" / "Freeniture"
    _bridge_file(configured, closed_port, "old", 1)                                  # its FreeCAD has ended
    _bridge_file(tmp_path / "Roaming" / "FreeCAD" / "v1-1" / "Freeniture", server.getsockname()[1], "new", os.getpid())
    _bridge_file(tmp_path / "Roaming" / "FreeCAD1-1" / "Freeniture", closed_port, "unknown", 2)
    try:
        bridge = mcp.Bridge(configured, 5)
        assert [token for _, token in bridge.targets()] == ["new", "unknown"]         # the stale one is not tried
        assert mcp.call(bridge, "panel_state", {}) == ({"panel": "v1-1"}, False)
        assert seen["token"] == "new"
    finally:
        thread.join(5)
        server.close()


def test_only_freecad_data_folders_are_searched(tmp_path):
    from mobilya.api import mcp
    _bridge_file(tmp_path / "FreeCAD" / "v1-1" / "data", 1, "x", 1)
    assert mcp.bridge_files(tmp_path / "FreeCAD" / "data") == [tmp_path / "FreeCAD" / "data" / "agent_bridge.json"]
    assert mcp.bridge_files(tmp_path / "elsewhere" / "Freeniture") == [
        tmp_path / "elsewhere" / "Freeniture" / "agent_bridge.json"]


def test_the_process_that_wrote_a_bridge_file_is_checked():
    import os
    from mobilya.api import mcp
    assert mcp._alive(os.getpid()) is True
    assert mcp._alive(None) is None and mcp._alive(True) is None


# ------------------------------------------------------------------------------------- December 2026: the release check
def _raw(port, data):
    """What the bridge sends back to these bytes until it closes the connection (None: still open after 2 s)."""
    import socket
    import threading
    from mobilya.ui.qt import QApplication
    found = {"answer": None}

    def talk():
        with socket.create_connection(("127.0.0.1", port), timeout=2) as client:
            client.sendall(data)
            got = b""
            try:
                while chunk := client.recv(65536):
                    got += chunk
                found["answer"] = got
            except ConnectionResetError:
                found["answer"] = got
            except TimeoutError:
                pass
    thread = threading.Thread(target=talk)
    thread.start()
    while thread.is_alive():
        QApplication.processEvents()
        thread.join(0.01)
    return found["answer"]


def test_the_bridge_closes_on_anything_but_its_own_requests(window):
    from mobilya.ui import agent_bridge
    assert window.set_agent_bridge(True, True, False)
    bridge = agent_bridge.current()
    page = b"POST / HTTP/1.1\r\nHost: 127.0.0.1\r\nOrigin: http://example.com\r\n\r\n{\"command\": \"panel_state\"}\n"
    assert _raw(bridge.port, page).count(b"\n") == 1                                  # one refusal, then closed
    wrong = json.dumps({"token": "yanlış anahtar", "command": "panel_state"}, ensure_ascii=False).encode() + b"\n"
    assert json.loads(_raw(bridge.port, wrong))["code"] == "wrong_key"
    assert not bridge.clients
    right = json.dumps({"token": bridge.token, "command": "no_such_command"}).encode() + b"\n"
    assert _raw(bridge.port, right) is None                                           # a mistake keeps it open


def test_the_key_file_is_the_users_alone(tmp_path):
    import os
    from mobilya.ui.agent_bridge import _write_private
    target = tmp_path / "agent_bridge.json"
    target.write_text("old", encoding="utf-8")
    _write_private(target, "new")
    assert target.read_text(encoding="utf-8") == "new"
    if os.name != "nt":
        assert target.stat().st_mode & 0o077 == 0


def test_a_command_the_user_refused_is_not_tried_in_another_freecad(tmp_path, monkeypatch):
    from mobilya.api import mcp
    asked = []
    answers = {"new": {"ok": False, "code": "permission", "error": "no"}, "old": {"ok": True, "result": {}},
               "left": {"ok": False, "code": "wrong_key", "error": "key"}}

    class Connection:
        def __init__(self, address, timeout):
            self.port = address[1]

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def sendall(self, data):
            self.token = json.loads(data)["token"]
            asked.append(self.token)

        def recv(self, _size):
            return json.dumps(answers[self.token]).encode() + b"\n"
    monkeypatch.setattr(mcp.socket, "create_connection", lambda address, timeout: Connection(address, timeout))
    bridge = mcp.Bridge(tmp_path)
    monkeypatch.setattr(bridge, "targets", lambda: [(1, "new"), (2, "old")])
    answer, error = mcp.call(bridge, "cabinet_create", {})
    assert error and answer["code"] == "permission" and asked == ["new"]
    monkeypatch.setattr(bridge, "targets", lambda: [(1, "left"), (2, "old")])         # an old key: the next one is asked
    assert mcp.call(bridge, "cabinet_create", {}) == ({}, False)


def test_turning_the_connection_on_is_asked_first_and_said_at_every_start(window):
    from mobilya.ui import agent_bridge
    from mobilya.ui.app import MobilyaApp
    center, asked = window.open_settings("assistant", run=False), []

    def answer(yes):
        return lambda text: asked.append(text) or yes
    center.bridge_on.blockSignals(True)
    center.bridge_on.setChecked(True)
    center.bridge_on.blockSignals(False)
    center.set_bridge(answer(False))                                    # refused: off, and the box says so
    assert agent_bridge.warning() in asked[0]
    assert agent_bridge.current() is None and not center.bridge_on.isChecked()
    center.bridge_on.blockSignals(True)
    center.bridge_on.setChecked(True)
    center.bridge_on.blockSignals(False)
    center.set_bridge(answer(True))
    assert agent_bridge.current() is not None and len(asked) == 2
    center.set_bridge(answer(False))                                    # nothing more allowed: not asked again
    assert agent_bridge.current() is not None and len(asked) == 2
    again = MobilyaApp(window.settings, cad=ApiCad())                    # the next start: said in the panel
    assert agent_bridge.warning() in again.message_label.text()
    again.panel.close()
