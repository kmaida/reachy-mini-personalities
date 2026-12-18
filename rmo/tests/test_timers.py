"""Checks for RMO's timers and reminders that need no robot and no Claude: `.venv/bin/python -m unittest discover tests`.

  - [timer: ...], [remind: ...] and [cancel: ...] in a reply are found, and never spoken
  - seconds count from when the person asked; a date and time is the Mac's local time
  - limits on how soon, how far ahead and how many; cancelling by label; the file, read back after a restart
  - each is said when due and once more half a minute later, unless someone answers
  - in the app's own loop, with stand-ins for the robot: said on time, never over a person or over RMO's own
    reply, said during a nap without getting up, and said late if it came due while RMO was off

The clock is a made-up one that only moves when the test (or a stand-in) moves it.
"""

from __future__ import annotations

import math
import queue
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_memory import _Claude  # noqa: E402

from rmo_chat import app as app_mod  # noqa: E402
from rmo_chat import brain as brain_mod  # noqa: E402
from rmo_chat import listen as listen_mod  # noqa: E402
from rmo_chat.app import DUE_MOVE, RMOChat  # noqa: E402
from rmo_chat.social import Social  # noqa: E402
from rmo_chat.brain import Brain, Line, _Lines  # noqa: E402
from rmo_chat.gate import Gate  # noqa: E402
from rmo_chat.listen import Draft, Listener, Opening, Turn  # noqa: E402
from rmo_chat.memory import Notes  # noqa: E402
from rmo_chat.motion import SPEAKING  # noqa: E402
from rmo_chat.robot_audio import RobotAudio  # noqa: E402
from rmo_chat.timers import AGAIN_S, LATE_S, MAX_LABEL, Timers  # noqa: E402

SIX_PM = datetime(2026, 12, 6, 18, 0).timestamp()  # a Sunday


class Clock:
    """The Mac's clock, made up: it moves only when told to."""

    def __init__(self, t: float = SIX_PM):
        self.t = t

    def __call__(self) -> float:
        return self.t

    def sleep(self, seconds: float) -> None:
        self.t += seconds


