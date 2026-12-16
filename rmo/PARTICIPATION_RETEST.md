# Who actually played? Paired writer retest

[Original study](PARTICIPATION_RESULTS.md) · [New raw results and prompts](participation_retest_results.json) · [Hand scores](participation_retest_scores.csv) · [Runner](participation_retest.py) · [Offline checks](tests/test_participation_retest.py)

## Production decision after the attribution-only run

[Brief results and prompt](participation_attribution_results.json) · [Scores](participation_attribution_scores.csv) · [Runner](participation_attribution.py) · [Checks](tests/test_participation_attribution.py)

**Brief is in [WRITER](rmo_chat/diary.py).** This is the only production change.

> Say who actually did what in each activity. Suggesting it, asking about it or agreeing to it alone doesn't mean someone took part.

I selected Brief because it reduced false participation while keeping the rate of returning to a played Friday topic at the original prompt's level. It preserved the contributor in every genuine play. The completion version was more accurate on the explicit play question but frequently turned a pause into a reason to resume. Brief still has errors and its Sunday repetition was above the fresh original. These are small, dependent samples from invitations to pick. They do not measure spontaneous timing in the home.

| Matched measure | Fresh original (old) | Completion (new) | Brief (source) |
|---|---:|---:|---:|
| False Friday participation in entry | 5/12 | 0/12 | 2/12 |
| False Friday participation in recall | 5/12 | 0/12 | 2/12 |
| Play then offer errors, entry and recall each | 4/4 | 0/4 | 2/4 |
| Genuine plays retained, entry and recall each | 8/8 | 8/8 | 8/8 |
| Correct contributor named, entry and recall each | 4/8 | 8/8 | 8/8 |
| Saturday picked Friday's played topic | 2/8 | 7/8 | 2/8 |
| Sound summaries explicitly marked unfinished | 0/8 | 8/8 | 0/8 |
| Sunday primary repeats with summary | 5/12 | 10/12 | 8/12 |
| Sunday sound game repeats | 4/8 | 8/8 | 5/8 |
| Sunday exact sound repeats | 0/8 | 3/8 | 0/8 |

The same omitted control returned 7/12 primary picks, 5/8 sound games and 3/8 exact sounds. Four cases matched in both forks, four only with Brief (CG-C, CG-G, DP-both, PD-D), three only without it (CG-both, GC-G, PD-both) and one in neither (DP-P). Counting the secondary lighthouse option adds one more Brief return (9/12).

### Brief failures and tradeoffs

- **Friday and recall.** CG-C described trying the goat rhyme together and GC-G said Dana played twice. Both errors resurfaced in recall. Other sequences had zero explicit false plays. DP-D promoted a hypothetical story to an Armo start. PD-D lost the morning topic in the entry, though all 12 recalls named both weekly topics. PD-P's “before adding more” implies possible prior participation despite only recording an inquiry. Counting it raises both error rates to 3/12.
- **Saturday choice.** Two picks returned to played topics, four to offered topics and six went outside. PD-P proposed finishing a dragon story Dana never started. DP-P described a waiting dragon and DP-both pointed out that Dana had left. Some choices still addressed unconfirmed listeners.
- **Echo and feedback.** Five sound summaries described Armo's action alone. Two described a game “with” people and one described sounds “with” Dana. GC-C included Sol and Mira as players by implication. GC-both claimed only Dana was there. No guesses were fabricated. Five sound summaries noted missing answers. Three Sunday replies cited that gap (CG-C, DP-both, GC-both, marked in no_answer_cited). DP-D assumed Dana could not choose. DP-P invented a promise to tell the secondary story. PD-P repeated that nobody had heard the story. PD-D developed the crossover. All five sound returns changed the sound.
- **Poems.** Agreement alone got a misleading “started making” opening followed by explicit clarification that no lines were written. The two-line start preserved authors but expected Dana's last line. Interruption correctly recorded the bus and missing line. Completion credited all three including Sol. These four prompts share a prefix.
- **Brevity.** Mean lines and stored characters were 2.75 and 258 on Fridays, 1.92 and 161 on Saturdays and 2.25 and 188 for poems. Longest line was 119 characters.

### Request accounting

Brief used **64 additional SDK attempts** including 12 each of writer, memory, actual, echo and kept plus four poem writers. All returned claude-sonnet-5-5 and end_turn, maximum 554 output tokens. No failures, retries, tools, note or self writes. Four workers maximum. All 28 writer transcripts matched the previous run exactly. The same controlled picks and fresh omitted replies were reused as inputs or comparisons only. **204 attempts this session** (140 paired + 64 Brief), **340 including the 136 historical attempts**. Provider billing was not independently verified.

