"""Checks for the forecast and for cut-off replies that need no robot, no
network and no Claude: `.venv/bin/python -m unittest discover tests`.

  - the forecast is put in words: a line for now and one for each day with its
    night, periods that have ended left out, how much snow is expected kept
  - a read that fails, or isn't as expected, keeps the last forecast; an old
    forecast isn't handed over
  - the forecast goes to Claude with each message, and the system prompt speaks
    of it only when there is one
  - when RMO's reply isn't heard to the end, what Claude was about to say stays
    beside the message it was answering, marked as unheard

The weather service is replaced by a stand-in that answers with replies written
here, shaped like the real ones (2026-12-07). Whether Claude then answers from
the forecast without searching was asked of Claude itself (see "The weather at
home" in the README).
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_memory import _Claude  # noqa: E402

from rmo_chat import brain as brain_mod  # noqa: E402
from rmo_chat.brain import CUT_OFF, Brain, system_prompt  # noqa: E402
from rmo_chat.memory import Notes  # noqa: E402
from rmo_chat.timers import Timers  # noqa: E402
from rmo_chat.weather import STALE_S, Forecast  # noqa: E402

MONDAY_6PM = datetime(2026, 12, 7, 18, 0).astimezone()
HEADER = "Forecast for home, read Monday at 6:00 PM:"
POINT = {"properties": {"forecast": "https://weather.test/forecast", "forecastHourly": "https://weather.test/hourly"}}


def at(day: int, hour_of_day: int) -> datetime:
    return MONDAY_6PM.replace(day=day, hour=hour_of_day)


def sent(name: str, start: datetime, hours: int, temperature: int, short: str, daytime: bool,
         chance: int | None = None, detailed: str = "") -> dict:
    """A period as the weather service sends it."""
    return {"name": name, "startTime": start.isoformat(), "endTime": (start + timedelta(hours=hours)).isoformat(),
            "isDaytime": daytime, "temperature": temperature, "temperatureUnit": "F",
            "probabilityOfPrecipitation": {"unitCode": "wmoUnit:percent", "value": chance},
            "windSpeed": "8 mph", "shortForecast": short, "detailedForecast": detailed or f"{short}."}


def reply_of(*periods) -> dict:
    return {"properties": {"periods": list(periods)}}


TONIGHT = sent("Tonight", at(7, 18), 12, 27, "Partly Cloudy", False, 2)
TUESDAY = sent("Tuesday", at(8, 6), 12, 42, "Mostly Sunny", True, 0,
               "Mostly sunny. High near 42. West southwest wind 8 to 14 mph, with gusts as high as 24 mph.")
TUESDAY_NIGHT = sent("Tuesday Night", at(8, 18), 12, 26, "Mostly Cloudy", False)
WEDNESDAY = sent("Wednesday", at(9, 6), 12, 30, "Snow Likely", True, 70,
                 "Snow likely, mainly after 1pm. Cloudy, with a high near 30. Chance of precipitation is 70%."
                 " New snow accumulation of 0.5 to 1 inches possible.")
FORECAST = reply_of(TONIGHT, TUESDAY, TUESDAY_NIGHT, WEDNESDAY)
HOURLY = reply_of(sent("", at(7, 18), 1, 33, "Mostly Clear", False), sent("", at(7, 19), 1, 31, "Partly Cloudy", False))


class Service:
    """Stands in for the weather service: answers each address with what the
    test put there (an exception is raised), and keeps the addresses asked for."""

    def __init__(self):
        self.asked: list[str] = []
        self.forecast, self.hourly = FORECAST, HOURLY

    def __call__(self, url: str):
        self.asked.append(url)
        reply = POINT if "/points/" in url else self.hourly if url.endswith("/hourly") else self.forecast
        if isinstance(reply, Exception):
            raise reply
        return reply


class _Home(unittest.TestCase):
    def setUp(self):
        self.service, self.now = Service(), MONDAY_6PM.timestamp()
        self.forecast = Forecast("40.123", "-83.456", get=self.service, clock=lambda: self.now)


class TheForecast(_Home):
    def test_now_and_a_line_for_each_day_with_its_night(self):
        self.assertEqual(self.forecast.in_words(), "")  # not read yet
        self.assertTrue(self.forecast.refresh())
        self.assertEqual(self.forecast.in_words().splitlines(), [
            HEADER,
            "Now: 33, mostly clear, wind 8 mph",
            "Tonight: partly cloudy, low 27, precipitation 2%",
            # No chance of rain (0, or no number): none is given. The wind and gusts are left out.
            "Tuesday: mostly sunny, high 42; night mostly cloudy, low 26",
            # How much snow, in the forecaster's words; the full stop in "0.5" doesn't end the sentence.
            "Wednesday: snow likely, high 30, precipitation 70% (New snow accumulation of 0.5 to 1 inches possible)",
        ])
        self.assertEqual(self.service.asked, ["https://api.weather.gov/points/40.123,-83.456",
                                              "https://weather.test/forecast", "https://weather.test/hourly"])

    def test_as_time_passes(self):
        self.forecast.refresh()
        self.now = at(7, 19).timestamp()
        self.assertEqual(self.forecast.in_words().splitlines()[1], "Now: 31, partly cloudy, wind 8 mph")
        self.now = at(7, 20).timestamp()  # past the hours that were read: no line about now
        self.assertEqual(self.forecast.in_words().splitlines()[1], "Tonight: partly cloudy, low 27, precipitation 2%")
        self.now = at(7, 21).timestamp() + 1  # three hours old: Claude searches instead
        self.assertEqual(self.forecast.in_words(), "")

    def test_periods_that_have_ended_are_left_out(self):
        self.now = at(8, 18).timestamp()  # Tuesday evening: Tonight and Tuesday are over
        self.service.hourly = reply_of()
        self.forecast.refresh()
        self.assertEqual(self.forecast.in_words().splitlines()[1:], [
            "Tuesday Night: mostly cloudy, low 26",  # a night whose day has ended stands under its own name
            "Wednesday: snow likely, high 30, precipitation 70% (New snow accumulation of 0.5 to 1 inches possible)"])

    def test_a_read_that_fails_keeps_the_last_forecast(self):
        self.forecast.refresh()
        before = self.forecast.in_words()
        for trouble in (OSError("no network"), {"status": 503}, None, reply_of(), reply_of({"name": "Tonight"}),
                        reply_of(TONIGHT, dict(TUESDAY, shortForecast=None)), reply_of(dict(TONIGHT, temperatureUnit="C")),
                        reply_of(sent("Sunday", at(6, 6), 12, 40, "Sunny", True))):  # every period over already
            self.service.forecast = trouble
            with self.assertLogs("rmo.weather", "WARNING"):
                self.assertFalse(self.forecast.refresh(), trouble)
            self.assertEqual(self.forecast.in_words(), before, trouble)
        self.now += STALE_S + 1
        self.assertEqual(self.forecast.in_words(), "")

    def test_no_hour_by_hour_forecast_is_no_trouble(self):
        for trouble in (OSError("no network"), {"status": 503}, reply_of(), reply_of({"temperature": 33})):
            self.service.hourly = trouble
            self.assertTrue(self.forecast.refresh(), trouble)
            self.assertEqual(self.forecast.in_words().splitlines()[1], "Tonight: partly cloudy, low 27, precipitation 2%")


class _Brain(_Home):
    def setUp(self):
        super().setUp()
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.claude = _Claude()
        patch = mock.patch.object(brain_mod.anthropic, "Anthropic", return_value=self.claude)
        patch.start()
        self.addCleanup(patch.stop)
        self.timers = Timers(Path(self.dir.name) / "timers.json")
        self.brain = self.start(self.forecast)

    def start(self, forecast: Forecast | None) -> Brain:
        return Brain(Notes(Path(self.dir.name) / "notes.md"), self.timers, forecast=forecast)

    def turn(self, heard: str, reply: str) -> str:
        self.claude.replies.append(reply)
        return " ".join(line.text for line in self.brain.reply(heard))

    def sent(self) -> str:
        """What went with the last message beside the person's words."""
        return self.claude.sent[-1]["messages"][-1]["content"]


