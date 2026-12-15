"""RMO's ear for sounds that aren't talking: "Armo, what was that sound?"

RMO hears people's words as text (listen.py). A knock, a dog or the doorbell
never became anything: speech-to-text writes no words for them. This module
lets RMO say what such a sound was, when someone asks it to by name.

  the last seconds   `Ear.heard` is handed every chunk the mic hears (the
                     listener's `on_sound`) and keeps the last WINDOW_S of it
                     in memory, on this Mac. Nothing is written to disk, and
                     what RMO's own voice or sounds put in the air is left out.

  asked by name      only a line with RMO's name in it that plainly asks about
                     a sound (`asks_to_listen`) makes RMO listen back. The
                     phrases are few and exact on purpose, like the ones for
                     looking (gate.py's `asks_to_look`).

  talk stays home    before anything is sent, every stretch the voice detector
                     takes for speech is cut out and left silent
                     (`without_speech`), the question itself included. Lines
                     without RMO's name never leave this Mac as words
                     (gate.py), and they don't leave it as sound here either.
                     A sound that happens under someone's talk is lost with it.

  one request        what is left goes to OpenAI's GPT-6.3 Astra, which takes
                     sound and answers in text, and is asked for one sentence:
                     what the sounds are and what most likely made them. That
                     sentence goes to Claude in the note beside the message
                     (`note`), and Claude answers as RMO. If only talk was in
                     the air, nothing is sent at all.

It needs OPENAI_API_KEY (personalities/.env); without it RMO has no ear and
says it can't tell. RMO_EAR_MODEL names another model.

Tried away from the robot on 2026-12-15, before this was built, on made-up
clips (one of RMO's own sound clips, 10 dB under a Mac voice asking what it
was): 14 of 16 sounds named, none made up in 4 clips with no sound, 1.2 to
2.8 seconds for the answer. Songs are not for this: asked to name 12, it knew
7 and said it didn't know the rest.
"""

from __future__ import annotations

import base64
import io
import logging
import os
import re
import threading
import time
import wave
from collections import deque
from collections.abc import Callable

import numpy as np

from .gate import NAMES, has_name

log = logging.getLogger("rmo.ear")

RATE = 16000  # the listener's rate: what `heard` is handed
FRAME = 512  # Silero's frame at 16 kHz: 32 ms
FRAME_S = FRAME / RATE
WINDOW_S = 12.0  # how far back RMO can listen
SPEECH_PROB = 0.35  # a frame the voice detector gives this much or more is taken for talk (the listener's QUIET_PROB)
PAD_FRAMES = 3  # and so are the frames on either side of it: the edges of words
MIN_LEFT_S = 0.5  # less than this left over, and there is nothing to ask about
MODEL = os.environ.get("RMO_EAR_MODEL", "gpt-6.3-astra")
EFFORT = "low"
TIMEOUT_S = 8.0

LISTEN = ("This is the last few seconds from the microphone of a small robot in a home. People's talk has been cut out "
          "and left silent. In one short sentence, say what sounds are in it and what most likely made them, in the "
          "order they came. Do not write down any words anyone says. If there is nothing but silence and room noise, "
          "answer with the one word: nothing.")

# Asking RMO what a sound was. Only phrases that can hardly mean anything else: "what sound does a cow make?" is a
# question for Claude, and "did you hear that Sam won?" is news.
_NAME = re.compile(r"\b(?:" + "|".join(NAMES) + r")\b", re.I)
_ASKS = re.compile(
    r"\b(?:"
    r"what(?:'s| is| was| were)?(?: making| made)? (?:that|this) (?:\w+ )?(?:sound|noise)s?\b"
    r"|what (?:sound|noise) (?:is|was) (?:that|this)\b"
    r"|(?:did|do|can|could) you hear (?:that|this|it)(?:\W*$| (?:sound|noise)\b)"
    r"|what (?:do|did|can) you hear\b"
    r"|listen to (?:this|that)(?:\W*$| (?:sound|noise)\b)"
    r"|use your (?:ears|microphone|mic)\b"
    r")", re.I)
_NOT = re.compile(r"\b(?:don't|do not|doesn't|didn't|never|not|stop|no need)\b", re.I)


def asks_to_listen(text: str) -> bool:
    """The line has RMO's name in it and plainly asks what a sound was, so RMO
    may listen back. "Dad, don't ask Armo what that noise was" is neither."""
    if not has_name(text):
        return False
    plain = _NAME.sub(" ", text)  # "Did you hear that, Armo?" ends with "that"
    asked = _ASKS.search(plain)
    return bool(asked and not _NOT.search(plain[: asked.start()]))


def note(heard: str | None) -> str:
    """What Claude is told, beside the message, about listening back: `heard`
    as `Ear.listen` gave it."""
    if heard is None:
        return " You tried to listen back for the sound, but couldn't. Say that you can't tell right now."
    if not heard:
        return (f" You listened back over the last {WINDOW_S:.0f} seconds and your microphone picked up nothing besides"
                " people talking. Say so.")
    return (f" You listened back: with people's talk left out, your microphone picked up this in the last"
            f" {WINDOW_S:.0f} seconds: \"{heard}\" That is all you know of it. Answer from it.")


