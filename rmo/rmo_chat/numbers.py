"""Numbers as the voice should read them: digits in, words out.

Claude is told to write numbers as words, and mostly does. When it doesn't
(a headline, a score, a year, a phone number), RMO's voice often says them
wrong: it reads English with its Korean setting, and digits are where that
shows. Each sentence made three times in RMO's voice and written down again by
the app's own speech-to-text (2026-12-07): "2026" came out as "2016", "29,000"
as "29 tons", "12 miles" as "two miles", "$3.50" as "$3.05", and "Call 911" as
"Call Nuiwon1". The same numbers written as words were said right every time.

`spoken_numbers` is the safety net: it rewrites what is still in digits.

    29,000              twenty-nine thousand
    in 2026, 1999       in twenty twenty-six, nineteen ninety-nine   (see `_is_year`)
    3.5, .5             three point five, point five
    $3.50, $2 million   three dollars and fifty cents, two million dollars   (and £, €, ¢)
    3:45, 7:00          three forty-five, seven o'clock
    1st, 22nd, 1990s    first, twenty-second, nineteen nineties
    31-24, 2.5-3.5      thirty-one to twenty-four, two point five to three point five
    2+2=4, 5-3=2        two plus two equals four, five minus three equals two
    call 911            call nine one one
    555-123-4567        five five five, one two three, four five six seven
    2026-12-07          December seventh, twenty twenty-six
    F-16, 4K, m²        F sixteen, four K, m squared
    007                 zero zero seven

Dates and fractions with a slash keep their slash ("12/25" becomes
"twelve/twenty-five"): Claude writes dates out, and guessing wrong is worse.
A first version was read by three outside models, which found the 911, phone
number, ratio and "oneth" mistakes it made; their cases are in the tests.
"""

from __future__ import annotations

import re

_ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
         "seventeen eighteen nineteen").split()
_TENS = "- - twenty thirty forty fifty sixty seventy eighty ninety".split()
_SCALES = ((10 ** 15, "quadrillion"), (10 ** 12, "trillion"), (10 ** 9, "billion"), (10 ** 6, "million"), (1000, "thousand"))
_MAX_DIGITS = 18  # a longer number, or one with a leading zero, is read digit by digit
_ORDINALS = {"one": "first", "two": "second", "three": "third", "five": "fifth", "eight": "eighth", "nine": "ninth",
             "twelve": "twelfth"}
_MONTHS = "January February March April May June July August September October November December".split()
_ABBREVIATED = {"k": "thousand", "m": "million", "b": "billion", "bn": "billion"}
_MONEY = {"$": ("dollar", "dollars", "cent", "cents"), "\u20ac": ("euro", "euros", "cent", "cents"),
          "\u00a3": ("pound", "pounds", "penny", "pence")}
_SIGNS = {"²": " squared", "³": " cubed", "½": " and a half", "¼": " and a quarter", "¾": " and three quarters"}
_ALONE = {"½": "one half", "¼": "one quarter", "¾": "three quarters"}
_SUBSCRIPTS = str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")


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
    """0 to 10**18 - 1 in words: 365 is "three hundred sixty-five"."""
    parts = []
    for size, name in _SCALES:
        if n >= size:
            parts.append(f"{_under_thousand(n // size)} {name}")
            n %= size
    if n or not parts:
        parts.append(_under_thousand(n))
    return " ".join(parts)


def ordinal(n: int) -> str:
    """22 is "twenty-second", 21,001 is "twenty-one thousand first"."""
    words = cardinal(n)
    cut = max(words.rfind(" "), words.rfind("-")) + 1
    last = words[cut:]
    return words[:cut] + (_ORDINALS.get(last) or (last[:-1] + "ieth" if last.endswith("y") else last + "th"))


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


def _number(whole: str, decimals: str | None = None, as_year: bool = False) -> str:
    """A number as written ("29,000", "2026", "007") and its decimals, in words."""
    plain = whole.replace(",", "")
    if len(plain) > _MAX_DIGITS or (plain.startswith("0") and len(plain) > 1):
        words = _digits(plain)
    else:
        words = year(int(plain)) if as_year else cardinal(int(plain))
    return f"{words} point {_digits(decimals)}" if decimals else words


def _could_be_year(whole: str) -> bool:
    return len(whole) == 4 and whole.isdigit() and 1100 <= int(whole) <= 2099


_YEAR_BEFORE = re.compile(r"(?:\b(?:in|since|of|by|from|until|till|through|to|year|and|or|during|before|after|early|late|mid|"
                          + "|".join(m.lower() for m in _MONTHS) + r"|jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec)\.?|,)\s*$", re.I)


def _is_year(whole: str, before: str, after: str) -> bool:
    """Whether a bare number reads as a year. 1100 to 1999 always does
    ("fifteen hundred people" is fine too). 2000 to 2099 does when a word
    before it says so ("in", "since", a month, a comma) or when no word
    follows it; otherwise it is a count: "2025 calories" is "two thousand
    twenty-five calories"."""
    if not _could_be_year(whole):
        return False
    return int(whole) < 2000 or bool(_YEAR_BEFORE.search(before)) or not re.match(r"\s*[A-Za-z]", after)


