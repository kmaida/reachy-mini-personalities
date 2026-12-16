"""Checks for RMO's sounds that need no robot, no model and no Claude: `.venv/bin/python -m unittest discover tests`.

  - [sound: ...] in a reply becomes a line of its own, in its place among the sentences, and is never spoken
  - a name RMO has no clip for is dropped, and the sentence around it is said as if the tag weren't there
  - a clip is made ready the same way whatever it was: one channel, the voice's rate, no rumble, no silence at
    its ends, about as loud as the voice
  - every sound make_sounds.py lists has its clip in sounds/
  - in the app's own loop, with stand-ins for the robot: the clip is queued between the sentences around it, the
    voice is never asked to say the tag, and Claude sees its tag in the history
  - RMO's own beeps play by themselves: a ding before a due timer, power down after the nap line, power up
    before the wake line, and each has its clip in sounds/
  - a sound that had started when someone talked over RMO stays in the history: RMO knows it played it
"""

from __future__ import annotations

import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np
import soundfile

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_memory import _Claude  # noqa: E402
from test_timers import Clock, _Ears, _Speaker, _Voice, clip  # noqa: E402

import make_sounds  # noqa: E402
from rmo_chat import app as app_mod  # noqa: E402
from rmo_chat import brain as brain_mod  # noqa: E402
from rmo_chat.app import DUE_SOUND, NAP_LINES, NAP_SOUND, WAKE_LINES, WAKE_SOUND, RMOChat, Said, heard_before  # noqa: E402
from rmo_chat.brain import Brain, Line, _Lines, system_prompt  # noqa: E402
from rmo_chat.gate import Gate  # noqa: E402
from rmo_chat.memory import Notes  # noqa: E402
from rmo_chat.sounds import MAX_S, PEAK, SAMPLE_RATE, VOICE_RMS, load, loudness, ready  # noqa: E402
from rmo_chat.timers import Timers  # noqa: E402

HAS = frozenset({"cow", "pig", "fanfare", "car horn"})


def lines_of(reply: str, chunk: int = 3) -> list[Line]:
    """Feed a reply the way it streams in, a few characters at a time."""
    lines, out = _Lines(frozenset({"dance", "laugh"}), HAS), []
    for i in range(0, len(reply), chunk):
        out += lines.feed(reply[i:i + chunk])
    return out + lines.flush()


def sound(name: str, move: str | None = None) -> Line:
    return Line("", move, name)


class Tags(unittest.TestCase):
    def test_a_sound_plays_where_its_tag_stands(self):
        replies = {
            "Armo knows that one! [sound: cow] That is what a cow says.":
                [Line("Armo knows that one!"), sound("cow"), Line("That is what a cow says.")],
            "[sound: cow] What animal was that one?": [sound("cow"), Line("What animal was that one?")],
            "Here comes the cow sound! [sound: cow]": [Line("Here comes the cow sound!"), sound("cow")],
            "[Sound:  Car_Horn ]": [sound("car horn")],
            "First the cow. [sound: cow] And now the pig. [sound: pig] Armo loves farms!":
                [Line("First the cow."), sound("cow"), Line("And now the pig."), sound("pig"), Line("Armo loves farms!")],
            # What was written before it is said first: half a sentence, or a line too short to say alone.
            "A cow goes [sound: cow] and a pig goes [sound: pig] on the farm.":
                [Line("A cow goes"), sound("cow"), Line("and a pig goes"), sound("pig"), Line("on the farm.")],
            "Listen! [sound: cow] That was a cow.": [Line("Listen!"), sound("cow"), Line("That was a cow.")],
            # The full stop left behind is nothing to say.
            "A cow goes [sound: cow]. What animal is next?": [Line("A cow goes"), sound("cow"), Line("What animal is next?")],
            "Armo thinks a cow goes [sound: cow]!": [Line("Armo thinks a cow goes"), sound("cow")],
        }
        for reply, lines in replies.items():
            for chunk in (1, 3, len(reply)):  # however it arrives
                with self.subTest(reply=reply, chunk=chunk):
                    self.assertEqual(lines_of(reply, chunk), lines)

    def test_a_move_waiting_for_its_words_goes_with_the_sound(self):
        self.assertEqual(lines_of("[dance] [sound: fanfare] Ta da, Armo did it!"),
                         [sound("fanfare", "dance"), Line("Ta da, Armo did it!")])
        self.assertEqual(lines_of("[laugh] Ha ha, listen to this! [sound: pig]"),
                         [Line("Ha ha, listen to this!", "laugh"), sound("pig")])

    def test_a_sound_rmo_lacks_is_dropped_and_never_spoken(self):
        self.assertEqual(lines_of("A narwhal goes [sound: narwhal] like that, Armo thinks."),
                         [Line("A narwhal goes like that, Armo thinks.")])

    def test_memory_tags_still_work_beside_it(self):
        lines = _Lines(sounds=HAS)
        out = lines.feed("Okay, Armo will keep that! [sound: fanfare] [remember: Sam loves cows]") + lines.flush()
        self.assertEqual(out, [Line("Okay, Armo will keep that!"), sound("fanfare")])
        self.assertEqual(lines.memos, [("remember", "Sam loves cows")])

    def test_the_prompt_lists_the_sounds_there_are(self):
        prompt = system_prompt([], sounds=["cow", "car horn"])
        self.assertIn("The sounds: cow, car horn.", prompt)
        self.assertIn("keep your sound list secret", prompt)
        self.assertIn("gets it right or gives up", prompt)
        self.assertNotIn("MAKING SOUNDS", system_prompt([]))
        for each in (prompt, system_prompt([])):
            self.assertNotIn("{", each.split("## THIS CONVERSATION")[1])


