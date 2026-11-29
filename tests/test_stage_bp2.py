"""Stage BP2 without Qt: from a clicked point to the face, the space around it, a bound part for it and the 3D marks;
the ``bound_space`` command; the bound part lesson's checks."""
from dataclasses import asdict, replace

import pytest

from mobilya import api
from mobilya.domain.bound import pick
from mobilya.domain.bound.geometry import Frame
from mobilya.domain.bound.scene import scene_of
from mobilya.domain.bound.solver import solve
from mobilya.domain.bound.spec import FaceRef
from mobilya.domain.cabinet import Cabinet
from mobilya.domain.room import Opening, preset
from mobilya.i18n import tr
from mobilya.services import lessons
from mobilya.settings import Settings
from tests.api_fakes import ApiCad

# Shelves 5 mm back and the top between the sides (the cabinets made before October 2026): spaces with every kind
# of bound.
OPEN = Cabinet(width=800, height=720, depth=560, plinth_height=0, door_count=0, shelf_count=2, shelf_inset=5,
               top_mount="inside")
DOOR = replace(OPEN, door_count=1)


def cabinet_model(spec: Cabinet, name: str = "Cabinet", placement: dict | None = None) -> dict:
    parts = [{"name": f"{name}_{p.role}", "label": p.display_name, "role": p.role, "size_mm": list(p.size),
              "position_mm": list(p.position), "thickness_axis": p.thickness_axis, "group": p.group}
             for p in spec.parts()]
    return {"name": name, "label": "Dolap 1", "placement": placement or {"x": 0, "y": 0, "z": 0, "rotation": 0},
            "parameters": asdict(spec), "parts": parts}


def scene_with(*models, room=None):
    return scene_of({"cabinets": list(models), "room": room})


def ref(role: str, side: str, obj: str = "Cabinet") -> FaceRef:
    return FaceRef(obj, role, side)


# ---------------------------------------------------------------------------------------------- the clicked face
def test_the_face_under_a_click_and_the_clicked_part_decides_where_faces_meet():
    scene = scene_with(cabinet_model(OPEN))
    assert pick.face_at(scene, (400, 552, 600), "Cabinet", "back").ref == ref("back", "-y")
    assert pick.face_at(scene, (400, 552.6, 600)).ref == ref("back", "-y")            # within 1 mm of the face
    # The left side's inner face and the bottom's end meet at x = 18 under the bottom's top: the clicked part wins.
    assert pick.face_at(scene, (18, 300, 10), "Cabinet", "left").ref == ref("left", "+x")
    assert pick.face_at(scene, (18, 300, 10), "Cabinet", "bottom").ref == ref("bottom", "-x")
    # A click into a shelf-pin hole (inside the side): the side's nearest face.
    assert pick.face_at(scene, (12, 37, 300), "Cabinet", "left").ref == ref("left", "+x")
    assert pick.face_at(scene, (400, 300, 5000)) is None


def test_the_space_in_an_open_cabinet_has_a_face_or_an_edge_in_every_direction():
    scene = scene_with(cabinet_model(OPEN))
    shelf = next(p for p in OPEN.parts() if p.role == "shelf_02")
    # Shelves on pins stop short of the back, the front and the sides: they still close the space they bound, and the
    # sides (not the shorter shelves) close it to the left, the right and at the open front.
    assert shelf.position[1] + shelf.size[1] < 552 and shelf.position[1] > 0 and shelf.position[0] > 18
    hit = pick.face_at(scene, (400, 552, 600), "Cabinet", "back")
    space = pick.space_at(scene, hit)
    assert space.frame == Frame() and space.host == "Cabinet"
    found = {d: (b.ref, b.how) for d, b in space.bounds.items()}
    assert found == {"-z": (ref("shelf_02", "+z"), "face"), "+z": (ref("top", "-z"), "face"),
                     "-x": (ref("left", "+x"), "face"), "+x": (ref("right", "-x"), "face"),
                     "+y": (ref("back", "-y"), "face"),
                     "-y": (ref("left", "-y"), "edge")}        # open front: the plane of the sides' front edges
    # Distances from the clicked point; the free sizes of the space.
    assert space.bounds["-z"].distance == pytest.approx(600 - 486) and space.bounds["+y"].distance == 0
    assert [space.size(axis) for axis in range(3)] == [764, 552, 216]
    lines = space.lines()
    shelf = next(p.display_name for p in OPEN.parts() if p.role == "shelf_02")
    assert lines[0] == f"{tr('Below')}: Dolap 1 ▸ {shelf} ▸ {tr('top face')} · 114 mm"
    assert lines[-1].endswith(tr("clicked"))


