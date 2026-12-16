"""Offline checks of the household preflight and the independent motion switch."""
import os
import unittest
from unittest.mock import patch

import numpy as np

from phase1b import preflight
from rmo_chat import motion


class Preflight(unittest.TestCase):
    def test_fail_closed_status(self):
        backend = dict(ready=True, error=None, control_loop_stats={"nb_error": 0})
        routes = {
            "daemon/status": dict(state="running", error=None, version=preflight.EXPECTED,
                                  backend_status=backend, simulation_enabled=False,
                                  mockup_sim_enabled=False, no_media=False),
            "apps/current-app-status": dict(state="running", error=None, info={"name": "rmo"}),
            "apps/startup-app": dict(startup_app="rmo"),
        }
        self.assertTrue(all(preflight.health(routes.get).values()))
        backend["control_loop_stats"]["nb_error"] = 1
        backend["error"] = "sensitive detail"
        routes["apps/current-app-status"] = None
        status = preflight.health(routes.get)
        for key in ("app", "control_errors_zero", "no_errors"):
            self.assertFalse(status[key])
        self.assertTrue(all(type(v) is bool for v in status.values()))

    def test_gentle_switch_and_step(self):
        pose = (np.eye(4), np.zeros(2), 0.)
        want = (np.eye(4), np.array([-1., 1.]), np.pi / 3)
        want[0][0, 3] = .02
        with patch.dict(os.environ, {}, clear=True):
            ordinary = motion.Motion(None)
            os.environ["RMO_GENTLE_MOTION"] = "1"
            gentle = motion.Motion(None)
            os.environ["RMO_GENTLE_MOTION"] = "0"
            self.assertFalse(motion.Motion(None).gentle)
        self.assertFalse(ordinary.gentle)
        for got, expected in zip(ordinary.step(pose, want, .5), motion.step_toward(pose, want, .5)):
            np.testing.assert_array_equal(got, expected)
        self.assertTrue(gentle.gentle)
        head, antennas, yaw = gentle.step(pose, want, .5)
        self.assertAlmostEqual(head[0, 3], .001)
        np.testing.assert_allclose(antennas, [-.15, .15])
        self.assertAlmostEqual(yaw, np.deg2rad(1.5))
