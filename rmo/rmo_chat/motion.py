"""RMO's body: one loop that decides, 50 times a second, where the head and
antennas should be, and eases the robot toward it.

What it does, from the bottom layer up:

  state     listening: slow breathing, and the antennas show whether a
                       line needs RMO's name. Idle (it does): an open V.
                       Ready (it doesn't: a follow-up, a guess, or RMO just
                       heard its name): both up
            thinking:  head tilted, one antenna up and trembling, the other
                       out to the side. Nothing else trembles, so the tremble
                       means "working on an answer"
            speaking:  small nods and antenna sways
            looking:   level and steady, a little down toward hands and the
                       table, while the camera takes a picture
            still:     nothing is sent, so something else can move the robot
  dancing   while RMO dances along to music (dance.py), that is how it
            listens: in time to the beat while it has one, and with its head
            cocked to one side, breathing, while it listens for one. Thinking
            and speaking look as they always do, and then the dance goes on
  a move    one of the recordings in moves.py, played when a reply asks for it
            (`play`). It takes over from the state until it ends.
  the lip   the head can't nod far down when it sits low or forward: its chin
            meets the front lip of the body. Every pose is checked against the
            measured limit and nods less if it has to (`clear_of_lip`).
  facing    while ready, RMO turns toward the voice it hears, using the mic
            chip's direction estimate. Everything above is turned that way
            too. While idle it only notes where voices come from, and turns
            to the one that says its name (`attend`), whoever's face the head
            was on: for a few seconds that voice counts for more than a face.
  faces     the daemon can follow a face with the head by itself: it watches
            the camera, and blends its own aim at the nearest face into
            whatever this loop sends. The loop switches that on and off: on in
            every state, off during a recording (a dance is the dance),
            while dancing along, and
            while still (a nap: the camera isn't watched at all). While
            listening it also asks the daemon whether it has a face. If so,
            and RMO is ready, it turns the way its head went instead of
            toward voices (idle, only the head follows the face): on the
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

No awake state is ever perfectly still: to the family a robot that doesn't
move at all has crashed (the owner, 2026-12-09). Slow breathing is enough.

Antenna angles are radians, one per antenna. Each antenna swings sideways,
like a clock hand seen from the front: near 0 it stands up, and it leans out
to its own side when the first angle falls and the second grows, so [-a, a]
is a V and [a, -a] leans them toward each other. Past about 0.5 that way they
meet: on 2026-12-09 an "open V" written [0.6, -0.6] left both motors pressing
at 0.515, told to go on to 0.68. The maker's own recordings show the outward
side: its sad and sleepy ones droop to [-2.7, 3.3], and nothing in them goes
past 1.05 the other way. (Which of the two is the left one, the SDK doesn't
agree with itself.) Until that day the speaking and looking poses leaned the
antennas toward each other too, by up to 23 degrees; every pose here now
leans them out. Head angles are degrees: a negative pitch looks up, a positive
yaw turns to RMO's left.
"""

from __future__ import annotations

import json
import logging
import math
import os
import threading
import time
import urllib.request
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from reachy_mini.motion.move import Move
from reachy_mini.utils import create_head_pose
from reachy_mini.utils.interpolation import linear_pose_interpolation
from scipy.spatial.transform import Rotation

from .dance import DanceAlong
from .moves import DANCE_ALONG, STOP_DANCING, Moves, accent, demonstration

log = logging.getLogger("rmo.motion")

LISTENING, THINKING, SPEAKING, LOOKING, STILL = "listening", "thinking", "speaking", "looking", "still"
IDLE, READY = "idle", "ready"  # the two looks of listening

