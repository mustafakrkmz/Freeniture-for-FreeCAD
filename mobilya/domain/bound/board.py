"""A bound part's board as the workshop reads it (stage BP1): length, width, thickness, edges, bands, grain.

The solver knows which axis of the host frame each direction (``a``, ``b``, thickness ``t``) runs along and which
way every face of the board looks (``faces``: ``a1`` … ``t2`` → (axis, sign)). With the real sizes of a copy that
is all the cut list, the labels, the edge-banding list and the CNC need: the longer of a and b is the **length**, the
edges along it (the faces at the ends of the width) are ``L1``/``L2``, ``L1`` the more visible one, the ends
``W1``/``W2``. Bands are the part's own choice of edge faces or the panel model's ``L1 L2 W1 W2``. Pure Python.

The more visible edge (quality round, October 2026): an edge lying against a face it is bound to (a wall, the side it
butts against) is hidden, so the other one is ``L1``; when both or neither lie against something, the one looking to
the front of the host, then up. The good face (``reference_face``) is the part's own choice, else found from where the
board is (``Solution.good_face``): the face away from what it lies against, the top of a lying board (its underside
above eye level), the front (else the left) face of a standing one.
"""
from dataclasses import dataclass
from typing import Any

from .spec import EDGE_FACES, BoundPart

EDGE_NAMES = ("L1", "L2", "W1", "W2")
AGAINST = 10.0           # mm: a face of the board this close to a face it is bound to (looking at it) lies against it
EYE_LEVEL = 1500.0       # mm above the floor: a lying board whose top is higher is seen from below


def against_faces(spec: BoundPart, faces: dict, planes: dict, low: tuple, high: tuple) -> frozenset:
    """The faces of a board (``low``/``high`` in the host frame) lying against a face the part is bound to: that face
    (its plane as the solver keeps it, ``planes``) looks at it from AGAINST mm or less, or the board reaches into it
    (a back in a groove)."""
    found = set()
    kept = [planes.get(ref.text()) for _, ref in spec.references()]
    for face, (axis, sign) in faces.items():
        coord = (high if sign > 0 else low)[axis]
        for plane in kept:
            if plane is None or plane["axis"] != axis or plane["sign"] != -sign:
                continue
            gap = (plane["coord"] - coord) * sign
            if -(high[axis] - low[axis]) < gap <= AGAINST + 1e-9:
                found.add(face)
    return frozenset(found)


def good_face(spec: BoundPart, faces: dict, against: frozenset, frame: Any, low: tuple, high: tuple) -> str:
    """The good face of a board: the part's own choice ("t1"/"t2") or a panel model's "near" (t1); else from where
    the board is (the panel model's "far", the default) — the face away from what it lies against; a lying board's
    top (its underside when its top is above EYE_LEVEL); a standing board's front face (its left face when it stands
    across the host's width). The cam housings go in the other face."""
    if spec.reference or spec.panel.reference != "far" or "t2" not in faces or frame is None:
        return spec.reference_face
    if ("t1" in against) != ("t2" in against):
        return "t2" if "t1" in against else "t1"
    axis, sign = faces["t2"]
    vector = [0.0, 0.0, 0.0]
    vector[axis] = float(sign)
    up = frame.direction(vector)[2]
    if abs(up) > 0.5:                       # lying: the top, or the underside above eye level
        top = "t2" if up > 0 else "t1"
        corners = [frame.world((x, y, z)) for x in (low[0], high[0]) for y in (low[1], high[1]) for z in (low[2], high[2])]
        below_eyes = max(c[2] for c in corners) <= EYE_LEVEL + 1e-9
        return top if below_eyes else ("t1" if top == "t2" else "t2")
    return "t2" if sign < 0 else "t1"       # standing: the face looking to the front (or the left) of the host


@dataclass(frozen=True)
class Board:
    spec: BoundPart
    axes: dict                          # "t", "a", "b" -> axis of the host frame
    faces: dict                         # board face -> (axis, outward sign)
    size: tuple[float, float, float]    # the copy's size along the host axes
    against: frozenset = frozenset()    # the faces lying against a face the part is bound to (hidden edges)
    good: str = ""                      # the good face found from where the board is ("" = the specification's)

    @property
    def reference_face(self) -> str:
        """The good face: the part's own choice, else where the board is (see ``Solution.good_face``)."""
        return self.good or self.spec.reference_face

    def along(self, direction: str) -> float:
        return float(self.size[self.axes[direction]]) if direction in self.axes else 0.0

    @property
    def length_direction(self) -> str:
        return "a" if self.along("a") >= self.along("b") else "b"

    @property
    def width_direction(self) -> str:
        return "b" if self.length_direction == "a" else "a"

    @property
    def length(self) -> float:
        return self.along(self.length_direction)

    @property
    def width(self) -> float:
        return self.along(self.width_direction)

    @property
    def thickness(self) -> float:
        return self.along("t")

    @property
    def thickness_axis(self) -> str:
        return "XYZ"[self.axes["t"]] if "t" in self.axes else ""

    def _visible_first(self, faces: list[str]) -> list[str]:
        def key(face: str) -> tuple:
            axis, sign = self.faces[face]
            vector = [0.0, 0.0, 0.0]
            vector[axis] = float(sign)
            return (face not in self.against, -vector[1], vector[2], -vector[0])
        return sorted(faces, key=key, reverse=True)

    def edges(self) -> dict[str, str]:
        """``{"L1": "b1", "L2": "b2", "W1": "a1", "W2": "a2"}`` for a board longer along a."""
        long_edges = self._visible_first([f"{self.width_direction}1", f"{self.width_direction}2"])
        short_edges = self._visible_first([f"{self.length_direction}1", f"{self.length_direction}2"])
        return dict(zip(EDGE_NAMES, long_edges + short_edges))

    def bands(self) -> tuple[str, ...]:
        """The banded edge faces: the part's own choice or the panel model's edges."""
        if self.spec.panel.band <= 0:
            return ()
        if self.spec.bands is not None:
            return self.spec.bands
        if not self.faces:
            return ()
        edges = self.edges()
        chosen = {edges[name] for name, on in zip(EDGE_NAMES, self.spec.panel.edges) if on}
        return tuple(face for face in EDGE_FACES if face in chosen)

    def band_counts(self) -> tuple[int, int]:
        """Banded edges running along the length and along the width (the cut list's counts)."""
        bands = set(self.bands())
        width, length = self.width_direction, self.length_direction
        return (sum(1 for face in (f"{width}1", f"{width}2") if face in bands),
                sum(1 for face in (f"{length}1", f"{length}2") if face in bands))

    def edge_flags(self) -> tuple[bool, bool, bool, bool]:
        """Banded or not, for L1, L2, W1, W2."""
        bands = set(self.bands())
        edges = self.edges()
        return tuple(edges[name] in bands for name in EDGE_NAMES)

    def grain(self) -> str:
        """"length", "width" or "" (none), as the cut list writes it."""
        chosen = self.spec.grain
        if not chosen:
            return "" if self.spec.panel.grain == "none" else self.spec.panel.grain
        if chosen == "none":
            return ""
        return "length" if chosen == self.length_direction else "width"

    @property
    def band_thickness(self) -> float:
        return self.spec.panel.band if self.bands() else 0.0

    def to_json(self) -> dict[str, Any]:
        return {"length": self.length, "width": self.width, "thickness": self.thickness,
                "length_direction": self.length_direction, "edges": self.edges() if self.faces else {},
                "bands": list(self.bands()), "grain": self.grain() or "none"}
