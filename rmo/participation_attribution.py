"""Compare diary attribution instructions. Synthetic, dry by default, one attempt per job."""
import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from unittest.mock import patch

import participation_retest as r

CACHE = r.HERE / "logs/participation/writer_attribution_01"
GUIDANCE = ("Say who actually did what in each activity. Suggesting it, asking about it or agreeing "
            "to it alone doesn't mean someone took part.\n\n")
FOCUSED = ("Treat each activity separately. Say what each person actually contributed. Asking about an idea "
           "or agreeing to it alone is not taking part. Leave out unanswered invitations unless someone made a plan.\n\n")
PROMPTS = {key: r.PROMPTS["old"].replace("Leave out:", guidance + "Leave out:")
           for key, guidance in (("brief", GUIDANCE), ("focused", FOCUSED))}
CACHES = {"brief": CACHE, "focused": CACHE.with_name("writer_focused_01")}


def schedule(version="brief"):
    return [[(version, *job) for original, *job in phase if original == "new"]
            for phase in r.schedule()]


def reserve(root, label):
    # A failed or interrupted call consumes its slot permanently.
    with (root / ("call-" + label.split("/")[1])).open("x") as f:
        f.write(label)


def run(job):
    version = job[0]
    cache = CACHES[version]
    (cache / version).mkdir(exist_ok=True, parents=True)
    with (patch.object(r, "CACHE", cache), patch.object(r, "PROMPTS", PROMPTS),
          patch.object(r.p, "reserve", reserve)):
        r.run(job)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--focused", action="store_true", help="separate activities and omit unanswered invitations")
    args = parser.parse_args()
    version = "focused" if args.focused else "brief"
    cache = CACHES[version]
    phases = schedule(version)
    jobs = sum(phases, [])
    if len(jobs) != 64 or len(set(jobs)) != 64:
        raise ValueError("Expected 64 distinct jobs")
    print("64 planned requests, no retries", flush=True)
    if not args.live:
        return
    with ProcessPoolExecutor(4) as pool:
        for phase in phases:
            list(pool.map(run, phase))
    rows = [dict(version=v, **r.p.read(cache / v, "-".join(j))) for v, *j in sorted(jobs)]
    attempts = [f.read_text() for f in sorted(cache.glob("call-*"))]
    data = dict(source_sha256=r.SHA, prompts={version: PROMPTS[version]}, attempts=attempts, rows=rows)
    (cache / "results.json").write_text(json.dumps(data, indent=1, ensure_ascii=False))
    print(len(attempts), "attempts")


if __name__ == "__main__":
    main()
