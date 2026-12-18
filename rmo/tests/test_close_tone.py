"""Checks for the tone RMO plays when the time for a follow-up runs out:
`.venv/bin/python -m unittest discover tests`.

  - the gate says the time ran out only when it ran out by itself, once, and not late
  - in the app's own loop the tone plays then, into a room that stayed quiet, and at no other time

Claude is replaced by test_memory's stand-in, and the robot, the voice and the ears by test_timers'.
"""

from __future__ import annotations

import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_memory import _Claude  # noqa: E402
from test_timers import Clock, _Ears, _Speaker, _Voice, clip  # noqa: E402

from rmo_chat import app as app_mod  # noqa: E402
from rmo_chat import brain as brain_mod  # noqa: E402
from rmo_chat.app import RMOChat  # noqa: E402
from rmo_chat.brain import Brain  # noqa: E402
from rmo_chat.gate import FOLLOW_UP_S, GUESS_S, RAN_OUT_FRESH_S, Gate  # noqa: E402
from rmo_chat.memory import Notes  # noqa: E402
from rmo_chat.timers import Timers  # noqa: E402

TONE = "(tone)"
END = 100.0 + FOLLOW_UP_S  # when the window runs out, for a gate whose RMO spoke at 100


class TheGate(unittest.TestCase):
    def test_when_the_time_for_a_follow_up_has_run_out(self):
        cases = {
            "still open": (lambda g: g.spoke(100.0), END - 0.1, False),
            "ran out by itself": (lambda g: g.spoke(100.0), END + 0.1, True),
            "someone spoke through its end": (lambda g: g.spoke(100.0), END + RAN_OUT_FRESH_S + 0.1, False),
            "after the name alone": (lambda g: g.called(100.0), END + 0.1, True),
            "Claude judged a line wasn't for RMO": (lambda g: (g.spoke(100.0), g.quiet()), END + 0.1, False),
            "not you, or a nap": (lambda g: (g.spoke(100.0), g.close()), END + 0.1, False),
            "a guess is waited for": (lambda g: g.spoke(100.0, guessing=True), END + 0.1, False),
            "the time for guessing ran out": (lambda g: g.spoke(100.0, guessing=True), 100.0 + GUESS_S + 0.1, False),
            "already marked": (lambda g: (g.spoke(100.0), g.marked()), END + 0.1, False),
            "RMO never spoke": (lambda g: None, 0.5, False),
        }
        for name, (before, now, ran_out) in cases.items():
            gate = Gate()
            before(gate)
            self.assertEqual(gate.ran_out(now), ran_out, name)


class InTheApp(unittest.TestCase):
    """The app's own loop, from the greeting on. Times are seconds after RMO
    started; its greeting is over at GREETED, so the first window runs out
    FOLLOW_UP_S after that."""

    GREETED = _Voice.MAKING_S + _Speaker.LINE_S

    def tones(self, lines: list[tuple], replies: list[str]) -> tuple[list[float], _Speaker]:
        """Run RMO for a minute while people say `lines` and Claude answers
        with `replies`. Returns when the tone played, and the speaker."""
        clock, claude = Clock(), _Claude()
        claude.replies += replies
        speaker = _Speaker(clock)
        ears, voice = _Ears(clock, 60), _Voice(clock, speaker)
        for line in lines:
            ears.says(*line)
        with (tempfile.TemporaryDirectory() as folder,
              mock.patch.object(brain_mod.anthropic, "Anthropic", return_value=claude),
              mock.patch.object(app_mod, "time", SimpleNamespace(monotonic=clock, sleep=clock.sleep))):
            timers = Timers(Path(folder) / "timers.json", now=clock)
            brain = Brain(Notes(Path(folder) / "notes.md"), timers)
            RMOChat.__new__(RMOChat)._converse(mock.MagicMock(), speaker, mock.MagicMock(), voice, ears, brain, Gate(),
                                               timers, mock.MagicMock(), threading.Event(), close_tone=clip(TONE))
        self.assertEqual(claude.replies, [])  # every reply the test wrote was asked for
        self.assertFalse(speaker.hold)
        return [at for at, text in speaker.played if text == TONE], speaker

    def test_it_plays_once_when_nobody_follows_up(self):
        tones, speaker = self.tones([], [])
        self.assertEqual(len(tones), 1)
        self.assertAlmostEqual(tones[0], self.GREETED + FOLLOW_UP_S, delta=0.5)
        self.assertIn(TONE, speaker.held)  # a voice over it is no interruption

    def test_a_follow_up_puts_it_off_until_after_the_answer(self):
        tones, speaker = self.tones([(8, "What can you do?")], ["Armo can tell riddles!"])
        answered = next(at for at, text in speaker.played if text == "Armo can tell riddles!")
        self.assertEqual(len(tones), 1)
        self.assertAlmostEqual(tones[0], answered + _Speaker.LINE_S + FOLLOW_UP_S, delta=1.0)

    def test_no_tone_when_the_listening_ended_another_way_or_someone_made_a_sound(self):
        for name, lines, replies in (
            ("Claude judged the line wasn't for RMO", [(8, "Did you feed the cat?")], ["[quiet]"]),
            ("not you", [(8, "Armo, never mind.")], []),
            ("a nap", [(8, "Armo, go to sleep.")], []),
            ("a long hmm as the time ran out", [(self.GREETED + FOLLOW_UP_S - 1, "Hmm...", 4.0)], []),
            ("a short hmm as the time ran out", [(self.GREETED + FOLLOW_UP_S - 0.3, "Hmm.", 0.6)], []),
            ("a hmm early in the time", [(8, "Hmm.")], []),
        ):
            self.assertEqual(self.tones(lines, replies)[0], [], name)


if __name__ == "__main__":
    unittest.main()
