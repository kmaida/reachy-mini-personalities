"""Checks for RMO's ear for sounds that aren't talking, with no robot, no Claude and no OpenAI:
`.venv/bin/python -m unittest discover tests`.

  - which lines ask what a sound was, and that they need RMO's name
  - the last seconds of the mic are kept, and RMO's own voice is not among them
  - talk is cut out before anything is sent, and nothing is sent when talk is all there was
  - what comes back reaches Claude in the note beside the message, and only for a line that asked

The voice detector and OpenAI are replaced by stand-ins written in the test.
"""

from __future__ import annotations

import base64
import io
import os
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np  # noqa: E402
from test_memory import _Claude  # noqa: E402

from rmo_chat import brain as brain_mod  # noqa: E402
from rmo_chat.brain import Brain, system_prompt  # noqa: E402
from rmo_chat.ear import FRAME, MIN_LEFT_S, PAD_FRAMES, RATE, WINDOW_S, Ear, asks_to_listen, note  # noqa: E402
from rmo_chat.memory import Notes  # noqa: E402
from rmo_chat.timers import Timers  # noqa: E402


class _OpenAI:
    """Stands in for the OpenAI client: answers with `says`, or fails, and keeps what it was sent."""

    def __init__(self, says: str = "A dog barked twice.", fails: bool = False):
        self.says, self.fails = says, fails
        self.sent: list[dict] = []
        self.responses = SimpleNamespace(create=self._create)

    def _create(self, **request):
        self.sent.append(request)
        if self.fails:
            raise TimeoutError("no answer")
        return SimpleNamespace(output_text=self.says)

    def sound(self) -> np.ndarray:
        """The sound in the last request, as it was sent."""
        part = self.sent[-1]["input"][0]["content"][1]
        data = base64.b64decode(part["audio_url"].split(",", 1)[1])
        with wave.open(io.BytesIO(data)) as w:
            assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (RATE, 1, 2)
            return np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32767


def tone(seconds: float, level: float = 0.3) -> np.ndarray:
    return (level * np.sin(np.arange(int(seconds * RATE)) * 0.2)).astype(np.float32)


