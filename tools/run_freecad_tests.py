"""Run the test suite inside a real FreeCAD GUI, in a throw-away profile.

    python tools/run_freecad_tests.py                 # integration tests (real FreeCAD model + workbench)
    python tools/run_freecad_tests.py --suite all     # every test, under FreeCAD's own Python and Qt
    python tools/run_freecad_tests.py -- -k drilling  # extra pytest arguments after "--"

Your own FreeCAD settings, add-ons and files are never touched: FreeCAD starts with a fresh
profile in a temporary folder and the add-on is linked into that profile only. pytest is copied
from the Python running this script (``pip install pytest`` there first).
"""
import argparse
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PURE_PACKAGES = ("pytest", "_pytest", "pluggy", "iniconfig", "packaging", "colorama", "pygments", "py.py")


# --------------------------------------------------------------------------- outside FreeCAD
def find_freecad(explicit: str | None) -> Path:
    candidates = [explicit, os.environ.get("FREECAD_EXE")]
    if os.name == "nt":
        for base in (os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("LOCALAPPDATA", "")):
            candidates += sorted(map(str, Path(base).glob("FreeCAD*/bin/freecad.exe")), reverse=True)
    else:
        candidates += [shutil.which("freecad"), shutil.which("FreeCAD")]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return Path(candidate)
    raise SystemExit("FreeCAD was not found; pass --freecad <path to freecad.exe> or set FREECAD_EXE.")


MARK = Path(__file__).name   # every test instance is started with this script as its argument
SLOTS = 2                    # test instances at once (each has its own profile, so they never meet)


def freecad_command_lines() -> list[str]:
    """The command line of every running FreeCAD."""
    if os.name != "nt":
        found = subprocess.run(["pgrep", "-a", "-i", "freecad"], capture_output=True, text=True).stdout
        return [line for line in found.splitlines() if line.strip()]
    query = ("Get-CimInstance Win32_Process -Filter \"Name='freecad.exe'\" | "
             "ForEach-Object { 'FC:' + $_.CommandLine }")
    found = subprocess.run(["powershell", "-NoProfile", "-Command", query],
                           capture_output=True, text=True).stdout
    lines = [line[3:] for line in found.splitlines() if line.startswith("FC:")]
    if lines or found.strip():
        return lines
    listing = subprocess.run(["tasklist", "/FI", "IMAGENAME eq freecad.exe", "/NH"],
                             capture_output=True, text=True).stdout
    return ["freecad.exe"] if "freecad.exe" in listing.lower() else []


def freecad_is_running() -> bool:
    """True when the user's own FreeCAD is open; test instances of this script do not count."""
    return any(MARK not in line for line in freecad_command_lines())


class Slot:
    """One of ``SLOTS`` lock files in the temp folder: a further run waits for a free one."""

    def __init__(self) -> None:
        self.handle = None

    def __enter__(self) -> "Slot":
        # one folder for every caller: shells started by tools may point TEMP somewhere of their own
        local = os.environ.get("LOCALAPPDATA")
        folder = Path(local) / "Temp" if local and (Path(local) / "Temp").is_dir() else Path(tempfile.gettempdir())
        waited = False
        while True:
            for number in range(SLOTS):
                handle = open(folder / f"mobilya-test-slot-{number}.lock", "a+")
                try:
                    if os.name == "nt":
                        import msvcrt
                        handle.seek(0)
                        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                    else:
                        import fcntl
                        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except OSError:
                    handle.close()
                    continue
                self.handle = handle
                return self
            if not waited:
                print(f"{SLOTS} test runs are already going; waiting for one to finish ...", flush=True)
                waited = True
            time.sleep(15)

    def __exit__(self, *exc) -> None:
        self.handle.close()   # closing the file releases the lock (also when the process dies)


def copy_pytest(target: Path) -> None:
    spec = importlib.util.find_spec("pytest")
    if spec is None or not spec.origin:
        raise SystemExit("pytest is not installed for this Python; run: python -m pip install pytest")
    site = Path(spec.origin).parents[1]
    target.mkdir(parents=True, exist_ok=True)
    for name in PURE_PACKAGES:
        source = site / name
        if source.is_dir():
            shutil.copytree(source, target / name, ignore=shutil.ignore_patterns("__pycache__"))
        elif source.is_file():
            shutil.copy2(source, target / name)


def link_addon(mod_dir: Path) -> None:
    mod_dir.mkdir(parents=True, exist_ok=True)
    link = mod_dir / "Freeniture"
    if os.name == "nt":  # a junction needs no administrator rights
        subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(ROOT)], check=True, capture_output=True)
    else:
        link.symlink_to(ROOT, target_is_directory=True)


def launch(args: argparse.Namespace) -> int:
    if freecad_is_running() and not args.allow_running:
        raise SystemExit("FreeCAD is open. Close it first (or pass --allow-running; your session is not touched).")
    freecad = find_freecad(args.freecad)
    with Slot():
        if freecad_is_running() and not args.allow_running:   # opened while this run waited
            raise SystemExit("FreeCAD is open. Close it first (or pass --allow-running; your session is not touched).")
        return run(freecad, args)