def _plural(words: str) -> str:
    return words[:-1] + "ies" if words.endswith("y") else words + ("es" if words.endswith("x") else "s")


def _unit(n: int, name: str) -> str:
    return f"{cardinal(n)} {name}{'' if n == 1 else 's'}"


_NUM = r"\d{1,3}(?:,\d{3})+|\d+"
_DEC = rf"(?:{_NUM})(?:\.\d+)?"
_SCALE = r"thousand|million|billion|trillion"
# Everything that is more than a bare number, tried in this order at each place.
_FORMS = re.compile(rf"""
      (?<![\w\-])(?P<iso_y>\d{{4}})-(?P<iso_m>0[1-9]|1[0-2])-(?P<iso_d>0[1-9]|[12]\d|3[01])(?![\w\-])
    | (?<![\w\-.])(?P<phone>(?:\(\d{{3}}\)\s?|\d{{3}}[-.\s])\d{{3}}-\d{{4}})(?![\w\-])
    | \b(?P<verb>call|calling|dial|dialing|text|texting|phone|number\ is|zip\ code\ is|zip\ code|zip)(?P<gap>\s+)
        (?P<code>\d{{3}}-\d{{4}}|\d{{3,6}})(?![\w\-]|[.,]\d)
    | (?<![\w.,$\-])(?P<n11>911|988)(?![\w\-]|[.,]\d)
    | (?P<mr_minus>(?<![\w)])[-\u2212])?(?P<mr_sign>[$\u20ac\u00a3])(?P<mr_low>{_DEC})\s?[-\u2013]\s?[$\u20ac\u00a3]?(?P<mr_high>{_DEC})
        (?:\s?(?P<mr_scale>{_SCALE})\b|(?P<mr_abbr>bn|[kmb])\b)?
    | (?P<m_minus>(?<![\w)])[-\u2212])?(?P<sign>[$\u20ac\u00a3])(?P<dollars>{_NUM})(?:\.(?P<cents>\d+))?
        (?:\s?(?P<scale>{_SCALE})\b|(?P<abbr>bn|[kmb])\b)?
    | (?<![\w:])(?P<hms_h>\d{{1,2}}):(?P<hms_m>[0-5]\d):(?P<hms_s>[0-5]\d)(?![\d:])
    | (?<![\w:.,])(?P<colon_a>{_NUM}):(?P<colon_b>{_NUM})(?![\d:]|[.,]\d)
    | (?<![\w.])(?P<nth>{_NUM})(?:st|nd|rd|th)\b
    | (?<![\w.])(?P<decade>\d{{4}}|\d0)s\b
    | (?<![\w.,\-])(?P<low>{_DEC})\s?(?P<dash>[-\u2013])\s?(?P<high>{_DEC})(?![\w\-]|[.,]\d)
""", re.X | re.I)
# A bare number. A hyphen that joins it to a letter ("F-16") goes; a hyphen or
# minus sign before it, after a space or at the start, is "minus".
_BARE = re.compile(rf"""
      (?P<joined>(?<=[A-Za-z])-)?(?P<minus>(?<![\w)\-])[-\u2212])?(?P<whole>{_NUM})(?:\.(?P<decimals>\d+))?(?P<plural>s\b)?
    | (?<![\w.])\.(?P<fraction>\d+)
""", re.X)
_RATIO = re.compile(r"\b(?:ratio|scale|odds)\b[^.!?]{0,24}$", re.I)
_REMAINING = re.compile(r"\s*(?:left|remaining|remain|to go|to play)\b", re.I)


def _clock(hour: int, minute: int, after: str) -> str:
    if minute:
        return f"{cardinal(hour or 12)} {'oh ' if minute < 10 else ''}{cardinal(minute)}"
    if hour == 0:
        return "midnight"
    if hour > 12:
        return f"{cardinal(hour)} hundred"
    follows = after.lstrip().lower()
    return cardinal(hour) if follows.startswith(("am", "pm", "a.m", "p.m", "o'clock")) else f"{cardinal(hour)} o'clock"


def _money(m: re.Match, before: str, after: str) -> str:
    one, many, part, parts = _MONEY[m["mr_sign"] or m["sign"]]
    if m["mr_low"]:
        scale = (m["mr_scale"] or _ABBREVIATED.get((m["mr_abbr"] or "").lower(), "")).lower()
        low, high = (_number(*amount.partition(".")[::2]) for amount in (m["mr_low"], m["mr_high"]))
        return f"{'minus ' if m['mr_minus'] else ''}{low} to {high}{' ' + scale if scale else ''} {many}"
    scale = (m["scale"] or _ABBREVIATED.get((m["abbr"] or "").lower(), "")).lower()
    cents = m["cents"]
    # "a $20 bill", "a $2 million prize": the amount describes the next word.
    describing = bool(re.search(r"\ban?\s+$", before, re.I)) and bool(re.match(r"\s[A-Za-z]", after))
    if scale or (cents and len(cents) > 2):
        words = f"{_number(m['dollars'], cents)}{' ' + scale if scale else ''} {one if describing else many}"
    else:
        words = f"{_number(m['dollars'])} {one if m['dollars'] == '1' or describing else many}"
        if cents and int(cents):
            n = int(cents.ljust(2, "0"))
            words += f" and {cardinal(n)} {part if n == 1 else parts}"
    return ("minus " if m["m_minus"] else "") + words


