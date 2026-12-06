"""Playback on this Mac or through the robot's speaker.

The robot side follows what Mystery Night learned on this Mac with
reachy-mini 1.15.1: the SDK runs the mic and speaker in one GStreamer
pipeline, and restarting it can send audio to the Mac's speakers instead of
the robot. So the pipeline is opened once, used, and closed once.
"""

from __future__ import annotations

import time

import numpy as np
from scipy.signal import resample_poly


def resample(audio: np.ndarray, src_rate: int, dst_rate: int) -> np.ndarray:
    if src_rate == dst_rate or audio.size == 0:
        return audio.astype(np.float32)
    g = np.gcd(src_rate, dst_rate)
    return resample_poly(audio, dst_rate // g, src_rate // g).astype(np.float32)


class LocalSpeaker:
    """This Mac's default output."""

    def play(self, audio: np.ndarray, sample_rate: int) -> None:
        import sounddevice as sd

        sd.play(audio, sample_rate)
        sd.wait()

    def close(self) -> None:
        pass


class RobotSpeaker:
    """The robot's speaker. Needs the daemon running (Reachy Mini Control app)."""

    def __init__(self):
        from reachy_mini import ReachyMini

        self.mini = ReachyMini()
        self.rate = self.mini.media.get_output_audio_samplerate()
        if self.rate <= 0:
            raise RuntimeError("robot audio is not available")
        self.mini.media.start_recording()
        self.mini.media.start_playing()
        time.sleep(0.3)  # let the pipeline settle before the first push

    def play(self, audio: np.ndarray, sample_rate: int) -> None:
        data = resample(audio, sample_rate, self.rate)
        self.mini.media.push_audio_sample(data)
        time.sleep(data.size / self.rate + 0.05)

    def close(self) -> None:
        self.mini.media.stop_playing()  # stops the whole pipeline, mic included
