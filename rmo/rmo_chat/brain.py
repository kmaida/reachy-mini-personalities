"""RMO's thinking: Claude, with RMO's personality, streamed a sentence at a time.

The system prompt is the body of profile.md (after its +++ front matter), plus
a short section about this app: everything is spoken, and RMO has no tools
here. The current time goes in as a system message after each user turn, so
the cached prefix (system prompt and earlier turns) never changes.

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
- Speech-to-text can mishear. If a message looks garbled or cut off, ask them to say it again.
"""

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

    def reply(self, user_text: str, timing: dict | None = None) -> Iterator[str]:
        """Yield RMO's reply a sentence at a time, as it streams in. The turn is
        added to the history when the generator finishes (or is closed early,
        with whatever was said)."""
        timing = timing if timing is not None else {}
        now = datetime.now().strftime("%A, %B %-d, %Y, %-I:%M %p")
        messages = self.history + [
            {"role": "user", "content": user_text},
            {"role": "system", "content": f"Current local time: {now}."},
        ]
        said: list[str] = []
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
                for delta in stream.text_stream:
                    if "first_token" not in timing:
                        timing["first_token"] = time.monotonic() - t0
                    buf += delta
                    while m := _SENTENCE_END.match(buf):
                        buf = buf[m.end():]
                        line = f"{held} {speakable(m.group(1))}".strip()
                        if len(line.split()) < MIN_WORDS:
                            held = line
                            continue
                        held = ""
                        said.append(line)
                        yield line
                if line := f"{held} {speakable(buf)}".strip():
                    said.append(line)
                    yield line
                final = stream.get_final_message()
                u = final.usage
                log.info("claude %s: %d in (%d cached), %d out, stop=%s",
                         final.model, u.input_tokens, u.cache_read_input_tokens or 0,
                         u.output_tokens, final.stop_reason)
                if final.stop_reason == "refusal" and not said:
                    said.append("Hmm. Armo can't talk about that one.")
                    yield said[-1]
        finally:
            self._remember(user_text, " ".join(said))

    def _remember(self, user_text: str, reply: str) -> None:
        self.history += [
            {"role": "user", "content": user_text},
            {"role": "assistant", "content": reply or "..."},
        ]
        self.history = self.history[-2 * HISTORY_TURNS:]
