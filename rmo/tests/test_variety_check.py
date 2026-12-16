"""No network or saved household data needed."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import variety_check as v


class Variety(unittest.TestCase):
    def setUp(self):
        self.original = v.rf.request(
            v.START,
            [(v.START, "test source")],
            ["established"],
            [v.rf.Thought("previous", v.START, "test source")],
        )["messages"][0]["content"]

    def test_control_and_factors(self):
        for name in ("original", "repeat"):
            self.assertEqual(v.change(self.original, name), self.original)
        self.assertEqual(v.change(self.original, "neutral"), self.original.replace(v.CUE, ""))
        for name in v.ALL:
            result = v.change(self.original, name)
            for term in ("test source", "established", "nothing", "no names", "not about any person"):
                self.assertIn(term, result)
            hidden = name in ("hidden", "both", "note")
            self.assertEqual("previous" in result, not hidden)
            self.assertEqual("drop <" in result, not hidden and name != "note_no_drop")
        for a, b in (("both", "note"), ("neutral", "note_carried")):
            self.assertEqual(v.change(self.original, a).replace(v.OPEN, v.NOTE), v.change(self.original, b))

    def test_hidden_does_not_disable_duplicate_check(self):
        row = {
            "n": 4,
            "after": {
                "diary": {str(v.START): ["old"], str(v.START + v.timedelta(days=3)): ["new"]},
                "about": [],
            },
            "model": "fake",
        }
        with tempfile.TemporaryDirectory() as folder:
            store = v.rf.Thoughts(Path(folder) / "test.json")
            store._write(v.START, [v.rf.Thought("Duplicate.", v.START, "old")])

            def create(**kw):
                self.assertNotIn("Duplicate", kw["messages"][0]["content"])
                return SimpleNamespace(
                    content=[SimpleNamespace(type="text", text="- Duplicate. | 1")],
                    usage=SimpleNamespace(input_tokens=1, output_tokens=1),
                    stop_reason="end_turn",
                )

            client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=create)))
            r = v.run_trial(row, "note", store, client)
            self.assertEqual(r["why"], "already there")

    def test_changed_prompt_fails_closed(self):
        with self.assertRaises(ValueError):
            v.change("changed", "note")
