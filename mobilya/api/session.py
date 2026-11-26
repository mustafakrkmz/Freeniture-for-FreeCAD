"""A session: which project the commands work on, the CAD backend, the user's catalogue and choices.

``Session(cad)`` with ``cad`` the workbench's ``LocalCad`` (``mobilya.cad.local``) changes a real FreeCAD
document; ``Session()`` without one is pure Python: templates, previews (dry runs) and the catalogue work,
model changes are refused. The project is read back from FreeCAD with the same calls the panel uses
(``inspect_project``, ``inspect_solids``, ``inspect_room``) once per command.
"""
import logging
from typing import Any

from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.settings import Settings
from .registry import READ, ApiError, get, json_ready

LOG = logging.getLogger("mobilya")


class Session:
    def __init__(self, cad: Any = None, document: str | None = None, settings: Settings | None = None,
                 catalog: Any = None) -> None:
        self.cad = cad
        self.document = document
        self.settings = settings or Settings.default()
        self._catalog = catalog
        self._prefs = None
        self._project: dict[str, Any] | None = None
        self.light = False          # the panel's own calls: no extra analysis in the results

    # ------------------------------------------------------------------ construction
    @classmethod
    def freecad(cls, document: str | None = "active", settings: Settings | None = None) -> "Session":
        """A session on the running FreeCAD (GUI or FreeCADCmd); "active" = FreeCAD's active document."""
        from mobilya.cad.local import LocalCad
        cad = LocalCad()
        if document == "active":
            document = cad.active_document()
        return cls(cad, document, settings)

    # ------------------------------------------------------------------ user data
    @property
    def catalog(self) -> Any:
        if self._catalog is None:
            from mobilya.services.materials import load_catalog, stand_in_catalog
            try:
                self._catalog = load_catalog(self.settings.catalog_defaults, self.settings.catalog_overrides,
                                             self.prefs.get("material_libraries", []))
            except FurnitureError as exc:
                # Quality round (M1): the stand-in is never saved over the user's file (save_catalog refuses).
                LOG.exception("The catalogue could not be read; using the shipped one, not saved over the file")
                self._catalog = stand_in_catalog(self.settings.catalog_defaults, self.settings.catalog_overrides,
                                                 self.prefs.get("material_libraries", []), str(exc))
        return self._catalog

    @property
    def prefs(self) -> Any:
        if self._prefs is None:
            from mobilya.services.cutters import register, saved_profile
            from mobilya.services.preferences import Preferences
            self._prefs = Preferences(self.settings.data_dir)
            register(saved_profile(self._prefs))      # the profile cutters the Formniture designs may name
        return self._prefs

    # ------------------------------------------------------------------ the model
    def require_cad(self) -> Any:
        if self.cad is None:
            raise ApiError(tr("FreeCAD is not available here; model changes need the Freeniture workbench."),
                           "no_freecad")
        return self.cad

    def require_document(self) -> str:
        cad = self.require_cad()
        if not self.document:
            raise ApiError(tr("Open or create a project first."), "no_document")
        if self.document not in cad.inspect_environment()["documents"]:
            self.document, self._project = None, None
            raise ApiError(tr("The project was closed in FreeCAD; open it again."), "no_document")
        return self.document

    def changed(self) -> None:
        """Forget the cached project (after every model change)."""
        self._project = None

    def project(self) -> dict[str, Any] | None:
        """The project as the panel sees it (cabinets, worktops, code, solids, room), or None."""
        if self.cad is None or not self.document:
            return None
        if self._project is None:
            if self.document not in self.cad.inspect_environment()["documents"]:
                self.document = None
                return None
            project = self.cad.inspect_project(self.document)
            if hasattr(self.cad, "inspect_solids"):
                project["solids"] = self.cad.inspect_solids(self.document)
            if hasattr(self.cad, "inspect_room"):
                project["room"] = self.cad.inspect_room(self.document)
            self._project = project
        return self._project

    def cabinets(self) -> list[dict[str, Any]]:
        return list((self.project() or {}).get("cabinets", []))

    def solids(self) -> list[dict[str, Any]]:
        return [m for m in (self.project() or {}).get("solids", []) if "error" not in m]

    def room(self) -> Any:
        from mobilya.domain.room import Room
        data = (self.project() or {}).get("room")
        if not data or not data.get("spec"):
            return None
        return Room.from_json(data["spec"])

    def code(self) -> str:
        from mobilya.domain.production import DEFAULT_PROJECT_CODE, clean_project_code
        return clean_project_code((self.project() or {}).get("code") or DEFAULT_PROJECT_CODE)

    def cabinet(self, name: str) -> dict[str, Any]:
        found = next((c for c in self.cabinets() if c["name"] == name), None)
        if found is None:
            raise ApiError(tr("Cabinet not found: {name}", name=name), "not_found")
        return found

    def solid(self, name: str) -> dict[str, Any]:
        found = next((m for m in self.solids() if m["name"] == name), None)
        if found is None:
            raise ApiError(tr("Solid-wood piece not found: {name}", name=name), "not_found")
        return found

    # ------------------------------------------------------------------ commands
    def execute(self, name: str, args: dict[str, Any] | None = None, dry_run: bool = False) -> dict[str, Any]:
        """Validate and run one command; raises ``ApiError`` with a translated message when refused."""
        entry = get(name)
        self.changed()          # read the model afresh: it may have been edited in FreeCAD since the last command
        if isinstance(args, dict) and "dry_run" in args:
            dry_run = bool(args["dry_run"]) or dry_run
        if entry.access == READ:
            dry_run = False
        if dry_run and not entry.dry_run:
            raise ApiError(tr("This command cannot be previewed; run it without dry_run."), "invalid_arguments")
        if entry.needs_document:
            self.require_document()
        values = entry.validate(self, args)
        try:
            result = entry.handler(self, values, dry_run)
        except ApiError:
            raise
        except FurnitureError as exc:
            raise ApiError(str(exc), "failed") from exc
        except ValueError as exc:
            raise ApiError(str(exc), "refused") from exc
        except OSError as exc:
            LOG.exception("Command %s could not write", name)
            raise ApiError(tr("The file could not be written; check the folder permissions."), "failed") from exc
        finally:
            if entry.access != READ and not dry_run:
                self.changed()
        return json_ready(result)

    def run(self, name: str, args: dict[str, Any] | None = None, dry_run: bool = False) -> dict[str, Any]:
        """Like ``execute`` but never raises: ``{"ok": true, "result": …}`` or ``{"ok": false, "error": …}``."""
        try:
            result = self.execute(name, args, dry_run)
        except ApiError as exc:
            return {"ok": False, "command": name, "code": exc.code, "error": str(exc)}
        except Exception:  # noqa: BLE001 - a batch or a client always gets an answer
            LOG.exception("Command %s failed", name)
            return {"ok": False, "command": name, "code": "failed",
                    "error": tr("The operation failed. Details are in the Freeniture log file.")}
        dry = bool(dry_run or (isinstance(args, dict) and args.get("dry_run")))
        return {"ok": True, "command": name, "dry_run": dry and get(name).access != READ,
                "document": self.document, "result": result}
