"""Expression and movement teaching by themselves, outside the household
trial (expression.py, and the switches in app.py): the mood alone with a
made-up clock, what Claude is told of it, the app's own loop with
test_timers.py's stand-ins, and what a start of the app switches on.
"""

from __future__ import annotations

import os
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_household_launch  # noqa: E402
from test_thinking_sounds import _TalkedOver  # noqa: E402
from test_timers import _App, _Ears, _Voice  # noqa: E402

from rmo_chat.app import RMOChat  # noqa: E402
from rmo_chat.brain import MARK_JOKES, Brain  # noqa: E402
from rmo_chat.expression import GONE_S, TONE, Mood  # noqa: E402
from rmo_chat.gate import Gate  # noqa: E402
from rmo_chat.memory import Notes  # noqa: E402
from rmo_chat.social import Social  # noqa: E402

FELT = "still feels a little"


class TheMood(unittest.TestCase):
    def setUp(self):
        self.now = 100.0
        self.mood = Mood(lambda: self.now)

    def test_a_gesture_leaves_a_mood_that_fades_by_itself(self):
        self.assertEqual((self.mood.affect(), self.mood.note()), ((0, 0), ""))
        self.mood.feel("excited")
        energy, warmth = first = self.mood.affect()
        self.assertTrue(0 < energy <= TONE["excited"][0] and 0 < warmth <= TONE["excited"][1])
        self.assertIn("lively and warm", self.mood.note())
        self.now += 10
        self.assertTrue(0 < self.mood.affect()[0] < first[0])
        self.now += GONE_S
        self.assertEqual((self.mood.affect(), self.mood.note()), ((0, 0), ""))

    def test_the_next_gesture_blends_with_what_is_left(self):
        self.mood.feel("excited")
        self.mood.feel("sad")
        energy, warmth = self.mood.affect()
        self.assertTrue(TONE["sad"][0] < energy < 0 and TONE["sad"][1] < warmth < 0)
        self.assertIn("unhurried and subdued", self.mood.note())

    def test_only_rmos_own_gestures_count_and_clear_ends_it(self):
        for tag in ("dance", "hello", "Kim is sad", ""):
            self.mood.feel(tag)
        self.assertEqual(self.mood.affect(), (0, 0))
        self.mood.feel("happy")
        self.mood.clear()
        self.assertEqual(self.mood.affect(), (0, 0))
        self.assertTrue(all(-1 <= v <= 1 for pair in TONE.values() for v in pair))

    def test_its_switch(self):
        with mock.patch.dict(os.environ, {"RMO_EXPRESSION": "1"}):
            self.assertIsInstance(Mood.configured(), Mood)
        for value in ("0", "", "yes"):
            with mock.patch.dict(os.environ, {"RMO_EXPRESSION": value}):
                self.assertIsNone(Mood.configured())

    def test_the_trial_shares_it_and_keeps_its_own_limits(self):
        trial = Social(clock=lambda: self.now)
        trial.feel("excited")
        self.assertEqual(trial.affect(), trial.mood.affect())
        self.assertIn("lively and warm", trial.guidance())
        trial.restrictions[None] = "quiet"
        trial.clear()
        trial.feel("excited")
        self.assertEqual(trial.affect(), (0, 0))
        quiet = Social(clock=lambda: self.now, expressive=False)
        quiet.feel("excited")
        self.assertEqual(quiet.affect(), (0, 0))


