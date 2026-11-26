"""Formniture: the door designer beside Freeniture (November 2026).

A design is a door's machining in its own terms (frame widths, the shape of the line at the top and the bottom, the
passes of the tools along it), so one design fits a door of any size. It is kept on a Freeniture door as that door's
part exception ``design`` (``domain.design.normalise``): saved, undone, copied and exported with the cabinet like
every other exception. ``domain`` and ``services`` import neither FreeCAD nor Qt; ``cad`` turns a design into solids
and ``ui`` is the workbench. Translations, units, the panel's look and the command layer are Freeniture's own.
"""
NAME = "Formniture"
