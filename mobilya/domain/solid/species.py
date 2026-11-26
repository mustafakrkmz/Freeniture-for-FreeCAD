"""Wood species: density, price per m³, movement and stiffness.

The shipped values sit in ``data/materials.json`` next to the sheets and are overridable per
computer like sheet prices. Values are typical air-dried (12 % moisture) figures from the wood
handbooks; a workshop should check them against its own timber merchant.
"""
from dataclasses import dataclass
import math

from mobilya.i18n import tr

# Seasonal moisture swing indoors (heated winter ↔ humid summer), in % moisture content.
SEASONAL_MOISTURE_CHANGE = 4.0


@dataclass(frozen=True)
class WoodSpecies:
    name: str
    density: float = 650.0          # kg/m³ at 12 % moisture
    price: float = 0.0              # per m³ of rough (bought) timber
    movement: float = 0.0030        # tangential (flat-sawn) width change per 1 % moisture change
    modulus: float = 10000.0        # modulus of elasticity along the grain, N/mm²
    known: bool = True              # False: not in the catalogue, typical values were used

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip() or len(self.name) > 120:
            raise ValueError(tr("A wood species needs a name of 1–120 characters."))
        for field, low, high in (("density", 100, 1500), ("movement", 0.0, 0.02), ("modulus", 1000, 30000)):
            value = getattr(self, field)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) \
                    or not low <= value <= high:
                raise ValueError(tr("Wood species {name}: {field} must be between {low} and {high}.",
                                    name=self.name, field=field, low=f"{low:g}", high=f"{high:g}"))
        if isinstance(self.price, bool) or not isinstance(self.price, (int, float)) or not math.isfinite(self.price) \
                or self.price < 0:
            raise ValueError(tr("Wood species {name}: the price cannot be negative.", name=self.name))

    def seasonal_movement(self, width: float, moisture_change: float = SEASONAL_MOISTURE_CHANGE) -> float:
        """Width change in mm of a flat-sawn board of this width over a season."""
        return width * self.movement * moisture_change


# Shipped defaults (also in data/materials.json); Turkish trade names as the sheets use.
DEFAULT_SPECIES = (
    WoodSpecies("Meşe", 720, 0, 0.00365, 11000),        # European/white oak
    WoodSpecies("Kayın", 720, 0, 0.00431, 14000),       # beech
    WoodSpecies("Dişbudak", 690, 0, 0.00274, 12000),    # ash
    WoodSpecies("Ceviz", 640, 0, 0.00274, 11500),       # walnut
    WoodSpecies("Kiraz", 580, 0, 0.00248, 10000),       # cherry
    WoodSpecies("Akçaağaç", 700, 0, 0.00353, 12500),    # hard maple
    WoodSpecies("Kestane", 560, 0, 0.00234, 8500),      # chestnut
    WoodSpecies("Çam", 520, 0, 0.0029, 9500),           # Scots pine (tangential ~8 % green→dry over ~28 % FSP)
)
DEFAULT_SPECIES_NAME = "Meşe"

# Colours for the 3D model (RGB 0–1); other species use a neutral wood tone.
SPECIES_COLORS = {
    "meşe": (0.80, 0.64, 0.42), "kayın": (0.86, 0.70, 0.52), "dişbudak": (0.88, 0.78, 0.60),
    "ceviz": (0.45, 0.31, 0.21), "kiraz": (0.72, 0.45, 0.30), "akçaağaç": (0.92, 0.84, 0.68),
    "kestane": (0.66, 0.48, 0.30), "çam": (0.93, 0.80, 0.56),
}
DEFAULT_COLOR = (0.82, 0.66, 0.45)


def species_color(name: str) -> tuple[float, float, float]:
    return SPECIES_COLORS.get(name.strip().casefold(), DEFAULT_COLOR)


# The model cuts screw slots (and the gap behind an arm chair's seat) for a wood's movement before any catalogue is
# known: from the built-in table, and for a wood it does not know from the most mobile one it knows (generous slots
# do no harm; the checks compare with the catalogue's own value and say when more is needed).
UNKNOWN_MOVEMENT = max(species.movement for species in DEFAULT_SPECIES)


def design_movement(name: str) -> float:
    """The movement coefficient the model sizes slots and gaps with (see UNKNOWN_MOVEMENT)."""
    wood = find_species(DEFAULT_SPECIES, name)
    return wood.movement if wood.known else UNKNOWN_MOVEMENT


def find_species(catalogue: tuple | list, name: str) -> WoodSpecies:
    """The catalogue entry by name (case-insensitive); unknown names get typical values."""
    wanted = name.strip().casefold()
    for species in catalogue:
        if species.name.strip().casefold() == wanted:
            return species
    return WoodSpecies(name.strip() or DEFAULT_SPECIES_NAME, known=False)
