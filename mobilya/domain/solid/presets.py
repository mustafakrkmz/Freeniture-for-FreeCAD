"""Ready-made solid-wood pieces: two to four per type. Common workshop sizes, not standards."""
from dataclasses import dataclass, field

from mobilya.i18n import tr
from .model import SolidFurniture


@dataclass(frozen=True)
class SolidPreset:
    key: str
    kind: str
    name: str
    description: str
    spec: dict = field(default_factory=dict)

    @property
    def title(self) -> str:
        return tr(self.name)

    @property
    def summary(self) -> str:
        return tr(self.description)

    def furniture(self, **overrides) -> SolidFurniture:
        return SolidFurniture(**{"kind": self.kind, **self.spec, **overrides})


TABLE = dict(kind="table")
COFFEE = dict(height=420, top_thickness=25, leg_size=45, foot_size=28, apron_height=70, rail_thickness=20,
              apron_setback=4, end_overhang=40, overhang=40, plank_width=150, stretcher_height=40,
              stretcher_thickness=20, slat_thickness=18)
CHAIR = dict(length=460, width=480, height=900, seat_height=450, top_thickness=20, plank_width=150, end_overhang=10,
             overhang=20, leg_size=42, foot_size=28, back_leg_depth=48, apron_height=70, rail_thickness=22,
             apron_setback=3, stretchers="sides", stretcher_elevation=150, stretcher_height=30,
             stretcher_thickness=20, back_angle=10, back_style="slats", back_count=3, back_slat_width=50,
             back_slat_thickness=10, back_rail_height=60)
BENCH = dict(height=450, top_thickness=32, leg_size=50, foot_size=32, apron_height=70, rail_thickness=22,
             end_overhang=100, overhang=25, plank_width=180, stretcher_elevation=100)
# Stage D+: trestle tables (posts leg_size × post_width, bearers apron_height high, one stretcher through the posts).
TRESTLE = dict(kind="trestle", height=750, top_thickness=32, plank_width=180, leg_size=55, post_width=130,
               foot_height=75, apron_height=70, overhang=80, end_overhang=250, stretcher_elevation=250,
               stretcher_height=100, stretcher_thickness=40, top_fixing="figure8")

