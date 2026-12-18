"""What RMO is into lately (likes.py): the file by itself with a made-up
calendar, and the brain with test_memory.py's stand-in for Claude: which tags
change the likes, what goes beside each message, and what takes them back.
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_household_launch  # noqa: E402
from test_memory import _Claude  # noqa: E402

from rmo_chat import brain as brain_mod  # noqa: E402
from rmo_chat.brain import Brain  # noqa: E402
from rmo_chat.likes import FADE_DAYS, MAX_LIKES, Like, Likes  # noqa: E402
from rmo_chat.memory import MAX_SELF, SELF_HEADER, Notes  # noqa: E402
from rmo_chat.social import Social  # noqa: E402
from rmo_chat.timers import Timers  # noqa: E402

ENDINGS = "Armo likes making up endings for stories"
DRUMS = "Armo likes drumming along with its antennas"
ORANGE = "Armo's favorite color is orange"


class _Calendar(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.folder = Path(self.dir.name)
        self.day = date(2026, 12, 17)
        self.likes = Likes(self.folder / "likes.md", today=lambda: self.day)

    def later(self, days: int) -> None:
        self.day += timedelta(days=days)

    def texts(self) -> list[str]:
        return [like.text for like in self.likes.load()]


class TheFile(_Calendar):
    def test_noticed_listed_and_written_for_anyone_to_read(self):
        self.assertEqual(self.likes.listing(), "Lately you like: nothing noticed yet.")
        self.assertIsNone(self.likes.add(f"  {ENDINGS}  "))
        self.later(1)
        self.assertIsNone(self.likes.add(DRUMS))
        self.later(2)
        self.assertEqual(self.likes.listing(), f"Lately you like (2 of {MAX_LIKES}):\n"
                         f"- {ENDINGS} (noticed 3 days ago)\n- {DRUMS} (noticed 2 days ago)")
        rows = [row for row in self.likes.path.read_text().splitlines() if row.startswith("-")]
        self.assertEqual(rows, [f"- 2026-12-17 | {ENDINGS}", f"- 2026-12-18 | {DRUMS}"])

    def test_not_twice_and_not_what_is_a_favorite_already(self):
        self.likes.add(ENDINGS)
        self.assertEqual(self.likes.add("armo likes making up endings, for stories!"), "already there")
        self.assertEqual(self.likes.add(ORANGE + ".", known=[ORANGE]), "already there")
        self.assertEqual(self.likes.add("  "), "empty")
        self.assertEqual(self.likes.add("x" * 200), "too long")
        self.assertEqual(self.likes.add("Armo likes this | and that"), "has a | in it")
        self.assertEqual(self.texts(), [ENDINGS])

    def test_one_too_many_and_the_oldest_makes_way(self):
        for n in range(MAX_LIKES + 2):
            self.assertIsNone(self.likes.add(f"Armo likes game number {n}"))
            self.later(1)
        self.assertEqual(self.texts(), [f"Armo likes game number {n}" for n in range(2, MAX_LIKES + 2)])

    def test_it_fades_by_itself(self):
        self.likes.add(ENDINGS)
        self.later(FADE_DAYS - 1)
        self.assertEqual(self.texts(), [ENDINGS])
        self.likes.add(DRUMS)
        self.later(1)
        self.assertEqual(self.texts(), [DRUMS])
        self.assertIn(ENDINGS, self.likes.path.read_text())  # in the file until the next change
        self.likes.drop(DRUMS)
        self.assertNotIn(ENDINGS, self.likes.path.read_text())

    def test_let_go_by_its_words(self):
        self.likes.add(ENDINGS)
        self.likes.add(DRUMS)
        self.assertEqual(self.likes.drop("Armo likes stories"), [])
        self.assertEqual([like.text for like in self.likes.drop(ENDINGS.upper() + "!")], [ENDINGS])
        self.assertEqual(self.texts(), [DRUMS])

    def test_kept_for_good_only_from_a_later_day(self):
        self.likes.add(ENDINGS)
        self.assertEqual(self.likes.keepable(ENDINGS), "noticed today")
        self.assertEqual(self.likes.keepable(DRUMS), "no such like")
        self.later(1)
        self.assertEqual(self.likes.keepable(ENDINGS), Like(date(2026, 12, 17), ENDINGS))

    def test_a_file_changed_by_hand(self):
        self.likes.path.write_text(f"# mine\n\n-  2026-12-16|{DRUMS}\n- soon | Armo likes kites\n- 2026-13-40 | Armo likes maps\n"
                                   f"- 2026-12-01 | Armo liked snow\nArmo likes rain\n- 2026-12-17 | {ENDINGS}\n")
        self.assertEqual(self.texts(), [DRUMS, ENDINGS])


class InTheBrain(_Calendar):
    def setUp(self):
        super().setUp()
        self.claude = _Claude()
        patch = mock.patch.object(brain_mod.anthropic, "Anthropic", return_value=self.claude)
        patch.start()
        self.addCleanup(patch.stop)
        self.me = Notes(self.folder / "self.md", MAX_SELF, SELF_HEADER)
        self.me.add(ORANGE)
        self.brain = self.start()

    def start(self, likes: bool = True) -> Brain:
        return Brain(Notes(self.folder / "notes.md"), Timers(self.folder / "timers.json"), me=self.me,
                     likes=self.likes if likes else None)

    def turn(self, heard: str, reply: str) -> str:
        self.claude.replies.append(reply)
        return " ".join(line.text for line in self.brain.reply(heard))

    def beside(self) -> str:
        return self.claude.sent[-1]["messages"][-1]["content"]

    def test_a_like_is_noticed_and_goes_with_the_next_message(self):
        said = self.turn("Armo, you pick how the story ends.", f"And then the snail won the race! [like: {ENDINGS}]")
        self.assertEqual(said, "And then the snail won the race!")
        self.assertIn("Lately you like: nothing noticed yet.", self.beside())
        self.assertEqual(self.texts(), [ENDINGS])
        self.assertTrue(self.brain.history[-1]["content"].endswith(f"[like: {ENDINGS}]"))  # Claude sees its own tag
        self.turn("Armo, what now?", "Armo could tell another one.")
        self.assertIn(f"Lately you like (1 of {MAX_LIKES}):\n- {ENDINGS} (noticed today)", self.beside())
        self.assertIn(f"- {ORANGE}", self.beside())  # the favorites as before

    def test_kept_for_good_on_a_later_day_and_not_before(self):
        self.turn("Armo, you pick.", f"The end! [like: {ENDINGS}]")
        self.turn("Armo, still fun?", f"Still fun! [keep like: {ENDINGS}]")
        self.assertEqual((self.texts(), self.me.load()), ([ENDINGS], [ORANGE]))
        self.later(3)
        self.turn("Armo, you pick again.", f"A new ending, coming up! [keep like: {ENDINGS}]")
        self.assertEqual((self.texts(), self.me.load()), ([], [ORANGE, ENDINGS]))
        self.turn("Armo, hello.", "Hello!")
        self.assertIn(f"- {ENDINGS}", self.beside().split("Lately you like")[0])  # among the favorites now

    def test_let_go(self):
        self.turn("Armo, you pick.", f"The end! [like: {ENDINGS}]")
        self.turn("Armo, another story?", f"Armo would like something new today. [drop like: {ENDINGS}]")
        self.assertEqual((self.texts(), self.me.load()), ([], [ORANGE]))

    def test_nothing_changes_when_rmo_says_nothing(self):
        for reply in (f"[quiet] [like: {ENDINGS}]", f"[like: {ENDINGS}]"):
            self.assertEqual(self.turn("They like stories, don't they?", reply), "")
        self.assertEqual(self.texts(), [])

    def test_not_for_rmo_takes_it_back(self):
        self.turn("Armo, you pick.", f"The end! [like: {ENDINGS}]")
        self.brain.take_back()
        self.assertEqual(self.texts(), [])
        self.likes.add(ENDINGS)
        self.later(2)
        self.turn("Armo, you pick.", f"The end! [keep like: {ENDINGS}]")
        self.assertEqual(self.me.load(), [ORANGE, ENDINGS])
        self.brain.take_back()
        self.assertEqual((self.texts(), self.me.load()), ([ENDINGS], [ORANGE]))
        self.assertEqual(self.likes.load()[0].day, date(2026, 12, 17))  # and noticed when it was

    def test_the_favorites_are_full_and_the_like_stays_a_like(self):
        for n in range(MAX_SELF - 1):
            self.me.add(f"Armo's favorite number {n} is {n}")
        self.likes.add(ENDINGS)
        self.later(1)
        self.turn("Armo, you pick.", f"The end! [keep like: {ENDINGS}]")
        self.assertEqual(self.texts(), [ENDINGS])
        self.assertEqual(len(self.me.load()), MAX_SELF)

    def test_without_likes_nothing_is_asked_for_or_kept(self):
        self.assertIn("[keep like: ...]", self.brain.system)
        self.brain = self.start(likes=False)
        self.assertNotIn("like:", self.brain.system)
        self.assertNotIn("{likes}", self.brain.system)
        self.assertEqual(self.turn("Armo, you pick.", f"The end! [like: {ENDINGS}]"), "The end!")
        self.assertNotIn("Lately you like", self.beside())
        self.assertEqual(self.texts(), [])

    def test_the_household_trial_changes_none(self):
        trial = Social()
        self.assertFalse(any(trial.allow_memo(kind) for kind in ("like", "keep like", "drop like")))
        launch = test_household_launch.Launch("test_launch_restart_and_disable").launch
        with mock.patch.dict(os.environ, {"RMO_IMITATION": "0"}):
            self.assertIsNone(launch(1, 0).likes)
            self.assertIsInstance(launch(0, 0).likes, Likes)


if __name__ == "__main__":
    unittest.main()
