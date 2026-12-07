"""Numbers as the voice should read them (`rmo_chat/numbers.py`, used by `speakable`)."""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rmo_chat.brain import _Lines, speakable  # noqa: E402
from rmo_chat.numbers import cardinal, ordinal, spoken_numbers, year  # noqa: E402

SPOKEN = {
    # The two the voice got wrong as digits.
    "The year 2026 is almost over.": "The year twenty twenty-six is almost over.",
    "Mount Everest is about 29,000 feet tall.": "Mount Everest is about twenty-nine thousand feet tall.",
    # Plain numbers.
    "A tornado injured at least 25 people.": "A tornado injured at least twenty-five people.",
    "There are 365 days in a year.": "There are three hundred sixty-five days in a year.",
    "It has 1,234,567 parts.": "It has one million two hundred thirty-four thousand five hundred sixty-seven parts.",
    "Zero is 0 and ten is 10.": "Zero is zero and ten is ten.",
    "25 people came.": "Twenty-five people came.",
    "It is 72.5 degrees, or 3.14 if you ask pi.": "It is seventy-two point five degrees, or three point one four if you ask pi.",
    "It was -5 degrees, then 5.": "It was minus five degrees, then five.",
    "Agent 007 called 911.": "Agent zero zero seven called nine hundred eleven.",
    "The number 1234567890123 is long.": "The number one two three four five six seven eight nine zero one two three is long.",
    # Years: a bare 1100 to 2099.
    "In 1999 and 2000, then 2005 and 1905.": "In nineteen ninety-nine and two thousand, then two thousand five and nineteen oh five.",
    "Built in 1900, sold for 1,900.": "Built in nineteen hundred, sold for one thousand nine hundred.",
    "About 2,026 people, and 3000 more.": "About two thousand twenty-six people, and three thousand more.",
    "The 1990s, the 2020s and the 90s.": "The nineteen nineties, the twenty twenties and the nineties.",
    # Money, times, places in line.
    "That costs $3.50, or $1 off, or $1,200.": "That costs three dollars and fifty cents, or one dollar off, or one thousand two hundred dollars.",
    "A $2 million prize and $3.5 billion more.": "A two million dollars prize and three point five billion dollars more.",
    "It costs $0.99 and $5.01.": "It costs zero dollars and ninety-nine cents and five dollars and one cent.",
    "At 3:45, 7:05 and 7:00.": "At three forty-five, seven oh five and seven o'clock.",
    "At 7:00 PM, 9:30am and 19:00.": "At seven PM, nine thirty am and nineteen hundred.",
    "The 1st, 2nd, 3rd, 12th, 20th, 21st and 100th.": "The first, second, third, twelfth, twentieth, twenty-first and one hundredth.",
    # Scores and ranges.
    "The Cardinals won 31-24.": "The Cardinals won thirty-one to twenty-four.",
    "From 2025–2026, ages 5 - 12.": "From twenty twenty-five to twenty twenty-six, ages five to twelve.",
    # Beside letters.
    "An F-16, a 4K screen, vitamin B12 and COVID-19.": "An F sixteen, a four K screen, vitamin B twelve and COVID nineteen.",
    "A 5-year-old at 10am.": "A five-year-old at ten am.",
    # Left alone, apart from the digits.
    "Open 24/7 on 12/25.": "Open twenty-four/seven on twelve/twenty-five.",
}


class Spoken(unittest.TestCase):
    def test_every_form(self):
        for text, said in SPOKEN.items():
            with self.subTest(text):
                self.assertEqual(spoken_numbers(text), said)

    def test_no_digit_is_ever_left(self):
        odd = ["1,2,3", "v2.0.1", ".5", "3:1", "2026-12-07", "5-3=2", "$3.999", "1st2nd", "10,00", "9:99", "0", "00", "1e9",
               "−5°", "$", "a1b2c3", "555-1234", "1,000,000,000,000,000"]
        for text in list(SPOKEN) + odd:
            with self.subTest(text):
                self.assertIsNone(re.search(r"\d", spoken_numbers(text)), spoken_numbers(text))

    def test_text_without_digits_is_untouched(self):
        for text in ["Armo knows this one!", "It costs three dollars - or so.", "", "  Ooh,  two   spaces."]:
            self.assertEqual(spoken_numbers(text), text)

    def test_the_words_themselves(self):
        self.assertEqual([cardinal(n) for n in (0, 13, 20, 99, 100, 110, 1000, 1001, 90000, 10 ** 9)],
                         ["zero", "thirteen", "twenty", "ninety-nine", "one hundred", "one hundred ten", "one thousand",
                          "one thousand one", "ninety thousand", "one billion"])
        self.assertEqual([ordinal(n) for n in (1, 2, 3, 5, 8, 9, 11, 12, 13, 30, 42, 101, 1000)],
                         ["first", "second", "third", "fifth", "eighth", "ninth", "eleventh", "twelfth", "thirteenth",
                          "thirtieth", "forty-second", "one hundred first", "one thousandth"])
        self.assertEqual([year(n) for n in (1100, 1776, 1905, 2000, 2009, 2010, 2099)],
                         ["eleven hundred", "seventeen seventy-six", "nineteen oh five", "two thousand", "two thousand nine",
                          "twenty ten", "twenty ninety-nine"])


class InAReply(unittest.TestCase):
    """What reaches the voice, and the history, from Claude's text."""

    def test_speakable_writes_numbers_out(self):
        self.assertEqual(speakable("It is **72°F** and 50% humid in 2026."),
                         "It is seventy-two degrees Fahrenheit and fifty percent humid in twenty twenty-six.")

    def test_a_streamed_reply(self):
        lines = _Lines()
        said = lines.feed("A tornado injured at least 25 people in Arkansas. The Cardinals won 31-24, and it is ")
        said += lines.feed("3:45 now. [timer: 300 | pasta]")
        said += lines.flush()
        self.assertEqual([line.text for line in said],
                         ["A tornado injured at least twenty-five people in Arkansas.",
                          "The Cardinals won thirty-one to twenty-four, and it is three forty-five now."])
        self.assertEqual(lines.memos, [("timer", "300 | pasta")])  # a tag's own numbers are not touched


if __name__ == "__main__":
    unittest.main()
