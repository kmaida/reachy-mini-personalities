"""The robot's mic and speaker, opened once per session.

The SDK (reachy-mini 1.16.0) runs the mic and the speaker in ONE GStreamer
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
A line played with `hold` (a timer coming due) is the exception: `stop()` leaves
it alone, so it is said to the end whoever talks over it.

RMO's turn begins when the app starts on its answer, not with its first sound:
while the app is `answering`, the listener calls `stop()` for a voice in a
silence too (RMO is thinking, making its first sentence, or waiting on a
search), and `play()` then keeps that answer off the speaker the same way.
"""

from __future__ import annotations

import threading
import time
from contextlib import suppress
from typing import TYPE_CHECKING

import numpy as np

from audio import resample

if TYPE_CHECKING:
    from reachy_mini import ReachyMini

# The room still carries RMO's voice for a moment after the last queued sample
# (the pipeline's own delay, about 0.15 s, plus the room).
ECHO_TAIL_S = 0.4


def _playback_gain(audio):
    """Control just the SDK appsrc → queue → audiomixer input, before playback starts."""
    try:
        queue = audio._appsrc.get_static_pad("src").get_peer().get_parent_element()
        pad = queue.get_static_pad("src").get_peer()
        if (queue.get_factory().get_name() != "queue" or pad.get_parent_element() != audio._mixer
                or pad.props.volume != 1.0 or pad.get_control_binding("volume") is not None):
            return None
        import gi
        gi.require_version("GstController", "1.0")
        from gi.repository import GstController

        curve = GstController.InterpolationControlSource.new()
        curve.props.mode = GstController.InterpolationMode.LINEAR
        binding = GstController.DirectControlBinding.new_absolute(pad, "volume", curve)
        if pad.add_control_binding(binding):
            return pad, curve, binding
    except Exception:
        return None  # optional, SDK internals and plugins vary


class RobotAudio:
    _gain = None
    _ducked = False
    _answering = False

    def __init__(self, mini: "ReachyMini"):
        self.mini = mini
        self.in_rate = mini.media.get_input_audio_samplerate()
        self.out_rate = mini.media.get_output_audio_samplerate()
        if self.in_rate <= 0 or self.out_rate <= 0:
            raise RuntimeError("robot audio is not available")
        self._lock = threading.Lock()
        self._until = 0.0
        self.stopped = False  # someone interrupted; set by stop(), cleared by resume()
        self.hold = False  # a line is playing that stop() must leave alone; cleared by release()
        self.stopped_at = 0.0

    # -- lifecycle -------------------------------------------------------

    def open(self) -> "RobotAudio":
        self._gain = _playback_gain(getattr(self.mini.media, "audio", None))
        self.mini.media.start_recording()
        self.mini.media.start_playing()
        time.sleep(0.3)  # let the pipeline settle before the first push
        return self

    def close(self) -> None:
        self.mini.media.stop_playing()  # stops the whole pipeline (mic too)
        self._remove_gain()

    def _remove_gain(self) -> None:
        if self._gain is not None:
            pad, _, binding = self._gain
            self._gain, self._ducked = None, False
            with suppress(Exception):
                pad.remove_control_binding(binding)
                pad.props.volume = 1.0

    # -- speaker -----------------------------------------------------------

    def duck(self, active: bool) -> None:
        """Schedule a short gain ramp on the mixer clock. No streaming callbacks,
        sleeps or queue changes. Even a stalled listener leaves a return to unity."""
        if self._gain is None or active == self._ducked:
            return
        with self._lock:
            if active and (self.hold or self.stopped or not self.answering or not self.speaking):
                return
            pad, curve, _ = self._gain
            try:
                now = self.mini.media.audio._appsrc.get_current_running_time()
                curve.unset_all()
                points = ((40, 0.4), (160, 0.4), (200, 1.0)) if active else ((40, 1.0),)
                for ms, gain in ((0, pad.props.volume), *points):
                    if not curve.set(now + ms * 1_000_000, gain):
                        self._remove_gain()
                        return
                self._ducked = active
            except Exception:
                self._remove_gain()

    def play(self, audio: np.ndarray, sample_rate: int, hold: bool = False) -> tuple[float, float] | None:
        """Queue audio behind what's already queued. Returns when it starts and
        ends (time.monotonic()), or None if RMO has been interrupted. With
        `hold` it plays whatever happened a moment ago, and stop() does
        nothing until release()."""
        data = resample(audio, sample_rate, self.out_rate)
        with self._lock:
            if hold:
                self.hold, self.stopped = True, False
            elif self.stopped:
                return None
            self.mini.media.push_audio_sample(data)
            start = max(self._until, time.monotonic())
            self._until = start + data.size / self.out_rate
            return start, self._until

    @property
    def answering(self) -> bool:
        return self._answering

    @answering.setter
    def answering(self, value: bool) -> None:
        # End the answer and accept a stop in a definite order. Otherwise
        # the listener can mark speech as interrupting after a quiet verdict.
        with self._lock:
            self._answering = value

    def stop(self) -> bool:
        """Someone interrupted: drop queued playback, and refuse more until
        resume(). Recheck under the lock in case the answer ended since
        the listener saw speech."""
        with self._lock:
            if self.stopped or self.hold or not (self.answering or self.echoing):
                return False
            self.stopped_at = time.monotonic()
            self.stopped = True
            self.mini.media.audio.clear_player()
            self._until = 0.0
            return True

    def resume(self) -> None:
        with self._lock:
            self.stopped = False

    def release(self) -> None:
        """The held line is over."""
        self.hold = False

    @property
    def speaking(self) -> bool:
        return time.monotonic() < self._until

    @property
    def quiet_since(self) -> float:
        """When the speaker last went quiet (time.monotonic()): now, while it
        is still playing, and long ago once RMO has been stopped."""
        return min(self._until, time.monotonic())

    def quiet_in(self) -> float:
        """Seconds until the speaker has played all that is queued; zero or
        less once it has."""
        return self._until - time.monotonic()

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
