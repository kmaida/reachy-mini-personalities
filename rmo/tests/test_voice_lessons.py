"""Speech commands through the actual household loop, temporary store and fake SDK."""
from collections import deque
from pathlib import Path
from types import SimpleNamespace
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

import numpy as np

import test_imitation_session as fixture
from rmo_chat import imitation as ipc, teach
from rmo_chat.app import RMOChat
from rmo_chat.gate import Gate
from rmo_chat.imitation_engine import Store, retime
from rmo_chat.social import Social
from rmo_chat.voice_lessons import VoiceLessons


class Recognition(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.service = Mock(store=Store(Path(tmp) / 'moves.json'), allowed={'nod', 'shake', 'tilt'})
        self.v = VoiceLessons(self.service)
        self.lines = []
        self.service.perform.return_value = teach.example("nod")

    def ask(self, text, addressed=False):
        command = self.v.command(text, addressed)
        self.assertIsNotNone(command, text)
        self.v.handle(command, self.lines.append, lambda: False, Mock())

    def test_explicit_start_only(self):
        for line in ("Armo, can I teach you a movement?", "RMO, learn this move.",
                     "Armo, copy me!", "Hey Armo, I want to teach you a new move."):
            self.assertEqual(self.v.command(line, True), ("teach", ""))
        for line in ("Can you teach me to nod?", "Don't copy me.", "How do you move?",
                     "Josh wants to teach you a move.", "Can you look up?", "Tell me about imitation."):
            self.assertIsNone(self.v.command(line, True))
        self.assertIsNone(self.v.command("copy me", False))
        self.assertIsNone(self.v.command("replay moon walk", False))
        self.assertIsNone(self.v.command("save it as moon walk", False))

    def test_new_name_and_confirm_once(self):
        for tag in ("nod", "tilt", "shake"):
            self.service.perform.return_value = teach.example(tag)
            self.ask("Armo, copy me", True)
            self.assertIn("seconds", self.lines[-1])
            self.ask("Save it")
            self.ask("Save it as Moon " + tag)
            self.assertTrue(self.lines[-1].startswith('Saved.'))
            entry = self.service.store.list()[-1]
            self.assertEqual(entry.name, "Moon " + tag.title())
            self.assertGreater(entry.curve.duration, 4.)
            self.assertEqual(entry.curve.shape, teach.example(tag).shape)
            self.assertIsNone(self.v.command("yes", False))
            self.assertIsNone(self.v.command("don't replay it", False))
            self.ask("Yes, replay it.")
            req = self.service.perform.call_args.args[0]
            self.assertEqual(req["digest"], ipc.fingerprint(entry))
            self.assertIsNone(self.v.command("Yes replay it", False))

    def test_restart_and_timeout(self):
        self.ask("Armo, copy me", True)
        self.ask("Call it Star Light")
        self.v = VoiceLessons(self.service)
        self.ask("Armo, replay Star Light", True)
        self.assertIn("nod", self.lines[-1])
        self.v.expires = 0
        self.assertIsNone(self.v.command("yes replay it", False))
        self.assertEqual(self.service.perform.call_count, 1)

    def test_duplicate_never_overwrites(self):
        self.ask("Armo, copy me", True)
        self.ask("Save it as moon walk")
        self.ask("Armo, copy me", True)
        self.ask("Save it as MOON WALK")
        self.assertIn("taken", self.lines[-1])
        self.ask("Save it as moon hop")
        self.assertEqual(len(self.service.store.list()), 2)

    def test_cancel_and_missing_move(self):
        self.ask("Armo, copy me", True)
        self.ask("Cancel")
        self.assertFalse(self.v.pending())
        self.assertFalse(self.service.store.path.exists())
        self.ask("Armo, replay moon walk", True)
        self.assertIn("couldn't find", self.lines[-1])
        self.assertFalse(self.v.pending())

    def test_disabled_replay_and_busy_save(self):
        self.ask("Armo, copy me", True)
        self.v.handle(("save", "test"), self.lines.append, lambda: True, Mock())
        self.assertFalse(self.service.store.path.exists())
        self.service.allowed.clear()
        self.ask("Armo, copy me", True)
        self.ask("Save it as rainbow")
        self.assertIn("off", self.lines[-1])
        self.assertFalse(self.v.pending())


class Household(unittest.TestCase):
    def setUp(self):
        f = self.f = fixture.Session()
        self.addCleanup(f.doCleanups)
        f.setUp()
        f.client.close()
        f.service.allowed = {"nod", "tilt", "shake"}
        f.fake_camera()
        self.app = RMOChat.__new__(RMOChat)
        self.app._say = Mock()
        self.mic = Mock(stopped=False, speaking=False)
        self.brain = Mock(social=Social(), guessing=False, asking=False, has_trivia_news=False)
        self.brain.voice_sample.return_value = None
        self.listener = Mock(dead=False, busy=False)
        self.listener.name_began.return_value = False
        self.listener.words.side_effect = lambda turn: turn.audio
        self.stop = threading.Event()
        self.timers = Mock()
        self.timers.due.return_value = []
        self.timers.answered.return_value = []
        clock = lambda: f.t
        original = ipc.capture
        self.enterContext(patch.object(ipc, 'time', SimpleNamespace(monotonic=clock)))
        self.enterContext(patch.object(ipc, 'select', SimpleNamespace(select=f.advance)))
        self.enterContext(patch.object(ipc, 'capture', lambda *args: original(*args, clock=clock)))

    def run_lines(self, *lines):
        queue = deque(lines)

        def next_turn(stop, **kw):
            if not queue:
                stop.set()
                return None
            now = time.monotonic()
            return SimpleNamespace(started=now - .7, speech_end=now, audio=queue.popleft(),
                                   interrupted=False, voiced_s=.7)
        self.listener.next_turn.side_effect = next_turn
        self.app._converse(Mock(), self.mic, self.f.body, Mock(), self.listener, self.brain,
                           Gate(), self.timers, Mock(), self.stop, teaching=self.f.service)
        self.brain.reply.assert_not_called()

    def test_no_desktop_capture_save_replay(self):
        self.run_lines("Armo, I want to teach you a move.", "Save it as Moon Walk.", "Yes, replay it!")
        self.assertEqual(self.f.camera.teaching_frame.call_count, 41)
        self.mic.play.assert_called_once()
        self.assertEqual(self.f.service.store.list()[0].name, "Moon Walk")
        self.assertTrue(any(abs(h[2, 0]) > .11 for h, _, _ in self.f.mini.commands))
        self.assertTrue(self.f.body.idle)
        np.testing.assert_allclose(self.f.mini.pose[0], np.eye(4))

    def test_saved_move_by_name_and_explicit_confirmation(self):
        self.f.service.store.save("Star Light", retime(teach.example("tilt"), 6.))
        self.run_lines("RMO, replay Star Light.", "Yes, replay it.")
        self.f.camera.teaching_frame.assert_not_called()
        self.assertTrue(any(abs(h[2, 1]) > .11 for h, _, _ in self.f.mini.commands))

    def test_no_confirmation_no_replay(self):
        self.f.service.store.save("Star Light", retime(teach.example("shake"), 6.))
        self.run_lines("Armo, replay Star Light.", "No.", "Yes, replay it.")
        self.assertFalse(self.f.mini.commands)

    def test_ambient_words_cannot_begin_a_lesson(self):
        self.run_lines("Copy me.", "Save it as Star Light.", "Yes, replay it.")
        self.assertFalse(self.f.mini.commands)
        self.f.camera.teaching_frame.assert_not_called()

    def test_quiet_mode_blocks_capture(self):
        self.brain.social.restrictions[None] = "quiet"
        self.run_lines("Armo, copy me.")
        self.f.camera.teaching_frame.assert_not_called()
        self.assertFalse(self.f.mini.commands)

    def test_speech_interrupts_without_queued_motion(self):
        f = self.f
        f.service.store.save("Star Light", retime(teach.example("shake"), 6.))
        def interrupt(readers, writers, errors, timeout):
            result = f.advance(readers, writers, errors, timeout)
            if f.t > 102.:
                self.listener.busy = True
            return result
        with patch.object(ipc.select, "select", side_effect=interrupt):
            self.run_lines("Armo, replay Star Light", "Yes, replay it!")
        self.assertLess(len(f.mini.commands), 110)
        self.assertGreater(len(f.mini.commands), 40)
        self.assertIsNone(f.body._lesson)
        self.assertIsNone(f.body._queued)
        self.assertTrue(f.body.idle)

    def test_changed_revision_between_preview_and_confirmation(self):
        f = self.f
        entry = f.service.store.save("Star Light", retime(teach.example("shake"), 6.))
        def on_prompt(*args, **kwargs):
            if "space is clear" in args[3]:
                f.service.store.save("Star Light", retime(teach.example("nod"), 6.),
                                     replace_id=entry.id, revision=entry.revision)
        self.app._say.side_effect = on_prompt
        self.run_lines("Armo, replay Star Light", "Yes, replay it!")
        self.assertFalse(f.mini.commands)

    def test_interruption_during_capture_discards_everything(self):
        f = self.f
        def interrupt(readers, writers, errors, timeout):
            result = f.advance(readers, writers, errors, timeout)
            if f.t > 101.:
                self.listener.busy = True
            return result
        with patch.object(ipc.select, "select", side_effect=interrupt):
            self.run_lines("Armo, I want to teach you a move.", "Save it as Moon Walk.")
        self.assertLess(f.camera.teaching_frame.call_count, 12)
        self.assertFalse(f.service.store.path.exists())
        self.assertTrue(f.body.idle)
