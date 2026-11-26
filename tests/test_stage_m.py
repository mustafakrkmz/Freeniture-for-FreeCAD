"""Stage M: woodWOP MPR files for Homag machines (EXPERIMENTAL) and their independent reader/validator.

Every panel of every template × connector and the worktops of a kitchen run are written as MPR files and read
back by ``woodwop_check`` (format and 3D drilling plan) for both turning axes; the validator itself is shown
to catch wrong files; the CNC export, the Holes tab, the machine profile and the command API offer the format
marked as experimental. (CAMotics: tests/test_camotics.py.)
"""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

from collections import defaultdict
from dataclasses import replace
import re

import pytest

from mobilya.domain.presets import PRESETS
from mobilya.errors import FurnitureError
from mobilya.services.drilling_export import DrilledCabinet, export_cnc
from mobilya.services.machining import DEFAULT_PROFILE, MachineProfile
from mobilya.services.woodwop import EDGE_RUN, part_sides, write_mpr
from mobilya.services.woodwop_check import (
    check_part, operations, read_mpr, syntax_problems, truths,
)


def _programs(sides, profile):
    groups = defaultdict(list)
    for side in sides:
        groups[side.key].append(side)
    return {key: [write_mpr(s, profile).encode("ascii") for s in sorted(group, key=lambda s: s.side)]
            for key, group in groups.items()}


def _kitchen():
    from tests.test_stage_epp import build, long_run
    specs, x = [], 0.0
    for index, spec in enumerate(long_run()):
        specs.append((spec, x, 0.0, f"Alt {index + 1}"))
        x += spec.width
    return build(specs)


@pytest.fixture(scope="module")
def kitchen():
    return _kitchen()


# ------------------------------------------------------------------ every template, every part
@pytest.mark.parametrize("axis", ["x", "y"])
def test_every_part_of_every_template_reads_back_as_its_3d_drilling_plan(axis):
    from tests.test_stage_e3 import all_specs
    profile = replace(DEFAULT_PROFILE, flip_axis=axis)
    parts = two_sided = holes = edge = 0
    for cabinet in all_specs():
        entry = DrilledCabinet.of("C", cabinet, code="M1-D1")
        programs = _programs(part_sides([entry], (), profile), profile)
        plan = truths([entry])
        assert set(programs) <= set(plan)
        for key, truth in plan.items():
            assert not check_part(truth, programs.get(key, []), axis), (cabinet, key)
            parts += 1
            two_sided += len(programs.get(key, [])) == 2
        for texts in programs.values():
            for data in texts:
                _, ops, _ = operations(read_mpr(data))
                holes += sum(1 for op in ops if op.kind == "vertical")
                edge += sum(1 for op in ops if op.kind == "horizontal")
    assert parts > 1000 and two_sided > 50 and holes > 8000 and edge > 2000  # 1 pin step


@pytest.mark.parametrize("axis", ["x", "y"])
def test_kitchen_run_with_worktops_reads_back(kitchen, axis):
    profile = replace(DEFAULT_PROFILE, flip_axis=axis)
    analysis, entries, catalog, worktops = kitchen
    sides = part_sides(entries, worktops, profile)
    programs = _programs(sides, profile)
    plan = truths(entries, worktops)
    for key, truth in plan.items():
        assert not check_part(truth, programs.get(key, []), axis), key
    tops = [key for key in programs if key[0] == "worktop"]
    assert len(tops) == 2 and all(len(programs[key]) == 2 for key in tops)      # cut-outs on top, bolt pockets below
    text = programs[tops[0]][0].decode("ascii")
    assert "<105 \\Konturfraesen\\" in text and 'RK="WRKL"' in text and 'ZA="-0.3"' in text
    below = programs[tops[0]][1].decode("ascii")
    assert re.search(r'<112 \\Tasche\\\r\nXA="[\d.]+"\r\nYA="[\d.]+"\r\nLA="35"\r\nBR="35"\r\nRD="17.5"', below)


