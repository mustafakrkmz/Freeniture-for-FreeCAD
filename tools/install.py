"""Install Freeniture into FreeCAD from this folder (for testers and developers).

    python tools/install.py               # link this folder into FreeCAD's Mod folder (asks first)
    python tools/install.py --uninstall   # remove only that link
    python tools/install.py --mod-dir D   # use another Mod folder (e.g. FreeCAD 1.1: ...\\FreeCAD\\v1-1\\Mod)

A link (a junction on Windows) is used instead of a copy, so FreeCAD always runs the files in
this folder. Nothing else in your FreeCAD profile changes. Restart FreeCAD afterwards and pick
"Freeniture" in the workbench list. Released versions install through FreeCAD's Addon Manager.
"""
import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = "Freeniture"
OLD_NAME = "Mobilya"                        # the program's name until October 2026


def default_mod_dir() -> Path:
    if os.name == "nt":
        return Path(os.environ["APPDATA"]) / "FreeCAD" / "Mod"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "FreeCAD" / "Mod"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "FreeCAD" / "Mod"


def is_link(path: Path) -> bool:
    return path.is_symlink() or (os.name == "nt" and path.is_dir() and path.resolve() != path.absolute())


def confirm(question: str, assume_yes: bool) -> bool:
    if assume_yes:
        return True
    return input(f"{question} [e/H] [y/N] ").strip().lower() in ("y", "yes", "e", "evet")


def install(mod_dir: Path, assume_yes: bool) -> int:
    target = mod_dir / NAME
    old = mod_dir / OLD_NAME
    if is_link(old) and old.resolve() == ROOT and not (target.exists() or target.is_symlink()):
        # Installed under the old name: the link is renamed, so FreeCAD does not load the workbench twice.
        if not confirm(f"Eski adla kurulu; bağlantının adı değiştirilsin mi? / Installed under the old name; rename "
                       f"the link?
  {old} -> {target}
", assume_yes):
            print("Vazgeçildi / Cancelled.")
            return 1
        old.rename(target)
        print(f"Kuruldu. FreeCAD'i yeniden başlatıp listeden '{NAME}' seçin.
"
              f"Installed. Restart FreeCAD and choose '{NAME}' in the workbench list.")
        return 0
    if target.exists() or target.is_symlink():
        if is_link(target) and target.resolve() == ROOT:
            print(f"Zaten kurulu / Already installed: {target} -> {ROOT}")
            return 0
        print(f"{target} zaten var ve bu klasöre bağlı değil; hiçbir şey değiştirilmedi.\n"
              f"{target} already exists and is not a link to this folder; nothing was changed.")
        return 1
    if not confirm(f"Freeniture FreeCAD'e bağlansın mı? / Link Freeniture into FreeCAD?\n"
                   f"  {target} -> {ROOT}\n", assume_yes):
        print("Vazgeçildi / Cancelled.")
        return 1
    mod_dir.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        subprocess.run(["cmd", "/c", "mklink", "/J", str(target), str(ROOT)], check=True, capture_output=True)
    else:
        target.symlink_to(ROOT, target_is_directory=True)
    print(f"Kuruldu. FreeCAD'i yeniden başlatıp listeden '{NAME}' seçin.\n"
          f"Installed. Restart FreeCAD and choose '{NAME}' in the workbench list.")
    return 0


def uninstall(mod_dir: Path, assume_yes: bool) -> int:
    target = mod_dir / NAME
    if not is_link(target) and is_link(mod_dir / OLD_NAME):
        target = mod_dir / OLD_NAME                             # installed under the old name
    if not is_link(target):
        print(f"{target} konumunda Freeniture bağlantısı yok; hiçbir şey değiştirilmedi.\n"
              f"No Freeniture link at {target}; nothing was changed.")
        return 1
    if not confirm(f"Bağlantı kaldırılsın mı? (bu klasör silinmez) / Remove the link? (this folder is kept)\n"
                   f"  {target}\n", assume_yes):
        print("Vazgeçildi / Cancelled.")
        return 1
    target.rmdir() if os.name == "nt" else target.unlink()  # removes the link only
    print("Kaldırıldı / Removed.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mod-dir", type=Path, default=None, help="FreeCAD's Mod folder")
    parser.add_argument("--uninstall", action="store_true")
    parser.add_argument("--yes", action="store_true", help="do not ask")
    args = parser.parse_args()
    mod_dir = args.mod_dir or default_mod_dir()
    return (uninstall if args.uninstall else install)(mod_dir, args.yes)


if __name__ == "__main__":
    sys.exit(main())
