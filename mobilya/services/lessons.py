"""Guided lessons (stage G): learn Freeniture step by step inside FreeCAD.

A lesson is a short list of steps. Each step says in plain words what to do (``text``), adds the detail an expert
looks for (``detail``), shows a small drawing (``picture``, a key of ``mobilya.ui.tip_drawings``), names the panel
control to point at (``target``, resolved by ``mobilya.ui.lesson_box``) and knows when it is done (``check``).

A check never trusts the panel alone for a model change: it reads the lesson's own project through the read
commands of ``mobilya.api`` (``project_describe``, ``checks_run``) via a ``Context``; what is not in the model (the
open tab, a value typed in the form, an export written) comes from the panel's own state. So "Next" lights up only
when the step is really done. Pure Python (no FreeCAD, no Qt): the lesson box in ``mobilya.ui`` shows it, the
lessons themselves are in ``mobilya.services.lesson_book``, and other stages add theirs with ``register``.
"""
from dataclasses import dataclass, field
import logging
from typing import Any, Callable, Iterable, Protocol

LOG = logging.getLogger("mobilya")


class Context(Protocol):
    """What a check may look at. The lesson box gives the real one; tests give a fake."""

    def project(self) -> dict[str, Any]:
        """``project_describe`` of the lesson's own project ({} when there is none yet)."""

    def read(self, command: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
        """Any read command of ``mobilya.api`` on the lesson's project."""

    def panel(self, key: str, default: Any = None) -> Any:
        """The panel's state: ``mode``, ``tab``, ``form.<field>``, ``form.preset``, ``part_page``, ``unit`` …"""

    def exported(self, message: str) -> bool:
        """An export finished with this success message (``tr`` template) since the step began."""


Check = Callable[[Context], bool]


def _always(_context: Context) -> bool:
    return True


@dataclass(frozen=True)
class Step:
    key: str
    text: str                       # English source text, translated when shown
    detail: str = ""                # the expert's detail (standard, formula, shortcut)
    picture: str = ""               # a drawing of mobilya.ui.tip_drawings
    target: str = ""                # the control to outline (see mobilya.ui.lesson_box.resolve)
    check: Check = _always
    lasting: bool = False           # done in the model: a resumed lesson goes back here if it is undone


@dataclass(frozen=True)
class Lesson:
    key: str
    title: str
    summary: str
    steps: tuple[Step, ...]
    mode: str = "cabinet"           # the panel page the lesson starts on: cabinet | solid | room
    order: float = 0.0              # place in the list (a later stage can slot a lesson in between)

    def __post_init__(self) -> None:
        if not 1 <= len(self.steps) <= 12:
            raise ValueError(f"lesson {self.key}: 1–12 steps")
        keys = [s.key for s in self.steps]
        if len(set(keys)) != len(keys):
            raise ValueError(f"lesson {self.key}: step keys must differ")

    def index(self, step_key: str) -> int:
        return next(i for i, step in enumerate(self.steps) if step.key == step_key)


_LESSONS: dict[str, Lesson] = {}


def register(lesson: Lesson, replace_existing: bool = False) -> Lesson:
    """Add a lesson to the list (a later stage adds its own, e.g. bound parts); keys are unique."""
    if lesson.key in _LESSONS and not replace_existing:
        raise ValueError(f"lesson {lesson.key} is already registered")
    _LESSONS[lesson.key] = lesson
    return lesson


def lessons() -> list[Lesson]:
    """Every registered lesson in order (the shipped ones are loaded on first use)."""
    from mobilya.services import lesson_book  # noqa: F401 - registers the shipped lessons once
    return sorted(_LESSONS.values(), key=lambda lesson: (lesson.order, lesson.key))


def lesson(key: str) -> Lesson:
    found = {item.key: item for item in lessons()}.get(key)
    if found is None:
        raise KeyError(key)
    return found


# ------------------------------------------------------------------------------------------------ progress
@dataclass
class Progress:
    """Where a lesson stands; kept in the user's preferences so it can be left and resumed (also after a restart)."""
    lesson: str
    step: int = 0
    document: str | None = None     # the lesson's own FreeCAD document
    file: str = ""                  # where the lesson's project was saved when the lesson was left
    previous: str | None = None     # the user's document before the lesson started (shown again on leaving)
    done: list[str] = field(default_factory=list)   # keys of the steps completed

    def to_json(self) -> dict[str, Any]:
        return {"lesson": self.lesson, "step": self.step, "document": self.document, "file": self.file,
                "previous": self.previous, "done": list(self.done)}

    @classmethod
    def from_json(cls, data: Any) -> "Progress | None":
        if not isinstance(data, dict) or not isinstance(data.get("lesson"), str):
            return None
        try:
            step = int(data.get("step", 0))
        except (TypeError, ValueError):
            step = 0
        done = [str(key) for key in data.get("done", []) if isinstance(key, str)]
        return cls(data["lesson"], max(step, 0), data.get("document") or None, str(data.get("file") or ""),
                   data.get("previous") or None, done)


class LessonRun:
    """One lesson being followed: the current step, whether it is done, Next and Back."""

    def __init__(self, lesson_: Lesson, step: int = 0) -> None:
        self.lesson = lesson_
        self.index = min(max(step, 0), len(lesson_.steps) - 1)

    @property
    def step(self) -> Step:
        return self.lesson.steps[self.index]

    @property
    def last(self) -> bool:
        return self.index == len(self.lesson.steps) - 1

    def done(self, context: Context, step: Step | None = None) -> bool:
        """The step's check; an error while reading counts as "not yet" (logged, never raised)."""
        step = step or self.step
        try:
            return bool(step.check(context))
        except Exception:  # noqa: BLE001 - a check must never break the lesson box
            LOG.info("Lesson check %s/%s could not be evaluated", self.lesson.key, step.key, exc_info=True)
            return False

    def next(self) -> bool:
        if self.last:
            return False
        self.index += 1
        return True

    def back(self) -> bool:
        if self.index == 0:
            return False
        self.index -= 1
        return True

    def resume_at(self, context: Context, saved: int) -> int:
        """The step to resume at: the saved one, or the first lasting step before it that is no longer done (the
        user undid it, or the lesson's project could not be opened again)."""
        saved = min(max(saved, 0), len(self.lesson.steps) - 1)
        for index, step in enumerate(self.lesson.steps[:saved]):
            if step.lasting and not self.done(context, step):
                return index
        return saved


# ------------------------------------------------------------------------------------------------ checks
def cabinets(context: Context) -> list[dict[str, Any]]:
    return list((context.project() or {}).get("cabinets", []))


def solids(context: Context) -> list[dict[str, Any]]:
    return list((context.project() or {}).get("solids", []))


def _matches(parameters: dict[str, Any], where: dict[str, Any]) -> bool:
    for key, wanted in where.items():
        value = parameters.get(key)
        if callable(wanted):
            if not wanted(value):
                return False
        elif isinstance(wanted, float) or isinstance(value, float):
            if not isinstance(value, (int, float)) or abs(float(value) - float(wanted)) > 0.5:
                return False
        elif value != wanted:
            return False
    return True


def has_cabinet(count: int = 1, **where: Any) -> Check:
    """At least ``count`` cabinets in the lesson's project whose parameters match ``where`` (a value, a number
    within 0.5 mm, or a test)."""
    return lambda context: sum(_matches(c.get("parameters", {}), where) for c in cabinets(context)) >= count


def has_solid(count: int = 1, **where: Any) -> Check:
    return lambda context: sum(_matches(s.get("parameters", {}), where) for s in solids(context)) >= count


def has_room(context: Context) -> bool:
    room = (context.project() or {}).get("room")
    return bool(room and (room.get("spec") or {}).get("walls"))


def has_exception(key: str = "", role_prefix: str = "") -> Check:
    """A cabinet with a part exception (``key`` of it, on a role starting with ``role_prefix``)."""
    def check(context: Context) -> bool:
        for model in cabinets(context):
            for item in model.get("parameters", {}).get("overrides", ()) or ():
                if isinstance(item, dict) and (not key or item.get("key") == key) \
                        and str(item.get("role", "")).startswith(role_prefix):
                    return True
        return False
    return check


def no_finding(*codes: str) -> Check:
    """``checks_run`` reports none of these kitchen findings (and the project has something to check)."""
    def check(context: Context) -> bool:
        if not cabinets(context):
            return False
        found = context.read("checks_run", {}).get("kitchen", [])
        return not any(item.get("code") in codes for item in found)
    return check


def panel_is(key: str, value: Any) -> Check:
    return lambda context: context.panel(key) == value


def panel_in(key: str, values: Iterable[Any]) -> Check:
    chosen = tuple(values)
    return lambda context: context.panel(key) in chosen


def panel_test(key: str, test: Callable[[Any], bool]) -> Check:
    def check(context: Context) -> bool:
        value = context.panel(key)
        return value is not None and bool(test(value))
    return check


def exported(message: str) -> Check:
    """An export ended with this success message (the ``tr`` template the panel shows, e.g. "Labels saved: …")."""
    return lambda context: context.exported(message)


def all_of(*checks: Check) -> Check:
    return lambda context: all(check(context) for check in checks)


def any_of(*checks: Check) -> Check:
    return lambda context: any(check(context) for check in checks)


def texts(lessons_: Iterable[Lesson] | None = None) -> set[str]:
    """Every English text of the lessons (titles, summaries, steps) for the translation catalogue."""
    found: set[str] = set()
    for item in lessons_ if lessons_ is not None else lessons():
        found |= {item.title, item.summary}
        for step in item.steps:
            found |= {text for text in (step.text, step.detail) if text}
    return found
