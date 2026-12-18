"""RMO's passing mood: what its own gestures leave behind for a few seconds.

Each gesture tag Claude picks for a line ([happy], [curious], ...) has an
energy and a warmth. The mood is a blend of the last few, and fades by itself
within a minute. The app hands it to motion.py, which shades the idle and
speaking poses with it for a few seconds, and brain.py tells Claude how its
last line felt, so the next one can carry a little of it.

It comes from RMO's own choices only: never from what a person said, sounded
or looked like. It is never saved.

On with RMO_EXPRESSION=1, in either profile. By itself it is this file's
`Mood` (the app makes one). In the household trial (social.py) the trial holds
the `Mood` and adds its own limits: none while it is restrained.
"""

import math
import os
import time

# Relative qualities of RMO's own optional gesture choices. Never input labels.
TONE = {
    "excited": (.95, .6), "happy": (.52, .72), "proud": (.36, .58),
    "love": (-.18, .95), "laugh": (.82, .63), "thanks": (.12, .65),
    "curious": (.44, .14), "think": (-.4, .03), "surprised": (.85, .02),
    "oops": (.25, -.42), "confused": (-.23, -.28), "sad": (-.68, -.6),
    "shy": (-.38, .28), "sleepy": (-.9, .12), "peekaboo": (.72, .38),
}
FADE_S = 14  # the mood falls to about a third in this long
GONE_S = 60  # and is gone after this long
FAINT = .12  # below this (energy and warmth together) Claude is told nothing


class Mood:
    """(energy, warmth), each from -1 to 1, fading from the last gesture on."""

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.clear()

    @classmethod
    def configured(cls) -> "Mood | None":
        return cls() if os.getenv("RMO_EXPRESSION") == "1" else None

    def clear(self) -> None:
        self._tone = (0., 0.)
        self._at = self.clock()

    def affect(self) -> tuple[float, float]:
        age = self.clock() - self._at
        scale = math.exp(-max(age, 0) / FADE_S) if age < GONE_S else 0
        return tuple(v * scale for v in self._tone)

    def feel(self, tag: str) -> None:
        """RMO chose this gesture for a line: mostly it, a little of what was left."""
        if tag in TONE:
            self._tone = tuple(.32 * old + .68 * new for old, new in zip(self.affect(), TONE[tag]))
            self._at = self.clock()

    def note(self) -> str:
        """For Claude, beside the next message. Empty once the mood is faint."""
        energy, warmth = self.affect()
        if abs(energy) + abs(warmth) <= FAINT:
            return ""
        pace = "lively" if energy > .15 else "unhurried" if energy < -.15 else "steady"
        tone = "warm" if warmth > .15 else "subdued" if warmth < -.15 else "neutral"
        return (f" Your last delivery still feels a little {pace} and {tone}."
                " Let that color phrasing and punctuation if it fits, or let it pass.")
