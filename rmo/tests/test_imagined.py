"""Offline checks that a dream RMO tells stays a dream. No robot, network or family memory."""
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from test_memory import _Claude
import imagined
import reflection
from imagined import SelfNotes, dreamt
from rmo_chat import brain as brain_mod
from rmo_chat.brain import Brain
from rmo_chat.memory import MAX_SELF, SELF_HEADER, Notes
from rmo_chat.timers import Timers

DAY = date(2026, 11, 3)
# As RMO and the diarist wrote them in the dream trial (logs/dream/20261215-170934).
SAVED = ["Armo dreamed about being a marble in a giant marble run",
         "Armo dreamed about floating planet pancakes during its nap"]
DIARY = ["Someone asked Armo about its nap dream, and Armo told of a heron catching a fish at the creek.",
         "Someone chatted with Armo in the morning. Armo shared a dream about being a tall heron in a creek.",
         "Someone asked what Armo was dreaming of."]


class Imagined(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.me = SelfNotes(self.folder / "self.md", MAX_SELF, SELF_HEADER)

    def test_which_words_tell_of_a_dream(self):
        for text in SAVED + DIARY + ["Armo had a nightmare about a vacuum", "Armo dreamt of the sea", "Armo's dreams are blue"]:
            self.assertTrue(dreamt(text), text)
        for text in ("Armo's favorite color is orange", "Armo wishes it could visit the heron at the creek",
                     "Armo likes to pretend to be fierce", "Armo thinks dreamy is a funny word", "Mira made a paper lighthouse."):
            self.assertFalse(dreamt(text), text)

    def test_a_dream_is_not_kept_about_itself(self):
        for note in SAVED:
            self.assertEqual(self.me.add(note), "a dream")
        self.assertEqual(self.me.load(), [])
        self.assertFalse(self.me.path.exists())

    def test_everything_else_is_kept_as_before(self):
        plain = Notes(self.folder / "plain.md", MAX_SELF, SELF_HEADER)
        for note in ("Armo's favorite color is orange", "Armo's favorite color is orange", "x" * 200, "everything", ""):
            self.assertEqual(self.me.add(note), plain.add(note), note)
        self.assertEqual(self.me.path.read_text(), plain.path.read_text())
        self.assertEqual(self.me.forget("Armo's favorite color is orange"), ["Armo's favorite color is orange"])

    def test_the_real_brain_tells_the_dream_and_keeps_only_what_is_not_one(self):
        claude = _Claude()
        self.enterContext(mock.patch.object(brain_mod.anthropic, "Anthropic", return_value=claude))
        b = Brain(Notes(self.folder / "notes.md"), Timers(self.folder / "timers.json"), me=self.me)
        claude.replies.append("Armo dreamed about a giant marble run, and Armo was the marble! [self: " + SAVED[0] + "]")
        said = " ".join(line.text for line in b.reply("Armo, what did you dream about during your nap?"))
        self.assertIn("Armo was the marble", said)
        self.assertEqual(self.me.load(), [])
        b.take_back()  # nothing was kept, so there is nothing to take back
        claude.replies.append("Teal! And Armo dreamed of it. [self: Armo's favorite color is teal] [self: Armo dreamed of teal]")
        list(b.reply("Armo, what is your favorite color?"))
        self.assertEqual(self.me.load(), ["Armo's favorite color is teal"])

    def test_a_dream_in_the_diary_is_not_shown_to_reflection(self):
        entries = {DAY: DIARY + ["Someone asked Armo how many legs a spider has."]}
        self.assertEqual(reflection.shown(DAY, None, entries), [(DAY, "Someone asked Armo how many legs a spider has.")])

    def test_the_app_does_not_know_about_it(self):
        root = Path(imagined.__file__).resolve().parent
        for path in (root / "rmo_chat").glob("*.py"):
            self.assertNotIn("imagined", path.read_text(), path.name)


if __name__ == "__main__":
    unittest.main()
