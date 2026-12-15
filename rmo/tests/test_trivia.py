"""Checks for RMO's trivia that need no robot and no Claude: `.venv/bin/python -m unittest discover tests`.

  - the writer's reply is read whatever comes around its JSON, and a question with the words or the answer of an
    old one is dropped
  - a question asked is asked for good, across a restart; new wishes drop what was written for the old ones
  - [trivia: ...] is never spoken; the question is said by RMO's voice, not written by Claude, and marked so
  - the open question and its answer go with each message, and the system prompt never changes
  - RMO says that it is thinking up questions, asks the first one by itself when they are written, says once that
    it is still at it, and says when it couldn't
  - a question that was talked over is asked again without the announcement; a line that was over before RMO
    had asked its question isn't sent

The writer is a stand-in that numbers its questions; Claude is test_memory's stand-in, and the robot, the voice
and the ears are test_timers'.
"""

from __future__ import annotations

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
from rmo_chat import voices as voices_mod  # noqa: E402
from rmo_chat.app import DONE_WAITING, RMOChat  # noqa: E402
from rmo_chat.brain import ASKING_AGAIN, NO_QUESTIONS, QUESTIONS_READY, STILL_THINKING, THINKING_UP, Brain  # noqa: E402
from rmo_chat.gate import Gate  # noqa: E402
from rmo_chat.memory import Notes  # noqa: E402
from rmo_chat.riddles import Riddles  # noqa: E402
from rmo_chat.timers import Timers  # noqa: E402
from rmo_chat.trivia import FIRST_SET, SET, STILL_S, Question, Trivia, fresh, read_questions  # noqa: E402
from rmo_chat.voices import Heard  # noqa: E402


LETTERS = "abcdefghij"


class Reading(unittest.TestCase):
    def test_the_writers_reply(self):
        reply = ('I checked these [1] against two sources.\n```json\n[{"ask": "What is the ship\'s cat called?",'
                 ' "answer": "Jonesy.", "also": ["Jones", ""], "fact": "He survives."},'
                 ' {"ask": "No answer here?"}, "not a question",'
                 ' {"ask": "Which  year\\n was it?", "answer": "1979", "also": "none", "hint": "Before 1980."}]\n```')
        self.assertEqual(read_questions(reply), [
            Question("What is the ship's cat called?", "Jonesy", ("Jones",), "He survives."),
            Question("Which year was it?", "1979", hint="Before 1980."),
        ])
        self.assertTrue(read_questions(reply)[1].in_words().endswith('Answer: 1979. Hint, only when asked: "Before 1980."'))
        for nothing in ("", "Sorry, I couldn't.", "[", "[1, 2]", '{"ask": "A?", "answer": "b"}'):
            self.assertEqual(read_questions(nothing), [], nothing)

    def test_no_question_twice_in_words_or_in_answer(self):
        old = [Question("What is the ship's cat called?", "Jonesy", ("Jones",))]
        new = [
            Question("Which crew member is ginger and has four legs?", "Jones"),  # another way of saying the old answer
            Question("What is the ship's cat called?", "Jones"),  # the same words
            Question("Which animal does Ripley go back for, by name?", "jonesy."),  # the same answer
            Question("The Nostromo is a towing ship.", "true"),  # not a question
            Question("What kind of ship is the Nostromo, a towing ship?", "A towing ship"),  # gives its answer away
            Question("Who designed the creature?", "H. R. Giger"),
            Question("Which artist drew the creature?", "HR Giger"),  # the same answer as the one before
            Question("What year did the first film come out?", "1979"),
        ]
        self.assertEqual([q.answer for q in fresh(new, old)], ["H. R. Giger", "1979"])


