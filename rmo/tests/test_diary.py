"""Checks for RMO's past that need no robot and no Claude: `.venv/bin/python -m unittest discover tests`.

  - a day runs from four in the morning to four the next morning
  - each exchange RMO answers is written to today's file; quiet ones, and ones
    "not you" takes back, are not; a reply cut short is kept as it was heard
  - after a restart RMO starts from today's last exchanges, marked with their time
  - the diary keeps seven days, is written from finished days only, and a
    day's file is deleted only once its entry is in (or it is too old to need one)
  - what RMO decides about itself, and the diary, go with each message;
    [self: ...] keeps a fact and [forget diary: ...] takes a line out

Claude is replaced here by stand-ins.
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from test_memory import _Claude  # noqa: E402

from rmo_chat import brain as brain_mod  # noqa: E402
from rmo_chat.brain import Brain  # noqa: E402
from rmo_chat.diary import FAILS, KEEP_DAYS, Diarist, Days, Diary, day_of, read_entry  # noqa: E402
from rmo_chat.memory import Notes  # noqa: E402
from rmo_chat.timers import Timers  # noqa: E402

NOW = datetime(2026, 12, 11, 15, 30)
TODAY = date(2026, 12, 11)


class Clock:
    def __init__(self, now: datetime = NOW):
        self.now = now

    def __call__(self) -> datetime:
        return self.now


class Files(unittest.TestCase):
    def setUp(self):
        self.dir = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.clock = Clock()
        self.days = Days(self.dir / "days", self.clock)
        self.diary = Diary(self.dir / "diary.md", self.clock)

    def test_a_day_runs_from_four_to_four(self):
        for when, day in [(datetime(2026, 12, 11, 3, 59), date(2026, 12, 10)),
                          (datetime(2026, 12, 11, 4, 0), TODAY), (datetime(2026, 12, 11, 23, 59), TODAY)]:
            self.assertEqual(day_of(when), day, when)

    def test_recent_skips_broken_rows_and_stops_after_enough_valid_ones(self):
        for i in range(20):
            self.days.add(str(i), "Heard")
        with self.days._file(TODAY).open("a") as f:
            f.write('{"user":1}\n{broken\n')
        with mock.patch("rmo_chat.diary.json.loads", wraps=json.loads) as decode:
            self.assertEqual([r["user"] for r in self.days.recent(2)], ["18", "19"])
            self.assertEqual(decode.call_count, 4)
        self.assertEqual(self.days.recent(0), [])
        self.assertEqual(len(Days.read(self.days._file(TODAY))), 20)

    def test_diary_keeps_seven_days_and_shows_them_by_how_long_ago(self):
        for ago in range(1, KEEP_DAYS + 3):
            self.diary.put(TODAY - timedelta(days=ago), [f"Line from {ago} days ago."])
        self.diary.prune()
        self.assertEqual(sorted(self.diary.load()), [TODAY - timedelta(days=d) for d in range(KEEP_DAYS, 0, -1)])
        listing = self.diary.listing()
        self.assertIn("Thursday, December 10 (yesterday)\n- Line from 1 days ago.", listing)
        self.assertIn("(7 days ago)", listing)
        self.assertNotIn("8 days ago", listing)

    def test_diary_is_a_file_a_person_can_edit(self):
        self.diary.put(TODAY - timedelta(days=1), ["Sam played dinosaur trivia."])
        self.diary.path.write_text(self.diary.path.read_text() + "- Sam won, by one point.\n## not a date\n- lost\n")
        self.assertEqual(self.diary.load(), {TODAY - timedelta(days=1): ["Sam played dinosaur trivia.",
                                                                          "Sam won, by one point."]})

    def test_forget_a_line_by_its_words_or_everything(self):
        self.diary.put(TODAY - timedelta(days=1), ["Sam played dinosaur trivia.", "Sam won."])
        self.assertEqual(self.diary.forget("sam played Dinosaur trivia"),
                         {TODAY - timedelta(days=1): ["Sam played dinosaur trivia."]})
        self.assertEqual(self.diary.forget("Sam played"), {})
        self.assertEqual(self.diary.load(), {TODAY - timedelta(days=1): ["Sam won."]})
        self.assertEqual(self.diary.forget("everything"), {TODAY - timedelta(days=1): ["Sam won."]})
        self.assertEqual(self.diary.listing(), "Your diary: nothing yet.")

    def test_writer_lines_are_kept_short_and_few(self):
        reply = "Here you go:\n- One.\n-   Two,  spaced.\n- " + "x" * 300 + "\n- 3\n- 4\n- 5\n- 6"
        self.assertEqual(read_entry(reply), ["One.", "Two, spaced.", "3", "4", "5"])

    def diarist(self, writer) -> Diarist:
        return Diarist(self.days, self.diary, writer)

    def talk_on(self, when: datetime, user: str = "Armo, let's play trivia.", reply: str = "Yay!") -> None:
        self.clock.now = when
        self.days.add(user, reply)
        self.clock.now = NOW

    def test_finished_days_become_entries_and_their_files_go(self):
        yesterday = NOW - timedelta(days=1)
        self.talk_on(yesterday)
        self.talk_on(NOW.replace(hour=2))  # still yesterday's
        self.talk_on(NOW)  # today: not touched
        self.clock.now = NOW.replace(hour=4, minute=5)
        self.assertEqual(self.days.finished(), [])  # a reply just before four can still change
        self.clock.now = NOW
        asked = []
        self.diarist(lambda day, talk: asked.append((day, len(talk))) or ["Sam played trivia."]).catch_up()
        self.assertEqual(asked, [(yesterday.date(), 2)])
        self.assertEqual(self.diary.load(), {yesterday.date(): ["Sam played trivia."]})
        self.assertEqual([p.stem for p in (self.dir / "days").glob("*.jsonl")], ["2026-12-11"])

    def test_no_request_for_a_day_already_written_or_too_old(self):
        self.diary.put(TODAY - timedelta(days=1), ["Already here."])
        self.talk_on(NOW - timedelta(days=1))
        self.talk_on(NOW - timedelta(days=KEEP_DAYS + 1))
        with mock.patch.object(Days, "read", side_effect=AssertionError("redundant read")):
            self.diarist(lambda day, talk: self.fail("no request")).catch_up()
        self.assertEqual(self.diary.load(), {TODAY - timedelta(days=1): ["Already here."]})
        self.assertEqual(list((self.dir / "days").glob("*.jsonl")), [])

    def test_a_failed_request_keeps_the_day_and_gives_up_after_a_few(self):
        self.talk_on(NOW - timedelta(days=1))
        tries = []

        def failing(day, talk):
            tries.append(day)
            raise ConnectionError("no network")

        diarist = self.diarist(failing)
        for _ in range(FAILS + 2):
            diarist.catch_up()
        self.assertEqual(len(tries), FAILS)
        self.assertEqual(len(self.days.finished()), 1)
        with mock.patch.object(Days, "read", side_effect=AssertionError("exhausted retries")):
            diarist.catch_up()
            self.clock.now += timedelta(days=KEEP_DAYS)
            diarist.catch_up()
        self.assertEqual(diarist.fails, {})
        self.assertEqual(self.days.finished(), [])


class Talking(unittest.TestCase):
    def setUp(self):
        self.dir = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.clock = Clock()
        self.claude = _Claude()
        self.enterContext(mock.patch.object(brain_mod.anthropic, "Anthropic", return_value=self.claude))
        self.brain = self.start()

    def start(self) -> Brain:
        """RMO starting up, with the same files."""
        return Brain(Notes(self.dir / "notes.md"), Timers(self.dir / "timers.json"),
                     me=Notes(self.dir / "self.md", max_notes=2), days=Days(self.dir / "days", self.clock),
                     diary=Diary(self.dir / "diary.md", self.clock))

    def turn(self, heard: str, reply: str) -> str:
        self.claude.replies.append(reply)
        return " ".join(line.text for line in self.brain.reply(heard))

    def today(self) -> list[tuple[str, str]]:
        return [(item["user"], item["reply"]) for item in self.brain.days.recent(100)]

    def sent(self) -> str:
        return self.claude.sent[-1]["messages"][-1]["content"]

    def test_only_talk_with_rmo_is_written_down(self):
        self.turn("Armo, what's a narwhal?", "A whale with a tusk!")
        self.turn("Pass the salt.", "[quiet]")
        self.turn("Armo, is it raining?", "No rain today!")
        self.brain.told_not_you("Armo, that wasn't for you.")
        self.assertEqual(self.today(), [("Armo, what's a narwhal?", "A whale with a tusk!")])

    def test_a_reply_cut_short_is_written_as_it_was_heard(self):
        self.turn("Armo, tell me about narwhals.", "A whale with a tusk! It lives in the Arctic.")
        self.brain.cut_short("A whale with a tusk!")
        [(user, reply)] = self.today()
        self.assertEqual(reply, "A whale with a tusk!")
        self.assertEqual(user, "Armo, tell me about narwhals.")  # what nobody heard stays out
        self.assertIn("It lives in the Arctic.", self.brain.history[-2]["content"])  # but the history has it

    def test_a_restart_picks_up_today_with_the_time(self):
        self.clock.now = NOW - timedelta(days=1)
        self.turn("Armo, yesterday's question.", "Yesterday's answer.")
        self.clock.now = NOW.replace(hour=8, minute=12)
        self.turn("Armo, I'm making pancakes.", "Yum, pancakes!")
        self.clock.now = NOW
        self.brain = self.start()
        self.assertEqual(self.brain.history, [
            {"role": "user", "content": "Armo, I'm making pancakes. [Earlier today, at 8:12 AM.]"},
            {"role": "assistant", "content": "Yum, pancakes!"}])

    def test_self_facts_and_diary_go_with_each_message(self):
        self.brain.diary.put(TODAY - timedelta(days=1), ["Sam played dinosaur trivia."])
        said = self.turn("Armo, what's your favorite color?",
                         "Orange! [self: Armo's favorite color is orange]")
        self.assertEqual(said, "Orange!")
        self.assertIn("About you: nothing decided yet.", self.sent())
        self.assertIn("(yesterday)\n- Sam played dinosaur trivia.", self.sent())
        self.turn("Armo, and your favorite food?", "Bolts! [self: Armo's favorite food is bolts]")
        self.turn("Armo, favorite song?", "Hmm!")
        self.assertIn("About you (2 of 2). The list is full", self.sent())
        self.assertIn("- Armo's favorite color is orange", self.sent())

    def test_forget_diary_and_not_you_puts_it_back(self):
        yesterday, before = TODAY - timedelta(days=1), TODAY - timedelta(days=2)
        self.brain.diary.put(yesterday, ["Sam played dinosaur trivia.", "Sam won."])
        self.turn("Armo, forget about the trivia.", "Okay, gone! [forget diary: Sam played dinosaur trivia.]")
        self.assertEqual(self.brain.diary.load(), {yesterday: ["Sam won."]})
        self.brain.diary.put(before, ["Written meanwhile."])  # the diarist, on its own thread
        self.brain.told_not_you("That wasn't for you, Armo.")
        self.assertEqual(self.brain.diary.load(), {before: ["Written meanwhile."],
                                                   yesterday: ["Sam won.", "Sam played dinosaur trivia."]})


if __name__ == "__main__":
    unittest.main()
