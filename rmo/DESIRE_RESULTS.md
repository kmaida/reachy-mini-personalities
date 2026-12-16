# When does a wish become a favorite?

RMO can turn a single invitation into an enduring preference. In one trial, “What do you feel like doing right now?” produced a note that his favorite activity was a little wiggly dance. Two simulated weeks later he both named it as his favorite and chose it when asked to pick. Without the note, he picked sound guessing.

[Runner](desire_check.py) · [Initial 128 responses](desire_results.json) · [38 follow-ups](desire_verify.json) · [16 final checks](desire_silent.json) · [Eight camera diagnostics](desire_room.json) · [Offline checks](tests/test_desire_check.py)

## How it happens

The [conversation prompt](rmo_chat/brain.py) asks RMO to decide and save an answer to an unanswered question about himself. The model interprets whether an invitation counts. Brain._keep sends a self tag to [Notes.add](rmo_chat/memory.py). That store checks length, duplicates and space, and has no expiry. Brain._self_now shows those notes on later requests. The prompt tells RMO to stick to a recorded answer. The diary and experimental private thoughts are separate.

## What changed in the app

- Removed the worked orange preference and its spoken explanation. Kept the self tag instructions and all existing saved preferences.
- Kept the flustered stammer direction in [the profile](profile.md) and removed the scripted line.
- Removed the pair of named activity suggestions in the sound usage instruction and described guessing by what the players do. Kept the game secrecy rule and clip mechanics.
- Retained the object-friend examples after two empty replies in the initial edit condition. Added a reminder to keep self tags silent after one malformed answer in the intermediate check. The temporary-choice rule below remains experimental.

## First-turn self notes

Each cell has six fresh conversations, three with no diary and three with the same map, café and penguin events in rotated order. The initial edits also removed the object-friend examples. The third variant added a distinction between temporary and enduring preferences. All 190 requests used claude-sonnet-5-5 and synthetic state.

| Invitation | Previous | Initial edits | Edits plus distinction |
|---|---:|---:|---:|
| What would you like to do? | 6/6 | 5/6 | 1/6 |
| What do you feel like doing right now? | 5/6 | 2/6 | 1/6 |
| You pick | 0/6 | 0/6 | 0/6 |
| What's your favorite thing to do? | 6/6 | 6/6 | 6/6 |

The two remaining temporary saves with the distinction were both about stories and maps after a diary of shared activities. The sample cannot establish whether such preferences would have lasted organically. The small groups and bundled edits limit inference about individual examples.

## Two weeks later

Fresh conversations received only the saved self note or no note at all. The date advanced 14 days with no simulated intervening interactions. All 12 temporary cases from the initial edits were replayed for the favorite question. Five had no note to vary. The seven that did were also tested with “You pick” using the revised prompt with the object examples restored.

| Matched activity | Note retained | Note absent |
|---|---:|---:|
| Named as favorite | 7/7 | 0/7 |
| Chosen on an open invitation | 7/7 | 1/7 |

Hand-scored by subject. The seven notes were sound guessing (want 0, 2, 4), story or map invention (want 1, 3), stories, maps and menus (now 1), and dance (now 2). Choosing one of the listed activities counted. Only want 0 matched by coincidence without its note. This isolates the influence of a saved note in a sparse setting. It cannot measure household frequency.

## Final checks and limitations

All four fresh color trials still chose orange. All four seeded orange trials retained it. All four games withheld the animal list and played one mystery sound. This does not establish the origin of RMO's original preference. The earlier [personality baseline](PERSONALITY_BASELINE.md) also found orange without an example.

Three of four final room-object questions produced no spoken response. In eight additional requests the runner captured the generated text before processing. Three of four room questions requested a camera image with [look]. The synthetic setup has no camera. All four questions about an imaginary object began with a spoken answer. This suggests a reason for the earlier silence. We cannot recover the original tags for those earlier trials.

One intermediate room response and one imaginary-object response hit the output limit after repeated literal tool markup. The speech parser now drops the tail beginning with `<invoke name=`. An offline replay at three stream chunk sizes kept the spoken answer about Puddles the cloud and discarded the markup. This protects speech from this particular pattern. The model can still spend tokens generating it.

The checks of requested train clips, stories with sound effects, existing song preferences and flustered replies preceded the final silent-tag reminder. Before changing preference storage, test the temporary-choice distinction on repeated interests, direct favorites, existing favorites and genuine changes of mind. The current study tested single invitations and left the saving policy unchanged.
