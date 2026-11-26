"""What people call a part and a material (November 2026): "sağ dikmeyi meşe rengi suntalam yap".

``part_target`` turns the words for a part of a cabinet into its roles ("sağ dikme" → ``right``, "2. raf" →
``shelf_02``, "raflar" → every shelf) or into the setting of the whole cabinet ("kapaklar" → ``front_material``,
"gövde" → ``material``, "arkalık" → ``back_material``). ``material_name`` turns the words for a material into its
name in the material library: a type and a colour ("meşe rengi suntalam" → "Suntalam Meşe"; only a colour keeps the
part's own type: "ceviz yap" on a Suntalam part → "Suntalam Ceviz"). Turkish endings are taken as they come
("dikmeyi", "kapakları"): a word is known by its start. Pure Python.
"""
from dataclasses import dataclass
import re
from typing import Iterable

from mobilya.services import board_materials as bm

FOLD = str.maketrans("ıİşŞğĞüÜöÖçÇâÂîÎûÛ", "iissgguuoocCaaiiuu")
FILLER = {"rengi", "renk", "renkli", "yap", "yapin", "yapar", "olsun", "olarak", "malzeme", "malzemesi", "material",
          "colour", "color", "in", "as", "make", "to", "the", "a", "ile", "desen", "desenli", "bir", "tum", "butun",
          "hepsi", "all", "every", "cabinet", "dolap", "dolabin", "dolabi", "of"}
# Whole-cabinet settings, by the words people use (a plural or "all" asks for every one of them).
GROUPS = (("front_material", ("kapak", "on yuz", "onyuz", "cekmece on", "front", "door")),
          ("back_material", ("arkalik", "back panel", "back")),
          ("worktop_material", ("tezgah", "worktop")),
          ("material", ("govde", "kasa", "carcass", "body")))
PARTS = {"left": ("sol dikme", "sol yan", "left side", "left upright", "sol"),
         "right": ("sag dikme", "sag yan", "right side", "right upright", "sag"),
         "top": ("ust tabla", "tavan", "top panel", "top"),
         "bottom": ("alt tabla", "taban", "bottom panel", "bottom")}
COLOURS = {                     # a new colour's display colour and grain (the material library takes them)
    "beyaz": ("#f2f1ec", False), "white": ("#f2f1ec", False), "antrasit": ("#3f4347", False),
    "siyah": ("#1e1e1e", False), "black": ("#1e1e1e", False), "gri": ("#c4c6c6", False), "grey": ("#c4c6c6", False),
    "krem": ("#d9ccb6", False), "kasmir": ("#d9ccb6", False), "bej": ("#d6c4a8", False),
    "lacivert": ("#1f2a44", False), "mavi": ("#3b5a85", False), "yesil": ("#5b6b4e", False),
    "kirmizi": ("#8e2b2b", False), "mese": ("#b8915f", True), "oak": ("#b8915f", True),
    "sonoma": ("#c9a77c", True), "ceviz": ("#6e4a2f", True), "walnut": ("#6e4a2f", True),
    "kiraz": ("#9a5b3c", True), "wenge": ("#4a3426", True), "disbudak": ("#c9b18f", True),
    "kayin": ("#d2ad85", True), "teak": ("#8a5a33", True), "tik": ("#8a5a33", True), "zebrano": ("#a88a63", True),
    "akcaagac": ("#dcc39c", True), "cam": ("#d8b98a", True)}


def fold(text: str) -> str:
    """Lower case without Turkish letters, words only: "Sağ Dikmeyi" → "sag dikmeyi"."""
    return " ".join(re.sub(r"[^\w]+", " ", str(text).translate(FOLD).casefold()).split())


SOFT = {"k": "g", "p": "b", "t": "d"}      # a Turkish ending softens the last letter: kapak → kapağı, dolap → dolabı


def _starts(word: str, stem: str) -> bool:
    """Whether a word starts with a stem, its last letter softened too ("kapagi" starts with "kapak")."""
    return word.startswith(stem) or (stem[-1:] in SOFT and word.startswith(stem[:-1] + SOFT[stem[-1]]))


def _has(words: list[str], phrase: str) -> bool:
    """Whether every word of a phrase starts a word of the text, in order ("dikme" in "dikmeyi")."""
    wanted = phrase.split()
    for start in range(len(words) - len(wanted) + 1):
        if all(_starts(words[start + i], w) for i, w in enumerate(wanted)):
            return True
    return False


