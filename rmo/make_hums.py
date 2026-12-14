"""Make the clips for RMO's "hmm" (rmo_chat/hum.py): voice/hums/hmm-1.wav and so on.

    cd personalities/rmo && .venv/bin/python make_hums.py            # 40 tries, keep 3
    cd personalities/rmo && .venv/bin/python make_hums.py 80 4

The voice is asked for "Hmm." many times over, and a try is a candidate only
if all of this holds, each measured here, none judged by ear:

  - speech-to-text writes it down as "hmm" and nothing else (not "hmm?"), so
    it is heard as a thinking sound. (That is also what the gate drops if the
    mic ever hears RMO's own: gate.py's `thinking_sound`.)
  - its sound is SOUND_S long: shorter is a grunt, longer holds up the answer
  - its pitch is inside the range a kept take needs (rmo_tts.KEEP_RANGE). The
    reading is rough on a sound this short, but it turns away the shrill ones

The candidates nearest the voice's usual pitch are kept, cut from just before
their first sound to just after their last, with a short fade out. A hum is
made with the mouth closed and comes out about half as loud as RMO's
sentences (0.014 to 0.056 over 40 tries, against 0.036 to 0.066), so a kept
one that is quieter than LOUD is brought up to it, the quiet end of the
voice: not judged by ear, like the rest. Every try
is written to voice/candidates/hums/ with a table of what was measured, so
that someone can listen and swap one in by hand: any .wav in voice/hums, one
channel at 24 kHz, is a hum.
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

import numpy as np

os.environ["RMO_TAKES"] = "0"  # nothing made here is a line of a reply

import soundfile  # noqa: E402

from audio import resample  # noqa: E402
from rmo_chat.hum import FOLDER  # noqa: E402
from rmo_chat.listen import WHISPER_MODEL  # noqa: E402
from rmo_chat.sounds import loudness  # noqa: E402
from rmo_tts import (KEEP_RANGE, LEAD_IN_S, PITCH_TARGET, SAMPLE_RATE, RMOVoice, _loudness, max_duration,  # noqa: E402
                     median_pitch)

TEXT = "Hmm."
SOUND_S = (0.45, 0.85)
# The quiet end of RMO's voice: eight in ten clips of it were 0.036 to 0.066 loud (sounds.py's VOICE_RMS).
LOUD = 0.036
END_DB = -40.0  # the sound has ended where it stays this far under its loudest 10 ms
TAIL_S, FADE_S = 0.06, 0.04
TRIES = Path(__file__).resolve().parent / "voice" / "candidates" / "hums"


def sound_span(audio: np.ndarray) -> tuple[int, int]:
    """Where the sound starts and ends, in samples."""
    rms = _loudness(audio, SAMPLE_RATE)
    heard = np.flatnonzero(rms >= rms.max() * 10 ** (END_DB / 20)) if rms.size and rms.max() > 0 else np.zeros(0, int)
    w = int(SAMPLE_RATE * 0.01)
    return (int(heard[0]) * w, (int(heard[-1]) + 1) * w) if heard.size else (0, 0)


def main(tries: int = 40, keep: int = 3) -> None:
    import mlx_whisper

    voice = RMOVoice()
    voice.warm_up()
    TRIES.mkdir(parents=True, exist_ok=True)
    rows = []
    for i in range(tries):
        audio = np.concatenate(list(voice._chunks(TEXT, max_duration(TEXT))))
        start, end = sound_span(audio)
        heard = mlx_whisper.transcribe(resample(audio, SAMPLE_RATE, 16000), path_or_hf_repo=WHISPER_MODEL,
                                       language="en", condition_on_previous_text=False)["text"].strip()
        clip = audio[max(0, start - int(LEAD_IN_S * SAMPLE_RATE)):end + int(TAIL_S * SAMPLE_RATE)].copy()
        fade = min(clip.size, int(FADE_S * SAMPLE_RATE))
        clip[clip.size - fade:] *= np.linspace(1.0, 0.0, fade, dtype=np.float32)
        row = {"try": i, "heard": heard, "sound_s": round((end - start) / SAMPLE_RATE, 2),
               "pitch": round(median_pitch(audio, SAMPLE_RATE)), "loud": round(loudness(clip), 3) if clip.size else 0.0}
        row["ok"] = (re.fullmatch(r"hm+", re.sub(r"[^a-z?]", "", heard.lower())) is not None and row["loud"] > 0
                     and SOUND_S[0] <= row["sound_s"] <= SOUND_S[1]
                     and KEEP_RANGE[0] <= row["pitch"] <= KEEP_RANGE[1])
        soundfile.write(TRIES / f"try-{i:02d}.wav", clip, SAMPLE_RATE)
        rows.append((row, clip))
        print(json.dumps(row), flush=True)
    good = sorted((r for r in rows if r[0]["ok"]), key=lambda r: abs(r[0]["pitch"] - PITCH_TARGET))[:keep]
    (TRIES / "tries.json").write_text(json.dumps([r for r, _ in rows], indent=1) + "\n")
    if len(good) < keep:
        sys.exit(f"only {len(good)} of {tries} tries were good enough: nothing written to {FOLDER}")
    FOLDER.mkdir(parents=True, exist_ok=True)
    for old in FOLDER.glob("hmm-*.wav"):
        old.unlink()
    for n, (row, clip) in enumerate(good, start=1):
        gain = max(1.0, LOUD / row["loud"])
        soundfile.write(FOLDER / f"hmm-{n}.wav", clip * gain, SAMPLE_RATE, subtype="PCM_16")
        print(f"hmm-{n}.wav is try {row['try']}: {row['sound_s']}s of sound, {row['pitch']} Hz, loudness {row['loud']}"
              f" times {gain:.1f}, peak {float(np.abs(clip).max()) * gain:.2f}")


if __name__ == "__main__":
    main(*(int(a) for a in sys.argv[1:3]))
