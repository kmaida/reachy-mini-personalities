"""Measure candidate and deployed gentle command envelopes. No robot client."""
import json
import os
from unittest.mock import patch

import numpy as np
from scipy.spatial.transform import Rotation

from rmo_chat import motion, moves


def measure(move, axis, refined):
    with patch.dict(os.environ, RMO_PHASE_1B1=str(int(refined))):
        body = motion.Motion(None, face_voices=False, follow_faces=False, gentle=True)
    body.set(motion.SPEAKING)
    body._queued = move, 100.
    pose = np.eye(4), np.array([-.6, .6]), 0.
    angles = [0.]
    for t in np.arange(0, move.duration - .001, 1/motion.RATE_HZ):
        want, ease = body._want(100. + t)
        pose = body.step(pose, want, ease)
        angles.append(Rotation.from_matrix(pose[0][:3, :3]).as_euler("xyz", degrees=True)[axis])
    return round(float(np.ptp(angles)), 2)


def compare():
    library = moves.Moves()
    result = {}
    for tag in ("yes", "no", "look up", "look down", "look left", "look right"):
        axis = 1 if tag in ("yes", "look up", "look down") else 2
        for label, move in library._options[tag]:
            old, new = [measure(move, axis, flag) for flag in (False, True)]
            result[label] = dict(tag=tag, axis="pitch" if axis == 1 else "yaw", old=old, new=new)
            assert new > old and new > 12
    return result


if __name__ == "__main__":
    print(json.dumps(compare(), indent=2))
