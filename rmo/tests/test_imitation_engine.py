"""Synthetic detector output only. No robot client, frames or identity files."""

import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from scipy.spatial.transform import Rotation

from rmo_chat.imitation_engine import Curve, Store, compile_move, observe, retime


def pulse(t, start=.7, width=1.2):
    return np.sin(np.pi * np.clip((t - start) / width, 0, 1)) ** 2


def sample(x=0, y=0, angle=0, span=75, center=(250, 180)):
    c, s = np.cos(angle), np.sin(angle)
    a, b, n = np.array([[-.5, 0], [.5, 0], [x, .45+y]]) @ [[c, s], [-s, c]] * span + center
    return SimpleNamespace(score=.95, right_eye=a, left_eye=b, nose=n)


def clip(fn=lambda t: dict(y=.18 * pulse(t)), seconds=3):
    return [(100 + i/10, [sample(**fn(i/10))]) for i in range(10 * seconds + 1)]


class Timing(unittest.TestCase):
    def test_fast_slow_uneven_double(self):
        for peaks in [[(.6, .8)], [(.7, 2.6)], [(.6, 1.4), (2.7, .8)]]:
            with self.subTest(peaks=peaks):
                seq = clip(lambda t: dict(y=.18 * sum(pulse(t, a, b) for a, b in peaks)), 5)
                curve = observe(seq)
                self.assertEqual((curve.gesture, curve.duration, len(curve.shape)), ("nod", 5, 51))
                move = compile_move(curve)
                angles = np.array([move.degrees(t) for t in np.arange(251) / 50])
                edges = np.diff((angles > 1e-8).astype(int))
                for threshold, expected in [(1, [a for a, _ in peaks]), (-1, [a+b for a, b in peaks])]:
                    np.testing.assert_allclose(np.where(edges == threshold)[0] / 50, expected, atol=.1)
                for a, b in peaks:
                    segment = angles[round(50 * a):round(50 * (a+b))]
                    self.assertAlmostEqual(segment.argmax() / 50, b/2, delta=.1)

    def test_held_tilt_and_small_timing_jitter(self):
        seq = clip(lambda t: dict(angle=.2 * np.clip(min(t-.6, 3.2-t) / .6, 0, 1)), 4)
        seq = [(t + (.009 * np.sin(i) if 0 < i < 40 else 0.), f) for i, (t, f) in enumerate(seq)]
        curve = observe(seq)
        self.assertEqual(curve.gesture, "tilt")
        held = np.flatnonzero(np.array(curve.shape) > .95)
        np.testing.assert_allclose(held[[0, -1]], [12, 26], atol=1)

    def test_mirror_sign_single_axis_neutral_and_rates(self):
        for i, gesture, seq, sign, amplitude in [
            (0, "tilt", clip(lambda t: dict(angle=.18 * pulse(t))), 1, 7),
            (1, "nod", clip(lambda t: dict(y=-.18 * pulse(t))), -1, 7),
            (2, "shake", clip(lambda t: dict(x=.2 * pulse(t) - .14 * pulse(t, 2.1)), 4), -1, 7),
        ]:
            curve = observe(seq)
            self.assertEqual(curve.gesture, gesture)
            move = compile_move(curve)
            self.assertAlmostEqual(move.degrees(1.3), sign * amplitude)
            if gesture == "shake":
                self.assertAlmostEqual(move.degrees(2.7), 4.9)
            values = []
            for t in np.arange(-1, 50 * move.duration + 2) / 50:
                head, antennas, yaw = move.evaluate(t)
                np.testing.assert_allclose(antennas, [-.6, .6])
                np.testing.assert_array_equal(head[:3, 3], 0)
                self.assertEqual(yaw, 0.)
                angles = Rotation.from_matrix(head[:3, :3]).as_euler("xyz", degrees=True)
                np.testing.assert_allclose(np.delete(angles, i), 0, atol=1e-10)
                values.append(angles[i])
                if t <= .4 or t >= move.duration - .4:
                    self.assertAlmostEqual(values[-1], 0)
            self.assertLessEqual(max(abs(np.diff(values))) * 50, 40)
            self.assertLessEqual(max(abs(np.diff(values, 2))) * 2500, 650)

    def test_retime_preserves_knots_and_checks_limits(self):
        original = observe(clip())
        slower = retime(original, 6)
        self.assertEqual(slower.shape, original.shape)
        self.assertEqual(compile_move(slower).degrees(2.6), 7)
        for seconds in (1., 9.1, float("nan"), True):
            self.assertRaises(ValueError, retime, original, seconds)
        shorter_pause = observe(clip(lambda t: dict(y=.18 * pulse(t, .6))))
        self.assertRaises(ValueError, retime, shorter_pause, 2.)
        abrupt = Curve("nod", 3, (0.,)*12 + (1.,)*5 + (0.,)*14)
        self.assertRaises(ValueError, compile_move, abrupt)


