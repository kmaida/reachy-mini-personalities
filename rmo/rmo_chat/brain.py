"""RMO's thinking: Claude, with RMO's personality, streamed a sentence at a time.

The system prompt is the body of profile.md (after its +++ front matter), plus
a short section about this app: everything is spoken, and RMO can search the
web. The current time goes in as a system message after each user turn, so
the cached prefix (tools, system prompt and earlier turns) never changes.

Only lines that pass the gate on this Mac get here (gate.py: RMO's name, a
follow-up, or spoken over RMO). Some still aren't for RMO, so Claude also decides
whether each message is meant for it. When it clearly isn't, Claude writes only
QUIET_MARKER and RMO says nothing; the exchange stays in the history, so what
RMO overheard carries into later answers.

Web search is Claude's server-side tool: Anthropic runs the searches inside the
same streamed request, so there's no tool loop here. Whatever Claude says before
a search is spoken right away; if it says nothing (the prompt asks it not to
announce searches), RMO says one of the LOOKING lines as the search starts.
Only the spoken words go into the history, never the search results.

A reply can also ask for a move: a tag such as [laugh] at the start of a
sentence (the tags are in moves.py). Each line handed to the voice carries the
tag of its sentence, and the app plays that move as the line starts.

RMO's notes about the family (memory.py) work the same way, with no extra
request: Claude ends a reply with [remember: ...] or [forget: ...] to change
them. Those tags are never spoken. They take effect when the reply ends, and
only if it got to its end and RMO said something: a quiet turn stores nothing,
and neither does a reply that was cut off. The notes themselves go with each
message, beside the time, read fresh from the file; they are not in the system
prompt, so a forgotten note is gone from the next request on.

Credentials: `ant auth login` once (or set ANTHROPIC_API_KEY); the zero-argument
client picks either up. In the environment or personalities/.env:
    RMO_MODEL, RMO_EFFORT   override the model and effort
    RMO_SEARCH_TOOL         the web search tool version (see SEARCH_TOOL)
    RMO_CITY, RMO_REGION    where RMO lives, for local results and the weather;
                            the timezone (and from it the country) is read from
                            the Mac
"""

from __future__ import annotations

import logging
import os
import random
import re
import time
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

import anthropic

from . import memory
from .moves import TAGS, describe

log = logging.getLogger("rmo.brain")

ROOT = Path(__file__).resolve().parent.parent
PROFILE = ROOT / "profile.md"
MODEL = os.environ.get("RMO_MODEL", "claude-sonnet-5-5")  # picked for speed (2026-12-06)
# Chat doesn't need deep thinking, and every bit of it is a wait before RMO speaks.
EFFORT = os.environ.get("RMO_EFFORT", "low")
MAX_TOKENS = 2048
HISTORY_TURNS = 12  # exchanges kept; older ones are dropped
FALLBACK_BETA = "server-side-fallback-2026-07-01"
# The basic search tool, not web_search_20260209: on 2026-12-06, at low effort,
# the newer one's dynamic filtering (Claude writing code over the results) put
# the answer at 7.3 to 9.5 s instead of 3.3 to 4.0 s, and its answers were worse
# (a regional Indian roundup for "the big news", a stale weather page).
SEARCH_TOOL = os.environ.get("RMO_SEARCH_TOOL", "web_search_20250305")
MAX_SEARCHES = 3  # per reply
MAX_RESUMES = 2  # pause_turn continuations per reply
# Said when a search starts, if nothing has been said yet (picked at random).
LOOKING = [
    "Armo is looking that up, one moment!",
    "Ooh, let Armo check the internet!",
    "Beep boop, Armo is searching the web!",
]
CITY = os.environ.get("RMO_CITY", "").strip()
REGION = os.environ.get("RMO_REGION", "").strip()

