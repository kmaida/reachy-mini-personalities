"""Offline checks for the idle-only reaction, including the built Mac helper."""
import select
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
from scipy.io import wavfile

from audio import resample
from rmo_chat.ambient import Ambient, HELPER, WINDOW
from rmo_chat.motion import Motion, STILL, THINKING
from test_timers import _Listening


class Eligibility(_Listening):
    def test_only_idle_non_speech_reaches_classifier(self):
        self.ears.ambient = Mock()
        for options in ({}, dict(rmo_talking=True), dict(answering=True), dict(hold=True)):
            self.listen_to([.1, .4, .9], **options)
            frames = [c.args[0] is not None for c in self.ears.ambient.hear.call_args_list]
            self.assertEqual(frames, [not options, False, False])
            self.ears.ambient.reset_mock()
        self.ears.head_start = False
        self.listen_to([.1])
        self.ears.head_start = True
        self.ears.music = lambda: True
        self.listen_to([.1])
        self.assertTrue(all(c.args[0] is None for c in self.ears.ambient.hear.call_args_list))


class Reaction(unittest.TestCase):
    def setUp(self):
        self.motion = Motion(None, face_voices=False)
        self.motion.listen()
        self.channel = Mock()
        self.channel.send.return_value = 65536
        self.channel.recv.return_value = b"\x01"
        self.ambient = Ambient(self.motion, self.channel, Mock())
        self.frame = np.ones(512, np.float32)

    def feed(self, start=0):
        for i in range(WINDOW):
            self.ambient.hear(self.frame, start + i * .032)

    def test_only_one_antenna_then_cooldown(self):
        before = self.motion._want(1.1)[0]
        self.feed()
        self.ambient.hear(self.frame, 1.05)
        after = self.motion._want(1.1)[0]
        np.testing.assert_equal(before[0], after[0])
        np.testing.assert_allclose(after[1] - before[1], [.22, 0])
        self.assertEqual(before[2], after[2])
        self.feed(10)
        self.channel.send.assert_called_once()
        self.feed(32)
        self.assertEqual(self.channel.send.call_count, 2)

    def test_discard_stale_or_interrupted_results(self):
        self.feed()
        self.ambient.hear(self.frame, 1.8)
        self.assertFalse(self.motion.notice_until)
        self.feed(2)
        self.ambient.hear(None, 3.1)
        self.ambient.hear(self.frame, 3.3)
        self.assertFalse(self.motion.notice_until)

    def test_idle_excludes_ready_nap_thinking_and_moves(self):
        for state in (STILL, THINKING):
            self.motion.set(state)
            self.feed()
        self.motion.listen(float("inf"))
        self.feed()
        self.motion.listen()
        self.motion._queued = (Mock(), 90)
        self.feed()
        self.motion._queued, self.motion._move = None, Mock()
        self.feed()
        self.channel.send.assert_not_called()

    def test_slow_or_broken_helper_never_builds_a_backlog(self):
        self.channel.recv.side_effect = BlockingIOError
        for i in range(5):
            self.feed(i * 1.024)
        self.channel.send.assert_called_once()
        self.channel.close.assert_called_once()
        self.assertFalse(self.ambient.frames)
        self.assertFalse(self.motion.notice_until)

    def test_quiet_and_partial_write(self):
        self.frame.fill(.001)
        self.feed()
        self.channel.send.assert_not_called()
        self.frame.fill(.1)
        self.channel.send.return_value = 123
        self.feed(1.024)
        self.channel.close.assert_called_once()
        self.assertFalse(self.ambient.frames)

    def test_missing_helper_is_optional(self):
        with patch("rmo_chat.ambient.HELPER", HELPER.with_name("absent")):
            self.assertIsNone(Ambient.start(self.motion))


@unittest.skipUnless(HELPER.is_file(), "build sound.swift to test SoundAnalysis")
class LocalModel(unittest.TestCase):
    def test_repository_clips(self):
        motion = SimpleNamespace(idle=True, notice_until=0)
        ambient = Ambient.start(motion)
        self.addCleanup(ambient.close)
        for i, name in enumerate(("doorbell", "cat", "dog", "drums", "piano", "wind", "footsteps")):
            rate, pcm = wavfile.read(HELPER.parents[1] / "sounds" / f"{name}.wav")
            samples = np.pad(resample(pcm.astype("f") / 32768, rate, 16000), (4096, 16384))
            ambient.hear(None, i * 60)
            for j in range(0, samples.size - 511, 512):
                ambient.hear(samples[j:j + 512], i * 60 + 1 + j / 16000)
                if ambient.pending is not None:
                    self.assertTrue(select.select([ambient.channel], [], [], 2)[0])
                if motion.notice_until:
                    break
            self.assertEqual(bool(motion.notice_until), i < 3, name)
