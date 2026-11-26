"""Shared test helpers: models shaped exactly like inspect_cabinet output, PDF and FreeCAD utilities."""
from dataclasses import asdict
from pathlib import Path

import re

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.fittings import fittings

ROOT_CATALOG = Path(__file__).resolve().parents[1] / "mobilya/data/materials.json"


def fake_model(cabinet: Cabinet, label: str = "Dolap 1") -> dict:
    return {"label": label, "parameters": asdict(cabinet), "parts": [
        {"valid": True, "solid_count": 1, "thickness_axis": p.thickness_axis, "size_mm": list(p.size),
         "label": p.name, "role": p.role, "material": p.material} for p in cabinet.parts()]}


def model_at(cabinet: Cabinet, x: float = 0.0, z: float = 0.0, label: str = "Dolap") -> dict:
    model = fake_model(cabinet, label)
    model.update(name=label, part_count=len(model["parts"]),
                 placement={"x": x, "y": 0.0, "z": z, "rotation": 0.0})
    return model


def pdf_page_count(path) -> tuple[int, bool]:
    """(pages, first page landscape) read from the PDF objects; works without QtPdf (Qt5)."""
    data = Path(path).read_bytes()
    pages = len(re.findall(rb"/Type\s*/Page(?!s)", data))
    box = re.search(rb"/MediaBox\s*\[\s*([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)", data)
    landscape = bool(box) and float(box.group(3)) > float(box.group(4))
    return pages, landscape


def freecad_run(code: str) -> str:
    """Run a snippet inside FreeCAD as a user would in the Python console; returns what it prints."""
    import contextlib
    import io
    import FreeCAD
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        exec(code, {"FreeCAD": FreeCAD})
    return output.getvalue().strip()


def expected_bbox(cabinet: Cabinet) -> list[float]:
    """Size of what inspect_cabinet measures: every panel plus the legs/feet it stands on."""
    boxes = [(p.position, tuple(p.position[i] + p.size[i] for i in range(3))) for p in cabinet.parts()]
    boxes += [f.bounds() for f in fittings(cabinet) if f.group == "base"]
    if not boxes:      # an appliance slot without a front panel: its own outline
        boxes = [cabinet.extent()]
    low = [min(b[0][i] for b in boxes) for i in range(3)]
    high = [max(b[1][i] for b in boxes) for i in range(3)]
    return [h - lo for lo, h in zip(low, high)]
