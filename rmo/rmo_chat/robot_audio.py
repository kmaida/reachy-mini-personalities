"""The robot's mic and speaker, opened once per session.

The SDK (reachy-mini 1.15.1) runs the mic and the speaker in ONE GStreamer
pipeline: `start_recording()` and `start_playing()` both set it PLAYING, and
`stop_recording()` / `stop_playing()` both set it to NULL, stopping both
directions. On this Mac, restarting that pipeline after the first start sent
playback to the MacBook's speakers instead of the robot (seen 2026-12-05, in
Mystery Night, where this file began).

So, like Pollen's conversation app, we start the pipeline once, leave it
running for the whole session, and stop it once at the end. The app's thread
plays; the listener thread reads the mic and, when someone talks over RMO,
calls `stop()`, which empties the speaker within about 50 ms (the SDK's
`clear_player()`; later playback still comes out of the robot, checked
2026-12-06). After `stop()`, `play()` does nothing until `resume()`, so a
sentence that was still being made can't start playing after the interruption.
"""

from __future__ import annotations

import threading
import time
from typing import TYPE_CHECKING

import numpy as np

from audio import resample

if TYPE_CHECKING:
    from reachy_mini import ReachyMini

# The room still carries RMO's voice for a moment after the last queued sample
# (the pipeline's own delay, about 0.15 s, plus the room).
ECHO_TAIL_S = 0.4


class RobotAudio:
    def __init__(self, mini: "ReachyMini"):
        self.mini = mini
        self.in_rate = mini.media.get_input_audio_samplerate()
        self.out_rate = mini.media.get_output_audio_samplerate()
        if self.in_rate <= 0 or self.out_rate <= 0:
            raise RuntimeError("robot audio is not available")
        self._open = False
        self._lock = threading.Lock()
        self._until = 0.0
        self.stopped = False  # someone interrupted; set by stop(), cleared by resume()
        self.stopped_at = 0.0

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

    # -- speaker -----------------------------------------------------------

    def play(self, audio: np.ndarray, sample_rate: int) -> tuple[float, float] | None:
        """Queue audio behind what's already queued. Returns when it starts and
        ends (time.monotonic()), or None if RMO has been interrupted."""
        data = resample(audio, sample_rate, self.out_rate)
        with self._lock:
            if self.stopped:
                return None
            self.mini.media.push_audio_sample(data)
            start = max(self._until, time.monotonic())
            self._until = start + data.size / self.out_rate
            return start, self._until

    def stop(self) -> None:
        """Someone interrupted: drop queued playback, and refuse more until resume()."""
        with self._lock:
            if self.stopped:
                return
            self.stopped, self.stopped_at = True, time.monotonic()
            self.mini.media.audio.clear_player()
            self._until = 0.0

    def resume(self) -> None:
        self.stopped = False

    @property
    def speaking(self) -> bool:
        return time.monotonic() < self._until

    @property
    def echoing(self) -> bool:
        """RMO's voice is playing or still in the air."""
        return time.monotonic() < self._until + ECHO_TAIL_S

    # -- mic --------------------------------------------------------------

    def read(self) -> np.ndarray | None:
        """The next chunk from the live mic, mono float32 at in_rate, or None
        if there isn't one yet. (The chip's two channels are the same signal.)"""
        chunk = self.mini.media.get_audio_sample()
        if chunk is None or chunk.size == 0:
            return None
        chunk = np.asarray(chunk, dtype=np.float32)
        return chunk.mean(axis=1) if chunk.ndim == 2 else chunk
