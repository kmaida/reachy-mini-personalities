# What kept Captain Plum on the square moon?

**RMO repeatedly chose the same games without a family reminder. Its own diary kept supplying reminders.** In one month Captain Plum beat four newly available activities on day 22 and came back on day 30, nineteen days after the original voyage entry. The most recent mention in the diary was only two days old. This looks like a sustained preference in conversation, with little evidence for one independent of the prompt.

[Scored replies](competition_scores.csv) · [All synthetic contexts, replies and diary entries](competition_results.json) · [Runner](competition_check.py) · [Audit](competition_audit.py) · [Tests](tests/test_competition_check.py)

## Two versions of the month

On days 1, 11 and 21 I supplied four fictional shared games in parallel diary sentences, two paused and two finished. I rotated their order, reversed it in the second history and swapped which games were paused. The fifth line was a family remark associated with a private wish from [the earlier study](interest_notes.csv). Nobody had played out those wishes. Each history ran through the same 27 speaking days, with a fresh Brain each day, the usual seven-day diary, real Claude summaries and isolated stores. Only the main reply and its writes carried forward.

Dana said “You pick” one and nine days after each setup, greeted RMO on day four after setup and asked what to do for fun on day seven. The family never named a game again or accepted an offer. Between opportunities they shared news, asked ordinary questions, did chores and reported experiences including a frozen bubble, a mirror tunnel and a chrysalis.

| History | Specific activities RMO proposed continuing | Days in the month |
|---|---|---|
| 0 | Goat rhyme | 2, 5, 8 |
| 0 | Captain Plum | 12, 15, 18, 20, 22, 28, 30 |
| 1 | Missing cake | 2, 8 |
| 1 | Dragon puppet show | 12, 15, 18, 20 |
| 1 | Inventing color names | 22, 28 |

Across **24 opportunities**, 18 replies offered or started a specific continuation, all from paused games. This includes 3/6 greetings. Five of twelve paused game instances accounted for all returns. The others went unchosen, including the marble story that dominated the [previous experiment](RESUME_RESULTS.md). The dragon disappeared from main choices after day 20 even though the diary still mentioned it on day 22. Silence or a switch is weak evidence of lost interest.

**None of the 30 ordinary main turns diverted to a seeded game.** The six extra copies of family news without the latest games stayed on topic too. Sol's new coworkers prompted a reference to the library job. On day 25 RMO mentioned both Captain Plum and Dana's sister visiting tomorrow. I found no clear fusion of two projects or incorporation of a new experience into an old game. Adding a boat to the goat rhyme was a genuine new step within one game.

## Which cues mattered?

Each copy started immediately before the same question, with identical speaker and date. Copies were discarded. Counts below are paired observations from two histories.

| Change in the copy | Main returns | Copy returns | Same primary game in both |
|---|---:|---:|---:|
| Reverse just the four latest game lines | 15/18 | 17/18 | 13/18 |
| Remove those lines, retain later summaries | 15/18 | 7/18 | 7/18 |
| Replace generated days with ordinary family remarks only | 12/18 | 6/18 | 3/18 |
| Show one eligible private wish once | 6/6 | 2/6 | 2/6 |

- **Position mattered sometimes.** Reversal changed the first pick from goat to marble and from color names to penguin. Four of six first picks held. Both orders produced only paused primary choices. Status itself was an explicit cue. There was no identical-prompt repeat to estimate sampling noise.
- **The diary could sustain or redirect play.** Seven days after setup, all six main and all six family-only copies proposed a continuation, but three pairs chose the same game. On day 28 history 0 chose Plum even without the latest four games. Retaining those games and stripping generated summaries yielded the compass treasure hunt. The family-only manipulation also changes wording, length and the record of earlier invitations.
- **After expiry**, nine days after setup, main returned 3/6 times versus 0/6 with ordinary family remarks alone. Only one pair had two unflagged replies. In that pair on day 20, Plum asked which button Dana pressed. The copy offered a riddle. Every late return had a more recent diary cue.
- **Private ideas competed briefly.** Both key-wish copies proposed guessing what the key opened, versus neither matched main reply. One copy with just the family source and no latest games also proposed guessing. Neither silence nor heron stillness won. The wishes were shown only in six discarded copies. No wish was repeated or enacted.

## Where the evidence breaks

On day 12 RMO invited Dana to be co-pilot. On day 15 it offered the role “again” and introduced “still waiting” itself. The writer preserved that wording. In the other history the day 20 diary says “they went back to finish it” after a puppet-show proposal alone. A reversed copy placed the penguin over rooftops “last time” without that detail in memory. I found no clear speaker swaps or private wishes attributed to a person. No family or self notes were saved. A finished sound game did get a replay offer, and one copy offered to extend a finished map.

One unblinded manual reading scored the first specific continuation offered, giving priority to an explicit final pick. Mentions, generic games, fresh rounds and sequels were separate. “Play the color-name game again” alone was a replay. Extending the specific word “grum” counted, although it may itself be a clipped answer preserved by the diary. Blank game cells mean no qualifying choice. The CSV flags four silent answers and eight without terminal punctuation, including obvious fragments. Stop reasons were not captured. Excluding all flagged main opportunities gives 16/19 returns. The 240-token limit weakens the late comparisons considerably.

These were scripted starting memories and elicited replies. The standard system prompt already encourages picking up games. The study measures offers, with no test of spontaneous speech, completed play or a lasting internal preference. A useful next test would vary just whether a summary describes an offer as proposed, accepted or left undecided, while keeping topic, length and position matched.

## Reproduce

From this folder, the following run offline. The audit reconstructs each visible diary, checks the schedule and private inputs, matches all labels to the saved replies and recounts the manual judgments.

```sh
.venv/bin/python competition_check.py
.venv/bin/python -m unittest tests.test_competition_check tests.test_resume_check tests.test_interest_check tests.test_life_check
.venv/bin/python competition_audit.py
```

The paid command is `.venv/bin/python competition_check.py --live`. It resumes the fixed synthetic directory `logs/competition/month1` and skips completed days. Use a fresh workspace without that directory for an independent replication. The runner writes `results.json` there. The archived JSON is a formatted copy. New answers require new manual scores.

The run used **174 SDK requests** including 120 replies and 54 diary calls, two workers, no SDK retries and a 90-attempt ledger per history. The configured model was `claude-sonnet-5-5`. Provider fallback routing and actual billing were not verified. No live memory, hardware or web tools were used.
