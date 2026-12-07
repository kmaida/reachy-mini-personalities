"""Numbers as the voice should read them (`rmo_chat/numbers.py`, used by `speakable`)."""

from __future__ import annotations

import random
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rmo_chat.brain import _Lines, speakable  # noqa: E402
from rmo_chat.numbers import cardinal, ordinal, spoken_numbers, year  # noqa: E402

SPOKEN = {
    # What the voice got wrong as digits.
    "The year 2026 is almost over.": "The year twenty twenty-six is almost over.",
    "Mount Everest is about 29,000 feet tall.": "Mount Everest is about twenty-nine thousand feet tall.",
    "We walked 12 miles in 3 hours.": "We walked twelve miles in three hours.",
    "That costs $3.50 at the store.": "That costs three dollars and fifty cents at the store.",
    # Plain numbers.
    "A tornado injured at least 25 people.": "A tornado injured at least twenty-five people.",
    "There are 365 days in a year.": "There are three hundred sixty-five days in a year.",
    "It has 1,234,567 parts.": "It has one million two hundred thirty-four thousand five hundred sixty-seven parts.",
    "Zero is 0 and ten is 10.": "Zero is zero and ten is ten.",
    "25 people came.": "Twenty-five people came.",
    "It is 72.5 degrees, or 3.14 if you ask pi.": "It is seventy-two point five degrees, or three point one four if you ask pi.",
    "Use .5 teaspoons of salt.": "Use point five teaspoons of salt.",
    "It was -5 degrees, then 5.": "It was minus five degrees, then five.",
    "Agent 007 is here.": "Agent zero zero seven is here.",
    "The number 1234567890123456789 is long.":
        "The number one two three four five six seven eight nine zero one two three four five six seven eight nine is long.",
    # Years: 1100 to 1999 always; 2000 to 2099 when the words around say so.
    "In 1999 and 2000, then 2005 and 1905.": "In nineteen ninety-nine and two thousand, then two thousand five and nineteen oh five.",
    "Built in 1900, sold for 1,900.": "Built in nineteen hundred, sold for one thousand nine hundred.",
    "About 2,026 people, and 3000 more.": "About two thousand twenty-six people, and three thousand more.",
    "Your daily goal is 2025 calories.": "Your daily goal is two thousand twenty-five calories.",
    "It opened on December 7, 2026.": "It opened on December seven, twenty twenty-six.",
    "The trail is 1500 feet long.": "The trail is fifteen hundred feet long.",
    "The 1990s, the 2020s and the 90s.": "The nineteen nineties, the twenty twenties and the nineties.",
    "The meeting is on 2026-12-07.": "The meeting is on December seventh, twenty twenty-six.",
    # Money.
    "Or $1 off, or $1,200.": "Or one dollar off, or one thousand two hundred dollars.",
    "It costs $0.99 and $5.01.": "It costs zero dollars and ninety-nine cents and five dollars and one cent.",
    "A $2 million prize and $3.5 billion more.": "A two million dollar prize and three point five billion dollars more.",
    "We need a $20 bill.": "We need a twenty dollar bill.",
    "Gas is $3.499 a gallon.": "Gas is three point four nine nine dollars a gallon.",
    "Your balance is -$25.": "Your balance is minus twenty-five dollars.",
    "The project could cost $2–3 million.": "The project could cost two to three million dollars.",
    "The car costs $30k, the house $2M.": "The car costs thirty thousand dollars, the house two million dollars.",
    "The bill would cost $1,000,000,000,000.": "The bill would cost one trillion dollars.",
    "It costs \u00a310, or \u20ac2.50, or 50\u00a2.": "It costs ten pounds, or two euros and fifty cents, or fifty cents.",
    # Times.
    "At 3:45, 7:05 and 7:00.": "At three forty-five, seven oh five and seven o'clock.",
    "At 7:00 PM, 9:30am and 19:00.": "At seven PM, nine thirty am and nineteen hundred.",
    "The last train leaves at 00:00, the first at 0:30.": "The last train leaves at midnight, the first at twelve thirty.",
    "There is 1:00 left in the game, then 0:45 remaining.": "There is one minute left in the game, then forty-five seconds remaining.",
    "The winning time was 1:02:03.": "The winning time was one hour, two minutes, three seconds.",
    "Open 9:00-5:00, lunch 12-1:30 PM.": "Open nine o'clock to five o'clock, lunch twelve to one thirty PM.",
    # Ratios.
    "Mix them in a ratio of 3:10.": "Mix them in a ratio of three to ten.",
    "The map scale is 1:10,000, and they won 3:1.": "The map scale is one to ten thousand, and they won three to one.",
    # Places in line.
    "The 1st, 2nd, 3rd, 12th, 20th, 21st and 100th.": "The first, second, third, twelfth, twentieth, twenty-first and one hundredth.",
    "The channel just got its 21,001st subscriber.": "The channel just got its twenty-one thousand first subscriber.",
    # Scores, ranges and sums.
    "The Cardinals won 31-24.": "The Cardinals won thirty-one to twenty-four.",
    "From 2025–2026, ages 5 - 12.": "From twenty twenty-five to twenty twenty-six, ages five to twelve.",
    "Expect 2.5-3.5 inches of snow.": "Expect two point five to three point five inches of snow.",
    "For homework, 5-3=2 and 2+2=4.": "For homework, five minus three equals two and two plus two equals four.",
    "Then 3 x 4 = 12 and 8 ÷ 2 = 4.": "Then three times four equals twelve and eight divided by two equals four.",
    # Numbers to dial.
    "Call 911 if there is a fire.": "Call nine one one if there is a fire.",
    "That is a job for 911 or 988.": "That is a job for nine one one or nine eight eight.",
    "Call 555-1234 or 555-123-4567.": "Call five five five, one two three four or five five five, one two three, four five six seven.",
    "Their number is (555) 123-4567.": "Their number is five five five, one two three, four five six seven.",
    "The ZIP code is 90210, so text 741741.": "The ZIP code is nine zero two one zero, so text seven four one seven four one.",
    "It costs 911 dollars? No: 1,911.": "It costs nine one one dollars? No: one thousand nine hundred eleven.",
    # Beside letters and signs.
    "An F-16, a 4K screen, vitamin B12 and COVID-19.": "An F sixteen, a four K screen, vitamin B twelve and COVID nineteen.",
    "A 5-year-old at 10am.": "A five-year-old at ten am.",
    "100s of F-16s and two 737s.": "One hundreds of F sixteens and two seven hundred thirty-sevens.",
    "The room is 25 m², and CO₂ is rising.": "The room is twenty-five m squared, and CO two is rising.",
    "It snowed 2½ inches; add ½ cup.": "It snowed two and a half inches; add one half cup.",
    # Hyphens that have nothing to do with a number stay.
    "Bring 2 umbrellas- one for each of us.": "Bring two umbrellas- one for each of us.",
    "Pre- and post-game coverage starts at 6.": "Pre- and post-game coverage starts at six.",
    # Left alone, apart from the digits.
    "Open 24/7 on 12/25.": "Open twenty-four/seven on twelve/twenty-five.",
}


