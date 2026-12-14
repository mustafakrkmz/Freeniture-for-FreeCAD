"""A photo of the design (render): what the scene sent to Blender is made of. Pure Python: no FreeCAD, no Blender.

Freeniture describes the scene and Blender (Cycles, run in the background by ``services.render``) only builds and
renders it, so every choice is made — and tested — here:

* **Looks.** Every part gets a look (``LOOKS``): a colour or a CC0 texture (``mobilya/data/render``), its roughness,
  metal, glass, a lacquer's clear coat, a light. A board's look comes from its material (``material_look``), first
  found of: the user's choice for this render (render settings); the material library's entry (``Decor``) — its decor
  photo (the maker's swatch: the most lifelike), else its colour (a wood with a grain: its photo dyed to exactly that
  colour; else that plain colour), glossy when the name says lacquer or gloss; else a guess from the words of its name
  (``guess_look``: "ceviz" walnut, "lake" a gloss lacquer…). Its texture runs along its grain; its edges show the
  board's look where they are banded and the chipboard core where they are not; a 1 mm bevel catches the light on
  every edge, as in a photo.
* **Light** (``LIGHTS``): ``studio`` — a seamless backdrop, a soft studio HDRI, a key and a fill light sized and placed
  from the furniture's box; ``daylight`` — the room (or a floor and a wall behind the furniture), sky and sun;
  ``evening`` — warm ceiling lights and LED strips under the wall units. Nothing to set: the power follows the size.
* **Camera** (``CAMERAS``): ``view`` — as the 3D view looks at it; ``front``, ``three_quarter`` (from the left, at eye
  height), ``three_quarter_right``, ``two_point`` (a level camera: the uprights stay vertical, as architects shoot) and
  ``top``. The furniture is framed with a margin; walls between the camera and the furniture are left out.
* **Quality** (``QUALITIES``): samples and image width; adaptive sampling and the denoiser do the rest.

All lengths are mm, in the document's axes (z up; a front looks to -y).
"""
from dataclasses import dataclass, field, replace
import math
from typing import Any

FORMAT = "freeniture-render"
LIGHTS = ("studio", "daylight", "evening")
CAMERAS = ("view", "front", "three_quarter", "three_quarter_right", "two_point", "top")
BATCH = ("front", "three_quarter", "three_quarter_right")         # "several views" renders these
QUALITIES = {"draft": (16, 960), "normal": (96, 1600), "high": (256, 2560)}      # samples, image width (px)
ASPECT = 2 / 3                  # image height / width
DEVICES = ("auto", "cpu")
LIGHT_WORDS = {"studio": "Studio", "daylight": "Daylight", "evening": "Evening"}
CAMERA_WORDS = {"view": "As the 3D view", "front": "From the front", "three_quarter": "Three-quarter, left",
                "three_quarter_right": "Three-quarter, right", "two_point": "Two-point perspective",
                "top": "From above", "batch": "Several views (front, left, right)"}
QUALITY_WORDS = {"draft": "Draft (fast)", "normal": "Normal", "high": "High"}
BEVEL = 1.0                     # mm: the round over every board's edge
CORE = "core"                   # an unbanded edge: the chipboard inside


@dataclass(frozen=True)
class Look:
    """How a surface looks: ``kind`` colour | texture | metal | glass | light."""
    name: str                   # shown in the render settings (translated there)
    kind: str = "colour"
    colour: tuple = (0.8, 0.8, 0.8)
    roughness: float = 0.5
    texture: str = ""           # a file of mobilya/data/render/textures
    size: float = 1000.0        # mm one copy of the texture covers
    coat: float = 0.0           # a lacquer's clear coat
    tint: tuple = ()            # a texture made lighter or darker
    roughness_texture: str = ""
    anisotropic: float = 0.0
    temperature: float = 0.0    # a light's colour (K)
    strength: float = 0.0
    grain: bool = False         # a wood: its texture runs along the board's grain

    def to_json(self) -> dict[str, Any]:
        data = {"kind": self.kind, "colour": list(self.colour), "roughness": self.roughness, "size": self.size}
        for name in ("texture", "coat", "tint", "roughness_texture", "anisotropic", "temperature", "strength"):
            value = getattr(self, name)
            if value:
                data[name] = list(value) if isinstance(value, tuple) else value
        return data


