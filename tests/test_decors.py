"""November 2026: the makers' decors - the list ships with Freeniture (no photos), each decor is a material with its
colour, its photo comes from the maker's site the first time it is used and is kept for the render; the default
catalogue keeps plain colours. December 2026: the list is by colour only (no maker's name), each colour in its board
types. No test here goes to the internet."""
import io
import json
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")
from pathlib import Path

import pytest

from mobilya.services import decors
from mobilya.services.materials import Catalog, load_catalog
from tests.test_stage_bp1_gui import qt_app  # noqa: F401 (fixture)

ROOT = Path(__file__).resolve().parents[1]
DEFAULTS = ROOT / "mobilya" / "data" / "materials.json"


class _Answer(io.BytesIO):
    def __init__(self, body, kind="image/jpeg"):
        super().__init__(body)
        self.headers = {"Content-Type": kind}

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


def test_the_shipped_list_and_the_decors_as_materials():
    found = decors.decors()
    assert len(decors.colours()) > 600 and len(found) > 800
    assert all(d.hex.startswith("#") and d.url.startswith("http") for d in found)
    names = [m.name for m in decors.materials()]
    assert len(names) == len({n.casefold() for n in names})                    # each name once
    assert all("̇" not in n for n in names)                               # "Ari̇s" written "Aris"
    catalog = load_catalog(DEFAULTS)
    some = next(d for d in found if " ".join((d.type, d.name)) not in {m.name for m in catalog.board_materials})
    entry = catalog.board_material(some.material)
    assert (entry.hex, entry.type, entry.colour, entry.photo) == (some.hex, some.type, some.name, some.photo)
    assert some.material in catalog.material_names()
    plain = {m.name for m in catalog.board_materials}                         # the default catalogue: plain colours
    for name in ("Suntalam Beyaz", "Suntalam Krem", "Suntalam Kahverengi", "Suntalam Antrasit", "MDF Lam Siyah",
                 "MDF Lake Krem", "Suntalam", "MDF"):
        assert name in plain
    assert "Suntalam Ahşap Desen" not in plain
    assert "decors" not in json.dumps(catalog.to_json()) and some.material not in json.dumps(catalog.to_json())
    own = Catalog(board_materials=[some.board_material().__class__(some.material, "Benim", hex="#000000")])
    assert own.board_material(some.material).hex == "#000000"                  # the workshop's own entry wins


def test_a_photo_is_fetched_once_and_kept(tmp_path, monkeypatch):
    decor = decors.decors()[0]
    calls = []

    def answer(request, timeout):
        calls.append(request.full_url)
        return _Answer(b"\xff\xd8 jpeg")
    monkeypatch.setattr(decors.urllib.request, "urlopen", answer)
    path = decors.fetch(decor, tmp_path)
    assert path == tmp_path / "decors" / decor.photo and path.read_bytes() == b"\xff\xd8 jpeg"
    assert decors.fetch(decor, tmp_path) == path and len(calls) == 1          # kept: not fetched again
    other = decors.decors()[1]
    monkeypatch.setattr(decors.urllib.request, "urlopen", lambda r, timeout: _Answer(b"<html>", "text/html"))
    assert decors.fetch(other, tmp_path) is None and not (tmp_path / "decors" / other.photo).exists()

    def offline(request, timeout):
        raise OSError("no internet")
    monkeypatch.setattr(decors.urllib.request, "urlopen", offline)
    assert decors.fetch(other, tmp_path) is None                               # the colour stays


def test_only_the_decors_used_are_fetched_and_downloads_can_be_off(tmp_path, monkeypatch):
    first, second = decors.decors()[2], decors.decors()[3]
    fetched = []
    monkeypatch.setattr(decors, "fetch", lambda d, data_dir, timeout=15.0: fetched.append(d.key) or Path("x"))
    # December 2026: nothing is downloaded before the user said yes (the render asks the first time).
    assert decors.undecided({}) and not decors.allowed({}) and not decors.allowed(None)
    assert decors.prefetch([first.material], tmp_path, {}) is None and fetched == []
    thread = decors.prefetch(["Suntalam", first.material, first.material], tmp_path, {decors.PREFERENCE: True})
    thread.join(5)
    assert fetched == [first.key]
    fetched.clear()
    prefs = {decors.PREFERENCE: False}
    assert decors.prefetch([second.material], tmp_path, prefs) is None and fetched == []
    assert decors.used(["Suntalam", second.material]) == [second]


def test_the_render_finds_a_fetched_photo(tmp_path):
    from mobilya.services.render import decors_of
    decor = decors.decors()[4]
    catalog = load_catalog(DEFAULTS)
    key = " ".join(decor.material.split()).casefold()
    assert decors_of(catalog, tmp_path)[key].photo == ""                       # not fetched yet: the colour
    (tmp_path / "decors").mkdir()
    (tmp_path / "decors" / decor.photo).write_bytes(b"jpeg")
    assert decors_of(catalog, tmp_path)[key].photo.endswith(decor.photo)


