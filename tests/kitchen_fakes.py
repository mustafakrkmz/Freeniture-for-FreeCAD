"""An in-memory stand-in for the FreeCAD adapter, enough to click through the kitchen flows in plain pytest.

It keeps cabinets and the room exactly as ``inspect_project``/``inspect_room`` report them (built from the
domain), refuses what the domain refuses, and records every transaction name. The real FreeCAD behaviour is
tested in ``test_stage_k_integration.py``.
"""
from dataclasses import asdict
from typing import Any

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.room import Room
from mobilya.errors import FurnitureError
from mobilya.services.project import worktop_model
from mobilya.domain.layout import worktop_pieces


def _model(name: str, spec: Cabinet, label: str, placement: dict) -> dict:
    parts = [{"name": f"{name}_{p.name}", "label": p.display_name, "role": p.role, "size_mm": list(p.size),
              "position_mm": list(p.position), "valid": True, "solid_count": 1, "material": p.material,
              "thickness_axis": p.thickness_axis, "group": p.group} for p in spec.parts()]
    return {"name": name, "label": label, "parameters": asdict(spec),
            "placement": {k: float(placement.get(k, 0.0)) for k in ("x", "y", "z", "rotation")},
            "parts": parts, "part_count": len(parts), "fronts_visible": True, "holes": {"stale": False},
            "fittings": {"stale": False}, "number": 0}


