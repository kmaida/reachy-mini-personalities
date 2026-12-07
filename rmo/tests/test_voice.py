"""The first sentence of a reply (`RMOVoice.stream`), with a made-up voice model.

No model and no robot. The made-up model hands out chunks of 0.32 s; a chunk
is silence (zeros) or sound (a steady 0.5), and the pitch the guard reads is
whatever the test says.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import rmo_tts  # noqa: E402
from rmo_tts import (LEAD_IN_S, MAX_TRIES, MIN_QUEUED_S, SAMPLE_RATE, STREAM_INTERVAL_S, RMOVoice,  # noqa: E402
                     first_sound)

CHUNK = int(SAMPLE_RATE * STREAM_INTERVAL_S)
LEAD_IN = int(SAMPLE_RATE * LEAD_IN_S)
SOUND, QUIET = np.full(CHUNK, 0.5, dtype=np.float32), np.zeros(CHUNK, dtype=np.float32)


def starting_after(seconds: float, chunks: int = 10) -> list[np.ndarray]:
    """A made sentence of `chunks` chunks: silence for `seconds`, then sound."""
    audio = np.full(chunks * CHUNK, 0.5, dtype=np.float32)
    audio[:int(seconds * SAMPLE_RATE)] = 0.0
    return list(audio.reshape(chunks, CHUNK))


class _Model:
    """Hands out the tries it was given, one per call, a chunk at a time."""

    def __init__(self, tries: list[list[np.ndarray]]):
        self.tries, self.made = tries, 0

    def generate(self, **kwargs):
        chunks = self.tries[self.made]
        self.made += 1
        for chunk in chunks:
            yield mock.Mock(audio=chunk)


class FirstSentence(unittest.TestCase):
    def say(self, *tries: list[np.ndarray], pitches: list[float] = (250,)) -> np.ndarray:
        """What is played of the first try the pitch guard lets through."""
        voice = RMOVoice.__new__(RMOVoice)  # without loading the model
        voice.model = self.model = _Model(list(tries))
        voice.ref_audio = voice.ref_text = None
        voice.temperature, voice.language, voice.accent, voice.robot_fx = 0.6, "korean", "lr", 0.0
        voice.cancel = lambda: False
        self.read: list[int] = []  # how much audio the pitch guard was given, each time
        readings = iter(pitches)

        def pitch(audio, sr):
            self.read.append(audio.size)
            return next(readings)

        with mock.patch.object(rmo_tts, "median_pitch", pitch):
            return np.concatenate(list(voice.stream("Armo knows this one, yes, yes!")))

    def test_the_silence_before_the_first_sound_is_not_played(self):
        played = self.say(starting_after(0.34))
        cut = int(0.34 * SAMPLE_RATE) - LEAD_IN
        self.assertEqual(played.size, 10 * CHUNK - cut)
        self.assertTrue((played[:LEAD_IN] == 0).all())  # a short lead-in is kept
        self.assertTrue((played[LEAD_IN:] == 0.5).all())  # and every bit of the sound

    def test_a_sentence_that_starts_at_once_is_played_whole(self):
        self.assertEqual(self.say(starting_after(0.0)).size, 10 * CHUNK)
        self.assertEqual(self.say(starting_after(LEAD_IN_S)).size, 10 * CHUNK)  # no more silence than the lead-in

    def test_the_pitch_guard_still_reads_the_slice_as_it_was_made(self):
        self.say(starting_after(0.34))
        self.assertEqual(self.read, [4 * CHUNK])

    def test_only_the_start_is_trimmed(self):
        pause = starting_after(0.34)
        pause[6] = QUIET.copy()  # a pause later in the sentence
        played = self.say(pause)
        self.assertEqual(played.size, 10 * CHUNK - (int(0.34 * SAMPLE_RATE) - LEAD_IN))
        self.assertEqual(int((played == 0).sum()), LEAD_IN + CHUNK)

    def test_a_slice_with_no_sound_in_it_is_played_as_it_is(self):
        self.assertEqual(self.say([QUIET.copy()] * 4 + [SOUND.copy()] * 6).size, 10 * CHUNK)

    def test_faint_noise_before_the_first_sound_counts_as_silence(self):
        noisy = starting_after(0.34)
        noisy[0][:] = 0.5 * 10 ** (-60 / 20)  # 60 dB under the sound: the level of the model's own silence
        self.assertEqual(self.say(noisy).size, 10 * CHUNK - (int(0.34 * SAMPLE_RATE) - LEAD_IN))

    def test_a_soft_start_is_not_cut(self):
        for under in (30, 45):  # dB under the loudest part: the soft start of a word, not silence
            soft = starting_after(0.34)
            soft[0][:] = 0.5 * 10 ** (-under / 20)
            with self.subTest(under):
                self.assertEqual(self.say(soft).size, 10 * CHUNK)

    def test_enough_stays_queued_when_the_first_sound_comes_late(self):
        played = self.say(starting_after(1.10))  # 0.18 s of sound in the first slice
        self.assertEqual(played.size, 10 * CHUNK - (4 * CHUNK - int(MIN_QUEUED_S * SAMPLE_RATE)))
        self.assertEqual(int((played == 0).sum()), int(1.10 * SAMPLE_RATE) - (4 * CHUNK - int(MIN_QUEUED_S * SAMPLE_RATE)))

    def test_a_remade_sentence_is_trimmed_by_its_own_silence(self):
        played = self.say(starting_after(0.10), starting_after(0.50), pitches=[400, 250])
        self.assertEqual(self.model.made, 2)
        self.assertEqual(played.size, 10 * CHUNK - (int(0.50 * SAMPLE_RATE) - LEAD_IN))

    def test_the_last_try_is_trimmed_too(self):
        played = self.say(*[starting_after(0.34)] * MAX_TRIES, pitches=[400] * MAX_TRIES)
        self.assertEqual(played.size, 10 * CHUNK - (int(0.34 * SAMPLE_RATE) - LEAD_IN))


class FirstSound(unittest.TestCase):
    def test_where_the_sound_starts(self):
        audio = np.concatenate(starting_after(0.34))
        self.assertAlmostEqual(first_sound(audio, SAMPLE_RATE), 0.34, places=2)
        self.assertEqual(first_sound(np.zeros(SAMPLE_RATE, dtype=np.float32), SAMPLE_RATE), 0.0)
        self.assertEqual(first_sound(np.zeros(0, dtype=np.float32), SAMPLE_RATE), 0.0)


if __name__ == "__main__":
    unittest.main()
