"""The real listener (listen.py), fed a spoken line from a file: the real VAD
and the real thread, with speech-to-text stood in for and no microphone. The
line is made with macOS's `say`, written to a file; nothing is played.

When the app is handed a line, nobody is in the middle of saying it. On
2026-12-17 the listener queued the line first and said so a moment later, and
the app, which asks at once whether someone is speaking before it starts a
movement lesson, dropped every spoken lesson command.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rmo_chat.listen import RATE, Listener, Written  # noqa: E402

LINE = "Armo, how do I teach you a movement?"


def spoken(text: str) -> np.ndarray:
    """The line as `say` speaks it, mono float32 at the listener's rate."""
    with tempfile.TemporaryDirectory() as tmp:
        aiff, wav = Path(tmp) / "line.aiff", Path(tmp) / "line.wav"
        subprocess.run(["say", "-v", "Samantha", "-o", str(aiff), text], check=True, timeout=60)
        subprocess.run(["afconvert", "-f", "WAVE", "-d", f"LEI16@{RATE}", "-c", "1", str(aiff), str(wav)],
                       check=True, timeout=60)
        with wave.open(str(wav)) as clip:
            return np.frombuffer(clip.readframes(clip.getnframes()), dtype=np.int16).astype(np.float32) / 32768


class _Mic:
    """Stands in for the robot's mic: the audio it was given, 20 ms at a time, then silence."""

    in_rate = RATE
    echoing = answering = hold = stopped = False

    def __init__(self, audio: np.ndarray):
        self.audio, self.at = audio, 0

    def read(self):
        chunk = self.audio[self.at:self.at + 320]
        self.at += 320
        return chunk if chunk.size == 320 else None

    def stop(self) -> bool:
        return False

    def duck(self, on: bool) -> None:
        pass


@unittest.skipUnless(shutil.which("say") and shutil.which("afconvert"), "needs macOS's say and afconvert")
class HandedOver(unittest.TestCase):
    def test_a_line_in_the_apps_hands_is_no_longer_being_said(self):
        line, lines = spoken(LINE), 4
        quiet = np.zeros(2 * RATE, dtype=np.float32)
        ears = Listener()
        ears.transcribe = lambda audio: Written(LINE)  # as when its words were ready during the quiet
        stop = threading.Event()
        self.addCleanup(stop.set)
        ears.start(_Mic(np.concatenate([quiet, line] * lines + [quiet])), stop)
        busy = []
        for _ in range(lines):
            turn = ears.next_turn(stop)
            self.assertIsNotNone(turn)
            self.assertEqual(ears.words(turn), LINE)
            busy.append((ears.hearing, ears.busy))  # what the app asks next, at once
        self.assertEqual(busy, [(False, False)] * lines)


if __name__ == "__main__":
    unittest.main()
