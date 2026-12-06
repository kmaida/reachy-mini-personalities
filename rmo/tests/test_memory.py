"""Checks for RMO's memory that need no robot and no Claude: `.venv/bin/python -m unittest discover tests`.

  - [remember: ...] and [forget: ...] in a reply are found, and never spoken
  - notes are saved, read back after a restart, and forgotten
  - no duplicates, a cap on how many and how long, and nothing dropped to make room
  - a note is removed only by its exact words, or by "everything"
  - nothing is stored from a turn where RMO stayed quiet or said nothing, or
    from a reply that was cut off
  - the system prompt never changes; the notes go with each message, as the
    file has them at that moment

Claude is replaced here by a stand-in that streams a reply written in the test.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rmo_chat import brain as brain_mod  # noqa: E402
from rmo_chat.brain import Brain, Line, _Lines, system_prompt  # noqa: E402
from rmo_chat.memory import DUPLICATE, EMPTY, FULL, SAVED, TOO_LONG, Notes  # noqa: E402


def parse(reply: str, chunk: int = 3) -> tuple[list[Line], list[tuple[str, str]]]:
    """Feed a reply the way it streams in; the lines to say and the memory tags."""
    lines, out = _Lines(), []
    for i in range(0, len(reply), chunk):
        out += lines.feed(reply[i:i + chunk])
    return out + lines.flush(), lines.memos


class Tags(unittest.TestCase):
    def test_remember_at_the_end(self):
        self.assertEqual(parse("Okay, Armo will keep that safe! [remember: Sam's birthday is May the third]"),
                         ([Line("Okay, Armo will keep that safe!")], [("remember", "Sam's birthday is May the third")]))

    def test_forget(self):
        self.assertEqual(parse("Poof, it is gone from my head. [forget: Sam's favorite color is green]"),
                         ([Line("Poof, it is gone from my head.")], [("forget", "Sam's favorite color is green")]))

    def test_several_tags_and_a_move(self):
        said, memos = parse("[happy] Blue is a very good color, Sam! [forget: Sam's favorite color is green]"
                            " [remember: Sam's favorite color is blue]")
        self.assertEqual(said, [Line("Blue is a very good color, Sam!", "happy")])
        self.assertEqual(memos, [("forget", "Sam's favorite color is green"), ("remember", "Sam's favorite color is blue")])

    def test_tag_in_the_middle(self):
        said, memos = parse("Armo will remember that. [remember: Kim plays the cello] What do you like to play, Kim?")
        self.assertEqual(said, [Line("Armo will remember that."), Line("What do you like to play, Kim?")])
        self.assertEqual(memos, [("remember", "Kim plays the cello")])

    def test_never_spoken_however_it_streams_in(self):
        # Full stops, a question mark and a line break inside the tag: without
        # care, the sentence splitter would cut the tag in two and read it out.
        replies = [
            "Okay, Armo has it! [remember: Sam's birthday is May 3. Sam wants a chocolate cake!]",
            "[remember: Dr. Lee is Kim's cello teacher] Armo has that one now, Kim.",
            "That is a good one to know. [remember: Sam asked: can we get a dog?\nMaybe in spring] Ooh, a dog!",
            "[laugh] Ha ha, yes! [forget: everything] All gone, like magic.",
            "Armo knows it now! [ remember : The cat is called Miso ]",
        ]
        for reply in replies:
            for chunk in range(1, 12):
                said, memos = parse(reply, chunk)
                spoken = " ".join(line.text for line in said)
                self.assertEqual(len(memos), 1, (reply, chunk))
                for word in ("remember", "forget", "[", "]", "Miso", "chocolate", "Lee", "spring", "everything"):
                    self.assertNotIn(word, spoken, (reply, chunk))

    def test_tag_cut_off_is_not_spoken_and_not_kept(self):
        said, memos = parse("Armo will remember that one. [remember: Sam's birthd")
        self.assertEqual((said, memos), ([Line("Armo will remember that one.")], []))

    def test_empty_tag_is_nothing(self):
        self.assertEqual(parse("Armo is listening to you. [remember: ]"), ([Line("Armo is listening to you.")], []))

    def test_quiet_reply_has_no_tags(self):
        said, memos = parse("[quiet] [remember: Sam's birthday is in May]")
        self.assertEqual((said, memos), ([], []))

    def test_a_reply_without_tags_is_unchanged(self):
        self.assertEqual(parse("[laugh] Ha ha, that is a good one! Armo likes jokes."),
                         ([Line("Ha ha, that is a good one!", "laugh"), Line("Armo likes jokes.")], []))


class Store(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = Path(self.dir.name) / "memory" / "notes.md"
        self.notes = Notes(self.path, max_notes=4, max_chars=60)

    def test_no_file_yet(self):
        self.assertEqual(self.notes.load(), [])
        self.assertEqual(self.notes.forget("everything"), [])
        self.assertFalse(self.path.exists())

    def test_saved_and_read_back_by_a_new_reader(self):
        self.assertEqual(self.notes.add("Sam's birthday is in May"), SAVED)
        self.assertEqual(self.notes.add("  Kim plays\n the cello "), SAVED)
        self.assertEqual(Notes(self.path).load(), ["Sam's birthday is in May", "Kim plays the cello"])

    def test_the_file_is_plain_lines_a_person_can_edit(self):
        self.notes.add("Sam's birthday is in May")
        self.assertIn("\n- Sam's birthday is in May\n", self.path.read_text())
        self.path.write_text("# my own heading\n\n- The cat is called Miso\nnot a note\n  -   Kim is twelve  \n-\n")
        self.assertEqual(self.notes.load(), ["The cat is called Miso", "Kim is twelve"])
        self.notes.add("Sam's birthday is in May")
        self.assertEqual(self.notes.load(), ["The cat is called Miso", "Kim is twelve", "Sam's birthday is in May"])

    def test_no_duplicates(self):
        self.notes.add("Sam's favorite color is green.")
        for again in ("Sam's favorite color is green.", "sams favorite color is GREEN", " Sam’s favorite  color is green!"):
            self.assertEqual(self.notes.add(again), DUPLICATE)
        self.assertEqual(len(self.notes.load()), 1)

    def test_other_alphabets(self):
        self.assertEqual(self.notes.add("할머니 생신은 오월이에요"), SAVED)
        self.assertEqual(self.notes.add("Zoë's favorite food is 김치"), SAVED)
        self.assertEqual(self.notes.add("할머니 생신은 오월이에요!"), DUPLICATE)
        self.assertEqual(self.notes.forget("zoës favorite food is 김치"), ["Zoë's favorite food is 김치"])

    def test_empty_and_too_long_are_not_kept(self):
        self.assertEqual(self.notes.add("  "), EMPTY)
        self.assertEqual(self.notes.add("?!"), EMPTY)
        self.assertEqual(self.notes.add("Everything."), EMPTY)  # it would be forgotten only with all the rest
        self.assertEqual(self.notes.add("Sam " + "really " * 12 + "likes green"), TOO_LONG)
        self.assertEqual(self.notes.load(), [])

    def test_full_keeps_what_it_has(self):
        first = ["Kim is the mom", "Sam is twelve", "The cat is called Miso", "Sam's birthday is in May"]
        for note in first:
            self.assertEqual(self.notes.add(note), SAVED)
        self.assertEqual(self.notes.add("Kim plays the cello"), FULL)
        self.assertEqual(self.notes.load(), first)
        self.notes.forget("The cat is called Miso")
        self.assertEqual(self.notes.add("Kim plays the cello"), SAVED)
        self.assertEqual(len(self.notes.load()), 4)

    def test_forget_needs_the_same_words(self):
        self.notes.add("Sam's favorite color is green")
        self.notes.add("Kim plays the cello")
        for near in ("Sam", "Sam's favorite color", "Sam's favorite color is green and blue", "the cello", ""):
            self.assertEqual(self.notes.forget(near), [], near)
        self.assertEqual(len(self.notes.load()), 2)
        self.assertEqual(self.notes.forget("sams favorite color is green."), ["Sam's favorite color is green"])
        self.assertEqual(self.notes.load(), ["Kim plays the cello"])

    def test_forget_everything(self):
        self.notes.add("Sam's birthday is in May")
        self.notes.add("Kim plays the cello")
        self.assertEqual(len(self.notes.forget("Everything.")), 2)
        self.assertEqual(self.notes.load(), [])
        self.assertNotIn("cello", self.path.read_text())


class _Stream:
    """One streamed reply, as the Anthropic client would give it."""

    def __init__(self, text: str):
        self.text = text

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def __iter__(self):
        for i in range(0, len(self.text), 5):
            yield SimpleNamespace(type="text", text=self.text[i:i + 5])

    def get_final_message(self):
        usage = SimpleNamespace(input_tokens=0, cache_read_input_tokens=0, output_tokens=0)
        return SimpleNamespace(usage=usage, content=[], stop_reason="end_turn", model="stand-in")


class _Claude:
    """Stands in for anthropic.Anthropic(): streams the replies it was given,
    in order, and keeps what it was sent."""

    def __init__(self):
        self.replies: list[str] = []
        self.sent: list[dict] = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(stream=self._stream))

    def _stream(self, **request):
        self.sent.append(request)
        return _Stream(self.replies.pop(0))


class Remembering(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = Path(self.dir.name) / "notes.md"
        self.claude = _Claude()
        patch = mock.patch.object(brain_mod.anthropic, "Anthropic", return_value=self.claude)
        patch.start()
        self.addCleanup(patch.stop)
        self.brain = self.start()

    def start(self, max_notes: int = 40) -> Brain:
        """RMO starting up: a new Brain reading the same notes file."""
        return Brain(notes=Notes(self.path, max_notes=max_notes))

    def turn(self, heard: str, reply: str, brain: Brain | None = None) -> str:
        """One turn; what RMO said out loud."""
        self.claude.replies.append(reply)
        return " ".join(line.text for line in (brain or self.brain).reply(heard))

    def saved(self) -> list[str]:
        return Notes(self.path).load()

    def sent(self) -> str:
        """What went with the last message beside the person's words: the time and the notes."""
        return self.claude.sent[-1]["messages"][-1]["content"]

    def test_a_note_is_saved_and_its_tag_not_spoken(self):
        said = self.turn("Armo, remember that Sam's birthday is in May.",
                         "Okay, Armo will keep that safe! [remember: Sam's birthday is in May]")
        self.assertEqual(said, "Okay, Armo will keep that safe!")
        self.assertEqual(self.saved(), ["Sam's birthday is in May"])
        # Claude sees its own tag in the history.
        self.assertEqual(self.brain.history[-1]["content"],
                         "Okay, Armo will keep that safe! [remember: Sam's birthday is in May]")

    def test_nothing_is_stored_from_a_quiet_turn(self):
        said = self.turn("Sam's birthday is in May, did you get the cake?", "[quiet] [remember: Sam's birthday is in May]")
        self.assertEqual(said, "")
        self.assertEqual(self.saved(), [])
        self.assertFalse(self.path.exists())

    def test_nothing_is_stored_when_rmo_says_nothing(self):
        self.assertEqual(self.turn("Sam's birthday is in May.", "[remember: Sam's birthday is in May]"), "")
        self.assertEqual(self.turn("Sam's birthday is in May.", "[happy] [remember: Sam's birthday is in May]"), "")
        self.assertEqual(self.saved(), [])

    def test_nothing_is_stored_from_a_reply_that_was_cut_off(self):
        # Someone talks over RMO after its first sentence: the app closes the reply.
        self.claude.replies.append("Okay, Armo will keep that safe! [remember: Sam's birthday is in May] It is a very good day.")
        reply = self.brain.reply("Armo, remember that Sam's birthday is in May.")
        self.assertEqual(next(reply).text, "Okay, Armo will keep that safe!")
        self.assertEqual(next(reply).text, "It is a very good day.")  # the tag has streamed in by now
        reply.close()
        self.assertEqual(self.saved(), [])

    def test_known_after_a_restart(self):
        self.turn("Armo, our cat is called Miso.", "Miso is a very good name! [remember: The family's cat is called Miso]")
        self.assertIn("Your notes: none yet.", self.sent())
        later = self.start()
        self.turn("Armo, what is our cat called?", "Your cat is Miso, of course!", later)
        self.assertTrue(self.sent().endswith("\nYour notes (1 of 40).\n- The family's cat is called Miso"))

    def test_system_prompt_never_changes(self):
        self.turn("Armo, our cat is called Miso.", "Miso is a very good name! [remember: The family's cat is called Miso]")
        self.turn("Armo, what is our cat called?", "Your cat is Miso, of course!")
        self.turn("Armo, what is our cat called?", "Your cat is Miso, of course!", self.start())
        first, second, after_restart = self.claude.sent
        self.assertEqual(first["system"], second["system"])
        self.assertEqual(first["system"], after_restart["system"])
        self.assertNotIn("Miso", first["system"][0]["text"])
        # The notes aren't kept in the history either: only the newest message carries them.
        self.assertEqual([m["role"] for m in second["messages"]], ["user", "assistant", "user", "system"])

    def test_forgetting(self):
        self.turn("Armo, remember Kim plays the cello.", "Armo will remember, Kim! [remember: Kim plays the cello]")
        self.turn("Armo, forget that I play the cello.", "Poof, it is gone! [forget: Kim plays the cello]")
        self.assertEqual(self.saved(), [])
        self.turn("Armo, what do I play?", "Armo does not remember that.")
        self.assertNotIn("cello", self.sent())  # gone from the next request, without a restart

    def test_forget_everything(self):
        self.turn("Armo, I'm Kim and our cat is Miso.",
                  "Hello, Kim! [remember: Kim is in the family] [remember: The family's cat is called Miso]")
        self.assertEqual(len(self.saved()), 2)
        self.turn("Armo, forget everything.", "All gone, like magic! [forget: everything]")
        self.assertEqual(self.saved(), [])

    def test_a_changed_fact_replaces_the_old_note(self):
        self.turn("Armo, Sam's favorite color is green.", "Green is very nice! [remember: Sam's favorite color is green]")
        self.turn("Armo, Sam likes blue best now.",
                  "Blue, blue, blue! [remember: Sam's favorite color is blue] [forget: Sam's favorite color is green]")
        self.assertEqual(self.saved(), ["Sam's favorite color is blue"])

    def test_full_notes(self):
        brain = self.start(max_notes=2)
        self.turn("Armo, I'm Kim.", "Hello, Kim! [remember: Kim is the mom]", brain)
        self.turn("Armo, this is Sam.", "Hello, Sam! [remember: Sam is twelve]", brain)
        self.turn("Armo, our cat is Miso.", "Miso! Armo likes cats. [remember: The family's cat is called Miso]", brain)
        self.assertIn("Your notes (2 of 2). They are full: you can't save another.", self.sent())
        self.assertEqual(self.saved(), ["Kim is the mom", "Sam is twelve"])  # nothing dropped to make room
        self.assertNotIn("[remember", brain.history[-1]["content"])  # and Claude doesn't see a save that didn't happen

    def test_not_you_takes_back_what_that_line_saved(self):
        self.turn("Armo, hello.", "Hello, hello! [remember: Kim plays the cello]")
        self.turn("Sam's birthday is in May.", "Armo will remember that! [remember: Sam's birthday is in May]")
        self.brain.told_not_you("Armo, not you.")
        self.assertEqual(self.saved(), ["Kim plays the cello"])

    def test_not_you_takes_back_only_the_last_line(self):
        self.turn("Armo, remember Kim plays the cello.", "Armo will remember! [remember: Kim plays the cello]")
        self.turn("Can you pass the salt?", "[quiet]")
        self.brain.told_not_you("Armo, not you.")
        self.turn("Armo, remember Sam loves soccer.", "Armo will remember! [remember: Sam loves soccer]")
        self.turn("Armo, what time is it?", "It is five o'clock, my friends.")
        self.brain.told_not_you("Armo, not you.")
        self.assertEqual(self.saved(), ["Kim plays the cello", "Sam loves soccer"])

    def test_edits_to_the_file_reach_the_next_message(self):
        self.path.write_text("- Kim plays the cello\n")
        brain = self.start()
        self.path.write_text("- Kim plays the violin\n")
        self.turn("Armo, what do I play?", "The violin, Kim!", brain)
        self.assertIn("- Kim plays the violin", self.sent())
        self.assertNotIn("cello", self.sent())

    def test_without_notes_rmo_says_it_cannot_remember(self):
        self.assertIn("or remember things between conversations", system_prompt([]))
        self.assertNotIn("WHAT YOU REMEMBER", system_prompt([]))
        self.assertNotIn("or remember things between conversations", self.brain.system)
        self.turn("Armo, remember this.", "Armo cannot do that yet. [remember: Kim plays the cello]", Brain())
        self.assertNotIn("Your notes", self.sent())
        self.assertFalse(self.path.exists())


if __name__ == "__main__":
    unittest.main()
