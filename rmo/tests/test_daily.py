"""Checks for RMO's once-a-day question that need no robot and no Claude:
`.venv/bin/python -m unittest discover tests`.

  - the file: asked of one person, once a day, across a restart, and never without both parts
  - in a reply: the voice adds it last, in the file's words, to the first reply to that person's voice
  - it waits when the reply is quiet, ends with a question, or a game is waiting
  - talked over before half of it was heard, it is asked again; after that, it counts as asked

Claude is replaced by test_memory's stand-in.
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_memory import _Claude  # noqa: E402

from rmo_chat import brain as brain_mod  # noqa: E402
from rmo_chat.brain import Brain  # noqa: E402
from rmo_chat.daily import Daily  # noqa: E402
from rmo_chat.memory import Notes  # noqa: E402
from rmo_chat.timers import Timers  # noqa: E402
from rmo_chat.voices import Heard  # noqa: E402

ASK = "Sam, did you feed the fish today?"


class _Case(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = Path(self.dir.name) / "daily.json"
        self.path.write_text(json.dumps({"who": "Sam", "ask": ASK}))
        self.day = date(2026, 12, 9)

    def start(self) -> Daily:
        """RMO starting up: a new reader of the same file."""
        return Daily(self.path, today=lambda: self.day)


class TheFile(_Case):
    def test_one_person_once_a_day_across_a_restart(self):
        daily = self.start()
        self.assertEqual((daily.question("sam"), daily.question("Kim"), daily.question(None)), (ASK, None, None))
        daily.asked()
        self.assertIsNone(self.start().question("Sam"))
        self.assertEqual(json.loads(self.path.read_text()), {"who": "Sam", "ask": ASK, "asked": "2026-12-09"})
        daily.unask()  # nobody heard it
        self.assertEqual(self.start().question("Sam"), ASK)
        daily.asked()
        self.day = date(2026, 12, 10)
        self.assertEqual(daily.question("Sam"), ASK)

    def test_nothing_is_asked_without_both_parts(self):
        for kept in ('{"who": "Sam"}', "not json", None):
            with self.subTest(kept=kept):
                self.path.write_text(kept) if kept is not None else self.path.unlink()
                self.assertIsNone(self.start().question("Sam"))


class InAReply(_Case):
    def setUp(self):
        super().setUp()
        self.claude = _Claude()
        patch = mock.patch.object(brain_mod.anthropic, "Anthropic", return_value=self.claude)
        patch.start()
        self.addCleanup(patch.stop)
        self.ears = SimpleNamespace(names=lambda: ["Kim", "Sam"], hear=lambda audio: self.heard)
        self.heard = Heard("Sam", 0.7, 2.0)
        self.brain = Brain(Notes(Path(self.dir.name) / "notes.md"), Timers(Path(self.dir.name) / "timers.json"),
                           voices=self.ears, daily=self.start())

    def turn(self, heard: str, reply: str, **kw) -> str:
        self.claude.replies.append(reply)
        return " ".join(line.text for line in self.brain.reply(heard, audio="sound", **kw))

    def test_the_voice_adds_it_last_and_once(self):
        self.assertEqual(self.turn("Armo, how many legs has a spider?", "Eight legs, my friend!"),
                         f"Eight legs, my friend! {ASK}")
        self.assertEqual(self.brain.history[-1]["content"],
                         f'Eight legs, my friend! [Your voice then said by itself: "{ASK}"]')
        self.assertEqual(self.turn("Yes!", "Good job, Sam!", named=False), "Good job, Sam!")

    def test_it_waits_for_a_reply_it_can_follow(self):
        waits = {
            "someone else's voice": dict(heard=Heard("Kim", 0.7, 2.0)),
            "a voice too short to tell": dict(heard=Heard(None, 0.0, 0.5)),
            "a line that wasn't for RMO": dict(reply="[quiet]"),
            "a reply that asks something itself": dict(reply="Ooh, which animal do you like best?"),
            "someone else's reply with Sam's name in a tag": dict(heard=Heard("Kim", 0.7, 2.0),
                                                                  reply="Okay, my friend! [forget face: Sam]"),
            "trivia questions being thought up": dict(trivia=SimpleNamespace(open=None, waiting=True, players=[],
                                                                             listing=lambda s: "")),
            "a voice being learned": dict(lesson=("Sam", [])),
        }
        for why, case in waits.items():
            with self.subTest(why=why):
                self.heard = case.get("heard", Heard("Sam", 0.7, 2.0))
                self.brain.trivia, self.brain._lesson = case.get("trivia"), case.get("lesson")
                reply = case.get("reply", "Eight legs, my friend!")
                self.assertEqual(self.turn("Armo, how many legs has a spider?", reply),
                                 reply.partition(" [")[0].replace("[quiet]", ""))
        self.heard, self.brain.trivia, self.brain._lesson = Heard("Sam", 0.7, 2.0), None, None
        self.assertTrue(self.turn("Armo, and an ant?", "Six legs!").endswith(ASK))

    def talked_over(self, heard: str) -> None:
        """A reply that someone talks over as the question plays, as the app does it: `heard` is what had played."""
        self.claude.replies.append("Eight legs, my friend!")
        reply = self.brain.reply("Armo, how many legs has a spider?", audio="sound")
        self.assertEqual([next(reply).text, next(reply).text], ["Eight legs, my friend!", ASK])
        reply.close()
        self.brain.cut_short(heard)

    def test_talked_over_before_half_of_it_it_is_asked_again(self):
        self.talked_over("Eight legs, my friend! Sam, did")
        # It comes again by itself, so Claude isn't told that it was about to ask it.
        self.assertEqual([turn["content"] for turn in self.brain.history[-2:]],
                         ["Armo, how many legs has a spider? [In Sam's voice.]", "Eight legs, my friend!"])
        self.assertTrue(self.turn("Armo, and an ant?", "Six legs!").endswith(ASK))

    def test_answered_before_its_last_word_it_counts_as_asked(self):
        self.talked_over("Eight legs, my friend! Sam, did you feed the fish")
        self.assertIn('You were about to say: "today?"', self.brain.history[-2]["content"])
        self.assertEqual(self.turn("Yes!", "Good job, Sam!", named=False), "Good job, Sam!")


if __name__ == "__main__":
    unittest.main()
