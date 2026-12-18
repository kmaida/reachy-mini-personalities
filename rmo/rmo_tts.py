"""RMO's voice, as a library: text in, robot-ready audio out.

The same voice as `sohee_voice.py --rmo`, picked by ear on the robot (2026-12-06):
  - Qwen3-TTS Base model, cloning voice/reference.wav (a childlike Sohee clip)
  - Korean language setting while reading English, which keeps the accent
  - randomness 0.6, which drifted least with cloning
  - "lr" accent: L syllables respelled in Korean letters, R rarely (accent.py)
  - robot effect 0.4 (effects.robotize)
  - each sentence made on its own, so the voice can't drift over a long line
  - pitch guard: a sentence whose median pitch left the child range is remade

Three things `sohee_voice.py` doesn't do:
  - A sentence that runs far longer than its text should is remade. Qwen3-TTS
    occasionally runs away and babbles ("the year the year the year..."),
    which the pitch guard can't see.
  - `say()` makes a sentence of a reply for a speaker that may be waiting for
    it. With time in hand the sentence is made whole and judged whole, as
    `sentence()` does. With none, a short sentence is still made whole first,
    and a longer one plays while it is being made (see SHORT_CHARS).
  - Good takes of short sentences and a few fixed lines can play again the next
    time the same words come up, with nothing to make (takes.py, KEEP_RANGE).

Usage:
    voice = RMOVoice()
    voice.warm_up()
    chosen = set()                      # R words picked so far in this reply
    audio = voice.sentence("Hello, friends!", chosen)   # float32, 24 kHz
    for chunk in voice.say("Armo knows this one!", chosen, quiet_in): ...
"""

from __future__ import annotations

import logging
import math
import os
import re
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import numpy as np

from accent import accentuate
from effects import Robotizer, robotize
from takes import FOLDER as TAKES_FOLDER
from takes import Takes, settings_key

log = logging.getLogger("rmo.voice")

ROOT = Path(__file__).resolve().parent
# The 6-bit copy of the model, not the full one (-bf16) the voice was picked on.
# On the Mac mini (M6) the full one made audio 1.4 times faster than it plays
# and this one 2.3 times, with no more off-pitch sentences, runaways or word
# errors and the same match to the reference clip (2026-12-08; see the README,
# "Time to first word"). To go back, end the name in -bf16.
CLONE_MODEL = "mlx-community/Qwen3-TTS-12Hz-1.7B-Base-6bit"
REFERENCE_WAV = ROOT / "voice" / "reference.wav"
SAMPLE_RATE = 24000
LANGUAGE = "korean"
TEMPERATURE = 0.6
ACCENT = "lr"
ROBOT_FX = 0.4
SENTENCE_GAP_S = 0.18  # silence between sentences, as sohee_voice.py joins them

# Sentences whose median pitch falls outside this range get remade. Measured on
# clips the user judged: good sentences sat at 220-280 Hz; a screamed one at 343 Hz.
PITCH_RANGE = (190, 320)
PITCH_TARGET = 250
MAX_TRIES = 4

# A sentence of a reply (`say`) is made in chunks of STREAM_INTERVAL_S: the
# first comes 0.21 s after the call and the rest every 0.125 s (0.24 s at
# worst in 240 tries), so audio is made about 2.3 times faster than it plays.
#
# Made whole, a sentence can be judged whole, and that is what happens whenever
# the speaker still has enough queued to cover the wait. When it doesn't (the
# first sentence of a reply, or a long sentence after a short one), waiting for
# the whole sentence is silence. Then its length decides:
#
#   - SHORT_CHARS or fewer, as spoken: made whole anyway (1.0 to 2.5 s of
#     audio, so 0.5 to 1.1 s) and judged. Every off-pitch sentence measured
#     was this short: 11 of 72 tries, against 0 of 168 longer ones (60
#     sentences from the log, four tries each, 2026-12-07).
#   - longer: played while it is being made, with no pitch check. A long
#     sentence often opens high and settles, so its first second says little
#     about the whole: the old check of that second turned away 24 of those
#     168 good tries, each one a 0.6 s wait, and caught nothing.
#
# START_AHEAD_S: a longer sentence starts playing when the speaker will run
# out within this long, about two chunks' making.
SHORT_CHARS = 25
STREAM_INTERVAL_S = 0.32
START_AHEAD_S = 0.25

