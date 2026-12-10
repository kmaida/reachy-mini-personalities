"""A question RMO asks one person once a day, the first time it answers them.

One small file on this Mac, memory/daily.json (gitignored), written by hand:

    {"who": "Sam", "ask": "Sam, did you feed the fish today?"}

`who` is the name RMO knows the person's voice under (voices.py), and `ask` the
question, word for word: a household word in it is written as it is listed, so
that the voice reads it from its spelling by sound (words.py). RMO adds
"asked", the day it last asked, so that a restart doesn't ask again. The file
is read again for every reply, so a change needs no restart, and deleting
"asked" has RMO ask again today. With no file, or one without both parts, RMO
asks nothing.

brain.py adds the question, in these words, as the last sentence of a reply
(see `Brain._daily_question`), and takes the day back if less than half of it
was heard. Claude never writes it.
"""

from __future__ import annotations

import json
import logging
import os
from collections.abc import Callable
from datetime import date
from pathlib import Path

from .people import key

log = logging.getLogger("rmo.daily")

PATH = Path(__file__).resolve().parent.parent / "memory" / "daily.json"


class Daily:
    def __init__(self, path: Path = PATH, today: Callable[[], date] = date.today):
        self.path, self.today = Path(path), today

    def _read(self) -> dict:
        try:
            kept = json.loads(self.path.read_text())
            return kept if isinstance(kept, dict) else {}
        except FileNotFoundError:
            return {}
        except (OSError, ValueError) as e:
            log.error("couldn't read the daily question: %s", e)
            return {}

    def question(self, name: str | None) -> str | None:
        """The question, if `name` is the person it is for and they haven't been asked today."""
        if not name:
            return None
        kept = self._read()
        who, ask = kept.get("who"), kept.get("ask")
        if not (isinstance(who, str) and isinstance(ask, str) and ask.strip()) or key(name) != key(who):
            return None
        return None if kept.get("asked") == self.today().isoformat() else ask.strip()

    def asked(self) -> None:
        """It has been asked today."""
        self._keep(self.today().isoformat())

    def unask(self) -> None:
        """Too little of it was heard: it is still to be asked."""
        self._keep(None)

    def _keep(self, day: str | None) -> None:
        kept = {k: v for k, v in self._read().items() if k != "asked"} | ({"asked": day} if day else {})
        try:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(kept, ensure_ascii=False, indent=2) + "\n")
            os.replace(tmp, self.path)  # the file is never half-written
        except OSError as e:
            log.error("couldn't keep the day the daily question was asked: %s", e)