class Ear:
    """The last WINDOW_S of what the mic heard, and what was in it besides
    talk. `client` is an OpenAI client and `probs` gives the chance of speech
    for each FRAME of a sound; both are made when first needed."""

    def __init__(self, client=None, probs: Callable[[np.ndarray], list[float]] | None = None,
                 window_s: float = WINDOW_S) -> None:
        self._client = client
        self._probs = probs
        self._vad = None
        self._window = int(window_s * RATE)
        self._chunks: deque[np.ndarray] = deque()
        self._samples = 0
        self._lock = threading.Lock()

    @classmethod
    def from_env(cls) -> Ear | None:
        """RMO's ear, or None when there is no OpenAI key to listen with."""
        if not os.environ.get("OPENAI_API_KEY"):
            log.info("no ear for sounds (it needs OPENAI_API_KEY): RMO can't say what a sound was")
            return None
        return cls()

    # -- the last seconds ----------------------------------------------------

    def heard(self, chunk: np.ndarray, now: float, echoing: bool = False) -> None:
        """The mic's next chunk (mono float32 at RATE), from the listener's
        thread. While RMO's own voice is in the air, silence is kept instead."""
        kept = np.zeros(chunk.size, dtype=np.float32) if echoing else np.array(chunk, dtype=np.float32)
        with self._lock:
            self._chunks.append(kept)
            self._samples += kept.size
            while self._samples - self._chunks[0].size >= self._window:
                self._samples -= self._chunks.popleft().size

    def along(self, other: Callable[[np.ndarray, float, bool], None]) -> Callable[[np.ndarray, float, bool], None]:
        """One `on_sound` for the listener that feeds this ear and `other`."""
        def both(chunk: np.ndarray, now: float, echoing: bool = False) -> None:
            self.heard(chunk, now, echoing)
            other(chunk, now, echoing)
        return both

    def clip(self) -> np.ndarray:
        """The last WINDOW_S the mic heard, or as much as there is."""
        with self._lock:
            chunks = list(self._chunks)
        audio = np.concatenate(chunks) if chunks else np.zeros(0, dtype=np.float32)
        return audio[-self._window:]

    # -- talk stays home -----------------------------------------------------

    def without_speech(self, audio: np.ndarray) -> tuple[np.ndarray, float]:
        """`audio` with every stretch of talk left silent, and how many
        seconds of it are neither talk nor silence already."""
        out = np.array(audio, dtype=np.float32)
        frames = out.size // FRAME
        out[frames * FRAME:] = 0.0  # too short for the voice detector to judge
        if not frames:
            return out, 0.0
        probs = (self._probs or self._silero)(out[: frames * FRAME])
        talk = np.array([p >= SPEECH_PROB for p in probs], dtype=bool)
        for i in np.flatnonzero(talk):
            talk[max(0, i - PAD_FRAMES): i + PAD_FRAMES + 1] = True
        left = 0
        for i in range(frames):
            frame = out[i * FRAME:(i + 1) * FRAME]
            if talk[i]:
                frame[:] = 0.0
            elif np.any(frame):
                left += 1
        return out, left * FRAME_S

    def _silero(self, audio: np.ndarray) -> list[float]:
        import torch
        from silero_vad import load_silero_vad

        if self._vad is None:
            self._vad = load_silero_vad()  # its own: the listener's is in the middle of a line, on another thread
        self._vad.reset_states()
        return [float(self._vad(torch.from_numpy(audio[i:i + FRAME]), RATE).item())
                for i in range(0, audio.size, FRAME)]

    # -- one request ---------------------------------------------------------

    def listen(self, timing: dict | None = None) -> str | None:
        """What the mic picked up besides talk in the last WINDOW_S, in a
        sentence. "" when there was nothing (then nothing is sent), None when
        RMO couldn't find out. timing gets "listening", the seconds it took."""
        t0 = time.monotonic()
        try:
            audio, left = self.without_speech(self.clip())
            if left < MIN_LEFT_S:
                log.info("listened back: nothing but talk in the last %.1fs, nothing sent", audio.size / RATE)
                return ""
            text = " ".join(self._describe(audio).split())
            log.info("listened back over %.1fs, %.1fs of it not talk: %s", audio.size / RATE, left, text)
            return "" if text.lower().strip(" .!\"'") == "nothing" else text
        except Exception as e:  # no network, no key, a model that says no: RMO says it can't tell
            log.warning("couldn't listen back (%s: %s)", type(e).__name__, e)
            return None
        finally:
            if timing is not None:
                timing["listening"] = time.monotonic() - t0

    def _describe(self, audio: np.ndarray) -> str:
        if self._client is None:
            from openai import OpenAI

            self._client = OpenAI(timeout=TIMEOUT_S, max_retries=0)
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())
        sound = "data:audio/wav;base64," + base64.b64encode(buf.getvalue()).decode()
        out = self._client.responses.create(
            model=MODEL, reasoning={"effort": EFFORT}, instructions=LISTEN,
            input=[{"role": "user", "content": [{"type": "input_text", "text": "Here is what the microphone heard."},
                                                {"type": "input_audio", "audio_url": sound}]}])
        return out.output_text
