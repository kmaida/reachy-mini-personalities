"""Optional, local SoundAnalysis for idle reactions and turn evidence."""

import socket
import subprocess
from enum import IntEnum
from pathlib import Path

import numpy as np

HELPER = Path(__file__).resolve().parents[1] / ".build" / "sound-shared"
WINDOW = 32  # VAD frames, 1.024 s at 16 kHz
WINDOW_SAMPLES = 16_384  # fixed PCM input size in sound.swift
TAIL_SAMPLES = 1920  # 120 ms after the last voice, independent of submission time
PAUSE_FRAMES = 8  # 256 ms
COOLDOWN_S = 30


class Sound(IntEnum):
    UNKNOWN = 0
    SPEECH = 1
    MUSIC = 2
    EVENT = 3


class Ambient:
    @classmethod
    def start(cls, motion):
        shared = HELPER.is_file()
        helper = HELPER if shared else HELPER.with_name("sound")
        channel = None
        try:
            channel, child = socket.socketpair()
            with child:
                # Fit a complete window without waiting for the helper to read.
                channel.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 131072)
                child.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 131072)
                channel.setblocking(False)
                process = subprocess.Popen([helper], stdin=child, stdout=child, stderr=subprocess.DEVNULL, env={})
            return cls(motion, channel, process, shared)
        except OSError:
            if channel is not None:
                channel.close()
            return None

    def __init__(self, motion, channel, process, shared=True):
        self.motion, self.channel, self.process = motion, channel, process
        self.clean = 0
        self.shared = shared
        self.frames = []
        self.pending = None
        self.sound = Sound.UNKNOWN
        self.next_at = self.last_frame = 0.0
        self.disabled = False

    def _send(self, samples, now, kind):
        try:
            if self.channel.send(samples) != samples.nbytes:
                raise OSError
            self.pending = now, kind
        except OSError:
            self._disable()

    def submit(self, frames, now):
        """A single turn window. Drop it if the idle request is still running."""
        if self.disabled or not self.shared or self.pending is not None or self.clean <= PAUSE_FRAMES:
            return
        # Limit the copy to a single window plus the pause. The classifier
        # always sees the same 120 ms tail, even when we submit later.
        audio = np.concatenate(frames[-min(self.clean, WINDOW + PAUSE_FRAMES):])
        end = len(audio) - (PAUSE_FRAMES * frames[-1].size - TAIL_SAMPLES)
        samples = audio[max(0, end - WINDOW_SAMPLES):end]
        if samples.size < WINDOW_SAMPLES:
            samples = np.pad(samples, (0, WINDOW_SAMPLES - samples.size))
        self._send(samples, now, "turn")

    def _poll(self, now):
        sent, kind = self.pending
        try:
            result = self.channel.recv(1)
        except BlockingIOError:
            if now - sent < 2:
                return
            raise
        self.pending = None
        if not result or result[0] > 7:
            raise OSError
        if kind == "turn" and now - sent < .16:
            self.sound = Sound(result[0] >> 1)
        elif kind == "idle" and result[0] & 1 and sent >= self.next_at and now - sent < .5:
            self.motion.notice_until = now + .65
            self.next_at = now + COOLDOWN_S
            self.frames.clear()

    def hear(self, frame: np.ndarray | None, now: float, *, eligible=True, voiced=False) -> None:
        """Poll even when idle reactions are inhibited. Only the listener does I/O."""
        if self.disabled:
            if self.process.returncode is None:
                self.process.poll()  # reap a failed worker without waiting
            return
        gap = now - self.last_frame > .2
        self.last_frame = now
        if gap or not eligible:
            self.clean = 0
        if eligible:
            self.clean += 1
        if voiced or not eligible or gap:
            self.sound = Sound.UNKNOWN
            if self.pending is not None and self.pending[1] != "discard":
                # Still drain the byte before accepting another request.
                self.pending = self.pending[0], "discard"
        idle = frame is not None and self.motion.idle and not (self.frames and gap)
        if not idle:
            self.frames.clear()
            self.motion.notice_until = 0
            self.next_at = max(self.next_at, now + .1)
        if self.pending is not None:
            try:
                self._poll(now)
            except OSError:
                self._disable()
                return
        if not idle or now < self.next_at or self.pending is not None:
            return
        self.frames.append(frame.copy())
        if len(self.frames) == WINDOW:
            samples = np.concatenate(self.frames)
            del self.frames[:WINDOW // 2]
            if np.max(np.abs(samples)) > .01:
                self._send(samples, now, "idle")

    def _disable(self) -> None:
        self.disabled = True
        self.sound = Sound.UNKNOWN
        self.channel.close()
        self.frames.clear()
        if self.process.poll() is None:
            self.process.kill()

    def close(self) -> None:
        self._disable()
        self.process.wait()
