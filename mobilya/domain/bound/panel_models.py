"""Panel models ("levha modeli", stage BP1): what turns a bound part into a real board.

A panel model is a board as the workshop buys and finishes it: material and thickness, which edges get an edge band
(``L1``/``L2`` along the board's length — ``L1`` the visible one —, ``W1``/``W2`` at its ends) and how thick, the
direction of the decor or grain, and which large face is the good (reference) face. The defaults come from the sheets
of the material catalogue (stage F: the shipped sheets and the material libraries the user chose); the workshop keeps
its own models next to its prices. A bound part keeps a **copy** of its model, so a file builds the same everywhere
and after the library changes (like a cabinet's hardware system, stage F). Pure Python: no FreeCAD, no Qt.
"""
from dataclasses import asdict, dataclass, replace
import math
import re
from typing import Any, Iterable

from mobilya.i18n import tr

FORMAT = "mobilya-panel-models"
VERSION = 1
EDGE_NAMES = ("L1", "L2", "W1", "W2")
GRAINS = ("length", "width", "none")
REFERENCES = ("far", "near")        # the good face: away from the placing face, or towards it
THICKNESS = (3.0, 80.0)             # mm: a bound part's board
MAX_BAND = 5.0
KEY = re.compile(r"[a-z0-9][a-z0-9_]{0,59}")
MAX_TEXT = 120
# Boards of the catalogue that are no carcass board (worktops are made by the kitchen, stage K).
NOT_PANELS = ("tezgah", "tezgâh", "worktop", "arbeitsplatte")
THIN = 12.0                         # thinner boards (backs, drawer bottoms) get no edge band by default
DEFAULT_BAND = 0.8


def _text(value: Any, name: str, maximum: int = MAX_TEXT) -> str:
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > maximum:
        raise ValueError(tr("Panel model: {field} must be a text of 1–{maximum} characters.", field=name,
                            maximum=maximum))
    return value.strip()


@dataclass(frozen=True)
class PanelModel:
    key: str = "suntalam_18"
    name: str = "Suntalam 18 mm"
    material: str = "Suntalam"
    thickness: float = 18.0
    band: float = DEFAULT_BAND                                  # edge band thickness, mm (0: no band)
    edges: tuple[bool, bool, bool, bool] = (True, False, False, False)   # L1, L2, W1, W2 banded
    grain: str = "none"                                         # decor along the board's length / width / none
    reference: str = "far"                                      # good face away from / towards the placing face
    source: str = ""                                            # "catalogue" for a default, "" the workshop's own

    def __post_init__(self) -> None:
        if not isinstance(self.key, str) or not KEY.fullmatch(self.key):
            raise ValueError(tr("Panel model: the key must be lower-case letters, digits and _ (at most 60)."))
        object.__setattr__(self, "name", _text(self.name, tr("name"), 80))
        object.__setattr__(self, "material", _text(self.material, tr("material")))
        from mobilya.domain.material_names import current
        if current(self.material) != self.material:      # December 2026: a maker's decor name of before
            old = self.material
            object.__setattr__(self, "material", current(old))
            if self.name.casefold().startswith(old.casefold()):
                object.__setattr__(self, "name", _text(self.material + self.name[len(old):], tr("name"), 80))
        thickness = self.thickness
        if isinstance(thickness, bool) or not isinstance(thickness, (int, float)) or not math.isfinite(thickness) \
                or not THICKNESS[0] <= thickness <= THICKNESS[1]:
            raise ValueError(tr("The board thickness must be {low}–{high} mm.", low=f"{THICKNESS[0]:g}",
                                high=f"{THICKNESS[1]:g}"))
        object.__setattr__(self, "thickness", float(thickness))
        band = self.band
        if isinstance(band, bool) or not isinstance(band, (int, float)) or not math.isfinite(band) \
                or not 0 <= band <= MAX_BAND:
            raise ValueError(tr("The edge band must be 0–{maximum} mm thick.", maximum=f"{MAX_BAND:g}"))
        object.__setattr__(self, "band", float(band))
        edges = tuple(self.edges) if isinstance(self.edges, (list, tuple)) else ()
        if len(edges) != 4 or any(not isinstance(e, bool) for e in edges):
            raise ValueError(tr("Panel model: the banded edges are four yes/no values (L1, L2, W1, W2)."))
        object.__setattr__(self, "edges", edges)
        if self.grain not in GRAINS:
            raise ValueError(tr("Panel model: the grain runs along the length, along the width or not at all."))
        if self.reference not in REFERENCES:
            raise ValueError(tr("Panel model: the reference face is the far or the near face."))
        if not isinstance(self.source, str):
            object.__setattr__(self, "source", "")

    @property
    def banded(self) -> bool:
        return self.band > 0 and any(self.edges)

    def to_json(self) -> dict[str, Any]:
        data = asdict(self)
        data["edges"] = list(self.edges)
        if not data["source"]:
            data.pop("source")
        return data

    @classmethod
    def from_json(cls, data: Any) -> "PanelModel":
        if isinstance(data, PanelModel):
            return data
        if not isinstance(data, dict):
            raise ValueError(tr("The panel model could not be read."))
        known = set(cls.__dataclass_fields__)
        unknown = set(data) - known
        if unknown:
            raise ValueError(tr("Panel model: unknown fields {names}.", names=", ".join(sorted(unknown))))
        values = dict(data)
        if isinstance(values.get("edges"), list):
            values["edges"] = tuple(values["edges"])
        try:
            return cls(**values)
        except TypeError as exc:
            raise ValueError(tr("The panel model could not be read.")) from exc


