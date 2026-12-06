"""RMO's conversation app: listen, think, speak, in RMO's own voice.

    listen  Silero VAD finds the end of the turn; Whisper turns it into text
    think   Claude, with RMO's personality, streamed a sentence at a time
    speak   each sentence in RMO's voice (rmo_tts.py), queued on the robot's
            speaker while the next one is made; the first sentence plays while
            it is still being made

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
from .robot_audio import RobotAudio

log = logging.getLogger("rmo")

# No sentences of one or two words: the pitch guard misreads them (see brain.py).
GREETINGS = [
    "Hello, hello, Armo is awake and ready to talk!",
    "Beep boop, Armo is here. What shall we talk about today?",
    "Ding, Armo is awake. Hello, my friends!",
]
TROUBLE = "Oh no. Armo's thinking cable is all tangled. Can you say that again?"
AFTER_SPEAKING_S = 0.25  # let the room's echo of RMO's voice die down before listening


class RMOChat(ReachyMiniApp):
    custom_app_url: str | None = None

    def run(self, reachy_mini: ReachyMini, stop_event: threading.Event) -> None:
        t0 = time.monotonic()
        voice = RMOVoice()
        voice.warm_up()
        listener = Listener()
        listener.warm_up()
        brain = Brain()
        log.info("ready in %.1fs (model %s, effort %s)", time.monotonic() - t0, brain.model, brain.effort)

        wake_up_if_sleeping(reachy_mini)
        # Open the mic+speaker pipeline once for the whole session (see robot_audio.py).
        mic = RobotAudio(reachy_mini).open()
        motion = Motion(reachy_mini).start()
        try:
            self._say(mic, motion, voice.line(random.choice(GREETINGS)))
            brain.spoke_at = time.monotonic()
            while not stop_event.is_set():
                motion.set(LISTENING)
                log.info("listening")
                turn = listener.next_turn(mic, stop_event)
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
                self._respond(mic, motion, voice, brain, text, turn.speech_end, heard_at, stt_s)
        finally:
            motion.stop()
            mic.close()

    def _respond(self, mic, motion, voice, brain, text, speech_end, heard_at, stt_s) -> None:
        timing: dict = {}
        chosen: set[str] = set()  # the accent's R-word picks, kept across the reply
        gap = np.zeros(int(SAMPLE_RATE * SENTENCE_GAP_S), dtype=np.float32)
        first = True
        answer_logged = False
        try:
            claude_start = time.monotonic()
            for sentence in brain.reply(text, timing):
                got_sentence = time.monotonic()
                if first:
                    # The first sentence plays while it's being made: it's what
                    # everyone is waiting for. The rest are made whole while the
                    # previous one plays.
                    for chunk in voice.stream(sentence, chosen):
                        if first:
                            now = time.monotonic()
                            motion.set(SPEAKING)
                            # On a search turn the first line is said as the
                            # search starts, before Claude has written anything.
                            lead = (f"first token {timing['first_token']:.2f}" if "first_token" in timing
                                    else f"search started {timing['search']:.2f}" if "search" in timing
                                    else "no text")
                            log.info(
                                "time to first word %.2fs = end of turn %.2f + speech-to-text %.2f"
                                " + Claude %.2f (%s) + voice %.2f",
                                now - speech_end, heard_at - speech_end, stt_s,
                                got_sentence - claude_start, lead, now - got_sentence,
                            )
                            first = False
                        mic.play(chunk, SAMPLE_RATE, wait=False)
                elif "answer" in timing and not answer_logged:
                    # The first sentence after a search: everyone is waiting
                    # again (the announcement finished during the search), so it
                    # streams like the first one.
                    mic.play(gap, SAMPLE_RATE, wait=False)
                    for chunk in voice.stream(sentence, chosen):
                        if not answer_logged:
                            now = time.monotonic()
                            log.info("time to answer %.2fs after a search: Claude %.2f (search started %.2f)"
                                     " + voice %.2f", now - speech_end, got_sentence - claude_start,
                                     timing["search"], now - got_sentence)
                            answer_logged = True
                        mic.play(chunk, SAMPLE_RATE, wait=False)
                else:
                    audio = voice.sentence(sentence, chosen)
                    if audio.size == 0:
                        continue
                    mic.play(gap, SAMPLE_RATE, wait=False)
                    mic.play(audio, SAMPLE_RATE, wait=False)
                log.info("said: %s", sentence)
        except anthropic.APIError as e:
            log.error("Claude call failed: %s", e)
            self._say(mic, motion, voice.line(TROUBLE))
            brain.spoke_at = time.monotonic()
            return
        if first:
            # Nothing played (usually Claude stayed quiet: not for RMO), so
            # whatever the mic heard meanwhile is kept: it may be the next turn.
            log.info("stayed quiet (%s): decided in %.2fs",
                     "not for RMO" if timing.get("quiet") else "nothing to say", time.monotonic() - heard_at)
            return
        self._finish_speaking(mic)
        brain.spoke_at = time.monotonic()

    def _say(self, mic: RobotAudio, motion: Motion, audio: np.ndarray) -> None:
        motion.set(SPEAKING)
        mic.play(audio, SAMPLE_RATE, wait=False)
        self._finish_speaking(mic)

    @staticmethod
    def _finish_speaking(mic: RobotAudio) -> None:
        """Wait out the queued speech, throwing away what the mic hears meanwhile
        (RMO's own voice), so the next turn starts clean."""
        while mic.speaking:
            mic.drain(0.05)
            time.sleep(0.05)
        time.sleep(AFTER_SPEAKING_S)
        mic.drain(2.0)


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
