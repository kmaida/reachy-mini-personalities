"""Checks for the family voice check's scoring: `.venv/bin/python -m unittest discover tests`."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from voice_check import CHECKS, LINES, Result, is_attempt, report  # noqa: E402


class Scoring(unittest.TestCase):
    def test_every_line_passes_when_heard_as_written(self):
        for line, kind in LINES:
            self.assertTrue(Result(line, kind, line).ok, line)
            self.assertTrue(is_attempt(line, line), line)
        self.assertEqual({kind for _, kind in LINES}, set(CHECKS))

    def test_a_missed_name_is_a_miss(self):
        self.assertFalse(Result("What do you think, Armo?", "name", "What do you think, our mo?").ok)
        self.assertFalse(Result("Armo, go to sleep.", "sleep", "Ah no, go to sleep.").ok)
        self.assertFalse(Result("Armo, not you.", "not you", "I'm not you.").ok)
        self.assertFalse(Result("Can you reach the top shelf?", "no name", "Can you, Reachy, the top shelf?").ok)
        self.assertTrue(Result("Armo, tell me a joke.", "name", "Arno, tell me a joke.").ok)  # a spelling the gate knows

    def test_other_talk_is_not_taken_for_the_line(self):
        self.assertTrue(is_attempt("Armo, what time is it?", "Our mo, what time is it?"))
        self.assertTrue(is_attempt("Armo?", "Ah, no."))
        self.assertFalse(is_attempt("Armo, what time is it?", "Did you finish your homework?"))
        self.assertFalse(is_attempt("Armo?", "Did you finish your homework?"))
        self.assertFalse(is_attempt("Armo, tell me a joke.", ""))

    def test_report(self):
        text = report("Sam", "robot mic", [
            Result("Armo, what time is it?", "name", "Armo, what time is it?"),
            Result("Armo, tell me a joke.", "name", "Arno, tell me a joke."),
            Result("What do you think, Armo?", "name", "What do you think, our mo?"),
            Result("Armo, go to sleep.", "sleep", "Armo, go to sleep."),
            Result("Can you reach the top shelf?", "no name", "Can you reach the top shelf?"),
        ])
        self.assertIn('RMO\'s name caught: 2 of 3. Written as: Armo 1, Arno 1. Missed where it was written: "our mo".', text)
        self.assertIn('Nap, wake and "not you": 1 of 1.', text)
        self.assertIn("Lines without the name that stayed without it: 1 of 1.", text)
        self.assertIn("Whole line heard word for word: 3 of 5.", text)
        self.assertIn(" MISSED  What do you think, Armo?", text)


if __name__ == "__main__":
    unittest.main()
