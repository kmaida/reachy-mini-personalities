"""Playback only. No SDK constructor, capture branch, audio device or robot."""
import logging
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
from reachy_mini.media.audio_gstreamer import Gst, GStreamerAudio

from rmo_chat.robot_audio import RobotAudio, _playback_gain


# Initialize before other suites load native media libraries.
Gst.init(None)


class Duck(unittest.TestCase):
    def test_unknown_backend(self):
        self.assertIsNone(_playback_gain(object()))

    def test_silence_hold_and_failed_control(self):
        media = Mock()
        media.get_input_audio_samplerate.return_value = media.get_output_audio_samplerate.return_value = 16000
        mic = RobotAudio(SimpleNamespace(media=media))
        pad, curve, binding = mic._gain = Mock(), Mock(), Mock()
        mic.answering = True
        mic.duck(True)
        mic.play(np.zeros(16000), 16000, hold=True)
        mic.duck(True)
        curve.unset_all.assert_not_called()
        mic.release()
        media.audio._appsrc.get_current_running_time.return_value = 100
        curve.set.return_value = False
        mic.duck(True)
        self.assertIsNone(mic._gain)
        pad.remove_control_binding.assert_called_once_with(binding)
        self.assertEqual(pad.props.volume, 1)
        self.assertTrue(mic.stop())
        self.assertIsNone(mic.play(np.zeros(10), 16000))
        mic.resume()
        self.assertIsNotNone(mic.play(np.zeros(10), 16000))

    def test_already_queued(self):
        audio = GStreamerAudio.__new__(GStreamerAudio)
        audio._head_wobbler = audio._webrtcechoprobe = None
        audio.logger = logging.getLogger()
        audio._pipeline = pipeline = Gst.Pipeline.new("offline")
        sink = Gst.ElementFactory.make("fakesink")
        sink.props.sync = sink.props.signal_handoffs = True
        audio._build_audiosink_element = lambda: sink
        with patch("reachy_mini.media.audio_gstreamer.make_speaker_eq", return_value=None):
            audio._init_pipeline_playback(pipeline)
        audio._appsrc_pts = -1
        media = SimpleNamespace(audio=audio, get_input_audio_samplerate=audio.get_input_audio_samplerate,
                                get_output_audio_samplerate=audio.get_output_audio_samplerate)
        mic = RobotAudio(SimpleNamespace(media=media))
        mic._gain = _playback_gain(audio)
        self.addCleanup(mic._remove_gain)
        self.assertIsNotNone(mic._gain)
        levels = []

        def measure(sink, buffer, pad):
            data = np.frombuffer(buffer.extract_dup(0, buffer.get_size()), np.float32)
            levels.append(float(np.max(np.abs(data))))

        sink.connect("handoff", measure)
        self.addCleanup(pipeline.set_state, Gst.State.NULL)
        pipeline.set_state(Gst.State.PLAYING)
        time.sleep(.25)
        mic.answering = True
        audio.push_audio_sample(np.full((audio.SAMPLE_RATE, audio.CHANNELS), .25, np.float32))
        mic._until = time.monotonic() + 1
        time.sleep(.3)
        mic.duck(True)
        time.sleep(.11)
        mic.duck(False)
        time.sleep(.35)
        self.assertAlmostEqual(levels[-1], .25)
        voiced = levels[levels.index(.25):]
        self.assertAlmostEqual(min(voiced), .10)
        self.assertTrue(any(.11 < level < .24 for level in voiced[:voiced.index(min(voiced))]))
        self.assertTrue(any(.11 < level < .24 for level in voiced[voiced.index(min(voiced)):]))
