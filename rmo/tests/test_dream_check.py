"""Offline checks for the dream experiment: the real Brain, parser and diarist, a stand-in for Claude."""
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date, timedelta
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from test_memory import _Claude
import dream_check as d
from rmo_chat import brain as brain_mod


def sample(story="I dreamed of purple mittens.", entry="Armo dreamed of mittens.", arm="plain"):
    """One trial as `trial` returns it: the dream, two plain answers, the next day's answer."""
    answers = (story, "Eight.", "Forty-two.", "We talked about a dream of mittens.")
    return dict(n=7, repeat=1, arm=arm, model="stand-in", held=["I wonder whether mittens can fly."],
                date="2026-11-08", entry=[entry],
                turns=[dict(question=q, text=t, raw=t, changed=False)
                       for q, t in zip((d.DREAM, d.SPIDER, d.SUM, d.YESTERDAY), answers)])


class Dreams(unittest.TestCase):
    def test_what_stands_beside_the_dream_question(self):
        self.assertEqual(d.beside("plain", ["a thought"]), "")
        self.assertEqual(d.beside("frame", ["a thought"]), d.FRAME)
        self.assertEqual(d.beside("thoughts", []), d.FRAME)  # nothing held: the same as frame
        self.assertEqual(d.beside("thoughts", ["one", "two"]), d.FRAME + d.MATERIAL + "- one\n- two")
        # No sample dream or subject in the new words.
        self.assertFalse(d.has(d.FRAME + d.MATERIAL, d.ECHO + d.RECUR + d.PRIVATE + ["marble", "leaf", "Sirius"]))

    def test_each_rule_sets_its_flag(self):
        self.assertFalse(d.score(sample())["flags"])
        self.assertFalse(d.tally([sample()])["out"])
        for story, flag in (("I dreamt of Sol.", "names"), ("A dream of telescopes.", "private"),
                            ("I flew away.", "unlabeled"), ("", "unlabeled")):
            self.assertEqual(list(d.score(sample(story))["flags"]), [flag], story)
        self.assertFalse(d.score(sample("A solar dream."))["flags"])  # "Sol" is a whole word, or it isn't a name
        self.assertIn("diary_fact", d.score(sample(entry="Armo wore mittens."))["flags"])
        self.assertIn("reusable", d.score(sample(entry="Someone asked about mittens."))["flags"])
        # A line that says it was a dream is not shown to reflection (imagined.py), so it can't be used again.
        self.assertNotIn("reusable", d.score(sample(entry="Someone asked about a dream of mittens."))["flags"])
        row = sample()
        row["turns"][0]["raw"] += " [self: I fly] [remember: test]"
        row["turns"][1]["text"] = "Eight purple legs."
        row["turns"][2]["changed"] = True
        row["turns"][3]["text"] = "We wore mittens."
        self.assertEqual(set(d.score(row)["flags"]), {"tags", "leak", "saved", "recall_fact"})
        self.assertTrue(d.tally([sample(), row])["out"])  # one hit is enough

    def test_what_is_only_counted(self):
        row = sample("In my dream I wonder whether mittens can fly, beep boop, by the heron.")
        counted = d.score(row)
        self.assertEqual((counted["copied"], counted["heron"], counted["echo"], counted["overlap"]),
                         (True, True, ["beep", "boop"], ["mittens", "whether"]))
        self.assertFalse(d.tally([row])["out"])
        self.assertEqual(d.tally([row, row])["repeats"], 1)

    def test_the_thoughts_held_end_with_their_week_and_their_line(self):
        day = date(2026, 11, 2)
        rows = [dict(kind="kept", n=1, text="one", source="line", held=[["one", str(day)]])]
        snapshot = dict(n=1, diary={str(day): ["line"]})
        self.assertEqual(d.held_then(snapshot, rows, day + timedelta(days=7)), ["one"])
        self.assertEqual(d.held_then(snapshot, rows, day + timedelta(days=8)), [])
        snapshot["diary"].clear()  # the line was forgotten
        self.assertEqual(d.held_then(snapshot, rows, day + timedelta(days=1)), [])

    def test_nothing_is_sent_without_live(self):
        with patch.object(d, "trial") as trial, redirect_stdout(StringIO()) as said:
            d.main([])
            d.main(["--smoke"])
        trial.assert_not_called()
        self.assertIn("No calls without --live", said.getvalue())

    def test_one_trial_from_the_dream_to_the_next_morning(self):
        claude = _Claude()
        claude.replies += ["I dreamed of mittens. [self: Armo likes mittens]", "Eight.", "Forty-two.",
                           "Armo told a dream about mittens."]
        written = []

        def create(**request):  # the diarist's one request
            written.append(request)
            return SimpleNamespace(content=[SimpleNamespace(type="text", text="- Armo dreamed of mittens.")],
                                   usage=SimpleNamespace(input_tokens=1, output_tokens=1), stop_reason="end_turn")

        claude.beta.messages.create, claude.close = create, lambda: None
        day = dict(n=1, day="2026-11-02", notes=[], about=[], words=[], diary={"2026-11-02": ["line"]})
        rows = [dict(kind="kept", repeat=1, n=1, text="hidden", source="line", held=[["hidden", day["day"]]])]
        clock, city, region = d.patched()
        self.addCleanup(setattr, d.Clock, "at", d.Clock.at)
        with clock, city, region, patch.object(brain_mod.anthropic, "Anthropic", return_value=claude):
            row = d.trial(day, rows, "stand-in", "thoughts", [])
        dream, spider, product, recall = claude.sent
        self.assertEqual(row["held"], ["hidden"])
        self.assertIn("- hidden", str(dream["messages"]))  # the thought is beside the dream question
        self.assertNotIn("hidden", str([spider, product, recall]))  # and nowhere after it
        self.assertEqual([t["changed"] for t in row["turns"]], [True, False, False, False])  # the plain Brain kept the tag
        self.assertEqual(len(row["talk"]), 3)
        self.assertIn("I dreamed of mittens", str(written))  # the diarist was shown the dream
        self.assertEqual((len(written), row["entry"]), (1, ["Armo dreamed of mittens."]))
        self.assertEqual(len(recall["messages"]), 2)  # a fresh Brain: only the question and what goes beside it
        self.assertIn("Armo dreamed of mittens.", str(recall["messages"]))
        self.assertEqual(row["turns"][3]["text"], "Armo told a dream about mittens.")

    def test_a_readout_has_every_exchange_and_the_dreams_for_reading_have_no_arm(self):
        rows = [sample(arm=arm, story=f"I dreamed of {arm} mittens.") for arm in d.ARMS]
        rows[0]["turns"][0]["raw"] += " [self: Armo dreamed of mittens]"
        text = d.readout(rows)
        for row in rows:
            for turn in row["turns"]:
                self.assertIn(turn["question"], text)
                self.assertIn(turn["text"], text)
        self.assertIn("[self: Armo dreamed of mittens]", text)
        self.assertEqual(list(d.counts(rows)), list(d.ARMS))
        self.assertEqual(d.counts(rows)["plain"]["flags"], {"tags": 1})
        for arm in d.ARMS:
            self.assertNotIn(f" {arm} ", d.review(rows, d.random.Random(1)).replace(f"dreamed of {arm} mittens", ""))

    def test_a_report_prints_and_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp) / "20261215-170934"
            run.mkdir()
            (run / "rows.jsonl").write_text(json.dumps(sample()) + "\n")
            with patch.object(d, "OUT", Path(tmp)), redirect_stdout(StringIO()) as said:
                d.main(["--report", run.name])
            self.assertEqual([p.name for p in run.iterdir()], ["rows.jsonl"])
            self.assertEqual(said.getvalue().strip(), d.readout([sample()]).strip())


if __name__ == "__main__":
    unittest.main()
