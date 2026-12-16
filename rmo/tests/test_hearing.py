"""Offline checks for the local second listen and the unchanged gate."""

import select
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
from scipy.io import wavfile
from test_timers import _App

from audio import resample
from rmo_chat.app import RMOChat
from rmo_chat.ambient import HELPER, Ambient
from rmo_chat.hearing import Hearing, Sound, correction, evidence, incidental
from rmo_chat.listen import RATE, Listener, Turn, Written


def reading(words="Why are cats purple?", score=-.92):
    text = Written(words, ("first",))
    text.score = score
    text.failed = score < -1
    return text


def line(start=10, interrupted=False):
    return Turn(np.zeros(2 * RATE, dtype="f"), start + 1, .6, interrupted, start)


class Review(unittest.TestCase):
    def setUp(self):
        self.hearing = Hearing()
        self.first = reading()
        self.other = reading("Why are hats purple?", -.25)
        self.turn = line()
        self.sound = patch("rmo_chat.hearing.evidence", return_value=Sound.UNKNOWN).start()
        self.addCleanup(patch.stopall)

    def test_cached_model_without_prompt_or_sampling_only_once(self):
        whisper = Mock()
        whisper.transcribe.return_value = {"segments": [{"text": self.other, "avg_logprob": -.25}]}
        with patch.dict(sys.modules, mlx_whisper=whisper):
            for _ in range(2):
                self.assertEqual(self.hearing.review(self.turn, self.first, None), self.other)
        whisper.transcribe.assert_called_once()
        self.assertEqual(whisper.transcribe.call_args.kwargs["temperature"], 0)
        self.assertIsNone(whisper.transcribe.call_args.kwargs["initial_prompt"])
        self.assertIsNone(self.turn.text)

    def test_keep_first_on_failure_empty_disagreement_or_weak_result(self):
        for alternate in [None, reading(""), reading("Completely different words here."),
                          reading("Why are hats purple?", -.8)]:
            self.assertIs(correction(self.first, alternate, 2, .2), self.first)
        with patch.object(Listener, "_write_down", side_effect=RuntimeError):
            self.assertIs(self.hearing.review(self.turn, self.first, None), self.first)

    def test_no_new_name_or_sensitive_requests(self):
        for before, after in [
            ("Why are cats purple?", "Why are Armo purple?"),
            ("Armo, what is that color?", "Armo, what is that noise?"),
            ("Armo, can you cook?", "Armo, can you look?"),
            ("Armo, go to school", "Armo, go to sleep"),
            ("Please just go away", "Please don't go away"),
            ("Can you say this?", "Can you save this?"),
            ("Can you move here?", "Can you stop here?"),
        ]:
            self.assertEqual(correction(reading(before), reading(after, -.1), 2, .15), before)

    def test_quiet_alone_never_costs_the_words(self):
        self.turn.loud_db, self.turn.room_db = -65, -70
        good = reading(score=-.15)
        self.assertIs(self.hearing.review(self.turn, good, None), good)
        self.sound.assert_not_called()
        with patch.object(Listener, "_write_down", return_value=self.other):
            self.assertEqual(self.hearing.review(self.turn, reading(score=-.56), None), self.other)

    def test_multiple_recent_speakers_and_unreliable_directions(self):
        self.hearing.answered(line(1), (-50, 4))
        self.hearing.answered(line(3), (50, 5))
        with patch.object(Listener, "_write_down", return_value=self.other) as decode:
            for where in [(-51, 4), (48, 4), (0, 1), None]:
                self.hearing.review(line(), reading(score=-.6), where)
            self.hearing.review(line(40), reading(score=-.6), (0, 4))
            decode.assert_not_called()
            self.assertEqual(self.hearing.review(line(), reading(score=-.6), (0, 4)), self.other)
            decode.assert_called_once()

    def test_skip_work_that_cannot_change_the_result(self):
        with patch.object(Listener, "_write_down", return_value=self.other) as decode:
            short = reading("Purple cats?", -1.2)
            self.assertIs(self.hearing.review(line(), short, None), short)
            decode.assert_not_called()
            self.assertEqual(self.hearing.review(line(), self.first, None), self.other)
            decode.return_value = reading("Did you say that?", -.1)
            self.assertIs(self.hearing.review(line(), self.first, None), self.first)
        self.sound.assert_not_called()

    def test_music_requires_more_evidence_and_interruptions_get_a_retry(self):
        first = reading(score=-.47)
        with patch.object(Listener, "_write_down", return_value=self.other):
            self.assertEqual(self.hearing.review(line(10, True), first, None), self.other)
            self.sound.return_value = Sound.MUSIC
            self.assertIs(self.hearing.review(line(10, True), first, None), first)

    def test_resume_needs_both_event_and_empty_decode(self):
        self.sound.return_value = Sound.EVENT
        turn = line(10, True)
        first = reading("Ha ha!", -1.5)
        with patch.object(Listener, "_write_down", return_value=Written("")) as decode:
            for words in ["Help!", "Armo!", "Stop!", "Yes", "No", "Wait"]:
                self.assertFalse(incidental(turn, reading(words, -1.5)))
            self.assertFalse(incidental(turn, reading("Ha!", -.3)))
            decode.assert_not_called()
            waiting = []
            ears = Mock()
            ears.next_turn.return_value = turn
            ears.words.return_value = first
            self.assertTrue(RMOChat._thinking_sound(SimpleNamespace(stopped_at=10), Mock(), ears, waiting, Mock()))
            self.assertEqual(waiting, [])
            decode.assert_called_once()
        self.sound.return_value = Sound.UNKNOWN
        self.assertFalse(incidental(turn, first))
        self.sound.return_value = Sound.EVENT
        with patch.object(Listener, "_write_down", return_value=reading("Hi")):
            self.assertFalse(incidental(line(10, True), first))


class Privacy(_App):
    def test_closed_gate_and_nap_never_reach_review(self):
        with patch.object(Hearing, "review", return_value="Armo, wake up!") as review:
            self.run_app(65, [(25, reading()), (35, "Armo, go to sleep."), (45, reading())], [])
            review.assert_not_called()
            self.assertFalse(self.claude.sent)


class Helper(unittest.TestCase):
    def test_missing_helper(self):
        self.assertEqual(evidence(line()), Sound.UNKNOWN)

    @unittest.skipUnless(HELPER.exists(), "requires the optional Mac helper")
    def test_local_clips(self):
        worker = Ambient.start(SimpleNamespace(idle=False))
        self.addCleanup(worker.close)
        self.assertFalse(worker.channel.getblocking())
        for name, expected in [("baby laughing", Sound.EVENT), ("doorbell", Sound.EVENT),
                               ("drums", Sound.MUSIC), ("wind", Sound.UNKNOWN), ("applause", Sound.EVENT)]:
            rate, pcm = wavfile.read(HELPER.parents[1] / "sounds" / f"{name}.wav")
            samples = resample(pcm.astype("f") / 32768, rate, RATE)
            # The opening of the applause clip is ambiguous. Check sustained clapping.
            end = 3.4 if name == "applause" else .9
            end = round((end + .12) * RATE)
            audio = np.pad(samples[:end], (0, 128))
            frames = [audio[i:i+512] for i in range(0, len(audio), 512)]
            for i in range(len(frames)):
                worker.hear(None, 1. - (len(frames) - i - 1) * .032, voiced=True)
            worker.submit(frames, 1.)
            self.assertTrue(select.select([worker.channel], [], [], 2)[0])
            worker.hear(None, 1.032)
            self.assertEqual(worker.sound, expected, name)
