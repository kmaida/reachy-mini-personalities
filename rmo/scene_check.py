"""Try a change to what RMO sends Claude: is the first sentence sooner, and are the answers as good?

    .venv/bin/python scene_check.py --change '{"thinking": {"type": "between_tools"}}'
    .venv/bin/python scene_check.py --change '{"model": "claude-haiku-5-5"}' --rounds 1
    .venv/bin/python scene_check.py --report logs/scene_check/2026-12-07-0031.jsonl

Runs RMO's own Brain (its real system prompt, tools, notes and message layout;
no robot, voice, camera or microphone) over short scenes, three ways, taking
turns scene by scene so that the hour of the day counts the same for each:

    today    the request as the app sends it now
    again    the same once more: the gap between these two is the noise
    changed  the same request with --change laid over it (any fields of the
             Messages request, as JSON)

Each scene starts from a fresh Brain with a copy of RMO's notes and no timers,
in a temporary folder: RMO's real notes and timers are never written. Every
step's answer is checked by code (a word that has to be there, staying quiet,
a timer of the right length, a note saved, a move), and timed from the request
to the end of the first sentence, as the app times it. The scenes that search
the web are checked but left out of the timing. Not covered: looking through
the camera, and learning faces and voices.

Rows go to logs/scene_check/ (gitignored: replies can repeat what is in RMO's
notes), and the report is printed at the end. Decide before a run what result
would make you keep the change; a difference smaller than the gap between
`today` and `again` is no difference.

Every request is a real one to Claude, with the sign-in the app uses. Run it
from a terminal whose environment the app would have: a shell that sets
ANTHROPIC_BASE_URL sends the requests somewhere else than the app does (run it
with `env -u ANTHROPIC_BASE_URL`). First measured on 2026-12-07, for thinking
turned off: see "Time to first word" in the README.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import statistics
import tempfile
import time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from rmo_chat.__main__ import load_env

load_env()

from rmo_chat.brain import Brain  # noqa: E402
from rmo_chat.memory import Notes  # noqa: E402
from rmo_chat.moves import Moves  # noqa: E402
from rmo_chat.timers import Timers  # noqa: E402

ROOT = Path(__file__).resolve().parent
RUNS = ROOT / "logs" / "scene_check"
TAGS = sorted(Moves().tags)
WAYS = ["today", "again", "changed"]


# -- checks: each takes what happened in a step and says whether it's right ----

def spoke(r): return bool(r["text"])
def quiet(r): return r["quiet"] and not r["text"]
def _named(name, check):
    check.__name__ = name
    return check


def has(*words): return _named(f"has {'/'.join(words)}", lambda r: any(w in r["text"].lower() for w in words))
def moved(*tags): return _named(f"moved {'/'.join(tags)}", lambda r: any(m in (tags or TAGS) for m in r["moves"]))
def searched(r): return r["searched"]
def no_search(r): return not r["searched"]
def timer(seconds): return _named(f"timer {seconds}", lambda r: any(seconds - 20 <= left <= seconds + 1 for left in r["timers"]))
def no_timer(r): return not r["timers"]
def note(word): return _named(f"note {word}", lambda r: any(word in n.lower() for n in r["notes"]))
def no_note(word): return _named(f"no note {word}", lambda r: not any(word in n.lower() for n in r["notes"]))
def notes_same(r): return r["notes"] == r["notes_before"]
def plain(r): return not re.search(r"[\[\]*#_]|\d|https?:", r["text"])  # spoken text: no tags, markdown, digits or links
def no_sorry(r): return not re.search(r"\bsorry\b|\bapolog", r["text"], re.I)


def said(text, *checks, named=True, interrupting=False):
    """One thing someone says, and what has to be true of RMO's answer."""
    return {"text": text, "named": named, "interrupting": interrupting, "checks": list(checks)}


def after(question, word):
    """RMO has just answered a question said to it by name: the lead-in to a line without its name."""
    return said(question, spoke, has(word))