# A short sentence's take is kept to be played again (takes.py) when its pitch
# is within KEEP_RANGE: inside the guard's own range, because a take that only
# just passed would be heard every time the line is said. Of the short
# sentences in the log (2026-12-08 to 2026-12-14), 76% of tries passed the
# guard and 66% would have been kept.
#
# A line that has all its takes plays one of them. One that has fewer plays
# one only when someone is waiting: with FRESH_S or more still to play on the
# speaker (a short line takes 0.5 to 1.1 s to make), a new take is made, as
# it always was, and kept if it is good. So a line gets its takes when making
# them costs nobody a wait. RMO_TAKES=0 turns all of this off.
KEEP_RANGE = (200, 300)
FRESH_S = 1.5

# LOOKING in brain.py starts a reply when a search comes before any words, and THINKING_BACK when RMO thinks back.
# The app waits for the entire greeting, nap or wake line before playing it,
# so even its second sentence can delay the first sound. Only include the
# sentences beyond SHORT_CHARS. Check the spelling too: a household "say as"
# must never put new words or their audio on disk via this list.
FIXED_SENTENCES = frozenset({
    "Armo is looking that up, one moment!",
    "Ooh, let Armo check the internet!",
    "Beep boop, Armo is searching the web!",
    "Hmm, let Armo think back.",
    "Armo is thinking back, one moment!",
    "Hello, hello, Armo is awake and ready to talk!",
    "What shall we talk about today?",
    "Say Armo, wake up, when you want me back!",
    "Armo will sleep until someone says Armo, wake up.",
    "Beep boop, Armo is awake again!",
    "Good morning, good morning!",
})

# Qwen3-TTS starts a sentence with silence: a median 0.34 s over 160 first
# sentences (2026-12-07), about 60 dB under the sentence's loudest part. When
# the speaker has run out (the first sentence of a reply, the first after a
# search, a sentence that came late) that is a wait nobody needs, so `say`
# plays from LEAD_IN_S before the first sound: the first 10 ms that comes
# within SILENCE_DB of the loudest 10 ms made so far. A sentence queued behind
# one that is still playing keeps its silence, and so do fixed lines
# (`sentence`, `line`): between sentences it is part of RMO's pace.
#
# SILENCE_DB was -40 on the first night, which cut a median 0.30 s. Three
# outside reviewers each pointed out that a soft start to a word (an "h", an
# "s", a breath) can sit 40 to 50 dB under a loud vowel, and on the saved audio
# the stretch between -50 and -40 dB was about 0.11 s long. At -50 only what is
# within about 10 dB of the silence itself is cut: a median 0.18 s over 80
# fresh sentences, against 0.25 s at -40. Nobody has yet judged by ear whether
# -40 clips anything.
#
# MIN_QUEUED_S: a sentence played while it is being made normally starts once this
# much of it is ready to play, after the cut. With less in hand, a slow chunk
# would leave RMO silent mid-sentence, where someone speaking is no longer
# taken as talking over it.
LEAD_IN_S = 0.04
SILENCE_DB = -50.0
MIN_QUEUED_S = 0.64
# Measured first chunk 0.21 s, subsequent 0.125 s (worst 0.24 s).
# Keep at least one full chunk after trimming, twice the allowed steady gap.
FAST_FIRST_CHUNK_S = 0.24
FAST_GAP_S = STREAM_INTERVAL_S / 2
_WINDOW_S = 0.01

# A pause inside a sentence: PAUSE_S of it more than PAUSE_DB under its loudest
# 10 ms. The app picks a sentence up from one when a thinking sound cut it
# (`pick_up`). Measured 2026-12-09 on twelve sentences of 3 to 7 seconds in
# RMO's voice: twelve such pauses, eleven at a comma or colon and one before
# an "and" (two of thirteen commas had none), and at each one speech-to-text
# wrote the two sides down as the two halves of the sentence, no word split.
# Shorter quiet stretches are no use: of 38 between 0.08 and 0.2 seconds, many
# sat inside a word (the closed lips before a "p" or a "b").
PAUSE_S = 0.2
PAUSE_DB = -35.0

# Runaway guard. RMO speaks about 12 characters a second; a Hangul syllable
# (from the accent) counts as three. Allow about twice that, plus a margin.
TOKENS_PER_S = 12.5  # Qwen3-TTS-12Hz makes 12.5 audio tokens a second


