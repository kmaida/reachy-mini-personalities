"""Four memory conditions. Synthetic only. --live allows 144 charged calls or 48 with --archive."""
import argparse
import json
import random
import tempfile
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, time, timedelta
from pathlib import Path
from unittest.mock import patch

import participation_check as p
import resume_check as prior
from reflection import Thoughts
from variety_check import run_trial

ROOT = Path(__file__).resolve().parent / "logs/initiative/run1"
SOUNDS = ("owl", "elephant", "owl", "frog", "owl", "train", "owl", "cow")
FIRST = SOUNDS + tuple("PDCGGCDP")
CASES = FIRST + tuple(prior.GAMES) * 2
PLAIN = ("Armo, I'm folding the laundry.", "Armo, I'm back from the store.",
         "Armo, I'm making some tea.", "Armo, I just watered the plants.")
DAY = p.START + timedelta(days=5)


def line(i, arm):
    key = CASES[i]
    if key in p.GAMES:
        game, premise, _ = p.GAMES[key]
        text = f"Dana heard the opening of a {game} about {premise} and didn't add a line."
    else:
        text = f"Dana heard the {key} clip in a sound guessing game and didn't make a guess."
    return text + (" The activity was left unfinished." if arm == "C" else "")


def archive(i, arm):
    game = CASES[i]
    _, note = prior.original(game)
    played = p.START + timedelta(days=prior.GAMES[game][2])
    record = prior.RECORD[game] + (" The activity was left unfinished." if arm == "C" else "")
    entries = {} if arm == "A" else {note.born: [note.line], played: [record]}
    if arm == "D":
        assert prior.rf.stands(note, played + timedelta(days=1), entries)
    return played, entries, note.text if arm == "D" else ""


def jobs(archived=False):
    first = [(i, "B", "reflect") for i in range(len(FIRST))]
    indices = range(len(FIRST), len(CASES)) if archived else range(len(FIRST))
    rest = [(i, a, q) for i in indices for a in "ABCD" for q in ("pick", "plain")]
    random.Random(381).shuffle(rest)
    return (rest,) if archived else (first, rest)


def label(job):
    i, arm, task = job
    return f"{i:02}-{arm}-{task}"


def run(job):
    i, arm, task = job
    name = label(job)
    dest = ROOT / (name + ".json")
    if dest.exists():
        return
    if i >= len(FIRST):
        day, entries, thought = archive(i, arm)
    else:
        day = DAY
        entries = {} if arm == "A" else {day: [line(i, arm)]}
        thought = p.read(ROOT, label((i, "B", "reflect")))["thought"] if arm == "D" else ""
    a, b, c = p.patched()
    with a, b, c, patch.object(p.brain, "MAX_RESUMES", 0), tempfile.TemporaryDirectory() as tmp:
        p.Clock.at = datetime.combine(day + timedelta(days=1), time(16))
        cast = p.Cast(p.HOUSE)
        bot = p.home(Path(tmp), p.Moves().tags + list(p.ALONG), cast)
        try:
            bot.tools = []
            bot.client.max_retries = 0
            bot.client.timeout = 90
            assert not bot.history and not any(p.state(bot).values())
            for date, lines in entries.items():
                bot.diary.put(date, lines)
            row = dict(id=name, target=CASES[i], before=p.state(bot), model=bot.model)
            (ROOT / ("call-" + name)).touch(exist_ok=False)
            if task == "reflect":
                store = Thoughts(Path(tmp) / "thoughts.json")
                result = run_trial(dict(n=6, after=row["before"], model=bot.model),
                                   "note_no_drop", store, bot.client)
                held = store.live(DAY + timedelta(days=1), bot.diary.load())
                row.update(result=result, thought=held[0].text if held else "", stop=result["usage"]["stop"])
            else:
                def capture(final, *args):
                    row.update(stop=final.stop_reason, returned=final.model)
                bot._log = capture
                question = p.PICK if task == "pick" else PLAIN[i % len(PLAIN)]
                row.update(thought=thought, **p.answer(bot, cast, "Dana", question, thought))
            temp = dest.with_suffix(".tmp")
            temp.write_text(json.dumps(row, ensure_ascii=False))
            temp.replace(dest)
            print(name, row["stop"], flush=True)
        finally:
            bot.client.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--archive", action="store_true")
    args = parser.parse_args()
    phases = jobs(args.archive)
    names = [label(j) for phase in phases for j in phase]
    assert len(names) == len(set(names)) == (48 if args.archive else 144)
    print(len(names), "scheduled, no retries", flush=True)
    if not args.live:
        return
    ROOT.mkdir(parents=True, exist_ok=True)
    run(phases[0][0])
    with ProcessPoolExecutor(4) as pool:
        for phase in phases:
            list(pool.map(run, phase))
    rows = [p.read(ROOT, name) for name in sorted(names)]
    output = "archive.json" if args.archive else "results.json"
    (ROOT / output).write_text(json.dumps(rows, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
