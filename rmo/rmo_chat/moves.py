"""The moves RMO makes on purpose: one tag in a reply, one move on the robot.

Claude writes a tag such as [laugh] at the start of a sentence (brain.py tells
it how, from TAGS below); the app plays that move as the sentence starts. The
moves are Pollen's recordings, which the daemon downloads when it starts:

    pollen-robotics/reachy-mini-emotions-library   about 85 emotions, 2 to 20 s
    pollen-robotics/reachy-mini-dances-library     19 dance steps, about 2 s each

Only the motion is used. The recordings come with sounds (laughs, whines), and
RMO has its own voice.

Each tag has a few moves to choose from, so the same feeling doesn't always
look the same. A tuple is several recordings played one after another. A tag
whose recordings aren't on this Mac is left out, and Claude isn't told about it.

Nine dance steps are not used: chin_lead, head_tilt_roll, polyrhythm_combo,
groovy_sway_and_roll, neck_recoil, sharp_side_tilt, simple_nod, pendulum_swing
and chicken_peck. Their big rolls and lunges knocked the head on the body's
front lip; in the robot's own mic they were the loudest steps by far
(2026-12-06, see the README). The emotion dance3 is left out for one hard knock.

Two tags are not recordings (ALONG): [dance along] starts RMO dancing in time
to music in the room, and [stop dancing] ends it. Those moves are made from
the beat as it is heard (dance.py), and go on until they are stopped.
"""

from __future__ import annotations

import json
import logging
import random
from pathlib import Path

import numpy as np
from reachy_mini.motion.move import Move
from reachy_mini.motion.recorded_move import RecordedMove
from reachy_mini.utils import create_head_pose

log = logging.getLogger("rmo.moves")

DATASETS = [
    "pollen-robotics/reachy-mini-emotions-library",
    "pollen-robotics/reachy-mini-dances-library",
]

_LONG_DANCE_A = ("side_to_side_sway", "side_to_side_sway", "uh_huh_tilt", "uh_huh_tilt", "interwoven_spirals",
                 "yeah_nod", "yeah_nod", "dizzy_spin", "dizzy_spin")
_LONG_DANCE_B = ("jackson_square", "side_to_side_sway", "side_to_side_sway", "stumble_and_recover",
                 "yeah_nod", "yeah_nod", "uh_huh_tilt", "uh_huh_tilt")

# tag: (when to use it, as Claude reads it; the moves to choose from)
TAGS: dict[str, tuple[str, list]] = {
    "happy": ("something makes you happy", ["cheerful1", "enthusiastic2"]),
    "excited": ("great news, or you can't wait", ["enthusiastic1", "success2"]),
    "proud": ("you did something well", ["proud2", "proud3", "success1"]),
    "laugh": ("something is funny", ["laughing2", "laughing1"]),
    "love": ("someone is kind to you, or you adore something", ["loving1"]),
    "thanks": ("thanking someone", ["grateful1", "helpful2"]),
    "hello": ("greeting someone", ["welcoming1", "welcoming2"]),
    "yes": ("a nodding yes", ["yes1", "understanding2"]),
    "no": ("a head-shaking no", ["no1", "no_excited1"]),
    "curious": ("you wonder about something", ["inquiring1", "inquiring2", "inquiring3"]),
    "think": ("pondering a hard one", ["thoughtful1", "thoughtful2"]),
    "confused": ("you don't understand", ["incomprehensible2", "uncertain1"]),
    "surprised": ("a surprise", ["surprised1", "surprised2", "amazed1"]),
    "oops": ("you made a mistake", ["oops1", "oops2"]),
    "sad": ("something is sad", ["downcast1", "sad2"]),
    "shy": ("you're embarrassed", ["shy1", "uncomfortable1"]),
    "scared": ("something is scary, or pretend-scary", ["fear1", "scared1"]),
    "grumpy": ("you're pretend-annoyed", ["displeased1", "irritated1", "impatient1"]),
    "sleepy": ("a yawn", ["tired1"]),
    "fierce": ("your pretend-fierce moment, like a karate move",
               [("grid_snap", "side_glance_flick", "yeah_nod"), "furious1"]),
    "peekaboo": ("playing peekaboo", ["side_peekaboo"]),
    "wiggle": ("a quick happy wiggle, three seconds",
               ["dance1", ("side_to_side_sway", "side_to_side_sway"), ("uh_huh_tilt", "yeah_nod")]),
    "dance": ("a real dance of your own, about fifteen seconds, for when someone asks you to dance and no music is on",
              ["dance2", _LONG_DANCE_A, _LONG_DANCE_B]),
    "look left": ("turning your head to your left", [("look", 40, 0)]),
    "look right": ("turning your head to your right", [("look", -40, 0)]),
    "look up": ("looking up", [("look", 0, -22)]),
    "look down": ("looking down", [("look", 0, 18)]),
}


