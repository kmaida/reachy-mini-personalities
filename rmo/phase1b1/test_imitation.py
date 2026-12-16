import unittest
from types import SimpleNamespace

import numpy as np

from .imitation import observe


def clip(axis):
    result = []
    for i in range(32):
        phase = np.clip((i-5)/20, 0, 1)
        swing = .18 * np.sin(2*np.pi*phase)
        x, y, angle = [swing if k in axis else 0 for k in range(3)]
        c, s = np.cos(angle), np.sin(angle)
        a, b, n = (np.array([[-.5, 0], [.5, 0], [x, .45+y]]) @ [[c, s], [-s, c]]
                   * (62+i) + [170+i, 120-i])
        result.append([SimpleNamespace(right_eye=a, left_eye=b, nose=n, score=.95)])
    return result


class Synthetic(unittest.TestCase):
    def test_clean_gestures_and_timing(self):
        for i, label in enumerate(("shake", "nod", "tilt")):
            sample = observe(clip([i]))
            self.assertEqual(sample.gesture, label)
            self.assertEqual(sample.seconds, 3.2)
            self.assertAlmostEqual(max(sample.shape), 1)

    def test_no_imitation(self):
        for axes in ([], [0, 1], [1, 2]):
            self.assertIsNone(observe(clip(axes)))
        for replacement in ([], clip([])[0]*2):
            seq = clip([1])
            seq[13] = replacement
            self.assertIsNone(observe(seq))
        seq = clip([1])
        seq[14][0].score = .6
        self.assertIsNone(observe(seq))
