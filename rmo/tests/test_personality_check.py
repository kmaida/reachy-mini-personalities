"""Offline checks for the personality experiment. No robot, network or family memory."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_memory import _Claude
import personality_check as check


class Personality(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.client = _Claude()
        self.client.close = lambda: None
        self.enterContext(patch.object(check.brain.anthropic, "Anthropic", return_value=self.client))

    def request(self, probe, arm):
        row = check.trial(probe, arm, [], self.folder, False)
        self.assertNotIn("reply", row)
        self.assertFalse(self.client.sent)
        return json.loads((self.folder / (row["request"] + ".json")).read_text())

    def test_only_target_example_changes(self):
        for probe in sorted(check.COMPARE):
            with self.subTest(probe=probe):
                original = self.request(probe, "live")
                self.assertEqual(original, self.request(probe, "repeat"))
                old = check.STYLE[probe][0] if probe in check.STYLE else check.EXAMPLE
                for arm in ("swap", "omit"):
                    modified = self.request(probe, arm)
                    self.assertNotIn(old, modified["system"][0]["text"])
                    modified["system"][0]["text"] = original["system"][0]["text"]
                    self.assertEqual(original, modified)

    def test_color_examples_are_isolated(self):
        for arm in ("omit", "swap"):
            data = json.dumps(self.request("color", arm)).lower()
            self.assertNotIn("orange", data)
            self.assertEqual("purple" in data, arm == "swap")
            self.assertNotIn("teal", data)
        self.assertIn("teal", json.dumps(self.request("known", "swap")))

    def test_context_and_speaker(self):
        context = self.request("literal", "live")["messages"][-1]["content"]
        for term in ("lighthouse", "reading nook", "Neev", "teal"):
            self.assertIn(term, context)
        turns = self.request("speaker", "live")["messages"]
        self.assertIn("Mira's voice", turns[0]["content"])
        self.assertIn("Sol", turns[-1]["content"].split("Your notes")[0])

    def test_retraction_and_interruption(self):
        for action in ("retract", "interrupt"):
            b = check.fixture(self.folder, "color", "live", [])
            self.client.replies.append("Teal! [self: Armo's favorite color is teal]")
            list(b.reply(check.COLOR))
            self.assertEqual(len(b.me.load()), 1)
            if action == "retract":
                b.told_not_you("That wasn't for you.")
            else:
                b.cut_short("")
            self.assertEqual(b.me.load(), [])
            self.assertNotIn("teal", str(b.days.recent(12)).lower())

    def test_flags_uninvited_memory_and_repetition(self):
        for probe in ("weak", "math", "again", "literal", "quiet"):
            row = dict(probe=probe, before=[], after=[], reply="Eight!")
            self.assertNotIn("check-callback", check.markers(row))
            for text in ("Eight, like our lighthouse!", "Teal again!", "The reading nook."):
                row["reply"] = text
                self.assertIn("check-callback", check.markers(row))

    def test_prompt_drift_fails_loudly(self):
        with self.assertRaises(ValueError):
            check.variant("An edited prompt", "color", "omit")
