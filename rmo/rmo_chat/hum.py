"""What RMO says while people wait for it: a "hmm" when Claude is slow to
start on an answer, and one short line when the silence runs long.

A typical answer's first word comes 2.5 s after the room goes quiet, and RMO
trembles its antennas meanwhile. A robot that stays silent much longer is
taken for one that didn't hear. Three things make a wait long: the line is
slow to write down, Claude is slow to start (it sometimes thinks first), or
the voice has to make a short first sentence again. At most one of the two
cues plays in a turn.

The "hmm". In about one turn in six Claude has written nothing AFTER_S after
it was asked (132 of 765 turns in the log, 2026-12-08 to 2026-12-14), and
then the first word is typically another 1.2 s away. So at AFTER_S RMO says
"hmm", once.

  - Only for a line with RMO's name in it. Without the name Claude may well
    decide the line wasn't for RMO, and of 295 times it decided that, 54 took
    over 2.2 s: RMO would have hummed at the family's own talk.

The waiting line. LONG_S after the room went quiet (the person had stopped,
and so had RMO's own voice, if they spoke over it) with no sound from RMO
and no "hmm" in this turn, RMO says one short line ("Just a second!"). The
"hmm" can't cover two of the three waits: its clock starts when Claude is
asked and ends when Claude's first line comes.

  - For a line with RMO's name: whichever part is slow. A line that was
    slow to write down gets it as soon as it is accepted, and no "hmm".
  - For a line without the name: only once Claude's first sentence is with
    the voice, which is when the app knows the line was for RMO. While
    Claude is still deciding there is no cue: in the logs to 2026-12-18 that
    state held five lines that got an answer and five that RMO stayed quiet
    for, and nothing on the Mac tells them apart. The log says each time it
    happens, so that it can be counted.
  - Not when the answer is about to be heard: a sentence the voice has had
    for less than GRACE_S gets that long first.

Both:

  - Never into someone's voice: not when RMO has been stopped, nor while
    someone has just begun to make a sound. (The waiting line tries once
    more RETRY_S later; a "hmm" that late would be on top of the answer.)
  - Never inside RMO's own sentence. A sentence goes to the speaker in
    pieces, so the wait is called `off` before the first piece is queued,
    under the lock a cue is played under.
  - Not part of the reply: Claude isn't told, and a cue isn't said again
    when RMO goes on after being stopped.

The clips are the .wav files in ../voice/hums and ../voice/waits, RMO's voice
as the model made it (make_hums.py and make_waits.py made them and say how
they were chosen). The robot effect goes on as they are read, like any
sentence. With several, the same one never plays twice in a row. With none
of a kind, that cue isn't played. RMO_HUM_AFTER_S and RMO_WAIT_AFTER_S change
the two waits; 0 turns that cue off.
"""

from __future__ import annotations

import logging
import os
import random
import threading
import time
from pathlib import Path

import numpy as np

from effects import robotize
from rmo_tts import LEAD_IN_S, SAMPLE_RATE, first_sound

log = logging.getLogger("rmo.hum")

FOLDER = Path(__file__).resolve().parent.parent / "voice" / "hums"
WAITS = FOLDER.parent / "waits"
AFTER_S = 2.0
# The waiting line: this long after the room went quiet. Of 426 answered turns in the logs to 2026-12-18 the
# first word came later than this in 11%, and later than 5 s in 5%.
LONG_S = 4.0
GRACE_S = 1.0  # a sentence the voice has had for less than this is about to be heard
RETRY_S = 0.5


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
    def __init__(self, clips: list[np.ndarray], after: float | None = None,
                 lines: list[np.ndarray] | None = None, long: float | None = None):
        self.clips = clips
        self.lines = lines or []
        self.after = float(os.environ.get("RMO_HUM_AFTER_S", AFTER_S)) if after is None else after
        self.long = float(os.environ.get("RMO_WAIT_AFTER_S", LONG_S)) if long is None else long
        self._last: dict[int, np.ndarray] = {}

    @property
    def hums(self) -> bool:
        return bool(self.clips) and self.after > 0

    @property
    def waits(self) -> bool:
        return bool(self.lines) and self.long > 0

    def __bool__(self) -> bool:
        return self.hums or self.waits

    def pick(self, among: list[np.ndarray] | None = None) -> np.ndarray:
        """A clip, never the one of its kind that played last."""
        among = self.clips if among is None else among
        last = self._last.get(id(among))
        self._last[id(among)] = random.choice([c for c in among if c is not last] or among)
        return self._last[id(among)]

    def wait(self, mic, listener, named: bool = True, waited: float = 0.0) -> "Wait":
        """A line has just been accepted, `waited` seconds after the room
        went quiet, and Claude is about to be asked. `named`: it had RMO's
        name in it."""
        return Wait(self, mic, listener, named, waited)


