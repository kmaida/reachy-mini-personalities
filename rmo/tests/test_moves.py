"""Checks for RMO's moves that need no robot: `.venv/bin/python -m unittest discover tests`.

  - tags in a reply become moves on the right lines, and are never spoken
  - the quiet marker still works beside them
  - every recording a tag names is on this Mac, and plays from start to end
  - the motion loop never jumps: not between states, not into or out of a move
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
        mini.get_current_head_pose = lambda: motion_mod._turned(sent_pose(), math.radians(30))
        mini.media.doa = (math.pi / 2 + math.radians(40), True)  # and a voice comes from the right
        with mock.patch.object(motion_mod, "FACE_LOST_S", 0.5):
            motion = Motion(mini, None, sees_face=sees_face).start()
            try:
                motion.set(LISTENING)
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
        mini = FakeMini()
        motion = Motion(mini, Moves(), face_voices=False).start()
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
        self.assertGreater(min(after), 30.0)  # turned to its left

    def test_where_a_voice_came_from_is_kept_for_the_log(self):
        motion = Motion(FakeMini(), None)
        motion._heard.extend([(10.0, math.radians(20)), (10.2, math.radians(30)), (10.4, math.radians(34)),
                              (40.0, math.radians(-50))])
        there, readings = motion.direction(9.5, 11.0)
        self.assertEqual((round(there), readings), (30, 3))  # the middle reading of that stretch
        self.assertIsNone(motion.direction(100.0, 101.0))

    def test_turns_toward_a_voice_and_holds(self):
        fast = dict(DOA_SETTLE_S=0.0, DOA_EVERY_S=0.02)
        old = {k: getattr(motion_mod, k) for k in fast}
        for k, v in fast.items():
            setattr(motion_mod, k, v)
        mini = FakeMini()
        motion = Motion(mini, None).start()
        try:
            motion.set(LISTENING)
            there = math.radians(40)  # a voice 40 degrees to RMO's left
            end = time.monotonic() + 1.6
            while time.monotonic() < end:  # the chip measures from where the head points
                mini.media.doa = (math.pi / 2 - (there - motion._face), True)
                time.sleep(0.01)
            self.assertAlmostEqual(math.degrees(motion._face), 40, delta=6)
            mini.media.doa = (math.pi / 2, False)  # no voice: stay turned
            time.sleep(0.3)
            self.assertAlmostEqual(math.degrees(motion._face), 40, delta=6)
            self.assertAlmostEqual(math.degrees(mini.sent[-1][3]), 40, delta=8)  # the body turned too
        finally:
            motion.stop()
            for k, v in old.items():
                setattr(motion_mod, k, v)


if __name__ == "__main__":
    unittest.main()
