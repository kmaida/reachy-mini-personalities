"""Local delivery after normal answers with a disposable mailbox and simulated voices."""
import threading
import time
import unittest
from collections import deque
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np

import test_phase1b1
from rmo_chat.app import RMOChat
from rmo_chat.messages import Messages
from rmo_chat.voices import Heard


class Updates(unittest.TestCase):
    def setUp(self):
        self.h = test_phase1b1.ConversationTests()
        self.addCleanup(self.h.doCleanups)
        self.h.setUp()
        self.app = RMOChat.__new__(RMOChat)
        self.app.updates = Messages(self.h.path.with_name("updates.json"))
        self.app.updates.leave("Owner", "Sam", "Update canary.")
        self.voice = Mock()
        self.voice.say.return_value = [np.ones(4)]
        self.voice.line.return_value = np.ones(10)
        self.mic = Mock(stopped=False, speaking=False)
        self.mic.play.return_value = (10., 11.)
        self.listener = Mock(dead=False, busy=False, talking=False)

    def respond(self):
        now = time.monotonic()
        turn = SimpleNamespace(speech_end=now, interrupted=False, audio="sound")
        self.h.claude.replies.append("Hello there.")
        self.app._respond(self.mic, Mock(), self.voice, self.listener, self.h.brain,
                          self.h.eyes, "Armo, hello!", turn, now, 0., deque(), threading.Event())

    def test_fresh_voice_once_without_face(self):
        self.h.seen = []
        self.respond()
        self.assertFalse(Messages(self.app.updates.path).waiting())
        self.respond()
        self.voice.line.assert_called_once_with("Update canary.")
        self.assertNotIn("Update canary", str(self.h.claude.sent))
        self.assertNotIn("Update canary", str(self.h.brain.history))

    def test_other_or_inherited_voice_does_not_consume(self):
        for heard in (Heard("Kai", .9, 2), Heard("Sam", .9, 2, kept=True), Heard(None, .1, 2)):
            self.h.heard = heard
            self.respond()
        self.voice.line.assert_not_called()
        self.assertEqual(len(self.app.updates.waiting()), 1)

    def test_interrupted_or_busy_then_retry(self):
        self.listener.busy = True
        self.respond()
        self.voice.line.assert_not_called()
        self.listener.busy = False
        def stop(audio, rate):
            self.mic.stopped = True
            return 1., 2.
        self.mic.play.side_effect = stop
        self.app._app_update("Sam", self.mic, Mock(), self.voice, self.listener, lambda: False)
        self.assertEqual(len(self.app.updates.waiting()), 1)
        self.mic.stopped = False
        self.mic.play.side_effect = None
        self.respond()
        self.assertFalse(self.app.updates.waiting())

    def test_middle_sentence_interruption(self):
        self.app.updates.drop("1")
        self.app.updates.leave("Owner", "Sam", "Hello there. Another sentence. Last one.")
        self.mic.play.side_effect = [(10., 11.), (11., 12.), None]
        self.respond()
        self.assertEqual(self.voice.line.call_count, 2)
        self.assertEqual(len(self.app.updates.waiting()), 1)

    def test_quiet_and_side_comments(self):
        for phrase, named in [("Kai, pass the remote.", False), ("Armo, quiet.", True)]:
            timing = {}
            self.h.brain._social_turn(phrase, "Sam", timing, False, named)
            self.assertNotIn("update_recipient", timing)
