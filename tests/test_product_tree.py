"""November 2026: the product tree - every cabinet of the project and its parts by kind (carcass, shelves, doors,
drawers with their front and box), with the cut size and material; a click opens "This part", a 3D pick is shown."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.services.product_tree import cabinet_node, find, part_detail, project_tree
from tests.test_stage_bp1_gui import qt_app  # noqa: F401 (fixture)

SPEC = Cabinet(width=800, height=1800, depth=560, door_count=2, shelf_count=2, drawer_count=2, drawer_height=150,
               partition_count=1, plinth_height=80)


def _model(name, label, spec):
    return {"name": name, "label": label, "parameters": {f: getattr(spec, f) for f in spec.__dataclass_fields__}}


def test_the_tree_holds_every_part_once_by_kind():
    node = cabinet_node(_model("Cabinet", "Dolap 1", SPEC))
    roles = []

    def walk(n):
        if n.kind == "part":
            roles.extend(n.roles)
        for child in n.children:
            walk(child)

    walk(node)
    assert sorted(roles) == sorted(p.role for p in SPEC.parts())               # every part, once
    kinds = [group.children for group in node.children]
    assert len(node.children) == 4 and node.count() == len(SPEC.parts())       # carcass, shelves, doors, drawers
    drawers = node.children[3]
    first = drawers.children[0]
    assert first.kind == "drawer" and first.roles == ("drawer_b1_1_face",)    # a click opens its front
    assert first.children[0].roles == ("drawer_b1_1_face",) and len(first.children) == 6
    left = next(p for p in SPEC.parts() if p.role == "left")
    assert part_detail(left).startswith("1782 × 552 × 18") and left.material in part_detail(left)
    tree = project_tree({"cabinets": [_model("Cabinet", "Dolap 1", SPEC), _model("Cabinet001", "Dolap 2", SPEC)]})
    assert [c.title for c in tree.children] == ["Dolap 1", "Dolap 2"]
    assert find(tree, "Cabinet001", ("door_b2_1",)).owner == "Cabinet001" and find(tree, "Cabinet001").kind == "cabinet"
    broken = cabinet_node({"name": "X", "label": "Bozuk", "parameters": {"width": -5}})
    assert broken.detail.startswith("⚠") and not broken.children
    assert kinds


@pytest.fixture
def window(qt_app, tmp_path):  # noqa: F811
    from mobilya.settings import Settings
    from mobilya.ui.app import MobilyaApp
    from tests.api_fakes import ApiCad
    w = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=ApiCad())
    w.new_project()
    yield w
    w.panel.close()


def test_the_tree_in_the_panel_opens_this_part_and_follows_the_selection(window):
    tree = window.product_tree
    assert not tree.isHidden() and window.tree_button.isChecked()    # in the cabinets panel, shown at first
    assert tree.window() is window.tree_panel and window.cabinet_list.window() is window.cabinets_panel
    window.create_cabinet()
    window._enter_create_mode()
    window.create_cabinet()
    assert window.prefs.get("product_tree", True) is True
    assert tree.topLevelItemCount() == 2
    first, second = (tree.node_of(tree.topLevelItem(i)) for i in range(2))
    assert window.selected == second.owner
    carcass = tree.topLevelItem(0).child(0)
    left = next(carcass.child(i) for i in range(carcass.childCount()) if tree.node_of(carcass.child(i)).roles == ("left",))
    picked = tree.node_of(left)
    tree.itemClicked.emit(left, 0)                                    # a part of the other cabinet
    assert window.selected == first.owner and window.part_page_open() and window._part_roles == ("left",)
    assert tree.node_of(tree.currentItem()) == picked   # drawn again, the same row selected
    tree.itemClicked.emit(tree.topLevelItem(1), 0)                    # a cabinet: its steps again
    assert window.selected == second.owner and not window.part_page_open()
    assert tree.node_of(tree.currentItem()).owner == second.owner
    window.show_part_page(["right"])                                  # chosen elsewhere: shown in the tree
    assert tree.node_of(tree.currentItem()).roles == ("right",)
    window.close_part_page()
    window.tree_button.click()
    assert tree.isHidden() and window.prefs.get("product_tree") is False