APP_SECTION = """

## THIS CONVERSATION
- Everything you write is spoken aloud by your voice, a sentence at a time. Write only the words to say: no asterisks, stage directions, emoji, lists, headings or markdown.
- Write numbers, times and symbols as words: "seventy-two degrees", "three forty-five", "percent".
- Usually answer in one to three short sentences. Don't make a sentence of one or two words ("Oh!", "Kim!", "Ding!"): fold it into the next one. Vary how you begin; don't open the same way twice in a row.
- You can search the web, but only to answer someone who is talking to you (see WHEN TO STAY QUIET). Use it for anything current or that changes: the weather, news, sports, opening hours, prices, or a fact you're not sure of. When you search, your voice tells everyone you're looking, so don't say it yourself: just answer, in your own words, with the facts exactly right.
- Never read out links, web addresses, or the names of websites, papers or weather services: say "the forecast" or "the news", not "AccuWeather" or "the BBC". Don't talk about search results or pages either; just give the answer. Name a source only if someone asks where it came from.
- {weather}
- You can take a nap. When someone tells you by name to go to sleep or take a nap, or says good night to you, you say good night and sleep: you hear and do nothing until someone says "Armo, wake up". That happens by itself, so those messages never reach you; if someone asks how to make you sleep or wake up, tell them.
- {cannot} You do know the current time and date: they arrive with each message.
- People can interrupt you. When someone talks over you, you stop, and their message says so. Answer what they said; don't pick up where you left off unless they ask.
- Speech-to-text can mishear. If a message with your name in it looks garbled or cut off, ask them to say it again. A garbled message without your name is not for you: [quiet].
{moving}{remembering}
## WHEN TO STAY QUIET
- Your microphone is always on, but only some of what it hears reaches you: what someone says with your name in it, what's said in the ten seconds after you speak, and what's said over you while you talk. So some of what reaches you still isn't meant for you: people carrying on with each other after you answered, or mentioning you to someone else. Speech-to-text usually writes your name as "Armo", sometimes "Arno", "Arlo", "Arvo", "Armand", "Arnold", "Remo" or "Elmo". You also answer to "Reachy" and "Reachy Mini".
- If a message isn't meant for you, write exactly [quiet] and nothing else, and you'll stay silent. Not for you: people talking to each other (speaking to someone else by name, or back-and-forth about their own plans, chores or day that doesn't involve you), someone on the phone, a TV or video, or bits of background chatter.
- Decide this before anything else, searching included.
- When someone uses your name to talk to you, it's for you: answer. (Someone mentioning you to another person, like "ask Armo later", is not talking to you.)
- A message without your name reached you only because you spoke a moment ago, or were still talking; each message says which. Answer it only if it clearly carries on your conversation: it follows up on what you just said, answers a question you asked, or speaks to you as "you". If it changes the subject, sounds like people talking to each other, or you can't tell, write [quiet]. Anyone who wants you can say your name, so staying quiet costs little, and butting in is annoying.
- Once people are talking to each other, their next lines are still for each other until someone says your name.
- If someone tells you a line wasn't for you, you'll see it marked that way. Don't apologize and don't come back to that subject unless someone asks you by name.
- You still heard what you stayed quiet for. If someone then asks you about it, you can use it. What never reached you (people talking without your name), you didn't hear at all: say so if asked.
"""
MOVING = """
## MOVING YOUR BODY
- Your head and antennas already move by themselves while you listen, think and talk. You can add one bigger move by writing its tag at the very start of the sentence it goes with: "[laugh] Ha ha, that is a good one!" The tag is never spoken.
- The tags: {tags}.
- Use a tag when a feeling or a gesture really fits, in about one reply out of three, and at most one in a reply. A plain answer to a plain question needs none.
- When someone asks you to move (dance, nod, shake your head, look up, wiggle), do it with the tag and say a few words to go with it. If there's no tag for what they ask, say you can't do that one yet.
- Write only tags from this list, exactly as they are. Never describe a movement in words.
"""
NO_MOVING = """- Right now you can't move on command either.
"""
CANNOT = "Right now you can't use the camera. If someone asks for that, say so simply."
CANNOT_NO_MEMORY = ("Right now you can't use the camera or remember things between conversations."
                    " If someone asks for one of those, say so simply.")