# How far each antenna leans out to its side, in radians from where it stands at 0.
READY_OUT = 0.15  # both up
IDLE_OUT = 0.6  # an open V, about 35 to 40 degrees out: relaxed, well short of hanging down
THINK_UP, THINK_OUT = 0.15, 1.3  # one up, the other out to its side
TREMBLE, TREMBLE_S = 0.1, 0.7  # the raised one while thinking: about 6 degrees each way, 1.4 times a second
# Breathing while listening: the head's nod and tilt in degrees each way, and
# the antennas' sway in radians. Read off the robot on 2026-12-09: told to nod
# 1.2 degrees and tilt 0.8, as it had been since the start, the head didn't
# move at all (it follows about a third of a small slow change), so a 0.04
# sway of the antennas was all a listening RMO showed, and the family took it
# for crashed.
BREATH_NOD, BREATH_TILT, BREATH_ANTENNA = 3.0, 2.0, 0.08
# Someone talking to a ready RMO keeps it ready to the end of their line and
# this long after, while the app decides what the line was.
READY_GRACE_S = 1.0
# What an idle RMO looks at. The head follows the nearest face; the body turns
# toward nobody until RMO hears its name. (IDLE_FACES off: it looks at nobody.
# IDLE_TURNS on: it turns to faces and voices as it does when ready.)
IDLE_FACES, IDLE_TURNS = True, False
# Having turned to the voice that said its name, RMO stays turned to it this
# long whatever face the head is on (the one in view may not be the speaker).
# By then the head has found the speaker's face, if there is one to find.
VOICE_FIRST_S = 3.0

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
# Skipped after RMO stops talking. On 2026-12-10 the chip said "speech" in none of 337 reads while the
# robot's own speaker played a sentence; after it stopped, five times of six it never did, and once its last
# was 0.49 s after. (This was 0.8 until then, and most quick answers lost their direction to it.)
DOA_SETTLE_S = 0.5
DOA_RETRY_S = 5.0  # after a read of the chip that failed, before it is asked again
FACE_MAX = math.radians(55)
FACE_DEADBAND = math.radians(10)  # don't chase small differences
# Where a line came from. The chip is right about a voice well to the side of where the head points (to a
# few degrees at 45, 65 and 80, in a sweep of the head on 2026-12-10 with a person talking from one seat).
# But whenever it is unsure it says "straight ahead of the head", and with the person 25 degrees to one side
# it gave both answers, straight ahead more often. So a line's readings off to the side count for more than
# the ones straight ahead (within AHEAD of it): when there are at least SIDE_MIN of them, at least SIDE_SHARE
# of the line's readings, and SIDE_AGREE of them lie within SIDE_NEAR of their own middle, that middle is
# the line's direction. Otherwise it is the middle of all the readings. (See "Moving" in the README.)
AHEAD = math.radians(12)
SIDE_MIN = 3
SIDE_SHARE = 0.25
SIDE_NEAR = math.radians(10)
SIDE_AGREE = 2 / 3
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

# Listening for a beat to dance to: the head cocked this far to one side, in degrees.
FINDING_TILT = 9.0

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


def _breathing(t: float, out: float):
    """Slow breathing, with both antennas leaning `out`."""
    head = create_head_pose(pitch=BREATH_NOD * math.sin(TAU * t / 4.6), roll=BREATH_TILT * math.sin(TAU * t / 7.3))
    a = out + BREATH_ANTENNA * math.sin(TAU * t / 5.9)
    return head, np.array([-a, a]), 0.0


def _finding(t: float):
    """Listening for a beat: breathing, antennas up, the head cocked to one side."""
    head, antennas, yaw = _breathing(t, READY_OUT)
    return create_head_pose(roll=FINDING_TILT) @ head, antennas, yaw


def _thinking(t: float):
    head = create_head_pose(roll=10, pitch=-6)
    return head, np.array([-THINK_UP - TREMBLE * math.sin(TAU * t / TREMBLE_S), THINK_OUT]), 0.0


def _speaking(t: float, gain: float = 1.0):
    # Two speeds mixed, so the nodding doesn't look like a metronome.
    head = create_head_pose(
        pitch=gain * (2.5 * math.sin(TAU * t / 0.83) + 1.5 * math.sin(TAU * t / 2.9)),
        roll=gain * 3.0 * math.sin(TAU * t / 2.1),
        yaw=2.0 * math.sin(TAU * t / 3.7),
    )
    a = 0.25 + gain * 0.15 * math.sin(TAU * t / 0.83)
    return head, np.array([-a, a]), 0.0