class Spoken(unittest.TestCase):
    def test_every_form(self):
        for text, said in SPOKEN.items():
            with self.subTest(text):
                self.assertEqual(spoken_numbers(text), said)

    def test_no_digit_is_ever_left_and_nothing_raises(self):
        odd = ["1,2,3", "v2.0.1", ".5", "3:1", "5-3=2", "$3.999", "1st2nd", "10,00", "9:99", "0", "00", "1e9", "1e-3",
               "−5°", "$", "a1b2c3", "1,000,000,000,000,000,000,000", "That's the 2,000,000,000,000th digit.",
               "9" * 5000, "$" + "9" * 30, "9" * 30 + "th", "12:34:56:78", "1:2:3", "$-5", "-$-5", "(555)555-5555", "1-2-3-4",
               "737-800", "12-23 through 12-27", "10²", "½", "0:00:00", "24:00", "99:99", "$1.5k", "$.50", "1..2",
               "5%", "#1", "1/2", "+1", "=1", "1=", "1+", "x1", "1 x", "call 1", "call 12345678", "zip 1"]
        rng = random.Random(20261207)
        alphabet = "0123456789" * 3 + " .,:;-–$%+=()/'\"stndrhKmbx²½₂ACal zip"
        fuzz = ["".join(rng.choice(alphabet) for _ in range(rng.randrange(1, 40))) for _ in range(5000)]
        for text in list(SPOKEN) + odd + fuzz:
            with self.subTest(text[:60]):
                out = spoken_numbers(text)
                self.assertIsNone(re.search(r"[\d²³½¼¾₀-₉]", out), out[:200])

    def test_text_without_digits_is_untouched(self):
        for text in ["Armo knows this one!", "It costs three dollars - or so.", "", "  Ooh,  two   spaces.", "Pre- and post-game."]:
            self.assertEqual(spoken_numbers(text), text)

    def test_the_words_themselves(self):
        self.assertEqual([cardinal(n) for n in (0, 13, 20, 99, 100, 110, 1000, 1001, 90000, 10 ** 9, 10 ** 12, 10 ** 18 - 1)][:11],
                         ["zero", "thirteen", "twenty", "ninety-nine", "one hundred", "one hundred ten", "one thousand",
                          "one thousand one", "ninety thousand", "one billion", "one trillion"])
        self.assertEqual([ordinal(n) for n in (1, 2, 3, 5, 8, 9, 11, 12, 13, 30, 42, 101, 1000, 21001, 2 * 10 ** 12)],
                         ["first", "second", "third", "fifth", "eighth", "ninth", "eleventh", "twelfth", "thirteenth",
                          "thirtieth", "forty-second", "one hundred first", "one thousandth", "twenty-one thousand first",
                          "two trillionth"])
        self.assertEqual([year(n) for n in (1100, 1776, 1905, 2000, 2009, 2010, 2099)],
                         ["eleven hundred", "seventeen seventy-six", "nineteen oh five", "two thousand", "two thousand nine",
                          "twenty ten", "twenty ninety-nine"])


class InAReply(unittest.TestCase):
    """What reaches the voice, and the history, from Claude's text."""

    def test_number_one(self):
        self.assertEqual(speakable("We are #1, and #hashtags stay words."), "We are number one, and hashtags stay words.")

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
