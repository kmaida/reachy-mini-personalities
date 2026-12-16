"""Local evidence for a second listen. Never pass a revision back through Gate."""

import logging
import re
import subprocess
from collections import deque
from dataclasses import dataclass
from enum import IntEnum

import numpy as np

from .ambient import HELPER
from .ear import asks_to_listen
from .gate import (
    asks_to_look,
    has_name,
    nap_command,
    not_you,
    only_name,
    stop_dancing,
    thinking_sound,
)
from .listen import RATE, Listener, Turn, Written, too_many_words


class Sound(IntEnum):
    UNKNOWN = 0
    SPEECH = 1
    MUSIC = 2
    EVENT = 3


def evidence(turn: Turn) -> Sound:
    """One window ending just after the last voiced frame, including any pauses.
    The independent helper has no network client, file output or microphone."""
    size = 16384
    end = min(len(turn.audio), round((turn.speech_end - turn.started + .12) * RATE))
    if end <= 0:
        return Sound.UNKNOWN
    samples = np.zeros(size, dtype=np.float32)
    window = turn.audio[max(0, end - size):end]
    samples[:len(window)] = window
    try:
        result = subprocess.run([HELPER.with_name("turn-sound"), "--context"],
                                input=samples.tobytes(), stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, env={}, timeout=.45, check=True)
        return Sound(result.stdout[0]) if len(result.stdout) == 1 else Sound.UNKNOWN
    except (OSError, ValueError, subprocess.SubprocessError):
        return Sound.UNKNOWN


def retry(turn: Turn, first: Written) -> Written | None:
    if not turn.reviewed:
        turn.reviewed = True
        try:
            # The first pass already loaded this Whisper model. No family/name
            # prompt, no temperature sampling and no extra fallback decodes.
            turn.alternative = Listener._write_down(turn.audio, None, greedy=True)
            first.tries += turn.alternative.tries
        except Exception:  # noqa: BLE001 - optional decoding must leave the first reading intact
            return None
    return turn.alternative


def incidental(turn: Turn, text: str) -> bool:
    """Only resume over a failed filler if both local checks corroborate it."""
    if not (isinstance(text, Written) and text.failed and turn.interrupted
            and turn.voiced_s <= .85 and turn.name_in is None
            and re.fullmatch(r"(?:ha|heh)(?:[ ,.-]*(?:ha|heh)){0,3}[.!?, ]*", text, re.IGNORECASE)):
        return False
    if evidence(turn) != Sound.EVENT:
        return False
    other = retry(turn, text)
    return other is not None and str(other) == ""


# A second decode can repair one word in a longer sentence. Never rewrite
# instructions involving devices, stored information, negation or quantities.
_PROTECTED = re.compile(
    r"\d|\b(?:no|not|never|don't|stop|cancel|start|set|timer|remind\w*|alarm|forget|remember|"
    r"save|delete|tell|message|learn|send|search|look|see|show|picture|camera|listen|hear|"
    r"record|sound|noise|sleep|wake|yes|zero|one|two|three|four|five|six|seven|eight|nine|ten)\b|n't\b", re.IGNORECASE)
_WORD = re.compile(r"[\w']+")


def protected(text: str) -> bool:
    return bool(_PROTECTED.search(text) or asks_to_look(text) or asks_to_listen(text)
                or nap_command(text) or not_you(text) or stop_dancing(text)
                or thinking_sound(text) or only_name(text))


def correction(first: Written, other: Written | None, seconds: float, margin: float) -> str:
    if (not other or other.failed or other.score is None or first.score is None
            or other.score < max(-.65, first.score + margin) or too_many_words(other, seconds)
            or protected(first) or protected(other) or has_name(first) != has_name(other)):
        return first
    before = list(_WORD.finditer(first))
    after = _WORD.findall(other)
    if len(before) < 3 or len(before) != len(after):
        return first
    changes = [(a, b) for a, b in zip(before, after) if a[0].lower() != b.lower()]
    if len(changes) != 1:
        return first
    old, new = changes[0]
    if old.start() == before[0].start() or has_name(old[0]) or has_name(new):
        return first
    revised = first[:old.start()] + new + first[old.end():]
    if protected(revised) or has_name(revised) != has_name(first):
        return first
    return Written(revised, first.tries)


@dataclass
class HearingStats:
    """Session totals for admitted conversation turns. No per-turn history."""

    turns: int = 0
    transcript_ms: int = 0
    spoken: int = 0
    first_voice_ms: int = 0
    retries: int = 0
    higher_score: int = 0
    edits: int = 0
    comparisons: int = 0
    disagreements: int = 0
    interruptions: int = 0
    resumed: int = 0

    def report(self):
        if self.turns:
            logging.getLogger("rmo.hearing").info(
                "hearing totals turns=%d mean_transcript_ms=%d spoken=%d mean_first_voice_ms=%s "
                "retries=%d higher_score=%d edits=%d comparisons=%d disagreements=%d interruptions=%d resumed=%d",
                self.turns, round(self.transcript_ms / self.turns), self.spoken,
                round(self.first_voice_ms / self.spoken) if self.spoken else "NA",
                self.retries, self.higher_score, self.edits, self.comparisons, self.disagreements,
                self.interruptions, self.resumed,
            )


class Hearing:
    """Keep several recent answered positions, never identities or transcripts."""

    def __init__(self):
        self.stats = HearingStats()
        self.places = deque(maxlen=12)

    def answered(self, turn: Turn, where) -> None:
        if isinstance(where, tuple) and where[1] >= 3:
            self.places.append((turn.speech_end, where[0]))

    def review(self, turn: Turn, text: str, where) -> str:
        if not isinstance(text, Written) or text.score is None or text.doubtful_name:
            return text
        distance = None
        if self.places and isinstance(where, tuple) and where[1] >= 3:
            distance = min((abs(where[0] - angle) for at, angle in self.places
                            if 0 <= turn.started - at <= 30), default=None)
        noisy = (turn.loud_db is not None and turn.room_db is not None
                 and turn.loud_db - turn.room_db < 10)
        # A new direction merits another listen, never exclusion. An established
        # direction can support a correction but cannot rescue a poor decode.
        threshold = -.8
        if noisy or (distance is not None and distance >= 40):
            threshold = -.55
        if turn.interrupted:
            threshold = -.45
        if (not text.failed and text.score > threshold) or len(_WORD.findall(text)) < 3 or protected(text):
            return text
        self.stats.retries += 1
        other = retry(turn, text)
        if not other or other.score is None:
            return text
        self.stats.higher_score += int(other.score > text.score)
        margin = .15 if distance is not None and distance <= 12 else .20
        revised = correction(text, other, len(turn.audio) / RATE, margin)
        # Only launch SoundAnalysis if its stricter margin could change the choice.
        if revised is text:
            return text
        if other.score < text.score + .40:
            sound = evidence(turn)
            background = sound in (Sound.MUSIC, Sound.EVENT)
            if sound != Sound.UNKNOWN and turn.yamnet_background is not None:
                self.stats.comparisons += 1
                self.stats.disagreements += int(background != turn.yamnet_background)
            if background or (sound == Sound.UNKNOWN and turn.yamnet_background):
                return text
        self.stats.edits += 1
        return revised
