"""Real FreeCAD acceptance for the interlocking panel joints: a shelf crossing a partition with cross-halving slots
(both boards slotted half way through from opposite edges, dog-bones at the inner corners) and a shelf held by tabs
through slots, cut in 3D as one valid solid each; every CNC program written and checked; the board sheet draws the
slots."""
import pytest

from mobilya.domain.cabinet import Cabinet
from tests.helpers import pdf_page_count
from tests.test_stage_bp3_integration import _cuts, _new, _solid, _valid, face, session  # noqa: F401

pytestmark = pytest.mark.integration


def _partition(cabinet: str) -> dict:
    """400 mm from the left side's inner face: x 418…436 of the cabinet (its left side is 18 mm), bottom to top."""
    return {"layout": {"mode": "face", "start": face(cabinet, "left", "+x", 400)},
            "a": {"first": face(cabinet, "bottom", "+z"), "second": face(cabinet, "top", "-z")},
            "b": {"first": face(cabinet, "left", "-y", 20), "second": face(cabinet, "back", "-y")}}


def test_cross_halving_and_tabs_are_cut_in_3d_and_reach_every_output(session, tmp_path):
    from mobilya.services.bound import rows as bound_rows
    from mobilya.ui.drawing_pdf import board_sheet
    from mobilya.ui.qt import QImage, QPainter
    cabinet = _new(session)
    run = session.execute
    upright = run("bound_create", {"spec": _partition(cabinet), "label": "Dikme"})["name"]
    crossing = {"layout": {"mode": "face", "start": face(cabinet, "bottom", "+z", 300)},
                "a": {"first": face(cabinet, "left", "+x"), "second": face(cabinet, "right", "-x")},
                "b": {"first": face(cabinet, "left", "-y", 20), "second": face(cabinet, "back", "-y")},
                "joints": {"faces": {"b1": "halving"}}}
    shelf = run("bound_create", {"spec": crossing, "label": "Raf"})["name"]
    tabbed = {"layout": {"mode": "face", "start": face(cabinet, "bottom", "+z", 500)},
              "a": {"first": face(cabinet, "left", "+x"), "second": face(upright, "bound_1_01", "-x", -18)},
              "b": {"first": face(cabinet, "left", "-y", 20), "second": face(cabinet, "back", "-y")},
              "joints": {"faces": {"a2": "tab"}}}
    held = run("bound_create", {"spec": tabbed, "label": "Dilli raf"})["name"]
    joints = {m["name"]: m for m in run("bound_joints")["bound_parts"]}
    assert {f["face"]: f["state"] for f in joints[shelf]["faces"]}["b1"] == "made"
    assert {f["face"]: f["state"] for f in joints[held]["faces"]}["a2"] == "made"
    assert not any(joints[name]["problems"] for name in joints)
    # 3D: the shelf (18 mm, its underside 318 above the floor, 18…782 wide, 20…552 deep) is slotted from the front to
    # the middle of its depth where the partition crosses it (x 418…436), the partition from the back.
    board = _cuts(session, shelf)["bound_2_01"]
    _valid(board)
    z = 318 + 9
    assert not _solid(board, (427, 20 + 100, z)) and _solid(board, (427, 20 + 400, z))
    assert _solid(board, (410, 20 + 100, z))                                    # beside the slot
    assert not _solid(board, (420.6, 20 + 266 + 0.5, z))                        # the dog-bone, past the slot bottom
    middle = _cuts(session, upright)["bound_1_01"]
    _valid(middle)
    assert not _solid(middle, (427, 20 + 400, z)) and _solid(middle, (427, 20 + 100, z))
    # The tabbed shelf reaches through the partition: tabs through its slots, the edge cut back between them.
    tabs = _cuts(session, held)["bound_3_01"]
    _valid(tabs)
    z = 518 + 9
    assert _solid(tabs, (427, 20 + 56, z)) and not _solid(tabs, (427, 20 + 160, z))
    assert not _solid(middle, (427, 20 + 56, z)) and _solid(middle, (427, 20 + 160, z))
    # Every CNC program family written and checked; the board sheet draws the slots.
    out = tmp_path / "out"
    run("export_cnc", {"folder": str(out / "cnc"), "formats": ["dxf", "gcode", "edge", "horizontal", "sheet", "mpr"]})
    readme = (out / "cnc" / "README.txt").read_text(encoding="utf-8")
    assert "failed its" not in readme and "not written" not in readme, readme[-2000:]
    row = next(r for r in bound_rows(session.project()["bound"], "BP") if r.part_name == "Raf")
    assert len(row.slots) == 1 and len(row.reliefs) == 2
    image = QImage(1123, 794, QImage.Format.Format_RGB32)
    painter = QPainter(image)
    try:
        board_sheet(painter, row, "Bağlantı", 1, 1)
    finally:
        painter.end()
    result = run("export_drawing_pdf", {"path": str(tmp_path / "cizim.pdf")})
    parts = len(Cabinet(**session.cabinets()[0]["parameters"]).parts())
    assert result["sheets"] == 1 and pdf_page_count(result["path"])[0] == 1 + parts + 3      # a sheet per board too
