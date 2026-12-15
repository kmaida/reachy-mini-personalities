"""A sentence of a reply (`RMOVoice.say`), with a made-up voice model.

No model and no robot. The made-up model hands out chunks of 0.32 s; a chunk
is silence (zeros) or sound (a steady 0.5), the pitch the guard reads is
whatever the test says, and the speaker has as long left to play as the test
says.
"""

from __future__ import annotations

import math
import sys
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import rmo_tts  # noqa: E402
from rmo_tts import (LEAD_IN_S, MAX_TRIES, MIN_QUEUED_S, SAMPLE_RATE, SHORT_CHARS, START_AHEAD_S,  # noqa: E402
                     STREAM_INTERVAL_S, RMOVoice, first_sound, max_duration)

CHUNK = int(SAMPLE_RATE * STREAM_INTERVAL_S)
LEAD_IN = int(SAMPLE_RATE * LEAD_IN_S)
SOUND, QUIET = np.full(CHUNK, 0.5, dtype=np.float32), np.zeros(CHUNK, dtype=np.float32)
LONG, SHORT = "Armo knows this one, yes, yes!", "Yes, yes, yes!"
assert len(SHORT) <= SHORT_CHARS < len(LONG)
SILENT = lambda: 0.0  # noqa: E731  the speaker has run out: someone is waiting


def starting_after(seconds: float, chunks: int = 10) -> list[np.ndarray]:
    """A made sentence of `chunks` chunks: silence for `seconds`, then sound."""
    audio = np.full(chunks * CHUNK, 0.5, dtype=np.float32)
    audio[:int(seconds * SAMPLE_RATE)] = 0.0
    return list(audio.reshape(chunks, CHUNK))


class _Model:
    """Hands out the tries it was given, one per call, a chunk at a time."""

    def __init__(self, tries: list[list[np.ndarray]]):
        self.tries, self.made, self.handed = tries, 0, 0

    def generate(self, **kwargs):
        chunks = self.tries[self.made]
        self.made += 1
        for chunk in chunks:
            self.handed += 1  # chunks handed out, over every try
            yield mock.Mock(audio=chunk)


class _Case(unittest.TestCase):
    def voice(self, *tries: list[np.ndarray]) -> RMOVoice:
        voice = RMOVoice.__new__(RMOVoice)  # without loading the model
        voice.model = self.model = _Model(list(tries))
        voice.ref_audio = voice.ref_text = None
        voice.temperature, voice.language, voice.accent, voice.robot_fx = 0.6, "korean", "lr", 0.0
        voice.cancel = lambda: False
        self.noted: list[int] = []  # the sentences whose pitch went to the log only
        voice._note_pitch = lambda audio, spoken, takes: self.noted.append(audio.size)
        return voice

    def say(self, *tries: list[np.ndarray], text: str = LONG, pitches=(250,), quiet_in=SILENT) -> list[np.ndarray]:
        """The pieces queued on the speaker, in order. `self.handed` is how
        many chunks had been made when each was queued, and `self.read` how
        much audio the pitch guard was given, each time it was asked."""
        voice = self.voice(*tries)
        self.read: list[int] = []
        self.handed: list[int] = []
        readings = iter(pitches)

        def pitch(audio, sr):
            self.read.append(audio.size)
            return next(readings)

        pieces = []
        with mock.patch.object(rmo_tts, "median_pitch", pitch), mock.patch.object(rmo_tts.threading, "Thread", _Now):
            for piece in voice.say(text, quiet_in=quiet_in):
                pieces.append(piece)
                self.handed.append(self.model.handed)
        return pieces

    def played(self, *tries, **kwargs) -> np.ndarray:
        pieces = self.say(*tries, **kwargs)
        return np.concatenate(pieces) if pieces else np.zeros(0, dtype=np.float32)


class _Now:
    """A thread that runs at once, so a test sees what it did."""

    def __init__(self, target, args=(), daemon=None):
        self.run = lambda: target(*args)

    def start(self) -> None:
        self.run()


