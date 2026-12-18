"""Checks for thinking sounds ("hmm", "um"): `.venv/bin/python -m unittest discover tests`.

Said over RMO, one stops its voice like any speech, and RMO goes on from the
sentence that was cut: from the last pause in it that was heard, or from its
start. Said into a silence, one goes nowhere. What counts as one is in
test_gate.py.
"""

from __future__ import annotations

import queue
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import anthropic  # noqa: E402
import numpy as np  # noqa: E402
from rmo_tts import SAMPLE_RATE, pick_up  # noqa: E402
from test_memory import _Stream  # noqa: E402
from test_timers import _App, _Ears, _Speaker, _Voice, clip  # noqa: E402

from rmo_chat import brain as brain_mod  # noqa: E402
from rmo_chat.app import HOLD_S, RMOChat, Said, heard_before  # noqa: E402
from rmo_chat.social import Social  # noqa: E402
from rmo_chat.brain import Brain, Line  # noqa: E402
from rmo_chat.gate import Gate  # noqa: E402
from rmo_chat.listen import Listener, Turn  # noqa: E402
from rmo_chat.memory import Notes  # noqa: E402


class _TalkedOver(_Speaker):
    """A speaker that someone talks over at the times in `over` (seconds
    after RMO started): like the real one it goes silent at once, drops what
    was queued, and plays nothing more until the app resumes it."""

    def __init__(self, clock, over):
        self.over: list[float] = []
        super().__init__(clock)
        self.over = [self.t0 + at for at in over]

    @property
    def stopped(self) -> bool:
        if self.over and self.clock() >= self.over[0]:
            self._stopped, self.stopped_at, self.until = True, self.over.pop(0), 0.0
        return self._stopped

    @stopped.setter
    def stopped(self, value: bool) -> None:
        self._stopped = value

    @property
    def speaking(self) -> bool:
        return not self.stopped and self.clock() < self.until

    def play(self, audio, sample_rate, hold=False):
        return None if self.stopped else super().play(audio, sample_rate, hold)


def _say_slowly(voice, text, chosen=None, quiet_in=lambda: 0.0):
    """Like `_Voice.say`, but every sentence takes 0.7 seconds to make."""
    voice.waited_on.append((text, quiet_in() <= 0))
    voice.clock.sleep(0.7)
    yield clip(text)


