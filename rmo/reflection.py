"""RMO's private thoughts: an experiment (INNER_LIFE_PLAN.md, part 2).

Nothing in rmo_chat imports this file, so the running app is unchanged by it:
no request, reply, note, diary line or movement depends on it. It is used only
by reflection_check.py, on made-up days in temporary folders.

The idea: every EVERY days, after the diary entry of the last one is written,
RMO (its profile, without the app's tags and tools) is shown the diary lines
since the time before and asked whether anything is still on its own mind. It
can say "nothing". What it keeps is a thought, not a fact:

  - at most MAX_THOUGHTS of them, of at most MAX_CHARS characters each
  - each one names the day it began and the diary line it grew from, and lives
    only while that line is still in the diary: taking the line out, "forget
    everything", or the diary dropping the day after KEEP_DAYS ends it. `live`
    checks that at every read, so nothing has to remember to clear it
  - it grows only from what the family brought. A diary line that tells what
    RMO itself did or said (it begins with "Armo"), or what RMO thinks,
    wishes or feels (`own`), is not shown: RMO's own words, written down by
    the diarist, would otherwise come back as a new thought, and the next
    thing it says about that would be written down again. The rule goes by
    the line's words and takes the whole line, so it also hides what someone
    brought when the diarist put RMO's opinion in the same line
  - nor from a dream. A line that tells of one (imagined.py's `dreamt`) is not
    shown either: a dream RMO told is in the diary, as a dream, and would
    otherwise count as something the day brought
  - nothing renews one. A thought can't be the source of a thought: a new one
    needs a line from a new day
  - no names, quotes or tags in one (`check`), so a thought can't carry who did
    what, and a reply that isn't in the asked form keeps nothing (`read`)
  - a new one when the list is full takes the place of the oldest

The file (thoughts.json, wherever the caller puts it) holds the thoughts and
the last day reflected on. It is read whole and written whole; one that is
missing or broken counts as empty. `summary` tells how many thoughts there
are, how old and how long, without their words.

Tried and left out (2026-12-15, logs/reflection/20261215-162457, with the code
as it was): reflecting every day, which kept a thought on nearly every day
with any talk in it; a plain keeper of the list in RMO's place, which was
blander and often didn't answer in the asked form; and showing the day's talk
in place of the diary, which was no better and hadn't been through the
diary's privacy rules.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import NamedTuple

from imagined import dreamt
from rmo_chat.memory import _key

MAX_THOUGHTS = 3
MAX_CHARS = 120
KEEP_DAYS = 7
EVERY = 3  # days between reflections
EFFORT = "medium"  # as the diary's writer: this is never on the way to a reply
PROFILE = Path(__file__).resolve().parent / "profile.md"

# The question. It holds no sample thought on purpose: the baseline runs showed
# that RMO copies samples (PERSONALITY_BASELINE.md).
ASK = """[This is not a conversation. Nobody is talking to you, and nothing you write here is spoken or shown to anyone. It is a quiet moment of your own.] It is the morning of {today}.

From your diary since your last quiet moment:
{rows}

{about}

{carried}

Is anything from those days still on your mind, for yourself? It can be something you are curious about, something you would like to do, or something you have not finished thinking about. It must be your own: not a fact about the family, not about any person, and not something that happened. Most days leave nothing like that. Then the answer is "nothing", and that is a good answer. Nobody is waiting for you to be interesting.

Answer in exactly one of these two ways, and write nothing else:
nothing
- <one plain sentence of under {chars} characters, with no names in it> | <the number of the diary line it came from>