class Invalid(unittest.TestCase):
    def test_timestamps(self):
        for bad in [101.2, 101.1, 101.36, float("inf"), float("nan"), "101.3", None]:
            seq = clip()
            seq[13] = bad, seq[13][1]
            self.assertRaises(ValueError, observe, seq)
        seq = clip()
        del seq[11]
        self.assertRaises(ValueError, observe, seq)
        self.assertRaises(ValueError, observe, clip(seconds=7))
        self.assertRaises(ValueError, observe, clip(seconds=1))
        self.assertRaises(ValueError, observe, [(t + .016 * (-1)**i, f) for i, (t, f) in enumerate(clip())])

    def test_bad_frame_never_interpolated(self):
        for faces in [[], [sample(), sample()], [sample(span=29)], [sample(span=-80)], [None]]:
            seq = clip()
            seq[13] = 101.3, faces
            self.assertRaises(ValueError, observe, seq)
        for attr, value in [("score", .79), ("score", float("nan")), ("score", True),
                            ("nose", [12, float("inf")]), ("left_eye", [1e10, 100]),
                            ("right_eye", ["x", 50]), ("nose", [0, 0, 0])]:
            seq = clip()
            setattr(seq[10][1][0], attr, value)
            self.assertRaises(ValueError, observe, seq)

    def test_confounds(self):
        for fn in [
            lambda t: {},
            lambda t: dict(y=.04 * np.sin(28*t)),
            lambda t: dict(x=.18 * pulse(t)),
            lambda t: dict(y=.18 * pulse(t), angle=.15 * pulse(t)),
            lambda t: dict(y=.18 * pulse(t), span=75 + t*5),
            lambda t: dict(y=.18 * pulse(t), center=(250+t*11, 180)),
            lambda t: dict(y=.19 if .8 < t < 1.7 else 0),
            lambda t: dict(y=.18 * pulse(t, .05)),
            lambda t: dict(y=.18 * pulse(t, 2)),
        ]:
            self.assertRaises(ValueError, observe, clip(fn))


class Library(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "private" / "examples.json"
        self.store = Store(self.path)
        self.curve = observe(clip())

    def test_lifecycle(self):
        self.assertEqual(self.store.list(), [])
        self.assertFalse(self.path.parent.exists())
        entry = self.store.save(" Test ", self.curve)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(Store(self.path).get(entry.id), entry)
        self.assertEqual(entry.name, "Test")
        for name in ("TEST", " ", "secret\n", "x"*49, None):
            self.assertRaises(ValueError, self.store.save, name, self.curve)
        for rev in (None, 0, True, 1.0, 2):
            self.assertRaises(ValueError, self.store.save, "New", self.curve, replace_id=entry.id, revision=rev)
        updated = self.store.save("New", retime(self.curve, 4), replace_id=entry.id, revision=1)
        self.assertEqual(updated, replace(entry, name="New", revision=2, curve=retime(self.curve, 4)))
        self.assertRaises(ValueError, self.store.delete, entry.id, 1)
        self.store.delete(entry.id, 2)
        self.assertRaises(ValueError, Store(self.path).get, entry.id)
        self.assertEqual(Store(self.path).list(), [])

    def test_failed_commit_preserves_previous_snapshot(self):
        self.store.save("Example", self.curve)
        original = self.path.read_bytes()
        with patch("os.replace", side_effect=OSError):
            self.assertRaises(OSError, self.store.save, "Second", self.curve)
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_same_revision_only_wins_once(self):
        entry = self.store.save("First", self.curve)

        def save(name):
            try:
                Store(self.path).save(name, self.curve, replace_id=entry.id, revision=1)
                return True
            except ValueError:
                return False

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(save, ["Second", "Third"])), 1)
        self.assertEqual(self.store.get(entry.id).revision, 2)

    def test_every_read_revalidates(self):
        entry = self.store.save("Private", self.curve)
        original = self.path.read_bytes()
        for field, value in [("id", "id"), ("revision", True), ("name", ""), ("gesture", "turn"),
                             ("duration", float("inf")), ("duration", "3"), ("duration", 9.01),
                             ("shape", []), ("shape", [0]*31), ("shape", [False]*31),
                             ("shape", [1]*31), ("shape", [0]*12 + [1]*5 + [0]*14)]:
            data = json.loads(original)
            item = data["entries"][0]
            (item if field in item else item["curve"])[field] = value
            self.path.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "^Invalid demonstration library"):
                self.store.get(entry.id)
        for raw in ["{", "null", '{"version":1,"version":1,"entries":[]}', '{"version":2,"entries":[]}']:
            self.path.write_text(raw)
            self.assertRaises(ValueError, self.store.save, "Test", self.curve)
            self.assertEqual(self.path.read_text(), raw)
