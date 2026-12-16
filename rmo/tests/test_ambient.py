"""Offline checks for the shared Apple worker, including the built Mac helper."""
import math
import select
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
from scipy.io import wavfile

from audio import resample
from rmo_chat.ambient import Ambient, HELPER, Sound, WINDOW
from rmo_chat.listen import BARGE_IN_FRAMES, FRAME, FRAME_S
from rmo_chat.motion import Motion, STILL, THINKING
from rmo_chat.robot_audio import ECHO_TAIL_S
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

    def test_only_the_final_pause_counts(self):
        channel = Mock()
        channel.send.return_value = 65536
        channel.recv.side_effect = [b"\x07", b"\x02"]
        motion = SimpleNamespace(idle=False, notice_until=0)
        self.ears.ambient = Ambient(motion, channel, Mock())
        _, turns = self.listen_to([.9] * 20 + [.1] * 9 + [.9] * 20 + [.1] * 24)
        self.assertEqual(channel.send.call_count, 2)
        self.assertEqual(turns[-1].sound, Sound.SPEECH)
        self.assertFalse(motion.notice_until)
        samples = channel.send.call_args.args[0]
        end = 49 * 512 + 1920
        np.testing.assert_array_equal(samples, turns[-1].audio[end - 16384:end])

    def test_nap_echo_hold_and_stall_do_not_delay_or_change_turns(self):
        for options in ({}, dict(rmo_talking=True), dict(hold=True), dict(nap=True)):
            self.ears.head_start = not options.pop("nap", False)
            channel = Mock()
            channel.send.return_value = 65536
            channel.recv.side_effect = BlockingIOError
            self.ears.ambient = Ambient(SimpleNamespace(idle=False), channel, Mock())
            stops, turns = self.listen_to([.9] * 36 + [.1] * 24, **options)
            self.assertEqual(stops, int(bool(options.get("rmo_talking"))))
            self.assertEqual(turns[-1].sound, Sound.UNKNOWN)
            if not self.ears.head_start or options.get("hold"):
                channel.send.assert_not_called()
            else:
                channel.send.assert_called_once()

    def test_short_pauses_skip_apple_without_moving_the_final_window(self):
        channel = Mock()
        channel.send.return_value = 65536
        channel.recv.return_value = b"\x02"
        self.ears.ambient = Ambient(SimpleNamespace(idle=False), channel, Mock())
        speech = [.9] * 12
        frames = speech + [.1] * 4 + speech + [.1] * 6 + speech + [.1] * 7 + speech
        _, turns = self.listen_to(frames + [.1] * 24)
        channel.send.assert_called_once()
        end = len(frames) * FRAME + 1920
        np.testing.assert_array_equal(channel.send.call_args.args[0], turns[-1].audio[end - 16384:end])
        self.assertEqual(turns[-1].sound, Sound.SPEECH)

    def test_interrupted_playback_echo_excluded_only_from_classifiers(self):
        tail = math.ceil(ECHO_TAIL_S / FRAME_S)
        for talking, extra in [(True, 1), (True, tail + 6), (False, 1)]:
            channel = Mock()
            channel.send.return_value = 65536
            channel.recv.return_value = b"\x02"
            self.ears.ambient = Ambient(SimpleNamespace(idle=False), channel, Mock())
            self.ears.yamnet = Mock(background=None)
            voiced = BARGE_IN_FRAMES + extra
            stops, turns = self.listen_to([.9] * voiced + [.1] * 24, rmo_talking=talking, answering=True)
            self.assertEqual(stops, 1)
            self.assertTrue(turns[-1].interrupted)
            self.assertEqual(turns[-1].voiced_s, voiced * FRAME_S)
            excluded = BARGE_IN_FRAMES + tail if talking else 0
            calls = self.ears.yamnet.hear.call_args_list
            self.assertEqual([c.args[0] is None for c in calls], [i < excluded for i in range(len(calls))])
            if voiced <= excluded:
                channel.send.assert_not_called()
                self.assertEqual(turns[-1].sound, Sound.UNKNOWN)
            else:
                channel.send.assert_called_once()
                pcm = channel.send.call_args.args[0]
                self.assertEqual(np.count_nonzero(pcm == np.float32(.9)), (voiced - excluded) * FRAME)
                self.assertEqual(turns[-1].sound, Sound.SPEECH)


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

    def test_idle_and_turn_requests_never_exchange_results(self):
        self.feed()
        self.ambient.submit([self.frame] * WINDOW, 1.)
        self.channel.send.assert_called_once()
        self.channel.recv.return_value = b"\x07"
        self.ambient.hear(None, 1.03, voiced=True)
        self.assertEqual(self.ambient.sound, Sound.UNKNOWN)
        self.ambient.submit([self.frame] * WINDOW, 1.16)
        self.ambient.hear(None, 1.19)
        self.assertEqual(self.ambient.sound, Sound.EVENT)
        self.assertFalse(self.motion.notice_until)
        self.ambient.hear(None, 1.22, eligible=False)
        self.assertEqual(self.ambient.sound, Sound.UNKNOWN)

    def test_cancelled_late_and_broken_turn_results(self):
        self.channel.recv.return_value = b"\x07"
        for delay, options in [(.16, {}), (.03, dict(voiced=True)), (.03, dict(eligible=False)), (.3, {})]:
            self.ambient.clean = 10
            self.ambient.submit([self.frame] * 10, 0.)
            self.ambient.hear(None, delay, **options)
            self.assertEqual(self.ambient.sound, Sound.UNKNOWN)
            self.assertFalse(self.motion.notice_until)
        self.channel.recv.return_value = b""
        self.ambient.clean = 10
        self.ambient.submit([self.frame] * 10, .4)
        self.ambient.hear(None, .432)
        self.assertTrue(self.ambient.disabled)
        self.ambient.process.wait.assert_not_called()
        self.ambient.close()
        self.ambient.process.wait.assert_called_once()

    def test_missing_helper_is_optional(self):
        with patch("rmo_chat.ambient.HELPER", HELPER / "absent"):
            self.assertIsNone(Ambient.start(self.motion))


@unittest.skipUnless(HELPER.is_file(), "build sound.swift to test SoundAnalysis")
class LocalModel(unittest.TestCase):
    def test_worker_exit_and_shutdown(self):
        worker = Ambient.start(SimpleNamespace(idle=False))
        self.addCleanup(worker.close)
        worker.process.kill()
        worker.process.wait(timeout=2)
        frames = [np.zeros(512, dtype="f")] * WINDOW
        for i in range(WINDOW):
            worker.hear(None, i * .032, voiced=True)
        worker.submit(frames, 1.1)
        self.assertTrue(worker.disabled)
        self.assertEqual(worker.sound, Sound.UNKNOWN)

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