class SpokenOver(_App):
    """RMO is asked at 5 seconds and answers in three sentences of two
    seconds each, from 6.7 seconds on. Someone makes a sound over it."""

    ASKED = (5, "Armo, count for me.")
    ONE, TWO, THREE = "Here is one potato.", "Here are two potatoes.", "Here are three potatoes."
    COUNT = "Here is one potato. Here are two potatoes. Here are three potatoes."

    def rmo(self, lines: list[tuple], replies: list[str], over: tuple[float, ...] = ()) -> list[str]:
        """What went on RMO's speaker, in order, the greeting left out."""
        self.claude.replies += replies
        self.claude.sent.clear()
        speaker = _TalkedOver(self.clock, over)
        ears, self.voice = _Ears(self.clock, 40), _Voice(self.clock, speaker)
        for line in lines:
            ears.says(*line)
        self.brain = Brain(Notes(Path(self.dir.name) / "notes.md"), self.timers,
                           social=Social.configured() if self.household else None)
        RMOChat.__new__(RMOChat)._converse(self.robot, speaker, self.motion, self.voice, ears, self.brain, Gate(),
                                           self.timers, mock.MagicMock(), threading.Event())
        self.assertEqual(self.claude.replies, [])  # every reply the test wrote was asked for
        return [text for _, text in speaker.played][1:]

    def test_a_thinking_sound_and_rmo_goes_on_from_the_cut_sentence(self):
        for sound in ("Hmm.", ""):  # or a sound speech-to-text made no words of
            with self.subTest(sound=sound):
                said = self.rmo([self.ASKED, (9.2, sound, 1.3, True)], [self.COUNT], over=(9.5,))
                self.assertEqual(said, [self.ONE, self.TWO, self.THREE, self.TWO, self.THREE])
                self.assertEqual(len(self.claude.sent), 1)  # the sound went nowhere
                self.assertEqual(self.brain.history[-1]["content"], self.COUNT)  # and the whole answer was heard

    def test_words_stop_it_and_are_answered(self):
        said = self.rmo([self.ASKED, (9.2, "Wait, how many?", 1.3, True)], [self.COUNT, "Three!"], over=(9.5,))
        self.assertEqual(said, [self.ONE, self.TWO, self.THREE, "Three!"])
        self.assertNotIn("three potatoes", self.brain.history[-3]["content"])  # the answer as far as it was heard

    def test_someone_still_talking_meant_to_interrupt(self):
        with self.assertLogs("rmo", "INFO") as logs:
            said = self.rmo([self.ASKED, (9.2, "Hmm.", HOLD_S + 2, True)], [self.COUNT], over=(9.5,))
        self.assertEqual(said, [self.ONE, self.TWO, self.THREE])
        self.assertEqual(sum("leaving the rest unsaid" in line for line in logs.output), 1)

    def test_a_sentence_the_voice_was_still_making_is_made_again(self):
        # The second sentence is being made, from 6.85 to 7.55 seconds, while the first plays. (The "um"
        # begins once the first has: RMO doesn't begin into a sound someone is making.)
        with mock.patch.object(_Voice, "say", _say_slowly):
            said = self.rmo([self.ASKED, (6.9, "Um.", 1.1, True)], [self.COUNT], over=(7.0,))
        self.assertEqual(said, [self.ONE, self.ONE, self.TWO, self.THREE])
        self.assertEqual([text for text, _ in self.voice.waited_on].count(self.TWO), 2)

    def test_words_over_what_rmo_says_again_stop_it(self):
        said = self.rmo([self.ASKED, (9.2, "Hmm.", 1.3, True), (11.2, "Wait, stop.", 1.3, True)], [self.COUNT, "Okay!"],
                        over=(9.5, 11.5))
        self.assertEqual(said, [self.ONE, self.TWO, self.THREE, self.TWO, self.THREE, "Okay!"])
        # What was heard: the first sentence once, and the start of the second.
        self.assertRegex(self.brain.history[-3]["content"], r"^Here is one potato\. Here( are)?$")

    def test_a_line_that_was_waiting_keeps_its_turn(self):
        # Asked while RMO was making its first sentence, and finished before the "hmm" began.
        said = self.rmo([self.ASKED, (6.1, "Armo, and backwards?", 0.4), (9.2, "Hmm.", 1.3, True)],
                        [self.COUNT, "Three, two, one!"], over=(9.5,))
        self.assertEqual(said[-3:], [self.TWO, self.THREE, "Three, two, one!"])

    def test_before_rmos_first_sound_the_answer_is_kept_back(self):
        # Someone goes on talking from 6.2 seconds. RMO's first sentence is ready at 6.7.
        for what, replies, said in (
            ("No, backwards.", [self.COUNT, "Three, two, one!"], ["Three, two, one!"]),  # words: one answer to both
            ("Hmm.", [self.COUNT], [self.ONE, self.TWO, self.THREE]),  # a thinking sound: the answer, once
            ("Armo, count for me!", [self.COUNT], [self.ONE, self.TWO, self.THREE]),  # asked again: one answer
        ):
            with self.subTest(what=what):
                self.assertEqual(self.rmo([self.ASKED, (6.2, what, 1.0, True)], replies, over=(6.52,)), said)
                self.assertEqual(len(self.claude.sent), len(replies))
                if len(replies) == 2:  # the line is still there, unanswered; the answer nobody heard is not passed on
                    self.assertEqual(self.brain.history[-4]["content"], self.ASKED[1])
                    self.assertEqual(self.brain.history[-3]["content"], "...")

    def test_rmo_doesnt_begin_into_a_line_someone_just_began(self):
        # Begun at 6.6 seconds, and not yet long enough to stop RMO when its first sentence is ready at 6.7.
        said = self.rmo([self.ASKED, (6.6, "No, backwards.", 1.0, True)], [self.COUNT, "Three, two, one!"], over=(6.92,))
        self.assertEqual(said, ["Three, two, one!"])

    def test_nor_into_one_begun_in_a_silence_between_its_sentences(self):
        def slowly(voice, text, chosen=None, quiet_in=lambda: 0.0):
            voice.clock.sleep(3.0)  # each sentence takes longer to make than the one before it takes to play
            yield clip(text)

        # The second sentence is ready at 12.15 seconds, a second after the first ended. A "hmm" begins at 12.
        with mock.patch.object(_Voice, "say", slowly):
            said = self.rmo([self.ASKED, (12.0, "Hmm.", 1.0, True)], [self.COUNT], over=(12.32,))
        self.assertEqual(said, [self.ONE, self.TWO, self.THREE])  # and no start of the second that was cut

    def test_a_gap_cannot_hide_speech_before_a_fast_second_sentence(self):
        play = _TalkedOver.play

        def playing(speaker, audio, rate, hold=False):
            span = play(speaker, audio, rate, hold)
            if getattr(audio, "text", None) == self.ONE:
                speaker.clock.sleep(2.4)  # silence before the next sentence arrives
            elif not getattr(audio, "text", None):
                speaker.until += 0.15  # a queued gap makes a real speaker busy
            return span

        def fast(voice, text, chosen=None, quiet_in=lambda: 0.0):
            yield clip(text)

        with mock.patch.object(_TalkedOver, "play", playing), mock.patch.object(_Voice, "say", fast):
            said = self.rmo([self.ASKED, (8.3, "Wait.", 1, True)], [self.COUNT, "Okay!"], over=(8.62,))
        self.assertEqual(said, [self.ONE, "Okay!"])

    def test_but_a_noise_that_goes_on_doesnt_keep_rmo_silent(self):
        said = self.rmo([self.ASKED, (6.6, "", 5.0)], [self.COUNT])  # a tap running: it never stops RMO
        self.assertEqual(said, [self.ONE, self.TWO, self.THREE])

    def test_correction_gets_an_answer_while_the_old_stream_is_blocked(self):
        release, closed = threading.Event(), threading.Event()
        stream = self.claude.beta.messages.stream
        clock = self.clock

        class Stalled(_Stream):
            def __iter__(self):
                yield from _Stream("Here is ")
                clock.sleep(0.6)  # speech stops RMO before Claude finishes a sentence
                if not release.wait(3):
                    raise AssertionError("the correction waited for the old stream")
                yield from _Stream("the old answer. [timer: 300 | pasta]")

            def __exit__(self, *exc):
                closed.set()

        def answer(**request):
            reply = stream(**request)
            return Stalled(reply.text) if len(self.claude.sent) == 1 else reply

        self.claude.beta.messages.stream = answer
        try:
            said = self.rmo([self.ASKED, (6.2, "No, backwards.", 1, True)], ["", "Three, two, one!"], over=(6.52,))
            self.assertEqual(said, ["Three, two, one!"])
            self.assertEqual(self.brain.history[-3]["content"], "...")
            self.assertIn("No, backwards.", str(self.claude.sent[-1]["messages"]))
        finally:
            release.set()
        self.assertTrue(closed.wait(2))
        self.assertNotIn("old answer", str(self.brain.history))
        self.assertFalse(self.timers.due(600))

    def test_correction_at_search_start_keeps_no_stale_announcement(self):
        stream = self.claude.beta.messages.stream
        clock = self.clock

        class Search(_Stream):
            def __iter__(self):
                clock.sleep(0.6)
                yield mock.Mock(type="content_block_start", content_block=mock.Mock(type="server_tool_use"))

        def answer(**request):
            reply = stream(**request)
            return Search("") if len(self.claude.sent) == 1 else reply

        self.claude.beta.messages.stream = answer
        said = self.rmo([self.ASKED, (6.2, "No, backwards.", 1, True)], ["", "Three, two, one!"], over=(6.52,))
        self.assertEqual(said, ["Three, two, one!"])
        self.assertEqual(self.brain.history[-4]["content"], self.ASKED[1])
        self.assertEqual(self.brain.history[-3]["content"], "...")

    def test_hmm_replays_a_cut_sentence_before_the_next_token(self):
        replayed = threading.Event()
        stream = self.claude.beta.messages.stream
        first, second = self.ONE, self.TWO
        play = _TalkedOver.play

        class Stalled(_Stream):
            def __iter__(self):
                yield from _Stream(first + " ")
                if not replayed.wait(3):
                    raise AssertionError("recovery waited for the next sentence")
                yield from _Stream(second)

        def playing(speaker, audio, rate, hold=False):
            span = play(speaker, audio, rate, hold)
            if getattr(audio, "text", None) == first:
                if speaker.over:
                    speaker.clock.sleep(0.6)  # the stop comes during playback
                else:
                    replayed.set()
            return span

        self.claude.beta.messages.stream = lambda **kw: Stalled(stream(**kw).text)
        with mock.patch.object(_TalkedOver, "play", playing):
            said = self.rmo([self.ASKED, (6.9, "Hmm.", 1, True)], [""], over=(7.22,))
        self.assertEqual(said, [first, first, second])
        self.assertEqual(len(self.claude.sent), 1)
        self.assertEqual(self.brain.history[-1]["content"], first + " " + second)

    def test_listen_before_first_token_but_keep_the_quiet_decision(self):
        stream = self.claude.beta.messages.stream
        heard = threading.Event()

        def slow(**request):
            self.clock.sleep(0.6)
            if not heard.wait(3):
                raise AssertionError("the listener waited for Claude")
            return stream(**request)

        def words(ears, turn):
            if turn.interrupted:
                heard.set()
            return turn.audio

        self.claude.beta.messages.stream = slow
        with mock.patch.object(_Ears, "words", words):
            for sound, reply, expected in (("He really is.", "[quiet]", []),
                                           ("Hmm.", self.COUNT, [self.ONE, self.TWO, self.THREE]),
                                           (self.ASKED[1], self.COUNT, [self.ONE, self.TWO, self.THREE])):
                with self.subTest(sound=sound):
                    heard.clear()
                    said = self.rmo([self.ASKED, (6.2, sound, 1, True)], [reply], over=(6.52,))
                    self.assertEqual(said, expected)
                    self.assertEqual(len(self.claude.sent), 1)

    def test_unnamed_repeat_while_waiting_does_not_reopen_a_quiet_turn(self):
        stream = self.claude.beta.messages.stream

        def slow(**request):
            self.clock.sleep(0.6)
            return stream(**request)

        self.claude.beta.messages.stream = slow
        said = self.rmo([self.ASKED, (6.2, "Count for me.", 1, True)], ["[quiet]"], over=(6.52,))
        self.assertEqual((said, len(self.claude.sent)), ([], 1))

    def test_no_inline_request_when_both_readers_are_busy(self):
        brain = Brain(Notes(Path(self.dir.name) / "notes.md"), self.timers)
        readers = mock.Mock()
        stopped = threading.Event()

        def busy(timeout):
            stopped.set()
            return False

        readers.acquire.side_effect = busy
        with mock.patch.object(brain_mod, "_READERS", readers):
            self.assertEqual(list(brain.reply("Armo?", interrupted=stopped.is_set)), [])
        self.assertEqual(self.claude.sent, [])
        readers.release.assert_not_called()

    def test_shutdown_during_a_blocked_read_closes_it_when_it_returns(self):
        brain = Brain(Notes(Path(self.dir.name) / "notes.md"), self.timers)
        stopping, release, closed = threading.Event(), threading.Event(), threading.Event()

        class Stalled(_Stream):
            def __iter__(self):
                stopping.set()
                if not release.wait(3):
                    raise AssertionError("shutdown waited for the stream")
                yield from _Stream("Too late.")

            def __exit__(self, *exc):
                closed.set()

        self.claude.beta.messages.stream = lambda **kw: Stalled("")
        try:
            self.assertEqual(list(brain.reply("Armo?", stopping=stopping.is_set)), [])
        finally:
            release.set()
        self.assertTrue(closed.wait(2))
        self.assertNotIn("Too late", str(brain.history))

    def test_failed_request_before_a_verdict_does_not_admit_side_talk(self):
        stream = self.claude.beta.messages.stream

        def failed(**request):
            stream(**request)
            self.clock.sleep(0.6)
            raise anthropic.APIError("offline failure", mock.Mock(), body=None)

        self.claude.beta.messages.stream = failed
        with self.assertLogs("rmo", "ERROR"):
            said = self.rmo([self.ASKED, (6.2, "Pass the salt.", 1, True)], [""], over=(6.52,))
        self.assertEqual((said, len(self.claude.sent)), ([], 1))

    def test_stop_before_first_pull_does_not_edit_the_previous_reply(self):
        # "Armo, again." is stopped before Claude was even asked. Until 2026-12-18 it then got no answer at all,
        # and what stopped it went nowhere; now both go to Claude together (test_more_said.py).
        said = self.rmo([self.ASKED, (12, "Armo, again."), (12.7, "Pass the salt.", 1, True)],
                        [self.COUNT, "Okay, once more!"], over=(13.0,))
        self.assertEqual(said, [self.ONE, self.TWO, self.THREE, "Okay, once more!"])
        self.assertEqual(len(self.claude.sent), 2)  # "Armo, again." was never asked about by itself
        self.assertEqual([m["content"] for m in self.brain.history],
                         [self.ASKED[1], self.COUNT, "Armo, again.", "...", "Pass the salt.", "Okay, once more!"])

    def test_a_line_over_an_answer_rmo_didnt_have_needs_its_name(self):
        stream = self.claude.beta.messages.stream

        def slow(**request):
            self.clock.sleep(1.5)  # Claude takes a moment to decide that the line isn't for RMO
            return stream(**request)

        self.claude.beta.messages.stream = slow
        said = self.rmo([(5, "Armo is so funny."), (6.2, "He really is.", 1.0, True)], ["[quiet]"], over=(6.52,))
        self.assertEqual((said, len(self.claude.sent)), ([], 1))

    def test_into_a_silence_it_goes_nowhere_and_the_answer_after_it_is_heard(self):
        said = self.rmo([(5, "Armo, ask me one."), (10, "Hmm."), (13, "Four.")], ["What is two plus two?", "Yes!"])
        self.assertEqual(said, ["What is two plus two?", "Yes!"])
        self.assertEqual(len(self.claude.sent), 2)