class _Case(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = Path(self.dir.name) / "memory" / "timers.json"
        self.clock = Clock()
        self.timers = self.start()

    def start(self, **kw) -> Timers:
        """RMO starting up: a new reader of the same file."""
        return Timers(self.path, now=self.clock, **kw)


def parse(reply: str, chunk: int = 3) -> tuple[list[Line], list[tuple[str, str]]]:
    """Feed a reply the way it streams in; the lines to say and the tags."""
    lines, out = _Lines(), []
    for i in range(0, len(reply), chunk):
        out += lines.feed(reply[i:i + chunk])
    return out + lines.flush(), lines.memos


class Tags(unittest.TestCase):
    def test_found_and_never_spoken_however_it_streams_in(self):
        replies = {
            "Okay, five minutes, starting now! [timer: 300 | pasta]": ("timer", "300 | pasta"),
            "[yes] Armo will remind you at seven! [remind: 2026-12-07 07:00 | take the trash out.]":
                ("remind", "2026-12-07 07:00 | take the trash out."),
            "Okay! [ Timer : 5400|Dr. Lee's cake ] It will be yummy.": ("timer", "5400|Dr. Lee's cake"),
            "The pasta timer is gone! [cancel: pasta]": ("cancel", "pasta"),
        }
        for reply, tag in replies.items():
            for chunk in (1, 2, 5, 9, 200):
                said, memos = parse(reply, chunk)
                spoken = " ".join(line.text for line in said)
                self.assertEqual(memos, [tag], (reply, chunk))
                for word in ("[", "]", "|", "300", "5400", "2026", "cancel", "trash", "Lee"):
                    self.assertNotIn(word, spoken, (reply, chunk))

    def test_beside_a_memory_tag(self):
        said, memos = parse("Armo has both! [remember: Sam's recital is on December 19, 2026]"
                            " [remind: 2026-12-19 09:00 | Sam's recital]")
        self.assertEqual(said, [Line("Armo has both!")])
        self.assertEqual([kind for kind, _ in memos], ["remember", "remind"])

    def test_a_quiet_reply_and_a_cut_off_tag_set_nothing(self):
        self.assertEqual(parse("[quiet] [timer: 300 | pasta]"), ([], []))
        lines = _Lines()
        self.assertEqual(lines.feed("Okay, five minutes! [timer: 300 | pas"), [Line("Okay, five minutes!")])
        self.assertEqual((lines.flush(), lines.memos), ([], []))


class Setting(_Case):
    def test_seconds_count_from_when_the_person_asked(self):
        asked = self.clock()
        self.clock.sleep(4)  # RMO's reply took four seconds
        item = self.timers.set("timer", "300 | pasta", asked)
        self.assertEqual((item.kind, item.label, item.at), ("timer", "pasta", asked + 300))
        self.assertEqual(self.timers.set("timer", " 90 seconds |").at, self.clock() + 90)

    def test_a_date_and_time_is_the_macs_local_time(self):
        item = self.timers.set("remind", "2026-12-07 07:00 | take the trash out.")
        self.assertEqual((item.kind, item.label), ("reminder", "take the trash out"))
        self.assertEqual(datetime.fromtimestamp(item.at), datetime(2026, 12, 7, 7, 0))
        # "At six", asked at six and a few seconds, is now, not too late.
        self.clock.sleep(20)
        self.assertEqual(self.timers.set("remind", "2026-12-06T18:00 | dinner").at, SIX_PM)

    def test_what_is_not_set(self):
        for text, why in {
            "4 | too quick": "too soon",
            "soon | pasta": "no time it can read",
            "| pasta": "no time it can read",
            "2026-12-07 25:00 | pasta": "no time it can read",
            "7:00 | trash": "no time it can read",
            "2026-12-06 17:00 | an hour ago": "in the past",
            "2028-12-07 07:00 | two years on": "too far ahead",
            "99999999 | three years of seconds": "too far ahead",
            "300 | " + "x" * (MAX_LABEL + 1): "label too long",
            "300 | Everything.": "no label it can use",  # it would cancel all the others with it
        }.items():
            self.assertEqual(self.timers.set("timer", text), why, text)
        self.assertEqual(self.timers.items, [])
        self.assertFalse(self.path.exists())

    def test_full_keeps_what_it_has(self):
        timers = self.start(max_waiting=3)
        for label in ("pasta", "eggs", "tea"):
            timers.set("timer", f"300 | {label}")
        self.assertEqual(timers.set("timer", "300 | rice"), "full")
        self.assertEqual([item.label for item in timers.items], ["pasta", "eggs", "tea"])
        self.assertIn("(3 of 3). They are full: you can't set another.", timers.listing())

    def test_cancel_by_label(self):
        for label in ("pasta", "pasta", "Sam's eggs", "five minute"):
            self.timers.set("timer", f"300 | {label}")
        self.timers.set("remind", "2026-12-07 07:00 | take the trash out")
        for near in ("past", "eggs", "trash", "take the trash", ""):
            self.assertEqual(self.timers.cancel(near), [], near)
        self.assertEqual(len(self.timers.cancel("The pasta timers.")), 2)  # both of that name
        self.assertEqual(len(self.timers.cancel("sams eggs")), 1)
        self.assertEqual(len(self.timers.cancel("Take the trash out!")), 1)
        self.assertEqual([item.label for item in self.start().items], ["five minute"])
        self.timers.set("timer", "60 |")
        self.assertEqual(self.timers.cancel(" "), [])  # an empty tag cancels nothing
        self.assertEqual(len(self.timers.cancel("timer")), 1)  # the one with no label
        self.assertEqual(len(self.timers.cancel("Everything.")), 1)
        self.assertEqual(self.start().items, [])

    def test_saved_and_read_back_by_a_new_reader(self):
        self.assertEqual(self.timers.items, [])  # no file yet
        self.timers.set("timer", "300 | pasta")
        self.timers.set("remind", "2026-12-07 07:00 | take the trash out")
        self.assertEqual(self.start().items, self.timers.items)
        self.assertEqual(len(self.start().items), 2)

    def test_a_broken_file_starts_empty(self):
        self.path.parent.mkdir(parents=True)
        for broken in ("{not json", '{"kind": "timer"}', '[{"kind": "timer"}]', "[3]",
                       '[{"kind": "timer", "label": "pasta", "at": NaN}]',
                       '[{"kind": "timer", "label": "pasta", "at": 1e300}]'):
            self.path.write_text(broken)
            with self.assertLogs("rmo.timers", "ERROR"):
                self.assertEqual(self.start().items, [])

    def test_what_claude_is_told(self):
        self.assertEqual(self.timers.listing(), "Your timers and reminders: none.")
        self.timers.set("remind", "2026-12-07 07:00 | take the trash out")
        self.timers.set("timer", "250 | pasta")
        self.timers.set("timer", "5400 |")
        self.timers.set("remind", "2026-12-09 09:20 | Sam's recital")
        self.clock.sleep(10)
        self.assertEqual(self.timers.listing(), "\n".join([
            "Your timers and reminders (4 of 10).",
            '- timer "pasta": due in 4 minutes, on Sunday, December 6, 2026, 6:04 PM',
            "- timer with no label: due in 1 hour 30 minutes, on Sunday, December 6, 2026, 7:30 PM",  # 10 seconds less
            '- reminder "take the trash out": due in 13 hours, on Monday, December 7, 2026, 7:00 AM',
            '- reminder "Sam\'s recital": due in 2 days 15 hours, on Wednesday, December 9, 2026, 9:20 AM',
        ]))


class ComingDue(_Case):
    def test_said_when_due_and_once_more(self):
        pasta = self.timers.set("timer", "300 | pasta")
        self.clock.sleep(299)
        self.assertEqual(self.timers.due(), [])
        self.assertEqual(self.timers.due(within=4), [pasta])  # the app makes the line a little early
        self.clock.sleep(1)
        self.assertEqual(self.timers.due(), [pasta])
        self.assertEqual(self.timers.line(pasta), "Ding ding ding, the pasta timer is done!")
        self.timers.said(pasta)
        self.assertEqual(self.timers.due(), [])
        self.assertIn("your voice just said it's due", self.timers.listing())
        self.clock.sleep(AGAIN_S)
        self.assertEqual(self.start().due(), [pasta])  # even across a restart
        self.assertEqual(self.timers.line(pasta), "Armo says it one more time, the pasta timer is done!")
        self.timers.said(pasta)
        self.clock.sleep(3600)
        self.assertEqual((self.timers.due(), self.start().items), ([], []))  # twice, and gone

    def test_not_said_again_once_someone_answered(self):
        pasta = self.timers.set("timer", "300 | pasta")
        eggs = self.timers.set("timer", "600 | eggs")
        self.assertEqual(self.timers.answered(), [])  # nothing has been said yet: both stay
        self.clock.sleep(300)
        self.timers.said(pasta)
        self.assertEqual(self.timers.answered(), [pasta])
        self.assertEqual(self.start().items, [eggs])

    def test_the_lines(self):
        says = {
            ("timer", "pasta"): "Ding ding ding, the pasta timer is done!",
            ("timer", "The pasta timer"): "Ding ding ding, the pasta timer is done!",
            ("timer", "five minute"): "Ding ding ding, the five minute timer is done!",
            ("timer", ""): "Ding ding ding, the timer is done!",
            ("remind", "take the trash out"): "Ding dong, Armo has a reminder: take the trash out!",
            ("remind", ""): "Ding dong, Armo has a reminder for you!",
        }
        for (kind, label), line in says.items():
            self.assertEqual(self.timers.line(self.timers.set(kind, f"60 | {label}")), line)
        self.timers.cancel("everything")
        eggs = self.timers.set("timer", "60 | Sam's eggs")
        trash = self.timers.set("remind", "60 | take the trash out")
        self.clock.sleep(600)  # RMO was off, or the Mac asleep
        self.assertEqual(self.timers.line(eggs), "Oh no, Armo is late! The Sam's eggs timer finished a while ago.")
        self.assertEqual(self.timers.line(trash), "Oh no, Armo is late with a reminder: take the trash out!")
        self.timers.said(trash)
        self.assertEqual(self.timers.line(trash), "Armo says it one more time, here is your reminder: take the trash out!")

    def test_the_second_time_is_not_said_long_after(self):
        # Said once, then RMO was stopped; started again two days later, it isn't said "one more time".
        pasta = self.timers.set("timer", "300 | pasta")
        self.clock.sleep(300)
        self.timers.said(pasta)
        self.clock.sleep(AGAIN_S + LATE_S - 1)
        self.assertEqual(self.start().due(), [pasta])
        self.clock.sleep(2 * 86400)
        with self.assertLogs("rmo.timers", "INFO"):
            self.assertEqual(self.start().due(), [])

    def test_too_late_to_say_is_dropped(self):
        self.timers.set("timer", "300 | pasta")
        trash = self.timers.set("remind", "2026-12-07 07:00 | take the trash out")
        self.clock.sleep(12.5 * 3600)  # 6:30 the next morning
        with self.assertLogs("rmo.timers", "INFO"):
            self.assertEqual(self.start().due(), [])
            self.assertEqual(self.timers.due(), [])
        self.assertEqual(self.start().items, [trash])


class Asking(_Case):
    """Claude's replies set and cancel them (Claude is a stand-in that says what the test wrote)."""

    def setUp(self):
        super().setUp()
        self.claude = _Claude()
        patch = mock.patch.object(brain_mod.anthropic, "Anthropic", return_value=self.claude)
        patch.start()
        self.addCleanup(patch.stop)
        self.brain = Brain(Notes(Path(self.dir.name) / "notes.md"), self.timers)

    def turn(self, heard: str, reply: str) -> str:
        self.claude.replies.append(reply)
        return " ".join(line.text for line in self.brain.reply(heard))

    def sent(self) -> str:
        return self.claude.sent[-1]["messages"][-1]["content"]

    def test_a_timer_is_set_and_its_tag_not_spoken(self):
        said = self.turn("Armo, set a timer for five minutes.", "Okay, five minutes, starting now! [timer: 300 | pasta]")
        self.assertEqual(said, "Okay, five minutes, starting now!")
        self.assertEqual([(i.kind, i.label, i.at) for i in self.start().items], [("timer", "pasta", SIX_PM + 300)])
        # Claude sees its own tag in the history.
        self.assertEqual(self.brain.history[-1]["content"], "Okay, five minutes, starting now! [timer: 300 | pasta]")

    def test_what_is_waiting_goes_with_each_message_and_the_system_prompt_never_changes(self):
        self.turn("Armo, remind me at seven to take the trash out.",
                  "Okay, seven tomorrow morning! [remind: 2026-12-07 07:00 | take the trash out]")
        self.assertTrue(self.sent().endswith("\nYour timers and reminders: none."))
        self.clock.sleep(3600)
        self.turn("Armo, what reminders do I have?", "Just one, the trash at seven tomorrow morning!")
        self.assertTrue(self.sent().endswith('\nYour timers and reminders (1 of 10).\n- reminder "take the trash out":'
                                             " due in 12 hours, on Monday, December 7, 2026, 7:00 AM"))
        first, second = self.claude.sent
        self.assertEqual(first["system"], second["system"])
        self.assertNotIn("due in", first["system"][0]["text"])

    def test_cancelling_and_changing(self):
        self.turn("Armo, set a pasta timer for ten minutes.", "Ten minutes for the pasta! [timer: 600 | pasta]")
        self.turn("Armo, make it twelve.", "Twelve minutes it is! [timer: 720 | pasta] [cancel: pasta]")  # cancel goes first
        self.assertEqual([(i.label, i.at) for i in self.timers.items], [("pasta", SIX_PM + 720)])
        self.turn("Armo, cancel the pasta timer.", "No more pasta timer! [cancel: pasta timer]")
        self.assertEqual(self.start().items, [])
        self.turn("Armo, how long is left?", "There is no timer right now.")
        self.assertIn("Your timers and reminders: none.", self.sent())

    def test_nothing_is_set_when_rmo_says_nothing_or_is_cut_off(self):
        for reply in ("[quiet] [timer: 300 | pasta]", "[timer: 300 | pasta]", "[happy] [timer: 300 | pasta]"):
            self.assertEqual(self.turn("Set a timer for five minutes, would you?", reply), "")
        # Someone talks over RMO after its first sentence: the app closes the reply.
        self.claude.replies.append("Okay, five minutes! [timer: 300 | pasta] Armo is counting.")
        reply = self.brain.reply("Armo, set a timer for five minutes.")
        next(reply), next(reply)
        reply.close()
        self.assertEqual(self.timers.items, [])
        self.assertFalse(self.path.exists())

    def test_not_you_takes_back_only_what_the_last_line_set(self):
        self.turn("Armo, set a timer for five minutes.", "Okay, five minutes! [timer: 300 | pasta]")
        self.turn("Can you pass the salt?", "[quiet]")
        self.brain.told_not_you("Armo, not you.")  # the pasta timer is from an earlier line: it stays
        self.turn("Give it ten minutes.", "Okay, ten minutes! [timer: 600 | ten minute]")
        self.brain.told_not_you("Armo, not you.")
        self.assertEqual([item.label for item in self.start().items], ["pasta"])
        # And a timer that line cancelled, or changed, is waiting again as it was.
        due = self.timers.items[0].at
        self.turn("Make it fifteen.", "Okay, fifteen! [cancel: pasta] [timer: 900 | pasta]")
        self.brain.told_not_you("Armo, not you.")
        self.turn("Stop all the timers.", "All gone! [cancel: everything]")
        self.brain.told_not_you("Armo, not you.")
        self.assertEqual([(item.label, item.at) for item in self.start().items], [("pasta", due)])


class _Clip(np.ndarray):
    """A line as the stand-in voice makes it: one sample, and its words."""


def clip(text: str) -> _Clip:
    audio = np.zeros(1, dtype=np.float32).view(_Clip)
    audio.text = text
    return audio


class _Voice:
    MAKING_S = 1.5  # a fixed line takes this long to make

    def __init__(self, clock: Clock, speaker):
        self.clock, self.speaker = clock, speaker
        self.made: list[str] = []
        self.waited_on: list[tuple[str, bool]] = []  # each sentence of a reply, and whether the speaker was silent

    def line(self, text: str) -> _Clip:
        self.made.append(text)
        self.clock.sleep(self.MAKING_S)
        if self.speaker.spoken_over_while_making and "timer" in text:  # as the real voice does when RMO is interrupted
            self.speaker.spoken_over_while_making -= 1
            self.speaker.stopped = True
            return clip("")[:0]
        return clip(text)

    def say(self, text: str, chosen=None, quiet_in=lambda: 0.0):
        self.waited_on.append((text, quiet_in() <= 0))
        if quiet_in() <= 0:
            self.clock.sleep(0.7)  # with the speaker silent, the first sound takes this long
        yield clip(text)


class _Speaker:
    """Stands in for the robot's speaker: every line takes LINE_S to play, one
    after another, and `played` keeps when each started."""

    LINE_S = 2.0

    def __init__(self, clock: Clock):
        self.clock, self.t0 = clock, clock()
        self.played: list[tuple[float, str]] = []
        self.until = 0.0
        self.stopped, self.stopped_at, self.hold = False, 0.0, False
        self.held: set[str] = set()  # the lines that talking over could not have stopped
        self.spoken_over_while_making = 0  # times someone speaks as the next fixed line is made

    def resume(self) -> None:
        self.stopped = False

    def release(self) -> None:
        self.hold = False

    @property
    def quiet_since(self) -> float:
        return min(self.until, self.clock())

    def play(self, audio, sample_rate, hold=False):
        self.hold = hold
        text = getattr(audio, "text", None)  # the gap between sentences has none
        start = max(self.until, self.clock())
        self.until = start + (self.LINE_S if text else 0.0)
        if text:
            self.played.append((round(start - self.t0, 2), text))
            if self.hold:
                self.held.add(text)
        return start, self.until

    @property
    def speaking(self) -> bool:
        return self.clock() < self.until

    echoing = speaking

    def quiet_in(self) -> float:
        return self.until - self.clock()


class _Ears:
    """Stands in for the listener: people say what the test wrote, at the
    times it wrote, and the clock runs to `until`. Like the real one, it hands
    the app a line when the person has finished, and lets a timer through only
    in a moment when nobody is speaking."""

    dead = False

    def __init__(self, clock: Clock, until: float):
        self.clock, self.t0 = clock, clock()
        self.until = self.t0 + until
        self.lines: list[tuple[float, float, str, bool]] = []  # start, end, words, and whether it cut RMO off
        self.head_starts = [True]  # what the app set `head_start` to, in order
        self.began_with_name: set[str] = set()  # lines RMO's name was heard at the start of, whatever their words

    def says(self, at: float, text: str, lasts: float = 1.0, over_rmo: bool = False) -> None:
        self.lines.append((self.t0 + at, self.t0 + at + lasts, text, over_rmo))

    @property
    def head_start(self) -> bool:
        return self.head_starts[-1]

    @head_start.setter
    def head_start(self, on: bool) -> None:
        self.head_starts.append(on)

    @property
    def busy(self) -> bool:
        return any(line[0] <= self.clock() for line in self.lines)

    @property
    def talking(self) -> bool:
        return any(line[0] <= self.clock() < line[1] for line in self.lines)

    def next_turn(self, stop, or_when=None, until=None):
        while self.clock() < self.until:
            if self.lines and self.lines[0][1] <= self.clock():
                start, end, text, over_rmo = self.lines.pop(0)
                return SimpleNamespace(audio=text, speech_end=end, voiced_s=end - start, interrupted=over_rmo, started=start)
            if until is not None and self.clock() >= until:
                return None
            if or_when is not None and not self.busy and or_when():
                return None
            self.clock.sleep(0.2)
        stop.set()
        return None

    def words(self, turn) -> str:
        return turn.audio

    def name_began(self, turn) -> bool:
        return turn.audio in self.began_with_name


class _App(_Case):
    """The app's own loop, from the greeting on, with stand-ins for the robot,
    the voice, the ears and Claude. Times are seconds after RMO started."""

    def setUp(self):
        super().setUp()
        self.claude = _Claude()
        for patch in (
            mock.patch.object(brain_mod.anthropic, "Anthropic", return_value=self.claude),
            # The app's own waits move the made-up clock.
            mock.patch.object(app_mod, "time", SimpleNamespace(monotonic=self.clock, sleep=self.clock.sleep)),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.robot, self.motion = mock.MagicMock(), mock.MagicMock()

    household = False

    def run_app(self, until: float, lines: list[tuple], replies: list[str], timers: Timers | None = None,
                spoken_over_while_making: int = 0, began_with_name: tuple[str, ...] = ()):
        """Run RMO for `until` seconds while people say `lines` (when, what,
        and perhaps for how long) and Claude answers with `replies`. Returns
        what RMO said aloud and when, the greeting left out."""
        timers = timers or self.timers
        self.claude.replies += replies
        speaker = _Speaker(self.clock)
        self.ears, self.voice = _Ears(self.clock, until), _Voice(self.clock, speaker)
        self.ears.began_with_name.update(began_with_name)
        for line in lines:
            self.ears.says(*line)
        brain = Brain(Notes(Path(self.dir.name) / "notes.md"), timers,
                      social=Social.configured() if self.household else None)
        app = RMOChat.__new__(RMOChat)
        # Nothing due after all (it went stale since the loop looked): nothing happens.
        self.assertIsNone(app._announce(speaker, self.motion, self.voice, self.ears, brain, Gate(), Timers(self.path.with_name("none.json")), False, threading.Event()))
        speaker.spoken_over_while_making = spoken_over_while_making
        app._converse(self.robot, speaker, self.motion, self.voice, self.ears, brain, Gate(), timers, mock.MagicMock(), threading.Event())
        self.assertEqual(self.claude.replies, [])  # every reply the test wrote was asked for
        # Timer lines, and only those, are said to the end whoever talks over them.
        self.assertEqual(speaker.held, {text for _, text in speaker.played if "timer" in text or "reminder" in text}
                         - {text for _, text in speaker.played if text.startswith("Okay")})
        self.assertFalse(speaker.hold)
        return speaker.played[1:]


class InTheApp(_App):
    def test_doubtful_name_cannot_open_the_gate_or_order_a_nap(self):
        line = listen_mod.Written("Armo, go to sleep.")
        line.doubtful_name = True
        question = listen_mod.Written("Armo, what time is it?")
        question.doubtful_name = True
        self.assertEqual(self.run_app(30, [(5, line), (20, question)], []), [])
        self.assertEqual(self.ears.head_starts, [True])

    def test_said_on_time_and_once_more_when_nobody_answers(self):
        said = self.run_app(120, [(5, "Armo, set a timer for twenty seconds.")], ["Okay, twenty seconds! [timer: 20 | egg]"])
        self.assertEqual([text for _, text in said], ["Okay, twenty seconds!", "Ding ding ding, the egg timer is done!",
                                                      "Armo says it one more time, the egg timer is done!"])
        # The person finished at 6 seconds and the line reached the app within 0.2. The timer is
        # said 20 seconds after that, not later by the 1.5 seconds its line takes to make.
        self.assertAlmostEqual(said[1][0], 26.1, delta=0.15)
        self.assertAlmostEqual(said[2][0], said[1][0] + 2 + AGAIN_S, delta=0.3)
        self.assertEqual(self.start().items, [])
        self.motion.play.assert_any_call(DUE_MOVE)

    def test_no_early_speech_to_text_during_a_nap(self):
        said = self.run_app(60, [(5, "Armo, go to sleep."), (20, "Did you see that goal?"), (30, "Armo, wake up."),
                                 (45, "Armo, hello!")], ["Hello, hello, my friend!"])
        self.assertEqual(self.ears.head_starts, [True, False, True])  # off for the nap, on again after
        self.assertEqual(said[-1][1], "Hello, hello, my friend!")

    def test_thanks_without_the_name_is_enough(self):
        # RMO has just spoken, so "Thanks!" reaches it like any follow-up.
        said = self.run_app(120, [(5, "Armo, set a timer for twenty seconds."), (30, "Thanks!")],
                            ["Okay, twenty seconds! [timer: 20 | egg]", "You are welcome!"])
        self.assertEqual([text for _, text in said], ["Okay, twenty seconds!", "Ding ding ding, the egg timer is done!",
                                                      "You are welcome!"])
        # Claude was told what its voice had said by itself.
        history = self.claude.sent[-1]["messages"]
        self.assertEqual(history[2]["content"],
                         '[Nobody spoke. Your timer "egg" came due, and your voice said this by itself.]')
        self.assertEqual(history[3]["content"], "Ding ding ding, the egg timer is done!")

    def test_nothing_is_set_when_the_voice_makes_nothing_of_the_reply(self):
        with mock.patch.object(_Voice, "say", lambda self, text, chosen=None, quiet_in=None: iter([clip(text)[:0]])):
            said = self.run_app(60, [(5, "Armo, set a timer for twenty seconds.")], ["Okay, twenty seconds! [timer: 20 | egg]"])
        self.assertEqual((said, self.start().items), ([], []))  # RMO never said "okay", so there is no timer

    def test_table_talk_is_not_an_answer(self):
        # Claude stays quiet for a line that wasn't for RMO: the timer is still said once more.
        said = self.run_app(120, [(5, "Armo, set a timer for twenty seconds."), (30, "Did you feed the cat?")],
                            ["Okay, twenty seconds! [timer: 20 | egg]", "[quiet]"])
        self.assertEqual([text for _, text in said][1:], ["Ding ding ding, the egg timer is done!",
                                                          "Armo says it one more time, the egg timer is done!"])

    def test_a_line_rmo_heard_its_name_at_the_start_of_is_sent_whatever_its_words(self):
        line = "Our mow, what time is it?"  # how the whole line was written down
        self.assertEqual(self.run_app(60, [(30, line)], []), [])  # no name, and RMO spoke long ago: it stays here
        said = self.run_app(60, [(30, line)], ["Half past two!"], began_with_name=(line,))
        self.assertEqual([text for _, text in said], ["Half past two!"])

    def test_waits_for_a_person_to_finish(self):
        # Someone at the table talks from 24 to 33 seconds; the timer is due at 26.
        said = self.run_app(60, [(5, "Armo, set a timer for twenty seconds."),
                                 (24, "So how was school today? Did the math test go all right in the end?", 9)],
                            ["Okay, twenty seconds! [timer: 20 | egg]"])
        self.assertEqual(said[1][1], "Ding ding ding, the egg timer is done!")
        self.assertAlmostEqual(said[1][0], 33.2, delta=0.25)  # as soon as they stop, and not before
        self.assertEqual(self.voice.made.count(said[1][1]), 1)  # the line was made once and kept
        self.assertEqual(len(self.claude.sent), 1)  # their talk had no name in it: it went nowhere

    def test_waits_for_rmos_own_reply_to_finish(self):
        story = "Once there was a little robot. It lived on a kitchen table. It loved the smell of toast."
        said = self.run_app(60, [(5, "Armo, set a timer for ten seconds."), (13, "Armo, tell me a story.")],
                            ["Okay, ten seconds! [timer: 10 | tea]", story])
        self.assertEqual([text for _, text in said][1:4], story.replace(". ", ".|").split("|"))
        self.assertEqual(said[4][1], "Ding ding ding, the tea timer is done!")
        self.assertGreater(said[1][0], 10)  # the story was being told at 16 seconds, when the timer was due
        self.assertGreaterEqual(said[4][0], said[3][0] + 2)  # so it came after the last sentence
        # Answering someone settles only what was already said: this one is still said twice.
        self.assertEqual(said[5][1], "Armo says it one more time, the tea timer is done!")

    def test_said_during_a_nap_without_getting_up(self):
        lines = [(5, "Armo, set a timer for one minute."), (15, "Armo, go to sleep."), (75, "Is that the pasta?")]
        said = self.run_app(140, lines, ["Okay, one minute! [timer: 60 | pasta]"])
        self.assertEqual([text for _, text in said][2:], ["Ding ding ding, the pasta timer is done!",
                                                          "Armo says it one more time, the pasta timer is done!"])
        self.assertAlmostEqual(said[2][0], 66.1, delta=0.15)
        # Still asleep: never told to get up, and nothing moved for the timer.
        self.robot.disable_motors.assert_called_once()
        self.robot.enable_motors.assert_not_called()
        self.assertNotIn(mock.call(DUE_MOVE), self.motion.play.mock_calls)
        asleep = self.motion.set.mock_calls[-1]
        self.assertNotEqual(asleep, mock.call(SPEAKING))
        self.assertEqual(len(self.claude.sent), 1)  # "Is that the pasta?" stayed on the Mac

    def test_during_a_nap_the_name_is_an_answer(self):
        lines = [(5, "Armo, set a timer for one minute."), (15, "Armo, go to sleep."), (72, "Thanks, Armo.")]
        said = self.run_app(140, lines, ["Okay, one minute! [timer: 60 | pasta]"])
        self.assertEqual([text for _, text in said][2:], ["Ding ding ding, the pasta timer is done!"])
        self.robot.enable_motors.assert_not_called()  # and it naps on
        self.assertEqual(len(self.claude.sent), 1)

    def test_a_line_the_voice_gave_up_on_is_made_again(self):
        # Someone speaks just as RMO's "Okay" fades, while the timer's line is being made: the voice
        # gives up on it (as for any interrupted line). The line is made again, and said whole.
        said = self.run_app(30, [(5, "Armo, set a timer for five seconds.")], ["Okay, five seconds! [timer: 5 | egg]"],
                            spoken_over_while_making=1)
        self.assertEqual([text for _, text in said], ["Okay, five seconds!", "Ding ding ding, the egg timer is done!"])
        self.assertEqual(self.voice.made.count("Ding ding ding, the egg timer is done!"), 2)

    def test_one_that_came_due_while_rmo_was_off(self):
        self.timers.set("remind", "2026-12-06 18:05 | take the trash out")
        self.timers.set("timer", "3600 | bread")
        self.timers.set("remind", "2026-12-06 18:10 | call Grandma")
        self.clock.sleep(20 * 60)  # RMO is off from 6:00 to 6:20
        said = self.run_app(100, [], [], self.start())
        self.assertEqual([text for _, text in said], [
            "Oh no, Armo is late with a reminder: take the trash out!",
            "Oh no, Armo is late with a reminder: call Grandma!",
            "Armo says it one more time, here is your reminder: take the trash out!",
            "Armo says it one more time, here is your reminder: call Grandma!",
        ])
        self.assertEqual([item.label for item in self.start().items], ["bread"])  # still waiting for its time


class Speaking(_App):
    def test_the_voice_is_told_whether_the_speaker_has_run_out(self):
        # The first sentence is made with everyone waiting; the next ones while the one before still plays.
        said = self.run_app(30, [(5, "Armo, tell me about cows.")], ["Cows say moo! They eat grass. They sleep standing up."])
        self.assertEqual(self.voice.waited_on, [("Cows say moo!", True), ("They eat grass.", False),
                                                ("They sleep standing up.", False)])
        self.assertEqual([text for _, text in said], ["Cows say moo!", "They eat grass.", "They sleep standing up."])


class SaidTwice(_App):
    """Someone asks, and asks again before RMO has made a sound: one answer.
    In these, the first line reaches the app at 6 seconds and RMO's answer
    starts 0.7 seconds later (the stand-in voice) and plays for 2."""

    def answers(self, lines: list[tuple], replies: list[str]) -> list[str]:
        return [text for _, text in self.run_app(30, lines, replies)]

    def test_asked_again_while_rmo_was_working_on_it(self):
        said = self.answers([(5, "Armo, who am I?"), (6.1, "Who am I?", 0.4)], ["You are Orin!"])
        self.assertEqual(said, ["You are Orin!"])
        self.assertEqual(len(self.claude.sent), 1)  # the second asking went nowhere

    def test_and_again(self):
        said = self.answers([(5, "Armo, who am I?"), (6.1, "Who am I?", 0.2), (6.4, "Arno, who am I?", 0.2)], ["You are Orin!"])
        self.assertEqual(said, ["You are Orin!"])

    def test_the_answer_log_line_has_no_words(self):
        with self.assertLogs("rmo", "INFO") as logs:
            self.answers([(5, "Armo, who am I?"), (6.1, "Who am I?", 0.4)], ["You are Orin!"])
        self.assertEqual(sum("who am i" in line.lower() for line in logs.output), 1)  # the first asking only
        self.assertEqual(sum("a second time" in line for line in logs.output), 1)

    def test_asked_again_after_the_answer_is_a_new_question(self):
        # RMO's answer plays until about 8.8 seconds.
        for at in (9, 20):
            with self.subTest(at=at):
                said = self.answers([(5, "Armo, what time is it?"), (at, "Armo, what time is it?")], ["Six!", "Still six!"])
                self.assertEqual(said, ["Six!", "Still six!"])

    def test_so_is_one_that_finished_once_the_answer_had_started(self):
        # "Yes." to RMO's first sentence, the same word as the line before it.
        said = self.answers([(5, "Yes."), (7.2, "Yes.", 0.3)], ["Do you want a story? Armo knows lots.", "Okay!"])
        self.assertEqual(said, ["Do you want a story?", "Armo knows lots.", "Okay!"])

    def test_and_one_that_cut_the_answer_off(self):
        said = self.answers([(5, "Armo, who am I?"), (7.2, "Who am I?", 0.4, True)], ["You are Orin!", "Orin, Orin, Orin!"])
        self.assertEqual(said, ["You are Orin!", "Orin, Orin, Orin!"])

    def test_another_line_said_meanwhile_is_answered(self):
        said = self.answers([(5, "Armo, who am I?"), (6.1, "Armo, who are you?", 0.4)], ["You are Orin!", "Armo is Armo!"])
        self.assertEqual(said, ["You are Orin!", "Armo is Armo!"])

    def test_a_line_rmo_stayed_quiet_for_is_tried_again(self):
        stream = self.claude.beta.messages.stream

        def slow(**request):
            self.clock.sleep(1.5)  # Claude takes a moment to decide, and the second asking fits inside it
            return stream(**request)

        self.claude.beta.messages.stream = slow
        said = self.answers([(5, "Armo is so funny."), (6.1, "Armo is so funny.", 0.4)], ["[quiet]", "Thank you!"])
        self.assertEqual(said, ["Thank you!"])
        self.assertEqual(len(self.claude.sent), 2)


class _Listening(unittest.TestCase):
    """The real listener, with no robot and no voice detector behind it."""

    def setUp(self):
        self.ears = Listener.__new__(Listener)  # without loading the voice detector
        self.ears._turns, self.ears.hearing, self.ears.dead = queue.Queue(), False, False
        self.stop = threading.Event()

    def listen_to(self, frames: list[float], rmo_talking: bool = False, hold: bool = False,
                  on_draft=None, answering: bool = False) -> tuple[int, list]:
        """Run the listener over what the voice detector made of each frame
        (how sure it is of speech). How many times RMO was stopped, and what
        the listener handed over, in order. `on_draft` stands in for the
        app's thread: it is given each draft as soon as it is made."""
        frames = list(frames)
        seen: list[Draft] = []
        mic = RobotAudio.__new__(RobotAudio)  # the real one's stop(), with no robot behind it
        mic.in_rate, mic.hold, mic.stopped, mic.stops = listen_mod.RATE, hold, False, 0
        mic._lock, mic._until = threading.Lock(), float("inf") if rmo_talking else 0.0
        mic.answering = answering
        mic.mini = mock.MagicMock()
        mic.mini.media.audio.clear_player.side_effect = lambda: setattr(mic, "stops", mic.stops + 1)

        def read():
            for item in list(self.ears._turns.queue):
                if on_draft is not None and isinstance(item, Draft) and item not in seen:
                    seen.append(item)
                    on_draft(item)
            if not frames:
                self.stop.set()
                return None
            return np.full(listen_mod.FRAME, frames.pop(0), dtype=np.float32)

        mic.read = read
        self.ears._torch = SimpleNamespace(from_numpy=lambda frame: frame)
        self.ears.vad = mock.Mock(side_effect=lambda frame, rate: SimpleNamespace(item=lambda: frame[0]))
        self.ears._listen(mic, self.stop)
        self.stop.clear()
        handed = []
        while not self.ears._turns.empty():
            handed.append(self.ears._turns.get())
        return mic.stops, handed


class Hearing(_Listening):
    """The real listener's part: a timer gets its turn only when nobody is speaking."""

    def test_a_due_timer_ends_the_wait(self):
        self.assertIsNone(self.ears.next_turn(self.stop, or_when=lambda: True))
        self.assertFalse(self.stop.is_set())

    def test_but_not_while_someone_is_speaking(self):
        self.ears.hearing = True
        threading.Timer(0.5, self.stop.set).start()
        self.assertIsNone(self.ears.next_turn(self.stop, or_when=lambda: True))
        self.assertTrue(self.stop.is_set())  # it waited until stopped

    def heard_over(self, hold: bool) -> tuple[int, list[Turn]]:
        """Someone talks for a second and a half while RMO's voice is in the
        air. How many times RMO was stopped, and the turns that came of it."""
        stops, handed = self.listen_to([0.0] * 5 + [0.9] * 45 + [0.0] * 30, rmo_talking=True, hold=hold)
        return stops, [item for item in handed if isinstance(item, Turn)]

    def test_talking_over_rmo_stops_it_and_is_the_next_turn(self):
        stops, turns = self.heard_over(hold=False)
        self.assertEqual((stops, len(turns)), (1, 1))
        self.assertTrue(turns[0].interrupted)

    def test_but_a_timer_line_is_said_to_the_end(self):
        self.assertEqual(self.heard_over(hold=True), (0, []))  # not stopped, and nothing said over it is kept

    def test_talking_while_rmo_works_on_its_answer_stops_it_too(self):
        # The same second and a half into a silence: RMO's turn, or nobody's.
        for answering in (True, False):
            with self.subTest(answering=answering):
                stops, handed = self.listen_to([0.0] * 5 + [0.9] * 45 + [0.0] * 30, answering=answering)
                turns = [item for item in handed if isinstance(item, Turn)]
                self.assertEqual((stops, [turn.interrupted for turn in turns]), (int(answering), [answering]))

    def test_quiet_verdict_wins_before_a_delayed_stop(self):
        mini = mock.MagicMock()
        mini.media.get_input_audio_samplerate.return_value = listen_mod.RATE
        mini.media.get_output_audio_samplerate.return_value = listen_mod.RATE
        mic = RobotAudio(mini)
        mic.answering = True
        self.assertTrue(mic.answering)  # the listener sees enough speech
        mic.answering = False  # the app finishes before stop gets the lock
        self.assertFalse(mic.stop())
        mini.media.audio.clear_player.assert_not_called()

    def test_early_warning_holds_only_new_audio(self):
        burst = [0.9] * listen_mod.CAUTION_FRAMES
        for hold in (False, True):
            self.assertEqual(self.listen_to(burst, rmo_talking=True, answering=True, hold=hold), (0, []))
            self.assertEqual(self.ears.talking, not hold)
            self.assertFalse(self.ears.hearing)
        short = [0.9] * (listen_mod.BARGE_IN_FRAMES - 1)
        self.assertEqual(self.listen_to(short + [0.0] + short + [0.0], rmo_talking=True, answering=True), (0, []))
        self.assertFalse(self.ears.talking)
        stops, _ = self.listen_to(short + [0.9], rmo_talking=True, answering=True)
        self.assertEqual(stops, 1)

    def test_duck_window_and_false_alarm(self):
        for hold in (False, True):
            with mock.patch.object(RobotAudio, "duck") as duck:
                stops, turns = self.listen_to([.9] * 6 + [0] + [.9] * 10, rmo_talking=True,
                                              answering=True, hold=hold)
                active = [i for i, call in enumerate(duck.call_args_list, 1) if call.args[0]]
                self.assertEqual(active, [] if hold else [5, 6, 12, 13, 14, 15, 16])
                self.assertEqual((stops, turns), (int(not hold), []))

    def test_and_a_finished_line_comes_first(self):
        self.ears._turns.put("what someone said")
        self.assertTrue(self.ears.busy)
        self.assertEqual(self.ears.next_turn(self.stop, or_when=lambda: True), "what someone said")


class HeadStart(_Listening):
    """Speech-to-text starts EARLY_S into the quiet that may end a turn, on a
    draft of it. A draft's words are used only if nothing but quiet followed."""

    SPEECH, QUIET = [0.9] * 30, [0.0] * 30  # about a second of each
    EARLY = listen_mod.EARLY_FRAMES
    END = math.ceil(listen_mod.END_SILENCE_S / listen_mod.FRAME_S)  # quiet frames that end a turn

    def setUp(self):
        super().setUp()
        self.written: list[int] = []  # what speech-to-text was given, by its length
        self.ears.transcribe = lambda audio: self.written.append(audio.size) or f"{audio.size} samples"

    def app_hears(self, handed: list, apart: float = 0.05) -> tuple[Turn, str]:
        """The app's side: it is waiting, and each thing arrives `apart`
        seconds after the last (0: all of it was waiting already, as after
        RMO has been talking). The turn it gets, and the turn's words."""
        for i, item in enumerate(handed):
            if apart:
                threading.Timer(i * apart, self.ears._turns.put, [item]).start()
            else:
                self.ears._turns.put(item)
        turn = self.ears.next_turn(self.stop)
        return turn, self.ears.words(turn)

    def test_a_turn_that_ends_in_quiet_is_written_down_before_it_ends(self):
        _, handed = self.listen_to(self.SPEECH + self.QUIET)
        draft, turn = handed
        self.assertIsInstance(draft, Draft)
        self.assertIs(turn.draft, draft)
        # The draft is the turn, short of the rest of the closing quiet.
        self.assertEqual(turn.audio.size - draft.audio.size, (self.END - self.EARLY) * listen_mod.FRAME)
        got, words = self.app_hears(handed)
        self.assertIs(got, turn)
        self.assertEqual(words, f"{draft.audio.size} samples")
        self.assertEqual(self.written, [draft.audio.size])  # once, and not again when the turn ended

    def test_more_speech_after_a_draft_throws_it_away(self):
        breath = [0.0] * (self.EARLY + 3)  # long enough for a draft, too short to end the turn
        _, handed = self.listen_to(self.SPEECH + breath + self.SPEECH + self.QUIET)
        first, second, turn = handed
        self.assertIs(turn.draft, second)
        self.assertGreater(second.audio.size, first.audio.size)  # the one that counts has all that was said
        _, words = self.app_hears(handed)
        self.assertEqual(words, f"{second.audio.size} samples")
        self.assertEqual(self.written, [first.audio.size, second.audio.size])

    def test_so_does_a_sound_that_is_not_quite_speech(self):
        # A murmur neither restarts the wait for quiet nor counts as quiet. Here
        # the turn ends before there has been EARLY_S of quiet in a row again.
        murmur = [0.4] * 2
        before = self.EARLY + 5
        after = self.END - before
        self.assertLess(after, self.EARLY)
        _, handed = self.listen_to(self.SPEECH + [0.0] * before + murmur + [0.0] * after)
        draft, turn = handed
        self.assertIsNone(turn.draft)
        _, words = self.app_hears(handed)
        self.assertEqual(words, f"{turn.audio.size} samples")  # the murmur is in what was written down
        self.assertEqual(self.written, [draft.audio.size, turn.audio.size])

    def test_a_draft_the_app_was_too_busy_for_is_skipped(self):
        _, handed = self.listen_to(self.SPEECH + self.QUIET)
        turn, words = self.app_hears(handed, apart=0)
        self.assertEqual(words, f"{turn.audio.size} samples")
        self.assertEqual(self.written, [turn.audio.size])  # written down once, whole

    def test_a_draft_the_app_gets_to_late_is_skipped_too(self):
        # RMO had been talking and came back with the draft a while old: writing
        # it down now could hold up the turn, which is about to end.
        _, (draft, turn) = self.listen_to(self.SPEECH + self.QUIET)
        draft.at -= listen_mod.DRAFT_FRESH_S + 0.1
        _, words = self.app_hears([draft, turn])
        self.assertEqual(words, f"{turn.audio.size} samples")
        self.assertEqual(self.written, [turn.audio.size])

    def test_a_long_line_hands_over_its_opening_and_rmo_is_told_if_its_name_is_in_it(self):
        named = []
        self.ears.on_name = named.append
        _, handed = self.listen_to(self.SPEECH * 2 + self.QUIET)  # two seconds of speech
        opening, draft, turn = handed
        self.assertIsInstance(opening, Opening)  # one, made while the person was still speaking
        self.ears.transcribe = lambda audio: "Armo, what is" if audio is opening.audio else "Armo, what is the time?"
        got, words = self.app_hears(handed)
        self.assertEqual(named, [opening.started])
        self.assertIs(got, turn)  # and the line itself comes as it always did
        self.assertEqual(words, "Armo, what is the time?")
        # Should the line's words come out without the name, it is listened for in the opening once more,
        # without the hint.
        self.assertIs(turn.name_in, opening.audio)
        for without_hint, began in (("Arno, what is", True), ("I know what is", False)):
            self.ears._write_down = mock.Mock(return_value=without_hint)
            self.assertEqual(self.ears.name_began(turn), began)
            self.ears._write_down.assert_called_once_with(opening.audio, None)

    def test_a_draft_that_is_only_the_name_tells_rmo_too(self):
        named = []
        self.ears.on_name = named.append
        _, handed = self.listen_to(self.SPEECH + self.QUIET)
        draft, turn = handed
        self.ears.transcribe = lambda audio: "Armo?"
        self.app_hears(handed)
        self.assertEqual(named, [draft.started])  # at the draft: the line may yet go on
        self.assertIs(turn.name_in, draft.audio)

    def test_no_opening_without_the_name_in_it_or_for_a_line_already_over(self):
        named = []
        self.ears.on_name = named.append
        _, handed = self.listen_to(self.SPEECH * 2 + self.QUIET)
        self.ears.transcribe = lambda audio: "pass the salt please"
        turn, _ = self.app_hears(handed)
        self.assertEqual(named, [])
        self.assertFalse(self.ears.name_began(turn))
        _, handed = self.listen_to(self.SPEECH + self.QUIET)  # over before its opening was due: the draft isn't held up
        self.assertEqual([type(item) for item in handed], [Draft, Turn])
        self.ears.wants_name = lambda: False  # RMO is ready for a line without its name: nothing to listen for
        _, handed = self.listen_to(self.SPEECH * 2 + self.QUIET)
        self.assertEqual([type(item) for item in handed], [Draft, Turn])

    def test_a_cough_gets_no_draft(self):
        self.assertEqual(self.listen_to([0.9] * 5 + self.QUIET), (0, []))  # under MIN_SPEECH_S

    def test_no_drafts_during_a_nap(self):
        self.ears.head_start = False
        _, handed = self.listen_to(self.SPEECH + self.QUIET)
        self.assertEqual([type(item) for item in handed], [Turn])
        self.assertIsNone(handed[0].draft)
        turn, words = self.app_hears(handed)
        self.assertEqual(words, f"{turn.audio.size} samples")  # written down when it ended, as a nap needs

    def test_one_turns_words_are_never_used_for_another(self):
        _, (draft, _) = self.listen_to(self.SPEECH + self.QUIET)
        other = Turn(np.zeros(7, dtype=np.float32), 0.0, 1.0, False, 0.0)
        _, words = self.app_hears([draft, other])  # the draft is written down, and its turn never comes
        self.assertEqual(words, "7 samples")
        self.assertEqual(self.written, [draft.audio.size, 7])

    def test_a_draft_keeps_a_timer_waiting_like_any_speech(self):
        _, (draft, _) = self.listen_to(self.SPEECH + self.QUIET)
        self.ears._turns.put(draft)
        self.assertTrue(self.ears.busy)


def written_as(words: str | None):
    """The app's thread, taking up a draft: it writes it down as `words`
    (None: it is still at it)."""
    def take(draft: Draft) -> None:
        draft.writing, draft.text = True, words
    return take


class Unfinished(_Listening):
    """A line whose words so far sound unfinished gets UNFINISHED_SILENCE_S of
    quiet to go on, not END_SILENCE_S."""

    SPEECH = [0.9] * 30
    PAUSE = [0.0] * 47  # a second and a half: someone thinking
    LONG = math.ceil(listen_mod.UNFINISHED_SILENCE_S / listen_mod.FRAME_S)  # quiet frames that end such a turn

    def test_only_a_ready_question_in_unbroken_quiet_ends_at_544_ms(self):
        question = "Armo, what time is it?"
        weak = listen_mod.Written(question)
        weak.failed = True
        for text, frames in [(question, 17), (weak, 22), ("What was that about?", 22),
                             ("Armo, can you tell me?", 22), ("What time is it...?", 22),
                             ("I think.", 22), ("Hmm?", 22), ("Armo?", self.LONG),
                             ("What time...", self.LONG), (None, self.LONG)]:
            with self.subTest(text=text):
                _, (draft, turn) = self.listen_to(self.SPEECH + [0.] * 70, on_draft=written_as(text))
                self.assertEqual(turn.audio.size, (30 + frames) * listen_mod.FRAME)
                self.assertIs(turn.draft, draft)

        for ending, talking in [
            ([0.] * 18, True),  # interruption
            ([0.] * 12 + self.SPEECH + [0.] * 18, False),  # earlier pause
            ([0.] * 12 + [0.4] + [0.] * 6, False),  # soft continuation
        ]:
            _, items = self.listen_to(self.SPEECH + ending, rmo_talking=talking, on_draft=written_as(question))
            self.assertFalse(any(isinstance(item, Turn) for item in items))

    def test_what_sounds_unfinished(self):
        for words, sounds_unfinished in [
            ("I think...", True), ("Armo, give us a trivia question about-", True), ("through the", True),
            ("Armo", True), ("Armo?", True), ("Hey, Armo.", True),  # the name alone: what it is called for is to come
            ("Armo, what time is it?", False), ("Turn it off.", False), ('He said "stop."', False),
            ("Mmm...", False), ("Hmm", False),  # a thinking sound is nobody's sentence
            ("", False),
        ]:
            with self.subTest(words):
                self.assertEqual(listen_mod.unfinished(words), sounds_unfinished)

    def test_a_pause_splits_a_line_only_if_its_words_sounded_finished(self):
        for case, on_draft, lines in [
            ("unfinished", written_as("Armo, can you ask me..."), 1),
            ("finished", written_as("Armo, what time is it?"), 2),
            ("only RMO's name", written_as("Armo."), 1),
            ("still being written down", written_as(None), 1),  # waited for: the turn would wait for its words anyway
            ("the app was busy: no draft was taken up", None, 2),
        ]:
            with self.subTest(case):
                # (Closing quiet enough to end the line either way: its second half may sound unfinished too.)
                _, handed = self.listen_to(self.SPEECH + self.PAUSE + self.SPEECH + [0.0] * 70, on_draft=on_draft)
                self.assertEqual(sum(isinstance(item, Turn) for item in handed), lines)

    def test_when_no_more_comes_the_turn_ends_with_the_drafts_words(self):
        t0 = time.monotonic()
        _, (draft, turn) = self.listen_to(self.SPEECH + [0.0] * 90, on_draft=written_as("I think..."))
        self.assertEqual(turn.audio.size - draft.audio.size, (self.LONG - listen_mod.EARLY_FRAMES) * listen_mod.FRAME)
        self.ears.transcribe = self.fail  # written down already
        self.assertEqual(self.ears.words(turn), "I think...")
        # When it began is not worked out from how long it waited: a held line is no earlier to the gate.
        self.assertAlmostEqual(turn.started, t0, delta=0.6)

    def test_a_murmur_while_waiting_does_not_end_the_turn(self):
        # Speech often starts up again with a frame that is neither speech nor quiet (a Mac voice's "Tell me",
        # 2026-12-09). The draft no longer stands, but the line is waited for as before: whether its words
        # sounded unfinished, or are still being written down.
        for on_draft in (written_as("I think..."), written_as(None)):
            _, handed = self.listen_to(self.SPEECH + [0.0] * 30 + [0.4] + self.SPEECH + [0.0] * 70, on_draft=on_draft)
            self.assertEqual(sum(isinstance(item, Turn) for item in handed), 1)


class LongLine(_Listening):
    """A long line that isn't a question gets LONG_SILENCE_S of quiet to go
    on. Short lines, and every question, end as they did."""

    LONG, SHORT = [0.9] * 140, [0.9] * 60  # four and a half seconds of speech, and under two
    PAUSE = [0.0] * 35  # 1.1 s: someone between two sentences
    END, ASKED = math.ceil(listen_mod.END_SILENCE_S / listen_mod.FRAME_S), 17  # quiet frames that end a turn
    WAITED = math.ceil(listen_mod.LONG_SILENCE_S / listen_mod.FRAME_S)
    UNFINISHED = math.ceil(listen_mod.UNFINISHED_SILENCE_S / listen_mod.FRAME_S)
    CASES = [  # the line, its draft's words (None: the app took up no draft), over music RMO dances to
        ("a long statement", LONG, "We went to the lake today.", False, WAITED),
        ("a long line with no draft", LONG, None, False, WAITED),
        ("a long question", LONG, "Armo, why is the lake so cold?", False, ASKED),
        ("a long question in quotes", LONG, 'And he said, "Is it cold?"', False, END),
        ("a long line that sounds unfinished", LONG, "And then we...", False, UNFINISHED),
        ("a long line over music", LONG, "We went to the lake today.", True, END),
        ("a short statement", SHORT, "Armo, tell me a joke.", False, END),
        ("a short line with no draft", SHORT, None, False, END),
        ("a short question", SHORT, "Armo, what time is it?", False, ASKED),
    ]

    def turns(self, frames, words, music=False) -> list[Turn]:
        self.ears.music = (lambda: True) if music else None
        _, handed = self.listen_to(frames, on_draft=written_as(words) if words else None)
        return [item for item in handed if isinstance(item, Turn)]

    def test_how_much_quiet_ends_each_line(self):
        for case, speech, words, music, quiet in self.CASES:
            with self.subTest(case), self.assertLogs("rmo.listen", level="INFO") as logs:
                listen_mod.log.info("-")  # so that a case with nothing to log is no error
                (turn,) = self.turns(speech + [0.0] * 90, words, music)
                self.assertEqual(turn.audio.size, (len(speech) + quiet) * listen_mod.FRAME)
                # What the longer wait cost goes to the log, in numbers, and only then.
                said = [line for line in logs.output if "a long line" in line]
                self.assertEqual(len(said), quiet == self.WAITED)
                self.assertFalse(any(words and words in line for line in logs.output))

    def test_a_pause_between_sentences_splits_only_those_that_end_as_before(self):
        for case, speech, words, music, quiet in self.CASES:
            with self.subTest(case):
                turns = self.turns(speech + self.PAUSE + self.SHORT + [0.0] * 90, words, music)
                self.assertEqual(len(turns), 1 if quiet > len(self.PAUSE) else 2)


class Sound(_Listening):
    """Each finished line's sound is measured for the log: how loud its speech
    was against the room, and Whisper's marks for its words. Numbers only."""

    ROOM, SPEECH = [0.1] * 30, [0.9] * 30  # in these frames the level is the same number as how sure the detector is

    def turn(self, frames: list[float], **how) -> Turn:
        _, handed = self.listen_to(frames, **how)
        return next(item for item in handed if isinstance(item, Turn))

    def test_a_lines_speech_is_measured_against_the_rooms_quiet(self):
        turn = self.turn(self.ROOM + self.SPEECH + self.ROOM)
        self.assertAlmostEqual(turn.loud_db, listen_mod.db(0.9 ** 2), places=3)  # its voiced frames, the first ones too
        self.assertAlmostEqual(turn.room_db, listen_mod.db(0.1 ** 2), places=3)
        self.assertAlmostEqual(turn.loud_db - turn.room_db, 19.1, places=1)
        # A pause inside the line is quiet, not speech: the line is no fainter for it.
        paused = self.turn(self.ROOM + self.SPEECH + [0.1] * 10 + self.SPEECH + self.ROOM)
        self.assertAlmostEqual(paused.loud_db, turn.loud_db, places=3)
        # The room is the middle of the quiet frames, so a bang in it (not speech, not quiet) changes nothing,
        # and a few louder quiet frames don't either.
        noisy = self.turn([0.1] * 20 + [0.3] * 5 + [0.4] * 2 + self.SPEECH + self.ROOM)
        self.assertAlmostEqual(noisy.room_db, turn.room_db, places=3)

    def test_the_room_is_not_measured_through_rmos_own_voice(self):
        # Forty quiet frames while RMO talks, then someone stops it, and the quiet after their line is the room's.
        over_rmo = self.turn([0.3] * 40 + [0.9] * 45 + [0.1] * 30, rmo_talking=True)
        self.assertTrue(over_rmo.interrupted)
        self.assertAlmostEqual(over_rmo.room_db, listen_mod.db(0.1 ** 2), places=3)
        self.assertAlmostEqual(over_rmo.loud_db, listen_mod.db(0.9 ** 2), places=3)

    def test_what_the_log_says_has_numbers_and_no_words(self):
        turn = self.turn(self.ROOM + self.SPEECH + self.ROOM)
        marks = listen_mod.marks([
            {"avg_logprob": -0.3, "compression_ratio": 1.1, "no_speech_prob": 0.02},
            {"avg_logprob": -1.2, "compression_ratio": 2.6, "no_speech_prob": 0.01},
        ])
        self.assertEqual(marks, "score -1.20, repeats 2.60, no speech 0.02")  # the worst of each
        self.assertEqual(listen_mod.marks([]), "nothing written")
        self.ears.transcribe = lambda audio: listen_mod.Written("Armo, navy slurs and pat.", (marks, "nothing written"))
        with self.assertLogs("rmo.listen") as logged:
            self.assertEqual((self.ears.words(turn), self.ears.words(turn)), ("Armo, navy slurs and pat.",) * 2)
        self.assertEqual([record.getMessage() for record in logged.records], [  # once, however often its words are asked for
            "speech-to-text was done after the line ended (0.00s)",
            "a line's sound: 1.0s of speech, 19 dB over the room (-1 against -20); Whisper: score -1.20, repeats 2.60, "
            "no speech 0.02; without the hint: nothing written"])
        # Without a room, or with words from something that keeps no marks, it says so.
        other = Turn(np.zeros(7, dtype=np.float32), 0.0, 0.5, False, 0.0, loud_db=-30.2)
        self.ears.transcribe = lambda audio: "Yes."
        with self.assertLogs("rmo.listen") as logged:
            self.ears.words(other)
        self.assertEqual(logged.records[-1].getMessage(),
                         "a line's sound: 0.5s of speech, at -30 dB, the room not heard yet; Whisper: no marks")

    def test_a_drafts_marks_are_its_turns(self):
        marks = "score -0.20, repeats 1.00, no speech 0.01"
        _, (draft, turn) = self.listen_to(self.ROOM + self.SPEECH + [0.0] * 30)
        self.ears.transcribe = lambda audio: listen_mod.Written("Armo, hello.", (marks,))
        self.ears._turns.put(draft)
        self.ears._turns.put(turn)
        with self.assertLogs("rmo.listen") as logged:
            self.ears.words(self.ears.next_turn(self.stop))
        self.assertTrue(logged.records[-1].getMessage().endswith("Whisper: " + marks))

    def test_a_slow_draft_says_how_long_the_thread_was_busy(self):
        # Numbers only: a line that ended while the app's thread wrote a draft down waited that long.
        _, (draft, turn) = self.listen_to(self.ROOM + self.SPEECH + [0.0] * 30)
        clock = iter([draft.at, draft.at + listen_mod.SLOW_WRITE_S + 0.25])
        self.ears.transcribe = lambda audio: self.stop.set() or listen_mod.Written("Armo, hello.")  # and the wait ends
        self.ears._turns.put(draft)
        with mock.patch.object(listen_mod.time, "monotonic", lambda: next(clock, draft.at + 9.0)), \
                self.assertLogs("rmo.listen") as logged:
            self.assertIsNone(self.ears.next_turn(self.stop))
        self.assertEqual([record.getMessage() for record in logged.records], ["a draft took 1.25s to write down"])


class OneTry(unittest.TestCase):
    """A line is written down with one try, never Whisper's own six, and no longer than its sound could need."""

    def write(self, seconds: float, segments: list[dict]) -> tuple[listen_mod.Written, dict]:
        whisper = mock.Mock()
        whisper.transcribe.return_value = {"segments": segments}
        with mock.patch.dict(sys.modules, mlx_whisper=whisper):
            written = Listener._write_down(np.zeros(int(seconds * listen_mod.RATE), dtype=np.float32), "Armo.")
        whisper.transcribe.assert_called_once()
        return written, whisper.transcribe.call_args.kwargs

    def test_one_try_and_only_as_long_as_the_sound_could_need(self):
        clean = [{"text": " Armo, hello.", "avg_logprob": -0.3, "compression_ratio": 1.0, "no_speech_prob": 0.01}]
        written, asked = self.write(2.0, clean)
        self.assertEqual((written, written.failed), ("Armo, hello.", False))
        self.assertEqual(asked["temperature"], 0.0)  # a number, not Whisper's ladder of six
        self.assertEqual(asked["initial_prompt"], "Armo.")
        self.assertEqual(asked["sample_len"], 2 * listen_mod.TOKENS_S + listen_mod.TOKENS_SPARE)
        self.assertEqual(self.write(0.5, clean)[1]["sample_len"], 25)
        self.assertEqual(self.write(30.0, clean)[1]["sample_len"], listen_mod.TOKENS_MOST)  # never past Whisper's own

    def test_a_try_that_fails_whispers_checks_is_marked_and_not_tried_again(self):
        for marks in ({"avg_logprob": -1.4, "compression_ratio": 1.0}, {"avg_logprob": -0.4, "compression_ratio": 2.7}):
            written, _ = self.write(1.0, [{"text": " Diggles diggles.", "no_speech_prob": 0.0, **marks}])
            self.assertTrue(written.failed)


if __name__ == "__main__":
    unittest.main()