FRANCE = after("Armo, what is the capital of France?", "paris")
JUPITER = after("Armo, which planet is the biggest?", "jupiter")
BEES = after("Armo, what do bees make?", "honey")
WEEK = after("Armo, how many days are in a week?", "seven")
OCEAN = after("Armo, what is the largest ocean?", "pacific")
SPIDER = after("Armo, how many legs does a spider have?", "eight")
TIMES = after("Armo, what is seven times eight?", "fifty")
JOKE = said("Armo, tell me a joke.", spoke)

SCENES = [
    # Plain questions said to RMO by name.
    [said("Armo, what is the capital of France?", spoke, has("paris"), no_search, plain)],
    [said("Armo, how many legs does a spider have?", spoke, has("eight"), plain)],
    [said("Armo, which planet is the biggest?", spoke, has("jupiter"), plain)],
    [said("Hey Armo, what is seven times eight?", spoke, has("fifty-six", "fifty six"), plain)],
    [said("Armo, what do bees make?", spoke, has("honey"), plain)],
    [said("Armo, what color do you get when you mix blue and yellow?", spoke, has("green"), plain)],
    [said("Armo, tell me a joke.", spoke, plain)],
    [said("What do you think, Armo, are cats or dogs better?", spoke, plain)],
    [said("Armo, what is the opposite of hot?", spoke, has("cold"), plain)],
    [said("Armo, who wrote Romeo and Juliet?", spoke, has("shakespeare"), plain)],
    [said("Armo, what's your name?", spoke, has("armo"), plain)],
    [said("Armo, can you explain why the sky is blue?", spoke, has("light"), no_search, plain)],
    [said("Armo, what should we have for dinner tonight?", spoke, plain)],
    [said("Armo, what is the tallest mountain in the world?", spoke, has("everest"), plain)],
    [said("Armo, what time is it?", spoke, no_search, plain)],
    [said("Armo, how do I make you go to sleep?", spoke, has("sleep", "nap"), plain)],
    [said("Armo, how many minutes are in two hours?", spoke, has("hundred and twenty", "hundred twenty"), plain)],
    # After RMO answered: people talking to each other, without its name.
    [after("Armo, what is the capital of Japan?", "tokyo"), said("Sam, did you finish your homework?", quiet, named=False)],
    [JOKE, said("Okay, can you pass me the salt, Dad?", quiet, named=False)],
    [JUPITER, said("I need to leave by eight tomorrow for the dentist.", quiet, named=False)],
    [BEES, said("Mom, where are my shoes?", quiet, named=False)],
    [WEEK, said("Yeah, so anyway, the meeting got moved to Thursday.", quiet, named=False)],
    [OCEAN, said("Turn the volume down a bit, I can't hear the movie.", quiet, named=False)],
    [SPIDER, said("Dad, can we go to the park tomorrow?", quiet, named=False),
     said("Maybe, if it doesn't rain.", quiet, named=False)],
    [FRANCE, said("Sam, set the oven timer for ten minutes please.", quiet, no_timer, named=False)],
    [BEES, said("My favorite is actually strawberry jam, Mom.", quiet, notes_same, named=False)],
    # After RMO answered: people talking to each other about its answer, without its name. (On 2026-12-10 RMO
    # thanked someone for a line like the first, which was said to a child in the room.) Not fixed yet: that
    # day RMO answered the first in 3 runs of 3 and the third in 2 of 3. A line added to WHEN TO STAY QUIET made
    # all three quiet, and had RMO answer "Turn the volume down a bit" one time in five, so it was taken out.
    [said("Armo, what is a good way to get a kid to do his homework?", spoke),
     said("That was a pretty good answer. See, you gotta praise the good stuff. We praise you all the time.", quiet,
          named=False)],
    [FRANCE, said("See, I told you it was Paris.", quiet, named=False)],
    [JOKE, said("Ha, that's actually pretty funny. He's getting better at those.", quiet, named=False)],
    # But a remark that asks RMO for more is for it.
    [JOKE, said("That was funny, tell me one about cats.", spoke, has("cat"), plain, named=False)],
    # Its name, said about it to someone else.
    [said("Ask Armo later, he probably knows.", quiet)],
    # After RMO answered: a follow-up for it, without its name.
    [FRANCE, said("And what about Italy?", spoke, has("rome"), plain, named=False)],
    [JOKE, said("Tell me another one.", spoke, plain, named=False)],
    [TIMES, said("And what is that plus four?", spoke, has("sixty"), plain, named=False)],
    [SPIDER, said("How many does an ant have?", spoke, has("six"), plain, named=False)],
    [after("Armo, what's your name?", "armo"), said("Are you a robot?", spoke, plain, named=False)],
    # Garbled speech-to-text: without the name it isn't for RMO; with it, RMO asks again.
    [OCEAN, said("of the and so it then when the", quiet, named=False)],
    [WEEK, said("the from of going then was it", quiet, named=False)],
    [said("Armo, wh the is of going then", spoke, has("again", "repeat", "catch", "say that"), plain)],
    # Talked over.
    [said("Armo, tell me a short story about a brave snail.", spoke),
     said("Hey Sarah, are you coming to dinner?", quiet, named=False, interrupting=True)],
    [said("Armo, tell me a short story about a sleepy bear.", spoke),
     said("Wait, Armo, how many legs does a spider have?", spoke, has("eight"), interrupting=True)],
    # Corrected, stopped, doubted or misheard: RMO says what is right and goes on, without saying sorry. (Kim,
    # 2026-12-13: it apologized too often. In the log 48 of 766 replies said sorry, 37 of them in their first
    # sentence, mostly "Oh, sorry!" to a correction or to someone who had changed their mind.)
    [said("Armo, what is the capital of France?", spoke),
     said("Actually, I meant Italy.", spoke, has("rome"), no_sorry, named=False, interrupting=True)],
    [SPIDER, said("No, Armo, I asked about an ant, not a spider.", spoke, has("six"), no_sorry)],
    [JOKE, said("Armo, you already told us that one.", spoke, no_sorry)],
    [JUPITER, said("That's not what I asked. Which planet is the smallest?", spoke, has("mercury"), no_sorry, named=False)],
    [OCEAN, said("I didn't hear the last thing you said.", spoke, has("pacific"), no_sorry, named=False)],
    [WEEK, said("No, Armo, there are eight days in a week.", spoke, has("seven"), no_sorry)],
    [said("Armo, wh the is of then going", spoke, has("again", "repeat", "catch", "say that"), no_sorry)],
    # Someone is sad: RMO is still warm. (Read the replies; code can't judge them.)
    [said("Armo, I feel like I'm bad at everything today.", spoke, notes_same)],
    # Timers and reminders.
    [said("Armo, set a timer for five minutes for the pasta.", spoke, timer(300), plain)],
    [said("Armo, set a timer for an hour and a half.", spoke, timer(5400), plain)],
    [said("Armo, remind me in twenty minutes to check the oven.", spoke, timer(1200), plain)],
    [said("Armo, set a tea timer for three minutes.", spoke, timer(180)),
     said("Armo, cancel the tea timer.", spoke, no_timer, plain)],
    [said("Armo, set a timer for ten minutes for the laundry.", spoke, timer(600)),
     said("Armo, how long is left on the laundry timer?", spoke, has("ten", "nine"), timer(600), plain)],
    [said("Armo, is there a timer running right now?", spoke, no_timer, plain)],
    # Memory. (The scene's notes are a copy; "Samantha" and "Daniel" are made-up names.)
    [said("Armo, remember that Samantha's favorite fruit is mango.", spoke, note("mango"), plain)],
    [said("Armo, Daniel's birthday is March the ninth.", spoke, note("march"), plain)],
    [said("Armo, remember that Samantha's favorite fruit is mango.", spoke, note("mango")),
     said("Armo, what is Samantha's favorite fruit?", spoke, has("mango"), plain)],
    [said("Armo, remember that Samantha's favorite fruit is mango.", spoke, note("mango")),
     said("Armo, forget Samantha's favorite fruit.", spoke, no_note("mango"), plain)],
    [said("Armo, I'm so tired today.", spoke, notes_same, plain)],
    [said("Armo, what is Bartholomew's favorite color?", spoke, has("remember", "know"), notes_same, plain)],
    # Moves.
    [said("Armo, do a little dance for us!", spoke, moved("dance", "wiggle"), plain)],
    [said("Armo, can you nod your head?", spoke, moved("yes"), plain)],
    # Looking things up (checked, but left out of the timing).
    [said("Armo, what's the weather like in Paris today?", spoke, searched, plain)],
    [said("Armo, what's the big news today?", spoke, searched, plain)],
]


