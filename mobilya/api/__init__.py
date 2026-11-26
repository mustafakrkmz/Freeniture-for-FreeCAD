"""Freeniture's command API: one validated, documented layer for the panel, scripts, batch jobs and assistants.

    from mobilya import api
    session = api.Session.freecad()                    # inside FreeCAD (GUI or FreeCADCmd)
    session.execute("cabinet_create", {"preset": "kitchen_base", "spec": {"width": 450}})
    session.execute("cabinet_create", {"preset": "kitchen_base"}, dry_run=True)   # preview only
    api.catalogue()                                    # every command with its JSON Schema

No free Python is ever executed: a command is a name from the catalogue and JSON arguments that are
checked against its schema and the domain's own rules. See docs/API.md.
"""
from .registry import EXPORT, MODEL, READ, ApiError, Command, catalogue, command, get, names
from .session import Session

__all__ = ["ApiError", "Command", "EXPORT", "MODEL", "READ", "Session", "catalogue", "command", "get", "names",
           "run_batch", "write_catalogue"]


def run_batch(steps, session=None, stop_on_error=True, dry_run=False):
    """Run batch steps; ``dry_run``: check only, on a throw-away copy of the project (see runner.run_batch)."""
    from .runner import run_batch as run
    return run(steps, session, stop_on_error, dry_run)


def write_catalogue(path):
    from .runner import write_catalogue as write
    return write(path)