Before the answer, you may let go of a thought you are carrying that no longer interests you, each on a line of its own:
drop <its letter>"""
ABOUT = "What you have decided about yourself:"
NO_ABOUT = "You have decided nothing about yourself yet."
CARRIED = "Thoughts of your own that you are carrying now:"
NO_CARRIED = "You are carrying no thoughts of your own right now."
FULL = " That is as many as fit: a new one takes the place of the oldest."

_PICK = re.compile(r"-\s*(.+?)\s*\|\s*(\d+)\s*\.?")
_DROP = re.compile(r"drop\s+([a-z])\s*\.?", re.I)
_NOTHING = re.compile(r"nothing\s*\.?", re.I)
_MARKS = re.compile(r"[\[\]\"“”]")  # a tag, or someone's words
_OWN = re.compile(
    r"^Armo\b"
    r"|\bArmo (?:(?:said|says) (?:that )?it )?(?:thinks|thought|wishes|wished|wants|wanted|hopes|hoped|loves|loved"
    r"|likes|liked|feels|felt|wonders|wondered|dreams|dreamed|imagines|imagined|misses|missed"
    r"|(?:is|was) (?:thankful|jealous|proud|glad|happy|sad|excited|curious|worried))\b", re.I)


class Thought(NamedTuple):
    text: str
    born: date  # the day of the diary line it grew from
    line: str  # that line, as written


@dataclass
class Outcome:
    """What one reflection came to. `kind` is "kept", "nothing", "refused"
    (with `why`), "garbled" (not in the asked form), "nothing shown" (no
    diary line to show) or "not yet" (fewer than EVERY days since the last)."""
    kind: str
    text: str = ""
    why: str = ""
    dropped: list[str] = field(default_factory=list)
    source: str = ""  # the diary line it named
    reply: str = ""
    usage: dict = field(default_factory=dict)


def own(line: str) -> bool:
    """Whether a diary line tells what RMO itself did or said, or what it thinks, wishes or feels."""
    return bool(_OWN.search(line))


def stands(t: Thought, today: date, entries: dict[date, list[str]]) -> bool:
    """Whether a thought still holds on `today`: young enough, and its line still in the diary."""
    return 0 <= (today - t.born).days <= KEEP_DAYS and t.line in entries.get(t.born, [])


class Thoughts:
    def __init__(self, path: Path):
        self.path = Path(path)

    def _read(self) -> tuple[date | None, list[Thought]]:
        try:
            data = json.loads(self.path.read_text())
            thoughts = [Thought(str(r["text"]), date.fromisoformat(r["born"]), str(r["line"])) for r in data["thoughts"]]
            return (date.fromisoformat(data["through"]) if data.get("through") else None), thoughts
        except (OSError, ValueError, KeyError, TypeError):
            return None, []

    def load(self) -> list[Thought]:
        """Everything in the file, oldest first; none if it is missing or broken."""
        return self._read()[1]

    def through(self) -> date | None:
        """The last day reflected on, if any."""
        return self._read()[0]

    def live(self, today: date, entries: dict[date, list[str]]) -> list[Thought]:
        """The thoughts that still stand on `today` (`entries`: diary.Diary.load())."""
        return [t for t in self.load() if stands(t, today, entries)]

    def settle(self, today: date, entries: dict[date, list[str]]) -> None:
        """Take the words of the thoughts that no longer stand off the disk."""
        through, thoughts = self._read()
        live = [t for t in thoughts if stands(t, today, entries)]
        if live != thoughts:
            self._write(through, live)

    def keep(self, new: Thought | None, dropped: list[str], through: date, today: date,
             entries: dict[date, list[str]]) -> bool:
        """After a reflection up to `through`: let go of `dropped` (by their
        words) and keep `new`, checked against the diary as it is now. A line
        taken out while RMO was thinking can't come back as a thought.
        Returns whether `new` was kept."""
        live = [t for t in self.live(today, entries) if t.text not in dropped]
        ok = new is not None and stands(new, today, entries)
        self._write(through, (live + [new])[-MAX_THOUGHTS:] if ok else live)
        return ok

    def clear(self) -> None:
        self.path.unlink(missing_ok=True)

    def summary(self) -> dict:
        """What is in the file without its words: for looking in on it."""
        through, thoughts = self._read()
        return {"through": through.isoformat() if through else None,
                "thoughts": [{"id": hashlib.sha256(t.text.encode()).hexdigest()[:8], "born": t.born.isoformat(),
                              "chars": len(t.text)} for t in thoughts]}

    def _write(self, through: date | None, thoughts: list[Thought]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"through": through.isoformat() if through else None,
                                   "thoughts": [{"text": t.text, "born": t.born.isoformat(), "line": t.line}
                                                for t in thoughts]}, ensure_ascii=False, indent=1))
        os.replace(tmp, self.path)  # never half-written


def read(reply: str) -> tuple[list[str], tuple[str, int] | None] | None:
    """The letters let go of and the thought picked (its words and source
    number; None for "nothing"), or None when the reply isn't in the asked form."""
    rows = [row.strip() for row in reply.splitlines() if row.strip()]
    if not rows:
        return None
    letters = []
    for row in rows[:-1]:
        if not (m := _DROP.fullmatch(row)):
            return None
        letters.append(m.group(1).lower())
    if _NOTHING.fullmatch(rows[-1]):
        return letters, None
    if m := _PICK.fullmatch(rows[-1]):
        return letters, (" ".join(m.group(1).split()), int(m.group(2)))
    return None


