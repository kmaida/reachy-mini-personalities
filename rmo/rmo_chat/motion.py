"""RMO's body: one loop that decides, 50 times a second, where the head and
antennas should be, and eases the robot toward it.

What it does, from the bottom layer up:

  state     listening: slow breathing, an antenna flick now and then
            thinking:  head tilted, one antenna fidgeting
            speaking:  small nods and antenna sways
            looking:   level and steady, a little down toward hands and the
                       table, while the camera takes a picture
            still:     nothing is sent, so something else can move the robot
  a move    one of the recordings in moves.py, played when a reply asks for it
            (`play`). It takes over from the state until it ends.
  the lip   the head can't nod far down when it sits low or forward: its chin
            meets the front lip of the body. Every pose is checked against the
            measured limit and nods less if it has to (`clear_of_lip`).
  facing    while listening, RMO turns toward the voice it hears, using the mic
            chip's direction estimate. Everything above is turned that way too.
  faces     the daemon can follow a face with the head by itself: it watches
            the camera, and blends its own aim at the nearest face into
            whatever this loop sends. The loop switches that on and off: on in
            every state, off during a recording (a dance is the dance) and
            while still (a nap: the camera isn't watched at all). While
            listening it also asks the daemon whether it has a face. If so,
            RMO turns the way its head went instead of toward voices: on the
            robot, without this, a voice heard from elsewhere turned the body
            40 degrees off and the head could no longer reach the face. And
            once the face has been gone a few seconds it has the daemon let go
            of the head, which it would otherwise hold toward straight ahead.

Because every tick only moves part of the way to where it wants to be, changes
of state and the start and end of a move blend instead of jumping. Each tick is
also limited to a top speed: some dance recordings jump 40 degrees between two
frames (square waves, and the seams between steps), and played as recorded the
head whipped around and knocked on the body. The speed and easing here are the
gentler of the settings tried on the robot on 2026-12-06 (see the README).

Antenna angles are radians, [right, left]. Head angles are degrees: a negative
pitch looks up, a positive yaw turns to RMO's left.
"""

from __future__ import annotations

import json
import logging
import math
import random
import threading
import time
import urllib.request
from collections import deque
from collections.abc import Callable

import numpy as np
from reachy_mini.motion.move import Move
from reachy_mini.utils import create_head_pose
from reachy_mini.utils.interpolation import linear_pose_interpolation
from scipy.spatial.transform import Rotation

from .moves import Moves

log = logging.getLogger("rmo.motion")

LISTENING, THINKING, SPEAKING, LOOKING, STILL = "listening", "thinking", "speaking", "looking", "still"

RATE_HZ = 50
EASE = 0.15  # the share of the remaining distance covered each tick: settles in about 0.3 s
MOVE_EASE = 0.35  # a recording is followed, with its sharp corners rounded off
BLEND_IN_S = 0.4  # a recording takes over this gradually
# The most one tick may move: 150 degrees a second for the head. At 400 the
# sharpest dance steps were 7 to 14 dB louder in the robot's own mic.
MAX_HEAD_STEP = math.radians(3)
MAX_ANTENNA_STEP = 0.3
MAX_YAW_STEP = math.radians(6)

# Facing a voice. The mic chip reports where sound comes from: 0 at RMO's
# left, pi/2 straight ahead, pi at its right (checked on the robot, see the
# README), measured from wherever the head is turned at that moment.
DOA_EVERY_S = 0.1
DOA_SETTLE_S = 0.8  # after RMO stops talking, its own voice is still what the chip hears
FACE_MAX = math.radians(55)
FACE_DEADBAND = math.radians(10)  # don't chase small differences
FACE_SPEED = math.radians(60)  # per second
FACE_HOME_S = 120.0  # with no voice for this long, face forward again

# The body's front lip. Measured on the robot on 2026-12-06 by nodding down from
# 29 positions and reading where the head stopped following: at rest height it
# nods 28 degrees down freely, but only about 24 with the head 20 mm lower, 16 at
# 30 mm and 9 at 40 mm (0.72 degrees lost per mm), and about 11 degrees less for
# every 10 mm the head sits forward. Turning the whole robot changes nothing.
# These numbers stay 10 degrees short of where it touched, because the head
# really nods 3 to 10 degrees further than it's told (it's heavy, and it swings).
LIP_PITCH = 28.0  # degrees of nod allowed at rest height
LIP_PER_MM_DOWN = 0.72
LIP_PER_MM_FORWARD = 1.2

# Looking, for a picture: the head settles here first. People hold things up
# below RMO's eye line, and what lies on the table is lower still.
LOOK_DOWN = 8.0  # degrees of nod
LOOK_SETTLE_S = 0.35  # from listening or thinking the head is within half a degree by then

