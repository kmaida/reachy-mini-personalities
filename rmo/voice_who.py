"""Measure how well RMO tells voices apart: `.venv/bin/python voice_who.py FOLDER FOLDER ...`

Each folder holds recordings of one person (.wav, one thing said per file),
such as the ones `voice_check.py --who Kim --keep-audio` saves from the robot's
mic. For every person, RMO learns the voice from their first recordings (as
many as voices.py's `learn` needs) and then hears each of the rest twice over:

  as someone it knows   is the line given the right name, no name, or someone
                        else's?
  as a stranger         with that person's own voice left out, as if RMO had
                        never learned it: is the line still given a name? That
                        is what happens to a visitor, or to the TV.

The recordings aren't changed and nothing is kept: the voices are learned into
a file that is thrown away, RMO's own memory/people.json isn't read, and the
robot isn't used.
"""

from __future__ import annotations

import argparse
import re
import sys
import tempfile
from pathlib import Path

import numpy as np

from audio import resample
from rmo_chat.voices import FRAME_S, LEAD, MATCH, RATE, TELL_S, Reader, Voices, named


def name_of(folder: Path) -> str:
    """The folder's name, without the date voice_check.py puts in front."""
    return re.sub(r"^\d{4}-\d{2}-\d{2}-\d{4}-", "", folder.name).replace("-", " ")


def clips(folder: Path) -> list[np.ndarray]:
    import soundfile

    out = []
    for file in sorted(folder.glob("*.wav")):
        audio, rate = soundfile.read(file, dtype="float32", always_2d=True)
        out.append(resample(audio.mean(axis=1), rate, RATE))
    return out


def measure(people: dict[str, list[np.ndarray]], reader=None) -> tuple[list[str], dict[str, int]]:
    """Learn each person from their first clips and hear the rest. Returns the
    report's rows and its counts: "right", "no name" and "wrong" for lines
    heard as someone RMO knows, "stranger named" and "stranger not named" for
    the same lines with their own voice left out, and "too short"."""
    reader = reader or Reader()
    rows: list[str] = []
    counts = dict.fromkeys(("right", "no name", "wrong", "stranger named", "stranger not named", "too short"), 0)
    own, others = [], []
    with tempfile.TemporaryDirectory() as folder:
        voices = Voices(Path(folder) / "people.json", reader)
        rest: dict[str, list[np.ndarray]] = {}
        for name, said in people.items():
            how, used = "too short", 0
            while how == "too short" and used < len(said):
                used += 1
                how, _ = voices.learn(name, said[:used])
            rest[name] = said[used:]
            rows.append(f"{name}: learning from the first {used} of {len(said)} recordings: {how}")
        rows.append("")
        for name, said in rest.items():
            for i, audio in enumerate(said):
                speech = reader.speech(audio)
                if len(speech) * FRAME_S < TELL_S:
                    counts["too short"] += 1
                    continue
                scores = voices.score(reader.sign(speech))
                line = f"  {name}, recording {i + 1} ({len(speech) * FRAME_S:.1f}s of speech)"
                without = {who: score for who, score in scores.items() if who != name}
                taken_for, best = named(without)
                counts["stranger named" if taken_for else "stranger not named"] += 1
                others += without.values()
                if taken_for:
                    rows.append(f"{line}: as a stranger, called {taken_for} (score {best:.2f})")
                if name in scores:  # a voice RMO wouldn't learn is only ever a stranger
                    own.append(scores[name])
                    called, best = named(scores)
                    result = "right" if called == name else "no name" if called is None else "wrong"
                    counts[result] += 1
                    if result != "right":
                        rows.append(f"{line}: {result}" + (f", called {called}" if called else "")
                                    + f" (own score {scores[name]:.2f}, best {best:.2f})")
    known = counts["right"] + counts["no name"] + counts["wrong"]
    strangers = counts["stranger named"] + counts["stranger not named"]
    rows += [
        "",
        f"Heard as someone RMO knows: {known} lines. Right name: {counts['right']}."
        f" No name: {counts['no name']}. WRONG name: {counts['wrong']}.",
        f"Heard as a stranger: {strangers} lines. GIVEN A NAME: {counts['stranger named']}."
        f" Not named: {counts['stranger not named']}.",
        f"Left out, with under {TELL_S:.0f}s of speech: {counts['too short']}.",
    ]
    if own:
        rows.append(f"Score against the person's own voice: {min(own):.2f} to {max(own):.2f}"
                    f" (middle {np.median(own):.2f}); a name needs {MATCH:.2f}, and a lead of {LEAD:.2f}.")
    if others:
        rows.append(f"Score against someone else's voice: {min(others):.2f} to {max(others):.2f}"
                    f" (middle {np.median(others):.2f}).")
    return rows, counts


def main() -> None:
    parser = argparse.ArgumentParser(description="Measure how well RMO tells voices apart.")
    parser.add_argument("folders", nargs="+", type=Path, help="one folder of .wav recordings per person")
    args = parser.parse_args()
    people: dict[str, list[np.ndarray]] = {}
    for folder in args.folders:
        if name_of(folder) in people:
            sys.exit(f"Two folders are both {name_of(folder)}: give each person one folder.")
        people[name_of(folder)] = clips(folder)
        if not people[name_of(folder)]:
            sys.exit(f"No .wav recordings in {folder}.")
    print("\n".join(measure(people)[0]))


if __name__ == "__main__":
    main()