def test_files_follow_the_mpr_format():
    entry = DrilledCabinet.of("Alt", PRESETS[1].cabinet(), code="M1-D1")
    sides = part_sides([entry])
    for side in sides:
        data = write_mpr(side).encode("ascii")
        assert not syntax_problems(data)
        assert data.startswith(b'[H\r\nVERSION="4.0 Alpha"\r\n') and data.endswith(b"\r\n!\r\n")
        assert b"\n" not in data.replace(b"\r\n", b"")
        text = data.decode("ascii")
        assert '<100 \\WerkStck\\\r\nLA="L"\r\nBR="B"\r\nDI="D"' in text and "EXPERIMENTAL" in text
        mpr = read_mpr(data)
        assert float(mpr.header["_BSX"]) >= float(mpr.header["_BSY"])        # X along the long side
        for ident, _, values in mpr.macros:
            if ident == 103:                 # XP enters the left edge (X=0) and drills towards +X …
                x, y = float(values["XA"]), float(values["YA"])
                length, width = float(mpr.header["_BSX"]), float(mpr.header["_BSY"])
                assert {"XP": x == 0, "XM": x == length, "YP": y == 0, "YM": y == width}[values["BM"]]
                assert 0 < float(values["ZA"]) < float(mpr.header["_BSZ"])          # … at its height above Z0


def test_a_groove_to_the_edge_runs_past_it():
    cabinet = PRESETS[0].cabinet(back_type="groove")
    entry = DrilledCabinet.of("C", cabinet, code="M1-D1")
    side = next(s for s in part_sides([entry]) if s.rects)
    rect = side.rects[0]
    mpr = read_mpr(write_mpr(side).encode("ascii"))
    _, ops, _ = operations(mpr)
    pocket = next(op for op in ops if op.kind == "rect")
    assert pocket.rect[1] == pytest.approx(min(rect.y0, rect.y0 - EDGE_RUN if rect.y0 <= 0 else rect.y0))
    assert (pocket.rect[3] - pocket.rect[1]) >= rect.y1 - rect.y0


# ------------------------------------------------------------------ the validator catches wrong files
def _part(key="kitchen_base", role=None):
    cabinet = next(p for p in PRESETS if p.key == key).cabinet()
    entry = DrilledCabinet.of("C", cabinet, code="M1-D1")
    sides = part_sides([entry])
    groups = defaultdict(list)
    for side in sides:
        groups[side.key].append(side)
    plan = truths([entry])
    return groups, plan


def test_the_validator_catches_what_would_drill_a_wrong_part():
    groups, plan = _part("kitchen_base")
    key = max((k for k, g in groups.items() if g[0].horizontal and g[0].vertical),
              key=lambda k: len(groups[k][0].vertical))
    side = groups[key][0]
    truth = plan[key]
    assert not check_part(truth, [write_mpr(side).encode()])
    hole = side.vertical[0]
    wrong = {
        "shifted": replace(side, vertical=(replace(hole, x=hole.x + 0.5),) + side.vertical[1:]),
        "deeper": replace(side, vertical=(replace(hole, depth=hole.depth + 1),) + side.vertical[1:]),
        "wider": replace(side, vertical=(replace(hole, diameter=hole.diameter + 1),) + side.vertical[1:]),
        "missing": replace(side, vertical=side.vertical[1:]),
        "edge hole height": replace(side, horizontal=(replace(side.horizontal[0], z=side.horizontal[0].z + 1),)
                                    + side.horizontal[1:]),
        "edge hole direction": replace(side, horizontal=(replace(side.horizontal[0], direction="Y-"),)
                                       + side.horizontal[1:]),
    }
    for name, bad in wrong.items():
        assert check_part(truth, [write_mpr(bad).encode()]), name
    text = write_mpr(side).encode()
    assert any("CR LF" in p for p in check_part(truth, [text.replace(b"\r\n", b"\n")]))
    assert any("end mark" in p for p in syntax_problems(text.replace(b"!\r\n", b"")))
    assert any("ASCII" in p for p in syntax_problems(text.replace(b"Freeniture", "Mobilyâ".encode("cp1252"))))
    assert syntax_problems(text.replace(b'TI="', b'TI="x', 1))