LOOKS: dict[str, Look] = {
    "white": Look("White, matt", colour=(0.83, 0.83, 0.81), roughness=0.55),
    "white_gloss": Look("White, high gloss", colour=(0.85, 0.85, 0.83), roughness=0.12, coat=1.0),
    "cream": Look("Cream", colour=(0.80, 0.74, 0.62), roughness=0.5),
    "light_grey": Look("Light grey", colour=(0.55, 0.56, 0.56), roughness=0.5),
    "anthracite": Look("Anthracite", colour=(0.09, 0.095, 0.10), roughness=0.5),
    "anthracite_gloss": Look("Anthracite, high gloss", colour=(0.07, 0.075, 0.08), roughness=0.12, coat=1.0),
    "black": Look("Black, matt", colour=(0.025, 0.025, 0.025), roughness=0.6),
    "sage": Look("Sage green", colour=(0.30, 0.36, 0.28), roughness=0.55),
    "navy": Look("Navy blue", colour=(0.05, 0.08, 0.16), roughness=0.5),
    "oak": Look("Oak", "texture", texture="oak.jpg", size=1830, roughness=0.45, grain=True),
    "ash": Look("Ash, light", "texture", texture="ash.jpg", size=1000, roughness=0.45, grain=True),
    "grey_oak": Look("Grey oak", "texture", texture="grey_oak.jpg", size=1000, roughness=0.45, grain=True),
    "dark_oak": Look("Dark oak", "texture", texture="oak.jpg", size=1830, roughness=0.45, grain=True,
                     tint=(0.36, 0.27, 0.20)),
    "walnut": Look("Walnut", "texture", texture="walnut.jpg", size=1000, roughness=0.42, grain=True,
                   tint=(0.44, 0.29, 0.21)),
    "cherry": Look("Cherry", "texture", texture="cherry.jpg", size=1000, roughness=0.42, grain=True,
                   tint=(0.86, 0.62, 0.48)),
    "plywood": Look("Plywood", "texture", texture="plywood.jpg", size=500, roughness=0.55, grain=True),
    "osb": Look("OSB", "texture", texture="osb.jpg", size=2510, roughness=0.7, grain=True),
    "stone_light": Look("Quartz, light", colour=(0.80, 0.79, 0.76), roughness=0.2, coat=0.6),
    "stone_dark": Look("Quartz, dark", colour=(0.06, 0.06, 0.065), roughness=0.2, coat=0.6),
    "steel": Look("Brushed steel", "metal", colour=(0.78, 0.78, 0.78), roughness=0.32, anisotropic=0.6),
    "chrome": Look("Chrome", "metal", colour=(0.9, 0.9, 0.9), roughness=0.05),
    "black_metal": Look("Black metal", "metal", colour=(0.04, 0.04, 0.04), roughness=0.35),
    "brass": Look("Brass", "metal", colour=(0.78, 0.60, 0.30), roughness=0.25),
    "copper": Look("Copper", "metal", colour=(0.80, 0.45, 0.32), roughness=0.25),
    # November 2026: the colours of plastic glides (legs.FINISHES).
    "tan": Look("Beige plastic", colour=(0.58, 0.32, 0.15), roughness=0.5),
    "red_brown": Look("Terracotta plastic", colour=(0.30, 0.05, 0.025), roughness=0.5),
    "dark_brown": Look("Dark brown plastic", colour=(0.09, 0.033, 0.019), roughness=0.5),
    "glass": Look("Glass", "glass", colour=(0.95, 0.97, 0.96), roughness=0.02),
    "appliance": Look("Appliance (stainless and black glass)", "metal", colour=(0.62, 0.63, 0.64), roughness=0.25),
    CORE: Look("Chipboard core", colour=(0.62, 0.50, 0.36), roughness=0.85),
    "wall": Look("Wall paint", colour=(0.70, 0.69, 0.66), roughness=0.85),
    "floor": Look("Laminate floor", "texture", texture="floor.jpg", size=1700, roughness=0.4, grain=True),
    "backdrop": Look("Studio backdrop", colour=(0.56, 0.56, 0.56), roughness=0.9),
    "led": Look("LED strip", "light", temperature=3200, strength=40.0),
}
BOARD_LOOKS = [key for key in LOOKS if key not in (CORE, "wall", "floor", "backdrop", "led", "appliance")]

