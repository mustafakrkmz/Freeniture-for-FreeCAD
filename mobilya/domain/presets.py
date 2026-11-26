"""Ready-made starting points. Values are common workshop sizes, not standards."""
from dataclasses import dataclass, field

from mobilya.i18n import tr
from .cabinet import Cabinet


@dataclass(frozen=True)
class Preset:
    key: str
    name: str
    description: str
    spec: dict = field(default_factory=dict)
    elevation: float = 0.0   # default Z placement (upper wall cabinets hang)

    @property
    def title(self) -> str:
        return tr(self.name)

    @property
    def summary(self) -> str:
        return tr(self.description)

    def cabinet(self, **overrides) -> Cabinet:
        return Cabinet(**{**self.spec, **overrides})


PRESETS = (
    Preset("carcass", "Empty carcass (with shelves)", "Basic carcass without doors, two shelves.", {}),
    Preset("kitchen_base", "Kitchen base cabinet", "Plinth, one door, one shelf.",
           dict(width=600, height=820, depth=560, plinth_height=100, door_count=1, shelf_count=1)),
    Preset("kitchen_drawer_base", "Kitchen drawer base", "Plinth, three equal drawers.",
           dict(width=600, height=820, depth=560, plinth_height=100, shelf_count=0, drawer_count=3)),
    Preset("kitchen_combo_base", "Kitchen base (drawer + door)",
           "Plinth; a drawer on top, one door and a shelf below.",
           dict(width=600, height=820, depth=560, plinth_height=100, drawer_count=1, drawer_height=170,
                drawer_position="top", door_count=1, shelf_count=1)),
    Preset("kitchen_wall", "Kitchen wall cabinet", "Hangs on the wall; one door, two shelves.",
           dict(width=600, height=720, depth=320, door_count=1, shelf_count=2), elevation=1450),
    Preset("bookcase", "Bookcase", "No doors, plinth, five shelves.",
           dict(width=800, height=2000, depth=300, plinth_height=60, plinth_setback=20, shelf_count=5)),
    Preset("wardrobe", "Wardrobe carcass", "Two doors, plinth, one top shelf.",
           dict(width=800, height=2200, depth=600, plinth_height=80, door_count=2, shelf_count=1)),
    Preset("nightstand", "Nightstand", "Three equal drawers.",
           dict(width=450, height=500, depth=400, shelf_count=0, drawer_count=3, plinth_height=50,
                plinth_setback=20)),
    Preset("tv_unit", "TV unit", "Low, two doors.",
           dict(width=1200, height=500, depth=400, plinth_height=60, door_count=2, shelf_count=0)),
    Preset("shaker_base", "Shaker kitchen base", "Framed (shaker) door with a knob, on adjustable legs.",
           dict(width=600, height=820, depth=560, plinth_height=100, base_type="legs", door_count=1, shelf_count=1,
                door_style="framed", front_thickness=20, handle_type="knob")),
    Preset("handleless_wall", "Handle-less wall cabinet", "Push to open, two doors, wide-angle hinges.",
           dict(width=800, height=720, depth=320, door_count=2, shelf_count=2, handle_type="push", hinge_angle=165),
           elevation=1450),
    Preset("inset_sideboard", "Inset sideboard", "Inset fronts on levelling feet: a drawer on top, two doors.",
           dict(width=1200, height=800, depth=450, plinth_height=20, base_type="legs", leg_model="leveller",
                door_overlay="inset", drawer_count=1, drawer_height=160, drawer_position="top", door_count=2,
                shelf_count=1)),
    Preset("profile_drawers", "Drawer unit with edge profiles", "Three equal drawers with aluminium edge pulls, "
           "half-overlay fronts.",
           dict(width=600, height=720, depth=560, shelf_count=0, drawer_count=3, handle_type="profile",
                door_overlay="half")),
    Preset("corner_base", "L-shaped corner base", "Kitchen corner: two 900 mm arms, bi-fold doors, a shelf; the "
           "run continues on the other wall.",
           dict(width=900, corner_width=900, height=820, depth=560, plinth_height=100, corner_type="l_shape",
                corner_side="right", door_count=2, shelf_count=1)),
    Preset("blind_corner_base", "Blind corner base", "Kitchen corner: the left part hides behind the other run, a "
           "blind panel and a corner filler; one door.",
           dict(width=1100, height=820, depth=560, plinth_height=100, corner_type="blind", corner_side="left",
                blind_width=578, corner_filler=50, door_count=1, shelf_count=1)),
    # Stage K+: corner wall cabinets; in a room they go into the corner and the wall run turns there.
    Preset("corner_wall", "L-shaped corner wall cabinet", "Hangs in the corner: two 600 mm arms, bi-fold doors, two "
           "shelves; the wall run continues on the other wall.",
           dict(width=600, corner_width=600, height=720, depth=320, corner_type="l_shape", corner_side="right",
                door_count=2, shelf_count=2), elevation=1450),
    Preset("blind_corner_wall", "Blind corner wall cabinet", "Hangs in the corner: the right part hides behind the "
           "wall cabinets of the other wall, a blind panel and a corner filler; one door.",
           dict(width=800, height=720, depth=320, corner_type="blind", corner_side="right", blind_width=338,
                corner_filler=50, door_count=1, shelf_count=2), elevation=1450),
    Preset("open_bookcase", "Open bookcase with partitions", "No doors, no back: three bays, fixed shelves and a "
           "back rail to fix it to the wall.",
           dict(width=1200, height=1800, depth=350, plinth_height=60, plinth_setback=20, partition_count=2,
                shelf_count=4, shelf_support="fixed", back_type="none")),
    Preset("wardrobe_partition", "Wardrobe with partition", "Two bays with a door each: one top shelf on the "
           "hanging side, five shelves on the other; back in a groove.",
           dict(width=1000, height=2200, depth=600, plinth_height=80, partition_count=1, door_count=1,
                shelf_count=1, bay_shelves=(1, 5), back_type="groove")),
    # October 2026: a sliding wardrobe (two doors on a double track; a full-height hanging bay on the left, shelves
    # on the right).
    Preset("sliding_wardrobe", "Sliding-door wardrobe, 2 doors",
           "Two sliding doors on a double track: a full-height hanging bay and shelves.",
           dict(width=1800, height=2200, depth=650, plinth_height=80, partition_count=1, door_count=2,
                door_system="sliding", shelf_count=0, bay_shelves=(0, 4), back_type="groove",
                gap_fittings=("1001:rail",))),
    # Three sliding doors: a hanging bay, a narrower middle bay of shelves with two drawers inside (narrower than the
    # 778 mm an open door leaves, so they come out), and a bay with a shelf and a rail for jackets and shirts.
    Preset("sliding_wardrobe_3", "Sliding-door wardrobe, 3 doors",
           "Three sliding doors: hanging, shelves with two drawers inside, and a rail for jackets.",
           dict(width=2400, height=2160, depth=650, plinth_height=80, partition_count=2, bay_widths=(800, 700),
                door_count=3, door_system="sliding", shelf_count=0, bay_shelves=(0, 4, 1), back_type="groove",
                gap_fittings=("1001:rail", "3002:rail"), gap_drawers=(2001, 2002))),
    # October 2026: a handleless drawer base on Gola profiles.
    Preset("gola_drawer_base", "Gola drawer base (handleless)", "Three drawers on Gola channel profiles, no handles.",
           dict(width=600, height=820, depth=560, plinth_height=100, shelf_count=0, drawer_count=3,
                handle_type="gola")),
    # October 2026: listed first by GROUPS; last here, so the older templates keep their places.
    Preset("carcass_bare", "Empty carcass (no shelves)", "Basic carcass without doors or shelves.",
           dict(shelf_count=0)),
    # November 2026: the furniture of a home on the cabinet side (a table's or a bed's body, see Cabinet.body); every
    # cabinet setting, the part page, the holes and the lists work for them as for any cabinet.
    Preset("desk", "Desk", "A top on two side panels, a modesty panel at the back.",
           dict(body="table", width=1200, height=750, depth=600, shelf_count=0, back_rail_height=350)),
    Preset("panel_table", "Dining table with panel legs", "A top on two side panels, rails under it at the front "
           "and the back.",
           dict(body="table", width=1600, height=750, depth=900, shelf_count=0, back_rail_height=100,
                front_rail_height=100)),
    Preset("dining_table", "Dining table on legs", "A top past every edge on aprons, four solid wood conical legs "
           "with metal tips.",
           dict(body="table", width=1600, height=760, depth=900, shelf_count=0, base_type="legs",
                leg_model="cone_tip", plinth_height=640, back_rail_height=84, front_rail_height=84,
                top_front_overhang=40, top_back_overhang=40, top_left_overhang=40, top_right_overhang=40)),
    Preset("coffee_table", "Coffee table", "A low open box on conical legs: the top and a shelf below, open at the "
           "front and the back.",
           dict(width=1000, height=420, depth=600, shelf_count=0, back_type="none", back_rail_height=0,
                base_type="legs", leg_model="cone", plinth_height=150)),
    Preset("bench", "Bench", "A seat on two side panels with rails under it and a shoe shelf.",
           dict(body="table", width=1200, height=450, depth=350, shelf_count=1, shelf_support="fixed",
                back_rail_height=80, front_rail_height=80)),
    Preset("wall_shelf", "Wall shelf", "Hangs on the wall: an open box with a rail at the back to fix it.",
           dict(width=800, height=300, depth=220, shelf_count=0, back_type="none", back_rail_height=60),
           elevation=1500),
    Preset("bed_double", "Double bed (160×200)", "No top: the mattress lies on the bottom between the sides, a "
           "footboard and a headboard; on conical legs.",
           dict(body="bed", width=1636, height=420, depth=2036, base_type="legs", leg_model="cone",
                plinth_height=200, front_rail_height=202, headboard_height=700)),
    Preset("bed_single", "Single bed (90×200)", "No top: the mattress lies on the bottom between the sides, a "
           "footboard and a headboard; on conical legs.",
           dict(body="bed", width=936, height=420, depth=2036, base_type="legs", leg_model="cone",
                plinth_height=200, front_rail_height=202, headboard_height=600)),
    Preset("chest_of_drawers", "Chest of drawers", "Four equal drawers on conical legs.",
           dict(width=900, height=860, depth=450, shelf_count=0, drawer_count=4, base_type="legs",
                leg_model="cone", plinth_height=120)),
    # November 2026 (interior layout): the two lowest gaps split by an intermediate upright standing on the
    # two lowest shelves (made fixed for it): two drawers at the bottom, two doors above them, open shelves on top.
    Preset("bookcase_split", "Bookcase with drawers and doors", "Two drawers and two doors in the lower gaps, "
           "split by intermediate uprights; open shelves above.",
           dict(width=900, height=2000, depth=400, plinth_height=60, plinth_setback=20, shelf_count=4,
                fixed_shelves=("shelf_01", "shelf_02"), splits=("B1G1 x = =", "B1G2 x = ="),
                space_doors=("B1G2.1", "B1G2.2"), space_drawers=("B1G1.1", "B1G1.2"), gap_drawer_front="overlay")),
    # November 2026: the four kinds of kitchen base the owner's list offers: doors, a drawer and doors, 3 and 4 drawers
    # (last here, so the older templates keep their places).
    Preset("kitchen_drawer_base_4", "Kitchen drawer base, 4 drawers", "Plinth, four equal drawers.",
           dict(width=600, height=820, depth=560, plinth_height=100, shelf_count=0, drawer_count=4)),
)
PRESETS_BY_KEY = {preset.key: preset for preset in PRESETS}

