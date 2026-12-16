"""Checks for RMO's moves that need no robot: `.venv/bin/python -m unittest discover tests`.

  - tags in a reply become moves on the right lines, and are never spoken
  - the quiet marker still works beside them
  - every recording a tag names is on this Mac, and plays from start to end
  - the motion loop never jumps: not between states, not into or out of a move
  - the antennas tell idle, ready and thinking apart, and only thinking trembles
  - idle RMO turns to a voice only once it hears its name
  - no pose the loop sends nods further down than the body's front lip allows
"""

from __future__ import annotations

import math
import sys
import time
import unittest
from unittest import mock
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rmo_chat import motion as motion_mod  # noqa: E402
from rmo_chat.brain import Line, _Lines, system_prompt  # noqa: E402
from reachy_mini.utils import create_head_pose  # noqa: E402

from rmo_chat.motion import (LISTENING, SPEAKING, STILL, THINKING, Motion, angle_between, clear_of_lip,  # noqa: E402
                             where_from,
                             lip_limit, nod_of)
from rmo_chat.moves import TAGS, Moves, _names  # noqa: E402


def lines_of(reply: str, chunk: int = 3) -> list[Line]:
    """Feed a reply the way it streams in, a few characters at a time."""
    lines, out = _Lines(), []
    for i in range(0, len(reply), chunk):
        out += lines.feed(reply[i:i + chunk])
    return out + lines.flush()


class Tags(unittest.TestCase):
    def test_tag_goes_with_its_sentence(self):
        self.assertEqual(lines_of("[laugh] Ha ha, that is a good one! Armo likes jokes."),
                         [Line("Ha ha, that is a good one!", "laugh"), Line("Armo likes jokes.")])

    def test_tag_on_a_later_sentence(self):
        self.assertEqual(lines_of("Armo can do that for you. [dance] Here comes the dance!"),
                         [Line("Armo can do that for you."), Line("Here comes the dance!", "dance")])

    def test_two_word_tag(self):
        self.assertEqual(lines_of("[look left] Armo is looking to the left."),
                         [Line("Armo is looking to the left.", "look left")])

    def test_short_sentence_keeps_its_tag_when_joined(self):
        self.assertEqual(lines_of("[yes] Yes! Armo will help you."), [Line("Yes! Armo will help you.", "yes")])

    def test_only_one_move_per_line(self):
        self.assertEqual(lines_of("[happy] [dance] Armo is so happy today!"), [Line("Armo is so happy today!", "happy")])

    def test_unknown_tag_is_dropped_and_never_spoken(self):
        self.assertEqual(lines_of("[backflip] Armo cannot do that one yet."), [Line("Armo cannot do that one yet.")])

    def test_tag_alone(self):
        self.assertEqual(lines_of("[dance]"), [Line("", "dance")])

    def test_tag_at_the_end_still_plays(self):
        self.assertEqual(lines_of("That one is very funny! [laugh]"),
                         [Line("That one is very funny!"), Line("", "laugh")])

    def test_tags_this_robot_lacks_are_ignored(self):
        lines = _Lines(frozenset({"laugh"}))
        self.assertEqual(lines.feed("[dance] Armo wishes it could dance. ") + lines.flush(),
                         [Line("Armo wishes it could dance.")])

    def test_quiet_marker_still_works(self):
        lines = _Lines()
        self.assertEqual(lines.feed("[qui") + lines.feed("et]") + lines.flush(), [])
        self.assertTrue(lines.quiet)

    def test_a_tag_is_not_mistaken_for_quiet(self):
        lines = _Lines()
        out = lines.feed("[") + lines.feed("curious] What is in the box, Kim? ") + lines.flush()
        self.assertEqual(out, [Line("What is in the box, Kim?", "curious")])
        self.assertFalse(lines.quiet)

    def test_history_keeps_the_tag(self):
        self.assertEqual(Line("Ha ha!", "laugh").written(), "[laugh] Ha ha!")
        self.assertEqual(Line("Plain.").written(), "Plain.")
        self.assertEqual(Line("", "dance").written(), "[dance]")

    def test_prompt_lists_only_the_tags_given(self):
        prompt = system_prompt(["laugh", "look left"])
        self.assertIn("[laugh] something is funny; [look left]", prompt)
        self.assertNotIn("[dance]", prompt)
        self.assertNotIn("{", prompt.split("## THIS CONVERSATION")[1])
        self.assertIn("can't move on command", system_prompt([]))
        self.assertNotIn("MOVING YOUR BODY", system_prompt([]))