def talk_in(*stretches: tuple[int, int]):
    """A voice detector that takes the frames in `stretches` (first, one past the last) for talk."""
    def probs(audio: np.ndarray) -> list[float]:
        return [0.9 if any(a <= i < b for a, b in stretches) else 0.02 for i in range(audio.size // FRAME)]
    return probs


class Asking(unittest.TestCase):
    def test_lines_that_ask_what_a_sound_was(self):
        for said in ("Armo, what was that sound?", "Armo, what's that noise?", "What is that beeping sound, Armo?",
                     "Hey Armo, what is making that noise?", "Armo, did you hear that?", "Did you hear that, Armo?",
                     "Armo, what do you hear?", "Armo, what sound is that?", "Armo, listen to this.",
                     "Reachy, what was that noise?", "Armo, can you hear that sound?", "Armo, use your ears!"):
            self.assertTrue(asks_to_listen(said), said)

    def test_lines_that_do_not(self):
        for said in ("Armo, what sound does a cow make?", "Armo, did you hear that Sam won the game?",
                     "Armo, play the sound of a rooster.", "Armo, that sounds great!", "Armo, what time is it?",
                     "Armo, listen to this joke.", "Dad, don't ask Armo what that noise was.",
                     "Armo, never mind what that sound was.", "Armo, I heard you."):
            self.assertFalse(asks_to_listen(said), said)

    def test_it_needs_rmos_name(self):
        for said in ("What was that sound?", "Did you hear that?", "Mom, what's that noise?"):
            self.assertFalse(asks_to_listen(said), said)


class LastSeconds(unittest.TestCase):
    def test_only_the_last_seconds_are_kept(self):
        ear = Ear(window_s=1.0)
        for second in range(5):
            ear.heard(np.full(RATE // 2, float(second), dtype=np.float32), 0.0)
            ear.heard(np.full(RATE // 2, second + 0.5, dtype=np.float32), 0.0)
        clip = ear.clip()
        self.assertEqual(clip.size, RATE)
        self.assertEqual((clip[0], clip[-1]), (4.0, 4.5))
        self.assertLess(sum(c.size for c in ear._chunks), 2 * RATE)

    def test_before_anything_is_heard_there_is_nothing(self):
        self.assertEqual(Ear().clip().size, 0)

    def test_rmos_own_voice_is_left_out(self):
        ear = Ear(window_s=1.0)
        ear.heard(tone(0.5), 0.0, echoing=True)
        ear.heard(tone(0.5), 0.0)
        clip = ear.clip()
        self.assertFalse(clip[: RATE // 2].any())
        self.assertTrue(clip[RATE // 2:].any())

    def test_the_dance_still_hears_every_chunk(self):
        got = []
        ear = Ear()
        both = ear.along(lambda chunk, now, echoing=False: got.append((chunk.size, now, echoing)))
        both(tone(0.1), 3.0, True)
        both(tone(0.2), 4.0, False)
        self.assertEqual(got, [(1600, 3.0, True), (3200, 4.0, False)])
        self.assertEqual(ear.clip().size, 4800)

    def test_what_is_kept_is_a_copy(self):
        ear, chunk = Ear(), tone(0.1)
        ear.heard(chunk, 0.0)
        chunk[:] = 0.0
        self.assertTrue(ear.clip().any())


class TalkStaysHome(unittest.TestCase):
    def test_talk_is_cut_out_with_its_edges(self):
        ear = Ear(probs=talk_in((20, 30)))
        out, left = ear.without_speech(tone(2.0))  # 62 frames and a bit
        silent = slice(17 * FRAME, 33 * FRAME)  # the talk, and three frames on either side of it
        self.assertFalse(out[silent].any())
        np.testing.assert_array_equal(out[: silent.start], tone(2.0)[: silent.start])
        np.testing.assert_array_equal(out[silent.stop: 62 * FRAME], tone(2.0)[silent.stop: 62 * FRAME])
        self.assertFalse(out[62 * FRAME:].any())  # the end the detector couldn't judge
        self.assertAlmostEqual(left, (62 - 16) * FRAME / RATE)

    def test_the_sound_handed_in_is_not_changed(self):
        sound = tone(1.0)
        Ear(probs=talk_in((0, 100))).without_speech(sound)
        np.testing.assert_array_equal(sound, tone(1.0))

    def test_what_is_sent_has_silence_where_the_talk_was(self):
        openai = _OpenAI()
        ear = Ear(client=openai, probs=talk_in((100, 200)))
        ear.heard(tone(8.0), 0.0)
        self.assertEqual(ear.listen(), "A dog barked twice.")
        sent = openai.sound()
        self.assertEqual(sent.size, 8 * RATE)
        self.assertFalse(sent[(100 - PAD_FRAMES) * FRAME:(200 + PAD_FRAMES) * FRAME].any())
        self.assertTrue(sent[: 90 * FRAME].any())
        self.assertIn("talk has been cut out", openai.sent[0]["instructions"])

    def test_nothing_is_sent_when_talk_was_all_there_was(self):
        openai = _OpenAI()
        ear = Ear(client=openai, probs=talk_in((0, 10_000)))
        ear.heard(tone(6.0), 0.0)
        self.assertEqual(ear.listen(), "")
        self.assertEqual(openai.sent, [])

    def test_nothing_is_sent_for_a_scrap_between_words(self):
        frames = int(MIN_LEFT_S * RATE / FRAME) - 1  # just under what is worth asking about
        openai = _OpenAI()
        ear = Ear(client=openai, probs=talk_in((frames + PAD_FRAMES, 10_000)))
        ear.heard(tone(6.0), 0.0)
        self.assertEqual(ear.listen(), "")
        self.assertEqual(openai.sent, [])

    def test_nothing_is_sent_before_anything_was_heard(self):
        openai = _OpenAI()
        self.assertEqual(Ear(client=openai, probs=talk_in()).listen(), "")
        self.assertEqual(openai.sent, [])

    def test_rmos_own_voice_is_not_sent(self):
        openai = _OpenAI()
        ear = Ear(client=openai, probs=talk_in())
        ear.heard(tone(3.0), 0.0, echoing=True)
        self.assertEqual(ear.listen(), "")
        self.assertEqual(openai.sent, [])


class Listening(unittest.TestCase):
    def ear(self, **openai) -> tuple[Ear, _OpenAI]:
        client = _OpenAI(**openai)
        ear = Ear(client=client, probs=talk_in())
        ear.heard(tone(3.0), 0.0)
        return ear, client

    def test_a_sound_comes_back_in_a_sentence(self):
        ear, client = self.ear(says="  A doorbell rang,\n then a dog barked. ")
        timing: dict = {}
        self.assertEqual(ear.listen(timing), "A doorbell rang, then a dog barked.")
        self.assertIn("listening", timing)
        self.assertEqual(len(client.sent), 1)

    def test_nothing_is_nothing_however_it_is_written(self):
        for says in ("nothing", "Nothing.", ' "Nothing" '):
            ear, _ = self.ear(says=says)
            self.assertEqual(ear.listen(), "", says)

    def test_a_request_that_fails_is_not_knowing(self):
        ear, _ = self.ear(fails=True)
        timing: dict = {}
        with self.assertLogs("rmo.ear", "WARNING"):
            self.assertIsNone(ear.listen(timing))
        self.assertIn("listening", timing)

    def test_no_key_no_ear(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(Ear.from_env())
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": "a key"}):
            self.assertIsInstance(Ear.from_env(), Ear)


class _Heard:
    """Stands in for the ear: says what it heard, and counts how often it was asked."""

    def __init__(self, heard: str | None):
        self.heard, self.asked = heard, 0

    def listen(self, timing=None):
        self.asked += 1
        return self.heard


class ToldToClaude(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.claude = _Claude()
        patch = mock.patch.object(brain_mod.anthropic, "Anthropic", return_value=self.claude)
        patch.start()
        self.addCleanup(patch.stop)
        path = Path(self.dir.name) / "notes.md"
        self.brain = Brain(Notes(path), Timers(path.with_name("timers.json")))

    def turn(self, heard: str) -> str:
        """One turn; everything Claude was sent with the message, as text."""
        self.claude.replies.append("That sounded like a dog barking!")
        list(self.brain.reply(heard))
        return repr(self.claude.sent[-1]["messages"][-1])

    def test_what_was_heard_goes_with_the_message(self):
        self.brain.ear = _Heard("A dog barked twice.")
        sent = self.turn("Armo, what was that sound?")
        self.assertIn("You listened back", sent)
        self.assertIn("A dog barked twice.", sent)
        self.assertEqual(self.brain.ear.asked, 1)

    def test_a_line_that_does_not_ask_is_not_listened_back_for(self):
        self.brain.ear = _Heard("A dog barked twice.")
        for said in ("Armo, what time is it?", "What was that sound?", "Armo, what sound does a cow make?"):
            self.assertNotIn("listened back", self.turn(said), said)
        self.assertEqual(self.brain.ear.asked, 0)

    def test_only_talk_and_not_knowing_are_said_as_they_are(self):
        self.brain.ear = _Heard("")
        self.assertIn("nothing besides people talking", self.turn("Armo, what was that sound?"))
        self.brain.ear = _Heard(None)
        self.assertIn("couldn't", self.turn("Armo, did you hear that?"))

    def test_spoken_over_or_shutting_down_it_does_not_listen_back(self):
        """Someone speaks, or RMO is stopped, after the reply has begun and before RMO listens back."""
        for how in ("interrupted", "stopping"):
            self.brain.ear = _Heard("A dog barked twice.")
            sent = len(self.claude.sent)
            asked = iter([False])  # not yet as the reply begins; from then on, yes
            said = list(self.brain.reply("Armo, what was that sound?", **{how: lambda: next(asked, True)}))
            self.assertEqual(said, [], how)
            self.assertEqual((self.brain.ear.asked, len(self.claude.sent)), (0, sent), how)

    def test_without_an_ear_nothing_is_added(self):
        self.assertNotIn("listen", self.turn("Armo, what was that sound?"))

    def test_claude_is_told_about_its_ears_once_and_for_all(self):
        self.assertIn("## YOUR EARS", system_prompt([]))
        self.assertIn("Never make up a sound", system_prompt([]))

    def test_the_note_names_how_far_back(self):
        self.assertIn(f"{WINDOW_S:.0f} seconds", note("A knock."))
        self.assertIn(f"{WINDOW_S:.0f} seconds", note(""))


if __name__ == "__main__":
    unittest.main()
