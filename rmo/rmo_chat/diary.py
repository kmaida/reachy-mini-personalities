"""RMO's past: today's talk on disk, and a short diary of the days before.

Two kinds of file on this Mac, in memory/ (gitignored):

  memory/days/2026-12-11.jsonl  every exchange RMO answered that day, one JSON
      line each: when, what the person said and what RMO said, as the history
      has them. Lines RMO stayed quiet for, and lines it only listened to for
      a voice, are not written. A day runs from DAY_STARTS to DAY_STARTS, so
      talk after midnight is still the evening's. After a restart RMO starts
      from the last exchanges of today's file (`Days.recent`).
  memory/diary.md  one entry per day, a few "- " lines under a "## 2026-12-10"
      heading, for the last KEEP_DAYS days. Anyone can change it in an editor.

`Diarist` turns each finished day's file into a diary entry, on a thread of
its own: one Claude request per day, then the day's file is deleted. A day is
finished SETTLE after it ends. The diarist looks every CHECK_S, so nothing
about it waits on a reply, and a request that fails is tried again next time
(FAILS times at most, until RMO restarts). The entry is written before the
file is deleted; a file whose day is already in the diary, or too old to be
kept, is only deleted.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import threading
from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path

from .memory import _key

log = logging.getLogger("rmo.diary")

MEMORY = Path(__file__).resolve().parent.parent / "memory"
DAY_STARTS = 4  # o'clock: a day's talk runs until four the next morning
KEEP_DAYS = 7
CHECK_S = 600.0
# A day is left to the conversation this long after it ends: a reply just
# before four can still be cut short or taken back by "not you".
SETTLE = timedelta(minutes=15)
FAILS = 3  # requests for one day's entry before giving up on it until the next restart
MAX_LINES = 5
MAX_CHARS = 200
EVERYTHING = "everything"  # [forget diary: everything] empties the diary

HEADER = """# RMO's diary

One entry per day for the last seven days, written each morning from the day
before. Change or delete lines as you like; RMO reads this file again for every
message. Keep each day's heading as it is ("## 2026-12-10").

