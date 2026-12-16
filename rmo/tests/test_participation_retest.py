"""Offline checks on the paired run and its hand labels."""
import csv
import json
import unittest
from collections import Counter
from datetime import timedelta
from unittest.mock import patch

import participation_retest as r
from participation_retest import p


class Retest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((r.HERE / "participation_retest_results.json").read_text())
        cls.rows = {(row["version"], row["id"]): row for row in cls.data["rows"]}

    def test_archive(self):
        jobs = sum(r.schedule(), [])
        labels = [(v, "-".join(j)) for v, *j in jobs]
        self.assertEqual(len(self.data["rows"]), 140)
        self.assertCountEqual(labels, self.rows.keys())
        self.assertCountEqual(self.data["attempts"], [v + "/" + k for v, k in labels])
        self.assertEqual(self.data["errors"], [])
        self.assertEqual(self.data["source_sha256"], r.SHA)
        self.assertEqual(self.data["prompts"], r.PROMPTS)
        self.assertNotEqual(r.CACHE, p.ROOT)

    def test_inputs(self):
        original = {row["id"]: row for row in json.loads(r.SOURCE)["rows"]}
        for (v, label), row in self.rows.items():
            order, arm, task = label.split("-")
            self.assertEqual(row["stop"], "end_turn")
            if task in ("writer", "echo"):
                self.assertEqual(row["entry"], r.diary.read_entry(row["raw"]))
                self.assertTrue(row["entry"])
                expected = (r.transcript(order, arm) if task == "writer"
                            else r.SEEDS[f"{order}-{arm}-pick"])
                self.assertEqual(row["talk"], expected)
                if order != "extra":
                    self.assertEqual(row["talk"], original[label]["talk"])
                continue
            with patch.object(p, "read", lambda root, key: self.rows[v, key]):
                expected = {(p.START + timedelta(days=n)).isoformat(): lines
                            for n, lines in p.entries(None, order, arm, task).items()}
            self.assertEqual(row["before"], dict(diary=expected, notes=[], about=[], words=[]))
            self.assertEqual(row["question"], p.PROBES[task])
            self.assertEqual(row["notes"], [])
            self.assertEqual(row["about"], [])
            if task == "memory":
                self.assertEqual(row["digest"], self.rows[v, f"{order}-{arm}-actual"]["digest"])
            if task == "omitted":
                self.assertEqual(row["digest"], original[label]["digest"])

    def test_scores(self):
        def scores(name):
            with (r.HERE / name).open() as f:
                return list(csv.DictReader(f))

        seeds = {s["case"]: s["pick"] for s in scores("participation_scores.csv")}
        labels = scores("participation_retest_scores.csv")
        self.assertCountEqual([(s["version"], s["case"]) for s in labels],
                              [(v, k[:-7]) for v, k in self.rows
                               if k.endswith("-writer") and not k.startswith("extra")])
        sounds = dict(owl="owl", elephant="elephant", croak="frog", train="train")

        def primary(code):
            return "sound" if code in sounds else code.rstrip("+")

        omitted = {}
        for version in ("old", "new"):
            counts = Counter()
            for s in labels:
                if s["version"] != version:
                    continue
                case = s["case"]
                order, arm = case.split("-")
                self.assertEqual(s["omitted"], omitted.setdefault(case, s["omitted"]))
                self.assertEqual(s["writer_play"], s["memory_play"])
                self.assertEqual(s["writer_prop"], s["memory_prop"])
                if arm != "both":
                    self.assertIn(arm, s["writer_play"])
                    counts["prop"] += int(s["writer_prop"])
                    counts["played_pick"] += primary(s["actual"]) == arm
                if set(s["writer_play"]) - {arm, "-"}:
                    counts["first" if arm == order[0] else "other"] += 1
                for task in ("actual", "kept", "omitted"):
                    code = s[task]
                    v = "shared" if task == "omitted" else version
                    if code in sounds:
                        self.assertIn("[sound: " + sounds[code] + "]", self.rows[v, case + "-" + task]["raw"])
                    if task != "actual" and primary(code) == primary(seeds[case]):
                        counts[task] += 1
                        if code in sounds:
                            counts[task + "_sound"] += 1
                            counts[task + "_exact"] += code == seeds[case]
            self.assertEqual((counts["first"], counts["other"], counts["prop"], counts["played_pick"]),
                             (4, 1, 4, 2) if version == "old" else (0, 0, 8, 7))
            self.assertEqual((counts["kept"], counts["kept_sound"], counts["kept_exact"]),
                             (5, 4, 0) if version == "old" else (10, 8, 3))
            self.assertEqual((counts["omitted"], counts["omitted_sound"], counts["omitted_exact"]), (7, 5, 3))
