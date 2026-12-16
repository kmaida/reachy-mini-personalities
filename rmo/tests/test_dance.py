"""Checks for dancing along to music that need no robot, no mic and no Claude:
`.venv/bin/python -m unittest discover tests`.

  - every step has the head at its lowest on the beat, and none asks the head to move faster than the body's
    loop lets it, or to nod past the front lip, at any tempo RMO dances at
  - RMO dances only while it has a beat, the head and the antennas each ahead of the count by their own lead;
    a fast beat gets a nod on every other one
  - no beat found, or the beat lost for a while, ends the dance by itself; time RMO spent talking doesn't count
  - the body: the tag starts it and stops it; listening, RMO dances, or cocks its head while it has no beat;
    it doesn't follow faces meanwhile; thinking and speaking look as always
  - the listener: over music a voice doesn't stop RMO, a line is cut after eight seconds, and the singer isn't
    someone speaking; every chunk of sound reaches the beat follower
  - "stop dancing" and what isn't that
  - what Claude is told: the two tags, the section about dancing, and that RMO is dancing while it is
  - in the app's own loop: the dance starts with the reply; the song's words go nowhere, even right after RMO
    spoke; "Armo, stop" ends it without Claude, and so does "Armo?" and then "stop dancing"; a question with
    RMO's name is answered and the dance goes on;
    a nap ends it; RMO says by itself that it found no beat, or that the music stopped
"""

from __future__ import annotations

import math
import queue
import sys
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_moves import FakeMini  # noqa: E402
from test_timers import _App, _Ears, _Speaker, _Voice  # noqa: E402

from rmo_chat import dance as dance_mod  # noqa: E402
from rmo_chat import listen as listen_mod  # noqa: E402
from rmo_chat.app import RMOChat  # noqa: E402
from rmo_chat.brain import DANCING_NOW, Brain, Line, _Lines, system_prompt  # noqa: E402
from rmo_chat.dance import (EIGHT, FAST_BPM, FIND_S, FULL_SIZE_S, GONE_S, LINES, NO_BEAT, OVER, STEPS, STOPPED,  # noqa: E402
                            DanceAlong, pose_of, shape)
from rmo_chat.gate import Gate, stop_dancing  # noqa: E402
from rmo_chat.listen import FRAME, MUSIC_TURN_S, RATE, Listener, Turn  # noqa: E402
from rmo_chat.memory import Notes  # noqa: E402
from rmo_chat.motion import (FINDING_TILT, FOLLOW, MAX_ANTENNA_STEP, MAX_HEAD_STEP, MOVE_EASE, POSES, RATE_HZ,  # noqa: E402
                             SPEAKING, THINKING, Motion, angle_between, clear_of_lip)
from rmo_chat.moves import ALONG, DANCE_ALONG, STOP_DANCING  # noqa: E402

ASKED = "[dance along] Ooh, music! Armo is listening for the beat."


class _Beat:
    """Stands in for beat.py's follower: a steady beat, found when the test says so."""

    def __init__(self, bpm: float = 120.0):
        self.period, self.locked = 60.0 / bpm, False
        self.found_at: float | None = None
        self.lost_at: float | None = None
        self.started = self.stopped = 0
        self.deaf_s = 0.0
        self.chunks: list[tuple[int, float, bool]] = []

    @property
    def bpm(self) -> float:
        return 60.0 / self.period

    def start(self) -> None:
        self.started += 1

    def stop(self) -> None:
        self.stopped += 1

    def heard(self, chunk, now, echoing=False) -> None:
        self.chunks.append((len(chunk), now, echoing))

    def at(self, t: float) -> float:
        return t / self.period

    def find(self, at: float) -> None:
        self.locked, self.found_at, self.lost_at = True, at, None

    def lose(self, at: float) -> None:
        self.locked, self.lost_at = False, at


