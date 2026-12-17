"""The user's own notes in the assembly guide, page by page (November 2026).

A note belongs to one cabinet (its FreeCAD name) and one page of its guide: the cover ("cover"), the parts list
("parts") or a step (its mark: "1", "2", "D1" …). They are kept in the document's metadata as JSON
(``{"Cabinet": {"cover": "…", "3": "…"}}``), saved with the project file; the PDF prints each note on its page."""
import json
import re
from typing import Any

from mobilya.i18n import tr

META_KEY = "MobilyaAssemblyNotes"
MAX_NOTE = 600                  # characters of one note (a few lines on the page)
PAGES = ("cover", "parts")      # besides the steps' marks


def read(text: str | None) -> dict[str, dict[str, str]]:
    """The notes stored in ``text`` ("" = none); anything unreadable is left out."""
    if not text:
        return {}
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(cabinet): {str(page): str(note) for page, note in pages.items() if str(note).strip()}
            for cabinet, pages in data.items() if isinstance(pages, dict)
            and any(str(note).strip() for note in pages.values())}


def text(notes: dict[str, dict[str, str]]) -> str:
    """The notes as stored ("" when there is none)."""
    kept = {cabinet: dict(sorted(pages.items())) for cabinet, pages in sorted(notes.items()) if pages}
    return json.dumps(kept, ensure_ascii=False, sort_keys=True) if kept else ""


def check_page(page: str) -> str:
    page = str(page or "").strip()
    if not page or len(page) > 12 or not (page in PAGES or re.fullmatch(r"[^\W\d_]?\d+", page)):
        raise ValueError(tr("A note goes on the cover (cover), the parts list (parts) or a step (its mark: 1, 2, D1 "
                            "…)."))
    return page


def with_note(notes: dict[str, dict[str, str]], cabinet: str, page: str, note: str) -> dict[str, dict[str, str]]:
    """The notes with this page's note set (an empty note takes it away)."""
    page, note = check_page(page), str(note or "").strip()
    if len(note) > MAX_NOTE:
        raise ValueError(tr("A note is at most {count} characters.", count=MAX_NOTE))
    result = {name: dict(pages) for name, pages in notes.items()}
    pages = result.setdefault(str(cabinet), {})
    if note:
        pages[page] = note
    else:
        pages.pop(page, None)
    return {name: pages for name, pages in result.items() if pages}


def of(project: dict[str, Any] | None, cabinet: str) -> tuple[tuple[str, str], ...]:
    """One cabinet's notes from the project (``inspect_project``), as the guide keeps them: ((page, note), …)."""
    return tuple(sorted(read((project or {}).get("assembly_notes", "")).get(cabinet, {}).items()))


__all__ = ["MAX_NOTE", "META_KEY", "check_page", "of", "read", "text", "with_note"]
