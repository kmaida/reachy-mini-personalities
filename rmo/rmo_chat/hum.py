"""A "hmm" in RMO's own voice when Claude is slow to start on an answer.

A typical answer's first word comes 2.65 s after the person stops, and RMO
trembles its antennas meanwhile. But in about one turn in six Claude has
written nothing AFTER_S after it was asked (132 of 765 turns in the log,
2026-12-08 to 2026-12-14), and then the first word is typically another
1.2 s away: long enough that a quiet robot is taken for one that didn't
hear. So at AFTER_S RMO says "hmm", once, and the answer follows when it is
ready.

  - Only for a line with RMO's name in it. Without the name Claude may well
    decide the line wasn't for RMO, and of 295 times it decided that, 54 took
    over 2.2 s: RMO would have hummed at the family's own talk.
  - Never into someone's voice: not when RMO has been stopped, nor while
    someone has just begun to make a sound.
  - It doesn't hold the answer up. A clip is under a second, and the voice
    needs about 0.6 s to make the first sentence once Claude has written it
    (a median 0.63 s after AFTER_S), so the clip is nearly always over by
    then. A sentence that is ready sooner is queued behind it.
  - It is not part of the reply: Claude isn't told of it, and it isn't said
    again when RMO goes on after being stopped.

The clips are the .wav files in ../voice/hums, RMO's voice as the model made
it (make_hums.py made them and says how they were chosen). The robot effect
goes on as they are read, like any sentence. With several, the same one never
plays twice in a row. With none, RMO waits in silence as it did.
RMO_HUM_AFTER_S changes the wait; 0 turns the hum off.
"""

from __future__ import annotations

import logging
import os
import random
import threading
from pathlib import Path

import numpy as np

from effects import robotize
from rmo_tts import LEAD_IN_S, SAMPLE_RATE, first_sound

log = logging.getLogger("rmo.hum")

FOLDER = Path(__file__).resolve().parent.parent / "voice" / "hums"
AFTER_S = 2.0


def load(robot_fx: float, folder: Path = FOLDER) -> list[np.ndarray]:
    """Every clip in the folder, ready to play at SAMPLE_RATE: from just
    before its first sound, with the voice's robot effect."""
    import soundfile

    clips = []
    for path in sorted(folder.glob("*.wav")):
        try:
            audio, rate = soundfile.read(path, dtype="float32")
            if audio.ndim != 1 or rate != SAMPLE_RATE or audio.size == 0:
                raise ValueError(f"not one channel at {SAMPLE_RATE} Hz")
        except Exception as e:  # one bad file doesn't cost RMO the rest, or its start
            log.warning("couldn't read the hum %s (%s)", path.name, e)
            continue
        skip = max(0.0, first_sound(audio, SAMPLE_RATE) - LEAD_IN_S)
        clips.append(robotize(audio[int(skip * SAMPLE_RATE):], SAMPLE_RATE, robot_fx))
    return clips


class Hum:
    def __init__(self, clips: list[np.ndarray], after: float | None = None):
        self.clips = clips
        self.after = float(os.environ.get("RMO_HUM_AFTER_S", AFTER_S)) if after is None else after
        self._last: np.ndarray | None = None

    def __bool__(self) -> bool:
        return bool(self.clips) and self.after > 0

    def pick(self) -> np.ndarray:
        self._last = random.choice([c for c in self.clips if c is not self._last] or self.clips)
        return self._last

    def wait(self, mic, listener) -> "Wait":
        """Claude has just been asked: hum if it is still writing nothing
        `after` from now, unless the wait is called `off` first."""
        return Wait(self, mic, listener)


class Wait:
    """One wait for Claude's first sentence. `off()` when it has come, or the
    turn is over: after that nothing more is queued on the speaker."""

    def __init__(self, hum: Hum, mic, listener):
        self.hum, self.mic, self.listener = hum, mic, listener
        self.hummed = False
        self._over = False
        self._lock = threading.Lock()
        self._timer = threading.Timer(hum.after, self._hum)
        self._timer.daemon = True
        self._timer.start()

    def off(self) -> None:
        self._timer.cancel()
        with self._lock:  # a hum on its way to the speaker gets there first
            self._over = True

    def _hum(self) -> None:
        with self._lock:
            if self._over:
                return
            self._over = True
            if self.mic.stopped or self.mic.speaking or self.listener.talking:
                log.info("no hum after %.1fs without a word from Claude: %s", self.hum.after,
                         "RMO is making a sound already" if self.mic.speaking and not self.mic.stopped
                         else "someone is speaking")
                return
            clip = self.hum.pick()
            if self.mic.play(clip, SAMPLE_RATE) is not None:
                self.hummed = True
                log.info("hummed (%.2fs): nothing from Claude %.1fs after it was asked",
                         clip.size / SAMPLE_RATE, self.hum.after)
