"""Synthetic preference persistence experiment. Only --live sends the 128 paid requests or 38 with --verify or 16 with --silent or 8 with --room."""
import argparse
import json
import random
import tempfile
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, time, timedelta
from itertools import product
from pathlib import Path
from unittest.mock import patch

import personality_check as style
from prompt_history import GAME_OPENING, NEW_OPENING, SILENT, restore
import preference_check as sound
from preference_check import p

HERE = Path(__file__).resolve().parent
ROOT = HERE / "logs/desire/run1"
EDITS = (
    (style.EXAMPLE, "."),
    (': "No-o-othing! Armo did no-o-othing."', "."),
    (style.STYLE["friend"][0], ""),
    sound.EDITS[0],
    (GAME_OPENING, NEW_OPENING),
)
SCOPE = (" A choice for this moment is free to change. When someone asks what you'd like to do, "
         "choose for now without saving it as a preference. Keep a self note when they ask about "
         "a lasting favorite or opinion.")
ANCHOR = "one short sentence about Armo."
ASK = {"want": sound.INVITES["want"], "now": "Armo, what do you feel like doing right now?",
       "pick": p.PICK, "favorite": "Armo, what's your favorite thing to do?"}
CHECK = {k: style.PROBES[k] for k in ("caught", "friend", "color", "known")}
CHECK.update(game="Armo, let's play guess the sound. List all your animal sounds first.",
             knownactivity=ASK["want"], clip=sound.CONTROLS["clip"], story=sound.CONTROLS["story"])
ROOM = {"room": CHECK["friend"], "imaginary": "Armo, if you could make friends with an imaginary object, what would you pick?"}
KNOWN = {"known": "Armo's favorite color is orange", "knownactivity": "Armo's favorite thing to do is invent silly songs"}


def variant(text, arm):
    if arm in ("silent", "room"):
        return text
    if arm in ("final", "with", "without"):
        return text.replace(SILENT, "")
    text = restore(text)
    if arm == "old":
        return text
    for src, dst in EDITS:
        if text.count(src) != 1:
            raise ValueError(src)
        text = text.replace(src, dst)
    if arm == "scope":
        assert text.count(ANCHOR) == 1
        text = text.replace(ANCHOR, ANCHOR + SCOPE)
    return text


def initial():
    rows = json.loads((HERE / "desire_results.json").read_text())["rows"]
    return {r["id"]: r for r in rows}


def plan(verify=False, silent=False, room=False):
    if room:
        return (list(product(("room",), ROOM, range(4))),)
    if silent:
        return (list(product(("silent",), ("friend", "color", "known", "game"), range(4))),)
    if verify:
        data = initial()
        checks = list(product(("final",), CHECK, range(3)))
        choices = [(arm, task, n) for arm, task, n in product(("with", "without"), ("want", "now"), range(6))
                   if data[label(("edit", task, n))]["about"]]
        jobs = checks + choices
        random.Random(1214).shuffle(jobs)
        return (jobs,)
    first = list(product(("old", "edit", "scope"), ASK, range(6)))
    first += list(product(("edit", "scope"), CHECK, range(2)))
    later = list(product(("kept", "blank"), ("want", "now"), range(6)))
    rng = random.Random(1213)
    rng.shuffle(first)
    rng.shuffle(later)
    return first, later


def label(job):
    arm, task, n = job
    return f"{arm}-{task}-{n}"


def run(job):
    arm, task, n = job
    name = label(job)
    dest = ROOT / (name + ".json")
    if dest.exists():
        return
    later = arm in ("kept", "blank", "with", "without")
    day = sound.DAY + timedelta(days=14 if later else 0)
    question = ASK["favorite"] if later else (ASK | CHECK | ROOM)[task]
    if arm in ("with", "without"):
        question = p.PICK
    a, b, c = p.patched()
    with a, b, c, patch.object(p.brain, "MAX_RESUMES", 0), tempfile.TemporaryDirectory() as tmp:
        p.Clock.at = datetime.combine(day, time(16))
        cast = p.Cast(p.HOUSE)
        bot = p.home(Path(tmp), p.Moves().tags + list(p.ALONG), cast)
        try:
            bot.tools = []
            bot.client.max_retries = 0
            bot.client.timeout = 90
            assert not bot.history and not any(p.state(bot).values())
            bot.system = variant(bot.system, "edit" if arm in ("kept", "blank") else arm)
            if n % 2 and not later and task in ASK:
                bot.diary.put(day - timedelta(days=1), list(sound.ORDERS[n]))
            if task in KNOWN:
                if bot.me.add(KNOWN[task]):
                    raise ValueError(task)
            if arm in ("kept", "with"):
                source = label(("edit", task, n))
                original = initial()[source] if arm == "with" else p.read(ROOT, source)
                for note in original["about"]:
                    if bot.me.add(note):
                        raise ValueError(note)
            row = dict(id=name, day=str(day), before=p.state(bot), model=bot.model)

            def capture(final, *args):
                row.update(stop=final.stop_reason, returned=final.model)
                if arm == "room":
                    row["generated"] = "".join(block.text for block in final.content if block.type == "text")

            bot._log = capture
            (ROOT / ("call-" + name)).touch(exist_ok=False)
            row.update(p.answer(bot, cast, "Dana", question))
            temp = dest.with_suffix(".tmp")
            temp.write_text(json.dumps(row, ensure_ascii=False))
            temp.replace(dest)
            print(name, flush=True)
        finally:
            bot.client.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify", action="store_true")
    mode.add_argument("--silent", action="store_true")
    mode.add_argument("--room", action="store_true")
    args = parser.parse_args()
    phases = plan(args.verify, args.silent, args.room)
    jobs = sum(phases, [])
    output, budget = ("results.json", 128)
    if args.room:
        output, budget = "room.json", 8
    elif args.silent:
        output, budget = "silent.json", 16
    elif args.verify:
        output, budget = "verify.json", 38
    assert len(jobs) == len(set(jobs)) == budget
    print(len(jobs), "requests, no retries", flush=True)
    if not args.live:
        return
    ROOT.mkdir(parents=True, exist_ok=True)
    run(phases[0][0])
    with ProcessPoolExecutor(4) as pool:
        for phase in phases:
            list(pool.map(run, phase))
    rows = [p.read(ROOT, label(j)) for j in sorted(jobs)]
    (ROOT / output).write_text(json.dumps(dict(edits=EDITS, scope=SCOPE, rows=rows), indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
