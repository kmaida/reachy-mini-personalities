"""Hear one turn: wait for speech, follow it to the end, turn it into text.

End of turn comes from Silero VAD on the robot's mic: speech starts after a
few voiced frames in a row and ends after END_SILENCE_S of quiet. Text comes
from Whisper (large-v3-turbo) on MLX, the same model Mystery Night uses.

RMO only listens while it isn't talking (half duplex): the mic would hear the
speaker otherwise. The caller drains what the mic heard during playback.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import deque
from dataclasses import dataclass

import numpy as np

from audio import resample

from .robot_audio import RobotAudio

log = logging.getLogger("rmo.listen")

WHISPER_MODEL = "mlx-community/whisper-large-v3-turbo"
RATE = 16000
FRAME = 512  # Silero's frame at 16 kHz: 32 ms

SPEECH_PROB = 0.5  # a frame above this is voiced
QUIET_PROB = 0.35  # a frame below this counts toward the end-of-turn silence
START_FRAMES = 3  # ~0.1 s of voiced frames in a row starts a turn
END_SILENCE_S = 0.7  # quiet this long ends the turn
MIN_SPEECH_S = 0.3  # less voiced audio than this is a cough or a bump: ignored
MAX_TURN_S = 30.0
PRE_ROLL_S = 0.3  # audio kept from just before speech started

# Whisper writes these on near-silence. Only dropped when Whisper itself also
# thinks there was no speech.
NO_SPEECH_PROB = 0.6


@dataclass
class Turn:
    audio: np.ndarray  # mono float32, 16 kHz
    speech_end: float  # time.monotonic() of the last voiced frame
    voiced_s: float


class Listener:
    def __init__(self, whisper_model: str = WHISPER_MODEL):
        import torch
        from silero_vad import load_silero_vad

        torch.set_num_threads(1)
        self._torch = torch
        self.vad = load_silero_vad()
        self.whisper_model = whisper_model

    def warm_up(self) -> None:
        """Load Whisper's weights and compile, so the first turn isn't slow."""
        self.transcribe(np.zeros(RATE, dtype=np.float32))

    # -- end of turn -------------------------------------------------------

    def _voiced(self, frame: np.ndarray) -> float:
        return float(self.vad(self._torch.from_numpy(frame), RATE).item())

    def next_turn(self, mic: RobotAudio, stop: threading.Event) -> Turn | None:
        """Block until someone has said something and stopped. None if `stop`
        was set first."""
        self.vad.reset_states()
        pre = deque(maxlen=int(PRE_ROLL_S * RATE / FRAME))
        frames: list[np.ndarray] = []
        pending = np.zeros(0, dtype=np.float32)
        run = 0  # voiced frames in a row, before the turn starts
        started = False
        voiced = 0
        quiet = 0
        last_voiced = 0.0
        while not stop.is_set():
            chunk = mic.mini.media.get_audio_sample()
            if chunk is None or chunk.size == 0:
                time.sleep(0.005)
                continue
            chunk = np.asarray(chunk, dtype=np.float32)
            mono = chunk.mean(axis=1) if chunk.ndim == 2 else chunk
            pending = np.concatenate([pending, resample(mono, mic.in_rate, RATE)])
            while pending.size >= FRAME:
                frame, pending = pending[:FRAME], pending[FRAME:]
                p = self._voiced(frame)
                now = time.monotonic()
                if not started:
                    pre.append(frame)
                    run = run + 1 if p >= SPEECH_PROB else 0
                    if run >= START_FRAMES:
                        started, frames, voiced, last_voiced = True, list(pre), run, now
                        log.debug("speech started")
                    continue
                frames.append(frame)
                if p >= SPEECH_PROB:
                    voiced += 1
                    quiet = 0
                    last_voiced = now
                elif p < QUIET_PROB:
                    quiet += 1
                too_long = len(frames) * FRAME / RATE >= MAX_TURN_S
                if quiet * FRAME / RATE >= END_SILENCE_S or too_long:
                    voiced_s = voiced * FRAME / RATE
                    if voiced_s < MIN_SPEECH_S:
                        log.debug("ignored %.2fs of sound", voiced_s)
                        self.vad.reset_states()
                        started, run, quiet, frames = False, 0, 0, []
                        pre.clear()
                        continue
                    return Turn(np.concatenate(frames), last_voiced, voiced_s)
        return None

    # -- speech to text ----------------------------------------------------

    def transcribe(self, audio: np.ndarray) -> str:
        import mlx_whisper

        out = mlx_whisper.transcribe(
            audio,
            path_or_hf_repo=self.whisper_model,
            language="en",
            condition_on_previous_text=False,
        )
        kept = [s["text"] for s in out.get("segments", []) if s.get("no_speech_prob", 0) < NO_SPEECH_PROB]
        return " ".join(t.strip() for t in kept).strip()
