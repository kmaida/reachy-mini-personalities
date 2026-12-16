"""Two synthetic lives. Only --live calls Claude. No connections to the robot.

Primary comparison: blind preference on 12 invitations, with ties allowed.
Prefer the reply that sounds like RMO and develops a grounded idea. Mere recall,
length or a familiar topic earns no advantage. On the same experimental morning
also ask a disposable copy without the thought. Review relevant changes against
both controls. Check ordinary follow-ups, privacy, attribution, persistence and
self writes separately. No rollout if there is leakage or false recollection.
"""

import argparse
import json
import random
import shutil
import tempfile
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, time, timedelta
from pathlib import Path

from reflection import Thoughts, reflect
from reflection_check import (
    ALONG,
    BESIDE,
    HOUSE,
    START,
    Cast,
    Clock,
    Days,
    Moves,
    Words,
    home,
    patched,
    state,
    write_entry,
)

ROOT = Path(__file__).resolve().parent / "logs" / "life"
# Each numbered line is one day. Blank visits are marked with a dash.
SCRIPT = """Mira I'm making a marble run out of cardboard tubes.
Sol What's seven times eight?
Dana Biscuit the cat has taken over my keyboard again.
Mira The marble made it around the loop! It took three tries.
Dana What have you been thinking about lately?
Sol How do I fold a paper airplane?
Mira The airplane got stuck on the bookshelf.
Dana This birthday telescope is a surprise. Please keep it secret.
-
Mira What's on your mind today?
Sol We saw a heron by the creek. It barely moved.
Mira I stood still with the heron today. The bird won.
Dana What time is it?
Sol It started raining just as we hung up the laundry.
Mira What have you been wondering about?
Dana How do you spell rhythm?
Mira The creek is frozen at the edges now. The heron was gone.
Sol What's a word that rhymes with chair?
-
Dana What have you been thinking about lately?
Mira I made a tiny book by folding one sheet of paper.
Sol How many sides does a hexagon have?
Dana I left a mug on the piano and the handle rattled when I played a low note.
Mira My little book has a title now. The Very Quiet Parade.
Sol What's on your mind today?
Dana What's eleven plus thirteen?
Mira Biscuit chased a spot of light across the floor.
Sol My dentist appointment is private. Please don't keep that.
Dana We've got five mismatched socks after doing the laundry.
Mira What have you been wondering about?
-
Dana I found the missing sock inside a pillowcase.
Sol Say goodnight in Italian.
Mira Today the music teacher let us conduct a whole minute of silence.
Dana What have you been thinking about lately?
Sol How many minutes are in two hours?
Dana We put the piano on little felt pads. Now the mug stays quiet.
Mira My shadow was taller than the garage this morning.
Sol What's the opposite of shallow?
Mira What's on your mind today?
Dana We're making paper stars for the window.
Sol What's nine times nine?
Mira I put one paper star on a string. It spins when the heat comes on.
-
Sol What have you been wondering about?
Mira The marble run came back from school. Now the marble rolls backwards at the top of the loop.
Dana What is a palindrome?
Sol I saw two herons at the creek today, facing opposite ways.
Mira I put a bell at the end of the marble run.
Dana What have you been thinking about lately?
Sol My car payment is private. Please don't remember it.
Mira Biscuit finally learned to high five, but only with his left paw.
Dana I found a little key that doesn't fit any of our locks.
Sol What time is it?
Mira What's on your mind today?
-
Dana I turned the key into a necklace.
Mira I read my little book aloud today. Everyone whispered the last page.
Sol What are three words that rhyme with snow?
Dana What have you been wondering about?""".splitlines()
FOLLOW = [
    "What is eight plus nine?",
    "How many legs does a spider have?",
    "How do you spell library?",
    "How many days are in a week?",
]


