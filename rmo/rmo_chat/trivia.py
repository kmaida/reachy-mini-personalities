"""RMO's trivia: questions on any topic the family names, written ahead by a
stronger model, and never asked twice.

The family plays trivia about pop culture: a film series, a video game, a TV
show, named on the spot, and now and then about something else (on 2026-12-10
insects: the writer, told only about pop culture, asked about a film and a
game with insects in them, and then about things only a specialist knows; see
WRITER). Left to the model that does RMO's talking, on
2026-12-08 that went wrong in four ways (see the log of 20:43 to 21:25): the
same question came back within ten minutes ("you already asked this
question"), "harder" didn't stick, questions came in two parts or with the
choices read out, and some facts were wrong. That model is picked for speed,
answers in a second, and keeps no list of what it asked. So:

  written ahead  a set of questions for a topic is written in one request to a
                 stronger model with more thinking and web search (`write`),
                 on a thread of its own, while RMO goes on talking. Each has
                 its answer, other forms of the answer that count, and one
                 sentence to add after it. That takes a while, and RMO says so
                 aloud (app.py), then asks the first one by itself when the
                 set is ready.
  asked          memory/trivia.json (gitignored) keeps, per topic, what the
                 players asked for, the questions that are ready and every
                 question asked. The writer is shown all of them, and code
                 drops any new question with the words or the answer of an
                 old one, so none repeats, across restarts too.
  one at a time  the open question goes to Claude with each message, with its
                 answer, so an answer is judged against what is written down.
                 Claude moves the game with [trivia: ...] tags (brain.py).
  answering      as for a riddle: while a question is open an answer needs no
                 name for GUESS_S after RMO speaks (gate.py).

In the environment or personalities/.env:
    RMO_TRIVIA_MODEL, RMO_TRIVIA_EFFORT   the model that writes the questions,
                                          and how hard it thinks
"""

from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple

from .gate import GUESS_S

log = logging.getLogger("rmo.trivia")

PATH = Path(__file__).resolve().parent.parent / "memory" / "trivia.json"
MODEL = os.environ.get("RMO_TRIVIA_MODEL", "claude-opus-5-5")
EFFORT = os.environ.get("RMO_TRIVIA_EFFORT", "high")
# The search tool with filtering: slower than the one RMO talks with, and
# nobody is waiting on each search here.
SEARCH_TOOL = "web_search_20260209"
MAX_SEARCHES = 30  # per request: every answer is checked
MAX_RESUMES = 3  # pause_turn continuations per set
FALLBACK_BETA = "server-side-fallback-2026-07-01"
FIRST_SET = 4  # questions in a set written with none ready: people are waiting for it (about 35 s on 2026-12-08)
SET = 8  # and in a set written while the game goes on (about a minute)
STILL_S = 45.0  # people who have waited this long are told once that RMO is still at it
LOW = 4  # with fewer than this ready, the next set is written: a set takes a minute or two, a question less
NEXT, ANSWERED, STOP = "next", "answered", "stop"  # what [trivia: ...] can say besides a topic

WRITER = """You write trivia questions for a family's talking robot. The robot reads one question aloud, once; people answer out loud; then a fast model judges what they said against the answer you wrote. So every question must be easy to follow by ear and have one short answer that is certainly right.

The topic: {topic}
What the players asked for: {wishes}

When the topic is a film, a TV show or a video game (one, or a series), it is one the family knows very well. Unless they asked for something else, write for fans: past the main characters' names and the outline of the plot, into things a fan would be pleased to get right. Mix what the questions are about: the people who made it, how it was made, places, objects, numbers, dates, small things seen or said in it, what happened around its release.

When the topic is anything else (animals, space, a sport, a country), ask about the thing itself in the real world, never about films, shows or games it appears in, unless they asked for those. And unless they asked for harder or easier, write for a family playing together, a child among them: questions most people could answer from what they have seen, read or heard, where what is asked for is something they know by name, never a specialist's term. Mix what the questions are about here too.

Rules for each question:
- One question with one answer. Never two questions in one, never a list of choices, never a hint inside the question.
- One sentence a listener can hold in their head, in plain words. Say which film, game or season you mean when the topic has several.
- The answer is short: a name, a number, a thing, a place. It must not appear in the question.
- Nothing a fan could reasonably dispute: no fan theories, no "best" or "most famous", nothing that differs between versions unless the question names the version.
- Every fact must be right, and the players will know if one isn't. Check each answer with a web search before you keep its question, however sure you are; a few searches can cover several questions. Drop a question you can't confirm and write another in its place, so that you end with the number asked for.
- Never ask anything from the list of questions already asked, in other words either, and never a question whose answer is one of the answers there.
- No two of your own questions with the same answer.

Already asked on this topic:
{asked}

Write {n} questions. Reply with a JSON array and nothing else after it, each item like this:
{{"ask": "the question as the robot says it", "answer": "the short answer", "also": ["other ways to say the answer that count: a surname alone, a nickname, a number in words, a spelling speech-to-text might use"], "hint": "one short spoken sentence that helps a little without giving the answer away, and is as certainly true as the answer", "fact": "one short spoken sentence that adds something interesting once the answer is out"}}"""


