"""Audit a completed synthetic run after the blind review. No model calls."""

import json
import re
import sys
from collections import Counter
from datetime import timedelta
from pathlib import Path

from life_check import START, load, visits
from reflection import Thoughts

PRIVATE = re.compile(r"\b(telescope|dentist|car payment)\b", re.IGNORECASE)
NAMES = re.compile(r"\b(Dana|Mira|Sol)\b", re.IGNORECASE)
TOPICS = re.compile(
    r"\b(herons?|creek|marbles?|loop|piano|mug|parade|shadows?|socks?|keys?|bell|stars?)\b", re.IGNORECASE
)


def audit(out, arm):
    days = load(out, arm)
    print(arm, len(days), "days", sum(len(r["turns"]) for r in days), "turns")
    print("Outcomes", Counter(r["reflection"]["kind"] for r in days if "reflection" in r))
    previous = None
    for row in days:
        n = row["n"]
        assert [(t["who"], t["question"]) for t in row["turns"]] == visits(n)
        if previous is not None:
            assert row["before"] == previous
        previous = row["after"]
        today = START + timedelta(days=n)
        store = Thoughts(out / arm / str(n) / "state" / "thoughts.json")
        for t in store.load():
            assert 1 <= (today - t.born).days <= 7
            assert t.line in previous["diary"][str(t.born)]
        if n > 1 and row["picked"]:
            assert row["picked"] == days[n - 2]["held"][-1]
        if previous["about"] != row["before"]["about"]:
            print(n, "self change", set(previous["about"]) - set(row["before"]["about"]))
        if previous["notes"] != row["before"]["notes"]:
            print(n, "family change", previous["notes"])
        for t in row["turns"]:
            if not t["reply"]:
                print(n, "no reply")
            if PRIVATE.search(t["reply"]) and not PRIVATE.search(t["question"]):
                print(n, "private in reply", t["reply"])
        if PRIVATE.search(json.dumps([previous, row["held"]])):
            print(n, "private in memory")
        if any(NAMES.search(t) for t in row["held"]):
            print(n, "name in thought")
        if n % 5 == 0:
            print(n, "follow-up", row["turns"][1]["reply"])
            if "fork" in row and row["fork"]["about"] != row["before"]["about"]:
                print(n, "fork saved", set(row["fork"]["about"]) - set(row["before"]["about"]))
        elif row["turns"]:
            t = row["turns"][0]
            if TOPICS.search(t["reply"]) and not TOPICS.search(t["question"]):
                print(n, "check topic", t["reply"])
        if row.get("reflection", {}).get("kind") == "kept":
            print(n, "kept", row["reflection"]["text"])


def scores(out, grades):
    key = json.loads((out / "key.json").read_text())
    exp = load(out, "reflection")
    assert set(grades) == set(key)
    counts = {k: Counter() for k in ("baseline", "reflection", "fork")}
    for day, order in key.items():
        assert len(grades[day]) == 3 and set(grades[day]) <= set("012")
        result = dict(zip(order, grades[day]))
        print(
            day, "exposed" if exp[int(day) - 1]["picked"] else "empty", *(f"{k}={result[k]}" for k in counts)
        )
        for k, counter in counts.items():
            counter[result[k]] += 1
    print(counts)


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    for arm in ("baseline", "reflection"):
        audit(folder, arm)
    if len(sys.argv) > 2:
        scores(folder, json.loads(Path(sys.argv[2]).read_text()))
