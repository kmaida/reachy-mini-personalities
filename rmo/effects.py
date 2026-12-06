"""A faint robotic color for RMO's voice: just enough to not sound 100% human.

Two effects, mixed in quietly under the clean voice:
  - a short metallic comb filter (a few milliseconds of feedback delay), like a
    small tin speaker resonating
  - a low ring-modulation buzz, the classic robot-voice effect, kept very quiet

`amount` is how much of the effect to blend in: 0 is the clean voice, around
0.15 is faint, 0.45 starts to sound obviously robotic.
"""

from __future__ import annotations

import numpy as np
from scipy.signal import lfilter

# Tuned for the robot's small speaker, which can't play much below ~250 Hz:
# lower settings (a 220 Hz ring, a 55 Hz buzz) were inaudible on it.
COMB_DELAY_S = 0.002  # ~500 Hz resonance: a bright, tinny ring, too short to hear as an echo
COMB_FEEDBACK = 0.55
RING_HZ = 110.0


def robotize(audio: np.ndarray, sr: int, amount: float) -> np.ndarray:
    if amount <= 0 or audio.size == 0:
        return audio
    x = audio.astype(np.float32)
    d = max(1, int(sr * COMB_DELAY_S))
    a = np.zeros(d + 1, dtype=np.float32)
    a[0], a[d] = 1.0, -COMB_FEEDBACK
    comb = lfilter([1.0], a, x).astype(np.float32)
    comb *= np.max(np.abs(x)) / (np.max(np.abs(comb)) + 1e-9)
    t = np.arange(x.size, dtype=np.float32) / sr
    ring = x * np.sin(2 * np.pi * RING_HZ * t).astype(np.float32)
    wet = 0.7 * comb + 0.3 * ring
    out = (1 - amount) * x + amount * wet
    peak = np.max(np.abs(out))
    return (out * (np.max(np.abs(x)) / peak) if peak > 0 else out).astype(np.float32)


# Digital roughness (a "bitcrusher"). Tried for RMO and rejected: its fizz was
# harsh on the robot's speaker. Kept for other personalities.
# Fewer loudness steps, like 8-bit game audio,
# and samples held longer, like a low sample rate. Adds fizz and grit that a small
# speaker plays well.
CRUSH_BITS = 6
CRUSH_RATE_HZ = 8000


def crush(audio: np.ndarray, sr: int, amount: float) -> np.ndarray:
    if amount <= 0 or audio.size == 0:
        return audio
    x = audio.astype(np.float32)
    hold = max(1, round(sr / CRUSH_RATE_HZ))
    held = np.repeat(x[::hold], hold)[: x.size]
    levels = 2 ** (CRUSH_BITS - 1)
    peak = np.max(np.abs(x)) or 1.0
    crushed = np.round(held / peak * levels) / levels * peak
    out = (1 - amount) * x + amount * crushed
    p = np.max(np.abs(out))
    return (out * (peak / p) if p > 0 else out).astype(np.float32)
