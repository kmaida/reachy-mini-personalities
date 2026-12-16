"""Exclusive teaching window driven by Motion's existing 50 Hz writer."""
import math
from dataclasses import dataclass

import numpy as np

from .motion import angle_between, clear_of_lip, linear_pose_interpolation


def neutral():
    return np.eye(4), np.array([-.6, .6]), 0.


def close(a, b, degrees=1.5):
    return (angle_between(a[0], b[0]) < math.radians(degrees)
            and np.linalg.norm(a[0][:3, 3] - b[0][:3, 3]) < .002
            and abs(a[2] - b[2]) < math.radians(degrees))


@dataclass
class Window:
    move: object | None
    deadline: float
    origin: tuple | None = None
    steady_since: float | None = None
    ready: bool = False
    started: float | None = None
    final_command: bool = False
    finished: bool = False
    cancelled: bool = False
    previous: float | None = None
    approach: float = 0.
    first: float = 0.

    def start(self, now):
        if not self.ready or self.cancelled or self.started is not None or self.move is None:
            raise ValueError("The robot is not ready.")
        self.started = now

    def step(self, now, measured, pose, ease):
        if self.finished:
            return None
        if (self.cancelled or now >= self.deadline or
                (self.previous is not None and now - self.previous > .10)):
            self.cancelled = True
            return None
        self.previous = now
        if (not all(np.isfinite(value).all() for value in measured)
                or not np.array_equal(clear_of_lip(measured[0]), measured[0])):
            self.cancelled = True
            return None
        if self.origin is None:
            self.origin = measured
            pose = measured
            self.first = now
            if self.move is not None and not close(measured, neutral(), .1):
                distance = max(math.degrees(angle_between(measured[0], np.eye(4))),
                               math.degrees(abs(measured[2])))
                self.approach = max(.8, distance / 18., np.linalg.norm(measured[0][:3, 3]) / .02)
                if self.approach > 3.2:
                    self.cancelled = True
                    return None
        if self.move is None:
            # Freeze exactly where tracking let go. Never reposition for a capture.
            if not close(measured, self.origin, 1.0):
                self.cancelled = True
                return None
            target = self.origin
        else:
            target = neutral()
        if self.started is None:
            if self.approach and now - self.first < self.approach:
                # Quintic ease-in/out avoids a step in velocity on a turn back to neutral.
                u = (now - self.first) / self.approach
                k = u**3 * (10 + u * (-15 + 6*u))
                h, a, y = self.origin
                initial = linear_pose_interpolation(h, target[0], k)
                return ease(pose, (initial, a + k*(target[1]-a), y*(1-k)), 1.)
            if close(measured, target) and close(pose, target, .25):
                if self.steady_since is None:
                    self.steady_since = now
                self.ready = now - self.steady_since >= .35
            else:
                self.ready = False
                self.steady_since = None
            return pose if self.move is None else ease(pose, target, .15)

        # Abort if the cached head no longer follows our last replay target.
        if not close(measured, pose, 3.):
            self.cancelled = True
            return None
        elapsed = now - self.started
        if elapsed < self.move.duration:
            target = self.move.evaluate(max(0., elapsed))
        elif elapsed >= self.move.duration + .4:
            if not close(measured, target):
                self.cancelled = True
                return None
            self.final_command = True
        command = ease(pose, target, 1.)
        if angle_between(command[0], target[0]) > math.radians(.05):
            # A delayed tick would clip the reviewed path. Never catch up at speed.
            self.cancelled = True
            return None
        return command
