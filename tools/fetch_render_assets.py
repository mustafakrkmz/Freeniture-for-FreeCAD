"""Fetch the render's CC0 textures and HDRI from Poly Haven (https://polyhaven.com, CC0: no attribution required; the
authors are credited anyway) into mobilya/data/render. Run it again to refresh them; files already there are kept.

    python tools/fetch_render_assets.py

Only the 1K colour maps are taken (melamine and veneer have an even sheen: the roughness is set per look) and
one studio HDRI — a few MB in all. The scans are raw veneer: the darker woods are tinted in ``domain.render``.
"""
import json
from pathlib import Path
import sys
import urllib.request

ROOT = Path(__file__).resolve().parents[1] / "mobilya" / "data" / "render"
AGENT = {"User-Agent": "Freeniture-render-assets"}
TEXTURES = {                    # file name: (Poly Haven asset, maps)
    "oak": ("oak_veneer_01", ("Diffuse",)),
    "ash": ("ash_veneer", ("Diffuse",)),
    "grey_oak": ("grey_oak_veneer_02", ("Diffuse",)),
    "walnut": ("black_walnut_veneer_02", ("Diffuse",)),
    "cherry": ("cherry_veneer", ("Diffuse",)),
    "plywood": ("plywood", ("Diffuse",)),
    "osb": ("oriented_strand_board", ("Diffuse",)),
    "floor": ("laminate_floor_02", ("Diffuse",)),
}
HDRIS = {"studio": "photo_studio_01"}
SUFFIX = {"Diffuse": "", "Rough": "_rough"}


def _json(url: str) -> dict:
    with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=60) as reply:
        return json.load(reply)


def _get(url: str, target: Path) -> None:
    if target.exists():
        return
    with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=120) as reply:
        target.write_bytes(reply.read())
    print("  ", target.relative_to(ROOT), target.stat().st_size // 1024, "KB")


def main() -> int:
    (ROOT / "textures").mkdir(parents=True, exist_ok=True)
    (ROOT / "hdri").mkdir(parents=True, exist_ok=True)
    credits, sizes = [], {}
    for name, (asset, maps) in TEXTURES.items():
        files, info = _json(f"https://api.polyhaven.com/files/{asset}"), _json(f"https://api.polyhaven.com/info/{asset}")
        for kind in maps:
            _get(files[kind]["1k"]["jpg"]["url"], ROOT / "textures" / f"{name}{SUFFIX[kind]}.jpg")
        sizes[name] = [round(v) for v in info.get("dimensions", [1000, 1000])]     # mm the texture covers
        credits.append((name, asset, ", ".join(info.get("authors", {}))))
    for name, asset in HDRIS.items():
        files, info = _json(f"https://api.polyhaven.com/files/{asset}"), _json(f"https://api.polyhaven.com/info/{asset}")
        _get(files["hdri"]["1k"]["hdr"]["url"], ROOT / "hdri" / f"{name}.hdr")
        credits.append((name, asset, ", ".join(info.get("authors", {}))))
    (ROOT / "textures" / "sizes.json").write_text(json.dumps(sizes, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    lines = ["# Render assets", "", "All from [Poly Haven](https://polyhaven.com), released as CC0 (public domain; no "
             "attribution required). Credited with thanks.", "", "| File | Poly Haven asset | Author |", "|---|---|---|"]
    lines += [f"| {name} | [{asset}](https://polyhaven.com/a/{asset}) | {author} |" for name, asset, author in credits]
    (ROOT / "CREDITS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