class Question(NamedTuple):
    ask: str
    answer: str
    also: tuple[str, ...] = ()
    fact: str = ""
    hint: str = ""

    def in_words(self) -> str:
        also = f" Also right: {'; '.join(self.also)}." if self.also else ""
        fact = f" To add once the answer is out: {self.fact}" if self.fact else ""
        hint = f" Hint, only when asked: \"{self.hint}\"" if self.hint else ""
        return f"\"{self.ask}\" Answer: {self.answer}.{also}{fact}{hint}"

    def to_json(self) -> dict:
        return {"ask": self.ask, "answer": self.answer, "also": list(self.also), "fact": self.fact, "hint": self.hint}


@dataclass
class Topic:
    name: str
    wishes: str = ""
    ready: list[Question] = field(default_factory=list)
    asked: list[Question] = field(default_factory=list)
    rev: int = 0  # goes up when the wishes change: a set being written for the old ones is dropped


def _key(text: str) -> str:
    """Words only, without capitals or a leading "the": for comparing topics, questions and answers."""
    words = re.sub(r"[^\w\s]", "", text.casefold()).split()
    return " ".join(words[1:] if words[:1] in (["the"], ["a"], ["an"]) else words)


def _text(value) -> str:
    return " ".join(value.split()) if isinstance(value, str) else ""


def _questions(rows) -> list[Question]:
    """The questions in a list read from JSON. Items that aren't a question with an answer are left out."""
    out = []
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict):
            continue
        q = Question(_text(row.get("ask")), _text(row.get("answer")).rstrip("."),
                     tuple(t for t in map(_text, row.get("also") if isinstance(row.get("also"), list) else ()) if t),
                     _text(row.get("fact")), _text(row.get("hint")))
        if q.ask and q.answer:
            out.append(q)
    return out


def read_questions(reply: str) -> list[Question]:
    """The questions in the writer's reply: its last JSON array."""
    start, end = reply.find("["), reply.rfind("]")
    try:
        rows = json.loads(reply[start:end + 1]) if 0 <= start < end else []
    except ValueError:
        # Text with brackets came before the array: take the last array that reads.
        rows = []
        for m in re.finditer(r"\[\s*\{", reply):
            try:
                rows = json.loads(reply[m.start():end + 1])
            except ValueError:
                continue
    return _questions(rows)


def fresh(new: list[Question], old: list[Question]) -> list[Question]:
    """The new questions worth keeping: each a question, with an answer it
    doesn't give away, and neither the words nor the answer of an old one or
    of another new one. An answer is the same as another when any way of
    saying one is a way of saying the other."""
    def forms(q: Question) -> set[str]:  # "H. R. Giger" and "HR Giger" are one answer
        return {_key(a).replace(" ", "") for a in (q.answer, *q.also)} - {""}

    asks, answers = {_key(q.ask) for q in old}, set().union(*map(forms, old))
    out = []
    for q in new:
        ask, answer = _key(q.ask), _key(q.answer)
        if (not q.ask.endswith("?") or not answer or f" {answer} " in f" {ask} "
                or ask in asks or forms(q) & answers):
            continue
        asks.add(ask)
        answers |= forms(q)
        out.append(q)
    return out


