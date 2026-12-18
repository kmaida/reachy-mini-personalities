"""RMO's "hmm" for an answer Claude is slow to start on, and its one short
line for a silence that runs long (hum.py): the wait by itself, with a real
clock and waits of a few hundredths of a second, and in the app's own reply
loop with test_timers.py's stand-ins.
"""

from __future__ import annotations

import sys
import tempfile
import threading
import time
import unittest
from collections import deque
from concurrent.futures import ThreadPoolExecutor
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
        self.at: list[float] = []  # when each was queued (time.monotonic())
        self.stopped = self.speaking = False

    def play(self, audio, sample_rate, hold=False):
        if self.stopped:
            return None
        self.played.append(audio)
        self.at.append(time.monotonic())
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


class TheWaitingLine(unittest.TestCase):
    """One short line when the room has been quiet for LONG, and at most one
    cue in a turn. What the app tells the wait, and when, is each case's
    script; `waited` is how long the room had been quiet when the line was
    accepted."""

    LONG, GRACE, RETRY, END = 0.10, 0.10, 0.05, 0.35
    CASES = [  # the case, named, hums, waited, the script, what plays, and no sooner than
        ("Claude is slow: the hmm, and then no line", True, True, 0.0, [], ["hmm"], AFTER),
        ("no hums: the line", True, False, 0.0, [], ["line"], LONG),
        ("Claude is quick and the voice slow: the line, no hmm", True, True, 0.0,
         [(0.01, "began"), (0.01, "voicing")], ["line"], LONG),
        ("the answer comes in time: nothing", True, True, 0.0, [(0.01, "began"), (0.01, "voicing"), (0.05, "off")], [], 0),
        ("slow to write down: the line at once, and no hmm", True, True, 0.2, [], ["line"], 0),
        ("a sentence just handed to the voice gets its second first", True, False, 0.0, [(0.08, "voicing")], ["line"],
         0.08 + GRACE),
        ("someone begins a sound at the mark: once more a moment later", True, False, 0.0,
         [(0.08, "talking"), (0.12, "quiet")], ["line"], LONG + RETRY),
        ("and not at all if they are still at it", True, False, 0.0, [(0.08, "talking"), (0.25, "quiet")], [], 0),
        ("RMO has been stopped: nothing", True, False, 0.0, [(0.05, "stopped")], [], 0),
        ("no name, and nothing from Claude: no cue", False, True, 0.0, [], [], 0),
        ("no name, an answer with the voice: the line", False, True, 0.0, [(0.01, "began"), (0.01, "voicing")], ["line"], LONG),
        ("no name, an answer late and with the voice: its second first", False, True, 0.0,
         [(0.15, "began"), (0.15, "voicing")], ["line"], 0.15 + GRACE),
        ("no name, RMO stays quiet: nothing", False, True, 0.0, [(0.04, "off")], [], 0),
    ]

    def setUp(self):
        for name, value in (("GRACE_S", self.GRACE), ("RETRY_S", self.RETRY)):
            patch = mock.patch.object(hum_mod, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.hmm, self.line = (np.full(10, level, dtype=np.float32) for level in (0.1, 0.9))

    def run_case(self, named, hums, waited, script):
        mic, ears = _Mic(), SimpleNamespace(talking=False)
        hum = Hum([self.hmm] if hums else [], after=AFTER, lines=[self.line], long=self.LONG)
        t0 = time.monotonic()
        wait = hum.wait(mic, ears, named, waited)
        for at, what in script + [(self.END, "off")]:
            time.sleep(max(0.0, t0 + at - time.monotonic()))
            if what in ("talking", "quiet"):
                ears.talking = what == "talking"
            elif what == "stopped":
                mic.stopped = True
            else:
                getattr(wait, what)()
        time.sleep(self.RETRY * 2)  # nothing more once the wait is off
        return mic, wait, t0

    def test_what_plays_and_when(self):
        with ThreadPoolExecutor(len(self.CASES)) as pool:  # each case waits a third of a second: all at once
            ran = list(pool.map(lambda case: self.run_case(*case[1:5]), self.CASES))
        for (case, _, _, _, _, plays, no_sooner), (mic, wait, t0) in zip(self.CASES, ran):
            with self.subTest(case):
                self.assertEqual(["hmm" if c is self.hmm else "line" for c in mic.played], plays)
                self.assertEqual((wait.hummed, wait.said is not None), ("hmm" in plays, "line" in plays))
                if plays:
                    self.assertGreaterEqual(mic.at[0] - t0, no_sooner - 0.005)
                    self.assertLess(mic.at[0] - t0, no_sooner + 0.08)

    def test_the_log_counts_a_line_without_the_name_that_claude_is_slow_to_judge(self):
        hum = Hum([self.hmm], after=AFTER, lines=[self.line], long=AFTER)
        with self.assertLogs("rmo.hum", "INFO") as logs:
            wait = hum.wait(_Mic(), SimpleNamespace(talking=False), named=False)
            time.sleep(LATE)
            wait.off()
        self.assertEqual(len(logs.output), 1)
        self.assertIn("a line without RMO's name: nothing from Claude", logs.output[0])

    def test_off_without_lines_or_a_wait(self):
        self.assertFalse(Hum([], lines=[]))
        self.assertTrue(Hum([], after=0, lines=[self.line]))  # the line without the hmm
        self.assertFalse(Hum([], lines=[self.line], long=0))
        with mock.patch.dict(hum_mod.os.environ, {"RMO_WAIT_AFTER_S": "1.5"}):
            self.assertEqual(Hum([], lines=[self.line]).long, 1.5)
        self.assertEqual(Hum([]).long, hum_mod.LONG_S)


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

    def respond(self, takes: float, reply: str = "Armo knows this one!", named: bool = True, hum=True,
                pieces: list[tuple[float, str]] | None = None) -> list[str]:
        """`pieces`: the voice makes the sentence in these pieces, each after so
        many seconds of real time (the wait's own clock)."""
        speaker = _Speaker(self.clock)

        class Voice(_Voice):
            def say(self, text, chosen=None, quiet_in=lambda: 0.0):
                for after, piece in pieces or [(0.0, text)]:
                    time.sleep(after)
                    yield clip(piece)
                    self.clock.sleep(speaker.LINE_S + 1)  # a slow voice: the speaker runs dry before the next piece

        ears, voice = _Ears(self.clock, 60), Voice(self.clock, speaker)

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

    def test_a_long_silence_gets_the_waiting_line_once_the_line_is_known_to_be_for_rmo(self):
        line, answer = "just a second", "Armo knows this one!"
        self.hum = Hum([clip("hmm")], after=AFTER, lines=[clip(line)], long=AFTER * 2)
        with mock.patch.object(hum_mod, "GRACE_S", AFTER):
            for case, named, takes, pieces, plays in [
                ("a slow voice, with the name", True, 0.0, [(LATE, answer)], [line, answer]),
                ("a slow voice, without it", False, 0.0, [(LATE, answer)], [line, answer]),
                ("a slow Claude, without it: no cue", False, LATE, None, [answer]),
                ("a slow Claude and a slow voice, with it: one cue", True, LATE, [(LATE, answer)], ["hmm", answer]),
                # The cue would be due between the two pieces: it is never put inside a sentence.
                ("a sentence in two pieces", False, 0.0, [(SOON, "Armo knows"), (LATE, "this one!")],
                 ["Armo knows", "this one!"]),
            ]:
                with self.subTest(case):
                    self.assertEqual(self.respond(takes, named=named, pieces=pieces), plays)
            self.assertEqual(self.respond(LATE, reply="", named=False), [])  # none before staying quiet

    def test_rmo_without_clips_waits_as_it_did(self):
        self.hum = Hum([], after=AFTER)
        self.assertEqual(self.respond(LATE), ["Armo knows this one!"])
        self.assertEqual(self.respond(LATE, hum=False), ["Armo knows this one!"])

    def test_claude_failing_ends_the_wait(self):
        import anthropic

        def fails(text, timing, **kw):
            raise anthropic.APIError("no", mock.MagicMock(), body=None)
            yield

        class Voice(_Voice):
            def line(self, text):
                time.sleep(LATE)  # the line that says so takes real time to make
                return clip(text)

        speaker = _Speaker(self.clock)
        brain = SimpleNamespace(reply=fails, cut_short=lambda heard, **kw: None, spoke_at=0.0)
        turn = SimpleNamespace(speech_end=self.clock(), interrupted=False, audio="a line", started=self.clock())
        with self.assertLogs("rmo", "ERROR"):
            RMOChat.__new__(RMOChat)._respond(
                speaker, mock.MagicMock(), Voice(self.clock, speaker), _Ears(self.clock, 60), brain, mock.MagicMock(),
                "Armo, who wrote Hamlet?", turn, self.clock(), 0.2, deque(), threading.Event(),
                hum=Hum([clip("hmm")], after=AFTER, lines=[clip("just a second")], long=AFTER))
        time.sleep(LATE)
        self.assertEqual([text for _, text in speaker.played], [app_mod.TROUBLE])  # and no cue on top of it


if __name__ == "__main__":
    unittest.main()
