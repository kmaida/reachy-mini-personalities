"""More said before RMO's first sound (the app's `_more`), in the app's own
loop with test_timers.py's stand-ins. RMO is asked at 5 seconds, has the
line at 6, and would make its first sound a little after 6.7. Someone speaks
before that.

Until 2026-12-18 RMO gave up 2.5 seconds after it was stopped, and often
dropped what the person went on to say as a line without its name.
"""

from __future__ import annotations

import sys
import threading
import unittest
from collections import deque
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_thinking_sounds import _TalkedOver  # noqa: E402
from test_timers import _App, _Ears, _Voice  # noqa: E402

from rmo_chat.app import MAX_MORE, RMOChat  # noqa: E402
from rmo_chat.brain import MORE_SAID, Brain  # noqa: E402
from rmo_chat.gate import Gate  # noqa: E402
from rmo_chat.memory import Notes  # noqa: E402

ASKED = "Armo, tell me about the painting."
FIRST = "It is a painting of a harbor."
BOTH = "A sailor painted that harbor."


class MoreSaid(_App):
    def rmo(self, lines: list[tuple], replies: list[str], over: tuple[float, ...]) -> list[str]:
        """What went on RMO's speaker, the greeting left out. `over`: when speech stops RMO."""
        self.claude.replies += replies
        self.claude.sent.clear()
        speaker = _TalkedOver(self.clock, over)
        ears, voice = _Ears(self.clock, 40), _Voice(self.clock, speaker)
        for line in [(5, ASKED), *lines]:
            ears.says(*line)
        self.brain = Brain(Notes(Path(self.dir.name) / "notes.md"), self.timers)
        RMOChat.__new__(RMOChat)._converse(self.robot, speaker, self.motion, voice, ears, self.brain, Gate(),
                                           self.timers, mock.MagicMock(), threading.Event())
        self.assertEqual(self.claude.replies, [])  # every reply the test wrote was asked for
        return [text for _, text in speaker.played][1:]

    def heard(self) -> list[str]:
        """Each line Claude was sent."""
        return [request["messages"][-2]["content"] for request in self.claude.sent]

    def test_the_same_person_carries_on_and_gets_one_answer_to_all_of_it(self):
        with self.assertLogs("rmo", "INFO") as logs:
            said = self.rmo([(6.2, "And who painted it?", 1.5, True)], [FIRST, BOTH], over=(6.3,))
        self.assertEqual(said, [BOTH])  # never the answer to half of it
        self.assertEqual(self.heard(), [ASKED, "And who painted it?"])
        again = self.claude.sent[1]["messages"]
        self.assertIn(MORE_SAID, again[-1]["content"])
        self.assertNotIn("Someone just spoke before you had finished", again[-1]["content"])
        # The first line is still there, unanswered, and the answer nobody heard is not passed on.
        self.assertEqual([m["content"] for m in again[-4:-2]], [ASKED, "..."])
        self.assertTrue(any("heard (more): And who painted it?" in line for line in logs.output))
        self.assertTrue(any("thinking again about all of it" in line for line in logs.output))

    def test_however_long_they_go_on(self):
        # Eight seconds more: until 2026-12-18 RMO gave up after 2.5 and said nothing at all.
        with self.assertLogs("rmo", "INFO") as logs:
            said = self.rmo([(6.2, "And who painted it, and when, and where is it now?", 8.0, True)], [FIRST, BOTH],
                            over=(6.3,))
        self.assertEqual(said, [BOTH])
        self.assertFalse(any("leaving the rest unsaid" in line for line in logs.output))

    def test_a_sound_with_no_words_and_rmo_goes_on_with_its_answer(self):
        for sound in ("Hmm.", ""):
            with self.subTest(sound=sound):
                self.assertEqual(self.rmo([(6.2, sound, 1.0, True)], [FIRST], over=(6.3,)), [FIRST])
                self.assertEqual(len(self.claude.sent), 1)

    def test_the_same_words_again_get_one_answer(self):
        self.assertEqual(self.rmo([(6.2, ASKED, 1.0, True)], [FIRST], over=(6.3,)), [FIRST])
        self.assertEqual(len(self.claude.sent), 1)

    def test_what_the_first_answer_saved_is_taken_back(self):
        self.rmo([(6.2, "No, make it ten minutes.", 1.0, True)],
                 ["Okay, twenty minutes! [timer: 1200 | egg]", "Okay, ten minutes! [timer: 600 | egg]"], over=(6.3,))
        (timer,) = self.timers.items  # one timer, the ten-minute one
        self.assertTrue(500 < timer.at - self.timers.now() <= 600)

    def test_people_who_go_on_talking_are_added_only_so_often(self):
        more = [(6.2 + 1.2 * n, f"And part {n + 2}.", 1.0, True) for n in range(MAX_MORE + 1)]
        over = tuple(6.3 + 1.2 * n for n in range(MAX_MORE + 1))
        replies = ["An answer to the first part.", "An answer to two parts.", "An answer to three parts.",
                   "An answer to all the parts it was sent."][:MAX_MORE + 1]
        with self.assertLogs("rmo", "INFO") as logs:
            said = self.rmo(more, replies, over=over)
        self.assertEqual(said, [replies[-1]])  # the answer it had, once they had finished
        parts = [ASKED] + [text for _, text, _, _ in more[:MAX_MORE]]
        self.assertEqual(self.heard(), parts)  # the last one stayed here
        # The last request has every part, in order, each still unanswered, and none of the answers nobody heard.
        history = [m["content"] for m in self.claude.sent[-1]["messages"][:-1]]
        self.assertEqual(history, [x for part in parts[:-1] for x in (part, "...")] + [parts[-1]])
        self.assertTrue(any("people went on talking before RMO could answer" in line for line in logs.output))


    def test_a_noise_that_comes_to_no_line_and_rmo_goes_on(self):
        # Something stops RMO at 6.3 seconds (a door, a cough too short to be a line) and nothing follows.
        with self.assertLogs("rmo", "INFO") as logs:
            self.assertEqual(self.rmo([], [FIRST], over=(6.3,)), [FIRST])
        self.assertEqual(len(self.claude.sent), 1)
        self.assertTrue(any("stopped by a sound with no words before its answer began" in line for line in logs.output))

    def test_nothing_comes_between_the_parts_of_one_exchange(self):
        # A line of its own ends just before the one that stops RMO: it is answered after the exchange, not inside it.
        said = self.rmo([(6.05, "Armo, what day is it?", 0.2), (6.1, "And who painted it?", 1.5, True)],
                        [FIRST, BOTH, "It is Thursday."], over=(6.4,))
        self.assertEqual(said, [BOTH, "It is Thursday."])
        self.assertEqual(self.heard(), [ASKED, "And who painted it?", "Armo, what day is it?"])
        self.assertEqual([m["content"] for m in self.claude.sent[1]["messages"][-4:-2]], [ASKED, "..."])


