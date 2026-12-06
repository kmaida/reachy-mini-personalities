"""RMO's conversation app: listen, think, speak, in RMO's own voice.

    listen  Silero VAD finds the end of the turn; Whisper turns it into text
    think   Claude, with RMO's personality, streamed a sentence at a time
    speak   each sentence in RMO's voice (rmo_tts.py), queued on the robot's
            speaker while the next one is made; the first sentence plays while
            it is still being made
    move    the body follows along by itself (motion.py); a sentence that
            starts with a tag such as [laugh] also gets that move (moves.py),
            started as the sentence starts playing

The listener (listen.py) runs on its own thread the whole time. When someone
talks over RMO it empties the speaker; this thread then sees `mic.stopped`,
drops the rest of the reply, and keeps only the words that were heard in
Claude's history. What the person said arrives as the next turn.

Every turn logs its time to first word: from the moment the person stopped
talking to the moment RMO's first sentence starts playing, split into the
end-of-turn wait, speech-to-text, Claude and the voice.

The daemon starts this through the small launcher in ../launcher (see the
README). To run it by hand, with the daemon running:
    cd personalities/rmo && .venv/bin/python -m rmo_chat
"""

from __future__ import annotations

import logging
import random
import threading
import time

import anthropic
import numpy as np
from reachy_mini import ReachyMini, ReachyMiniApp
from reachy_mini.reachy_mini import SLEEP_HEAD_POSE
from reachy_mini.utils.interpolation import distance_between_poses

from rmo_tts import SAMPLE_RATE, SENTENCE_GAP_S, RMOVoice

from .brain import Brain
from .listen import Listener
from .motion import LISTENING, SPEAKING, THINKING, Motion
from .moves import Moves
from .robot_audio import RobotAudio

log = logging.getLogger("rmo")

# No sentences of one or two words: the pitch guard misreads them (see brain.py).
GREETINGS = [
    "Hello, hello, Armo is awake and ready to talk!",
    "Beep boop, Armo is here. What shall we talk about today?",
    "Ding, Armo is awake. Hello, my friends!",
]
TROUBLE = "Oh no. Armo's thinking cable is all tangled. Can you say that again?"


