"""Checks for RMO's eyes that need no robot and no Claude: `.venv/bin/python -m unittest discover tests`.

  - which lines ask RMO to look, and which only sound like it
  - a picture is a small JPEG in memory; a dark frame is brightened; the camera reader is closed except while one is taken
  - a picture goes to Claude with the line that asked for it and with nothing else: once per line at most, with
    the line itself only when it has RMO's name (otherwise only after Claude has judged the line and asked to look),
    and never in the history sent with later lines
  - what RMO saw never becomes a note
  - in the app's own loop, with stand-ins for the robot: no picture for a line the gate dropped, during a nap, for
    table talk after RMO spoke, or when a timer comes due; the head is held still first; no file is opened for
    writing, and the log has the picture's size and nothing of the picture

Claude is replaced by a stand-in that streams a reply written in the test, and the camera by one that hands over a
frame made here. The JPEG is really made (by GStreamer, which the robot's SDK brings).
"""

from __future__ import annotations

import base64
import os
import re
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_memory import _Claude  # noqa: E402
from test_timers import Clock, _Ears, _Speaker, _Voice  # noqa: E402

from rmo_chat import app as app_mod  # noqa: E402
from rmo_chat import brain as brain_mod  # noqa: E402
from rmo_chat import camera as camera_mod  # noqa: E402
from rmo_chat.app import RMOChat  # noqa: E402
from rmo_chat.brain import LOOKED, Brain, Line, _Lines  # noqa: E402
from rmo_chat.camera import Camera, lift, to_jpeg  # noqa: E402
from rmo_chat.gate import Gate, asks_to_look  # noqa: E402
from rmo_chat.memory import Notes  # noqa: E402
from rmo_chat.motion import THINKING  # noqa: E402
from rmo_chat.timers import Timers  # noqa: E402

PICTURE = b"\xff\xd8 a picture, as far as these tests care \xff\xd9"


def pictures(request: dict) -> list[bytes]:
    """Every picture in a request to Claude, history included."""
    return [base64.b64decode(block["source"]["data"])
            for message in request["messages"] if isinstance(message["content"], list)
            for block in message["content"] if block["type"] == "image"]


def jpeg_size(data: bytes) -> tuple[int, int]:
    """Width and height, read from the JPEG's own header."""
    i = 2
    while i < len(data):
        marker, length = data[i + 1], int.from_bytes(data[i + 2:i + 4], "big")
        if marker in (0xC0, 0xC1, 0xC2):
            return int.from_bytes(data[i + 7:i + 9], "big"), int.from_bytes(data[i + 5:i + 7], "big")
        i += 2 + length
    raise ValueError("not a JPEG")


class Phrases(unittest.TestCase):
    def test_lines_that_ask_rmo_to_look(self):
        for line in ("Armo, what am I holding?", "Armo, what color is this?", "Armo, can you see me?", "Armo, look at this!",
                     "Armo, what is this?", "What's this, Armo?", "Armo, what do you see?", "Armo, how do I look?",
                     "Armo, how many fingers am I holding up?", "Armo, what's in my hand?", "Hey Armo, take a look at my drawing.",
                     "Armo, can you read this?", "Armo, what colour is my shirt?", "Armo, who is in front of you?",
                     "Armo, what am I wearing?", "Armo, what does this say?", "Armo, tell me what you see.", "Armo, look at me.",
                     "Armo, see this?", "Armo, what am I doing?", "Armo, use your camera."):
            self.assertTrue(asks_to_look(line), line)

    def test_lines_that_only_sound_like_it(self):
        for line in ("Armo, look left.", "Armo, look up.", "Armo, look up the weather in Paris.", "Armo, do you see what I mean?",
                     "Armo, what color is the sky?", "Armo, what does a platypus look like?", "Armo, see you later!",
                     "Armo, can you see in the dark?", "Armo, have you seen the movie Frozen?", "Armo, what do you look like?",
                     "Armo, look, I don't have time for this.", "Armo, what is this song called?",
                     "Armo, what is that supposed to mean?", "Armo, how do I look up a word in the dictionary?",
                     "Armo, what did you see at the zoo?", "Armo, did you see that game last night?",
                     "Armo, look at it this way, it's only a game.", "Armo, what is this I hear about a party?",
                     "Armo, how many days are there in a week?", "Armo, what are they doing in the news today?",
                     "Armo, who's there?", "Armo, how does that look to you, a picnic on Saturday?", "Armo, what time is it?",
                     "Armo, can you look after my seat?", "Armo, read me a story."):
            self.assertFalse(asks_to_look(line), line)


