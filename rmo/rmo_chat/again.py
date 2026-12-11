"""The sound of lines RMO asked to hear again, kept on this Mac to study.

When Whisper writes a line down wrong, RMO's reply is some form of "say that
again". Until 2026-12-10 the sound of such a line was gone by then, and the log
had only what Whisper wrote, so no change to the hearing could be tried on the
lines that went wrong. Clips made up to stand in for them didn't go wrong the
same way (see the README).

So when RMO says a sentence that asks for a line again (`asks_again`), that
line's sound is saved as it was handed to Whisper, with what Whisper wrote,
what it was told might come up, and the line's sound in numbers:

    logs/say_again/2026-12-10_19-04-31.wav   16 kHz, one channel
    logs/say_again/2026-12-10_19-04-31.json

Only a line that passed the gate and went to Claude can get such a reply, and
its words are in the log already. A line that stays on this Mac is never saved,
and neither is one said for a voice to learn. The folder is gitignored with the
rest of logs/, holds the newest KEEP lines, and nothing reads it or sends it
anywhere: it is there for a person to replay.
"""

from __future__ import annotations

import json
import logging
import re
import wave
from datetime import datetime
from pathlib import Path
from typing import Callable

import numpy as np

from .listen import RATE, sound_of

log = logging.getLogger("rmo.again")

FOLDER = Path(__file__).resolve().parent.parent / "logs" / "say_again"
KEEP = 40
# The ways RMO has asked, in the logs of 2026-12-06 to 10. The same pattern
# counted the replies that the README's rule is about.
ASKS = re.compile(r"say (that|it) again|say that one more|didn.t (quite )?(catch|hear)|could(n.t| not) (catch|hear)"
                  r"|repeat that|one more time", re.I)


def asks_again(sentence: str) -> bool:
    """Whether a sentence of RMO's asks someone to say their line again."""
    return ASKS.search(sentence) is not None


class Again:
    def __init__(self, folder: Path = FOLDER, keep: int = KEEP, told: Callable[[], str] = lambda: "",
                 now: Callable[[], datetime] = datetime.now) -> None:
        """`told` gives what Whisper is told may come up (its hint), as it is now."""
        self.folder, self.keep, self.told, self.now = folder, keep, told, now
        self._saved = None  # the last line saved: one that RMO asks for twice in a reply is saved once

    def heard(self, turn, text: str, said: str) -> Path | None:
        """RMO said `said` in reply to the line `turn`, which Whisper wrote
        down as `text`. Saves the line's sound if that asks for it again, and
        returns the clip's path. Never gets in a conversation's way: a line
        that can't be saved is a warning in the log."""
        if not asks_again(said) or turn is self._saved:
            return None
        self._saved = turn
        try:
            return self._save(turn, text, said)
        except (OSError, ValueError) as e:
            log.warning("couldn't keep the sound of the line RMO asked to hear again: %s", e)
            return None

    def _save(self, turn, text: str, said: str) -> Path:
        self.folder.mkdir(parents=True, exist_ok=True)
        at = self.now()
        path = self.folder / at.strftime("%Y-%m-%d_%H-%M-%S.wav")
        audio = np.clip(np.asarray(turn.audio, dtype=np.float32), -1.0, 1.0)
        with wave.open(str(path), "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(RATE)
            out.writeframes((audio * 32767).astype("<i2").tobytes())
        path.with_suffix(".json").write_text(json.dumps({
            "at": at.isoformat(timespec="seconds"),
            "heard": str(text),
            "said": said,
            "told": self.told(),
            "sound": sound_of(turn),
            "seconds": round(audio.size / RATE, 2),
            "over_rmo": bool(turn.interrupted),
        }, indent=1, ensure_ascii=False) + "\n")
        log.info("kept the sound of that line to study: %s (%.1fs)", path.name, audio.size / RATE)
        for old in sorted(self.folder.glob("*.wav"))[:-self.keep]:  # the names sort by time
            old.unlink(missing_ok=True)
            old.with_suffix(".json").unlink(missing_ok=True)
        return path
