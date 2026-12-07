"""The faces RMO knows: people who asked it to learn their face, and nobody else.

Everything here happens on this Mac. Claude never works out who someone is
from a picture; it is told, in words, who the camera sees (brain.py).

  finding   the robot SDK's own detector (YuNet, the one the daemon follows
            faces with) finds each face, its eyes and its nose
  reading   SFace, from OpenCV's model zoo (Apache 2.0, 37 MB, downloaded once
            on 2026-12-06), turns a face into a signature: 128 numbers that
            come out alike for the same person
  knowing   a face is someone RMO knows when its signature is close enough to
            one that person gave, and clearly closer than to anyone else's

What is kept: memory/faces.json (gitignored), a few signatures per person under
the name they gave. No picture is kept, but a signature is still a measurement
of a face: treat the file as private. A face nobody asked RMO to learn is never
stored: it is only ever "someone you don't know". At most MAX_PEOPLE people,
MAX_EACH signatures each (the oldest go first, so learning a face again in
other light replaces them).
"""

from __future__ import annotations

import json
import logging
import os
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .camera import lift_table

log = logging.getLogger("rmo.faces")

PATH = Path(__file__).resolve().parent.parent / "memory" / "faces.json"
MAX_PEOPLE = 12
MAX_EACH = 8
EVERYONE = ("everyone", "everybody", "all", "everything")  # [forget face: everyone]

MODEL_REPO = "opencv/face_recognition_sface"
MODEL_FILE = "face_recognition_sface_2021dec.onnx"
MODEL_REVISION = "3d7082438a6e4551e840c9b2bb60b71e8da4b524"

# How alike two signatures are is their cosine. OpenCV's own line for "the same
# person" is 0.363. RMO asks for more, and for a clear lead over the next-best
# person, because calling someone by the wrong name is worse than not knowing
# them. Measured on the robot on 2026-12-06, in a dim room: one face sitting
# still scored 0.76 to 0.98 against itself over 46 frames. Two different people
# were not measured.
MATCH = 0.42
LEAD = 0.06
# Learning: at least this many frames must show one and the same face.
MIN_FRAMES = 3
SAME = 0.5
# A face whose eyes are closer together than this (in camera pixels, of 1920
# across) is too far away to read: about three meters, going by the lens.
MIN_EYES = 22.0
DETECT_EVERY = 3  # faces are found in every third pixel of the frame, then read at full size

# Where SFace expects the right eye, the left eye and the nose in its 112x112 input.
_TEMPLATE = np.array([[38.2946, 51.6963], [73.5318, 51.5014], [56.0252, 71.7366]])
_SIZE = 112


@dataclass
class Seen:
    """One face in view: who it is (None: nobody RMO knows), how sure, where
    across the picture (0 at RMO's left, 1 at its right), and how big."""

    name: str | None
    score: float
    x: float
    size: float

    @property
    def where(self) -> str:
        return "on your left" if self.x < 0.36 else "on your right" if self.x > 0.64 else "in front of you"


def _key(name: str) -> str:
    return " ".join(re.sub(r"[\W_]+", " ", name.casefold()).split())


def everyone(name: str) -> bool:
    """[forget face: everyone] means all of them."""
    return _key(name) in EVERYONE