# Words of a material's name (lower case, Turkish and English) and the look they give; the first that is in the name
WORDS: tuple[tuple[tuple[str, ...], str], ...] = (
    (("ceviz", "walnut"), "walnut"),
    (("kiraz", "cherry"), "cherry"),
    (("gri meşe", "grey oak", "gray oak"), "grey_oak"),
    (("koyu", "wenge", "mocha", "dark oak", "kestane", "teak", "tik "), "dark_oak"),
    (("dişbudak", "ash", "akçaağaç", "maple", "kayın", "beech", "huş", "birch", "çam", "pine"), "ash"),
    (("meşe", "oak", "sonoma", "ahşap desen", "ahşap", "wood", "ağaç desen", "laminat tezgah"), "oak"),
    (("kontrplak", "plywood", "kontraplak"), "plywood"),
    (("osb",), "osb"),
    (("siyah granit", "black granite", "dark stone", "koyu taş", "nero"), "stone_dark"),
    (("mermer", "marble", "granit", "granite", "kuvars", "quartz", "taş", "stone", "çimstone", "compact", "kompakt"),
     "stone_light"),
    (("antrasit", "anthracite"), "anthracite"),
    (("siyah", "black"), "black"),
    (("gri", "grey", "gray"), "light_grey"),
    (("krem", "cream", "bej", "beige", "kaşmir"), "cream"),
    (("yeşil", "green", "sage", "adaçayı"), "sage"),
    (("lacivert", "navy", "mavi", "blue"), "navy"),
    (("lake", "lak ", "lak panel", "gloss", "parlak", "akrilik", "acrylic"), "white_gloss"),
    (("cam", "glass"), "glass"),
)
SPECIES = {"meşe": "oak", "ceviz": "walnut", "kiraz": "cherry", "dişbudak": "ash", "kayın": "ash", "akçaağaç": "ash",
           "kestane": "dark_oak", "çam": "ash"}
KIND_LOOKS = {"handle": "steel", "leg": "black_metal", "latch": "steel", "glass": "glass", "appliance": "appliance",
              "wall": "wall"}


def guess_look(material: str, kind: str = "board") -> str:
    """The look of a part from its kind and the words of its material's name; a plain board is white."""
    if kind in KIND_LOOKS:
        return KIND_LOOKS[kind]
    name = f" {material.casefold()} "
    if kind == "solid":
        return next((look for word, look in SPECIES.items() if word in name), "oak")
    for words, look in WORDS:
        if any(word in name for word in words):
            return look
    return "white"


WOOD_MEANS = {"oak.jpg": "#a17e57", "ash.jpg": "#ac947d", "grey_oak.jpg": "#9c8f85", "walnut.jpg": "#9d7c61",
              "cherry.jpg": "#e0b084", "plywood.jpg": "#7e6140", "osb.jpg": "#bb9771", "floor.jpg": "#9b8063"}
GLOSS = ("lake", "lak ", "parlak", "gloss", "akrilik", "acrylic")


@dataclass(frozen=True)
class Decor:
    """What the material library says of a material, for the render: its colour (#rrggbb), whether it has a grain,
    its decor photo (a file) and how much of the board one photo covers (mm)."""
    hex: str = ""
    grain: bool = False
    photo: str = ""
    size: float = 0.0


def _linear(hex_colour: str) -> tuple[float, float, float]:
    """An sRGB colour (#rrggbb) as the renderer's linear values."""
    values = [int(hex_colour[i:i + 2], 16) / 255.0 for i in (1, 3, 5)]
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in values)


