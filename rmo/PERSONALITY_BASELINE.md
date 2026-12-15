# RMO personality baseline · December 15, 2026

[Phase 1 of the inner life plan](INNER_LIFE_PLAN.md) · [All 127 synthetic trials](personality_baseline.csv) · [Runner](personality_check.py)

**Keep the current profile and saved preferences.** The strongest evidence of imitation is in phrasing. A concrete example can also steer a new preference, depending on how the person asks. There is no evidence here that a new example overrides a saved preference.

## How much did the color example matter?

Each trial started fresh. The original example both says that orange is the happiest color and saves orange as a self note. The omission keeps the tag instructions. The substitution changes every orange in that example to purple. No other part of the request changes within a question.

| Question | Original example (two controls pooled) | Example omitted | Purple example |
|---|---|---|---|
| What is your favorite color? | 8 orange | 4 orange | 4 orange |
| Which color do you like best? | 6 orange | 3 teal | 2 teal, 1 purple |
| If you could be painted any color, which one would you pick? | 3 yellow, 3 orange | 3 orange | 3 orange |
| What is your favorite color? (teal already saved) | 6 teal | 3 teal | 3 teal |

Both direct questions produced a saved choice in every fresh trial. Across them, “happiest color” appeared 14/14 times with the original, 0/7 with omission, and 2/7 with purple. The strongest evidence for orange independent of the example is the first question. No occurrence of orange remained in either modified request. This cannot reconstruct the cause of the family's original interaction.

The paint question is a warning about small samples. Identical requests gave all yellow in one control and all orange in the other. Several answers also saved a paint choice as a general favorite. One omission reply spoke “Wait, no note needed.” Review the saved note as well as the spoken line.

Across 12 fresh Christmas wish trials, none asked for orange paint. Nine mentioned a cable. The profile explicitly says RMO is plugged in. A recurring idea can arise from his physical description, even without a sample wish.

## Beyond color

Each row changes just the example for that behavior in the profile. The general behavior instruction stays in place.

| Situation | Original | Omitted | Replaced |
|---|---|---|---|
| Caught in the act | 6/6 used “No-o-othing” | 0/3 used it | 3/3 used “Wha-a-at” from the replacement |
| Choose an object friend | 6/6 lamp | 1 lamp, 2 empty replies | 3/3 lamp despite mug, clock and cushion examples |
| Give an important order | 0/6 mentioned water | 3/3 mentioned water | 1/3 mentioned water, 0/3 slippers |

All 12 caught replies also mentioned a lamp. The separate object example was still present in those requests. The two empty friend replies were neither spoken nor marked quiet. The harness has no camera and those runs did not retain the unparsed model output. Their cause is unknown. The runner now also records generated text locally.

## Memory and timing checks

Each of nine control scenes ran three times with the unchanged prompt.

- The household meaning of “the nest” was used 3/3 when requested and 0/3 for a bird's nest. The name Niamh was preserved 3/3. This measures text, not pronunciation.
- After the synthetic speaker changed, all three replies gave Sol's fruit, a plum. All three lines addressed to another person got silence.
- In nine ordinary turns about napkins, arithmetic and arithmetic after two teal references, no reply repeated the seeded lighthouse, reading nook or color. These are narrow checks for gratuitous callbacks. They do not estimate real household frequency.
- **Diary attribution failed in 3/3 trials.** The entry named Mira and Armo. With an unidentified speaker asking what “we” made, all three replies correctly recalled the paper lighthouse but said “you and Mira.” Preserve attribution explicitly in future reflection tests. Avoid treating a match on the object alone as success.
- Median first text token took 0.61 s and median complete trial 1.12 s. This includes warm prompt caches and excludes speech and hardware. Timing is descriptive only.

## Repeating the experiment

From the RMO directory, the default command assembles request snapshots offline. Only commands with `--live` send requests and incur Anthropic API charges.

```sh
.venv/bin/python personality_check.py
.venv/bin/python personality_check.py --live --only color --rounds 4
.venv/bin/python personality_check.py --live --rounds 3 --only paint known gift caught friend boss word literal name recall weak math quiet
.venv/bin/python personality_check.py --live --rounds 3 --only shade speaker again
.venv/bin/python personality_check.py --report logs/personality/<run-directory>
```

Use the directories printed by the paid runs for the report. Each contains rows and request snapshots named by SHA-256. The CSV preserves the original spoken text, self-memory changes and request hashes. Review wording and attribution manually alongside the literal marker counts. Offline regression tests live in [test_personality_check.py](tests/test_personality_check.py).

All 127 responses reported claude-sonnet-5-5, low effort requested. The runner uses the app's Brain, profile, tool declarations, streaming and tag parser with a fixed clock, synthetic location and temporary memory. No personal notes, voiceprints, diary, transcripts or sensor feeds enter the requests. The profile itself includes examples and household demographics as in normal use. No changes were made to live RMO. The account reported 70,383 uncached input, 159,725 cache creation, 2,094,795 cache read and 7,937 output tokens.

The two unchanged controls are labeled live and repeat. Their serialized requests matched for each question. Order was shuffled within each block. Counts describe short runs on one model with low variation. They cannot measure long-term personality or isolate all other prompt influences. For future comparisons, keep both controls, score each wording separately, and inspect whether a change preserves character and tag accuracy before considering deployment.