class Wait:
    """One turn's wait for RMO's first sound. The app says how far along the
    answer is: `began()` when Claude's first line has come, `voicing()` when
    a line with words goes to the voice, and `off()` before the first piece
    of sound is queued, or when the turn is over. After `off()` nothing more
    is queued on the speaker."""

    def __init__(self, hum: Hum, mic, listener, named: bool = True, waited: float = 0.0):
        self.hum, self.mic, self.listener, self.named = hum, mic, listener, named
        self.hummed = False
        self.said: float | None = None  # how long the room had been quiet when the waiting line played
        self._waited, self._t0 = waited, time.monotonic()
        self._over = self._cued = self._begun = self._voiced = False
        self._lock = threading.Lock()
        self._timers: dict[str, threading.Timer] = {}
        late = hum.long - waited  # until the waiting line is due
        if not named:
            if hum.long > 0:
                self._in(late, "undecided", self._undecided)
        elif hum.waits and late <= 0:
            self._line()  # slow to write down: said at once, and then no "hmm"
        else:
            if hum.hums:
                self._in(hum.after, "hum", self._hum)
            if hum.waits:
                self._in(late, "line", self._line)

    def _in(self, seconds: float, name: str, what) -> None:
        if name in self._timers:
            self._timers[name].cancel()
        self._timers[name] = timer = threading.Timer(max(0.0, seconds), what)
        timer.daemon = True
        timer.start()

    def _quiet(self) -> float:
        return self._waited + time.monotonic() - self._t0

    def began(self) -> None:
        """Claude's first line has come: it is no longer slow to start."""
        with self._lock:  # a hum on its way to the speaker gets there first
            self._begun = True
            if "hum" in self._timers:
                self._timers["hum"].cancel()

    def voicing(self) -> None:
        """A line with words is going to the voice, so the line RMO heard
        was for it, and the answer may be a moment away."""
        with self._lock:
            if self._over or self._voiced:
                return
            self._voiced = True
            if "undecided" in self._timers:
                self._timers["undecided"].cancel()
            if self.hum.waits and not self._cued:
                self._in(max(self.hum.long - self._quiet(), GRACE_S), "line", self._line)

    def off(self) -> None:
        with self._lock:  # a cue on its way to the speaker gets there first
            self._over = True
            for timer in self._timers.values():
                timer.cancel()

    def _hum(self) -> None:
        with self._lock:
            if self._over or self._cued or self._begun:
                return
            if self.mic.stopped or self.mic.speaking or self.listener.talking:
                log.info("no hum after %.1fs without a word from Claude: %s", self.hum.after,
                         "RMO is making a sound already" if self.mic.speaking and not self.mic.stopped
                         else "someone is speaking")
                return
            clip = self.hum.pick()
            if self.mic.play(clip, SAMPLE_RATE) is not None:
                self.hummed = self._cued = True
                log.info("hummed (%.2fs): nothing from Claude %.1fs after it was asked",
                         clip.size / SAMPLE_RATE, self.hum.after)

    def _line(self, again: bool = True) -> None:
        with self._lock:
            if self._over or self._cued:
                return
            if self.mic.stopped or self.mic.speaking:
                return  # stopped by someone, or making a sound already
            if self.listener.talking:
                if again:
                    self._in(RETRY_S, "line", lambda: self._line(again=False))
                else:
                    log.info("no waiting line after %.1fs of quiet: someone is speaking", self._quiet())
                return
            clip = self.hum.pick(self.hum.lines)
            if self.mic.play(clip, SAMPLE_RATE) is not None:
                self._cued, self.said = True, self._quiet()
                log.info("said a waiting line (%.2fs) after %.1fs of quiet: %s", clip.size / SAMPLE_RATE, self.said,
                         "the voice is still making the first sentence" if self._voiced
                         else "nothing from Claude yet")

    def _undecided(self) -> None:
        with self._lock:
            if not (self._over or self._voiced or self.mic.stopped):
                log.info("a line without RMO's name: nothing from Claude %.1fs after the room went quiet, and no cue"
                         " (it may not be for RMO)", self._quiet())
