"""Checks for the name gate and nap phrases: `.venv/bin/python -m unittest discover tests`."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rmo_chat.gate import FOLLOW_UP_S, Gate, has_name, nap_command, not_you, only_name, same_words, thinking_sound  # noqa: E402


class Name(unittest.TestCase):
    def test_spellings_speech_to_text_uses(self):
        for line in ("Armo, what time is it?", "Hey Arno, tell me a joke.", "arlo can you dance", "What do you think, Arnold?",
                     "Harlow, look to your left.", "Ormo, hello!", "Anno, wake up.", "Reachy, what's the weather?", "Hey Reachy Mini."):
            self.assertTrue(has_name(line), line)

    def test_words_that_only_sound_like_it(self):
        for line in ("Are more people coming?", "Can you reach the top shelf?", "Everything is peachy.",
                     "We took the mini van.", "The army marched.", "Set an alarm for seven.", "I love harmony.",
                     "Mike, did you take the trash out?", "He wore armored boots."):
            self.assertFalse(has_name(line), line)

    def test_name_alone(self):
        for line in ("Armo?", "Hey, Armo.", "armo", "Okay Reachy!", "Arlo..."):
            self.assertTrue(only_name(line), line)
        for line in ("Armo, hello.", "Thanks Armo", "Hey.", ""):
            self.assertFalse(only_name(line), line)


class Nap(unittest.TestCase):
    def test_orders_to_sleep(self):
        for line in ("Armo, go to sleep.", "Go to sleep, Armo.", "Okay Arno, time for a nap.", "Armo, take a nap please.",
                     "Good night, Armo.", "Goodnight Arlo!", "Armo, can you go to sleep now?", "Reachy, nap time."):
            self.assertEqual(nap_command(line), "sleep", line)

    def test_orders_to_wake(self):
        for line in ("Armo, wake up.", "Wake up, Armo!", "Good morning, Armo.", "Arno, time to wake up.", "Hey Reachy, wake up."):
            self.assertEqual(nap_command(line), "wake", line)

    def test_needs_the_name(self):
        for line in ("Sarah, go to sleep.", "Go to sleep.", "Wake up!", "Good night, everyone.", "Time for a nap."):
            self.assertIsNone(nap_command(line), line)

    def test_talk_about_sleep_is_not_an_order(self):
        for line in ("Armo, did you sleep well?", "Armo, I need to go to sleep soon.", "Armo, when do you go to sleep?",
                     "Armo, what happens if I say good night?", "Armo, why did she wake up so early?",
                     "Armo, how do I wake up earlier?", "Armo, tell me a story about a sleepy bear.",
                     # A reminder about bedtime is for Claude, not an order to nap.
                     "Armo, remind me at ten to go to sleep.", "Armo, remind Sam at eight that it's time for bed.",
                     "Armo, set a timer for nap time, twenty minutes.", "Armo, set a reminder to wake up Sam at seven."):
            self.assertIsNone(nap_command(line), line)


class NotYou(unittest.TestCase):
    def test_telling_rmo_it_wasnt_for_it(self):
        for line in ("Armo, not you.", "Not you, Armo.", "No, I wasn't talking to you.", "Armo, I'm not talking to you.",
                     "We weren't talking to you, Arno.", "That was not for you.", "Never mind.", "Never mind, Armo.",
                     "Oh, nevermind.", "Armo, never mind.", "Not you."):
            self.assertTrue(not_you(line), line)

    def test_ordinary_lines(self):
        for line in ("Armo, never mind the weather, what time is it?", "Armo, what's the capital of France?",
                     "Are you talking to me?", "Armo, do you mind if I ask a question?", "And what about Italy?",
                     "Armo, were you talking to the cat?"):
            self.assertFalse(not_you(line), line)


class ThinkingAloud(unittest.TestCase):
    def test_sounds_that_ask_nothing(self):
        for line in ("Hmm.", "Mmm...", "Um", "Uh, um.", "Hm, hmm!", "Erm.", "Oh.", "Ahh.", "Ooh!", "Uhm…"):
            self.assertTrue(thinking_sound(line), line)

    def test_anything_with_a_word_in_it(self):
        # "Mm-hmm" and "uh-huh" are answers, "huh?" asks RMO to say it again, and a lone "m" is a letter.
        for line in ("Hmm, Saturn?", "Um, Armo?", "Mm-hmm.", "Uh-huh.", "Mhm.", "Huh?", "Yes.", "No.", "Oh no.",
                     "Thank you.", "M.", "Him.", "Ohm.", ""):
            self.assertFalse(thinking_sound(line), line)


class SaidTwice(unittest.TestCase):
    def test_the_same_words_however_they_were_written_down(self):
        for a, b in (("Who am I?", "Who am I?"), ("Who am I?", "who am i"), ("Armo, who am I?", "Who am I?"),
                     ("Armo, what's the time?", "Arno, whats the time"), ("Tell me a joke, Reachy Mini!", "Tell me a joke."),
                     ("Armo, Count to 3.", "Count to three."), ("What is 12 times 12?", "What is twelve times twelve?"),
                     ("Set a timer for 26 minutes.", "Set a timer for twenty-six minutes.")):
            self.assertTrue(same_words(a, b), (a, b))

    def test_any_other_word_makes_it_another_line(self):
        for a, b in (("Who am I?", "Who are you?"), ("That's good. Armo, who am I?", "Armo, who am I?"),
                     ("What is the time?", "What's the time?"), ("Armo, tell me a joke.", "Armo, tell me another joke."),
                     ("Count to 3.", "Count to four."), ("Armo?", "Hey Armo."), ("", "")):
            self.assertFalse(same_words(a, b), (a, b))


class Window(unittest.TestCase):
    def test_nothing_passes_before_rmo_has_spoken(self):
        self.assertIsNone(Gate().passes("What about tomorrow?", started=5.0))

    def test_name_always_passes(self):
        self.assertEqual(Gate().passes("Armo, what about tomorrow?", started=999.0), "name")

    def test_follow_up_passes_inside_the_window_only(self):
        gate = Gate()
        gate.spoke(100.0)
        self.assertEqual(gate.passes("What about tomorrow?", started=100.0 + FOLLOW_UP_S - 0.1), "follow-up")
        self.assertIsNone(gate.passes("What about tomorrow?", started=100.0 + FOLLOW_UP_S + 0.1))

    def test_window_counts_from_when_the_person_started(self):
        gate = Gate()
        gate.spoke(100.0)
        # A long question begun a second before the window closes is still a
        # follow-up, though it ends well after.
        self.assertEqual(gate.passes("And what about the rest of the week, do you know?", started=100.0 + FOLLOW_UP_S - 1),
                         "follow-up")

    def test_quiet_closes_the_window(self):
        gate = Gate()
        gate.spoke(100.0)
        gate.close()
        self.assertIsNone(gate.passes("Not yet, after dinner.", started=101.0))

    def test_talking_over_rmo_passes(self):
        self.assertEqual(Gate().passes("Stop, stop.", started=50.0, interrupted=True), "spoken over RMO")


if __name__ == "__main__":
    unittest.main()
