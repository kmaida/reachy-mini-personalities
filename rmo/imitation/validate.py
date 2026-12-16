"""Offline final-command and SDK audit. Starts no SDK clients or devices."""
from collections import Counter
import json
import math
from types import SimpleNamespace

import numpy as np
from scipy.spatial.transform import Rotation

from phase1b.motion_validation import Track, IK, HZ, margin
from rmo_chat.motion import Motion, angle_between, create_head_pose, _turned
from rmo_chat.imitation_engine import Curve, compile_move, retime
from rmo_chat.teach import example


class Fixture:
    def __init__(self, pose):
        self.pose = pose
        self.calls = 0

    def set_target(self, head, antennas, body_yaw):
        self.pose = head, np.array(antennas), body_yaw
        self.calls += 1

    def get_current_head_pose(self):
        return self.pose[0]

    def get_current_joint_positions(self):
        return [self.pose[2]], self.pose[1]


def dance_example():
    # Simultaneous yaw, nod and tilt, with peaks at different times.
    t = np.linspace(0., 6., 61)
    tracks = np.stack([np.sin(np.pi * np.clip((t - start)/2.8, 0., 1.))**2
                       for start in (.6, 1.6, 2.6)], axis=1)
    tracks[abs(tracks) < 1e-10] = 0.
    tracks /= np.linalg.norm(tracks, axis=1).max()
    return Curve("dance", 6., tuple(map(tuple, tracks.tolist())))


def audit(lengths=(6., 7.5, 9.), cuts=(None, .226, .33, .375, .60, .65, .75)):
    counts, warnings, extrema = Counter(), Counter(), {}
    for tag in ("nod", "shake", "tilt", "dance"):
        for length in ((*lengths, 15.) if tag == "dance" else lengths):
            curve = dance_example() if tag == "dance" else example(tag)
            move = compile_move(retime(curve, length), replay=True)
            for yaw, pitch, roll in ((0,0,0), (28,7,-5), (-33,-9,4), (48,0,0)):
                for cut in cuts:
                    track = Track()
                    angles = []
                    y = math.radians(yaw)
                    h = _turned(create_head_pose(pitch=pitch, roll=roll), y)
                    fixture = Fixture((h, np.array([-.4, .55]), y))
                    track.pose = fixture.pose
                    track.joints = np.r_[IK.ik(h, y), fixture.pose[1]]
                    body = Motion(fixture, gentle=True, follow_faces=False, face_voices=False)
                    body.listen()
                    body._face_target = -.6
                    body.expression(1., .8)
                    win = body.reserve_lesson(move, 100.)
                    # Track.tick checks exactly the pose written to the fake SDK.
                    sink = SimpleNamespace(gentle=True, step=lambda *args: fixture.pose)
                    for frame in range(math.ceil((win.deadline - 100) * HZ)):
                        now = 100 + frame / HZ
                        if win.ready and win.started is None:
                            win.start(now)
                        if cut and win.started and now - win.started >= length * cut:
                            body.cancel()
                            before = fixture.calls
                            body._lesson_tick(win, now, fixture.pose)
                            assert win.cancelled and fixture.calls == before
                            counts["interrupted"] += 1
                            break
                        body._lesson_tick(win, now, fixture.pose)
                        assert not win.cancelled and fixture.calls == frame + 1
                        metrics = {}
                        warnings.update(track.tick(sink, fixture.pose, 1., metrics))
                        if metrics.get('head_deg_s2', 0.) > 650.01:
                            warnings['acceleration'] += 1
                        for key, value in metrics.items():
                            op = min if key.startswith('min') else max
                            extrema[key] = float(op(extrema.get(key, value), value))
                        if win.started is not None:
                            elapsed = min(move.duration, now - win.started)
                            target = move.evaluate(elapsed)
                            if cut is None:
                                rotation = Rotation.from_matrix(fixture.pose[0][:3, :3])
                                angles.append(rotation.as_rotvec(degrees=True))
                            assert math.degrees(angle_between(target[0], fixture.pose[0])) < .01
                            assert abs(fixture.pose[2] - target[2]) < 1e-8 and margin(fixture.pose[0]) >= 0
                            np.testing.assert_allclose(target[1], fixture.pose[1], atol=1e-8)
                        counts['ticks'] += 1
                        if win.finished:
                            span = float(np.ptp(angles, axis=0).max())
                            key = f"min_{tag}_range_deg"
                            extrema[key] = min(extrema.get(key, span), span)
                            if span < {"shake": 13.95, "dance": 6.}.get(tag, 6.98):
                                warnings["small_range"] += 1
                            counts['complete'] += 1
                            break
                    else:
                        raise AssertionError('unfinished playback')
                    body.release_lesson(win)
                    assert body.idle and body._queued is None and body._move is None
                    for tick in range(40):
                        # Return through the ordinary idle controller after release.
                        want, ease = body._want(now + (tick+1)/HZ)
                        metrics = {}
                        warnings.update(track.tick(body, want, ease, metrics))
                        counts["recovery_ticks"] += 1
                        key = "cancel_deg_s2" if cut else "recovery_deg_s2"
                        accel = metrics.get("head_deg_s2", 0.)
                        extrema[key] = float(max(extrema.get(key, 0.), accel))
                        if accel > 650.01:
                            warnings[key] += 1
    return dict(hz=HZ, counts=counts, warnings=warnings, extrema=extrema)


if __name__ == "__main__":
    result = audit()
    print(json.dumps(result, indent=2))
    if result['warnings']:
        raise SystemExit(1)
