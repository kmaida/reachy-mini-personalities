"""Hear turns: wait for speech, follow it to the end, turn it into text.

A listener thread reads the robot's mic the whole time and runs Silero VAD on
it. Speech starts a turn after a few voiced frames in a row and ends it after
END_SILENCE_S of quiet; finished turns wait on a queue for the app. Text comes
from Whisper (large-v3-turbo) on MLX, the same model Mystery Night uses.

Speech-to-text gets a head start. After EARLY_S of quiet the listener hands
over what it has so far (a draft), and the app's thread, which is only waiting,
writes it down. If nothing but quiet follows, the turn ends with its words
ready; any sound after the draft and it is thrown away, and the turn is
written down when it ends, as before. A draft's words go nowhere and are never
logged: the gate still sees only finished turns. A draft the app gets to late
(it was talking) isn't written down, so that it can't hold up the turn itself,
and no drafts are made during a nap (`head_start`), where nothing is waiting
for the words.

RMO's name is listened for as a line begins. OPENING_S into a turn that is
still being said, the listener hands over what it has (an opening), and the
app's thread writes it down, as it does a draft. If RMO's name is in it,
`on_name` is told, and the app has RMO look up and turn to the speaker while
they are still talking. That is all an opening does: its words go nowhere and
are never logged, and the gate still decides by the finished turn.

While RMO is talking, the same thread listens for someone talking over it. The
robot's mic chip cancels RMO's own voice well enough that Silero never took it
for speech (measured 2026-12-06: longest run of voiced frames 64 ms, and none
for a knock, a clap or a cough), so BARGE_IN_S of speech in a row means a
person. Then the listener clears the speaker at once and goes on recording:
what the person says is the next turn, and the app decides by its words
whether RMO was interrupted or goes on (a thinking sound: see app.py).
"""

from __future__ import annotations

import logging
import queue
import re
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from audio import resample

from .gate import has_name
from .robot_audio import RobotAudio
from .words import Words

log = logging.getLogger("rmo.listen")

WHISPER_MODEL = "mlx-community/whisper-large-v3-turbo"
# Whisper is told these words may come up, so it spells RMO's name the same way
# more often (gate.py looks for it). With 16 Mac voices it wrote "Armo" exactly
# in 121 of 128 clips with this hint and 91 without; "Reachy" in 90 and 0.
# The family's own words (words.py) go in front of it, read fresh for each line.
NAME_HINT = "Armo, Reachy, Reachy Mini."
RATE = 16000
FRAME = 512  # Silero's frame at 16 kHz: 32 ms
FRAME_S = FRAME / RATE

SPEECH_PROB = 0.5  # a frame above this is voiced
QUIET_PROB = 0.35  # a frame below this counts toward the end-of-turn silence
START_FRAMES = 3  # ~0.1 s of voiced frames in a row starts a turn
BARGE_IN_S = 0.32  # voiced this long in a row, while RMO talks, interrupts it
END_SILENCE_S = 0.7  # quiet this long ends the turn
EARLY_S = 0.3  # quiet this long in a row, and speech-to-text starts on what there is so far
# A draft the app takes up later than this after it was made isn't written
# down: the turn may end before that is done, and would wait for it.
DRAFT_FRESH_S = 0.2
MIN_SPEECH_S = 0.3  # less voiced audio than this is a cough or a bump: ignored
MAX_TURN_S = 30.0
PRE_ROLL_S = 0.3  # audio kept from just before speech started
# Kept from before an interruption was sure: the chip mutes a person's first
# words while RMO is still talking, so the run that stops RMO starts late.
BARGE_IN_PRE_ROLL_S = 1.0

