"""Legs and feet under a cabinet (November 2026): the models offered, their sizes, colours and 3D shapes.

Pure Python, shared with FreeCAD. A cabinet stands on a plinth, on legs, or on legs behind a clip-on plinth
(``Cabinet.base_type``); the legs are one model of this catalogue (``Cabinet.leg_model``): the hidden adjustable legs
of a kitchen, adjustable metal legs, screw-in levelling feet, plastic glides (4–7 mm, screwed under the sides) and
furniture legs that show — conical, prism (tapered square), square, solid wood with a metal tip, bun, turned, hairpin
and metal cone legs — in the size and colour asked for. ``shape`` gives each leg as simple solids (``fittings.Solid``
fields: kind, origin, size, direction), standing on the floor with its top under the carcass.

Sizes are common catalogue sizes; they are for the model, the drawings and the hardware list.
"""
from dataclasses import dataclass
import math

from mobilya.i18n import tr

DOWN = (0.0, 0.0, -1.0)
ALONG_Y = (0.0, 1.0, 0.0)


@dataclass(frozen=True)
class Finish:
    name: str                       # English, translated when shown
    rgb: tuple[float, float, float]  # the 3D view and the drawings
    look: str                       # the render's look (``domain.render.LOOKS``)


FINISHES = {
    "oak": Finish("Oak", (0.72, 0.56, 0.38), "oak"),
    "walnut": Finish("Walnut", (0.42, 0.29, 0.20), "walnut"),
    "beech": Finish("Natural beech", (0.83, 0.66, 0.48), "ash"),
    "white": Finish("White", (0.93, 0.93, 0.92), "white"),
    "black": Finish("Black", (0.10, 0.10, 0.11), "black"),
    "anthracite": Finish("Anthracite", (0.25, 0.26, 0.28), "anthracite"),
    "light_grey": Finish("Light grey", (0.78, 0.79, 0.80), "light_grey"),
    "beige": Finish("Beige", (0.79, 0.60, 0.43), "tan"),
    "red_brown": Finish("Terracotta", (0.58, 0.25, 0.17), "red_brown"),
    "dark_brown": Finish("Dark brown", (0.33, 0.20, 0.15), "dark_brown"),
    "chrome": Finish("Chrome", (0.86, 0.87, 0.89), "chrome"),
    "steel": Finish("Stainless steel", (0.72, 0.73, 0.74), "steel"),
    "gold": Finish("Gold (brass)", (0.83, 0.66, 0.33), "brass"),
    "copper": Finish("Copper", (0.78, 0.47, 0.33), "copper"),
    "black_metal": Finish("Matt black metal", (0.12, 0.12, 0.13), "black_metal"),
}
WOODS = ("oak", "walnut", "beech", "white", "black", "anthracite")
METALS = ("chrome", "steel", "gold", "copper", "black_metal")
PLASTICS = ("white", "light_grey", "beige", "red_brown", "dark_brown", "black")


@dataclass(frozen=True)
class LegModel:
    key: str
    name: str                       # English, translated when shown
    group: str                      # hidden | glide | furniture | wood_metal | luxury: how the gallery sorts them
    heights: tuple[float, float, float]     # least, most, usual height (mm)
    top: tuple[float, float, float] = (0.0, 0.0, 0.0)       # least, most, usual top size (Ø or side) — 0: fixed
    bottom: tuple[float, float, float] = (0.0, 0.0, 0.0)    # the same at the floor — 0: not its own
    colours: tuple[str, ...] = ("black",)
    accents: tuple[str, ...] = ()   # the metal tip's colours (a solid wood leg with a metal tip)
    mount: str = "plate"            # plate (screwed on, 4 screws) | insert (M8 insert in the bottom) | glide (2 screws)
    adjustable: bool = False        # its height turns a few mm (a levelling screw)
    under_plinth: bool = False      # it can stand behind a clip-on plinth
    edges: tuple[float, float] = ()  # (from the side, from the front and the back) of its centre; () = at the corners
    note: str = ""                  # one line for the gallery (English)
    short: str = ""                 # the name under its picture in the gallery

    @property
    def round(self) -> bool:
        return self.key not in ("prism", "square", "prism_tip", "metal_square", "glide")