def test_a_door_is_looked_through_and_never_closes_the_space():
    scene = scene_with(cabinet_model(DOOR))
    door = next(p for p in DOOR.parts() if p.role == "door_1")
    front = (400, door.position[1], 600)                 # the door's outer face (-y)
    hit = pick.face_at(scene, front, "Cabinet", "door_1")
    assert hit.ref == ref("door_1", "-y") and hit.see_through
    space = pick.space_at(scene, hit)
    assert space.bounds["-y"].ref == ref("left", "-y")       # the sides' front edges, not the back of the door
    assert space.bounds["+y"].ref == ref("back", "-y") and space.bounds["-z"].ref == ref("shelf_02", "+z")
    assert all(b.ref.role != "door_1" for b in space.bounds.values())


# ---------------------------------------------------------------------------------------------- a board for it
def _space(scene, point, role):
    return pick.space_at(scene, pick.face_at(scene, point, "Cabinet", role))


def test_a_shelf_a_partition_and_a_divider_in_the_clicked_space():
    scene = scene_with(cabinet_model(OPEN))
    space = _space(scene, (400, 552, 600), "back")
    shelf = pick.propose(space, "shelf")
    assert shelf.layout.mode == "spread" and shelf.label == tr("Shelf") and shelf.thickness == 18
    solution = solve(scene, shelf, new=True)
    assert solution.ok and solution.copies[0].size == (764, 552, 18)
    assert solution.copies[0].position[2] == pytest.approx(486 + (216 - 18) / 2)       # in the middle
    three = solve(scene, pick.propose(space, "shelf", count=3), new=True)
    zs = [c.position[2] for c in three.copies]
    gap = (216 - 3 * 18) / 4
    assert zs == pytest.approx([486 + gap, 486 + 2 * gap + 18, 486 + 3 * gap + 36])
    partition = solve(scene, pick.propose(space, "partition"), new=True)
    assert partition.copies[0].size == (18, 552, 216) and partition.copies[0].position[0] == pytest.approx(391)
    # A divider is parallel to the clicked back, a board: it never doubles it (November 2026), it goes into the space.
    assert pick.default_placing(space, "divider") == "spread"
    divider_spec = pick.propose(space, "divider", "face")                # on the back only when asked
    assert divider_spec.layout.mode == "face" and divider_spec.layout.start.face == ref("back", "-y")
    assert divider_spec.layout.align == "above"
    divider = solve(scene, divider_spec, new=True)
    assert divider.copies[0].size == (764, 18, 216) and divider.copies[0].position[1] == pytest.approx(534)
    # Spread instead: between the front edges and the back, in the middle of the depth.
    spread = solve(scene, pick.propose(space, "divider", "spread"), new=True)
    assert spread.copies[0].position[1] == pytest.approx((552 - 18) / 2)


def test_a_click_on_a_shelf_places_a_shelf_on_it_and_a_gap_and_alignment_move_it():
    scene = scene_with(cabinet_model(OPEN))
    space = _space(scene, (400, 300, 252), "shelf_01")
    # A click on a board's face never lays a second board right on it (November 2026): "face" only when asked.
    assert pick.default_placing(space, "shelf") == "spread" and pick.default_placing(space, "partition") == "spread"
    on = solve(scene, pick.propose(space, "shelf", "face", gap=100), new=True)
    assert on.copies[0].position[2] == pytest.approx(252 + 100)
    centred = solve(scene, pick.propose(space, "shelf", "face", align="centre", gap=100), new=True)
    assert centred.copies[0].position[2] == pytest.approx(252 + 100 - 9)
    middle = solve(scene, pick.propose(space, "shelf", "spread"), new=True)
    assert middle.copies[0].position[2] == pytest.approx(252 + (216 - 18) / 2)


def test_spaces_that_are_open_get_a_fixed_size_or_are_refused():
    scene = scene_with(cabinet_model(OPEN))
    # Outside the cabinet, against the outer face of the left side: a board on that face (a decor panel), the size of
    # the side from its own edges; nothing left of it, so it cannot be spread.
    space = _space(scene, (0, 300, 300), "left")
    assert space.bounds["-x"].ref is None and space.bounds["+x"].ref == ref("left", "-x")
    panel = pick.propose(space, "partition")
    assert panel.layout.mode == "face" and panel.layout.align == "above"
    solution = solve(scene, panel, new=True)
    assert solution.ok and solution.copies[0].size == (18, 552, 720) and solution.copies[0].position[0] == -18
    with pytest.raises(ValueError, match=tr("Spreading needs a face on both sides of the space; place the board on a "
                                            "face instead.")):
        pick.propose(space, "partition", "spread")
    # A shelf there sticks out to the left by a fixed size (a face that does not suit the board is not used).
    shelf = pick.propose(space, "shelf", "face", on=ref("left", "-x"))
    assert shelf.a.fixed and shelf.a.size == pick.OPEN_SIZE and shelf.a.first.face == ref("left", "-x")
    assert solve(scene, shelf, new=True).copies[0].size[0] == pick.OPEN_SIZE
    with pytest.raises(ValueError):
        pick.propose(space, "drawer")


