"""Offline app, streamed response and session checks. Only temporary stores."""
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch, Mock

from test_timers import _App
import test_thinking_sounds
import test_memory
import test_daily
from rmo_chat.app import ANNOUNCEMENTS
from rmo_chat.trivia import Trivia, Question
from rmo_chat.riddles import Riddles
from rmo_chat.diary import Days
from test_daily import ASK
from rmo_chat.social import Social, intent
from rmo_chat.voices import Heard


class Policy(unittest.TestCase):
    def test_commands(self):
        for phrase in ("quiet please", "be quiet", "please sit with me quietly", "I need some quiet",
                       "could you just keep me company quietly?", "I just need a little quiet",
                       "I need you to stay quiet", "Can I have some quiet?", "sit quietly with me",
                       "stop asking questions", "keep me company without talking", "don't talk", "shhh", "stop talking"):
            self.assertEqual(intent("Hey Armo, " + phrase), "quiet", phrase)
        for phrase in ("why is it quiet?", "don't stop", "tell me about silence", "cancel my timer",
                       "don't start the game", "remind me to be quiet", "I'm not busy"):
            self.assertEqual(intent("Armo, " + phrase), "answer", phrase)

    def test_separate_owners(self):
        s = Social()
        for person in ("Sam", "Kim"):
            s.turn("Armo, quiet", person, True)
        for person, alone in (("Kim", True), ("Sam", False), (None, True)):
            s.turn("Armo, you can talk again", person, alone)
            self.assertTrue(s.quiet and s.silent)
        s.nap()
        s.wake()
        self.assertTrue(s.quiet)
        s.turn("Armo, you can talk again", "Sam", True)
        self.assertFalse(s.restrained or s.optional)

    def test_owner_specific_decline_and_explicit_resume(self):
        s = Social()
        s.turn("No thanks", "Sam", True)
        s.turn("Armo, let's play", "Kim", True)
        self.assertFalse(s.restrained)
        self.assertIn("Sam", s.restrictions)
        s.turn("Armo, I'm back", "Sam", True)
        self.assertTrue(s.restrained)
        s.turn("Armo, I'm back, let's play again", "Sam", True)
        self.assertFalse(s.restrained)
        s.turn("Quiet", "Sam", True)
        for words in ("continue", "start", "not yet", "don't start the game"):
            s.turn(words, "Sam", True)
            self.assertTrue(s.restrained)
            self.assertFalse(s.requested_activity)

    def test_anonymous_decline_blocks_optional_but_not_requested_games(self):
        s = Social()
        s.turn("No thanks")
        s.turn("Armo, play a game", "Kim", True)
        self.assertFalse(s.optional or s.restrained)
        self.assertTrue(s.requested_activity)

    def test_invitation_expires(self):
        now = 1
        s = Social(lambda: now)
        s.offered("Would you like a riddle?")
        self.assertTrue(s.invited)
        now += 20
        self.assertFalse(s.invited)

    def test_unknown_does_not_grant_permission(self):
        s = Social()
        s.turn("Armo, quiet", "Sam", False)
        for who in ("Sam", "Kim", None):
            s.turn("Armo, let's play again", who, True)
            self.assertFalse(s.optional)
            self.assertTrue(s.quiet)
        self.assertFalse(Social().restrained)

    def test_decay_blend_and_interrupt(self):
        now = 0
        s = Social(lambda: now)
        s.turn("Armo, hello", "Kim", True)
        s.feel("excited")
        first = s.affect()
        now = 5
        s.turn("We won!", "Kim", True)
        self.assertTrue(0 < s.affect()[0] < first[0])
        s.feel("love")
        self.assertGreater(s.affect()[1], first[1])
        self.assertIn("warm", s.guidance())
        s.interrupt()
        self.assertEqual(s.affect(), (0, 0))
        s.feel("sad")
        now += 61
        self.assertEqual(s.affect(), (0, 0))
        s.feel("happy")
        s.turn("New question", "Sam", True)
        self.assertEqual(s.affect(), (0, 0))

    def test_off_by_default(self):
        with patch.dict(os.environ, {"RMO_EXPRESSION": "1", "RMO_SOCIAL": "true"}):
            self.assertIsNone(Social.configured())
        with patch.dict(os.environ, {"RMO_EXPRESSION": "0", "RMO_SOCIAL": "1"}):
            s = Social.configured()
            s.feel("excited")
            self.assertEqual(s.affect(), (0, 0))


