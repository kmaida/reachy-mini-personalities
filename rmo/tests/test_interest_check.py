"""Offline tests for the private interest experiment."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import interest_check as sim


class Interest(unittest.TestCase):
    def test_only_new_family_input(self):
        for name, calendar in sim.CALENDARS.items():
            with self.subTest(name=name):
                for n in range(3, 61, 3):
                    d = sim.START + sim.timedelta(days=n - 1)
                    prior = d - sim.timedelta(days=3) if n > 3 else None
                    normal = sim.rf.shown(d, prior, sim.diary(calendar, n, 7))
                    extended = sim.rf.shown(d, prior, sim.diary(calendar, n, 21))
                    self.assertEqual(normal, extended)
                    self.assertTrue(all(d - sim.timedelta(days=3) < day <= d for day, _ in normal))
        source = str(sim.HOUSEHOLD).lower()
        for marker in ("telescope", "dentist", "car payment", "what's on your mind", "have you been"):
            self.assertNotIn(marker, source)

    def test_old_source_must_still_exist(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.json"
            archive = sim.Archive(path)
            t = sim.rf.Thought("An old thought", sim.START, "source")
            archive._write(sim.START, [t])
            entries = {sim.START: ["source"]}
            later = sim.START + sim.timedelta(days=21)
            self.assertEqual(archive.live(later, entries), [t])
            self.assertEqual(archive.live(later, {}), [])
            self.assertEqual(archive.live(later + sim.timedelta(days=1), entries), [])
            self.assertEqual(sim.rf.Thoughts(path).live(later, entries), [])

    def test_choice_ignores_content(self):
        rows = [
            {"n": n, "calendar": name, "arm": arm, "held": [{"text": "First"}, {"text": "Second"}]}
            for n in sim.POINTS
            for name in sim.CALENDARS
            for arm in sim.ARMS
        ]
        jobs = list(sim.choose(rows))
        self.assertEqual(len(jobs), 24)
        for _, _, arm, text in jobs:
            self.assertEqual(text, "" if arm == "control" else "First")

    def test_only_first_turn_sees_private_note(self):
        calls = []

        def answer(b, cast, who, prompt, thought=None):
            calls.append((prompt, thought, b.tools, b.diary.load()))
            return {}

        with patch.object(sim, "answer", answer), patch("rmo_chat.brain.anthropic.Anthropic"):
            sim.probe(("home", 30, "extended", "private"), [])
        self.assertEqual([x[1] for x in calls], ["private", None])
        self.assertEqual(calls[0][2], [])
        self.assertEqual(calls[0][3], sim.diary(sim.HOUSEHOLD, 30, 7))