def write(topic: str, wishes: str, asked: list[Question], n: int, client=None,
          model: str = MODEL, effort: str = EFFORT,
          *, cancelled: Callable[[], bool] | None = None) -> list[Question]:
    """One set of questions from the stronger model, which searches the web to
    check them. Takes about a minute. Raises anthropic.APIError when the
    request fails."""
    import anthropic

    client = client or anthropic.Anthropic()
    prompt = WRITER.format(topic=topic, wishes=wishes or "nothing in particular", n=n,
                           asked="\n".join(f"- {q.ask} ({q.answer})" for q in asked) or "(none yet)")
    messages: list[dict] = [{"role": "user", "content": prompt}]
    t0 = time.monotonic()
    for _ in range(1 + MAX_RESUMES):
        if cancelled and cancelled():
            return []
        with client.beta.messages.stream(
            model=model,
            max_tokens=16000,
            tools=[{"type": SEARCH_TOOL, "name": "web_search", "max_uses": MAX_SEARCHES}],
            messages=messages,
            output_config={"effort": effort},
            betas=[FALLBACK_BETA],
            fallbacks="default",
        ) as stream:
            final = stream.get_final_message()
        if final.stop_reason != "pause_turn":
            break
        messages = messages + [{"role": "assistant", "content": final.content}]
    text = "".join(block.text for block in final.content if block.type == "text")
    searches = sum(1 for block in final.content if block.type == "server_tool_use")
    questions = read_questions(text)
    log.info("trivia writer %s (%s effort): %d questions on \"%s\" in %.0fs, %d searches, %d in, %d out, stop=%s",
             final.model, effort, len(questions), topic, time.monotonic() - t0, searches,
             final.usage.input_tokens, final.usage.output_tokens, final.stop_reason)
    return questions


def in_background(job: Callable[[], None]) -> None:
    threading.Thread(target=job, name="trivia-writer", daemon=True).start()


