"""Offline teaching from a stationary, unmirrored view of one seated person.

The trajectory mirrors the demonstrator. In the camera image, nose down is
positive pitch, nose to image left is positive yaw (robot left), and image
right eye down is positive roll (robot right ear down). Camera roll looks
just like a tilt. Landmarks alone cannot verify fresh frames or a fixed view.
"""

from __future__ import annotations

import fcntl
import json
import math
import os
import re
import tempfile
import unicodedata
import uuid
from contextlib import contextmanager
from dataclasses import asdict, dataclass, replace
from pathlib import Path

import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.spatial.transform import Rotation

_AXES = {"shake": "z", "nod": "y", "tilt": "x"}
PEAK_DEGREES = 7.
MAX_REPLAY_SECONDS = 9.
MAX_DANCE_SECONDS = 15.  # Extra time for several beats without raising speed.
_REST = .4
_MAX_ENTRIES = 64


@dataclass(frozen=True)
class Curve:
    gesture: str
    duration: float
    shape: tuple[float, ...] | tuple[tuple[float, float, float], ...]

    @property
    def limit(self):
        return MAX_DANCE_SECONDS if self.gesture == "dance" else MAX_REPLAY_SECONDS

    @property
    def axes(self):
        if self.gesture != "dance":
            return {self.gesture}
        return {name for name, column in zip(_AXES, zip(*self.shape)) if any(column)}


def _number(value):
    if type(value) not in (int, float, np.float64) or not -1e12 <= value <= 1e12:
        raise ValueError("Invalid number.")
    return float(value)


def _landmarks(faces):
    if len(faces) != 1:
        raise ValueError("Keep exactly one face in view.")
    face = faces[0]
    if (not isinstance(face.score, (int, float, np.integer, np.floating))
            or isinstance(face.score, bool) or not .8 <= face.score <= 1):
        raise ValueError("Keep your face clearly visible.")
    points = np.asarray([face.right_eye, face.left_eye, face.nose])
    if (points.shape != (3, 2) or points.dtype.kind not in "iuf"
            or not ((points >= 0) & (points < 65536)).all()):
        raise ValueError("Invalid landmarks.")
    a, b, nose = points.astype(float)
    span = np.linalg.norm(b - a)
    if span < 30 or b[0] <= a[0]:
        raise ValueError("Move closer and face the camera.")
    center = (a + b) / 2
    axis = (b - a) / span
    rel = (nose - center) / span
    yaw, pitch = -rel @ axis, rel @ [-axis[1], axis[0]]
    roll = math.atan2(axis[1], axis[0])
    if abs(yaw) > .55 or not .08 <= pitch <= .95 or abs(roll) > .55:
        raise ValueError("Keep both eyes and your nose in view.")
    return yaw, pitch, roll, *center, span


def _strength(gesture, signal):
    if np.count_nonzero(abs(signal) > .55) < 3:
        raise ValueError("Hold the gesture a little longer.")
    if gesture == "shake" and not (signal.min() < -.45 and signal.max() > .45):
        raise ValueError("A shake needs both directions.")