def test_a_mirrored_program_is_caught_whenever_it_changes_the_part(kitchen):
    """A mirror image of a pattern that is not symmetric drills another part; a symmetric one is a rotation."""
    analysis, entries, catalog, worktops = kitchen
    sides = part_sides(entries)
    groups = defaultdict(list)
    for side in sides:
        groups[side.key].append(side)
    plan = truths(entries)
    caught = 0
    for key, group in groups.items():
        first = sorted(group, key=lambda s: s.side)[0]
        L = first.length
        mirrored = replace(first, vertical=tuple(replace(h, x=L - h.x) for h in first.vertical),
                           horizontal=tuple(replace(h, x=L - h.x, direction={"X+": "X-", "X-": "X+"}.get(h.direction,
                                                                                                         h.direction))
                                            for h in first.horizontal),
                           rects=tuple(replace(r, x0=L - r.x1, x1=L - r.x0) for r in first.rects))
        rest = [write_mpr(s).encode() for s in sorted(group, key=lambda s: s.side)[1:]]
        if check_part(plan[key], [write_mpr(mirrored).encode()] + rest):
            caught += 1
        else:      # accepted only when the mirror image is the same part turned: the holes are the same
            points = sorted((round(h.x, 2), round(h.y, 2), h.diameter, h.depth) for h in first.vertical)
            turned = sorted((round(L - h.x, 2), round(first.width - h.y, 2), h.diameter, h.depth) for h in first.vertical)
            same = sorted((round(L - h.x, 2), round(h.y, 2), h.diameter, h.depth) for h in first.vertical)
            assert points == same or turned == same, key
    assert caught > 20


def test_the_second_side_must_be_turned_about_the_readme_axis(kitchen):
    analysis, entries, catalog, worktops = kitchen
    sides = part_sides(entries, worktops)
    programs = _programs(sides, DEFAULT_PROFILE)
    plan = truths(entries, worktops)
    key = next(k for k, texts in programs.items() if len(texts) == 2 and k[0] == "worktop")
    assert not check_part(plan[key], programs[key], "x")
    assert any("turned over about Y" in p for p in check_part(plan[key], programs[key], "y"))
    assert any("in no program" in p for p in check_part(plan[key], programs[key][:1], "x"))
    group = sorted([s for s in sides if s.key == key], key=lambda s: s.side)
    second = group[1]
    L = second.length
    mirrored = replace(second, rounds=tuple(replace(r, x=L - r.x) for r in second.rounds),
                       rects=tuple(replace(r, x0=L - r.x1, x1=L - r.x0) for r in second.rects))
    assert check_part(plan[key], [programs[key][0], write_mpr(mirrored).encode()], "x")


# ------------------------------------------------------------------ export, profile, interface, API
def test_cnc_export_writes_checked_mpr_files_and_says_they_are_experimental(kitchen, tmp_path):
    from mobilya import i18n
    analysis, entries, catalog, worktops = kitchen
    plain = export_cnc(entries, tmp_path / "plain", None, ("dxf", "gcode"), worktops, catalog, list(analysis.rows), "M1")
    result = export_cnc(entries, tmp_path / "cnc", None, ("dxf", "gcode", "mpr"), worktops, catalog,
                        list(analysis.rows), "M1")
    files = sorted((tmp_path / "cnc" / "MPR").iterdir())
    assert result.files == plain.files + len(files) and len(files) > 50
    for path in (tmp_path / "plain").iterdir():          # every other file stays exactly as without MPR
        if path.name != "README.txt":
            assert path.read_bytes() == (tmp_path / "cnc" / path.name).read_bytes()
    readme = (tmp_path / "cnc" / "README.txt").read_text(encoding="utf-8")
    lines = iter(readme.splitlines())         # the README without MPR, with the MPR section added
    assert all(any(line == other for other in lines)
               for line in (tmp_path / "plain" / "README.txt").read_text(encoding="utf-8").splitlines())
    expected = i18n.tr("Experimental — do not use for production before it has been tried on the machine")
    assert "DENEYSEL" in readme and "makinede denenmeden üretime vermeyin" in readme and expected
    plan = truths(entries, worktops)
    groups = defaultdict(list)
    for side in part_sides(entries, worktops):
        groups[side.key].append(side)
    for key, group in groups.items():
        texts = [(tmp_path / "cnc" / "MPR" / f"{s.stem}.mpr").read_bytes() for s in sorted(group, key=lambda s: s.side)]
        assert not check_part(plan[key], texts), key