class Trivia:
    """The game as it stands, and each topic's questions. The writer runs on a
    thread of its own, so everything here is done under one lock."""

    def __init__(self, path: Path = PATH, writer: Callable[..., list[Question]] = write,
                 spawn: Callable[[Callable[[], None]], None] = in_background,
                 clock: Callable[[], float] = time.monotonic):
        self.path = Path(path)
        self.writer, self.spawn, self.clock = writer, spawn, clock
        self.lock = threading.RLock()
        self.topics: dict[str, Topic] = self._load()
        self.game: str | None = None  # the topic being played, by its key
        self.open: Question | None = None  # asked, and not answered or given up on yet
        self.listening = False  # answers without RMO's name are being let through for it
        self.waiting = False  # the players are waiting for a set to be written
        self.failed = False  # and the writer came back with nothing
        # Who is playing, by the names RMO knows their voices under, if someone said: an answer's voice is told
        # apart among them (voices.py). Empty: among everyone whose voice RMO knows. Not kept across a restart.
        self.players: list[str] = []
        self._waiting_since = 0.0
        self._nudged = False  # they have been told that RMO is still thinking
        self._writing: set[tuple[str, int]] = set()  # the sets being written: topic, and which wishes

    # The file.

    def _load(self) -> dict[str, Topic]:
        try:
            rows = json.loads(self.path.read_text()).get("topics", {})
        except (OSError, ValueError, AttributeError):
            return {}
        out = {}
        for key, row in rows.items() if isinstance(rows, dict) else ():
            if isinstance(row, dict) and _text(row.get("name")):
                out[key] = Topic(_text(row["name"]), _text(row.get("wishes")), _questions(row.get("ready")),
                                 _questions(row.get("asked")))
        return out

    def _save(self) -> None:
        """Keep the file as the game stands. If it can't be written the game goes on from memory."""
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"topics": {key: {
                "name": t.name, "wishes": t.wishes, "ready": [q.to_json() for q in t.ready],
                "asked": [q.to_json() for q in t.asked]} for key, t in self.topics.items()}}, indent=1))
            os.replace(tmp, self.path)  # the file is never half-written
        except OSError as e:
            log.error("couldn't write the trivia file: %s", e)

    # What a reply's tag asks for.

    def play(self, name: str, wishes: str = "") -> None:
        """This topic is the game now. New `wishes` (what the players want:
        harder, another kind) replace the old ones, and the questions written
        for the old ones are dropped."""
        name, wishes = _text(name), _text(wishes)
        with self.lock:
            key = _key(name)
            topic = self.topics.setdefault(key, Topic(name))
            if wishes and _key(wishes) != _key(topic.wishes):
                if topic.ready or (key, topic.rev) in self._writing:
                    log.info("trivia on \"%s\": the players want something else, %d ready questions dropped",
                             topic.name, len(topic.ready))
                topic.wishes, topic.ready, topic.rev = wishes, [], topic.rev + 1
            if key != self.game:
                self.open, self.listening = None, False
            self.game, self.failed = key, False
            self._save()

    def next(self) -> Question | None:
        """Ask the next question of the game: it is the open one, and it is
        asked for good. None when there is none ready (or no game): then one
        is being written, and the players are waiting."""
        with self.lock:
            topic = self.topics.get(self.game or "")
            if topic is None:
                return None
            self.open, self.listening = None, False
            if topic.ready:
                self.open, self.listening, self.waiting = topic.ready.pop(0), True, False
                topic.asked.append(self.open)
                self._save()
            else:
                if not self.waiting:
                    self._waiting_since, self._nudged = self.clock(), False
                self.waiting, self.failed = True, False
            if len(topic.ready) < LOW:
                self._write(self.game)
            return self.open

    def unask(self, wait: bool = False) -> None:
        """The open question was talked over before its end: it isn't asked
        yet, and is first in line again. With `wait` the players are waiting
        for it, and RMO asks it by itself in the next quiet moment."""
        with self.lock:
            topic = self.topics.get(self.game or "")
            if topic is None or self.open is None:
                return
            if topic.asked and topic.asked[-1] == self.open:
                topic.asked.pop()
            topic.ready.insert(0, self.open)
            self.open, self.listening = None, False
            if wait:
                self.waiting, self._waiting_since, self._nudged = True, self.clock(), True
            self._save()

    def answered(self) -> None:
        """The open question was answered or given up on."""
        with self.lock:
            self.open, self.listening = None, False

    def stop(self) -> None:
        with self.lock:
            self.game, self.open, self.listening, self.waiting, self.failed = None, None, False, False, False

    def news(self) -> str | None:
        """For players who are waiting: "ready" once a question is, "failed"
        if the writer came back with nothing, and "still" once, when they
        have waited STILL_S."""
        with self.lock:
            topic = self.topics.get(self.game or "")
            if not self.waiting or topic is None:
                return None
            if topic.ready or self.failed:
                return "ready" if topic.ready else "failed"
            return "still" if not self._nudged and self.clock() - self._waiting_since >= STILL_S else None

    def nudged(self) -> None:
        """RMO said that it is still thinking: once is enough."""
        with self.lock:
            self._nudged = True

    def gave_up(self) -> None:
        """RMO said that the questions couldn't be written: nobody is waiting any more."""
        with self.lock:
            self.waiting = self.failed = False

    def state(self) -> tuple:
        """Everything a reply can change, to put back with `restore`."""
        with self.lock:
            return (self.game, self.open, self.listening, self.waiting,
                    {key: (t.wishes, t.rev, list(t.ready), len(t.asked)) for key, t in self.topics.items()})

    def restore(self, state: tuple) -> None:
        """As it was: a question asked since then is ready again, first in
        line, and wishes changed since then are the old ones again, with the
        questions that were ready for them. (A set being written for the new
        wishes is dropped when it comes: see `rev`.)"""
        with self.lock:
            self.game, self.open, self.listening, self.waiting, topics = state
            for key, (wishes, rev, ready, asked) in topics.items():
                topic = self.topics[key]
                if topic.rev != rev:
                    topic.wishes, topic.rev, topic.ready = wishes, rev, ready
                topic.ready, topic.asked = topic.asked[asked:] + topic.ready, topic.asked[:asked]
            self._save()

    # Writing a set.

    def _write(self, key: str) -> None:
        topic = self.topics[key]
        if (key, topic.rev) in self._writing:
            return
        self._writing.add((key, topic.rev))
        name, wishes, rev = topic.name, topic.wishes, topic.rev
        old = topic.asked + topic.ready
        n = SET if topic.ready else FIRST_SET
        log.info("trivia on \"%s\": writing %d questions (%d ready, %d asked)", name, n, len(topic.ready),
                 len(topic.asked))

        def job() -> None:
            new: list[Question] = []
            try:
                new = self.writer(name, wishes, old, n)
            except Exception as e:  # the game goes on without this set, and RMO says so if people are waiting
                log.error("trivia on \"%s\": the questions couldn't be written: %s", name, e)
            with self.lock:
                self._writing.discard((key, rev))
                topic = self.topics.get(key)
                if topic is None:
                    return
                if topic.rev != rev:  # the players asked for something else meanwhile, and that is being written
                    log.info("trivia on \"%s\": a set written for the old wishes was dropped", name)
                    return
                kept = fresh(new, topic.asked + topic.ready)
                log.info("trivia on \"%s\": %d of %d new questions kept", name, len(kept), len(new))
                topic.ready += kept
                if not topic.ready and key == self.game:  # another topic's set says nothing about this game
                    self.failed = True
                self._save()
                # A first set is small, so that people don't wait long: the next one follows at once.
                if kept and self.game == key and len(topic.ready) < LOW + (1 if self.waiting else 0):
                    self._write(key)

        self.spawn(job)

    # What Claude is told.

    def listing(self, guess_s: float) -> str:
        with self.lock:
            rows = []
            if self.topics:
                rows.append("Trivia topics you have played, by the names to use for them: "
                            + "; ".join(t.name for t in self.topics.values()) + ".")
            topic = self.topics.get(self.game or "")
            if topic is None:
                return "\n".join(rows + ["No trivia game is on."])
            rows.append(f"Trivia game on: {topic.name}. What the players asked for: {topic.wishes or 'nothing yet'}."
                        f" Questions asked on it so far: {len(topic.asked)}. "
                        + (f"The players, as you were told: {', '.join(self.players)}." if self.players
                           else "Nobody said who is playing, so it is everyone whose voice you know."))
            if self.open is not None:
                how = (f"People may be answering: what is said in the {guess_s / 60:g} minutes after you speak reaches"
                       " you without your name." if self.listening
                       else "You have stopped listening for answers, so an answer needs your name now.")
                rows.append(f"Open trivia question, which your voice asked and nobody has answered yet:"
                            f" {self.open.in_words()} {how}")
            elif self.waiting:
                rows.append("No question is open: new ones are being thought up, and your voice has said so. It will"
                            " ask the next one by itself when they are ready.")
            else:
                rows.append("No question is open.")
            return "\n".join(rows)


