"""Read existing repeat-request clips in place. Emit aggregate numbers only."""

import argparse
import json
import logging
import os
import re
import statistics
import time
import wave
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from scipy.signal import butter, sosfilt

from rmo_chat.gate import has_name
from rmo_chat.hearing import correction
from rmo_chat.listen import RATE, Written

HIGHPASS = butter(2, 100, fs=RATE, btype="highpass", output="sos")


def variants(audio):
    yield "greedy", audio, False
    yield "no_timestamps", audio, True
    gain = min(8., .85 / max(float(np.max(np.abs(audio))), 1e-6))
    yield "peak_level", audio * gain, False
    filtered = sosfilt(HIGHPASS, audio)
    yield "highpass_100hz", filtered.astype("f"), False


def decode(samples, model, no_timestamps):
    import mlx_whisper

    out = mlx_whisper.transcribe(samples, path_or_hf_repo=str(model), language="en",
                                 temperature=0., condition_on_previous_text=False,
                                 without_timestamps=no_timestamps, verbose=None)
    return Written.from_segments(out.get("segments", []))


def replay(folder, model):
    totals, durations = defaultdict(Counter), defaultdict(list)
    clips = sorted(folder.glob("*.wav"))
    if not clips or not (model / "config.json").is_file():
        raise ValueError("Missing local inputs")
    decode(np.zeros(RATE, dtype="f"), model, False)
    for clip in clips:
        record = json.loads(clip.with_suffix(".json").read_text())
        first = Written(record["heard"])
        scores = re.findall(r"score (-?\d+\.\d+)", record["sound"])
        # Multiple attempts can include a rejected alternative. Do not
        # attribute its score to the saved text.
        if len(scores) == 1:
            first.score = float(scores[0])
        with wave.open(str(clip), "rb") as stream:
            if (stream.getframerate(), stream.getnchannels(), stream.getsampwidth()) != (RATE, 1, 2):
                raise ValueError("Unexpected input format")
            samples = np.frombuffer(stream.readframes(stream.getnframes()), "<i2").astype("f") / 32768
        for mode, audio, no_times in variants(samples):
            start = time.perf_counter()
            other = decode(audio, model, no_times)
            durations[mode].append((time.perf_counter() - start) * 1000)
            count = totals[mode]
            count["clips"] += 1
            count["interruptions"] += int(record["over_rmo"])
            count["empty"] += int(not other)
            count["clean"] += int(bool(other) and not other.failed)
            if first.score is not None and other.score is not None:
                count["comparable"] += 1
                count["higher_score"] += int(other.score > first.score)
            count["name_changed"] += int(has_name(first) != has_name(other))
            changed = correction(first, other, len(audio) / RATE, .20) != first
            count["eligible_edits"] += int(changed)
            count["interruption_edits"] += int(changed and record["over_rmo"])
    for mode, count in totals.items():
        count["median_decode_ms"] = round(statistics.median(durations[mode]))
    return totals


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("model", type=Path)
    args = parser.parse_args()
    os.environ.update(HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1")
    logging.disable(logging.CRITICAL)
    try:
        print(json.dumps(replay(args.folder.resolve(), args.model.resolve()), indent=2))
    except Exception as exc:  # noqa: BLE001 - redact model errors
        # Never print exception bodies that might include a decoded line.
        raise SystemExit(f"Replay failed ({type(exc).__name__})") from None
