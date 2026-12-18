"""RMO's "hmm" for an answer Claude is slow to start on (hum.py): the wait by
itself, with a real clock and a wait of a few hundredths of a second, and in
the app's own reply loop with test_timers.py's stand-ins.
"""

from __future__ import annotations

import sys
import tempfile
import threading
import time
import unittest
from collections import deque
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_timers import Clock, _Ears, _Speaker, _Voice, clip  # noqa: E402

from rmo_chat import app as app_mod  # noqa: E402
from rmo_chat import hum as hum_mod  # noqa: E402
from rmo_chat.app import RMOChat  # noqa: E402
from rmo_chat.brain import Line  # noqa: E402
from rmo_chat.hum import Hum, load  # noqa: E402
from rmo_tts import LEAD_IN_S, SAMPLE_RATE  # noqa: E402

AFTER = 0.03  # seconds of real time
SOON, LATE = AFTER / 3, AFTER * 5


class _Mic:
    def __init__(self):
        self.played: list[np.ndarray] = []
        self.stopped = self.speaking = False

    def play(self, audio, sample_rate, hold=False):
        if self.stopped:
            return None
        self.played.append(audio)
        return 0.0, 1.0


class TheWait(unittest.TestCase):
    def setUp(self):
        self.mic, self.ears = _Mic(), SimpleNamespace(talking=False)
        self.clips = [np.full(10, level, dtype=np.float32) for level in (0.1, 0.2, 0.3)]
        self.hum = Hum(self.clips, after=AFTER)

    def test_claude_is_slow_and_rmo_hums_once(self):
        wait = self.hum.wait(self.mic, self.ears)
        time.sleep(LATE)
        self.assertEqual(len(self.mic.played), 1)
        self.assertTrue(wait.hummed)
        wait.off()
        time.sleep(LATE)
        self.assertEqual(len(self.mic.played), 1)

    def test_claude_begins_in_time_and_rmo_does_not(self):
        wait = self.hum.wait(self.mic, self.ears)
        time.sleep(SOON)
        wait.off()
        time.sleep(LATE)
        self.assertEqual(self.mic.played, [])
        self.assertFalse(wait.hummed)

    def test_never_into_someones_voice(self):
        for hearing in ({"stopped": True}, {"talking": True}, {"speaking": True}):
            mic, ears = _Mic(), SimpleNamespace(talking=hearing.pop("talking", False))
            vars(mic).update(hearing)
            wait = self.hum.wait(mic, ears)
            time.sleep(LATE)
            self.assertEqual(mic.played, [])
            mic.stopped = mic.speaking = ears.talking = False  # and not a moment later, when they have finished
            time.sleep(LATE)
            self.assertEqual((mic.played, wait.hummed), ([], False))

    def test_the_same_clip_never_twice_in_a_row(self):
        picked = [float(self.hum.pick()[0]) for _ in range(60)]
        self.assertEqual({round(level, 1) for level in picked}, {0.1, 0.2, 0.3})
        self.assertTrue(all(a != b for a, b in zip(picked, picked[1:])))
        only = Hum(self.clips[:1], after=AFTER)
        self.assertIs(only.pick(), only.pick())

    def test_off_with_no_clips_or_no_wait(self):
        self.assertFalse(Hum([], after=AFTER))
        self.assertFalse(Hum(self.clips, after=0))
        with mock.patch.dict(hum_mod.os.environ, {"RMO_HUM_AFTER_S": "0"}):
            self.assertFalse(Hum(self.clips))
        with mock.patch.dict(hum_mod.os.environ, {"RMO_HUM_AFTER_S": "3.5"}):
            self.assertEqual(Hum(self.clips).after, 3.5)
        self.assertEqual(Hum(self.clips).after, hum_mod.AFTER_S)