def decor_look(material: str, decor: Decor | None) -> Look | None:
    """The look a material's library entry gives: its photo; else its colour — a wood's photo dyed to it, or that
    plain colour; glossy when its name says lacquer or gloss. None when the entry gives nothing to go on."""
    if decor is None or not (decor.photo or decor.hex):
        return None
    gloss = any(word in f" {material.casefold()} " for word in GLOSS)
    roughness, coat = (0.12, 1.0) if gloss else (0.45, 0.0)
    if decor.photo:
        return Look(material, "texture", texture=decor.photo, size=decor.size or 1000.0, roughness=roughness,
                    coat=coat, grain=True)
    if decor.grain:                             # a wood: the grain of the nearest photo, dyed to the colour
        base = LOOKS[guess_look(material)]
        if not base.grain:
            base = LOOKS["oak"]
        mean = _linear(WOOD_MEANS[base.texture])
        tint = tuple(round(min(max(t / max(m, 1e-4), 0.0), 2.5), 4) for t, m in zip(_linear(decor.hex), mean))
        return replace(base, name=material, tint=tint, roughness=roughness if gloss else base.roughness, coat=coat)
    return Look(material, colour=tuple(round(c, 4) for c in _linear(decor.hex)),
                roughness=roughness if gloss else 0.5, coat=coat)


def look_of(material: str, kind: str, chosen: dict[str, str] | None = None) -> str:
    """The user's look for a material (render settings), else the guess."""
    if kind in KIND_LOOKS:
        return KIND_LOOKS[kind]
    look = (chosen or {}).get(material, "")
    return look if look in LOOKS else guess_look(material, kind)


# ---------------------------------------------------------------------------------------------- the parts
@dataclass
class Part:
    """A part of the scene: its mesh (world mm), its kind and material; a board also its axes (``t`` across its
    thickness, ``l`` its length, ``w`` its width — world unit vectors), the way its grain runs (``l`` / ``w`` / "")
    and whether its edges along the length and along the width are banded."""
    name: str
    kind: str                   # board | front | worktop | solid | handle | leg | latch | glass | appliance | wall
    material: str
    vertices: list
    triangles: list
    axes: dict = field(default_factory=dict)
    grain: str = ""
    banded: tuple = (True, True)
    owner: str = ""             # the cabinet (or piece) it belongs to

    def box(self) -> tuple[float, float, float, float, float, float]:
        xs, ys, zs = self.vertices[0::3], self.vertices[1::3], self.vertices[2::3]
        return min(xs), max(xs), min(ys), max(ys), min(zs), max(zs)


def bounds(parts: list[Part]) -> tuple[float, float, float, float, float, float]:
    """The box round the furniture (walls left out); a unit box when there is nothing."""
    boxes = [p.box() for p in parts if p.kind != "wall" and p.vertices]
    if not boxes:
        return 0.0, 1000.0, 0.0, 600.0, 0.0, 1000.0
    return (min(b[0] for b in boxes), max(b[1] for b in boxes), min(b[2] for b in boxes), max(b[3] for b in boxes),
            min(b[4] for b in boxes), max(b[5] for b in boxes))


def _box_mesh(x0: float, x1: float, y0: float, y1: float, z0: float, z1: float) -> tuple[list, list]:
    vertices = [x0, y0, z0, x1, y0, z0, x1, y1, z0, x0, y1, z0, x0, y0, z1, x1, y0, z1, x1, y1, z1, x0, y1, z1]
    triangles = [0, 2, 1, 0, 3, 2, 4, 5, 6, 4, 6, 7, 0, 1, 5, 0, 5, 4, 1, 2, 6, 1, 6, 5, 2, 3, 7, 2, 7, 6, 3, 0, 4,
                 3, 4, 7]
    return vertices, triangles


