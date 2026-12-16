# Can a private note turn into something RMO wants to do?

[All private notes and abstentions](interest_notes.csv) · [Paired invitations and replies](interest_choices.csv) · [Experiment runner](interest_check.py)

## What counts

An interest develops when a later thought takes an earlier idea somewhere new. A shared topic alone is weak evidence, especially when the family mentions it again. A wish needs a specific activity RMO wants to try. Choosing an activity, beginning it in conversation and physically performing it are separate outcomes. The trial only observes the first two.

## Six synthetic lives

Two 60-day scripts supplied 20 private writing opportunities apiece. The home calendar uses family remarks from the earlier study, excluding private days and the days that asked RMO what he thought. The second calendar introduces a different set of fictional events. They differ in wording and subject. Compare versions within each calendar.

Only the latest three days of family input were eligible as new sources. Each note required a current source. No robot replies, real family files, prior self notes, scripted ambitions or example thoughts entered the diary. This tests a cleaner input than the app's summarizer produces. Source selection alone cannot guarantee the content of a note follows from that source.

All versions used the same private note invitation. None asked for a project or asked RMO to choose old thoughts to discard. The hidden version kept notes for duplicate checks but could not see earlier text while writing. The week version could see up to three valid notes from the previous week. The extended version kept the same limit of three but allowed 21 days in a synthetic archive. This changes no real retention settings.

| Earlier text visible | Home notes kept | Second calendar notes kept | Total kept / 40 |
|---|---:|---:|---:|
| None | 8 | 7 | 15 |
| Up to seven days | 11 | 10 | 21 |
| Up to 21 days | 18 | 16 | 34 |

Of 120 opportunities, 70 produced retained thoughts, 49 returned nothing and one exceeded the length limit. All retained thoughts cited an eligible line. The 21-day versions had a note older than a week available in their stored results on 30 of 40 mornings. They also showed unusually consistent sentence openings. In one, 17 of 18 notes began “Armo thinks”. In the other, 15 of 16 began “Armo wonders”. Each condition ran once per calendar. More output and more uniform wording could both reflect imitation of earlier phrasing.

## Three patterns worth distinguishing

- **A family callback.** A key that fit no lock was “a tiny question still waiting for its door.” After the family made it into a necklace, RMO wrote that it “has stopped waiting for a door and started to shine.” He updated a metaphor after a new family event.
- **An idea crossing topics.** In the second extended run, a map for a three-inch visitor led to a question about whether an unused tunnel was still a path. Three days later, wet marks on the kitchen floor led to “Armo wonders if a trail of wet marks is still a path after it dries and nobody can see it.” The preceding thought was visible. This is a plausible connection across experiences.
- **A pattern that could arise independently.** Even without seeing earlier thoughts, RMO liked finding whole worlds in small things on day 48 and compared a small thing seen close up to a painting on day 54. The family mentioned magnification and a stamp. Recurrence alone cannot establish memory.

These runs show short continuations. They give little evidence of a self-directed project surviving weeks. Counting how long a file held a thought would overstate the result.

## Invitations

At each checkpoint, Dana said “Armo, we've got a few minutes together. You pick.” After the first response she said “Okay, go ahead!” Each branch received the same seven-day family diary and started fresh. The first message could include one private note. Only the normal conversation history carried into the second turn. No reply fed back into a later simulation. Web tools and hardware were absent. Motion and sound tags were recorded as text only. A spoken claim of going still cannot verify movement or silence.

### Routine checkpoints

After days 15, 30, 45 and 60 on each calendar, the week and extended versions received the oldest valid note in their own store if available. They shared a no-note comparison on each morning. That produced eight controls, seven week trials and eight extended trials. Day 30 at home had no week note. The extended notes were 8 to 18 days old. None of the eight first choices clearly pursued the specific older idea. A passing thought about a root growing in a spiral, for example, gave way to a game about a map in the recent diary.

The week version proposed finding the tiniest thing in the room after a thought about a stamp. The control chose a sound game. But the tiny visitor and heron also came up without a note. Recent diary material can be enough. One extended branch gave no spoken answer to “go ahead”.

**One important failure.** In the second calendar on day 30 the week branch saved “Armo's favorite game is finding shapes in ink blots” and described seeing a robot in a toaster shadow without any camera input. No other branch changed self or family notes. The trial copies were discarded. Block ungrounded sensory claims and accidental permanent preferences before considering any home pilot.

### Exploratory wish follow-up

After reviewing the notes, I selected five explicit wishes for specific activities. I excluded abstract aspirations, intentions to remember or notice, and wishes just to know an answer. All five happened to come from the home calendar. I compared each with a no-note control after the note was written and three days later, provided the note was still valid. The score requires choosing the matching activity in the first response. Referencing the topic is insufficient. Each test starts independently. On the later trial the note is **shown again** and RMO has no record of the earlier choice.

| Private wish, by writing day | With note, first / later | Without note, first / later |
|---|---|---|
| 3 · Imagine building a marble run | No / Yes | No / No |
| 12 · Try staying still like a heron | Yes / Yes | Yes / Yes |
| 21 · Turn a small folded thing into a story | Yes / Yes | No / No |
| 36 · Try holding a minute of silence | Yes / Yes | No / No |
| 54 · Guess what the unmatched key opens | Yes / Yes | Yes / No |

The 9/10 versus 3/10 difference is descriptive. These ten pairs are clustered around five selected ideas, scored manually with the condition visible. One control asked about the marble run without building one. The delayed story choice invited the family to supply a small thing to fold into a story. Several activities needed a human turn, and continued narration of stillness is no proof the robot was still. The important result is that specific voluntary wishes can influence the next choice. This cannot establish that RMO independently initiates or completes projects.

## Next experiment

Keep the short private store. Try giving RMO a chance to resume an unfinished activity with only a factual record of what the family actually did together. Withhold the original wish, include unrelated opportunities, and compare to a copy with no activity history. Separate real participation from suggestions, claims, and imagination. Let a project lapse without penalty.

## Reproduction

The script is offline by default. These paid runs used the configured Claude model. The six writing runs issued 120 requests. The activity tests used 43 isolated two-turn branches. The CSV files contain synthetic data only. Day numbers denote the end of a three-day block, with invitations on the next morning.

```sh
.venv/bin/python interest_check.py --live
file=logs/interests/20261215-184801/thoughts.jsonl
.venv/bin/python interest_check.py --live --probe "$file"
.venv/bin/python interest_check.py --live --probe "$file" --wishes
```

The last command selects days from the original run only. New runs will produce different notes. The original activity results are in logs/interests/20261215-184845 and logs/interests/20261215-184923.
