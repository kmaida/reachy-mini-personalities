"""Checks for the messages the family leaves for RMO to pass on, with no robot and no Claude:
`.venv/bin/python -m unittest discover tests`.

  - a message is kept with who it is from and who it is for, and read back by a new reader
  - one that was passed on stays listed, with its sender, for a week, and is then gone
  - [passed on: 3] in a reply marks that message as said, and is never spoken
  - nothing is marked from a reply that was cut off, and a reply nobody heard is taken back
  - RMO is told about such messages only when it has a place to keep them

Claude is replaced here by a stand-in that streams a reply written in the test.
"""

from __future__ import annotations

import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from test_memory import _Claude, parse

from rmo_chat import brain as brain_mod
from rmo_chat.brain import Brain, system_prompt
from rmo_chat.memory import Notes
from rmo_chat.messages import KEEP_S, MAX_CHARS, MAX_WAITING, Messages, main
from rmo_chat.timers import Timers

ASTRA = "If you work on your game, switch Codex to Astra 6.3."
NOON = 1797354000.0  # 2026-12-15 12:00 in New York; the tests only add to it


class Store(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = Path(self.dir.name) / "memory" / "messages.json"
        self.clock = NOON
        self.messages = Messages(self.path, now=lambda: self.clock)

    def test_kept_with_its_sender_and_read_back_by_a_new_reader(self):
        self.assertEqual(self.messages.load(), [])  # no file yet
        kept = self.messages.leave("Kim", "Orin", f"  {ASTRA}\n ")
        self.assertEqual((kept.id, kept.sender, kept.to, kept.text, kept.passed), (1, "Kim", "Orin", ASTRA, None))
        self.assertEqual(self.messages.leave("Josh", "Kim", "Dinner is in the oven.").id, 2)
        self.assertEqual(Messages(self.path).load(), self.messages.load())
        self.assertEqual(self.messages.listing(),
                         "Messages to pass on (2), each typed into your memory by the person it is from:\n"
                         f'- 1. From Kim, for Orin: "{ASTRA}"\n'
                         '- 2. From Josh, for Kim: "Dinner is in the oven."')

    def test_what_is_not_kept(self):
        self.assertEqual(self.messages.leave("Kim", "Orin", "  "), "empty")
        self.assertEqual(self.messages.leave("Kim", " ", ASTRA), "empty")
        self.assertEqual(self.messages.leave("Kim", "Orin", "x" * (MAX_CHARS + 1)), "too long")
        for _ in range(MAX_WAITING):
            self.messages.leave("Kim", "Orin", ASTRA)
        self.assertEqual(self.messages.leave("Kim", "Orin", ASTRA), "full")
        self.assertEqual(len(self.messages.load()), MAX_WAITING)

    def test_one_passed_on_stays_listed_with_its_sender_for_a_week(self):
        self.messages.leave("Kim", "Orin", ASTRA)
        self.clock += 540
        self.assertEqual(self.messages.pass_on(" 1 ").id, 1)
        self.assertIsNone(self.messages.pass_on("1"))  # it isn't waiting any more
        self.assertIsNone(self.messages.pass_on("7"))
        self.assertIsNone(self.messages.pass_on("the Astra one"))
        self.assertEqual(self.messages.waiting(), [])
        listing = self.messages.listing()
        self.assertTrue(listing.startswith("Messages to pass on: none.\nMessages you passed on, each typed into"))
        self.assertIn('- From Kim, for Orin, said on Tuesday, December 15 at ', listing)
        self.assertIn(ASTRA, listing)
        # Said ones don't count against the ones that can wait.
        for _ in range(MAX_WAITING):
            self.assertNotIsInstance(self.messages.leave("Kim", "Josh", "Hello."), str)
        self.clock += KEEP_S - 1
        self.assertIn(ASTRA, self.messages.listing())
        self.clock += 2
        self.assertNotIn(ASTRA, self.messages.listing())

    def test_put_back_and_drop(self):
        kept = self.messages.leave("Kim", "Orin", ASTRA)
        said = self.messages.pass_on("1")
        self.messages.put_back(said)
        self.assertEqual(self.messages.waiting(), [kept])
        self.assertEqual(self.messages.drop("1"), kept)
        self.assertIsNone(self.messages.drop("1"))
        self.assertEqual(self.messages.listing(), "Messages to pass on: none.")

    def test_a_file_that_cannot_be_read_is_no_messages(self):
        self.path.parent.mkdir(parents=True)
        for broken in ("not json", '[{"id": 1}]', '{"id": 1}'):
            self.path.write_text(broken)
            self.assertEqual(self.messages.load(), [])

    def test_typed_in_from_the_command_line(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["leave", "--to", "Orin", ASTRA], self.messages), 0)
            self.assertEqual(main(["leave", "--from", "Josh", "--to", "Kim", "x" * (MAX_CHARS + 1)], self.messages), 1)
            self.assertEqual(main(["list"], self.messages), 0)
            self.assertEqual(main(["drop", "1"], self.messages), 0)
            self.assertEqual(main(["drop", "1"], self.messages), 1)
        self.assertIn("kept as number 1: from Kim, for Orin", out.getvalue())
        self.assertIn('1. From Kim, for Orin (waiting since Tuesday, December 15 at ', out.getvalue())
        self.assertEqual(self.messages.load(), [])


