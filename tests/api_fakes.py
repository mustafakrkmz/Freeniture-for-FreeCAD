"""An in-memory CAD adapter for the command layer's plain tests (built on the kitchen tests' MemoryCad).

It records every transaction name, so a test sees how many Undo steps a command would add; the real FreeCAD
behaviour (one Undo step, save/reopen, the same model as the panel) is proved in test_api_integration.py.
"""
from dataclasses import asdict
from pathlib import Path
from typing import Any

from mobilya.domain.solid.model import SolidFurniture
from mobilya.errors import FurnitureError
from tests.kitchen_fakes import MemoryCad


class ApiCad(MemoryCad):
    def __init__(self) -> None:
        super().__init__()
        self.solid_count = 0
        self.saved: list[str] = []
        self.scratch: list[str] = []

    def new_project(self, label: str = "") -> str:
        name = super().new_project(label)
        self.documents[name].update(solids={}, code="", file="")
        return name

    def inspect_project(self, document: str) -> dict[str, Any]:
        project = super().inspect_project(document)
        doc = self._doc(document)
        project.update(code=doc.get("code", ""), file=doc.get("file", ""), next_numbers={},
                       production_rules=doc.get("production_rules", ""), defaults=doc.get("defaults", ""),
                       sheets=doc.get("sheets", ""), assembly_notes=doc.get("assembly_notes", ""))
        if doc.get("face_boxes"):                    # stage BP5
            project["face_boxes"] = [dict(box) for box in doc["face_boxes"].values()]
        if doc.get("canvases"):                      # the furniture canvas
            project["canvases"] = self._canvas_models(document)
        if "bound" in doc:                           # stage BP1
            project["bound"] = self.inspect_bound(document)
            project["next_numbers"] = {"B": doc.get("next_bound", 1)}
            from mobilya.services.bound_joints import attach, has_joints, plan_project
            if has_joints(project):                  # stage BP3: planned like cad.cabinets.inspect_project
                attach(project, plan_project({**self._base(document), "bound": project["bound"]}))
            if project.get("canvases"):              # phase 3: the canvas's fronts, as cad.cabinets
                from mobilya.services.canvas import attach_fronts
                attach_fronts(project)
        return project

    # --- stage BP1: bound parts, solved by the same pure-Python solver as the CAD layer
    def _base(self, document: str) -> dict[str, Any]:
        project = MemoryCad.inspect_project(self, document)
        project["solids"] = self.inspect_solids(document)
        project["room"] = self.inspect_room(document)
        if self._doc(document).get("face_boxes"):    # stage BP5
            project["face_boxes"] = [dict(box) for box in self._doc(document)["face_boxes"].values()]
        if self._doc(document).get("canvases"):      # the furniture canvas
            project["canvases"] = self._canvas_models(document)
        return project

    # --- the furniture canvas: the same plan (services.canvas) as cad.canvas, its parts as bound parts
    def _canvas_models(self, document: str) -> list[dict[str, Any]]:
        from mobilya.domain.canvas.design import Design
        from mobilya.services import canvas as service
        models = {}
        for name, item in self._doc(document).get("canvases", {}).items():
            design = Design.from_json(item["design"])
            placement = item["placement"]
            attach = item.get("attach")
            if attach and attach["to"] in models:        # phase 4: placed by the canvas it is attached to (one way)
                placement = service.attached_placement(models[attach["to"]], attach["side"], design.width)
            models[name] = {**service.model(name, item["label"], placement, f"{name}Parameters", design),
                            "number": item["number"], **({"attached_to": f"{attach['to']}:{attach['side']}"}
                                                         if attach else {})}
        return list(models.values())

    def _bound_name(self, doc: dict) -> tuple[str, int]:
        number = doc.get("next_bound", 1)
        doc["next_bound"] = number + 1
        doc["bound_names"] = doc.get("bound_names", 0) + 1
        return ("BoundPart" if doc["bound_names"] == 1 else f"BoundPart{doc['bound_names'] - 1:03d}"), number

    def _canvas_parts(self, document: str, name: str, like: str = "") -> None:
        from dataclasses import replace
        from mobilya.domain.bound.solver import Memory
        from mobilya.domain.canvas.design import Design
        from mobilya.services import canvas as service
        doc = self._doc(document)
        item = doc["canvases"][name]
        store = doc.setdefault("bound", {})
        names = {entry["canvas_key"]: n for n, entry in store.items() if entry.get("canvas") == name}
        design = Design.from_json(item["design"])
        for old, new in service.rekeyed(design, name, item["label"], set(names)).items():
            store[names[old]]["canvas_key"] = new
            names[new] = names.pop(old)
        existing = {key: store[n]["spec"] for key, n in names.items()}
        sources = {e["canvas_key"]: e["spec"] for e in store.values() if like and e.get("canvas") == like}
        for action, key, part in service.plan(design, name, item["label"], existing, sources):
            if action == "create":
                bound_name, number = self._bound_name(doc)
                store[bound_name] = {"spec": replace(part, role=f"bound_{number}"), "label": part.label,
                                     "number": number, "memory": Memory(), "canvas": name, "canvas_key": key}
            elif action == "change":
                store[names[key]]["spec"] = part
            else:
                del store[names[key]]

    def _canvas_check(self, document: str, name: str, label: str, placement: dict, design) -> None:
        from mobilya.services import canvas as service
        try:
            service.check(self.inspect_project(document), name, label, placement, f"{name}Parameters", design)
        except ValueError as exc:
            raise FurnitureError(str(exc)) from exc

    def create_canvas(self, document: str, design: Any, label: str | None = None,
                      placement: dict | None = None, attach: dict | None = None, like: str = "") -> dict:
        from mobilya.domain.canvas.design import Design
        doc = self._doc(document)
        design = design if isinstance(design, Design) else Design.from_json(design)
        canvases = doc.setdefault("canvases", {})
        number = len(canvases) + 1
        name = "Canvas" if number == 1 else f"Canvas{number - 1:03d}"
        label = label or f"Tuval {number}"
        placement = placement or {"x": 0, "y": 0, "z": 0, "rotation": 0}
        self._canvas_check(document, name, label, placement, design)
        canvases[name] = {"design": design.text(), "label": label, "placement": dict(placement), "number": number}
        if attach:
            canvases[name]["attach"] = dict(attach)
        self._canvas_parts(document, name, like)
        self.transactions.append("Create canvas")
        return {"document": document, "name": name}

    def board_boxes(self, document: str, names: list[str]) -> list[dict]:
        """The boards of named fake solids (``documents[doc]["solids_boxes"]``: name -> [box dicts])."""
        known = self._doc(document).get("solids_boxes", {})
        return [box for name in names for box in known.get(name, [])]

    def set_visible(self, document: str, names: list[str], visible: bool, replaced_by: str = "") -> None:
        hidden = self._doc(document).setdefault("hidden", set())
        for name in names:
            (hidden.discard if visible else hidden.add)(name)

    def change_canvas(self, document: str, name: str, design: Any, shift: float | None = None) -> dict:
        from mobilya.domain.canvas.design import Design
        item = self._doc(document)["canvases"][name]
        design = design if isinstance(design, Design) else Design.from_json(design)
        old = Design.from_json(item["design"])
        if design == old:
            return {"document": document, "name": name, "changed": False}
        from mobilya.services.canvas import placed
        placement = placed(item["placement"], old, design, shift)
        self._canvas_check(document, name, item["label"], placement, design)
        item["design"] = design.text()
        item["placement"] = {**item["placement"], **placement}
        self._canvas_parts(document, name)
        self.transactions.append("Change canvas")
        return {"document": document, "name": name, "changed": True}

    def delete_canvas(self, document: str, name: str) -> str:
        doc = self._doc(document)
        placed = {m["name"]: m["placement"] for m in self._canvas_models(document)}
        del doc["canvases"][name]
        for other_name, other in doc["canvases"].items():   # attached ones keep their last place
            if (other.get("attach") or {}).get("to") == name:
                other.pop("attach")
                other["placement"] = dict(placed[other_name])
        store = doc.get("bound", {})
        for bound_name in [n for n, entry in store.items() if entry.get("canvas") == name]:
            del store[bound_name]
        self.transactions.append("Delete canvas")
        return name

    def _bound_check(self, document: str, part, name: str | None = None, previous=None) -> None:
        from mobilya.domain.bound.scene import scene_of
        from mobilya.domain.bound.solver import cycle_message, solve, would_cycle
        store = self._doc(document).setdefault("bound", {})
        specs = {n: item["spec"] for n, item in store.items() if n != name}
        specs[name or "__new__"] = part
        if (name or "__new__") in would_cycle(specs):
            raise FurnitureError(cycle_message(would_cycle(specs)))
        project = {**self._base(document), "bound": [m for m in self.inspect_bound(document) if m["name"] != name]}
        new = True if previous is None else {f.text() for _, f in part.references()} - {
            f.text() for _, f in previous.references()}
        memory = store[name]["memory"] if name else None
        solution = solve(scene_of(project), part, name or "", memory, "", new)
        if not solution.ok:
            raise FurnitureError(solution.problems[0])
        from mobilya.services.bound_joints import check_part    # stage BP3: joints that would meet a hole
        try:
            check_part({**self._base(document), "bound": self.inspect_bound(document)}, part, name)
        except ValueError as exc:
            raise FurnitureError(str(exc)) from exc

    def create_bound(self, document: str, spec: dict, label: str | None = None, keep_role: bool = False) -> dict:
        from dataclasses import replace
        from mobilya.domain.bound.solver import Memory
        from mobilya.domain.bound.spec import BoundPart
        doc = self._doc(document)
        part = BoundPart.from_json(spec)
        self._bound_check(document, part)
        number = doc.get("next_bound", 1)
        doc["next_bound"] = number + 1
        doc["bound_names"] = doc.get("bound_names", 0) + 1
        name = "BoundPart" if doc["bound_names"] == 1 else f"BoundPart{doc['bound_names'] - 1:03d}"
        if not keep_role:
            part = replace(part, role=f"bound_{number}")
        label = label or part.label or f"Bağlı parça {part.number}"
        doc.setdefault("bound", {})[name] = {"spec": replace(part, label=label), "label": label, "number": number,
                                             "memory": Memory()}
        self.transactions.append("Create bound part")
        self.inspect_bound(document)
        return {"document": document, "name": name, "role": part.role}

    def update_bound(self, document: str, name: str, spec: dict, label: str | None = None) -> dict:
        from dataclasses import replace
        from mobilya.domain.bound.spec import BoundPart
        store = self._doc(document)["bound"]
        old = store[name]
        label = label or old["label"]
        part = replace(BoundPart.from_json(spec), role=old["spec"].role, label=label)
        self._bound_check(document, part, name, old["spec"])
        if part == old["spec"]:
            return {"document": document, "name": name, "changed": False}
        store[name] = {**old, "spec": part, "label": label}
        self.transactions.append("Change bound part")
        self.inspect_bound(document)
        return {"document": document, "name": name, "changed": True}

    def delete_bound(self, document: str, name: str) -> str:
        del self._doc(document)["bound"][name]
        self.transactions.append("Delete bound part")
        self.inspect_bound(document)
        return name

    def rebuild_bound(self, document: str) -> int:
        self.transactions.append("Update bound parts")
        return len(self.inspect_bound(document))

    def inspect_bound(self, document: str) -> list[dict[str, Any]]:
        """The bound parts as cad.bound.inspect reports them; the faces' last places are kept like a sync."""
        from mobilya.domain.bound.scene import scene_of
        from mobilya.domain.bound.solver import Input, solve_all
        store = self._doc(document).get("bound", {})
        if not store:
            return []
        solutions, _ = solve_all(scene_of(self._base(document)),
                                 [Input(name, item["spec"], item["memory"]) for name, item in store.items()])
        result = []
        for name, item in store.items():
            solution = solutions[name]
            if solution.ok:
                item["memory"] = solution.memory
                item["copies"] = [{"name": f"{name}_{c.index:02d}", "role": c.role,
                                   "label": item["label"] if len(solution.copies) == 1 else f"{item['label']} ({c.index})",
                                   "size_mm": list(c.size), "position_mm": list(c.position), "valid": True,
                                   "solid_count": 1, "material": item["spec"].panel.material,
                                   "thickness_axis": "XYZ"[solution.axes["t"]],
                                   # stage BP4: a shaped board's solid, as cad.bound keeps it on the board
                                   **({"outline": c.outline.shape(c.position).to_json()} if c.shaped else {})}
                                  for c in solution.copies]
                item["frame"] = solution.host.frame.to_json()
                item["axes"] = dict(solution.axes)
                item["faces"] = {k: list(v) for k, v in solution.faces.items()}
            result.append({"document": document, "name": name, "label": item["label"], "number": item["number"],
                           "role": item["spec"].role, "spec": item["spec"].to_json(), "state": solution.state,
                           "problems": list(solution.problems),
                           "orphans": [f"{slot}: {reason}" for slot, reason in solution.orphans],
                           "warnings": list(solution.warnings), "labels": dict(solution.labels),
                           "overlaps": [list(o) for o in solution.overlaps],
                           "host": solution.memory.host,
                           "memory": item["memory"].to_json(),
                           "frame": item.get("frame", {}), "axes": item.get("axes", {}), "faces": item.get("faces", {}),
                           "copies": item.get("copies", []), "copy_count": len(item.get("copies", [])),
                           "stale": False,
                           **({"canvas": item["canvas"], "canvas_key": item["canvas_key"]} if item.get("canvas")
                              else {})})
        return result

    # --- the exploded view
    def set_explode(self, document: str, name: str, settings: Any) -> dict:
        """Like cad.exploded.set_settings: the text on the cabinet, one transaction; the parts stay."""
        from mobilya.services.exploded import ExplodeSettings
        model = self._doc(document)["cabinets"][name]
        model["explode"] = ExplodeSettings.from_json(settings).text()
        self.transactions.append("Exploded view settings")
        return {"document": document, "name": name}

    # --- solid-wood pieces
    def create_solid(self, document: str, spec: dict, label: str | None = None, placement: dict | None = None):
        doc = self._doc(document)
        self.solid_count += 1
        name = "SolidPiece" if self.solid_count == 1 else f"SolidPiece{self.solid_count - 1:03d}"
        doc["solids"][name] = self._piece(name, SolidFurniture(**spec), label or "Masa", placement or {})
        self.transactions.append("Create solid-wood piece")
        return {"document": document, "name": name}

    def update_solid(self, document: str, name: str, spec: dict, label: str | None = None,
                     placement: dict | None = None):
        doc = self._doc(document)
        old = doc["solids"][name]
        doc["solids"][name] = self._piece(name, SolidFurniture(**spec), label or old["label"],
                                          placement or old["placement"])
        self.transactions.append("Change solid-wood piece")
        return {"document": document, "name": name}

    def change_solid_parts(self, document: str, name: str, changes: list, title: str = "Change part"):
        """Stage D+: checked by the service like cad.solid.pieces.change_parts, one transaction."""
        from mobilya.services.solid_overrides import change
        doc = self._doc(document)
        old = doc["solids"][name]
        try:
            spec = change(SolidFurniture(**old["parameters"]), changes)
        except ValueError as exc:
            raise FurnitureError(str(exc)) from exc
        if spec == SolidFurniture(**old["parameters"]):
            return {"document": document, "name": name, "changed": False}
        doc["solids"][name] = self._piece(name, spec, old["label"], old["placement"])
        self.transactions.append(title)
        return {"document": document, "name": name, "changed": True}

    def delete_solid(self, document: str, name: str) -> str:
        del self._doc(document)["solids"][name]
        self.transactions.append("Delete solid-wood piece")
        return name

    def inspect_solids(self, document: str) -> list:
        return list(self._doc(document).get("solids", {}).values())

    @staticmethod
    def _piece(name: str, spec: SolidFurniture, label: str, placement: dict) -> dict:
        parts = [{"role": p.role, "label": p.name, "group": p.group} for p in spec.assembly().parts]
        return {"name": name, "label": label, "parameters": asdict(spec), "parts": parts, "part_count": len(parts),
                "placement": {k: float(placement.get(k, 0.0)) for k in ("x", "y", "z", "rotation")}, "stale": False}

    # --- project
    def set_project_code(self, document: str, code: str) -> str:
        from mobilya.domain.production import clean_project_code
        self._doc(document)["code"] = clean_project_code(code)
        return self._doc(document)["code"]

    def open_shape_sketch(self, document: str, name: str, role: str, edit: bool = True) -> dict:
        """Like cad.cabinets.open_shape_sketch: a sketch of the board's outline (here: its shape text as drawn)."""
        self._doc(document)["cabinets"][name]
        sketches = self._doc(document).setdefault("sketches", {})
        sketches.setdefault((name, role), "")
        return {"document": document, "name": name, "role": role, "sketch": f"{role} – shape"}

    def take_shape_sketch(self, document: str, name: str, role: str) -> dict:
        """Like cad.cabinets.take_shape_sketch: what was drawn becomes the board's shape, the sketch goes."""
        from mobilya.errors import FurnitureError
        sketches = self._doc(document).get("sketches", {})
        text = sketches.get((name, role))
        if not text:
            raise FurnitureError("There is no drawing of this board's shape; draw it in the Sketcher first.")
        result = self.change_parts(document, name, [(role, "shape", text)], "Part shape")
        del sketches[(name, role)]
        return {**result, "role": role, "shape": text}

    def set_assembly_notes(self, document: str, text: str) -> str:
        """Like cad.project.set_assembly_notes: the document's metadata, no transaction."""
        from mobilya.services.assembly_notes import read
        from mobilya.services.assembly_notes import text as written
        self._doc(document)["assembly_notes"] = written(read(text))
        return self._doc(document)["assembly_notes"]

    def set_drawing_sheets(self, document: str, text: str) -> str:
        """Like cad.project.set_drawing_sheets: the document's metadata, no transaction."""
        from mobilya.services.sheets import Sheets
        self._doc(document)["sheets"] = Sheets.from_json(text).text() if text else ""
        return self._doc(document)["sheets"]

    def set_production_rules(self, document: str, text: str) -> str:
        """Like cad.project.set_production_rules: the document's metadata, no transaction."""
        self._doc(document)["production_rules"] = text
        return text

    def set_project_defaults(self, document: str, text: str) -> str:
        """Like cad.project.set_project_defaults: the document's metadata, no transaction."""
        self._doc(document)["defaults"] = text
        return text

    def document_info(self, document: str) -> dict:
        doc = self._doc(document)
        return {"document": document, "label": doc["label"], "file": doc.get("file", "")}

    def save_document(self, document: str, path: Path) -> str:
        if path.exists():
            raise FurnitureError("exists")
        path.write_text("fcstd", encoding="utf-8")
        self._doc(document)["file"] = str(path)
        return str(path)

    def save_in_place(self, document: str) -> str:
        return self._doc(document)["file"]

    def export_step(self, document: str, path: Path) -> str:
        if path.exists():
            raise FurnitureError("exists")
        path.write_text("ISO-10303-21;", encoding="utf-8")
        return str(path)

    def render_parts(self, document: str) -> dict:
        """Every cabinet panel as a box where the fake model keeps it (the render's scene)."""
        parts = []
        for model in self._doc(document)["cabinets"].values():
            for part in model.get("parts", []):
                x, y, z = part.get("position_mm", (0.0, 0.0, 0.0))
                dx, dy, dz = part.get("size_mm", (10.0, 10.0, 10.0))
                vertices = [x, y, z, x + dx, y, z, x + dx, y + dy, z, x, y + dy, z,
                            x, y, z + dz, x + dx, y, z + dz, x + dx, y + dy, z + dz, x, y + dy, z + dz]
                parts.append({"name": part["name"], "label": part.get("label", ""), "kind": "board",
                              "material": part.get("material", ""), "owner": model["name"], "key": part.get("role", ""),
                              "thickness_axis": part.get("thickness_axis", "X"), "size": [dx, dy, dz],
                              "axes": [[1, 0, 0], [0, 1, 0], [0, 0, 1]], "vertices": vertices,
                              "triangles": [0, 2, 1, 0, 3, 2, 4, 5, 6, 4, 6, 7, 0, 1, 5, 0, 5, 4, 1, 2, 6, 1, 6, 5,
                                            2, 3, 7, 2, 7, 6, 3, 0, 4, 3, 4, 7]})
        return {"parts": parts, "view": None}

    def create_techdraw(self, document, kind, name, project, code, author=""):
        self.transactions.append("Create TechDraw page")
        return {"page": "Page", "label": f"{project} {code}"}

    def set_fronts_visible(self, document: str, visible: bool) -> int:
        return 0

    def set_xray(self, document: str, on: bool, smart: bool = False) -> bool:
        self.__dict__.setdefault("xray", {})["smart" if smart else "xray"] = on
        return on

    def history(self, document: str) -> dict:
        return {"can_undo": bool(self.transactions), "can_redo": False, "undo": self.transactions[-1:], "redo": []}

    def undo(self, document: str) -> str:
        if not self.transactions:
            raise FurnitureError("nothing")
        return self.transactions.pop()

    def redo(self, document: str) -> str:
        raise FurnitureError("nothing")

    def upgrade_numbers(self, document: str) -> bool:
        return False

    def scratch_document(self, source: str | None = None, path: Path | None = None) -> str:
        """Quality round (M2): a throw-away copy for a check-only batch."""
        import copy
        name = self.new_project("check")
        if source is not None:
            self.documents[name] = copy.deepcopy(self._doc(source))
        elif path is not None:
            self._doc(name)["file"] = ""
        self.scratch.append(name)
        return name

    def close_scratch(self, document: str) -> None:
        self.documents.pop(document, None)
        self.scratch.remove(document)

    def open_document(self, path: Path) -> str:
        name = self.new_project(path.stem)
        self._doc(name)["file"] = str(path)
        return name

    # --- stage BP5: boxes of faces and own templates, one transaction each like cad.face_box / cad.own_templates
    def _box_name(self, doc: dict) -> str:
        doc["box_names"] = doc.get("box_names", 0) + 1
        return "FaceBox" if doc["box_names"] == 1 else f"FaceBox{doc['box_names'] - 1:03d}"

    def _new_box(self, doc: dict, size, placement, label, mode="outer") -> str:
        from mobilya.cad.face_box import check_size
        boxes = doc.setdefault("face_boxes", {})
        name = self._box_name(doc)
        number = max([b["number"] for b in boxes.values()], default=0) + 1
        from mobilya.i18n import tr
        boxes[name] = {"name": name, "label": label or tr("Box of faces {number}", number=number), "number": number,
                       "size": list(check_size(size)),
                       "placement": {k: float((placement or {}).get(k, 0.0)) for k in ("x", "y", "z", "rotation")},
                       "mode": mode, "visible": True}
        return name

    def create_face_box(self, document: str, size, placement=None, label=None, mode="outer") -> dict:
        name = self._new_box(self._doc(document), size, placement, label, mode)
        self.transactions.append("Create box of faces")
        self.inspect_bound(document)
        return {"document": document, "name": name}

    def update_face_box(self, document: str, name: str, size=None, placement=None, label=None, mode=None,
                        visible=None) -> dict:
        from mobilya.cad.face_box import check_size
        box = self._doc(document)["face_boxes"][name]
        if visible is not None:
            box["visible"] = bool(visible)
        if mode is not None:
            box["mode"] = mode
        if size is not None:
            box["size"] = list(check_size(size))
        if placement:
            box["placement"].update({k: float(v) for k, v in placement.items()})
        if label:
            box["label"] = label
        self.transactions.append("Change box of faces")
        self.inspect_bound(document)
        return {"document": document, "name": name, "changed": True}

    def adopt_face_box(self, document: str, name: str, mode="outer", label=None) -> dict:
        """Like cad.face_box.adopt: a box of the user's (``self.user_boxes``: name -> size) made a reference volume."""
        doc = self._doc(document)
        size = getattr(self, "user_boxes", {}).get(name)
        if size is None:
            raise FurnitureError(f"{name} cannot be a reference volume yet")
        new = self._new_box(doc, size, None, label or name, mode)
        doc["face_boxes"][name] = {**doc["face_boxes"].pop(new), "name": name}
        self.transactions.append("Use as reference volume")
        self.inspect_bound(document)
        return {"document": document, "name": name}

    def delete_face_box(self, document: str, name: str) -> str:
        del self._doc(document)["face_boxes"][name]
        self.transactions.append("Delete box of faces")
        self.inspect_bound(document)
        return name

    def create_from_template(self, document: str, plan: dict, label: str | None = None) -> dict:
        from dataclasses import replace
        from mobilya.domain.bound import templates
        from mobilya.domain.bound.solver import Memory
        from mobilya.domain.bound.spec import BoundPart
        from mobilya.domain.cabinet import Cabinet
        from tests.kitchen_fakes import _model
        doc = self._doc(document)
        names = {}
        for index, item in enumerate(plan.get("cabinets", [])):
            name = self._name(doc)
            spec = Cabinet(**{k: tuple(v) if isinstance(v, list) else v for k, v in item["spec"].items()})
            doc["cabinets"][name] = _model(name, spec, (label if index == 0 and label else item["label"]),
                                           item["placement"])
            names[item["slot"]] = name
        if plan.get("box") is not None:
            box = plan["box"]
            names[templates.BOX] = self._new_box(doc, box["size"], box["placement"],
                                                 label if not plan.get("cabinets") and label else box.get("label"))
        numbers = {}
        store = doc.setdefault("bound", {})
        for item in plan.get("parts", []):
            number = doc.get("next_bound", 1)
            doc["next_bound"] = number + 1
            doc["bound_names"] = doc.get("bound_names", 0) + 1
            names[item["slot"]] = "BoundPart" if doc["bound_names"] == 1 else f"BoundPart{doc['bound_names'] - 1:03d}"
            numbers[item["slot"]] = number
        for item in plan.get("parts", []):
            spec = templates.rename(BoundPart.from_json(item["spec"]), names, numbers)
            spec = replace(spec, role=f"bound_{numbers[item['slot']]}", label=item["label"])
            store[names[item["slot"]]] = {"spec": spec, "label": item["label"], "number": numbers[item["slot"]],
                                          "memory": Memory()}
        self.transactions.append("Create from own template")
        self.inspect_bound(document)
        return {"document": document, "names": names, "bound": [names[i["slot"]] for i in plan.get("parts", [])],
                "cabinets": [names[c["slot"]] for c in plan.get("cabinets", [])], "box": names.get(templates.BOX)}
