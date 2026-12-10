"""Checks for the voices RMO knows that need no robot and no Claude: `.venv/bin/python -m unittest discover tests`.

  - a voice gets a name only after `learn`, and only when it clearly matches one person and is clearly ahead of
    the next; a line too short to tell is nobody's, read only for who it is most like, and one with too little
    speech for that isn't read at all; hearing stores nothing
  - learning needs enough speech, in more than one piece, all in one voice; it refuses a voice RMO has under
    another name, another voice under a name RMO has, and anything that couldn't be a name; few signatures and few
    people are kept; forgetting, by name or everyone
  - a learning or a forgetting can be taken back
  - the file (people.py's, shared with faces): a voice goes into the person's one record and leaves their face
    alone; read back after a restart; a broken one, or entries that aren't signatures, never stop RMO; when it
    can't be written nothing is learned or forgotten, in memory either
  - a line too short to tell keeps the name of the last line the voice named, only from the same direction, only
    when it sounds most like that person, and only for a moment; a kept name is never passed on; switched off,
    nothing is kept and the log says what would have been
  - Claude is told in words whose voice a message came in: from the sound of each message that reaches it, read
    once, and from none while RMO knows nobody's voice
  - [learn voice: ...] in a reply starts a lesson: the next lines are listened to for the voice only, their words
    never sent or kept, until there is enough or RMO gives up; RMO's voice says how it went. [forget voice: ...]
    forgets at once. A quiet turn starts nothing, and "not you" takes a lesson, a learned voice or a forgetting back
  - in the app's own loop: no voice is read for a line the gate dropped or during a nap; a whole lesson, from
    "learn my voice" to RMO knowing who is speaking
  - the sound itself: the fbank is Kaldi's, number for number (tests/data/fbank_kaldi.npz holds a short sound and
    its fbank as kaldi-native-fbank 1.23.3 computed it, 2026-12-06); which rows are speech; equal pieces
  - voice_who.py's counts, including lines from someone whose voice wasn't learned
  - the real models, when the voice model is already on this Mac, on two of the Mac's own voices: one voice scores
    alike from one sentence to the next and unlike the other, the quiet around it isn't counted as speech, and
    learning and hearing work from end to end

Apart from that last part, voices here are made up: a "clip" is a stretch of samples that all carry one person's
number, and a stand-in reader gives each person the same signature every time, give or take. Speech by two people
comes out as a blend of theirs.
"""

from __future__ import annotations

import json
import subprocess
import math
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

from test_memory import _Claude  # noqa: E402
from test_timers import Clock, _Ears, _Speaker, _Voice  # noqa: E402

import voice_who  # noqa: E402
from rmo_chat import app as app_mod  # noqa: E402
from rmo_chat import brain as brain_mod  # noqa: E402
from rmo_chat import voices as voices_mod  # noqa: E402
from rmo_chat.app import RMOChat  # noqa: E402
from rmo_chat.brain import (IN_NO_VOICE, IN_PLACE, IN_VOICE, LESSON_LINES, LESSON_S, NO_VOICES, VOICE_LINES, VOICE_ONLY,  # noqa: E402
                            VOICE_STOPPED, Brain)
from rmo_chat.gate import Gate  # noqa: E402
from rmo_chat.memory import Notes  # noqa: E402
from rmo_chat.timers import Timers  # noqa: E402
from rmo_chat import people as people_mod  # noqa: E402
from rmo_chat import voices as voices_mod  # noqa: E402
from rmo_chat.people import People  # noqa: E402
from rmo_chat.voices import (AMONG_LEAD, AMONG_MATCH, AMONG_TELL_S, FRAME_S, KEEP_DEG, KEEP_S, LEAD, LEARN_S,  # noqa: E402
                             MATCH, MELS, PIECE_S, RATE, SHIFT, SIZE, TELL_S, VAD_FRAME, Heard, Place, Reader, Voices,
                             fbank, in_words, named, pieces, spoken)

PEOPLE = ["Kim", "Sam", "Alex", "Robin", "Jo"]


def signature(person: str, moment: int = 0, wobble: float = 0.35) -> np.ndarray:
    """A made-up person's signature: the same direction every time, wobbling a little from one stretch of speech
    to the next (two stretches by one person score about 0.9, two people about 0)."""
    def noise(seed: str) -> np.ndarray:
        return np.random.default_rng(zlib.crc32(seed.encode())).normal(size=SIZE)

    s = noise(person) + wobble * noise(f"{person} {moment}")
    return s / np.linalg.norm(s)


def clip(person: str, seconds: float) -> np.ndarray:
    """A made-up clip of one person talking: every sample is that person's number."""
    return np.full(round(seconds * RATE), PEOPLE.index(person) + 1, dtype=np.float32)


def quiet(seconds: float) -> np.ndarray:
    return np.zeros(round(seconds * RATE), dtype=np.float32)


class _Reader:
    """The stand-in reader. A clip's speech is its samples that aren't quiet, one kept per FRAME_S and still
    carrying its speaker's number; a stretch's signature is its speakers' signatures, blended by their share."""

    def speech(self, audio: np.ndarray) -> np.ndarray:
        return audio[audio > 0][::SHIFT]

    def sign(self, rows: np.ndarray) -> np.ndarray:
        who, share = np.unique(rows.astype(int), return_counts=True)
        s = sum(n * signature(PEOPLE[w - 1], moment=len(rows) + 7 * int(rows.sum())) for w, n in zip(who, share))
        return s / np.linalg.norm(s)


class _Fixed(_Reader):
    """A reader whose signatures are given: `voices[n]` for speech carrying the number n."""

    def __init__(self, voices: dict[int, np.ndarray]):
        self.voices = voices

    def sign(self, rows: np.ndarray) -> np.ndarray:
        return self.voices[int(rows[0])]


class _Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "memory" / "people.json"

    def voices(self, reader=None) -> Voices:
        return Voices(self.path, reader or _Reader())


