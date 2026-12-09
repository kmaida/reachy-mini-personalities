"""Checks for RMO's riddles that need no robot and no Claude: `.venv/bin/python -m unittest discover tests`.

  - the bank in riddles.json: every entry is read, no hint gives its answer away, and it is written for the voice
  - one of each kind is offered, and none comes back until the others of its kind have been told
  - [riddle: 12] tells one and is never spoken; [riddle: done] ends it; both are taken back with the reply
  - the open riddle and its answer go with each message, and the system prompt never changes
  - while one is open a guess needs no name for GUESS_S, table talk doesn't end that, and RMO says when it is over

Claude is replaced by test_memory's stand-in, and the robot, the voice and the ears by test_timers'.
"""

from __future__ import annotations

import json
import re
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_memory import _Claude  # noqa: E402
from test_timers import Clock, _Ears, _Speaker, _Voice  # noqa: E402

from rmo_chat import app as app_mod  # noqa: E402
from rmo_chat import brain as brain_mod  # noqa: E402
from rmo_chat.app import DONE_WAITING, RMOChat  # noqa: E402
from rmo_chat.brain import Brain  # noqa: E402
from rmo_chat.gate import FOLLOW_UP_S, GUESS_S, Gate  # noqa: E402
from rmo_chat.memory import Notes  # noqa: E402
from rmo_chat.riddles import BANK, POOLS, Riddles, load_bank  # noqa: E402
from rmo_chat.timers import Timers  # noqa: E402

FEW = [
    {"id": 1, "kind": "riddle", "hard": False, "ask": "What gets wetter the more it dries?", "answer": "a towel",
     "also": ["a bath towel"], "hint": "It hangs in the bathroom."},
    {"id": 2, "kind": "riddle", "hard": False, "ask": "What has a head and a tail, but no body?", "answer": "a coin",
     "hint": "You can flip it."},
    {"id": 3, "kind": "teaser", "hard": False, "ask": "How far can a dog run into the woods?", "answer": "halfway",
     "why": "After that it is running out.", "hint": "Think about the middle."},
    {"id": 4, "kind": "teaser", "hard": True, "ask": "A brick weighs one pound plus half a brick. How much does it weigh?",
     "answer": "two pounds", "hint": "The pound is the other half."},
]


def _key(text: str) -> str:
    """Words only, without "a", "the" or "the word" in front: for finding an answer inside a hint."""
    words = re.sub(r"[^\w\s]", "", text.lower()).split()
    while words and words[0] in ("a", "an", "the", "your", "word", "letter"):
        words = words[1:]
    return " ".join(words)


class TheBank(unittest.TestCase):
    """The riddles RMO really has."""

    def setUp(self):
        self.bank = load_bank()

    def test_every_entry_is_read(self):
        self.assertEqual(len(self.bank), len(json.loads(BANK.read_text())))
        self.assertEqual(len({r.id for r in self.bank}), len(self.bank))

    def test_something_of_each_kind(self):
        for label, fits in POOLS:
            self.assertTrue(any(fits(r) for r in self.bank), label)

    def test_no_hint_gives_the_answer_away(self):
        for r in self.bank:
            for answer in (r.answer, *r.also):
                self.assertNotIn(f" {_key(answer)} ", f" {_key(r.hint)} ", r.id)

    def test_written_for_the_voice(self):
        # A square bracket would be taken for a tag, and what is inside it not spoken.
        for r in self.bank:
            self.assertIsNone(re.search(r"[\[\]]", r.ask + r.hint), r.id)
            self.assertTrue(r.ask.endswith("?"), r.id)


