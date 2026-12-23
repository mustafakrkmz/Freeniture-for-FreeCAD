"""Every keyboard and mouse shortcut in one list (December 2026): the "Keyboard shortcuts" page of the settings.

The keys of the commands are read from the commands themselves (inside FreeCAD the key it really uses, so one changed
in Tools › Customize › Keyboard shows as changed); the others are the ones the panel, the 3D view and the drawing
sheets answer to.
"""
from mobilya.i18n import tr

# The commands with a key, by what they are for.
ANYWHERE = ("Mobilya_FindCommand",)
VIEW = ("Mobilya_XRay", "Mobilya_SmartXRay", "Mobilya_SelectThrough", "Mobilya_OpenClose", "Mobilya_ShowBands",
        "Mobilya_CabinetSize", "Mobilya_Tape")


def command_key(command) -> str:
    """The key FreeCAD uses for the command now; outside FreeCAD the one it comes with."""
    try:
        import FreeCADGui
        found = FreeCADGui.Command.get(command.name)
        if found is not None:
            return str(found.getShortcut() or "")
    except Exception:  # noqa: BLE001 - outside FreeCAD, or a FreeCAD without this call
        pass
    return command.accel


def spoken(key: str) -> str:
    """"X, R" is two keys one after the other: "X, then R"."""
    first, comma, second = key.partition(", ")
    return tr("{first}, then {second}", first=first, second=second) if comma else key


def groups() -> list[tuple[str, list[tuple[str, str]]]]:
    """[(where, [(what it does, the keys)])] in the interface language; a command whose key was taken off is left
    out."""
    from mobilya.ui import commands
    by_name = {command.name: command for command in commands.COMMANDS}

    def of(names: tuple) -> list[tuple[str, str]]:
        return [(tr(by_name[name].text), spoken(key)) for name in names if (key := command_key(by_name[name]))]
    return [
        (tr("Everywhere"), of(ANYWHERE) + [
            (tr("Undo the last change"), "Ctrl+Z"),
            (tr("Redo"), "Ctrl+Y"),
        ]),
        (tr("In the panel on the left"), [
            (tr("Press Add cabinet or Apply changes"), "Ctrl+Enter"),
            (tr("Open step 1 … 9 of the form"), "Alt+1 … Alt+9"),
            (tr("The picture tip of the field with the cursor"), "Ctrl+F1"),
            (tr("Confirm a typed number"), "Enter"),
            (tr("Next field"), "Tab"),
        ]),
        (tr("In the 3D view"), of(VIEW) + [
            (tr("Choose several parts"), tr("Ctrl+click")),
            (tr("Select the part behind; again: the next one back"), tr("Shift+click")),
            (tr("End the tape measure"), tr("Esc or right click")),
        ]),
        (tr("On the drawing sheets"), [
            (tr("Move the chosen views by 1 mm"), tr("Arrow keys")),
            (tr("Move them by 10 mm"), tr("Shift+arrow keys")),
            (tr("Choose several views"), tr("Ctrl+click")),
            (tr("Take the chosen views off the sheet"), "Delete"),
        ]),
    ]
