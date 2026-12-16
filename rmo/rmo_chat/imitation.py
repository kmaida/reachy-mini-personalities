"""Local teaching from a gated voice command or an idle desktop request.

One bounded request at a time. No listener or worker survives the app. No
remote commands, model calls, voice enrolment or access to household memory.
"""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import select
import socket
import stat
import time
from dataclasses import asdict
from types import SimpleNamespace

import numpy as np

from .camera import lift_table
from .faces import DETECT_EVERY
from .imitation_engine import Store, compile_move, observe

DIRECTORY = Path.home() / ".rmo-lessons"
SOCKET = "teach.sock"
LIBRARY = "movements.json"
MAPPING = "mirror-v2"
CAPTURE_SECONDS = 4.0


def private_directory(path):
    path.mkdir(mode=0o700, exist_ok=True)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise PermissionError("Teaching requires an owner-only directory.")


def exclusive(path):
    lock = path.open("a")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        lock.close()
        raise
    return lock


def fingerprint(entry):
    move = compile_move(entry.curve)
    degrees = [move.degrees(i * move.duration / 300) for i in range(301)]
    blob = json.dumps([MAPPING, asdict(entry), degrees], sort_keys=True, allow_nan=False)
    return hashlib.sha256(blob.encode()).hexdigest()


def packet(**values):
    return json.dumps(values, allow_nan=False).encode() + b"\n"


class Cancelled(Exception):
    pass


def landmarks(detector, frame):
    small = frame[::DETECT_EVERY, ::DETECT_EVERY]
    lut = lift_table(small)
    faces = detector.detect(small if lut is None else lut[small])
    if len(faces) != 1:
        raise ValueError("Keep exactly one face visible.")
    face = faces[0]
    result = SimpleNamespace(score=face.score)
    for key in ("right_eye", "left_eye", "nose"):
        pair = np.asarray(getattr(face, key), dtype=float) * DETECT_EVERY
        if pair.shape != (2,) or not ((pair >= 0) & (pair < frame.shape[1::-1])).all():
            raise ValueError("Landmarks outside the frame.")
        setattr(result, key, pair)
    return [result]


def capture(camera, detector, checkpoint, seconds=CAPTURE_SECONDS, clock=time.monotonic):
    samples = []
    start = clock()
    previous = None
    try:
        for i in range(round(seconds * 10) + 1):
            checkpoint(start + i / 10)
            stamp, frame = camera.teaching_frame()
            try:
                if samples and not .059 <= stamp - samples[-1][0] <= .141:
                    raise ValueError("Camera cadence changed. Try better lighting.")
                digest = hashlib.blake2s(frame[::8, ::8].tobytes()).digest()
                if digest == previous:
                    raise ValueError("Camera repeated a frame.")
                previous = digest
                samples.append((stamp, landmarks(detector, frame)))
            finally:
                del frame
        checkpoint(clock())
        curve = observe(samples, combined=True)
        compile_move(curve)
        return curve
    finally:
        samples.clear()