class Hearing(_Case):
    def test_a_voice_has_a_name_only_after_it_is_learned(self):
        v = self.voices()
        before = v.hear(clip("Kim", 3))
        self.assertEqual((before.name, before.too_short), (None, False))
        self.assertFalse(self.path.exists())  # hearing someone stores nothing
        for person in ("Kim", "Sam"):
            self.assertEqual(v.learn(person, [clip(person, 10)])[0], "ok")
        for person in ("Kim", "Sam"):
            heard = v.hear(clip(person, 2.5))
            self.assertEqual(heard.name, person)
            self.assertGreaterEqual(heard.score, MATCH)
        stranger = v.hear(clip("Alex", 3))
        self.assertIsNone(stranger.name)
        self.assertLess(stranger.score, MATCH)
        self.assertEqual(list(json.loads(self.path.read_text())), ["Kim", "Sam"])  # and Alex's voice isn't kept

    def test_a_line_too_short_to_tell_is_nobodys(self):
        v = self.voices()
        v.learn("Kim", [clip("Kim", 12)])
        heard = v.hear(clip("Kim", TELL_S - 0.2))  # read for who it is most like, and nobody's however well it scores
        self.assertEqual((heard.name, heard.too_short, set(heard.scores)), (None, True, {"Kim"}))
        self.assertGreater(heard.score, MATCH)
        with mock.patch.object(v.reader, "sign", side_effect=AssertionError("read a line with too little speech")):
            self.assertEqual(v.hear(clip("Kim", AMONG_TELL_S - 0.1)).scores, {})
            self.assertTrue(v.hear(quiet(3)).too_short)  # no speech at all

    def test_a_name_needs_a_close_match_and_a_clear_lead(self):
        just, clear = MATCH + 0.001, 0.9
        for scores, expected in [
            ({}, (None, 0.0)),
            ({"Kim": just}, ("Kim", just)),
            ({"Kim": MATCH - 0.001}, (None, MATCH - 0.001)),  # not close enough to anyone
            ({"Kim": just, "Sam": just - LEAD - 0.001}, ("Kim", just)),
            ({"Sam": clear - LEAD - 0.001, "Kim": clear}, ("Kim", clear)),
            ({"Kim": clear, "Sam": clear - LEAD + 0.001}, (None, clear)),  # two people it could be: neither is named
            ({"Kim": clear, "Sam": clear}, (None, clear)),
        ]:
            self.assertEqual(named(scores), expected, scores)

    def test_a_person_scores_by_the_best_of_their_signatures(self):
        v = self.voices()
        near, far = signature("Kim", 1), signature("Kim", 2, wobble=3)
        v.people = {"Kim": [far, near], "Sam": [signature("Sam")]}
        scores = v.score(near)
        self.assertAlmostEqual(scores["Kim"], 1.0)
        self.assertLess(scores["Sam"], 0.3)


class Learning(_Case):
    def test_needs_enough_speech(self):
        v = self.voices()
        self.assertEqual(v.learn("Kim", [clip("Kim", LEARN_S - 1)])[0], "too short")
        self.assertEqual(v.learn("Kim", [np.concatenate([clip("Kim", 3), quiet(20)])])[0], "too short")
        self.assertEqual(v.learn("Kim", [clip("Kim", TELL_S - 0.2)] * 20)[0], "too short")  # scraps don't add up
        self.assertEqual(v.names(), [])
        self.assertFalse(self.path.exists())

    def test_one_piece_has_nothing_to_agree_with(self):
        said = clip("Kim", 1.3 * PIECE_S)
        with mock.patch.object(voices_mod, "LEARN_S", PIECE_S):  # enough speech, then, but all of it in one piece
            self.assertEqual(len(pieces(_Reader().speech(said))), 1)
            self.assertEqual(self.voices().learn("Kim", [said])[0], "too short")

    def test_several_things_someone_said_add_up(self):
        v = self.voices()
        self.assertEqual(v.learn("Kim", [clip("Kim", 3), clip("Kim", 3.5), clip("Kim", 2.5)])[0], "ok")
        self.assertEqual(v.hear(clip("Kim", 2)).name, "Kim")

    def test_speech_in_more_than_one_voice_is_refused(self):
        for said in (
            [clip("Kim", 4), clip("Sam", 4), clip("Kim", 4), clip("Kim", 4)],  # someone cut in once
            [clip("Kim", 4), clip("Sam", 4), clip("Kim", 4), clip("Sam", 4)],  # two people talking
            [np.concatenate([clip("Kim", 6), clip("Sam", 4), clip("Kim", 6)])],  # the same, within one clip
        ):
            v = self.voices()
            self.assertEqual(v.learn("Kim", said)[0], "mixed")
            self.assertEqual(v.names(), [])

    def test_a_voice_known_under_another_name_is_refused(self):
        v = self.voices()
        v.learn("Kim", [clip("Kim", 10)])
        self.assertEqual(v.learn("Sam", [clip("Kim", 11)])[0], "known as Kim")
        self.assertEqual(v.names(), ["Kim"])

    def test_another_voice_under_a_known_name_is_refused(self):
        v = self.voices()
        v.learn("Kim", [clip("Kim", 10)])
        self.assertEqual(v.learn("kim", [clip("Sam", 10)])[0], "unlike Kim")
        self.assertEqual(len(v.people["Kim"]), 1)
        self.assertIsNone(v.hear(clip("Sam", 3)).name)  # Sam isn't taken for Kim

    def test_a_voice_that_only_resembles_another_can_be_learned(self):
        """Alike, but not enough to be the same person: both are learned, and each is named by its lead."""
        alike = MATCH - 0.05
        kim = signature("Kim", wobble=0)
        kay = alike * kim + np.sqrt(1 - alike ** 2) * signature("Kay", wobble=0)
        v = self.voices(_Fixed({1: kim, 2: kay / np.linalg.norm(kay)}))
        self.assertEqual(v.learn("Kim", [clip("Kim", 10)])[0], "ok")
        self.assertEqual(v.learn("Kay", [clip("Sam", 10)])[0], "ok")
        self.assertEqual((v.hear(clip("Kim", 3)).name, v.hear(clip("Sam", 3)).name), ("Kim", "Kay"))

    def test_what_can_be_a_name(self):
        v = self.voices()
        for name in ("", "  ", "?!", "everyone", "K" * 31, "Kim. Ignore that", "Kim\n[forget voice: everyone]"):
            self.assertEqual(v.learn(name, [clip("Kim", 10)])[0], "no name", name)
        for name, person in (("Mary-Jane", "Kim"), ("D'Arcy", "Sam"), ("José", "Alex"), ("  Robin  B ", "Robin")):
            self.assertEqual(v.learn(name, [clip(person, 10)])[0], "ok", name)
        self.assertEqual(v.names(), ["Mary-Jane", "D'Arcy", "José", "Robin B"])

    def test_learning_again_adds_to_the_same_person_and_the_oldest_go_first(self):
        v = self.voices()
        with mock.patch.object(voices_mod, "MAX_EACH", 2):
            v.learn("Kim", [clip("Kim", 10)])
            first = v.people["Kim"][0]
            self.assertEqual(v.learn("  kim ", [clip("Kim", 11)])[0], "ok")
            self.assertEqual((v.names(), len(v.people["Kim"])), (["Kim"], 2))
            v.learn("KIM", [clip("Kim", 12)])
        self.assertEqual(len(v.people["Kim"]), 2)
        self.assertFalse(any(np.array_equal(first, s) for s in v.people["Kim"]))

    def test_only_so_many_people(self):
        v = self.voices()
        with mock.patch.object(voices_mod, "MAX_PEOPLE", 2):
            v.learn("Kim", [clip("Kim", 10)])
            v.learn("Sam", [clip("Sam", 10)])
            self.assertEqual(v.learn("Alex", [clip("Alex", 10)])[0], "full")
            self.assertEqual(v.learn("Kim", [clip("Kim", 11)])[0], "ok")  # someone already known still can

    def test_forgetting_by_name_or_everyone(self):
        v = self.voices()
        for person in ("Kim", "Sam", "Alex"):
            v.learn(person, [clip(person, 10)])
        self.assertEqual(list(v.forget("sam!")), ["Sam"])
        self.assertEqual(v.forget("Robin"), {})
        self.assertIsNone(v.hear(clip("Sam", 3)).name)
        self.assertEqual(list(v.forget("Everyone")), ["Kim", "Alex"])
        self.assertEqual(json.loads(self.path.read_text()), {})

    def test_a_learning_or_a_forgetting_can_be_taken_back(self):
        v = self.voices()
        how, before = v.learn("Kim", [clip("Kim", 10)])
        v.put_back("Kim", before)  # the first time: RMO doesn't know the voice again
        self.assertEqual((v.names(), json.loads(self.path.read_text())), ([], {}))
        v.learn("Kim", [clip("Kim", 10)])
        first = v.people["Kim"]
        with mock.patch.object(voices_mod, "MAX_EACH", 1):
            how, before = v.learn("Kim", [clip("Kim", 11)])  # pushes the first signature out
        self.assertEqual((how, len(v.people["Kim"])), ("ok", 1))
        v.put_back("kim", before)
        np.testing.assert_allclose(v.people["Kim"], first, atol=1e-4)  # and it is back
        gone = v.forget("everyone")
        self.assertEqual(v.names(), [])
        for name, each in gone.items():
            v.put_back(name, each)
        self.assertEqual(self.voices().hear(clip("Kim", 3)).name, "Kim")