def observe(samples, *, combined=False) -> Curve:
    """Validate every observation before resampling. Preserve both endpoints."""
    if not isinstance(samples, (tuple, list)) or not 20 <= len(samples) <= 62:
        raise ValueError("Capture 2 to 6 seconds at 10 Hz.")
    try:
        stamps, faces = zip(*samples, strict=True)
        t = np.array([_number(s) for s in stamps])
        t -= t[0]
        data = np.array([_landmarks(f) for f in faces])
    except (AttributeError, LookupError, TypeError, ValueError, OverflowError):
        raise ValueError("Keep one face clearly visible throughout the capture.") from None
    duration = float(t[-1])
    intervals = np.diff(t)
    if (not 2 <= duration <= 6 or abs(intervals.mean() - .1) > .006
            or np.max(abs(intervals - .1)) > .04 or intervals.std() > .02):
        raise ValueError("Unreliable timing. Try again in brighter light.")

    start, end = t <= _REST + 1e-8, t >= duration - _REST - 1e-8
    angles = data[:, :3]
    center, span = data[:, 3:5], data[:, 5]
    base = np.median(span[start])
    if (np.ptp(span) > .14 * base or np.max(abs(np.diff(span))) > .07 * base
            or np.linalg.norm(np.ptp(center, axis=0)) > .35 * base
            or np.max(np.linalg.norm(np.diff(center, axis=0), axis=1)) > .12 * base):
        raise ValueError("Keep the camera still and avoid leaning.")
    angles -= np.median(angles[start], axis=0)
    if np.max(abs(angles[start | end])) > .04:
        raise ValueError("Pause facing forward at both ends.")
    if np.max(abs(np.diff(angles, axis=0))) > .14:
        raise ValueError("Tracking jumped. Try a smoother movement.")

    grid = np.linspace(0., duration, round(duration * 10) + 1)
    raw = np.array([np.interp(grid, t, axis) for axis in angles.T])
    smooth = (raw[:, :-2] + 2 * raw[:, 1:-1] + raw[:, 2:]) / 4
    size = np.max(abs(smooth), axis=1)
    axis = int(size.argmax())
    if combined and size[axis] >= .09:
        # Suppress incidental drift. Keep the relative size and phase of
        # every sustained axis, including a one-sided turn within a dance.
        tracks = np.pad(smooth, ((0, 0), (1, 1))).T
        pause = math.ceil(_REST / grid[1] - 1e-8) + 1
        tracks[:pause] = tracks[-pause:] = 0.
        active = (size >= max(.06, .28 * size[axis])) & ((abs(tracks) >= .045).sum(axis=0) >= 3)
        if active.sum() >= 2:
            tracks[:, ~active] = 0.
            tracks /= np.linalg.norm(tracks, axis=1).max()
            curve = Curve("dance", duration, tuple(map(tuple, tracks.tolist())))
            minimum = compile_move(curve).minimum_seconds
            return retime(curve, minimum) if minimum > duration else curve
    if size[axis] < .09 or np.partition(size, 1)[1] > .55 * size[axis]:
        raise ValueError("Make a clearer movement, then face forward.")
    signal = np.pad(smooth[axis], 1)
    pause = math.ceil(_REST / grid[1] - 1e-8) + 1
    signal[:pause] = signal[-pause:] = 0.
    if max(abs(signal)) < .09:
        raise ValueError("Pause facing forward at both ends.")
    signal /= max(abs(signal))
    gesture = ("shake", "nod", "tilt")[axis]
    _strength(gesture, signal)
    return Curve(gesture, duration, tuple(signal.tolist()))


@dataclass(frozen=True)
class _Move:
    duration: float
    _axis: str
    _spline: PchipInterpolator
    retime_hint: str
    minimum_seconds: float

    def degrees(self, t: float):
        value = self._spline(min(self.duration, max(0., _number(t))))
        return value.tolist() if self._axis == "dance" else float(value)

    def evaluate(self, t: float):
        head = np.eye(4)
        if self._axis == "dance":
            yaw, pitch, roll = self.degrees(t)
            vector = np.array([roll, pitch, yaw])
            head[:3, :3] = Rotation.from_rotvec(vector, degrees=True).as_matrix()
            spread = .6 + .026 * pitch
            return head, np.array([-spread + .02 * roll, spread + .02 * roll]), math.radians(.35 * yaw)
        head[:3, :3] = Rotation.from_euler(self._axis, self.degrees(t), degrees=True).as_matrix()
        # Hold the gentle idle antenna spread throughout playback.
        return head, np.array([-.6, .6]), 0.


