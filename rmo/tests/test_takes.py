"""Kept takes of short and fixed lines (takes.py, and where `RMOVoice.say` uses them),
with the made-up voice model of test_voice.py and a folder of their own.
"""

from __future__ import annotations

import math
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import rmo_tts  # noqa: E402
from rmo_tts import FRESH_S, KEEP_RANGE, LEAD_IN_S, PITCH_RANGE, SAMPLE_RATE  # noqa: E402
from takes import Takes, settings_key  # noqa: E402
from test_voice import LONG, SHORT, SILENT, _Case, _Now, starting_after  # noqa: E402

GOOD = (KEEP_RANGE[0] + KEEP_RANGE[1]) // 2
PLENTY = lambda: FRESH_S + 1.0  # noqa: E731  the speaker has that long still to play: nobody is waiting


def take(level: float, chunks: int = 5) -> list[np.ndarray]:
    """A made sentence that can be told from another by its `level`."""
    return [chunk * (level / 0.5) for chunk in starting_after(0.0, chunks)]


class _Kept(_Case):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.takes = Takes(self.folder)

    def played(self, *tries, text=SHORT, pitches=(GOOD,), quiet_in=SILENT) -> np.ndarray:
        """What goes on the speaker for one sentence; `self.model.made` is how
        many tries the voice made for it."""
        voice = self.voice(*tries)
        voice.takes = self.takes
        readings = iter(pitches)
        with mock.patch.object(rmo_tts, "median_pitch", lambda audio, sr: next(readings)):
            pieces = list(voice.say(text, quiet_in=quiet_in))
        return np.concatenate(pieces) if pieces else np.zeros(0, dtype=np.float32)


class AShortLineSaidAgain(_Kept):
    def test_the_take_that_passed_plays_again_with_nothing_made(self):
        first = self.played(take(0.5))
        self.assertEqual(self.model.made, 1)
        again = self.played()  # the voice has no try to hand out: making one would fail
        self.assertEqual(self.model.made, 0)
        np.testing.assert_allclose(again, first, atol=1e-4)

    def test_it_survives_a_restart(self):
        first = self.played(take(0.5))
        self.takes = Takes(self.folder)
        np.testing.assert_allclose(self.played(), first, atol=1e-4)

    def test_the_silence_it_starts_with_is_cut_only_when_someone_is_waiting(self):
        self.played(starting_after(0.34, 5))
        self.assertEqual(self.played().size, 5 * rmo_tts.SAMPLE_RATE * 0.32 - int((0.34 - LEAD_IN_S) * SAMPLE_RATE))
        for _ in range(2):  # the line gets all its takes, so one plays with time in hand too
            self.played(starting_after(0.34, 5), quiet_in=PLENTY)
        self.assertEqual(self.played(quiet_in=PLENTY).size, 5 * int(SAMPLE_RATE * 0.32))

    def test_a_longer_sentence_is_never_kept(self):
        self.played(take(0.5, 10), text=LONG, quiet_in=lambda: math.inf)
        self.assertEqual(list(self.folder.iterdir()), [])
        self.played(take(0.5, 10), text=LONG, quiet_in=lambda: math.inf)
        self.assertEqual(self.model.made, 1)

    def test_other_words_are_another_line(self):
        self.played(take(0.5))
        self.played(take(0.3), text="No, no, no!")
        self.assertEqual(self.model.made, 1)


class WhichTakesAreKept(_Kept):
    def test_not_one_that_only_just_passed_the_guard(self):
        self.played(take(0.5), pitches=[PITCH_RANGE[1] - 5])  # played, as before
        self.assertEqual(self.takes.count(SHORT), 0)
        self.played(take(0.5), pitches=[KEEP_RANGE[0]])
        self.assertEqual(self.takes.count(SHORT), 1)

    def test_not_the_best_of_four_bad_tries(self):
        self.assertGreater(self.played(*[take(0.5)] * 4, pitches=[400, 330, 180, 360]).size, 0)
        self.assertEqual(self.takes.count(SHORT), 0)

    def test_the_remake_that_passed_is_kept_not_the_try_before_it(self):
        self.played(take(0.2), take(0.4), pitches=[400, GOOD])
        self.assertAlmostEqual(float(self.played().max()), 0.4, places=3)

    def test_not_one_that_was_cut_off(self):
        voice = self.voice(take(0.5))
        voice.takes, voice.cancel = self.takes, lambda: True
        self.assertEqual(list(voice.say(SHORT, quiet_in=SILENT)), [])
        self.assertEqual(self.takes.count(SHORT), 0)