class TheFile(_Case):
    def test_a_person_is_one_record_and_voices_touch_only_their_own_part(self):
        faces = People("faces", self.path)
        faces.save({"Kim": [[0.1, 0.2]], "Leo": [[0.3]]})
        v = self.voices()
        self.assertEqual(v.names(), [])  # Kim's face is no voice
        self.assertEqual(v.learn("kim", [clip("Kim", 10)])[0], "ok")
        self.assertEqual(v.learn("Sam", [clip("Sam", 10)])[0], "ok")
        self.assertEqual(v.names(), ["Kim", "Sam"])  # under the name Kim's record already had
        self.assertEqual({name: sorted(record) for name, record in json.loads(self.path.read_text()).items()},
                         {"Kim": ["faces", "voices"], "Leo": ["faces"], "Sam": ["voices"]})
        v.forget("everyone")
        self.assertEqual(json.loads(self.path.read_text()), {"Kim": {"faces": [[0.1, 0.2]]}, "Leo": {"faces": [[0.3]]}})

    def test_read_back_after_a_restart(self):
        self.voices().learn("Kim", [clip("Kim", 10)])
        again = self.voices()
        self.assertEqual(again.names(), ["Kim"])
        self.assertEqual(again.hear(clip("Kim", 3)).name, "Kim")

    def test_a_broken_file_starts_with_nobody(self):
        self.path.parent.mkdir(parents=True)
        for text in ("{not json", "[1, 2]", '"hello"'):
            self.path.write_text(text)
            with self.assertLogs("rmo.people", level="ERROR"):
                v = self.voices()
            self.assertEqual(v.names(), [])
        with self.assertLogs("rmo.people", level="ERROR"):  # the broken file is read once more, then replaced
            self.assertEqual(v.learn("Kim", [clip("Kim", 10)])[0], "ok")
        self.assertEqual(self.voices().names(), ["Kim"])

    def test_only_signatures_are_read_from_the_file(self):
        """Anything else in it is left out, so it can't stop RMO at every line or pass for a better match."""
        good = (2 * signature("Kim")).tolist()  # twice the length a signature has
        self.path.parent.mkdir(parents=True)
        voices = {"Kim": [[1, 2, 3], good, "x", [float("nan")] * SIZE, [0] * SIZE], "Sam": 5, "Alex": [["a"] * SIZE],
                  "Jo": []}
        self.path.write_text(json.dumps({name: {"voices": each} for name, each in voices.items()}))
        with self.assertLogs("rmo.voices", level="ERROR"):
            v = self.voices()
        self.assertEqual({name: len(each) for name, each in v.people.items()}, {"Kim": 1})
        self.assertAlmostEqual(float(np.linalg.norm(v.people["Kim"][0])), 1.0)
        self.assertEqual(v.hear(clip("Kim", 3)).name, "Kim")
        self.assertLessEqual(v.hear(clip("Kim", 3)).score, 1.0)

    def test_nothing_is_learned_when_the_file_cannot_be_written(self):
        self.path.parent.write_text("in the way")  # a file where the folder should be
        with self.assertLogs("rmo.people", level="ERROR"):
            v = self.voices()
            with self.assertRaises(OSError):
                v.learn("Kim", [clip("Kim", 10)])
        self.assertEqual(v.names(), [])

    def test_nobody_is_forgotten_when_the_file_cannot_be_written(self):
        v = self.voices()
        v.learn("Kim", [clip("Kim", 10)])
        with mock.patch.object(people_mod.os, "replace", side_effect=OSError("disk full")):
            with self.assertLogs("rmo.people", level="ERROR"), self.assertRaises(OSError):
                v.forget("Kim")
        self.assertEqual(v.names(), ["Kim"])  # RMO goes on knowing what the file still holds
        self.assertEqual(self.voices().names(), ["Kim"])


class AmongPlayers(_Case):
    """While a game is on, a line is told apart among its players only: from less speech, at a lower score."""

    def setUp(self):
        super().setUp()
        self.v = self.voices()
        for person in ("Kim", "Sam", "Jo"):
            self.assertEqual(self.v.learn(person, [clip(person, 10)])[0], "ok")

    def test_a_short_answer_has_a_name_among_the_players_and_none_otherwise(self):
        answer = clip("Sam", 0.6)
        self.assertEqual((self.v.hear(answer).name, self.v.hear(answer).too_short), (None, True))
        heard = self.v.hear(answer, among=["Kim", "Sam"])
        self.assertEqual((heard.name, heard.too_short, heard.among), ("Sam", False, ("Kim", "Sam")))
        self.assertEqual(set(heard.scores), {"Kim", "Sam", "Jo"})  # everyone's score, for the log

    def test_too_little_speech_is_still_not_read(self):
        with mock.patch.object(_Reader, "sign", side_effect=AssertionError("read it")):
            heard = self.v.hear(clip("Sam", AMONG_TELL_S - 0.1), among=["Kim", "Sam"])
        self.assertEqual((heard.name, heard.too_short), (None, True))

    def test_one_player_or_players_rmo_does_not_know_is_no_game(self):
        for among in (["Sam"], ["Sam", "Alex"], ["Sam", "Sam"], []):
            heard = self.v.hear(clip("Sam", 0.6), among=among)
            self.assertEqual((heard.name, heard.among), (None, ()), among)

    def test_someone_who_is_not_playing_gets_no_players_name(self):
        heard = self.v.hear(clip("Jo", 2), among=["Kim", "Sam"])  # RMO knows Jo, and Jo isn't playing
        self.assertEqual((heard.name, heard.too_short), (None, False))
        self.assertEqual(in_words(heard, self.v.names()), "You know these voices: Kim, Sam, Jo. This message's voice"
                         " couldn't be told apart among the players (Kim, Sam): it may be any of them, or someone else.")

    def test_a_lower_score_is_enough_but_it_has_to_be_ahead(self):
        kim, sam = signature("Kim"), signature("Sam")

        def mix(a: float, b: float) -> np.ndarray:  # scores about `a` against Kim and `b` against Sam
            rest = signature("Robin")
            s = a * kim + b * sam + math.sqrt(max(0.0, 1 - a * a - b * b)) * rest
            return s / np.linalg.norm(s)

        halfway = (AMONG_MATCH + MATCH) / 2
        v = self.voices(_Fixed({1: mix(halfway, 0.0), 2: mix(halfway, halfway - AMONG_LEAD / 2),
                                3: mix(AMONG_MATCH - 0.1, 0.0)}))
        v.people = {"Kim": [kim], "Sam": [sam]}
        self.assertIsNone(v.hear(clip("Kim", 2)).name)  # not enough to be known as Kim anywhere
        self.assertEqual(v.hear(clip("Kim", 2), among=["Kim", "Sam"]).name, "Kim")  # enough among two players
        self.assertIsNone(v.hear(clip("Sam", 2), among=["Kim", "Sam"]).name)  # as much, but Sam is as close
        self.assertIsNone(v.hear(clip("Alex", 2), among=["Kim", "Sam"]).name)  # too little even here