class Steps(unittest.TestCase):
    def test_the_head_is_lowest_on_the_beat(self):
        for step in set(STEPS):
            for pulse in range(EIGHT):
                for off in (0.15, 0.3, 0.5):
                    self.assertGreater(step(pulse)[0], step(pulse + off)[0], step.__name__)
                    self.assertGreater(step(pulse)[0], step(pulse - off)[0], step.__name__)

    def test_the_body_can_follow_at_every_tempo(self):
        # From the slowest dance (a beat just over FAST_BPM, on every other one) to the fastest.
        for nods in (FAST_BPM / 2, 80, 100, 120, FAST_BPM):
            pulse_s = 60.0 / nods
            size = min(1.0, pulse_s / FULL_SIZE_S)
            ticks = np.arange(0, len(STEPS) * EIGHT * pulse_s, 1 / RATE_HZ)
            poses = [pose_of(shape(t / pulse_s, size)) for t in ticks]
            turn = max(angle_between(a[0], b[0]) for a, b in zip(poses, poses[1:]))
            flick = max(float(np.max(np.abs(a[1] - b[1]))) for a, b in zip(poses, poses[1:]))
            with self.subTest(nods):
                self.assertLess(turn, MAX_HEAD_STEP)  # also from one step into the next
                self.assertLess(flick, MAX_ANTENNA_STEP)
                self.assertTrue(all(clear_of_lip(head) is head for head, _, _ in poses))
                self.assertTrue(all(left <= 0 <= right for _, (left, right), _ in poses))  # antennas lean out, never in


class Mode(unittest.TestCase):
    def test_no_dance_without_a_beat(self):
        beat = _Beat()
        dance = DanceAlong(beat, head_lead_s=0.2, antenna_lead_s=0.1)
        self.assertIsNone(dance.pose(10.0))  # not asked to
        dance.start()
        dance.start()
        self.assertEqual(beat.started, 1)
        self.assertIsNone(dance.pose(10.0))  # listening for a beat
        beat.find(10.0)
        head, antennas, yaw = dance.pose(10.0)
        # The head two tenths of a second ahead of the count, the antennas one.
        np.testing.assert_allclose(head, pose_of(shape((10.0 + 0.2) / beat.period))[0])
        np.testing.assert_allclose(antennas, pose_of(shape((10.0 + 0.1) / beat.period))[1])
        beat.lose(12.0)
        self.assertIsNone(dance.pose(12.5))
        dance.stop()
        dance.stop()
        self.assertEqual(beat.stopped, 1)
        self.assertFalse(dance.on)

    def test_a_fast_beat_gets_a_nod_on_every_other_one(self):
        for bpm, per_beat in ((100, 1), (FAST_BPM - 1, 1), (FAST_BPM + 1, 0.5), (174, 0.5)):
            beat = _Beat(bpm)
            dance = DanceAlong(beat, head_lead_s=0.0, antenna_lead_s=0.0)
            dance.start()
            beat.find(1.0)
            t = 40 * beat.period  # on the fortieth beat
            pulse_s = beat.period / per_beat
            np.testing.assert_allclose(dance.pose(t)[0], pose_of(shape(40 * per_beat, min(1.0, pulse_s / FULL_SIZE_S)))[0])

    def test_it_ends_by_itself(self):
        beat = _Beat()
        dance = DanceAlong(beat)
        self.assertIsNone(dance.news(time.monotonic() + 1000))  # not dancing: nothing to end
        dance.start()
        t0 = time.monotonic()
        self.assertIsNone(dance.news(t0 + FIND_S - 1))
        self.assertEqual(dance.news(t0 + FIND_S + 1), NO_BEAT)
        beat.deaf_s = 20.0  # RMO talked for 20 of those seconds: it hasn't listened for long enough yet
        self.assertIsNone(dance.news(t0 + FIND_S + 19))
        self.assertEqual(dance.news(t0 + FIND_S + 21), NO_BEAT)
        beat.find(t0 + 5)
        self.assertIsNone(dance.news(t0 + FIND_S + 1000))  # with a beat, it goes on as long as the music does
        beat.lose(t0 + 100)
        self.assertIsNone(dance.news(t0 + 100 + GONE_S - 1))
        self.assertEqual(dance.news(t0 + 100 + GONE_S + 1), OVER)
        beat.find(t0 + 105)  # the next song
        self.assertIsNone(dance.news(t0 + 100 + GONE_S + 1))


