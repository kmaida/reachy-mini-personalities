"""Hear turns: wait for speech, follow it to the end, turn it into text.

A listener thread reads the robot's mic the whole time and runs Silero VAD on
it. Speech starts a turn after a few voiced frames in a row and normally ends it
after END_SILENCE_S of quiet. Finished turns wait on a queue for the app. Text comes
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

A line that sounds unfinished gets longer to go on. People stop to think in the
middle of a sentence, for longer than END_SILENCE_S. So when a draft's words
end the way Whisper ends a sentence that was cut short ("..." or no closing
mark: `unfinished`), the turn ends only after UNFINISHED_SILENCE_S of quiet,
and what the person says in that time is the same line. A draft that is still
being written down at END_SILENCE_S is waited for, which costs nothing: the
turn's words would be waited for anyway. With no draft (the app was talking, a
nap) a turn ends as it always did.

A long line gets longer too. Someone telling RMO something stops to think
between sentences as well as inside one, and carries on. So a line
with LONG_SPEECH_S of speech in it so far ends after LONG_SILENCE_S of quiet,
unless its words so far are a question. Shorter lines, and every question,
end as before.

RMO's name is listened for as a line begins. OPENING_S into a turn that is
still being said, the listener hands over what it has (an opening), and the
app's thread writes it down, as it does a draft. If RMO's name is in it,
`on_name` is told, and the app has RMO look up and turn to the speaker while
they are still talking. An opening's words go nowhere and are never logged,
and the gate still decides by the finished turn, with one exception: a turn
written down without the name, though its opening had it, is sent if the name
is in the opening again when that is written down without the hint
(`name_began`). RMO looked up at that line; it shouldn't then drop it.

The name alone, and then a pause, is someone about to ask. As soon as a draft
is nothing but the name, `on_name` is told, and the line is kept open like any
unfinished one, so that what they ask is the same line.

While RMO is talking, the same thread listens for someone talking over it. The
robot's mic chip cancels RMO's own voice well enough that Silero never took it
for speech (measured 2026-12-06: longest run of voiced frames 64 ms, and none
for a knock, a clap or a cough), so BARGE_IN_S of speech in a row means a
person. Then the listener clears the speaker at once and goes on recording:
what the person says is the next turn, and the app decides by its words
whether RMO was interrupted or goes on (a thinking sound: see app.py).

The same goes for the silences of RMO's turn (`mic.answering`): while it is
thinking, making its first sentence or waiting on a search, BARGE_IN_S of
speech in a row stops it before it makes a sound. Before 2026-12-13 such a
line waited on the queue: RMO began its answer into the person's sentence and
was cut off within a word or two, or said the whole answer and then answered
the line after it, as if it had come later.

Everything the mic hears is also handed to `on_sound`, for the beat of music
in the room (beat.py). While RMO dances along to that music (`music`) the
singing in it is speech to Silero, so three things change: a voice no longer
stops RMO when it talks (the singer would, every time), a line is cut after
MUSIC_TURN_S instead of MAX_TURN_S (a verse with no pause in it would hold
"Armo, stop" back for half a minute), and the singing doesn't count as someone
speaking (`busy`), which a due timer would otherwise wait out.

Each finished line's sound is measured (2026-12-10): how
loud its speech was against the room just then, and Whisper's own marks for
what it wrote. Faint talk from across the house is where Whisper makes words
up. A doubtful hinted name gets one local check on the finished turn.

Each time a line is written down, Whisper gets one try (`_write_down`). Left
to itself it tries a line that fails its own checks five more times, guessing
more loosely each time, and everything else waits on this thread while it
does: a short line too faint to make out, or said over RMO, took 2 to 9
seconds, and what the tries came up with was noise. The second looks that are
worth having are the listener's own (`transcribe`, `_check_name`, hearing.py).
One try may also write only so much for the length of its sound, so that a
line that sets Whisper repeating itself is over quickly.
"""

from __future__ import annotations

import logging
import math
import queue
import re
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from audio import resample

