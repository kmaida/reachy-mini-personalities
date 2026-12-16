"""Optional local YAMNet worker. Only the listener touches the nonblocking socket."""

import socket
import subprocess
from collections import deque
from pathlib import Path

import numpy as np

RUNTIME = Path(__file__).resolve().parents[1] / ".build" / "yamnet"
MODEL = RUNTIME / "yamnet.tflite"
PYTHON = RUNTIME / "bin" / "python"
SAMPLES = 15600  # 975 ms at 16 kHz
VOTES = {b"\x00": None, b"\x01": True, b"\x02": False}  # unknown, background, speech
TAIL = 4  # 128 ms after the last voiced frame, before the 320 ms Whisper draft


class Yamnet:
    @classmethod
    def start(cls):
        if not PYTHON.is_file() or not MODEL.is_file():
            return None
        channel = None
        try:
            channel, child = socket.socketpair()
            with child:
                channel.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 131072)
                child.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 131072)
                channel.setblocking(False)
                process = subprocess.Popen(
                    [PYTHON, "-IB", Path(__file__).resolve()], stdin=child, stdout=child,
                    stderr=subprocess.DEVNULL, env={"VECLIB_MAXIMUM_THREADS": "1"},
                )
            return cls(channel, process)
        except OSError:
            if channel is not None:
                channel.close()
            return None

    def __init__(self, channel, process):
        self.channel = channel
        self.process = process
        self.frames = deque(maxlen=31)
        self.index = 0
        self.last_frame = 0.
        self.last_voice = -100
        self.pending = None
        self.background = None
        self.disabled = False

    def hear(self, frame: np.ndarray | None, now: float, voiced: bool) -> None:
        """At most one outstanding window. A missed result never delays a turn."""
        if self.disabled:
            return
        self.index += 1
        gap = now - self.last_frame
        self.last_frame = now
        if frame is None or gap > .2:
            self.frames.clear()
            self.background = None
            self.last_voice = -100
        if frame is None:
            return
        if voiced:
            self.last_voice = self.index
            self.background = None
        # The listener never mutates a frame. Share its slices until submission.
        self.frames.append(frame)
        try:
            if self.pending is not None:
                sent, at = self.pending
                try:
                    result = self.channel.recv(1)
                except BlockingIOError:
                    if now - at < 2:
                        return
                    raise
                self.pending = None
                if result not in VOTES:
                    raise EOFError
                # A later utterance or resumed speech invalidates the bit.
                if sent - self.last_voice == TAIL and now - at < .16:
                    self.background = VOTES[result]
            # One aligned window per pause. Don't schedule inference during
            # the later Whisper draft or while generating a quiet reply.
            if len(self.frames) == self.frames.maxlen and self.index - self.last_voice == TAIL:
                samples = np.concatenate(self.frames)[-SAMPLES:]
                if self.channel.send(samples) != SAMPLES * 4:
                    raise OSError
                self.pending = self.index, now
        except (OSError, EOFError):
            self.disabled = True
            self.background = None
            self.frames.clear()
            self.channel.close()

    def close(self) -> None:
        self.disabled = True
        self.channel.close()
        if self.process.poll() is None:
            self.process.kill()
        self.process.wait()


def worker() -> None:
    import hashlib
    import sys

    from ai_edge_litert.interpreter import Interpreter

    # Pin the model and therefore the class indices. No model hub or downloads.
    data = MODEL.read_bytes()
    if hashlib.sha256(data).hexdigest() != "4d8b4a53282dc83ef04e3e7dbc4fbc98082e34e44ed798e16c3a0cdd4c584faf":
        return
    model = Interpreter(model_content=data, num_threads=1)
    model.allocate_tensors()
    source = model.get_input_details()[0]["index"]
    target = model.get_output_details()[0]["index"]
    # Laughter, singing, coughs, footsteps, clapping, music, doors, dishes,
    # running water, vacuum cleaner, typing and ringing phones.
    events = {*range(13, 19), 24, 25, 42, 43, 44, 48, 58, 62, 132, 348, 349,
              350, 352, 353, 358, 364, 371, 378, 380, 384, 385}
    while True:
        raw = sys.stdin.buffer.read(SAMPLES * 4)
        if len(raw) != SAMPLES * 4:
            return
        model.set_tensor(source, np.frombuffer(raw, dtype=np.float32))
        model.invoke()
        scores = model.get_tensor(target)[0]
        top = int(np.argmax(scores))
        # Abstain on mixed speech. Never expose labels, scores or audio.
        background = top in events and scores[top] >= .9 and scores[:6].max() < .2
        # Explicit speech is useful for comparisons. Abstentions are not votes.
        speech = top < 6 and scores[top] >= .9
        sys.stdout.buffer.write(b"\x01" if background else b"\x02" if speech else b"\x00")
        sys.stdout.buffer.flush()


if __name__ == "__main__":
    worker()