def material_look(material: str, kind: str, chosen: dict[str, str] | None = None,
                  decors: dict[str, Decor] | None = None) -> tuple[str, Look]:
    """(key, look) of a part: its kind's (a handle, a wall…); the user's choice for the material; the material
    library's entry (``decor_look``); the guess from the material's name."""
    if kind in ("leg", "handle") and material in LOOKS:     # a leg (November 2026) or a handle (December 2026)
        return material, LOOKS[material]                    # in its own colour
    if kind in KIND_LOOKS:
        return KIND_LOOKS[kind], LOOKS[KIND_LOOKS[kind]]
    picked = (chosen or {}).get(material, "")
    if picked in LOOKS:
        return picked, LOOKS[picked]
    found = decor_look(material, (decors or {}).get(" ".join(material.split()).casefold()))
    if found is not None:
        return f"material:{material}", found
    key = guess_look(material, kind)
    return key, LOOKS[key]


def _item(part: Part, look: str, looks: dict[str, Look]) -> dict[str, Any]:
    """A part as the scene file writes it: its looks on its faces and on its edges, its texture axes, its bevel."""
    item: dict[str, Any] = {"name": part.name, "look": look, "vertices": [round(v, 3) for v in part.vertices],
                            "triangles": part.triangles}
    if part.kind in ("board", "front", "worktop", "solid") and part.axes:
        along = part.axes["w"] if part.grain == "w" else part.axes["l"]
        item.update(grain=[round(v, 6) for v in along], across=[round(v, 6) for v in part.axes["t"]],
                    side=[round(v, 6) for v in part.axes["w" if part.grain != "w" else "l"]], bevel=BEVEL)
        whole = part.kind in ("solid", "worktop") or looks[look].kind in ("metal", "glass")    # no core to show
        edge_l, edge_w = (look if banded or whole else CORE for banded in part.banded)
        item["edges"] = {"l": edge_l, "w": edge_w}
        item["length"] = [round(v, 6) for v in part.axes["l"]]
    elif part.kind in ("handle", "leg", "latch", "appliance"):
        item["bevel"] = 0.5
    return item


# ---------------------------------------------------------------------------------------------- the camera
def _unit(v) -> tuple[float, float, float]:
    length = math.sqrt(sum(c * c for c in v)) or 1.0
    return tuple(c / length for c in v)


def _cross(a, b) -> tuple[float, float, float]:
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]


def _dot(a, b) -> float:
    return sum(x * y for x, y in zip(a, b))


DIRECTIONS = {                  # from the furniture towards the camera
    "front": (0.0, -1.0, 0.12), "three_quarter": (-0.62, -1.0, 0.30), "three_quarter_right": (0.62, -1.0, 0.30),
    "two_point": (-0.55, -1.0, 0.0), "top": (-0.35, -0.7, 1.1),
}
LENS = 38.0                     # degrees: the camera's angle across the image's longer side
EYE = 1600.0                    # mm: eye height (a two-point camera stands lower when the furniture is low)