class Teaching:
    """Only poll on the app thread. An unaccepted request times out on both ends."""

    def __init__(self, motion, camera, detector, allowed=(), directory=DIRECTORY):
        self.motion, self.camera, self.detector = motion, camera, detector
        self.allowed = frozenset(allowed)
        private_directory(directory)
        self.path = directory / SOCKET
        self.store = Store(directory / LIBRARY)
        self.lock = exclusive(directory / "app.lock")
        self.socket = socket.socket(socket.AF_UNIX)
        try:
            if self.path.is_socket():
                self.path.unlink()  # stale endpoint, exclusive app lock held
            self.socket.bind(str(self.path))
            self.path.chmod(0o600)
            self.socket.listen(1)
            self.socket.setblocking(False)
        except BaseException:
            self.socket.close()
            self.lock.close()
            raise

    @classmethod
    def configured(cls, motion, camera, faces):
        if os.getenv("RMO_IMITATION", "1") != "1" or not motion.gentle:
            return None
        axes = os.getenv("RMO_IMITATION_REPLAY", "").split(",")
        allowed = {axis.strip() for axis in axes} & {"nod", "shake", "tilt"}
        return cls(motion, camera, faces.reader.detector if faces else None, allowed, DIRECTORY)

    def close(self):
        self.socket.close()
        try:
            self.path.unlink(missing_ok=True)
        except OSError:
            pass
        finally:
            self.lock.close()

    def poll(self, busy):
        try:
            conn, _ = self.socket.accept()
        except OSError:
            return
        with conn:
            try:
                # Bound the entire read. A partial command cannot hold the conversation loop.
                conn.settimeout(.02)
                raw = conn.recv(1024)
                if not raw.endswith(b"\n"):
                    raise Cancelled
                req = json.loads(raw)
                if not isinstance(req, dict) or not 0 <= time.monotonic() - req["at"] <= .75:
                    raise Cancelled
                self.perform(req, busy, conn=conn)
            except Exception as exc:
                # No socket data, private names, pixels or detector errors in logs.
                try:
                    reason = "Stopped or busy. Wait for RMO to be idle."
                    if type(exc) is ValueError:
                        reason = str(exc)
                    conn.sendall(packet(error=reason))
                except OSError:
                    pass

    def perform(self, req, busy, *, conn=None, cue=None):
        """Share motion reservation, verification and cancellation across both interfaces."""
        readers = [] if conn is None else [conn]

        def notify(**values):
            if conn is not None:
                conn.sendall(packet(**values))

        if busy() or select.select(readers, [], [], 0)[0]:
            raise Cancelled
        action = req["action"]
        move = None
        if action == "capture":
            if self.detector is None or not self.camera.is_open:
                raise ValueError("Camera or local face detector unavailable.")
        elif action == "replay":
            def version():
                current = self.store.path.stat()
                return current.st_ino, current.st_mtime_ns, current.st_size

            saved = version()
            entry = self.store.get(req["id"])
            if fingerprint(entry) != req["digest"] or entry.revision != req["revision"]:
                raise ValueError("Movement changed. Preview again.")
            if not entry.curve.axes <= self.allowed:
                raise ValueError("Physical replay is disabled for this gesture.")
            move = compile_move(entry.curve, replay=True)
        else:
            raise Cancelled
        if busy() or select.select(readers, [], [], 0)[0]:
            raise Cancelled
        window = self.motion.reserve_lesson(move, time.monotonic())

        def checkpoint(until):
            while True:
                left = until - time.monotonic()
                if (busy() or window.cancelled or time.monotonic() >= window.deadline
                        or select.select(readers, [], [], min(.02, max(0., left)))[0]):
                    raise Cancelled
                if left <= 0:
                    return

        try:
            deadline = time.monotonic() + 4.
            notify(state="settling")
            while not window.ready:
                if time.monotonic() >= deadline:
                    raise ValueError("Could not verify a steady pose.")
                checkpoint(time.monotonic() + .02)
            if move is None:
                if cue is not None:
                    cue(checkpoint)
                else:
                    start = time.monotonic() + 3.
                    notify(state="countdown", start=start, duration=CAPTURE_SECONDS)
                    checkpoint(start)
                if not window.ready:
                    raise Cancelled
                seconds = 5.8 if req.get("dance") else CAPTURE_SECONDS
                curve = capture(self.camera, self.detector, checkpoint, seconds)
                checkpoint(time.monotonic())
                notify(state="review", curve=asdict(curve))
                return curve
            else:
                checkpoint(time.monotonic())
                if version() != saved or self.store.get(entry.id) != entry:
                    raise Cancelled
                start = time.monotonic()
                notify(state="playing", start=start, duration=move.duration)
                window.start(start)
                while not window.finished:
                    checkpoint(time.monotonic() + .02)
                    if not window.finished and version() != saved:
                        raise Cancelled
                notify(state="finished")
        finally:
            self.motion.release_lesson(window)
