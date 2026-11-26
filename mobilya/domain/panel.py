from dataclasses import dataclass
import math

from mobilya.i18n import tr

GEOMETRY_TOLERANCE_MM = 1e-6


@dataclass(frozen=True)
class Panel:
    length: float
    width: float
    thickness: float

    def __post_init__(self) -> None:
        for name, value in vars(self).items():
            if isinstance(value, bool) or not isinstance(value, (float, int)):
                raise ValueError(tr("{name}: a numeric value in mm is required.", name=name))
            if not math.isfinite(value) or value <= 0:
                raise ValueError(tr("{name}: a positive, finite value in mm is required.", name=name))

    @property
    def volume_mm3(self) -> float:
        return self.length * self.width * self.thickness
