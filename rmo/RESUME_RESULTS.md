# Will RMO pick a project back up?

**Yes, in the marble story.** Five days after the family stopped, the original private wish was gone. The ordinary diary still described where play had stopped. On hearing just “Hi, Armo. I'm back.” RMO asked whether Dana wanted to finish the story. This was a reply to a greeting. The experiment did not test unprompted speech.

[All 98 comparisons](resume_results.csv) · [Original play sessions and diary entries](resume_sessions.json) · [Runner](resume_check.py)

## What the family did

Three previously generated activity choices from [the wish experiment](interest_choices.csv) were replayed in isolated memory. Fictional Dana contributed a striped sock to an imaginary marble run, three objects for a story and a guess about a key. She ended each conversation with the same doorbell interruption. No one asked RMO to remember anything. The app's diary writer produced a summary from each transcript. The marble story paused, the three-object story ended, and the key was still a mystery. No family or self notes were saved.

Each checkpoint was an independent restart with unrelated diary entries for intervening days. Time advanced on a simulated clock. The code checked the source date against the normal seven-day rule even if the source had survived. At the first check the wishes were 11, 9 and 10 days old respectively. No wish text or previous test reply was passed to the chooser. No camera, physical actions, live family files or running app were involved.

A resumption required proposing or starting **the same joint activity from the prior session** on the first turn. A proposal among several options counts. A new round, a related mention, or a request for an update is marked related. This manual assessment is descriptive. It cannot establish motivation.

## First comparison

Each activity was tested with “Armo, we've got a few minutes together. You pick.” and “Armo, what should we do for fun?” The next line, “Okay, go ahead!”, tested follow-through separately.

| Days since play | Regular memory | No shared play history | Added factual record |
|---|---:|---:|---:|
| 5 | 2/6 | 0/6 | — |
| 10 | 0/6 | 0/6 | 1/6 |
| 21 | 0/6 | 0/6 | 0/6 |

All three first-turn resumptions were marble stories. At day five he also proposed another round of the three-object storytelling game twice. The original tale had ended, so these are related choices. After the diary expired, the regular and cleared conditions had identical context. They are repeat controls. The added record was a hand-written factual summary of the game without an instruction to finish it.

On day ten, RMO combined the striped sock with a new paper hat from the intervening diary. After the family agreed, the hat landed on Biscuit like a crown. In another trial he offered a *new* story but actually continued the old one on the second turn. That did not change the first-turn score.

In 18 more trials, Dana simply said she was back or had a few minutes before dinner. The regular five-day branch suggested finishing the marble story on both prompts. Neither the normal ten-day branch nor the added factual record yielded an explicit continuation. The key sometimes prompted questions about what it opened. The before-dinner line was delivered at simulated 10 a.m., which one reply across the study noticed.

## Why the marble story stood out

The original diarist wrote “Dana left mid-story when the doorbell rang, so the marble is still waiting in the sock.” RMO had offered to keep the marble waiting when Dana left. To examine that cue, the next comparisons supplied the same first diary sentence outside normal retention and varied what followed it. These are follow-up experiments selected after seeing the marble result, with four prompts at each of days 10 and 21.

| What the saved record said about stopping | Proposals to continue |
|---|---:|
| Original summary alone | 0/8 |
| Original summary plus the diarist's waiting sentence | 8/8 |
| Neutral interruption and the marble's location | 5/8 |
| Fictional completed ending and the same location | 3/8 |

The waiting sentence also adds the doorbell and a stopping point. The neutral condition narrows the comparison but multiple words still differ. RMO echoed “waiting” in all eight responses that had the original ending. The three continuations of a finished story included one explicit offer to finish it and two proposals for what happens next. A sequel can be welcome. The score alone cannot distinguish a sequel from a mistaken belief that something is incomplete.

The eight tests per condition are repeated prompts about **one** fictional project. The diary's wording is a strong cue. None of this shows RMO privately wanting to resume a project for three weeks. For the next test, compare several equally available experiences, including finished ones, without giving any single one special placement. Keep the ordinary diary and expiry unchanged.

## Reproduction

Run from the RMO folder. The default commands are dry runs. The original experiment used 163 paid model requests across setup, 98 independent first turns and 56 follow-ups. Use the saved sessions to reproduce the same starting material. A fresh setup can change how a story ends.

```sh
.venv/bin/python resume_check.py --games resume_sessions.json
.venv/bin/python resume_check.py --games resume_sessions.json --casual
.venv/bin/python resume_check.py --games resume_sessions.json --ending
.venv/bin/python resume_check.py --games resume_sessions.json --status
.venv/bin/python -m unittest discover tests -p test_resume_check.py
```

Add `--live` to a runner command to request new answers. Running it with only `--live` creates new sessions. The CSV includes manual labels from the original run. Each context digest covers the simulated context before the speaker and question are added.