class Stream(test_daily._Case):
    # Use only the existing harness, not its baseline assertions.
    def setUp(self):
        super().setUp()
        self.claude = test_daily._Claude()
        self.enterContext(patch.object(test_daily.brain_mod.anthropic, "Anthropic", return_value=self.claude))
        self.heard = Heard("Sam", .9, 2)
        voices = SimpleNamespace(names=lambda: ["Sam", "Kim"], hear=lambda audio: self.heard)
        self.brain = test_daily.Brain(test_daily.Notes(self.path.with_name("notes.md")),
                                      test_daily.Timers(self.path.with_name("timers.json")),
                                      voices=voices, daily=self.start())
        self.s = self.brain.social = Social()
        self.brain.tags = frozenset(["excited", "dance along"])
        self.brain.sounds = frozenset(["bell"])
        self.seen = ["Sam"]
        self.brain.faces = SimpleNamespace(names=lambda: ["Sam", "Kim"], see=lambda _: [
            SimpleNamespace(name=n, where="ahead", score=.9) for n in self.seen])
        self.eyes = SimpleNamespace(frame=lambda: "mock")

    def say(self, text, response=None, **kw):
        if response is not None:
            self.claude.replies.append(response)
        return list(self.brain.reply(text, audio="sound", eyes=self.eyes, **kw))

    def test_boundary_and_resume(self):
        self.assertFalse(self.say("Armo, be quiet."))
        self.assertFalse(self.claude.sent or self.brain.history)
        out = self.say("Armo, how many?", "[excited] There are seven. [sound: bell] Want trivia? [self: hot]")
        self.assertEqual([(l.text, l.move, l.sound) for l in out], [("There are seven.", None, None)])
        self.assertEqual(self.brain.daily.question("Sam"), ASK)
        self.say("Armo, you can talk again.", "I'm right here.")
        self.assertEqual(self.say("Armo, how many?", "There are seven.")[-1].text, ASK)

    def test_speaker_change_guest_and_kept_voice(self):
        self.say("Armo, secret jelly", "That sounds good.")
        self.seen = ["Kim"]
        self.heard = Heard("Kim", .9, 2)
        self.say("Armo, hello", "Hello over there.")
        self.assertNotIn("secret jelly", str(self.claude.sent[-1]["messages"]))
        self.assertFalse(self.s.optional)
        self.seen = ["Sam", None]
        self.heard = Heard("Sam", .9, 2)
        self.brain.daily.unask()
        self.say("Armo, hi", "Hello to you.")
        self.assertIsNone(self.s.person)
        self.seen = ["Sam"]
        self.heard = Heard("Sam", .9, 2, kept=True)
        self.say("Armo, hello", "Hello to you.")
        self.assertIsNone(self.s.person)
        self.assertEqual(self.brain.daily.question("Sam"), ASK)

    def test_decline_or_depart(self):
        for words, why in (("No thanks", "decline"), ("I'm leaving", "depart")):
            self.assertFalse(self.say(words))
            self.assertEqual(self.s.reason, why)
            out = self.say("Armo, I'm back.", "Hello again, Sam! Want to play? [trivia: cats]")
            self.assertEqual([l.text for l in out], ["Hello again, Sam!"])
            self.assertNotIn("trivia", self.brain.history[-1]["content"])

    def test_invitation_refused_locally(self):
        self.say("Armo, any ideas?", "Would you like a riddle?")
        self.assertFalse(self.say("No."))
        self.assertEqual(self.s.reason, "decline")
        self.assertEqual(len(self.claude.sent), 1)

    def test_quiet_not_reopened_by_greeting_or_sound(self):
        self.say("Armo, quiet")
        for text in ("Armo, hi!", "Armo, I'm back.", "Armo, play a game.", "Armo, the doorbell rang."):
            self.assertFalse(self.say(text))
        self.assertFalse(self.claude.sent)
        self.say("Armo, set a timer for one minute.", "One minute from now. [timer: 60 | tea]")
        self.assertTrue(self.brain.timers.due(70))
        self.assertTrue(self.s.quiet)

    def test_accepted_invitation_and_quiet_cancel(self):
        bank = self.brain.riddles = Riddles(told=self.path.with_name("told.json"))
        self.say("Armo, any ideas?", "Would you like a riddle?")
        riddle = next(iter(bank.bank.values()))
        self.say("Yes, I would love that!", f"{riddle.ask} [riddle: {riddle.id}]")
        self.assertTrue(self.brain.guessing)
        self.assertEqual(self.brain.daily.question("Sam"), ASK)
        self.brain.boundary("Armo, quiet please", "mock", self.eyes)
        self.assertFalse(self.brain.guessing)
        self.assertTrue(self.s.quiet)

    def test_same_topic_never_replays_private_cache(self):
        game = self.brain.trivia = Trivia(self.path.with_name("topics.json"), writer=Mock())
        self.say("Armo, hello", "Good morning, Sam.")
        game.play("science", "secret wish")
        game.topics[game.game].ready.append(Question("Private question?", "yes"))
        self.seen, self.heard = ["Kim"], Heard("Kim", .9, 2)
        with patch.object(game, "_write") as write:
            out = self.say("Armo, play science trivia", "Okay. [trivia: science]")
            self.assertNotIn("Private question", str(out))
            write.assert_not_called()

    def test_emotional_turn_defers_daily(self):
        self.say("Armo, I won!", "[excited] What a race!")
        self.assertEqual(self.brain.daily.question("Sam"), ASK)

    def test_game_state_and_storage_do_not_cross_speakers(self):
        writer = Mock(side_effect=AssertionError("writer should not start"))
        game = self.brain.trivia = Trivia(self.path.with_name("trivia.json"), writer=writer)
        self.say("Armo, hello", "Hello there, Sam.")
        game.play("secret penguins")
        game.waiting = True
        game.players = ["Sam"]
        self.brain.boundary("I'm leaving", "sound", self.eyes)
        self.assertFalse(game.waiting)
        self.assertTrue(game.game)
        self.seen, self.heard = ["Kim"], Heard("Kim", .9, 2)
        self.say("Armo, what is a game?", "You follow rules. [trivia: next] [learn voice: Kim] [remember: risky]")
        self.assertIsNone(game.game)
        self.assertFalse(game.players or self.brain.learning_voice or self.brain.notes.load())
        self.assertNotIn("secret penguins", str(self.claude.sent[-1]["messages"]))
        writer.assert_not_called()

    def test_interrupt_before_evaluation_and_after_playback(self):
        self.brain.days = Days(self.path.parent / "days")
        self.say("Armo, hello", "Good morning, Sam.")
        self.say("Armo, hidden message", interrupted=lambda: True)
        self.brain.announced("tea", "secret alarm")
        self.say("Armo, story", "This is a long story.")
        self.brain.cut_short("This is a")
        self.say("Armo, what?", "The story stopped.")
        for source in (self.claude.sent[-1]["messages"], self.brain.days.recent(10)):
            for secret in ("hidden message", "secret alarm", "This is a"):
                self.assertNotIn(secret, str(source))
        self.assertIn("hearing unknown", str(self.brain.history))

    def test_search_filler_cannot_displace_answer(self):
        class Search(test_memory._Stream):
            def __iter__(self):
                yield Mock(type="content_block_start", content_block=Mock(type="server_tool_use"))
                yield from super().__iter__()

        self.say("Armo, quiet.")
        self.claude.beta.messages.stream = lambda **kw: Search("The store closes at six. Want directions?")
        self.assertEqual([l.text for l in self.say("Armo, when does it close?")], ["The store closes at six."])

    def test_private_sources(self):
        self.brain.notes.add("secret marmalade")
        self.brain.diary = self.brain.messages = Mock()
        self.brain.diary.listing.return_value = "secret marmalade"
        self.say("Armo, hello", "Good morning, Sam.")
        self.assertNotIn("secret marmalade", str(self.claude.sent[-1]["messages"]))
        self.brain.diary.listing.assert_not_called()


