"""Tools for translators: what is left to translate, how far each language is, and merging a finished part.

    python tools/i18n_kit.py coverage                   # every catalogue: translated, missing, stale, wrong {fields}
    python tools/i18n_kit.py template de                # the untranslated texts of German -> de.todo.json
    python tools/i18n_kit.py template de --all          # every text (a new language), English as the hint
    python tools/i18n_kit.py merge de de.todo.json      # the filled-in values into mobilya/translations/de.json

A template is a JSON object: the English source text as the key (never change it) and "" as the value; fill in the
values and merge it. Empty values are skipped, so a template can be merged half done. Every {placeholder} must stay
exactly as in English; "context|Text" keys carry a context before "|" — translate only the meaning after it.
Merging never overwrites silently: the old catalogue is kept as <code>.json.bak. No machine translation is done
here; see CONTRIBUTING.md ("Translate").
"""
import argparse
import json
import re
import string
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
CATALOGUES = ROOT / "mobilya" / "translations"
UNIVERSAL = {"X", "Y", "Ø"}            # read the same in every language


def placeholders(text: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


def keys() -> set[str]:
    from mobilya.translations.keys import all_keys
    return all_keys() - UNIVERSAL


def catalogue(code: str) -> dict[str, str]:
    path = CATALOGUES / f"{code}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def languages() -> list[str]:
    return sorted(path.stem for path in CATALOGUES.glob("*.json")
                  if re.fullmatch(r"[a-z]{2,3}(-[A-Za-z]{2,4})?", path.stem))


def report(code: str, wanted: set[str] | None = None) -> dict:
    """Coverage of one language: counts, missing keys, stale keys and placeholder mistakes."""
    wanted = keys() if wanted is None else wanted
    found = catalogue(code)
    translated = {key for key in wanted if found.get(key)}
    wrong = sorted(key for key, value in found.items() if value and placeholders(key) != placeholders(value))
    return {"language": code, "total": len(wanted), "translated": len(translated),
            "percent": round(100.0 * len(translated) / len(wanted), 1) if wanted else 100.0,
            "missing": sorted(wanted - translated), "stale": sorted(set(found) - wanted), "placeholders": wrong}


def write_json(path: Path, data: dict[str, str]) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def template(code: str, everything: bool = False) -> dict[str, str]:
    """The texts still to translate (or all of them) with empty values."""
    wanted = keys()
    found = catalogue(code)
    return {key: "" for key in sorted(wanted) if everything or not found.get(key)}


def merge(code: str, filled: dict[str, str]) -> tuple[int, list[str]]:
    """Add the filled-in values to the catalogue; returns (added or changed, refused keys with the reason)."""
    if not isinstance(filled, dict):
        raise ValueError("a template is a JSON object of English text -> translation")
    wanted = keys()
    found = catalogue(code)
    refused, changed = [], 0
    for key, value in filled.items():
        if not isinstance(value, str) or not value.strip():
            continue
        if key not in wanted:
            refused.append(f"{key!r}: not a Freeniture text (changed or removed in English?)")
        elif placeholders(key) != placeholders(value):
            refused.append(f"{key!r}: keep the placeholders {sorted(placeholders(key))}")
        elif found.get(key) != value:
            found[key] = value
            changed += 1
    if changed:
        path = CATALOGUES / f"{code}.json"
        if path.is_file():
            backup = path.with_name(path.name + ".bak")
            backup.write_bytes(path.read_bytes())
        write_json(path, found)
    return changed, refused


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    cover = commands.add_parser("coverage", help="how far every language is")
    cover.add_argument("--json", action="store_true", help="the full report as JSON")
    cover.add_argument("--strict", action="store_true", help="exit 1 on stale keys or placeholder mistakes")
    make = commands.add_parser("template", help="the texts still to translate, as a JSON template")
    make.add_argument("code", help="language code, e.g. de, fr, pt-BR")
    make.add_argument("--all", action="store_true", help="every text, also the translated ones")
    make.add_argument("--out", type=Path, help="file to write (default <code>.todo.json here)")
    put = commands.add_parser("merge", help="add a filled-in template to the catalogue")
    put.add_argument("code")
    put.add_argument("file", type=Path)
    args = parser.parse_args(argv)
    if args.command == "coverage":
        wanted = keys()
        reports = [report(code, wanted) for code in languages()]
        if args.json:
            print(json.dumps(reports, ensure_ascii=False, indent=1))
        else:
            print(f"{len(wanted)} texts to translate")
            for item in reports:
                print(f"{item['language']:>6}: {item['translated']:>5} translated ({item['percent']:5.1f} %), "
                      f"{len(item['missing'])} missing, {len(item['stale'])} stale, "
                      f"{len(item['placeholders'])} placeholder mistakes")
        bad = any(item["stale"] or item["placeholders"] for item in reports)
        return 1 if args.strict and bad else 0
    if args.command == "template":
        if not re.fullmatch(r"[a-z]{2,3}(-[A-Za-z]{2,4})?", args.code) or args.code == "en":
            parser.error("a language code such as de, fr or pt-BR (English is the source)")
        data = template(args.code, args.all)
        out = args.out or Path(f"{args.code}.todo.json")
        if out.exists():
            parser.error(f"{out} exists; nothing was overwritten")
        write_json(out, data)
        print(f"{len(data)} texts written to {out}")
        return 0
    filled = json.loads(args.file.read_text(encoding="utf-8"))
    changed, refused = merge(args.code, filled)
    print(f"{changed} texts added or changed in {args.code}.json")
    for line in refused:
        print("refused:", line)
    return 1 if refused else 0


if __name__ == "__main__":
    raise SystemExit(main())
