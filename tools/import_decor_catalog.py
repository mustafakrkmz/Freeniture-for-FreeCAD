"""Build Freeniture's colour list (``mobilya/data/decors.json``) from a folder of makers' decor catalogues.

The folder holds one sub-folder per maker with a ``catalog.json`` (brand, decors: code, name, category, structure,
finish, dominant colour and the address of the decor photo on the maker's site). ``read_folder`` reads the makers'
decors; ``colour_list`` (December 2026) turns them into what ships: colours by name only, without the makers' names
or decor codes. A colour several makers have is one entry with one colour (#rrggbb and its RGB: the makers' shade
nearest the middle of theirs, a shade far off the others left out); it comes in board types (MDF Lam, Suntalam,
Parlak Panel, Mat Panel, Akrilik Panel) and each type is a material ("MDF Lam Antrasit"). The makers' old material
names ("Kastamonu MDF Lam D143 Antrasit") are kept as the names it was known by (``was``), so a project, a stock
piece or a price of an older version still finds its board; the makers' decors a board type is (``makers``) are
the supplier's names a sheet order shows. No photo is copied: the program fetches a photo from
the maker's site the first time the colour is used (``mobilya.services.decors``).

    python tools/import_decor_catalog.py <catalog folder> [--out mobilya/data/decors.json]
    python tools/import_decor_catalog.py --from-list <a version 1 decors.json> [--out …]
"""
import argparse
from collections import Counter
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


# ------------------------------------------------------------------------- December 2026: colours, no makers
FAR = 90.0                  # a maker's shade this far (RGB) from the middle of three or more is left out
TYPE_ORDER = ("MDF Lam", "Suntalam", "Parlak Panel", "Mat Panel", "Akrilik Panel")
_CODE = re.compile(r"^(?:acr|ea)\s*\d+\s+", re.IGNORECASE)          # "Acr 014 Antrasit" → "Antrasit"
_NOTE = re.compile(r"\s*\((?:pigmentli|rgs|emb)\)$", re.IGNORECASE)  # "Kutup Beyaz (Pigmentli)" → "Kutup Beyaz"


def old_name(decor: dict) -> str:
    """The material name a decor had up to November 2026: "Kastamonu MDF Lam D143 Antrasit"."""
    kind = f"{SHORT.get(decor['brand'], decor['brand'])} {decor['series']}".strip()
    return " ".join(bit for bit in (kind, decor.get("code", ""), decor["name"]) if bit)


def colour_name(name: str) -> str:
    return clean(_NOTE.sub("", _CODE.sub("", clean(name))))


def board_types(series: str, finish: str) -> tuple[str, ...]:
    """The board types a maker's line is (its name left out): lam boards, gloss, matt and acrylic panels."""
    line = clean(series).casefold()
    if line == "mdf lam / suntalam":
        return ("MDF Lam", "Suntalam")
    if line == "mdf lam":
        return ("MDF Lam",)
    if line in ("glossmax", "glossmax pro", "evogloss") or (line == "trendy" and finish == "parlak"):
        return ("Parlak Panel",)
    if line in ("trendy", "supramat", "mattplus", "3p"):
        return ("Mat Panel",)
    if "akrilik" in line or line == "levha":
        return ("Akrilik Panel",)
    return ("Suntalam",)                        # the melamine-faced particleboard lines


def _rgb(hex_colour: str) -> tuple[int, int, int]:
    return tuple(int(hex_colour[i:i + 2], 16) for i in (1, 3, 5))


def _distance(a: tuple, b: tuple) -> float:
    return sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5


def middle_shade(shades: list[str]) -> str:
    """One colour of the makers' shades of a name: with three or more, the ones far from the middle (the median of
    each channel) are left out; of the rest, the shade nearest all the others (the first when two are as near)."""
    values = [_rgb(h) for h in shades]
    if len(values) >= 3:
        middle = tuple(sorted(v[i] for v in values)[len(values) // 2] for i in range(3))
        values = [v for v in values if _distance(v, middle) <= FAR] or values
    best = min(range(len(values)), key=lambda i: (sum(_distance(values[i], v) for v in values), i))
    return "#%02x%02x%02x" % values[best]


def colour_list(decors: list[dict], made: str = "") -> dict:
    """The makers' decors (``read_folder``) as the colours that ship, each name once (see the module's text)."""
    groups: dict[str, list[dict]] = {}
    for decor in decors:
        name = colour_name(decor["name"])
        if name:
            groups.setdefault(name.casefold(), []).append({**decor, "colour": name})
    colours = []
    for found in groups.values():
        name = Counter(d["colour"] for d in found).most_common(1)[0][0]
        shade = middle_shade([d["hex"] for d in found])
        boards: dict[str, dict] = {}
        for decor in found:
            for index, kind in enumerate(board_types(decor["series"], decor.get("finish", ""))):
                board = boards.setdefault(kind, {"decors": [], "was": []})
                board["decors"].append(decor)
                if index == 0:                  # an old name goes to the decor's first type
                    board["was"].append(old_name(decor))
        entries = []
        for kind in sorted(boards, key=lambda k: TYPE_ORDER.index(k) if k in TYPE_ORDER else len(TYPE_ORDER)):
            board = boards[kind]
            nearest = min(board["decors"], key=lambda d: _distance(_rgb(d["hex"]), _rgb(shade)))
            entry = {"type": kind, "finish": nearest.get("finish", ""),
                     "grain": any(d["grain"] for d in board["decors"]), "key": nearest["key"],
                     "url": nearest.get("url", "")}
            if board["was"]:
                entry["was"] = sorted(set(board["was"]), key=str.casefold)
            # the makers' decors the board is: the supplier's names, for the sheet order (cut list, saw plan)
            entry["makers"] = sorted({old_name(d) for d in board["decors"]}, key=str.casefold)
            entries.append(entry)
        grain = sum(1 for d in found if d["grain"]) * 2 > len(found)
        colours.append({"name": name, "hex": shade, "rgb": list(_rgb(shade)), "grain": grain, "boards": entries})
    colours.sort(key=lambda c: c["name"].casefold())
    return {"format": FORMAT, "version": 2, "made": made or date.today().isoformat(), "colours": colours}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder", type=Path, nargs="?")
    parser.add_argument("--from-list", type=Path, help="a version 1 decors.json (the makers' decors)")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)
    if args.from_list is not None:
        decors = json.loads(args.from_list.read_text(encoding="utf-8"))["decors"]
    elif args.folder is not None:
        decors = read_folder(args.folder)["decors"]
    else:
        parser.error("give a catalogue folder or --from-list")
    data = colour_list(decors)
    args.out.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    count = sum(len(c["boards"]) for c in data["colours"])
    print(f"{len(data['colours'])} colours ({count} materials) from {len(decors)} decors written to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
