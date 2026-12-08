"""The forecast for RMO's home, so the weather needs no web search.

A search for the weather took RMO about ten seconds, and three sources gave
three highs for the same day (2026-12-07). So a thread reads the US National
Weather Service's forecast (api.weather.gov: free, no account, US only) for the
spot in RMO_LAT and RMO_LON every half hour, and brain.py hands it to Claude in
words with each message. Only those two numbers leave this Mac for it.

What Claude gets, about 315 tokens (measured on 2026-12-07):

    Forecast for home, read Monday at 6:32 PM:
    Now: 33, mostly clear, wind 8 mph
    Tonight: partly cloudy, low 27, precipitation 2%
    Tuesday: mostly sunny, high 42; night mostly cloudy, low 26

Whose forecast it is, and that it is in Fahrenheit, is in the system prompt
(WEATHER_FORECAST in brain.py), which is cached. A period's line also has the
forecaster's own sentence about how much snow or rain to expect, when there is
one. Wind and gusts after now are left out.

A read that fails, or doesn't look as expected, changes nothing: the last
forecast stays, and is handed over until it is STALE_S old. After that, or
before the first read, Claude gets none and searches the web as before.
"""

from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
import urllib.request
from collections.abc import Callable
from datetime import datetime

log = logging.getLogger("rmo.weather")

LAT = os.environ.get("RMO_LAT", "").strip()
LON = os.environ.get("RMO_LON", "").strip()
POINT = "https://api.weather.gov/points/{},{}"
REFRESH_S = 30 * 60
RETRY_S = 5 * 60  # after a read that failed
STALE_S = 3 * 60 * 60  # an older forecast is not handed to Claude
TIMEOUT_S = 10
# The forecaster's sentences end with a full stop and a space; "0.5 inches" has a full stop too.
_SENTENCE_END = re.compile(r"\.(?:\s+|$)")
# "New snow accumulation of 1 to 3 inches possible.", "New rainfall amounts between a tenth and quarter of an inch possible."
_AMOUNT = re.compile(r"\b(?:accumulation|amounts)\b", re.I)


def get_json(url: str) -> dict:
    # The weather service wants every client to name itself; any name will do.
    request = urllib.request.Request(url, headers={"User-Agent": "rmo-home-robot", "Accept": "application/geo+json"})
    with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
        return json.load(response)


def _at(stamp: str) -> float:
    return datetime.fromisoformat(stamp).timestamp()


def _degrees(entry: dict) -> int:
    if entry["temperatureUnit"] != "F":  # the prompt says Fahrenheit
        raise ValueError(f"temperatures in {entry['temperatureUnit']}")
    return entry["temperature"]


def _period(entry: dict) -> tuple[str, float, bool, str]:
    """A day or a night as the service sends it: its name, when it ends,
    whether it is a day, and what Claude is told about it."""
    day = entry["isDaytime"]
    chance = (entry.get("probabilityOfPrecipitation") or {}).get("value")
    amounts = [s.strip() for s in _SENTENCE_END.split(entry.get("detailedForecast") or "") if _AMOUNT.search(s)]
    words = (f"{entry['shortForecast'].lower()}, {'high' if day else 'low'} {_degrees(entry)}"
             + (f", precipitation {chance}%" if chance else "") + (f" ({'; '.join(amounts)})" if amounts else ""))
    return entry["name"], _at(entry["endTime"]), day, words


def _hour(entry: dict) -> tuple[float, float, str]:
    """An hour: when it starts and ends, and the line about it."""
    return (_at(entry["startTime"]), _at(entry["endTime"]),
            f"Now: {_degrees(entry)}, {entry['shortForecast'].lower()}, wind {entry['windSpeed']}")


def describe(read_at: float, periods: list[tuple], hours: list[tuple], now: float) -> str:
    """The forecast in words, as of `now`: a line about this hour, then a line
    for each day with its night. Periods that have ended are left out."""
    lines = [f"Forecast for home, read {datetime.fromtimestamp(read_at):%A at %-I:%M %p}:"]
    lines += [words for start, end, words in hours if start <= now < end][:1]
    ahead = [p for p in periods if p[1] > now]
    while ahead:
        name, _, day, words = ahead.pop(0)
        if day and ahead and not ahead[0][2]:
            words += f"; night {ahead.pop(0)[3]}"
        lines.append(f"{name}: {words}")
    return "\n".join(lines)


class Forecast:
    def __init__(self, lat: str, lon: str, get: Callable[[str], dict] = get_json, clock: Callable[[], float] = time.time):
        self.lat, self.lon = lat, lon
        self._get, self._clock = get, clock
        self._urls: tuple[str, str] | None = None  # where the service keeps home's forecast, and the hour-by-hour one
        # When it was read, the periods and the hours. Replaced whole, never changed: a reply sees the old or the new.
        self._read: tuple[float, list[tuple], list[tuple]] | None = None

    def start(self) -> "Forecast":
        """Keep the forecast fresh from now on, on a thread that ends with the app."""
        threading.Thread(target=self._keep_fresh, name="forecast", daemon=True).start()
        return self

    def _keep_fresh(self) -> None:
        while True:
            time.sleep(REFRESH_S if self.refresh() else RETRY_S)

    def refresh(self) -> bool:
        """Read the forecast once. False if that didn't work: the last one stays."""
        try:
            if self._urls is None:
                point = self._get(POINT.format(self.lat, self.lon))["properties"]
                self._urls = point["forecast"], point["forecastHourly"]
            now = self._clock()
            periods = [_period(entry) for entry in self._get(self._urls[0])["properties"]["periods"]]
            if not any(end > now for _, end, _, _ in periods):
                raise ValueError("none of its periods is still to come")
        except Exception as e:  # the network, the service, or a reply that isn't as expected: all a failed read
            log.warning("couldn't read the forecast (%s: %s)", type(e).__name__, e)
            return False
        try:
            hours = [_hour(entry) for entry in self._get(self._urls[1])["properties"]["periods"]]
        except Exception as e:  # the line about now is extra: the forecast is good without it
            log.info("no hour-by-hour forecast this time (%s: %s)", type(e).__name__, e)
            hours = []
        self._read = (now, periods, hours)
        log.info("forecast read: %d periods, %d hours", len(periods), len(hours))
        return True

    def in_words(self) -> str:
        """The forecast for Claude, or nothing: not read yet, or too old."""
        read, now = self._read, self._clock()
        if read is None or now - read[0] > STALE_S:
            return ""
        return describe(*read, now)