def test_a_partition_in_a_wall_niche():
    room = preset("single", (3000,), thickness=200, height=2600)
    niche = Opening(1, "niche", 1, 1000, 800, 1000, 900, 150)
    room = replace(room, openings=(niche,))
    scene = scene_with(room={"name": "Room", "label": "Oda", "spec": room.to_json()})
    frame = room.frames()[0]
    wall = Frame(frame.start[0], frame.start[1], 0.0, frame.angle)
    back = wall.world((1400, 150, 1400))                  # the back of the niche, seen from the room
    hit = pick.face_at(scene, back, "Room", "wall_1")
    assert hit.ref == FaceRef("Room", "opening_1", "+y")
    space = pick.space_at(scene, hit)
    assert space.frame == wall
    assert {d: b.ref.role for d, b in space.bounds.items() if b.found} == {
        "-x": "opening_1", "+x": "opening_1", "-z": "opening_1", "+z": "opening_1", "+y": "opening_1",
        "-y": "wall_1"}                                    # the wall's inner face closes the niche's open front
    assert space.bounds["-y"].how == "edge" and space.bounds["-y"].distance == pytest.approx(150)
    spec = pick.propose(space, "partition")
    solution = solve(scene, spec, new=True)
    assert solution.ok and solution.host.frame == wall
    assert solution.copies[0].size == pytest.approx((18, 150, 1000))
    assert solution.copies[0].position == pytest.approx((1000 + (800 - 18) / 2, 0, 900))


def test_a_turned_cabinet_is_clicked_in_its_own_frame():
    model = cabinet_model(OPEN, placement={"x": 1000, "y": 500, "z": 0, "rotation": 90})
    scene = scene_with(model)
    frame = Frame(1000, 500, 0, 90)
    hit = pick.face_at(scene, frame.world((400, 552, 600)), "Cabinet", "back")
    assert hit.ref == ref("back", "-y")
    space = pick.space_at(scene, hit)
    assert space.frame == frame and [space.size(axis) for axis in range(3)] == pytest.approx([764, 552, 216])
    solution = solve(scene, pick.propose(space, "shelf"), new=True)
    assert solution.copies[0].size == pytest.approx((764, 552, 18))


def test_a_bound_shelf_closes_the_space_above_it():
    scene = scene_with(cabinet_model(OPEN))
    first = pick.propose(_space(scene, (400, 552, 600), "back"), "shelf")
    solution = solve(scene, first, "BoundPart", new=True)
    copy = solution.copies[0]
    bound = {"name": "BoundPart", "label": "Raf", "frame": Frame().to_json(),
             "copies": [{"name": "BoundBoard", "label": "Raf", "role": copy.role, "size_mm": list(copy.size),
                         "position_mm": list(copy.position), "thickness_axis": "Z", "group": "bound"}]}
    scene = scene_of({"cabinets": [cabinet_model(OPEN)], "bound": [bound]})
    space = _space(scene, (400, 552, 690), "back")
    assert space.bounds["-z"].ref == FaceRef("BoundPart", copy.role, "+z")


# ---------------------------------------------------------------------------------------------- the 3D marks
def test_the_marks_show_the_faces_with_names_and_gaps_and_the_board():
    scene = scene_with(cabinet_model(OPEN))
    space = _space(scene, (400, 552, 600), "back")
    solution = solve(scene, pick.propose(space, "shelf"), new=True)
    marks = pick.marks(scene, solution, space)
    assert marks.proposal and marks.point == (400, 552, 600) and len(marks.boards) == 1
    assert [m.slot for m in marks.faces] == ["start", "end", "a1", "a2", "b1", "b2"]
    assert [m.tone for m in marks.faces] == ["place", "place", "a", "a", "b", "b"]
    labels = marks.refs()
    assert labels["start"].endswith("· 99 mm") and labels["end"].endswith("· 99 mm")    # the shelf in the middle
    assert "·" not in labels["a1"]                                                        # it touches the sides
    start = next(m for m in marks.faces if m.slot == "start")
    assert {round(p[2], 3) for p in start.corners} == {486.8}                 # on the shelf's top face, lifted
    xs = sorted({round(p[0], 3) for p in start.corners})
    shelf = next(p for p in OPEN.parts() if p.role == "shelf_02")              # on pins: shorter than the inside
    assert xs == [shelf.position[0], shelf.position[0] + shelf.size[0]]       # within the shelf, around the board
    corners = marks.boards[0].corners
    assert corners[0] == pytest.approx((18, 0, 585)) and corners[-1] == pytest.approx((782, 552, 603))
    editing = pick.marks(scene, solution, None, proposal=False)
    assert not editing.proposal and editing.point is None and len(editing.faces) == 6
    assert pick.marks(scene, None).empty


