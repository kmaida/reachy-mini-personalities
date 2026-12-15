"""Optional, local SoundAnalysis for an idle antenna twitch. No path to a turn."""

import socket
import subprocess
from pathlib import Path

import numpy as np

HELPER = Path(__file__).resolve().parents[1] / ".build" / "sound"
WINDOW = 32  # 512-sample VAD frames, 1.024 s at 16 kHz
COOLDOWN_S = 30


class Ambient:
    @classmethod
    def start(cls, motion):
        channel = None
        try:
            channel, child = socket.socketpair()
            with child:
                # Fit a complete window without waiting for the helper to read.
                channel.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 131072)
                child.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 131072)
                channel.setblocking(False)
                process = subprocess.Popen([HELPER], stdin=child, stdout=child, stderr=subprocess.DEVNULL, env={})
            return cls(motion, channel, process)
        except OSError:
            if channel is not None:
                channel.close()
            return None

    def __init__(self, motion, channel, process):
        self.motion, self.channel, self.process = motion, channel, process
        self.frames = []
        self.pending = None
        self.next_at = self.last_frame = 0.0

    def hear(self, frame: np.ndarray | None, now: float) -> None:
        """Listener thread. None breaks the window and invalidates outstanding work."""
        gap = now - self.last_frame
        self.last_frame = now
        if frame is None or not self.motion.idle or (self.frames and gap > .2):
            self.frames.clear()
            self.motion.notice_until = 0
            self.next_at = max(self.next_at, now + .1)
            return
        if now < self.next_at:
            return
        try:
            if self.pending is not None:
                try:
                    result = self.channel.recv(1)
                except BlockingIOError:
                    if now - self.pending < 2:
                        return
                    raise
                if not result:
                    raise EOFError
                sent, self.pending = self.pending, None
                if result == b"\x01" and sent >= self.next_at and now - sent < .5:
                    self.motion.notice_until = now + .65
                    self.next_at = now + COOLDOWN_S
                    self.frames.clear()
                    return
            frames = self.frames
            frames.append(frame.copy())
            if len(frames) == WINDOW:
                samples = np.concatenate(frames)
                del frames[:WINDOW // 2]
                if np.max(np.abs(samples)) > .01:
                    if self.channel.send(samples) != samples.nbytes:
                        raise OSError
                    self.pending = now
        except (OSError, EOFError):
            self.frames.clear()
            self.channel.close()
            self.next_at = float("inf")

    def close(self) -> None:
        self.next_at = float("inf")
        self.channel.close()
        self.frames = []
        if self.process.poll() is None:
            self.process.kill()
        self.process.wait()
