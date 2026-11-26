import ast
import json
import string

import pytest

from mobilya import i18n
from mobilya.translations.keys import PACKAGE, all_keys

# Symbols that read the same in every language.
UNIVERSAL = {"X", "Y", "Ø"}


@pytest.fixture
def english():
    i18n.set_language("en")
    yield
    i18n.set_language("tr")


def placeholders(text: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


def test_turkish_catalog_covers_every_string():
    catalog = i18n.load_catalog("tr")
    missing = sorted(k for k in all_keys() - UNIVERSAL if k not in catalog)
    assert not missing, missing


def test_turkish_catalog_has_no_stale_entries():
    stale = sorted(set(i18n.load_catalog("tr")) - all_keys())
    assert not stale, stale


def test_translations_keep_the_same_placeholders():
    wrong = {k: v for k, v in i18n.load_catalog("tr").items() if placeholders(k) != placeholders(v)}
    assert not wrong, wrong


def test_catalog_files_are_valid_utf8_json():
    for code in i18n.LANGUAGES:
        if code != "en":
            path = i18n._DIRECTORY / f"{code}.json"
            assert isinstance(json.loads(path.read_text(encoding="utf-8")), dict)


def _table_strings(node: ast.AST):
    """String constants among the values of a literal table (dict values, tuple/list items)."""
    if isinstance(node, ast.Dict):
        for value in node.values:
            yield from _table_strings(value)
    elif isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        for item in node.elts:
            yield from _table_strings(item)
    elif isinstance(node, ast.Constant) and isinstance(node.value, str):
        yield node.value


def _table_read(arg: ast.AST) -> tuple[str | None, str | None]:
    """(table, default) of ``tr(TABLE[k])``, ``tr(TABLE[k][i])`` or ``tr(TABLE.get(k, "default"))``."""
    while isinstance(arg, ast.Subscript):
        arg = arg.value
        if isinstance(arg, ast.Name):
            return arg.id, None
    if isinstance(arg, ast.Call) and isinstance(arg.func, ast.Attribute) and arg.func.attr == "get" \
            and isinstance(arg.func.value, ast.Name):
        default = arg.args[1] if len(arg.args) > 1 else None
        return arg.func.value.id, default.value if isinstance(default, ast.Constant) else None
    return None, None


def test_tables_read_through_tr_are_in_the_catalog():
    """``tr(TABLE[key])`` with a table of the same module: every value (and a .get default) is a key."""
    keys = all_keys()
    missing = {}
    for path in PACKAGE.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        tables = {target.id: node.value for node in tree.body if isinstance(node, ast.Assign)
                  and isinstance(node.value, (ast.Dict, ast.Tuple, ast.List))
                  for target in node.targets if isinstance(target, ast.Name)}
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "tr" and node.args:
                name, default = _table_read(node.args[0])
                if name not in tables:      # imported tables are listed in keys.py
                    continue
                values = set(_table_strings(tables[name])) | ({default} if default else set())
                lost = sorted(v for v in values if v.strip() and v not in keys)
                if lost:
                    missing[f"{path.name}:{node.lineno} {name}"] = lost
    assert not missing, missing


def test_texts_passed_through_variables_are_in_the_catalog():
    """Messages and texts that reach tr() through a variable or a table are listed as keys."""
    from mobilya.services import drilling_export
    catalog = i18n.load_catalog("tr")
    texts = set(drilling_export.README_TEXTS) | {
        "The hob is right next to the fridge in '{unit}' ({gap} mm): keep at least {clearance} mm, one cabinet, "
        "between them.",
        "The hob is only {gap} mm from the tall '{unit}': keep at least {clearance} mm; move the hob or the tall unit.",
        "The furniture type must be a table, coffee table, bench, chair or trestle table.",
        "The chair back must have upright slats or horizontal rails.",
        "Appliance cabinet", "Standard", "Cancel", "Close", "Save"}
    assert texts <= all_keys()
    assert all(t in catalog for t in texts)


def test_the_cnc_readme_is_translated(tmp_path):
    from mobilya.domain.cabinet import Cabinet
    from mobilya.services.drilling_export import DrilledCabinet, export_cnc
    from mobilya.services.machining import DEFAULT_PROFILE
    from dataclasses import replace
    profile = replace(DEFAULT_PROFILE, mirror=True, edge_x=10)
    export_cnc([DrilledCabinet.of("Dolap", Cabinet())], tmp_path / "cnc", profile, ("dxf", "gcode", "edge"))
    readme = (tmp_path / "cnc" / "README.txt").read_text(encoding="utf-8")
    assert 'Makine profili "Standart"' in readme and "aynalanmış" in readme
    assert "BOŞTA DENEYİN" in readme and "DRY-RUN" not in readme
    assert "aşağıdaki kenar programlarına bakın" in readme and "yatay delme ünitesi ister" not in readme
    assert "Bağlama, iş sıfırının X10 Y0 noktasındadır." in readme


def test_tr_formats_and_resolves_context(english):
    assert i18n.tr("{count} holes", count=3) == "3 holes"
    assert i18n.tr("view|Front") == "Front"
    i18n.set_language("tr")
    assert i18n.tr("view|Front") == "Ön"
    assert i18n.tr("cut|Width") == "En"


def test_unknown_language_falls_back_to_english(english):
    assert i18n.set_language("xx") == "en"
    assert i18n.tr("Cabinet") == "Cabinet"


def test_english_strings_render_without_a_catalog(english):
    from mobilya.domain.cabinet import Cabinet
    from mobilya.domain.drilling import drilling_plan
    names = [p.display_name for p in Cabinet().parts()]
    assert "Left side" in names
    assert all(n.isascii() for n in names)
    holes = drilling_plan(Cabinet()).holes
    assert holes and all(h.name.isascii() for h in holes)