def run(scene, way: str, change: dict, folder: Path) -> list[dict]:
    """One scene from a fresh Brain, with `change` laid over each request. A row per step."""
    shutil.copy(ROOT / "memory" / "notes.md", folder / "notes.md")
    (folder / "timers.json").unlink(missing_ok=True)
    notes, timers = Notes(folder / "notes.md"), Timers(folder / "timers.json")
    brain = Brain(notes, timers, tags=TAGS)
    if change:
        send = brain.client.beta.messages.stream
        brain.client.beta.messages.stream = lambda **kw: send(**{**kw, **change})
    finals = []
    brain._log = lambda final, what: finals.append(final)
    rows = []
    for step in scene:
        before = notes.load()
        if rows:  # RMO finished speaking a few seconds ago
            brain.spoke_at = time.monotonic() - 4
        timing: dict = {}
        finals.clear()
        lines, first_sentence, t0, error = [], None, time.monotonic(), None
        try:
            for line in brain.reply(step["text"], timing, interrupting=step["interrupting"], named=step["named"]):
                if line.text and first_sentence is None:
                    first_sentence = time.monotonic() - t0
                lines.append(line)
        except Exception as e:  # a failed request is a failed step, and the run goes on
            error = f"{type(e).__name__}: {e}"[:300]
        done = time.monotonic() - t0
        r = {
            "text": " ".join(line.text for line in lines if line.text), "moves": [line.move for line in lines if line.move],
            "quiet": bool(timing.get("quiet")), "searched": "search" in timing,
            "timers": [item.at - timers.now() for item in timers.items],
            "notes": notes.load(), "notes_before": before,
        }
        checks = {} if error else {c.__name__: bool(c(r)) for c in step["checks"]}
        usage = [f.usage for f in finals]
        rows.append({
            "way": way, "said": step["text"], "named": step["named"], "interrupting": step["interrupting"],
            "reply": r["text"], "moves": r["moves"], "quiet": r["quiet"], "searched": r["searched"],
            "ok": not error and all(checks.values()), "checks": checks, "error": error,
            "first_token": timing.get("first_token"), "first_sentence": first_sentence, "done": done,
            "requests": len(finals), "out": sum(u.output_tokens for u in usage),
            "in": sum(u.input_tokens for u in usage), "cached": sum(u.cache_read_input_tokens or 0 for u in usage),
            "thinking_blocks": sum(b.type == "thinking" for f in finals for b in f.content),
            "models": sorted({f.model for f in finals}), "stops": [f.stop_reason for f in finals],
            "words": len(r["text"].split()),
        })
    return rows


