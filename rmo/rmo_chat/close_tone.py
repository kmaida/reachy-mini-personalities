"""A soft tone when RMO stops listening without its name.

After RMO speaks, a line needs no name for FOLLOW_UP_S (gate.py), and the
antennas are up for that long (motion.py). In a dim room nobody sees them
drop, so nobody could tell whether "And tomorrow?" would still be heard or
needed the name again. When that time runs out with no one having spoken, RMO
plays this tone once, as the antennas go down: two short notes, the second
lower, well under its voice.

  - Only when the time ran out by itself. Not when Claude judged a line
    wasn't for RMO, not after "not you", not for a nap: then the listening
    ended for a reason the room already knows.
  - Not while a guess at a riddle or a trivia answer is waited for. RMO says
    in words when that is over (app.py's DONE_WAITING).
  - Only into a room that stayed quiet. Any line heard in that time that RMO
    doesn't answer (a "hmm", a mumble) means no tone for it (app.py), and so
    does someone speaking as it runs out (the gate's `ran_out`): a tone
    right after someone's voice would be a remark of RMO's own.
  - Talking over it doesn't stop it or start anything: a line begun over the
    tone is an ordinary line, which needs RMO's name.

The tone is worked out here, the same every time: no clip and no model. It is
not one of the sounds Claude can ask for (sounds.py), and it gets no robot
effect, which would roughen two plain notes. LEVEL is how loud it is: the
owner heard it on the robot on 2026-12-18 and kept it as it is.
RMO_CLOSE_TONE=0 turns it off.
"""

from __future__ import annotations

import os

import numpy as np

from rmo_tts import SAMPLE_RATE

# E5, then C5 a major third under it. Each is (pitch, when it starts, how fast it dies away: the seconds
# it takes to fall to about a third). The first still rings as the second starts.
NOTES = ((659.26, 0.0, 0.07), (523.25, 0.12, 0.12))
SECONDS = 0.5
ATTACK_S = 0.012  # a soft start: no click, and no bell's knock either
OVERTONE = 0.15  # a little of the octave above, so the small speaker has more than one thin line to play
# The tone's loudest moment: about 12 dB under the peaks of RMO's voice and of its ding (0.30 and 0.32). By
# sounds.py's measure of loudness it comes to 0.019, about 8 dB under the voice's 0.05 (measured 2026-12-18).
LEVEL = 0.08


def make(rate: int = SAMPLE_RATE) -> np.ndarray:
    """The tone, ready to play at `rate`."""
    t = np.arange(int(SECONDS * rate)) / rate
    out = np.zeros(t.size)
    for hz, start, falls in NOTES:
        since = np.clip(t - start, 0.0, None)
        swell = 0.5 - 0.5 * np.cos(np.pi * np.clip(since / ATTACK_S, 0.0, 1.0))
        note = np.sin(2 * np.pi * hz * since) + OVERTONE * np.sin(4 * np.pi * hz * since)
        out += swell * np.exp(-since / falls) * note
    out[-int(0.03 * rate):] *= np.linspace(1.0, 0.0, int(0.03 * rate))  # the last of it, down to nothing
    return (out * (LEVEL / np.max(np.abs(out)))).astype(np.float32)


def load() -> np.ndarray | None:
    """The tone as the app plays it, or None when it is turned off."""
    return None if os.environ.get("RMO_CLOSE_TONE", "1") == "0" else make()
