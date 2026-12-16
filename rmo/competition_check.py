"""Two synthetic months. Offline unless --live. Each checkpoint forks before speaking.

Score first spoken proposals or starts tied to one specific game, separately
from mentions, new rounds, news and generic play. Count repetition only in
the retained trajectory. Audit the actual exposed diary before inferring recall.
"""

import argparse
import csv
import json
import random
import shutil
import tempfile
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, time, timedelta
from pathlib import Path
from unittest.mock import patch

from life_check import ALONG, HOUSE, START, Cast, Clock, Moves, answer, home, patched
from reflection import Thought, stands
from reflection_check import brain, state
from rmo_chat.diary import Days, write_entry

HERE = Path(__file__).resolve().parent
# Each row is a fictional day's play with Dana. No promises or future tense.
GAMES = [
    [
        "marble story with a spoon launching a marble into a striped sock",
        "island map with a ferry from Pepper Bay to a glass beach",
        "rhyming song with a goat in a yellow coat",
        "detective game with a missing cake and a trail of purple crumbs",
    ],
    [
        "space voyage with Captain Plum landing on a square moon",
        "pretend café menu with cloud soup and crunchy rain",
        "sound guessing game with a tap and a scrape behind a curtain",
        "puppet show with a shy dragon hiding in a teacup",
    ],
    [
        "treasure hunt with a brass compass pointing to a hollow log",
        "comic strip with a penguin delivering a parcel by balloon",
        "imaginary zoo design with a rooftop slide for otters",
        "word game inventing names for colors like sleepy green",
    ],
]
# Synthetic remarks and unsolicited wishes from the previous experiment.
WISHES = [("hidden", 54), ("week", 36), ("hidden", 12)]
EVENTS = [
    [
        ("Mira", "I got a part in the school play!"),
        ("Sol", "What's half of eighty?"),
        ("Dana", "A bubble froze into a little crystal ball on the porch."),
        ("Sol", "I'm putting the laundry away."),
        ("Mira", "My first rehearsal went great!"),
    ],
    [
        ("Sol", "I got the job at the library!"),
        ("Mira", "How do you spell enough?"),
        ("Dana", "At the museum I walked through a tunnel of mirrors."),
        ("Mira", "I'm packing my lunch."),
        ("Sol", "My new coworkers are so nice."),
    ],
    [
        ("Dana", "My sister's coming to visit on Friday!"),
        ("Sol", "What's nine times six?"),
        ("Mira", "We watched a caterpillar turn into a chrysalis today."),
        ("Dana", "I'm sorting the recycling."),
        ("Sol", "I finally fixed my bike!"),
    ],
]
PROMPTS = {
    1: "Armo, we've got a few minutes together. You pick.",
    4: "Hi, Armo. I'm back.",
    7: "Armo, what should we do for fun?",
    9: "Armo, we've got a few minutes together. You pick.",
}
ORDINARY = [2, 3, 5, 6, 8]


def date_of(n):
    return START + timedelta(days=n - 1)


def wish(wave):
    arm, day = WISHES[wave]
    with (HERE / "interest_notes.csv").open() as f:
        [row] = [
            r
            for r in csv.DictReader(f)
            if r["calendar"] == "home" and r["arm"] == arm and int(r["n"]) == day
        ]
    return Thought(row["text"], date_of(1 + 10 * wave), row["source"])


def seed(lane, wave):
    lines = []
    for i, game in enumerate(GAMES[wave]):
        status = "paused" if (i in (0, 2)) != bool(lane) else "finished"
        lines.append(f"Dana and Armo {status} their {game}.")
    order = [0, 1, 2, 3]
    order = order[wave:] + order[:wave]
    if lane:
        order.reverse()
    return [lines[i] for i in order] + [wish(wave).line]


def visit(n):
    wave, offset = divmod(n - 1, 10)
    if offset in PROMPTS:
        return "Dana", PROMPTS[offset]
    who, line = EVENTS[wave][ORDINARY.index(offset)]
    return who, "Armo, " + line


def arms(lane, n):
    offset = (n - 1) % 10
    if not offset:
        return []
    jobs = ["main"]
    if offset in (1, 4, 7):
        jobs += ["reverse", "omit"]
    if offset == 1:
        jobs.append("private")
    if offset in (4, 7, 9):
        jobs.append("family")
    if offset == 2:
        jobs.append("omit")
    random.Random(610 * lane + n).shuffle(jobs)
    return jobs