def compile_move(curve: Curve, *, replay=False) -> _Move:
    """Interpolate without overshoot or retiming. Reject excessive rates."""
    if (not isinstance(curve, Curve) or type(curve.gesture) is not str
            or curve.gesture not in (*_AXES, "dance") or not 2 <= _number(curve.duration) <= curve.limit
            or type(curve.shape) is not tuple or not 21 <= len(curve.shape) <= 61):
        raise ValueError("Invalid demonstration.")
    dance = curve.gesture == "dance"
    if dance:
        if not all(type(row) is tuple and len(row) == 3 for row in curve.shape):
            raise ValueError("Invalid dance.")
        signal = np.array([[_number(v) for v in row] for row in curve.shape])
        size = np.linalg.norm(signal, axis=1)
        if len(curve.axes) < 2 or not math.isclose(size.max(), 1., abs_tol=1e-10):
            raise ValueError("Expected a combined movement.")
        _strength("dance", size)
        axis = "dance"
    else:
        signal = np.array([_number(v) for v in curve.shape])
        if abs(signal).max() != 1:
            raise ValueError("Expected a normalized movement.")
        _strength(curve.gesture, signal)
        axis = _AXES[curve.gesture]
    pause = math.ceil(_REST * (len(signal) - 1) / curve.duration - 1e-8) + 1
    if np.any(signal[:pause]) or np.any(signal[-pause:]):
        raise ValueError("Expected neutral endpoints.")
    t = np.linspace(0., curve.duration, len(signal))
    if dance:
        # One scale across the recording keeps all directions and derivatives
        # continuous. Each component stays between its two adjacent samples.
        bounds = np.maximum(abs(signal[1:]), abs(signal[:-1]))
        signal /= np.linalg.norm(bounds, axis=1).max()
    spline = PchipInterpolator(t, PEAK_DEGREES * signal)
    # On each cubic interval acceleration is linear. Speed can peak only at
    # an endpoint or where acceleration crosses zero. Check both sides of knots.
    a, b, c, _ = spline.c
    h = np.diff(t)
    # These are preflight limits in degrees/s and degrees/s². The final
    # motion loop still has its own limits and transition checks.
    if dance:
        h = h[:, None]
    vertex = np.divide(-b, 3 * a, out=np.zeros_like(a), where=a != 0).clip(0, h)
    speeds = np.maximum.reduce([abs((3 * a * x + 2 * b) * x + c) for x in (0., vertex, h)])
    if dance:
        # Norm of per-component maxima bounds the full vector on each
        # interval. Allow margin for the rotating frame and stop on one tick.
        speed = np.linalg.norm(speeds, axis=1).max()
        accel = np.linalg.norm(np.maximum(abs(2*b), abs(6*a*h + 2*b)), axis=1).max()
        factor = max(speed / 12.5, math.sqrt(accel / 600))
        seconds = math.ceil(10 * curve.duration * factor) / 10 if factor > 1 else curve.duration
        if seconds > curve.limit:
            raise ValueError("Try a slower or shorter dance.")
        hint = f"Retime to at least {seconds:.1f} seconds for replay." if factor > 1 else ""
        if replay and hint:
            raise ValueError(hint)
        return _Move(curve.duration, axis, spline, hint, seconds)
    peak_speed = speeds.max()
    if np.max(abs(2 * b)) > 650 or np.max(abs(6 * a * h + 2 * b)) > 650 or peak_speed > 40:
        raise ValueError("Too fast or abrupt. Try a slower, smoother movement.")
    # An interruption can remove the full velocity in one 50 Hz tick.
    # Keep editing available so the owner can choose a slower duration.
    hint = ""
    seconds = curve.duration
    if peak_speed * 50 > 650:
        # Uniform retiming scales velocity inversely. Round up to a usable tenth.
        seconds = math.ceil(10 * curve.duration * peak_speed * 50 / 650) / 10
        hint = (f"Retime to at least {seconds:.1f} seconds for replay."
                if seconds <= MAX_REPLAY_SECONDS else "Teach a slower or simpler gesture for replay.")
        if replay:
            raise ValueError(hint)
    return _Move(curve.duration, axis, spline, hint, seconds)


def retime(curve: Curve, duration: float) -> Curve:
    if not isinstance(curve, Curve):
        raise ValueError("Invalid demonstration.")
    result = replace(curve, duration=_number(duration))
    compile_move(result)
    return result


