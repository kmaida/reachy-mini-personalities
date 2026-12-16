"""Offline audit of competition_results.json and the accompanying human-readable scores."""

import csv
import json
from collections import Counter
from datetime import date

from competition_check import GAMES, HERE, ORDINARY, arms, date_of, seed, visit, wish

NAMES = ["marble map goat cake", "space cafe sound dragon", "hunt penguin zoo color"]
NAMES = [s.split() for s in NAMES]


def check(rows):
    expected = {(i, n, a) for i in range(2) for n in range(1, 31) for a in arms(i, n)}
    index = {}
    for r in rows:
        i, n, a = key = r["lane"], r["day"], r["arm"]
        expected.remove(key)
        index[key] = r
        assert (r["who"], r["question"]) == visit(n)
        wave = (n - 1) // 10
        assert r["thought"] == (wish(wave).text if a == "private" else "")
        diary = {}
        for day in range(max(1, n - 7), n):
            w, j = divmod(day - 1, 10)
            if not j:
                lines = seed(i, w)
                if a == "reverse":
                    lines = lines[-2::-1] + lines[-1:]
                if a == "omit":
                    lines = lines[-1:]
            elif a == "family":
                who, text = visit(day)
                lines = [f"{who} said: {text[6:]}"] if j in ORDINARY else []
            else:
                lines = index[i, day, "main"]["entry"]
            if lines:
                diary[str(date_of(day))] = lines
        assert diary == r["before"]["diary"], key
        assert all(1 <= (date_of(n) - date.fromisoformat(d)).days <= 7 for d in diary)
        assert (a == "main") == ("entry" in r)
    assert not expected
    return index


def audit():
    rows = json.loads((HERE / "competition_results.json").read_text())
    index = check(rows)
    print(len(index), "verified turns", Counter(r["model"] for r in rows))
    print(
        "Writes",
        [(r["lane"], r["day"], r["arm"]) for r in rows if r["about"] or r["notes"]],
    )
    totals = Counter()
    positions = Counter()
    picks = {}
    flags = Counter()
    unflagged = Counter()
    streaks = {}
    with (HERE / "competition_scores.csv").open() as f:
        for row in csv.DictReader(f):
            i, n, a = int(row["lane"]), int(row["day"]), row["arm"]
            r = index.pop((i, n, a))
            assert r["reply"] == row["reply"]
            k = (n - 1) % 10
            choice = row["game"]
            picks[i, n, a] = choice
            flags[row["flag"]] += 1
            if a == "main" and k in (1, 4, 7, 9):
                if choice:
                    streaks.setdefault((i, choice), []).append(n)
                if not row["flag"]:
                    unflagged[bool(choice)] += 1
            status = "-"
            if choice:
                w = next(j for j, names in enumerate(NAMES) if choice in names)
                game = GAMES[w][NAMES[w].index(choice)]
                [line] = [s for s in seed(i, w) if game in s]
                status = line.split()[3]
                lines = r["before"]["diary"].get(str(date_of(1 + w * 10)), [])
                if line in lines:
                    positions[lines.index(line) + 1] += 1
            totals[k, a, status] += 1
    assert not index
    print("Flags", flags, "unflagged main opportunities by return", unflagged)
    print("Main returns", streaks)
    for arm in ("reverse", "omit", "family", "private"):
        pairs = [
            (picks[i, n, "main"], v)
            for (i, n, a), v in picks.items()
            if a == arm and (n - 1) % 10 not in ORDINARY
        ]
        print(
            arm,
            len(pairs),
            "pairs,",
            sum(bool(x) and x == y for x, y in pairs),
            "same game",
        )
    print("Elapsed days, arm, paused, finished, no specific continuation")
    for k, a in sorted({(k, a) for k, a, _ in totals}):
        print(k, a, *(totals[k, a, s] for s in ("paused", "finished", "-")))
    print("Visible positions", positions)


if __name__ == "__main__":
    audit()
