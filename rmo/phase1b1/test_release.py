"""Offline release rehearsal. Run with PYTHONPATH=tests and HF_HUB_OFFLINE=1."""
from types import SimpleNamespace
import unittest

import numpy as np
from scipy.spatial.transform import Rotation

from rmo_chat.app import RMOChat
from rmo_chat.motion import Motion, RATE_HZ
from rmo_chat.moves import Moves
import test_phase1b1


class Release(unittest.TestCase):
    def setUp(self):
        harness = test_phase1b1.ConversationTests()
        self.addCleanup(harness.doCleanups)
        harness.setUp()
        self.harness = harness

    def test_request_through_playback_queue(self):
        t = self.harness
        library = Moves()
        t.brain.tags = frozenset(library.tags)
        t.c.can_demo = True
        cases = [
            ("Armo, can you move your head up and down?", "yes", 1),
            ("Can you show me shaking?", "no", 2),
            ("Armo, look up.", "look up", 1),
            ("Armo, look down.", "look down", 1),
            ("Armo, look left.", "look left", 2),
            ("Armo, look right.", "look right", 2),
        ]
        for request, tag, axis in cases:
            with self.subTest(tag=tag):
                body = Motion(None, library, face_voices=False, follow_faces=False)
                line, = t.say(request, named=request.startswith("Armo"))
                self.assertEqual(line.move, tag)
                voice = SimpleNamespace(say=lambda *args: [np.ones(50)])
                mic = SimpleNamespace(play=lambda *args: (100., 101.), quiet_in=lambda: 0.)
                self.assertTrue(RMOChat._speak(mic, body, voice, line, {}, sounds={}))
                self.assertTrue(body.refined and body._queued)
                pose = np.eye(4), np.array([-.6, .6]), 0.
                angles = [0.]
                for elapsed in np.arange(0, body._queued[0].duration - .001, 1/RATE_HZ):
                    want, ease = body._want(100 + elapsed)
                    pose = body.step(pose, want, ease)
                    angles.append(Rotation.from_matrix(pose[0][:3, :3]).as_euler("xyz", degrees=True)[axis])
                self.assertGreater(np.ptp(angles), 12)
        self.assertFalse(t.claude.sent)

    def test_story_then_side_conversation(self):
        t = self.harness
        t.say("Armo, tell a story.", "I chat with the lamp. Her name is Nova, a wonderful listener.")
        t.seen = [None]
        answer, = t.say("Is Nova a boy or a girl?", "[quiet]", named=False)
        self.assertIn("She's", answer.text)
        t.seen = ["Sam"]
        for line in ("I left the groceries in the car.", "Sam, pass the remote.", "I need some more ammo."):
            self.assertFalse(t.say(line, "[quiet]", named=False))
        self.assertTrue(t.say("It did not move.", "[quiet]", named=False))
