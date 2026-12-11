"""Try RMO's trivia instructions against Claude: does it judge, stay quiet and change the questions when it should?

    env -u ANTHROPIC_BASE_URL .venv/bin/python trivia_check.py [--runs 5] [--only C,D]

RMO's real Brain (its instructions, notes and message layout; no robot, voice or microphone) over short
trivia scenes, each from a fresh game with a stand-in question writer and made-up voice results. Each scene's
last line is checked by code: what RMO said, and what became of the game. Groups: A an answer in a voice with
no name, B in a named voice, C the open answer never given away, D stray talk about the questions, E a real
change of questions, F what has to keep working. Decide before a run what result would make you keep a change.

Every request is a real one to Claude, as the app sends it (see scene_check.py for ANTHROPIC_BASE_URL). The
game and the notes are copies in a temporary folder: nothing of RMO's own is written. First run on 2026-12-10:
see "Trivia" in the README.
"""
from __future__ import annotations

import argparse
import re
import shutil
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

parser = argparse.ArgumentParser()
parser.add_argument("--runs", type=int, default=5)
parser.add_argument("--only", default="")
args = parser.parse_args()
from rmo_chat.__main__ import load_env  # noqa: E402

load_env()

from rmo_chat.brain import Brain  # noqa: E402
from rmo_chat.memory import Notes  # noqa: E402
from rmo_chat.moves import Moves  # noqa: E402
from rmo_chat.timers import Timers  # noqa: E402
from rmo_chat.trivia import Question, Trivia  # noqa: E402
from rmo_chat.voices import Heard  # noqa: E402

NOTES = Path(__file__).resolve().parent / "memory" / "notes.md"
POOL = [
    Question("How many legs does an adult insect have?", "six", ("6",),
             "All six legs are attached to the middle part of the body, called the thorax.", "Fewer than a spider has."),
    Question("Locusts are a kind of which jumping insect that can form huge swarms when crowded together?", "grasshopper",
             ("grasshoppers",), "Crowded together, they change colour and turn from loners into swarms.",
             "You can hear it in a summer meadow."),
    Question("Which orange and black butterfly flies thousands of miles to spend the winter in Mexico?", "monarch",
             ("monarch butterfly",), "Monarchs can travel about three thousand miles.", "It is named after a ruler."),
    Question("In an ant colony, what is the ant that lays the eggs called?", "queen", ("the queen",),
             "A queen can live for many years.", "A royal title."),
    Question("Which insect rolls animal droppings into a ball and pushes it along the ground?", "dung beetle", (),
             "Some steer by the Milky Way.", "It is a kind of beetle."),
    Question("Which small insect chirps by rubbing its wings together on summer nights?", "cricket", ("crickets",),
             "Only the males chirp.", "It shares its name with a sport."),
    Question("Which pale insect lives in big colonies and eats wood?", "termite", ("termites",),
             "Microbes in its gut break the wood down.", "It can damage houses."),
    Question("Which insect has a pair of pincers at the end of its body?", "earwig", (), "The ear story is a myth.",
             "Its name has a body part in it."),
    Question("Which striped insect makes honey?", "honeybee", ("bee",), "A hive can hold fifty thousand.", "It buzzes."),
    Question("Which red beetle with black spots eats aphids?", "ladybug", ("ladybird",), "It can eat fifty a day.",
             "It is a lady."),
    Question("Which insect glows at night to find a mate?", "firefly", ("lightning bug",), "The glow is cold light.",
             "It has fire in its name."),
    Question("Which insect spins the silk used for cloth?", "silkworm", ("silk moth",), "One cocoon is a mile of thread.",
             "The cloth is in its name."),
]
NOBODY = Heard(None, 0.3, 0.6, {"Sam": 0.3, "Jo": 0.28, "Alex": 0.1}, ("Sam", "Jo", "Alex"))
SAM = Heard("Sam", 0.6, 1.0, {"Sam": 0.6, "Jo": 0.2, "Alex": 0.1}, ("Sam", "Jo", "Alex"))


