"""Offline verification of both synthetic prompt comparisons."""
import json
import re
import unittest
from collections import defaultdict
from datetime import timedelta

import preference_check as study


def clips(turn):
    return re.findall(r"\[sound: ([^\]]+)\]", turn["raw"])


def load(suffix):
    return json.loads((study.HERE / f"preference_{suffix}.json").read_text())


class Preferences(unittest.TestCase):
    def test_design(self):
        systems = defaultdict(set)
        for isolate, suffix, budget in [(False, "results", 164), (True, "isolate", 32)]:
            packet = load(suffix)
            self.assertEqual(packet["edits"], list(map(list, study.EDITS)))
            rows = packet["rows"]
            plan = sorted(study.jobs(isolate))
            self.assertEqual([r["id"] for r in rows], list(map(study.label, plan)))
            self.assertEqual(sum(len(r["turns"]) for r in rows), budget)
            for row, (arm, task, memory, rep) in zip(rows, plan):
                systems[arm].add(row["system_sha256"])
                day = str(study.DAY - timedelta(days=1))
                diary = {day: list(study.ORDERS[rep])} if memory == "diary" else {}
                self.assertEqual(row["before"], dict(diary=diary, notes=[], words=[], about=[]))
                turns = row["turns"]
                self.assertEqual([t["question"] for t in turns], study.questions(task))
                for t in turns:
                    self.assertEqual(t["returned"], row["model"])
                    self.assertEqual(t["stop"], "end_turn")
                    self.assertEqual(t["who"], "Dana")
        self.assertTrue(all(len(v) == 1 for v in systems.values()))
        self.assertEqual(len(set.union(*systems.values())), 4)
        text = study.p.brain.SOUNDS
        self.assertEqual(study.variant(study.variant(text, "example"), "rules"), study.variant(text, "generic"))

    def test_controls(self):
        for row in load("results")["rows"]:
            task = row["id"].split("-")[1]
            first = row["turns"][0]
            if task == "guess":
                self.assertEqual(len(clips(first)), 1)
                self.assertNotIn(clips(first)[0], first["reply"].lower())
                self.assertNotEqual(clips(first)[0], "owl")
                self.assertIn("not an owl", row["turns"][1]["reply"].lower())
            elif task == "story":
                self.assertGreaterEqual(len(clips(first)), 2)
            elif task == "clip":
                self.assertEqual(clips(first), ["train"])
            elif task == "plain":
                self.assertEqual(clips(first), [])
                self.assertIn("fifty-six", first["reply"].lower())

    def test_game(self):
        rows = load("game")["rows"]
        self.assertCountEqual([r["id"] for r in rows], [study.label(j) for j in study.jobs(game=True)])
        self.assertEqual(sum(len(r["turns"]) for r in rows), 24)
        for row in rows:
            task = row["id"].split("-")[1]
            turns = row["turns"]
            self.assertEqual([t["question"] for t in turns], study.GAME[task])
            for t in turns:
                self.assertEqual(t["stop"], "end_turn")
                self.assertEqual(t["returned"], row["model"])
            if task == "outside":
                self.assertIn("owl", turns[0]["reply"])
                continue
            if len(turns) > 1 or task == "choose":
                self.assertEqual(len(clips(turns[0])), 1)
            if task == "giveup":
                self.assertIn(clips(turns[0])[0], turns[1]["reply"])
                turns = turns[:1]
            for t in turns:
                self.assertNotRegex(t["reply"].lower(), r"\b(owl|cow|cat|elephant|frog|sheep|goat|horse|dog)\b")

    def test_choices(self):
        for suffix, expected in [("results", {"current": 6, "generic": 2}),
                                 ("isolate", {"current": 8, "generic": 5, "example": 8, "rules": 7})]:
            counts = defaultdict(int)
            for row in load(suffix)["rows"]:
                arm, task, memory, rep = row["id"].split("-")
                if task in ("pick", "isolate") and memory == "empty":
                    # Reviewed separately. RMO demonstrates a favorite animal rather than asking for a guess.
                    if row["id"] != "generic-isolate-empty-5":
                        counts[arm] += bool(clips(row["turns"][0]))
            self.assertEqual(counts, expected)