def _fit(points: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The turn-and-scale and the shift that best lay `points` on the template."""
    mean_p, mean_t = points.mean(axis=0), _TEMPLATE.mean(axis=0)
    p, t = points - mean_p, _TEMPLATE - mean_t
    u, s, vt = np.linalg.svd(t.T @ p / len(points))
    d = np.array([1.0, np.sign(np.linalg.det(u @ vt))])  # never a mirror image
    turn = u @ np.diag(d) @ vt
    scale = (s * d).sum() / (p ** 2).sum() * len(points)
    return scale * turn, mean_t - scale * turn @ mean_p


def crop(frame: np.ndarray, right_eye, left_eye, nose) -> np.ndarray:
    """The face, turned upright and scaled to SFace's 112x112 (BGR)."""
    from scipy.ndimage import map_coordinates

    a, b = _fit(np.array([right_eye, left_eye, nose], dtype=np.float64))
    ys, xs = np.mgrid[0:_SIZE, 0:_SIZE].astype(np.float64)
    src = np.linalg.inv(a) @ (np.stack([xs.ravel(), ys.ravel()]) - b[:, None])  # where each pixel comes from
    # Only the part of the frame the face is in is worked on.
    h, w = frame.shape[:2]
    x0, y0 = (int(np.clip(np.floor(v.min()) - 1, 0, limit - 2)) for v, limit in ((src[0], w), (src[1], h)))
    x1, y1 = (int(np.clip(np.ceil(v.max()) + 2, 2, limit)) for v, limit in ((src[0], w), (src[1], h)))
    part = frame[y0:y1, x0:x1].astype(np.float32)
    out = [map_coordinates(part[:, :, c], [src[1] - y0, src[0] - x0], order=1, mode="nearest") for c in range(3)]
    return np.stack(out, axis=-1).reshape(_SIZE, _SIZE, 3).round().astype(np.uint8)


class Reader:
    """Finds the faces in a frame and reads each one's signature. The two
    models load on first use (or `warm_up`), from files already on this Mac."""

    def __init__(self):
        self._detector = self._session = None

    def warm_up(self) -> None:
        if self._session is not None:
            return
        import onnxruntime as ort
        import scipy.ndimage  # noqa: F401  (loaded now, not at the first face)
        from huggingface_hub import hf_hub_download
        from reachy_mini.vision.face_detector import FaceDetector

        self._detector = FaceDetector()
        model = hf_hub_download(MODEL_REPO, MODEL_FILE, revision=MODEL_REVISION, token=False)
        options = ort.SessionOptions()
        options.log_severity_level = 3
        options.intra_op_num_threads = 2
        self._session = ort.InferenceSession(model, options, providers=["CPUExecutionProvider"])

    def __call__(self, frame: np.ndarray) -> list[tuple[np.ndarray, float, float]]:
        """Every face big enough to read: its signature (length 1), where it
        is across the frame (0 to 1), and its width in pixels."""
        self.warm_up()
        small = frame[::DETECT_EVERY, ::DETECT_EVERY]
        table = lift_table(small)  # a dim room: find and read the faces in the brightened frame
        found = self._detector.detect(small if table is None else table[small])
        out = []
        for face in found:
            right, left, nose = (np.array(p) * DETECT_EVERY for p in (face.right_eye, face.left_eye, face.nose))
            if np.linalg.norm(left - right) < MIN_EYES:
                continue
            picture = crop(frame, right, left, nose)
            if table is not None:
                picture = table[picture]
            blob = picture[:, :, ::-1].astype(np.float32).transpose(2, 0, 1)[np.newaxis]  # RGB, as SFace was trained
            signature = self._session.run(None, {self._session.get_inputs()[0].name: blob})[0][0].astype(np.float64)
            x, _, w, _ = face.bbox
            out.append((signature / max(np.linalg.norm(signature), 1e-9),
                        float((x + w / 2) * DETECT_EVERY / frame.shape[1]), float(w * DETECT_EVERY)))
        return out


class Faces:
    def __init__(self, path: Path = PATH, reader: Callable | None = None, max_people: int = MAX_PEOPLE,
                 max_each: int = MAX_EACH):
        """`reader` turns a frame into (signature, x, width) for each face in
        it; the real one is `Reader`."""
        self.path = Path(path)
        self.reader = reader or Reader()
        self.max_people, self.max_each = max_people, max_each
        self.people: dict[str, list[np.ndarray]] = self._load()

    # -- who is there ----------------------------------------------------------

    def names(self) -> list[str]:
        return list(self.people)

    def see(self, frame: np.ndarray) -> list[Seen]:
        """The faces in the frame, the biggest (closest) first, each with the
        name of the person it is, if RMO knows them. Two faces are never given
        the same name: the better match keeps it."""
        seen = [Seen(*self._who(signature), x, size) for signature, x, size in self.reader(frame)]
        for name in {s.name for s in seen if s.name}:
            same = sorted((s for s in seen if s.name == name), key=lambda s: -s.score)
            for other in same[1:]:
                other.name = None
        return sorted(seen, key=lambda s: -s.size)

    def _who(self, signature: np.ndarray) -> tuple[str | None, float]:
        scores = sorted(((max(float(signature @ known) for known in each), name)
                         for name, each in self.people.items()), reverse=True)
        if not scores:
            return None, 0.0
        best, name = scores[0]
        lead = best - scores[1][0] if len(scores) > 1 else 1.0
        return (name if best >= MATCH and lead >= LEAD else None), best

    # -- learning and forgetting -----------------------------------------------

    def learn(self, name: str, frames: list[np.ndarray]) -> tuple[str, list[np.ndarray]]:
        """Learn the face in `frames` as `name`. Returns how it went ("ok",
        "no face", "no name", "full", or "known as <someone else>") and the
        signatures `name` had before, for `put_back`."""
        name = " ".join(name.split())
        if not _key(name) or everyone(name):
            return "no name", []
        # One face per frame, or it isn't clear whose face this is.
        new = [faces[0][0] for faces in map(self.reader, frames) if len(faces) == 1]
        # And the same face in enough of them: the frames most like one of them.
        if new:
            middle = max(new, key=lambda s: sum(float(s @ other) for other in new))
            new = [s for s in new if float(s @ middle) >= SAME]
        if len(new) < MIN_FRAMES:
            return "no face", []
        mine = next((known for known in self.people if _key(known) == _key(name)), name)
        for other, each in self.people.items():
            if other != mine and max(float(s @ known) for s in new for known in each) >= MATCH:
                return f"known as {other}", []
        before = self.people.get(mine, [])
        if not before and len(self.people) >= self.max_people:
            return "full", []
        self.people[mine] = (before + new[:3])[-self.max_each:]  # three are plenty from one sitting
        self._save()
        return "ok", before

    def forget(self, name: str) -> dict[str, list[np.ndarray]]:
        """Forget a person's face (or everyone's). Returns who was forgotten,
        with their signatures, for `put_back`."""
        gone = {known: each for known, each in self.people.items() if everyone(name) or _key(known) == _key(name)}
        for known in gone:
            del self.people[known]
        if gone:
            self._save()
        return gone

    def put_back(self, name: str, before: list[np.ndarray]) -> None:
        """Take back a learning or a forgetting: `name` has the signatures it
        had before (none: RMO doesn't know them)."""
        mine = next((known for known in self.people if _key(known) == _key(name)), name)
        self.people.pop(mine, None)
        if before:
            self.people[mine] = before
        self._save()

    # -- the file --------------------------------------------------------------

    def _load(self) -> dict[str, list[np.ndarray]]:
        try:
            data = json.loads(self.path.read_text())
            return {str(name): [np.array(s, dtype=np.float64) for s in each] for name, each in data.items() if each}
        except FileNotFoundError:
            return {}
        except (OSError, ValueError, TypeError, AttributeError) as e:
            log.error("couldn't read the faces file, starting with none: %s", e)
            return {}

    def _save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps({name: [[round(float(v), 5) for v in s] for s in each]
                                       for name, each in self.people.items()}) + "\n")
            os.replace(tmp, self.path)  # the file is never half-written
        except OSError as e:  # still known until RMO stops; lost by a restart
            log.error("couldn't save the faces: %s", e)


def in_words(seen: list[Seen] | None, known: list[str]) -> str:
    """What Claude is told with a message: whose faces RMO knows, and who the
    camera sees now (`seen` is None when it gave no frame)."""
    if not known:
        return "You know nobody's face yet."
    faces = f"You know these faces: {', '.join(known)}."
    if seen is None:
        return f"{faces} Your camera gave no picture just now, so you can't tell who is there."
    if not seen:
        return f"{faces} Your camera sees no face right now."
    who = [f"{s.name or 'someone you don’t know'} {s.where}" for s in seen]
    listed = who[0] if len(who) == 1 else ", ".join(who[:-1]) + " and " + who[-1]
    return f"{faces} Your camera sees {listed}." + (" The first is the closest." if len(who) > 1 else "")