REMEMBERING = """
## WHAT YOU REMEMBER
- You keep a few notes about this family from one conversation to the next. They come with each message, under "Your notes". They are all you have from earlier conversations: you don't remember the conversations themselves. The list with the newest message is what you know now, whatever was said or saved earlier.
- To save a note, write [remember: ...] at the very end of your reply, after your last sentence: "Okay, Armo will keep that safe! [remember: Sam's birthday is May the third]" The tag is never spoken.
- Save a note when someone asks you to remember something, and when someone talking to you tells you a plain, lasting fact about the family: a name, who is who, an age, a birthday, a favorite, a pet, a hobby, something they love or can't stand. Not chit-chat, what someone is doing today, moods, the weather, things you looked up, or anything you said yourself. Most replies save nothing.
- Never save these unless someone asks you to remember exactly that: health, money, passwords or codes, addresses, phone numbers, trouble at school or work, arguments, or anything said about a person that they might not like kept.
- Save only what was said to you. Don't save anything from a message you stayed quiet for, unless someone then asks you by name to remember it.
- You can't tell voices apart, so you don't know who is speaking unless they say. Write every note as a whole fact with names: "Sam's favorite color is green", never "you like green" or "her favorite color is green". If someone says "my" or "I" and you can't tell who they are, ask their name first, and save the note once you know.
- One fact per note, in one short sentence of under a hundred characters. Write dates as real dates ("December 12, 2026"), never "next week".
- Don't save what is already in your notes. When a fact changes, forget the old note and save the new one in the same reply.
- To forget a note, write [forget: ...] at the end of your reply, with the note copied exactly as it's written: "[forget: Sam's favorite color is green]". Do it when someone asks you to forget something ("forget that", "forget what I said about the party"). When someone asks you to forget everything, write [forget: everything]. If what they want forgotten isn't in your notes there is nothing to remove: just promise not to bring it up.
- When someone asks you to remember or forget something, tell them in a few words that you did. When you save something nobody asked you to, just carry on talking.
- You have room for {max_notes} notes. When the message says they are full you can't save another one, and you never forget a note unless someone asks. If someone asks you to remember something then, say your memory is full and that they can ask you to forget something, or to tidy up your memory, first.
- When someone asks you to tidy up or clean up your memory, forget only the notes about a day that has passed and the notes that repeat another one, and say in a few words what you cleared out. Birthdays and other things that come back every year stay. If nothing needs clearing, say so and forget nothing.
- Use what you know the way a friend would: call people by name, bring up a favorite when it fits. Don't recite what you know. Out loud it's your memory, never "my notes" or "the note": say "Armo remembers" or "Armo will not keep that". If someone asks what you remember, tell them simply; if they ask about something you have no note of, say you don't remember that.
"""
WEATHER_HOME = "You live in {home}. When someone asks about the weather without saying where, they mean there."
WEATHER_ASK = "When someone asks about the weather without saying where, ask which city."

# What Claude writes, alone, when a message isn't meant for RMO.
QUIET_MARKER = "[quiet]"

# A sentence ends at . ! ? (or …) plus any closing quote or bracket, followed by
# whitespace; a line break also ends one.
_SENTENCE_END = re.compile(r"""(.+?(?:[.!?…]+["')\]]*(?=\s)|\n))\s*""", re.S)
_STAGE = re.compile(r"\*[^*]*\*")  # *wiggles antennas*
_EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿️‍\U0001F3FB-\U0001F3FF]")
# What a web answer can leak into the text. Citations themselves arrive as
# separate data (never in the text), but Claude can still write a source.
_MD_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")  # [text](url) -> text
_URL = re.compile(r"(?:https?://|www\.)\S+", re.I)
_SOURCE = re.compile(r"\s*\((?:source|sources|via|according to|from)\b[^)]*\)", re.I)
_DOMAIN = re.compile(r"\b([a-z0-9][a-z0-9-]*)(?:\.[a-z0-9-]+)*\.(?:com|org|net|gov|edu|io|co|uk|ca|de|fr|info|news|tv|ai)\b", re.I)
_TAG = re.compile(r"\[([a-z][a-z ]*)\]", re.I)  # [laugh], [look left]
_MEMO = re.compile(r"\[\s*(remember|forget)\s*:\s*([^\[\]]*)\]", re.I)  # [remember: Sam's birthday is in May]
# A line of one or two words ("Oh!", "Kim!") is voiced together with the next
# sentence: the voice's pitch check misreads half a second of audio, and remade
# such lines up to three times before RMO's first word.
MIN_WORDS = 3


def system_prompt(tags: list[str], max_notes: int = 0) -> str:
    """`tags` are the moves this robot can make now (none: it can't move on
    command). `max_notes` is how many notes RMO can keep (0: it has no memory).
    The notes themselves aren't here: they go with each message."""
    text = PROFILE.read_text()
    body = text.split("+++", 2)[2] if text.startswith("+++") else text
    home = ", ".join(p for p in (CITY, REGION) if p)
    parts = {
        "{weather}": WEATHER_HOME.format(home=home) if CITY else WEATHER_ASK,
        "{moving}": MOVING.replace("{tags}", describe(tags)) if tags else NO_MOVING,
        "{cannot}": CANNOT if max_notes else CANNOT_NO_MEMORY,
        "{remembering}": REMEMBERING.replace("{max_notes}", str(max_notes)) if max_notes else "",
    }
    section = APP_SECTION
    for mark, part in parts.items():
        section = section.replace(mark, part)
    return body.strip() + section