def _plural(words: list[str], stem: str) -> bool:
    return any(_starts(w, stem) and re.search(r"(lar|ler)", w) for w in words) or bool(
        {"tum", "butun", "hepsi", "all", "every"} & set(words))


@dataclass(frozen=True)
class Target:
    """Where a material goes: ``field`` a whole-cabinet setting, else ``roles`` (its parts)."""
    field: str = ""
    roles: tuple = ()
    words: str = ""             # how it was understood, for the answer


def part_target(text: str, parts: Iterable[tuple[str, str, str]]) -> Target | None:
    """The parts (``parts``: role, English name, name in the interface language) the words mean, or None."""
    parts = list(parts)
    words = fold(text).split()
    roles = [role for role, *_ in parts]
    number = next((int(w) for w in words if w.isdigit()), None)
    for stem, kind in (("raf", "shelf"), ("shel", "shelf"), ("kapak", "door"), ("door", "door")):
        if not any(_starts(w, stem) for w in words):
            continue
        family = sorted(r for r in roles if r.startswith(kind + "_"))
        if number is not None:
            chosen = [r for r in family if re.fullmatch(rf"{kind}_0*{number}", r)]
            if chosen:
                return Target(roles=tuple(chosen), words=f"{kind} {number}")
        if kind == "door" and family and ("sol" in words or "left" in words):
            return Target(roles=(family[0],), words="left door")
        if kind == "door" and family and ("sag" in words or "right" in words):
            return Target(roles=(family[-1],), words="right door")
        if kind == "shelf" and family:
            return Target(roles=tuple(family), words="every shelf")
        if kind == "door" and (_plural(words, stem) or len(family) != 1):
            return Target(field="front_material", words="the fronts")
        if family:
            return Target(roles=(family[0],), words=family[0])
    for field, phrases in GROUPS:
        if any(_has(words, phrase) for phrase in phrases):
            return Target(field=field, words=field)
    for role, phrases in PARTS.items():
        if role in roles and any(_has(words, phrase) for phrase in phrases):
            return Target(roles=(role,), words=role)
    best, found = 0, None                        # the part's own name ("Ara bölme 2", "Partition 2")
    for role, english, local in parts:
        for name in (english, local, role.replace("_", " ")):
            name_words = fold(name).split()
            if name_words and _has(words, " ".join(name_words)) and len(name_words) > best:
                best, found = len(name_words), role
    return Target(roles=(found,), words=found) if found else None


def material_name(text: str, library: list, current: str = "") -> tuple[str, bool]:
    """(the material's name, whether the library has it) the words mean: a known type and a colour; only a colour
    keeps ``current``'s type; a colour the library does not know yet still makes the name ("zebrano suntalam" →
    "Suntalam Zebrano")."""
    words = [w for w in fold(text).split() if w not in FILLER]
    whole = next((m for m in library if fold(m.name) == " ".join(words)), None)
    if whole is not None:
        return whole.name, True
    kinds = sorted({m.type for m in library} | ({bm.type_of(library, current)} if current else set()),
                   key=lambda k: -len(fold(k)))
    kind = next((k for k in kinds if fold(k) and _has(words, fold(k))), "")
    left = list(words)
    for w in fold(kind).split():                 # the type's words taken out; what is left is the colour
        hit = next((x for x in left if _starts(x, w)), None)
        if hit is not None:
            left.remove(hit)
    kind = kind or (bm.type_of(library, current) if current else "")
    colours = sorted({m.colour for m in library if m.colour}, key=lambda c: -len(fold(c)))
    colour = next((c for c in colours if fold(c) and _has(left, fold(c))), "")
    if not colour and left:
        colour = " ".join(w.capitalize() for w in left)
    if not kind:
        return "", False
    name = bm.default_name(kind, colour)
    entry = next((m for m in library if m.type == kind and fold(m.colour) == fold(colour)), None) or bm.find(library,
                                                                                                             name)
    return (entry.name, True) if entry else (name, False)


def new_material(name: str, library: list) -> bm.BoardMaterial:
    """A material the library does not have yet: its type, its colour, a display colour and grain from the colour's
    words where they are known."""
    kind = bm.type_of(library, name)
    colour = " ".join(name.split())[len(kind):].strip() if fold(name) != fold(kind) else ""
    hex_colour, grain = next(((h, g) for word, (h, g) in COLOURS.items() if word in fold(colour).split()), ("", False))
    return bm.BoardMaterial(" ".join(name.split()), kind, colour, hex_colour, grain=grain).check()
