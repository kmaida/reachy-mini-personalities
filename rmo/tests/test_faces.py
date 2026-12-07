"""Checks for the faces RMO knows that need no robot, no Claude and no real face: `.venv/bin/python -m unittest discover tests`.

  - a face is known only after someone had RMO learn it, and only when it is clearly that person's; two faces are
    never given one name; a face nobody had RMO learn is never stored
  - learning needs one face, the same one, alone in several frames; it refuses a face already known under another
    name, and keeps few signatures and few people; forgetting, by name or everyone; the file, read back after a
    restart
  - Claude is told in words who is there, from one frame per message, and from none while RMO knows nobody
  - [learn face: ...] and [forget face: ...] in a reply are acted on and never spoken; RMO's voice says how it
    went; nothing is learned from a quiet turn, and "not you" takes a learned face back
  - in the app's own loop: no frame is read for a line the gate dropped or during a nap, when the camera is closed

Faces here are made up: a "frame" is a list of who is in it, and a stand-in reader gives each person the same
signature every time, give or take. Of the real reader (YuNet and SFace) only the cropping is checked here; the
rest was checked on the robot, with a real face (see the README).
"""

from __future__ import annotations

import json
import sys
import tempfile
import threading
import unittest
import zlib
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_camera import PICTURE, _Camera  # noqa: E402
from test_memory import _Claude  # noqa: E402
from test_timers import Clock, _Ears, _Speaker, _Voice  # noqa: E402

from rmo_chat import app as app_mod  # noqa: E402
from rmo_chat import brain as brain_mod  # noqa: E402
from rmo_chat.app import Eyes, RMOChat  # noqa: E402
from rmo_chat.brain import FACE_LINES, Brain  # noqa: E402
from rmo_chat.faces import MATCH, Faces, Seen, _fit, _TEMPLATE, crop, in_words  # noqa: E402
from rmo_chat.gate import Gate  # noqa: E402
from rmo_chat.memory import Notes  # noqa: E402
from rmo_chat.people import People  # noqa: E402
from rmo_chat.timers import Timers  # noqa: E402


def signature(person: str, sitting: int = 0, wobble: float = 0.35) -> np.ndarray:
    """A made-up person's signature: the same direction every time, wobbling a little from one frame to the next
    (two frames of one person score about 0.8, two people about 0)."""
    def noise(seed: str) -> np.ndarray:
        return np.random.default_rng(zlib.crc32(seed.encode())).normal(size=128)

    s = noise(person) + wobble * noise(f"{person} {sitting}")
    return s / np.linalg.norm(s)


def frame(*people, sitting: int = 0) -> list:
    """A made-up frame: who is in it, left to right, each `name` or `(name, width in pixels)`."""
    people = [p if isinstance(p, tuple) else (p, 200) for p in people]
    return [(name, (i + 0.5) / len(people), width, sitting) for i, (name, width) in enumerate(people)]


def reader(made_up: list) -> list:
    return [(signature(name, sitting), x, float(width)) for name, x, width, sitting in made_up]


def sitting(*people, frames: int = 6) -> list:
    """Someone holding still for RMO to learn their face."""
    return [frame(*people, sitting=i) for i in range(frames)]


