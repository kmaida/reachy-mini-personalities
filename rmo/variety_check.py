"""Replay synthetic reflection mornings. Only --live sends charged model requests.

Primary outcome: kept thoughts without a wondering, per opportunity. Count literal
wording separately from semantic review, abstentions, rejects and source errors.
Six paired variants on frozen mornings, then optional chronological replays.
"""

import argparse
import json
import random
import re
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import anthropic

import reflection as rf
from life_check import HOUSE, ROOT, START

SOURCE = Path(__file__).with_name("variety_inputs.json")
OUT = ROOT.parent / "variety"
CUE = "It can be something you are curious about, something you would like to do, or something you have not finished thinking about. "
OPEN = "Is anything from those days still on your mind, for yourself?"
NOTE = "Leave yourself a private note from these days only if something feels worth keeping."
ARMS = ("original", "repeat", "neutral", "hidden", "both", "note")
ALL = (*ARMS, "note_carried", "note_no_drop")
WONDER = re.compile(r"\bwonder(?:s|ing|ed)?\b", re.IGNORECASE)


def change(prompt, arm):
    if arm not in ALL or prompt.count(CUE) != 1 or prompt.count(OPEN) != 1:
        raise ValueError("Check the trial against the current prompt")
    if arm == "note_no_drop":
        return change(prompt, "note_carried").split("\n\nBefore the answer")[0]
    if arm in ("neutral", "both", "note", "note_carried"):
        prompt = prompt.replace(CUE, "")
    if arm in ("hidden", "both", "note"):
        # No prior text or invitation to drop. Storage still checks duplicates.
        head, tail = prompt.split(OPEN)
        prompt = head.rsplit("\n\n", 2)[0] + "\n\n" + OPEN + tail.split("\n\nBefore the answer")[0]
    if arm in ("note", "note_carried"):
        prompt = prompt.replace(OPEN, NOTE)
    return prompt


def run_trial(row, arm, store, client):
    n = row["n"]
    today = START + timedelta(days=n - 1)
    entries = {date.fromisoformat(d): v for d, v in row["after"]["diary"].items()}
    prior = store.live(today + timedelta(days=1), entries)

    def send(**kw):
        msg = kw["messages"][0]
        msg["content"] = change(msg["content"], arm)
        return client.beta.messages.create(**kw)

    proxy = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=send)))
    result = rf.reflect(today, lambda: entries, row["after"]["about"], store, proxy, row["model"], HOUSE)
    return dict(n=n, arm=arm, prior=[t.text for t in prior], **vars(result))


def paired(job):
    row, arm = job
    with tempfile.TemporaryDirectory() as tmp, anthropic.Anthropic() as client:
        store = rf.Thoughts(Path(tmp) / "thoughts.json")
        if "previous" in row:
            store.path.write_text(json.dumps(row["previous"]))
        return run_trial(row, arm, store, client)


def series(job):
    days, arm = job
    with tempfile.TemporaryDirectory() as tmp, anthropic.Anthropic() as client:
        store = rf.Thoughts(Path(tmp) / "thoughts.json")
        return [run_trial(row, arm, store, client) for row in days if (row["n"] - 1) % rf.EVERY == 0]


def report(rows):
    for arm in ALL:
        trials = [r for r in rows if r["arm"] == arm]
        if not trials:
            continue
        kept = [r for r in trials if r["kind"] == "kept"]
        print(
            arm,
            Counter(r["kind"] for r in trials),
            "wonder",
            sum(bool(WONDER.search(r["text"])) for r in kept),
        )
        for r in kept:
            if not WONDER.search(r["text"]):
                print(r["n"], r["text"])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--live", action="store_true")
    p.add_argument("--report", type=Path)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--series", nargs="+", choices=ALL)
    mode.add_argument("--paired", nargs="+", choices=ALL)
    p.add_argument("--baseline", action="store_true", help="use regular RMO's diary for the series")
    args = p.parse_args()
    if args.report:
        return report([json.loads(s) for s in args.report.read_text().splitlines()])
    if args.baseline and not args.series:
        p.error("paired trials require reflection snapshots")
    days = json.loads(SOURCE.read_text())["baseline" if args.baseline else "reflection"]
    if args.series:
        jobs = [(days, arm) for arm in args.series]
    else:
        jobs = [(r, arm) for r in days for arm in (args.paired or ARMS)]
        random.Random(604).shuffle(jobs)
    print("Up to", len(jobs) * (20 if args.series else 1), "requests", flush=True)
    if not args.live:
        return
    out = OUT / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    out.mkdir(parents=True)
    print(out, flush=True)
    (out / "config.json").write_text(json.dumps(vars(args)))
    rows = []
    with (out / "rows.jsonl").open("w") as f, ThreadPoolExecutor(4) as pool:
        for result in pool.map(series if args.series else paired, jobs):
            for r in result if args.series else [result]:
                print(json.dumps(r), file=f, flush=True)
                rows.append(r)
    report(rows)


if __name__ == "__main__":
    main()
