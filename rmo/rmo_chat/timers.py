"""RMO's timers and reminders: what it says by itself when the time comes.

One small file on this Mac, memory/timers.json (gitignored), so a reminder
survives a restart. Claude decides what to set (brain.py: a reply ends with
[timer: 300 | pasta], [remind: 2026-12-07 07:00 | take the trash out] or
[cancel: pasta]); this file keeps them, says which are due, and builds the line
RMO says then. That line is fixed words plus the label, made on this Mac with no
call to Claude, so it works with no network.

  - at most MAX_WAITING at once; none sooner than SOONEST_S or further ahead
    than FURTHEST_S
  - each is said at most SAYS times: when it comes due, and once more AGAIN_S
    later unless someone answered
  - one that came due while RMO was off (or the Mac asleep) is said when RMO is
    back, in words that say it's late; more than STALE_S late, it is dropped
    unsaid, and so is a second saying that is LATE_S late
  - cancelled by its label (capitals, punctuation and the word "timer" aside),
    or all of them by "everything"; no label may be "everything"

Times are the Mac's clock, time.time(), so they mean the same after a restart;
tests pass their own clock.
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

log = logging.getLogger("rmo.timers")

PATH = Path(__file__).resolve().parent.parent / "memory" / "timers.json"
MAX_WAITING = 10
MAX_LABEL = 80  # characters
SOONEST_S = 5
FURTHEST_S = 366 * 86400.0
SAYS = 2  # times one is said, at most
AGAIN_S = 30.0  # from the first time to the second
LATE_S = 120.0  # said this long after it was due, the line says it's late; a second saying is dropped
STALE_S = 12 * 3600.0  # this late, nobody wants it any more
PAST_S = 60.0  # "at 6:42", asked at 6:42 and a few seconds, still counts
EVERYTHING = ("everything", "all")  # [cancel: everything]
_ASIDE = ("the", "timer", "timers", "reminder", "reminders")  # not part of a label when comparing

_SECONDS = re.compile(r"\+?(\d{1,9})\s*(?:s|sec|secs|seconds?)?", re.I)
_CLOCK = ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%dT%H:%M:%S")
_DATE = "%A, %B %-d, %Y, %-I:%M %p"


@dataclass
class Item:
    kind: str  # "timer" or "reminder"
    label: str  # what it's for: "pasta", "take the trash out"
    at: float  # when it comes due
    said: int = 0  # times RMO has said it
    again: float = 0.0  # when to say it once more, after the first time

    @property
    def next(self) -> float:
        """When RMO should say it next."""
        return self.again if self.said else self.at

    @property
    def name(self) -> str:
        return f'{self.kind} "{self.label}"' if self.label else f"{self.kind} with no label"


def _key(label: str) -> str:
    """A label without capitals, punctuation, "the" or "timer", for comparing:
    "the pasta timer" cancels "pasta"."""
    words = re.sub(r"[\W_]+", " ", re.sub(r"['’]", "", label.casefold())).split()
    return " ".join(w for w in words if w not in _ASIDE)


def _clock(text: str) -> float | None:
    """A local date and time ("2026-12-07 07:00") on the Mac's clock, or None
    if it isn't one."""
    for form in _CLOCK:
        try:
            return datetime.strptime(text, form).timestamp()
        except (ValueError, OverflowError):
            pass
    return None