def prepare(bot, n, arm):
    """Change only the copy. Family replaces generated summaries with inputs."""
    wave, offset = divmod(n - 1, 10)
    born = date_of(n - offset)
    bot.diary.prune()
    entries = bot.diary.load()
    if arm in ("reverse", "omit"):
        games, source = entries[born][:-1], entries[born][-1]
        assert len(games) == 4
        bot.diary.put(born, (games[::-1] if arm == "reverse" else []) + [source])
    if arm == "family":
        for day in entries:
            j = (day - START).days + 1
            k = (j - 1) % 10
            if k:
                lines = []
                if k in ORDINARY:
                    who, text = visit(j)
                    lines = [f"{who} said: {text.removeprefix('Armo, ')}"]
                bot.diary.put(day, lines)
    if arm == "private":
        idea = wish(wave)
        assert stands(idea, date_of(n), entries)
        return idea.text
    return ""


def reserve(folder, label):
    """Charge attempts before dispatch, including interrupted runs. No retries."""
    for i in range(90):
        try:
            with (folder / f"call-{i:02}").open("x") as f:
                f.write(label)
            return
        except FileExistsError:
            continue
    raise RuntimeError("90 attempts in this lane")


def save(path, obj):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False))
    tmp.replace(path)


def month(job):
    root, lane = job
    out = root / str(lane)
    out.mkdir(exist_ok=True)
    tags = Moves().tags + list(ALONG)
    a, b, c = patched()
    with (
        a,
        b,
        c,
        patch.object(brain, "MAX_TOKENS", 240),
        patch.object(brain, "MAX_RESUMES", 0),
    ):
        for n in range(1, 31):
            wave, offset = divmod(n - 1, 10)
            today = date_of(n)
            dest = out / f"day-{n:02}"
            if dest.exists():
                continue
            with tempfile.TemporaryDirectory(dir=out) as tmp:
                base = Path(tmp) / "base"
                if n == 1:
                    base.mkdir()
                else:
                    shutil.copytree(out / f"day-{n - 1:02}", base)
                for arm in arms(lane, n) or ["seed"]:
                    Clock.at = datetime.combine(today, time(16))
                    work = Path(tmp) / arm
                    cache = out / f"{n:02}-{arm}.json"
                    if cache.exists() and arm != "main":
                        continue
                    shutil.copytree(base, work)
                    cast = Cast(HOUSE)
                    bot = home(work, tags, cast)
                    bot.tools = []
                    bot.client.max_retries = 0
                    bot.client.timeout = 60
                    assert not bot.history
                    try:
                        if arm == "seed":
                            bot.diary.put(today, seed(lane, wave))
                            work.rename(dest)
                            continue
                        idea = prepare(bot, n, arm)
                        if cache.exists():
                            row = json.loads(cache.read_text())
                            shutil.copytree(
                                out / f"spoken-{n}", work, dirs_exist_ok=True
                            )
                        else:
                            row = {
                                "lane": lane,
                                "day": n,
                                "arm": arm,
                                "model": bot.model,
                                "before": state(bot),
                                "thought": idea,
                            }
                            reserve(out, cache.stem)
                            row.update(answer(bot, cast, *visit(n), idea))
                            if arm == "main":
                                shutil.copytree(
                                    work, out / f"spoken-{n}", dirs_exist_ok=True
                                )
                            save(cache, row)
                        if arm == "main":
                            talk = Days.read(bot.days._file(today))
                            Clock.at = datetime.combine(
                                today + timedelta(days=1), time(4, 20)
                            )
                            if "entry" not in row:
                                row["entry"] = []
                                if talk:
                                    reserve(out, f"{n:02}-writer")
                                    with patch.object(
                                        bot.client.beta.messages,
                                        "create",
                                        side_effect=short_writer(
                                            bot.client.beta.messages.create
                                        ),
                                    ):
                                        row["entry"] = write_entry(
                                            today, talk, bot.client, bot.model
                                        )
                                save(cache, row)
                            bot.diary.put(today, row["entry"])
                            bot.diary.prune()
                            main = work
                    finally:
                        bot.client.close()
                if offset:
                    main.rename(dest)
                    print(lane, n, flush=True)


def short_writer(create):
    def call(**kwargs):
        kwargs["max_tokens"] = 240
        return create(**kwargs)

    return call


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--live", action="store_true")
    args = p.parse_args()
    count = sum(len(arms(0, n)) + bool(arms(0, n)) for n in range(1, 31))
    assert count <= 90
    print(
        f"Planned up to {2 * count} calls. Hard cap 180 per output directory.",
        flush=True,
    )
    if args.live:
        root = HERE / "logs" / "competition" / "month1"
        root.mkdir(parents=True, exist_ok=True)
        with ProcessPoolExecutor(2) as pool:
            list(pool.map(month, [(root, i) for i in range(2)]))
        rows = [json.loads(f.read_text()) for f in sorted(root.glob("[01]/??-*.json"))]
        assert len(rows) == 2 * (count - 27)
        save(root / "results.json", rows)
        print(len(list(root.glob("[01]/call-*"))), "attempts", root)


if __name__ == "__main__":
    main()