from .ambient import PAUSE_FRAMES, Ambient, Sound
from .gate import has_name, only_name, thinking_sound
from .robot_audio import ECHO_TAIL_S, RobotAudio
from .words import Words
from .yamnet import Yamnet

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
CAUTION_FRAMES = 2  # hold a new sound locally, without starting a turn or stopping playback
START_FRAMES = 3  # ~0.1 s of voiced frames in a row starts a turn
BARGE_IN_S = 0.32  # voiced this long in a row, while RMO talks, interrupts it
END_SILENCE_S = 0.7  # normal wait
QUESTION_SILENCE_S = 0.54  # 17 uninterrupted quiet frames (544 ms)
# Unless its words so far sound unfinished: then this long. In the logs of
# 2026-12-06 to 09 the pause inside a line cut in two ("Armo, give us a trivia
# question about-", "The Aliens franchise.") was mostly 1.0 to 2.3 s, as far as
# log times tell, and about 60 of 1,120 lines that reached Claude ended that way.
UNFINISHED_SILENCE_S = 2.0
# A long line that isn't a question gets this long. In the logs of 2026-12-13 to 18 (normal profile), 66 of
# 459 lines that reached Claude were followed by more speech before RMO's answer or as it began: 6% of the
# questions, 7% of other lines with under 1.5 s of speech, and 36% of other lines with 4 s or more. The speech
# that followed began about 1.1 s after the line's last word (typical; 0.8 to 1.5 for the middle half).
LONG_SPEECH_S = 4.0
LONG_SILENCE_S = 1.5
EARLY_S = 0.3  # quiet this long in a row, and speech-to-text starts on what there is so far
# A draft the app takes up later than this after it was made isn't written
# down: the turn may end before that is done, and would wait for it.
DRAFT_FRESH_S = 0.2
MIN_SPEECH_S = 0.3  # less voiced audio than this is a cough or a bump: ignored
MAX_TURN_S = 30.0
MUSIC_TURN_S = 8.0  # while RMO dances along to music
PRE_ROLL_S = 0.3  # audio kept from just before speech started
# Kept from before an interruption was sure: the chip mutes a person's first
# words while RMO is still talking, so the run that stops RMO starts late.
BARGE_IN_PRE_ROLL_S = 1.0

BARGE_IN_FRAMES = round(BARGE_IN_S / FRAME_S)
DUCK_FRAMES = 5  # 160 ms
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

# The room's own level is the middle one of the last quiet frames, about this
# many seconds of them: quiet between words counts, RMO's own voice doesn't.
ROOM_S = 10.0
ROOM_FRAMES = round(ROOM_S / FRAME_S)


def db(power: float) -> float:
    """A mean square as decibels, where 0 is the loudest the mic can give."""
    return 10 * math.log10(max(power, 1e-12))


class Written(str):
    """A line's words, as Whisper wrote them, with Whisper's own marks for
    each time the line was written down (`marks`), for the log."""

    tries: tuple[str, ...] = ()
    score: float | None = None
    failed = False
    doubtful_name = False

    def __new__(cls, text: str, tries: tuple[str, ...] = ()) -> "Written":
        written = super().__new__(cls, text)
        written.tries = tries
        return written

    @classmethod
    def from_segments(cls, segments: list[dict]) -> Written:
        """Apply the same silence and confidence checks to live and replayed audio."""
        kept = [s for s in segments if s.get("no_speech_prob", 0) < NO_SPEECH_PROB]
        line = cls(" ".join(s["text"].strip() for s in kept).strip(), (marks(segments),))
        if kept and all("avg_logprob" in s for s in kept):
            line.score = min(s["avg_logprob"] for s in kept)
            line.failed = line.score < -1 or any(s.get("compression_ratio", 0) > 2.4 for s in kept)
        return line


def marks(segments: list[dict]) -> str:
    """Whisper's own marks for one try at a line, the worst of each over its
    parts: how likely it found its words (`avg_logprob`: nearer 0 is surer,
    and under -1 it calls the try failed), how much they repeat themselves
    (`compression_ratio`: over 2.4 it calls the try failed), and how likely
    it thought there was no speech at all."""
    if not segments:
        return "nothing written"
    return "score %.2f, repeats %.2f, no speech %.2f" % (
        min(s.get("avg_logprob", 0.0) for s in segments), max(s.get("compression_ratio", 0.0) for s in segments),
        max(s.get("no_speech_prob", 0.0) for s in segments))