class MemoryCad:
    def __init__(self) -> None:
        self.documents: dict[str, dict[str, Any]] = {}
        self.transactions: list[str] = []
        self._count = 0

    def inspect_environment(self) -> dict[str, Any]:
        return {"freecad_version": ["1", "0", "2"], "documents": list(self.documents)}

    def new_project(self, label: str = "") -> str:
        self._count += 1
        name = f"Mobilya_{self._count}"
        self.documents[name] = {"label": label or name, "cabinets": {}, "room": None, "names": 0}
        return name

    def _doc(self, document: str) -> dict[str, Any]:
        if document not in self.documents:
            raise FurnitureError("no document")
        return self.documents[document]

    def _name(self, doc: dict[str, Any]) -> str:
        doc["names"] += 1
        return "Cabinet" if doc["names"] == 1 else f"Cabinet{doc['names'] - 1:03d}"

    def create_cabinet(self, document: str, cabinet: Cabinet, label: str | None = None,
                       placement: dict | None = None) -> dict[str, str]:
        doc = self._doc(document)
        name = self._name(doc)
        doc["cabinets"][name] = _model(name, Cabinet(**asdict(cabinet)), label or "Dolap", placement or {})
        self.transactions.append("Create cabinet")
        return {"document": document, "name": name}

    def resize_cabinet(self, document: str, name: str, cabinet: Cabinet, label: str | None = None,
                       placement: dict | None = None) -> dict[str, str]:
        doc = self._doc(document)
        old = doc["cabinets"][name]
        doc["cabinets"][name] = _model(name, cabinet, label or old["label"], placement or old["placement"])
        self.transactions.append("Resize cabinet")
        return {"document": document, "name": name}

    def delete_cabinet(self, document: str, name: str) -> str:
        del self._doc(document)["cabinets"][name]
        self.transactions.append("Delete cabinet")
        return name

    def change_parts(self, document: str, name: str, changes: list, title: str = "Change part") -> dict[str, Any]:
        """Stage O1: part exceptions checked by the service like cad.cabinets.change_parts, one transaction."""
        from mobilya.services.overrides import change
        doc = self._doc(document)
        model = doc["cabinets"][name]
        try:
            spec = change(Cabinet(**model["parameters"]), changes, model["placement"]["z"])
        except ValueError as exc:
            raise FurnitureError(str(exc)) from exc
        doc["cabinets"][name] = _model(name, spec, model["label"], model["placement"])
        self.transactions.append(title)
        return {"document": document, "name": name, "changed": True}

    def rebuild_cabinet(self, document: str, name: str) -> dict[str, Any]:
        """Stage O2: built again by its settings; native edits (a test may put some in the model) go back."""
        doc = self._doc(document)
        model = doc["cabinets"][name]
        doc["cabinets"][name] = _model(name, Cabinet(**model["parameters"]), model["label"], model["placement"])
        self.transactions.append("Rebuild cabinet by its rules")
        return {"document": document, "name": name}

    def show_marks(self, document: str, on: bool = True) -> int:
        """Stage O2: the 3D outline of changed parts (view only, no transaction); remembered for the tests."""
        from mobilya.services.overrides import marked_roles
        self.marks = {name: (sorted(marked_roles(Cabinet(**m["parameters"]), m["placement"]["z"])) if on else [])
                      for name, m in self._doc(document)["cabinets"].items()}
        return sum(len(roles) for roles in self.marks.values())

    def inspect_project(self, document: str) -> dict[str, Any]:
        doc = self._doc(document)
        cabinets = list(doc["cabinets"].values())
        return {"document": document, "label": doc["label"], "file": "", "cabinets": cabinets, "errors": [],
                "worktops": [worktop_model(p) for p in worktop_pieces(cabinets)], "worktops_stale": False,
                "code": "", "assembly_notes": doc.get("assembly_notes", "")}

    def set_assembly_notes(self, document: str, text: str) -> str:
        from mobilya.services.assembly_notes import read
        from mobilya.services.assembly_notes import text as written
        self._doc(document)["assembly_notes"] = written(read(text))
        return self._doc(document)["assembly_notes"]

    def inspect_solids(self, document: str) -> list:
        return []

    # stage K
    def create_room(self, document: str, spec: dict) -> dict[str, str]:
        doc = self._doc(document)
        if doc["room"] is not None:
            raise FurnitureError("room exists")
        doc["room"] = Room.from_json(spec).to_json()
        self.transactions.append("Create room")
        return {"document": document, "name": "Room"}

    def update_room(self, document: str, spec: dict, moves: list = ()) -> dict[str, str]:
        doc = self._doc(document)
        if doc["room"] is None:
            raise FurnitureError("no room")
        doc["room"] = Room.from_json(spec).to_json()
        doc["stale"] = False
        for move in moves:
            old = doc["cabinets"][move["name"]]
            spec_ = Cabinet(**(move.get("spec") or old["parameters"]))
            doc["cabinets"][move["name"]] = _model(move["name"], spec_, old["label"], move.get("placement") or
                                                   old["placement"])
        self.transactions.append("Change room")
        return {"document": document, "name": "Room"}

    def delete_room(self, document: str) -> str:
        self._doc(document)["room"] = None
        self.transactions.append("Delete room")
        return document

    def inspect_room(self, document: str) -> dict | None:
        room = self._doc(document)["room"]
        if room is None:
            return None
        stale = self._doc(document).get("stale", False)
        return {"name": "Room", "label": "Oda", "spec": room, "stale": stale, "parts": []}

    def create_kitchen(self, document: str, room: dict | None, units: list[dict],
                       title: str = "Create kitchen") -> dict[str, Any]:
        doc = self._doc(document)
        if room is not None:
            doc["room"] = Room.from_json(room).to_json()
        names = []
        for unit in units:
            name = self._name(doc)
            doc["cabinets"][name] = _model(name, Cabinet(**unit["spec"]), unit.get("label") or "Dolap",
                                           unit.get("placement") or {})
            names.append(name)
        self.transactions.append(title)
        return {"document": document, "names": names}

    def change_units(self, document: str, units: list[dict], title: str = "Fit run to wall") -> list[str]:
        doc = self._doc(document)
        for unit in units:
            old = doc["cabinets"][unit["name"]]
            spec = Cabinet(**(unit.get("spec") or old["parameters"]))
            doc["cabinets"][unit["name"]] = _model(unit["name"], spec, unit.get("label") or old["label"],
                                                   unit.get("placement") or old["placement"])
        self.transactions.append(title)
        return [u["name"] for u in units]