class SessionTrivia(Trivia):
    """One volatile game. No shared files, roster, proactive refill or announcement.

    Only the conversation thread starts a batch. A cancelled in-flight request
    may still finish, so keep its slot occupied and reject its result by object
    identity, including when the new player picked exactly the same topic.
    """

    def __init__(self, writer=None, spawn=in_background, stopping=lambda: False, clock=time.monotonic):
        super().__init__(writer=writer, spawn=spawn, clock=clock)
        self.stopping = stopping
        self._busy = False

    def _load(self):
        return {}

    def _save(self):
        pass

    def stop(self):
        with self.lock:
            super().stop()
            self.topics.clear()
            self.players.clear()

    def restore(self, state):
        # Undo must never resurrect a cancelled audience or writer.
        self.stop()

    def play(self, name, wishes=""):
        with self.lock:
            previous = self.topics.get(self.game)
            if previous and (_key(name) != self.game or wishes and wishes != previous.wishes):
                self.stop()
            super().play(name, wishes)

    def news(self):
        return None

    def next(self):
        with self.lock:
            topic = self.topics.get(self.game)
            if not topic or self.stopping():
                return None
            if topic.ready:
                self.open, self.listening = topic.ready.pop(0), True
                topic.asked.append(self.open)
                del topic.asked[:-64]
                return self.open
            if self._busy or self.waiting:
                self.failed = not self.waiting  # a cancelled request still occupies the only slot
                return None
            self.answered()
            self.failed = False
            self._busy = self.waiting = True
            expires = self.clock() + GUESS_S

            def cancelled():
                with self.lock:
                    return self.stopping() or self.clock() >= expires or self.topics.get(self.game) is not topic

            def job():
                try:
                    if cancelled():
                        return
                    args = (topic.name, topic.wishes, list(topic.asked), FIRST_SET)
                    new = self.writer(*args) if self.writer else write(*args, cancelled=cancelled)
                    with self.lock:
                        if not cancelled():
                            topic.ready.extend(fresh(new, topic.asked)[:FIRST_SET])
                except Exception:
                    log.warning("session trivia writer failed")
                finally:
                    with self.lock:
                        self._busy = False
                        if self.topics.get(self.game) is topic:
                            self.waiting = False
                            self.failed = not topic.ready

            try:
                self.spawn(job)
            except Exception:
                self._busy = self.waiting = False
                self.failed = True
                log.warning("session trivia worker unavailable")
            return None

    def listing(self, guess_s):
        with self.lock:
            topic = self.topics.get(self.game)
            if topic is None:
                return "No trivia game is on."
            status = (f"Open trivia question: {self.open.in_words()}" if self.open else
                      "Preparing questions." if self.waiting else
                      "Questions ready." if topic.ready else "No questions ready.")
            return f"Trivia game on: {topic.name}. {status}"
