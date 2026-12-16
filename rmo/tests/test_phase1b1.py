"""Synthetic, offline regressions for the household follow-up and gesture review."""
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

import test_daily
import test_social
import test_timers
from rmo_chat import gate, motion, moves
from rmo_chat.voices import Heard

FLAGS = dict(RMO_SOCIAL="1", RMO_EXPRESSION="1", RMO_GENTLE_MOTION="1", RMO_PHASE_1B1="1")


class ConversationTests(test_daily._Case):
    say = test_social.Stream.say

    def setUp(self):
        super().setUp()
        self.enterContext(patch.dict(os.environ, FLAGS))
        self.claude = test_daily._Claude()
        self.enterContext(patch.object(test_daily.brain_mod.anthropic, "Anthropic", return_value=self.claude))
        self.heard = Heard("Sam", .9, 2)
        self.seen = ["Sam"]
        self.eyes = SimpleNamespace(frame=lambda: "mock")
        self.now = 500.
        self.s = test_social.Social(clock=lambda: self.now)
        self.brain = test_daily.Brain(
            test_daily.Notes(self.path.with_name("notes.md")),
            test_daily.Timers(self.path.with_name("timers.json")),
            voices=SimpleNamespace(names=lambda: ["Sam", "Kai"], hear=lambda _: self.heard),
            faces=SimpleNamespace(names=lambda: ["Sam", "Kai"], see=lambda _: [
                SimpleNamespace(name=n, where="ahead", score=.93) for n in self.seen]),
            social=self.s, tags=["yes", "no", "look up"])
        self.c = self.brain.conversation

    def prompt(self):
        return str(self.claude.sent[-1]["messages"])

    def test_voice_face_either_both_and_neither(self):
        for voice, face, same in [("Sam", None, True), (None, "Sam", True), ("Sam", "Sam", True),
                                  (None, None, False), ("Kai", "Kai", False), ("Sam", "Kai", True)]:
            with self.subTest(voice=voice, face=face):
                self.heard, self.seen = Heard("Sam", .93, 3), ["Sam"]
                self.say("Armo, secret canary.", "I would be an explorer.")
                self.heard, self.seen = Heard(voice, .8, 2), [face]
                self.say("Where would you go?", "To the moon!", named=False)
                self.assertEqual(self.c.same, same)
                self.assertIn("exploring", self.prompt())
                self.assertIn("directed to you", self.prompt())
                self.assertEqual("secret canary" in self.prompt(), voice == face == "Sam")

    def test_directed_matrix(self):
        for voice, face in [("Sam", "Sam"), (None, "Sam"), ("Sam", None), (None, None),
                            ("Kai", "Sam"), ("Kai", "Kai")]:
            for line in ("Why?", "And tomorrow?", "Who told you that?", "How so?", "Does it work?",
                         "What do you want to be?", "Can I help?", "What if you tried again?"):
                with self.subTest(voice=voice, face=face, line=line):
                    self.heard, self.seen = Heard("Sam", .9, 2), ["Sam"]
                    self.say("Armo, confidential canary.", "I might explore the moon.")
                    self.s.feel("happy")
                    self.heard, self.seen = Heard(voice, .7, 2), [face]
                    self.claude.replies.extend(["[quiet]", "[quiet]"])
                    result = self.say(line, named=False)
                    self.assertTrue(result and result[0].text)
                    self.assertEqual(self.claude.replies, [])
                    self.assertEqual(self.s.affect() != (0., 0.), "Sam" in (voice, face))
                    self.assertEqual("confidential canary" in self.prompt(), voice == face == "Sam")
                    self.now += 3

    def test_cancel_before_retry(self):
        self.claude.replies.append("[quiet]")
        self.assertFalse(self.say("What do you think?", named=False, stopping=lambda: bool(self.claude.sent)))
        self.assertEqual(len(self.claude.sent), 1)

    def test_short_voice_with_guest(self):
        self.say("Armo, secret canary.", "I want to explore.")
        self.heard, self.seen = Heard("Sam", .7, .2, kept=True), ["Sam", None]
        self.say("How?", "Maybe on wheels!", named=False)
        self.assertFalse(self.c.same or self.s.person)
        self.assertNotIn("secret canary", self.prompt())

    def test_imaginary_friend(self):
        self.say("Armo, do you play?", "I chat with the lamp. Her name is Nova, my friend.")
        self.seen, self.heard = [None], Heard(None, .2, .9)
        lines = self.say("Is Nova a boy or a girl?", "[quiet]", named=False)
        self.assertIn("Nova is the lamp (her)", self.prompt())
        self.assertIn("She's", lines[0].text)
        self.now += 500
        self.say("Armo, what is the time?", "It's noon.")
        self.assertNotIn("Nova", self.prompt())
        self.say("Armo, tell me about Nova.", "She glows!")
        self.assertIn("Nova is the lamp", self.prompt())

    def test_answer_to_question_without_recognition(self):
        self.say("Armo, nod please.", "[yes] Did my head move?")
        self.seen, self.heard = [], Heard(None, .1, 1)
        self.assertTrue(self.say("It did not move.", "[quiet]", named=False))
        self.assertIn("just asked a question", self.prompt())

    def test_single_retry_no_tools_no_actions(self):
        self.say("Armo, look up.", "I will try.")
        self.seen, self.heard = [], Heard(None, .1, 1)
        self.claude.replies.extend(["[quiet]", "My neck can tilt. [timer: 20 | test]"])
        result = self.say("How does that work?", named=False)
        self.assertIn("tilt", result[0].text)
        self.assertFalse(self.brain.timers.items or self.claude.sent[-1]["tools"])
        self.assertEqual(len(self.claude.sent), 3)

    def test_double_abstention_and_silent_boundaries(self):
        self.claude.replies.extend(["[quiet]", "[quiet]"])
        self.assertTrue(self.say("What do you want to be?", named=False))
        self.assertFalse(self.say("Armo, quiet please."))
        self.assertFalse(self.say("Armo, play trivia."))
        self.assertEqual(len(self.claude.sent), 2)

    def test_interruption_repeat_only(self):
        self.say("Armo, say something.", "[yes] A small purple cloud.")
        self.brain.cut_short("A small")
        self.assertNotIn("purple", str(self.brain.history))
        repeated = self.say("What did you just say?", named=False)
        self.assertEqual(repeated[0].text, "A small purple cloud.")
        self.assertIsNone(repeated[0].move)
        self.assertEqual(len(self.claude.sent), 1)

    def test_declined_repeat_never_replays(self):
        self.say("Armo, say something.", "A small purple cloud.")
        self.brain.cut_short("")
        out = self.say("Don't repeat that.", "I won't.", named=False)
        self.assertNotIn("purple", str(out))
        self.assertIsNone(self.c.pending)

    def test_new_topic_with_one_signal(self):
        self.say("Armo, favorite color?", "My favorite color is orange.")
        self.seen = []
        self.say("Why?", "It reminds me of sunsets.", named=False)
        self.assertIn("favorite color as orange", self.prompt())
        self.assertIsNone(self.s.person)

    def test_private_interruption_unavailable(self):
        for mode in ("changed", "unknown", "expired", "quiet"):
            self.s.restrictions.clear()
            self.heard, self.seen = Heard("Sam", .9, 3), ["Sam"]
            self.say("Armo, remind me.", "Private canary.")
            self.brain.cut_short("")
            if mode == "expired":
                self.now += 51
            elif mode == "quiet":
                self.say("Armo, quiet.")
                self.s.restrictions.clear()
            else:
                self.seen = ["Kai"] if mode == "changed" else []
            self.say("Armo, say that again.", "Which topic?")
            self.assertNotIn("Private canary", self.prompt())

    def test_diagnostic_and_move_claim(self):
        lines = self.say("Armo, nod.", "[yes] Armo is nodding now. My head motors may be stuck.")
        self.assertEqual(lines[0].move, "yes")
        self.assertNotIn("stuck", str(lines))
        self.assertNotIn("is nodding", str(self.brain.history))

    def test_application_and_nap_clocks(self):
        self.now += 127
        self.assertIn("two minute", self.say("Armo, how long have you been awake?")[0].text)
        self.assertIn("app started", self.say("Who woke you up?", named=False)[0].text)
        self.c.wake()
        self.assertIn("less than", self.say("How long have you been awake?", named=False)[0].text)
        self.assertIn("wake-up request", self.say("Who told you to wake up?", named=False)[0].text)
        self.assertFalse(self.claude.sent)

    def test_explicit_motion_and_negation(self):
        self.c.can_demo = True
        for request, tag in [("Can you move your head up and down?", "yes"),
                             ("Show me shaking.", "no"), ("Armo, look up.", "look up")]:
            self.assertEqual(self.say(request)[0].move, tag)
        self.assertFalse(self.claude.sent)
        for phrase in ("Don't nod.", "Look up the weather.", "Can you teach me to nod?"):
            self.assertIsNone(self.c.demonstration(phrase))

    def test_character_pronoun(self):
        self.say("Armo, make up a story.", "I have a toy called Pip.")
        self.seen, self.heard = [], Heard(None, .1, 1)
        self.say("Does he like rain?", "Yes, he does.", named=False)
        self.assertIn("Pip is the toy", self.prompt())

    def test_known_speaker_can_still_address_someone_else(self):
        for line in ("I left the groceries in the car.", "Sam, pass the remote.",
                     "Kai, can you pass the remote?", "Can you help, Kai?", "Dad, where did the dog go?"):
            with self.subTest(line=line):
                self.say("Armo, how are you?", "Everything is great.")
                self.assertFalse(self.say(line, "[quiet]", named=False))
                self.assertTrue(self.c.same)
                self.assertFalse(self.c.direct)
        self.assertTrue(self.say("Can you nod?", "I will try.", named=False))
        self.assertTrue(self.c.direct)

    def test_no_false_prompt_after_reset(self):
        self.say("Armo, a question.", "What about dancing?")
        self.brain.told_not_you("Armo, not you.")
        self.assertFalse(self.c.question or self.c.topics)
        self.assertFalse(self.say("Dad, what's next?", "[quiet]", named=False))


