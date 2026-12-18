"""Earlier today (diary.py's `Earlier`): a few lines about today's talk from
before the last exchanges. The file and its thread's one step with a made-up
clock and a stand-in writer, the request with a stand-in for Claude, and what
goes beside a message.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_household_launch  # noqa: E402
from test_memory import _Claude  # noqa: E402

from rmo_chat import brain as brain_mod  # noqa: E402
from rmo_chat.brain import Brain  # noqa: E402
from rmo_chat.diary import (  # noqa: E402
    EARLIER_BACK, EARLIER_BATCH, EARLIER_LINES, FAILS, Days, Diary, Earlier, write_earlier,
)
from rmo_chat.memory import Notes  # noqa: E402
from rmo_chat.timers import Timers  # noqa: E402

FIRST = EARLIER_BACK + EARLIER_BATCH  # exchanges in a day before there are any lines


class _Day(unittest.TestCase):
    def setUp(self):
        self.dir = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.now = datetime(2026, 12, 17, 15, 0)
        self.days = Days(self.dir / "days", lambda: self.now)
        self.asked: list[tuple[list[str], list[str]]] = []  # what the writer was given: the lines so far, and the talk
        self.earlier = Earlier(self.days, self.write)
        self.said = 0

    def write(self, before: list[str], talk: list[dict]) -> list[str]:
        self.asked.append((before, [item["user"] for item in talk]))
        return [f"Around three, Armo was asked lines {talk[0]['user']} to {talk[-1]['user']}"]

    def talk(self, exchanges: int) -> None:
        for _ in range(exchanges):
            self.said += 1
            self.now += timedelta(minutes=1)
            self.days.add(str(self.said), f"Armo answers {self.said}")

    def file(self) -> Path:
        return self.dir / "days" / "2026-12-17.earlier.json"


class TheLines(_Day):
    def test_none_until_enough_of_the_day_has_gone_by(self):
        self.assertEqual((self.earlier.load(), self.earlier.listing()), ((0, []), ""))
        self.talk(FIRST - 1)
        self.assertFalse(self.earlier.catch_up())
        self.assertEqual((self.asked, self.file().exists()), ([], False))
        self.talk(1)
        self.assertTrue(self.earlier.catch_up())
        self.assertEqual(self.asked, [([], [str(n) for n in range(1, EARLIER_BATCH + 1)])])  # all but the last ones
        self.assertEqual(self.earlier.load(), (EARLIER_BATCH, ["Around three, Armo was asked lines 1 to 6"]))
        self.assertIn("Earlier today, before the talk you can still see word for word", self.earlier.listing())
        self.assertTrue(self.earlier.listing().endswith("\n- Around three, Armo was asked lines 1 to 6"))

    def test_written_again_from_the_lines_so_far_and_what_went_by_since(self):
        self.talk(FIRST)
        self.earlier.catch_up()
        self.talk(EARLIER_BATCH - 1)
        self.assertFalse(self.earlier.catch_up())
        self.talk(1)
        self.assertTrue(self.earlier.catch_up())
        self.assertEqual(self.asked[1], (["Around three, Armo was asked lines 1 to 6"], [str(n) for n in range(7, 13)]))
        self.assertEqual(self.earlier.load()[0], 2 * EARLIER_BATCH)
        self.assertFalse(self.earlier.catch_up())  # nothing new: no request

    def test_a_line_taken_back_changes_nothing_that_is_covered(self):
        self.talk(FIRST)
        self.earlier.catch_up()
        self.days.drop_last()  # "not you"
        self.assertFalse(self.earlier.catch_up())
        self.assertEqual(self.earlier.load()[0], EARLIER_BATCH)

    def test_a_new_day_starts_with_none(self):
        self.talk(FIRST)
        self.earlier.catch_up()
        self.now += timedelta(days=1)
        self.assertEqual((self.earlier.load(), self.earlier.listing()), ((0, []), ""))
        self.assertFalse(self.earlier.catch_up())
        self.assertFalse(self.file().exists())
        self.assertTrue((self.dir / "days" / "2026-12-17.jsonl").exists())  # the day's talk is the diarist's to finish

    def test_a_failed_request_is_tried_again_a_few_times_then_waits_for_more_talk(self):
        self.earlier.writer = mock.Mock(side_effect=OSError("no network"))
        self.talk(FIRST)
        with self.assertLogs("rmo.diary", "ERROR") as logs:
            for _ in range(FAILS + 2):
                self.assertFalse(self.earlier.catch_up())
        self.assertEqual((self.earlier.writer.call_count, len(logs.output)), (FAILS, FAILS))
        self.talk(1)
        with self.assertLogs("rmo.diary", "ERROR"):
            self.earlier.catch_up()
        self.assertEqual(self.earlier.writer.call_count, FAILS + 1)
        self.earlier.writer = self.write
        self.assertTrue(self.earlier.catch_up())

    def test_a_file_that_cannot_be_read_or_no_longer_fits_the_day(self):
        self.talk(FIRST)
        self.file().write_text("{not json")
        self.assertEqual(self.earlier.load(), (0, []))
        self.file().write_text(json.dumps({"covered": 500, "lines": ["Around noon, something"]}))
        self.assertTrue(self.earlier.catch_up())
        self.assertEqual(self.asked[-1][0], [])  # started over
        self.file().write_text(json.dumps({"covered": "six", "lines": "none"}))
        self.assertEqual(self.earlier.load(), (0, []))

    def test_stopped_while_the_request_was_out_and_nothing_is_written(self):
        stop = threading.Event()
        self.earlier.writer = lambda before, talk: stop.set() or ["Around three, a line"]
        self.talk(FIRST)
        self.assertFalse(self.earlier.catch_up(stop))
        self.assertFalse(self.file().exists())

    def test_without_a_writer_nothing_is_asked(self):
        self.earlier.writer = None
        self.talk(FIRST)
        self.assertFalse(self.earlier.catch_up())


class TheRequest(unittest.TestCase):
    def client(self, reply: str):
        self.sent = []

        def create(**request):
            self.sent.append(request)
            usage = SimpleNamespace(input_tokens=0, output_tokens=0)
            return SimpleNamespace(content=[SimpleNamespace(type="text", text=reply)], usage=usage, stop_reason="end_turn")

        return SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=create)))

    TALK = [{"at": "2026-12-17T15:01:00", "user": "Armo, what is a potato? [In Sam's voice.]", "reply": "A root you can eat!"}]

    def test_the_lines_so_far_and_the_talk_go_in_and_lines_come_out(self):
        reply = "Here you go:\n- Around 3 PM, Sam asked Armo what a potato is.\n-   \n- " + "x" * 400 + "\nThat is all."
        lines = write_earlier(["Around 2 PM, Armo told a riddle."], self.TALK, self.client(reply), "a-model")
        self.assertEqual(lines, ["Around 3 PM, Sam asked Armo what a potato is."])
        prompt = self.sent[0]["messages"][0]["content"]
        self.assertIn("so far:\n- Around 2 PM, Armo told a riddle.\n", prompt)
        self.assertIn("[3:01 PM] Person: Armo, what is a potato? [In Sam's voice.]\nArmo: A root you can eat!", prompt)
        self.assertIn("surprises, gifts and secrets", prompt)  # the diary's own rules for what is left out
        self.assertEqual(self.sent[0]["model"], "a-model")

    def test_nothing_so_far_says_so_and_too_many_lines_are_cut(self):
        reply = "\n".join(f"- Around 3 PM, thing {n}." for n in range(EARLIER_LINES + 3))
        self.assertEqual(len(write_earlier([], self.TALK, self.client(reply), "a-model")), EARLIER_LINES)
        self.assertIn("so far:\n(nothing yet)\n", self.sent[0]["messages"][0]["content"])

    def test_no_line_to_keep_or_told_to_stop(self):
        with self.assertRaises(ValueError):
            write_earlier([], self.TALK, self.client("Nothing to add."), "a-model")
        with self.assertRaises(InterruptedError):
            write_earlier([], self.TALK, self.client("- a line"), "a-model", stopping=lambda: True)
        self.assertEqual(self.sent, [])


class BesideAMessage(_Day):
    def setUp(self):
        super().setUp()
        self.claude = _Claude()
        self.enterContext(mock.patch.object(brain_mod.anthropic, "Anthropic", return_value=self.claude))

    def beside(self, earlier: Earlier | None) -> str:
        brain = Brain(Notes(self.dir / "notes.md"), Timers(self.dir / "timers.json"), days=self.days,
                      diary=Diary(self.dir / "diary.md", lambda: self.now), earlier=earlier)
        self.claude.replies.append("Armo doesn't remember that one. Can you remind Armo?")
        list(brain.reply("Armo, what did we talk about this afternoon?"))
        return self.claude.sent[-1]["messages"][-1]["content"]

    def test_the_lines_go_along_once_there_are_some(self):
        self.assertNotIn("Earlier today", self.beside(self.earlier))  # (that exchange is in the day's file too)
        self.talk(FIRST)
        self.earlier.catch_up()
        text = self.beside(self.earlier)
        self.assertIn("Earlier today, before the talk you can still see word for word", text)
        self.assertIn(f"- {self.earlier.load()[1][0]}\nYour timers", text)  # after the diary, before the timers
        self.assertNotIn("Earlier today, before", self.beside(None))

    def test_the_rules_name_the_three_things_and_the_one_answer(self):
        system = Brain(Notes(self.dir / "notes.md"), Timers(self.dir / "timers.json")).system
        self.assertIn('"Armo doesn\'t remember that one. Can you remind Armo?"', system)
        self.assertIn('under "Earlier today"', system)

    def test_the_app_keeps_them_outside_the_household_trial_only(self):
        launch = test_household_launch.Launch("test_launch_restart_and_disable").launch
        with mock.patch.dict(os.environ, {"RMO_IMITATION": "0"}):
            self.assertIsNone(launch(1, 0).earlier)
            brain = launch(0, 0)
        self.assertIsInstance(brain.earlier, Earlier)
        self.assertIsNotNone(brain.earlier.writer)


if __name__ == "__main__":
    unittest.main()
