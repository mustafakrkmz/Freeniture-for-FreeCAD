import pytest

from mobilya.domain.expressions import evaluate, names


def test_mm_literals_and_parameters():
    values = {"Width": 800, "PanelThickness": 18, "ShelfCount": 2}
    assert evaluate("Width - 2*PanelThickness - 25 mm", values) == 739
    assert evaluate("0 mm - PanelThickness", values) == -18
    assert evaluate("(Width - 12.5 mm)/ShelfCount", values) == 393.75
    assert names("Width - 2*PanelThickness - 25 mm") == {"Width", "PanelThickness"}


@pytest.mark.parametrize("expression", [
    "__import__('os')", "Width.real", "Width ** 2", "[Width]", "Width if 1 else 0", "lambda: 1",
    "Unknown + 1", "Width / 0", "Width % 3", "True + 1",
])
def test_rejects_anything_outside_the_subset(expression):
    with pytest.raises((ValueError, SyntaxError)):
        evaluate(expression, {"Width": 800})
