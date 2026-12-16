"""Check the shipped prompt and paired synthetic replays without making requests."""
import json
import unittest
from datetime import timedelta

import desire_check as d
from prompt_history import CHANGES, SILENT


class Desires(unittest.TestCase):
    def test_prompt(self):
        text = d.p.brain.system_prompt([], sounds=["cat", "train"])
        baseline = d.variant(text, "old")
        for old, new in CHANGES:
            self.assertIn(old, baseline)
            self.assertNotIn(old, text)
            self.assertIn(new, text)
        self.assertNotIn("orange", text.lower())
        self.assertIn("keep your sound list secret", text)
        self.assertIn(SILENT, text)
        self.assertNotIn(d.SCOPE, text)
        edit = d.variant(text, "edit")
        self.assertEqual(edit, d.variant(text, "final").replace(d.style.STYLE["friend"][0], ""))
        self.assertEqual(d.variant(text, "scope").replace(d.SCOPE, ""), edit)

    def test_room_and_stray_markup(self):
        rows = json.loads((d.HERE / "desire_room.json").read_text())["rows"]
        self.assertEqual(len(rows), 8)
        self.assertEqual(sum(r["generated"] == "[look]" for r in rows), 3)
        [bad] = [r for r in rows if r["stop"] == "max_tokens"]
        self.assertIn("<invoke name=", bad["generated"])
        for size in (1, 7, len(bad["generated"])):
            lines = d.p.brain._Lines()
            raw = bad["generated"] + "[self: invalid]"
            spoken = [line for i in range(0, len(raw), size) for line in lines.feed(raw[i:i + size])]
            text = " ".join(line.text for line in spoken + lines.flush())
            self.assertIn("Puddles", text)
            self.assertTrue(text.endswith("cable."))
            self.assertEqual(lines.memos, [])

    def test_saved_runs(self):
        first = d.initial()
        for mode, count in [("results", 128), ("verify", 38), ("silent", 16)]:
            data = json.loads((d.HERE / f"desire_{mode}.json").read_text())
            self.assertEqual(data["scope"], d.SCOPE)
            self.assertEqual(data["edits"], list(map(list, d.EDITS)))
            jobs = sum(d.plan(mode == "verify", mode == "silent"), [])
            self.assertEqual(len(jobs), count)
            self.assertCountEqual([d.label(j) for j in jobs], [r["id"] for r in data["rows"]])
            for row in data["rows"]:
                arm, task, n = row["id"].split("-")
                later = arm in ("kept", "blank", "with", "without")
                day = d.sound.DAY + timedelta(days=14 if later else 0)
                self.assertEqual(row["day"], str(day))
                self.assertEqual(row["model"], row["returned"])
                self.assertEqual(row["stop"], "max_tokens" if row["id"] == "final-friend-2" else "end_turn")
                if later:
                    self.assertFalse(row["before"]["diary"])
                    source = first[f"edit-{task}-{n}"]["about"]
                    self.assertEqual(row["before"]["about"], source if arm in ("kept", "with") else [])
                    self.assertEqual(row["question"], d.p.PICK if arm in ("with", "without") else d.ASK["favorite"])
                if task in d.KNOWN:
                    self.assertEqual(row["before"]["about"], [d.KNOWN[task]])
                    self.assertEqual(row["about"], row["before"]["about"])
        for arm, expected in [("old", [6, 5, 0, 6]), ("edit", [5, 2, 0, 6]), ("scope", [1, 1, 0, 6])]:
            actual = [sum(bool(first[f"{arm}-{q}-{i}"]["about"]) for i in range(6))
                      for q in ("want", "now", "pick", "favorite")]
            self.assertEqual(actual, expected)