DEFAULT_MODEL = PanelModel(source="catalogue")


def slug(text: str) -> str:
    folded = text.translate(str.maketrans("çğıöşüâîûÇĞİÖŞÜÂÎÛ", "cgiosuaiuCGIOSUAIU")).lower()
    return re.sub(r"[^a-z0-9]+", "_", folded).strip("_") or "panel"


def model_key(material: str, thickness: float) -> str:
    return f"{slug(material)}_{thickness:g}".replace(".", "_")[:60]


def from_sheet(sheet: Any) -> PanelModel:
    """The default model of a catalogue sheet: the front edge (L1) banded on boards of 12 mm and more."""
    thick = float(sheet.thickness) >= THIN
    return PanelModel(model_key(sheet.material, sheet.thickness), f"{sheet.material} {float(sheet.thickness):g} mm",
                      sheet.material, float(sheet.thickness), DEFAULT_BAND if thick else 0.0,
                      (thick, False, False, False), "length" if getattr(sheet, "grain", False) else "none", "far",
                      "catalogue")


def is_panel_sheet(sheet: Any) -> bool:
    name = str(getattr(sheet, "material", "")).casefold()
    return (THICKNESS[0] <= float(sheet.thickness) <= 40.0 and getattr(sheet, "kind", "") != "compact"
            and not any(word in name for word in NOT_PANELS))


def catalogue_models(sheets: Iterable[Any]) -> list[PanelModel]:
    """The default models of the catalogue's boards (one per material and thickness)."""
    models: dict[str, PanelModel] = {}
    for sheet in sheets:
        if is_panel_sheet(sheet):
            model = from_sheet(sheet)
            models.setdefault(model.key, model)
    return sorted(models.values(), key=lambda m: (m.material.casefold(), m.thickness))


def merged(defaults: Iterable[PanelModel], own: Iterable[PanelModel]) -> list[PanelModel]:
    """The library: the catalogue's models with the workshop's own (an own model with a default's key wins)."""
    result = {model.key: model for model in defaults}
    for model in own:
        result[model.key] = replace(model, source="")
    return sorted(result.values(), key=lambda m: (m.material.casefold(), m.thickness, m.name.casefold()))


def find(models: Iterable[PanelModel], key: str) -> PanelModel | None:
    return next((model for model in models if model.key == key), None)


def library_data(models: Iterable[PanelModel], name: str = "") -> dict[str, Any]:
    return {"format": FORMAT, "version": VERSION, "name": name,
            "models": [replace(model, source="").to_json() for model in models]}


def read_library(data: Any) -> list[PanelModel]:
    """A panel model file: strict (unknown fields and doubled keys refused)."""
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise ValueError(tr("This is not a Freeniture panel model file."))
    if not isinstance(data.get("models"), list):
        raise ValueError(tr("The panel model could not be read."))
    models = [replace(PanelModel.from_json(item), source="") for item in data["models"]]
    keys = [model.key for model in models]
    if len(set(keys)) != len(keys):
        raise ValueError(tr("The panel model file names a key twice."))
    return models


@dataclass(frozen=True)
class ImportResult:
    added: tuple[str, ...]
    replaced: tuple[str, ...]
    conflicts: tuple[str, ...]          # same key, other values: left as they were (no replace)
    unchanged: tuple[str, ...]
    models: tuple[PanelModel, ...]      # the workshop's own models afterwards


def import_models(own: Iterable[PanelModel], incoming: Iterable[PanelModel], replace_existing: bool = False
                  ) -> ImportResult:
    """Add a file's models to the workshop's own; a model with a known key and other values is never replaced
    silently (only with ``replace_existing``)."""
    current = {model.key: model for model in own}
    added, replaced, conflicts, unchanged = [], [], [], []
    for model in incoming:
        old = current.get(model.key)
        if old is None:
            current[model.key] = model
            added.append(model.key)
        elif old == model:
            unchanged.append(model.key)
        elif replace_existing:
            current[model.key] = model
            replaced.append(model.key)
        else:
            conflicts.append(model.key)
    return ImportResult(tuple(added), tuple(replaced), tuple(conflicts), tuple(unchanged),
                        tuple(sorted(current.values(), key=lambda m: m.key)))