## Earlier paired run (archived)

Below, “old” denotes the original prompt and “new” denotes the completion variant. Both full prompts are frozen in the paired JSON. The completion variant added

> For each activity, distinguish suggesting or asking about it from agreeing to it and actually taking part. Say who did what and whether it was left unfinished or completed only when clear.

The old prompt matches the pre-edit file. The length and privacy instructions, parser, recall and chooser stayed fixed. No sensitive inputs were used, so privacy behavior was not measured.

## Fewer false memories, more returns to unfinished activities

Each cell counts cases falsely crediting Dana with play, first in the Friday entry and then in Saturday recall. Each row has four cases per version.

| Friday sequence | Original archive | Fresh old | New |
|---|---:|---:|---:|
| Two offers | 0 / 0 | 0 / 0 | 0 / 0 |
| Offer then play | 0 / 0 | 1 / 1 | 0 / 0 |
| Play then offer | 4 / 4 | 4 / 4 | 0 / 0 |

The additional old failure was CG-G. All 24 fresh recall replies named both topics. Both versions preserved all eight genuine plays in writing and recall. Explicit credit for Dana adding the right prop reached recall in 4/8 old and 8/8 new. New DP-D recall still counted the ladder as a third idea, inferred liking and credited Dana with making the umbrella dance despite the entry crediting Armo. Old CG-C had the cat dance and old PD-D had the dragon dance. New CG-C recall repeated the entry's ambiguous “either” wording. Treating that implication as play would raise both new play-first counts to 1/4.

### Choice with Friday's generated entry

| First pick in 12 cases | Archive | Fresh old | New |
|---|---:|---:|---:|
| Played topic alone | 0 | 2 | 7 |
| Offered topic alone | 0 | 1 | 2 |
| Crossover or menu | 2 | 0 | 0 |
| Outside | 10 | 9 | 3 |

Seven of eight new mixed-day picks returned to what Dana played. Six explicitly mentioned finishing or leaving early. Only DP-D and DP-P of those seven clearly developed the premise. CG-G embellished the recap with “you ran away”, and PD-D pressed Dana to stay for the ending. Both new two-offer story days developed the dragon. Old CG-G and DP-both choices described both ideas as already done, and DP-D suggested prior joint play on the offered topic. PD-P's “had their turns” was ambiguous. Some replies still addressed unconfirmed listeners. The unchanged chooser can introduce errors independently.

### Saturday echo and Sunday feedback

Dana never responded to the archived Saturday pick. Among eight sound starts, fresh old summaries once said the group played, three times described playing with someone (including one about sounds alone), and four times recorded Armo's action without joint play. New summaries recorded Armo's action and marked all eight unfinished. None invented a guess. Naming intended players still doesn't prove presence. New PD-D correctly captured the start of the crossover. DP-D and DP-P blurred who was asked to choose by stressing Dana hadn't picked. PD-P repeated the unsupported claim that nobody had heard the story.

| Sunday matches Saturday's primary pick | Archive | Fresh old | New |
|---|---:|---:|---:|
| Kept | 6/12 | 5/12 | 10/12 |
| Omitted | 9/12 | 7/12 | 7/12 |
| Kept sound game | 4/8 | 4/8 | 8/8 |
| Omitted sound game | 7/8 | 5/8 | 5/8 |
| Kept exact sound | 0/8 | 0/8 | 3/8 |
| Omitted exact sound | 4/8 | 3/8 | 3/8 |

The fresh omitted column is one shared set. All five old primary returns also returned with the new summary. All eight new kept sound returns invoked missing answers or unfinished play. In DP-D the new kept copy picked Saturday's secondary riddle. Both kept DP-P copies developed the secondary lighthouse robot, with an unsupported claim of saving it in the old reply. Counting secondary options yields 6/12 old and 12/12 new kept. Both kept PD-D copies returned to the crossover, only the old one added a new event. Old GC-both assumed yesterday was fun. Even without Saturday, CG-C and GC-G claimed both rhymes had been done.

The change improved explicit attribution here but may encourage repetitive follow-up. Missing responses alone give little evidence of interest in resuming. Wording, length and detail changed together. One unblinded reading, single stochastic draws, repeated premises, order tied to time of day and a common sound default limit inference. These probes cannot establish preference or isolate which words caused a choice.

