"""Stage G without Qt: the lesson engine and book, the checks against a fake context, the translators' kit."""
import json
import string

import pytest

from mobilya import i18n
from mobilya.services import lessons
from mobilya.services.lesson_book import SHIPPED
from mobilya.services.lessons import Lesson, LessonRun, Progress, Step


class FakeContext:
    def __init__(self, project=None, panel=None, exports=(), checks=None):
        self._project = project or {}
        self._panel = panel or {}
        self._exports = [i18n.tr(e) for e in exports]
        self._checks = checks or {"kitchen": []}
        self.reads = []

    def project(self):
        return self._project

    def read(self, command, args=None):
        self.reads.append(command)
        return self._checks if command == "checks_run" else {}

    def panel(self, key, default=None):
        return self._panel.get(key, default)

    def exported(self, message):
        return i18n.tr(message) in self._exports


def cabinet(**parameters):
    return {"name": "Cabinet", "parameters": {"width": 800, "overrides": [], **parameters}}


def test_six_lessons_ship_in_order_with_four_to_eight_steps():
    shipped = lessons.lessons()
    assert [lesson.key for lesson in shipped][:6] == ["first_cabinet", "fronts_and_parts", "kitchen", "production",
                                                     "solid_table", "catalogues"]
    for lesson in SHIPPED:
        assert 4 <= len(lesson.steps) <= 8, lesson.key
        for step in lesson.steps:
            assert step.text and step.picture and step.target, (lesson.key, step.key)


def test_every_picture_of_a_step_is_drawn_by_code():
    pytest.importorskip("mobilya.ui.qt")
    from mobilya.ui.tip_drawings import DRAWINGS
    for lesson in SHIPPED:
        for step in lesson.steps:
            assert step.picture in DRAWINGS, (lesson.key, step.key, step.picture)


def test_a_later_stage_adds_a_lesson_and_keys_stay_unique():
    extra = Lesson("bound_parts_test", "Bound parts", "Boards placed against faces.",
                   (Step("one", "Do one thing.", check=lambda c: True),), order=70)
    lessons.register(extra)
    try:
        assert lessons.lessons()[-1].key == "bound_parts_test"
        with pytest.raises(ValueError):
            lessons.register(extra)
        assert lessons.lesson("bound_parts_test") is extra
    finally:
        lessons._LESSONS.pop("bound_parts_test")
    with pytest.raises(ValueError):
        Lesson("bad", "Bad", "", (Step("a", "x"), Step("a", "y")))
    with pytest.raises(ValueError):
        Lesson("empty", "Empty", "", ())


def test_model_checks_need_the_model_and_panel_checks_the_panel():
    first = lessons.lesson("first_cabinet")
    run = LessonRun(first)
    assert not run.done(FakeContext())
    assert run.done(FakeContext(panel={"form.preset": "kitchen_base"}))
    run.next()
    run.next()
    assert run.step.key == "add"
    assert not run.done(FakeContext(panel={"form.width": 500}))           # typed, not added: not done
    assert not run.done(FakeContext(project={"cabinets": [cabinet(width=600)]}))
    assert run.done(FakeContext(project={"cabinets": [cabinet(width=500)]}))
    assert run.done(FakeContext(project={"cabinets": [cabinet(width=500.3)]}))    # within 0.5 mm


def test_exports_count_only_with_their_own_message():
    production = lessons.lesson("production")
    run = LessonRun(production, production.index("drilling_pdf"))
    assert not run.done(FakeContext(exports=["Labels saved: {result}"]))
    assert run.done(FakeContext(exports=["Drilling plan saved: {result}"]))
    run.index = production.index("cnc")
    assert not run.done(FakeContext(exports=["CNC files saved (folder, number of files): {result}"],
                                    panel={"cnc_formats": ("dxf",)}))
    assert run.done(FakeContext(exports=["CNC files saved (folder, number of files): {result}"],
                                panel={"cnc_formats": ("dxf", "sheet")}))


def test_the_hood_step_reads_the_kitchen_checks():
    kitchen = lessons.lesson("kitchen")
    run = LessonRun(kitchen, kitchen.index("hood"))
    hood = cabinet(appliance="hood_chimney_60")
    missing = FakeContext(project={"cabinets": [hood]}, checks={"kitchen": [{"code": "hood_missing"}]})
    assert not run.done(missing) and "checks_run" in missing.reads
    assert run.done(FakeContext(project={"cabinets": [hood]}, checks={"kitchen": [{"code": "fit_space"}]}))


def test_part_exceptions_and_blum_hinges_are_read_from_the_parameters():
    fronts = lessons.lesson("fronts_and_parts")
    run = LessonRun(fronts, fronts.index("shelf_up"))
    assert not run.done(FakeContext(project={"cabinets": [cabinet()]}))
    shelf = cabinet(overrides=[{"role": "shelf_01", "key": "rows", "value": 1}])
    assert run.done(FakeContext(project={"cabinets": [shelf]}))
    catalogues = lessons.lesson("catalogues")
    run = LessonRun(catalogues, catalogues.index("apply"))
    assert not run.done(FakeContext(project={"cabinets": [cabinet(hinge_system=None)]}))
    assert run.done(FakeContext(project={"cabinets": [cabinet(hinge_system={"brand": "Blum", "key": "x"})]}))
    run.index = catalogues.index("type_inches")
    assert not run.done(FakeContext(project={"cabinets": [cabinet(width=800.0)]}))       # 800 mm typed in mm
    assert run.done(FakeContext(project={"cabinets": [cabinet(width=800.1)]}))           # 31 1/2 in