# Following a face: the share of the head's aim the daemon's tracking gets.
# The rest is this loop's own nods and tilts, which should still show. The
# daemon blends after this loop's lip check, so its share has to be safe by
# itself: it aims 15 degrees under the face, and the lowest face the camera
# sees is 26 degrees down, so at 0.6 the nod stays near 25 degrees, inside the
# limit at rest height. (Worked out from the daemon's code, not measured.)
FOLLOW = 0.6
FACE_ASK_S = 0.25  # how often the daemon is asked whether it has a face
FACE_FRESH_S = 1.0  # a face it had this recently is the one RMO is turned to
FACE_LOST_S = 3.0  # this long without one, and the daemon is told to let go of the head
DAEMON = "http://localhost:8000"

TAU = 2 * math.pi


def _listening(t: float, flick: float):
    """Slow breathing. `flick` (0 to 1 and back) raises the right antenna."""
    head = create_head_pose(pitch=1.2 * math.sin(TAU * t / 4.6), roll=0.8 * math.sin(TAU * t / 7.3))
    sway = 0.04 * math.sin(TAU * t / 5.9)
    return head, np.array([0.15 + sway + 0.35 * flick, -0.15 - sway]), 0.0


def _thinking(t: float, _flick: float):
    head = create_head_pose(roll=10, pitch=-6)
    return head, np.array([0.3 + 0.1 * math.sin(TAU * t / 0.7), -0.6]), 0.0


def _speaking(t: float, _flick: float):
    # Two speeds mixed, so the nodding doesn't look like a metronome.
    head = create_head_pose(
        pitch=2.5 * math.sin(TAU * t / 0.83) + 1.5 * math.sin(TAU * t / 2.9),
        roll=3.0 * math.sin(TAU * t / 2.1),
        yaw=2.0 * math.sin(TAU * t / 3.7),
    )
    a = 0.25 + 0.15 * math.sin(TAU * t / 0.83)
    return head, np.array([a, -a]), 0.0


def _looking(_t: float, _flick: float):
    """Nothing sways: the picture is taken in this pose."""
    return create_head_pose(pitch=LOOK_DOWN), np.array([0.3, -0.3]), 0.0


POSES = {LISTENING: _listening, THINKING: _thinking, SPEAKING: _speaking, LOOKING: _looking}


def daemon_sees_face() -> bool:
    """Whether the daemon's face tracking has a face right now. (Asked over
    its local web API: the status the SDK keeps for an app isn't refreshed.)"""
    with urllib.request.urlopen(f"{DAEMON}/api/media/tracking/face", timeout=0.1) as reply:
        return bool(json.load(reply)["face_target"]["detected"])


def _turned(head: np.ndarray, angle: float) -> np.ndarray:
    """The head pose, turned `angle` radians to the left about the vertical."""
    c, s = math.cos(angle), math.sin(angle)
    turn = np.array([[c, -s, 0, 0], [s, c, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]], dtype=np.float64)
    return turn @ head


def lip_limit(down_mm: float, forward_mm: float) -> float:
    """The furthest the head may nod down, in degrees, when it sits this far
    below rest height and this far forward (negatives: above, behind)."""
    return LIP_PITCH - LIP_PER_MM_DOWN * down_mm - LIP_PER_MM_FORWARD * max(0.0, forward_mm)


def nod_of(head: np.ndarray) -> tuple[float, float, float]:
    """A head pose's nod in degrees (down is positive), and how far it sits
    below rest height and forward along the way it faces, in mm."""
    roll, pitch, yaw = Rotation.from_matrix(head[:3, :3]).as_euler("xyz")
    forward = head[0, 3] * math.cos(yaw) + head[1, 3] * math.sin(yaw)
    return math.degrees(pitch), -head[2, 3] * 1000, forward * 1000


def clear_of_lip(head: np.ndarray) -> np.ndarray:
    """The head pose, nodding no further down than the lip allows there."""
    pitch, down, forward = nod_of(head)
    limit = lip_limit(down, forward)
    if pitch <= limit:
        return head
    roll, _, yaw = Rotation.from_matrix(head[:3, :3]).as_euler("xyz")
    out = head.copy()
    out[:3, :3] = Rotation.from_euler("xyz", [roll, math.radians(limit), yaw]).as_matrix()
    return out


def angle_between(a: np.ndarray, b: np.ndarray) -> float:
    """Radians of rotation from head pose a to head pose b."""
    cos = (np.trace(a[:3, :3].T @ b[:3, :3]) - 1) / 2
    return math.acos(max(-1.0, min(1.0, cos)))