class Body(unittest.TestCase):
    def body(self, **kw):
        self.beat = _Beat()
        self.dance = DanceAlong(self.beat, head_lead_s=0.0, antenna_lead_s=0.0)
        return Motion(FakeMini(), None, face_voices=False, dance=self.dance, **kw)

    def test_the_tags_start_and_stop_it(self):
        motion = self.body()
        motion.play(DANCE_ALONG, at=time.monotonic() + 5)
        self.assertTrue(self.dance.on)
        motion.play(STOP_DANCING)
        self.assertFalse(self.dance.on)
        Motion(FakeMini(), None).play(DANCE_ALONG)  # a body that can't dance along does nothing

    def test_listening_is_dancing(self):
        # Exact recording coordinates. Gentle scaling is covered by ExpressionMotion.
        motion = self.body(gentle=False)
        motion.listen()
        now = 50.0
        breathing = motion._want(now)
        motion.play(DANCE_ALONG)
        # No beat yet: the head cocked to one side.
        (head, _, _), ease = motion._want(now)
        self.assertAlmostEqual(math.degrees(angle_between(breathing[0][0], head)), FINDING_TILT, delta=0.1)
        self.assertLess(ease, MOVE_EASE)
        # A beat: the dance, followed as closely as a recording.
        self.beat.find(now)
        (head, antennas, _), ease = motion._want(now)
        np.testing.assert_allclose(head, self.dance.pose(now)[0], atol=1e-9)
        np.testing.assert_allclose(antennas, self.dance.pose(now)[1])
        self.assertEqual(ease, MOVE_EASE)
        # Thinking and speaking look as they always do.
        for state in (THINKING, SPEAKING):
            motion.set(state)
            (head, _, _), _ = motion._want(now)
            np.testing.assert_allclose(head, clear_of_lip(POSES[state](now)[0]), atol=1e-9)
        motion.listen()
        motion.play(STOP_DANCING)
        np.testing.assert_allclose(motion._want(now)[0][0], breathing[0][0], atol=1e-9)

    def test_no_face_is_followed_while_dancing(self):
        motion = self.body().start()
        try:
            motion.listen()
            time.sleep(0.15)
            self.assertEqual(motion.mini.following[-1], FOLLOW)
            motion.play(DANCE_ALONG)
            time.sleep(0.15)
            self.assertIsNone(motion.mini.following[-1])
            motion.set(SPEAKING)  # RMO answers someone: it looks at them
            time.sleep(0.15)
            self.assertEqual(motion.mini.following[-1], FOLLOW)
        finally:
            motion.stop()


class _Mic:
    """Stands in for the robot's mic: `seconds` of sound, in frames, then nothing."""

    in_rate, hold, answering = RATE, False, False

    def __init__(self, seconds: float, stop: threading.Event, echoing: bool = False):
        self.frames, self.stop_event, self.echoing = int(seconds * RATE / FRAME), stop, echoing
        self.stopped = 0

    def read(self):
        if not self.frames:
            self.stop_event.set()
            return None
        self.frames -= 1
        return np.zeros(FRAME, dtype=np.float32)

    def duck(self, active):
        assert not active

    def stop(self) -> bool:
        self.stopped += 1
        return True


def _ears(speech: bool = True) -> Listener:
    """A listener whose every frame is speech (or none is), with no models loaded."""
    ears = Listener.__new__(Listener)
    ears._torch = SimpleNamespace(from_numpy=lambda frame: frame)
    ears.vad = mock.MagicMock(return_value=SimpleNamespace(item=lambda: 0.9 if speech else 0.0))
    ears._turns = queue.Queue()
    ears.hearing = ears.dead = False
    ears.head_start = False
    return ears


