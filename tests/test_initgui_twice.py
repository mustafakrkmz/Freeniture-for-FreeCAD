"""November 2026: FreeCAD may read the add-on folder twice (its 1.0 Mod folder and 1.1's own both pointing at it);
the second reading must not raise "'MobilyaWorkbench' already exists"."""
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_initgui_read_twice_adds_each_workbench_once(monkeypatch):
    added = {}

    class Workbench:
        pass

    def add(workbench):
        name = type(workbench).__name__
        if name in added:
            raise RuntimeError(f"'{name}' already exists.")
        added[name] = workbench

    fake = types.ModuleType("FreeCADGui")
    fake.Workbench = Workbench
    fake.addWorkbench = add
    fake.listWorkbenches = lambda: dict(added)
    monkeypatch.setitem(sys.modules, "FreeCADGui", fake)
    source = (ROOT / "InitGui.py").read_text(encoding="utf-8")
    for _ in range(2):
        exec(compile(source, "InitGui.py", "exec"), {"__name__": "InitGui"})
    assert set(added) == {"MobilyaWorkbench", "FormnitureWorkbench"}
