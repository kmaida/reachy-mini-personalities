"""No robot, network or microphone. A real local helper is optional."""

import select
import unittest
from unittest.mock import Mock, patch

import numpy as np
from scipy.io import wavfile
from test_hearing import line, reading
from test_timers import _App, _Ears, _Listening

from audio import resample
from rmo_chat.hearing import Hearing, Sound
from rmo_chat.listen import Listener, Turn
from rmo_chat.yamnet import MODEL, PYTHON, SAMPLES, Yamnet


class Windows(unittest.TestCase):
    def setUp(self):
        self.socket = Mock()
        self.socket.send.return_value = SAMPLES * 4
        self.socket.recv.return_value = b"\x01"
        self.worker = Yamnet(self.socket, Mock())
        self.frame = np.ones(512, dtype="f")

    def feed(self, count, voiced=False):
        for _ in range(count):
            self.worker.hear(self.frame, self.worker.last_frame + .032, voiced)

    def test_result_for_last_voice_only(self):
        self.feed(31, True)
        self.feed(4)
        self.assertFalse(self.worker.background)
        self.feed(1)
        self.assertTrue(self.worker.background)
        self.feed(1, True)
        self.assertFalse(self.worker.background)
        self.feed(15, True)
        self.feed(4)
        self.worker.hear(None, self.worker.last_frame + .032, False)
        self.feed(1)
        self.assertFalse(self.worker.background)
        self.assertEqual(len(self.worker.frames), 1)

    def test_stale_and_cross_turn_results_do_not_count(self):
        self.feed(31, True)
        self.feed(4)
        self.feed(1, True)
        self.assertFalse(self.worker.background)
        self.feed(15, True)
        self.feed(4)
        self.socket.recv.side_effect = BlockingIOError
        self.feed(17)
        self.socket.recv.side_effect = None
        self.feed(1)
        self.assertFalse(self.worker.background)

    def test_disconnect_and_short_write_are_optional(self):
        self.socket.recv.return_value = b""
        self.feed(32, True)
        self.feed(5)
        self.assertTrue(self.worker.disabled)
        self.worker = Yamnet(self.socket, Mock())
        self.socket.send.return_value = 30
        self.feed(31, True)
        self.feed(4)
        self.assertTrue(self.worker.disabled)

    def test_absent_model_never_launches_a_process(self):
        with patch("rmo_chat.yamnet.MODEL", MODEL.with_name("missing.tflite")), \
                patch("rmo_chat.yamnet.subprocess.Popen") as launch:
            self.assertIsNone(Yamnet.start())
            launch.assert_not_called()

    def test_single_request_even_if_worker_never_replies(self):
        self.socket.recv.side_effect = BlockingIOError
        self.feed(31, True)
        self.feed(90)
        self.socket.send.assert_called_once()
        self.assertTrue(self.worker.disabled)
        self.assertFalse(self.worker.background)

    def test_no_inference_on_idle_audio_or_during_a_quiet_reply(self):
        self.feed(100)
        self.socket.send.assert_not_called()
        self.feed(1, True)
        self.feed(100)
        self.socket.send.assert_called_once()
        self.assertIsNone(self.worker.pending)
        self.assertEqual(len(self.worker.frames), 31)

    @unittest.skipUnless(MODEL.is_file() and PYTHON.is_file(), "optional YAMNet runtime")
    def test_real_model_and_nonblocking_socket(self):
        worker = Yamnet.start()
        self.assertIsNotNone(worker)
        self.addCleanup(worker.close)
        self.assertFalse(worker.channel.getblocking())
        rate, pcm = wavfile.read(MODEL.parents[2] / "sounds" / "drums.wav")
        samples = resample(pcm.astype("f") / 32768, rate, 16000)
        # Use the same strongest short window as the local comparison.
        energy = np.cumsum(np.r_[0., samples.astype(float)**2])
        offset = np.argmax((energy[SAMPLES:] - energy[:-SAMPLES])[::160]) * 160
        frames = np.pad(samples[offset:offset+SAMPLES], (31*512-SAMPLES, 0)).reshape(31, 512)
        for i, frame in enumerate(frames):
            worker.hear(frame, i*.032, i < 27)
        # Only this test waits. Production polls on the next audio frame.
        self.assertTrue(select.select([worker.channel], [], [], 3)[0])
        worker.hear(self.frame, 31*.032, False)
        self.assertTrue(worker.background)


class Timing(_Listening):
    def test_only_a_result_covering_the_end_of_speech_reaches_the_turn(self):
        channel = Mock()
        channel.send.return_value = SAMPLES * 4
        channel.recv.return_value = b"\x01"
        self.ears.yamnet = Yamnet(channel, Mock())
        _, handed = self.listen_to([.9] * 38 + [.1] * 22)
        self.assertIsInstance(handed[-1], Turn)
        self.assertTrue(handed[-1].yamnet_background)
        channel.send.assert_called_once()
        channel.recv.return_value = b"\x00"
        _, handed = self.listen_to([.9] * 38 + [.1] * 22)
        self.assertFalse(handed[-1].yamnet_background)

    def test_blocked_worker_does_not_change_turn_or_wait_for_more_frames(self):
        frames = [.9] * 38 + [.1] * 22
        _, baseline = self.listen_to(frames)
        channel = Mock()
        channel.send.return_value = SAMPLES*4
        channel.recv.side_effect = BlockingIOError
        self.ears.yamnet = Yamnet(channel, Mock())
        _, enabled = self.listen_to(frames)
        channel.send.assert_called_once()
        self.assertIsInstance(enabled[-1], Turn)
        self.assertFalse(enabled[-1].yamnet_background)
        np.testing.assert_array_equal(baseline[-1].audio, enabled[-1].audio)

    def test_no_samples_during_naps_echo_or_hold(self):
        self.ears.yamnet = Mock()
        self.listen_to([.1]*5, rmo_talking=True)
        self.listen_to([.1]*5, hold=True)
        self.ears.head_start = False
        self.listen_to([.1]*5)
        self.assertTrue(all(c.args[0] is None for c in self.ears.yamnet.hear.call_args_list))


class SecondOpinion(unittest.TestCase):
    def test_never_triggers_a_pass_or_overrides_apple_speech(self):
        turn = line()
        turn.yamnet_background = True
        hearing = Hearing()
        good = reading(score=-.2)
        weak = reading(score=-.81)
        alternate = reading("Why are hats purple?", -.55)
        with patch.object(Listener, "_write_down", return_value=alternate) as decode, \
                patch("rmo_chat.hearing.evidence", return_value=Sound.UNKNOWN) as apple:
            self.assertIs(hearing.review(turn, good, None), good)
            decode.assert_not_called()
            apple.assert_not_called()
            self.assertIs(hearing.review(turn, weak, None), weak)
            apple.return_value = Sound.SPEECH
            self.assertEqual(hearing.review(turn, weak, None), alternate)
            decode.assert_called_once()


class GateOrder(_App):
    def test_even_a_positive_flag_cannot_admit_side_talk(self):
        original = _Ears.next_turn

        def flagged(ears, *args, **kwargs):
            turn = original(ears, *args, **kwargs)
            if turn is not None:
                turn.sound = Sound.SPEECH
                turn.yamnet_background = True
            return turn

        with patch.object(_Ears, "next_turn", flagged), patch.object(Hearing, "review") as review:
            self.run_app(40, [(25, reading(score=-1.3))], [])
            review.assert_not_called()
            self.assertFalse(self.claude.sent)
