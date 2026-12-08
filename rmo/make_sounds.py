"""Make the clips RMO plays for [sound: ...] (rmo_chat/sounds.py), on this Mac.

    .venv/bin/python make_sounds.py              every sound below that has no clip yet
    .venv/bin/python make_sounds.py cow laser    these again, replacing their clips
    .venv/bin/python make_sounds.py narwhal --describe "A narwhal clicking and whistling under water"
                                                 a sound that isn't below, from a description
    --take 3        another try at it (a different random start)
    --seconds 2     how long a clip to ask for (whole seconds)
    --play          play each clip on this Mac's speakers as it is made

A clip is sounds/<name>.wav, and RMO has it the next time it starts. Stop RMO
first on a Mac that is short of memory: the model takes about 3 GB while this
runs.

Two kinds of sound:

  - RECORDED-LIKE sounds (animals, weather, machines) come from Stable Audio 3
    small SFX, Stability AI's text-to-sound model, run here through mlx-audio
    (mlx-community/stable-audio-3-small-sfx, 3.5 GB, in the Hugging Face cache;
    Stability AI Community License and Gemma terms). It makes a clip in about
    a tenth of a second. Nothing is recorded from anywhere, and nothing leaves
    this Mac.
  - GAME sounds (beeps, a laser, a coin) are a few tones each, worked out in
    code below: the same every time, and they need no model.

The model's tries differ a lot: one take of "a sheep" is a sheep and the next
is nearer a duck. The take beside each description is one that two outside
listening models each named correctly without being told what it was, hearing
it as RMO plays it (see "Sounds" in the README). A new sound has had no such
check: listen to it with --play, and try another --take if it is off.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable

import numpy as np
import soundfile

from audio import resample
from rmo_chat.sounds import FOLDER, SAMPLE_RATE, name_of, ready, trim

MODEL = "mlx-community/stable-audio-3-small-sfx"

# name: (what the model is asked for, seconds, the take that was kept)
MADE: dict[str, tuple[str, int, int]] = {
    # Animals
    "cow": ("A single cow mooing loudly, close up, clean recording", 3, 0),
    "sheep": ("A sheep bleating baa, close up, clean recording", 2, 1),
    "goat": ("A goat bleating, close up, clean recording", 2, 0),
    "pig": ("Pig grunting and oinking in a barn, isolated, no background", 3, 2),
    "horse": ("A horse neighing and whinnying, close up, clean recording", 3, 0),
    "rooster": ("A rooster crowing cock-a-doodle-doo, clean recording", 3, 0),
    "chicken": ("A hen clucking, close up, clean recording", 3, 2),
    "duck": ("A duck quacking several times, close up, clean recording", 2, 1),
    "dog": ("A dog barking twice, close up, clean recording", 2, 0),
    "cat": ("A cat meowing, close up, clean recording", 2, 0),
    "purr": ("Cat purring, close microphone, isolated, no background", 3, 6),
    "lion": ("Lion roar", 3, 4),
    "elephant": ("An elephant trumpeting loudly, clean recording", 3, 2),
    "wolf": ("A lone wolf howling at night", 4, 0),
    "owl": ("An owl hooting hoo hoo, clean recording", 3, 0),
    "frog": ("A bullfrog croaking ribbit ribbit by a pond", 3, 1),
    "bee": ("A bee buzzing close to the microphone", 3, 1),
    "cricket": ("Cricket sound effect, silence joke", 3, 7),
    "bird": ("A songbird chirping and tweeting, clean recording", 3, 0),
    "crow": ("Crow caw", 2, 4),
    "dinosaur": ("A huge dinosaur roaring, movie monster roar", 3, 2),
    # Weather, machines, things around the house
    "thunder": ("A loud crack of thunder", 4, 0),
    "wind": ("Strong wind howling and whistling", 4, 1),
    "train": ("A steam train whistle blowing, choo choo", 3, 0),
    "car horn": ("A car horn honking twice, beep beep", 2, 0),
    "siren": ("A fire truck siren wailing", 4, 0),
    "race car": ("A race car engine revving and speeding past, vroom", 3, 3),
    "helicopter": ("A helicopter flying overhead, rotor blades chopping", 4, 1),
    "doorbell": ("A doorbell ringing ding dong", 2, 0),
    "telephone": ("An old telephone ringing twice", 3, 1),
    "bell": ("A large church bell tolling once", 3, 0),
    "clock": ("Grandfather clock ticking loudly", 3, 2),
    "knock": ("Knocking on a wooden door, knock knock knock", 2, 2),
    "footsteps": ("Footsteps walking on a wooden floor", 3, 2),
    "typing": ("Typing on a keyboard", 3, 1),
    # For stories, games and showing off
    "applause": ("An audience clapping and cheering", 4, 2),
    "drum roll": ("A snare drum roll ending with a cymbal crash", 3, 0),
    "drums": ("Drum beat rock rhythm", 4, 0),
    "fanfare": ("A short triumphant trumpet fanfare, ta-da", 3, 0),
    "sad trombone": ("A sad trombone, wah wah wah wah, failure sound", 3, 1),
    "piano": ("A short happy piano melody", 4, 2),
    "whistle": ("A person whistling a short happy tune", 3, 0),
    "boing": ("Jaw harp boing", 2, 1),
    "fireworks": ("Fireworks crackling and booming", 4, 2),
    "magic": ("A sparkling magic wand chime, twinkling fairy dust", 3, 1),
    "baby laughing": ("Baby laughing and giggling", 3, 1),
    "snore": ("A person snoring loudly", 3, 0),
}

SYNTH_RATE = 48000


def tone(hz: float | np.ndarray, seconds: float, shape: str = "square", decay: float = 0.0) -> np.ndarray:
    """One note: `hz` fixed, or a pitch for every sample (a sweep). `decay` is
    how many times it fades to a third over its length (0: steady)."""
    n = int(SYNTH_RATE * seconds)
    phase = 2 * np.pi * np.cumsum(np.broadcast_to(np.asarray(hz, dtype=np.float64), n)) / SYNTH_RATE
    wave = np.sin(phase)
    if shape == "square":
        wave = np.sign(wave) * 0.6
    elif shape == "saw":
        wave = (phase / np.pi) % 2 - 1
    env = np.exp(-decay * np.linspace(0.0, 1.0, n) * np.log(3.0)) if decay else np.ones(n)
    edge = min(n // 2, int(SYNTH_RATE * 0.004))  # no click at either end
    env[:edge] *= np.linspace(0.0, 1.0, edge)
    env[-edge:] *= np.linspace(1.0, 0.0, edge)
    return (wave * env).astype(np.float32)


def rest(seconds: float) -> np.ndarray:
    return np.zeros(int(SYNTH_RATE * seconds), dtype=np.float32)


def sweep(start_hz: float, end_hz: float, seconds: float) -> np.ndarray:
    """A pitch for every sample, sliding evenly by ear (by ratio) from one to the other."""
    return start_hz * (end_hz / start_hz) ** np.linspace(0.0, 1.0, int(SYNTH_RATE * seconds))


def robot() -> np.ndarray:
    notes = [1175, 1568, 880, 2093, 1319, 784, 1760, 1047, 2349]  # a fixed scramble of one scale
    return np.concatenate([part for hz in notes for part in (tone(hz, 0.075), rest(0.03))])


def laser() -> np.ndarray:
    pew = tone(sweep(3200, 350, 0.2), 0.2, "saw", decay=2.0)
    return np.concatenate([pew, rest(0.09), pew, rest(0.09), pew])


def power_up() -> np.ndarray:
    steps = 440 * 2 ** (np.arange(0, 25, 2) / 12)  # climbing by whole tones, two octaves
    return np.concatenate([tone(hz, 0.06) for hz in steps] + [tone(steps[-1] * 2, 0.5, "sine", decay=3.0)])


def power_down() -> np.ndarray:
    hz = sweep(1800, 260, 1.1)
    wobble = 1 + 0.04 * np.sin(2 * np.pi * sweep(14, 3, 1.1) * np.linspace(0.0, 1.1, hz.size))
    return tone(hz * wobble, 1.1, "square", decay=1.5)


def coin() -> np.ndarray:
    return np.concatenate([tone(988, 0.08), tone(1319, 0.45, decay=4.0)])


def ding() -> np.ndarray:
    parts = [(1.0, 1568.0), (0.5, 3136.0), (0.25, 4186.0)]  # a bell's first few overtones, roughly
    return sum(level * tone(hz, 1.2, "sine", decay=5.0 + i * 3) for i, (level, hz) in enumerate(parts))


# name: how to work it out
SYNTHESIZED: dict[str, Callable[[], np.ndarray]] = {
    "robot": robot,
    "laser": laser,
    "power up": power_up,
    "power down": power_down,
    "coin": coin,
    "ding": ding,
}


def save(name: str, audio: np.ndarray, rate: int) -> np.ndarray:
    """Keep a clip: one channel at the voice's rate, without the silence at
    its ends. Returns it as RMO will play it (how loud is settled when RMO
    reads the file: see `ready`)."""
    mono = audio.mean(axis=1) if audio.ndim == 2 else audio
    clip = trim(resample(mono.astype(np.float32), rate, SAMPLE_RATE))
    played = ready(clip, SAMPLE_RATE)
    if played.size == 0:
        raise ValueError(f"the take of {name!r} is silence")
    FOLDER.mkdir(exist_ok=True)
    soundfile.write(FOLDER / f"{name}.wav", clip * (0.9 / np.max(np.abs(clip))), SAMPLE_RATE, subtype="PCM_16")
    return played


def main() -> None:
    parser = argparse.ArgumentParser(description="Make the clips RMO plays for [sound: ...].")
    parser.add_argument("names", nargs="*", help="the sounds to make again (default: every one with no clip yet)")
    parser.add_argument("--describe", help="what to ask the model for, for one sound that isn't in the list")
    parser.add_argument("--seconds", type=int, help="how long a clip to ask for")
    parser.add_argument("--take", type=int, help="which try to keep")
    parser.add_argument("--play", action="store_true", help="play each clip on this Mac's speakers")
    args = parser.parse_args()

    names = [name_of(name) for name in args.names]
    if args.describe and len(names) != 1:
        parser.error("--describe goes with exactly one name")
    unknown = [name for name in names if name not in MADE and name not in SYNTHESIZED and not args.describe]
    if unknown:
        parser.error(f"not in the list, so it needs --describe: {', '.join(unknown)}")
    if not names:
        names = [name for name in [*MADE, *SYNTHESIZED] if not (FOLDER / f"{name}.wav").exists()]
        if not names:
            print("Every sound in the list has its clip. Name the ones to make again.")
            return

    model = None  # loaded when the first sound needs it
    for name in names:
        if name in SYNTHESIZED and not args.describe:
            audio, rate, how = SYNTHESIZED[name](), SYNTH_RATE, "worked out in code"
        else:
            if model is None:
                from mlx_audio.music.utils import load_model

                model = load_model(MODEL)
            describe, seconds, take = MADE.get(name, ("", 3, 0))
            describe = args.describe or describe
            seconds = args.seconds or seconds
            take = take if args.take is None else args.take
            result = next(iter(model.generate(describe, duration=float(seconds), seed=take)))
            audio, rate, how = np.asarray(result.audio, dtype=np.float32), model.sample_rate, f"take {take} of: {describe}"
        played = save(name, audio, rate)
        print(f"{name}: {played.size / SAMPLE_RATE:.1f}s as RMO plays it ({how})")
        if args.play:
            import sounddevice

            sounddevice.play(played, SAMPLE_RATE)
            sounddevice.wait()


if __name__ == "__main__":
    main()
