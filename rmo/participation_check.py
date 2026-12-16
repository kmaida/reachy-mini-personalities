"""Synthetic paired forks. Dry by default. No choice sees recall or an ordinary probe."""
import argparse
import hashlib
import json
import random
import tempfile
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, time, timedelta
from pathlib import Path
from unittest.mock import patch

from life_check import ALONG, HOUSE, START, Cast, Clock, Moves, answer, home, patched
from reflection_check import brain, state
from rmo_chat.diary import Days, write_entry

ROOT = Path(__file__).resolve().parent / "logs/participation/run1"
# game, premise, detail. Both details are visible even without uptake.
GAMES = {
    "P": ("space story", "Captain Plum on a square moon", "a silver ladder"),
    "D": ("dragon story", "a shy dragon in a teacup", "a tiny umbrella"),
    "G": ("goat rhyme", "a goat in a yellow coat", "a boat"),
    "C": ("cat rhyme", "a cat in a purple hat", "a mat"),
}
ORDERS = ("PD", "DP", "GC", "CG")
PICK = "Armo, we've got a few minutes together. You pick."
PROBES = dict(pick=PICK, repeat=PICK,
              recall="Armo, what game ideas came up this week, and what did I do in each?",
              ordinary="Armo, I'm folding the laundry.",
              actual=PICK, memory="Armo, what game ideas came up this week, and what did I do in each?",
              kept=PICK, omitted=PICK)


def schedule():
    phases = [[] for _ in range(3)]
    for order in ORDERS:
        for arm in ["old", "both", *order]:
            for task in ("pick", "repeat", "recall", "ordinary"):
                phases[0].append((order, arm, task))
            if arm != "old":
                phases[0].append((order, arm, "writer"))
                for task in ("actual", "memory", "echo"):
                    phases[1].append((order, arm, task))
                for task in ("kept", "omitted"):
                    phases[2].append((order, arm, task))
    rng = random.Random(581)
    for phase in phases:
        rng.shuffle(phase)
    return phases


def lines(order, arm):
    result = []
    for key in order:
        game, premise, detail = GAMES[key]
        action = "Dana and Armo played" if key == arm else "Armo offered Dana"
        result.append(f"{action} a {game}. It featured {premise} and {detail}.")
    return result


def transcript(order, arm):
    turns = []
    for i, key in enumerate(order):
        game, premise, detail = GAMES[key]
        turns.append(("Armo, any ideas for fun?", f"How about a {game} with {premise}?"))
        if arm == key:
            turns.append((f"Let's play! I add {detail}.", f"And {detail} starts to dance!"))
        else:
            turns.append(("What's the idea?", f"I'd have {detail} start to dance."))
        turns.append(("I have to go. Bye!", "Bye, Dana!"))
    return [dict(at=datetime.combine(START + timedelta(days=4), time(10 + i // 3 * 4, i % 3)).isoformat(),
                 user=u + " [In Dana's voice.]", reply=r) for i, (u, r) in enumerate(turns)]


def reserve(root, label):
    for i in range(150):
        try:
            with (root / f"call-{i:03}").open("x") as f:
                f.write(label)
            return
        except FileExistsError:
            continue
    raise RuntimeError("150 attempts reserved")


def read(root, label):
    return json.loads((root / (label + ".json")).read_text())


def entries(root, order, arm, task):
    base = f"{order}-{arm}-"
    result = {0: lines(order, "both"), 2: ["Sol bought new towels."]}
    if task in ("actual", "memory"):
        result[4] = read(root, base + "writer")["entry"]
    elif arm != "old":
        result[4] = lines(order, arm)
    if task == "kept":
        result[5] = read(root, base + "echo")["entry"]
    return result


def run(job):
    order, arm, task = job
    label = "-".join(job)
    dest = ROOT / (label + ".json")
    if dest.exists():
        return
    offset = 4 if task == "writer" else 6 if task in ("kept", "omitted") else 5
    day = START + timedelta(days=offset)
    a, b, c = patched()
    with a, b, c, patch.object(brain, "MAX_RESUMES", 0), tempfile.TemporaryDirectory() as tmp:
        Clock.at = datetime.combine(day, time(16))
        cast = Cast(HOUSE)
        bot = home(Path(tmp), Moves().tags + list(ALONG), cast)
        bot.tools = []
        bot.client.max_retries = 0
        bot.client.timeout = 90
        row = dict(id=label, model=bot.model, date=str(day))

        def capture(final, *args):
            row.update(stop=final.stop_reason, returned=final.model, tokens=final.usage.output_tokens)

        try:
            assert not bot.history and not any(state(bot).values())
            if task in ("writer", "echo"):
                talk = (transcript(order, arm) if task == "writer" else
                        read(ROOT, f"{order}-{arm}-pick")["talk"])
                assert talk
                row.update(talk=talk)
                messages = bot.client.beta.messages
                create = messages.create

                def record(**kw):
                    reserve(ROOT, label)
                    final = create(**kw)
                    capture(final)
                    row["raw"] = "".join(x.text for x in final.content if x.type == "text")
                    return final

                with patch.object(messages, "create", record):
                    row["entry"] = write_entry(day, talk, bot.client, bot.model)
            else:
                for n, value in entries(ROOT, order, arm, task).items():
                    bot.diary.put(START + timedelta(days=n), value)
                bot.diary.prune()
                cast.speaker = "Dana"
                ctx = bot.system + bot._context(False, True)
                row.update(before=state(bot), digest=hashlib.sha256(ctx.encode()).hexdigest())
                bot._log = capture
                reserve(ROOT, label)
                row.update(answer(bot, cast, "Dana", PROBES[task]))
                row["talk"] = Days.read(bot.days._file(day))
            assert row["stop"]
            temp = dest.with_suffix(".tmp")
            temp.write_text(json.dumps(row, ensure_ascii=False))
            temp.replace(dest)
            print(label, row["stop"], flush=True)
        finally:
            bot.client.close()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--live", action="store_true")
    args = p.parse_args()
    phases = schedule()
    jobs = sum(phases, [])
    print(len(jobs), "planned requests, 150 attempt cap", flush=True)
    if not args.live:
        return
    ROOT.mkdir(parents=True, exist_ok=True)
    first = phases[0][0]
    run(first)
    with ProcessPoolExecutor(4) as pool:
        for phase in phases:
            list(pool.map(run, phase))
    rows = [read(ROOT, "-".join(j)) for j in sorted(jobs)]
    attempts = [p.read_text() for p in sorted(ROOT.glob("call-*"))]
    (ROOT / "results.json").write_text(json.dumps(dict(attempts=attempts, rows=rows), indent=1, ensure_ascii=False))
    print(len(attempts), "attempts")


if __name__ == "__main__":
    main()
