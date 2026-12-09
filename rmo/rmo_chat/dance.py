"""Dancing along: RMO moves in time to music playing in the room.

A reply starts it with the tag [dance along] (moves.py), and from then on
this is how RMO listens: beat.py finds the beat in what the mic hears, and
while RMO has it, the body's loop (motion.py) asks here for its pose instead
of breathing. RMO still stops to think and to talk, and goes back to dancing.

It ends when someone says "Armo, stop dancing" (gate.py), when a reply has
[stop dancing], when RMO naps, or by itself (`news`): no beat was found in
FIND_S, or the beat has been lost for GONE_S. The app then says so aloud, so
that nobody takes a robot that stopped moving for one that crashed.

The moves are made here, from the beat count, not played from recordings: a
recording has its own tempo. Each is a few lines of arithmetic on the count,
so the head is at its lowest exactly on the beat whatever the tempo. A step
lasts EIGHT pulses, and the steps follow each other in a fixed, mixed order.

A pulse is one nod. It is the beat, unless the beat is fast (over FAST_BPM):
then RMO nods on every other one, which is easier on its neck and reads as
dancing just the same. Those are the even counts, which beat.py gives to the
stronger of every two beats: a slow song found at double its tempo is danced
on its real beats, not between them.

Every part is asked for ahead of the beat count's own time, or each nod
would land after the beat. Three things make it late:

    the body  the loop eases toward what it is asked, and the motors follow
              that. Measured on the robot on 2026-12-09, dancing these steps
              to a made-up beat at 80, 110 and 130 nods a minute: the head was
              where it was asked 0.19 to 0.23 seconds later (HEAD_S), the
              antennas 0.11 (ANTENNA_S). So each is asked for by its own lead
    the size  the head also made only 55 to 70% of a nod of nine degrees (it
              is heavy, and a nod is quick), so the nods here are written a
              third bigger than they should look
    the mic   sound reaches the app after it was made (MIC_S). The SDK's
              audio pipeline reports a delay of 144 ms at every start (in the
              log: "Audio pipeline latency"), and its mic sink keeps time with
              the pipeline's clock, so it hands each chunk over that long
              after the mic caught it. That is read from the SDK, not
              measured: a session can't use the mic

Set RMO_DANCE_EARLIER_S in personalities/.env to move everything: 0.05 if
RMO nods a little late to the eye, -0.05 if it is early.
"""

from __future__ import annotations

import logging
import math
import os
import time

import numpy as np
from reachy_mini.utils import create_head_pose

from .beat import Beat

log = logging.getLogger("rmo.dance")

MIC_S, HEAD_S, ANTENNA_S = 0.14, 0.20, 0.11
EARLIER_S = float(os.environ.get("RMO_DANCE_EARLIER_S", "0"))
HEAD_LEAD_S, ANTENNA_LEAD_S = MIC_S + HEAD_S + EARLIER_S, MIC_S + ANTENNA_S + EARLIER_S
FIND_S = 30.0  # asked to dance, RMO listens this long for a beat before it gives up
GONE_S = 8.0  # a beat lost this long is a song that ended
FAST_BPM = 130.0
EIGHT = 8  # pulses a step lasts
BLEND = 0.5  # the last half pulse of a step turns into the next one
# A nod is this much smaller when the pulses come faster than two a second,
# so the head never has to move faster than it safely can (motion.py's top speed).
FULL_SIZE_S = 0.5

NO_BEAT, OVER = "no beat", "over"
LINES = {
    NO_BEAT: "Hmm, Armo can't hear a beat. Turn the music up a little, and ask me to dance again!",
    OVER: "The music stopped, so Armo stops dancing too. That was fun!",
}
STOPPED = "Okay, Armo stops dancing. That was fun!"

TAU = 2 * math.pi


def _hit(p: float) -> float:
    """1 on each whole number, 0 halfway to the next: sharper than a sine,
    so a move lands on the beat instead of floating through it."""
    return ((1 + math.cos(TAU * p)) / 2) ** 2


def _swing(p: float, every: float) -> float:
    """From 1 to -1 and back every `every` pulses, at 1 on a pulse."""
    return math.cos(TAU * p / every)


# A step: the pulse count in, a shape out. A shape is the head's nod, tilt to
# its right and turn to its left in degrees, its shift to the left and up in
# mm, and how far the left and the right antenna lean out, in radians.

def _bob(p: float) -> tuple:
    """Nod on every pulse, dip with it, antennas flicking out."""
    hit = _hit(p)
    return 13 * hit - 3, 0.0, 0.0, 0.0, -4 * hit, 0.25 + 0.45 * hit, 0.25 + 0.45 * hit


