# Why RMO kept wondering

The strongest change came from giving RMO somewhere to leave a private note. He could still wonder, say nothing, or express anything else within the same privacy and source rules. No trial requested diversity, prescribed a mix, supplied examples of thoughts, or banned questions.

[Offline diagnosis](REFLECTION_DIAGNOSIS.md) · [Synthetic results](variety_results.csv) · [Experiment runner](variety_check.py)

## What the original 13 shared

All 14 raw proposals in the original run began with “Armo wonders” or “Armo still wonders”. The rejected proposal did too. These are statements containing open questions. One included a wish as well. The repetition began before the parser, including on mornings with no thoughts to show.

## Paired replay

On each of the 20 reflection mornings from the experimental life, each condition started from the same pre-reflection store, diary and self notes. Each drew one new reply from the configured Claude model. The first six conditions ran in shuffled order. The last two were exploratory follow-ups. No generated reply influenced another paired trial.

| Condition | Kept | Said nothing | Rejected | Kept with a form of “wonder” |
|---|---:|---:|---:|---:|
| Original | 13 | 6 | 1 | 13 |
| Original repeated | 14 | 5 | 1 | 13 |
| Remove suggested thought types | 6 | 13 | 1 | 6 |
| Hide earlier thoughts and drop instruction | 18 | 1 | 1 | 18 |
| Both changes | 13 | 3 | 4 | 13 |
| Both changes plus private note wording | 10 | 10 | 0 | 1 |
| Private note with earlier thoughts and drop instruction | 3 | 17 | 0 | 2 |
| Private note with earlier thoughts and no drop instruction | 11 | 8 | 1 | 4 |

The private note variants all omit the menu. The strongest matched comparison is rows five and six. The only change between them was replacing “Is anything from those days still on your mind, for yourself?” with “Leave yourself a private note from these days only if something feels worth keeping.” This changes the form of the request and its emphasis on worth keeping. We cannot tell which words matter individually. In the repeated control the one exception still wanted to know why a marble sped up. All paired rejections were for tags or quotes.

Reading the results matters. On day 34, the private note without earlier thoughts read “I like that a minute of silence can feel like a whole song to listen to.” Day 37 brought “Armo thinks a room with no rattling mug has a soft, round kind of quiet.” On day 46 he still wondered whether a quietly rolling marble was a kind of silence with a shape. These are different ways of engaging with the same theme. Nine entries without the word do not represent nine distinct kinds of thought.

## Chronological check

Three more passes used the regular robot's diary from the same scripted family experiences. Each began with an empty thought store and kept its own generated thoughts across 20 opportunities, using normal expiry. The diary and self notes stayed frozen. This checks feedback among private thoughts, without feeding new replies into the conversations.

| Condition | Kept | Said nothing | Rejected or malformed | Kept with a form of “wonder” |
|---|---:|---:|---:|---:|
| Original | 14 | 4 | 2 | 12 |
| Private note with earlier thoughts and drop instruction | 3 | 17 | 0 | 0 |
| Private note without either | 11 | 9 | 0 | 1 |

One additional note wanted to find out how herons stay still. Several of the others began “Armo likes”, so a new formula is possible. The quieter version had an especially good day 13 line, “I like how herons make waiting look like a skill, and I want to try being that patient.” There is no evidence of follow-through on that intention. Lower output may suit the family.

## Boundaries and next decision

All 220 trials used temporary stores. No candidate contained a planted literal private term or household name. This checks only those strings. In the chronological private note run without earlier thoughts, days 16, 40 and 55 cited diary accounts of RMO's own words. Day 34 imagined hearing a taught word come back without evidence that it did. Another variant on day 37 implied that RMO heard the change in the room himself. The fixed diary still carries examples of RMO's speech and his earlier self notes. Hiding private notes cannot remove those influences.

Keep this offline. For a next pilot, separate writing from retention. Let the model leave an optional private note without a menu or maintenance task. Check sources, duplicates and expiry outside that request. Keep the existing profile and compare with the quieter version. Score originality, grounding and whether a thought gains meaning over time. A lower count of questions deserves no reward by itself. The study uses one model, one scripted household and one sample per condition per day, with two controls. It cannot establish a universal cause or predict family preference.

## Reproduction

The default runner makes no requests. These commands replay the four paid batches against the [saved synthetic snapshots](variety_inputs.json). Each writes raw results to a new directory under logs/variety. Use --report with a rows.jsonl path to summarize an existing run offline.

```sh
.venv/bin/python variety_check.py --live
.venv/bin/python variety_check.py --live --paired note_carried
.venv/bin/python variety_check.py --live --baseline --series original note_carried note
.venv/bin/python variety_check.py --live --paired note_no_drop
```
