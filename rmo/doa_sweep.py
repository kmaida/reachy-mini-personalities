"""Does the mic chip tell where a sound is? One sound that stays put, the head turned to known angles.

    .venv/bin/python doa_sweep.py              someone talks toward the robot from their seat the whole time
    .venv/bin/python doa_sweep.py --mac-voice  a Mac voice speaks from this Mac's speaker at each angle

It stops RMO, turns the head and body to each angle through the daemon, reads the chip ten times a second for
a few seconds, and starts RMO again. Everything goes through the daemon's local API: no microphone is opened
here, so it can be run from a remote session.

Read the last two columns. If the chip tells direction, the head's angle plus the chip's reading is about the
same on every row: that is where the sound is. If it follows the first column, the chip is only saying
"straight ahead of the head". "middle" takes the middle of the readings; "RMO" is how RMO takes a line's
direction (`where_from` in rmo_chat/motion.py), which gives readings off to the side more say. On 2026-12-09,
with the Mac's voice, both followed the head; with a person talking, on 2026-12-10, they didn't (see the README).
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import subprocess
import time
import urllib.request
from pathlib import Path

from rmo_chat.motion import where_from

API = "http://localhost:8000/api"
ANGLES = [0, 20, 40, 20, 0, -20, -40, -20, 0]  # degrees to the robot's left
LINE = "The quick brown fox jumps over the lazy dog, and then it runs back home again."
LISTEN_S = 4.5
# The chip also has a direction and a speech level for each of its four beams. Saved with --keep, to see
# whether the beam with the most speech in it tells direction better than the one number `get_DoA` gives.
BEAMS = ("AEC_AZIMUTH_VALUES", "AEC_SPENERGY_VALUES")


def call(path: str, body: dict | None = None, post: bool = False):
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(API + path, data=data, method="POST" if post or body is not None else "GET",
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=10) as reply:
        return json.loads(reply.read() or b"null")


def extra(name: str):
    """One of the chip's other readings, or None if the daemon won't give it."""
    try:
        return call(f"/audio/config/parameter/{name}")
    except Exception:
        return None


def turn(degrees: float) -> None:
    yaw = math.radians(degrees)
    call("/move/goto", {"head_pose": {"x": 0, "y": 0, "z": 0, "roll": 0, "pitch": 0, "yaw": yaw}, "body_yaw": yaw,
                        "duration": 1.0})
    time.sleep(1.6)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--mac-voice", action="store_true", help="a Mac voice speaks, instead of a person")
    parser.add_argument("--keep", type=Path, help="save every reading to this file")
    args = parser.parse_args()
    call("/apps/stop-current-app", post=True)
    time.sleep(2.0)
    call("/media/tracking/disable", post=True)  # or the head would go to a face by itself
    call("/state/doa")  # the first read after another program used the chip gives no answer
    rows = []
    print("head  readings  chip (middle)  head + chip: middle  RMO")
    try:
        for angle in ANGLES:
            turn(angle)
            head = math.degrees(call("/state/present_head_pose")["yaw"])
            voice = subprocess.Popen(["say", "-v", "Samantha", LINE]) if args.mac_voice else None
            polls, end = [], time.monotonic() + LISTEN_S
            while time.monotonic() < end:
                poll = call("/state/doa")
                if poll is not None:
                    poll["beams"] = [extra(name) for name in BEAMS]  # kept for a closer look; not in the table
                polls.append(poll)
                time.sleep(0.1)
            if voice is not None:
                voice.wait()
            # The chip's angle: 0 at the head's left, a quarter turn straight ahead of it.
            heard = [math.degrees(math.pi / 2 - p["angle"]) for p in polls if p and p["speech_detected"]]
            rows.append({"asked": angle, "head": head, "polls": polls})
            if heard:
                middle = statistics.median(heard)
                rmo = math.degrees(where_from([(math.radians(off), math.radians(head + off)) for off in heard]))
                print(f"{head:5.0f}  {len(heard):8}  {middle:13.0f}  {head + middle:19.0f}  {rmo:3.0f}")
            else:
                print(f"{head:5.0f}         0  (the chip heard no speech)")
    finally:
        turn(0)
        call("/apps/start-app/rmo", post=True)
    if args.keep:
        args.keep.write_text(json.dumps(rows, indent=1))


if __name__ == "__main__":
    main()
