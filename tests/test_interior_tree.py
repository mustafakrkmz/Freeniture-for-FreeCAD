"""November 2026: the split tree under the gaps between the shelves (domain/interior_tree.py), pure Python."""
import pytest

from mobilya.domain import interior_tree as tree


def test_lines_are_read_normalised_and_ordered_parents_first():
    lines = tree.parse("b1g2.1 Z =  = ; B1G2 x = 300")
    assert lines == ("B1G2 x = 300", "B1G2.1 z = =")
    split = tree.parse_line(lines[0])
    assert (split.count, split.boards, split.children()) == (2, 1, ["B1G2.1", "B1G2.2"])
    assert split.role(1) == "upright_b1g2_1" and tree.parse_line(lines[1]).role(1) == "ishelf_b1g2_1_1"
    assert tree.parse(["B2G1 z 600/3"]) == ("B2G1 z 600/3 =",)         # a layout without = gets one at the top
    assert tree.parse(()) == () and tree.parse("") == ()


@pytest.mark.parametrize("bad", ["B1G2 y = =", "B0G1 x = =", "G1 x = =", "B1G2 x", "B1G2 x =", "B1G2 x abc"])
def test_wrong_lines_are_refused(bad):
    with pytest.raises(ValueError):
        tree.parse(bad)


def test_names_roles_and_their_way_back():
    assert tree.space_parts("B2G3.1.2") == (1, 3, (1, 2))
    assert tree.space_name(1, 3, (1, 2)) == "B2G3.1.2"
    assert (tree.base("B2G3.1.2"), tree.parent("B2G3.1.2"), tree.parent("B2G3")) == ("B2G3", "B2G3.1", None)
    assert tree.slug("B2G3.1") == "b2g3_1"
    assert tree.board_of("upright_b2g3_1_2") == ("x", "B2G3.1", 2)
    assert tree.board_of("ishelf_b1g1_4") == ("z", "B1G1", 4)
    assert tree.board_of("shelf_b1_02") is None and not tree.is_board("partition_1")


def test_the_tree_is_checked():
    tree.check(("B1G2 x = =", "B1G2.2 z = = =", "B1G2.2.3 x = ="), {"B1G1", "B1G2"})
    with pytest.raises(ValueError, match="B1G9"):
        tree.check(("B1G9 x = =",), {"B1G1", "B1G2"})                 # no such gap
    with pytest.raises(ValueError, match="B1G2.1"):
        tree.check(("B1G2.1 z = =",))                                  # its parent is not split
    with pytest.raises(ValueError):
        tree.check(("B1G2 x = =", "B1G2.3 z = ="))                     # the split makes two spaces only
    with pytest.raises(ValueError):
        tree.check(("B1G2 x = =", "B1G2 z = ="))                       # split twice
    deep, space = [], "B1G1"
    for _ in range(tree.MAX_DEPTH + 1):
        deep.append(f"{space} x = =")
        space += ".1"
    with pytest.raises(ValueError):
        tree.check(tuple(deep))
    with pytest.raises(ValueError):
        tree.check((f"B1G1 x {'= ' * (tree.MAX_BOARDS + 2)}",))


def test_leaves_below_without_and_rekey():
    lines = tree.parse(["B1G2 x = =", "B1G2.2 z = = =", "B2G1 x 300"])
    assert tree.leaves(["B1G1", "B1G2", "B2G1"], lines) == \
        ["B1G1", "B1G2.1", "B1G2.2.1", "B1G2.2.2", "B1G2.2.3", "B2G1.1", "B2G1.2"]
    assert tree.below("B1G2.2", lines) == ("B1G2.2 z = = =",)
    assert tree.without(lines, "B1G2") == ("B2G1 x 300 =",)
    # A shelf put in under gap 2 of bay 1: gap 2 becomes gap 3; a gap merged away takes its splits with it.
    assert tree.rekey(lines, 0, {2: 3}) == ("B1G3 x = =", "B1G3.2 z = = =", "B2G1 x 300 =")
    assert tree.rekey(lines, 0, {2: None}) == ("B2G1 x 300 =",)


def test_the_children_share_the_space_like_shelves():
    split = tree.parse_line("B1G1 x 300 =")
    assert tree.child_sizes(split, 818.0, 18.0) == pytest.approx([300.0, 500.0])
    bounds = tree.child_bounds(split, "(18 mm)", "(836 mm)", "18 mm")
    from mobilya.domain.expressions import evaluate
    assert [(evaluate(a, {}), evaluate(b, {})) for a, b in bounds] == pytest.approx([(18, 318), (336, 836)])
