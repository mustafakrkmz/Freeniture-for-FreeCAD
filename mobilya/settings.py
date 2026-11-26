"""Where the workbench keeps user data and writes outputs."""
from dataclasses import dataclass
import logging
import os
from pathlib import Path
import shutil

PACKAGE_DIR = Path(__file__).resolve().parent


def _user_data_dir() -> Path:
    try:
        import FreeCAD
        base, name, old = Path(FreeCAD.getUserAppDataDir()), "Freeniture", "Mobilya"
    except ImportError:
        base, name, old = Path.home(), ".freeniture", ".mobilya"
    return _carried_over(base / old, base / name)


def _carried_over(old: Path, new: Path) -> Path:
    """The workshop's data under the program's new name (October 2026: Mobilya became Freeniture): the first time,
    the old folder is copied over and kept as it was; if that cannot be done, the old folder is used."""
    if new.exists() or not old.is_dir():
        return new
    copying = new.with_name(new.name + ".copying")       # a copy cut short is never taken for the data
    try:
        shutil.rmtree(copying, ignore_errors=True)
        shutil.copytree(old, copying)
        copying.rename(new)
    except OSError:
        shutil.rmtree(copying, ignore_errors=True)
        return old
    return new


def _documents_dir() -> Path:
    documents = Path.home() / "Documents"
    return (documents if documents.is_dir() else Path.home()) / "Freeniture"


@dataclass(frozen=True)
class Settings:
    output_dir: Path
    data_dir: Path

    @property
    def catalog_defaults(self) -> Path:
        return PACKAGE_DIR / "data" / "materials.json"

    @property
    def catalog_overrides(self) -> Path:
        """User prices; outside the add-on folder, so updates never overwrite them."""
        return self.data_dir / "materials.local.json"

    @property
    def log_dir(self) -> Path:
        return self.data_dir / "logs"

    @classmethod
    def default(cls) -> "Settings":
        output = os.environ.get("MOBILYA_OUTPUT_DIR")
        return cls(Path(output).resolve() if output else _documents_dir(), _user_data_dir())


def configure_logging(settings: Settings) -> Path:
    """Full details go to a log file; users only ever see short messages."""
    settings.log_dir.mkdir(parents=True, exist_ok=True)
    target = settings.log_dir / "mobilya.log"
    logger = logging.getLogger("mobilya")
    if not any(getattr(h, "baseFilename", "") == str(target) for h in logger.handlers):
        handler = logging.FileHandler(target, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    return target