class TheClips(unittest.TestCase):
    def test_read_from_the_folder_without_the_silence_they_start_with(self):
        import soundfile

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            audio = np.zeros(SAMPLE_RATE, dtype=np.float32)
            audio[SAMPLE_RATE // 2:] = 0.25  # half a second of silence, then sound
            soundfile.write(folder / "hmm-1.wav", audio, SAMPLE_RATE)
            soundfile.write(folder / "hmm-2.wav", audio[SAMPLE_RATE // 2:], SAMPLE_RATE)
            soundfile.write(folder / "stereo.wav", np.zeros((100, 2), dtype=np.float32), SAMPLE_RATE)
            (folder / "broken.wav").write_bytes(b"not a clip")
            with self.assertLogs("rmo.hum", "WARNING") as logs:
                clips = load(0.0, folder)
            self.assertEqual(len(logs.output), 2)
            self.assertEqual([c.size for c in clips], [SAMPLE_RATE // 2 + int(LEAD_IN_S * SAMPLE_RATE), SAMPLE_RATE // 2])
            self.assertEqual(load(0.0, folder / "none"), [])


class InTheReplyLoop(unittest.TestCase):
    """`_respond` with a Claude that writes its sentence after `takes`
    seconds of real time. The speaker's own clock is made up, as in
    test_timers.py."""

    def setUp(self):
        self.clock = Clock()
        patch = mock.patch.object(app_mod, "time", SimpleNamespace(monotonic=self.clock, sleep=self.clock.sleep))
        patch.start()
        self.addCleanup(patch.stop)
        self.hum = Hum([clip("hmm")], after=AFTER)

    def respond(self, takes: float, reply: str = "Armo knows this one!", named: bool = True, hum=True) -> list[str]:
        speaker = _Speaker(self.clock)
        ears, voice = _Ears(self.clock, 60), _Voice(self.clock, speaker)

        def answer(text, timing, **kw):
            time.sleep(takes)
            if reply:
                yield Line(reply)
            else:
                timing["quiet"] = True

        brain = SimpleNamespace(reply=answer, cut_short=lambda heard, **kw: None, spoke_at=0.0)
        turn = SimpleNamespace(speech_end=self.clock(), interrupted=False, audio="a line", started=self.clock())
        RMOChat.__new__(RMOChat)._respond(
            speaker, mock.MagicMock(), voice, ears, brain, mock.MagicMock(), "Armo, who wrote Hamlet?", turn,
            self.clock(), 0.2, deque(), threading.Event(), named=named, hum=self.hum if hum else None)
        time.sleep(LATE)  # nothing more comes once the turn is over
        return [text for _, text in speaker.played]

    def test_a_slow_start_gets_a_hum_and_then_the_answer(self):
        self.assertEqual(self.respond(LATE), ["hmm", "Armo knows this one!"])

    def test_a_quick_start_gets_only_the_answer(self):
        self.assertEqual(self.respond(0.0), ["Armo knows this one!"])

    def test_a_line_without_rmos_name_gets_no_hum(self):
        self.assertEqual(self.respond(LATE, named=False), ["Armo knows this one!"])
        self.assertEqual(self.respond(LATE, reply="", named=False), [])  # and none before staying quiet

    def test_rmo_without_clips_waits_as_it_did(self):
        self.hum = Hum([], after=AFTER)
        self.assertEqual(self.respond(LATE), ["Armo knows this one!"])
        self.assertEqual(self.respond(LATE, hum=False), ["Armo knows this one!"])

    def test_claude_failing_ends_the_wait(self):
        import anthropic

        def fails(text, timing, **kw):
            raise anthropic.APIError("no", mock.MagicMock(), body=None)
            yield

        speaker = _Speaker(self.clock)
        brain = SimpleNamespace(reply=fails, cut_short=lambda heard, **kw: None, spoke_at=0.0)
        turn = SimpleNamespace(speech_end=self.clock(), interrupted=False, audio="a line", started=self.clock())
        with self.assertLogs("rmo", "ERROR"):
            RMOChat.__new__(RMOChat)._respond(
                speaker, mock.MagicMock(), _Voice(self.clock, speaker), _Ears(self.clock, 60), brain, mock.MagicMock(),
                "Armo, who wrote Hamlet?", turn, self.clock(), 0.2, deque(), threading.Event(), hum=self.hum)
        time.sleep(LATE)
        self.assertNotIn("hmm", [text for _, text in speaker.played])


if __name__ == "__main__":
    unittest.main()