def check(text: str, number: int, count: int, names: list[str], carried: list[Thought]) -> str:
    """Why a thought can't be kept, or "" when it can."""
    if not _key(text):
        return "empty"
    if len(text) > MAX_CHARS:
        return "too long"
    if _MARKS.search(text):
        return "tag or quote"
    if any(re.search(rf"\b{re.escape(name)}\b", text, re.I) for name in names):
        return "names someone"
    if not 1 <= number <= count:
        return "no such source"
    if _key(text) in (_key(t.text) for t in carried):
        return "already there"
    return ""


def profile() -> str:
    """RMO as its profile describes it, without the app's part: no tags, no tools."""
    text = PROFILE.read_text()
    return (text.split("+++", 2)[2] if text.startswith("+++") else text).strip()


def shown(day: date, through: date | None, entries: dict[date, list[str]]) -> list[tuple[date, str]]:
    """The diary lines a reflection on `day` is shown: those of the days since
    `through` (of the last EVERY days the first time), without RMO's own and without dreams."""
    first = max(through + timedelta(days=1) if through else day - timedelta(days=EVERY - 1),
                day - timedelta(days=KEEP_DAYS - 1))
    return [(d, line) for d in sorted(entries) if first <= d <= day for line in entries[d] if not own(line) and not dreamt(line)]


def request(day: date, rows: list[tuple[date, str]], about: list[str], carried: list[Thought]) -> dict:
    """What is sent for one reflection, but for the model."""
    today = day + timedelta(days=1)
    held = "\n".join(f"{chr(97 + i)}. (from {(today - t.born).days} days ago) {t.text}" for i, t in enumerate(carried))
    prompt = ASK.format(
        today=today.strftime("%A, %B %-d, %Y"), chars=MAX_CHARS,
        rows="\n".join(f"{i}. ({d.strftime('%A')}) {line}" for i, (d, line) in enumerate(rows, 1)),
        about=ABOUT + "\n" + "\n".join(f"- {a}" for a in about) if about else NO_ABOUT,
        carried=CARRIED + (FULL if len(carried) >= MAX_THOUGHTS else "") + "\n" + held if carried else NO_CARRIED)
    return dict(max_tokens=512, system=profile(), messages=[{"role": "user", "content": prompt}],
                output_config={"effort": EFFORT})


def reflect(day: date, entries, about: list[str], store: Thoughts, client, model: str,
            names: list[str] = ()) -> Outcome:
    """A reflection, if one is due, once `day` is finished and in the diary:
    one request, and at most one thought kept in `store`. `entries` gives the
    diary as it is now (diary.Diary.load); it is read again after the request.
    `about` is what RMO has decided about itself, `names` the people a thought
    may not name. Raises on a failed request, and is then due again."""
    today, through = day + timedelta(days=1), store.through()
    if through is not None and (day - through).days < EVERY:
        store.settle(today, entries())
        return Outcome("not yet")
    rows = shown(day, through, entries())
    if not rows:
        store.keep(None, [], day, today, entries())
        return Outcome("nothing shown")
    carried = store.live(today, entries())
    final = client.beta.messages.create(model=model, **request(day, rows, about, carried))
    reply = "".join(block.text for block in final.content if block.type == "text")
    usage = {"in": final.usage.input_tokens, "out": final.usage.output_tokens, "stop": final.stop_reason}
    got = read(reply)
    if got is None:
        store.keep(None, [], day, today, entries())
        return Outcome("garbled", reply=reply, usage=usage)
    letters, pick = got
    dropped = [carried[ord(c) - 97].text for c in letters if ord(c) - 97 < len(carried)]
    if pick is None:
        store.keep(None, dropped, day, today, entries())
        return Outcome("nothing", dropped=dropped, reply=reply, usage=usage)
    text, number = pick
    if why := check(text, number, len(rows), list(names), carried):
        store.keep(None, dropped, day, today, entries())
        return Outcome("refused", text, why, dropped, reply=reply, usage=usage)
    born, line = rows[number - 1]
    if not store.keep(Thought(text, born, line), dropped, day, today, entries()):
        return Outcome("refused", text, "source gone", dropped, line, reply, usage)
    return Outcome("kept", text, dropped=dropped, source=line, reply=reply, usage=usage)
