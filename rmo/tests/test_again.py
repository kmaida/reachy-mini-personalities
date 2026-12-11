"""Checks for keeping the sound of lines RMO asked to hear again:
`.venv/bin/python -m unittest discover tests`.

Which of RMO's sentences ask for a line again, what is saved for such a line
and how many are kept (again.py), and which lines the app's loop tells it of:
only one that went to Claude.
"""

from __future__ import annotations

import json
import sys
import tempfile
import threading
import unittest
import wave
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np  # noqa: E402
from test_timers import _App, _Ears, _Speaker, _Voice  # noqa: E402

from rmo_chat.again import Again, asks_again  # noqa: E402
from rmo_chat.app import RMOChat  # noqa: E402
from rmo_chat.brain import Brain  # noqa: E402
from rmo_chat.gate import Gate  # noqa: E402
from rmo_chat.listen import RATE, Turn, Written  # noqa: E402
from rmo_chat.memory import Notes  # noqa: E402

ASKED = "Armo did not catch that. Can you say that again?"
MARKS = "score -1.20, repeats 0.80, loosened 0.2, no speech 0.10"


def line(seconds: float = 1.0, level: float = 0.5, words: str = "Armo, blorp fizz.") -> Turn:
    """A line someone said: a tone, as loud as `level`, written down as `words`."""
    audio = (level * np.sin(np.arange(int(seconds * RATE)) * 0.1)).astype(np.float32)
    return Turn(audio=audio, speech_end=0.0, voiced_s=seconds, interrupted=False, started=0.0,
                text=Written(words, (MARKS,)), loud_db=-20.0, room_db=-55.0)


class Asking(unittest.TestCase):
    def test_the_ways_rmo_asks_for_a_line_again(self):
        for said in ("Can you say that again?", "Armo didn't quite catch that.", "Armo couldn't hear you.",
                     "Armo could not catch the end. Say it again, please!", "Please repeat that for Armo.",
                     "Oops, one more time?", "Can you say that one more?"):
            self.assertTrue(asks_again(said), said)

    def test_an_answer_is_not_asking(self):
        for said in ("Three packages times two cups is six cups of water.", "Hello, hello, Armo is awake!",
                     "The cow says moo, again and again.", "Armo heard you, Kim."):
            self.assertFalse(asks_again(said), said)


