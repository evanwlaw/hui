"""Small judgements about CC-CEDICT definitions, shared by the export (build.py)
and the app data step (mvp.py).

A definition is either a meaning ("to seem") or a note about the entry
("used in 似的[shi4 de5]", "variant of 欸[ei1]", "see 广州市[Guang3 zhou1 Shi4]",
"CL:個|个[ge4]"). A note can point at another entry, which then supplies the
meaning.
"""

from __future__ import annotations

import re
from typing import Any

NOTE_PREFIXES = ("see ", "cl:", "surname ", "also pr", "also written", "used in ")
# "see 廣州市|广州市[Guang3 zhou1 Shi4]", "variant of 欸[ei1]", "old variant of 和[he2]"
REFERENCE = re.compile(r"^(?:see(?: also)?|(?:[a-z-]+ )*variant of) (?:[^\s|\[]+\|)?([^\s|\[]+)\[([^\]]+)\]", re.IGNORECASE)


def is_note(definition: str) -> bool:
    """A CC-CEDICT definition in; True if it is a note about the entry rather than
    a meaning ("old variant of 和[he2]", "CL:個|个[ge4]", "surname He", "used in 傢伙")."""
    lower = definition.lower()
    return "variant of" in lower or lower.startswith(NOTE_PREFIXES)


def reference(definition: str) -> tuple[str, str] | None:
    """A definition in; the simplified word and pinyin it points to, if it is a
    "see" or "variant of" note ("see 廣州市|广州市[Guang3 zhou1 Shi4]" ->
    ("广州市", "Guang3 zhou1 Shi4")); None otherwise."""
    match = REFERENCE.match(definition.strip())
    return (match.group(1), match.group(2)) if match else None


def is_bound_entry(entry: dict[str, Any]) -> bool:
    """A CC-CEDICT reading in; True if its first definition only points to other
    words (似 shi4 "used in 似的[shi4 de5]"; "see ..."). A surname (冯 Feng2) or
    a variant spelling (诶 ei1 "variant of 欸[ei1]" "hey") still has a meaning;
    so does 喝 he1 "to drink / variant of 嗬"."""
    definitions = entry["definitions"]
    return not definitions or definitions[0].lower().startswith(("used in ", "see "))