def run(freecad: Path, args: argparse.Namespace) -> int:
    profile = Path(tempfile.mkdtemp(prefix="mobilya-test-"))
    folders = {name: profile / name for name in ("home", "data", "config", "temp", "output", "pylib")}
    for name, folder in folders.items():
        if name != "pylib":
            folder.mkdir()
    copy_pytest(folders["pylib"])
    link_addon(folders["data"] / "Mod")
    result = profile / "result.json"
    env = dict(os.environ,
               FREECAD_USER_HOME=str(folders["home"]), FREECAD_USER_DATA=str(folders["data"]),
               FREECAD_USER_CONFIG=str(folders["config"]), FREECAD_USER_TEMP=str(folders["temp"]),
               MOBILYA_OUTPUT_DIR=str(folders["output"]), MOBILYA_TEST_PYLIB=str(folders["pylib"]),
               MOBILYA_TEST_RESULT=str(result), MOBILYA_TEST_SUITE=args.suite,
               MOBILYA_TEST_ARGS=json.dumps(args.pytest_args))
    env.pop("QT_QPA_PLATFORM", None)
    print(f"FreeCAD: {freecad}\nProfile: {profile}", flush=True)
    started = time.monotonic()
    process = subprocess.Popen([str(freecad), str(Path(__file__).resolve())], env=env)
    try:
        process.wait(timeout=args.timeout)
    except subprocess.TimeoutExpired:
        process.kill()
        print(f"FreeCAD did not finish within {args.timeout} s.")
    log = profile / "pytest.log"
    if log.is_file():
        text = log.read_text(encoding="utf-8", errors="replace")
        encoding = sys.stdout.encoding or "utf-8"   # a Turkish Windows console cannot show every sign (✓)
        print(text.encode(encoding, errors="replace").decode(encoding, errors="replace"))
    if not result.is_file():
        print("No result was written; FreeCAD may have failed to load the add-on.")
        return 2
    code = json.loads(result.read_text(encoding="utf-8"))["exit_code"]
    print(f"pytest exit code {code} after {time.monotonic() - started:.0f} s")
    if args.keep_profile:
        print(f"Profile kept: {profile}")
    else:
        link = folders["data"] / "Mod" / "Freeniture"
        link.rmdir() if os.name == "nt" else link.unlink()  # remove the link first, never the add-on itself
        shutil.rmtree(profile, ignore_errors=True)
    return code


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--freecad", help="path to freecad.exe (default: search the usual places)")
    parser.add_argument("--suite", choices=("integration", "all"), default="integration")
    parser.add_argument("--timeout", type=int, default=1800, help="seconds before FreeCAD is stopped")
    parser.add_argument("--keep-profile", action="store_true", help="keep the temporary FreeCAD profile")
    parser.add_argument("--allow-running", action="store_true", help="start even if another FreeCAD is open")
    parser.add_argument("pytest_args", nargs="*", help="extra pytest arguments (after --)")
    return launch(parser.parse_args())


# --------------------------------------------------------------------------- inside FreeCAD
def run_inside() -> None:
    import contextlib
    import FreeCAD
    sys.path[:0] = [os.environ["MOBILYA_TEST_PYLIB"], str(ROOT)]
    from mobilya.ui.qt import QTimer  # FreeCAD's own Qt binding (PySide2 or PySide6)
    result = Path(os.environ["MOBILYA_TEST_RESULT"])
    log = result.with_name("pytest.log")

    def run() -> None:
        code = 3
        try:
            import pytest
            FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Mobilya").SetString("Language", "tr")
            extra = json.loads(os.environ.get("MOBILYA_TEST_ARGS", "[]"))
            # Test files or folders given after "--" are run instead of the whole tests folder.
            chosen = [a for a in extra if not a.startswith("-") and (ROOT / a.split("::")[0]).exists()]
            arguments = ([] if chosen else [str(ROOT / "tests")]) + [
                "--rootdir", str(ROOT), "-p", "no:cacheprovider",
                "-p", "no:faulthandler", "--capture=sys", "-o", "addopts=", "-rfE", "-v"]
            if os.environ.get("MOBILYA_TEST_SUITE") != "all":
                arguments += ["-m", "integration"]
            arguments += [str(ROOT / a) if a in chosen else a for a in extra]
            with log.open("w", encoding="utf-8") as stream, contextlib.redirect_stdout(stream), \
                    contextlib.redirect_stderr(stream):
                print(f"FreeCAD {'.'.join(FreeCAD.Version()[:3])} · Python {sys.version.split()[0]}")
                code = int(pytest.main(arguments))
        except BaseException as exc:  # noqa: BLE001 - always report back to the launcher
            with log.open("a", encoding="utf-8") as stream:
                import traceback
                traceback.print_exception(exc, file=stream)
        finally:
            result.write_text(json.dumps({"exit_code": code}), encoding="utf-8")
            for name in list(FreeCAD.listDocuments()):
                FreeCAD.closeDocument(name)
            os._exit(0)

    QTimer.singleShot(1500, run)  # start once FreeCAD's event loop runs


if "FreeCAD" in sys.modules and os.environ.get("MOBILYA_TEST_RESULT"):
    run_inside()
elif __name__ == "__main__":
    sys.exit(main())
