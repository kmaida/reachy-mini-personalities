"""Exercise the launcher's environment and the real run loop with disposable stand-ins."""
import os
import tempfile
import threading
import unittest
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from launcher.rmo import main as launcher
from rmo_chat import __main__ as entry, app
from rmo_chat.social import Social
from rmo_chat.timers import Timers


class Launch(unittest.TestCase):
    def test_environment_precedence_and_rollback(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {}, clear=True):
            env = Path(tmp) / "options"
            env.write_text("RMO_SOCIAL=1\nRMO_EXPRESSION=1\n")
            self.assertIsNone(Social.configured())
            entry.load_env(env)
            self.assertTrue(Social.configured().expressive)
            with patch.object(os, "execve") as execute, patch.object(os, "chdir"):
                launcher.exec_rmo()
            python, argv, handed = execute.call_args.args
            self.assertEqual(Path(python), entry.ROOT / ".venv/bin/python")
            self.assertEqual(argv[-2:], ["-m", "rmo_chat"])
            self.assertEqual(handed["RMO_SOCIAL"], "1")
            os.environ["RMO_EXPRESSION"] = "0"
            entry.load_env(env)
            self.assertFalse(Social.configured().expressive)
            os.environ["RMO_SOCIAL"] = "0"
            entry.load_env(env)
            self.assertIsNone(Social.configured())

    def launch(self, social, expression, failure=False):
        with ExitStack() as scope:
            scope.enter_context(patch.dict(os.environ, RMO_SOCIAL=str(social), RMO_EXPRESSION=str(expression)))
            directory = Path(scope.enter_context(tempfile.TemporaryDirectory(dir="/tmp")))
            scope.enter_context(patch("rmo_chat.imitation.DIRECTORY", directory))
            scope.enter_context(patch("socket.socket.connect", side_effect=AssertionError("unexpected network")))
            scope.enter_context(patch.object(app, "CITY", ""))
            scope.enter_context(patch("rmo_chat.brain.anthropic.Anthropic", return_value=SimpleNamespace()))
            # No default storage paths, background work, SDK connection or actual media.
            names = ("Camera Words RMOVoice Listener Moves load_sounds Notes Timers Faces Voices Riddles "
                     "Trivia DanceAlong Days Diary Daily Messages Diarist wake_up_if_sleeping RobotAudio "
                     "Motion Ear slow_in_dim_light Hum load_hums Ambient Yamnet Again")
            fake = {name: scope.enter_context(patch.object(app, name)) for name in names.split()}
            fake["Days"].return_value.recent.return_value = []
            fake["Moves"].return_value.tags = ["happy"]
            fake["load_sounds"].return_value = {}
            fake["Ear"].from_env.return_value = None
            fake["Hum"].return_value.after = 1.5
            fake["Hum"].return_value.long = 4.0
            stop = threading.Event()
            rmo = app.RMOChat.__new__(app.RMOChat)
            rmo._say = MagicMock()
            listener = fake["Listener"].return_value
            listener.dead = listener.busy = False
            fake["RobotAudio"].return_value.open.return_value.speaking = False
            fake["Timers"].return_value.due.return_value = []
            fake["DanceAlong"].return_value.on = False
            fake["DanceAlong"].return_value.news.return_value = None
            fake["Riddles"].return_value.open = None

            def done(*args, **kwargs):
                kwargs["or_when"]()
                if failure:
                    raise OSError("simulated listener shutdown")
                stop.set()
                return None

            listener.next_turn.side_effect = done
            with patch.object(rmo, "_converse", wraps=rmo._converse) as loop:
                if failure:
                    with self.assertRaisesRegex(OSError, "simulated listener"):
                        rmo.run(MagicMock(), stop)
                else:
                    rmo.run(MagicMock(), stop)
                self.assertTrue(stop.is_set())
                brain = loop.call_args.args[5]
                self.assertEqual(brain.social is not None, bool(social))
                rmo._say.assert_called_once()
                line = rmo._say.call_args.args[3]
                self.assertIn(line, app.GREETINGS)
                self.assertEqual(rmo._say.call_args.kwargs["move"], "hello")
                if social:
                    self.assertEqual(brain.social.expressive, bool(expression))
                    self.assertNotIn("?", line)
                    self.assertEqual(loop.call_args.args[6].open_until, 0)
            fake["Motion"].return_value.start.return_value.stop.assert_called_once()
            fake["RobotAudio"].return_value.open.return_value.close.assert_called_once()
            fake["Camera"].return_value.close.assert_called_once()
            fake["DanceAlong"].return_value.stop.assert_called_once()
            for helper in ("Ambient", "Yamnet"):
                fake[helper].start.return_value.close.assert_called_once()
            return brain

    def test_launch_restart_and_disable(self):
        for flags in [(0, 0), (0, 1), (1, 0), (1, 1), (0, 0)]:
            with self.subTest(flags=flags):
                self.launch(*flags)

    def test_listener_failure_and_restart(self):
        old = self.launch(1, 1, failure=True)
        old.social.turn("Armo, quiet", "Sam", True)
        new = self.launch(1, 1)
        self.assertFalse(new.social.quiet)
        self.assertFalse(new.history)

    def test_alarm_survives_restart_without_duplicate(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "timers.json"
            now = 100.
            Timers(path, now=lambda: now).set("timer", "120 | tea")
            now += 121
            timers = Timers(path, now=lambda: now)
            item, = timers.due()
            timers.said(item)
            self.assertFalse(Timers(path, now=lambda: now).due())
            now += 31
            again = Timers(path, now=lambda: now)
            item, = again.due()
            again.said(item)
            self.assertFalse(Timers(path, now=lambda: now).items)

class Interruptions(unittest.TestCase):
    def test_cut_invitation_can_only_be_refused(self):
        for response in ("yes", "no"):
            s = Social()
            s.turn("Armo, any ideas?", "Dana", True)
            s.offered("Want to play?")
            s.interrupt()
            self.assertTrue(s.may_decline)
            self.assertFalse(s.invited)
            kind = s.turn(response, "Dana", True, interrupted=True)
            self.assertFalse(s.requested_activity)
            self.assertEqual(s.silent, response == "no")
            self.assertEqual(kind, "decline" if response == "no" else "answer")
            self.assertFalse(s.may_decline)

    def test_stop_and_quiet(self):
        self.assertEqual(Social().turn("Armo, stop asking me questions"), "quiet")
        self.assertEqual(Social().turn("Armo, stop the quiz"), "decline")
