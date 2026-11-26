# Contributing to Freeniture

Thank you for helping. Workshop knowledge counts as much as code: wrong hole positions,
unclear words and missing furniture types are all welcome as issues.

## Develop

```bash
python -m venv .venv
.venv/Scripts/python -m pip install "PySide6>=6.8,<7" "pytest>=8"
.venv/Scripts/python -m pytest
python tools/install.py
python tools/run_freecad_tests.py
python tools/run_freecad_tests.py --suite all
```

The first `pytest` runs the unit tests. `tools/install.py` links this folder into FreeCAD (it asks first).
`run_freecad_tests.py` runs the integration tests inside a real FreeCAD, using a throw-away profile;
`--suite all` runs every test under FreeCAD's own Python and Qt. Close FreeCAD before running it:
your own FreeCAD profile is never touched.

Keep `mobilya/domain` and `mobilya/services` free of FreeCAD and Qt imports. Import Qt only from
`mobilya/ui/qt.py`. Every model change must be one transaction and must keep part identities.

## Translate

Source strings are English, wrapped in `tr("...")`; placeholders use `{name}`. Freeniture ships English and Turkish;
every other language comes from a person who speaks it and knows the workshop — no machine translations, please.

1. Make a template of every text (a JSON object, English as the key, an empty value):
   `python tools/i18n_kit.py template de --all` writes `de.todo.json`. Later, only what is still missing:
   `python tools/i18n_kit.py template de`.
2. Fill in the values. Keep every `{placeholder}` exactly. Keys like `cut|Width` carry a context before `|`;
   translate only the meaning after it. Use the words of your country's workshops, short and plain: the panel is
   narrow. Leave a value empty when unsure: it stays English.
3. Merge it: `python tools/i18n_kit.py merge de de.todo.json` writes `mobilya/translations/de.json` (sorted; the old
   file is kept as `de.json.bak`). Wrong placeholders and texts that no longer exist are refused with the reason.
4. Restart FreeCAD: **Language…** lists every catalogue present, with how much of it is translated. If your language
   is not in `NAMES` of `mobilya/i18n.py` (its own name and FreeCAD's English name for it), add it there.
5. `python tools/i18n_kit.py coverage` shows every language: translated, missing, stale and placeholder mistakes
   (`--strict` fails on stale keys or placeholder mistakes). `pytest tests/test_i18n.py` checks the Turkish one.

The lessons (`mobilya/services/lesson_book.py`) and the picture tips (`mobilya/ui/tips.py`) are translated the same
way; their drawings carry only numbers. File names, DXF layers and CSV headers stay English, because machines and
other programs read them.

## Contributor agreement

Freeniture is released under **GPL-3.0-or-later** ([LICENSE](LICENSE), with the terms on its name in
[NOTICE.md](NOTICE.md)). To let the project also offer a
commercial licence later, which would fund the department and student scholarships, contributors
will be asked to sign a short contributor licence agreement before their first change is merged.
Under that agreement you keep your copyright and your contribution stays available under the GPL.
The agreement text will be published before the first outside change is merged.
