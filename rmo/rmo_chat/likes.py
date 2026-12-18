"""What RMO is into lately: likes it picked up itself, which fade unless it keeps them.

RMO's favorites (memory.py's SELF_PATH) are decided once and stay. These are
softer. A like starts with something RMO itself picked, made up or tried in a
conversation and enjoyed: Claude ends that reply with [like: ...] (brain.py).
From then on it goes with each message, under "Lately you like", and RMO may
go by it when a choice is its own. Then one of three things happens to it:

  - nothing: it fades FADE_DAYS after RMO noticed it
  - RMO comes back to it on a later day and keeps it, [keep like: ...]: it
    joins the favorites and stays
  - RMO has gone off it, [drop like: ...]: it goes now

One small text file on this Mac, memory/likes.md (gitignored), one like per
line with the day RMO noticed it. Anyone can change it in an editor. At most
MAX_LIKES at a time: a new one past that takes the place of the oldest, since
these are meant to turn over (unlike the notes, which never drop one to make
room).

Why it is this small: in the studies of 2026-12-15 and 16 (PROVISIONAL_RESULTS.md,
personality_pilot/comparison/RESULTS.md) likes RMO could add and keep changed
what it later chose in 21 of 22 comparisons, and it kept nearly everything it
did twice. Hence the fading, the cap, and a later day before a like can stay.
Separate "intentions" made RMO nag and ask the wrong person, and RMO starting
activities by itself pressed people: neither is here. A like never makes RMO
speak.
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path
from typing import NamedTuple

from .memory import MAX_CHARS, PATH, _key

LIKES_PATH = PATH.parent / "likes.md"
MAX_LIKES = 6
FADE_DAYS = 14  # a like is gone this many days after RMO noticed it
KEEP_AFTER_DAYS = 1  # and can be kept for good from this many days after: a later day

HEADER = f"""# What RMO is into lately

One like per line: "- " and the day RMO noticed it, then " | " and the like.
RMO adds one when it picked or made something itself and enjoyed it. A like
fades {FADE_DAYS} days after its day unless RMO keeps it, which moves it to self.md.
Change or delete lines as you like; RMO reads this file again for every message.

"""
_ROW = re.compile(r"-\s*(\d{4}-\d{2}-\d{2})\s*\|\s*(.+)")


class Like(NamedTuple):
    day: date  # when RMO noticed it
    text: str


class Likes:
    def __init__(self, path: Path = LIKES_PATH, today: Callable[[], date] = date.today):
        self.path, self.today = Path(path), today

    def load(self) -> list[Like]:
        """The likes that haven't faded, oldest first (none if there's no file
        yet). A line whose day can't be read is left alone in the file and
        isn't a like."""
        try:
            rows = self.path.read_text(errors="replace").splitlines()
        except FileNotFoundError:
            return []
        likes = []
        for row in rows:
            if match := _ROW.fullmatch(row.strip()):
                try:
                    day = date.fromisoformat(match[1])
                except ValueError:
                    continue
                if day + timedelta(days=FADE_DAYS) > self.today() and (text := " ".join(match[2].split())):
                    likes.append(Like(day, text))
        return sorted(likes, key=lambda like: like.day)  # sorted() keeps the file's order within a day

    def add(self, text: str, known: list[str] = ()) -> str | None:
        """Notice a like, today. Returns None, or why it wasn't kept. `known`
        are RMO's favorites: what is one already isn't a like. Past MAX_LIKES
        the oldest goes."""
        like, likes = " ".join(text.split()), self.load()
        key = _key(like)
        if not key:
            return "empty"
        if len(like) > MAX_CHARS or "|" in like:
            return "too long" if len(like) > MAX_CHARS else "has a | in it"
        if key in map(_key, [each.text for each in likes] + list(known)):
            return "already there"
        self.write((likes + [Like(self.today(), like)])[-MAX_LIKES:])
        return None

    def drop(self, text: str) -> list[Like]:
        """RMO has gone off it: the like with these words (capitals and
        punctuation aside) goes. Returns what went."""
        likes, key = self.load(), _key(text)
        gone = [like for like in likes if _key(like.text) == key]
        if gone:
            self.write([like for like in likes if like not in gone])
        return gone

    def keepable(self, text: str) -> Like | str:
        """The like with these words, if RMO may keep it for good now, or why
        not: it isn't one, or RMO noticed it too recently."""
        key = _key(text)
        like = next((like for like in self.load() if _key(like.text) == key), None)
        if like is None:
            return "no such like"
        if (self.today() - like.day).days < KEEP_AFTER_DAYS:
            return "noticed today"
        return like

    def write(self, likes: list[Like]) -> None:
        """The file with exactly these likes (and so without the faded ones)."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(HEADER + "".join(f"- {like.day.isoformat()} | {like.text}\n" for like in likes))
        os.replace(tmp, self.path)  # the file is never half-written

    def listing(self) -> str:
        """For Claude, beside each message."""
        likes = self.load()
        if not likes:
            return "Lately you like: nothing noticed yet."
        today = self.today()

        def since(day: date) -> str:
            days = (today - day).days
            return "today" if days <= 0 else "yesterday" if days == 1 else f"{days} days ago"

        return (f"Lately you like ({len(likes)} of {MAX_LIKES}):\n"
                + "\n".join(f"- {like.text} (noticed {since(like.day)})" for like in likes))
