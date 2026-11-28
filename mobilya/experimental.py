"""Experimental features (November 2026): solid-wood furniture and bound parts (the furniture canvas was taken
out of the program the same month).

They are planned for later versions and hidden unless the user shows them (⚙ › Hidden menus). Hidden means: no type
button in the panel, no menu or toolbar entry, no lesson, and the assistant is refused their commands. Nothing is
taken out of the program: a project that already holds such pieces opens and keeps them, and a piece of it picked in
the 3D view still opens its page. The choice is FreeCAD's preference (read by the menus before the panel exists);
outside FreeCAD it lives for the session.
"""
PARAM_PATH = "User parameter:BaseApp/Preferences/Mod/Mobilya"
PARAM = "ExperimentalFeatures"
# The panel's furniture types, the commands of the assistant (by the start of their names), the FreeCAD commands
# and the lessons that belong to them.
MODES = ("solid", "bound")
COMMAND_PREFIXES = ("solid_", "bound_", "face_box_")
FREECAD_COMMANDS = ()
LESSONS = ("solid_table", "bound_niche", "own_template")

_session = {"on": False}


def _params():
    try:
        import FreeCAD
    except ImportError:
        return None
    return FreeCAD.ParamGet(PARAM_PATH)


def enabled() -> bool:
    """True when the experimental features are shown."""
    params = _params()
    return bool(params.GetBool(PARAM, False)) if params is not None else _session["on"]


def set_enabled(on: bool) -> None:
    params = _params()
    if params is not None:
        params.SetBool(PARAM, bool(on))
    _session["on"] = bool(on)


def command_hidden(name: str) -> bool:
    """An assistant's command that belongs to the hidden features."""
    return not enabled() and str(name).startswith(COMMAND_PREFIXES)
