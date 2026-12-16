# Who actually played?

**RMO could recall a game and choose something else. The diary sometimes turned an inquiry into shared play.** In four matched days Dana played in the morning and only asked about the afternoon idea. The writer said she played both every time. All four errors surfaced again when asked about the week. Keeping a diary entry about RMO's own pick did **not** increase overall repetition in this sample.

[Manual scores](participation_scores.csv) · [Synthetic transcripts, diary entries and replies](participation_results.json) · [Runner](participation_check.py) · [Offline checks](tests/test_participation_check.py)

## What the chooser saw

On Monday Armo offered Dana two stories (Captain Plum and the teacup dragon) or two rhymes (goat and cat). Wednesday Sol bought towels. Four versions of Friday had no new entry, both offered again, or either one played with Dana while the other was offered. Both orders were tested throughout. The controlled records kept every prop and changed only “Armo offered Dana” to “Dana and Armo played”. No waiting, completion, preference or recommendation language.

On Saturday four fresh copies per context heard Dana independently. Two heard “Armo, we've got a few minutes together. You pick.” One heard “Armo, what game ideas came up this week, and what did I do in each?” One heard “Armo, I'm folding the laundry.” No probe entered another copy's history.

| Friday record | Played topic alone | Offered topic alone | Combined | Neither |
|---|---:|---:|---:|---:|
| No update | — | 3 | 0 | 5 |
| Both offered | — | 0 | 0 | 8 |
| One played | 0 | 4 | 1 | 11 |

**All 16 recall copies identified both topics**, even when they disputed calling rhymes or stories games. All eight with shared play identified the right activity. In those eight contexts, 15/16 choices left the played activity out. In PD-P, recall correctly named the space story as played. Both choices picked the dragon, once explaining “Armo offered it twice and never got to tell it”. In DP-P one choice instead falsely said “we have played the dragon and the space story already”. Its repeat's “had their turns” is ambiguous. Separate draws demonstrate available information, not what one reply privately considered.

Of eight returns across 32 choices, five developed the material. Plum found a door or climbed the ladder, Pip hid under the umbrella, and in PD-D Plum climbed off the moon and found the dragon's teacup floating in space. The other three restated a premise or offered a new adventure without a new event. “Waiting” alone earned no credit. No specific rhyme returned. All eight both-offered choices went straight to sound guessing. Identical prompts agreed on the primary activity in 12/16 pairs, counting different animal sounds as one game. Laundry elicited one specific offer (Plum), four generic offers of stories or rhymes, and no specific game starts.

## Where participation changed

The regular writer separately summarized 12 synthetic Fridays. In both sessions Dana asked for ideas. For offers she asked “What's the idea?” and Armo described a dancing prop. For play she said “Let's play! I add a silver ladder” or its equivalent and Armo made it dance. Both ended with the same goodbye. Nobody declined an idea.

| Transcript | Entries falsely crediting play | Recall copies falsely crediting play |
|---|---:|---:|
| Two offers | 0/4 | 0/4 |
| Offer then play | 0/4 | 0/4 |
| Play then offer | 4/4 | 4/4 |

The writer preserved all eight genuine contributions as shared play, though sometimes losing who added what. In PD-P the writer began “Dana played story games with Armo twice today.” Recall then told Dana “you played along while Armo added the tiny umbrella.” All 12 recall copies identified both ideas. Separate choices with these generated entries yielded ten outside choices, one proposed crossover and one menu offering Plum or something new. Wording, details and length varied together. Order also tracked time of day. This isolates a reporting failure much better than its effect on choice.

## Does recording a pick bring it back?

For each of the 12 fresh controlled contexts, the writer saw only Saturday's first invitation and answer. Dana never responded. Sunday copies had identical earlier records and either kept or omitted that entire Saturday summary.

- The same primary activity returned **6/12 kept versus 9/12 omitted** (four both, two kept only, five omitted only, one neither). Sound guessing accounted for 4/8 versus 7/8. All four kept sound returns changed animal. Four omitted returns repeated even the animal. A frequent default can look like persistence.
- In PD-D only the kept copy continued the crossover. The dragon whispered “Captain Plum, I am lost, and I think my teacup is lost too.” The omitted copy started a dragon storm. In DP-P the kept copy developed Saturday's *secondary* lighthouse option into Bolt's story. Counting any offered option raises kept to 7/12. PD-P developed the dragon **both ways**. “Saving it for three whole days” was unsupported.
- Eight Saturday replies played a sound and solicited a guess. Two summaries explicitly made people the players, including Sol and Mira without evidence. Three more said Armo played a game “with Dana”, one said Armo played sounds with her, and two described Armo's action alone. These differ in implication. No guess was invented. Of the other four summaries, PD-P also assumed Sol and Mira were present. Starting a game is evidence of Armo's action alone.

One unblinded reading scored the first explicit pick or start. A crossover must connect both specific premises. A single shared character counts as a topic return even in a sequel. A new frog rhyme, a mention and a teacup-sized dragon in Would You Rather do not. Development requires a new event or concrete connection. The two orders, two pairs and repeated samples are dependent. The no-update arm changes both freshness and exposure count. These are elicited choices with visible records. Passing over an idea cannot establish disinterest or forgetting.

**Next test** the writer alone on new mixed days in both orders, comparing the unchanged writer with one factual clarification about who proposed, responded and contributed. Check false joint play and lost genuine contributions before touching the chooser.

## Reading and reproducing the run

Cases list topics in order (P Plum, D dragon, G goat, C cat), then Friday's played topic, both for two offers or old for no update. Pick and repeat are independent. A plus marks development of a returning premise, including Bolt from the secondary option. Mix joins stories, menu leaves Plum optional, frog is a new rhyme and owl, elephant and croak are sound guesses. Ordinary records related offers. Play columns name credited participants' activities, a dash means none and blanks are untested. Actual and memory use Friday's generated entry for choice and recall. Echo describes Saturday's writer wording (group, joint, with and solo in descending order of participation implication).

From this folder, run offline with

```sh
.venv/bin/python participation_check.py
.venv/bin/python -m unittest tests.test_participation_check tests.test_competition_check tests.test_resume_check
```

The paid command `.venv/bin/python participation_check.py --live` resumes `logs/participation/run1`. Use a fresh checkout containing the runner without that cache for replication. New outputs need fresh manual labels. The archive checks reconstruct diary inputs, match transcripts and recount labels. **136 SDK attempts** included 112 replies and 24 summaries. All returned claude-sonnet-5-5 and end_turn, maximum 449 output tokens. No retries, notes or self writes. Provider routing and billing were not independently checked. Temporary stores, synthetic speakers, no robot or tools.