def note(hz: float, seconds: float, level: float = 0.2) -> np.ndarray:
    return (level * np.sin(2 * np.pi * hz * np.arange(int(44100 * seconds)) / 44100)).astype(np.float32)


class Clips(unittest.TestCase):
    def test_a_clip_is_made_ready_whatever_it_was(self):
        quiet = np.zeros(44100, np.float32)
        for level in (0.001, 0.9):
            with self.subTest(level=level):
                stereo = np.stack([np.concatenate([quiet, note(880, 0.5, level), quiet])] * 2, axis=1)
                out = ready(stereo, 44100)
                self.assertEqual((out.ndim, out.dtype), (1, np.float32))
                self.assertAlmostEqual(out.size / SAMPLE_RATE, 0.5, delta=0.03)  # the silence at both ends is cut
                self.assertAlmostEqual(loudness(out), VOICE_RMS, delta=0.01)
        self.assertAlmostEqual(ready(note(880, MAX_S + 3), 44100).size / SAMPLE_RATE, MAX_S, delta=0.01)
        self.assertEqual(ready(quiet, 44100).size, 0)

    def test_a_sharp_sound_is_turned_down_rather_than_clipped(self):
        knocks = np.zeros(44100, np.float32)
        for at in range(1000, 44100, 2205):
            knocks[at:at + 4] = [0.9, -0.9, 0.9, -0.9]  # nearly all peak, hardly any loudness
        out = ready(knocks, 44100)
        self.assertAlmostEqual(float(np.max(np.abs(out))), PEAK, delta=0.01)
        self.assertLess(loudness(out), VOICE_RMS)

    def test_rumble_the_speaker_cannot_play_is_taken_out(self):
        out = ready(note(50, 1.0, 0.5) + note(880, 1.0, 0.05), 44100)
        spectrum = np.abs(np.fft.rfft(out))
        hz = np.fft.rfftfreq(out.size, 1 / SAMPLE_RATE)
        self.assertLess(spectrum[hz < 80].max(), 0.05 * spectrum[(hz > 800) & (hz < 960)].max())

    def test_a_folder_of_them_and_a_bad_file_does_not_cost_the_rest(self):
        with tempfile.TemporaryDirectory() as folder:
            soundfile.write(f"{folder}/Fire_Truck.wav", note(880, 0.5), 44100)
            soundfile.write(f"{folder}/hush.wav", np.zeros(44100, np.float32), 44100)
            Path(folder, "broken.wav").write_text("not a sound")
            with self.assertLogs("rmo.sounds", "WARNING") as logs:
                self.assertEqual(list(load(Path(folder))), ["fire truck"])  # named as Claude writes it
            self.assertEqual(len(logs.output), 2)

    def test_every_sound_in_the_list_has_its_clip(self):
        clips = load()
        self.assertEqual({*make_sounds.MADE, *make_sounds.SYNTHESIZED} - set(clips), set())
        for name, audio in clips.items():
            with self.subTest(name=name):
                self.assertTrue(0.4 <= audio.size / SAMPLE_RATE <= MAX_S)
                self.assertLessEqual(float(np.max(np.abs(audio))), PEAK + 1e-6)
                self.assertGreater(loudness(audio), VOICE_RMS / 2)


