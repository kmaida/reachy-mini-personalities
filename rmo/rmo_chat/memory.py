"""RMO's notes: what it knows about the family from one conversation to the next.

The notes are one small text file on this Mac, memory/notes.md (gitignored,
never committed): one fact per line, each starting with "- ". Anyone can open
it and change or delete lines; RMO reads it again on every turn.

Nothing here decides what is worth a note. Claude does, by ending a reply with
[remember: ...] or [forget: ...] (brain.py), so a note can only come from a
line that passed the gate and that RMO answered. This file keeps the notes
small and tidy:

  - at most MAX_NOTES notes of at most MAX_CHARS characters each
  - no duplicates (compared without capitals or punctuation)
  - when it's full, nothing is dropped to make room: the new note isn't kept
    until a note is forgotten. Claude is told when the notes are full and
    picks the one that matters least; the oldest notes are often the family's
    names, so "oldest out" would lose the wrong ones.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PATH = ROOT / "memory" / "notes.md"
MAX_NOTES = 40
MAX_CHARS = 160
EVERYTHING = "everything"  # [forget: everything] clears the notes

HEADER = """# What RMO remembers

One fact per line, each starting with "- ". Change or delete lines as you like;
RMO reads this file again on every turn. Only the "- " lines are kept when RMO
saves a note.
"""

# What add() answers.
SAVED, DUPLICATE, FULL, TOO_LONG, EMPTY = "saved", "already there", "full", "too long", "empty"


def tidy(text: str) -> str:
    """A note on one line."""
    return re.sub(r"\s+", " ", text).strip()


def _key(text: str) -> str:
    """A note without capitals or punctuation, for comparing."""
    return " ".join(re.sub(r"[^a-z0-9]+", " ", re.sub(r"['’]", "", text.lower())).split())


class Notes:
    def __init__(self, path: Path = PATH, max_notes: int = MAX_NOTES, max_chars: int = MAX_CHARS):
        self.path = Path(path)
        self.max_notes = max_notes
        self.max_chars = max_chars

    def load(self) -> list[str]:
        """The notes in the file, oldest first (none if there's no file yet)."""
        try:
            rows = self.path.read_text().splitlines()
        except FileNotFoundError:
            return []
        notes = [tidy(row.strip()[1:]) for row in rows if row.strip().startswith("-")]
        return [n for n in notes if n]

    def full(self) -> bool:
        return len(self.load()) >= self.max_notes

    def add(self, text: str) -> str:
        """Keep a note. Answers SAVED, or why it wasn't kept."""
        note = tidy(text)
        if not _key(note):
            return EMPTY
        if len(note) > self.max_chars:
            return TOO_LONG
        notes = self.load()
        if _key(note) in map(_key, notes):
            return DUPLICATE
        if len(notes) >= self.max_notes:
            return FULL
        self._write(notes + [note])
        return SAVED

    def forget(self, text: str) -> list[str]:
        """Remove the note `text` names and return what was removed.
        "everything" removes all of them. Otherwise the note with the same
        words; failing that, the one note that contains `text` or is contained
        in it. If several notes fit, none is removed: a wrong guess would
        delete something nobody asked to lose."""
        notes = self.load()
        want = _key(text)
        if not want or not notes:
            return []
        if want == EVERYTHING:
            gone = notes
        else:
            gone = [n for n in notes if _key(n) == want]
            if not gone:
                near = [n for n in notes if f" {want} " in f" {_key(n)} " or f" {_key(n)} " in f" {want} "]
                gone = near if len(near) == 1 else []
        if gone:
            self._write([n for n in notes if n not in gone])
        return gone

    def _write(self, notes: list[str]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(HEADER + "\n" + "".join(f"- {n}\n" for n in notes))
        os.replace(tmp, self.path)  # the file is never half-written
