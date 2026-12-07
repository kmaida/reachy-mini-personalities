"""Numbers as the voice should read them: digits in, words out.

Claude is told to write numbers as words, and mostly does. When it doesn't
(a headline, a score, a year), RMO's voice reads small numbers correctly and
big ones wrong: "2026" came out as "2016" in two tries of three, and "29,000"
as "29 tons" in three of three, where every number written as words was said
right (30 of 30; measured 2026-12-07 by making each sentence in RMO's voice
and writing it down again with the app's own speech-to-text).

`spoken_numbers` is the safety net: it rewrites what is still in digits.

    29,000        twenty-nine thousand
    2026          twenty twenty-six           (a bare 1100 to 2099 is read as a year)
    3.5           three point five
    $3.50         three dollars and fifty cents
    $2 million    two million dollars
    3:45          three forty-five
    1st, 22nd     first, twenty-second
    1990s         nineteen nineties
    31-24         thirty-one to twenty-four
    F-16, 4K      F sixteen, four K
    007           zero zero seven

Dates and fractions with a slash keep their slash ("12/25" becomes
"twelve/twenty-five"): Claude writes dates out, and guessing wrong is worse.
"""

from __future__ import annotations

import re

_ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
         "seventeen eighteen nineteen").split()
_TENS = "- - twenty thirty forty fifty sixty seventy eighty ninety".split()
_SCALES = ((10 ** 9, "billion"), (10 ** 6, "million"), (1000, "thousand"))
_ORDINALS = {"one": "first", "two": "second", "three": "third", "five": "fifth", "eight": "eighth", "nine": "ninth",
             "twelve": "twelfth"}
_BIGGEST = 10 ** 12  # from here up, and for anything with a leading zero, the digits are read one by one


def _under_thousand(n: int) -> str:
    parts = []
    if n >= 100:
        parts.append(f"{_ONES[n // 100]} hundred")
        n %= 100
    if n >= 20:
        parts.append(_TENS[n // 10] + (f"-{_ONES[n % 10]}" if n % 10 else ""))
    elif n or not parts:
        parts.append(_ONES[n])
    return " ".join(parts)


def cardinal(n: int) -> str:
    """0 to 999,999,999,999 in words: 365 is "three hundred sixty-five"."""
    parts = []
    for size, name in _SCALES:
        if n >= size:
            parts.append(f"{_under_thousand(n // size)} {name}")
            n %= size
    if n or not parts:
        parts.append(_under_thousand(n))
    return " ".join(parts)


def ordinal(n: int) -> str:
    """22 is "twenty-second"."""
    head, sep, last = cardinal(n).rpartition("-")
    if not sep:
        head, sep, last = cardinal(n).rpartition(" ")
    last = _ORDINALS.get(last) or (last[:-1] + "ieth" if last.endswith("y") else last + "th")
    return f"{head}{sep}{last}"


def year(n: int) -> str:
    """1100 to 2099 as a year: "twenty twenty-six", "nineteen oh five",
    "nineteen hundred", "two thousand six"."""
    if 2000 <= n <= 2009:
        return cardinal(n)
    century, rest = divmod(n, 100)
    if rest == 0:
        return f"{cardinal(century)} hundred"
    return f"{cardinal(century)} {'oh ' if rest < 10 else ''}{cardinal(rest)}"


def _digits(digits: str) -> str:
    return " ".join(_ONES[int(d)] for d in digits)


def _number(whole: str, decimals: str | None = None, as_year: bool = True) -> str:
    """A number as written ("29,000", "2026", "007") and its decimals, in words."""
    plain = whole.replace(",", "")
    if (plain.startswith("0") and len(plain) > 1) or int(plain) >= _BIGGEST:
        words = _digits(plain)
    elif as_year and not decimals and "," not in whole and len(plain) == 4 and 1100 <= int(plain) <= 2099:
        words = year(int(plain))
    else:
        words = cardinal(int(plain))
    return f"{words} point {_digits(decimals)}" if decimals else words


def _plural(words: str) -> str:
    return words[:-1] + "ies" if words.endswith("y") else words + "s"


_NUM = r"\d{1,3}(?:,\d{3})+|\d+"
# The forms that are more than a bare number, tried in this order.
_FORMS = re.compile(rf"""
      \$(?P<big>{_NUM})(?:\.(?P<bigdec>\d+))?\s*(?P<scale>thousand|million|billion|trillion)\b
    | \$(?P<dollars>{_NUM})(?:\.(?P<cents>\d\d?))?(?!\d)
    | (?<![\w:])(?P<hour>[01]?\d|2[0-3]):(?P<minute>[0-5]\d)(?![\d:])
    | (?<![\w.])(?P<nth>{_NUM})(?:st|nd|rd|th)\b
    | (?<![\w.])(?P<decade>\d{{4}}|\d0)s\b
    | (?<![\w.,\-])(?P<low>{_NUM})\s?[-–]\s?(?P<high>{_NUM})(?![\w\-]|[.,]\d)
""", re.X | re.I)
# A bare number; a hyphen or minus sign right before it, after a space or at the start, is "minus".
_BARE = re.compile(rf"(?P<minus>(?<![\w)])[-−])?(?P<whole>{_NUM})(?:\.(?P<decimals>\d+))?")


def _apart(m: re.Match, words: str) -> str:
    """`words` with a space after them if a letter follows: "9:30am", "4K"."""
    return words + (" " if m.string[m.end():m.end() + 1].isalpha() else "")


def _form(m: re.Match) -> str:
    return _apart(m, _form_words(m))


def _form_words(m: re.Match) -> str:
    if m["big"]:
        return f"{_number(m['big'], m['bigdec'], as_year=False)} {m['scale'].lower()} dollars"
    if m["dollars"]:
        n, cents = int(m["dollars"].replace(",", "")), int((m["cents"] or "0").ljust(2, "0"))
        words = f"{_number(m['dollars'], as_year=False)} dollar{'' if n == 1 else 's'}"
        return words + (f" and {cardinal(cents)} cent{'' if cents == 1 else 's'}" if cents else "")
    if m["hour"]:
        hour, minute = int(m["hour"]), int(m["minute"])
        if minute:
            return f"{cardinal(hour)} {'oh ' if minute < 10 else ''}{cardinal(minute)}"
        if hour > 12:
            return f"{cardinal(hour)} hundred"
        follows = m.string[m.end():].lstrip().lower()
        return cardinal(hour) if follows.startswith(("am", "pm", "a.m", "p.m", "o'clock")) else f"{cardinal(hour)} o'clock"
    if m["nth"]:
        return ordinal(int(m["nth"].replace(",", "")))
    if m["decade"]:
        return _plural(_number(m["decade"]))
    return f"{_number(m['low'])} to {_number(m['high'])}"


def _bare(m: re.Match) -> str:
    words = ("minus " if m["minus"] else "") + _number(m["whole"], m["decimals"])
    # "F-16" and "4K": the words stand apart from the letters beside them.
    if re.search(r"[A-Za-z]-?$", m.string[:m.start()]):
        words = " " + words
    return _apart(m, words)


def spoken_numbers(text: str) -> str:
    """`text` with every number in digits written as words. Text without
    digits comes back as it is."""
    if not re.search(r"\d", text):
        return text
    starts_with_one = re.match(r"\s*[$\-−]?\d", text) is not None
    text = _BARE.sub(_bare, _FORMS.sub(_form, text))
    text = re.sub(r"(?<=[A-Za-z])-(?= )", "", text)  # the hyphen of "F-16", left behind by its number
    text = re.sub(r" {2,}", " ", text)
    return text[:1].upper() + text[1:] if starts_with_one else text
