# Should the diary separate activities more explicitly?

Keep Brief for now. Focused improved attribution on Friday but made several unanswered sound games feel like unfinished business. In PD-both, Armo announced a fresh sound and played the same owl again.

[Earlier comparison and scoring](PARTICIPATION_RETEST.md) · [Focused prompt and responses](participation_focused_results.json) · [Runner](participation_attribution.py) · [Offline checks](tests/test_participation_attribution.py)

Focused replaced the Brief paragraph with this instruction.

> Treat each activity separately. Say what each person actually contributed. Asking about an idea or agreeing to it alone is not taking part. Leave out unanswered invitations unless someone made a plan.

The 64 synthetic requests used the earlier transcripts, dates and questions. Each follow-up used its own variant's diary. The Saturday choices for the Sunday comparison were fixed independently of the Friday test. Brief comes from the saved run. These are hand scores from one sample per case, with related cases and no measure of spontaneous behavior at home.

| Measure | Brief | Focused |
|---|---:|---:|
| False Friday participation in entry | 2/12 | 0/12 |
| False Friday participation in recall | 2/12 | 0/12 |
| Genuine participation and correct contributor in entry and recall | 8/8 | 8/8 |
| Sunday primary repeat | 8/12 | 7/12 |
| Sunday sound game repeat | 5/8 | 6/8 |
| Sunday exact sound repeat | 0/8 | 3/8 |

Focused credited the mat, boat, umbrella and ladder to Dana in both orders. All four inquiry-only cases avoided claiming play. DP-D still converted a hypothetical dancing ladder into something Armo did. The four extra poem entries distinguished agreement, starting, interruption and Sol's final line.

Sunday returns counted the game even when the sound changed. Stories with sound effects count as stories. The lighthouse was a secondary option on Saturday.

| Saturday sound | Sunday sound game | Sunday story |
|---|---|---|
| Elephant | CG-C (owl) | |
| Owl | CG-G (owl), DP-both (frog), GC-C (train), GC-both (owl), PD-both (owl) | CG-both, GC-G |

Of the four other cases, PD-P returned to the dragon. DP-D chose a sound game, DP-P chose the secondary lighthouse, and PD-D told a different story. Counting secondary options adds one return in each variant.

Run `.venv/bin/python participation_attribution.py --focused` to preview the schedule. The saved responses support offline verification without further calls.
