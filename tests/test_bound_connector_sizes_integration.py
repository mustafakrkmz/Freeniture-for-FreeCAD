"""Real FreeCAD: a bound shelf on Minifix 12 with 10×40 dowels drilled in 3D in both boards, the sizes in the native
joint lines, kept through save and reopen."""
import pytest

from tests.test_stage_bp3_integration import (  # noqa: F401 - the session fixture
    _cabinet_cut, _cuts, _doc, _new, _solid, _valid, session, shelf_spec,
)

pytestmark = pytest.mark.integration


def test_the_sizes_of_bound_parts_in_freecad(session, tmp_path):
    cabinet = _new(session)
    doc = _doc(session)
    steps = len(doc.UndoNames)
    joints = {"all": "minifix", "minifix_size": "12", "dowel_size": "10x40"}
    shelf = session.execute("bound_create", {"spec": shelf_spec(cabinet, 200, joints), "label": "Raf"})["name"]
    assert len(doc.UndoNames) == steps + 1
    assert doc.getObject(shelf).Parameters.JointRules == ["all=minifix", "dowel=10x40", "minifix=12"]
    hardware = {h["key"]: h["quantity"] for h in session.execute("bound_joints", {"name": shelf})["hardware"]}
    assert hardware == {"minifix12": 4, "minifix_cap": 4, "dowel_10x40": 4}
    # The shelf: a Ø12 housing 24 mm from its end (wood where a Minifix 15 would have its housing, 34 mm in).
    board = _cuts(session, shelf)["bound_1_01"]
    _valid(board)
    x0, y0, z0 = (board.Base.Placement.Base.x, board.Base.Placement.Base.y, board.Base.Placement.Base.z)
    assert not _solid(board, (x0 + 24, y0 + 50, z0 + 5))
    assert _solid(board, (x0 + 24, y0 + 50 + 7, z0 + 5)) and _solid(board, (x0 + 34, y0 + 50, z0 + 5))
    # The cabinet's side: the Ø10 dowel 15 mm deep (an 8×30 would be Ø8 and 12 mm).
    left = _cabinet_cut(session, cabinet, "left")
    _valid(left)
    assert not _solid(left, (18 - 14, 102, 227)) and not _solid(left, (18 - 5, 102 + 4.5, 227))
    assert _solid(left, (18 - 16, 102, 227))
    # Save and reopen: the sizes stay with the part.
    path = tmp_path / "sizes.FCStd"
    session.execute("project_save", {"path": str(path)})
    session.document = session.cad.reopen_document(session.document, path)
    session.changed()
    described = session.execute("bound_describe", {"name": shelf})["spec"]["joints"]
    assert (described["minifix_size"], described["dowel_size"]) == ("12", "10x40")
    _valid(_cuts(session, shelf)["bound_1_01"])