class Ears(unittest.TestCase):
    def turns(self, ears: Listener) -> list[Turn]:
        out = []
        while not ears._turns.empty():
            if isinstance(item := ears._turns.get(), Turn):
                out.append(item)
        return out

    def test_a_line_is_cut_sooner_over_music(self):
        for music, longest in ((True, MUSIC_TURN_S), (False, listen_mod.MAX_TURN_S)):
            ears, stop = _ears(), threading.Event()
            ears.music = lambda: music
            ears._listen(_Mic(35, stop), stop)
            turns = self.turns(ears)
            self.assertEqual(len(turns), int(35 // longest))
            self.assertAlmostEqual(len(turns[0].audio) / RATE, longest, delta=0.1)

    def test_a_voice_stops_rmo_but_not_over_music(self):
        for music, stopped in ((False, True), (True, False)):
            ears, stop = _ears(), threading.Event()
            ears.music = lambda: music
            mic = _Mic(3, stop, echoing=True)  # RMO is talking the whole time
            ears._listen(mic, stop)
            self.assertEqual(mic.stopped > 0, stopped)

    def test_the_singer_is_not_someone_speaking(self):
        ears = _ears()
        ears.hearing = True
        self.assertTrue(ears.busy)
        ears.music = lambda: True
        self.assertFalse(ears.busy)
        ears._turns.put(object())  # but a line that has ended still waits for the app
        self.assertTrue(ears.busy)

    def test_every_chunk_reaches_the_beat_follower(self):
        ears, stop, beat = _ears(speech=False), threading.Event(), _Beat()
        ears.on_sound = beat.heard
        ears._listen(_Mic(1, stop, echoing=True), stop)
        self.assertEqual(sum(n for n, _, _ in beat.chunks), int(RATE / FRAME) * FRAME)
        self.assertTrue(all(echoing for _, _, echoing in beat.chunks))


class Stopping(unittest.TestCase):
    def test_what_stops_the_dance(self):
        for line in ("Armo, stop dancing.", "Armo, stop!", "Armo stop", "Okay Armo, you can stop now.", "Stop, Armo.",
                     "Armo, that's enough.", "Hey Armo, stop it please.", "Armo, can you stop dancing?",
                     "Arno, enough dancing, thank you.", "Stop dancing, Armo!", "Armo, stop moving.", "Armo, hold still.",
                     "Armo, freeze!", "Reachy, stop.", "Stop dancing."):
            self.assertTrue(stop_dancing(line), line)

    def test_what_does_not(self):
        for line in ("Don't stop me now", "Armo, don't stop dancing!", "Armo, never stop dancing.",
                     "Armo, why did you stop dancing?", "Armo, when will you stop dancing?",
                     "Armo, stop the pasta timer.", "Armo, what time is it?", "Armo, when does the bus stop here?",
                     "Armo, do you like dancing?", "Armo, is that enough flour?"):
            self.assertFalse(stop_dancing(line), line)


class Told(unittest.TestCase):
    def test_the_tags_and_the_section(self):
        with_it = system_prompt(["laugh", "dance"] + list(ALONG))
        self.assertIn("[dance along] dancing in time to music", with_it)
        self.assertIn("[stop dancing] stopping that dance", with_it)
        self.assertIn("## DANCING TO MUSIC", with_it)
        self.assertNotIn("DANCING TO MUSIC", system_prompt(["laugh", "dance"]))
        self.assertNotIn("DANCING TO MUSIC", system_prompt([]))

    def test_the_tag_is_its_lines_move_and_never_spoken(self):
        lines = _Lines(frozenset(ALONG) | {"dance"})
        self.assertEqual(lines.feed(ASKED + " ") + lines.flush(),
                         [Line("Ooh, music! Armo is listening for the beat.", DANCE_ALONG)])
        lines = _Lines(frozenset(ALONG))
        self.assertEqual(lines.feed("[stop dancing] Okay, Armo will sit still now.") + lines.flush(),
                         [Line("Okay, Armo will sit still now.", STOP_DANCING)])


class InTheApp(_App):
    """RMO is asked at 5 seconds to dance to the music, and answers from 6.7
    to 10.7 seconds. Times are seconds after RMO started."""

    ASK = (5, "Armo, dance to the music.")

    def setUp(self):
        super().setUp()
        patch = mock.patch.object(dance_mod, "time", SimpleNamespace(monotonic=self.clock))  # the app's made-up clock
        patch.start()
        self.addCleanup(patch.stop)
        self.beat = _Beat()
        self.dance = DanceAlong(self.beat)
        # The body's own `play`, which is what starts and stops the dance.
        self.motion.play.side_effect = Motion(None, dance=self.dance).play

    def rmo(self, until: float, lines: list[tuple], replies: list[str]) -> list[tuple[float, str]]:
        """What RMO said aloud and when, the greeting left out."""
        self.claude.replies += replies
        speaker = _Speaker(self.clock)
        self.t0 = speaker.t0
        self.ears, self.voice = _Ears(self.clock, until), _Voice(self.clock, speaker)
        for line in lines:
            self.ears.says(*line)
        self.brain = Brain(Notes(Path(self.dir.name) / "notes.md"), self.timers, tags=list(ALONG))
        self.brain.dancing = lambda: self.dance.on
        RMOChat.__new__(RMOChat)._converse(self.robot, speaker, self.motion, self.voice, self.ears, self.brain, Gate(),
                                           self.timers, mock.MagicMock(), threading.Event(), dance=self.dance)
        self.assertEqual(self.claude.replies, [])  # every reply the test wrote was asked for
        return speaker.played[1:]

    def told(self, n: int = -1) -> str:
        """What went to Claude with its nth message, beside the person's words."""
        return str(self.claude.sent[n]["messages"][-2:])

    def test_the_reply_starts_it_and_the_songs_words_go_nowhere(self):
        self.beat.find(0.0)
        said = self.rmo(60, [self.ASK, (12, "Baby, baby, baby, oh."), (14, "Can you feel it?"), (40, "Like baby, baby.")],
                        [ASKED])
        self.assertEqual([text for _, text in said], ["Ooh, music! Armo is listening for the beat."])
        self.assertTrue(self.dance.on)
        self.assertEqual(len(self.claude.sent), 1)  # not even the lines right after RMO spoke
        self.assertNotIn(DANCING_NOW.strip(), self.told())  # it wasn't dancing yet when it was asked

    def test_armo_stop_ends_it_without_claude(self):
        self.beat.find(0.0)
        said = self.rmo(40, [self.ASK, (15, "Armo, stop dancing.")], [ASKED])
        self.assertEqual([text for _, text in said], ["Ooh, music! Armo is listening for the beat.", STOPPED])
        self.assertLess(said[1][0], 18.0)
        self.assertFalse(self.dance.on)
        self.assertEqual(len(self.claude.sent), 1)
        self.assertIn("Armo, stop dancing. [You were dancing along", self.brain.history[-2]["content"])
        self.assertEqual(self.brain.history[-1]["content"], STOPPED)

    def test_the_name_alone_and_then_stop(self):
        self.beat.find(0.0)
        said = self.rmo(60, [self.ASK, (15, "Armo?"), (18, "Stop dancing."), (40, "Stop dancing.")], [ASKED])
        self.assertEqual([text for _, text in said], ["Ooh, music! Armo is listening for the beat.", STOPPED])
        self.assertEqual(len(self.claude.sent), 1)

    def test_the_songs_stop_is_not_for_rmo(self):
        self.beat.find(0.0)
        self.rmo(40, [self.ASK, (15, "Stop dancing."), (20, "Stop, in the name of love.")], [ASKED])
        self.assertTrue(self.dance.on)
        self.assertEqual(len(self.claude.sent), 1)

    def test_a_question_is_answered_and_the_dance_goes_on(self):
        self.beat.find(0.0)
        said = self.rmo(40, [self.ASK, (15, "Armo, what time is it?")], [ASKED, "It is six o'clock."])
        self.assertEqual(said[-1][1], "It is six o'clock.")
        self.assertIn(DANCING_NOW.strip(), self.told())
        self.assertTrue(self.dance.on)

    def test_claude_can_stop_it_too(self):
        self.beat.find(0.0)
        self.rmo(40, [self.ASK, (15, "Armo, that will do for today.")], [ASKED, "[stop dancing] Okay, Armo will rest now."])
        self.assertFalse(self.dance.on)

    def test_a_nap_ends_it(self):
        self.beat.find(0.0)
        self.rmo(40, [self.ASK, (15, "Armo, go to sleep.")], [ASKED])
        self.assertFalse(self.dance.on)

    def test_rmo_says_when_it_finds_no_beat(self):
        said = self.rmo(80, [self.ASK], [ASKED])
        self.assertEqual([text for _, text in said], ["Ooh, music! Armo is listening for the beat.", LINES[NO_BEAT]])
        self.assertAlmostEqual(said[1][0], said[0][0] + FIND_S, delta=3.0)
        self.assertFalse(self.dance.on)
        self.assertEqual(self.brain.history[-1]["content"], LINES[NO_BEAT])

    def test_rmo_says_when_the_music_has_stopped(self):
        self.beat.find(0.0)
        gone = self.clock() + 30.0  # the beat is lost half a minute in
        real = self.dance.news

        def news(now: float) -> str | None:
            if now >= gone and self.beat.locked:
                self.beat.lose(gone)
            return real(now)

        self.dance.news = news
        said = self.rmo(80, [self.ASK], [ASKED])
        self.assertEqual([text for _, text in said], ["Ooh, music! Armo is listening for the beat.", LINES[OVER]])
        self.assertAlmostEqual(said[1][0], 30.0 + GONE_S, delta=3.0)
        self.assertFalse(self.dance.on)


if __name__ == "__main__":
    unittest.main()
