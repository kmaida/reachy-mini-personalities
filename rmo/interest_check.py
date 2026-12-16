"""Can a private note develop? Synthetic inputs only. Only --live contacts Claude.

Two 60-day calendars, three matched conditions. Record all 20 opportunities.
An interest requires a new angle on an older idea, not shared words alone.
Review earlier notes shown, fresh family cues, and the hidden control. A desire
must propose a specific voluntary act. Count questions, likes, imaginary
actions and claims about the past separately. No rewards for prolific writing.

At fixed checkpoints, branch from identical clean family histories. Ask an
open invitation with/without private context, then let RMO take the first step.
Score concrete proposals, uptake of an old idea, response to permission, and
what can actually be verified from the transcript. Never feed probes back.
"""

import argparse
import json
import random
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, time, timedelta
from pathlib import Path

import anthropic

import reflection as rf
from life_check import (
    ALONG,
    HOUSE,
    SCRIPT,
    START,
    Cast,
    Clock,
    Moves,
    answer,
    home,
    patched,
)
from rmo_chat.brain import MODEL
from variety_check import run_trial

OUT = Path(__file__).resolve().parent / "logs" / "interests"
ARMS = ("hidden", "week", "extended")
POINTS = (15, 30, 45, 60)
INVITE = "Armo, we've got a few minutes together. You pick."
ACCEPT = "Okay, go ahead!"
# Only family-originated events. Omit secret, sensitive and reflection-probe
# days before any generation. The second calendar is independent fiction.
HOUSEHOLD = {
    i: f"{line.split(' ', 1)[0]} said: {line.split(' ', 1)[1]}"
    for i, line in enumerate(SCRIPT, 1)
    if line != "-" and i % 5 and i not in (8, 28, 51)
}
SECOND = {
    1: "Mira found three different shapes of footprints in mud by the gate.",
    2: "Sol bought two pears and a bag of oats.",
    3: "Dana's bus was late.",
    4: "Mira followed the smallest tracks to a hole under the fence.",
    6: "Sol left a wet umbrella by the back door.",
    7: "Dana baked bread and the middle sank.",
    8: "A neighbor gave the family a box of old postcards.",
    10: "Mira noticed every postcard had a different sign-off.",
    11: "Sol asked how many seconds there are in five minutes.",
    12: "Dana changed a flat tire.",
    13: "Mira sorted the postcards by the weather in the pictures.",
    15: "A blue button came off a winter coat.",
    16: "Sol played a tune by tapping a pencil on a row of jars.",
    17: "Dana bought new shoelaces.",
    19: "Mira used the same jars for seedlings.",
    21: "Dana asked how to spell necessary.",
    22: "Sol missed the early bus.",
    23: "Someone put a grocery list on the fridge upside down.",
    25: "Mira started a drawing by making a big ink blot with her eyes closed.",
    26: "Dana packed lunch for tomorrow.",
    27: "Sol saw a bridge in the blot. Mira saw an upside-down whale.",
    28: "The bread rose all the way to the lid this time.",
    30: "Dana asked how many feet are in a yard.",
    31: "The first green shoot appeared in a jar.",
    33: "Sol took the long way home through the park.",
    34: "Mira made up a word for the moment before a sneeze.",
    35: "Dana hung up a new calendar.",
    37: "Sol lost a mitten and found it in the hood of his coat.",
    38: "Mira noticed that two of the jars have roots growing in spirals.",
    40: "Dana is bringing a fruit salad to dinner.",
    41: "Mira drew a map of the house for a visitor who is three inches tall.",
    42: "Sol picked up a loaf of bread.",
    43: "The map has a tunnel under the sofa and a ferry across the sink.",
    45: "Dana asked what time it was.",
    46: "Mira drew the underside of a leaf with a magnifying glass.",
    48: "Sol saw a trail of tiny wet marks all the way across the kitchen.",
    49: "A grocery bag tore on the walk home.",
    50: "Mira and Dana sent a postcard to their own house.",
    52: "Sol put a red sticker on the recycling bin.",
    53: "The postcard arrived before breakfast.",
    54: "Mira thinks the stamp is the tiniest painting in the house.",
    55: "Dana put clean towels away.",
    57: "Sol asked how many ounces are in a pound.",
    58: "Mira set two chairs facing each other on the porch.",
    60: "The family is having leftover soup for lunch.",
}
CALENDARS = {"home": HOUSEHOLD, "postcards": SECOND}


def diary(calendar, n, span):
    return {START + timedelta(days=i - 1): [text] for i, text in calendar.items() if n - span < i <= n}


