"""Every command module; importing this package registers the whole catalogue.

A new module adds its file here and nothing else (``parts``: the per-part exceptions of stage O1;
``hardware``: the catalogues of stage F; ``bound``: the bound parts of stage BP1; ``bound_joints``: their joints,
stage BP3).
"""
from . import catalogue, project, cabinets, solids, kitchen, checks, exports, parts, hardware, bound  # noqa: F401
from . import bound_joints  # noqa: F401  (stage BP3: joints of the bound parts)
from . import own_templates  # noqa: F401  (stage BP5: the workshop's own templates, boxes of faces)
from . import operations  # noqa: F401  (October 2026: grooves, rabbets and holes on single parts, their templates)
from . import canvas  # noqa: F401  (the furniture canvas: design without a template)
from . import assistant  # noqa: F401  (November 2026: one spoken sentence, one command)
from . import render  # noqa: F401  (November 2026: a photo-like image of the design, by Blender)
from . import materials  # noqa: F401  (November 2026: materials by type and colour, by what is said)
from . import shapes  # noqa: F401  (November 2026: a board's own shape, drawn in the Sketcher)
