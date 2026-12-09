"""Count what the longer wait for an unfinished line did, from RMO's log. Prints numbers only, never words.

    uv run python hold_count.py                      # before and since the change
    uv run python hold_count.py "2026-12-10 08:00"   # before the change, and since another time

The longer wait (listen.py, UNFINISHED_SILENCE_S) went live at CHANGED. A line that was split at a pause leaves
one of two marks in the log, and the same marks are counted before and after:

  dropped rest   Claude stayed quiet on a line, and words without RMO's name were dropped within 8 seconds
  talked over    RMO was spoken over before its answer began, or within 2.5 seconds of its first sound

Both marks also come from table talk, so neither is a count of split lines; what is compared is their rate.
"""
import re
import sys
from datetime import datetime
from pathlib import Path

CHANGED = "2026-12-09 14:25"
LOGS = Path(__file__).parent / "logs"
LINE = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),(\d{3}) \S+ \w+ (.*)$")
OUTCOME = re.compile(r"heard (?!RMO's name as a line began)")  # what the app made of a line, one per line heard


def events() -> list[tuple[float, str]]:
    found = []
    for path in sorted(LOGS.glob("rmo.log*")):
        for raw in path.open(errors="replace"):
            if m := LINE.match(raw.rstrip("\n")):
                found.append((datetime.strptime(m[1], "%Y-%m-%d %H:%M:%S").timestamp() + int(m[2]) / 1000, m[3]))
    return sorted(found, key=lambda e: e[0])


def count(ev: list[tuple[float, str]]) -> dict[str, int]:
    n = dict.fromkeys(("reached", "dropped", "dropped_rest", "talked_over", "joined", "joined_reached", "waited",
                       "waited_reached", "to_1.0", "to_1.5", "to_2.0"), 0)
    sent = [i for i, (_, msg) in enumerate(ev) if msg.startswith("heard (")]
    n["reached"] = len(sent)
    n["dropped"] = sum(bool(re.match(r"heard \d+ words without RMO's name", msg)) for _, msg in ev)

    for i, (t, msg) in enumerate(ev):
        if msg.startswith("stayed quiet (not for RMO)"):
            for later, more in ev[i + 1:i + 12]:
                if later - t > 8:
                    break
                if re.match(r"heard \d+ words without RMO's name", more):
                    n["dropped_rest"] += 1
                    break

    for k, i in enumerate(sent):
        first = None
        for t, msg in ev[i + 1:sent[k + 1] if k + 1 < len(sent) else len(ev)]:
            if msg.startswith("time to first word"):
                first = t
            elif msg.startswith("someone spoke over RMO"):
                n["talked_over"] += first is None or t - first < 2.5
                break

    held: dict[int, str] = {}  # the log line saying what became of a held line -> how its wait ended
    for i, (_, msg) in enumerate(ev):
        went_on = re.match(r"a line went on after ([\d.]+)s of quiet", msg)
        if went_on or msg.startswith("a line sounded unfinished: waited"):
            if went_on:
                quiet = float(went_on[1])
                n["to_1.0" if quiet < 1.0 else "to_1.5" if quiet < 1.5 else "to_2.0"] += 1
            outcome = next((j for j in range(i + 1, len(ev)) if OUTCOME.match(ev[j][1])), None)
            if outcome is not None and held.get(outcome) != "joined":
                held[outcome] = "joined" if went_on else "waited"
    for outcome, how in held.items():
        n[how] += 1
        n[how + "_reached"] += ev[outcome][1].startswith("heard (")
    return n


def main() -> None:
    since = datetime.strptime(sys.argv[1] if len(sys.argv) > 1 else CHANGED, "%Y-%m-%d %H:%M").timestamp()
    changed = datetime.strptime(CHANGED, "%Y-%m-%d %H:%M").timestamp()
    ev = events()
    before, after = count([e for e in ev if e[0] < changed]), count([e for e in ev if e[0] >= max(since, changed)])

    def rate(n: dict[str, int]) -> str:
        marks = n["dropped_rest"] + n["talked_over"]
        return f"{100 * marks / n['reached']:.1f}" if n["reached"] else "-"

    print(f"{'':44}{'before':>8}{'since':>8}")
    for label, key in (("lines that reached Claude", "reached"), ("lines dropped for want of RMO's name", "dropped"),
                       ("mark: dropped rest", "dropped_rest"), ("mark: talked over", "talked_over")):
        print(f"{label:44}{before[key]:>8}{after[key]:>8}")
    print(f"{'marks per 100 lines that reached Claude':44}{rate(before):>8}{rate(after):>8}")
    print(f"\nsince the change, lines kept whole across a pause: {after['joined']}"
          f" ({after['joined_reached']} of them reached Claude)")
    print(f"  pauses of 0.7-1.0s: {after['to_1.0']}, 1.0-1.5s: {after['to_1.5']}, 1.5-2.0s: {after['to_2.0']}")
    print(f"lines that waited the full 2 seconds and nothing more came: {after['waited']}"
          f" ({after['waited_reached']} of them reached Claude, each answered about 1.3s later)")


if __name__ == "__main__":
    main()
