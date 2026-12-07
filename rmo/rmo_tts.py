"""RMO's voice, as a library: text in, robot-ready audio out.

The same voice as `sohee_voice.py --rmo`, picked by ear on the robot (2026-12-06):
  - Qwen3-TTS Base model, cloning voice/reference.wav (a childlike Sohee clip)
  - Korean language setting while reading English, which keeps the accent
  - randomness 0.6, which drifted least with cloning
  - "lr" accent: L syllables respelled in Korean letters, R rarely (accent.py)
  - robot effect 0.4 (effects.robotize)
  - each sentence made on its own, so the voice can't drift over a long line
  - pitch guard: a sentence whose median pitch left the child range is remade

Two things `sohee_voice.py` doesn't do:
  - A sentence that runs far longer than its text should is remade. Qwen3-TTS
    occasionally runs away and babbles ("the year the year the year..."),
    which the pitch guard can't see.
  - `stream()` plays a sentence while it is being made, for the first sentence
    of a reply, where every second is a wait. The pitch guard judges the first
    second, and a remake is decided before anything plays. The silence the
    model puts at the start of such a sentence isn't played (see LEAD_IN_S). The
    robot effect is applied chunk by chunk (effects.Robotizer, within 0.3 dB
    of robotize).

Usage:
    voice = RMOVoice()
    voice.warm_up()
    chosen = set()                      # R words picked so far in this reply
    audio = voice.sentence("Hello, friends!", chosen)   # float32, 24 kHz
    for chunk in voice.stream("Armo knows this one!", chosen): ...
"""

from __future__ import annotations

import logging
import os
import re
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import numpy as np

from accent import accentuate
from effects import Robotizer, robotize

log = logging.getLogger("rmo.voice")

ROOT = Path(__file__).resolve().parent
CLONE_MODEL = "mlx-community/Qwen3-TTS-12Hz-1.7B-Base-bf16"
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

# Streaming (first sentence of a reply): playback starts once the first second
# is made, and the pitch guard judges that first second. Small chunks get there
# sooner: 0.64 s with 0.32 s chunks, 0.9-3.0 s with 1 s chunks (measured).
PITCH_WINDOW_S = 1.0
STREAM_INTERVAL_S = 0.32

# Qwen3-TTS starts a sentence with silence: a median 0.34 s over 160 first
# sentences (2026-12-07), about 60 dB under the sentence's loudest part. Before
# a sentence that plays while it is being made (the first of a reply, and the
# first after a search) that is a wait nobody needs, so `stream` plays from
# LEAD_IN_S before the first sound: the first 10 ms that comes within
# SILENCE_DB of the loudest 10 ms made so far. Whole sentences (`sentence`,
# `line`) keep their silence: between sentences it is part of RMO's pace.
#
# SILENCE_DB was -40 on the first night, which cut a median 0.30 s. Three
# outside reviewers each pointed out that a soft start to a word (an "h", an
# "s", a breath) can sit 40 to 50 dB under a loud vowel, and on the saved audio
# the stretch between -50 and -40 dB was about 0.11 s long. At -50 only what is
# within about 10 dB of the silence itself is cut: a median 0.18 s over 80
# fresh sentences, against 0.25 s at -40. Nobody has yet judged by ear whether
# -40 clips anything.
#
# MIN_QUEUED_S: the cut never leaves less than this queued when playback
# starts. A sentence whose first sound comes late in the slice would otherwise
# start with a few tenths of a second in hand, and if the next chunk were slow
# RMO would fall silent mid-sentence, where someone speaking is no longer
# taken as talking over it.
LEAD_IN_S = 0.04
SILENCE_DB = -50.0
MIN_QUEUED_S = 0.64
_WINDOW_S = 0.01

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


def first_sound(audio: np.ndarray, sr: int) -> float:
    """Seconds into `audio` at which its first sound starts: the first 10 ms
    within SILENCE_DB of its loudest 10 ms. 0.0 if it starts at once."""
    w = int(sr * _WINDOW_S)
    n = audio.size // w
    if n == 0:
        return 0.0
    rms = np.sqrt(np.mean(audio[:n * w].reshape(n, w).astype(np.float64) ** 2, axis=1))
    return float(np.argmax(rms >= rms.max() * 10 ** (SILENCE_DB / 20))) * _WINDOW_S


def max_duration(text: str) -> float:
    weight = sum(3 if "가" <= ch <= "힣" else 1 for ch in text)
    return 2.0 + 0.16 * weight


