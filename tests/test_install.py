"""November 2026: the installer (Install.cmd → tools/install.py) as a new user meets it: every script of the
repository parses (the installer had a broken line for a month and no test saw it), the Mod folder of the FreeCAD
that runs it is found (1.1 and newer keep their add-ons per version), and the link comes and goes."""
import ast
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _installer():
    spec = importlib.util.spec_from_file_location("freeniture_install", ROOT / "tools" / "install.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("script", sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / "tools").glob("*.py"))
                         + ["Init.py", "InitGui.py"])
def test_every_script_outside_the_package_parses(script):
    """Python 3.10 grammar: FreeCAD 1.0 brings 3.11; the package.xml promises 3.10."""
    ast.parse((ROOT / script).read_text(encoding="utf-8"), script, feature_version=(3, 10))


def test_the_version_of_the_freecad_that_runs_it():
    install = _installer()
    assert install.freecad_version(r"C:\Program Files\FreeCAD 1.1\bin\python.exe") == (1, 1)
    assert install.freecad_version(r"C:\Users\x\AppData\Local\Programs\FreeCAD 1.0\bin\python.exe") == (1, 0)
    assert install.freecad_version("/opt/freecad_1.2/usr/bin/python3") == (1, 2)
    assert install.freecad_version(r"C:\Python313\python.exe") is None


def test_the_mod_folder_follows_the_version(tmp_path):
    install = _installer()
    data = tmp_path / "FreeCAD"
    assert install.choose_mod_dir(data, (1, 0)) == (data / "Mod", "")
    folder, why = install.choose_mod_dir(data, (1, 1))          # 1.1 never started: say so, change nothing
    assert folder is None and "FreeCAD 1.1" in why and not data.exists()
    assert install.choose_mod_dir(data, None) == (data / "Mod", "")
    (data / "v1-1").mkdir(parents=True)
    (data / "v1-2").mkdir()
    (data / "v1-1-backup").mkdir()
    assert install.choose_mod_dir(data, (1, 1)) == (data / "v1-1" / "Mod", "")
    assert install.choose_mod_dir(data, None) == (data / "v1-2" / "Mod", "")   # another Python: the newest


def test_the_link_comes_and_goes(tmp_path, capsys):
    install = _installer()
    mod = tmp_path / "Mod"
    assert install.main(["--mod-dir", str(mod), "--yes"]) == 0
    link = mod / "Freeniture"
    assert install.is_link(link) and (link / "InitGui.py").is_file()
    assert install.main(["--mod-dir", str(mod), "--yes"]) == 0 and "Already installed" in capsys.readouterr().out
    assert install.main(["--mod-dir", str(mod), "--yes", "--uninstall"]) == 0
    assert not link.exists() and (ROOT / "InitGui.py").is_file()               # only the link went


def test_an_install_under_the_old_name_is_renamed(tmp_path):
    install = _installer()
    mod = tmp_path / "Mod"
    assert install.main(["--mod-dir", str(mod), "--yes"]) == 0
    (mod / "Freeniture").rename(mod / "Mobilya")
    assert install.main(["--mod-dir", str(mod), "--yes"]) == 0
    assert install.is_link(mod / "Freeniture") and not (mod / "Mobilya").exists()
    assert install.main(["--mod-dir", str(mod), "--yes", "--uninstall"]) == 0
