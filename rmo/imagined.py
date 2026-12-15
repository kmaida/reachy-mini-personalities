"""What RMO dreams stays a dream: an experiment (INNER_LIFE_PLAN.md, part 4).

Nothing in rmo_chat imports this file, so the running app is unchanged by it.

Asked what it dreamed, RMO tells a dream, and says that it was one. The dream
trial (dream_check.py, logs/dream/20261215-170934) found two ways it then
stops being one:

  - RMO sometimes ends the telling with [self: Armo dreamed about ...], and
    brain.py keeps that with its favorites and opinions, for good. `SelfNotes`
    is that store with one more reason not to keep a note: it tells of a
    dream. Like a note that is too long, it is simply not kept, and the log
    says why.
  - the diarist writes down that RMO told a dream, which is true and stays in
    the diary. But reflection.py would take that line for something the day
    brought. `dreamt` is how it knows the line, and leaves it out.

The rule goes by the word: a note or line that says dream, dreamed, dreaming
or nightmare. So "Armo's dream is to see the creek" isn't kept either; said as
a wish, it is.

To use `SelfNotes` at home, app.py would build `me` from it in place of Notes
(one line). That has not been done.
"""

from __future__ import annotations

import re

from rmo_chat.memory import Notes

_DREAM = re.compile(r"\b(?:dream(?:s|t|ed|ing)?|nightmares?)\b", re.I)


def dreamt(text: str) -> bool:
    """Whether a note or a diary line tells of a dream."""
    return bool(_DREAM.search(text))


class SelfNotes(Notes):
    """What RMO has decided about itself (memory.py), without its dreams."""

    def add(self, text: str) -> str | None:
        return "a dream" if dreamt(text) else super().add(text)
