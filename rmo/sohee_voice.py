"""Try Sohee, the conversation app's Korean voice, run locally on this Mac.

Pollen's hosted service always tells the model the text is English, so Sohee
sounds native in English. Running Qwen3-TTS here lets us change that:
  - language: "korean" reads the English text the way a Korean speaker would
  - style: an instruction for how to speak (the 1.7B model follows these)
  - pitch: raised afterward, for a younger sound

Model: mlx-community/Qwen3-TTS-12Hz-1.7B-CustomVoice-bf16 (about 4 GB, from
the Hugging Face cache; downloaded on first use).

Usage (from personalities/rmo):
    uv run sohee_voice.py                    # default combinations, Mac speakers
    uv run sohee_voice.py --robot            # through the robot's speaker
    uv run sohee_voice.py --langs korean --styles child_zh --pitches 0,2,3
    uv run sohee_voice.py --line "Armo knows this one!"
    uv run sohee_voice.py --announce         # say each clip's number before playing it
    uv run sohee_voice.py --clone            # copy the voice in voice/reference.wav
    uv run sohee_voice.py --rmo --robot --line "Hi! Armo is here."   # RMO's chosen voice
    uv run sohee_voice.py --list

Every clip gets a number, so you can say which one you liked. Clips are saved
to voice_samples/sohee/ (gitignored) and reused on later runs.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
import time
from pathlib import Path

import numpy as np

from audio import LocalSpeaker, RobotSpeaker
from accent import accentuate
from effects import crush, robotize

ROOT = Path(__file__).resolve().parent
SAMPLES = ROOT / "voice_samples" / "sohee"
MODEL = "mlx-community/Qwen3-TTS-12Hz-1.7B-CustomVoice-bf16"
# --clone: copies the voice in voice/reference.wav (a line the user liked) on every
# sentence, instead of asking for a child's voice each time.
CLONE_MODEL = "mlx-community/Qwen3-TTS-12Hz-1.7B-Base-bf16"
REFERENCE_WAV = ROOT / "voice" / "reference.wav"
REFERENCE_TXT = ROOT / "voice" / "reference.txt"
SPEAKER = "Sohee"

STYLES = {
    "none": None,
    "child_en": "Speak like a cheerful, playful young child: bright, high and bouncy, full of wonder.",
    # The model was trained mostly on Chinese instructions, so it may follow these more closely.
    # "Speak in an innocent, cute child's voice: higher pitch, lively and playful."
    "child_zh": "用天真可爱的小孩子语气说话，音调偏高，活泼俏皮。",
    # "A cute, high, childlike voice, a little sweet, with lots of rise and fall."
    "cute_zh": "可爱稚嫩的童声，音调偏高，略带撒娇，起伏明显。",
    # Written in Korean, to keep the model thinking in Korean while it reads English.
    # "Speak brightly and cutely, like a young child, with a slightly higher voice."
    "child_ko": "어린아이처럼 밝고 귀엽게, 조금 높은 목소리로 말해 주세요.",
    # Names an age, so the voice has less room to drift toward an adult.
    # "The voice of a seven-year-old little girl: innocent and cute, high pitch, full of
    # curiosity, from start to finish."
    # Child style plus a heavy Korean accent in English, in Chinese and in Korean.
    # "...speaks English with a heavy Korean accent; L and R sound alike."
    "child_accent_zh": "用天真可爱的小孩子语气说话，音调偏高，活泼俏皮。说英语时带有浓重的韩国口音，L和R的发音听起来很像。",
    # "Speak brightly and cutely like a young child, in English with a strong Korean accent."
    "child_accent_ko": "어린아이처럼 밝고 귀엽게, 한국어 억양이 아주 강한 영어로 말해 주세요.",
    "girl7_zh": "七岁小女孩的声音，天真可爱，音调偏高，充满好奇，从头到尾都保持童声。",
}
DEFAULT_LANGS = ["korean", "english"]
DEFAULT_STYLES = ["none", "child_en", "child_zh"]
DEFAULT_PITCHES = [0.0]

# RMO's chosen voice, picked by ear on the robot (2026-12-06):
#   - clone the weather line in voice/reference.wav (a childlike Sohee clip)
#   - Korean language setting, which keeps the accent
#   - randomness 0.6, which drifted least with cloning
#   - "lr" accent: L syllables in Korean letters, R rarely (accent.py)
#   - robot effect 0.4 (effects.robotize); digital roughness was rejected as harsh
RMO_VOICE = {
    "clone": True,
    "temperature": 0.6,
    "langs": "korean",
    "styles": "none",
    "accent": "lr",
    "robot_fx": "0.4",
    "crush": "0",
    "pitches": "0",
}

# Sentences whose median pitch falls outside this range get remade. Measured on
# clips the user judged: good sentences sat at 220-280 Hz; a screamed one at 343 Hz.
PITCH_RANGE = (190, 320)
PITCH_TARGET = 250
MAX_TRIES = 4

# Written "Armo", not "RMO", so the voice says "Ar-mo" instead of spelling R-M-O.
LINES = [
    "Hello, friends! Armo is awake and ready to help!",
    "Today it will be sunny and seventy-two degrees. Beep boop, a very good day for outside!",
    "Hmm. Armo is not sure about that one. Let me look it up for you.",
]


class Sohee:
    def __init__(self, temperature: float | None = None):
        from mlx_audio.tts.utils import load_model

        self.model = load_model(MODEL)
        # None means the model's default (0.9). Lower varies less from sentence to sentence.
        self.temperature = temperature

    def synth_sentences(self, text: str, language: str, style: str, guard: bool = True) -> tuple[np.ndarray, int, bool]:
        """Make each sentence on its own and join them, so the voice can't drift
        over a long line. Returns (audio, sample_rate, all_from_cache)."""
        parts = [p for p in re.split(r"(?<=[.!?])\s+", text.strip()) if p]
        gap = np.zeros(int(24000 * 0.18), dtype=np.float32)
        chunks, all_cached = [], True
        for i, part in enumerate(parts):
            audio, sr, cached = self.synth_guarded(part, language, style) if guard else self.synth(part, language, style)
            all_cached &= cached
            chunks += [gap, audio] if i else [audio]
        return np.concatenate(chunks), 24000, all_cached

    def synth_guarded(self, text: str, language: str, style: str) -> tuple[np.ndarray, int, bool]:
        """Remake a sentence whose pitch drifted out of the child range: too high
        sounded like screaming, too low like an adult woman. Keeps the closest try."""
        best, all_cached = None, True
        for attempt in range(MAX_TRIES):
            audio, sr, cached = self.synth(text, language, style, attempt)
            all_cached &= cached
            f0 = median_pitch(audio, sr)
            if PITCH_RANGE[0] <= f0 <= PITCH_RANGE[1]:
                return audio, sr, all_cached
            off = abs(f0 - PITCH_TARGET)
            if best is None or off < best[0]:
                best = (off, audio, sr)
            print(f"      remaking ({f0:.0f} Hz, outside {PITCH_RANGE[0]}-{PITCH_RANGE[1]}): {text[:50]}")
        return best[1], best[2], all_cached

    def synth(self, text: str, language: str, style: str, attempt: int = 0) -> tuple[np.ndarray, int, bool]:
        """Return (audio, sample_rate, from_cache)."""
        tag = f"|try{attempt}" if attempt else ""
        if self.temperature is not None:
            tag += f"|t{self.temperature:g}"
        key = hashlib.sha1(f"{MODEL}|{language}|{STYLES[style]}|{text}{tag}".encode()).hexdigest()[:16]
        path = SAMPLES / f"{language}-{style}-{key}.npy"
        if path.exists():
            return np.load(path), 24000, True
        results = list(self.model.generate_custom_voice(
            text=text, speaker=SPEAKER, language=language, instruct=STYLES[style],
            temperature=self.temperature,
        ))
        audio = np.concatenate([np.array(r.audio, dtype=np.float32) for r in results])
        SAMPLES.mkdir(parents=True, exist_ok=True)
        np.save(path, audio)
        return audio, results[0].sample_rate, False


class SoheeClone(Sohee):
    """Same interface as Sohee; `style` is ignored, the voice comes from the sample."""

    def __init__(self, temperature: float | None = None, reference: Path = REFERENCE_WAV):
        from mlx_audio.tts.utils import load_model
        from mlx_audio.utils import load_audio

        self.model = load_model(CLONE_MODEL)
        self.temperature = temperature
        self.ref_audio = load_audio(str(reference), sample_rate=24000)
        self.ref_text = reference.with_suffix(".txt").read_text().strip()
        self.ref_id = hashlib.sha1(reference.read_bytes()).hexdigest()[:8]

    def synth(self, text: str, language: str, style: str, attempt: int = 0) -> tuple[np.ndarray, int, bool]:
        tag = f"|try{attempt}" if attempt else ""
        if self.temperature is not None:
            tag += f"|t{self.temperature:g}"
        key = hashlib.sha1(f"{CLONE_MODEL}|{self.ref_id}|{language}|{text}{tag}".encode()).hexdigest()[:16]
        path = SAMPLES / f"clone-{language}-{key}.npy"
        if path.exists():
            return np.load(path), 24000, True
        results = list(self.model.generate(
            text=text, ref_audio=self.ref_audio, ref_text=self.ref_text,
            lang_code=language, temperature=self.temperature,
        ))
        audio = np.concatenate([np.array(r.audio, dtype=np.float32) for r in results])
        SAMPLES.mkdir(parents=True, exist_ok=True)
        np.save(path, audio)
        return audio, results[0].sample_rate, False


def median_pitch(audio: np.ndarray, sr: int) -> float:
    import librosa

    f0, _, _ = librosa.pyin(audio, fmin=80, fmax=800, sr=sr)
    f0 = f0[~np.isnan(f0)]
    return float(np.median(f0)) if f0.size else 0.0


def pitch_up(audio: np.ndarray, sr: int, semitones: float) -> np.ndarray:
    if not semitones:
        return audio
    import librosa

    return librosa.effects.pitch_shift(audio, sr=sr, n_steps=semitones).astype(np.float32)


def csv(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--langs", default=",".join(DEFAULT_LANGS), help="korean, english, auto, ...")
    ap.add_argument("--styles", default=",".join(DEFAULT_STYLES))
    ap.add_argument("--pitches", default=",".join(f"{p:g}" for p in DEFAULT_PITCHES), help="semitones")
    ap.add_argument("--line", action="append", help="custom line (repeatable); replaces the sample lines")
    ap.add_argument("--lines", type=int, default=1, help="how many sample lines per combination")
    ap.add_argument("--robot", action="store_true", help="play through the robot's speaker")
    ap.add_argument("--accent", default="none", help="respell L/R words in Korean letters: none, light, full (comma list)")
    ap.add_argument("--crush", default="0", help="digital roughness amounts, e.g. 0,0.15,0.3")
    ap.add_argument("--robot-fx", default="0", help="robotic effect amounts, e.g. 0,0.08,0.15")
    ap.add_argument("--clone", action="store_true", help="copy the voice in voice/reference.wav")
    ap.add_argument("--reference", type=Path, default=REFERENCE_WAV, help="sample to clone (its transcript in a .txt beside it)")
    ap.add_argument("--first", type=int, default=1, help="number for the first clip")
    ap.add_argument("--temperature", type=float, help="randomness; model default 0.9, lower varies less")
    ap.add_argument("--no-guard", action="store_true", help="don't remake sentences whose pitch drifted")
    ap.add_argument("--whole", action="store_true", help="make each line in one piece, not sentence by sentence")
    ap.add_argument("--announce", action="store_true", help="say each clip's number out loud before it")
    ap.add_argument("--rmo", action="store_true", help="RMO's chosen voice (see RMO_VOICE); overrides the voice options")
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()
    if args.rmo:
        for name, value in RMO_VOICE.items():
            setattr(args, name, value)

    if args.list:
        for name, text in STYLES.items():
            print(f"style {name}: {text}")
        return

    langs, styles = csv(args.langs), csv(args.styles)
    pitches = [float(p) for p in csv(args.pitches)]
    fxs = [(r, c) for r in (float(v) for v in csv(args.robot_fx)) for c in (float(v) for v in csv(args.crush))]
    bad = [s for s in styles if s not in STYLES]
    if bad:
        sys.exit(f"unknown style(s) {bad}; choose from {list(STYLES)}")
    lines = args.line or LINES[: args.lines]

    print("Loading Qwen3-TTS...")
    tts = SoheeClone(args.temperature, args.reference) if args.clone else Sohee(args.temperature)
    speaker = RobotSpeaker() if args.robot else LocalSpeaker()
    n = args.first - 1
    try:
        for lang in langs:
            for style in styles:
                for text, acc in [(t, a) for t in lines for a in csv(args.accent)]:
                    spoken = accentuate(text, acc)
                    t0 = time.monotonic()
                    if args.whole:
                        audio, sr, cached = tts.synth(spoken, lang, style)
                    else:
                        audio, sr, cached = tts.synth_sentences(spoken, lang, style, guard=not args.no_guard)
                    took = "cached" if cached else f"{time.monotonic() - t0:.1f}s"
                    for p, fx in [(p, fx) for p in pitches for fx in fxs]:
                        n += 1
                        shown = "clone" if args.clone else style
                        extra = (f" pitch +{p:g}" if p else "") + (f" robot {fx[0]:g}" if fx[0] else "")
                        extra += f" crush {fx[1]:g}" if fx[1] else ""
                        extra += f" accent {acc}" if acc != "none" else ""
                        print(f"#{n:<3} {lang:<8} {shown:<9}{extra} [{took}] {spoken}")
                        if args.announce:
                            label, lsr, _ = tts.synth(f"Number {n}.", "english", "none")
                            speaker.play(label, lsr)
                            time.sleep(0.5)
                        speaker.play(crush(robotize(pitch_up(audio, sr, p), sr, fx[0]), sr, fx[1]), sr)
                        time.sleep(0.6)
                time.sleep(0.6)
    finally:
        speaker.close()


if __name__ == "__main__":
    main()