MODELS = {m.key: m for m in (
    LegModel("adjustable", "Adjustable kitchen leg (plastic)", "hidden", (60.0, 250.0, 100.0), mount="plate",
             adjustable=True, under_plinth=True, edges=(60.0, 80.0),
             note="Hidden under a kitchen unit; a clip-on plinth can hide it.", short="Kitchen leg"),
    LegModel("metal_round", "Adjustable metal leg, round", "hidden", (80.0, 200.0, 100.0), top=(25.0, 40.0, 30.0),
             colours=METALS, adjustable=True, under_plinth=True, edges=(60.0, 80.0),
             note="A metal tube with a levelling foot.", short="Metal, round"),
    LegModel("metal_square", "Adjustable metal leg, square", "hidden", (80.0, 200.0, 100.0), top=(25.0, 40.0, 30.0),
             colours=METALS, adjustable=True, under_plinth=True, edges=(60.0, 80.0),
             note="A square metal tube with a levelling foot.", short="Metal, square"),
    LegModel("leveller", "Screw-in levelling foot", "hidden", (8.0, 40.0, 20.0), mount="insert", adjustable=True,
             edges=(60.0, 80.0), note="A small foot in an M8 insert, for furniture on the floor.",
             short="Levelling foot"),
    LegModel("glide", "Plastic glide (shoe)", "glide", (4.0, 7.0, 5.0), colours=PLASTICS, mount="glide",
             note="A 60×20 mm plastic shoe screwed under the sides: the cabinet stands 4–7 mm off the floor.",
             short="Plastic glide"),
    LegModel("cone", "Conical leg", "furniture", (60.0, 900.0, 150.0), top=(25.0, 120.0, 50.0),
             bottom=(10.0, 120.0, 30.0), colours=WOODS, note="Round, narrower at the floor.", short="Conical"),
    LegModel("prism", "Prism leg (tapered square)", "furniture", (60.0, 900.0, 150.0), top=(25.0, 120.0, 45.0),
             bottom=(10.0, 120.0, 30.0), colours=WOODS + ("gold", "black_metal"),
             note="Square, narrower at the floor.", short="Prism"),
    LegModel("square", "Square leg", "furniture", (30.0, 900.0, 100.0), top=(20.0, 120.0, 40.0), colours=WOODS,
             note="Straight, square.", short="Square"),
    LegModel("cone_tip", "Solid wood conical leg, metal tip", "wood_metal", (100.0, 900.0, 180.0),
             top=(30.0, 120.0, 50.0), bottom=(15.0, 120.0, 30.0), colours=WOODS[:3] + ("black", "white"),
             accents=("gold", "chrome", "black_metal", "copper"), note="Solid wood with a coloured metal tip.",
             short="Cone, metal tip"),
    LegModel("prism_tip", "Solid wood prism leg, metal tip", "wood_metal", (100.0, 900.0, 180.0),
             top=(30.0, 120.0, 45.0), bottom=(15.0, 120.0, 30.0), colours=WOODS[:3] + ("black", "white"),
             accents=("gold", "chrome", "black_metal", "copper"), note="Tapered square wood with a metal tip.",
             short="Prism, metal tip"),
    LegModel("bun", "Bun foot (classic)", "luxury", (60.0, 160.0, 100.0), top=(60.0, 140.0, 90.0),
             colours=WOODS + ("gold",), note="A turned round foot for classic furniture.", short="Bun foot"),
    LegModel("turned", "Turned leg", "luxury", (100.0, 900.0, 200.0), top=(35.0, 90.0, 55.0),
             colours=WOODS + ("gold",), note="Turned rings over a slender taper.", short="Turned"),
    LegModel("hairpin", "Hairpin metal leg", "luxury", (100.0, 900.0, 300.0), colours=METALS + ("white",),
             note="Two bent steel rods on a plate.", short="Hairpin"),
    LegModel("metal_cone", "Metal cone leg (brass, chrome)", "luxury", (100.0, 900.0, 150.0),
             top=(25.0, 60.0, 40.0), bottom=(10.0, 40.0, 20.0), colours=("gold", "chrome", "copper", "black_metal"),
             note="A slender metal cone on a round plate.", short="Metal cone"),
)}
GROUPS = {"hidden": "Hidden and adjustable", "glide": "Glides", "furniture": "Furniture legs",
          "wood_metal": "Solid wood and metal", "luxury": "Luxury"}
GLIDE = (20.0, 60.0)                # width (across the side), length (along the depth)
CORNER_ROOM = 15.0                  # a corner leg's edge from the carcass edges
TIP = (0.25, 50.0)                  # a metal tip's share of the height, at most this high
HAIRPIN_RODS = (2, 3, 4)            # a hairpin leg of two bent rods, or of three or four meeting in a foot


def model_name(key: str) -> str:
    return tr(MODELS[key].name)


def finish_name(key: str) -> str:
    return tr(FINISHES[key].name)


