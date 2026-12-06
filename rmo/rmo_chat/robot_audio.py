"""The robot's mic and speaker, opened once per session.

Copied from Mystery Night (mystery_night/audio/robot_audio.py), which worked
this out on this Mac.

The SDK (reachy-mini 1.15.1) runs the mic and the speaker in ONE GStreamer
pipeline: `start_recording()` and `start_playing()` both set it PLAYING, and
`stop_recording()` / `stop_playing()` both set it to NULL, stopping both
directions. On this Mac, restarting that pipeline after the first start sent
playback to the MacBook's speakers instead of the robot (seen 2026-12-05).

So, like Pollen's conversation app, we start the pipeline once, leave it
running for the whole session, and stop it once at the end:
  - recording = drain what's queued, then read the live mic stream
  - playback  = push samples; `stop()` flushes the queue (barge-in)
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

import numpy as np

from audio import resample

if TYPE_CHECKING:
    from reachy_mini import ReachyMini


class RobotAudio:
    def __init__(self, mini: "ReachyMini"):
        self.mini = mini
        self.in_rate = mini.media.get_input_audio_samplerate()
        self.out_rate = mini.media.get_output_audio_samplerate()
        if self.in_rate <= 0 or self.out_rate <= 0:
            raise RuntimeError("robot audio is not available")
        self._open = False
        self._until = 0.0

    # -- lifecycle -------------------------------------------------------

    def open(self) -> "RobotAudio":
        if not self._open:
            self.mini.media.start_recording()
            self.mini.media.start_playing()
            self._open = True
            time.sleep(0.3)  # let the pipeline settle before the first push
        return self

    def close(self) -> None:
        if self._open:
            self.mini.media.stop_playing()  # stops the whole pipeline (mic too)
            self._open = False

    def __enter__(self) -> "RobotAudio":
        return self.open()

    def __exit__(self, *exc) -> None:
        self.close()

    # -- speaker (implements speak.Speaker) --------------------------------

    def play(self, audio: np.ndarray, sample_rate: int, wait: bool = True) -> float:
        data = resample(audio, sample_rate, self.out_rate)
        self.mini.media.push_audio_sample(data)
        duration = data.size / self.out_rate
        self._until = max(self._until, time.monotonic()) + duration
        if wait:
            time.sleep(max(0.0, self._until - time.monotonic()) + 0.05)
        return duration

    def stop(self) -> None:
        """Drop queued playback without stopping the pipeline."""
        audio = getattr(self.mini.media, "audio", None)
        if audio is not None and hasattr(audio, "clear_player"):
            audio.clear_player()
        self._until = 0.0

    @property
    def speaking(self) -> bool:
        return time.monotonic() < self._until

    # -- mic --------------------------------------------------------------

    def drain(self, max_s: float = 0.5) -> None:
        """Discard mic audio queued so far (e.g. while the robot was talking).

        The live mic never runs dry, so "read until empty" never ends. Queued
        chunks come back instantly; once a read has to wait for the next live
        chunk, we've caught up.
        """
        deadline = time.monotonic() + max_s
        while time.monotonic() < deadline:
            t = time.monotonic()
            s = self.mini.media.get_audio_sample()
            if s is None or s.size == 0 or time.monotonic() - t > 0.003:
                return

    def record(self, seconds: float, channel: int | None = None, drain_first: bool = True) -> np.ndarray:
        """Read `seconds` of live mic audio. channel=None returns both
        channels, shape (n, 2); an int returns that channel as mono."""
        if drain_first:
            self.drain()
        chunks: list[np.ndarray] = []
        t_end = time.monotonic() + seconds
        while time.monotonic() < t_end:
            s = self.mini.media.get_audio_sample()
            if s is not None and s.size:
                chunks.append(s)
            else:
                time.sleep(0.005)
        if not chunks:
            return np.zeros((0, 2) if channel is None else 0, dtype=np.float32)
        audio = np.concatenate(chunks).astype(np.float32)
        if audio.ndim == 1:
            audio = audio[:, None]
        if channel is None:
            return audio
        return audio[:, min(channel, audio.shape[1] - 1)]
