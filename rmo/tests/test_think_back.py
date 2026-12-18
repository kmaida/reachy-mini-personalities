"""Thinking back over today (brain.py's [think back]): with test_memory.py's
stand-in for Claude, a made-up clock and a day's file in a temporary folder.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from rmo_tts import FIXED_SENTENCES  # noqa: E402
from test_memory import _Claude  # noqa: E402

from rmo_chat import brain as brain_mod  # noqa: E402
from rmo_chat.brain import BACK_CHARS, THINKING_BACK, Brain, _Lines  # noqa: E402
from rmo_chat.diary import Days, Diary, Earlier  # noqa: E402
from rmo_chat.memory import Notes  # noqa: E402
from rmo_chat.social import Social  # noqa: E402
from rmo_chat.timers import Timers  # noqa: E402

ASKED = "Armo, what was that joke you told me this morning?"
JOKE = "Why did the robot cross the road? It was programmed by a chicken!"


class ThinkingBack(unittest.TestCase):
    def setUp(self):
        self.dir = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.now = datetime(2026, 12, 17, 9, 0)
        self.days = Days(self.dir / "days", lambda: self.now)
        self.claude = _Claude()
        self.enterContext(mock.patch.object(brain_mod.anthropic, "Anthropic", return_value=self.claude))
        self.days.add("Armo, tell me a joke. [In Sam's voice.]", JOKE)
        for n in range(20):  # the rest of the day
            self.now += timedelta(minutes=20)
            self.days.add(f"Armo, question {n}?", f"Answer {n}.")
        self.now += timedelta(minutes=20)

    def brain(self, **kw) -> Brain:
        return Brain(Notes(self.dir / "notes.md"), Timers(self.dir / "timers.json"), days=self.days,
                     diary=Diary(self.dir / "diary.md", lambda: self.now),
                     **({"earlier": Earlier(self.days)} | kw))

    def turn(self, brain: Brain, replies: list[str], heard: str = ASKED) -> list[str]:
        self.claude.replies += replies
        self.claude.sent.clear()
        said = [line.text for line in brain.reply(heard)]
        self.assertEqual(self.claude.replies, [])
        return said

    def beside(self, request: int) -> str:
        return self.claude.sent[request]["messages"][-1]["content"]

    def test_the_joke_is_out_of_sight_until_rmo_thinks_back(self):
        brain = self.brain()
        self.assertNotIn(JOKE, str(brain.history))  # only the day's last exchanges are in the history
        said = self.turn(brain, ["[think back]", "It was the one about the robot and the chicken!"])
        self.assertIn(said[0], THINKING_BACK)  # RMO says that it waits
        self.assertEqual(said[1:], ["It was the one about the robot and the chicken!"])
        self.assertNotIn(JOKE, self.beside(0))
        self.assertIn("You thought back.", self.beside(1))
        self.assertIn(f"[9:00 AM] Person: Armo, tell me a joke. [In Sam's voice.]\nArmo: {JOKE}", self.beside(1))
        self.assertIn("without writing [think back] again", self.beside(1))
        self.assertEqual(self.claude.sent[0]["messages"][-2], self.claude.sent[1]["messages"][-2])  # the same question
        # One exchange in the history and in the day's file: the question, what RMO said, and no word of the day's file.
        self.assertEqual(brain.history[-2]["content"], ASKED)
        self.assertEqual(brain.history[-1]["content"], f"{said[0]} It was the one about the robot and the chicken!")
        self.assertEqual(self.days.today()[-1]["reply"], brain.history[-1]["content"])
        self.assertEqual(len(self.days.today()), 22)

    def test_once_for_a_message_and_then_the_one_answer(self):
        brain = self.brain()
        said = self.turn(brain, ["[think back]", "[think back]"])
        self.assertEqual(len(said), 1)  # the line that says it is thinking back, and no third request
        said = self.turn(brain, ["[think back]", "Armo doesn't remember that one. Can you remind Armo?"],
                         "Armo, what did I say about the dentist?")
        self.assertEqual(" ".join(said[1:]), "Armo doesn't remember that one. Can you remind Armo?")

    def test_an_ordinary_reply_asks_once(self):
        brain = self.brain()
        self.assertEqual(self.turn(brain, ["Fifteen!"], "Armo, what is eight plus seven?"), ["Fifteen!"])
        self.assertEqual(len(self.claude.sent), 1)

    def test_nothing_from_today_says_so(self):
        for path in (self.dir / "days").glob("*.jsonl"):
            path.unlink()
        said = self.turn(self.brain(), ["[think back]", "Armo doesn't remember that one. Can you remind Armo?"])
        self.assertEqual(" ".join(said[1:]), "Armo doesn't remember that one. Can you remind Armo?")
        self.assertIn("there is nothing from today before what you can see", self.beside(1))

    def test_a_long_day_keeps_its_newest_talk(self):
        long = "word " * 400
        for n in range(60):
            self.days.add(f"Armo, long question {n}?", long)
        self.days.add("Armo, the newest question?", "The newest answer.")
        self.turn(self.brain(), ["[think back]", "Here it is."])
        talk = self.beside(1).split("You thought back.")[1]
        self.assertLess(len(talk), BACK_CHARS + 400)
        self.assertIn("The newest answer.", talk)
        self.assertNotIn(JOKE, talk)  # the oldest made way

    def test_where_rmo_keeps_no_talk_of_today_it_is_not_told_how(self):
        for brain in (self.brain(earlier=None), self.brain(social=Social()),
                      Brain(Notes(self.dir / "notes.md"), Timers(self.dir / "timers.json"))):
            self.assertFalse(brain.recalls)
            self.assertNotIn("[think back]", brain.system)
            self.assertNotIn("{recall}", brain.system)
        brain = self.brain()
        self.assertTrue(brain.recalls)
        self.assertIn("Write exactly [think back] and nothing else", brain.system)
        self.assertIn("the lines in your diary are all there is", brain.system)
        # Thinking back comes first in the rules, and the one answer for what it can't recall only after it.
        self.assertLess(brain.system.index("[think back]"), brain.system.index("Armo doesn't remember that one."))
        self.assertIn("Armo doesn't remember that one.", self.brain(earlier=None).system)
        # Written anyway where it means nothing, the marker is not read out and asks nothing more.
        self.assertEqual(self.turn(self.brain(earlier=None), ["[think back]"]), [])

    def test_the_marker_is_held_back_and_other_tags_are_not_mistaken_for_it(self):
        lines = _Lines(frozenset({"thanks"}))
        self.assertEqual(lines.feed("[th"), [])
        self.assertEqual(lines.feed("ink back]"), [])
        self.assertTrue(lines.back and not lines.quiet and not lines.look)
        self.assertEqual(lines.flush(), [])
        other = _Lines(frozenset({"thanks"}))
        other.feed("[thanks] Thank you for the lovely potato. ")
        self.assertFalse(other.back)

    def test_the_lines_about_earlier_today_do_not_claim_to_be_all_of_it(self):
        Earlier(self.days, lambda before, talk: ["Around 9 AM, Sam asked for a joke."]).catch_up()
        self.turn(self.brain(), ["Fifteen!"], "Armo, what is eight plus seven?")
        self.assertIn("(a few lines; they leave most of it out, and thinking back brings the rest):", self.beside(0))
        self.assertNotIn("all you remember", self.beside(0))
        trial = self.brain(social=Social())  # no thinking back there, and it is shown no lines at all
        self.assertFalse(trial.recalls)
        self.assertIn("it is all you remember of it", Earlier(self.days).listing())

    def test_the_lines_that_say_it_waits_are_ready_made(self):
        self.assertTrue(set(THINKING_BACK) <= FIXED_SENTENCES)


if __name__ == "__main__":
    unittest.main()
