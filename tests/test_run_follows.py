"""A cabinet that changes width moves the cabinets standing against it on the right (one Undo step)."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.services.project import run_followers
from tests.helpers import model_at
from tests.test_gui import FakeCad, qt_app, window  # noqa: F401 - shared fixtures


def run(*widths, z=0.0, gap_after=None):
    models, x = [], 0.0
    for index, width in enumerate(widths):
        model = model_at(Cabinet(width=width), x, z, label=f"D{index + 1}")
        model["name"] = f"Cabinet{index}"
        models.append(model)
        x += width + (50 if gap_after == index else 0)
    return models


def test_a_wider_cabinet_pushes_the_whole_touching_chain():
    models = run(600, 800, 400)
    delta, moved = run_followers(models, models[0], Cabinet(width=700), models[0]["placement"])
    assert delta == 100
    assert [(m["name"], p["x"]) for m, p in moved] == [("Cabinet1", 700), ("Cabinet2", 1500)]


def test_a_narrower_cabinet_pulls_them_back_and_leaves_no_gap():
    models = run(600, 800)
    delta, moved = run_followers(models, models[0], Cabinet(width=450), models[0]["placement"])
    assert delta == -150 and [p["x"] for _, p in moved] == [450]


def test_the_chain_stops_at_a_gap_and_never_moves_cabinets_on_the_left():
    models = run(600, 800, 400, gap_after=1)
    delta, moved = run_followers(models, models[1], Cabinet(width=900), models[1]["placement"])
    assert delta == 100 and moved == []          # a 50 mm gap after the second cabinet: nothing touches it
    delta, moved = run_followers(models, models[0], Cabinet(width=650), models[0]["placement"])
    assert [m["name"] for m, _ in moved] == ["Cabinet1"]


def test_wall_cabinets_and_moved_cabinets_are_left_alone():
    base = run(600, 800)
    wall = run(600, 800, z=1450)
    for model in wall:
        model["name"] += "W"
    models = base + wall
    _, moved = run_followers(models, base[0], Cabinet(width=700), base[0]["placement"])
    assert [m["name"] for m, _ in moved] == ["Cabinet1"]
    moved_by_hand = {**base[0]["placement"], "x": 30.0}
    assert run_followers(models, base[0], Cabinet(width=700), moved_by_hand) == (0.0, [])


def test_a_turned_run_moves_along_its_own_direction():
    models = run(600, 800)
    for model in models:                   # the run stands along the y axis (rotation 90)
        x = model["placement"]["x"]
        model["placement"].update(x=0.0, y=x, rotation=90.0)
    delta, moved = run_followers(models, models[0], Cabinet(width=700), models[0]["placement"])
    assert delta == 100 and moved[0][1]["y"] == pytest.approx(700) and moved[0][1]["x"] == pytest.approx(0)


def test_apply_sends_the_resize_and_the_moves_together(window, monkeypatch):
    window.cad = FakeCad()
    models = run(600, 800)
    window._success({"kind": "select", "environment": {}, "document": "Doc", "selected": "Cabinet0",
                     "project": {"document": "Doc", "label": "P", "file": "", "cabinets": models}, "path": None})
    sent = []
    monkeypatch.setattr(window, "_dispatch", lambda kind, payload=None: sent.append((kind, payload)) or True)
    window.inputs["width"].setValue(700)
    window.update_cabinet()
    kind, payload = sent[-1]
    assert kind == "units_change" and payload["title"] == "Resize cabinet"
    assert [u["name"] for u in payload["units"]] == ["Cabinet0", "Cabinet1"]
    assert payload["units"][0]["spec"]["width"] == 700 and payload["units"][1]["placement"]["x"] == 700
    assert "100" in window.message_label.text() or "+100" in window.log.toPlainText()