class _Case(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = Path(self.dir.name) / "memory" / "people.json"
        self.faces = self.start()

    def start(self, **kw) -> Faces:
        """RMO starting up: a new reader of the same file."""
        return Faces(self.path, reader, **kw)

    def names(self, *people, **kw) -> list:
        return [seen.name for seen in self.faces.see(frame(*people, **kw))]


class Knowing(_Case):
    def test_known_only_after_learning_and_the_closest_comes_first(self):
        self.assertEqual(self.names("kim"), [None])
        self.assertEqual(self.faces.learn("Kim", sitting("kim")), ("ok", []))
        self.assertEqual(len(self.faces.people["Kim"]), 3)
        self.assertEqual(self.names("kim", sitting=40), ["Kim"])  # another day, another frame
        seen = self.faces.see(frame(("stranger", 150), ("kim", 300), ("leo", 90), sitting=41))
        self.assertEqual([(s.name, s.where) for s in seen],
                         [("Kim", "in front of you"), (None, "on your left"), (None, "on your right")])
        self.assertGreater(seen[0].score, MATCH)
        self.assertLess(seen[1].score, MATCH - 0.1)

    def test_a_face_nobody_had_rmo_learn_is_never_stored(self):
        self.faces.learn("Kim", sitting("kim"))
        before = self.path.read_text()
        for i in range(5):
            self.faces.see(frame("stranger", "leo", "kim", sitting=i))
        self.assertEqual(self.path.read_text(), before)
        # The file: a name, and numbers. Nothing else.
        kept = json.loads(before)
        self.assertEqual({name: list(record) for name, record in kept.items()}, {"Kim": ["faces"]})
        self.assertTrue(all(len(s) == 128 and all(isinstance(v, float) for v in s) for s in kept["Kim"]["faces"]))
        self.assertEqual(sorted(p.name for p in self.path.parent.iterdir()), ["people.json"])

    def test_two_faces_are_never_given_one_name(self):
        self.faces.learn("Kim", sitting("kim"))
        seen = self.faces.see([("kim", 0.2, 150, 7), ("kim", 0.8, 300, 0)])  # the second is the better match
        self.assertEqual([(s.name, s.where) for s in seen], [("Kim", "on your right"), (None, "on your left")])

    def test_not_named_without_a_clear_lead(self):
        # Two people RMO knows whose signatures are almost alike (twins): a face that could be either is nobody's.
        kim = signature("kim", wobble=0)
        twin = kim + 0.3 * signature("kit", wobble=0)
        self.faces.people = {"Kim": [kim], "Kit": [twin / np.linalg.norm(twin)]}
        self.faces.reader = lambda made_up: [(kim, 0.5, 200.0)]
        (seen,) = self.faces.see(None)
        self.assertEqual((seen.name, round(seen.score, 2)), (None, 1.0))
        del self.faces.people["Kit"]
        self.assertEqual(self.faces.see(None)[0].name, "Kim")


class Learning(_Case):
    def test_needs_one_face_the_same_one_alone_in_several_frames(self):
        two = [frame(("leo", 120), ("kim", 320), sitting=i) for i in range(6)]  # whose face would that be?
        for frames in ([], sitting("kim", frames=2), [frame()] * 6, [frame("kim"), frame("leo"), frame("ana"), frame()], two,
                       [frame(), frame(), frame(), frame("kim"), frame("kim", sitting=1), frame()]):
            self.assertEqual(self.faces.learn("Kim", frames), ("no face", []))
        self.assertEqual(self.faces.names(), [])
        self.assertFalse(self.path.exists())
        # Someone walks through two of the frames: the face that held still is the one learned.
        frames = sitting("kim")
        frames[1], frames[4] = frame("leo"), frame(("leo", 400), "kim")
        self.assertEqual(self.faces.learn("Kim", frames)[0], "ok")
        self.assertEqual((self.names("kim", sitting=9), self.names("leo", sitting=9)), (["Kim"], [None]))

    def test_two_people_taking_turns_are_never_stored_under_one_name(self):
        frames = sitting("kim", frames=3) + sitting("leo", frames=3)
        self.assertEqual(self.faces.learn("Kim", frames)[0], "ok")
        self.assertEqual(sorted(self.names(who, sitting=9)[0] is None for who in ("kim", "leo")), [False, True])

    def test_a_face_known_under_another_name_is_refused(self):
        self.faces.learn("Kim", sitting("kim"))
        self.assertEqual(self.faces.learn("Leo", sitting("kim")), ("known as Kim", []))
        self.assertEqual(self.faces.names(), ["Kim"])
        for nothing in ("", "  ", "everyone", "Everybody!"):
            self.assertEqual(self.faces.learn(nothing, sitting("leo")), ("no name", []))

    def test_few_people_and_few_signatures(self):
        faces = self.start(max_people=2, max_each=4)
        self.assertEqual(faces.learn("Kim", sitting("kim"))[0], "ok")
        self.assertEqual(faces.learn("Leo", sitting("leo"))[0], "ok")
        self.assertEqual(faces.learn("Ana", sitting("ana")), ("full", []))
        # Learning a face again (in other light, say) adds to it, and the oldest signatures go first.
        first = [s.copy() for s in faces.people["Kim"]]
        how, before = faces.learn("kim", [frame("kim", sitting=100 + i) for i in range(6)])
        self.assertEqual((how, len(before)), ("ok", 3))
        self.assertEqual((faces.names(), len(faces.people["Kim"])), (["Kim", "Leo"], 4))
        self.assertTrue(np.allclose(faces.people["Kim"][0], first[2]))
        # Taken back, Kim has exactly what there was before, the signature that was pushed out included.
        faces.put_back("Kim", before)
        self.assertTrue(np.allclose(faces.people["Kim"], first))
        self.assertTrue(np.allclose(self.start().people["Kim"], first, atol=1e-4))  # the file rounds

    def test_forgetting_and_taking_back(self):
        self.faces.learn("Kim", sitting("kim"))
        self.faces.learn("Leo", sitting("leo"))
        self.assertEqual(self.faces.forget("Ana"), {})
        self.assertEqual(list(self.faces.forget(" kim. ")), ["Kim"])
        self.assertEqual((self.names("kim"), self.names("leo")), ([None], ["Leo"]))
        self.assertNotIn("Kim", self.path.read_text())
        self.faces.learn("Kim", sitting("kim"))
        gone = self.faces.forget("Everyone")
        self.assertEqual((list(gone), json.loads(self.path.read_text())), (["Leo", "Kim"], {}))
        # Taking back a forgetting: they are known again, as they were.
        for name, before in gone.items():
            self.faces.put_back(name, before)
        self.assertEqual((self.names("kim", sitting=5), self.names("leo", sitting=5)), (["Kim"], ["Leo"]))
        self.faces.forget("everyone")
        # Taking back a face that was new: the person is gone again.
        _, before = self.faces.learn("Kim", sitting("kim"))
        self.faces.put_back("kim", before)
        self.assertEqual((self.faces.names(), json.loads(self.path.read_text())), ([], {}))

    def test_read_back_by_a_new_start_and_a_broken_file_starts_empty(self):
        self.faces.learn("Kim", sitting("kim"))
        again = self.start()
        self.assertEqual([s.name for s in again.see(frame("kim", "leo", sitting=3))], ["Kim", None])
        self.path.write_text("{ not json")
        with self.assertLogs("rmo.people", "ERROR"):
            self.assertEqual(self.start().names(), [])

    def test_nothing_is_learned_or_forgotten_when_the_file_cannot_be_written(self):
        self.faces.learn("Kim", sitting("kim"))
        with mock.patch("rmo_chat.people.os.replace", side_effect=OSError("disk full")), \
                self.assertLogs("rmo.people", "ERROR"):
            for change in (lambda: self.faces.forget("Kim"), lambda: self.faces.learn("Leo", sitting("leo")),
                           lambda: self.faces.put_back("Kim", [])):
                with self.assertRaises(OSError):
                    change()
                self.assertEqual(self.faces.names(), ["Kim"])  # RMO goes on knowing what the file still holds
        self.assertEqual(self.start().names(), ["Kim"])

    def test_a_person_is_one_record_and_faces_touch_only_their_own_part(self):
        # Someone else keeps voices in the same file (as voice recognition will).
        voices = People("voices", self.path)
        voices.save({"Kim": [[0.1, 0.2]], "Ana": [[0.3]]})
        self.faces.learn("kim", sitting("kim"))  # spelled another way: the same record
        self.faces.learn("Leo", sitting("leo"))
        file = json.loads(self.path.read_text())
        self.assertEqual({name: sorted(record) for name, record in file.items()},
                         {"Kim": ["faces", "voices"], "Ana": ["voices"], "Leo": ["faces"]})
        self.assertEqual(self.start().names(), ["Kim", "Leo"])
        # Forgetting faces leaves voices alone, and someone with nothing left is gone from the file.
        self.faces.forget("everyone")
        self.assertEqual(json.loads(self.path.read_text()), {"Kim": {"voices": [[0.1, 0.2]]}, "Ana": {"voices": [[0.3]]}})
        # And the other way round: a voice keeper saving doesn't lose a face learned meanwhile.
        self.faces.learn("Ana", sitting("ana"))
        voices.save({"Kim": [[0.1, 0.2]]})
        self.assertEqual({name: sorted(record) for name, record in json.loads(self.path.read_text()).items()},
                         {"Kim": ["voices"], "Ana": ["faces"]})
        self.assertEqual(voices.load(), {"Kim": [[0.1, 0.2]]})


class Words(unittest.TestCase):
    def test_what_claude_is_told(self):
        kim, stranger = Seen("Kim", 0.7, 0.5, 300), Seen(None, 0.1, 0.1, 150)
        self.assertEqual(in_words([kim], []), "You know nobody's face yet.")
        self.assertEqual(in_words([], ["Kim", "Leo"]), "You know these faces: Kim, Leo. Your camera sees no face right now.")
        self.assertEqual(in_words([kim], ["Kim"]), "You know these faces: Kim. Your camera sees Kim in front of you.")
        self.assertEqual(in_words([kim, stranger, Seen("Leo", 0.6, 0.9, 100)], ["Kim", "Leo"]),
                         "You know these faces: Kim, Leo. Your camera sees Kim in front of you, someone you don’t know on"
                         " your left and Leo on your right. The first is the closest.")


class Cropping(unittest.TestCase):
    def test_the_crop_puts_the_eyes_and_nose_where_sface_wants_them(self):
        # A face tilted 20 degrees and three times the template's size, somewhere in the frame.
        turn = np.deg2rad(20)
        spin = 3.0 * np.array([[np.cos(turn), -np.sin(turn)], [np.sin(turn), np.cos(turn)]])
        points = (spin @ _TEMPLATE.T).T + [900.0, 400.0]
        a, b = _fit(points)
        self.assertLess(np.abs((a @ points.T).T + b - _TEMPLATE).max(), 1e-6)
        # A white dot on the right eye lands on the template's right eye.
        picture = np.zeros((1080, 1920, 3), dtype=np.uint8)
        x, y = points[0].round().astype(int)
        picture[y - 4:y + 5, x - 4:x + 5] = 255
        face = crop(picture, *points)
        self.assertEqual(face.shape, (112, 112, 3))
        bright = np.argwhere(face[:, :, 0] > 128).mean(axis=0)[::-1]
        self.assertLess(np.abs(bright - _TEMPLATE[0]).max(), 1.5)


class _Sight:
    """Stands in for the app's Eyes: hands over made-up frames, and counts what was asked of it."""

    def __init__(self, *people):
        self.people, self.read, self.sat, self.taken = people, 0, 0, 0

    def frame(self) -> list:
        self.read += 1
        return frame(*self.people, sitting=20 + self.read)

    def frames(self) -> list:
        self.sat += 1
        return sitting(*self.people) if self.people else [frame()] * 6

    def look(self) -> bytes:
        self.taken += 1
        return PICTURE


class Telling(_Case):
    """brain.py: what Claude is told about who is there, and learning and forgetting by a reply's tag."""

    def setUp(self):
        super().setUp()
        self.claude = _Claude()
        patch = mock.patch.object(brain_mod.anthropic, "Anthropic", return_value=self.claude)
        patch.start()
        self.addCleanup(patch.stop)
        self.brain = Brain(Notes(Path(self.dir.name) / "notes.md"), Timers(Path(self.dir.name) / "timers.json"), self.faces)
        self.eyes = _Sight("kim")

    def turn(self, heard: str, *replies: str, **kw) -> str:
        self.claude.replies += replies
        kw.setdefault("eyes", self.eyes)
        return " ".join(line.text for line in self.brain.reply(heard, **kw))

    def told(self, request: int = -1) -> str:
        return self.claude.sent[request]["messages"][-1]["content"]

    def test_rmo_never_says_a_face_is_forgotten_or_learned_when_it_was_not_saved(self):
        self.faces.learn("Kim", sitting("kim"))
        with mock.patch("rmo_chat.people.os.replace", side_effect=OSError("disk full")), \
                self.assertLogs("rmo.people", "ERROR"), self.assertLogs("rmo.brain", "ERROR"):
            self.assertEqual(self.turn("Armo, forget my face.", "Okay! [forget face: Kim]"),
                             "Okay! " + FACE_LINES["not saved"])
            self.eyes = _Sight("leo")
            self.assertEqual(self.turn("Armo, I'm Leo, learn my face.", "Hold still, Leo! [learn face: Leo]"),
                             "Hold still, Leo! " + FACE_LINES["not saved"])
        self.assertEqual((self.faces.names(), self.start().names()), (["Kim"], ["Kim"]))
        self.brain.take_back()  # and there is nothing to take back

    def test_no_frame_is_read_while_rmo_knows_nobody(self):
        self.turn("Armo, what time is it?", "Almost nine!")
        self.assertIn("You know nobody's face yet.", self.told())
        self.assertEqual(self.eyes.read, 0)

    def test_claude_is_told_who_is_there_from_one_frame_a_message(self):
        self.faces.learn("Kim", sitting("kim"))
        with self.assertLogs("rmo.brain", "INFO") as log:
            self.turn("Armo, what time is it?", "Almost nine, Kim!")
        self.assertIn("You know these faces: Kim. Your camera sees Kim in front of you.", self.told())
        self.assertEqual(self.eyes.read, 1)
        self.assertTrue(any(r.getMessage().startswith("faces in view: Kim 0.") for r in log.records))
        # When Claude asks to look, both requests say the same, from the same frame.
        self.eyes.people = ("leo", ("kim", 300))
        self.turn("Armo, which one is bigger?", "[look]", "The left one!")
        self.assertEqual(self.eyes.read, 2)
        for request in (-2, -1):
            self.assertIn("Your camera sees Kim on your right and someone you don’t know on your left.", self.told(request))
        # Nobody in view, and no camera at all.
        self.eyes.people = ()
        self.turn("Armo, are you there?", "Yes!")
        self.assertIn("Your camera sees no face right now.", self.told())
        self.eyes.frame = lambda: None  # the camera is stuck: that is not "nobody is there"
        self.turn("Armo, are you there?", "Yes!")
        self.assertIn("Your camera gave no picture just now", self.told())
        self.turn("Armo, are you there?", "Yes!", eyes=None)
        self.assertNotIn("face", self.told())
        # The system prompt stays the same for every request.
        self.assertEqual(len({request["system"][0]["text"] for request in self.claude.sent}), 1)

    def test_a_face_is_learned_when_a_reply_asks_and_the_voice_says_how_it_went(self):
        said = self.turn("Armo, this is Kim, remember my face.", "Okay Kim, look at my camera eyes and hold still! [learn face: Kim]")
        self.assertEqual(said, "Okay Kim, look at my camera eyes and hold still! " + FACE_LINES["ok"].format(name="Kim"))
        self.assertEqual((self.faces.names(), self.eyes.sat), (["Kim"], 1))
        self.assertEqual(self.start().names(), ["Kim"])  # and it is in the file
        self.assertTrue(self.brain.history[-1]["content"].endswith("[learn face: Kim]"))
        # Nobody in front of the camera: nothing is learned, and RMO says so.
        self.eyes.people = ()
        said = self.turn("Armo, this is Leo, learn his face.", "Okay Leo, hold still! [learn face: Leo.]")
        self.assertEqual(said, "Okay Leo, hold still! " + FACE_LINES["no face"])
        # Kim again, under another name.
        self.eyes.people = ("kim",)
        said = self.turn("Armo, I am Leo, learn my face.", "Hold still, Leo! [learn face: Leo]")
        self.assertEqual(said, "Hold still, Leo! " + FACE_LINES["known as"].format(other="Kim"))
        self.assertEqual(self.faces.names(), ["Kim"])

    def test_nothing_is_learned_from_a_quiet_turn_a_cut_off_reply_or_without_a_camera(self):
        self.assertEqual(self.turn("This is Kim, remember her face.", "[quiet] [learn face: Kim]", named=False), "")
        self.claude.replies.append("Okay Kim, hold still for Armo. Here we go! [learn face: Kim]")
        reply = self.brain.reply("Armo, remember my face, I'm Kim.", eyes=self.eyes)
        next(reply)
        reply.close()  # someone talked over RMO
        self.assertEqual(self.turn("Armo, learn my face, I'm Kim.", "Hold still, Kim! [learn face: Kim]", eyes=None),
                         "Hold still, Kim! " + FACE_LINES["no face"])
        self.assertEqual((self.faces.names(), self.eyes.sat), ([], 0))

    def test_forgetting_a_face(self):
        self.faces.learn("Kim", sitting("kim"))
        self.faces.learn("Leo", sitting("leo"))
        self.assertEqual(self.turn("Armo, forget Ana's face.", "Okay! [forget face: Ana]"), "Okay! " + FACE_LINES["not known"])
        self.assertEqual(self.turn("Armo, forget my face.", "Okay, Kim! [forget face: kim]"),
                         "Okay, Kim! " + FACE_LINES["forgot"].format(name="Kim"))
        self.assertEqual(self.faces.names(), ["Leo"])
        self.assertEqual(self.turn("Armo, forget all the faces.", "Okay! [forget face: everyone]"), "Okay! " + FACE_LINES["forgot all"])
        self.assertEqual(self.start().names(), [])

    def test_not_you_takes_back_the_face_the_last_line_taught(self):
        self.faces.learn("Kim", sitting("kim"))
        self.eyes.people = ("leo",)
        self.turn("This is Leo, remember his face.", "Hold still, Leo! [learn face: Leo]", named=False)
        self.assertEqual(self.faces.names(), ["Kim", "Leo"])
        self.brain.told_not_you("Armo, not you.")
        self.assertEqual(self.start().names(), ["Kim"])
        self.brain.told_not_you("Not you.")  # only once
        self.assertEqual(self.faces.names(), ["Kim"])
        # A face that line had RMO forget is known again.
        self.turn("Forget Kim's face.", "Okay! [forget face: Kim]", named=False)
        self.assertEqual(self.faces.names(), [])
        self.brain.told_not_you("Armo, not you.")
        self.assertEqual(self.start().names(), ["Kim"])

    def test_a_reply_nobody_heard_a_word_of_teaches_nothing(self):
        self.turn("Armo, this is Kim, remember my face.", "Hold still, Kim! [learn face: Kim]")
        self.brain.cut_short("Hold still,")  # talked over, but after RMO had begun: kept
        self.assertEqual(self.faces.names(), ["Kim"])
        self.eyes.people = ("leo",)
        self.turn("Armo, this is Leo, remember his face.", "Hold still, Leo! [learn face: Leo]")
        self.brain.cut_short("")
        self.assertEqual(self.start().names(), ["Kim"])

    def test_a_face_is_forgotten_before_one_is_learned(self):
        # Kim's face under a new name, in one reply: the old name has to go first, whatever order the tags come in.
        self.faces.learn("Kim", sitting("kim"))
        said = self.turn("Armo, call me Kimmy from now on.", "Okay, Kimmy, hold still! [learn face: Kimmy] [forget face: Kim]")
        self.assertEqual(self.faces.names(), ["Kimmy"])
        self.assertTrue(said.endswith(FACE_LINES["ok"].format(name="Kimmy")))


class _Seeing(_Camera):
    """The stand-in camera, with made-up frames in it."""

    def frame(self) -> list:
        super().frame()
        return frame("kim", sitting=30 + self.read)


class InTheApp(_Case):
    """The app's own loop with stand-ins: when the camera is read to see who is there."""

    def setUp(self):
        super().setUp()
        self.clock = Clock()
        self.claude = _Claude()
        for patch in (
            mock.patch.object(brain_mod.anthropic, "Anthropic", return_value=self.claude),
            mock.patch.object(app_mod, "time", SimpleNamespace(monotonic=self.clock, sleep=self.clock.sleep)),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.faces.learn("Kim", sitting("kim"))
        self.camera = _Seeing([])
        self.camera.clock = lambda t0=self.clock(): self.clock() - t0
        self.motion = mock.MagicMock()

    def run_app(self, until: float, lines: list[tuple], replies: list[str]) -> list[str]:
        self.claude.replies += replies
        self.speaker = _Speaker(self.clock)
        ears, voice = _Ears(self.clock, until), _Voice(self.clock, self.speaker)
        for line in lines:
            ears.says(*line)
        timers = Timers(Path(self.dir.name) / "timers.json", now=self.clock)
        brain = Brain(Notes(Path(self.dir.name) / "notes.md"), timers, self.faces)
        self.camera.open()  # as `run` does once RMO is up
        RMOChat.__new__(RMOChat)._converse(mock.MagicMock(), self.speaker, self.motion, voice, ears, brain, Gate(), timers,
                                           Eyes(self.camera, self.motion, self.speaker), threading.Event())
        self.assertEqual(self.claude.replies, [])
        return [text for _, text in self.speaker.played[1:]]

    def test_one_frame_for_a_line_that_reaches_claude_and_none_for_one_that_does_not(self):
        lines = [(5, "Armo, what time is it?"), (30, "Did you feed the cat?"), (40, "What a day."), (50, "Armo, thanks!")]
        said = self.run_app(70, lines, ["Almost nine, Kim!", "You are welcome!"])
        self.assertEqual(said, ["Almost nine, Kim!", "You are welcome!"])
        self.assertEqual(self.camera.read, 2)
        self.assertTrue(all("Your camera sees Kim in front of you." in request["messages"][-1]["content"]
                            for request in self.claude.sent))

    def test_the_camera_is_closed_for_a_nap_and_open_again_after(self):
        lines = [(5, "Armo, go to sleep."), (15, "Armo, what time is it?"), (25, "Armo, who am I?"), (35, "Armo, wake up."),
                 (45, "Armo, who am I?")]
        said = self.run_app(60, lines, ["You are Kim!"])
        self.assertEqual(said[-1], "You are Kim!")
        # Closed for the nap and open again after; the stand-in fails any read while closed, and there
        # was one read in all, for the line after waking.
        (start, woke), (napped,) = self.camera.opened, self.camera.closed
        self.assertTrue(start < napped < 15 < 35 < woke)
        self.assertEqual(self.camera.read, 1)

    def test_a_face_is_learned_after_rmo_has_said_hold_still_with_its_head_still(self):
        self.faces.forget("everyone")
        said = self.run_app(30, [(5, "Armo, this is Kim, remember my face.")],
                            ["Okay Kim, look at my camera eyes and hold still! [learn face: Kim]"])
        self.assertEqual(said, ["Okay Kim, look at my camera eyes and hold still!", FACE_LINES["ok"].format(name="Kim")])
        self.assertEqual(self.faces.names(), ["Kim"])
        self.motion.hold_to_look.assert_called_once()
        # The frames were taken after the sentence had played (two seconds, here), not while it was being said.
        (asked, _), (answered, _) = self.speaker.played[1:]
        self.assertGreaterEqual(answered - asked, 2 + 5 * Eyes.LEARN_EVERY_S)


if __name__ == "__main__":
    unittest.main()