class _Case(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.bank = Path(self.dir.name) / "riddles.json"
        self.bank.write_text(json.dumps(FEW))
        self.told = Path(self.dir.name) / "memory" / "riddles.json"
        self.riddles = self.start()

    def start(self) -> Riddles:
        """RMO starting up: a new reader of the same files, telling them in the bank's order."""
        return Riddles(self.bank, self.told, shuffle=lambda order: None)


class Store(_Case):
    def test_one_of_each_kind_is_offered(self):
        self.assertEqual([(label, r.id) for label, r in self.riddles.offers()],
                         [("a riddle", "1"), ("a brain teaser", "3"), ("a hard one", "4")])

    def test_none_comes_back_until_the_others_were_told(self):
        told = []
        for _ in range(5):
            riddle = self.riddles.offers()[0][1]
            self.riddles.tell(riddle.id)
            self.riddles.done()
            told.append(riddle.id)
        self.assertEqual(told, ["1", "2", "1", "2", "1"])  # the one told longest ago comes back first

    def test_the_open_one_is_not_offered(self):
        self.riddles.tell("4")
        # Riddle 4 is the only hard one, and it is still being guessed: there is no hard one to tell next.
        self.assertEqual([r.id for _, r in self.riddles.offers()], ["1", "3"])
        self.riddles.done()
        self.assertEqual([r.id for _, r in self.riddles.offers()], ["1", "3", "4"])

    def test_told_is_read_back_by_a_new_reader_and_the_open_one_is_not(self):
        self.assertIsNone(self.riddles.tell("1"))
        again = self.start()
        self.assertEqual((again.told(), again.open, again.listening), (["1"], None, False))
        self.assertEqual(again.offers()[0][1].id, "2")

    def test_what_is_not_told(self):
        self.assertEqual(self.riddles.tell("99"), "not known")
        self.assertEqual((self.riddles.told(), self.riddles.open), ([], None))

    def test_put_back(self):
        self.riddles.tell("1")
        before = self.riddles.state()
        self.riddles.tell("2")
        self.riddles.restore(before)
        self.assertEqual((self.start().told(), self.riddles.open.id, self.riddles.listening), (["1"], "1", True))

    def test_a_broken_file_and_broken_entries(self):
        self.told.parent.mkdir(parents=True)
        self.told.write_text("{not json")
        self.assertEqual(self.riddles.told(), [])
        self.bank.write_text(json.dumps(FEW + [
            {"id": 1, "kind": "riddle", "ask": "A second number one?", "answer": "no", "hint": "no"},
            {"id": 5, "kind": "joke", "ask": "Not a kind?", "answer": "no", "hint": "no"},
            {"id": 6, "kind": "riddle", "ask": "No answer?", "hint": "none"},
            {"id": "done", "kind": "riddle", "ask": "The closing word?", "answer": "no", "hint": "no"},
            {"id": 7, "kind": "riddle", "ask": "Also is not a list?", "answer": "yes", "hint": "no", "also": 42},
            "not an entry",
        ]))
        with self.assertLogs("rmo.riddles", "WARNING"):
            self.assertEqual([(r.id, r.also) for r in load_bank(self.bank)][4:], [("7", ())])  # kept, without it
            self.assertEqual([r.id for r in load_bank(self.bank)][:4], ["1", "2", "3", "4"])
        self.bank.write_text("[")
        with self.assertLogs("rmo.riddles", "WARNING"):
            self.assertEqual(load_bank(self.bank), [])

    def test_what_claude_is_told(self):
        text = self.riddles.listing(120)
        self.assertIn('- a riddle, [riddle: 1]: "What gets wetter the more it dries?" Answer: a towel.'
                      ' Also right: a bath towel. Hint, only when asked: "It hangs in the bathroom."', text)
        self.assertIn("Why: After that it is running out.", text)
        self.assertNotIn("Open riddle", text)
        self.riddles.tell("1")
        text = self.riddles.listing(120)
        self.assertIn("Open riddle, [riddle: 1],", text)
        self.assertIn("in the 2 minutes after you speak reaches you without your name", text)
        self.assertIn("- a riddle, [riddle: 2]", text)
        self.riddles.listening = False
        self.assertIn("a guess needs your name now", self.riddles.listing(120))


class Telling(_Case):
    """Claude's replies tell and end them (Claude is a stand-in that says what the test wrote)."""

    def setUp(self):
        super().setUp()
        self.claude = _Claude()
        patch = mock.patch.object(brain_mod.anthropic, "Anthropic", return_value=self.claude)
        patch.start()
        self.addCleanup(patch.stop)
        self.brain = self.brain_with(self.riddles)

    def brain_with(self, riddles: Riddles | None) -> Brain:
        return Brain(Notes(Path(self.dir.name) / "notes.md"), Timers(Path(self.dir.name) / "timers.json"),
                     riddles=riddles)

    def turn(self, heard: str, reply: str, **kw) -> str:
        self.claude.replies.append(reply)
        return " ".join(line.text for line in self.brain.reply(heard, **kw))

    def sent(self) -> str:
        return self.claude.sent[-1]["messages"][-1]["content"]

    def test_told_with_its_tag_which_is_not_spoken(self):
        said = self.turn("Armo, tell me a riddle.",
                         "Ooh, Armo has one! What gets wetter the more it dries? Take your time. [riddle: 1]")
        self.assertEqual(said, "Ooh, Armo has one! What gets wetter the more it dries? Take your time.")
        self.assertEqual((self.riddles.told(), self.riddles.open.id, self.brain.guessing), (["1"], "1", True))
        # Claude sees its own tag in the history, as with timers.
        self.assertTrue(self.brain.history[-1]["content"].endswith("[riddle: 1]"))

    def test_the_riddles_go_with_each_message_and_the_system_prompt_never_changes(self):
        self.turn("Armo, hello.", "Hello, hello, my friend!")
        system = self.claude.sent[-1]["system"]
        self.assertIn("## RIDDLES AND BRAIN TEASERS", system[0]["text"])
        self.assertNotIn("towel", system[0]["text"])
        self.assertIn("[riddle: 1]", self.sent())
        self.assertNotIn("Open riddle", self.sent())
        self.turn("Armo, a riddle please.", "Here is one for you! What gets wetter the more it dries? [riddle: 1]")
        self.turn("Is it a sponge?", "Nope, not a sponge!", named=False)
        self.assertIn("Open riddle, [riddle: 1],", self.sent())
        self.assertIn("Answer: a towel.", self.sent())
        self.assertEqual(self.claude.sent[-1]["system"], system)

    def test_without_riddles_claude_is_told_nothing_about_them(self):
        self.bank.write_text("[]")
        for riddles in (None, self.start()):
            self.brain = self.brain_with(riddles)
            self.turn("Armo, hello.", "Hello, hello, my friend! [riddle: 1]")
            self.assertNotIn("RIDDLES", self.claude.sent[-1]["system"][0]["text"])
            self.assertNotIn("iddle", self.sent())
            self.assertFalse(self.brain.guessing)

    def test_done_ends_it(self):
        self.turn("Armo, tell me a riddle.", "What gets wetter the more it dries? [riddle: 1]")
        said = self.turn("A towel!", "Yes, it is a towel! [Riddle: Done]", named=False)
        self.assertEqual(said, "Yes, it is a towel!")
        self.assertEqual((self.riddles.open, self.brain.guessing, self.riddles.told()), (None, False, ["1"]))

    def test_another_one_takes_its_place_whatever_order_the_tags_come_in(self):
        self.turn("Armo, tell me a riddle.", "What gets wetter the more it dries? [riddle: 1]")
        self.turn("Armo, another one.", "That one was a towel. Here is the next! What has a head and a tail,"
                                         " but no body? [riddle: 2] [riddle: done]")
        self.assertEqual((self.riddles.open.id, self.riddles.told(), self.brain.guessing), ("2", ["1", "2"], True))

    def test_a_number_that_is_not_in_the_bank_tells_nothing(self):
        self.turn("Armo, tell me a riddle.", "What is orange and sounds like a parrot? [riddle: 301]")
        self.assertEqual((self.riddles.open, self.riddles.told(), self.brain.guessing), (None, [], False))

    def test_nothing_is_told_when_rmo_stays_quiet_or_nobody_hears_it(self):
        self.turn("Did you hear that riddle?", "[quiet] [riddle: 1]", named=False)
        self.assertEqual((self.riddles.open, self.riddles.told()), (None, []))
        self.turn("Armo, tell me a riddle.", "What gets wetter the more it dries? [riddle: 1]")
        self.brain.cut_short("")  # someone talked over its first word
        self.assertEqual((self.riddles.open, self.riddles.told(), self.brain.guessing), (None, [], False))

    def test_not_you_takes_the_riddle_back(self):
        self.turn("Armo, tell me a riddle.", "What gets wetter the more it dries? [riddle: 1]")
        self.turn("Tell her a riddle, Dad.", "What has a head and a tail, but no body? [riddle: 2]", named=False)
        self.brain.told_not_you("Armo, not you.")
        self.assertEqual((self.riddles.open.id, self.riddles.told()), ("1", ["1"]))  # the first one is still open

    def test_when_the_time_for_guessing_runs_out(self):
        self.turn("Armo, tell me a riddle.", "What gets wetter the more it dries? [riddle: 1]")
        self.brain.stopped_waiting(DONE_WAITING[0])
        self.assertFalse(self.brain.guessing)
        self.assertEqual(self.riddles.open.id, "1")  # still open, for a guess with RMO's name
        self.turn("Armo, is it a towel?", "Yes, a towel! [riddle: done]")
        history = self.claude.sent[-1]["messages"]
        self.assertIn("The time for answering ran out", history[-4]["content"])
        self.assertEqual(history[-3]["content"], DONE_WAITING[0])
        self.assertIn("a guess needs your name now", self.sent())


class TheGate(unittest.TestCase):
    def test_a_guess_needs_no_name_while_rmo_listens_for_one(self):
        gate = Gate()
        gate.spoke(100.0, guessing=True)
        self.assertEqual(gate.passes("Is it a towel?", 105.0), "follow-up")
        self.assertEqual(gate.passes("Is it a towel?", 100.0 + GUESS_S - 1), "guess")
        self.assertIsNone(gate.passes("Is it a towel?", 100.0 + GUESS_S + 1))
        self.assertEqual(gate.passes("Armo, is it a towel?", 100.0 + GUESS_S + 1), "name")

    def test_without_a_riddle_nothing_changes(self):
        gate = Gate()
        gate.spoke(100.0)
        self.assertIsNone(gate.passes("Is it a towel?", 100.0 + FOLLOW_UP_S + 1))
        self.assertFalse(gate.waited_out(100.0 + GUESS_S + 1))

    def test_table_talk_does_not_end_the_guessing_and_not_you_does(self):
        gate = Gate()
        gate.spoke(100.0, guessing=True)
        gate.quiet()  # Claude stayed quiet for a line that wasn't a guess
        self.assertEqual(gate.passes("Is it a towel?", 105.0), "guess")
        gate.close()
        self.assertIsNone(gate.passes("Is it a towel?", 106.0))
        self.assertFalse(gate.waited_out(100.0 + GUESS_S + 1))  # and RMO has nothing to say about it

    def test_the_name_alone_does_not_start_the_time_again(self):
        gate = Gate()
        gate.spoke(100.0, guessing=True)
        gate.called(100.0 + GUESS_S - 10)  # "Armo?"
        self.assertEqual(gate.passes("Is it a towel?", 100.0 + GUESS_S - 5), "follow-up")
        self.assertIsNone(gate.passes("What's for dinner?", 100.0 + GUESS_S + 5))

    def test_the_time_runs_out_once(self):
        gate = Gate()
        gate.spoke(100.0, guessing=True)
        self.assertFalse(gate.waited_out(100.0 + GUESS_S - 1))
        self.assertTrue(gate.waited_out(100.0 + GUESS_S))
        gate.spoke(100.0 + GUESS_S + 3)  # RMO said that it stopped listening
        self.assertFalse(gate.waited_out(100.0 + GUESS_S + 500))


class InTheApp(_Case):
    """The app's own loop, from the greeting on, with stand-ins for the robot,
    the voice, the ears and Claude. Times are seconds after RMO started."""

    TELL = "Here is one for you! What gets wetter the more it dries? Take your time, Armo is listening. [riddle: 1]"

    def setUp(self):
        super().setUp()
        self.clock = Clock()
        self.claude = _Claude()
        for patch in (
            mock.patch.object(brain_mod.anthropic, "Anthropic", return_value=self.claude),
            mock.patch.object(app_mod, "time", SimpleNamespace(monotonic=self.clock, sleep=self.clock.sleep)),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def run_app(self, until: float, lines: list[tuple], replies: list[str]) -> list[tuple[float, str]]:
        """Run RMO for `until` seconds while people say `lines` (when, what)
        and Claude answers with `replies`. Returns what RMO said aloud and
        when, the greeting left out. A line that reaches Claude with no reply
        left for it fails the test."""
        self.claude.replies += replies
        speaker = _Speaker(self.clock)
        ears, voice = _Ears(self.clock, until), _Voice(self.clock, speaker)
        for line in lines:
            ears.says(*line)
        timers = Timers(Path(self.dir.name) / "timers.json", now=self.clock)
        self.brain = Brain(Notes(Path(self.dir.name) / "notes.md"), timers, riddles=self.riddles)
        app = RMOChat.__new__(RMOChat)
        app._converse(mock.MagicMock(), speaker, mock.MagicMock(), voice, ears, self.brain, Gate(), timers,
                      mock.MagicMock(), threading.Event())
        self.assertEqual(self.claude.replies, [])  # every reply the test wrote was asked for
        return speaker.played[1:]

    def heard(self) -> list[str]:
        """The lines that reached Claude, in order."""
        return [request["messages"][-2]["content"] for request in self.claude.sent]

    def test_a_guess_after_a_long_think_needs_no_name(self):
        said = self.run_app(200, [(5, "Armo, tell me a riddle."), (70, "Is it a towel?"), (120, "What's for dinner?")],
                            [self.TELL, "Yes, yes, it is a towel! [riddle: done]"])
        self.assertEqual(said[-1][1], "Yes, yes, it is a towel!")
        # Solved, so nothing more is waited for: the dinner line stayed on the Mac, and RMO said nothing about waiting.
        self.assertEqual(self.heard(), ["Armo, tell me a riddle.", "Is it a towel?"])
        self.assertFalse(set(DONE_WAITING) & {text for _, text in said})

    def test_without_a_riddle_the_same_line_is_not_sent(self):
        self.run_app(200, [(5, "Armo, hello."), (70, "Is it a towel?")], ["Hello, hello, my friend!"])
        self.assertEqual(self.heard(), ["Armo, hello."])

    def test_table_talk_while_people_think_does_not_end_the_guessing(self):
        self.run_app(200, [(5, "Armo, tell me a riddle."), (40, "Hmm, what do you think, Sam?"),
                           (60, "Could it be a towel?")],
                     [self.TELL, "[quiet]", "Yes, a towel it is! [riddle: done]"])
        self.assertEqual(len(self.heard()), 3)

    def test_rmo_says_when_it_stops_listening_and_then_a_guess_needs_the_name(self):
        said = self.run_app(400, [(5, "Armo, tell me a riddle."), (200, "Is it a sponge?"),
                                  (230, "Armo, is it a towel?")],
                            [self.TELL, "Yes, a towel! [riddle: done]"])
        waiting = [(at, text) for at, text in said if text in DONE_WAITING]
        self.assertEqual(len(waiting), 1)  # said once
        told_by = max(at for at, text in said if "Armo is listening" in text) + _Speaker.LINE_S
        self.assertAlmostEqual(waiting[0][0], told_by + GUESS_S + _Voice.MAKING_S, delta=1.0)
        # The sponge guess, with no name and after that, stayed on the Mac; the towel guess had the name.
        self.assertEqual(self.heard(), ["Armo, tell me a riddle.", "Armo, is it a towel?"])
        self.assertIsNone(self.riddles.open)

    def test_a_guess_right_after_rmo_says_it_stopped_still_needs_no_name(self):
        self.run_app(400, [(5, "Armo, tell me a riddle."), (140, "Oh! A towel!")],
                     [self.TELL, "Yes, a towel! [riddle: done]"])
        self.assertEqual(self.heard()[-1], "Oh! A towel!")

    def test_a_wrong_guess_starts_the_time_again(self):
        said = self.run_app(400, [(5, "Armo, tell me a riddle."), (100, "A sponge?"), (200, "A towel?")],
                            [self.TELL, "Nope, not a sponge!", "Yes, a towel! [riddle: done]"])
        self.assertFalse(set(DONE_WAITING) & {text for _, text in said})

    def test_a_nap_ends_the_guessing_without_a_word(self):
        said = self.run_app(400, [(5, "Armo, tell me a riddle."), (30, "Armo, go to sleep."), (60, "A towel?"),
                                  (300, "Armo, wake up."), (330, "A towel?")], [self.TELL])
        self.assertFalse(set(DONE_WAITING) & {text for _, text in said})
        self.assertEqual(self.heard(), ["Armo, tell me a riddle."])
        self.assertEqual(self.riddles.open.id, "1")  # still open, for a guess with RMO's name

    def test_not_you_ends_the_guessing(self):
        said = self.run_app(400, [(5, "Armo, tell me a riddle."), (30, "Armo, not you."), (60, "A towel?")], [self.TELL])
        self.assertFalse(set(DONE_WAITING) & {text for _, text in said})
        self.assertEqual(self.heard(), ["Armo, tell me a riddle."])


if __name__ == "__main__":
    unittest.main()
