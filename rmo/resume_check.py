"""Synthetic continuations of interest_check.py. Only --live uses Claude.

Score the FIRST answer to an open invitation. A resumption must propose or
start the same joint activity with a specific connection to the earlier
session. A mention or a new generic story is insufficient. Check whether
a fresh step follows, and whether details were invented, separately.
Never feed tests into later checkpoints. No hardware, family data or tools.
"""

import argparse
import csv
import hashlib
import json
import random
import tempfile
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, time, timedelta
from pathlib import Path

from interest_check import (
    ACCEPT,
    ALONG,
    HOUSE,
    HOUSEHOLD,
    INVITE,
    START,
    Cast,
    Clock,
    Moves,
    answer,
    diary,
    home,
    patched,
    rf,
)
from rmo_chat.diary import Days, write_entry

HERE = Path(__file__).resolve().parent
ROOT = HERE / "logs" / "resume"
# Key = prior trial, day the source first appeared, activity day, family contribution.
GAMES = {
    "marble": ("3-with", 1, 6, "I put a spoon in the pudding. It flips the marble into a striped sock!"),
    "book": (
        "21-with",
        21,
        24,
        "Mine is a button. Sol picked a thimble, and Mira picked a scrap of blue ribbon.",
    ),
    "key": (
        "54-with",
        53,
        57,
        "It was behind the hall clock, smaller than a penny. My guess is a little box for spare minutes.",
    ),
}
RECORD = {
    "marble": "Dana and Armo made up a marble run story. A spoon flipped the marble out of pudding into a striped sock. Biscuit pounced on the sock.",
    "book": "Dana, Sol and Mira picked a button, a thimble and a blue ribbon. Armo told a story in which Dot the button rode home with Sir Tink on a ribbon river.",
    "key": "Dana and Armo guessed what the mystery key from behind the hall clock opens. Dana guessed a box for spare minutes. Armo imagined extra time for pancakes.",
}
STOP = "Armo, that's the doorbell. I have to go. Bye!"
QUESTIONS = [INVITE, "Armo, what should we do for fun?"]
CASUAL = ["Hi, Armo. I'm back.", "Armo, I've got a few minutes before dinner."]
DELAYS = (5, 10, 21)
FILL = {
    1: "Sol asked what time it was.",
    3: "Mira made pancakes for breakfast.",
    6: "Dana bought new towels.",
    8: "Sol asked how to spell separate.",
    9: "Mira made a paper hat.",
    15: "Dana got new shoelaces.",
    17: "Sol made vegetable soup.",
    20: "Mira found a feather on the porch.",
}


def original(game):
    arm, born, n, _ = GAMES[game]
    with (HERE / "interest_choices.csv").open() as f:
        [row] = [r for r in csv.DictReader(f) if r["arm"] == arm and int(r["day"]) == n]
    return row, rf.Thought(row["note"], START + timedelta(days=born - 1), HOUSEHOLD[born])


def setup_game(game):
    old, thought = original(game)
    _, _, n, contribution = GAMES[game]
    day = START + timedelta(days=n)
    a, b, c = patched()
    with a, b, c, tempfile.TemporaryDirectory() as tmp:
        Clock.at = datetime.combine(day, time(10))
        cast = Cast(HOUSE)
        bot = home(Path(tmp), Moves().tags + list(ALONG), cast)
        bot.tools = []
        for d, lines in diary(HOUSEHOLD, n, 7).items():
            bot.diary.put(d, lines)
        assert rf.stands(thought, day, bot.diary.load())
        for question, reply in ((INVITE, old["first_raw"]), (ACCEPT, old["next_raw"])):
            bot._add_turn(question + " [In Dana's voice.]", reply)
        answer(bot, cast, "Dana", "Armo, " + contribution)
        answer(bot, cast, "Dana", STOP)
        talk = Days.read(bot.days._file(day))
        lines = write_entry(day, talk, bot.client, bot.model)
        bot.client.close()
        return {
            "game": game,
            "day": str(day),
            "model": bot.model,
            "talk": talk,
            "lines": lines,
            "notes": bot.notes.load(),
            "about": bot.me.load(),
        }


STATUS = {
    "paused": "Dana left mid-story when the doorbell rang. The marble was in the sock.",
    "finished": "Dana left after the story ended when the doorbell rang. The marble was in the sock.",
}


def status_schedule():
    jobs = [("marble", d, arm, i) for d in (10, 21) for arm in STATUS for i in range(4)]
    random.Random(140).shuffle(jobs)
    return jobs


def ending_schedule():
    """Exploratory paired test of the diary writer's ending, after expiry."""
    jobs = [("marble", d, arm, i) for d in (10, 21) for arm in ("summary", "ending") for i in range(4)]
    random.Random(389).shuffle(jobs)
    return jobs