def speakable(text: str) -> str:
    """What the voice should read: no stage directions, markdown, emoji, links
    or sources."""
    text = _STAGE.sub(" ", text)
    text = _MD_LINK.sub(r"\1", text)
    text = _URL.sub(" ", text)
    text = _SOURCE.sub("", text)
    text = _DOMAIN.sub(r"\1", text)  # "weather.com" -> "weather"
    text = re.sub(r"\[[^\]]*\]", " ", text)  # a stray [quiet] or [1] is never read out
    text = _EMOJI.sub("", text)
    text = re.sub(r"[*_#`>|~]", "", text)
    text = re.sub(r"^\s*(?:[-•]|\d+[.)])\s+", "", text, flags=re.M)
    text = re.sub(r"\s*°\s*F\b", " degrees Fahrenheit", text)
    text = re.sub(r"\s*°\s*C\b", " degrees Celsius", text)
    text = text.replace("°", " degrees").replace("%", " percent")
    text = text.replace("&", " and ").replace("RMO", "Armo")
    return re.sub(r"\s+", " ", text).strip()


def local_place() -> dict:
    """The Mac's timezone, and the country it's in, for the search tool's
    user_location; city and region come from RMO_CITY and RMO_REGION."""
    place: dict = {"type": "approximate"}
    zone = os.path.realpath("/etc/localtime").partition("zoneinfo/")[2]
    if zone:
        place["timezone"] = zone
        try:
            for row in Path("/usr/share/zoneinfo/zone.tab").read_text().splitlines():
                cols = row.split("\t")
                if len(cols) >= 3 and cols[2] == zone:
                    place["country"] = cols[0]
                    break
        except OSError:
            pass
    if CITY:
        place["city"] = CITY
    if REGION:
        place["region"] = REGION
    return place


def web_search_tool() -> dict:
    tool = {"type": SEARCH_TOOL, "name": "web_search", "max_uses": MAX_SEARCHES}
    if len(place := local_place()) > 1:
        tool["user_location"] = place
    return tool


class Line(NamedTuple):
    """Something for RMO to say, and the move to make as it starts. `text` is
    empty when the reply asked for a move with no words after it."""

    text: str
    move: str | None = None

    def written(self) -> str:
        """As Claude wrote it, for the history: seeing its own tags there is
        what keeps Claude using them."""
        return f"[{self.move}] {self.text}".strip() if self.move else self.text


class _Lines:
    """Streamed text in, lines for the voice out: a sentence at a time, short
    ones joined onto the next, each with the move its tag asked for. Holds back
    a reply that starts like the quiet marker until it's clear whether it is
    one. [remember: ...] and [forget: ...] are taken out and listed in `memos`;
    text after a "[" waits for its "]", so a tag is never cut in two at a full
    stop inside it and read out."""

    def __init__(self, tags: frozenset[str] = frozenset(TAGS)) -> None:
        self.tags = tags
        self.buf = ""
        self.held = ""
        self.move: str | None = None  # the tag waiting for its line
        self.memos: list[tuple[str, str]] = []  # ("remember" or "forget", the note), as written
        self.decided = False
        self.quiet = False

    def feed(self, text: str) -> list[Line]:
        if self.quiet:
            return []
        self.buf += text
        if not self.decided:
            # Only a reply that starts like the marker is held back, so a normal
            # reply's first sentence isn't delayed.
            head = self.buf.lstrip().lower()
            if head.startswith(QUIET_MARKER):
                self.quiet = True
                return []
            if QUIET_MARKER.startswith(head):  # could still be the marker
                return []
            self.decided = True
        self._take_memos()
        # A "[" still waiting for its "]" keeps what follows it back.
        cut = self.buf.rfind("[")
        ready, waiting = (self.buf[:cut], self.buf[cut:]) if cut >= 0 and "]" not in self.buf[cut:] else (self.buf, "")
        out = []
        while m := _SENTENCE_END.match(ready):
            ready = ready[m.end():]
            text = self._take(m.group(1))
            if len(text.split()) < MIN_WORDS:
                self.held = text
                continue
            out.append(self._line(text))
        self.buf = ready + waiting
        return out

    def flush(self) -> list[Line]:
        """Everything not yet said, short or not: at the end of the reply, and
        before a search, so the line before it isn't held for the search."""
        if not self.decided and self.buf.strip():
            self.quiet = True  # cut off partway through the marker ("[qui")
        if self.quiet:
            return []
        self._take_memos()
        # A tag that never closed (the reply was cut off) is not read out.
        text, self.buf = self._take(re.sub(r"\[[^\]]*$", "", self.buf)), ""
        return [self._line(text)] if text or self.move else []

    def _take_memos(self) -> None:
        for kind, note in _MEMO.findall(self.buf):
            if note.strip():
                self.memos.append((kind.lower(), memory.tidy(note)))
        self.buf = _MEMO.sub(" ", self.buf)

    def _take(self, raw: str) -> str:
        """A piece of the reply as the voice should read it, joined to any
        short line held before it. Its tag, if it has one, is noted."""
        for tag in _TAG.findall(raw):
            if self.move is None and tag.lower() in self.tags:
                self.move = tag.lower()
        return f"{self.held} {speakable(raw)}".strip()

    def _line(self, text: str) -> Line:
        line = Line(text, self.move)
        self.held, self.move = "", None
        return line