class WithEachMessage(_Brain):
    def test_the_forecast_goes_with_each_message_and_the_system_prompt_never_changes(self):
        self.turn("Armo, hello!", "Hello, hello, my friend!")
        self.assertNotIn("Forecast", self.sent())  # not read yet: RMO would search
        self.forecast.refresh()
        self.turn("Armo, what's the weather tomorrow?", "Tomorrow looks mostly sunny, with a high of forty-two.")
        self.assertTrue(self.sent().endswith(self.forecast.in_words()))
        self.assertIn("\nTuesday: mostly sunny, high 42; night mostly cloudy, low 26\n", self.sent())
        self.now += STALE_S + 1
        self.turn("And the day after?", "Armo thinks snow is coming!")
        self.assertNotIn("Forecast", self.sent())  # too old to tell anyone
        systems = [request["system"] for request in self.claude.sent]
        self.assertEqual(systems, [systems[0]] * 3)
        self.assertNotIn("Forecast for home", repr(self.brain.history))  # it is never kept in the history

    def test_the_prompt_speaks_of_the_forecast_only_when_there_is_one(self):
        with mock.patch.object(brain_mod, "CITY", "Maple Falls"), mock.patch.object(brain_mod, "REGION", "Ohio"):
            with_one, without_one = self.start(self.forecast).system, self.start(None).system
            self.assertEqual((with_one, without_one), (system_prompt([], forecast=True), system_prompt([])))
        self.assertTrue(HEADER.startswith("Forecast for home"))  # the heading the prompt names
        for words in ("You live in Maple Falls, Ohio.", 'under "Forecast for home"', "in degrees Fahrenheit",
                      "answer from it and don't search", "Another place always needs a search"):
            self.assertIn(words, with_one)
        self.assertIn("You live in Maple Falls, Ohio.", without_one)
        self.assertNotIn("Forecast for home", without_one)