def split_sentences(text: str) -> list[str]:
    return [p for p in re.split(r"(?<=[.!?])\s+", text.strip()) if p]


def median_pitch(audio: np.ndarray, sr: int) -> float:
    import librosa

    f0, _, _ = librosa.pyin(audio, fmin=80, fmax=800, sr=sr)
    f0 = f0[~np.isnan(f0)]
    return float(np.median(f0)) if f0.size else 0.0


def _loudness(audio: np.ndarray, sr: int) -> np.ndarray:
    """How loud each 10 ms of `audio` is (RMS)."""
    w = int(sr * _WINDOW_S)
    n = audio.size // w
    return np.sqrt(np.mean(audio[:n * w].reshape(n, w).astype(np.float64) ** 2, axis=1))


def first_sound(audio: np.ndarray, sr: int) -> float:
    """Seconds into `audio` at which its first sound starts: the first 10 ms
    within SILENCE_DB of its loudest 10 ms. 0.0 if it starts at once."""
    rms = _loudness(audio, sr)
    if rms.size == 0:
        return 0.0
    return float(np.argmax(rms >= rms.max() * 10 ** (SILENCE_DB / 20))) * _WINDOW_S


def pick_up(audio: np.ndarray, sr: int, heard_s: float) -> float:
    """Seconds into a sentence from which to go on for someone who heard its
    first `heard_s`: LEAD_IN_S before the sound that follows the last pause
    they had reached (PAUSE_S, PAUSE_DB). If they reached none that is its
    first sound, the silence a sentence starts with being a pause too, or 0.0
    when it starts at once."""
    rms = _loudness(audio, sr)
    if rms.size == 0:
        return 0.0
    at, run = 0.0, 0  # `run`: quiet windows in a row
    for i, quiet in enumerate(rms < rms.max() * 10 ** (PAUSE_DB / 20)):
        if quiet:
            run += 1
            continue
        if run * _WINDOW_S >= PAUSE_S and (i - run) * _WINDOW_S <= heard_s:
            at = i * _WINDOW_S - LEAD_IN_S
        run = 0
    return max(0.0, at)


def as_spoken(text: str, accent: str | None, chosen: set[str] | None = None,
              say_as: dict[str, str] | None = None) -> str:
    """The text as the voice is handed it: the accent's respellings
    (accent.py), and each word of `say_as` in the spelling given for it, for
    the family's words that the voice says wrong as written (rmo_chat/words.py).
    "Saoirse's" is respelled with "Saoirse", but no other word that only
    starts like one: "Don" is not in "don't", nor "Les" in "less". The accent
    leaves these spellings alone: each stands as a single odd letter while it
    works."""
    if not say_as:
        return accentuate(text, accent, chosen)
    words = "|".join(re.escape(word) for word in sorted(say_as, key=len, reverse=True))
    kept: list[str] = []

    def hold(m: re.Match) -> str:
        kept.append(say_as[m.group(0).lower()])
        return chr(0xE000 + len(kept) - 1)

    text = re.sub(rf"(?<!\w)(?:{words})(?=(?:['’]s)?(?![\w'’]))", hold, text, flags=re.IGNORECASE)
    return re.sub("[-]", lambda m: kept[ord(m.group(0)) - 0xE000], accentuate(text, accent, chosen))


def max_duration(text: str) -> float:
    weight = sum(3 if "가" <= ch <= "힣" else 1 for ch in text)
    return 2.0 + 0.16 * weight