class ALongSentenceWithTheSpeakerSilent(_Case):
    """The first sentence of a reply: it plays while it is being made."""

    def test_it_starts_as_soon_as_enough_is_ready_to_play(self):
        self.say(starting_after(0.0))
        self.assertEqual(self.handed[0], math.ceil(MIN_QUEUED_S / STREAM_INTERVAL_S))  # two chunks, not the whole sentence
        self.assertEqual(self.handed[1:], list(range(3, 11)))  # and the rest a chunk at a time

    def test_its_pitch_is_not_judged_before_it_plays(self):
        self.played(starting_after(0.0), pitches=[400])
        self.assertEqual(self.model.made, 1)  # a high reading remakes nothing
        self.assertEqual(self.read, [])
        self.assertEqual(self.noted, [10 * CHUNK])  # its pitch goes to the log, once it has all been made

    def test_the_silence_before_the_first_sound_is_not_played(self):
        played = self.played(starting_after(0.34))
        cut = int(0.34 * SAMPLE_RATE) - LEAD_IN
        self.assertEqual(played.size, 10 * CHUNK - cut)
        self.assertTrue((played[:LEAD_IN] == 0).all())  # a short lead-in is kept
        self.assertTrue((played[LEAD_IN:] == 0.5).all())  # and every bit of the sound

    def test_fast_generation_saves_one_chunk_without_changing_the_onset(self):
        for delay, expected, fallback in [(0.0, 2, 2), (0.34, 2, 3), (0.50, 3, 4)]:
            chunks = starting_after(delay)
            with mock.patch.object(rmo_tts, "time") as clock:
                clock.monotonic.side_effect = [0., .21, .335, .46, .585]
                fast = self.played(chunks)
                self.assertEqual(self.handed[0], expected)
                self.assertEqual(self.noted, [10 * CHUNK])
            with mock.patch.object(rmo_tts, "time") as clock:
                clock.monotonic.side_effect = [0., .30, .43, .56, .69, .82]
                slow = self.played(chunks)
                self.assertEqual(self.handed[0], fallback)
            np.testing.assert_array_equal(fast, slow)

    def test_one_stall_or_an_incomplete_chunk_keeps_the_normal_wait(self):
        for times, partial in [([0., .18, .37, .49, .61, .73], False),
                               ([0., .18, .30, .42, .54, .66], True)]:
            chunks = starting_after(.50)
            if partial:
                chunks[0] = chunks[0][:-1]
            with mock.patch.object(rmo_tts, "time") as clock:
                clock.monotonic.side_effect = times
                self.say(chunks)
                self.assertEqual(self.handed[0], 4)

    @mock.patch.object(rmo_tts, "time", mock.Mock(monotonic=lambda: 0.0))
    def test_silence_at_the_start_makes_it_wait_for_enough_sound(self):
        self.say(starting_after(0.34))
        self.assertEqual(self.handed[0], 3)  # 0.96 s made is 0.66 s to play; 0.64 s made was 0.34 s
        pieces = self.say(starting_after(0.50))
        self.assertEqual(self.handed[0], 4)  # 1.28 s made is 0.82 s to play; 0.96 s made was 0.50 s
        self.assertGreaterEqual(pieces[0].size, int(MIN_QUEUED_S * SAMPLE_RATE))

    def test_silence_with_no_sound_after_it_yet_is_played_as_it_is(self):
        # Nothing made so far says where the silence ends: 0.64 s of it starts playing.
        self.assertEqual(self.played(starting_after(1.10)).size, 10 * CHUNK)
        self.assertEqual(self.handed[0], 2)

    def test_a_sentence_that_starts_at_once_is_played_whole(self):
        self.assertEqual(self.played(starting_after(0.0)).size, 10 * CHUNK)
        self.assertEqual(self.played(starting_after(LEAD_IN_S)).size, 10 * CHUNK)  # no more silence than the lead-in

    def test_only_the_start_is_trimmed(self):
        pause = starting_after(0.34)
        pause[6] = QUIET.copy()  # a pause later in the sentence
        played = self.played(pause)
        self.assertEqual(played.size, 10 * CHUNK - (int(0.34 * SAMPLE_RATE) - LEAD_IN))
        self.assertEqual(int((played == 0).sum()), LEAD_IN + CHUNK)

    def test_faint_noise_before_the_first_sound_counts_as_silence(self):
        noisy = starting_after(0.34)
        noisy[0][:] = 0.5 * 10 ** (-60 / 20)  # 60 dB under the sound: the level of the model's own silence
        self.assertEqual(self.played(noisy).size, 10 * CHUNK - (int(0.34 * SAMPLE_RATE) - LEAD_IN))

    def test_a_soft_start_is_not_cut(self):
        for under in (30, 45):  # dB under the loudest part: the soft start of a word, not silence
            soft = starting_after(0.34)
            soft[0][:] = 0.5 * 10 ** (-under / 20)
            with self.subTest(under):
                self.assertEqual(self.played(soft).size, 10 * CHUNK)

    def test_one_that_runs_away_is_not_noted_as_a_pitch(self):
        chunks = math.ceil(max_duration(LONG) / STREAM_INTERVAL_S)
        with self.assertLogs("rmo.voice", "WARNING"):
            self.played(starting_after(0.0, chunks))
        self.assertEqual(self.noted, [])

    def test_being_interrupted_stops_the_making(self):
        voice = self.voice(starting_after(0.0))
        pieces = []
        for piece in voice.say(LONG, quiet_in=SILENT):
            pieces.append(piece)
            voice.cancel = lambda: True  # someone spoke over the first piece
        self.assertEqual((len(pieces), self.model.handed), (1, 3))