# Dancing along (dance.py): not recordings, and offered only when the app can hear the beat.
DANCE_ALONG, STOP_DANCING = "dance along", "stop dancing"
ALONG: dict[str, str] = {
    DANCE_ALONG: "dancing in time to music that is playing in the room, on and on (see DANCING TO MUSIC)",
    STOP_DANCING: "stopping that dance",
}


class _Recording(Move):
    """One of Pollen's recordings, without its sound, safe to ask about any time."""

    def __init__(self, name: str, data: dict):
        self.name = name
        self._move = RecordedMove(data)
        # RecordedMove refuses the last instant of its own duration.
        self._last = max(0.0, min(self._move.duration, self._move.timestamps[-1]) - 0.02)

    @property
    def duration(self) -> float:
        return self._last

    def evaluate(self, t: float):
        head, antennas, yaw = self._move.evaluate(min(max(t, 0.0), self._last))
        return head, np.asarray(antennas, dtype=np.float64), float(yaw)


class _Chain(Move):
    """Several moves, one after another."""

    def __init__(self, moves: list[Move]):
        self.moves = moves

    @property
    def duration(self) -> float:
        return sum(m.duration for m in self.moves)

    def evaluate(self, t: float):
        for move in self.moves:
            if t < move.duration:
                return move.evaluate(t)
            t -= move.duration
        return self.moves[-1].evaluate(self.moves[-1].duration)


class _Look(Move):
    """Turn the head (degrees: yaw to RMO's left, pitch down), hold, come back."""

    duration = 2.6
    TURN_S = 0.6

    def __init__(self, yaw: float, pitch: float):
        self.yaw, self.pitch = yaw, pitch

    def evaluate(self, t: float):
        k = max(0.0, min(1.0, t / self.TURN_S, (self.duration - t) / self.TURN_S))
        k = k * k * (3 - 2 * k)  # ease in and out
        return create_head_pose(yaw=self.yaw * k, pitch=self.pitch * k), np.array([0.15, -0.15]), 0.0


def _recordings(names: set[str]) -> dict[str, dict]:
    """The named recordings that are already on this Mac. Never downloads."""
    from huggingface_hub import snapshot_download

    found: dict[str, dict] = {}
    for dataset in DATASETS:
        try:
            folder = Path(snapshot_download(dataset, repo_type="dataset", local_files_only=True))
        except Exception as e:
            log.warning("recorded moves from %s aren't on this Mac (%s)", dataset, type(e).__name__)
            continue
        for name in names - set(found):
            for path in (folder / f"{name}.json", folder / "data" / f"{name}.json"):
                if path.exists():
                    found[name] = json.loads(path.read_text())
                    break
    return found


def _names(option) -> tuple[str, ...]:
    """The recordings an option needs."""
    if isinstance(option, str):
        return (option,)
    return () if option[0] == "look" else tuple(option)


