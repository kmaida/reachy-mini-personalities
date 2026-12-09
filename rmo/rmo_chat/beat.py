"""Hear the beat of music playing in the room, so RMO can dance in time to it.

The listener hands over everything the mic hears (`heard`), and the last
WINDOW_S of it is kept in memory, never anywhere else: enough to find a beat in
at once when someone asks RMO to dance to a song that is already playing.

While RMO dances (`start` to `stop`), a thread looks at that window every
UPDATE_S:

    onsets   how sharply the sound rises, 100 times a second: the spectrum's
             rise from one moment to the next, in 24 bands. A drum hit, a
             strummed chord and a sung consonant are all rises
             The bass counts extra: it is what says which hits are the beat
    tempo    how far apart the beats are: the delay at which the rises
             repeat, and at two, three and four times it, and whose best
             grid of beats collects the most rise. Between a tempo and its
             half or double, the one nearer a walking pace wins
    phase    where the beats fall: the grid at that tempo that collects the
             most rise, the latest beats counting most

One look is a guess. Three in a row that agree are a beat (`locked`), and from
then on each look only nudges the tempo and the timing, so a drum fill or a
quiet bar doesn't throw RMO off. When the looks stop agreeing (the song ended,
or a new one began) the beat is lost (`lost_at`); the count runs on at the old
tempo while the looks go on, for the next beat.

To these sums a tempo and its half fit about equally, and which of the two a
look comes back with changes from look to look. So looks agree across that
(every beat of the slower one is a beat of the faster), and the beat is the
one the third look found. Of every two beats one is usually the stronger (a
bass drum on one and three; or the real beats of a slow song found at double
its tempo): those get the even counts, so that a dance that moves on every
other beat (dance.py, when the beat is fast) moves on those.

`at(t)` is the beat count at a moment: a whole number on each beat, halfway
between them at the half, running on smoothly between looks and across a
change of tempo. It counts the beats as the mic hears them. The dance asks for
the count a little ahead of now (dance.py's LEAD_S), because sound takes a
moment to arrive here and the head takes a moment to get anywhere.

Nothing here knows about the robot, so all of it runs in the tests, on
recordings and on made-up drum tracks with a made-up clock.
"""

from __future__ import annotations

import logging
import threading
import time

import numpy as np

log = logging.getLogger("rmo.beat")

RATE = 16000  # the listener's rate
WINDOW_S = 8.0  # how much sound a look takes in: eight beats of the slowest tempo
UPDATE_S = 0.5
NFFT, HOP = 512, 160  # 32 ms of sound every 10 ms
ENV_RATE = RATE / HOP
BANDS = 24
FLUX_LAG = 2  # a rise is measured over 20 ms
# A click's rise shows up this long before the middle of the frame it is
# found in: measured on made-up clicks (tests/test_beat.py keeps it true).
ONSET_SHIFT_S = 0.002

BPM_MIN, BPM_MAX = 62.0, 185.0
# Between a tempo and its half or double, the one nearer this wins.
PRIOR_BPM, PRIOR_OCTAVES = 100.0, 0.8
RELATIVES = (0.5, 1.0, 2.0)  # a tempo, its double and its half are one beat
RECENT_S = 3.0  # in finding the phase, a beat this long ago counts half
BASS_HZ = 200.0
BASS_WEIGHT = 2.0  # how much more the bass's rises count there
BASS_SHARE = 0.02  # unless the sound has next to no bass (a small speaker, a far room)

# How much of the rise repeats at the tempo, 0 to 1 (`strength`). Over 8
# seconds at a time, seven recordings of music with a steady beat measured
# 0.24 to 0.93 (a made-up band 0.7 to 0.9), and a man reading aloud 0.09 to 0.21.
STRONG = 0.30  # this, three looks in a row, is a beat
WEAK = 0.15  # under this the look says nothing
LOCK_LOOKS = 3
AGREE_TEMPO = 0.05  # looks agree when their tempos are this close (a share)
AGREE_BEATS = 0.18  # and their beats fall this close (a share of a beat)
NEAR = 0.10  # once locked, the tempo is looked for this close to the one RMO has
LOST_S = 3.0  # this long without a look that agrees, and the beat is lost
STRANGER_LOOKS, CLEARLY = 4, 0.1  # or this many looks that find another tempo, stronger by this much
TEMPO_GAIN, PHASE_GAIN = 0.3, 0.5  # how far one look moves the tempo and the timing
SLEW_S = 0.4  # a correction to the timing is spread over this long
# The last LEVEL_S of sound is down to this share of what the sound was when
# the beat was found: the music is off, whatever still seems to repeat in the
# window (the song's last bars, or RMO's own motors, in time).
GONE_LEVEL, LEVEL_S = 0.25, 1.5


