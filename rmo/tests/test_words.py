"""Checks for RMO's household words that need no robot and no Claude: `.venv/bin/python -m unittest discover tests`.

  - the file a person writes is read, and what RMO learns is written back in the same form
  - the words reach Whisper's hint, Claude's message and the voice's text
  - [word: ...] counts at the end of a reply, [say: ...] at once, and both are taken back with the reply
  - a line that could be Whisper writing its hint back is told from one that could not

Claude is replaced by test_memory's stand-in, which streams a reply written in the test.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rmo_chat import brain as brain_mod  # noqa: E402
from rmo_chat.brain import Brain  # noqa: E402
from rmo_chat.listen import MAX_WORDS_S, NAME_HINT, RATE, Draft, Listener, Turn, Written, hint, looks_like_hint, too_many_words  # noqa: E402
from rmo_chat.memory import Notes  # noqa: E402
from rmo_chat.timers import Timers  # noqa: E402
from rmo_chat.words import MAX_CHARS, Word, Words  # noqa: E402
from rmo_tts import as_spoken  # noqa: E402
from test_memory import _Claude, _Stream  # noqa: E402

BY_HAND = """# our words

- the cave: the basement office
not a word
-   snorfle :  to sniff around   for snacks | heard as: snorful,  snore full
- Saoirse: a cousin: the tall one | Say As: Seer-sha
- did they go yet?: asked after a walk, it means did the dogs poop
"""


class File(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.words = Words(Path(self.dir.name) / "memory" / "words.md", max_words=5)

    def test_a_file_written_by_hand_reaches_whisper_claude_and_the_voice(self):
        self.assertEqual((self.words.load(), self.words.hint(), self.words.say_as()), ([], "", {}))  # no file yet
        self.assertEqual(hint(""), NAME_HINT)
        self.words.path.parent.mkdir()
        self.words.path.write_text(BY_HAND)
        self.assertEqual(self.words.load(), [
            Word("the cave", "the basement office"),
            Word("snorfle", "to sniff around for snacks", ("snorful", "snore full")),
            Word("Saoirse", "a cousin: the tall one", (), "Seer-sha"),
            Word("did they go yet?", "asked after a walk, it means did the dogs poop")])
        # A saying of more than three words is made of words Whisper knows: it isn't in the hint.
        self.assertEqual(hint(self.words.hint()), "the cave, snorfle, Saoirse. " + NAME_HINT)
        self.assertEqual(self.words.say_as(), {"saoirse": "Seer-sha"})
        for part in ("(4 of 5)", "- did they go yet?: asked after a walk", "- the cave: the basement office", "snorful, snore full", "Seer-sha"):
            self.assertIn(part, self.words.listing())

    def test_learning_keeps_what_was_not_changed_and_is_read_back(self):
        self.words.path.parent.mkdir()
        self.words.path.write_text(BY_HAND)
        self.assertIsNone(self.words.learn("Snorfle.", "a big sniff"))  # a new meaning: "heard as" stays
        self.assertIsNone(self.words.learn("zoomies", say_as="Zoo-meez"))  # how to say a word RMO had no meaning for
        self.assertIsNone(self.words.learn("saoirse", say_as="Saoirse."))  # the word itself: as written again
        self.assertEqual(Words(self.words.path).load(), [
            Word("the cave", "the basement office"),
            Word("snorfle", "a big sniff", ("snorful", "snore full")),
            Word("Saoirse", "a cousin: the tall one"),
            Word("did they go yet?", "asked after a walk, it means did the dogs poop"),
            Word("zoomies", "", (), "Zoo-meez")])
        self.assertEqual(self.words.learn("second breakfast", "a snack at ten"), "full")
        for word, means, why in (("?!", "nothing", "not a word"), ("a: b", "has the file's mark", "not a word"),
                                 ("blep", "  ", "no meaning"), ("blep", "x" * (MAX_CHARS + 1), "too long")):
            self.assertEqual(self.words.learn(word, means), why)
        self.assertEqual(self.words.learn("zoomies", say_as=" "), "no spelling")  # a tag with nothing after its "|"
        self.assertEqual(self.words.forget("cave"), "not known")  # only its exact letters
        self.assertIsNone(self.words.forget("The Cave!"))
        self.assertEqual(len(self.words.load()), 4)


class Echo(unittest.TestCase):
    def test_a_line_that_could_be_whispers_hint_written_back_is_told_from_one_that_is_not(self):
        told = hint("snorfle, the cave")
        # As the log and the faint clips had them, 2026-12-08. "Armo?" alone is checked again too.
        for echo in ("Armo, Reachy Mini.", "Armo, Armo, Armo.", "Armo, Reachy, Reachy, Reachy, Reachy.", "Armo, Reachy and",
                     "Armo, Reachy language.", "Li Armo, Reachy Mini.", "Snorfle, the cave. Armo.", "Armo?"):
            self.assertTrue(looks_like_hint(echo, told), echo)
        for said in ("Armo, what time is it?", "Hey Armo.", "Reachy Mini, look to your left.", "Is she in the cave, Armo?",
                     "Can you reach the top shelf?", ""):
            self.assertFalse(looks_like_hint(said, told), said)

    def test_a_line_with_more_words_than_its_sound_could_hold_is_told_from_a_fast_one(self):
        loop = "Armo, gramm, ba-ba, " + ", ".join(["diggles"] * 55)  # the log, 2026-12-09 20:23: 58 words
        self.assertTrue(too_many_words(loop, 4.4))
        self.assertFalse(too_many_words("Armo, what time is it?", 1.6))
        self.assertFalse(too_many_words("Did I ask you a question? What? What did I ask you?", 4.2))  # two people, quickly
        self.assertFalse(too_many_words("", 0.5))
        at_the_limit = " ".join(["go"] * int(MAX_WORDS_S * 2))
        self.assertFalse(too_many_words(at_the_limit, 2.0))
        self.assertTrue(too_many_words(at_the_limit + " go", 2.0))

    def listener(self, *written: str) -> Listener:
        """A listener whose speech-to-text gives these lines, one for each time it is asked."""
        ears = Listener.__new__(Listener)  # without loading the voice detector
        ears.family_words = Words(Path(self.enterContext(tempfile.TemporaryDirectory())) / "words.md")
        ears._write_down = mock.Mock(side_effect=list(written))
        return ears

    def test_a_line_that_went_round_in_circles_is_written_down_again_without_the_hint(self):
        sound = np.zeros(4 * RATE, dtype=np.float32)  # four seconds
        loop = "Armo, " + ", ".join(["diggles"] * 57)
        # An ordinary line is written down once, with the hint.
        ears = self.listener("Armo, what time is it?")
        self.assertEqual(ears.transcribe(sound), "Armo, what time is it?")
        ears._write_down.assert_called_once_with(sound, hint(""))
        # A loop is written down again without it, and the second version counts.
        ears = self.listener(loop, "Are the diggles outside?")
        self.assertEqual(ears.transcribe(sound), "Are the diggles outside?")
        self.assertEqual(ears._write_down.call_args_list, [mock.call(sound, hint("")), mock.call(sound, None)])
        # A loop both times is no words at all, and it isn't tried a third time.
        ears = self.listener(loop, "Come on. " * 40)
        self.assertEqual(ears.transcribe(sound), "")
        self.assertEqual(ears._write_down.call_count, 2)
        # So is a line that looked like the hint and came back as a loop without it.
        ears = self.listener("Armo, Reachy Mini.", "Come on. " * 40)
        self.assertEqual(ears.transcribe(sound), "")
        self.assertEqual(ears._write_down.call_count, 2)

    def test_only_the_finished_line_can_challenge_a_name(self):
        audio = np.zeros(3 * RATE, dtype=np.float32)
        ears = Listener.__new__(Listener)
        ears.family_words = mock.Mock()
        ears.family_words.hint.return_value = ""
        for first, score, second, expected, calls in [
            ("Armo, pass the salt.", -1.2, "Pass the salt.", True, 2),
            ("Armo, pass the salt.", -1.2, "Go to sleep.", False, 2),
            ("Armo, pass the salt.", -1.2, "", False, 2),
            ("Armo, pass the salt.", -0.3, "Pass the salt.", False, 1),
            ("Pass the salt.", -1.2, "Armo, go to sleep.", False, 1),
        ]:
            whisper = mock.Mock()
            whisper.transcribe.side_effect = [
                {"segments": [{"text": first, "avg_logprob": score}]},
                {"segments": [{"text": second, "avg_logprob": -0.2}]},
            ]
            with mock.patch.dict(sys.modules, mlx_whisper=whisper):
                draft = Draft(audio[:RATE], 0, 0)
                draft.text = ears.transcribe(draft.audio)
                self.assertEqual(whisper.transcribe.call_count, 1)
                turn = Turn(audio, 3, 2, False, 0, draft)
                self.assertEqual(ears.words(turn), first)
                self.assertEqual(ears.words(turn).doubtful_name, expected)
                self.assertEqual(whisper.transcribe.call_count, calls)
                if calls == 2:
                    self.assertIs(whisper.transcribe.call_args.args[0], audio)
                    self.assertIsNone(whisper.transcribe.call_args.kwargs["initial_prompt"])

    def test_whispers_marks_for_each_try_come_with_the_words(self):
        sound = np.zeros(4 * RATE, dtype=np.float32)
        ears = self.listener(Written("Armo, what time is it?", ("sure",)))
        self.assertEqual(ears.transcribe(sound).tries, ("sure",))
        ears = self.listener(Written("Armo, Reachy Mini.", ("unsure",)), Written("Pass the salt.", ("surer",)))
        heard = ears.transcribe(sound)
        self.assertEqual((heard, heard.tries), ("Pass the salt.", ("unsure", "surer")))  # with the hint, then without
        ears = self.listener(Written("Armo, " + "diggles " * 57, ("looping",)), Written("Come on. " * 40, ("still",)))
        heard = ears.transcribe(sound)
        self.assertEqual((heard, heard.tries), ("", ("looping", "still")))  # no words, but what Whisper made of it


class Voice(unittest.TestCase):
    def test_a_word_is_handed_to_the_voice_in_its_spelling_by_sound(self):
        say_as = {"saoirse": "Seer-sha", "the cave": "the kayv", "don": "Dahn", "les": "Lez"}
        for text, spoken in (
            ("Sam and Saoirse are in the cave.", "Sam and Seer-sha are in the kayv."),
            ("SAOIRSE's bowl, and Don’s.", "Seer-sha's bowl, and Dahn’s."),
            ("Don't give Les less, Saoirseian.", "Don't give Lez less, Saoirseian."),
        ):
            self.assertEqual(as_spoken(text, None, None, say_as), spoken)
        # The accent respells "like" and "really", and leaves a spelling by sound alone.
        self.assertEqual(as_spoken("Armo is really like Saoirse.", "lr", set(), {"saoirse": "really like"}),
                         as_spoken("Armo is really like", "lr", set()) + " really like.")


class Taught(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        folder = Path(self.dir.name)
        self.claude = _Claude()
        patch = mock.patch.object(brain_mod.anthropic, "Anthropic", return_value=self.claude)
        patch.start()
        self.addCleanup(patch.stop)
        self.words = Words(folder / "words.md", max_words=1)
        self.brain = Brain(Notes(folder / "notes.md"), Timers(folder / "timers.json"), words=self.words)

    def reply(self, heard: str, reply: str):
        self.claude.replies.append(reply)
        return self.brain.reply(heard)

    def test_a_word_is_kept_at_the_end_and_goes_with_the_next_message(self):
        said = " ".join(line.text for line in self.reply(
            "Armo, a snorfle is a sniff for snacks.", "Ooh, Armo likes that one! [word: snorfle | a sniff for snacks]"))
        self.assertEqual(said, "Ooh, Armo likes that one!")
        self.assertIn("Household words: none yet.", self.claude.sent[-1]["messages"][-1]["content"])
        # Full, with its one word: forgetting it makes room for another in the same reply.
        list(self.reply("Armo, forget snorfle, we say zoomies.", "Okay! [word: zoomies | running laps] [forget word: Snorfle]"))
        self.assertIn("- snorfle: a sniff for snacks", self.claude.sent[-1]["messages"][-1]["content"])
        self.assertEqual(self.words.load(), [Word("zoomies", "running laps")])

    def test_how_to_say_a_word_counts_before_the_sentence_after_its_tag(self):
        reply = self.reply("Armo, you say Saoirse wrong.", "[say: Saoirse | Seer-sha] Okay, Armo will try it like this:"
                           " Saoirse. Did Armo say it right?")
        self.assertEqual(next(reply).text, "Okay, Armo will try it like this: Saoirse.")
        self.assertEqual(self.words.say_as(), {"saoirse": "Seer-sha"})  # in time for the voice to say this line
        list(reply)
        self.assertIn("[say: Saoirse | Seer-sha]", self.brain.history[-1]["content"])  # Claude sees what it tried
        self.brain.take_back()  # "Armo, not you", or nobody heard a word of the reply
        self.assertEqual(self.words.load(), [])

    def test_late_first_chunk_cannot_change_pronunciation_or_history(self):
        class OneChunk(_Stream):
            def __iter__(self):
                yield mock.Mock(type="text", text="[say: Saoirse | Seer-sha] Here is the old answer. ")

        opened = mock.Mock(return_value=OneChunk(""))
        self.claude.beta.messages.stream = opened
        self.assertEqual(list(self.brain.reply("Armo?", interrupted=lambda: opened.called)), [])
        self.assertEqual(self.words.load(), [])
        self.assertNotIn("old answer", str(self.brain.history))

    def test_nothing_is_kept_from_a_reply_with_no_words(self):
        for reply in ("[quiet] [word: snorfle | a sniff]", "[say: Saoirse | Seer-sha]", "[word: snorfle | a sniff]"):
            self.assertEqual(list(self.reply("A snorfle is a sniff, Dad.", reply)), [])
        self.assertEqual(self.words.load(), [])


if __name__ == "__main__":
    unittest.main()