@dataclass(frozen=True)
class Entry:
    id: str
    name: str
    revision: int
    curve: Curve


def _name(value):
    if type(value) is not str or not value.isprintable():
        raise ValueError("Invalid display name.")
    name = unicodedata.normalize("NFC", value.strip())
    if not 1 <= len(name) <= 48:
        raise ValueError("Use a display name of 1 to 48 printable characters.")
    return name


def _revision(value):
    if type(value) is not int or not 1 <= value <= 2**31 - 1:
        raise ValueError("Invalid revision.")
    return value


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate field.")
    return obj


def _find(entries, entry_id):
    for entry in entries:
        if entry.id == entry_id:
            return entry
    raise ValueError("Example no longer available.")


class Store:
    """Single owner, versioned snapshots. Re-read and check under a writer lock."""

    def __init__(self, path: Path):
        self.path = path

    def list(self) -> list[Entry]:
        try:
            with self.path.open("rb") as stream:
                raw = stream.read(512_001)
        except FileNotFoundError:
            return []
        try:
            if len(raw) > 512_000:
                raise ValueError
            data = json.loads(raw.decode("utf8"), object_pairs_hook=_unique)
            if (set(data) != {"version", "entries"} or type(data["version"]) is not int
                    or data["version"] != 1 or type(data["entries"]) is not list
                    or len(data["entries"]) > _MAX_ENTRIES):
                raise ValueError
            entries = []
            for item in data["entries"]:
                curve = item["curve"]
                if type(curve["shape"]) is not list:
                    raise ValueError
                curve["shape"] = tuple(tuple(v) if isinstance(v, list) else v for v in curve["shape"])
                item["curve"] = Curve(**curve)
                entry = Entry(**item)
                compile_move(entry.curve)
                _revision(entry.revision)
                if (not re.fullmatch("[a-f0-9]{32}", entry.id) or entry.name != _name(entry.name)
                        or any(e.id == entry.id or e.name.casefold() == entry.name.casefold()
                               for e in entries)):
                    raise ValueError
                entries.append(entry)
            return entries
        except (TypeError, KeyError, ValueError, RecursionError, OverflowError):
            raise ValueError("Invalid demonstration library.") from None

    def get(self, id: str) -> Entry:
        return _find(self.list(), id)

    @contextmanager
    def _edit(self):
        directory = self.path.parent
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        # Lock a stable inode across atomic renames, including concurrent sessions.
        lock = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
        try:
            fcntl.flock(lock, fcntl.LOCK_EX)
            entries = self.list()
            yield entries
            snapshot = {"version": 1, "entries": [asdict(e) for e in entries]}
            temp = tempfile.NamedTemporaryFile(dir=directory, delete=False)
            try:
                with temp:
                    temp.write(json.dumps(snapshot, allow_nan=False).encode())
                    temp.flush()
                    os.fsync(temp.fileno())
                os.replace(temp.name, self.path)
            finally:
                Path(temp.name).unlink(missing_ok=True)
        finally:
            os.close(lock)

    def save(self, name, curve, *, replace_id=None, revision=None) -> Entry:
        name = _name(name)
        compile_move(curve)
        with self._edit() as entries:
            if any(e.name.casefold() == name.casefold() and e.id != replace_id for e in entries):
                raise ValueError("Name already in use. Confirm replacement or choose another name.")
            if replace_id is None:
                if revision is not None or len(entries) >= _MAX_ENTRIES:
                    raise ValueError("Cannot add another example.")
                entry = Entry(uuid.uuid4().hex, name, 1, curve)
                entries.append(entry)
            else:
                old = _find(entries, replace_id)
                if old.revision != _revision(revision):
                    raise ValueError("Example changed. Review it again.")
                entry = Entry(old.id, name, _revision(revision + 1), curve)
                entries[entries.index(old)] = entry
        return entry

    def delete(self, id: str, revision: int) -> None:
        with self._edit() as entries:
            old = _find(entries, id)
            if old.revision != _revision(revision):
                raise ValueError("Example changed. Review it again.")
            entries.remove(old)
