"""Command line of the API (pure Python; inside FreeCAD use tools/mobilya_headless.py):

    python -m mobilya.api --catalogue [commands.json]      # the machine-readable catalogue
    python -m mobilya.api --batch jobs.json [--dry-run]    # previews only without FreeCAD
    python -m mobilya.api --stdio [--allow-model] [--allow-export]   # JSON lines on stdin/stdout
"""
import json
import sys


def main(arguments: list[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if arguments is None else arguments)
    if arguments[:1] == ["--catalogue"]:
        from .runner import print_json, write_catalogue
        from .registry import catalogue
        if len(arguments) > 1:
            print(write_catalogue(arguments[1]))
        else:
            listing = catalogue()
            print_json(listing, json.dumps(listing, ensure_ascii=False, indent=1))
        return 0
    if arguments[:1] == ["--batch"]:
        from .runner import main as batch
        return batch(arguments[1:])
    if arguments[:1] == ["--stdio"]:
        from .stdio import Permissions, serve
        serve(permissions=Permissions("--allow-model" in arguments, "--allow-export" in arguments))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
