"""Checks for hearing the beat that need no robot and no mic: `.venv/bin/python -m unittest discover tests`.

  - a rise in the sound is found where it is
  - the tempo of a made-up band is found in five styles (or its half or double), and its beats to within a
    few hundredths of a second, as the sound streams in: also with someone talking over it, in noise, and
    when the sound arrives late and in lumps
  - talking, noise and silence are no beat
  - of every two beats, the stronger get the even counts
  - a song that ends is noticed, and the next song's beat is found
  - RMO's own voice in the air neither loses the beat nor moves it, and isn't counted as time spent listening

The band is made here from numpy alone (drums, a bass, chords), so where its beats are is known exactly. The
clock is a made-up one: the sound's own.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rmo_chat import beat as B  # noqa: E402
from rmo_chat.beat import RATE, STRONG, Beat, onsets  # noqa: E402


def _fade(n: int, seconds: float) -> np.ndarray:
    return np.exp(-np.arange(n) / (seconds * RATE))


def _kick() -> np.ndarray:
    t = np.arange(int(0.22 * RATE)) / RATE
    return np.sin(2 * np.pi * (50 * t + 2.1 * (1 - np.exp(-t / 0.03)))) * _fade(len(t), 0.07) * 0.9


def _snare(rng) -> np.ndarray:
    t = np.arange(int(0.18 * RATE)) / RATE
    return (0.35 * np.diff(rng.normal(0, 1, len(t) + 1)) + 0.4 * np.sin(2 * np.pi * 190 * t)) * _fade(len(t), 0.05) * 0.6


def _hat(rng, open_: bool = False) -> np.ndarray:
    n = int((0.25 if open_ else 0.05) * RATE)
    return np.diff(np.diff(rng.normal(0, 1, n + 2))) * _fade(n, 0.08 if open_ else 0.012) * 0.12


def _note(hz: float, seconds: float, bass: bool = True) -> np.ndarray:
    t = np.arange(int(seconds * RATE)) / RATE
    if bass:
        return ((np.sin(2 * np.pi * hz * t) + 0.4 * np.sin(4 * np.pi * hz * t)) * np.minimum(1, t / 0.01)
                * _fade(len(t), seconds * 0.6) * 0.35)
    wave = sum(np.sin(2 * np.pi * hz * k * t) / k for k in (1, 2, 3, 4))
    return wave * np.minimum(1, t / 0.02) * np.minimum(1, (seconds - t) / 0.05) * 0.06


def band(style: str, bpm: float, seconds: float, seed: int = 0) -> tuple[np.ndarray, np.ndarray]:
    """A band playing `style` at `bpm`, and when each of its beats falls
    (seconds in). The players keep time to within a few thousandths."""
    rng = np.random.default_rng(seed)
    y = rng.normal(0, 0.002, int(seconds * RATE))
    beat = 60.0 / bpm
    beats = np.arange(0.4, seconds - 0.5, beat)

    def put(sound: np.ndarray, at: float, gain: float = 1.0) -> None:
        i = int(round((at + rng.normal(0, 0.006)) * RATE))
        if 0 <= i < len(y) - len(sound):
            y[i:i + len(sound)] += sound * gain * rng.uniform(0.85, 1.0)

    def chord(root: float, at: float, seconds: float, gain: float = 1.0) -> None:
        for third in (2, 2.5, 3):
            put(_note(root * third, seconds, bass=False), at, gain)

    for n, t in enumerate(beats):
        bar, b = divmod(n, 4)
        root = (55.0, 73.4, 82.4, 65.4)[bar % 4]
        if b == 0 and style != "waltz":
            chord(root, t, beat * 4 - 0.05)
        if style == "rock":  # bass drum on one and three, snare on two and four, hi-hat in eighths
            if b in (0, 2):
                put(_kick(), t)
            if b in (1, 3):
                put(_snare(rng), t)
            put(_hat(rng), t)
            put(_hat(rng), t + beat / 2, 0.7)
            put(_note(root, beat * 0.9), t)
        elif style == "house":  # bass drum on every beat; an open hi-hat and the bass between the beats
            put(_kick(), t)
            if b in (1, 3):
                put(_snare(rng), t, 0.6)
            put(_hat(rng, open_=True), t + beat / 2, 1.3)
            put(_note(root, beat * 0.4), t + beat / 2)
        elif style == "swing":  # a ride cymbal's ding, ding-a-ding, and a walking bass
            put(_hat(rng), t, 1.2)
            if b in (1, 3):
                put(_hat(rng), t + beat * 2 / 3)
                put(_hat(rng, open_=True), t, 0.5)
            put(_note(root * (1, 1.25, 1.5, 1.33)[b], beat * 0.9), t)
        elif style == "reggae":  # one drum hit a bar, on three, and the guitar between the beats
            if b == 2:
                put(_kick(), t)
                put(_snare(rng), t, 0.7)
            chord(root, t + beat / 2, beat * 0.25, 3.0)
            put(_hat(rng), t)
            put(_hat(rng), t + beat / 2)
            if b in (0, 3):
                put(_note(root, beat * 0.9), t)
        elif style == "waltz":  # oom, pah, pah
            if n % 3 == 0:
                put(_kick(), t)
                put(_note(root, beat * 2.5), t)
            else:
                chord(root, t, beat * 0.5, 2.5)
    return (y / np.max(np.abs(y)) * 0.5).astype(np.float32), beats


def clicks(bpm: float, seconds: float) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(1)
    y = rng.normal(0, 0.01, int(seconds * RATE)).astype(np.float32)
    beats = np.arange(0.37, seconds - 0.1, 60.0 / bpm)
    burst = (rng.normal(0, 1, 400) * _fade(400, 60 / RATE)).astype(np.float32)
    for t in beats:
        i = int(round(t * RATE))
        y[i:i + 400] += burst[: len(y[i:i + 400])]
    return y, beats


def talking(seconds: float, seed: int = 0) -> np.ndarray:
    """Something like talk: bursts of sound of uneven length, unevenly apart, in phrases with pauses."""
    rng = np.random.default_rng(seed)
    y = rng.normal(0, 0.002, int(seconds * RATE))
    t = 0.3
    while t < seconds - 0.5:
        n = int(rng.uniform(0.08, 0.3) * RATE)
        i = int(t * RATE)
        tone = np.sin(2 * np.pi * rng.uniform(110, 240) * np.arange(n) / RATE) * rng.uniform(0.2, 1.0)
        y[i:i + n] += ((tone + 0.3 * rng.normal(0, 1, n)) * np.hanning(n))[: len(y[i:i + n])]
        t += n / RATE + (rng.uniform(0.02, 0.25) if rng.random() < 0.85 else rng.uniform(0.4, 1.2))
    return (y / np.max(np.abs(y)) * 0.5).astype(np.float32)


class Heard:
    """A sound streamed through a `Beat` the way the mic's would be, with a
    look every UPDATE_S. Times are seconds into the sound."""

    T0 = 100.0

    def __init__(self, sound: np.ndarray, beats: np.ndarray = np.zeros(0), chunk_s: float = 0.05, late_s: float = 0.0,
                 echoing: tuple[float, float] = (0.0, 0.0)):
        """`late_s`: each chunk arrives up to this late. `echoing`: from when
        to when RMO's own voice is in the air."""
        rng = np.random.default_rng(2)
        self.beat = Beat()
        self.states: list[tuple[float, bool, float]] = []  # after each look: when, locked, and the tempo a minute
        self.off: list[float] = []  # for each real beat once locked: how far from a whole count (or half) the count was
        n, look_at = int(chunk_s * RATE), B.UPDATE_S
        for i in range(0, len(sound) - n, n):
            now = (i + n) / RATE
            self.beat.heard(sound[i:i + n], self.T0 + now + rng.uniform(0, late_s),
                            echoing[0] <= now < echoing[1])
            for t in beats[(beats > now - chunk_s) & (beats <= now)]:
                if self.beat.locked:
                    count = self.beat.at(self.T0 + t)
                    self.off.append((count, self.beat.period))
            if now >= look_at:
                self.beat.look(self.T0 + now)
                look_at += B.UPDATE_S
                self.states.append((now, self.beat.locked, self.beat.bpm))

    @property
    def locked_at(self) -> float | None:
        return next((t for t, locked, _ in self.states if locked), None)

    @property
    def bpm(self) -> float:
        return float(np.median([bpm for _, locked, bpm in self.states if locked]))

    def late_ms(self, true_bpm: float) -> np.ndarray:
        """How late the count was at each real beat, in milliseconds (a
        count that is late hasn't reached the whole number yet). Where the
        count runs at half the real tempo, a real beat falls on a whole count
        or halfway between two."""
        per = 2 if self.bpm < true_bpm * 0.75 else 1
        return np.array([-B._wrap(count * per) / per * period * 1000 for count, period in self.off])


