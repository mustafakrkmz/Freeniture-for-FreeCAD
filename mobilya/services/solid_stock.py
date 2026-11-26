"""Stock list CSV of solid-wood pieces (net and rough sizes, volumes). Never overwrites a file."""
import csv
from pathlib import Path

from mobilya.domain.solid.stock import StockRow
from mobilya.errors import FurnitureError
from mobilya.i18n import tr

FIELDS = ("part_name", "piece", "quantity", "species", "net_length", "net_width", "net_thickness",
          "rough_length", "rough_width", "rough_thickness", "net_m3", "rough_m3", "grain", "note", "part_id")


def _number(value: float) -> str:
    return format(value, ".12g")


def export_stock_csv(rows: list[StockRow], target: Path) -> str:
    if not target.is_absolute() or target.suffix.lower() != ".csv":
        raise FurnitureError(tr("An absolute .csv output path is required."))
    if not rows:
        raise FurnitureError(tr("There is no solid-wood piece to list."))
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        with target.open("x", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=FIELDS, delimiter=";")
            writer.writeheader()
            for row in rows:
                writer.writerow({
                    "part_name": row.part_name, "piece": row.piece, "quantity": row.quantity, "species": row.species,
                    "net_length": _number(row.net[0]), "net_width": _number(row.net[1]),
                    "net_thickness": _number(row.net[2]), "rough_length": _number(row.rough[0]),
                    "rough_width": _number(row.rough[1]), "rough_thickness": _number(row.rough[2]),
                    "net_m3": f"{row.net_m3:.6f}", "rough_m3": f"{row.rough_m3:.6f}", "grain": tr("along length"),
                    "note": row.note, "part_id": row.part_id})
    except FileExistsError as exc:
        raise FurnitureError(tr("The CSV file already exists; choose another name.")) from exc
    return str(target)
