"""RMO's riddles and brain teasers: a bank it tells from, and what it has told.

Asked for a riddle with nothing to go on, Claude tells the same few every time
(2026-12-08, eight fresh conversations: "what has hands but cannot clap?" in
seven of them), and RMO remembers no conversation past a restart. So the
riddles are here, not in Claude's head:

  the bank   riddles.json, beside profile.md: one entry per riddle, with its
             answer, other answers that are also right, a hint, and for some
             the reason the answer fits. Written to be understood on one
             hearing. Anyone can add to it; an entry that can't be read is
             left out, and the log says which.
  told       memory/riddles.json (gitignored): the numbers of the riddles RMO
             has told, oldest first, so that none comes back until every
             other one of its kind has been told.
  offers     with each message Claude gets the next one of each kind (a
             riddle, a brain teaser, a hard one), with its answer. It tells
             one by ending its reply with [riddle: 12] (brain.py).
  open       the riddle RMO told and nobody has solved yet, with its answer,
             also goes with each message, so Claude judges a guess against
             what is written here and never has to recall or make up an
             answer. [riddle: done] closes it. Not kept across a restart.
  guessing   while a riddle is open people may guess without RMO's name for
             longer than the usual follow-up (gate.py's GUESS_S). That lasts
             until the riddle is done, or until nobody has said anything to
             RMO for that long; RMO then says aloud that it has stopped
             listening for guesses (app.py), and the riddle stays open for
             anyone who says its name.
"""

from __future__ import annotations

import json
import logging
import os
import random
import re
from pathlib import Path
from typing import NamedTuple

log = logging.getLogger("rmo.riddles")

ROOT = Path(__file__).resolve().parent.parent
BANK = ROOT / "riddles.json"
TOLD = ROOT / "memory" / "riddles.json"
KINDS = ("riddle", "teaser")
DONE = "done"  # [riddle: done] closes the open one


class Riddle(NamedTuple):
    id: str
    kind: str  # "riddle" (what am I?) or "teaser" (a puzzle to reason out)
    hard: bool
    ask: str  # the riddle, as RMO says it
    answer: str
    hint: str
    why: str = ""  # why the answer fits, where that isn't plain
    also: tuple[str, ...] = ()  # other answers that count as right

    def in_words(self) -> str:
        """The riddle with everything Claude needs to tell and judge it."""
        also = f" Also right: {'; '.join(self.also)}." if self.also else ""
        why = f" Why: {self.why}" if self.why else ""
        return f"\"{self.ask}\" Answer: {self.answer}.{also}{why} Hint, only when asked: \"{self.hint}\""


# What a request for each kind is offered from.
POOLS = (
    ("a riddle", lambda r: r.kind == "riddle" and not r.hard),
    ("a brain teaser", lambda r: r.kind == "teaser" and not r.hard),
    ("a hard one", lambda r: r.hard),
)


def _text(value) -> str:
    return " ".join(value.split()) if isinstance(value, str) else ""


def load_bank(path: Path = BANK) -> list[Riddle]:
    """The riddles in the file, in its order (none if it can't be read). An
    entry without a number of its own, a kind, a question, an answer or a hint
    is left out."""
    try:
        rows = json.loads(Path(path).read_text())
    except (OSError, ValueError) as e:
        log.warning("can't read the riddles (%s): RMO has none of its own", e)
        return []
    out: dict[str, Riddle] = {}
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict):
            continue
        id = str(row.get("id", "")).strip()
        riddle = Riddle(id, row.get("kind"), row.get("hard") is True, _text(row.get("ask")), _text(row.get("answer")),
                        _text(row.get("hint")), _text(row.get("why")),
                        tuple(t for t in map(_text, row.get("also") if isinstance(row.get("also"), list) else ()) if t))
        if (not re.fullmatch(r"\w+", id) or id == DONE or id in out or riddle.kind not in KINDS
                or not (riddle.ask and riddle.answer and riddle.hint)):
            log.warning("riddle left out, it can't be read or its number is taken: %s", id or "(no number)")
            continue
        out[id] = riddle
    return list(out.values())


class Riddles:
    def __init__(self, bank: Path = BANK, told: Path = TOLD, shuffle=random.shuffle):
        self.path = Path(told)
        self.bank = {r.id: r for r in load_bank(bank)}
        # The order they are told in: mixed once per start, so that what is
        # offered stays the same from one message to the next.
        self.order = list(self.bank)
        shuffle(self.order)
        self.open: Riddle | None = None  # told, and not solved or given up yet
        self.listening = False  # guesses without RMO's name are being let through for it

    def told(self) -> list[str]:
        """The numbers of the riddles told, oldest first (none if there's no file)."""
        try:
            ids = json.loads(self.path.read_text()).get("told", [])
        except (OSError, ValueError, AttributeError):
            return []
        return [id for id in ids if isinstance(id, str) and id in self.bank] if isinstance(ids, list) else []

    def _save(self, told: list[str]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"told": told}))
        os.replace(tmp, self.path)  # the file is never half-written

    def offers(self) -> list[tuple[str, Riddle]]:
        """The next riddle of each kind: one not told yet, or once all of its
        kind have been, the one told longest ago. Never the open one."""
        told = self.told()
        out = []
        for label, fits in POOLS:
            pool = [id for id in self.order if fits(self.bank[id]) and self.bank[id] is not self.open]
            fresh = [id for id in pool if id not in told]
            again = [id for id in told if id in pool]
            if fresh or again:
                out.append((label, self.bank[(fresh or again)[0]]))
        return out

    def tell(self, id: str) -> str | None:
        """RMO told this riddle: it is the open one, people can guess, and it
        goes to the end of the told list. Returns None, or why not."""
        riddle = self.bank.get(id.strip().lstrip("#"))
        if riddle is None:
            return "not known"
        self._save([t for t in self.told() if t != riddle.id] + [riddle.id])
        self.open, self.listening = riddle, True
        return None

    def done(self) -> None:
        """The open riddle was solved, given up on or dropped."""
        self.open, self.listening = None, False

    def state(self) -> tuple[list[str], Riddle | None, bool]:
        """Everything a reply can change, to put back with `restore`."""
        return self.told(), self.open, self.listening

    def restore(self, state: tuple[list[str], Riddle | None, bool]) -> None:
        told, self.open, self.listening = state
        self._save(told)

    def listing(self, guess_s: float) -> str:
        """What Claude is told with each message: the open riddle, and the
        next ones it can tell. `guess_s` is how long after RMO speaks a guess
        gets through without its name."""
        rows = []
        if self.open is not None:
            how = (f"People may be guessing: what is said in the {guess_s / 60:g} minutes after you speak reaches you"
                   " without your name." if self.listening
                   else "You have stopped listening for guesses, so a guess needs your name now.")
            rows.append(f"Open riddle, [riddle: {self.open.id}], which you told and nobody has solved yet:"
                        f" {self.open.in_words()} {how}")
        offers = self.offers()
        if offers:
            rows.append("Riddles you can tell when someone asks for one (nobody hears this list but you):")
            rows += [f"- {label}, [riddle: {r.id}]: {r.in_words()}" for label, r in offers]
        return "\n".join(rows)
