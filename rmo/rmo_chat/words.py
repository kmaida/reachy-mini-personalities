"""RMO's household words: the family's own words, ordinary words it uses its
own way, and things it says that mean something particular here.

One small text file on this Mac, memory/words.md (gitignored): one word per
line, each starting with "- ", then what it means here. Two more parts, after
a "|", are for a word RMO gets wrong:

    - the cave: the basement office
    - the usual: when Sam says it about dinner, he means pizza
    - snorfle: to sniff around for snacks | heard as: snorful, snore full
    - Saoirse: a cousin | say as: Seer-sha

The family writes the file, and RMO adds to it when someone teaches it a word
or how to say one (brain.py's [word: ...], [say: ...] and [forget word: ...]).
Three parts of the app read it, fresh every time, so a change needs no restart:

  hearing   every entry of up to HINT_WORDS words goes into Whisper's hint, so
            that it is written this way more often (listen.py)
  meaning   the list goes to Claude with each message (brain.py), so that it
            understands them, and takes a misheard word for what it is, with
            the help of "heard as" (which only a person writes). It doesn't
            use them in its own talk unless someone asks it to
  saying    a word with "say as" is handed to the voice in that spelling, for
            one the voice says wrong as written (rmo_tts.py). The log and the
            history keep the word itself
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import NamedTuple

PATH = Path(__file__).resolve().parent.parent / "memory" / "words.md"
MAX_WORDS = 50
MAX_CHARS = 160  # of a meaning
# An entry of up to this many words goes into Whisper's hint. That is as long
# as the entries were when the hint was measured (see the README).
HINT_WORDS = 3

HEADER = """# RMO's household words

One word or saying per line: "- the word: what it means here", with when it
means that, if it matters ("- the usual: when Sam says it about dinner, he
means pizza"). Change, add or delete lines as you like; RMO reads this file
again for every message, and writes to it when someone teaches it a word or
how to say one. Only the "- " lines are kept then.

For a word RMO gets wrong, add after the meaning:
  | heard as: spellings RMO's log shows for it, with commas between
  | say as: the word spelled by sound, for RMO's voice (Seer-sha)

"""

_ROW = re.compile(r"\s*-\s*([^:|]+):(.*)")


class Word(NamedTuple):
    word: str
    means: str = ""
    heard_as: tuple[str, ...] = ()
    say_as: str = ""


def _key(word: str) -> str:
    """A word without capitals or punctuation, for comparing."""
    return re.sub(r"[\W_]+", " ", re.sub(r"['’]", "", word.casefold())).strip()


def _clean(text: str) -> str:
    return " ".join(text.split()).strip(" .\"“”")


class Words:
    def __init__(self, path: Path = PATH, max_words: int = MAX_WORDS):
        self.path = Path(path)
        self.max_words = max_words

    def load(self) -> list[Word]:
        """The words in the file, in its order (none if there's no file)."""
        try:
            rows = self.path.read_text(errors="replace").splitlines()
        except OSError:
            return []
        out = []
        for row in rows:
            if not (m := _ROW.fullmatch(row)):
                continue
            means, *more = (" ".join(part.split()) for part in m.group(2).split("|"))
            extra = {key.strip().lower(): value.strip() for key, _, value in (part.partition(":") for part in more)}
            heard = tuple(h.strip() for h in extra.get("heard as", "").split(",") if h.strip())
            out.append(Word(" ".join(m.group(1).split()), means, heard, extra.get("say as", "")))
        return out

    def save(self, words: list[Word]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        rows = (f"- {w.word}: {w.means}" + (f" | heard as: {', '.join(w.heard_as)}" if w.heard_as else "")
                + (f" | say as: {w.say_as}" if w.say_as else "") for w in words)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(HEADER + "".join(f"{row}\n" for row in rows))
        os.replace(tmp, self.path)  # the file is never half-written

    def learn(self, word: str, means: str | None = None, say_as: str | None = None) -> str | None:
        """Keep a word with what it means, or how it is said, or both; what
        isn't given stays as it was. A `say_as` that is the word itself means
        "as written". Returns None, or why nothing was kept."""
        word, words = _clean(word), self.load()
        if not _key(word) or re.search(r"[:|]", word) or "|" in f"{means}{say_as}":  # the file's own marks
            return "not a word"
        if means is not None and not (0 < len(means := _clean(means)) <= MAX_CHARS):
            return "no meaning" if not means else "too long"
        if say_as is not None and not (say_as := _clean(say_as)):
            return "no spelling"
        if say_as is not None and _key(say_as) == _key(word):
            say_as = ""
        at = next((i for i, w in enumerate(words) if _key(w.word) == _key(word)), None)
        if at is None and len(words) >= self.max_words:
            return "full"
        if at is None:
            at = len(words)
            words.append(Word(word))
        old = words[at]
        words[at] = old._replace(means=old.means if means is None else means,
                                 say_as=old.say_as if say_as is None else say_as)
        self.save(words)
        return None

    def forget(self, word: str) -> str | None:
        """Drop a word, by its exact letters (capitals and punctuation aside).
        Returns None, or why nothing was dropped."""
        words = self.load()
        left = [w for w in words if _key(w.word) != _key(word)]
        if len(left) == len(words):
            return "not known"
        self.save(left)
        return None

    def hint(self) -> str:
        """The words as Whisper is told them, or "" when there are none. A
        longer saying is left out: it is made of words Whisper knows."""
        return ", ".join(w.word for w in self.load() if len(w.word.split()) <= HINT_WORDS)

    def listing(self) -> str:
        """The words as Claude is told them."""
        words = self.load()
        if not words:
            return "Household words: none yet."
        full = " They are full: you can't learn another." if len(words) >= self.max_words else ""
        rows = (f"- {w.word}" + (f": {w.means}" if w.means else "")
                + (f" (speech-to-text has written it: {', '.join(w.heard_as)})" if w.heard_as else "")
                + (f" (your voice reads it from: {w.say_as})" if w.say_as else "") for w in words)
        return (f"Household words ({len(words)} of {self.max_words}): what this family means by them. Use what"
                f" they tell you like anything else you know, in your own plain words.{full}\n" + "\n".join(rows))

    def say_as(self) -> dict[str, str]:
        """The spelling to hand the voice for each word that has one, by the word in small letters."""
        return {w.word.lower(): w.say_as for w in self.load() if w.say_as}