class InTheApp(_App):
    """RMO is asked at 5 seconds and answers from 6.7 on, each sentence two
    seconds long. Its brain knows the two gestures the replies use."""

    ASKED = (5, "Armo, count for me.")
    COUNT = "[excited] Here is one potato. Here are two potatoes. Here are three potatoes."

    def rmo(self, lines: list[tuple], replies: list[str], over: tuple[float, ...] = (), expression: bool = True):
        """The brain afterwards, and what went beside each message to Claude."""
        self.claude.replies += replies
        self.claude.sent.clear()
        self.motion.reset_mock()
        speaker = _TalkedOver(self.clock, over)
        ears, voice = _Ears(self.clock, 40), _Voice(self.clock, speaker)
        for line in lines:
            ears.says(*line)
        brain = Brain(Notes(Path(self.dir.name) / "notes.md"), self.timers, tags=["excited", "sad"])
        if expression:
            brain.mood = Mood(self.clock)
        RMOChat.__new__(RMOChat)._converse(self.robot, speaker, self.motion, voice, ears, brain, Gate(),
                                           self.timers, mock.MagicMock(), threading.Event())
        self.assertEqual(self.claude.replies, [])  # every reply the test wrote was asked for
        return brain, [request["messages"][-1]["content"] for request in self.claude.sent]

    def shown(self) -> list[tuple[float, float]]:
        return [call.args for call in self.motion.expression.call_args_list]

    def test_a_gesture_shades_the_pose_and_the_next_message_says_how_it_felt(self):
        brain, beside = self.rmo([self.ASKED, (15, "Armo, and then?")], [self.COUNT, "[sad] Then they were gone."])
        self.assertNotIn(FELT, beside[0])  # nothing felt before the first gesture
        self.assertIn("lively and warm", beside[1])
        self.assertIn("never save it", beside[1])
        (energy, warmth), (later, _) = self.shown()
        self.assertTrue(energy > 0.5 and warmth > 0.3)
        self.assertLess(later, energy)  # the sad line pulled it down
        self.assertEqual(brain.history[-3]["content"], self.COUNT)  # the tag stays what Claude wrote

    def test_talked_over_and_no_mood_carries_on(self):
        _, beside = self.rmo([self.ASKED, (9.2, "Wait, how many?", 1.3, True)], [self.COUNT, "Three!"], over=(9.5,))
        self.assertEqual(len(beside), 2)
        self.assertNotIn(FELT, beside[1])
        self.assertEqual(self.shown()[-1], (0.0, 0.0))

    def test_a_nap_ends_it(self):
        brain, _ = self.rmo([self.ASKED, (14, "Armo, go to sleep.")], [self.COUNT])
        self.assertEqual(brain.mood.affect(), (0, 0))

    def test_told_it_was_not_for_rmo_ends_it(self):
        brain, _ = self.rmo([self.ASKED, (14, "Not you, Armo.")], [self.COUNT])
        self.assertEqual(brain.mood.affect(), (0, 0))

    def test_switched_off_nothing_is_shown_or_told(self):
        brain, beside = self.rmo([self.ASKED, (15, "Armo, and then?")], [self.COUNT, "[sad] Then they were gone."],
                                 expression=False)
        self.assertIsNone(brain.mood)
        self.assertEqual(self.shown(), [])
        self.assertFalse(any(FELT in text for text in beside))

    def test_the_joke_mark_is_asked_for_only_while_a_movement_is_tied_to_jokes(self):
        brain, beside = self.rmo([self.ASKED], ["One."])
        self.assertNotIn(MARK_JOKES, beside[0])
        brain.mark_jokes = True
        self.assertIn(MARK_JOKES, brain._context(False, True))


class AtTheStart(unittest.TestCase):
    """What one start of the app switches on (test_household_launch.py's start, nothing real behind it)."""

    def start(self, social: int, expression: int, imitation: str = "1"):
        with mock.patch.dict(os.environ, {"RMO_IMITATION": imitation}), self.assertLogs("rmo", "INFO") as logs:
            brain = test_household_launch.Launch("test_launch_restart_and_disable").launch(social, expression)
        return brain, "\n".join(logs.output)

    def test_expression_and_teaching_without_the_trial(self):
        brain, log = self.start(0, 1)
        self.assertIsNone(brain.social)
        self.assertIsInstance(brain.mood, Mood)
        self.assertIn("listener started social=False expression=True", log)
        self.assertIn("local teaching available", log)
        self.assertIn("voice movement lessons available", log)

    def test_each_has_its_own_switch(self):
        brain, log = self.start(0, 0)
        self.assertIsNone(brain.mood)
        self.assertIn("listener started social=False expression=False", log)
        self.assertIn("local teaching available", log)
        brain, log = self.start(0, 1, imitation="0")
        self.assertIsInstance(brain.mood, Mood)
        self.assertNotIn("teaching", log)

    def test_in_the_trial_the_trial_holds_the_mood(self):
        brain, log = self.start(1, 1)
        self.assertIsNone(brain.mood)
        self.assertTrue(brain.social.expressive)
        self.assertIn("listener started social=True expression=True", log)
        self.assertIn("local teaching available", log)


if __name__ == "__main__":
    unittest.main()
