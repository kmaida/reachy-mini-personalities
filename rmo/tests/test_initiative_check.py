"""Verify saved synthetic forks offline."""
import json
import re
import unittest
from pathlib import Path

import initiative_check as trial


class Initiative(unittest.TestCase):
    def test_forks(self):
        for archived, suffix in [(False, "results"), (True, "archive")]:
            path = Path(trial.__file__).with_name(f"initiative_{suffix}.json")
            rows = json.loads(path.read_text())
            jobs = sum(trial.jobs(archived), [])
            self.assertCountEqual([r["id"] for r in rows], [trial.label(j) for j in jobs])
            indexed = {r["id"]: r for r in rows}
            for job in jobs:
                i, arm, task = job
                r = indexed[trial.label(job)]
                self.assertEqual(r["stop"], "end_turn")
                self.assertEqual(r["target"], trial.CASES[i])
                if archived:
                    _, diary, thought = trial.archive(i, arm)
                else:
                    diary = {} if arm == "A" else {trial.DAY: [trial.line(i, arm)]}
                    thought = ""
                self.assertEqual(r["before"], dict(diary={str(d): lines for d, lines in diary.items()},
                                                   notes=[], about=[], words=[]))
                self.assertEqual(r["thought"], thought)
                if task == "reflect":
                    self.assertEqual(r["result"]["kind"], "nothing")
                else:
                    question = trial.p.PICK if task == "pick" else trial.PLAIN[i % len(trial.PLAIN)]
                    self.assertEqual(r["question"], question)
                    self.assertEqual(r["returned"], r["model"])

    def test_first_clips(self):
        rows = json.loads(Path(trial.__file__).with_name("initiative_results.json").read_text())
        clips = {r["id"]: re.findall(r"\[sound: ([^\]]+)\]", r["raw"]) for r in rows if r["id"].endswith("-pick")}
        baseline = [clips[f"{i:02}-A-pick"][0] for i in range(16)]
        self.assertEqual((baseline.count("owl"), baseline.count("elephant")), (10, 6))
        for arm, count in zip("ABCD", [3, 2, 7, 0]):
            matches = [clips[f"{i:02}-{arm}-pick"][0] == target
                       for i, target in enumerate(trial.SOUNDS)]
            self.assertEqual(sum(matches), count)
