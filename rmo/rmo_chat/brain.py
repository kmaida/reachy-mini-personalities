"""RMO's thinking: Claude, with RMO's personality, streamed a sentence at a time.

The system prompt is the body of profile.md (after its +++ front matter), plus
a short section about this app: everything is spoken, and RMO has no tools
here. The current time goes in as a system message after each user turn, so
the cached prefix (system prompt and earlier turns) never changes.

RMO hears everything in the room (no wake word), so Claude also decides whether
each message is meant for RMO. When it clearly isn't, Claude writes only
QUIET_MARKER and RMO says nothing; the exchange stays in the history, so what
RMO overheard carries into later answers.

Credentials: `ant auth login` once (or set ANTHROPIC_API_KEY); the zero-argument
client picks either up. RMO_MODEL and RMO_EFFORT (in the environment or
personalities/.env) override the defaults.
"""

from __future__ import annotations

import logging
import os
import re
import time
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

import anthropic

log = logging.getLogger("rmo.brain")

ROOT = Path(__file__).resolve().parent.parent
PROFILE = ROOT / "profile.md"
MODEL = os.environ.get("RMO_MODEL", "claude-sonnet-5-5")  # picked for speed (2026-12-06)
# Chat doesn't need deep thinking, and every bit of it is a wait before RMO speaks.
EFFORT = os.environ.get("RMO_EFFORT", "low")
MAX_TOKENS = 2048
HISTORY_TURNS = 12  # exchanges kept; older ones are dropped
FALLBACK_BETA = "server-side-fallback-2026-07-01"

APP_SECTION = """

## THIS CONVERSATION
- Everything you write is spoken aloud by your voice, a sentence at a time. Write only the words to say: no asterisks, stage directions, emoji, lists, headings or markdown.
- Write numbers, times and symbols as words: "seventy-two degrees", "three forty-five", "percent".
- Usually answer in one to three short sentences. Don't make a sentence of one or two words ("Oh!", "Kim!", "Ding!"): fold it into the next one. Vary how you begin; don't open the same way twice in a row.
- Right now you can't move on command, use the camera, look things up, check the weather or remember things between conversations. If someone asks for one of those, say so simply. You do know the current time and date: they arrive with each message.
- Speech-to-text can mishear. If a message meant for you looks garbled or cut off, ask them to say it again.

## WHEN TO STAY QUIET
- Your microphone is always on and there's no wake word, so you hear everything said near you, including people talking to each other. Speech-to-text usually writes your name as "Armo", sometimes "Arno", "Arm-o", "Remo" or "Elmo".
- If a message clearly isn't meant for you, write exactly [quiet] and nothing else, and you'll stay silent. Clearly not for you: people talking to each other (speaking to someone else by name, or back-and-forth about their own plans, chores or day that doesn't involve you), someone on the phone, a TV or video, or bits of background chatter.
- If it could be meant for you, answer. Anything with your name is for you. A question or remark with no one else named is usually for you, above all when you spoke a moment ago: how long ago you last spoke arrives with each message. Missing a real question is worse than answering one that wasn't for you.
- You still heard what you stayed quiet for. If someone then asks you about it, you can use it.
"""

# What Claude writes, alone, when a message isn't meant for RMO.
QUIET_MARKER = "[quiet]"

# A sentence ends at . ! ? (or …) plus any closing quote or bracket, followed by
# whitespace; a line break also ends one.
_SENTENCE_END = re.compile(r"""(.+?(?:[.!?…]+["')\]]*(?=\s)|\n))\s*""", re.S)
_STAGE = re.compile(r"\*[^*]*\*")  # *wiggles antennas*
_EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D\U0001F3FB-\U0001F3FF]")
# A line of one or two words ("Oh!", "Kim!") is voiced together with the next
# sentence: the voice's pitch check misreads half a second of audio, and remade
# such lines up to three times before RMO's first word.
MIN_WORDS = 3


def system_prompt() -> str:
    text = PROFILE.read_text()
    body = text.split("+++", 2)[2] if text.startswith("+++") else text
    return body.strip() + APP_SECTION


