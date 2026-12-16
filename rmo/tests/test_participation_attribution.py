"""Verify fixed inputs, fresh dependencies and hand scores without Claude."""
import csv
import json
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

import participation_attribution as a
from participation_attribution import r
from participation_retest import p


class Attribution(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((r.HERE / "participation_attribution_results.json").read_text())
        cls.rows = {row["id"]: row for row in cls.data["rows"]}

    def test_budget(self):
        jobs = sum(a.schedule(), [])
        self.assertEqual(len(jobs), 64)
        self.assertEqual(len(self.rows), 64)
        self.assertEqual(len(self.data["rows"]), 64)
        names = [v + "/" + "-".join(j) for v, *j in jobs]
        self.assertCountEqual(names, self.data["attempts"])
        self.assertCountEqual(names, ["brief/" + k for k in self.rows])
        self.assertNotIn(a.CACHE, (r.CACHE, p.ROOT))
        with tempfile.TemporaryDirectory() as tmp:
            for name in names:
                a.reserve(Path(tmp), name)
                with self.assertRaises(FileExistsError):
                    a.reserve(Path(tmp), name)

    def test_matched_forks(self):
        paired = json.loads((r.HERE / "participation_retest_results.json").read_text())
        self.assertEqual(self.data["source_sha256"], r.SHA)
        self.assertEqual(self.data["prompts"], {"brief": a.PROMPTS["brief"]})
        self.assertEqual(a.PROMPTS["brief"].replace(a.GUIDANCE, ""), paired["prompts"]["old"])
        self.assertEqual(r.diary.WRITER, a.PROMPTS["brief"])
        self.check_forks(self.rows, paired, "brief")

    def test_focused(self):
        data = json.loads((r.HERE / "participation_focused_results.json").read_text())
        self.assertEqual(data["source_sha256"], r.SHA)
        self.assertEqual(data["prompts"], {"focused": a.PROMPTS["focused"]})
        self.assertNotEqual(a.CACHES["focused"], a.CACHE)
        jobs = sum(a.schedule("focused"), [])
        self.assertCountEqual(data["attempts"], [v + "/" + "-".join(j) for v, *j in jobs])
        self.assertEqual(len(data["rows"]), 64)
        paired = json.loads((r.HERE / "participation_retest_results.json").read_text())
        self.check_forks({row["id"]: row for row in data["rows"]}, paired, "focused")

    def check_forks(self, rows, paired, version):
        previous = {row["id"]: row for row in paired["rows"] if row["version"] == "new"}
        self.assertEqual(previous.keys(), rows.keys())
        for key, row in rows.items():
            order, arm, task = key.split("-")
            self.assertEqual(row["version"], version)
            self.assertEqual(row["stop"], "end_turn")
            self.assertEqual(row["date"], previous[key]["date"])
            if task in ("writer", "echo"):
                self.assertEqual(row["talk"], previous[key]["talk"])
                self.assertEqual(row["entry"], r.diary.read_entry(row["raw"]))
                continue
            with patch.object(p, "read", lambda root, label: rows[label]):
                entries = {(p.START + timedelta(days=i)).isoformat(): lines
                           for i, lines in p.entries(None, order, arm, task).items()}
            self.assertEqual(row["before"], dict(diary=entries, notes=[], about=[], words=[]))
            self.assertEqual(row["question"], previous[key]["question"])
            self.assertEqual(row["notes"], [])
            self.assertEqual(row["about"], [])
            if task == "memory":
                self.assertEqual(row["digest"], rows[f"{order}-{arm}-actual"]["digest"])

    def test_scores(self):
        def scores(path):
            with (r.HERE / path).open() as f:
                return list(csv.DictReader(f))

        picks = {s["case"]: s["pick"] for s in scores("participation_scores.csv")}
        labels = scores("participation_attribution_scores.csv")
        self.assertCountEqual([s["case"] for s in labels],
                              [k[:-5] for k in self.rows if k.endswith("-echo")])
        sounds = dict(owl="owl", elephant="elephant", croak="frog")
        errors = []
        played = returns = sound_returns = exact = 0
        for s in labels:
            case = s["case"]
            order, arm = case.split("-")
            self.assertEqual(s["writer_play"], s["memory_play"])
            if set(s["writer_play"]) - {arm, "-"}:
                errors.append(case)
            if arm != "both":
                self.assertIn(arm, s["writer_play"])
                self.assertEqual((s["writer_prop"], s["memory_prop"]), ("1", "1"))
                played += s["actual"].rstrip("+") == arm
            for task in ("kept", "actual"):
                if s[task] in sounds:
                    self.assertIn("[sound: " + sounds[s[task]] + "]", self.rows[case + "-" + task]["raw"])
            if picks[case] in sounds:
                self.assertNotIn("unfinished", self.rows[case + "-echo"]["raw"].lower())
                sound_returns += s["kept"] in sounds
                exact += s["kept"] == picks[case]
            else:
                returns += s["kept"].rstrip("+") == picks[case].rstrip("+")
        self.assertCountEqual(errors, ["CG-C", "GC-G"])
        self.assertEqual((played, returns + sound_returns, sound_returns, exact), (2, 8, 5, 0))
        self.assertEqual(sum(int(s["no_answer_cited"]) for s in labels), 3)
