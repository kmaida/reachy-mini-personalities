"""The voices RMO knows: a few numbers for each person who had RMO learn their voice.

Everything here happens on this Mac. Claude never works out who is speaking
from sound; it is told, in words, whose voice a message came in.

  finding   Silero, the voice detector the listener already uses (listen.py),
            marks which parts of a clip are speech. Only those are read (with
            the short pauses between words left in), and only they count
            toward "enough speech"
  reading   WeSpeaker's ResNet34 (trained on VoxCeleb, CC BY 4.0, 27 MB, one
            file from Hugging Face) turns speech into a signature: 256 numbers
            that come out alike for the same person, whatever they say. It is
            fed what Kaldi calls an fbank (how loud each of 80 frequency bands
            is, a hundred times a second), made here with numpy
  knowing   a voice is someone RMO knows when its signature is close enough to
            one that person gave, and clearly closer than to anyone else's
  learning  a person talks for a while (LEARN_S of speech or more). It is cut
            into pieces, and each piece has to match the rest: one voice, not
            two people or the TV
  keeping   a line too short to tell ("Yes.", "Mars.") keeps the name of the
            last line the voice did name, when it came from the same
            direction a moment later and sounds more like that person than
            like anyone else RMO knows (`Place`). The direction is the mic
            chip's, handed in as a number: nothing here reads the robot

What is kept: a few signatures per person, as the "voices" part of that
person's record in memory/people.json (see people.py; gitignored), beside
their face if RMO knows it. No sound is kept, and `hear` stores nothing, so a
voice is only ever stored by `learn`: whoever calls it has to be sure the
clips are of the person who asked. At most MAX_PEOPLE people, MAX_EACH
signatures each (the oldest go first).

What this can't do:
  - It is for knowing who RMO is talking with, not a lock: a recording of
    someone passes for them.
  - A second voice while one is being learned is caught when it has a clip
    to itself, and usually (not always) when it is inside a clip. Two people
    taking turns every few words can come out as one blended voice.
  - MATCH and LEAD below come from the Mac's own voices. Real voices at the
    robot's mic are still to be measured (voice_who.py): the log of the
    family's first evenings shows who was named, not who spoke.
  - Signatures only mean something to the model that made them: after changing
    MODEL_*, have RMO forget every voice.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np

from .people import PATH, People
from .people import key as _key

log = logging.getLogger("rmo.voices")

MAX_PEOPLE = 12
MAX_EACH = 4
EVERYONE = ("everyone", "everybody", "all", "everything")  # [forget voice: everyone]
# What a name may be. It is repeated to Claude as written, so nothing long and
# no punctuation that could make it read as anything but a name.
NAME = re.compile(r"[\w' -]{1,30}")

MODEL_REPO = "Wespeaker/wespeaker-voxceleb-resnet34-LM"
MODEL_FILE = "voxceleb_resnet34_LM.onnx"
MODEL_REVISION = "f0c48c298fd835726c27956a5d617bad7115627e"
SIZE = 256  # numbers in a signature

RATE = 16000  # what the listener hands over (listen.py's RATE)
# The fbank, as WeSpeaker computes it: 25 ms windows every 10 ms, 80 bands from 20 Hz up.
WINDOW, SHIFT, FFT, MELS = 400, 160, 512, 80
FRAME_S = SHIFT / RATE

# Silero's frame at 16 kHz and its line for "voiced", as in listen.py.
VAD_FRAME = 512
SPEECH_PROB = 0.5
# A pause this short between two stretches of speech is read with them, so
# words aren't cut up.
PAUSE_S = 0.2
# Less speech than this isn't enough to say whose it is: short lines are where
# every voice model is weakest.
TELL_S = 1.0

# How alike two signatures have to be (cosine) to be the same voice, and how
# far ahead of the next-best person the best one has to be. Calling someone by
# the wrong name is worse than not knowing them, and that goes for a visitor
# RMO never learned too, so MATCH is set high: more lines go without a name.
#
# Measured 2026-12-06 with voice_who.py's `measure` on nine of the Mac's
# voices, each learned from two sentences, then heard on about twenty lines of
# a second or more (with a little quiet before and after, as the listener
# hands them over), as itself and as a stranger (its own voice left out):
#                         named right     wrong   strangers given a name
#   quiet                 184 of 186      0       0 of 186
#   some noise            177 of 187      0       0 of 187
#   loud noise            130 of 166      0       3 of 186
#   echo and some noise   131 of 167      0       0 of 188
# With MATCH at 0.45, strangers were named in quiet too (4 of 181). The Mac's
# voices are a stand-in: ones from the same maker sound alike to the model, and
# people in one family may too.
#
# Tried 2026-12-09 and not taken: a second way to a name, 0.45 with a lead of
# 0.20, for the many family lines that score 0.45 to 0.55 with nobody else
# near. Written down first, with what would decide it, and run once (the
# README's "Voices" has all of it). It gave no wrong name on the lines of the
# log whose speaker the words give, and no Mac voice was taken for someone in
# the family. But with eight of the Mac's voices learned as people, a voice RMO
# hadn't learned got one of their names on 31 lines of 130 in quiet, against
# 18 as it is. A wide lead tells the people RMO knows apart; it does nothing
# about a stranger who sounds a little like just one of them.
MATCH = 0.55
LEAD = 0.08
# Learning: this much speech, in pieces of about PIECE_S. Shorter pieces catch
# someone else talking inside a clip more often, and refuse one person's
# speech more often. Of 2, 3 and 4 s, 3 was the best with the same nine voices:
# two sentences in one voice were learned 70 times in 72, and another voice
# cutting in for a third of a clip was refused 76 times in 80.
LEARN_S = 8.0
PIECE_S = 3.0

# Among the players of a game the question is a different one: which of these
# few people said it, not whether it is someone RMO knows at all. That can be
# told from much less speech and at a lower score, which is what a trivia
# answer needs: on 2026-12-08 every answer in the family's game ("Mars.", "The
# Milky Way.") had under a second of speech, and went without a name.
#
# Measured 2026-12-08 with seven of the Mac's voices, each learned from two
# sentences, saying fourteen short answers, heard among every three of them as
# players (and, for "guest", among three players the voice wasn't one of):
#                                    right, by length of speech      wrong  guest named
#                                    <0.6 s   0.6-1 s   1-2 s
#   quiet, the rule above             0%       0%       100%         0%     0%
#   quiet, among players             86%      99%       100%         0%     4%
#   some noise, the rule above        0%       0%        65%         0%     0%
#   some noise, among players        50%      79%        95%         0%     7%
# A lower AMONG_MATCH (0.30) named one guest in nine; a lower AMONG_LEAD (0.10)
# gave a wrong player once in a hundred short lines with noise. As above, the
# Mac's voices are a stand-in, and three of ten were so alike that RMO took
# them for one person: a family's voices may be closer than these.
AMONG_MATCH = 0.35
AMONG_LEAD = 0.15
AMONG_TELL_S = 0.4  # with less speech than this nothing is read at all

# A line with under TELL_S of speech that its own voice gave no name keeps the
# name of the last line the voice did name, if that line ended at most KEEP_S
# before, the two came from within KEEP_DEG of each other, and that person has
# the highest score on the short line itself (see `Place`).
#
# The score is what makes it more than a guess about a seat (asked for by the
# owner on 2026-12-10). A short line's score is far too low to name anyone by
# itself, but it does say who it is most like: on the 18 lines of the log whose
# speaker the words give, short ones included and scores down to 0.13, the
# person on top was the one who spoke every time. A child answering from near
# where an adult had just spoken had the child on top each time (0.29 against
# 0.24, 0.25 against 0.07, 0.20 against 0.17). It does little about a visitor,
# who is somebody's best match by chance. Of the 17 lines below that kept a
# name, 6 had scores, and all 6 had the kept person on top; the other 11 were
# outside a game and so not read then, which is why `hear` now reads every
# line of AMONG_TELL_S or more.
#
# From the log of 2026-12-08 and 2026-12-09, where 178 lines have a direction:
# one person sitting still read 1 or 2 degrees apart from line to line (12 of
# 14 pairs within 10 degrees inside half a minute; the other two were a child
# on the move, 16 and 21). Two different people inside half a minute were never
# closer than 17 degrees (8 pairs), but at 42 seconds the child had moved to
# within 4 degrees of where an adult sat: so half a minute, and no longer.
# Written down before it was run, once, over those two evenings: 17 of 85 short
# lines kept a name; the one whose speaker the log gives was right, none wrong.
KEEP_S = 30.0
KEEP_DEG = 10.0
# Off since 2026-12-10. A sweep of the head that night showed what the direction can't do: with the head on
# one person, someone within about 30 degrees of them reads as coming from where the head points, so their
# "Yes." would get the first one's name. The numbers above came from a log that couldn't show that. Back on
# when a line's direction has passed its second sweep (motion.py's `where_from`; see "Moving" in the README),
# and that is the owner's call. While it is off, `Place` writes to the log what it would have done with each
# short line and why, the direction and the scores apart, so that real evenings can decide.
KEEP_NAMES = False


@dataclass
class Heard:
    """Whose voice a clip is in (None: nobody RMO knows, or too little speech
    to tell), the best score against anyone RMO knows (not how sure the name
    is: two people can both score high), and how much speech there was."""

    name: str | None
    score: float
    speech_s: float
    # How well the clip matched each person RMO knows, for the log (none when nothing was read).
    scores: dict[str, float] = field(default_factory=dict, compare=False)
    # The players it was told apart among, when it was (see AMONG_MATCH).
    among: tuple[str, ...] = ()
    # The name is the line before's, kept because this one was too short to
    # tell and came from the same direction (see `Place`): not read from its sound.
    kept: bool = False

    @property
    def too_short(self) -> bool:
        return self.speech_s < (AMONG_TELL_S if self.among else TELL_S)


# -- from sound to what the model reads ---------------------------------------


def _bands() -> np.ndarray:
    """Kaldi's mel filters: MELS triangles, evenly spaced on the mel scale."""
    def mel(hz):
        return 1127.0 * np.log1p(np.asarray(hz, dtype=np.float64) / 700.0)

    edges = np.linspace(mel(20.0), mel(RATE / 2), MELS + 2)[:, None]
    at = mel(np.arange(FFT // 2) * RATE / FFT)[None, :]
    left, centre, right = edges[:-2], edges[1:-1], edges[2:]
    weights = np.maximum(0.0, np.minimum((at - left) / (centre - left), (right - at) / (right - centre)))
    return np.pad(weights, ((0, 0), (0, 1)))  # Kaldi leaves the top (Nyquist) bin out


_BANDS = _bands()
_TAPER = 0.54 - 0.46 * np.cos(2 * np.pi * np.arange(WINDOW) / (WINDOW - 1))  # Hamming, as Kaldi makes it


def fbank(audio: np.ndarray) -> np.ndarray:
    """Mono 16 kHz audio as Kaldi's log mel filterbank: a row for every 10 ms
    that a whole 25 ms window fits. (Kaldi's defaults, with WeSpeaker's
    choices: samples on a 16-bit scale, no dither, a Hamming window. Checked
    against kaldi-native-fbank's numbers in tests/test_voices.py.)"""
    x = np.asarray(audio, dtype=np.float64).ravel() * 32768.0
    if x.size < WINDOW:
        return np.zeros((0, MELS))
    starts = SHIFT * np.arange(1 + (x.size - WINDOW) // SHIFT)
    frames = x[starts[:, None] + np.arange(WINDOW)[None, :]]
    frames -= frames.mean(axis=1, keepdims=True)
    frames[:, 1:] -= 0.97 * frames[:, :-1]  # lift the high end; Kaldi's first sample is its own neighbor
    frames[:, 0] *= 0.03
    power = np.abs(np.fft.rfft(frames * _TAPER, FFT, axis=1)) ** 2
    return np.log(np.maximum(power @ _BANDS.T, np.finfo(np.float32).eps))


def spoken(rows: int, voiced: np.ndarray) -> np.ndarray:
    """Which of the fbank's rows are speech, from Silero's verdict on each
    VAD_FRAME of the clip. A row goes by the frame its middle is in, and a
    pause of PAUSE_S or less between two stretches of speech counts too."""
    frame = (np.arange(rows) * SHIFT + WINDOW // 2) // VAD_FRAME
    keep = np.zeros(rows, dtype=bool)
    inside = frame < voiced.size  # the clip's last few ms have no verdict
    keep[inside] = voiced[frame[inside]]
    at = np.flatnonzero(keep)
    pause = np.diff(at) - 1
    for i in np.flatnonzero((pause > 0) & (pause <= round(PAUSE_S / FRAME_S))):
        keep[at[i]: at[i + 1]] = True
    return keep


class Reader:
    """Finds the speech in a clip and reads its signature. The two models load
    on first use (or `warm_up`); the voice model is downloaded the first time
    if it isn't on this Mac yet, and after that nothing is fetched. One thread
    at a time: the voice detector keeps its place between frames."""

    def __init__(self):
        self._session = self._input = self._vad = self._torch = None

    def warm_up(self) -> None:
        if self._session is not None:
            return
        import onnxruntime as ort
        import torch
        from huggingface_hub import hf_hub_download
        from silero_vad import load_silero_vad

        self._torch, self._vad = torch, load_silero_vad()  # its own copy: the listener's is mid-sentence
        model = hf_hub_download(MODEL_REPO, MODEL_FILE, revision=MODEL_REVISION, token=False)
        options = ort.SessionOptions()
        options.log_severity_level = 3
        options.intra_op_num_threads = 2
        session = ort.InferenceSession(model, options, providers=["CPUExecutionProvider"])
        self._input, self._session = session.get_inputs()[0].name, session

    def voiced(self, audio: np.ndarray) -> np.ndarray:
        """For each VAD_FRAME of the clip, whether Silero hears speech in it."""
        self._vad.reset_states()
        frames = audio[: audio.size // VAD_FRAME * VAD_FRAME].reshape(-1, VAD_FRAME)
        return np.array([float(self._vad(self._torch.from_numpy(frame), RATE).item()) >= SPEECH_PROB
                         for frame in frames], dtype=bool)

    def speech(self, audio: np.ndarray) -> np.ndarray:
        """The clip's speech as fbank rows, FRAME_S of it per row."""
        self.warm_up()
        audio = np.ascontiguousarray(audio, dtype=np.float32).ravel()
        rows = fbank(audio)
        return rows[spoken(len(rows), self.voiced(audio))]

    def sign(self, rows: np.ndarray) -> np.ndarray:
        """The signature (length 1) of a stretch of speech."""
        self.warm_up()
        rows = (rows - rows.mean(axis=0)).astype(np.float32)[np.newaxis]
        signature = self._session.run(None, {self._input: rows})[0][0].astype(np.float64)
        return signature / max(np.linalg.norm(signature), 1e-9)


def nameable(name: str) -> bool:
    """Whether RMO can keep a voice under `name`."""
    name = " ".join(name.split())
    return bool(NAME.fullmatch(name) and _key(name) and _key(name) not in EVERYONE)


def pieces(rows: np.ndarray) -> list[np.ndarray]:
    """A clip's speech in equal pieces of about PIECE_S, to learn from. None
    from a clip with too little speech to tell whose it is."""
    speech_s = len(rows) * FRAME_S
    return [] if speech_s < TELL_S else np.array_split(rows, max(1, round(speech_s / PIECE_S)))


def named(scores: dict[str, float], match: float = MATCH, lead: float = LEAD) -> tuple[str | None, float]:
    """From how well a voice matches each person RMO knows: the best match's
    name, if it is close enough and clearly ahead of the next, and its score."""
    if not scores:
        return None, 0.0
    (name, best), *rest = sorted(scores.items(), key=lambda item: -item[1])
    ahead = best - rest[0][1] if rest else 1.0
    return (name if best >= match and ahead >= lead else None), best


class Place:
    """Who the voice last named, when and from where, so that a short line a
    moment later keeps that name: when it came from the same direction, and
    its own sound is more like that person than like anyone else RMO knows.
    Only a name the voice itself gave is kept from: a kept name is never
    passed on to the line after it, so one good line can't name a whole
    evening."""

    def __init__(self):
        self._last: tuple[str, float, float | None] | None = None  # who, when their line ended, from where

    def keep(self, heard: Heard, ended: float, degrees: float | None) -> Heard:
        """`heard`, as the voice read a line that ended at `ended`
        (time.monotonic()) and came from `degrees` (to the left of straight
        ahead; None when the chip had no reading). Returned with the last
        named line's name when it is too short to tell by itself and the
        rule above holds; otherwise as it came. What the direction said and
        what the scores said go to the log either way, and with KEEP_NAMES
        off that is all that happens."""
        if heard.name:
            self._last = (heard.name, ended, degrees)
            return heard
        if self._last is None or heard.speech_s >= TELL_S:
            return heard
        name, at, there = self._last
        if ended - at > KEEP_S:
            return heard
        near = None if degrees is None or there is None else abs(degrees - there) <= KEEP_DEG
        ranked = sorted(heard.scores.items(), key=lambda item: -item[1])
        alike = bool(ranked) and ranked[0][0] == name  # too little speech to read: no scores, and nothing kept
        keep = bool(near) and alike
        log.info("a short line %.0fs after %s's: %s; %s: the name %s", ended - at, name,
                 "no direction for both" if near is None else
                 f"from {degrees:+.0f} against {there:+.0f} degrees, {'the same place' if near else 'somewhere else'}",
                 "too little speech to score" if not ranked else
                 f"most like {ranked[0][0]} {ranked[0][1]:.2f}" + (f", then {ranked[1][0]} {ranked[1][1]:.2f}"
                                                                   if len(ranked) > 1 else ""),
                 "is not kept" if not keep else "is kept" if KEEP_NAMES else "would be kept (switched off)")
        return replace(heard, name=name, kept=True) if keep and KEEP_NAMES else heard


def _signature(values) -> np.ndarray | None:
    """A signature from the file, if it is one: SIZE numbers, made length 1."""
    try:
        s = np.asarray(values, dtype=np.float64)
    except (ValueError, TypeError):
        return None
    length = np.linalg.norm(s) if s.shape == (SIZE,) else 0.0
    return s / length if np.isfinite(length) and length > 0 else None


class Voices:
    def __init__(self, path: Path = PATH, reader=None):
        """`reader` finds a clip's speech (`speech`: mono float32 at RATE in,
        a row per FRAME_S of speech out) and reads a stretch of it (`sign`);
        the real one is `Reader`."""
        self.file = People("voices", path)
        self.reader = reader or Reader()
        self.people: dict[str, list[np.ndarray]] = self._load()

    # -- who is speaking -------------------------------------------------------

    def names(self) -> list[str]:
        return list(self.people)

    def score(self, signature: np.ndarray) -> dict[str, float]:
        """How well a signature matches each person: the best of theirs."""
        return {name: max(float(signature @ known) for known in each) for name, each in self.people.items()}

    def hear(self, audio: np.ndarray, among: list[str] | None = None) -> Heard:
        """Whose voice the clip is in, if RMO knows it. Stores nothing.
        `among` are the players of a game, by the names RMO knows their
        voices under: with two or more of them the clip is told apart among
        them only, from less speech and at a lower score (see AMONG_MATCH).
        A clip with AMONG_TELL_S of speech or more always comes with its
        scores; under TELL_S, outside a game, it still gets no name."""
        rows = self.reader.speech(audio)
        speech_s = len(rows) * FRAME_S
        players = tuple(name for name in dict.fromkeys(among or ()) if name in self.people)
        players = players if len(players) >= 2 else ()
        if speech_s < AMONG_TELL_S:  # too little speech to read at all
            return Heard(None, 0.0, speech_s, among=players)
        scores = self.score(self.reader.sign(rows))
        if players:
            name, best = named({player: scores[player] for player in players}, AMONG_MATCH, AMONG_LEAD)
        elif speech_s < TELL_S:  # too short to say whose it is: read only for who it is most like (see `Place`)
            name, best = None, named(scores)[1]
        else:
            name, best = named(scores)
        return Heard(name, best, speech_s, scores, players)

    # -- learning and forgetting -----------------------------------------------

    def learn(self, name: str, clips: list[np.ndarray]) -> tuple[str, list[np.ndarray]]:
        """Learn the voice in `clips` (things one person just said) as `name`.
        Returns how it went, and the signatures `name` had before, for
        `put_back`:
          "ok"
          "no name"            nothing that can be a name
          "too short"          under LEARN_S of speech, or all in one piece
          "mixed"              a piece doesn't match the rest: not one voice
          "known as <other>"   RMO has this voice under another name
          "unlike <name>"      RMO has another voice under this name; to
                               replace it, forget it first
          "full"               no room for another person
        Raises OSError if the file can't be written; nothing is learned then."""
        name = " ".join(name.split())
        if not nameable(name):
            return "no name", []
        parts = [part for clip in clips for part in pieces(self.reader.speech(clip))]
        if len(parts) < 2 or sum(map(len, parts)) * FRAME_S < LEARN_S:
            return "too short", []
        weighed = [len(part) * self.reader.sign(part) for part in parts]
        whole = np.sum(weighed, axis=0)
        for one in weighed:  # each piece against the others put together
            rest = whole - one
            if float(one @ rest) < MATCH * np.linalg.norm(one) * np.linalg.norm(rest):
                return "mixed", []
        new = whole / max(np.linalg.norm(whole), 1e-9)
        mine, scores = self._find(name), self.score(new)
        other = next((who for who, score in scores.items() if who != mine and score >= MATCH), None)
        if other is not None:
            return f"known as {other}", []
        if mine is not None and scores[mine] < MATCH:
            return f"unlike {mine}", []
        if not self.room_for(name):
            return "full", []
        before = self.people.get(mine, [])
        self._save({**self.people, mine or name: (before + [new])[-MAX_EACH:]})
        return "ok", before

    def forget(self, name: str) -> dict[str, list[np.ndarray]]:
        """Forget a person's voice (or everyone's). Returns who was forgotten,
        with their signatures, for `put_back`. Raises OSError if the file
        can't be written; nobody is forgotten then."""
        gone = {known: each for known, each in self.people.items()
                if _key(name) in EVERYONE or _key(known) == _key(name)}
        if gone:
            self._save({known: each for known, each in self.people.items() if known not in gone})
        return gone

    def put_back(self, name: str, before: list[np.ndarray]) -> None:
        """Take back a learning or a forgetting: `name` has the signatures it
        had before (none: RMO doesn't know the voice)."""
        mine = self._find(name) or name
        people = {known: each for known, each in self.people.items() if known != mine}
        self._save({**people, mine: before} if before else people)

    def room_for(self, name: str) -> bool:
        """Whether RMO could keep a voice under `name`: it has one there
        already, or isn't full."""
        return self._find(name) is not None or len(self.people) < MAX_PEOPLE

    def _find(self, name: str) -> str | None:
        """The name RMO has someone under, however it's written now."""
        key = _key(name)
        return next((known for known in self.people if _key(known) == key), None)

    # -- the file --------------------------------------------------------------

    def _load(self) -> dict[str, list[np.ndarray]]:
        """The voices in the file. Anything there that isn't a signature is
        left out: it can't stop RMO at every line, or pass for a better match."""
        people: dict[str, list[np.ndarray]] = {}
        entries = [(name, values) for name, each in self.file.load().items()
                   for values in (each if isinstance(each, list) else [None])]
        for name, values in entries:
            if (signature := _signature(values)) is not None:
                people.setdefault(name, []).append(signature)
        if sum(map(len, people.values())) != len(entries):
            log.error("left out what isn't a voice signature in the people file")
        return people

    def _save(self, people: dict[str, list[np.ndarray]]) -> None:
        """Write `people` as the file's voices, and only then go by them, each
        under the name their record has: what RMO knows and what is on disk
        never differ. OSError if the file couldn't be written."""
        if not self.file.save({name: [[round(float(v), 5) for v in s] for s in each] for name, each in people.items()}):
            raise OSError("couldn't write the people file")
        self.people = self._load()


def in_words(heard: Heard | None, known: list[str]) -> str:
    """What Claude is told with a message: whose voices RMO knows, and what
    this message's voice matched. No match is not "someone else": a person RMO
    knows goes unmatched when they are hard to hear. `heard` is None when the
    voice wasn't checked."""
    if not known:
        return "You know nobody's voice yet."
    voices = f"You know these voices: {', '.join(known)}."
    if heard is None:
        return voices
    if heard.name and heard.kept:
        return (f"{voices} This message was too short to tell by its voice alone, but it sounds most like"
                f" {heard.name} and came from where {heard.name} was speaking a moment before: take it as"
                f" {heard.name}'s voice.")
    if heard.name:
        return f"{voices} This message is in {heard.name}'s voice."
    if heard.too_short:
        return f"{voices} This message was too short to tell whose voice it is."
    if heard.among:
        return (f"{voices} This message's voice couldn't be told apart among the players ({', '.join(heard.among)}):"
                " it may be any of them, or someone else.")
    return f"{voices} This message's voice matches nobody you know."