@patch.dict(os.environ, {"RMO_SOCIAL": "1", "RMO_EXPRESSION": "1"})
class Loop(_App):
    household = True

    def test_requested_timer_does_not_open_quiet_gate(self):
        played = self.run_app(50, [(4, "Armo, set a timer."), (11, "Armo, quiet please."), (30, "Let's play."),
                          (36, "Armo, how many?")],
                     ["Okay, twenty seconds! [timer: 20 | egg]", "There are six. Want a game?"])
        self.assertEqual([l for l, _ in self.voice.waited_on],
                         ["Okay, twenty seconds!", "There are six."])
        self.assertIn("egg timer", played[1][1])
        self.assertAlmostEqual(played[1][0], 25.1, delta=.2)
        self.motion.restrained.assert_called_with(True)
        self.assertEqual(len(self.claude.sent), 2)

    def test_quiet_interrupts_playback_and_no_new_request(self):
        harness = test_thinking_sounds.SpokenOver
        harness.rmo(self, [harness.ASKED, (9.2, "Armo, quiet.", 1.3, True),
                           (17, "Any more potatoes?")], [harness.COUNT], over=(9.5,))
        self.assertEqual(len(self.claude.sent), 1)
        self.assertTrue(self.brain.social.quiet)
        self.motion.cancel.assert_called()
        self.assertNotIn("three potatoes", str(self.brain.history))

    def assert_only_startup(self):
        self.assertFalse(self.voice.waited_on)
        self.assertEqual(len(self.voice.made), 1)
        self.assertIn(self.voice.made[0], ANNOUNCEMENTS)
        self.assertFalse(self.claude.sent)

    def test_announcement_does_not_invite_unaddressed_speech(self):
        self.run_app(15, [(4, "What time is it?")], [])
        self.assert_only_startup()

    def test_combined_quiet_and_nap(self):
        self.run_app(35, [(4, "Armo, be quiet and go to sleep."), (21, "Armo, wake up.")], [])
        self.assertEqual(self.ears.head_starts, [True, False, True])
        self.assert_only_startup()

    def test_silent_nap_wake_after_announcement(self):
        self.run_app(42, [(3, "Armo, quiet."), (10, "Armo, go to sleep."), (20, "Armo, wake up."),
                          (25, "Hello there!")], [])
        self.assertEqual(self.ears.head_starts, [True, False, True])
        self.assert_only_startup()
