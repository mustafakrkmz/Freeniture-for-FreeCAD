"""Run Freeniture commands without FreeCAD's window, in FreeCADCmd (batch production, a local assistant).

    freecadcmd tools/mobilya_headless.py --pass jobs.json [-- --dry-run --out report.json]
    freecadcmd tools/mobilya_headless.py --pass --catalogue commands.json
    freecadcmd tools/mobilya_headless.py --pass --stdio [-- --allow-model --allow-export]

FreeCAD (1.0) passes only the one value after ``--pass`` through; further options go after ``--``, or FreeCAD refuses
them as its own.

A batch file is described in ``mobilya/api/runner.py`` and docs/API.md; the JSON-lines adapter
(``--stdio``) in ``mobilya/api/stdio.py``. Nothing listens on the network. The report is printed as
JSON; the exit code is 0 when every step succeeded.
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main(argv: list[str]) -> int:
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    arguments = argv[argv.index("--pass") + 1:] if "--pass" in argv else argv[1:]
    from mobilya import i18n
    i18n.set_language(i18n.detect_language())
    if "--stdio" in arguments:
        from mobilya.api import Session
        from mobilya.api.stdio import Permissions, serve
        serve(Session.freecad(document=None),
              Permissions("--allow-model" in arguments, "--allow-export" in arguments))
        return 0
    if "--catalogue" in arguments:
        from mobilya.api.runner import write_catalogue
        position = arguments.index("--catalogue")
        target = arguments[position + 1] if position + 1 < len(arguments) else "commands.json"
        print(write_catalogue(Path(target).resolve()))
        return 0
    from mobilya.api.runner import main as batch
    return batch(arguments)


if "FreeCAD" in sys.modules:
    code = 1
    try:
        code = main(sys.argv)
    except BaseException:  # noqa: BLE001 - report, then leave with an error code
        import traceback
        traceback.print_exc()
    finally:
        sys.stdout.flush()
        sys.stderr.flush()
        # Leave at once: no window to wait for, and nothing of FreeCADCmd's own state is saved on the way out.
        os._exit(code)
elif __name__ == "__main__":
    print(__doc__)
    sys.exit(2)