BARGE_IN_FRAMES = round(BARGE_IN_S / FRAME_S)
NEAR_MISS_FRAMES = 4  # a run this long while RMO talks is logged, to judge BARGE_IN_S by
PRE_ROLL_FRAMES = round(PRE_ROLL_S / FRAME_S)
EARLY_FRAMES = round(EARLY_S / FRAME_S)
# This much of a turn is its opening: the 0.3 s of quiet kept from before it,
# and the first 1.3 s of speech. With 12 Mac voices saying 5 lines that start
# with the name and 5 without it (2026-12-09, straight from file, 0.4 s of quiet
# and 1.2 s of speech), the name was caught in 60 of 60 and wrongly in none, in
# 0.28 s; with 0.9 s of speech it was caught in 47, and Whisper once took 5.9 s
# over a word cut in half.
OPENING_S = 1.6
OPENING_FRAMES = round(OPENING_S / FRAME_S)

# Whisper writes these on near-silence. Only dropped when Whisper itself also
# thinks there was no speech.
NO_SPEECH_PROB = 0.6


@dataclass(eq=False)
class Draft:
    """A turn so far, EARLY_S into what may be the quiet that ends it."""

    audio: np.ndarray
    at: float  # time.monotonic() when it was made


@dataclass
class Opening:
    """The start of a turn that is still being said."""

    audio: np.ndarray
    at: float  # time.monotonic() when it was made

    @property
    def started(self) -> float:
        """Roughly when the person began speaking (time.monotonic())."""
        return self.at - self.audio.size / RATE


@dataclass
class Turn:
    audio: np.ndarray  # mono float32, 16 kHz
    speech_end: float  # time.monotonic() of the last voiced frame
    voiced_s: float
    interrupted: bool  # it cut RMO off
    draft: Draft | None = None  # the turn as it was EARLY_S into the closing quiet, if only quiet followed
    text: str | None = None  # its words, once written down (`Listener.words`)

    @property
    def started(self) -> float:
        """Roughly when the person began speaking (time.monotonic())."""
        return self.speech_end + END_SILENCE_S - self.audio.size / RATE


def hint(words: str) -> str:
    """What Whisper is told may come up: the family's words, then RMO's name."""
    return f"{words}. {NAME_HINT}" if words else NAME_HINT


# Handed speech too faint to make out (people in the next room), Whisper
# sometimes writes its hint back instead: "Armo, Reachy Mini.", "Armo, Armo,
# Armo.", "Armo, Reachy, Reachy, Reachy...". On 2026-12-08 the log had about 25
# of these; RMO answered 22 ("Hi, Armo is here! What do you need?"), and each
# answer let whatever was said next in without the name. Faint, muffled Mac
# voices saying lines without the name gave 12 such lines in 288 with the hint
# and none without it (see the README). So a line that looks like the hint is
# written down again without one, and that is what counts.
_HINT_START = re.compile(r"\barmo\W+reachy\b", re.I)  # two of RMO's names in a row: nobody calls it that


def looks_like_hint(text: str, told: str) -> bool:
    """The line could be Whisper writing its hint back: it has no word that
    isn't in the hint (so "Armo?" by itself is one), or it has the hint's own
    "Armo, Reachy"."""
    words = set(re.findall(r"[a-z]+", text.lower()))
    return bool(words) and (words <= set(re.findall(r"[a-z]+", told.lower())) or bool(_HINT_START.search(text)))


