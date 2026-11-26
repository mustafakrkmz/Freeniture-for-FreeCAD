"""October 2026: Mobilya is now called Freeniture. The workshop's data comes along to the new folder once and the old
folder is kept; a folder already under the new name is never overwritten."""
from mobilya.settings import _carried_over


def test_the_old_folder_is_copied_once_and_kept(tmp_path):
    old, new = tmp_path / "Mobilya", tmp_path / "Freeniture"
    (old / "quotes").mkdir(parents=True)
    (old / "materials.local.json").write_text("{}", encoding="utf-8")
    (old / "quotes" / "T-2026-0001.json").write_text("{}", encoding="utf-8")
    assert _carried_over(old, new) == new
    assert (new / "materials.local.json").is_file() and (new / "quotes" / "T-2026-0001.json").is_file()
    assert (old / "materials.local.json").is_file()                              # the old folder stays as it was
    (new / "materials.local.json").write_text('{"changed": 1}', encoding="utf-8")
    assert _carried_over(old, new) == new
    assert "changed" in (new / "materials.local.json").read_text(encoding="utf-8")   # copied once, never again
    assert not (tmp_path / "Freeniture.copying").exists()


def test_nothing_to_carry(tmp_path):
    assert _carried_over(tmp_path / "Mobilya", tmp_path / "Freeniture") == tmp_path / "Freeniture"
    assert not (tmp_path / "Freeniture").exists()