"""

WRITER = """You keep the diary of Armo, a small talking robot that lives with a family. Below is everything said between the family and Armo on {day}, in order, each with its time. A note such as [In Sam's voice.] tells who spoke; without one, you don't know who it was. Bracketed tags in Armo's lines are things Armo did, such as [riddle: 12] or [trivia: dinosaurs], not words it said.

Write Armo's diary entry for that day: one to {lines} short lines, each starting with "- " and under 150 characters, in plain words, with "Armo" for the robot and people's names when you know them. Keep what a friend would want to remember next week: who talked with Armo, what they did together (games and their topics, songs, things looked up), plans and promises for a later day, with real dates, and news about the family.

Say who actually did what in each activity. Suggesting it, asking about it or agreeing to it alone doesn't mean someone took part.

Leave out:
- health, money, passwords or codes, addresses, phone numbers, trouble at school or work, and arguments;
- surprises, gifts and secrets: anything someone might want kept from someone else in the house;
- anything said about a person that they might not like kept;
- anything someone asked Armo to forget or not to keep, and everything before "forget everything";
- small talk with nothing to remember, like the time or the weather.

If nothing is worth keeping, write one line that says what kind of day it was, such as "- A quiet day: Armo was asked for the weather twice." Write only the lines, nothing else.

{talk}"""


def day_of(when: datetime) -> date:
    """The day `when` counts toward: before DAY_STARTS it is still the day before."""
    return (when - timedelta(hours=DAY_STARTS)).date()


def _rows(path: Path) -> list[str]:
    """The lines of a JSONL file: split at line breaks only, not at the other
    characters `splitlines` takes for one, which a reply can hold."""
    return [row for row in path.read_text(errors="replace").split("\n") if row.strip()]


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(text)
    os.replace(tmp, path)  # never half-written


class Days:
    """Each day's exchanges, one file per day. Used from the conversation's
    thread, except `read` and `finished`, which the diarist uses for days
    that are over and nobody writes to again."""

    def __init__(self, folder: Path = MEMORY / "days", now: Callable[[], datetime] = datetime.now):
        self.folder, self.now = Path(folder), now
        self._last: Path | None = None  # the file whose last line is the last exchange written

    def _file(self, day: date) -> Path:
        return self.folder / f"{day.isoformat()}.jsonl"

    @staticmethod
    def read(path: Path, *, last: int | None = None) -> list[dict]:
        """On restart decode only the last requested valid exchanges."""
        if last is not None and last <= 0:
            return []
        try:
            rows = _rows(path)
        except FileNotFoundError:
            return []
        out = []
        for row in rows if last is None else reversed(rows):
            try:
                item = json.loads(row)
            except ValueError:
                continue
            if isinstance(item, dict) and isinstance(item.get("user"), str) and isinstance(item.get("reply"), str):
                out.append(item)
                if len(out) == last:
                    break
        if last is not None:
            out.reverse()
        return out

    def add(self, user: str, reply: str, *, audience: str | None = None) -> None:
        now = self.now()
        path = self._file(day_of(now))
        path.parent.mkdir(parents=True, exist_ok=True)
        row = {"at": now.isoformat(timespec="seconds"), "user": user, "reply": reply}
        if audience:
            row["audience"] = audience
        with path.open("a") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        self._last = path

    def amend_last(self, user: str, reply: str) -> None:
        """The last exchange written, as the history has it now (cut short)."""
        self._change_last(lambda item: item | {"user": user, "reply": reply})

    def drop_last(self) -> None:
        """The last exchange written wasn't meant for RMO after all."""
        self._change_last(lambda item: None)
        self._last = None

    def _change_last(self, change: Callable[[dict], dict | None]) -> None:
        if self._last is None:
            return
        try:
            rows = _rows(self._last)
        except FileNotFoundError:
            return
        if not rows:
            return
        item = change(json.loads(rows[-1]))
        rows[-1:] = [] if item is None else [json.dumps(item, ensure_ascii=False)]
        _write(self._last, "".join(row + "\n" for row in rows))

    def recent(self, n: int) -> list[dict]:
        """Today's last `n` exchanges, oldest first."""
        return self.read(self._file(day_of(self.now())), last=n)

    def finished(self) -> list[tuple[date, Path]]:
        """The files of days that are over (for SETTLE), oldest first."""
        today = day_of(self.now() - SETTLE)
        out = []
        for path in self.folder.glob("*.jsonl"):
            try:
                day = date.fromisoformat(path.stem)
            except ValueError:
                continue
            if day < today:
                out.append((day, path))
        return sorted(out)


class Diary:
    """diary.md, under a lock: the diarist writes entries on its own thread
    while a reply can forget a line."""

    def __init__(self, path: Path = MEMORY / "diary.md", now: Callable[[], datetime] = datetime.now):
        self.path, self.now = Path(path), now
        self.lock = threading.Lock()

    def load(self) -> dict[date, list[str]]:
        """The entries in the file, by day."""
        try:
            rows = self.path.read_text(errors="replace").splitlines()
        except FileNotFoundError:
            return {}
        entries: dict[date, list[str]] = {}
        day = None
        for row in rows:
            row = row.strip()
            if row.startswith("## "):
                try:
                    day = date.fromisoformat(row[3:13])
                    entries.setdefault(day, [])
                except ValueError:
                    day = None
            elif row.startswith("-") and day is not None and (line := " ".join(row[1:].split())):
                entries[day].append(line)
        return entries

    def _save(self, entries: dict[date, list[str]]) -> None:
        _write(self.path, HEADER + "\n".join(
            f"## {day.isoformat()} ({day.strftime('%A')})\n" + "".join(f"- {line}\n" for line in lines)
            for day, lines in sorted(entries.items()) if lines))

    def put_back(self, gone: dict[date, list[str]]) -> None:
        """Lines `forget` removed, back in their days (as each day's last lines)."""
        with self.lock:
            entries = self.load()
            for day, lines in gone.items():
                entries[day] = entries.get(day, []) + [line for line in lines if line not in entries.get(day, [])]
            self._save(entries)

    @property
    def audience_path(self) -> Path:
        return self.path.with_suffix(".audience.json")

    def _audiences(self) -> dict:
        try:
            records = json.loads(self.audience_path.read_text())
        except (ValueError, OSError, RecursionError):
            return {}
        return records if isinstance(records, dict) else {}

    @staticmethod
    def _approval(day: date, lines: list[str], audience: str) -> dict:
        # Bind the exact entry to its day and owner. Editing the Markdown
        # cannot silently grant the same audience to replacement text.
        content = json.dumps([day.isoformat(), audience, lines]).encode()
        return {"audience": audience, "sha256": hashlib.sha256(content).hexdigest()}

    def _revoke(self, days) -> None:
        records = self._audiences()
        if any(d.isoformat() in records for d in days):
            for day in days:
                records.pop(day.isoformat(), None)
            _write(self.audience_path, json.dumps(records))

    def put(self, day: date, lines: list[str], *, audience: str | None = None) -> None:
        with self.lock:
            self._revoke([day])
            self._save(self.load() | {day: lines})
            if audience:
                records = self._audiences()
                records[day.isoformat()] = self._approval(day, lines, audience)
                _write(self.audience_path, json.dumps(records))

    def for_audience(self, person: str) -> str:
        """Only intact, recent single-audience entries. Never parse names out of prose."""
        if not person:
            return ""
        today = day_of(self.now())
        with self.lock:
            records = self._audiences()
            if not records:
                return ""
            try:
                entries = self.load()
            except OSError:
                return ""
            rows = []
            for day, lines in sorted(entries.items()):
                if (today - timedelta(days=KEEP_DAYS) <= day < today and lines
                        and records.get(day.isoformat()) == self._approval(day, lines, person)):
                    rows.append(f"{day.isoformat()}\n" + "\n".join(f"- {line}" for line in lines))
        return ("Your diary. Use only in response to the current request. "
                "Do not volunteer personal details or assume a plan happened.\n" + "\n".join(rows)
                if rows else "")

    def prune(self) -> None:
        """Drop the days older than KEEP_DAYS."""
        oldest = day_of(self.now()) - timedelta(days=KEEP_DAYS)
        with self.lock:
            entries = self.load()
            records = self._audiences()
            live = {day.isoformat() for day in entries if day >= oldest}
            if records.keys() - live:
                _write(self.audience_path, json.dumps({k: v for k, v in records.items() if k in live}))
            if any(day < oldest for day in entries):
                self._save({day: lines for day, lines in entries.items() if day >= oldest})

    def forget(self, text: str) -> dict[date, list[str]]:
        """Remove the line with the words of `text`, or every line for
        "everything". Returns what went, by day."""
        key = _key(text)
        with self.lock:
            entries = self.load()
            gone = {day: [line for line in lines if key == EVERYTHING or _key(line) == key]
                    for day, lines in entries.items()}
            gone = {day: lines for day, lines in gone.items() if lines}
            if gone:
                self._revoke(gone)
                self._save({day: [line for line in lines if line not in gone.get(day, [])]
                            for day, lines in entries.items()})
            return gone

    def listing(self) -> str:
        """The diary, for the message that carries the time."""
        today = day_of(self.now())
        oldest = today - timedelta(days=KEEP_DAYS)
        entries = {day: lines for day, lines in self.load().items() if lines and oldest <= day < today}
        if not entries:
            return "Your diary: nothing yet."
        out = ["Your diary, a few lines for each day before today:"]
        for day, lines in sorted(entries.items()):
            ago = (today - day).days
            out.append(f"{day.strftime('%A, %B %-d')} ({'yesterday' if ago == 1 else f'{ago} days ago'})")
            out += [f"- {line}" for line in lines]
        return "\n".join(out)


def read_entry(reply: str) -> list[str]:
    """The "- " lines of the writer's reply, short enough to keep."""
    lines = [" ".join(row.strip()[1:].split()) for row in reply.splitlines() if row.strip().startswith("-")]
    return [line for line in lines if line and len(line) <= MAX_CHARS][:MAX_LINES]


def write_entry(day: date, talk: list[dict], client, model: str, effort: str = "medium",
                *, stopping: Callable[[], bool] | None = None) -> list[str]:
    """One day's entry, from Claude. Raises on a failed request, or a reply
    with no line to keep."""
    said = "\n".join(f"[{clock(item.get('at'))}] Person: {item['user']}\nArmo: {item['reply']}" for item in talk)
    prompt = WRITER.format(day=day.strftime("%A, %B %-d, %Y"), lines=MAX_LINES, talk=said)
    if stopping and stopping():
        raise InterruptedError("diary stopped")
    final = client.beta.messages.create(
        model=model,
        max_tokens=1024,
        messages=[{"role": "user", "content": prompt}],
        output_config={"effort": effort},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    lines = read_entry("".join(block.text for block in final.content if block.type == "text"))
    log.info("diary for %s: %d lines from %d exchanges (%d in, %d out, stop=%s)", day, len(lines), len(talk),
             final.usage.input_tokens, final.usage.output_tokens, final.stop_reason)
    if not lines:
        raise ValueError(f"no line to keep (stop={final.stop_reason})")
    return lines


def clock(at) -> str:
    """"8:12 AM", from the time an exchange was written down."""
    try:
        return datetime.fromisoformat(at).strftime("%-I:%M %p")
    except (TypeError, ValueError):
        return "an unknown time"


class Diarist:
    """Writes the diary from the days that are over, on a thread of its own."""

    def __init__(self, days: Days, diary: Diary, writer: Callable[[date, list[dict]], list[str]] = write_entry):
        self.days, self.diary, self.writer = days, diary, writer
        self.fails: dict[date, int] = {}

    def catch_up(self, stop: threading.Event | None = None) -> None:
        """Every finished day into the diary, then drop what is too old."""
        oldest = day_of(self.diary.now()) - timedelta(days=KEEP_DAYS)
        for day, path in self.days.finished():
            if stop and stop.is_set():
                return
            if day < oldest or day in self.diary.load():
                path.unlink(missing_ok=True)
                self.fails.pop(day, None)
                continue
            if self.fails.get(day, 0) >= FAILS:
                continue
            if talk := Days.read(path):
                if stop and stop.is_set():
                    return
                try:
                    lines = self.writer(day, talk)
                except Exception as e:  # tried again at the next check
                    if stop and stop.is_set():
                        return
                    self.fails[day] = self.fails.get(day, 0) + 1
                    log.error("diary for %s not written (try %d of %d): %s", day, self.fails[day], FAILS, e)
                    continue
                if stop and stop.is_set():
                    return
                # A skipped malformed row, legacy turn or second speaker
                # makes the whole summary ineligible for scoped retrieval.
                owner = talk[0].get("audience")
                if (not isinstance(owner, str) or not owner.strip()
                        or any(row.get("audience") != owner for row in talk)
                        or len(talk) != len(_rows(path))):
                    owner = None
                self.diary.put(day, lines, audience=owner)
                log.info("diary for %s written", day)
            path.unlink(missing_ok=True)
            self.fails.pop(day, None)
        self.diary.prune()

    def start(self, stop: threading.Event) -> None:
        def run() -> None:
            while not stop.is_set():
                try:
                    self.catch_up(stop)
                except Exception as e:  # the diary waits; the conversation goes on
                    log.error("diary check failed: %s", e)
                stop.wait(CHECK_S)

        threading.Thread(target=run, name="diarist", daemon=True).start()