def _band_edges() -> np.ndarray:
    """FFT bins grouped into BANDS bands, evenly spaced by pitch from 60 Hz up."""
    hz = np.geomspace(60.0, RATE / 2, BANDS + 1)
    edges = np.unique(np.round(hz / (RATE / NFFT)).astype(int))
    return edges


_EDGES = _band_edges()
_BASS_BANDS = int(np.searchsorted(_EDGES * (RATE / NFFT), BASS_HZ))
_HANN = np.hanning(NFFT).astype(np.float32)


def onsets(audio: np.ndarray) -> np.ndarray:
    """How sharply the sound rises, ENV_RATE times a second, around an
    average of 1. Sample i is about the moment (i * HOP + NFFT / 2) / RATE -
    ONSET_SHIFT_S into `audio`. The loudness of the whole doesn't matter: it
    is evened out first. The bass's rises (the bands under BASS_HZ) count
    BASS_WEIGHT times over: where a hi-hat or a guitar plays between the
    beats, the bass drum is what says which is the beat."""
    audio = audio / (float(np.sqrt(np.mean(audio * audio))) + 1e-9)
    frames = np.lib.stride_tricks.sliding_window_view(audio, NFFT)[::HOP] * _HANN
    spectrum = np.abs(np.fft.rfft(frames, axis=1))
    loud = np.log1p(np.add.reduceat(spectrum, _EDGES[:-1], axis=1))
    rise = np.maximum(0.0, loud[FLUX_LAG:] - loud[:-FLUX_LAG])
    whole, bass = rise.sum(axis=1), rise[:, :_BASS_BANDS].sum(axis=1)
    rises = whole / (whole.mean() + 1e-12)
    if bass.sum() > BASS_SHARE * whole.sum():
        rises = (rises + BASS_WEIGHT * bass / bass.mean()) / (1 + BASS_WEIGHT)
    # Spread over a few samples, so that a delay or a grid that is a little off still meets a rise.
    kernel = np.exp(-0.5 * (np.arange(-4, 5) / 1.5) ** 2)
    return np.concatenate([np.zeros(FLUX_LAG), np.convolve(rises, kernel / kernel.sum(), mode="same")])


def _grids(rises: np.ndarray, step: float, recent: bool = False) -> np.ndarray:
    """What each grid of beats `step` samples apart collects of the rises, on
    average a beat: one number for each place the last beat could be, from
    the end of `rises` back in half samples. With `recent`, the latest beats
    count most."""
    n = len(rises)
    back = np.arange(0.0, step, 0.5)
    beats = np.arange(int((n - 1 - step) / step))
    at = ((n - 1) - back[:, None] - beats[None, :] * step).ravel()
    weights = 0.5 ** (beats * step / ENV_RATE / RECENT_S) if recent else np.ones(len(beats))
    return np.interp(at, np.arange(n), rises).reshape(len(back), len(beats)) @ (weights / weights.sum())


def tempo(rises: np.ndarray, near: float | None = None) -> tuple[float, float]:
    """The beat's period in seconds, and its strength: the share of the rise
    that repeats at it, 0 to 1. With `near` (seconds), only periods within
    NEAR of that are looked at.

    Two things are asked of a period. The rises repeat at it, and at two,
    three and four times it (`repeats`): that is what the accents of a bar
    give the beat over one and a half of it. And its best grid collects more
    rise a beat than the others' (`pull`): every other beat of a grid one and
    a half times too wide, and of one half as wide, falls between two real
    ones, where less happens. Between a period and its half or double, the
    one nearer PRIOR_BPM wins."""
    n = len(rises)
    x = rises - rises.mean()
    spectrum = np.fft.rfft(x, 2 * n)
    acf = np.fft.irfft(spectrum * np.conj(spectrum))[:n]
    acf = acf / (acf[0] + 1e-12) * (n / (n - np.arange(n)))  # as if every delay had the whole window
    lo, hi = 60.0 / BPM_MAX, 60.0 / BPM_MIN
    if near is not None:
        lo, hi = max(lo, near * (1 - NEAR)), min(hi, near * (1 + NEAR))
    # Delays between samples too: at four times the delay, half a sample off is two samples off.
    steps = np.arange(lo * ENV_RATE, hi * ENV_RATE, 0.25)
    at = np.arange(n)
    repeats = sum(np.interp(k * steps, at, acf) for k in (1, 2, 3, 4)) / 4
    pull = np.interp(steps, steps[::2], [_grids(rises, step).max() for step in steps[::2]]) / (rises.mean() + 1e-12) - 1
    leaning = (np.maximum(repeats, 0.0) * np.maximum(pull, 0.0)
               * np.exp(-0.5 * (np.log2(60.0 * ENV_RATE / steps / PRIOR_BPM) / PRIOR_OCTAVES) ** 2))
    best = int(np.argmax(leaning))
    return steps[best] / ENV_RATE, float(max(0.0, min(1.0, repeats[best])))