class Recordings(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.moves = Moves()

    def test_every_tag_has_its_recordings(self):
        self.assertEqual(set(self.moves.tags), set(TAGS))
        for tag, (_, options) in TAGS.items():
            self.assertEqual(len(self.moves._options[tag]), len(options), tag)

    def test_every_move_plays_from_start_to_end(self):
        for tag in self.moves.tags:
            for label, move in self.moves._options[tag]:
                self.assertGreater(move.duration, 1.0, label)
                self.assertLess(move.duration, 20.0, label)
                for t in np.arange(0, move.duration + 0.5, 0.02):  # past the end too
                    head, antennas, yaw = move.evaluate(float(t))
                    self.assertEqual(head.shape, (4, 4), label)
                    self.assertEqual(antennas.shape, (2,), label)
                    self.assertTrue(np.isfinite(head).all() and np.isfinite(antennas).all() and math.isfinite(yaw), label)

    def test_pick_varies_when_it_can(self):
        for tag in self.moves.tags:
            if len(self.moves._options[tag]) > 1:
                first = self.moves.pick(tag)[0]
                self.assertNotEqual(self.moves.pick(tag)[0], first, tag)

    def test_look_names_no_recordings(self):
        self.assertEqual(_names(("look", 40, 0)), ())


class Lip(unittest.TestCase):
    """The limit itself is a measurement (see motion.py); these check it's applied."""

    def test_limit_matches_what_was_measured(self):
        # Where the head touched, in degrees of nod: the limit stays under each.
        for down, forward, touched in [(20, 0, 24), (30, 0, 16.5), (40, 0, 9.5), (10, 10, 21.5), (20, 10, 11.5)]:
            self.assertLess(lip_limit(down, forward), touched, (down, forward))
        self.assertGreaterEqual(lip_limit(0, 0), 22.5)  # the recordings' deepest nod is fine at rest height

    def test_poses_that_clear_the_lip_are_left_alone(self):
        for pose in (create_head_pose(), create_head_pose(pitch=20), create_head_pose(pitch=-20, z=-40, mm=True),
                     create_head_pose(pitch=18, roll=10, yaw=30, x=-10, z=-5, mm=True)):
            self.assertIs(clear_of_lip(pose), pose)

    def test_a_low_nod_is_eased_and_nothing_else_changes(self):
        pose = create_head_pose(pitch=20, roll=8, yaw=25, z=-40, mm=True)
        safe = clear_of_lip(pose)
        pitch, down, forward = nod_of(safe)
        self.assertAlmostEqual(pitch, lip_limit(40, 0), places=3)
        np.testing.assert_allclose(safe[:3, 3], pose[:3, 3])
        from scipy.spatial.transform import Rotation
        roll, _, yaw = Rotation.from_matrix(safe[:3, :3]).as_euler("xyz", degrees=True)
        self.assertAlmostEqual(roll, 8, places=3)
        self.assertAlmostEqual(yaw, 25, places=3)

    def test_forward_is_measured_the_way_the_head_faces(self):
        # 15 mm to RMO's left is "forward" only for a head turned left.
        sideways = create_head_pose(y=15, z=-20, pitch=22, mm=True)
        turned = create_head_pose(y=15, z=-20, pitch=22, yaw=90, mm=True)
        self.assertGreater(nod_of(clear_of_lip(sideways))[0], nod_of(clear_of_lip(turned))[0] + 5)

    def test_some_recordings_do_reach_the_lip(self):
        # Otherwise this guard is checking nothing: peekaboo ducks 40 mm and nods 20 degrees.
        _, move = next(o for o in Moves()._options["peekaboo"])
        over = [nod_of(move.evaluate(float(t))[0]) for t in np.arange(0, move.duration, 0.02)]
        self.assertTrue(any(pitch > lip_limit(down, forward) + 5 for pitch, down, forward in over))


class FakeMedia:
    def __init__(self):
        self.doa = None  # (angle, speech) the chip would report

    def get_DoA(self):
        return self.doa


class FakeMini:
    """Records every target the loop sends, and is wherever it was last sent."""

    def __init__(self):
        self.media = FakeMedia()
        self.sent: list[tuple[float, np.ndarray, np.ndarray, float]] = []
        self.following: list[float | None] = []  # each switch of the daemon's face tracking: its share, or None for off

    def start_head_tracking(self, weight: float = 1.0):
        self.following.append(weight)

    def stop_head_tracking(self):
        self.following.append(None)

    def get_current_joint_positions(self):
        if not self.sent:
            return [0.0] * 7, [0.0, 0.0]
        return [self.sent[-1][3]] + [0.0] * 6, list(self.sent[-1][2])

    def get_current_head_pose(self):
        return self.sent[-1][1] if self.sent else np.eye(4)

    def set_target(self, head, antennas, body_yaw):
        assert isinstance(body_yaw, float) and len(antennas) == 2
        self.sent.append((time.monotonic(), head, np.asarray(antennas), body_yaw))


class Loop(unittest.TestCase):
    def test_no_jumps_between_states_and_moves(self):
        mini = FakeMini()
        motion = Motion(mini, Moves()).start()
        try:
            for state in (LISTENING, THINKING, SPEAKING):
                motion.set(state)
                time.sleep(0.5)
            # The dance steps have the sharpest jumps (grid_snap: 40 degrees between frames).
            for tag in ("fierce", "look left", "wiggle", "fierce", "dance", "surprised"):
                motion.play(tag)
                time.sleep(1.2)  # the next one cuts in while this one is mid-move
            motion.cancel()
            motion.set(LISTENING)
            time.sleep(0.6)
        finally:
            motion.stop()
        self.assertGreater(len(mini.sent), 250)
        worst_head = max(math.degrees(angle_between(a[1], b[1])) for a, b in zip(mini.sent, mini.sent[1:]))
        worst_antenna = max(float(np.abs(a[2] - b[2]).max()) for a, b in zip(mini.sent, mini.sent[1:]))
        worst_yaw = max(abs(a[3] - b[3]) for a, b in zip(mini.sent, mini.sent[1:]))
        # The loop's top speeds (motion.py), with a hair of slack for rounding.
        self.assertLess(worst_head, 3.01)
        self.assertLess(worst_antenna, 0.301)
        self.assertLess(math.degrees(worst_yaw), 6.1)

    def test_nothing_sent_reaches_the_lip(self):
        """Every move, played through the real loop, as fast as it will go."""
        moves = Moves()
        mini = FakeMini()
        motion = Motion(mini, moves, face_voices=False)
        motion.set(SPEAKING)
        pose = motion._where()
        over_before = 0
        for tag in moves.tags:
            for _, move in moves._options[tag]:
                for t in np.arange(0, move.duration + 0.6, 0.02):
                    motion._move, motion._move_t0 = (move, 0.0) if t < move.duration else (None, 0.0)
                    if t < move.duration:
                        p, d, f = nod_of(move.evaluate(float(t))[0])
                        over_before += p > lip_limit(d, f)
                    want, ease = motion._want(float(t))
                    pose = motion_mod.step_toward(pose, want, ease)
                    pitch, down, forward = nod_of(pose[0])
                    # Easing between two safe poses can pass a hair over: allow 1 of the 10 degrees of margin.
                    self.assertLess(pitch, lip_limit(down, forward) + 1.0, (tag, round(float(t), 2)))
        self.assertGreater(over_before, 50)  # the recordings do ask for it; the loop is what stops it

    def test_follows_faces_except_during_a_move_and_while_still(self):
        mini = FakeMini()
        motion = Motion(mini, Moves(), face_voices=False).start()
        try:
            time.sleep(0.1)
            self.assertEqual(mini.following, [])  # still: the daemon isn't asked to watch the camera
            for state in (LISTENING, THINKING, SPEAKING, motion_mod.LOOKING):
                motion.set(state)
                time.sleep(0.1)
            self.assertEqual(mini.following, [motion_mod.FOLLOW])  # switched on once, and left on
            motion.play("dance")
            time.sleep(0.2)
            self.assertEqual(mini.following[1:], [None])  # a dance is the dance
            motion.cancel()
            time.sleep(0.1)
            self.assertEqual(mini.following[2:], [motion_mod.FOLLOW])
            motion.set(STILL)  # a nap
            time.sleep(0.1)
            self.assertEqual(mini.following[3:], [None])
            motion.set(LISTENING)
            time.sleep(0.1)
        finally:
            motion.stop()
        self.assertEqual(mini.following[4:], [motion_mod.FOLLOW, None])  # and off when RMO stops

    def test_switching_off_is_tried_again_and_a_robot_that_cannot_follow_is_left_alone(self):
        mini = FakeMini()
        fails = {"stop": 1}

        def stop():
            if fails["stop"]:
                fails["stop"] -= 1
                raise OSError("busy")
            mini.following.append(None)

        mini.stop_head_tracking = stop
        with mock.patch.object(motion_mod.Motion, "_loop", lambda self: None):  # the loop's steps are taken by hand
            motion = Motion(mini, None)
        self.assertFalse(motion._follow(True))
        with self.assertRaises(OSError):  # the loop logs this, waits a second and comes round again
            motion._follow(False)
        self.assertTrue(motion._follow(False))  # off now, and the head was let go of
        self.assertEqual(mini.following, [motion_mod.FOLLOW, None])
        mini.start_head_tracking = mock.Mock(side_effect=AttributeError("no such thing"))
        with self.assertLogs("rmo.motion", "WARNING"):
            self.assertFalse(motion._follow(True))
        self.assertFalse(motion._follow(True))  # not asked again
        self.assertEqual(mini.start_head_tracking.call_count, 1)

    def test_with_a_face_in_view_rmo_turns_the_way_its_head_went_and_lets_go_when_the_face_is_gone(self):
        mini = FakeMini()
        face = {"in view": True, "asked": 0}

        def sees_face():
            face["asked"] += 1
            if face["asked"] == 2:
                raise TimeoutError("the daemon was busy")  # skipped, and asked again
            return face["in view"]

        # The daemon has turned the head 30 degrees further to the left than this loop asked.
        sent_pose = mini.get_current_head_pose
        # (While it holds a face: once it has let go, the head is where the loop sends it again.)
        mini.get_current_head_pose = lambda: motion_mod._turned(sent_pose(), math.radians(30 if face["in view"] else 0))
        mini.media.doa = (math.pi / 2 + math.radians(40), True)  # and a voice comes from the right
        with mock.patch.object(motion_mod, "FACE_LOST_S", 0.5):
            motion = Motion(mini, None, sees_face=sees_face).start()
            try:
                motion.listen(math.inf)  # ready: idle, only the head would follow the face
                time.sleep(1.6)
                self.assertGreater(math.degrees(motion._face), 30)  # it went with the head, not toward the voice
                # The voice's direction is noted all the same: 40 degrees to the right of wherever the head was
                # (30 degrees left at first, and further as RMO turned after it).
                there, readings = motion.direction(0.0, time.monotonic())
                self.assertGreater(readings, 3)
                self.assertTrue(-15 < there < math.degrees(motion._head_yaw) - 35, there)
                self.assertEqual(mini.following, [motion_mod.FOLLOW])
                face["in view"] = False
                time.sleep(1.0)
                # Told once to let go of the head, and to go on watching.
                self.assertEqual(mini.following, [motion_mod.FOLLOW, 0.0, motion_mod.FOLLOW])
                time.sleep(1.5)
                self.assertLess(math.degrees(motion._face), 0)  # and now the voice turns it again
                asked = face["asked"]
                motion.set(SPEAKING)  # only while listening
                time.sleep(0.6)
                self.assertLessEqual(face["asked"], asked + 1)
            finally:
                motion.stop()

    def test_antennas_tell_idle_ready_and_thinking_apart_and_only_thinking_trembles(self):
        times = np.arange(0, 6, 0.05)
        seen = {state: np.array([motion_mod.POSES[state](float(t))[1] * [-1, 1] for t in times])  # how far out each leans
                for state in (motion_mod.IDLE, motion_mod.READY, THINKING)}
        idle, ready, thinking = seen[motion_mod.IDLE], seen[motion_mod.READY], seen[THINKING]
        self.assertGreater(idle.min() - ready.max(), 0.25)  # an open V against both up: 15 degrees between them at least
        self.assertLess(idle.max(), 1.0)  # and nowhere near hanging down
        self.assertLess(thinking[:, 0].max(), 0.3)  # one up,
        self.assertGreater(thinking[:, 1].min() - idle.max(), 0.5)  # the other further out than idle ever is
        fastest = {state: float(np.abs(np.diff(out, axis=0)).max()) for state, out in seen.items()}
        self.assertGreater(fastest[THINKING], 8 * max(fastest[motion_mod.IDLE], fastest[motion_mod.READY]))
        # Yet neither is ever still: to the family a still robot has crashed. A sway of 0.08 from end to end,
        # with a head that didn't really move, was taken for one.
        for out in (idle, ready):
            self.assertGreater(float(np.ptp(out[:, 0])), 0.15)
        # No pose leans the antennas toward each other: past about 0.5 that way they meet (they did, 2026-12-09).
        for state, pose in motion_mod.POSES.items():
            for t in times:
                first, second = pose(float(t))[1]
                self.assertTrue(first < 0 < second, (state, first, second))

    def test_ready_ends_by_itself_but_not_in_the_middle_of_a_line(self):
        speaking = {"now": False}
        with mock.patch.object(motion_mod.Motion, "_loop", lambda self: None):  # the loop's steps are taken by hand
            motion = Motion(FakeMini(), None, face_voices=False, hearing=lambda: speaking["now"])
        t0 = time.monotonic()
        grace = motion_mod.READY_GRACE_S

        def antennas_at(t: float) -> str:
            out = -motion._want(t)[0][1][0]  # how far the first one leans out to its side
            return "up" if out < 0.3 else "open"

        motion.listen(t0 + 5)
        self.assertEqual(antennas_at(t0 + 4.9), "up")
        speaking["now"] = True  # a follow-up begun in time...
        self.assertEqual(antennas_at(t0 + 8), "up")  # ...keeps RMO ready past the 5 seconds,
        speaking["now"] = False
        self.assertEqual(antennas_at(t0 + 8 + grace - 0.1), "up")  # and until the app has had time to take the line
        self.assertEqual(antennas_at(t0 + 8 + grace + 0.1), "open")
        speaking["now"] = True  # a line begun after that doesn't bring them up: it needs the name
        self.assertEqual(antennas_at(t0 + 12), "open")

    def test_still_sends_nothing(self):
        mini = FakeMini()
        motion = Motion(mini, None).start()
        try:
            time.sleep(0.2)
            self.assertEqual(mini.sent, [])
            motion.set(LISTENING)
            time.sleep(0.2)
            self.assertTrue(mini.sent)
            motion.set(STILL)
            time.sleep(0.1)
            n = len(mini.sent)
            time.sleep(0.2)
            self.assertEqual(len(mini.sent), n)
        finally:
            motion.stop()

    def test_move_starts_at_its_time(self):
        self.check_scheduled_turn(False, 30.)

    def test_gentle_move_starts_at_its_time(self):
        self.check_scheduled_turn(True, 14.)

    def check_scheduled_turn(self, gentle, minimum):
        mini = FakeMini()
        motion = Motion(mini, Moves(), face_voices=False, gentle=gentle).start()
        try:
            motion.set(SPEAKING)
            start = time.monotonic() + 0.4
            motion.play("look left", at=start)
            time.sleep(1.4)
        finally:
            motion.stop()
        yaw = lambda head: math.degrees(math.atan2(head[1, 0], head[0, 0]))  # noqa: E731
        before = [abs(yaw(h)) for t, h, _, _ in mini.sent if t < start]
        after = [yaw(h) for t, h, _, _ in mini.sent if t > start + 0.9]
        self.assertLess(max(before), 4.0)  # only the talking sway
        self.assertGreater(min(after), minimum)  # turned to its left

    def test_where_a_voice_came_from_is_kept_for_the_log(self):
        motion = Motion(FakeMini(), None)
        # (when, from straight ahead of the head, from straight ahead of the base)
        motion._heard.extend([(10.0, 0.0, math.radians(20)), (10.2, 0.0, math.radians(30)), (10.4, 0.0, math.radians(34)),
                              (40.0, 0.0, math.radians(-50))])
        there, readings = motion.direction(9.5, 11.0)
        self.assertEqual((round(there), readings), (30, 3))  # the middle reading of that stretch
        self.assertIsNone(motion.direction(100.0, 101.0))

    def test_where_a_line_came_from_is_not_pulled_to_straight_ahead(self):
        deg = math.radians

        def line(head: float, *readings: float) -> list[tuple[float, float]]:
            """The chip's readings (degrees from straight ahead of the head) with the head at `head`."""
            return [(deg(off), deg(head + off)) for off in readings]

        def where(readings) -> float:
            return round(math.degrees(where_from(readings)))

        # The sweep of 2026-12-10, a person 44 degrees to the right, the head 19 to the right: the chip gave
        # two answers, and "straight ahead" more often. And as it was with the head at 0, and at 38 to the right.
        self.assertEqual(where(line(-19, -18, -18, -7, -2, -3, -3, -4, -2, -25, -25, -26, -28, -25, -15, -4, -6, -3,
                                    -5, -5, -3, -3)), -44)
        self.assertEqual(where(line(-19, -25, -23, -3, -4, -5, -23, -23, -3, -2, -3, -6, -3, -25, -4, -9, -3, -3)), -42)
        self.assertEqual(where(line(0, -45, -43, -46, -45, -44, -44, -45, -45, -43)), -45)
        self.assertEqual(where(line(-38, -1, -1, 0, 0, -1, -5, -1, 0, -3, -4, -2)), -39)
        # One or two readings off to the side are not enough, nor a quarter of a long line's.
        self.assertEqual(where(line(0, 0, 1, -2, 30, 0, 1, 28)), 1)
        self.assertEqual(where(line(0, *[0] * 12, 30, 31, 29)), 0)
        # Nor readings to the side that agree on nothing: the Mac mini's speaker, the evening before.
        self.assertEqual(where(line(0, -35, -37, 0, 1, -26, 0, 41, -27, 41, -25, 37, 41, 12, -36, 0, 0, 26, 33, -17)), 0)
        # A line with a single reading is that reading, and with none there is nothing to say.
        self.assertEqual(where(line(10, 20)), 30)
        self.assertIsNone(where_from([]))

    def test_a_read_of_the_chip_that_fails_is_tried_again(self):
        # As the log had it three times: an input/output error, once. And the chip's first read after
        # another program has used it gives no answer.
        answers = iter([OSError(5, "Input/Output Error"), None])
        mini = FakeMini()

        def get_DoA():
            answer = next(answers, (math.pi / 2 - math.radians(20), True))  # then a voice 20 degrees to the left
            if isinstance(answer, Exception):
                raise answer
            return answer

        mini.media.get_DoA = get_DoA
        with mock.patch.multiple(motion_mod, DOA_SETTLE_S=0.0, DOA_EVERY_S=0.02, DOA_RETRY_S=0.05):
            motion = Motion(mini, None).start()
            try:
                began = time.monotonic()
                motion.listen()
                time.sleep(0.6)
                there, readings = motion.direction(began, time.monotonic())
            finally:
                motion.stop()
        self.assertEqual(round(there), 20)
        self.assertGreater(readings, 3)

    def test_turns_toward_a_voice_and_holds(self):
        fast = dict(DOA_SETTLE_S=0.0, DOA_EVERY_S=0.02)
        old = {k: getattr(motion_mod, k) for k in fast}
        for k, v in fast.items():
            setattr(motion_mod, k, v)
        mini = FakeMini()
        motion = Motion(mini, None, sees_face=lambda: True).start()  # with someone's face in view the whole time
        try:
            there = math.radians(40)  # a voice 40 degrees to RMO's left

            def talk(seconds: float) -> None:
                end = time.monotonic() + seconds
                while time.monotonic() < end:  # the chip measures from where the head points
                    mini.media.doa = (math.pi / 2 - (there - motion._face), True)
                    time.sleep(0.01)

            motion.listen()  # idle: the voice is noted, and RMO stays as it is
            began = time.monotonic()
            talk(0.6)
            self.assertEqual(motion._face, 0.0)
            mini.media.doa = (math.pi / 2, False)  # the voice stops: what was noted is all there is to go by
            motion.attend(began)  # it heard its name: up, and round to the speaker, not to the face
            self.assertTrue(motion.ready)
            time.sleep(1.2)
            self.assertAlmostEqual(math.degrees(motion._face), 40, delta=6)
            mini.media.doa = (math.pi / 2, False)  # no voice: stay turned
            time.sleep(0.3)
            self.assertAlmostEqual(math.degrees(motion._face), 40, delta=6)
            self.assertAlmostEqual(math.degrees(mini.sent[-1][3]), 40, delta=8)  # the body turned too
        finally:
            motion.stop()
            for k, v in old.items():
                setattr(motion_mod, k, v)

    def test_having_turned_to_the_voice_that_said_its_name_it_is_not_swung_about(self):
        # On the robot (2026-12-09) RMO turned 32 degrees to a voice as it heard its name, swung on to 51 on the
        # line's last few readings, and came back to 39 when the line ended: out and back within a second.
        with mock.patch.object(motion_mod.Motion, "_loop", lambda self: None):  # the loop's steps are taken by hand
            motion = Motion(FakeMini(), None, hearing=lambda: True)  # someone goes on talking: RMO stays ready
        motion.mini.get_current_head_pose = lambda: motion_mod._turned(np.eye(4), motion._face)  # the head keeps up
        t0 = time.monotonic()
        motion.listen()
        motion._state_at = t0 - 10

        def hears(degrees: float, start: float, seconds: float) -> float:
            t = start
            while t < start + seconds:  # the chip measures from where the head points
                motion.mini.media.doa = (math.pi / 2 - (math.radians(degrees) - motion._face), True)
                motion._want(t)
                t += 1 / motion_mod.RATE_HZ
            return t

        def aim() -> float:
            return math.degrees(motion._face_target)

        t = hears(32, t0, 1.0)
        self.assertEqual(aim(), 0.0)  # idle: noted, not turned to
        motion.attend(t0)  # its name was in the line's opening
        t = hears(32, t, 0.1)
        self.assertAlmostEqual(aim(), 32, delta=1)
        t = hears(51, t, 0.3)  # a few readings from somewhere else
        self.assertAlmostEqual(aim(), 32, delta=1)
        t = hears(39, t, 1.4)
        # Where the line came from is what the chip said while the voice was well to the side of the head (32),
        # not what it said once the head had turned to it (39, 7 degrees from straight ahead: see `where_from`).
        self.assertAlmostEqual(motion.direction(t0, t)[0], 32, delta=1)
        motion.attend(t0)  # the line ends: the whole of it came from about where RMO is turned already
        t = hears(32, t, 0.1)
        self.assertAlmostEqual(aim(), 32, delta=1)
        hears(51, t + motion_mod.VOICE_FIRST_S, 1.0)  # later, a voice that really is elsewhere turns it, as before
        self.assertAlmostEqual(aim(), 51, delta=2)


if __name__ == "__main__":
    unittest.main()