class AShortSentence(_Case):
    """Made whole and judged whole, however long the speaker has been silent."""

    def test_it_is_made_whole_before_any_of_it_plays(self):
        pieces = self.say(starting_after(0.0, 5), text=SHORT)
        self.assertEqual((len(pieces), self.handed), (1, [5]))
        self.assertEqual(self.read, [5 * CHUNK])  # and judged on all of it

    def test_an_off_pitch_one_is_remade(self):
        played = self.played(starting_after(0.0, 5), starting_after(0.0, 6), text=SHORT, pitches=[400, 250])
        self.assertEqual((self.model.made, played.size), (2, 6 * CHUNK))

    def test_when_every_try_is_off_the_closest_is_played(self):
        tries = [starting_after(0.0, 4 + i) for i in range(MAX_TRIES)]
        played = self.played(*tries, text=SHORT, pitches=[400, 330, 180, 360])
        self.assertEqual((self.model.made, played.size), (MAX_TRIES, 6 * CHUNK))  # 180 Hz is 70 from 250; 330 is 80

    def test_one_that_runs_away_is_remade_and_never_played(self):
        runaway = starting_after(0.0, math.ceil(max_duration(SHORT) / STREAM_INTERVAL_S))
        played = self.played(runaway, starting_after(0.0, 5), text=SHORT)
        self.assertEqual((self.model.made, played.size, self.read), (2, 5 * CHUNK, [5 * CHUNK]))
        self.assertEqual(self.played(*[runaway] * MAX_TRIES, text=SHORT).size, 0)  # nothing, rather than babble

    def test_its_silence_is_cut_when_the_speaker_is_silent(self):
        played = self.played(starting_after(0.34, 5), text=SHORT)
        self.assertEqual(played.size, 5 * CHUNK - (int(0.34 * SAMPLE_RATE) - LEAD_IN))

    def test_a_remade_one_is_trimmed_by_its_own_silence(self):
        played = self.played(starting_after(0.10, 5), starting_after(0.50, 5), text=SHORT, pitches=[400, 250])
        self.assertEqual(played.size, 5 * CHUNK - (int(0.50 * SAMPLE_RATE) - LEAD_IN))

    def test_being_interrupted_plays_nothing(self):
        voice = self.voice(starting_after(0.0, 5))
        voice.cancel = lambda: self.model.handed >= 2
        self.assertEqual(list(voice.say(SHORT, quiet_in=SILENT)), [])
        self.assertEqual(self.model.made, 1)  # and nothing is remade for nobody


