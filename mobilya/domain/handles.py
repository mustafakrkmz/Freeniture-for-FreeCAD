"""Handles on doors and drawer fronts (November 2026): the models offered, their hole spacings, colours and 3D shapes.

Pure Python, shared with FreeCAD. A cabinet with handles (``Cabinet.handle_type`` bar or knob) gives its doors one model
of this catalogue (``handle_model``) and its drawer fronts the same or one of their own (``drawer_handles``). A model is
a bar handle (two screws, a hole spacing it is sold in) or a knob (one screw): the drilling stays two Ø5 holes or one,
what changes is what stands on them. ``shape`` gives a handle as simple solids (``fittings.Solid`` fields) in its own
frame: ``a`` along the line of its holes from the first hole, ``c`` across it in the face, ``d`` out of the face.

Sizes are common catalogue sizes; they are for the model, the drawings and the hardware list, the holes are what the
workshop drills.
"""
from dataclasses import dataclass

from mobilya.i18n import tr
from .legs import FINISHES, finish_name

HANDLE_KINDS = ("bar", "knob")
METAL = ("steel", "chrome", "black_metal", "gold", "copper", "anthracite")
WOOD = ("oak", "walnut", "beech", "black")
PAINTED = ("white", "black", "anthracite", "light_grey")


@dataclass(frozen=True)
class HandleModel:
    key: str
    name: str                       # English, translated when shown
    short: str                      # under its picture
    kind: str                       # bar | knob
    spacings: tuple[int, ...]       # bar: the hole spacings it is sold in (multiples of 32); knob: ()
    finishes: tuple[str, ...]       # the first is its usual colour (``legs.FINISHES``)
    note: str


BARS = (96, 128, 160, 192, 224, 256, 288, 320)
MODELS = {m.key: m for m in (
    HandleModel("rail", "Rail handle (round bar)", "Rail", "bar", BARS, METAL,
                "A round Ø12 bar on two posts, ends past the holes: the everyday kitchen handle."),
    HandleModel("bow", "Bow handle", "Bow", "bar", (64, 96, 128, 160, 192), METAL,
                "An arch from hole to hole, its ends tapering into the front: a soft, classic look."),
    HandleModel("square", "Square bar handle", "Square bar", "bar", BARS, METAL,
                "A square 12 mm bar on square posts: crisp and modern."),
    HandleModel("flat", "Flat bar handle", "Flat bar", "bar", BARS, ("black_metal", "steel", "gold", "copper"),
                "A 20 mm wide flat strip on thin posts, close to the front."),
    HandleModel("slim", "Long slim handle", "Long slim", "bar", (192, 256, 320, 448, 640, 896, 1216),
                ("black_metal", "steel", "gold"),
                "A thin Ø8 bar in long sizes: tall doors and wide drawers."),
    HandleModel("cup", "Cup pull", "Cup", "bar", (64, 96), ("black_metal", "steel", "copper", "gold"),
                "A shell the fingers pull from below: drawers of a country or workshop kitchen."),
    HandleModel("wood_bar", "Solid wood bar handle", "Wood bar", "bar", (128, 160, 192, 256), WOOD,
                "A solid wood bar on metal posts."),
    HandleModel("round", "Round knob", "Round knob", "knob", (), METAL + PAINTED[:1],
                "A Ø30 knob on a short stem."),
    HandleModel("square_knob", "Square knob", "Square knob", "knob", (), METAL,
                "A 28 mm square knob."),
    HandleModel("mushroom", "Mushroom knob", "Mushroom", "knob", (), METAL + ("white",),
                "A domed knob on a tapered stem."),
    HandleModel("t_knob", "T knob", "T knob", "knob", (), METAL,
                "A short bar on one screw, 50 mm wide."),
    HandleModel("ring", "Ring pull", "Ring", "knob", (), ("gold", "copper", "black_metal", "steel"),
                "A ring hanging from a round back plate."),
    HandleModel("wood_knob", "Wood knob", "Wood knob", "knob", (), WOOD,
                "A Ø36 solid wood knob."),
)}
DEFAULTS = {"bar": "rail", "knob": "round"}
GROUPS = {"bar": "Bar handles (two holes)", "knob": "Knobs (one hole)"}


def model_name(key: str) -> str:
    return tr(MODELS[key].name)


def own_model(kind: str, key: str) -> HandleModel:
    """The model a cabinet's setting means: the key, else the usual model of the kind."""
    return MODELS.get(key) or MODELS[DEFAULTS[kind]]


def finish_of(model: HandleModel, finish: str) -> str:
    return finish if finish in model.finishes else model.finishes[0]