# ---------------------------------------------------------------------------------------------- the command
@pytest.fixture
def session(tmp_path):
    session = api.Session(ApiCad(), None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Tık", "code": "BP"})
    session.execute("cabinet_create", {"spec": asdict(OPEN), "label": "Dolap 1",
                                       "placement": {"x": 0, "y": 0, "z": 0, "rotation": 0}})
    return session


def test_bound_space_finds_the_space_and_a_part_ready_for_bound_create(session):
    found = session.execute("bound_space", {"point": [400, 552, 600], "object": "Cabinet", "role": "back"})
    assert found["face"]["ref"] == {"object": "Cabinet", "role": "back", "side": "-y"}
    assert found["bounds"]["-y"]["how"] == "edge" and found["bounds"]["-z"]["ref"]["role"] == "shelf_02"
    assert found["spec"]["layout"]["mode"] == "spread" and found["board"]["board"]["length"] == 764
    assert len(found["lines"]) == 6
    steps = len(session.cad.transactions)
    created = session.execute("bound_create", {"spec": found["spec"]})
    assert session.cad.transactions[steps:] == ["Create bound part"] and created["unit_id"] == "BP-B1"
    divider = session.execute("bound_space", {"point": [400, 552, 600], "object": "Cabinet", "role": "back",
                                              "kind": "divider", "placing": "spread", "count": 2, "thickness": 16})
    assert divider["board"]["board"]["thickness"] == 16 and len(divider["board"]["copies"]) == 2
    refused = session.execute("bound_space", {"point": [0, 300, 300], "object": "Cabinet", "role": "left",
                                              "placing": "spread", "kind": "partition"})
    assert refused["spec"] is None and refused["problem"]
    with pytest.raises(api.ApiError) as missing:
        session.execute("bound_space", {"point": [400, 300, 5000]})
    assert missing.value.code == "not_found"


# ---------------------------------------------------------------------------------------------- the lesson
class FakeContext:
    def __init__(self, project=None, panel=None):
        self._project, self._panel = project or {}, panel or {}

    def project(self):
        return self._project

    def read(self, command, args=None):
        return {}

    def panel(self, key, default=None):
        return self._panel.get(key, default)

    def exported(self, message):
        return False


def test_the_bound_part_lesson_follows_the_model():
    lesson = lessons.lesson("bound_niche")
    keys = [item.key for item in lessons.lessons()]
    assert keys.index("bound_niche") == keys.index("catalogues") + 1
    # Like every lesson, 4 to 8 steps; November 2026: in a real niche (a U-shaped room), not inside a cabinet.
    assert 4 <= len(lesson.steps) <= 8 and all(s.text and s.picture and s.target for s in lesson.steps)
    assert [s.key for s in lesson.steps] == ["room_mode", "room", "mode", "click", "pieces", "shelf", "follow"]
    run = lessons.LessonRun(lesson, lesson.index("room"))
    walls = [{"length": 600}, {"length": 1000}, {"length": 600}]
    assert not run.done(FakeContext({"room": {"spec": {"shape": "single", "walls": walls[:1]}}}))
    assert run.done(FakeContext({"room": {"spec": {"shape": "u", "walls": walls}}}))
    run.index = lesson.index("click")
    assert not run.done(FakeContext(panel={"bound.place": ""}))
    assert not run.done(FakeContext(panel={"bound.place": "front"}))
    assert run.done(FakeContext(panel={"bound.place": "niche"}))
    run.index = lesson.index("pieces")
    assert run.done(FakeContext(panel={"bound.pieces": 3})) and not run.done(FakeContext(panel={"bound.pieces": 1}))
    part = {"state": "ok", "spec": {"layout": {"mode": "spread", "count": 3}},
            "copies": [{"size": [600, 1000, 18]}] * 3}
    run.index = lesson.index("shelf")
    assert not run.done(FakeContext({"bound_parts": [{**part, "spec": {"layout": {"mode": "spread", "count": 1}},
                                                      "copies": part["copies"][:1]}]}))
    assert run.done(FakeContext({"bound_parts": [part]}))
    run.index = lesson.index("follow")
    wide = [{"length": 600}, {"length": 1200}, {"length": 600}]
    room = {"spec": {"shape": "u", "walls": wide}}
    assert not run.done(FakeContext({"room": room, "bound_parts": [part]}))          # boards not followed
    wider = {**part, "copies": [{"size": [600, 1200, 18]}] * 3}
    assert run.done(FakeContext({"room": room, "bound_parts": [wider]}))
    from mobilya import i18n
    catalog = i18n.load_catalog("tr")
    assert catalog[lesson.title] == "Bağlı parça: nişe raf"
    assert max(len(catalog[step.text]) for step in lesson.steps) < 230
