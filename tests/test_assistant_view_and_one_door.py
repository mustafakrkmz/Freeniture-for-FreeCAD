"""November 2026: an assistant (tried with a small model) could not turn X-Ray on and thought it had to make every
door again to give one door four hinges: view_xray is a tool now, and the instructions say how one part changes."""
import pytest

from mobilya import api
from mobilya.api import mcp
from mobilya.settings import Settings
from tests.api_fakes import ApiCad


@pytest.fixture
def session(tmp_path):
    session = api.Session(ApiCad(), None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Demo"})
    session.execute("cabinet_create", {"preset": "wardrobe", "spec": {"width": 1200, "door_count": 2,
                                                                      "partition_count": 1}})
    return session


def test_xray_is_a_tool(session):
    assert "view_xray" in mcp.TOOLS and "view_xray" in mcp.INSTRUCTIONS
    assert session.execute("view_xray", {"on": True}) == {"xray": True}
    assert session.execute("view_xray", {"on": True, "smart": True}) == {"smart_xray": True}
    assert session.cad.xray == {"xray": True, "smart": True}
    session.execute("view_xray", {"on": False})
    assert session.cad.xray["xray"] is False


def test_one_door_gets_four_hinges_and_the_others_stay(session):
    assert "part_change" in mcp.INSTRUCTIONS and "'hinges'" in mcp.INSTRUCTIONS
    listed = session.execute("part_adjustable", {"name": "Cabinet"})
    assert "door_b2_2" in str(listed)
    session.execute("part_change", {"name": "Cabinet", "changes": [{"role": "door_b2_2", "key": "hinges",
                                                                    "value": 4}]})
    from mobilya.domain.cabinet import Cabinet
    cabinet = Cabinet(**session.cabinet("Cabinet")["parameters"])
    hinges = {leaf.role: cabinet.hinges_for(leaf.role) for leaf in cabinet.door_leaves()}
    assert hinges["door_b2_2"] == 4 and all(not n for role, n in hinges.items() if role != "door_b2_2")
