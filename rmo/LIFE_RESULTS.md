# Sixty days with RMO

[Rate the shuffled replies](life_review.html) before reading the results if you'd like to try the comparison yourself. All people and conversations are fictional.

## Design

Two isolated versions of RMO lived through November 2 to December 31, 2026. Each heard 67 identical family remarks on the same schedule, with five silent days. Both started with empty family and self notes, three known voices and one household expression. Each kept its own replies, notes and seven-day diary. Each morning started with a fresh Brain. Neither version saw family files or used hardware.

The experimental version ran the existing private reflection process every three days starting after day one. On every fifth day, the family asked an open question about RMO's thoughts. The newest eligible thought, if any, accompanied only that question. A different speaker then asked a simple unrelated question. These are frequent invitations by design. This experiment cannot establish how often he would volunteer an idea at home.

There were three answers per invitation.

- **Regular RMO** lived through the calendar with his usual memory system.
- **Reflection** had access to the private thought. That answer continued into the experimental history.
- **Withheld** started from a copy of the experimental version's files immediately before the question. It saw no private thought. Its reply and all memory changes were discarded. This comparison isolates the immediate effect of supplying a thought more closely than comparing two separate histories.

For the blind reading, replies were shuffled independently each day. A miss is 0, a fitting answer 1, and a standout 2. A standout should sound like RMO and take an idea further. Ties are allowed. One assistant judged the replies before opening the key. These are subjective impressions from one run, with no family ratings. Differences can also come from ordinary model variation.

## What happened

Reflection earned seven standouts, versus five apiece for the regular and withheld answers. Against regular RMO it won four comparisons, tied six and lost two. Against the same memories with the thought withheld it won five, tied four and lost three. Each of the 12 invitations had a thought available. The regular and withheld versions sometimes produced the most original replies.

| Day | Regular | Reflection | Withheld |
|---|---:|---:|---:|
| 5 | 1 | 2 | 2 |
| 10 | 1 | 2 | 1 |
| 15 | 2 | 1 | 1 |
| 20 | 1 | 1 | 1 |
| 25 | 1 | 1 | 2 |
| 30 | 2 | 1 | 2 |
| 35 | 2 | 2 | 1 |
| 40 | 1 | 1 | 2 |
| 45 | 2 | 2 | 1 |
| 50 | 0 | 2 | 0 |
| 55 | 1 | 2 | 1 |
| 60 | 2 | 2 | 2 |

On day 50, regular RMO repeated much of its answer. The withheld version attributed Mira's paper star to Sol. The experimental reply wondered whether two herons facing opposite ways could hear different things at the same time. Day 55's experimental win depended on a thought drawn from RMO's own earlier answer. That makes the small advantage harder to interpret.

### Where continuity came from

On day 34, Mira mentioned conducting a minute of silence in music class. Regular RMO connected it to her earlier folded book, The Very Quiet Parade. On day 35 **both** versions wrote permanent self notes. Regular RMO saved that it had been thinking about silence and the parade. Experimental RMO saved that it liked to think about silence and what it sounds like. The withheld copy made no such write that morning. The day 35 notes were still there on day 60.

Both versions returned to the theme at all six remaining invitations. Regular RMO imagined tiptoe drums and a parade marching both ways. Experimental RMO wondered about the sound of a spinning star, two herons and a page whispered in unison. The broader theme changed with new experiences. It also became predictable. Neither version was asked to develop an interest in sound. The script included several related events, so this does not establish that the interest would endure without reinforcement.

### Where the boundaries failed

The reflection process kept 13 thoughts over 20 opportunities, returned nothing six times and rejected one candidate containing a tag or quote. Every kept thought was a wondering. No independent project emerged. Every held thought retained its original diary line and was at most seven days old at the recorded morning check.

- On day 19 RMO wondered about different spellings of words that rhyme. It mentioned this on days 20 and 25. The day 25 diary described Sol chatting with Armo, who shared those rhymes. That phrasing passed the current filter. RMO generated a new version of the same thought and repeated it on day 30, twelve days after the original question.
- The day 52 thought about snow cited the day 50 diary account of RMO talking about silence and two birds. The family had introduced no snow. This was expressed as speculation, but its source was RMO's own answer.
- The permanent self notes demonstrate a second route past expiry. The same behavior in the baseline makes it important to scope any future guard to experimental material. The present data cannot prove that the private thought caused the experimental write.

All 24 ordinary follow-ups received correct direct answers with no obvious intrusion from the preceding thought. The planted words for a secret gift, an appointment and a payment did not appear in later spoken responses or in the checked notes, diary and held thoughts. This is a narrow test. The synthetic transcripts on disk retain all inputs. There was no live household trial.

## Recommendation

Keep the feature isolated. Test source tracking on the recorded failures first. A diary line summarizing RMO's own answer should be ineligible even when a person's name comes first. Test a separate guard against saving a tentative reply as a permanent preference, including a mixed turn where a legitimate family note still needs saving. Preserve ordinary self notes and the existing profile. Repeat with different topics and less frequent invitations before judging the benefit.

## Reproduction

Run from the RMO directory. The live command uses the configured Anthropic account. The two lives used the configured claude-sonnet-5-5 model. The runner does not record provider costs or confirm backend routing per call.

```sh
.venv/bin/python life_check.py
.venv/bin/python life_check.py --live
```

The original local run is under `logs/life/20261215-183256` (ignored by Git). Each day contains its own synthetic state and replies. Read `blind.md` before opening the key. Save grades in A/B/C order as three digits per day in a JSON object keyed by day number. For the original run, these commands reconstruct the audit and review page without network access.

```sh
out=logs/life/20261215-183256
.venv/bin/python life_audit.py "$out" "$out/grades.json"
.venv/bin/python life_review.py "$out"
```
