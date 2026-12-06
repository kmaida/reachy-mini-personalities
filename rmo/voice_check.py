"""Check how well RMO hears a real person: `.venv/bin/python voice_check.py --who Sam`

Every number in the README about RMO's name was measured with Mac voices. This
measures real ones. It shows one line at a time; the person reads it to the
robot; the app's own listener (the robot's mic, voice detection, Whisper with
the name hint) writes down what it heard, and gate.py's own checks say whether
RMO would have caught its name, the nap phrases and "not you". Lines without
the name check that none is made up.

Nothing goes to Claude and RMO says nothing: all of this stays on the Mac.
RMO's app has to let go of the mic, so it is stopped first and started again at
the end.

The report is printed and saved under logs/voice_check/ (gitignored). No audio
is kept unless you pass --keep-audio; then the recordings are saved beside the
report, and `--replay <that folder>` checks the same voices again later, with
no robot, after a change to the hint or to the list of spellings.

Run it from a terminal. Started by another Python program it crashes while the
robot's audio library loads: that library's setup runs at Python startup, and a
second run of it in the child doubles every path it set (seen 2026-12-06).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import threading
import time
import urllib.request
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

from rmo_chat.gate import NAMES, has_name, nap_command, not_you, only_name
from rmo_chat.listen import RATE, Listener

ROOT = Path(__file__).resolve().parent
REPORTS = ROOT / "logs" / "voice_check"
DAEMON = "http://localhost:8000/api/apps"

# What each kind of line has to do, by gate.py's own tests.
CHECKS = {
    "name": has_name,
    "alone": only_name,
    "sleep": lambda heard: nap_command(heard) == "sleep",
    "wake": lambda heard: nap_command(heard) == "wake",
    "not you": lambda heard: has_name(heard) and not_you(heard),
    "no name": lambda heard: not has_name(heard),
}
LINES = [
    ("Armo, what time is it?", "name"),
    ("Armo, tell me a joke.", "name"),
    ("Hey Armo, what's the weather like today?", "name"),
    ("What do you think, Armo?", "name"),
    ("Can you dance for us, Armo?", "name"),
    ("Armo, remember that my favorite color is green.", "name"),
    ("Okay Armo, how far away is the moon?", "name"),
    ("Armo, tidy up your memory.", "name"),
    ("Armo, forget what I said about the party.", "name"),
    ("Reachy, look to your left.", "name"),
    ("Armo?", "alone"),
    ("Armo, go to sleep.", "sleep"),
    ("Good night, Armo.", "sleep"),
    ("Armo, wake up.", "wake"),
    ("Armo, not you.", "not you"),
    ("Can you reach the top shelf?", "no name"),
    ("Are more people coming for dinner?", "no name"),
    ("Did you take the trash out this morning?", "no name"),
]
_NAME = re.compile(r"\b(?:" + "|".join(NAMES) + r")\b", re.I)


class Result(NamedTuple):
    line: str
    kind: str
    heard: str

    @property
    def ok(self) -> bool:
        return bool(CHECKS[self.kind](self.heard))


def words(text: str) -> list[str]:
    return re.findall(r"[a-z']+", text.lower())


def is_attempt(line: str, heard: str) -> bool:
    """Whether `heard` is someone reading `line`, however it came out: at
    least half of the line's words, RMO's name aside. Anything else is other
    talk in the room, and the check goes on waiting."""
    want, got = words(_NAME.sub(" ", line)), words(heard)
    if not want:  # "Armo?"
        return 0 < len(got) <= 3
    return 2 * sum(w in got for w in want) >= len(want)


def instead_of_name(result: Result) -> str:
    """For a line whose name was missed: the words that stand where it was."""
    return " ".join(w for w in words(result.heard) if w not in words(result.line))


def report(who: str, source: str, results: list[Result]) -> str:
    def tally(*kinds: str) -> str:
        some = [r for r in results if r.kind in kinds]
        return f"{sum(r.ok for r in some)} of {len(some)}"

    rows = [f"Voice check: {who}, {datetime.now():%Y-%m-%d %H:%M}, {source}", ""]
    rows += [f" {'ok    ' if r.ok else 'MISSED'}  {r.line:<50} heard: {r.heard}" for r in results]
    named = [r for r in results if r.kind == "name"]
    spellings = Counter(m.group(0).title() for r in named if (m := _NAME.search(r.heard)))
    missed = [f'"{w}"' if (w := instead_of_name(r)) else "nothing at all" for r in named if not r.ok]
    exact = sum(words(r.line) == words(r.heard) for r in results)
    rows += [
        "",
        f"RMO's name caught: {tally('name')}."
        + (" Written as: " + ", ".join(f"{s} {n}" for s, n in spellings.most_common()) + "." if spellings else "")
        + (" Missed where it was written: " + ", ".join(missed) + "." if missed else ""),
        f'The name alone ("Armo?"): {tally("alone")}.',
        f'Nap, wake and "not you": {tally("sleep", "wake", "not you")}.',
        f"Lines without the name that stayed without it: {tally('no name')}.",
        f"Whole line heard word for word: {exact} of {len(results)}.",
    ]
    return "\n".join(rows)


# -- hearing the lines ------------------------------------------------------


def daemon(method: str, path: str) -> dict | None:
    with urllib.request.urlopen(urllib.request.Request(f"{DAEMON}/{path}", method=method), timeout=30) as response:
        return json.loads(response.read() or "null")


def warmed_up() -> Listener:
    listener = Listener()
    listener.warm_up()
    return listener


def stop_app() -> str | None:
    """Stop the app that holds the robot's mic. Returns its name, to start it again."""
    app = daemon("GET", "current-app-status")
    if not app or app["state"] not in ("starting", "running"):
        return None
    print(f"Stopping {app['info']['name']} so the mic is free; it starts again at the end.")
    daemon("POST", "stop-current-app")
    for _ in range(60):  # it lets go within a few seconds
        if not (now := daemon("GET", "current-app-status")) or now["state"] == "done":
            break
        time.sleep(0.5)
    return app["info"]["name"]


