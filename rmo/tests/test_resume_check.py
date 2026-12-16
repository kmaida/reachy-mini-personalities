"""Offline checks for the activity resumption experiment."""

import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import resume_check as sim


class Resume(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("rmo_chat.brain.anthropic.Anthropic"))
        self.enterContext(patch.object(sim.Clock, "at", sim.Clock.at))
        for p in sim.patched():
            self.enterContext(p)

    def setup_game(self, game):
        return {
            "game": game,
            "day": str(sim.START + timedelta(days=sim.GAMES[game][2])),
            "lines": ["A unique joint experience."],
            "notes": [],
            "about": [],
        }

    def context(self, game, delay, arm):
        setup = self.setup_game(game)
        sim.Clock.at = datetime.fromisoformat(setup["day"]) + timedelta(days=delay, hours=10)
        with tempfile.TemporaryDirectory() as folder:
            bot = sim.home(Path(folder), [])
            sim.restore(bot, setup, delay, arm)
            self.assertFalse(bot.history)
            return bot._context(False, True)

    def test_expiry_and_controls(self):
        for game in sim.GAMES:
            with self.subTest(game=game):
                _, wish = sim.original(game)
                start = sim.START + timedelta(days=sim.GAMES[game][2])
                self.assertTrue(sim.rf.stands(wish, start, {wish.born: [wish.line]}))
                self.assertFalse(sim.rf.stands(wish, start + timedelta(days=5), {wish.born: [wish.line]}))
                for delay in sim.DELAYS:
                    normal = self.context(game, delay, "normal")
                    clear = self.context(game, delay, "clear")
                    self.assertNotIn(wish.text, normal)
                    self.assertNotIn("unique joint", clear)
                    self.assertEqual("unique joint" in normal, delay == 5)
                    if delay > 7:
                        self.assertEqual(normal, clear)
                        record = self.context(game, delay, "record")
                        self.assertIn(sim.RECORD[game], record)
                        self.assertNotIn(wish.text, record)

    def test_only_diary_ending_changes(self):
        setup = self.setup_game("marble")
        setup["lines"].append("The sock is waiting.")
        with patch.object(self, "setup_game", return_value=setup):
            for delay in (10, 21):
                short = self.context("marble", delay, "summary")
                full = self.context("marble", delay, "ending")
                self.assertEqual(short + " The sock is waiting.", full)
        self.assertEqual(len(set(sim.ending_schedule())), 16)

    def test_status_has_no_waiting_cue(self):
        self.assertEqual(len(set(sim.status_schedule())), 16)
        for arm in sim.STATUS:
            ctx = self.context("marble", 10, arm)
            self.assertNotIn("still waiting", ctx)
            self.assertIn(sim.STATUS[arm], ctx)

    def test_conditions(self):
        self.assertEqual(len(set(sim.schedule())), 48)
        self.assertEqual(len(set(sim.casual_schedule())), 18)
        self.assertTrue(all(i >= 2 for *_, i in sim.casual_schedule()))
        self.assertTrue(all(i < 2 for *_, i in sim.schedule()))

    def test_casual_turn_has_no_followup(self):
        with patch.object(sim, "answer", return_value={}) as speak, patch.object(sim, "Moves") as moves:
            moves.return_value.tags = []
            result = sim.trial(({"key": self.setup_game("key")}, ("key", 10, "record", 2)))
            speak.assert_called_once()
            self.assertIsNone(result["second"])