# October 2026: the templates by what they are for, the way the form's list shows them; November 2026: the list is a
# menu with a submenu per group, "-" a line between templates of one group.
SEPARATOR = "-"
GROUPS = (
    ("Empty starts", ("carcass_bare", "carcass")),
    ("Kitchen", ("kitchen_base", "kitchen_combo_base", "kitchen_drawer_base", "kitchen_drawer_base_4")),
    ("Kitchen wall cabinets", ("kitchen_wall", SEPARATOR, "corner_wall", "blind_corner_wall")),
    ("Kitchen corners", ("corner_base", "blind_corner_base")),
    ("Wardrobes", ("wardrobe", "sliding_wardrobe")),
    ("Bookcases and shelves", ("bookcase", "bookcase_split", "wall_shelf")),
    ("Bedroom and living room", ("bed_double", "nightstand", "chest_of_drawers", "tv_unit")),
    ("Tables, desks and benches", ("desk", "panel_table", "dining_table", "bench")),
)
# November 2026: templates a few settings away from one in the list (the owner: "kept out for now"). They still make
# the cabinets of older files and the agent's commands; the list does not offer them.
HIDDEN = ("shaker_base", "gola_drawer_base", "handleless_wall", "wardrobe_partition", "sliding_wardrobe_3",
          "open_bookcase", "bed_single", "profile_drawers", "inset_sideboard", "coffee_table")


def listed(keys) -> tuple:
    """A group's templates without its lines."""
    return tuple(key for key in keys if key != SEPARATOR)