def read_to_the_robot(folder: Path | None) -> list[Result]:
    """Show each line and wait for someone to read it to the robot. With a
    `folder`, each recording is saved there."""
    import soundfile
    from reachy_mini import ReachyMini

    from rmo_chat.robot_audio import RobotAudio

    was_running = stop_app()
    stop = threading.Event()
    results: list[Result] = []
    try:
        # The robot first, then the speech models: the order the app uses.
        with ReachyMini() as mini:
            mic = RobotAudio(mini).open()
            listener = warmed_up()
            listener.start(mic, stop)
            print("Read each line to the robot as it appears. Ctrl-C stops early.\n")
            try:
                for i, (line, kind) in enumerate(LINES):
                    print(f"{i + 1:>2}/{len(LINES)}  say:   {line}")
                    while True:
                        turn = listener.next_turn(stop)
                        if turn is None:
                            raise RuntimeError("the listener stopped")
                        heard = listener.transcribe(turn.audio)
                        if is_attempt(line, heard):
                            break
                        print("       (heard something else; still waiting)")
                    results.append(Result(line, kind, heard))
                    print(f"       heard: {heard}   {'ok' if results[-1].ok else 'MISSED'}\n")
                    if folder:
                        soundfile.write(folder / f"{i:02d}.wav", turn.audio, RATE)
            finally:
                stop.set()
                time.sleep(0.1)  # the listener's thread reads the mic one last time before it closes
    except KeyboardInterrupt:
        print("\nStopped early.")
    finally:
        if was_running:
            daemon("POST", f"start-app/{was_running}")
            print(f"Started {was_running} again.")
    return results


def replay(listener: Listener, folder: Path) -> list[Result]:
    """Hear the recordings a --keep-audio run saved, in the same order."""
    import soundfile

    from audio import resample

    results = []
    for i, (line, kind) in enumerate(LINES):
        if not (clip := folder / f"{i:02d}.wav").exists():
            break
        audio, rate = soundfile.read(clip, dtype="float32", always_2d=True)
        results.append(Result(line, kind, listener.transcribe(resample(audio.mean(axis=1), rate, RATE))))
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Check how well RMO hears a real person.")
    parser.add_argument("--who", help="whose voice this is (and, if you like, where they sit)")
    parser.add_argument("--keep-audio", action="store_true", help="save the recordings beside the report")
    parser.add_argument("--replay", type=Path, metavar="FOLDER", help="check a --keep-audio run's recordings again")
    args = parser.parse_args()
    if not (args.who or args.replay):
        parser.error("say whose voice it is with --who, or give --replay a folder")

    if args.replay:
        results = replay(warmed_up(), args.replay)
        if not results:
            sys.exit(f"No recordings in {args.replay}.")
        print(report(args.who or args.replay.name, "replayed recordings", results))
        return
    folder = REPORTS / f"{datetime.now():%Y-%m-%d-%H%M}-{re.sub(r'[^A-Za-z0-9]+', '-', args.who).strip('-')}"
    folder.mkdir(parents=True, exist_ok=True)
    results = read_to_the_robot(folder if args.keep_audio else None)
    if not results:
        sys.exit("Nothing was heard.")
    text = report(args.who, "robot mic", results)
    (folder / "report.txt").write_text(text + "\n")
    print(f"\n{text}\n\nSaved in {folder / 'report.txt'}")


if __name__ == "__main__":
    main()