def describe(model_key: str, height: float, top: float = 0.0, bottom: float = 0.0, colour: str = "",
             accent: str = "", rods: int = 2) -> str:
    """The leg as the hardware list and the drawings name it: "Conical leg 150 mm, Ø50/Ø30, Oak"."""
    model = MODELS[model_key]
    words = [f"{model_name(model_key)} {height:g} mm"]
    if model.top[2]:
        upper, lower = sizes(model, top, bottom)
        mark = "Ø" if model.round else "□"
        words.append(f"{mark}{upper:g}" + (f"/{mark}{lower:g}" if model.bottom[2] else ""))
    if model_key == "hairpin":
        words.append(tr("{count} rods", count=rods))
    words.append(finish_name(colour or model.colours[0]))
    if model.accents:
        words.append(tr("metal tip: {colour}", colour=finish_name(accent or model.accents[0])))
    return ", ".join(words)


def sizes(model: LegModel, top: float = 0.0, bottom: float = 0.0) -> tuple[float, float]:
    """(top, bottom) size of a leg: the given ones, else the model's usual ones; a leg without a size of its own at
    the floor is as wide there as at the top."""
    upper = float(top or model.top[2])
    lower = float(bottom or model.bottom[2]) if model.bottom[2] else upper
    return upper, lower


def footprint(model: LegModel, top: float = 0.0, bottom: float = 0.0) -> float:
    """How wide the leg is at its widest (its plate or its foot), for the room it needs."""
    upper, lower = sizes(model, top, bottom)
    return {"adjustable": 60.0, "metal_round": 60.0, "metal_square": 60.0, "leveller": 30.0, "glide": GLIDE[0],
            "hairpin": 90.0, "metal_cone": upper + 20.0}.get(model.key, max(upper, lower))


def edges(model: LegModel, top: float = 0.0, bottom: float = 0.0, side: float = 0.0,
          depth: float = 0.0) -> tuple[float, float]:
    """(from the outer side, from the front and from the back) of a leg's centre: each the given one, else the
    model's, else at the corners (a furniture leg shows)."""
    corner = footprint(model, top, bottom) / 2 + CORNER_ROOM
    rule = model.edges or (corner, corner)
    return float(side or rule[0]), float(depth or rule[1])


def check(model_key: str, height: float, top: float, bottom: float, colour: str, accent: str) -> None:
    """Refuse a leg the catalogue does not have, or a size outside the model's range (sizes 0: the model's own)."""
    model = MODELS.get(model_key)
    if model is None:
        raise ValueError(tr("The leg must be one of: {models}.", models=", ".join(MODELS)))
    low, high, _ = model.heights
    if height and not low - 1e-6 <= height <= high + 1e-6:
        raise ValueError(tr("{leg}: the height must be {low}–{high} mm.", leg=model_name(model_key),
                            low=f"{low:g}", high=f"{high:g}"))
    for value, (least, most, usual), word in ((top, model.top, tr("top")), (bottom, model.bottom, tr("bottom"))):
        if value and not usual:
            raise ValueError(tr("{leg} has no size of its own to set ({word}).", leg=model_name(model_key), word=word))
        if value and not least - 1e-6 <= value <= most + 1e-6:
            raise ValueError(tr("{leg}: the {word} size must be {low}–{high} mm.", leg=model_name(model_key),
                                word=word, low=f"{least:g}", high=f"{most:g}"))
    if colour and colour not in model.colours:
        raise ValueError(tr("{leg} comes in {colours}.", leg=model_name(model_key),
                            colours=", ".join(finish_name(c) for c in model.colours)))
    if accent and accent not in model.accents:
        raise ValueError(tr("{leg} has no metal tip in that colour.", leg=model_name(model_key)) if model.accents
                         else tr("{leg} has no metal tip.", leg=model_name(model_key)))


# ---------------------------------------------------------------------------------------------- the shapes
def _cyl(x, y, z, diameter, length, direction=DOWN):
    return ("cylinder", (x, y, z), (diameter, length, 0.0), direction)


def _cone(x, y, z, start, length, end):
    return ("cone", (x, y, z), (start, length, end), DOWN)


def _frustum(x, y, z, start, length, end):
    return ("frustum", (x, y, z), (start, length, end), DOWN)


def _box(x, y, z0, dx, dy, dz):
    return ("box", (x - dx / 2, y - dy / 2, z0), (dx, dy, dz), (0.0, 0.0, 1.0))


