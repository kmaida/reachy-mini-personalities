"""Offline release check for complete intentional gestures from neutral at 50 Hz."""
import json
import os
from unittest.mock import patch

import numpy as np
from scipy.spatial.transform import Rotation

from rmo_chat import motion, moves


def measure(move):
    body = motion.Motion(None, face_voices=False, follow_faces=False, gentle=True)
    body.set(motion.SPEAKING)
    body._queued = move, 100.
    pose = np.eye(4), np.array([-.6, .6]), 0.
    angles, positions = [np.zeros(3)], [np.zeros(3)]
    for elapsed in np.arange(0, move.duration - .001, 1 / motion.RATE_HZ):
        pose = body.step(pose, *body._want(100 + elapsed))
        positions.append(pose[0][:3, 3] * 1000)
        angles.append(Rotation.from_matrix(pose[0][:3, :3]).as_euler("xyz", degrees=True))
    return float(np.ptp(angles, axis=0).max()), float(np.ptp(positions, axis=0).max())


def audit():
    rows = []
    with patch.dict(os.environ, RMO_PHASE_1B1="1"):
        for tag, choices in moves.Moves()._options.items():
            for label, move in choices:
                with patch.dict(moves._ACCENTS, {}, clear=True):
                    before, _ = measure(move)
                degrees, mm = measure(move)
                if degrees < 11 and mm < 20:
                    raise AssertionError(f"{label} below the deliberate gesture minimum")
                rows.append(dict(tag=tag, recording=label, previous_deg=round(before, 2),
                                 range_deg=round(degrees, 2), shift_mm=round(mm, 2)))
    if len(rows) != 53:
        raise AssertionError("Expected all 53 cached movements")
    return sorted(rows, key=lambda row: row["previous_deg"])


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