class WhileTheSentenceBeforeItPlays(_Case):
    """The speaker still has `left` seconds queued when the making starts, and
    each chunk takes 0.14 s to make."""

    def left(self, seconds: float):
        return lambda: seconds - 0.14 * self.model.handed

    def test_with_time_in_hand_it_is_made_whole_and_judged(self):
        pieces = self.say(starting_after(0.34), quiet_in=self.left(3.0))
        self.assertEqual((len(pieces), self.handed, self.read), (1, [10], [10 * CHUNK]))
        self.assertEqual(pieces[0].size, 10 * CHUNK)  # its silence is kept: it is RMO's pace between sentences
        self.assertEqual(self.noted, [])

    def test_with_time_in_hand_an_off_pitch_one_is_remade(self):
        played = self.played(starting_after(0.0), starting_after(0.0, 12), pitches=[400, 250], quiet_in=self.left(9.0))
        self.assertEqual((self.model.made, played.size), (2, 12 * CHUNK))

    def test_a_long_one_starts_before_the_speaker_runs_out(self):
        # 1.0 s left: after 6 chunks there is 0.16 s left, under START_AHEAD_S
        pieces = self.say(starting_after(0.34), quiet_in=self.left(1.0))
        self.assertEqual(self.handed[0], 6)
        self.assertLessEqual(1.0 - 0.14 * 6, START_AHEAD_S)
        self.assertGreater(1.0 - 0.14 * 5, START_AHEAD_S)
        self.assertEqual((self.read, self.noted), ([], [10 * CHUNK]))  # unjudged
        self.assertEqual(sum(p.size for p in pieces), 10 * CHUNK)  # the speaker hadn't run out: its silence is kept

    def test_one_that_starts_just_before_the_speaker_runs_out_still_waits_for_enough(self):
        self.say(starting_after(0.0), quiet_in=self.left(0.2))
        self.assertEqual(self.handed[0], 2)  # 0.64 s, though the speaker ran out during the first chunk

    def test_one_that_comes_after_the_speaker_ran_out_has_its_silence_cut(self):
        played = self.played(starting_after(0.34), quiet_in=self.left(0.2))
        self.assertEqual(played.size, 10 * CHUNK - (int(0.34 * SAMPLE_RATE) - LEAD_IN))

    def test_a_short_one_is_made_whole_even_when_the_speaker_runs_out(self):
        pieces = self.say(starting_after(0.0, 5), text=SHORT, quiet_in=self.left(0.3))
        self.assertEqual((len(pieces), self.handed, self.read), (1, [5], [5 * CHUNK]))

    def test_a_remake_that_used_up_the_time_plays_as_it_is_made(self):
        pieces = self.say(starting_after(0.0), starting_after(0.0), pitches=[400, 250], quiet_in=self.left(2.0))
        self.assertEqual((self.model.made, self.read), (2, [10 * CHUNK]))  # the first try was judged whole, and was off
        self.assertEqual(self.handed[0], 13)  # the second try's third chunk: the speaker is about to run out
        self.assertEqual(len(pieces), 8)


class AFixedLine(_Case):
    def test_a_sentence_is_made_whole_and_judged_with_its_silence_kept(self):
        voice = self.voice(starting_after(0.34), starting_after(0.34, 8))
        readings = iter([400, 250])
        with mock.patch.object(rmo_tts, "median_pitch", lambda audio, sr: next(readings)):
            self.assertEqual(voice.sentence(LONG).size, 8 * CHUNK)

    def test_nothing_made_is_no_audio(self):
        voice = self.voice(*[[]] * MAX_TRIES)
        with self.assertLogs("rmo.voice", "WARNING"):
            self.assertEqual(voice.sentence(SHORT).size, 0)
        self.assertEqual(self.model.made, MAX_TRIES)


class FirstSound(unittest.TestCase):
    def test_where_the_sound_starts(self):
        audio = np.concatenate(starting_after(0.34))
        self.assertAlmostEqual(first_sound(audio, SAMPLE_RATE), 0.34, places=2)
        self.assertEqual(first_sound(np.zeros(SAMPLE_RATE, dtype=np.float32), SAMPLE_RATE), 0.0)
        self.assertEqual(first_sound(np.zeros(0, dtype=np.float32), SAMPLE_RATE), 0.0)


if __name__ == "__main__":
    unittest.main()