def describe(key: str, spacing: float = 0.0, finish: str = "") -> str:
    model = MODELS[key]
    size = tr("{spacing} mm hole spacing", spacing=f"{spacing:g}") if model.kind == "bar" and spacing else ""
    return " · ".join(filter(None, (tr(model.name), size, finish_name(finish_of(model, finish)))))


def check(key: str, kind: str, spacing: float, finish: str, what: str) -> None:
    """A handle setting that cannot be made: ValueError in plain words (`what`: "the doors" or "the drawers")."""
    if not key:
        return
    if key not in MODELS:
        raise ValueError(tr("Unknown handle model {key}: choose one of {keys}.", key=key, keys=", ".join(MODELS)))
    model = MODELS[key]
    if model.kind != kind:
        raise ValueError(tr("{model} is a {kind}; give it to {what} as one.", model=tr(model.name),
                            kind=tr(GROUPS[model.kind]).lower(), what=what))
    if finish and finish not in model.finishes:
        raise ValueError(tr("{model} comes in {finishes}.", model=tr(model.name),
                            finishes=", ".join(finish_name(f) for f in model.finishes)))


def _cyl(a, c, d, diameter, length, axis="d"):
    return ("cylinder", (a, c, d), (diameter, length, 0.0), axis)


def _cone(a, c, d, start, length, end, axis="d"):
    return ("cone", (a, c, d), (start, length, end), axis)


def _box(a0, c0, d0, da, dc, dd):
    return ("box", (a0, c0, d0), (da, dc, dd), "")


def shape(key: str, spacing: float = 0.0) -> list[tuple]:
    """The handle's solids in its own frame (see the module text); a bar's second hole is at a = `spacing`. The pieces
    reach into each other, so FreeCAD fuses them into one solid."""
    L = float(spacing)
    if key == "rail":
        return [_cyl(0, 0, 0, 10, 26), _cyl(L, 0, 0, 10, 26), _cyl(-12, 0, 26, 12, L + 24, "a")]
    if key == "bow":
        # the tapered ends reach past the bar's axis: ending on it, their tops only touch the bar and the fusion can fail
        return [_cone(0, 0, 0, 14, 28, 7), _cone(L, 0, 0, 14, 28, 7), _cyl(-3, 0, 26, 9, L + 6, "a")]
    if key == "square":
        return [_box(-5, -5, 0, 10, 10, 24), _box(L - 5, -5, 0, 10, 10, 24), _box(-15, -6, 22, L + 30, 12, 12)]
    if key == "flat":
        return [_cyl(0, 0, 0, 8, 24), _cyl(L, 0, 0, 8, 24), _box(-20, -10, 22, L + 40, 20, 4)]
    if key == "slim":
        return [_cyl(0, 0, 0, 8, 28), _cyl(L, 0, 0, 8, 28), _cyl(-30, 0, 28, 8, L + 60, "a")]
    if key == "cup":
        return [_box(-14, 6, 0, L + 28, 6, 18),                 # the top on the screws, out of the front
                _box(-14, -22, 15, L + 28, 34, 3),              # the shell hanging in front, open below
                _box(-14, -22, 0, 3, 34, 18), _box(L + 11, -22, 0, 3, 34, 18)]     # its two ends
    if key == "wood_bar":
        return [_cyl(0, 0, 0, 10, 20), _cyl(L, 0, 0, 10, 20), _box(-20, -11, 18, L + 40, 22, 18)]
    if key == "square_knob":
        return [_cyl(0, 0, 0, 12, 18), _box(-14, -14, 16, 28, 28, 14)]
    if key == "mushroom":
        return [_cone(0, 0, 0, 16, 18, 9), _cone(0, 0, 16, 20, 14, 34)]
    if key == "t_knob":
        return [_cyl(0, 0, 0, 10, 20), _box(-25, -6, 18, 50, 12, 10)]
    if key == "ring":
        return [_cyl(0, 0, 0, 26, 5),                           # the back plate
                _box(-17, -42, 4, 34, 4, 4), _box(-17, -42, 4, 4, 30, 4), _box(13, -42, 4, 4, 30, 4),
                _box(-17, -16, 4, 34, 4, 4)]                    # the ring hanging under it, as four bars
    if key == "wood_knob":
        return [_cyl(0, 0, 0, 10, 12), _cyl(0, 0, 10, 36, 22)]
    return [_cyl(0, 0, 0, 12, 22), _cyl(0, 0, 20, 30, 12)]     # round


__all__ = ["DEFAULTS", "FINISHES", "GROUPS", "HANDLE_KINDS", "HandleModel", "MODELS", "check", "describe", "finish_of",
           "model_name", "own_model", "shape"]