@patch.dict(os.environ, FLAGS)
class App(test_timers._App):
    household = True

    def test_open_late_and_expired(self):
        played = self.run_app(55, [(4, "Armo, wave."), (21, "Did you hear me?"), (51, "Did you hear me?")],
                              ["I will try.", "Yes I did."])
        self.assertEqual(len(played), 2)

    def test_background(self):
        self.run_app(30, [(4, "I need more ammo."), (12, "Heavy armor.")], [],
                     began_with_name=("Heavy armor.",))
        for text in ("Get more ammo", "I have armor.", "armour", "Ammo?"):
            self.assertFalse(gate.has_name(text))
        for text in ("Hey Ammo!", "Ammo, can you hear me?", "Armo, what is armor?"):
            self.assertTrue(gate.has_name(text))


@patch.dict(os.environ, FLAGS)
class Gestures(unittest.TestCase):
    def test_pose_reporting(self):
        pose = np.eye(4)
        mini = SimpleNamespace(get_current_head_pose=lambda: pose)
        body = motion.Motion(mini, moves.Moves({}), face_voices=False, follow_faces=False)
        body.play("look up", at=10.)
        for t in [10., 11., 11.2, 13.]:
            target, _ = body._want(t)
            body._observe(t)
            if target:
                pose = target[0]
        self.assertIn("look up", body._feedback[1])
        self.assertIn("15.4", body._feedback[2])
        self.assertIsNone(body._sample)

    def test_no_feedback_or_spurious_success(self):
        body = motion.Motion(None, moves.Moves({}), face_voices=False, follow_faces=False)
        body.play("look left", at=10.)
        body._want(10.)
        body._observe(10.)
        self.assertIn("unavailable", body._feedback[2])

    def test_demo_axes(self):
        for label, axis in [("yes1", 1), ("understanding2", 1), ("no1", 2), ("no_excited1", 2)]:
            move = object.__new__(moves._Recording)
            move._last, move.name = 3., label
            angles = [motion.Rotation.from_matrix(moves.demonstration(move, t)[:3,:3]).as_euler("xyz", degrees=True)
                      for t in (0., 1., 2., 3.)]
            self.assertGreater(np.ptp(angles, axis=0)[axis], 20)
            np.testing.assert_allclose(angles[0], angles[-1], atol=1e-9)
