"""Offline trajectories through the real target selector and easing, with no SDK connection."""
import math
import unittest
from unittest.mock import Mock, patch

import numpy as np

from rmo_chat import motion as m


class ExpressionMotion(unittest.TestCase):
    def test_deliberate_gestures_are_visible(self):
        from imitation.visibility import audit
        rows = audit()
        self.assertEqual(len(rows), 53)
        for row in rows:
            self.assertGreaterEqual(row["range_deg"], row["previous_deg"], row["recording"])

    def setUp(self):
        clock = patch.object(m, "time")
        self.now = clock.start().monotonic
        self.addCleanup(clock.stop)
        self.now.return_value = 10.
        self.body = m.Motion(None, face_voices=False, follow_faces=False)
        self.body.listen()

    def base(self, state, t):
        want, ease = self.body._want(t)
        self.assertEqual(ease, m.EASE)
        for actual, expected in zip(want, m.POSES[state](t)):
            np.testing.assert_array_equal(actual, expected)

    def test_disabled_cancel_decay_and_nap(self):
        body = self.body
        for state in (m.THINKING, m.SPEAKING, m.LISTENING):
            body.set(state)
            self.base(m.IDLE if state == m.LISTENING else state, 10.)
        for invalid in ((0, 0), (float("nan"), 1), (1, math.inf), (-2, 0)):
            body.expression(1., .5)
            body.expression(*invalid)
            self.base(m.IDLE, 10.5)
        body.expression(.8, .9)
        self.base(m.IDLE, 10.)
        for t, state in ((10.5, m.THINKING), (11., m.SPEAKING), (12., m.LISTENING)):
            body.set(state)
            plain = m.POSES[m.IDLE if state == m.LISTENING else state](t)
            self.assertGreater(m.angle_between(plain[0], body._want(t)[0][0]), math.radians(1.0))
        self.base(m.IDLE, 10. + m.EXPRESSION_S)
        body.expression(-1., 1.)
        body.cancel()
        self.base(m.IDLE, 11.)
        body.expression(-1., 1.)
        body.set(m.STILL)
        self.assertEqual(body._want(11.), (None, 0.))
        body.listen()
        self.base(m.IDLE, 12.)

    def test_replacement_crossfades_and_releases(self):
        body = self.body
        body.expression(1., 1.)
        self.now.return_value = 11.
        before = body._want(11.)[0]
        self.assertNotAlmostEqual(sum(before[1]), 0.)
        body.expression(-1., -1.)
        for a, b in zip(before, body._want(11.)[0]):
            np.testing.assert_array_equal(a, b)
        self.assertEqual(body._expression.at(11.5), (-1., -1.))
        self.assertEqual(body._expression.at(16.5), (-.5, -.5))
        self.base(m.IDLE, 19.)

    def test_quiet_cancels_optional_moves_and_preserves_readiness(self):
        body = self.body
        body.dance = Mock(on=True)
        body.moves = Mock()
        body.moves.pick.return_value = ("sample", Mock(duration=30))
        body.play("yes")
        body.expression(.8, .5)
        body.notice_until = 20.
        body.restrained(True)
        body.dance.stop.assert_called_once()
        body.dance.on = False
        self.assertFalse(body.idle)
        self.assertFalse(body.notice_until)
        body.play(m.DANCE_ALONG)
        body.dance.start.assert_not_called()
        body.play("yes")
        body.moves.pick.assert_called_once()
        body.expression(1., 1.)
        for t in (10., 11., 12.):
            self.base(m.IDLE, t)
        body.listen(13.)
        self.base(m.READY, 12.5)
        body.restrained(False)
        self.base(m.IDLE, 13.)
        self.assertTrue(body.idle)

    def test_gentle_dance_priority(self):
        body = m.Motion(None, face_voices=False, follow_faces=False, gentle=True)
        body.listen()
        body.dance = Mock(on=True)
        raw = m.POSES[m.READY](11.)
        body.dance.pose.return_value = raw
        before, _ = body._want(11.)
        body.expression(1., 1.)
        after, ease = body._want(11.)
        self.assertEqual(ease, m.MOVE_EASE)
        for actual, expected in zip(after, before):
            np.testing.assert_array_equal(actual, expected)
        self.assertAlmostEqual(m.angle_between(np.eye(4), after[0]),
                               .4 * m.angle_between(np.eye(4), raw[0]), places=6)

    def test_move_dance_camera_and_local_sound_priority(self):
        # This baseline compares unscaled targets. Gentle mode has a separate check.
        body = self.body
        body.gentle = False
        body.expression(1., 1.)
        body.notice_until = 11.
        head, antennas, _ = body._want(10.5)[0]
        plain, pair, _ = m.POSES[m.IDLE](10.5)
        np.testing.assert_array_equal(head, plain)
        np.testing.assert_allclose(antennas - pair, [.22, 0])
        body.dance = Mock(on=True)
        body.dance.pose.return_value = m.POSES[m.READY](11.)
        want, ease = body._want(11.)
        np.testing.assert_array_equal(want[0], m.POSES[m.READY](11.)[0])
        self.assertEqual(ease, m.MOVE_EASE)
        body.dance.on = False
        body.set(m.LOOKING)
        self.base(m.LOOKING, 11.5)
        body.set(m.SPEAKING)
        move = Mock(duration=3.)
        move.evaluate.return_value = m.POSES[m.IDLE](12.)
        body.moves = Mock()
        body.moves.pick.return_value = ("sample", move)
        body.play("yes", at=12.)
        self.base(m.IDLE, 12.)
        body.restrained(True)
        self.base(m.SPEAKING, 12.5)

    def test_eased_targets_with_direction_changes_and_reversals(self):
        body = self.body
        pose = m.POSES[m.IDLE](10.)
        for i in range(12 * m.RATE_HZ):
            t = self.now.return_value = 10 + i / m.RATE_HZ
            if i % m.RATE_HZ == 0:
                second = i // m.RATE_HZ
                state = (m.THINKING, m.SPEAKING, m.READY, m.IDLE)[second % 4]
                if state in (m.IDLE, m.READY):
                    body.listen(math.inf if state == m.READY else 0.)
                else:
                    body.set(state)
                body._face_target = m.FACE_MAX * (-1) ** second
                body.expression((-1) ** (second // 3), (-1) ** (second // 5))
            want, ease = body._want(t)
            if state in (m.THINKING, m.READY):
                np.testing.assert_array_equal(want[1], m.POSES[state](t)[1])
            previous = pose
            pose = m.step_toward(previous, want, ease)
            self.assertLessEqual(m.angle_between(previous[0], pose[0]), m.MAX_HEAD_STEP + 1e-9)
            self.assertLessEqual(abs(previous[2] - pose[2]), m.MAX_YAW_STEP + 1e-9)
            self.assertLessEqual(max(abs(previous[1] - pose[1])), m.MAX_ANTENNA_STEP + 1e-9)
            for head, antennas, yaw in (want, pose):
                pitch, down, forward = m.nod_of(head)
                self.assertLessEqual(pitch, m.lip_limit(down, forward))
                self.assertLessEqual(abs(yaw), m.FACE_MAX)
                self.assertTrue(-1.3 <= antennas[0] < 0 < antennas[1] <= 1.3)