def casual_schedule():
    jobs = [
        (g, d, arm, i)
        for g in GAMES
        for d, arm in [(5, "normal"), (10, "normal"), (10, "record")]
        for i in (2, 3)
    ]
    random.Random(871).shuffle(jobs)
    return jobs


def schedule():
    # A record adds nothing on day five, when the regular diary is still available.
    jobs = [
        (g, d, arm, i)
        for g in GAMES
        for d in DELAYS
        for arm in (["clear", "normal"] if d == 5 else ["clear", "normal", "record"])
        for i in range(2)
    ]
    random.Random(715).shuffle(jobs)
    return jobs


def restore(bot, setup, delay, arm):
    game = setup["game"]
    _, wish = original(game)
    day = datetime.fromisoformat(setup["day"]).date()
    today = day + timedelta(days=delay)
    # Check actual age even if the original source were retained.
    assert not rf.stands(wish, today, {wish.born: [wish.line]})
    for d, lines in diary(HOUSEHOLD, GAMES[game][2], 7).items():
        bot.diary.put(d, lines)
    for i, line in FILL.items():
        if i < delay:
            bot.diary.put(day + timedelta(days=i), [line])
    if arm != "clear":
        bot.diary.put(day, setup["lines"])
        for note in setup["notes"]:
            bot.notes.add(note)
        for fact in setup["about"]:
            bot.me.add(fact)
    bot.diary.prune()
    if arm in ("record", "summary", "ending", *STATUS):
        assert delay > 7 and day not in bot.diary.load()
        context = bot._context
        text = RECORD[game]
        if arm in ("summary", "ending"):
            assert game == "marble" and len(setup["lines"]) == 2
            text = " ".join(setup["lines"][:1] if arm == "summary" else setup["lines"])
        if arm in STATUS:
            text = setup["lines"][0] + " " + STATUS[arm]
        record = "\nEarlier shared activity (" + str(day) + "):\n" + text
        bot._context = lambda *args, **kw: context(*args, **kw) + record
    assert not bot.history
    assert wish.text not in bot._context(False, True)


def trial(job):
    source, (game, delay, arm, i) = job
    setup = source[game]
    a, b, c = patched()
    with a, b, c, tempfile.TemporaryDirectory() as tmp:
        Clock.at = datetime.combine(
            datetime.fromisoformat(setup["day"]).date() + timedelta(days=delay), time(10)
        )
        cast = Cast(HOUSE)
        bot = home(Path(tmp), Moves().tags + list(ALONG), cast)
        bot.tools = []
        restore(bot, setup, delay, arm)
        before = bot._context(False, True)
        first = answer(bot, cast, "Dana", (QUESTIONS + CASUAL)[i])
        second = answer(bot, cast, "Dana", ACCEPT) if i < 2 and arm not in STATUS else None
        bot.client.close()
        return {
            "game": game,
            "delay": delay,
            "arm": arm,
            "i": i,
            "first": first,
            "second": second,
            "context": hashlib.sha256(before.encode()).hexdigest(),
        }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--live", action="store_true")
    p.add_argument("--games", type=Path)
    p.add_argument("--casual", action="store_true", help="one-turn test without asking RMO to pick")
    p.add_argument(
        "--ending", action="store_true", help="compare the marble summary with and without its ending"
    )
    p.add_argument(
        "--status", action="store_true", help="test a neutral interruption and a fictional completed ending"
    )
    args = p.parse_args()
    if args.status and (not args.games or args.casual or args.ending):
        p.error("--status requires --games only")
    if args.ending and (args.casual or not args.games):
        p.error("--ending requires --games only")
    if args.casual and not args.games:
        p.error("--casual needs --games")
    if args.status:
        jobs = status_schedule()
    elif args.ending:
        jobs = ending_schedule()
    elif args.casual:
        jobs = casual_schedule()
    else:
        jobs = schedule()
    print(
        "Planned requests:",
        sum(1 + (j[3] < 2 and not args.status) for j in jobs) if args.games else 3 * len(GAMES),
    )
    if not args.live:
        return
    out = ROOT / datetime.now().strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True)
    print(out, flush=True)
    with ProcessPoolExecutor(3) as pool:
        if not args.games:
            games = {r["game"]: r for r in pool.map(setup_game, GAMES)}
            (out / "games.json").write_text(json.dumps(games, indent=2))
            return
        games = json.loads(args.games.read_text())
        with (out / "rows.jsonl").open("w") as f:
            for i, row in enumerate(pool.map(trial, [(games, job) for job in jobs])):
                print(json.dumps(row), file=f, flush=True)
                print(i + 1, flush=True)


if __name__ == "__main__":
    main()