def _form(m: re.Match) -> str:
    before, after = m.string[:m.start()], m.string[m.end():]
    if m["iso_y"]:
        return f"{_MONTHS[int(m['iso_m']) - 1]} {ordinal(int(m['iso_d']))}, {_number(m['iso_y'], as_year=_could_be_year(m['iso_y']))}"
    if m["phone"]:
        return ", ".join(_digits(group) for group in re.findall(r"\d+", m["phone"]))
    if m["verb"]:
        return m["verb"] + m["gap"] + ", ".join(_digits(group) for group in m["code"].split("-"))
    if m["n11"]:
        return _digits(m["n11"])
    if m["mr_low"] or m["dollars"]:
        return _money(m, before, after)
    if m["hms_h"]:
        parts = [_unit(int(m[name]), unit) for name, unit in (("hms_h", "hour"), ("hms_m", "minute"), ("hms_s", "second"))
                 if int(m[name])]
        return ", ".join(parts) or "zero seconds"
    if m["colon_a"]:
        a, b = m["colon_a"], m["colon_b"]
        clock_like = len(a) <= 2 and len(b) == 2 and int(a) <= 23 and int(b) <= 59
        if _RATIO.search(before) or not clock_like:
            return f"{_number(a)} to {_number(b)}"
        if _REMAINING.match(after):  # "1:05 left in the game": minutes and seconds
            return " ".join(_unit(int(n), unit) for n, unit in ((a, "minute"), (b, "second")) if int(n)) or "no time"
        return _clock(int(a), int(b), after)
    if m["nth"]:
        plain = m["nth"].replace(",", "")
        return ordinal(int(plain)) if len(plain) <= _MAX_DIGITS else _digits(plain)
    if m["decade"]:
        return _plural(_number(m["decade"], as_year=_could_be_year(m["decade"])))
    low, high = m["low"].partition("."), m["high"].partition(".")
    years = _could_be_year(m["low"]) and _could_be_year(m["high"])
    joiner = "minus" if re.match(r"\s*(?:=|equals\b)", after) else "to"
    return f"{_number(low[0], low[2], years)} {joiner} {_number(high[0], high[2], years)}"


def _bare(m: re.Match) -> str:
    before, after = m.string[:m.start()], m.string[m.end():]
    if m["fraction"]:
        return f"point {_digits(m['fraction'])}"
    words = _number(m["whole"], m["decimals"], as_year=not m["decimals"] and _is_year(m["whole"], before, after))
    if m["plural"]:  # "100s of people", "F-16s"
        words = _plural(words)
    if m["minus"]:
        words = "minus " + words
    if m["joined"] or before[-1:].isalpha():  # "F-16", "B12": the words stand apart from the letters
        words = " " + words
    return words


def _spaced(convert):
    """`convert`, with a space after its words when a letter follows: "9:30am", "4K"."""
    return lambda m: convert(m) + (" " if m.string[m.end():m.end() + 1].isalpha() else "")


def spoken_numbers(text: str) -> str:
    """`text` with every number in digits written as words. Text without
    digits comes back as it is."""
    if not re.search(r"[\d²³½¼¾₀-₉]", text):
        return text
    starts_with_one = re.match(r"\s*[$\u20ac\u00a3.\-\u2212]?\d", text) is not None
    text = text.translate(_SUBSCRIPTS)
    text = re.sub(r"(?<!\d)[½¼¾]", lambda m: _ALONE[m[0]], text)
    text = re.sub(r"[²³½¼¾]", lambda m: _SIGNS[m[0]], text)
    text = re.sub(r"(?<=\d)\s?\u00a2", " cents", text)
    # "9:00-5:00", "2-3:30 PM": from one time to another.
    text = re.sub(r"(?<=\d:\d\d)\s?[-\u2013]\s?(?=\d{1,2}(?::\d\d)?(?![\d,.]))", " to ", text)
    text = re.sub(r"(?<![\d:.,])(\d{1,2})\s?[-\u2013]\s?(?=\d{1,2}:\d\d(?!\d))", r"\1 to ", text)
    # Sums: "2+2=4", "3 x 4", "8 ÷ 2". ("5-3=2" is told from a score by its "=", in `_form`.)
    text = re.sub(r"(?<=\d)\s*=\s*(?=[\d.\-\u2212])", " equals ", text)
    text = re.sub(r"(?<=\d)\s*\+\s*(?=[\d.])", " plus ", text)
    text = re.sub(r"(?<=\d)\s*(?:×|\sx\s)\s*(?=[\d.])", " times ", text)
    text = re.sub(r"(?<=\d)\s*÷\s*(?=[\d.])", " divided by ", text)
    text = _BARE.sub(_spaced(_bare), _FORMS.sub(_spaced(_form), text))
    text = re.sub(r" {2,}", " ", text)
    return text[:1].upper() + text[1:] if starts_with_one else text
