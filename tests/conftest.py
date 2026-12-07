"""Tests run in Turkish: every assertion on a message also exercises the Turkish catalog.

Integration tests (``-m integration``) run inside a real FreeCAD; see ``tools/run_freecad_tests.py``.
"""
import os

import pytest

from mobilya import experimental, i18n

i18n.set_language("tr")
os.environ.setdefault("MOBILYA_REGION", "TR")       # December 2026: the first catalogue follows the region (TL here)
# November 2026: the experimental features (solid wood, canvas, bound parts) are hidden for users; their tests see them.
experimental.set_enabled(True)


@pytest.fixture
def cad():
    """The workbench's own CAD adapter; documents a test opens are closed afterwards."""
    FreeCAD = pytest.importorskip("FreeCAD", reason="runs inside FreeCAD")
    from mobilya.cad.local import LocalCad
    before = set(FreeCAD.listDocuments())
    yield LocalCad()
    for name in set(FreeCAD.listDocuments()) - before:
        FreeCAD.closeDocument(name)