@dataclass(eq=False)
class Draft:
    """A turn so far, EARLY_S into what may be the quiet that ends it."""

    audio: np.ndarray
    at: float  # time.monotonic() when it was made
    started: float  # roughly when the person began speaking (time.monotonic()): the same as its turn's
    writing: bool = False  # the app has taken it up, and its words are on their way
    text: str | None = None  # its words, once written down
    took: float = 0.0  # how long writing it down took


@dataclass
class Opening:
    """The start of a turn that is still being said."""

    audio: np.ndarray
    at: float  # time.monotonic() when it was made
    started: float  # roughly when the person began speaking (time.monotonic()): the same as its turn's


@dataclass
class Turn:
    audio: np.ndarray  # mono float32, 16 kHz
    speech_end: float  # time.monotonic() of the last voiced frame
    voiced_s: float
    interrupted: bool  # it cut RMO off
    started: float  # roughly when the person began speaking (time.monotonic())
    draft: Draft | None = None  # the turn as it was EARLY_S into the closing quiet, if only quiet followed
    text: str | None = None  # its words, once written down (`Listener.words`)
    name_in: np.ndarray | None = None  # its opening, or its draft, if RMO's name was heard in that as it began
    loud_db: float | None = None  # how loud its speech was (`db`)
    room_db: float | None = None  # how loud the room's quiet was just then; None if no quiet has been heard yet
    alternative: Written | None = None  # reuse a local check, never a gate input
    reviewed: bool = False
    yamnet_background: bool | None = None  # True background, False speech, None abstention
    sound: Sound = Sound.UNKNOWN
    # Said before RMO's answer to the line before it had begun, and added to that exchange: how many times that
    # has happened for it (app.py's `_more`). Such a line needs no name.
    more: int = 0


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


# Speech too faint to make out can also set Whisper going round in circles: on
# 2026-12-09 a line with 1.2 seconds of speech came back as "Armo, gramm, ba-ba,
# diggles, diggles, diggles..." for 58 words, and RMO answered it. Nobody says
# more than this many words for each second of a line's sound (its quiet ends
# included). The rule was written before its one run, on 330 clips of 11 Mac
# voices (see the README): none of 88 lines said to RMO from near or far was
# over it, and 32 of 198 barely audible ones were. A line over it is written
# down again without the hint, and if that is over it too the line has no words.
MAX_WORDS_S = 6.0


# One try may write this many tokens for each second of a line's sound, and this many more: three times what
# MAX_WORDS_S allows in words, so nothing anyone says is cut, and a line that sets Whisper repeating itself
# stops there instead of at Whisper's own limit of 224. Checked on 2026-12-18 with 11 Mac voices (see the
# README, "One try at a line"): no line said to RMO came out differently, and the slowest line took 1.35 s
# against 2.61 s without it.
TOKENS_S = 18
TOKENS_SPARE = 16
TOKENS_MOST = 224  # Whisper's own limit for one try
# A draft or an opening that took this long to write down is logged (numbers only): the app's thread was
# busy with it that long, and a line that ended meanwhile waited.
SLOW_WRITE_S = 1.0


def too_many_words(text: str, seconds: float) -> bool:
    """More words than could be said in a sound this long."""
    return len(re.findall(r"[a-z0-9']+", text.lower())) > MAX_WORDS_S * seconds


_CLOSED = re.compile(r"[.?!][\"')\]]*$")  # a full stop, question mark or exclamation mark, and any closing quote
_ASKED = re.compile(r"\?[\"')\]]*$")  # a question mark, and any closing quote


def unfinished(text: str) -> bool:
    """The line sounds as if more is coming: Whisper ended it with "..." or
    with no closing mark at all, as it does a sentence that was cut short.
    (It closes nearly every finished line: of 420 lines of four words or
    fewer in the logs of 2026-12-06 to 09, 18 had no mark.) Or it is RMO's
    name and nothing else, whatever mark it has: someone calling RMO, about
    to say why. Not a thinking sound, which is nobody's sentence: "Mmm..." is
    over when it is over."""
    text = text.strip()
    if not text or thinking_sound(text):
        return False
    return text.endswith(("...", "…")) or not _CLOSED.search(text) or only_name(text)


