"""Try voices for RMO (a BMO-style personality) from OpenAI's speech model, on the robot or the Mac.

OpenAI's speech model takes a voice name plus free-text `instructions` on every
request, so the accent is asked for on each line instead of being forgotten.

Setup: put a key in personalities/.env, shared by every personality (gitignored):
    OPENAI_API_KEY=sk-...
A personalities/rmo/.env, if there is one, wins over the shared file, and a key
already set in the shell wins over both.

Usage (from personalities/rmo):
    uv run rmo_voice.py                     # default voices, Mac speakers
    uv run rmo_voice.py --robot             # through the robot's speaker
    uv run rmo_voice.py --voices coral,sage --styles accent,tiny
    uv run rmo_voice.py --pitch 2           # also raise pitch 2 semitones
    uv run rmo_voice.py --line "Armo is ready to play!"
    uv run rmo_voice.py --list              # show voices and styles

Every clip is saved to voice_samples/rmo/ (gitignored) and reused on later runs,
so replaying a combination doesn't call the API again.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import sys
import time
from pathlib import Path

import numpy as np

from audio import LocalSpeaker, RobotSpeaker

ROOT = Path(__file__).resolve().parent

SAMPLES = ROOT / "voice_samples" / "rmo"
RATE = 24000  # OpenAI "pcm" output: 24 kHz, 16-bit, mono

# All of OpenAI's speech voices, for --list. The defaults are the lighter ones.
ALL_VOICES = ["alloy", "ash", "ballad", "coral", "echo", "fable", "nova", "onyx",
              "sage", "shimmer", "verse", "marin", "cedar"]
DEFAULT_VOICES = ["coral", "shimmer", "nova", "sage"]

BASE = (
    "You are RMO, said \"Ar-mo\": a small, playful, helpful robot. "
    "Speak English with a clear, natural Korean accent, and keep that accent on every word "
    "from the first syllable to the last."
)
STYLES = {
    "accent": BASE + " Bright, cheerful and sing-song, with quick bouncy rhythm.",
    "tiny": BASE + (
        " Make the voice small, high and childlike, like a little robot friend. "
        "Very expressive: big excitement, dramatic gasps, a bit of playful mischief."
    ),
    "soft": BASE + " Gentle, warm and a little dreamy, slightly slower, as if telling a secret.",
}
DEFAULT_STYLES = ["accent", "tiny"]

# Written "Armo", not "RMO", so the voice says "Ar-mo" instead of spelling R-M-O.
LINES = [
    "Hello, friends! Armo is awake and ready to help!",
    "Today it will be sunny and seventy-two degrees. Beep boop, a very good day for outside!",
    "Ooh, good question. The moon is about two hundred thirty-nine thousand miles away. That is far!",
    "Hmm. Armo is not sure about that one. Let me look it up for you.",
]


def load_env() -> None:
    # This folder's .env first, then the shared one; the first value found wins.
    for env in (ROOT / ".env", ROOT.parent / ".env"):
        if not env.exists():
            continue
        for raw in env.read_text().splitlines():
            line = raw.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def synth(client, model: str, voice: str, style: str, text: str) -> tuple[np.ndarray, bool]:
    """Return (audio, from_cache)."""
    key = hashlib.sha1(f"{model}|{voice}|{STYLES[style]}|{text}".encode()).hexdigest()[:16]
    path = SAMPLES / f"{voice}-{style}-{key}.npy"
    if path.exists():
        return np.load(path), True
    resp = client.audio.speech.create(
        model=model, voice=voice, input=text, instructions=STYLES[style], response_format="pcm",
    )
    audio = np.frombuffer(resp.content, dtype=np.int16).astype(np.float32) / 32768.0
    SAMPLES.mkdir(parents=True, exist_ok=True)
    np.save(path, audio)
    return audio, False


def pitch_up(audio: np.ndarray, semitones: float) -> np.ndarray:
    if not semitones:
        return audio
    import librosa

    return librosa.effects.pitch_shift(audio, sr=RATE, n_steps=semitones).astype(np.float32)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--voices", default=",".join(DEFAULT_VOICES))
    ap.add_argument("--styles", default=",".join(DEFAULT_STYLES))
    ap.add_argument("--line", action="append", help="custom line (repeatable); replaces the sample lines")
    ap.add_argument("--lines", type=int, default=2, help="how many sample lines per combination")
    ap.add_argument("--pitch", type=float, default=0.0, help="semitones to raise pitch afterward")
    ap.add_argument("--model", default="gpt-4o-mini-tts")
    ap.add_argument("--robot", action="store_true", help="play through the robot's speaker")
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()

    if args.list:
        print("voices:", ", ".join(ALL_VOICES))
        for name, text in STYLES.items():
            print(f"\nstyle {name}:\n  {text}")
        return

    voices = [v.strip() for v in args.voices.split(",") if v.strip()]
    styles = [s.strip() for s in args.styles.split(",") if s.strip()]
    bad = [s for s in styles if s not in STYLES]
    if bad:
        sys.exit(f"unknown style(s) {bad}; choose from {list(STYLES)}")
    lines = args.line or LINES[: args.lines]

    load_env()
    if not os.environ.get("OPENAI_API_KEY"):
        sys.exit(f"No OPENAI_API_KEY. Add it to {ROOT.parent / '.env'} as OPENAI_API_KEY=sk-...")

    from openai import OpenAI

    client = OpenAI()

    speaker = RobotSpeaker() if args.robot else LocalSpeaker()

    try:
        for voice in voices:
            for style in styles:
                label = f"{voice} / {style}" + (f" / pitch +{args.pitch:g}" if args.pitch else "")
                print(f"\n=== {label}")
                for text in lines:
                    t0 = time.monotonic()
                    audio, cached = synth(client, args.model, voice, style, text)
                    took = "cached" if cached else f"{time.monotonic() - t0:.1f}s"
                    print(f"  [{took}] {text}")
                    speaker.play(pitch_up(audio, args.pitch), RATE)
                    time.sleep(0.3)
                time.sleep(0.8)
    finally:
        speaker.close()


if __name__ == "__main__":
    main()