class _Reader:
    """Stands in for the SDK's camera reader, which the SDK opens when the app connects."""

    def __init__(self):
        self.is_open, self.opened = True, 0

    def open(self) -> None:
        self.is_open, self.opened = True, self.opened + 1

    def close(self) -> None:
        self.is_open = False


class _Media:
    """Stands in for `mini.media`: hands over `frame`, and only while the reader is open."""

    def __init__(self, frame: np.ndarray | None):
        self.camera, self.frame, self.grabs = _Reader(), frame, 0

    def get_frame(self):
        assert self.camera.is_open, "a frame was read while the reader was closed"
        self.grabs += 1
        return self.frame


def room(brightness: int = 120) -> np.ndarray:
    """A 1920x1080 frame like the robot's: a gradient with a bright lamp in one corner."""
    frame = np.full((1080, 1920, 3), brightness, dtype=np.uint8)
    frame[:, :, 0] = np.linspace(brightness // 2, brightness, 1920, dtype=np.uint8)
    frame[:300, :300] = min(255, brightness * 2)
    return frame


class Pictures(unittest.TestCase):
    def test_a_small_jpeg_in_memory_with_the_reader_closed_before_and_after(self):
        media = _Media(room())
        eyes = Camera(media)
        self.assertFalse(media.camera.is_open)  # closed as soon as RMO starts
        self.assertEqual(media.grabs, 0)
        with self.assertLogs("rmo.camera", "INFO") as log:
            jpeg = eyes.picture()
        self.assertEqual(jpeg[:2], b"\xff\xd8")
        self.assertEqual(jpeg_size(jpeg), (960, 540))
        self.assertLess(len(jpeg), 200_000)
        self.assertEqual((media.camera.opened, media.grabs, media.camera.is_open), (1, 1, False))
        # The log has that a picture was taken, and its size: nothing else.
        self.assertEqual(len(log.records), 1)
        self.assertRegex(log.records[0].getMessage(), r"^took a picture: 960x540 JPEG, \d+ bytes, in \d\.\d\ds$")

    def test_a_dark_frame_is_brightened_and_a_bright_one_left_alone(self):
        bright = room(120)
        self.assertIs(lift(bright)[0], bright)
        dark = room(12)
        lifted, by = lift(dark)
        self.assertGreater(by, 3)
        self.assertGreater(np.median(lifted), 3 * np.median(dark))
        self.assertGreater(len(to_jpeg(lifted)[0]), 0)
        with self.assertLogs("rmo.camera", "INFO") as log:
            Camera(_Media(dark)).picture()
        self.assertIn("dark so brightened", log.records[0].getMessage())

    def test_no_frame_or_no_camera_is_no_picture(self):
        media = _Media(None)
        with mock.patch.object(camera_mod, "FRAME_WAIT_S", 0.05), self.assertLogs("rmo.camera", "WARNING"):
            self.assertIsNone(Camera(media).picture())
        self.assertFalse(media.camera.is_open)
        with self.assertLogs("rmo.camera", "WARNING"):
            self.assertIsNone(Camera(SimpleNamespace(camera=None)).picture())


class _Look:
    """Stands in for the app's `look`: counts the pictures taken."""

    def __init__(self, picture: bytes | None = PICTURE):
        self.picture, self.taken = picture, 0

    def __call__(self) -> bytes | None:
        self.taken += 1
        return self.picture


class Looking(unittest.TestCase):
    """brain.py: when a picture is taken, and where it goes."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.claude = _Claude()
        patch = mock.patch.object(brain_mod.anthropic, "Anthropic", return_value=self.claude)
        patch.start()
        self.addCleanup(patch.stop)
        self.notes = Notes(Path(self.dir.name) / "notes.md")
        self.brain = Brain(self.notes, Timers(Path(self.dir.name) / "timers.json"))
        self.look = _Look()

    def turn(self, heard: str, *replies: str, **kw) -> str:
        self.claude.replies += replies
        kw.setdefault("look", self.look)
        return " ".join(line.text for line in self.brain.reply(heard, **kw))

    def note(self) -> str:
        """What went beside the last message: the time, and whether RMO looked."""
        return self.claude.sent[-1]["messages"][-1]["content"]

    def test_the_marker_is_found_however_it_streams_in_and_never_spoken(self):
        for chunk in (1, 2, 5, 9):
            lines, out = _Lines(), []
            for i in range(0, len("[look]"), chunk):
                out += lines.feed("[look]"[i:i + chunk])
            self.assertEqual((out + lines.flush(), lines.look), ([], True), chunk)
        lines = _Lines()  # a move that starts the same way is still a move
        self.assertEqual(lines.feed("[look left] Okay, Armo is looking left! ") + lines.flush(),
                         [Line("Okay, Armo is looking left!", "look left")] if "look left" in lines.tags else
                         [Line("Okay, Armo is looking left!")])
        self.assertFalse(lines.look)

    def test_a_picture_goes_with_the_line_that_asked_and_only_that_one(self):
        self.assertEqual(self.turn("Armo, what is seven times eight?", "Fifty-six!"), "Fifty-six!")
        self.assertEqual((self.look.taken, pictures(self.claude.sent[-1])), (0, []))

        self.assertEqual(self.turn("Armo, what am I holding?", "A red apple, Armo thinks!", see=True),
                         "A red apple, Armo thinks!")
        self.assertEqual(self.look.taken, 1)
        self.assertEqual(len(self.claude.sent), 2)  # one request: the picture went with the line
        self.assertEqual(pictures(self.claude.sent[-1]), [PICTURE])
        asked = self.claude.sent[-1]["messages"][-2]["content"]
        self.assertEqual([block["type"] for block in asked], ["image", "text"])
        self.assertEqual(asked[1]["text"], "Armo, what am I holding?")
        self.assertIn("You looked", self.note())

        self.turn("Armo, tell me a joke.", "Why did the robot cross the road?")
        self.assertEqual((self.look.taken, pictures(self.claude.sent[-1])), (1, []))

    def test_claude_can_ask_to_look(self):
        said = self.turn("Armo, which one is bigger?", "[look]", "The one on your left is bigger!")
        self.assertEqual(said, "The one on your left is bigger!")
        self.assertEqual(self.look.taken, 1)
        first, second = self.claude.sent
        self.assertEqual((pictures(first), pictures(second)), ([], [PICTURE]))
        # The second request is the first with the picture: no "[look]" turn in between.
        self.assertEqual(len(second["messages"]), len(first["messages"]))
        self.assertEqual(self.brain.history[-1]["content"], "The one on your left is bigger!")

    def test_one_picture_a_line_at_most(self):
        self.assertEqual(self.turn("Armo, what is this?", "[look]", see=True), "")
        self.assertEqual(self.turn("Armo, which one is bigger?", "[look]", "[look]"), "")
        self.assertEqual((self.look.taken, len(self.claude.sent)), (2, 3))

    def test_without_the_name_only_once_claude_has_judged_the_line(self):
        self.turn("Armo, what color is this?", "It is red!", see=True)
        # These words ask plainly, but they came without the name: no picture goes with them, and they
        # turn out to be for someone else.
        self.turn("Dad, can you see this?", "[quiet]", named=False, see=True)
        self.assertEqual((self.look.taken, pictures(self.claude.sent[-1])), (1, []))
        # This one Claude takes as carrying on with RMO, and asks to look.
        self.assertEqual(self.turn("And this one?", "[look]", "That one is green!", named=False, see=True),
                         "That one is green!")
        self.assertEqual(self.look.taken, 2)
        self.assertEqual([pictures(request) for request in self.claude.sent[-2:]], [[], [PICTURE]])

    def test_with_no_camera_rmo_cannot_look(self):
        self.assertEqual(self.turn("Armo, what am I holding?", "Armo can't see right now.", see=True, look=None),
                         "Armo can't see right now.")
        self.assertEqual(self.turn("Armo, which one is bigger?", "[look]", look=None), "")
        self.assertTrue(all(pictures(request) == [] for request in self.claude.sent))

    def test_when_the_camera_gives_nothing_claude_is_told(self):
        self.look.picture = None
        self.turn("Armo, what am I holding?", "Oh no, Armo's camera eyes see nothing right now.", see=True)
        self.assertEqual((self.look.taken, pictures(self.claude.sent[-1])), (1, []))
        self.assertIn("your camera gave no picture", self.note())
        self.turn("Armo, which one is bigger?", "[look]", "Armo can't see right now.")
        self.assertEqual((self.look.taken, pictures(self.claude.sent[-1])), (2, []))

    def test_the_history_keeps_the_words_and_not_the_picture(self):
        self.turn("Armo, what am I holding?", "A red apple, Armo thinks!", see=True)
        self.turn("Armo, which one is bigger?", "[look]", "The one on your left!")
        self.assertEqual(self.brain.history, [
            {"role": "user", "content": "Armo, what am I holding?" + LOOKED},
            {"role": "assistant", "content": "A red apple, Armo thinks!"},
            {"role": "user", "content": "Armo, which one is bigger?" + LOOKED},
            {"role": "assistant", "content": "The one on your left!"},
        ])
        # So the next line carries no picture, however far back the look was.
        self.turn("Armo, what did you say it was?", "A red apple!")
        self.assertEqual(pictures(self.claude.sent[-1]), [])
        self.assertNotIn(base64.b64encode(PICTURE).decode(), repr(self.claude.sent[-1]))
        # Interrupted mid-answer, it is the same.
        self.claude.replies.append("It is a very long answer. With a second sentence.")
        reply = self.brain.reply("Armo, what is this?", look=self.look, see=True)
        next(reply)
        reply.close()
        self.brain.cut_short("It is a")
        self.assertEqual(self.brain.history[-2:], [{"role": "user", "content": "Armo, what is this?" + LOOKED},
                                                   {"role": "assistant", "content": "It is a"}])

    def test_what_rmo_saw_is_never_a_note(self):
        self.turn("Armo, who is in front of you?", "Someone in a blue shirt! [remember: Kim wears a blue shirt]", see=True)
        self.turn("Armo, do you like my drawing?", "[look]", "Armo loves it! [remember: Sam drew a purple cat]")
        self.assertEqual(self.notes.load(), [])
        self.assertNotIn("remember", repr(self.brain.history))
        # Told in words, with no picture, it is a note like any other.
        self.turn("Armo, remember that Sam drew a purple cat.", "Okay! [remember: Sam drew a purple cat]")
        self.assertEqual(self.notes.load(), ["Sam drew a purple cat"])


class _Writes:
    """Every file the Python code opens for writing while `on`. (An audit hook can't be taken out again, so there
    is one for the whole run, and it only listens when a test says so.)"""

    def __init__(self):
        self.on, self.seen = False, []
        sys.addaudithook(self._hook)

    def _hook(self, event: str, args: tuple) -> None:
        if self.on and event == "open":
            path, mode, flags = args
            writing = (any(c in mode for c in "wax+") if isinstance(mode, str)
                       else bool(flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND)))
            if writing:
                self.seen.append(str(path))


WRITES = _Writes()


class _Eyes:
    """Stands in for camera.Camera: counts the pictures, and notes each one in `events`."""

    def __init__(self, events: list):
        self.events, self.taken = events, 0

    def picture(self) -> bytes:
        self.taken += 1
        self.events.append("picture")
        return PICTURE


class InTheApp(unittest.TestCase):
    """The app's own loop, from the greeting on, with stand-ins for the robot, the voice, the ears and Claude."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.clock = Clock()
        self.claude = _Claude()
        for patch in (
            mock.patch.object(brain_mod.anthropic, "Anthropic", return_value=self.claude),
            mock.patch.object(app_mod, "time", SimpleNamespace(monotonic=self.clock, sleep=self.clock.sleep)),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.events: list = []  # what the body and the camera did, in order
        self.robot, self.motion = mock.MagicMock(), mock.MagicMock()
        self.motion.hold_to_look.side_effect = lambda: self.events.append("held")
        self.motion.set.side_effect = lambda state: self.events.append(state)
        self.eyes = _Eyes(self.events)
        self.timers = Timers(Path(self.dir.name) / "timers.json", now=self.clock)

    def run_app(self, until: float, lines: list[tuple], replies: list[str], eyes=None) -> list[str]:
        """Run RMO for `until` seconds while people say `lines` (when, what) and Claude answers with `replies`.
        Returns what RMO said aloud, the greeting left out."""
        self.claude.replies += replies
        speaker = _Speaker(self.clock)
        ears, voice = _Ears(self.clock, until), _Voice(self.clock, speaker)
        for line in lines:
            ears.says(*line)
        brain = Brain(Notes(Path(self.dir.name) / "notes.md"), self.timers)
        RMOChat.__new__(RMOChat)._converse(self.robot, speaker, self.motion, voice, ears, brain, Gate(), self.timers,
                                           eyes or self.eyes, threading.Event())
        self.assertEqual(self.claude.replies, [])  # every reply the test wrote was asked for
        self.brain = brain
        return [text for _, text in speaker.played[1:]]

    def test_one_picture_for_a_line_that_asks_by_name_with_the_head_held_still(self):
        said = self.run_app(40, [(5, "Armo, what am I holding?"), (20, "Armo, what is seven times eight?")],
                            ["A red apple, Armo thinks!", "Fifty-six!"])
        self.assertEqual(said, ["A red apple, Armo thinks!", "Fifty-six!"])
        self.assertEqual(self.eyes.taken, 1)
        self.assertEqual([pictures(request) for request in self.claude.sent], [[PICTURE], []])
        # Still first, then the picture, then back to thinking; and still only that once.
        at = self.events.index("picture")
        self.assertEqual(self.events[at - 1:at + 2], ["held", "picture", THINKING])
        self.assertEqual(self.events.count("held"), 1)

    def test_claude_asks_and_rmo_looks(self):
        said = self.run_app(20, [(5, "Armo, which one is bigger?")], ["[look]", "The one on your left!"])
        self.assertEqual((said, self.eyes.taken), (["The one on your left!"], 1))
        self.assertEqual([pictures(request) for request in self.claude.sent], [[], [PICTURE]])

    def test_never_for_a_line_the_gate_dropped(self):
        # Half a minute after the greeting, with no name: the line stays on the Mac.
        said = self.run_app(60, [(30, "What am I holding?"), (40, "Look at this!"), (50, "Can you see me?")], [])
        self.assertEqual((said, self.eyes.taken, self.claude.sent), ([], 0, []))
        self.assertNotIn("held", self.events)

    def test_never_during_a_nap(self):
        lines = [(5, "Armo, go to sleep."), (15, "Armo, what am I holding?"), (25, "Armo, look at this!"),
                 (35, "Can you see me?")]
        said = self.run_app(60, lines, [])
        self.assertEqual(len(said), 1)  # only the good-night line
        self.assertEqual((self.eyes.taken, self.claude.sent), (0, []))
        self.assertNotIn("held", self.events)

    def test_never_for_table_talk_after_rmo_spoke(self):
        # Both lines come without the name, in the ten seconds after RMO spoke, and sound like asking. They
        # reach Claude as follow-ups, with no picture, and Claude judges they weren't for RMO.
        lines = [(5, "Armo, what color is this?"), (9.5, "Dad, can you see this?"), (20, "Armo, tell me a joke."),
                 (24.5, "What is this? Who left the milk out?")]
        said = self.run_app(40, lines, ["It is red!", "[quiet]", "Why did the robot cross the road?", "[quiet]"])
        self.assertEqual(said, ["It is red!", "Why did the robot cross the road?"])
        self.assertEqual([len(pictures(request)) for request in self.claude.sent], [1, 0, 0, 0])
        self.assertEqual(self.eyes.taken, 1)

    def test_a_follow_up_looks_when_claude_asks(self):
        lines = [(5, "Armo, what color is this?"), (9.5, "And what is this?")]
        said = self.run_app(30, lines, ["It is red!", "[look]", "A spoon!"])
        self.assertEqual(said, ["It is red!", "A spoon!"])
        self.assertEqual([len(pictures(request)) for request in self.claude.sent], [1, 0, 1])
        self.assertEqual(self.eyes.taken, 2)

    def test_never_when_a_timer_comes_due(self):
        said = self.run_app(90, [(5, "Armo, set a timer for twenty seconds.")], ["Okay, twenty seconds! [timer: 20 | egg]"])
        self.assertEqual(len(said), 3)  # the answer, the timer, the timer once more
        self.assertEqual(self.eyes.taken, 0)
        self.assertNotIn("held", self.events)

    def test_nothing_is_written_and_the_log_has_only_the_size(self):
        # The real camera code this time, on a made-up frame.
        frame = np.random.default_rng(7).integers(0, 255, (1080, 1920, 3), dtype=np.uint8)
        eyes = Camera(SimpleNamespace(camera=mock.MagicMock(), get_frame=lambda: frame))
        before = sorted(p.name for p in Path(self.dir.name).rglob("*"))
        WRITES.seen.clear()
        WRITES.on = True
        try:
            with self.assertLogs("rmo", "DEBUG") as log:
                said = self.run_app(40, [(5, "Armo, what am I holding?"), (20, "Armo, which one is bigger?")],
                                    ["A red apple, Armo thinks!", "[look]", "The one on your left!"], eyes=eyes)
        finally:
            WRITES.on = False
        self.assertEqual(said, ["A red apple, Armo thinks!", "The one on your left!"])
        sent = [pictures(request) for request in self.claude.sent]
        self.assertEqual([len(p) for p in sent], [1, 0, 1])
        jpeg = sent[0][0]
        self.assertEqual(jpeg_size(jpeg), (960, 540))

        self.assertEqual(WRITES.seen, [])  # no file opened for writing, anywhere
        self.assertEqual(sorted(p.name for p in Path(self.dir.name).rglob("*")), before)
        # The log: two pictures taken, with their sizes, and not a piece of either.
        messages = [record.getMessage() for record in log.records]
        taken = [m for m in messages if m.startswith("took a picture")]
        self.assertEqual(len(taken), 2)
        self.assertTrue(all(re.fullmatch(r"took a picture: 960x540 JPEG, \d+ bytes, in \d\.\d\ds", m) for m in taken), taken)
        encoded = base64.b64encode(jpeg).decode()
        for message in messages:
            self.assertLess(len(message), 300, message)
            self.assertNotIn(encoded[:24], message)
            self.assertNotIn(encoded[400:424], message)
            self.assertNotIn("\\xff\\xd8", message)
        # Nor is it in what RMO keeps of the conversation.
        self.assertNotIn(encoded[:24], repr(self.brain.history))
        self.assertTrue(all(isinstance(turn["content"], str) for turn in self.brain.history))


if __name__ == "__main__":
    unittest.main()
