"""RMO's notes: what it knows about the family from one conversation to the next.

One small text file on this Mac, memory/notes.md (gitignored): one fact per
line, each starting with "- ". Anyone can change it in an editor. Claude decides
what is worth a note (brain.py); this file only keeps them few and short:

  - at most MAX_NOTES notes of at most MAX_CHARS characters, no duplicates
  - when full, a new note isn't kept and nothing is dropped to make room: the
    oldest notes are often the family's names
  - a note is forgotten only by its exact words (capitals and punctuation
    aside), or all of them by "everything"; a near match removes nothing
"""

from __future__ import annotations

import os
import re
from pathlib import Path

PATH = Path(__file__).resolve().parent.parent / "memory" / "notes.md"
MAX_NOTES = 40
MAX_CHARS = 160
EVERYTHING = "everything"  # [forget: everything] clears the notes

HEADER = """# What RMO remembers

One fact per line, each starting with "- ". Change or delete lines as you like;
RMO reads this file again for every message. Only the "- " lines are kept when
RMO saves a note.

"""

# RMO's facts about itself (brain.py's [self: ...]), kept the same way as the
# notes in a file of their own, so that its favorites stay its favorites.
SELF_PATH = PATH.parent / "self.md"
MAX_SELF = 60
SELF_HEADER = """# What RMO has decided about itself

Its favorites and opinions, one per line, each starting with "- ". RMO adds one
the first time someone asks, and answers the same way after that. Change or
delete lines as you like; RMO reads this file again for every message.

"""


def _key(text: str) -> str:
    """A note without capitals or punctuation, for comparing (in any alphabet)."""
    return " ".join(re.sub(r"[\W_]+", " ", re.sub(r"['’]", "", text.casefold())).split())


class Notes:
    def __init__(self, path: Path = PATH, max_notes: int = MAX_NOTES, header: str = HEADER):
        self.path = Path(path)
        self.max_notes = max_notes
        self.header = header

    def load(self) -> list[str]:
        """The notes in the file, oldest first (none if there's no file yet)."""
        try:
            rows = self.path.read_text(errors="replace").splitlines()
        except FileNotFoundError:
            return []
        notes = (" ".join(row.strip()[1:].split()) for row in rows if row.strip().startswith("-"))
        return [note for note in notes if note]

    def add(self, text: str) -> str | None:
        """Keep a note. Returns None, or why it wasn't kept."""
        note, notes = " ".join(text.split()), self.load()
        key = _key(note)
        if key in ("", EVERYTHING):  # a note called "everything" couldn't be forgotten by itself
            return "empty"
        if len(note) > MAX_CHARS:
            return "too long"
        if key in map(_key, notes):
            return "already there"
        if len(notes) >= self.max_notes:
            return "full"
        self._write(notes + [note])
        return None

    def forget(self, text: str) -> list[str]:
        """Remove the note with the words of `text`, or every note for
        "everything". Returns what was removed."""
        notes, key = self.load(), _key(text)
        gone = notes if key == EVERYTHING else [note for note in notes if _key(note) == key]
        if gone:
            self._write([note for note in notes if note not in gone])
        return gone

    def _write(self, notes: list[str]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(self.header + "".join(f"- {note}\n" for note in notes))
        os.replace(tmp, self.path)  # the file is never half-written