def step_toward(pose, want, ease: float):
    """One tick from `pose` toward `want`: `ease` of the way, or the top speed
    if that's less. Both are (head, antennas, body yaw)."""
    gap = angle_between(pose[0], want[0])
    share = ease if gap * ease <= MAX_HEAD_STEP else MAX_HEAD_STEP / gap
    head = linear_pose_interpolation(pose[0], want[0], share)
    antennas = pose[1] + np.clip((want[1] - pose[1]) * ease, -MAX_ANTENNA_STEP, MAX_ANTENNA_STEP)
    yaw = pose[2] + max(-MAX_YAW_STEP, min(MAX_YAW_STEP, (want[2] - pose[2]) * ease))
    return head, antennas, yaw


class Motion:
    def __init__(self, mini, moves: Moves | None = None, face_voices: bool = True, follow_faces: bool = True,
                 sees_face: Callable[[], bool] | None = None):
        """`sees_face` says whether the daemon has a face in view (the app
        passes `daemon_sees_face`). Without it the head still follows faces,
        but the rest of RMO goes on turning toward voices."""
        self.mini = mini
        self.moves = moves
        self.face_voices = face_voices
        self.follow_faces = follow_faces
        self.sees_face = sees_face
        self._following = False  # the daemon's face tracking is on
        self._face_ask_at = 0.0
        self._face_at: float | None = None  # when the daemon last had a face
        self.state = STILL
        self._state_at = 0.0
        self._lock = threading.Lock()
        self._queued: tuple[Move, float] | None = None  # a move, and when to start it
        self._move: Move | None = None
        self._move_t0 = 0.0
        self._face = 0.0  # which way RMO is turned now, radians to its left
        self._face_target = 0.0
        self._voices: deque[float] = deque(maxlen=5)
        # Where the chip heard speech lately: when, and which way from straight ahead of the robot's base, radians
        # to its left. A minute's worth, for `direction`.
        self._heard: deque[tuple[float, float]] = deque(maxlen=600)
        self._head_yaw = 0.0  # where the daemon had the head turned when it last held a face
        self._voice_at = time.monotonic()
        self._doa_at = 0.0
        self._flick_at = time.monotonic() + random.uniform(6, 18)
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, name="rmo-motion", daemon=True)

    # -- for the app -------------------------------------------------------

    def start(self) -> "Motion":
        self._thread.start()
        return self

    def set(self, state: str) -> None:
        if state != self.state:
            self._state_at = time.monotonic()  # first: the loop reads it as soon as it sees the state
            self.state = state

    def play(self, tag: str, at: float | None = None) -> None:
        """Start the tag's move at `at` (time.monotonic(); now if left out),
        replacing whatever move is running then."""
        picked = self.moves.pick(tag) if self.moves else None
        if picked is None:
            log.info("no move for [%s]", tag)
            return
        label, move = picked
        log.info("move [%s]: %s, %.1fs", tag, label, move.duration)
        with self._lock:
            self._queued = (move, time.monotonic() if at is None else at)

    def hold_to_look(self) -> None:
        """Stop any move and settle in the looking pose, steady enough for a
        picture when this returns. The caller sets the next state after it."""
        self.cancel()
        self.set(LOOKING)
        time.sleep(LOOK_SETTLE_S)

    def perk(self) -> None:
        """Flick an antenna now: RMO heard its name."""
        self._flick_at = time.monotonic()

    def cancel(self) -> None:
        """Drop the running move and any waiting one (someone talked over RMO)."""
        with self._lock:
            self._queued = self._move = None

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=3)
        try:
            self._follow(False)
        except Exception as e:
            log.warning("couldn't switch face following off: %s", e)

    # -- the loop ----------------------------------------------------------

    def _loop(self) -> None:
        pose = None  # where the robot was last sent: head, antennas, body yaw
        while not self._stop.is_set():
            tick = time.monotonic()
            try:
                want, ease = self._want(tick)
                # Follow a face except during a recording or while still. Letting
                # go hands the head back wherever the face had it, so the loop
                # starts again from where the head really is.
                if self._follow(want is not None and self._move is None) or self._with_face(tick):
                    pose = None
                if want is None:
                    pose = None
                else:
                    if pose is None:  # starting, or back from being still
                        pose = self._where()
                    pose = step_toward(pose, want, ease)
                    self.mini.set_target(head=pose[0], antennas=pose[1].tolist(), body_yaw=float(pose[2]))
            except Exception as e:  # motion is decoration: never let it take the app down
                log.warning("motion failed: %s", e)
                pose = None
                self._stop.wait(1.0)
            self._stop.wait(max(0.0, 1 / RATE_HZ - (time.monotonic() - tick)))

    def _follow(self, on: bool) -> bool:
        """Switch the daemon's face tracking. True if the head was just let
        go of. If switching off fails, the loop tries again in a second."""
        if on == self._following or (on and not self.follow_faces):
            return False
        if on:
            try:
                self.mini.start_head_tracking(FOLLOW)
            except Exception as e:
                log.warning("can't follow faces (%s): RMO won't", e)
                self.follow_faces = False
                return False
        else:
            self.mini.stop_head_tracking()
        self._following, self._face_at = on, None
        return not on

    def _with_face(self, now: float) -> bool:
        """While listening, with the daemon holding a face: turn the rest of
        RMO the way the head went. True if the face has been gone long enough
        that the daemon was told to let go of the head."""
        if not self._following or self.sees_face is None or self.state != LISTENING or now < self._face_ask_at:
            return False
        self._face_ask_at = now + FACE_ASK_S
        try:
            seen = self.sees_face()
        except Exception:
            return False  # the daemon was busy: ask again in a moment
        if seen:
            self._face_at = now
            head = np.asarray(self.mini.get_current_head_pose())
            self._head_yaw = math.atan2(head[1, 0], head[0, 0])
            there = max(-FACE_MAX, min(FACE_MAX, self._head_yaw))
            if abs(there - self._face_target) > FACE_DEADBAND:
                self._face_target = there
            self._voices.clear()
            self._voice_at = now
        elif self._face_at is not None and now - self._face_at > FACE_LOST_S:
            self._face_at = None
            self.mini.start_head_tracking(0.0)  # drops its aim
            self.mini.start_head_tracking(FOLLOW)  # and watches for the next face
            return True
        return False

    def _where(self):
        """The robot's pose right now, to ease away from."""
        head_joints, antennas = self.mini.get_current_joint_positions()
        return (np.asarray(self.mini.get_current_head_pose(), dtype=np.float64),
                np.asarray(antennas, dtype=np.float64), float(head_joints[0]))

    def _want(self, now: float):
        """Where the robot should be heading at `now`, and how fast to ease
        there. None while still."""
        with self._lock:
            if self._queued and now >= self._queued[1]:
                self._move, self._move_t0, self._queued = self._queued[0], now, None
            move, t = self._move, now - self._move_t0
            if move is not None and t >= move.duration:
                move = self._move = None
        state = self.state
        if move is not None:
            head, antennas, yaw = move.evaluate(t)
            ease = min(MOVE_EASE, EASE + (MOVE_EASE - EASE) * t / BLEND_IN_S)
        elif state == STILL:
            return None, 0.0
        else:
            if state == LISTENING:
                self._hear(now)
            head, antennas, yaw = POSES[state](now, self._flick(now) if state == LISTENING else 0.0)
            ease = EASE
        self._turn(now)
        return (_turned(clear_of_lip(head), self._face), antennas, yaw + self._face), ease

    def _flick(self, now: float) -> float:
        """0, except for half a second every so often: an antenna flick."""
        u = (now - self._flick_at) / 0.5
        if u >= 1:
            self._flick_at = now + random.uniform(6, 18)
        return math.sin(math.pi * u) if 0 < u < 1 else 0.0

    # -- facing a voice ------------------------------------------------------

    def _hear(self, now: float) -> None:
        """Note where the voice is, if the chip hears one."""
        if not self.face_voices or now < self._doa_at or now - self._state_at < DOA_SETTLE_S:
            return
        # RMO looking at a face is turned to that face, not to the voice; the direction is still noted.
        at_face = self._face_at is not None and now - self._face_at < FACE_FRESH_S
        self._doa_at = now + DOA_EVERY_S
        try:
            heard = self.mini.media.get_DoA()
        except Exception as e:  # a USB read can fail, as when two apps ask the chip at once
            heard = None
            log.warning("can't read the voice's direction (%s): RMO won't turn toward voices", e)
        if heard is None:
            self.face_voices = False  # no mic chip to ask
            return
        angle, speech = heard
        if not speech:
            return
        # The chip's angle is measured from where the head points now.
        self._heard.append((now, (self._head_yaw if at_face else self._face) + (math.pi / 2 - angle)))
        if at_face:
            return
        self._voices.append(self._face + (math.pi / 2 - angle))
        self._voice_at = now
        if len(self._voices) >= 3:
            there = max(-FACE_MAX, min(FACE_MAX, float(np.median(self._voices))))
            if abs(there - self._face_target) > FACE_DEADBAND:
                self._face_target = there

    def direction(self, start: float, end: float) -> tuple[float, int] | None:
        """Where the speech heard between `start` and `end` (time.monotonic())
        came from: degrees to the left of straight ahead of the robot's base
        (the middle reading), and how many readings that is from. None
        without any. Good to 10 or 20 degrees at best (see the README), and
        it can't tell front from back."""
        there = [angle for at, angle in list(self._heard) if start <= at <= end]
        return (math.degrees(float(np.median(there))), len(there)) if there else None

    def _turn(self, now: float) -> None:
        if now - self._voice_at > FACE_HOME_S:
            self._face_target = 0.0
            self._voices.clear()
        step = FACE_SPEED / RATE_HZ
        self._face += max(-step, min(step, self._face_target - self._face))
