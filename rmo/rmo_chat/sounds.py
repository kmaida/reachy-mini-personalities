"""The sounds RMO can play: animal noises and sound effects, one clip each.

Claude writes a tag such as [sound: cow] in a reply (brain.py tells it how,
with the names that are here); the app queues that clip on the speaker where
the tag stands, between the sentences around it. A clip needs no voice, so it
starts at once.

The clips are the .wav files in ../sounds, each named for what Claude writes:
`cow.wav` is [sound: cow], `power up.wav` is [sound: power up].
make_sounds.py made the ones that are there, on this Mac. Any other .wav put
in the folder works the same way the next time RMO starts, whatever its
length, loudness or sample rate, because every clip is made ready the same
way as it is read (`ready`):

  - one channel, at the voice's sample rate
  - nothing below HIGH_PASS_HZ. The robot's speaker can't play much under
    250 Hz (see effects.py), and a rumble nobody hears would still count
    toward how loud the clip is taken to be
  - the silence at both ends cut, at most MAX_S long, with a short fade in
    and out
  - about as loud as RMO's voice (VOICE_RMS, PEAK)
  - a little of the voice's robot effect (ROBOT_FX), so a sound comes out of
    the same tin speaker as the voice instead of a soundboard

A sound RMO has no clip for gets no tag: Claude makes it with RMO's own voice,
in words.
"""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
from scipy.signal import butter, sosfiltfilt

from audio import resample
from effects import robotize
from rmo_tts import SAMPLE_RATE

log = logging.getLogger("rmo.sounds")

FOLDER = Path(__file__).resolve().parent.parent / "sounds"
HIGH_PASS_HZ = 200.0
MAX_S = 4.0
MIN_S = 0.1  # less than this is left after the trim: the file was silence
FADE_S = 0.02
# What counts as silence at either end: this far under the clip's loudest 10 ms.
TRIM_DB = -40.0
# RMO's voice, measured over 220 saved clips of it (2026-12-08): the typical
# loudness of its louder 50 ms stretches was 0.047 (0.036 to 0.066 for 8 clips
# in 10), and its peak 0.30 (0.22 to 0.41). A clip is brought to that
# loudness, then turned down if its peak would pass PEAK: a sound that is
# mostly sharp knocks (typing, drums, fireworks) comes out a little quieter
# than the voice, not clipped. PEAK is twice the voice's loud end, because at
# the voice's own peak those sounds were 6 to 12 dB quieter than it.
VOICE_RMS = 0.05
PEAK = 0.8
# The voice itself has 0.4 (rmo_tts.py). Not judged by ear yet.
ROBOT_FX = 0.2


def name_of(text: str) -> str:
    """A sound's name as it is looked up: "Fire_Truck " is "fire truck"."""
    return " ".join(text.lower().replace("_", " ").replace("-", " ").split())


def _windows(audio: np.ndarray, seconds: float) -> np.ndarray:
    """How loud each stretch of `seconds` is (its RMS)."""
    w = max(1, int(SAMPLE_RATE * seconds))
    n = audio.size // w
    return np.sqrt(np.mean(audio[:n * w].reshape(n, w).astype(np.float64) ** 2, axis=1))


def loudness(audio: np.ndarray) -> float:
    """The typical loudness of a clip's louder stretches: the median over its
    50 ms stretches, leaving out those more than 20 dB under the loudest.
    Zero for a clip with nothing in it."""
    rms = _windows(audio, 0.05)
    if rms.size == 0 or rms.max() <= 0:
        return 0.0
    return float(np.median(rms[rms >= rms.max() * 0.1]))


def trim(audio: np.ndarray) -> np.ndarray:
    """The clip without the silence before its first sound and after its last."""
    rms = _windows(audio, 0.01)
    if rms.size == 0 or rms.max() <= 0:
        return audio[:0]
    w = int(SAMPLE_RATE * 0.01)
    heard = np.flatnonzero(rms >= rms.max() * 10 ** (TRIM_DB / 20))
    return audio[heard[0] * w:(heard[-1] + 1) * w]


def ready(audio: np.ndarray, rate: int) -> np.ndarray:
    """A clip as RMO plays it: float32 at SAMPLE_RATE. Empty if it was silence."""
    x = np.asarray(audio, dtype=np.float32)
    if x.ndim == 2:
        x = x.mean(axis=1)
    x = resample(x, rate, SAMPLE_RATE)
    if x.size <= 64:  # too short to filter, and far too short to hear
        return x[:0]
    x = sosfiltfilt(butter(4, HIGH_PASS_HZ, "highpass", fs=SAMPLE_RATE, output="sos"), x).astype(np.float32)
    x = trim(x)[:int(MAX_S * SAMPLE_RATE)]
    if x.size < MIN_S * SAMPLE_RATE:
        return x[:0]
    fade = np.linspace(0.0, 1.0, int(FADE_S * SAMPLE_RATE), dtype=np.float32)
    x[:fade.size] *= fade
    x[-fade.size:] *= fade[::-1]
    x = x * (VOICE_RMS / loudness(x))
    x = x * min(1.0, PEAK / float(np.max(np.abs(x))))
    return robotize(x, SAMPLE_RATE, ROBOT_FX)


def load(folder: Path = FOLDER) -> dict[str, np.ndarray]:
    """Every clip in the folder, by name, ready to play at SAMPLE_RATE."""
    import soundfile

    clips: dict[str, np.ndarray] = {}
    for path in sorted(folder.glob("*.wav")):
        try:
            clip = ready(*soundfile.read(path, dtype="float32"))
        except Exception as e:  # one bad file doesn't cost RMO the rest, or its start
            log.warning("couldn't read the sound %s (%s)", path.name, e)
            continue
        if clip.size == 0:
            log.warning("the sound %s is silence: left out", path.name)
            continue
        clips[name_of(path.stem)] = clip
    return clips