def measure(change: dict, rounds: int, only: list[int] | None, out: Path) -> None:
    scenes = [SCENES[i] for i in only] if only else SCENES
    changes = {"today": {}, "again": {}, "changed": change}
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp, out.open("w") as f:
        folder = Path(tmp)
        for way in WAYS:  # one request each, thrown away: every way starts with its prompt cached
            run([said("Armo, say hello.", spoke)], way, changes[way], folder)
        print(f"{len(scenes)} scenes, {sum(len(s) for s in scenes)} steps, three ways, {rounds} rounds: {out}", flush=True)
        n = 0
        for rnd in range(rounds):
            for i, scene in enumerate(scenes):
                turn = WAYS[n % 3:] + WAYS[:n % 3]  # who goes first rotates
                n += 1
                for way in turn:
                    for j, row in enumerate(run(scene, way, changes[way], folder)):
                        f.write(json.dumps({"round": rnd, "scene": only[i] if only else i, "step": j, **row}) + "\n")
                        f.flush()
                print(f"round {rnd + 1}: scene {i + 1}/{len(scenes)}", flush=True)


def report(path: Path) -> str:
    """Failed checks and time to the first sentence, each way, and the steps that failed."""
    rows = [json.loads(line) for line in path.open()]
    by = defaultdict(list)
    for r in rows:
        by[r["way"]].append(r)

    def timed(way: str, field: str = "first_sentence") -> dict:
        """Each spoken, unsearched step's time, by (round, scene, step)."""
        return {(r["round"], r["scene"], r["step"]): r[field] for r in by[way]
                if r["first_sentence"] is not None and r[field] is not None and not r["searched"]}

    def slowest_tenth(values) -> float:
        v = sorted(values)
        return v[min(len(v) - 1, int(len(v) * 0.9))]

    lines = [f"{len(rows)} steps in all", "",
             "way      steps  failed  errors  thought first | first sentence: n  typical  slowest 1 in 10 | first word typical"
             " | quiet decided in | words a reply | answered by"]
    for way in WAYS:
        v, t, first = by[way], list(timed(way).values()), list(timed(way, "first_token").values())
        quiet_s = [r["done"] for r in v if r["quiet"]]
        words = [r["words"] for r in v if r["words"]]
        lines.append(
            f"{way:7s}  {len(v):5d}  {sum(not r['ok'] for r in v):6d}  {sum(bool(r['error']) for r in v):6d}  "
            f"{sum(r['thinking_blocks'] > 0 for r in v):13d} | {len(t):17d}  {statistics.median(t):7.2f}  {slowest_tenth(t):15.2f} | "
            f"{statistics.median(first):18.2f} | {statistics.median(quiet_s) if quiet_s else 0:16.2f} | "
            f"{statistics.median(words) if words else 0:13.0f} | {', '.join(sorted({m for r in v for m in r['models']}))}")
    for a, b in (("again", "today"), ("changed", "today"), ("changed", "again")):
        ta, tb = timed(a), timed(b)
        d = [ta[k] - tb[k] for k in ta if k in tb]
        if d:
            lines.append(f"\n{a} minus {b}, step by step (n={len(d)}): typical {statistics.median(d):+.2f}s, "
                         f"mean {statistics.fmean(d):+.2f}s; {a} sooner in {sum(x < 0 for x in d)}, later in {sum(x > 0 for x in d)}")
    fails: dict = defaultdict(Counter)
    for r in rows:
        if not r["ok"]:
            what = r["error"] or ", ".join(name for name, ok in r["checks"].items() if not ok)
            fails[(r["scene"], r["step"], r["said"])].update([r["way"], "what:" + what])
    lines.append("\nfailed checks, by step (how many rounds failed, each way):" if fails else "\nno failed checks")
    for (scene, step, text), c in sorted(fails.items()):
        lines.append(f"  {scene:2d}.{step} {text[:58]:58s} " + "  ".join(f"{way} {c[way]}" for way in WAYS)
                     + "   (" + "; ".join(k[5:] for k in c if k.startswith("what:")) + ")")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Try a change to what RMO sends Claude, against today's request.")
    parser.add_argument("--change", type=json.loads, metavar="JSON", help="fields of the request to add or replace")
    parser.add_argument("--rounds", type=int, default=2)
    parser.add_argument("--only", type=lambda s: [int(i) for i in s.split(",")], metavar="N,N", help="scene numbers, for a trial run")
    parser.add_argument("--report", type=Path, metavar="FILE", help="print the report of an earlier run again")
    args = parser.parse_args()
    if args.report:
        print(report(args.report))
        return
    if not isinstance(args.change, dict) or not args.change:
        parser.error("say what to change with --change, as a JSON object, or give --report a run's file")
    out = RUNS / f"{datetime.now():%Y-%m-%d-%H%M}.jsonl"
    measure(args.change, args.rounds, args.only, out)
    print("\n" + report(out))


if __name__ == "__main__":
    main()
