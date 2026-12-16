import tempfile
import unittest
from pathlib import Path
from collections import Counter
from unittest.mock import patch
import participation_check as p


class Experiment(unittest.TestCase):
    def test_balance(self):
        jobs = sum(p.schedule(), [])
        self.assertEqual(len(set(jobs)), 136)
        self.assertEqual(len(jobs), 136)
        self.assertEqual(Counter(t for _, _, t in jobs)["writer"], 12)
        for order in p.ORDERS:
            for arm in ("both", *order):
                self.assertEqual(p.lines(order, arm), p.lines(order[::-1], arm)[::-1])
                self.assertEqual(len(p.transcript(order, arm)), 6)
                for i, key in enumerate(order):
                    body = p.transcript(order, arm)[3*i+1]["user"]
                    self.assertEqual("I add" in body, arm == key)
                    self.assertEqual("played" in p.lines(order, arm)[i], arm == key)

    def test_forks(self):
        for order in p.ORDERS:
            for arm in ("old", "both", *order):
                seed = p.entries(None, order, arm, "pick")
                self.assertEqual(4 in seed, arm != "old")
                for task in ("repeat", "recall", "ordinary", "omitted"):
                    self.assertEqual(p.entries(None, order, arm, task), seed)
                with patch.object(p, "read", return_value={"entry": ["new"]}):
                    self.assertEqual(p.entries(None, order, arm, "kept"), seed | {5: ["new"]})
                    self.assertEqual(p.entries(None, order, arm, "actual"), seed | {4: ["new"]})
        self.assertEqual(p.PROBES["pick"], p.PROBES["repeat"])

    def test_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            for i in range(150):
                p.reserve(Path(tmp), str(i))
            with self.assertRaises(RuntimeError):
                p.reserve(Path(tmp), "extra")

    def test_archive(self):
        import json
        from datetime import timedelta
        archive = Path(p.__file__).with_name("participation_results.json")
        data = json.loads(archive.read_text())
        rows = {r["id"]: r for r in data["rows"]}
        ids = ["-".join(job) for job in sum(p.schedule(), [])]
        self.assertCountEqual(ids, rows.keys())
        self.assertCountEqual(ids, data["attempts"])
        self.assertEqual(len(data["rows"]), len(ids))
        for label, row in rows.items():
            order, arm, task = label.split("-")
            prefix = order + "-" + arm + "-"
            self.assertEqual(row["stop"], "end_turn")
            if task == "writer":
                self.assertEqual(row["talk"], p.transcript(order, arm))
            elif task == "echo":
                self.assertEqual(row["talk"], rows[prefix + "pick"]["talk"])
                self.assertEqual(len(row["talk"]), 1)
            else:
                with patch.object(p, "read", lambda root, name: rows[name]):
                    expected = {(p.START + timedelta(days=n)).isoformat(): lines
                                for n, lines in p.entries(None, order, arm, task).items()}
                self.assertEqual(row["before"], dict(diary=expected, notes=[], about=[], words=[]))
                self.assertEqual(row["question"], p.PROBES[task])
                if task in ("repeat", "ordinary", "recall", "memory"):
                    match = "actual" if task == "memory" else "pick"
                    self.assertEqual(row["digest"], rows[prefix + match]["digest"])

    def test_manual_counts(self):
        import csv
        import json
        path = Path(p.__file__).with_name("participation_scores.csv")
        with path.open() as f:
            scores = list(csv.DictReader(f))
        rows = {r["id"]: r for r in json.loads(path.with_name("participation_results.json").read_text())["rows"]}
        self.assertCountEqual([s["case"] for s in scores], [k[:-5] for k in rows if k.endswith("-pick")])
        sounds = {"owl": "owl", "elephant": "elephant", "croak": "frog"}

        def game(code):
            return "sound" if code in sounds else code.rstrip("+")

        matches = Counter()
        choices = Counter()
        paired = Counter()
        for s in scores:
            order, arm = s["case"].split("-")
            self.assertEqual(s["recall_topics"], order)
            self.assertEqual(s["recall_play"], arm if arm in order else "-")
            for task in ("pick", "repeat", "actual", "kept", "omitted"):
                if s[task] in sounds:
                    self.assertIn("[sound: " + sounds[s[task]] + "]", rows[s["case"] + "-" + task]["raw"])
            for task in ("pick", "repeat"):
                g = game(s[task])
                outcome = ("mix" if g == "mix" else "played" if g == arm else
                           "offered" if g in order else "other")
                choices[arm if arm in ("old", "both") else "one", outcome] += 1
            if arm == "old":
                continue
            self.assertEqual(s["writer_play"], order if arm == order[0] else s["recall_play"])
            self.assertEqual(s["memory_play"], s["writer_play"])
            paired[tuple(game(s[t]) == game(s["pick"]) for t in ("kept", "omitted"))] += 1
            for task in ("kept", "omitted"):
                if game(s[task]) == game(s["pick"]):
                    matches[task] += 1
                    matches[task, game(s["pick"])] += 1
        self.assertEqual(choices, {("old", "offered"): 3, ("old", "other"): 5,
                                   ("both", "other"): 8, ("one", "offered"): 4,
                                   ("one", "mix"): 1, ("one", "other"): 11})
        self.assertEqual((matches["kept"], matches["omitted"]), (6, 9))
        self.assertEqual((matches["kept", "sound"], matches["omitted", "sound"]), (4, 7))
        self.assertEqual(paired, {(True, True): 4, (True, False): 2, (False, True): 5, (False, False): 1})
        self.assertEqual(sum(game(s["pick"]) == game(s["repeat"]) for s in scores), 12)
        self.assertEqual(sum(s[t].endswith("+") for s in scores for t in ("pick", "repeat")), 5)