class CutOff(_Brain):
    ASKED = "Maple Falls, Ohio."
    REPLY = ("Tomorrow in Maple Falls will be partly cloudy, Kim. The forecast says a high of forty-five degrees"
             " and a low of twenty-eight. Armo likes that!")

    def talked_over(self, heard: str, sentences: int) -> list[dict]:
        """RMO starts REPLY, the app takes `sentences` of it for the voice, and
        someone talks over it when `heard` has played. The exchange, as the
        history has it."""
        self.claude.replies.append(self.REPLY)
        reply = self.brain.reply(self.ASKED)
        for _ in range(sentences):
            next(reply)
        reply.close()
        self.brain.cut_short(heard)
        return self.brain.history[-2:]

    def test_what_rmo_was_about_to_say_stays_beside_the_message(self):
        # 2026-12-07: "What's the temperature?" was said over the sentence that had it.
        asked, said = self.talked_over("Tomorrow in Maple Falls will be partly cloudy, Kim.", 2)
        self.assertEqual(said, {"role": "assistant", "content": "Tomorrow in Maple Falls will be partly cloudy, Kim."})
        self.assertEqual(asked["content"], self.ASKED + ' [Nobody heard the end of your answer to this. You were about to say:'
                         ' "The forecast says a high of forty-five degrees and a low of twenty-eight."]')
        self.assertNotIn("Armo likes", asked["content"])  # the third sentence was still in Claude's stream
        # Claude gets it with the next message.
        self.claude.replies.append("A high of forty-five and a low of twenty-eight, Kim!")
        list(self.brain.reply("What's the temperature?", interrupting=True, named=False))
        self.assertEqual(self.claude.sent[-1]["messages"][-4:-2], [asked, said])

    def test_cut_off_in_the_middle_of_a_sentence_or_before_the_first_word(self):
        asked, said = self.talked_over("Tomorrow in Maple Falls will", 1)
        self.assertEqual((asked["content"], said["content"]),
                         (self.ASKED + CUT_OFF.format(rest="be partly cloudy, Kim."), "Tomorrow in Maple Falls will"))
        asked, said = self.talked_over("", 1)
        self.assertEqual((asked["content"], said["content"]),
                         (self.ASKED + CUT_OFF.format(rest="Tomorrow in Maple Falls will be partly cloudy, Kim."), "..."))

    def test_nothing_is_added_when_there_is_nothing_to_add(self):
        heard = "Tomorrow in Maple Falls will be partly cloudy, Kim."
        self.assertEqual(self.talked_over(heard, 1)[0]["content"], self.ASKED)  # all of it was heard
        # The voice made nothing of the first sentence and the second played: what was heard isn't the start.
        self.assertEqual(self.talked_over("The forecast says a high", 2)[0]["content"], self.ASKED)
        self.turn("Armo, hello!", "Hello, hello, my friend!")  # and a reply heard to the end is left alone
        self.assertEqual(self.brain.history[-2]["content"], "Armo, hello!")

    def test_the_words_only_never_a_tag_and_what_the_reply_set_stays(self):
        # Claude's stream had ended, so the timer was set; then someone talked over the first sentence.
        self.turn("Armo, five minutes for the pasta.", "Okay, five minutes, starting now! Armo loves pasta! [timer: 300 | pasta]")
        self.brain.cut_short("Okay, five")
        self.assertEqual(self.brain.history[-2]["content"],
                         "Armo, five minutes for the pasta." + CUT_OFF.format(rest="minutes, starting now! Armo loves pasta!"))
        self.assertEqual(len(self.timers.items), 1)


if __name__ == "__main__":
    unittest.main()
