"""The designs Formniture ships: a start for every workshop, each made of the same passes a user can make.

Every design is written in its text form (``design.parse``), so it can be read, changed and kept as an own design
like any other. The names are translated when shown; the stored name of a design taken from here is its English
key, so a file opened in another language still finds it. Pure Python.
"""
from dataclasses import replace

from mobilya.i18n import tr
from .design import Design, parse

SHIPPED = {
    "Shaker": "design name=Shaker frame=70; pocket tool=E12 depth=4",
    "V Shaker": "design name=\"V Shaker\" frame=70; line tool=V90 depth=5 sharp; pocket tool=E12 depth=5",
    "Arched": "design name=Arched frame=70 top=arch rise=80; line tool=V90 depth=5 sharp; pocket tool=E12 depth=5",
    "Cathedral": "design name=Cathedral frame=70 top=cathedral rise=110 shoulder=30; line tool=V90 depth=5 sharp; "
                 "pocket tool=E12 depth=5",
    "Double line": "design name=\"Double line\" frame=60; line tool=V90 depth=4 sharp; "
                   "line offset=12 tool=V90 depth=3 sharp",
    "Bead": "design name=Bead frame=70 corner=20; line tool=B12 depth=4",
    "Grooved": "design name=Grooved frame=0; grooves tool=V90 depth=3 pitch=100 through",
    "Framed grooves": "design name=\"Framed grooves\" frame=70; line tool=V90 depth=4 sharp; "
                      "grooves offset=4 tool=V90 depth=3 pitch=80",
    "Glass": "design name=Glass frame=70 corner=0; line offset=-6 tool=V90 depth=3 sharp; cutout tool=E10; "
             "pocket offset=-10 tool=E10 depth=8 face=B",
    # December 2026: the classic door: its panel's corners coved
    "Classic": "design name=Classic frame=70 corner=25 corner_style=cove; line tool=V90 depth=5 sharp; "
               "pocket tool=E12 depth=5",
}


def names() -> dict[str, str]:
    """The shipped designs' names in the interface language."""
    return {"Shaker": tr("Shaker"), "V Shaker": tr("V Shaker"), "Arched": tr("Arched"), "Cathedral": tr("Cathedral"),
            "Double line": tr("Double line"), "Bead": tr("Bead"), "Grooved": tr("Grooved"),
            "Framed grooves": tr("Framed grooves"), "Glass": tr("Glass opening"), "Classic": tr("Classic")}


def shown_name(name: str) -> str:
    """A shipped design's name in the interface language (an own design's name as it is)."""
    return names().get(name, name)


def shipped() -> dict[str, Design]:
    return {key: parse(text) for key, text in SHIPPED.items()}


def blank(name: str = "") -> Design:
    """A new design: a 70 mm frame and one V line, a start to change."""
    return replace(parse("design frame=70; line tool=V90 depth=4 sharp"), name=name)


__all__ = ["SHIPPED", "blank", "names", "shipped", "shown_name"]
