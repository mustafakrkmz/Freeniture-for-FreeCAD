"""The start guide: both languages exist, every picture is there, the toolbar command opens it, and the
pictures can be made again from the current interface (tools/guide_screens.py)."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from mobilya import i18n

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
GUIDES = (DOCS / "KILAVUZ.md", DOCS / "GUIDE.md")
IMAGE = re.compile(r"!\[[^\]]*\]\(([^)\s]+)\)")


def images(guide: Path) -> list[str]:
    return IMAGE.findall(guide.read_text(encoding="utf-8"))


def test_both_guides_exist_and_link_each_other():
    for guide in GUIDES:
        assert guide.is_file()
    assert "(GUIDE.md)" in GUIDES[0].read_text(encoding="utf-8")
    assert "(KILAVUZ.md)" in GUIDES[1].read_text(encoding="utf-8")


@pytest.mark.parametrize("guide", GUIDES, ids=lambda p: p.name)
def test_every_picture_of_the_guide_exists(guide):
    found = images(guide)
    assert len(found) >= 15
    missing = [name for name in found if not (guide.parent / name).is_file()]
    assert not missing, missing
    big = [name for name in found if (guide.parent / name).stat().st_size > 160_000]
    assert not big, big


def test_the_english_guide_shows_the_english_screens():
    for name in images(GUIDES[1]):
        assert not name.startswith("guide/") or name.startswith("guide/en/"), name
    for name in images(GUIDES[0]):
        assert not name.startswith("guide/en/"), name


def test_readme_links_both_guides():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert readme.count("(docs/GUIDE.md)") >= 2 and readme.count("(docs/KILAVUZ.md)") >= 2
    assert "Use this template" not in readme and "Bu şablonu kullan" not in readme


def test_guide_command_is_registered_and_translated():
    from mobilya.ui import commands
    command = next(c for c in commands.COMMANDS if c.name == "Mobilya_Guide")
    assert (command.text, command.tip) == ("Guide", "Open the start guide")
    assert command.active is None           # always available, even without a project
    assert dict(commands.MENUS)[("Help",)] == ["Mobilya_Lessons", "Mobilya_Guide", "Mobilya_Shortcuts", "Separator",
                                              "Mobilya_ReportProblem", "Mobilya_About"]          # November 2026: Report a problem
    assert commands.TOOLBAR[-1] == "Mobilya_Guide"
    catalog = json.loads((ROOT / "mobilya" / "translations" / "tr.json").read_text(encoding="utf-8"))
    assert catalog["Guide"] == "Kılavuz" and catalog["Open the start guide"] == "Başlangıç kılavuzunu açar"
    assert Path(commands._icon(command.icon)).name == "guide.svg"


def test_the_guide_follows_the_interface_language():
    from mobilya.ui import commands
    assert commands.guide_path("tr") == GUIDES[0]
    assert commands.guide_path("en") == GUIDES[1]
    assert commands.guide_path("de") == GUIDES[1]         # any other language: English
    assert commands.guide_path() == GUIDES[0]             # the tests run in Turkish
    i18n.set_language("en")
    try:
        assert commands.guide_path() == GUIDES[1]
    finally:
        i18n.set_language("tr")


IN_FREECAD = "FreeCAD" in sys.modules   # sys.executable is freecad.exe there: never start it from a test


@pytest.mark.skipif(IN_FREECAD, reason="draws offscreen with the development PySide6")
def test_guide_screens_make_every_picture_of_the_guide(tmp_path):
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen"}
    result = subprocess.run([sys.executable, str(ROOT / "tools" / "guide_screens.py"), "--out", str(tmp_path),
                             "--lang", "tr"], cwd=ROOT, env=env, capture_output=True, text=True, timeout=600)
    assert result.returncode == 0, result.stderr
    made = {path.name for path in tmp_path.glob("*.png")}
    wanted = {Path(name).name for guide in GUIDES for name in images(guide) if name.startswith("guide/")}
    assert wanted <= made, sorted(wanted - made)
    assert all(path.stat().st_size < 160_000 for path in tmp_path.glob("*.png"))
    assert not (tmp_path / "en").exists()              # one language was asked for


def test_the_html_copies_match_the_guides():
    """The Guide command opens the HTML copy; it must say exactly what the Markdown says."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("guide_html", ROOT / "tools" / "guide_html.py")
    guide_html = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(guide_html)
    for name, language in guide_html.GUIDES.items():
        source = DOCS / name
        page = source.with_suffix(".html")
        assert page.read_text(encoding="utf-8") == guide_html.convert(source.read_text(encoding="utf-8"), language), \
            f"{page.name} is out of date: run python tools/guide_html.py"


def test_the_guide_command_opens_the_html_page():
    from mobilya.ui import commands
    assert commands.guide_page("tr") == DOCS / "KILAVUZ.html"
    assert commands.guide_page("en") == DOCS / "GUIDE.html"


def test_every_command_sits_once_in_the_menu_under_its_kind_of_work():
    from mobilya.ui import commands
    registered = {c.name for c in commands.COMMANDS}
    # every command once, but those whose work is on a tab of the drawings and lists (November 2026: registered still)
    assert sorted(commands.MENU + list(commands.UNLISTED)) == sorted(registered)
    assert set(commands.TOOLBAR) - {"Separator"} <= registered
    kinds = {path[0] for path, _ in commands.MENUS if path}
    assert kinds == {"View", "Project", "Cabinet", "Materials", "Holes and connectors", "Outputs", "Settings", "Help"}
    catalog = json.loads((ROOT / "mobilya" / "translations" / "tr.json").read_text(encoding="utf-8"))
    assert all(catalog.get(kind) for kind in kinds)                         # the submenus are translated
    assert "Mobilya_Language" not in commands.TOOLBAR                       # settings: in the menu only
    assert commands.toolbar_name("Freeniture") == "Freeniture" and commands.toolbar_name("Outputs").startswith("Freeniture")
