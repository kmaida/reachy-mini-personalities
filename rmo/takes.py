"""Takes of RMO's short lines and selected fixed sentences that came out well, kept to be played again.

A short line is the one the voice gets wrong (rmo_tts.py's SHORT_CHARS): it is
made whole before a sound of it plays, about 0.7 s, and remade when its pitch
is off, about 0.65 s a try. And RMO says the same short lines over and over:
of 805 it said in six days, 508 were word for word a line it had said before
("Want the next one?" 69 times, "Yes, that is right!" 26; log from
2026-12-08 to 2026-12-14). So a take that passed the pitch check is kept
here, and the next time the same words come up it plays at once.

A line has up to TAKES takes, and never plays the same one twice in a row
once it has two, so that a line RMO says often doesn't come out the same
every time. `RMOVoice.say` decides when a kept take plays and when a new one
is made.

A take is the voice's own audio, before the robot effect, as 16-bit samples
in `voice/takes/<settings>/<line>-<n>.npy`; `<line>.txt` beside it holds the
words as the voice was handed them. `<settings>` stands for the model, the
reference clip and the voice's settings: change any of them and the takes
made before are not played. Nothing else reads the folder, and RMO makes it
again as it speaks: to be rid of a take that sounds wrong, delete its files,
or the whole folder.

At most MAX_LINES lines are kept, the ones said longest ago going first.
"""

from __future__ import annotations

import hashlib
import logging
import os
import random
import threading
from pathlib import Path

import numpy as np

log = logging.getLogger("rmo.voice")

FOLDER = Path(__file__).resolve().parent / "voice" / "takes"
TAKES = 3
MAX_LINES = 400


def settings_key(*parts: object) -> str:
    """A folder name for one set of voice settings: `parts` are whatever a
    take depends on besides its words (bytes as they are, the rest as text)."""
    h = hashlib.sha1()
    for part in parts:
        h.update(part if isinstance(part, bytes) else repr(part).encode())
        h.update(b"\0")
    return h.hexdigest()[:12]


class Takes:
    def __init__(self, folder: Path, takes: int = TAKES, max_lines: int = MAX_LINES):
        self.folder, self.full, self.max_lines = folder, takes, max_lines
        self._lock = threading.Lock()
        self._last: dict[str, Path] = {}  # the take each line played last
        self._lines: dict[str, list[Path]] = {}
        for path in sorted(folder.glob("*-*.npy")):
            self._lines.setdefault(path.name.split("-")[0], []).append(path)
        with self._lock:
            self._prune()

    @staticmethod
    def _key(spoken: str) -> str:
        return hashlib.sha1(spoken.encode()).hexdigest()[:16]

    def count(self, spoken: str) -> int:
        """How many takes of these words are kept."""
        with self._lock:
            return len(self._lines.get(self._key(spoken), ()))

    def pick(self, spoken: str) -> np.ndarray | None:
        """A kept take of these words, not the one picked last time if there
        is another. None if there is none, or its file can't be read."""
        key = self._key(spoken)
        with self._lock:
            paths = self._lines.get(key)
            if not paths:
                return None
            path = random.choice([p for p in paths if p != self._last.get(key)] or paths)
            try:
                audio = np.load(path).astype(np.float32) / 32767.0
                os.utime(path)  # said just now: the last to be dropped
            except (OSError, ValueError, EOFError) as e:
                log.warning("can't read a kept take (%s): making the line anew", e)
                self._drop(key)
                return None
            self._last[key] = path
            return audio

    def keep(self, spoken: str, audio: np.ndarray) -> bool:
        """Keep this take of these words, unless the line has all it needs.
        Whether it was kept."""
        key = self._key(spoken)
        with self._lock:
            paths = self._lines.setdefault(key, [])
            if len(paths) >= self.full:
                return False
            taken = {p.stem for p in paths}
            path = self.folder / next(f"{key}-{n}.npy" for n in range(self.full) if f"{key}-{n}" not in taken)
            try:
                self.folder.mkdir(parents=True, exist_ok=True)
                np.save(path, np.round(np.clip(audio, -1.0, 1.0) * 32767.0).astype(np.int16))
                (self.folder / f"{key}.txt").write_text(spoken + "\n")
            except OSError as e:
                log.warning("can't keep a take (%s)", e)
                if not paths:
                    del self._lines[key]
                return False
            paths.append(path)
            self._last[key] = path  # it is playing now: another one next time
            self._prune()
            return True

    def _drop(self, key: str) -> None:
        for path in [*self._lines.pop(key, ()), self.folder / f"{key}.txt"]:
            path.unlink(missing_ok=True)
        self._last.pop(key, None)

    def _prune(self) -> None:
        """No more than `max_lines` lines: the ones said longest ago go."""
        extra = len(self._lines) - self.max_lines
        if extra <= 0:
            return

        def last_said(key: str) -> float:
            try:
                return max(p.stat().st_mtime for p in self._lines[key])
            except OSError:
                return 0.0

        for key in sorted(self._lines, key=last_said)[:extra]:
            self._drop(key)