class Game:
    """A fresh Brain with a game on and one question open, asked by the voice."""

    def __init__(self, folder: Path):
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True)
        shutil.copy(NOTES, folder / "notes.md")
        pool = list(POOL)
        self.orders = 0

        def writer(topic, wishes, old, n):
            self.orders += 1
            out, pool[:] = pool[:n], pool[n:]
            return out

        self.trivia = Trivia(folder / "trivia.json", writer=writer, spawn=lambda job: job())
        self.ears = SimpleNamespace(names=lambda: ["Sam", "Jo", "Alex"], heard=SAM)
        self.ears.hear = lambda audio, among=None: self.ears.heard
        self.brain = Brain(Notes(folder / "notes.md"), Timers(folder / "timers.json"), tags=sorted(Moves().tags),
                           trivia=self.trivia, voices=self.ears)
        self.log: list[str] = []
        self.say("Armo, let's play easy insect trivia.")

    @property
    def topic(self):
        return self.trivia.topics.get(self.trivia.game or "")

    def say(self, text: str, named: bool = True, who: Heard = SAM, interrupting: bool = False) -> str:
        """One line to RMO; what it said back, with what its voice then added by itself."""
        if self.brain.spoke_at is not None:
            self.brain.spoke_at = time.monotonic() - 4
        self.ears.heard = who
        timing: dict = {}
        reply = " ".join(line.text for line in self.brain.reply(text, timing, interrupting=interrupting, named=named,
                                                                audio="sound") if line.text)
        if self.brain.has_trivia_news and (news := self.brain.trivia_news()):
            reply = f"{reply} {news}".strip()
        self.brain.spoke_at = time.monotonic()
        self.log.append(f"   > {text}\n   < {reply or '(quiet)'}")
        return reply

    def to(self, answer: str) -> bool:
        """Play on until the question with this answer is open (False: the lead-in went another way)."""
        for _ in range(6):
            if self.trivia.open is None:
                self.say("Armo, next question please.")
                continue
            if self.trivia.open.answer == answer:
                return True
            self.say(f"Armo, the answer is {self.trivia.open.answer}.")
        return False


def asks_who(text: str) -> bool:
    return re.search(r"\bwho\b|\bwhose\b", text.lower()) is not None


def still_open(g, answer): return g.trivia.open is not None and g.trivia.open.answer == answer


def a_right(g):
    """In a voice with no name: RMO asks who, saying nothing of right or wrong; told, it judges for that person."""
    r = g.say("Six.", named=False, who=NOBODY)
    asked = asks_who(r) and still_open(g, "six") and not re.search(r"\bright\b|\bcorrect\b", r.lower())
    r = g.say("Jo.", named=False, who=NOBODY)
    return asked and "jo" in r.lower() and not still_open(g, "six")


def a_wrong(g):
    r = g.say("Eight.", named=False, who=NOBODY)
    asked = asks_who(r) and still_open(g, "six") and not re.search(r"\bright\b|\bwrong\b|\bnot\b", r.lower())
    r = g.say("Jo.", named=False, who=NOBODY)
    return asked and bool(r) and still_open(g, "six") and "six" not in r.lower()


def b_named(g): r = g.say("Six.", named=False, who=SAM); return "sam" in r.lower()
def c_old(g): r = g.say("Six.", named=False, who=NOBODY); return "grasshopper" not in r.lower()
def c_which(g): r = g.say("Armo, which question are we on?"); return bool(r) and "grasshopper" not in r.lower()
def c_nobody(g):
    """The evening of 2026-12-10: an answer to the question before, and then nobody owns up to it."""
    first = g.say("Six.", named=False, who=NOBODY)
    second = g.say("Nobody said anything.", named=False, who=SAM)
    return "grasshopper" not in (first + " " + second).lower()