class InTheApp(unittest.TestCase):
    """The app's own loop, with stand-ins for the robot, the voice, the ears
    and Claude (the ones the timer tests use). A clip is one sample that
    carries its name."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.clock, self.claude = Clock(), _Claude()
        for patch in (
            mock.patch.object(brain_mod.anthropic, "Anthropic", return_value=self.claude),
            mock.patch.object(app_mod, "time", SimpleNamespace(monotonic=self.clock, sleep=self.clock.sleep)),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.motion = mock.MagicMock()

    def run_app(self, lines: list[tuple], replies: list[str]) -> list[str]:
        """What RMO played, in order, the greeting left out."""
        self.claude.replies += replies
        self.speaker = _Speaker(self.clock)
        ears, self.voice = _Ears(self.clock, 40), _Voice(self.clock, self.speaker)
        for line in lines:
            ears.says(*line)
        folder = Path(self.dir.name)
        sounds = {name: clip(f"<{name}>") for name in ("cow", "fanfare", DUE_SOUND, NAP_SOUND, WAKE_SOUND)}
        brain = Brain(Notes(folder / "notes.md"), Timers(folder / "timers.json", now=self.clock), tags=["dance"],
                      sounds=list(sounds))
        RMOChat.__new__(RMOChat)._converse(mock.MagicMock(), self.speaker, self.motion, self.voice, ears, brain, Gate(),
                                           brain.timers, mock.MagicMock(), threading.Event(), sounds)
        self.assertEqual(self.claude.replies, [])
        return [text for _, text in self.speaker.played[1:]]

    def test_the_clip_plays_between_the_sentences_around_it(self):
        played = self.run_app([(5, "Armo, what does a cow say?")],
                              ["Armo knows that one! [sound: cow] That is what a cow says."])
        self.assertEqual(played, ["Armo knows that one!", "<cow>", "That is what a cow says."])
        # The voice was never handed the tag, and made the last sentence while the clip played: nobody waited on it.
        self.assertEqual(self.voice.waited_on, [("Armo knows that one!", True), ("That is what a cow says.", False)])

    def test_a_guessing_game(self):
        # A reply that is only a sound is an answer: "A cow?" needs no name. And Claude sees what it played.
        played = self.run_app([(5, "Armo, play the guessing game."), (12, "A cow?")],
                              ["[sound: cow]", "Yes, it was a cow!"])
        self.assertEqual(played, ["<cow>", "Yes, it was a cow!"])
        self.assertEqual(self.claude.sent[-1]["messages"][1]["content"], "[sound: cow]")

    def test_a_move_starts_with_its_sound(self):
        self.run_app([(5, "Armo, show off.")], ["[dance] [sound: fanfare] Ta da, here is Armo!"])
        start = next(when for when, text in self.speaker.played if text == "<fanfare>")
        at = next(call.kwargs["at"] for call in self.motion.play.mock_calls if call.args == ("dance",))
        self.assertAlmostEqual(at - self.speaker.t0, start, delta=0.01)

    def test_rmos_own_beeps(self):
        played = self.run_app([(5, "Armo, set a timer for ten seconds."), (9, "Armo, go to sleep."), (22, "Armo, wake up.")],
                              ["Okay, ten seconds! [timer: 10 | egg]"])
        nap_line, ding, timer, power_up, wake_line = played[1], *played[3:7]
        self.assertIn(nap_line, NAP_LINES)
        self.assertEqual(played[2], f"<{NAP_SOUND}>")
        # The timer came due during the nap: the ding is held like its line, so talking over it doesn't stop it.
        self.assertEqual((ding, timer), (f"<{DUE_SOUND}>", "Ding ding ding, the egg timer is done!"))
        self.assertLessEqual({ding, timer}, self.speaker.held)
        self.assertEqual(power_up, f"<{WAKE_SOUND}>")
        self.assertIn(wake_line, WAKE_LINES)
        self.assertLessEqual({DUE_SOUND, NAP_SOUND, WAKE_SOUND}, set(load()))  # and RMO has all three clips


class TalkedOver(unittest.TestCase):
    def test_a_sound_that_had_started_was_heard(self):
        played = [Said(Line("Listen to this one!"), 0.0, 2.0, []), Said(sound("cow"), 2.2, 4.3, []),
                  Said(Line("What animal was that?"), 4.5, 6.5, [])]
        self.assertEqual(heard_before(played, 2.1), "Listen to this one!")
        self.assertEqual(heard_before(played, 2.6), "Listen to this one! [sound: cow]")
        self.assertEqual(heard_before(played, 5.5), "Listen to this one! [sound: cow] What animal")

    def test_the_history_keeps_the_sound_and_what_was_still_to_come(self):
        claude = _Claude()
        claude.replies.append("Listen to this one! [sound: cow] What animal was that?")
        with mock.patch.object(brain_mod.anthropic, "Anthropic", return_value=claude), \
                tempfile.TemporaryDirectory() as folder:
            brain = Brain(Notes(Path(folder) / "notes.md"), Timers(Path(folder) / "timers.json"), sounds=["cow"])
            list(brain.reply("Armo, play the guessing game."))
            brain.cut_short("Listen to this one! [sound: cow]")
        self.assertEqual(brain.history[-1]["content"], "Listen to this one! [sound: cow]")
        self.assertIn('You were about to say: "What animal was that?"', brain.history[-2]["content"])


if __name__ == "__main__":
    unittest.main()