class TheVerdictBefore(unittest.TestCase):
    """`_respond` by itself, with a Claude that takes a second to decide while someone speaks."""

    def respond(self, quiet: bool):
        from test_timers import Clock

        from rmo_chat import app as app_mod

        clock = Clock()
        self.enterContext(mock.patch.object(app_mod, "time", SimpleNamespace(monotonic=clock, sleep=clock.sleep)))
        speaker = _TalkedOver(clock, over=(0.3,))
        ears, waiting = _Ears(clock, 30), deque()
        ears.says(0.2, "Then we went to the lake.", 2.0, True)

        def reply(text, timing, interrupted=None, **kw):
            clock.sleep(1.0)  # Claude is deciding, and someone speaks meanwhile
            stopped = interrupted()  # the app's own check: it waits the speech out
            timing["quiet"], timing["answered"] = quiet, not quiet
            if not stopped:
                yield  # (never reached here: words stop the answer)

        self.brain = SimpleNamespace(reply=reply, cut_short=lambda heard, **kw: None, spoke_at=None)
        turn = SimpleNamespace(speech_end=clock(), interrupted=False, audio="a line", started=clock())
        self.began = RMOChat.__new__(RMOChat)._respond(
            speaker, mock.MagicMock(), _Voice(clock, speaker), ears, self.brain, mock.MagicMock(),
            "We saw a heron today.", turn, clock(), 0.2, waiting, threading.Event(), named=False)
        return waiting

    def test_what_follows_a_line_that_was_not_for_rmo_gets_no_standing(self):
        (after,) = self.respond(quiet=True)
        self.assertEqual((after.more, after.interrupted), (0, False))  # an ordinary line: it needs the name
        # (That it then goes nowhere, through the app's own gate: test_thinking_sounds.py's
        # test_a_line_over_an_answer_rmo_didnt_have_needs_its_name.)

    def test_what_follows_a_line_rmo_was_answering_belongs_with_it(self):
        (after,) = self.respond(quiet=False)
        self.assertEqual((after.more, after.interrupted), (1, True))
        # And RMO hasn't answered anyone yet: nothing is reported as said, to the app or to Claude.
        self.assertEqual((self.began, self.brain.spoke_at), (None, None))


if __name__ == "__main__":
    unittest.main()