def test_a_program_that_fails_its_check_is_not_written(kitchen, tmp_path, monkeypatch):
    from mobilya.services import woodwop
    analysis, entries, catalog, worktops = kitchen
    real = woodwop.write_mpr

    def broken(side, profile=DEFAULT_PROFILE):
        return real(replace(side, vertical=side.vertical[1:]), profile)
    monkeypatch.setattr(woodwop, "write_mpr", broken)
    result = export_cnc(entries[:1], tmp_path / "cnc", None, ("mpr",))
    written = {path.name for path in (tmp_path / "cnc" / "MPR").iterdir()}
    sides = part_sides(entries[:1])
    assert written == {f"{s.stem}.mpr" for s in sides if not any(o.vertical for o in sides if o.key == s.key)}
    assert sum("woodWOP" in w for w in result.warnings) == len({s.key for s in sides if s.vertical})


def test_profile_keeps_the_router_tool_number():
    profile = replace(DEFAULT_PROFILE, mpr_tool=128)
    assert MachineProfile.from_json(profile.to_json()) == profile
    old = DEFAULT_PROFILE.to_json()
    old.pop("mpr_tool")
    assert MachineProfile.from_json(old).mpr_tool == 101          # profiles saved before stage M
    with pytest.raises(FurnitureError):
        replace(DEFAULT_PROFILE, mpr_tool=0).check()
    side = part_sides([DrilledCabinet.of("C", PRESETS[0].cabinet(back_type="groove"), code="M1-D1")])
    text = write_mpr(next(s for s in side if s.rects), profile)
    assert 'T_="128"' in text


@pytest.fixture(scope="module")
def qt_app():
    from mobilya.ui.qt import QApplication
    return QApplication.instance() or QApplication([])


def test_machine_dialog_and_holes_tab_mark_the_format_experimental(qt_app, tmp_path):
    from mobilya import i18n
    from mobilya.ui.machine_dialog import MachineDialog
    from tests.test_stage_e1 import close, load, make_window
    label = "Deneysel — makinede denenmeden üretime vermeyin"
    assert i18n.tr("Experimental — do not use for production before it has been tried on the machine") == label
    dialog = MachineDialog(DEFAULT_PROFILE)
    assert dialog.collect() == DEFAULT_PROFILE
    dialog.mpr_tool.setValue(130)
    assert dialog.collect().mpr_tool == 130
    from mobilya.ui.qt import QLabel
    assert label in [w.text() for w in dialog.findChildren(QLabel)]
    dialog.close()
    window = make_window(tmp_path)
    try:
        assert "mpr" in window.cnc_checks and not window.cnc_checks["mpr"].isChecked()
        assert window.vendor_hint.text() == label
        window.cnc_checks["mpr"].setChecked(True)
        assert "mpr" in window.cnc_formats() and window.cnc_hint.isVisibleTo(window.outputs) is not None
        load(window)
        window.drill_scope.setCurrentIndex(window.drill_scope.findData("project"))
        window.export_cnc_path(tmp_path / "cnc")
        assert any(name.endswith("__1.mpr") for name in os.listdir(tmp_path / "cnc" / "MPR"))
        window.outputs.resize(1000, 700)
        assert window.outputs.minimumSizeHint().width() <= 1000
    finally:
        close(window)


def test_the_command_api_exports_mpr_with_the_warning(tmp_path):
    from mobilya import api
    from mobilya.api.registry import catalogue
    from mobilya.settings import Settings
    from tests.api_fakes import ApiCad
    command = next(c for c in catalogue()["commands"] if c["name"] == "export_cnc")
    assert "mpr" in command["input_schema"]["properties"]["formats"]["items"]["enum"]
    session = api.Session(ApiCad(), None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Mutfak", "code": "T1"})
    session.execute("cabinet_create", {"preset": "kitchen_base", "label": "Alt 1"})
    result = session.execute("export_cnc", {"folder": str(tmp_path / "cnc"), "formats": ["dxf", "mpr"]})
    assert result["experimental"] == "Deneysel — makinede denenmeden üretime vermeyin"
    assert any((tmp_path / "cnc" / "MPR").iterdir())
