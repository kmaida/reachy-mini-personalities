"""The late follow-up in the app's own loop (gate.py's `late`), with
test_timers.py's stand-ins. RMO is asked at 5 seconds and has answered by
about 9, so its follow-up window runs to about 19 and the late one to about 34.
What the patterns let through goes to Claude, which still judges.
"""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_timers import _App  # noqa: E402

ASKED = (5, "Armo, tell me about potatoes.")
TOLD = "Potatoes grow under the ground."


class LateFollowUp(_App):
    def said(self, lines: list[tuple], replies: list[str], until: float = 60) -> list[str]:
        self.claude.sent.clear()
        return [text for _, text in self.run_app(until, [ASKED, *lines], [TOLD, *replies])]

    def heard(self) -> list[str]:
        """Each line Claude was sent."""
        return [request["messages"][-2]["content"] for request in self.claude.sent]

    def test_a_line_that_carries_on_reaches_claude_and_is_answered(self):
        with self.assertLogs("rmo", "INFO") as logs:
            said = self.said([(24, "And then?")], ["Then people dig them up."])
        self.assertEqual(said, [TOLD, "Then people dig them up."])
        self.assertTrue(any("heard (late follow-up): And then?" in line for line in logs.output))
        self.assertIn("without your name", self.claude.sent[-1]["messages"][-1]["content"])

    def test_claude_still_judges_and_its_quiet_closes_the_window(self):
        said = self.said([(22, "And did you call Grandma?"), (27, "Why?")], ["[quiet]"])
        self.assertEqual(said, [TOLD])
        self.assertEqual(self.heard()[1:], ["And did you call Grandma?"])  # "Why?" stayed on the Mac

    def test_other_talk_in_that_time_stays_on_the_mac(self):
        with self.assertLogs("rmo", "INFO") as logs:
            said = self.said([(22, "Did you feed the cat?"), (26, "Mom, what about dinner?")], [])
        self.assertEqual((said, len(self.claude.sent)), ([TOLD], 1))
        self.assertEqual(sum("without RMO's name: not sent" in line for line in logs.output), 2)
        self.assertFalse(any("cat" in line or "dinner" in line for line in logs.output))  # nor its words in the log

    def test_too_late_needs_the_name(self):
        said = self.said([(40, "And then?")], [])
        self.assertEqual((said, len(self.claude.sent)), ([TOLD], 1))

    def test_a_short_answer_only_to_a_question_rmo_asked(self):
        said = self.said([(24, "Yes.")], [])
        self.assertEqual((said, len(self.claude.sent)), ([TOLD], 1))
        self.claude.replies.clear()
        self.claude.sent.clear()
        played = self.run_app(60, [ASKED, (24, "Yes.")], ["Do you want to hear about carrots too?", "Carrots are orange!"])
        self.assertEqual([text for _, text in played], ["Do you want to hear about carrots too?", "Carrots are orange!"])

    def test_an_answered_late_follow_up_opens_the_windows_again(self):
        said = self.said([(24, "And then?"), (30, "Really?")], ["Then people dig them up.", "Really!"])
        self.assertEqual(said, [TOLD, "Then people dig them up.", "Really!"])


class InTheTrial(_App):
    """The household trial keeps its own late reply (continuity.py): the gate's is not used there."""

    household = True

    def test_no_late_follow_up_from_the_gate(self):
        with mock.patch.dict(os.environ, {"RMO_SOCIAL": "1", "RMO_PHASE_1B1": "0"}), self.assertLogs("rmo", "INFO") as logs:
            self.run_app(60, [ASKED, (24, "And then?")], [TOLD])
        self.assertFalse(any("late follow-up" in line for line in logs.output))
        self.assertEqual(len(self.claude.sent), 1)


if __name__ == "__main__":
    unittest.main()