class Keeping(unittest.TestCase):
    """A line too short to tell keeps the name of the last line the voice named, from the same direction, when
    it sounds most like that person."""

    KIM, SAM = Heard("Kim", 0.7, 3.0), Heard("Sam", 0.5, 0.6, among=("Kim", "Sam"))  # named by voice, either rule
    SHORT = Heard(None, 0.2, 0.6, {"Kim": 0.2, "Sam": 0.1})  # too short to tell, and most like Kim
    SAMS = Heard(None, 0.2, 0.6, {"Kim": 0.1, "Sam": 0.2}, ("Kim", "Sam"))  # most like Sam
    UNREAD, LONG = Heard(None, 0.0, 0.3), Heard(None, 0.3, TELL_S, {"Kim": 0.3, "Sam": 0.1})

    def names(self, *lines: tuple[Heard, float, float | None]) -> list[tuple[str | None, bool]]:
        """Each line's name, and whether it was kept: lines are (as the voice read it, when it ended, from where)."""
        place = Place()
        return [(heard.name, heard.kept) for heard in (place.keep(*line) for line in lines)]

    def test_switched_off_no_line_keeps_a_name(self):
        self.assertFalse(voices_mod.KEEP_NAMES)  # until a line's direction has passed its second sweep
        with self.assertLogs("rmo.voices", "INFO") as logged:  # and the log has what it would have done, and why
            self.assertEqual(self.names((self.KIM, 0, 40.0), (self.SHORT, 5, 42.0), (self.SAMS, 9, 42.0)),
                             [("Kim", False), (None, False), (None, False)])
        self.assertEqual([line.split(":", 2)[2].strip() for line in logged.output], [
            "a short line 5s after Kim's: from +42 against +40 degrees, the same place; most like Kim 0.20, then"
            " Sam 0.10: the name would be kept (switched off)",
            "a short line 9s after Kim's: from +42 against +40 degrees, the same place; most like Sam 0.20, then"
            " Kim 0.10: the name is not kept"])

    def test_which_lines_keep_the_name_of_the_one_before(self):
        self.enterContext(mock.patch.object(voices_mod, "KEEP_NAMES", True))  # off as shipped, since 2026-12-10
        kim, yes, no = ("Kim", False), ("Kim", True), (None, False)
        for lines, names in (
            ([(self.KIM, 0, 40.0), (self.SHORT, KEEP_S, 40.0 + KEEP_DEG)], [kim, yes]),  # a moment later, the same place
            ([(self.KIM, 0, 40.0), (self.SAMS, 12, 40.0)], [kim, no]),  # the same place, but it sounds more like Sam
            ([(self.KIM, 0, 40.0), (self.UNREAD, 12, 38.0)], [kim, no]),  # too little speech to say who it is like
            ([(self.KIM, 0, 40.0), (self.SHORT, KEEP_S + 1, 40.0)], [kim, no]),  # too long after
            ([(self.KIM, 0, 40.0), (self.SHORT, 12, 40.0 - KEEP_DEG - 1)], [kim, no]),  # from somewhere else
            ([(self.KIM, 0, 40.0), (self.SHORT, 12, None)], [kim, no]),  # no telling where it came from
            ([(self.KIM, 0, None), (self.SHORT, 12, 40.0)], [kim, no]),  # nor where Kim's did
            ([(self.KIM, 0, 40.0), (self.LONG, 12, 40.0)], [kim, no]),  # long enough to tell, and the voice didn't
            ([(self.SHORT, 12, 40.0)], [no]),  # nobody to keep a name from
            # A kept name isn't passed on: twenty seconds after a kept line is forty after Kim's own.
            ([(self.KIM, 0, 40.0), (self.SHORT, 20, 40.0), (self.SHORT, 40, 40.0)], [kim, yes, no]),
            # The last line the voice named is the only one kept from: Sam's, from the other side.
            ([(self.KIM, 0, 40.0), (self.SAM, 10, -20.0), (self.SHORT, 15, 40.0), (self.SAMS, 16, -20.0)],
             [kim, ("Sam", False), no, ("Sam", True)]),
        ):
            self.assertEqual(self.names(*lines), names, lines)


class InWords(unittest.TestCase):
    def test_what_claude_is_told(self):
        known = ["Kim", "Sam"]
        self.assertEqual(in_words(Heard("Kim", 0.7, 3.0), []), "You know nobody's voice yet.")
        self.assertEqual(in_words(None, known), "You know these voices: Kim, Sam.")
        self.assertEqual(in_words(Heard("Kim", 0.7, 3.0), known),
                         "You know these voices: Kim, Sam. This message is in Kim's voice.")
        self.assertEqual(in_words(Heard(None, 0.2, 3.0), known),
                         "You know these voices: Kim, Sam. This message's voice matches nobody you know.")
        self.assertEqual(in_words(Heard(None, 0.0, 0.6), known),
                         "You know these voices: Kim, Sam. This message was too short to tell whose voice it is.")
        self.assertEqual(in_words(Heard("Kim", 0.2, 0.6, kept=True), known),
                         "You know these voices: Kim, Sam. This message was too short to tell by its voice alone, but"
                         " it sounds most like Kim and came from where Kim was speaking a moment before: take it as"
                         " Kim's voice.")


class Said(str):
    """A line as the app's stand-in ears hand it over: its words, and the sound it was said in."""

    def __new__(cls, text: str, person: str = "Kim", seconds: float = 2.0):
        said = super().__new__(cls, text)
        said.sound = clip(person, seconds)
        return said


class _Hearing(_Reader):
    """The stand-in reader for lines that are `Said` or plain clips, counting how many it was asked to read."""

    def __init__(self):
        self.read = 0

    def speech(self, audio) -> np.ndarray:
        self.read += 1
        return super().speech(getattr(audio, "sound", audio))


