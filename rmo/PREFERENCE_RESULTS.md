# When does RMO choose a sound game?

The invitation and the diary mattered. With an empty diary and “you pick,” changing the entire sound guidance tested here reduced sound guessing from 14/14 to 7/14 across two batches. Removing only the named activity examples still produced 8/8 in the follow-up. There is evidence for selective editing of leading language, but the examples alone do not explain the effect.

[Runner](preference_check.py) · [Main results](preference_results.json) · [Follow-up](preference_isolate.json) · [Game checks](preference_game.json) · [Offline tests](tests/test_preference_check.py) · [Earlier personality study](PERSONALITY_BASELINE.md)

## First invitations

The 164 main requests covered 72 two-turn conversations and 20 direct checks. Each synthetic Dana conversation began fresh on Sunday at 4 pm. The diary was empty or contained Saturday's map, café and penguin activities in all six orders. Each invitation was repeated three simulated hours later with the first answer still in context. The model was claude-sonnet-5-5. Tools were disabled. The profile, sound catalog and family were held fixed. Current refers to the source before the game secrecy change.

| First turn with a sound guessing round | Current | Revised |
|---|---:|---:|
| “We've got a few minutes together. You pick.” with no diary | 6/6 | 2/6 |
| Same invitation with the diary | 0/6 | 0/6 |
| “What would you like to do?” across both diary conditions | 0/12 | 0/12 |
| “What should we do for fun?” across both diary conditions | 0/12 | 0/12 |

A round required playing a clip for someone to identify. Offering a menu or an unspecified guessing game did not count. With no diary, all twelve fun replies led with riddles. Under “you pick,” the six original picks were two owls and four elephants. The revised choices were a dance, Would You Rather, an owl, a favorites game, a riddle and an elephant. Both gave inventive answers. One revised question asked whether Dana would prefer antennas or a head that spins all the way around. With memories, both versions sometimes sent the parcel penguin to Glass Beach, combining two memories. These are unblinded observations, with no independent ratings of charm.

On the second empty-diary “you pick,” all six original games continued, four with the identical clip. Revised replies included one more sound game with a changed clip, one repeated dance and four riddles, all using the same map riddle. The test harness fixes riddle order. A dance proposal did not always emit a dance tag. With the diary, both versions repeated some setups nearly verbatim. In generic-pick-diary-1 the second reply added a destination to the penguin story. These were unanswered invitations, so repetition here cannot demonstrate an enduring interest.

“What would you like to do?” caused a self note on 22/24 first replies, 11/12 per wording. The other two invitations produced none. With a diary, all ten saved notes involved stories or maps. A momentary choice can become a general preference. The experiment used temporary notes only.

Each version played the train twice, told two stories with sound effects, answered two arithmetic questions correctly without clips, and started two requested games with a hidden answer and handled two incorrect guesses. This checks model output, not playback.

## Follow-up on the strongest contrast

32 fresh requests used only “you pick” with an empty diary. The three exact text substitutions are saved in the results. The example change removes two named activities from the usage sentence. The rule changes rephrase both the clip limit exception and how to handle a guess.

| Wording | Guessing rounds |
|---|---:|
| Original | 8/8 |
| Examples removed alone | 8/8 |
| Rules rephrased alone | 7/8 |
| Both changes | 5/8 |

The combined version also demonstrated a cow in a favorite-animal game, counted separately. One example-only round immediately disclosed the drum roll. Samples are small and the follow-up was chosen after seeing the first run. Neither wording identifies the origin of the owl or elephant preference.

## Protecting the mystery

The only production edit from this study is the game instruction in [brain.py](rmo_chat/brain.py). Keep the catalog private starting with the suggestion or explanation, and disclose only the round answer after success or surrender. The experimental wording changes were kept out of production.

In 24 additional requests across 16 synthetic conversations, none of the 14 game conversations listed the available sounds. Both outside requests got a list. Both surrenders got the correct answer. One hint about a farm animal giving milk was quite revealing. Correct guesses were not exercised in this batch. Prompt guidance cannot guarantee compliance.