def shape(model_key: str, x: float, y: float, height: float, top: float = 0.0, bottom: float = 0.0,
          rods: int = 2) -> list[tuple[str, list[tuple]]]:
    """[(piece, solids)] of one leg centred at (x, y) from the floor (z 0) up to `height`: "body", and "tip" for a
    metal tip of its own colour. A solid is (kind, origin, size, direction): a box from its lowest corner, a
    cylinder, a cone (Ø at the start, length, Ø at the end) or a frustum (a square one: side at the start, length,
    side at the end) from the centre of its upper face, downwards. A hairpin leg has `rods` rods."""
    model = MODELS[model_key]
    h = float(height)
    upper, lower = sizes(model, top, bottom)
    key = model.key
    if key == "adjustable":
        plate, foot = (60.0, 6.0), (50.0, 20.0)
        return [("body", [_cyl(x, y, h, plate[0], plate[1]), _cyl(x, y, h - plate[1], 32.0, h - plate[1] - foot[1]),
                          _cyl(x, y, foot[1], foot[0], foot[1])])]
    if key in ("metal_round", "metal_square"):
        foot = min(15.0, h * 0.2)
        if key == "metal_round":
            return [("body", [_cyl(x, y, h, 60.0, 4.0), _cyl(x, y, h - 4.0, upper, h - 4.0 - foot),
                              _cyl(x, y, foot, upper + 6.0, foot)])]
        return [("body", [_box(x, y, h - 4.0, 60.0, 60.0, 4.0), _box(x, y, foot, upper, upper, h - 4.0 - foot),
                          _box(x, y, 0.0, upper + 4.0, upper + 4.0, foot)])]
    if key == "leveller":
        foot = min(10.0, h * 0.6)
        return [("body", [_cyl(x, y, h, 8.0, h - foot), _cyl(x, y, foot, 30.0, foot)])]
    if key == "glide":
        return [("body", [_box(x, y, 0.0, GLIDE[0], GLIDE[1], h)])]
    if key in ("cone", "metal_cone"):
        body = [_cone(x, y, h, upper, h, lower)]
        if key == "metal_cone":
            body = [_cyl(x, y, h, upper + 20.0, 4.0), _cone(x, y, h - 4.0, upper, h - 4.0, lower)]
        return [("body", body)]
    if key == "prism":
        return [("body", [_frustum(x, y, h, upper, h, lower)])]
    if key == "square":
        return [("body", [_box(x, y, 0.0, upper, upper, h)])]
    if key in ("cone_tip", "prism_tip"):
        tip = min(TIP[1], h * TIP[0])
        middle = lower + (upper - lower) * tip / h          # the leg's size where the tip starts
        make = _cone if key == "cone_tip" else _frustum
        return [("body", [make(x, y, h, upper, h - tip, middle)]),
                ("tip", [make(x, y, tip, middle + 1.0, tip, lower + 1.0)])]
    if key == "bun":
        d = upper
        neck, ring = h * 0.15, h * 0.1
        rise, fall = h * 0.35, h - neck - ring - h * 0.35
        return [("body", [_cyl(x, y, h, d * 0.6, neck), _cone(x, y, h - neck, d * 0.6, rise, d),
                          _cone(x, y, h - neck - rise, d, fall, d * 0.55), _cyl(x, y, ring, d * 0.6, ring)])]
    if key == "turned":
        d = upper
        block, ring, foot = h * 0.2, min(8.0, h * 0.05), h * 0.08
        taper = h - block - 2 * ring - foot
        return [("body", [_cyl(x, y, h, d, block), _cyl(x, y, h - block, d * 1.12, ring),
                          _cone(x, y, h - block - ring, d * 0.95, taper, d * 0.6),
                          _cyl(x, y, foot + ring, d * 0.72, ring), _cone(x, y, foot, d * 0.6, foot, d * 0.5)])]
    if key == "hairpin":
        rod, plate, bottom_z = 10.0, 5.0, 5.0
        if rods == 2:               # two rods bent into a U along the depth
            ends = [((0.0, side * 35.0), (0.0, side * 10.0)) for side in (-1, 1)]
            result = [_box(x, y, h - plate, 60.0, 90.0, plate), _cyl(x, y - 15.0, bottom_z, rod, 30.0, ALONG_Y)]
        else:                       # three or four rods from a square plate, meeting in a round foot
            turns = [math.radians(90 + 360 * k / rods) if rods == 3 else math.radians(45 + 90 * k)
                     for k in range(rods)]
            ends = [((38.0 * math.cos(a), 38.0 * math.sin(a)), (10.0 * math.cos(a), 10.0 * math.sin(a)))
                    for a in turns]
            result = [_box(x, y, h - plate, 90.0, 90.0, plate), _cyl(x, y, 2 * bottom_z, 32.0, 2 * bottom_z)]
        for (sx, sy), (ex, ey) in ends:
            start, end = (x + sx, y + sy, h - plate / 2), (x + ex, y + ey, bottom_z)
            vector = [e - s for s, e in zip(start, end)]
            length = math.sqrt(sum(v * v for v in vector))
            result.append(("cylinder", start, (rod, length, 0.0), tuple(v / length for v in vector)))
        return [("body", result)]
    raise ValueError(model_key)