class RMOVoice:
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
        # The app sets this to "RMO has been interrupted": making a sentence
        # then stops within a chunk, instead of holding the app for seconds.
        self.cancel: Callable[[], bool] = lambda: False

    def warm_up(self) -> None:
        """The first generation and the first pitch check are slow (compiling,
        loading numba); do them before anyone is waiting."""
        median_pitch(self._generate("Hello there.", 4.0), SAMPLE_RATE)

    def sentence(self, text: str, chosen: set[str] | None = None) -> np.ndarray:
        """One sentence in RMO's voice. `chosen` carries the accent's R-word picks
        across the sentences of one reply (see accent.py)."""
        spoken = accentuate(text, self.accent, chosen)
        return robotize(self._guarded(spoken), SAMPLE_RATE, self.robot_fx)

    def stream(self, text: str, chosen: set[str] | None = None) -> Iterator[np.ndarray]:
        """One sentence in RMO's voice, in chunks as they're made. The first
        second is judged by the pitch guard before anything is yielded; a bad
        start is remade. The last try plays whatever it gets, where `sentence`
        would keep the closest try. The silence before the sentence's first
        sound is left out: the pitch guard reads it, and nobody hears it."""
        spoken = accentuate(text, self.accent, chosen)
        limit = max_duration(spoken)
        for attempt in range(MAX_TRIES):
            t0 = time.monotonic()
            gen = self.model.generate(
                text=spoken, ref_audio=self.ref_audio, ref_text=self.ref_text,
                lang_code=self.language, temperature=self.temperature,
                max_tokens=int(limit * TOKENS_PER_S), stream=True, streaming_interval=STREAM_INTERVAL_S,
            )
            head = []
            for r in gen:
                if self.cancel():
                    return
                head.append(np.array(r.audio, dtype=np.float32))
                if sum(h.size for h in head) >= PITCH_WINDOW_S * SAMPLE_RATE:
                    break
            first = np.concatenate(head) if head else np.zeros(0, dtype=np.float32)
            seconds = first.size / SAMPLE_RATE
            f0 = median_pitch(first, SAMPLE_RATE)
            log.info("voice: first %.2fs of audio in %.2fs, pitch %.0f Hz: %s", seconds, time.monotonic() - t0, f0, spoken[:60])
            last_try = attempt == MAX_TRIES - 1
            if not (PITCH_RANGE[0] <= f0 <= PITCH_RANGE[1] or last_try):
                gen.close()
                log.info("remaking (%.0f Hz, outside %d-%d): %s", f0, *PITCH_RANGE, spoken[:60])
                continue
            skip = max(0.0, first_sound(first, SAMPLE_RATE) - LEAD_IN_S)
            skip = min(skip, max(0.0, seconds - MIN_QUEUED_S))
            if skip:
                log.info("voice: not playing %.2fs of silence at the start", skip)
            fx = Robotizer(SAMPLE_RATE, self.robot_fx)
            yield fx(first[int(skip * SAMPLE_RATE):])
            total = seconds
            for r in gen:  # nothing more if the sentence ended inside that first second
                chunk = np.array(r.audio, dtype=np.float32)
                total += chunk.size / SAMPLE_RATE
                yield fx(chunk)
            if total >= limit * 0.95:
                log.warning("sentence ran to the %.1fs limit while playing: %s", limit, spoken[:60])
            return

    def line(self, text: str) -> np.ndarray:
        """A whole line, sentence by sentence, joined with short gaps."""
        chosen: set[str] = set()
        gap = np.zeros(int(SAMPLE_RATE * SENTENCE_GAP_S), dtype=np.float32)
        parts = []
        for i, s in enumerate(split_sentences(text)):
            parts += [gap, self.sentence(s, chosen)] if i else [self.sentence(s, chosen)]
        return np.concatenate(parts) if parts else np.zeros(0, dtype=np.float32)

    def _guarded(self, text: str) -> np.ndarray:
        """Remake a sentence whose pitch drifted out of the child range (too high
        sounded like screaming, too low like an adult woman) or that ran away.
        Keeps the closest try."""
        limit = max_duration(text)
        best: tuple[float, np.ndarray] | None = None
        for attempt in range(MAX_TRIES):
            t0 = time.monotonic()
            audio = self._generate(text, limit)
            if self.cancel():
                return np.zeros(0, dtype=np.float32)
            seconds = audio.size / SAMPLE_RATE
            if seconds >= limit * 0.95:
                log.info("remaking (ran to %.1fs, limit %.1fs): %s", seconds, limit, text[:60])
                continue
            t1 = time.monotonic()
            f0 = median_pitch(audio, SAMPLE_RATE)
            log.info("voice: made %.2fs of audio in %.2fs, pitch %.0f Hz (checked in %.2fs): %s",
                     seconds, t1 - t0, f0, time.monotonic() - t1, text[:60])
            if PITCH_RANGE[0] <= f0 <= PITCH_RANGE[1]:
                return audio
            off = abs(f0 - PITCH_TARGET)
            if best is None or off < best[0]:
                best = (off, audio)
            log.info("remaking (%.0f Hz, outside %d-%d): %s", f0, *PITCH_RANGE, text[:60])
        if best is None:  # every try ran away: say nothing rather than babble
            log.warning("giving up on a sentence that kept running away: %s", text[:60])
            return np.zeros(0, dtype=np.float32)
        return best[1]

    def _generate(self, text: str, limit_s: float) -> np.ndarray:
        """A whole sentence. Made in chunks only so it can be cancelled between
        them: the joined chunks match one-pass audio (same length and pitch,
        0.996 correlated, checked 2026-12-06)."""
        parts = []
        for r in self.model.generate(
            text=text, ref_audio=self.ref_audio, ref_text=self.ref_text,
            lang_code=self.language, temperature=self.temperature,
            max_tokens=int(limit_s * TOKENS_PER_S), stream=True, streaming_interval=STREAM_INTERVAL_S,
        ):
            if self.cancel():
                break
            parts.append(np.array(r.audio, dtype=np.float32))
        return np.concatenate(parts) if parts else np.zeros(0, dtype=np.float32)