def _span(seconds: float) -> str:
    """A length of time in two units, rounded to the smaller one: "4 minutes
    10 seconds", "1 hour 30 minutes", "2 days 5 hours"."""
    s = max(0, round(seconds))
    step = 3600 if s >= 86400 else 60 if s >= 3600 else 1
    s = round(s / step) * step
    units = [(s // 86400, "day"), (s % 86400 // 3600, "hour"), (s % 3600 // 60, "minute"), (s % 60, "second")]
    named = [f"{n} {unit}{'' if n == 1 else 's'}" for n, unit in units if n]
    return " ".join(named[:2]) or "0 seconds"


class Timers:
    def __init__(self, path: Path = PATH, now: Callable[[], float] = time.time, max_waiting: int = MAX_WAITING):
        self.path = Path(path)
        self.now = now
        self.max_waiting = max_waiting
        self.items = self._load()

    # -- what Claude's tags ask for ----------------------------------------

    def set(self, kind: str, text: str, asked: float | None = None) -> Item | str:
        """Set what a tag asked for. `text` is "when | label", and "when" is
        seconds ("300"), counted from `asked` (when the person asked; now if
        left out), or a local date and time ("2026-12-07 07:00"). Returns the
        new item, or why nothing was set."""
        now = self.now()
        when, _, label = text.partition("|")
        when, label = " ".join(when.split()), " ".join(label.split()).rstrip(".!?")
        if m := _SECONDS.fullmatch(when):
            if int(m[1]) < SOONEST_S:
                return "too soon"
            at = (now if asked is None else asked) + int(m[1])
        elif (at := _clock(when)) is None:
            return "no time it can read"
        elif at < now - PAST_S:
            return "in the past"
        if at - now > FURTHEST_S:
            return "too far ahead"
        if len(label) > MAX_LABEL:
            return "label too long"
        if _key(label) in EVERYTHING:  # it couldn't be cancelled by itself
            return "no label it can use"
        if len(self.items) >= self.max_waiting:
            return "full"
        item = Item("timer" if kind == "timer" else "reminder", label, at)
        self.items.append(item)
        self._save()
        return item

    def cancel(self, label: str) -> list[Item]:
        """Remove every timer and reminder with this label, or all of them for
        "everything". Returns what was removed."""
        key = _key(label)
        if not label.strip(" .!?"):  # an empty tag cancels nothing ("timer" alone means the one with no label)
            return []
        return self._remove([item for item in self.items if key in EVERYTHING or _key(item.label) == key])

    def drop(self, item: Item) -> None:
        """Take back one that was just set (the line that set it wasn't for RMO)."""
        self._remove([item for it in self.items if it is item])

    def put_back(self, items: list[Item]) -> None:
        """Take back a cancelling: these are waiting again."""
        self.items += [item for item in items if not any(item is it for it in self.items)]
        self._save()

    # -- what the app does when the time comes -----------------------------

    def due(self, within: float = 0.0) -> list[Item]:
        """What RMO should say now (or in the next `within` seconds), soonest
        first. One that is too late to be worth saying is dropped here: half
        a day for the first time, two minutes for the second."""
        now = self.now()
        for item in self._remove([it for it in self.items if now - it.next > (LATE_S if it.said else STALE_S)]):
            log.info("%s was due %s ago and RMO couldn't say it: dropped", item.name, _span(now - item.next))
        return sorted((it for it in self.items if it.next <= now + within), key=lambda it: it.next)

    def line(self, item: Item) -> str:
        """The words RMO says for it: the first time, once more, or late."""
        late = not item.said and self.now() - item.at > LATE_S
        if item.kind == "timer":
            label = re.sub(r"^the\s+|\s*\btimer$", "", item.label, flags=re.I)
            what = f"the {label} timer" if label else "the timer"
            if item.said:
                return f"Armo says it one more time, {what} is done!"
            if late:
                return f"Oh no, Armo is late! {what[0].upper()}{what[1:]} finished a while ago."
            return f"Ding ding ding, {what} is done!"
        what = f": {item.label}" if item.label else " for you"
        if item.said:
            return f"Armo says it one more time, here is your reminder{what}!"
        if late:
            return f"Oh no, Armo is late with a reminder{what}!"
        return f"Ding dong, Armo has a reminder{what}!"

    def said(self, item: Item) -> None:
        """RMO said it: once more later, or done."""
        item.said += 1
        if item.said >= SAYS:
            self._remove([item])
        elif any(it is item for it in self.items):
            item.again = self.now() + AGAIN_S
            self._save()

    def answered(self) -> list[Item]:
        """Someone spoke to RMO: what it already said once isn't said again.
        Returns what that settled."""
        return self._remove([item for item in self.items if item.said])

    # -- what Claude sees ---------------------------------------------------

    def listing(self) -> str:
        """Everything waiting, with how long each has left, for the message
        that carries the time: "how long is left?" needs no arithmetic."""
        if not self.items:
            return "Your timers and reminders: none."
        now = self.now()
        full = " They are full: you can't set another." if len(self.items) >= self.max_waiting else ""
        rows = []
        for item in sorted(self.items, key=lambda it: it.at):
            if item.said:
                state = "your voice just said it's due, and says so once more unless someone answers"
            elif item.at <= now:
                state = "due now: your voice is about to say so"
            else:
                state = f"due in {_span(item.at - now)}, on {datetime.fromtimestamp(item.at).strftime(_DATE)}"
            rows.append(f"- {item.name}: {state}")
        return f"Your timers and reminders ({len(self.items)} of {self.max_waiting}).{full}\n" + "\n".join(rows)

    # -- the file -----------------------------------------------------------

    def _remove(self, gone: list[Item]) -> list[Item]:
        if gone:
            self.items = [item for item in self.items if not any(item is g for g in gone)]
            self._save()
        return gone

    def _load(self) -> list[Item]:
        """What was waiting when RMO last ran (nothing if there's no file, or
        it can't be read: a broken file must not keep RMO from starting)."""
        try:
            rows = json.loads(self.path.read_text())
            items = [Item(str(r["kind"]), str(r["label"]), float(r["at"]), int(r.get("said", 0)),
                          float(r.get("again", 0.0))) for r in rows]
            for item in items:
                datetime.fromtimestamp(item.at), datetime.fromtimestamp(item.again)  # real times, or it raises
            return items
        except FileNotFoundError:
            return []
        except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError) as e:
            log.error("couldn't read %s, starting with no timers: %r", self.path.name, e)
            return []

    def _save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps([asdict(item) for item in self.items], indent=1) + "\n")
            os.replace(tmp, self.path)  # the file is never half-written
        except OSError as e:  # still kept until RMO stops; lost by a restart
            log.error("couldn't save the timers: %s", e)