def _looking(_t: float):
    """Nothing sways: the picture is taken in this pose."""
    return create_head_pose(pitch=LOOK_DOWN), np.array([-0.3, 0.3]), 0.0


POSES = {IDLE: lambda t: _breathing(t, IDLE_OUT), READY: lambda t: _breathing(t, READY_OUT),
         THINKING: _thinking, SPEAKING: _speaking, LOOKING: _looking}

EXPRESSION_S = 8.0


@dataclass(frozen=True)
class _Expression:
    started: float
    energy: float
    warmth: float
    previous: tuple[float, float]

    def at(self, now: float) -> tuple[float, float]:
        # Blend from the current posture on replacement. Only two numbers
        # carry over, never a queue of previous requests.
        age = max(0., now - self.started)
        rise = min(1., age / .35)
        fade = max(0., min(1., (EXPRESSION_S - age) / 5.))
        old = 1 - rise * rise * (3 - 2 * rise)
        new = (1 - old) * fade * fade * (3 - 2 * fade)
        return old * self.previous[0] + new * self.energy, old * self.previous[1] + new * self.warmth


def _expressive_pose(state: str, now: float, energy: float, warmth: float):
    """Shade the existing rhythms. Use their ongoing phase for variation.

    More energy lifts the head and gives speech a larger swing. A soft
    sideways tilt and unequal antenna lift follow the slower breathing
    rhythm. Leave ready and thinking antennas completely unmodified.
    """
    speaking = state == SPEAKING
    head, antennas, yaw = _speaking(now, 1 + .24 * energy) if speaking else POSES[state](now)
    side = warmth * math.sin(TAU * now / 7.3)
    head = head @ create_head_pose(pitch=-2.5 * energy, roll=2.0 * side)
    if speaking or state == IDLE:
        # At maximum swing the speaking pair still leans .064 rad out.
        # Bias both in the same direction, leaving at least .024 rad out.
        antennas += (.04 if speaking else .08) * side
    return head, antennas, yaw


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