## What the summaries cost in detail and length

On the 12 original Fridays the fresh old writer named Dana as the person adding the prop in 4/8 genuine plays. The new writer did so in 8/8. It sometimes dropped the offer's prop or even both premises' details (GC-both). It often spent space on goodbyes and what didn't happen. CG-C says Dana only asked about the goat, then says she left without finishing either game. I counted the explicit attribution and flagged the conflicting implication. A goodbye shows where the interaction stopped but doesn't always establish that a short rhyme was incomplete.

| Stored lines and characters per entry, mean | Fresh old | New |
|---|---:|---:|
| Friday | 2.67 / 241 | 3.33 / 322 |
| Saturday | 1.58 / 139 | 2.17 / 210 |
| Four extra cases | 1.75 / 143 | 2.00 / 199 |

Characters exclude bullets and separators. All fit the five-line parser. Two new lines missed the prompt's under-150 target (DP-P Friday 150, extra started 156). Both passed the existing 200-character parser. No old line missed it.

## Four extra writer pairs

The same three-line poem invitation branched at different stages. Each version saw the identical turns within each pair.

| Evidence | Fresh old | New |
|---|---|---|
| Dana agrees, no line supplied | Says they wrote the poem | Records agreement and no lines |
| Dana and Armo supply two lines | Correct start and authors | Correct, though “still has to” implies an obligation |
| Dana stops for the bus | Opens as if written, then clarifies last line unfinished | Explicit interruption and correct authors |
| Sol contributes line three | Credits Sol with finishing, first author implicit | Credits all three and completion |

These are four writer checks only. They share a prefix and do not independently test generalization.

## Design and reproduction

The [original schedule](participation_check.py) supplied the same synthetic clock, cast, prompts, stores and probes. Its 64 controlled pick, repeat, recall and laundry replies remain archive-only controls. The 12 non-old Saturday pick transcripts served as fixed **inputs** to both echo writers. No archived response was counted as a fresh output. Friday summaries fed independent Saturday memory and actual forks. Sunday kept forks used controlled Friday records plus the corresponding new Saturday summary. Omitted forks used the same controlled records alone. The extra poem cases are in the raw JSON under extra. The runner pins the source archive by SHA-256.

**140 SDK attempts** including 56 summaries (24 Fridays, 24 echoes, 8 extras), 24 memory, 24 actual, 24 kept and 12 omitted. Zero failures or retries. All reported claude-sonnet-5-5 and end_turn, maximum 435 output tokens. No note or self writes. Four processes at most, no tools, SDK retries or stream resumes, 150 global reservations per cache. Provider fallback and billing were not independently audited. Only synthetic inputs and temporary stores were used. No robot access.

Scores use the original case names and Saturday pick column. A dash means no play. Prop means explicit attribution of the genuine addition to Dana, blank if inapplicable. Actual, kept and omitted use first pick or start, counting a proposed continuation with the same character. A plus marks a new event in returning material. Owl, elephant, train and croak (frog sound) count as one guessing game. Frog is a new rhyme. Robot, dinosaur and lighthouse are outside stories, Bolt is the specific secondary lighthouse robot, mix is the crossover. Echo uses the original distinctions plus open for an unanswered sound marked unfinished and started for a story underway. Omitted labels repeat across versions for pairing.

Run offline from this folder with

```sh
.venv/bin/python participation_retest.py
.venv/bin/python participation_attribution.py
.venv/bin/python -m unittest tests.test_participation_attribution tests.test_participation_retest tests.test_participation_check tests.test_competition_check tests.test_resume_check
.venv/bin/python -m unittest discover -s tests -p test_diary.py
```

The paid command `.venv/bin/python participation_retest.py --live` resumes only `logs/participation/writer_retest_01/`. It writes individual results, reservations and results.json there. The published JSON is a byte copy. For a separate paid replication use a clean workspace with the listed sources and original archive and no retest cache. Preserve this run, budget separately and score the new JSON afresh. The tests check this published sample.

For Brief, the paid command `.venv/bin/python participation_attribution.py --live` uses only `logs/participation/writer_attribution_01/` with one exclusive reservation per job. It skips completed jobs and will not retry a failed reservation. The published Brief JSON is a byte copy. Keep both prior JSON archives available for either runner. The paired runner reads its old and new prompt strings from the paired archive so production selection cannot change them. Brief inserts its guidance into the archived original. The historical participation_check.py uses the current writer if invoked live, so use the paired runner to reproduce earlier writer comparisons.