def _peak(values: np.ndarray, i: int) -> float:
    """Where the peak near index i really is, between samples."""
    if 0 < i < len(values) - 1:
        a, b, c = values[i - 1], values[i], values[i + 1]
        if (bend := a - 2 * b + c) < 0:
            return i + 0.5 * (a - c) / bend
    return float(i)


def phase(rises: np.ndarray, period: float) -> float:
    """How long before the end of `rises` its last beat fell, in seconds, for
    beats `period` seconds apart (0 up to `period`)."""
    collected = _grids(rises, period * ENV_RATE, recent=True)
    best = int(np.argmax(collected))
    # The grids wrap: one period back is the same grid.
    around = np.array([collected[best - 1], collected[best], collected[(best + 1) % len(collected)]])
    return ((best + _peak(around, 1) - 1) * 0.5 / ENV_RATE) % period


def _wrap(beats: float) -> float:
    """A difference in beats, as the nearest way round: -0.5 up to 0.5."""
    return (beats + 0.5) % 1.0 - 0.5


class Beat:
    """The beat of the music the mic hears. Times are time.monotonic()."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._ring = np.zeros(int(WINDOW_S * RATE), dtype=np.float32)
        self._filled = 0  # samples of the ring that are real sound
        self._end: float | None = None  # when the newest sample arrived
        self._hold_until = 0.0  # RMO's own voice is in the sound until then: no looks
        self.locked = False
        self.period = 0.0  # seconds a beat; 0 until a beat has been found
        self._b0, self._t0, self._slew = 0.0, 0.0, 0.0  # the count at _t0, and a correction being spread
        self._agreed = 0  # looks in a row that agreed, before the lock
        self._guess: tuple[float, float] | None = None  # the last look's period, and a beat of it
        self._agreed_at = 0.0  # when a look last agreed with the lock
        self._strangers = 0  # looks in a row that found another tempo altogether, and stronger
        self.found_at: float | None = None  # when the beat was last found
        self.lost_at: float | None = None  # when it was lost, if it is
        self.deaf_s = 0.0  # how long, since `start`, RMO's own voice has kept it from looking
        self._level = 0.0  # how loud the sound was when the beat was found
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()

    # -- sound in ------------------------------------------------------------

    def heard(self, chunk: np.ndarray, now: float, echoing: bool = False) -> None:
        """Take in the mic's next chunk (mono float32 at RATE), which arrived
        at `now`. `echoing`: RMO's own voice is in the air."""
        n = len(chunk)
        if n == 0:
            return
        with self._lock:
            if n >= len(self._ring):
                self._ring[:] = chunk[-len(self._ring):]
            else:
                self._ring[:-n] = self._ring[n:]
                self._ring[-n:] = chunk
            self._filled = min(len(self._ring), self._filled + n)
            # Chunks arrive in bursts. The sound itself runs evenly, so its
            # clock is counted in samples and only eased toward the arrivals.
            expected = None if self._end is None else self._end + n / RATE
            if expected is None or abs(now - expected) > 0.5:
                self._end, self._filled = now, min(self._filled, n)  # a gap: what came before isn't continuous
            else:
                self._end = expected + 0.02 * (now - expected)
            if echoing:
                self._hold_until = now + 1.0

    # -- the count -----------------------------------------------------------

    def at(self, t: float) -> float | None:
        """The beat count at `t`: whole on a beat. None until a beat has been
        found. It goes on counting after the beat is lost."""
        with self._lock:
            return self._count(t) if self.period else None

    @property
    def bpm(self) -> float:
        return 60.0 / self.period if self.period else 0.0

    # -- looking -------------------------------------------------------------

    def start(self) -> None:
        """Begin looking for a beat, from nothing."""
        self.stop()
        with self._lock:
            self.locked, self.period, self._agreed, self._guess, self._strangers = False, 0.0, 0, None, 0
            self.found_at = self.lost_at = None
            self.deaf_s = 0.0
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, args=(self._stop,), name="rmo-beat", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None and self._thread is not threading.current_thread():
            self._thread.join(timeout=2)
        self._thread = None

    def _run(self, stop: threading.Event) -> None:
        while not stop.wait(UPDATE_S):
            try:
                self.look(time.monotonic())
            except Exception:  # dancing is decoration: never let it take the app down
                log.exception("a look for the beat failed")

    def look(self, now: float) -> None:
        """One look at the last WINDOW_S of sound. (The thread calls this
        every UPDATE_S; the tests call it themselves.)"""
        with self._lock:
            if now < self._hold_until:
                # RMO talking isn't the music stopping, and isn't time spent listening for it either.
                self._agreed_at = now
                self.deaf_s += UPDATE_S
                if self.lost_at is not None:
                    self.lost_at += UPDATE_S
                return
            if self._end is None or self._filled < len(self._ring):  # half a window of talk can pass for a beat
                return
            audio, end = self._ring[-self._filled:].copy(), self._end
        level = float(np.sqrt(np.mean(audio * audio)))
        latest = audio[-int(LEVEL_S * RATE):]
        rises = onsets(audio)
        period, strength = tempo(rises)
        if self.locked:
            # A tempo that is no relative of the one RMO has, and plainly stronger: a new song, if it stays.
            ratio = period / self.period
            stranger = all(abs(ratio / r - 1) > NEAR for r in RELATIVES)
            period, near = tempo(rises, self.period)
            self._strangers = self._strangers + 1 if stranger and strength > max(STRONG, near + CLEARLY) else 0
            strength = 0.0 if float(np.sqrt(np.mean(latest * latest))) < GONE_LEVEL * self._level else near
        # When the last beat arrived: the end of the sound, less the half frame after the last
        # onset sample, less how far before that sample the beat fell.
        last = end - (len(audio) - ((len(rises) - 1) * HOP + NFFT / 2)) / RATE - ONSET_SHIFT_S
        beat = last - phase(rises, period)
        with self._lock:
            if self.locked:
                self._follow(now, period, beat, strength)
            else:
                # (And the last of the stronger beats: the grid of every other beat that collects more.)
                self._seek(now, period, beat, last - phase(rises, 2 * period), strength, level)

    def _seek(self, now: float, period: float, beat: float, stronger: float, strength: float, level: float) -> None:
        """Not locked: count the looks that agree with the one before, a
        tempo and its half or double being the same beat. `stronger` is a
        beat of the stronger half of the beats."""
        agrees = False
        if self._guess is not None and strength >= STRONG:
            was, was_beat = self._guess
            agrees = (min(abs(period / was / r - 1) for r in RELATIVES) < AGREE_TEMPO
                      and abs(_wrap((beat - was_beat) / min(period, was))) < AGREE_BEATS)
        self._agreed = self._agreed + 1 if agrees else int(strength >= STRONG)
        self._guess = (period, beat) if strength >= STRONG else None
        if self._agreed < LOCK_LOOKS:
            return
        # The count carries on from where it was (after a lost beat), moved to the nearest beat,
        # and by one more if that leaves the stronger beats on the odd counts.
        count = self._count(now) if self.period else 0.0
        self.period, self._t0, self._slew = period, now, 0.0
        self._b0 = count + _wrap((now - beat) / period - count)
        if round(self._count(stronger)) % 2:
            self._b0 += 1
        self.locked, self.found_at, self.lost_at, self._agreed_at, self._level = True, now, None, now, level
        log.info("found a beat: %.0f a minute (strength %.2f)", 60.0 / period, strength)

    def _follow(self, now: float, period: float, beat: float, strength: float) -> None:
        """Locked: a look that agrees nudges the tempo and the timing."""
        off = _wrap(-self._count(beat))  # how far the count is behind the beat it just heard
        if strength >= WEAK and abs(off) < 2 * AGREE_BEATS:
            count = self._count(now)
            self.period += TEMPO_GAIN * (period - self.period)
            self._b0, self._t0, self._slew = count, now, PHASE_GAIN * off
            self._agreed_at = now
        elif now - self._agreed_at > LOST_S:
            self._lose(now, strength)
            return
        if self._strangers >= STRANGER_LOOKS:
            self._lose(now, strength)

    def _lose(self, now: float, strength: float) -> None:
        self.locked, self.lost_at, self._agreed, self._guess, self._strangers = False, now, 0, None, 0
        log.info("lost the beat (strength %.2f)", strength)

    def _count(self, t: float) -> float:
        since = t - self._t0
        return self._b0 + since / self.period + self._slew * max(0.0, min(1.0, since / SLEW_S))
