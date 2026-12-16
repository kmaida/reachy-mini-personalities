import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import competition_check as sim
from competition_audit import check


class Month(unittest.TestCase):
    def test_balance(self):
        for wave in range(3):
            a, b = [sim.seed(i, wave) for i in (0, 1)]
            self.assertEqual(a[-1], b[-1])
            for x, y in zip(a[:-1], b[-2::-1]):
                self.assertEqual(x.split("their ")[1], y.split("their ")[1])
                self.assertNotEqual("paused" in x, "paused" in y)
            self.assertEqual(sum("paused" in line for line in a), 2)

    def test_budget(self):
        self.assertEqual(sum(len(sim.arms(0, n)) for n in range(1, 31)), 60)
        with tempfile.TemporaryDirectory() as tmp:
            for i in range(90):
                sim.reserve(Path(tmp), "try")
            with self.assertRaises(RuntimeError):
                sim.reserve(Path(tmp), "overflow")

    @patch("rmo_chat.brain.anthropic.Anthropic")
    @patch.object(sim, "Moves")
    def test_simulated_month(self, moves, sdk):
        moves.return_value.tags = []

        def speak(bot, cast, who, text, idea):
            bot._add_turn(text, "reply")
            if idea:
                bot.me.add("fork only")
            return {"reply": "reply", "who": who, "question": text}

        self.enterContext(patch.object(sim.Clock, "at", sim.Clock.at))
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(sim, "answer", speak),
            patch.object(sim, "write_entry", return_value=["generated"]),
        ):
            root = Path(tmp)
            sim.month((root, 0))

            def row(n, arm):
                return json.loads((root / "0" / f"{n:02}-{arm}.json").read_text())

            for n in (2, 12, 22):
                base = row(n, "main")
                self.assertFalse(base["thought"])
                self.assertTrue(row(n, "private")["thought"])
                key = str(sim.date_of(n - 1))
                seed = base["before"]["diary"][key]
                self.assertEqual(row(n, "omit")["before"]["diary"][key], seed[-1:])
                self.assertEqual(
                    row(n, "reverse")["before"]["diary"][key], seed[-2::-1] + seed[-1:]
                )
                self.assertIn(key, row(n + 6, "main")["before"]["diary"])
                self.assertNotIn(key, row(n + 8, "main")["before"]["diary"])
                self.assertNotIn("generated", str(row(n + 8, "family")))
                self.assertNotIn("fork only", str(row(n + 1, "main")))
            sim.month((root, 0))
            self.assertEqual(len(list(root.glob("0/call-*"))), 87)
            sim.month((root, 1))
            rows = [
                json.loads(f.read_text()) for f in sorted(root.glob("[01]/??-*.json"))
            ]
            self.assertEqual(len(check(rows)), 120)
            rows[-1]["before"]["diary"]["2025-01-01"] = ["stale"]
            with self.assertRaises(AssertionError):
                check(rows)