class RMOChat(ReachyMiniApp):
    custom_app_url: str | None = None

    def run(self, reachy_mini: ReachyMini, stop_event: threading.Event) -> None:
        t0 = time.monotonic()
        voice = RMOVoice()
        voice.warm_up()
        listener = Listener()
        listener.warm_up()
        moves = Moves()
        brain = Brain(tags=moves.tags)
        log.info("ready in %.1fs (model %s, effort %s, %d moves)",
                 time.monotonic() - t0, brain.model, brain.effort, len(moves.tags))

        wake_up_if_sleeping(reachy_mini)
        # Open the mic+speaker pipeline once for the whole session (see robot_audio.py).
        mic = RobotAudio(reachy_mini).open()
        motion = Motion(reachy_mini, moves).start()
        voice.cancel = lambda: mic.stopped  # stop making a sentence nobody will hear
        listener.start(mic, stop_event)
        try:
            self._say(mic, motion, voice, random.choice(GREETINGS), move="hello")
            brain.spoke_at = time.monotonic()
            while not stop_event.is_set():
                motion.set(LISTENING)
                log.info("listening")
                turn = listener.next_turn(stop_event)
                if turn is None:
                    break
                heard_at = time.monotonic()
                motion.set(THINKING)
                text = listener.transcribe(turn.audio)
                stt_s = time.monotonic() - heard_at
                if not text:
                    log.info("heard %.1fs of speech but no words", turn.voiced_s)
                    continue
                log.info("heard: %s", text)
                self._respond(mic, motion, voice, brain, text, turn, heard_at, stt_s)
        finally:
            motion.stop()
            mic.close()

    def _respond(self, mic, motion, voice, brain, text, turn, heard_at, stt_s) -> None:
        mic.resume()
        speech_end = turn.speech_end
        timing: dict = {}
        chosen: set[str] = set()  # the accent's R-word picks, kept across the reply
        gap = np.zeros(int(SAMPLE_RATE * SENTENCE_GAP_S), dtype=np.float32)
        played: list[tuple[str, float, float]] = []  # each line, and when it starts and ends
        answer_logged = False
        claude_start = time.monotonic()
        reply = brain.reply(text, timing, interrupting=turn.interrupted)
        try:
            for line in reply:
                if mic.stopped:
                    break
                got_sentence = time.monotonic()
                sentence = line.text
                if not sentence:  # a move with no words to go with it
                    motion.play(line.move)
                    continue
                # The first sentence plays while it's being made: it's what
                # everyone is waiting for. So does the first one after a search
                # (the announcement finished during the search). The rest are
                # made whole while the previous one plays.
                first = not played
                answer = "answer" in timing and not answer_logged
                if not first:
                    mic.play(gap, SAMPLE_RATE)
                span = self._speak(mic, motion, voice, line, chosen, stream=first or answer)
                if span is not None:
                    played.append((sentence, *span))
                if mic.stopped:
                    break
                if span is None:
                    continue
                log.info("said: %s", sentence)
                if first:
                    # On a search turn the first line is said as the search
                    # starts, before Claude has written anything.
                    lead = (f"first token {timing['first_token']:.2f}" if "first_token" in timing
                            else f"search started {timing['search']:.2f}" if "search" in timing
                            else "no text")
                    log.info("time to first word %.2fs = end of turn %.2f + speech-to-text %.2f"
                             " + Claude %.2f (%s) + voice %.2f",
                             span[0] - speech_end, heard_at - speech_end, stt_s,
                             got_sentence - claude_start, lead, span[0] - got_sentence)
                elif answer:
                    log.info("time to answer %.2fs after a search: Claude %.2f (search started %.2f) + voice %.2f",
                             span[0] - speech_end, got_sentence - claude_start, timing["search"],
                             span[0] - got_sentence)
                    answer_logged = True
        except anthropic.APIError as e:
            log.error("Claude call failed: %s", e)
            if not mic.stopped:  # never talk over the person who just interrupted
                self._say(mic, motion, voice, TROUBLE)
                brain.spoke_at = time.monotonic()
                return
        finally:
            reply.close()  # ends Claude's stream if RMO was interrupted
        if mic.stopped:
            motion.cancel()  # someone talked over RMO: stop mid-move too, and listen
        if not played and not mic.stopped:
            # Nothing played (usually Claude stayed quiet: not for RMO).
            log.info("stayed quiet (%s): decided in %.2fs",
                     "not for RMO" if timing.get("quiet") else "nothing to say", time.monotonic() - heard_at)
            return
        while mic.speaking:
            time.sleep(0.05)
        if mic.stopped:
            heard = heard_before(played, mic.stopped_at)
            brain.cut_short(heard)
            log.info("interrupted; got as far as: %s", heard or "(nothing)")
        brain.spoke_at = time.monotonic()

    @staticmethod
    def _speak(mic, motion, voice, line, chosen, stream: bool) -> tuple[float, float] | None:
        """Voice a line and queue it on the speaker; its move, if it has one,
        starts when its first sound does. Returns when it starts and ends, or
        None if none of it was queued (RMO had been interrupted)."""
        chunks = voice.stream(line.text, chosen) if stream else [voice.sentence(line.text, chosen)]
        start = end = None
        for chunk in chunks:
            if chunk.size == 0:
                continue
            span = mic.play(chunk, SAMPLE_RATE)
            if span is None:
                break
            if start is None:
                start = span[0]
                motion.set(SPEAKING)
                if line.move:
                    motion.play(line.move, at=start)
            end = span[1]
        return None if start is None else (start, end)

    @staticmethod
    def _say(mic: RobotAudio, motion: Motion, voice: RMOVoice, line: str, move: str | None = None) -> None:
        """Say a fixed line, with a move if one is named, and wait for it to
        finish (or be interrupted)."""
        mic.resume()
        audio = voice.line(line)
        motion.set(SPEAKING)
        if move:
            motion.play(move)
        mic.play(audio, SAMPLE_RATE)
        while mic.speaking:
            time.sleep(0.05)


def heard_before(played: list[tuple[str, float, float]], cut: float) -> str:
    """Roughly the words of a reply that had played by `cut`: whole sentences,
    plus the same share of the interrupted one's words as of its time."""
    words: list[str] = []
    for sentence, start, end in played:
        w = sentence.split()
        if end <= cut:
            words += w
        elif start < cut:
            words += w[: int(len(w) * (cut - start) / (end - start))]
    return " ".join(words)


def wake_up_if_sleeping(mini: ReachyMini) -> None:
    """Run the SDK's wake-up move if the head is in the sleep pose (as Pollen's
    conversation app does). The daemon usually wakes the robot before starting
    the startup app, so this is for starting RMO by hand."""
    try:
        translation, rotation = distance_between_poses(np.asarray(mini.get_current_head_pose()), SLEEP_HEAD_POSE)[:2]
        if translation <= 0.05 and rotation <= 0.35:
            log.info("robot is asleep; waking it up")
            mini.enable_motors()
            mini.wake_up()
    except Exception as e:
        log.warning("wake-up check failed: %s", e)