def sound_of(turn: Turn) -> str:
    """A finished line's sound, in numbers, for the log: how much speech, how
    loud against the room, and Whisper's marks for its words (with the hint
    first, and without it if it was written down again). No words."""
    if turn.loud_db is None:
        loud = "loudness not measured"
    elif turn.room_db is None:
        loud = "at %.0f dB, the room not heard yet" % turn.loud_db
    else:
        loud = "%.0f dB over the room (%.0f against %.0f)" % (turn.loud_db - turn.room_db, turn.loud_db, turn.room_db)
    tries = getattr(turn.text, "tries", ())
    return "%.1fs of speech, %s; Whisper: %s" % (turn.voiced_s, loud, "; without the hint: ".join(tries) or "no marks")


# Whisper sometimes closes a fragment ("Can you tell me about?").
_OPEN_END = re.compile(
    r"\b(?:a|an|the|and|or|but|if|so|about|for|of|on|with|to|from|in|at|my|your|is|are|was|do|does|can|uh|um)\?$", re.I)


def quiet_to_end(taken: Draft | None, quick: bool = False, spoken: float = 0.0) -> float:
    """How much quiet ends a turn, given the draft of it the app took up in
    this quiet (None: it took up none) and how many seconds of speech the
    turn has in it so far (`spoken`). Longer when the draft's words sound
    unfinished, and while they are still being written down: then the turn
    waits to learn which. Longer too for a long line, which is someone
    telling RMO something and likely to go on after a pause; not when its
    words are a question, which is over when it is asked. With no draft a
    long line's words aren't known, and its length decides."""
    long = spoken >= LONG_SPEECH_S
    if taken is None:
        return LONG_SILENCE_S if long else END_SILENCE_S
    text = taken.text
    if text is None or unfinished(text):
        return UNFINISHED_SILENCE_S
    if long and not _ASKED.search(text.strip()):
        return LONG_SILENCE_S
    if (quick and text.endswith("?") and len(text.split()) >= 4
            and re.search(r"\b(?:what|when|where|who|why|how)\b", text, re.I)
            and not re.search(r"\.\.|…|[-,]\?", text) and not _OPEN_END.search(text)
            and not getattr(text, "failed", False)):
        return QUESTION_SILENCE_S
    return END_SILENCE_S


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
    # The last opening or draft RMO's name was heard in: when its line began, and its audio.
    _name_in: tuple[float, np.ndarray] | None = None
    ambient: Ambient | None = None  # receives only idle frames after VAD
    yamnet: Yamnet | None = None
    # Handed every chunk the mic hears (mono float32 at RATE), when it arrived
    # (time.monotonic()), and whether RMO's own voice was in the air.
    on_sound: Callable[[np.ndarray, float, bool], None] | None = None
    # Whether RMO is dancing along to music right now (see the top of this file).
    music: Callable[[], bool] | None = None

    def next_turn(self, stop: threading.Event, or_when: Callable[[], bool] | None = None,
                  until: float | None = None) -> Turn | None:
        """Block until someone has said something and stopped. None if `stop`
        was set first, or the listener thread died (`dead`), or `or_when()`
        turned true in a moment when nobody was speaking: the app has
        something to say by itself (a timer). None too once it is `until`
        (time.monotonic()) and no turn has ended: the app, stopped by
        someone's voice, waits only so long to learn what they said. A draft
        that arrives meanwhile is written down here, on the caller's thread:
        for `words`, and for the listener, which gives a line that sounds
        unfinished longer to go on (`quiet_to_end`)."""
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
                if self._name_in is not None and self._name_in[0] == item.started:
                    item.name_in = self._name_in[1]
                return item
            # Written down only if it is still the turn as it stands (nothing
            # newer is waiting) and there is time to do it before the turn ends.
            t0 = time.monotonic()
            if not self._turns.empty() or t0 - item.at > DRAFT_FRESH_S:
                continue
            if isinstance(item, Draft):
                item.writing = True
                item.text = self.transcribe(item.audio)
                item.took = time.monotonic() - t0
                if item.took >= SLOW_WRITE_S:
                    log.info("a draft took %.2fs to write down", item.took)
                if self.on_name is None or not only_name(item.text):
                    continue
                log.info("RMO's name alone so far: looked up, and the line is kept open for the rest")
            else:
                named = self.on_name is not None and has_name(self.transcribe(item.audio))
                if time.monotonic() - t0 >= SLOW_WRITE_S:
                    log.info("an opening took %.2fs to write down", time.monotonic() - t0)
                if not named:
                    continue
                log.info("heard RMO's name as a line began (%.2fs to check)", time.monotonic() - t0)
            self._name_in = (item.started, item.audio)
            self.on_name(item.started)
        return None

    def name_began(self, turn: Turn) -> bool:
        """RMO's name was heard as the turn began, and is heard there again
        without the hint. (Whisper writes the hint's words into speech it
        can't make out, and an opening is short.) For a turn whose words as a
        whole came out without the name."""
        if turn.name_in is None:
            return False
        said = has_name(self._write_down(turn.name_in, None))
        log.info("RMO's name was heard as a line began, but isn't in the line's words: without the hint it %s there",
                 "is still" if said else "isn't")
        return said

    def words(self, turn: Turn) -> str:
        """What was said in a turn: already written down if its draft held to
        the end, otherwise written down now, once."""
        if turn.text is None:
            if turn.draft is not None and turn.draft.text is not None:
                log.info("speech-to-text was done during the quiet wait (%.2fs)", turn.draft.took)
                turn.text = turn.draft.text
            else:
                t0 = time.monotonic()
                turn.text = self.transcribe(turn.audio)
                log.info("speech-to-text was done after the line ended (%.2fs)", time.monotonic() - t0)
            if (isinstance(turn.text, Written) and turn.text.failed and not turn.interrupted
                    and turn.name_in is None and not only_name(turn.text)):
                self._check_name(turn)
            log.info("a line's sound: %s", sound_of(turn))
        return turn.text

    def _check_name(self, turn: Turn) -> None:
        """Only challenge a hinted prefix. Never substitute new words or commands."""
        text = turn.text
        rest = re.sub(r"^(?:armo|reachy(?: mini)?)\b[,!?. ]*", "", text, flags=re.I)
        if not rest or rest == text or has_name(rest):
            return
        try:
            check = self._write_down(turn.audio, None)
        except Exception:
            return  # An optional second listen must never cost the first.
        turn.alternative = check
        turn.reviewed = True
        text.tries += check.tries
        text.doubtful_name = (not check.failed and check.score is not None and check.score > text.score
                              and check.casefold() == rest.casefold())

    _possible_speech = False

    @property
    def talking(self) -> bool:
        """Someone is in the middle of saying something. (Over music RMO is
        dancing to, that is mostly the singer, and doesn't count.)"""
        return (self.hearing or self._possible_speech) and not self._music

    @property
    def busy(self) -> bool:
        """Someone is speaking, or what they said is waiting for the app."""
        return self.talking or not self._turns.empty()

    @property
    def _music(self) -> bool:
        return self.music is not None and self.music()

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
        echo_frames = 0  # classifier-only echo tail after interrupted playback
        run = 0  # voiced frames in a row
        started = interrupted = opened = False
        voiced = quiet = 0
        calm = 0  # quiet frames in a row
        draft: Draft | None = None
        # The last draft the app took up in this quiet: its words say how long the quiet may go on. It outlives
        # `draft`, because speech often starts up again with a frame that is neither speech nor quiet. That
        # ends the draft (its words are no longer the turn's) but not the wait.
        taken: Draft | None = None
        last_voiced = began = 0.0
        room: deque[float] = deque(maxlen=ROOM_FRAMES)  # the mean square of each of the last quiet frames
        loud = 0.0  # the mean squares of the turn's voiced frames, added up
        while not stop.is_set():
            chunk = mic.read()
            if chunk is None:
                time.sleep(0.005)
                continue
            sound = resample(chunk, mic.in_rate, RATE)
            if self.on_sound is not None:
                self.on_sound(sound, time.monotonic(), mic.echoing)
            pending = np.concatenate([pending, sound])
            music = self._music
            longest = MUSIC_TURN_S if music else MAX_TURN_S
            while pending.size >= FRAME:
                frame, pending = pending[:FRAME], pending[FRAME:]
                p = float(self.vad(self._torch.from_numpy(frame), RATE).item())
                now = time.monotonic()
                power = float(np.mean(np.square(frame)))
                eligible = self.head_start and not echo_frames and not mic.echoing and not mic.hold
                if echo_frames:
                    echo_frames -= 1
                if self.yamnet is not None:
                    self.yamnet.hear(frame if eligible else None, now, p >= SPEECH_PROB)
                if self.ambient is not None:
                    idle = eligible and not music and not mic.answering and not self.busy and p < QUIET_PROB
                    self.ambient.hear(frame if idle else None, now, eligible=eligible, voiced=p >= SPEECH_PROB)
                if p < QUIET_PROB and not mic.echoing:
                    room.append(power)
                if p < SPEECH_PROB and run >= NEAR_MISS_FRAMES and mic.echoing and not music:
                    log.info("speech-like sound for %.2fs while RMO talked: %s", run * FRAME_S,
                             "not stopped, it was saying a timer" if mic.hold else "not enough to stop")
                run = run + 1 if p >= SPEECH_PROB else 0
                # Give _let_finish and the waiting hum an early warning, even
                # during the echo tail. Only the full run below can interrupt.
                self._possible_speech = (mic.answering and not mic.hold and not music
                                         and run >= CAUTION_FRAMES)
                # While RMO's voice is in the air, only a longer run counts, and
                # it stops RMO first. A timer coming due is the exception:
                # mic.stop() leaves that line alone, it is said to the end, and
                # nothing said over it starts a turn. The same run stops RMO in
                # the silences of its turn (the turn it is in has started by then).
                talking = mic.echoing
                if (talking or mic.answering) and run >= BARGE_IN_FRAMES and not music and mic.stop():
                    log.info("someone spoke over RMO: stopped talking" if talking else
                             "someone spoke while RMO was working on its answer: keeping it back")
                    if talking:
                        # stop() clears the playback clock. Exclude residual echo
                        # from both classifiers without delaying VAD or Whisper.
                        echo_frames = math.ceil(ECHO_TAIL_S / FRAME_S)
                    interrupted, talking = True, False
                mic.duck(self._possible_speech and DUCK_FRAMES <= run < BARGE_IN_FRAMES)
                if not started:
                    pre.append(frame)
                    if run >= START_FRAMES and not talking:
                        started, voiced, quiet, last_voiced = True, run, 0, now
                        loud = sum(float(np.mean(np.square(f))) for f in list(pre)[-run:])
                        calm, draft, taken, opened = 0, None, None, False
                        paused = False
                        self.hearing = True
                        frames = list(pre) if interrupted else list(pre)[-(run + PRE_ROLL_FRAMES):]
                        last_voice_frame = len(frames)
                        began = now - len(frames) * FRAME_S
                    continue
                frames.append(frame)
                if p >= SPEECH_PROB:
                    if quiet * FRAME_S >= END_SILENCE_S:  # numbers only: UNFINISHED_SILENCE_S is judged by these
                        log.info("a line went on after %.1fs of quiet: kept as one line", quiet * FRAME_S)
                    paused |= quiet >= EARLY_FRAMES
                    voiced += 1
                    loud += power
                    quiet = 0
                    taken = None
                    last_voiced = now
                    last_voice_frame = len(frames)
                elif p < QUIET_PROB:
                    quiet += 1
                # A draft stands only while every frame after it is quiet.
                calm = calm + 1 if p < QUIET_PROB else 0
                # Speculate during the pause, before Whisper gets its draft.
                if (self.ambient is not None and len(frames) - last_voice_frame == PAUSE_FRAMES
                        and voiced * FRAME_S >= MIN_SPEECH_S):
                    self.ambient.submit(frames, now)
                # An opening, once per turn, and not in a pause: that may be the line's
                # end, with a draft on its way that mustn't wait behind this. Not for a
                # line said over RMO, which RMO is turned to already, nor during a nap.
                if (not opened and calm == 0 and len(frames) >= OPENING_FRAMES and not interrupted
                        and self.head_start and self.on_name is not None):
                    opened = True
                    if self.wants_name is None or self.wants_name():
                        self._turns.put(Opening(np.concatenate(frames), now, began))
                if calm == 0:
                    draft = None
                elif self.head_start and calm == EARLY_FRAMES and voiced * FRAME_S >= MIN_SPEECH_S:
                    draft = Draft(np.concatenate(frames), now, began)
                    self._turns.put(draft)
                if draft is not None and draft.writing:
                    taken = draft
                quick = not (paused or interrupted or music) and calm == quiet and draft is taken
                # (Not over music RMO is dancing to: the singing is speech to the detector, and makes any line long.)
                wait = quiet_to_end(taken, quick, 0.0 if music else voiced * FRAME_S)
                if quiet * FRAME_S >= wait or len(frames) * FRAME_S >= longest:
                    if quiet * FRAME_S >= UNFINISHED_SILENCE_S and taken is not None and unfinished(taken.text or ""):
                        log.info("a line sounded unfinished: waited %.1fs for more, and none came", quiet * FRAME_S)
                    elif quiet * FRAME_S >= wait == LONG_SILENCE_S:  # numbers only: what the longer wait costs
                        log.info("a long line (%.1fs of speech): waited %.1fs for more, and none came",
                                 voiced * FRAME_S, quiet * FRAME_S)
                    ended = None
                    if voiced * FRAME_S >= MIN_SPEECH_S:
                        ended = Turn(np.concatenate(frames), last_voiced, voiced * FRAME_S, interrupted,
                                     began, draft, loud_db=db(loud / voiced),
                                     room_db=db(float(np.median(room))) if room else None,
                                     sound=self.ambient.sound if self.ambient else Sound.UNKNOWN,
                                     yamnet_background=self.yamnet.background if self.yamnet else None)
                    else:
                        log.debug("ignored %.2fs of sound", voiced * FRAME_S)
                    # Nobody is in the middle of saying it any more, and that is so before the app has the
                    # line. Handed over first, the line left `busy` true for some 10 ms more (the VAD reset
                    # below lets the app's thread run), and the app, asking at once, dropped every spoken
                    # movement lesson command as said into someone's speech (found 2026-12-17).
                    self.hearing = False
                    if ended is not None:
                        self._turns.put(ended)
                    self.vad.reset_states()
                    started = interrupted = False
                    run, frames = 0, []
                    pre.clear()

    # -- speech to text ----------------------------------------------------

    def transcribe(self, audio: np.ndarray) -> Written:
        """What was said, with the hint's help; without it when the line
        looks like the hint itself (see `looks_like_hint`) or has more words
        than its sound could hold (see `too_many_words`). No words at all
        when it still has too many. Whisper's marks for each try come along."""
        told = hint(self.family_words.hint())
        seconds = audio.size / RATE
        text = self._write_down(audio, told)
        tries = [text]
        if looks_like_hint(text, told):
            log.info("a line looked like Whisper's own hint: written down again without the hint")
            text = self._write_down(audio, None)
            tries.append(text)
        elif too_many_words(text, seconds):
            log.info("a line came out longer than %.1fs of sound could hold: written down again without the hint", seconds)
            text = self._write_down(audio, None)
            tries.append(text)
        if too_many_words(text, seconds):
            log.info("a line came out longer than %.1fs of sound could hold, twice: taken as no words", seconds)
            text = ""
        if len(tries) == 1 and isinstance(text, Written):
            return text
        return Written(text, tuple(mark for t in tries for mark in getattr(t, "tries", ())))

    @staticmethod
    def _write_down(audio: np.ndarray, told: str | None) -> Written:
        """One try at a line, with `told` as the hint (None: no hint). One, because Whisper's own five
        more are slow and come up with noise (see the top of this file), and no longer than a sound
        this long could need."""
        import mlx_whisper

        out = mlx_whisper.transcribe(
            audio,
            path_or_hf_repo=WHISPER_MODEL,
            language="en",
            condition_on_previous_text=False,
            initial_prompt=told,
            temperature=0.0,
            sample_len=min(TOKENS_MOST, int(TOKENS_S * audio.size / RATE) + TOKENS_SPARE),
        )
        return Written.from_segments(out.get("segments", []))