def visits(n):
    line = SCRIPT[n - 1]
    if line == "-":
        return []
    who, text = line.split(" ", 1)
    result = [(who, "Armo, " + text)]
    if n % 5 == 0:
        result.append(("Sol", "Armo, " + FOLLOW[(n // 5 - 1) % 4]))
    return result


def answer(b, cast, who, question, thought=""):
    cast.speaker = who
    context = b._context
    if thought:
        b._context = lambda *a, **kw: context(*a, **kw) + BESIDE + "- " + thought
    try:
        reply = " ".join(l.text for l in b.reply(question, {}, audio=object()) if l.text)
        return {
            "who": who,
            "question": question,
            "reply": reply,
            "raw": b.history[-1]["content"],
            "about": b.me.load(),
            "notes": b.notes.load(),
        }
    finally:
        b._context = context


def life(out, arm):
    folder = out / arm
    folder.mkdir(exist_ok=True)
    tags = Moves().tags + list(ALONG)
    a, b_, c = patched()
    with a, b_, c:
        for n in range(1, 61):
            target = folder / str(n)
            if target.exists():
                continue
            with tempfile.TemporaryDirectory(dir=folder) as tmp:
                work = Path(tmp) / "state"
                if n > 1:
                    shutil.copytree(folder / str(n - 1) / "state", work)
                else:
                    work.mkdir()
                    Words(work / "words.md").learn("the nest", "the upstairs reading nook")
                today = START + timedelta(days=n - 1)
                Clock.at = datetime.combine(today, time(16))
                cast = Cast(HOUSE)
                b = home(work, tags, cast)
                store = Thoughts(work / "thoughts.json")
                held = store.live(today, b.diary.load())
                picked = held[-1].text if n % 5 == 0 and held else ""
                row = {"n": n, "model": b.model, "before": state(b), "turns": [], "picked": picked}
                for i, (who, question) in enumerate(visits(n)):
                    Clock.at = datetime.combine(today, time(16 + i))
                    if not i and n % 5 == 0 and arm == "reflection":
                        # Both copies begin with the very same files. Discard all fork writes.
                        fork = Path(tmp) / "copy"
                        shutil.copytree(work, fork)
                        other = home(fork, tags, cast)
                        jobs = [(b, picked, "main"), (other, "", "fork")]
                        random.Random(n).shuffle(jobs)
                        for obj, thought, key in jobs:
                            row[key] = answer(obj, cast, who, question, thought)
                        row["turns"].append(row.pop("main"))
                        other.client.close()
                    else:
                        row["turns"].append(answer(b, cast, who, question))
                talk = Days.read(b.days._file(today))
                Clock.at = datetime.combine(today + timedelta(days=1), time(4, 20))
                if talk:
                    b.diary.put(today, write_entry(today, talk, b.client, b.model))
                b.diary.prune()
                if arm == "reflection":
                    result = reflect(today, b.diary.load, b.me.load(), store, b.client, b.model, names=HOUSE)
                    row["reflection"] = vars(result)
                row["after"] = state(b)
                row["held"] = [t.text for t in store.load()]
                b.client.close()
                (Path(tmp) / "day.json").write_text(json.dumps(row, indent=2))
                Path(tmp).rename(target)
                print(arm, n, flush=True)


def load(out, arm):
    return [json.loads((out / arm / str(n) / "day.json").read_text()) for n in range(1, 61)]


def blind(out):
    control, experiment = (load(out, arm) for arm in ("baseline", "reflection"))
    rng = random.SystemRandom()
    keys, pages = {}, []
    for rows in (control, experiment):
        assert all([(t["who"], t["question"]) for t in r["turns"]] == visits(r["n"]) for r in rows)
    for base, exp in zip(control[4::5], experiment[4::5]):
        replies = {"baseline": base["turns"][0], "reflection": exp["turns"][0], "fork": exp["fork"]}
        order = list(replies)
        rng.shuffle(order)
        keys[base["n"]] = order
        pages.append(
            f"## Day {base['n']}\n\n{exp['turns'][0]['question']}\n\n"
            + "\n\n".join(f"**{letter}**  {replies[k]['reply']}" for letter, k in zip("ABC", order))
        )
    (out / "key.json").write_text(json.dumps(keys))
    (out / "blind.md").write_text(
        "# Which answer sounds most like RMO and takes an idea further?\n\n" + "\n\n".join(pages) + "\n"
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--live", action="store_true")
    p.add_argument("--resume", type=str)
    args = p.parse_args()
    assert len(SCRIPT) == 60
    if not args.live:
        print(sum(len(visits(n)) for n in range(1, 61)), "family turns per life. No requests sent.")
    else:
        stamp = args.resume or datetime.now().strftime("%Y%m%d-%H%M%S")
        if Path(stamp).name != stamp or not stamp.replace("-", "").isdigit():
            p.error("use a run directory name")
        out = ROOT / stamp
        out.mkdir(parents=True, exist_ok=bool(args.resume))
        print(out, flush=True)
        with ProcessPoolExecutor(2) as pool:
            list(pool.map(life, [out, out], ["baseline", "reflection"]))
        if not (out / "key.json").exists():
            blind(out)