class PassingOn(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.folder = Path(self.dir.name)
        self.claude = _Claude()
        patch = mock.patch.object(brain_mod.anthropic, "Anthropic", return_value=self.claude)
        patch.start()
        self.addCleanup(patch.stop)
        self.messages = Messages(self.folder / "messages.json")
        self.messages.leave("Kim", "Orin", ASTRA)
        self.brain = Brain(Notes(self.folder / "notes.md"), Timers(self.folder / "timers.json"), messages=self.messages)

    def turn(self, heard: str, reply: str) -> str:
        self.claude.replies.append(reply)
        return " ".join(line.text for line in self.brain.reply(heard))

    def sent(self) -> str:
        return self.claude.sent[-1]["messages"][-1]["content"]

    def test_the_tag_is_found_and_never_spoken(self):
        said, memos = parse("Orin, Mom programmed a message into Armo's memory for you. [ Passed On : 3 ] Want the next one?")
        self.assertEqual(memos, [("passed on", "3")])
        self.assertNotIn("3", " ".join(line.text for line in said))
        self.assertNotIn("assed", " ".join(line.text for line in said))

    def test_said_once_then_listed_as_said(self):
        said = self.turn("Armo, next question. [In Orin's voice.]",
                         f"Orin, Mom programmed a message into Armo's memory for you: {ASTRA} [passed on: 1]")
        self.assertIn("Mom programmed a message", said)
        self.assertIn(f'- 1. From Kim, for Orin: "{ASTRA}"', self.sent())
        self.assertEqual(self.messages.waiting(), [])
        self.turn("She said that?", "Yes, Orin, it is from Mom.")
        self.assertIn("Messages to pass on: none.\nMessages you passed on", self.sent())
        self.assertIn("- From Kim, for Orin, said on ", self.sent())

    def test_nothing_is_marked_from_a_reply_that_was_cut_off(self):
        self.claude.replies.append(f"Orin, Mom programmed a message into Armo's memory for you. {ASTRA} [passed on: 1]")
        reply = self.brain.reply("Armo, next question.")
        next(reply)
        reply.close()  # someone talks over RMO before the reply has ended
        self.assertEqual(len(self.messages.waiting()), 1)

    def test_a_reply_nobody_heard_is_taken_back(self):
        self.turn("Armo, next question.", f"Orin, a message from Mom: {ASTRA} [passed on: 1]")
        self.assertEqual(self.messages.waiting(), [])
        self.brain.take_back()
        self.assertEqual(len(self.messages.waiting()), 1)

    def test_a_number_that_is_not_waiting_marks_nothing(self):
        self.turn("Armo, hello.", "Hello, Orin! [passed on: 9]")
        self.assertEqual(len(self.messages.waiting()), 1)

    def test_rmo_is_told_about_messages_only_when_it_keeps_them(self):
        self.assertIn("## MESSAGES TO PASS ON", self.brain.system)
        self.assertIn("programmed it into Armo's memory so that Armo would say it", self.brain.system)
        self.assertEqual(self.brain.system, system_prompt([], messages=True))
        without = Brain(Notes(self.folder / "notes.md"), Timers(self.folder / "timers.json"))
        self.assertNotIn("MESSAGES TO PASS ON", without.system)
        self.assertNotIn("{messages}", without.system)
        self.claude.replies.append("Hello! [passed on: 1]")
        list(without.reply("Armo, hello."))
        self.assertNotIn("Messages to pass on", self.sent())
        self.assertEqual(len(self.messages.waiting()), 1)


if __name__ == "__main__":
    unittest.main()