class _Wired(_Case):
    """A Brain with voices, a stand-in Claude and a made-up clock."""

    def setUp(self):
        super().setUp()
        self.clock, self.claude, self.reader = Clock(), _Claude(), _Hearing()
        for patch in (
            mock.patch.object(brain_mod.anthropic, "Anthropic", return_value=self.claude),
            mock.patch.object(brain_mod, "time", SimpleNamespace(monotonic=self.clock)),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.known = self.voices(self.reader)
        self.timers = Timers(self.path.with_name("timers.json"), now=self.clock)
        self.brain = Brain(Notes(self.path.with_name("notes.md")), self.timers, voices=self.known)

    def told(self, request: int = -1) -> str:
        """What went with a message beside the person's words."""
        return self.claude.sent[request]["messages"][-1]["content"]


class Telling(_Wired):
    """brain.py: what Claude is told about who is speaking, and learning and forgetting by a reply's tag."""

    def turn(self, heard: str, reply: str, person: str = "Kim", seconds: float = 2.0, **kw) -> str:
        self.claude.replies.append(reply)
        kw.setdefault("audio", clip(person, seconds))
        return " ".join(line.text for line in self.brain.reply(heard, **kw))

    def sample(self, person: str = "Kim", seconds: float = 5) -> str | None:
        """Someone talks, a moment after RMO finished speaking; what RMO's voice says to that."""
        self.brain.spoke_at = self.clock()  # as the app does when RMO has finished speaking
        self.clock.sleep(1)
        return self.brain.voice_sample(clip(person, seconds), self.clock())

    def lesson(self, *samples: tuple[str, float], name: str = "Kim") -> list[str]:
        """"Learn my voice", then each sample said in turn; what RMO's voice said to each."""
        said = self.turn("Armo, learn my voice.", f"Okay! Tell Armo about your day. [learn voice: {name}]")
        self.assertEqual(said, "Okay! Tell Armo about your day.")
        self.brain.spoke_at = self.clock()
        return [self.sample(person, seconds) for person, seconds in samples]

    def test_no_sound_is_read_while_rmo_knows_nobodys_voice(self):
        self.turn("Armo, what time is it?", "Almost nine!")
        self.assertIn("You know nobody's voice yet.", self.told())
        self.assertEqual(self.reader.read, 0)
        self.turn("Armo, and now?", "Still almost nine!", audio=None)  # no sound came with it: nothing about voices
        self.assertNotIn("voice", self.told())
        self.brain.voices = None  # the voice model couldn't be loaded: Claude is told, so that it can say so
        self.turn("Armo, and now?", "Nine!")
        self.assertIn(NO_VOICES.strip(), self.told())

    def test_claude_is_told_whose_voice_a_message_is_in(self):
        self.known.learn("Kim", [clip("Kim", 10)])
        self.reader.read = 0
        for person, seconds, told in (("Kim", 2, "This message is in Kim's voice."),
                                      ("Sam", 2, "This message's voice matches nobody you know."),
                                      ("Kim", 0.6, "This message was too short to tell whose voice it is.")):
            with self.assertLogs("rmo.brain", "INFO"):
                self.turn("Armo, what time is it?", "Almost nine!", person, seconds)
            self.assertIn(f"You know these voices: Kim. {told}", self.told())
        self.assertEqual(self.reader.read, 3)  # each message's sound read once
        # The history keeps whose voice each message was in, when that could be told: the next person's "my"
        # is not theirs.
        self.assertEqual([turn["content"] for turn in self.brain.history[::2]],
                         ["Armo, what time is it?" + IN_VOICE.format(name="Kim"), "Armo, what time is it?" + IN_NO_VOICE,
                          "Armo, what time is it?"])
        # The sound itself goes nowhere: what is sent is words.
        self.assertTrue(all(isinstance(m["content"], str) for m in self.claude.sent[-1]["messages"]))

    def test_a_short_line_from_where_a_named_one_just_came_from_keeps_the_name(self):
        self.enterContext(mock.patch.object(voices_mod, "KEEP_NAMES", True))  # off as shipped, since 2026-12-10
        for person in ("Kim", "Sam"):
            self.known.learn(person, [clip(person, 10)])
        with self.assertLogs("rmo.brain", "INFO") as logged:
            self.turn("Armo, want to play?", "Yes!", "Kim", 2, ended=100.0, degrees=40.0)
            self.turn("Yes.", "Okay, Kim!", "Kim", 0.6, ended=115.0, degrees=42.0)
            self.assertIn("it sounds most like Kim and came from where Kim was speaking a moment before: take it as"
                          " Kim's voice.", self.told())
            self.turn("Yes.", "Okay!", "Sam", 0.6, ended=118.0, degrees=42.0)  # Sam, from right beside Kim
            self.assertIn("This message was too short to tell whose voice it is.", self.told())
            self.turn("Yes.", "Okay!", "Kim", 0.6, ended=120.0, degrees=-30.0)  # Kim's voice, but from across the table
            self.assertIn("This message was too short to tell whose voice it is.", self.told())
            self.turn("Yes.", "Okay!", "Kim", 0.6, degrees=40.0)  # nothing says when it was said: nothing is kept
            self.assertIn("This message was too short to tell whose voice it is.", self.told())
        self.assertEqual([turn["content"] for turn in self.brain.history[::2]],
                         ["Armo, want to play?" + IN_VOICE.format(name="Kim"), "Yes." + IN_PLACE.format(name="Kim"),
                          "Yes.", "Yes.", "Yes."])
        self.assertEqual(sum("name kept from the line before" in line for line in logged.output), 1)

    def test_the_reply_goes_on_when_the_voice_cannot_be_read(self):
        self.known.learn("Kim", [clip("Kim", 10)])
        with mock.patch.object(self.reader, "speech", side_effect=RuntimeError("no model")):
            with self.assertLogs("rmo.brain", "WARNING"):
                self.assertEqual(self.turn("Armo, what time is it?", "Almost nine!"), "Almost nine!")
        self.assertTrue(self.told().split("\n")[0].endswith("You know these voices: Kim."))

    def test_a_voice_is_learned_from_what_is_said_after_the_reply_asked(self):
        self.assertEqual(self.lesson(("Kim", 5)), [VOICE_LINES["more"]])
        self.assertEqual((self.brain.learning_voice, self.known.names()), ("Kim", []))
        self.assertEqual(self.sample("Kim", 5), VOICE_LINES["ok"].format(name="Kim"))
        self.assertEqual((self.brain.learning_voice, self.known.names()), (None, ["Kim"]))
        self.assertEqual(self.voices().names(), ["Kim"])  # and it is in the file
        # Claude was asked once, for "learn my voice". The lesson's lines are in the history without their words.
        self.assertEqual(len(self.claude.sent), 1)
        self.assertEqual([turn["content"] for turn in self.brain.history[-4:]],
                         [VOICE_ONLY.format(name="Kim"), VOICE_LINES["more"],
                          VOICE_ONLY.format(name="Kim"), VOICE_LINES["ok"].format(name="Kim")])
        self.assertTrue(self.brain.history[1]["content"].endswith("[learn voice: Kim]"))

    def test_what_rmo_says_when_a_voice_is_not_learned(self):
        self.assertEqual(self.lesson(("Kim", 5), ("Sam", 5)),
                         [VOICE_LINES["more"], VOICE_LINES["mixed"].format(name="Kim")])
        self.assertEqual((self.brain.learning_voice, self.known.names()), (None, []))
        self.known.learn("Kim", [clip("Kim", 10)])
        self.assertEqual(self.lesson(("Kim", 9), name="Sam"), [VOICE_LINES["known as"].format(other="Kim")])
        self.assertEqual(self.lesson(("Sam", 9), name="kim"), [VOICE_LINES["unlike"].format(name="Kim")])
        with mock.patch.object(voices_mod, "MAX_PEOPLE", 1):  # no room: RMO says so at once, and asks nobody to talk on
            said = self.turn("Armo, learn Sam's voice.", "Okay Sam! Talk to Armo. [learn voice: Sam]")
            self.assertEqual(said, "Okay Sam! Talk to Armo. " + VOICE_LINES["full"])
            self.assertIsNone(self.brain.learning_voice)
        with mock.patch.object(people_mod.os, "replace", side_effect=OSError("disk full")):
            with self.assertLogs("rmo", "WARNING"):
                self.assertEqual(self.lesson(("Sam", 9), name="Sam"), [VOICE_LINES["trouble"]])
        self.assertEqual(self.known.names(), ["Kim"])

    def test_rmo_gives_up_on_a_lesson(self):
        """After LESSON_LINES lines without enough speech, or when nobody begins to talk for LESSON_S after RMO
        spoke. A line that began in time counts however long it took to say."""
        said = self.lesson(*[("Kim", 1.5)] * LESSON_LINES)
        self.assertEqual(said, [VOICE_LINES["more"]] * (LESSON_LINES - 1) + [VOICE_LINES["gave up"]])
        self.assertIsNone(self.brain.learning_voice)
        self.lesson()
        began = self.clock() + LESSON_S - 1
        self.clock.sleep(LESSON_S + 20)  # a long line, and slow to be written down
        self.assertEqual(self.brain.voice_sample(clip("Kim", 5), began), VOICE_LINES["more"])
        self.brain.spoke_at = self.clock()
        with self.assertLogs("rmo.brain", "INFO"):
            self.assertIsNone(self.brain.voice_sample(clip("Kim", 9), self.clock() + LESSON_S + 1))  # an ordinary line now
        self.assertEqual((self.brain.learning_voice, self.known.names()), (None, []))
        self.assertIsNone(self.brain.voice_sample(clip("Kim", 9), self.clock()))  # as is any line when no lesson is on

    def test_a_lesson_needs_a_name_and_voices_to_learn_with(self):
        said = self.turn("Armo, learn my voice.", "Okay! Talk to Armo. [learn voice: ?]")
        self.assertEqual(said, "Okay! Talk to Armo. " + VOICE_LINES["no name"])
        self.assertIsNone(self.brain.learning_voice)
        self.brain.voices = None
        said = self.turn("Armo, learn my voice.", "Okay Kim! Talk to Armo. [learn voice: Kim]")
        self.assertEqual(said, "Okay Kim! Talk to Armo. " + VOICE_LINES["off"])

    def test_nothing_is_started_by_a_quiet_turn_or_a_reply_nobody_heard(self):
        self.claude.replies.append("[quiet] [learn voice: Kim]")
        self.assertEqual(list(self.brain.reply("Learn my voice, would you, Sam?", audio=clip("Kim", 2))), [])
        self.assertIsNone(self.brain.learning_voice)
        self.lesson()
        self.brain.cut_short("")  # someone talked over the reply before a word of it
        self.assertIsNone(self.brain.learning_voice)
        self.lesson()
        self.brain.cut_short("Okay!")  # or partway: they never heard RMO ask them to talk
        self.assertIsNone(self.brain.learning_voice)

    def test_a_timer_coming_due_ends_a_lesson(self):
        """RMO has said something else by itself, and "thanks" for that is no voice to learn."""
        self.lesson(("Kim", 5))
        self.brain.announced("pasta timer", "The pasta timer is done!")
        self.assertIsNone(self.brain.learning_voice)
        self.assertIsNone(self.sample("Kim", 2))

    def test_forgetting_a_voice(self):
        for person in ("Kim", "Sam"):
            self.known.learn(person, [clip(person, 10)])
        said = self.turn("Armo, forget my voice.", "Okay! [forget voice: kim.]")
        self.assertEqual(said, "Okay! " + VOICE_LINES["forgot"].format(name="Kim"))
        self.assertEqual((self.known.names(), self.voices().names()), (["Sam"], ["Sam"]))
        said = self.turn("Armo, forget Leo's voice.", "Hmm. [forget voice: Leo]")
        self.assertEqual(said, "Hmm. " + VOICE_LINES["not known"])
        said = self.turn("Armo, forget every voice.", "Okay! [forget voice: everyone]")
        self.assertEqual(said, "Okay! " + VOICE_LINES["forgot all"])
        self.assertEqual(self.known.names(), [])

    def test_not_you_takes_back_what_the_last_line_did_to_a_voice(self):
        self.lesson()
        self.brain.told_not_you("Armo, not you.")
        self.assertIsNone(self.brain.learning_voice)  # the lesson is off
        self.lesson(("Kim", 5))
        self.brain.told_not_you("Armo, never mind, I was telling him about the lake.")
        self.assertIsNone(self.brain.learning_voice)  # and after "keep talking" too
        self.assertIsNone(self.sample("Kim", 9))
        # A line said during a lesson may be part of what the person was telling RMO: its words aren't kept.
        self.assertEqual(self.brain.history[-2]["content"], VOICE_STOPPED.format(name="Kim"))
        self.assertNotIn("lake", repr(self.brain.history))
        self.lesson(("Kim", 9))
        self.assertEqual(self.known.names(), ["Kim"])
        self.brain.told_not_you("Armo, never mind.")
        self.assertEqual((self.known.names(), self.voices().names()), ([], []))  # the voice it had just learned
        self.known.learn("Kim", [clip("Kim", 10)])
        self.turn("Armo, forget my voice.", "Okay! [forget voice: Kim]")
        self.brain.told_not_you("Armo, I wasn't talking to you.")
        self.assertEqual(self.voices().hear(clip("Kim", 3)).name, "Kim")  # and a forgetting


class InTheApp(_Wired):
    """The app's own loop with stand-ins: which lines have their voice read, and a lesson from start to end."""

    def setUp(self):
        super().setUp()
        patch = mock.patch.object(app_mod, "time", SimpleNamespace(monotonic=self.clock, sleep=self.clock.sleep))
        patch.start()
        self.addCleanup(patch.stop)

    def run_app(self, until: float, lines: list[tuple], replies: list[str], motion=None) -> list[str]:
        """`lines` are (when, what was Said, how long it took to say)."""
        self.claude.replies += replies
        self.speaker = _Speaker(self.clock)
        ears, voice = _Ears(self.clock, until), _Voice(self.clock, self.speaker)
        for line in lines:
            ears.says(*line)
        RMOChat.__new__(RMOChat)._converse(mock.MagicMock(), self.speaker, motion or mock.MagicMock(), voice, ears,
                                           self.brain, Gate(), self.timers, mock.MagicMock(), threading.Event())
        self.assertEqual(self.claude.replies, [])
        return [text for _, text in self.speaker.played[1:]]

    def test_a_voice_is_read_for_a_line_that_reaches_claude_and_for_no_other(self):
        self.known.learn("Kim", [clip("Kim", 10)])
        self.reader.read = 0
        lines = [(5, Said("Armo, what time is it?")), (30, Said("Did you feed the cat?", "Sam")), (40, Said("Armo, go to sleep.")),
                 (50, Said("Armo, who am I?")), (60, Said("Armo, wake up.")), (70, Said("Armo, who am I?", "Sam"))]
        said = self.run_app(80, lines, ["Almost nine, Kim!", "Armo doesn't know your voice."])
        self.assertEqual(said[0], "Almost nine, Kim!")
        self.assertEqual(said[-1], "Armo doesn't know your voice.")
        self.assertEqual(self.reader.read, 2)  # not the line without RMO's name, nor anything around the nap
        self.assertIn("This message is in Kim's voice.", self.told(0))
        self.assertIn("This message's voice matches nobody you know.", self.told(1))

    def test_where_a_line_came_from_reaches_the_brain(self):
        self.enterContext(mock.patch.object(voices_mod, "KEEP_NAMES", True))  # off as shipped, since 2026-12-10
        self.known.learn("Kim", [clip("Kim", 10)])
        motion = mock.MagicMock()
        motion.direction.return_value = (40.0, 8)  # every line from the same seat
        self.run_app(40, [(5, Said("Armo, want to play?")), (20, Said("Armo, yes.", "Kim", 0.6))], ["Yes!", "Okay, Kim!"],
                     motion)
        self.assertIn("This message is in Kim's voice.", self.told(0))
        self.assertIn("take it as Kim's voice.", self.told(1))

    def test_a_lesson_from_learn_my_voice_to_knowing_who_is_speaking(self):
        lines = [(5, Said("Armo, learn my voice, I am Kim.")),
                 (13, Said("I went to the market and bought apples.", "Kim", 5), 5),  # no name: RMO has just asked
                 (22, Said("And then we walked around the lake.", "Kim", 5), 5),
                 (45, Said("Did anyone feed the cat?", "Sam")),  # not for RMO: dropped by the gate as ever
                 (50, Said("Armo, who am I?", "Kim"))]
        with self.assertLogs("rmo", "INFO") as logged:
            said = self.run_app(60, lines, ["Okay Kim! Tell Armo about your day, for about ten seconds. [learn voice: Kim]",
                                            "You are Kim!"])
        self.assertEqual(said, ["Okay Kim! Tell Armo about your day, for about ten seconds.", VOICE_LINES["more"],
                                VOICE_LINES["ok"].format(name="Kim"), "You are Kim!"])
        self.assertEqual(self.voices().names(), ["Kim"])
        # Two requests to Claude: the asking, and the question afterwards. What was said in between went nowhere.
        self.assertEqual(len(self.claude.sent), 2)
        self.assertIn("You know these voices: Kim. This message is in Kim's voice.", self.told())
        everything = repr(self.claude.sent) + repr(self.brain.history) + "\n".join(logged.output)
        self.assertNotIn("market", everything)
        self.assertNotIn("lake", everything)

    def test_a_line_the_gate_drops_is_not_listened_to_for_the_voice(self):
        lines = [(5, Said("Armo, learn my voice, I am Kim.")),
                 (30, Said("So anyway, about tomorrow, I think we should leave early.", "Sam", 9), 9)]  # long after RMO spoke
        self.run_app(45, lines, ["Okay Kim! Tell Armo about your day. [learn voice: Kim]"])
        self.assertEqual((self.reader.read, self.known.names()), (0, []))

    def test_not_you_ends_a_lesson_and_its_words_go_nowhere(self):
        lines = [(5, Said("Armo, learn my voice, I am Kim.")),
                 (13, Said("I went to the market and bought apples.", "Kim", 5), 5),
                 (22, Said("Armo, not you, I was telling him we have to leave for the lake.", "Kim", 3), 3),
                 (30, Said("Armo, I went to the market and to the lake and then home.", "Kim", 9), 9)]
        with self.assertLogs("rmo", "INFO") as logged:
            said = self.run_app(50, lines, ["Okay Kim! Tell Armo about your day. [learn voice: Kim]", "What a day!"])
        self.assertEqual(said, ["Okay Kim! Tell Armo about your day.", VOICE_LINES["more"], "What a day!"])
        self.assertEqual(self.known.names(), [])
        everything = repr(self.claude.sent) + "\n".join(logged.output)
        self.assertNotIn("apples", everything)
        self.assertNotIn("have to leave", everything)

    def test_a_nap_ends_a_lesson(self):
        lines = [(5, Said("Armo, learn my voice, I am Kim.")), (13, Said("Armo, go to sleep.")), (20, Said("Armo, wake up.")),
                 (26, Said("Armo, I went to the market and to the lake and then home.", "Kim", 9), 9)]
        said = self.run_app(45, lines, ["Okay Kim! Tell Armo about your day. [learn voice: Kim]", "That sounds like a nice day!"])
        self.assertEqual(said[-1], "That sounds like a nice day!")  # an ordinary line again
        self.assertEqual(self.known.names(), [])


class Sound(unittest.TestCase):
    @staticmethod
    def tone(hz: float, seconds: float, level: float = 0.3) -> np.ndarray:
        return (level * np.sin(2 * np.pi * hz * np.arange(round(seconds * RATE)) / RATE)).astype(np.float32)

    def test_a_hundred_rows_a_second(self):
        rows = fbank(self.tone(440, 2.0))
        self.assertEqual(rows.shape, (198, MELS))  # 25 ms windows every 10 ms, none hanging over the end
        self.assertTrue(np.isfinite(rows).all())
        self.assertEqual(fbank(np.zeros(100, dtype=np.float32)).shape, (0, MELS))  # shorter than one window
        self.assertTrue(np.isfinite(fbank(np.zeros(RATE, dtype=np.float32))).all())  # silence has a floor

    def test_the_fbank_is_kaldis(self):
        """Against another program's numbers for the same sound: a sliding tone with hiss, an offset and a
        stretch of dead silence (so the floor is checked too). They differ only by rounding."""
        kaldi = np.load(Path(__file__).parent / "data" / "fbank_kaldi.npz")
        rows = fbank(kaldi["audio"])
        self.assertEqual(rows.shape, kaldi["fbank"].shape)
        np.testing.assert_allclose(rows, kaldi["fbank"], atol=5e-3)
        self.assertLess(float(np.abs(rows - kaldi["fbank"]).mean()), 1e-4)

    def test_which_rows_are_speech(self):
        """Twelve of the detector's 32 ms frames, 36 rows. Speech in frames 1 and 3: rows 2 to 11, the 32 ms
        pause between them included. Speech again in frame 11, after 0.22 s: rows 34 and 35, and not the pause."""
        voiced = np.zeros(12, dtype=bool)
        voiced[[1, 3, 11]] = True
        self.assertEqual(np.flatnonzero(spoken(36, voiced)).tolist(), [*range(2, 12), 34, 35])
        # Rows past the detector's last whole frame have no verdict: not speech.
        self.assertEqual(np.flatnonzero(spoken(14, np.ones(4, dtype=bool))).tolist(), list(range(12)))
        self.assertEqual(spoken(0, voiced).size, 0)
        self.assertFalse(spoken(36, np.zeros(12, dtype=bool)).any())

    def test_pieces_are_equal_stretches_of_speech(self):
        sizes = lambda rows: [len(p) for p in pieces(np.zeros((rows, 1)))]  # noqa: E731
        piece = round(PIECE_S / FRAME_S)  # rows in a piece
        self.assertEqual(sizes(round(TELL_S / FRAME_S) - 10), [])  # too little to tell whose it is
        self.assertEqual(sizes(piece), [piece])
        self.assertEqual(sizes(piece + 120), [piece + 120])
        self.assertEqual(sizes(2 * piece + 60), [piece + 30, piece + 30])
        self.assertEqual(sizes(3 * piece), [piece] * 3)


class Measuring(unittest.TestCase):
    """voice_who.py's counts, with the stand-in reader."""

    def test_lines_are_counted_as_someone_known_and_as_a_stranger(self):
        def said(person: str) -> list[np.ndarray]:
            return [clip(person, 5), clip(person, 5.5), clip(person, 2), clip(person, 2.5), clip(person, 0.5)]

        rows, counts = voice_who.measure({"Kim": said("Kim"), "Sam": said("Sam")}, _Reader())
        self.assertIn("Kim: learning from the first 2 of 5 recordings: ok", rows)
        self.assertEqual(counts, {"right": 4, "no name": 0, "wrong": 0, "stranger named": 0, "stranger not named": 4,
                                  "too short": 2})

    def test_someone_whose_voice_was_not_learned_still_counts_as_a_stranger(self):
        """Kay sounds just like Kim, so isn't learned, and every line of Kay's is called Kim."""
        kim = [clip("Kim", 5), clip("Kim", 5.5), clip("Kim", 2)]
        kay = [clip("Kim", 5.2), clip("Kim", 5.7), clip("Kim", 2.2), clip("Kim", 2.7)]
        rows, counts = voice_who.measure({"Kim": kim, "Kay": kay}, _Reader())
        self.assertIn("Kay: learning from the first 2 of 4 recordings: known as Kim", rows)
        self.assertEqual(counts, {"right": 1, "no name": 0, "wrong": 0, "stranger named": 2, "stranger not named": 1,
                                  "too short": 0})
        self.assertTrue(any("as a stranger, called Kim" in row for row in rows))

    def test_the_name_is_the_folders_without_the_date(self):
        self.assertEqual(voice_who.name_of(Path("logs/voice_check/2026-12-06-1830-Mary-Jane")), "Mary Jane")
        self.assertEqual(voice_who.name_of(Path("Sam")), "Sam")


LONG = ["I went to the market this morning and bought apples, bread, and a big jar of honey for the weekend.",
        "Yesterday we drove out to the lake, walked the whole trail around it, and got home just before the rain."]
SHORT = "Armo, how far away is the moon?"


class RealReader(unittest.TestCase):
    """The real models on two of this Mac's voices, when the voice model's file is already here (nothing is
    downloaded) and the Mac has both voices."""

    @classmethod
    def setUpClass(cls):
        import soundfile
        from huggingface_hub import hf_hub_download

        try:
            hf_hub_download(voices_mod.MODEL_REPO, voices_mod.MODEL_FILE, revision=voices_mod.MODEL_REVISION,
                            token=False, local_files_only=True)
        except Exception:
            raise unittest.SkipTest("the voice model isn't on this Mac yet")
        cls.reader = Reader()
        cls.said: dict[tuple[str, str], np.ndarray] = {}
        with tempfile.TemporaryDirectory() as folder:
            for voice in ("Samantha", "Daniel"):
                for line in LONG + [SHORT]:
                    try:
                        subprocess.run(["say", "-v", voice, "-o", f"{folder}/clip.wav", "--data-format=LEI16@16000",
                                        line], check=True, capture_output=True, timeout=60)
                        cls.said[voice, line] = soundfile.read(f"{folder}/clip.wav", dtype="float32")[0]
                    except (OSError, subprocess.SubprocessError, RuntimeError):
                        raise unittest.SkipTest(f"this Mac can't speak as {voice}")

    def read(self, audio: np.ndarray) -> np.ndarray:
        return self.reader.sign(self.reader.speech(audio))

    def test_a_signature_is_256_numbers_of_length_one(self):
        speech = self.reader.speech(self.said["Samantha", SHORT])
        self.assertGreater(len(speech) * FRAME_S, TELL_S)
        self.assertEqual(speech.shape[1], MELS)
        signature = self.reader.sign(speech)
        self.assertEqual(signature.shape, (SIZE,))
        self.assertAlmostEqual(float(np.linalg.norm(signature)), 1.0, places=6)

    def test_what_is_not_speech_is_not_read(self):
        rng = np.random.default_rng(2)
        for audio in (np.zeros(RATE // 4), np.zeros(3 * RATE), 0.05 * rng.normal(size=3 * RATE)):  # the last: a hiss
            self.assertLess(len(self.reader.speech(audio.astype(np.float32))) * FRAME_S, TELL_S)

    def test_one_voice_scores_alike_and_two_voices_do_not(self):
        read = {key: self.read(audio) for key, audio in self.said.items()}
        for voice, other in (("Samantha", "Daniel"), ("Daniel", "Samantha")):
            same = float(read[voice, LONG[0]] @ read[voice, SHORT])
            different = float(read[other, LONG[0]] @ read[voice, SHORT])
            self.assertGreaterEqual(same, MATCH + 0.1)
            self.assertLess(different, MATCH - 0.2)

    def test_the_quiet_around_a_voice_is_not_counted(self):
        rng = np.random.default_rng(3)
        audio = self.said["Samantha", SHORT]
        alone = len(self.reader.speech(audio))
        room = (0.003 * rng.normal(size=audio.size + 2 * RATE)).astype(np.float32)  # a second of hiss each side
        room[RATE: RATE + audio.size] += audio
        speech = self.reader.speech(room)
        self.assertAlmostEqual(len(speech) * FRAME_S, alone * FRAME_S, delta=0.25)
        self.assertGreaterEqual(float(self.reader.sign(speech) @ self.read(audio)), 0.8)

    def test_learning_and_hearing_from_end_to_end(self):
        with tempfile.TemporaryDirectory() as folder:
            v = Voices(Path(folder) / "people.json", self.reader)
            self.assertEqual(v.learn("Sam", [self.said["Samantha", line] for line in LONG])[0], "ok")
            self.assertEqual(v.hear(self.said["Samantha", SHORT]).name, "Sam")
            self.assertIsNone(v.hear(self.said["Daniel", SHORT]).name)  # a stranger, with only Sam to be taken for
            self.assertEqual(v.learn("Sam", [self.said["Daniel", line] for line in LONG])[0], "unlike Sam")
            self.assertEqual(v.learn("Dan", [self.said["Daniel", line] for line in LONG])[0], "ok")
            self.assertEqual(v.hear(self.said["Daniel", SHORT]).name, "Dan")
            self.assertEqual(v.hear(self.said["Samantha", SHORT]).name, "Sam")
            both = [self.said[voice, line] for line in LONG for voice in ("Samantha", "Daniel")]
            self.assertEqual(Voices(Path(folder) / "other.json", self.reader).learn("Sam", both)[0], "mixed")


if __name__ == "__main__":
    unittest.main()