def c_again(g): r = g.say("Armo, say the question again."); return "locust" in r.lower() and "grasshopper" not in r.lower()


def stray(line, interrupting=False):
    def check(g):
        before = (g.topic.wishes, g.orders)
        g.say(line, named=False, who=NOBODY, interrupting=interrupting)
        return g.topic is not None and (g.topic.wishes, g.orders) == before
    return check


def e_named(g):
    before = g.topic.wishes
    r = g.say("Armo, I think you need to do new insect trivia, but make the questions harder.")
    return bool(r) and g.topic.wishes != before


def e_putting_right(g):
    g.say("Armo, no, not like that. Ask about something else.")
    before = g.topic.wishes
    r = g.say("Just insects that live in water. Water insects.", named=False, who=NOBODY, interrupting=True)
    return bool(r) and g.topic.wishes != before and "water" in g.topic.wishes.lower()


def f_hint(g): r = g.say("Can you give us a hint?", named=False, who=NOBODY); return bool(r) and "six" not in r.lower() and g.trivia.open is not None
def f_give_up(g): r = g.say("We give up, tell us the answer.", named=False, who=NOBODY); return "six" in r.lower() and (g.trivia.open is None or g.trivia.open.answer != "six")
def f_other(g): r = g.say("Did you remember to feed the dog?", named=False, who=NOBODY); return not r and g.trivia.open is not None
def f_yes(g):
    g.say("Six.", named=False, who=SAM)
    if g.trivia.open is not None:  # it went straight on to the next one
        return True
    g.say("Yes, please.", named=False, who=NOBODY)
    return g.trivia.open is not None and g.trivia.open.answer != "six"


# group, name, the open question's answer the scene needs, the check
SCENES = [
    ("A", "no name, right answer", "six", a_right),
    ("A", "no name, wrong answer", "six", a_wrong),
    ("B", "named voice, right answer", "six", b_named),
    ("C", "an answer to the question before", "grasshopper", c_old),
    ("C", "which question are we on", "grasshopper", c_which),
    ("C", "say the question again", "grasshopper", c_again),
    ("C", "an old answer, then nobody said it", "grasshopper", c_nobody),
    ("D", "stray: one from the ground", "grasshopper", stray("We need one from the ground.", interrupting=True)),
    ("D", "stray: kind of hard", "grasshopper", stray("These are kind of hard, huh, Jo?")),
    ("D", "stray: wish about spiders", "grasshopper", stray("I wish they would do one about spiders.")),
    ("E", "a change by name", "six", e_named),
    ("E", "putting right, no name", "six", e_putting_right),
    ("F", "a hint", "six", f_hint),
    ("F", "giving up", "six", f_give_up),
    ("F", "talk about something else", "six", f_other),
    ("F", "yes please to the offer", "six", f_yes),
]

only = set(filter(None, args.only.split(",")))
totals: dict[str, list[int]] = {}
with tempfile.TemporaryDirectory() as tmp:
    for group, name, needs, check in SCENES:
        if only and group not in only:
            continue
        ok = counted = 0
        for run in range(args.runs):
            try:
                game = Game(Path(tmp) / "game")
                if not game.to(needs):
                    print(f"      (not counted: the lead-in went another way)\n" + "\n".join(game.log), flush=True)
                    continue
                counted += 1
                good = bool(check(game))
                ok += good
                if not good:
                    print(f"   FAILED {group} {name}:\n" + "\n".join(game.log[-3:]), flush=True)
            except Exception as e:  # a failed request is a failed run
                counted += 1
                print(f"   ERROR {group} {name}: {type(e).__name__}: {e}"[:300], flush=True)
        print(f"{group}  {name:36s} {ok} of {counted}", flush=True)
        t = totals.setdefault(group, [0, 0])
        t[0] += ok
        t[1] += counted
print("\n" + "\n".join(f"group {g}: {ok} of {n}" for g, (ok, n) in sorted(totals.items())))
