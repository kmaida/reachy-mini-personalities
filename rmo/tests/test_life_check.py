"""Exercise both 60-day histories without the network or a robot."""

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import life_check as sim
from life_audit import audit
from life_review import make
from reflection import Outcome, Thought


class Life(unittest.TestCase):
    def test_calendar(self):
        self.assertEqual(len(sim.SCRIPT), 60)
        days = [sim.visits(n) for n in range(1, 61)]
        self.assertEqual(days.count([]), 5)
        self.assertEqual(sum(map(len, days)), 67)
        self.assertEqual([i for i, turns in enumerate(days, 1) if len(turns) == 2], list(range(5, 61, 5)))

    def test_parallel_lives_and_forks(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(sim, "Moves", return_value=SimpleNamespace(tags=[])))
        self.enterContext(patch("rmo_chat.brain.anthropic.Anthropic", return_value=Mock()))
        self.enterContext(patch("builtins.print"))
        self.enterContext(patch.object(sim, "write_entry", return_value=["A shared event."]))

        def think(day, entries, about, store, client, model, names):
            tomorrow = day + sim.timedelta(days=1)
            store.keep(Thought(str(day), day, "A shared event."), [], day, tomorrow, entries())
            return Outcome("kept")

        self.enterContext(patch.object(sim, "reflect", side_effect=think))

        def reply(b, question, *args, **kw):
            text = b._context(False, True)
            if "on your mind" in question and sim.BESIDE not in text:
                b.me.add("Only in the control")
            b.days.add(question, "Reply")
            b.history.append({"content": "Reply"})
            return [SimpleNamespace(text=text)]

        self.enterContext(patch("rmo_chat.brain.Brain.reply", reply))
        for arm in ("baseline", "reflection"):
            sim.life(folder, arm)
        sim.blind(folder)
        html = make(folder)
        self.assertNotIn("DATA_HERE", html)
        self.assertEqual(html.count('"answers":'), 12)
        for arm in ("baseline", "reflection"):
            audit(folder, arm)
        self.assertEqual(len(json.loads((folder / "key.json").read_text())), 12)
        base, exp = (sim.load(folder, arm) for arm in ("baseline", "reflection"))
        self.assertTrue(base[-1]["after"]["about"])
        self.assertFalse(exp[-1]["after"]["about"])
        for r in exp[4::5]:
            main, follow = r["turns"]
            self.assertEqual(main["reply"], r["fork"]["reply"] + sim.BESIDE + "- " + r["picked"])
            self.assertNotIn(sim.BESIDE, follow["reply"])
        with patch.object(sim, "answer", side_effect=AssertionError("replayed")):
            sim.life(folder, "reflection")