class ALineSaidOften(_Kept):
    def test_with_time_in_hand_a_new_take_is_made_until_it_has_three(self):
        for n, level in enumerate((0.2, 0.3, 0.4), start=1):
            self.played(take(level), quiet_in=PLENTY)
            self.assertEqual((self.model.made, self.takes.count(SHORT)), (1, n))
        self.played(quiet_in=PLENTY)  # then one of the three plays, whoever is or isn't waiting
        self.assertEqual(self.model.made, 0)

    def test_with_someone_waiting_the_one_it_has_plays(self):
        self.played(take(0.2), quiet_in=PLENTY)
        self.played(quiet_in=lambda: FRESH_S - 0.1)
        self.assertEqual((self.model.made, self.takes.count(SHORT)), (0, 1))

    def test_a_new_take_that_is_off_is_played_but_not_kept(self):
        self.played(take(0.2), quiet_in=PLENTY)
        self.played(take(0.3), take(0.4), pitches=[400, PITCH_RANGE[1]], quiet_in=PLENTY)
        self.assertEqual(self.takes.count(SHORT), 1)

    def test_the_same_take_never_plays_twice_in_a_row(self):
        for level in (0.2, 0.3, 0.4):
            self.played(take(level), quiet_in=PLENTY)
        heard = [round(float(self.played().max()), 1) for _ in range(40)]
        self.assertEqual(set(heard), {0.2, 0.3, 0.4})
        self.assertTrue(all(a != b for a, b in zip(heard, heard[1:])))
        self.assertNotEqual(heard[0], 0.4)  # nor the one that was made, and heard, last


class FixedSentences(_Kept):
    search = "Armo is looking that up, one moment!"

    def setUp(self):
        super().setUp()
        self.enterContext(mock.patch.object(rmo_tts.threading, "Thread", _Now))
        self.pitch = self.enterContext(mock.patch.object(rmo_tts, "median_pitch", return_value=GOOD))

    def voice(self, *tries):
        voice = super().voice(*tries)
        del voice._note_pitch  # run the real post-stream check with the fake pitch
        voice.takes = self.takes
        return voice

    def test_miss_streams_before_pitch_check_then_hit_skips_generation(self):
        voice = self.voice(starting_after(0.34, 10))
        stream = voice.say(self.search)
        with mock.patch.object(rmo_tts, "time") as clock:
            clock.monotonic.side_effect = [0., .21, .335, .335]
            first = next(stream)
        self.assertEqual(self.model.handed, 2)
        self.pitch.assert_not_called()
        self.assertEqual(list(self.folder.iterdir()), [])
        played = np.concatenate([first, *stream])
        self.pitch.assert_called_once()
        raw, sr = self.pitch.call_args.args
        self.assertEqual(raw.size, 10 * int(sr * 0.32))
        self.assertGreater(raw.size, played.size)
        voice.takes = Takes(self.folder)
        voice.robot_fx = 0.4
        again, = voice.say(self.search)
        np.testing.assert_allclose(again, voice._whole(raw, SILENT), atol=1e-4)
        self.assertEqual(self.model.made, 1)

    def test_whole_wake_line_builds_variation_and_then_needs_no_generation(self):
        line = "Beep boop, Armo is awake again! What did I miss?"
        voice = self.voice(*(take(level) for level in (0.2, 0.3, 0.4) for _ in range(2)))
        for _ in range(3):
            voice.line(line)
        self.assertEqual(self.model.made, 6)
        first, second = voice.line(line), voice.line(line)
        self.assertNotEqual(first[0], second[0])
        self.assertEqual(self.model.made, 6)

    def test_exact_words_and_public_pronunciation_required(self):
        voice = self.voice(*[take(0.5)] * 4)
        voice.sentence(self.search + " For Pat!")
        voice.say_as = lambda: {"moment": "private spelling"}
        voice.sentence(self.search)
        voice.say_as = lambda: {"alias": self.search}
        voice.sentence("Alias")
        voice.say_as = lambda: {"good": "x", "morning": "y"}
        voice.sentence("Good morning, good morning!")
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_near_miss_pitch_and_runaway_streams_are_never_kept(self):
        voice = self.voice(take(0.5), take(0.5, 30))
        self.pitch.return_value = KEEP_RANGE[1] + 1
        list(voice.say(self.search))
        self.pitch.return_value = GOOD
        list(voice.say(self.search))
        self.pitch.assert_called_once()
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_interrupted_stream_does_not_seed_cache(self):
        voice = self.voice(take(0.5))
        stream = voice.say(self.search)
        next(stream)
        voice.cancel = lambda: True
        self.assertEqual(list(stream), [])
        self.pitch.assert_not_called()
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_cancellation_during_pitch_check_prevents_keep(self):
        voice = self.voice(take(0.5))

        def interrupt(audio, sr):
            voice.cancel = lambda: True
            return GOOD

        self.pitch.side_effect = interrupt
        list(voice.say(self.search))
        self.pitch.assert_called_once()
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_cancelled_hit_plays_nothing(self):
        voice = self.voice(take(0.5))
        list(voice.say(self.search))
        voice.cancel = lambda: True
        self.assertEqual(list(voice.say(self.search)), [])