class Rises(unittest.TestCase):
    def test_a_click_is_found_where_it_is(self):
        sound, beats = clicks(60, 8)
        rises = onsets(sound)
        for t in beats[1:-1]:
            near = slice(int((t - 0.1) * B.ENV_RATE), int((t + 0.1) * B.ENV_RATE))
            found = (near.start + int(np.argmax(rises[near]))) * B.HOP / RATE + B.NFFT / 2 / RATE - B.ONSET_SHIFT_S
            self.assertAlmostEqual(found, t, delta=0.012)


class NotMusic(unittest.TestCase):
    def test_talking_noise_and_silence_are_no_beat(self):
        rng = np.random.default_rng(3)
        sounds = {"nothing at all": np.zeros(20 * RATE), "a quiet room": rng.normal(0, 0.001, 20 * RATE),
                  "noise": rng.normal(0, 0.1, 20 * RATE)}
        sounds |= {f"talking {seed}": talking(25, seed) for seed in range(3)}
        for name, sound in sounds.items():
            with self.subTest(name), np.errstate(divide="raise", invalid="raise"):
                self.assertIsNone(Heard(sound.astype(np.float32)).locked_at)


class Following(unittest.TestCase):
    def on_the_beat(self, heard: Heard, bpm: float, within_ms: float = 25.0, lock_by: float = 11.0) -> None:
        """The beat was found soon, at the right tempo or half or double it,
        and the count was whole at nearly every real beat."""
        self.assertIsNotNone(heard.locked_at)
        self.assertLessEqual(heard.locked_at, lock_by)
        ratio = heard.bpm / bpm
        self.assertLess(min(abs(ratio / r - 1) for r in (0.5, 1.0, 2.0)), 0.02, f"tempo found: {heard.bpm:.1f}")
        late = heard.late_ms(bpm)
        self.assertLess(abs(np.median(late)), within_ms, f"median {np.median(late):+.0f} ms")
        self.assertGreater(np.mean(np.abs(late) < 60), 0.9)

    def test_clicks(self):
        for bpm in (70, 120, 174):
            with self.subTest(bpm):
                self.on_the_beat(Heard(*clicks(bpm, 20)), bpm, within_ms=12)

    def test_a_band_in_five_styles(self):
        for style, bpm in (("rock", 72), ("rock", 124), ("rock", 168), ("house", 126), ("swing", 132), ("reggae", 90),
                           ("waltz", 90)):
            with self.subTest(f"{style} {bpm}"):
                self.on_the_beat(Heard(*band(style, bpm, 22, seed=bpm)), bpm)

    def test_through_what_a_room_adds(self):
        sound, beats = band("rock", 124, 22, seed=5)
        rng = np.random.default_rng(4)
        talk = talking(22, seed=9)
        for name, heard in (
            ("someone talking as loudly", Heard(sound + talk / np.std(talk) * np.std(sound), beats)),
            ("noise, and very quiet", Heard(((sound + rng.normal(0, 0.15, len(sound))) * 0.003).astype(np.float32), beats)),
            ("in lumps of a fifth of a second", Heard(sound, beats, chunk_s=0.2)),
        ):
            with self.subTest(name):
                self.on_the_beat(heard, 124)
        # Sound that arrives up to 60 ms late is, on average, 30 ms late, and so is the count.
        late = Heard(sound, beats, chunk_s=0.02, late_s=0.06)
        self.on_the_beat(late, 124, within_ms=50)
        self.assertGreater(np.median(late.late_ms(124)), 10)

    def test_the_stronger_beats_get_the_even_counts(self):
        # Three looks agree on beats half a second apart, the last at 9.9, 10.4 and 10.9 seconds. The second
        # look comes back with the half tempo, which is the same beat. The stronger beats are the ones at
        # 9.4, 10.4, ...: a dance on every other beat moves on those.
        for stronger in (10.4, 9.9):
            beat = Beat()
            beat._seek(10.0, 0.5, 9.9, stronger, 0.5, 1.0)
            beat._seek(10.5, 1.0, 10.4, stronger, 0.5, 1.0)
            self.assertFalse(beat.locked)
            beat._seek(11.0, 0.5, 10.9, stronger + 1.0, 0.5, 1.0)
            self.assertTrue(beat.locked)
            self.assertAlmostEqual(beat.at(10.9) % 1, 0.0, places=6)
            self.assertEqual(round(beat.at(stronger)) % 2, 0)
            self.assertEqual(round(beat.at(stronger + 0.5)) % 2, 1)

    def test_a_song_ends_and_another_begins(self):
        first, _ = band("rock", 110, 20, seed=1)
        second, _ = band("house", 128, 18, seed=2)
        quiet = np.random.default_rng(5).normal(0, 0.002, 6 * RATE).astype(np.float32)
        heard = Heard(np.concatenate([first, quiet, second]))
        tempo_at = {round(t * 2) / 2: (locked, bpm) for t, locked, bpm in heard.states}
        self.assertTrue(tempo_at[19.0][0])
        self.assertAlmostEqual(tempo_at[19.0][1], 110, delta=2)
        self.assertFalse(tempo_at[25.5][0])  # five seconds after the last note
        self.assertTrue(tempo_at[37.0][0])  # eleven seconds into the next song
        self.assertAlmostEqual(tempo_at[37.0][1], 128, delta=3)
        self.assertGreater(heard.beat.found_at, Heard.T0 + 26)

    def test_rmos_own_voice_is_not_the_music_stopping(self):
        sound, beats = band("rock", 120, 24, seed=7)
        said = sound.copy()
        said[12 * RATE:17 * RATE] = talking(5, seed=3) * 2  # RMO talks from 12 to 17 seconds, and that is all the mic gets
        heard = Heard(said, beats, echoing=(12.0, 17.0))
        self.assertTrue(all(locked for t, locked, _ in heard.states if t > 10))
        self.assertLess(np.max(np.abs(heard.late_ms(120))), 60)
        self.assertAlmostEqual(heard.beat.deaf_s, 5.0 + 1.0, delta=0.5)  # while it talked, and a second after


if __name__ == "__main__":
    unittest.main()