def where_from(readings: list[tuple[float, float]]) -> float | None:
    """Where a line came from, in radians to the left of straight ahead of the robot's base. Each reading
    is the chip's angle from straight ahead of the head, and that angle added to the head's own. None
    without any."""
    if not readings:
        return None
    side = [there for off, there in readings if abs(off) > AHEAD]
    if len(side) >= max(SIDE_MIN, SIDE_SHARE * len(readings)):
        middle = float(np.median(side))
        if sum(abs(there - middle) <= SIDE_NEAR for there in side) >= SIDE_AGREE * len(side):
            return middle
    return float(np.median([there for _, there in readings]))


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
                 sees_face: Callable[[], bool] | None = None, hearing: Callable[[], bool] | None = None,
                 dance: DanceAlong | None = None, gentle: bool | None = None):
        """`sees_face` says whether the daemon has a face in view (the app
        passes `daemon_sees_face`). Without it the head still follows faces,
        but the rest of RMO goes on turning toward voices. `hearing` says
        whether someone is in the middle of a line (the listener knows).
        `dance` is RMO's dancing along to music (dance.py): without it the
        tags that start and stop that do nothing."""
        self.gentle = os.getenv("RMO_GENTLE_MOTION") == "1" if gentle is None else gentle
        self.refined = self.gentle and os.getenv("RMO_PHASE_1B1") == "1"
        self._sample = None
        self._feedback = None
        self.mini = mini
        self.moves = moves
        self.dance = dance
        self.face_voices = face_voices
        self.follow_faces = follow_faces
        self.sees_face = sees_face
        self.hearing = hearing
        self.ready = False  # listening, and a line needs no name: antennas up
        self._ready_until = 0.0
        self._attend: float | None = None  # asked to turn to the voice heard since then (`attend`)
        self._voice_first_until = 0.0  # until then the body stays turned to that voice, not to a face
        self._following = False  # the daemon's face tracking is on
        self._face_ask_at = 0.0
        self._face_at: float | None = None  # when the daemon last had a face
        self.notice_until = 0.0
        self.state = STILL
        self._state_at = 0.0
        self._lock = threading.Lock()
        self._lesson = None
        self._lesson_end = -float("inf")
        self._expression: _Expression | None = None
        self._restrained = False
        self._queued: tuple[Move, float] | None = None  # a move, and when to start it
        self._move: Move | None = None
        self._move_t0 = 0.0
        self._face = 0.0  # which way RMO is turned now, radians to its left
        self._face_target = 0.0
        self._voices: deque[float] = deque(maxlen=5)
        # Where the chip heard speech lately: when, which way from straight ahead of the head, and which way
        # from straight ahead of the robot's base, radians to the left. A minute's worth, for `direction`.
        self._heard: deque[tuple[float, float, float]] = deque(maxlen=600)
        self._head_yaw = 0.0  # where the daemon had the head turned when it last held a face
        self._voice_at = time.monotonic()
        self._doa_at = 0.0
        self._doa_failed = False  # the last read of the chip failed
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, name="rmo-motion", daemon=True)

    # -- for the app -------------------------------------------------------

    @property
    def idle(self) -> bool:
        return (self._lesson is None and not self._restrained and self.state == LISTENING and not self.ready and not self._dancing
                and self._move is None and self._queued is None)

    def reserve_lesson(self, move, now):
        from .imitation_motion import Window

        with self._lock:
            if (not self.gentle or not self.idle or self._attend is not None
                    or self._stop.is_set() or now < self.notice_until):
                raise ValueError("RMO is busy. Try again after the conversation.")
            self._expression = None
            # Five seconds for approach, settling and neutral release.
            timeout = max(14., move.duration + 5.) if move is not None else 14.
            self._lesson = Window(move, now + timeout)
            return self._lesson

    def release_lesson(self, window):
        with self._lock:
            if self._lesson is window:
                if window.previous is not None:
                    self._lesson_end = window.previous
                window.cancelled = window.cancelled or not window.finished
                self._lesson = None

    def _lesson_tick(self, window, tick, pose):
        if window.cancelled or window.finished or (self.hearing and self.hearing()):
            if not window.finished:
                window.cancelled = True
            return None
        self._follow(False)
        measured = self._where()
        next_pose = window.step(tick, measured, pose, self.step)
        with self._lock:
            if (window is not self._lesson or window.cancelled or next_pose is None or self._stop.is_set()
                    or self._restrained or self.state != LISTENING or self.ready or self._dancing):
                if not window.finished:
                    window.cancelled = True
                return None
            head, antennas, yaw = next_pose
            self.mini.set_target(head=head, antennas=antennas.tolist(), body_yaw=float(yaw))
            self._face = self._face_target = yaw
            window.finished = window.final_command
            return next_pose

    def restrained(self, quiet: bool) -> None:
        """Withdraw optional motion without changing the gate's readiness signals."""
        with self._lock:
            self._restrained = quiet
            if quiet:
                if self._lesson is not None:
                    self._lesson.cancelled = True
                self._queued = self._move = self._expression = None
                self.notice_until = 0.0
        # Beat shutdown may join a worker. Never hold the motion lock here.
        if quiet and self.dance is not None and self.dance.on:
            self.dance.stop()

    def expression(self, energy: float, warmth: float) -> None:
        """Replace a transient posture request. Zero or invalid input cancels it."""
        with self._lock:
            if (not self._restrained and (energy or warmth)
                    and -1 <= energy <= 1 and -1 <= warmth <= 1):
                now = time.monotonic()
                previous = self._expression.at(now) if self._expression else (0., 0.)
                self._expression = _Expression(now, energy, warmth, previous)
            else:
                self._expression = None

    def start(self) -> "Motion":
        self._thread.start()
        return self

    def set(self, state: str) -> None:
        if state != self.state:
            if state == STILL:
                with self._lock:
                    self._expression = None
            self._state_at = time.monotonic()  # first: the loop reads it as soon as it sees the state
            self.state = state

    def play(self, tag: str, at: float | None = None) -> None:
        """Start the tag's move at `at` (time.monotonic(); now if left out),
        replacing whatever move is running then. The two tags for dancing
        along start and stop that instead, at once: it is no recording, and
        shows whenever RMO listens."""
        if self._lesson is not None or (self._restrained and tag != STOP_DANCING):
            return
        if tag in (DANCE_ALONG, STOP_DANCING):
            if self.dance is not None:
                self.dance.start() if tag == DANCE_ALONG else self.dance.stop()
            return
        picked = self.moves.pick(tag) if self.moves else None
        if picked is None:
            log.info("no move for [%s]", tag)
            return
        label, move = picked
        with self._lock:
            if self._restrained or self._lesson is not None:
                return
            self._queued = (move, time.monotonic() if at is None else at)
            if self.refined:
                self._sample = (tag, move, self._queued[1], None, 0.)
                self._feedback = (time.monotonic(), tag, "queued")

        log.info("move [%s]: %s, %.1fs", tag, label, move.duration)

    def hold_to_look(self) -> None:
        """Stop any move and settle in the looking pose, steady enough for a
        picture when this returns. The caller sets the next state after it."""
        self.cancel()
        self.set(LOOKING)
        time.sleep(LOOK_SETTLE_S)

    def listen(self, ready_until: float = 0.0) -> None:
        """Listen. Until `ready_until` (time.monotonic()) a line needs no
        name, and the antennas are up to say so; after it they drop to idle
        by themselves."""
        with self._lock:
            self._ready_until, self.ready = ready_until, time.monotonic() < ready_until
        self.set(LISTENING)

    def attend(self, since: float) -> None:
        """RMO heard its name, or a line that is for it: antennas up, and
        turn toward the voice heard since `since` (time.monotonic()). The
        loop does the turning, on its next tick (`_to_voice`)."""
        with self._lock:
            self._ready_until, self.ready = max(self._ready_until, time.monotonic() + READY_GRACE_S), True
            self._attend = since

    def cancel(self) -> None:
        """Drop the running move and any waiting one (someone talked over RMO)."""
        with self._lock:
            if self._lesson is not None:
                self._lesson.cancelled = True
            self._queued = self._move = self._expression = None

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=3)
        try:
            self._follow(False)
        except Exception as e:
            log.warning("couldn't switch face following off: %s", e)

    # -- the loop ----------------------------------------------------------

    def step(self, pose, want, ease):
        """Apply the ordinary easing, optionally with smaller per-tick limits."""
        if not self.gentle:
            return step_toward(pose, want, ease)
        # Limit translation as well as rotation when leaving a recording.
        distance = np.linalg.norm(want[0][:3, 3] - pose[0][:3, 3])
        angle = angle_between(pose[0], want[0])
        share = min(ease, .001 / max(distance, 1e-9), math.radians(1.5) / max(angle, 1e-9))
        head = linear_pose_interpolation(pose[0], want[0], share)
        # 7.5 rad/s at 50 Hz, below the SDK antenna speed of 8.
        antennas = pose[1] + np.clip((want[1] - pose[1]) * ease, -.15, .15)
        limit = math.radians(1.5)
        yaw = pose[2] + max(-limit, min(limit, (want[2] - pose[2]) * ease))
        return clear_of_lip(head), antennas, yaw

    def _observe(self, now):
        # Read the SDK's cached pose only. A change includes tracking and any
        # preceding pose. It cannot establish that a particular move succeeded.
        with self._lock:
            sample = self._sample
            if sample is None or sample[2] > now:
                return
            tag, move, _, origin, peak = sample
            active = self._move is move
        if active:
            try:
                head = np.asarray(self.mini.get_current_head_pose(), dtype=float)
                if head.shape == (4, 4) and np.isfinite(head).all():
                    if origin is None:
                        origin = head.copy()
                    peak = max(peak, math.degrees(angle_between(origin, head)))
            except Exception:
                # Unavailable feedback must never stall commands.
                pass
        with self._lock:
            if self._sample is not sample:
                return
            self._sample = (tag, move, now + .1, origin, peak) if active else None
            status = "pose unavailable" if origin is None else f"reported head rotation up to {peak:.1f} degrees"
            self._feedback = (now, tag, status)
            if not active:
                log.info("gesture [%s] ended or cancelled, %s", tag, status)

    def feedback(self):
        with self._lock:
            if self._feedback and time.monotonic() - self._feedback[0] < 45:
                _, tag, status = self._feedback
                return f"Recent gesture requested [{tag}], {status}."
        return ""

    def _loop(self) -> None:
        pose = None  # where the robot was last sent: head, antennas, body yaw
        while not self._stop.is_set():
            tick = time.monotonic()
            window = self._lesson
            try:
                if window is not None:
                    pose = self._lesson_tick(window, tick, pose)
                    self._stop.wait(max(0., 1 / RATE_HZ - (time.monotonic() - tick)))
                    continue
                want, ease = self._want(tick)
                if self.refined:
                    self._observe(tick)
                # Follow a face except during a recording, while dancing
                # along or while still (and while idle, if IDLE_FACES is off).
                # Letting go hands the head back wherever the face had it, so
                # the loop starts again from where the head really is.
                watching = (IDLE_FACES or self.state != LISTENING or self.ready) and not self._dancing
                if tick - self._lesson_end < .35 and self.idle:
                    watching = False
                if self._follow(want is not None and self._move is None and watching) or self._with_face(tick):
                    pose = None
                if want is None:
                    pose = None
                else:
                    if pose is None:  # starting, or back from being still
                        pose = self._where()
                    pose = self.step(pose, want, ease)
                    self.mini.set_target(head=pose[0], antennas=pose[1].tolist(), body_yaw=float(pose[2]))
            except Exception as e:  # motion is decoration: never let it take the app down
                if window is not None:
                    window.cancelled = True
                    log.warning("teaching motion unavailable")
                else:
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
        RMO the way the head went, unless it is idle. True if the face has
        been gone long enough that the daemon was told to let go of the head."""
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
            if self._turning and now >= self._voice_first_until:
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
            since, self._attend = self._attend, None
            expression = self._expression
            if expression and now >= expression.started + EXPRESSION_S:
                expression = self._expression = None
        if since is not None:
            self._to_voice(since, now)
        state = self.state
        if move is not None:
            head, antennas, yaw = move.evaluate(t)
            ease = min(MOVE_EASE, EASE + (MOVE_EASE - EASE) * t / BLEND_IN_S)
        elif state == STILL:
            return None, 0.0
        else:
            if state == LISTENING:
                self._still_ready(now)
                self._hear(now)
                state = READY if self.ready else IDLE
            ease = EASE
            if self._dancing:
                # In time to the beat, followed as closely as a recording; or listening for one.
                to_the_beat = self.dance.pose(now)
                (head, antennas, yaw), ease = (_finding(now), EASE) if to_the_beat is None else (to_the_beat, MOVE_EASE)
            elif now < self.notice_until and self.idle:
                head, antennas, yaw = POSES[state](now)
                antennas[0] += 0.22  # briefly lift one antenna, leaving the head and body alone
            elif expression and state != LOOKING:
                head, antennas, yaw = _expressive_pose(state, now, *expression.at(now))
            else:
                head, antennas, yaw = POSES[state](now)
        if self.gentle and (move is not None or self._dancing):
            # Shrink the local gesture around neutral before directional attention.
            # Keep the original timing and keep both antennas on their own side.
            head = linear_pose_interpolation(np.eye(4), head, .4)
            yaw *= .4
            if self.refined and move is not None:
                demo = demonstration(move, t)
                if demo is not None:
                    head, yaw = demo, 0.
                else:
                    head = accent(head, move, t)
            outward = np.array([-1., 1.])
            antennas = outward * np.clip(.18 + .4 * outward * antennas, .05, 1.3)
        # Ramp back to breathing only. Speech, stop and alarms keep priority.
        if now - self._lesson_end < .35 and self.idle:
            ease *= max(0., (now - self._lesson_end) / .35) ** 2
        self._turn(now)
        return (_turned(clear_of_lip(head), self._face), antennas, yaw + self._face), ease

    def _still_ready(self, now: float) -> None:
        """Drop to idle once the time for a line without the name is over,
        but not in the middle of a line that began in time."""
        with self._lock:
            if self.ready and self.hearing is not None and self.hearing():
                self._ready_until = max(self._ready_until, now + READY_GRACE_S)
            self.ready = now < self._ready_until

    @property
    def _dancing(self) -> bool:
        """RMO is dancing along to music, and listening: the dance shows."""
        return not self._restrained and self.dance is not None and self.dance.on and self.state == LISTENING

    @property
    def _turning(self) -> bool:
        """Listening, RMO turns toward faces and voices: when ready, not when idle."""
        return self.ready or IDLE_TURNS

    # -- facing a voice ------------------------------------------------------

    def _hear(self, now: float) -> None:
        """Note where the voice is, if the chip hears one."""
        if not self.face_voices or now < self._doa_at or now - self._state_at < DOA_SETTLE_S:
            return
        # RMO looking at a face is turned to that face, not to the voice; the direction is still noted.
        at_face = self._face_at is not None and now - self._face_at < FACE_FRESH_S
        self._doa_at = now + DOA_EVERY_S
        try:
            heard, why = self.mini.media.get_DoA(), "no answer"
        except Exception as e:  # a USB read can fail, as when two programs ask the chip at once
            heard, why = None, str(e)
        if heard is None:
            # Until 2026-12-09 one failed read switched this off until the app was started again: three
            # times in its first four days, for an hour or more each. The chip also gives no answer to
            # the first read after another program has used it. So it is asked again in a while.
            if not self._doa_failed:
                log.warning("can't read the voice's direction (%s): asking again every %.0fs", why, DOA_RETRY_S)
            self._doa_failed, self._doa_at = True, now + DOA_RETRY_S
            return
        if self._doa_failed:
            log.info("the voice's direction can be read again")
            self._doa_failed = False
        angle, speech = heard
        if not speech:
            return
        # The chip's angle is measured from where the head points now: where the daemon has it, which is
        # the turn this loop asked for only once the head has got there, and not while it follows a face.
        off = math.pi / 2 - angle
        head = np.asarray(self.mini.get_current_head_pose())
        there = math.atan2(head[1, 0], head[0, 0]) + off
        self._heard.append((now, off, there))
        # Nor does one that has just turned to the voice that said its name move again on a few readings.
        if at_face or not self._turning or now < self._voice_first_until:
            return
        self._voices.append(there)
        self._voice_at = now
        if len(self._voices) >= 3:
            there = max(-FACE_MAX, min(FACE_MAX, float(np.median(self._voices))))
            if abs(there - self._face_target) > FACE_DEADBAND:
                self._face_target = there

    def direction(self, start: float, end: float) -> tuple[float, int] | None:
        """Where the speech heard between `start` and `end` (time.monotonic())
        came from: degrees to the left of straight ahead of the robot's base
        (see `where_from`), and how many readings that is from. None without
        any. It can't tell front from back, nor two people within about 30
        degrees of each other when the head is on one of them (see the README)."""
        there = [(off, angle) for at, off, angle in list(self._heard) if start <= at <= end]
        return (math.degrees(where_from(there)), len(there)) if there else None

    def _to_voice(self, since: float, now: float) -> None:
        """Turn to where speech has come from since `since`, if the chip heard any."""
        there = self.direction(since, now)
        if there is not None:
            aim = max(-FACE_MAX, min(FACE_MAX, math.radians(there[0])))
            if abs(aim - self._face_target) > FACE_DEADBAND:  # already turned to it, near enough
                self._face_target = aim
            self._voices.clear()
            self._voice_at = now
            self._voice_first_until = now + VOICE_FIRST_S

    def _turn(self, now: float) -> None:
        if now - self._voice_at > FACE_HOME_S:
            self._face_target = 0.0
            self._voices.clear()
        step = FACE_SPEED / RATE_HZ
        self._face += max(-step, min(step, self._face_target - self._face))