class Listener:
    def __init__(self, words: Words | None = None) -> None:
        import torch
        from silero_vad import load_silero_vad

        torch.set_num_threads(1)
        self._torch = torch
        self.family_words = words or Words()  # (`words` is what was said in a turn)
        self.vad = load_silero_vad()
        self._turns: queue.Queue[Turn | Draft | Opening | None] = queue.Queue()
        self.hearing = False  # someone is in the middle of saying something
        self.dead = False  # the listener thread stopped

    def warm_up(self) -> None:
        """Load Whisper's weights and compile, so the first turn isn't slow."""
        self.transcribe(np.zeros(RATE, dtype=np.float32))

    # -- turns -------------------------------------------------------------

    def start(self, mic: RobotAudio, stop: threading.Event) -> None:
        threading.Thread(target=self._run, args=(mic, stop), name="rmo-listen", daemon=True).start()

    # Whether drafts are made. The app turns this off for a nap: every line is
    # still written down when it ends (one of them is the wake phrase), and
    # nothing is gained by starting sooner.
    head_start = True
    # Told when a line begins with RMO's name, with when the person began
    # (time.monotonic()). Without it no openings are made, nor while
    # `wants_name` says no: RMO is ready for a line without its name anyway.
    on_name: Callable[[float], None] | None = None
    wants_name: Callable[[], bool] | None = None
    # A draft this thread wrote down while waiting: (the draft, its words, how long it took).
    _ahead: tuple[Draft, str, float] | None = None

    def next_turn(self, stop: threading.Event, or_when: Callable[[], bool] | None = None,
                  until: float | None = None) -> Turn | None:
        """Block until someone has said something and stopped. None if `stop`
        was set first, or the listener thread died (`dead`), or `or_when()`
        turned true in a moment when nobody was speaking: the app has
        something to say by itself (a timer). None too once it is `until`
        (time.monotonic()) and no turn has ended: the app, stopped by
        someone's voice, waits only so long to learn what they said. A draft
        that arrives meanwhile is written down here, on the caller's thread,
        for `words`."""
        while not stop.is_set():
            try:
                item = self._turns.get(timeout=0.2 if until is None else min(0.2, max(0.0, until - time.monotonic())))
            except queue.Empty:
                # `dead`: the listener's own notice of that may have been taken by an earlier wait.
                if self.dead or (until is not None and time.monotonic() >= until):
                    break
                if or_when is not None and not self.busy and or_when():
                    break
                continue
            if item is None:
                break  # the listener stopped
            if not isinstance(item, (Draft, Opening)):
                return item
            # Written down only if it is still the turn as it stands (nothing
            # newer is waiting) and there is time to do it before the turn ends.
            t0 = time.monotonic()
            if not self._turns.empty() or t0 - item.at > DRAFT_FRESH_S:
                continue
            if isinstance(item, Draft):
                self._ahead = (item, self.transcribe(item.audio), time.monotonic() - t0)
            elif self.on_name is not None and has_name(self.transcribe(item.audio)):
                log.info("heard RMO's name as a line began (%.2fs to check)", time.monotonic() - t0)
                self.on_name(item.started)
        self._ahead = None  # no turn is coming for whatever was written down: its words aren't kept
        return None

    def words(self, turn: Turn) -> str:
        """What was said in a turn: already written down if its draft held to
        the end, otherwise written down now, once."""
        ahead, self._ahead = self._ahead, None
        if turn.text is None:
            if ahead is not None and turn.draft is ahead[0]:
                log.info("speech-to-text was done during the quiet wait (%.2fs)", ahead[2])
                turn.text = ahead[1]
            else:
                turn.text = self.transcribe(turn.audio)
        return turn.text

    @property
    def busy(self) -> bool:
        """Someone is speaking, or what they said is waiting for the app."""
        return self.hearing or not self._turns.empty()

    def _run(self, mic: RobotAudio, stop: threading.Event) -> None:
        try:
            self._listen(mic, stop)
        except Exception:
            log.exception("the listener stopped")
        self.dead = True
        self._turns.put(None)  # the app ends rather than go on deaf

    def _listen(self, mic: RobotAudio, stop: threading.Event) -> None:
        pre = deque(maxlen=BARGE_IN_FRAMES + round(BARGE_IN_PRE_ROLL_S / FRAME_S))
        frames: list[np.ndarray] = []
        pending = np.zeros(0, dtype=np.float32)
        run = 0  # voiced frames in a row
        started = interrupted = opened = False
        voiced = quiet = 0
        calm = 0  # quiet frames in a row
        draft: Draft | None = None
        last_voiced = 0.0
        while not stop.is_set():
            chunk = mic.read()
            if chunk is None:
                time.sleep(0.005)
                continue
            pending = np.concatenate([pending, resample(chunk, mic.in_rate, RATE)])
            while pending.size >= FRAME:
                frame, pending = pending[:FRAME], pending[FRAME:]
                p = float(self.vad(self._torch.from_numpy(frame), RATE).item())
                now = time.monotonic()
                if p < SPEECH_PROB and run >= NEAR_MISS_FRAMES and mic.echoing:
                    log.info("speech-like sound for %.2fs while RMO talked: %s", run * FRAME_S,
                             "not stopped, it was saying a timer" if mic.hold else "not enough to stop")
                run = run + 1 if p >= SPEECH_PROB else 0
                # While RMO's voice is in the air, only a longer run counts, and
                # it stops RMO first. A timer coming due is the exception:
                # mic.stop() leaves that line alone, it is said to the end, and
                # nothing said over it starts a turn.
                talking = mic.echoing
                if talking and run >= BARGE_IN_FRAMES and mic.stop():
                    log.info("someone spoke over RMO: stopped talking")
                    interrupted, talking = True, False
                if not started:
                    pre.append(frame)
                    if run >= START_FRAMES and not talking:
                        started, voiced, quiet, last_voiced = True, run, 0, now
                        calm, draft, opened = 0, None, False
                        self.hearing = True
                        frames = list(pre) if interrupted else list(pre)[-(run + PRE_ROLL_FRAMES):]
                    continue
                frames.append(frame)
                if p >= SPEECH_PROB:
                    voiced += 1
                    quiet = 0
                    last_voiced = now
                elif p < QUIET_PROB:
                    quiet += 1
                # A draft stands only while every frame after it is quiet.
                calm = calm + 1 if p < QUIET_PROB else 0
                # An opening, once per turn, and not in a pause: that may be the line's
                # end, with a draft on its way that mustn't wait behind this. Not for a
                # line said over RMO, which RMO is turned to already, nor during a nap.
                if (not opened and calm == 0 and len(frames) >= OPENING_FRAMES and not interrupted
                        and self.head_start and self.on_name is not None):
                    opened = True
                    if self.wants_name is None or self.wants_name():
                        self._turns.put(Opening(np.concatenate(frames), now))
                if calm == 0:
                    draft = None
                elif self.head_start and calm == EARLY_FRAMES and voiced * FRAME_S >= MIN_SPEECH_S:
                    draft = Draft(np.concatenate(frames), now)
                    self._turns.put(draft)
                if quiet * FRAME_S >= END_SILENCE_S or len(frames) * FRAME_S >= MAX_TURN_S:
                    if voiced * FRAME_S >= MIN_SPEECH_S:
                        self._turns.put(Turn(np.concatenate(frames), last_voiced, voiced * FRAME_S, interrupted,
                                             draft))
                    else:
                        log.debug("ignored %.2fs of sound", voiced * FRAME_S)
                    self.vad.reset_states()
                    started = interrupted = self.hearing = False
                    run, frames = 0, []
                    pre.clear()

    # -- speech to text ----------------------------------------------------

    def transcribe(self, audio: np.ndarray) -> str:
        """What was said, with the hint's help; without it when the line
        looks like the hint itself (see `looks_like_hint`)."""
        told = hint(self.family_words.hint())
        text = self._write_down(audio, told)
        if looks_like_hint(text, told):
            log.info("a line looked like Whisper's own hint: written down again without the hint")
            text = self._write_down(audio, None)
        return text

    @staticmethod
    def _write_down(audio: np.ndarray, told: str | None) -> str:
        import mlx_whisper

        out = mlx_whisper.transcribe(
            audio,
            path_or_hf_repo=WHISPER_MODEL,
            language="en",
            condition_on_previous_text=False,
            initial_prompt=told,
        )
        kept = [s["text"] for s in out.get("segments", []) if s.get("no_speech_prob", 0) < NO_SPEECH_PROB]
        return " ".join(t.strip() for t in kept).strip()