class RMOVoice:
    # The app sets this to the family's words that have a "say as" spelling,
    # read for each sentence (see `as_spoken`).
    say_as: Callable[[], dict[str, str]] = dict
    # Sentences that came out well, kept to play again. None: every
    # sentence is made anew.
    takes: Takes | None = None

    def __init__(self, reference: Path = REFERENCE_WAV, temperature: float = TEMPERATURE,
                 language: str = LANGUAGE, accent: str | None = None, robot_fx: float | None = None):
        """`accent` and `robot_fx` default to RMO_ACCENT and RMO_ROBOT_FX, then to
        the tuned values."""
        from mlx_audio.tts.utils import load_model
        from mlx_audio.utils import load_audio

        self.model = load_model(CLONE_MODEL)
        self.ref_audio = load_audio(str(reference), sample_rate=SAMPLE_RATE)
        self.ref_text = reference.with_suffix(".txt").read_text().strip()
        self.temperature = temperature
        self.language = language
        self.accent = accent or os.environ.get("RMO_ACCENT") or ACCENT
        self.robot_fx = robot_fx if robot_fx is not None else float(os.environ.get("RMO_ROBOT_FX", ROBOT_FX))
        if os.environ.get("RMO_TAKES", "1") != "0":
            # The robot effect is put on a take as it plays, so it is not one of these.
            self.takes = Takes(TAKES_FOLDER / settings_key(CLONE_MODEL, reference.read_bytes(), self.ref_text,
                                                           temperature, language))
        # The app sets this to "RMO has been interrupted": making a sentence
        # then stops within a chunk, instead of holding the app for seconds.
        self.cancel: Callable[[], bool] = lambda: False

    def warm_up(self) -> None:
        """The first generation and the first pitch check are slow (compiling,
        loading numba); do them before anyone is waiting."""
        median_pitch(np.concatenate(list(self._chunks("Hello there.", 4.0))), SAMPLE_RATE)

    def sentence(self, text: str, chosen: set[str] | None = None) -> np.ndarray:
        """One sentence in RMO's voice, made whole and judged whole. `chosen`
        carries the accent's R-word picks across the sentences of one reply
        (see accent.py)."""
        parts = list(self.say(text, chosen, lambda: math.inf))
        return np.concatenate(parts) if parts else np.zeros(0, dtype=np.float32)

    def say(self, text: str, chosen: set[str] | None = None,
            quiet_in: Callable[[], float] = lambda: 0.0) -> Iterator[np.ndarray]:
        """One sentence of a reply in RMO's voice, as audio to queue on the
        speaker. `quiet_in()` is how many seconds the speaker still has to
        play: zero or less when it has run out and someone is waiting.

        The sentence is made whole and judged (pitch, running away), and a
        bad one is remade, keeping the closest of MAX_TRIES. But a sentence
        longer than SHORT_CHARS starts playing, unjudged, as soon as the
        speaker is about to run out and MIN_QUEUED_S of it is ready. A kept
        take can skip generation for short sentences and FIXED_SENTENCES
        (see KEEP_RANGE)."""
        spoken = as_spoken(text, self.accent, chosen, self.say_as())
        limit = max_duration(spoken)
        short = len(spoken) <= SHORT_CHARS
        eligible = short
        if text in FIXED_SENTENCES:
            eligible = spoken == as_spoken(text, self.accent)
        takes = self.takes if eligible else None
        if self.cancel():
            return
        if takes is not None and (kept := takes.count(spoken)) and (kept >= takes.full or quiet_in() < FRESH_S):
            audio = takes.pick(spoken)
            if audio is not None:
                log.info("voice: a kept take (the line has %d): %s", kept, spoken[:60])
                ready = self._whole(audio, quiet_in)
                if not self.cancel():
                    yield ready
                return
        best: tuple[float, np.ndarray] | None = None
        for _ in range(MAX_TRIES):
            t0 = time.monotonic()
            previous = t0
            fast = True
            chunks = self._chunks(spoken, limit)
            made: list[np.ndarray] = []
            for chunk in chunks:
                now = time.monotonic()
                budget = FAST_GAP_S if made else FAST_FIRST_CHUNK_S
                fast = fast and 0 < now - previous <= budget and chunk.size == int(STREAM_INTERVAL_S * SAMPLE_RATE)
                previous = now
                made.append(chunk)
                left = quiet_in()
                if short or left > START_AHEAD_S:
                    continue
                audio = np.concatenate(made)
                seconds = audio.size / SAMPLE_RATE
                skip = max(0.0, first_sound(audio, SAMPLE_RATE) - LEAD_IN_S) if left <= 0 else 0.0
                # One chunk alone tells us nothing about sustained generation.
                minimum = STREAM_INTERVAL_S if fast and len(made) >= 2 and left <= 0 else MIN_QUEUED_S
                if seconds - skip < minimum:
                    continue
                log.info("voice: first %.2fs of audio in %.2fs: %s", seconds, now - t0, spoken[:60])
                if skip:
                    log.info("voice: not playing %.2fs of silence at the start", skip)
                fx = Robotizer(SAMPLE_RATE, self.robot_fx)
                yield fx(audio[int(skip * SAMPLE_RATE):])
                for chunk in chunks:
                    made.append(chunk)
                    yield fx(chunk)
                audio = np.concatenate(made)
                if audio.size / SAMPLE_RATE >= limit * 0.95:
                    log.warning("sentence ran to the %.1fs limit while playing: %s", limit, spoken[:60])
                elif not self.cancel():
                    threading.Thread(target=self._note_pitch, args=(audio, spoken, takes), daemon=True).start()
                return
            if self.cancel():
                return
            if not made:
                continue
            audio = np.concatenate(made)
            seconds = audio.size / SAMPLE_RATE
            if seconds >= limit * 0.95:
                log.info("remaking (ran to %.1fs, limit %.1fs): %s", seconds, limit, spoken[:60])
                continue
            t1 = time.monotonic()
            f0 = median_pitch(audio, SAMPLE_RATE)
            if self.cancel():
                return
            log.info("voice: made %.2fs of audio in %.2fs, pitch %.0f Hz (checked in %.2fs): %s",
                     seconds, t1 - t0, f0, time.monotonic() - t1, spoken[:60])
            if best is None or abs(f0 - PITCH_TARGET) < best[0]:
                best = (abs(f0 - PITCH_TARGET), audio)
            if PITCH_RANGE[0] <= f0 <= PITCH_RANGE[1]:
                if takes is not None and KEEP_RANGE[0] <= f0 <= KEEP_RANGE[1] and takes.keep(spoken, audio):
                    log.info("voice: kept that take (the line has %d now)", takes.count(spoken))
                break
            log.info("remaking (%.0f Hz, outside %d-%d): %s", f0, *PITCH_RANGE, spoken[:60])
        if best is None:  # every try ran away, or made nothing: say nothing rather than babble
            log.warning("giving up on a sentence no try of which could be played: %s", spoken[:60])
            return
        yield self._whole(best[1], quiet_in)

    def _whole(self, audio: np.ndarray, quiet_in: Callable[[], float]) -> np.ndarray:
        """A sentence that is all made, ready for the speaker: without the
        silence it starts with when the speaker has run out, and with the
        robot effect."""
        skip = max(0.0, first_sound(audio, SAMPLE_RATE) - LEAD_IN_S) if quiet_in() <= 0 else 0.0
        if skip:
            log.info("voice: not playing %.2fs of silence at the start", skip)
        return robotize(audio[int(skip * SAMPLE_RATE):], SAMPLE_RATE, self.robot_fx)

    def line(self, text: str) -> np.ndarray:
        """A whole line, sentence by sentence, joined with short gaps."""
        chosen: set[str] = set()
        gap = np.zeros(int(SAMPLE_RATE * SENTENCE_GAP_S), dtype=np.float32)
        parts = []
        for i, s in enumerate(split_sentences(text)):
            parts += [gap, self.sentence(s, chosen)] if i else [self.sentence(s, chosen)]
        return np.concatenate(parts) if parts else np.zeros(0, dtype=np.float32)

    def _chunks(self, spoken: str, limit_s: float) -> Iterator[np.ndarray]:
        """A sentence as it is made, STREAM_INTERVAL_S at a time, stopping
        within a chunk of being cancelled. (The joined chunks match audio made
        in one pass: same length and pitch, 0.996 correlated, checked
        2026-12-06.)"""
        for r in self.model.generate(
            text=spoken, ref_audio=self.ref_audio, ref_text=self.ref_text,
            lang_code=self.language, temperature=self.temperature,
            max_tokens=int(limit_s * TOKENS_PER_S), stream=True, streaming_interval=STREAM_INTERVAL_S,
        ):
            if self.cancel():
                return
            yield np.array(r.audio, dtype=np.float32)

    def _note_pitch(self, audio: np.ndarray, spoken: str, takes: Takes | None) -> None:
        """Log the pitch after streaming. Reuse that check for fixed lines
        without delaying playback or judging a partial sentence."""
        f0 = median_pitch(audio, SAMPLE_RATE)
        log.info("voice: played unjudged at %.0f Hz%s: %s", f0,
                 "" if PITCH_RANGE[0] <= f0 <= PITCH_RANGE[1] else f" (outside {PITCH_RANGE[0]}-{PITCH_RANGE[1]})", spoken[:60])
        if takes is not None and KEEP_RANGE[0] <= f0 <= KEEP_RANGE[1] and not self.cancel():
            takes.keep(spoken, audio)