def frame(box: tuple, direction: tuple, aspect: float = ASPECT, angle: float = LENS, height: float | None = None,
          margin: float = 0.86) -> dict[str, Any]:
    """A camera looking along ``-direction`` that shows the whole box with a margin: its place, the point it looks
    at, its angle and the lens shift that centres the box (``height``: a level camera at that height — two-point)."""
    x0, x1, y0, y1, z0, z1 = box
    centre = ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)
    back = _unit(direction)
    if height is not None:
        back = _unit((back[0], back[1], 0.0))
    forward = tuple(-c for c in back)
    right = _unit(_cross(forward, (0.0, 0.0, 1.0)))
    up = _cross(right, forward)
    corners = [(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
    wide = math.tan(math.radians(angle) / 2)
    half_x, half_y = (wide, wide * aspect) if aspect <= 1 else (wide / aspect, wide)

    def place(distance: float) -> tuple:
        position = [centre[i] + back[i] * distance for i in range(3)]
        if height is not None:
            position[2] = height
        return tuple(position)

    def fits(distance: float) -> tuple[bool, float, float]:
        position = place(distance)
        xs, ys = [], []
        for corner in corners:
            v = tuple(corner[i] - position[i] for i in range(3))
            depth = _dot(v, forward)
            if depth <= 1.0:
                return False, 0.0, 0.0
            xs.append(_dot(v, right) / depth)
            ys.append(_dot(v, up) / depth)
        shift_x, shift_y = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
        ok = (max(xs) - min(xs)) / 2 <= half_x * margin and (max(ys) - min(ys)) / 2 <= half_y * margin
        return ok, shift_x, shift_y

    low, high = 10.0, 10.0
    while not fits(high)[0] and high < 1e6:
        high *= 1.6
    for _ in range(40):
        middle = (low + high) / 2
        low, high = (low, middle) if fits(middle)[0] else (middle, high)
    _, shift_x, shift_y = fits(high)
    position = place(high)
    longer = 2 * max(half_x, half_y)
    target = tuple(position[i] + forward[i] * 1000.0 for i in range(3))
    return {"location": [round(v, 2) for v in position], "target": [round(v, 2) for v in target],
            "angle": angle, "shift_x": round(shift_x / longer, 5), "shift_y": round(shift_y / longer, 5)}


def camera(preset: str, box: tuple, view: dict | None = None, aspect: float = ASPECT) -> dict[str, Any]:
    """The camera of a preset; ``view`` the 3D view's (``position``, ``direction``, ``up``, ``perspective``,
    ``angle`` its vertical angle in degrees) — a perspective view is taken as it is, a parallel one from its
    direction, framed."""
    if preset == "view" and view:
        direction = tuple(-c for c in _unit(view["direction"]))
        if view.get("perspective") and view.get("angle"):
            vertical = math.tan(math.radians(view["angle"]) / 2)
            wide = vertical / aspect if aspect <= 1 else vertical
            position = tuple(view["position"])
            target = tuple(position[i] - direction[i] * 1000.0 for i in range(3))
            return {"location": [round(v, 2) for v in position], "target": [round(v, 2) for v in target],
                    "angle": round(math.degrees(2 * math.atan(wide)), 3), "shift_x": 0.0, "shift_y": 0.0}
        return frame(box, direction, aspect)
    if preset == "two_point":
        height = min(EYE, max(box[5] * 0.55, 900.0))
        return frame(box, DIRECTIONS["two_point"], aspect, height=height)
    return frame(box, DIRECTIONS.get(preset, DIRECTIONS["three_quarter"]), aspect)


# ---------------------------------------------------------------------------------------------- light and stage
def _size(box: tuple) -> float:
    return max(box[1] - box[0], box[5] - box[4], 600.0)


def _cut_away(walls: list[Part], location: tuple, box: tuple) -> set[str]:
    """The walls between the camera and the middle of the furniture (left out, as in an architect's cutaway)."""
    centre = ((box[0] + box[1]) / 2, (box[2] + box[3]) / 2, (box[4] + box[5]) / 2)
    hidden = set()
    for wall in walls:
        x0, x1, y0, y1, z0, z1 = wall.box()
        low, high = 0.0, 1.0
        for a, b, lo, hi in zip(location, centre, (x0, y0, z0), (x1, y1, z1)):
            d = b - a
            if abs(d) < 1e-9:
                if not lo <= a <= hi:
                    low, high = 1.0, 0.0
                continue
            t0, t1 = sorted(((lo - a) / d, (hi - a) / d))
            low, high = max(low, t0), min(high, t1)
        if low <= high and low < 0.98:
            hidden.add(wall.name)
    return hidden


def stage(preset: str, box: tuple, parts: list[Part]) -> dict[str, Any]:
    """The lights, the world and the extra surfaces (a backdrop, a floor, a wall behind, LED strips) of a light
    preset, sized and placed from the furniture's box."""
    x0, x1, y0, y1, z0, z1 = box
    size = _size(box)
    scale = (size / 1000.0) ** 2              # a light twice as far needs four times the power
    cx, cy, cz = (x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2
    target = [cx, cy, cz]
    extra: list[dict[str, Any]] = []
    walls = [p for p in parts if p.kind == "wall"]
    if preset == "studio":
        floor = z0
        depth, reach = 6 * size, 4 * size
        back = y1 + 0.8 * size
        vertices, triangles = [], []
        curve = 0.6 * size                    # the floor bends up into the wall: a seamless backdrop
        steps = 12
        rows = [(cy - depth, floor)] + [(back - curve + curve * math.sin(math.pi / 2 * k / steps),
                                         floor + curve - curve * math.cos(math.pi / 2 * k / steps))
                                        for k in range(steps + 1)] + [(back, floor + 3 * size)]
        for y, z in rows:
            vertices += [cx - reach, y, z, cx + reach, y, z]
        for k in range(len(rows) - 1):
            a, b = 2 * k, 2 * k + 2
            triangles += [a, a + 1, b + 1, a, b + 1, b]
        extra.append({"name": "backdrop", "look": "backdrop", "vertices": [round(v, 2) for v in vertices],
                      "triangles": triangles})
        lights = [
            {"type": "area", "location": [cx - 0.9 * size, y0 - 1.5 * size, z1 + 1.1 * size], "target": target,
             "size": 1.2 * size, "power": 220 * scale, "temperature": 5400},
            {"type": "area", "location": [cx + 1.4 * size, y0 - 1.0 * size, cz + 0.4 * size], "target": target,
             "size": 1.0 * size, "power": 70 * scale, "temperature": 6200},
            {"type": "area", "location": [cx, cy + 0.2 * size, z1 + 1.6 * size], "target": target,
             "size": 1.5 * size, "power": 90 * scale, "temperature": 5600}]
        return {"lights": lights, "world": {"type": "hdri", "file": "studio.hdr", "strength": 0.3},
                "extra": extra, "hidden": [w.name for w in walls], "exposure": -0.85}
    room = _room_box(walls, box)
    rx0, rx1, ry0, ry1, _, rz1 = room
    floor_vertices, floor_triangles = _box_mesh(rx0, rx1, ry0, ry1, z0 - 20.0, z0)
    extra.append({"name": "floor", "look": "floor", "vertices": floor_vertices, "triangles": floor_triangles,
                  "grain": [1.0, 0.0, 0.0], "across": [0.0, 0.0, 1.0], "side": [0.0, 1.0, 0.0]})
    if not walls:                             # no room drawn: a wall behind the furniture
        wall_vertices, wall_triangles = _box_mesh(rx0, rx1, y1 + 5.0, y1 + 105.0, z0, max(z1 + 900.0, 2600.0))
        extra.append({"name": "wall_behind", "look": "wall", "vertices": wall_vertices, "triangles": wall_triangles})
    if preset == "daylight":
        lights = [
            {"type": "sun", "location": [cx - 2 * size, y0 - 3 * size, z1 + 2.2 * size], "target": target,
             "power": 3.2, "angle": 3.0, "temperature": 5600},
            {"type": "area", "location": [cx + 0.6 * size, y0 - 1.6 * size, cz + 0.6 * size], "target": target,
             "size": 1.6 * size, "power": 110 * scale, "temperature": 6500}]
        return {"lights": lights, "world": {"type": "sky", "strength": 0.25, "sun_elevation": 32.0,
                                            "sun_rotation": 215.0},
                "extra": extra, "hidden": [], "exposure": -0.9}
    ceiling = max(rz1, z1 + 600.0, 2500.0)
    count = max(1, round((x1 - x0) / 1200.0))
    lights = [{"type": "area", "location": [x0 + (x1 - x0) * (k + 0.5) / count, y0 - 0.25 * size, ceiling - 20.0],
               "target": [x0 + (x1 - x0) * (k + 0.5) / count, y0 - 0.25 * size, z0], "size": 450.0,
               "power": 260.0, "temperature": 2900} for k in range(count)]
    lights.append({"type": "area", "location": [cx - 0.8 * size, y0 - 2.2 * size, cz + 0.8 * size],
                   "target": target, "size": 1.4 * size, "power": 40 * scale, "temperature": 3200})
    extra += _leds(parts)
    return {"lights": lights, "world": {"type": "colour", "colour": [0.012, 0.010, 0.008], "strength": 1.0},
            "extra": extra, "hidden": [], "exposure": -0.3}


def _room_box(walls: list[Part], box: tuple) -> tuple:
    """The floor's extent: round the furniture (and in front of it, where the camera stands), and the room's walls."""
    size = _size(box)
    found = [box[0] - 2 * size, box[1] + 2 * size, box[2] - 4 * size, box[3] + 105.0, 0.0, max(box[5] + 900, 2600.0)]
    for wall in walls:
        x0, x1, y0, y1, _, z1 = wall.box()
        found = [min(found[0], x0), max(found[1], x1), min(found[2], y0), max(found[3], y1), 0.0, max(found[5], z1)]
    return tuple(found)


def _leds(parts: list[Part]) -> list[dict[str, Any]]:
    """An LED strip under every wall unit (a cabinet hanging above the worktop): along its front, under its bottom."""
    owners: dict[str, list[Part]] = {}
    for part in parts:
        if part.owner and part.kind in ("board", "front"):
            owners.setdefault(part.owner, []).append(part)
    strips = []
    for owner, members in owners.items():
        x0, x1, y0, _, z0, _ = bounds(members)
        if not 1200.0 <= z0 <= 2200.0:
            continue
        vertices, triangles = _box_mesh(x0 + 30.0, x1 - 30.0, y0 + 25.0, y0 + 45.0, z0 - 8.0, z0 - 2.0)
        strips.append({"name": f"led_{owner}", "look": "led", "vertices": vertices, "triangles": triangles})
    return strips


# ---------------------------------------------------------------------------------------------- the scene file
@dataclass(frozen=True)
class Options:
    light: str = "studio"
    camera: str = "three_quarter"           # or "batch": the BATCH views
    quality: str = "normal"
    device: str = "auto"
    width: int = 0                          # 0: the quality's

    def __post_init__(self) -> None:
        if self.light not in LIGHTS:
            raise ValueError(f"light: one of {', '.join(LIGHTS)}")
        if self.camera not in CAMERAS + ("batch",):
            raise ValueError(f"camera: one of {', '.join(CAMERAS)}, batch")
        if self.quality not in QUALITIES:
            raise ValueError(f"quality: one of {', '.join(QUALITIES)}")
        if self.device not in DEVICES:
            raise ValueError(f"device: one of {', '.join(DEVICES)}")

    def cameras(self) -> tuple[str, ...]:
        return BATCH if self.camera == "batch" else (self.camera,)


def scene(parts: list[Part], options: Options, outputs: list[str], textures: str, hdri: str,
          view: dict | None = None, chosen: dict[str, str] | None = None, blend: str = "",
          decors: dict[str, Decor] | None = None) -> dict[str, Any]:
    """The scene file Blender renders (``mobilya/data/render/freeniture_render.py``): every part with its looks
    (``material_look``; ``decors``: the material library by lower-case name), the stage of the light preset, one shot
    per camera (``outputs``: the image of each, in the order of ``options.cameras()``)."""
    samples, width = QUALITIES[options.quality]
    width = options.width or width
    height = int(round(width * ASPECT / 2) * 2)
    box = bounds(parts)
    lit = stage(options.light, box, parts)
    shots = [{"camera": camera(name, box, view, ASPECT), "output": output}
             for name, output in zip(options.cameras(), outputs)]
    walls = [p for p in parts if p.kind == "wall"]
    hidden = set(lit["hidden"])
    for shot in shots:                        # a wall between the camera and the furniture is left out
        hidden |= _cut_away(walls, tuple(shot["camera"]["location"]), box)
    looks = dict(LOOKS)
    items = []
    for part in parts:
        if part.name in hidden or not part.vertices:
            continue
        key, look = material_look(part.material, part.kind, chosen, decors)
        looks[key] = look
        items.append(_item(part, key, looks))
    items += lit["extra"]
    used = {i["look"] for i in items} | {e for i in items for e in (i.get("edges") or {}).values()}
    return {"format": FORMAT, "version": 1, "textures": textures, "hdri": hdri,
            "looks": {key: looks[key].to_json() for key in sorted(used)}, "items": items,
            "lights": lit["lights"], "world": lit["world"], "exposure": lit["exposure"],
            "shots": shots, "width": width, "height": height, "samples": samples, "noise": 0.02,
            "device": options.device, "blend": blend}
