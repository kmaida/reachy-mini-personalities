"""Make the clips for RMO's waiting line (rmo_chat/hum.py): voice/waits/just-a-second.wav and so on.

    cd personalities/rmo && .venv/bin/python make_waits.py        # 16 tries a line
    cd personalities/rmo && .venv/bin/python make_waits.py 24

Each of LINES is asked of the voice many times over, and a try is a candidate
only if all of this holds, each measured here, none judged by ear:

  - speech-to-text writes down the line's own words and nothing else
  - its sound is SOUND_S long: the answer may have to wait behind it, and a
    clip on the speaker makes the voice take the slower way with the first
    sentence (rmo_tts.py's `say`), so it has to be short
  - its pitch is inside the range a kept take needs (rmo_tts.KEEP_RANGE)
  - it sounds like RMO: by the app's own voice model (rmo_chat/voices.py) it
    is no less like the short lines RMO has kept takes of (voice/takes/)
    than nine in ten of those are like each other. A short shout often
    comes out as someone else: all 12 tries of "Hang on!" read 0.48 or less
    where RMO's own lines read 0.74, and the owner heard it at once
    (2026-12-18). Without kept takes on this Mac nothing is made.

For each line the candidate most like RMO is kept, cut from
just before its first sound to just after its last, with a short fade out,
and brought up to LOUD if it is quieter (make_hums.py says why) or down to
LOUDEST if it is louder: a short shout comes out up to twice as loud as RMO's
sentences. Every try is
written to voice/candidates/waits/ with a table of what was measured, so
that someone can listen and swap one in by hand: any .wav in voice/waits, one
channel at 24 kHz, is a waiting line. None of the lines says "one moment":
RMO's lines for looking something up and for thinking back do.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np

from make_hums import FADE_S, LOUD, TAIL_S, sound_span  # (and no kept takes: nothing made here is a line of a reply)

import soundfile  # noqa: E402

from audio import resample  # noqa: E402
from rmo_chat.hum import WAITS  # noqa: E402
from rmo_chat.listen import WHISPER_MODEL  # noqa: E402
from rmo_chat.sounds import loudness  # noqa: E402
from rmo_chat.voices import RATE, Reader  # noqa: E402
from takes import FOLDER as TAKES  # noqa: E402
from rmo_tts import KEEP_RANGE, LEAD_IN_S, SAMPLE_RATE, RMOVoice, max_duration, median_pitch  # noqa: E402

# (Tried and left out, 2026-12-18: "Still here!", off pitch in all 12 tries; "Hang on!", not like RMO in any of
# 12; "Still thinking!", no try of 16 that passed everything.)
LINES = ["Just a second!", "Almost there!", "Working on it!"]
SOUND_S = (0.45, 1.1)
LOUDEST = 0.066  # the loud end of RMO's voice (sounds.py's VOICE_RMS: eight in ten clips were 0.036 to 0.066)
TRIES = Path(__file__).resolve().parent / "voice" / "candidates" / "waits"


def words(text: str) -> str:
    return re.sub(r"[^a-z ]", "", text.lower()).strip()


class LikeRMO:
    """How like RMO's own short lines a clip sounds: its voice signature
    against that of all the kept takes together. `floor` is what nine in
    ten of the takes reach against the rest."""

    def __init__(self):
        self.reader = Reader()
        takes = (np.load(path).astype(np.float32) / 32767.0 for path in sorted(TAKES.glob("*/*.npy")))  # as takes.py keeps them
        signs = [s for s in (self._sign(take, SAMPLE_RATE) for take in takes) if s is not None]
        if len(signs) < 20:
            sys.exit(f"only {len(signs)} kept takes in {TAKES}: too few to say what RMO sounds like")
        total = np.sum(signs, axis=0)
        rest = sorted(float(s @ ((total - s) / np.linalg.norm(total - s))) for s in signs)
        self.all, self.floor = total / np.linalg.norm(total), rest[len(rest) // 10]

    def _sign(self, audio: np.ndarray, rate: int) -> np.ndarray | None:
        rows = self.reader.speech(resample(np.asarray(audio, dtype=np.float32), rate, RATE))
        return self.reader.sign(rows) if len(rows) >= 20 else None  # under 0.2 s of speech says nothing

    def __call__(self, audio: np.ndarray) -> float:
        sign = self._sign(audio, SAMPLE_RATE)
        return 0.0 if sign is None else float(sign @ self.all)


def main(tries: int = 16) -> None:
    import mlx_whisper

    like = LikeRMO()
    print(f"like RMO: {like.floor:.2f} or more", flush=True)
    voice = RMOVoice()
    voice.warm_up()
    TRIES.mkdir(parents=True, exist_ok=True)
    rows, kept = [], {}
    for text in LINES:
        name = words(text).replace(" ", "-")
        for i in range(tries):
            audio = np.concatenate(list(voice._chunks(text, max_duration(text))))
            start, end = sound_span(audio)
            heard = mlx_whisper.transcribe(resample(audio, SAMPLE_RATE, 16000), path_or_hf_repo=WHISPER_MODEL,
                                           language="en", condition_on_previous_text=False)["text"].strip()
            clip = audio[max(0, start - int(LEAD_IN_S * SAMPLE_RATE)):end + int(TAIL_S * SAMPLE_RATE)].copy()
            fade = min(clip.size, int(FADE_S * SAMPLE_RATE))
            clip[clip.size - fade:] *= np.linspace(1.0, 0.0, fade, dtype=np.float32)
            row = {"line": text, "try": i, "heard": heard, "sound_s": round((end - start) / SAMPLE_RATE, 2),
                   "pitch": round(median_pitch(audio, SAMPLE_RATE)), "loud": round(loudness(clip), 3) if clip.size else 0.0,
                   "like": round(like(clip), 2)}
            row["ok"] = (words(heard) == words(text) and row["loud"] > 0 and SOUND_S[0] <= row["sound_s"] <= SOUND_S[1]
                         and KEEP_RANGE[0] <= row["pitch"] <= KEEP_RANGE[1] and row["like"] >= like.floor)
            soundfile.write(TRIES / f"{name}-{i:02d}.wav", clip, SAMPLE_RATE)
            rows.append(row)
            print(json.dumps(row), flush=True)
            best = kept.get(name)
            if row["ok"] and (best is None or row["like"] > best[0]["like"]):
                kept[name] = (row, clip)
    (TRIES / "tries.json").write_text(json.dumps(rows, indent=1) + "\n")
    WAITS.mkdir(parents=True, exist_ok=True)
    for old in WAITS.glob("*.wav"):
        old.unlink()
    for name, (row, clip) in kept.items():
        gain = LOUD / row["loud"] if row["loud"] < LOUD else LOUDEST / row["loud"] if row["loud"] > LOUDEST else 1.0
        soundfile.write(WAITS / f"{name}.wav", clip * gain, SAMPLE_RATE, subtype="PCM_16")
        print(f"{name}.wav is try {row['try']}: {row['sound_s']}s of sound, {row['pitch']} Hz, like RMO {row['like']},"
              f" loudness {row['loud']} times {gain:.1f}, peak {float(np.abs(clip).max()) * gain:.2f}")
    missing = [text for text in LINES if words(text).replace(" ", "-") not in kept]
    if missing:
        print(f"no try was good enough for: {', '.join(missing)}")
    if not kept:
        sys.exit(f"nothing written to {WAITS}")


if __name__ == "__main__":
    main(*(int(a) for a in sys.argv[1:2]))