SOLID_PRESETS = (
    SolidPreset("dining_table_4", "table", "Dining table for 4", "1400 × 800 mm, square legs, figure-8 fasteners.",
                dict(length=1400, width=800, height=750)),
    SolidPreset("dining_table_6", "table", "Dining table for 6",
                "1800 × 900 mm, 60 mm legs with an H stretcher, wooden buttons.",
                dict(length=1800, width=900, height=750, top_thickness=30, leg_size=60, apron_height=110,
                     end_overhang=100, overhang=70, stretchers="h", stretcher_elevation=130, top_fixing="buttons")),
    SolidPreset("work_table", "table", "Work table / desk", "1200 × 650 mm, legs tapered on the inside faces.",
                dict(length=1200, width=650, height=740, top_thickness=26, leg_size=45, leg_shape="tapered",
                     foot_size=28, apron_height=90, rail_thickness=20, apron_setback=4, end_overhang=50,
                     overhang=40, plank_width=150)),
    SolidPreset("farmhouse_table", "table", "Farmhouse table", "2000 × 950 mm, turned legs, stretchers all round.",
                dict(length=2000, width=950, height=760, top_thickness=35, plank_width=190, leg_size=80,
                     leg_shape="turned", foot_size=50, apron_height=120, rail_thickness=25, apron_setback=8,
                     end_overhang=120, overhang=60, stretchers="box", stretcher_elevation=150, stretcher_height=50,
                     stretcher_thickness=25, top_fixing="buttons")),
    SolidPreset("coffee_table_shelf", "coffee_table", "Coffee table with shelf",
                "1100 × 600 mm, a slatted lower shelf.",
                dict(COFFEE, length=1100, width=600, shelf_height=150, stretchers="box")),
    SolidPreset("coffee_table_square", "coffee_table", "Square coffee table", "800 × 800 mm, tapered legs.",
                dict(COFFEE, length=800, width=800, height=400, leg_size=50, leg_shape="tapered", foot_size=30,
                     end_overhang=50, overhang=50)),
    SolidPreset("coffee_table_turned", "coffee_table", "Coffee table, turned legs",
                "1200 × 650 mm, turned legs and a lower shelf.",
                dict(COFFEE, length=1200, width=650, height=450, leg_size=55, leg_shape="turned", foot_size=34,
                     shelf_height=160, stretchers="box", stretcher_thickness=22, rail_thickness=22, apron_setback=5)),
    SolidPreset("splayed_coffee_table", "coffee_table", "Coffee table, splayed legs",
                "1100 × 600 mm, tapered legs leaning out 6° both ways (compound angle).",
                dict(COFFEE, length=1100, width=600, leg_shape="tapered", foot_size=30, end_overhang=60, overhang=60,
                     splay_x=6, splay_y=6)),
    SolidPreset("dining_bench", "bench", "Dining bench", "1400 × 350 mm, stretchers at both ends.",
                dict(BENCH, length=1400, width=350, stretchers="sides")),
    SolidPreset("hall_bench", "bench", "Hall bench with shelf", "1000 × 380 mm, a shoe shelf below.",
                dict(BENCH, length=1000, width=380, height=460, end_overhang=60, shelf_height=180, stretchers="box",
                     stretcher_height=40, slat_width=60)),
    SolidPreset("stool_bench", "bench", "Short bench / stool", "600 × 300 mm, tapered legs.",
                dict(BENCH, length=600, width=300, leg_size=45, leg_shape="tapered", foot_size=30, end_overhang=50,
                     overhang=25, plank_width=150, rail_thickness=20, apron_setback=4)),
    SolidPreset("dining_chair_slats", "chair", "Dining chair, slatted back",
                "Seat 450 mm high, three upright slats, stretchers at the sides.", dict(CHAIR)),
    SolidPreset("kitchen_chair_rails", "chair", "Kitchen chair, rail back",
                "Turned front legs, two back rails, H stretcher.",
                dict(CHAIR, height=860, leg_shape="turned", foot_size=30, back_style="rails", back_count=2,
                     back_rail_height=70, stretchers="h")),
    SolidPreset("side_chair_tapered", "chair", "Side chair, tapered legs",
                "Tapered front legs without stretchers, five narrow slats.",
                dict(CHAIR, height=920, leg_shape="tapered", foot_size=28, stretchers="none", back_count=5,
                     back_slat_width=35, apron_height=80, back_angle=12)),
    SolidPreset("armchair_slats", "chair", "Dining armchair, slatted back",
                "580 mm wide, arms 670 mm high on the front legs, four slats.",
                dict(CHAIR, length=580, width=520, height=950, back_count=4, arm_height=670)),
    SolidPreset("armchair_turned", "chair", "Armchair, turned front legs",
                "Turned arm supports, two back rails, wedged side stretchers.",
                dict(CHAIR, length=600, width=540, height=930, leg_shape="turned", foot_size=30, back_style="rails",
                     back_count=2, back_rail_height=70, arm_height=660, arm_width=70, arm_thickness=30,
                     stretcher_height=40, stretcher_tenon="wedged")),
    SolidPreset("trestle_wedged", "trestle", "Trestle table, wedged",
                "1800 × 850 mm, the stretcher wedged through the posts.",
                dict(TRESTLE, length=1800, width=850, stretcher_tenon="wedged")),
    SolidPreset("trestle_knockdown", "trestle", "Trestle table, knock-down",
                "2000 × 900 mm, keyed (tusk) tenons: no glue, it comes apart.",
                dict(TRESTLE, length=2000, width=900, top_thickness=35, leg_size=60, post_width=150,
                     stretcher_height=110, stretcher_thickness=45, end_overhang=300, stretcher_tenon="tusk")),
    SolidPreset("trestle_bench", "trestle", "Trestle bench",
                "1400 × 340 mm, seat 450 mm high, wedged stretcher.",
                dict(TRESTLE, length=1400, width=340, height=450, top_thickness=35, plank_width=170, leg_size=45,
                     post_width=100, foot_height=60, apron_height=55, overhang=20, end_overhang=110,
                     stretcher_elevation=150, stretcher_height=70, stretcher_thickness=32, stretcher_tenon="wedged")),
)
PRESETS_BY_KEY = {preset.key: preset for preset in SOLID_PRESETS}
# What a new piece of each type starts from.
DEFAULT_PRESET = {"table": "dining_table_4", "coffee_table": "coffee_table_shelf", "bench": "dining_bench",
                  "chair": "dining_chair_slats", "trestle": "trestle_wedged"}


def presets_for(kind: str) -> list[SolidPreset]:
    return [preset for preset in SOLID_PRESETS if preset.kind == kind]


def default_for(kind: str) -> SolidFurniture:
    key = DEFAULT_PRESET.get(kind)
    return PRESETS_BY_KEY[key].furniture() if key else SolidFurniture(kind=kind)