def test_a_failing_check_is_not_done_and_never_raises():
    def broken(context):
        raise RuntimeError("model gone")
    run = LessonRun(Lesson("x", "X", "", (Step("a", "A", check=broken),)))
    assert run.done(FakeContext()) is False


def test_resume_goes_back_to_a_lasting_step_that_is_undone():
    first = lessons.lesson("first_cabinet")
    run = LessonRun(first)
    saved = first.index("cut_list")
    assert run.resume_at(FakeContext(project={"cabinets": [cabinet(width=450)]}), saved) == first.index("add")
    done = FakeContext(project={"cabinets": [cabinet(width=500), cabinet(width=450)]})
    assert run.resume_at(done, saved) == saved


def test_progress_round_trips_and_rejects_rubbish():
    progress = Progress("kitchen", 3, "Mobilya_ab", "C:/x/kitchen.FCStd", "Mobilya_user", ["room_mode"])
    assert Progress.from_json(json.loads(json.dumps(progress.to_json()))) == progress
    assert Progress.from_json({}) is None and Progress.from_json("x") is None
    assert Progress.from_json({"lesson": "kitchen", "step": "two"}).step == 0


def test_lesson_texts_are_translated_with_the_owners_words():
    catalog = i18n.load_catalog("tr")
    texts = lessons.texts()
    assert texts <= set(catalog)
    joined = " ".join(catalog[t] for t in texts)
    for word in ("tezgâh", "klapa", "parçaya özel ayar", "kapak boşluğu", "aksesuar"):
        assert word.lower() in joined.lower(), word
    # Short: a step is read at a glance (the detail line carries the rest).
    assert max(len(catalog[step.text]) for lesson in SHIPPED for step in lesson.steps) < 230


# ---------------------------------------------------------------------------------------------- translators' kit
def load_kit():
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("i18n_kit", Path(__file__).resolve().parents[1] / "tools" /
                                                  "i18n_kit.py")
    kit = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(kit)
    return kit


@pytest.fixture
def kit(tmp_path, monkeypatch):
    kit = load_kit()
    folder = tmp_path / "translations"
    folder.mkdir()
    (folder / "tr.json").write_text((i18n._DIRECTORY / "tr.json").read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(kit, "CATALOGUES", folder)
    return kit


def test_the_turkish_catalogue_is_complete_in_the_coverage_report(kit):
    report = kit.report("tr")
    assert report["missing"] == [] and report["stale"] == [] and report["placeholders"] == []
    assert report["percent"] == 100.0


def test_a_template_lists_what_is_left_and_a_merge_adds_it(kit, tmp_path, capsys):
    out = tmp_path / "de.todo.json"
    assert kit.main(["template", "de", "--out", str(out)]) == 0
    todo = json.loads(out.read_text(encoding="utf-8"))
    assert len(todo) == kit.report("de")["total"] and set(todo.values()) == {""}
    with pytest.raises(SystemExit):
        kit.main(["template", "de", "--out", str(out)])                              # never overwritten
    todo["Width"] = "Breite"
    todo["{count} holes"] = "{count} Löcher"
    todo["{count} steps"] = "{anzahl} Schritte"                                      # placeholder changed
    out.write_text(json.dumps(todo, ensure_ascii=False), encoding="utf-8")
    assert kit.main(["merge", "de", str(out)]) == 1                                  # one refused
    german = json.loads((kit.CATALOGUES / "de.json").read_text(encoding="utf-8"))
    assert german == {"Width": "Breite", "{count} holes": "{count} Löcher"}
    assert "refused" in capsys.readouterr().out
    assert kit.report("de")["translated"] == 2
    left = kit.template("de")
    assert "Width" not in left and "{count} steps" in left
    todo = {"Width": "Weite"}
    out.write_text(json.dumps(todo), encoding="utf-8")
    assert kit.main(["merge", "de", str(out)]) == 0
    assert (kit.CATALOGUES / "de.json.bak").is_file()                                 # the old one kept


def test_the_language_menu_lists_every_catalogue_present(tmp_path, monkeypatch):
    for name in ("tr.json", "de.json", "xx-bad.json.bak"):
        (tmp_path / name).write_text("{}", encoding="utf-8")
    monkeypatch.setattr(i18n, "_DIRECTORY", tmp_path)
    assert i18n.available_languages() == {"en": "English", "tr": "Türkçe", "de": "Deutsch"}
    assert i18n.NAMES["de"][1] == "German"


def test_the_shipped_languages_and_their_freecad_names():
    assert i18n.LANGUAGES == {"en": "English", "tr": "Türkçe"}
    assert i18n.FREECAD_LANGUAGES == {"English": "en", "Turkish": "tr"}
    assert i18n.coverage("en") == 1.0 and i18n.coverage("tr") > 0.995


def test_tips_and_lessons_keep_their_placeholders_in_turkish():
    catalog = i18n.load_catalog("tr")

    def names(text):
        return {n for _, n, _, _ in string.Formatter().parse(text) if n}
    from mobilya.translations.keys import all_keys
    for key in all_keys():
        if key in catalog:
            assert names(key) == names(catalog[key]), key