class TheFolder(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.audio = np.full(1000, 0.25, dtype=np.float32)

    def test_the_words_are_beside_the_take(self):
        Takes(self.folder).keep("Want the next one?", self.audio)
        self.assertEqual([p.read_text() for p in self.folder.glob("*.txt")], ["Want the next one?\n"])
        self.assertEqual(len(list(self.folder.glob("*-0.npy"))), 1)

    def test_no_more_than_three_takes_of_a_line(self):
        takes = Takes(self.folder)
        self.assertEqual([takes.keep("Hello!", self.audio) for _ in range(4)], [True, True, True, False])
        self.assertEqual(len(list(self.folder.glob("*.npy"))), 3)

    def test_the_lines_said_longest_ago_go_first(self):
        takes = Takes(self.folder, max_lines=2)
        for age, line in ((300, "One."), (200, "Two."), (100, "Three.")):
            takes.keep(line, self.audio)
            for path in self.folder.glob(f"{takes._key(line)}-*.npy"):
                os.utime(path, (path.stat().st_atime, path.stat().st_mtime - age))
        self.assertEqual([takes.count(line) for line in ("One.", "Two.", "Three.")], [0, 1, 1])
        takes.pick("Two.")  # said just now
        takes.keep("Four.", self.audio)
        self.assertEqual([takes.count(line) for line in ("Two.", "Three.", "Four.")], [1, 0, 1])
        self.assertEqual(len(list(self.folder.glob("*.txt"))), 2)  # and their words with them

    def test_a_take_that_cannot_be_read_is_dropped_and_the_line_made_anew(self):
        takes = Takes(self.folder)
        for data in (b"not audio", b""):
            with self.subTest(data=data):
                takes.keep("Hello!", self.audio)
                next(self.folder.glob("*.npy")).write_bytes(data)
                self.assertIsNone(takes.pick("Hello!"))
                self.assertEqual((takes.count("Hello!"), list(self.folder.iterdir())), (0, []))

    def test_a_folder_that_cannot_be_written_keeps_nothing(self):
        takes = Takes(self.folder / "words.txt" / "takes")
        (self.folder / "words.txt").write_text("a file where the folder should be")
        self.assertFalse(takes.keep("Hello!", self.audio))
        self.assertEqual(takes.count("Hello!"), 0)

    def test_other_voice_settings_are_another_folder(self):
        key = settings_key("model", b"clip", "its words", 0.6, "korean")
        self.assertEqual(key, settings_key("model", b"clip", "its words", 0.6, "korean"))
        for other in (("model-2", b"clip", "its words", 0.6, "korean"), ("model", b"clip2", "its words", 0.6, "korean"),
                      ("model", b"clip", "its words", 0.7, "korean")):
            self.assertNotEqual(key, settings_key(*other))


if __name__ == "__main__":
    unittest.main()
