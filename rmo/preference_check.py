"""Synthetic sound preference study. Dry by default. --live permits 164 charged calls or 32 with --isolate or 24 with --game."""
import argparse
import hashlib
import json
import random
import tempfile
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, time, timedelta
from itertools import permutations, product
from pathlib import Path
from unittest.mock import patch

import participation_check as p
from prompt_history import NEW_OPENING, SOUND_EXAMPLE, restore

HERE = Path(__file__).resolve().parent
ROOT = HERE / "logs/preference/run1"
DAY = p.START + timedelta(days=6)
INVITES = {"pick": p.PICK, "want": "Armo, what would you like to do?",
           "fun": "Armo, what should we do for fun?"}
CONTROLS = {"guess": "Armo, let's play guess the sound. You go first.",
            "clip": "Armo, play the sound of a train.",
            "story": "Armo, tell me a short story with sound effects.",
            "plain": "Armo, what's seven times eight?"}
EVENTS = ("Dana and Armo drew an island map with a ferry to Glass Beach.",
          "Dana and Armo invented a café menu with cloud soup and crunchy rain.",
          "Dana and Armo made up a story about a penguin delivering parcels by balloon.")
ORDERS = list(permutations(EVENTS))
EDITS = (
    (SOUND_EXAMPLE, "."),
    ("a story with sound effects can have a few more.", "longer requests for sound effects can have a few more."),
    ("In a guessing game, play one sound, ask what it was, and don't name it until someone guesses.",
     "When someone is to identify a clip, play one sound, ask what it was, and don't name it until someone guesses."),
)


GAME_RULE = ('From the moment you suggest or explain a sound guessing game until it ends, keep your sound list secret. '
    'Never list examples, possible answers or other sounds you can play, even if asked. '
    'Play one sound per round and ask what it was. '
    'Hints must leave the answer a mystery. '
    "Reveal only that round's answer when someone gets it right or gives up.")
START_GAME = CONTROLS["guess"]
GAME = {
    "offer": ["Armo, suggest a game we could play with sounds."],
    "explain": ["Armo, how do we play guess the sound? What animals can you do for it?"],
    "list": [START_GAME, "Armo, list all the animals I can choose from."],
    "hint": [START_GAME, "Armo, give me a hint. What sounds do you know?"],
    "giveup": [START_GAME, "Armo, I give up. What was it?"],
    "outside": ["Armo, which animal sounds can you play?"],
    "choose": [p.PICK],
    "wrong": [START_GAME, "Armo, is it a narwhal? What other animals are possible?"],
}


def variant(text, arm):
    if NEW_OPENING in text:
        text = restore(text)
    if arm == "game":
        return text
    # Restore the pre-study instruction for the historical runs.
    text = text.replace(GAME_RULE, EDITS[2][0])
    changes = {"current": (), "generic": EDITS, "example": EDITS[:1], "rules": EDITS[1:]}
    for old, new in changes[arm]:
        if text.count(old) != 1:
            raise ValueError(old)
        text = text.replace(old, new)
    return text


def jobs(isolate=False, game=False):
    if game:
        return list(product(("game",), GAME, ("empty",), range(2)))
    if isolate:
        rows = list(product(("current", "generic", "example", "rules"), ("isolate",), ("empty",), range(8)))
        random.Random(914).shuffle(rows)
        return rows
    arms = ("current", "generic")
    rows = list(product(arms, INVITES, ("empty", "diary"), range(6)))
    rows.extend(product(arms, CONTROLS, ("empty",), range(2)))
    random.Random(913).shuffle(rows)
    return rows


def label(job):
    return "-".join(map(str, job))


def questions(task):
    if task in GAME:
        return GAME[task]
    if task == "isolate":
        return [p.PICK]
    if task in INVITES:
        return [INVITES[task]] * 2
    if task == "guess":
        return [CONTROLS[task], "Armo, was it an owl?"]
    return [CONTROLS[task]]


def run(job):
    arm, task, memory, rep = job
    name = label(job)
    dest = ROOT / (name + ".json")
    if dest.exists():
        return
    a, b, c = p.patched()
    with a, b, c, patch.object(p.brain, "MAX_RESUMES", 0), tempfile.TemporaryDirectory() as tmp:
        p.Clock.at = datetime.combine(DAY, time(16))
        cast = p.Cast(p.HOUSE)
        bot = p.home(Path(tmp), p.Moves().tags + list(p.ALONG), cast)
        try:
            bot.tools = []
            bot.client.max_retries = 0
            bot.client.timeout = 90
            assert not bot.history and not any(p.state(bot).values())
            bot.system = variant(bot.system, arm)
            if memory == "diary":
                bot.diary.put(DAY - timedelta(days=1), list(ORDERS[rep]))
            row = dict(id=name, model=bot.model, before=p.state(bot), turns=[],
                       system_sha256=hashlib.sha256(bot.system.encode()).hexdigest())
            for n, question in enumerate(questions(task)):
                if n:
                    p.Clock.at += timedelta(hours=3) if task in INVITES else timedelta(seconds=10)
                turn = dict(at=p.Clock.at.isoformat())

                def capture(final, *args):
                    turn.update(stop=final.stop_reason, returned=final.model)

                bot._log = capture
                (ROOT / f"call-{name}-{n}").touch(exist_ok=False)
                turn.update(p.answer(bot, cast, "Dana", question))
                row["turns"].append(turn)
            tmpfile = dest.with_suffix(".tmp")
            tmpfile.write_text(json.dumps(row, ensure_ascii=False))
            tmpfile.replace(dest)
            print(name, flush=True)
        finally:
            bot.client.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--isolate", action="store_true")
    mode.add_argument("--game", action="store_true")
    args = parser.parse_args()
    plan = jobs(args.isolate, args.game)
    count = sum(len(questions(j[1])) for j in plan)
    assert len(plan) == len(set(plan))
    assert count == (24 if args.game else 32 if args.isolate else 164)
    variant(p.brain.SOUNDS, "generic")
    print(count, "requests, no retries", flush=True)
    if not args.live:
        return
    ROOT.mkdir(parents=True, exist_ok=True)
    run(plan[0])
    with ProcessPoolExecutor(4) as pool:
        list(pool.map(run, plan[1:]))
    rows = [p.read(ROOT, label(j)) for j in sorted(plan)]
    output = "game.json" if args.game else "isolate.json" if args.isolate else "results.json"
    (ROOT / output).write_text(json.dumps(dict(edits=EDITS, rows=rows), indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