class Moves:
    """Every tag that can be played here, and a move for it on request."""

    def __init__(self, recordings: dict[str, dict] | None = None):
        if recordings is None:
            recordings = _recordings({n for _, options in TAGS.values() for o in options for n in _names(o)})
        clips = {name: _Recording(name, data) for name, data in recordings.items()}
        self._options: dict[str, list[tuple[str, Move]]] = {}
        for tag, (_, options) in TAGS.items():
            built = [(label, move) for o in options if (label := self._label(o)) and (move := self._build(o, clips))]
            if built:
                self._options[tag] = built
        self._last: dict[str, str] = {}
        missing = sorted(set(TAGS) - set(self._options))
        if missing:
            log.warning("no recordings for these tags, so RMO won't use them: %s", ", ".join(missing))

    @staticmethod
    def _label(option) -> str:
        return option if isinstance(option, str) else "+".join(str(p) for p in option)

    @staticmethod
    def _build(option, clips: dict[str, _Recording]) -> Move | None:
        if isinstance(option, str):
            return clips.get(option)
        if option[0] == "look":
            return _Look(option[1], option[2])
        return _Chain([clips[n] for n in option]) if all(n in clips for n in option) else None

    @property
    def tags(self) -> list[str]:
        return list(self._options)

    def pick(self, tag: str) -> tuple[str, Move] | None:
        """A move for the tag (and its name, for the log): not the one it gave
        last time, when there's a choice."""
        options = self._options.get(tag)
        if not options:
            return None
        fresh = [o for o in options if o[0] != self._last.get(tag)] or options
        label, move = random.choice(fresh)
        self._last[tag] = label
        return label, move


def describe(tags: list[str]) -> str:
    """The tag list as Claude reads it."""
    return "; ".join(f"[{tag}] {ALONG[tag] if tag in ALONG else TAGS[tag][0]}" for tag in tags)


def demonstration(move, t):
    """Local head target for legible gentle yes/no and directional gestures.

    Keep the recording's timing and antenna track. The caller still applies
    lip correction, directional attention and per-tick limits.
    """
    if isinstance(move, _Look):
        k = max(0., min(1., t / .75, (move.duration - t) / .75))
        k = k * k * (3 - 2 * k)
        return create_head_pose(yaw=.55 * move.yaw * k, pitch=.70 * move.pitch * k)
    if isinstance(move, _Recording) and move.name in ("yes1", "understanding2", "no1", "no_excited1"):
        # One smooth cycle through both sides with zero velocity at either end.
        u = t / move.duration
        swing = np.sin(2 * np.pi * u) * np.sin(np.pi * u) / .77
        if move.name in ("yes1", "understanding2"):
            return create_head_pose(pitch=-11 * swing)
        return create_head_pose(yaw=17 * swing)
    return None


# Extra rotation at the characteristic beat of each understated recording.
# Seconds, roll, pitch, yaw (degrees). Preserve the recorded path and timing.
_ACCENTS = {
    "enthusiastic1": (.78, 0, -9, 0), "success2": (1.45, -5, 0, 0),
    "proud2": (2.52, 0, -4, 0), "success1": (1.55, 0, -10, 0),
    "laughing2": (2.20, 0, 9, 0), "laughing1": (2.56, 0, -4, 0),
    "loving1": (1.60, 0, 6, 0), "grateful1": (.85, 0, 11, 0),
    "welcoming2": (2.92, 0, -5, 0), "inquiring1": (1.36, 0, -4, 0),
    "inquiring2": (1.68, 0, -7, 0), "inquiring3": (1.50, 4, 0, 0),
    "thoughtful1": (3.26, 0, -4, 0), "thoughtful2": (3.42, 0, -4, 0),
    "uncertain1": (3., 0, 0, -9), "surprised1": (1.65, 0, 0, -8),
    "surprised2": (1.65, 0, -3, 0), "amazed1": (.75, -3, 0, 0),
    "oops1": (1.36, 0, 0, 8), "oops2": (.65, 0, 0, 10),
    "downcast1": (4.78, 0, 4, 0), "sad2": (2.40, 0, 4, 0),
    "uncomfortable1": (2.84, 0, 5, 0), "scared1": (2.42, 0, 0, -3),
    "displeased1": (1.08, 0, 4, 0), "irritated1": (.72, 0, 3, 0),
    "impatient1": (1.98, 0, 10, 0), "tired1": (2.06, 0, -4, 0),
    "dance1": (1.10, 0, 10, 0),
}


def accent(head, move, t):
    profile = _ACCENTS.get(move.name) if isinstance(move, _Recording) else None
    if profile is None:
        return head
    peak, roll, pitch, yaw = profile
    # Zero speed at entry, peak and exit. Rotate locally without adding travel.
    width = min(1.2, peak, move.duration - peak)
    if abs(t - peak) >= width:
        return head
    k = .5 + .5 * np.cos(np.pi * (t - peak) / width)
    return head @ create_head_pose(roll=k * roll, pitch=k * pitch, yaw=k * yaw)
