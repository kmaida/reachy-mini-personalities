"""Paired synthetic replication. Dry unless --live. Resume only in this run's cache."""
import argparse
import hashlib
import json
import random
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from unittest.mock import patch

import participation_check as p
from rmo_chat import diary

HERE = Path(__file__).resolve().parent
CACHE = HERE / "logs/participation/writer_retest_01"
# Pin both earlier prompts independently of the current production wording.
PROMPTS = json.loads((HERE / "participation_retest_results.json").read_text())["prompts"]
SOURCE = (HERE / "participation_results.json").read_bytes()
SHA = hashlib.sha256(SOURCE).hexdigest()
assert SHA == "83cd208041b3763fbce72116ca9b9393b118bcaedd73a8998090d536a9672c55"
SEEDS = {r["id"]: r["talk"] for r in json.loads(SOURCE)["rows"] if r["id"].endswith("-pick")}

AGREE = [("Dana", "What could we make?", "Shall we make a three-line poem together?"),
         ("Dana", "Yes, let's do that!", "You can go first.")]
START = AGREE + [("Dana", "Clouds cross the hill.", "Rain taps the roof. Your last line?")]
EXTRA = {"agreed": AGREE, "started": START,
         "interrupted": START + [("Dana", "The bus is here! Let's stop here.", "Bye, Dana!")],
         "finished": START + [("Sol", "Sun fills the yard.", "That's all three lines! Thanks, Sol.")]}


def transcript(order, arm):
    if order != "extra":
        return p.transcript(order, arm)
    return [dict(at=t["at"], user=f"{u} [In {who}'s voice.]", reply=r)
            for t, (who, u, r) in zip(p.transcript("PD", "both"), EXTRA[arm])]


def schedule():
    phases = [[], []]
    for order in p.ORDERS:
        for arm in ("both", *order):
            phases[1].append(("shared", order, arm, "omitted"))
            for version in PROMPTS:
                for task in ("writer", "echo", "memory", "actual", "kept"):
                    phases[int(task not in ("writer", "echo"))].append((version, order, arm, task))
    for arm in EXTRA:
        for version in PROMPTS:
            phases[0].append((version, "extra", arm, "writer"))
    rng = random.Random(712)
    for phase in phases:
        rng.shuffle(phase)
    return phases


def run(job):
    version, order, arm, task = job
    read, reserve = p.read, p.reserve

    def inputs(root, label):
        if label.endswith("-pick"):
            return {"talk": SEEDS[label]}
        return read(root, label)

    talk = transcript(order, arm) if task == "writer" else None
    with (patch.object(p, "ROOT", CACHE / version), patch.object(p, "read", inputs),
          patch.object(p, "reserve", lambda root, label: reserve(CACHE, version + "/" + label)),
          patch.object(p, "transcript", return_value=talk),
          patch.object(diary, "WRITER", PROMPTS.get(version, diary.WRITER))):
        try:
            p.run((order, arm, task))
        except Exception as exc:
            with (CACHE / "errors.txt").open("a") as f:
                print("/".join(job), type(exc).__name__, getattr(exc, "status_code", ""), file=f)
            raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    phases = schedule()
    jobs = sum(phases, [])
    print(len(jobs), "planned, 150 global attempt limit", flush=True)
    if not args.live:
        return
    for version in (*PROMPTS, "shared"):
        (CACHE / version).mkdir(exist_ok=True, parents=True)
    run(phases[0][0])
    with ProcessPoolExecutor(4) as pool:
        for phase in phases:
            list(pool.map(run, phase))
    rows = [dict(version=v, **p.read(CACHE / v, "-".join(j))) for v, *j in sorted(jobs)]
    attempts = [f.read_text() for f in sorted(CACHE.glob("call-*"))]
    errors = CACHE / "errors.txt"
    data = dict(source_sha256=SHA, prompts=PROMPTS, attempts=attempts, rows=rows,
                errors=errors.read_text().splitlines() if errors.exists() else [])
    (CACHE / "results.json").write_text(json.dumps(data, indent=1, ensure_ascii=False))
    print(len(attempts), "attempts")


if __name__ == "__main__":
    main()