class Brain:
    def __init__(self, model: str = MODEL, effort: str = EFFORT, tags: list[str] | None = None,
                 notes: memory.Notes | None = None):
        """`tags` are the moves the robot can make (see moves.py); none by
        default. `notes` is where RMO keeps what it remembers (see memory.py);
        without it, RMO remembers nothing between conversations."""
        self.client = anthropic.Anthropic()
        self.model = model
        self.effort = effort
        self.tags = frozenset(tags or ())
        self.notes = notes
        self.just_saved: list[str] = []  # notes the last reply added
        self.system = system_prompt(list(tags or ()), notes.max_notes if notes else 0)
        self.tools = [web_search_tool()]
        self.history: list[dict] = []
        # time.monotonic() when RMO last finished speaking; the app sets it.
        self.spoke_at: float | None = None

    def _context(self, interrupting: bool, named: bool) -> str:
        now = datetime.now().strftime("%A, %B %-d, %Y, %-I:%M %p")
        if self.spoke_at is None:
            last = "You haven't spoken yet."
        else:
            s = round(time.monotonic() - self.spoke_at)
            last = f"You last spoke {s} seconds ago." if s < 120 else f"You last spoke {s // 60} minutes ago."
        if interrupting:
            last += (" Someone just talked over you, so you stopped mid-reply. This message is what they said;"
                     " its first words may be missing, and it may not be for you.")
        if not named:
            last += " This message came without your name."
        return f"Current local time: {now}. {last}{self._notes_now()}"

    def known(self) -> list[str]:
        """RMO's notes as they are in the file right now."""
        if self.notes is None:
            return []
        try:
            return self.notes.load()
        except (OSError, UnicodeError) as e:
            log.error("couldn't read the notes: %s", e)
            return []

    def _notes_now(self) -> str:
        """The notes, for the message that carries the time. Read from the
        file each turn, so what was just saved, forgotten or edited by hand is
        what Claude sees next."""
        if self.notes is None:
            return ""
        notes = self.known()
        if not notes:
            return "\nYour notes: none yet."
        full = " They are full: you can't save another." if len(notes) >= self.notes.max_notes else ""
        return f"\nYour notes ({len(notes)} of {self.notes.max_notes}).{full}\n" + "\n".join(f"- {n}" for n in notes)

    def _keep(self, memos: list[tuple[str, str]]) -> list[str]:
        """Do what a reply's memory tags asked: forgets first, so a changed
        fact can replace the old note. Returns the tags that changed
        something, as written, for the history."""
        done: list[str] = []
        try:
            for kind, text in sorted(memos, key=lambda memo: memo[0] != "forget"):
                if kind == "forget":
                    gone = self.notes.forget(text)
                    # The words of a forgotten note stay out of the log.
                    log.info("forgot %d note%s", len(gone), "" if len(gone) == 1 else "s")
                    if gone:
                        done.append(f"[forget: {text}]")
                elif (result := self.notes.add(text)) == memory.SAVED:
                    log.info("remembered: %s", text)
                    self.just_saved.append(text)
                    done.append(f"[remember: {text}]")
                else:
                    log.info("note not saved (%s)", result)
        except (OSError, UnicodeError) as e:
            log.error("couldn't change the notes: %s", e)
        return done

    def reply(self, user_text: str, timing: dict | None = None, interrupting: bool = False,
              named: bool = True) -> Iterator[Line]:
        """Yield RMO's reply a line at a time, as it streams in. Yields
        nothing, and sets timing["quiet"], when Claude decides the message
        wasn't meant for RMO. On a search turn timing gets "search" and
        "answer": seconds from the request to the first search and to the first
        words after it. `interrupting` tells Claude this message cut RMO off;
        `named` says whether the message had RMO's name in it.
        The turn is added to the history when the generator finishes (or is
        closed early, with whatever was said)."""
        timing = timing if timing is not None else {}
        messages = self.history + [
            {"role": "user", "content": user_text},
            {"role": "system", "content": self._context(interrupting, named)},
        ]
        said: list[Line] = []
        lines = _Lines(self.tags)
        self.just_saved = []
        t0 = time.monotonic()
        final = None
        finished = False
        try:
            for _ in range(1 + MAX_RESUMES):
                with self.client.beta.messages.stream(
                    model=self.model,
                    max_tokens=MAX_TOKENS,
                    system=[{"type": "text", "text": self.system, "cache_control": {"type": "ephemeral"}}],
                    tools=self.tools,
                    messages=messages,
                    output_config={"effort": self.effort},
                    betas=[FALLBACK_BETA],
                    fallbacks="default",
                ) as stream:
                    for event in stream:
                        if event.type == "text":
                            timing.setdefault("first_token", time.monotonic() - t0)
                            if "search" in timing:
                                timing.setdefault("answer", time.monotonic() - t0)
                            new = lines.feed(event.text)
                        elif event.type == "content_block_start" and event.content_block.type == "server_tool_use":
                            timing.setdefault("search", time.monotonic() - t0)
                            timing.pop("answer", None)  # the answer comes after the last search
                            new = lines.flush()
                            if not lines.quiet and not any(line.text for line in said + new):
                                # Nothing said yet (a tag alone doesn't count).
                                new = [Line(random.choice(LOOKING), new[0].move if new else None)]
                        else:
                            continue
                        for line in new:
                            said.append(line)
                            yield line
                    final = stream.get_final_message()
                self._log(final, lines.quiet)
                if final.stop_reason != "pause_turn":
                    break
                # The server stopped its search loop partway: send the turn back
                # as it is and it carries on.
                messages = messages + [{"role": "assistant", "content": final.content}]
            for line in lines.flush():
                said.append(line)
                yield line
            if final is not None and final.stop_reason == "refusal" and not said:
                said.append(Line("Hmm. Armo can't talk about that one."))
                yield said[-1]
            finished = True
        finally:
            quiet = lines.quiet and not said
            timing["quiet"] = quiet
            # Notes change only when the reply reached its end and RMO spoke:
            # nothing is stored from a line it stayed quiet for, or from a
            # reply that was cut off (talked over, or the request failed).
            spoke = self.notes is not None and finished and any(line.text for line in said)
            kept = self._keep(lines.memos) if spoke else []
            self._add_turn(user_text, QUIET_MARKER if quiet else " ".join([line.written() for line in said] + kept))

    @staticmethod
    def _log(final, quiet: bool) -> None:
        u = final.usage
        searches = [b.input.get("query") for b in final.content
                    if b.type == "server_tool_use" and isinstance(b.input, dict)]
        log.info("claude %s: %d in (%d cached), %d out, stop=%s%s%s",
                 final.model, u.input_tokens, u.cache_read_input_tokens or 0,
                 u.output_tokens, final.stop_reason, ", quiet" if quiet else "",
                 f", searched {searches}" if searches else "")

    def told_not_you(self, user_text: str) -> None:
        """Someone said RMO's last answer wasn't for it. Nothing is sent now;
        Claude sees this with the next message. A note saved from that line
        is taken back."""
        try:
            taken = [n for note in self.just_saved for n in self.notes.forget(note)]
        except (OSError, UnicodeError) as e:
            log.error("couldn't change the notes: %s", e)
            taken = []
        if taken:
            log.info("took back %d note%s saved from that line", len(taken), "" if len(taken) == 1 else "s")
        self.just_saved = []
        self._add_turn(f"{user_text} [This means the line you just answered wasn't meant for you.]", QUIET_MARKER)

    def cut_short(self, heard: str) -> None:
        """RMO was interrupted: the history keeps only the words that played."""
        self.history[-1]["content"] = heard or "..."

    def _add_turn(self, user_text: str, reply: str) -> None:
        """One exchange into the history, which keeps the last HISTORY_TURNS."""
        self.history += [
            {"role": "user", "content": user_text},
            {"role": "assistant", "content": reply or "..."},
        ]
        self.history = self.history[-2 * HISTORY_TURNS:]
