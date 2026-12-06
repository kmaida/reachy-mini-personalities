"""Simple body language, in its own thread so it never delays speech.

  listening: head level, antennas up a little, attentive
  thinking:  head tilted, one antenna raised, a small antenna fidget
  speaking:  small nods and antenna sways while audio is playing

Antenna angles are radians, [right, left]. `goto_target` blocks until the move
ends, so each state is a short loop of small moves. body_yaw=None keeps the
body still.
"""

from __future__ import annotations

import logging
import threading

from reachy_mini.utils import create_head_pose

log = logging.getLogger("rmo.motion")

LISTENING, THINKING, SPEAKING, STILL = "listening", "thinking", "speaking", "still"


class Motion:
    def __init__(self, mini):
        self.mini = mini
        self.state = STILL
        self._changed = threading.Event()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, name="rmo-motion", daemon=True)

    def start(self) -> "Motion":
        self._thread.start()
        return self

    def set(self, state: str) -> None:
        if state != self.state:
            self.state = state
            self._changed.set()

    def stop(self) -> None:
        self._stop.set()
        self._changed.set()
        self._thread.join(timeout=3)

    def _go(self, duration: float, **kw) -> None:
        self.mini.goto_target(duration=duration, body_yaw=None, **kw)

    def _loop(self) -> None:
        step = 0
        while not self._stop.is_set():
            self._changed.clear()
            state = self.state
            try:
                if state == LISTENING:
                    self._go(0.5, head=create_head_pose(), antennas=[0.15, -0.15])
                    self._changed.wait()
                elif state == THINKING:
                    if step == 0:
                        self._go(0.4, head=create_head_pose(roll=10, pitch=-6), antennas=[0.2, -0.6])
                    side = 0.35 if step % 2 else 0.15
                    self._go(0.35, antennas=[side, -0.6])
                elif state == SPEAKING:
                    up = step % 2 == 0
                    self._go(
                        0.35,
                        head=create_head_pose(pitch=-4 if up else 3, roll=3 if step % 4 < 2 else -3),
                        antennas=[0.4, -0.4] if up else [0.1, -0.1],
                    )
                else:
                    self._changed.wait()
            except Exception as e:  # motion is decoration: never let it take the app down
                log.warning("motion failed: %s", e)
                self._changed.wait(1.0)
            step = 0 if self._changed.is_set() else step + 1
