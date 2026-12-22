"""Stage M: Freeniture's G-code run through CAMotics (an independent simulator), when CAMotics is installed.

Skipped without CAMotics (set MOBILYA_CAMOTICS to the folder with camsim and gcodetool, or install it). The whole
check, with pictures, is ``python tools/camotics_check.py --pictures``; this test runs a few programs of each
family for GRBL and LinuxCNC. The parts of the tool that need no CAMotics are tested always.
"""
from pathlib import Path

import pytest

from tools import camotics_check as cam


def test_simulation_copy_changes_only_what_camotics_cannot_run():
    text = "G21\n(TOOL T3 D8 drill)\nM0\nM3 S6000\nG83 X1 Y2 Z-20 R5 Q10 F800\nG81 X3 Y4 Z-5 R5 F800\n"
    copy = cam.simulation_copy(text)
    assert copy == "G21\n(TOOL T3 D8 drill)\nT3 M6\nM0\nM3 S6000\nG81 X1 Y2 Z-20 R5 F800\nG81 X3 Y4 Z-5 R5 F800\n"
    assert cam.simulation_copy("T3 M6\nG81 X3 Y4 Z-5 R5 F800\n") == "T3 M6\nG81 X3 Y4 Z-5 R5 F800\n"


def test_after_a_pause_the_programs_go_straight_up_first():
    assert not cam.after_pauses("M0\nM3 S100\nG4 P2\nG0 Z5\nG0 X1 Y1\n", None)
    assert cam.after_pauses("M0\nG0 X1 Y1\n", None)
    from mobilya.services.gcode import generate
    from tests.test_stage_e3 import side_job
    from mobilya.services.machining import DEFAULT_PROFILE
    assert not cam.after_pauses(generate(side_job(), DEFAULT_PROFILE).text, DEFAULT_PROFILE)


def test_linearized_moves_and_the_path_comparison():
    theirs = cam.linearized_moves("G21\nN1 M6 T2\nG0 X10 Y10\nG1 Z-5\nG0 Z5\n")
    assert theirs[-2] == ("feed", (10.0, 10.0, 0.0), (10.0, 10.0, -5.0), 2)
    ours = cam.mobilya_segments("T2 M6\nG0 X10 Y10\nG1 Z-5 F100\nG0 Z5\n")
    assert not cam.compare_paths(ours, theirs)
    deeper = cam.linearized_moves("N1 M6 T2\nG0 X10 Y10\nG1 Z-6\nG0 Z5\n")
    assert cam.compare_paths(ours, deeper)


FOLDER = cam.find_camotics()


@pytest.mark.skipif(FOLDER is None, reason="CAMotics is not installed (set MOBILYA_CAMOTICS)")
def test_camotics_simulates_the_programs_as_planned(tmp_path):
    from mobilya import i18n
    i18n.set_language("en")
    try:
        chosen, seen = [], {}
        for case in cam.cases(("grbl", "linuxcnc"), quick=True):
            key = (case.profile_key, case.family)
            if case.family == "sheet" or seen.get(key, 0) >= (2 if case.family == "face" else 1):
                continue
            seen[key] = seen.get(key, 0) + 1
            chosen.append(case)
        assert {c.family for c in chosen} == {"face", "edge", "horizontal", "flip"}
        for case in chosen:
            cam.check(case, Path(tmp_path), FOLDER, 1.0, False)
            assert not case.problems, (case.title, case.problems[:3])
            if case.family != "horizontal" and "no numpy" not in case.notes.get("simulated", ""):
                assert case.notes["probes"] > 0
    finally:
        i18n.set_language("tr")