class _Case(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = Path(self.dir.name) / "memory" / "trivia.json"
        self.clock = Clock()
        self.written: list[tuple] = []  # what the writer was asked for: topic, wishes, how many old ones, how many new
        self.sets: list[list[Question] | Exception] = []  # what it gives back next, if not its numbered questions
        self.pending: list = []  # sets being written, when the test holds the writer back
        self.hold = False
        self.trivia = self.start()

    def writer(self, topic, wishes, old, n):
        self.written.append((topic, wishes, len(old), n))
        if self.sets:
            if isinstance(out := self.sets.pop(0), Exception):
                raise out
            return out
        # Named by letters, set then place ("aa", "ab", ... then "ba"): the voice would read digits as words.
        names = [LETTERS[len(self.written) - 1] + LETTERS[i] for i in range(n)]
        return [Question(f"Question {name} about {topic}?", f"answer {name}", (f"also {name}",), f"Fact {name}.")
                for name in names]

    def start(self) -> Trivia:
        """RMO starting up: a new reader of the same file."""
        return Trivia(self.path, writer=self.writer, clock=self.clock,
                      spawn=lambda job: self.pending.append(job) if self.hold else job())

    def finish_writing(self) -> None:
        while self.pending:
            self.pending.pop(0)()


class Game(_Case):
    def test_a_first_set_is_small_and_the_next_follows_while_the_game_goes_on(self):
        self.trivia.play("the Aliens films", "hard")
        self.assertIsNone(self.trivia.next())  # nothing written yet
        self.assertEqual((self.trivia.waiting, self.trivia.news()), (True, "ready"))
        # A small set first, and a bigger one at once after it: the writer was shown what there was.
        self.assertEqual(self.written, [("the Aliens films", "hard", 0, FIRST_SET),
                                        ("the Aliens films", "hard", FIRST_SET, SET)])
        asked = [self.trivia.next().ask for _ in range(FIRST_SET + SET)]
        self.assertEqual(asked[:FIRST_SET], [f"Question a{LETTERS[i]} about the Aliens films?" for i in range(FIRST_SET)])
        self.assertEqual(len(set(asked)), FIRST_SET + SET)
        self.assertFalse(self.trivia.waiting)
        # And more again before those ran out.
        self.assertEqual(self.written[2][:2] + self.written[2][3:], ("the Aliens films", "hard", SET))
        self.assertIsNotNone(self.trivia.next())

    def test_asked_for_good_across_a_restart(self):
        self.trivia.play("The Aliens Films")
        self.trivia.next()
        first = self.trivia.next()
        again = self.start()
        self.assertEqual((again.game, again.open), (None, None))  # the game itself isn't kept
        again.play("the aliens films!")  # the same topic, however it is written
        self.assertEqual(list(again.topics), ["aliens films"])
        second = again.next()
        self.assertNotEqual(second, first)
        self.assertEqual([q.ask for q in again.topics["aliens films"].asked], [first.ask, second.ask])

    def test_new_wishes_drop_what_was_written_for_the_old_ones(self):
        self.hold = True
        self.trivia.play("Halo", "easy")
        self.assertIsNone(self.trivia.next())  # a set for "easy" is being written now
        self.assertEqual(len(self.pending), 1)
        self.trivia.play("Halo", "much harder")
        self.assertIsNone(self.trivia.next())  # people wait for the harder ones
        self.assertEqual(len(self.pending), 2)  # which are being written already, beside the easy set
        self.hold = False
        self.finish_writing()  # the easy set comes back and is dropped; the harder one is kept
        self.assertEqual([w[:2] for w in self.written[:2]], [("Halo", "easy"), ("Halo", "much harder")])
        self.assertEqual(self.trivia.news(), "ready")
        self.assertEqual(self.trivia.next().ask, "Question ba about Halo?")  # the second set's first
        ready = len(self.trivia.topics["halo"].ready)
        self.trivia.play("Halo", "Much harder.")  # said again in the same words: nothing is dropped
        self.assertEqual(len(self.trivia.topics["halo"].ready), ready)
        self.trivia.play("Halo", "about the music")
        self.assertEqual(self.trivia.topics["halo"].ready, [])

    def test_a_question_nobody_heard_is_ready_again(self):
        self.trivia.play("Halo", "easy")
        self.trivia.next()
        first = self.trivia.next()
        before = self.trivia.state()
        second = self.trivia.next()
        self.trivia.restore(before)
        self.assertEqual((self.trivia.open, self.trivia.topics["halo"].asked), (first, [first]))
        # And so are wishes nobody asked for: the easy questions are back, and the hard set is dropped when it comes.
        self.hold = True
        self.trivia.play("Halo", "hard")
        self.trivia.next()
        self.trivia.restore(before)
        self.finish_writing()
        topic = self.trivia.topics["halo"]
        self.assertEqual((topic.wishes, self.trivia.next()), ("easy", second))
        self.assertNotIn("hard", [w[1] for w in self.written[:-1]])  # no hard set was kept: the last one written is it
        self.assertTrue(all("Question a" in q.ask or "Question b" in q.ask for q in topic.ready))

    def test_another_topics_set_failing_says_nothing_about_this_game(self):
        self.hold = True
        self.trivia.play("Halo")
        self.trivia.next()  # a Halo set is being written
        self.trivia.play("Zelda")
        self.trivia.next()  # and now a Zelda set, which the players wait for
        self.sets = [[], [Question("Who is the princess?", "Zelda herself")]]
        self.pending.pop(0)()  # Halo comes back empty
        self.assertIsNone(self.trivia.news())
        self.finish_writing()
        self.assertEqual(self.trivia.news(), "ready")

    def test_when_the_writer_fails_or_repeats_itself(self):
        self.sets = [RuntimeError("no network")]
        self.trivia.play("Halo")
        with self.assertLogs("rmo.trivia", "ERROR"):
            self.assertIsNone(self.trivia.next())
        self.assertEqual(self.trivia.news(), "failed")
        self.trivia.gave_up()  # RMO said so
        self.assertIsNone(self.trivia.news())
        old = Question("Which ship is it?", "The Sulaco")
        self.sets = [[old]]
        self.assertIsNone(self.trivia.next())
        self.assertEqual(self.trivia.news(), "ready")
        self.assertEqual(self.trivia.next(), old)
        # Asked for more, the writer comes back with the old one in other words: dropped, and nothing is ready.
        self.trivia.topics["halo"].ready.clear()
        self.sets = [[Question("What is the name of the ship?", "sulaco")]]
        self.assertIsNone(self.trivia.next())
        self.assertEqual((self.trivia.news(), self.trivia.topics["halo"].asked), ("failed", [old]))

    def test_still_thinking_is_said_once(self):
        self.hold = True
        self.trivia.play("Halo")
        self.trivia.next()
        self.assertIsNone(self.trivia.news())
        self.clock.sleep(STILL_S)
        self.assertEqual(self.trivia.news(), "still")
        self.trivia.nudged()
        self.clock.sleep(STILL_S)
        self.assertIsNone(self.trivia.news())
        self.finish_writing()
        self.assertEqual(self.trivia.news(), "ready")

    def test_what_claude_is_told(self):
        self.assertEqual(self.trivia.listing(120), "No trivia game is on.")
        self.hold = True
        self.trivia.play("the Aliens films", "hard and obscure")
        self.trivia.next()
        text = self.trivia.listing(120)
        self.assertIn("by the names to use for them: the Aliens films.", text)
        self.assertIn("What the players asked for: hard and obscure.", text)
        self.assertIn("new ones are being thought up", text)
        self.finish_writing()
        self.trivia.next()
        text = self.trivia.listing(120)
        self.assertIn('Open trivia question, which your voice asked and nobody has answered yet: "Question aa about'
                      ' the Aliens films?" Answer: answer aa. Also right: also aa. To add once the answer is out:'
                      " Fact aa.", text)
        self.assertIn("in the 2 minutes after you speak reaches you without your name", text)
        self.trivia.answered()
        self.assertIn("No question is open.", self.trivia.listing(120))
        self.trivia.stop()
        self.assertTrue(self.trivia.listing(120).endswith("No trivia game is on."))


class Playing(_Case):
    """Claude's replies move the game (Claude is a stand-in that says what the test wrote)."""

    START = "Ooh, Aliens trivia, the hard kind! [trivia: the Aliens films | hard]"

    def setUp(self):
        super().setUp()
        self.claude = _Claude()
        patch = mock.patch.object(brain_mod.anthropic, "Anthropic", return_value=self.claude)
        patch.start()
        self.addCleanup(patch.stop)
        self.brain = Brain(Notes(Path(self.dir.name) / "notes.md"), Timers(Path(self.dir.name) / "timers.json"),
                           trivia=self.trivia)

    def turn(self, heard: str, reply: str, **kw) -> str:
        self.claude.replies.append(reply)
        return " ".join(line.text for line in self.brain.reply(heard, **kw))

    def sent(self) -> str:
        return self.claude.sent[-1]["messages"][-1]["content"]

    def ready(self) -> None:
        """A game on the Aliens films with questions written."""
        self.trivia.play("the Aliens films", "hard")
        self.trivia.next()
        self.trivia.stop()

    def test_the_voice_asks_the_question_and_claude_does_not_write_it(self):
        self.ready()
        said = self.turn("Armo, give us hard Aliens trivia.", self.START)
        self.assertEqual(said, "Ooh, Aliens trivia, the hard kind! Question aa about the Aliens films?")
        self.assertTrue(self.brain.guessing)
        # In the history the question is marked as the voice's own, after Claude's words and its tag.
        self.assertEqual(self.brain.history[-1]["content"], self.START
                         + ' [Your voice then said by itself: "Question aa about the Aliens films?"]')

    def test_with_nothing_written_it_says_that_it_is_thinking_and_asks_when_ready(self):
        self.hold = True
        said = self.turn("Armo, give us hard Aliens trivia.", self.START)
        self.assertIn(said.removeprefix("Ooh, Aliens trivia, the hard kind! "), THINKING_UP)
        self.assertFalse(self.brain.guessing or self.brain.has_trivia_news)
        self.assertIsNone(self.brain.trivia_news())
        self.finish_writing()
        self.assertTrue(self.brain.has_trivia_news)
        line = self.brain.trivia_news()
        self.assertTrue(line.endswith(" Question aa about the Aliens films?"))
        self.assertIn(line.removesuffix(" Question aa about the Aliens films?"), QUESTIONS_READY)
        self.assertTrue(self.brain.guessing)
        self.assertFalse(self.brain.has_trivia_news)
        self.assertEqual(self.brain.history[-1]["content"], line)  # Claude sees what its voice asked

    def test_the_open_question_goes_with_each_message_and_the_system_prompt_never_changes(self):
        self.ready()
        self.turn("Armo, hello.", "Hello, hello, my friend!")
        system = self.claude.sent[-1]["system"]
        self.assertIn("## TRIVIA", system[0]["text"])
        self.assertIn("No trivia game is on.", self.sent())
        self.turn("Armo, give us hard Aliens trivia.", self.START)
        self.turn("Is it the Sulaco?", "Nope, not the Sulaco!", named=False)
        self.assertIn("Answer: answer aa.", self.sent())
        self.assertEqual(self.claude.sent[-1]["system"], system)

    def test_answered_next_and_stop(self):
        self.ready()
        self.turn("Armo, give us hard Aliens trivia.", self.START)
        said = self.turn("Answer aa!", "Yes, that is right! Fact aa. Want the next one? [trivia: answered]", named=False)
        self.assertEqual(said, "Yes, that is right! Fact aa. Want the next one?")
        self.assertEqual((self.trivia.open, self.brain.guessing), (None, False))
        said = self.turn("Yes please.", "[trivia: next]", named=False)
        self.assertEqual(said, "Question ab about the Aliens films?")
        self.assertEqual(self.brain.history[-1]["content"],
                         '[trivia: next] [Your voice then said by itself: "Question ab about the Aliens films?"]')
        said = self.turn("Armo, we give up, and keep them coming.", "It was answer ab! [Trivia: Next]")
        self.assertEqual(said, "It was answer ab! Question ac about the Aliens films?")
        self.turn("Armo, that's enough trivia.", "Okay, that was fun! [trivia: stop]")
        self.assertEqual((self.trivia.game, self.trivia.open, self.brain.guessing), (None, None, False))
        self.assertEqual(self.turn("Armo, next.", "Hmm, next what? [trivia: next]"), "Hmm, next what?")  # no game on
        self.assertEqual(self.turn("Armo, trivia.", "About what? [trivia: | hard]"), "About what?")  # no topic
        self.assertIsNone(self.trivia.game)

    def test_only_a_lone_next_tag_can_advance_an_active_game_without_words(self):
        self.ready()
        self.assertEqual(self.turn("Next.", "[trivia: next]"), "")
        self.turn("Armo, give us trivia.", self.START)
        self.turn("Answer aa!", "Right! Want another? [trivia: answered]")
        self.assertEqual(self.turn("Yes.", "[trivia: next] [trivia: stop]"), "")
        question = "Question ab about the Aliens films?"
        self.assertEqual(self.turn("Yes.", "[Trivia: Next]"), question)
        self.brain.cut_short("Question ab")
        self.assertIsNone(self.trivia.open)
        self.assertEqual(self.turn("Go on.", "[trivia: next]"), question)

    def test_a_riddle_ends_the_trivia_game(self):
        self.brain = Brain(Notes(Path(self.dir.name) / "notes.md"), Timers(Path(self.dir.name) / "timers.json"),
                           trivia=self.trivia, riddles=Riddles(told=Path(self.dir.name) / "told.json"))
        self.hold = True
        self.turn("Armo, give us hard Aliens trivia.", self.START)  # waiting for questions
        self.turn("Armo, a riddle while we wait.", "Here is one! What gets wetter the more it dries? [riddle: 3]")
        self.finish_writing()
        self.assertFalse(self.brain.has_trivia_news)  # no trivia question in the middle of the riddle
        self.assertEqual((self.trivia.game, self.brain.riddles.open.id), (None, "3"))

    def test_an_offer_of_the_next_one_waits_for_the_answer(self):
        # Seen on the robot, 2026-12-08: "Want the next one?" and the next question in one breath.
        self.ready()
        self.turn("Armo, give us hard Aliens trivia.", self.START)
        said = self.turn("Answer aa!", "Yes, that is right! Fact aa. Want the next one? [trivia: next]", named=False)
        self.assertEqual(said, "Yes, that is right! Fact aa. Want the next one?")  # and no question after it
        self.assertEqual((self.trivia.open, len(self.trivia.topics["aliens films"].asked)), (None, 1))
        self.assertTrue(self.brain.history[-1]["content"].endswith("[trivia: answered]"))
        said = self.turn("Yes.", "Okay, here it comes! [trivia: next]", named=False)
        self.assertEqual(said, "Okay, here it comes! Question ab about the Aliens films?")

    def test_a_question_talked_over_before_its_end_is_not_asked_yet(self):
        # Seen on the robot, 2026-12-08: a question nobody heard was open, and RMO gave its answer away.
        self.ready()
        topic = self.trivia.topics["aliens films"]
        self.turn("Armo, give us hard Aliens trivia.", self.START)
        self.brain.cut_short("Ooh, Aliens trivia, the hard kind! Question aa about")
        self.assertEqual((self.trivia.open, topic.asked, self.brain.guessing), (None, [], False))
        self.assertNotIn("Open trivia question", self.trivia.listing(120))
        said = self.turn("Go on.", "Sorry! Here it is. [trivia: next]", named=False)
        self.assertEqual(said, "Sorry! Here it is. Question aa about the Aliens films?")  # the same one, whole
        self.brain.cut_short(said)  # talked over as its last word faded: it was heard
        self.assertEqual(self.trivia.open.ask, "Question aa about the Aliens films?")
        # The same when the voice asked it by itself.
        self.trivia.answered()
        self.hold = True
        self.turn("Armo, much harder ones.", "Ooh, harder it is! [trivia: the Aliens films | much harder]")
        self.finish_writing()
        first = self.brain.trivia_news()
        self.brain.trivia_cut_off()
        self.assertEqual((self.trivia.open, len(topic.asked)), (None, 1))
        again = self.brain.trivia_news()  # the same one, without the announcement
        self.assertIn(first.split(" Question ")[0], QUESTIONS_READY)
        self.assertIn(again.split(" Question ")[0], ASKING_AGAIN)
        self.assertEqual(again.split(" Question ")[1], first.split(" Question ")[1])

    def test_harder_means_new_questions_and_a_wait(self):
        self.ready()
        self.turn("Armo, give us hard Aliens trivia.", self.START)
        self.hold = True
        said = self.turn("Armo, much harder ones.", "Ooh, harder it is! [trivia: the Aliens films | much harder]")
        self.assertIn(said.removeprefix("Ooh, harder it is! "), THINKING_UP)
        self.finish_writing()
        self.assertIn(("the Aliens films", "much harder", 1, FIRST_SET), self.written)  # shown the one already asked
        self.assertIsNotNone(self.brain.trivia_news())

    def test_a_question_nobody_heard_or_that_was_not_for_rmo_is_not_used_up(self):
        self.ready()
        self.turn("Armo, give us hard Aliens trivia.", self.START)
        self.brain.cut_short("")  # someone talked over its first word
        self.assertEqual((self.trivia.game, self.trivia.open, self.trivia.topics["aliens films"].asked), (None, None, []))
        self.turn("Armo, give us hard Aliens trivia.", self.START)
        self.turn("Next question, Dad.", "Here it comes! [trivia: next]", named=False)
        self.brain.told_not_you("Armo, not you.")
        self.assertEqual(self.trivia.open.ask, "Question aa about the Aliens films?")  # the first is still open
        self.turn("Was that the cat?", "[quiet] [trivia: next]", named=False)
        self.assertEqual(self.trivia.open.ask, "Question aa about the Aliens films?")

    def test_who_answered(self):
        """An answer is told apart among the players, and when it has no name Claude is told to ask first."""
        self.enterContext(mock.patch.object(voices_mod, "KEEP_NAMES", True))  # off as shipped, since 2026-12-10
        ears = SimpleNamespace(asked=[], names=lambda: ["Kim", "Sam", "Jo"], heard=Heard("Sam", 0.5, 0.6))
        ears.hear = lambda audio, among=None: ears.asked.append(among) or ears.heard
        self.brain = Brain(Notes(Path(self.dir.name) / "notes.md"), Timers(Path(self.dir.name) / "timers.json"),
                           trivia=self.trivia, voices=ears)
        self.ready()
        self.turn("Armo, hello.", "Hello, my friend!", audio="sound")
        self.assertIsNone(ears.asked[-1])  # no question open: the ordinary rule
        self.assertNotIn("who said", self.sent())
        self.turn("Armo, give us hard Aliens trivia.", self.START, audio="sound")
        self.turn("Answer aa!", "Yes, Sam, that is right! [trivia: answered]", named=False, audio="sound")
        self.assertEqual(ears.asked[-1], ["Kim", "Sam", "Jo"])  # among everyone RMO knows, as nobody said who plays
        self.assertIn("This message is in Sam's voice.", self.sent())
        self.assertNotIn("ask who said it", self.sent())
        said = self.turn("Armo, only Jo and Sam are playing, Zed too.", "Okay! [players: Jo, sam and Zed] [trivia: next]",
                         audio="sound")
        self.assertEqual((said, self.trivia.players), ("Okay! Question ab about the Aliens films?", ["Jo", "Sam"]))
        ears.heard = Heard(None, 0.3, 0.6, among=("Jo", "Sam"))
        self.turn("Answer ab!", "Ooh, who said that one?", named=False, audio="sound")
        self.assertEqual(ears.asked[-1], ["Jo", "Sam"])
        self.assertIn("If it is an answer to the question, ask who said it, and say nothing yet about whether it is"
                      " right.", self.sent())
        self.assertIn("The players, as you were told: Jo, Sam.", self.sent())
        # A one-word answer the voice can't name, most like Sam and from where Sam's last line came from, is Sam's.
        ears.heard = Heard("Sam", 0.5, 0.6, among=("Jo", "Sam"))
        self.turn("Sam said it.", "Not quite, Sam. Try again!", named=False, audio="sound", ended=100.0, degrees=40.0)
        ears.heard = Heard(None, 0.3, 0.6, {"Kim": 0.0, "Sam": 0.3, "Jo": 0.1}, ("Jo", "Sam"))  # and most like Sam
        self.turn("Answer ab!", "Yes, Sam!", named=False, audio="sound", ended=115.0, degrees=42.0)
        self.assertIn("take it as Sam's voice.", self.sent())
        self.assertNotIn("ask who said it", self.sent())
        self.turn("Armo, only Jo is playing now.", "Okay, just Jo! [players: Jo]", audio="sound")
        self.turn("Answer ab!", "Yes, Jo!", named=False, audio="sound")
        self.assertIn("Jo is the only player, so an answer is Jo's.", self.sent())
        self.turn("Armo, everyone is playing again.", "Okay! [players: everyone]", audio="sound")
        self.assertEqual(self.trivia.players, [])

    def test_without_trivia_claude_is_told_nothing_about_it(self):
        self.brain = Brain(Notes(Path(self.dir.name) / "notes.md"), Timers(Path(self.dir.name) / "timers.json"))
        self.assertEqual(self.turn("Armo, trivia!", "Okay! [trivia: Halo]"), "Okay!")
        self.assertNotIn("TRIVIA", self.claude.sent[-1]["system"][0]["text"])
        self.assertNotIn("rivia", self.sent())
        self.assertFalse(self.brain.has_trivia_news)


class InTheApp(_Case):
    """The app's own loop with stand-ins for the robot, the voice, the ears and Claude; the writer takes as long
    as the test says. Times are seconds after RMO started."""

    START = "Ooh, Aliens trivia! [trivia: the Aliens films | hard]"

    def setUp(self):
        super().setUp()
        self.claude = _Claude()
        for patch in (
            mock.patch.object(brain_mod.anthropic, "Anthropic", return_value=self.claude),
            mock.patch.object(app_mod, "time", SimpleNamespace(monotonic=self.clock, sleep=self.clock.sleep)),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def run_app(self, until: float, lines: list[tuple], replies: list[str], writing_s: float = 35.0):
        """Run RMO for `until` seconds. Each set takes `writing_s` to write. Returns what RMO said aloud and when,
        the greeting left out."""
        self.claude.replies += replies
        speaker = _Speaker(self.clock)
        ears, voice = _Ears(self.clock, until), _Voice(self.clock, speaker)
        for line in lines:
            ears.says(*line)
        due: list[tuple[float, object]] = []
        self.trivia.spawn = lambda job: due.append((self.clock() + writing_s, job))
        news = self.trivia.news

        def news_once_written():
            while due and due[0][0] <= self.clock():
                due.pop(0)[1]()
            return news()

        self.trivia.news = news_once_written
        timers = Timers(Path(self.dir.name) / "timers.json", now=self.clock)
        self.brain = Brain(Notes(Path(self.dir.name) / "notes.md"), timers, trivia=self.trivia)
        app = RMOChat.__new__(RMOChat)
        app._converse(mock.MagicMock(), speaker, mock.MagicMock(), voice, ears, self.brain, Gate(), timers,
                      mock.MagicMock(), threading.Event())
        self.assertEqual(self.claude.replies, [])
        return speaker.played[1:]

    def heard(self) -> list[str]:
        return [request["messages"][-2]["content"] for request in self.claude.sent]

    def test_rmo_says_it_is_thinking_then_asks_by_itself_and_an_answer_needs_no_name(self):
        said = self.run_app(300, [(5, "Armo, give us hard Aliens trivia."), (110, "Is it answer aa?"),
                                  (200, "What's for dinner?")],
                            [self.START, "Yes, that is right! Fact aa. [trivia: answered]"])
        texts = [text for _, text in said]
        self.assertEqual(texts[0], "Ooh, Aliens trivia!")
        self.assertIn(texts[1], THINKING_UP)
        self.assertTrue(texts[2].endswith(" Question aa about the Aliens films?"))
        self.assertAlmostEqual(said[2][0], said[1][0] + 35 + _Voice.MAKING_S, delta=3)  # as soon as it was written
        # The answer came a minute after the question, without RMO's name; the dinner line stayed on the Mac.
        self.assertEqual(self.heard(), ["Armo, give us hard Aliens trivia.", "Is it answer aa?"])
        self.assertFalse((set(DONE_WAITING) | {STILL_THINKING}) & set(texts))

    def test_a_line_over_before_the_question_was_is_not_about_the_question(self):
        # "Yes, next one" is a late answer to RMO's offer, said while RMO was already asking the next
        # question, and not loud enough to stop it.
        said = self.run_app(200, [(5, "Armo, give us hard Aliens trivia."), (50, "Is it answer aa?"),
                                  (58, "Yes."), (60, "Yes, next one."), (80, "Is it answer ab?")],
                            [self.START, "Yes, that is right! Want the next one? [trivia: answered]",
                             "[trivia: next]", "Yes, right again! [trivia: answered]"])
        self.assertEqual(self.heard(), ["Armo, give us hard Aliens trivia.", "Is it answer aa?", "Yes.",
                                        "Is it answer ab?"])
        self.assertTrue(any(text.endswith("Question ab about the Aliens films?") for _, text in said), said)

    def test_it_says_once_that_it_is_still_thinking_when_the_writer_is_slow(self):
        said = self.run_app(300, [(5, "Armo, give us hard Aliens trivia.")], [self.START], writing_s=100)
        texts = [text for _, text in said]
        self.assertEqual(texts.count(STILL_THINKING), 1)
        self.assertLess(texts.index(STILL_THINKING), next(i for i, t in enumerate(texts) if "Question aa" in t))
        self.assertEqual(texts[-1] in DONE_WAITING, True)  # and nobody answered the question in two minutes

    def test_it_says_when_no_questions_could_be_written(self):
        self.sets = [RuntimeError("no network")]
        said = self.run_app(200, [(5, "Armo, give us hard Aliens trivia.")], [self.START])
        self.assertEqual([text for _, text in said][2:], [NO_QUESTIONS])

    def test_a_nap_ends_the_wait_and_no_question_comes_after_it(self):
        said = self.run_app(300, [(5, "Armo, give us hard Aliens trivia."), (20, "Armo, go to sleep."),
                                  (150, "Armo, wake up.")], [self.START])
        texts = [text for _, text in said]
        self.assertFalse(any("Question" in t for t in texts) or STILL_THINKING in texts, texts)
        self.assertTrue(self.trivia.topics["aliens films"].ready)  # written all the same, for the next game

if __name__ == "__main__":
    unittest.main()