def test_the_import_tool_writes_the_list_without_photos(tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("import_decor_catalog", ROOT / "tools" / "import_decor_catalog.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    maker = tmp_path / "catalog" / "yildiz"
    maker.mkdir(parents=True)
    (maker / "catalog.json").write_text(json.dumps({"brand": "Yıldız Entegre", "source_url": "https://x", "decors": [
        {"code": "ari-s-gri", "name": "Ari\u0307s Gri\u0307", "category": "MDFLam / Suntalam", "finish": "mat",
         "dominant_hex": "#777777", "images": [{"role": "swatch", "source_url": "https://x/a.jpg"}]},
        {"code": "D1", "name": "Doğal Meşe", "category": "MDFLam", "finish": "mat", "dominant_hex": "#AA8855",
         "images": [{"role": "swatch", "source_url": "https://x/b.jpg"}]}]}), encoding="utf-8")
    out = tmp_path / "decors.json"
    assert tool.main([str(tmp_path / "catalog"), "--out", str(out)]) == 0
    text = out.read_text(encoding="utf-8")
    data = json.loads(text)
    first, second = data["colours"]                                            # by name: Aris Gri, Doğal Meşe
    assert first["name"] == "Aris Gri" and [b["type"] for b in first["boards"]] == ["MDF Lam", "Suntalam"]
    assert first["boards"][0]["was"] == ["Yıldız MDF Lam / Suntalam Aris Gri"] and "was" not in first["boards"][1]
    assert second["grain"] is True and second["hex"] == "#aa8855" and second["rgb"] == [170, 136, 85]
    assert not first["grain"] and first["boards"][0]["url"] == "https://x/a.jpg" and "images" not in text
    assert second["boards"][0]["was"] == ["Yıldız MDF Lam D1 Doğal Meşe"]
    assert "brand" not in text and "Entegre" not in text and '"code"' not in text   # no maker in what ships


def test_the_settings_centre_and_the_searchable_material_list(qt_app, tmp_path, monkeypatch):  # noqa: F811
    from mobilya.settings import Settings
    from mobilya.ui.app import MobilyaApp
    from tests.api_fakes import ApiCad
    window = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=ApiCad())
    try:
        center = window.open_settings(run=False)
        assert not center.decor_downloads.isChecked() and center.decor_type.count() == 5   # not asked yet: off
        center.decor_downloads.setChecked(True)
        assert window.prefs.get(decors.PREFERENCE) is True
        center.decor_downloads.setChecked(False)
        assert window.prefs.get(decors.PREFERENCE) is False
        assert center.matches("dekor") and center.matches("renk") and not center.matches("kastamonu")
        monkeypatch.setattr(decors, "fetch", lambda d, data_dir, timeout=15.0: Path("x"))
        kind = center.decor_type.itemData(0)
        center.fetch_type(kind, wait=True)
        count = len({d.key for d in decors.decors() if d.type == kind})
        assert f"{count}" in center.decor_status.text()
        combo = window.form.material_inputs["material"]
        assert combo.count() > 700 and combo.completer().filterMode() == combo.completer().filterMode().MatchContains
    finally:
        window.panel.close()


def test_the_first_render_with_a_decor_asks_once_before_any_photo_is_fetched(monkeypatch):
    """December 2026: nothing is downloaded until the user said yes; the render asks the first time it needs one."""
    from types import SimpleNamespace
    from mobilya.ui import fields
    from mobilya.ui.render_panel import RenderController
    asked = []
    monkeypatch.setattr(fields, "ask", lambda parent, title, text, danger=False: asked.append(text) or True)
    class Prefs(dict):
        def set(self, key, value):
            self[key] = value
    decor = decors.decors()[2]
    prefs = Prefs()
    rows = [SimpleNamespace(material="Suntalam"), SimpleNamespace(material=decor.material)]
    app = SimpleNamespace(prefs=prefs, host=object(), analysis=SimpleNamespace(rows=rows), _dialog_parent=lambda: None)
    panel = SimpleNamespace(app=app)
    RenderController._ask_for_photos(panel)
    assert len(asked) == 1 and prefs[decors.PREFERENCE] is True and decors.allowed(prefs)
    RenderController._ask_for_photos(panel)                                   # answered: never asked again
    assert len(asked) == 1
    plain = SimpleNamespace(app=SimpleNamespace(prefs=Prefs(), host=object(), _dialog_parent=lambda: None,
                                                analysis=SimpleNamespace(rows=rows[:1])))
    RenderController._ask_for_photos(plain)                                   # no decor in the project: no question
    assert len(asked) == 1 and decors.undecided(plain.app.prefs)