class Kept(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.folder = Path(self.dir.name) / "logs" / "say_again"
        self.at = datetime(2026, 12, 10, 19, 4, 31)
        self.again = Again(self.folder, keep=2, told=lambda: "the cave. Armo, Reachy, Reachy Mini.", now=lambda: self.at)

    def test_the_lines_sound_is_saved_with_what_whisper_wrote_and_was_told(self):
        turn = line(1.5)
        with self.assertLogs("rmo.again", "INFO") as logs:
            path = self.again.heard(turn, turn.text, ASKED)
        self.assertEqual(path, self.folder / "2026-12-10_19-04-31.wav")
        with wave.open(str(path), "rb") as clip:
            self.assertEqual((clip.getnchannels(), clip.getsampwidth(), clip.getframerate()), (1, 2, RATE))
            sound = np.frombuffer(clip.readframes(clip.getnframes()), dtype="<i2") / 32767
        self.assertEqual(sound.size, turn.audio.size)  # all of it, as it was handed to Whisper
        self.assertLess(np.abs(sound - turn.audio).max(), 1e-4)
        self.assertEqual(json.loads(path.with_suffix(".json").read_text()), {
            "at": "2026-12-10T19:04:31", "heard": "Armo, blorp fizz.", "said": ASKED,
            "told": "the cave. Armo, Reachy, Reachy Mini.", "seconds": 1.5, "over_rmo": False,
            "sound": f"1.5s of speech, 35 dB over the room (-20 against -55); Whisper: {MARKS}"})
        # The log names the clip. The line's words are in the log already, from the app.
        self.assertEqual([entry.split(":", 2)[2] for entry in logs.output],
                         ["kept the sound of that line to study: 2026-12-10_19-04-31.wav (1.5s)"])

    def test_nothing_is_saved_for_a_line_rmo_answered(self):
        turn = line()
        self.assertIsNone(self.again.heard(turn, turn.text, "Blorp fizz is a very silly thing to say!"))
        self.assertFalse(self.folder.exists())

    def test_a_line_asked_for_twice_in_one_reply_is_saved_once(self):
        turn = line()
        self.assertIsNotNone(self.again.heard(turn, turn.text, "Armo didn't catch that."))
        self.at += timedelta(seconds=2)
        self.assertIsNone(self.again.heard(turn, turn.text, "Can you say that again?"))
        self.assertEqual(len(list(self.folder.iterdir())), 2)  # one clip, and what goes with it

    def test_only_the_newest_lines_are_kept(self):
        for _ in range(3):
            turn = line()
            self.again.heard(turn, turn.text, ASKED)
            self.at += timedelta(minutes=1)
        self.assertEqual(sorted(path.name for path in self.folder.iterdir()),
                         ["2026-12-10_19-05-31.json", "2026-12-10_19-05-31.wav",
                          "2026-12-10_19-06-31.json", "2026-12-10_19-06-31.wav"])

    def test_a_shout_is_flattened_not_turned_inside_out(self):
        turn = line(level=1.6)
        with wave.open(str(self.again.heard(turn, turn.text, ASKED)), "rb") as clip:
            sound = np.frombuffer(clip.readframes(clip.getnframes()), dtype="<i2")
        self.assertEqual((sound.max(), sound.min()), (32767, -32767))
        self.assertTrue(np.all((sound > 0) == (turn.audio > 0)))  # every sample still on its own side of zero

    def test_a_clip_that_cant_be_saved_is_a_warning_and_no_more(self):
        self.folder.parent.mkdir()
        self.folder.write_text("in the way")  # a file where the folder should be
        turn = line()
        with self.assertLogs("rmo.again", "WARNING") as logs:
            self.assertIsNone(self.again.heard(turn, turn.text, ASKED))
        self.assertIn("couldn't keep the sound", logs.output[0])
        self.assertNotIn("blorp", logs.output[0])


class InTheApp(_App):
    """The app's own loop with stand-ins: which lines `again` is told of."""

    def told(self, lines: list[tuple], replies: list[str]) -> list[tuple]:
        """What `again` was told while people said `lines`: (the line as written down, RMO's sentence)."""
        self.claude.replies += replies
        speaker, again = _Speaker(self.clock), mock.MagicMock()
        ears, voice = _Ears(self.clock, 60), _Voice(self.clock, speaker)
        for said in lines:
            ears.says(*said)
        brain = Brain(Notes(Path(self.dir.name) / "notes.md"), self.timers)
        RMOChat.__new__(RMOChat)._converse(self.robot, speaker, self.motion, voice, ears, brain, Gate(), self.timers,
                                           mock.MagicMock(), threading.Event(), again=again)
        self.assertEqual(self.claude.replies, [])  # every reply the test wrote was asked for
        # The stand-in ears hand over a line's words as its sound: the line is the one the words came from.
        self.assertTrue(all(call.args[0].audio == call.args[1] for call in again.heard.call_args_list))
        return [call.args[1:] for call in again.heard.call_args_list]

    def test_it_is_told_every_sentence_rmo_says_in_reply_to_a_line(self):
        told = self.told([(5, "Armo, blorp fizz."), (20, "Armo, what is two plus two?")], [ASKED, "Four!"])
        self.assertEqual(told, [("Armo, blorp fizz.", "Armo did not catch that."),
                                ("Armo, blorp fizz.", "Can you say that again?"),
                                ("Armo, what is two plus two?", "Four!")])

    def test_never_of_a_line_that_stays_on_this_mac(self):
        # No name, well after the greeting; a nap, and the wake phrase; RMO's name alone. Claude is asked about
        # none of them (the test wrote it no replies).
        self.assertEqual(self.told([(25, "Did you say that again?"), (32, "Armo, go to sleep."), (40, "Say that again."),
                                    (47, "Armo, wake up."), (56, "Armo?")], []), [])

    def test_nor_of_a_line_said_for_a_voice_to_learn(self):
        with mock.patch.object(Brain, "voice_sample", return_value="Keep talking. Say that again if you like!"):
            self.assertEqual(self.told([(5, "Armo, I went to the lake today.")], []), [])


if __name__ == "__main__":
    unittest.main()