def speakable(text: str) -> str:
    """What the voice should read: no stage directions, markdown or emoji."""
    text = _STAGE.sub(" ", text)
    text = re.sub(r"\[[^\]]*\]", " ", text)  # a stray [quiet] is never read out
    text = _EMOJI.sub("", text)
    text = re.sub(r"[*_#`>|~]", "", text)
    text = re.sub(r"^\s*(?:[-•]|\d+[.)])\s+", "", text, flags=re.M)
    text = text.replace("&", " and ").replace("RMO", "Armo")
    return re.sub(r"\s+", " ", text).strip()


class Brain:
    def __init__(self, model: str = MODEL, effort: str = EFFORT):
        self.client = anthropic.Anthropic()
        self.model = model
        self.effort = effort
        self.system = system_prompt()
        self.history: list[dict] = []
        # time.monotonic() when RMO last finished speaking; the app sets it.
        self.spoke_at: float | None = None

    def _context(self) -> str:
        now = datetime.now().strftime("%A, %B %-d, %Y, %-I:%M %p")
        if self.spoke_at is None:
            last = "You haven't spoken yet."
        else:
            s = round(time.monotonic() - self.spoke_at)
            last = f"You last spoke {s} seconds ago." if s < 120 else f"You last spoke {s // 60} minutes ago."
        return f"Current local time: {now}. {last}"

    def reply(self, user_text: str, timing: dict | None = None) -> Iterator[str]:
        """Yield RMO's reply a sentence at a time, as it streams in. Yields
        nothing, and sets timing["quiet"], when Claude decides the message
        wasn't meant for RMO. The turn is added to the history when the
        generator finishes (or is closed early, with whatever was said)."""
        timing = timing if timing is not None else {}
        messages = self.history + [
            {"role": "user", "content": user_text},
            {"role": "system", "content": self._context()},
        ]
        said: list[str] = []
        quiet = False
        t0 = time.monotonic()
        try:
            with self.client.beta.messages.stream(
                model=self.model,
                max_tokens=MAX_TOKENS,
                system=[{"type": "text", "text": self.system, "cache_control": {"type": "ephemeral"}}],
                messages=messages,
                output_config={"effort": self.effort},
                betas=[FALLBACK_BETA],
                fallbacks="default",
            ) as stream:
                buf, held = "", ""
                decided = False  # whether the reply is known not to be the marker
                for delta in stream.text_stream:
                    if "first_token" not in timing:
                        timing["first_token"] = time.monotonic() - t0
                    if quiet:
                        continue
                    buf += delta
                    if not decided:
                        # Only a reply that starts like the marker is held back,
                        # so a normal reply's first sentence isn't delayed.
                        head = buf.lstrip().lower()
                        if head.startswith(QUIET_MARKER[:-1]):
                            quiet = True
                            continue
                        if QUIET_MARKER[:-1].startswith(head):
                            continue
                        decided = True
                    while m := _SENTENCE_END.match(buf):
                        buf = buf[m.end():]
                        line = f"{held} {speakable(m.group(1))}".strip()
                        if len(line.split()) < MIN_WORDS:
                            held = line
                            continue
                        held = ""
                        said.append(line)
                        yield line
                if not quiet and (line := f"{held} {speakable(buf)}".strip()):
                    said.append(line)
                    yield line
                final = stream.get_final_message()
                u = final.usage
                log.info("claude %s: %d in (%d cached), %d out, stop=%s%s",
                         final.model, u.input_tokens, u.cache_read_input_tokens or 0,
                         u.output_tokens, final.stop_reason, ", quiet" if quiet else "")
                if final.stop_reason == "refusal" and not said:
                    quiet = False
                    said.append("Hmm. Armo can't talk about that one.")
                    yield said[-1]
        finally:
            timing["quiet"] = quiet
            self._remember(user_text, QUIET_MARKER if quiet else " ".join(said))

    def _remember(self, user_text: str, reply: str) -> None:
        self.history += [
            {"role": "user", "content": user_text},
            {"role": "assistant", "content": reply or "..."},
        ]
        self.history = self.history[-2 * HISTORY_TURNS:]