def _sway(p: float) -> tuple:
    """Lean to one side on a pulse and the other on the next, antennas with it."""
    side = _swing(p, 2)
    return 6 * _hit(p), -8 * side, 0.0, 7 * side, 0.0, 0.3 + 0.3 * side, 0.3 - 0.3 * side


def _look(p: float) -> tuple:
    """Turn from one side to the other over four pulses, nodding on each."""
    hit = _hit(p)
    return 10 * hit - 2, 0.0, 18 * _swing(p, 4), 0.0, -2 * hit, 0.2 + 0.4 * _hit(p / 2), 0.2 + 0.4 * _hit(p / 2)


def _bounce(p: float) -> tuple:
    """Drop on every pulse, one antenna out on a pulse and the other on the next."""
    hit = _hit(p)
    return 5 * hit, 0.0, 6 * _swing(p, 2), 0.0, 2 - 6 * hit, 0.15 + 0.6 * _hit(p / 2), 0.15 + 0.6 * _hit(p / 2 + 0.5)


STEPS = (_bob, _sway, _bob, _look, _bounce, _sway, _look, _bounce)


def shape(p: float, size: float = 1.0) -> np.ndarray:
    """The dance at pulse count `p`: the step it is in, turning into the
    next over that step's last half pulse. `size` scales everything but the
    antennas, which are light and quick."""
    step, into = divmod(p, EIGHT)
    now = np.array(STEPS[int(step) % len(STEPS)](p))
    if into > EIGHT - BLEND:
        k = (into - (EIGHT - BLEND)) / BLEND
        k = k * k * (3 - 2 * k)
        now = (1 - k) * now + k * np.array(STEPS[(int(step) + 1) % len(STEPS)](p))
    now[:5] *= size
    return now


def pose_of(a_shape: np.ndarray):
    """A shape as the body's loop wants it: head pose, antennas, body yaw."""
    nod, tilt, turn, left, up, out_left, out_right = a_shape
    head = create_head_pose(y=left, z=up, roll=tilt, pitch=nod, yaw=turn, mm=True)
    return head, np.array([-out_left, out_right]), 0.0


class DanceAlong:
    """Whether RMO is dancing along, and its pose while it is. Times are
    time.monotonic()."""

    def __init__(self, beat: Beat | None = None, head_lead_s: float = HEAD_LEAD_S,
                 antenna_lead_s: float = ANTENNA_LEAD_S):
        self.beat = beat or Beat()
        self.head_lead_s, self.antenna_lead_s = head_lead_s, antenna_lead_s
        self.on = False
        self._since = 0.0
        self._found: float | None = None  # the beat RMO's pulse was last chosen for (`Beat.found_at`)
        self._per_beat = 1.0  # pulses to a beat

    def start(self) -> None:
        if self.on:
            return
        self.beat.start()  # first: the body's loop asks for a pose as soon as the dance is on
        self.on, self._since, self._found = True, time.monotonic(), None
        log.info("dancing along: listening for a beat")

    def stop(self) -> None:
        if not self.on:
            return
        self.on = False
        self.beat.stop()
        log.info("no longer dancing along")

    def heard(self, chunk: np.ndarray, now: float, echoing: bool = False) -> None:
        """The mic's next chunk, from the listener: see `Beat.heard`."""
        self.beat.heard(chunk, now, echoing)

    def pose(self, now: float):
        """Where the body should be at `now`: head pose, antennas, body yaw.
        None while RMO has no beat to dance to."""
        beat = self.beat
        if not self.on or not beat.locked:
            return None
        head_at, antennas_at = beat.at(now + self.head_lead_s), beat.at(now + self.antenna_lead_s)
        if head_at is None or antennas_at is None:
            return None
        if beat.found_at != self._found:  # a new beat: how many nods to it?
            self._found = beat.found_at
            self._per_beat = 0.5 if beat.bpm > FAST_BPM else 1.0
            log.info("dancing at %.0f nods a minute (the beat is %.0f)", beat.bpm * self._per_beat, beat.bpm)
        size = min(1.0, beat.period / self._per_beat / FULL_SIZE_S)
        # The head from a little further ahead than the antennas: it takes longer to get there.
        return pose_of(np.concatenate([shape(head_at * self._per_beat, size)[:5],
                                       shape(antennas_at * self._per_beat, size)[5:]]))

    def news(self, now: float) -> str | None:
        """Why the dance is over by itself, if it is: NO_BEAT (none was found
        in FIND_S) or OVER (the beat has been lost for GONE_S). The app says
        the line for it and calls `stop`. Time RMO spent talking doesn't
        count toward either: it can't listen for a beat over its own voice."""
        if not self.on:
            return None
        beat = self.beat
        if beat.found_at is None:
            return NO_BEAT if now - self._since - beat.deaf_s > FIND_S else None
        return OVER if not beat.locked and beat.lost_at is not None and now - beat.lost_at > GONE_S else None
