"""Offline feasibility sketch. No camera, recognition, identity store or robot client.

Input is a short fixed-rate sequence of detector results with a neutral pause
at each end. Return a gesture description for review, never a motor command.
The ratios are proxies for motion, not calibrated human pose angles.
"""
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Example:
    gesture: str
    seconds: float
    # Relative timing and direction, unitless. No image or face dimensions.
    shape: tuple[float, ...]


def observe(frames, hz=10):
    if not 8 <= hz <= 30 or not 2 * hz <= len(frames) <= 6 * hz:
        return None
    points = []
    for frame in frames:
        if len(frame) != 1:
            return None
        face = frame[0]
        if not .8 <= face.score <= 1:
            return None
        a, b, nose = np.array([face.right_eye, face.left_eye, face.nose], dtype=float)
        d = b - a
        span = np.linalg.norm(d)
        if not np.isfinite(span) or span < 30 or d[0] <= 0:
            return None
        axis = d / span
        rel = (nose - (a+b)/2) / span
        points.append([rel @ axis, rel @ [-axis[1], axis[0]], np.arctan2(*axis[::-1])])
    x = np.array(points)
    if not np.isfinite(x).all():
        return None
    rest = round(.4 * hz)
    x -= np.median(x[:rest], axis=0)
    if np.max(abs(x[:rest])) > .04 or np.max(abs(x[-rest:])) > .05 or np.max(abs(np.diff(x, axis=0))) > .14:
        return None
    x = (x[:-2] + 2*x[1:-1] + x[2:]) / 4
    size = np.max(abs(x), axis=0)
    main = size.argmax()
    if size[main] < .09 or np.partition(size, 1)[1] > .55 * size[main]:
        return None
    signal = x[:, main] / size[main]
    if (abs(signal) > .55).sum() < .25 * hz:
        return None
    # Shake requires both directions. A single turn is a different gesture.
    if main == 0 and not (signal.min() < -.45 and signal.max() > .45):
        return None
    return Example(("shake", "nod", "tilt")[main], len(frames)/hz, tuple(np.round(signal, 3)))