def _voice(seconds: float) -> np.ndarray:
    return (0.3 * np.sin(2 * np.pi * 220 * np.arange(int(SAMPLE_RATE * seconds)) / SAMPLE_RATE)).astype(np.float32)


def _quiet(seconds: float) -> np.ndarray:
    return np.zeros(int(SAMPLE_RATE * seconds), dtype=np.float32)


class PickedUp(unittest.TestCase):
    """The cut sentence has sound in it here: a second of voice, a pause of
    0.3 seconds, and a second more."""

    SENTENCE = np.concatenate([_voice(1.0), _quiet(0.3), _voice(1.0)])

    def test_from_the_last_pause_that_was_heard(self):
        word = np.concatenate([_voice(1.0), _quiet(0.1), _voice(1.0)])  # a gap as short as the ones inside words
        for audio, heard_s, at in (
            (self.SENTENCE, 1.8, 1.26),  # heard into the second half: from just before it
            (self.SENTENCE, 1.1, 1.26),  # stopped in the pause: the same
            (self.SENTENCE, 0.8, 0.0),  # stopped before the pause: from the start
            (word, 1.8, 0.0),
        ):
            with self.subTest(heard_s=heard_s, seconds=audio.size / SAMPLE_RATE):
                self.assertAlmostEqual(pick_up(audio, SAMPLE_RATE, heard_s), at, places=2)

    def test_rmo_goes_on_from_there_and_knows_what_was_heard(self):
        # On the speaker from 10.0 to 12.3 seconds, and stopped at 11.9 by a "hmm".
        mic = mock.Mock(stopped_at=11.9)
        mic.play.side_effect = lambda audio, rate: (20.0, 20.0 + audio.size / rate)
        played = [Said(Line("One two three four five, six seven eight nine ten."), 10.0, 12.3, [self.SENTENCE])]
        RMOChat._say_again(mic, mock.Mock(), played, _quiet(0.18), making=None)
        (audio, _), = (call.args for call in mic.play.call_args_list)
        self.assertAlmostEqual(audio.size / SAMPLE_RATE, 1.04, places=2)  # the second half, and nothing else
        # Stopped again at once, by words: the first half was heard, the first time.
        self.assertEqual(heard_before(played, 20.0), "One two three four five,")
        self.assertEqual(heard_before(played, 21.1), "One two three four five, six seven eight nine ten.")


class Waiting(unittest.TestCase):
    """The real listener's part."""

    def setUp(self):
        self.ears = Listener.__new__(Listener)  # without loading the voice detector
        self.ears._turns, self.ears.hearing, self.ears.dead = queue.Queue(), False, False

    def test_a_wait_with_an_end_gives_up_then(self):
        self.assertIsNone(self.ears.next_turn(threading.Event(), until=time.monotonic() + 0.05))

    def test_a_listener_that_died_ends_the_next_wait_too(self):
        self.ears.dead = True  # and an earlier wait took its notice from the queue
        self.assertIsNone(self.ears.next_turn(threading.Event()))

    def test_a_turn_is_written_down_once(self):
        self.ears.transcribe = mock.Mock(return_value="Hmm.")
        turn = Turn(audio=None, speech_end=0.0, voiced_s=0.4, interrupted=True, started=0.0)
        self.assertEqual((self.ears.words(turn), self.ears.words(turn)), ("Hmm.", "Hmm."))
        self.ears.transcribe.assert_called_once()


if __name__ == "__main__":
    unittest.main()
