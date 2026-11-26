"""Build Freeniture's decor list (``mobilya/data/decors.json``) from a folder of makers' decor catalogues.

The folder holds one sub-folder per maker with a ``catalog.json`` (brand, decors: code, name, category, structure,
finish, dominant colour and the address of the decor photo on the maker's site). Only the list is written: brand,
series, code, name, finish, colour, whether it is a wood (grain) and the photo's address. No photo is copied: the
program fetches a photo from the maker's site the first time the decor is used (``mobilya.services.decors``).

    python tools/import_decor_catalog.py <catalog folder> [--out mobilya/data/decors.json]
"""
import argparse
from datetime import date
import json
from pathlib import Path
import re
import sys
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "mobilya" / "data" / "decors.json"
FORMAT = "freeniture-decors"
# The makers' short names as a workshop says them (the material names start with them).
SHORT = {"Kastamonu Entegre": "Kastamonu", "Yıldız Entegre": "Yıldız", "AGT": "AGT", "Starwood": "Starwood"}
WOOD = re.compile(r"ahşap|ahsap|meşe|mese|ceviz|kayın|kayin|akçaağaç|akcaagac|karaağaç|karaagac|\btik\b|sedir|çam\b|"
                  r"bambu|venge|wenge|zebrano|maun|teak|oak|walnut|wood|elm|pine|ash\b|dişbudak|kestane|kiraz|armut|"
                  r"gürgen|ihlamur|okaliptus|palisander|abanoz|naturel|rustik|sonoma|halifax|kanyon|kumsal ahşap",
                  re.IGNORECASE)


def clean(text: str) -> str:
    """One way to write a name: the composed form, without the stray dot a lower-cased "İ" leaves ("Ari̇s" → "Aris"),
    single spaces."""
    text = unicodedata.normalize("NFC", str(text or "")).replace("̇", "")
    return " ".join(text.split())


def tr_title(text: str) -> str:
    """A name written all in capitals, as the maker's sign says it ("SAFİR MEŞE", "KIRMIZI") → "Safir Meşe",
    "Kırmızı": Turkish small letters (I → ı, İ → i)."""
    def word(w: str) -> str:
        return w[:1] + w[1:].replace("I", "ı").replace("İ", "i").lower()
    return " ".join(word(w) for w in clean(text).split())


def _slug(text: str) -> str:
    folded = unicodedata.normalize("NFKD", clean(text).casefold())
    folded = "".join(c for c in folded if not unicodedata.combining(c)).replace("ı", "i")
    return re.sub(r"[^a-z0-9]+", "-", folded).strip("-")


def _series(decor: dict) -> str:
    """The maker's product line: AGT's structure (Trendy, Supramat, 3P), else the category (Evogloss, MDFLam…)."""
    structure, category = clean(decor.get("structure", "")), clean(decor.get("category", ""))
    if structure and structure.casefold() not in ("mdf lam",) and category.startswith("Dekoratif"):
        return structure
    return {"MDFLam": "MDF Lam", "Mdf Lam": "MDF Lam", "MDFLam / Suntalam": "MDF Lam / Suntalam"}.get(category,
                                                                                                      category)


def _code(decor: dict, name: str) -> str:
    code = clean(decor.get("code", ""))
    return "" if not code or _slug(code).replace("-", "") == _slug(name).replace("-", "") else code   # a slug, not a code


def read_folder(folder: Path) -> dict:
    brands, decors, seen = [], [], set()
    for path in sorted(folder.glob("*/catalog.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        brand = clean(data.get("brand", path.parent.name))
        short = SHORT.get(brand, brand)
        brands.append({"name": brand, "short": short, "site": data.get("source_url", ""),
                       "fetched": data.get("fetched_at", "")})
        for item in data.get("decors", []):
            raw = clean(item.get("name", ""))
            name = tr_title(raw) if raw.isupper() else raw
            url = next((image.get("source_url", "") for image in item.get("images", [])
                        if image.get("role") == "swatch" and image.get("source_url")), "")
            colour = str(item.get("dominant_hex", "")).lower()
            if not name or not re.fullmatch(r"#[0-9a-f]{6}", colour):
                continue
            series, code = _series(item), _code(item, name)
            key = f"{_slug(short)}:{_slug(series)}:{_slug(code or name)}"
            if key in seen:
                continue
            seen.add(key)
            words = " ".join((name, series, clean(item.get("category", "")), str(item.get("finish", ""))))
            decors.append({"key": key, "brand": brand, "series": series, "code": code, "name": name,
                           "finish": clean(item.get("finish", "")), "hex": colour, "grain": bool(WOOD.search(words)),
                           "url": url})
    return {"format": FORMAT, "version": 1, "made": date.today().isoformat(), "brands": brands, "decors": decors}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)
    data = read_folder(args.folder)
    args.out.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{len(data['decors'])} decors of {len(data['brands'])} makers written to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
