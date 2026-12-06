"""Stronger L/R accent by respelling some English words in Korean letters.

Korean has one letter, ㄹ, for both L and R, said somewhere in between (a light
flap). If a word like "really" is written 리얼리, the voice reads it the way
Korean speakers say the borrowed word, with that in-between sound. Only the
text sent to the voice changes; what RMO "says" in the transcript stays English.

`strength`:
  "none"   plain English text
  "lr"     the recommended level: the L syllable of every L word in Korean, and at
           most one R word per sentence (never a word starting with R). Only the
           L or R syllable is in Korean; the rest of the word stays English.
           Words are in lr_words.py.
  "subtle" at most one word per sentence, from CLEAN only
  "medium" at most two words per sentence, from CLEAN only
  "light"  a handful of very common words, every time
  "full"   every word in the table, every time

CLEAN words keep the same syllables in Korean spelling. Others (friends ->
프렌즈, love -> 러브) add vowels that aren't in the English, which sounds like
a different word and pushes the accent over the top.
"""

from __future__ import annotations

import re

from lr_words import L_WORDS, R_WORDS

# Common words with L or R, spelled the way they're borrowed into Korean.
LIGHT = {
    "hello": "헬로",
    "really": "리얼리",
    "all right": "올라잇",
    "alright": "올라잇",
    "please": "플리즈",
    "sorry": "쏘리",
    "friends": "프렌즈",
    "friend": "프렌드",
}
FULL = {
    **LIGHT,
    "learning": "러닝",
    "learn": "런",
    "look": "룩",
    "little": "리틀",
    "love": "러브",
    "loves": "러브스",
    "like": "라이크",
    "light": "라이트",
    "play": "플레이",
    "ready": "레디",
    "rainbow": "레인보우",
    "rain": "레인",
    "color": "컬러",
    "colors": "컬러스",
    "very": "베리",
    "help": "헬프",
    "let's": "렛츠",
    "let": "렛",
    "right": "라잇",
    "cool": "쿨",
    "wonderful": "원더풀",
    "world": "월드",
    "really cool": "리얼리 쿨",
}
CLEAN = {
    "hello": "헬로",
    "really": "리얼리",
    "ready": "레디",
    "look": "룩",
    "learning": "러닝",
    "all right": "올라잇",
    "alright": "올라잇",
    "right": "라잇",
    "sorry": "쏘리",
    "rain": "레인",
    "let": "렛",
    "cool": "쿨",
    "color": "컬러",
    "wonderful": "원더풀",
}
TABLES = {"light": LIGHT, "full": FULL}
PER_SENTENCE = {"subtle": 1, "medium": 2}


def _respell_some(sentence: str, limit: int) -> str:
    """Respell the first `limit` CLEAN words in a sentence, leaving the rest."""
    done = 0
    for word in sorted(CLEAN, key=len, reverse=True):
        if done >= limit:
            break
        pattern = rf"(?<![\w']){re.escape(word)}(?![\w'])"
        sentence, count = re.subn(pattern, CLEAN[word], sentence, count=limit - done, flags=re.IGNORECASE)
        done += count
    return sentence


def _swap(match: re.Match, table: dict[str, str]) -> str:
    word = match.group(0)
    new = table[word.lower()]
    # Keep a capital letter if the English part starts the word ("Hello" -> "He로").
    if word[0].isupper() and new[0].isascii():
        new = new[0].upper() + new[1:]
    return new


def _word_pattern(table: dict[str, str]) -> re.Pattern:
    words = sorted(table, key=len, reverse=True)
    return re.compile(r"(?<![\w'])(" + "|".join(re.escape(w) for w in words) + r")(?![\w'])", re.IGNORECASE)


_L_PATTERN = _word_pattern(L_WORDS)
_R_PATTERN = _word_pattern(R_WORDS)
R_PER_SENTENCE = 1


def _lr(text: str, chosen: set[str] | None = None) -> str:
    """L words everywhere; then the first R word of each sentence, applied to every
    copy of that word in the line, so "sorry, sorry" is spelled the same twice.

    `chosen` carries the R words picked so far across calls, for a reply that
    arrives one sentence at a time: a word picked earlier stays respelled later."""
    sentences = re.split(r"(?<=[.!?])\s+", text)
    chosen = set() if chosen is None else chosen
    for sentence in sentences:
        found = [m.group(0).lower() for m in _R_PATTERN.finditer(sentence)]
        fresh = [w for w in dict.fromkeys(found) if w not in chosen]
        chosen.update(fresh[:R_PER_SENTENCE])
    text = _L_PATTERN.sub(lambda m: _swap(m, L_WORDS), text)
    return _R_PATTERN.sub(lambda m: _swap(m, R_WORDS) if m.group(0).lower() in chosen else m.group(0), text)


def accentuate(text: str, strength: str | None, chosen: set[str] | None = None) -> str:
    """`chosen` is only used by "lr" (see _lr)."""
    if strength == "lr":
        return _lr(text, chosen)
    if strength in PER_SENTENCE:
        parts = re.split(r"(?<=[.!?])(\s+)", text)
        return "".join(p if p.isspace() else _respell_some(p, PER_SENTENCE[strength]) for p in parts)
    table = TABLES.get(strength or "")
    if not table:
        return text
    # Longest phrases first, so "all right" wins over "right".
    for word in sorted(table, key=len, reverse=True):
        text = re.sub(rf"(?<![\w']){re.escape(word)}(?![\w'])", table[word], text, flags=re.IGNORECASE)
    return text
