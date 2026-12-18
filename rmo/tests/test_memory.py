"""Checks for RMO's memory that need no robot and no Claude: `.venv/bin/python -m unittest discover tests`.

  - [remember: ...] and [forget: ...] in a reply are found, and never spoken
  - notes are saved, read back after a restart, and forgotten only by their exact words
  - no duplicates, a cap on how many and how long, and nothing dropped to make room
  - nothing is stored from a turn where RMO said nothing, or from a reply that was cut off
  - the system prompt never changes; the notes go with each message, as the file has them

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
from rmo_chat.brain import Brain, Line, _Lines  # noqa: E402
from rmo_chat.memory import MAX_CHARS, Notes  # noqa: E402
from rmo_chat.timers import Timers  # noqa: E402


def parse(reply: str, chunk: int = 3) -> tuple[list[Line], list[tuple[str, str]]]:
    """Feed a reply the way it streams in; the lines to say and the memory tags."""
    lines, out = _Lines(), []
    for i in range(0, len(reply), chunk):
        out += lines.feed(reply[i:i + chunk])
    return out + lines.flush(), lines.memos


class Tags(unittest.TestCase):
    def test_tags_are_found_beside_a_move(self):
        said, memos = parse("[happy] Blue is a very good color, Sam! [forget: Sam's favorite color is green]"
                            " [remember: Sam's favorite color is blue]")
        self.assertEqual(said, [Line("Blue is a very good color, Sam!", "happy")])
        self.assertEqual(memos, [("forget", "Sam's favorite color is green"), ("remember", "Sam's favorite color is blue")])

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
            for chunk in (1, 2, 5, 9, 200):
                said, memos = parse(reply, chunk)
                spoken = " ".join(line.text for line in said)
                self.assertEqual(len(memos), 1, (reply, chunk))
                for word in ("remember", "forget", "[", "]", "Miso", "chocolate", "Lee", "spring", "everything"):
                    self.assertNotIn(word, spoken, (reply, chunk))

    def test_a_sentence_does_not_wait_for_the_tag_after_it(self):
        lines = _Lines()
        self.assertEqual(lines.feed("Armo will remember that one. [remember: Sam's birthd"),
                         [Line("Armo will remember that one.")])
        # And a tag that was cut off is neither spoken nor kept.
        self.assertEqual((lines.flush(), lines.memos), ([], []))

    def test_quiet_reply_has_no_tags(self):
        self.assertEqual(parse("[quiet] [remember: Sam's birthday is in May]"), ([], []))


class Store(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = Path(self.dir.name) / "memory" / "notes.md"
        self.notes = Notes(self.path, max_notes=4)

    def test_saved_and_read_back_by_a_new_reader(self):
        self.assertEqual(self.notes.load(), [])  # no file yet
        self.assertIsNone(self.notes.add("Sam's birthday is in May"))
        self.assertIsNone(self.notes.add("  Kim plays\n the cello "))
        self.assertEqual(Notes(self.path).load(), ["Sam's birthday is in May", "Kim plays the cello"])

    def test_the_file_is_plain_lines_a_person_can_edit(self):
        self.notes.add("Sam's birthday is in May")
        self.assertIn("\n- Sam's birthday is in May\n", self.path.read_text())
        self.path.write_text("# my own heading\n\n- The cat is called Miso\nnot a note\n  -   Kim is twelve  \n-\n")
        self.assertEqual(self.notes.load(), ["The cat is called Miso", "Kim is twelve"])
        self.notes.add("Sam's birthday is in May")
        self.assertEqual(self.notes.load(), ["The cat is called Miso", "Kim is twelve", "Sam's birthday is in May"])

    def test_what_is_not_kept(self):
        self.notes.add("Sam's favorite color is green.")
        self.notes.add("할머니 생신은 오월이에요")
        for again in ("sams favorite color is GREEN", " Sam’s favorite  color is green!", "할머니 생신은 오월이에요!"):
            self.assertEqual(self.notes.add(again), "already there")
        for nothing in ("  ", "?!", "Everything."):  # "everything" could only be forgotten with all the rest
            self.assertEqual(self.notes.add(nothing), "empty")
        self.assertEqual(self.notes.add("Sam likes " + "x" * MAX_CHARS), "too long")
        self.assertEqual(len(self.notes.load()), 2)

    def test_full_keeps_what_it_has(self):
        first = ["Kim is the mom", "Sam is twelve", "The cat is called Miso", "Sam's birthday is in May"]
        for note in first:
            self.assertIsNone(self.notes.add(note))
        self.assertEqual(self.notes.add("Kim plays the cello"), "full")
        self.assertEqual(self.notes.load(), first)

    def test_forget_needs_the_same_words(self):
        self.notes.add("Sam's favorite color is green")
        self.notes.add("Kim plays the cello")
        for near in ("Sam", "Sam's favorite color", "Sam's favorite color is green and blue", "the cello", ""):
            self.assertEqual(self.notes.forget(near), [], near)
        self.assertEqual(self.notes.forget("sams favorite color is green."), ["Sam's favorite color is green"])
        self.assertEqual(self.notes.load(), ["Kim plays the cello"])

    def test_forget_everything(self):
        self.notes.add("Sam's birthday is in May")
        self.notes.add("Kim plays the cello")
        self.assertEqual(len(self.notes.forget("Everything.")), 2)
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


class RequestLog(unittest.TestCase):
    def test_the_log_says_when_claude_thought_before_it_answered(self):
        usage = SimpleNamespace(input_tokens=1, cache_read_input_tokens=2, output_tokens=3)
        for blocks, thought in (["text"], False), (["thinking", "text"], True):
            final = SimpleNamespace(usage=usage, stop_reason="end_turn", model="stand-in",
                                    content=[SimpleNamespace(type=kind) for kind in blocks])
            with self.subTest(blocks), self.assertLogs("rmo.brain", "INFO") as logs:
                Brain._log(final, "quiet")
                self.assertEqual(logs.output[0].endswith("stop=end_turn, thought first, quiet"), thought)
                self.assertEqual(logs.output[0].endswith("stop=end_turn, quiet"), not thought)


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
        return Brain(Notes(self.path, max_notes=max_notes), Timers(self.path.with_name("timers.json")))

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

    def test_nothing_is_stored_when_rmo_says_nothing(self):
        for reply in ("[quiet] [remember: Sam's birthday is in May]", "[remember: Sam's birthday is in May]",
                      "[happy] [remember: Sam's birthday is in May]"):
            self.assertEqual(self.turn("Sam's birthday is in May, did you get the cake?", reply), "")
        self.assertFalse(self.path.exists())

    def test_nothing_is_stored_from_a_reply_that_was_cut_off(self):
        # Someone talks over RMO after its first sentence: the app closes the reply.
        self.claude.replies.append("Okay, Armo will keep that safe! [remember: Sam's birthday is in May] It is a very good day.")
        reply = self.brain.reply("Armo, remember that Sam's birthday is in May.")
        self.assertEqual(next(reply).text, "Okay, Armo will keep that safe!")
        self.assertEqual(next(reply).text, "It is a very good day.")  # the tag has streamed in by now
        reply.close()
        self.assertEqual(self.saved(), [])

    def test_notes_go_with_each_message_and_the_system_prompt_never_changes(self):
        self.turn("Armo, our cat is called Miso.", "Miso is a very good name! [remember: The family's cat is called Miso]")
        self.assertIn("Your notes: none yet.", self.sent())
        self.turn("Armo, what is our cat called?", "Your cat is Miso, of course!", self.start())  # after a restart
        self.assertIn("\nYour notes (1 of 40).\n- The family's cat is called Miso\n", self.sent())
        first, second = self.claude.sent
        self.assertEqual(first["system"], second["system"])
        self.assertNotIn("Miso", first["system"][0]["text"])

    def test_forgetting(self):
        self.turn("Armo, remember Kim plays the cello.", "Armo will remember, Kim! [remember: Kim plays the cello]")
        self.turn("Armo, forget that I play the cello.", "Poof, it is gone! [forget: Kim plays the cello]")
        self.assertEqual(self.saved(), [])
        self.turn("Armo, what do I play?", "Armo does not remember that.")
        self.assertNotIn("- Kim plays the cello", self.sent())  # gone from the next request's notes

    def test_full_notes(self):
        brain = self.start(max_notes=2)
        self.turn("Armo, I'm Kim.", "Hello, Kim! [remember: Kim is the mom]", brain)
        self.turn("Armo, Sam likes green.", "Green is very nice! [remember: Sam's favorite color is green]", brain)
        self.turn("Armo, our cat is Miso.", "Miso! Armo likes cats. [remember: The family's cat is called Miso]", brain)
        self.assertIn("Your notes (2 of 2). They are full: you can't save another.", self.sent())
        self.assertEqual(self.saved(), ["Kim is the mom", "Sam's favorite color is green"])  # nothing dropped to make room
        # A changed fact still replaces its old note: the forget is done first.
        self.turn("Armo, Sam likes blue best now.",
                  "Blue, blue, blue! [remember: Sam's favorite color is blue] [forget: Sam's favorite color is green]", brain)
        self.assertEqual(self.saved(), ["Kim is the mom", "Sam's favorite color is blue"])

    def test_not_you_takes_back_only_what_the_last_line_saved(self):
        self.turn("Armo, remember Kim plays the cello.", "Armo will remember! [remember: Kim plays the cello]")
        self.turn("Can you pass the salt?", "[quiet]")
        self.brain.told_not_you("Armo, not you.")  # the cello note is from an earlier line: it stays
        self.turn("Sam's birthday is in May.", "Armo will remember that! [remember: Sam's birthday is in May]")
        self.brain.told_not_you("Armo, not you.")
        self.assertEqual(self.saved(), ["Kim plays the cello"])

    def test_not_you_puts_back_what_the_last_line_had_rmo_forget(self):
        self.turn("Armo, remember Kim plays the cello.", "Armo will remember! [remember: Kim plays the cello]")
        self.turn("She plays the drums now.", "Drums, boom boom! [remember: Kim plays the drums] [forget: Kim plays the cello]")
        self.assertEqual(self.saved(), ["Kim plays the drums"])
        self.brain.told_not_you("Armo, not you.")
        self.assertEqual(self.saved(), ["Kim plays the cello"])
        self.turn("Forget everything.", "Okay, all gone! [forget: everything]")
        self.brain.told_not_you("Armo, not you.")
        self.assertEqual(self.saved(), ["Kim plays the cello"])

    def test_a_reply_nobody_heard_a_word_of_saves_nothing(self):
        self.turn("Armo, remember Kim plays the cello.", "Armo will remember! [remember: Kim plays the cello]")
        self.brain.cut_short("Armo will")  # talked over, but after RMO had begun: the note is kept
        self.assertEqual(self.saved(), ["Kim plays the cello"])
        self.turn("Armo, remember Sam's birthday is in May.", "Armo will remember that! [remember: Sam's birthday is in May]")
        self.brain.cut_short("")  # talked over before its first word, or the voice made nothing
        self.assertEqual(self.saved(), ["Kim plays the cello"])
        self.assertEqual(self.brain.history[-1]["content"], "...")  # and Claude isn't shown a tag that did nothing

    def test_edits_to_the_file_reach_the_next_message(self):
        self.path.write_text("- Kim plays the cello\n")
        brain = self.start()
        self.path.write_text("- Kim plays the violin\n")
        self.turn("Armo, what do I play?", "The violin, Kim!", brain)
        self.assertIn("- Kim plays the violin", self.sent())
        self.assertNotIn("cello", self.sent())


if __name__ == "__main__":
    unittest.main()