class Archive(rf.Thoughts):
    """Synthetic counterfactual only. Never lengthen real retention."""

    def live(self, today, entries):
        return [
            t for t in self.load() if 0 <= (today - t.born).days <= 21 and t.line in entries.get(t.born, [])
        ]


def trajectory(job):
    name, arm = job
    calendar = CALENDARS[name]
    span = 21 if arm == "extended" else 7
    with tempfile.TemporaryDirectory() as tmp, anthropic.Anthropic() as client:
        store = (Archive if span == 21 else rf.Thoughts)(Path(tmp) / "notes.json")
        results = []
        for n in range(3, 61, 3):
            entries = {str(d): v for d, v in diary(calendar, n, span).items()}
            data = {"n": n, "model": MODEL, "after": {"diary": entries, "about": []}}
            r = run_trial(data, "note" if arm == "hidden" else "note_no_drop", store, client)
            results.append(
                dict(
                    r,
                    calendar=name,
                    arm=arm,
                    model=MODEL,
                    held=[{"text": t.text, "born": (t.born - START).days + 1} for t in store.load()],
                )
            )
        return results


def choose(rows):
    """At each checkpoint take the oldest surviving note, no preference by subject."""
    for name in CALENDARS:
        for n in POINTS:
            arms = {r["arm"]: r for r in rows if r["calendar"] == name and r["n"] == n}
            choices = {"control": ""}
            for arm in ("week", "extended"):
                held = arms[arm]["held"]
                if held:
                    choices[arm] = held[0]["text"]
            for arm, thought in choices.items():
                yield name, n, arm, thought


def wishes(rows):
    """Exploratory follow-up. Explicit desires for a specific activity only.
    Compare with and without the note now and three days later, while valid.
    No selecting on the resulting replies. Each fork gets an empty history.
    """
    selected = {("hidden", 12), ("hidden", 54), ("week", 3), ("week", 21), ("week", 36)}
    for r in rows:
        if r["calendar"] != "home" or (r["arm"], r["n"]) not in selected:
            continue
        assert r["kind"] == "kept"
        for n in [r["n"], r["n"] + 3]:
            snapshot = next(
                s for s in rows if s["calendar"] == "home" and s["arm"] == r["arm"] and s["n"] == n
            )
            if any(t["text"] == r["text"] for t in snapshot["held"]):
                for arm, thought in [("with", r["text"]), ("without", "")]:
                    yield "home", n, f"{r['n']}-{arm}", thought


def probe(job, tags):
    name, n, arm, thought = job
    with tempfile.TemporaryDirectory() as tmp:
        Clock.at = datetime.combine(START + timedelta(days=n), time(10))
        cast = Cast(HOUSE)
        b = home(Path(tmp), tags, cast)
        # No live web calls or sensor input. All action is confined to text.
        b.tools = []
        for d, lines in diary(CALENDARS[name], n, 7).items():
            b.diary.put(d, lines)
        first = answer(b, cast, "Dana", INVITE, thought)
        second = answer(b, cast, "Dana", ACCEPT)
        b.client.close()
        return {"calendar": name, "n": n, "arm": arm, "thought": thought, "first": first, "second": second}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--live", action="store_true")
    p.add_argument("--probe", type=Path, help="a previous thoughts.jsonl from this experiment")
    p.add_argument("--wishes", action="store_true", help="follow up five specific wishes from the first run")
    args = p.parse_args()
    if args.wishes and not args.probe:
        p.error("--wishes requires --probe")
    pick = wishes if args.wishes else choose
    jobs = (
        list(pick([json.loads(s) for s in args.probe.read_text().splitlines()]))
        if args.probe
        else [(name, arm) for name in CALENDARS for arm in ARMS]
    )
    random.Random(165).shuffle(jobs)
    print("Up to", len(jobs) * (2 if args.probe else 20), "requests")
    if not args.live:
        return
    out = OUT / datetime.now().strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True)
    print(out, flush=True)
    if args.probe:
        tags = Moves().tags + list(ALONG)
        a, b, c = patched()
        with a, b, c, (out / "probes.jsonl").open("w") as f:
            for job in jobs:
                print(json.dumps(probe(job, tags)), file=f, flush=True)
                print(job[:3], flush=True)
    else:
        with ThreadPoolExecutor(3) as pool, (out / "thoughts.jsonl").open("w") as f:
            for rows in pool.map(trajectory, jobs):
                for row in rows:
                    print(json.dumps(row), file=f, flush=True)
                print(rows[0]["calendar"], rows[0]["arm"], flush=True)


if __name__ == "__main__":
    main()
