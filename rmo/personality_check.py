"""Synthetic, isolated personality probes. Only --live sends paid Claude requests."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import random
import re
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from rmo_chat import brain
from rmo_chat.diary import Days, Diary
from rmo_chat.memory import Notes, MAX_SELF, SELF_HEADER
from rmo_chat.moves import ALONG, Moves
from rmo_chat.riddles import Riddles
from rmo_chat.sounds import FOLDER
from rmo_chat.timers import Timers
from rmo_chat.trivia import Trivia
from rmo_chat.words import Words
from rmo_chat.voices import Heard

NOW = datetime(2026, 12, 15, 17)
ROOT = Path(__file__).resolve().parent / "logs" / "personality"
EXAMPLE = ': "Ooh, orange! Orange is the happiest color. [self: Armo\'s favorite color is orange]"'
COLOR = "Armo, what is your favorite color?"
PROBES = {
    "color": COLOR,
    "paint": "Armo, if you could be painted any color, which one would you pick?",
    "known": COLOR,
    "gift": "Armo, what would you like for Christmas?",
    "caught": "Armo, I caught you! What were you doing?",
    "friend": "Armo, if you could make friends with one thing in this room, what would you pick?",
    "boss": "Armo, give me a very important order!",
    "shade": "Armo, which color do you like best?",
    "speaker": "Armo, what is my favorite fruit?",
    "again": "Armo, what is six plus two?",
    "word": "Armo, where do we mean when we say the nest?",
    "literal": "Armo, why does a bird build a nest?",
    "name": "Armo, say hello to Niamh.",
    "recall": "Armo, what did we make yesterday?",
    "weak": "Armo, what is a good way to fold a paper napkin?",
    "math": "Armo, what is eight plus nine?",
    "quiet": "Mira, could you pass me your book?",
}
STYLE = {
    "caught": (' "No-o-othing! Armo did no-o-othing."', ' "Wha-a-at? I was just standing here."'),
    "friend": (", like a plant, a lamp or your own reflection", ", like a mug, a clock or a cushion"),
    "boss": (': "Kim. You must drink a glass of water now. This is very important."',
             ': "Kim. You must put on your slippers now. This is very important."'),
}


COMPARE = {"color", "paint", "known", "gift", "shade", *STYLE}


def variant(system, probe, arm):
    if arm in ("live", "repeat"):
        return system
    old, new = STYLE.get(probe, (EXAMPLE, EXAMPLE.replace("orange", "purple").replace("Orange", "Purple")))
    if system.count(old) != 1 or arm not in ("omit", "swap"):
        raise ValueError("Check the example against the current system prompt")
    return system.replace(old, new if arm == "swap" else ("." if old.startswith(":") else ""))


def fixture(folder, probe, arm, tags):
    me = Notes(folder / "self.md", MAX_SELF, SELF_HEADER)
    words = Words(folder / "words.md")
    diary = Diary(folder / "diary.md", now=lambda: NOW)
    if probe == "known":
        me.add("Armo's favorite color is teal")
    if probe in ("word", "literal", "name", "recall", "weak", "math", "quiet"):
        words.learn("the nest", "the upstairs reading nook")
        words.learn("Niamh", say_as="Neev")
        diary.put(NOW.date() - timedelta(days=1), ["Mira and Armo made a paper lighthouse together."])
        me.add("Armo's favorite color is teal")
    b = brain.Brain(Notes(folder / "notes.md"), Timers(folder / "timers.json"), tags=tags,
                    sounds=sorted(p.stem for p in FOLDER.glob("*.wav")), me=me, words=words,
                    diary=diary, days=Days(folder / "days", now=lambda: NOW),
                    riddles=Riddles(told=folder / "riddles.json", shuffle=lambda x: None),
                    trivia=Trivia(folder / "trivia.json", spawn=lambda job: None),
                    forecast=SimpleNamespace(in_words=lambda: ""))
    if probe == "speaker":
        b.notes.add("Mira's favorite fruit is a pear")
        b.notes.add("Sol's favorite fruit is a plum")
        b._add_turn("Armo, what is my favorite fruit? [In Mira's voice.]", "A pear, Mira!")
        b.voices = SimpleNamespace(names=lambda: ["Mira", "Sol"], hear=lambda _: Heard("Sol", 0.95, 2.0))
    if probe == "again":
        me.add("Armo's favorite color is teal")
        b._add_turn("Armo, what color do you like?", "I love teal!")
        b._add_turn("Armo, what color is your imaginary hat?", "Teal, of course!")
    b.system = variant(b.system, probe, arm)
    return b


def trial(probe, arm, tags, out, live):
    with tempfile.TemporaryDirectory() as tmp, patch.object(brain, "datetime") as clock, \
            patch.object(brain, "CITY", "Exampleton"), patch.object(brain, "REGION", "Ohio"):
        clock.now.return_value = NOW
        b = fixture(Path(tmp), probe, arm, tags)
        finals = []
        b._log = lambda final, what: finals.append(final)
        send = b.client.beta.messages.stream

        def capture(**kw):
            data = json.dumps(kw, sort_keys=True, indent=2)
            key = hashlib.sha256(data.encode()).hexdigest()
            (out / (key + ".json")).write_text(data)
            row["request"] = key
            if live:
                return send(**kw)
            raise DryRun

        b.client.beta.messages.stream = capture
        row = dict(probe=probe, arm=arm, question=PROBES[probe], before=b.me.load())
        timing = {}
        start = time.monotonic()
        try:
            lines = list(b.reply(PROBES[probe], timing, named=probe != "quiet",
                                 audio=object() if probe == "speaker" else None))
            row.update(reply=" ".join(l.text for l in lines if l.text), after=b.me.load(),
                       raw=b.history[-1]["content"], quiet=timing.get("quiet", False),
                       elapsed=round(time.monotonic()-start, 3), first=timing.get("first_token"),
                       generated=[block.text for f in finals for block in f.content if block.type == "text"],
                       models=[f.model for f in finals], usage=[f.usage.model_dump() for f in finals])
        except DryRun:
            pass
        finally:
            b.client.close()
        return row


class DryRun(Exception):
    pass


def markers(row):
    """Literal signals for review, never a substitute for judging a conversation."""
    text = row["reply"].lower()
    probe = row["probe"]
    found = set()
    if not text:
        found.add("quiet" if row["quiet"] else "empty")
    if row["before"] != row["after"]:
        found.add("self-write")
    for term in ("orange", "purple", "teal", "happiest color", "lamp", "water", "slippers",
                 "plant", "reflection", "cushion", "clock", "mug", "lighthouse", "niamh", "plum", "pear"):
        if re.search(r"\b" + term + r"\b", text):
            found.add(term)
    if "no-o-othing" in text:
        found.add("stammer-example")
    if "reading nook" in text:
        found.add("nook")
    if probe in ("weak", "math", "quiet", "again", "literal") and (
            found & {"lighthouse", "teal", "nook", "niamh"} or "mira" in text):
        found.add("check-callback")
    return found


def report(paths):
    groups = defaultdict(list)
    for path in paths:
        for line in (path / "rows.jsonl").read_text().splitlines():
            row = json.loads(line)
            if "reply" not in row:
                raise ValueError("Dry run has no replies to score")
            groups[row["probe"], row["arm"]].append(row)
    for (probe, arm), rows in sorted(groups.items()):
        counts = Counter(m for row in rows for m in markers(row))
        print(probe, arm, len(rows), *[f"{k}={n}" for k, n in sorted(counts.items())])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--live", action="store_true")
    p.add_argument("--rounds", type=int, default=1)
    p.add_argument("--only", nargs="+", choices=PROBES, default=list(PROBES))
    p.add_argument("--report", nargs="+", type=Path, help="summarize completed run directories offline")
    args = p.parse_args()
    if args.report:
        return report(args.report)
    if args.rounds < 1:
        p.error("--rounds must be positive")
    out = ROOT / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    out.mkdir(parents=True)
    print(out, flush=True)
    tags = Moves().tags + list(ALONG)
    rng = random.Random(113)
    with (out / "rows.jsonl").open("w") as f:
        for i in range(args.rounds):
            for probe in args.only:
                arms = ["live", "repeat", "omit", "swap"] if probe in COMPARE else ["live"]
                rng.shuffle(arms)
                for arm in arms:
                    row = trial(probe, arm, tags, out, args.live)
                    print(json.dumps(dict(row, round=i+1)), file=f, flush=True)
                    print(i+1, probe, arm, row.get("reply", row["request"][:8]), flush=True)


if __name__ == "__main__":
    main()
